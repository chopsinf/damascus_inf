"""Build the shim, generate forwarding DLLs, and fill d1-xb1/run.
build.py ours: only what is ours, on a machine without the game (shim/exports has the lists of names that are otherwise read out of it).
build.py objects: only the C half (shim/gcn), before a cargo build or cargo test by hand."""
import subprocess, sys, os, shutil
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent)); from imports import PE
R = Path(__file__).resolve().parent.parent; run = R/os.environ.get("D1_RUN", "run"); gen = R/"shim"/"target"/"fwd"; run.mkdir(exist_ok=True); LISTS = R/"shim"/"exports"; OURS = sys.argv[1:] == ["ours"]
if (run/"LINKED").exists(): sys.exit(f"error: {run.name} belongs to tools/crew.py: its files are the ones of run under a second name, and a build put there would go into run too")
sys.argv[1:] == ["objects"] or (run/"BUILD_OK").unlink(missing_ok=True)  # run.py refuses to start without it
def studio(what):
    """Visual Studio 2022: the Build Tools lie in "Program Files (x86)", the full editions in "Program Files"."""
    l = sorted(p for r in (r"C:\Program Files (x86)", r"C:\Program Files") for p in (Path(r)/"Microsoft Visual Studio"/"2022").glob(what))
    return l[-1] if l else sys.exit("Visual Studio 2022 with the C++ tools is missing (the free Build Tools are enough)")
def marks(files):
    """FNV-1a, 64 bits, over name and content; shim/build.rs does the same and builds nothing when it comes to something else."""
    h = 0xcbf29ce484222325
    for p in sorted(files, key=lambda p: p.name):
        b = p.read_bytes()
        for x in p.name.encode() + b"\0" + len(b).to_bytes(8, "little") + b: h = (h ^ x) * 0x100000001b3 & 0xffffffffffffffff
    return f"{h:016x}"
def gcn_objects():
    """Compile the GCN shader translator (GPL-2.0-or-later, from the reference project) with MSVC. made-from.txt beside the objects says what they are made of: the sources, the objects themselves, the compiler. Never the date: a copied folder has new dates on old objects."""
    V = studio("*/VC/Tools/MSVC/*")
    K = sorted(Path(r"C:\Program Files (x86)\Windows Kits\10\Include").glob("10.*"))[-1]; out = R/"shim"/"target"/"gcn"; out.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, INCLUDE=";".join(map(str, [V/"include", K/"ucrt", K/"um", K/"shared"])))
    G = R/"shim"/"gcn"; how = ["/nologo", "/O2", "/std:c11", "/MD", "/W1", "/c"]; made = out/"made-from.txt"; new = marks([*G.glob("*.c"), *G.glob("*.h")])
    def stamp(): return "\n".join([new, marks(out.glob("*.obj")), f"{V.name} {K.name} {' '.join(how)}"]) + "\n"
    if made.exists() and made.read_text() == stamp(): return print("shader translator: as it was")
    made.unlink(missing_ok=True); [o.unlink() for o in out.glob("*.obj")]
    for c in G.glob("*.c"):
        q = subprocess.run([V/"bin/Hostx64/x64/cl.exe", *how, c, f"/Fo{out/(c.stem+'.obj')}"], env=env, capture_output=True, text=True)
        if q.returncode: sys.exit("error: " + q.stdout)
    made.write_text(stamp(), newline="\n"); print("shader translator: compiled")
gcn_objects()
if sys.argv[1:] == ["objects"]: sys.exit()
src = "".join(p.read_text(encoding="utf-8") for p in (R/"shim"/"src").glob("*.rs"))
subprocess.run(["cargo", "build", "--release", "--offline"], cwd=R/"shim", check=True); gen.mkdir(parents=True, exist_ok=True)
link = studio("*/VC/Tools/MSVC/*/bin/Hostx64/x64/link.exe")
X = R/"game"/"xvd"/"windows"/"system32"
def place(f, b):
    """A new file beside the old one, never into it: test copies share these files by hard links, and one that runs would hold it or be changed under its feet. What is the same stays."""
    for o in f.parent.glob(f.name + '.old*'):
        try: o.unlink()
        except OSError: pass      # still in use
    if f.exists():
        if f.read_bytes() == b: return
        for i in range(99):
            o = f.with_name(f'{f.name}.old{i}')
            if not o.exists(): f.rename(o); break
    f.write_bytes(b)
    for o in f.parent.glob(f.name + '.old*'):
        try: o.unlink()
        except OSError: pass
