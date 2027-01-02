# SPDX-License-Identifier: GPL-2.0-or-later
"""The new bots (from 24 Dec 2026): players that walk only where a person has walked (tools/ground.py), and think little but clearly.
player.py COPIES=7,8 [SECS=600] [SKILL=K: all of them that good, for a test; else everybody as good as their name says (squad.py skill())] [MAP=pvp_rooftops] [TRACK=FILE] [SEED=track,track] [FIGHT=0: only walk]
Legs: the way over walked cells; every step is checked, without ground there is no step. Eyes: only what is in front or loud. Head: look for them, fight, get behind something when hurt, come back."""
import sys, os, re, json, glob, time, heapq, math, random, threading, traceback, collections; R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, os.path.join(R, 'tools'))
import squad, hands, memory, ground, words, team, mood, wits, medic, threat, wheel, behind; from squad import up, wrap, step, dist, EYE, HEAD, CHEST
sys.path.append(os.path.join(R, 'server')); import patient, numbering
BOTS = {p['name'] for n in (*range(2, 14), *numbering.BOTS) if n != 7 and (p := squad.person(n)) and 'name' in p}      # their lines are no orders
EARLY = os.environ.get('EARLY')                      # test: do they open a crate that is still shut?
SUPERS = dict(striker=(5.5, 0, 'once'), defender=(12, 0, 'shield'), sunbreaker=(24, 12, 'throw'), gunslinger=(34, 8, 'throw'), nightstalker=(26, 0, 'once'), bladedancer=(9, 10, 'blade'), voidwalker=(22, 0, 'once'), sunsinger=(16, 9, 'grenades'), stormcaller=(13, 11, 'blade'))      # how near, how many seconds it lasts, how it is used
import afoot      # his own way where none is known
HANGS = {'pvp_subway': ((-11, -31.7, 49.2), (-2.5, -29, 54.6))}      # the escalator of Last Exit bots hang on (three of three, 4 to 11 s, 31 Dec 2026); on the one beside it 22 of 22 ran up in 1.2 s
HOP = os.environ.get('D1_HOP', '1') != '0'
CORNER = os.environ.get('D1_CORNER', '1') != '0'      # round a corner he is caught on, see Legs.round_
LEDGE = os.environ.get('D1_LEDGE', '1') != '0'      # up a ledge without losing time (2 Jan 2027, see Legs.steer)
class Legs:
    """From here to there on walked ground. Knows nothing of the game: steer(now, feet, on the floor?) -> (heading or None, jump, run?). Tested by tools/playertest.py."""
    def __init__(s, g, rng): s.g, s.r = g, rng; s.goal = None; s.avoid = None; s.way = []; s.leap = None; s.count = collections.Counter(); s.best = (1e9, 0); s.mark = None; s.back = None; s.asked = -9; s.been = collections.deque([(0, (1e9, 0, 0))])
    railing = None      # (feet, landing) -> how high to jump over what stands before the edge: 0 nothing, None a wall. Set by the player, who can look
    void = None         # (feet, a point) -> nothing in between, and no floor below it? Set by the player, who can look
    off = {}
    wheel = None        # tools/wheel.py: the turning wheels of The Burning Shrine. Set by the player, who can look
    felt = 0.0
    low = None          # (feet, heading) -> does something low stand there, free above it? Set by the player, who can look
    hopped = ()
    def worth(s, now, feet, h):
        """Not getting on: is a jump any use? Only over something low on level ground, and once at a place. On stairs and slopes never: there bots hopped on the spot again and again, most of all at the escalator of Last Exit (218 such jumps on that map in 169 bot minutes, 75 of them there, 31 Dec 2026). D1_HOP=0: as before."""
        if not HOP: return True
        if any(now - t < 20 and math.dist(q, feet) < 2.5 for t, q in s.hopped): return False
        x, y = math.floor(feet[0]), math.floor(feet[1]); P = s.g.cells      # any step up or down within a metre and a half: stairs or a slope
        if any(.3 < abs(P[i].p[2] - feet[2]) < 1.3 and math.dist(P[i].p[:2], feet[:2]) < 1.6 for dx in (-2, -1, 0, 1, 2) for dy in (-2, -1, 0, 1, 2) for i in s.g.col.get((x + dx, y + dy), ()) if i in P) or not (s.low and s.low(feet, h)): s.count['no use in a hop'] += 1; return False
        s.hopped = [*s.hopped[-5:], (now, tuple(feet))]; return True
    def stop(s): s.goal, s.way, s.leap, s.back = None, [], None, None
    def brake(s, now, feet):
        """At a run one slides two to three metres on. Where will the feet be in 0.4 s? If that is no walked ground and there is nothing below: back at once. (Black Shield, 26 Dec 2026: along the outer edge at 7 m/s, turned too late, over.)"""
        old = next((x for x in reversed(s.been) if .12 < now - x[0] < .5), None)
        if not s.void or not old or now - s.felt < .1: return False
        v = [(a - b) / (now - old[0]) for a, b in zip(feet[:2], old[1][:2])]
        if not 4.2 < math.hypot(*v) < 12: return False
        q = (feet[0] + v[0] * .4, feet[1] + v[1] * .4, feet[2])
        if s.g.firm(q, .6): return False
        s.felt = now
        if not s.void(feet, q): return False
        s.back = (math.atan2(-v[1], -v[0]), now + .3); s.count['braked'] += 1; return True
    def off_wheel(s, cell):      # nobody stops before a wheel or in it: the nearest ground beside it instead
        k = id(s.g), cell
        if k not in s.off: P = s.g.cells; q = P[cell].p; s.off[k] = cell if not s.wheel.beside(q) else min((i for i in s.g.good if math.dist(P[i].p, q) < 12 and not s.wheel.beside(P[i].p)), key=lambda i: math.dist(P[i].p, q), default=cell)
        return s.off[k]
    def go(s, now, feet, cell, avoid=None):
        """True: there is a way."""
        if cell is None: return False
        if s.wheel and s.wheel.at: cell = s.off_wheel(cell)
        s.avoid = avoid
        if s.goal == cell and s.way: return True
        if s.leap: return bool(s.way)
        if b := HANGS.get(getattr(s.g, 'name', '')): plain0 = avoid; avoid = lambda q: (plain0(q) if plain0 else 0) + 15 * all(x <= a <= y for a, x, y in zip(q, *b))
        if s.wheel: s.wheel.check(now, feet)
        if s.wheel and s.wheel.shut: plain = avoid; avoid = lambda q: (plain(q) if plain else 0) + s.wheel.dear(now, q)
        a = s.g.near(feet); w = s.g.way(a, cell, avoid) if a is not None else None
        if not w: s.count['no way'] += 1; return False
        s.goal, s.way, s.mark, s.back = cell, w, (feet, now), None; return True
    def clear(s, a, b):
        """Walked ground all along a straight line?"""
        d = math.dist(a[:2], b[:2]); n = max(1, int(d / .5)); return all(s.g.firm((a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n, a[2] + (b[2] - a[2]) * i / n), .55) for i in range(1, n + 1))
    def may(s, feet, h, far): return all(s.g.firm(step(feet, h, x), .7) for x in ((.7, 1.3) if far < 2 else (.7, 1.4, 2.1, 2.8)))
    def steer(s, now, feet, floor, speed=5.0):
        P = s.g.cells
        if s.leap:                                                                        # on the way over an edge or up a ledge: straight at the landing until the feet are down
            if len(s.leap) > 5: return afoot.through(s, now, feet, floor)
            j, t, need, pressed, src = s.leap; q = P[j].p; h = math.atan2(q[1] - feet[1], q[0] - feet[0]); near = math.dist(feet[:2], q[:2])
            deep = P[src].p[2] - q[2] > 3
            if LEDGE and floor and not deep and now - t > .35 and near >= 1.3:      # landed further on than planned, on the way all the same: on from there. They turned round and ran back to the one cell (Last Exit, 2 Jan 2027: two to three seconds)
                k = -1
                for i, c in enumerate(s.way[:9]):
                    if i and c not in P[s.way[i - 1]].out: break
                    if math.dist(P[c].p[:2], feet[:2]) < 1.3 and abs(P[c].p[2] - feet[2]) < .7: k = i
                if k >= 0: s.way = s.way[k:]; s.leap = None; s.count['leap ok'] += 1; s.count['leap landed further on'] += 1; s.mark = (feet, now); return s.steer(now, feet, floor, speed)
            down = deep and floor and abs(feet[2] - q[2]) < 1.5 and near < 11 and s.g.near(feet, 1) is not None      # a deep fall carries him metres past the landing; down there is down there
            if down or floor and now - t > .35 and (near < 1.3 and abs(feet[2] - q[2]) < 1.0 or now - t > 1.6) or now - t > 3.2:
                ok = down or near < 1.6 and abs(feet[2] - q[2]) < 1.2; s.count['leap ok' if ok else 'leap missed'] += 1; s.leap = None
                if not ok: s.g.failed[src, j] += 1; s.stop(); return None, 0, False
            else:
                jump = 0
                if need > .45 and not pressed: jump = 5; s.leap[3] = 1
                elif need > 1.3 and pressed == 1 and now - t > .36: jump = 6; s.leap[3] = 2
                if feet[2] - q[2] > 1.0 and (deep or floor):      # still up there: on over the edge, not stopping half a metre short of it (the start of Pantheon); in the air on towards the way ahead, not back under the edge
                    e = P[s.way[min(4, len(s.way) - 1)]].p if s.way and not floor else q; o = P[src].p if floor else feet
                    if math.dist(o[:2], e[:2]) > .3 and (not floor or near <= .9): return math.atan2(e[1] - o[1], e[0] - o[0]), jump, False
                return (h if near > .5 else None), jump, False
        if not s.way: return None, 0, False
        s.been.append((now, feet))
        while len(s.been) > 1 and now - s.been[0][0] > 7: s.been.popleft()
        if now - s.been[0][0] > 6.4 and len(s.way) > 4 and all(math.dist(x[1], feet) < 5 for x in s.been):
            for a, b in zip(s.way[:5], s.way[1:6]): s.g.failed[a, b] += 2 if b not in P[a].out else 1
            s.count['gave up'] += 1; s.been.clear(); s.stop(); return None, 0, False
        i = min(range(min(len(s.way), 7)), key=lambda i: math.dist(P[s.way[i]].p, feet)); s.way = s.way[i:]
        if len(s.way) == 1 and math.dist(P[s.way[0]].p[:2], feet[:2]) < .9: s.goal = None; s.way = []; s.count['arrived'] += 1; return None, 0, False
        if math.dist(P[s.way[0]].p, feet) > 3.5: s.count['off the way'] += 1; g = s.goal; s.stop(); s.go(now, feet, g, s.avoid); return None, 0, False
        if s.wheel and s.wheel.at and (w := s.wheel.steer(now, feet, floor, s.way, P, s.count)):
            s.mark = (feet, now); s.been.clear()
            if w == 'other': g = s.goal; s.stop(); s.go(now, feet, g, s.avoid); return None, 0, False
            return w
        # the next edge or ledge of the way
        for k in range(min(len(s.way) - 1, 3)):
            a, b = s.way[k], s.way[k + 1]
            if b not in P[a].out:
                if math.dist(P[a].p[:2], feet[:2]) < .8 and floor:
                    if math.dist(P[a].p, P[b].p) > ground.GATE: was = next((x[1] for x in reversed(s.been) if math.dist(x[1], feet) > 1.2), feet); s.leap = [b, now, 0, 0, a, math.atan2(feet[1] - was[1], feet[0] - was[0]), feet]; s.way = s.way[k + 1:]; s.mark = (feet, now); return s.steer(now, feet, floor, speed)
                    bar = s.railing(feet, P[b].p) if s.railing else 0
                    if bar is None: s.g.failed[a, b] += 2; s.count['wall before a drop'] += 1; s.stop(); return None, 0, False
                    s.count['over a railing'] += bar > 0; peak = P[a].leap[b][0]; rise = P[b].p[2] - P[a].p[2]; s.leap = [b, now, max(peak * .75 if math.dist(P[a].p[:2], P[b].p[:2]) > 2.2 or rise > .4 else 0, rise + .15 if rise > .4 else 0, bar), 0, a]; s.way = s.way[k + 1:]; s.mark = (feet, now); return s.steer(now, feet, floor, speed)
                q = P[a].p; h = math.atan2(q[1] - feet[1], q[0] - feet[0]); return s.checked(now, feet, h, floor, False, True)
        t = P[s.way[min(1, len(s.way) - 1)]].p; run = 0                                   # look ahead as far as the line is walked ground, and never past a leap
        for k in range(1, min(len(s.way), 9)):
            if s.way[k] not in P[s.way[k - 1]].out: break
            q = P[s.way[k]].p
            if math.dist(q[:2], feet[:2]) > 6.5 or abs(q[2] - feet[2]) > 1.6 or not s.clear(feet, q): break
            t = q; run = math.dist(q[:2], feet[:2])
        return s.checked(now, feet, math.atan2(t[1] - feet[1], t[0] - feet[0]), floor, run > 4.5)
    brink = -9      # when the way last led over an edge on purpose
    roomy = None      # (feet, [directions]) -> [does a body fit that way for most of a metre?], one question to the game; set by the player
    slip = None      # (direction, until)
    slips = 0; eyed = -9
    def round_(s, now, feet, h):
        """He pushes on and does not move: the way cuts a corner and his shoulder is on it (Last Exit, 1 Jan 2027: 1.4 s and more each time at the railing by the lobby stairs). The side that is free and turns least, towards the next step of the way."""
        P = s.g.cells; q = next((P[i].p for i in s.way[:3] if math.dist(P[i].p[:2], feet[:2]) > .6), None); a = math.atan2(q[1] - feet[1], q[0] - feet[0]) if q else h; l = [a + d for d in (0, .6, -.6, 1.1, -1.1, 1.6, -1.6)]
        if s.slips % 2: l = [l[i] for i in (0, 2, 1, 4, 3, 6, 5)]      # the other side first next time
        k = max(0, min(.6, (q[2] - feet[2]) / max(.6, math.dist(q[:2], feet[:2])))) if q else 0; t = s.roomy(feet, l, k); s.slips += 1; return next((x for x, ok in zip(l, t) if ok and s.may(feet, x, 1)), None)
    def checked(s, now, feet, h, floor, run, ledge=False):
        if s.slip and now < s.slip[1] and floor and not ledge: return s.slip[0], 0, False
        if ledge: s.brink = now
        if floor and not ledge and not (s.back and now < s.back[1]): s.brake(now, feet)
        if s.back and now < s.back[1]: h = s.back[0]; return (h, 0, False) if s.may(feet, h, 1) else (None, 0, False)
        if s.mark is None or math.dist(s.mark[0][:2], feet[:2]) > .9 or floor and abs(s.mark[0][2] - feet[2]) > .9: s.mark = (feet, now)
        elif now - s.mark[1] > (.4 if CORNER and s.roomy else .6) and floor:
            late = now - s.mark[1]
            o = next((x for x in reversed(s.been) if now - x[0] > .28), None)
            if CORNER and late > .4 and s.roomy and not ledge and now - s.eyed > .5 and o and now - o[0] < .6 and math.dist(o[1][:2], feet[:2]) < .25:      # pushes and stands still: not merely slow to start
                s.eyed = now; x = s.round_(now, feet, h)
                if x is not None: s.slip = x, now + .25; s.count['round a corner'] += 1; return x, 0, False
            if late > 1.4:                                                                # something is there that nobody can see: remember, step back, another way
                for a, b in zip(s.way[:3], s.way[1:4]): s.g.failed[a, b] += 2
                for i in s.way[1:3]: s.g.cells[i].bad += 1
                s.count['blocked'] += 1; s.back = (h + math.pi + s.r.uniform(-.6, .6), now + .35); s.goal = None; s.way = []; s.mark = (feet, now); return None, 0, False
            if late > .6 and now - s.asked > .9 and s.may(feet, h, 1) and s.worth(now, feet, h): s.asked = now; s.count['hop'] += 1; return h, 5, False
        if not floor: return h, 0, False
        far = 3 if run else 1
        for a in (0, .3, -.3, .6, -.6, .95, -.95):
            if s.may(feet, h + a, 1): return h + a, 0, run and a == 0 and s.may(feet, h, far)
        s.count['no ground'] += 1; return None, 0, False                                  # nothing walked ahead: stand still rather than fall
class Search:
    """From a place nobody has walked to the nearest known ground, by feeling with the game's own rays from point to point: no wall between, a floor below (up to 0.6 m higher, 4.4 m lower), no kill zone.
    work(k, seconds): some of it, True when ended; way: the points. What it finds becomes ground, so it is searched for once."""
    STEP = 1.4; LOW = (.45, .1, -.25, -.6, -1.1, -1.9, -2.9, -4.4)
    def __init__(s, g, feet, out=None):
        s.out = out; s.start = tuple(feet)      # out: a goal there must be a way to from where the search ends (known ground, but no way on from it)
        s.g, s.way, s.over = g, None, False; s.home = [g.cells[j].p for j in g.good if math.dist(g.cells[j].p[:2], feet[:2]) < 60]; s.at = {(0, 0, 0): tuple(feet)}; s.came = {}; s.cost = {(0, 0, 0): 0}; s.done = set(); s.n = 0; s.q = [(s.far(feet), (0, 0, 0))] if s.home else []
    def far(s, p): return min((math.dist(p[:2], h[:2]) + 1.5 * abs(p[2] - h[2]) for h in s.home), default=99)
    HOP = (1.55, 1.0); TOP = 2.7
    def work(s, k, seconds, most=900):
        """Several places in one question to the game: it answers one a frame."""
        end = time.time() + seconds; D = [(1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)]; Z = s.HOP + s.LOW; w = 5 + len(Z)
        while time.time() < end and not s.over:
            L = []
            while s.q and len(L) < 6 and not s.over:
                _, a = heapq.heappop(s.q)
                if a in s.done: continue
                s.done.add(a); s.n += 1; p = s.at[a]
                if s.n > 1 and s.g.firm(p, .3) and (s.out is None or math.dist(p, s.start) > 3.2 and s.leads(p)): s.end(a, k); return True
                L.append(a)
            if not L or s.n > most: s.over = True; break
            l = []; P = []
            for a in L:
                p = s.at[a]
                for x, y in D:
                    q = (p[0] + x * s.STEP * (.75 if x and y else 1), p[1] + y * s.STEP * (.75 if x and y else 1), p[2]); P.append((a, p, q))
                    l += [(up(p, 1.25), up(q, 1.25)), (up(p, .75), up(q, .75)), (up(p, .75), up(q, 1.55)), (up(p, s.TOP), up(q, s.TOP)), (up(p, 1), up(p, s.TOP))] + [(up(q, s.TOP if z > .9 else 1.2), up(q, z)) for z in Z]
            t = k.rays(l)
            if len(t) != len(l): continue
            for i, (a, p, q) in enumerate(P):
                o = t[i * w:i * w + w]; f = o[5:]; flat = not o[0] and not o[1]
                if not o[3] and not o[4] and (f[0] or f[1]) and not flat: z = Z[0] if f[0] else Z[1]; more = 2.5        # over the edge of something: a jump up
                elif (flat or not o[2] and any(f[2:5])) and f[-1]: z = Z[2 + f[2:].index(True)]; more = 0                 # level, a drop, or up a slope or stairs (there the low line runs into the ground)
                else: continue
                q = (q[0], q[1], p[2] + (z + .15 if z > -.5 else z + .3)); b = (round(q[0] / .9), round(q[1] / .9), round(q[2] / 1.5))
                if b in s.done or s.g.deadly(q): continue
                c = s.cost[a] + math.dist(p, q) + more
                if c < s.cost.get(b, 1e9): s.cost[b] = c; s.at[b] = q; s.came[b] = a; heapq.heappush(s.q, (c * .6 + s.far(q), b))
        return s.over
    reach = None
    def leads(s, p):
        """Is there a way from here to the goal, without the steps that failed? Worked out once, from the goal back."""
        if s.reach is None:
            back = collections.defaultdict(list); g = s.g
            for i, c in g.cells.items():
                for j in (*c.out, *c.leap):
                    if j in g.walk and g.failed[i, j] < 2 and (j in c.out or g.can(i, j)): back[j].append(i)
            s.reach, q = {s.out}, [s.out]
            while q:
                for j in back[q.pop()]:
                    if j not in s.reach: s.reach.add(j); q.append(j)
        return s.g.near(p, 1) in s.reach
    def end(s, a, k):
        w = [a]
        while w[-1] in s.came and len(w) < 400: w.append(s.came[w[-1]])
        s.way = afoot.inward(k, [s.at[x] for x in w[::-1]]); s.over = True; g = s.g; last = None
        for i, p in enumerate(s.way):
            c = g.at(p, True) if i < len(s.way) - 1 else g.near(p); g.walk.add(c)
            if last is not None and last != c:
                dz = g.cells[c].p[2] - g.cells[last].p[2]
                if abs(dz) < .7: g.link(last, c); g.link(c, last)
                else: g.link(last, c, max(0, dz))
            last = c
