"""Dot personal API. One HTTPS origin, no redirects, no response bodies in errors."""
import base64
import http.client
import io
import json
import re
import ssl

IMAGE = 'mindreset.image_api'

class Problem(Exception):
    def __init__(self, message, code=None, retry=0):
        super().__init__(message)
        self.code, self.retry = code, retry

def request(key, path, payload=None):
    if not re.fullmatch(r'[!-~]{12,1024}', key):
        raise Problem('请检查密钥格式，不需要 Bearer 前缀。', 401)
    conn = http.client.HTTPSConnection('dot.mindreset.tech', timeout=10,
                                       context=ssl.create_default_context())
    try:
        headers = {'Authorization':'Bearer '+key, 'Accept':'application/json'}
        body = None
        if payload is not None:
            headers['Content-Type'] = 'application/json'
            body = json.dumps(payload).encode()
        conn.request('GET' if body is None else 'POST', '/api/authV2/open'+path, body, headers)
        response = conn.getresponse()
        code = response.status
        if code == 429:
            delay = response.getheader('Retry-After', '60')
            raise Problem('请求过于频繁，请稍后重试。', code, int(delay) if delay.isdecimal() else 60)
        if code not in (200,201):
            raise Problem({400:'接口参数被拒绝，请检查卡片或设备设置。',401:'API 密钥无效。',
                           403:'无权访问此设备。',404:'未找到设备或卡片。',409:'列表发生变化，请重新读取。'
                           }.get(code, 'Dot 请求失败。') + ' HTTP '+str(code), code)
        raw = response.read(2_000_001)
        if len(raw)>2_000_000:
            raise Problem('接口响应过大。')
        return json.loads(raw)
    except (OSError, http.client.HTTPException):
        raise Problem('无法连接 Dot，请检查网络后重试。') from None
    except ValueError:
        raise Problem('Dot 响应格式异常。') from None
    finally:
        conn.close()

def devices(key):
    items = request(key, '/devices')
    if not isinstance(items,list):
        raise Problem('设备列表格式异常。')
    return [d['id'] for d in items if d.get('model')=='quote_0' and
            re.fullmatch(r'[a-zA-Z0-9_-]{4,80}',d.get('id') or '')]

class Device:
    def __init__(self,key,device):
        if not re.fullmatch(r'[a-zA-Z0-9_-]{4,80}',device):
            raise Problem('请先选择设备。')
        self.key, self.path = key, '/device/'+device+'/'

    def call(self,path,payload=None):
        return request(self.key, self.path+path, payload)

    def cards(self):
        data = self.call('tasks/loop')
        if not isinstance(data.get('items'),list):
            raise Problem('无法读取循环列表。')
        return data.get('revision'), [c for c in data['items'] if c.get('contentId')==IMAGE
                                       and isinstance(c.get('taskKey'),str) and c['taskKey']]

    def create(self, revision):
        if not re.fullmatch(r'[0-9a-f]{64}',revision or ''):
            raise Problem('缺少列表版本，请在 Dot App 中添加 Image API 循环卡，再重新读取。')
        out = self.call('tasks/loop', {'revision':revision,'contentId':IMAGE})
        task = out.get('taskKey')
        if not isinstance(task,str) or not task:
            raise Problem('请重新读取卡片列表，确认是否已添加。')
        return task

    def display(self, task, image, immediate=True):
        if not task or image.size!=(296,152):
            raise Problem('未指定图片卡或尺寸错误。')
        stream = io.BytesIO()
        image.save(stream, format='PNG')
        return self.call('image',dict(taskType='loop',taskKey=task,refreshNow=immediate,
                         ditherType='NONE',image=base64.b64encode(stream.getvalue()).decode('ascii')))
