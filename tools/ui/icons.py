# SPDX-License-Identifier: GPL-2.0-or-later
"""The game's own pictures of items and perks, read from its package files: icons.py make -> server/data/icons.json (which picture) and icons.bin (the pictures); icons.py sheet FROM -> logs/icons-sheet.png
An item's text record holds at +0x60 a picture tag: +0x14 the picture, +0x18 its background, +0x1c marks on top. Each is a list of layers whose first list holds textures {header, pixels = the entry's class}.
A perk's option names such a picture tag at +0x20. Holds the game's pictures: for the user's own PCs, never in the friend kit."""
import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from pkg import *
import zlib, ctypes as C, collections
u32 = lambda d, o: struct.unpack_from('<I', d, o)[0]
os.environ['D1_BARE'] = '1'; _k = C.WinDLL('kernel32'); _k.LoadLibraryExW.restype = C.c_void_p; _k.LoadLibraryExW.argtypes = [C.c_wchar_p, C.c_void_p, C.c_uint]; _k.GetProcAddress.restype = C.c_void_p; _k.GetProcAddress.argtypes = [C.c_void_p, C.c_char_p]
@functools.lru_cache(None)
def layout(w, h, fmt, tile):
    """Byte offset of every point, from xg_x.dll."""
    H = _k.LoadLibraryExW(str(R / 'run' / 'xg_x.dll'), None, 0x1100); f = C.WINFUNCTYPE(C.c_int, C.c_void_p, C.c_void_p)(_k.GetProcAddress(H, b'XGCreateTexture2DComputer'))
    d = (C.c_uint32 * 16)(w, h, 1, 1, fmt, 1, 0, 0, 8, 0, 0, 0, 0, tile, 0, 0); p = C.c_void_p(); r = f(d, C.byref(p)); assert r >= 0 and p, (w, h, fmt, tile, hex(r & 0xffffffff))
    g = C.WINFUNCTYPE(C.c_uint64, C.c_void_p, C.c_uint, C.c_uint, C.c_uint64, C.c_uint, C.c_uint, C.c_uint)(C.cast(C.cast(p, C.POINTER(C.c_void_p))[0], C.POINTER(C.c_void_p))[4]); return [g(p, 0, 0, x, y, 0, 0) for y in range(h) for x in range(w)]
@functools.lru_cache(8000)
def texture(S, t):
    """-> width, height, rgba"""
    d = S.tag(t); w, h = struct.unpack_from('<HH', d, 0x30); fmt, tile = u32(d, 0), u32(d, 4); assert fmt in (28, 29), (hex(t), 'format', fmt); i, e = S.split(t); b = S.tag(S.package(i).entries[e][0]); a = memoryview(b.ljust(max(layout(w, h, 28, tile)) + 4, b'\0'))
    return w, h, b''.join(a[q:q + 4] for q in layout(w, h, 28, tile))
def layers(S, t):
    """The textures of a layer list, one state each: [[texture, ..], ..]"""
    d = S.tag(t); return [u32(d, o) for o in range(0x40, len(d) - 3, 4) if S.ok(u32(d, o)) and struct.unpack_from('<I', d, o)[0] != t]
