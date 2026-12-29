# SPDX-License-Identifier: GPL-2.0-or-later
"""The nets of ways of all maps (server/data/paths/MAP.net, 21 MB of text, made by tools/net.py and tools/solid.py) in one small file, server/data/ground.bin (0.34 MB). Exact: text(MAP) gives the very bytes of the .net file,
but for the jumps tools/solid.py took out of a person's recordings and wrote at the end (13 in all): what goes to others holds nothing of anybody's play. ALL=1 keeps them.
A survey went out from one point in steps of a metre, so nearly everything follows from what came before: a cell lies beside an earlier one, a step goes to one of the eight neighbours, and there is a way back. Only what does not follow is written down, and Python's own lzma packs that.
netpack.py        packs server/data/paths/*.net and compares every map with its file
netpack.py look   what is in ground.bin
tools/ground.py takes MAP.net if it is there, and this file if not."""
import sys, os, glob, json, lzma, struct, zlib
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); PATHS = os.path.join(R, 'server', 'data', 'paths'); FILE = os.path.join(R, 'server', 'data', 'ground.bin'); MAGIC = b'D1GROUND1\n'
AROUND = [(100, 0), (-100, 0), (0, 100), (0, -100), (100, 100), (100, -100), (-100, 100), (-100, -100)]; LZ = [dict(id=lzma.FILTER_LZMA2, preset=9 | lzma.PRESET_EXTREME, lc=1, lp=0, pb=0)]
def zig(n): return n * 2 if n >= 0 else -n * 2 - 1
def zag(n): return n >> 1 if not n & 1 else -(n + 1 >> 1)
class Out:
    """Whole numbers, small ones in one byte, in streams of their own: like next to like packs best."""
    def __init__(s): s.s = [bytearray() for _ in range(9)]
    def put(s, k, n):
        b = s.s[k]
        while n > 127: b.append(n & 127 | 128); n >>= 7
        b.append(n)
    def get(s): return b''.join(struct.pack('<I', len(x)) + x for x in s.s)
class In:
    def __init__(s, b):
        s.s = []; at = 0
        while at < len(b): n, = struct.unpack_from('<I', b, at); s.s.append(b[at + 4:at + 4 + n]); at += 4 + n
        s.at = [0] * len(s.s)
    def get(s, k):
        b, i, n, h = s.s[k], s.at[k], 0, 0
        while b[i] > 127: n |= (b[i] & 127) << h; h += 7; i += 1
        s.at[k] = i + 1; return n | b[i] << h
class Walk:
    """What both sides know at any moment: the cells so far, and what may be expected of the next one."""
    def __init__(s): s.p = []; s.col = {}; s.from_ = 0
    def add(s, x, y, z): s.col.setdefault((x, y), []).append(len(s.p)); s.p.append((x, y, z))
    def height(s, x, y, i):
        """How high the floor there should be, seen from cell i beside it: as steep as it was up to i."""
        a = s.p[i]; back = [k for k in s.col.get((2 * a[0] - x, 2 * a[1] - y), ()) if abs(s.p[k][2] - a[2]) < 80]; return 2 * a[2] - s.p[back[0]][2] if back else a[2]
    def beside(s, i):
        """The cells round i, in the order the survey names them."""
        x, y, _ = s.p[i]; return [k for dx, dy in AROUND for k in s.col.get((x + dx, y + dy), ())]
def rise(w, i, j): return '%.2f' % max(0, (w.p[j][2] - w.p[i][2]) / 100)
def surveyed(b):
    """A .net file without the jumps out of recordings. The survey names its links in the order of the cells; the others stand behind the last one and begin again with a lower number."""
    l = b.split(b'\n')[:-1]; last = -1
    for i, x in enumerate(l):
        if x[:1] == b'c': continue
        a = int(x.split()[1])
        if a < last: assert all(y[:1] == b'l' for y in l[i:]); l = l[:i]; break
        last = a
    return b'\n'.join(l) + b'\n'
def pack(b):
    """The bytes of a .net file -> what does not follow by itself. ValueError: not such a file, it has to be kept as it is."""
    C, E = [], []
    for l in b.decode('ascii').split('\n')[:-1]:
        v = l.split(' ')
        if v[0] == 'c': C.append((*(round(float(q) * 100) for q in v[1:4]), int(v[4]), [k for k in (1, 2, 3) if v[k] == '-0.00']))
        elif v[0] in ('o', 'l'): E.append((v[0], int(v[1]), int(v[2]), v[3] if len(v) > 3 else ''))
        else: raise ValueError(l)
    o, w = Out(), Walk(); minus = [(i, k) for i, c in enumerate(C) for k in c[4]]; [o.put(0, n) for n in (len(C), len(E), len(minus))]; last = 0
    for i, k in minus: o.put(0, i - last); o.put(0, k); last = i      # -0.00 is not 0.00
    for x, y, z, n, _ in C:
        near = [i for dx, dy in AROUND for i in w.col.get((x - dx, y - dy), ())]; on = [i for i in near if i >= w.from_]; m = len(w.p)
        if on: i = min(on); o.put(1, i - w.from_ + 2); w.from_ = i
        elif near: i = max(near); o.put(1, 1); o.put(7, m - i)
        else: o.put(1, 0); [o.put(8, zig(a - b)) for a, b in zip((x, y, z), w.p[-1] if m else (0, 0, 0))]
        if near: o.put(2, AROUND.index((x - w.p[i][0], y - w.p[i][1]))); o.put(3, zig(z - w.height(x, y, i)))
        o.put(4, n); w.add(x, y, z)
    steps, odd, at = [[] for _ in C], [], 0
    for m, (k, i, j, r) in enumerate(E):
        if k == 'o': steps[i].append(j)
        else: odd.append((m - at, i, j, r)); at = m
    o.put(0, len(odd)); last = 0
    for m, i, j, r in odd: [o.put(0, n) for n in (m, zig(i - last), zig(j - i), 0 if r == rise(w, i, j) else round(float(r) * 100) + 1)]; last = i
    S = [set(l) for l in steps]
    for i in range(len(C)):
        for j in w.beside(i): o.put(5 if j < i else 6, int((j in S[i]) != likely(w, S, i, j)))
    b2 = lzma.compress(o.get(), lzma.FORMAT_RAW, filters=LZ)
    if unpack(b2) != b: raise ValueError('it does not come out as it went in')
    return b2
