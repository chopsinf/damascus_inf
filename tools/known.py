# SPDX-License-Identifier: GPL-2.0-or-later
"""What has been learned about the ground of a map, kept so that nobody has to work it out again. Two small files per map in user/bots:
  MAP.walks  the person's own rows out of every recording (time, place, health, floor, shots): all that learning reads of logs/you/MAP-*.rec, to the last digit, in about a fiftieth of the room. Only grows. A recording that is moved away stays learned.
  MAP.known  the finished ground (cells, steps, jumps, lanes), ready to load. It may be deleted at any time: it is made anew from MAP.walks and server/data/paths/MAP.net.
A new recording is learned on top of what is there, not from the start. KNOWN=0: as before, everything from the recordings each time.
known.py [MAP..]: brings these files up to date and says what is in them."""
import sys, os, glob, json, zlib, lzma, time, struct, collections; from array import array
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import ground, netpack
LIVE = 120      # seconds: a recording touched since then is still being written
def crc(f):
    try:
        with open(f, 'rb') as h: return zlib.crc32(h.read())
    except OSError: return 0
def put(f, blocks):
    """All of a file or nothing: two programs may write the same one at once (the six more of 6v6 have heads of their own)."""
    t = f'{f}.{os.getpid()}'
    try:
        os.makedirs(os.path.dirname(f), exist_ok=True)
        with open(t, 'wb') as h:
            for head, body in blocks: j = json.dumps({**head, 'len': len(body)}).encode(); h.write(struct.pack('<I', len(j)) + j + body)
        os.replace(t, f); return True
    except OSError:
        try: os.remove(t)
        except OSError: pass
        return False
def blocks(f):
    """[(head, body)] of such a file; nothing if there is none or it is damaged."""
    l = []; at = 0
    try:
        with open(f, 'rb') as h: b = h.read()
        while at < len(b):
            n, = struct.unpack_from('<I', b, at); head = json.loads(b[at + 4:at + 4 + n]); at += 4 + n; body = b[at:at + head['len']]; at += head['len']
            if len(body) != head['len']: return []
            l.append((head, body))
    except (OSError, ValueError, struct.error, KeyError): return []
    return l
# --- the person's rows of a recording
def stamp(f):
    with open(f, 'rb') as h: n = h.seek(0, 2); h.seek(max(0, n - 4096)); return [n, zlib.crc32(h.read())]
def own(f):
    """[(time, x, y, z, health, floor 0 1 or 2: not known, shots)], all in whole hundredths but the last two."""
    l = []
    for x in open(f, encoding='utf-8'):
        v = x.split()
        if len(v) < 11 or v[0][0] == '#' or v[1] != '0': continue
        r = [round(float(y) * 100) for y in (v[0], *v[2:5], v[7])]
        if any(a / 100 != float(y) for a, y in zip(r, (v[0], *v[2:5], v[7]))): raise ValueError('finer than a hundredth')      # then it is not packed, but read as it is
        l.append((*r, '01'.find(v[8]) if v[8] in '01' else 2, int(v[10])))
    return l
def pack(l):
    """Column by column, each as the step from the row before: people move evenly, so that packs well."""
    return lzma.compress(b''.join(array('q', [a - b for a, b in zip(c, (0, *c))]).tobytes() for c in zip(*l)), preset=6)
def unpack(b):
    a = array('q'); a.frombytes(lzma.decompress(b)); n = len(a) // 7; c = []
    for i in range(7):
        t = 0; o = []
        for x in a[i * n:i * n + n]: t += x; o.append(t)
        c.append(o)
    return [(t / 100, (x / 100, y / 100, z / 100), h / 100, f, s) for t, x, y, z, h, f, s in zip(*c)]
