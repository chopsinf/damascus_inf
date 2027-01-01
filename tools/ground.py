# SPDX-License-Identifier: GPL-2.0-or-later
"""Where somebody really walked, and nothing else: the only ground the new bots may use (tools/player.py).
Built from recordings (tools/record.py: logs/you/MAP-*.rec, lines `time who x y z yaw pitch hp floor shots`), or, for tests only, from tracks of old matches.
Cells of 1 m; joined where somebody went, and between neighbours of the same height. A drop is no way back up. In the air is no floor. Kill zones of the game itself
(server/data/zones, from the packages) are cut out, and so is every place one cannot leave again.
ground.py MAP [TRACK..]: says what is known."""
import sys, os, re, glob, json, math, heapq, collections
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); C = 1.0; SAME = 1.1
GATE = 15.0      # a link longer than this is no jump: a teleporter or a launcher that carries one there (server/data/gates.json, tools/net.py)
KILL = re.compile(r'kill|(^|[._])s?kv(_|$)|death|laserbrain')
def zones(name):
    try:
        with open(os.path.join(R, 'server', 'data', 'zones', name + '.json')) as h: return [v for v in json.load(h) if v['name'] and KILL.search(v['name'].lower())]
    except (OSError, ValueError): return []
def within(v, q, pad=0.0):
    """Is a point in a zone, or closer than pad to it?"""
    if not v['lo'][2] - pad <= q[2] <= v['hi'][2] + pad or not all(v['lo'][i] - pad <= q[i] <= v['hi'][i] + pad for i in (0, 1)): return False
    P = v['pts']; c = False
    for a, b in zip(P, P[1:] + P[:1]):
        if (a[1] > q[1]) != (b[1] > q[1]) and q[0] < (b[0] - a[0]) * (q[1] - a[1]) / (b[1] - a[1]) + a[0]: c = not c
        if pad:
            dx, dy = b[0] - a[0], b[1] - a[1]; t = max(0, min(1, ((q[0] - a[0]) * dx + (q[1] - a[1]) * dy) / (dx * dx + dy * dy or 1)))
            if math.hypot(a[0] + t * dx - q[0], a[1] + t * dy - q[1]) < pad: return True
    return c
class Cell:
    __slots__ = ('p', 'n', 'out', 'leap', 'bad')
    def __init__(s, p, n=1, out=None, leap=None): s.p, s.n, s.out, s.leap, s.bad = p, n, set() if out is None else out, {} if leap is None else leap, 0
