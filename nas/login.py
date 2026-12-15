"""Invoked only by an interactive docker exec on the owner's NAS."""
import secrets,os,time,socket,subprocess,sys
from pathlib import Path
from server import PASS,LOGIN,RESULT,DATA,atomic

def main():
    os.umask(0o077)
    print('HTTPS dashboard: https://'+os.getenv('ELEC_IP','127.0.0.1')+':'+os.getenv('ELEC_EXTERNAL_PORT','18443')+'/')
    subprocess.run(['openssl','x509','-in',str(DATA/'dashboard.crt'),'-noout','-fingerprint','-sha256'],check=True)
    account=DATA/'account.json'
    if account.exists():
        import json
        info=json.loads(account.read_text(encoding='utf8'))
        print('Dashboard user:',info['name'])
        print('Custom password. It cannot be displayed.')
    else:print('Dashboard user: elec   Password:',PASS.read_text().strip())
    if '--info' in sys.argv:return
    if input('Start UESTC sign-in? [Y/n] ').lower()=='n':return
    password=Path('/tmp/elec-vnc')
    try:
        with password.open('x') as f:
            code=secrets.token_hex(4)
            f.write(code+'\n')
    except FileExistsError:
        print('Another sign-in is active.');return
    try:
        RESULT.unlink(missing_ok=True)
        LOGIN.touch()
        print('Waiting for the school browser ...')
        shown=False
        for _ in range(750):
            if RESULT.exists():
                print('School:',RESULT.read_text())
                return
            if not shown:
                try:
                    with socket.create_connection(('127.0.0.1',6080),.4):pass
                except OSError:pass
                else:
                    shown=True
                    print('Open http://127.0.0.1:16080/vnc.html?autoconnect=true&resize=scale')
                    print('Temporary VNC password:',code)
                    print('Sign in only on the official UESTC page. Keep this window open.')
            time.sleep(1)
        print('Sign-in timed out.')
    finally:
        LOGIN.unlink(missing_ok=True)
        password.unlink(missing_ok=True)
if __name__=='__main__':main()
