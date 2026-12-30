# SPDX-License-Identifier: GPL-2.0-or-later
"""What a strong player decides, apart from how he aims and walks. Only sums, nothing of the game: player.py asks. Reasons, from 969 deaths and 1928 fights of bots on 26 and 27 Dec 2026 (tracks joined with the servers' logs): with one more
of us than of them near, 39 % died in the next 10 s, with one less 63 %; half of all died with no friend within 15 m; avenged in 5 s: 27 % with a friend near, 12 % without. Under half health against somebody nearly whole: 73 % died within 5 s.
D1_WITS: skill (default since 30 Dec 2026): each life everybody thinks of as much as his skill does; skill,-pair takes one out. medic,brave: only how to help a friend up, as it was until then, because bots had not won more against bots with the rest; people do these things. 0: nothing. 1: all of it, both sides. t0, t1: that side only. Names pick single ones, also for one side, a minus takes one out: pair,odds   t1:cover   1,-spend
 pair    go about in threes, a few metres apart, a person first
 odds    count who is near on both sides: out of a fight that is being lost, no chase alone into several, stay when he has one hit left
 cover   hidden from everybody known, on one's own floor, near, and stay in it until whole
 rescue  when to help a friend up: there when the time is up, not into the enemies, in lists where they come back by themselves only next door
 spend   grenade after a weak one, super when we are fewer, neither from too near
 fist    a punch ends it with somebody hurt; at somebody whole one shoots first
 lull    reload when it is quiet; while one of them is about only when it is nearly empty
 medic   helping a friend up, all of it: medic.py (in place of rescue and of what was there before)
 brave   hurt, but a friend near can be helped up where none of them known can see: help rather than sit in cover; for a person from further away. 55 of 100 possible ones helped up instead of 45, rounds 53.3 +-1.5 of 100 (1100 rounds against the same without it)
 hold    in rounds, when we are fewer and two of them are about, or I am hurt: let them come, near a friend, instead of looking for them
MEASURED
These numbers are from bots against bots in arena.py, a make-believe game: they say nothing about how good or how human something is, and decide nothing any more (the user, 30 Dec 2026). Tried and taken out again then, each over 230 to 1900 rounds against the same without it: shooting at whom a friend shoots at (42 %, worse), out of cover another way (46), looking where they must be by now (50), breaking off early (50), a jump only at 6 to 15 m (50), waiting for the others before a corner
(50), hearing where shots come from (46 and 48), leaving a fight in which his gun reaches further (51). fist, lull, the condition of hold, tie and several of those are rules of Project Tiger's bots (docs/research/bot-guardian-research/hill-climbing.md, GPL-2.0-or-later; the rules and numbers, no code).
Project Tiger's numbers were used for cover, supers' nearest distance and the last one's revive (server/tools/bots/{coverscore,supers,team}.py, GPL-2.0-or-later)."""
import json, math, os, random, time
NEW = ('ready', 'quick', 'leave', 'super'); LEARNT = tuple(os.environ.get('D1_LEARNT', '').replace(' ', '').split(',')) if len(os.environ.get('D1_LEARNT', '')) > 1 else (*NEW, 'fist'); NAMES = ('pair', 'odds', 'cover', 'rescue', 'spend', 'fist', 'lull', 'hold', 'medic', 'brave'); GOOD = tuple(x for x in NAMES if x != 'brave'); SURE = {1: .1, 2: .35, 3: .65, 4: .9, 5: 1}; NEAR = 18; REVIVE = 7.0; ROUND = 120; NEAREST = dict(sunbreaker=5, nightstalker=7)
REACH = {'sniper': 60, 'scout rifle': 45, 'pulse rifle': 34, 'hand cannon': 27, 'auto rifle': 22, 'fusion': 16, 'sidearm': 14, 'shotgun': 6}      # about how far each kind of gun is good for; guesses from the guns the test players know
def outranged(d, mine, his):
    """At d metres his gun is still good and mine is not: that is no fight to stay in. mine: metres my gun likes at most; his: the kinds of guns known to be his."""
    r = max((REACH.get(k, 0) for k in his), default=0); return d > mine + 3 and r > mine + 6 and r > d
