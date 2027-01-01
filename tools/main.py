# SPDX-License-Identifier: GPL-2.0-or-later
"""What damascus_inf.exe runs (launcher/src/main.rs), with the release's own Python and without a window: makes the folder ready at the first start, starts our server and the game, keeps the party going (tools/party.py), and clears up. Nobody has to type anything.
It talks to the exe in lines: PROGRESS percent text | NOTE text | OPEN folder-or-address | ERROR text (\\n: a new line) | RUNNING window | ASK first (the exe answers with a line on our stdin: new or ready). Everything else goes to logs/start.txt.
    app/ is R here, the folder above it is where the person puts the two folders of the game. Made here: game/made (both put together, tools/gamefiles.py), game/mount (a link to it), run/, user/, logs/, and the names and pictures in server/data.
For tests: D1_NET, D1_NOBOX=1 (no message boxes), D1_ONLY_PREPARE=1 (stops before the game)."""
import _winapi, ctypes, hashlib, json, os, re, secrets, shutil, subprocess, sys, threading, time, traceback; from ctypes import wintypes as w; from pathlib import Path
R = Path(__file__).resolve().parent.parent; OUT = R.parent; U = R / 'user'; RUN = R / 'run'; EXE = 'tiger_release_final.exe'; sys.path.append(str(R / 'server')); import patient, numbering; PEOPLE = numbering.OLD; NET = f"127.0.{os.environ.get('D1_NET', '0')}."; HIDDEN = 0x08000000
VC2012 = 'https://www.microsoft.com/download/details.aspx?id=30679'
class Stop(Exception):
    """Something only the person can put right. open: a folder or a page that helps."""
    def __init__(s, text, open=''): super().__init__(text); s.open = str(open)
LOG = [None]; LOCK = threading.Lock()
def log(*a):
    with LOCK: LOG[0] and print(time.strftime('%H:%M:%S'), *a, file=LOG[0], flush=True)
def say(kind, t=''): log(kind, t); print(kind, str(t).replace('\r', '').replace('\n', '\\n'), flush=True)
def progress(n, t): say('PROGRESS', f'{int(n)} {t}')
def put(f, t):
    n = Path(str(f) + '.new'); n.write_text(t, encoding='utf-8'); patient.put(n, f)
def held(f): return Stop(f'Another program holds this file, so it cannot be read:\n{f}\n\nNothing was changed. Close what has it open (or start the PC anew), then start damascus_inf.exe again.', Path(f).parent)
def firm(do, *a):
    """What writes a new file when there is none (tools/party.py). One that is there and stays refused ends the start, with words."""
    try: return do(*a)
    except PermissionError as e: raise held(e.filename or U)
def load(f, other=None, firm=False):
    """firm: one that is there and stays refused is an error, never `other`: what comes after would write a new one in its place."""
    try: return json.loads(patient.calm(Path(f).read_text, encoding='utf-8'))
    except PermissionError:
        if firm: raise held(f)
        return other
    except (OSError, ValueError): return other
def place(f, b):
    """A new file under the old name, never into the old one: run2 .. of the test players hold the same files under a second name (tools/crew.py, LINKED)."""
    n = Path(str(f) + '.new'); n.write_bytes(b); patient.put(n, f)
def sha(p):
    with open(p, 'rb') as f: return hashlib.file_digest(f, 'sha256').hexdigest()

