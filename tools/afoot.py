# SPDX-License-Identifier: GPL-2.0-or-later
"""Where no way is known: nobody stands still for that (29 Dec 2026: in the east of Crossroads bots stood until the game threw them out). Called by tools/player.py, only when its own search from known to known ground came to nothing:
on(): on an island (ground with ways of its own, none of them out) he goes about there, and from wherever he arrives he feels for a way on; on ground nobody knows he feels ahead with the game's own rays (Search: a floor below, no wall, no kill zone),
walks to the place that brings him nearest to the fight or the known, and feels on from there. Every such place counts as walked for all bots of this game at once, and is written down for the next one: user/bots/MAP.felt.
through(): the step into a teleporter or onto a launcher (server/data/gates.json), which is no step onto a floor."""
import os, math, time
import ground
R = ground.R; SHORT, LONG = 240, 900      # how many places one look ahead may take: a second and a half, or five
class Roam:
    def __init__(s, life): s.life, s.q, s.wide, s.asked, s.goal, s.due = life, None, False, -9, None, False; s.stepped, s.over = set(), False      # wide: the last look brought him nowhere; due: he has gone somewhere on his island and is to feel from there; stepped: where he has tried to step down
def files(name): return [os.path.join(R, *d, name + '.felt') for d in (('user', 'bots'), ('logs', 'seq', 'mem'))]
def lay(g, way):
    """Points in a row become ground: a step to and fro, or a jump up, a drop down. -> the last cell"""
    last = None
    for p in way:
        c = g.at(p, True); g.walk.add(c)
        if last is not None and c != last:
            dz = g.cells[c].p[2] - g.cells[last].p[2]
            if abs(dz) < .7: g.link(last, c); g.link(c, last)
            else: g.link(last, c, max(0, dz))
        last = c
    return last
def recall(g):
    """What bots found out in earlier games, on top of a map's ground."""
    for f in files(g.name):
        try:
            with open(f, encoding='utf-8') as h: l = h.read().splitlines()[-300:]
        except OSError: continue
        for x in l:
            try: v = [float(y) for y in x.split()]; lay(g, list(zip(v[::3], v[1::3], v[2::3])))
            except ValueError: pass                                                       # half a line: somebody is writing it
    return g
def inward(k, way):
    """The search is content with a floor right under a point; a body needs some round it. Points at an edge move half a metre and more away from it, where there is floor."""
    D = [(math.cos(i * math.pi / 4), math.sin(i * math.pi / 4)) for i in range(8)]; low = lambda x, y, z: ((x, y, z + .9), (x, y, z - 1.5)); a = k.rays([low(p[0] + .9 * x, p[1] + .9 * y, p[2]) for p in way for x, y in D])
    if len(a) != 8 * len(way): return way
    to = []
    for i, p in enumerate(way):
        g = [d for d, x in zip(D, a[8 * i:8 * i + 8]) if not x]; x, y = sum(d[0] for d in g), sum(d[1] for d in g); n = math.hypot(x, y); to.append((p[0] - .7 * x / n, p[1] - .7 * y / n, p[2]) if n > .5 and i else None)
    b = k.rays([l for p, q in zip(way, to) if q for l in (((*p[:2], p[2] + .8), (*q[:2], q[2] + .8)), ((*q[:2], q[2] + .9), (*q[:2], q[2] - .6)))]); b = iter(b); o = []
    for p, q in zip(way, to): c = [next(b, True), next(b, False)] if q else [1, 0]; o.append(q if q and not c[0] and c[1] else p)
    return o
def note(s, way):
    m = getattr(s.own, 'm', None)
    if not m: return
    try:
        with open(m.file[:-4] + '.felt', 'a', encoding='utf-8') as h: h.write(' '.join('%.2f %.2f %.2f' % tuple(p) for p in way) + '\n')
    except OSError: pass
def fight(s, now, cell):
    """Where he wants to be: at the foes one knows of, else at his goal."""
    l = [p for t, p in s.known() if now - t < 12]
    if s.blip and now - s.blip[0] < 4: l.append(s.blip[1])
    return l or [s.g.cells[cell].p]
