# SPDX-License-Identifier: GPL-2.0-or-later
"""Talk to the running game (started with D1_LIVE=1, for example by tools/play.sh). Commands as in shim/src/live.rs:
   live.py "press A" "stick LX+ 15 LY+ 11" "wait 30" "clip menu 12 6" "until some log text 20" log
A clip becomes one sheet: logs/NAME.png (read left to right). 'log' prints what the game said since the last 'log'; 'log PATTERN' only matching lines."""
import socket, sys, glob, os, re
os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')); sys.path.insert(0, 'tools'); import strip
ME = os.environ.get('D1_ME') or '1'; L = open(f'logs/.now{ME}').read().strip() if os.path.exists(f'logs/.now{ME}') else max(f for f in glob.glob('logs/2*.log') if '.server' not in f); s = socket.create_connection(('127.0.0.1', int(os.environ.get('D1_LIVE_PORT', 8097))), 5); s.settimeout(130); f = s.makefile('r', encoding='utf-8', errors='replace'); M = 'logs/.mark'
def log(pat):
    b = open(L, 'rb').read(); k, at = (open(M).read().split('|') + ['0'])[:2] if os.path.exists(M) else ('', '0'); at = int(at) if k == L else 0; open(M, 'w').write(f'{L}|{len(b)}')
    for l in b[at:].decode('utf-8', 'replace').splitlines():
        if not re.search(r'RENDERER|SHADER|PRESENT #|_fsopen|last network update|GPU: |INPUT|LIVE|sees game|CreateFileW|GetFileAttributes', l) and (not pat or re.search(pat, l)): print('  ', l[1:300])
A = []
for c in sys.argv[1:]: A += [l.strip() for l in open(c[1:]) if l.strip()] if c[0] == '@' else [c]      # @FILE: commands from a file, e.g. @tools/launch.txt (orbit -> Elimination, pointing at Launch)
for c in A:
    if c.split()[0] == 'log': log(c[4:]); continue
    w = c.split()
    if w[0] == 'clip':
        for x in glob.glob(f'{L}.live-{w[1]}-*.bmp'): os.remove(x)
    s.sendall((c + '\n').encode()); 
    try: r = f.readline().strip()
    except ConnectionError: r = 'the game has ended'
    print(c, '->', r)
    if w[0] == 'clip':
        F = sorted(glob.glob(f'{L}.live-{w[1]}-*.bmp')); n = len(F); W = int(w[4]) if len(w) > 4 else 480
        if F: strip.sheet(f'logs/{w[1]}.png', 1 if n == 1 else 2 if n < 5 else 4 if n < 13 or W > 400 else 5, W, F); print(f'   logs/{w[1]}.png, {n} pictures')
        for x in F: os.remove(x)
