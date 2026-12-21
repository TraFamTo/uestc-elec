"""Install dashboard changes, reuse the NAS volumes, and check the actual service."""
import base64,hashlib,json,secrets,shlex,zlib
from deploy import ssh_source,pack,snapshot,runtime as runtime_source
from connect import BASE,ssh
from sync import MERGE
import build

CHECK="""from server import *
import socket
for i in range(45):
    if PASS.exists() or (DATA/'account.json').exists():
        try:
            ctx=ssl.create_default_context(cafile=str(DATA/'dashboard.crt'))
            with socket.create_connection((os.getenv('ELEC_BIND','127.0.0.1'),int(os.getenv('ELEC_PORT','8443'))),3) as sock:
                with ctx.wrap_socket(sock,server_hostname='__LAN_IP__') as conn:
                    conn.sendall(b'GET / HTTP/1.0\\r\\nHost: __LAN_IP__\\r\\n\\r\\n')
                    if b'401 Unauthorized' in conn.recv(512):break
        except OSError:pass
    time.sleep(1)
else:raise SystemExit('Dashboard not ready')
print('READY')
assert '/quote_ui.js' in PAGES and 'quote' in Service().snapshot()
print('STATUS quote=ready')
started=time.time()-time.monotonic()+float(Path('/proc/1/stat').read_text().split()[21])/os.sysconf('SC_CLK_TCK')
for i in range(100 if common.settings(SETTINGS)['enabled'] else 0):
    if EVENTS.exists() and EVENTS.stat().st_mtime>=started:
        events=json.loads(EVENTS.read_text())
        school=next((e for e in reversed(events) if e['source'] in ('手动刷新','定时采集','学校登录')),None)
        if school and datetime.strptime(school['time'],'%Y-%m-%d %H:%M:%S').replace(tzinfo=common.CN).timestamp()>=int(started):
            if school['result'] not in ('ok','login'):
                print('STATUS refresh='+school['result'])
                break
            if not common.settings(SETTINGS)['display']:
                print('STATUS refresh='+school['result']+' display=disabled')
                print('STATUS automatic_sso='+str(int(school['message'].startswith('自动登录成功'))))
                break
    f=DATA/'refresh.result'
    if f.exists() and f.stat().st_mtime>=started:
        r=json.loads(f.read_text())
        print('STATUS refresh='+r['result']+' display='+('sent' if r['cast'].endswith('已发送') else 'unsent'))
        recent=json.loads(EVENTS.read_text())
        for event in reversed(recent):
            if event['source'] in ('手动刷新','定时采集','学校登录'):
                print('STATUS automatic_sso='+str(int(event['message'].startswith('自动登录成功'))))
                break
        break
    time.sleep(1)
if (DATA/'quote.gcm').exists() and common.settings(SETTINGS)['enabled']:
    for _ in range(45):
        events=json.loads(EVENTS.read_text()) if EVENTS.exists() else []
        event=next((e for e in reversed(events) if e['source']=='Quote/0'),None)
        if event and datetime.strptime(event['time'],'%Y-%m-%d %H:%M:%S').replace(tzinfo=common.CN).timestamp()>=int(started):
            msg=event['message']
            origin='scheduled' if msg.startswith('定时采集') else 'other'
            print('STATUS quote_trigger='+origin+' upload='+('accepted' if '已提交云端' in msg else event['result']))
            break
        time.sleep(1)
    else:print('STATUS quote_trigger=not_observed')
"""

NETWORK_CHECK="""import concurrent.futures,http.client,sys
def check(target):
    host,path=target
    conn=http.client.HTTPSConnection(host,timeout=7)
    try:
        conn.request('GET',path)
        return conn.getresponse().status
    except (OSError,http.client.HTTPException) as exc:
        return type(exc).__name__
    finally:
        conn.close()
targets=[('online.uestc.edu.cn','/site/bedroom'),('idas.uestc.edu.cn','/authserver/login')]
with concurrent.futures.ThreadPoolExecutor(2) as pool:
    results=list(pool.map(check,targets))
for (host,_),code in zip(targets,results):
    print('STATUS '+host.split('.')[0]+'='+str(code),flush=True)
# No school session is mounted. A 401 on the balance endpoint is expected.
sys.exit(0 if all(code in (200,301,302,303,307,308,401) for code in results) else 1)
"""

