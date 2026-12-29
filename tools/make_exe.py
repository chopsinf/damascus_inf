# SPDX-License-Identifier: GPL-2.0-or-later
"""Builds damascus_inf.exe out of launcher/ (Rust, nothing from the internet, no path of this PC in it): make_exe.py [OUT=launcher/damascus_inf.exe]
Its icon is worked out here, from a few shapes: a melting pot with a flame. Nothing of the game's."""
import math, os, shutil, struct, subprocess, sys, zlib; from pathlib import Path
R = Path(__file__).resolve().parent.parent; L = R / 'launcher'; T = Path(os.environ.get('CARGO_TARGET_DIR') or L / 'target')
def colour(x, y):
    """One point of the picture, 0..1 from the top left: (r, g, b, a)."""
    q = max(abs(x - .5) - .31, 0) ** 2 + max(abs(y - .5) - .31, 0) ** 2
    if q > .17 ** 2: return 0, 0, 0, 0
    def flame(cx, base, h, wide): t = (base - y) / h; return 0 <= t <= 1 and abs(x - cx - .035 * math.sin(5 * t) * t) < wide * math.sqrt(t + .04) * (1 - t) * 1.9
    if .53 < y < .60 and abs(x - .5) < .30: return 236, 236, 240, 255                                # the rim
    if .60 <= y < .82 and abs(x - .5) < .25 - .5 * (y - .60) ** 1.35: return 206, 208, 216, 255        # the pot
    if .82 <= y < .86 and abs(x - .5) < .20: return 236, 236, 240, 255
    if flame(.5, .53, .24, .11): return 255, 226, 150, 255
    if flame(.5, .53, .40, .19): return 240, 124, 60, 255
    return 24, 28, 36, 255
def picture(n):
    s = 4 if n < 100 else 2; o = bytearray()
    for j in range(n):
        for i in range(n):
            c = [colour((i + (a + .5) / s) / n, (j + (b + .5) / s) / n) for a in range(s) for b in range(s)]; al = sum(q[3] for q in c); o += bytes((*(round(sum(q[k] * q[3] for q in c) / al) if al else 0 for k in (0, 1, 2)), round(al / s / s)))
    return bytes(o)
