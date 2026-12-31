# SPDX-License-Identifier: GPL-2.0-or-later
"""killtags.py: server/data/killtags.tsv, what each event of a kill says about it, out of the player's own packages: the race of who fell, and what it was done with. The game's table of events (tag 0x81656529), each event with its filter; an event also says what the one it is made from says. Layout and names: Project Tiger (d1-oracle, incident_defs.rs, kill_tags), GPL-2.0-or-later. The rank stands in killranks.tsv.
Columns: event, words: race=cabal|fallen|hive|vex|taken, precision, weapon=primary|special|heavy, wtype=(kind of gun), ability=grenade|melee|super|ability."""
import os, struct, sys; ROOT = os.environ.get('D1_PROJECT') or os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path[:0] = [os.path.join(ROOT, 'tools', 'ui')]; from pkg import *
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); FILTER, NONE = 0x18, 0x811C9DC5; RACES = {1: 'cabal', 2: 'fallen', 4: 'hive', 6: 'vex'}      # numbers of this build, by kills in our flights: 2 Vandals and Shanks, 4 The Dark Within and Crota's End, 6 the 591 Goblins, Hobgoblins and Minotaurs (31 Dec 2026). On the PS4 they are bits, and Vex are 8. The Taken have no number here, only their name in the lists
def fnv(s):
    h = NONE
    for c in s.encode(): h = h * 0x01000193 & 0xFFFFFFFF ^ c
    return h
WORDS = {'precision': 'precision', **{f'{w} weapon': f'weapon={w}' for w in ('primary', 'special', 'heavy')}, **{w: 'wtype=' + w.replace(' ', '_') for w in ('auto rifle', 'hand cannon', 'pulse rifle', 'scout rifle', 'sniper rifle', 'shotgun', 'fusion rifle', 'machine gun', 'rocket launcher', 'sidearm', 'sword', 'relic weapon')}, **{w: f'ability={w}' for w in ('grenade', 'melee', 'super', 'ability')}}
def main():
    say, race = {fnv(w): t for w, t in WORDS.items()}, {fnv(r): r for r in (*RACES.values(), 'taken')}
    b = Set().tag(0x81656529); n, at, _ = arr(b, 0x20, 0x808003D3); u = lambda o: struct.unpack_from('<I', b, o)[0]; rows = [(u(at + 32 * i), at + 32 * i + 8 + struct.unpack_from('<q', b, at + 32 * i + 8)[0]) for i in range(n)]
    ends = sorted({s for _, s in rows}); nxt = dict(zip(ends, ends[1:])); body = dict(rows); memo = {}
    def names(d, slot):
        o = FILTER + slot
        if o + 16 > len(d): return []
        c, off = struct.unpack_from('<QQ', d, o); t = o + 8 + off
        if not (0 < c < 64 and 0 < off < 0x4000 and t + 16 + 24 * (c - 1) + 4 <= len(d) and struct.unpack_from('<Q', d, t)[0] == c and struct.unpack_from('<I', d, t + 8)[0] == 0x80800365): return []
        return [struct.unpack_from('<I', d, t + 16 + 24 * k)[0] for k in range(c)]
    def own(h):
        s = body[h]; d = b[s:min(nxt.get(s, s + 0x40), len(b))]; k = set()
        if len(d) < FILTER + 0x40: return 0, k
        if d[FILTER + 0x36] in RACES: k.add('race=' + RACES[d[FILTER + 0x36]])
        for slot, every in ((0x60, False), (0xE0, True)):      # any one of these, all of these
            l = names(d, slot)
            if every or len(l) == 1: k |= {say[x] for x in l if x in say}
        l = names(d, 0x2C8)
        if len(l) == 1 and l[0] in race: k.add('race=' + race[l[0]])
        return struct.unpack_from('<I', d, 0)[0], k
    def all_(h, deep=0):
        if h not in memo:
            up, k = own(h); memo[h] = k | (all_(up, deep + 1) if up in body and up != h and deep < 16 else set())
        return memo[h]
    out = {h: sorted(k) for h in body if (k := all_(h))}; f = os.path.join(R, 'server', 'data', 'killtags.tsv')
    with open(f + '.new', 'w', encoding='utf-8', newline='\n') as w: w.write('# SPDX-License-Identifier: GPL-2.0-or-later\n# What each event of a kill says about it (tools/killtags.py, out of the game)\nevent\twords\n' + ''.join(f'0x{h:08x}\t{" ".join(k)}\n' for h, k in sorted(out.items())))
    os.replace(f + '.new', f); import collections; print(len(out), 'events', dict(collections.Counter(x for k in out.values() for x in k)))
if __name__ == '__main__': main()
