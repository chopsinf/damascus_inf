# SPDX-License-Identifier: GPL-2.0-or-later
"""The ciphers of the servers and the bridge, done by Windows itself (bcrypt.dll), so that nobody has to install a package. Byte for byte what the "cryptography" package makes: tools/aestest.py compares the two.
AES-GCM and AES-CBC are in every Windows 10. ChaCha20-Poly1305 came with Windows 11 (and a late 10 on some PCs): where bcrypt does not know it, the same thing is worked out here, slower (tools/aestest.py measures it), and an older bridge notices no difference; but before that OpenSSL's own library is asked, if it lies beside this Python (class OpenSSL)."""
import array, ctypes as C, hashlib, hmac, os, sys
class InvalidTag(Exception): "Not made with this key, or changed on the way."
B = C.PyDLL("bcrypt.dll")      # PyDLL: a packet takes a few microseconds, giving the interpreter away and getting it back takes longer
P, U, S = C.c_void_p, C.c_uint32, C.c_char_p
class Info(C.Structure):      # BCRYPT_AUTHENTICATED_CIPHER_MODE_INFO
    _fields_ = [("size", U), ("version", U), ("nonce", S), ("nonces", U), ("aad", S), ("aads", U), ("tag", P), ("tags", U), ("mac", P), ("macs", U), ("done", U), ("data", C.c_uint64), ("flags", U)]
for f, a in dict(BCryptOpenAlgorithmProvider=(P, C.c_wchar_p, P, U), BCryptSetProperty=(P, C.c_wchar_p, P, U, U), BCryptGenerateSymmetricKey=(P, P, P, U, S, U, U), BCryptDestroyKey=(P,), BCryptEncrypt=(P, S, U, P, P, U, P, U, P, U), BCryptDecrypt=(P, S, U, P, P, U, P, U, P, U)).items():
    getattr(B, f).argtypes = a; getattr(B, f).restype = U
BAD_TAG = 0xC000A002
def provider(name, mode=None):
    """A handle that is kept for good, or None when this Windows does not know the cipher."""
    h = P()
    if B.BCryptOpenAlgorithmProvider(C.byref(h), name, None, 0): return None
    if mode and B.BCryptSetProperty(h, "ChainingMode", C.create_unicode_buffer(mode), 2 * len(mode) + 2, 0): return None
    return h
GCM, CBC, CHACHA = provider("AES", "ChainingModeGCM"), provider("AES", "ChainingModeCBC"), provider("CHACHA20_POLY1305")
class Key:
    h = None
    def __init__(s, alg, key):
        s.h = P(); r = B.BCryptGenerateSymmetricKey(alg, C.byref(s.h), None, 0, bytes(key), len(key), 0)
        if r: s.h = None; raise OSError(f"bcrypt takes no such key ({r:#x})")
    def __del__(s, end=B.BCryptDestroyKey): s.h and end(s.h)
class Sealed(Key):
    """encrypt gives the text with the 16 bytes of the tag behind it, decrypt wants it so."""
    def info(s, nonce, aad, tag):
        if len(nonce) != 12: raise ValueError("the nonce has 12 bytes")
        return Info(88, 1, nonce, 12, aad or None, len(aad or b""), C.addressof(tag), 16)
    def encrypt(s, nonce, data, aad):
        data = bytes(data); n = len(data); o = C.create_string_buffer(n + 1); t = C.create_string_buffer(16); z = U(); r = B.BCryptEncrypt(s.h, data, n, C.byref(s.info(nonce, aad, t)), None, 0, o, n, C.byref(z), 0)
        if r or z.value != n: raise OSError(f"bcrypt: {r:#x}")
        return o.raw[:n] + t.raw
    def decrypt(s, nonce, data, aad):
        n = len(data) - 16
        if n < 0: raise InvalidTag
        o = C.create_string_buffer(n + 1); t = C.create_string_buffer(bytes(data[n:]), 16); z = U(); r = B.BCryptDecrypt(s.h, bytes(data[:n]), n, C.byref(s.info(nonce, aad, t)), None, 0, o, n, C.byref(z), 0)
        if r == BAD_TAG: raise InvalidTag
        if r or z.value != n: raise OSError(f"bcrypt: {r:#x}")
        return o.raw[:n]
class AESGCM(Sealed):
    def __init__(s, key): super().__init__(GCM, key)
def cbc(key, iv, data, back=False):
    """AES-CBC over whole blocks; filling up is the caller's business."""
    if len(data) % 16 or len(iv) != 16: raise ValueError("whole blocks only")
    k = Key(CBC, key); data = bytes(data); n = len(data); v = C.create_string_buffer(bytes(iv), 16); o = C.create_string_buffer(n + 1); z = U(); r = (B.BCryptDecrypt if back else B.BCryptEncrypt)(k.h, data, n, None, v, 16, o, n, C.byref(z), 0)
    if r: raise OSError(f"bcrypt: {r:#x}")
    return o.raw[:n]
