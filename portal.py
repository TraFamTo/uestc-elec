"""Read only the signed-in user's dorm balance from the official school API."""
from pathlib import Path
from contextlib import contextmanager
import tempfile
from decimal import Decimal
import os
import re
import time
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright, Error

PROFILE = Path(os.environ.get('LOCALAPPDATA', Path.home())) / 'UestcElec' / 'Edge'
URL = 'https://online.uestc.edu.cn/page/'
API = 'https://online.uestc.edu.cn/site/bedroom'
def balance(payload):
    value = str(payload['d']['syje']).strip()
    if not re.fullmatch(r'-?\d{1,6}(?:\.\d{1,2})?', value):
        raise ValueError('invalid balance')
    return int(Decimal(value)*100)

def is_dorm(response):
    url = urlsplit(response.url)
    return (url.scheme == 'https' and url.netloc == 'online.uestc.edu.cn'
            and url.path == '/site/bedroom' and response.request.method == 'GET'
            and response.status == 200)

class LoginRequired(Exception):
    pass

class QueryError(Exception):
    """Only fixed, safe descriptions may be passed to dashboard logs."""

def failure(exc):
    if isinstance(exc,QueryError):return str(exc)
    message=str(exc)
    if 'ERR_NAME_NOT_RESOLVED' in message or 'ENOTFOUND' in message or 'EAI_AGAIN' in message:return '学校域名解析失败'
    if 'ERR_CERT' in message or 'CERT_' in message or 'certificate' in message:return '学校证书验证失败'
    if 'ECONNREFUSED' in message or 'ERR_CONNECTION_REFUSED' in message:return '连接被拒绝'
    if 'ENETUNREACH' in message or 'ERR_ADDRESS_UNREACHABLE' in message:return '网络不可达'
    if 'ETIMEDOUT' in message or 'ERR_TIMED_OUT' in message or type(exc).__name__=='TimeoutError' or 'Timeout' in message:return '请求超时'
    if 'ECONNRESET' in message or 'ERR_CONNECTION_RESET' in message:return '连接被重置'
    return '连接异常'

def direct_balance(request):
    try:
        r=request.get(API,headers={'Accept':'application/json','Referer':URL,'Cache-Control':'no-cache'},
                      timeout=14000,max_redirects=0)
    except Error as e:
        raise QueryError('余额接口'+failure(e)) from None
    try:
        if r.status==401:raise LoginRequired()
        if 300<=r.status<400:
            target=urlsplit(r.headers.get('location',''))
            if target.scheme=='https' and target.hostname=='idas.uestc.edu.cn' and target.path.startswith('/authserver/login'):
                raise LoginRequired()
        if r.status!=200:raise QueryError('余额接口 HTTP '+str(r.status))
        try:data=r.json()
        except (ValueError,TypeError):raise QueryError('余额接口返回非 JSON 数据') from None
        try:return balance(data)
        except (KeyError,TypeError,ValueError):
            raise QueryError('余额接口未返回有效金额') from None
    finally:r.dispose()

def context(p, visible=False, profile=PROFILE):
    options={'headless':True,'args':['--blink-settings=imagesEnabled=false'],'viewport':{'width':1440,'height':900}}
    if visible:
        # Edge app mode keeps the official school page in its own window.
        options=dict(headless=False,no_viewport=True,ignore_default_args=['about:blank'],
            args=['--app=data:text/html,<title>UESTC</title>','--window-size=1080,800'])
    return p.chromium.launch_persistent_context(str(profile),channel='msedge',
            locale='zh-CN',timeout=30000,**options)

def read_page(page,visible,stop,on_sso=None):
    if stop():raise InterruptedError()
    if not visible:
        try:return direct_balance(page.context.request)
        except LoginRequired:
            # The API session may end when Chromium closes while school SSO
            # is still valid. Give the official portal one chance to renew it.
            if stop():raise InterruptedError()
            if on_sso:on_sso()
    results=[]
    def accept(response):
        if is_dorm(response):
            results.append(response)
    page.on('response',accept)
    try:page.goto(URL,wait_until='commit',timeout=18000)
    except Error as e:raise QueryError('学校认证页'+failure(e)) from None
    end=time.monotonic()+(600 if visible else 30)
    login_since=None
    switched=False
    while time.monotonic()<end:
        if stop() or (visible and page.is_closed()): raise InterruptedError()
        if results:
            try:return balance(results[0].json())
            except (KeyError,TypeError,ValueError):
                raise QueryError('余额接口未返回有效金额') from None
        current=urlsplit(page.url)
        if current.scheme=='https' and current.netloc=='idas.uestc.edu.cn' and current.path.startswith('/authserver/login'):
            if not visible:
                if login_since is None:login_since=time.monotonic()
                if time.monotonic()-login_since>=6:raise LoginRequired()
            elif not switched:
                tab=page.locator('p:visible').filter(has_text='账号登录').first
                if tab.is_visible():
                    switched=True
                    try: tab.click(timeout=1200)
                    except Error: pass
        else:login_since=None
        page.wait_for_timeout(400)
    if not visible:
        # A slow or changed homepage may never issue its own bedroom request.
        try:return direct_balance(page.context.request)
        except LoginRequired:
            raise QueryError('自动认证未完成，请手动重新登录学校') from None
    raise QueryError('学校登录超时')

@contextmanager
def login_profile(fresh,profile):
    previous=profile.with_name(profile.name+'.previous')
    if not profile.exists() and previous.exists():previous.rename(profile)
    if not fresh:
        yield profile
        return
    # Replace this app's profile only after a successful authentication.
    profile.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=profile.parent,prefix='reauth-') as tmp:
        new=Path(tmp)/'new'
        yield new
        if profile.exists():profile.rename(previous)
        try:new.rename(profile)
        except OSError:
            if previous.exists():previous.rename(profile)
            raise
        if previous.exists():previous.rename(Path(tmp)/'old')

def collect(visible=False,stop=lambda:False,fresh=False,on_sso=None):
    with login_profile(visible and fresh,PROFILE) as profile, sync_playwright() as p:
        ctx=context(p,visible,profile)
        try:
            page=ctx.pages[0] if ctx.pages else ctx.new_page()
            value=read_page(page,visible,stop,on_sso)
            if stop():raise InterruptedError()
            return value
        finally:
            ctx.close()
