# SPDX-License-Identifier: GPL-2.0-or-later
"""The place that decides each map, learnt from the matches of people alone (2 Jan 2027, the user: bots are to learn where to play, by themselves, from everybody). Out of the recordings in logs/play (lessons.py): no walls, no game, no names.
  box    where people win most gun fights and lose least, and both sides get to at about the same time
  posts  where they stood when they won there; look: where those stood whom they shot, so it can be seen from there for certain
  ways   how people ran from the start into it, runs close to each other are one way; secs and how many took it are theirs
Same form as server/data/control.json. brain.py takes these for a map nobody has described by hand, and of a described one only how often people take its ways.
learnmap.py [FOLDER ..] OUT=FILE      a map needs WINS won fights in its place and two people's matches, else it stays out"""
import bisect, collections, glob, json, math, os, re, sys
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path[:0] = [os.path.join(R, 'tools'), os.path.join(R, 'server')]
import lessons
NOT = {'grenade', 'super', 'melee', 'heavy', 'other'}; WINS, MATCHES, RUNS, HALF = 18, 2, 3, 13
dist = math.dist
def match(f):
    """One recording -> dict(map, mode, fights, runs, key). fights: [(a person won?, his place, the other's, a person lost?)]; runs: [(points a few metres apart, 10 a second before)] of people from the begin of a life on."""
    m, mode, alone, M, K = lessons.read(f); T = [t for t, _ in M]; F = []; L = []; last = {}; cur = {}
    if len(M) < 300: return None
    for t, a, b, w, _ in K:
        if a in ('-', b) or w in NOT: continue
        i = max(0, bisect.bisect(T, t + .01) - 1); d = next((M[j][1] for j in range(i, max(-1, i - 12), -1) if a in M[j][1] and b in M[j][1]), None)
        if d: F.append((a[0] == 'p', d[a][0], d[b][0], b[0] == 'p'))
    for t, d in M:
        for n, v in d.items():
            if n[0] != 'p': continue
            p, hp = v[0], v[1]
            if n not in last or dist(p, last[n][1]) > 12 or t - last[n][0] > 3 or last[n][2] <= 0 < hp: cur[n] = [(t, p)]; L.append(cur[n])
            elif hp > 0 and n in cur and t - cur[n][0][0] < 22: cur[n].append((t, p))
            last[n] = t, p, hp
    return dict(file=f, map=m, mode=mode, F=F, L=[l for l in L if len(l) > 20], key=(m, round(T[-1]), len(K), tuple(round(k[0]) for k in K[:10])))
def sq(p, c, r=HALF): return abs(p[0] - c[0]) < r and abs(p[1] - c[1]) < r and -3 < p[2] - c[2] < 4.5
def q_(l, f): l = sorted(l); return l[int(f * (len(l) - 1))]
def first(l, c):
    """Seconds after which a run is in that place, or None."""
    return next((t - moved(l) for t, p in l if sq(p, c, 9)), None)
def moved(l): return next((t for t, p in l if dist(p, l[0][1]) > .8), l[0][0])      # the game holds everybody at the start of a round
def thin(l, gap=6):
    o = [l[0]]
    for p in l[1:-1]:
        if dist(p, o[-1]) > gap: o.append(p)
    return o + [l[-1]] if dist(l[-1], o[-1]) > 1.5 or len(o) < 2 else o[:-1] + [l[-1]]
def apart(a, b):
    """How far two runs lie from each other at the most, looking along the first."""
    return max(min(dist(x, y) for y in b) for x in a)
def starts(L):
    """The two places rounds and matches begin from most: [(place, runs)]"""
    g = []
    for l in L:
        p = l[0][1]; x = next((x for x in g if dist(x[0], p) < 14), None); x[1].append(l) if x else g.append((p, [l]))
    g.sort(key=lambda x: -len(x[1])); a = g[0] if g else None; b = next((x for x in g[1:] if a and dist(x[0], a[0]) > 30), None); return [x for x in (a, b) if x]
