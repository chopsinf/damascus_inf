# SPDX-License-Identifier: GPL-2.0-or-later
"""server/aes.py against the "cryptography" package, thousands of random cases both ways, and what a packet costs. aestest.py [CASES=3000]"""
import os, random, secrets, sys, time; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'server')); import aes
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM, ChaCha20Poly1305
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives import hashes
N = int(sys.argv[1]) if len(sys.argv) > 1 else 3000; b = secrets.token_bytes; size = lambda: random.choice((0, 1, 15, 16, 17, 63, 64, 65, random.randrange(300), random.randrange(1500), random.randrange(40000) if random.random() < .1 else 1100))
def refused(f):
    try: f()
    except aes.InvalidTag: return True
def sealed(name, new, old, keys):
    for i in range(N):
        k, n, d, a = b(random.choice(keys)), b(12), b(size()), random.choice((None, b'', b(16), b(random.randrange(1, 90)))); x, y = new(k), old(k); c = x.encrypt(n, d, a); assert c == y.encrypt(n, d, a), (name, len(d)); assert x.decrypt(n, c, a) == d == y.decrypt(n, x.encrypt(n, d, a), a)
        j = random.randrange(len(c)); assert refused(lambda: x.decrypt(n, c[:j] + bytes([c[j] ^ 1 << random.randrange(8)]) + c[j + 1:], a)) and refused(lambda: x.decrypt(n, c, (a or b'') + b'x')) and refused(lambda: x.decrypt(n, c[:random.randrange(16)], a))
    print(f'{name}: {N} cases the same, every changed one refused')
def cost(name, c, n=300):
    for z in (64, 300, 1200):
        d, k = b(z), b(12); t = time.perf_counter(); [c.decrypt(k, c.encrypt(k, d, None), None) for _ in range(n)]; print(f'   {name}, {z} bytes: {(time.perf_counter() - t) / n / 2 * 1e6:.0f} us one way')
sealed('AES-GCM', aes.AESGCM, AESGCM, (16, 32)); aes.CHACHA and sealed('ChaCha20-Poly1305 of Windows', aes.ByWindows, ChaCha20Poly1305, (32,)); sealed('ChaCha20-Poly1305 by hand', aes.ByHand, ChaCha20Poly1305, (32,))
for i in range(N):
    k, v, d = b(random.choice((16, 32))), b(16), b(16 * random.randrange(0, 40)); e = Cipher(algorithms.AES(k), modes.CBC(v)).encryptor(); c = e.update(d) + e.finalize(); assert aes.cbc(k, v, d) == c and aes.cbc(k, v, c, True) == d
    s, l, t, f = b(random.randrange(1, 80)), random.randrange(1, 300), b(random.choice((0, 32, 70))), b(random.randrange(30)); assert aes.hkdf(s, l, t, f) == HKDF(hashes.SHA256(), l, t, f).derive(s)
print(f'AES-CBC and HKDF: {N} cases the same')
cost('AES-GCM', aes.AESGCM(b(16))); aes.CHACHA and cost('ChaCha20 of Windows', aes.ByWindows(b(32))); cost('ChaCha20 by hand', aes.ByHand(b(32))); cost('ChaCha20 of the package', ChaCha20Poly1305(b(32)))
