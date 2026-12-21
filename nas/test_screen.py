"""Offline diagnostic. Run in a disposable image with no network, no user volumes."""
import os,sys,time,threading,subprocess,secrets,re
from pathlib import Path
os.environ['ELEC_DATA']='/tmp/elec-fixture'
import server,collector,portal
from playwright.sync_api import sync_playwright

def mark(msg):print('STATUS '+msg,flush=True)
def fixture():
    from urllib.parse import quote
    server.DATA.mkdir(mode=0o700)
    from quote_service import NasStore
    from quote_card import SAMPLE,card,_font
    assert _font(18,False).getname()==('Noto Sans CJK SC','Regular')
    assert _font(18,True).getname()==('Noto Sans CJK SC','Bold')
    for temperature in ('8.6°C','--','-12.3°C'):
        image=card(dict(SAMPLE,temperature=temperature),'86%')
        assert image.size==(296,152) and image.mode=='1'
    assert card(SAMPLE,expired=True).size==(296,152)
    mark('quote_noto_sc=ok')
    store=NasStore(server.DATA,server.DATA)
    token=secrets.token_hex(20)
    store.save(dict(key=token))
    assert token.encode() not in store.path.read_bytes() and store.read()['key']==token
    store.clear()
    assert card(SAMPLE,'100%',True).size==(296,152)
    mark('quote_crypto=ok')
    (server.DATA/'login.required').touch()
    svc=server.Service()
    svc.config.update(enabled=False,display='')
    svc.weather.config.update(enabled=False)
    assert server.weather_service.template()['areas']
    frames=server.weather_service.frames(dict(quote=True,rand=True,temp='--'),'')
    assert all(img.startswith('data:image/png;base64,') for img in frames.values())
    mark('weather_preview=ok')
    svc.next=None
    portal.URL='data:text/html,'+quote('<html><body style="background:rgb(16,160,96);height:100vh;margin:0" onclick="document.body.style.background=\'rgb(210,40,32)\'">TEST</body></html>')
    token=secrets.token_hex(20)
    h=server.server(('127.0.0.1',0),svc,token)
    original=svc.once
    def checked(visible):
        try:return original(visible)
        except InterruptedError:raise
        except Exception as ex:
            mark('collector='+type(ex).__name__)
            raise
    svc.once=checked
    threading.Thread(target=svc.run,daemon=True).start()
    threading.Thread(target=h.serve_forever,daemon=True).start()
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--disable-gpu'],headless=True)
        page=browser.new_page(http_credentials=dict(username='elec',password=token))
        page.set_default_timeout(34000)
        def log_error(m):
            if m.type=='error':
                mark('test_error=' + ('blocked_image' if 'Loading the image' in m.text else 'browser'))
        page.on('console',log_error)
        def response(r):
            if r.status>=400 and '/novnc/' in r.url:
                mark('module_failed='+re.sub('[^a-zA-Z0-9]','_',r.url.split('/')[-1]))
            if r.status>=400 and '/signin/display' in r.url:mark('stream_status='+str(r.status))
        page.on('response',response)
        page.on('pageerror',lambda e:mark('js_error='+re.sub('[^a-zA-Z0-9]','_',str(e)[:95])))
        base='http://127.0.0.1:'+str(h.server_port)
        stage='opening'
        try:
            for step in range(2):
                stage='render'
                page.goto(base+'/')
                page.wait_for_selector('#weatherOpen',state='attached')
                page.wait_for_selector('#openQuote',state='attached')
                page.wait_for_selector('#schoolWindow[open]',timeout=12000)
                assert len(page.context.pages)==1
                mark('embedded=ok')
                color="""() => {
                  const c=document.querySelector('#schoolScreen canvas');
                  if(!c||c.width<700)return '';
                  const p=c.getContext('2d').getImageData(c.width/2,c.height/2,1,1).data;
                  return p[1]>130&&p[0]<60?'green':p[0]>170&&p[1]<90?'red':'';
                }"""
                for i in range(32):
                    page.wait_for_timeout(1000)
                    if page.evaluate(color)=='green':break
                    if i in (3,12,24) or page.is_visible('#retry'):
                        count=page.evaluate("document.querySelectorAll('canvas').length")
                        mark('pending='+str(i)+' canvas='+str(count)+' packets='+str(getattr(svc.screen,'sequence',0)))
                        if page.is_visible('#retry'):break
                assert page.evaluate(color)=='green'
                mark('frame=ok')
                if step==0:
                    stage='interaction'
                    page.locator('#schoolScreen canvas').first.click()
                    page.wait_for_function('()=>('+color+')()==="red"',timeout=9000)
                    mark('interaction=ok')
                stage='cleanup'
                if step==0:page.goto('about:blank')
                else:
                    page.click('#return')
                    page.wait_for_selector('#schoolWindow',state='hidden',timeout=5000)
                for tick in range(240):
                    if tick in (35,150):
                        mark('closing='+str(int(svc.screen.cancel.is_set()))+' idle='+str(int(time.monotonic()-svc.screen.touch)))
                    if not svc.busy and not svc.screen.active:break
                    time.sleep(.1)
                assert not svc.busy and not svc.screen.active
                mark('close=ok')
            mark('retry=ok')
        except Exception as e:
            mark('fail='+stage+' reason='+type(e).__name__)
            if not page.is_closed():
                if page.locator('#schoolStatus').count():
                    print('test page status',page.locator('#schoolStatus').text_content(timeout=1500),flush=True)
                svc.screen.cancel.set()
                for _ in range(50):
                    if not svc.busy:break
                    time.sleep(.1)
            raise
        finally:
            browser.close()
            h.shutdown()
if __name__=='__main__':fixture()
