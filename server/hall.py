# SPDX-License-Identifier: GPL-2.0-or-later
"""The Tower and other social places with several people (D1_AREAS=1; without it nothing here is used): each part of the map is run by a console that stands in it.
Until now one console ran all of it (match.authority): with its player in the hangar, somebody alone in the plaza met nobody there, for a console makes the people only of the part it is in.
Rules: Ad Astra (lovingly, Jim), tower_sensor_ownership.go, tower_shared_state.go: whoever has a part keeps it while there; then the lowest seat there gets it; first taken away, then given; each change counts up. A console that is told of no bit any more has to hear just that, or it goes on.
Ours: a part where nobody is stays with the console that runs the rest. So with one person every word is the same as before."""
import os, time
import match
LISTS = 0x600      # the bytes of a set of object numbers, one bit each
def on(): return os.environ.get("D1_AREAS") == "1"
class Hall(match.Place):
    PURGES = True
    def __init__(s, *a): match.Place.__init__(s, *a); s.runs, s.turns = {}, {}
    def spot(s, h):
        """The part of the map a player is in, as his console says; None on the way."""
        m = getattr(h, "said", None); return None if not m else m[0] if m[0] < min(s.areas, 64) else None
    def share(s):
        """Who runs what now: {part: seat}. 64 is the whole place's own things."""
        with s.lock:
            here = {n: s.spot(h) for n, h in s.seats.items() if h.playing}; main = s.holder if s.holder in s.seats else None
            if main is None: return
            for a in [*range(min(s.areas, 64)), 64]:
                l = [n for n, x in here.items() if x == a]; was = s.runs.get(a); new = was if was in l else min(l) if l else main
                if a == 64 or main in l and was not in l: new = main
                if new != was:
                    s.runs[a] = new; s.turns[a] = s.turns[a] % 0xFFFF + 1 if a in s.turns else s.words
                    if was is not None: s.log(f"   HALL: seat {new} runs {'the place' if a == 64 else f'part {a}'} now, not seat {was}")
    def grant(s, host):
        """The table for this console with its own bits on; a part that another one still holds waits until that one has been told."""
        s.share(); v = bytearray(4 + 12 * 65); mask = 0; mine = set()
        for a, n in s.runs.items():
            h = s.seats.get(n)
            if h is None: continue
            v[4+12*a:12+12*a] = h.join[0x10:0x18]; match.put(v, 12 + 12 * a, "H", s.turns[a])
            if n == host.seat and not any(a in getattr(x, "hands", ()) for x in s.seats.values() if x is not host): mine.add(a); mask |= 1 << (64 - a)
        if not mine and not getattr(host, "hands", None): return None
        host.hands = mine; host.turns = {a: s.turns[a] for a in mine}; return mask, v
    def stale(s, host):
        """Is what this console was told last about its parts no longer so?"""
        s.share(); mine = {a for a, n in s.runs.items() if n == host.seat}; had = getattr(host, "hands", set())
        return bool(had - mine) or any(a not in had and not any(a in getattr(x, "hands", ()) for x in s.seats.values() if x is not host) or a in had and host.turns.get(a) != s.turns[a] for a in mine)
    def message(s, host):
        with s.lock:
            if host.playing and s.stale(host): host.arrived = (0, *(getattr(host, "arrived", None) or ()))      # the whole list with the new table, as after a walk
            return match.Place.message(s, host)
    def lets_go(s, h, kind, mask):
        """What a console let go of on its way out of a part (messages 25, 32, and 26: what it wants deleted). With somebody else here it is deleted for everybody: the next console makes the part's people itself, and the old ones stayed beside them, everybody twice (the user, 1 Jan 2027: both in the plaza, the first one goes to the hangar).
        The real servers answered every such walk within half a second with message 24 (Ad Astra's recordings, lovingly, Jim: notes/bubble-transitions.md; the number it carries: Project Tiger, authority.rs, GPL-2.0-or-later). With one person nothing changes: whoever goes takes his people along. D1_TWICE=1: as it was."""
        if os.environ.get("D1_TWICE") == "1" or len(s.seats) < 2 or not any(mask): return
        with s.lock: s.old_ = bytes(a | b for a, b in zip(s.__dict__.get("old_") or bytes(LISTS), mask))
    def tick(s):
        with s.lock:
            if (old := s.__dict__.pop("old_", None)) and s.seats:      # host.counts tells everybody, each in his own turn
                s.more = s.__dict__.get("more", 0) + 1; n = s.__dict__.get("gen", 0) + s.more & 255; l = s.__dict__.setdefault("swept_", {}); l[n] = old; l.pop(n + 128 & 255, None); s.log(f"   HALL: {sum(x.bit_count() for x in old)} things somebody left behind are deleted, the world has number {n}")
        match.Place.tick(s)
    def leave(s, host):
        with s.lock: host.hands = set(); match.Place.leave(s, host)