# ---- the two folders of the game
def game():
    """(mount, windows/system32 of xvd): beside damascus_inf.exe, or in a folder there ("game" or whatever it is called). Also when unpacking has made a folder in a folder of the same name."""
    import gamefiles; made = R / 'game' / 'made'; whole = lambda: ((made / 'done').is_file() and (made / 'mount' / EXE).is_file() and (made / 'xvd' / 'windows' / 'system32').is_dir())
    if whole(): return made / 'mount', made / 'xvd' / 'windows' / 'system32'
    f = gamefiles.Found(OUT, (R,)); log('folders of the game:', [(k, str(p.relative_to(OUT))) for k, p in f.at], 'update', f.update, 'disc', f.disc); two = f'\n\nPut both folders of the game, just as you got them, here beside damascus_inf.exe:\n{OUT}\n\nThis folder opens now. Then start damascus_inf.exe again.'
    if f.update:
        if not f.disc: raise Stop('One of the two folders of the game is missing: the first one, the version from the disc (often called "Destiny (Update)", with "Mount" and "EmbeddedXvd" inside). The update to it is there.' + two, OUT)
        if x := f.missing(): raise Stop(f'The two folders of the game are not whole: {len(x)} files are missing, for example {x[0]}. If you have moved things between them, unpack both once more and leave them as they are.' + two, OUT)
        try: n = gamefiles.make(f, made, lambda i, of: progress(2 + 3 * i / of, 'Putting the two game folders together, only this once ...'))
        except gamefiles.Wrong as e:
            if str(e).startswith('room'): raise Stop(f'This folder is on another drive than the game, so the game has to be copied, and {str(e)[5:]} GB are not free here. Move both folders of the game here, beside damascus_inf.exe, on the same drive: then nothing is copied.', OUT)
            raise Stop(f'The two folders do not belong together, or a file is damaged ({str(e)[7:]}). They have to be Destiny for the Xbox One and its update to build 56578. Unpack both once more and leave them as they are.' + two, OUT)
        (made / 'done').touch(); log('put together: linked, copied, changed', n); return made / 'mount', made / 'xvd' / 'windows' / 'system32'
    if f.disc and any(p.name.lower() == 'embeddedxvd' for _, p in f.at): raise Stop('One of the two folders of the game is missing: the update (often called "Destiny (Game)", with files that end in .gdiff inside). The first one is there.' + two, OUT)
    base = [OUT, OUT / 'game', *sorted(p for p in OUT.iterdir() if p.is_dir() and p not in (R, OUT / 'game', OUT / 'mount', OUT / 'xvd')), R]; mounts = [b / x for b in base for x in ('mount', 'mount/mount')]; m = next((p for p in mounts if (p / EXE).is_file()), None)
    around = ([m.parent, m.parent.parent] if m else []) + base; sys32 = lambda b, x: b / x / 'windows' / 'system32'; s = next((q for b in around for x in ('xvd', 'xvd/xvd') if (q := sys32(b, x)).is_dir()), None)
    if m and s: return m, s
    here = f'\n\nThey belong here, beside damascus_inf.exe:\n{OUT}\n\nThis folder opens now. Then start damascus_inf.exe again.'
    if not m:
        if any((b / 'mount').is_dir() for b in base[:-1]): raise Stop(f'There is a folder "mount", but the game is not in it: the file {EXE} is missing there. Was everything unpacked, and is it the folder "mount" of Destiny for the Xbox One (build 56578)?' + here.replace('They belong', '"mount" and "xvd" belong'), OUT)
        raise Stop(('The folder "mount" of the game is missing ("xvd" is there).' if s else 'The files of the game are missing: they are not part of this download. You need your own copy of Destiny for the Xbox One with its last update (build 56578). That is two folders, often called "Destiny (Game)" and "Destiny (Update)".') + (here.replace('They belong', '"mount" and "xvd" belong') if s else two), OUT)
    raise Stop(('There is a folder "xvd", but not everything is in it: xvd\\windows\\system32 is missing.' if any((b / 'xvd').is_dir() for b in base[:-1]) else 'The folder "xvd" of the game is missing ("mount" is there).') + here.replace('They belong', '"mount" and "xvd" belong'), OUT)
def compare(m, s32, want):
    """Is it this very build, and all of it?"""
    other = 'These are the files of another version of the game: {}. Only Destiny for the Xbox One, build 56578, works.'
    for i, (n, h) in enumerate(want['files'].items()):
        progress(5 + i, 'Comparing the files of the game ...'); p = (m if n == EXE else s32) / n
        if not p.is_file(): raise Stop(f'A file of the game is missing: {p}. Unpack your copy of the game once more.', p.parent)
        if sha(p) != h: raise Stop(other.format(n), p.parent)
    k = m / 'packages'; have = {e.name: e.stat().st_size for e in os.scandir(k)} if k.is_dir() else {}; miss = [n for n, z in want['packages'].items() if have.get(n) != z]
    if miss: raise Stop(f'{len(miss)} of the {len(want["packages"])} files in mount\\packages are missing or not whole, for example {miss[0]}. Copy or unpack the game once more.', k if k.is_dir() else m)
    for i, n in enumerate(want['packages']):                                                   # once through all of them here: the first time takes long on a slow drive, and the game would not wait
        if i % 100 == 0: progress(12 + 8 * i / len(want['packages']), 'Comparing the files of the game ...')
        with open(k / n, 'rb') as f: f.read(0x140)
