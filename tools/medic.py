# SPDX-License-Identifier: GPL-2.0-or-later
"""Helping a friend up (D1_WITS: medic). player.py asks turn() whenever nobody is in sight.
What the game itself shows everybody is taken from the game: how long the fallen one still has to wait (his player block: +0x2c is the whole wait of this fall in frames; it does not count down: 7.0 s at 1.5, 4 and 8 s after 42 falls on the second PC; +0x3c is -1 while he has no body), as on his mark on the screen. Read with `peek` over the command link, never written. Where he lies: where he was alive last. Of 49 who were helped up in old records half stood up within 0.1 m of it, nine of ten within 1.5 m, those in the air below it; the helper stood 1.1 m away, seldom more than 3.
Until 29 Dec 2026 they went to where he was last seen, came 4.5 s after the fall although it takes 7 (14 the second time in a round), and stood there with their eyes on the floor.
 medic   there when the time is up and not before; until then the eyes are where somebody may come from; a look at the body only while the button is held; no result in time: another side, then leave it; people before bots; the others keep watch
Tried and left out, each over 1700 rounds of tools/arena.py against the same without it: the last one hides until his friend's time is up (49.7 of 100 rounds).
Every try goes into the memory of the map (memory.py, line R) and changes the next one: from which distance and at which height it worked, and where one gets killed over a body."""
import math, os, re
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); HOLD = 2.4; REACH = 2.5; WAYS = ((1.2, .5), (1.7, .7), (.8, .4), (2.1, .9))      # seconds a try may take (the game wants 2.0); how near one can help; (metres away, height one looks at): the first is tried first until the memory knows better
dist = math.dist
class Bodies:
    """What the game knows about the fallen: of(seat) -> (seconds this fall takes from its beginning until he can be helped up, None, does one lie there?), or None."""
    def __init__(s, k): s.k, s.at, s.last, s.players = k, 0, {}, 0
    def base(s):
        """Where Windows has put the program this time: the first lines of its own log say so."""
        try:
            with open(os.path.join(R, 'logs', f'.now{s.k.n}')) as h: f = os.path.join(R, h.read().strip())
            with open(f, encoding='utf-8', errors='replace') as h: m = re.search(r'exe base 0x([0-9a-f]+)', h.read(20000)); return int(m[1], 16) if m else 0
        except OSError: return 0
    def words(s, a, n):
        w = s.k.say(f'peek {a:x} {n}').split(); return [int(x.partition('=')[0], 16) for x in w] if len(w) == n and '=' in w[0] else None
    def far(s, a): w = s.words(a, 2); return w[0] | w[1] << 32 if w else 0
    def of(s, i, now):
        if getattr(s.k, 'body', None): return s.k.body(i)      # tools/arena.py
        if i in s.last and now - s.last[i][0] < .3: return s.last[i][1]
        s.last[i] = now, s.look(i, now); return s.last[i][1]
    def look(s, i, now):
        if now - s.at > 5:
            s.at = now; b = s.base(); p = s.far(b + 0x2867090) if b else 0; s.players = s.far(p + 8) if p else 0
        if not s.players: return None
        w = s.words(s.players + 0x2af0 * i + 0x2c, 5)
        if not w: return None
        left = max(0, (w[0] ^ 1 << 31) - (1 << 31)) / 30; h = w[4]
        if left > 120: return None
        return left, None, h not in (0, 0xffffffff)
class Tale:
    """One fall, for the record of the evening: why was he not helped?"""
    def __init__(s, t, p, i, who): s.t, s.p, s.i, s.who, s.why, s.late, s.wait, s.end, s.tries, s.foes, s.read = t, p, i, who, {}, {}, 7, None, 0, 0, ''
    def add(s, why, dt, now): d = s.late if now - s.t > s.wait else s.why; d[why] = d.get(why, 0) + dt
    def close(s, end, now, say=print):
        if s.end: return
        s.end = end; l = lambda d: ', '.join(f'{k} {v:.1f} s' for k, v in sorted(d.items(), key=lambda x: -x[1])[:5]) or '-'; say(f'FALL of a {s.who}, seat {s.i}: {end} after {now - s.t:.1f} s; tries {s.tries}, them {s.foes}, {s.read or "nobody looked"}; BEFORE {s.wait:.0f} s: {l(s.why)}; THEN: {l(s.late)}', flush=True)
