"""Fetch official Linux ARM64 wheels for the offline NAS build, verify PyPI SHA256."""
from pathlib import Path
from urllib.request import urlopen,Request
from concurrent.futures import ThreadPoolExecutor,as_completed
import json,hashlib,time

out=Path(__file__).resolve().parent/'wheels.local.arm64'
packages=[('playwright','1.58.0'),('pillow','11.3.0'),('greenlet','3.5.6'),('pyee','13.0.1'),('typing-extensions','4.16.0')]
def get_info(pair):
    project,version=pair
    with urlopen(f'https://pypi.org/pypi/{project}/{version}/json',timeout=24) as r:
        links=json.load(r)['urls']
    match=[]
    for item in links:
        name=item['filename']
        if name.endswith('none-any.whl') or (name.endswith('aarch64.whl') and 'manylinux' in name and ('cp311-cp311-' in name or 'py3-none-' in name)):
            if item['url'].startswith('https://files.pythonhosted.org/') and Path(name).name==name:match.append(item)
    if len(match)>1:match=[m for m in match if 'manylinux_2_17' in m['filename']]
    assert len(match)==1,(pair,len(match))
    return match[0]

def chunk(meta,start,end):
    for attempt in range(3):
        try:
            req=Request(meta['url'],headers={'Range':'bytes=%d-%d'%(start,end)})
            with urlopen(req,timeout=28) as r:
                if r.status==200 and end-start+1!=meta['size']:raise RuntimeError('range unsupported')
                data=r.read()
                if len(data)!=end-start+1:raise IOError('partial response')
                return start,data
        except (OSError,TimeoutError):
            if attempt==2:raise
            time.sleep(1)
def main():
    out.mkdir(exist_ok=True)
    with ThreadPoolExecutor(6) as pool:
        infos=list(pool.map(get_info,packages))
        jobs={}
        partial={}
        size=0
        for item in sorted(infos,key=lambda m:m['size']):
            fn=item['filename']
            dest=out/fn
            if dest.is_file() and hashlib.sha256(dest.read_bytes()).hexdigest()==item['digests']['sha256']:continue
            partial[fn]={}
            step=2**21
            for a in range(0,item['size'],step):
                jobs[pool.submit(chunk,item,a,min(a+step,item['size'])-1)]=item
        for job in as_completed(jobs):
            info=jobs[job]
            a,b=job.result()
            size+=len(b)
            parts=partial[info['filename']]
            parts[a]=b
            print('downloaded',size,flush=True)
            if sum(map(len,parts.values()))==info['size']:
                allbytes=b''.join(parts[k] for k in sorted(parts))
                assert hashlib.sha256(allbytes).hexdigest()==info['digests']['sha256']
                dest=out/info['filename']
                tmp=dest.with_suffix('.tmp')
                tmp.write_bytes(allbytes)
                tmp.replace(dest)
                print('verified',dest.name,flush=True)

if __name__=='__main__':main()
