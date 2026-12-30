# SPDX-License-Identifier: GPL-2.0-or-later
"""Test players that fight like players: squad.py [COPIES=2,3,4,5,6] [SECS=600] [SKILL=3] [MAP=pvp_anomaly] [LOG=1]
One program for all of them. Each knows what its own copy of the game shows it: whom it sees (a real ray, shim/src/eyes.rs), who is close (the radar), and what its
team calls out. SKILL 1 to 5: how fast they react, turn and settle their aim.
In a fight: strafe, shoot in rhythm, primary far and shotgun near, punch at arm's length, reload behind cover, fall back when alone against more, push after a kill,
hold the corner where somebody was last seen, pick up fallen friends."""
import sys, os, re, glob, hashlib, json, math, time, traceback, random, socket, threading, collections; R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, os.path.join(R, 'tools')); import paths
dist, pi = math.dist, math.pi
EYE, HEAD, CHEST = 1.68, 1.58, 1.25             # metres above the feet
LEAD = .085                                     # seconds from seeing to the gun pointing there
# Skill 3 is somebody in the middle of the Crucible, not the middle of what a machine can do (the user, 24 Dec 2026, after a 12-3 win: "still waaay too good for a 3/5"). First hit after about 1.5 s, one shot in four.
SKILLS = {1: (.95, 3.0, .070, .68), 2: (.75, 4.0, .050, .58), 3: (.58, 5.0, .036, .50), 4: (.42, 7.5, .022, .42), 5: (.30, 11.0, .012, .36)}   # seconds to notice somebody in plain view, degrees a frame, aim error rad, s between shots
def T_now(): return time.time()
LIVE = int(os.environ.get('D1_LIVE_BASE') or 8096)      # copy N's command link is at 127.0.0.1, port LIVE + N (another number: tools/crewtest.py)
TRACK = None
# How a hand of that skill moves (shim/src/eyes.rs): frames it sees late, pull, swing kept, drift in radians, how well it guesses where they go; then: how often it goes for the head
HANDS = {1: (11, .07, .60, .060, .2, 0), 2: (9, .09, .56, .046, .35, .02), 3: (8, .11, .53, .034, .5, .06), 4: (6, .15, .48, .023, .65, .2), 5: (5, .20, .42, .014, .8, .4)}
def level(t, x):
    """A row between two skills: 3.4 lies between 3 and 4."""
    a = min(5, max(1, x)); i = min(4, int(a)); return tuple(p + (q - p) * (a - i) for p, q in zip(t[i], t[i + 1]))
SPREAD = ((.10, 2.8, 3.5), (.30, 3.5, 4.0), (.35, 4.0, 4.6), (.25, 5.0, 5.0))      # how the made-up people are spread: so many of them, from this skill to that. Until 30 Dec 2026 as in any lobby, 72 of 100 below 3.6, and most of what bots can do begins at 3.5; the people who play here are 7 of 10 and better, and the user wants bots that are better in general
def skill(who):
    """How good somebody plays: it belongs to the name, so the same person is always equally good, in every match and on every PC, and nobody can choose it (the user, 29 Dec 2026: "like the real game"). Nobody there: 3."""
    if not who or not who.get('name'): return 3.0
    x = int.from_bytes(hashlib.sha256(('how good: ' + who['name'].strip().lower()).encode()).digest()[:8], 'big') / 2**64
    for part, a, b in SPREAD:
        if x < part: return round(a + (b - a) * x / part, 2)
        x -= part
    return SPREAD[-1][2]
def wrap(a): return (a + pi) % (2 * pi) - pi
def up(p, h): return (p[0], p[1], p[2] + h)
def step(p, a, d): return (p[0] + math.cos(a) * d, p[1] + math.sin(a) * d, p[2])

class Link:
    """The command link into one copy (shim/src/live.rs)."""
    def __init__(s, n): s.n, s.s = n, socket.create_connection(('127.0.0.1', LIVE + n), 5); s.s.settimeout(20); s.f = s.s.makefile('r', encoding='utf-8', errors='replace'); s.ammo = None; s.does = {}
    def say(s, c): s.s.sendall((c + '\n').encode()); return s.f.readline().strip()
    def eyes(s):
        """(age in ms, {number: (team, me, sees, feet)})"""
        w = s.say('eyes').split(); o = {}
        s.able = [float(x) if x else 0 for x in w.pop().split(':')[1:]] if w and w[-1].startswith('able') else None      # newer shims also tell the charge of grenade, super, melee
        if w and w[-1].startswith('ammo'):
            v = [max(0, int(x)) for x in w.pop().split(':')[1:]]; s.ammo = [v[i:i+3] for i in (0, 3, 6)] if len(v) == 9 else None
        does = {}
        for x in w[1:]:
            v = x.split(','); o[int(v[0])] = (int(v[1]), v[2] == '1', v[3] == '1', tuple(map(float, v[4:7])), float(v[7]) if len(v) > 7 else 2.0)
            if len(v) > 10: does[int(v[0])] = (v[8] == '1', int(v[9]), int(v[10]))      # crouched, emote (-1: none), shots so far
        s.does = does; return int(w[0]), o
    def signs(s):
        """{number: (team, place, crouched, emote, shots)} of everybody alive, also while oneself is dead; {} from an older shim."""
        w = s.say('signs').split(); return {int(v[0]): (int(v[1]), tuple(map(float, v[2:5])), v[5] == '1', int(v[6]), int(v[7])) for v in (x.split(',') for x in w[1:])} if w and w[0] == 'signs' else {}
    most = 60      # lines a question (one question a frame); the game takes 4000
    def rays(s, lines):
        """[(from, to)] -> [something solid between?]; empty when the game does not answer."""
        o = []
        for i in range(0, len(lines), s.most):
            a = s.say('rays ' + ' '.join(f'{x:.2f}' for l in lines[i:i+s.most] for p in l for x in p))
            if set(a) - {'0', '1'} or not a: return []
            o += [c == '1' for c in a]
        return o

class Gun:
    """What a player has to know about a gun. best: the metres it likes; far: beyond that it is not worth a shot; beat: seconds between shots; hold: keep the trigger down."""
    def __init__(s, name, kind, mag, beat, best, far, hold=0, sights=6, swap=.65, load=2.0): s.name, s.kind, s.mag, s.beat, s.best, s.far, s.hold, s.sights, s.swap, s.load = name, kind, mag, beat, best, far, hold, sights, swap, load
GUNS = {6375: Gun('The Palindrome', 'hand cannon', 9, .40, (11, 26), 36), 5077: Gun('The Last Word', 'hand cannon', 8, .27, (5, 15), 22, sights=12), 6322: Gun('Thorn', 'hand cannon', 9, .48, (12, 28), 38), 5043: Gun('Eyasluna', 'hand cannon', 10, .44, (12, 27), 37),
        5122: Gun('Doctrine of Passing', 'auto rifle', 45, .10, (6, 19), 28, hold=10, sights=7), 6314: Gun('Matador 64', 'shotgun', 4, .85, (0, 5.5), 6.5, sights=99, load=2.6),
        5263: Gun('1000-Yard Stare', 'sniper', 4, .95, (22, 60), 90, sights=0, swap=.8, load=2.8), 2156: Gun('The Supremacy', 'sniper', 4, .95, (22, 60), 90, sights=0, swap=.8, load=2.8),
        6323: Gun('Gjallarhorn', 'rocket', 2, 1.6, (11, 30), 45, sights=99, swap=1.3, load=3.2), 5084: Gun('Truth', 'rocket', 3, 1.4, (11, 30), 45, sights=99, swap=1.3, load=3.2),
        7378: Gun("Harrowed Qullim's Terminus", 'machine gun', 42, .3, (8, 24), 38, hold=32, sights=9, swap=1.3, load=4.0)}
