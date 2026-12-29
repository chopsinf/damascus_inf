"""The test players' decisions (tools/squad.py) and their knowledge of maps (tools/paths.py), checked without the game."""
import sys, os, math, random, tempfile; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import squad, paths
from squad import Mind, Team
def mind(me=0, team=None, skill=3, style='slayer', special=0, seed=1): m = Mind(me, team or Team(), skill, random.Random(seed), style); m.special = special; m.born(); return m
def run(m, t0, secs, **k):
    o, t = [], t0
    while t < t0 + secs: o.append(m.think(t, k.get('feet', (0, 0, 0)), k.get('friends', {}), k.get('seen', {}), k.get('near', {}), k.get('teams', (1, 1)))); t += .08
    return o
share = lambda f, n=200: sum(bool(f(i)) for i in range(n)) / n
def noticed(skill, at, face=0.0, speed=0.0, seed=1, secs=6.0):
    """How long until somebody standing at a place in plain view is noticed; None: never."""
    p = squad.Player(99, None, {}, skill, 0, None); p.r = random.Random(seed); p.mind = mind(skill=skill, seed=seed); p.face = face; p.speed = lambda k: (speed, 0, 0)
    return next((i * .08 for i in range(int(secs / .08)) if 5 in p.notice(100 + i * .08, (0, 0, 0), {5: at})), None)
