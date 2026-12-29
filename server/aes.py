# SPDX-License-Identifier: GPL-2.0-or-later
"""The ciphers of the servers and the bridge, done by Windows itself (bcrypt.dll), so that nobody has to install a package. Byte for byte what the "cryptography" package makes: tools/aestest.py compares the two.
AES-GCM and AES-CBC are in every Windows 10. ChaCha20-Poly1305 came with Windows 11 (and a late 10 on some PCs): where bcrypt does not know it, the same thing is worked out here, slower (tools/aestest.py measures it), and an older bridge notices no difference."""
import array, ctypes as C, hashlib, hmac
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
class ByWindows(Sealed):
    def __init__(s, key):
        if len(key) != 32: raise ValueError("the key has 32 bytes")
        super().__init__(CHACHA, key)
ChaCha20Poly1305 = ByWindows if CHACHA else ByHand
