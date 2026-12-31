# SPDX-License-Identifier: GPL-2.0-or-later
"""killunits.py: server/data/killunits.tsv, which event of a kill says what kind of enemy it was, out of the player's own packages: the game's table of events (tag 0x81656529). Each event of the sort "kill" has a filter: +0x24 the one combatant it is for, +0x36 the race (+0x34 on the PS4), and the lists at +0x2C8 and +0x2D8 with the kind; what its parent (+0x00) says holds too. Found by Project Tiger (d1-oracle incident_defs.rs, kill_tags; GPL-2.0-or-later); the names are FNV-1 hashes, theirs too.
Columns: event, kind (a name of server/data/killxp.tsv, a combatant's number, "enemy" = only the race is said)."""
import os, struct, sys; ROOT = os.environ.get('D1_PROJECT') or os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path[:0] = [os.path.join(ROOT, 'tools', 'ui')]; from pkg import *
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); FILTER, NONE = 0x18, 0x811C9DC5; RACES = {1: 'cabal', 2: 'fallen', 4: 'hive', 6: 'vex'}      # numbers of this build, by kills in our flights: 2 Vandals and Shanks, 4 The Dark Within and Crota's End, 6 the 591 Goblins, Hobgoblins and Minotaurs (31 Dec 2026). On the PS4 they are bits, and Vex are 8. The Taken have no number here, only their name in the lists
UNITS = 'dreg shank servitor vandal invisible captain thrall trooper knight wizard ogre nightmask goblin harpy hobgoblin minotaur hydra titan psion legionary phalanx centurion gladiator pike interceptor goliath sparrow vehicle'.split()
def fnv(s):
    h = NONE
    for c in s.encode(): h = h * 0x01000193 & 0xFFFFFFFF ^ c
    return h
def main():
    names = {fnv(u): u for u in UNITS}; names.update({fnv(f'{r}_{u}'): u for r in (*RACES.values(), 'taken') for u in UNITS}); race = {fnv(r) for r in (*RACES.values(), 'taken')}; names[fnv('r1_s1_strike_cosmo1_ultra0')] = 'r1_s1_strike_cosmo1_ultra0'
    b = Set().tag(0x81656529); n, at, _ = arr(b, 0x20, 0x808003D3); u = lambda o: struct.unpack_from('<I', b, o)[0]; rows = [(u(at + 32 * i), at + 32 * i + 8 + struct.unpack_from('<q', b, at + 32 * i + 8)[0]) for i in range(n)]
    ends = sorted({s for _, s in rows}); nxt = dict(zip(ends, ends[1:])); body = dict(rows); memo = {}
    def own(h):
        s = body[h]; d = b[s:min(nxt.get(s, s + 0x40), len(b))]; k = set()
        if len(d) < FILTER + 0x40: return 0, k
        who = struct.unpack_from('<I', d, FILTER + 0x24)[0]
        if who != NONE: k.add(names.get(who, f'0x{who:08x}'))
        if d[FILTER + 0x36] in RACES: k.add('enemy')
        for slot in (0x2C8, 0x2D8):
            o = FILTER + slot
            if o + 16 > len(d): continue
            c, off = struct.unpack_from('<QQ', d, o); t = o + 8 + off
            if c != 1 or not 0 < off < 0x4000 or t + 20 > len(d) or struct.unpack_from('<Q', d, t)[0] != 1 or struct.unpack_from('<I', d, t + 8)[0] != 0x80800365: continue
            x = struct.unpack_from('<I', d, t + 16)[0]
            if x in names: k.add(names[x])
            elif x in race: k.add('enemy')
        return struct.unpack_from('<I', d, 0)[0], k
    def all_(h, deep=0):
        if h not in memo:
            up, k = own(h); memo[h] = k | (all_(up, deep + 1) if up in body and up != h and deep < 16 else set())
        return memo[h]
    out = sorted((h, k) for h in body for k in all_(h)); f = os.path.join(R, 'server', 'data', 'killunits.tsv')
    with open(f + '.new', 'w', encoding='utf-8', newline='\n') as w: w.write('# SPDX-License-Identifier: GPL-2.0-or-later\n# Which event says the kind of a fallen enemy (tools/killunits.py, out of the game)\nevent\tkind\n' + ''.join(f'0x{h:08x}\t{k}\n' for h, k in out))
    os.replace(f + '.new', f); print(len(out), 'rows,', len({h for h, _ in out}), 'events,', len({k for _, k in out}), 'kinds')
if __name__ == '__main__': main()
