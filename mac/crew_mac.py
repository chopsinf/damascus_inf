# SPDX-License-Identifier: GPL-2.0-or-later
"""Test players on a Mac: whole copies of the game without a picture, through Wine and Rosetta 2. tools/crew.py does all the work with the Mac's own Python; here is only what it takes from Windows elsewhere.
python3 mac/crew_mac.py game FOLDER     puts the game together once out of the person's two folders (only read; the packages become links, nothing is copied) and fills run/. Needs ours/ and start/ of a release beside mac/
python3 mac/crew_mac.py wine            makes Wine's own folder for them once (about a minute)
python3 mac/crew_mac.py check           runs mac/check/check.exe in it
python3 mac/crew_mac.py                 says what is still missing
Between them and everybody else stands mac/relay.py (UDP; Wine cannot give two programs the same port on different loopback addresses).
Then  python3 tools/crew.py PERSON=31 BOTS=1 SECS=300  for the first one, and with mac/host.py running: "3 2" in mac/user/crew.txt (three of them, of skill 2) before it starts, or the line "bots 3" in mac/user/party.do at any time.
D1_WINE=FILE: another Wine. D1_SHARE=N: so many copies with one Wine folder, 3 without it. D1_BOTS_MOST=N: so many at most; without it eleven from 8 real cores and 16 GB on, five with less memory, else three fewer than there are cores. D1_ONCE=N: so many may load at once, 3 without it."""
import glob, os, re, runpy, shutil, signal, subprocess, sys, threading, time; from pathlib import Path
M = Path(__file__).resolve().parent; ROOT = M.parent; SITE = str(M / 'site'); EXE = 'tiger_release_final.exe'
OURS = ('d1shim.dll', 'kernelx.dll', 'd1ntx.dll', 'etwplus.dll', 'acphal.dll', 'd1vcx11.dll'); RELAY = 41200; FREE = 1.5      # GB that stay free: nobody plays on the Mac itself, macOS and the host need little
def wine():
    """Wine's program, or ''."""
    l = [os.environ.get('D1_WINE', ''), *(p for a in ('/Applications', os.path.expanduser('~/Applications'), str(ROOT / 'wine')) for p in sorted(glob.glob(a + '/Wine*.app/Contents/Resources/wine/bin/wine'), reverse=True))]
    return next((p for p in l if p and os.access(p, os.X_OK) and os.path.isfile(p)), '')
def z(p): return 'Z:' + os.path.abspath(p).replace('/', '\\')      # Wine shows the whole Mac as drive Z
def prefix(root, k=0): return Path(root) / 'winebots' / str(k)
def outer(e, home):
    """What Wine itself wants to know."""
    e = {k: v for k, v in e.items() if not k.startswith(('PYTHON', 'WINE', 'DYLD_'))}
    e.update(WINEPREFIX=str(home), WINEDEBUG='-all', ROSETTA_ADVERTISE_AVX='1', WINEDLLOVERRIDES='mscoree,mshtml=;winemenubuilder.exe=d;msvcr110,msvcp110,vccorlib110,d3dcompiler_46=n,b'); return e      # no offer to download .NET and a browser; the console's own C++ files, which lie beside the game
def inner(e, n, root):
    """The surroundings of game number n: tools/crew.py's, with the paths as a Windows program knows them."""
    import crew; k = (*crew.FIRST, *crew.MORE).index(n) // max(1, int(os.environ.get('D1_SHARE') or 3)); e = outer(e, prefix(root, k)); e.update({x: z(e[x]) for x in ('D1_USER', 'D1_GAME', 'D1_LOG', 'D1_OWN') if e.get(x)}, D1_HIGH='1', D1_CORES='all', D1_RELAY=str(RELAY)); return e
