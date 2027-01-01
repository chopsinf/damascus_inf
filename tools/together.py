# SPDX-License-Identifier: GPL-2.0-or-later
"""Everything this program starts ends with it, however it ends (a closed window too): a Windows job that is killed with its last handle. Without it a server left alone kept its player number, and the next start got its answers from there."""
import ctypes, os, socket, sys
from ctypes import wintypes as w
JOB = None
def together():
    global JOB
    k = ctypes.WinDLL("kernel32", use_last_error=True); k.CreateJobObjectW.restype = k.GetCurrentProcess.restype = w.HANDLE; k.CreateJobObjectW.argtypes = [ctypes.c_void_p, w.LPCWSTR]
    k.SetInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD]; k.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
    i = ctypes.create_string_buffer(144); ctypes.c_uint32.from_buffer(i, 16).value = 0x2000                # extended limits: kill on close
    j = k.CreateJobObjectW(None, None)
    if j and k.SetInformationJobObject(j, 9, i, 144) and k.AssignProcessToJobObject(j, k.GetCurrentProcess()): JOB = j; return True
    return False
def taken(ip, port=8090):
    """Does something answer there already?"""
    try: socket.create_connection((ip, port), .4).close(); return True
    except OSError: return False
def family(pid):
    """This process and everything it started, children after their parents. Windows keeps of a parent only its number, and gives that number to somebody else once the parent has ended: who is older than its "parent" is somebody else's child. Git Bash's `timeout` does not look at that: it ended the bots of a running match, whose starter had long gone (1 Jan 2027)."""
    class E(ctypes.Structure): _fields_ = [("size", w.DWORD), ("use", w.DWORD), ("pid", w.DWORD), ("heap", ctypes.c_void_p), ("mod", w.DWORD), ("threads", w.DWORD), ("parent", w.DWORD), ("pri", w.LONG), ("flags", w.DWORD), ("name", w.WCHAR * 260)]
    k = ctypes.WinDLL("kernel32", use_last_error=True); k.CreateToolhelp32Snapshot.restype = k.OpenProcess.restype = w.HANDLE; k.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]; k.Process32FirstW.argtypes = k.Process32NextW.argtypes = [w.HANDLE, ctypes.c_void_p]; k.CloseHandle.argtypes = [w.HANDLE]; k.GetProcessTimes.argtypes = [w.HANDLE] + [ctypes.c_void_p] * 4
    def born(n):
        h = k.OpenProcess(0x1000, False, n); t = (ctypes.c_uint64 * 4)()
        if not h: return None
        ok = k.GetProcessTimes(h, *(ctypes.byref(t, 8 * i) for i in range(4))); k.CloseHandle(h); return t[0] if ok else None
    h = k.CreateToolhelp32Snapshot(2, 0); e = E(); e.size = ctypes.sizeof(E); l = []; go = k.Process32FirstW(h, ctypes.byref(e))
    while go: l.append((e.pid, e.parent)); go = k.Process32NextW(h, ctypes.byref(e))
    k.CloseHandle(h); mine = {pid: born(pid)}
    if mine[pid] is None: return []
    todo = [pid]
    while todo:
        p = todo.pop(0)
        for c, q in l:
            if q == p and c not in mine and c and (b := born(c)) is not None and b >= mine[p]: mine[c] = b; todo.append(c)
    return list(mine)
def end(p):
    """Ends a program we started (its Popen) and what it started itself, nobody else. Once it has ended by itself its number may be somebody else's: then nothing is done."""
    if p.poll() is not None: return
    if os.name != "nt": p.kill(); p.wait(); return
    k = ctypes.WinDLL("kernel32"); k.OpenProcess.restype = w.HANDLE; k.TerminateProcess.argtypes = [w.HANDLE, w.UINT]; k.CloseHandle.argtypes = [w.HANDLE]
    for n in family(p.pid)[1:]:
        if h := k.OpenProcess(1, False, n): k.TerminateProcess(h, 1); k.CloseHandle(h)
    p.kill(); p.wait()
def adopted(args, cwd=None, flags=0x08000000 | 0x200):
    """Starts a program that is to outlive its starter, as a child of the desktop (explorer.exe) -> its number. Left as the child of a starter that ends, it would keep a number that soon belongs to somebody else, and whoever ends that somebody with all its children ends it too. What it writes it has to put into a file itself. None: no desktop, nothing was started."""
    import subprocess; k = ctypes.WinDLL("kernel32", use_last_error=True); u = ctypes.WinDLL("user32"); u.GetShellWindow.restype = w.HWND; n = w.DWORD(); u.GetWindowThreadProcessId(w.HWND(u.GetShellWindow()), ctypes.byref(n)); k.OpenProcess.restype = w.HANDLE; h = k.OpenProcess(0x80, False, n.value) if n.value else None
    if not h: return None
    class S(ctypes.Structure): _fields_ = [("size", w.DWORD), ("names", ctypes.c_void_p * 3), ("nums", w.DWORD * 8), ("show", w.WORD), ("more", w.WORD), ("rest", ctypes.c_void_p * 4), ("list", ctypes.c_void_p)]
    size = ctypes.c_size_t(); k.InitializeProcThreadAttributeList(None, 1, 0, ctypes.byref(size)); b = ctypes.create_string_buffer(size.value); k.UpdateProcThreadAttribute.argtypes = [ctypes.c_void_p, w.DWORD, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_void_p]; v = w.HANDLE(h); i = (ctypes.c_uint64 * 3)(); s = S(); s.size = ctypes.sizeof(S)
    ok = k.InitializeProcThreadAttributeList(b, 1, 0, ctypes.byref(size)) and k.UpdateProcThreadAttribute(b, 0, 0x20000, ctypes.byref(v), ctypes.sizeof(v), None, None); s.list = ctypes.addressof(b)
    e = ctypes.create_unicode_buffer("".join(f"{x}={y}\0" for x, y in sorted(os.environ.items(), key=lambda z: z[0].upper())) + "\0"); c = ctypes.create_unicode_buffer(subprocess.list2cmdline([str(a) for a in args]))
    ok = ok and k.CreateProcessW(None, c, None, None, False, flags | 0x80000 | 0x400, e, str(cwd) if cwd else None, ctypes.byref(s), ctypes.byref(i)); x = ctypes.get_last_error(); k.CloseHandle(w.HANDLE(h))
    if not ok: raise ctypes.WinError(x)
    k.CloseHandle(w.HANDLE(i[0])); k.CloseHandle(w.HANDLE(i[1])); return i[2] & 0xffffffff
