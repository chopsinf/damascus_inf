# SPDX-License-Identifier: GPL-2.0-or-later
"""The game's own bit-packed structures, driven by its layout tables (server/data/schemas.tsv, fields.tsv; reference project, GPL-2.0-or-later).
An object is its memory image: little-endian, at the offsets the game itself uses. decode(tag, bytes) -> image, encode(tag, image) -> bytes.
Kinds: 1 another layout, 2 one-bit flag, 3 to 6 signed 8 to 64 bit, 7 to 10 unsigned 8 to 64 bit, 11 a float; +0x100 = a presence bit comes first.
A stored number is value + bias in the given width. An array layout repeats its only field; its count is fixed, or a field of the parent."""
import os, struct
HERE = os.path.dirname(os.path.abspath(__file__)); NONE = 0xFFFFFFFF
def rows(n):
    with open(os.path.join(HERE, "data", n), encoding="utf-8") as f: next(f); return [l.rstrip("\n").split("\t") for l in f if l.strip()]
SIZE = {int(r[0], 16): (int(r[2]), int(r[5] or 0), r[6]) for r in rows("schemas.tsv")}; FIELDS = {}
for r in rows("fields.tsv"):
    if r[3] == "1": FIELDS.setdefault(int(r[0], 16), []).append(tuple(int(x) for x in r[4:7] + [r[7], r[8], r[9], r[10]]))
class Unknown(Exception): pass
HALF = os.environ.get("D1_FLOATS") == "1"      # a packed float between its ends is the middle of its step: raw N of n bits is (N - 0.5) / (2^n - 2), only 0 and the highest are the ends (Ad Astra, lovingly, Jim, and Project Tiger, each by itself). It touches every such number, in the Crucible too
ORDERS = (0x80800547, 0x8080047D, 0x80800716, 0x8080040B, 0x80800842, 0x80800335, 0x8080079F, 0x8080051E, 0x80800661, 0x808008D3); ENDS = (0x808007B3, 0x80800453, 0x8080046B)      # snap to, a scripted sequence, sleep, move to, .., 7 set a channel, 8 face, 9 an ability
WIDE = {2: 1, 3: 1, 4: 2, 5: 4, 6: 8, 7: 1, 8: 2, 9: 4, 10: 8, 11: 4}
class Reader:
    def __init__(s, b): s.b, s.left, s.n = bytes(b), 8 * len(b), 0
    def take(s, n):
        """The next n bits. Only the bytes they stand in are looked at: with the whole message as one number, each field of a 30 KB profile moved all of it."""
        if n > s.left: raise Unknown("message ended early")
        a = s.n; s.left -= n; s.n = e = a + n; return int.from_bytes(s.b[a >> 3:e + 7 >> 3], "big") >> (-e & 7) & (1 << n) - 1
