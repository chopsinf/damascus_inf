# SPDX-License-Identifier: GPL-2.0-or-later
"""Everything a bot does with its gun (31 Dec 2026). One Hands for each player.Player; the brain says where to look and whom it is about, only this decides how it is fought.
  hands = Hands(p); hands.fit()     once, after p is made: act() then takes trigger, tolerance and sight, tick() the noticing from here (set on the player itself, player.py stays as it is)
  hands.reset(now)                  in every new life
  aim = hands.ready(now, feet, watch, dist, press, gun)          nobody in sight. watch: a point at head height, None while running; gun: 'primary', 'special' or None
  aim, h, jump, fire = hands.fight(now, feet, seen, floor, press, way_out, focus, close)          somebody in sight
  hands.going = a point one is about to go in at: a grenade first, if there is one
Until then a bot of 3.5 had its first shot after a second and more: noticing, a rolled wait, a change of guns, the sight, each after the other. Now gun and sight are up before, and nothing is waited for but the gun itself. Tested by handstest.py."""
import math, os, random, time, collections, squad, wits, threat; from squad import up, wrap, step, dist, HEAD, CHEST
# ---- the numbers of a skill, all of them. Between two rows it is in between
#      see    seconds until somebody who shows up where one is looking is answered
#      wide   and so much more for each radian beside it
#      tol    metres off at which the finger pulls (a gun from the shoulder)
#      head   how often a precision gun goes for the head
#      slip   by how much of the gun's own pause one is late with the next shot
#      leg    seconds of one step to the side
#      still  share of them one stands still
#      wit    how often one thinks of the rest: grenade, slide, crouch, charging early, both guns loaded
SKILL = {1: (.70, .60, .78, .05, .45, 1.3, .50, .10), 2: (.46, .42, .70, .12, .28, 1.1, .32, .25), 3: (.22, .23, .64, .28, .15, .95, .15, .50), 4: (.18, .17, .58, .50, .06, .75, .05, .80), 5: (.165, .12, .55, .70, .02, .62, 0, .95)}
Numbers = collections.namedtuple('Numbers', 'see wide tol head slip leg still wit')
EARLY = .05         # seconds before the gun is ready again the finger is told, and waits that long itself: a look comes only every .066 s
# how the hand moves (shim/src/eyes.rs): frames it sees late, pull, swing kept, drift in radians, how well it guesses where they go. D1_HAND=0: the one Player.sits() sets, to the letter.
# With that one the gun hung about .6 m behind while both walked, and the finger waited. It still sees late, turns no faster than before, swings past and comes back; whoever changes direction leaves it behind for a moment
HAND = {1: (11, .08, .60, .060, .2), 2: (9, .12, .57, .046, .35), 3: (8, .18, .55, .034, .5), 4: (6, .28, .54, .021, .7), 5: (5, .31, .52, .0175, .8)}
# what is uneven in a person (the user, 31 Dec 2026: "just a bit too aimbotty"). Measured on his own recordings, 10 looks a second, with the view: looking there already, his first shot came after .3 to 1.6 s (every tenth sooner, every tenth later), a bot's of 5 after .2 to .4;
# his gun hung .48 m beside in the middle and 1.8 m in the worst tenth, the bot's .31 and .97; 8 of 100 shots had the head under the crosshair, the bot's 20. D1_HUMAN=0: without all this, as in 1.0.0
#      late   seconds more, on average, for somebody who was not expected; mostly little, now and then a good deal
#      spread how uneven the reaction is
#      wave   how uneven the hand is from one second to the next
#      rest   metres from the middle of the opening at which the crosshair waits
#      face   by how much the head is aimed at less often
#      lift   metres the crosshair goes up and down on him
HUMAN = 3.5, (.055, .32, .40, .25, .6, .10)      # up to this skill nothing of it (nobody is to play worse than in 1.0.0), at 5 all of it
Uneven = collections.namedtuple('Uneven', 'late spread wave rest face lift')
SETTLE = .17, .35, .30, .55      # somebody who shows up beside the crosshair, further than the first of it (radians; from the second on in full): with the gun on him a person still takes .4 s on average until the first shot, now more and now less. Measured on the user's recordings beside ours
                                 # (1 Jan 2027; 699 and 439 meetings): looking there already both shot after .7 s; 10 to 75 degrees beside, he after 1.2 s and a bot after .7. Near by it is short: within 12 m .8 against .65. Only the first shot; not for who has just been hit, nor for somebody fought in the last 3 s (SPARRING: who kept stepping behind a wall was never shot at). For it his hand is never slack in the first shots: later, but not weaker. Nothing of it up to skill 4 (it made those weaker), all of it at 5. D1_SETTLE=0: without
