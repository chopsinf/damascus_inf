# SPDX-License-Identifier: GPL-2.0-or-later
"""What the bots take personally, and what they agree on without a word. Knows nothing of the game: tools/player.py tells it what is seen (shim/src/eyes.rs `signs`), tools/moodtest.py tries it.
Anger: who crouches again and again on one's body, or goes on shooting it, is hunted by that bot for a while.
Pact: in Destiny 1 a wave before the heavy ammo opens meant that nobody takes it."""
import math, collections
WAVES = {0}      # which emote numbers are a wave. None: every emote counts, until the numbers have been read in the game (`signs raw`)
class Anger:
    LASTS = 60                                       # seconds, counted from coming back
    BAG, BAG_IN, BAG_NEAR = 3, 5.0, 2.3              # so many crouches within so many seconds, so near to the body
    SHOTS, SHOTS_IN, SHOTS_NEAR, SPRAY = 6, 6.0, 12, 1.0      # shots; the first second does not count: that is the end of the burst that killed
    AIM = .92                                        # the hand drifts 8 % less
    def __init__(s): s.at = None; s.until = 0; s.why = ''; s.spot = None; s.kill = -99; s.count = collections.Counter()
    def fell(s, now, spot): s.spot, s.when = tuple(spot), now; s.low, s.heard = {}, {}; s.bags, s.shots = (collections.defaultdict(collections.deque) for _ in 'ab')
    def watch(s, now, folk, foes):
        """While dead. folk: number -> (place, crouched, emote, shots so far) of everybody alive; foes: the numbers of the enemies. -> whom this makes angry just now, or None"""
        if s.spot is None: return None
        for i in foes:
            if i not in folk: s.low.pop(i, None); s.heard.pop(i, None); continue
            p, low, _, shots = folk[i]; flat = math.dist(p[:2], s.spot[:2]); level = abs(p[2] - s.spot[2]) < 3; b, h = s.bags[i], s.shots[i]
            if low and not s.low.get(i, True) and flat < s.BAG_NEAR and level: b.append(now)
            # nobody tells where a shot goes: near the body, and nobody else around to shoot at
            if shots > s.heard.get(i, shots) and now - s.when > s.SPRAY and flat < s.SHOTS_NEAR and level and not any(j != i and math.dist(q[0], p) < 25 for j, q in folk.items()): h.extend([now] * min(9, shots - s.heard[i]))
            s.low[i], s.heard[i] = low, shots
            for l, most in ((b, s.BAG_IN), (h, s.SHOTS_IN)):
                while l and now - l[0] > most: l.popleft()
            why = 'crouched on the body' if len(b) >= s.BAG else 'shot at the body' if len(h) >= s.SHOTS else None
            if why: b.clear(); h.clear(); s.at, s.until, s.why = i, now + s.LASTS, why; s.count[why] += 1; return i
        return None
    def back(s, now):
        """Alive again: from now on it counts."""
        s.spot = None; s.until = now + s.LASTS if s.at is not None and now < s.until else 0
    def killed(s, now): s.kill = now      # this bot killed somebody (the server's log says so, up to half a second late)
    def target(s, now, there):
        """Whom he hunts, or None. there: the numbers of all who are alive."""
        if s.at is None: return None
        if now > s.until: s.at = None; s.count['calmed down'] += 1; return None
        if s.at not in there:
            if now - s.kill < 2.5: s.at = None; s.count['got even'] += 1
            return None
        return s.at
class Pact:
    """Which sides leave the heavy ammo alone. A side is a team, or one player where everybody is alone. heavy: ('open' | 'taken' | None, how often it came), from the server's log (player.Crates.heavy)."""
    EARLY = 40      # a wave so many seconds before the crates show counts for them
    def __init__(s): s.sides = set(); s.gen = s.until = 0
    def agree(s, now, heavy, *sides):
        g = heavy[1] if heavy[0] == 'open' else heavy[1] + 1
        if g != s.gen: s.sides = set()
        s.sides, s.gen, s.until = s.sides | set(sides), g, now + s.EARLY
    def holds(s, side, now, heavy):
        if side not in s.sides: return False
        if heavy[1] == s.gen and heavy[0] == 'open': return True
        if heavy[1] < s.gen: return now < s.until      # still to come
        s.sides = set(); return False                 # somebody took it, or the round is over
    def leave(s, side): s.sides = s.sides - {side}
class Greeter:
    """When somebody waves: does this bot answer, and when. One of these a bot."""
    FAR, SIDE, REST, HOLD = 45, 1.2, 25, 2.6      # metres; radians to the side; seconds between answers; how long one stands there waving
    def __init__(s, rng): s.r = rng; s.seen = set(); s.to = None; s.last = -99
    def calm(s, now, hurt, seen): return now - hurt > 3 and not (set(seen) - ({s.to[0]} if s.to else set()) - s.seen)
    def look(s, now, folk, sees, hurt, seen, deal, done):
        """folk: number -> emote (-1: none) of the people, not of our bots; sees(number): in view and in front? hurt: when he was hit last; seen: enemies noticed; deal: is it about heavy ammo now; done: this side has agreed already.
        -> None, or (whom, 'wait' | 'now' | 'hold')"""
        for i in list(s.seen):
            if folk.get(i, -1) < 0: s.seen.discard(i)
        if s.to:
            i, at, start = s.to[:3]
            if hurt > start or not s.calm(now, hurt, seen) or now > at + s.HOLD: s.to = None; return None
            if now < at: return i, 'wait'
            if not s.to[3]: s.to[3] = True; s.last = now; return i, 'now'
            return i, 'hold'
        for i, e in folk.items():
            if e < 0 or i in s.seen or not sees(i): continue
            s.seen.add(i); wave = WAVES is None or e in WAVES      # looked at once an emote
            if s.calm(now, hurt, seen) and (deal and wave and not done or now - s.last > s.REST and s.r.random() < .45): s.to = [i, now + s.r.uniform(.7, 1.6), now, False, wave]; return i, 'wait'
        return None
