"""One-time import via stdin. Never bake account data or readings into an image."""
import json,sys,os
import common,manual
from server import DATA,HISTORY,SETTINGS,BOOK,atomic,rows

def seed(d):
    os.umask(0o077)
    if any(p.exists() for p in [HISTORY,SETTINGS,BOOK]):
        if rows()==d['rows'] and manual.load(BOOK)==d['book'] and common.settings(SETTINGS)==d['config']:
            print('SEED_OK')
            return
        raise SystemExit('Destination has different data, stopping without replacement.')
    config=d['config']
    if not common.validate(config):raise ValueError('bad config')
    manual.validate(d['book'])
    if any(r.get('kind')!='balance' for r in d['rows']):raise ValueError('bad history')
    manual.validate(dict(rows=[{k:r[k] for k in ('kind','n','time')} for r in d['rows']],dismissed=[]))
    common.write_js(HISTORY,'elecHistory',d['rows'])
    manual.commit(BOOK,d['book'])
    atomic(SETTINGS,json.dumps(config,ensure_ascii=False))
    (DATA/'login.required').touch()
    if rows()!=d['rows'] or manual.load(BOOK)!=d['book'] or common.settings(SETTINGS)!=config:
        raise RuntimeError('import check failed')
    print('SEED_OK')

if __name__=='__main__':seed(json.load(sys.stdin))
