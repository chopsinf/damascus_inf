# SPDX-License-Identifier: GPL-2.0-or-later
"""logbox.py without a game: logboxtest.py. A made-up person with planted private things; none may be in a package. Then a real line between two bridges, and a guest who sends nonsense."""
import hashlib, io, json, os, re, shutil, struct, subprocess, sys, tempfile, threading, time, zipfile; from pathlib import Path
T = Path(tempfile.mkdtemp()); H = T / 'home' / 'Zorblatt'; H.mkdir(parents=True); os.environ.update(USERNAME='Zorblatt', USERPROFILE=str(H), COMPUTERNAME='QUUXTOWER', USERDOMAIN='QUUXTOWER', D1_NOBOX='1'); os.environ.pop('D1_LOGBOX', None)
W = Path(__file__).resolve().parent; sys.path.insert(0, str(W)); import ready, logbox
ready._CARDS.append(dict(error=0, cards=[dict(name='Test Card 9000', vulkan='1.3.250', driver='551.23', own=True, missing=[])])); BAD = []
def ok(what, x): x or BAD.append(what); print('ok  ' if x else 'BAD ', what)
def put(f, t): p = T / f; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(t if isinstance(t, bytes) else t.encode()); return p
CODE = '-'.join(('K7MQ2', 'XW4RT', '9HJPC', 'B3VND')); INV = 'D1J' + '-GIQDCMBOGAXDALRR' + 'FY2TMLRXHAZTCMRQ'; A = 363_000_000
root = T / 'app'; put('app/user/player.json', json.dumps(dict(name='Frobnicator', clan='Vexing Marmots', tag='VXM'))); put('app/user/friends.txt', '1\tWaldoGrault\t1\n'); put('app/user/who.txt', 'deadbeefdeadbeefdeadbeefdeadbeef 0123456789abcdef'); put('app/version.txt', '9.8.7'); put('app/tools/x.py', ''); put('app/run/x', '')
put('app/logs/start.txt', f'12:00:00 ---- start 1 Jan 2026 OLDONE\n12:00:01 STOP old\n13:00:00 ---- start 27 Dec 2026 release abc\n13:00:01 PROGRESS 5 x\n13:00:02 no link: C:\\Users\\someone\\Desk top\\x\n13:00:03 CREW wants 5 bots, 2 came\n13:00:04 PARTY joined 81.2.69.142:3074 {CODE} {INV}\n13:00:05 BRIDGE WaldoGrault is here, me Frobnicator on QUUXTOWER\n13:00:06 mail corge@example.org at abc.at.ply' + '.gg:2445\n13:00:07 token = hunter2hunter2\n')
def log(name, end): put(f'app/logs/{name}.server.log', f'   0.500 ready\n   5.000 MATCH: Clash (5) on The Timekeeper (9)\n   6.000 GAME: round for Frobnicator at 81.2.69.142, {INV}\n'); return put(f'app/logs/{name}.log', ''.join(f'{A + t * 1000:>9} [  777] {x}\r\n' for t, x in [(0, 'd1shim attached'), (1, 'D1BUILD 26.1227.1430 '), (400, 'NOW activity:in_world, 58 pictures a second, the worst second 31, wanted 60, memory 1500 MB'), (450, 'PARTY started with WaldoGrault'), *end]))
good = log('a', [(900, 'window closed by the user')]); bad = log('b', [(899, 'EXCEPTION 0xc0000005 at tiger_release_final.exe+0x112fb16 write 0xff0107'), (900, 'GPU')]); logs = T / 'logs'
b = logbox.Box(root, root / 'user', root / 'run', logs, lambda *a: SAID.append(' '.join(map(str, a)))); SAID = []; text = lambda z: '\n'.join(q.read(n).decode() + n for q in [zipfile.ZipFile(z)] for n in q.namelist())
z = b.write(good); t = text(z) if z else ''; ok('a closed game makes one: ' + (z.name if z else str(SAID)), z and '-closed' in z.name and z.stat().st_size < 99999)
ok('with the page beside it', z.with_suffix('.txt').exists() and '9.8.7' in t); ok('this start only, and the bots\' line', 'wants 5 bots' in t and 'OLDONE' not in t); ok('the whole match, not only its end', '58 pictures' in t and 'MATCH: Clash' in t)
z = b.write(bad, said='It said C:\\Users\\someone\\y is gone, Frobnicator'); t += text(z); ok('one that fell over', '-crash' in z.name); time.sleep(1.1); z = b.write(None, 'start', 'The files of the game are missing'); t += text(z); ok('one that never started', '-start' in z.name and 'files of the game are missing' in text(z))
SECRET = ['zorblatt', 'quuxtower', 'frobnicator', 'vexing', 'marmots', 'waldograult', 'deadbeef', '81.2.69', 'k7mq2', 'giqdcmbo', 'corge', '.at.ply', 'hunter2', 'desk top', str(T).lower()]; left = [x for x in SECRET if x in t.lower()]; ok(f'nothing private is left: {left}', not left)
for i in range(14): put(f'logs/session-2025010{i % 9 + 1}-1200{i:02}-closed.zip', b'PK\3\4'); put(f'logs/session-2025010{i % 9 + 1}-1200{i:02}-closed.txt', 'x')
put('logs/mine.zip', 'keep me'); b.tidy(); ok('ten are kept, and what is not ours', len(list(logs.glob('session-*.zip'))) == 10 == len(list(logs.glob('session-*.txt'))) and (logs / 'mine.zip').exists() and z.exists())
put('app/user/logs.txt', 'No\r\n'); n = len(list(logs.iterdir())); ok('"no" switches it off', b.write(good) is None and not b.hand_over(None, z) and len(list(logs.iterdir())) == n); (root / 'user/logs.txt').unlink(); ok('nobody to give it to', not b.hand_over(None, z))

