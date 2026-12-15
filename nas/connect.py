"""Run in the user's own Windows terminal. OpenSSH alone handles passwords."""
from pathlib import Path
import re, subprocess, sys, ipaddress, os

BASE = Path(__file__).resolve().parent
ROOT = BASE.parent
REPORT = BASE / 'deploy.local.log'

def report(s):
    print(s, flush=True)
    with REPORT.open('a', encoding='utf8') as log:
        print(s, file=log)

def ssh():
    host=os.getenv('ELEC_IP') or input('NAS IPv4 > ').strip()
    HOST=str(ipaddress.IPv4Address(host))
    if not any(ipaddress.ip_address(HOST) in ipaddress.ip_network(net) for net in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16')):
        raise SystemExit('请使用 NAS 的局域网 IPv4 地址')
    PORT=os.getenv('ELEC_SSH_PORT') or input('SSH 端口 [22] > ').strip() or '22'
    if not PORT.isdecimal() or not 1<=int(PORT)<=65535:raise SystemExit('端口无效')
    print(f'极空间 {HOST} 端口 {PORT}。请核对主机指纹。密码由 Windows OpenSSH 直接接收，输入时不显示。')
    name = input('请输入极空间 SSH 用户名（只填用户名） > ').strip()
    if not name or len(name)>128 or any(c.isspace() or ord(c)<32 for c in name):
        raise SystemExit('用户名格式有误')
    return ['ssh.exe','-o','ConnectTimeout=12','-o','ForwardAgent=no','-o','NumberOfPasswordPrompts=2',
            '-o','ServerAliveInterval=30','-p',PORT,'-l',name,HOST]

def check():
    print('登录后只检查架构、Docker 可用性、可用内存和用户目录写入权限。')
    command = """printf 'ARCH='; uname -m
awk '/MemAvailable/ {print "MEM_KB=" $2}' /proc/meminfo
if test -w "$HOME"; then echo HOME_WRITE=yes; else echo HOME_WRITE=no; fi
if command -v docker >/dev/null; then
  docker version --format 'ENGINE={{.Server.Version}}/{{.Server.Arch}}' 2>/dev/null || echo ENGINE=permission_or_service
  docker compose version --short >/dev/null 2>&1 && echo COMPOSE=v2 || (command -v docker-compose >/dev/null && echo COMPOSE=v1 || echo COMPOSE=none)
else echo ENGINE=missing; fi"""
    global REPORT
    REPORT=BASE/'check.local.log'
    REPORT.write_text('check started\n',encoding='utf8')
    p=subprocess.run(ssh()+[command],stdout=subprocess.PIPE)
    for line in p.stdout.decode('utf8','replace').splitlines():
        if re.fullmatch(r'(ARCH|ENGINE|COMPOSE|MEM_KB|HOME_WRITE)=[a-zA-Z0-9._/+~-]+',line):
            report(line)
    report('ssh_exit='+str(p.returncode))

if __name__=='__main__':
    check()
    input('检查结束，按回车关闭窗口。')
