# SPDX-License-Identifier: GPL-2.0-or-later
"""The same as server/aes.py without Windows. AES: macOS itself (CommonCrypto, its public CCCrypt), else worked out here. If the "cryptography" package is installed it does everything, which is by far the quickest.
Compared byte for byte with server/aes.py by mac/mactest.py; CommonCrypto also proves itself with a known example at every start, or it is not used."""
import array, ctypes as C, hashlib, hmac, os
class InvalidTag(Exception): "Not made with this key, or changed on the way."
WITH = 'nothing'
# ---- AES by hand
def _boxes():
    p = q = 1; s = [0] * 256
    while True:
        p = p ^ (p << 1) & 255 ^ (0x1b if p & 128 else 0); q ^= q << 1; q ^= q << 2; q ^= q << 4; q &= 255; q ^= 9 if q & 128 else 0
        r = lambda n: (q << n | q >> 8 - n) & 255; s[p] = q ^ r(1) ^ r(2) ^ r(3) ^ r(4) ^ 0x63
        if p == 1: break
    s[0] = 0x63; i = [0] * 256
    for a, b in enumerate(s): i[b] = a
    return s, i
SBOX, BACK = _boxes()
def _m(a, b):
    r = 0
    while b: r ^= a if b & 1 else 0; a = a << 1 ^ (0x11b if a & 128 else 0); b >>= 1
    return r
_w = lambda *b: int.from_bytes(bytes(b), 'big'); _turn = lambda t, n: [(x >> n | x << 32 - n) & 0xFFFFFFFF for x in t]
E0 = [_w(_m(s, 2), s, s, _m(s, 3)) for s in SBOX]; E1, E2, E3 = _turn(E0, 8), _turn(E0, 16), _turn(E0, 24)
D0 = [_w(_m(s, 14), _m(s, 9), _m(s, 13), _m(s, 11)) for s in BACK]; D1, D2, D3 = _turn(D0, 8), _turn(D0, 16), _turn(D0, 24)
class ByHandAES:
    def __init__(s, key):
        n = len(key) // 4; w = [int.from_bytes(key[4*i:4*i+4], 'big') for i in range(n)]; c = 1; sub = lambda x: _w(*(SBOX[b] for b in x.to_bytes(4, 'big')))
        if len(key) not in (16, 24, 32): raise ValueError('no such key')
        for i in range(n, 4 * (n + 7)):
            t = w[-1]
            if i % n == 0: t = sub((t << 8 | t >> 24) & 0xFFFFFFFF) ^ c << 24; c = _m(c, 2)
            elif n > 6 and i % n == 4: t = sub(t)
            w.append(w[i-n] ^ t)
        s.e = [w[i:i+4] for i in range(0, len(w), 4)]; f = lambda x: D0[SBOX[x >> 24]] ^ D1[SBOX[x >> 16 & 255]] ^ D2[SBOX[x >> 8 & 255]] ^ D3[SBOX[x & 255]]; r = s.e[::-1]; s.d = [r[0], *([f(x) for x in k] for k in r[1:-1]), r[-1]]
    def go(s, data, back=False):
        K = s.d if back else s.e; A, B, G, H, S, j = (D0, D1, D2, D3, BACK, 3) if back else (E0, E1, E2, E3, SBOX, 1); l = 4 - j; o = array.array('I'); q = array.array('I', bytes(data)); q.byteswap(); first, last, mid = K[0], K[-1], K[1:-1]
        for i in range(0, len(q), 4):
            v = [q[i+z] ^ first[z] for z in range(4)]
            for k in mid: v = [A[v[z] >> 24] ^ B[v[(z + j) % 4] >> 16 & 255] ^ G[v[(z + 2) % 4] >> 8 & 255] ^ H[v[(z + l) % 4] & 255] ^ k[z] for z in range(4)]
            o.extend((S[v[z] >> 24] << 24 | S[v[(z + j) % 4] >> 16 & 255] << 16 | S[v[(z + 2) % 4] >> 8 & 255] << 8 | S[v[(z + l) % 4] & 255]) ^ last[z] for z in range(4))
        o.byteswap(); return o.tobytes()
