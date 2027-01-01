# SPDX-License-Identifier: GPL-2.0-or-later
"""The C half of the DLL is compiled anew whenever its sources, its objects or the compiler are others than its stamp says, whatever the dates are; and cargo alone builds nothing out of old objects. In a folder of its own."""
import os, shutil, subprocess, sys, tempfile
from pathlib import Path
R = Path(__file__).resolve().parent.parent; bad = []
if os.name != 'nt' or not any((Path(p) / 'Microsoft Visual Studio/2022').exists() for p in (r'C:\Program Files (x86)', r'C:\Program Files')): print('SKIPPED: needs Visual Studio 2022'); raise SystemExit
def ok(what, x): x or bad.append(what); print('ok  ' if x else 'BAD ', what)
T = Path(tempfile.mkdtemp(prefix='objects')); shutil.copytree(R / 'shim', T / 'shim', ignore=shutil.ignore_patterns('target')); (T / 'tools').mkdir(); [shutil.copy(R / 'tools' / n, T / 'tools') for n in ('build.py', 'imports.py')]; G = T / 'shim/gcn'; O = T / 'shim/target/gcn'
E = {k: v for k, v in os.environ.items() if k not in ('D1_RUN', 'CARGO_TARGET_DIR')}
def make(): q = subprocess.run([sys.executable, T / 'tools/build.py', 'objects'], capture_output=True, text=True, env=E); return q.stdout.strip().rpartition(' ')[2] if q.returncode == 0 else q.stdout + q.stderr
def cargo(): q = subprocess.run(['cargo', 'check', '--offline'], cwd=T / 'shim', capture_output=True, text=True, env=E); return 'are not made from shim/gcn as it is now' in q.stderr, q.returncode
try:
    r = cargo(); ok('cargo refuses without objects', r[0] and r[1] != 0)
    ok('compiled the first time', make() == 'compiled'); ok('and not again', make() == 'was'); ok('cargo takes them', cargo() == (False, 0))
    h = G / 'gcn_translate.h'; b = h.read_bytes(); shutil.copytree(O, T / 'kept'); h.write_bytes(b + b'// other\n'); os.utime(h, (1e9, 1e9)); [os.utime(o) for o in O.iterdir()]
    r = cargo(); ok('another source: cargo refuses, though the objects have newer dates', r[0] and r[1] != 0); ok('and it is compiled', make() == 'compiled')
    [shutil.copy(o, O) for o in (T / 'kept').glob('*.obj')]; ok('old objects under a new stamp: cargo refuses', cargo()[0]); ok('and they are compiled', make() == 'compiled' and cargo() == (False, 0))
    (O / 'made-from.txt').write_text((O / 'made-from.txt').read_text().replace('/O2', '/O1')); ok('made another way: compiled', make() == 'compiled')
    h.write_bytes(b.replace(b'typedef struct {', b'typedef struct {{', 1)); ok('a source with a mistake', 'error' in make() and not (O / 'made-from.txt').exists()); ok('leaves nothing cargo would take', cargo()[0])
finally: shutil.rmtree(T, True)
print('objects test:', 'pass' if not bad else 'FAIL ' + '; '.join(bad)); sys.exit(bool(bad))
