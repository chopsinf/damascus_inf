"""Lanes and timing of team.py without the game. teamtest.py [MAP..]: with maps, how many lanes from every fifth spawn and how long that takes."""
import sys, time, random; sys.path.insert(0, 'tools'); import ground, team
def maps(l):
    for m in l:
        g = ground.load(m); P = team.spawns(m); n = []; t = []
        for h in P[::5]: a = time.time(); L = team.build(g, h, P); t.append(time.time() - a); n.append(len(L)); assert all(x.long >= team.SHORT and x.ahead(x.w[0]) and x.ahead(x.w[-1]) is None for x in L)
        print(f'{m:26} spawns {len(P):3} lanes', n, f'slowest {max(t, default=0):.2f} s', flush=True)
def timing():
    t = team.Team('x'); far, near = (0, 0, 0), (30, 0, 0); to = (45, 0, 0)
    assert t.pace(1, near, to, 10.0, {1: near, 2: far}) == 'hold' and t.pace(2, far, to, 10.1, {1: near, 2: far}) == 'run'; assert t.pace(1, near, to, 14, {1: near, 2: far}) == 'hold'
    assert t.pace(1, near, to, 15.5, {1: near, 2: far}) == 'run', 'five seconds at most'; assert t.pace(1, near, to, 30, {1: near}) == 'run', 'alone'
    assert t.pace(1, (20, 0, 0), to, 50, {1: (20, 0, 0), 2: (5, 0, 0)}) == 'walk'
    W = [[(i * 2, y, 0) for i in range(30)] for y in (0, 20, -40)]; t.lanes = [team.Lane(w, (0, 0, 0), (60, 0, 0)) for w in W]
    a, b, c = t.lane(1, 'shotgun', {1, 2, 3}), t.lane(2, 'sniper', {1, 2, 3}), t.lane(3, 'fusion', {1, 2, 3}); assert len({id(a), id(b), id(c)}) == 3 and a.w is W[2]; assert t.lane(1, 'shotgun', {1, 2, 3}) is a
    t.done(1); assert 1 not in t.has; print('team test: pass')
timing(); maps(sys.argv[1:])
