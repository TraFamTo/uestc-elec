"""Append missing Windows automatic readings; reject conflicts. Only progress is logged."""

MERGE="""from server import DATA,HISTORY,BOOK,manual,rows,common
import json,zlib,base64,sys
data=json.loads(zlib.decompress(base64.b64decode(sys.stdin.buffer.read())))
before=HISTORY.read_bytes()
dest=rows()
known={r['time']:r for r in dest}
if manual.load(BOOK)!=data['book']:
    raise SystemExit('Manual entries differ. No data overwritten.')
add=[]
for row in data['rows']:
    t=row['time']
    if t in known:
        if known[t]['n']!=row['n']:raise SystemExit('Conflicting reading. No data overwritten.')
    else:add.append(row)
if add:
    merged=sorted(dest+add,key=lambda r:r['time'])
    tmp=DATA/'history.sync.js'
    common.write_js(tmp,'elecHistory',merged)
    if HISTORY.read_bytes()!=before:raise SystemExit('Data changed during import; please retry.')
    if not (DATA/'history.before-sync').exists():(DATA/'history.before-sync').write_bytes(before)
    tmp.replace(HISTORY)
saved=rows()
assert all(r in saved for r in data['rows']) and all(r in saved for r in dest)
print('VERIFY local=%d added=%d nas=%d manual=%d'%(len(data['rows']),len(add),len(saved),len(data['book']['rows'])))
print('SIGNIN pending' if (DATA/'login.required').exists() else 'SIGNIN ready')
"""
