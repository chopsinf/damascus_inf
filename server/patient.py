# SPDX-License-Identifier: GPL-2.0-or-later
"""Windows refuses to open a file in the very moment in which another program puts a new one in its place (os.replace), and refuses to replace one that somebody reads: PermissionError, over after milliseconds. Whoever took that for "there is no such file" began anew with an empty one, or ended (1 Jan 2027)."""
import os, time
def calm(do, *a, wait=1.0, **k):
    """do(*a, **k), again for up to `wait` seconds while Windows refuses it. A file that is not there is told at once."""
    end = time.monotonic() + wait
    while True:
        try: return do(*a, **k)
        except PermissionError:
            if time.monotonic() > end: raise
            time.sleep(.01)
def look(f, **k): return calm(open, f, **{'encoding': 'utf-8', **k})
def put(a, b): calm(os.replace, a, b)