class Ground:
    def __init__(s, name):
        s.name, s.z, s.cells, s.col, s.good, s.walk, s.isle = name, zones(name), {}, collections.defaultdict(list), set(), set(), set(); s.starts = []; s.next = 0; s.refused = 0; s.failed = collections.Counter()      # (cell, cell) -> how often a bot tried that step in vain
    def at(s, q, make=False, reach=SAME):
        k = (math.floor(q[0] / C), math.floor(q[1] / C)); b = min(s.col.get(k, ()), key=lambda i: abs(s.cells[i].p[2] - q[2]), default=None)
        if b is not None and abs(s.cells[b].p[2] - q[2]) < reach: return b
        if not make: return None
        i = s.next; s.next += 1; s.cells[i] = Cell(tuple(q)); s.col[k].append(i); return i
    def link(s, a, b, rise=None):
        """A step from a to b found while playing; with a rise it is a jump or drop. A new list each time: the old one may be shared, and somebody else may be reading it."""
        c = s.cells[a]
        if rise is not None: c.leap = {**c.leap, b: (rise, .5)}
        elif b not in c.out: c.out = (*c.out, b)
    def deadly(s, q): return any(within(v, q, .6) for v in s.z)
    def learn(s, rows):
        """rows of one life: (time, point, on the floor?, yaw)."""
        last = lt = None; peak = -1e9; air = []
        for t, q, floor, yaw in rows:
            if not floor: air.append(q); peak = max(peak, q[2]); continue
            if s.deadly(q): s.refused += 1; last = None; air = []; peak = -1e9; continue
            i = s.at(q, True); c = s.cells[i]; c.n += 1
            if last is not None and i != last and t - lt < 4:
                a = s.cells[last]; d = math.dist(a.p[:2], c.p[:2]); up = c.p[2] - a.p[2]
                if len(air) < 2 and d < 2.6 and abs(up) < .9 * max(d, .6): a.out.add(i); (up > -.6 and up < .6) and c.out.add(last)
                elif d < 14: a.leap[i] = min(a.leap.get(i, (9, 9)), (round(max(0, peak - a.p[2]), 2), round(t - lt, 2)))
            last, lt = i, t; air = []; peak = -1e9
    def air(s):
        """For tracks without a floor mark: the top of a jump looks like floor for a moment. A place hardly anybody stood on, 1 to 3 m right above one where many did, is none."""
        P = s.cells; gone = set()
        for i, c in P.items():
            x, y = math.floor(c.p[0] / C), math.floor(c.p[1] / C); low = max((P[j].n for dx in (-1, 0, 1) for dy in (-1, 0, 1) for j in s.col.get((x + dx, y + dy), ()) if .9 < c.p[2] - P[j].p[2] < 3.2), default=0)
            level = sum(P[j].n for dx in (-1, 0, 1) for dy in (-1, 0, 1) for j in s.col.get((x + dx, y + dy), ()) if j != i and abs(c.p[2] - P[j].p[2]) < .4)
            if low >= 5 and c.n + level < low: gone.add(i)
        for i in gone: del P[i]
        for l in s.col.values(): l[:] = [i for i in l if i not in gone]
        for c in P.values(): c.out -= gone; c.leap = {k: v for k, v in c.leap.items() if k not in gone}
        return len(gone)
    netted = False; lane = None; trust = 0.0
    def lanes(s, f=None):
        """Where a person walks and fights on this map (server/data/paths/MAP.lanes, tools/youmaps.py): each cell's share, 0 to 1. The more of it there is, the more it counts: all of it after six minutes."""
        f = f or os.path.join(R, 'server', 'data', 'paths', s.name + '.lanes')
        if not os.path.exists(f): return s
        s.lane = {}
        for x in open(f, encoding='utf-8'):
            if x[0] == '#': s.trust = min(1.0, float(x.split()[1]) / 360); continue
            x, y, z, w = map(float, x.split()); i = s.at((x, y, z), reach=1.6)
            if i is not None: s.lane[i] = max(s.lane.get(i, 0), w)
        return s
    goals = (); level = None      # level: the usable cells that are no tongue, worked out before (tools/known.py)
    def edges(s, files=None):
        """Where one of ours fell to his death (user/bots/MAP.falls, by player.py): never a place to go to, and a long way round is better than past it. Nor is the end of a tongue of floor a place to go to."""
        s.goals = set(s.good if s.level is None else s.level)
        for f in files if files is not None else [os.path.join(R, 'user', 'bots', s.name + '.falls'), os.path.join(R, 'logs', 'seq', 'mem', s.name + '.falls')]:
            if not os.path.exists(f): continue
            for x in open(f, encoding='utf-8'):
                q = tuple(map(float, x.split()[:3])); x, y = math.floor(q[0] / C), math.floor(q[1] / C)
                for i in {j for dx in (-2, -1, 0, 1, 2) for dy in (-2, -1, 0, 1, 2) for j in s.col.get((x + dx, y + dy), ()) if math.dist(s.cells[j].p, q) < 1.7}: s.cells[i].bad = max(s.cells[i].bad, 3); s.goals.discard(i)
        for i in list(s.goals) if s.level is None else ():
            x, y = (math.floor(v / C) for v in s.cells[i].p[:2]); z = s.cells[i].p[2]
            if sum(any(abs(s.cells[j].p[2] - z) < 1.1 for j in s.col.get((x + dx, y + dy), ())) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if dx or dy) < 4: s.goals.discard(i)
        return s
    def off(s, i):
        """How much longer a metre there counts than it is."""
        return 1 + 1.2 * s.trust * (1 - s.lane.get(i, 0)) if s.lane else 1
    def stairs(s):
        """The survey called every metre that rises by more than half of one a jump, and stairs rise by just that: whole flights had no steps, only a hop from their edge, and off it bots fell again and again (the way to the overtime's zone on Asylum, 28 Dec 2026).
        The stairs of Last Exit rise by .58 to .63: with the limit at .56 eleven hops in a row, and nobody got up there (the user, 30 Dec 2026).
        So: two cells side by side, one .35 to .70 higher, and the slope goes on just so below or above them: one can walk there."""
        P = s.cells; at = lambda x, y, z: next((k for k in s.col.get((math.floor(x / C), math.floor(y / C)), ()) if abs(P[k].p[2] - z) < .16), None); new = []
        for i, c in P.items():
            x, y, z = c.p
            for dx, dy in ((C, 0), (-C, 0), (0, C), (0, -C)):
                j = next((k for k in s.col.get((math.floor((x + dx) / C), math.floor((y + dy) / C)), ()) if .35 < P[k].p[2] - z < .70), None)
                if j is None or j in c.out: continue
                r = P[j].p[2] - z
                if at(x - dx, y - dy, z - r) is not None or at(x + 2 * dx, y + 2 * dy, z + 2 * r) is not None: new.append((i, j))
        for i, j in new: P[i].out.add(j); P[j].out.add(i); P[i].leap.pop(j, None)
        return new
    def finish(s, join=True):
        for i, c in s.cells.items() if join else ():                                                      # neighbours of the same height, both walked
            x, y = math.floor(c.p[0] / C), math.floor(c.p[1] / C)
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for j in s.col.get((x + dx, y + dy), ()) if dx or dy else ():
                        if abs(s.cells[j].p[2] - c.p[2]) < .35 and math.dist(s.cells[j].p, c.p) < 1.9: c.out.add(j)
        n = s.cells; fwd = {i: [j for j in (*c.out, *(k for k in c.leap if s.can(i, k)))] for i, c in n.items()}; back = collections.defaultdict(list)
        for i, l in fwd.items():
            for j in l: back[j].append(i)
        def flood(a, g, only=n):
            seen, q = {a}, [a]
            while q:
                for j in g[q.pop()]:
                    if j not in seen and j in only: seen.add(j); q.append(j)
            return seen
        left, s.good = set(n), set()
        for a in sorted(n, key=lambda i: -n[i].n)[:40]:                                    # the largest part from which one gets everywhere and back
            if a in s.good: continue
            g = flood(a, fwd) & flood(a, back)
            if len(g) > len(s.good): s.good = g
            if len(s.good) * 2 > len(n): break
        s.walk = flood(next(iter(s.good)), back) if s.good else set()                      # and the places one can only leave, such as a start room above a drop: ground too, but never a goal
        rest = set(n) - s.walk; s.isle = set(); seen = set()                               # islands: parts with ways of their own and none known to the rest. Whoever comes to life there is not to stand still (Crossroads, 29 Dec 2026)
        for a in sorted(rest, key=lambda i: -n[i].n)[:400]:
            if a in seen: continue
            g = flood(a, fwd, rest) & flood(a, back, rest); seen |= g
            if len(g) > 60: s.isle |= g
        return s
    def can(s, i, j):
        """A jump or drop a bot can copy: any way down, up to 2.2 m up, not too far."""
        a, b = s.cells[i], s.cells[j]; d = math.dist(a.p[:2], b.p[:2]); up = b.p[2] - a.p[2]; return d > GATE or d < (4.5 if up > .5 else 6.5) and -11 < up < (2.8 if a.leap.get(j, (0,))[0] >= 2.5 else 2.2)      # higher than 2.2 only where somebody was seen to do it
    through = None
    def gates(s):
        """[(where one goes in, where one comes out)]"""
        if s.through is None: s.through = [(c.p, s.cells[j].p) for c in s.cells.values() for j in c.leap if j in s.cells and math.dist(c.p, s.cells[j].p) > GATE]
        return s.through
    def way(s, a, b, avoid=None, most=6000):
        """Cells from a to b, each step one somebody made. avoid(point) -> metres added."""
        on = s.walk
        if a in s.isle and b in s.isle: on = s.isle
        elif a not in s.walk or b not in s.good: return None
        q, D, F, goal = [(0, a)], {a: 0}, {}, s.cells[b].p; done = set(); most = max(most * (3 if s.lane else 1), 2 * len(s.walk)); G = [(math.dist(o, goal) + 12, i) for i, o in s.gates()]; left = (lambda p: min(math.dist(p, goal), *(math.dist(p, i) + k for k, i in G))) if G else lambda p: math.dist(p, goal)
        while q and most:
            _, i = heapq.heappop(q); most -= 1
            if i == b:
                w = [b]
                while w[-1] != a: w.append(F[w[-1]])
                return w[::-1]
            if i in done: continue
            done.add(i); c = s.cells[i]
            for j in (*c.out, *c.leap):
                if j not in on or j in c.leap and j not in c.out and not s.can(i, j): continue
                if s.failed[i, j] > 1: continue
                e = s.cells[j]; k = D[i] + (12 if math.dist(c.p, e.p) > GATE else math.dist(c.p, e.p)) * (1 + .5 / e.n ** .5) * s.off(j) + e.bad * 4 + (3 if j not in c.out else 0) + (avoid(e.p) if avoid else 0)
                if k < D.get(j, 1e9): D[j] = k; F[j] = i; heapq.heappush(q, (k + left(e.p), j))
    def near(s, q, r=3):
        """The good cell next to a point, on its floor."""
        x, y = math.floor(q[0] / C), math.floor(q[1] / C); c = [j for dx in range(-r, r + 1) for dy in range(-r, r + 1) for j in s.col.get((x + dx, y + dy), ()) if (j in s.walk or j in s.isle) and abs(s.cells[j].p[2] - q[2]) < 1.6]
        return min(c, key=lambda j: math.dist(s.cells[j].p, q), default=None)
    def firm(s, q, r=.75):
        """May a foot be put here? A walked cell within r metres, at this height give or take a step."""
        x, y = math.floor(q[0] / C), math.floor(q[1] / C)
        return any((j in s.walk or j in s.isle) and math.dist(s.cells[j].p[:2], q[:2]) < r + .35 and abs(s.cells[j].p[2] - q[2]) < 1.0 for dx in (-1, 0, 1) for dy in (-1, 0, 1) for j in s.col.get((x + dx, y + dy), ()))