def link(m):
    j = R / 'game' / 'mount'; j.parent.mkdir(exist_ok=True)
    if os.path.lexists(j):
        try:
            if os.path.samefile(j, m): return
        except OSError: pass      # it leads nowhere any more: the folder was moved
        try: os.rmdir(j)          # only ever our own link: rmdir refuses a folder with something in it
        except OSError: raise Stop(f'In {j.parent} is a folder "mount" that is not ours. The folders of the game belong beside damascus_inf.exe, not into "app". Move it there and start again.', j.parent)
    try: _winapi.CreateJunction(str(m.resolve()), str(j))
    except OSError as e: log('no link:', repr(e)); raise Stop(f'This drive cannot hold what the game needs (a link from one folder to another): it may be a USB stick, a network drive or one with the format exFAT. Move the whole folder to a drive with the format NTFS, such as C:.', OUT)

# ---- our run folder
def system_files(s32):
    """The console's own files, copied and adjusted as tools/build.py does it, and the runtimes of Visual C++."""
    import vc110
    for n in load(R / 'start' / 'expected.json')['files']:
        if n == EXE: place(RUN / n, (R / 'game' / 'mount' / n).read_bytes()); continue
        b = (s32 / n).read_bytes()
        if n == 'umd.dll':
            b, k = re.subn(rb'ntdll\.dll(?=\0)', b'd1ntx.dll', b, flags=re.I)
            if k != 1: raise ValueError('umd.dll is another one')
        b = re.sub(rb'\x4c\x8b\xd1(\xb8..\0\0)\x0f\x05\xc3', lambda q: b'\x4c\x8b\xd1' + q[1] + b'\xcc\xcc\xc3', b, flags=re.S)
        if re.search(rb'\x0f\x05\xc3', b): raise ValueError(n + ': a system call is left')
        place(RUN / n, b)
    for p in (R / 'python').glob('vcruntime140*.dll'): place(RUN / p.name, p.read_bytes())      # Microsoft lets these be passed on beside a program
    if vc110.there(): return [(RUN / d).unlink(missing_ok=True) for d in vc110.THREE]
    log('Windows has no Visual C++ 2012 runtime: the console\'s own is taken')
    try: vc110.copy(s32, RUN)
    except (OSError, ValueError) as e: log(repr(e)); raise Stop('This PC lacks something from Microsoft that the game needs: the "Visual C++ Redistributable for Visual Studio 2012 Update 4". It is free. Microsoft\'s own page for it opens now: choose Download, tick VSU_4\\vcredist_x64.exe, install it, then start damascus_inf.exe again.', VC2012)
def ours():
    for p in (R / 'ours').glob('*.dll'):
        q = RUN / p.name
        if not q.is_file() or q.read_bytes() != p.read_bytes(): place(q, p.read_bytes()); log('new in run:', p.name)
def release(): h = hashlib.sha256(); [h.update(p.name.encode() + p.read_bytes()) for p in sorted((R / 'ours').glob('*.dll'))]; [h.update((R / 'tools' / n).read_bytes()) for n in ('main.py', 'vc110.py')]; return h.hexdigest()[:16]

