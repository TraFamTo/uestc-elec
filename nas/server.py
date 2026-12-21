"""Single-household HTTPS dashboard and sequential NAS scheduler."""
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Condition, Thread
import ipaddress, hashlib, json, os, ssl, subprocess, time
import weather_service
import common, manual, signin, account
from quote_service import QuoteService

ROOT = Path(__file__).resolve().parent
DATA = Path(os.environ.get('ELEC_DATA', '/data'))
HISTORY = DATA/'history.js'
BOOK = DATA/'manual.local.json'
SETTINGS = DATA/'settings.local.json'
PASS = DATA/'dashboard.key'
LOGIN = DATA/'login.request'
RESULT = DATA/'login.result'
EVENTS = DATA/'collection-events.json'
PAGES = {'/':'index.html','/app.js':'app.js','/style.css':'style.css','/nas.js':'nas.js','/signin.js':'signin.js','/account.js':'account.js',
         '/quote_ui.js':'quote_ui.js','/weather_ui.js':'weather_ui.js',
         '/school':'school.html','/school.js':'school.js',
         '/ledger.js':'ledger.js','/tariff.js':'tariff.js'}
MIME = {'.js':'application/javascript','.css':'text/css','.html':'text/html'}

def atomic(path, value):
    tmp=path.with_suffix(path.suffix+'.tmp')
    tmp.write_text(value,encoding='utf8')
    tmp.replace(path)

def rows():
    if not HISTORY.exists(): return []
    raw=HISTORY.read_text(encoding='utf-8-sig').strip()
    if not raw.startswith('window.elecHistory='):raise ValueError()
    values=json.loads(raw.split('=',1)[1].rstrip(';'))
    if not isinstance(values,list):raise ValueError()
    return values

def rev(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True).encode()).hexdigest()

def formatted(t):
    return datetime.fromtimestamp(t,common.CN).strftime('%Y-%m-%dT%H:%M') if t else None

