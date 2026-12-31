# SPDX-License-Identifier: GPL-2.0-or-later
"""server/data/gearxp.json, out of the game's own packages: how much experience each level of a piece of gear takes, and what each node costs. gearxp.py [FILE]
  tracks  {track: [does its last step go on, experience for level 1, 2, 3 ..]}      the tracks that belong to items (kind 2 of the table)
  costs   {tree: {"node.step": [[[content, how many], ..], ..]}}      one price, or four in the order of the game: which one counts says a byte of the thing (server/objects.py WHICH), most differ only in the planet the material is from. A step names its rows in the table of prices at +0x20; the five nodes that were bought in recordings of July 2026 cost just that (Ad Astra; lovingly, Jim). The list at +0x10 is the price of infusion and ascending (Project Tiger, docs/state/infusion.md)"""
import sys, os, json, struct; R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, os.path.join(R, 'tools/ui')); import pkg
u16, u32, q = (lambda d, o: struct.unpack_from('<H', d, o)[0]), (lambda d, o: struct.unpack_from('<I', d, o)[0]), (lambda d, o: struct.unpack_from('<q', d, o)[0])
def prices(S, V):
    """The table of prices: [[(content, how many)]]"""
    d = S.tag(u32(V, 0x458)); n, p, c = pkg.arr(d, 8); assert c == 0x8080195F, hex(c); r = []
    for i in range(n): a = p + 16 * i + 8; a += q(d, a); k, z, _ = pkg.arr(d, a); r.append([(u32(d, z + 12 * j), u32(d, z + 12 * j + 4)) for j in range(k)])
    return r
def make():
    S = pkg.Set(); V = S.tag(0x80a58001); T = S.tag(u32(V, 0x338)); n0, p, _ = pkg.arr(T, 8); steps = lambda t: (lambda m, z: [u32(T, z + 8 * j) for j in range(m)])(*pkg.arr(T, p + 0x38 * t + 8)[:2])
    P, g = prices(S, V), S.tag(u32(V, 0x468)); n, first, _ = pkg.arr(g, 8, 0x808017cb); costs = {}
    for t in range(n):
        d = S.tag(u32(g, first + 24 * t + 16)); k, nodes, _ = pkg.arr(d, 0x10); w = {}
        for j in range(k):
            a, st, _ = pkg.arr(d, nodes + 64 * j + 0x18)
            for y in range(a):
                o = st + 0x90 * y; m = q(d, o + 0x20)
                if 0 < m < 16: x = [[list(y) for y in P[u16(d, o + 0x28 + q(d, o + 0x28) + 16 + 2 * i)]] for i in range(m)]; any(x) and w.__setitem__(f'{j}.{y}', x)
        if w: costs[str(t)] = w
    return dict(license='GPL-2.0-or-later', tracks={str(t): [T[p + 0x38 * t + 5], *x] for t in range(n0) if T[p + 0x38 * t + 4] == 2 for x in [steps(t)] if x}, costs=costs)
if __name__ == '__main__':
    f = sys.argv[1] if len(sys.argv) > 1 else os.path.join(R, 'server/data/gearxp.json'); o = make(); assert len(o['tracks']) >= 40 and len(o['costs']) > 200, (len(o['tracks']), len(o['costs']))
    with open(f + '.new', 'w', encoding='utf-8', newline='\n') as h: json.dump(o, h, separators=(',', ':'))
    os.replace(f + '.new', f); print(len(o['tracks']), 'tracks,', len(o['costs']), 'trees with prices,', os.path.getsize(f), 'bytes')
