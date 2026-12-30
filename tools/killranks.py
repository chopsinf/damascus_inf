# SPDX-License-Identifier: GPL-2.0-or-later
"""killranks.py: server/data/killranks.tsv, which event of a kill says what rank the enemy had, out of the player's own packages: the game's table of events (tag 0x81656529), of the kills those whose own filter names exactly one rank. Found by Project Tiger (d1-oracle incident_defs.rs, kill_tiers; GPL-2.0-or-later), whose table for the PS4 has 27 of them; one that names two ("a yellow bar or a boss") decides nothing and is left out.
elite: a red bar of the bigger kind (Captain, Knight, Centurion), major: a yellow bar, ultra: a boss. The table's own byte for "this is a kill" says nothing in this build, so every row with such a list counts. A kill that comes with none of these events is a small one."""
import os, struct, sys; sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ui')]; from pkg import *
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); RANK = {0xA4FB017C: 'major', 0xD7930603: 'elite', 0x8AA6EBC8: 'ultra'}; FILTER = 0x18
def main():
    b = Set().tag(0x81656529); n, at, _ = arr(b, 0x20, 0x808003D3); rows = [(struct.unpack_from('<I', b, at + 32 * i)[0], at + 32 * i + 8 + struct.unpack_from('<q', b, at + 32 * i + 8)[0]) for i in range(n)]
    ends = sorted({s for _, s in rows}); nxt = dict(zip(ends, ends[1:])); out = {}
    for h, s in rows:
        d = b[s:min(nxt.get(s, s + 0x40), len(b))]; ranks, two = set(), False
        if len(d) < FILTER + 0x40: continue
        for slot in (0x2C8, 0x2D8):
            o = FILTER + slot
            if o + 16 > len(d): continue
            c, off = struct.unpack_from('<QQ', d, o); t = o + 8 + off
            if not (0 < c < 64 and 0 < off < 0x4000 and t + 16 + 24 * c <= len(d) + 24 and struct.unpack_from('<Q', d, t)[0] == c and struct.unpack_from('<I', d, t + 8)[0] == 0x80800365): continue
            l = {struct.unpack_from('<I', d, t + 16 + 24 * k)[0] for k in range(c)} & set(RANK); two |= len(l) > 1; ranks |= l
        if len(ranks) == 1 and not two: out[h] = RANK[ranks.pop()]
    f = os.path.join(R, 'server', 'data', 'killranks.tsv')
    with open(f + '.new', 'w', encoding='utf-8', newline='\n') as h: h.write('# SPDX-License-Identifier: GPL-2.0-or-later\n# Which event says the rank of a fallen enemy (tools/killranks.py, out of the game)\nevent\trank\n' + ''.join(f'0x{k:08x}\t{v}\n' for k, v in sorted(out.items())))
    os.replace(f + '.new', f); print(len(out), {v: sum(x == v for x in out.values()) for v in RANK.values()})
if __name__ == '__main__': main()