def folder(root, home):
    """Several copies share one Wine folder and with it one wineserver, the single thread through which all their waiting goes; so not all of them share one. A further folder is the first one again (APFS keeps the same bytes once)."""
    home = Path(home); first = prefix(root)
    if (home / 'system.reg').exists() or home == first: return
    new = home.with_name(home.name + '.new'); shutil.rmtree(new, ignore_errors=True)
    if not os.path.exists('/bin/cp') or subprocess.run(['/bin/cp', '-Rc', str(first), str(new)], stderr=subprocess.DEVNULL).returncode: shutil.rmtree(new, ignore_errors=True); shutil.copytree(first, new, symlinks=True)
    os.replace(new, home)
class Post:
    """mac/relay.py, which has the real addresses of all of them; one for all, beside the first game, and again if it ends."""
    def __init__(s): s.p = None; s.lock = threading.Lock(); s.on = False
    def start(s):
        with s.lock:
            if s.p and s.p.poll() is None: return
            import crew; s.p = subprocess.Popen([sys.executable, str(M / 'relay.py'), str(RELAY), ','.join(map(str, (*crew.FIRST, *crew.MORE)))], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
            if s.p.stdout.readline().strip() != 'ready': raise OSError(f'mac/relay.py did not start: somebody else has port 1200 of a test player, or port {RELAY}')
            if not s.on: s.on = True; threading.Thread(target=s.keep, daemon=True).start()
    def keep(s):
        while True:
            time.sleep(1)
            try: s.start()
            except OSError: time.sleep(4)
POST = Post()
def way(exe, e, n):
    """How the game is started: (words, surroundings). A little behind everything else, so that the line between the players comes first."""
    root = Path(exe).resolve().parent.parent; w = wine()
    if not w or not (prefix(root) / 'system.reg').exists(): raise OSError('Wine is not set up (mac/crew_mac.py wine)')
    e = inner(e, n, root); folder(root, e['WINEPREFIX']); POST.start(); return ['/usr/bin/nice', '-n', '5', w, str(exe)], e

# ---- in place of the Windows job: one process group for everything crew.py starts
def ps(*a): return subprocess.run(['/bin/ps', *a], capture_output=True, text=True).stdout
def lives(g):
    try: os.killpg(g, 0); return True
    except OSError: return False      # nobody, or only dead ones that nobody has asked about yet
class Job:
    """As in tools/crew.py: processes that end together. If whoever has this is killed, the second program sees its input end and calls leave(). If both are killed at once, the next start clears up (`over`)."""
    def __init__(s): s.h = 1; s.g = 0; s.p = None; s.over()
    def add(s, p):
        s.p, s.g = p, p.pid      # it was started as the head of a group of its own (OWN)
        note().parent.mkdir(parents=True, exist_ok=True); note().write_text(str(s.g))
    def all(s): return [s.g] if s.g and lives(s.g) else []
    def over(s):
        try: g = int(note().read_text())
        except (OSError, ValueError): return
        if any(l.split(None, 1)[0] == str(g) and str(ROOT) in l for l in ps('-axo', 'pgid=,command=').splitlines() if l.strip()): kill(g)      # the number may belong to somebody else by now: only when our folder stands in it
        note().unlink(missing_ok=True); [p.wait(5) for p in quiet(ROOT)]      # a game started now would still find the old server
    def end(s, wait=1.6):
        """True: nobody is left."""
        if not s.h: return True
        s.h = None
        if not s.g: return True
        kill(s.g); l = quiet(ROOT); stop = time.monotonic() + wait
        while time.monotonic() < stop:
            s.p.poll()
            if not lives(s.g) and all(x.poll() is not None for x in l): note().unlink(missing_ok=True); return True
            time.sleep(.02)
        return False
def note(): return ROOT / 'logs' / 'crew' / 'group.txt'
def kill(g):
    try: os.killpg(g, signal.SIGKILL)
    except OSError: pass
def quiet(root):
    """Wine's own helpers live outside the group: its server ends them, and any game that is left, in our folders only."""
    w = wine(); s = os.path.join(os.path.dirname(w), 'wineserver')
    return [subprocess.Popen([s, '-k'], env=outer(dict(os.environ), h), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True) for h in Path(root).glob('winebots/*') if h.name.isdigit()] if w and os.path.exists(s) else []
def leave():
    """Whoever started the second program is gone: everything goes, itself too."""
    quiet(ROOT); os.killpg(0, signal.SIGKILL)

# ---- how much there is
def used(p):
    """GB a copy has in memory."""
    try: return int(ps('-o', 'rss=', '-p', str(p.pid))) / 2**20
    except ValueError: return 0
def count(t):
    """vm_stat's words -> GB that can be had without pushing anything out."""
    size = int(re.search(r'page size of (\d+)', t)[1]); return sum(int(m[1]) for k in ('free', 'inactive', 'speculative', 'purgeable') if (m := re.search(rf'Pages {k}:\s+(\d+)', t))) * size / 2**30
def memory():
    try: return count(subprocess.run(['/usr/bin/vm_stat'], capture_output=True, text=True).stdout)
    except (OSError, TypeError): return 0
def real(what='hw.physicalcpu'):
    """The real cores (an old Mac's os.cpu_count() counts halves), or with hw.memsize the bytes of memory; 0 when it does not say."""
    try: return int(subprocess.run(['/usr/sbin/sysctl', '-n', what], capture_output=True, text=True).stdout)
    except (OSError, ValueError): return 0
def cores(n=None, gb=None): n = n or real() or os.cpu_count() or 4; gb = gb or real('hw.memsize') / 2**30; return int(os.environ.get('D1_BOTS_MOST') or 0) or (max(1, n - 3) if n < 8 else 11 if gb > 15 else 5)      # nobody plays here. The smallest M1 (8 cores, 16 GB), 28 Dec 2026: eleven in one Clash match leave a quarter of the processor, all at 30 steps a second; memory is the limit there (memory())
def surroundings():
    """mac/site for this Python and those it starts, unless mac/host.py has seen to it already."""
    if SITE not in os.environ.get('PYTHONPATH', '').split(os.pathsep): os.environ['PYTHONPATH'] = SITE
    if 'aes_anywhere' not in sys.modules: runpy.run_path(os.path.join(SITE, 'sitecustomize.py'))
def put_in(crew):
    """tools/crew.py calls this where there is no Windows, with its own names."""
    surroundings(); crew.update(Job=Job, used=used, memory=memory, cores=cores, way=way, leave=leave, FREE=FREE, ONCE=int(os.environ.get('D1_ONCE') or 3), ISO=(), OWN=dict(start_new_session=True))

# ---- setting it up
def missing(root=ROOT):
    """What does not let them start, or ''."""
    root = Path(root)
    if not (root / 'run' / 'BUILD_OK').exists(): return 'the game is not put together (mac/crew_mac.py game FOLDER)'
    if not (root / 'start' / 'account.json').exists(): return 'the folder start of the release is missing'
    if not wine(): return 'Wine is not there'
    return '' if (prefix(root) / 'system.reg').exists() else 'Wine has no folder yet (mac/crew_mac.py wine)'
def for_host(user, me, log):
    """The Crew for mac/host.py, or None and a line in its log."""
    if (w := missing()): log('no bots:', w); return None
    os.environ.setdefault('D1_USERDIR', str(user)); os.environ.setdefault('D1_PARTY_FILE', os.path.join(user, 'party.txt')); (ROOT / 'logs' / 'seq').mkdir(parents=True, exist_ok=True); import crew; return crew.Crew(ROOT, me, lambda t: log('CREW', t))
def game(top):
    """As tools/main.py does it on Windows: both folders together, the console's files made ready in run/."""
    import gamefiles, hashlib, json, vc110; made = ROOT / 'game' / 'made'; run = ROOT / 'run'; want = json.loads((ROOT / 'start' / 'expected.json').read_text(encoding='utf-8'))
    if gone := [n for n in OURS if not (ROOT / 'ours' / n).is_file()]: sys.exit('missing in ours/, out of the release: ' + ', '.join(gone))
    if not (made / 'done').is_file():
        f = gamefiles.Found(Path(top).expanduser().resolve(), (ROOT,))
        if not f.update or not f.disc or f.missing(): sys.exit(f'not both folders of the game, whole, below {top}: update {f.update}, disc {f.disc}, missing {f.missing()[:3]}')
        pkg = next(p for n, p in f.whole['mount'].items() if n.endswith('.pkg'))
        if not gamefiles.same_drive(pkg, ROOT): sys.exit('the game lies on another drive: its packages cannot be linked, and 49 GB are not copied without being asked')
        print('linked, copied, changed:', gamefiles.make(f, made, lambda i, of: print(f'\r{i} of {of}', end='', flush=True))); (made / 'done').touch()
    m, s32 = made / 'mount', made / 'xvd' / 'windows' / 'system32'; bad = [n for n, h in want['files'].items() if hashlib.sha256(((m if n == EXE else s32) / n).read_bytes()).hexdigest() != h]; have = {e.name: e.stat().st_size for e in os.scandir(m / 'packages')}; bad += [n for n, x in want['packages'].items() if have.get(n) != x]
    if bad: sys.exit(f'{len(bad)} files are not those of build 56578, for example {bad[0]}')
    link = ROOT / 'game' / 'mount'
    if link.is_symlink(): link.unlink()
    link.symlink_to(m); run.mkdir(exist_ok=True); (run / 'BUILD_OK').unlink(missing_ok=True)
    def put(n, b): x = run / (n + '.new'); x.write_bytes(b); os.replace(x, run / n)      # never into the old file: run2 .. are the same one under a second name
    for n in want['files']: put(n, fitted(n, ((m if n == EXE else s32) / n).read_bytes()))
    [put(n, (ROOT / 'ours' / n).read_bytes()) for n in OURS]; vc110.copy(s32, run); (run / 'BUILD_OK').touch(); print('the game is ready in', run)
def fitted(n, b):
    """tools/main.py system_files: one name in umd.dll, and every system call of the console becomes a trap that our shim answers."""
    if n == EXE: return b
    if n == 'umd.dll':
        b, k = re.subn(rb'ntdll\.dll(?=\0)', b'd1ntx.dll', b, flags=re.I)
        if k != 1: raise ValueError('umd.dll is another one')
    b = re.sub(rb'\x4c\x8b\xd1(\xb8..\0\0)\x0f\x05\xc3', lambda q: b'\x4c\x8b\xd1' + q[1] + b'\xcc\xcc\xc3', b, flags=re.S)
    if re.search(rb'\x0f\x05\xc3', b): raise ValueError(n + ': a system call is left')
    return b
def set_up():
    w = wine() or sys.exit('Wine is not there'); home = prefix(ROOT); home.mkdir(parents=True, exist_ok=True); e = outer(dict(os.environ), home); go = lambda *a: subprocess.run([w, *a], env=e, stdin=subprocess.DEVNULL).returncode
    bad = go('wineboot', '-i'); stop = time.time() + 40
    while not (home / 'system.reg').exists() and time.time() < stop: time.sleep(1)      # written some seconds after wineboot has ended (the first time on the M1: more than five)
    if bad or not (home / 'system.reg').exists(): sys.exit('Wine did not make its folder')
    go('reg', 'add', r'HKCU\Software\Wine\Drivers', '/v', 'Graphics', '/d', 'null', '/f')      # no window ever: nothing in the Dock, and it runs with nobody logged in
    subprocess.run([os.path.join(os.path.dirname(w), 'wineserver'), '-w'], env=e, timeout=60); print('Wine is ready in', home)
def main():
    a = sys.argv[1:]; sys.path[:0] = [str(ROOT / 'tools')]; surroundings()
    if a[:1] == ['game'] and len(a) == 2: game(a[1])
    elif a == ['wine']: set_up()
    elif a == ['check']: sys.exit(subprocess.run([wine() or sys.exit('Wine is not there'), str(M / 'check' / 'check.exe'), *([z(ROOT / 'run')] if (ROOT / 'run' / 'BUILD_OK').exists() else [])], env=outer(dict(os.environ), prefix(ROOT))).returncode)
    print(missing() or 'everything is there')
if __name__ == '__main__': main()
