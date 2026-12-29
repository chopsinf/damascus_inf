# SPDX-License-Identifier: GPL-2.0-or-later
"""The Visual C++ 2012 runtime the game asks for (msvcr110, msvcp110, vccorlib110) on a PC that has none: the console's own three, out of the person's xvd folder. They ask "kernelx.dll" and "combase.dll" for what desktop Windows keeps in other places;
in the copies those two names become d1vcx11.dll, a small file of ours that only passes every call on to Windows. Nothing of the game or of Microsoft is in it.
vc110.py XVD-SYSTEM32 OUT      makes d1vcx11.dll (needs Visual Studio's link.exe; tools/make_release.py does it)"""
import ctypes, os, re, sys; from pathlib import Path
THREE = ('msvcr110.dll', 'msvcp110.dll', 'vccorlib110.dll'); PASS = 'd1vcx11.dll'      # as long as the two names it stands for
def there():
    """Does Windows have them?"""
    for d in THREE:
        try: ctypes.WinDLL(d, winmode=0x800)      # only from Windows' own folder
        except OSError: return False
    return True
def copy(s32, run):
    for d in THREE:
        b = (Path(s32) / d).read_bytes(); b, n = re.subn(rb'(?:kernelx|combase)\.dll(?=\0)', PASS.encode(), b, flags=re.I)
        if not n: raise ValueError(f'{d} does not look like the console\'s')
        (Path(run) / (d + '.new')).write_bytes(b); os.replace(Path(run) / (d + '.new'), Path(run) / d)
def forwarder(s32, out):
    """Without the console's files: from the list that lies beside the source since the last time they were there."""
    import subprocess; sys.path.insert(0, str(Path(__file__).resolve().parent)); from imports import PE; keep = Path(__file__).resolve().parent.parent / 'shim' / 'exports' / 'd1vcx11.def'; here = (Path(s32) / THREE[0]).is_file()
    k = ctypes.WinDLL('kernel32'); k.GetProcAddress.restype = k.LoadLibraryExW.restype = ctypes.c_void_p; k.GetProcAddress.argtypes = [ctypes.c_void_p, ctypes.c_char_p]; k.LoadLibraryExW.argtypes = [ctypes.c_wchar_p, ctypes.c_void_p, ctypes.c_uint]; L = {} if here else {a: b.split('.')[0] for a, b in (l.strip().split('=') for l in keep.read_text().splitlines() if '=' in l)}
    for d in THREE if here else ():
        for m, l in PE(Path(s32) / d).imports().items():
            for f in l if m in ('kernelx.dll', 'combase.dll') else ():
                w = next((w for w in ('kernel32', 'kernelbase', 'ntdll', 'combase', 'oleaut32', 'ole32') if k.GetProcAddress(k.LoadLibraryExW(w + '.dll', None, 0x800), f.encode())), None)
                if not w: raise SystemExit(f'nothing in Windows for {d}!{f}')
                L[f] = w
    link = sorted(p for r in (r'C:\Program Files (x86)', r'C:\Program Files') for p in (Path(r) / 'Microsoft Visual Studio' / '2022').glob('*/VC/Tools/MSVC/*/bin/Hostx64/x64/link.exe'))[-1]
    out = Path(out); df = out / 'd1vcx11.def'; t = f'LIBRARY {PASS}\nEXPORTS\n' + ''.join(f'  {f}={w}.{f}\n' for f, w in sorted(L.items())); df.write_text(t)
    if here and keep.parent.is_dir() and (not keep.exists() or keep.read_text() != t): keep.write_text(t, newline='\n')
    q = subprocess.run([link, '/NOLOGO', '/DLL', '/NOENTRY', '/MACHINE:X64', '/BREPRO', f'/DEF:{df}', f'/OUT:{out / PASS}'], capture_output=True, text=True)
    if q.returncode: raise SystemExit(q.stdout + q.stderr)
    [(out / f).unlink(missing_ok=True) for f in ('d1vcx11.def', 'd1vcx11.lib', 'd1vcx11.exp')]; return out / PASS
if __name__ == '__main__': print(forwarder(*sys.argv[1:3]))