class Walks:
    """Every recording of a map by name: rows(name). Takes in what is new in logs/you."""
    def __init__(s, name, folder=None, recs=None):
        s.file = os.path.join(folder or os.path.join(R, 'user', 'bots'), name + '.walks'); s.has = {h['rec']: (h, b) for h, b in blocks(s.file)}; s.raw = {}; new = False
        for f in sorted(glob.glob(os.path.join(recs or os.path.join(R, 'logs', 'you'), name + '-*.rec'))):
            n = os.path.basename(f)[:-4]
            try:
                k = stamp(f)
                if n in s.has and s.has[n][0]['stamp'] == k: continue
                if n in s.has and s.has[n][0]['stamp'][0] > k[0]: continue      # cut short since: what was learned stays
                if time.time() - os.path.getmtime(f) < LIVE: s.raw[n] = f; continue
                l = own(f); s.has[n] = ({'rec': n, 'stamp': k, 'rows': len(l)}, pack(l) if l else b''); new = True
            except (OSError, ValueError): s.raw[n] = f
        if new: put(s.file, [s.has[n] for n in sorted(s.has)])
        s.names = sorted({*s.has, *s.raw})
    def rows(s, n):
        if n in s.raw: return [(a / 100, (x / 100, y / 100, z / 100), h / 100, f, k) for a, x, y, z, h, f, k in own(s.raw[n])]
        h, b = s.has[n]; return unpack(b) if b else []
    def lives(s, n):
        """As ground.from_record gives them."""
        return ground.lives([(t, p, f == 1, 0) for t, p, h, f, k in s.rows(n) if f < 2]) if n not in s.raw else ground.from_record(s.raw[n])
# --- the finished ground
def freeze(g):
    """Bytes of a ground: columns of numbers, cells in their order."""
    C = [g.cells[i] for i in range(g.next)]; o = []
    def add(t, l): b = array(t, l).tobytes(); o.append(struct.pack('<cI', t.encode(), len(b)) + b)
    q = [round(x * 100) for c in C for x in c.p]; fine = any(a / 100 != x for a, x in zip(q, (x for c in C for x in c.p)))
    add('d' if fine else 'i', [x for c in C for x in c.p] if fine else q); add('I', [c.n for c in C]); add('B', [len(c.out) for c in C]); add('H' if g.next < 65536 else 'I', [j for c in C for j in c.out])
    L = [(i, j, *v) for i, c in enumerate(C) for j, v in c.leap.items()]; add('I', [x for l in L for x in l[:2]]); add('d', [x for l in L for x in l[2:]])
    lv = g.level if g.level is not None else (); add('B', [(i in g.good) + 2 * (i in g.walk) + 4 * (i in lv) + 8 * (i in g.isle) for i in range(g.next)]); add('I', list(g.lane or ())); add('d', list((g.lane or {}).values()))
    return zlib.compress(b''.join(o), 6)
NONE = {}
def thaw(g, b, learn=False):
    """The other way. learn: it will be added to, so steps are sets; else they are lists that never change, half as big."""
    b = zlib.decompress(b); at = 0; A = []
    while at < len(b): t, n = struct.unpack_from('<cI', b, at); at += 5; a = array(t.decode()); a.frombytes(b[at:at + n]); at += n; A.append(a)
    p, N, k, out, l, v, F, li, lv = A; p = [x / 100 for x in p] if p.typecode == 'i' else p.tolist(); out = out.tolist(); at = 0; Cell, cells, col, fl = ground.Cell, g.cells, g.col, ground.math.floor
    for i, (x, y, z, n, m) in enumerate(zip(p[::3], p[1::3], p[2::3], N, k)):
        w = out[at:at + m]; at += m; cells[i] = Cell((x, y, z), n, set(w) if learn else tuple(w), {} if learn else NONE); col[fl(x), fl(y)].append(i)
    for i, j, a, c in zip(l[::2], l[1::2], v[::2], v[1::2]):
        if cells[i].leap is NONE: cells[i].leap = {}
        cells[i].leap[j] = (a, c)
    g.next = len(cells); g.good = {i for i, f in enumerate(F) if f & 1}; g.walk = {i for i, f in enumerate(F) if f & 2}; g.isle = {i for i, f in enumerate(F) if f & 8}; g.level = None if learn else {i for i, f in enumerate(F) if f & 4}; g.lane = dict(zip(li, lv)) if li else g.lane; return g
