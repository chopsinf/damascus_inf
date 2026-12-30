# SPDX-License-Identifier: GPL-2.0-or-later
"""newborn.py: server/data/newborn.json, what a character that starts from the beginning has, out of the packages: the twelve things of each class (table of the investment root 0x80a58001 +0xE8, the list at +0x18), the flags the game itself gives with class and race
(the nine rows at +8 of the same table: class, race, then flag and value), and how much experience each step of the character's and the subclasses' tracks costs (+0x338, rows of 0x38 bytes: hash, whose, the steps of 8 bytes). First list after Project Tiger, native-gear-extract.rs starter_indices (GPL-2.0-or-later).
What the packages do not hold (which mission opens which, what a mission is worth) comes from server/data/newborn-base.json. missions.tsv is made by missionbook.py."""
import sys, os, struct, json
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, os.path.join(R, 'tools', 'ui')); from pkg import *
u = lambda b, o: struct.unpack_from('<I', b, o)[0]; q = lambda b, o: struct.unpack_from('<q', b, o)[0]
def at(b, o): return q(b, o), o + 24 + q(b, o + 8)
TRACKS = (117, 118, 106, 107, 108, 109, 110, 111, 112, 113, 114, 129, 130, 131, 133, 134, 135, 136, 137, 191, 192, 193)      # and the reputations (career.STANDING)
def main():
    S = Set(); V = S.tag(0x80a58001); T = S.tag(u(V, 0xE8)); n, p = at(T, 0x18); starters, flags, steps = {}, {}, {}
    for i in range(n): m, z = at(T, p + 0x28 * i + 8); starters[q(T, p + 0x28 * i)] = list(struct.unpack_from('<%dH' % m, T, z))
    n, p = at(T, 8)
    for i in range(n): a = p + 0xB0 * i; m, z = at(T, a + 0x30); flags[f'{T[a]}-{T[a + 1]}'] = [struct.unpack_from('<H', T, z + 4 * j)[0] for j in range(m) if struct.unpack_from('<H', T, z + 4 * j + 2)[0] == 2]
    G = S.tag(u(V, 0x338)); n, p = at(G, 8)
    for t in TRACKS: a = p + 0x38 * t; m, z = at(G, a + 8); steps[t] = [u(G, z + 8 * j) for j in range(m)]
    assert n == 252 and sum(steps[117]) == 346000 and len(starters) == 3 and len(flags) == 9, (n, sum(steps[117]), len(starters), len(flags))
    # from the level of a thing to its Light, and how much each place counts of 100 (0x80a5e27e): the rows {level, Light}, then {what, place, weight, 0}
    C = S.tag(0x80a5e27e); curve = [list(struct.unpack_from('<II', C, 0x2C0 + 8 * i)) for i in range(7)]; shares = {b: c for _, b, c, _ in struct.iter_unpack('<4B', C[0x350:0x378])}
    assert curve == sorted(curve) and curve[-1] == [60, 400] and sum(shares.values()) == 100, (curve, shares)
    f = os.path.join(R, 'server', 'data', 'newborn.json')
    try: b = f.replace('.json', '-base.json'); old = json.load(open(b if os.path.exists(b) else f, encoding='utf-8'))      # newborn-base.json: the part no file of the game holds; it comes along with the program
    except (OSError, ValueError): old = {}
    keep = {k: old[k] for k in ('chain', 'pages', 'pay', 'subclasses') if k in old}      # which mission opens which, the pages, what a mission pays, the three subclasses of a class: put together by hand after the game's questlines and Project Tiger's tables; without them such a character is not offered
    with open(f + '.new', 'w', encoding='utf-8', newline='\n') as h: json.dump(dict(license='GPL-2.0-or-later', starters=starters, flags=flags, steps=steps, curve=curve, shares=shares, **keep), h)
    os.replace(f + '.new', f)
    len(keep) == 4 or print('NOT WHOLE: these are missing and are not in the packages:', *{'chain', 'pages', 'pay', 'subclasses'} - set(keep))
    print(starters, flags, {t: (len(s), sum(s)) for t, s in steps.items()})
if __name__ == '__main__': main()
