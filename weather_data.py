"""Weather worker shared by Windows and Docker. See THIRD_PARTY.md for region credits."""
import json
import math
import re
import time
import urllib.request
from urllib.error import HTTPError
from urllib.parse import urlencode
from datetime import datetime,timedelta
from email.utils import parsedate_to_datetime
from common import ROOT,CN,messages,send
from weather_store import validate,read_json,atomic,identity,REGION_FILE

REGIONS = read_json(REGION_FILE, {})
NMC = "https://www.nmc.cn/rest/"
CACHE_PATH = ROOT/"weather-cache.local.json"
MINIMUM = 600
CACHE = {}

class Unavailable(Exception):
    pass


def get_json(url):
    request=urllib.request.Request(url,headers={"Accept":"application/json","User-Agent":"UestcElecWeather/1.0"})
    with urllib.request.urlopen(request,timeout=7) as resp:
        return json.loads(resp.read(1024*1024))


def cached(key, ttl, fetch):
    pair=CACHE.get(key)
    if pair and 0 <= time.time()-pair[0] < ttl:
        return pair[1]
    value=fetch()
    if not isinstance(value,list) or not value:
        raise Unavailable("地区列表暂不可用。")
    CACHE[key]=[time.time(),value]
    atomic(CACHE_PATH,CACHE)
    return value


def temp(value):
    try:
        n = float(value)
        if math.isfinite(n) and -90 <= n <= 65:
            return round(n, 1)
    except (TypeError, ValueError):
        pass
    return None


def date(value):
    dt = datetime.fromisoformat(value)
    return dt.astimezone(CN) if dt.tzinfo else dt.replace(tzinfo=CN)


def response(now, reading, value, records, high, low, description, link, site):
    t = temp(value)
    if t is None:
        raise Unavailable("该地区暂缺气温读数，请稍后刷新。")
    at = date(reading)
    if at > now + timedelta(minutes=10):
        raise Unavailable("数据时间超前，请检查本机时间。")
    by_hour = {}
    for when, number in records:
        if not when:
            continue
        stamp = date(when)
        if stamp <= now and temp(number) is not None:
            by_hour[stamp.replace(minute=0,second=0,microsecond=0)] = temp(number)
    # The hourly observation collection can lag the current reading by one hour.
    end = min(at, now).replace(minute=0,second=0,microsecond=0)
    if by_hour and max(by_hour)==end-timedelta(hours=1):
        end=max(by_hour)
    hours = [end - timedelta(hours=i) for i in range(23,-1,-1)]
    return dict(value=t, at=at.strftime("%Y-%m-%d %H:%M"), stale=(now-at).total_seconds() > 7200,
                high=temp(high), low=temp(low), description=description, link=link, site=site,
                series=[[h.strftime("%m-%d %H:%M"), by_hour.get(h)] for h in hours])


def simple(s):
    return re.sub(r"(特别行政区|维吾尔自治区|壮族自治区|回族自治区|自治区|省|市)$","",s)


def nmc(province, city, district):
    provinces = cached("provinces",7*86400,lambda: get_json(NMC+"province/all"))
    area = next((p["code"] for p in provinces if simple(p["name"]) == simple(province)),None)
    if not area:
        raise Unavailable("中央气象台未列出这个省份。")
    stations = cached("stations:"+area,7*86400,lambda: get_json(NMC+"province/"+area))
    names = [district]
    if len(district)>2 and district[-1] in "区县市":
        names.append(district[:-1])
    match = None
    for name in dict.fromkeys(names):
        matches = [s for s in stations if s["city"] == name]
        if not matches:
            continue
        # Short names may identify different counties in a single province.
        owners = {c for c,ds in REGIONS[province].items() for d in ds
                  if name in (d, d[:-1] if d[-1] in "区县市" else d)}
        if len(matches)==1 and owners == {city}:
            match = matches[0]
            break
    if not match:
        raise Unavailable("中央气象台没有可唯一匹配的区县站点，请更换地区或切换到 Open-Meteo。")
    info = get_json(NMC+"weather?"+urlencode({"stationid":match["code"]})).get("data")
    if not info or not info.get("real"):
        raise Unavailable("中央气象台暂未返回该站实况，请稍后刷新。")
    real = info["real"]
    station = real["station"]
    if station.get("code") != match["code"] or station.get("city") != match["city"] or simple(station["province"]) != simple(province):
        raise Unavailable("返回的站点与所选地区不一致，已停止显示。")
    weather = real["weather"]
    now = datetime.now(CN)
    days = (info.get("predict") or {}).get("detail") or []
    today = next((d for d in days if d.get("date")==now.date().isoformat()),{})
    day = (today.get("day") or {}).get("weather") or {}
    night = (today.get("night") or {}).get("weather") or {}
    desc = weather.get("info")
    if desc in (None,"","-","9999"):
        desc = "今日预报" if day.get("temperature") is not None else "区县实况"
    history = [(i.get("time"),i.get("temperature")) for i in info.get("passedchart") or []]
    path = station.get("url") or ""
    link = "https://www.nmc.cn"+(path if path.startswith("/publish/forecast/") else "/")
    return response(now,real["publish_time"],weather["temperature"],history,
                    day.get("temperature"),night.get("temperature"),desc,link,station['city']+"站")


