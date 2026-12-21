"""Assemble a strict allowlist and upload through native SSH. No stored SSH credentials."""
from pathlib import Path
import io,sys,tarfile,subprocess,shlex
from connect import BASE,ROOT,report,ssh
sys.path.insert(0,str(ROOT))
import common,manual

def runtime():
    return (ROOT/'Dockerfile').read_bytes().split(b'# Runtime image\n',1)[1].split(b'# Dashboard files\n',1)[0]

def source():
    files={name:(ROOT/name).read_bytes() for name in
           ['common.py','manual.py','portal.py','ledger.js','app.js','tariff.js','style.css','rand0.py','rand0.js',
            'THIRD_PARTY.md','weather_store.py','weather_data.py','weather_regions.json','weather_ui.js','weather_panel.html',
            'quote_schedule.py','quote_api.py','quote_store.py','quote_worker.py','quote_card.py','quote_ui.js']}
    files.update({name:(BASE/name).read_bytes() for name in
                 ['Dockerfile','server.py','login.py','collector.py','seed.py','nas.js','signin.py','signin.js','school.js','school.html','account.py','account.js','quote_service.py','quote_crypto.js','weather_service.py']})
    html=(ROOT/'index.html').read_text(encoding='utf8')
    html=html.replace('<script defer src="history.js"></script><script defer src="state.js"></script>','<script defer src="signin.js"></script><script defer src="account.js"></script><script defer src="nas.js"></script>')
    html=html.replace("connect-src 'none'","connect-src 'self'").replace(' qrc:','')
    html=html.replace('关闭主窗口后仍在托盘运行，右键托盘图标可退出。未设置开机启动。','关闭网页后 NAS 继续采集。登录过期请点击看板顶部的当前页登录。')
    html=html.replace('浏览器版的手动记录仅保存在当前浏览器。','正在连接 NAS…').replace('清水河</span>','清水河 · NAS</span>')
    # Reuse the login controls without navigating out of embedded NAS clients.
    controls=files['school.html'].decode().split('<main>',1)[1].split('</main>',1)[0]
    assert "img-src 'self' data:" in html
    for name in ('weather_ui.js','weather_panel.html'):
        files[name]=files[name].decode().replace('仅在本机预览','仅预览').replace('本机',' NAS ').encode()
    html=html.replace('<script defer src="signin.js">','<script defer src="school.js"></script><script defer src="signin.js">')
    html=html.replace('</body>', '<dialog id="schoolWindow" aria-label="云中成电登录"></dialog>'
                      +'<template id="schoolControls">'+controls+'</template></body>')
    assert 'history.js' not in html and 'nas.js' in html
    files['style.css']+=b'\n'+(BASE/'nas.css').read_bytes()
    files['index.html']=html.encode()
    return files

def ssh_source():
    """Existing SSH runtimes predate Noto. Supply only the two faces and their notice."""
    import hashlib, tempfile, urllib.request
    files=source()
    package='fonts-noto-cjk_20220127+repack1-1_all.deb'
    digest='4a2515eb6db3978b897fef9709ed0d2b1f4c6c4df4d83d6c4ef65f71f1b1f502'
    cached=BASE/'fonts.local.cache'/package
    def valid(path):
        return (path.is_file() and path.stat().st_size==56547048
                and hashlib.sha256(path.read_bytes()).hexdigest()==digest)
    if not valid(cached):
        print('正在下载并校验 Debian Noto CJK 字体包…',flush=True)
        cached.parent.mkdir(exist_ok=True)
        url='https://deb.debian.org/debian/pool/main/f/fonts-noto-cjk/'+package
        with tempfile.TemporaryDirectory(dir=cached.parent) as folder:
            tmp=Path(folder)/package
            with urllib.request.urlopen(url,timeout=60) as response:
                tmp.write_bytes(response.read(56547049))
            if not valid(tmp):
                raise ValueError('Noto CJK 字体包校验失败，已停止部署。')
            tmp.replace(cached)

    wanted={'./usr/share/fonts/opentype/noto/NotoSansCJK-'+weight+'.ttc'
            for weight in ('Regular','Bold')}
    wanted.add('./usr/share/doc/fonts-noto-cjk/copyright')
    # Debian packages use ar framing. Read the verified data member without extracting paths.
    with cached.open('rb') as package_file:
        package_file.seek(8)
        while header:=package_file.read(60):
            size=int(header[48:58])
            if header[:16].strip()==b'data.tar.xz':
                with tarfile.open(fileobj=package_file, mode='r|xz') as archive:
                    for member in archive:
                        if member.name in wanted:
                            files['quote-fonts/'+Path(member.name).name]=archive.extractfile(member).read()
                            wanted.remove(member.name)
                            if not wanted:return files
                break
            package_file.seek(size+size%2,1)
    raise ValueError('Noto CJK 字体或许可文件不完整。')


def pack(files):
    buf=io.BytesIO()
    with tarfile.open(mode='w:gz',fileobj=buf) as archive:
        for n,data in files.items():
            item=tarfile.TarInfo(n)
            item.size=len(data)
            item.mode=0o644
            archive.addfile(item,io.BytesIO(data))
    return buf.getvalue()

def snapshot():
    return dict(rows=common.rows(),book=manual.load(ROOT/'manual.local.json'),config=common.settings(common.SETTINGS))

def login(args):
    forwarded=args[:1]+['-tt','-o','ExitOnForwardFailure=yes','-L','127.0.0.1:16080:127.0.0.1:16080']+args[1:]
    # Inherit the real terminal. Do not pipe or log interactive access codes.
    code=subprocess.call(forwarded+['sudo docker exec -it uestc-elec python login.py'])
    report('login_command_exit='+str(code))

if __name__=='__main__':
    try:
        if '--login' in sys.argv:login(ssh())
        elif '--package' in sys.argv:
            files=source()
            files['Dockerfile']=runtime()+b'\n'+files['Dockerfile'].split(b'\n',1)[1]
            files['compose.yaml']=(ROOT/'compose.yaml').read_bytes()
            (BASE/'elec-docker.tar.gz').write_bytes(pack(files))
            print('source only:',sorted(files))
        else:raise SystemExit('Use --login or --package')
    finally:
        if '--package' not in sys.argv:input('按回车关闭窗口。')