class Side:
    """What a team tells each other: where somebody was seen, who is down."""
    def __init__(s): s.seen, s.down, s.start, s.mind = {}, {}, None, None; s.falls = {}; s.help = {}; s.push = None; s.began = 0; s.scars = []; s.match = None      # scars: where we fell in this match, and from where: (when, place, his place or None, the way we had taken); falls: when each of them fell; help: the fallen one -> (who goes there, when they last said so, how far)
    def scar(s, t, p):
        """Kept for the whole match: brain.py goes another way and stands elsewhere after it. Only what a person beside him would know: where he lay, and where we last saw somebody near."""
        if p is None: return
        q = min((x for u, x in list(s.seen.values()) if t - u < 4), key=lambda x: dist(x, p), default=None); w = getattr(s, 'hold', None); s.scars = s.scars[-39:] + [(t, tuple(p), q and tuple(q), w.way.get('tag') if w and w.way else None)]
    def begin(s, now, feet, crates):
        """One of us is back. In rounds everybody starts anew, perhaps on the other side of the map."""
        if crates and crates.now != s.match: s.match = crates.now; s.scars = []      # another match, perhaps another map: the same numbers are another place there; what lasts is memory.py's
        if s.start and crates and crates.rounds and crates.round_at > s.began and now - crates.round_at < 20: s.start = None
        if not s.start: s.start = feet; s.began = now
    def fell(s, i, t, p):
        """Down, and how often: every further time in a round it takes longer until one can be helped up. Two may tell the same fall."""
        u = s.down.get(i); s.down[i] = (u[0] if u and t - u[0] < 6 else t, p); l = s.falls.setdefault(i, []); l and t - l[-1] < 6 or (l.append(t), s.scar(t, p))      # his own copy may say so 3.4 s after the others saw it: the first one has the time, he has the place
class Crates:
    """The ammo crates that are there now, as the marks on everybody's screen show them: (heavy?, number) -> place. From the log of the server that holds our match."""
    def __init__(s, copies): s.big_ = {}; s.pact = mood.Pact(); s.how = {}; s.what = {}; s.crests = []; s.own = {f'd1{n - 1:06x}00000001' for n in copies}; s.copies = list(copies); s.at, s.sets, s.now, s.map, s.mode, s.seats, s.fell = {}, {}, None, {}, {}, {}, None; s.big, s.flat = {}, {}; s.names = {}; s.zones, s.team, s.spot, s.dig = {}, {}, {}, {}; s.sparks, s.rift = {}, {}; s.lasts = {}; s.tie = {}; s.nth = collections.Counter()      # nth: how many matches each log has had; lasts: seconds of a round; tie: map -> (number, place) of the overtime's zone; sparks: server log -> ('there', None, None) or ('held', seat, which rift), rift: map -> places of the Spark and the two Rifts; spot: at which of its places a flag stands (Salvage's one ring has seven); zones: Control's flags, number -> team or None; team: seat -> team; seats: which copy sits where; fell(who, whom): copies, a kill the server counted
    def places(s, w):
        if w not in s.map:
            try:
                with open(os.path.join(R, 'server', 'data', 'names.json')) as h: N = json.load(h)[w]['names']
                with open(os.path.join(R, 'server', 'data', 'places.json')) as h: P = json.load(h)[w]
            except (OSError, KeyError, ValueError): N, P = {}, {}
            big = sorted(int(i) for i, n in N.items() if '.heavy_ammo_spawner' in n); s.big[w] = {int(i) for i, n in N.items() if 'heavy' in n}; s.flat[w] = [int(i) for n, i in sorted((n, i) for i, n in N.items() if 'dominion.zones' in n)]; s.dig[w] = {int(i): P[n] for i, n in N.items() if (n == 'salvage.capture_zone' or n.endswith('.tiebreaker')) and n in P}; s.tie[w] = next(((int(i), tuple(P[n][0])) for i, n in N.items() if n.endswith('.tiebreaker') and n in P), None); s.map[w] = {int(i): (P[n][big.index(int(i))] if int(i) in big and big.index(int(i)) < len(P[n]) else P[n][0]) for i, n in N.items() if ('ammo' in n or 'dominion.zones' in n) and n in P}
        return s.map[w]
    how = {}; rounds = property(lambda s: s.how.get(s.now, (False, 0))[0]); round_at = property(lambda s: s.how.get(s.now, (False, 0))[1])      # is this played in rounds, and when did this one begin
    revives = property(lambda s: s.rounds or any(x in s.what.get(s.now, b'') for x in (b'Skirmish', b'Doubles', b'Salvage')))      # may one be helped up here? The game's own table of modes says so (0x80B1A06E, allow_resurrection): these and Elimination and Trials, no other. Clash has none (the user, 27 Dec 2026)
    supremacy = property(lambda s: b'Supremacy' in s.what.get(s.now, b''))      # there every fallen one leaves a crest: (place, team, when)
    def goals(s, w):
        """Rift: where the Spark lies, and the Rifts of team 0 and 1 (server/data/rift.json)."""
        if w not in s.rift:
            try:
                with open(os.path.join(R, 'server', 'data', 'rift.json')) as h: P = json.load(h)[w]['places']; s.rift[w] = [tuple(P['singularity.' + x]) for x in ('flag_object', 'flag_capture_zones[0]', 'flag_capture_zones[1]')]
            except (OSError, KeyError, ValueError): s.rift[w] = None
        return s.rift[w]
    def spark(s, n):
        """Rift, for copy n: (place, 'take' the Spark | 'run' with it into the Rift | 'with' the runner's way: friends and foes go to that Rift too), or None."""
        k = s.sparks.get(s.now); p = s.goals(s.sets[s.now][0]) if k and s.now in s.sets else None
        if not p: return None
        return (p[0], 'take') if k[0] == 'there' else (p[1 + k[2]], 'run' if s.seats.get(s.now, {}).get(k[1]) == n else 'with')
    def look(s):
        for f in squad.logs(s.copies):
            try:
                with open(f) as h: g = os.path.join(R, h.read().strip()[:-4] + '.server.log')
                first = g not in s.at      # what happened before we came is not ours
                with open(g, 'rb') as h: h.seek(s.at.get(g, 0)); t = h.read(); t = t[:t.rfind(b'\n') + 1]; s.at[g] = s.at.get(g, 0) + len(t)
            except OSError: continue
            if t: s.shown(g, t)
            if s.told and not first: s.told(g, t.decode('utf-8', 'replace'))
            for m in re.finditer(rb'GAME: ([A-Z][^,\n]+), teams:(?:[^\n]*, rounds of (\d+) s)?|GAME: a new round|GAME: phase 3 (\(PLAY\))', t):
                s.how[g] = (any(x in m[1] for x in (b'Elimination', b'Trials', b'Crimson Doubles')), 0) if m[1] else (s.how.get(g, (False, 0))[0], time.time()) if m[3] else (True, time.time())
                if m[1]: s.what[g] = m[1]; s.crests[:] = []; s.lasts[g] = int(m[2] or 120)
            for m in re.finditer(r'MATCH: .*world (\w+)|held for account (?!d1)(\w+)|(special|heavy) ammo (\d+) (is there|was taken|is coming)|GAME: [^,\n]+, teams: (\d+)|seat (\d+) (?:killed seat (\d+)|is held for account d1([0-9a-f]{6}))|GAME: zone (\d+)(?: place (\d+))? is (?:nobody|team (\d+))|zone (\d+) is gone|GAME: seat (\d+)(?:,| is in) team (\d+)|GAME: seat (\d+) (?:died by their own hand|was killed by somebody who has left)|GAME: (everybody back) to the start|GAME: the Spark is (there|lost|in the Rift|seat (\d+)\'s, to rift (\d))', t.decode('utf-8', 'replace')):
                if m[4] and m[3] == 'heavy' or m[1] or m[17]: s.big_[g] = s.stage(s.big_.get(g, (None, 0)), m[5])
                if m[1]: s.nth[g] += 1; s.sets[g] = (m[1], {}, {}); s.zones[g] = {}; s.team[g] = {}; s.sparks.pop(g, None)
                elif m[18]: s.sparks[g] = ('there', None, None) if m[18] == 'there' else ('held', int(m[19]), int(m[20])) if m[19] else None
                elif m[10]: s.zones.setdefault(g, {})[int(m[10])] = int(m[12]) if m[12] else None; s.spot[g, int(m[10])] = int(m[11]) if m[11] else None
                elif m[13]: s.zones.get(g, {}).pop(int(m[13]), None)
                elif m[14]: s.team.setdefault(g, {})[int(m[14])] = int(m[15])
                elif m[6]: s.mode[g] = int(m[6])
                elif m[9]: s.seats.setdefault(g, {})[int(m[7])] = s.whose(g, int(m[9], 16) + 1); s.now = g if f'd1{m[9]}00000001' in s.own else s.now
                elif m[8]: g == s.now and not first and s.fell and s.fell(*(s.seats.get(g, {}).get(int(m[i])) for i in (7, 8)))
                elif m[16]: g == s.now and not first and s.fell and s.fell(None, s.seats.get(g, {}).get(int(m[16])), True)
                elif g not in s.sets: continue
                elif m[17]: s.sets[g][1].clear(); s.sets[g][2].clear()      # a new round: the server takes all crates away, also the ones nobody opened
                elif m[2]: s.now = g if m[2] in s.own else s.now
                elif m[5] == 'was taken': s.sets[g][1].pop((m[3] == 'heavy', int(m[4])), None)
                else:
                    q = s.places(s.sets[g][0]).get(int(m[4]))
                    if q: s.sets[g][1 + (m[5] == 'is coming')][m[3] == 'heavy', int(m[4])] = tuple(q)
                    if m[5] == 'is there': s.sets[g][2].pop((m[3] == 'heavy', int(m[4])), None)
    told = None      # who else wants the log's new lines (lessons.py)
    def shown(s, g, t):
        """Under which name each copy came into the match. It is often not the one in who.json: the next match's search begins a second after the last one, before the game has taken the new name. Whether it is the one on people's screens has not been looked at yet."""
        for m in re.finditer(rb'introduces itself: [0-9a-f]*?01000000([0-9a-f]{2})0000d1[0-9a-f]*?4064757240((?:[0-9a-f]{2}){1,40}?)40(?:3[0-9]|6[1-6]){8}', t):
            s.names[s.whose(g, int(m[1], 16) + 1)] = bytes.fromhex(m[2].decode()).decode('latin-1')
    lift = None
    def good(s, n, who):
        """How good copy n plays in this match: as ever, but at least as good as a flawless card on the other side asks for (tools/bar.py)."""
        if s.lift is None: import bar; s.lift = bar.Lift(s.copies)
        s.lift.look(time.time(), s.match); return s.lift.good(s, n, who, s.plain(n, who))
    def plain(s, n, who):
        """How good copy n plays: as the name in who.json says. With D1_SEEN_NAME=1 as the name says under which it came into the match; off until a picture has shown that this is the one people see."""
        x = s.names.get(n); flat = lambda y: y.replace(' ', '_').lower()
        if os.environ.get('D1_SEEN_NAME') != '1' or not x or not x.isascii() or who and flat(who.get('name') or '') == flat(x): return squad.skill(who)      # the game writes a space as _
        return squad.skill(dict(name=x.replace('_', ' ')))
    def whose(s, g, n):
        """Which copy has this account. The one that holds the match signs in with the first account, whatever its number (d1000000..), so in its own log that is itself. Until 29 Dec 2026 a test player that held the match was in no team for itself, took its team's flags for the enemy's and stood on them for up to two minutes."""
        k = os.path.basename(g).split('-')[0]; k = k[3:] if k.startswith('far') else k      # far26-3: what the star's number 26 holds (crew.py Far)
        if n != 1: return n
        if k.isdigit() and (int(k) in s.copies or int(k) in numbering.PEOPLE): return int(k)
        own = os.environ.get('D1_PERSON', '1'); return int(own) if k.isdigit() and len(k) == 8 and own.isdigit() and int(own) in numbering.PEOPLE else n      # 20261231-060718: the game of the person at this PC. Until 1 Jan 2027 a person who held the match stayed number 1: nobody is at 127.0.0.1, so what they wear was never known, and on somebody else's PC their no was not looked at
    def holder(s):
        """The number of the person who holds the match, None: a test player does."""
        n = s.whose(s.now, 1) if s.now else 1; return None if n in s.copies else n
    @staticmethod
    def stage(was, word):
        """The heavy ammo: ('open' from the moment its marks show, 'taken' from the first crate opened, None: none there; how often it came)."""
        if word is None: return None, was[1]
        if word == 'was taken': return 'taken', was[1]
        return was if was[0] == 'open' or was[0] == 'taken' and word == 'is there' else ('open', was[1] + 1)
    @property
    def heavy(s): return s.big_.get(s.now, (None, 0))
    @property
    def alone(s): return s.mode.get(s.now, 0 if os.environ.get('LIST') == 'rumble' else 2) == 0
    def there(s): return s.sets[s.now][1] if s.now in s.sets else {}
    match = property(lambda s: (s.now, s.nth[s.now]))      # another one after every match, also on the same map
    def flags(s, n, team=None):
        """Control: the zones that are not copy n's team's: number -> place. team: what his own eyes say; it counts while the server's log has not told his seat or its team (until 0.1.24 his own flags were foreign to him then)."""
        z = s.zones.get(s.now); mine = next((s.team.get(s.now, {}).get(k) for k, c in s.seats.get(s.now, {}).items() if c == n), None)
        if not z: return {}
        mine = team if mine is None else mine
        w = s.sets[s.now][0]; p = s.places(w); at = lambda i: (s.dig.get(w, {}).get(i, []) + [None] * 9)[s.spot[s.now, i]] if s.spot.get((s.now, i)) is not None else p.get(i)
        return {i: tuple(at(i)) for i, o in z.items() if (o is None or o != mine) and at(i)}
    def overtime(s, now):
        """Elimination and Trials: (place of the zone in the middle, seconds until it comes; 0: it is there), or None."""
        if not s.rounds or s.now not in s.sets: return None
        w = s.sets[s.now][0]; s.places(w); t = s.tie.get(w)
        if not t: return None
        if t[0] in s.zones.get(s.now, {}): return t[1], 0
        return (t[1], max(.1, s.lasts.get(s.now, 120) - (now - s.round_at))) if s.round_at else None
    def probe(s, i): return s.spot.get((s.now, i)) is not None and s.zones.get(s.now, {}).get(i) is not None      # Salvage: the ring is taken, what stands there is their probe
    def soon(s): return s.sets[s.now][2] if s.now in s.sets else {}