def armed(who):
    """The guns somebody has: the ones tried by hand above, any other as tools/people.py worked it out (who.json, `arms`: by content index)."""
    if not who: return [GUNS[6375], GUNS[6314]]
    a = who.get('arms') or {}; l = [GUNS.get(c) or (Gun(*a[str(c)]) if str(c) in a else None) for c in (*who['guns'], who.get('heavy'))]; return [g or GUNS[d] for g, d in zip(l[:2], (6375, 6314))] + [g for g in l[2:] if g]
class Style:
    """A way to play. nerve 0..1: how readily one goes in; wait: seconds one holds a place; near: metres to keep from an enemy; apart: how far from the friends."""
    def __init__(s, name, guns, nerve, wait, near, apart, peek): s.name, s.guns, s.nerve, s.wait, s.near, s.apart, s.peek = name, guns, nerve, wait, near, apart, peek
STYLES = {'slayer': Style('slayer', (6375, 6314), .45, (2, 5), 8, 10, .6), 'anchor': Style('anchor', (5043, 5263), .2, (5, 11), 14, 16, .8), 'flanker': Style('flanker', (5077, 6314), .6, (1.5, 4), 6, 22, .4),
          'support': Style('support', (5122, 6314), .4, (2, 5), 7, 7, .5), 'marksman': Style('marksman', (6322, 2156), .3, (4, 8), 13, 14, .8)}
ORDER = ('slayer', 'anchor', 'flanker', 'support', 'marksman')
PLANS = {'hold': 3, 'together': 3, 'split': 3, 'fast': 1}                               # what a team agrees on at the start of a round, and how often: wait for them; go as one; from two sides; at once
class Team:
    """What the players of one team tell each other."""
    def __init__(s): s.spots, s.fallen, s.pushing, s.target, s.lock = {}, {}, 0, {}, threading.Lock(); s.plan, s.plan_at, s.claim, s.bodies, s.won, s.met, s.fresh, s.last = 'together', -99, {}, {}, None, [], True, None   # enemy -> (time, feet); friend -> (time, feet); friend -> the place it holds
    def call(s, who, now, feet):
        if who in s.spots and now - s.spots[who][0] < .7: return                       # nobody reports every step, and nobody gives metres and centimetres
        feet = (feet[0] + random.gauss(0, 1.3), feet[1] + random.gauss(0, 1.3), feet[2]); s.spots[who] = (now, feet); s.last = (now, feet)
        if s.fresh: s.fresh = False; s.met = s.met[-3:] + [feet]                       # where they were first seen this round: people like to do the same again
    def known(s, now, most=8.0): return {k: v for k, v in list(s.spots.items()) if now - v[0] < most}
    def agree(s, now, r):
        """A new round: a new plan."""
        if now - s.plan_at > 14: s.plan_at = now; s.plan = s.plan if s.won and r.random() < .75 else r.choices([p for p in PLANS if s.won is not False or p != s.plan], [n for p, n in PLANS.items() if s.won is not False or p != s.plan])[0]; s.won = False; s.fresh = True;      # what won is done again, what lost is not
        s.claim.clear(); s.spots.clear(); s.bodies.clear(); s.last = None

