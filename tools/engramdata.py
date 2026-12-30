# SPDX-License-Identifier: GPL-2.0-or-later
"""engramdata.py: server/data/engrams.tsv, which engrams there are and what can come out of each, out of the player's own packages. What the real engrams held stood on Bungie's servers; the contents are Project Tiger's reconstruction (engram-pools.json and d1-oracle economy_tables.rs, GPL-2.0-or-later),
and what that project says and no package does comes along in engram-base.json: white, green and blue engrams hold the first year's things of the same place and rarity; exotic ones (but class items) those that Bungie's own manifest gives a source for in the last year of the game; Legendary ones the sets of factions, Vanguard and Crucible of that year, nothing out of raids, Trials, Iron Banner or quests.
In the item's definition: +0x88 the kind of place, +0x8A its rarity (1 white to 5 exotic), +0x8B whether it is a thing of its own (an engram that somebody sells and the one that lies in the bag are two items, 1 and 0). Which class may wear it: the first record 0x80801776 in it; in each place there are three, Hunter, Titan, Warlock, the lowest first.
Lines: "engram" what, place, rarity, the one a vendor sells for it (0: nobody); "drop" what, place, rarity: the one an enemy drops; "pool" place, rarity, class, what is in it"""
import json, os, struct, sys; R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path[:0] = [os.path.join(R, 'tools', 'ui')]; from pkg import *; import texts
PLACE = {2: 6, 3: 7, 4: 8, 7: 1, 8: 2, 9: 3, 10: 4, 11: 5}; RARITY = ('', 'encoded', 'encrypted', 'decoherent', 'legendary', 'exotic'); SLOT = dict(primary=6, special=7, heavy=8, helmet=1, gauntlets=2, chest=3, legs=4, class_item=5); CLASS = ('hunter', 'titan', 'warlock'); D = os.path.join(R, 'server', 'data')
def gate(e):
    o = -1
    while (o := e.find(b'\x76\x17\x80\x80', o + 1)) >= 0:
        if o + 16 <= len(e) and struct.unpack_from('<II', e, o + 4) == (0, 1): v = struct.unpack_from('<I', e, o + 12)[0]; return None if v == 2310 else v
def things():
    """{content: (hash, place, rarity, of its own, (name, sort), who may wear it)}"""
    u = texts.u32; S = Set(); CL, SV = S.tag(0x80a58000), S.tag(0x80a58001); ct, it = S.tag(u(CL, 0x1d0)), S.tag(u(SV, 0x288)); n, f, _ = arr(ct, 8); _, g, _ = arr(it, 8, 0x808016bd); r = {}
    for k in range(n):
        e = S.tag(u(it, g + 24 * k + 16))
        if (p := PLACE.get(e[0x88])) is None or not 0 < e[0x8A] < 6: continue
        d = S.tag(u(ct, f + 16 * k + 8)); name = d[0x78:0x80], d[0x80:0x88]; r[k] = u(it, g + 24 * k), p, RARITY[e[0x8A]], e[0x8B], name, gate(e)
    return r
def main():
    with open(os.path.join(D, 'engram-base.json'), encoding='utf-8') as h: b = json.load(h)
    with open(os.path.join(D, 'items.tsv'), encoding='utf-8') as h: wear = {int(l.split('\t')[0]) for l in h if l[0].isdigit()}
    I = things(); word = lambda x: bool(x) and struct.unpack('<hxxI', x)[0] > 0 and struct.unpack('<hxxI', x)[1] not in (0, 0x811C9DC5)
    sort = {I[c][4][1] for l in b['drops'].values() for c in l.values()}; E = {c: x for c, x in I.items() if x[4][1] in sort}; same = lambda x: (x[1], x[2], x[4]); sold = {}
    for c, x in E.items(): x[3] or sold.setdefault(same(x), c)
    # sold and carried ones in the order of their numbers: some of a name stand there two or three times
    for r in (l.rstrip('\n').split('\t') for l in open(os.path.join(D, 'shop.tsv'), encoding='utf-8')):
        if r[0] in ('17', '37', '121') and r[4].count(':') == 1 and (c := int(r[4].split(':')[0])) in E and E[c][3] and int(r[2]) in E: sold[c] = int(r[2])
    out = [f'engram\t{c}\t{x[1]}\t{x[2]}\t{sold.get(c, 0)}' for c, x in E.items() if x[3]]
    for q, l in b['drops'].items():
        for s, c in l.items():
            h = c if I[c][3] else next(k for k, x in E.items() if x[3] and same(x) == same(I[c])); assert (I[h][1], I[h][2]) == (SLOT[s], q), (q, s, c); out.append(f'drop\t{h}\t{SLOT[s]}\t{q}')
    late = {q: {int(h, 16) for h in b[q]} for q in ('exotic', 'legendary')}; lo, hi = b['weapons']; pools = {}
    for p in range(1, 9):
        gun = p > 5; gates = sorted({x[5] for c, x in I.items() if x[1] == p and c < b['armour'] and x[3] and x[5]}) if not gun else []; assert gun or len(gates) == 3, (p, gates)
        for c, x in I.items():
            if x[1] != p or not x[3] or c in E or c not in wear or not word(x[4][0]): continue
            if not (x[0] in late[x[2]] if x[2] in late and (x[2], p) != ('exotic', 5) else lo <= c <= hi if gun else c < b['armour']): continue
            if not gun and x[5] not in gates: continue
            pools.setdefault((p, x[2], '-' if gun else CLASS[gates.index(x[5])]), []).append(c)
    out += [f"pool\t{p}\t{q}\t{k}\t{','.join(map(str, l))}" for (p, q, k), l in sorted(pools.items())]; f = os.path.join(D, 'engrams.tsv')
    with open(f + '.new', 'w', encoding='utf-8', newline='\n') as h: h.write('# SPDX-License-Identifier: GPL-2.0-or-later\n# Engrams and what can come out of them (tools/engramdata.py; the contents after Project Tiger)\n' + '\n'.join(out) + '\n')
    os.replace(f + '.new', f); print(sum(x[3] for x in E.values()), 'engrams,', len(pools), 'pools,', len({c for l in pools.values() for c in l}), 'things in them')
if __name__ == '__main__': main()
