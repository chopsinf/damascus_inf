# SPDX-License-Identifier: GPL-2.0-or-later
"""Faces, races and genders for the test players, out of what the game's own character creation offers. server/data/faces.json holds nothing but its numbers. faces.py make : reads them from the packages again.
Where they stand: Project Tiger, server/crates/d1-bap/src/customization_join.rs (GPL-2.0-or-later): tag 0x80A58000 +0xB0, one record of 0x1B8 bytes for each race and gender (Human, Awoken, Exo; male, female), in it twelve lists from +0x48 on, rows of 0x28 bytes with the
value first. What each list is for: face, hair, feature, marking, skin, lips, eyes, three hair colours, three feature colours, marking's colour."""
import sys, os, json, functools; R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); F = os.path.join(R, 'server', 'data', 'faces.json')
WIDE = (16, 8, 8, 8, 16, 16, 16, 48, 48, 16)      # bits of each value in the create message (501), behind race, gender and class of 9 bits each
START, END = 27, 27 + sum(WIDE)
@functools.cache
def offered():
    with open(F, encoding='utf-8') as h: return json.load(h)
def face(r, raw, cls, race=None, gender=None):
    """The 50 bytes of a character (what the game sends when one is made) with this class and a face of its own. The rest, the name and the marks behind the face, stays as in raw."""
    i = 0; race = r.randrange(3) if race is None else race; gender = r.randrange(2) if gender is None else gender; n = len(raw) * 8; v = int.from_bytes(raw, 'big'); bits, at = 0, END
    for x in (race, gender, cls): bits = bits << 9 | 256 | 128 + x
    for k, (w, l) in enumerate(zip(WIDE, offered()[2 * race + gender])):
        if k in (3, 7) or l and k != 8: i = 0 if k == 3 and r.random() < .5 else r.randrange(len(l))      # brows (8) take the number of the hair's colour, as in both messages we have of the game's own; half go without paint: that the first marking is "none" is a guess
        x = l[i] if l else [-1] * 3
        for y in x if isinstance(x, list) else [x]: b = w // (len(x) if isinstance(x, list) else 1); bits = bits << b | y + (1 << b - 1)
    sh = n - at; return (v & (1 << sh) - 1 | bits << sh).to_bytes(len(raw), 'big')
def some(words, cls):
    """The same words always give the same face, as hex; None without faces.json."""
    import random
    try: return face(random.Random(f'face {words}'), bytes(50), cls).hex()
    except OSError: return None
def put(raw, own):
    """The character raw with this face (race, gender and class are part of it)."""
    n = len(raw) * 8; m = (1 << n - END) - 1; return (int.from_bytes(bytes.fromhex(own).ljust(len(raw), b'\0')[:len(raw)], 'big') & ~m | int.from_bytes(raw, 'big') & m).to_bytes(len(raw), 'big')
def read(raw):
    """-> race, gender, class, the ten values."""
    n = len(raw) * 8; v = int.from_bytes(raw, 'big'); at = 0
    def cut(w): nonlocal at; at += w; return v >> n - at & (1 << w) - 1
    who = [cut(9) - 256 - 128 for _ in range(3)]; return *who, [[cut(16) - 0x8000 for _ in range(3)] if w == 48 else cut(w) - (1 << w - 1) for w in WIDE]
def make():
    import struct; sys.path.insert(0, os.path.join(R, 'tools', 'ui')); from pkg import Set, arr
    S = Set(); d = S.tag(struct.unpack_from('<I', S.tag(0x80A58000), 0xB0)[0]); n, top, _ = arr(d, 8, 0x8080347A); assert n == 6; out = []
    for i in range(6):
        assert d[top + 0x1B8 * i:][:2] == bytes((i // 2, i % 2)), 'races and genders in another order'; l = []
        for k, w in enumerate(WIDE):
            c, at, _ = arr(d, top + 0x1B8 * i + 0x48 + 0x20 * k); x = [struct.unpack_from({8: '<b', 16: '<h', 48: '<3h'}[w], d, at + 0x28 * j) for j in range(c)]; l.append([list(y) if w == 48 else y[0] for y in x])
        out.append(l)
    with open(F, 'w', encoding='utf-8', newline='\n') as h: h.write('[' + ',\n'.join(json.dumps(x, separators=(',', ':')) for x in out) + ']\n')
    print([[len(x) for x in l] for l in out])
if __name__ == '__main__': make() if sys.argv[1:] == ['make'] else print(__doc__)
