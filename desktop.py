"""Resident tray. WebEngine and Playwright only run in disposable child processes."""
import sys,json,time,os,hashlib
from pathlib import Path
from datetime import datetime
from PySide6.QtCore import QObject,QTimer,QLockFile,QProcess,Qt,Slot
from PySide6.QtNetwork import QLocalSocket,QLocalServer
from PySide6.QtWidgets import QSystemTrayIcon,QMenu
from tray_icon import application
from weather_tray import WeatherTray
from quote_tray import QuoteTray,ACTIONS
from common import ROOT,SETTINGS,DEFAULTS,CN,now,rows,save,write_js,validate,settings

PIPE='UestcElec-'+hashlib.sha256(str(ROOT).lower().encode()).hexdigest()[:18]
PYTHON=Path(sys.executable).with_name('pythonw.exe')
EVENTS=ROOT/'collection-events.local.json'

class Child(QProcess):
    def __init__(self,parent,script,args,receive,complete):
        super().__init__(parent)
        self.receive=receive
        self.complete=complete
        self.pending=b''
        self.done=False
        self.readyReadStandardOutput.connect(self.drain)
        self.readyReadStandardError.connect(self.readAllStandardError)
        self.finished.connect(self.ended)
        self.errorOccurred.connect(self.failed)
        self.setWorkingDirectory(str(ROOT))
        self.setProgram(str(PYTHON))
        self.setArguments(['-X','utf8','-u',str(ROOT/script),*args])

    def send(self,**packet):
        if self.state()!=QProcess.NotRunning:
            self.write((json.dumps(packet)+'\n').encode('ascii'))

    def drain(self):
        self.pending+=bytes(self.readAllStandardOutput())
        while b'\n' in self.pending:
            line,self.pending=self.pending.split(b'\n',1)
            try:msg=json.loads(line)
            except ValueError:continue
            if isinstance(msg,dict):self.receive(msg)

    def failed(self,error):
        if error==QProcess.FailedToStart:self.ended(-1)

    def ended(self,code,*args):
        if self.done:return
        self.done=True
        self.drain()
        self.complete(code)
        self.deleteLater()