# Microsoft's own console DLLs from the user's dump, run as they are. umd.dll's ntdll import is renamed in
# the run copy only: it wants one call desktop ntdll lacks.
REAL = ["d3d11_x.dll", "umd.dll", "xg_x.dll", "sc_dll.dll", "d3dcompiler_46.dll", "msmmd.dll"]
for d in () if OURS else REAL:
    b = (X/d).read_bytes()
    if d == "umd.dll":
        import re; m = list(re.finditer(rb"ntdll\.dll\0", b, re.I)); assert len(m) == 1, len(m); b = b[:m[0].start()] + b"d1ntx.dll" + b[m[0].start()+9:]
    # Console system-call numbers mean something else on Windows. Trap them; the shim redirects each stub at load.
    import re; stubs = re.findall(rb"\x4c\x8b\xd1\xb8..\0\0\x0f\x05\xc3", b, re.S)
    b = re.sub(rb"\x4c\x8b\xd1(\xb8..\0\0)\x0f\x05\xc3", lambda m: b"\x4c\x8b\xd1" + m[1] + b"\xcc\xcc\xc3", b, flags=re.S)
    print(d, "system-call stubs trapped:", len(stubs)); assert not re.search(rb"\x0f\x05\xc3", b)
    place(run/d, b)
want = {}
for f in [] if OURS else [R/"game"/"mount"/"tiger_release_final.exe"] + [run/d for d in REAL]:
    for d, fs in PE(f).imports().items(): want.setdefault(d, dict()).update(dict.fromkeys(fs))
import ctypes; k = ctypes.WinDLL("kernel32"); k.GetProcAddress.restype = k.LoadLibraryExW.restype = ctypes.c_void_p
k.GetProcAddress.argtypes = [ctypes.c_void_p]*2; k.LoadLibraryExW.argtypes = [ctypes.c_wchar_p, ctypes.c_void_p, ctypes.c_uint]
def has(d, f): return bool(k.GetProcAddress(k.LoadLibraryExW(d, None, 0x800), ctypes.cast(ctypes.c_char_p(f.encode()), ctypes.c_void_p)))
for d, others in {"kernelx.dll": ["kernel32", "kernelbase", "ntdll"], "d1ntx.dll": ["ntdll"], "etwplus.dll": [], "acphal.dll": []}.items():
    L = []; df = gen/(d[:-4]+".def"); known = dict(l.strip().split("=") for l in (LISTS/df.name).read_text().splitlines() if "=" in l) if OURS else {}
    for f in known or want[d]:
        o = known[f].split(".")[0].replace("d1shim", "") if known else next((x for x in others if has(x+".dll", f)), None)
        if f" s_{f}(" in src: t = f"d1shim.s_{f}"
        elif o: t = f"{o}.{f}"
        elif f" {f}(" in src or f" {f} " in src or f"({f} " in src or f"{f});" in src: t = f"d1shim.{f}"
        else: sys.exit(f"no implementation for {d}!{f}")
        L.append(f"  {f}={t}")
    text = f"LIBRARY {d}\nEXPORTS\n" + "\n".join(L) + "\n"; df.write_text(text)
    if not OURS and (not (LISTS/df.name).exists() or (LISTS/df.name).read_text() != text): LISTS.mkdir(exist_ok=True); (LISTS/df.name).write_text(text, newline="\n")      # goes along with the source
    q = subprocess.run([link, "/NOLOGO", "/DLL", "/NOENTRY", "/MACHINE:X64", "/BREPRO", f"/DEF:{df}", f"/OUT:{gen/d}"], capture_output=True, text=True)
    if q.returncode: sys.exit(q.stdout + q.stderr)
    place(run/d, (gen/d).read_bytes())
place(run/"d1shim.dll", (R/"shim"/"target"/"release"/"d1shim.dll").read_bytes())
if not OURS: place(run/"tiger_release_final.exe", (R/"game"/"mount"/"tiger_release_final.exe").read_bytes())
print("built into", run.name, sorted(p.name for p in run.iterdir()))
(run/"BUILD_OK").touch()
