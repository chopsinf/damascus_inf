# SPDX-License-Identifier: GPL-2.0-or-later
"""What a strong player decides, apart from how he aims and walks. Only sums, nothing of the game: player.py asks. Reasons, from 969 deaths and 1928 fights of bots on 26 and 27 Dec 2026 (tracks joined with the servers' logs): with one more
of us than of them near, 39 % died in the next 10 s, with one less 63 %; half of all died with no friend within 15 m; avenged in 5 s: 27 % with a friend near, 12 % without. Under half health against somebody nearly whole: 73 % died within 5 s.
D1_WITS=0 (default): off. 1: all of it, both sides. t0, t1: that side only. Names pick single ones, also for one side, a minus takes one out: pair,odds   t1:cover   1,-spend
 pair    go about in threes, a few metres apart, a person first
 odds    count who is near on both sides: out of a fight that is being lost, no chase alone into several, stay when he has one hit left
 cover   hidden from everybody known, on one's own floor, near, and stay in it until whole
 rescue  when to help a friend up: there when the time is up, not into the enemies, in lists where they come back by themselves only next door
 spend   grenade after a weak one, super when we are fewer, neither from too near
In the make-believe game (arena.py, 27 Dec 2026, rounds of 3 against 3 on nine maps) all of it won 373 of 660 rounds, without odds 269 of 467, odds alone 179 of 348: nothing shown for odds. In 6 against 6 it changed nothing. In the real game: not measured yet.
Project Tiger's numbers were used for cover, supers' nearest distance and the last one's revive (server/tools/bots/{coverscore,supers,team}.py, GPL-2.0-or-later)."""
import math, os
NAMES = ('pair', 'odds', 'cover', 'rescue', 'spend'); NEAR = 18; REVIVE = 7.0; NEAREST = dict(sunbreaker=5, nightstalker=7)
def on(team, text=None):
    """Which of them this side uses."""
    o = set()
    for x in (os.environ.get('D1_WITS', '0') if text is None else text).replace(' ', '').split(','):
        side, _, x = x.rpartition(':')
        if x in ('t0', 't1'): side, x = x, '1'
        if side and side != f't{team}': continue
        if x == '1': o |= set(NAMES)
        elif x[:1] == '-': o.discard(x[1:])
        elif x in NAMES: o.add(x)
    return o
def odds(now, feet, foe, pals, seen, since=5):
    """We less they, near me or him. seen: [(when, where)], what the team knows."""
    return 1 + sum(math.dist(q, feet) < NEAR or math.dist(q, foe) < NEAR for q in pals) - max(1, sum(now - t < since and math.dist(p, foe) < NEAR for t, p in seen))
def leave(hp, his, odds, many, nerve):
    """Out of this fight, behind something? Health runs 0 to 2. his: what the bar over him shows."""
    if his < .6 and not many and hp > .3: return False                                   # one more hit: finish him
    if hp < .6: return True
    if odds < 0: return hp < 1.5
    return hp < 1.15 - .3 * nerve and his - hp > (.3 if odds < 1 else .7)              # even or better with a friend: only when clearly behind
def reach(way, d, hp):
    """Is cover so many metres off worth the run? Over 4 m half of them died on the way (Project Tiger's count): from somebody at arm's length only the nearest corner."""
    return way < (4.5 if d < 8 else 7 if hp < .6 else 10)
def group(me, bots, people):
    """Whom to stay with: threes, people first, then by number. None: I go first."""
    l = sorted(people) + sorted({me, *bots} - set(people)); i = l.index(me) // 3 * 3; return None if l[i] == me else l[i]
def beside(p, lead, me, others):
    """How good a place is for one who goes along: 4 to 12 m from the first of the three, on nobody's toes, not far to walk. None: no place for him."""
    d = math.dist(p, lead)
    if not 4 < d < 12 or any(math.dist(p, q) < 4 for q in others): return None
    return -abs(d - 7) / 3 - math.dist(p, me) / 12
def wait(falls): return REVIVE * max(1, falls)
def rescue(now, down, far, falls, rounds, threat, friends, hp=2):
    """What about a friend who fell `down`, `far` metres away: go there now? If not, he goes on fighting:
    to wait hidden beside the body was tried in arena.py and lost more rounds than it won (161 to 222). threat: how far the known enemies are from him; friends: how many of ours besides me are near him; hp: mine."""
    if not rounds: return False      # Clash and the like have no reviving: one is back by oneself (the user, 27 Dec 2026)
    left = wait(falls) - (now - down); need = far / 4.5; more = sum(x < 20 for x in threat) - friends
    return left < need + 1.5 and more < (1 if hp < 1.2 else 2)                          # neither long before the time, nor hurt or into two more of them than of us: they wait for exactly that
def super_now(kind, d, ours, theirs):
    """Not from too near; and in a team that has become the smaller one a super is for now, not for the next round."""
    return d >= NEAREST.get(kind, 0), theirs > ours
def after_him(his, thrown): return his < 1.1 and thrown > 6                           # he is weak and behind something: a grenade