class Host(QObject):
    def __init__(self,app,test=False,manual_start=False):
        super().__init__()
        self.app=app
        self.test=test
        self.config=DEFAULTS.copy()
        if SETTINGS.exists() and not test:
            try:
                self.config=settings(SETTINGS)
            except (OSError,ValueError):pass
        self.ui=self.job=self.caster=None
        self.school=dict(schoolState='unknown',checked=None,loginActive=False,auth=False,firstLogin=False,events=[])
        if not test:
            try:
                events=json.loads(EVENTS.read_text(encoding='utf8'))
                if isinstance(events,list):self.school['events']=events[:100]
            except (OSError,ValueError):pass
        self.pending_display=None
        self.due=None
        self.view=None
        self.closing=self.notified=self.loaded=False
        self.message='等待采集' if self.config['enabled'] else '自动采集已暂停'
        if manual_start and self.config['enabled']:self.message='本地测试 · 手动刷新后恢复采集'
        data=rows()
        self.last=data[-1]['n'] if data else None
        self.tray=QSystemTrayIcon(app.windowIcon(),self)
        self.menu=QMenu()
        self.menu.addAction('打开电费看板',self.show)
        self.action=self.menu.addAction('刷新余额',self.refresh)
        self.menu.addSeparator()
        self.menu.addAction('退出',self.quit)
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(self.activate)
        self.timer=QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.tick)
        self.weather=WeatherTray(self,Child)
        self.deferred_cast=None
        self.cast_wait=QTimer(self)
        self.cast_wait.setSingleShot(True)
        self.cast_wait.timeout.connect(self.release_casts)
        self.quote=QuoteTray(self,Child)
        self.publish()
        if not test:
            self.tray.show()
            if manual_start:QTimer.singleShot(400,self.weather.request)
            if self.config['enabled'] and not manual_start:QTimer.singleShot(350,lambda:self.refresh(False))

    def tick(self):
        if self.closing or self.due is None:return
        left=self.due-time.time()
        if left<=0:self.refresh(False)
        else:
            # A single in-memory wake per minute at most to account for PC sleep.
            self.timer.start(min(60000,max(50,round(left*1000))))

    def schedule(self):
        self.timer.stop()
        self.due=time.time()+60*self.config['minutes'] if self.config['enabled'] else None
        self.tick()

    def activate(self,reason):
        if reason in (QSystemTrayIcon.Trigger,QSystemTrayIcon.DoubleClick):self.show()

    def show(self):
        if self.closing:return
        if self.ui:
            self.ui.send(action='show')
            return
        self.loaded=False
        self.ui=Child(self,'dashboard.py',['--test-window'] if self.test else [],self.incoming,self.closed)
        self.ui.started.connect(self.initial)
        self.ui.start()

    def initial(self):
        self.ui.send(config=self.config,busy=self.job is not None,state=self.state,view=self.view,school=self.school)
        self.quote.notify()
        self.weather.notify()

    def notify(self):
        if self.ui:self.ui.send(config=self.config,busy=self.job is not None,state=self.state,school=self.school)

    def record(self,source,result,message,started):
        event=dict(time=datetime.now(CN).strftime('%Y-%m-%d %H:%M:%S'),source=source,
                   result=result,message=message,seconds=round(time.monotonic()-started,1))
        events=self.school['events']=[event]+self.school['events'][:99]
        if not self.test:
            try:
                temp=EVENTS.with_suffix('.tmp')
                temp.write_text(json.dumps(events,ensure_ascii=False),encoding='utf8')
                temp.replace(EVENTS)
            except OSError:self.tray.showMessage('采集日志','无法保存日志，请检查目录写入权限')
        self.notify()

    def incoming(self,msg):
        if self.closing:return
        if msg.get('action')=='refresh':self.refresh()
        elif msg.get('action')=='reauth':self.refresh(True,True)
        elif msg.get('action')=='cancelLogin' and self.job and self.school['loginActive']:
            self.job.send(action='stop')
        elif msg.get('action')=='weather':self.weather.command(msg.get('cmd'))
        elif msg.get('action')=='quote' and msg.get('cmd',{}).get('op') in ACTIONS:
            self.quote.run(msg['cmd'])
        elif msg.get('action')=='remember' and isinstance(msg.get('view'),str):
            self.view=msg['view'][:8192]
        elif msg.get('action')=='ready':self.loaded=bool(msg.get('ok'))
        elif msg.get('action')=='configure':
            d=msg.get('config')
            if not validate(d):return
            if not self.test:
                try:
                    tmp=SETTINGS.with_suffix('.tmp')
                    tmp.write_text(json.dumps(d,ensure_ascii=False),encoding='utf8')
                    tmp.replace(SETTINGS)
                except OSError:
                    self.tray.showMessage('电费设置','无法保存，请检查目录权限')
                    return
            was=self.config['enabled']
            self.config=d
            self.notified=False
            if not self.job:
                self.schedule()
                self.message='设置已保存'
            self.publish()
            if not was and d['enabled']:self.refresh()

    def closed(self,code):
        self.ui=None
        self.loaded=False
        if self.closing:self.finish()
        elif code:self.tray.showMessage('电费看板','窗口已意外关闭，可以点击图标重新打开')

    def publish(self):
        msg=self.message
        if not self.config['enabled'] and not self.job and '暂停' not in msg:msg+=' · 已暂停'
        self.state=dict(message=msg,updated=now(),next=datetime.fromtimestamp(self.due,CN).strftime('%Y-%m-%dT%H:%M') if self.due else None)
        if not self.test:write_js(ROOT/'state.js','elecState',self.state)
        balance=('%.2f 元'%(self.last/100)) if self.last is not None else '等待采集'
        self.tray.setToolTip(self.config['room']+' 宿舍  '+balance+'\n'+msg)
        self.action.setEnabled(not self.job and not self.closing)
        self.notify()

    @Slot()
    def refresh(self,manual=True,fresh=False):
        if self.job or self.closing:return
        self.release_casts()
        self.manual_refresh=manual
        self.started=time.monotonic()
        self.source='学校登录' if fresh else ('手动刷新' if manual else '定时采集')
        self.renewing=False
        self.school['loginActive']=fresh
        self.due=None
        self.timer.stop()
        self.result={}
        args=['--prompt'] if self.config['prompt'] and not self.test else []
        if fresh:args=['--fresh']
        self.job=Child(self,'worker.py',args,self.received,self.complete)
        self.message='等待学校登录' if fresh else '正在刷新'
        self.publish()
        self.job.start()
        self.weather.request(automatic=not manual)

    def received(self,msg):
        if self.closing:return
        if msg.get('renewing'):
            self.renewing=True
            self.message='正在通过学校单点登录验证'
            self.publish()
        elif msg.get('waiting'):
            self.school.update(loginActive=True,auth=True,schoolState='expired',checked=now())
            self.record(self.source,'login','学校登录已失效',self.started)
            self.source='学校登录'
            self.started=time.monotonic()
            self.cast(True)
            self.quote.collected(False,True)
            self.message='等待学校登录'
            self.publish()
        elif 'message' in msg:self.result=msg

    def complete(self,code):
        self.job=None
        if self.closing:
            self.finish()
            return
        self.message=self.result.get('message','采集未完成，请检查网络或登录')
        n=self.result.get('value')
        self.school['loginActive']=False
        result='error'
        if self.result.get('cancelled'):result='cancel'
        elif self.source!='学校登录' or not self.school['auth']:
            self.school.update(schoolState='unknown',checked=now())
        if code==0 and type(n)==int:
            try:
                if not self.test:save(n)
                self.last=n
                self.school.update(schoolState='valid',auth=False,checked=now())
                result='ok'
                self.deferred_cast=self.manual_refresh
                if self.weather.job and self.weather.config['enabled'] and (self.weather.config['quote'] or self.weather.config['rand']):
                    self.cast_wait.start(4000)
                else:self.release_casts()
                low=self.config['threshold']>0 and n<=self.config['threshold']*100
                if low and not self.notified and not self.test:
                    self.tray.showMessage('宿舍电费余额较低','剩余 %.2f 元'%(n/100))
                self.notified=low
            except (OSError,ValueError,TypeError,KeyError):
                self.message='无法保存，请检查数据文件'
                result='error'
        elif self.result.get('expired'):
            self.school.update(schoolState='expired',auth=True,checked=now())
            result='login'
            self.cast(True)
            self.quote.collected(False,True)
        detail='自动登录成功，已刷新余额' if self.renewing and result=='ok' and self.source!='学校登录' else self.message
        self.record(self.source,result,detail,self.started)
        self.schedule()
        self.publish()

    def release_casts(self):
        if self.deferred_cast is None or self.closing:return
        self.cast_wait.stop()
        manual,self.deferred_cast=self.deferred_cast,None
        self.quote.collected(manual)
        self.cast(False)

    def cast(self,expired):
        if self.test or not self.config['display']:return
        if self.caster:
            self.pending_display=expired
            return
        self.display_start=time.monotonic()
        args=['--expired'] if expired else ['--temperature',self.weather.for_screen('rand')]
        self.caster=Child(self,'rand0.py',args,self.on_display,self.end_display)
        self.caster.start()

    def on_display(self,msg):
        if msg.get('display') and not self.closing:
            self.record('RAND 0','ok' if msg['display'].endswith('已发送') else 'error',msg['display'],self.display_start)
        if msg.get('display') and not self.closing and not self.job and self.message=='刷新成功':
            self.message+=' · '+msg['display']
            self.publish()

    def end_display(self,code):
        self.caster=None
        if self.closing:self.finish()
        elif self.pending_display is not None:
            expired,self.pending_display=self.pending_display,None
            self.cast(expired)

    def quit(self):
        if self.closing:return
        self.closing=True
        self.cast_wait.stop()
        self.weather.stop()
        self.quote.stop()
        self.timer.stop()
        self.due=None
        if self.ui:self.ui.send(action='quit')
        if self.job:self.job.send(action='stop')
        self.finish()

    def finish(self):
        if self.ui or self.job or self.caster or self.quote.job or self.weather.job:return
        self.message='已退出'
        self.publish()
        self.tray.hide()
        self.app.quit()

    def accept(self):
        while self.server.hasPendingConnections():
            client=self.server.nextPendingConnection()
            client.disconnected.connect(client.deleteLater)
            client.readyRead.connect(lambda c=client:self.command(c))
            if client.canReadLine():self.command(client)

    def command(self,client):
        if not client.canReadLine():return
        cmd=bytes(client.readLine(32)).strip()
        client.write(b'ok\n')
        client.flush()
        client.disconnectFromServer()
        if cmd==b'show':self.show()
        elif cmd==b'stop':self.quit()