class Mind:
    """The decisions, without the game: think(what is known) -> what to do. Tested by tools/squadtest.py."""
    def __init__(s, me, team, skill=3, rng=None, style='slayer', guns=None):
        s.me, s.team, s.react, s.speed, s.err, s.slow = me, team, *level(SKILLS, skill); s.head = level(HANDS, skill)[5]; s.hand = tuple(round(x, 4) for x in level(HANDS, skill)[:5]); s.r = rng or random.Random(me * 77 + 1); s.style = STYLES[style]; s.guns = [g if isinstance(g, Gun) else GUNS[g] for g in (guns or s.style.guns)]
        s.since, s.last_foes, s.gone, s.track, s.side, s.turn_at = {}, {}, {}, 0, 1, 0; s.gun, s.shots, s.fired, s.reload, s.punch, s.nade = 0, [0, 0], 0, 0, 0, 0; s.wob, s.wob_at, s.hurt, s.hp, s.foe_hp, s.super = (0, 0), 0, -99, 2.0, {}, None
        s.special, s.fits, s.cover_at, s.heat = 0, None, -99, 0.0; s.born()      # heat 0..1: how late in the round it is; the later, the bolder
    def temper(s, who):
        """The person behind it: the style, but bolder or shyer and more or less patient."""
        if who: y = s.style; s.style = Style(y.name, y.guns, min(.95, max(.05, y.nerve + who['nerve'])), tuple(x * who['wait'] for x in y.wait), y.near, y.apart, y.peek)
    def born(s):
        """Alive again, or a new round."""
        s.hp = 2.0; s.gun, s.shots, s.reload, s.cover, s.mode = 0, [0, 0], 0, None, 'roam'; s.mag = [s.guns[0].mag, min(s.guns[1].mag, s.special)]; s.since.clear(); s.gone.clear()
        s.place, s.place_at, s.stay, s.look, s.look_at = None, -99, 0, None, -99; s.burst, s.out, s.hide, s.go_in, s.contact = 0, 3, 0, None, -99; s.lie, s.lie_at = None, -99; s.known_since = {}; s.own = {}; s.bold = {}; s.haste = {}; s.hunt = None; s.chase, s.bored = {}, {}; s.after, s.after_at = None, -99; s.moved = False      # moved: next time from another place than the last
    def room(s, i): n = s.fits[i] if s.fits else s.guns[i].mag; return n if i == 0 else min(n, s.special)
    def choose(s, now, me, seen):
        """Whom to shoot at: near ones first, hurt ones, and the one a friend is already shooting at."""
        def cost(k): d = dist(me, seen[k]); return d - 8 * sum(1 for f, t in s.team.target.items() if f != s.me and t == k) - (4 if k == s.last_foes.get('now') else 0) - 9 * (2 - s.foe_hp.get(k, 2))
        return min(seen, key=cost)
    def dare(s, now, foe, d, lone, mates, foes):
        """Go in? Decided once for each meeting, and again only when things have changed: they are nearly dead, one of them fell, or it hurts."""
        weak, well = s.foe_hp.get(foe, 2) < .95, s.hp > 1.35
        why = (foe, weak, well, mates > foes, lone)
        if s.go_in is None or s.go_in[0] != why:
            p = s.style.nerve * .35 + .4 * s.heat + ((.4 if d < 12 else .12) if weak else 0) + (.08 if mates > foes else -.12 if mates < foes else 0) + (.0 if lone else -.35) + (.2 if s.team.plan == 'fast' else -.1 if s.team.plan == 'hold' else 0) - (0 if well else .4) - max(0, d - 16) * .03       # chasing the one who is nearly dead is how one dies oneself
            s.go_in = (why, s.r.random() < p)
        return s.go_in[1]
    def draw(s, o, i, now):
        """The other gun, if it is not out already."""
        if s.gun != i and now > s.reload: o['press'].append('Y'); s.gun = i; s.reload = now + s.guns[i].swap
    def think(s, now, feet, friends, seen, near, teams):
        """feet; friends {n: feet}; seen {enemy: feet} in sight; near {enemy: feet} on the radar; teams (alive with me, enemies known alive).
        -> dict: mode, aim (point) or None, go (point) or None, strafe -1..1, fire, press [buttons], hold, still (no steps), low (crouch), run, round (avoid what they see)"""
        o = dict(aim=None, go=None, strafe=0, fire=False, press=[], back=False); mates, foes = teams
        for k in list(s.since):
            if k not in seen and now - s.gone.get(k, now) > .35: s.since.pop(k); s.gone.pop(k, None)
        for k in seen: s.bold[k] = s.bold[k] if k in s.since else s.r.random() < s.head
        for k in seen: s.haste[k] = s.haste[k] if k in s.since else abs(s.r.gauss(0, 1))      # not always as quick
        for k in seen: s.own[k] = now; s.since.setdefault(k, now); s.gone[k] = now; s.team.call(k, now, seen[k])
        spots = s.team.known(now, 12.0)
        reach = max(g.far for i, g in enumerate(s.guns) if i == 0 or s.mag[1]); hit = {k: p for k, p in seen.items() if dist(feet, p) < reach + (4 if s.mode in ('fight', 'back off') else 0)}
        if hit: return s.done(s.fight(o, now, feet, friends, hit, mates, foes))
        if seen: k = min(seen, key=lambda k: dist(feet, seen[k])); s.team.target.pop(s.me, None); s.mode = 'support'; o['place'] = seen[k]; return s.done(o)       # too far for these guns: closer, and not across the open
        s.team.target.pop(s.me, None); s.burst = 0 if now - s.fired > 1.5 else s.burst; fresh = min(spots.items(), key=lambda x: (now - x[1][0]) * 3 + dist(feet, x[1][1]), default=None); age = now - fresh[1][0] if fresh else 99
        if s.mag[s.gun] < s.room(s.gun) * (.5 if age < 3 or near else .85) and s.mag[s.gun] < (s.special if s.gun else 999) and now > s.reload: o['press'].append('X'); s.reload = now + s.guns[s.gun].load; s.mag[s.gun] = s.room(s.gun)
        if s.gun == 1 and not s.mag[1] and not s.room(1): s.draw(o, 0, now)
        if s.hp < 1.5 and spots and s.cover and now - s.hurt < 8: s.mode = 'heal'; f = min(spots.values(), key=lambda v: dist(v[1], feet)); o['go'] = s.cover if dist(feet, s.cover) > .8 else None; o['aim'] = up(f[1], HEAD); o['low'] = o['go'] is None; return s.done(o)      # get well first, with an eye on where they would come from
        if now < s.hide and s.cover: s.mode = 'cover'; o['go'] = s.cover if dist(feet, s.cover) > .8 else None; o['aim'] = up(fresh[1][1], HEAD) if fresh else None; return s.done(o)      # a few shots, then out of sight for a moment
        fallen = {k: v for k, v in s.team.fallen.items() if k != s.me and k not in friends and now - v[0] < 60}
        if age < 2.5 and now < s.reload and s.cover: s.mode = 'reload'; o['go'] = s.cover; o['aim'] = up(fresh[1][1], HEAD); return s.done(o)
        for k in near:                                                                 # after one for seven seconds and never seen them: enough, do something else for a while
            a, b = s.chase.get(k, (now, now)); s.chase[k] = (a if now - b < 3 else now, now)
            if now - s.chase[k][0] > 7: s.bored[k] = now + s.r.uniform(7, 12); s.chase.pop(k)
        near = {k: p for k, p in near.items() if now > s.bored.get(k, -99)}
        if near: return s.done(s.close(o, now, feet, near, friends, mates, foes))
        s.lie = None
        if fallen:
            k = min(fallen, key=lambda k: dist(feet, fallen[k][1])); d = dist(feet, fallen[k][1]); danger = any(now - t < 5 and dist(p, fallen[k][1]) < 14 for t, p in spots.values())
            if d < 60 and (not danger or mates > foes or d < 3 and age > 1.5): s.mode = 'revive'; o['go'] = None if d < 1.6 else fallen[k][1]; o['hold'] = d < 2.2; o['round'] = True; o['aim'] = up(fresh[1][1], HEAD) if fresh and d < 2.2 else None; return s.done(o)
        if fresh:
            k, p = fresh[0], fresh[1][1]; d = dist(feet, p); push = s.hp > 1.2 and (foes == 1 and mates > 1 and now - s.team.pushing > 10 or s.foe_hp.get(k, 2) < .8 and age < 3 and d < 12)       # ahead by one there is no hurry: they have to come for their friend
            if s.known_since.get(k, (0, 0))[0] != fresh[1][0]: s.known_since[k] = (fresh[1][0], s.r.uniform(*s.style.wait) * (.5 if s.team.plan == 'fast' else 1) * (1 - .75 * s.heat), s.r.random())       # a new meeting: how long to wait this time, and what then
            _, wait, dice = s.known_since[k]
            if 9 < d < 26 and .4 < age < 4 and now - s.nade > 30 and dice < .4: o['press'].append('LB'); s.nade = now; o['aim'] = up(p, .6); s.mode = 'grenade'; return s.done(o)       # where they went out of sight
            if not push and age < 4 and now - s.own.get(k, -99) > max(1, wait) and d > 9: s.mode = 'support'; o['place'] = p; return s.done(o)       # a friend is at it: to a place that sees them too, not to stand and stare
            if not push and age < min(wait, 9): s.mode = 'hold'; o['aim'] = up(p, HEAD); o['low'] = d < 16 and dice > .5; o['shift'] = age > 1.5 and (dice < .6 or s.moved); s.moved = s.moved and age < 3; return s.done(o)        # they come back round the same corner more often than not; stay, or watch it from another side
            if not push and mates > foes and s.team.bodies and dice > .6 * s.heat: s.mode = 'guard'; o['place'] = max(s.team.bodies.values())[1]; return s.done(o)       # and that is where they will come to
            if push or dice < s.style.nerve + .5 * s.heat: s.mode = 'hunt'; o['go'] = p; o['round'] = not push and (dice < .5 or s.style.name == 'flanker')
            else: s.mode = 'move'; o['place'] = p                                       # not in after them: a place that looks at theirs
            if d < 14: o['aim'] = up(p, HEAD)
            if d < 2.5: s.team.spots.pop(k, None)
            if o['go'] and d < 9 and s.mag[1] and s.guns[1].kind == 'shotgun': s.draw(o, 1, now)
            return s.done(o)
        s.mode = 'roam'; s.go_in = None; lead = min(friends, default=None)
        if s.gun == 1 and s.guns[1].kind == 'shotgun': s.draw(o, 0, now)
        if s.team.plan in ('together', 'fast') and lead is not None and lead < s.me and s.style.name != 'flanker':
            # Behind the leader: set off when far behind, and stay with it until close again; not one step after them, one to the own post, back and forth.
            d = dist(feet, friends[lead])
            if s.after and d < max(5, s.style.apart - 2): s.after = None; s.after_at = now
            elif s.after and (dist(s.after, friends[lead]) > 7 or dist(feet, s.after) < 2.5): s.after = friends[lead]
            elif not s.after and d > s.style.apart + 6 and now - s.after_at > 5: s.after = friends[lead]
            if s.after: o['go'] = s.after; o['run'] = True; return s.done(o)
        else: s.after = None
        if s.team.bodies and mates > foes and now - max(v[0] for v in s.team.bodies.values()) < 14: s.mode = 'guard'; o['place'] = max(s.team.bodies.values())[1]; return s.done(o)
        o['place'] = None
        return s.done(o)
    def fight(s, o, now, feet, friends, seen, mates, foes):
        t = s.choose(now, feet, seen); s.last_foes['now'] = t; s.team.target[s.me] = t; p = seen[t]; d = dist(feet, p); g = s.guns[s.gun]; lone = len(seen) == 1; helped = any(dist(feet, f) < 18 for f in friends.values()); alone = not lone and not helped; weak = s.foe_hp.get(t, 2) < .95
        if s.mode not in ('fight', 'back off'): s.contact = now
        s.mode = 'fight'; second = s.guns[1]
        # the right gun: the shotgun only where it kills, the sniper only from afar and while they are not on us
        if second.kind == 'shotgun': want = 1 if s.mag[1] and (d < 5.5 or s.gun == 1 and d < 8) else 0
        else: want = 1 if s.mag[1] and d > (18 if s.gun == 1 else 24) and s.hp > 1.2 else 0
        if want != s.gun: s.draw(o, want, now); g = s.guns[s.gun]
        settled = min(1, (now - s.since[t]) / 1.1); spread = s.err * (1.9 - 1.4 * settled)
        if now - s.wob_at > .22: s.wob, s.wob_at = (s.r.gauss(0, spread), s.r.gauss(0, spread * .6)), now
        o['aim'] = up(p, HEAD if s.bold.get(t) and settled > .5 and g.kind != 'shotgun' or g.kind == 'sniper' and s.r.random() < .5 else CHEST); o['wob'] = s.wob; o['foe'] = p; o['sights'] = d > g.sights
        if now > s.turn_at: s.side = -s.side if s.r.random() < .75 else s.side; s.turn_at = now + s.r.uniform(.35, 1.2); o['jump'] = d < 20 and g.kind != 'sniper' and s.r.random() < .12       # not like a pendulum
        o['strafe'] = 0 if g.kind == 'sniper' and s.r.random() < .8 else s.side
        ready = now - s.since[t] > .12 + .3 * s.react * (1 + .5 * s.haste.get(t, 0)) + (.15 if o['sights'] else 0) + (.3 if g.kind == 'sniper' else 0) and now > s.reload and s.mag[s.gun] > 0
        if d < 2.9 and now - s.punch > 1.5 and (s.foe_hp.get(t, 2) < 1.0 or now - s.fired > .3 and s.fired > s.since[t] and s.gun == 1 or not s.mag[s.gun] or now < s.reload): o['press'].append('RB'); s.punch = now     # a punch ends it, or there is nothing else
        elif ready and d < g.far and now - s.fired > max(g.beat, s.slow if not g.hold else 0) * (1 + max(0, d - g.best[1]) * .03): o['fire'] = True; s.fired = now; s.burst += 1
        if s.super and d < 9 and (len(seen) > 1 or s.hp < .9) and now - s.super > 0: o['press'].append('SUPER'); s.super = None
        # where to stand
        low = s.hp < 1.0 and not (weak and d < 8) or s.mag[s.gun] == 0 and now > s.reload
        if (alone or low) and s.cover and d > 4: o['go'] = s.cover; s.mode = 'back off'; s.hide = now + s.r.uniform(.8, 1.8); return o
        if s.burst >= s.out and s.cover and d > 9 and not weak:                       # shown long enough: away for a moment, then again
            s.burst = 0; s.out = s.r.randint(2, 5) if not g.hold else s.r.randint(8, 16)
            if s.r.random() < s.style.peek: s.hide = now + s.r.uniform(.6, 1.6); s.moved = s.r.random() < .5
        if now < s.hide and s.cover: o['go'] = s.cover; s.mode = 'back off'; return o
        if s.dare(now, t, d, lone, mates, foes) and (d > g.best[0] + 1): o['go'] = p; return o
        if d < s.style.near and not (s.gun == 1 and s.mag[1]) and not weak: o['away'] = p; return o       # they want to come close: give ground, shooting
        if d > g.best[1] + 4 and now - s.contact > 1.5 and s.hp > 1.4: o['closer'] = p       # hits are rare from here
        return o
    def close(s, o, now, feet, near, friends, mates, foes):
        """Somebody close by whom one cannot see (the radar): wait for them with the right gun, or go round the corner."""
        k = s.hunt[0] if s.hunt and s.hunt[0] in near and now - s.hunt[2] < 4 else min(near, key=lambda k: dist(feet, near[k])); d = dist(feet, near[k]); o['aim'] = up(near[k], HEAD)       # one at a time
        if s.lie is None or s.lie[0] != k:
            p = s.style.nerve * .5 + .5 * s.heat + (.35 if mates > foes else 0) + (.4 if s.foe_hp.get(k, 2) < .95 else 0) + (.2 if any(dist(feet, f) < 10 for f in friends.values()) else -.1) - (.4 if s.hp < 1.4 else 0)
            s.lie = (k, s.r.random() < p, now + s.r.uniform(1.5, 4.5))
        if d < 8 and s.mag[1] and s.guns[1].kind == 'shotgun': s.draw(o, 1, now)
        if s.lie[1]:                                                                  # to where it was believed when that was decided, not after every new guess
            if s.hunt is None or s.hunt[0] != k or dist(s.hunt[1], near[k]) > 6 and now - s.hunt[2] > 2.5 or dist(s.hunt[1], feet) < 2: s.hunt = (k, near[k], now)
            s.mode = 'corner'; o['go'] = s.hunt[1]; return o
        s.mode = 'ambush'; o['low'] = d > 3
        if d < 5 and not s.mag[1]: o['away'] = near[k]; o['low'] = False                # nothing for close quarters: keep away from it
        elif now > s.lie[2]: o['shift'] = True; s.lie = (k, s.r.random() < s.style.nerve, now + s.r.uniform(1.2, 3.5))
        return o
    def done(s, o):
        o['mode'] = s.mode; return o