class ByMac:
    """CCCrypt(what: 0 there 1 back, 0 = AES, 2 = block by block, ..), in libSystem of every macOS."""
    lib = None
    def __init__(s, key): s.key = bytes(key)
    def go(s, data, back=False):
        data = bytes(data); n = len(data); o = C.create_string_buffer(n + 1); z = C.c_size_t()
        if ByMac.lib.CCCrypt(int(back), 0, 2, s.key, len(s.key), None, data, n, o, n, C.byref(z)) or z.value != n: raise OSError('CCCrypt')
        return o.raw[:n]
Blocks = ByHandAES
def _known(k):
    a, t = bytes(range(32)), bytes(17 * i for i in range(16)); c = k(a).go(t); return c.hex() == '8ea2b7ca516745bfeafc49904b496089' and k(a).go(c, True) == t      # FIPS 197, C.3
assert _known(ByHandAES); WITH = 'by hand'
try:
    ByMac.lib = C.CDLL('/usr/lib/libSystem.dylib'); ByMac.lib.CCCrypt.argtypes = [C.c_uint32] * 3 + [C.c_char_p, C.c_size_t, C.c_char_p, C.c_char_p, C.c_size_t, C.c_void_p, C.c_size_t, C.POINTER(C.c_size_t)]; ByMac.lib.CCCrypt.restype = C.c_int32
    if _known(ByMac): Blocks = ByMac; WITH = 'CommonCrypto'
except (OSError, AttributeError): pass
# ---- GCM over it
RED = []
for _i in range(256):
    _r = _i
    for _ in range(8): _r = _r >> 1 ^ (0xE1 << 120 if _r & 1 else 0)
    RED.append(_r)