mid = lambda l: sorted(l)[len(l) // 2]
assert noticed(3, (-20, 0, 0)) is None and noticed(5, (-20, 1, 0)) is None, 'nobody has eyes in the back of the head'
assert noticed(3, (-4, 0, 0), speed=6) is not None, 'but steps close behind are heard'
T = {k: mid([noticed(k, (18, 0, 0), seed=x) for x in range(60)]) for k in (1, 2, 3, 4, 5)}; assert T[1] > T[2] > T[3] > T[4] > T[5] and .5 < T[3] < 1.1 and T[5] > .25, f'noticing takes a person that long: {T}'
assert mid([noticed(3, (14, 11, 0), seed=x) for x in range(60)]) > T[3] * 1.3, 'later at the edge of the picture'
o = run(mind(seed=3), 100, 14, near={5: (6, 0, 0)}); late = [x['mode'] for x in o if x]; assert set(late[:60]) <= {'corner', 'ambush'} and not set(late[-30:]) & {'corner', 'ambush'}, 'nobody chases a dot on the radar for ever'
o = run(mind(), 100, .3, seen={5: (80, 0, 0)}); assert o[-1]['mode'] == 'support' and not any(x['fire'] for x in o), 'far beyond the guns: closer first'
t = Team(); m = mind(team=t); o = run(m, 100, 2, seen={5: (20, 0, 0)}); first = next(i for i, x in enumerate(o) if x['fire']) * .08; assert first >= .25 and o[0]['mode'] == 'fight', 'nobody shoots the moment they have noticed somebody'
assert 3 <= sum(x['fire'] for x in o) <= 6 and {x['strafe'] for x in o} == {1, -1}, 'shots in rhythm, and moving'
o = run(m, 102, .5); assert o[-1]['mode'] in ('hold', 'cover') and o[-1]['aim'], 'just out of sight: hold the corner'
f = mind(1, t); o = run(f, 102.1, .1); assert o[-1]['mode'] == 'support' and o[-1]['place'], 'a friend hears the call and comes'
def after(i, style):
    t = Team(); m = mind(team=t, style=style, seed=i); run(m, 100, 1, seen={5: (20, 0, 0)}); return [x["mode"] for x in run(m, 101.1, 9.5)]
runs = [after(i, 'slayer') for i in range(100)]; assert .1 < sum('hunt' in r for r in runs) / 100 < .7 and sum('move' in r for r in runs) > 20, 'not always straight in after them'
assert sum('hunt' in after(i, 'anchor') for i in range(100)) < sum('hunt' in after(i, 'flanker') for i in range(100)), 'styles differ'
rush = lambda style, hp, foe, seen, teams=(3, 3): share(lambda i: (lambda m: (setattr(m, 'hp', hp), m.foe_hp.update({5: foe}), run(m, 110, .3, seen=seen, teams=teams))[2][-1]['go'] == seen[5])(mind(style=style, seed=i)))
assert rush('slayer', 2, 2, {5: (15, 0, 0)}) < .3, 'a healthy enemy is not rushed'; assert rush('flanker', 2, .5, {5: (11.5, 0, 0)}) > .4, 'a hurt one more often is'; assert rush('slayer', 2, 2, {5: (15, 0, 0), 6: (16, 4, 0)}) < .1, 'nobody runs into two'
t = Team(); t.bodies[5] = (109, (30, 0, 0)); o = run(mind(team=t), 110, .3, teams=(3, 2)); assert o[-1]['mode'] == 'guard' and o[-1]['place'] == (30, 0, 0), 'one down: watch the body, they come for it'
assert rush('flanker', 2, .5, {5: (24, 0, 0)}) < .15, 'nobody runs after a hurt one far away'
m = mind(); o = run(m, 110, 1.5, seen={5: (4, 0, 0)}); assert m.gun == 0 and not any('Y' in x['press'] for x in o), 'no shells: the shotgun stays away'
m = mind(special=4); o = run(m, 110, 1.5, seen={5: (4, 0, 0)}); assert m.gun == 1 and any('Y' in x['press'] for x in o), 'near, with shells: the shotgun'
m = mind(); o = run(m, 110, 1, seen={5: (6, 0, 0)}); assert o[-1].get('away'), 'they come close: give ground'
m = mind(); o = run(m, 110, .6, seen={5: (2.5, 0, 0)}); assert not any('RB' in x['press'] for x in o), 'no punch at somebody healthy while there are rounds in the gun'
m = mind(); m.foe_hp[5] = .6; o = run(m, 110, .6, seen={5: (2.5, 0, 0)}); assert any('RB' in x['press'] for x in o), 'a punch to finish'
m = mind(special=4, style='anchor'); o = run(m, 110, 1.8, seen={5: (40, 0, 0)}); assert m.gun == 1 and any(x['fire'] for x in o), 'far: the sniper'; o = run(m, 112, 1.5, seen={5: (12, 0, 0)}); assert m.gun == 0, 'close: not the sniper'
m = mind(); m.cover = (3, 3, 0); o = run(m, 110, .5, seen={5: (20, 0, 0), 6: (22, 5, 0)}); assert o[-1]['mode'] == 'back off' and o[-1]['go'] == (3, 3, 0), 'alone against two: to cover'
def peeks(i): m = mind(seed=i, style='anchor'); m.cover = (3, 3, 0); return any(x['mode'] == 'back off' for x in run(m, 110, 4, seen={5: (22, 0, 0)}, friends={1: (2, 0, 0)}))
assert share(peeks, 60) > .5, 'shoot a few times, then out of sight'
close = [(lambda o: o[-1]['mode'])(run(mind(seed=i), 110, .3, near={5: (8, 0, 0)})) for i in range(100)]; assert 4 < close.count('corner') < 60 and close.count('ambush') > 40, 'on the radar: more often wait than run round the corner'
m = mind(); m.mag[0] = 2; o = run(m, 110, .3); assert 'X' in o[0]['press'], 'nobody about: reload'
t = Team(); t.fallen[1] = (109, (10, 0, 0)); m = mind(team=t); o = run(m, 110, .2, teams=(1, 2)); assert o[-1]['mode'] == 'revive' and o[-1]['go'] == (10, 0, 0); o = run(m, 110.3, .2, feet=(9, 0, 0), teams=(1, 2)); assert o[-1]['hold'], 'pick up a friend'
t = Team(); t.fallen[1] = (109, (10, 0, 0)); t.spots[5] = (109.5, (12, 0, 0)); m = mind(team=t); o = run(m, 110, .2, teams=(1, 2)); assert o[-1]['mode'] != 'revive', 'not under their noses'
m = mind(); m.cover = (3, 3, 0); m.hp = .5; m.hurt = 110; o = run(m, 110, .3, seen={5: (20, 0, 0)}); assert o[-1]['mode'] == 'back off'; o = run(m, 110.7, .3); assert o[-1]['mode'] == 'heal' and o[-1]['go'], 'badly hurt: break off and heal'
a, b = [sum(x['fire'] for x in run(mind(skill=k), 110, 3, seen={5: (20, 0, 0)})) for k in (1, 5)]; assert b > a, 'skill tells'
t = Team(); t.agree(100, random.Random(1)); p = t.plan; t.won = False; assert all((setattr(t, 'plan', p), setattr(t, 'won', False), t.agree(200 + 20 * i, random.Random(i)), t.plan != p)[3] for i in range(20)), 'what lost is not done again'
assert len({(lambda t: (t.agree(100, random.Random(i)), t.plan)[1])(Team()) for i in range(40)}) == 4, 'every plan comes up'
# a small map: two rooms, a wall between them with a gap at one end, and a way round that the enemy does not see
D = paths.D; paths.D = tempfile.mkdtemp()
with open(os.path.join(paths.D, 't.nav'), 'w') as o:
    P = [(x, y) for y in range(0, 21) for x in range(0, 31) if not (x == 15 and 0 < y < 20)]; N = {p: i for i, p in enumerate(P)}; o.writelines(f'p {x} {y} 0\n' for x, y in P)
    o.writelines(f'e {N[p]} {N[q]} 0\n' for p in P for q in ((p[0]+1, p[1]), (p[0]-1, p[1]), (p[0], p[1]+1), (p[0], p[1]-1)) if q in N)
    for p in P:
        if p[0] % 3 == 0 and p[1] % 3 == 0: o.write(f"v {N[p]} {' '.join(str(N[q]) for q in P if q[0] % 3 == 0 and q[1] % 3 == 0 and q != p and (p[0] - 15) * (q[0] - 15) >= 0)}\n")
w = paths.Paths('t'); w.out.close(); e = lambda x, y: (x, y, squad.EYE); L, way = w.way(e(2, 10), e(28, 10)); assert way and any(abs(p[1] - y) < .1 for p in way for y in (0, 20)) and L > 30, 'round the wall'
assert w.way(e(2, 10), (200, 0, 0)) is None; p = w.post(e(2, 10), e(28, 10), (5, 40), [], random.Random(1)); assert p is None or w.nearest(e(28, 10)) in w.sees[w.nearest(p)], 'a place that looks at them'
i = w.add((100, 100, 5), None, False); j = w.add((101.2, 100, 3.5), i, False); assert j in w.e[i] and i not in w.e[j], 'a drop is no way up'; j = w.add((104, 100, 3.5), j, False); assert not any(math.dist(w.p[j], w.p[x]) > 2.5 for x in w.e[j]), 'no way through what lies between two far points'; assert w.lines(e(3, 3), e(28, 10), 4, random.Random(1)), 'something to watch'; w.begun((1, 1, 0)); w.begun((29, 1, 0)); assert w.odd(w.close(e(15, 0))) == 0 and w.odd(w.close(e(3, 19))) > .5, 'the arena is what lies between the starts'; w.died(e(15, 0)); q = w.way(e(2, 2), e(28, 2)); assert q and min(p[1] for p in q[1] if p[0] == 15) == 20, 'not where somebody fell'; assert paths.Paths('t').deadly, 'and they remember'; paths.D = D
print('squad test: pass')
