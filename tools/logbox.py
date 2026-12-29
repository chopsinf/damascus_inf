# SPDX-License-Identifier: GPL-2.0-or-later
"""The folder "logs" beside damascus_inf.exe: one small cleaned package for every time the game was closed, fell over or said something went wrong. Also how a guest's package gets to the host of their party.
main.py writes them (Box.write) and hands them over (Box.hand_over); bridge.py on the host's PC takes them in (Inbox). What goes in is chosen and cleaned by report.py, as for "Report a problem"; here a longer piece of the same logs is taken, and what the starter said.
    user/logs.txt with the word no:  nothing is written, nothing sent, nothing taken in.
There is no fixed place on the internet these go to. If there is one some day it is one more function in WAYS: it gets the box, the party and the file, and says whether it has arrived.
logbox.py look FILE.zip: what a package that came from a friend says; as text, nothing is unpacked to the disk or started."""
import hashlib, json, os, re, shutil, struct, sys, threading, time, zipfile; from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
KEEP, BIGGEST, PIECE = 10, 1 << 20, 24 << 10; FROM_FRIENDS, STORE, HOURLY, EACH, ALL, SPARE = 40, 20 << 20, 6, 8, 40, 1 << 30      # own packages kept; bytes of one; bytes of a frame; packages from friends kept, their bytes together, how many an hour from one of them; how many of one number are kept, so that nobody can push out what others sent; how many an hour from all (who comes in again may get another number); bytes of disk that stay free
NAME = re.compile(r'session-\d{8}-\d{6}-(?:closed|problem|crash|freeze|start)\.zip'); ZIP = b'PK\x03\x04'
MORE = [(re.compile(r'\bD1[JAS]\s*-\s*[A-Z2-7=]{4,}', re.I), '<address or code>'), (re.compile(r'\b(?:secret|token|password|authorization|bearer)\b\s*[=:]?\s*\S+', re.I), '<key>')]
WHAT = {'closed': 'The game was closed.', 'problem': 'The game said that something is wrong.', 'crash': 'The game stopped by itself.', 'freeze': 'The game stood still.', 'start': 'The game did not get going.'}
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
             'It lies in the folder "logs" on this PC. If you were in somebody\'s party, a copy also goes to that host, over the line of the party, and to nobody else.', 'You do not want that? Make a file app\\user\\logs.txt with the word no in it: then nothing is kept here and nothing sent.', '']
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

# ---- in bridge.py. The folder is in D1_LOGBOX, which only main.py sets, and only when user/logs.txt does not say no
def send(frame, name):
    """The guest's side. frame(bytes): one piece to the host, in order."""
    d = os.environ.get('D1_LOGBOX')
    if not d or not NAME.fullmatch(name): return
    b = (Path(d) / name).read_bytes()
    if not b.startswith(ZIP) or len(b) > BIGGEST: return
    frame(b'\1' + struct.pack('>I', len(b)) + hashlib.sha256(b).digest() + name.encode())
    for i in range(0, len(b), PIECE): frame(b'\2' + b[i:i + PIECE])
class Inbox:
    """The host's side, one for all guests. What comes is checked for its size, its sum and its first bytes and laid down under a name made here; it is not unpacked and not opened."""
    def __init__(s): d = os.environ.get('D1_LOGBOX'); s.to = Path(d) / 'from-friends' if d else None; s.lock = threading.Lock(); s.open = {}; s.when = {}; s.many = []
    def came(s, n, d, answer):
        """n: the guest's number, given out by us. answer(bytes): tells the guest that it is here."""
        if s.to is None or not d: return
        with s.lock:
            if d[0] == 1:
                s.open.pop(n, None); now = time.time(); t = s.when[n] = [x for x in s.when.get(n, ()) if now - x < 3600]
                s.many = [x for x in s.many if now - x < 3600]
                if not 41 <= len(d) <= 120 or not 100 <= (size := struct.unpack('>I', d[1:5])[0]) <= BIGGEST or len(t) >= HOURLY or len(s.many) >= ALL: return
                name = d[37:].decode('ascii', 'ignore')
                if NAME.fullmatch(name): t.append(now); s.many.append(now); s.open[n] = [size, d[5:37], name, bytearray()]
            elif d[0] == 2 and (o := s.open.get(n)):
                o[3].extend(d[1:])
                if len(o[3]) < o[0]: return
                del s.open[n]
                if len(o[3]) != o[0] or hashlib.sha256(o[3]).digest() != o[1] or not o[3].startswith(ZIP): return
                try: s.keep(n, o[2], bytes(o[3]))
                except OSError: return
                answer(b'\3' + o[2].encode())
    def keep(s, n, name, b):
        s.to.mkdir(mode=0o700, parents=True, exist_ok=True)
        if shutil.disk_usage(s.to).free < SPARE: raise OSError('the disk is nearly full')
        (s.to / 'ABOUT THESE.txt').write_text('From friends who played in your party: what their game wrote, cleaned, as they left or it fell over.\r\nThey come from other PCs. To see one as text:  python app\\tools\\logbox.py look FILE.zip\r\n', encoding='utf-8', newline='')
        f = s.to / f'player{int(n)}-{name}'; w = f.with_suffix('.new'); w.write_bytes(b); os.replace(w, f)
        l = sorted((p for p in s.to.glob('player*-session-*.zip')), key=lambda p: p.stat().st_mtime, reverse=True); size = 0; of = {}
        for i, p in enumerate(l):
            who = p.name.partition('-')[0]; of[who] = of.get(who, 0) + 1; size += p.stat().st_size
            if i >= FROM_FRIENDS or size > STORE or of[who] > EACH: p.unlink(missing_ok=True)
def arrived(d): return d[1:].decode('ascii', 'ignore')[:60] if d[:1] == b'\3' else ''      # the guest's side: which one the host has
def look(z):
    with zipfile.ZipFile(z) as q:
        for i in q.infolist()[:8]:
            print(f'---- {i.filename[:40]!r}, {i.file_size} bytes')
            with q.open(i) as h: print(''.join(c if c.isprintable() or c == '\n' else ' ' for c in h.read(4 << 20).decode('utf-8', 'replace')))
if __name__ == '__main__': look(sys.argv[2]) if sys.argv[1:2] == ['look'] and len(sys.argv) == 3 else sys.exit(__doc__)
