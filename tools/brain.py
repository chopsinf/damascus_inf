# SPDX-License-Identifier: GPL-2.0-or-later
"""The joint between what a bot perceives and what its hands do (31 Dec 2026). Whom he sees, he fights with hands.py; everything else is still thought by Player.search() as before.
Player.tick() asks:  aim, h, jump, run, fire, press = s.brain.decide(now, feet, all_, seen, foes, pals, T, floor).  D1_HANDS=0: the old duel(); D1_HAND=0: the new hands with the old steadiness.
Measured without the game against somebody who plays like the very good people who had beaten the bots 15:0 to 15:2, two of him against three bots of skill 4, 300 rounds each: with it 17 of 100 rounds won (+-2), before 9 (+-2)."""
import collections, math, os
import medic, team, hands
from squad import up, step, HEAD
START = os.environ.get('D1_START') != '0'      # D1_START=0: away from the start as before 31 Dec 2026
HELD, AWAY = 5, 7      # seconds the game may hold everybody still at the start; seconds of nothing but running once it lets go
NEARLY = .7      # of 2.0: an enemy who is nearly down
dist = math.dist
class Brain:
    """One for each Player."""
    near = False      # is somebody known close by? Then the sight goes up while walking (hands.py)
    def __init__(s, p): s.p = p; s.hands = hands.Hands(p); s.hands.fit(); s.reset(0)
    def reset(s, now):
        """A new life."""
        s.cover = None; s.cover_at = -9; s.fought = -99; s.near = False; s.far = 0; s.born = None; s.at_ = None; s.first = None; s.hands.reset(now)
    def decide(s, now, feet, all_, seen, foes, pals, T, floor):
        """-> aim (a point or None), h (direction to walk or None), jump, run, fire, press"""
        p = s.p; press = []; s.sees = bool(seen); START and s.starts(now, feet, T); s.far = 0; s.near = any(now - t < 3 and dist(q, feet) < 30 for t, q in list(T.seen.values())); p.calm = False; reach = s.hands.reach(); near = {i: q for i, q in seen.items() if dist(q, feet) < reach}
        if near: return s.fight(now, feet, near, pals, floor, press)
        if p.mode == 'fight': p.legs.stop()
        aim, h, jump, run = s.calm(now, feet, pals, T, floor, press); return aim, h, jump, run, False, press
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
        if p.hp < (1.6 if p.mad is None else .7) and not ('brave' in p.w and T.down and medic.rather(p, now, feet, T, pals)) and (p.hurt > now - 9 or p.hp < 1.0 or p.mode == 'hide') and not p.stands(now, feet) and not p.needed(now, feet) and (p.hide is not None or p.cover_now(now, feet)): p.mode = 'hide'; h, jump, run = (None, 0, False) if p.tucked(now, feet) else p.travel(now, feet, p.hide, floor); aim = up(p.lost[1], HEAD) if p.lost and h is None else None; p.load(now, press)
        elif START and (a := s.away(now, feet, pals, T, floor)): return a
        else: aim, h, jump, run = p.search(now, feet, T, pals, floor, press)
        if p.alarm and p.react * .8 < now - p.alarm[2] and now - p.alarm[0] < 2.2 and not p.legs.leap and not (p.mode == 'hide' and (h is not None or p.hid)):
            aim = up(step(feet, p.alarm[1], 14), 1.3); run = False; p.mode = 'shot'; p.count['turned to the shots'] += 1
            if h is None: h = p.aside(now, feet, p.alarm[1])
        s.far = dist(feet, p.lost[1]) if p.mode in ('watch', 'hide') and p.lost else dist(feet, p.blip[1]) if p.mode in ('listen', 'red') and p.blip and aim else 0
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
        if not b or now - (b[2] or now) > AWAY or b[2] is None and now - b[0] > HELD or s.sees or p.hurt > b[0] or p.alarm or T.down or p.blip and p.blip[2] and now - p.blip[0] < 1.5 or any(t > b[0] and now - t < 4 and dist(q, feet) < 35 for t, q in list(T.seen.values())) or p.wish(now, feet, T, pals) is not None: return None
        if c and not c.rounds and (p.duty(now, feet, pals) is not None or p.rifting(now, feet) or p.zone(now, feet, pals)): p.wait = 0; return None
        P = p.g.cells; j = s.first[1]
        if j is None:
            L = getattr(T, 'first', None); G = p.g.goals
            if not (c and c.rounds) or not L or L[0] != s.first[0] or dist(L[2], feet) > 14: q = s.forward(feet, G); L = s.first[0], q, tuple(feet); T.first = L if c and c.rounds else getattr(T, 'first', None)
            if L[1] is None: return None
            O = [x.brain.first[1] for x in p.crew or () if x is not p and x.team == p.team and x.brain and x.brain.first and x.brain.first[1] in P]; l = [i for i in G if dist(P[i].p, P[L[1]].p) < 9 and all(dist(P[i].p, P[o].p) > 2.5 for o in O)]; j = s.first[1] = min(l, key=lambda i: dist(P[i].p, P[L[1]].p)) if l else L[1]; p.count['away from the start'] += 1
        if dist(P[j].p, feet) < 2.5: b[2] = -99; p.legs.stop(); return None      # there: from here on everybody thinks for himself
        p.mode = 'look'; h, jump, run = p.travel(now, feet, j, floor); return None, h, jump, run
    def forward(s, feet, G):
        """A place people go to, 25 to 45 m away, nearer to where the others begin than this one is."""
        p = s.p; P = p.g.cells; S = team.spawns(p.g.name); E = max(S, key=lambda q: dist(q, feet), default=None); c = p.r.sample(sorted(G), min(160, len(G))); L = p.g.lane or {}
        def worth(j): q = P[j].p; d = dist(q, feet); return min(P[j].n, 30) / 10 + 4 * p.g.trust * L.get(j, 0) - abs(d - 34) / 6 + ((dist(feet, E) - dist(q, E)) / 8 if E else 0) + p.r.uniform(0, 1.5)
        v = {j: worth(j) for j in c if 18 < dist(P[j].p, feet) < 55}; i = p.g.near(feet, 3); o = {}
        for j in sorted(v, key=v.get, reverse=True)[:4]:      # of the best four the one with the straightest way: everybody stands still now, so there is time to look
            w = p.g.way(i, j, most=3000) if i is not None else None
            if w: o[j] = v[j] - 4 * (sum(dist(P[a].p, P[b].p) for a, b in zip(w, w[1:])) / dist(P[j].p, feet) - 1) - 1.5 * sum(b not in P[a].out for a, b in zip(w, w[1:]))
        return max(o or v, key=(o or v).get, default=None)
