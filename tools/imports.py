import struct, sys, ctypes, json
from pathlib import Path
class PE:
    def __init__(s, path):
        b = s.b = Path(path).read_bytes(); o = s.o = struct.unpack_from("<I", b, 0x3c)[0]
        n, so = struct.unpack_from("<H", b, o+6)[0], struct.unpack_from("<H", b, o+20)[0]
        s.secs = [struct.unpack_from("<4I", b, o+24+so+40*i+8) for i in range(n)]; s.opt = o+24
        s.base = struct.unpack_from("<Q", b, o+48)[0]
    def dir(s, i): return struct.unpack_from("<II", s.b, s.opt+112+8*i)
    def f(s, r):
        for vs, va, rs, rp in s.secs:
            if va <= r < va+rs: return r-va+rp
    def z(s, r): p = s.f(r); return s.b[p:s.b.index(b"\0", p)].decode("latin1")
    def imports(s):
        d = {}; p = s.f(s.dir(1)[0])
        while True:
            x = struct.unpack_from("<5I", s.b, p); p += 20
            if not x[3]: return d
            l = d.setdefault(s.z(x[3]).lower(), []); t = s.f(x[0] or x[4])
            while (v := struct.unpack_from("<Q", s.b, t)[0]):
                l.append(v & 0xffff if v >> 63 else s.z(v+2)); t += 8
if __name__ == "__main__":
    g = Path(sys.argv[1]); pe = PE(g/"tiger_release_final.exe"); o = pe.opt
    print("base", hex(pe.base), "subsys", struct.unpack_from("<H", pe.b, o+68)[0], "dllchar", hex(struct.unpack_from("<H", pe.b, o+70)[0]), "osver", struct.unpack_from("<6H", pe.b, o+40), "stack/heap", struct.unpack_from("<4Q", pe.b, o+72))
    print("dirs", {i: tuple(map(hex, pe.dir(i))) for i in range(16) if pe.dir(i)[0]})
    k = ctypes.WinDLL("kernel32"); k.GetProcAddress.restype = ctypes.c_void_p; k.GetProcAddress.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    k.LoadLibraryExW.restype = ctypes.c_void_p; k.LoadLibraryExW.argtypes = [ctypes.c_wchar_p, ctypes.c_void_p, ctypes.c_uint]
    load = lambda n: k.LoadLibraryExW(n, None, 0x800)
    def has(h, n): return bool(h and k.GetProcAddress(h, n if isinstance(n, int) else ctypes.cast(ctypes.c_char_p(n.encode()), ctypes.c_void_p)))
    alt = {"kernelx.dll": ["kernel32.dll", "kernelbase.dll", "advapi32.dll", "user32.dll", "ole32.dll", "ntdll.dll"], "d3dcompiler_46.dll": ["d3dcompiler_47.dll"], "d3d11_x.dll": ["d3d11.dll"]}
    for d, fs in pe.imports().items():
        c = [(n, load(n)) for n in alt.get(d, [d])]
        miss = [x for x in fs if not any(has(h, x) for _, h in c)]
        print(f"\n{d}: {len(fs)} imports, provided by Windows {len(fs)-len(miss)}, MISSING {len(miss)}"); print("  ", miss)
        if d in ("combase.dll", "d3d11_x.dll", "kernelx.dll"): print("   all:", fs)
    import re
    print("\nWinRT classes:", sorted({m.decode("utf-16le") for m in re.findall(rb"(?:W\0i\0n\0d\0o\0w\0s\0|M\0i\0c\0r\0o\0s\0o\0f\0t\0)\.\0(?:[A-Za-z0-9_.]\0){4,}", pe.b)}))
