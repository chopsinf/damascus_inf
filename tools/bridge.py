# SPDX-License-Identifier: GPL-2.0-or-later
"""Two PCs, one match. The game and its servers only ever talk to 127.0.0.N; this carries exactly their three ports to the other PC and back, encrypted, over one TCP and one UDP port.
On the PC that hosts:   bridge.py host [PORT=31200] [MINE=1-6] [THEIRS=7-11,26-31] [ALSO=24454: a second UDP port, for a tunnel program on this PC]      prints the code the others need
On every other PC:      bridge.py join ADDRESS CODE [PORT=31200]      the host gives out the player numbers (MINE and THEIRS only count with a host from before 25 Dec 2026)
Several guests: every guest has a line to the host only. The host's PC stands in for all of them on 127.0.0.N, so what one guest sends another goes in at one line and out at the next.
Bots: the hosting PC's own. A host without a game (D1_NO_GAME) lets one guest bring them: that guest's line then carries their numbers as well (Link.lend, choose()); an older guest never offers any and needs to know nothing of it.
D1_CODE: the code; D1_CODE2: a second one that is good as well (the user's own laptop). D1_WHO: who this guest is, so the same PC gets the same number again; D1_WANT: the number it would like.
Here every number of the other PC gets its 127.0.0.N; whatever arrives there comes out on the other PC from the same address, so neither game notices. Nothing else can be reached through it.
Only the hosting PC has to be reachable (its PORT, TCP and UDP). Without the code nobody gets in: both sides prove it before anything is carried. With it one gets at the three ports of the players' numbers and at nothing else on this PC, and the servers see by the address (FAR) that somebody of another PC asks: they give away much less then (server/near.py, server/bap.py).
A star (tools/starkeys.py): a host that is always on. Besides the code of the evening every key of D1_STARKEYS=FOLDER opens it, each for one person, who is known by it: what they say about themselves does not count, their number stays theirs, and a key taken back ends their line. Fireteams: tools/fireteams.py.
Everything in one line for a friend:   bridge.py invite ADDRESS   (the code out of D1_CODE); tools/kit/play.py reads it.
Does the connection break, both sides keep what has not arrived, the other PC dials again and everything goes on where it was, up to PATIENCE seconds later; the games only see a hitch.
 Is UDP blocked, the match goes over TCP (slower). Is TCP blocked, or is there a tunnel for UDP only, everything goes over UDP (Pipe)."""
import os, sys, re, time, socket, struct, threading, secrets, collections, hashlib, json, base64, queue, zlib, ipaddress
sys.path += [os.path.join(os.path.dirname(os.path.abspath(__file__)), *x) for x in (('..', 'server'), ())]; from aes import ChaCha20Poly1305, InvalidTag, hkdf
GAME, TCP = 1200, (3075, 8090); NET = os.environ.get('D1_NET', '0'); ADDR = lambda n: f'127.0.{NET}.{n}'; FAR = lambda n: f'127.1.{NET}.{n}'      # D1_NET: a second "PC" on this one, for tests. FAR: who calls a server here from another PC, so that the server can tell them from the game beside it
OPEN, DATA, CLOSE, PING, PONG, MATCH, AWAKE = range(1, 8); KEEP = (OPEN, DATA, CLOSE, AWAKE); PATIENCE, QUIET = float(os.environ.get('D1_PATIENCE', 18)), 4; LETTERS = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'; ODD = (struct.error, IndexError, ValueError)      # what words from another PC that make no sense lead to
SPEAKS = 1      # what both sides must agree on. One more whenever an older kit could no longer play along: then it is told so instead of failing somewhere later
LAG = [float(x) for x in os.environ.get('D1_LAG', '0,0,0').split(',')]      # tests only: milliseconds one way, jitter, percent lost
DARK = os.environ.get('D1_DARK'); dark = lambda: bool(DARK) and os.path.exists(DARK)      # tests only: while this file is there nothing goes in or out
class Slow:
    """Things that happen a little later, in time order."""
    def __init__(s): import queue; s.q = queue.PriorityQueue(); s.n = 0; threading.Thread(target=s.go, daemon=True).start()
    def put(s, wait, f): s.n += 1; s.q.put((time.time() + wait, s.n, f))
    def go(s):
        while True:
            t, _, f = s.q.get(); time.sleep(max(0, t - time.time()))
            try: f()
            except OSError: pass
SLOW = Slow() if any(LAG) else None
MARK, SYN, BITS, ACK, FIN, PIECE = b'd1P1', 0, 1, 2, 3, 1100      # Pipe's packets
class Pipe:
    """What a TCP connection does, over UDP: everything arrives once and in order. For tunnels that carry only UDP (free ones), and wherever TCP does not get through. It has the few functions of a socket that Wire uses;
    secrecy is Wire's business, as with TCP. post(bytes) puts one packet on the line."""
    def __init__(s, cid, post, peer, family):
        s.cid, s.post, s.peer, s.family = cid, post, peer, family; s.c = threading.Condition(); s.over = False; s.wait = None; s.heard = time.monotonic(); s.greeted = False
        s.q, s.fly, s.seq, s.want, s.early, s.inn = collections.deque(), collections.OrderedDict(), 0, 0, {}, bytearray(); s.room, s.trip, s.vary, s.cut = 32.0, .15, .05, 0; threading.Thread(target=s.tick, daemon=True).start()
    def out(s, kind, n=0, d=b''):
        b = MARK + s.cid + struct.pack('>BI', kind, n) + d
        def go():
            try: s.post(b)
            except OSError: pass
        if not SLOW: go()
        elif secrets.randbelow(10000) >= LAG[2] * 100: SLOW.put((LAG[0] + secrets.randbelow(1000) / 1000 * LAG[1]) / 1000, go)
    def fill(s):      # with the lock held
        now = time.monotonic()
        while s.q and len(s.fly) < s.room: n = s.seq; s.seq += 1; d = s.q.popleft(); s.fly[n] = [d, now, 1, now]; s.out(BITS, n, d)
    def sendall(s, b):
        with s.c:
            for i in range(0, len(b), PIECE):
                while len(s.q) > 1500 and not s.over: s.c.wait(1)
                if s.over: raise ConnectionError('closed')
                s.q.append(bytes(b[i:i + PIECE]))
            s.fill()
    def recv(s, n):
        end = s.wait and time.time() + s.wait
        with s.c:
            while not s.inn and not s.over:
                if end and time.time() > end: raise TimeoutError('nothing came')
                s.c.wait(.5)
            d = bytes(s.inn[:n]); del s.inn[:n]; return d
    def came(s, kind, n, d):
        """Anybody can send this, without the code: nothing in here may break or grow without end."""
        if kind == ACK and len(d) < 8 or len(d) > PIECE: return
        with s.c:
            s.heard = now = time.monotonic(); s.greeted = True
            if kind == SYN: s.out(ACK, s.want, bytes(8))
            elif kind == FIN: s.over = True
            elif kind == BITS:
                if len(s.inn) > 4 << 20: return                                                  # nobody reads it that fast: no receipt, it comes again
                if n >= s.want and n < s.want + 1000: s.early[n] = d
                while s.want in s.early: s.inn += s.early.pop(s.want); s.want += 1
                s.out(ACK, s.want, struct.pack('>Q', sum(1 << i for i in range(64) if s.want + 1 + i in s.early)))
            elif kind == ACK:
                more = struct.unpack('>Q', d[:8])[0]; done = [k for k in s.fly if k < n or k > n and k - n <= 64 and more >> k - n - 1 & 1]
                for k in done:
                    x = s.fly.pop(k); s.room = min(400, s.room + 1 / s.room)
                    if x[2] == 1: g = now - x[3]; s.vary += (abs(g - s.trip) - s.vary) / 4; s.trip += (g - s.trip) / 8
                top = max(done, default=-1)
                for k, x in s.fly.items():                                                       # later ones are there and this one is not: lost
                    if k + 3 <= top and now - x[1] > s.trip: s.again(k, x, now)
                s.fill()
            s.c.notify_all()
    def again(s, k, x, now):
        x[1] = now; x[2] += 1; s.out(BITS, k, x[0])
        if now - s.cut > s.trip: s.cut = now; s.room = max(8, s.room * .7)
    def tick(s):
        while not s.over:
            time.sleep(.01 if s.fly else .05)      # nothing under way: 256 strangers' pipes must not keep the processor busy
            with s.c:
                now = time.monotonic(); late = s.trip + 4 * s.vary + .03
                for k, x in list(s.fly.items()):
                    if now - x[1] > min(2, late * x[2]): s.again(k, x, now)
                if s.fly and now - s.heard > 12: s.over = True; s.c.notify_all()
    def settimeout(s, x): s.wait = x
    def setsockopt(s, *a): pass
    def getpeername(s): return s.peer
    def shutdown(s, how=0): s.close()
    def drop(s):
        """Gone without a word: whoever only knocked, perhaps in somebody else's name, gets no answer."""
        with s.c: s.over = True; s.c.notify_all()
    def close(s):
        if s.over: return
        for _ in range(3): s.out(FIN)
        with s.c: s.over = True; s.c.notify_all()
def pipe_to(where, port, wait=6):
    """A Pipe to a host that is only reached over UDP."""
    e = None; end = time.time() + wait; l = []
    for fam, _, _, _, at in {x[0]: x for x in reversed(socket.getaddrinfo(where, port, type=socket.SOCK_DGRAM))}.values():
        u = socket.socket(fam, socket.SOCK_DGRAM); u.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1 << 20); u.connect(at); p = Pipe(secrets.token_bytes(8), u.send, at, fam); l.append((p, u))
        def read(u=u, p=p):
            while not p.over:
                try: d = u.recv(4096)
                except ConnectionResetError: continue
                except OSError: break
                if d[:12] == MARK + p.cid and len(d) >= 17: p.came(*struct.unpack('>BI', d[12:17]), d[17:])
            time.sleep(.3); u.close()
        try: u.send(MARK + p.cid + struct.pack('>BI', SYN, 0))                                    # opens the port here, so that reading works
        except OSError: pass
        threading.Thread(target=read, daemon=True).start()
    while time.time() < end:
        for p, u in l:
            if p.greeted and not p.over: [q.close() for q, _ in l if q is not p]; return p
        [p.out(SYN) for p, _ in l]; time.sleep(.2)
    [p.close() for p, _ in l]; raise TimeoutError('no answer over UDP')
HOW = ['']
def dial(where, port):
    """TCP and UDP at once: TCP when it answers, UDP where it does not. What worked is tried alone the next time the line breaks."""
    got = {}; done = threading.Event()
    def one(k, f):
        try: x = f()
        except OSError as e: got[k] = e
        else:
            if done.is_set(): x.close()
            else: got[k] = x
    F = dict(tcp=lambda: socket.create_connection((where, port), 6), udp=lambda: pipe_to(where, port)); F = {k: f for k, f in F.items() if HOW[0] in ('', k) and os.environ.get('D1_VIA', k) == k}
    for k, f in F.items(): threading.Thread(target=one, args=(k, f), daemon=True).start()
    t = time.time(); good = lambda k: k in got and not isinstance(got[k], Exception)
    while time.time() - t < 7:
        if good('tcp') or good('udp') and ('tcp' in got or 'tcp' not in F or time.time() - t > 1.2): break
        if len(got) == len(F): break
        time.sleep(.02)
    k = 'tcp' if good('tcp') else 'udp' if good('udp') else ''; done.set()
    [x.close() for j, x in list(got.items()) if j != k and not isinstance(x, Exception)]
    if not k: raise next((x for x in got.values() if not isinstance(x, TimeoutError)), TimeoutError('no answer'))      # the one that says most
    HOW[0] or k == 'tcp' or say('TCP does not get through, everything goes over UDP'); HOW[0] = k; return got[k]
