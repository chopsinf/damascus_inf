# SPDX-License-Identifier: GPL-2.0-or-later
"""waystest.py [MAP..]: from every spawn point of every Crucible map a way to every other one, over the ground the bots go by (server/data/ground.bin; a person's own recordings and what bots felt out are left aside), and every zone, crate of heavy or special ammo, Rift and Spark can be reached.
A spawn point counts only if known ground lies under it: 2.5 m, the same floor. Needs no game. Exit 1 if one is missing."""
import os, sys, json, math, collections; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import ground, netpack
WANT = ('dominion.zones', 'elimination.tiebreaker', 'salvage.capture_zone', 'heavy_ammo_manager', 'special_ammo_manager', 'singularity.flag'); NOT = 'elimination.tiebreaker_distance'      # that one only measures: it hangs in the air on some maps
def flood(g, a):
    seen, q = {a}, [a]; on = g.isle if a in g.isle else g.walk
    while q:
        i = q.pop(); c = g.cells[i]
        for j in (*c.out, *(j for j in c.leap if j not in c.out and g.can(i, j))):
            if j in on and j not in seen: seen.add(j); q.append(j)
    return seen
def test(name, say=print):
    g = ground.from_net(name)
    if not g: say(f'BAD {name}: no ground at all'); return 1
    with open(os.path.join(ground.R, 'server', 'data', 'places.json'), encoding='utf-8') as h: P = json.load(h)[name]
    def at(q): return min((j for dx in range(-3, 4) for dy in range(-3, 4) for j in g.col.get((math.floor(q[0]) + dx, math.floor(q[1]) + dy), ()) if j in g.walk | g.isle and math.dist(g.cells[j].p[:2], q[:2]) < 2.5 and abs(g.cells[j].p[2] - q[2]) < 1.6), key=lambda j: math.dist(g.cells[j].p, q), default=None)
    f = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'waystest-starts.json')      # for this test only, not for the release: where the teams stand when a match begins (the game's own landingpoints): 131 of 499 had no ground until 31 Dec 2026
    if os.path.exists(f):
        with open(f, encoding='utf-8') as h: P.update({'spawnpoint start ' + k: [q] for k, q in json.load(h).get(name, {}).items()})
    S = {f'{k} {tuple(round(x) for x in q[:3])}': at(q) for k, l in P.items() if k.startswith('spawnpoint') for q in l}; T = {f'{k} {tuple(round(x) for x in q[:3])}': at(q) for k, l in P.items() if k.startswith(WANT) and not k.startswith(NOT) for q in l}
    none = [k for k, j in S.items() if j is None]; reach = {j: flood(g, j) for j in {*S.values()} - {None}}; miss = [(a, b) for a, i in S.items() for b, j in S.items() if not b.startswith('spawnpoint start') and i is not None and j is not None and j not in reach[i]]; far = [k for k, j in T.items() if j is None or not all(j in r for r in reach.values())]
    bad = len(none) + len(miss); say(f"{'ok ' if not bad else 'BAD'} {name:22} {len(S)} spawn points, {len(S) * (len(S) - 1)} ways between them, {len(miss)} missing{', no ground under ' + ', '.join(none[:9]) if none else ''}; cells {len(g.cells)}, usable {len(g.good)}, islands {len(g.isle)}{', cannot be reached: ' + ', '.join(sorted(set(far))[:5]) if far else ''}"); return bad
if __name__ == '__main__':
    l = sys.argv[1:] or sorted({*netpack.head(), *(f[:-4] for f in os.listdir(netpack.PATHS) if f.endswith('.net'))} if os.path.isdir(netpack.PATHS) else netpack.head()); n = sum(bool(test(m)) for m in l); print('ways test:', 'pass' if not n else f'{n} maps BAD'); sys.exit(bool(n))