class Writer:
    def __init__(s): s.done, s.a, s.k, s.n = bytearray(), 0, 0, 0      # what is finished; the last bits and how many
    def put(s, v, n):
        s.a = s.a << n | v & (1 << n) - 1; s.k += n; s.n += n
        if s.k > 512: r = s.k & 7; s.done += (s.a >> r).to_bytes(s.k >> 3, "big"); s.a &= (1 << r) - 1; s.k = r
    @property
    def v(s): return int.from_bytes(s.done, "big") << s.k | s.a      # everything as one number
    def out(s): p = -s.k % 8; return bytes(s.done) + (s.a << p).to_bytes((s.k + p) // 8, "big")
def walk(tag, m, at, io, absent, count=None):
    """Go through one layout; io = Reader fills the image m, io = Writer reads it. `absent` = image offsets of optional fields left out."""
    if tag not in SIZE: raise Unknown(f"layout {tag:#x} is not in the tables")
    size, cap, strides = SIZE[tag]; fields = FIELDS.get(tag, []); rd = isinstance(io, Reader)
    if cap: step = int(strides.split(",")[0]); fields = [(i * step,) + fields[0][1:] for i in range(cap if count is None else count)]
    for off, kind, child, bits, _, bias, p2 in fields:
        a = at + off
        if kind & 0x100:
            if rd:
                if not io.take(1): absent.add(a); continue
            else:
                io.put(a not in absent, 1)
                if a in absent: continue
        k = kind & 0xff
        if k == 0x23: k, child, bias = 1, 0x808004AC, 0      # a player's identity, 8 bytes
        if k == 1:
            n = None
            if child not in SIZE: raise Unknown(f"{tag:#x}+{off:#x}: layout {child:#x} is not in the tables")
            if SIZE[child][1] and bias == 1: n = int.from_bytes(m[at+bits:at+bits+4], "little")   # `bits` = where in the parent the count is
            elif bias == 1 and not int.from_bytes(m[at+bits:at+bits+4], "little"): continue      # one, or none at all: nothing of it is in the message
            if n is not None and n > SIZE[child][1]: raise Unknown(f"{tag:#x}: count {n}")
            walk(child, m, a, io, absent, n)
        elif k in WIDE:
            if k == 11 and 0 < p2 < 32:                      # a float in p2 bits, evenly between `bias` and `bits` (both the pictures of floats): a squad's report has 25 of them
                lo, hi = (struct.unpack("<f", struct.pack("<I", x & NONE))[0] for x in (bias, bits)); most = (1 << p2) - 1
                if rd: n = io.take(p2); m[a:a+4] = struct.pack("<f", lo + (hi - lo) * n / most if not HALF or n in (0, most) else lo + (hi - lo) * (n - .5) / (most - 1))
                else: f = (min(max(struct.unpack_from("<f", m, a)[0], lo), hi) - lo) / (hi - lo) if hi > lo else 0; io.put(round(f * most) if not HALF or f in (0, 1) else min(max(round(f * (most - 1) + .5), 1), most - 1), p2)
                continue
            w = WIDE[k]; bits = {2: 1, 11: 32}.get(k, bits)
            if rd: m[a:a+w] = ((io.take(bits) - bias) % (1 << 8 * w)).to_bytes(w, "little")
            else: io.put(int.from_bytes(m[a:a+w], "little") + bias, bits)
        elif k in (0x15, 0x16, 0x17):                        # a type's number, or none
            if rd: m[a:a+4] = (io.take(32) if io.take(1) else NONE).to_bytes(4, "little")
            else: v = int.from_bytes(m[a:a+4], "little"); io.put(v != NONE, 1); v == NONE or io.put(v, 32)
        elif k in (0x22, 0x29):                              # a value of any type: its number, and the value itself 16 (0x29: 4) bytes further on
            walk(0x80800046, m, a, io, absent); t = int.from_bytes(m[a:a+4], "little")
            if t != NONE:
                if t not in SIZE: raise Unknown(f"value of unknown type {t:#x}")
                walk(t, m, a + (16 if k == 0x22 else 4), io, absent)
        elif k == 13:                                        # a place: three plain numbers (a fourth in memory is not sent)
            for j in range(3):
                if rd: m[a+4*j:a+4*j+4] = io.take(32).to_bytes(4, "little")
                else: io.put(int.from_bytes(m[a+4*j:a+4*j+4], "little"), 32)
        elif k == 0x26:                                      # an order of an actor and how it ends (Project Tiger, d1-rsat lib.rs; GPL-2.0-or-later)
            walk(0x808040f7, m, a, io, absent); walk(0x8080424e, m, a + 4, io, absent)
            if m[a] >= len(ORDERS) or m[a+4] >= len(ENDS): raise Unknown(f"{tag:#x}+{off:#x}: order {m[a]}, end {m[a+4]}")
            walk(ORDERS[m[a]], m, a + 16, io, absent); walk(ENDS[m[a+4]], m, a + 8, io, absent)
        else: raise Unknown(f"{tag:#x}+{off:#x}: kind {k}")
def decode(tag, b): m, r, absent = bytearray(SIZE[tag][0]), Reader(b), set(); walk(tag, m, 0, r, absent); return m, absent, r.n
def kill(b):
    """Who fell by whom, out of the body of an event of the family any_kill (layout 0x80803021 or, one field longer, 0x80803023; Project Tiger, docs/activity/pvp/death-and-kill-witness.md): (killer or None, victim or None, [(role, who)]), each as the eight bytes of an identity.
    Roles: 0 and 1 did damage, 2 and 3 only stood near the one or the other. None if it is no such body. All 2053 kills of the 900 newest logs fit the first layout to the last bit, and 1870 of 1870 kills by a player name the same two as the search for their numbers did (28 Dec 2026)."""
    for t, rows_ in ((0x80803021, 0xC8), (0x80803023, 0xD0)):
        try: m, _, n = decode(t, b)
        except (Unknown, KeyError): continue
        if (n + 7) // 8 != len(b) or int.from_bytes(b, "big") & (1 << 8 * len(b) - n) - 1: continue
        who = lambda o: bytes(m[o:o+8]) if any(m[o:o+8]) else None; at = rows_ - 8; return who(0x74), who(0xA4), [(m[rows_ + 56 * i], bytes(m[rows_ + 56 * i + 8:rows_ + 56 * i + 16])) for i in range(min(9, m[at]))]
def origin(b):
    """Out of the same body: (number, who told it), the key under which that very console files what the fallen leave behind (Project Tiger, d1-activity incident_metadata.rs, loot_origin). Each of the 935 kills of enemies in the logs of 30 Dec 2026 has another number. None: nobody told it."""
    for t in (0x80803021, 0x80803023):
        try: m, _, n = decode(t, b)
        except (Unknown, KeyError): continue
        if (n + 7) // 8 == len(b) and any(m[16:24]): return struct.unpack_from("<I", m)[0], struct.unpack_from("<Q", m, 16)[0]
def fell(b):
    """Where it happened, out of the same body: (x, y, z) of the map, or None."""
    for t in (0x80803021, 0x80803023):
        try: m, _, n = decode(t, b)
        except (Unknown, KeyError): continue
        if (n + 7) // 8 == len(b) and any(m[0x20:0x2C]): return struct.unpack_from("<3f", m, 0x20)
SENSES = {1: 0x80800357, 2: 0x808005D9, 3: 0x80800830, 4: 0x80800387, 8: 0x80802068, 12: 0x80802C30, 14: 0x80802884, 19: 0x80800F32, 22: 0x80803167, 24: 0x8080048A, 25: 0x808010CB, 26: 0x808029A9, 27: 0x8080077E, 28: 0x808005C3, 37: 0x8080228D, 39: 0x80802B18, 63: 0x8080315E}   # kind of record -> what a console reports of it
def senses(b, seen, came=None):
    """Message 6: what a console reports of the map's records. seen: {(group, kind, number): image}, updated. -> [(key, image)], and in came {key: offsets that were in it}; stops at the first kind it cannot read."""
    r = Reader(b); r.take(10); o = []
    while r.take(1):
        n = bytearray(8); walk(0x808004B1, n, 0, r, set()); key = (int.from_bytes(n[:4], "little"), n[4], int.from_bytes(n[6:8], "little")); t = SENSES.get(key[1])
        if t not in SIZE: raise Unknown(f"report of kind {key[1]}")
        m = bytearray(seen.get(key) or bytes(SIZE[t][0]))
        no = set(); full = r.take(1)
        if full: walk(t, m, 0, r, no)
        if came is not None: came[key] = came.get(key, set()) | ({f[0] for f in FIELDS[t]} - no if full else set())
        r.take(32); seen[key] = m; o.append((key, m))
    return o
def into(w, tag, m, absent=()): assert len(m) == SIZE[tag][0], (hex(tag), len(m)); walk(tag, m, 0, w, absent)   # add to a bigger message
def encode(tag, m, absent=(), lead=False):
    """lead: a "present" bit comes before everything (the members message)."""
    w = Writer(); assert len(m) == SIZE[tag][0], (hex(tag), len(m))
    if lead: w.put(1, 1)
    walk(tag, m, 0, w, set(absent)); return w.out()
