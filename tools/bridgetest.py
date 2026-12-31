"""The bridge without the game: two "PCs" on this one, each on a net of its own that nobody else uses (127.0.216.N to 127.0.253.N). Wrong code, all ports, both ways, a cut line, replays. bridgetest.py"""
import os; os.environ.setdefault('D1_FRIENDS', os.devnull + '-none/friends.txt')      # the real list stays as it is
import os, sys, time, socket, threading, subprocess; T = os.path.dirname(os.path.abspath(__file__)); B = os.path.join(T, 'bridge.py'); ok = True
def check(what, x):
    global ok; ok &= bool(x); print('  ' + ('ok  ' if x else 'FAIL'), what)
STARTED = []; import atexit; atexit.register(lambda: [p.kill() for p in STARTED])      # a test that broke off left its host running, and the next one found "all places taken" (30 Dec 2026)
def free(net):
    """Is nobody on this net? The numbers the test needs, on the ports it needs."""
    l = []
    try:
        for n in (61, 62, 63, 67, 68):
            for p in (8090, 3075): x = socket.socket(); l.append(x); x.bind((f'127.0.{net}.{n}', p))
        return True
    except OSError: return False
    finally: [x.close() for x in l]
def port():
    """One that is free for both kinds of packets."""
    while True:
        with socket.socket() as a, socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as b:
            a.bind(('127.0.0.1', 0)); n = a.getsockname()[1]
            try: b.bind(('127.0.0.1', n)); return str(n)
            except OSError: pass
import random; NETS = (str(n) for n in random.sample(range(216, 254), 38) if free(n)); X, Y = next(NETS), next(NETS); P, P2, P3 = port(), port(), port()      # chosen anew each time. 127.0.0.N is the running game's and 127.0.77.N crewtest.py's: with both tests at once the line was refused, and that stopped the publishing of 0.1.67 (31 Dec 2026)
def reach(dst, port, src, s=12):
    """A connection, as soon as somebody listens there."""
    e = time.time() + s
    while True:
        try: return socket.create_connection((dst, port), 3, (src, 0))
        except OSError:
            if time.time() > e: raise
            time.sleep(.1)
def start(net, *a): p = subprocess.Popen([sys.executable, '-u', B, *a], env=dict(os.environ, D1_NET=net), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True); STARTED.append(p); return p
def listen(p, l): threading.Thread(target=lambda: [l.append(x.strip()) for x in p.stdout], daemon=True).start()
def until(f, s=12):
    e = time.time() + s
    while time.time() < e:
        if f(): return True
        time.sleep(.05)
def echo(ip, port, tag):
    l = socket.socket(); l.bind((ip, port)); l.listen(16)
    def one(c, a):
        try:
            while d := c.recv(65536): c.sendall(tag + a[0].encode() + b'|' + d)
        except OSError: pass      # who only looked whether we are here
        c.close()
    def go():
        while True: threading.Thread(target=one, args=l.accept(), daemon=True).start()
    threading.Thread(target=go, daemon=True).start()
def ask(src, dst, port, d):
    try:
        c = reach(dst, port, src); c.settimeout(3); c.sendall(d); r = b''
        while len(r) < len(d) + 5 and (x := c.recv(65536)): r += x
        c.close(); return r
    except OSError as e: return repr(e).encode()
def broken():
    """The line between the two breaks three times and once goes dead without a word; one connection of the game runs on through all of it."""
    H, J = [], []; h = start(X, 'host', 'PORT=' + P2, 'MINE=63', 'THEIRS=68'); listen(h, H); until(lambda: [x for x in H if 'PC: ' in x]); code = next(x for x in H if 'PC: ' in x).split('PC: ')[1]; pairs = []; dead = [False]
    l = socket.socket(); l.bind(('127.0.0.1', int(P3))); l.listen(8)
    def pipe(a, b):
        try:
            while d := a.recv(65536):
                while dead[0] and (a, b) in pairs[:dead[0]]: time.sleep(.05)
                b.sendall(d)
        except OSError: pass
    def relay():
        while True:
            a, _ = l.accept(); b = socket.create_connection(('127.0.0.1', int(P2))); pairs.extend([(a, b), (b, a)]); [threading.Thread(target=pipe, args=x, daemon=True).start() for x in ((a, b), (b, a))]
    def cut(a):
        try: a.shutdown(socket.SHUT_RDWR)
        except OSError: pass
        a.close()
    threading.Thread(target=relay, daemon=True).start(); echo(f'127.0.{X}.63', 8090, b''); j = start(Y, 'join', '127.0.0.1', code, 'PORT=' + P3, 'MINE=68', 'THEIRS=63'); listen(j, J); until(lambda: any('player 63' in x for x in J))
    c = reach(f'127.0.{Y}.63', 8090, f'127.0.{Y}.68'); c.settimeout(12); got = bytearray(); sent = bytearray(); stop = [0]; last = [time.time(), 0]
    def talk():
        while not stop[0]: d = os.urandom(5000); sent.extend(d); c.sendall(d); time.sleep(.01)
    def hear():
        try:
            while d := c.recv(65536): got.extend(d); last[1] = max(last[1], time.time() - last[0]); last[0] = time.time()
        except OSError: pass
    [threading.Thread(target=f, daemon=True).start() for f in (talk, hear)]
    for _ in range(3): time.sleep(1.2); [cut(a) for x in pairs for a in x]; print('       cut, longest silence so far %.1f s' % last[1], flush=True)
    time.sleep(1.5); dead[0] = len(pairs); time.sleep(8); stop[0] = 1; time.sleep(1); clean = got.replace(f'127.1.{X}.68|'.encode(), b'')
    check(f'cut three times and dead once: {len(sent)} bytes sent, all back in order, longest silence {last[1]:.1f} s', until(lambda: got.replace(f'127.1.{X}.68|'.encode(), b'') == sent, 5) and last[1] < 8); check('it says so: ' + ' '.join(J[-1:]), sum('is back' in x for x in J) >= 4); '-v' in sys.argv and print('\n'.join(['HOST'] + H + ['JOIN'] + J)); j.kill(); h.kill()