LOOSE = .07         # and in any case so much less particular: more shots, not better ones
PULL, TOL = .6, .6       # how much a slack moment takes from the pull of the hand, and how much less particular the finger is then
TIGHT, EASE, FIRM = .2, .15, .12      # between two shots the hand lets go (EASE of its pull is left at skill 5) and takes hold again, a little firmer (FIRM), so many seconds before the gun is ready: he is followed less closely, the shots are as good as before
SOONEST = .13       # seconds: nobody is quicker, however the dice fall
FLINCH = 1.6        # how much more it shakes in the third of a second after a hit
WITH = .5           # how often a step to the side goes the way he goes: then he hardly moves across the sight
HIP = 4             # metres beyond the gun's own distance for the sight at which one still shoots from the hip rather than wait for it
RAISE = .3          # seconds a sight may take, then one shoots without (a sniper: .55)
FIELD = .75         # radians to either side in which one sees somebody new
LOW = 1.4           # metres above the feet: a precision gun not meant for the head, the crosshair comes from head height
PUNCH = 2.8         # metres
KILLS = 5.0         # metres up to which one blast of a shotgun does it
RUN_IN = 3.0        # metres beyond the shotgun's reach that are run rather than changed guns for
PRECISE = {'hand cannon', 'scout rifle', 'pulse rifle', 'sniper', 'sidearm'}
BASE = {'shotgun': 1.0, 'rocket': 1.5, 'machine gun': 1.0}      # what act() multiplies with loose()
HIS = {'shotgun': (0, 5.5, 8), 'sidearm': (0, 13, 19), 'fusion': (6, 16, 21), 'auto rifle': (5, 21, 30), 'hand cannon': (6, 26, 36), 'pulse rifle': (11, 34, 46), 'scout rifle': (14, 45, 60), 'sniper': (18, 60, 90)}      # where a gun of the other one is good: from, to, no more. About what the test players' own guns have
SUPERS = dict(striker=(5.5, 0, 'once'), defender=(12, 0, 'shield'), sunbreaker=(24, 12, 'throw'), gunslinger=(34, 8, 'throw'), nightstalker=(26, 0, 'once'), bladedancer=(9, 10, 'blade'), voidwalker=(22, 0, 'once'), sunsinger=(16, 9, 'grenades'), stormcaller=(13, 11, 'blade'))      # as in player.py: how near, how long, how
def worth(lo, hi, far, d, long=False):
    """How good a gun is at d metres, 0 to 1."""
    if d >= far: return 0
    if d > hi: return 1 - .8 * (d - hi) / max(1, far - hi)
    return 1 if d >= lo else max(.15, d / lo * .6) if long else .8