def tales(T): return T.__dict__.setdefault('tales', {})
def note(s, now, T, why):
    """What this one does instead of helping."""
    for i, (t, p) in list(T.down.items()):
        if i == s.num: continue
        x = tales(T).get(i)
        if not x or abs(x.t - t) > 3: x and x.close('nobody helped', now); x = tales(T)[i] = Tale(t, p, i, 'person' if i in s.people() else 'bot')
        x.foes = max(x.foes, len(s.bars)); b = s.crates.round_at or 0 if s.crates else 0; x.wait = 7 * max(1, sum(u > b for u in T.falls.get(i, ()))) if s.crates and s.crates.rounds else 7; x.add(why, .07, now)
def ended(s, now, T, i, how): x = tales(T).pop(i, None); x and x.close(how, now)
def soon(s): return 6 if s.crates and s.crates.rounds else 3      # seconds in which nobody can be back yet: whoever is still seen then only fades late, his own copy up to 3.4 s
def up(s, now, T):
    """This one lives: strike him off, unless he has only just been reported."""
    x = T.down.get(s.num)
    if not x: return
    new = s.crates and (s.crates.round_at or 0) > x[0]
    if new or now - x[0] > soon(s): T.down.pop(s.num, None); ended(s, now, T, s.num, 'the round was over' if new else 'stands again')
def unseen(s, now, p, ago=6):
    """Does nobody of them known in the last six seconds stand close to that place or see it?"""
    F = [q for u, q in s.known() if now - u < ago]
    if any(dist(q, p) < 9 for q in F): return False
    a = F and s.k.rays([((q[0], q[1], q[2] + 1.6), (p[0], p[1], p[2] + 1.0)) for q in F]); return not F or bool(a) and all(a)      # True: something solid between
def covered(s, now, feet, p):
    """Is the way to a friend who is down out of their sight as well, not only the place? D1_COVERED_WAY=0: only the place. 16 of the 56 who fell to the person on the evening of 30 Dec 2026 were on such a way a second before."""
    lane = s.lane_known(now); ago = 9 if lane else 6
    if not unseen(s, now, p, ago): return False
    return not (s.has('D1_COVERED_WAY', now) or lane) or dist(feet, p) < 5 or all(unseen(s, now, tuple(a + (b - a) * k for a, b in zip(feet, p)), ago) for k in (.35, .7))
def rather(s, now, feet, T, pals):
    """Hurt and nobody in sight: is there a friend close by who can be helped up now, where none of them known can see? Then that before sitting in cover; for a person from further away and hurt worse."""
    if s.alone or not (s.crates and s.crates.revives): return False
    if now < s.brave[0]: return s.brave[1]
    r = False
    for i, (t, p) in list(T.down.items()):
        m = i in s.people(); d = dist(p, feet)
        if i == s.num or i in pals or s.passed.get(i, 0) > now or d > (25 if m else 14) or s.hp < (.35 if m else .5): continue
        b = s.bodies.of(i, now) if s.bodies else None; w = b[0] if b and b[0] > 0 else 7 * max(1, sum(x > (s.crates.round_at or 0) for x in T.falls.get(i, ())))
        if w - (now - t) <= d * 1.25 / 5 + 1 and covered(s, now, feet, p): r = True; s.count['helped rather than hid'] += 1; break
    s.brave = now + .5, r; return r
def wiped(s, now, T):
    """Nobody of us stands any more."""
    for i in list(T.__dict__.get('tales', {})): ended(s, now, T, i, 'the whole team was down')
def learned(s): m = s.own and getattr(s.own, 'm', None); return tuple(getattr(m, 'rez', None) or ())      # a copy: another thread adds to it while a bot looks through it
def best(s, k):
    """The way of holding it that worked best so far, then the next: WAYS in that order."""
    L = learned(s); o = []
    for n, (d, h) in enumerate(WAYS): l = [x for x in L if abs(x[4] - d) < .25 and x[0] in (0, 1)][-30:]; o.append((-(sum(x[0] == 1 for x in l) + 3 - .5 * n) / (len(l) + 4), n))
    return WAYS[sorted(o)[k % len(WAYS)][1]]