if 'broken' in sys.argv: broken(); print('broken line test:', 'pass' if ok else 'FAIL', flush=True); os._exit(not ok)
H, J = [], []; h = start(X, 'host', 'PORT=' + P, 'MINE=61-62', 'THEIRS=67'); listen(h, H); until(lambda: [x for x in H if 'PC: ' in x]); code = next(x for x in H if 'PC: ' in x).split('PC: ')[1]
w = []; bad = start(Y, 'join', '127.0.0.1', 'AAAAA-BBBBB-CCCCC-DDDDD', 'PORT=' + P, 'MINE=67', 'THEIRS=61-62'); listen(bad, w); until(lambda: 'did not let us in' in ' '.join(w)); check('a wrong code stays out', 'did not let us in' in ' '.join(w)); bad.kill()
j = start(Y, 'join', '127.0.0.1', code, 'PORT=' + P, 'MINE=67', 'THEIRS=61-62'); listen(j, J); check('the right one gets in', until(lambda: any('connected' in x for x in J))); time.sleep(.5)
[echo(*x) for x in ((f'127.0.{X}.61', 8090, b'A'), (f'127.0.{X}.61', 3075, b'A'), (f'127.0.{Y}.67', 8090, b'B'), (f'127.0.{Y}.67', 3075, b'B'))]; check('each hears which copies run over there', until(lambda: any('player 61' in x for x in J) and any('player 67' in x for x in H)))
r = ask(f'127.0.{Y}.67', f'127.0.{Y}.61', 8090, b'hello'); check('their server asks ours, and we see its own number ' + repr(r[:30]), r == f'A127.1.{X}.67|hello'.encode())
r = ask(f'127.0.{X}.61', f'127.0.{X}.67', 3075, b'hey'); check('ours asks theirs ' + repr(r[:30]), r == f'B127.1.{Y}.61|hey'.encode())
big = os.urandom(3_000_000); c = reach(f'127.0.{Y}.61', 8090, f'127.0.{Y}.67'); got = bytearray(); c.settimeout(6); threading.Thread(target=lambda: c.sendall(big), daemon=True).start()
try:
    while len(got) < len(big): got += c.recv(1 << 16)
except OSError: pass
check(f'three million bytes there and back', len(got) >= len(big)); c.close()
check('nothing stands in for a copy that does not run', not any('player 62' in x for x in J))
a = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); a.bind((f'127.0.{X}.61', 1200)); a.settimeout(2); b = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); b.bind((f'127.0.{Y}.67', 1200)); b.settimeout(2); L = []; n = 400
for i in range(n):
    t = time.time(); a.sendto(b'%d ' % i + bytes(1100), (f'127.0.{X}.67', 1200))
    try: d, f = b.recvfrom(4096); b.sendto(d, (f'127.0.{Y}.61', 1200)); d2, f2 = a.recvfrom(4096); L.append(time.time() - t); same = f == (f'127.0.{Y}.61', 1200) and f2 == (f'127.0.{X}.67', 1200) and d2.startswith(b'%d ' % i)
    except OSError: same = False
    if not same: break
L.sort(); check(f'{len(L)} of {n} match packets there and back from the right address, middle {1000 * L[len(L) // 2] if L else 0:.2f} ms, slowest {1000 * L[-1] if L else 0:.1f} ms', len(L) == n and same)
time.sleep(3); check('over UDP: ' + ' '.join(J[-1:]), any('direct (UDP)' in x for x in J))
j.kill(); check('the host notices when they leave', until(lambda: any('gone' in x for x in H), 30)); j = start(Y, 'join', '127.0.0.1', code, 'PORT=' + P, 'MINE=67', 'THEIRS=61-62'); J.clear(); b.close(); listen(j, J); until(lambda: any('player 61' in x for x in J))
r = ask(f'127.0.{Y}.67', f'127.0.{Y}.61', 8090, b'again'); check('and they can come back with the same code', r == f'A127.1.{X}.67|again'.encode())
j.kill(); h.kill(); print('bridge test:', 'pass' if ok else 'FAIL')