class Player(threading.Thread):
    """One test player: its game's link, its mind, and its way through the map."""
    def __init__(s, n, world, teams, skill, end, log, style='slayer', guns=None):
        super().__init__(daemon=True); s.n, s.w, s.teams, s.skill, s.end, s.log, s.style, s.guns = n, world, teams, skill, end, log, style, guns; s.k = None; s.mind = None; s.num = None; s.way, s.way_at, s.way_to, s.stuck, s.stuck_at, s.detour, s.count = None, -9, None, None, 0, None, collections.Counter()
        s.crew = None; s.eye, s.face = {}, 0.0; s.who = None; s.paced = collections.deque(); s.lift_at, s.lifted = -9, False; s.leap = None; s.pressed = -9; s.klass = 0; s.hand_of = None; s.pings = {}; s.been = collections.deque(maxlen=5); s.side_of, s.side_at = 1, -9; s.free, s.free_at = {}, -9; s.trail, s.foe_hp, s.shot_at = {}, {}, -9; s.off, s.pulled = 99, None; s.post, s.post_at, s.stay, s.looks, s.look_at, s.crouched, s.ran, s.firm, s.toward, s.about, s.post_for, s.slow, s.home, s.unseen, s.blip, s.seen_at, s.blip_at = None, -99, 0, [], -99, False, -9, None, None, None, None, 0, None, None, None, -99, -99; s.r = random.Random(n * 1000 + int(time.time()))
    def run(s):
        while time.time() < s.end:                                                     # a game that is not up yet, or went away: try again until it is there
            try:
                s.k = Link(s.n)
                while time.time() < s.end: t = time.time(); s.tick(t); time.sleep(max(.01, .075 - (time.time() - t)))
            except (AttributeError, TypeError, KeyError, NameError, ZeroDivisionError): traceback.print_exc(); s.count['errors'] += 1; time.sleep(.2)
            except (OSError, ValueError, IndexError) as e: print(f'player {s.n}: waiting for its game ({type(e).__name__})', flush=True); time.sleep(4)
    def tick(s, now):
        age, all_ = s.k.eyes(); mine = next(((i, x) for i, x in all_.items() if x[1]), None)
        if age > 700 or not mine:                                                     # down, or no match
            if s.mind and s.num is not None and s.mind.mode != 'down': s.mind.team.fallen[s.num] = (now, s.feet); s.fell(now); s.mind.mode = 'down'; s.count['down'] += 1; s.mind.team.target.pop(s.num, None); s.mind.team.claim.pop(s.num, None)
            if s.mind and age < 40000 and now - s.stuck_at > 1: s.stuck_at = now; s.k.say('tap X 6')      # come back, where the mode allows it. Never in the menus: it would press things there
            time.sleep(.15); return
        s.num, (team, _, _, s.feet, hp) = mine; feet = s.feet
        if s.mind is None or s.mind.team is not s.teams[team] or s.mind.me != s.num: s.mind = Mind(s.num, s.teams[team], s.skill, s.r, s.style, s.guns); s.mind.mode = 'down'; s.mind.temper(s.who)
        m = s.mind; m.heat = min(1, max(0, (now - m.team.plan_at - 22) / 45))
        for i, x in all_.items():                                                      # how everybody moves, over the last fifth of a second
            t = s.trail.setdefault(i, collections.deque(maxlen=4)); t.append((now, x[3]))
            if x[0] != team:
                if x[4] < s.foe_hp.get(i, 2) - .04 and now - s.shot_at < .35: s.count['hits'] += 1
                s.foe_hp[i] = x[4]
                if x[2]: m.foe_hp[i] = x[4]                                            # the bar over their head: only for those in sight
        if s.hand_of != (s.k, m.hand): s.k.say('hand ' + ' '.join(map(str, m.hand))); s.hand_of = (s.k, m.hand)
        if m.mode == 'down': s.born(now, m, feet, len(all_))
        if hp < m.hp - .05: m.hurt = now
        if s.crew and s is s.crew[0]:                                                  # whoever is none of us is a person: learn from them
            ours = {p.num for p in s.crew}
            if None not in ours and len(ours) == len(s.crew):
                for i, x in all_.items():
                    if i not in ours: s.w.person(i, now, up(x[3], EYE))
        s.rounds(); m.hp = hp; m.team.fallen.pop(s.num, None); friends = {i: x[3] for i, x in all_.items() if x[0] == team and i != s.num}; foes = {i: x[3] for i, x in all_.items() if x[0] != team}
        if len(s.trail[s.num]) < 2 or abs(s.trail[s.num][0][1][2] - feet[2]) < .5: s.firm = feet
        with s.w.lock: s.w.walk(f'p{s.n}', tuple(round(x, 2) for x in up(feet, EYE)))
        seen = s.notice(now, feet, {i: x[3] for i, x in all_.items() if x[0] != team and x[2]}); near = s.radar(now, feet, {i: p for i, p in foes.items() if i not in seen})
        if m.last_foes.get('all', 0) > len(foes): m.team.pushing = now; [m.team.bodies.__setitem__(k, m.team.spots.pop(k)) for k in list(m.team.spots) if k not in foes]
        [m.team.bodies.pop(k, None) for k in list(m.team.bodies) if k in foes]; m.last_foes['all'] = len(foes)
        if not foes and m.team.met: m.team.won = True
        if now - s.blip_at > 1.5:                                                     # the outer ring of the radar: somebody moves over there, no more
            b = [p for i, p in foes.items() if 13 <= dist(feet, p) < 32 and math.dist(s.speed(i), (0, 0, 0)) > 2.5]
            if b: p = min(b, key=lambda p: dist(p, feet)); s.blip, s.blip_at = (p[0] + s.r.gauss(0, 4), p[1] + s.r.gauss(0, 4), p[2]), now
        if seen: s.seen_at = now
        if (seen or m.team.known(now, 3)) and now - m.cover_at > .8: m.cover_at = now; s.find_cover(m, feet, min((seen or {k: v[1] for k, v in m.team.known(now, 3).items()}).values(), key=lambda p: dist(p, feet)))
        o = m.think(now, feet, friends, seen, near, (len(friends) + 1, len(foes))); s.count[o['mode']] += 1
        if o['mode'] == 'corner' and m.hunt and o['go'] is not None and math.dist(m.hunt[1][:2], feet[:2]) < 3.5 and abs(m.hunt[1][2] - feet[2]) < 1.5:
            with s.w.lock: c = [up(s.w.p[i], -EYE) for i in s.w.nearby(up(m.hunt[1], EYE), 3.5) if i < s.w.nav and 2.4 < abs(s.w.p[i][2] - EYE - feet[2]) < 9]
            if c: q = min(c, key=lambda q: math.dist(q[:2], m.hunt[1][:2]) + .3 * abs(q[2] - feet[2])); m.hunt = (m.hunt[0], q, now); o['go'] = q; s.count['other floor'] += 1      # the radar says here, and nobody is here: then above or below
        if o['mode'] in ('roam', 'move', 'guard', 'support') and not o['go']: s.take_post(now, m, feet, friends, o)
        elif o.get('closer') and s.w.place: s.take_post(now, m, feet, friends, dict(o, place=o['closer'], mode='support')) if s.post_for != 'support' or now - s.post_at > 4 or not s.post else None; o['go'] = up(s.post, -EYE) if s.post and dist(up(s.post, -EYE), feet) > 1.6 else None
        elif o.get('shift') and now - s.post_at > 3: s.take_post(now, m, feet, friends, dict(o, place=next((v[1] for v in sorted(m.team.spots.values(), reverse=True)), None)), True)
        if o['mode'] == 'hold' and s.post and now < s.post_at + 6 and dist(up(s.post, -EYE), feet) > 1.5: o['go'] = up(s.post, -EYE)
        s.act(now, feet, o)
        if TRACK: s.note(now, feet, o, all_)
    def fell(s, now):
        """Dead, though nobody has hurt or seen one: the ground did it."""
        t = s.trail.get(s.num, ()); falling = len(t) > 1 and t[0][1][2] - t[-1][1][2] > 1.0; i = s.w.close(up(s.feet, EYE)); off = falling or i is None or s.w.odd(i) > .3 or dist(s.w.p[i], up(s.feet, EYE)) > 3       # a shot from nowhere can kill at once as well: so only off the arena, or below its floor
        if off and now - s.mind.hurt > 4 and (falling or not s.mind.team.known(now, 6)) and s.mind.hp > 1.9 and s.home and dist(s.home, s.feet) > 12:
            with s.w.lock: s.w.died(up(s.firm or s.feet, EYE))      # the last firm ground, not the air below
            s.count['fell'] += 1
    def notice(s, now, feet, sight):
        """Of those in plain view (the game only tells whether a line between two bodies is free, all round), the ones a person would have noticed by now: in front, later towards the edge of the picture and far off;
        behind one's back only by the steps close by or by being hit. Until then nothing happens: no turning, no word to the others."""
        m = s.mind; out = {}
        for k in list(s.eye):
            if k not in sight and now - s.eye[k][2] > 1.5: s.eye.pop(k)
        for k, p in sight.items():
            d = dist(feet, p); off = abs(wrap(math.atan2(p[1] - feet[1], p[0] - feet[0]) - s.face)); steps = d < 6 and math.dist(s.speed(k), (0, 0, 0)) > 4; hit = now - m.hurt < .5
            view = off < .70 or off < 1.2 and k in s.eye and s.eye[k][1]                   # 40 degrees to either side, a little more for somebody already known
            e = s.eye.setdefault(k, [now, False, now]); again = now - e[2] > .4 and e[1]; e[2], late = now, e[2]
            if not (view or steps or hit): e[0] = now; e[1] = e[1] and now - late < .4; continue
            if again: e[0], e[1] = now - m.react * .55, False                             # back round the same corner: expected, so quicker
            if not e[1]:
                if len(e) < 4: e.append(math.exp(s.r.gauss(0, .3)))
                need = m.react * e[3] * (1 + .9 * min(off, 1.2) / .7 + d / 70) + (.25 if hit and not view else 0)
                if now - e[0] >= need: e[1] = True; del e[3:]
            if e[1]: out[k] = p
        return out
    def radar(s, now, feet, foes):
        """What the radar tells of those out of sight: which side, about how far, and only of somebody who runs. Looked at once a second. Never the very spot: they used to aim at heads through walls."""
        for i, p in foes.items():
            if dist(feet, p) < 14 and math.dist(s.speed(i), (0, 0, 0)) > 3.6 and now - s.pings.get(i, (0,))[0] > 1.0: a = math.atan2(p[1] - feet[1], p[0] - feet[0]) + s.r.gauss(0, .3); d = max(3, dist(feet, p) * s.r.uniform(.7, 1.3)); s.pings[i] = (now, (feet[0] + math.cos(a) * d, feet[1] + math.sin(a) * d, feet[2]))
        return {i: s.pings[i][1] for i in foes if i in s.pings and now - s.pings[i][0] < 1.6}
    def born(s, now, m, feet, all_):
        m.born(); s.way = None; s.post = None; s.toward = s.about = None; s.been.clear(); s.crouched = False; s.pulled = None
        if now - m.team.plan_at > 14: m.team.agree(now, s.r)
        if now - m.team.plan_at < 2 and all_ >= 4:                                               # everybody up again: a round began here. Remember it: the others start at the other end
            with s.w.lock: s.w.begun(feet)
            s.home = feet
    def theirs(s, feet):
        """Where they probably come from, without having seen them: the other start, or the far end of the map."""
        if s.blip and T_now() - s.blip_at < 7: return s.blip
        if s.mind.team.last and s.r.random() < .8 - (T_now() - s.mind.team.last[0]) / 60: return s.mind.team.last[1]
        if s.mind.team.met and s.r.random() < .55: return s.r.choice(s.mind.team.met)
        h = s.home or feet; c = [q for q in s.w.starts if dist(q, h) > 30] or [up(s.w.p[i], -EYE) for i in s.w.place[::7]]
        return max(c, key=lambda q: dist(q, h)) if c else None
    def take_post(s, now, m, feet, friends, o, fast=False):
        """Go to a place worth holding, watch its lines for a while, then to the next."""
        target = o.get('place'); team = m.team
        # A place once chosen stays chosen until it is reached, or something happens: whom it is about has moved on by more than 12 m, or from scouting it turns to somebody known. Not at every change of mind.
        new = target is not None and (s.about is None or dist(target, s.about) > 12)
        if s.post is None or new and now - s.post_at > 3 or s.toward is None: s.toward = target or s.theirs(feet) or feet
        e = up(s.toward, EYE)
        if not s.w.place: 
            if s.post is None or dist(up(s.post, -EYE), feet) < 3 or now - s.post_at > 9: s.post = up(s.somewhere(feet, now) or feet, EYE); s.post_at = now
            o['go'] = up(s.post, -EYE); return
        there = s.post and dist(up(s.post, -EYE), feet) < 1.6
        quiet = now - max([team.plan_at, s.seen_at, s.blip_at - 4] + [v[0] for v in team.spots.values()])           # nothing going on: up to them, and do not linger
        if there and s.stay is None: s.stay = now + s.r.uniform(*m.style.wait) * {'hold': 1.0, 'fast': .2}.get(team.plan, .5) * max(.1, 1 - quiet / 14) * (1 - .8 * m.heat); s.looks = s.w.lines(up(feet, EYE), e, 5, s.r)
        if new and now - s.post_at > 3: s.post = None
        s.post_for = o['mode']
        if s.post is None or s.stay and now > s.stay or now - s.post_at > 25 or fast:
            if s.post is not None or not new: s.toward = target or s.theirs(feet) or feet; e = up(s.toward, EYE)
            others = [p for k, p in team.claim.items() if k != s.num and k in friends] + ([up(p, EYE) for p in friends.values()] if team.plan == 'together' else [])
            with s.w.lock: p = s.w.post(up(feet, EYE), e, m.guns[m.gun].best, others, s.r, target is not None, been=s.been) or s.w.post(up(feet, EYE), e, (5, 40), others, s.r, False, 38 if quiet > 8 else 55, .62 if quiet < 5 and m.heat < .3 else .35, been=s.been)
            if quiet > 13 and target is None and s.w.place:                          # long quiet: somewhere else in the arena altogether
                c = [i for i in s.r.sample(s.w.place, min(60, len(s.w.place))) if s.w.odd(i) < .3 and dist(s.w.p[i], feet) > 18 and all(dist(s.w.p[i], v) > 14 for v in s.been)]; p = min((s.w.p[i] for i in c), key=lambda q: dist(q, e) + s.r.uniform(0, 45), default=p); s.stay = None
            if p is None: p = up(s.somewhere(feet, now) or feet, EYE)
            s.post, s.post_at, s.stay, s.about = p, now, None, target; s.been.append(p); team.claim[s.num] = p; there = False; s.unseen = up(target, EYE) if target and (s.r.random() < .7 or o['mode'] == 'guard') else None
        if not there: o['go'] = up(s.post, -EYE); o['round'] = s.unseen is not None; o['run'] = target is None or o['mode'] == 'support'; return
        if s.looks: o['aim'] = up(s.looks[int((now - s.post_at) / 1.9) % len(s.looks)], -.1); o['calm'] = True; o['low'] = m.style.wait[1] > 7 and target is not None
    def rounds(s):
        """The real magazines and what is left for the special weapon, as the game's own HUD has them."""
        a, m = s.k.ammo, s.mind
        if not a or a[0][1] < 1: return
        if a[m.gun][0] < m.mag[m.gun]: s.count['shots'] += int(m.mag[m.gun] - a[m.gun][0]); m.shots[m.gun] += int(m.mag[m.gun] - a[m.gun][0])
        m.mag = [a[0][0], a[1][0]]; m.special = a[1][0] + a[1][2]; m.fits = [max(1, a[0][1]), max(1, a[1][1])]
    def somewhere(s, feet, now):
        """Nothing known and no places either: a known point some way off, rather towards where the others start."""
        with s.w.lock: c = s.r.sample(s.w.p, min(60, len(s.w.p))) if s.w.p else []
        c = [up(p, -EYE) for p in c if dist(p, feet) > 6]; far = s.theirs(feet)
        return min(c, key=lambda p: dist(p, far) + s.r.uniform(0, 30)) if c and far else s.r.choice(c) if c else far
    def find_cover(s, m, feet, foe):
        """A place within a few steps that the enemy cannot see and that can be reached in a straight line."""
        c = [step(feet, k * pi / 5, d) for d in (2.5, 4.5) for k in range(10)]; e = up(foe, HEAD); q = []
        for p in c: q += [(up(feet, .7), up(p, .7)), (e, up(p, CHEST)), (up(p, .7), up(p, -1.2))]
        a = s.k.rays(q); ok = [p for i, p in enumerate(c) if len(a) == len(q) and not a[3*i] and a[3*i+1] and a[3*i+2]]; m.cover = min(ok, key=lambda p: dist(p, feet) - .3 * dist(p, foe)) if ok else None
    def count_rounds(s, n):
        """The game side counts the times the trigger was really pulled."""
        if not s.k.ammo and s.pulled is not None and n and n > s.pulled: s.mind.mag[s.mind.gun] = max(0, s.mind.mag[s.mind.gun] - (n - s.pulled)); s.mind.shots[s.mind.gun] += n - s.pulled; s.count['shots'] += n - s.pulled
        s.pulled = n
    def check(s, m):
        """For tests: where the gun points at the moment of the shot, against where the enemy is."""
        w = s.k.say('me').split(); _, a = s.k.eyes(); f = m.last_foes.get('now')
        if len(w) < 6 or f not in a or s.num not in a: return
        e, p = up(a[s.num][3], EYE), a[f][3]; d = dist(e, p); t = math.atan2(p[1] - e[1], p[0] - e[0]); z = e[2] - math.tan(float(w[5])) * math.dist(e[:2], p[:2]) - p[2]
        print(f"shot {s.n}->{f} at {d:5.1f} m: beside {wrap(float(w[3]) - t) * d:+.2f} m, height {z:.2f}, gun {m.gun}, mag {m.mag[m.gun]}, sees {a[f][2]}, foe {a[f][4]:.2f}, own {m.hp:.2f}", flush=True)
    def speed(s, i):
        t = s.trail.get(i, ())
        if len(t) < 2 or t[-1][0] - t[0][0] < .05 or dist(t[0][1], t[-1][1]) > 4: return (0, 0, 0)
        return tuple((b - a) / (t[-1][0] - t[0][0]) for a, b in zip(t[0][1], t[-1][1]))
    def heading(s, now, feet, goal, unseen=None):
        """The way to a point: along known ground if there is any, and round what is in the way."""
        # The way stays while the goal does, unless one has got off it: worked out anew every few seconds it flipped between two of the same length, and he with it.
        off = not s.way or len(s.way[1]) and min(dist(up(q, -EYE), feet) for q in s.way[1][:8]) > 5
        if s.way_to is None or dist(s.way_to, goal) > 3 or off and now - s.way_at > 1.5 or now - s.way_at > 20:
            with s.w.lock: s.way = s.w.way(up(feet, EYE), up(goal, EYE), unseen)
            s.way_to, s.way_at = goal, now
        t = goal
        if s.way and len(s.way[1]) > 1 and dist(feet, goal) > 4: t = next((up(q, -EYE) for q in s.way[1] if dist(up(q, -EYE), feet) > 2.4), goal); s.way = (s.way[0], s.way[1][next((i for i, q in enumerate(s.way[1]) if dist(up(q, -EYE), feet) > 1.6), 0):])
        want = math.atan2(t[1] - feet[1], t[0] - feet[0])
        s.paced.append((now, feet))                                                   # to and fro in one place for four seconds, however busily: this way is none, for anybody, and the plan is dropped
        while now - s.paced[0][0] > 5.2: s.paced.popleft()
        if now - s.paced[0][0] > 4.6 and len(s.paced) > 25 and dist(feet, goal) > 2.5 and all(math.dist(q[:2], s.paced[0][1][:2]) < 5 for _, q in s.paced):       # on the flat: jumping up a wall is no headway
            with s.w.lock: s.w.hinder(up(t, EYE)); s.w.hinder(up(goal, EYE))
            s.paced.clear(); s.way = None; s.post = None; s.count['gave up'] += 1; m = s.mind; m.hunt = None
            if m.lie: m.lie = (m.lie[0], False, now + 5)
        # Up a ledge: only where the way really has a step in it (not on stairs or a slope, there one walks), only from the ground and only as high as it is. The landing is picked before and held till one is up.
        # They used to take off with a full double jump on every flight of stairs, came down on the wrong side at eight metres and began again (the user: "like playing Ramblinnn but he has one hand").
        if s.leap and (now > s.leap[1] or feet[2] > s.leap[0][2] - .3 and math.dist(feet[:2], s.leap[0][:2]) < 1.2): s.leap = None
        if s.leap is None and s.way and s.on_ground(now, feet) and now - s.lift_at > .8:
            q = [feet] + [up(x, -EYE) for x in s.way[1][:6]]; far = 0
            for a, b in zip(q, q[1:]):
                far += math.dist(a[:2], b[:2])
                if far > 3.4: break
                if b[2] - a[2] > .75 and b[2] - a[2] > .8 * math.dist(a[:2], b[:2]) and b[2] - feet[2] > .75 and math.dist(feet[:2], b[:2]) < 3.4:
                    s.leap = (b, now + 1.9, b[2] - feet[2]); s.lift_at = now; s.lifted = 0; s.count['ledge'] += 1; return math.atan2(b[1] - feet[1], b[0] - feet[0]), 5
        if s.leap:
            w = math.atan2(s.leap[0][1] - feet[1], s.leap[0][0] - feet[0]); over = feet[2] - s.leap[0][2]
            if s.leap[2] > 1.35 and not s.lifted and now - s.lift_at > .34: s.lifted = 1; return w, 6                        # too high for one jump
            if s.lifted == 1 and s.klass != 1 and over > .5: s.lifted = 2; return w, 3                                      # Titans and Warlocks keep rising until it is pressed again
            return w, False
        if t[2] - feet[2] < -1.0 and math.hypot(t[0] - feet[0], t[1] - feet[1]) < 3.4 and s.firm == feet and s.w.drops(up(feet, EYE), up(t, EYE)): return want, False      # the way goes over the edge here: do not feel for the floor, go
        fast = math.dist(s.speed(s.num)[:2], (0, 0)) > 6
        if now - s.free_at > (.12 if fast else .3):                                                       # feel for walls and drops
            A = [0, .45, -.45, .9, -.9, 1.4, -1.4, 2.0, -2.0, 2.8]; q = []
            for a in A: p, far = step(feet, want + a, 1.9), step(feet, want + a, 3.6 if fast else 1.0); q += [(up(feet, 1.1), up(p, 1.1)), (up(feet, .55), up(p, .55)), (up(p, 1.0), up(p, -2.6)), (up(far, 1.0), up(far, -2.8))]      # sprinting: look further ahead
            r = s.k.rays(q); s.free_at = now; s.free = {a: (not r[4*i], not r[4*i+1], r[4*i+2] and (r[4*i+3] or r[4*i])) for i, a in enumerate(A)} if len(r) == len(q) else {}; s.free_want = want
        if s.detour and now < s.detour[1]: return s.detour[0], False
        if not s.free: return want, False
        for a, (chest, knee, floor) in sorted(s.free.items(), key=lambda x: abs(x[0]) - (.5 if x[0] * s.side_of > 0 and now - s.side_at < 1.5 else 0) + (0 if x[0] else -1)):
            if chest and floor:
                if a: s.side_of, s.side_at = (1 if a > 0 else -1), now
                return s.free_want + a if a else want, not knee          # free at the chest, blocked at the knee: jump it
        return want, True
    def note(s, now, feet, o, all_):
        """TRACK=FILE: a line for every thought, read by tools/habits.py."""
        f = s.mind.last_foes.get('now'); foe = all_.get(f) if 'foe' in o else None; g = o['go']
        TRACK.write(f"{now:.2f} {s.n} {o['mode']} {feet[0]:.1f} {feet[1]:.1f} {feet[2]:.1f} {'%.0f,%.0f' % g[:2] if g else '-'} {'%.1f' % dist(feet, foe[3]) if foe else '-'} {'%.2f' % foe[4] if foe else '-'} {s.mind.mag[s.mind.gun]} {s.mind.gun} {int(bool(o['fire']))} {f if foe else '-'} {s.off:.2f}\n")
    def on_ground(s, now, feet):
        """Standing or walking, not in the air: up or down slower than a flight of stairs taken at a run."""
        if abs(s.speed(s.num)[2]) > 3.2 or now - s.pressed < .45: return False
        q = s.k.rays([(up(feet, .4), up(feet, -.45))]); return len(q) != 1 or q[0]        # at the top of a jump one stands still as well: is there a floor?
    def room_ahead(s, feet, h):
        """Enough floor for a sprint, straight on and a little to both sides? Several ran over the same edge of Crossroads at once."""
        q = [(up(step(feet, h + a, d), 1.0), up(step(feet, h + a, d), -2.0)) for d in (3, 5) for a in (-.25, 0, .25)]; r = s.k.rays(q); return len(r) == len(q) and all(r)
    def act(s, now, feet, o):
        k, m = s.k, s.mind; c = []; h = None; jump = False
        if o.get('away') and not o['go']:                                             # give ground, but not into a wall or off the edge
            a = math.atan2(feet[1] - o['away'][1], feet[0] - o['away'][0]); w = [a, a + .7, a - .7, a + 1.3, a - 1.3]; q = []
            for x in w: p = step(feet, x, 2.2); q += [(up(feet, .7), up(p, .7)), (up(p, .7), up(p, -1.0))]
            t = k.rays(q); h = next((x for i, x in enumerate(w) if len(t) == len(q) and not t[2*i] and t[2*i+1]), None)
        spot = max(m.team.spots.values(), default=None); eyes_on = up(spot[1], EYE) if spot and now - spot[0] < 12 else s.unseen
        if o['go']: h, jump = s.heading(now, feet, o['go'], eyes_on if o.get('round') else None)
        if s.stuck is None or dist(s.stuck, feet) > .8: s.stuck, s.stuck_at = feet, now
        elif h is not None and not o['aim'] and now - s.stuck_at > 1.1 and not s.leap: s.detour = (h + random.choice((-1, 1)) * random.uniform(1.0, 2.4), now + random.uniform(.5, 1.1)); s.stuck_at = now; jump = True; s.way = None; s.count['stuck'] += 1
        if o['aim']:
            e = up(feet, EYE); f = m.last_foes.get('now') if 'foe' in o else None; v = [a - b for a, b in zip(s.speed(f) if f is not None else (0, 0, 0), s.speed(s.num))]; d = [o['aim'][i] - e[i] + v[i] * LEAD for i in range(3)]; w = o.get('wob', (0, 0)); turn = math.atan2(d[1], d[0]) + w[0]
            if f is not None: a = k.say(f"track {f} {o['aim'][2] - o['foe'][2]:.2f} {w[0]:.4f} {w[1]:.4f} {m.speed}").split(); s.off = float(a[1]) if len(a) == 3 else 99; s.count_rounds(int(a[2]) if len(a) == 3 else s.pulled)
            else: k.say(f"look {turn:.4f} {-math.atan2(d[2], math.hypot(d[0], d[1])) + w[1]:.4f} {min(3.5, m.speed) if o.get('calm') else m.speed}")
        elif h is not None: turn = h; k.say(f'look {h:.4f} 0.03 {max(8, m.speed)}')
        else: turn = None
        if turn is not None: s.face += max(-.9, min(.9, wrap(turn - s.face)))             # where one looks; the gun takes a moment to get there
        if h is not None and turn is not None:                                         # walk where the way leads while looking elsewhere
            r = wrap(h - turn); f, l = math.cos(r), math.sin(r)
            if f > .35: c.append('LY+')
            elif f < -.35: c.append('LY-')
            if l > .35: c.append('LX-')
            elif l < -.35: c.append('LX+')
        else:
            if o['strafe']: c.append('LX+' if o['strafe'] > 0 else 'LX-')
            if o['back']: c.append('LY-')
        low = bool(o.get('low')) and h is None
        if low != s.crouched and now - s.ran > .5: c0 = ['B 3']; s.crouched = low; s.ran = now
        else: c0 = []
        v = math.dist(s.speed(s.num)[:2], (0, 0))                                     # walking is 5.2 m/s, sprinting 7.5, crouching 2.9
        s.slow = s.slow + 1 if h is not None and 1.5 < v < 3.5 and not o.get('sights') and not s.crouched else 0
        if s.slow > 9 and not c0: c0 = ['B 3']; s.slow = 0; s.ran = now; s.count['stood up'] += 1       # still down without knowing it
        if not o['aim'] and h is not None and not s.crouched and now - s.ran > .9 and dist(feet, o['go']) > 6 and s.room_ahead(feet, h) and 3.7 < v < 6.2: c0.append('LS 3'); s.ran = now; s.count['sprint'] += 1       # pressed again it would stop
        if o.get('jump') and h is None: jump = True
        if jump is True: jump = s.on_ground(now, feet) and now - s.pressed > .9                       # one jump, not one with every thought: the second would be a double jump
        if jump: s.pressed = now
        press = [b for b in o['press'] if b != 'SUPER']; c0 += ['LB 4', 'RB 4'] if 'SUPER' in o['press'] else []
        c = c0 + [f'{x} 5' for x in c] + ([f'A {jump if jump is not True else 5}'] if jump else []) + ['LT 5'] * bool(o.get('sights')) + ['X 6'] * bool(o.get('hold')) + [f"{b} {4 if b != 'LB' else 6}" for b in press]
        if c: k.say('tap ' + ' '.join(c))
        if o['fire']:
            g = m.guns[m.gun]; k.say(f"shoot {dict(shotgun=1.0, sniper=.35).get(g.kind, .8 if g.hold else .5)} 9 {g.hold or 3}"); s.shot_at = now
            if s.log: s.check(m)