# ---- names, texts and pictures, out of the person's own files
BOOKS = ('catalogue.json', 'flavour.json', 'jobs.json', 'icons.bin', 'icons.json', 'drip.json', 'banners.bin'); STEPS = ('bounties', 'names', 'texts', 'pictures', 'emblems')
def books():
    """tools/kit/books.py, once per release that makes them in another way. One that was cut off in the middle is begun anew. When something does not work the game runs all the same; three starts try again."""
    D = R / 'server' / 'data'; how = hashlib.sha256(b''.join(p.read_bytes() for p in sorted((*R.glob('tools/ui/*.py'), *R.glob('tools/*book*.py'), R / 'tools/flavour.py', R / 'tools/jobwords.py', R / 'tools/catalogue.py', *R.glob('logs/perks/catalogue/*.py'), D / 'jobs-base.json')) if p.is_file())).hexdigest()[:16]; f = U / 'books.json'; was = load(f, {})
    if was.get('how') != how: [(D / n).unlink(missing_ok=True) for n in BOOKS]; was = dict(how=how, tries=0)
    if was.get('done') and all((D / n).is_file() for n in BOOKS) or was['tries'] > 2: return
    if was.get('open'): [(D / n).unlink(missing_ok=True) for n in BOOKS]
    put(f, json.dumps(dict(was, open=True, tries=was['tries'] + 1))); text = 'Reading names and pictures out of your game files ...'; progress(25, text); say('NOTE', 'Only at the first start, about a minute. They stay on this PC.')
    p = subprocess.Popen([sys.executable, '-u', str(R / 'tools' / 'kit' / 'books.py')], cwd=R, env=dict(os.environ, D1_USER=str(U)), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding='utf-8', errors='replace', creationflags=HIDDEN); bad = []
    for l in p.stdout:
        log('books:', l.rstrip()); k = l.strip().partition(':')[0]
        if 'did not work' in l: bad.append(k)
        if k in STEPS: progress((27, 34, 37, 52, 58)[STEPS.index(k)], text)
    done = not p.wait() and not bad and all((D / n).is_file() for n in BOOKS); put(f, json.dumps(dict(how=how, tries=was['tries'] + 1, done=done))); say('NOTE', '' if done else 'Some names or pictures are missing. You can play all the same.')
def switches():
    """server/switches.py: what is wanted outside the Crucible."""
    if (d := str(Path(__file__).resolve().parents[1] / 'server')) not in sys.path: sys.path.append(d)
    import switches as s; return s
def story():
    """What lies outside the Crucible, out of the person's own files: tools/worldbook.py, unless every switch of server/switches.py is off. It keeps its own book of what is done; without it the game runs all the same."""
    if not {'D1_STORY', 'D1_PVE', 'D1_AREAS', 'D1_ESTATE', 'D1_SOCIAL'} & {*switches().wanted()} or not (P := R / 'tools' / 'worldbook.py').is_file(): return
    p = subprocess.Popen([sys.executable, '-u', str(P), 'start'], cwd=R, env=dict(os.environ, D1_USER=str(U)), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding='utf-8', errors='replace', creationflags=HIDDEN); said = False
    for l in p.stdout:
        log('worlds:', l.rstrip()); a, _, b = l.strip().partition(' '); x, _, w = b.partition(' ')
        if a == 'PART' and w: said or say('NOTE', 'Only once: half a minute on a quick PC, some minutes on a slow one. If you stop it, it goes on from there next time.'); said = True; progress(60 + int(35 * float(x)), f'Reading your game files: {w} ...')
    if p.wait() or said: say('NOTE', '' if not p.returncode else 'Not everything for the missions could be read. The Crucible works all the same.')

