"""Coordinates one short-lived weather request at a time, independently of the ledger."""
import time
from PySide6.QtCore import QObject,QTimer
import weather_store as ws


class WeatherTray(QObject):
    def __init__(self,host,child):
        super().__init__(host)
        self.host,self.child=host,child
        state={} if host.test else ws.read_json(ws.FILE,{})
        self.config=state.get("config",ws.DEFAULT.copy())
        if not ws.validate(self.config):
            self.config=dict(ws.DEFAULT,enabled=False)
            state={}
        self.data=state.get("data")
        self.error=state.get("error","")
        self.job=self.queued=self.packet=None
        self.draft=None
        self.watch=QTimer(self)
        self.watch.setSingleShot(True)
        self.watch.timeout.connect(self.timeout)

    def notify(self,**extra):
        if not self.host.ui:return
        packet=dict(config=self.config,data=self.data,error=self.error,
                    busy=self.job is not None,preview=self.draft)
        self.host.ui.send(weather={**packet,**extra})

    def persist(self):
        if not self.host.test:
            ws.atomic(ws.FILE,dict(config=self.config,data=self.data,error=self.error))

    def command(self,cmd):
        if not isinstance(cmd,dict):return
        cfg=cmd.get("config")
        if not ws.validate(cfg):
            self.notify(warning="地区无效，设置未保存。")
            return
        if cmd.get("op")=="query":
            self.request(cfg=cfg)
        elif cmd.get("op")=="save":
            old=self.config,self.data,self.error
            changed=ws.identity(self.config)!=ws.identity(cfg) or self.config["enabled"]!=cfg["enabled"]
            self.config=cfg
            if changed:self.data,self.error=None,""
            try:self.persist()
            except OSError:
                self.config,self.data,self.error=old
                self.notify(warning="气象设置未保存，请检查文件权限。")
                return
            self.draft=None
            self.queued=None
            self.notify(saved=True)
            if cfg["enabled"] and (changed or not ws.fresh(self.data)):
                self.request()
            if not cfg["enabled"]:
                self.host.release_casts()

    def request(self,automatic=False,cfg=None):
        if self.host.closing or self.host.test:return
        cfg=cfg or self.config
        if not cfg["enabled"]:return
        if self.job:
            if ws.identity(self.target)!=ws.identity(cfg):
                self.queued=(automatic,cfg)
            return
        self.started=time.monotonic()
        self.target=cfg
        self.packet=None
        self.job=self.child(self,"weather_data.py",[],self.receive,self.end)
        self.job.start()
        self.job.send(config=cfg,automatic=automatic)
        self.watch.start(26000)
        self.notify()

    def receive(self,packet):
        self.packet=packet

    def timeout(self):
        if self.job:
            self.packet={"error":"气象服务响应超时。"}
            self.job.kill()

    def end(self,code):
        self.watch.stop()
        self.job=None
        if self.host.closing:
            self.host.finish()
            return
        reply=self.packet or {"error":"气象查询未完成。"}
        err=reply.get("error","")
        data=reply.get("data")
        cached=reply.get("cached",False)
        if self.config["enabled"] and ws.identity(self.target)==ws.identity(self.config):
            previous=self.data
            self.error=err
            if data:self.data=data
            self.draft=None
            try:
                if data and (not previous or (previous["at"],previous["value"])!=(data["at"],data["value"])):
                    ws.archive(self.config,data)
                self.persist()
            except OSError:
                self.error="无法写入本地气象记录。"
            if not cached:
                result=self.error or ("来源数据已过期" if not ws.fresh(data) else "气温已更新")
                self.host.record("气象服务","ok" if not self.error and ws.fresh(data) else "error",result,self.started)
            self.host.release_casts()
        else:
            self.draft=dict(config=self.target,data=data,error=err)
        self.notify(cached=cached)
        if self.queued:
            args,self.queued=self.queued,None
            self.request(*args)

    def for_screen(self,kind):
        if not self.config["enabled"] or not self.config[kind]:
            return ""
        if self.error or not ws.fresh(self.data) or (self.job and ws.identity(self.target)==ws.identity(self.config)):
            return "--"
        return "%.1f°C"%self.data["value"]

    def stop(self):
        self.watch.stop()
        self.queued=None
        if self.job:self.job.kill()
