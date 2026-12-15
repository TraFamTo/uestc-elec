"""Small shared utilities. No dependency on the browser or its automation driver."""
import json, os, sys
from pathlib import Path
from datetime import datetime, timezone, timedelta

ROOT = Path(__file__).resolve().parent
CN = timezone(timedelta(hours=8))
HISTORY = ROOT / 'history.js'

def now():
    return datetime.now(CN).strftime('%Y-%m-%dT%H:%M')


SETTINGS=ROOT/'settings.local.json'
DEFAULTS=dict(room='我的',minutes=60,enabled=True,prompt=True,threshold=0,display='')
def valid_display(value):
    import ipaddress
    if value=='':return True
    if not isinstance(value,str):return False
    try:ip=ipaddress.IPv4Address(value)
    except ValueError:return False
    return any(ip in ipaddress.IPv4Network(net) for net in ('192.168.0.0/16','10.0.0.0/8','172.16.0.0/12')) and ip.packed[-1] not in (0,255)

def settings(path):
    config=DEFAULTS.copy()
    if path.exists():
        data=json.loads(path.read_text(encoding='utf-8-sig'))
        if type(data)!=dict:raise ValueError()
        config.update(data)
        if not validate(config):raise ValueError()
    return config

def validate(d):
    return (type(d)==dict and set(d)==set(DEFAULTS) and isinstance(d['room'],str) and
            0<len(d['room'].strip())<=20 and type(d['minutes'])==int and 5<=d['minutes']<=1440
            and type(d['enabled'])==bool and type(d['prompt'])==bool
            and type(d['threshold']) in (int,float) and 0<=d['threshold']<=9999 and valid_display(d['display']))

def rows():
    if not HISTORY.exists(): return []
    return json.loads(HISTORY.read_text(encoding='utf-8-sig').strip().removeprefix('window.elecHistory=').rstrip(';'))


def write_js(path, name, data):
    tmp = path.with_suffix('.tmp')
    tmp.write_text('window.'+name+'='+json.dumps(data,ensure_ascii=False,separators=(',',':'))+';\n',encoding='utf8')
    tmp.replace(path)

def save(n, path=HISTORY, timestamp=None, source='portal'):
    prefix='window.elecHistory='
    rows=[]
    if path.exists():
        txt=path.read_text(encoding='utf-8-sig').strip()
        if not txt.startswith(prefix): raise ValueError('invalid history')
        rows=json.loads(txt[len(prefix):].rstrip(';'))
        if not isinstance(rows,list): raise ValueError('invalid history')
    t=timestamp or now()
    rows=[r for r in rows if r['time']!=t]
    rows.append(dict(kind='balance',time=t,n=n,source=source))
    rows.sort(key=lambda r:r['time'])
    write_js(path,'elecHistory',rows)

def send(**obj):
    # Line-delimited JSON on private pipes inherited from the tray.
    sys.stdout.buffer.write((json.dumps(obj)+'\n').encode('ascii'))
    sys.stdout.buffer.flush()

def messages():
    pending=b''
    while True:
        part=os.read(0,8192)
        if not part:return
        pending+=part
        while b'\n' in pending:
            line,pending=pending.split(b'\n',1)
            yield json.loads(line)
