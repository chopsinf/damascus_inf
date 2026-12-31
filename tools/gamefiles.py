# SPDX-License-Identifier: GPL-2.0-or-later
"""The two folders of the game as people have them: the disc's version (Mount and EmbeddedXvd, whole files) and the update to build 56578 (mount and embeddedxvd: new packages, and changes as .gdiff). Puts them together in app/game/made.
The person's folders are only read. The packages (50 GB) are hard links, so that they take no room; only where Windows cannot link (another drive) they are copied. It does not matter how the folders are called or how deep they lie."""
import ctypes, os, shutil, struct
from pathlib import Path
import gdiff
EXE = 'tiger_release_final.exe'; SKIP = {'datamine', 'temp', 'test.tmp', 'system volume information'}; KIND = dict(mount='mount', embeddedxvd='xvd', xvd='xvd')
class Wrong(Exception): pass
def folders(top, skip=(), deep=5):
    """Every folder called mount, embeddedxvd or xvd below top. -> [(mount or xvd, path)]. One in a folder of the same name counts as itself."""
    out = []; skip = {os.path.normcase(str(x)) for x in skip}
    def go(d, n):
        try: l = sorted((e for e in os.scandir(d) if e.is_dir()), key=lambda e: e.name.lower())
        except OSError: return
        for e in l:
            if os.path.normcase(e.path) in skip: continue
            k = KIND.get(e.name.lower())
            if k: out.append((k, Path(e.path)))
            if n > 1: go(e.path, n - 1) if not k else [out.append((KIND[x.name.lower()], Path(x.path))) for x in inside(e.path)]
    def inside(d):
        try: return [x for x in os.scandir(d) if x.is_dir() and x.name.lower() in KIND]
        except OSError: return []
    go(top, deep); return out
def files(d):
    """{name in small letters, with /: path}, without what the console itself put there."""
    out = {}
    for a, ds, fs in os.walk(d):
        r = os.path.relpath(a, d).replace('\\', '/').lower(); r = '' if r == '.' else r + '/'
        if not r: ds[:] = [x for x in ds if x.lower() not in SKIP and x.lower() not in KIND]
        for f in fs:
            if r or f.lower() not in SKIP: out[r + f.lower()] = Path(a) / f
    return out
class Found:
    """whole[kind], changes[kind]: what there is, the update's files over the disc's."""
    def __init__(s, top, skip=()):
        s.at = folders(top, skip); s.whole, s.changes = dict(mount={}, xvd={}), dict(mount={}, xvd={}); l = [(k, p, files(p)) for k, p in s.at]
        for k, p, f in sorted(l, key=lambda x: any(n.endswith('.gdiff') for n in x[2])):
            for n, x in f.items(): (s.changes[k].__setitem__(n[:-6], x) if n.endswith('.gdiff') else s.whole[k].__setitem__(n, x))
    update = property(lambda s: EXE in s.changes['mount']); disc = property(lambda s: EXE in s.whole['mount'])
    def missing(s):
        """Names that must be there to begin with: what the changes belong to."""
        return [f'{k}/{n}' for k in ('mount', 'xvd') for n in s.changes[k] if n not in s.whole[k]]
def mark(p): return os.stat(p).st_file_attributes
def marked(p, was):
    """A hard link, and every new name of it, sets Windows' archive mark on the person's own file: put back as it was."""
    if mark(p) != was: ctypes.windll.kernel32.SetFileAttributesW(str(p), was)
def same_drive(a, b): return os.stat(a).st_dev == os.stat(b).st_dev
def make(found, out, progress=lambda part, of: 0):
    """Everything in its place below out. May be stopped at any moment and begun anew. -> (linked, copied, changed)"""
    jobs = [(k, n, p) for k in ('mount', 'xvd') for n, p in found.whole[k].items() if n not in found.changes[k]]; big = [p for _, n, p in jobs if n.endswith('.pkg')]; out.mkdir(parents=True, exist_ok=True); n = [0, 0, 0]
    try:
        t = out / '.try'; t.unlink(missing_ok=True); was = mark(big[0]); os.link(big[0], t); t.unlink(); marked(big[0], was); link = True
    except (OSError, IndexError): link = False
    if not link and (need := sum(p.stat().st_size for p in big if not (out / 'mount/packages' / p.name.lower()).exists())) > shutil.disk_usage(out).free - (5 << 30): raise Wrong(f'room {need >> 30}')
    todo = len(jobs) + sum(map(len, found.changes.values())); i = 0
    for k, name, p in jobs:
        i += 1; i % 25 or progress(i, todo); d = out / k / name; d.parent.mkdir(parents=True, exist_ok=True); size = p.stat().st_size
        if d.exists() and d.stat().st_size == size: continue
        x = d.with_name(d.name + '.new'); x.unlink(missing_ok=True); was = mark(p)
        if link and name.endswith('.pkg') and same_drive(p, out): os.link(p, x); n[0] += 1
        else: shutil.copyfile(p, x); n[1] += 1
        os.replace(x, d); marked(p, was)
    for k in ('mount', 'xvd'):
        for name, p in found.changes[k].items():
            i += 1; progress(i, todo); d = out / k / name; d.parent.mkdir(parents=True, exist_ok=True)
            try: b = gdiff.apply(found.whole[k][name].read_bytes(), p.read_bytes())
            except (gdiff.GdiffError, struct.error, KeyError) as e: raise Wrong(f'change {name}') from e
            x = d.with_name(d.name + '.new'); x.write_bytes(b); os.replace(x, d); n[2] += 1
    return tuple(n)