# ---- who this is
PLAYED = ('account.json', 'account.json.broken-*', 'account.before-estate.json', 'account-before-*.json', 'player.json', 'who.txt', 'number.txt', 'deleted.json', 'stats.json')      # what only a folder has in which an account was made once
def account():
    """The account, made once. Somebody new is asked by the start window how they want to begin (launcher/src/ask.rs; the user, 30 Dec 2026): with a Guardian of their own from the first mission, or with the three finished ones. What is there is never touched nor asked about; when it cannot be read, or is gone although somebody has played here, nothing is made in its place."""
    f = U / 'account.json'
    if isinstance(load(f, firm=True), dict): return
    if l := [p.name for n in PLAYED for p in U.glob(n)]: log('no account, but', l); raise Stop(f'Your characters could not be read. The file with them is {"damaged" if f.exists() else "missing"}:\n{f}\n\nNothing was changed. If you have a copy of this file, put it back there; the folder opens now.\n\nIf you want to begin anew instead: give the folder "user" another name, then start damascus_inf.exe again.', U)
    how = {'0': 'blank'}.get(os.environ['READY'], 'ready') if 'READY' in os.environ else ask() if os.environ.get('D1_ASKS') == '1' else 'ready'      # READY: tests. Without a window that can ask (an exe from before 1.0.0 that has just updated itself, tools without one) the three, as before
    base = load(R / 'start' / 'account.json', firm=True)
    if how != 'ready': import starter; base = starter.blank(base)      # nobody in it: the game makes a character with you
    if how == 'new': base['fresh'] = 1      # and that one begins at the beginning (server/objects.py create)
    if not any((U / n).exists() for n in ('lineup.txt', 'crew.txt')): put(U / 'lineup.txt', 'both')      # somebody new has bots from the start (the user, 29 Dec 2026)
    put(f, json.dumps(base, indent=1)); log('a new account:', how)
def ask():
    """-> new or ready. The window closed: nothing is decided, and the next start asks again."""
    say('ASK', 'first'); a = (sys.stdin.readline() if sys.stdin else '').strip()
    if a not in ('new', 'ready'): log('no answer'); sys.exit(0)
    return a
def person():
    """Number, account and name of this install, made once; a newer release leaves them alone."""
    account(); n = 'player.json'
    if load(U / n, firm=True) is None:
        if (U / n).exists(): os.replace(U / n, U / (n + f'.broken-{int(time.time())}'))
        shutil.copyfile(R / 'start' / n, U / (n + '.new')); os.replace(U / (n + '.new'), U / n)
    try: import party; return firm(party.identity, str(U)), firm(party.number, str(U)), party
    except ImportError as e:
        log('without party.py:', e); f = U / 'number.txt'; n = f.read_text().strip() if f.exists() else ''
        if not n.isdigit() or int(n) not in numbering.PEOPLE: n = str(secrets.choice(PEOPLE)); put(f, n)
        f = U / 'who.txt'; f.exists() or put(f, secrets.token_hex(16)); return f.read_text().split()[0], int(n), None

# ---- beginning
def writable():
    if not os.access(__file__, os.W_OK): [os.chmod(os.path.join(d, n), 0o666) for x in (U, RUN, R / 'logs', R / 'server') for d, _, l in os.walk(x) for n in l]      # copied from somewhere that marks every file as read-only
    try:
        for d in (U, R / 'logs' / 'seq', RUN): d.mkdir(parents=True, exist_ok=True)
        for d in (R, U, RUN, R / 'logs', R / 'server' / 'data'): f = d / f'.try{os.getpid()}'; f.write_bytes(b'x'); f.unlink()
    except OSError as e: raise Stop(f'Windows does not let this program write into its own folder:\n{R}\n\nMove the whole folder to another place, for example to the desktop or to C:\\Games, and start it there. (A virus scanner with "controlled folder access" can be the reason too.)\n\n[{e.strerror or type(e).__name__}]', OUT)
def prepare():
    old = OUT / 'Crucible.exe'      # our own name up to v0.1.2: two programs side by side would only puzzle people. Only when it is ours, and we are not running from it
    try: (OUT / 'damascus_inf.exe').is_file() and old.is_file() and old.stat().st_size < 1 << 20 and 'Crucible on PC (fan project)'.encode('utf-16-le') in old.read_bytes() and old.unlink()
    except OSError as e: log('the old program stays:', repr(e))
    import ready; progress(2, 'Looking for the game ...'); m, s32 = game(); link(m); f = U / 'ready.json'; now = dict(release=release(), mount=str(m.resolve()), exe=[(x := (m / EXE).stat()).st_size, x.st_mtime_ns], pc=os.environ.get('COMPUTERNAME', '')); whole = lambda: (RUN / 'BUILD_OK').exists() and not ready.programs(R, RUN)
    if load(f) != now or not whole():
        for bad, t in ready.graphics(ready.cards(), os.environ.get('D1_GPU') or '') + ready.room(ready.memory(), shutil.disk_usage(R).free):      # before the long part. run.py asks again at every start
            if bad: raise Stop(ready.words(t))
            log('note:', t)
        account(); compare(m, s32, load(R / 'start' / 'expected.json')); progress(21, 'Getting the game ready ...'); (RUN / 'BUILD_OK').unlink(missing_ok=True); ours(); system_files(s32); (RUN / 'BUILD_OK').touch()
        if not whole(): raise Stop(ready.words(ready.programs(R, RUN)[0][1]), RUN)
        put(f, json.dumps(now))
    account(); books(); story()

