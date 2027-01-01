# SPDX-License-Identifier: GPL-2.0-or-later
"""waystest.py [MAP..]: from every spawn point of every Crucible map a way to every other one, over the ground the bots go by (server/data/ground.bin; a person's own recordings and what bots felt out are left aside), and from every start of a match a bot really walks off (walk), and every zone, crate of heavy or special ammo, Rift and Spark can be reached.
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
ROUGH = {('pvp_arena_hive', 'landingpoint_12'), ('pvp_arena_hive', 'landingpoint_13'), ('pvp_moonbase', 'landingpoint_14')}      # single places among rubble, no team starts there: the plain body below sticks, a body with the map's real collision was 18 m away after 5 s in every one of 23 tries (1 Jan 2027)
def walk(g, a, b, secs=14):
    """Does a bot really get going from cell a towards cell b? The real Legs (player.py) on a plain body: 5 m/s, feet hold up to .7 m past the last known ground, then he falls. On Pantheon a way was there, but every bot stopped half a metre short of the drop (1 Jan 2027). -> metres away after that time, 20 at the most, and drops missed"""
    import player, random
    G = [g.cells[i].p for i in g.walk | g.isle]; C = collections.defaultdict(list); [C[math.floor(p[0]), math.floor(p[1])].append(p) for p in G]
    def under(q, r): l = [p for dx in (-1, 0, 1) for dy in (-1, 0, 1) for p in C.get((math.floor(q[0]) + dx, math.floor(q[1]) + dy), ()) if math.dist(p[:2], q[:2]) < r and p[2] < q[2] + .9]; n = [p for p in l if p[2] > q[2] - .9]; return min(n, key=lambda p: math.dist(p[:2], q[:2]))[2] if n else max((p[2] for p in l), default=None)      # the nearest he can just walk on to, else the highest below
    L = player.Legs(g, random.Random(1)); q = list(g.cells[a].p); q0 = q[:]; z = 0.; air = False; t = 100.; far = 0; L.go(t, tuple(q), b)
    while t < 100 + secs and far < 20:
        t += .05
        if not L.way and not L.leap and not air: g.failed.clear(); L.go(t, tuple(q), b)
        h, j, run = L.steer(t, tuple(q), not air)
        if h is not None:
            for d in (0, .5, -.5, 1, -1, 1.4, -1.4):      # ground that lies higher right there: its side is a wall, and he slides along it
                e = .25 * math.cos(d); n = [q[0] + math.cos(h + d) * e, q[1] + math.sin(h + d) * e, q[2]]; up = min((p for dx in (-1, 0, 1) for dy in (-1, 0, 1) for p in C.get((math.floor(n[0]) + dx, math.floor(n[1]) + dy), ()) if q[2] - 1 < p[2] < q[2] + 3), key=lambda p: math.dist(p[:2], n[:2]), default=None)
                if up is None or up[2] < q[2] + .9 or math.dist(up[:2], n[:2]) > .7: q = n; break
        if j: z = 6.2 if not air else max(z, 4.6); air = True
        f = under(q, .7)
        if not air and (f is None or f < q[2] - .9): air = True; z = 0.
        if air:
            q[2] += z * .05; z -= .45; f = under(q, 1.2)
            if z < 0 and f is not None and q[2] <= f: air = False
            if q[2] < q0[2] - 60: break
        if not air and f is not None: q[2] = f
        if not air: far = max(far, math.dist(q[:2], q0[:2]))
    return far, L.count['leap missed']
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
    stuck = []; A = [(k, j) for k, j in S.items() if k.startswith('spawnpoint start') and j is not None]
    for k, j in A:
        e = max((i for _, i in A if i in reach[j]), key=lambda i: math.dist(g.cells[i].p, g.cells[j].p), default=None) or max(reach[j], key=lambda i: math.dist(g.cells[i].p, g.cells[j].p))
        if math.dist(g.cells[e].p, g.cells[j].p) < 25: e = max(reach[j], key=lambda i: math.dist(g.cells[i].p, g.cells[j].p))
        d, m = walk(g, j, e)
        if d < 15 and (name, k.split()[2]) not in ROUGH: stuck.append(f'{k} ({d:.0f} m, {m} drops missed)')
        g.failed.clear()
    low = [k for k, j in A if any(.9 < g.cells[b].p[2] - g.cells[a].p[2] < 2.7 for l in g.col.values() if len(l) > 1 for a in l if a in g.cells and math.dist(g.cells[a].p, g.cells[j].p) < 9 for b in l if b in g.cells)]      # ground under another floor, no room to stand: 21 such places at a start of Shores of Time until 1 Jan 2027
    bad = len(none) + len(miss) + len(stuck) + len(low); say(f"{'ok ' if not bad else 'BAD'} {name:22} {len(S)} spawn points, {len(S) * (len(S) - 1)} ways between them, {len(miss)} missing{', no room to stand near ' + ', '.join(low[:4]) if low else ''}{', A BOT DOES NOT GET AWAY FROM ' + ', '.join(stuck[:6]) if stuck else ''}{', no ground under ' + ', '.join(none[:9]) if none else ''}; cells {len(g.cells)}, usable {len(g.good)}, islands {len(g.isle)}{', cannot be reached: ' + ', '.join(sorted(set(far))[:5]) if far else ''}"); return bad
if __name__ == '__main__':
    l = sys.argv[1:] or sorted({*netpack.head(), *(f[:-4] for f in os.listdir(netpack.PATHS) if f.endswith('.net'))} if os.path.isdir(netpack.PATHS) else netpack.head()); n = sum(bool(test(m)) for m in l); print('ways test:', 'pass' if not n else f'{n} maps BAD'); sys.exit(bool(n))
