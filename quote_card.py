"""Monochrome Quote/0 frame. Whitelist text fields, never render account details."""
import os
import re
from pathlib import Path

SAMPLE = dict(balance='72.00',daily='12.00 元',remaining='6天0小时',date='01-01 14:00')

def battery_label(raw):
    value=str(raw or '').strip()
    if value=='已连接电源':return '插电'
    if value in ('充电中','正在充电'):return '充电中'
    if re.fullmatch(r'(?:100|[1-9]?\d)%',value):return value
    return '--'

def _font(size, bold):
    from PIL import ImageFont
    if os.name=='nt':
        face=Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'/('msyhbd.ttc' if bold else 'msyh.ttc')
        return ImageFont.truetype(str(face),size)
    # Debian's TTC face 2 is Simplified Chinese. SSH updates bundle both weights.
    folder=Path(__file__).resolve().parent/'quote-fonts'
    if not folder.is_dir():
        folder=Path('/usr/share/fonts/opentype/noto')
    face=folder/('NotoSansCJK-Bold.ttc' if bold else 'NotoSansCJK-Regular.ttc')
    return ImageFont.truetype(str(face),size,index=2)


def card(data, battery='--', sample=False, expired=False):
    from PIL import Image, ImageDraw
    image=Image.new('L',(296,152),255)
    pen=ImageDraw.Draw(image)
    def text(value,x,y,width,size,bold=False,white=False):
        for n in range(size,7,-1):
            font=_font(n,bold)
            a,b,c,d=pen.textbbox((0,0),value,font=font)
            if c-a<=width:break
        pen.text((round(x-(a+c)/2),round(y-(b+d)/2)),value,font=font,fill=255 if white else 0)
    pen.rounded_rectangle((5,4,290,31),radius=6,fill=0)
    pen.polygon([(20,8),(12,19),(18,19),(16,27),(25,15),(19,15)],fill=255)
    text('投屏测试' if sample else '宿舍电费',65,17,76,17,True,True)
    text(data['date'],162,17,113,15,False,True)
    text(battery,256,17,59,16,True,True)
    if expired:
        text('学校登录已失效',148,75,276,32,True)
        text('请打开电费看板重新登录',148,119,270,18)
    else:
        if data.get("temperature"):
            text(data["balance"],91,62,158,46,True)
            text("元",182,73,22,16,True)
            text(data["temperature"],244,55,89,24,True)
            text("室外",244,79,76,13)
        else:
            text(data['balance'],132,62,212,48,True)
            text('元',256,73,36,20,True)
        pen.line((10,93,285,93),fill=0,width=2)
        pen.line((147,101,147,145),fill=0)
        for x,title,value in [(74,'日均电费',data['daily']),(221,'预计可用',data['remaining'])]:
            text(title,x,109,134,14)
            text(value,x,134,134,22,True)
    return image.point(lambda v:255 if v>=158 else 0,'1')