PARTY = os.environ.get('D1_PARTY') == '1'      # started by tools/party.py beside a running game: numbers are bound only while somebody has them, orders come in at stdin, and every line with an @ is news for it
DIRECT = os.environ.get('D1_DIRECT', '1') == '1'      # the host's word: may friends be told where this PC is, for a shorter line? With a tunnel that stays hidden unless the person wants it (tools/party.py)
if PARTY: SPEAKS = 4; SKILL = 3; ROSTER, BYE, WHERE, LOGS, CARRY, TEAM = 8, 9, 10, 11, 12, 13; KEEP += (LOGS, CARRY, TEAM); import logbox, starkeys, fireteams, botnames      # 4: what somebody is called on a star is the star's word, and every PC keeps to it (31 Dec 2026). The host may have any number; a kit from before waits for number 1 for ever, so it is told instead
import patient, numbering; HELPERS = numbering.BOTS; NOGAME = PARTY and os.environ.get('D1_NO_GAME') == '1'      # the numbers of bots. NOGAME: this host is a computer without the game (mac/host.py), so one of the guests may bring the party's bots
OWN_BOTS = lambda: bool(os.environ.get('D1_OWN_BOTS'))      # .. unless it has some itself (mac/crew_mac.py)
def tell(**k): print('@' + json.dumps(k), flush=True)
def say(*a): print(time.strftime('%H:%M:%S'), *a, flush=True)
def numbers(x): return tuple(n for y in x.split(',') for a, _, b in [y.partition('-')] for n in range(int(a), int(b or a) + 1))
def prove(n=300):
    """Before anything is carried: the quick cipher against the one worked out by hand, over a few hundred packets of every size, made, opened and refused when changed. If one differs the line goes by hand, slower, and the log says so."""
    global ChaCha20Poly1305
    import aes; quick, hand = ChaCha20Poly1305, aes.ByHand; what = getattr(aes, 'WITH', 'Windows'); t = time.perf_counter()
    if quick is hand: return say('CIPHER of the line: ChaCha20 BY HAND, slow: there is no quick one on this computer') or False
    try:
        for i in range(n):
            if i % 25 == 0: k = os.urandom(32); q, h = quick(k), hand(k)
            c, d, e = os.urandom(12), os.urandom(i if i < 70 else 70 + secrets.randbelow(1400)), os.urandom(16 if i % 3 else i % 17); x = q.encrypt(c, d, e)
            if x != h.encrypt(c, d, e) or q.decrypt(c, x, e) != d: raise ValueError(f'{len(d)} bytes come out differently')
            if i % 5 == 0:
                try: q.decrypt(c, x[:-1] + bytes((x[-1] ^ 1,)), e)
                except InvalidTag: pass
                else: raise ValueError('a changed packet is taken')
    except Exception as e: ChaCha20Poly1305 = hand; return say(f'CIPHER of the line: the quick one ({what}) IS WRONG, {type(e).__name__} {e}: ChaCha20 by hand instead, slow') or False
    say(f'CIPHER of the line: {what}, {n} packets the same as by hand ({(time.perf_counter() - t) * 1000:.0f} ms)'); return True
def keys(code, salt): k = hkdf(re.sub('[^A-Z2-9]', '', code.upper()).encode(), 128, salt, b'd1-xb1 bridge 2'); return [ChaCha20Poly1305(k[i:i + 32]) for i in (0, 32, 64, 96)]
class Wire:
    """One TCP connection to the other PC with keys of its own. first: we called."""
    until = 0      # by then the other side has to have shown that it knows the code; a letter every few seconds must not keep a place for ever
    def __init__(s, c, code, first, wait=20):      # wait: seconds it may take. code: the host may know several, the first word tells which
        s.c, s.sent, s.got = c, 0, 0; c.settimeout(min(8, wait)); s.until = time.time() + wait; mine = secrets.token_bytes(16); first and c.sendall(mine); other = s.exactly(16); first or c.sendall(mine); salt = mine + other if first else other + mine; s.first = first; s.id = salt[:4] + salt[16:20]; s.salt, s.codes, s.which = salt, [code] if isinstance(code, str) else list(code), 0; (first or len(s.codes) == 1) and s.use(keys(s.codes[0], salt)); c.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    def use(s, k): s.tx, s.rx, s.utx, s.urx = (k[0], k[1], k[2], k[3]) if s.first else (k[1], k[0], k[3], k[2])
    def exactly(s, n):
        b = b''
        while len(b) < n:
            x = s.c.recv(n - len(b))
            if not x: raise ConnectionError('closed')
            b += x
            if s.until and time.time() > s.until: raise TimeoutError('too slow')
        return b
    def send(s, b):
        if dark(): return
        s.sent += 1; x = s.tx.encrypt(struct.pack('>4xQ', s.sent), b, None); x = struct.pack('>I', len(x)) + x; SLOW.put(LAG[0] / 1000, lambda: s.c.sendall(x)) if SLOW and not isinstance(s.c, Pipe) else s.c.sendall(x)
    def read(s):
        n = struct.unpack('>I', s.exactly(4))[0]
        if not 17 <= n <= 70000: raise ConnectionError('strange length')
        x = s.exactly(n)
        while dark(): time.sleep(.05)
        s.got += 1
        for i, k in enumerate(s.codes) if s.got == 1 else ():
            s.use(keys(k, s.salt))
            try: x = s.rx.decrypt(struct.pack('>4xQ', 1), x, None); s.until = 0; s.which = i; return x
            except InvalidTag: pass
        if s.got == 1: raise InvalidTag      # none of them
        return s.rx.decrypt(struct.pack('>4xQ', s.got), x, None)
    def close(s):
        for f in (lambda: s.c.shutdown(socket.SHUT_RDWR), s.c.close):
            try: f()
            except OSError: pass
