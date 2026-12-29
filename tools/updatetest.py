# SPDX-License-Identifier: GPL-2.0-or-later
"""tools/update.py against a server on this PC, with a key of its own: the good way, and everything that must not get through."""
import http.server, json, os, sys, tempfile, threading, zipfile, io
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent)); import update as u, sign
K = sign.make(2048); N = int(K['n'], 16); OTHER = sign.make(2048); PAGES = {}
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(s):
        b = PAGES.get(s.path)
        if b is None: s.send_error(404); return
        if isinstance(b, tuple): s.send_response(200); s.send_header('Content-Length', str(b[1])); s.end_headers(); s.wfile.write(b[0]); return
        if isinstance(b, str): s.send_response(302); s.send_header('Location', b); s.end_headers(); return
        s.send_response(200); s.send_header('Content-Length', str(len(b))); s.end_headers(); s.wfile.write(b)
    def log_message(s, *a): pass
S = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H); threading.Thread(target=S.serve_forever, daemon=True).start(); PAGE = f'http://127.0.0.1:{S.server_port}/'
def files(v, **more): return {'damascus_inf.exe': b'exe ' + v.encode(), 'READ ME.txt': b'read', 'app/tools/main.py': b'main ' + v.encode(), 'app/tools/update.py': b'up', 'app/python/python.exe': b'py', 'app/server/a.py': b'same', 'app/version.txt': v.encode(), **more}
def pack(v, f=None):
    f = f or files(v); f['app/files.txt'] = '\n'.join(sorted([*f, 'app/files.txt'])).encode(); b = io.BytesIO()
    with zipfile.ZipFile(b, 'w', zipfile.ZIP_DEFLATED) as z: [z.writestr(n, x) for n, x in f.items()]
    return b.getvalue()
def offer(v, b, key=K, name=None, **more):
    t = Path(tempfile.mkdtemp()) / 'x.zip'; t.write_bytes(b); import hashlib; d = dict(version=v, size=len(b), sha256=hashlib.sha256(b).hexdigest()); d['sign'] = sign.sign(d, key); d.update(more); PAGES.clear(); PAGES['/latest/download/latest.json'] = json.dumps(d).encode(); PAGES[f'/download/v{d["version"]}/damascus_inf.zip'] = b
def home(v='0.1.5'):
    t = Path(tempfile.mkdtemp()) / 'Žarko ä'; f = files(v, **{'app/tools/gone.py': b'old'}); f['app/files.txt'] = '\n'.join(sorted([*f, 'app/files.txt'])).encode()
    for n, x in {**f, 'app/user/account.json': b'mine', 'app/server/data/jobs.json': b'made here', 'app/logs/x.log': b'log', 'Destiny (Game)/big': b'game'}.items(): (t / n).parent.mkdir(parents=True, exist_ok=True); (t / n).write_bytes(x)
    return t
def state(t): return {p.relative_to(t).as_posix(): p.read_bytes() for p in t.rglob('*') if p.is_file() and 'update' not in p.relative_to(t).parts}
L = []; log = lambda *a: L.append(' '.join(map(str, a)))
def run(t, page=PAGE): L.clear(); return u.update(t, log, page=page, n=N, plain=True)
MINE = {'app/user/account.json': b'mine', 'app/server/data/jobs.json': b'made here', 'app/logs/x.log': b'log', 'Destiny (Game)/big': b'game'}
def refused(what, t=None, page=PAGE):
    t = t or home(); was = state(t); assert run(t, page) is None, what; assert state(t) == was, what + ': something changed'; print('  refused:', what, '|', L[-1])

# the good way: new files come, old ones go, what is the person's stays; the second time nothing happens; while python.exe and the exe are in use
t = home(); offer('0.1.10', pack('0.1.10', files('0.1.10', **{'app/tools/new.py': b'n'}))); a, b = (os.open(t / n, os.O_RDONLY) for n in ('READ ME.txt', 'app/server/a.py')); assert run(t) == '0.1.10', L; os.close(a); os.close(b); s = state(t)
assert s['app/version.txt'] == b'0.1.10' and s['app/tools/main.py'] == b'main 0.1.10' and s['app/tools/new.py'] == b'n' and 'app/tools/gone.py' not in s and all(s[n] == x for n, x in MINE.items()); print('  update: ok |', L[-1]); assert run(t) is None and 'newest' in L[-1] and not (t / 'app/update').exists()
# sent on to another address, as GitHub does
t = home(); PAGES['/there'] = PAGES['/download/v0.1.10/damascus_inf.zip']; PAGES['/download/v0.1.10/damascus_inf.zip'] = PAGE + 'there'; assert run(t) == '0.1.10', L
good = pack('0.1.6'); offer('0.1.6', good, OTHER); refused('signed by somebody else')
offer('0.1.6', good); d = json.loads(PAGES['/latest/download/latest.json']); d['version'] = '0.1.7'; PAGES['/latest/download/latest.json'] = json.dumps(d).encode(); PAGES['/download/v0.1.7/damascus_inf.zip'] = good; refused('an old signature under a new number')
offer('0.1.4', pack('0.1.4')); refused('an older version')
offer('0.1.6', good); PAGES['/download/v0.1.6/damascus_inf.zip'] = good[:-9] + b'123456789'; refused('another file of the same size')
offer('0.1.6', good); PAGES['/download/v0.1.6/damascus_inf.zip'] = (good[:300], len(good)); refused('cut off on the way')
offer('0.1.6', good); PAGES['/download/v0.1.6/damascus_inf.zip'] = good + b'x' * 99999; refused('larger than said')
offer('0.1.6', good); del PAGES['/download/v0.1.6/damascus_inf.zip']; refused('the file is not there yet')
offer('0.1.6', pack('0.1.7')); refused('another version inside')
for n in ('app/user/account.json', 'app/logs/you/x',  '../x.txt', 'app/tools/../../x', 'C:/x', 'app/run/x.dll', 'setup.exe', 'app/tools//x'): offer('0.1.6', pack('0.1.6', files('0.1.6', **{n: b'x'}))); refused('a file at ' + n)
offer('0.1.6', pack('0.1.6', {'app/version.txt': b'0.1.6'})); refused('half a release')
for x in (b'', b'[]', b'{"version": 5}', b'<html>', b'x' * 9999, json.dumps(dict(version='0.1.6', size=5, sha256='0' * 64, sign='-5')).encode()): PAGES['/latest/download/latest.json'] = x; refused(f'nonsense {x[:14]}')
PAGES.clear(); refused('no such page'); refused('no internet', page='http://127.0.0.1:9/'); refused('not https', page='http://example.invalid/')
# a file that cannot be moved: everything goes back
offer('0.1.6', good); t = home(); was = state(t); real = os.replace; n = [0]
def stuck(a, b):
    if str(b).endswith('version.txt') and 'new' in Path(a).parts: raise PermissionError(5, 'held')
    return real(a, b)
u.os.replace = stuck; assert run(t) is None; u.os.replace = real; assert state(t) == was, 'not all of it went back'; print('  a file is held: all back |', L[-1])
t = home(); (t / 'app/user/update.txt').write_text('no'); refused('switched off by the person', t)
assert u.version('0.1.10') > u.version('0.1.9') > u.version('') and u.N, 'the real key is missing'; print('update test: pass')