def lives(rows, gap=.6, cut=1.5):
    """One player's rows into lives: a gap or a jump of 12 m ends one; the last moments before the end do not count."""
    l = []; one = []
    for r in rows:
        if one and (r[0] - one[-1][0] > gap or math.dist(r[1], one[-1][1]) > 12): l.append(one); one = []
        one.append(r)
    l.append(one); return [[r for r in o if r[0] < o[-1][0] - cut] for o in l if o]
def from_track(f):
    """Old bot tracks have no floor mark: still in height for three rows running."""
    by = collections.defaultdict(list)
    for x in open(f, encoding='utf-8'):
        v = x.replace('back off', 'back').split()
        if len(v) > 5: by[v[1]].append((float(v[0]), tuple(map(float, v[3:6]))))
    for w in by.values():
        for l in lives([(t, p, None, 0) for t, p in w]):
            def vz(i): return (l[i + 1][1][2] - l[i][1][2]) / max(.02, l[i + 1][0] - l[i][0])
            yield [(r[0], r[1], 1 < i < len(l) - 2 and all(abs(vz(j)) < 1.6 for j in (i - 1, i)) and abs(vz(i) - vz(i - 1)) < 1.6, 0) for i, r in enumerate(l)]
def from_record(f):
    by = collections.defaultdict(list)
    for x in open(f, encoding='utf-8'):
        v = x.split()
        if len(v) > 8 and v[0][0] != '#' and v[8] != '-': by[v[1]].append((float(v[0]), tuple(map(float, v[2:5])), v[8] == '1', float(v[5])))
    for w in by.values(): yield from lives(w)