class Link:
    """What the two PCs carry for each other. It outlives its wire: frames that matter are numbered and kept until the other side has them. name: 16 bytes the calling PC makes up."""
    def __init__(s, wire, first, mine, theirs, udp, peer, name, awake=None):
        s.name, s.mine, s.theirs, s.udp, s.peer = name, mine, theirs, udp, peer; s.up = True; s.lock = threading.Lock(); s.hand = threading.Lock(); s.streams = {}; s.next = 1 if first else 2; s.first = first; s.local = {}; s.open = {}; s.shut = []; s.count = collections.Counter()
        s.gate = threading.RLock(); s.there, s.taken, s.roster, s.bye, s.person, s.wish = set(), set(), {}, False, '', ''; s.way, s.trips, s.before, s.where, s.meets, s.quiet = '', collections.deque(maxlen=5), None, None, None, QUIET
        s.sends = {}; s.logs = s.carry = s.offer = s.carrier = s.team = s.star = s.key = s.client = None; s.all = theirs if first else mine; s.lent = (); s.awake = awake; s.wire, s.box, s.size, s.out, s.inn, s.heard = None, collections.deque(), 0, 0, 0, time.monotonic(); s.redial = None; s.attach(wire, 0)
    def halt(s):
        """Nothing more over this wire. Gives the number of the last frame that arrived."""
        w = s.wire; w and w.close()
        with s.lock: s.wire = None
        with s.hand: return s.inn
    def attach(s, wire, has):
        """Go on over a new wire: first everything the other side has not got."""
        wire.c.settimeout(10)                                                                    # who calls again and then does not read must not hold up the others
        with s.lock:
            s.drop(has)
            if PARTY and s.wire is None and hasattr(s, 'id'): s.before = s.id, s.urx, s.seen, time.time() + 3      # match packets that are still under way on the old line are good for three seconds more
            s.id, s.utx, s.urx, s.usent, s.top, s.seen, s.udp_ok, s.trip = wire.id, wire.utx, wire.urx, 0, 0, set(), time.time() if PARTY and isinstance(wire.c, Pipe) else 0, 0; s.trips.clear()      # a Pipe is there: UDP gets through
            try: [wire.send(b) for _, b in s.box]
            except OSError: pass
            wire.c.settimeout(None); s.wire, s.heard = wire, time.monotonic()
    def drop(s, n):
        while s.box and s.box[0][0] <= n: s.size -= len(s.box.popleft()[1])
    def frame(s, kind, stream=0, data=b''):
        with s.lock:
            if not s.up: raise OSError('link closed')
            n = 0
            if kind in KEEP: s.out += 1; n = s.out
            b = struct.pack('>BIQ', kind, stream, n) + data
            if n: s.box.append((n, b)); s.size += len(b)
            if s.size > 64 << 20: s.up = False; s.wire and s.wire.close(); raise OSError('the other side takes nothing')
            try: s.wire and s.wire.send(b)
            except OSError: pass                                                                 # the reader sees it too, and what matters is in the box
    def acked(s, d):
        n = struct.unpack('>Q', d[:8])[0]
        with s.lock: s.drop(n)
    # ---- the match (UDP) ----
    def datagram(s, body):
        if dark(): return
        with s.lock: s.usent += 1; n = s.usent
        h = s.id + struct.pack('>Q', n); d = h + s.utx.encrypt(b'\1\0\0\0' + h[8:], body, h)
        if not SLOW: s.udp.sendto(d, s.peer)
        elif secrets.randbelow(10000) >= LAG[2] * 100: SLOW.put((LAG[0] + secrets.randbelow(1000) / 1000 * LAG[1]) / 1000, lambda: s.udp.sendto(d, s.peer))
    def arrived(s, d, a, by=None):
        if len(d) < 32 or dark(): return
        if d[:8] != s.id:
            if (o := s.before) and d[:8] == o[0] and time.time() < o[3] and (n := struct.unpack('>Q', d[8:16])[0]) not in o[2]:
                try: b = o[1].decrypt(b'\1\0\0\0' + d[8:16], d[16:], d[:16])
                except InvalidTag: return
                o[2].add(n)
                if len(b) >= 9 and b[0] < 0xfe: s.deliver(b)
            return
        n = struct.unpack('>Q', d[8:16])[0]
        if n in s.seen or n < s.top - 2000: return
        try: b = s.urx.decrypt(b'\1\0\0\0' + d[8:16], d[16:], d[:16])
        except InvalidTag: return
        s.seen.add(n); s.top = max(s.top, n); s.peer = a; s.udp = by or s.udp; s.udp_ok = time.time()
        if len(s.seen) > 6000: s.seen = {x for x in s.seen if x > s.top - 2000}
        if len(b) < 9: return                                                                     # an odd one ended the thread that reads for everybody
        if b[:1] == b'\xfe': s.trip = time.time() - struct.unpack('>d', b[1:9])[0]; s.trips.append(s.trip)
        elif b[:1] == b'\xff': s.datagram(b'\xfe' + b[1:9])
        else: s.deliver(b)
    def deliver(s, b):
        src, dst = b[:2] if len(b) > 1 else (0, 0)
        if src in s.theirs and dst in s.mine and (u := s.local.get(src)):
            s.count['match in'] += 1
            try: u.sendto(b[2:], (ADDR(dst), GAME))
            except OSError: pass
    def match(s, n, u):
        while s.up:
            try: d, a = u.recvfrom(4096)
            except ConnectionResetError: continue                                                # Windows says so when nobody listens yet
            except OSError: return
            src = int(a[0].rsplit('.', 1)[1])
            if src not in s.mine or a[1] != GAME: s.count['not ours'] += 1; continue
            s.count['match out'] += 1; s.sends[src] = time.time(); b = bytes((src, n)) + d
            try: s.datagram(b) if time.time() - s.udp_ok < 5 else s.frame(MATCH, 0, b)
            except OSError: pass
    # ---- the servers (TCP) ----
    def listen(s, n, port, l):
        while s.up:
            try: c, a = l.accept()
            except OSError:
                if not s.up or l.fileno() < 0: return
                time.sleep(.05); continue      # one caller who was gone again: the door stays open
            if not a: c.close(); continue      # on a Mac a caller who has hung up already comes without an address
            src = int(a[0].rsplit('.', 1)[1]); src = src if src in s.mine else s.mine[0]
            with s.lock: i = s.next; s.next += 2
            q = s.streams[i] = Words()
            try: s.frame(OPEN, i, struct.pack('>BBH', src, n, port))
            except OSError: return
            threading.Thread(target=s.write, args=(i, c, q), daemon=True).start(); threading.Thread(target=s.pump, args=(i, c), daemon=True).start()
    def pump(s, i, c):
        try:
            while d := c.recv(32768): s.frame(DATA, i, d)
        except OSError: pass
        if q := s.streams.pop(i, None):
            q.put(None)
            try: s.frame(CLOSE, i)
            except OSError: pass
        c.close()
    def write(s, i, c, q):
        """What arrives for one connection. In a thread of its own: one that does not read held up everything else of that PC, the signs of life too."""
        q.c = c
        while (d := q.take()) is not None:
            try: c.sendall(d)
            except OSError: break
        s.streams.pop(i, None)
        try: c.shutdown(socket.SHUT_RDWR)
        except OSError: pass
    def reach(s, i, src, dst, port, q):
        """The other PC wants one of our servers. Its words wait in q until we are through, in their order."""
        try: c = socket.create_connection((ADDR(dst), port), 2, (FAR(src), 0)); c.settimeout(None); c.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except OSError:
            s.streams.pop(i, None)
            try: s.frame(CLOSE, i)
            except OSError: pass
            return
        threading.Thread(target=s.pump, args=(i, c), daemon=True).start(); s.write(i, c, q)
    def doors(s, awake):
        """Only copies that run over there answer here: asking one that does not costs two seconds on Windows."""
        if PARTY: return s.gates(awake)
        for n in s.theirs:
            if n in awake and n not in s.open:
                s.open[n] = []
                for p in TCP:
                    l = socket.socket(); l.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                    try: l.bind((ADDR(n), p)); l.listen(64)
                    except OSError as e: say(f'number {n} is taken on this PC ({e}): a copy of the game with that number is running here, close it'); continue
                    s.open[n].append(l); s.shut.append(l); threading.Thread(target=s.listen, args=(n, p, l), daemon=True).start()
                say(f'player {n} is there')
            elif n not in awake and n in s.open:
                for l in s.open.pop(n): l.close()
                say(f'player {n} has left')
    def gates(s, awake):
        """With a party the match's port, too, is held only for those who are there: a guest's PC may still have test players of its own on these numbers. What is taken is tried again every second."""
        with s.gate:
            s.there = awake
            for n in s.theirs if s.up else ():
                if n in awake and n not in s.open:
                    l = []
                    try:
                        for p in (GAME, *TCP):
                            x = socket.socket(socket.AF_INET, socket.SOCK_DGRAM if p == GAME else socket.SOCK_STREAM); l.append(x); p == GAME or x.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1); x.bind((ADDR(n), p)); x.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1 << 20) if p == GAME else x.listen(64)
                    except OSError:
                        [x.close() for x in l]; n in s.taken or say(f'number {n} is taken on this PC: a copy of the game with that number is running here'); s.taken.add(n); continue
                    s.taken.discard(n); s.open[n] = l; s.local[n] = l[0]; s.shut += l; threading.Thread(target=s.match, args=(n, l[0]), daemon=True).start(); [threading.Thread(target=s.listen, args=(n, p, x), daemon=True).start() for p, x in zip(TCP, l[1:])]; say(f'player {n} is there')
                elif n not in awake and n in s.open: s.shutter(n)
    def shutter(s, n): s.local.pop(n, None); l = s.open.pop(n); [x.close() for x in l]; s.shut = [x for x in s.shut if x not in l]; say(f'player {n} has left')
    def lend(s, l):
        """From now on the guest's side speaks for these bots' numbers too, and for no others. The host decides it (choose() in host()) and looks at every word by it (theirs); the guest's side does the same for itself when it is told. () takes them back."""
        with s.gate:
            rest = tuple(n for n in s.all if n not in l); s.lent = l; s.mine, s.theirs = ((s.mine[0], *l), rest) if s.first else (rest, (s.theirs[0], *l))
            for n in [n for n in s.open if n not in s.theirs]: s.shutter(n)
    def playing(s):
        """Whose game has sent something for the match in the last five seconds: they are there, whatever a look at their server says. Whoever is reported gone has their line shut on every friend's PC, and for a second nothing of them arrives: bots jumped about for everybody but the one who brings them (over 600 times on 29 Dec 2026)."""
        return {n for n, t in list(s.sends.items()) if n in s.mine and time.time() - t < 5}
    def watch(s):
        """Which of our copies run? Told to the other PC whenever it changes, and every ten seconds."""
        told, at, missed = None, 0, {}
        while s.up:
            up = set()
            def one(n):
                try: hang_up(socket.create_connection((ADDR(n), 8090), .5)); up.add(n)
                except OSError: pass
            if s.awake: up = s.awake(s)                                                      # the host knows for all its guests at once
            else: t = [threading.Thread(target=one, args=(n,), daemon=True) for n in s.mine]; [x.start() for x in t]; [x.join() for x in t]; up = still(up | s.playing(), (told or set()) & set(s.mine), missed)
            if up != told or time.time() - at > 10:
                try: s.frame(AWAKE, 0, bytes(sorted(up))); told, at = up, time.time()
                except OSError: return
            time.sleep(1)
    def run(s):
        for n in s.theirs if not PARTY else ():
            try:
                u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); u.bind((ADDR(n), GAME)); u.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1 << 20); s.local[n] = u; s.shut.append(u)
                threading.Thread(target=s.match, args=(n, u), daemon=True).start()
            except OSError as e: s.close(); raise SystemExit(f'number {n} is taken on this PC ({e}): a copy of the game with that number is running here, close it first')
        threading.Thread(target=s.beat, daemon=True).start(); threading.Thread(target=s.listen_for_life, daemon=True).start(); threading.Thread(target=s.watch, daemon=True).start()
        try:
            while s.up:
                w = s.wire
                try: b = w.read() if w else None
                except (OSError, ConnectionError, InvalidTag, struct.error): b = None
                if b is None:
                    since = time.monotonic()
                    while s.up and s.wire in (w, None) and time.monotonic() - since < PATIENCE: s.redial and s.redial(s); time.sleep(.02 if PARTY else .1)
                    if s.wire in (w, None): break
                    s.count['mended'] += 1; continue
                with s.hand:
                    if s.wire is not w: continue
                    k, i, n = struct.unpack('>BIQ', b[:13]); d = b[13:]; s.heard = time.monotonic()
                    if n and n <= s.inn: continue
                    if n: s.inn = n; n % 64 or s.frame(PONG, 0, struct.pack('>Q', n))
                if k == OPEN:
                    src, dst, port = struct.unpack('>BBH', d)
                    if src not in s.theirs or dst not in s.mine or port not in TCP or i in s.streams or i % 2 == s.next % 2 or len(s.streams) > 300: s.count['refused'] += 1; s.frame(CLOSE, i); continue
                    q = s.streams[i] = Words(); threading.Thread(target=s.reach, args=(i, src, dst, port, q), daemon=True).start()
                elif k == DATA:
                    q = s.streams.get(i)
                    if q is None: continue
                    if q.size > 16 << 20 or len(d) + sum(x.size for x in list(s.streams.values())) > 32 << 20: s.count['too much'] += 1; s.streams.pop(i, None); q.spill(); s.frame(CLOSE, i); continue      # one alone, or all of this line together
                    q.put(d)
                elif k == CLOSE: (q := s.streams.pop(i, None)) and q.put(None)
                elif k == AWAKE: s.doors(set(d) & set(s.theirs))
                elif k == MATCH: s.deliver(d)
                elif k == PING: s.acked(d); s.frame(PONG, 0, struct.pack('>Q', s.inn))
                elif k == PONG: s.acked(d)
                elif PARTY and k == BYE: s.bye = True; break                                       # they left, they did not break off: nobody waits for them
                elif PARTY and k == ROSTER: x = json.loads(d); s.roster = {int(n): (clean_name(str(w).encode()), max(0, min(9999, int(m)))) for n, w, m in x['here'][:numbering.MOST]}; s.wish = str(x.get('friend'))[:7]; s.shows = x.get('direct') is True; c = x.get('carry'); s.star = star_told(x.get('star')); s.carrier = c if type(c) is int and 0 <= c <= numbering.MOST else None      # who brings the bots, 0: nobody yet; None: this host has a game and bots of its own
                elif PARTY and k == CARRY: s.carry and s.carry(json.loads(d))
                elif PARTY and k == TEAM: s.team and s.team(json.loads(d))
                elif PARTY and k == LOGS: s.logs and s.logs(d)
                elif PARTY and k == WHERE: s.where = fit(json.loads(d)); s.meets and s.meets(s)      # where the other side can be found directly
        except (OSError, InvalidTag, *ODD, *((TypeError, KeyError, AttributeError, OverflowError, RecursionError) if PARTY else ())): pass
        s.close()
    def beat(s):
        said = None; t = 0
        while s.up:
            try:
                s.datagram(b'\xff' + struct.pack('>d', time.time()))
                PARTY and s.gates(s.there)
                if time.time() - t >= 1: t = time.time(); s.frame(PING, 0, struct.pack('>Q', s.inn))
            except OSError: pass
            way = 'direct (UDP)' if time.time() - s.udp_ok < 5 else 'over TCP: UDP does not get through'
            if PARTY and s.way:
                if s.way != said and len(s.trips) >= 2: said = s.way; say(f'player {s.theirs[0]}: the line goes {WAYS[s.way]}, there and back {s.middle() * 1000:.0f} ms')
            elif way != said and time.time() - s.born > 3: said = way; say('the match goes', way + (f', there and back {s.trip * 1000:.0f} ms' if s.trip else ''))
            time.sleep(1)
    def middle(s):
        """There and back, seconds: the middle of the last few. 0: not known."""
        l = sorted(s.trips); return l[len(l) // 2] if l else 0
    def listen_for_life(s):
        """No word although we ask every second: this wire is dead, a new one. In a thread of its own, as a dead wire holds up everybody who wants to send."""
        while s.up:
            time.sleep(.5)
            if time.monotonic() - s.heard > s.quiet and (w := s.wire): s.count['quiet'] += 1; w.close()      # monotonic: Windows set the clock forward by eight seconds, and every line of the star broke at once (31 Dec 2026)
    born = property(lambda s: s.__dict__.setdefault('_born', time.time()))
    def farewell(s):
        """Leave so that the other side knows it at once."""
        try: s.frame(BYE); w = s.wire; e = time.time() + 1
        except OSError: return
        while w and isinstance(w.c, Pipe) and (w.c.fly or w.c.q) and time.time() < e: time.sleep(.02)
        time.sleep(.15)
    def close(s):
        s.up = False; w = s.wire; w and w.close()      # looked at once: halt() may take it away meanwhile, and then the ports below stayed taken
        with s.gate: s.shut = list(s.shut)      # nobody is opening one just now
        for x in s.shut:
            try: x.close()
            except OSError: pass
        for q in list(s.streams.values()): q.put(None)
BACK = float(os.environ.get('D1_BACK') or 600)      # whoever handed the bots on gets them back at the earliest after this many seconds, unless nobody else has any: two PCs that both carry fewer than they thought would pass them to and fro
EMPTY = float(os.environ.get('D1_EMPTY') or 45)      # so long somebody may bring the bots without one of them being there or on the way; then the next one is asked
CALM = float(os.environ.get('D1_QUIET') or 60)      # not QUIET, that is the silence of a dead line above: 0.1.58 noticed one after 60 seconds instead of 4. Seconds of rest after which somebody new gets some of the bots of the one who carries all (share())
REST = float(os.environ.get('D1_REST') or 30)      # seconds that nobody may play or search before the bots change hands: up to 0.1.16 a match that loads looks like orbit for some seconds, on a slow PC for longer
MISSES = 3
def still(up, before, missed):
    """Who counts as there: whoever answers, and whoever did not answer for the first or second time in a row. A single look that came to nothing on a busy PC used to send a bot out of everybody's list for a second (29 Dec 2026, several times in one evening). missed: {number: how often in a row}, kept by the caller."""
    for n in up: missed.pop(n, None)
    for n in before - up: missed[n] = missed.get(n, 0) + 1
    return up | {n for n in before - up if missed[n] < MISSES}
def hang_up(c):
    """Close at once and leave nothing behind: every look at a server used to stay with Windows for two minutes, 27,800 of them on the user's PC with eleven bots (29 Dec 2026)."""
    try: c.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack('hh' if os.name == 'nt' else 'ii', 1, 0))
    except OSError: pass
    c.close()
def resting(does):
    """Does nobody of these play, search or load? does: {number: what they say they do}; of whom nothing is known, they may be playing."""
    return all(s and not str(s).startswith(('match', 'searching', 'loading')) for s in does.values())
def may_see(all_, keys, key):
    """May this guest be told where the host is, for a line without the tunnel? Everybody (D1_DIRECT), or on a star only the people it was allowed for (star direct NAME on): whoever knows a home's address can find out roughly where it is, and flood its line."""
    return bool(all_ or key and (keys.get(key) or {}).get('direct') is True)
def star_told(x):
    """What a star says about itself and who is on it, looked at before anybody gets it. None: this host is no star."""
    if not isinstance(x, dict): return None
    few = lambda v, a, b: v if type(v) is int and a <= v <= b else a; word = lambda v, n: ''.join(c for c in str(v) if c.isprintable())[:n]; l = [p for p in x.get('people', ())[:200] if len(p) == 5 and type(p[0]) is int and 0 < p[0] <= numbering.MOST]
    return dict(name=clean_name(str(x.get('name')).encode()), clans=[n for n in (x['clans'] if isinstance(x.get('clans'), list) else ())[:numbering.MOST] if type(n) is int and 0 < n <= numbering.MOST], called=clean_name(str(x.get('called') or '').encode()), own=x.get('own') is True, people=[[p[0], clean_name(str(p[1]).encode()), word(p[2], 40), few(p[3], 0, numbering.MOST), few(p[4], 0, 9999)] for p in l], can=[c for c in ('bring', 'in') if c in (x.get('can') or ())], knows=x.get('knows') is True, asks=isinstance(x.get('writes'), list), writes=[n for n in (x['writes'] if isinstance(x.get('writes'), list) else ())[:numbering.MOST] if type(n) is int and 0 < n <= numbering.MOST], coming=[n for n in (x.get('coming') or ())[:numbering.MOST] if type(n) is int and 0 < n <= numbering.MOST], invited=[n for n in x.get('invited', ())[:12] if type(n) is int and 0 < n <= numbering.MOST], at=word(x['at'], 600) if re.fullmatch(r'[\w.:=~,\[\]-]{3,600}', str(x.get('at') or '')) else '', say=[few(x['say'][0], 0, 1 << 30), word(x['say'][1], 12), few(x['say'][2], 0, numbering.MOST)] if x.get('say') else None)