FAR, HOLD = 20, 4      # metres from where on people hardly walk towards somebody who sees them: the user .04 and .06 m/s (26, 27 and 30 Dec 2026, 4500 moments, one person), the test players up to 1.9; and seconds of that, then another way is looked for: nobody stands off a whole round
WAIT, ALONE, GO = 14, 14, 12      # seconds a team that is fewer lets them come, the last one alone (a good player alone in Trials, on film: 14 at most, then round another way), and seconds it then goes for them whatever the numbers are
def known(skill, rng):
    """What somebody of that skill thinks of in this life: a beginner seldom, a good one nearly always. So the levels differ by more than their hands."""
    i = min(4, max(1, int(skill))); a, b = SURE[i], SURE[i + 1]; p = a + (b - a) * min(1, max(0, skill - i)); return {x for x in GOOD if rng.random() < p} | {'medic', 'brave'}      # how to help a friend up is known to everybody
def learnt(skill, rng):
    """What the best people do and most do not (lessons.py): of somebody below 3 never, from 4.5 on always. On since 0.1.40 (the user, 30 Dec 2026: one sees it faster in matches against people); off with D1_LEARNT=0, or only the words in it. In the one test in the real game so far (30 Dec 2026, two Rumbles, skill 5) those with ready,space,quick,fist had 100 kills to 100 deaths and those without 105 to 105: no gain shown."""
    if skill <= 3 or os.environ.get('D1_LEARNT', '1') in ('', '0'): return set()      # and no dice thrown: they play to the last step as before
    p = min(1, max(0, (skill - 3) / 1.5)); return {x for x in LEARNT if rng.random() < p}
def on(team, text=None, skill=3, rng=None):
    """Which of them this side uses."""
    o = learnt(skill, rng or random) if text is None and os.environ.get('D1_WITS', 'skill').startswith('skill') else set()
    for x in (os.environ.get('D1_WITS', 'skill') if text is None else text).replace(' ', '').split(','):
        side, _, x = x.rpartition(':')
        if x in ('t0', 't1'): side, x = x, '1'
        if side and side != f't{team}': continue
        if x == '1': o |= set(NAMES)
        elif x == 'skill': o |= known(skill, rng or random)
        elif x[:1] == '-': o.discard(x[1:])
        elif x in NAMES or x in NEW: o.add(x)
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
def beside(p, lead, me, others, apart=4):
    """How good a place is for one who goes along: 4 to 12 m from the first of the three, on nobody's toes, not far to walk. apart: further from each other when one of them has a gun for the room, no heap for one shotgun. None: no place for him."""
    d = math.dist(p, lead)
    if not apart < d < 12 or any(math.dist(p, q) < apart for q in others): return None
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
TOLD = {}
def lesson(name, quarter, usual, least, most, body):
    """body: 'titan | shotgun', one's class and the kind of one's special weapon; only what people with the same did counts. One value out of what people do (lessons.py table), never outside of least and most; without a table what the first recordings said. This place's own table first, then the one that came with the program. Looked for once a minute."""
    now = time.time()
    if now - TOLD.get('at', 0) > 60:
        TOLD.clear(); TOLD['at'] = now; R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
        for f in (('logs', 'play', 'lessons.json'), ('server', 'data', 'lessons.json')):
            try:
                with open(os.path.join(R, *f), encoding='utf-8') as h: TOLD['t'] = json.load(h); break
            except (OSError, ValueError): pass
    if os.environ.get('D1_LEARNT') == '0': return usual
    try: return min(most, max(least, float(TOLD['t'][f'{body} | {name}']['v'][quarter])))
    except (KeyError, IndexError, TypeError, ValueError): return usual
def behind(hp, his, d, limit=1.05):
    """Hurt, he is not, and he is not on top of me: people break off then (53 of 100 at 6 to 20 m, 35 when it stands even), and nearly never under 6 m, where turning one's back is worse."""
    return d > 6 and hp < limit and his - hp > .3 and his > .5
def after_him(his, thrown): return his < 1.1 and thrown > 6                           # he is weak and behind something: a grenade
def fewer(ours, theirs, rounds, near=9, hurt=True):
    """Is it time to let them come? near: how many of them are known within 30 m of one of us; hurt: am I?"""
    return rounds and theirs > ours and (near >= 2 or hurt)
def leave_for(left, way):
    """When to set off for the middle, seconds before the time is up: the way there and a little, between 15 and 50."""
    return left < min(50, max(15, way / 4.5 + 8))
