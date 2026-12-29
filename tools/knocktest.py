# SPDX-License-Identifier: GPL-2.0-or-later
"""bridge.knock_at, the moment one way in has worked while another is still being looked up: what comes in late must not end the line (up to v0.1.3 it did). knocktest.py [bridge file]"""
import importlib.util, os, socket, sys, threading, time
os.environ.setdefault('D1_FRIENDS', os.devnull + '-none/friends.txt'); T = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, T)
p = importlib.util.spec_from_file_location('b', sys.argv[1] if len(sys.argv) > 1 else os.path.join(T, 'bridge.py')); b = importlib.util.module_from_spec(p); p.loader.exec_module(b)
class Wire:
    """Says hello and is slow about it: meanwhile the other ways report."""
    def __init__(s, c, code, first): s.c = c
    def send(s, x): time.sleep(.4)
    def read(s): return b'in'
b.Wire = Wire; l = socket.socket(); l.bind(('127.0.0.1', 0)); l.listen(16); port = l.getsockname()[1]; bad = 0; real = socket.getaddrinfo
def slow(h, p, f=0, t=0, *a, **k):
    if t == socket.SOCK_DGRAM: time.sleep(.15)
    return real(h, p, f, t, *a, **k)
socket.getaddrinfo = slow; hole = b.Hole(0)
for name, w in (('one place, by TCP and UDP', [('127.0.0.1', port, '')]), ('three places', [('127.0.0.1', port, ''), ('127.0.0.1', 9, '='), ('localhost', 9, '~')]), ('a name that does not exist beside it', [('nowhere.invalid', 9, ''), ('127.0.0.1', port, '')])):
    hole.known.clear()
    try: r = b.knock_at(hole, w, b'code', b'hello')[1] == b'in'
    except Exception as e: r = False; print('      ', type(e).__name__, e)
    print('  ok  ' if r else '  FAIL', name); bad += not r
print('knock test:', 'FAIL' if bad else 'pass'); sys.stdout.flush(); os._exit(bool(bad))