def network_setup():
    return """check_net(){
    sudo docker run --network "$1" --rm --cap-drop ALL --security-opt no-new-privileges:true uestc-elec:4 python -c """+shlex.quote(NETWORK_CHECK)+"""
}
net=uestc-elec-net
if sudo docker inspect --type container uestc-elec >/dev/null 2>&1; then
    current=$(sudo docker inspect -f '{{.HostConfig.NetworkMode}}' uestc-elec)
    case "$current" in uestc-elec-net|uestc-elec-net-*) net="$current";; esac
fi
sudo docker network inspect "$net" >/dev/null 2>&1 || sudo docker network create "$net"
if ! check_net "$net"; then
    net=uestc-elec-net-"""+secrets.token_hex(4)+"""
    sudo docker network create "$net"
    if ! check_net "$net"; then
        sudo docker network rm "$net"
        echo UNREACHABLE
        exit 44
    fi
fi
"""

LOOP_CHECK="""import ssl,socket
ctx=ssl.create_default_context(cafile='/check/dashboard.crt')
for target in ['127.0.0.1','__LAN_IP__']:
    with socket.create_connection((target,18443),5) as s:
        with ctx.wrap_socket(s,server_hostname=target) as tls:
            tls.sendall(b'GET / HTTP/1.0\\r\\nHost: '+target.encode()+b':18443\\r\\n\\r\\n')
            assert b'401 Unauthorized' in tls.recv(512)
            print('STATUS '+('loopback' if target.startswith('127.') else 'lan')+'=ok')
"""
def package(data):
    payload={'image.tar.gz':pack(ssh_source()),
             'merge.dat':base64.b64encode(zlib.compress(json.dumps(data).encode())),
             'seed.json':json.dumps(data).encode(),
             'runtime':runtime_source()}
    # SSH images already include Noto in the application layer.
    payload['runtime']=payload['runtime'].replace(b' fonts-noto-cjk ',b' ')
    local=BASE/'wheels.local.arm64'
    wheels={p.name:p.read_bytes() for p in local.glob('*.whl')}
    if len(wheels)==5 and all(any(k in n.lower() for n in wheels) for k in ['playwright','pillow','greenlet','pyee','typing_extensions']):
        runtime=payload['runtime'].decode()
        runtime=runtime[:runtime.index(' && rm -rf /var/lib/apt/lists/*')]+""" && rm -rf /var/lib/apt/lists/*
COPY *.whl /tmp/wheels/
RUN pip install --no-index --find-links=/tmp/wheels playwright==1.58.0 pillow==11.3.0
"""+runtime[runtime.index('RUN useradd'):]
        payload['runtime']=pack(dict(wheels,Dockerfile=runtime.encode()))
    return payload