def risk(s, p):
    """How often one of us was killed over a body near here, 0 to 1; little is known: .25."""
    l = [x for x in learned(s) if math.dist(x[1:4], p) < 9]; return (sum(x[0] == -1 for x in l) + 1) / (len(l) + 4)
def write(s, now, how):
    """The end of a try: 1 he stands, 0 nothing happened, -1 I was killed at it, -2 driven off."""
    t = s.try_; s.try_ = None
    c = getattr(s, 'crates', None); known = not (t and c and getattr(c, 'seats', None)) or s.may(c.seats.get(c.now, {}).get(t['i']))      # where a person fell is about that person
    if t and s.own and getattr(s.own, 'm', None) and known: s.own.m.write([('R', (how, *t['p'], t['d'], t['z'], now - t['t'], t['foes']))])
def turn(s, now, feet, T, pals, floor, press):
    """-> what search() gives back, or None: nothing to do here."""
    if s.alone or not s.fight or not (s.crates and s.crates.revives) or now < s.sup: return None
    s.bodies = s.bodies if s.bodies and s.bodies.k is s.k else Bodies(s.k); C = []
    for i, (t, p) in list(T.down.items()):
        if i == s.num: continue
        if (s.crates.round_at or 0) > t: T.down.pop(i, None); ended(s, now, T, i, 'the round was over'); continue
        if i in pals and now - t < soon(s): continue      # seen a moment longer than he lives
        if i in pals or now - t > 90: T.down.pop(i, None); ended(s, now, T, i, 'stands again' if i in pals else 'too long ago'); continue
        b = s.bodies.of(i, now); falls = T.falls.get(i, ()); began = s.crates.round_at or 0; n = sum(x > began for x in falls) if s.crates.rounds else 1
        if b and not b[2] and now - t > 3: T.down.pop(i, None); ended(s, now, T, i, 'no body there'); continue      # he left, or the round is over
        left = max(0, (b[0] if b and b[0] > 0 else 7 * max(1, n)) - (now - t)); c = s.g.near(p, 3); c = s.g.cells[c].p[2] if c is not None else p[2]; q = (p[0], p[1], c) if .7 < p[2] - c else p; y = tales(T).get(i)      # fell in the air: he lies below
        if y and abs(y.t - t) < 3 and not y.read: y.read = f'the game said: {b[0]:.1f} s in all' if b else 'a guess: the game could not be read'
        C.append((i not in s.people(), left > 6, dist(q, feet), i, left, q))
    if not C: return None
    known = [q for u, q in s.known() if now - u < 6]; ours = lambda q: sum(dist(x, q) < 20 for x in pals.values()); C.sort()
    for _, _, far, i, left, p in C:
        if s.passed.get(i, 0) > now: note(s, now, T, 'it did not work'); continue
        way = far * 1.25 / 5; near = sum(dist(q, p) < 22 for q in known); allow = ours(p) + (0 if s.hp < 1.1 else 1) - (risk(s, p) > .5)
        if far > 60: note(s, now, T, 'too far'); continue
        ask = 'brave' in s.w and i in s.people() and unseen(s, now, p)      # a person, and none of them can see the place: a friend goes
        if near > allow + ask: note(s, now, T, 'too many of them there'); continue
        if s.does('D1_SAFE_HELP') and i not in s.people() and not covered(s, now, feet, p): note(s, now, T, 'they can see the place'); continue      # 8 of the 35 who fell to the person alone against three were on their way to a body he was looking at (30 Dec 2026)
        if left > way + 1: note(s, now, T, 'not yet time'); continue
        if s.hp < 1.1 and known and far > 4 and not ask and not ('brave' in s.w and s.brave[1] and now < s.brave[0]): note(s, now, T, 'hurt'); continue
        if not s.mine_to_help(now, i, far, T):
            r = watch(s, now, feet, p, T.help[i][2], floor); note(s, now, T, 'another one goes'); return r
        return go(s, now, feet, T, i, left, p, floor, press, len(known))
    return None