def hkdf(secret, length, salt, info):
    """RFC 5869 with SHA-256."""
    k = hmac.digest(salt or bytes(32), secret, "sha256"); o = t = b""
    while len(o) < length: t = hmac.digest(k, t + info + bytes([len(o) // 32 + 1]), "sha256"); o += t
    return o[:length]

# ---- ChaCha20-Poly1305 by hand (RFC 8439). All blocks of a packet at once: one big number holds the same word of every block, 64 bits apart, so that sums have room
def stream(key, nonce, first, n):
    """n blocks of 64 bytes, counted from first."""
    ones = int.from_bytes(b"\1\0\0\0\0\0\0\0" * n, "little"); M = ones * 0xFFFFFFFF; w = array.array("I", b"expand 32-byte k" + key + bytes(4) + nonce); x = [v * ones for v in w]
    x[12] = int.from_bytes(array.array("Q", ((first + i) & 0xFFFFFFFF for i in range(n))).tobytes(), "little"); start = x[:]
    for _ in range(10):
        for a, b, c, d in ((0, 4, 8, 12), (1, 5, 9, 13), (2, 6, 10, 14), (3, 7, 11, 15), (0, 5, 10, 15), (1, 6, 11, 12), (2, 7, 8, 13), (3, 4, 9, 14)):
            A, Y, G, D = x[a], x[b], x[c], x[d]
            A = A + Y & M; D ^= A; D = (D << 16 | D >> 16) & M; G = G + D & M; Y ^= G; Y = (Y << 12 | Y >> 20) & M
            A = A + Y & M; D ^= A; D = (D << 8 | D >> 24) & M; G = G + D & M; Y ^= G; Y = (Y << 7 | Y >> 25) & M
            x[a], x[b], x[c], x[d] = A, Y, G, D
    o = array.array("I", bytes(64 * n))
    for i in range(16): o[i::16] = array.array("I", (x[i] + start[i] & M).to_bytes(8 * n, "little"))[::2]
    return o.tobytes()
class ByHand:
    def __init__(s, key):
        if len(key) != 32: raise ValueError("the key has 32 bytes")
        s.key = bytes(key)
    def work(s, nonce, data, aad, back):
        if len(nonce) != 12: raise ValueError("the nonce has 12 bytes")
        n = len(data); q = stream(s.key, bytes(nonce), 0, 1 + (n + 63) // 64); o = (int.from_bytes(data, "little") ^ int.from_bytes(q[64:64 + n], "little")).to_bytes(n, "little"); c = data if back else o; aad = aad or b""
        r = int.from_bytes(q[:16], "little") & 0x0FFFFFFC0FFFFFFC0FFFFFFC0FFFFFFF; h = 0; m = aad + bytes(-len(aad) % 16) + c + bytes(-n % 16) + len(aad).to_bytes(8, "little") + n.to_bytes(8, "little")
        for i in range(0, len(m), 16): h = (h + int.from_bytes(m[i:i + 16], "little") + (1 << 128)) * r % ((1 << 130) - 5)
        return o, (h + int.from_bytes(q[16:32], "little") & (1 << 128) - 1).to_bytes(16, "little")
    def encrypt(s, nonce, data, aad): o, t = s.work(nonce, bytes(data), aad, False); return o + t
    def decrypt(s, nonce, data, aad):
        if len(data) < 16: raise InvalidTag
        data = bytes(data); o, t = s.work(nonce, data[:-16], aad, True)
        if not hmac.compare_digest(t, data[-16:]): raise InvalidTag
        return o
# ---- the same out of OpenSSL's libcrypto, one call into it instead of thousands of steps in Python. On Windows 10 and on a Mac every match packet of every player went through ByHand until 30 Dec 2026
class OpenSSL:
    """What key-with-a-tag ciphers need of libcrypto, held against the known example of RFC 8439 before anybody gets it. at: a file, or None for what this process has loaded already."""
    def __init__(s, at):
        P, I, B = C.c_void_p, C.c_int, C.c_char_p; l = s.l = C.PyDLL(at)      # PyDLL: as with bcrypt, a packet is shorter than giving the interpreter away
        l.OPENSSL_init_crypto.argtypes = (C.c_uint64, P); l.OPENSSL_init_crypto.restype = I; l.OPENSSL_init_crypto(0x80, None)      # it reads no settings file: one named by OPENSSL_CONF could make it load a library from anywhere, or switch the cipher off (review, 30 Dec 2026)
        for f, r, a in (('EVP_chacha20_poly1305', P, ()), ('EVP_aes_128_gcm', P, ()), ('EVP_CIPHER_CTX_new', P, ()), ('EVP_CIPHER_CTX_free', None, (P,)), ('EVP_CipherInit_ex', I, (P, P, P, B, B, I)), ('EVP_CipherUpdate', I, (P, P, C.POINTER(I), B, I)), ('EVP_CipherFinal_ex', I, (P, P, C.POINTER(I))), ('EVP_CIPHER_CTX_ctrl', I, (P, I, I, P))): x = getattr(l, f); x.restype = r; x.argtypes = a
class Evp:
    """One key. Several threads use it at once and a cipher's state must have only one user, so there is a small heap of states."""
    lib = None; kind = 'EVP_chacha20_poly1305'; size = 32
    def __init__(s, key):
        if len(key) != s.size: raise ValueError(f'the key has {s.size} bytes')
        s.key = bytes(key); s.heap = [], []; s.alg = getattr(s.lib.l, s.kind)(); s.heap[1].append(s.fresh(1))
    def fresh(s, seal):
        c = s.lib.l.EVP_CIPHER_CTX_new()
        if not c or s.lib.l.EVP_CipherInit_ex(c, s.alg, None, s.key, None, seal) != 1: raise OSError('OpenSSL takes no such key')
        return c
    def __del__(s):
        for h in getattr(s, 'heap', ()):
            for c in h: s.lib.l.EVP_CIPHER_CTX_free(c)
    def work(s, nonce, data, aad, tag):
        """tag: the one it has to have; None: make it."""
        if len(nonce) != 12: raise ValueError('the nonce has 12 bytes')
        seal = tag is None; h = s.heap[seal]
        try: c = h.pop()
        except IndexError: c = s.fresh(seal)
        try:
            l = s.lib.l; n = len(data); z = C.c_int(); o = C.create_string_buffer(n + 16); aad = bytes(aad or b'')
            if l.EVP_CipherInit_ex(c, None, None, None, bytes(nonce), seal) != 1 or not seal and l.EVP_CIPHER_CTX_ctrl(c, 0x11, 16, tag) != 1 or aad and l.EVP_CipherUpdate(c, None, C.byref(z), aad, len(aad)) != 1 or n and l.EVP_CipherUpdate(c, o, C.byref(z), data, n) != 1: raise OSError('OpenSSL failed')
            if l.EVP_CipherFinal_ex(c, C.byref(o, n), C.byref(z)) != 1:
                if seal: raise OSError('OpenSSL failed')
                raise InvalidTag
            if seal and l.EVP_CIPHER_CTX_ctrl(c, 0x10, 16, C.byref(o, n)) != 1: raise OSError('OpenSSL failed')
            return o.raw if seal else o.raw[:n]
        finally: h.append(c)
    def encrypt(s, nonce, data, aad): return s.work(nonce, bytes(data), aad, None)
    def decrypt(s, nonce, data, aad):
        if len(data) < 16: raise InvalidTag
        data = bytes(data); return s.work(nonce, data[:-16], aad, data[-16:])
class EvpGCM(Evp): kind = 'EVP_aes_128_gcm'; size = 16
def open_ssl(*places):
    """(ChaCha20Poly1305, AESGCM) out of the first of these files that has both and makes what it should, or None."""
    for at in places:
        try:
            lib = OpenSSL(at); a = type('ChaCha20Poly1305', (Evp,), dict(lib=lib)); g = type('AESGCM', (EvpGCM,), dict(lib=lib)); k, n, d, e = bytes(range(0x80, 0xa0)), b'\7\0\0\0@ABCDEFG', b"Ladies and Gentlemen of the class of '99: If I could offer you only one tip for the future, sunscreen would be it.", b'PQRS\xc0\xc1\xc2\xc3\xc4\xc5\xc6\xc7'
            c = a(k).encrypt(n, d, e); x = g(bytes(16)).encrypt(bytes(12), bytes(16), b'')
            if c[-16:].hex() == '1ae10b594f09e26a7e902ecbd0600691' and c == ByHand(k).encrypt(n, d, e) and a(k).decrypt(n, c, e) == d and x.hex() == '0388dace60b6a392f328c2b971b2fe78ab6e47d42cec13bdf53a67b21257bddf': return a, g      # RFC 8439 2.8.2; the GCM paper's second example
        except (OSError, AttributeError, InvalidTag, ValueError): pass
class ByWindows(Sealed):
    def __init__(s, key):
        if len(key) != 32: raise ValueError("the key has 32 bytes")
        super().__init__(CHACHA, key)
def beside():
    """libcrypto-3.dll of this very Python: in our small one beside python.exe, in python.org's in DLLs. No other folder is looked at."""
    return [f for d in (sys.base_prefix, os.path.join(sys.base_prefix, 'DLLs')) if os.path.isfile(f := os.path.join(d, 'libcrypto-3.dll'))]
ChaCha20Poly1305 = ByWindows if CHACHA else (os.environ.get('D1_NO_OPENSSL') != '1' and open_ssl(*beside()) or (ByHand,))[0]      # D1_NO_OPENSSL=1: as before
WITH = 'Windows' + {'ByWindows': '', 'ByHand': ', ChaCha20 by hand (slow)'}.get(ChaCha20Poly1305.__name__, ', ChaCha20 of OpenSSL')
