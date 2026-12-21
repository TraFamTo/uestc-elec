"""Run with python test_weather_ui.py. Standalone fixture, no credentials or device traffic."""
from pathlib import Path
import os,sys,tempfile,shutil,time,subprocess,json
if __name__=='__main__' and '--fixture' not in sys.argv:
    root=Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix="elec-weather-") as d:
        tmp=Path(d)
        for f in ("common.py dashboard.py tray_icon.py manual.py ledger.js tariff.js index.html style.css app.js quote_ui.js quote_card.py rand0.py quote_api.py quote_store.py weather_ui.js weather_panel.html weather_store.py weather_regions.json weather_data.py test_weather_ui.py").split():
            shutil.copy(root/f,tmp/f)
        (tmp/'nas').mkdir()
        shutil.copy(root/'nas/signin.js',tmp/'nas/signin.js')
        (tmp/'history.js').write_text('window.elecHistory=[];')
        (tmp/'state.js').write_text('window.elecState=null;')
        env={**os.environ,'QT_QPA_PLATFORM':'offscreen','QTWEBENGINE_CHROMIUM_FLAGS':'--disable-gpu','WEATHER_TEST_ROOT':str(tmp)}
        if '--capture' in sys.argv:env['WEATHER_CAPTURE']=str(root/'tmp')
        raise SystemExit(subprocess.call([sys.executable,'-X','utf8','test_weather_ui.py','--fixture'],cwd=tmp,env=env,timeout=45))

if __name__=='__main__':
    assert Path.cwd()==Path(os.environ['WEATHER_TEST_ROOT'])
    from dashboard import Dashboard,application,QTimer
    from PySide6.QtCore import QEventLoop
    import weather_store as ws
    from common import CN
    from datetime import datetime
    app=application()
    app.setApplicationName('ElecWeatherTest')
    ui=Dashboard(app,True)
    ui.win.resize(1100,800)
    ui.show()
    def wait(ms):
        loop=QEventLoop()
        QTimer.singleShot(ms,loop.quit)
        loop.exec()
    def js(text):
        out=[]
        ui.win.page().runJavaScript(text,out.append)
        for i in range(100):
            wait(15)
            if out:return out[0]
        raise AssertionError(text)
    def until(expr):
        for i in range(50):
            if js(expr):return
            wait(60)
        raise AssertionError(expr)
    def shot(name):
        wait(280)
        if 'WEATHER_CAPTURE' in os.environ:
            ui.win.grab().save(str(Path(os.environ["WEATHER_CAPTURE"])/('weather-'+name+'.png')))
    now=datetime.now(CN)
    reading=dict(at=now.strftime('%Y-%m-%d %H:%M'),value=7.1,high=9,low=0,site='东城站',description='今日预报',
                 series=[[f'12-21 {i:02}:00',i/3] for i in range(24)])
    cfg=dict(ws.DEFAULT,enabled=True,quote=True,rand=True)
    def packet(data,error=''):
        ui.receive(dict(weather=dict(config=cfg,data=data,error=error,busy=False)))
    packet(reading)
    until("!!document.querySelector('#weatherOpen') && !!document.querySelector('#openQuote')")
    js("document.getElementById('room').textContent='示例'; $('mode').click()")
    until("$('weatherCurrent').textContent.includes('7.1')")
    js("$('weatherShow').click()")
    until("!!$('weatherPanel').querySelector('div').shadowRoot.querySelector('#preview')")
    js("window.wr=$('weatherPanel').firstChild.shadowRoot; window.w=id=>wr.getElementById(id)")
    until("w('temp').textContent==='7.1'&&w('district').value==='东城区'&&!!w('plot').querySelector('svg')")
    shot('panel')
    js("w('preview').click()")
    until("w('quoteFace').naturalWidth===296&&w('randFace').naturalWidth===200")
    shot('devices')
    old=js("w('quoteFace').src")
    packet(reading,'气象服务连接失败')
    until("w('demo').textContent==='上次结果'")
    wait(300)
    assert js("w('temp').textContent==='--' && $('weatherCurrent').textContent==='室外 --'")
    assert old!=js("w('quoteFace').src")
    shot('missing')
    js("w('close').click()")
    packet(None,'连接失败')
    until("$('weatherCurrent').textContent==='室外 --'&&w('temp').textContent==='--'")
    js("wr.querySelector('[value=open]').click()")
    assert js("w('provider').textContent==='Open-Meteo'")
    js("w('province').value='上海市';w('province').dispatchEvent(new Event('change',{bubbles:true}))")
    assert js("w('city').value==='上海市' && w('district').options.length>3")
    js("w('cancel').click()")
    assert js("w('district').value==='东城区'")
    ui.win.resize(720,640)
    wait(150)
    assert js("$('weatherPanel').scrollWidth<=$('weatherPanel').clientWidth+1")
    js("w('exit').click();$('settings').click();$('weatherOpen').click()")
    until("$('weatherPanel').open")
    js("w('exit').click();$('closeprefs').click()")
    assert js("!$('weatherPanel').open")
    print("PASS weather dashboard, switch, region, two frames, missing, preview, width, reopening")
    ui.win.close()
    app.quit()
