# SPDX-License-Identifier: GPL-2.0-or-later
"""The rolling release (the owner's wish, 27 Dec 2026): before the game starts, main.py asks our page on GitHub whether there is something newer, fetches it and puts it in place. Nobody has to download by hand again.
    latest.json beside the zip of a release: {"version": "0.1.6", "size": .., "sha256": .., "sign": ..}. sign is made by tools/sign.py with a key that is nowhere but with the owner: whoever gets into the account on GitHub, or between us and it, still cannot
    run anything on a player's PC. Version, size and checksum are signed together, and only a higher version is taken: an old release cannot be passed off as a new one.
Without the internet, or when anything is not as it should be, the game starts as it is. user/update.txt with the word no: never ask.
Never touched: app/user, app/logs, app/run, app/game, what this PC made in app/server/data, and the person's own files beside app.
A star (mac/keep.py) asks and checks with the same functions, newest() and get(), and puts the files in place by itself."""
import ctypes, hashlib, json, os, re, shutil, subprocess, threading, time, zipfile
from ctypes import wintypes as w
from pathlib import Path
PAGE = 'https://github.com/chopsinf/damascus_inf/releases/'; MOST = 60 << 20; E = 65537
N = 0xc8d916241069b59f8976b63f601082aa340cb2e570a88f32d801e5a044d163c5b1ba95f5a68a8b50e9d5103ba5c81cf9ddedea72d017abc8d681ce1f103783ef819d043e96890340aac9bd79dbf84373df51d895083db2a6ebb4c87352e18e9eed45064bcc75a06e7c899e8b23ebb00c6e05ebdb426412b73629fe1c5e3b62dedb8da86e848cc6657b0372631a9b332d7ff14ac876e429c0e319ef11dc1bac7757ae61471649b8af41c3b861b9f8e2b2486c11842a274d9280619aa0783d0336724892c62da23868eea14744de5a927428658bd99e24d79032f8ac8f811357099f558b94dafd84510abffb3df21d6bfc0fe89a28d018fa144ce42feec102f2519dd4bff50cae4915605c9d1ef6bae1cbb02577092142a96028f292e94b03021a08abe8ef4adea5b0c1f12f6ad5dbfee2dfc4695540ce0ed469df5cb5554c1b042f12ba0995f54b9be01b07757f8ccc642cb25a860ae2e4fc1628c4d50b9a0c41b8ad913dc99e2a1ad1546a297aa7925366c7dab22dbeebf78d0794246ca93365      # KEY: the public half, written here by tools/sign.py new
OURS = re.compile(r'(?:damascus_inf\.exe|READ ME\.txt|app/(?:LICENSE|version\.txt|files\.txt)|app/(?:source|server|tools|python|ours|start)/.+|app/logs/(?:logs go here\.txt|iat\.json|perks/.+))')
class No(Exception): pass
SLOW = 25      # seconds curl may take to reach GitHub, looking the name up included: on the star each name takes 4 s and a download needs four of them; with 4 s it gave up (1 Jan 2027)
NT = os.name == 'nt' and not os.environ.get('D1_MAC_TEST')

def version(t):
    """'0.1.5' -> (0, 1, 5); anything else: older than all."""
    return tuple(map(int, t.split('.'))) if re.fullmatch(r'\d{1,4}(\.\d{1,4}){1,3}', t or '') else (0,)
def words(d): return f'damascus_inf {d["version"]} {d["size"]} {d["sha256"]}'.encode()
def padded(b, n):
    """PKCS #1 v1.5 with SHA-256, as it has to come out of the signature."""
    t = bytes.fromhex('3031300d060960864801650304020105000420') + hashlib.sha256(b).digest(); return b'\0\1' + b'\xff' * (n - len(t) - 3) + b'\0' + t
def signed(d, n=None):
    n = n or N; k = (n.bit_length() + 7) // 8
    try: s = int(d['sign'], 16)
    except (KeyError, TypeError, ValueError): return False
    return k >= 256 and 0 < s < n and pow(s, E, n).to_bytes(k, 'big') == padded(words(d), k)

