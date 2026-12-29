# SPDX-License-Identifier: GPL-2.0-or-later
"""Film strip: many pictures on one sheet, read left to right, top to bottom.  strip.py OUT.png COLUMNS CELLWIDTH FILES...   (BMP from D1_SHOT, or PNG)"""
import sys, struct, zlib
def bmp(b):
    w, h = struct.unpack_from('<ii', b, 18); o = struct.unpack_from('<I', b, 10)[0]; up = h > 0; h = abs(h); n = struct.unpack_from('<H', b, 28)[0] // 8; s = (w * n + 3) & ~3
    return w, h, n, lambda y: b[o + (h - 1 - y if up else y) * s:][:w * n] if False else memoryview(b)[o + (h - 1 - y if up else y) * s:o + (h - 1 - y if up else y) * s + w * n], (2, 1, 0)
def png(b):
    i, d = 8, b''
    while i < len(b):
        n, t = struct.unpack('>I4s', b[i:i + 8])
        if t == b'IHDR': w, h, _, c = struct.unpack('>IIBB', b[i + 8:i + 18])
        if t == b'IDAT': d += b[i + 8:i + 8 + n]
        i += 12 + n
    r = zlib.decompress(d); k = 4 if c == 6 else 3; s = w * k + 1
    if any(r[y * s] for y in range(h)): raise SystemExit('PNG with row filters is not supported')
    return w, h, k, lambda y: memoryview(r)[y * s + 1:y * s + s], (0, 1, 2)
def cell(f, W, H):
    b = open(f, 'rb').read(); w, h, k, row, ch = bmp(b) if b[:2] == b'BM' else png(b); out = []; xs = [x * w // W for x in range(W)]
    for y in range(H):
        r = row(y * h // H); o = bytearray(W * 3)
        for i, c in enumerate(ch): p = bytes(r[c::k]); o[i::3] = bytes([p[x] for x in xs])
        out.append(o)
    return out
def sheet(out, C, W, files):
    h = open(files[0], 'rb').read(26); bw, bh = struct.unpack_from('<2i', h, 18); H = round(W * abs(bh) / bw) if h[:2] == b'BM' and bw > 0 else W * 9 // 16; g = 4; R = (len(files) + C - 1) // C; tw = C * (W + g); img = [bytearray(b'\x60\x00\x60' * tw) for _ in range(R * (H + g))]
    for i, f in enumerate(files):
        for y, r in enumerate(cell(f, W, H)): x = i % C * (W + g) * 3; img[i // C * (H + g) + y][x:x + W * 3] = r
    c = lambda t, d: struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d))
    open(out, 'wb').write(b'\x89PNG\r\n\x1a\n' + c(b'IHDR', struct.pack('>IIBBBBB', tw, len(img), 8, 2, 0, 0, 0)) + c(b'IDAT', zlib.compress(b''.join(b'\0' + bytes(r) for r in img), 3)) + c(b'IEND', b''))
if __name__ == '__main__': sheet(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4:]); print(len(sys.argv) - 4, 'pictures')