class Callers:
    """Whoever has called and not shown a code yet. There is no end of strangers and of what they can open, so they may have only a few places; but a new one is never turned away, or 200 of them would keep the friends out (28 Dec 2026): somebody has to go for them, first of all who has said nothing at all, then the oldest.
    From one address only EACH at a time; not from this PC's own, because everybody who comes through the tunnel has that one."""
    EACH = 4
    def __init__(s, most): s.most, s.l, s.lock = most, [], threading.Lock()
    def come(s, c, a):
        p = [False, time.time(), a, c]; out = []
        with s.lock:
            own = [x for x in s.l if x[2] == a] if not loopback(a) else []; l = own if len(own) >= s.EACH else s.l if len(s.l) >= s.most else []
            if l: x = min(l, key=lambda x: x[:2]); s.l.remove(x); out = [x[3]]
            s.l.append(p)
        for x in out:
            if isinstance(x, Pipe): x.drop(); continue
            for f in (lambda: x.shutdown(socket.SHUT_RDWR), x.close):
                try: f()
                except OSError: pass
        return p
    def go(s, p):
        with s.lock:
            if (i := next((i for i, x in enumerate(s.l) if x is p), None)) is not None: del s.l[i]
def loopback(a): return a.replace('::ffff:', '').startswith('127.0.0.1') and len(a.replace('::ffff:', '')) == 9 or a == '::1'
class Words(queue.Queue):
    """What waits for one connection, and how many bytes that is."""
    size = 0; c = None      # c: where it goes
    def spill(s):
        """Nobody takes it: all of it away, and the connection too."""
        with s.mutex: s.queue.clear(); s.size = 0
        super().put(None)
        try: s.c and s.c.shutdown(socket.SHUT_RDWR)
        except OSError: pass
    def put(s, d): s.size += len(d or b''); super().put(d)
    def take(s): d = s.get(); s.size -= len(d or b''); return d
def both(kind, port):
    """A socket for IPv4 and IPv6 alike: some home lines can only be reached by the newer one."""
    try: s = socket.socket(socket.AF_INET6, kind); s.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0); at = '::'
    except OSError: s = socket.socket(socket.AF_INET, kind); at = '0.0.0.0'
    if (kind == socket.SOCK_STREAM or PARTY) and port: s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    try: s.bind((at, port))
    except OSError: s.close(); raise
    return Behind(s) if PARTY and kind == socket.SOCK_DGRAM and os.environ.get('D1_NAT') else s
class Behind:
    """Tests only (D1_NAT=IP:PORT): this socket sits behind a pretended home router, tools/partytest.py's; four bytes and two say from or to whom."""
    def __init__(s, u): s.u, s.gate = u, toward(u, os.environ['D1_NAT'].split(':')); s.family = u.family
    def sendto(s, d, a): return s.u.sendto(socket.inet_aton(a[0].replace('::ffff:', '')) + struct.pack('>H', a[1]) + d, s.gate)
    def recvfrom(s, n): d, _ = s.u.recvfrom(n + 6); return d[6:], toward(s.u, (socket.inet_ntoa(d[:4]), struct.unpack('>H', d[4:6])[0]))
    def __getattr__(s, k): return getattr(s.u, k)
def toward(u, a):
    """An IPv4 address as this socket wants it."""
    return ('::ffff:' + a[0], int(a[1])) if u.family == socket.AF_INET6 and ':' not in a[0] else (a[0], int(a[1]))
WAYS = dict(home='through the home network', tunnel='through the tunnel', direct='direct', line='over the internet')
def fit(l):
    """Addresses another PC says it has, as [[IP, PORT], ..]: at most three, only such as somebody's home has on the internet. No PC here at home, no broadcast, none of the ports where services listen."""
    o = []
    for x in l[:8] if isinstance(l, list) else ():
        try: a, p = ipaddress.ip_address(x[0]) if isinstance(x[0], str) else None, x[1]
        except (ValueError, TypeError, IndexError, KeyError): continue
        if a and type(p) is int and 1024 <= p < 65536 and (a.is_global and not a.is_multicast and not getattr(a, 'ipv4_mapped', None) or os.environ.get('D1_NAT') and str(a) == '127.0.0.1') and (str(a), p) not in o: o.append((str(a), p))
    return o[:3]
def outside(u, stun):
    """Where this socket can be found on the internet: behind the router as a STUN server saw it, and by IPv6, where nothing is translated."""
    o = []
    if x := stun.me(): h, _, p = x.rpartition(':'); o.append([h, int(p)])
    if u.family == socket.AF_INET6 and stun.AT and not os.environ.get('D1_NAT'):
        try:
            with socket.socket(socket.AF_INET6, socket.SOCK_DGRAM) as s: s.connect(('2001:4860:4860::8888', 9)); o.append([s.getsockname()[0], u.getsockname()[1]])      # sends nothing: Windows only says which address it would use
        except OSError: pass
    return [list(x) for x in fit(o)]
class Stun:
    """Which address does this socket have on the internet? Two public STUN servers are asked (RFC 5389; nothing but the question is sent) and asked again every 15 s, which also keeps the router's door for this socket open.
    kind: '' no answer, 'one' the same door for everybody, 'many' another one for each: then nobody can be told where to knock."""
    COOKIE = b'\x21\x12\xa4\x42'; AT = os.environ.get('D1_STUN', 'stun.l.google.com:19302,stun.cloudflare.com:3478')
    def __init__(s, u): s.u, s.asked, s.seen, s.fresh = u, {}, {}, 0; s.AT and threading.Thread(target=s.ask, daemon=True).start()
    def ask(s):
        n = 0
        while True:
            for w in s.AT.split(','):
                try: h, _, p = w.partition(':'); a = socket.getaddrinfo(h, int(p or 3478), socket.AF_INET, socket.SOCK_DGRAM)[0][4]; t = os.urandom(12); s.asked[t] = w; s.u.sendto(b'\0\1\0\0' + s.COOKIE + t, toward(s.u, a))
                except (OSError, ValueError): pass
            while len(s.asked) > 40: s.asked.pop(next(iter(s.asked)))
            n += 1; time.sleep(1 if n < 6 and len(s.seen) < len(s.AT.split(',')) else 15)
    def came(s, d):
        """-> was this an answer to one of our questions?"""
        if len(d) < 20 or d[4:8] != s.COOKIE: return False
        w = s.asked.pop(d[8:20], None)
        if w and d[:2] == b'\1\1':
            i = 20; got = {}
            while i + 4 <= len(d): k, n = struct.unpack('>HH', d[i:i + 4]); got[k] = d[i + 4:i + 4 + n]; i += 4 + (n + 3 & ~3)
            for k, x in ((0x20, bytes(a ^ b for a, b in zip(got.get(0x20, b'')[2:8], b'\x21\x12' + s.COOKIE))), (1, got.get(1, b'')[2:8])):
                if len(x) == 6 and got[k][1] == 1: s.seen[w] = socket.inet_ntoa(x[2:]), struct.unpack('>H', x[:2])[0]; s.fresh = time.time(); break
        return True
    def kind(s): l = set(s.seen.values()); return '' if not l or time.time() - s.fresh > 60 else 'one' if len(l) == 1 else 'many'
    def me(s): return '%s:%d' % next(iter(s.seen.values())) if s.kind() == 'one' else ''
def orders(f):
    """What tools/party.py writes, a line each. When it is gone so are we."""
    def go():
        for x in sys.stdin: f(x.split() or [''])
        f(['bye'])
    threading.Thread(target=go, daemon=True).start()
def free(n):
    """Nobody on this PC has that number (a test copy, for example)."""
    u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try: u.bind((ADDR(n), GAME)); return True
    except OSError: return False
    finally: u.close()
def addresses(guests, what='people'):
    """Those of them this computer has the addresses for. Windows has all of 127.*, a Mac only what mac/loopback.sh has given it, and that takes the owner's password: until they have run it again a star there has room for fewer."""
    def has(n):
        if n > int(os.environ.get('D1_ADDRESSES') or 254): return False      # tests: as on a Mac that has not got all of them yet
        for a in (ADDR(n), FAR(n)):
            x = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            try: x.bind((a, 0))
            except OSError: return False
            finally: x.close()
        return True
    l = guests if os.name == 'nt' and not os.environ.get('D1_ADDRESSES') else tuple(n for n in guests if has(n)); say(f'room for {len(l)} {what}' + (f'; {len(guests) - len(l)} more only with more addresses: sudo sh mac/autostart.sh, then ./star restart' if len(l) < len(guests) else '')); return l