def classes():
    """subclass -> 0 Titan, 1 Hunter, 2 Warlock (server/data/roster.json)"""
    try:
        with open(os.path.join(R, 'server', 'data', 'roster.json'), encoding='utf-8') as h: return {k: v['cls'] for k, v in json.load(h)['subclasses'].items()}
    except (OSError, ValueError): return {}
def person(n):
    """Who sits at copy n (tools/roster.py), or None."""
    try:
        with open(os.path.join(R, f'user{n}', 'who.json'), encoding='utf-8') as h: return json.load(h)
    except (OSError, ValueError): return None

def logs(copies):
    """The files that name the logs of the copies one of these can meet. Copies from 12 on are tests and play among themselves; the first of them has the first account, so a test on another map gave the stand-in's bot that map in the middle of the user's match (26 Dec 2026)."""
    if os.environ.get('D1_WITH'): return [f for n in os.environ['D1_WITH'].split(',') if os.path.exists(f := os.path.join(R, 'logs', '.now' + n))]      # a test that sees only itself
    test = min(copies) >= 12; return [f for f in glob.glob(os.path.join(R, 'logs', '.now*')) if (n := f.rsplit('.now', 1)[1]).isdigit() and (int(n) >= 12) == test]
class World:
    """The map all are on. It changes with the match: the servers' logs name the new one, and then everybody gets its knowledge."""
    def __init__(s, copies, name=None): s.copies, s.fixed, s.at, s.name, s.held = copies, name, {}, None, {}; s.load(name or 'pvp_anomaly')
    def load(s, name):
        if name == s.name: return
        w = paths.Paths(name); w.lock = threading.Lock(); s.name, s.w = name, w; print(time.strftime('%H:%M:%S'), 'map', name, len(w.p), 'points,', len(w.place), 'places', flush=True)
    def look(s):
        """True: another map. A match stands in the log of whichever copy holds it, with the accounts it keeps seats for; ours is the one that names one of us."""
        if s.fixed: return False
        new = None; own = {f'd1{n - 1:06x}00000001' for n in s.copies}
        for f in logs(s.copies):
            try:
                with open(f) as h: g = os.path.join(R, h.read().strip()[:-4] + '.server.log')
                at = s.at.get(g, 0)
                with open(g, encoding='utf-8', errors='replace') as h: h.seek(at); t = h.read(); s.at[g] = h.tell()
            except OSError: continue
            for m in re.finditer(r'MATCH: .*world (\w+)|held for account (\w+)', t):
                if m[1]: s.held[g] = m[1]; new = m[1] if f.rsplit('.now', 1)[1] in map(str, s.copies) else new
                elif m[2] in own and g in s.held: new = s.held[g]
        if new and new != s.name: s.load(new); return True
        return False
