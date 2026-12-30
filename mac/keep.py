# SPDX-License-Identifier: GPL-2.0-or-later
"""Keeps a star running: starts mac/host.py, starts it again when it ends, and puts a newer version in place while nobody is in a match. keep.py [FOLDER=mac/user] [NUMBER=31]      (mac/star.py on starts it, on a Mac through mac/autostart.sh)
The newer version: tools/update.py asks our page and checks the signature, as on every player's PC; here is only what a star needs beside that. A star's folder is flat: server, tools, mac, ours, start (python too on Windows), what the release has under app/. mac/ travels as app/tools/mac:
    every copy from before 28 Dec 2026 refuses a release with any other new folder (update.py OURS), and would never update again.
FOLDER/update.txt with the word no: never asks. FOLDER/keep.do, one word: stop | restart | update | back (mac/star.py writes it). FOLDER/keep.json: what is going on, for star.py status.
Going back: every file that is replaced lies in update/old, and update/journal.json names it before the first one moves. If the new host is not up within a minute, or the power goes in the middle, everything goes back and that version is not tried again by itself (after a power cut it is).
keep.py check: does every program here compile, and is the updater whole? The new version has to say so itself before it is kept."""
import json, os, random, secrets, shutil, signal, socket, subprocess, sys, threading, time, zipfile
from pathlib import Path
M = Path(__file__).resolve().parent; ROOT = M.parent; SITE = str(M / 'site'); sys.path.insert(0, str(ROOT / 'tools')); import update
NT = update.NT; QUIET = dict(creationflags=0x08000000) if NT else {}; TRIAL, EVERY = 60, 3 * 3600; TOPS = {'server', 'tools', 'mac', 'ours', 'start', 'LICENSE', 'version.txt', 'files.txt'} | ({'python'} if NT else set())
NEED = {'app/tools/mac/host.py', 'app/tools/mac/keep.py', 'app/tools/mac/star.py', 'app/tools/party.py', 'app/server/d1server.py'}
def place(n):
    """Where a file of a release belongs in a star's folder. '': a star has no use for it."""
    p = n.split('/')[1:] if n.startswith('app/') else ['']; p = p[1:] if p[:2] == ['tools', 'mac'] else p
    if p[0] == 'mac' and p[1:2] == ['user'] or n.startswith('app/mac/'): raise update.No(f'odd name {n!r}')
    return '/'.join(p) if p[0] in TOPS else ''
def read(f, other=''):
    try: return Path(f).read_text('utf-8').strip()
    except (OSError, ValueError): return other
def load(f):
    try: d = json.loads(Path(f).read_text('utf-8')); return d if isinstance(d, dict) else {}
    except (OSError, ValueError): return {}
