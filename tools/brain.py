# SPDX-License-Identifier: GPL-2.0-or-later
"""The joint between what a bot perceives and what its hands do (31 Dec 2026). Whom he sees, he fights with hands.py; everything else is still thought by Player.search() as before.
Player.tick() asks:  aim, h, jump, run, fire, press = s.brain.decide(now, feet, all_, seen, foes, pals, T, floor).  D1_HANDS=0: the old duel(); D1_HAND=0: the new hands with the old steadiness.
Measured without the game against somebody who plays like the very good people who had beaten the bots 15:0 to 15:2, two of him against three bots of skill 4, 300 rounds each: with it 17 of 100 rounds won (+-2), before 9 (+-2)."""
import collections, math
import medic, hands
from squad import up, step, HEAD
NEARLY = .7      # of 2.0: an enemy who is nearly down
dist = math.dist
class Brain:
    """One for each Player."""
    near = False      # is somebody known close by? Then the sight goes up while walking (hands.py)
    def __init__(s, p): s.p = p; s.hands = hands.Hands(p); s.hands.fit(); s.reset(0)
    def reset(s, now):
        """A new life."""
        s.cover = None; s.cover_at = -9; s.fought = -99; s.near = False; s.far = 0; s.hands.reset(now)
    def decide(s, now, feet, all_, seen, foes, pals, T, floor):
        """-> aim (a point or None), h (direction to walk or None), jump, run, fire, press"""
        p = s.p; press = []; s.far = 0; s.near = any(now - t < 3 and dist(q, feet) < 30 for t, q in list(T.seen.values())); p.calm = False; reach = s.hands.reach(); near = {i: q for i, q in seen.items() if dist(q, feet) < reach}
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
        else: aim, h, jump, run = p.search(now, feet, T, pals, floor, press)
        if p.alarm and p.react * .8 < now - p.alarm[2] and now - p.alarm[0] < 2.2 and not p.legs.leap and not (p.mode == 'hide' and (h is not None or p.hid)):
            aim = up(step(feet, p.alarm[1], 14), 1.3); run = False; p.mode = 'shot'; p.count['turned to the shots'] += 1
            if h is None: h = p.aside(now, feet, p.alarm[1])
        s.far = dist(feet, p.lost[1]) if p.mode in ('watch', 'hide') and p.lost else dist(feet, p.blip[1]) if p.mode in ('listen', 'red') and p.blip and aim else 0
        if aim and s.far and p.mode in ('watch', 'listen', 'guard', 'stand', 'shot'): aim = s.hands.ready(now, feet, aim, s.far, press) or aim
        return aim, h, jump, run
