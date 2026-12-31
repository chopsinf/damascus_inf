# SPDX-License-Identifier: GPL-2.0-or-later
"""Which cipher does this computer have, does it make the same bytes as the one by hand, and does the bridge notice when it does not? ciphertest.py [PACKETS=3000]. Talks to nobody."""
import os, sys, time, random; os.environ.setdefault('D1_PARTY', '1'); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import bridge, aes
N = int(sys.argv[1]) if len(sys.argv) > 1 else 3000; bad = []; said = []; bridge.say = lambda *a: said.append(' '.join(map(str, a)))
def ok(w, x): print('ok   ' if x else 'WRONG', w, flush=True); x or bad.append(w)
hand = aes.ByHand; quick = bridge.ChaCha20Poly1305; gcm = getattr(aes, 'HandGCM', None); print('here:', getattr(aes, 'WITH', 'Windows'), '/', quick.__name__, '/', aes.AESGCM.__name__)
same = n = 0; random.seed(5)
for i in range(N):
    k, c, d, e = os.urandom(32), os.urandom(12), os.urandom(random.choice((i % 80, random.randrange(1500), 16 * random.randrange(90)))), os.urandom(random.choice((0, 16, 16, random.randrange(40)))); x = quick(k).encrypt(c, d, e); n += 1; good = x == hand(k).encrypt(c, d, e) and quick(k).decrypt(c, x, e) == d and hand(k).decrypt(c, x, e) == d
    for y, f in ((bytes((x[0] ^ 1,)) + x[1:], e), (x, e + b'1'), (x[:-1], e)):
        try: quick(k).decrypt(c, y, f); good = False
        except aes.InvalidTag: pass
    if gcm: g = aes.AESGCM(k[:16]); z = g.encrypt(c, d, e); good = good and z == gcm(k[:16]).encrypt(c, d, e) and g.decrypt(c, z, e) == d
    same += good
ok(f'{same} of {n} packets the same as by hand, ChaCha20{" and AES-GCM" if gcm else ""}, and changed ones refused', same == n)
import threading; k = quick(bytes(32)); want = [hand(bytes(32)).encrypt(bytes(12), bytes((j,)) * 700, b'') for j in range(8)]; wrong = []
def many(j):
    for _ in range(1500): k.encrypt(bytes(12), bytes((j,)) * 700, b'') == want[j] and k.decrypt(bytes(12), want[j], b'') == bytes((j,)) * 700 or wrong.append(j)
t = [threading.Thread(target=many, args=(j,)) for j in range(8)]; [x.start() for x in t]; [x.join() for x in t]; ok('eight threads with one key do not disturb each other', not wrong)
r = bridge.prove(); ok(f'the bridge says: {said[-1]}', r is (quick is not hand) and bridge.ChaCha20Poly1305 is quick)
if quick is not hand:
    class Odd(quick):
        def encrypt(s, n, d, a): x = super().encrypt(n, d, a); return x if len(d) != 65 else x[:-1] + bytes((x[-1] ^ 1,))
    class Trusting(quick):
        def decrypt(s, n, d, a):
            try: return super().decrypt(n, d, a)
            except aes.InvalidTag: return b''
    class Broken(quick):
        def encrypt(s, *a): raise OSError('failed')
    for c in (Odd, Trusting, Broken): bridge.ChaCha20Poly1305 = c; r = bridge.prove(); ok(f'{c.__name__}: {said[-1]}', r is False and bridge.ChaCha20Poly1305 is hand)
    bridge.ChaCha20Poly1305 = hand; ok('none there: ' + (bridge.prove() or said[-1]), 'BY HAND' in said[-1]); bridge.ChaCha20Poly1305 = quick
for name, c in dict(quick=quick, hand=hand).items():
    for z in (60, 300, 1200):
        q = c(bytes(32)); d = bytes(z); m = 4000 if c is quick else 400; l = []
        for _ in range(5): t = time.perf_counter(); [q.encrypt(bytes(12), d, bytes(16)) for _ in range(m)]; l.append((time.perf_counter() - t) / m * 1e6)
        print(f'   {name:6} {z:5} bytes: {sorted(l)[2]:7.1f} us a packet (slowest of five rounds {max(l):.1f})')
print('cipher test:', 'FAIL ' + str(bad) if bad else 'pass'); sys.exit(bool(bad))