def likely(w, S, i, j): return i in S[j] if j < i else abs(w.p[j][2] - w.p[i][2]) < 60      # there is a way back; and level ground is walked
def unpack(b):
    s, w = In(lzma.decompress(b, lzma.FORMAT_RAW, filters=LZ)), Walk(); get = s.get; n, m, k = get(0), get(0), get(0); minus = set(); i = 0; T = []; S = []
    for _ in range(k): i += get(0); minus.add((i, get(0)))
    for a in range(n):
        k = get(1)
        if k:
            if k > 1: i = w.from_ = w.from_ + k - 2
            else: i = a - get(7)
            p = w.p[i]; dx, dy = AROUND[get(2)]; x, y = p[0] + dx, p[1] + dy; z = zag(get(3)) + w.height(x, y, i)
        else: x, y, z = (zag(get(8)) + q for q in (w.p[-1] if a else (0, 0, 0)))
        w.add(x, y, z); T.append('c %s %s %s %d' % (*('-0.00' if not q and (a, k) in minus else '%.2f' % (q / 100) for k, q in enumerate((x, y, z), 1)), get(4)))
    odd = {}; at = last = 0
    for _ in range(get(0)): at += get(0); i = last + zag(get(0)); j = i + zag(get(0)); r = get(0); odd[at] = f'l {i} {j} ' + ('%.2f' % ((r - 1) / 100) if r else rise(w, i, j)); last = i
    L = len(T)
    for i in range(n):
        S.append(set())
        for j in w.beside(i):
            if get(5 if j < i else 6) != likely(w, S, i, j):
                while len(T) - L in odd: T.append(odd[len(T) - L])
                S[i].add(j); T.append(f'o {i} {j}')
    while len(T) - L in odd: T.append(odd[len(T) - L])
    if len(T) != L + m: raise ValueError('damaged')
    return ('\n'.join(T) + '\n').encode('ascii')
HEAD = {}
def head():
    """{map: (where in the file, how long, check sum of the text)}"""
    if FILE not in HEAD:
        try:
            with open(FILE, 'rb') as h:
                if h.read(len(MAGIC)) != MAGIC: raise ValueError
                n, = struct.unpack('<I', h.read(4)); l = json.loads(h.read(n)); at = h.tell(); d = {}
            for k, z, c in l: d[k] = (at, z, c); at += z
            HEAD[FILE] = d
        except (OSError, ValueError, struct.error): return {}
    return HEAD[FILE]
def check(name):
    """The check sum of a map's text without unpacking it (what zlib.crc32 says of the .net file); 0: not here."""
    return head().get(name, (0, 0, 0))[2]
def text(name):
    """The bytes of MAP.net, or None."""
    if name not in head(): return None
    at, n, c = head()[name]
    with open(FILE, 'rb') as h: h.seek(at); b = unpack(h.read(n))
    if zlib.crc32(b) != c: raise ValueError(f'{name} in ground.bin is damaged')
    return b
def lines(name):
    """The lines of a map's net: from the file of its own, else from ground.bin. None: not known."""
    f = os.path.join(PATHS, name + '.net')
    if os.path.exists(f):
        with open(f, encoding='utf-8') as h: return h.read().splitlines()
    b = text(name); return None if b is None else b.decode('ascii').splitlines()
if __name__ == '__main__':
    if sys.argv[1:] != ['look']:
        l, body = [], []
        for f in sorted(glob.glob(os.path.join(PATHS, '*.net'))):
            with open(f, 'rb') as h: t = h.read()
            t = t if os.environ.get('ALL') else surveyed(t); b = pack(t); l.append([os.path.basename(f)[:-4], len(b), zlib.crc32(t)]); body.append(b); print(f'{l[-1][0]:24} {len(t):8} -> {len(b)}', flush=True)
        if not l: sys.exit('no .net files here')
        j = json.dumps(l, separators=(',', ':')).encode()
        with open(FILE + '.new', 'wb') as h: h.write(MAGIC + struct.pack('<I', len(j)) + j + b''.join(body))
        os.replace(FILE + '.new', FILE)
        for f in glob.glob(os.path.join(PATHS, '*.net')):
            with open(f, 'rb') as h: b = h.read()
            assert text(os.path.basename(f)[:-4]) == (b if os.environ.get('ALL') else surveyed(b)), f
    print(len(head()), 'maps,', os.path.getsize(FILE), 'bytes')
