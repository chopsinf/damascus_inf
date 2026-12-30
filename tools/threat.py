# SPDX-License-Identifier: GPL-2.0-or-later
"""What somebody on the other side carries, and how one stands against it. Until 30 Dec 2026 a warlock with a sniper ran in on somebody with a shotgun: nobody looked at what the other one had.
Only what a person can know: the gun in the hands of somebody in sight, what has killed in this match (the kill feed shows it), and what the inspect screen says of everybody (their look, as every game in the match gets it).
D1_REACT=0: as before. Rules by hand, no measured gain yet (threattest.py checks that they do what they say)."""
import collections, math, re, threading, time
# ---- how far off, in metres. These numbers are GUESSES of 30 Dec 2026, not measured and not taken from anywhere: change them here after a person has fought against them
NEAR = {'shotgun': 9.0, 'fusion': 14.0}      # he has it in his hands, or nobody knows what he holds: rather not nearer than this
SOONER = 2.5      # that much further off when an exotic or a skill carries him in faster (QUICK)
OTHER = 2.0       # that much nearer is all right while he holds another gun: he has to change first
LANE = 15.0       # from here on a sniper is the better one: out of his line
WATCH = 4         # seconds the gun stays on the corner he went round
# ----
QUICK = {'air_dodge', 'ground_dodge', 'third_jump', 'after_blink', 'shoulder_charge', 'faster_sprint', 'hangs_in_the_air', 'ShoulderCharge', 'Blink', 'Shadestep'}      # exotics and skills that carry one in: he is there sooner
Arms = collections.namedtuple('Arms', 'near lane quick kinds', defaults=(0, False, False, ()))      # near: keep further off than this; lane: his long lines are his; quick: moves better than others
def weigh(kinds, held, tags):
    """kinds: the guns known to be his; held: the one in his hands, None: not known."""
    quick = bool(QUICK & set(tags)); n = max((NEAR.get(k, 0) for k in kinds), default=0)
    if n and held is not None and held not in NEAR: n -= OTHER      # he has to change first
    return Arms(n + SOONER * quick if n else 0, 'sniper' in kinds and held in (None, 'sniper'), quick, tuple(sorted(kinds)))
def steps(a, b, side, d, gun, mad, away=None):
    """The ways to step in a fight against somebody with these arms, best first; None: as always. b: where he is; gun: the one in one's hands; away: the direction of cover near by."""
    if a.near:
        if gun.kind == 'shotgun' and d < 6: return None                      # both of them have one, and it is the room now
        if d < a.near + 1.5: back = [b + math.pi + side * .5, b + math.pi, b + math.pi - side * .7, b + side * 1.9]; return ([away] if away is not None and abs(math.remainder(away - b, math.tau)) > 1.2 else []) + back
        if (mad or gun.kind == 'shotgun') and d < a.near + 12 or d < a.near + 4: return [b + side * math.pi / 2, b - side * math.pi / 2]      # near enough for my gun: not one step in
    if a.lane and d > LANE and gun.kind != 'sniper' and (mad or d > gun.best[1]): return [b + side * math.pi / 2, b - side * math.pi / 2]      # not straight up his lane
    return None
def off_lane(foe, feet, more=None):
    """For the search of a way: what lies in the line from him to here costs more, so one closes in from the side. more: what else is to be avoided."""
    dx, dy = feet[0] - foe[0], feet[1] - foe[1]; n = math.hypot(dx, dy) or 1; ux, uy = dx / n, dy / n
    def cost(p):
        x, y = p[0] - foe[0], p[1] - foe[1]; along = x * ux + y * uy; return (more(p) if more else 0) + (4 if 3 < along < n + 6 and abs(x * uy - y * ux) < 3 and abs(p[2] - foe[2]) < 6 else 0)
    return cost
class Threats:
    """For all test players of this program. kits: lessons.Outfits (the inspect screen), hand: lessons.Hand (the gun in the hands of the person at this PC), either may be None."""
    def __init__(s, crew, crates, person, weapon, kits=None, hand=None, own=1): s.crew, s.crates, s.person, s.weapon, s.kits, s.hand, s.own = crew, crates, person, weapon, kits, hand, own; s.killed = collections.defaultdict(set); s.match = None; s.kept = {}; s.why = ''
    def seat(s, i): return s.crates.seats.get(s.crates.now, {}).get(i)
    def fresh(s):
        if s.match != s.crates.match: s.match = s.crates.match; s.killed.clear(); s.kept = {}
    def told(s, g, text):
        """The new lines of the server's log that holds our match: who killed, with what."""
        if g != s.crates.now: return
        s.fresh(); names = ''
        for m in re.finditer(r'seat \d+ reports: ([^\n]*)|GAME: seat (\d+) (?:killed seat (\d+)|died by)', text):
            if m[1] is not None: names = m[1] if 'kill' in m[1] or 'died' in m[1] else names
            elif m[3]: s.killed[int(m[2])].add(s.weapon(names)[0])
    def look(s, i, now, seen):
        kinds = set(s.killed.get(i, ())) & {'shotgun', 'sniper', 'fusion', 'auto rifle', 'hand cannon', 'pulse rifle', 'scout rifle', 'sidearm'}; tags = (); held = None; n = s.seat(i); p = next((p for p in s.crew if p.n == n), None)
        if p is not None:
            g = [x.kind for x in p.guns]; kinds |= set(g[:2]); held = g[p.gun] if seen and p.gun < len(g) else None
            if str(((p.who or {}).get('gear') or {}).get('3')) == '3886': tags = ('air_dodge',)
        elif n is not None:
            t = s.kits.told.get(n) if s.kits else None; guns = [None] * 3
            if t: a = [x.split() for x in t.split(' ; ')]; guns = [x[0].replace('_', ' ') if x and x[0] != '-' else None for x in (a[1:4] + [[]] * 3)[:3]]; kinds |= {x for x in guns[:2] if x}; tags = (a[0][2:] if a else []) + (a[4] if len(a) > 4 else [])
            if seen and s.hand and n in (1, s.own) and (h := s.hand.held(n, now)) is not None: held = guns[h]
        return weigh(kinds, held, tags)
    def of(s, i, now, seen=True):
        """What is known of player i. Asked at every look; worked out four times a second."""
        s.fresh(); k = s.kept.get((i, seen))
        if k is None or now - k[0] > .25:
            try: a = s.look(i, now, seen)
            except Exception as e:      # never the bots' trouble
                a = Arms()
                if repr(e) != s.why: s.why = repr(e); print('threats:', s.why, flush=True)
            k = s.kept[i, seen] = now, a
        return k[1]
    def turn(s):
        """From the main loop: whose look is asked for (once a minute, and only of people: the test players' own is known)."""
        s.fresh(); w = {n for n in s.crates.seats.get(s.crates.now, {}).values() if n is not None and s.person(n)}
        if s.kits and w - set(s.kits.want): s.kits.want = [*s.kits.want, *sorted(w - set(s.kits.want))]; s.kits.by = s.kits.by or (s.crew[0].n if s.crew else None); s.kits.ident is None and s.kits.start(); s.kits.bell.set()
