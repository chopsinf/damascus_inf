# SPDX-License-Identifier: GPL-2.0-or-later
"""release.py finds what somebody has changed in a zip that GitHub built, and `signed` takes nothing but the very zip that was signed: releasetest.py. All made up: a small checkout, a small release, a key of its own. No line, no game."""
import io, json, os, struct, sys, tempfile, zipfile; from pathlib import Path
for k in [k for k in os.environ if k.startswith('D1_')]: del os.environ[k]
sys.path.insert(0, str(Path(__file__).resolve().parent)); import release as r, checkzip as cz, make_release as m, sign, update
T = Path(tempfile.mkdtemp()); C = T / 'tree'; bad = 0
def dll(names, code=False, entry=0):
    """The smallest DLL that passes calls on"""
    va = 0x1000; n = len(names); base = 40; fn = va + base; nm = fn + 4 * n; od = nm + 4 * n; s = b''; at = od + 2 * n; f = []; q = []
    for a, b in names.items(): q.append(at + len(s)); s += a.encode() + b'\0'; f.append(at + len(s)); s += b.encode() + b'\0'
    d = struct.pack('<11I', 0, 0, 0, 0, 1, n, n, fn + 4, nm + 4, od + 4, 0)[:44]; body = d + b''.join(struct.pack('<I', x + 4) for x in f) + b''.join(struct.pack('<I', x + 4) for x in q) + b''.join(struct.pack('<H', i) for i in range(n)) + s
    o = 64; opt = bytearray(240); struct.pack_into('<H', opt, 0, 0x20b); struct.pack_into('<I', opt, 16, entry); struct.pack_into('<2I', opt, 112, va, len(body)); h = b'MZ' + bytes(58) + struct.pack('<I', o) + b'PE\0\0' + struct.pack('<HHIIIHH', 0x8664, 1, 0, 0, 0, 240, 0x2022) + bytes(opt) + b'.rdata\0\0' + struct.pack('<4I', len(body), va, len(body), 512) + bytes(12) + struct.pack('<I', 0x60000020 if code else 0x40000040); return h + bytes(512 - len(h)) + body
def program(names):
    """The smallest program that asks Windows for something"""
    va = 0x1000; t = va + 40; s = b'KERNEL32.dll\0'; th = t + len(s) + (-len(s) % 8); b = bytearray(struct.pack('<5I', th, 0, 0, t, th) + bytes(20) + s); b += bytes(th - va - len(b)); at = th + 8 * (len(names) + 1); x = b''; l = []
    for n in names: l.append(at + len(x)); x += b'\0\0' + n.encode() + b'\0'
    b += b''.join(struct.pack('<Q', i) for i in l) + bytes(8) + x; e = bytearray(dll({}, True, 1)); struct.pack_into('<2I', e, 64 + 24 + 120, va, 40); struct.pack_into('<2I', e, 64 + 24 + 112, 0, 0); struct.pack_into('<4I', e, 64 + 24 + 248, len(b), va, len(b), 512); return bytes(e[:512]) + bytes(b)
def put(p, b): (q := C / p).parent.mkdir(parents=True, exist_ok=True); q.write_bytes(b if isinstance(b, bytes) else b.encode())
put('shim/gcn/LICENSE', 'free'); put('shim/src/lib.rs', 'fn main() {}'); put('tools/main.py', 'x = 1'); put('tools/update.py', 'x = 2'); put('server/match.py', 'x = 3'); [put(f'shim/exports/{d}.def', f'LIBRARY {d}.dll\nEXPORTS\n  Sleep=kernel32.Sleep\n') for d in r.PASSES]; PYEXE = b'MZ python'; put('tools/python-files.json', json.dumps({'python.exe': [r.sha(PYEXE)]}))
lib = io.BytesIO(); zipfile.ZipFile(lib, 'w').close()
def release(v='1.0.1', more={}, less=()):
    f = {'damascus_inf.exe': program(['Sleep']), 'READ ME.txt': m.READ.replace('\n', '\r\n').encode(), 'app/version.txt': v.encode(), 'app/LICENSE': b'free', 'app/logs/logs go here.txt': b'', 'app/source/shim/src/lib.rs': b'fn main() {}', 'app/tools/main.py': b'x = 1', 'app/tools/update.py': b'x = 2', 'app/server/match.py': b'x = 3', 'app/python/python.exe': PYEXE, 'app/python/python314.zip': lib.getvalue(), 'app/ours/d1shim.dll': program(['Sleep']), **{f'app/ours/{d}.dll': dll({'Sleep': 'kernel32.Sleep'}) for d in r.PASSES}}
    f.update(more); [f.pop(k) for k in less]; f['app/files.txt'] = b''; f['app/files.txt'] = f.get('list') or '\n'.join(sorted(f)).encode(); z = T / f'{len(list(T.iterdir()))}.zip'
    with zipfile.ZipFile(z, 'w') as q: [q.writestr(k, b) for k, b in f.items()]
    return z
