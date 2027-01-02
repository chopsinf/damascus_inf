# SPDX-License-Identifier: GPL-2.0-or-later
"""The folder "logs" beside damascus_inf.exe: one small cleaned package for every time the game was closed, fell over or said something went wrong. Also how a guest's package gets to the host of their party.
main.py writes them (Box.write) and hands them over (Box.hand_over); bridge.py on the host's PC takes them in (Inbox). What goes in is chosen and cleaned by report.py, as for "Report a problem"; here a longer piece of the same logs is taken, and what the starter said.
    user/logs.txt with the word no:  nothing is written, nothing sent, nothing taken in.
There is no fixed place on the internet these go to. If there is one some day it is one more function in WAYS: it gets the box, the party and the file, and says whether it has arrived.
logbox.py look FILE.zip: what a package that came from a friend says; as text, nothing is unpacked to the disk or started."""
import hashlib, json, os, re, shutil, struct, sys, threading, time, zipfile, zlib; from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
KEEP, BIGGEST, PIECE = 10, 1 << 20, 24 << 10; FROM_FRIENDS, STORE, HOURLY, EACH, ALL, SPARE = 400, 100 << 20, 6, 8, 300, 1 << 30      # own packages kept; bytes of one; bytes of a frame; packages from friends kept, their bytes together, how many an hour from one of them; how many of one number are kept, so that nobody can push out what others sent; how many an hour from all (who comes in again may get another number); bytes of disk that stay free
NAME = re.compile(r'session-\d{8}-\d{6}-(?:closed|problem|crash|freeze|start)\.zip'); ZIP = b'PK\x03\x04'
REPORT = re.compile(r'D1-REPORT-(?:problem|crash|freeze|start)-\d{4}-\d{6}\.zip'); REPORTS, STORE_REPORTS, EACH_REPORTS, BIG_REPORT = 300, 200 << 20, 40, 4 << 20      # what somebody wrote under "Report a problem": kept apart and longer, so that no ordinary package pushes one out
def most(name): return BIG_REPORT if REPORT.fullmatch(name) else BIGGEST if NAME.fullmatch(name) else 0
MORE = [(re.compile(r'\bD1[JAS]\s*-\s*[A-Z2-7=]{4,}', re.I), '<address or code>'), (re.compile(r'\b(?:secret|token|password|authorization|bearer)\b\s*[=:]?\s*\S+', re.I), '<key>')]
WHAT = {'closed': 'The game was closed.', 'problem': 'The game said that something is wrong.', 'crash': 'The game crashed.', 'freeze': 'The game froze.', 'start': 'The game did not start properly.'}
def allowed(user):
    try: return (Path(user) / 'logs.txt').read_text(encoding='utf-8-sig', errors='replace').strip().lower() not in ('no', 'off', '0')
    except OSError: return True
def clean(private, t):
    """One line as it may stand in a package, or None."""
    for p, to in MORE: t = p.sub(to, t)
    t = private.clean(t)[:800]; return None if private.finds(t) or any(p.search(t) for p, _ in MORE) else t
def starter(f, private, most=60_000):
    """What the starter wrote since its last start (start.txt)."""
    try: t = Path(f).read_text(encoding='utf-8', errors='replace')
    except OSError: return ''
    at = t.rfind('---- start '); l = t[max(0, t.rfind('\n', 0, max(0, at)) + 1):][-most:].splitlines(); o = [clean(private, x) for x in l if ' PROGRESS ' not in x]; n = sum(x is None for x in o)
    return '\n'.join([x for x in o if x is not None] + ([f'({n} lines left out: something private could be in them)'] if n else [])) + '\n'
