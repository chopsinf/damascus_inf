# SPDX-License-Identifier: GPL-2.0-or-later
"""Python runs this by itself at every start when mac/site is in PYTHONPATH (mac/host.py sees to that). It puts right what our programs take from Windows, so that their files stay as they are.
D1_MAC_TEST=1: on Windows, for mac/mactest.py: everything of Windows our own code could call is taken away first."""
import ctypes, os, socket, sys
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
if os.environ.get('D1_MAC_TEST') and os.name == 'nt':
    import subprocess
    class Gone:
        def __init__(s, *a, **k): raise AttributeError('this is Windows only')
    ctypes.WinDLL = ctypes.OleDLL = ctypes.PyDLL = ctypes.CDLL = Gone; ctypes.__dict__.pop('windll', None); ctypes.__dict__.pop('oledll', None); sys.modules['winreg'] = sys.modules['winsound'] = sys.modules['msvcrt'] = None
    was = subprocess.Popen.__init__
    def strict(s, *a, **k):
        if k.get('creationflags'): raise ValueError('creationflags is only supported on Windows platforms')      # word for word what a Mac says
        was(s, *a, **k)
    subprocess.Popen.__init__ = strict
if os.name != 'nt' or os.environ.get('D1_MAC_TEST'):
    import subprocess
    if not hasattr(socket, 'SO_EXCLUSIVEADDRUSE'): socket.SO_EXCLUSIVEADDRUSE = socket.SO_REUSEADDR      # on a Mac an address is exclusive anyway; this one lets us have it back at once after a restart
    now = subprocess.Popen.__init__
    def start(s, *a, **k): k.pop('creationflags', None); now(s, *a, **k)      # "no console window": a Mac opens none
    subprocess.Popen.__init__ = start
    full = socket.getfqdn; socket.getfqdn = lambda n='': n if n.startswith('127.') else full(n)      # http.server asks for the name of its address; a Mac thinks about 127.0.0.27 for many seconds
    import aes_anywhere; sys.modules['aes'] = aes_anywhere      # server/aes.py asks bcrypt.dll
