"""Dashboard credentials only. The school browser remains separate."""
import base64,hashlib,hmac,json,secrets,os
from threading import RLock

def derive(password,salt):
    return hashlib.scrypt(password,salt=salt,n=32768,r=8,p=3,maxmem=67108864,dklen=32)

class Account:
    def __init__(self,key,initial=None):
        self.file=key.with_name('account.json')
        self.key=key
        self.lock=RLock()
        self.secret=secrets.token_bytes(32)
        self.cached=None
        if self.file.exists():
            d=json.loads(self.file.read_text(encoding='utf8'))
            self.name=d['name']
            self.initial=d.get('initial',False)
            self.salt=bytes.fromhex(d['salt'])
            self.digest=bytes.fromhex(d['hash'])
        else:
            self.initial=False
            self.name='elec'
            if initial is None:
                if not key.exists():
                    with key.open('x',encoding='ascii') as stream:
                        stream.write(secrets.token_urlsafe(24))
                initial=key.read_text(encoding='ascii').strip()
                if not initial:raise ValueError('Empty dashboard key')
                self.initial=True
            self.cached=self.tag(initial.encode())
            self.salt=None

    def tag(self,pwd):
        return hmac.digest(self.secret,pwd,'sha256')

    def verify(self,value):
        if not value.startswith('Basic ') or len(value)>4096:return False
        try:
            name,raw=base64.b64decode(value[6:],validate=True).split(b':',1)
        except (ValueError,UnicodeError):return False
        with self.lock:
            if name!=self.name.encode():return False
            tag=self.tag(raw)
            if self.cached is not None:return hmac.compare_digest(tag,self.cached)
            if not hmac.compare_digest(derive(raw,self.salt),self.digest):return False
            self.cached=tag
            return True

    def change(self,d):
        name,current,new=(d.get(k) for k in ('username','current','password'))
        if not all(isinstance(v,str) for v in (name,current,new)):raise ValueError()
        name=name.strip()
        if not 1<=len(name)<=40 or ':' in name or not name.isprintable():
            return 400,dict(error='用户名须为 1 至 40 个字符，不能包含冒号。')
        if new and (len(new)<10 or len(new)>128 or not new.isprintable()):
            return 400,dict(error='新密码须为 10 至 128 个可打印字符。')
        with self.lock:
            if not self.cached or not hmac.compare_digest(self.tag(current.encode()),self.cached):
                return 403,dict(error='当前看板密码不正确。')
            if name==self.name and (not new or new==current):
                return 400,dict(error='请修改用户名或设置新密码。')
            raw=(new or current).encode()
            if self.initial and (not new or new==current):return 400,dict(error='请同时设置新的看板密码。')
            self.store(name,raw,False)
            return 200,dict(username=name)

    def store(self,name,raw,initial):
        salt=secrets.token_bytes(16)
        digest=derive(raw,salt)
        tmp=self.file.with_suffix('.tmp')
        tmp.write_text(json.dumps(dict(name=name,salt=salt.hex(),hash=digest.hex(),initial=initial)),encoding='utf8')
        tmp.replace(self.file)
        self.initial=initial
        self.name,self.salt,self.digest=name,salt,digest
        self.cached=self.tag(raw)
        try:self.key.unlink(missing_ok=True)
        except OSError:pass
