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