def load(name, tracks=()):
    """What is known of a map. Worked out once and kept in two small files (tools/known.py); KNOWN=0: anew from the recordings each time."""
    if tracks or os.environ.get('KNOWN') == '0' or os.environ.get('MERGE') == '0': return fresh(name, tracks)
    import known, afoot; return afoot.recall(known.load(name))
def fresh(name, tracks=()):
    g = Ground(name); recs = sorted(glob.glob(os.path.join(R, 'logs', 'you', name + '-*.rec')))
    for f in recs: [g.learn(l) for l in from_record(f)]
    for f in tracks: [g.learn(l) for l in from_track(f)]
    if tracks: g.air()
    g.finish(); n = None if len(g.good) >= 3000 else from_net(name)
    if n and recs and os.environ.get('MERGE') != '0':                                                                            # the net, and on top of it what a person walked: on Black Shield two thirds of that was floor the net did not know (26 Dec 2026)
        for f in recs: [n.learn(l) for l in from_record(f)]
        n.finish()
    return (n if n and len(n.good) > len(g.good) else g).lanes().edges()          # too little walked yet: the net of ways worked out by tools/net.py
def from_net(name):
    import netpack; l = netpack.lines(name)      # MAP.net, or the same lines out of ground.bin
    if l is None: return None
    g = Ground(name); g.netted = True
    for x in l:
        v = x.split()
        if v[0] == 'c': q = tuple(map(float, v[1:4])); i = g.next; g.next += 1; g.cells[i] = Cell(q); g.cells[i].n = int(v[4]); g.col[math.floor(q[0] / C), math.floor(q[1] / C)].append(i)
        elif v[0] == 'o': g.cells[int(v[1])].out.add(int(v[2]))
        else: g.cells[int(v[1])].leap[int(v[2])] = (float(v[3]) + (.3 if float(v[3]) > .4 else 0), .6)
    g.stairs(); return g.finish(False)
if __name__ == '__main__':
    g = load(sys.argv[1], sys.argv[2:]); P = [g.cells[i].p for i in g.good]; l = sum(1 for i in g.good for j in g.cells[i].leap if j in g.good)
    print(sys.argv[1], 'cells', len(g.cells), 'usable', len(g.good), 'only to leave', len(g.walk) - len(g.good), 'jumps and drops', l, 'kill zones', len(g.z), 'rows refused in zones', g.refused)
    if P: print('  from', [round(min(p[i] for p in P)) for i in range(3)], 'to', [round(max(p[i] for p in P)) for i in range(3)])