# ---- the web, as Windows does it: its certificates, its proxy. Our small Python has no TLS of its own.
def by_curl(url, out, most, wait, told, plain):
    """The same on a Mac: curl is part of macOS and knows its certificates. No settings of the person's (-q), https only, also after being sent on."""
    c = shutil.which('curl'); kinds = '=https,http' if plain else '=https'; n = 0; keep = []
    if not c: raise No('no curl')
    p = subprocess.Popen([c, '-q', '-sSfL', '--proto', kinds, '--proto-redir', kinds, '--max-redirs', '5', '--connect-timeout', str(max(SLOW, wait // 1000)), '--speed-limit', '1', '--speed-time', str(max(SLOW, wait // 1000)), '-A', 'damascus_inf', '--url', url], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    stop = threading.Timer(1800, p.kill); stop.daemon = True; stop.start()
    try:
        with open(out, 'wb') if out else open(os.devnull, 'wb') as f:
            while b := p.stdout.read(1 << 16):
                n += len(b)
                if n > most: raise No('too large')
                (f.write if out else keep.append)(b); told(n, 0)
        if p.wait(20): raise No(f'curl {p.returncode}')
        return n if out else b''.join(keep)
    except subprocess.TimeoutExpired: raise No('curl does not end')
    finally: stop.cancel(); p.poll() is None and p.kill(); p.stdout.close(); p.wait()
def fetch(url, out=None, most=MOST, wait=6000, told=lambda n, of: None, plain=False):
    """What is at that address: bytes, or written into the file `out`. https only, also after being sent on (plain: tests on this PC)."""
    m = re.fullmatch(r'(https?)://([\w.-]+)(?::(\d+))?(/[^\s]*)', url)
    if not m or m[1] != 'https' and not (plain and m[2] == '127.0.0.1'): raise No('address')
    if not NT: return by_curl(url, out, most, wait, told, plain)
    H = ctypes.WinDLL('winhttp', use_last_error=True); P = ctypes.c_void_p; tls = m[1] == 'https'
    for f in ('WinHttpOpen', 'WinHttpConnect', 'WinHttpOpenRequest'): getattr(H, f).restype = P
    H.WinHttpOpen.argtypes = [w.LPCWSTR, w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD]; H.WinHttpConnect.argtypes = [P, w.LPCWSTR, w.WORD, w.DWORD]; H.WinHttpOpenRequest.argtypes = [P, w.LPCWSTR, w.LPCWSTR, w.LPCWSTR, w.LPCWSTR, P, w.DWORD]; H.WinHttpCloseHandle.argtypes = [P]
    H.WinHttpSetTimeouts.argtypes = [P] + [ctypes.c_int] * 4; H.WinHttpSendRequest.argtypes = [P, w.LPCWSTR, w.DWORD, P, w.DWORD, w.DWORD, P]; H.WinHttpReceiveResponse.argtypes = [P, P]; H.WinHttpQueryHeaders.argtypes = [P, w.DWORD, w.LPCWSTR, P, P, P]; H.WinHttpReadData.argtypes = [P, P, w.DWORD, P]
    open_ = []; n = 0; keep = []; f = open(out, 'wb') if out else None
    def ok(x, what):
        if not x: raise No(f'{what} {ctypes.get_last_error()}')
        return x
    try:
        s = ok(H.WinHttpOpen('damascus_inf', 4 if tls else 1, None, None, 0) or H.WinHttpOpen('damascus_inf', 0, None, None, 0), 'open'); open_.append(s); H.WinHttpSetTimeouts(s, wait, wait, wait, wait)
        c = ok(H.WinHttpConnect(s, m[2], int(m[3] or (443 if tls else 80)), 0), 'connect'); open_.append(c); r = ok(H.WinHttpOpenRequest(c, 'GET', m[4], None, None, None, 0x00800000 if tls else 0), 'request'); open_.append(r)
        ok(H.WinHttpSendRequest(r, None, 0, None, 0, 0, None), 'send'); ok(H.WinHttpReceiveResponse(r, None), 'answer')
        def number(q): v, z = w.DWORD(), w.DWORD(4); return v.value if H.WinHttpQueryHeaders(r, q | 0x20000000, None, ctypes.byref(v), ctypes.byref(z), None) else 0
        if (x := number(19)) != 200: raise No(f'status {x}')
        of = number(5); b = ctypes.create_string_buffer(1 << 16); got = w.DWORD()
        if of > most: raise No('too large')
        while True:
            ok(H.WinHttpReadData(r, b, len(b), ctypes.byref(got)), 'read')
            if not got.value: break
            n += got.value
            if n > most: raise No('too large')
            (f.write if f else keep.append)(b.raw[:got.value]); told(n, of)
        if of and n != of: raise No('cut off')
        return n if f else b''.join(keep)
    finally:
        f and f.close(); [H.WinHttpCloseHandle(h) for h in reversed(open_)]

# ---- putting it in place
def names(z):
    """The files of a release by their names, every one of them where ours belong."""
    o = {}
    for i in z.infolist():
        n = i.filename
        if n.endswith('/'): continue
        if '\\' in n or ':' in n or any(p in ('', '.', '..') for p in n.split('/')) or not OURS.fullmatch(n) or i.file_size > 256 << 20: raise No(f'odd name {n!r}')
        o[n] = i
    if not {'damascus_inf.exe', 'app/tools/main.py', 'app/tools/update.py', 'app/version.txt', 'app/files.txt', 'app/python/python.exe'} <= set(o): raise No('not whole')
    return o
def swap(top, new, todo, gone, away):
    """Every file moves in one go; one that is in use (python.exe runs this, damascus_inf.exe waits for it) can be moved out of the way, though not deleted. When one refuses, everything goes back."""
    done = []
    try:
        for n in [*todo, *gone]:
            p, a = top / n, away / n; a.parent.mkdir(parents=True, exist_ok=True); there = p.exists()
            if there: os.chmod(p, 0o666); again(os.replace, p, a)
            done.append((p, a if there else None))
            if n in todo: p.parent.mkdir(parents=True, exist_ok=True); again(os.replace, new / n, p)
    except OSError:
        for p, a in reversed(done):
            try: again(os.replace, a, p) if a else p.unlink(missing_ok=True)
            except OSError: pass
        raise
def again(f, *a):
    """A virus scanner holds new files for a moment."""
    for i in range(12):
        try: return f(*a)
        except PermissionError:
            if i == 11: raise
            time.sleep(.25)
def install(top, z, d, tmp, told=lambda n, of: None):
    """z: the zip as fetched. Everything is unpacked and looked at before the first file moves."""
    app = top / 'app'; new, away = tmp / 'new', tmp / f'old{int(time.time())}'; shutil.rmtree(new, ignore_errors=True)
    with zipfile.ZipFile(z) as q:
        o = names(q)
        if q.read('app/version.txt').decode().strip() != d['version']: raise No('another version inside')
        todo = []
        for i, (n, x) in enumerate(o.items()):
            b = q.read(x); p = top / n; told(i, len(o))      # read() compares the checksum
            if p.is_file() and p.stat().st_size == len(b) and p.read_bytes() == b: continue
            (new / n).parent.mkdir(parents=True, exist_ok=True); (new / n).write_bytes(b); todo.append(n)
    try: had = (app / 'files.txt').read_text('utf-8').splitlines()
    except OSError: had = []
    gone = [n for n in had if n not in o and OURS.fullmatch(n) and '..' not in n.split('/') and (top / n).is_file()]
    todo.sort(key=lambda n: n == 'app/version.txt')      # last: cut off in the middle (power), the next start sees the old version and does it once more
    swap(top, new, todo, gone, away); shutil.rmtree(new, ignore_errors=True); return len(todo), len(gone)
def clean(tmp):
    if tmp.is_dir(): shutil.rmtree(tmp, ignore_errors=True)      # what was still in use last time goes now

def newest(page=None, plain=False):
    """What our page offers. Nothing in it is believed before signed() has said yes."""
    d = json.loads(fetch((page or PAGE) + 'latest/download/latest.json', most=8192, wait=4000, plain=plain))
    if not isinstance(d, dict) or not isinstance(d.get('version'), str) or not isinstance(d.get('size'), int) or not re.fullmatch('[0-9a-f]{64}', str(d.get('sha256'))): raise No('latest.json')
    return d
def get(d, z, page=None, n=None, told=lambda k, of: None, plain=False):
    """Fetch what d names into the file z: only when d is signed by us, and only the very bytes that were signed stay."""
    if not signed(d, n): raise No('the signature is not ours')
    if not 0 < d['size'] <= MOST or shutil.disk_usage(z.parent.parent).free < 400 << 20: raise No('room')
    z.parent.mkdir(exist_ok=True); fetch(f'{page or PAGE}download/v{d["version"]}/damascus_inf.zip', z, most=d['size'], wait=15000, told=told, plain=plain)
    with open(z, 'rb') as f: h = hashlib.file_digest(f, 'sha256').hexdigest()
    if z.stat().st_size != d['size'] or h != d['sha256']: z.unlink(); raise No('the file is not the one that was signed')
def update(top, log=print, progress=lambda n, t: None, page=None, n=None, plain=False):
    """-> the new version when something was put in place (then start afresh), else None. Never raises."""
    app = top / 'app'; tmp = app / 'update'
    try:
        clean(tmp); have = (app / 'version.txt').read_text('utf-8').strip() if (app / 'version.txt').is_file() else ''
        if (app / 'user' / 'update.txt').is_file() and (app / 'user' / 'update.txt').read_text('utf-8').strip().lower() == 'no': return log('updates are switched off')
        if not have or not (n or N): return log('no updates: this copy has no version')
        progress(1, 'Looking for a newer version ...'); d = newest(page, plain)
        if version(d['version']) <= version(have): return log('version', have, 'is the newest')
        z = tmp / 'new.zip'; mb = d['size'] / 1e6; text = f'Getting the new version {d["version"]} ({mb:.0f} MB) ...'; last = [0]; progress(2, text)
        def told(k, of):
            if (q := 2 + int(78 * k / d['size'])) >= last[0] + 5: last[0] = q; progress(q, text)
        get(d, z, page, n, told, plain)
        r = install(top, z, d, tmp, lambda i, of: progress(80 + 18 * i // of, f'Putting version {d["version"]} in place ...')); log('from version', have, 'to', d['version'], 'files new, gone:', r); return d['version']
    except (No, OSError, ValueError, KeyError, zipfile.BadZipFile, RuntimeError) as e: log('no update:', type(e).__name__, str(e)[:200]); return None