# ---- what a guest may send
os.environ['D1_LOGBOX'] = str(T / 'hostlogs'); I = logbox.Inbox(); got = []; zb = z.read_bytes(); head = lambda b, name, h=None, n=None: b'\1' + struct.pack('>I', len(b) if n is None else n) + (h or hashlib.sha256(b).digest()) + name.encode(); have = lambda: sorted(p.name for p in (T / 'hostlogs' / 'from-friends').glob('*.zip')) if (T / 'hostlogs' / 'from-friends').exists() else []
def give(n, *d): [I.came(n, x, got.append) for x in d]
for i, d in enumerate([(b'',), (b'\1',), (b'\2' + zb,), (head(zb, '../../evil.zip'), b'\2' + zb), (head(zb, 'session-20260101-120000-crash.zip/../x'), b'\2' + zb), (head(zb, z.name, b'0' * 32), b'\2' + zb), (head(b'MZ' + zb, z.name), b'\2MZ' + zb), (head(zb, z.name, n=1 << 30), b'\2' + zb), (head(zb, z.name), b'\2' + zb + b'more'), (b'\1' + b'\xff' * 60, b'\2' + zb)]): give(40 + i, *d)
ok('nonsense leaves nothing', not have() and not got and not (T / 'evil.zip').exists()); [give(7, head(zb, z.name), b'\2' + zb[:50], b'\2' + zb[50:]) for _ in range(9)]; ok('a real one arrives, six an hour at most', have() == [f'player7-{z.name}'] and len(got) == 6 and logbox.arrived(got[0]) == z.name); shutil.rmtree(T / 'hostlogs')
I = logbox.Inbox(); logbox.HOURLY = 99; logbox.ALL = 40; give(8, head(zb, z.name), b'\2' + zb); names = [f'session-20260101-1200{i:02}-crash.zip' for i in range(60)]; [give(9, head(zb, n), b'\2' + zb) for n in names]; ok(f'one who sends without end keeps {logbox.EACH} and pushes out nobody else; {logbox.ALL} an hour together', len(have()) == logbox.EACH + 1 and f'player8-{z.name}' in have() and len(I.many) == logbox.ALL)
logbox.SPARE = 1 << 60; I = logbox.Inbox(); was = have(); give(10, head(zb, z.name), b'\2' + zb); ok('nothing is taken when the disk is nearly full', have() == was); shutil.rmtree(T / 'hostlogs')
S_ = 'D1S' + '-GIQDCMBOGAXDALRRFY2TMLRXHAZTCMRQ'; ok('a key to a star never stands in a package', 'GIQD' not in (logbox.clean(type('P', (), dict(clean=lambda s, t: t, finds=lambda s, t: False))(), f'x {S_} y') or ''))

# ---- over a real line. The hooks have to be in bridge.py
X = W.parent; src = (W / 'bridge.py').read_text(encoding='utf-8')
HOOKS = [('ROSTER, BYE, WHERE = 8, 9, 10 ', 'ROSTER, BYE, WHERE, LOGS = 8, 9, 10, 11; KEEP += (LOGS,); import logbox '),
         ("                elif PARTY and k == WHERE: s.where", "                elif PARTY and k == LOGS: s.logs and s.logs(d)\n                elif PARTY and k == WHERE: s.where"),
         ("        s.awake = awake; s.wire, s.box", "        s.logs = None; s.awake = awake; s.wire, s.box"),
         ("k.meets = meet if PARTY else None\n", "k.meets = meet if PARTY else None; k.logs = (lambda d: inbox.came(n, d, lambda b: k.frame(LOGS, 0, b))) if PARTY else None\n"),
         ("    left = {}; stun = Stun(u) if PARTY else None;", "    inbox = logbox.Inbox() if PARTY else None; left = {}; stun = Stun(u) if PARTY else None;"),
         ("        if x[0] == 'bye': k = link[0]; k and k.up and k.farewell(); os._exit(0)", "        if x[0] == 'bye': k = link[0]; k and k.up and k.farewell(); os._exit(0)\n        elif x[0] == 'logs' and len(x) == 2 and (k := link[0]) and k.up:\n            try: logbox.send(lambda b: k.frame(LOGS, 0, b), x[1])\n            except OSError: pass"),
         ("k.way = way(w); hole.link = link[0] = k;", "k.way = way(w); k.logs = lambda d: now.update(logs=logbox.arrived(d)); hole.link = link[0] = k;")]
