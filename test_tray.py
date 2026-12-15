from desktop import *
from PySide6.QtCore import QEventLoop

def wait(ms):
    loop=QEventLoop()
    QTimer.singleShot(ms,loop.quit)
    loop.exec()

def until(fn,seconds=15):
    end=time.monotonic()+seconds
    while not fn() and time.monotonic()<end:wait(60)
    assert fn(), 'timeout'

app=application()
host=Host(app,True)
assert 'PySide6.QtWebEngineWidgets' not in sys.modules
assert 'playwright.sync_api' not in sys.modules
print('no-dashboard',flush=True)
wait(2700)
def opened():
    print('opening',flush=True)
    host.activate(QSystemTrayIcon.Trigger)
    until(lambda:host.loaded)
    print('open',flush=True)
    wait(4400)

def hide():
    host.ui.send(action='quit')
    until(lambda:host.ui is None)
    assert host.view and json.loads(host.view)['range']
    print('hidden',flush=True)
    wait(3000)

opened()
hide()
if '--live' in sys.argv:
    print('query',flush=True)
    host.refresh()
    until(lambda:host.job is None,85)
    print('success' if host.message=='刷新成功' else 'failed',flush=True)
    assert host.message=='刷新成功',host.message
    assert host.due and host.timer.isActive()
    wait(3100)
opened()
hide()
assert host.ui is None
d=dict(host.config,minutes=17)
host.incoming(dict(action='configure',config=d))
assert abs(host.due-time.time()-1020)<1
host.incoming(dict(action='configure',config=dict(d,enabled=False)))
assert not host.timer.isActive()
host.quit()
print('PASS',flush=True)