def near(s, i, p):
    """The usable ground nearest to where he lies, five metres at most; not simply the nearest, which may be a dead end."""
    k = (i, tuple(p), len(s.g.good))
    if s.near_[0] != k: s.near_ = k, min(((dist(s.g.cells[j].p, p) + abs(s.g.cells[j].p[2] - p[2]), j) for j in s.g.good if dist(s.g.cells[j].p, p) < 5), default=(0, None))[1]
    return s.near_[1]
def go(s, now, feet, T, i, left, p, floor, press, foes):
    s.mode = 'revive'; flat = math.dist(p[:2], feet[:2]); b = math.atan2(p[1] - feet[1], p[0] - feet[0])
    if flat > REACH or abs(p[2] - feet[2]) > 2.2:
        note(s, now, T, 'on the way'); j = near(s, i, p)
        if j is None or flat < 5 and dist(s.g.cells[j].p, feet) < 1.2 and now - s.reach_at < 6:      # beside the known ground: the last steps by feel
            if flat < 5 and floor and abs(p[2] - feet[2]) < 1.5 and s.free(now, feet, b, 1.0): return None, b, 0, False
            s.stuck_at = s.stuck_at or now
            if now - s.stuck_at > 2.5: s.stuck_at = 0; s.passed[i] = now + 6; s.count['revive: no way there'] += 1; print(f'player {s.n}: no way to seat {i}, he lies at %.1f %.1f %.1f, I stand at %.1f %.1f %.1f' % (*p, *feet), 'ground at', s.g.cells[j].p if j is not None else None, flush=True)
            return None, None, 0, False
        s.stuck_at = 0; s.reach_at = now; h, u, r = s.travel(now, feet, j, floor); return None, h, u, r
    if left > .35:                                                                       # here, and it is not time: eyes up
        note(s, now, T, 'waits beside him'); return eyes(s, now, feet), None, 0, False
    x = s.try_
    if not x or x['i'] != i or now - x['seen'] > 1.2:
        x and write(s, now, -2); s.try_ = x = dict(i=i, p=tuple(p), t=now, seen=now, k=0, at=now, d=flat, z=feet[2] - p[2], foes=foes); y = tales(T).get(i)
        if y: y.tries += 1
        s.count['revive tries'] += 1
    x['seen'] = now; s.body, s.body_seen = i, now; d, z = best(s, x['k']); note(s, now, T, 'holds the button')
    if now - x['at'] > HOLD:                                        # nothing came of it: from another side
        x['d'] = flat; write(s, now, 0); s.try_ = x = dict(x, k=x['k'] + 1, at=now, t=now, p=tuple(p)); s.count['revive: another side'] += 1
        if x['k'] > 3: s.try_ = None; s.passed[i] = now + 9; s.body = None; s.count['revive given up'] += 1; return None
    x['d'] = flat; press.append('REVIVE'); aim = (p[0], p[1], max(p[2] + z, feet[2] + 1.68 - math.tan(.52) * max(.4, flat)))      # never more than 30 degrees down
    w = b if flat > d + .35 else b + math.pi if flat < d - .5 else None
    if x['k'] and now - x['at'] < .7: w = b + (1.5 if x['k'] % 2 else -1.5)              # round him
    return aim, w if w is not None and s.free(now, feet, w, 1.0) else None, 0, False
def eyes(s, now, feet):
    """Up, and where somebody may come from: the last one known, else the longest open line, another one every second or two."""
    l = max(((u, q) for u, q in s.known() if now - u < 5), default=None)
    if s.blip and now - s.blip[0] < 2: return s.blip[1][0], s.blip[1][1], s.blip[1][2] + 1.4
    if l: return l[1][0], l[1][1], l[1][2] + 1.58
    if not s.gaze or now > s.wait: s.gaze = s.view(feet); s.wait = now + s.r.uniform(1.0, 2.2)
    return s.gaze
def watch(s, now, feet, p, helper, floor):
    """Somebody else helps: those near keep their eyes on the ways there; who has something better to do does it."""
    if helper > 8 or not 2 < dist(feet, p) < 14 or s.blip and s.blip[2]: return None
    s.mode = 'guard'; s.count['kept watch'] += 1; return eyes(s, now, feet), None, 0, False