def put(f, t):
    """Written whole and then put in place; only the owner can read it."""
    f = Path(f); w = f.with_name(f.name + '.new')
    with os.fdopen(os.open(w, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w', encoding='utf-8', newline='\n') as h: h.write(t)
    update.again(os.replace, w, f)
def version(root=ROOT): return read(root / 'version.txt')

# ---- putting a version in place, and taking it away again
class Shelf:
    """update/ of a star: new.zip, new/, old/, journal.json {from, to, files, fresh, state: open | trial | kept}."""
    def __init__(s, root): s.root = Path(root); s.dir = s.root / 'update'; s.note = s.dir / 'journal.json'
    def write(s, j, state): j['state'] = state; put(s.note, json.dumps(j))
    def install(s, d):
        """Everything is unpacked and looked at before the first file moves."""
        new, old = s.dir / 'new', s.dir / 'old'; [shutil.rmtree(x, ignore_errors=True) for x in (new, old)]; s.note.unlink(missing_ok=True); files = []
        if old.exists(): raise update.No('the version before cannot be cleared away')
        with zipfile.ZipFile(s.dir / 'new.zip') as q:
            o = update.names(q)
            if not NEED <= set(o): raise update.No('this version has nothing for a star in it')
            if q.read('app/version.txt').decode().strip() != d['version']: raise update.No('another version inside')
            for n, x in o.items():
                if not (t := place(n)): continue
                b = q.read(x); p = s.root / t      # read() compares the checksum
                if p.is_file() and p.stat().st_size == len(b) and p.read_bytes() == b: continue
                (new / t).parent.mkdir(parents=True, exist_ok=True); (new / t).write_bytes(b); files.append(t)
        have = {place(n) for n in o}; gone = [t for n in read(s.root / 'files.txt').splitlines() if update.OURS.fullmatch(n) and '..' not in n.split('/') and (t := place(n)) and t not in have and (s.root / t).is_file()]
        files.sort(key=lambda t: (t == 'version.txt', t in ('mac/keep.py', 'tools/update.py'))); j = {'from': version(s.root), 'to': d['version'], 'files': files + gone, 'fresh': [t for t in files if not (s.root / t).exists()]}; s.write(j, 'open')
        try:
            for t in j['files']:
                p, a = s.root / t, old / t
                if p.exists(): a.parent.mkdir(parents=True, exist_ok=True); update.again(os.replace, p, a)
                if (new / t).exists(): p.parent.mkdir(parents=True, exist_ok=True); update.again(os.replace, new / t, p)
            s.fill(); s.write(j, 'trial'); shutil.rmtree(new, ignore_errors=True); (s.dir / 'new.zip').unlink(missing_ok=True)
        except OSError: s.undo(); raise
        return j
    def undo(s):
        """The version before, whole. Can be cut off at any point and done again: what is back already is no longer in old/."""
        j = load(s.note)
        if not j: return False
        for t in j['files']:
            p, a = s.root / t, s.dir / 'old' / t
            if a.exists(): p.parent.mkdir(parents=True, exist_ok=True); update.again(os.replace, a, p)
            elif t in j['fresh']: p.unlink(missing_ok=True)
        s.fill(); s.note.unlink(missing_ok=True); return True
    def fill(s):
        """Bots on a Mac start from run/, which has copies of our own programs."""
        if NT or not (s.root / 'run' / 'BUILD_OK').exists(): return
        for p in (s.root / 'ours').glob('*.dll'):
            t = s.root / 'run' / p.name; w = t.with_name(p.name + '.new'); b = p.read_bytes()
            if not t.is_file() or t.read_bytes() != b: w.write_bytes(b); update.again(os.replace, w, t)      # never into the old file: other folders may hold it too
class Keep:
    def __init__(s, user=None, me=31, root=ROOT):
        s.root, s.user, s.me = Path(root), Path(user or M / 'user').resolve(), int(me); s.user.mkdir(mode=0o700, parents=True, exist_ok=True); s.f = lambda n: s.user / n; s.shelf = Shelf(root); s.p = None; s.token = ''; s.since = 0; s.falls = 0; s.next = 0; s.end = threading.Event(); s.said = read(s.f('update.say')); s.found = None; s.look = time.time() + float(os.environ.get('D1_KEEP_SOON') or random.uniform(120, 600)); s.hand = False; s.due = 0; s.ahead = 0; s.warned = 0; s.told = None, 0; s.well = time.time(); s.page = update.PAGE; s.plain = s.page.startswith('http://127.0.0.1:')
    def log(s, *a):
        f = s.f('keep.log')
        try:
            if f.exists() and f.stat().st_size > 1 << 20: os.replace(f, f.with_suffix('.old.log'))
            with open(f, 'a', encoding='utf-8') as h: print(time.strftime('%d %b %H:%M:%S'), *a, file=h)
        except OSError: pass
    def say(s, t): s.said = time.strftime('%d %b %H:%M  ') + t; put(s.f('update.say'), s.said); s.log(t)
    # ---- the host
    def start(s):
        s.token = secrets.token_hex(6); s.since = time.time(); e = dict(os.environ, D1_KEPT=s.token, PYTHONPATH=os.pathsep.join(dict.fromkeys([SITE, *filter(None, os.environ.get('PYTHONPATH', '').split(os.pathsep))])))
        with open(s.f('host.say'), 'wb') as h: s.p = subprocess.Popen([sys.executable, '-u', str(s.root / 'mac' / 'host.py'), str(s.user), str(s.me)], env=e, cwd=s.root, stdin=subprocess.PIPE, stdout=h, stderr=subprocess.STDOUT, **QUIET)
    def stop(s):
        """Its input ends, so it says goodbye to everybody and ends."""
        p, s.p = s.p, None
        if not p: return
        try: p.stdin.close()
        except OSError: pass
        try: p.wait(20)
        except subprocess.TimeoutExpired: s.log('the host did not end by itself'); p.kill(); p.wait(9)
    def state(s): d = load(s.f('state.json')); return d if s.p and s.p.poll() is None and d.get('token') == s.token and time.time() - d.get('at', 0) < 20 else {}
    def up(s): d = s.state(); return d.get('state') == 'hosting' and d.get('server') is True
    def tell(s, t):
        """A line in the game's chat for everybody who is here, from the star itself (server/chat.py)."""
        import urllib.parse, urllib.request
        try: ok = urllib.request.urlopen(f'http://127.0.{os.environ.get("D1_NET", "0")}.{s.me}:8090/local/say?all:{urllib.parse.quote(t)}', timeout=5).read() == b'said'
        except OSError: ok = False
        s.log('chat:', t, '' if ok else '(did not get out)')
    def warn(s, now):
        """`star update 10` (the user, 29 Dec 2026): an update waits for nobody, but a match can be finished. Said when it is here, and once more a minute before."""
        left = s.due - now; k = 2 if left <= 65 else 1      # 65: with one minute's notice the first look came a hair before the 60 seconds, and it was said twice
        if s.warned >= k or s.empty(): return
        s.warned = k; n = max(1, round(left / 60)); s.tell(f'Server update to {s.found["version"]} in {n} minute{"s" * (n > 1)}. You will be disconnected. Then restart your game to update it.')
    def quiet(s): return not s.state().get('busy')      # nobody searches or plays; a host that is not up holds up nobody
    def empty(s): return not s.state().get('people')      # nobody here at all. An announced update goes by this one: on 30 Dec 2026 it came at once, without a word, while somebody was in orbit
    # ---- a newer version
    def bad(s): return read(s.f('update.bad'))
    def ask(s):
        if read(s.f('update.txt')).lower() == 'no' and not s.hand: return
        have = version(s.root)
        if not have and not s.hand: return      # put here by hand, out of the project
        try:
            d = update.newest(s.page, s.plain)
            if update.version(d['version']) <= update.version(have): s.hand and s.say(f'{have} is the newest'); s.hand = False; s.due = 0; return      # what was announced was for this one look: the next release comes by its own rules
            if d['version'] == s.bad() and not s.hand: return
            update.get(d, s.shelf.dir / 'new.zip', s.page, None, plain=s.plain); s.found = d; s.due = s.due and max(s.due, time.time() + 60 * s.ahead); (s.empty() if s.due else s.quiet()) or s.say(f'{d["version"]} is here and ' + (f'comes at {time.strftime("%H:%M", time.localtime(s.due))}, whoever plays' if s.due else 'waits until nobody is in a match'))
        except (update.No, OSError, ValueError, KeyError) as e: (s.hand or not isinstance(e, update.No)) and s.say(f'no update: {str(e)[:120] or type(e).__name__}'); s.log('asked:', type(e).__name__, str(e)[:120]); s.hand = False; s.due = 0
    def change(s):
        """The old host ends, the new one gets its minute."""
        d, s.found, s.hand, s.due = s.found, None, False, 0; was = s.up(); files = [s.root / 'mac/keep.py', s.root / 'tools/update.py']; mine = [f.read_bytes() for f in files]; s.log('from', version(s.root) or 'no version', 'to', d['version']); s.stop()
        try: j = s.shelf.install(d)
        except (update.No, OSError, ValueError, KeyError, RuntimeError, zipfile.BadZipFile) as e: s.start(); put(s.f('update.bad'), d['version']); return s.say(f'{d["version"]} could not be put in place, everything is as before: {str(e)[:120]}')
        why = s.trial(was)
        if why: s.log(why); s.stop(); s.shelf.undo(); put(s.f('update.bad'), d['version']); s.start(); return s.say(f'{d["version"]} did not come up, {j["from"] or "the one before"} is back')
        s.shelf.write(j, 'kept'); s.say(f'{d["version"]} is running' if s.up() else f'{d["version"]} is in place, but the star does not come up, as before')
        if [f.read_bytes() for f in files] != mine: s.stop(); s.log('starting afresh with the new keep.py'); again()
    def trial(s, was):
        """'' or what is wrong. A host that was not up before the change (no addresses, say) is not held against the new version."""
        try: r = subprocess.run([sys.executable, str(s.root / 'mac' / 'keep.py'), 'check'], capture_output=True, text=True, timeout=TRIAL, **QUIET)
        except (OSError, subprocess.TimeoutExpired) as e: return f'its check does not run: {type(e).__name__}'
        if r.returncode or 'fine' not in r.stdout: return 'its check says: ' + (r.stdout + r.stderr).strip()[-300:]
        s.start(); stop = time.time() + TRIAL
        while time.time() < stop and not s.end.is_set():
            if s.up(): return ''
            if s.p.poll() is not None and was: return f'the host ended with {s.p.poll()}: ' + read(s.f('host.say'))[-300:]
            time.sleep(.5)
        return 'the host was not up within a minute' if was else ''
    def back(s):
        if load(s.shelf.note).get('state') != 'kept': return s.say('there is no version before this one here')
        j = load(s.shelf.note); s.stop(); s.shelf.undo(); put(s.f('update.bad'), j['to']); s.start(); s.say(f'{j["from"] or "the version before"} is back; {j["to"]} is not put in place again by itself'); s.stop(); again()
    # ----
    def order(s, k, more=''):
        s.log('order:', k[:20])
        if k == 'stop': s.end.set()
        elif k == 'restart': s.stop(); s.falls = 0; s.start()
        elif k == 'update': s.hand = True; s.look = 0; s.ahead = min(60, int(more)) if more.isdigit() else 0; s.due = time.time() + 60 * s.ahead if more.isdigit() else 0; s.warned = 0; s.found and s.due and s.say(f'{s.found["version"]} comes at {time.strftime("%H:%M", time.localtime(s.due))}, whoever plays')
        elif k == 'back': s.back()
    def turn(s):
        f = s.f('keep.do')
        if f.exists(): k = read(f).split(); f.unlink(missing_ok=True); k and s.order(*k[:2])
        now = time.time()
        if s.p and s.p.poll() is not None: s.log('the host ended with', s.p.poll()); s.falls = 1 if now - s.since > 300 else s.falls + 1; s.next = now + min(60, 2 ** s.falls); s.p = None
        if not s.p and now >= s.next and not s.end.is_set(): s.start()
        if now >= s.look: s.look = now + (60 if s.found else EVERY); s.found or s.ask()
        up = s.up(); s.well = now if up else s.well
        if s.found and s.due: s.warn(now)
        if s.found and (s.empty() or now >= s.due if s.due else s.quiet()) and (up or now - s.well > 120): s.change()      # one that has only just been started gets its time first: else a bad version would pass for no worse than the one before
        x = dict(pid=os.getpid(), said=s.said, waits=bool(s.found), up=up)
        if x != s.told[0] or now - s.told[1] > 5: s.told = x, now; put(s.f('keep.json'), json.dumps(dict(x, at=now)))
    def run(s):
        j = load(s.shelf.note)
        if j.get('state') in ('open', 'trial'): s.shelf.undo(); s.say(f'the change to {j.get("to")} was cut off, {j.get("from") or "the version before"} is back')      # tried again: a power cut is not its fault
        s.log('---- start', version(s.root) or 'no version'); f = s.f('keep.do'); f.exists() and time.time() - f.stat().st_mtime > 60 and f.unlink(missing_ok=True); s.start()      # an order from the last time is nobody's wish now; one that came while we started afresh is
        while not s.end.wait(.5):
            try: s.turn()
            except Exception as e: s.log('FAILED', type(e).__name__, str(e)[:200]); time.sleep(5)
        s.stop(); s.f('keep.json').unlink(missing_ok=True); s.log('end')
def again():
    """This program once more, from its new file. On a Mac the same process goes on, so launchd notices nothing."""
    a = [sys.executable, '-u', str(M / 'keep.py'), *sys.argv[1:]]; GATE and GATE[0].close()
    if NT: subprocess.Popen(a, cwd=ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **QUIET); os._exit(0)
    os.execv(sys.executable, a)
GATE = []
def alone(user, wait=15):
    """Only one for a folder: a port inside this computer, worked out from the folder's name, that goes away with the process however it ends."""
    import zlib; port = 40000 + zlib.crc32(str(user).lower().encode()) % 9000; end = time.time() + wait
    while True:
        x = socket.socket(); hasattr(socket, 'SO_EXCLUSIVEADDRUSE') and x.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try: x.bind(('127.0.0.1', port)); GATE.append(x); return True
        except OSError:
            x.close()
            if time.time() > end: return False
            time.sleep(.5)
def check():
    n = 0
    for f in [*M.glob('*.py'), *(M / 'site').glob('*.py'), *(ROOT / 'tools').glob('*.py'), *(ROOT / 'server').glob('*.py')]: compile(f.read_bytes(), str(f), 'exec'); n += 1
    assert update.N and update.names and update.get and place('app/tools/mac/keep.py') == 'mac/keep.py' and Shelf.undo; print(n, 'programs, fine')
def main():
    if sys.argv[1:] == ['check']: return check()
    k = Keep(*sys.argv[1:3])
    if not alone(k.user): sys.exit('this star is running already')
    [signal.signal(x, lambda *a: k.end.set()) for x in (signal.SIGTERM, signal.SIGINT)]; k.run()
if __name__ == '__main__': main()
