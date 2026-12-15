"""Session-bound, ordered HTTPS transport for the local noVNC display."""
import re,select,secrets,socket,time
from pathlib import Path
from threading import Event,Lock

LIB=Path('/usr/share/novnc').resolve()
CODE=Path('/tmp/elec-vnc')

def module(path):
    if not re.fullmatch(r'/novnc/(core|vendor)/[A-Za-z0-9_./-]+\.js',path):return None
    file=(LIB/path.removeprefix('/novnc/')).resolve()
    return file if file.is_relative_to(LIB) and file.is_file() else None

class Screen:
    def __init__(self):
        self.cancel=Event()
        self.uid=None
        self.active=False
        self.io=Lock()
        self.peer=None
        self.touch=0

    def start(self):
        code=secrets.token_hex(4)
        with CODE.open('x') as f:f.write(code+'\n')
        self.uid=secrets.token_urlsafe(24)
        self.cancel.clear()
        self.touch=time.monotonic()
        self.active=True
        self.sequence=0
        return dict(code=code,id=self.uid)

    def stopped(self):
        # A tab may disappear before its keepalive POST reaches the server.
        # Both the display stream and state poll renew this lease.
        limit=12 if self.sequence else 40
        return self.cancel.is_set() or time.monotonic()-self.touch>limit

    def finish(self):
        self.active=False
        self.uid=None
        with self.io:
            if self.peer:
                self.peer.close()
                self.peer=None
        CODE.unlink(missing_ok=True)

    def ready(self):
        if not self.active or self.cancel.is_set():return False
        with self.io:
            if not self.peer:
                try:self.peer=socket.create_connection(('127.0.0.1',5900),.35)
                except OSError:return False
                self.peer.settimeout(2)
        return True

    def transfer(self,uid,seq,body):
        # Never log or persist the contents of the display stream.
        with self.io:
            if not self.active or uid!=self.uid or not self.peer or self.cancel.is_set() or seq!=str(self.sequence):
                return 409,b''
            self.touch=time.monotonic()
            self.sequence+=1
            try:
                if body:self.peer.sendall(body)
                if not select.select([self.peer],[],[],.10)[0]:return 200,b''
                chunk=self.peer.recv(262144)
                if chunk:return 200,chunk
            except OSError:pass
            return 410,b''
