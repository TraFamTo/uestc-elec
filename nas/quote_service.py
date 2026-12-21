"""One NAS upload queue, one authenticated local store. No cloud I/O under the ledger lock."""
import json, os, secrets, subprocess, time
from pathlib import Path
from threading import Thread
from quote_schedule import Schedule,ACTIONS,EVENTS
from quote_store import defaults
from quote_worker import execute

class NasStore:
    def __init__(self,folder,profile):
        self.path=folder/'quote.gcm'
        self.key=profile/'quote.key'

    def crypt(self,mode,raw):
        import playwright
        node=Path(playwright.__file__).parent/'driver'/('node.exe' if os.name=='nt' else 'node')
        key=self.key.read_bytes()
        if len(key)!=32:raise ValueError('storage key')
        return subprocess.run([str(node),str(Path(__file__).with_name('quote_crypto.js')),mode],
                              input=key+raw,capture_output=True,check=True,timeout=8).stdout

    def save(self,config):
        if not self.key.exists():
            with os.fdopen(os.open(self.key,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600),'wb') as handle:
                handle.write(secrets.token_bytes(32))
        data=self.crypt('seal',json.dumps(config).encode())
        temp=self.path.with_suffix('.gcm.tmp')
        temp.write_bytes(data)
        temp.replace(self.path)

    def read(self):
        if not self.path.exists():return defaults()
        return {**defaults(),**json.loads(self.crypt('open',self.path.read_bytes()))}

    def clear(self):
        self.path.unlink(missing_ok=True)
        self.key.unlink(missing_ok=True)

class QuoteService(Schedule):
    def __init__(self,host,folder,profile):
        self.host,self.folder=host,folder
        self.store=NasStore(folder,profile)
        self.init_schedule()
        self.expired=host.auth
        self.command=None
        self.op=None

    def start(self):
        with self.host.lock:
            if self.store.path.exists():self.run(dict(op='boot'))
        Thread(target=self.loop,daemon=True).start()

    def change(self,cmd):
        if not isinstance(cmd.get('op'),str) or cmd['op'] not in ACTIONS:
            return 400,dict(error='无效的操作。')
        if self.state.get('busy'):return 409,dict(error='正在处理上一项任务，请稍后重试。')
        self.run(cmd)
        return 200,self.state.copy()

    def run(self,cmd):
        if self.state.get('busy'):
            if cmd['op'] in EVENTS:self.pending=cmd['op']
            return
        self.op=cmd['op']
        self.command=cmd
        self.state.update(busy=True,info='正在处理…')
        if self.op=='connect':self.state.update(auth='验证中')
        self.host.lock.notify_all()

    def loop(self):
        lock=self.host.lock
        while True:
            with lock:
                while not self.command:
                    due=self.retry_due or self.due
                    if not due:lock.wait()
                    elif due>time.time():lock.wait(min(60,max(.05,due-time.time())))
                    elif self.host.busy and not self.expired:lock.wait(2)
                    else:self.run(self.wake_command())
                cmd,self.command=self.command,None
                cmd=dict(cmd,temperature=self.host.weather.for_screen('quote'))
            started=time.monotonic()
            try:result=execute(cmd,self.store,self.folder)
            except Exception:result=dict(ok=False,info='操作失败，请重试。',auth='暂时无法验证')
            finally:del cmd
            with lock:
                self.complete_action(result)
                if self.op not in ('boot','off','clear'):
                    self.host.record('Quote/0','ok' if result['ok'] else 'error',result['info'],started)
                pending,self.pending=self.pending,None
                if pending and self.state.get('auto'):self.run(dict(op=pending))