def base(name): c = [crc(os.path.join(R, *p)) for p in (('tools', 'ground.py'), ('server', 'data', 'paths', name + '.net'), ('server', 'data', 'zones', name + '.json'))]; c[1] = c[1] or netpack.check(name); return c      # another way of learning, another net: from the start
def load(name, folder=None, recs=None, say=None):
    """The same ground as ground.fresh(name)."""
    W = Walks(name, folder, recs); f = os.path.join(folder or os.path.join(R, 'user', 'bots'), name + '.known'); B = {h['part']: (h, b) for h, b in blocks(f)}; h = B['ready'][0] if 'ready' in B else {}; b = base(name)
    want = [[n, W.has[n][0]['stamp']] for n in W.names if n not in W.raw]; L = crc(os.path.join(R, 'server', 'data', 'paths', name + '.lanes')); how = 'ready'
    if not W.raw and h.get('base') == b and h.get('recs') == want and h.get('lanes') == L:
        g = thaw(ground.Ground(name), B['ready'][1]); g.trust, g.netted, g.refused = h['trust'], h['netted'], h['refused']; g.lane = g.lane if g.lane is not None or not h['laned'] else {}; say and say(how); return g.edges()
    done = h.get('recs', []); G = [None, None]
    if h.get('base') == b and done == want[:len(done)] and done and 'walked' in B and (h['net'] is False or 'net' in B): 
        how = 'added'; G = [thaw(ground.Ground(name), B[k][1], True) if k in B else None for k in ('walked', 'net')]; G[0].refused = h['walked_refused']
        if G[1]: G[1].netted = True; G[1].refused = h['refused']
    else: how = 'from the start'; done = []; G = [ground.Ground(name), ground.from_net(name)]
    def learn(names):
        for n in names:
            for l in W.lives(n): [x.learn(l) for x in G if x]
        G[0].finish(); G[1] = G[1] if len(G[0].good) < 3000 else None
        if G[1] and (W.names or how == 'added'): G[1].finish()
    known = {n for n, _ in done}; first = [n for n in W.names if n not in W.raw and n not in known]; learn(first)
    def pick(): return G[1] if G[1] and len(G[1].good) > len(G[0].good) else G[0]
    g = pick(); parts = [({'part': k}, freeze(x)) for k, x in (('walked', G[0]), ('net', G[1])) if x and want]
    if not W.raw or first: 
        g.lanes(); g.level = None; g.edges(()); g.level = set(g.goals)
        put(f, [({'part': 'ready', 'base': b, 'recs': want, 'lanes': L, 'trust': g.trust, 'laned': g.lane is not None, 'netted': g.netted, 'refused': g.refused, 'walked_refused': G[0].refused, 'net': G[1] is not None}, freeze(g)), *parts])
    if W.raw:                                                                             # a recording that is being written: on top, not kept yet
        for x in G:
            if x: x.level = x.lane = None
        learn([n for n in W.names if n in W.raw]); g = pick(); g.lanes()
    say and say(how); return g.edges()
if __name__ == '__main__':
    for m in sys.argv[1:] or sorted(os.path.basename(f)[:-4] for f in glob.glob(os.path.join(R, 'server', 'data', 'paths', '*.net'))):
        t = time.perf_counter(); how = []; g = load(m, say=how.append); t = time.perf_counter() - t; z = lambda e: os.path.getsize(os.path.join(R, 'user', 'bots', m + e)) // 1024 if os.path.exists(os.path.join(R, 'user', 'bots', m + e)) else 0
        print(f'{m:24} {how[0]:15} {t * 1e3:4.0f} ms  cells {len(g.cells)} usable {len(g.good)} goals {len(g.goals)} lanes {len(g.lane or ())}  walks {z(".walks")} KB known {z(".known")} KB')