def image(n):
    p = picture(n)
    if n == 256:
        c = lambda t, d: struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d)); return b'\x89PNG\r\n\x1a\n' + c(b'IHDR', struct.pack('>IIBBBBB', n, n, 8, 6, 0, 0, 0)) + c(b'IDAT', zlib.compress(b''.join(b'\0' + p[4 * n * y:4 * n * y + 4 * n] for y in range(n)), 9)) + c(b'IEND', b'')
    rows = [p[4 * n * y:4 * n * y + 4 * n] for y in range(n - 1, -1, -1)]; bgra = b''.join(bytes((r[i + 2], r[i + 1], r[i], r[i + 3])) for r in rows for i in range(0, 4 * n, 4)); return struct.pack('<IiiHHIIiiII', 40, n, 2 * n, 1, 32, 0, len(bgra), 0, 0, 0, 0) + bgra + bytes(n * ((n + 31) // 32 * 4))
def version(name, number):
    def pad(b): return b + bytes(-len(b) % 4)
    def node(key, val, kids=b'', text=True): k = key.encode('utf-16-le') + b'\0\0'; head = pad(bytes(6) + k); body = pad(head + val) + kids if kids else head + val; return struct.pack('<HHH', len(body), len(val) // 2 if text else len(val), int(text)) + body[6:]
    z = lambda s: (s + '\0').encode('utf-16-le'); a, b, c = (number + (0, 0, 0))[:3]; fixed = struct.pack('<13I', 0xFEEF04BD, 0x10000, a << 16 | b, c << 16, a << 16 | b, c << 16, 0x3F, 0, 0x40004, 1, 0, 0, 0)
    strings = b''.join(pad(node(k, z(v))) for k, v in (('CompanyName', 'damascus_inf (fan project)'), ('FileDescription', name), ('FileVersion', f'{a}.{b}.{c}'), ('InternalName', 'damascus_inf'), ('LegalCopyright', 'GPL-2.0-or-later'), ('OriginalFilename', 'damascus_inf.exe'), ('ProductName', name), ('ProductVersion', f'{a}.{b}.{c}')))
    return node('VS_VERSION_INFO', fixed, pad(node('StringFileInfo', b'', node('040904B0', b'', strings))) + node('VarFileInfo', b'', node('Translation', struct.pack('<HH', 0x409, 0x4B0), text=False)), False)
MANIFEST = b'''<?xml version="1.0" encoding="UTF-8" standalone="yes"?><assembly xmlns="urn:schemas-microsoft-com:asm.v1" manifestVersion="1.0"><trustInfo xmlns="urn:schemas-microsoft-com:asm.v3"><security><requestedPrivileges><requestedExecutionLevel level="asInvoker" uiAccess="false"/></requestedPrivileges></security></trustInfo><compatibility xmlns="urn:schemas-microsoft-com:compatibility.v1"><application><supportedOS Id="{8e0f7a12-bfb3-4fe8-b9a5-48fd50a15a9a}"/></application></compatibility><application xmlns="urn:schemas-microsoft-com:asm.v3"><windowsSettings><dpiAware xmlns="http://schemas.microsoft.com/SMI/2005/WindowsSettings">true</dpiAware></windowsSettings></application></assembly>'''
def resources(f):
    """A .res file, as Microsoft's rc would write it; the linker takes it as it is."""
    def one(kind, n, d): h = struct.pack('<IIHHHHIHHII', len(d), 32, 0xFFFF, kind, 0xFFFF, n, 0, 0x1030, 0x409, 0, 0); return h + d + bytes(-len(d) % 4)
    im = [(n, image(n)) for n in (16, 20, 24, 32, 40, 48, 64, 256)]; group = struct.pack('<HHH', 0, 1, len(im)) + b''.join(struct.pack('<BBBBHHIH', n & 255, n & 255, 0, 0, 1, 32, len(d), i + 1) for i, (n, d) in enumerate(im))
    f.write_bytes(struct.pack('<IIHHHHIHHII', 0, 32, 0xFFFF, 0, 0xFFFF, 0, 0, 0, 0, 0, 0) + b''.join(one(3, i + 1, d) for i, (_, d) in enumerate(im)) + one(14, 1, group) + one(16, 1, version('damascus_inf: Destiny 1 Crucible on PC', (0, 1, 3))) + one(24, 1, MANIFEST))
def make(out):
    T.mkdir(parents=True, exist_ok=True); res = T / 'crucible.res'; resources(res); home = Path.home()
    flags = ['-Ctarget-feature=+crt-static', f'--remap-path-prefix={L}=launcher', f'--remap-path-prefix={T}=target', f'--remap-path-prefix={home / ".cargo"}=cargo', f'--remap-path-prefix={home / ".rustup"}=rustup', f'--remap-path-prefix={home}=home', f'-Clink-arg={res}', '-Clink-arg=/BREPRO', '-Clink-arg=/DEBUG:NONE']      # crt-static: it must start on a PC without any runtime, to be able to say so
    subprocess.run(['cargo', 'build', '--release', '--offline', '-j2'], cwd=L, env=dict(os.environ, CARGO_TARGET_DIR=str(T), CARGO_ENCODED_RUSTFLAGS='\x1f'.join(flags)), check=True); b = (T / 'release' / 'damascus_inf.exe').read_bytes()
    for x in (home.name, os.environ.get('COMPUTERNAME', '')):
        if x and any(x.lower().encode(e) in b.lower() for e in ('utf-8', 'utf-16-le')): sys.exit('*** a name of this PC is in damascus_inf.exe')
    out = Path(out); out.parent.mkdir(parents=True, exist_ok=True); out.write_bytes(b); print(f'{out.name}: {len(b) >> 10} KB'); return out
if __name__ == '__main__': make(sys.argv[1] if len(sys.argv) > 1 else L / 'damascus_inf.exe')
