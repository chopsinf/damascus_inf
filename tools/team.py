# SPDX-License-Identifier: GPL-2.0-or-later
"""How three bots play as one team: everybody has a lane across the map, and whoever goes after an enemy arrives together with the others. The ideas and the distances are Project Tiger's (server/tools/bots/team.py, GPL-2.0-or-later); written
anew for our map of walked cells. Aim and movement are not touched: this only says WHERE to look for somebody next, and whether to run, walk or wait on the way.
D1_TEAMPLAY=0 (default): off. 1: both sides. t0, t1: only that side. Off because it did not show a gain: three runs of Clash on Twilight Gap, 27 Dec 2026, sides with it 48 kills, without 44."""
import json, math, os, threading
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); SHORT = 20; KEEP_OUT = 15; AHEAD = 20
def flat(a, b): return math.dist(a[:2], b[:2])
def length(w): return sum(math.dist(a, b) for a, b in zip(w, w[1:]))
def spawns(name):
    try:
        with open(os.path.join(R, 'server', 'data', 'places.json')) as f: return [tuple(q[:3]) for k, l in json.load(f).get(name, {}).items() if k.startswith('spawnpoint') for q in l]
    except (OSError, ValueError): return []
class Lane:
    def __init__(s, w, home, foe):
        s.w = w; s.long = length(w); d = (foe[0] - home[0], foe[1] - home[1]); n = math.hypot(*d) or 1
        s.side = sum((p[0] - home[0]) * d[1] - (p[1] - home[1]) * d[0] for p in w) / n / len(w)      # how far beside the straight line
        t = [0]; [t.append(t[-1] + math.dist(a, b)) for a, b in zip(w, w[1:])]; s.t = t
        s.view = max((flat(w[i], w[j]) for i in range(0, len(w), 3) for j in range(i + 6, len(w), 3) if flat(w[i], w[j]) > .96 * (t[j] - t[i])), default=0)      # the longest straight piece
    def on(s, p): return min(range(len(s.w)), key=lambda i: math.dist(s.w[i], p))
    def ahead(s, p, far=AHEAD):
        """The place on the lane so many metres further on. None: at its end."""
        i = s.on(p); return next((q for q, t in zip(s.w[i:], s.t[i:]) if t - s.t[i] >= far), s.w[-1] if s.long - s.t[i] > 5 else None)
def build(g, home, points, most=3):
    """Up to three ways from here to the other side of the map, well apart from each other; they end before the enemy's spawn: whoever stands in it meets nobody and turns the spawns round."""
    def cell(p): return next((j for r in (2, 5, 8) if (j := g.near(p, r)) is not None and j in g.walk), None)
    a = cell(home); points = [p for p in points if flat(p, home) > 25]
    if a is None or not points: return []
    far = sorted(points, key=lambda p: -flat(p, home))[:max(4, len(points) // 3)]; foe = b = None; far.sort(key=lambda p: sum(flat(p, q) for q in far))      # the heart of what lies farthest off, or the next one that can be walked to
    for foe in far[:6]:
        b = cell(foe)
        if b in g.good and g.way(a, b): break
        b = None
    if b is None: return []
    l = []; used = []
    for _ in range(most + 1):
        w = g.way(a, b, (lambda p: 5.0 if any(flat(p, q) < 8 for q in used) else 0) if used else None)
        if not w: break
        w = [g.cells[i].p for i in w]; new = not used or sum(min(flat(p, q) for q in used) for p in w) / len(w) > 5; k = len(w); used += w[k // 6:-(k // 6) or None][::3]
        while len(w) > 2 and flat(w[-1], foe) < KEEP_OUT: w.pop()
        if new and length(w) >= SHORT and (not l or length(w) < 2.2 * l[0].long): l.append(Lane(w, home, foe))
        if len(l) == most: break
    return l
class Team:
    """One mind for the bots of one side."""
    def __init__(s, name): s.points = spawns(name); s.home = None; s.lanes = []; s.busy = False; s.has = {}; s.push = None; s.lock = threading.Lock()
    def spawned(s, g, home):
        """The newest place one of us appeared at is home."""
        if s.busy or s.home and flat(s.home, home) < 15 and s.lanes: return
        s.busy = True; threading.Thread(target=s.work, args=(g, tuple(home)), daemon=True).start()
    def work(s, g, home):
        try:
            l = build(g, home, s.points)
            with s.lock: s.home, s.lanes, s.has = home, l, {}
        finally: s.busy = False
    def lane(s, n, kind, crew):
        """Whose lane is which: a sniper takes the longest view, a shotgun the way round the side, the others the middle; no two on one while another is free."""
        with s.lock:
            if not s.lanes: return None
            if n in s.has and s.has[n] in s.lanes: return s.has[n]
            used = [x for m, x in s.has.items() if m in crew and m != n]; c = [x for x in s.lanes if x not in used] or s.lanes
            s.has[n] = {'sniper': lambda: max(c, key=lambda x: x.view), 'shotgun': lambda: max(c, key=lambda x: abs(x.side))}.get(kind, lambda: min(c, key=lambda x: abs(x.side)))(); return s.has[n]
    def done(s, n):
        """At the end of the lane: next time another one."""
        with s.lock:
            old = s.has.pop(n, None)
            if old in s.lanes and len(s.lanes) > 1: s.lanes.remove(old); s.lanes.append(old)
    def pace(s, n, feet, target, now, going):
        """Going after an enemy, going: number -> place of everybody of us who does. The one far ahead walks, one who is nearly there while a friend is far behind waits a moment (5 s at most, counted from when it began)."""
        p = s.push
        if not p or now - p[2] > 4 or flat(p[0], target) > 25: p = s.push = [target, now, now]
        p[0], p[2] = target, now; d = {m: flat(q, target) for m, q in going.items() if flat(q, target) < 60}; me = flat(feet, target); behind = max(d.values(), default=me) - me
        if now - p[1] > 5 or len(d) < 2: return 'run'
        return 'hold' if me < 18 and behind > 20 else 'walk' if behind > 10 else 'run'
def on(team):
    v = os.environ.get('D1_TEAMPLAY', '0'); return v == '1' or v == f't{team}'
