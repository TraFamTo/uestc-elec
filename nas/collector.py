"""Open only the user's official school portal. No desktop session is imported."""
from contextlib import contextmanager, ExitStack
from pathlib import Path
import os,subprocess,time,tempfile
from playwright.sync_api import sync_playwright
from portal import read_page,LoginRequired

@contextmanager
def screen(web=False,stop=lambda:False):
    def terminate_process(p):
        if p.poll() is not None:return
        p.terminate()
        try:p.wait(3)
        except subprocess.TimeoutExpired:p.kill();p.wait()
    with ExitStack() as stack:
        def start(*args):
            p=subprocess.Popen(args,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            stack.callback(terminate_process,p)
            return p
        xvfb=start('Xvfb',':99','-screen','0','1152x820x24','-nolisten','tcp')
        for _ in range(50):
            if Path('/tmp/.X11-unix/X99').exists():break
            time.sleep(.1)
        vnc=start('x11vnc','-display',':99','-localhost','-forever','-rfbport','5900',
                  '-passwdfile','/tmp/elec-vnc','-noxdamage','-nosel','-quiet')
        processes=[xvfb,vnc]
        if not web:
            processes.append(start('/usr/bin/websockify','--web=/usr/share/novnc',os.getenv('ELEC_VNC','6080'),'127.0.0.1:5900'))
        time.sleep(.6)
        if stop():raise InterruptedError()
        if any(p.poll() is not None for p in processes):raise RuntimeError('Display startup')
        yield

@contextmanager
def login_profile(fresh,profile=Path('/profile/chromium')):
    if not fresh:
        yield profile
        return
    # Replace this app's profile only after a successful authentication.
    previous=profile.with_name('chromium.previous')
    with tempfile.TemporaryDirectory(dir=profile.parent,prefix='reauth-') as tmp:
        new=Path(tmp)/'new'
        yield new
        if profile.exists():profile.rename(previous)
        try:new.rename(profile)
        except OSError:
            if previous.exists():previous.rename(profile)
            raise
        if previous.exists():previous.rename(Path(tmp)/'old')

def collect(visible,stop=None,fresh=False,on_sso=None):
    with ExitStack() as stack:
        web=stop is not None
        stop=stop or (lambda:False)
        if stop():raise InterruptedError()
        if visible:stack.enter_context(screen(web,stop))
        p=stack.enter_context(sync_playwright())
        profile=Path('/profile/chromium')
        previous=profile.with_name('chromium.previous')
        if not profile.exists() and previous.exists():previous.rename(profile)
        profile=stack.enter_context(login_profile(visible and fresh,profile))
        browser=p.chromium.launch_persistent_context(str(profile),
            executable_path='/usr/bin/chromium',locale='zh-CN',
            headless=not visible,env={**os.environ,'DISPLAY':':99'},
            no_viewport=visible,timeout=18000 if web else 60000,
            args=['--window-size=1152,820','--window-position=0,0','--disable-gpu',
                  '--disable-save-password-bubble']+([] if visible else ['--blink-settings=imagesEnabled=false']))
        try:
            if stop():raise InterruptedError()
            page=browser.pages[0] if browser.pages else browser.new_page()
            result=read_page(page,visible,stop,on_sso)
            if stop():raise InterruptedError()
            return 'ok',result
        except LoginRequired:
            if visible:raise
            return 'login',None
        finally:browser.close()
