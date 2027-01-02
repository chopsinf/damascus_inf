# SPDX-License-Identifier: GPL-2.0-or-later
"""The joint between what a bot perceives and what its hands do (31 Dec 2026). Whom he sees, he fights with hands.py; everything else is still thought by Player.search() as before.
Player.tick() asks:  aim, h, jump, run, fire, press = s.brain.decide(now, feet, all_, seen, foes, pals, T, floor).  D1_HANDS=0: the old duel(); D1_HAND=0: the new hands with the old steadiness.
Measured without the game against somebody who plays like the very good people who had beaten the bots 15:0 to 15:2, two of him against three bots of skill 4, 300 rounds each: with it 17 of 100 rounds won (+-2), before 9 (+-2)."""
import collections, math, os
import json, threading, time
import medic, team, hands, behind
from squad import up, step, HEAD, EYE
START = os.environ.get('D1_START') != '0'      # D1_START=0: away from the start as before 31 Dec 2026
PEEK = os.environ.get('D1_PEEK') != '0'      # D1_PEEK=0: whoever holds the place stands at his post without stepping back behind its edge
FILM = os.environ.get('D1_FILM_WAYS') != '0'      # the ways in as often as good players go them on film (control.json, much), and the first two of a team at posts inside (1 Jan 2027). Tried and worse: the third one in from another side (86 rounds won, 138 lost), a long look from the door before going in. D1_FILM_WAYS=0: as before
MATES = os.environ.get('D1_MATES') != '0'      # in modes with rounds the place counts for bots beside a person too; until 1 Jan 2027 they only went along with him. D1_MATES=0: as before
ADAPT = os.environ.get('D1_ADAPT') != '0'      # where we fell in this match, and in the matches before, counts when a way in and a post are chosen (2 Jan 2027: 78 of 147 falls of one evening at the same five places). D1_ADAPT=0: as before
UP = .6 if os.environ.get('D1_BRIDGE') != '0' else 0      # in so many rounds one of a team holds a place above the middle from the start on ('hold' in control.json: the bridges of The Burning Shrine). Two people there in 11 matches: 18 of 100 of their time and 24 of 147 kills from it, the bots 5 and none (the user, 2 Jan 2027: "holding bridge, hasnt happened yet"). D1_BRIDGE=0: nobody
PLANS = os.environ.get('D1_PLANS') != '0'      # D1_PLANS=0: in rounds everybody always goes for the middle. Since 2 Jan 2027 a team decides (the user: nobody runs there blindly; watched: two very good players on film): in, wait at its edge, or another way round; what won is done again, what lost is not
CONTROL = os.environ.get('D1_CONTROL') != '0'      # D1_CONTROL=0: nobody sets out for the place that decides the map
HELD_FOR = 1.7      # the game lets nobody go so long at the start of a round
HELD, AWAY = 5, 7      # seconds the game may hold everybody still at the start; seconds of nothing but running once it lets go
NEARLY = .7      # of 2.0: an enemy who is nearly down
dist = math.dist
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); BOOK = {}
LEARN = os.environ.get('D1_LEARN_MAP') != '0'      # D1_LEARN_MAP=0: only the places that came with the program
MINE = {'at': -99, 'of': {}, 'd': {}, 'a': {}, 'with': {}}
def learnt(world):
    """What learnmap.py made of the matches on this PC (logs/play/control.json) and, on a star, of everybody's there (star-control.json, logbox.py taught()): the one from more fights. Looked at again at most every 20 s."""
    now = time.monotonic()
    if now - MINE['at'] > 20:
        MINE['at'] = now
        for name in ('control.json', 'star-control.json'):
            f = os.path.join(R, 'logs', 'play', name)
            try:
                of = os.path.getmtime(f)
                if of == MINE['of'].get(name): continue
                with open(f, encoding='utf-8') as h: d = json.load(h); MINE['d'][name] = {m: e for m, e in d.items() if 'box' in e and len(e['box']) == 2 and e['posts'] and any(e['ways'])}; MINE['a'][name] = {m: e['anchors'] for m, e in d.items() if e.get('anchors')}; MINE['with'] = {}
                MINE['of'][name] = of; MINE['said'] = set()
            except (OSError, ValueError, KeyError, TypeError, AttributeError): pass
    return max((d[world] for d in MINE['d'].values() if world in d), key=lambda e: e.get('learnt', 0), default=None)
