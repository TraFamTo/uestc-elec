"""Qt dashboard and tray smoke test. Simulated auth responses, real local child pipes."""
import json
import os
import tempfile
import time
from pathlib import Path
from PySide6.QtCore import QEventLoop,QTimer,QObject
from dashboard import Dashboard,application
from desktop import Child
from quote_tray import QuoteTray
from quote_store import location

def wait(ms=40):
    loop=QEventLoop()
    QTimer.singleShot(ms,loop.quit)
    loop.exec()

def until(fn):
    end=time.monotonic()+12
    while not fn() and time.monotonic()<end:wait()
    assert fn()

def js(code):
    results=[]
    ui.win.page().runJavaScript(code,results.append)
    until(lambda:bool(results))
    return results[0]

app=application()
app.setApplicationName('UestcElecTest')
ui=Dashboard(app,True)
ui.show()
until(lambda:js("!!document.getElementById('openQuote')"))
until(lambda:js("!!document.getElementById('schoolState')"))
ui.receive(dict(config=ui.config,state=None,busy=False,school=dict(auth=True,schoolState='expired',
           checked='2025-01-01T15:22',events=[dict(time='15:22',source='手动刷新',result='login',message='学校登录已失效',seconds=4)])))
wait(150)
assert js("!$('schoolNotice').hidden && $('schoolState').textContent.includes('过期') && !$('reauth').disabled")
js("$('openLogs').click()")
until(lambda:js("$('collectionLog').innerText.includes('手动刷新')"))
js("$('closeLogs').click()")
ui.receive(dict(config=ui.config,state=None,busy=False,school=dict(auth=False,schoolState='valid',checked='2025-01-01T15:25')))
wait(150)
assert js("$('schoolNotice').hidden && $('schoolState').textContent.includes('已登录')")
print('PASS desktop login status, manual sign-in control and log viewer')
js("$('settings').click();$('openQuote').click();$('qOn').click();$('qKey').value='fake_test_value'")
assert js("$('qKey').type==='password' && !window.saveView().includes('fake_test_value')")
js("$('qConnect').click()")
assert js("$('qKey').value===''")
status=dict(enabled=True,saved=True,auth='有效',checked='2025-01-01T17:29',read='2025-01-01T17:29',
            devices=[dict(id='device',title='Quote/0 · 1234')],device='device',
            cards=[dict(id='card',title='图片卡 1 · 1234')],task='card',power=1,battery=60,
            level='1%',low=True,info='连接正常，已绑定图片卡。',tested=True,minutes=60)
ui.receive(dict(quote=status))
wait(300)
assert js("!$('qBadge').hidden && $('qBadge').textContent.includes('密钥有效') && !$('qDetails').hidden")
assert js("$('qCard').value==='card' && $('qPower').value==='1' && !$('qTest').disabled")
assert js("$('quoteDialog').scrollWidth<=$('quoteDialog').clientWidth")
js("$('qClose').click();$('openQuote').click()")
assert js("$('qKey').value==='' && $('qKey').placeholder.includes('加密')")
ui.receive(dict(quote=dict(status,auth='无效')))
wait(120)
assert js("$('qBadge').textContent.includes('密钥无效')&&$('qDetails').hidden")
ui.receive(dict(quote=dict(status,enabled=False)))
wait(120)
assert js("$('qBadge').hidden")
js("$('qClose').click()")
assert js("$('display').disabled && !$('randSwitch').checked")
js("$('randSwitch').click()")
assert js("!$('display').disabled")
js("$('randSwitch').click()")
assert js("$('display').disabled")
ui.win.close()
print('PASS dashboard state, credential redaction, switches')
class Stub(QObject):
    ui=job=None
    closing=test=False
with tempfile.TemporaryDirectory() as tmp:
    old=os.environ['LOCALAPPDATA']
    try:
        os.environ['LOCALAPPDATA']=tmp
        assert location().is_relative_to(Path(tmp))
        host=Stub()
        tray=QuoteTray(host,Child)
        tray.run(dict(op='boot'))
        until(lambda:tray.job is None)
        assert tray.state['ok'] and not tray.state['enabled'],tray.state
        tray.run(dict(op='off'))
        until(lambda:tray.job is None)
        assert tray.state['ok'] and location().exists(),tray.state
        tray.run(dict(op='clear'))
        until(lambda:tray.job is None)
        assert not location().exists() and not tray.clock.isActive()
        print('PASS real worker pipes and encrypted store')
        class FakeChild:
            def __init__(self,*args):pass
            def start(self):pass
            def send(self,**cmd):self.cmd=cmd
        tray.child=FakeChild
        def finish(**extra):
            tray.receive(dict(enabled=True,auto=True,info='已提交云端',**extra))
            tray.end(0)
        tray.run(dict(op='plan'))
        finish()
        assert tray.wake_command()==dict(op='check')
        tray.collected(False)
        assert tray.job.cmd['op']=='scheduled'
        finish()
        assert tray.state['info'].startswith('定时采集')
        tray.collected(True)
        assert tray.job.cmd['op']=='manual'
        finish(retry=True)
        assert 59<tray.retry_due-time.time()<=60
        tray.retry_due=time.time()-1
        tray.tick()
        assert tray.job.cmd['op']=='retry'
        finish()
        assert tray.retry_due is None and tray.wake_command()==dict(op='check')
        tray.collected(False,True)
        assert tray.job.cmd['op']=='expired'
        tray.collected(False)
        finish()
        assert tray.job.cmd['op']=='recovered'
        finish()
        tray.run(dict(op='boot'))
        tray.collected(False)
        finish()
        assert tray.job.cmd['op']=='scheduled'
        finish()
        tray.stop()
        print('PASS schedule, one retry, login recovery and manual upload')
    finally:os.environ['LOCALAPPDATA']=old
app.quit()