# ---- the game
def window():
    """The window of our game, 0 as long as there is none."""
    u, k = ctypes.WinDLL('user32'), ctypes.WinDLL('kernel32'); k.OpenProcess.restype = w.HANDLE; found = [0]; want = os.path.normcase(str(RUN / EXE))
    def one(h, _):
        r = w.RECT()
        if not u.IsWindowVisible(w.HWND(h)) or not u.GetWindowRect(w.HWND(h), ctypes.byref(r)) or r.right - r.left < 200: return True
        pid = w.DWORD(); u.GetWindowThreadProcessId(w.HWND(h), ctypes.byref(pid)); p = k.OpenProcess(0x1000, False, pid.value)
        if not p: return True
        b = ctypes.create_unicode_buffer(1024); n = w.DWORD(1024); ok = k.QueryFullProcessImageNameW(w.HANDLE(p), 0, b, ctypes.byref(n)); k.CloseHandle(w.HANDLE(p))
        if ok and os.path.normcase(b.value) == want: found[0] = h; return False
        return True
    u.EnumWindows(ctypes.WINFUNCTYPE(w.BOOL, ctypes.c_void_p, w.LPARAM)(one), 0); return found[0]
def box():
    """The folder "logs" beside the exe (tools/logbox.py). A folder of a damaged download may lack it: then without."""
    try: import logbox; return logbox.Box(R, U, RUN, OUT / 'logs', log)
    except Exception as e: log('without the folder logs:', repr(e)); return None
PACKED = [False]      # has this start made one already? An error at the end of a run needs no second
def written(me, since):
    """The game's log of this run, as run.py has noted it."""
    try: f = R / 'logs' / f'.now{me}'; return R / f.read_text().strip() if f.stat().st_mtime >= since else None
    except OSError: return None
STILL = 'The game has been stuck for more than a minute and will probably not recover.\n\nEnd it and start it again? What you have earned is kept.\n\nYes: start again.   No: keep waiting.'
class Hang:
    """The last resort: the game itself (shim/src/halt.rs) writes hang.txt when a state that only lies between two places has not ended after a minute, or its main loop stands still, and takes it away when it goes on. Asked once for each time, beside everything else; `yes` when the person wants it ended."""
    def __init__(s): s.f = U / 'hang.txt'; s.f.unlink(missing_ok=True); s.asked = None; s.yes = False; s.what = ''
    def look(s):
        try: k = s.f.stat().st_mtime_ns; s.what = s.f.read_text(encoding='utf-8', errors='replace')[:200]
        except OSError: return False
        if k != s.asked: s.asked = k; log('the game stands still:', s.what); threading.Thread(target=s.ask, args=(k,), daemon=True).start()
        return s.yes
    def ask(s, k):
        if os.environ.get('D1_NOBOX'): return
        a = ctypes.WinDLL('user32').MessageBoxW(None, STILL, 'damascus_inf', 0x51034)      # yes or no, in front of the game
        try: s.yes = a == 6 and s.f.stat().st_mtime_ns == k      # it may have gone on in the meantime
        except OSError: pass
LOST = [-1e9]      # when the game was last started again because of the graphics card
def back(t, now):
    """Did the game end because the graphics card was lost (shim/src/report.rs LOST)? Then it is started again by itself, but once in ten minutes at most: a card that goes again and again needs its person."""
    if not re.search(r'^exited by itself, code 0xd1d10004\b', t, re.M) or now - LOST[0] < 600: return False
    LOST[0] = now; return True
