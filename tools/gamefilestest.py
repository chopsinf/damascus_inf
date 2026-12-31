# SPDX-License-Identifier: GPL-2.0-or-later
"""gamefiles.py with small made-up folders: as people get them, nested, shuffled, one missing, damaged, stopped halfway, no links possible. gamefilestest.py"""
import os, shutil, sys, tempfile; from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import gamefiles as g
D = Path(tempfile.mkdtemp()); bad = []
def ok(t, x): print('  ok  ' if x else '  FAIL', t); x or bad.append(t)
def put(p, b): p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(b)
def change(new): return b'\xd1\xff\xd1\xff\x04' + bytes([249]) + (0).to_bytes(2, 'big') + bytes([3]) + bytes([len(new)]) + new + b'\0'      # the first three bytes stay, then something new
def disc(d): put(d / 'Mount/Tiger_Release_Final.exe', b'old exe'); put(d / 'Mount/logo.png', b'logo'); put(d / 'Mount/packages/a.pkg', b'A' * 9); put(d / 'Mount/packages/b.pkg', b'B'); put(d / 'Mount/temp/x', b'x'); put(d / 'EmbeddedXvd/Windows/System32/umd.dll', b'umd old')
def update(d): put(d / 'mount/tiger_release_final.exe.gdiff', change(b' new')); put(d / 'mount/packages/b.pkg', b'B2'); put(d / 'mount/packages/c.pkg', b'C'); put(d / 'embeddedxvd/windows/system32/umd.dll.gdiff', change(b' 2'))
def result(o): return {p.relative_to(o).as_posix(): p.read_bytes() for p in o.rglob('*') if p.is_file()}
RIGHT = {'mount/tiger_release_final.exe': b'old new', 'mount/logo.png': b'logo', 'mount/packages/a.pkg': b'A' * 9, 'mount/packages/b.pkg': b'B2', 'mount/packages/c.pkg': b'C', 'xvd/windows/system32/umd.dll': b'umd 2'}
def case(n, f):
    t = D / n; t.mkdir(); f(t); before = result(t); x = g.Found(t); o = D / (n + ' made'); r = g.make(x, o) if x.update and x.disc and not x.missing() else None
    ok(f'{n}: {r}, nothing of the person\'s changed', r and result(o) == RIGHT and result(t) == before); return t, o
def one(t): disc(t / 'Destiny (Update)/Destiny_0.0'); update(t / 'Destiny (Game)')
case('as they come', one)
case('a folder in a folder', lambda t: (disc(t / 'Destiny (Update)/Destiny (Update)/Destiny_0.0'), update(t / 'Destiny (Game)/Destiny (Game)')))
case('mount in mount', lambda t: (disc(t / 'a'), update(t / 'b'), (t / 'b/mount').rename(t / 'b/m'), (t / 'b/mount').mkdir(), (t / 'b/m').rename(t / 'b/mount/mount')))
def mixed(t): disc(t / 'a'); update(t); (t / 'a/Mount').rename(t / 'game mount'); (t / 'one').mkdir(); (t / 'game mount').rename(t / 'one/mount')
case('taken apart', mixed)
case('one over the other', lambda t: (disc(t), update(t / 'u'), shutil.copyfile(t / 'u/mount/tiger_release_final.exe.gdiff', t / 'Mount/tiger_release_final.exe.gdiff')))
t = D / 'one missing'; disc(t / 'x'); x = g.Found(t); ok('the update is missing', x.disc and not x.update); t = D / 'other missing'; update(t / 'x'); x = g.Found(t); ok('the first one is missing', x.update and not x.disc and x.missing())
t = D / 'broken'; one(t); f = t / 'Destiny (Game)/mount/tiger_release_final.exe.gdiff'; f.write_bytes(f.read_bytes()[:-3])
try: g.make(g.Found(t), D / 'broken made'); ok('a damaged change is noticed', False)
except g.Wrong: ok('a damaged change is noticed', not (D / 'broken made/mount/tiger_release_final.exe').exists())
t, o = case('begun and stopped', one); put(o / 'mount/packages/a.pkg.new', b'half'); (o / 'mount/packages/b.pkg').unlink(); g.make(g.Found(t), o); ok('a second go completes it', {k: v for k, v in result(o).items() if not k.endswith('.new')} == RIGHT)
import ctypes; look = lambda t: {p: (p.stat().st_file_attributes, p.stat().st_size, p.stat().st_mtime_ns, p.read_bytes()) for p in t.rglob('*') if p.is_file()}
def marked(t): one(t); [ctypes.windll.kernel32.SetFileAttributesW(str(p), 0x80) for p in t.rglob('*') if p.is_file()]
t = D / 'marks'; marked(t); was = look(t); n = g.make(g.Found(t), D / 'marks made'); ok(f'a file that gets a link keeps its mark, date and contents: {n}', n[0] > 0 and {x[0] for x in was.values()} == {0x80} and look(t) == was)
real = os.link
def no(*a): raise OSError('no links here')
os.link = no; case('no links possible', one); os.link = real
shutil.rmtree(D, ignore_errors=True); print('game files test:', 'FAIL' if bad else 'pass'); sys.exit(bool(bad))