def host(port, mine, guests, codes, also=0):
    if PARTY: guests = addresses(guests); n = os.environ.get('D1_CARRIED', ''); mine = (mine[0], *addresses(mine[1:], 'bots')[:int(n) if n.isascii() and n.isdigit() else numbering.CARRIED]); NOGAME and say(f'{len(mine) - 1} bots are dealt out')      # what is dealt out is only a part of what there are numbers for
    friends = Friends()
    for more in range(9 if PARTY else 0):      # another program, or a second copy of us, has the port: the next one will do, the invitation says which
        try: both(socket.SOCK_STREAM, port).close(); both(socket.SOCK_DGRAM, port).close(); break
        except OSError: port += 1
    l = both(socket.SOCK_STREAM, port); l.listen(256); u = both(socket.SOCK_DGRAM, port); u.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1 << 21); links, whose, bad, door, here, pipes = {}, {}, collections.Counter(), threading.Lock(), set(), {}; calls, knocks = Callers(64), Callers(256)      # over TCP and over UDP
    def post(u=u):
        while True:
            try: d, a = u.recvfrom(4096)
            except ConnectionResetError: continue
            except OSError: return
            if PARTY and stun.came(d): continue
            if d[:4] == MARK:
                if len(d) < 17 or dark(): continue
                cid = d[4:12]; kind, n = struct.unpack('>BI', d[12:17]); p = pipes.get(cid)
                if not p and kind == SYN:
                    for x in [x for x, p in pipes.items() if p.over]: del pipes[x]
                    p = pipes[cid] = Pipe(cid, lambda b, a=a: u.sendto(b, a), a, u.family); p.udp = u; threading.Thread(target=one, args=(p, a, knocks, knocks.come(p, a[0])), daemon=True).start()
                if p: p.came(kind, n, d[17:])
                continue
            k = next((k for k in list(links.values()) if k.id == d[:8] or k.before and k.before[0] == d[:8]), None)
            try: k and k.arrived(d, a, u)
            except (OSError, *ODD): pass                                                          # this thread reads for all guests
    ring = starkeys.Ring(os.environ['D1_STARKEYS']) if PARTY and os.environ.get('D1_STARKEYS') else None; teams = fireteams.Fireteams() if NOGAME else None; states, place = {}, ['']      # states: what everybody is doing, by our server; place: where the star is, for those with a key
    def look():
        """Which of the host's own copies run."""
        def one(n):
            try: hang_up(socket.create_connection((ADDR(n), 8090), .5)); here.add(n)
            except OSError: here.discard(n)
        while True: t = [threading.Thread(target=one, args=(n,), daemon=True) for n in (mine[:1] if NOGAME and not OWN_BOTS() else mine)]; [x.start() for x in t]; [x.join() for x in t]; time.sleep(1)
    def awake(k): return {n for n in here | {n for o in list(links.values()) if o.up for n in list(o.open) if n in o.theirs} if n in k.mine}
    carrier = [None]; calm = [time.time()]
    def offered(k, x):
        """A guest says how many bots they would bring: who of them is here or on the way, and their names. Only words; what they may speak for is lend()'s business."""
        few = lambda v, a, b: max(a, min(b, v)) if type(v) is int else a; l = x.get('expect'); w = x.get('names'); k.offer = dict(tells='expect' in x, fits=x.get('fits') is True, deals=x.get('deals') == 'yes', bots=few(x.get('bots'), 0, numbering.EACH), expect=[n for n in HELPERS if n in (l if isinstance(l, list) else ())], names={n: str(w[str(n)]) if botnames.likely(str(w[str(n)])) else f'Bot {n}' for n in HELPERS if str(n) in w} if isinstance(w, dict) else {}, friend=x.get('friend') if x.get('friend') in ('with', 'against') else 'with', write=x.get('write') == 'yes')
    gave = {}      # number -> when it handed the bots on
    void = {}      # number -> when the bots were taken from it because none came
    still = [time.time()]      # since when nobody plays, searches or loads
    def none_came(k, sec): return time.time() - void.get(k.theirs[0], -1e9) < sec
    def busy_(k): return str(states.get(k.theirs[0]) or '').startswith('match')
    def others(k):
        """Is there anybody else who could bring them? Only then are they taken from one with whom none came: on 31 Dec 2026 somebody was the only one there and stood without bots for a minute, because none had come once before."""
        return any(x is not k and x.up and x.offer and x.offer['bots'] > 0 and not none_came(x, BACK) for x in list(links.values()))
    def share(c):
        """Several bring bots together (31 Dec 2026: whoever could carry six made a match for twelve one of three against three). The first, c, gets the front numbers, as many as they promise, the others the rest from the end, so that nobody's change and no number is ever with two. A version that does not know this always begins at 2 (tools/crew.py): it can bring some as long as nobody else has the front."""
        ups = [k for k in list(links.values()) if k.up]; now = time.time()
        def give(k, l): k.lend(l); k.frame(CARRY, 0, json.dumps(dict(numbers=l, skill=SKILL)).encode())
        for k in [k for k in links.values() if k.lent]:
            try:
                o = k.offer or {}; miss = k.__dict__.setdefault('miss', {}); here_ = set(o.get('expect') or ()) if o.get('tells') else set(k.lent); [miss.pop(n, None) for n in list(miss) if n in here_ or n not in k.lent]; [miss.setdefault(n, now) for n in k.lent if n not in here_]
                if k is not c and (not k.up or not o.get('bots') or OWN_BOTS()): k.lend(()) if not k.up else give(k, ()); say(f'player {k.theirs[0]} brings no bots any more')      # theirs alone: the others' stay
                elif k is not c and k.lent and len(miss) == len(k.lent) and min(now - t for t in miss.values()) > EMPTY and others(k): busy_(k) or void.__setitem__(k.theirs[0], now); give(k, ()); say(f'player {k.theirs[0]} promised bots, but none came')
                elif len(miss) < len(k.lent) and o.get('deals') and (late := {n for n, t in miss.items() if now - t > EMPTY}) and others(k): k.least = len(k.lent) - len(late), now; give(k, tuple(n for n in k.lent if n not in late)); say(f'player {k.theirs[0]} has room for {k.least[0]} only')
            except OSError: pass
        if not c or OWN_BOTS(): return
        free_ = lambda: [n for n in HELPERS if n in mine and not any(n in k.lent for k in links.values())]
        def room(k): n, t = k.__dict__.get('least', (99, 0)); return min(k.offer['bots'], n if now - t < BACK else 99) - len(k.lent)
        idle = lambda k: not str(states.get(k.theirs[0]) or '').startswith('match')      # nobody's own match is slowed down by copies that load
        rest = [k for k in ups if k is not c and k.offer and k.offer['bots'] > 0 and k.offer['fits'] and (k.key or not (ring and ring.keys)) and not none_came(k, BACK) and idle(k)]
        # Nobody brings all of them while another could bring some: whoever brings all may leave, and then the others began from nothing, two minutes without bots (31 Dec 2026). So up to five are for the others; from somebody who has them all already they are only taken after a minute in which nobody plays or searches.
        kept = min(5, sum(len(k.lent) + max(0, room(k)) for k in rest if k.offer['deals'] and (k.lent or not k.__dict__.get('moved')))) if c.offer['deals'] else 0; most = lambda: len([n for n in HELPERS if n in mine]) - kept
        if not resting({n: states.get(n) for n, k in list(links.items()) if k.up and n in guests}): still[0] = now
        if kept and now - still[0] > CALM and len(c.lent) > most():      # once for each who comes: what was moved stays there until somebody leaves, and at least six are always there
            try: l = tuple(sorted(c.lent, key=HELPERS.index)[:most()]); say(f'player {c.theirs[0]} leaves some of the bots to others'); give(c, l); [k.__dict__.update(moved=True) for k in rest]
            except OSError: pass
        for k in [c, *sorted(rest, key=lambda k: (-k.offer['bots'], k.born))]:
            l = free_(); m = room(k) if k is not c or not k.lent or idle(k) else 0
            if not k.offer['deals']: l = [n for i, n in enumerate(HELPERS) if n in l and all(q in l or q in k.lent for q in HELPERS[:i])]      # an unbroken row from the front
            if k is c and kept: m = min(m, most() - len(k.lent))
            if m <= 0 or not l: continue
            new = l[:m] if k is c or not k.offer['deals'] else l[-m:]
            try: give(k, tuple(n for n in HELPERS if n in k.lent or n in new)); say(f'player {k.theirs[0]} brings the bots {", ".join(map(str, new))}')
            except OSError: pass
    def carriers(): c = carrier[0]; return [k for k in sorted(list(links.values()), key=lambda k: (k is not c, k.theirs[0])) if k.up and k.lent and k.offer]
    def choose():
        """Whose bots? The one who offers most, of several the first, for as long as they do and are here; then the next one. The numbers are taken from the one before the other gets them."""
        good = lambda k: k.up and k.offer and k.offer['bots'] > 0 and not OWN_BOTS(); c = carrier[0]
        def give(k, l): k.lend(l); k.frame(CARRY, 0, json.dumps(dict(numbers=l, skill=SKILL)).encode())      # SKILL: up to 0.1.18 one number said how good all bots are, and those versions still want to hear one. Now every bot has its own, by its name; what others wish is not read
        able = [k for k in list(links.values()) if good(k) and k.offer['fits'] and (k.key or not (ring and ring.keys)) and time.time() - gave.get(k.theirs[0], 0) > BACK and not none_came(k, BACK)]; best = min(able, key=lambda k: (-k.offer['bots'], k.born), default=None)      # an older version promises what the person once wished for, not what fits; and whoever handed them on does not get them back at once
        more = c and good(c) and best and not best.offer['deals'] and not best.lent and any(HELPERS[0] in k.lent for k in list(links.values())) and best.offer['bots'] > c.offer['bots'] + 1      # one more is not worth two minutes of loading; on a star with keys only a member takes them from another
        if not more or not resting({n: states.get(n) for n, k in list(links.items()) if k.up and n in guests}): calm[0] = time.time()
        if more and time.time() - calm[0] > REST:      # who offers more was away for a moment (their game had crashed: eleven bots became five, and stayed five, 29 Dec 2026). Only while nobody plays or searches: whoever is in a match keeps its bots
            carrier[0] = None; say(f'player {c.theirs[0]} hands the bots on')
            try: give(c, ()); gave[c.theirs[0]] = time.time()
            except OSError: carrier[0] = c; best = None
            c = carrier[0]
        else: best = None
        if c and good(c):      # a promise is not enough: who has nobody there or on the way keeps the others without bots
            if c.offer['expect'] or not c.offer['tells']: c.__dict__['idle'] = 0
            elif not c.__dict__.get('idle'): c.__dict__['idle'] = time.time()
            elif time.time() - c.idle > EMPTY and others(c):      # in a match an older version loads none: no mark against it for that
                carrier[0] = None; busy_(c) or void.__setitem__(c.theirs[0], time.time()); c.idle = 0; say(f'player {c.theirs[0]} promised bots, but none came')
                try: give(c, ())
                except OSError: pass
                c = None
        if c and not good(c):
            carrier[0] = None; say(f'player {c.theirs[0]} brings no bots any more')
            try: c.up and give(c, ())
            except OSError: pass
        l = [k for k in list(links.values()) if good(k)]; l = [k for k in l if not none_came(k, BACK)] or sorted(l, key=lambda k: void.get(k.theirs[0], 0))[:1]      # who had none is asked last; but if there is nobody else, then at once
        if not carrier[0] and l:
            c = next((k for k in carriers() if k in l), None) or (best if best in l else min(l, key=lambda k: (-k.offer['bots'], k.born)))      # whoever has some already goes on with theirs; otherwise who can bring most: a laptop that carries one must not keep a big PC's eleven out
            c.__dict__['idle'] = 0
            carrier[0] = c; say(f'player {c.theirs[0]} brings the bots')
        share(carrier[0])
        return carrier[0]
    def seat(who, want, key=None):
        """A number for this guest: the one it had, the one it wants, or the first free one. The last to be given away is one that belongs to somebody who has only just gone."""
        old = next((n for n, w in whose.items() if w == who), 0); up = {n for n, k in links.items() if k.up}
        if PARTY:      # everybody has a lasting number and wants it. Not given away: one whose owner is here, or was in the last half hour; the newcomer is not in a match yet and can start again with another
            held = lambda n: whose.get(n) not in (None, who) and time.time() - left.get(n, 0) < 1800
            for n in sorted((n for n in guests if n not in up or whose.get(n) == who), key=lambda n: (held(n), bool(ring) and ring.reserved(n, key), n != want, n != old, n in whose, guests.index(n))):
                if n in links or free(n): [whose.pop(x) for x in [x for x, w in whose.items() if w == who]]; whose[n] = who; left[n] = time.time(); return n
            return 0
        if old: return old
        for n in sorted((n for n in guests if n not in up), key=lambda n: (n != want, n in whose, n == 7 and want != 7 and len(guests) > 1, n)):
            if free(n): whose[n] = who; return n
        return 0
    def one(c, a, l, p):
        if bad[a[0]] >= 10 and not loopback(a[0]): time.sleep(2)                              # many wrong codes: slowly. Not through the tunnel, where the friends have the same address as whoever guesses. It is only for the log's and the processor's sake: a code of the evening is one of 2**99, a key one of 2**160, so that a million tries a second for as long as the world is old find nothing
        try: w, hello = knock(c, a, p)
        finally: l.go(p)
        w and enter(c, a, w, hello)
    def knock(c, a, p):
        try:
            l = [(None, x) for x in codes] + (ring.look() and None or ring.codes() if ring else []); w = Wire(c, [x for _, x in l], False, 5); p[0] = True; hello = w.read(); w.key, w.code = l[w.which]; return (w, hello) if len(hello) >= 24 else (c.close(), None)      # who, and what it has got of ours
        except InvalidTag: bad[a[0]] += 1; c.close(); n = bad[a[0]]; (n < 6 or n % 100 == 0) and say('somebody knocked with a wrong code' + (f' ({n} times now)' if n > 1 else '') + ': a friend with an old invitation? They need the one of today'); len(bad) > 5000 and bad.clear()
        except (OSError, *ODD): c.close()                                                     # only looked whether we are there (play.py does): no try at the code
        return None, None
    def way(c, a):
        """How somebody came in: for the log and the page."""
        if not PARTY: return ''
        if getattr(c, 'udp', u) is not u: return 'tunnel'
        x = ipaddress.ip_address(a[0].split('%')[0]); x = getattr(x, 'ipv4_mapped', None) or x; return 'direct' if x.is_global or os.environ.get('D1_NAT') else 'home'
    def meet(k):
        """A guest who is in tells where they are: we tell where we are, and knock there for six seconds, 17 bytes at a time, so that our router takes them for an answer. Only for who has proved the code, and once in four seconds."""
        if time.time() - k.__dict__.get('met', 0) < 4: return
        k.met = time.time(); to = k.where
        def go():
            if not may_see(DIRECT, ring.keys if ring else {}, k.key): return
            try: k.frame(WHERE, 0, json.dumps(outside(u, stun)).encode())
            except OSError: return
            for _ in range(30):
                if not k.up or k.way == 'direct': return
                for x in to:
                    try: u.sendto(MARK + bytes(8) + struct.pack('>BI', ACK, 0), toward(u, x))
                    except OSError: pass
                time.sleep(.2)
        threading.Thread(target=go, daemon=True).start()
    def called(key, says, n): return ring.called(key, says, b'place %d' % n) if ring and NOGAME else says      # without a key by their place, not by the number their PC gives itself: they would come again and again until they like the digits. A friend who hosts for friends takes everybody at their word; a star does not
    def clans(): return sorted(n for n, k in list(links.items()) if k.up and ring and ring.own(k.key))      # who may have a clan
    def enter(c, a, w, hello):
        name, has = hello[:16], struct.unpack('>Q', hello[16:24])[0]; who, want = (hello[24:40], hello[40]) if len(hello) >= 41 else (b'a kit from before', 7); person, (speaks, kit) = clean_name(hello[41:]), version(hello[41:]); client = who
        if w.key: who = hashlib.sha256(b'star ' + w.code.encode()).digest()[:16]      # known by the key, whatever they say
        if speaks not in ((SPEAKS,) if NOGAME else (0, SPEAKS)):      # a star lets nobody in who does not say what they speak: they would not keep to its names
            say(f'somebody wants to join, but their kit does not fit this one (theirs is {"newer: get the new version here" if speaks > SPEAKS else "older: send them the new friend-kit.zip"})')
            try: w.send(b'\3' + bytes(8) + b'\0' + stamp()); time.sleep(.5)
            except OSError: pass
            return w.close()
        try:
            with door:
                k = next((k for k in links.values() if k.up and k.name == name and k.key == w.key), None)
                if k: n = k.halt(); w.send(b'\1' + struct.pack('>Q', n)); k.peer = a; k.udp = getattr(c, 'udp', u); was, k.way = k.way, way(c, a); k.attach(w, has); return (k.way, was) == ('direct', 'tunnel') or say(f'player {k.theirs[0]}: the connection broke and is back, the match goes on')
                if w.key and w.key not in ring.keys: return w.close()                                 # taken back at this very moment
                if w.key and any(k.up and k.key == w.key and k.client != client and time.monotonic() - k.heard < 6 for k in links.values()): w.send(b'\2' + bytes(8) + b'twice'); time.sleep(.5); say('a key is used on a second PC: not let in'); return w.close()
                n = seat(who, want, w.key)
                if not n: w.send(b'\2' + bytes(8)); time.sleep(.5); say('somebody wants to join, but all places are taken'); return w.close()
                says, person = person, called(w.key, person, n)
                w.key and ring.sit(w.key, n, person)
                if PARTY and want and n != want: w.send(b'\0' + bytes(8) + bytes((n,)) + b'\0' + (own_name() or 'Host').encode() + stamp()); time.sleep(.5); say(f'somebody has a number that is taken here: they start again as player {n}'); return w.close()
                if n in links: links.pop(n).close(); time.sleep(.3)                            # the same PC, started again
                others = tuple(x for x in (*mine, *guests) if x != n); w.send(b'\0' + bytes(8) + bytes((n, *others)) + (b'\0' + (own_name() or 'Host').encode() + stamp() if says or speaks else b''));      # the name only for those who sent one: an older kit would take it for numbers
                void.pop(n, None)      # their program is a new one: that none came belongs to the one before
                links[n] = k = Link(w, False, others, (n,), getattr(c, 'udp', u), a, name, awake); k.person = person; k.says, k.who = says, who; k.key, k.client = w.key, client; teams and (teams.here(n, who), setattr(k, 'team', lambda x: isinstance(x, dict) and (k.__dict__.update(says=clean_name(str(x.get('n')).encode())) if x.get('do') == 'name' else teams.order(n, x.get('do'), x.get('n'))))); k.way = way(c, a); k.meets = meet if PARTY else None; k.logs = (lambda d: inbox.came(n, d, lambda b: k.frame(LOGS, 0, b))) if PARTY else None; k.carry = (lambda x: offered(k, x)) if NOGAME else None; k.born
        except OSError: return w.close()
        say(f'the other PC is here: player {n}'); (kit != KIT or not speaks) and say(f'   player {n} has {"the kit " + kit if kit else "an older kit"}, the newest here is {KIT or "not known"}: it may work, but better send them the new friend-kit.zip'); friends.seen(who, person, True)
        try: k.run()
        except SystemExit as e: say(e)
        left[n] = time.time(); say(f'player {n}: the other PC is gone;', dict(k.count)); links.get(n) in (k, None) and (friends.seen(who, k.person, False), teams and teams.away(n), k.key and k.key in ring.keys and ring.sit(k.key, n, k.person))
        with door:
            if links.get(n) is k: del links[n]
    helpers = {}      # the names of the host's bots, for the guests' list
    inbox = logbox.Inbox() if PARTY else None; left = {}; stun = Stun(u) if PARTY else None; holes = {}      # holes: where friends say they are, and since when
    def order(x):
        if x[0] == 'code' and len(x) > 1: codes[:] = x[1:]                                        # who is in stays in; who comes from now on needs the new one
        elif x[0] == 'hole' and len(x) > 1:
            try: h, p = x[1].split(':'); socket.inet_aton(h); holes[h, int(p)] = time.time(); len(holes) > 12 and holes.pop(next(iter(holes)))
            except (OSError, ValueError): pass
        elif x[0] == 'at' and len(x) > 1: place[0] = x[1]
        elif x[0] == 'states' and len(x) > 1:
            try: n = {int(a): str(w)[:40] for a, w in json.loads(x[1]).items()}; states.clear(); states.update(n)
            except (ValueError, AttributeError): pass
        elif x[0] == 'names' and len(x) > 1:
            try: n = {int(a): str(w)[:24] for a, w in json.loads(x[1]).items()}; helpers.clear(); helpers.update(n)
            except (ValueError, AttributeError): pass
        elif x[0] == 'bye': t = [threading.Thread(target=k.farewell) for k in list(links.values()) if k.up]; [y.start() for y in t]; [y.join(1.5) for y in t]; os._exit(0)
    def dig():
        """A home router lets in only answers. So we send first: to where a friend says they are, four times a second for ten minutes, then now and then, so that the door is still open when their line breaks."""
        n = 0
        while True:
            n += 1; time.sleep(.25)
            for a, t in list(holes.items()):
                if time.time() - t < 600 or n % 40 == 0:
                    try: u.sendto(MARK + bytes(8) + struct.pack('>BI', ACK, 0), toward(u, a))
                    except OSError: pass
    def out(k):
        """The key was taken back: this one line ends, and what they belonged to."""
        say(f'player {k.theirs[0]}: their key was taken back'); teams and teams.drop(k.theirs[0]); k.farewell(); k.close()
    def star():
        """Who is on this star, what they do and with whom. No address, no key, nothing about a key."""
        teams.tidy(); on = {n: k for n, k in sorted(list(links.items()), key=lambda y: y[0]) if k.up and n in guests}
        return [[n, k.person, states.get(n) or 'menu', teams.lead(n), round(k.trip * 1000)] for n, k in on.items()] + [[n, w, 'offline', teams.lead(n), 0] for n, w in (ring.away(on) if ring else ()) if n]
    def news():
        """For tools/party.py, and for the guests who else is here."""
        was, at = None, 0
        while True:
            ring and (ring.look(), [(k.__dict__.update(ended=True), threading.Thread(target=out, args=(k,), daemon=True).start()) for k in list(links.values()) if k.up and k.key and k.key not in ring.keys and not k.__dict__.get('ended')])
            for k in list(links.values()):      # a word of the owner, or a new name of somebody who may have one, is good at once
                if k.up and k.__dict__.get('says') is not None and (p := called(k.key, k.says, k.theirs[0])) != k.person: k.person = p; friends.seen(k.who, p, True); k.key and k.key in ring.keys and ring.sit(k.key, k.theirs[0], p)
            c = choose() if NOGAME else None; l = [[n, k.person, round(k.trip * 1000)] for n, k in sorted(list(links.items()), key=lambda y: y[0]) if k.up and n in k.open]
            z = carriers(); l += [[n, k.offer['names'].get(n) or f'Bot {n}', round(k.trip * 1000)] for k in z for n in sorted(list(k.open)) if n in HELPERS]
            x = dict(carry=dict(by=c.theirs[0], all=[k.theirs[0] for k in z], whose={str(n): k.theirs[0] for k in z for n in k.lent}, bots=sum(min(k.offer['bots'], len(k.lent)) for k in z), expect=[n for n in HELPERS if any(n in k.lent and n in k.offer['expect'] for k in z)]) if c else None, port=port, on=l, taken=sorted({n for k in list(links.values()) if k.up for n in k.taken}), public=stun.me(), nat=stun.kind(), ways={n: k.way for n, k in list(links.items()) if k.up}, star=dict(name=own_name() or 'Star', people=star(), clans=clans(), coming=teams.told()[2], **(dict(writes=sorted(n for n, k in list(links.items()) if k.up and k.offer and k.offer['write'])) if collects() else {})) if teams else None); y = dict(x, on=[z[:2] for z in l], star=teams and ([z[:4] for z in x['star']['people']], x['star']['clans'], *teams.told(), place[0]))
            if y != was or time.time() - at > 2:
                was, at = y, time.time(); tell(**x); b = dict(here=[[mine[0], own_name(), 0], *l, *([n, w, 0] for n, w in list(helpers.items())[:11])], friend=c.offer['friend'] if c else own_wish(), direct=DIRECT, **(dict(carry=c.theirs[0] if c else 0, plays=SKILL if c else 0) if NOGAME else {}))
                for k in list(links.values()):
                    m = k.theirs[0]      # everybody gets the same, except for what is theirs alone: who has invited them, and with a key where the star can be found
                    try: k.up and k.frame(ROSTER, 0, json.dumps(dict(b, **(dict(carry=m) if NOGAME and k.lent else {}), direct=may_see(DIRECT, ring.keys if ring else {}, k.key), star=dict(x['star'], own=OWN_BOTS(), can=['bring', 'in'], knows=m in teams.told()[3], called='' if ring and ring.own(k.key) else k.person, invited=teams.invited(m), say=teams.words.get(m), at=place[0] if k.key else '')) if teams else b).encode())
                    except OSError: pass
            time.sleep(.25)
    if PARTY: orders(order); [threading.Thread(target=f, daemon=True).start() for f in (dig, news)]
    [threading.Thread(target=f, daemon=True).start() for f in (post, look)]
    if also and PARTY:      # a tunnel that cannot deliver must not end the evening at home
        try: v = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); v.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1); v.bind(('127.0.0.1', also)); v.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1 << 21); threading.Thread(target=post, args=(v,), daemon=True).start()
        except OSError: say('the tunnel\'s port is taken on this PC'); tell(tunnel='taken')
    elif also: v = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); v.bind(('127.0.0.1', also)); v.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1 << 21); threading.Thread(target=post, args=(v,), daemon=True).start()      # where a tunnel program on this PC delivers
    while True:
        try: c, a = l.accept()
        except ConnectionError: continue      # gone again already
        except OSError: time.sleep(.2); continue      # out of open files for a moment: this must not end the star for everybody
        if not a: c.close(); continue      # on a Mac: hung up already, no address
        threading.Thread(target=one, args=(c, a, calls, calls.come(c, a[0])), daemon=True).start()