def install(data,parts,web_only=False):
    checks=''.join(hashlib.sha256(v).hexdigest()+'  '+k+'\n' for k,v in parts.items())
    verify=shlex.quote(checks)
    script="""set -e
printf '%s' """+verify+""" | sha256sum -c -
if ! sudo docker image inspect uestc-elec-runtime:2 >/dev/null 2>&1; then
    sudo docker build --network=host -t uestc-elec-runtime:2 - < runtime
fi
echo RUNTIME_OK
sudo docker build --network none -t uestc-elec:4 - < image.tar.gz
echo IMAGE_OK
sudo docker run --rm --network none --init --shm-size=192m --cap-drop ALL --security-opt no-new-privileges:true -i uestc-elec:4 python -u - < test_screen.py
""" + network_setup() + """
old=0
running=false
backup=uestc-elec-prelogin-"""+secrets.token_hex(3)+"""
if sudo docker inspect --type container uestc-elec >/dev/null 2>&1; then
    image=$(sudo docker inspect -f '{{.Config.Image}}' uestc-elec)
    case "$image" in uestc-elec:1|uestc-elec:2|uestc-elec:3|uestc-elec:4) ;; *) echo EXISTS; exit 10;; esac
    running=$(sudo docker inspect -f '{{.State.Running}}' uestc-elec)
    if [ "$running" = true ]; then sudo docker stop -t 20 uestc-elec; fi
    sudo docker rename uestc-elec "$backup"
    old=1
fi
rollback(){
    if [ "$old" = 1 ]; then
        echo ROLLBACK
        if sudo docker inspect --type container uestc-elec >/dev/null 2>&1; then
            sudo docker stop uestc-elec
            sudo docker rename uestc-elec "$backup-failed"
        fi
        sudo docker rename "$backup" uestc-elec
        if [ "$running" = true ]; then sudo docker start uestc-elec; fi
    fi
}
trap rollback EXIT
if ! sudo docker run --network none --rm -v uestc-elec-data:/data uestc-elec:4 test -f /data/history.js; then
    sudo docker run --network none --rm -i -v uestc-elec-data:/data uestc-elec:4 python seed.py <seed.json
fi
sudo docker run --network none --rm -i -v uestc-elec-data:/data uestc-elec:4 python -c """+shlex.quote(MERGE)+""" <merge.dat
sudo docker run -d --network "$net" --name uestc-elec --restart unless-stopped --init --shm-size=192m --cap-drop ALL --security-opt no-new-privileges:true -v uestc-elec-data:/data -v uestc-elec-school:/profile -p 127.0.0.1:18443:8443 -e ELEC_IP=__LAN_IP__ -p __LAN_IP__:18443:8443 -p 127.0.0.1:16080:6080 uestc-elec:4
echo STARTED
sudo docker exec uestc-elec python -c """+shlex.quote(CHECK)+"""
sudo docker run --rm --network host --cap-drop ALL -v uestc-elec-data:/check:ro uestc-elec:4 python -c """+shlex.quote(LOOP_CHECK)+"""
trap - EXIT
"""

    if not web_only:return script
    script=script[:script.index('if ! sudo docker image inspect')]+"""sudo docker image inspect uestc-elec-runtime:2 >/dev/null
sudo docker inspect --type container uestc-elec >/dev/null
test "$(sudo docker inspect -f '{{range .Mounts}}{{if eq .Destination "/data"}}{{.Name}}{{end}}{{end}}' uestc-elec)" = uestc-elec-data
test "$(sudo docker inspect -f '{{range .Mounts}}{{if eq .Destination "/profile"}}{{.Name}}{{end}}{{end}}' uestc-elec)" = uestc-elec-school
echo 'STATUS volumes=ok'
echo "STATUS original=$(sudo docker inspect -f '{{.State.Status}}' uestc-elec)"
sudo docker run --rm --network none --cap-drop ALL -v uestc-elec-data:/data:ro uestc-elec-runtime:2 test -s /data/history.js || { echo 'STATUS ledger=unavailable'; exit 14; }
"""+script[script.index('echo RUNTIME_OK'):]
    script=script[:script.index('if ! sudo docker run --network none')]+script[script.index('sudo docker run -d --network "$net"'):]
    return script.replace('echo STARTED',"""echo STARTED
sleep 2
sudo docker exec uestc-elec python -c 'import server,account; a=account.Account(server.PASS); print("STATUS account=initial" if a.initial else "STATUS account=custom"); print("STATUS nas=%d manual=%d"%(len(server.rows()),len(server.manual.load(server.BOOK)["rows"])))'
""")

def main(web_only=False):
    build.REPORT=BASE/('web.local.log' if web_only else 'upgrade.local.log')
    build.REPORT.write_text('starting\n',encoding='utf8')
    args=ssh()
    data=None if web_only else snapshot()
    parts={'image.tar.gz':pack(ssh_source())} if web_only else package(data)
    parts['test_screen.py']=(BASE/'test_screen.py').read_bytes()
    target='/tmp/uestc-elec-'+secrets.token_hex(12)
    parts['install.sh']=install(data,parts,web_only).replace('__LAN_IP__',args[-1]).encode()
    fingerprint=hashlib.sha256(parts['install.sh']).hexdigest()
    run="cd "+target+" && (trap 'rm -f image.tar.gz merge.dat seed.json runtime install.sh net.result test_screen.py; cd /; rmdir "+target+"' EXIT; echo '"+fingerprint+"  install.sh' | sha256sum -c - && sh install.sh)"
    send="umask 077; mkdir "+target+" && cd "+target+" && tar xzf - || exit 1; echo UPLOADED; if sudo -n docker version >/dev/null 2>&1; then "+run+"; else echo NEED_TTY; exit 43; fi"
    print('只更新看板代码，保留 NAS 数据卷。' if web_only else '上传受限项目文件和电费快照，可能需要等待几分钟。')
    code=build.admin(send,args,pack(parts))
    if code==43:
        print('需要交互式 sudo，请按提示登录。')
        code=build.admin(run,args)
    if code==0 and web_only:print(f'更新完成，请刷新看板 https://{args[-1]}:18443/')
    if code==0 and not web_only:
        print('部署完成，下一次 SSH 登录仅在本窗口显示看板地址和访问口令。请勿截图。')
        import subprocess
        subprocess.call(args[:1]+['-tt']+args[1:]+["echo n | sudo docker exec -i uestc-elec python login.py"])
        print('请输入看板账号，在看板内点击重新登录，使用学校的认证页面。')
    return code

if __name__=='__main__':
    import sys
    try:raise SystemExit(main('--web-only' in sys.argv))
    finally:input('按回车关闭窗口。')
