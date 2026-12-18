"""Private Windows Quote/0 settings. Never return this object to the UI."""
import hashlib
import json
import os
from pathlib import Path
import tempfile
from common import ROOT

def location():
    tag = hashlib.sha256(str(ROOT).lower().encode()).hexdigest()[:16]
    return Path(os.environ['LOCALAPPDATA']) / 'UestcElec' / ('quote-' + tag + '.dpapi')

def defaults():
    return dict(enabled=False, key='', device='', task='', auto=False,
                tested=False, limited=0)

class Store:
    def __init__(self, path=None):
        self.path = path or location()

    def read(self):
        if not self.path.exists():
            return defaults()
        import win32crypt
        _, raw = win32crypt.CryptUnprotectData(self.path.read_bytes(), None, None, None, 1)
        return {**defaults(), **json.loads(raw)}

    def save(self, config):
        import win32crypt
        raw = json.dumps(config, separators=(',', ':')).encode()
        blob = win32crypt.CryptProtectData(raw, 'Elec Quote/0', None, None, None, 1)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=self.path.parent, delete=False) as tmp:
            name = Path(tmp.name)
            try:
                tmp.write(blob)
                tmp.flush()
                os.fsync(tmp.fileno())
            except Exception:
                tmp.close()
                name.unlink(missing_ok=True)
                raise
        try:
            name.replace(self.path)
        finally:
            name.unlink(missing_ok=True)

    def clear(self):
        self.path.unlink(missing_ok=True)
