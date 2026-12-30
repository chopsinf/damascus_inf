"""Plays the game's side of the greeting, login and first encrypted messages against server/bap.py."""
import sys, socket, threading, struct, hmac, time; sys.path.insert(0, 'server'); import bap
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
a, b = socket.socketpair(); threading.Thread(target=lambda: bap.Talk(b, lambda *x: None).run(), daemon=True).start(); a.settimeout(5); f = a.makefile('rb')
def rd():
    h = f.read(6); return h[1], f.read(struct.unpack('>I', h[2:])[0])
a.sendall(bap.frame(2, struct.pack('>HI', 0x1e, 0) + bytes(128))); m, p = rd(); assert (m, len(p), p[:8].hex()) == (2, 136, '001f0000000000c8')
a.sendall(bap.frame(2, struct.pack('>HI', 0x19, 1) + b'token')); m, p = rd(); body = p[8:]; assert len(body) == 84 and p[:2] == b'\0\x1a' and hmac.digest(bytes(16), body[:-32], 'sha256') == body[-32:]
d = Cipher(algorithms.AES(bytes(16)), modes.CBC(body[4:20])).decryptor(); t = d.update(body[20:-32]); seed, key = t[:12], AESGCM(t[12:28])
o = bap.Counter(seed[:11] + bytes([seed[11] ^ 1])); i = bap.Counter(seed)
for seq, k in enumerate((0x79, 0x12e, 0xfa, 0x20)):
    x = key.encrypt(o.take(), struct.pack('>HI', k, seq), None); a.sendall(bap.frame(1, x[-16:] + x[:-16])); m, p = rd(); r = key.decrypt(i.take(), p[16:] + p[:16], None)
    assert m == 1 and struct.unpack_from('>HIH', r) == (k + 1, seq, 200)
print('BAP self-test: pass')

# what another copy is told about us: worked out once, and anew when something changes
import near, objects
class Me:
    raw, gear, nodes, flags, n = "", {}, {}, [], 0
    def delivery(s, f, **k): s.n += 1; return bytes(20)
    def policy(s): return None
m = Me(); quiet = lambda *a: None; near.look_of(m, 0, quiet); near.look_of(m, 0, quiet); assert m.n == 1
objects.SEEDS[1] = "01"; near.look_of(m, 0, quiet); assert m.n == 2, "a changed roll"; m.nodes = {1: "1"}; near.look_of(m, 0, quiet); assert m.n == 3, "a changed perk"; print("look test: pass")