def signal_tray(command):
    socket=QLocalSocket()
    socket.connectToServer(PIPE)
    if not socket.waitForConnected(1500):return False
    socket.write(command+b'\n')
    socket.flush()
    if socket.bytesToWrite():socket.waitForBytesWritten(1000)
    if not socket.canReadLine():socket.waitForReadyRead(2000)
    ok=bytes(socket.readLine(16)).strip()==b'ok'
    socket.disconnectFromServer()
    return ok

def main():
    app=application()
    if '--stop' in sys.argv:
        signal_tray(b'stop')
        return
    lock=QLockFile(str(ROOT/'desktop.lock'))
    lock.setStaleLockTime(0)
    if not lock.tryLock(100):
        if not signal_tray(b'show'):
            time.sleep(0.25)
            signal_tray(b'show')
        return
    host=Host(app,manual_start='--manual-start' in sys.argv)
    host.server=QLocalServer(host)
    host.server.setSocketOptions(QLocalServer.UserAccessOption)
    host.server.newConnection.connect(host.accept)
    if not host.server.listen(PIPE):
        raise RuntimeError('无法建立本机托盘连接')
    if '--tray' not in sys.argv or not QSystemTrayIcon.isSystemTrayAvailable():host.show()
    app.exec()
    host.server.close()
    lock.unlock()

if __name__=='__main__':main()
