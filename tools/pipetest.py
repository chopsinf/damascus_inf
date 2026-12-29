"""bridge.py's Pipe on a bad line: 25 ms one way, 10 ms jitter, 2 % lost, out of order. Both ways at once, everything has to arrive in order. pipetest.py"""
import os; os.environ.setdefault('D1_FRIENDS', os.devnull + '-none/friends.txt')      # the real list stays as it is
import os, sys, time, socket, threading; os.environ['D1_LAG'] = '25,10,2'; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import bridge as b, struct
u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); u.bind(('127.0.0.1', 31290)); far = {}
def post():
    while True:
        try: d, a = u.recvfrom(4096)
        except OSError: continue
        k, n = struct.unpack('>BI', d[12:17]); far.setdefault('p', None) or far.update(p=b.Pipe(d[4:12], lambda x, a=a: u.sendto(x, a), a, u.family)); far['p'].came(k, n, d[17:])
threading.Thread(target=post, daemon=True).start(); t = time.time(); p = b.pipe_to('127.0.0.1', 31290); print(f'there after {time.time() - t:.2f} s'); q = far['p']; ok = True
A, B = os.urandom(1_500_000), os.urandom(400_000); got = {}
def hear(k, s, n):
    x = bytearray()
    while len(x) < n and (d := s.recv(65536)): x += d
    got[k] = bytes(x), time.time()
t = time.time(); T = [threading.Thread(target=f, args=a) for f, a in ((hear, ('A', q, len(A))), (hear, ('B', p, len(B))), (p.sendall, (A,)), (q.sendall, (B,)))]; [x.start() for x in T]; [x.join(40) for x in T]
for k, w in (('A', A), ('B', B)): g = got.get(k, (b'', 0)); ok &= g[0] == w; print(k, len(w), 'bytes', 'whole and in order' if g[0] == w else 'WRONG', f'{len(w) / 1e3 / max(.01, g[1] - t):.0f} KB/s')
L = []; q.settimeout(5)
for i in range(60): t = time.time(); p.sendall(b'x' * 200); q.recv(200); L.append(time.time() - t); time.sleep(.02)
L.sort(); print(f'small words one way: middle {1000 * L[30]:.0f} ms, slowest {1000 * L[-1]:.0f} ms'); p.close(); time.sleep(.3); ok &= q.over; print('pipe test:', 'pass' if ok else 'FAIL', flush=True); os._exit(not ok)