class Full(OSError): pass
class Friends:
    """user/friends.txt for the roster in the game (pages.rs): number, name, on the line now (1 or 0). Who was here once stays in it. While somebody is on the line the file is written again every ten seconds: an old one means nobody is."""
    def __init__(s): s.file = os.environ.get('D1_FRIENDS') or os.path.join('user', 'friends.txt'); s.lock = threading.Lock(); s.on = set(); s.all = {}; s.known = False; s.read(); threading.Thread(target=s.keep, daemon=True).start()
    def read(s):
        """Whoever is in the file already; those who came meanwhile stay. Refused: known stays False, and nothing is written over it."""
        try:
            with patient.look(s.file) as h: s.all = {**{w[0]: w[1] for l in h if len(w := l.rstrip('\n').split('\t')) == 3}, **s.all}
        except FileNotFoundError: pass
        except OSError: return
        s.known = True
    def write(s):
        s.known or s.read()
        if not s.known: return
        try:
            with open(s.file + '.new', 'w', encoding='utf-8') as h: h.write(''.join(f'{k}\t{n}\t{int(k in s.on)}\n' for k, n in sorted(s.all.items(), key=lambda x: (x[0] not in s.on, x[1].lower()))))
            patient.put(s.file + '.new', s.file)
        except OSError: pass
    def seen(s, who, name, on):
        if not name: return
        with s.lock: len(s.all) > 200 and who.hex() not in s.all and s.all.pop(next(iter(s.all))); s.all[who.hex()] = name; (s.on.add if on else s.on.discard)(who.hex()); s.write()
    def keep(s):
        while True:
            time.sleep(10)
            with s.lock: s.on and s.write()
NAMED = ['']
def own_name():
    try:
        with patient.look(os.environ.get('D1_PLAYERFILE') or os.path.join('user', 'player.json')) as h: NAMED[0] = clean_name(json.load(h).get('name', '').encode()); return NAMED[0]
    except PermissionError: return NAMED[0]
    except (OSError, ValueError, AttributeError): return ''
def own_wish():
    """user/friend.txt: does the host want their friends with or against them? Nothing chosen: with."""
    try:
        with open(os.path.join(os.path.dirname(os.environ.get('D1_PLAYERFILE') or 'user/x'), 'friend.txt'), encoding='utf-8') as h: return h.read(20).strip() or 'with'
    except (OSError, ValueError): return 'with'
COLLECTS = [0, False]
def collects():
    """This star: does it write down how people play, for the bots (lessons.py)? Looked at every ten seconds."""
    if time.time() - COLLECTS[0] > 10:
        try: import lessons; COLLECTS[:] = time.time(), lessons.collects()
        except Exception: COLLECTS[:] = time.time(), False
    return COLLECTS[1]
def own_yes():
    """user/play.txt: may this person's matches be written down for the bots, on a star that does that (lessons.py)? Without the file yes; with it only if yes stands in it."""
    try:
        with open(os.path.join(os.path.dirname(os.environ.get('D1_PLAYERFILE') or 'user/x'), 'play.txt'), encoding='utf-8-sig') as h: return 'yes' if h.read(20).strip().lower() == 'yes' else 'no'
    except FileNotFoundError: return 'yes'
    except (OSError, ValueError): return 'no'