def on(s, now, feet, cell, floor, Search):
    """-> (heading or None, jump, run?), or None: he knows his way again."""
    g, C = s.g, s.g.cells; r = s.roam
    if not g.good or r and r.life != s.risen: s.roam = None; return None
    if not floor: return (s.steps[0] if s.steps else None), 0, False
    if cell not in g.good: cell = min(g.good, key=lambda j: math.dist(C[j].p, feet)) if r is None or r.goal not in g.good else r.goal
    if r is None: r = s.roam = Roam(s.risen); s.count['ways of his own'] += 1
    r.goal = cell; a = g.near(feet); here = a is not None and g.firm(feet, .75)
    if here and now - r.asked > .5:
        r.asked = now
        if a in g.good or g.way(a, cell): s.roam = None; s.count['knows his way again'] += 1; return None
    trod = g.__dict__.setdefault('trod', []); much = lambda p: sum(9 for q in trod if math.dist(p, q) < 7)
    if r.q is None:
        if here and a in g.isle:                                                           # an island: its own ways first
            L = s.legs
            if L.leap or L.way and L.goal in g.isle: return L.steer(now, feet, floor)
            if not r.due:
                F = fight(s, now, cell); c = [j for j in s.r.sample(sorted(g.isle), min(90, len(g.isle))) if math.dist(C[j].p, feet) > 6 and len(C[j].out) > 6]      # not at a rim
                for j in sorted(c, key=lambda j: min(math.dist(C[j].p, f) for f in F) + much(C[j].p))[:8]:
                    if L.go(now, feet, j): r.due = True; trod.append(C[j].p); return L.steer(now, feet, floor)
            r.due = False
        r.q = q = Search(g, feet, cell); q.home = fight(s, now, cell) + [min((C[j].p for j in g.good), key=lambda p: math.dist(p, feet))]; q.q = [(q.far(feet), (0, 0, 0))]; q.most = LONG if r.wide else SHORT
    q = r.q
    if not q.over: q.work(s.k, .06, q.most); s.post = (now, feet); s.camp_at = (now, feet); return s.pace(now, feet, floor), 0, False
    r.q = None; way = q.way; r.over = False
    if not way and q.n < 60 and (d := down(s, g, feet, r.stepped)): r.stepped.add(d[-1]); r.over = True; s.count['over the edge to known ground'] += 1; s.legs.stop(); s.line = d; s.line_end = now + 2.5; s.post = (now, feet); return None, 0, False
    if not way:                                                                            # nothing known in reach: the place farthest on
        old = {b for b in q.done if g.near(q.at[b], 1) in g.isle}; l = [b for b in q.done if b not in old and math.dist(q.at[b], feet) > 3]; b = min(l, key=lambda b: q.far(q.at[b]) + much(q.at[b]), default=None)
        if b is None:
            r.wide = True; return s.pace(now, feet, floor), 0, False
        w = [b]
        while w[-1] in q.came and len(w) < 400: w.append(q.came[w[-1]])
        way = inward(s.k, [q.at[x] for x in w[::-1]]); r.wide = q.far(way[-1]) > q.far(feet) - 3; lay(g, way); trod.append(way[-1]); del trod[:-60]; s.count['felt his way on'] += 1
    else: s.count['felt his way to known ground'] += 1
    note(s, way); print(f'player {s.n}: no way known at {tuple(round(x, 1) for x in feet)}, feels his way', 'to known ground' if q.way else 'on', f'to {tuple(round(x, 1) for x in way[-1])}, {q.n} places', flush=True)
    n = min(range(min(4, len(way))), key=lambda i: math.dist(way[i][:2], feet[:2])); s.legs.stop(); s.line = [tuple(x) for x in way[max(n, 1):]]; s.line_end = now + 1.5 + .45 * len(way); s.post = (now, feet); return None, 0, False
def down(s, g, feet, tried=()):
    """On something small (a crate, a ledge behind a railing): known ground beside it, at most 8 m lower, with nothing in the way there and its floor felt; walking, or with a jump over what stands round him. -> the way, or None"""
    l = sorted((j for j in g.good if -1.2 < feet[2] - g.cells[j].p[2] < 8 and 1 < math.dist(g.cells[j].p[:2], feet[:2]) < 5 and len(g.cells[j].out) > 4 and g.cells[j].p not in tried), key=lambda j: math.dist(g.cells[j].p, feet))[:12]; P = [g.cells[j].p for j in l]
    for h in (1, 2.3) if P else ():
        top = feet[2] + h; r = [((*feet[:2], feet[2] + 1), (*feet[:2], top + .6))] + [x for p in P for x in (((*feet[:2], top), (*p[:2], top)), ((*p[:2], top), (*p[:2], p[2] + .5)), ((*p[:2], p[2] + .5), (*p[:2], p[2] - .8)))]
        t = s.k.rays(r)
        if len(t) != len(r) or t[0]: continue
        for i, p in enumerate(P):
            if not t[3 * i + 1] and not t[3 * i + 2] and t[3 * i + 3]:
                if h == 1: return [p]
                d = math.dist(p[:2], feet[:2]); return [(feet[0] + (p[0] - feet[0]) * .95 / d, feet[1] + (p[1] - feet[1]) * .95 / d, feet[2] + 1.5), p]
    return None
def through(L, now, feet, floor):
    """Legs, on the way through a gate: straight on over its middle, a little to both sides, until something carries him off."""
    b, t, _, _, a, h, at = L.leap
    if math.dist(feet, at) > 9:
        if floor or now - t > 12: L.count['through a gate'] += 1; L.leap = None; L.stop()
        return None, 0, False
    if now - t > 4: L.g.failed[a, b] += 1; L.count['gate did not work'] += 1; L.leap = None; L.stop(); return None, 0, False
    p = L.g.cells[a].p; k = now - t
    if k > .6: h = math.atan2(p[1] - feet[1], p[0] - feet[0]) + (.5 if int(k / .5) % 2 else -.5)      # over it once more
    return h, 0, False
