# SPDX-License-Identifier: GPL-2.0-or-later
"""Behind cover (1 Jan 2027). Hurt and out of sight a bot stood with the sights up and the crosshair on where it had last seen him, straight through its own wall: a third of that time there was a wall within 3 m of the crosshair,
with a person behind cover 12 of 100 (logs/you, 48 times). People look at the way in, and a little about: 19 degrees beside the place he was last seen in the middle, a quarter of the time 77 and more.
  looks(p, now, feet) -> the point to look at; knows only what he knows: where somebody was last in sight, and the red on his radar (a direction and near or far, no more). D1_HIDE_LOOK=0: as before
  narrow(g, j)        -> is this cell on stairs, in a doorway or on another narrow way? Nobody hides there while there is another place: he stands in his own side's way. From the walked ground alone, so on every map. D1_HIDE_WAY=0: as before
Each map works it out while playing, a cell once. Tested by behindtest.py."""
import math, os, heapq; from squad import up, dist, wrap, HEAD
EYE = 1.68
NEAR = 3.0          # seconds the last sight of him, or red close by, keeps the gun up. Otherwise it is down: with the sights up the radar is dark
AGAIN = 1.5         # seconds: the way in is thought of anew, at most so often
TURN = .6           # radians: red from so far beside what he watches is somebody else, or he comes another way
LAST = 30           # metres of his way that are looked at, from here back
WAYS = 6            # metres added: what a place on a narrow way counts more than another one
STAIRS = 2.3        # metres: so near to stairs one is in the way of whoever wants to go up or down
def on(p, what): return os.environ.get(what) != '0'
def bearing(a, b): return math.atan2(b[1] - a[1], b[0] - a[0])
def openings(p, feet, q):
    """Where somebody from q would come into view: the far end of the last piece of his way that can be seen from here. And the same for another way in, if there is one."""
    g = p.g; C = g.cells; a, b = g.near(q, 6), g.near(feet, 3); out = []
    if a is None or b is None or a == b: return out
    for _ in range(2):
        shut = list(out); w = g.way(a, b, (lambda c: 25 if any(math.dist(c, o) < 3.5 for o in shut) else 0) if shut else None, 2500)
        if not w: break
        l = []; far = 0; was = feet
        for i in reversed(w):
            far += math.dist(was, C[i].p); was = C[i].p
            if far > LAST: break
            if far > 1.5: l.append(C[i].p)
        l = l[:: max(1, len(l) // 14)]; t = p.k.rays([(up(feet, EYE), up(c, 1.3)) for c in l]) if l else []; seen = None
        for c, x in zip(l, t):
            if x and seen: break      # the nearest piece that can be seen, and of that the far end
            if not x: seen = c
        if seen is None or any(math.dist(seen, o) < 3 for o in out): break
        out.append(tuple(seen))
    if not out:      # all of it is hidden: the longest open line, as when he waits anywhere
        v = p.view(feet)
        if v: out.append((v[0], v[1], v[2] - 1.3))
    return out
def looks(p, now, feet):
    """The way in he most likely takes, now and then the other one; red close by from elsewhere turns him there, after the time he needs for anything unexpected."""
    was = p.lost[1] if p.lost else None; m = p.behind
    if not on(p, 'D1_HIDE_LOOK') or was is None: return up(was, HEAD) if was else None
    if m is None or math.dist(m['feet'], feet) > 1.5 or m['seen'] != p.lost[0]:
        m = p.behind = dict(feet=tuple(feet), seen=p.lost[0], at=now, ways=openings(p, feet, was), i=0, till=now + p.r.uniform(1.2, 2.6), red=None, off=abs(p.r.gauss(0, .5)), red_at=-99, src=was)
    b = p.blip
    if b and b[2] and now - b[0] < .3:
        m['red_at'] = now; w = m['ways'][m['i']] if m['ways'] else was
        if abs(wrap(bearing(feet, b[1]) - bearing(feet, w))) > TURN:
            if m['red'] is None: m['red'] = now + p.react * p.r.uniform(1, 1.8)
        else: m['red'] = None
    elif now - m['red_at'] > 1.5: m['red'] = None
    if m['red'] and now > m['red'] and b and now - m['at'] > AGAIN:
        m['red'] = None; m['at'] = now; o = openings(p, feet, b[1]); m['ways'] = o or m['ways']; m['src'] = b[1]; m['i'] = 0; m['till'] = now + p.r.uniform(1.2, 2.6); p.count['behind cover: turned to the red'] += 1
    elif now > m['till']:
        m['off'] = abs(p.r.gauss(0, .5))
        if len(m['ways']) > 1 and not m['i'] and now - m['red_at'] > 1: m['i'] = 1; m['till'] = now + p.r.uniform(.6, 1.1)
        else: m['i'] = 0; m['till'] = now + p.r.uniform(1.2, 2.6)
    if not m['ways']: return up(was, HEAD)
    # a little beside it, to the open side: to the other one is the cover
    w = m['ways'][min(m['i'], len(m['ways']) - 1)]; a = bearing(feet, w) + math.copysign(math.pi / 2, wrap(bearing(feet, w) - bearing(feet, m['src']))); return (w[0] + math.cos(a) * m['off'], w[1] + math.sin(a) * m['off'], w[2] + 1.45)
def ready(p, now):
    """Is the gun up? Only while he may come any moment."""
    m = p.behind; return not on(p, 'D1_HIDE_LOOK') or p.lost is not None and now - p.lost[0] < NEAR or m is not None and now - m['red_at'] < NEAR / 2
def narrow(g, j):
    """On stairs or a steep way; or without this cell and those beside it the ground about it falls into two pieces that both lead on."""
    memo = g.__dict__.setdefault('narrow_', {}); v = memo.get(j)
    if v is not None: return v
    C = g.cells; p = C[j].p; v = False; about = {j}; q = [j]
    while q:
        i = q.pop()
        for k in C[i].out:
            if k not in about and k in g.good and math.dist(C[k].p, p) < 5: about.add(k); q.append(k)
    for i in about:
        if math.dist(C[i].p[:2], p[:2]) < STAIRS:
            for k in C[i].out:
                if k in about and math.dist(C[k].p[:2], p[:2]) < STAIRS + .2 and abs(C[k].p[2] - C[i].p[2]) > .35 * max(.5, math.dist(C[k].p[:2], C[i].p[:2])): v = True
    if not v:
        rest = {i for i in about if math.dist(C[i].p, p) > 1.1}; n = 0
        while rest:
            q = [rest.pop()]; size = 1; most = 0
            while q:
                i = q.pop(); most = max(most, math.dist(C[i].p, p))
                for k in C[i].out:
                    if k in rest: rest.discard(k); q.append(k); size += 1
            n += size >= 6 and most > 3.5
        v = n > 1
    memo[j] = v; return v
