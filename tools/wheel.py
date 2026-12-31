# SPDX-License-Identifier: GPL-2.0-or-later
"""The two big wheels of The Burning Shrine (players: A WHEEL and C WHEEL, "cheese wheels"): a ring one runs through, and in it a half disc of stone that turns. One turn takes about 80 s, the two turn against each other (measured with the game's rays on 31 Dec 2026): the way through is open on one side, then on the other, and for some 20 s of each turn it is shut.
A net of ways cannot know that, so whoever comes to a wheel looks with the game's own rays which part of the ring is open at this moment, walks to it and goes straight through; if all is shut he takes another way, and only if there is none he waits, going to and fro.
Used by Legs.steer (tools/player.py). Test without the game: wheeltest.py"""
import math
WHEELS = {'pvp_vex_tube': ((66.6, 58.0), (66.6, 86.5))}      # middle of the ring (x, y); one goes through along y
LANES = (0, -1.3, 1.3, -2.6, 2.6, -3.7, 3.7); R = 7.6; DEEP = 2.0      # how far beside the middle one can walk, the ring's radius, and how far before and behind the middle everything is clear of stone
def rim(x): return R - math.sqrt(max(0, R * R - x * x))      # the floor in a ring climbs to its sides
class Wheel:
    def __init__(s, world, rays): s.at = WHEELS.get(world, ()); s.rays = rays; s.now = None; s.looked = -9; s.open = []; s.shut = {}; s.asked = -9
    def crosses(s, feet, way, P):
        """The wheel the next metres of the way lead through: (its number, the way through: +1 or -1), or None."""
        for n, (cx, cy) in enumerate(s.at):
            if abs(feet[0] - cx) > 9 or abs(feet[1] - cy) > 5.5 or abs(feet[2]) > 3.2: continue
            for i in way[:12][::-1]:      # the farthest step tells where he wants to go, not the one under his feet
                q = P[i].p
                if abs(q[0] - cx) < 7 and abs(q[1] - cy) > 1.2 and q[2] < 3.2:
                    if (q[1] - cy) * (feet[1] - cy) < 0: return n, 1 if q[1] > cy else -1
                    break
    def look(s, now, n, d):
        """Which lanes are free from one side to the other, at knee, breast and head and as wide as a body?"""
        if now - s.looked < .12: return s.open
        s.looked = now; cx, cy = s.at[n]; l = [((cx + x + w, cy - d * DEEP, rim(x) + h), (cx + x + w, cy + d * DEEP, rim(x) + h)) for x in LANES for w in (-.4, .4) for h in (.75, 1.2, 1.75)]; t = s.rays(l)
        s.open = [x for i, x in enumerate(LANES) if not any(t[6 * i:6 * i + 6])] if len(t) == len(l) else None; return s.open      # None: nobody answers, so nothing is known, and then the wheel does nothing at all
    def check(s, now):
        """Before a new way is worked out: which wheel is shut at this moment?"""
        if not s.at or now - s.asked < 1: return
        s.asked = now
        for n in range(len(s.at)):
            s.looked = -9
            if s.look(now, n, 1) is None or s.open: s.shut.pop(n, None)
            else: s.shut[n] = now + 8
        s.looked = -9; s.open = []
    def dear(s, now, q):
        """Metres added to a way through a wheel that was found shut a moment ago."""
        return next((60 for n, (cx, cy) in enumerate(s.at) if s.shut.get(n, 0) > now and abs(q[0] - cx) < 7 and abs(q[1] - cy) < 1.2 and abs(q[2]) < 3.2), 0)
    def steer(s, now, feet, floor, way, P, count):
        """(heading, jump, run) while a wheel is before one or round one; None: walk on as usual; 'other': this wheel stays shut, look for another way."""
        c = s.crosses(feet, way, P)
        if s.now and s.now['until'] < now: s.now = None
        if s.now is None:
            if c is None: return None
            s.now = dict(n=c[0], d=c[1], lane=None, until=now + 9, since=now, spot=feet, moved=now, inside=False)
        w = s.now; cx, cy = s.at[w['n']]; d = w['d']; along = (feet[1] - cy) * d; x = feet[0] - cx
        if along > DEEP + .2: s.now = None; count['through a wheel'] += 1; return None      # out on the other side
        if not w['inside'] and (c is not None and c != (w['n'], d) or c is None and along < 0): s.now = None; return None      # wants something else by now
        if w['inside'] and c is None and along < -.3: s.now = None; return None      # he has another goal on this side by now (out of a sniper's line, say): that goes first
        if math.dist(feet[:2], w['spot'][:2]) > .5: w['spot'], w['moved'] = feet, now
        go = lambda tx, ty, run=False: (math.atan2(ty - feet[1], tx - feet[0]), 0, run)
        if w['inside']:
            if now - w['moved'] > .45:                                                       # the stone has come round: out again on this side and look anew
                w.update(inside=False, lane=None, moved=now, back=now + .7); count['out of a wheel again'] += 1
            else: return go(cx + w['lane'], cy + d * (DEEP + 1.5), True)
        if w.get('back', 0) > now: return go(cx + max(-3, min(3, x)), cy - d * (DEEP + 2.5))
        o = s.look(now, w['n'], d)
        if o is None: s.now = None; return None
        if o: w['lane'] = min(o, key=lambda l: abs(l - x) + (0 if l - 1.3 in o or l + 1.3 in o or len(o) == 1 else .8) - (.7 if l == w['lane'] else 0)); w['since'] = now
        else:
            if s.shut.get(w['n'], 0) < now: s.shut[w['n']] = now + 8; s.now = None; count['wheel shut'] += 1; return 'other'
            side = 1 if int((now - w['since']) / .7) % 2 else -1; w['lane'] = None                # shut: to and fro before it, never still
            return go(cx + max(-3, min(3, x + side * 2)), cy - d * (DEEP + 1.2))
        l = w['lane']
        if abs(x - l) < .45 or along > -DEEP + .3 and abs(x - l) < .8: w['inside'] = True; w['moved'] = now; return go(cx + l, cy + d * (DEEP + 1.5), True)
        return go(cx + l, cy - d * (DEEP + .5)) if along < -DEEP - .1 else go(cx + l, cy - d * (DEEP + .9))