class AESGCM:
    def __init__(s, key):
        s.k = Blocks(key); h = int.from_bytes(s.k.go(bytes(16)), 'big'); t = [0] * 256; i = 128
        while i: t[i] = h; h = h >> 1 ^ (0xE1 << 120 if h & 1 else 0); i >>= 1
        for i in (2, 4, 8, 16, 32, 64, 128):
            for j in range(1, i): t[i + j] = t[i] ^ t[j]
        s.t = t
    def tag(s, nonce, c, aad, first):
        m = aad + bytes(-len(aad) % 16) + c + bytes(-len(c) % 16) + (8 * len(aad)).to_bytes(8, 'big') + (8 * len(c)).to_bytes(8, 'big'); y = 0; T = s.t; R = RED
        for i in range(0, len(m), 16):
            z = 0
            for b in reversed((y ^ int.from_bytes(m[i:i+16], 'big')).to_bytes(16, 'big')): z = z >> 8 ^ R[z & 255] ^ T[b]
            y = z
        return (y ^ int.from_bytes(first, 'big')).to_bytes(16, 'big')
    def work(s, nonce, data, aad, back):
        if len(nonce) != 12: raise ValueError('the nonce has 12 bytes')
        n = len(data); q = s.k.go(b''.join(bytes(nonce) + i.to_bytes(4, 'big') for i in range(1, 2 + (n + 15) // 16))); o = (int.from_bytes(data, 'big') ^ int.from_bytes(q[16:16+n], 'big')).to_bytes(n, 'big'); return o, s.tag(nonce, data if back else o, bytes(aad or b''), q[:16])
    def encrypt(s, nonce, data, aad): o, t = s.work(nonce, bytes(data), aad, False); return o + t
    def decrypt(s, nonce, data, aad):
        if len(data) < 16: raise InvalidTag
        data = bytes(data); o, t = s.work(nonce, data[:-16], aad, True)
        if not hmac.compare_digest(t, data[-16:]): raise InvalidTag
        return o
def cbc(key, iv, data, back=False):
    if len(data) % 16 or len(iv) != 16: raise ValueError('whole blocks only')
    data, iv = bytes(data), bytes(iv); k = Blocks(key); n = len(data)
    if back: return (int.from_bytes(k.go(data, True), 'big') ^ int.from_bytes((iv + data)[:n], 'big')).to_bytes(n, 'big') if n else b''
    o = [iv]
    for i in range(0, n, 16): o.append(k.go((int.from_bytes(data[i:i+16], 'big') ^ int.from_bytes(o[-1], 'big')).to_bytes(16, 'big')))
    return b''.join(o[1:])
def hkdf(secret, length, salt, info):
    k = hmac.digest(salt or bytes(32), secret, 'sha256'); o = t = b''
    while len(o) < length: t = hmac.digest(k, t + info + bytes([len(o) // 32 + 1]), 'sha256'); o += t
    return o[:length]
# ---- ChaCha20-Poly1305: the part of server/aes.py that is worked out by hand and needs no Windows
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'server', 'aes.py'), encoding='utf-8') as _f: _t = _f.read()
_a, _b = _t.index('def stream(key, nonce, first, n):'), _t.index('class ByWindows('); exec(compile(_t[_a:_b], 'server/aes.py, by hand', 'exec')); ChaCha20Poly1305 = ByHand
# ---- macOS's own ciphers. CommonCrypto offers neither of these two in public; what it is made of (corecrypto, whose sources Apple publishes) does. Up to 30 Dec 2026 every match packet of a star went through the way by hand above
class Core:
    """Of corecrypto: the two ciphers in one call each. A state belongs to the call alone, so any number of threads may have the same key."""
    P, Z, B = C.c_void_p, C.c_size_t, C.c_char_p
    def __init__(s):
        P, Z, B = s.P, s.Z, s.B; l = s.l = C.PyDLL('/usr/lib/system/libcorecrypto.dylib')
        for f in ('ccchacha20poly1305_info', 'ccaes_gcm_encrypt_mode', 'ccaes_gcm_decrypt_mode'): x = getattr(l, f); x.restype = P; x.argtypes = ()
        for f in ('ccchacha20poly1305_encrypt_oneshot', 'ccchacha20poly1305_decrypt_oneshot'): x = getattr(l, f); x.restype = C.c_int; x.argtypes = (P, B, B, Z, B, Z, B, P, P)
        l.ccgcm_one_shot.restype = C.c_int; l.ccgcm_one_shot.argtypes = (P, Z, B, Z, B, Z, B, Z, B, P, Z, P); s.info, s.seal, s.open = l.ccchacha20poly1305_info(), l.ccaes_gcm_encrypt_mode(), l.ccaes_gcm_decrypt_mode()
class CoreKey:
    lib = None; size = 32
    def __init__(s, key):
        if len(key) != s.size: raise ValueError(f'the key has {s.size} bytes')
        s.key = bytes(key)
    def go(s, nonce, d, aad, o, t, back): f = s.lib.l; return (f.ccchacha20poly1305_decrypt_oneshot if back else f.ccchacha20poly1305_encrypt_oneshot)(s.lib.info, s.key, nonce, len(aad), aad, len(d), d, o, t)
    def encrypt(s, nonce, data, aad):
        if len(nonce) != 12: raise ValueError('the nonce has 12 bytes')
        d = bytes(data); o = C.create_string_buffer(len(d) + 16)
        if s.go(bytes(nonce), d, bytes(aad or b''), o, C.byref(o, len(d)), False): raise OSError('corecrypto failed')
        return o.raw
    def decrypt(s, nonce, data, aad):
        if len(nonce) != 12: raise ValueError('the nonce has 12 bytes')
        if len(data) < 16: raise InvalidTag
        data = bytes(data); d = data[:-16]; o = C.create_string_buffer(len(d) + 1); t = C.create_string_buffer(data[-16:], 16)
        if s.go(bytes(nonce), d, bytes(aad or b''), o, t, True) or not hmac.compare_digest(t.raw, data[-16:]): raise InvalidTag
        return o.raw[:len(d)]
class CoreGCM(CoreKey):
    size = 16
    def go(s, nonce, d, aad, o, t, back): return s.lib.l.ccgcm_one_shot(s.lib.open if back else s.lib.seal, 16, s.key, 12, nonce, len(aad), aad, len(d), d, o, 16, t)
def held(a, g):
    """Do they make what the way by hand makes, and refuse what was changed?"""
    for n in (0, 1, 15, 16, 17, 64, 300, 1201):
        k, i, d, e = hashlib.sha256(b'%d' % n).digest(), bytes(range(n % 7, n % 7 + 12)), bytes(j * 7 + n & 255 for j in range(n)), bytes(n % 17)
        for q, w, z in ((a, ByHand, k), (g, HandGCM, k[:16])):
            x = q(z).encrypt(i, d, e)
            if x != w(z).encrypt(i, d, e) or q(z).decrypt(i, x, e) != d: return False
            for y, r in ((x[:-1] + bytes((x[-1] ^ 1,)), e), (bytes((x[0] ^ 128,)) + x[1:], e), (x, e + b'x')):
                try: q(z).decrypt(i, y, r); return False
                except InvalidTag: pass
    return True
HandGCM = AESGCM
def _mac():
    """corecrypto, tried out in a process of its own first: should Apple change it one day, that process falls over and not the star."""
    import subprocess, sys
    try:
        if os.environ.get('D1_CORE') == 'no': return None
        if os.environ.get('D1_CORE') not in ('try', 'ok') and subprocess.run([sys.executable, '-I', '-S', '-c', f'import os, runpy; os.environ.update(D1_CORE="try", D1_NO_PACKAGE="1"); raise SystemExit(0 if runpy.run_path({os.path.abspath(__file__)!r})["WITH"] == "corecrypto" else 1)'], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=6).returncode: os.environ['D1_CORE'] = 'no'; return
        lib = Core(); a, g = type('ChaCha20Poly1305', (CoreKey,), dict(lib=lib)), type('AESGCM', (CoreGCM,), dict(lib=lib)); r = (a, g) if held(a, g) else None; os.environ.get('D1_CORE') == 'try' or os.environ.update(D1_CORE='ok' if r else 'no'); return r      # what this process starts need not try it again
    except (OSError, AttributeError, subprocess.SubprocessError): os.environ.get('D1_CORE') == 'try' or os.environ.update(D1_CORE='no')
def _quick():
    """The first of these that is there: OpenSSL beside this Python (python.org's for the Mac has it), macOS itself."""
    import sys; l = [os.path.join(sys.base_prefix, 'lib', x) for x in ('libcrypto.3.dylib', 'libcrypto.so.3')]; o = open_ssl(*(f for f in l if os.path.isfile(f))) if os.environ.get('D1_CORE') != 'try' else None
    return (*o, 'OpenSSL') if o else (*m, 'corecrypto') if sys.platform == 'darwin' and (m := _mac()) else None
if os.environ.get('D1_NO_OPENSSL') != '1' and (_q := _quick()): ChaCha20Poly1305, AESGCM, WITH = _q      # D1_NO_OPENSSL=1: as before
else: WITH += ', but ChaCha20 and GCM BY HAND, slow'
if not os.environ.get('D1_NO_PACKAGE'):
    try:
        from cryptography.exceptions import InvalidTag
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM, ChaCha20Poly1305
        from cryptography.hazmat.primitives.ciphers import Cipher as _C, algorithms as _A, modes as _M
        def cbc(key, iv, data, back=False):
            if len(data) % 16 or len(iv) != 16: raise ValueError('whole blocks only')
            c = _C(_A.AES(bytes(key)), _M.CBC(bytes(iv))); c = c.decryptor() if back else c.encryptor(); return c.update(bytes(data)) + c.finalize()
        WITH = 'the cryptography package'
    except ImportError: pass