B = W / 'bridge.py'
if 'logbox' not in src:
    print('    (the hooks are not in tools/bridge.py yet: tried in a copy)'); C = T / 'copy'; shutil.copytree(W, C / 'tools', ignore=shutil.ignore_patterns('kit', 'ui', 'zones', '__pycache__')); shutil.copytree(X / 'server', C / 'server', ignore=shutil.ignore_patterns('data', '__pycache__'))
    for a, c in HOOKS: ok(f'    place found: {a.strip()[:40]}', src.count(a) == 1); src = src.replace(a, c)
    B = C / 'tools' / 'bridge.py'; B.write_text(src, encoding='utf-8')
def bridge(*a, **e):
    p = subprocess.Popen([sys.executable, '-u', str(B), *a], env=dict({k: v for k, v in os.environ.items() if k[:3] != 'D1_'}, D1_REPORTS=str(T / 'app' / 'reports'), D1_PARTY='1', D1_CODE=CODE, D1_STUN='', D1_DIRECT='0', D1_FRIENDS=str(T / 'fr.txt'), **e), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8'); p.last = {}; p.out = []
    def read():
        for l in p.stdout: p.last.update(json.loads(l[1:])) if l[:1] == '@' else p.out.append(l)
    threading.Thread(target=read, daemon=True).start(); return p
def until(f, t=20):
    e = time.time() + t
    while not (x := f()) and time.time() < e: time.sleep(.1)
    return x
h = bridge('host', 'PORT=31977', 'MINE=26', 'THEIRS=27,28', D1_NET='91', D1_ME='26', D1_WHO='host', D1_LOGBOX=str(T / 'hostlogs')); g = None
try:
    ok('the host is up', until(lambda: h.last.get('port'))); port = h.last.get('port'); g = bridge('join', D1_NET='92', D1_ME='27', D1_WHO='guest', D1_AT=f'127.0.0.1:{port}', D1_LOGBOX=str(logs), D1_LAG='90,5,2'); ok('the guest is in', until(lambda: g.last.get('state') == 'joined'))
    class P: state, child, last = 'joined', g, g.last; tell = staticmethod(lambda x: (g.stdin.write(x + '\n'), g.stdin.flush()))
    fat = logs / 'session-20260101-120000-crash.zip'; fat.write_bytes(b'PK\3\4' + os.urandom(900_000)); s = time.time(); d = b.hand_over(P, fat); took = time.time() - s; f = T / 'hostlogs/from-friends' / f'player27-{fat.name}'; ok(f'900 KB cross the line with 180 ms there and back and 2 % loss in {took:.1f} s, whole', d and f.exists() and f.read_bytes() == fat.read_bytes())
    d = b.hand_over(P, z); ok('the real package too', d and (f.parent / f'player27-{z.name}').read_bytes() == z.read_bytes()); rep = T / 'app' / 'reports'; rep.mkdir(exist_ok=True); os.environ['D1_REPORTS'] = str(rep); r = rep / 'D1-REPORT-problem-1230-192618.zip'; r.write_bytes(b'PK\3\4' + os.urandom(1_500_000)); (rep / (r.name + '.wait')).write_text('')
    m = logbox.Mail(b, P, rep); ok('no report goes to somebody who is no star', m.look(5) == 0 and (rep / (r.name + '.wait')).exists()); g.last['star'] = {'name': 'x'}; s = time.time(); n = m.look(60); f = T / 'hostlogs/from-friends/reports' / f'player27-{r.name}'; ok(f'a report of 1.5 MB is at the star after {time.time() - s:.1f} s, whole, and asked for no longer', n == 1 and f.exists() and f.read_bytes() == r.read_bytes() and not (rep / (r.name + '.wait')).exists())
    ok('and the line still stands', g.last.get('state') == 'joined' and h.poll() is None and g.poll() is None)
finally:
    for p in (g, h): p and p.poll() is None and p.kill()
    for p in (g, h): p and p.wait(9)
if BAD and h.out + (g.out if g else []): print(''.join((h.out + (g.out if g else []))[-20:]))
shutil.rmtree(T, ignore_errors=True); print('logbox test:', 'pass' if not BAD else f'{len(BAD)} BAD'); sys.exit(bool(BAD))