cz.check = lambda *a, **k: []; cz.look = lambda: ['Zorblatt']      # checkzip.py has a test of its own
OLD = release('1.0.0'); said = []; r.print = lambda *a, **k: said.append(' '.join(map(str, a)))
def t(what, z, wants=None, f=None):
    """wants: a piece of what has to be found; None: has to pass"""
    global bad; said.clear()
    try: (f or (lambda: r.look(z, C, '1.0.1', OLD)))(); got = None
    except SystemExit as e: got = ' '.join(said) + str(e)
    except update.No as e: got = str(e)
    ok = got is None if wants is None else got is not None and wants in got; bad += not ok; print('ok ' if ok else 'BAD', what, '' if ok else got)
t('a good one', release())
t('one letter in a program', release(more={'app/tools/main.py': b'x = 9'}), 'not what our source has'); t('a file more', release(more={'app/tools/evil.py': b'x'}), 'where does that come from'); t('a file beside', release(more={'evil.dll': b'x'}), 'odd name'); t('a program more', release(more={'app/ours/evil.dll': b'x'}), 'where does that come from'); t('a way out', release(more={'app/tools/../../x.py': b'x'}), 'odd name')
t('another Python', release(more={'app/python/python.exe': b'MZ pythom'}), 'not one of the known files'); t('a DLL more with Python', release(more={'app/python/evil.dll': b'MZ'}), 'not one of the known files')
t('code in a DLL that passes on', release(more={'app/ours/kernelx.dll': dll({'Sleep': 'kernel32.Sleep'}, code=True)}), 'holds code'); t('a start in it', release(more={'app/ours/kernelx.dll': dll({'Sleep': 'kernel32.Sleep'}, entry=4096)}), 'holds code'); t('it passes on to somewhere else', release(more={'app/ours/kernelx.dll': dll({'Sleep': 'evil.Sleep'})}), 'other names than our list')
t('another version', release('1.0.2'), 'app/version.txt'); t('our DLL is missing', release(less=['app/ours/d1shim.dll']), 'is missing'); t('a private word, in Windows\' letters', release(more={'damascus_inf.exe': program(['Sleep']) + 'zorBlatt'.encode('utf-16-le')}), 'last look')
z = release(more={'app/ours/d1shim.dll': program(['Sleep', 'WinExec'])}); t('it asks for something new: passes, and is told', z); told = any('WinExec' in x for x in said); bad += not told; print('ok ' if told else 'BAD', 'told so')
K = sign.make(2048); update.N = int(K['n'], 16); j = T / 'latest.json'; z = release(); j.write_text(json.dumps(sign.latest(z, K)) + '\n\n'); S = lambda *a: lambda: r.signed(*a)
t('signed', 0, None, S(j, z, '1.0.1')); t('signed for another zip', 0, 'something else', S(j, OLD, '1.0.1')); t('signed for another version', 0, 'something else', S(j, z, '1.0.2')); d = json.loads(j.read_text()); d['version'] = '9.9.9'; (T / 'x.json').write_text(json.dumps(d)); t('a version written over', 0, 'not signed', S(T / 'x.json', z, '9.9.9')); update.N = int(sign.make(2048)['n'], 16); t('another key', 0, 'not signed', S(j, z, '1.0.1'))
import shutil; os.chdir(T.parent); shutil.rmtree(T, ignore_errors=True); print('release test:', 'pass' if not bad else f'{bad} BAD'); sys.exit(bool(bad))