class Box:
    def __init__(s, root, user, run, folder, log=lambda *a: None): s.root, s.user, s.run, s.folder, s.log = Path(root), Path(user), Path(run), Path(folder), log
    def on(s): return allowed(s.user)
    def write(s, game=None, kind=None, said='', code=0):
        """-> the finished package, None when it is switched off or cannot be. game: the game's log; without one the starter's words alone. kind: None: read from the log how it ended. Never raises: whoever only wants to stop playing must not get an error out of this."""
        try: return s.on() and s.make(game, kind, said, code) or None
        except Exception as e: s.log('LOGS not written:', type(e).__name__); return None
    def make(s, game, kind, said, code):
        import report; game = Path(game) if game and Path(game).is_file() else s.root / 'logs' / 'there is none.log'; kind = kind or report.how_it_ended(code or 1, game) or 'closed'; was = report.AROUND; tmp = s.folder / '.new'; tmp.mkdir(parents=True, exist_ok=True)
        try: report.AROUND = 7200; z = report.make(s.root, s.user, s.run, game, 'problem' if kind == 'closed' else kind, picture=False, code=code, out=tmp, name='it.zip')      # two hours of it instead of two minutes: "only two of five bots came" does not stand at the end
        finally: report.AROUND = was
        with zipfile.ZipFile(z) as q: got = {n: q.read(n).decode('utf-8', 'replace') for n in q.namelist()}
        z.unlink(); private = report.Private(s.root, s.user, list(got.values())); d = json.loads(got['report.json']); version = s.version(); d.update(kind=kind, version=version); note = clean(private, ' '.join(said.split())) or '' if said else ''; p = d['pc']; f = d['facts']
        t = [f'DAMASCUS_INF, one session. {WHAT[kind]}', '', f'  Version     {version} (build {d["build"]}, other parts {d["parts"]})', f'  When        {d["when"]}, {f.get("minutes", 0)} minutes', *([f'  It said     {note}'] if note else []), *([f'  Ended with  {d["exit"]}'] if d['exit'] else []),
             '  Where       ' + (', '.join(str(x) for x in (f.get('state'), f.get('mode') or f.get('searched'), f.get('map')) if x) or 'not known'), *([f'  Pictures    {f["pictures"]} a second, the worst second {f["worst"]}'] if 'pictures' in f else []),
             f'  PC          {p["windows"]}; {p["processor"]}; {p["memory_gb"]} GB, {p["memory_free_gb"]} free', *[f'  Card        {c["name"]}, driver {c["driver"]}' for c in p['cards']], '', '  game.log.txt, server.log.txt: chosen lines of the logs. start.log.txt: what damascus_inf.exe did. report.json: this page once more, for a program.', '',
             'Taken out: names of people, the PC and its folders, addresses, invitations, accounts, chat.',
             'It lies in the folder "logs" on this PC. If you were on a star or in a friend\'s game, a copy also goes to its owner, and to nobody else.', 'You do not want that? Make a file app\\user\\logs.txt with the word no in it: then nothing is kept here and nothing sent.', '']
        for n in ('game.log.txt', 'server.log.txt'): got[n] = '\n'.join(x for x in (clean(private, l) for l in got.get(n, '').splitlines()) if x is not None) + '\n'
        files = {'READ THIS FIRST.txt': '\r\n'.join(t), 'start.log.txt': starter(s.root / 'logs' / 'start.txt', private), 'game.log.txt': got['game.log.txt'], 'server.log.txt': got['server.log.txt'], 'report.json': json.dumps(d, indent=1)}
        name = f'session-{time.strftime("%Y%m%d-%H%M%S")}-{kind}.zip'; z = tmp / name
        for cut in (1, 3, 9):      # it has to go through the line: the logs get shorter from the front until it does
            with zipfile.ZipFile(z, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as q:
                for n, b in files.items(): i = zipfile.ZipInfo(n); i.compress_type = zipfile.ZIP_DEFLATED; q.writestr(i, b[-len(b) // cut:] if cut > 1 and n.endswith('.log.txt') else b)
            if z.stat().st_size <= BIGGEST: break
        else: z.unlink(); raise ValueError('too big')
        to = s.folder / name; os.replace(z, to); (s.folder / f'{name[:-4]}.txt').write_text('\r\n'.join(t), encoding='utf-8', newline=''); s.tidy(); s.log('LOGS', name, to.stat().st_size >> 10, 'KB')
        try: tmp.rmdir()
        except OSError: pass
        return to
    def version(s):
        try: return (s.root / 'version.txt').read_text(encoding='utf-8').strip()[:20]
        except OSError: return 'from the project'
    def tidy(s):
        """The newest ten, by the time in their name. Only files called as ours are ever taken away."""
        for f in sorted(p for p in s.folder.glob('session-*.zip') if NAME.fullmatch(p.name))[:-KEEP]:
            for x in (f, f.with_suffix('.txt')):
                try: x.unlink()
                except OSError: pass
    def hand_over(s, party, z):
        """Give it to whoever wants it. -> has it arrived anywhere?"""
        if not z or not s.on(): return False
        for w in WAYS:
            try:
                if w(s, party, z): s.log('LOGS handed over:', z.name); return True
            except Exception as e: s.log('LOGS not handed over:', type(e).__name__)
        return False
def by_party(box, party, z, wait=15):
    """To the host, while the line still stands: bridge.py sends it and says when the host has it."""
    if not party or getattr(party, 'state', '') != 'joined' or not party.child: return False
    party.tell('logs ' + z.name); e = time.time() + wait
    while time.time() < e and party.state == 'joined':
        if party.last.get('logs') == z.name: return True
        time.sleep(.1)
    return False
WAYS = [by_party]
class Mail:
    """Reports go to the star by themselves (the user, 30 Dec 2026: "it doesnt autosubmit on your end lol thats stupid"). report.py lays NAME.zip.wait beside a report that may go; here it is sent as soon as there is a line to a star, and the .wait taken away when the star has it. Only to a star: a friend who hosts for an evening is not the one who repairs things."""
    def __init__(s, box, party, folder): s.box, s.party, s.folder = box, party, Path(folder); s.next = {}; s.tries = {}; s.over = False; s.lock = threading.Lock()
    def start(s): threading.Thread(target=s.go, daemon=True).start(); return s
    def go(s):
        while not s.over: time.sleep(1); s.look()
    def look(s, wait=60):
        """-> how many have arrived."""
        n = 0
        with s.lock:
            for w in sorted(s.folder.glob('D1-REPORT-*.zip.wait')):
                z = w.with_suffix('')
                if not REPORT.fullmatch(z.name) or not z.is_file() or s.tries.get(z.name, 0) >= 4: w.unlink(missing_ok=True); continue      # a star from before this knows no reports and says nothing: four times are enough
                if not s.box.on() or getattr(s.party, 'state', '') != 'joined' or not s.party.last.get('star') or time.time() < s.next.get(z.name, 0): continue
                try: ok = by_party(s.box, s.party, z, wait)
                except Exception as e: s.box.log('REPORT not sent:', type(e).__name__); ok = False
                if ok: w.unlink(missing_ok=True); n += 1; s.box.log('REPORT sent to the star:', z.name)
                else: s.tries[z.name] = s.tries.get(z.name, 0) + 1; s.next[z.name] = time.time() + 120
        return n

PLAY = re.compile(r'play-[0-9a-f]{16}\.play\.gz'); PLAYS = 12      # a match for the bots to learn from (lessons.py Post): from D1_PLAYBOX on a member's PC to D1_PLAYIN on a star. PLAYS: from one member in an hour
# ---- in bridge.py. The folder is in D1_LOGBOX, which only main.py sets, and only when user/logs.txt does not say no
def send(frame, name):
    """The guest's side. frame(bytes): one piece to the host, in order."""
    if PLAY.fullmatch(name): return send_play(frame, name)
    d = os.environ.get('D1_LOGBOX'); mine = REPORT.fullmatch(name)
    if not d or not most(name): return
    b = ((Path(os.environ.get('D1_REPORTS') or Path(__file__).resolve().parents[1] / 'reports') if mine else Path(d)) / name).read_bytes()
    if not b.startswith(ZIP) or len(b) > most(name): return
    frame(b'\1' + struct.pack('>I', len(b)) + hashlib.sha256(b).digest() + name.encode())
    for i in range(0, len(b), PIECE): frame(b'\2' + b[i:i + PIECE]); mine and time.sleep(.05)      # a report with a picture may go in the middle of a match: slowly, so that the match has the line
def send_play(frame, name, rest=.2):
    """In pieces with a rest between them, about 120 KB a second: whoever begins the next match meanwhile must not notice."""
    d = os.environ.get('D1_PLAYBOX')
    if not d: return
    b = (Path(d) / name).read_bytes()
    if not b.startswith(b'\x1f\x8b') or len(b) > BIGGEST: return
    frame(b'\4' + struct.pack('>I', len(b)) + hashlib.sha256(b).digest() + name.encode())
    for i in range(0, len(b), PIECE): time.sleep(rest); frame(b'\5' + b[i:i + PIECE])
    frame(b'\6')      # and what has the star learnt about the maps from everybody's? One from before 2 Jan 2027 says nothing to that
class Inbox:
    """The host's side, one for all guests. What comes is checked for its size, its sum and its first bytes and laid down under a name made here; it is not unpacked and not opened."""
    def __init__(s): d = os.environ.get('D1_LOGBOX'); s.to = Path(d) / 'from-friends' if d else None; s.lock = threading.Lock(); s.open = {}; s.when = {}; s.many = []; d = os.environ.get('D1_PLAYIN'); s.play = Path(d) if d else None; s.plays = {}; s.hours = {}; s.worked = 0; s.told = {}
    def came(s, n, d, answer):
        """n: the guest's number, given out by us. answer(bytes): tells the guest that it is here."""
        if d and d[0] in (4, 5): return s.played(n, d, answer)
        if d == b'\6': return s.teach(n, answer)
        if s.to is None or not d: return
        with s.lock:
            if d[0] == 1:
                s.open.pop(n, None); now = time.time(); t = s.when[n] = [x for x in s.when.get(n, ()) if now - x < 3600]
                s.many = [x for x in s.many if now - x < 3600]
                if not 41 <= len(d) <= 120 or not 100 <= (size := struct.unpack('>I', d[1:5])[0]) <= most(d[37:].decode('ascii', 'ignore')) or len(t) >= HOURLY or len(s.many) >= ALL: return
                name = d[37:].decode('ascii', 'ignore')
                if most(name): t.append(now); s.many.append(now); s.open[n] = [size, d[5:37], name, bytearray()]
            elif d[0] == 2 and (o := s.open.get(n)):
                o[3].extend(d[1:])
                if len(o[3]) < o[0]: return
                del s.open[n]
                if len(o[3]) != o[0] or hashlib.sha256(o[3]).digest() != o[1] or not o[3].startswith(ZIP): return
                try: s.keep(n, o[2], bytes(o[3]))
                except OSError: return
                answer(b'\3' + o[2].encode())
    def played(s, n, d, answer):
        """A match for the bots to learn from. Only size, sum and first bytes are looked at here, for this thread carries a match; the rest is lessons.py settle()'s."""
        if s.play is None: return
        with s.lock:
            if d[0] == 4:
                s.plays.pop(n, None); now = time.time(); t = s.hours[n] = [x for x in s.hours.get(n, ()) if now - x < 3600]; name = d[37:].decode('ascii', 'ignore')
                if 41 < len(d) <= 120 and 100 <= (size := struct.unpack('>I', d[1:5])[0]) <= BIGGEST and len(t) < PLAYS and PLAY.fullmatch(name) and s.wanted(): t.append(now); s.plays[n] = [size, d[5:37], name, bytearray()]
                return
            if not (o := s.plays.get(n)): return
            o[3].extend(d[1:])
            if len(o[3]) < o[0]: return
            del s.plays[n]
            if len(o[3]) != o[0] or hashlib.sha256(o[3]).digest() != o[1] or not o[3].startswith(b'\x1f\x8b'): return
        try:
            s.play.mkdir(mode=0o700, parents=True, exist_ok=True)
            if len(list(s.play.glob('play-*'))) >= 60 or shutil.disk_usage(s.play).free < SPARE: return
            w = s.play / (o[2] + '.new'); w.write_bytes(o[3]); os.replace(w, s.play / o[2])      # no number and no name of whoever sent it
        except OSError: return
        answer(b'\3' + o[2].encode())
        if time.time() - s.worked > 600: s.worked = time.time(); threading.Thread(target=s.work, daemon=True).start()
    def teach(s, n, answer):
        """Where people fight and which ways they take on each map, out of everybody's matches (learnmap.py): places and counts, of nobody in particular. At most once a minute for each."""
        if s.play is None or not s.wanted() or time.time() - s.told.get(n, 0) < 60: return
        s.told[n] = time.time()
        try: b = zlib.compress((s.play.parent / 'control.json').read_bytes(), 9)
        except OSError: return
        if len(b) > MAPS: return
        answer(b'\7' + struct.pack('>I', len(b)) + hashlib.sha256(b).digest())
        for i in range(0, len(b), PIECE): answer(b'\x08' + b[i:i + PIECE])
    def wanted(s):
        try: import lessons; return lessons.collects()      # the star's own switch: mac/user/record-play.txt
        except (ImportError, OSError): return False
    def work(s):
        """Every word of what came is looked at apart from here, at the lowest priority."""
        import subprocess, sys; time.sleep(60)
        try: subprocess.Popen([*(() if os.name == 'nt' else ('/usr/bin/nice', '-n', '19')), sys.executable, str(Path(__file__).resolve().parent / 'lessons.py'), 'settle', str(s.play.parent)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=0x08000040 if os.name == 'nt' else 0)
        except OSError: pass
    def keep(s, n, name, b):
        s.to.mkdir(mode=0o700, parents=True, exist_ok=True)
        if shutil.disk_usage(s.to).free < SPARE: raise OSError('the disk is nearly full')
        (s.to / 'ABOUT THESE.txt').write_text('From friends who played in your party: what their game wrote, cleaned, as they left or it fell over.\r\nThey come from other PCs. To see one as text:  python app\\tools\\logbox.py look FILE.zip\r\n', encoding='utf-8', newline='')
        mine = REPORT.fullmatch(name); to = s.to / 'reports' if mine else s.to; to.mkdir(mode=0o700, exist_ok=True); most_n, store, each = (REPORTS, STORE_REPORTS, EACH_REPORTS) if mine else (FROM_FRIENDS, STORE, EACH)
        f = to / f'player{int(n)}-{name}'; w = f.with_suffix('.new'); w.write_bytes(b); os.replace(w, f)
        l = sorted((p for p in to.glob('player*-D1-REPORT-*.zip' if mine else 'player*-session-*.zip')), key=lambda p: p.stat().st_mtime, reverse=True); size = 0; of = {}
        for i, p in enumerate(l):
            who = p.name.partition('-')[0]; of[who] = of.get(who, 0) + 1; size += p.stat().st_size
            if i >= most_n or size > store or of[who] > each: p.unlink(missing_ok=True)
def arrived(d): return d[1:].decode('ascii', 'ignore')[:60] if d[:1] == b'\3' else ''      # the guest's side: which one the host has
MAPS = 256 << 10; COMING = {}
def taught(d):
    """The guest's side: what the star has learnt about the maps, in pieces. -> is this frame about that? Made anew from its numbers (learnmap.clean()), anything else is dropped; brain.py reads the file."""
    if d[:1] == b'\7' and len(d) == 37: n = struct.unpack('>I', d[1:5])[0]; COMING.clear(); n <= MAPS and COMING.update(size=n, sum=d[5:], b=bytearray()); return True
    if d[:1] != b'\x08': return d[:1] == b'\7'
    if not COMING: return True
    COMING['b'].extend(d[1:])
    if len(COMING['b']) < COMING['size']: return True
    b, size, sum_ = bytes(COMING['b']), COMING['size'], COMING['sum']; COMING.clear(); to = os.environ.get('D1_PLAYBOX')
    if len(b) != size or hashlib.sha256(b).digest() != sum_ or not to: return True
    try:
        import learnmap; z = zlib.decompressobj(); t = z.decompress(b, 4 << 20)
        if z.unconsumed_tail: return True
        o = learnmap.clean(json.loads(t)); f = Path(to).parent / 'star-control.json'; f.parent.mkdir(parents=True, exist_ok=True); w = f.with_suffix('.new'); w.write_text(json.dumps(o, separators=(',', ':')), encoding='utf-8'); os.replace(w, f)
    except (ImportError, OSError, ValueError, KeyError, TypeError, zlib.error, RecursionError): pass
    return True
def look(z):
    with zipfile.ZipFile(z) as q:
        for i in q.infolist()[:8]:
            print(f'---- {i.filename[:40]!r}, {i.file_size} bytes')
            with q.open(i) as h: print(''.join(c if c.isprintable() or c == '\n' else ' ' for c in h.read(4 << 20).decode('utf-8', 'replace')))
if __name__ == '__main__': look(sys.argv[2]) if sys.argv[1:2] == ['look'] and len(sys.argv) == 3 else sys.exit(__doc__)
