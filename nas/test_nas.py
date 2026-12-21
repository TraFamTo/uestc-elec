"""Exercise a temporary NAS against isolated data. No access to either real device."""
from pathlib import Path
import tempfile,os,sys,json,subprocess
if __name__=='__main__' and len(sys.argv)==1:
    from deploy import source
    import common
    def snapshot():
        from datetime import datetime,timedelta
        now=datetime.now(common.CN)
        return dict(rows=[dict(kind='balance',time=(now-timedelta(hours=5-i)).strftime('%Y-%m-%dT%H:%M'),n=5000-i*25,source='portal') for i in range(4)],
                    book=dict(rows=[],dismissed=[]),config=common.DEFAULTS.copy())

def verify():
    import server,seed,common,manual,rand0,threading,http.client,time,base64,account
    from unittest.mock import patch
    data=json.loads(sys.stdin.buffer.read())
    seed.seed(data)
    seed.seed(data)
    assert server.rows()==data['rows'] and manual.load(server.BOOK)==data['book']
    try:seed.seed(dict(data,rows=[]))
    except SystemExit:pass
    else:raise AssertionError('should refuse to replace')
    assert server.rows()==data['rows']
    print('verified existing readings and manual rows',len(data['rows']),len(data['book']['rows']))
    raw=rand0.card(rand0.summary(server.DATA))
    assert raw.mode=='1' and raw.size==(200,200) and len(raw.tobytes())==5000
    for ip in ['127.0.0.1','localhost','8.8.8.8','10.0.0.3/a','10.10.10.128:81','10.10.010.10','10.10.10.255']:
        assert not common.valid_display(ip)
    server.signin.CODE=server.DATA/'vnc-code-test'
    svc=server.Service()
    svc.quote.start()
    svc.once=lambda visible:('ok',data['rows'][-1]['n'])
    svc.config['enabled']=False
    svc.config['display']='10.10.10.128'
    def basic(name,pwd):return 'Basic '+base64.b64encode((name+':'+pwd).encode()).decode()
    key=server.DATA/'dashboard.key'
    service=server.server(('127.0.0.1',0),svc,None)
    password=key.read_text()
    initial=basic('elec',password)
    assert len(password)>=24 and service.account.initial and account.Account(key).verify(initial)
    assert not service.account.verify(basic('elec','temporary-test'))
    assert service.account.verify(initial)
    threading.Thread(target=service.serve_forever,daemon=True).start()
    def call(path,d=None,auth=True,marker=True):
        c=http.client.HTTPConnection(*service.server_address,timeout=3)
        headers={'Content-Type':'application/json'}
        if marker:headers['X-Elec']='1'
        if auth:headers['Authorization']=initial if auth is True else auth
        c.request('GET' if d is None else 'POST',path,None if d is None else json.dumps(d),headers)
        r=c.getresponse()
        msg=r.read()
        c.close()
        return r.status,msg
    assert call('/',auth=False)[0]==401
    assert call('/snapshot',auth=False)[0]==401
    for endpoint in ('/weather','/weather/template','/weather_ui.js'):
        assert call(endpoint,auth=False)[0]==401
        assert call(endpoint)[0]==200
    assert call('/weather/frames',{},auth=False)[0]==401
    assert call('/weather/frames',{},marker=False)[0]==403
    assert call('/weather',dict(op='save',config={}))[0]==400
    assert call('/logs',auth=False)[0]==401
    assert call('/quote',auth=False)[0]==401
    assert call('/quote',dict(op='clear'),marker=False)[0]==403
    assert call('/quote',dict(op='timer'))[0]==400
    assert call('/quote_ui.js')[0]==200
    assert call('/quote.gcm')[0]==404
    assert json.loads(call('/logs')[1])['events']==[]
    assert call('/signin',{'fresh':True},marker=False)[0]==403
    assert call('/dashboard.key')[0]==404
    assert call('/history.js')[0]==404
    assert b'nas.js' in call('/')[1]
    for path in ('/','/school','/school.js'):
        c=http.client.HTTPConnection(*service.server_address,timeout=3)
        c.request('GET',path,headers={'Authorization':initial})
        r=c.getresponse()
        assert r.status==200
        policy=r.getheader('Content-Security-Policy')
        assert ("img-src 'self' data:" in policy)==(path in ('/','/school'))
        r.read()
        c.close()
    svc.auth=True
    session=json.loads(call('/signin',{})[1])
    assert call('/signin',{})[0]==409
    assert call('/signin/cancel',{'id':'stale'})[0]==403
    assert not svc.screen.stopped()
    svc.screen.sequence=1
    svc.screen.touch-=13
    assert svc.screen.stopped()
    assert json.loads(call('/signin',{'replace':True})[1])['wait']
    assert svc.screen.cancel.is_set()
    svc.screen.finish()
    svc.request=False
    assert json.loads(call('/signin',{})[1])['id']!=session['id']
    assert call('/signin/cancel',{'id':session['id']})[0]==403
    assert call('/signin/stop',{})[0]==200 and svc.screen.cancel.is_set()
    svc.screen.finish()
    svc.request=False
    print('PASS login image policy, lost tab, retry, old tab isolation and cancel')
    assert call('/refresh',{},marker=False)[0]==403
    state=json.loads(call('/snapshot')[1])
    assert state['rows']==data['rows'] and state['book']==data['book']
    assert call('/config',dict(svc.config,display='8.8.8.8'))[0]==400
    assert call('/config',dict(svc.config,display='10.10.10.127'))[0]==200
    if os.getenv('ELEC_UI_TEST'):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser=pw.chromium.launch(channel='msedge',headless=True)
            page=browser.new_page(http_credentials={'username':'elec','password':password})
            page.set_default_timeout(5000)
            base='http://127.0.0.1:'+str(service.server_port)+'/'
            page.add_init_script("window.open=()=>{window.openCalled=true;return sessionStorage.blank?{closed:false}:null}")
            page.goto(base)
            page.wait_for_selector('#chart svg')
            assert page.inner_text('#balance')==format(data['rows'][-1]['n']/100,'.2f')
            assert page.is_visible('#schoolNotice')
            def finish(panel):
                panel.wait_for_selector('#schoolStatus')
                panel.wait_for_function("()=>document.querySelector('#schoolStatus').textContent.length>0")
                for _ in range(50):
                    if svc.screen.active:break
                    panel.wait_for_timeout(40)
                assert svc.screen.active and server.signin.CODE.exists()
                panel.click('#return')
                page.wait_for_timeout(350)
                assert svc.screen.cancel.is_set()
                svc.screen.finish()
                svc.request=False
                assert not page.is_visible('#schoolWindow')
            finish(page)
            assert page.url==base and len(page.context.pages)==1 and not page.evaluate('window.openCalled')
            page.click('#schoolNotice .primary')
            finish(page)
            # Exercise the direct browser branch on the local test address.
            script=call('/signin.js')[1].replace(b"location.hostname!=='127.0.0.1'",b'true')
            page.route('**/signin.js',lambda r:r.fulfill(body=script,content_type='application/javascript'))
            page.goto(base)
            finish(page)
            assert page.evaluate('window.openCalled')
            page.evaluate('sessionStorage.blank=1')
            page.goto(base)
            page.wait_for_selector('#schoolWindow',timeout=7000)
            finish(page)
            desktop=browser.new_page(http_credentials={'username':'elec','password':password})
            desktop.route('**/signin.js',lambda r:r.fulfill(body=script,content_type='application/javascript'))
            with desktop.expect_popup() as opened:desktop.goto(base)
            tab=opened.value
            tab.wait_for_selector('#schoolStatus')
            assert tab.url.endswith('/school') and '云中成电' in tab.title()
            finish(tab)
            desktop.close()
            print('PASS embedded login, retry, blocked and blank popup fallback, browser tab')
            svc.auth=False
            page.goto(base)
            page.wait_for_selector('#reauth:enabled')
            page.click('#settings')
            page.click('#weatherOpen')
            page.wait_for_selector('#weatherPanel #provider')
            assert '中央气象台' in page.inner_text('#weatherPanel #provider')
            assert not page.is_checked('#weatherPanel #enabled')
            page.click('#weatherPanel #enabled + .track')
            page.click('#weatherPanel #preview')
            for device,width in [('quote',296),('rand',200)]:
                img=page.locator('#weatherPanel #'+device+'Face')
                img.wait_for()
                page.wait_for_function('(img)=>img.naturalWidth>0',arg=img.element_handle())
                assert img.evaluate('img=>img.naturalWidth')==width
            page.click('#weatherPanel #close')
            page.click('#weatherPanel #exit')
            page.click('#closeprefs')
            print('PASS weather settings, attribution and offline previews')
            page.click('#openLogs')
            page.wait_for_selector('#collectionLog[open]')
            page.wait_for_function("document.querySelector('#logNote').textContent.includes('暂无记录')")
            page.click('#closeLogs')
            page.click('#reauth')
            page.wait_for_function("document.querySelector('#schoolWindow').open")
            page.wait_for_timeout(250)
            assert svc.fresh and not svc.auth
            finish(page)
            svc.fresh=False
            print('PASS manual login when session is not marked expired and authenticated log viewer')
            page.click('#settings')
            page.click('#openQuote')
            page.click('#qOn')
            assert page.is_visible('#qKey')
            assert 'NAS' in page.inner_text('#qSetup')
            page.click('#qClose')
            page.click('#editAccount')
            assert page.input_value('#accountUser')=='elec'
            page.fill('#accountNew','test-password-1')
            page.fill('#accountRepeat','test-password-2')
            page.fill('#accountOld',password)
            page.click('#accountForm .primary')
            assert '不一致' in page.inner_text('#accountError')
            page.click('#backPrefs')
            assert page.input_value('#display')=='10.10.10.127'
            page.fill('#display','10.10.10.128')
            page.click('#prefs button.primary')
            page.wait_for_timeout(700)
            assert svc.config['display']=='10.10.10.128'
            assert call('/config',dict(svc.config,display='10.10.10.127'))[0]==200
            page.click('#add')
            page.fill('#value','1')
            page.fill('#time','2026-12-01T12:00')
            page.click('#form button[type=submit]')
            page.wait_for_selector('#modal',state='hidden')
            page.reload()
            page.wait_for_selector('#chart svg')
            assert page.evaluate("mine.find(r=>r.time==='2026-12-01T12:00').n")==100
            browser.close()
            print('PASS NAS browser dashboard, settings and reload')
        state=json.loads(call('/snapshot')[1])
    import weather_store as ws
    cfg=dict(ws.DEFAULT,enabled=True,quote=True,rand=True)
    observed=dict(at=common.now().replace('T',' '),value=0.0,series=[['12-01 12:00',0]]*24)
    cache=server.DATA/'weather-cache.local.json'
    def fixture(settings,**reply):
        ws.atomic(cache,{'places':{'|'.join(ws.identity(settings)):dict(time=time.time(),**reply)}})
    def weather(op,settings):
        code,body=call('/weather',dict(op=op,config=settings))
        assert code==200
        with svc.lock:assert svc.lock.wait_for(lambda:not svc.weather.target,timeout=5)
        return json.loads(call('/weather')[1])
    fixture(cfg,data=observed)
    assert weather('save',cfg)['data']==observed
    assert server.Service().weather.for_screen('quote')=='0.0°C'
    assert svc.weather.for_screen('rand')=='0.0°C'
    draft=dict(cfg,source='open')
    fixture(draft,error='test')
    assert weather('query',draft)['preview']['error']
    assert svc.weather.config==cfg and svc.weather.data==observed
    fixture(cfg,error='test')
    assert weather('query',cfg)['error'] and svc.weather.for_screen('quote')=='--'
    assert not weather('save',dict(cfg,enabled=False))['data']
    assert svc.weather.for_screen('rand')==''
    print('PASS geolocation preview, zero degrees, weather failures and persistence')
    mark={'revision':state['revision'],'book':dict(state['book'],dismissed=['sample'])}
    assert call('/manual',mark)[0]==200 and call('/manual',mark)[0]==409
    with patch('rand0.cast',return_value='投屏已发送') as mock:
        def renew(visible):
            assert not visible
            svc.renewing=True
            return 'ok',data['rows'][-1]['n']
        svc.once=renew
        threading.Thread(target=svc.run,daemon=True).start()
        assert call('/refresh',{})[0]==200
        def wait(count):
            for _ in range(100):
                if mock.call_count==count:break
                time.sleep(.03)
            assert mock.call_count==count
        wait(1)
        state=json.loads(call('/snapshot')[1])
        assert state['schoolState']=='valid' and state['checked']
        events=json.loads(call('/logs')[1])['events']
        assert events[0]['source']=='RAND 0' and events[1]['message']=='自动登录成功，已刷新余额'
        assert not state['auth'] and not svc.screen.active
        assert events[1]['source']=='手动刷新'
        mock.assert_called_once_with('10.10.10.127',server.DATA)
        assert call('/config',dict(svc.config,enabled=True))[0]==200
        wait(2)
        assert svc.next and svc.next>time.time() and not svc.auth
        assert any(e['source']=='定时采集' and e['message']=='自动登录成功，已刷新余额'
                   for e in json.loads(call('/logs')[1])['events'])
        def broken(visible):
            raise TimeoutError('private-sample')
        svc.once=broken
        with svc.lock:
            svc.request=True
            svc.lock.notify_all()
        time.sleep(.3)
        assert mock.call_count==2
        state=json.loads(call('/snapshot')[1])
        events=json.loads(call('/logs')[1])['events']
        assert not state['auth'] and state['schoolState']=='unknown'
        assert events[0]['result']=='error' and 'private-sample' not in str(events)
        assert server.Service().events[-1]==events[0]
        print('PASS: HTTPS handler auth, POST checks, conflicts, manual + scheduled cast, error skip')
        before=server.rows()
        with patch('rand0.cast_expired',return_value='登录提醒已发送') as expired:
            svc.once=lambda visible:('login',None)
            with svc.lock:
                svc.next=time.time()-.5
                svc.lock.notify_all()
            for i in range(200):
                if expired.call_count:break
                time.sleep(.01)
            expired.assert_called_once_with('10.10.10.127')
            assert svc.auth and svc.next>time.time() and server.rows()==before
            assert json.loads(call('/snapshot')[1])['schoolState']=='expired'
            assert json.loads(call('/snapshot')[1])['auth']
            svc.once=lambda visible:('ok',before[-1]['n'])
            assert call('/signin',{})[0]==200
            wait(3)
            assert not svc.auth and not svc.screen.active and not server.signin.CODE.exists()
            assert len(rand0.expired_card().tobytes())==5000
            print('PASS expiry alert, interval retry, no false debit, successful sign-in')
        assert call('/account',dict(username='test',current='wrong',password='different-test'))[0]==403
        assert call('/account',dict(username='test',current=password,password='different-test'))[0]==200
        assert call('/snapshot')[0]==401
        updated=basic('test','different-test')
        assert call('/snapshot',auth=updated)[0]==200
        assert call('/account',dict(username='other',current='different-test',password=''),auth=updated)[0]==200
        assert call('/snapshot',auth=updated)[0]==401
        assert 'different-test' not in (server.DATA/'account.json').read_text()
        assert not key.exists()
        restored=account.Account(key)
        assert restored.verify(basic('other','different-test')) and not restored.verify(initial)
        print('PASS initial account, edits, immediate revocation and persistence')
        with patch('quote_api.request') as dot:
            updated=basic('other','different-test')
            def fake(token,path,payload=None):
                if path=='/devices':return [dict(id='fixture-0001',model='quote_0')]
                if path.endswith('/status'):return dict(status=dict(battery='0%'))
                if path.endswith('/settings'):return dict(interval=dict(powerMs=60000,batteryMs=3600000))
                if path.endswith('/loop'):return dict(items=[dict(contentId='mindreset.image_api',taskKey='fixture-task-0001')])
                if path.endswith('/image'):return dict(message='OK')
                raise AssertionError(path)
            dot.side_effect=fake
            token='offline-fixture-only'
            def operation(op,**kw):
                assert call('/quote',dict(op=op,**kw),updated)[0]==200
                for _ in range(150):
                    res=json.loads(call('/quote',auth=updated)[1])
                    if not res.get('busy'):break
                    time.sleep(.04)
                assert not res['busy'] and token not in str(res)
                return res
            q=operation('connect',token=token)
            assert q['auth']=='有效' and q['level']=='0%' and not q['auto']
            assert token.encode() not in svc.quote.store.path.read_bytes()
            assert operation('bind',id=q['cards'][0]['id'])['ok']
            assert operation('test')['tested']
            assert operation('plan',auto=True)['auto']
            assert operation('send')['ok'] and dot.call_args.args[2]['taskKey']=='fixture-task-0001'
            svc.config['display']=''
            svc.once=lambda visible:('ok',data['rows'][-1]['n'])
            def collect_and_wait(manual):
                dot.reset_mock()
                with svc.lock:
                    if manual:
                        svc.last=0
                        assert svc.change('/refresh',{})[0]==200
                    else:
                        svc.next=time.time()-.1
                        svc.lock.notify_all()
                for _ in range(200):
                    with svc.lock:
                        if dot.call_count and not svc.quote.state.get('busy'):break
                    time.sleep(.05)
                sends=[r for r in dot.call_args_list if r.args[1].endswith('/image')]
                assert len(sends)==1 and sends[0].args[2]['refreshNow']
                assert svc.events[-1]['source']=='Quote/0'
                assert svc.events[-1]['message'].startswith('手动刷新' if manual else '定时采集')
            collect_and_wait(False)
            collect_and_wait(True)
            print('PASS automatic and manual collection with unchanged balance each post once')
            assert token.encode() not in call('/snapshot',auth=updated)[1]+call('/logs',auth=updated)[1]
            assert not operation('off')['enabled']
            assert not operation('clear')['saved']
            print('PASS NAS Quote/0 storage, card, upload, status, access control and log privacy')
        service.shutdown()

if __name__=='__main__':
    if len(sys.argv)>1:
        assert Path(os.environ['ELEC_DATA']).resolve()==Path.cwd()/'testdata'
        verify()
    else:
        with tempfile.TemporaryDirectory(prefix='elec-nas-test-') as d:
            folder=Path(d).resolve()
            for name,buf in source().items():(folder/name).write_bytes(buf)
            (folder/'test_nas.py').write_bytes(Path(__file__).read_bytes())
            (folder/'testdata').mkdir()
            proc=subprocess.run([sys.executable,'-X','utf8','test_nas.py','child'],cwd=d,
                    env={**os.environ,'ELEC_DATA':str(folder/'testdata'),'ELEC_PROFILE':str(folder/'testdata')},input=json.dumps(snapshot()).encode(),timeout=60)
            sys.exit(proc.returncode)
