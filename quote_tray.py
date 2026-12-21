"""Quote/0 sends on collection. Child processes decrypt the key only when needed."""
import time
from PySide6.QtCore import QObject,QTimer
from quote_store import location

from quote_schedule import Schedule,ACTIONS,EVENTS

class QuoteTray(QObject,Schedule):
    def __init__(self,host,child):
        super().__init__(host)
        self.host=host
        self.child=child
        self.job=None
        self.init_schedule()
        self.clock=QTimer(self)
        self.clock.setSingleShot(True)
        self.clock.timeout.connect(self.tick)
        self.watch=QTimer(self)
        self.watch.setSingleShot(True)
        self.watch.timeout.connect(self.timeout)
        if not host.test and location().exists():self.run(dict(op='boot'))

    def notify(self):
        self.update_next()
        if self.host.ui:self.host.ui.send(quote=self.state)

    def run(self,cmd):
        if self.host.closing or self.host.test:return
        op=cmd.get('op')
        if self.job:
            if op in EVENTS:self.pending=op
            else:self.notify()
            return
        self.clock.stop()
        self.started=time.monotonic()
        self.op=op
        self.result=None
        self.state.update(busy=True,info='正在处理…')
        if op=='connect':self.state.update(auth='验证中')
        self.notify()
        self.job=self.child(self,'quote_worker.py',[],self.receive,self.end)
        self.job.start()
        if hasattr(self.host,"weather") and op in (*EVENTS,"send"):
            cmd=dict(cmd,temperature=self.host.weather.for_screen("quote"))
        self.job.send(**cmd)
        self.watch.start(70000)

    def receive(self,msg):
        self.result=msg

    def timeout(self):
        if self.job:self.job.kill()

    def end(self,code):
        self.watch.stop()
        self.job=None
        if self.host.closing:
            self.host.finish()
            return
        result=self.result or dict(ok=False,info='操作未完成，请重新验证。',auth='暂时无法验证')
        self.complete_action(result)
        if self.op not in ('boot','off','clear') and hasattr(self.host,'record'):
            self.host.record('Quote/0','ok' if result.get('ok') else 'error',result['info'],self.started)
        self.notify()
        if self.pending and self.state.get('auto'):
            op,self.pending=self.pending,None
            self.run(dict(op=op))
        else:
            self.pending=None
            self.tick()

    def tick(self):
        if not self.due or self.host.closing or self.job:return
        remaining=(self.retry_due or self.due)-time.time()
        if remaining>0:
            self.clock.start(max(50,min(60000,round(remaining*1000))))
        elif self.host.job and not self.expired:self.clock.start(3000)
        else:self.run(self.wake_command())

    def stop(self):
        self.clock.stop()
        self.pending=None
        if self.job:self.job.kill()
