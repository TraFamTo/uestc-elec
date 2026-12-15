"""Local records for the desktop dashboard. No changes to automatic readings."""
import json, os, tempfile
from datetime import datetime
from pathlib import Path

def validate(data):
    if type(data) is not dict or set(data)!={'rows','dismissed'}:
        raise ValueError('invalid manual ledger')
    if type(data['rows']) is not list or type(data['dismissed']) is not list:
        raise ValueError('bad lists')
    seen=set()
    for r in data['rows']:
        if type(r) is not dict or set(r)!={'kind','time','n'}:raise ValueError('invalid row')
        k,t,n=r['kind'],r['time'],r['n']
        if k not in ('balance','credit','usage') or type(n) is not int or type(t) is not str:
            raise ValueError('invalid field')
        if len(t)!=16 or datetime.fromisoformat(t).isoformat(timespec='minutes')!=t:
            raise ValueError('invalid time')
        if (k,t) in seen or (k=='credit' and n<=0) or (k=='usage' and n<0):
            raise ValueError('invalid or duplicate')
        seen.add((k,t))
    if not all(isinstance(s,str) and 0<len(s)<=180 for s in data['dismissed']):
        raise ValueError('invalid dismissal')
    return data

def load(path):
    try:raw=path.read_text(encoding='utf-8-sig')
    except FileNotFoundError:return dict(rows=[],dismissed=[])
    return validate(json.loads(raw))

def commit(path,data):
    validate(data)
    tmp=None
    try:
        with tempfile.NamedTemporaryFile('w',encoding='utf8',dir=path.parent,prefix='.manual-',suffix='.tmp',delete=False) as f:
            tmp=Path(f.name)
            json.dump(data,f,ensure_ascii=False,separators=(',',':'))
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        if tmp is not None:tmp.unlink(missing_ok=True)
