"""All requests use an in-memory Dot fixture. Encryption uses a temporary user-scope file."""
import json
import base64
import tempfile
from pathlib import Path
from unittest import TestCase,main
from unittest.mock import patch
from quote_store import Store
from quote_worker import execute,tag
from quote_api import IMAGE,Problem
from quote_card import SAMPLE,card,battery_label

KEY='example_private_dummy_token'
DEVICE='fake-device-1234'
TASK='dummy-image-card-5432'

class QuoteTests(TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store=Store(Path(tmp.name)/'test.dpapi')
        self.calls=[]
        self.items=[dict(contentId=IMAGE,taskKey='other'),dict(contentId=IMAGE,taskKey=TASK)]
        self.interval=dict(powerMs=60000,batteryMs=3600000)
        self.bad=None
        m=patch('quote_api.request',side_effect=self.fake)
        m.start()
        self.addCleanup(m.stop)

    def fake(self,key,path,payload=None):
        self.calls.append((path,payload))
        if self.bad:raise self.bad
        if path=='/devices':return [dict(model='quote_0',id=DEVICE)]
        route=path.split('/')[-1]
        if route=='status':return dict(status=dict(battery='0%',current='电量过低'))
        if route=='settings':
            if payload:self.interval.update(payload['interval'])
            return dict(interval=self.interval)
        if route=='loop':
            if payload:
                self.items.append(dict(contentId=IMAGE,taskKey='new'))
                return dict(taskKey='new')
            return dict(items=self.items,revision='a'*64)
        if route=='image':return dict(message='OK')
        raise AssertionError()

    def invoke(self,op,**kwargs):
        out=execute(dict(op=op,**kwargs),self.store)
        for secret in (KEY,TASK,DEVICE):
            self.assertNotIn(secret,json.dumps(out))
        return out

    def connect(self):
        out=self.invoke('connect',token=KEY)
        self.assertEqual(out['auth'],'有效')
        self.assertEqual(out['level'],'0%')
        self.assertTrue(out['low'])
        self.assertFalse(out['task'])
        self.assertEqual(len(out['cards']),2)
        self.assertTrue(self.invoke('bind',id=tag(TASK))['ok'])

    def test_secret(self):
        self.connect()
        self.assertNotIn(KEY.encode(),self.store.path.read_bytes())
        self.assertEqual(self.store.read()['key'],KEY)
        self.assertTrue(self.invoke('boot')['ok'])
        self.invoke('off')
        self.calls.clear()
        for op in ('manual','scheduled','recovered','retry','expired','boot','check'):self.invoke(op)
        self.assertFalse(self.calls)
        self.assertTrue(self.invoke('connect')['ok'])
        self.assertFalse(self.invoke('clear')['saved'])
        self.assertFalse(self.store.path.exists())

    def test_upload(self):
        self.connect()
        self.assertFalse(self.invoke('plan',auto=True,minutes=60)['ok'])
        self.assertFalse(any(p for _,p in self.calls))
        self.assertTrue(self.invoke('test')['tested'])
        self.assertTrue(self.invoke('plan',auto=True,minutes=30)['auto'])
        with patch('rand0.summary',return_value=SAMPLE):
            for op in ('scheduled','manual','expired','recovered','retry','send'):
                self.assertTrue(self.invoke(op)['ok'])
                path,body=self.calls[-1]
                self.assertTrue(path.endswith('/image'))
                self.assertEqual(body['taskKey'],TASK)
                self.assertTrue(body['refreshNow'])
                self.assertTrue(base64.b64decode(body['image']).startswith(b'\x89PNG'))
        self.items.pop()
        self.assertFalse(self.invoke('manual')['auto'])
        self.assertTrue(self.calls[-1][0].endswith('/loop'))

    def test_settings(self):
        self.connect()
        self.assertEqual(self.invoke('create')['task'],tag('new'))
        before=dict(battery=60,power=1)
        self.assertTrue(self.invoke('interval',battery=60,power=22,before=before)['ok'])
        self.assertEqual(self.calls[-2][1],{'interval':{'powerMs':1320000}})
        self.assertFalse(self.invoke('interval',battery=20,power=5,before=before)['ok'])
        self.assertFalse(self.invoke('interval',battery=0,power=1,before=dict(power=22,battery=60))['ok'])

    def test_errors(self):
        self.connect()
        self.bad=Problem('offline')
        self.assertEqual(self.invoke('check')['auth'],'暂时无法验证')
        self.bad=Problem('denied',401)
        self.assertEqual(self.invoke('check')['auth'],'无效')
        self.bad=Problem('limited',429,35)
        self.assertEqual(self.invoke('check')['delay'],35)
        self.calls.clear()
        self.invoke('check')
        self.assertFalse(self.calls)

    def test_frames(self):
        for raw,expected in [('0%','0%'),('100%','100%'),('已连接电源','插电'),('101%','--'),(None,'--')]:
            self.assertEqual(battery_label(raw),expected)
        for img in (card(SAMPLE,'100%',True),card(SAMPLE,'插电',expired=True),
                    card(dict(SAMPLE,remaining='1200天23小时',balance='99999.99'),'充电中')):
            self.assertEqual(img.size,(296,152))
            self.assertEqual(img.mode,'1')

if __name__=='__main__':main()
