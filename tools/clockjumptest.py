# SPDX-License-Identifier: GPL-2.0-or-later
"""Somebody sets the clock of a PC while a match goes on (Windows did it on 31 Dec 2026, eight seconds forward, and every line of a star broke at once). Two real copies of tools/bridge.py with a connection between them, once over TCP and once over UDP with lost packets; the clock of one, then of the other goes 8 seconds forward, again and again, and 8 back, and no line may break. Meanwhile the connection says next to nothing, as in a match, whose packets take another way: every word on it is a sign of life, and one every few milliseconds hid the fault. A single jump is only noticed if the next look comes before the next word, so there are several.     clockjumptest.py     no game, a minute and a half; addresses and ports of its own"""
import os, random, re, runpy, shutil, socket, subprocess, sys, tempfile, threading, time; from pathlib import Path
R = Path(__file__).resolve().parent.parent
if sys.argv[1:2] == ['run']:      # one of the two: time.time() is moved by the number in a file, as when the PC's clock is set; time.monotonic() stays as it is, nobody can set that
    f, real = Path(sys.argv[2]), time.time; sys.path[:0] = [str(R / 'tools'), str(R / 'server')]
    try: import importlib, types; stopwatch = importlib.import_module('stopwatch'); stopwatch.clock = types.SimpleNamespace(time=real, monotonic=time.monotonic)
    except ImportError: pass
    def moved():
        try: return real() + float(f.read_text() or 0)
        except (OSError, ValueError): return real()
    time.time = moved; sys.argv = sys.argv[3:]; runpy.run_path(sys.argv[0], run_name='__main__'); sys.exit()
bad = 0
def ok(what, x, more=''):
    global bad; bad += not x; print('  ok  ' if x else '  FAIL', what, '' if x else more, flush=True)
def until(f, s=15):
    e = time.monotonic() + s
    while time.monotonic() < e:
        if f(): return True
        time.sleep(.05)
def free(net):
    l = []
    try:
        for i in (61, 67): x = socket.socket(); l.append(x); x.bind((f'127.0.{net}.{i}', 8090))
        return True
    except OSError: return False
    finally: [x.close() for x in l]
def line(via):
    X, Y = [str(i) for i in random.sample(range(216, 254), 38) if free(i)][:2]; s = socket.socket(); s.bind(('127.0.0.1', 0)); P = str(s.getsockname()[1]); s.close(); D = Path(tempfile.mkdtemp(prefix='clock')); run = []; stop = []; l = socket.socket(); c = None; at = dict(host=0, join=0)
    env = dict({k: v for k, v in os.environ.items() if not k.startswith('D1_')}, D1_VIA=via, D1_FRIENDS=str(D / 'none' / 'friends.txt'), **(dict(D1_LAG='0,0,3') if via == 'udp' else {}))
    def start(net, *a):
        said = []; p = subprocess.Popen([sys.executable, '-u', __file__, 'run', str(D / a[0]), str(R / 'tools' / 'bridge.py'), *a], env=dict(env, D1_NET=net), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors='replace'); run.append(p); threading.Thread(target=lambda: [said.append(x.strip()) for x in p.stdout], daemon=True).start(); return said
    def echo(c):
        try:
            while d := c.recv(4096): c.sendall(d)
        except OSError: pass
    def serve():
        try:
            while True: threading.Thread(target=echo, args=(l.accept()[0],), daemon=True).start()
        except OSError: pass
    try:
        H = start(X, 'host', 'PORT=' + P, 'MINE=61', 'THEIRS=67'); up = until(lambda: any('PC: ' in x for x in H)); ok(via + ': one is up', up, H)
        if not up: return
        code = next(x for x in H if 'PC: ' in x).split('PC: ')[1]; l.bind((f'127.0.{X}.61', 8090)); l.listen(8); threading.Thread(target=serve, daemon=True).start()
        J = start(Y, 'join', '127.0.0.1', code, 'PORT=' + P, 'MINE=67', 'THEIRS=61'); up = until(lambda: any('player 61' in x for x in J)); ok(via + ': the other one is connected', up, J)
        if not up: return
        c = socket.create_connection((f'127.0.{Y}.61', 8090), 5, (f'127.0.{Y}.67', 0)); c.settimeout(15); worst, sent, pause = [0.0], [0], [.03]
        def talk():      # a connection of the game runs through all of it: every word comes back, in order
            try:
                while not stop:
                    t = time.monotonic(); d = b'%8d' % sent[0]; c.sendall(d); r = b''
                    while len(r) < 8:
                        if not (x := c.recv(8 - len(r))): raise OSError('closed')
                        r += x
                    if r != d: raise OSError(f'{r} for {d}')
                    sent[0] += 1; worst[0] = max(worst[0], time.monotonic() - t); time.sleep(pause[0])
            except OSError as e: stop.append(repr(e))
        threading.Thread(target=talk, daemon=True).start(); time.sleep(2)
        for who, name in (('host', 'one'), ('join', 'the other')):
            for steps, by, secs, rest, how in ((10, 8, 1.13, 3, 'ten times 8 s forward'), (1, -8, 6, .03, '8 s back')):      # back: with many words, as one that gets lost would not be sent again for eight seconds
                pause[0] = rest; time.sleep(2); n = len(H), len(J)
                for _ in range(steps): at[who] += by; (D / who).write_text(str(at[who])); time.sleep(secs)
                new = [x for x in H[n[0]:] + J[n[1]:] if re.search('is back|broke|lost|gone|has left', x)]; ok(f'{via}: the clock of {name} goes {how}, no line breaks', not new and not stop, f'{len(new)} times: {new[:2]} {stop}')
            pause[0] = .03
        ok(f'{via}: {sent[0]} words there and back, the slowest took {worst[0] * 1000:.0f} ms', sent[0] > 150 and worst[0] < 2.5 and not stop, stop)
    finally:
        stop.append(''); [p.kill() for p in run]; [p.wait(5) for p in run]; l.close(); c and c.close(); shutil.rmtree(D, ignore_errors=True)
if __name__ == '__main__': line('tcp'); line('udp'); print('clock jump test:', 'pass' if not bad else f'{bad} BAD', flush=True); os._exit(bool(bad))