AGAIN = ' '      # what play() gives back to be started once more as the same player
def play(who, me, party, join=''):
    """One run of the game. -> the text to join with when it has to start again under another number (AGAIN: under the same), else None."""
    import together
    if together.taken(NET + str(me)): raise Stop('The game is still running from before, or is just ending. Wait half a minute and try again. If that does not help, restart the PC.')
    progress(96, 'Starting the game ...'); say('NOTE', ''); e = dict(os.environ, D1_ME=str(me), D1_RUN='run', D1_USERDIR='user', D1_LIVE='1', D1_LIVE_PORT=str(8096 + me), D1_WITH=','.join(map(str, sorted({1, *numbering.PEOPLE, *numbering.BOTS}))), D1_START_WAIT='5', D1_WHO=who)
    e['D1_BACK'] = str(int(time.monotonic() - LOST[0] >= 600))      # run.py: no window then
    if not e.get('D1_NET'): [e.pop(k, None) for k in ('D1_PRESS', 'D1_QUIET', 'D1_NO_RENDER', 'D1_MIN_PLAYERS')]
    crew = p = None; b = box(); kept = [0, False]; came = False; look = 0; os.environ.pop('D1_LOGBOX', None); since = time.time() - 1
    if b and b.on(): os.environ['D1_LOGBOX'] = str(OUT / 'logs')      # bridge.py: where a guest's package lies, and where the host's PC puts those of friends
    def keep(kind=None, said='', code=0):
        """Once a run: as soon as the game is gone, also while its message box is still open."""
        if b and not kept[1]: kept[1] = PACKED[0] = True; z = b.write(written(me, since), kind, said, code); b.hand_over(p, z)
    os.environ['D1_PLAYBOX'] = str(R / 'logs' / 'play' / 'send'); post = None      # before p starts its bridge
    try: import lessons; post = lessons.Post(str(R))      # the matches written down here, for a star that collects them: not with a no in user/play.txt
    except Exception as x: log('PLAY:', repr(x))
    if party:
        try: import crew as c; crew = c.Crew(str(R), me, lambda *a: log('CREW', *a))
        except Exception as x: log('without test players:', repr(x))
        p = firm(party.Party, str(U), me, log, crew); join.strip() and p.do('join ' + join); p.start()
    mail = None
    if b and p and not os.environ.get('D1_NOBOX'):
        import logbox; mail = logbox.Mail(b, p, R / 'reports').start()      # reports go to the star by themselves
    out = R / 'logs' / 'run.txt'; shown = False; hang = Hang()
    try:
        with open(out, 'w', encoding='utf-8') as h: q = subprocess.Popen([sys.executable, str(R / 'tools' / 'run.py'), '259200'], cwd=R, env=e, stdin=subprocess.DEVNULL, stdout=h, stderr=subprocess.STDOUT, creationflags=HIDDEN)
        if (U / 'record-my-walks.txt').exists() and (R / 'tools' / 'record.py').exists(): subprocess.Popen([sys.executable, '-I', str(R / 'tools' / 'record.py'), 'OWN=1', f'COPY={me}'], cwd=R, env=e, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=HIDDEN | 0x4000)      # only for whoever puts this file there: their own walks, for the bots to learn from; stays on this PC
        while q.poll() is None:
            time.sleep(.25)
            if not shown and (h := window()): shown = True; say('RUNNING', h)
            if shown:
                look += 1
                if look % 4 == 0:      # once a second
                    if post:
                        try: post.turn(p)
                        except Exception as x: log('PLAY:', repr(x)); post = None      # never a reason to disturb a game
                    if together.taken(NET + str(me)): came = True; kept[0] = 0
                    elif came: kept[0] += 1      # only after it has answered once: the window is there before the server (27 Dec 2026: packed after 4 s). Our server ends with the game; run.py stays while a box is open
                    if kept[0] == 6: keep()      # six seconds: a server that ended by itself is back before that (tools/run.py until()), and the only package of this run would be spent
                    if kept[0] < 6 and hang.look(): keep('freeze', hang.what); q.kill(); q.wait(); progress(96, 'Starting the game again ...'); return AGAIN      # as below: the game ends with run.py
            if p and p.state == 'again' and p.again: again = p.again; time.sleep(4); q.kill(); q.wait(); progress(96, 'Starting the game again ...'); return again      # four seconds to read the sentence on the page; the game ends with run.py (one job)
        t = out.read_text(encoding='utf-8', errors='replace'); log('the game has ended:', t.splitlines()[:1]); m = re.search(r'^\*\*\* (.+)', t, re.M); keep(None if shown else 'start', m[1] if m else '' if shown else (t.strip().splitlines() or [''])[-1][:300])
        if e['D1_BACK'] == '1' and back(t, time.monotonic()): log('the graphics card was lost: once more'); progress(96, 'The graphics card stopped answering. Starting the game again ...'); return AGAIN
        if not shown and '*** ' not in t and 'exited by itself' not in t: raise Stop('The game did not start: ' + (t.strip().splitlines() or ['no reason was given'])[-1][:300], R / 'logs')      # with *** the person has been told
    finally:
        if mail: mail.over = True; mail.look(20)      # one written in the window after the game
        p and p.stop(); crew and crew.stop()