def open_meteo(coords):
    if not coords:
        raise Unavailable("该地区尚无区县中心坐标，请选择其他地区。")
    lat,lon = coords[:2]
    url = "https://api.open-meteo.com/v1/forecast?"+urlencode(dict(
        latitude=lat,longitude=lon,current="temperature_2m,weather_code",
        hourly="temperature_2m",daily="temperature_2m_max,temperature_2m_min",
        timezone="Asia/Shanghai",past_days=1,forecast_days=1))
    data = get_json(url)
    now = datetime.now(CN)
    cur = data["current"]
    hourly = data["hourly"]
    days = data["daily"]
    idx = days["time"].index(now.date().isoformat())
    code = cur.get("weather_code")
    desc = {0:"晴",1:"大部晴朗",2:"局部多云",3:"阴",45:"雾",48:"雾凇"}.get(code)
    if desc is None:
        desc = ("雷雨" if code in (95,96,99) else "雪" if code in (71,73,75,77,85,86)
                else "雨" if code in (51,53,55,56,57,61,63,65,66,67,80,81,82) else "模型估算")
    return response(now,cur["time"],cur["temperature_2m"],zip(hourly["time"],hourly["temperature_2m"]),
                    days["temperature_2m_max"][idx],days["temperature_2m_min"][idx],
                    desc,"https://open-meteo.com/",f"区县中心附近 {lat:.2f}°N, {lon:.2f}°E")



def retry_after(headers, now):
    raw=(headers or {}).get("Retry-After","")
    try:
        return max(3600,int(raw))
    except (TypeError,ValueError):
        try:
            return max(3600,parsedate_to_datetime(raw).timestamp()-now)
        except (ValueError,TypeError,OverflowError):
            return 3600


def fetch(config, automatic=False):
    global CACHE
    if not validate(config,REGIONS) or not config["enabled"]:
        return dict(error="请选择有效地区并启用气温采集。")
    CACHE=read_json(CACHE_PATH,{})
    src,p,c,d=identity(config)
    key="|".join((src,p,c,d))
    clock=time.time()
    limited=CACHE.get("block:"+src,0)
    if limited>clock:
        until=datetime.fromtimestamp(limited,CN).strftime("%m-%d %H:%M")
        return dict(error=f"该来源已暂停请求，{until} 后可重试。")
    records=CACHE.setdefault("places",{})
    for k in list(records):
        if clock-records[k]["time"]>86400:
            del records[k]
    prev=records.get(key)
    if prev and 0<=clock-prev["time"]<(3600 if automatic else MINIMUM):
        if "data" in prev:
            return dict(data=prev["data"],cached=True)
        return dict(error=prev.get("error","查询未完成")+(" 自动采集将在下一小时重试。" if automatic else " 10 分钟内不重复请求。"),cached=True)
    if 0<=clock-CACHE.get("last:"+src,0)<2:
        return dict(error="切换较快，请稍等两秒再查。")
    CACHE["last:"+src]=clock
    entry=records[key]={"time":clock}
    atomic(CACHE_PATH,CACHE)
    try:
        result=nmc(p,c,d) if src=="nmc" else open_meteo(REGIONS[p][c][d])
        entry["data"]=result
    except HTTPError as exc:
        if exc.code in (403,429):
            cooldown=86400 if exc.code==403 else retry_after(exc.headers,clock)
            block=clock+cooldown
            CACHE["block:"+src]=block
            until=datetime.fromtimestamp(block,CN).strftime("%m-%d %H:%M")
            entry["error"]=f"来源返回 HTTP {exc.code}，暂停该来源至 {until}。"
        else:
            entry["error"]=f"气象服务返回 HTTP {exc.code}。"
    except Unavailable as exc:
        entry["error"]=str(exc)
    except (OSError,TimeoutError):
        entry["error"]="气象服务连接失败，请检查网络。"
    except (KeyError,ValueError,TypeError,AttributeError,IndexError):
        entry["error"]="气象接口数据不完整。"
    atomic(CACHE_PATH,CACHE)
    return {k:v for k,v in entry.items() if k!="time"}


if __name__=="__main__":
    request=next(messages())
    try:
        send(**fetch(request["config"],request.get("automatic",False)))
    except Exception:
        send(error="气温查询未完成，请检查本地缓存与网络。")