def main():
    a = dict(x.split('=', 1) for x in sys.argv[1:] if '=' in x); copies = [int(x) for x in a.get('COPIES', '2,3,4,5,6').split(',')]; end = time.time() + float(a.get('SECS', 600)); world = World(copies, a.get('MAP')); world.look(); w = world.w; teams = collections.defaultdict(Team); l = []
    for n in copies: y = a['STYLE'] if 'STYLE' in a else ORDER[(n - 2) % 5]; p = person(n) if 'STYLE' not in a else None; l.append(Player(n, w, teams, float(a['SKILL']) if 'SKILL' in a else skill(p), end, a.get('LOG'), p['style'] if p else y, armed(p)[:2] if p else None)); l[-1].who = p; l[-1].klass = classes().get(p['sub'], 0) if p else 0
    global TRACK
    for x in l: x.crew = l; x.start()
    if a.get('TRACK'): TRACK = open(a['TRACK'], 'w', buffering=1)
    n0 = len(w.p)
    last = 0
    while time.time() < end and any(x.is_alive() for x in l):
        time.sleep(1)
        if world.look():
            w = world.w; [t.__init__() for t in teams.values()]
            for x in l: x.w, x.post, x.way, x.home, x.blip = w, None, None, None, None
        if time.time() - last < (6 if a.get('LOG') else 30): continue
        last = time.time(); w.out.flush(); print(time.strftime('%H:%M:%S'), 'known points', len(w.p), '|', '  '.join(f"{x.n}:{x.mind.mode if x.mind else '-'}" for x in l), '|', ' '.join('%d,%d' % x.feet[:2] if hasattr(x, 'feet') else '-' for x in l), flush=True)
    for x in l: print(x.n, dict(x.count.most_common()), 'shots', x.mind and x.mind.shots)
    print('learned', len(w.p) - n0, 'points of the map')
if __name__ == '__main__': main()
