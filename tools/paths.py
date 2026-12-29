"""What the test players know of a map: every place somebody walked. Points a metre apart; consecutive ones, and ones close together, are connected.
Files: server/data/paths/MAP.txt, one x y z a line, an empty line where a trail ends. MAP.nav: the whole ground, felt out by tools/survey_map.py, with places and what can be seen from them."""
import os, math, heapq, random
EYE = 1.68
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'server', 'data', 'paths')
class Paths:
    def __init__(s, name, leaps=True):
        s.file = os.path.join(D, name + '.txt'); s.p, s.e, s.cell, s.last = [], [], {}, {}; s.hop = set(); s.place, s.sees, s.at, s.starts, s.far, s.deadly, s.nav = [], {}, {}, [], {}, [], 0      # places: numbers of points; what each sees; (cell) -> places in it; where rounds began
        n = s.file[:-4] + '.nav'
        if os.path.exists(n) and (os.path.getsize(n) > 300000 or name == 't'):      # a small one: the survey began in a nook
            for l in open(n):
                w = l.split()
                if w[0] == 'p': i = len(s.p); q = (float(w[1]), float(w[2]), float(w[3]) + EYE); s.p.append(q); s.e.append({}); s.cell.setdefault(s.key(q), []).append(i)
                elif w[0] == 'e': i, j, k = map(int, w[1:]); s.link_felt(i, j, k)
                elif w[0] == 'v': i = int(w[1]); s.place.append(i); s.sees[i] = set(map(int, w[2:])); s.at.setdefault(s.big(s.p[i]), []).append(i)
        s.you, s.you_last = set(), {}; f = s.file[:-4] + '.you'
        if os.path.exists(f):
            for l in open(f):
                if l.strip(): q = tuple(map(float, l.split())); s.you.update(i for i in s.nearby(q, 1.3) if abs(s.p[i][2] - q[2]) < .8)
        s.hard = {}; s.flying = {}; f = s.file[:-4] + '.leap'
        if leaps and s.nav and os.path.exists(f):
            for l in open(f):
                if l[0] == 'e': s.link_felt(*map(int, l.split()[1:]))
        s.nav = len(s.p); f = s.file[:-4] + '.bad'                                      # the first so many points are felt out, the others walked; and where people died without an enemy
        if os.path.exists(f): s.deadly = [tuple(map(float, l.split())) for l in open(f) if l.strip()]
        if os.path.exists(s.file):
            k = None
            was = None
            for l in open(s.file):
                q = tuple(map(float, l.split())) if l.strip() else None
                if q and was and s.airy(was, q): k = None; was = q; continue              # in the air, falling or jumping: not ground
                k = s.add(q, k, False) if q else None; was = q
        s.out = open(s.file, 'a'); f = s.file[:-4] + '.starts'
        if os.path.exists(f): [s.begun(tuple(map(float, l.split())), False) for l in open(f) if l.strip()]
    def begun(s, q, write=True):
        """A round began for somebody here (feet). With two starts apart the arena is known: ground on sensible ways between them. The survey also found the land around it, where one dies."""
        if any(math.dist(q, o) < 20 for o in s.starts): return
        s.starts.append(q)
        if write: open(s.file[:-4] + '.starts', 'a').write('%.1f %.1f %.1f\n' % tuple(q))
        if not s.nav: return
        back = [{} for _ in s.p]
        for i, e in enumerate(s.e):
            for j, d in e.items(): back[j][i] = d
        def run(adj, a):
            D, Q = {a: 0}, [(0, a)]
            while Q:
                d, x = heapq.heappop(Q)
                if d > D[x]: continue
                for y, w in adj[x].items():
                    if d + w < D.get(y, 1e9): D[y] = d + w; heapq.heappush(Q, (d + w, y))
            return D
        a = [s.close((o[0], o[1], o[2] + EYE)) for o in s.starts]; T = [(run(s.e, i), run(back, i)) for i in a if i is not None]; far = {}
        for n, (f, b) in enumerate(T):
            for m, (g, h) in enumerate(T):
                if m == n or a[m] not in f or math.dist(s.p[a[n]], s.p[a[m]]) < 25: continue
                for x, d in f.items():
                    if x in h: far[x] = min(far.get(x, 9), (d + h[x]) / f[a[m]])
        trod = {(int(p[0] // 2), int(p[1] // 2)) for p in s.p[s.nav:]}; s.far = {i: 1 if s.key(s.p[i]) in trod else v for i, v in far.items()}
    def person(s, who, now, q):
        """Where a person walks (server/data/paths/MAP.you, on this PC only): the best teacher there is. A new line of points after a gap. For the next match; now() is only noted."""
        l = s.you_last.get(who)
        if l and math.dist(l[1], q) < .9: return
        with open(s.file[:-4] + '.you', 'a') as o: o.write(('' if l and math.dist(l[1], q) < 8 and now - l[0] < 3 else '\n') + '%.1f %.1f %.1f\n' % q)
        s.you_last[who] = (now, q)
    def flown(s, i):
        """A walked point with known ground 0.7 to 2.4 m right below it: nobody stands there, somebody jumped past. 1 or 0."""
        if i < s.nav: return 0
        if i not in s.flying: p = s.p[i]; s.flying[i] = int(any(.7 < p[2] - s.p[k][2] < 2.4 for k in s.nearby(p, .75)))
        return s.flying[i]
    def drops(s, a, b):
        """Is there a drop from about a to about b that was felt out?"""
        A = s.nearby(a, 1.3); B = set(s.nearby(b, 1.3)); return any(j in B and (i, j) in s.hop and s.p[j][2] < s.p[i][2] - .7 for i in A if abs(s.p[i][2] - a[2]) < 1 for j in s.e[i])
    def hinder(s, q, wide=1.8):
        """Somebody could not get on here: until the next match the ground round q counts as 12 m longer a step. Never shut altogether, it may be the only way."""
        for i in range(len(s.p)):
            if math.dist(s.p[i], q) < wide: s.hard[i] = min(36, s.hard.get(i, 0) + 12)
    def odd(s, i):
        """How far off the arena a point is: 0 inside, up to 1; 9 where people die."""
        p = s.p[i]
        if any(math.dist(p, q) < 2.5 for q in s.deadly): return 9
        return 0 if not s.far or i >= s.nav else min(1, max(0, s.far.get(i, 9) - 1.2) * 4)
    def died(s, q):
        """Somebody died here (eyes) and no enemy did it."""
        if any(math.dist(q, o) < 4 for o in s.deadly): return
        s.deadly.append(q); open(s.file[:-4] + '.bad', 'a').write('%.1f %.1f %.1f\n' % q)
    def big(s, q): return int(q[0] // 4), int(q[1] // 4)
    def nearest(s, q, r=7):
        """The place nearest to an eye's position, or None."""
        a, b = s.big(q); c = [i for x in range(a - 2, a + 3) for y in range(b - 2, b + 3) for i in s.at.get((x, y), ()) if math.dist(s.p[i], q) < r]
        return min(c, key=lambda i: math.dist(s.p[i], q) + abs(s.p[i][2] - q[2]), default=None)
    def post(s, me, toward, best, friends, r, target=True, most=38, forward=.62, been=()):
        """A place to hold: it sees `toward` (or the ground on the way there) from the distance the gun likes, has somewhere close by to disappear, and looks from another side than the friends do. Eyes' positions."""
        t = s.nearest(toward, 9); mine = s.nearest(me)
        if t is None: return None
        o = []
        for i in s.place:
            p = s.p[i]; d = math.dist(p, me)
            if d > most: continue
            u = s.odd(i)
            if u > .9: continue
            v = s.sees[i]; far = math.dist(p, toward); x = r.uniform(0, 5) - d * .12 - 8 * u
            if target:
                if t not in v: continue
                x -= max(0, best[0] - far, far - best[1]) * .7
            else: way = [j for j in v if math.dist(s.p[j], toward) < far - 5 and best[0] < math.dist(s.p[j], p) < best[1] + 8]; x += min(len(way), 14) * .5 - abs(math.dist(me, toward) * forward - far) * (.12 if forward > .5 else .3)          # lines towards where they come from; some way forward
            danger = t if target else (max(v, key=lambda j: -math.dist(s.p[j], toward)) if v else None); a, b = s.big(p)
            if any(danger is not None and j != i and danger not in s.sees[j] and math.dist(s.p[j], p) < 5 for q in range(a - 1, a + 2) for w in range(b - 1, b + 2) for j in s.at.get((q, w), ())): x += 4
            x -= max(0, len(v) - 90) * .04                                              # out in the open everybody sees you
            for f in friends:
                g = math.dist(f, p); x -= 5 if g < 4 else max(0, g - 26) * .2
                a1, a2 = (math.atan2(z[1] - toward[1], z[0] - toward[0]) for z in (f, p)); x += 2.2 * min(1.2, abs((a1 - a2 + math.pi) % (2 * math.pi) - math.pi))
            if i == mine: x -= 3
            if s.hard.get(i): x -= 12                                                   # somebody tried in vain to get there
            x -= 7 * sum(math.dist(p, v) < 8 for v in been)                             # just been there
            o.append((x, i))
        return s.p[max(o)[1]] if o else None
    def lines(s, q, toward, n, r):
        """Where to look from here: some of the far ends of what can be seen, those towards the enemy more often."""
        i = s.nearest(q); v = [j for j in s.sees.get(i, ()) if 9 < math.dist(s.p[j], q) < 45]
        if not v: return []
        return [s.p[j] for j in r.choices(v, [1 / (4 + math.dist(s.p[j], toward)) ** 2 if toward else 1 for j in v], k=n)]
    def key(s, q): return int(q[0] // 2), int(q[1] // 2)
    def around(s, q, r):
        a, b = s.key(q); return [i for x in range(a - 1, a + 2) for y in range(b - 1, b + 2) for i in s.cell.get((x, y), ()) if math.dist(s.p[i], q) < r]
    def add(s, q, before, write=True):
        """A step of a trail; before = the point it came from. -> the number of the point it is now at."""
        n = s.around(q, .7); i = min(n, key=lambda i: math.dist(s.p[i], q)) if n else None
        if i is None:
            i = len(s.p); s.p.append(q); s.e.append({}); s.cell.setdefault(s.key(q), []).append(i)
            for j in s.around(q, 1.0 if s.nav else 1.7):                               # with a survey: only next to where one stands, there may be a thin wall between
                if j != i and abs(s.p[j][2] - q[2]) < .7: s.link(i, j)
        # One real step, no more. It was six metres once: whoever paused for a moment was joined up straight through the wall, 20,840 times on the six maps played most, and the bots ran against walls there (24 Dec 2026).
        if before is not None and before != i and math.dist(s.p[before], s.p[i]) < 2.0: s.link(before, i)
        if write: s.out.write('%.1f %.1f %.1f\n' % q)
        return i
    def link_felt(s, i, j, k):
        """A way tried with rays: 0 step, 1 jump, 2 drop (tools/survey_map.py), 3 double jump, 4 long drop (tools/leaps.py). These never cost the extra of an unproven climb."""
        s.e[i][j] = math.dist(s.p[i], s.p[j]) + (0, 1.5, .5, 5, 1)[k]
        if k: s.hop.add((i, j))
    def airy(s, a, b): return abs(b[2] - a[2]) > .5 + .8 * math.dist(a[:2], b[:2])
    def link(s, i, j):
        """Both ways, but nobody climbs what somebody dropped: more than 1.3 m up is no way, nor is a steep one (points in the air, from falls, made stairs of them)."""
        d = math.dist(s.p[i], s.p[j]); up = s.p[j][2] - s.p[i][2]; most = min(1.3, .3 + .7 * math.dist(s.p[i][:2], s.p[j][:2]))
        if up <= most: s.e[i][j] = d
        if -up <= most: s.e[j][i] = d
    def walk(s, who, q):
        """Note where somebody is now."""
        l = s.last.get(who)
        if l is None or math.dist(l[1], q) > 8: s.out.write('\n'); s.last[who] = (s.add(q, None), q)
        elif math.dist(l[1], q) > .9 and s.airy(l[1], q): s.out.write('\n'); s.last[who] = (None, q)
        elif math.dist(l[1], q) > .9: s.last[who] = (s.add(q, l[0]), q)
    def close(s, q):
        """The number of the point nearest to q."""
        a, b = s.key(q)
        for w in (1, 3): 
            c = [i for x in range(a - w, a + w + 1) for y in range(b - w, b + w + 1) for i in s.cell.get((x, y), ())]
            if c: return min(c, key=lambda i: math.dist(s.p[i], q) + abs(s.p[i][2] - q[2]))
        return None
    def nearby(s, q, wide):
        """All points within so many metres on the flat, whatever their height."""
        a, b = s.key(q); return [i for x in range(a - 2, a + 3) for y in range(b - 2, b + 3) for i in s.cell.get((x, y), ()) if math.dist(s.p[i][:2], q[:2]) < wide]
    def way(s, a, b, unseen=None):
        """(length, points) along known ground from a to b, or None. unseen: somebody stands there; ground in view of them counts three times."""
        i, j = s.close(a), s.close(b)
        if i is None or j is None or math.dist(s.p[i], a) > 6 or math.dist(s.p[j], b) > 6: return None
        t = s.nearest(unseen, 9) if unseen else None; bad = s.sees.get(t, ()); B = s.p[j]; look, odd = {}, {}
        def cost(y):
            if y not in odd: odd[y] = (.5 if y in s.you else 1) * (1 + 4 * s.odd(y))      # where a person walks it is half as far
            if not bad: return odd[y]
            k = s.big(s.p[y])
            if k not in look: look[k] = 3 if any(x in bad for x in s.at.get(k, ())) else 1
            return look[k] * odd[y]
        D, F, Q, done = {i: 0}, {}, [(0, i)], set()
        while Q:
            _, x = heapq.heappop(Q)
            if x == j: break
            if x in done: continue
            done.add(x); d = D[x]
            for y, w in s.e[x].items():
                # Most trails were walked by Titans, who lift nine metres; a Hunter gets 4.4, a Warlock 3.2. A step over 0.7 m counts as 30 m for each metre: up the ramp or the stairs, if there is one.
                up = s.p[y][2] - s.p[x][2]; n = d + w * cost(y) + s.hard.get(y, 0) + (30 * up if up > .7 and (x, y) not in s.hop else 0) + 15 * s.flown(y)
                if n < D.get(y, 1e9): D[y] = n; F[y] = x; heapq.heappush(Q, (n + (.5 if s.you else 1) * math.dist(s.p[y], B), y))
        if j not in D: return None
        o = [j]
        while o[-1] != i: o.append(F[o[-1]])
        return D[j], [s.p[k] for k in reversed(o)]