def clean_name(b): return ''.join(c for c in b[:60].decode('utf-8', 'ignore') if c.isprintable() and c < '\ue000').strip()[:15]      # it comes from another PC: letters only
def newest():
    """When the kit was packed: beside us in a guest's folder, in friend-kit on the PC that hosts."""
    d = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for f in (os.path.join(d, 'kit.txt'), os.path.join(d, 'friend-kit', 'kit.txt')):
        try:
            with open(f, encoding='utf-8') as h: return re.sub('[^0-9A-Z-]', '', h.read())[:16]
        except (OSError, ValueError): pass
    return ''
KIT = newest()
def stamp(): return ''.join(chr(0xe000 + ord(c) - 32) for c in f'{os.environ.get("D1_SPEAKS") or SPEAKS} {KIT}').encode()      # goes behind the name, in letters that clean_name takes away: a kit from before does not notice it
def version(b):
    """(what it speaks, when it was packed), or (0, ''): from before 27 Dec 2026."""
    t = ''.join(chr(ord(c) - 0xe000 + 32) for c in b.decode('utf-8', 'ignore') if '\ue000' <= c < '\ue040').split(' '); return (int(t[0]), t[1] if len(t) > 1 else '') if t[0].isdigit() else (0, '')
def invitation(where, code, tag='D1J'): d = f'{SPEAKS} {where} {code}'.encode(); return tag + '-' + base64.b32encode(d + struct.pack('>I', zlib.crc32(d))).decode().rstrip('=')      # address, code and version in one word, and a sum: half of it copied is noticed at once (the idea is Project Tiger's, d1-launcher)
def invited(text, tag='D1J'):
    """What stands in an invitation somewhere in this text: (address, code). None: there is none. ValueError, with words for the person: it is damaged or of another version."""
    m = re.search(tag + r'-([A-Z2-7\s]+)', text.upper()[:2000])
    if not m: return None
    l = m[1].split(); speaks = None
    for n in range(1, len(l) + 1):      # a chat may break it into lines, and a word may follow it
        x = ''.join(l[:n])
        try:
            b = base64.b32decode(x + '=' * (-len(x) % 8)); d = b[:-4]
            if struct.pack('>I', zlib.crc32(d)) == b[-4:]: speaks, where, code = d.decode().split(' '); break
        except ValueError: pass
    if not speaks: raise ValueError(f'This {"invitation" if tag == "D1J" else "answer"} is not whole. Copy all of it, from {tag}- to the end.')
    if PARTY and speaks != str(SPEAKS): raise ValueError('This is from ' + ('a newer version of the game. Close the game and start it again: it updates itself.' if speaks.isdigit() and int(speaks) > SPEAKS else 'an older version of the game: the other one has to close the game and start it again.'))
    if int(speaks) != SPEAKS: raise ValueError('This invitation is from ' + ('a newer version: ask the host for the new friend-kit.zip and unpack it over this folder.' if int(speaks) > SPEAKS else 'an older version: the host has to update, or it is an old invitation.'))
    return where, code
def call(where, port, code, name, has):
    """Dial. Gives (wire, does the other side still know us, what it has got, the numbers it gave out: ours first)."""
    if dark(): raise OSError('dark')
    who = hashlib.sha256(os.environ.get('D1_WHO', name.hex()).encode()).digest()[:16]
    for again in (True, False):
        c = dial(where, port); w = None
        try: w = Wire(c, code, True); w.send(name + struct.pack('>Q', has) + who + bytes((int(os.environ.get('D1_WANT') or 0),)) + own_name().encode() + stamp()); b = w.read(); break
        except (InvalidTag, ConnectionError, OSError, struct.error) as e:
            c.close()
            if again and HOW[0] == 'tcp' and not isinstance(e, InvalidTag) and 'D1_VIA' not in os.environ:      # a tunnel for UDP takes the TCP call as well, and hangs up: then over UDP
                HOW[0] = 'udp'
                try: pipe_to(where, port, 2).close(); continue
                except OSError: HOW[0] = ''
            elif HOW[0] == 'udp' and isinstance(e, OSError): HOW[0] = ''
            if w and isinstance(e, (InvalidTag, ConnectionError)): raise PermissionError('not let in') from e      # it said good day and hung up when it had seen our code
            raise ConnectionError('it hung up') if isinstance(e, ConnectionError) else TimeoutError('no answer') from e      # a tunnel answers for a host that is not there
    if b[0] == 2: c.close(); raise Full('full')
    if b[0] == 3: c.close(); raise Other(version(b[9:])[0])
    given, _, person = b[9:].partition(b'\0') if b[0] == 0 else (b'', b'', b''); HOST[0], HOST[1] = clean_name(person), version(person)
    return w, b[0] == 1, struct.unpack('>Q', b[1:9])[0], tuple(given)
HOST = ['', (0, '')]      # the name of the one we dialled, and their version
class Other(OSError):
    """The two versions do not fit."""
def reason(e):
    """Why nobody answers, and whose turn it is."""
    if isinstance(e, socket.gaierror): return 'there is no such address: is it typed right, and is this PC on the internet?'
    if getattr(e, 'winerror', 0) == 10013: return 'this PC itself does not let us out: its firewall or a VPN stops Python'
    if isinstance(e, ConnectionError): return 'that PC is there, but nobody hosts at the moment: the host starts PLAY WITH FRIENDS'
    return 'no answer. Does the host have PLAY WITH FRIENDS open? If so, their firewall may keep Python shut (they allow it once when Windows asks), or the address is an old one'
def join(where, port, mine, theirs, code):
    tries = 0; told = None; friends = Friends(); fit = True
    def redial(k):
        n = k.halt()
        try: w, known, has, _ = call(where, port, code, k.name, n)
        except OSError: return time.sleep(.4)
        if known: k.peer = w.c.getpeername(); k.attach(w, has); say('the connection broke and is back, the match goes on')
        else: w.close(); k.close()
    while True:
        try:
            name = secrets.token_bytes(16)
            try: w, _, _, given = call(where, port, code, name, 0)
            except Full: say('all places are taken there'); time.sleep(6); continue
            except PermissionError: say('it answers, but did not let us in: this code is not the right one. It is new when the host has started again: ask for the invitation of today'); time.sleep(4); continue
            except Other as e: return say('THE VERSIONS DO NOT FIT: ' + ('the host has a newer one. Ask them for the new friend-kit.zip and unpack it over this folder' if e.args[0] > SPEAKS else 'the host has an older one and has to update'))
            if fit and (HOST[1][0] == 0 or KIT and HOST[1][1] and HOST[1][1] != KIT): fit = False; say(f'the host has another version ({HOST[1][1] or "older"}, this kit is {KIT or "not marked"}): it may work, but if anything is odd get the same one')
            if given: mine, theirs = given[:1], given[1:]
            if told not in (None, mine[0]): w.close(); say('the other PC gave us another number: start again'); return      # the running game keeps its number for life
            u = socket.socket(w.c.family, socket.SOCK_DGRAM); u.bind(('', 0)); u.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1 << 20); k = Link(w, True, mine, theirs, u, w.c.getpeername(), name); k.redial = redial
            def post(u=u, k=k):
                while k.up:
                    try: d, a = u.recvfrom(4096)
                    except ConnectionResetError: continue
                    except OSError: return
                    try: k.arrived(d, a)
                    except (OSError, *ODD): pass
            threading.Thread(target=post, daemon=True).start(); tries = 0; say('connected to the other PC'); told or say('you are player', mine[0]); told = mine[0]; os.environ['D1_WANT'] = str(told); person = HOST[0]; which = hashlib.sha256(b'host ' + person.encode()).digest()[:16]; friends.seen(which, person, True); k.run(); friends.seen(which, person, False); u.close(); say('connection lost, trying again: the host has closed the game, or the line is down. When they are back it goes on by itself;', dict(k.count))
        except OSError as e:
            tries += 1; tries % 5 == 1 and say('not connected yet:', reason(e))
        time.sleep(1)
class Hole:
    """A guest's one UDP socket: the question for our own address, every try to get through and the match itself go through the same door of the router, because only that door is open to the host."""
    def __init__(s, port):
        try: s.u = both(socket.SOCK_DGRAM, port)
        except OSError: s.u = both(socket.SOCK_DGRAM, 0)
        s.u.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1 << 20); s.pipes, s.link, s.known = {}, None, {}; s.stun = Stun(s.u); threading.Thread(target=s.read, daemon=True).start()
    def read(s):
        while True:
            try: d, a = s.u.recvfrom(4096)
            except ConnectionResetError: continue
            except OSError: return
            try:
                if s.stun.came(d): continue
                if d[:4] == MARK: p = s.pipes.get(d[4:12]); len(d) >= 17 and p and (p.greeted or setattr(p, 'peer', a), p.came(*struct.unpack('>BI', d[12:17]), d[17:]))
                elif s.link: s.link.arrived(d, a)
            except (OSError, *ODD): pass
    def pipe(s, a): p = Pipe(os.urandom(8), lambda b: s.u.sendto(b, p.peer), toward(s.u, a), s.u.family); s.pipes[p.cid] = p; return p
def places(where):
    """Of an invitation: [(host, port, kind)]. kind '': at home, by TCP and UDP; '=': a tunnel, or a port that is open; '~': as a STUN server saw it, open only when both sides knock."""
    o = []
    for x in where.split(',')[:8]: k = x[:1] if x[:1] in '=~' else ''; h, _, p = x[len(k):].rpartition(':') if ':' in x else (x[len(k):], '', '31200'); h and p.isdigit() and 0 < int(p) < 65536 and o.append((h, int(p), k))
    return o
def knock_at(hole, l, code, hello, wait=8, gather=.7, stop=lambda: False):
    """Every way at once, by every address a name has, IPv6 and IPv4: the first ones to a tunnel may lead to its next station and the others round the world (27 Dec 2026: 11 ms and 262 ms). At home TCP is taken at once; of the others the one with the shortest there-and-back,
    after waiting a little for more once one has answered. -> (wire, its first word); wire.kind says which sort of place it was"""
    got, errors, done = queue.Queue(), [], threading.Event(); start = time.time(); open_ = []
    def tcp(i, h, p):
        try: c = socket.create_connection((h, p), 5); got.put((i, 'tcp', c)); done.is_set() and c.close()
        except OSError as e: got.put((i, 'no', e))
    def udp(i, h, p):
        a = hole.known.get((h, p)) if gather < .5 else None                                     # a broken line: no time for asking names again
        try: a = a or list(dict.fromkeys(x[4][:2] for x in socket.getaddrinfo(h, p, 0, socket.SOCK_DGRAM) if x[0] == socket.AF_INET or hole.u.family == socket.AF_INET6 and not x[4][3]))[:6]
        except OSError as e: return got.put((i, 'no', e))
        if not a: return got.put((i, 'no', TimeoutError('no address we can use')))
        hole.known[h, p] = a; got.put((i, 'more', len(a) - 1)); [threading.Thread(target=one, args=(i, x), daemon=True).start() for x in a]
    def one(i, a):
        q = hole.pipe(a); t = time.perf_counter()
        while not (done.is_set() or q.over or q.greeted):
            q.out(SYN)
            with q.c: q.greeted or q.c.wait(.2)
        q.took = time.perf_counter() - t
        if q.greeted and not done.is_set(): got.put((i, 'udp', q))
        else: q.close(); hole.pipes.pop(q.cid, None)
    ways = [(f, i, h, p) for i, (h, p, k) in enumerate(l) for f in ((tcp, udp) if not k else (udp,)) if os.environ.get('D1_VIA', f.__name__) == f.__name__]; [threading.Thread(target=f, args=x, daemon=True).start() for f, *x in ways]; left = len(ways); refused = None; first = 0
    try:
        while left > 0 and time.time() - start < wait and not stop():
            try: open_.append(got.get(timeout=.01))
            except queue.Empty: pass
            for x in [x for x in open_ if x[1] == 'no']: open_.remove(x); errors.append(x[2]); left -= 1
            for x in [x for x in open_ if x[1] == 'more']: open_.remove(x); left += x[2]
            open_.sort(key=lambda x: (x[1] != 'tcp', x[1] == 'udp' and x[2].took)); first = first or bool(open_) and time.time()
            if not open_ or open_[0][1] == 'udp' and left > len(open_) and time.time() - first < gather: continue
            i, k, c = open_.pop(0); left -= 1; w = None
            try: w = Wire(c, code, True); w.kind = l[i][2]; w.send(hello); return w, w.read()
            except (InvalidTag, OSError, struct.error) as e:
                c.close(); errors.append(e)
                if w and isinstance(e, (InvalidTag, ConnectionError)) and (k == 'udp' or l[i][2] == '' and len(l) == 1): refused = e      # it said good day and hung up when it had seen our code
    finally:
        done.set()
        for x in open_: x[1] in ('tcp', 'udp') and x[2].close()
        while not got.empty(): x = got.get(); x[1] in ('tcp', 'udp') and x[2].close()      # 'more' and 'no' are only words: up to v0.1.3 a late 'more' ended a line that had just come about
        for q in [q for q, p in list(hole.pipes.items()) if p.over]: hole.pipes.pop(q, None)
    if refused: raise PermissionError('not let in') from refused
    raise next((e for e in errors if isinstance(e, socket.gaierror)), None) or next((e for e in errors if not isinstance(e, TimeoutError)), None) or TimeoutError('no answer')
