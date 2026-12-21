"""Render a 200px monochrome electricity card. No room, user or login fields."""
from pathlib import Path
import json,os,subprocess
import manual
from common import ROOT,HISTORY,valid_display

def run(mode,raw,*args):
    import playwright
    node=Path(playwright.__file__).parent/'driver'/('node.exe' if os.name=='nt' else 'node')
    proc=subprocess.run([str(node),str(ROOT/'rand0.js'),mode,*args],input=raw,
        capture_output=True,timeout=9,check=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    return proc.stdout

def summary(folder):
    history=(folder/HISTORY.name).read_text(encoding='utf-8-sig').strip()
    data=dict(rows=json.loads(history.removeprefix('window.elecHistory=').rstrip(';')),
              book=manual.load(folder/'manual.local.json'))
    return json.loads(run('stats',json.dumps(data).encode()))

def card(s):
    from PIL import Image,ImageDraw,ImageFont
    windows=Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'
    cjk='/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc'
    image=Image.new('L',(200,200),255)
    draw=ImageDraw.Draw(image)
    def label(text,x,mid,width,size,align='left',bold=False,color=0):
        face=str(windows/('msyhbd.ttc' if bold else 'msyh.ttc')) if os.name=='nt' else cjk
        stroke=int(bold and os.name!='nt')
        for n in range(size,7,-1):
            f=ImageFont.truetype(face,n)
            a,b,c,d=draw.textbbox((0,0),text,font=f,stroke_width=stroke)
            if c-a<=width:break
        left=x if align=='left' else x-(c-a) if align=='right' else x-(c-a)/2
        draw.text((round(left-a),round(mid-(b+d)/2)),text,font=f,fill=color,stroke_width=stroke)
    draw.rounded_rectangle((5,5,194,31),radius=6,fill=0)
    draw.polygon([(20,9),(13,19),(18,19),(16,27),(25,16),(20,16)],fill=255)
    label('电费余额',32,18,69,15,bold=True,color=255)
    label(s['date'],186,18,85,13,'right',color=255)
    if s.get("temperature"):
        label(s["balance"],58,66,102,35,"center",True)
        label("元",120,75,16,14,"center",True)
        label(s["temperature"],162,58,62,17,"center",True)
        label("室外",162,80,60,13,"center")
    else:
        label(s['balance'],88,67,152,49,'center',True)
        label('元',181,78,20,17,'center',True)
    draw.line((9,101,190,101),fill=0,width=2)
    label('日均',11,121,38,17)
    label(s['daily'],188,121,132,23,'right',True)
    draw.line((9,141,190,141),fill=0)
    label('可用',11,162,38,17)
    label(s['remaining'],188,162,132,23,'right',True)
    note='近7天加权 · 预计可用'
    if s['sparse']:note='样本较少 · 仅供参考'
    elif s.get('shift'):note=('用电上升' if s['shift']>0 else '用电下降')+' · 近期加权'
    label(note,100,190,184,12,'center')
    return image.point(lambda v:255 if v>=160 else 0,'1')

def expired_card(desktop=False):
    from PIL import Image,ImageDraw,ImageFont
    from common import now
    face=str(Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'/'msyhbd.ttc') if os.name=='nt' else '/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc'
    image=Image.new('L',(200,200),255)
    draw=ImageDraw.Draw(image)
    draw.rounded_rectangle((6,6,193,45),radius=7,fill=0)
    for mid,text,n in [(25,'宿舍电费',22),(78,'登录已失效',31),(123,'请打开电费看板' if desktop else '请打开 NAS 看板',19),(149,'重新登录云中成电',19),(185,now()[5:].replace('T',' '),14)]:
        font=ImageFont.truetype(face,n)
        a,b,c,d=draw.textbbox((0,0),text,font=font)
        draw.text((round(100-(a+c)/2),round(mid-(b+d)/2)),text,font=font,fill=255 if mid==25 else 0)
    return image.point(lambda v:255 if v>=160 else 0,'1')

def cast_expired(ip,desktop=False):
    if not ip or not valid_display(ip):return ''
    try:
        run('send',expired_card(desktop).tobytes(),ip)
        return '登录提醒已发送'
    except Exception:return '登录提醒投屏失败'

def cast(ip,folder=ROOT,temperature=""):
    if not ip:return ''
    if not valid_display(ip):return '投屏地址有误'
    try:
        raw=card(dict(summary(folder),temperature=temperature)).tobytes()
        if len(raw)!=5000:raise ValueError()
        run('send',raw,ip)
        return '投屏已发送'
    except Exception:
        return '投屏失败，请检查设备和地址'

if __name__=='__main__':
    from common import SETTINGS,DEFAULTS,send
    config=json.loads(SETTINGS.read_text(encoding='utf-8-sig')) if SETTINGS.exists() else DEFAULTS
    import sys
    ip=config.get('display',DEFAULTS['display'])
    temp=sys.argv[2] if len(sys.argv)==3 and sys.argv[1]=="--temperature" else ""
    send(display=cast_expired(ip,True) if '--expired' in sys.argv else cast(ip,temperature=temp))