MOVES = os.environ.get('D1_MOVES') != '0'      # D1_MOVES=0: on the ground as before 2 Jan 2027
FUSE = os.environ.get('D1_FUSION') != '0'; OVER = 15      # a fusion rifle goes off by itself once it is full, and not at all when let go before: held until the magazine is one less, at most so many thirtieths longer than reckoned (47 matches until 2 Jan 2027: not one kill with it)
def mine(g, d): return worth(*g.best, g.far, d, g.kind == 'sniper')
def his(kinds, d): return max((worth(*HIS[k], d, k == 'sniper') for k in kinds if k in HIS), default=.7)
class Hands:
    going = None; nap = staticmethod(time.sleep)
    def __init__(s, p): s.p = p; s.r = p.r; s.n = s.of = None; s.reset(0)
    def reset(s, now): s.faced = {}; s.settle = 0; s.of = None; s.next = 0; s.since = -99; s.tol = .5; s.scope = False; s.high = False; s.side = 1; s.side_at = 0; s.low_at = -99; s.low_till = 0; s.hop = now + s.r.uniform(3, 8); s.at = s.lead = None; s.at_t = -99; s.pull = None; s.eye = {}; s.swapped = -99; s.charge = -99; s.nade = now + s.r.uniform(1, 5); s.shots = 0; s.calm = 0; s.dive = -99; s.wander = 0; s.gun = None; s.bar = 2; s.met = None; s.going = None; s.crouch = False; s.had = None; s.hot_at = -99; s.wave_at = 0; s.slack = 1; s.lift = 0; s.spot = None
    @property
    def k(s):
        """The numbers of who sits here now."""
        if s.of != s.p.skill: s.of = s.p.skill; s.n = Numbers(*squad.level(SKILL, s.p.skill)); s.u = s.uneven(); s.way = s.ways(); s.holds()
        return s.n
    u = None; f = 0; way = 1, 1, 1; slack = m = 1; easy = False
    def uneven(s):
        f = min(1, (s.p.skill - HUMAN[0]) / (5 - HUMAN[0]))
        if f <= 0 or os.environ.get('D1_HUMAN') == '0': return None
        s.f = f; a, b, c, d, e, g = HUMAN[1]; return Uneven(a * f, .18 + (b - .18) * f, c * f, d * f, 1 - (1 - e) * f, g * f)
    def ways(s):
        """Everybody has his own: a little sooner or later, a steadier or a more uneven hand, the head more or less often. It belongs to the name."""
        n = (s.p.who or {}).get('name'); x = random.Random('how he aims: ' + n.strip().lower()) if n else None; return tuple(1 + (x.uniform(*q) - 1) * s.f for q in ((.85, 1.2), (.75, 1.25), (.75, 1.25))) if x and s.u else (1, 1, 1)
    def waves(s, now):
        """In a fight the hand is steadier for a moment and then less so, and the crosshair higher and lower on him."""
        if not s.u: return
        g = s.p.guns[s.p.gun]; ready = max(s.next, s.p.busy); easy = ready - now > TIGHT and s.new_hand()
        if now >= s.wave_at: s.wave_at = now + s.r.uniform(.4, 1.2); s.lift = s.r.gauss(-.3 * s.u.lift, s.u.lift); s.m = min(2.4, math.exp(s.r.gauss(0, s.u.wave * s.way[1]))); s.m = min(s.m, 1) if s.settle and s.shots < 4 else s.m; s.slack = min(1.6, max(1, s.m ** TOL) * (1 + LOOSE * min(1, 2 * s.f)))
        elif easy == s.easy: return
        s.easy = easy
        if s.new_hand(): l, pull, swing, drift, guess = squad.level(HAND, s.p.skill); s.p.hand = (round(l, 4), round(pull * min(1.1, max(.55, s.m ** -PULL)) * (1 - (1 - EASE) * s.f if easy else 1 + FIRM * s.f), 4), round(swing, 4), round(drift * s.m, 4), round(guess, 4)); s.p.steady = None      # a slack hand trails, a tight one follows, and with a slack one the finger is less particular
    @staticmethod
    def new_hand(): return os.environ.get('D1_HAND') != '0'
    def holds(s):
        """The hand of that skill, for the game (Player.grip tells it, as soon as steady is None)."""
        if s.new_hand(): s.p.hand = tuple(round(x, 4) for x in squad.level(HAND, s.p.skill)); s.p.steady = None
    def shakes(s, now): return type(s.p).scoped_hand(s.p, now) * (FLINCH if now - s.p.hurt < .33 and s.new_hand() else 1)
    def fit(s): p = s.p; p.scoped_hand = s.shakes; s.holds(); p.pulled = s.pulled; p.loose = lambda now: s.tol / (BASE.get(p.guns[p.gun].kind) or ((.4 if p.through == 1 else .2) if p.guns[p.gun].kind == 'sniper' else p.near)); p.sight = lambda d: s.scope; p.notice = s.notice; p.ready = lambda: True; return s
    def reach(s): return max((g.far for g, a in zip(s.p.guns, s.p.k.ammo or ()) if a[0]), default=20)
    # ---- eyes: whom one has noticed
    def notice(s, now, feet, sight):
        """As before only those in front, loud and close, or the one who has just hit; and only after a moment, a short one where one is looking anyway. Somebody who was there a moment ago is expected."""
        p, k, out = s.p, s.k, {}
        for i in list(s.eye):
            if i not in sight and now - s.eye[i][2] > 1.2: del s.eye[i]
        for i, q in sight.items():
            d = dist(feet, q); w = math.atan2(q[1] - feet[1], q[0] - feet[0]); off = abs(wrap(w - p.face)); hit = p.alarm and now - p.alarm[0] < 2.5 and abs(wrap(w - p.alarm[1])) < .8; e = s.eye.get(i)
            if off > FIELD and not hit and not (d < 7 and math.dist(p.speed(i), (0, 0, 0)) > 4) and not (e and e[1] and off < 1.3): s.eye.pop(i, None); continue
            if e is None: e = s.eye[i] = [now, False, now, s.reacts(now, feet) * (1 + d / 150) + k.wide * max(0, min(off, 1.6) - .12)]
            elif now - e[2] > .3 and e[1]: e[0], e[1], e[3] = now, False, k.see * .8      # back round the same corner
            e[2] = now
            if hit: e[3] = min(e[3], max(0, p.alarm[2] - e[0]) + k.see * p.wince + k.wide * .5 * min(off, 1.6))      # the hit itself is the signal
            if now - e[0] >= e[3] - .033: e[1] = True; out[i] = q
        return out
    def reacts(s, now, feet):
        """Seconds until somebody new is answered, this time: later when nobody was expected."""
        k, u = s.k, s.u
        if not u: return k.see * math.exp(s.r.gauss(0, .18))
        return max(SOONEST, k.see * (1 - .12 * s.f) * s.way[0] * math.exp(s.r.gauss(0, u.spread))) + s.r.expovariate(1 / u.late) * (.35 if s.hot(now, feet) else 1)
    # ---- the finger
    def pulled(s, now, said, fire):
        """The game counts how often the trigger went. With that shot the gun's own pause begins, no other. A pull after which the magazine is as full as before was none: at once again."""
        p = s.p; w = said.split()[-1:]; n = int(w[0]) if w and w[0].isdigit() else None; s.settles(now, said); was, p.pulls = p.pulls, n; g = p.guns[p.gun]; a = p.k.ammo
        had, s.had = s.had, a and [x[0] for x in a]; p.sheet and p.sheet.look(p, now, n, was); p.kept = ''
        if had and a and a[p.gun][0] < had[p.gun]:
            s.vain = 0
            if g.kind == 'fusion' and FUSE: s.lit = -99; s.charge = now; s.next = p.next = now + .3; p.k.say('tap RT 0'); p.count['fusion rifle fired'] += 1; return False      # it is out: let go, the next charge wants a new pull
        elif fire and now > p.busy: s.vain += 1 / 15
        if s.pull and now - s.pull[0] > .2:
            if a and s.pull[1] == p.gun and a[p.gun][0] >= s.pull[2] and not g.hold and now > p.busy: s.next = p.next = min(s.next, now); p.count['a pull that was none'] += 1
            s.pull = None
        if n is None or was is None or n <= was:
            if fire and s.next > now: s.nap(min(EARLY, s.next - now))
            return fire
        p.shot_at = now; s.shots += 1; p.count['shots'] += 1; s.pull = (now, p.gun, had[p.gun]) if had else None      # had: at the look before, the shot is not in it yet
        if g.kind == 'sniper': p.edge = (p.edge[0], p.edge[1] + n - was) if p.edge and dist(p.edge[0], p.feet) < 3 else (p.feet, n - was); p.burnt = tuple(p.feet), now + 10
        s.next = p.next = now - .01 + g.beat * (1 + s.k.slip * abs(s.r.gauss(0, 1.2)))
        if g.kind == 'fusion' and FUSE: s.lit = now + (g.hold + OVER) / 30; s.next = p.next = s.lit + .1; p.count['fusion rifle charged'] += 1
        return False
    settle = 0; on_at = None; faced = {}
    def surprise(s, now, feet, b, d):
        """A new meeting: how long the crosshair rests on him before the first shot."""
        off = abs(wrap(b - s.p.face)); lo, full, middle, uneven = SETTLE; s.on_at = None; s.settle = 0
        if s.u and off > lo and now - s.faced.get(s.whose, -99) > 3 and os.environ.get('D1_SETTLE') != '0' and now - s.p.hurt > .6: s.settle = max(0, min(1.1, middle * max(0, min(1, s.p.skill - 4)) * s.way[0] * min(1, off / full) * max(.3, min(1, (d - 7) / 10)) * math.exp(s.r.gauss(0, uneven))) - .1)      # a tenth goes by anyway: seen on target, then told to shoot
    def settles(s, now, said):
        """said: `ok METRES PULLS`, how far the gun is off him. The rest begins when it is nearly there."""
        w = said.split()
        if s.settle and s.on_at is None and len(w) > 2 and now > s.since:
            try: s.on_at = now if float(w[1]) < 1.3 * s.tol else None
            except ValueError: pass
    def rests(s, now):
        if s.p.hurt > s.since: s.settle = 0      # hit meanwhile: no more waiting
        return bool(s.settle) and not s.shots and now - s.since < 2.2 and now - s.p.hurt > .3 and (s.on_at is None or now - s.on_at < s.settle)
    # ---- what is in the hands
    def ammo(s, i): a = s.p.k.ammo; return a[i] if a and i < len(a) else (5, 5, 5) if i == 0 else (0, 0, 0)
    def fits(s, i, d):
        """Loaded, and good for a shot at this distance?"""
        if i >= len(s.p.guns) or s.ammo(i)[0] <= 0: return False
        g = s.p.guns[i]; return d < g.far and not (g.kind == 'rocket' and d < 7.5) and not (g.kind == 'sniper' and d < 9)
    vain = 0
    def loads(s, now, press): p = s.p; press.append('X'); p.busy = now + p.guns[p.gun].load
    def takes(s, now, i, press):
        if now - s.p.y_at < .45: return      # two taps so close are one long press for the game, and that brings up the heavy gun, empty or not
        s.p.busy = min(s.p.busy, now - .01); s.p.swap(now, i, press); s.swapped = now
    def tidy(s, now):
        p = s.p; p.in_hand(now)
        if p.doing == 'load' and p.loading and now < p.busy and p.loading[0] == p.gun and s.ammo(p.gun)[0] > p.loading[1]: p.busy = now - .01; p.loading = None      # full sooner than thought
        if p.sup > now > p.sup_at + 1.3 and s.charged(3): p.sup = 0      # the press was lost
    def charged(s, i): b = s.p.k.able; return bool(b and len(b) > 5 and int(b[i]) & 1)      # 1 grenade, 3 super, 5 punch
    lit = -99      # a fusion rifle charges until then: no other gun, no punch, no sprint, or the charge is lost
    def charging(s, now): p = s.p; return FUSE and now < s.lit and p.guns[p.gun].kind == 'fusion' and s.ammo(p.gun)[0] > 0
    def value(s, i, d):
        """How much one would like to have gun i up when somebody shows at d metres."""
        g = s.p.guns[i]; a = s.ammo(i); v = mine(g, d)
        if not a[0] and (i or not a[2]): return 0
        if g.kind == 'shotgun': v = 2 if d <= KILLS + 1.5 else 0
        elif g.kind == 'sniper': v = v * 1.25 if d > 20 else 0
        elif g.kind == 'fusion' and FUSE: v = v * 1.45 if g.best[0] <= d <= g.best[1] else 0      # one charge ends it, across a room; up before he comes round the corner, in a fight it is too late for it
        elif g.kind in ('fusion', 'sidearm'): v *= 1.15 if g.best[0] <= d <= g.best[1] else .7
        elif g.kind == 'rocket': v = 1.8 if 10 < d < 32 else 0
        elif g.kind == 'machine gun': v *= 1.6
        return v + (.4 if v and s.gun == ('special' if i == 1 else 'primary') and i < 2 else 0) + (.15 if i == s.p.gun else 0)
    # ---- nobody in sight
    def hot(s, now, feet):
        """May somebody be here any moment? Seen a moment ago (whoever fell is off that list), red close by, or just hit."""
        p = s.p
        if p.blip and p.blip[2] and now - p.blip[0] < 1 or now - p.hurt < 1.5 or any(now - t < 2.5 and dist(q, feet) < 30 for t, q in p.known()): s.hot_at = now
        return now - s.hot_at < .8      # the radar goes dark for a moment when he stands still
    def ready(s, now, feet, watch, dist_, press, gun=None):
        p, k = s.p, s.k; s.gun = gun; s.tidy(now); s.tol = k.tol; hot = s.hot(now, feet); s.calm = 0 if hot else s.calm or now; a = s.ammo(p.gun); g = p.guns[p.gun]; pace = math.hypot(*p.speed(p.num)[:2]); far = dist_ if dist_ is not None else dist(feet, watch) if watch else None
        if s.low_till and now > s.low_till: s.stand(press)
        if now - p.thrown < .45 and s.lead: s.scope = False; return s.lead      # it is leaving the hand
        if s.charging(now): return s.gaze(now, feet, watch)
        if now > p.busy and now > p.sup:
            q = s.behind(now, feet)
            if q: press.append('LB'); p.thrown = now; p.busy = now + .9; s.nade = now + s.r.uniform(6, 15); s.going = None; s.lead = (q[0], q[1], q[2] + .4 + dist(q, feet) * .06); s.scope = False; p.count['grenades after him'] += 1; return s.lead
            best = p.gun; d = 18 if far is None else far
            if far is not None or not a[0] and not a[2]: best = max(range(len(p.guns)), key=lambda i: s.value(i, d)); best = best if s.value(best, d) > .15 else p.gun
            if best != p.gun and (now - s.swapped > 1.2 or not a[0]) and not (hot and a[0] and s.value(p.gun, d) > .5): s.takes(now, best, press)
            elif a[1] and a[2] and (a[0] <= a[1] * .25 if hot else a[0] <= a[1] * .85 or a[0] < a[1] and now - s.calm > 1.5): s.loads(now, press)
            elif not hot and now - s.calm > 4 and p.gun < 2 and len(p.guns) > 1 and k.wit > .4 and s.ammo(1 - p.gun)[0] == 0 and s.ammo(1 - p.gun)[2]: s.takes(now, 1 - p.gun, press)      # the other one is empty: now is the time
            elif g.kind == 'fusion' and p.gun and a[0] > 1 and p.blip and p.blip[2] and now - p.blip[0] < .5 and (pace > 2 or FUSE) and far and far < g.best[1] and now - s.charge > 3 and s.r.random() < k.wit * (.7 if FUSE else .3): s.charge = now
        g = p.guns[p.gun]
        if g.kind == 'fusion' and now - s.charge < g.hold / 30 * (.85 if FUSE else 1): press.append('RT')      # charged before the corner
        s.scope = bool(watch) and now > p.busy and (g.kind == 'sniper' and pace < 1.8 or g.kind not in ('sniper', 'shotgun', 'rocket') and far is not None and far > g.sights and (pace < 1.8 or hot or getattr(getattr(p, 'brain', None), 'near', False)))      # near: the brain says the corner is three steps away or somebody is known there. On the way there one walks without, that is faster
        return s.gaze(now, feet, watch)
    def behind(s, now, feet):
        """A grenade: he is weak and behind something, or one is about to go in there."""
        p = s.p
        if not s.charged(1) or now < s.nade: return None
        q = p.lost[1] if p.lost and .25 < now - p.lost[0] < 2.5 and s.bar < 1.1 and any(t == p.lost[0] for t, _ in p.known()) else s.going      # on the list still: he has not fallen
        if not q or not 7 < dist(q, feet) < 24: return None
        if s.r.random() > s.k.wit: s.nade = now + 3; return None
        return q
    def gaze(s, now, feet, watch):
        """The crosshair on the opening at head height. It is led there, quickly at first and slower at the end, and never lies quite still."""
        if not watch: s.at = None; return None
        w = math.atan2(watch[1] - feet[1], watch[0] - feet[0]); d = max(1.5, math.dist(watch[:2], feet[:2])); z = watch[2]
        if s.u and s.k:      # near the edge of the opening and somewhat below the head, elsewhere each time; not to the centimetre
            if not s.spot or now > s.spot[0] or dist(s.spot[1], watch) > 3: s.spot = now + s.r.uniform(1.5, 4), tuple(watch), s.r.gauss(0, s.u.rest), s.r.uniform(-1.1, .2) * s.u.rest
            w += max(-.06, min(.06, s.spot[2] / d)); z += max(-.06 * d, s.spot[3])
        t = min(.2, now - s.at_t); f = 1 - math.exp(-t * 9)
        if s.at is not None and t < .2: w = s.at[0] + wrap(w - s.at[0]) * f; z = s.at[1] + (z - s.at[1]) * f
        else: w = s.p.face + wrap(w - s.p.face) * .45
        s.wander = s.wander * .9 + s.r.gauss(0, .002); s.at_t = now; s.at = (w, z); return (feet[0] + math.cos(w + s.wander) * d, feet[1] + math.sin(w + s.wander) * d, z)
    # ---- somebody in sight
    def whom(s, feet, seen, focus):
        """The near one, the one begun with, the one nearly down, the one the friends shoot at; rather not one far beside."""
        p = s.p; return min(seen, key=lambda i: dist(feet, seen[i]) - (6 if i == p.foe else 0) - (12 if i == p.mad else 0) - (5 if i == focus else 0) - (8 if p.bars.get(i, 2) < .8 else 0) + 5 * abs(wrap(math.atan2(seen[i][1] - feet[1], seen[i][0] - feet[0]) - p.face)))
    def fight(s, now, feet, seen, floor, press, way_out=None, focus=None, close=False):
        p, k = s.p, s.k; i = s.whom(feet, seen, focus); q = seen[i]; d = dist(feet, q); b = math.atan2(q[1] - feet[1], q[0] - feet[0]); s.tidy(now); s.calm = 0; s.at = s.spot = None
        if i != s.met or p.lost is None or now - p.lost[0] > .4: s.since = p.duel_at = now; s.shots = 0; s.high = p.high = s.r.random() < k.head * (s.u.face * s.way[2] if s.u else 1); s.wave_at = 0; p.legs.stop(); s.k; s.whose = i; s.surprise(now, feet, b, d)      # a new meeting: nothing is waited for
        s.faced[i] = now; s.met = p.foe = i; p.lost = (now, q); bar = s.bar = p.bars.get(i, 2); p.weak = now if bar < .9 else -99; arms = p.arms(i, now)
        if s.low_till and now > s.low_till: s.stand(press)
        if s.crouch: s.crouch = False; s.low_at = now; s.low_till = now + s.r.uniform(.35, .7); s.down() or press.append('B')
        fire = s.sup(now, feet, seen, i, d, bar, press)
        if fire is not None:      # the super is on
            s.scope = False; s.tol = 1.0; h = s.steps(now, feet, b, d, arms, way_out, bar, close)
            if now < p.sup and SUPERS.get((p.who or {}).get('sub'), (0, 0, ''))[2] == 'blade': h = s.first(now, feet, (b, b + .5, b - .5)); fire = fire and d < 6
            return up(q, CHEST), h, 0, fire
        if now - p.thrown < .45: s.scope = False; return (q[0], q[1], q[2] + CHEST * .5 + d * .055), s.steps(now, feet, b, d, arms, way_out, bar, close), 0, False      # thrown things fall
        s.arm(now, feet, i, q, d, bar, press); g = p.guns[p.gun]; mag = s.ammo(p.gun)[0]; free = now > p.busy
        # the sight: up from the gun's own distance on; from the hip only near, or when it does not come
        s.scope = g.kind not in ('shotgun', 'rocket') and d > (9 if g.kind == 'sniper' else g.sights) and mag > 0; waited = now - max(s.since, p.busy)
        sharp = not s.scope or g.kind != 'sniper' and d < g.sights + HIP or p.up_yet(now) or waited > (.55 if g.kind == 'sniper' else RAISE)
        s.tol = {'shotgun': .9, 'rocket': 1.5, 'machine gun': .8, 'fusion': 2.5}.get(g.kind) or (k.tol * .6 if g.kind == 'sniper' else k.tol + (.15 if g.hold else 0)) * s.slack      # a fusion rifle is aimed while it charges
        wait = g.kind == 'shotgun' and KILLS < d < g.far + RUN_IN and bar > .8 and not s.shots and s.closing(feet, i, q)      # two more steps and one blast does it
        fire = free and mag > 0 and now >= s.next - EARLY and d < g.far and sharp and not wait and not s.rests(now) and not (g.kind == 'rocket' and d < 7.5)
        p.kept = p.doing if not free else 'empty' if mag <= 0 else 'too_far' if d >= g.far else 'beat' if now < s.next else 'sight' if not sharp else 'aim'
        h = s.steps(now, feet, b, d, arms, way_out, bar, close); jump = 0
        if h is not None:
            if g.kind == 'shotgun' and free and mag and KILLS < d < g.far + RUN_IN and abs(wrap(h - b)) < .5: s.rush(now, d, press)
            if floor: jump = s.jumps(now, feet, h, d, g)
        if p.dodger(): h, jump = p.evade(now, feet, h, jump, floor)
        s.waves(now); return up(q, .25 if g.kind == 'rocket' else (HEAD if s.high and g.kind in PRECISE else LOW if g.kind in PRECISE else CHEST) + (s.lift if s.u else 0)), h, jump, fire
    def closing(s, feet, i, q):
        """Are we coming nearer to each other?"""
        a, b = s.p.speed(s.p.num), s.p.speed(i); return ((b[0] - a[0]) * (q[0] - feet[0]) + (b[1] - a[1]) * (q[1] - feet[1])) / max(.5, math.dist(feet[:2], q[:2])) < -1.5
    def arm(s, now, feet, i, q, d, bar, press):
        """What is in the hands stays there. Another gun only when this one is empty or can do nothing here, or when the other one ends it at once; a punch and a grenade where the gun cannot."""
        p = s.p; g = p.guns[p.gun]; mag = s.ammo(p.gun)[0]
        if s.charging(now): return
        if s.vain > 1.5 and p.gun < 2 and len(p.guns) > 2 and not s.ammo(2)[0]: s.vain = 0; press.append('Y'); p.y_at = now; p.gun = 0; p.busy = now + .7; p.count['the empty heavy gun was up'] += 1; return      # the finger pulls and nothing leaves the gun: the empty heavy one is in the hands
        other = [j for j in range(len(p.guns)) if j != p.gun and s.fits(j, d)]; loading = now < p.busy and p.doing == 'load'
        if d < PUNCH and (now > p.busy or loading) and not (g.kind == 'shotgun' and mag and not loading) and (bar < 1.35 or not mag or loading or g.kind in ('sniper', 'rocket', 'fusion')): press.append('RB'); p.busy = now + .85; p.count['punches'] += 1; return
        if now <= p.busy:
            if loading and p.busy - now > .7 and other: s.takes(now, max(other, key=lambda j: mine(p.guns[j], d)), press)      # in the middle of loading: the other one is quicker
            return
        if s.fits(p.gun, d) or g.kind == 'shotgun' and mag and d < g.far + RUN_IN:
            if g.kind == 'sniper' and s.shots and 0 in other and (bar < .8 or d < p.guns[0].best[1]): s.takes(now, 0, press); p.count['one shot, then the main gun'] += 1
            elif p.gun == 0 and 1 in other and p.guns[1].kind == 'shotgun' and d < KILLS and bar > 1.2 and s.closing(feet, i, q): s.takes(now, 1, press); p.count['the shotgun ends it'] += 1
        elif other: s.takes(now, max(other, key=lambda j: s.value(j, d)), press); p.count['a gun that can shoot here'] += 1
        elif mag <= 0:
            if s.charged(1) and 6 < d < 22 and now > s.nade and s.r.random() < s.k.wit: press.append('LB'); p.thrown = now; p.busy = now + .9; s.nade = now + 8; p.count['grenades'] += 1
            elif s.ammo(p.gun)[2]: s.loads(now, press)
            elif p.gun: s.takes(now, 0, press)
        elif p.gun and sum(s.ammo(0)[::2]): s.takes(now, 0, press)
    def sup(s, now, feet, seen, i, d, bar, press):
        """The super. -> None: none; else whether to press the trigger."""
        p = s.p; sub = (p.who or {}).get('sub', ''); reach, lasts, how = SUPERS.get(sub, (0, 0, ''))
        if now < p.sup:
            if how == 'grenades':
                if now > p.thrown + .9 and d < 22: press.append('LB'); p.thrown = now
                return None      # between two of them the gun
            fire = now > p.next and now > p.busy and d < reach + 8
            if fire: p.next = now + (.75 if how == 'throw' else .45)
            return fire
        if not s.charged(3) or d >= reach or now - p.sup_at < 5 or now <= p.busy: return None
        near, fewer = wits.super_now(sub, d, 1 + len(p.pals), len(p.bars)); rounds = p.crates is not None and p.crates.rounds
        if not near or how == 'shield' and p.hp >= 1.0 or len(seen) == 1 and bar < .7: return None      # one more shot does it
        if not (len(seen) > 1 or rounds and (fewer or len(p.bars) == 1) or p.hp < 1.1 and bar > p.hp): return None
        press.append('SUPER'); p.sup = now + lasts; p.sup_at = now; p.busy = p.next = now + 1.1; p.count['supers'] += 1; return False
    # ---- the feet
    def first(s, now, feet, ways, far=1.5):
        """The first of these ways with room for a step. As Player.free(), but all that have to be felt for in one question to the game."""
        p = s.p; ask = []
        for w in ways:
            if p.legs.may(feet, w, 1): break
            key = (round(w / .3), round(feet[0] / .5), round(feet[1] / .5), round(feet[2])); k = p.room.get(key)
            if k: break
            if k is None and key not in [x[1] for x in ask]: ask.append((w, key))
        else: w = None
        if ask and (w is None or ask[0][0] != w):
            if len(p.room) > 400: p.room.clear()
            l = []
            for x, _ in ask: a, b = step(feet, x, far / 2), step(feet, x, far); l += [(up(feet, 1.1), up(b, 1.1)), (up(feet, .5), up(b, .5)), (up(feet, 1.0), up(b, 1.9)), (up(a, 1.0), up(a, -.7)), (up(b, .9), up(b, -.9)), (up(b, 1.7), up(b, .25))]
            t = p.k.rays(l)
            if len(t) != len(l): return w
            for n, (x, key) in enumerate(ask): u = t[6 * n:6 * n + 6]; p.room[key] = (not u[0] and not u[1] and u[3] and u[4] or not u[2] and u[3] and u[5]) and not p.g.deadly(step(feet, x, far))
            return next((x for x in ways if x == w or p.room.get((round(x / .3), round(feet[0] / .5), round(feet[1] / .5), round(feet[2])))), None)
        return w
    def steps(s, now, feet, b, d, arms, out, bar, close):
        """Where the feet go: to and fro in uneven steps, nearer or further by whose gun is the better one there, never far from cover, into it while the gun cannot shoot. -> way or None"""
        p, k = s.p, s.k; g = p.guns[p.gun]; mag = s.ammo(p.gun)[0]; o = math.atan2(out[1] - feet[1], out[0] - feet[0]) if out else None; away = math.dist(out[:2], feet[:2]) if out else 99
        if now > s.side_at:
            s.side = 0 if s.r.random() < k.still else -s.side if s.side and s.r.random() < .8 else s.r.choice((-1, 1)); s.side_at = now + k.leg * min(2, max(.45, math.exp(s.r.gauss(0, .4))))
            v = p.speed(s.met); across = v[1] * math.cos(b) - v[0] * math.sin(b)
            if s.side and abs(across) > 1.5 and s.r.random() < WITH * k.wit: s.side = 1 if across > 0 else -1
            if s.side and o is not None and 1.8 < away < 6 and s.r.random() < .8: s.side = 1 if wrap(o - b) > 0 else -1      # half a step is cover
            s.crouch = bool(s.side) and d > 6 and now - s.low_at > (2.5 if MOVES else 4) and s.r.random() < (.25 if MOVES else .1) * k.wit
        if o is not None and .5 < away < 5 and d > 4 and (mag <= 0 or p.busy - now > .5) and s.first(now, feet, (o,)) is not None: return o      # the gun cannot shoot: into cover
        def me(x): return mine(g, x) - his(arms.kinds, x)
        here, near, far = me(d), me(max(2, d - 4)), me(d + 4); lean = 0
        if g.kind == 'shotgun' and mag and 2.2 < d < g.far + RUN_IN: lean = 1
        elif arms.near and d < arms.near + 1.5: lean = -1      # not into his shotgun
        elif d > g.far - 2 or close and d > g.best[0] + 2 or near > here + .1 and near >= far: lean = 0 if arms.lane and d > threat.LANE and bar > .7 else 1
        elif far > here + .1 or d < g.best[0] and g.kind != 'sniper' and bar > .7: lean = -1
        side = s.side or (1 if lean else 0)
        if not side: return None
        if lean > 0: want = (b, b + .4, b - .4) if g.kind == 'shotgun' else (b + side * .85, b - side * .85)
        elif lean < 0: want = (b + math.pi - side * .75, b + math.pi + side * .75, b + math.pi)
        else: want = (b + side * math.pi / 2, b - side * math.pi / 2)
        h = s.first(now, feet, (*want, *(b + side * x for x in (1.2, 1.95, -1.2, -1.95))))
        if h is not None and lean <= 0 and s.side and abs(wrap(h - want[0])) > 1.3: s.side = -s.side      # a wall there: the other way, and stay with it
        return h
    air = None; skip = 0; taste = None      # air: (when jumped, second press given?); taste: how fond he is of jumping, of going high, of sliding
    def likes(s):
        """His own habits, always the same under this name."""
        n = (s.p.who or {}).get('name') or str(s.p.num)
        if not s.taste or s.taste[0] != n: r = random.Random('moves ' + n); s.taste = n, [math.exp(r.uniform(-.6, .5)) for _ in range(3)], .45 + .55 * max(0, min(1, (s.p.skill - 2.8) / 1.7))
        return s.taste[1], s.taste[2]
    def higher(s, now):
        """The second press in the air: double jump, Lift or Glide, whichever he has."""
        if s.air and not s.air[1] and now - s.air[0] > .38: s.air = s.air[0], True; s.p.k.say('tap A 4'); s.p.count['high jumps'] += 1
        elif s.air and now - s.air[0] > 1.6: s.air = None
    def moves(s, now, feet, h, jump, run, floor, press):
        """On the way, nobody in sight: a jump, a high one, a slide, only where there is ground to come down on. Counted in 26 recordings on 2 Jan 2027: people leave the ground 11 to 17 times a minute, bots 5 to 7; higher than 3 m 2 to 4 times, bots .3 to 1; low 14 of 100 seconds, bots 4. -> jump"""
        p = s.p
        if not MOVES: return jump
        s.higher(now)
        if s.low_till and now > s.low_till: s.stand(press)
        if jump or h is None or not floor or now < s.skip or p.legs.leap or p.mode in ('stand', 'hide', 'wave') or now < p.busy and p.doing == 'load' or s.charging(now): return jump
        b_ = getattr(p, 'brain', None); q = b_ and b_.spot and b_.spot[2] is not None and p.g.cells[b_.spot[2]].p      # the last steps to his place, and at it: feet on the ground
        if q and dist(q, feet) < 10: return jump
        v = math.hypot(*p.speed(p.num)[:2])
        if v < 4: return jump
        (a, b, c), good = s.likes(); s.skip = now + max(1.3, s.r.expovariate(a * good / 5.5)); far = step(feet, h, 3)
        if not p.ring(feet) or not p.free(now, feet, h, 3) or not p.free(now, far, h, 3): s.skip = now + .8; return jump
        if run and v > 6 and now - s.dive > 3 and s.r.random() < .38 * c: press.append('B'); s.dive = s.low_at = now; s.low_till = now + .75; p.count['slides'] += 1; return jump
        s.air = (now, not (s.r.random() < .3 * b and p.free(now, step(feet, h, 6), h, 3))); p.count['jumps on the way'] += 1; return 5
    def down(s): x = s.p.k.does.get(s.p.num); return bool(x and x[0])
    def stand(s, press):
        s.low_till = 0
        if s.down(): press.append('B')
    def rush(s, now, d, press):
        """Sprint at him, and slide the last metres."""
        p = s.p; v = math.hypot(*p.speed(p.num)[:2])
        if v > 6 and d < 8.5 and now - s.dive > 3 and s.r.random() < s.k.wit: press.append('B'); s.dive = s.low_at = now; s.low_till = now + .7; p.count['slides'] += 1
        elif 3.7 < v < 6.2 and now - p.ran > 1: press.append('LS'); p.ran = now
    def jumps(s, now, feet, h, d, g):
        """Seldom, and only where one lands on floor again."""
        p = s.p
        if now < s.hop or d > (26 if MOVES else 17) or s.charging(now) or g.kind in ('sniper', 'shotgun') or p.legs.leap: return 0
        s.hop = now + (s.r.uniform(2, 6) / (s.likes()[0][0] * s.likes()[1]) if MOVES else s.r.uniform(4, 11)); ok = p.free(now, step(feet, h, 1.5), h, 2.0) and p.ring(feet); p.count['jumps in a fight'] += bool(ok)
        if ok and MOVES: s.air = (now, not (s.r.random() < .22 * s.likes()[0][1] and p.free(now, step(feet, h, 3), h, 3)))
        return 5 if ok else 0