def join_party(l, code, me, hole):
    """The guest's side with a party. Ends by itself only when trying on makes no sense, and says why."""
    friends, who = Friends(), hashlib.sha256(os.environ['D1_WHO'].encode()).digest()[:16]; now = dict(state='joining', why=''); link = [None]; star = os.environ.get('D1_STAR') == '1'; hold = [False]      # star: the lasting line to one: never given up, and quietly. hold: a match without it runs on this PC, it must not come in between
    said = ['']
    def hello(name, has): said[0] = own_name(); return name + struct.pack('>Q', has) + who + bytes((me,)) + said[0].encode() + stamp()
    wish = [{}]
    def told_name(k):
        """Our person has another name now: a star that lets them have one hears it."""
        n = own_name()
        if k.star and n and n != k.__dict__.setdefault('says', said[0]): k.frame(TEAM, 0, json.dumps(dict(do='name', n=n)).encode()); k.says = n
    def bring(k):
        """Our own bots for a party whose host has no game: told to such a host only, again when something about them changes, and now and then."""
        x = dict(wish[0], friend=own_wish(), fits=True, deals='yes', skill=SKILL) if k.carrier is not None and wish[0].get('bots') else dict(bots=0)
        if k.star and k.star['asks']: x['write'] = own_yes()      # to a star that collects only
        was, at = k.__dict__.get('said', (dict(bots=0), 0))
        if x != was or x['bots'] and time.time() - at > 5: k.said = x, time.time(); k.frame(CARRY, 0, json.dumps(x).encode())
    def lent(k, x): l = tuple(n for n in HELPERS if n in x['numbers']) if wish[0].get('bots') else (); l != k.lent and k.lend(l)
    def news():
        while True:
            k = link[0]; x = dict(now, public=hole.stun.me(), nat=hole.stun.kind(), carry=dict(by=k.carrier, mine=bool(k.lent), numbers=list(k.lent), own=bool(k.star and k.star['own'])) if k and k.up and k.carrier is not None else None)
            try: k and k.up and (bring(k), told_name(k))
            except OSError: pass
            if k and k.up: ms = round(k.trip * 1000); x.update(ways={k.theirs[0]: k.way}, person=k.theirs[0], friend=k.wish, star=k.star, on=[[n, (k.roster.get(n) or ('', 0))[0] or (HOST[0] if n == k.theirs[0] else ''), ms and ms + (k.roster.get(n) or ('', 0))[1]] for n in sorted(list(k.open))], taken=sorted(k.taken))
            tell(**x); time.sleep(.5)
    def order(x):
        if x[0] == 'bye': k = link[0]; k and k.up and k.farewell(); os._exit(0)
        elif x[0] == 'hold' and len(x) == 2: hold[0] = x[1] == '1'
        elif x[0] == 'team' and len(x) == 2 and (k := link[0]) and k.up and k.star:
            try: k.frame(TEAM, 0, json.dumps(json.loads(x[1])).encode())
            except (OSError, ValueError): pass
        elif x[0] == 'carry' and len(x) == 2:
            try: y = json.loads(x[1]); wish[0] = y if isinstance(y, dict) else {}
            except ValueError: pass
        elif x[0] == 'logs' and len(x) == 2 and (k := link[0]) and k.up:
            def off(k=k, f=x[1]):      # beside the other orders: a report with a picture takes some seconds
                try: logbox.send(lambda b: k.frame(LOGS, 0, b), f)
                except OSError: pass
            threading.Thread(target=off, daemon=True).start()
    def end(state, why, **k): now.update(state=state, why=why, **k); tell(**now); time.sleep(.3); os._exit(0)
    def redial(k):
        if not turn.acquire(blocking=False): return                                               # just moving over to the direct way
        try: again(k)
        finally: turn.release()
    def again(k):
        n = k.halt()
        try: w, b = knock_at(hole, l, code, hello(k.name, n), 6, .25)
        except PermissionError:
            k.count['not let in'] += 1
            if k.count['not let in'] >= 2: k.close()      # the code or key is no longer good
            return time.sleep(.4)
        except OSError: return time.sleep(.4)
        if b[0] == 1: k.peer = peer(w); k.way = way(w); k.quiet = QUIET; k.attach(w, struct.unpack('>Q', b[1:9])[0]); say('the connection broke and is back, the match goes on')
        else: w.close(); k.close()
    peer = lambda w: w.c.peer if isinstance(w.c, Pipe) else toward(hole.u, w.c.getpeername()[:2])
    turn = threading.Lock()
    def way(w):
        if w.kind: return dict([('=', 'tunnel'), ('~', 'direct')])[w.kind]
        x = ipaddress.ip_address(peer(w)[0].split('%')[0]); return 'line' if (getattr(x, 'ipv4_mapped', None) or x).is_global else 'home'
    def shorter(k):
        """While the line goes a long way round: ask the host where they are, tell where we are, both knock at once. Nobody has to do anything for it. Gently: at once, after 5, 20 and 60 seconds, then every five minutes; later each time a direct line has died on us."""
        waits = (0, 5, 15, 40, 300); i = 0; at = time.time(); was = k.way
        while k.up:
            time.sleep(.2)
            if k.way != was:
                if was == 'direct': k.count['direct line died'] += 1; i = min(4, 1 + k.count['direct line died']); at = time.time() + waits[i]
                was = k.way
            if k.way not in ('tunnel', 'line') or time.time() < at or not k.wire or not getattr(k, 'shows', False): continue
            try: direct(k)
            except (OSError, *ODD, InvalidTag): pass
            i = min(4, i + 1); at = time.time() + waits[i]; was = k.way
    def direct(k):
        e = time.time() + 4
        while not hole.stun.kind() and hole.stun.AT and time.time() < e: time.sleep(.1)
        k.where = None; e = time.time() + 3; t = 0
        while k.where is None and time.time() < e:
            if time.time() - t > 1.5: t = time.time(); k.frame(WHERE, 0, json.dumps(outside(hole.u, hole.stun)).encode())
            time.sleep(.05)
        l = [hole.pipe(a) for a in k.where or ()]; e = time.time() + 6; best = None
        try:
            while l and time.time() < e and not any(p.greeted for p in l): [p.out(SYN) for p in l]; time.sleep(.2)
            for p in [p for p in l if p.greeted]:
                x = []
                for _ in range(5):      # its delay, as exactly as that of the line we have
                    t = time.monotonic(); p.out(SYN)
                    with p.c:
                        while p.heard <= t and time.monotonic() - t < 1: p.c.wait(.1)
                    x.append(time.monotonic() - t if p.heard > t else 9)
                x = sorted(x)[2]; best = min(best or (9, 0, p), (x, id(p), p))
            slow = k.middle() or (k.wire.c.trip if k.wire and isinstance(k.wire.c, Pipe) else 9)
            if not best or best[0] > max(slow - .01, slow * .85): return
            w = Wire(best[2], code, True)                                                      # up to here the old line goes on as it was
            with turn:
                if not k.up: return
                n = k.halt()
                try:
                    w.c.settimeout(3); w.send(hello(k.name, n)); b = w.read()
                    if b[0] != 1: w.close(); return
                except (OSError, InvalidTag, struct.error): w.close(); return                    # back by the way we came (redial)
                k.peer = w.c.peer; k.way = 'direct'; k.quiet = min(QUIET, 2.5); k.attach(w, struct.unpack('>Q', b[1:9])[0]); best[2].stays = True
        finally: [(p.close(), hole.pipes.pop(p.cid, None)) for p in l if not hasattr(p, 'stays')]
    orders(order); threading.Thread(target=news, daemon=True).start(); no = miss = 0; since = time.time(); long = 600
    while star or time.time() - since < long:
        if hold[0]: time.sleep(.3); continue
        try:
            name = os.urandom(16); w, b = knock_at(hole, l, code, hello(name, 0), stop=lambda: hold[0]); no = miss = 0
            if b[0] == 3: end('failed', 'versions', newer=version(b[9:])[0] > SPEAKS)
            if b[0] == 2: w.close(); now.update(why='twice' if b[9:] == b'twice' else 'full'); time.sleep(5); continue
            given, _, person = b[9:].partition(b'\0')
            if b[0] or not given: w.close(); time.sleep(1); continue
            if given[0] != me: w.close(); end('again', '', number=given[0])
            if not (theirs := tuple(n for n in given[1:] if 0 < n <= numbering.MOST and n != me)) or theirs[0] != given[1]: w.close(); end('failed', 'code')      # no host of ours says such numbers
            HOST[0], HOST[1] = clean_name(person), version(person); u = hole.u; k = Link(w, True, given[:1], theirs, u, peer(w), name); k.redial = redial; k.way = way(w); k.logs = lambda d: logbox.taught(d) or now.update(logs=logbox.arrived(d)); k.carry = lambda x: lent(k, x); hole.link = link[0] = k; threading.Thread(target=shorter, args=(k,), daemon=True).start()
            now.update(state='joined', why=''); say('connected to the other PC'); which = hashlib.sha256(b'host ' + HOST[0].encode()).digest()[:16]; friends.seen(which, HOST[0], True); k.run(); friends.seen(which, HOST[0], False)
            now.update(state='joining', why='stopped' if k.bye else 'lost'); link[0] = hole.link = None; say('the host has stopped' if k.bye else 'connection lost', dict(k.count)); since = time.time(); long = 3600
        except PermissionError:
            no += 1
            if no >= 3: end('failed', 'code')
        except OSError as e: miss += 1; now['why'] = now['why'] if now['why'] in ('stopped', 'lost') else 'address' if isinstance(e, socket.gaierror) else 'nobody' if isinstance(e, ConnectionError) else 'silent'
        time.sleep(min(20, 1 + miss) if star else 1)      # a star that is away: less and less often, every 20 to 30 seconds at last
    end('failed', now['why'] or 'silent')
def todays(f):
    """The code of this evening, 12 hours the same: when the host's game stops and starts again, the friends' PCs come back by themselves instead of asking for a new invitation. Delete the file to shut everybody out."""
    keep = True
    try:
        with patient.look(f) as h: at, code = h.read().split()
        if 0 <= time.time() - int(at) < 43200 and re.fullmatch(f'[{LETTERS}]{{5}}(-[{LETTERS}]{{5}}){{3}}', code): return code
    except PermissionError: keep = False      # refused: a code for this time only, the file stays
    except (OSError, TypeError, ValueError): pass
    code = '-'.join(''.join(secrets.choice(LETTERS) for _ in range(5)) for _ in range(4))
    try:
        if f and keep: open(f, 'w', encoding='utf-8').write(f'{int(time.time())} {code}')
    except OSError: pass
    return code
def main():
    sys.stdout.reconfigure(errors='replace'); o = dict(x.split('=', 1) for x in sys.argv[1:] if '=' in x); a = [x for x in sys.argv[1:] if '=' not in x]
    if PARTY and a == ['join']: a += [os.environ['D1_AT'], os.environ['D1_CODE']]      # not on the command line, where every program on this PC can read it
    if len(a) == 2 and a[0] == 'invite': return print(invitation(a[1], os.environ['D1_CODE'].strip()))
    if not a or a[0] not in ('host', 'join') or a[0] == 'join' and len(a) < 3: sys.exit(__doc__)
    if PARTY and a[0] == 'join': prove(); return join_party(places(a[1]), a[2], int(os.environ['D1_ME']), Hole(int(o.get('HOLE', 0))))
    port = int(o.get('PORT', 31200)); h = a[0] == 'host'; mine, theirs = numbers(o.get('MINE', '1-6' if h else '7')), numbers(o.get('THEIRS', '7-11,26-31' if h else '1-6'))
    prove()
    try:
        if h:
            code = os.environ.get('D1_CODE') or todays(os.environ.get('D1_CODEFILE')); PARTY or say('CODE for the other PC:', code); host(port, mine, theirs, [x for x in (code, os.environ.get('D1_CODE2')) if x], int(o.get('ALSO', 0)))
        else: join(a[1], port, mine, theirs, a[2])
    except KeyboardInterrupt: pass
if __name__ == '__main__': main()