QUICK = {1: (.95,), 2: (.75,), 3: (.40,), 4: (.30,), 5: (.22,)}      # seconds until somebody in plain view is noticed: up to 2 as before; a practised person needs .2 to .25. D1_NOTICE=0: as before (.58, .42, .30)
BEST = 4, .28, .36, .010, .9      # D1_BEST_AIM=1, off: a hand that hits as often as a very good person does (logs/you, 26 and 27 Dec 2026: 51 to 63 of 100 moments with a shot under 30 m), for skill 5, less of it from 4.5 on
HANDS = os.environ.get('D1_HANDS', '1')      # 0: off; t0, t1: a test, on one side only
class Player(threading.Thread):
    brainy = HANDS != '0'; brain = None; lives_ = 0; y_at = -9      # whom he sees he fights with hands.py, by way of brain.py; D1_HANDS=0: the old duel()
    alone = property(lambda s: s.crates.alone if s.crates else os.environ.get('LIST') == 'rumble')      # everybody against everybody
    body_at = body_seen = body_way = 0; sup = 0; thrown = 0; supers = None
    own = None; fell_at = 0      # what is remembered of this map (memory.py)
    crates = None; fetch = None; fetch_at = 0; no = {}; at_it = 0; flag = None; toward = None; match_ = None
    top = False      # this one is of skill 5: the hands of the last row itself (below it they are .7 of a level behind the head), the trigger waits until the gun is nearer, the head only from near. Eyes, reaction and turning are the same as before
    def __init__(s, n, g, sides, skill, end, fight, track):
        super().__init__(daemon=True); s.n, s.g, s.sides, s.end, s.fight, s.track = n, g, sides, end, fight, track; s.r = random.Random(n * 7919 + int(time.time())); s.legs = Legs(g, s.r); s.stood = None; s.legs.railing = s.bar; s.legs.low = s.knee_high; s.legs.roomy = s.roomy; s.legs.void = s.below; s.legs.wheel = wheel.Wheel(getattr(g, 'name', ''), lambda l: s.k.rays(l) if s.k else []); s.k = None; s.count = collections.Counter(); s.told = {}; s.anger = mood.Anger(); s.greeter = mood.Greeter(s.r); s.mad = None; s.alive = False; s.num = None; s.feet = (0, 0, 0); s.sits(squad.person(n), skill); s.reset(0)
    def sits(s, who, skill):
        """Who plays here, and all that comes from it: how good, how bold, with which guns."""
        s.who, s.skill, s.top = who, skill, skill >= 5; s.steady = None      # None: the game has not been told this hand
        aim = skill if s.top else max(1, skill - .7); s.near = .45 if s.top else .7; s.react, s.turn, s.err, s.slow = squad.level(squad.SKILLS, skill); s.react = s.react if os.environ.get('D1_NOTICE') == '0' else min(s.react, squad.level(QUICK, skill)[0]); s.hand = tuple(round(x, 4) for x in squad.level(squad.HANDS, aim)[:5]); s.headshots = squad.level(squad.HANDS, aim)[5]
        if skill >= 4.5 and os.environ.get('D1_BEST_AIM') != '0': f = (skill - 4.5) * 2; s.hand = tuple(round(a + (b - a) * f, 4) for a, b in zip(s.hand, BEST)); s.near = .7 - .25 * f
        s.guns = squad.armed(s.who); s.nerve = min(.9, max(.1, .45 + (s.who['nerve'] if s.who else 0))); s.usual = s.nerve; s.klass = squad.classes().get(s.who['sub'], 0) if s.who else 0
    slip = None      # where he gets out of a line of fire to, and until when. Not s.out: that is the way out of a dead end
    pulls = None; weak = -99; keep = 0; duel_at = 0      # keep: until when another gun than the main one stays up on purpose; duel_at: since when this one is being fought
    def does(s, what):
        """D1_KEEP_GUN: shoots with what is in the hands and has the right gun up before; D1_LATE_NADE: no grenade as the first thing, no loading while he may be back any moment. From skill 3.5 on, each off with 0."""
        return s.skill >= 3.5 and os.environ.get(what) != '0'
    @property
    def build(s): return f"{('titan', 'hunter', 'warlock')[(s.who or {}).get('cls') or 0]} | {s.guns[1].kind if len(s.guns) > 1 else '-'}"
    def ready(s):
        """The finger stays ready until the gun points there, and nobody stands waiting for a sight that does not come: from skill 3.5 on. D1_READY_FINGER=0: as before."""
        return s.skill >= 3.5 and os.environ.get('D1_READY_FINGER') != '0'
    def pulled(s, now, said, fire):
        """Has the trigger gone since the last look? The game counts it, and with that shot the gun's own pause begins. A pull was good for 0.3 s only; one that came to nothing cost a whole shot's time all the same."""
        n = said.split()[-1:]; n = int(n[0]) if n and n[0].isdigit() else None; was, s.pulls = s.pulls, n
        s.sheet and s.sheet.look(s, now, n, was); s.kept = ''
        if n is not None and was is not None and n > was and s.guns[s.gun].kind == 'sniper': s.edge = (s.edge[0], s.edge[1] + n - was) if s.edge and dist(s.edge[0], s.feet) < 3 else (s.feet, n - was)
        if n is None or was is None or n == was or not s.ready(): return fire
        s.shot_at = now
        if s.guns[s.gun].kind == 'sniper' and s.feet: s.burnt = tuple(s.feet), now + 10
        s.next = now - .033 + max(s.guns[s.gun].beat, s.slow * .8) * s.r.uniform(.9, 1.1); s.count['shots'] += 1; return False
    burnt = door = None; edge_at = -99; kept = doing = ''; loading = None; sup_at = shot_at = -99; may = staticmethod(lambda n: True); edge = None; held_from = held_last = 0; go_till = 0; sheet = None; threats = None; nook_at = -9; nook_to = None; out = None; words = None; will = None; near_at = 0      # words: what the team writes and reads (words.py); will: (order of a person, until)
    fresh = other = None; zoom = 100; scoped = held = 0; peer = 0; spy = 0
    def sight(s, d):
        """Is the gun's sight worth it from here? A sniper always, a shotgun and a rocket never, the others from their own distance on."""
        g = s.guns[s.gun]; return g.kind not in ('shotgun', 'rocket') and d > (3.5 if g.kind == 'sniper' else g.sights)
    def up_yet(s, now):
        """Has the sight been held long enough to be in front of the eye?"""
        if not s.held or now - s.held > .3: return False
        z = s.k.say('zoom'); s.zoom = int(z) if z.isdigit() else 100; s.grip(bool(s.steady), now); return s.zoom < (70 if s.guns[s.gun].kind == 'sniper' else 96) or now - s.scoped > (.5 if s.ready() else 1.3)      # as the game itself shows it; after a good second one shoots anyway
    def reset(s, now):
        if s.fresh: s.g = s.legs.g = s.fresh; s.fresh = None; s.legs.wheel.at = wheel.WHEELS.get(getattr(s.g, 'name', ''), ())                              # what has been learned since
        if s.other: s.sits(*s.other); s.other = None      # somebody else has sat down here
        s.beside = {}; s.trail = {}; s.eye = {}; s.face = 0; s.hp = 2.0; s.hurt = -99; s.mode = 'look'; s.legs.stop(); s.wait = 0; s.foe = None; s.lost = None; s.gun = 0; s.mags = None; s.busy = 0; s.next = 0; s.hide = None; s.hide_at = -99; s.side = 1; s.side_at = 0; s.ran = 0; s.pressed = -9; s.gaze = None; s.blip = None; s.behind = None; s.lead = None; s.risen = now; s.ahead = None; s.felt = 0; s.quest = None; s.quest_at = 0; s.quest_from = (0, 0, 0); s.glance = 0; s.tried = -9; s.been = collections.deque(maxlen=6); s.low = False; s.body = None; s.alarm = None; s.wince = 1; s.room = {}; s.post = (now, (0, 0, 0)); s.break_ = None; s.stuck = 0; s.line = s.out = None; s.line_end = 0; s.hop = now + s.r.uniform(1, 4); s.nade = now + s.r.uniform(2, 14); s.sup = 0; s.thrown = 0; s.fetch = None; s.at_it = 0; s.hid = 0; s.picked = -9
    def run(s):
        while time.time() < s.end:
            try:
                s.k = squad.Link(s.n); s.k.most = 700; s.k.say('hand ' + ' '.join(map(str, s.hand))); s.steady = False; s.through = 1
                while time.time() < s.end: t = time.time(); s.tick(t); time.sleep(max(.01, .066 - (time.time() - t)))
            except (AttributeError, TypeError, KeyError, NameError, ZeroDivisionError, UnboundLocalError, RuntimeError): traceback.print_exc(); s.count['errors'] += 1; time.sleep(.3)
            except (OSError, ValueError, IndexError) as e: print(f'player {s.n}: waiting for its game ({type(e).__name__})', flush=True); time.sleep(4)
    def speed(s, i):
        t = s.trail.get(i, ())
        if len(t) < 2 or t[-1][0] - t[0][0] < .05 or dist(t[0][1], t[-1][1]) > 5: return (0, 0, 0)
        return tuple((b - a) / (t[-1][0] - t[0][0]) for a, b in zip(t[0][1], t[-1][1]))
    def notice(s, now, feet, sight):
        """Of those in plain view, whom a person would have noticed: in front, or loud and close, or the one who is shooting; and only after a moment."""
        out = {}
        for k in list(s.eye):
            if k not in sight and now - s.eye[k][2] > 1.2: del s.eye[k]
        for k, p in sight.items():
            d = dist(feet, p); off = abs(wrap(math.atan2(p[1] - feet[1], p[0] - feet[0]) - s.face)); loud = d < 7 and math.dist(s.speed(k), (0, 0, 0)) > 4; hit = s.alarm and now - s.alarm[0] < 2.5 and abs(wrap(math.atan2(p[1] - feet[1], p[0] - feet[0]) - s.alarm[1])) < .8
            loud = loud or hit                                                              # a hit is remembered for longer than it takes to react: at 0.6 s the reaction began anew with every shot, and one died looking away
            if off > .75 and not loud and not (k in s.eye and s.eye[k][1] and off < 1.3): s.eye.pop(k, None); continue
            e = s.eye.setdefault(k, [now, False, now, s.react * math.exp(s.r.gauss(0, .3)) * (1 + .8 * min(off, 1.2) + d / 60)]); e[2] = now
            if hit: e[3] = min(e[3], s.alarm[2] - e[0] + s.react * s.wince * (.75 + .35 * min(off, 1.6)))          # the hit itself is the signal, counted from the first one
            if now - e[0] >= e[3]: e[1] = True; out[k] = p
        return out
    def radar(s, now, feet, foes):
        """What the radar shows: which of its slices is red, inner or outer ring, only for those who move (or shoot), looked at about once a second. Never the spot itself, nor the floor."""
        if now < s.glance: return
        s.glance = now + (s.r.uniform(.4, .75) if 'ready' in s.w else s.r.uniform(.6, 1.2)); s.blip = None; c = [(dist(feet, p), p) for i, p in foes.items() if dist(feet, p) < 34 and math.dist(s.speed(i), (0, 0, 0)) > 3.3]
        if not c: return
        d, p = min(c); a = math.floor((math.atan2(p[1] - feet[1], p[0] - feet[0])) / (math.pi / 6)) * math.pi / 6 + math.pi / 12 + s.r.gauss(0, .1); far = s.r.uniform(4, 11) if d < 13 else s.r.uniform(14, 28); s.blip = (now, step(feet, a, far), d < 13)
    def awaits(s, now):
        """Down where one comes back by oneself but can be helped up too (Skirmish, Doubles, Salvage): while a friend is on the way and near, no press for a new life, for three seconds more than it takes. The game brings one back after ten more in any case."""
        if s.alone or not s.crates or not s.crates.revives or s.crates.rounds or now - s.fell_at > wits.REVIVE + 3: return False
        h = s.sides[s.team].help.get(s.num); return bool(h) and h[0] != s.num and now - h[1] < 1.5 and h[2] < 20
    all_ = None      # (when, everybody alive as this copy was told of them): the recording reads it (lessons.py)
    def tick(s, now):
        age, all_ = s.k.eyes(); s.all_ = (now, all_) if age <= 700 else None; mine = next(((i, x) for i, x in all_.items() if x[1]), None)
        if age > 700 or not mine:
            if s.alive: s.try_ and medic.write(s, now, -1); s.alive = False; s.fell_at = now; s.anger.fell(now, s.feet); s.mode = 'down'; s.count['down'] += 1; s.alone or s.sides[s.team].fell(s.num, now, s.feet); s.alone or s.pals or medic.wiped(s, now, s.sides[s.team]); s.alone or s.words is None or s.words[s.team].say(s.n, 'down', now, where=s.spot(s.lost[1]) if s.lost and now - s.lost[0] < 4 else '')
            if age < 40000 and now - s.pressed > 1 and not s.awaits(now): s.pressed = now; s.k.say('tap X 6')
            time.sleep(.07 if s.fight and now - s.fell_at < 15 and s.resent(now) else .15); return
        helped = s.body is not None and s.body in all_ and now - s.body_seen < 2; s.count['helped up'] += helped; helped and s.try_ and medic.write(s, now, 1); s.body = None if helped else s.body
        s.num, (s.team, _, _, feet, hp) = mine; T = s.sides[s.num if s.alone else s.team]; medic.up(s, now, T)
        if not s.alive: s.alive = True; s.w = wits.on(s.team, None, s.skill, s.r) & ({'cover', 'spend', 'fist', 'lull', *wits.NEW} if s.alone else {*wits.NAMES, *wits.NEW}); s.post_ = None; s.anger.back(now); s.reset(now); s.count['lives'] += 1; T.begin(now, feet, s.crates); s.lane_for = 0; s.together(T) and T.mind.spawned(s.g, feet); s.own and s.own.life(now, s.team)
        s.feet = feet; s.own and s.own.step(now, feet, s.count['lives']); hit = hp < s.hp - .05; s.hurt = now if hit else s.hurt; s.hp = hp
        for i, x in all_.items(): s.trail.setdefault(i, collections.deque(maxlen=4)).append((now, x[3]))
        foes = {i: x[3] for i, x in all_.items() if i != s.num and (s.alone or x[0] != s.team)}; pals = {i: x[3] for i, x in all_.items() if i != s.num and i not in foes}; s.bars = {i: all_[i][4] for i in foes}; s.pals = pals; s.alone or s.missed(now, pals, T)
        if hit and foes:                                                                   # the mark on the screen shows from where, roughly: from whoever has a line to us, else from the nearest
            who = min(foes, key=lambda i: (not all_[i][2], dist(feet, foes[i]))); q = foes[who]; since = s.alarm[2] if s.alarm and now - s.alarm[0] < 1.5 else now
            s.alarm = (now, math.atan2(q[1] - feet[1], q[0] - feet[0]) + s.r.gauss(0, .22), since); s.wince = s.wince if since != now else math.exp(s.r.gauss(0, .25))
        for i in list(T.seen):
            if i not in foes or now - T.seen[i][0] > 12: T.seen.pop(i, None)
        if hp > 1.75: s.hide = None
        seen = s.notice(now, feet, {i: p for i, p in foes.items() if all_[i][2]}) if s.fight else {}
        for i, p in seen.items(): T.seen[i] = (now, p)
        if s.fight and not seen: s.radar(now, feet, foes)
        if HANDS in ('t0', 't1'): s.brainy = s.team == int(HANDS[1])
        if s.brainy and s.fight and s.brain is None: import brain; s.brain = brain.Brain(s)
        thinks = s.brain if s.brainy and s.fight else None
        if thinks and s.lives_ != s.count['lives']: s.lives_ = s.count['lives']; thinks.reset(now)
        s.mad = s.anger.target(now, all_); s.nerve = s.usual if s.mad is None else .95; s.grip(s.mad in seen, now)
        floor = abs(s.speed(s.num)[2]) < 3.4 and s.k.rays([(up(feet, .4), up(feet, -.5))]) == [True]
        if abs(feet[2] - s.level_at[1]) > .06: s.level_at = (now, feet[2])
        floor = floor or now - s.level_at[0] > .5      # on the lip of a ledge there is air below one's middle: who does not fall, stands
        s.stood = (now, tuple(feet) if floor or not s.stood else s.stood[1], floor); hi = s.greet(now, feet, all_, seen) if s.fight and floor and not s.legs.leap else None
        aim, h, jump, run, fire, press = None, None, 0, False, False, []
        if hi:                                                                            # somebody waves: stand still, look there, wave back
            s.mode = 'wave'; aim = up(all_[hi[0]][3], HEAD) if hi[1] == 'wait' else None; hi[1] == 'now' and press.append('Up')
        elif thinks: aim, h, jump, run, fire, press = thinks.decide(now, feet, all_, seen, foes, pals, T, floor)
        elif seen:
            s.mode = 'fight'; aim, h, fire = s.duel(now, feet, seen, floor, press)
            if s.dodger(): h, jump = s.evade(now, feet, h, jump, floor)
            if now > s.hop and not s.dodge:                                                                 # a jump now and then, only where one lands on floor again
                s.hop = now + s.r.uniform(2.2, 6)
                if floor and h is not None and s.lost and dist(feet, s.lost[1]) < 17 and s.free(now, feet, h, 1.5) and s.free(now, step(feet, h, 1.5), h, 2.0) and s.ring(feet): jump = 5; s.count['jumps in a fight'] += 1
        elif s.fight and s.hp < (1.6 if s.mad is None else .7) and not ('brave' in s.w and T.down and medic.rather(s, now, feet, T, pals)) and (s.hurt > now - 9 or s.hp < 1.0 or s.mode == 'hide') and not s.stands(now, feet) and not s.needed(now, feet) and (s.hide is not None or s.cover_now(now, feet)): s.mode = 'hide'; h, jump, run = (None, 0, False) if s.tucked(now, feet) else s.travel(now, feet, s.hide, floor); aim = behind.looks(s, now, feet) if h is None else None; s.load(now, press)
        else: aim, h, jump, run = s.search(now, feet, T, pals, floor, press)
        if s.fight and not thinks and not seen and s.alarm and s.react * .8 < now - s.alarm[2] and now - s.alarm[0] < 2.2 and not s.legs.leap and not (s.mode == 'hide' and (h is not None or s.hid)):          # shot by somebody not found yet: turn to where it came from, and not stand still meanwhile
            aim = up(step(feet, s.alarm[1], 14), 1.3); run = False; s.count['turned to the shots'] += 1; s.mode = 'shot'
            if h is None: h = s.aside(now, feet, s.alarm[1])
        if T.down and 'medic' in s.w and s.mode in ('fight', 'hide', 'shot', 'wave'): medic.note(s, now, T, s.mode)
        s.act(now, feet, all_, aim, h, jump, run, fire, press, floor)
        if s.words is not None: s.talk(now, feet, all_, seen, pals, T)
        if s.track: s.track.write(f"{now:.2f} {s.n} {s.mode} {feet[0]:.1f} {feet[1]:.1f} {feet[2]:.1f} {int(s.g.near(feet, 1) is not None)} {int(floor)} {hp:.2f} {len(seen)} {'%.2f' % h if h is not None else '-'} {s.count['shots']} {s.guns[s.gun].name.replace(' ', '_') if getattr(s, 'guns', None) else '-'}\n")
    def resent(s, now):
        """Dead: what do they do with the body?"""
        g = s.k.signs(); was = s.anger.at; i = s.anger.watch(now, {i: x[1:] for i, x in g.items()}, [i for i, x in g.items() if i != s.num and (s.alone or x[0] != s.team)])
        if i is not None and i != was: s.count['angry'] += 1; print(f'player {s.n}: angry at {i}, who {s.anger.why}', flush=True)
        return bool(g)
    def scoped_hand(s, now):
        """The hand's shake is an angle, and it stayed the same through a scope: at 25 m a top bot was .35 m off with a sniper, 28 % of its shots hit anything. On a screen that shows a seventh of the view the same hand moves the gun much less. Not in full, a person cannot use all of it: down to .45. Each keeps their own hand."""
        return max(.45, math.sqrt(s.zoom / 100)) if s.does('D1_SCOPE') and s.held and now - s.held < .3 and 0 < s.zoom < 96 else 1
    def grip(s, on, now=0):
        """Angry, and that one is in sight: a steadier hand. And through a scope the shake counts for less."""
        z = round(s.scoped_hand(now), 2)
        if (on, z) != (s.steady, s.through): s.steady = on; s.through = z; v = list(s.hand); v[3] = round(v[3] * (s.anger.AIM if on else 1) * z, 5); s.k.say('hand ' + ' '.join(map(str, v)))
    def greet(s, now, feet, all_, seen):
        """People who wave get an answer; about heavy ammo it is a promise, for his side and for the one who waved."""
        ours = {x.num for x in s.crew or () if x.alive} | {s.num}; folk = {i: d[1] for i, d in s.k.does.items() if i not in ours and i in all_}; G = s.greeter
        if G.to and G.to[0] not in all_: G.to = None
        if not G.to and not G.seen and all(e < 0 for e in folk.values()): return None
        def sees(i):
            p = all_[i][3]; d = dist(p, feet)
            if d > G.FAR or d > 5 and abs(wrap(math.atan2(p[1] - feet[1], p[0] - feet[0]) - s.face)) > G.SIDE: return False
            return all_[i][2] or not s.alone and all_[i][0] == s.team and s.k.rays([(up(feet, EYE), up(p, HEAD))]) == [False]      # the game's own look is only asked for enemies
        c = s.crates; hv = c.heavy if c else (None, 0); me = s.side_of(s.num, s.team); w = G.look(now, folk, sees, s.hurt, seen, hv[0] == 'open', bool(c) and c.pact.holds(me, now, hv))
        if w and w[1] == 'now':
            s.count['waved back'] += 1
            if c and G.to[4]: c.pact.agree(now, hv, me, s.side_of(w[0], all_[w[0]][0])); s.count['no heavy'] += 1; print(f'player {s.n}: waved back at {w[0]}, no heavy ammo for {sorted(c.pact.sides)}', flush=True)
        return w
    def side_of(s, i, team): return i if s.alone else team
    def truce(s, now): return s.crates.pact.holds(s.side_of(s.num, s.team), now, s.crates.heavy)
    def travel(s, now, feet, cell, floor):
        """The way to a cell, and never standing about on it: 1.2 s in one place, and he breaks out."""
        if math.dist(s.post[1], feet) > 1.3 or now - s.asked_ > .5: s.post = (now, feet); s.stuck = max(0, s.stuck - (now - s.asked_ < .5))
        if now - s.asked_ > .5 or dist(s.camp_at[1], feet) > 3 or cell is None or dist(s.g.cells[cell].p, feet) < 3.5: s.camp_at = (now, feet); s.ways_tried = []
        s.asked_ = now
        if now - s.camp_at[0] > 4 and floor and not s.legs.leap and (not s.line or now > s.line_end):       # always moving, never getting anywhere
            s.look_over(feet); w = s.open_way(feet, s.g.cells[cell].p); s.camp_at = (now - 1.5, s.camp_at[1])
            if w: s.legs.stop(); s.break_ = s.out = s.quest = None; s.line = w; s.line_end = now + .8 + .3 * len(w); s.post = (now, feet); s.count['took the open way'] += 1
        if s.line:                                                                         # a way just felt, from point to point
            while s.line and math.dist(s.line[0][:2], feet[:2]) < .75: s.line.pop(0)
            if now - s.post[0] > .9 and floor: s.line = []; s.camp_at = (min(s.camp_at[0], now - 4), s.camp_at[1])          # ran against something: another direction
            if s.line and now < s.line_end: h = math.atan2(s.line[0][1] - feet[1], s.line[0][0] - feet[0]); return h, 5 if s.line[0][2] - feet[2] > .4 and floor and now - s.pressed > .8 else 0, False
            s.line = None; s.legs.stop(); s.post = (now, feet)
        if s.break_:
            h, end, hop = s.break_
            if now < end and (not floor or s.free(now, feet, h, felt=True)): s.break_[2] = 0; return h, hop, False
            s.break_ = None; s.legs.stop()
        if s.out:                                                                          # feeling for a way out, a bit each time
            if not s.out.over and not s.out.work(s.k, .06, 420): return s.pace(now, feet, floor), 0, False
            w, s.out = s.out.way, None; s.post = (now, feet)
            if w and len(w) > 1: n = min(range(min(4, len(w))), key=lambda i: math.dist(w[i][:2], feet[:2])); s.line = [tuple(x) for x in (w[n:] if n or math.dist(w[0][:2], feet[:2]) > .8 else w[1:])]; s.line_end = now + 1.5 + .45 * len(w); s.count['felt a way out'] += 1; return None, 0, False
            s.g.failed.clear(); s.quest = None
        if now - s.post[0] > 1.0 + .8 * (s.quest is not None and not s.quest.over) and floor and not s.legs.leap:
            s.stuck += 1; s.post = (now, feet); s.count['broke out'] += 1; s.legs.stop()
            if s.stuck % 2 == 0 and cell is not None: s.out = Search(s.g, feet, cell); return s.pace(now, feet, floor), 0, False
            c = [i * math.pi / 8 for i in range(16)]; s.r.shuffle(c); c = [w for w in c if s.free(now, feet, w, 1.5, True)]; c = [w for w in c if s.free(now, step(feet, w, 1.5), w, 1.5, True)] or c
            if c: goal = s.g.cells[cell].p if cell is not None else feet; w = min(c, key=lambda w: abs(wrap(w - math.atan2(goal[1] - feet[1], goal[0] - feet[0]))) + s.r.uniform(0, 1.2)); s.break_ = [w, now + s.r.uniform(.5, .9), 0]; return w, 0, False
        return s.onward(now, feet, cell, floor)
    looked_down = -9; level_at = (1e18, 0); asked_ = -9; camp_at = (-9, (0, 0, 0)); ways_tried = ()
    def look_over(s, feet):
        """Hold the map against what is there: known steps round here that go through a wall are struck off, or the next way leads straight back into it."""
        C = s.g.cells; E = [(i, j) for i in s.g.good if dist(C[i].p, feet) < 4 for j in C[i].out if j in C and s.g.failed[i, j] < 2][:220]
        t = s.k.rays([(up(C[i].p, z), up(C[j].p, z)) for i, j in E for z in (1.1, .7)])
        if len(t) == 2 * len(E):
            for n, e in enumerate(E):
                if t[2 * n] and t[2 * n + 1]: s.g.failed[e] += 2; s.count['walls learned'] += 1
    def open_way(s, feet, goal):
        """Look round in 24 directions, up to 6 m far: the one that stays open longest (floor below, no wall, no kill zone), rather towards the goal, and not one tried before."""
        N, M = 24, 5; l = []; P = []
        for i in range(N):
            w = 2 * math.pi * i / N; P.append([step(feet, w, 1.2 * (m + 1)) for m in range(M)]); a = feet
            for q in P[-1]: l += [(up(a, 1.1), up(q, 1.1)), (up(a, .6), up(q, .6)), (up(q, .9), up(q, -1.3))]; a = q
        t = s.k.rays(l); best = None; g = math.atan2(goal[1] - feet[1], goal[0] - feet[0])
        if len(t) != len(l): return None
        for i in range(N):
            w = 2 * math.pi * i / N; n = 0
            while n < M and not t[k := 3 * M * i + 3 * n] and not t[k + 1] and t[k + 2] and not s.g.deadly(P[i][n]): n += 1
            v = n - .25 * abs(wrap(w - g)) - 2.5 * sum(abs(wrap(w - x)) < .4 and dist(feet, y) < 1.5 for x, y in s.ways_tried)
            if n > 1 and (best is None or v > best[0]): best = v, w, P[i][:n]
        if best: s.ways_tried.append((best[1], feet)); return list(best[2])
    def pace(s, now, feet, floor):
        """A few steps to and fro while thinking: nobody stands there like a post."""
        if s.steps is None or now > s.steps[1] or not s.free(now, feet, s.steps[0], 1.5, True): c = [w for w in (s.r.uniform(-math.pi, math.pi) for _ in range(5)) if s.free(now, feet, w, 1.5, True)]; s.steps = (c[0], now + s.r.uniform(.4, .8)) if c else None
        if s.steps: s.break_ = None; s.pacing = now
        return s.steps[0] if s.steps else None
    steps = None; pacing = -9
    roam = None      # roam: he finds his own way where none is known (afoot.py)
    def onward(s, now, feet, cell, floor):
        if s.roam and (w := afoot.on(s, now, feet, cell, floor, Search)): return w
        if not s.legs.leap and not s.g.firm(feet, .75) and (floor or s.lead):               # not on walked ground (a respawn, a bad landing), even if some is near: feel the way to it
            s.legs.stop(); s.count['lost'] += 1
            if now - s.risen < 3 and floor and s.quest is None:                             # just come back: one looks into the map then, so first straight on (the user's idea), as long as there is floor
                if s.ahead is None: m = s.k.say('me').split(); s.ahead = float(m[3]) if len(m) > 5 else 9
                if s.ahead < 9:
                    a, b = step(feet, s.ahead, 1.0), step(feet, s.ahead, 2.0); t = s.k.rays([(up(feet, 1.1), up(b, 1.1)), (up(a, .9), up(a, -1.0)), (up(b, .9), up(b, -1.4))])
                    if t == [False, True, True] and not s.g.deadly(b): s.count['straight on'] += 1; s.lead = [None, now, s.ahead]; return s.ahead, 0, False
                    s.ahead = 9; s.lead = None
            if floor and now - s.looked_down > 1.5 and not any(abs(s.g.cells[j].p[2] - feet[2]) < 3 and dist(s.g.cells[j].p, feet) < 10 for j in s.g.good):      # nothing known at this height: first a look down
                s.looked_down = now; w = s.drop_in(feet)
                if w: s.lead = None; s.line = w; s.line_end = now + 4; s.post = (now, feet); s.count['dropped in'] += 1; return math.atan2(w[0][1] - feet[1], w[0][0] - feet[0]), 0, False
            if s.quest is None or s.quest.over and s.quest.way is None and now - s.quest_at > 8 or s.quest.over and dist(s.quest_from, feet) > 6: s.quest, s.quest_at, s.quest_from = Search(s.g, feet), now, feet; s.count['searches'] += 1
            if not s.quest.over:
                if not s.quest.work(s.k, .12): return None, 0, False
                s.count['way found' if s.quest.way else 'no way found'] += 1; print(f'player {s.n}: from {tuple(round(x, 1) for x in feet)}', f'a way of {len(s.quest.way)} steps' if s.quest.way else f'no way, {s.quest.n} places felt', flush=True)
            if s.quest.way is None:
                if floor and now - s.looked_down > 1.5:
                    s.looked_down = now; w = s.drop_in(feet)
                    if w: s.lead = None; s.line = w; s.line_end = now + 4; s.post = (now, feet); s.count['dropped in'] += 1; return math.atan2(w[0][1] - feet[1], w[0][0] - feet[0]), 0, False
                return afoot.on(s, now, feet, cell, floor, Search) or (None, 0, False)
        s.lead = None
        if not s.legs.go(now, feet, cell, s.shun(now, feet)) and cell is not None and not s.legs.leap and floor:          # known ground, but no way on from it (the steps out failed before, or one can only drop in here): feel for one
            if s.quest is None or s.quest.over and now - s.quest_at > 3: s.quest, s.quest_at, s.quest_from = Search(s.g, feet, cell), now, feet; s.count['searches from known ground'] += 1
            if not s.quest.over and not s.quest.work(s.k, .06, 420): return s.pace(now, feet, floor), 0, False
            if s.quest.over and s.quest.way is None: s.g.failed.clear(); s.count['bans lifted'] += 1
            if not s.legs.go(now, feet, cell, s.shun(now, feet)) and s.quest.over and s.g.near(feet) not in s.g.good and (w := afoot.on(s, now, feet, cell, floor, Search)): return w
        return s.legs.steer(now, feet, floor)
    def knee_high(s, feet, h):
        """Blocked at the shin or the knee, free from the chest up."""
        q = step(feet, h, 1.3); t = s.k.rays([(up(feet, z), up(q, z)) for z in (.35, .7, 1.5, 2.0)]) if s.k else (); return len(t) == 4 and bool(t[0] or t[1]) and not t[2] and not t[3]
    def roomy(s, feet, l, k_=0):
        """Which of these directions has room for a body: middle and both shoulders, at hip and breast, and at the knee (there along the slope k_, so that stairs are no kerb)."""
        R = []
        for h in l:
            c, d = math.cos(h), math.sin(h)
            for k in (-.35, 0, .35):
                for z, e in ((.45, .75 * k_), (.8, 0), (1.3, 0)): a = (feet[0] - d * k, feet[1] + c * k, feet[2] + z); R.append((a, (a[0] + .75 * c, a[1] + .75 * d, a[2] + e)))
        t = s.k.rays(R); return [not any(t[9 * i:9 * i + 9]) for i in range(len(l))] if len(t) == len(R) else [False] * len(l)
    def below(s, feet, q):
        a = s.k.rays([(up(feet, .7), up(q, .7)), (up(q, .7), up(q, -2.6))]); return len(a) == 2 and not a[0] and not a[1]
    def bar(s, feet, q):
        """What stands between here and a landing, at the height of the one who jumps: half the drops of Asylum have a railing before them."""
        Z = (.35, .6, .9, 1.2, 1.5, 1.8, 2.2, 2.7, 3.2); h = max(feet[2], q[2]); t = s.k.rays([((feet[0], feet[1], h + z), (q[0], q[1], h + z)) for z in Z])
        if len(t) != len(Z) or not any(t): return 0
        top = max(i for i, x in enumerate(t) if x)
        for i in range(len(Z) - 3):                                                          # the lowest gap one fits through
            if t[i] and not any(t[i + 1:i + 4]): return Z[i] + .35 + h - feet[2]
        return None if top > 4 else 1.7
    def drop_in(s, feet):
        """No way on foot (some maps start a round on a ledge outside): known ground up to 16 m below and 14 m away, nothing in the way over the edge nor down to it."""
        C = s.g.cells; l = sorted((dist(C[j].p[:2], feet[:2]), j) for j in s.g.good if 1.2 < feet[2] - C[j].p[2] < 16 and 1 < dist(C[j].p[:2], feet[:2]) < 14)[::3][:40]
        t = s.k.rays([x for _, j in l for q in [(*C[j].p[:2], feet[2])] for x in ((up(feet, 1.1), up(q, 1.1)), (up(feet, .5), up(q, .5)), (up(q, 1.1), up(C[j].p, .5)))])
        if len(t) != 3 * len(l): return None
        for i, (_, j) in enumerate(l):
            if not any(t[3 * i:3 * i + 3]) and len(C[j].out) > 2: return [(*C[j].p[:2], feet[2])]
        home = min((C[j].p for j in s.g.good), key=lambda p: dist(p[:2], feet[:2]), default=None)          # nothing known below: any solid ground there, if it brings one well nearer to the known
        if home is None or dist(home[:2], feet[:2]) > 45: return None
        P = [step(feet, math.pi * i / 12, r) for i in range(24) for r in (3, 4.5, 6, 7.5)]; P = [q for q in P if dist(q[:2], home[:2]) < dist(feet[:2], home[:2]) - 2 and not any(s.g.deadly((q[0], q[1], q[2] - z)) for z in (0, 5, 10, 15))]
        t = s.k.rays([x for q in P for x in ((up(feet, 1.1), up(q, 1.1)), (up(feet, .5), up(q, .5)), (up(q, 1.1), up(q, -2)), (up(q, 1.1), up(q, -16)))])
        ok = [q for i, q in enumerate(P) if t[4 * i:4 * i + 4] == [False, False, False, True]] if len(t) == 4 * len(P) else []
        if ok: q = min(ok, key=lambda q: dist(q[:2], home[:2]) + .5 * dist(q[:2], feet[:2])); return [(q[0], q[1], feet[2])]
    def feel(s, now, feet, floor):
        """Set down where nobody has walked (a respawn): carefully to the nearest known ground, every step with a floor under it, no wall before it and no kill zone round it."""
        if not floor: return s.lead and s.lead[2], 0, False
        if s.lead is None or s.lead[0] is None or now - s.lead[1] > 6:
            if s.lead: s.count['another way out'] += 1
            c = sorted((j for j in s.g.good if abs(s.g.cells[j].p[2] - feet[2]) < 9), key=lambda j: dist(s.g.cells[j].p, feet)); s.lead = [s.r.choice(c[:1] if s.lead is None else c[:60:6]) if c else None, now, None]
        if s.lead[0] is None: return None, 0, False
        if now - s.felt < .2: return s.lead[2], 0, False
        s.felt = now; q = s.g.cells[s.lead[0]].p; w = math.atan2(q[1] - feet[1], q[0] - feet[0]); A = [0, .4, -.4, .8, -.8, 1.2, -1.2, 1.7, -1.7, 2.3, -2.3]; l = []
        for a in A:
            n, f = step(feet, w + a, .9), step(feet, w + a, 1.8); l += [(up(feet, 1.1), up(f, 1.1)), (up(feet, .6), up(f, .6)), (up(n, .9), up(n, -.9)), (up(f, .9), up(f, -1.3))]
        t = s.k.rays(l); o = [(abs(a) + (0 if s.lead[2] is None else .5 * abs(wrap(w + a - s.lead[2]))), w + a, t[4 * i + 1]) for i, a in enumerate(A) if len(t) == len(l) and not t[4 * i] and t[4 * i + 2] and t[4 * i + 3] and not s.g.deadly(step(feet, w + a, 1.8))]
        if not o: s.lead[2] = None; s.lead[1] -= 1; return None, 0, False
        _, s.lead[2], low = min(o); return s.lead[2], 5 if low and now - s.pressed > 1 else 0, False
    def load(s, now, press):
        a = s.k.ammo
        if s.does('D1_LATE_NADE') and a and a[s.gun][1] and a[s.gun][0] > a[s.gun][1] * .34 and any(now - u < 3 and dist(q, s.feet) < 25 for u, q in s.known()): return      # he may be back any moment
        if a and now > s.busy and a[s.gun][1] and a[s.gun][0] < a[s.gun][1] * (.75 if 'lull' not in s.w or not any(now - u < 4 and dist(q, s.feet) < 15 for u, q in s.known()) else .34) and (s.gun == 0 or a[s.gun][2]): press.append('X'); s.busy = now + s.guns[s.gun].load
    def swap(s, now, i, press):
        if s.gun != i and now > s.busy: s.y_at = now; press.append('HEAVY' if i == 2 else 'Y'); s.gun = i; s.busy = now + s.guns[i].swap; s.mags = None
    def stands(s, now, feet):
        """Hit once by somebody not found yet, and good for another hit: turn round and answer, not run for cover with the back to him, unless the cover is a step or two away. Two and a half seconds; then he does look for cover."""
        return s.does('D1_STAND') and s.hp > .95 and bool(s.alarm) and now - s.alarm[2] < 2.5 and not s.hid and (s.hide is None or dist(s.g.cells[s.hide].p, feet) > 3.5)
    def fits(s, i, d):
        """Can gun i be used at this distance, as it is?"""
        a = s.k.ammo; g = s.guns[i]; return bool(a and a[i][0]) and d < min(g.far * .95, 7 if g.kind == 'shotgun' else 99) and not (g.kind == 'sniper' and d < (12 if s.does('D1_FIT') else 9))
    def stays(s, now, i, d, foe):
        """Somebody is in sight and gun i would suit better. A practised person shoots with what is in their hands: a change takes .65 s and more, in the enemy's face. Of the time lost before the first shot of a fight (skill 5, 30 Dec 2026) more than half went into it."""
        if not s.does('D1_KEEP_GUN') or not s.fits(s.gun, d): return False
        return not (s.guns[i].kind == 'shotgun' and d < 5 and foe > 1.2 and s.fits(i, d))      # only the shotgun for the room is worth it, for somebody still whole
    through = 1; dodge = None; dodge_next = 0      # dodge: (since when, which way, presses so far)
    def dodger(s): return s.does('D1_DODGE') and bool(s.who) and s.who.get('cls') == 0 and str((s.who.get('gear') or {}).get('3')) == '3886'      # a Titan in Twilight Garrison, nobody else
    def evade(s, now, feet, h, jump, floor):
        """Hit in a fight: up, and the dodge in the air to a side with floor under it. It is the game's own move: crouch twice in the air. -> way, jump"""
        if s.dodge:
            t, w, n = s.dodge
            if now - t > .9 or s.legs.leap: s.dodge = None; return h, jump
            if n < 2 and now - t >= (.3, .42)[n]: s.k.say('tap B 2'); s.dodge = t, w, n + 1
            return w, 0
        if now < s.dodge_next or now - s.hurt > .3 or not s.lost or not floor or s.legs.leap: return h, jump
        b = math.atan2(s.lost[1][1] - feet[1], s.lost[1][0] - feet[0]); l = [b + 1.57, b - 1.57]; s.r.shuffle(l); w = next((x for x in l if s.free(now, feet, x, 4) and s.free(now, step(feet, x, 3), x, 2)), None)
        s.dodge_next = now + (s.r.uniform(2.5, 6) if w is not None else .5)
        if w is None: return h, jump
        s.dodge = now, w, 0; s.count['dodges in the air'] += 1; return w, 4
    def arms(s, i, now, seen=True):
        """What he carries, as far as one can know it (threat.py): from skill 3.5 on, D1_REACT=0 off."""
        return s.threats.of(i, now, seen) if s.threats and i is not None and s.has('D1_REACT', now) else threat.Arms()
    def loose(s, now):
        """Longer and longer on him without a shot: a person pulls the trigger then, on target or not. From .35 s on up to two and a half times as far beside him; those shots miss more."""
        return 1 + min(1.5, max(0, now - max(s.duel_at, s.busy, s.shot_at) - .35 - s.late()) * 2) if s.mode == 'fight' and s.has('D1_SHOOT', now) and s.shot_at < s.duel_at and s.lost and dist(s.feet, s.lost[1]) < SHOOT else 1
    def twice(s, feet):
        """Two shots with the sniper from here? Whoever stays gets the answer (13 Devils: at most two from one edge, then the scope comes down)."""
        return bool(s.edge) and s.edge[1] >= 2 and dist(s.edge[0], feet) < 3
    def waits(s, now, fewer):
        """Being fewer one lets them come, but not for ever: after a while one goes for them, whatever the numbers are."""
        if not fewer or now < s.go_till: return False
        if now - s.held_last > 5: s.held_from = now
        s.held_last = now
        if now - s.held_from > (wits.WAIT if s.pals else wits.ALONE): s.go_till = now + wits.GO; s.count['waited long enough'] += 1; return False
        return True
    def needed(s, now, feet):
        """In cover, hurt, but good for a hit or two, and a friend near by is shooting at somebody who is nearly down: out and with him."""
        if 'cover' not in s.w or s.alone or s.hp < .8 or now - s.hurt < 1: return False
        r = any(now - t < 1.5 and 0 < s.bars.get(i, 2) < 1 and dist(p, feet) < 30 and any(dist(q, p) < 25 for q in s.pals.values()) for i, (t, p) in list(s.sides[s.team].seen.items())); s.count['out to a friend who is winning'] += r; return r
    def shelter(s, now, feet, foe):
        """A place near by that he cannot see; looked for every 1.5 s at most."""
        if now - s.nook_at > 1.5: s.nook_at = now; s.nook_to = s.nook(feet, foe)
        return s.nook_to
    dice = None
    def has(s, what, now):
        """Plain common sense, for a middling player as well: from skill 3.5 always, from 2.5 now and then (four times in ten, up to nine), thought of anew every six seconds; below that not. Never better hands. D1_SENSE=0: from 3.5 only. (9 of the 11 bots that fell to the person's sniper on 30 Dec 2026 were under 3.5.)"""
        if s.skill >= 3.5: return s.does(what)
        if s.skill < 2.5 or os.environ.get(what) == '0' or os.environ.get('D1_SENSE') == '0': return False
        s.dice = s.dice or {}; e = s.dice.get(what)
        if not e or now > e[0] or now < e[0] - 7: e = s.dice[what] = now + 6, s.r.random() < .4 + .5 * (s.skill - 2.5)
        return e[1]
    def late(s):
        """And later than a good one: half a second at 2.5, nothing from 3.5 on."""
        return max(0, .5 * (3.5 - s.skill))
    def lane_known(s, now):
        """Has a sniper been seen by us in the last nine seconds? D1_LANE_SENSE: five of those eleven fell to somebody who still stood where he had been seen 2 to 7 s before."""
        if not s.has('D1_LANE_SENSE', now) or not s.threats or s.num is None: return False
        return any(now - t < 9 and s.threats.of(i, now, False).lane for i, (t, p) in list(s.sides[s.num if s.alone else s.team].seen.items()))
    def shun(s, now, feet):
        """And the edge where he has just been hit or has shot from with a sniper: out at another one, if there is one (D1_OTHER_EDGE; a good player on film: 6 of 7 times)."""
        w = s.shun_(now, feet)
        if not s.burnt or now > s.burnt[1] or not s.does('D1_OTHER_EDGE'): return w
        q = s.burnt[0]; return lambda p: (w(p) if w else 0) + (6 if dist(p, q) < 2.5 else 0)
    def holds_door(s, now, feet, last, press):
        """He went out of sight somewhere ahead, and I have a sniper: the scope on that opening, three seconds at most (the film: 5 of 7 times the scope was there 1 to 3 s before anybody came). Only from an edge, with cover within four metres that he cannot see, and not once he has hit me: nobody stands in the open in somebody's lane."""
        t, p = last; d = dist(p, feet); a = s.k.ammo
        if not s.does('D1_HOLD_DOOR') or len(s.guns) < 2 or s.guns[1].kind != 'sniper' or not a or not a[1][0] or not 12 < d < 60 or now - t > 4 or s.hp < .9 or now - s.hurt < 3: return False
        if s.door and dist(s.door[0], p) < 4 and now - s.door[1] < 9:
            if now - s.door[1] > DOOR: return False      # long enough: another way
        else:
            q = s.shelter(now, feet, p)
            if q is None or dist(s.g.cells[q].p, feet) > 4: return False
            s.door = p, now; s.count['scope on the opening'] += 1
        if not s.watches(now, feet, p): return False
        s.swap(now, 1, press); s.keep = max(s.keep, now + 1); return True
    def shun_(s, now, feet):
        """What a way is to keep off: what he remembers of this map, and the lane of somebody with a sniper."""
        go = now < s.go_till; know = s.has('D1_REACT', now) or s.has('D1_LANE_SENSE', now); m = s.own and s.own.way; T = s.sides[s.num if s.alone else s.team].seen if (know or go) and s.threats and s.num is not None else {}; t, i, p = max(((t, i, p) for i, (t, p) in list(T.items())), default=(0, None, None))      # a copy: the others write into it meanwhile
        return threat.off_lane(p, feet, m) if i is not None and now - t < 9 and dist(p, feet) > threat.LANE and (go or know and s.threats.of(i, now, False).lane) else m      # go: he has waited long enough, now round another way than straight at them
    def lane_gun(s): return s.does('D1_FIT') and len(s.guns) > 1 and s.guns[1].kind == 'sniper' and s.hp > .9
    line_ = 0, False
    def watches(s, now, feet, p):
        """Is there a free line from here to where he went? Asked twice a second."""
        if now - s.line_[0] > .5: s.line_ = now, s.k.rays([(up(feet, EYE), up(p, HEAD))]) == [False]
        return s.line_[1]
    def lost_to(s, i, now): return s.bars.get(i, 2) < .7      # he is nearly down: then one does go after him
    def before(s, now, press):
        """Nobody in sight: the right gun up before the corner. The shotgun when red is close, else the main one."""
        if not s.does('D1_KEEP_GUN') or s.gun == 2 or len(s.guns) < 2 or now < s.busy: return
        if s.guns[1].kind == 'shotgun' and s.blip and s.blip[2] and now - s.blip[0] < 1 and s.k.ammo and s.k.ammo[1][0]: s.swap(now, 1, press); s.keep = now + 2.5
        elif s.gun == 1 and now > s.keep and (not s.lost or now - s.lost[0] > 1.5): s.swap(now, 0, press)
    def big(s):
        """Rounds of heavy ammo left, in the gun and beside it."""
        a = s.k.ammo; return a[2][0] + a[2][2] if a and len(s.guns) > 2 else 0
    def handy(s, i, d):
        """Loaded, and good for a shot at this distance as it is? A shotgun to its 6.5 m, a sniper from its 9 or 12 on, a rocket not at one's own feet."""
        return s.fits(i, d) and not (s.guns[i].kind == 'rocket' and d < 7.5)
    def ready_now(s, now, d, had, press):
        """One rule over all the others, D1_SHOOT=0 off (the user's matches of 30 Dec 2026: a bot of skill 5 stood 1.9 s in a fight at 11 m without a shot): whoever sees somebody within 25 m and has a loaded gun in the hands shoots with it first, whatever he had in mind. No change of guns before the first shot, no waiting for a load that is done, or for a super that never came; and a gun that can do nothing here gives way at once to one that can."""
        if not s.has('D1_SHOOT', now) or d > SHOOT: return
        a = s.k.ammo
        if not a: return
        if s.sup > now > s.sup_at + 1.3 and s.k.able and len(s.k.able) > 5 and int(s.k.able[3]) & 1: s.sup = 0; s.count['the super never came'] += 1      # still charged: the press was lost, and for up to 12 s he believed to be in it
        if s.gun != had[0] and s.shot_at < s.duel_at and s.handy(had[0], d): s.gun, s.busy, s.mags = had[:3]; del press[had[3]:]; s.count['shot first, then the other gun'] += 1
        if now - s.duel_at < s.late(): return
        if s.loading and s.doing == 'load' and now < s.busy and s.loading[0] == s.gun and a[s.gun][0] > s.loading[1]: s.busy = now; s.loading = None; s.count['loaded sooner than thought'] += 1
        if s.gun == had[0] and (not s.handy(s.gun, d) or s.doing == 'load' and s.busy - now > .7) and (now >= s.busy or s.doing == 'load'):
            j = next((i for i in (0, 1, 2) if i < len(s.guns) and i != s.gun and s.handy(i, d)), None)
            if j is not None: s.busy = now - .01; s.swap(now, j, press); s.count['a gun that can shoot here'] += 1
    def in_hand(s, now):
        """Which gun is really up: the one whose magazine goes down. A swap that got lost would leave the wrong one in mind for good."""
        a = s.k.ammo; m = a and [x[0] for x in a]; old, s.mags = s.mags, m
        if m and old and now > s.busy:
            for i in range(len(s.guns)):
                if m[i] < old[i] and i != s.gun: s.gun = i; s.count['wrong gun'] += 1
    def duel(s, now, feet, seen, floor, press):
        """Somebody in sight: shoot in rhythm, step from side to side on good ground, and get out when it goes badly."""
        k = min(seen, key=lambda k: dist(feet, seen[k]) - (5 if k == s.foe else 0) - (12 if k == s.mad else 0)); p = seen[k]; d = dist(feet, p)
        if k != s.foe or s.lost is None or now - s.lost[0] > 2: s.duel_at = now; s.next = now + (s.r.uniform(.03, .15) if 'quick' in s.w or s.ready() else s.r.uniform(.1, .35)); s.high = s.r.random() < (s.headshots if not s.top or d < 14 or s.guns[s.gun].kind == 'sniper' else .1); s.stay = s.r.random() < s.nerve; s.legs.stop()
        s.stay = s.stay or k == s.mad; s.foe, s.lost = k, (now, p); a = s.k.ammo; other = s.guns[1]; mag = a[s.gun][0] if a else 5
        s.in_hand(now); heavy = s.guns[2] if s.big() else None; his = s.bars.get(k, 2); had = s.gun, s.busy, s.mags, len(press)
        if heavy and (9 if heavy.kind == 'rocket' else 6) < d < heavy.far - (0 if s.gun == 2 else 8) and (s.hp > .9 or s.gun == 2): s.swap(now, 2, press)
        elif s.gun == 2: s.swap(now, 1 if other.kind == 'shotgun' and d < 6 and a and a[1][0] else 0, press)
        elif other.kind == 'shotgun': s.swap(now, 1 if d < 6.5 and a and a[1][0] else 0 if d > 9 or not (a and a[1][0]) else s.gun, press)
        elif other.kind in ('fusion', 'sidearm'):                                          # for the room, not for the lane; a little slack, so that nobody swaps to and fro
            lo, hi = other.best; s.swap(now, 0 if not (a and a[1][0]) or d > hi + 3 or d < lo - 2 else 1 if lo <= d < hi else s.gun, press)
        elif d > (20 if other.kind == 'sniper' else 26) and a and a[1][0]: s.swap(now, 1, press)
        elif d < (13 if other.kind == 'sniper' else 18): s.swap(now, 0, press)
        if s.gun != had[0] and 2 not in (s.gun, had[0]):      # thought better of it: nothing has been pressed yet
            i = s.gun; s.gun = had[0]
            if s.stays(now, i, d, his): s.busy, s.mags = had[1:3]; del press[had[3]:]; s.count['kept the gun'] += 1
            else: s.gun = i
        if s.does('D1_KEEP_GUN') and mag == 0 and s.gun < 2 and now > s.busy and s.fits(1 - s.gun, d): s.swap(now, 1 - s.gun, press); s.count['the other gun instead of loading'] += 1
        s.ready_now(now, d, had, press)
        if s.does('D1_OTHER_EDGE') and d > 12 and now - s.hurt < .15 and now - s.edge_at > 4:      # hit from there: not on standing at this edge
            s.edge_at = now; s.burnt = tuple(feet), now + 10; q = s.shelter(now, feet, p) if his > .7 and not (s.slip and now < s.slip[1]) else None
            if q is not None and dist(s.g.cells[q].p, feet) < 5: s.slip = q, now + 2; s.count['hit: another edge'] += 1
        g = s.guns[s.gun]; mag = a[s.gun][0] if a else 5
        if mag == 0 and now > s.busy: press.append('X'); s.busy = now + g.load
        if g.kind == 'sniper' and s.does('D1_TWO_SHOTS') and (s.shot_at >= s.duel_at or not s.does('D1_SHOOT') or d > SHOOT) and s.twice(feet) and his > .5 and now > s.busy:      # two from one edge are enough: the other gun if it is good from here, else somewhere else
            s.edge = None
            if s.fits(0, d) and d < s.guns[0].best[1] + 6: s.swap(now, 0, press); s.keep = now + 2; g = s.guns[s.gun]; mag = a[0][0]; s.count['two shots, the other gun'] += 1
            elif (q := s.shelter(now, feet, p)) is not None: s.slip = q, now + 2; s.count['two shots, another edge'] += 1
        if d < 2.6 and now > s.busy and not (s.does('D1_KEEP_GUN') and g.kind == 'shotgun' and mag) and ('fist' not in s.w and not s.does('D1_KEEP_GUN') or s.bars.get(k, 2) < 1.35 or mag == 0 or g.kind in ('sniper', 'rocket')): press.append('RB'); s.busy = now + 1.0; s.count['punches'] += 1
        if 'odds' in s.w:
            if (k != s.mad and wits.leave(s.hp, s.bars.get(k, 2), wits.odds(now, feet, p, s.pals.values(), s.known()), len(seen) > 1, s.nerve) or now < s.busy and mag == 0 and not s.stay) and now - s.hide_at > 3:
                j = s.cover(feet, p); s.hide_at = now; s.hide = j if j is not None and wits.reach(dist(s.g.cells[j].p, feet), d, s.hp) else None; s.count['left a fight' if s.hide is not None else 'no cover near enough'] += 1
        elif 'leave' in s.w and k != s.mad and wits.behind(s.hp, s.bars.get(k, 2), d, wits.lesson('health on breaking off', 1, 1.05, .8, 1.3, s.build)) and now - s.hide_at > 2:
            j = s.nook(feet, p); s.hide_at = now; s.hide = j if j is not None and wits.reach(dist(s.g.cells[j].p, feet), d, s.hp) else None; s.count['broke off' if s.hide is not None else 'no cover near enough'] += 1
        elif (s.hp < 1.0 or now < s.busy and mag == 0) and not s.stay and now - s.hide_at > 6 or s.hp < .6 and now - s.hide_at > 6: s.hide = s.cover(feet, p); s.hide_at = now
        fire = now > s.busy and now > s.next and mag > 0 and d < g.far; s.weak = now if his < .9 else -99      # his bar, as it stood over his head
        s.kept = s.doing if now <= s.busy else 'empty' if mag <= 0 else 'too_far' if d >= g.far else 'beat' if now <= s.next else 'sight' if s.sight(d) and not s.up_yet(now) else 'aim'      # why no shot goes at this look
        if fire and s.sight(d) and not s.up_yet(now): fire = False                           # first the sight, then the shot
        if fire and g.kind == 'rocket' and d < 7.5: fire = False                             # not at one's own feet
        if fire: s.next = s.next if s.ready() else now + max(g.beat, s.slow * .8) * (s.r.uniform(.95, 1.25) if 'quick' in s.w else s.r.uniform(.9, 1.5)); s.count['heavy'] += s.gun == 2
        b = s.k.able; reach, lasts, how = SUPERS.get(s.who['sub'] if s.who else '', (0, 0, ''))
        if now < s.sup:                                                                    # the super is running: use it
            fire = now > s.next and now > s.busy and how in ('throw', 'blade')
            if fire: s.next = now + (.75 if how == 'throw' else .45) * s.r.uniform(.9, 1.3)
            if how == 'grenades' and now > s.thrown + .9 and d < 22: press.append('LB'); s.thrown = now
            if how == 'blade': w = math.atan2(p[1] - feet[1], p[0] - feet[0]); return up(p, CHEST), next((x for x in (w, w + .5, w - .5) if s.free(now, feet, x)), None), fire and d < 6
            fire = fire and d < reach + 8
        elif b and len(b) > 5 and int(b[3]) & 1 and now > s.busy and (now - s.sup_at > 5 or not s.has('D1_SHOOT', now)) and d < reach and (sup := wits.super_now(s.who['sub'], d, 1 + len(s.pals), len(s.bars)) if 'spend' in s.w else (True, False))[0] and (sup[1] and s.crates and s.crates.rounds or len(seen) > 1 or s.hp < 1.2 or how in ('throw', 'blade') and s.r.random() < .05 or 'super' in s.w and s.bars.get(k, 2) > .7) and (how != 'shield' or s.hp < 1.0):
            press.append('SUPER'); s.sup = now + lasts; s.sup_at = now; s.busy = now + 1.1; s.next = now + 1.1; fire = False; s.count['supers'] += 1
        elif b and len(b) > 5 and int(b[1]) & 1 and now > s.nade and now > s.busy and (s.shot_at >= s.duel_at or not s.has('D1_SHOOT', now) or d > SHOOT or mag <= 0) and 7 < d < 26 and s.r.random() < (.12 if not s.does('D1_LATE_NADE') else .02 if now - s.duel_at > .8 and now - s.hurt > 1.5 else 0):
            press.append('LB'); s.nade = now + s.r.uniform(8, 30); s.busy = now + .9; s.thrown = now; fire = False; s.count['grenades'] += 1
        if now - s.thrown < .45 and how != 'grenades': return (p[0], p[1], p[2] + CHEST * .5 + d * .055), s.aside(now, feet, math.atan2(p[1] - feet[1], p[0] - feet[0])), False      # thrown things fall: a little above him
        if s.hide is not None and s.tucked(now, feet): s.hide = None                      # he sees me here: that is no cover
        if s.hide is not None and now - s.hide_at < 4: h, _, _ = s.travel(now, feet, s.hide, floor); return up(p, CHEST), h, fire
        if now > s.side_at: s.side = -s.side if s.side and s.r.random() < .75 else s.r.choice((-1, 1)); s.side_at = now + s.r.uniform(.4, 1.15)
        b = math.atan2(p[1] - feet[1], p[0] - feet[0]); want = [b + s.side * math.pi / 2, b - s.side * math.pi / 2] if s.side else []
        arms = s.arms(k, now); j = s.shelter(now, feet, p) if arms.near and d < arms.near + 1.5 else None
        beyond = s.does('D1_OUTRANGED') and wits.outranged(d, g.best[1], arms.kinds)      # his gun is good for this distance, mine is not
        if (arms.lane and d > threat.LANE and g.kind != 'sniper' or beyond) and now - s.duel_at > .9 and his > .6 and now - s.nook_at > 4 and not (s.slip and now < s.slip[1]):      # in his lane: out of it, the rest of the way under cover
            q = s.shelter(now, feet, p); s.slip = (q, now + 3) if q is not None else None; s.count['out of the lane' if q is not None else 'in the lane, no cover'] += 1
        if s.slip and now < s.slip[1] and dist(s.g.cells[s.slip[0]].p, feet) > 1: h, _, _ = s.travel(now, feet, s.slip[0], floor); return up(p, HEAD if s.high else CHEST), h, fire
        c = s.g.cells[j].p if j is not None else None; ways = threat.steps(arms, b, s.side or 1, d, g, k == s.mad, math.atan2(c[1] - feet[1], c[0] - feet[0]) if c else None)
        far = s.does('D1_FAR_HOLD') and d > wits.FAR and not ways and now - s.duel_at < wits.HOLD
        if ways: want = ways; s.count['kept off his gun'] += now - s.duel_at < .1
        elif far: want = [b + s.side * math.pi / 2, b - s.side * math.pi / 2] if s.side else []; s.count['held the line'] += now - s.duel_at < .1      # angry or not: nobody walks straight up an open line of over 20 m
        elif k == s.mad and d > max(5, g.best[0]) and not (g.kind == 'sniper' and s.does('D1_FIT')): want = [b + s.side * .6, b]               # at him; with a sniper in the hands nobody runs in, angry or not (the user, 30 Dec 2026)
        elif d > g.best[1]: want = [b + s.side * .8, b]                                    # too far for this gun: come closer
        elif d < g.best[0] and g.kind != 'shotgun': want = [b + math.pi + s.side * .7, b + math.pi]
        elif g.kind == 'shotgun': want = [b + s.side * .4, b]
        want += [b + s.side * x for x in (1.1, 2.0, -1.57, -1.1, -2.0)]
        h = next((x for x in want if s.free(now, feet, x)), None)
        return up(p, .25 if g.kind == 'rocket' else HEAD if s.high else CHEST), h, fire          # a rocket goes to the feet: the ground sets it off
    def aside(s, now, feet, b):
        """A step to the side of direction b, or back, wherever there is room."""
        if now > s.side_at: s.side = s.r.choice((-1, 1)); s.side_at = now + s.r.uniform(.5, 1.2)
        return next((x for x in (b + s.side * 1.57, b + s.side * 2.2, b - s.side * 1.57, b - s.side * 2.2) if s.free(now, feet, x)), None)
    def free(s, now, feet, w, far=1.5, felt=False):
        """Room for a step that way: ground somebody walked, or a floor the rays find with no wall before it and no kill zone. In a fight one uses all the floor there is, not only paths."""
        if not felt and s.legs.may(feet, w, 1): return True                                # felt: only what the rays say (stuck: the paths are wrong here)
        key = (round(w / .3), round(feet[0] / .5), round(feet[1] / .5), round(feet[2])); k = s.room.get(key)
        if k is None:
            if len(s.room) > 400: s.room.clear()
            a, b = step(feet, w, far / 2), step(feet, w, far); t = s.k.rays([(up(feet, 1.1), up(b, 1.1)), (up(feet, .5), up(b, .5)), (up(feet, 1.0), up(b, 1.9)), (up(a, 1.0), up(a, -.7)), (up(b, .9), up(b, -.9)), (up(b, 1.7), up(b, .25))])
            if len(t) != 6: return False
            level = not t[0] and not t[1] and t[3] and t[4]; rising = not t[2] and t[3] and t[5]              # up a slope or stairs the low lines run into the ground: that is no wall
            k = s.room[key] = (level or rising) and not s.g.deadly(b)
        return k
    def cover_now(s, now, feet):
        """Hurt, nobody in sight and no place to hide yet: one, looked for once a second."""
        if s.lost and now - s.hide_at > 1: s.hide_at = now; s.hide = s.cover(feet, s.lost[1])
        return s.hide is not None
    behind = None      # what he watches from behind cover (behind.py)
    w = frozenset(); bars = {}; pals = {}; hid = 0      # w: which decisions of wits.py; bars: the health over each enemy; hid: since when behind something
    def known(s): return list(s.sides[s.num if s.alone else s.team].seen.values())      # a copy: the others write into it meanwhile
    def tucked(s, now, feet):
        """Behind the cover he ran to: he stays there (until 27 Dec 2026 he 'broke out' of it after a second, or turned to the shots and stepped into the open: half of all hiding lasted 0.6 s). Hit there, or 12 s over: another place."""
        if 'cover' not in s.w or s.hide is None or math.dist(s.g.cells[s.hide].p[:2], feet[:2]) > 1.0 or abs(s.g.cells[s.hide].p[2] - feet[2]) > 1.5: s.hid = 0; return False
        if not s.hid: s.hid = now; s.legs.stop(); s.count['in cover'] += 1
        if s.hurt > s.hid + .5 or now - s.hid > 12: s.hide = None; s.hid = 0; s.hide_at = now - 2; s.count['cover was none'] += 1; return False
        return True
    def nook(s, feet, foe):
        """The nearest place on this floor that none of the enemies known can see (Project Tiger, coverscore.py: from all of them, at most 1.2 m higher or lower), rather towards a friend than towards them."""
        K = sorted(s.known(), reverse=True); C = s.g.cells; F = [foe] + [p for t, p in K if K[0][0] - t < 5 and dist(p, foe) > 2][:2]
        c = [j for j in s.g.good if abs(C[j].p[2] - feet[2]) < 1.2 and 1.2 < math.dist(C[j].p, feet) < 10]; W = (lambda j: behind.WAYS * behind.narrow(s.g, j)) if behind.on(s, 'D1_HIDE_WAY') else lambda j: 0; c = sorted(s.r.sample(c, min(70, len(c))), key=lambda j: math.dist(C[j].p, feet) + W(j))[:30]; a = s.k.rays([(up(q, EYE), up(C[j].p, 1.5)) for j in c for q in F]) if c else []
        if len(a) != len(c) * len(F): return None
        c = [j for i, j in enumerate(c) if all(a[i * len(F):(i + 1) * len(F)])]; q = min(s.pals.values(), key=lambda q: dist(q, feet), default=None)
        return min(c, key=lambda j: math.dist(C[j].p, feet) + (4 if math.dist(C[j].p, foe) < math.dist(feet, foe) - .5 else 0) + (.1 * dist(C[j].p, q) if q else 0) + W(j), default=None)
    def cover(s, feet, foe):
        """A walked cell close by that he cannot see."""
        if 'cover' in s.w: return s.nook(feet, foe)
        c = [j for j in s.g.good if 1.5 < math.dist(s.g.cells[j].p, feet) < 11]; c = s.r.sample(c, min(28, len(c))); e = up(foe, EYE); a = s.k.rays([(e, up(s.g.cells[j].p, 1.3)) for j in c]) if c else []
        c = [j for j, x in zip(c, a) if x]; return min(c, key=lambda j: math.dist(s.g.cells[j].p, feet) + (4 if math.dist(s.g.cells[j].p, foe) < math.dist(feet, foe) else 0), default=None)
    def missed(s, now, pals, T):
        """A friend who was there a moment ago has no body any more: that one fell. People on other PCs do not tell the bots, so nobody ever went to help the user up (27 Dec 2026)."""
        for i, p in pals.items(): s.beside[i] = (now, p)
        for i, (t, p) in list(s.beside.items()):
            if i in pals: continue
            if now - t > 3: s.beside.pop(i)
            elif now - t > .4 and i not in T.down: T.fell(i, t, p); s.count['friend down'] += 1
    def mine_to_help(s, now, i, far, T):
        """One goes, the nearest; the others go on."""
        h = T.help.get(i)
        if h and h[0] != s.num and now - h[1] < 1.5 and h[2] < far + 3: return False
        T.help[i] = (s.num, now, far); return True
    def search(s, now, feet, T, pals, floor, press):
        """Nobody in sight: help a friend up, go after the last one seen, or look for them by the ways people take."""
        s.before(now, press); s.load(now, press)
        if 'medic' in s.w and T.down and (q := medic.turn(s, now, feet, T, pals, floor, press)): return q
        for i, (t, p) in list(T.down.items()) if 'medic' not in s.w else ():
            if i == s.num or i in pals or now - t > 60: T.down.pop(i, None); continue
            if s.fight and dist(p, feet) < 45 and now > s.sup and s.worth_it(now, feet, i, t, p, T, pals) and s.mine_to_help(now, i, dist(p, feet), T):
                s.mode = 'revive'; j = s.g.near(p); j = j if j in s.g.good else None
                if math.dist(p[:2], feet[:2]) < 2.6 and abs(p[2] - feet[2]) < 2.5:            # at the body: look at it and hold the button. It may have slid a little: after 2.4 s from another side
                    if s.body != i or now - s.body_seen > 1.5: s.body, s.body_at = i, now
                    s.body_seen = now; k = int((now - s.body_at) / 2.4); q = p if not k else step(p, s.body_way + k * 2.1, 1.3); b = math.atan2(q[1] - feet[1], q[0] - feet[0]); far = math.dist(q[:2], feet[:2])
                    if not k: s.body_way = b
                    if k > 13: T.down.pop(i, None); s.body = None; s.count['revive given up'] += 1; continue
                    if far < 1.1 or (now - s.body_at) % 2.4 > .8: press.append('REVIVE'); return up(p, .5), None, 0, False
                    return up(p, .5), b if s.free(now, feet, b, 1.0) else None, 0, False
                if j is not None: h, u, r = s.travel(now, feet, j, floor); return None, h, u, r
        if s.crates and not s.will and (q := s.final(now, feet)):
            p, j = q; s.mode = 'zone'
            l = max(T.seen.values(), default=None); l = up(l[1], HEAD) if l and now - l[0] < 5 else up(s.blip[1], 1.4) if s.blip and now - s.blip[0] < 3 else None      # where they were a moment ago
            if math.dist(p[:2], feet[:2]) < 2.6 and abs(p[2] - feet[2]) < 2: s.count['stood in the last zone'] += 1; return l or s.gaze, s.pace(now, feet, floor), 0, False
            h, u, r = s.travel(now, feet, j, floor); return None, h, u, r
        alone_at = s.lone_zone(now, feet)
        last = max(T.seen.values(), default=None) if s.fight and not (alone_at and dist(alone_at, feet) < 12) else None; goal = None; who = max(((t, i) for i, (t, _) in list(T.seen.items())), default=(0, None))[1]; arms = s.arms(who, now, False); hunt = s.fight and s.mad in T.seen and not s.arms(s.mad, now, False).near; lead = s.first(pals); fewer = s.fight and s.crates is not None and 'hold' in s.w and wits.fewer(1 + len(pals), len(s.bars), s.crates.rounds, sum(now - u < 6 and any(dist(q, x) < 30 for x in (feet, *pals.values())) for u, q in s.known()), s.hp < 1.2)
        fewer = s.waits(now, fewer)
        if hunt: last = T.seen[s.mad]
        if last and now - last[0] > 1.5 and s.blip and s.blip[2] and now - s.blip[0] < 1.5 and abs(wrap(math.atan2(s.blip[1][1] - feet[1], s.blip[1][0] - feet[0]) - math.atan2(last[1][1] - feet[1], last[1][0] - feet[0]))) > .9: last = None      # somebody else is close, elsewhere
        duty = s.duty(now, feet, pals) if s.fight and not hunt and not (s.will and now <= s.will[1]) else None      # what a person asked for in the chat comes before the flags
        if duty is not None and (now - s.hurt < 3 or s.blip and s.blip[2] and now - s.blip[0] < 1.5 or last and now - last[0] < 3 and dist(last[1], feet) < s.NEARBY): duty = None      # somebody is right here or shoots at him: first him
        if duty is not None and (q := s.zone(now, feet, pals, duty)): return s.taking(now, feet, floor, press, *q)
        if last and now - last[0] < (12 if hunt else 9):
            chase = s.does('D1_ARRIVE') and s.lost and s.lost[0] == last[0] and now - s.weak < 3 and s.hp > .9 and dist(last[1], feet) < 25      # he got away hurt, and I am well: after him before he is whole again
            if chase and now - last[0] < .1: s.count['after a hurt one'] += 1
            if not hunt and not chase and s.lost and s.lost[0] == last[0] and now - last[0] < .8 + 1.6 * (1 - s.nerve): s.mode = 'watch'; return s.lob(now, feet, last[1], press), None, 0, False      # keep the gun where he went
            if last is T.seen.get(who) and arms.near and not s.lost_to(who, now) and now - last[0] < threat.WATCH and s.guns[s.gun].kind != 'shotgun' and dist(last[1], feet) < arms.near + 6 and s.watches(now, feet, last[1]): s.mode = 'watch'; s.count['let him come'] += 1; return up(last[1], CHEST), s.aside(now, feet, math.atan2(last[1][1] - feet[1], last[1][0] - feet[0])) if dist(last[1], feet) < arms.near else None, 0, False      # he has the gun for the room: not round his corner
            if not hunt and not chase and s.holds_door(now, feet, last, press): s.mode = 'watch'; return up(last[1], HEAD), None, 0, False
            if not hunt and not chase and s.lane_gun() and not s.does('D1_HOLD_DOOR') and now - last[0] < 5 and dist(last[1], feet) < 20 and s.watches(now, feet, last[1]): s.mode = 'watch'; s.count['kept the lane'] += 1; return up(last[1], HEAD), None, 0, False      # with a sniper: the corner in the sights, not round it
            goal = s.g.near(last[1], 4); goal = goal if goal in s.g.good else None; s.mode = 'follow'
            if goal is not None and dist(s.g.cells[goal].p, feet) < 2: T.seen.clear(); goal = None
        if goal is not None and not hunt and 'odds' in s.w and pals and wits.odds(now, feet, last[1], pals.values(), s.known()) < 0:      # alone after several: first to a friend, then together
            q = min(pals.values(), key=lambda q: dist(q, feet)); j = s.g.near(q, 3) if dist(q, feet) > wits.NEAR else None
            if j in s.g.good: s.mode = 'back'; s.count['back to a friend'] += 1; h, u, r = s.travel(now, feet, s.legs.goal if s.legs.way and s.legs.goal is not None and dist(s.g.cells[s.legs.goal].p, q) < 8 else j, floor); return None, h, u, r
        if goal is not None and fewer and not hunt: goal = None; last = None
        ours = s.does('D1_ARRIVE') and not s.alone and 1 <= len(s.bars) <= len(pals)      # we are more than they: not one by one into the same gun
        if goal is not None and not hunt and not (ours and now - s.weak < 3) and (ours or s.together(T)) and not (s.blip and s.blip[2]):                # the others are coming too: arrive with them
            how = team.Team.pace(T if ours else T.mind, s.n, feet, last[1], now, {x.n: x.feet for x in s.crew if x.team == s.team and x.alive and x.mode == 'follow'})
            if how == 'hold': s.count['waited for the others'] += 1; return up(last[1], HEAD), None, 0, False
            s.calm = how == 'walk'
        if goal is None and s.crates and not (s.blip and s.blip[2] and now - s.blip[0] < 1.5) and (q := s.cresting(now, feet, pals)):
            p, j = q; s.mode = 'crest'; h, u, r = s.travel(now, feet, j, floor); b = math.atan2(p[1] - feet[1], p[0] - feet[0])
            return None, b if math.dist(p[:2], feet[:2]) < 3.2 and s.free(now, feet, b) else h, u, r
        w = s.wish(now, feet, T, pals)
        if w == 'stay' and not (s.will[0] == 'follow' and s.blip and s.blip[2]): s.mode = 'told'; s.gaze = s.gaze if s.gaze and now < s.wait else s.view(feet); s.wait = max(s.wait, now + .1) if s.wait > now else now + s.r.uniform(2, 4); return up(s.blip[1], 1.4) if s.blip and now - s.blip[0] < 3 else s.gaze, None, 0, False
        if w is not None and w != 'stay': s.mode = 'told'; h, u, r = s.travel(now, feet, s.legs.goal if s.legs.way and s.legs.goal is not None and dist(s.g.cells[s.legs.goal].p, s.g.cells[w].p) < 4 else w, floor); return None, h, u, r
        if fewer and goal is None and (q := s.stand(now, feet, pals, floor)): return q
        if goal is None and s.blip and (s.blip[2] or not alone_at) and now - s.blip[0] < (2.5 if s.blip[2] else 4) and (s.blip[2] or lead is None or dist(pals[lead], s.blip[1]) < 24):         # red on the radar: go and see, with the gun up when it is the inner ring
            s.wait = 0; way = math.atan2(s.blip[1][1] - feet[1], s.blip[1][0] - feet[0]); scope = len(s.guns) > 1 and s.guns[1].kind == 'sniper' and s.k.ammo and s.k.ammo[1][0]
            if not s.blip[2] and now - s.tried > 7 and (scope and s.r.random() < .6 or s.nerve < .4) and s.k.rays([(up(feet, EYE), up(step(feet, way, 9), EYE))]) == [False]:      # far red and an open view towards it: wait for them there, scoped
                s.tried = now + s.r.uniform(1.5, 3.2); s.count['waited for far red'] += 1
                if scope: s.swap(now, 1, press); s.keep = now + 6
            if s.blip[2] and s.nerve < .4 and now - s.tried > 6: s.tried = now + 2.2            # the careful ones let them come
            if s.blip[2] and 'ready' in s.w:                                                # close: the gun for the room up before he is there, and rather let him come than run into him
                a = s.k.ammo
                if len(s.guns) > 1 and s.guns[1].kind == 'shotgun' and a and a[1][0]: s.swap(now, 1, press)
                if now - s.tried > 4.5: s.tried = now + s.r.uniform(wits.lesson('seconds behind something', 0, 1.0, .8, 1.5, s.build), wits.lesson('seconds behind something', 2, 2.8, 2, 3.5, s.build)); s.count['let him come'] += 1
            if now < s.tried: s.mode = 'listen'; return up(s.blip[1], 1.4), None, 0, False
            if s.mode == 'red' and s.legs.way and s.legs.goal is not None and dist(s.g.cells[s.legs.goal].p, s.blip[1]) < 12: goal = s.legs.goal
            else: c = [j for j in s.r.sample(sorted(s.g.goals), min(500, len(s.g.goals))) if math.dist(s.g.cells[j].p[:2], s.blip[1][:2]) < 7 and dist(s.g.cells[j].p, feet) > 3]; goal = s.r.choice(c) if c else None       # any floor there: the radar does not tell
            if goal is None:                                                                 # nothing known just there: what is known that way
                c = [j for j in s.r.sample(sorted(s.g.goals), min(700, len(s.g.goals))) if 6 < math.dist(s.g.cells[j].p[:2], feet[:2]) < 30 and abs(wrap(math.atan2(s.g.cells[j].p[1] - feet[1], s.g.cells[j].p[0] - feet[0]) - way)) < .5]; goal = s.r.choice(c) if c else None
            if now > s.peer + 2.6: s.peer = now + s.r.uniform(.7, 1.1)                        # far red: a look that way every few seconds, also while running elsewhere
            glance = now < s.peer; s.count['looked at far red'] += glance and not s.blip[2]
            if goal is not None:
                s.mode = 'red'; h, u, r = s.travel(now, feet, goal, floor); return up(s.blip[1], 1.4) if s.blip[2] or glance and not s.legs.leap else None, h, u, r and not s.blip[2] and not glance
            s.mode = 'listen'; return up(s.blip[1], 1.4), None, 0, False
        if goal is None and s.crates and (q := s.supply(now, feet, pals)):
            p, j = q; s.mode = 'ammo'
            if math.dist(p[:2], feet[:2]) < 1.9 and abs(p[2] - feet[2]) < 1.6:                  # at the crate: look at it and hold the button; if nothing comes of it, leave it for a while
                if s.fetch not in s.crates.there() and not EARLY: return s.gaze, s.pace(now, feet, floor), 0, False      # still shut: a few steps to and fro until it opens
                s.at_it = s.at_it or now
                if now - s.at_it > 3.5: s.no[s.fetch] = now + 45; s.fetch = None; s.at_it = 0; s.count['crate did not open'] += 1
                else: press.append('REVIVE')
                return up(p, .5), None, 0, False
            s.at_it = 0; h, u, r = s.travel(now, feet, j, floor)
            if math.dist(p[:2], feet[:2]) < 3.2 and h is None: h = math.atan2(p[1] - feet[1], p[0] - feet[0]) if s.free(now, feet, math.atan2(p[1] - feet[1], p[0] - feet[0])) else h
            return None, h, u, r
        if goal is None and s.crates and (q := s.rifting(now, feet)):
            p, j, what = q; s.mode = 'zone'; near = math.dist(p[:2], feet[:2]); level = abs(p[2] - feet[2]) < 2.5
            if what == 'take' and near < 2.2 and level: press.append('REVIVE'); return up(p, .8), None, 0, False
            if what == 'with' and near < 6 and level: return s.gaze, s.pace(now, feet, floor), 0, False
            h, u, r = s.travel(now, feet, j, floor)
            if what == 'run' and near < 4 and level: h = math.atan2(p[1] - feet[1], p[0] - feet[0]); h = h if s.free(now, feet, h) else None      # the last steps right into it
            return None, h, u, r
        if goal is None and s.crates and (q := s.zone(now, feet, pals)):
            return s.taking(now, feet, floor, press, *q)
        if goal is None:
            s.mode = 'look'
            late = lead is not None and now - s.picked > 1.5 and dist(pals[lead], s.g.cells[s.legs.goal].p if s.legs.way and s.legs.goal is not None else feet) > 16      # the one he goes along with is somewhere else by now
            if now < s.wait and not late: return s.gaze, None, 0, False
            goal = s.legs.goal if s.legs.way and not late else s.pick(now, feet, T, pals)
        elif s.legs.goal is not None and s.legs.way and dist(s.g.cells[s.legs.goal].p, s.g.cells[goal].p) < 4: goal = s.legs.goal
        before = s.legs.count['arrived']; h, u, r = s.travel(now, feet, goal, floor); r = r and not (s.mode == 'follow' and s.calm) and not (s.mode == 'look' and 'pair' in s.w and lead is None and any(14 < dist(q, feet) < 40 for q in pals.values()))      # who goes first does not run away from the others
        if s.legs.count['arrived'] > before and s.mode == 'look': s.wait = now + (s.r.uniform(.2, 1.3) if s.r.random() < .5 else 0); s.gaze = s.view(feet)
        return None, h, u, r
    def spot(s, p):
        """What people call the place: A, B and C as Control has them (they are in the maps' files, also when the mode is another); the crates only while ammo is there or its mark counts down. Until 30 Dec 2026 every fight within 20 m of a heavy crate's empty place was "by heavy", most of what they wrote in a Clash."""
        c = s.crates; m = c.places(c.sets[c.now][0]) if c and c.now in c.sets else {}; z = sorted(i for i in s.abc(m)); l = [(dist(m[i], p), f'at {"ABC"[k]}') for k, i in enumerate(z[:3]) if i in m]
        if m: l += [(dist(q, p), 'by heavy' if k[0] else 'by special') for k, q in {**c.soon(), **c.there()}.items()]
        d, name = min(l, default=(99, '')); return name if d <= (20 if name.startswith('at') else 12) else ''
    def abc(s, m): c = s.crates; return c.flat.get(c.sets[c.now][0], ()) if c.now in c.sets else ()
    def talk(s, now, feet, all_, seen, pals, T):
        """A word to the team about what is so right now, and an ear for what a person of the team writes."""
        W = s.words[s.team]; W.match = s.crates.match if s.crates else None
        if s.alone or not (pals or T.down): return
        new = [i for i in seen if now - s.told.get(i, -99) > 9]
        for i in seen: s.told[i] = now
        if new: q = seen[new[0]]; at = s.spot(q); n = {1: 'one', 2: 'two', 3: 'all three'}.get(len(seen), 'loads'); (at or len(seen) > 1) and W.say(s.n, 'seen', now, many=n, where=at or 'on me')
        if s.lost and s.foe in all_ and not seen and now - s.lost[0] < 1 and 0 < all_[s.foe][4] < .7: W.say(s.n, 'weak', now, where=s.spot(s.lost[1]))
        if s.mode == 'revive' and s.said != 'revive': W.say(s.n, 'rez', now)
        if s.fetch and s.fetch[0] and s.mode == 'ammo' and s.said != 'ammo': W.say(s.n, 'heavy', now)
        s.said = s.mode
        if s.k.able and len(s.k.able) > 3 and int(s.k.able[3]) & 1: s.full or W.say(s.n, 'super_', now); s.full = True
        else: s.full = False
        if now < s.near_at: return
        s.near_at = now + .5
        for who, what, text in W.listen(s.n, os.path.join(R, f'user{s.n}', 'chat.txt'), now):
            if who in BOTS or not what: continue
            s.count['orders'] += 1; s.will = (what, now + words.LASTS[what]); s.legs.stop(); s.wait = 0; s.heard = now
            if now - W.told.get((who, text), -99) > 3: W.told[who, text] = now; threading.Timer(s.r.uniform(.8, 1.9), W.write, (s.n, s.r.choice(words.YES[what]))).start()
    said = None; told = None; full = True; heard = 0
    def wish(s, now, feet, T, pals):
        """Where an order of a person leads: a cell, 'stay', or None (nothing, or it is being done anyway)."""
        if not s.will or now > s.will[1]: s.will = None; return None
        w = s.will[0]; people = [q for i, q in pals.items() if i not in s.ours()]; at = lambda q: (lambda j: j if j in s.g.good else None)(s.g.near(q, 3))
        if w == 'follow': q = min(people or pals.values(), key=lambda q: dist(q, feet), default=None); return None if q is None else 'stay' if dist(q, feet) < 5 else at(q)
        if w == 'push': q = max(T.seen.values(), default=None) or (0, s.blip[1]) if T.seen or s.blip else None; return at(q[1]) if q and dist(q[1], feet) > 3 else None
        if w == 'back': return at(T.start) if T.start and dist(T.start, feet) > 12 else 'stay'
        if w == 'hold': return 'stay'
        if w == 'heavy':
            if s.crates: s.crates.pact.leave(s.side_of(s.num, s.team))      # a person of the team wants it: his word counts
            c = {k: p for k, p in {**s.crates.soon(), **s.crates.there()}.items() if k[0]} if s.crates else {}; return at(min(c.values(), key=lambda p: dist(p, feet))) if c and s.fetch not in c else None
    def ours(s): return {x.num for x in s.crew if x.team == s.team} if s.crew else set()
    crew = None; team = 0
    def final(s, now, feet):
        """The round's time is nearly up and nobody is in sight: into the zone in the middle, so that all are there when it opens; and once it is there before all else but a fight and a friend to be helped up. Who leaves it alone gives the round away.
        How early: as long as the way takes, five seconds more, never over 40 s (Project Tiger's bots, docs/research/bot-guardian-research/hill-climbing.md, 21 Oct 2026). -> (place, cell in it) or None."""
        o = s.crates.overtime(now) if getattr(s.crates, 'overtime', None) else None
        if not o or o[1] and o[1] > min(40, 5 + .32 * dist(o[0], feet)) or s.no.get(('last zone', o[0]), 0) > now: return None
        j = s.g.near(o[0], 3)
        if j not in s.g.good: j = min((k for k in s.g.good if abs(s.g.cells[k].p[2] - o[0][2]) < 2), key=lambda k: dist(s.g.cells[k].p, o[0]), default=None)
        if j is None or dist(s.g.cells[j].p, o[0]) > 5: s.no['last zone', o[0]] = now + 300; s.count['zone without ground'] += 1; return None
        return o[0], j
    def lone_zone(s, now, feet):
        """Salvage: the one zone there is, while it is not ours: far red on the radar does not call him away from it, nor somebody who went out of sight once he is there (29 Dec 2026: two stood 2 m from the relic and ran off with all the others; nobody took it in eight minutes)."""
        z = getattr(s.crates, 'zones', None)
        if not z or s.crates.rounds or len(z.get(s.crates.now) or ()) != 1: return None
        p = next(iter(s.foreign().values()), None); return p if p and s.no.get(('zone', p), 0) < now else None
    def taking(s, now, feet, floor, press, p, j):
        """On the way to a flag, in its circle, or at a probe."""
        s.mode = 'zone'
        if s.crates.probe(s.flag) and math.dist(p[:2], feet[:2]) < 2.2 and abs(p[2] - feet[2]) < 2.5: press.append('REVIVE'); return up(p, .8), None, 0, False
        if not s.crates.probe(s.flag) and math.dist(p[:2], feet[:2]) < 3 and abs(p[2] - feet[2]) < 2.5: return s.gaze, s.pace(now, feet, floor), 0, False      # in the circle: a few steps to and fro until it is ours
        h, u, r = s.travel(now, feet, j, floor); return None, h, u, r
    NEARBY, MEET = 35, 25      # MEET: seconds that whoever took a flag goes to meet the enemy before he thinks of the next one. NEARBY: metres: an enemy known to be this close comes before the flag
    def duty(s, now, feet, pals):
        """Control, Zone Control, Salvage: is one of the places that are not ours his to take? For each one the nearest of the team, everybody one place at most, and half of the team at most (one of three, three of six); a team that has two of three flags lets the third be and fights, as people do; whoever is in the circle already stays in any case, and is one of that half. Who will not go is not counted on: a bot that has struck the flag off, has an order from a person or hunts somebody, and a person who is neither at it nor on the way to it (bound()). Measured by a match of 3 May 2016 (youtube 4Y6Flpc8p1k, all twelve on the board at the end): 1.24 kills and 0.18 flags for each player and minute. -> its number or None. Without this everybody ran after the last enemy seen or the next red on the radar and left the circle again just before it was theirs: 3 flags in 8 minutes (29 Dec 2026)."""
        if s.alone or not s.crates or s.crates.rounds: return None
        s.anew(); F = s.foreign(); t = {i: p for i, p in F.items() if s.no.get(('zone', p), 0) < now}; crew = {x.num: x for x in s.crew or () if x is not s and x.team == s.team}; bound = {k: s.bound(now, k, p, F) for k, p in pals.items() if k not in crew}
        if not t: return None
        n = max(1, (len(pals) + 1) // 2); at = {s.num: feet, **{k: crew[k].feet if k in crew and crew[k].alive else q for k, q in pals.items()}}      # all of the team reckon with the same places: each bot's own, not where another one's screen shows him
        goes = lambda k, i, p: i in t if k == s.num else bound[k] == i if k in bound else not crew[k].otherwise(now) and crew[k].no.get(('zone', p), 0) < now
        stay = {k: i for i, p in F.items() for k, q in at.items() if goes(k, i, p) and s.in_it(p, q) and sum(math.dist(p[:2], o[:2]) < 3.5 for j, o in at.items() if j != k) < 2}
        if s.num in stay: return stay[s.num]
        z = s.crates.zones.get(s.crates.now) or {}
        rest = vars(s.crates).setdefault('rest', {}) if len(z) >= 3 else {}      # who has just taken one, shared by the team
        if len(z) >= 3 and s.flag is not None and s.flag not in F:      # it is ours now. Only who stood there has taken it: not one far away when a friend did, nor one with a number left over from the last match
            if s.toward and dist(s.toward[0], feet) < 5: rest[s.num] = now + s.MEET
            s.flag = s.toward = None
        if len(z) >= 3 and len(F) < 2 or rest.get(s.num, 0) > now: return None
        l = sorted((dist(p, q) - 8 * (i == (s.flag if k == s.num else crew[k].flag if k in crew else None)), k, i) for i, p in F.items() for k, q in at.items() if rest.get(k, 0) < now and goes(k, i, p)); people, places = set(stay), set(stay.values())
        for _, k, i in l:
            if len(people) >= n: return None
            if k in people or i in places: continue
            if k == s.num: return i
            people.add(k); places.add(i)
        return None
    def foreign(s): return s.crates.flags(s.n, s.team)
    def anew(s):
        """Another match, perhaps on the same map: the flag he was on the way to and the time he had walked are of the last one."""
        m = getattr(s.crates, 'match', None)
        if m != s.match_: s.match_ = m; s.flag = s.toward = None
    def otherwise(s, now): w = s.will; return not s.fight or bool(w and now <= w[1]) or s.mad is not None and s.mad in s.sides[s.team].seen      # an order of a person, or he hunts somebody: then search() asks for no flag
    @staticmethod
    def in_it(p, q): return math.dist(p[:2], q[:2]) < 3.5 and abs(p[2] - q[2]) < 2.5
    def bound(s, now, k, q, F):
        """Which of the flags a person (seat k, at q) is taking: the one he stands in, or the one he is clearly on his way to: within 40 m, and in the last two seconds or so he ran 5 m or more and 7 of 10 metres of that brought him nearer to it. It counts for 1.5 s more, for a bend in the way. The bots of the team keep his steps together (Crates), so that all judge alike. -> number or None"""
        c = vars(s.crates).setdefault('steps', {}); l, was = c.get(k, ((), (None, 0)))      # never changed, only replaced: the bots are threads
        if l and not (-1 < now - l[-1][0] < 1.5 and dist(l[-1][1], q) < 2 + 12 * abs(now - l[-1][0])): l, was = (), (None, 0)      # not looked at for a while, or he fell and is back elsewhere. A bit before the last step: another bot of the team, whose turn began later, was quicker to write
        if not l or now - l[-1][0] > .2: l = (*l[-11:], (now, tuple(q)))
        old = next((p for t, p in l if 1.2 < now - t < 2.6), q); far = dist(old, q)
        if far > 5:
            gain, i = max(((dist(p, old) - dist(p, q), i) for i, p in F.items() if dist(p, q) < 40), default=(0, None))
            if gain > .7 * far: was = i, now + 1.5
        c[k] = l, was; return next((i for i, p in F.items() if s.in_it(p, q)), was[0] if now < was[1] and was[0] in F else None)
    def zone(s, now, feet, pals, only=None):
        """Control: which flag to go for: the nearest that is not ours; one a friend is much nearer to counts as farther away, so that they spread. -> (place, cell next to it)"""
        s.anew(); t = {i: p for i, p in s.foreign().items() if s.no.get(('zone', p), 0) < now and only in (None, i)}
        if not t: s.toward = None; return None
        i = min(t, key=lambda i: dist(t[i], feet) + 25 * sum(dist(t[i], q) < dist(t[i], feet) - 5 for q in pals.values()) - 8 * (i == s.flag)); p = t[i]; s.flag = i; j = s.g.near(p, 3)
        # on the way for too long, or fallen over an edge twice on it: that place is not for him, for a while. Only the time he really walks there counts, not a fight or a death in between, and to be shot is no fall (until 29 Dec 2026 both counted: after two deaths every flag was struck off for 90 s, and in Control nobody took one any more)
        if not s.toward or s.toward[0] != p: s.toward = [p, 0, s.count['over an edge'], now]
        s.toward[1] += now - s.toward[3] if now - s.toward[3] < .6 else 0; s.toward[3] = now
        if dist(p, feet) < 4: s.toward[1:3] = [0, s.count['over an edge']]
        elif s.toward[1] > 45 or s.count['over an edge'] - s.toward[2] >= 2: s.no['zone', p] = now + (8 if s.lone_zone(now, feet) else 90); s.toward = None; s.count['gave a zone up'] += 1; return None
        if j is None or j not in s.g.good: j = min((k for k in s.g.good if abs(s.g.cells[k].p[2] - p[2]) < 2), key=lambda k: dist(s.g.cells[k].p, p), default=None); j = j if j is not None and dist(s.g.cells[j].p, p) < 5 else None
        if j is None: s.no['zone', p] = now + 300; s.count['zone without ground'] += 1; return None
        return p, j
    def cresting(s, now, feet, pals):
        """Supremacy: the crest to walk over next, an enemy's sooner than a friend's (that one only denies it to them), unless a friend is much closer. -> (place, cell next to it) or None."""
        c = getattr(s.crates, 'crests', None)
        if not c: return None
        for x in list(c):
            if now - x[2] > 30 or now - x[2] > 1 and math.dist(x[0][:2], feet[:2]) < 1 and abs(x[0][2] - feet[2]) < 2:
                s.count['crests walked over'] += now - x[2] <= 30
                try: c.remove(x)
                except ValueError: pass      # somebody else was quicker
        l = [(dist(p, feet) + (12 if t == s.team and not s.alone else 0), p) for p, t, _ in list(c) if s.no.get(('crest', p), 0) < now and not any(dist(q, p) < dist(feet, p) - 4 for q in pals.values())]
        if not l or min(l)[0] > 40: return None
        p = min(l)[1]; j = s.g.near(p, 3); j = j if j is not None and j in s.g.good else min((k for k in s.g.good if abs(s.g.cells[k].p[2] - p[2]) < 2 and dist(s.g.cells[k].p, p) < 5), key=lambda k: dist(s.g.cells[k].p, p), default=None)
        if j is None: s.no['crest', p] = now + 60; s.count['crest without ground'] += 1; return None
        return p, j
    def rifting(s, now, feet):
        """Rift: (place, cell next to it, what to do there) or None."""
        q = s.crates.spark(s.n)
        if not q or s.no.get(('spark', q[0]), 0) > now: return None
        p, what = q; j = s.g.near(p, 3); j = j if j is not None and j in s.g.good else min((k for k in s.g.good if abs(s.g.cells[k].p[2] - p[2]) < 2 and dist(s.g.cells[k].p, p) < 5), key=lambda k: dist(s.g.cells[k].p, p), default=None)
        if j is None: s.no['spark', p] = now + 60; s.count['spark without ground'] += 1; return None
        return p, j, what
    def supply(s, now, feet, pals):
        """Which crate to go for: a heavy one always, if no friend is much closer to it; a special one when the second gun runs dry. -> (place, cell next to it)"""
        t = {**{k: p for k, p in s.crates.soon().items() if k[0]}, **s.crates.there()}; a = s.k.ammo
        if s.truce(now): t = {k: p for k, p in t.items() if not k[0]}      # they waved: nobody takes it
        if s.fetch is not None and s.fetch not in t: s.fetch = None; s.at_it = 0; s.count['crate gone' if not now - s.fetch_at < 1 else 'crate opened'] += 1
        if s.fetch is None or now - s.fetch_at > 60:
            c = [(dist(p, feet) * (1 if k[0] else 1.4), k) for k, p in t.items() if s.no.get(k, 0) < now and (k[0] and not (a and a[2][0] + a[2][2] > a[2][1]) or not k[0] and a and a[1][0] + a[1][2] < 3) and not any(dist(p, q) < dist(p, feet) - 8 for q in pals.values()) and dist(p, feet) < (90 if k[0] else 40)]
            s.fetch = min(c)[1] if c else None
        if s.fetch is None: return None
        p = t[s.fetch]; j = s.g.near(p, 3)
        if j is None or j not in s.g.good: s.no[s.fetch] = now + 300; s.fetch = None; return None
        s.fetch_at = now; return p, j
    def lob(s, now, feet, p, press):
        """He is behind something there: now and then a grenade after him."""
        b, d = s.k.able, dist(p, feet)
        if b and len(b) > 5 and int(b[1]) & 1 and now > s.busy and 8 < d < 24 and (now > s.nade and s.r.random() < .1 or 'spend' in s.w and wits.after_him(s.bars.get(s.foe, 2), now - s.thrown)): press.append('LB'); s.nade = now + s.r.uniform(8, 30); s.busy = now + .9; s.thrown = now; s.count['grenades after him'] += 1
        return (p[0], p[1], p[2] + .4 + d * .06) if now - s.thrown < .45 else up(p, HEAD)
    def view(s, feet):
        """While waiting: the longest open line from here, that is where somebody would come."""
        q = [step(feet, i * math.pi / 6 + .1, x) for i in range(12) for x in (6, 14, 24)]; a = s.k.rays([(up(feet, EYE), up(p, 1.2)) for p in q])
        c = [p for p, x in zip(q, a) if not x and s.g.near(p, 2) is not None]; p = max(c, key=lambda p: dist(p, feet) + s.r.uniform(0, 8), default=None); return up(p, 1.3) if p else None
    lane_for = 0
    def together(s, T):
        """Is there a team, and does it think as one (team.py)?"""
        if s.alone or not team.on(s.team) or len(s.ours()) < 2: return False
        if not T.mind or T.mind.name != s.g.name: T.mind = team.Team(s.g.name); T.mind.name = s.g.name; T.mind.spawned(s.g, s.feet) if s.alive and any(s.feet) else None
        return True
    def lane(s, now, feet, T):
        """The next place on one's own lane. Once across, one look somewhere else, then another lane."""
        if now < s.lane_for: return None
        l = T.mind.lane(s.n, s.guns[1].kind if len(s.guns) > 1 else '', {x.n for x in s.crew if x.team == s.team})
        if not l: return None
        q = l.ahead(feet)
        if q is None: T.mind.done(s.n); s.lane_for = now + 8; s.count['lanes walked'] += 1; return None
        j = s.g.near(q, 2); s.count['along a lane'] += 1; return j if j in s.g.good and dist(s.g.cells[j].p, feet) > 3 else None
    picked = -9
    def first(s, pals):
        """The one to stay with, if he stands (wits.group): the player at this PC (account 1) before all others, if the seats' numbers are the ones the eyes tell."""
        if 'pair' not in s.w or not pals: return None
        seat = s.crates.seats.get(s.crates.now, {}) if s.crates else {}; return wits.group(s.num, pals, {i for i in pals if seat.get(i) is not None and seat.get(i) == getattr(s.crates, 'holder', lambda: 1)()} - s.ours() if seat.get(s.num) == s.n else ())
    def along(s, now, feet, pals, i):
        """A place beside the first of the three, where he will be in a second."""
        apart = 7 if any(s.arms(k, now, False).near for k in list(s.sides[s.num if s.alone else s.team].seen)) else 4; P = s.g.cells; q = tuple(a + b for a, b in zip(pals[i], s.speed(i))); o = [p for k, p in pals.items() if k != i]; c = [j for j in s.g.goals if abs(P[j].p[0] - q[0]) < 12 and abs(P[j].p[1] - q[1]) < 12 and abs(P[j].p[2] - q[2]) < 4]
        c = [(w + min(P[j].n, 30) / 30 + s.r.uniform(0, 1.5), j) for j in s.r.sample(c, min(80, len(c))) if (w := wits.beside(P[j].p, q, feet, o, apart)) is not None]; j = max(c)[1] if c else s.g.near(q, 3); s.count['went along'] += 1
        return j if j in s.g.good and dist(P[j].p, feet) > 1.5 else None
    def worth_it(s, now, feet, i, t, p, T, pals):
        """Help this friend up now?"""
        if not (s.crates and s.crates.revives): return False      # for every bot
        if 'rescue' not in s.w: return now - t > 4.5      # nobody can be helped up in the first 7 s (match.py REVIVE), 14 the second time in a round: go when it is nearly time
        c = s.crates; began = c.round_at if c else 0; return wits.rescue(now, t, dist(p, feet), sum(x > began for x in T.falls.get(i, ())) if c.rounds else 1, True, [dist(q, p) for u, q in s.known() if now - u < 5], sum(dist(q, p) < 20 for q in pals.values()), s.hp)
    bodies = try_ = None; near_ = None, None; brave = 0, False; reach_at = stuck_at = 0      # medic.py
    @property
    def passed(s): return s.__dict__.setdefault('passed_', {})      # whom not to try again until when
    def people(s):
        """Seats of my team where a person sits."""
        seat = s.crates.seats.get(s.crates.now, {}) if s.crates else {}; return {i for i, n in list(seat.items()) if n == 1 or n in numbering.PEOPLE} - {s.num} if seat.get(s.num) == s.n else set()
    def pick(s, now, feet, T, pals):
        """Somewhere people go often, 12 to 45 m away, not where one just was, and not where a friend is going."""
        s.picked = now
        if (i := s.first(pals)) is not None and (q := s.along(now, feet, pals, i)) is not None: return q
        if s.together(T) and s.fight and (q := s.lane(now, feet, T)) is not None: return q
        c = s.r.sample(sorted(s.g.goals), min(50, len(s.g.goals))); P = s.g.cells; L = [j for j in s.g.lane or () if j in s.g.goals and s.g.lane[j] > .3]; c += s.r.sample(L, min(50, len(L)))      # and where a person walks and fights
        def worth(j): p = P[j].p; d = dist(p, feet); return (s.own.goal(now, p) if s.own else 0) + min(P[j].n, 30) / 10 + (4 * s.g.trust * s.g.lane.get(j, 0) if s.g.lane else 0) - abs(d - 25) / 9 - sum(3 for q in s.been if dist(p, q) < 12) - sum(1.5 for q in pals.values() if dist(p, q) < 7)
        j = max(c, key=worth, default=None)
        if j is not None: s.been.append(P[j].p)
        return j
    turned = (0, 0); calm = False; post_ = None;
    def turn_round(s, now, feet): s.gaze = s.view(feet); s.wait = now + s.r.uniform(1.5, 3); return s.gaze
    def stand(s, now, feet, pals, floor):
        """We are fewer: a place near by, or near a friend, that sees one way in and not all of them, and there they may come. After eight seconds another one."""
        if s.blip and s.blip[2] and now - s.blip[0] < 1.5: s.mode = 'listen'; return up(s.blip[1], 1.4), None, 0, False
        if not s.post_ or now > s.post_[1]:
            C = s.g.cells; q = min(pals.values(), key=lambda q: dist(q, feet), default=None); q = q if q and dist(q, feet) < 45 else feet; c = [j for j in s.g.goals if math.dist(C[j].p, q) < 11]; c = s.r.sample(c, min(14, len(c)))
            if not c: return None
            W = [(math.cos(i * math.pi / 4), math.sin(i * math.pi / 4)) for i in range(8)]; a = s.k.rays([(up(C[j].p, EYE), up((C[j].p[0] + x * 12, C[j].p[1] + y * 12, C[j].p[2]), EYE)) for j in c for x, y in W])
            if len(a) != 8 * len(c): return None
            j = min(c, key=lambda j: abs(sum(not x for x in a[8 * c.index(j):8 * c.index(j) + 8]) - 1.5) + dist(C[j].p, feet) / 15); s.post_ = [j, now + s.r.uniform(7, 11), None]; s.count['let them come'] += 1
        s.mode = 'stand'; j = s.post_[0]
        if dist(s.g.cells[j].p, feet) > 1.6: h, u, r = s.travel(now, feet, j, floor); return None, h, u, r
        s.post_[2] = s.post_[2] or s.view(feet) or s.gaze; return s.post_[2], None, 0, False
    def rim(s, now, feet, h, jump, run, floor):
        """The last word before the feet move, whatever he is doing: in a fight, hiding, chasing. The brake of Legs works only on a way; people were seen to strafe and jump off the map in fights (the user, 26 Dec 2026; the idea of one guard
        for every state: Project Tiger, server/tools/bots/motor.py). Sliding towards nothing: back. Nothing 2.5 m further on: walk. A step into nothing: another one."""
        if not floor or s.legs.leap or s.lead or s.line and not (s.roam and not s.roam.over and s.line[0][2] > feet[2] - 1.2) or now - s.legs.brink < .5: return h, jump, run
        if now < s.turned[1]: return s.turned[0], 0, False
        gone = lambda q: not s.g.firm(q, .6) and s.below(feet, q); v = s.speed(s.num); sp = math.hypot(*v[:2]); w = math.atan2(v[1], v[0])
        if sp > 2.2:
            r = min(sp * .42, 3.4)
            if gone(step(feet, w, r)): s.turned = (w + math.pi, now + .3); s.count['back from a rim'] += 1; return s.turned[0], 0, False
            if (run or jump) and gone(step(feet, w, r + 2.5)): s.count['slower before a rim'] += 1; run = False; jump = 0
        if h is not None and gone(step(feet, h, 1.4)):
            s.count['no step into nothing'] += 1; h = next((x for x in (h + .8, h - .8, h + 1.6, h - 1.6, h + 2.4, h - 2.4) if not gone(step(feet, x, 1.4)) and s.free(now, feet, x)), None); jump = 0; run = False
        return h, jump, run
    def ring(s, feet):
        """Floor all round, as far as a jump in a fight can carry one: at most 1.4 m lower, or a wall before it."""
        q = [step(feet, i * math.pi / 4, r) for i in range(8) for r in (2.4, 4.4)]; q = [x for x in q if not s.g.firm(x)]; t = s.k.rays([y for x in q for y in ((up(feet, 1.0), up(x, 1.0)), (up(x, .9), up(x, -1.4)))]) if q else []
        return len(t) == 2 * len(q) and all(t[2 * i] or t[2 * i + 1] for i in range(len(q))) and not any(s.g.deadly(x) for x in q)
    def act(s, now, feet, all_, aim, h, jump, run, fire, press, floor):
        h, jump, run = s.rim(now, feet, h, jump, run, floor)
        if s.brainy and s.brain and s.brain.hands.charging(now): run = False
        k, c, turn = s.k, [], None
        s.doing = next((w for b, w in DOING.items() if b in press), s.doing)
        if 'X' in press and k.ammo: s.loading = s.gun, k.ammo[s.gun][0]
        if s.mode == 'fight' and aim: turn = math.atan2(aim[1] - feet[1], aim[0] - feet[0]); said = k.say(f"track {s.foe} {aim[2] - all_[s.foe][3][2]:.2f} {s.r.gauss(0, s.err * .3):.4f} {s.r.gauss(0, s.err * .2):.4f} {s.turn}"); fire = s.pulled(now, said, fire) if now >= s.sup else fire
        elif aim: e = up(feet, EYE); d = [a - b for a, b in zip(aim, e)]; turn = math.atan2(d[1], d[0]); k.say(f'look {turn:.4f} {-math.atan2(d[2], math.hypot(d[0], d[1])):.4f} {max(3, min(s.turn, abs(wrap(turn - s.face)) * 9)) if s.brainy else 3:g}')
        elif h is not None: turn = h; k.say(f'look {h:.4f} 0.03 6')
        if turn is not None: s.face += max(-.5, min(.5, wrap(turn - s.face)))
        if h is not None:                                                                 # the stick has eight directions: take the nearest, seen from where one really looks
            m = k.say('me').split(); yaw = float(m[3]) if len(m) > 5 else s.face; r = wrap(h - yaw); f, l = math.cos(r), math.sin(r); v = yaw + round(r / (math.pi / 4)) * math.pi / 4
            if s.legs.leap or not floor or s.lead or s.line or (s.break_ or now - s.pacing < .2 or s.mode in ('fight', 'shot')) and s.free(now, feet, v) or s.legs.may(feet, v, 1):
                if f > .38: c.append('LY+ 5')
                elif f < -.38: c.append('LY- 5')
                if l > .38: c.append('LX- 5')
                elif l < -.38: c.append('LX+ 5')
                if run and abs(r) < .3 and now - s.ran > 1.0 and 3.7 < math.dist(s.speed(s.num)[:2], (0, 0)) < 6.2: c.append('LS 3'); s.ran = now
            else: s.count['held back'] += 1
        if jump: c.append(f'A {jump}'); s.pressed = now
        c += ['X 6' if b == 'REVIVE' else 'LB 7 RB 7' if b == 'SUPER' else 'Y 24' if b == 'HEAVY' else f'{b} 4' for b in press]
        far = dist(feet, s.lost[1]) if s.mode in ('fight', 'watch', 'hide') and s.lost else dist(feet, s.blip[1]) if s.mode in ('listen', 'red') and s.blip and aim else 0
        if s.brainy and s.brain and aim and s.mode != 'fight': far = s.brain.far
        if aim and not run and now > s.busy - .15 and s.sight(far):
            if now - s.held > .3: s.scoped = now
            s.held = now; c.append('LT 9')
        if c: k.say('tap ' + ' '.join(c))
        if fire: g = s.guns[s.gun]; k.say(f"shoot {dict([("shotgun", 1.0), ("sniper", .4 if s.through == 1 else .2), ("rocket", 1.5), ("machine gun", 1.0)]).get(g.kind, s.near) * s.loose(now):.2f} 9 {(g.hold or 3) + (hands.OVER if g.kind == 'fusion' and hands.FUSE else 0)}"); s.count['shots'] += not s.ready() or now < s.sup; SHOTS and SHOTS.write(f'{now:.2f} {s.num} {s.gun}{" high" if s.high else " low"}\n'); z = k.say('zoom'); far = dist(feet, s.lost[1]) if s.lost else 0; w = 'sniper' if g.kind == 'sniper' else 'gun beyond its sights' if s.sight(far) else 'close'; s.count[f'{w}: ' + ('zoomed' if z.isdigit() and int(z) < 96 else 'from the hip')] += 1
SHOTS = open(os.environ['D1_SHOTS'], 'a', buffering=1) if os.environ.get('D1_SHOTS') else None      # a test: which gun every shot came from
for x in filter(None, os.environ.get('D1_GUNS', '').split(',')):      # a test: NUMBER:KIND:LIKE, a gun the players do not know, handled like one they do
    c, kind, like = x.split(':'); import copy; g = copy.copy(squad.GUNS[int(like)]); g.kind = kind; squad.GUNS[int(c)] = g
def main():
    a = dict(x.split('=', 1) for x in sys.argv[1:] if '=' in x); copies = [int(x) for x in a.get('COPIES', '7,8').split(',')]; end = time.time() + float(a.get('SECS', 600)); world = Maps(copies, a.get('MAP')); seeds = [x for x in a.get('SEED', '').split(',') if x]
    track = open(a['TRACK'], 'w', buffering=1) if a.get('TRACK') else None
    while not world.name and time.time() < end: world.look(); time.sleep(.5)
    g = ground.load(world.name, seeds); print(world.name, 'usable cells', len(g.good), flush=True)
    if len(g.good) < 150: print('nobody has walked this map yet: no bots here'); return
    for n in (*range(2, 14), *numbering.BOTS):
        if n not in copies and str(n) in os.environ.get('D1_WITH', '').split(','): BOTS.discard((squad.person(n) or {}).get('name'))      # a test: nobody of ours has this one, so it is the person
    crates = Crates(copies); crates.look(); threading.Thread(target=lambda: [(time.sleep(.4), crates.look()) for _ in iter(int, 1)], daemon=True).start()
    voice = collections.defaultdict(words.Words) if os.environ.get('D1_CHAT') != '0' else None
    had, first = (world.name, news(world.name)), world.name; sides = collections.defaultdict(Side); l = [Player(n, g, sides, float(a['SKILL']) if 'SKILL' in a else squad.skill(squad.person(n)), end, a.get('FIGHT', '1') != '0', track) for n in copies]; [(setattr(p, 'crates', crates), setattr(p, 'no', {}), setattr(p, 'crew', l), setattr(p, 'words', voice), p.start()) for p in l]
    for p in l: print('player', p.n, 'is', (p.who or {}).get('name', 'nobody'), 'skill', p.skill, flush=True)
    mem = recall(world.name, l, crates); import lessons; rec = lessons.Recorder(l, crates, lambda: world.name); rec.start(); own = os.environ.get('D1_PERSON', '1'); eye = threat.Threats(l, crates, lessons.PERSON, lessons.weapon, rec.kits, rec.hand, int(own) if own.isdigit() else 1); may = Told(lessons.agrees); [setattr(p, 'may', may) for p in l]; sheet = Sheet(l, crates, lambda: world.name, lessons.PERSON, may=may); crates.told = lambda g, t: (rec.told(g, t), eye.told(g, t), sheet.told(g, t)); [(setattr(p, 'threats', eye), setattr(p, 'sheet', sheet)) for p in l]; print(sheet.on(), flush=True)
    while time.time() < end and any(p.is_alive() for p in l):
        time.sleep(3 if time.time() % 9 < 6 else 1); world.look(); k = (world.name, news(world.name))
        if k != had: had = k; g = ground.load(world.name, seeds if world.name == first else ()); [setattr(p, 'fresh', g) for p in l]
        for p in l:      # whoever starts these makes them anew for new people; if one sat down without that, they are not to play on as good as the one before
            w = squad.person(p.n)
            k = float(a['SKILL']) if 'SKILL' in a else crates.good(p.n, w)
            if w and (w.get('name') != ((p.other or (p.who,))[0] or {}).get('name') or k != (p.other or (None, p.skill))[1]): BOTS.add(w.get('name')); p.other = w, k; print('player', p.n, 'is', w.get('name'), 'skill', p.other[1], 'from the next life on', flush=True)
        if mem and mem.name != world.name: mem = recall(world.name, l, crates)
        if mem: mem.read()
        eye.turn(); sheet.turn(time.time())
        print(time.strftime('%H:%M:%S'), ' '.join(f'{p.n}:{p.mode}@%d,%d,%d' % p.feet for p in l), len(g.good), 'cells', flush=True)
    for p in l: print(p.n, dict(p.count), 'legs', dict(p.legs.count))
SWITCHES = 'LEARNT READY_FINGER NOTICE KEEP_GUN LATE_NADE ARRIVE STAND SAFE_HELP FIT DODGE SCOPE REACT OUTRANGED FAR_HOLD TWO_SHOTS COVERED_WAY SHOOT HOLD_DOOR OTHER_EDGE LANE_SENSE SENSE BEST_AIM HANDS HAND START CONTROL PEEK HUMAN'.split()      # on by themselves, each off with D1_...=0
DOOR = 3      # seconds the scope stays on an opening nobody comes out of
SHOOT = 25      # metres: nearer than this somebody in plain view is shot at first (D1_SHOOT)
DOING = {'SUPER': 'super', 'LB': 'grenade', 'RB': 'punch', 'X': 'load', 'Y': 'swap', 'HEAVY': 'swap'}      # what the hands are at while the gun cannot shoot
class Told:
    """Who may be written about at all (lessons.agrees), asked for every three seconds."""
    def __init__(s, agrees): s.agrees = agrees; s.kept = {}
    def __call__(s, n):
        t = time.time(); k = s.kept.get(n)
        if k is None or t - k[0] > 3: k = s.kept[n] = t, bool(s.agrees(n))
        return k[1]
class Sheet:
    """One line a match in logs/play/matches.txt and in heads.txt: which switches were on, and for each test player skill, class, guns, kills and falls, against people apart, shots, hits, seconds from seeing somebody to the first shot. No names, of nobody, and of a person who has not said yes nothing at all, also not what the test players did against them. The line of a match that still runs is written again every 15 s, so that one is left when the program is ended."""
    def __init__(s, crew, crates, world, person, root=R, may=lambda n: True): s.may = may; s.ended = []; s.crew, s.crates, s.world, s.person, s.file = crew, crates, world, person, os.path.join(root, 'logs', 'play', 'matches.txt'); s.lock = threading.Lock(); s.why = ''; s.begin()
    def begin(s): s.match = s.crates.match; s.t0 = s.last = s.wrote = 0; s.P = {}; s.K = collections.Counter(); s.people = {}; s.base = None
    @staticmethod
    def on(): off = [x for x in SWITCHES if os.environ.get('D1_' + x) == '0']; w = os.environ.get('D1_WITS', 'skill'); return f'rules {w} | on: ' + (' '.join(x for x in SWITCHES if x not in off) or 'none') + (' | off: ' + ' '.join(off) if off else '')
    def seat(s, i): return s.crates.seats.get(s.crates.now, {}).get(i)
    def of(s, n): return s.P.setdefault(n, dict(shots=[0, 0], hits=[0, 0], first=([], []), duel=None, shot=None, kept=collections.Counter(), seen=0))
    def look(s, p, now, n, was):
        """Asked at every look of a fight; n: how often the trigger has gone, by the game's own count."""
        try:
            foe = p.foe
            if not s.may(s.seat(foe)): return
            all_ = (p.all_ or (0, {}))[1]; hp = all_[foe][4] if foe in all_ else None; a = s.of(p.n); w = int(bool(s.person(s.seat(foe))))
            with s.lock:
                if a['shot'] and now - a['shot'][0] > .4: a['shot'] = None
                if a['shot'] and a['shot'][1] == foe and hp is not None and hp < a['shot'][2] - .02: a['hits'][a['shot'][3]] += 1; a['shot'] = None
                if n is not None and was is not None and n > was:
                    a['shots'][w] += n - was; a['shot'] = (now, foe, 2 if hp is None else hp, w)
                    if a['duel'] != p.duel_at: a['duel'] = p.duel_at; a['first'][w].append(now - p.duel_at)
                if w and a['duel'] != p.duel_at and p.kept and now - a['seen'] < .5: a['kept'][p.kept] += now - a['seen']      # before the first shot of a fight against a person: what did the time go into?
                a['seen'] = now
                s.t0 = s.t0 or now; s.last = now
        except (KeyError, IndexError, TypeError, AttributeError) as e: s.fault(e)
    def fault(s, e):
        if repr(e) != s.why: s.why = repr(e); print('match line:', s.why, flush=True)
    def told(s, g, text):
        """The new lines of the server's log that holds our match."""
        if g != s.crates.now: return
        now = time.time(); ours = {p.n for p in s.crew}
        for m in re.finditer(r'GAME: seat (\d+) killed seat (\d+)', text):
            k, v = s.seat(int(m[1])), s.seat(int(m[2]))
            if k is None or v is None or k == v or not s.may(k) or not s.may(v): continue
            with s.lock:
                for n in (k, v): s.person(n) and s.people.setdefault(n, f'p{len(s.people) + 1}')
                s.K[k, 'K'] += 1; s.K[v, 'D'] += 1; s.K[k, 'KP'] += bool(s.person(v)); s.K[v, 'DP'] += bool(s.person(k)); s.t0 = s.t0 or now; s.last = now
                a = s.P.get(k)
                if k in ours and a and a['shot'] and a['shot'][1] == int(m[2]) and now - a['shot'][0] < 1.5: a['hits'][a['shot'][3]] += 1; a['shot'] = None
    def line(s):
        mid = lambda l: f'{sorted(l)[len(l) // 2]:.2f}' if l else '-'; bots = []
        for p in s.crew:
            a = s.P.get(p.n); k = s.K
            if not a and not k[p.n, 'K'] + k[p.n, 'D']: continue
            a = a or s.of(p.n); g = '/'.join(x.kind.replace(' ', '_') for x in p.guns); bots.append(f"skill {p.skill:g} {p.build.split(' |')[0]} {g} {k[p.n, 'K']}:{k[p.n, 'D']} people {k[p.n, 'KP']}:{k[p.n, 'DP']} shots {sum(a['shots'])}/{a['shots'][1]} hits {sum(a['hits'])}/{a['hits'][1]} first {mid(a['first'][0] + a['first'][1])}/{mid(a['first'][1])} of {len(a['first'][0]) + len(a['first'][1])}/{len(a['first'][1])} before {','.join(f'{q}_{v:.1f}' for q, v in a['kept'].most_common(4)) or '-'}")
        t = lambda x: time.strftime('%Y-%m-%d %H:%M', time.localtime(x)); return f"{t(s.t0)} | {s.world()} | {'alone' if s.crates.alone else 'teams'} | {s.last - s.t0:.0f} s | {s.on()} | people " + (' '.join(f"{x} {s.K[n, 'K']}:{s.K[n, 'D']}" for n, x in s.people.items()) or '-') + ' | bots (all/against people) ' + ' ; '.join(bots)
    def turn(s, now):
        """From the main loop, every few seconds."""
        try:
            if now < getattr(s, 'later', 0): return
            over = s.crates.match != s.match
            if s.t0 and (s.last - s.t0 >= 30 or s.K) and s.last > s.wrote and (over or now - s.wrote > 15):
                with s.lock: x = s.line()
                if over: s.ended.append(x + '\n'); print('MATCH', x, flush=True); b = s.base; s.begin(); s.base = b; x = None; over = False      # the next match counts for itself, also while the file is refused
            else: x = None
            if x or s.ended:
                s.later = now + 3; os.makedirs(os.path.dirname(s.file), exist_ok=True)
                if s.base is None:
                    try:
                        with patient.look(s.file, wait=.1) as h: s.base = h.read().splitlines(True)[-300:]
                    except FileNotFoundError: s.base = []      # refused is not gone: the matches before would be written over
                with open(s.file + '.new', 'w', encoding='utf-8') as h: h.write(''.join([*s.base, *s.ended]) + (x + '\n' if x else ''))
                patient.calm(os.replace, s.file + '.new', s.file, wait=.1); s.wrote = now; s.later = 0; s.base = [*s.base, *s.ended] if x or not s.ended else None; s.ended = []      # refused: once more in three seconds
            if over: s.begin()
        except Exception as e: s.fault(e)      # never the bots' trouble
def recall(name, l, crates):
    """The map's memory for all of these, and who writes into it when somebody falls. MEMORY=0: none. Copies from 8 on are tests: theirs is apart from the real one."""
    if os.environ.get('MEMORY') == '0' or not name: return None
    m = memory.Memory(name, os.path.join(R, 'logs', 'seq', 'mem') if min(p.n for p in l) >= 8 and not os.environ.get('BOT_MEMORY') else None); who = {p.n: p for p in l}
    for p in l: p.own = memory.Self(m, p.r); p.own.life(time.time(), getattr(p, 'team', 0))
    def fell(a, b, own=False):
        if min(who) >= 8: a, b = (min(who) if x == 1 else x for x in (a, b))      # the first test copy plays with the first account
        now = time.time(); k, v = who.get(a), who.get(b)
        if crates.supremacy and not own and (p := v.feet if v else k.lost[1] if k and k.lost and now - k.lost[0] < 4 else None): crates.crests.append((tuple(p), v.team if v else 1 - k.team, now))
        if own:                                                                              # over an edge, unless the feet were on the floor to the end (his own grenade)
            if v and v.stood and not v.stood[2]:
                v.count['over an edge'] += 1
                f = m.file[:-4] + '.falls'; os.makedirs(os.path.dirname(f), exist_ok=True); open(f, 'a').write('%.1f %.1f %.1f %s\n' % (*v.stood[1], v.mode)); v.g.edges(); print('player', v.n, 'fell from %.1f %.1f %.1f' % v.stood[1], flush=True)
            return
        person = a is not None and a not in who and (a > 6 or a == 1 and not os.environ.get('STAND_IN'))
        if k and k is not v: k.own.been(now, 'K', k.feet); k.anger.killed(now)
        if v and a != b:
            v.own.been(now, 'D', v.feet)
            if person and v.may(a) and v.lost and now - v.lost[0] < 5: m.write([('P', v.lost[1])])
    crates.fell = fell; print('remembers', m.matches, 'matches of', name, flush=True); return m
def news(name):
    """Changes with every 30 KB somebody has walked."""
    return sum(os.path.getsize(f) for f in glob.glob(os.path.join(R, 'logs', 'you', f'{name}-*.rec'))) // 30000
class Maps(squad.World):
    """Only which map it is."""
    def __init__(s, copies, name=None): s.copies, s.fixed, s.at, s.name, s.held = copies, name, {}, name, {}
    def load(s, name): s.name = name
if __name__ == '__main__': main()