def walked(name):
    """Is there ground somebody has walked on? Who jumps over a wall leaves points in the air, and a bot cannot go there. Without the map's ground: everything."""
    try: import ground; g = ground.load(name); C = collections.defaultdict(list); [C[int(g.cells[j].p[0] // 4), int(g.cells[j].p[1] // 4)].append(g.cells[j].p) for j in g.good]
    except Exception: return lambda p: True
    return (lambda p: any(dist(p[:2], c[:2]) < 3 and abs(p[2] - c[2]) < 2 for x in (-1, 0, 1) for y in (-1, 0, 1) for c in C[int(p[0] // 4) + x, int(p[1] // 4) + y])) if C else lambda p: True
def learn(D, ok=lambda p: True):
    """All matches of one map -> its entry, or a text saying why there is none."""
    F = [f for d in D for f in d['F']]; W = [(f[1], f[2]) for f in F if f[0]]; S = [f[2] for f in F if f[3]]; L = [l for d in D for l in d['L']]
    if len(D) < MATCHES: return f'{len(D)} match'
    if len(W) < WINS: return f'people won {len(W)} gun fights'
    B = starts(L)
    def fair(c):      # somebody's own doorstep is no place both fight for
        if len(B) < 2: return True
        a = [[x for x in (first(l, c) for l in b[1]) if x is not None] for b in B]; a = [q_(x, .25) if len(x) > 1 else None for x in a]
        if None in a: d = [dist(b[0], c) for b in B]; return min(d) > 18 and max(d) < 2.2 * min(d)
        return min(a) > 3 and abs(a[0] - a[1]) < 4.5
    C = sorted(((sum(sq(p, c) for p, _ in W) - .5 * sum(sq(p, c) for p in S), c) for c in {p for p, _ in W}), reverse=True); c = next((c for v, c in C if fair(c)), None)
    if c is None: return 'no place both sides reach at the same time'
    I = [(p, v) for p, v in W if sq(p, c)]
    if len(I) < WINS: return f'{len(I)} won fights in the best place'
    lo = [q_([p[k] for p, _ in I], a) - b for k, a, b in ((0, .06, 2), (1, .06, 2), (2, .04, 1.2))]; hi = [q_([p[k] for p, _ in I], a) + b for k, a, b in ((0, .94, 2), (1, .94, 2), (2, .96, 1.5))]; G = []
    for p, v in I:
        g = next((g for g in G if dist(g[0], p) < 4), None); g[1].append(v) if g else G.append((p, [v]))
    G.sort(key=lambda g: -len(g[1])); posts = []
    for p, V in G:
        l = []
        for v in V:
            if dist(v, p) < 6: continue
            g = next((g for g in l if dist(g[0], v) < 6), None); g[1].append(1) if g else l.append((v, [1]))
        l.sort(key=lambda g: -len(g[1]))
        if l and len(posts) < 8 and ok(p): posts.append(dict(p=[round(x, 1) for x in p], look=[[round(x, 1) for x in (*g[0][:2], g[0][2] + 1.6)] for g in l[:4]], cover=None, heal=None))
    if len(posts) < 3: return 'fewer than three places to stand'
    inb = lambda p: all(a - 1 <= x <= b + 1 for x, a, b in zip(p, lo, hi)); ways = []
    for b in B:
        N = []
        for l in b[1]:
            k = next((i for i, (t, p) in enumerate(l) if inb(p)), None)
            if k is None or l[k][0] - moved(l) > 18: continue
            r = thin([p for _, p in l[:k + 1]]); s = l[k][0] - moved(l); g = next((g for g in N if apart(r, g[0][0]) < 7 and apart(g[0][0], r) < 7), None); g.append((r, s)) if g else N.append([(r, s)])
        N.sort(key=lambda g: -len(g)); y = []
        for g in N[:5]:
            r, s = sorted(g, key=lambda x: x[1])[len(g) // 2]
            r = [p for p in r if ok(p)]      # a hole of more than 16 m in what is left: that was a jump, no way for everybody
            if len(r) > 1 and ok(r[-1]) and all(dist(u, v) < 16 for u, v in zip(r, r[1:])): y.append(dict(tag=f'way {len(y) + 1}', pts=[[round(x, 1) for x in p] for p in r], secs=round(s, 1), much=len(g)))
        ways.append(y)
    while len(ways) < 2: ways.append([])
    if sum(w['much'] for y in ways for w in y) < RUNS: return 'nobody seen running there from a start'
    return dict(box=[[round(x, 1) for x in lo], [round(x, 1) for x in hi]], posts=posts, ways=ways, learnt=len(I), matches=len(D))
STAY, NEAR = 5, 5      # seconds somebody stands there at least, metres that are still the same place
def stays(f):
    """Of one recording: [(place, seconds)] where a person stood within 4 m for STAY seconds and longer, while everybody could walk."""
    M = lessons.read(f)[3]; o = []; cur = {}; s0 = {}
    def end(n):
        x = cur.pop(n, None)
        if x and x[2] - x[1] >= STAY: o.append((x[0], x[2] - x[1]))
    for t, d in M:
        for n, v in d.items():
            if n[0] != 'p': continue
            if v[1] <= 0 or n in cur and (dist(cur[n][0], v[0]) > 4 or t - cur[n][2] > 1): end(n)
            if v[1] > 0: cur[n] = (cur[n][0], cur[n][1], t) if n in cur else (v[0], t, t)
    for n in list(cur): end(n)
    return o
def anchors(D, S, ok=lambda p: True, mid=None):
    """Where people hold: they stand there for a while, win from there and seldom fall there (the user, 2 Jan 2027: one holds, the others play around him). -> [dict(p, look, won, fell, stays, secs)], the best first, 12 m apart. mid: no further than 45 m from it, else it is a place to hide."""
    W = [(f[1], f[2], i) for i, d in enumerate(D) for f in d['F'] if f[0]]; L = [f[2] for d in D for f in d['F'] if f[3]]; B = [b[0] for b in starts([l for d in D for l in d['L']])]; near = lambda p, c: dist(p[:2], c[:2]) < NEAR and abs(p[2] - c[2]) < 2; C = []
    for c, _, _ in W:
        if not ok(c) or any(dist(c, b) < 20 for b in B) or mid and dist(c, mid) > 45: continue
        w = [(v, i) for p, v, i in W if near(p, c)]; s = [x for x in S if near(x[0], c)]; l = sum(near(p, c) for p in L)
        if len(w) >= 4 and len({i for _, i in w}) >= 2 and len(s) >= 3 and len(w) >= 2 * l: C.append((len(w) - l + .5 * len(s), c, w, l, s))
    C.sort(key=lambda x: -x[0]); o = []
    for v, c, w, l, s in C:
        if any(dist(c, x['p']) < 12 for x in o): continue
        g = []
        for q, _ in w:
            if dist(q, c) < 8: continue
            x = next((x for x in g if dist(x[0], q) < 6), None); x[1].append(1) if x else g.append((q, [1]))
        g.sort(key=lambda x: -len(x[1]))
        if g: o.append(dict(p=[round(x, 1) for x in c], look=[[round(x, 1) for x in (*x[0][:2], x[0][2] + 1.6)] for x in g[:4]], won=len(w), fell=l, stays=len(s), secs=round(q_([x[1] for x in s], .5), 1)))
        if len(o) == 4: break
    return o
def place(m):
    """The middle as it came with the program, for a map this PC knows too little of."""
    try:
        with open(os.path.join(R, 'server', 'data', 'control.json'), encoding='utf-8') as h: return json.load(h)[m]['box']
    except (OSError, ValueError, KeyError, TypeError): return None
def all_(files):
    """-> {map: its entry, or a text why there is none}. An entry with nothing but 'anchors': where people hold, on a map whose middle is known from elsewhere."""
    A = collections.defaultdict(list); had = set(); o = {}
    for f in files:
        try: d = match(f)
        except Exception: continue
        if d and d['key'] not in had: had.add(d['key']); A[d['map']].append(d)      # the same match may lie here twice
    for m, D in sorted(A.items()):
        ok = walked(m); e = learn(D, ok); b = place(m) or (e['box'] if isinstance(e, dict) else None); a = anchors(D, [x for d in D for x in stays(d['file'])], ok, [(x + y) / 2 for x, y in zip(*b)] if b else None) if b and len(D) >= MATCHES else []
        if a: e = dict(e, anchors=a) if isinstance(e, dict) else dict(anchors=a)
        o[m] = e
    return o
NAME = re.compile(r'[a-z][a-z0-9_]{2,39}')
def clean(d, maps=60):
    """What another PC says it has learnt, made anew: numbers in their places and nothing else. ValueError: not that."""
    def num(x, lo, hi):
        if isinstance(x, bool) or not isinstance(x, (int, float)) or not lo <= x <= hi: raise ValueError('number')
        return round(x, 1)
    def pt(p):
        if not isinstance(p, list) or len(p) != 3: raise ValueError('point')
        return [num(x, -3000, 3000) for x in p]
    def some(l, a, b):
        if not isinstance(l, list) or not a <= len(l) <= b: raise ValueError('list')
        return l
    if not isinstance(d, dict) or len(d) > maps: raise ValueError('maps')
    o = {}
    for m, e in d.items():
        if not NAME.fullmatch(m) or not isinstance(e, dict): raise ValueError('map')
        a = [dict(p=pt(x['p']), look=[pt(q) for q in some(x['look'], 1, 4)], won=int(num(x['won'], 1, 1e6)), fell=int(num(x['fell'], 0, 1e6)), stays=int(num(x['stays'], 1, 1e6)), secs=num(x['secs'], 0, 1e4)) for x in some(e.get('anchors', []), 0, 4)]
        if 'box' not in e and a: o[m] = dict(anchors=a); continue
        o[m] = dict(**(dict(anchors=a) if a else {}), box=[pt(x) for x in some(e.get('box'), 2, 2)], posts=[dict(p=pt(x['p']), look=[pt(q) for q in some(x['look'], 1, 4)], cover=None, heal=None) for x in some(e.get('posts'), 3, 8)], ways=[[dict(tag=f'way {i + 1}', pts=[pt(q) for q in some(w['pts'], 2, 40)], secs=num(w['secs'], 0, 60), much=int(num(w['much'], 0, 1e6))) for i, w in enumerate(some(y, 0, 5))] for y in some(e.get('ways'), 2, 2)], learnt=int(num(e.get('learnt'), WINS, 1e7)), matches=int(num(e.get('matches'), MATCHES, 1e6)))
    return o
def main():
    o = dict(x.split('=', 1) for x in sys.argv[1:] if '=' in x); a = [x for x in sys.argv[1:] if '=' not in x] or [os.path.join(R, 'logs', 'play')]; E = all_([f for d in a for f in sorted(glob.glob(os.path.join(d, '*.play.gz')))])
    for m, e in E.items(): print(f'{m:22}', e if isinstance(e, str) else f"{len(e['anchors'])} places to hold" if 'box' not in e else f"{len(e.get('anchors', ()))} places to hold, " + f"{e['learnt']} won fights in it out of {e['matches']} matches, {len(e['posts'])} posts, ways {[[(w['secs'], w['much']) for w in y] for y in e['ways']]}")
    if 'OUT' in o:
        with open(o['OUT'] + '.new', 'w', encoding='utf-8') as h: json.dump({m: e for m, e in E.items() if not isinstance(e, str)}, h, separators=(',', ':'))
        os.replace(o['OUT'] + '.new', o['OUT'])
if __name__ == '__main__': main()
