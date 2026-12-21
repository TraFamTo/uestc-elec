"""Private weather state, separate from the electricity ledger."""
import json
from datetime import datetime
from common import ROOT,CN

REGION_FILE=ROOT/"weather_regions.json"
FILE=ROOT/"weather.local.json"
HISTORY=ROOT/"weather-history.local.jsonl"
DEFAULT=dict(enabled=False,source="nmc",province="北京市",city="北京市",district="东城区",quote=False,rand=False)


def read_json(path,fallback):
    try:
        obj=json.loads(path.read_text(encoding="utf-8-sig"))
        return obj if isinstance(obj,dict) else fallback
    except (OSError,ValueError):
        return fallback


def atomic(path,obj):
    tmp=path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj,ensure_ascii=False,separators=(",",":")),encoding="utf8")
    tmp.replace(path)


def identity(cfg):
    return tuple(cfg[k] for k in ("source","province","city","district"))


def validate(cfg,regions=None):
    if not isinstance(cfg,dict) or set(cfg)!=set(DEFAULT):
        return False
    if any(type(cfg[k])!=type(v) for k,v in DEFAULT.items()) or cfg["source"] not in ("nmc","open"):
        return False
    if regions is None:
        regions=read_json(REGION_FILE,{})
    return cfg["district"] in regions.get(cfg["province"],{}).get(cfg["city"],{})


def fresh(data):
    try:
        age=(datetime.now(CN)-datetime.fromisoformat(data["at"]).replace(tzinfo=CN)).total_seconds()
        return -600<=age<=7200 and type(data["value"]) in (int,float) and -90<=data["value"]<=65
    except (KeyError,TypeError,ValueError):
        return False


def archive(cfg,data):
    record=dict(zip(("source","province","city","district"),identity(cfg)))
    record.update(at=data["at"],value=data["value"],checked=datetime.now(CN).isoformat(timespec="minutes"))
    with HISTORY.open("a",encoding="utf8") as out:
        out.write(json.dumps(record,ensure_ascii=False)+chr(10))
