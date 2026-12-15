"""Build only the project's Linux runtime. No secrets or data in the build context."""
import subprocess,re
from connect import BASE,REPORT,report,ssh

def admin(cmd,args=None,payload=None):
    # OpenSSH prompts on the controlling terminal. Output is never logged except progress codes.
    args=args or ssh()
    opts=['-tt'] if payload is None else ['-T']
    with subprocess.Popen(args[:1]+opts+args[1:]+[cmd],stdin=None if payload is None else subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        if payload is not None:
            from threading import Thread
            def feed():
                try:
                    proc.stdin.write(payload)
                    proc.stdin.close()
                except OSError:pass
            Thread(target=feed,daemon=True).start()
        import os,sys
        buf=b''
        progress=set()
        while True:
            chunk=os.read(proc.stdout.fileno(),4096)
            if not chunk:break
            sys.stdout.buffer.write(chunk)
            sys.stdout.flush()
            for marker,stage in [(b'Get:1 ','Debian download'),(b'Err:','Debian error'),(b'Collecting ','Python packages'),(b'Unpacking ','Installing packages'),(b'Temporary failure resolving','DNS error'),(b'Could not connect','Connection error'),(b'ERROR:','Build error')]:
                if marker in chunk and stage not in progress:
                    progress.add(stage)
                    with REPORT.open('a',encoding='utf8') as log:print(stage,file=log)
            for part in (buf+chunk).split(b'\n')[:-1]:
                code=part.strip().decode('ascii','ignore')
                if re.fullmatch(r'VERIFY local=\d+ added=\d+ nas=\d+ manual=\d+|STATUS [A-Za-z0-9 _=-]+|UPLOADED|NEED_TTY|RUNTIME_OK|ROLLBACK|CHECK_APP',code) or re.fullmatch(r'(BRIDGE|BUILDER|APP)_(DEBIAN|SCHOOL)_(OK|TIMEOUT|DNS|TLS|FAIL)',code) or code in ('ENGINE_OK','ENGINE_DENIED','IMAGE_OK','BUILD_ERROR','HUB_ERROR','APT_ERROR',
                            'PIP_ERROR','STARTED','READY','FAILED','REUSED','SEED_OK','LOGIN_OK',
                            'LOGIN_TIMEOUT','NEEDS_LOGIN','COLLECT_OK','UNREACHABLE','EXISTS'):
                    with REPORT.open('a',encoding='utf8') as log:print(code,file=log)
            buf=(buf+chunk).split(b'\n')[-1][-240:]
        rc=proc.wait()
        with REPORT.open('a',encoding='utf8') as log:print('ssh_exit='+str(rc),file=log)
        return rc