def held(world, B):
    """The same with the places above or beside the middle where one of a team holds while the others play around him ('hold': which of the posts). Said by the user for a map: those. Else where people stand, win and seldom fall (learnmap.py anchors()), from more fights: what came along, this PC's or the star's."""
    if not B: return B
    x = MINE['with'].get(world)
    if x and x[0] is B: return x[1]
    o = B
    if not B.get('hold'):
        A = max([B.get('anchors') or [], *(d[world] for d in MINE['a'].values() if world in d)], key=lambda a: sum(x['won'] for x in a)); n = len(B['posts'])
        if A: o = dict(B, posts=[*B['posts'], *(dict(p=x['p'], look=x['look'], cover=None, heal=None, won=x['won'], anchor=True) for x in A)], hold=[*range(n, n + len(A))])
    MINE['with'][world] = B, o; return o
def control(world):
    """The place that decides this map: dict(box, posts, ways), or None. Where the user has said which place that is (server/data/control.json, no 'learnt' in it), that holds, whatever a sum says: on Last Exit people win most where they wait for bots, 23 m from it (2 Jan 2027). Elsewhere this PC's own matches, where nothing came along or they hold twice as many fights: what comes along was worked out with the walls and is there sooner."""
    if not BOOK:
        try:
            with open(os.path.join(R, 'server', 'data', 'control.json'), encoding='utf-8') as f: BOOK.update(json.load(f))
        except (OSError, ValueError): BOOK['-'] = None
    a = BOOK.get(world)
    if not LEARN or a and 'learnt' not in a: LEARN and learnt(world); return held(world, a)
    b = learnt(world); o = b if b and (not a or b.get('learnt', 0) >= 2 * a['learnt']) else a
    if o and world not in MINE.setdefault('said', set()): MINE['said'].add(world); print(f"the middle of {world}: learnt from {o['learnt']} fights people won, {'from matches on this PC or its star' if o is b else 'came with the program'}", flush=True)
    return held(world, o)
def fade(now, t): return .8 ** (max(0, now - t) / 45)      # a fall of a round ago counts nearly whole, one of five minutes ago a quarter
def heat(T, now, q, r=5):
    """How often we fell there lately, near falls more than far ones."""
    return sum(fade(now, t) * math.exp(-(dist(p[:2], q[:2]) / r) ** 2) for t, p, _, _ in getattr(T, 'scars', ()) if abs(p[2] - q[2]) < 3.5) if ADAPT else 0
def off(q, L):
    """Metres from a place to a line of points, on the same floor."""
    o = 99
    for a, b in zip(L, L[1:] or L):
        v = [y - x for x, y in zip(a, b)]; n = sum(x * x for x in v); k = min(1, max(0, sum((z - x) * y for x, y, z in zip(a, v, q)) / n)) if n else 0; c = [x + k * y for x, y in zip(a, v)]
        if abs(c[2] - q[2]) < 3.5: o = min(o, dist(c[:2], q[:2]))
    return o
def burnt(T, now, w, m=None):
    """How badly a way in has gone for us: falls on it and falls after taking it, and a little what is remembered from other matches. 0: nothing known against it."""
    if not ADAPT: return 0
    o = sum(fade(now, t) * (.5 * (off(p, w['pts']) < 4.5) + .5 * (tag is not None and tag == w.get('tag'))) for t, p, _, tag in getattr(T, 'scars', ())); return o + (.8 * sum(max(0, -m.value(q)) for q in w['pts']) / len(w['pts']) if m else 0)
class Hold:
    """One for each side: by which way they go to that place in this round, and who stands where in it."""
    def __init__(s): s.key = None; s.way = None; s.posts = {}; s.lock = threading.Lock(); s.last = None; s.high = None; s.up = False; s.post = None; s.again = -99; s.plan = 'in'; s.book = {}; s.m = s.round = None; s.foes = s.most = 0; s.push = -99; s.met = s.there = 0; s.wait = 12; s.none = s.result = None