def newer():
    """A newer version is put in place before anything else (tools/update.py); then this program starts afresh and we only pass on what it says. Tests (D1_NET) never ask, except with D1_UPDATE=http://127.0.0.1:PORT/."""
    page = os.environ.get('D1_UPDATE', '')
    if os.environ.pop('D1_UPDATED', '') or os.environ.get('D1_NET') and not page: return False
    if (RUN / EXE).is_file():
        try: open(RUN / EXE, 'r+b').close()
        except OSError: log('no updates: the game of this folder is running'); return False
    try: import update
    except ImportError as e: log('no updates:', e); return False
    v = update.update(OUT, log, progress, page or None, plain=page.startswith('http://127.0.0.1:'))
    if not v: return False
    progress(99, f'Version {v} is there. Starting it ...'); r = subprocess.run([sys.executable, '-u', str(R / 'tools' / 'main.py')], cwd=R, env=dict(os.environ, D1_UPDATED='1'), stdin=sys.stdin or subprocess.DEVNULL, creationflags=HIDDEN)      # the window's answer goes along
    if r.returncode: sys.exit(r.returncode)
    return True
def main():
    os.chdir(R); sys.path[:0] = [str(R / 'tools')]; os.environ.update(D1_PARTY='1', PYTHONUTF8='1'); [os.environ.setdefault(k, '1') for k in ('D1_FIRETEAM', 'D1_NATIVE_FRIENDS')]; [os.environ.pop(k, None) for k in ('D1_ME', 'D1_RUN', 'D1_USERDIR', 'D1_USER', 'D1_GAME', 'D1_PERSON', 'D1_FRIEND_OF', 'D1_REPORT') if not os.environ.get('D1_NET')]
    writable(); f = R / 'logs' / 'start.txt'; old = f.read_text(encoding='utf-8', errors='replace')[-60000:] if f.exists() else ''; f.write_text(old, encoding='utf-8'); LOG[0] = open(f, 'a', encoding='utf-8', errors='replace'); log('---- start', time.strftime('%d %b %Y'), 'release', release(), 'Python', sys.version.split()[0])
    if newer(): return
    import together; together.together(); prepare(); who, me, party = person(); log('player number', me)
    if os.environ.get('D1_ONLY_PREPARE'): return progress(100, 'Ready.')
    join = ''
    while (join := play(who, me, party, join)):
        me = firm(party.number, str(U)) if party else me; log('again, as player', me)
        for _ in range(60):      # until the ports of the old one are free
            if not together.taken(NET + str(me)): break
            time.sleep(.5)
if __name__ == '__main__':
    try: main()
    except Stop as e: log('STOP', e); not PACKED[0] and (b := box()) and b.write(None, 'start', str(e)); e.open and say('OPEN', e.open); say('ERROR', e); sys.exit(0)
    except SystemExit: raise
    except BaseException as e: log(traceback.format_exc()); not PACKED[0] and (b := box()) and b.write(None, 'problem', type(e).__name__); print(f'{type(e).__name__}: {e}', flush=True); sys.exit(1)
