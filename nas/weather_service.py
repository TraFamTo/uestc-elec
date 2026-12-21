"""Weather for the authenticated NAS dashboard. All mutable state lives on the data volume."""
import base64, io, json, subprocess, sys, time
from threading import Thread
from common import ROOT
import weather_store as ws
import weather_data
from weather_data import REGIONS


def template():
    areas = {p: {c: list(ds) for c,ds in cities.items()} for p,cities in REGIONS.items()}
    return dict(html=(ROOT/'weather_panel.html').read_text(encoding='utf8'), areas=areas, defaults=ws.DEFAULT)


def frames(d, level):
    from quote_card import card as quote_card, battery_label
    from rand0 import card as rand_card

    def png(image):
        buf = io.BytesIO()
        image.save(buf,format="PNG")
        return "data:image/png;base64,"+base64.b64encode(buf.getvalue()).decode()

    data = {k:str(d.get(k,"--"))[:28] for k in ("balance","date","daily","remaining")}
    data["sparse"] = bool(d.get("sparse"))
    shift = d.get("shift")
    data["shift"] = shift if type(shift) in (int,float) and abs(shift)<=100 else 0
    temp = str(d.get("temp","--"))[:10]
    return dict(quote=png(quote_card(dict(data,temperature=temp if d.get("quote") else ""),battery_label(level))),
                rand=png(rand_card(dict(data,temperature=temp if d.get("rand") else ""))))


class WeatherService:
    def __init__(self, host, folder):
        self.host = host
        self.path = folder/'weather.local.json'
        ws.HISTORY = folder/'weather-history.local.jsonl'
        state = ws.read_json(self.path,{})
        self.config = state.get('config',ws.DEFAULT.copy())
        if not ws.validate(self.config,REGIONS):
            self.config = dict(ws.DEFAULT,enabled=False)
            state = {}
        self.data = state.get('data')
        self.error = state.get('error','')
        self.target = self.queued = self.preview = None
        self.cached = False

    def state(self):
        return dict(config=self.config,data=self.data,error=self.error,busy=self.target is not None,
                    cached=self.cached,preview=self.preview)

    def change(self, cmd):
        cfg = cmd.get('config')
        if not ws.validate(cfg,REGIONS):
            return 400,dict(error='地区无效，设置未保存。')
        if cmd.get('op')=='query' and cfg['enabled']:
            if self.target and ws.identity(self.target)!=ws.identity(cfg):
                return 409,dict(error='正在查询其他地区，请稍后重试。')
            self.request(cfg)
            return 200,self.state()
        if cmd.get('op')!='save':
            return 400,dict(error='操作无效。')
        reset = ws.identity(self.config)!=ws.identity(cfg) or self.config['enabled']!=cfg['enabled']
        data,err = (None,'') if reset else (self.data,self.error)
        ws.atomic(self.path,dict(config=cfg,data=data,error=err))
        self.config,self.data,self.error = cfg,data,err
        self.preview = self.queued = None
        if reset or not ws.fresh(data):
            self.request(cfg)
        return 200,dict(self.state(),saved=True)

    def request(self,cfg,automatic=False):
        if not cfg['enabled']:
            return
        if self.target:
            if ws.identity(self.target)!=ws.identity(cfg):
                self.queued = (cfg,automatic)
            return
        self.target = cfg
        self.cached = False
        Thread(target=self.fetch,args=(cfg,automatic),daemon=True).start()

    def fetch(self,cfg,automatic):
        started = time.monotonic()
        # Keep a hard timeout even if a DNS query or slow response stalls.
        try:
            reply = subprocess.run([sys.executable,'-B',str(ROOT/'weather_service.py'),str(self.path.parent.resolve())],
                input=(json.dumps(dict(config=cfg,automatic=automatic))+'\n').encode(),
                cwd=ROOT, capture_output=True,timeout=26,check=True)
            result = json.loads(reply.stdout)
        except subprocess.TimeoutExpired:
            result = dict(error='气象服务响应超时。')
        except (OSError,ValueError,subprocess.SubprocessError):
            result = dict(error='气温查询未完成，请检查 NAS 网络和存储。')
        with self.host.lock:
            self.target = None
            self.cached = result.get('cached',False)
            data,err = result.get('data'),result.get('error','')
            if self.config['enabled'] and ws.identity(cfg)==ws.identity(self.config):
                previous = self.data or {}
                self.data,self.error = data or self.data,err
                self.preview = None
                try:
                    ws.atomic(self.path,dict(config=self.config,data=self.data,error=err))
                    if data and any(previous.get(k)!=data[k] for k in ('at','value')):
                        ws.archive(cfg,data)
                except OSError:
                    self.error = '无法写入 NAS 气象记录。'
                if not self.cached:
                    ok = not self.error and ws.fresh(data)
                    self.host.record('气象服务','ok' if ok else 'error',
                                     self.error or ('气温已更新' if ok else '来源数据已过期'),started)
            else:
                self.preview = dict(config=cfg,data=data,error=err)
            if self.queued:
                queued,self.queued = self.queued,None
                self.request(*queued)
            self.host.lock.notify_all()

    def pending(self):
        return self.config['enabled'] and (self.config['quote'] or self.config['rand']) and (
            self.queued or self.target and ws.identity(self.target)==ws.identity(self.config))

    def for_screen(self,kind):
        if not self.config['enabled'] or not self.config[kind]:
            return ''
        if self.error or not ws.fresh(self.data) or self.pending():
            return '--'
        return '%.1f°C'%self.data['value']


if __name__=='__main__':
    from pathlib import Path
    weather_data.CACHE_PATH = Path(sys.argv[1])/'weather-cache.local.json'
    request = json.load(sys.stdin.buffer)
    print(json.dumps(weather_data.fetch(request['config'],request['automatic'])))
