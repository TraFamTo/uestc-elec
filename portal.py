"""Only read the existing response for the signed-in user's dorm on 云中成电."""
from pathlib import Path
from decimal import Decimal
import os
import re
import time
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright, Error

PROFILE = Path(os.environ.get('LOCALAPPDATA', Path.home())) / 'UestcElec' / 'Edge'
URL = 'https://online.uestc.edu.cn/page/'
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

def context(p, visible=False, profile=PROFILE):
    options={'headless':True,'args':['--blink-settings=imagesEnabled=false'],'viewport':{'width':1440,'height':900}}
    if visible:
        # Edge app mode keeps the official school page in its own window.
        options=dict(headless=False,no_viewport=True,ignore_default_args=['about:blank'],
            args=['--app=data:text/html,<title>UESTC</title>','--window-size=1080,800'])
    return p.chromium.launch_persistent_context(str(profile),channel='msedge',
            locale='zh-CN',timeout=30000,**options)

def read_page(page,visible,stop):
    results=[]
    def accept(response):
        if is_dorm(response):
            results.append(response)
    page.on('response',accept)
    page.goto(URL,wait_until='domcontentloaded',timeout=35000)
    end=time.monotonic()+(600 if visible else 35)
    switched=False
    while time.monotonic()<end:
        if stop(): raise InterruptedError()
        if results:
            return balance(results[0].json())
        current=urlsplit(page.url)
        if current.scheme=='https' and current.netloc=='idas.uestc.edu.cn' and current.path.startswith('/authserver/login'):
            if not visible:
                # Give automatic single sign-on some time to complete.
                page.wait_for_timeout(3000)
                if urlsplit(page.url).netloc=='idas.uestc.edu.cn' and not results:
                    raise LoginRequired()
            elif not switched:
                tab=page.locator('p:visible').filter(has_text='账号登录').first
                if tab.is_visible():
                    switched=True
                    try: tab.click(timeout=1200)
                    except Error: pass
        page.wait_for_timeout(400)
    raise TimeoutError('no balance response')

def collect(visible=False,stop=lambda:False):
    with sync_playwright() as p:
        ctx=context(p,visible)
        try:
            page=ctx.pages[0] if ctx.pages else ctx.new_page()
            return read_page(page,visible,stop)
        finally:
            ctx.close()