def over(a, b, w=96, h=96, tw=96, th=96):
    """Texture b (w x h) over the opaque-or-not rgba a (tw x th), top left."""
    for y in range(min(h, th)):
        for x in range(min(w, tw)):
            q, o = 4 * (y * w + x), 4 * (y * tw + x); m = b[q + 3]
            if m == 255: a[o:o + 4] = b[q:q + 4]
            elif m:
                n = a[o + 3]; k = m + n * (255 - m) // 255
                for z in range(3): a[o + z] = (b[q + z] * m + a[o + z] * n * (255 - m) // 255) // k
                a[o + 3] = k
def smaller(w, p, n=96):
    """A square picture brought down to n points: the mean of what falls into each, colours by their cover."""
    r = bytearray(n * n * 4); k = [(i * w // n, max(i * w // n + 1, -(-(i + 1) * w // n))) for i in range(n)]
    for y, (y0, y1) in enumerate(k):
        for x, (x0, x1) in enumerate(k):
            q = [4 * (v * w + u) for v in range(y0, y1) for u in range(x0, x1)]; m = sum(p[i + 3] for i in q); o = 4 * (y * n + x)
            if m: r[o:o + 4] = bytes(sum(p[i + z] * p[i + 3] for i in q) // m for z in range(3)) + bytes([m // len(q)])
    return bytes(r)
def tinted(S, t, size):
    """Old emblems: at +0x24 a picture whose red, green and blue say how much of three colours (linear, +0x30, +0x40, +0x50) goes there. -> rgba, or None"""
    d = S.tag(t); x = u32(d, 0x24)
    if not S.ok(x) or x == u32(d, 0x14): return None      # the same as the picture itself: finished, not a mask (Pride of Nepal lost its blue, 26 Dec 2026)
    x = next((y for y in layers(S, x) if S.package(S.split(y)[0]).entries[S.split(y)[1]][4] == 68 and struct.unpack_from('<HH', S.tag(y), 0x30) == size), None)
    if not x: return None
    ink = [struct.unpack_from('<3f', d, o) for o in (0x30, 0x40, 0x50)]; b = bytearray(texture(S, x)[2]); srgb = lambda v: round(255 * (12.92 * v if v <= .0031308 else 1.055 * v ** (1 / 2.4) - .055)); had = {}
    for i in range(0, len(b), 4):
        k = bytes(b[i:i + 3])
        if k not in had: n = max(sum(k), 255); had[k] = bytes(srgb(min(1.0, max(0.0, sum(k[j] / n * ink[j][z] for j in range(3))))) for z in range(3))
        b[i:i + 3] = had[k]
    return bytes(b)
def png(f, w, h, rgb):
    c = lambda t, d: struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d)); open(f, 'wb').write(b'\x89PNG\r\n\x1a\n' + c(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0)) + c(b'IDAT', zlib.compress(b''.join(b'\0' + rgb[3 * w * y:3 * w * (y + 1)] for y in range(h)), 6)) + c(b'IEND', b''))
def make():
    import json; os.chdir(R); sys.path.insert(0, 'server'); os.environ.setdefault('D1_USER', str(R / 'user11')); import objects
    S = Set(); CL = S.tag(0x80a58000); ct = S.tag(u32(CL, 0x1d0)); _, f, _ = arr(ct, 8); tt = S.tag(u32(CL, 0x2d0)); _, g, _ = arr(tt, 8); pics, of, bad = [], {}, collections.Counter(); T = json.load(open('server/data/catalogue.json', encoding='utf-8'))['items']
    def small(t): return S.package(S.split(t)[0]).entries[S.split(t)[1]][4] == 68
    def first(tag, o, size=None):
        t = u32(tag, o)
        if not S.ok(t): return None
        for x in layers(S, t):
            if small(x) and (size is None or struct.unpack_from('<HH', S.tag(x), 0x30) == size): return x
    def pic(key):
        if key not in of:
            a = bytearray(96 * 96 * 4)
            for t in key:
                w, h, p = texture(S, t)
                if w == h and w > 96: w, h, p = 96, 96, smaller(w, p)      # subclasses: 138
                if not any(a) and (w, h) == (96, 96): a = bytearray(p)
                else: over(a, p, w, h)
            of[key] = len(pics); pics.append(bytes(a))
        return of[key]
    def season(t):
        """Only the corner mark of a season: dark. The green (tracked) and yellow (done) ones are states."""
        if t is None: return None
        w, h, p = texture(S, t); o = 4 * (6 * w + w - 6); return t if p[o + 3] and p[o + 1] < 110 else None
    items, trees = {}, {}
    for c, it in objects.book().items():
        if not any(objects.offered(it, k) for k in ('titan', 'hunter', 'warlock')): continue
        e = S.tag(u32(ct, f + 16 * c + 8)); t = u32(e, 0x60)
        if not S.ok(t): bad['item without a picture'] += 1; continue
        d = S.tag(t); key = tuple(x for x in (first(d, 0x18, (96, 96)), first(d, 0x14, (138, 138) if it['slot'] == 'subclass' else (96, 96)), season(first(d, 0x1c, (96, 96)))) if x)
        try: items[c] = pic(key)
        except (AssertionError, ValueError) as x: bad[str(x)[:60]] += 1; continue
        n = T[str(c)]['tree']
        if n is None or n in trees: continue
        d = S.tag(u32(tt, g + 16 * n + 8)); k, q, _ = arr(d, 8); trees[n] = []
        for j in range(k):
            a, s, _ = arr(d, q + 0x48 * j); l = []
            for i in range(a):
                t = u32(d, s + 0x30 * i + 0x20); v = -1
                if S.ok(t):
                    p = S.tag(t); x = first(p, 0x14, (96, 96))
                    try: v = pic((x,)) if x else -1
                    except (AssertionError, ValueError) as y: bad[str(y)[:60]] += 1
                l.append(v)
            trees[n].append(l)
    # what is only for looks: ships, sparrows, ghosts, emblems, shaders, emotes, horns
    drip, tab = {}, objects.item_table(); names = {'Vehicle': 'Sparrow', 'Armor Shader': 'Shader'}
    for l in open('logs/perks/catalogue/all-items.tsv', encoding='utf-8'):
        r = l.rstrip('\n').split('\t')
        if not r[0].isdigit() or not r[2] or r[3] not in ('Ship', 'Vehicle', 'Ghost Shell', 'Emblem', 'Armor Shader', 'Emote', 'Horn') or tab.get(int(r[0]), {}).get('place') not in (9, 10, 11, 12, 13, 14, 15) or int(r[0]) in items: continue
        c = int(r[0]); t = u32(S.tag(u32(ct, f + 16 * c + 8)), 0x60)
        if not S.ok(t): bad['looks without a picture'] += 1; continue
        d = S.tag(t); key = tuple(x for x in (first(d, 0x18, (96, 96)), first(d, 0x14, (96, 96)), season(first(d, 0x1c, (96, 96)))) if x)
        try:
            p = pic(key) if key else -1
            # shaders: the metal knob takes the three colours, the season's mark lies on top
            if r[3] == 'Armor Shader' and key and (x := tinted(S, t, (96, 96))):
                m = season(first(d, 0x1c, (96, 96))); a = bytearray(96 * 96 * 4)
                for y in key:
                    if y != m: over(a, texture(S, y)[2])
                for i in range(0, len(a), 4):
                    if x[i + 3]: g = a[i + 1]; a[i:i + 4] = bytes(min(255, (x[i + z] + 14) * g // 200) for z in range(3)) + b'\xff'
                if m: over(a, texture(S, m)[2])
                p = len(pics); pics.append(bytes(a))
            if (x := tinted(S, t, (96, 96)) if r[3] == 'Emblem' else None):
                a = bytearray(pics[p] if p >= 0 else bytes(96 * 96 * 4)); over(a, x); p = len(pics); pics.append(bytes(a))
        except (AssertionError, ValueError) as x: bad[str(x)[:60]] += 1; continue
        drip[c] = [tab[c]['place'], r[2], names.get(r[3], r[3]), r[6], r[11], p]
    json.dump(drip, open('server/data/drip.json', 'w', encoding='utf-8'), separators=(',', ':'), ensure_ascii=False); print(len(drip), 'for looks', collections.Counter(v[2] for v in drip.values()))
    with open('server/data/icons.bin', 'wb') as h: h.write(b'ICON' + struct.pack('<I', len(pics)) + b''.join(pics))
    json.dump(dict(items=items, trees=trees), open('server/data/icons.json', 'w'), separators=(',', ':')); print(len(items), 'items,', len(trees), 'trees,', len(pics), 'pictures,', os.path.getsize('server/data/icons.bin') >> 20, 'MB', dict(bad))
def sheet(at):
    b = open(R / 'server/data/icons.bin', 'rb').read(); n = u32(b, 4); W, H = 1600, 800; c = bytearray(b'\x30\x40\x50' * (W * H))
    for z in range(min(128, n - at)):
        p = b[8 + 36864 * (at + z):8 + 36864 * (at + z + 1)]; 
        for y in range(96):
            for x in range(96):
                i = 4 * (y * 96 + x); a = p[i + 3]; o = 3 * ((z // 16 * 100 + y) * W + z % 16 * 100 + x)
                for v in range(3): c[o + v] = (p[i + v] * a + c[o + v] * (255 - a)) // 255
    png(str(R / 'logs/icons-sheet.png'), W, H, bytes(c))
if __name__ == '__main__': make() if sys.argv[1] == 'make' else sheet(int(sys.argv[2]))
