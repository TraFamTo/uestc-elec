"""Short-lived QtWebEngine window. No scheduler, credentials or network access."""
import sys,json,tempfile
import manual
from pathlib import Path
from threading import Thread
from PySide6.QtCore import QObject,QTimer,Signal,Slot,QUrl,QSettings
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWebEngineCore import QWebEngineSettings
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWidgets import QApplication,QFileDialog
from common import ROOT,HISTORY,DEFAULTS,rows,send,messages,validate
from tray_icon import application

class Window(QWebEngineView):
    closing=False

    def closeEvent(self,event):
        QSettings().setValue('dashboardGeometry',self.saveGeometry())
        if not self.closing and self.isVisible() and self.keepView:
            self.closing=True
            self.hide()
            event.ignore()
            self.page().runJavaScript("window.saveView?.()",self.remember)
            QTimer.singleShot(800,QApplication.instance().quit)
            return
        super().closeEvent(event)

    def remember(self,view):
        if isinstance(view,str) and len(view)<8192:send(action='remember',view=view)
        QApplication.instance().quit()

class Dashboard(QObject):
    changed=Signal(str)
    quoteChanged=Signal(str)
    weatherChanged=Signal(str)
    incoming=Signal(dict)
    def __init__(self,app,test=False):
        super().__init__()
        self.app=app
        self.test=test
        self.temp=tempfile.TemporaryDirectory(prefix='elec-ui-') if test else None
        self.manual_path=(Path(self.temp.name) if test else ROOT)/'manual.local.json'
        self.manual_error=None
        try:
            self.book=manual.load(self.manual_path)
        except (OSError,ValueError,TypeError):
            self.book=None
            self.manual_error='无法读取手动账本，请检查 manual.local.json。暂停写入以保留原始数据。'
        self.config=DEFAULTS.copy()
        self.state=None
        self.previous=None
        self.restore=None
        self.busy=False
        self.quote_status={}
        self.weather_status={}
        self.school={}
        self.win=Window()
        self.win.keepView=not test
        self.win.setWindowTitle('宿舍电费 · 清水河')
        self.win.resize(1100,800)
        self.win.setMinimumSize(700,520)
        geometry=QSettings().value('dashboardGeometry')
        if geometry and not test:self.win.restoreGeometry(geometry)
        profile=self.win.page().profile()
        profile.downloadRequested.connect(self.download)
        self.win.settings().setAttribute(QWebEngineSettings.LocalContentCanAccessRemoteUrls,False)
        self.channel=QWebChannel(self)
        self.channel.registerObject('desktop',self)
        self.win.page().setWebChannel(self.channel)
        self.incoming.connect(self.receive)
        self.win.load(QUrl.fromLocalFile(str(ROOT/'index.html')))

    def show(self):
        if self.win.isMinimized():self.win.showNormal()
        else:self.win.show()
        self.win.raise_()
        self.win.activateWindow()

    def download(self,request):
        dest,_=QFileDialog.getSaveFileName(self.win,'保存记录',request.downloadFileName(),'CSV (*.csv)')
        if dest:
            request.setDownloadDirectory(str(Path(dest).parent))
            request.setDownloadFileName(Path(dest).name)
            request.accept()
        else:request.cancel()

    @Slot(result=str)
    def snapshot(self):
        return self.packet(True)

    def packet(self,full=False):
        data=dict(config=self.config,busy=self.busy,state=self.state,**self.school)
        stamp=HISTORY.stat().st_mtime_ns if HISTORY.exists() else 0
        if full:
            data['book']=self.book
            data['bookError']=self.manual_error
        if full or stamp!=self.previous:
            data['rows']=rows()
            self.previous=stamp
        if self.restore:data['restore']=self.restore
        return json.dumps(data,ensure_ascii=False)


    @Slot(dict)
    def receive(self,packet):
        if packet.get('action')=='quit':
            self.win.close()
        elif packet.get('action')=='show':
            self.show()
        elif 'weather' in packet:
            self.weather_status=packet['weather']
            self.weatherChanged.emit(self.weatherSnapshot())
        elif 'quote' in packet:
            self.quote_status=packet['quote']
            self.quoteChanged.emit(self.quoteSnapshot())
        elif 'config' in packet:
            if packet.get('view'):self.restore=packet['view']
            self.state=packet['state']
            self.school=packet.get('school',{})
            self.config=packet['config']
            self.busy=packet['busy']
            self.changed.emit(self.packet())

    def listen(self):
        try:
            for packet in messages():self.incoming.emit(packet)
        finally:self.incoming.emit(dict(action='quit'))

    @Slot(result=str)
    def quoteSnapshot(self):
        return json.dumps(self.quote_status,ensure_ascii=False)

    @Slot(result=str)
    def weatherSnapshot(self):
        return json.dumps(self.weather_status,ensure_ascii=False)

    @Slot(result=str)
    def weatherTemplate(self):
        import weather_store as store
        regions=store.read_json(store.REGION_FILE,{})
        areas={p:{c:list(d) for c,d in cities.items()} for p,cities in regions.items()}
        return json.dumps(dict(areas=areas,defaults=store.DEFAULT,
             html=(ROOT/"weather_panel.html").read_text(encoding="utf8")),ensure_ascii=False)

    @Slot(str)
    def weatherAction(self,payload):
        if not self.test and len(payload)<1024:
            cmd=json.loads(payload)
            if isinstance(cmd,dict) and cmd.get("op") in ("query","save"):
                send(action="weather",cmd=cmd)

    @Slot(str,result=str)
    def weatherFrames(self,payload):
        # Render with the same functions as the devices, with no API or device call.
        import io,base64
        from quote_card import card as quote_card,battery_label
        from rand0 import card as rand_card
        if len(payload)>1200:return "{}"
        d=json.loads(payload)
        data={k:str(d.get(k,"--"))[:28] for k in ("balance","date","daily","remaining")}
        data["sparse"]=bool(d.get("sparse"))
        data["shift"]=d.get("shift",0)
        def png(frame):
            buf=io.BytesIO()
            frame.save(buf,format="PNG")
            return "data:image/png;base64,"+base64.b64encode(buf.getvalue()).decode()
        temp=str(d.get("temp","--"))[:10]
        return json.dumps(dict(
            quote=png(quote_card(dict(data,temperature=temp if d.get("quote") else ""),
                       battery_label(self.quote_status.get("level","")))),
            rand=png(rand_card(dict(data,temperature=temp if d.get("rand") else "")))))

    @Slot(str)
    def schoolCommand(self,action):
        if not self.test and action in ('reauth','cancelLogin'):send(action=action)

    @Slot(str)
    def quoteAction(self,payload):
        if not self.test and len(payload)<4096:
            send(action='quote',cmd=json.loads(payload))

    @Slot(str,result=str)
    def saveManual(self,payload):
        if self.manual_error:return self.manual_error
        try:
            data=json.loads(payload)
            if manual.load(self.manual_path)!=self.book:
                return '账本已在其他窗口更改，请重新打开看板。'
            manual.commit(self.manual_path,data)
            self.book=data
            return ''
        except (ValueError,TypeError,OSError):
            return '未保存。请检查记录和项目目录写入权限后重试。'

    @Slot(str)
    def configure(self,payload):
        data=json.loads(payload)
        if not validate(data):return
        if self.test:
            self.config=data
            self.changed.emit(self.snapshot())
        else: send(action='configure',config=data)

    @Slot()
    def refresh(self):
        if self.test:
            self.state=dict(message='测试刷新成功',updated='2000-01-01T00:00',next=None)
            self.changed.emit(self.snapshot())
        else: send(action='refresh')

def main():
    app=application()
    app.setQuitOnLastWindowClosed(True)
    if '--test-window' in sys.argv:app.setApplicationName('UestcElecTest')
    ui=Dashboard(app)
    if '--test-window' in sys.argv:
        ui.win.move(-12000,-12000)
        ui.win.show()
    else:ui.show()
    Thread(target=ui.listen,daemon=True).start()
    ui.win.loadFinished.connect(lambda ok:send(action='ready',ok=ok))
    app.exec()

if __name__=='__main__':main()