class Brain:
    """One for each Player."""
    near = False      # is somebody known close by? Then the sight goes up while walking (hands.py)
    def __init__(s, p): s.p = p; s.hands = hands.Hands(p); s.hands.fit(); s.reset(0)
    def reset(s, now):
        """A new life."""
        s.cover = None; s.cover_at = -9; s.fought = -99; s.near = False; s.far = 0; s.born = None; s.at_ = None; s.first = None; s.k = 0; s.goal = None; s.spot = None; s.mine = Hold(); s.corner_ = -9, None, (0, 0, 0); s.hands.reset(now)
    def decide(s, now, feet, all_, seen, foes, pals, T, floor):
        """-> aim (a point or None), h (direction to walk or None), jump, run, fire, press"""
        p = s.p; press = []; s.sees = bool(seen); START and s.starts(now, feet, T); s.far = 0; s.near = any(now - t < 3 and dist(q, feet) < 30 for t, q in list(T.seen.values())); p.calm = False; reach = s.hands.reach(); near = {i: q for i, q in seen.items() if dist(q, feet) < reach}
        PLANS and s.watch(now, T, seen)
        if near: s.hands.higher(now); return s.fight(now, feet, near, pals, floor, press)
        if p.mode == 'fight': p.legs.stop()
        aim, h, jump, run = s.calm(now, feet, pals, T, floor, press); jump = s.hands.moves(now, feet, h, jump, run, floor, press); return aim, h, jump, run, False, press
    def focus(s, seen):
        """Whom the friends are shooting at: two guns on one."""
        c = collections.Counter(q.foe for q in s.p.crew or () if q is not s.p and q.team == s.p.team and not s.p.alone and q.alive and q.mode == 'fight' and q.foe in seen); return s.p.mad if s.p.mad in seen else c.most_common(1)[0][0] if c else None
    def fight(s, now, feet, seen, pals, floor, press):
        p = s.p; foe = min(seen, key=lambda i: dist(seen[i], feet)); q = seen[foe]; his = p.bars.get(foe, 2)
        if now - s.fought > 2: s.cover = None; s.cover_at = now - .5
        s.fought = now
        if p.hp < 1.07 and now - s.cover_at > .6: s.cover_at = now; j = p.nook(feet, q); s.cover = j if j is not None and dist(p.g.cells[j].p, feet) < 7 else None      # known before it is needed
        p.mode = 'fight'; more = len(pals) and sum(dist(x, q) < 25 for x in pals.values()) >= len(seen)
        aim, h, jump, fire = s.hands.fight(now, feet, seen, floor, press, way_out=p.g.cells[s.cover].p if s.cover is not None else None, focus=s.focus(seen), close=his < NEARLY or bool(more) and p.hp > 1.2)
        return aim, h, jump, False, fire, press
    def calm(s, now, feet, pals, T, floor, press):
        """Nobody in sight: cover when hurt, else Player.search(); hit by somebody not seen: turn there. Where he stands and waits, the hands have gun and crosshair ready."""
        p = s.p; aim, jump, run = None, 0, False
        if p.hp < (1.6 if p.mad is None else .7) and not ('brave' in p.w and T.down and medic.rather(p, now, feet, T, pals)) and (p.hurt > now - 9 or p.hp < 1.0 or p.mode == 'hide') and not p.stands(now, feet) and not p.needed(now, feet) and (p.hide is not None or p.cover_now(now, feet)): p.mode = 'hide'; h, jump, run = (None, 0, False) if p.tucked(now, feet) else p.travel(now, feet, p.hide, floor); aim = behind.looks(p, now, feet) if h is None else None; p.load(now, press)
        elif CONTROL and (a := s.holds(now, feet, pals, T, floor, press)): return a
        elif START and (a := s.away(now, feet, pals, T, floor)): return a
        else: aim, h, jump, run = p.search(now, feet, T, pals, floor, press)
        if p.alarm and p.react * .8 < now - p.alarm[2] and now - p.alarm[0] < 2.2 and not p.legs.leap and not (p.mode == 'hide' and (h is not None or p.hid)):
            aim = up(step(feet, p.alarm[1], 14), 1.3); run = False; p.mode = 'shot'; p.count['turned to the shots'] += 1
            if h is None: h = p.aside(now, feet, p.alarm[1])
        if p.mode == 'follow' and p.lost and .6 < now - p.lost[0] < 4 and now > p.busy and now > p.sup and s.hands.charged(1) and now > s.hands.nade and 8 < dist(p.lost[1], feet) < 24:      # about to go in there: a grenade first
            s.hands.nade = now + (p.r.uniform(6, 15) if p.r.random() < s.hands.k.wit else 3)
            if s.hands.nade > now + 5: q = p.lost[1]; press.append('LB'); p.thrown = now; p.busy = now + .9; p.count['grenades after him'] += 1; s.lead = (q[0], q[1], q[2] + .4 + dist(q, feet) * .06)
        if s.lead and now - p.thrown < .45: return s.lead, h, 0, False
        s.lead = None
        s.far = dist(feet, p.lost[1]) if p.mode in ('watch', 'hide') and p.lost else dist(feet, p.blip[1]) if p.mode in ('listen', 'red') and p.blip and aim else 0
        if p.mode == 'hide' and aim and behind.on(p, 'D1_HIDE_LOOK'): g = p.guns[p.gun]; s.hands.scope = behind.ready(p, now) and g.kind not in ('sniper', 'shotgun', 'rocket') and s.far > g.sights
        if aim and s.far and p.mode in ('watch', 'listen', 'guard', 'stand', 'shot'): aim = s.hands.ready(now, feet, aim, s.far, press) or aim
        return aim, h, jump, run
    def starts(s, now, feet, T):
        """At the start of a round, and back after a fall. The game holds everybody still there, 1.7 s from the second round on: the walking took that for being stuck, broke out in some direction and struck good ground off (people were 25 m away after 2.8 s, bots after 5.5). So nobody is stuck before he has moved once, and what was known of the round before is over."""
        p = s.p; c = p.crates; r = (c.now, c.round_at) if c and c.rounds else None; new = s.at_ is None or dist(s.at_[:2], feet[:2]) > 14 or s.first and s.first[0] != r and dist(feet, s.at_) < .5 and T.start and dist(T.start, feet) < 12; s.at_ = tuple(feet)
        if new:
            s.born = [now, tuple(feet), None]; s.first = [r, None]; p.wait = 0; p.lost = p.blip = p.alarm = p.hide = None; p.legs.stop()
            if r and c.round_at: [T.seen.pop(i, None) for i, (t, _) in list(T.seen.items()) if t < max(c.round_at, now - 1)]
        b = s.born
        if b and b[2] is None:
            if dist(b[1], feet) > .6: b[2] = now
            elif now - b[0] < HELD: p.post = (now, feet); p.stuck = 0; p.camp_at = (now, feet); p.break_ = p.out = p.line = p.quest = None; l = p.legs; l.mark = None; l.back = None; l.been.clear()
    def away(s, now, feet, pals, T, floor):
        """The first seconds: run. No waiting for the others, no ammunition, no place to stand, until somebody is met or shot at. In rounds one goal for the whole team, 25 to 45 m off, towards the others' side; in the other modes to what the mode wants, else the same. -> aim, h, jump, run or None"""
        p = s.p; b = s.born; c = p.crates
        if not b or now - (b[2] or now) > AWAY or b[2] is None and now - b[0] > HELD or s.sees or p.hurt > b[0] or p.alarm or T.down and p.crates and p.crates.revives or p.blip and p.blip[2] and now - p.blip[0] < 1.5 or any(t > b[0] and now - t < 4 and dist(q, feet) < 35 for t, q in list(T.seen.values())) or p.wish(now, feet, T, pals) is not None: return None
        if c and not c.rounds and (p.duty(now, feet, pals) is not None or p.rifting(now, feet) or p.zone(now, feet, pals)): p.wait = 0; return None
        P = p.g.cells; j = s.first[1]
        if j is None:
            L = getattr(T, 'first', None); G = p.g.goals
            if not (c and c.rounds) or not L or L[0] != s.first[0] or dist(L[2], feet) > 14: q = s.forward(feet, G, T, now); L = s.first[0], q, tuple(feet); T.first = L if c and c.rounds else getattr(T, 'first', None)
            if L[1] is None: return None
            O = [x.brain.first[1] for x in p.crew or () if x is not p and x.team == p.team and x.brain and x.brain.first and x.brain.first[1] in P]; l = [i for i in G if dist(P[i].p, P[L[1]].p) < 9 and all(dist(P[i].p, P[o].p) > 2.5 for o in O)]; j = s.first[1] = min(l, key=lambda i: dist(P[i].p, P[L[1]].p)) if l else L[1]; p.count['away from the start'] += 1
        if dist(P[j].p, feet) < 2.5: b[2] = -99; p.legs.stop(); return None      # there: from here on everybody thinks for himself
        p.mode = 'look'; h, jump, run = p.travel(now, feet, j, floor); return None, h, jump, run
    def forward(s, feet, G, T=None, now=0):
        """A place people go to, 25 to 45 m away, nearer to where the others begin than this one is."""
        p = s.p; P = p.g.cells; S = team.spawns(p.g.name); E = max(S, key=lambda q: dist(q, feet), default=None); c = p.r.sample(sorted(G), min(160, len(G))); L = p.g.lane or {}
        def worth(j): q = P[j].p; d = dist(q, feet); return min(P[j].n, 30) / 10 + 4 * p.g.trust * L.get(j, 0) - abs(d - 34) / 6 + ((dist(feet, E) - dist(q, E)) / 8 if E else 0) + p.r.uniform(0, 1.5) - 2.5 * heat(T, now, q)
        v = {j: worth(j) for j in c if 18 < dist(P[j].p, feet) < 55}; i = p.g.near(feet, 3); o = {}
        for j in sorted(v, key=v.get, reverse=True)[:4]:      # of the best four the one with the straightest way: everybody stands still now, so there is time to look
            w = p.g.way(i, j, most=3000) if i is not None else None
            if w: o[j] = v[j] - 4 * (sum(dist(P[a].p, P[b].p) for a, b in zip(w, w[1:])) / dist(P[j].p, feet) - 1) - 1.5 * sum(b not in P[a].out for a, b in zip(w, w[1:]))
        return max(o or v, key=(o or v).get, default=None)
    def watch(s, now, T, seen):
        """In rounds: how this one goes for us, and at the start of the next what we do in it."""
        p = s.p; c = p.crates
        if not c or not c.rounds or p.alone or not c.round_at: return
        if not hasattr(T, 'hold'): T.hold = Hold()
        L = T.hold; n = len(p.bars)
        with L.lock:
            if L.m != c.now: L.m = c.now; L.book = {}; L.round = None
            if L.round != c.round_at:
                if L.round is not None and L.most: L.book.setdefault(L.plan0, [0, 0])[0 if L.result else 1] += 1
                g = {k: v * math.exp(.8 * (L.book.get(k, (0, 0))[0] - L.book.get(k, (0, 0))[1])) for k, v in (('in', .3), ('edge', .4), ('free', .3))}; L.plan = L.plan0 = p.r.choices([*g], [*g.values()])[0]
                L.round = c.round_at; L.foes = L.most = n; L.push = -99; L.met = now; L.there = 0; L.wait = p.r.uniform(7, 15); L.none = L.result = None; print(f'team {p.team}: this round {L.plan}; so far {L.book}', flush=True)
            L.most = max(L.most, n)
            if n < L.foes and n: L.push = now + 9      # one of them is down: now, before he is back up
            L.foes = n
            if n: L.none = None
            elif L.most and now - c.round_at > 8: L.none = L.none or now; L.result = L.result or now - L.none > .5
            if seen: L.met = now
    def climb(s, B, T, now):
        """Does one of us hold in this round? Not when they know all of these places by now."""
        H = B.get('hold'); return bool(H) and s.p.r.random() < UP * math.exp(-min(heat(T, now, B['posts'][k]['p']) for k in H))
    def place(s, B, T, now, feet):
        """Which one: where people won more, rather a near one, and not where we just fell."""
        H = list(B['hold']); return s.p.r.choices(H, [B['posts'][k].get('won', 10) * math.exp(-heat(T, now, B['posts'][k]['p']) - dist(B['posts'][k]['p'], feet) / 25) + 1e-9 for k in H])[0]
    def inside(s, B, q, more=0): return all(a - more <= x <= b + more for x, a, b in zip(q, *B['box']))
    def holds(s, now, feet, pals, T, floor, press):
        """The place that decides the map: there at a run, together, by one way; then each at a post of his own with another way in before him, and nobody runs out of it after somebody. -> aim, h, jump, run or None"""
        p = s.p; c = p.crates; B = control(p.g.name)
        if not B or not c or p.alone or p.wish(now, feet, T, pals) is not None or pals and not (MATES and c.rounds) and p.people() & {*pals, *p.beside, *T.down}: return None      # a person in MY team, up or down: people() counts those of the other side too, and pals are only the living
        if not c.rounds and (p.duty(now, feet, pals) is not None or p.rifting(now, feet) or p.zone(now, feet, pals)): return None      # the mode says where
        P = p.g.cells; K = [(t, q) for t, q in list(T.seen.values()) if now - t < 6]; near = [q for t, q in K if dist(q, feet) < 30 and now - t < 4]; at_ = bool(p.num == getattr(getattr(T, 'hold', None), 'high', None) and s.spot and s.spot[2] is not None and dist(P[s.spot[2]].p, feet) < 4); in_ = s.inside(B, feet) or at_      # who holds the place above is in it too: he does not run down after everybody he hears of
        if T.down and (q := medic.turn(p, now, feet, T, pals, floor, press)): return q
        if p.hurt > now - 2.5 or p.alarm or p.blip and p.blip[2] and now - p.blip[0] < 1.2: return None
        if near and not in_: return None                                      # a fight on the way comes first, then on
        if near and not all(s.inside(B, q, 2) for q in near): s.keep = now      # he is outside, we are in: he has to come
        elif near: return None                                               # he is in here with us: after him
        if not hasattr(T, 'hold'): T.hold = Hold()
        L = T.hold; W_ = L if c.rounds else s.mine; key = (c.now, c.round_at) if c.rounds else (s.born and s.born[0],)      # with rounds one way for all; where one comes back alone, each has his own
        crew = [q for q in p.crew or () if q.team == p.team and q.alive and (q is p or q.num in pals)]
        near_ = None if c.rounds or min((dist(w['pts'][0], feet) for x in B['ways'] for w in x), default=0) < 32 else sorted((w for x in B['ways'] for w in x), key=lambda w: min(dist(q, feet) for q in w['pts']))[:2]      # come back somewhere else: in on the way that passes closest
        with L.lock:
            if W_.key != key and (c.rounds or not in_):
                W_.key = key; from_ = feet; W = min((x for x in B['ways'] if x), key=lambda x: min(dist(w['pts'][0], from_) for w in x), default=[]) if c.rounds or near_ is None else near_
                if c.rounds:
                    L.posts = {}; L.high = None; L.up = s.climb(B, T, now)
                if any(w.get('wheel') for w in W) and (Z := p.legs.wheel) and Z.at: W = [w for w in W if not w.get('wheel') or Z.passes(now, w['wheel'] - 1, w['at'] + (max(0, HELD_FOR - now + c.round_at) if c.rounds else 0))] or W      # through a wheel only when it stands open on arrival: its turn is even
                if W: m_ = p.own and p.own.m; B_ = {id(w): burnt(T, now, w, m_) for w in W}; q_ = min(w['secs'] for w in W); W = [w for w in W if w['secs'] < q_ + (3 if min(B_[id(w)] for w in W if w['secs'] < q_ + 3) < 1.5 else 10)]      # the long ways round are for later, not for being there first
                if W: g = [(.5 if w.get('tag') == W_.last else 1) * (w['much'] + .01 if 'much' in w and FILM else math.exp(-(w['secs'] - min(x['secs'] for x in W)) / 2.5)) for w in W]; u_ = .15 * sum(g) * (1 - math.exp(-max(B_.values()))); g = [(x + u_) * math.exp(-B_[id(w)]) for x, w in zip(g, W)]; W_.way = p.r.choices(W, g)[0]; W_.last = W_.way.get('tag'); print(f'team {p.team}: to the place that counts, {W_.last}, {len(crew)} of us' + (f'; falls against each way {[(w.get("tag"), round(B_[id(w)], 1)) for w in W]}' if ADAPT and getattr(T, 'scars', None) else ''), flush=True)
                else: W_.way = None
            if not c.rounds and B.get('hold') and len(crew) > 1 and now > L.again and not in_ and s.born and now - s.born[0] < 5 and not any(m.num == L.high for m in crew): L.again = now + 20; L.high = p.num if s.climb(B, T, now) else None; L.post = s.place(B, T, now, feet)      # where everybody comes back alone: whoever is back now, when nobody holds
            if c.rounds and L.up and len(crew) > 1 and p.num in {m.num for m in crew}: L.up = False; L.post = s.place(B, T, now, feet); L.high = max(crew, key=lambda m: (max((g.best[1] for g in m.guns[:2]), default=0) if m.guns else 0, m.num)).num      # the one with the longest gun, once there are two: the first of a team to be asked is alone for a moment
        if PLANS and c.rounds and L.round and L.high != p.num:
            if len(crew) == 1 and len(p.bars) > 1: p.count['alone against several: on the move'] += 1; return None      # one after the other, never twice from the same place
            if now < L.push: p.count['one of them is down: in now'] += 1; return None
            if L.there and L.plan != 'free' and now - max(L.met, L.there) > L.wait: L.plan = {'edge': 'in', 'in': 'free'}[L.plan]; L.met = now; L.wait = p.r.uniform(8, 16); print(f'team {p.team}: nobody comes, now {L.plan}', flush=True)
            if L.plan == 'free': p.count['another way round'] += 1; return None
        if s.goal is None or s.goal[0] != W_.key: s.goal = [W_.key, 0, None, False]
        if in_: s.goal[3] = True      # been in there: from now on his post counts, some are at its edge
        elif s.goal[3] and dist(feet, [min(max(a, x), b) for x, a, b in zip(feet, *B['box'])]) > 28: s.goal = [W_.key, 0, None, False]
        if L.high == p.num and s.goal[0] == W_.key: s.goal[3] = True      # straight up there, not through the middle
        if in_ and not L.there: L.there = now
        if PLANS and c.rounds and L.plan == 'edge' and L.high != p.num and W_.way and not in_:
            w = W_.way['pts']; e = max((i for i, q in enumerate(w) if not s.inside(B, q, 3)), default=None)
            if e is not None and dist(w[e], feet) < 4 + 2 * sum(m.num < p.num for m in crew):      # at the edge of it, gun up, one behind the other, until somebody shows or falls
                L.there = L.there or now; z = w[min(e + 1, len(w) - 1)]; z = z if dist(z, feet) > 3 else w[-1]; m = (z[0], z[1], z[2] + HEAD); p.mode = 'stand'; p.count['waits at the edge'] += 1; s.near = True; s.far = max(8, dist(m, feet)); return s.hands.ready(now, feet, m, s.far, press) or m, None, 0, False
        if not s.goal[3] and W_.way:
            w = W_.way['pts']; i = max(s.goal[1], min(range(len(w)), key=lambda i: dist(w[i], feet)))
            while i < len(w) and dist(w[i][:2], feet[:2]) < 3.5 and abs(w[i][2] - feet[2]) < 3: i += 1
            while i + 1 < len(w) and (dist(feet, w[i + 1]) < dist(w[i], w[i + 1]) + 1 or dist(w[i], feet) < 7 and abs(w[i][2] - feet[2]) < 1.5 and abs(w[i + 1][2] - feet[2]) < 1.5 and p.legs.clear(feet, w[i + 1])): i += 1      # past it already, or a free line to the next: never back to a point, and no slowing down before one
            i = min(i, len(w)); j = None
            if i >= len(w): s.goal[3] = True      # at the end of the way: his post now, also where the way ends above the place
            if i < len(w):
                if s.goal[1] != i or s.goal[2] is None: s.goal[1] = i; s.goal[2] = s.cell(w[i], 4)
                j = s.goal[2]
            if j is not None:
                p.mode = 'look'; p.count['to the place that counts'] += 1; h, jump, run = p.travel(now, feet, j, floor); z = w[-1]
                if dist(z, feet) < 3.5:      # the last steps: the gun up, on what lies behind the way in
                    m = [(a + b) / 2 for a, b in zip(*B['box'])]; t = (m[0], m[1], z[2] + HEAD); s.near = True; s.far = max(8, dist(t, feet)); return s.hands.ready(now, feet, t, s.far, press) or t, h, jump, False
                return None, h, jump, run
        if (q := p.supply(now, feet, pals)) and p.fetch and dist(q[0], feet) < (25 if p.fetch[0] else 12) and s.inside(B, q[0], 6) and (p.fetch[0] or not (p.k.ammo and p.k.ammo[1][0] + p.k.ammo[1][2])): return None      # the heavy crate in there is ours; the other one only for an empty gun
        if c.rounds and 0 < len(p.bars) < len(crew): p.count['more of us: after them'] += 1; return None      # they are fewer than we are: nobody waits for the last one with a sniper, we go and get him
        # there: a post of my own. One whose way in lies in the reach of my gun: whoever stands at the end of a long lane with a hand cannon is only somebody's target
        g = p.guns[1] if len(p.guns) > 1 and p.guns[1].kind == 'sniper' and p.k.ammo and p.k.ammo[1][0] else p.guns[0]; lo, hi = g.best; hi += 2
        def bad(k): d = min((dist(B['posts'][k]['p'], a) for a in B['posts'][k]['look']), default=40); return max(0, d - hi, lo - 3 - d)
        with L.lock:
            taken = {k: v for k, v in L.posts.items() if any(m.num == k for m in crew)}; L.posts = taken; i = taken.get(p.num)
            if i is None or not s.spot or now > s.spot[1] and (at_ or L.high != p.num):      # on the way up there nobody thinks again
                N_ = [k for k, x in enumerate(B['posts']) if not x.get('anchor')]; free = [k for k in N_ if k not in taken.values() and k != i] or N_; E = K[-1][1] if K else None
                far = B['foot'][i] if i is not None and 'foot' in B and i < len(B['foot']) and dist(B['posts'][i]['p'], feet) < 6 else W_.way['foot'] if W_.way and 'foot' in W_.way and dist(W_.way['pts'][-1], feet) < 8 else None; walk = lambda k: far[k] if far and k < len(far) else dist(B['posts'][k]['p'], feet)      # on foot: the balcony overhead may be a minute away
                if L.high == p.num and B.get('hold'): free = ([k for k in B['hold'] if k != i and dist(B['posts'][k]['p'], B['posts'][i]['p']) < 5] or [i]) if at_ and i in B['hold'] else [L.post] if L.post in B['hold'] else list(B['hold']); walk = lambda k: dist(B['posts'][k]['p'], feet) / 4
                free = [k for k in free if walk(k) < 30] or [min(range(len(B['posts'])), key=walk)]
                few = FILM and L.high != p.num and B.get('inside') and sum(s.inside(B, B['posts'][k]['p'], 2.5) for n, k in taken.items() if n != p.num) < 2      # the first two of us inside, then somebody at the edge
                i = min(free, key=lambda k: (12 if few and not s.inside(B, B['posts'][k]['p'], 2.5) else 0) + 1.5 * bad(k) + 9 * heat(T, now, B['posts'][k]['p']) + (4 * max(0, -p.own.m.value(B['posts'][k]['p'])) if ADAPT and p.own else 0) + walk(k) - (6 if 0 < (c_ := B['posts'][k].get('cover') or 0) < 3 else 0 if c_ else -8) + (0 if not E else 8 * min(1.5, abs(math.remainder(math.atan2(B['posts'][k]['look'][0][1] - B['posts'][k]['p'][1], B['posts'][k]['look'][0][0] - B['posts'][k]['p'][0]) - math.atan2(E[1] - feet[1], E[0] - feet[0]), 2 * math.pi)) if B['posts'][k]['look'] else 1.5) if not any(v == k for v in taken.values()) else 9)); L.posts[p.num] = i; s.spot = i, now + p.r.uniform(9, 15), s.cell(B['posts'][i]['p'], 4)
        if not s.spot or s.spot[2] is None: return None
        # nobody stands in the open waiting for a sniper: out for a look, back behind the edge, and after a shot out at another one
        x = B['posts'][i]; back = None
        if PEEK and x.get('heal') and dist(x['heal'], x['p']) < 4.5:
            if s.out is None or s.out[0] != i or now - s.out[3] > 3: s.out = [i, True, now + p.r.uniform(1.6, 3.4), now]
            s.out[3] = now
            if s.out[1] and p.shot_at > now - .8 and now - p.shot_at > .25: s.out[2] = min(s.out[2], now); s.spot = s.spot[0], min(s.spot[1], now + 1.0), s.spot[2]
            if now > s.out[2]: s.out[1] = not s.out[1]; s.out[2] = now + (p.r.uniform(1.6, 3.4) if s.out[1] else p.r.uniform(.9, 1.8))
            if not s.out[1]: back = s.cell(x['heal'], 2)
        x = B['posts'][i]; q = P[s.spot[2]].p; F_ = [(fade(now, t), h) for t, _, h, _ in getattr(T, 'scars', ()) if h] if ADAPT else (); l = sorted(x['look'], key=lambda a: abs(dist(a, x['p']) - (lo + hi) / 2) - min(16, 8 * sum(f for f, h in F_ if dist(h, a) < 7))); n = now % 5.2; look = l[0 if n < 4 or len(l) < 2 else 1 + int(now / 5.2) % (len(l) - 1)] if l else None      # mostly the one way in, now and then a look at the others
        if s.keep > now - 5 and K: look = min(x['look'], key=lambda a: abs(math.remainder(math.atan2(a[1] - feet[1], a[0] - feet[0]) - math.atan2(K[-1][1][1] - feet[1], K[-1][1][0] - feet[0]), 2 * math.pi)), default=None)
        if look: s.far = dist(look, feet)
        if back is not None and dist(q, feet) < 6:
            z = P[back].p; p.mode = 'stand'; p.count['back behind the edge'] += 1; a = s.hands.ready(now, feet, look or q, s.far, press) or look
            if dist(z[:2], feet[:2]) < .7: return a, None, 0, False
            h, jump, run = p.travel(now, feet, back, floor); p.mode = 'stand'; return a, h, jump, False
        if dist(q[:2], feet[:2]) < (.8 if PEEK else 1.5) and abs(q[2] - feet[2]) < 1.8:
            p.mode = 'stand'; p.count['held the place that counts'] += 1; return (s.hands.ready(now, feet, look, s.far, press) or look) if look else p.view(feet), None, 0, False
        h, jump, run = p.travel(now, feet, s.spot[2], floor); p.mode = 'look'; far = dist(q, feet) > 9
        return (None if far or not look else s.hands.ready(now, feet, look, s.far, press) or look), h, jump, run and far
    keep = -99; lead = None; out = None
    def cell(s, q, r=4):
        g = s.p.g; j = g.near(q, r)
        if j is not None and j in g.good: return j
        return min((k for k in g.good if abs(g.cells[k].p[2] - q[2]) < 2 and dist(g.cells[k].p, q) < r + 2), key=lambda k: dist(g.cells[k].p, q), default=None)