class Service:
    def __init__(self):
        self.lock=Condition()
        self.config=common.settings(SETTINGS)
        if not common.validate(self.config):raise ValueError('Invalid NAS settings')
        self.config['prompt']=False
        self.screen=signin.Screen()
        self.busy=False
        self.request=False
        self.auth=(DATA/'login.required').exists() or not (DATA/'school.ok').exists()
        self.weather=weather_service.WeatherService(self,DATA)
        self.quote=QuoteService(self,DATA,Path(os.environ.get('ELEC_PROFILE','/profile')))
        self.last=0
        self.fresh=False
        self.loginResult=None
        self.session='expired' if self.auth else 'unknown'
        self.checked=None
        self.events=[]
        try:
            recent=json.loads(EVENTS.read_text(encoding='utf8'))
            if isinstance(recent,list):self.events=recent[-100:]
        except (OSError,ValueError):pass
        self.next=time.time() if self.config['enabled'] else None
        self.status('等待采集' if self.config['enabled'] else '采集已暂停')

    def status(self,text):
        self.message=text
        self.updated=common.now()

    def record(self,source,result,message,started):
        event=dict(time=datetime.now(common.CN).strftime('%Y-%m-%d %H:%M:%S'),
                   source=source,result=result,message=message,
                   seconds=round(time.monotonic()-started,1))
        self.events=(self.events+[event])[-100:]
        try:atomic(EVENTS,json.dumps(self.events,ensure_ascii=False))
        except OSError:print('event log unavailable',flush=True)

    def snapshot(self):
        data=rows()
        book=manual.load(BOOK)
        low=bool(data and self.config['threshold'] and data[-1]['n']<=self.config['threshold']*100)
        message=self.message
        if low:message='余额偏低 · '+message
        return dict(rows=data,book=book,revision=rev(book),config=self.config,busy=self.busy,auth=self.auth,loginActive=self.screen.active,firstLogin=not (DATA/'school.ok').exists(),
                    schoolState=self.session,checked=self.checked,quote=self.quote.state.copy(),weather=self.weather.state(),
                    state=dict(updated=self.updated,next=formatted(self.next),message=message))

    def change(self,path,d):
        if path=='/weather':return self.weather.change(d)
        if path=='/quote':return self.quote.change(d)
        if path=='/signin/stop':
            if self.screen.active:self.screen.cancel.set()
            return 200,{}
        if path=='/signin':
            fresh=d.get('fresh') is True
            if not self.auth and not fresh:return 200,dict(done=True)
            if self.screen.active:
                if d.get('replace') is True or self.screen.stopped():
                    self.screen.cancel.set()
                if self.screen.cancel.is_set():return 200,dict(wait=True)
                return 409,dict(error='另一个窗口正在登录。点击重试可结束旧任务。')
            if self.busy or self.request or LOGIN.exists():return 200,dict(wait=True)
            try:info=self.screen.start()
            except FileExistsError:return 409,dict(error='已有登录窗口，请先关闭。')
            self.fresh=fresh
            self.loginResult=None
            self.request=True
            self.lock.notify_all()
            return 200,info
        if path in ('/signin/state','/signin/cancel'):
            if not self.screen.active:return 200,dict(finished=True,auth=self.auth,success=self.loginResult=='ok')
            if d.get('id')!=self.screen.uid:return 403,{}
            if path=='/signin/cancel':
                self.screen.cancel.set()
                return 200,{}
            self.screen.touch=time.monotonic()
            return 200,dict(ready=self.screen.ready())
        if path=='/manual':
            if d.get('revision')!=rev(manual.load(BOOK)):
                return 409,dict(error='其他设备已修改记录，请重新载入页面后再试。')
            manual.commit(BOOK,d['book'])
            return 200,dict(revision=rev(d['book']))
        if path=='/config':
            if not common.validate(d):raise ValueError()
            d['prompt']=False
            enable=d['enabled'] and not self.config['enabled']
            atomic(SETTINGS,json.dumps(d,ensure_ascii=False))
            self.config=d
            self.next=None if self.busy or not d['enabled'] else time.time()+(0 if enable else 60*d['minutes'])
            if not self.busy:self.status('设置已保存' if d['enabled'] else '采集已暂停')
        elif path=='/refresh':
            if self.busy or self.request or time.monotonic()-self.last<15:
                return 429,dict(error='正在采集或刚刚刷新，请稍候。')
            self.request=True
        else:return 404,{}
        self.lock.notify_all()
        return 200,{}

    def once(self,visible):
        # The browser and the driver are released on every run.
        from collector import collect
        def renewing():
            with self.lock:
                self.renewing=True
                self.status('正在通过学校单点登录验证')
        return collect(visible,self.screen.stopped if self.screen.active else None,
                       fresh=self.fresh,on_sso=renewing)

    def run(self):
        while True:
            with self.lock:
                web=self.screen.active
                visible=LOGIN.exists() or web
                if visible:LOGIN.unlink(missing_ok=True)
                if not (visible or self.request or (self.next and time.time()>=self.next)):
                    self.lock.wait(2 if self.next is None else max(.1,min(2,self.next-time.time())))
                    continue
                source='学校登录' if visible else ('手动刷新' if self.request else '定时采集')
                started=time.monotonic()
                self.renewing=False
                self.busy=True
                self.next=None
                self.request=False
                self.weather.request(self.weather.config,automatic=source=='定时采集')
                self.status('等待学校登录' if visible else '正在刷新')
            failure='采集失败，请查看采集日志'
            try:result,n=self.once(visible)
            except InterruptedError:result,n="cancel",None
            except Exception as e:
                import portal
                if isinstance(e,portal.QueryError):failure=portal.failure(e)
                elif isinstance(e,(KeyError,TypeError,ValueError)):failure='余额数据格式异常'
                elif isinstance(e,OSError):failure='无法访问学校浏览器配置'
                else:failure=('学校登录' if visible else '采集浏览器')+portal.failure(e)
                print('collector error:',type(e).__name__,flush=True)
                result,n='error',None
            with self.lock:
                if result!='cancel':
                    self.session={'ok':'valid','login':'expired'}.get(result,'unknown')
                    self.checked=common.now()
                try:
                    if result=='ok' and type(n) is int:
                        common.save(n,path=HISTORY)
                        (DATA/'school.ok').touch()
                        self.auth=False
                        (DATA/'login.required').unlink(missing_ok=True)
                        self.status('刷新成功')
                    elif result=='login':
                        self.auth=True
                        (DATA/'login.required').touch()
                        self.status('学校登录已失效')
                    elif result=='cancel':self.status('登录已取消，可重新登录')
                    else:self.status(failure)
                    if visible and not web:atomic(RESULT,result)
                except (OSError,ValueError,TypeError,KeyError):
                    self.status('数据写入失败，请检查数据卷')
                    result='error'
                if web:
                    self.loginResult=result
                    self.screen.finish()
                self.fresh=False
                detail='自动登录成功，已刷新余额' if self.renewing and result=='ok' else self.message
                self.record(source,result,detail,started)
                if result=='ok' and self.weather.pending():
                    self.lock.wait_for(lambda:not self.weather.pending(),timeout=5)
                temp=self.weather.for_screen('rand')
                self.last=time.monotonic()
                self.busy=False
                if result in ('ok','login'):
                    self.quote.collected(visible or source=='手动刷新',result=='login')
                self.lock.notify_all()
                if self.config['enabled']:self.next=time.time()+self.config['minutes']*60
                msg=self.message
                ip=self.config['display'] if msg in ('刷新成功','学校登录已失效') else ''
            if ip:
                from rand0 import cast,cast_expired
                cast_started=time.monotonic()
                note=cast_expired(ip) if result=='login' else (cast(ip,DATA,temp) if temp else cast(ip,DATA))
                try:atomic(DATA/'refresh.result',json.dumps(dict(time=common.now(),result=result,cast=note),ensure_ascii=False))
                except OSError:pass
                with self.lock:
                    self.record('RAND 0','ok' if note.endswith('已发送') else 'error',note,cast_started)
                    if self.message==msg:self.status(msg+' · '+note)

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def reply(self,code,obj):
        mime='application/json'
        if isinstance(obj,bytes):
            mime='application/octet-stream'
            body=obj
        elif isinstance(obj,Path):
            mime=MIME[obj.suffix]
            body=obj.read_bytes()
        else:body=json.dumps(obj,ensure_ascii=False).encode()
        self.send_response(code)
        if code==401:self.send_header('WWW-Authenticate','Basic realm="Elec NAS", charset="UTF-8"')
        self.send_header('Content-Type',mime+'; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('X-Frame-Options','DENY')
        policy="default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
        if isinstance(obj,Path) and obj.name in ('school.html','index.html'):
            # noVNC decodes its JPEG and PNG rectangles via local data URLs.
            policy+="; img-src 'self' data:"
        self.send_header('Content-Security-Policy',policy)
        self.send_header('Content-Length',str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def handle_request(self,write):
        if not self.server.account.verify(self.headers.get('Authorization','')):
            return self.reply(401,{})
        path=self.path.split('?',1)[0]
        if write and path=='/signin/display':
            if self.headers.get('X-Elec')!='1' or self.headers.get_content_type()!='application/octet-stream':
                return self.reply(403,{})
            try:size=int(self.headers.get('Content-Length','0'))
            except ValueError:return self.reply(400,{})
            if not 0<=size<=262144:return self.reply(413,{})
            return self.reply(*self.server.service.screen.transfer(
                self.headers.get('X-Session'),self.headers.get('X-Sequence'),self.rfile.read(size)))
        if not write and path.startswith('/novnc/'):
            module=signin.module(path)
            return self.reply(200,module) if module else self.reply(404,{})
        if not write and path=='/favicon.ico':return self.reply(204,b'')
        if not write and path in PAGES:return self.reply(200,ROOT/PAGES[path])
        svc=self.server.service
        try:
            if write:
                if self.headers.get('X-Elec')!='1' or self.headers.get_content_type()!='application/json':
                    return self.reply(403,{})
                length=int(self.headers.get('Content-Length',0))
                if not 0<length<=2_000_000:return self.reply(413,{})
                if path in ('/quote','/weather','/weather/frames') and length>4096:return self.reply(413,{})
                d=json.loads(self.rfile.read(length))
                if type(d)!=dict:raise ValueError()
                if path=='/weather/frames':
                    with svc.lock:level=svc.quote.state.get('level','')
                    code,obj=200,weather_service.frames(d,level)
                elif path=='/account':code,obj=self.server.account.change(d)
                else:
                    with svc.lock:code,obj=svc.change(path,d)
            elif path=='/weather/template':
                code,obj=200,weather_service.template()
            elif path=='/weather':
                with svc.lock:code,obj=200,svc.weather.state()
            elif path=='/quote':
                with svc.lock:code,obj=200,svc.quote.state.copy()
            elif path=='/logs':
                with svc.lock:code,obj=200,dict(events=svc.events[::-1],busy=svc.busy)
            elif path=='/snapshot':
                with svc.lock:code,obj=200,svc.snapshot()
                obj.update(username=self.server.account.name,initial=self.server.account.initial)
            else:return self.reply(404,{})
        except (ValueError,KeyError,TypeError,RecursionError):code,obj=400,dict(error='数据格式异常，未保存。')
        except OSError:code,obj=500,dict(error='无法访问数据卷。')
        self.reply(code,obj)

    def do_GET(self):self.handle_request(False)
    def do_POST(self):self.handle_request(True)

def server(addr,svc,password):
    httpd=ThreadingHTTPServer(addr,Handler)
    httpd.service=svc
    httpd.account=account.Account(PASS,password)
    return httpd

def main():
    os.umask(0o077)
    DATA.mkdir(exist_ok=True)
    cert,key=DATA/'dashboard.crt',DATA/'dashboard.pem'
    host=str(ipaddress.IPv4Address(os.getenv('ELEC_IP','127.0.0.1')))
    if not cert.exists() or not key.exists():
        subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','825',
                        '-subj','/CN=Elec NAS','-addext','subjectAltName=IP:127.0.0.1'+(',IP:'+host if host!='127.0.0.1' else ''),
                        '-keyout',str(key),'-out',str(cert)],stderr=subprocess.DEVNULL,check=True)
    signin.CODE.unlink(missing_ok=True)
    LOGIN.unlink(missing_ok=True)
    svc=Service()
    httpd=server((os.getenv('ELEC_BIND','0.0.0.0'),int(os.getenv('ELEC_PORT','8443'))),svc,None)
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(cert,key)
    httpd.socket=ctx.wrap_socket(httpd.socket,server_side=True)
    svc.quote.start()
    Thread(target=svc.run,daemon=True).start()
    httpd.serve_forever()

if __name__=='__main__':main()
