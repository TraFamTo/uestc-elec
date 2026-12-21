"""Weather offline coverage: network, cooldowns, independent tray and ink frames."""
import json
import tempfile
import time
import unittest
from datetime import datetime,timedelta
from pathlib import Path
from urllib.error import HTTPError
from unittest.mock import patch
from types import SimpleNamespace
from common import CN
import weather_store as ws
import weather_data as wd
from weather_tray import WeatherTray
from quote_card import card as quote,SAMPLE
from rand0 import card as rand

class Tests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for module,k,n in [(wd,'CACHE_PATH','cache'),(ws,'FILE','config'),(ws,'HISTORY','history')]:
            p=patch.object(module,k,Path(tmp.name)/n)
            p.start()
            self.addCleanup(p.stop)
        self.now=datetime.now(CN).replace(second=0,microsecond=0)
        self.v=dict(value=0,at=self.now.strftime('%Y-%m-%d %H:%M'))
        self.cfg=dict(ws.DEFAULT,enabled=True,rand=True,quote=True)
    def test_fresh_and_missing(self):
        self.assertTrue(ws.fresh(self.v))
        self.assertFalse(ws.fresh(dict(self.v,at='2000-01-01 01:00')))
        self.assertIsNone(wd.temp('9999'))
        d=wd.response(self.now,self.v['at'],0,[(self.v['at'],0),((self.now-timedelta(hours=1)).isoformat(),9999)],9,0,'','','')
        self.assertEqual(len(d['series']),24)
        self.assertEqual([p[1] for p in d['series'][-2:]],[None,0])
    def test_lagged_history(self):
        series=[((self.now-timedelta(hours=i)).isoformat(),i) for i in range(1,25)]
        d=wd.response(self.now,self.v['at'],0,series,9,0,'','','')
        self.assertEqual([p[1] for p in d['series']],list(range(24,0,-1)))

    def test_limits(self):
        for status in (403,429):
            wd.CACHE_PATH.unlink(missing_ok=True)
            with patch.object(wd,"nmc",side_effect=HTTPError('',status,'',{'Retry-After':'7200'},None)) as fetch:
                self.assertIn(str(status),wd.fetch(self.cfg)['error'])
                self.assertIn('暂停',wd.fetch(dict(self.cfg,district='西城区'))['error'])
                self.assertEqual(fetch.call_count,1)
            with patch.object(wd,"open_meteo",return_value=self.v) as fetch:
                self.assertEqual(wd.fetch(dict(self.cfg,source='open'))['data'],self.v)
    def test_rate_and_station(self):
        station=dict(code='NUxad',city='东城',province='北京市')
        raw={'data':dict(real=dict(station=station,publish_time=self.v['at'],weather=dict(temperature=0)))}
        with patch.object(wd,'get_json',side_effect=[[dict(code='ASC',name='北京市')],[station],raw,raw]) as query:
            self.assertEqual(wd.fetch(self.cfg)['data']['value'],0)
            self.assertTrue(wd.fetch(self.cfg)['cached'])
            t=time.time()
            with patch.object(wd.time,'time',return_value=t+1200):
                self.assertTrue(wd.fetch(self.cfg,automatic=True)['cached'])
                self.assertIn('data',wd.fetch(self.cfg))
            self.assertEqual(query.call_count,4)
            self.assertIn('stationid=NUxad',query.call_args.args[0])
    def test_skip_unmatched(self):
        with patch.object(wd,'get_json',side_effect=[[dict(code='ASC',name='北京市')],[dict(city='北京')]]) as query:
            self.assertIn('匹配',wd.fetch(self.cfg)['error'])
            self.assertEqual(query.call_count,2)
    def test_ink(self):
        fake=SimpleNamespace(config=self.cfg,data=self.v,error='',job=None)
        self.assertEqual(WeatherTray.for_screen(fake,'quote'),'0.0°C')
        fake.error='timeout'
        for k,fn in [('rand',rand),('quote',quote)]:
            self.assertEqual(WeatherTray.for_screen(fake,k),'--')
            plain=dict(SAMPLE,sparse=False)
            a=fn(dict(plain,temperature='--'))
            b=fn(dict(plain,temperature='-12.1°C'))
            self.assertEqual(a.crop((0,0,126,110)).tobytes(),b.crop((0,0,126,110)).tobytes())
            self.assertNotEqual(a.tobytes(),b.tobytes())
            self.assertNotEqual(a.tobytes(),fn(plain).tobytes())
            self.cfg[k]=False
            self.assertEqual(WeatherTray.for_screen(fake,k),'')
    def test_storage(self):
        self.assertTrue(ws.validate(self.cfg))
        self.assertFalse(ws.validate(dict(self.cfg,city='invalid')))
        self.assertFalse(ws.validate(dict(self.cfg,source='other')))
        ws.archive(self.cfg,self.v)
        self.assertEqual(json.loads(ws.HISTORY.read_text(encoding='utf8'))['value'],0)

if __name__=='__main__':unittest.main()
