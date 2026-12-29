"""The wide pictures of all emblems (474 x 96, the menu's name card), read from the game's package files: banners.py -> server/data/banners.bin.
Layout: how many (u32), then content index, place, length (u32 each), then each picture as rgba packed with zlib. Holds the game's pictures: for the user's own PCs, never in the friend kit."""
import sys, struct, zlib, json, concurrent.futures as F
from pathlib import Path
R = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(Path(__file__).resolve().parent)); W, H = 474, 96; GROUND = (5, 5, 10)
SIDE = 81      # the emblem itself: left, above the bar with the experience
def symbol(S, t, b):
    import icons
    d = S.tag(t); a = bytearray(96 * 96 * 4)
    for o in (0x18, 0x14):      # its ground, then the picture
        x = icons.u32(d, o)
        if not S.ok(x): continue
        x = next((y for y in icons.layers(S, x) if S.package(S.split(y)[0]).entries[S.split(y)[1]][4] == 68 and struct.unpack_from('<HH', S.tag(y), 0x30) == (96, 96)), None)
        if x: icons.over(a, icons.texture(S, x)[2])
    if (x := icons.tinted(S, t, (96, 96))): icons.over(a, x)
    k = 96 / SIDE; share = [[(j, min(j + 1, (i + 1) * k) - max(j, i * k)) for j in range(int(i * k), min(96, int((i + 1) * k) + 1)) if min(j + 1, (i + 1) * k) > max(j, i * k)] for i in range(SIDE)]
    for y in range(SIDE):
        for x in range(SIDE):
            s = [0.0] * 4
            for j, v in share[y]:
                for i, w in share[x]:
                    q = 4 * (j * 96 + i); m = a[q + 3] * v * w
                    for z in range(3): s[z] += a[q + z] * m
                    s[3] += m
            m = s[3] / (k * k) / 255; q = 4 * (y * W + x)
            if s[3]:
                for z in range(3): b[q + z] = round(s[z] / s[3] * m + b[q + z] * (1 - m))
def some(l):
    from pkg import Set, arr; import icons
    S = Set(); u = icons.u32; ct = S.tag(u(S.tag(0x80a58000), 0x1d0)); _, f, _ = arr(ct, 8); r = []
    for c in l:
        try:
            t = u(S.tag(u(ct, f + 16 * c + 8)), 0x70); d = S.tag(t); b = icons.tinted(S, t, (W, H)); x = b or next(x for o in range(0, len(d) - 3, 4) if S.ok(u(d, o)) for x in icons.layers(S, u(d, o)) if S.package(S.split(x)[0]).entries[S.split(x)[1]][4] == 68 and struct.unpack_from('<HH', S.tag(x), 0x30) == (W, H))
            b = bytearray(b or icons.texture(S, x)[2])
            for i in range(0, len(b), 4):
                m = b[i + 3]
                if m != 255: b[i:i + 4] = bytes((b[i + z] * m + GROUND[z] * (255 - m)) // 255 for z in range(3)) + b'\xff'
            symbol(S, u(S.tag(u(ct, f + 16 * c + 8)), 0x60), b)
            r.append((c, zlib.compress(bytes(b), 9)))
        except Exception as e: r.append((c, repr(e)[:80]))
    return r
if __name__ == '__main__':
    d = json.load(open(R / 'server/data/drip.json', encoding='utf-8')); l = sorted(int(c) for c in d if d[c][0] == 12)
    with F.ProcessPoolExecutor(6) as p: r = [x for y in p.map(some, [l[i::6] for i in range(6)]) for x in y]
    good = sorted(x for x in r if isinstance(x[1], bytes)); bad = [x for x in r if not isinstance(x[1], bytes)]; at = 4 + 12 * len(good); h = struct.pack('<I', len(good))
    for c, b in good: h += struct.pack('<III', c, at, len(b)); at += len(b)
    open(R / 'server/data/banners.bin', 'wb').write(h + b''.join(b for _, b in good)); print(len(good), 'banners,', at >> 10, 'KB; without:', len(bad), bad[:4])
