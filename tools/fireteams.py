# SPDX-License-Identifier: GPL-2.0-or-later
"""Fireteams on a star, kept by its bridge (tools/bridge.py host()): who is with whom, who has invited whom. Only sums, no line and no file. A number here is that of the line an order came over, never one that somebody said about themselves."""
import functools, threading, time
MOST, HOLDS, AWAY, SURE = 6, 1800, 120, 30      # people in one; seconds an invitation waits: longer than any match, as it is answered in orbit; seconds a place is kept for somebody whose line broke; seconds after which somebody counts as in whose game cannot say so (an older version)
class Fireteams:
    def __init__(s): s.lock = threading.RLock(); s.l = []; s.who = {}; s.gone = {}; s.asked = {}; s.words = {}; s.coming = {}; s.tells = set()      # l: each a list of numbers, the leader first; asked: (from, to) -> when; words: number -> [count, word, whose]; coming: who said yes and has their place, but whose game is not in the leader's fireteam yet -> since when; tells: whose game says when it is (0.1.15)
    def told(s): return sorted(s.asked), {n: w[:] for n, w in s.words.items()}, sorted(s.coming), sorted(s.tells)
    def of(s, n): return next((t for t in s.l if n in t), [n])
    def lead(s, n): t = s.of(n); return t[0] if len(t) > 1 else 0
    def tell(s, n, word, m=0): s.words[n] = [s.words.get(n, [0])[0] + 1, word, m]
    def here(s, n, who):
        """Somebody has this number now. The same person as before keeps their place, another one begins afresh."""
        if s.who.get(n) != who: s.drop(n)
        s.who[n] = who; s.gone.pop(n, None); s.tells.discard(n)      # they may have come back with another version, and say it again
    def away(s, n): s.gone[n] = time.time()
    def out(s, n):
        s.coming.pop(n, None)
        for t in s.l: n in t and t.remove(n)
        s.l = [t for t in s.l if len(t) > 1]
        for t in s.l: t[0] in s.coming and t.sort(key=lambda x: x in s.coming)      # nobody leads who is not in it yet, while somebody is
        for n in [n for n in s.coming if s.of(n)[0] == n]: del s.coming[n]
    def inside(s, n): s.coming.pop(n, None) is not None and [s.tell(x, 'came', n) for x in s.of(n) if x != n]
    def drop(s, n): s.out(n); s.asked = {k: t for k, t in s.asked.items() if n not in k}; s.who.pop(n, None); s.gone.pop(n, None); s.words.pop(n, None); s.tells.discard(n)
    def tidy(s): now = time.time(); [s.drop(n) for n, t in list(s.gone.items()) if now - t > AWAY]; [s.inside(n) for n, t in list(s.coming.items()) if n not in s.tells and now - t > SURE]; s.asked = {k: t for k, t in s.asked.items() if now - t < HOLDS}
    def invited(s, n): return sorted(a for a, b in s.asked if b == n and a not in s.gone)
    def enter(s, n, m):
        t = s.of(m)
        if n in t: s.asked.pop((m, n), None); return
        if len(t) >= MOST: return s.tell(n, 'full', m)
        s.out(n); t = s.of(m)
        if t not in s.l: s.l.append(t)
        t.append(n); s.asked = {k: x for k, x in s.asked.items() if k != (m, n)}; s.coming[n] = time.time()
        if not {n, t[0]} & s.tells: s.inside(n)      # neither of the two games can say it: as it was before 0.1.15
    def order(s, n, do, m=0):
        """n is who asks."""
        s.tidy(); there = type(m) is int and m != n and m in s.who and m not in s.gone
        if do == 'leave': [s.tell(x, 'left', n) for x in s.of(n) if x != n]; s.out(n)
        elif do == 'lead':      # who leads in the game now. Only the leader hands it on; without a number: somebody of the same fireteam, and only once the leader is gone. Nobody can make themselves the leader, or they could remove people, too
            t = s.of(n); to = m if m else n
            if to in t[1:] and to not in s.gone and (m and t[0] == n or not m and t[0] in s.gone): t.remove(to); t.insert(0, to); s.coming.pop(to, None)
        elif do == 'tells': s.tells.add(n)
        elif do == 'in':      # the games are really together. Who came says it themselves, or the leader about them
            if not m and n in s.tells or s.lead(n) == n and m in s.of(n): s.inside(m or n)
        elif do == 'coming':      # and here not, or not any more: their game is trying to get in
            if n in s.of(n)[1:]: s.coming.setdefault(n, time.time())
        elif do == 'boot':
            if m in s.of(n)[1:] and s.lead(n) == n: s.out(m); s.tell(m, 'booted', n); [s.tell(x, 'left', m) for x in s.of(n) if x != n]
        elif do == 'decline': type(m) is int and s.asked.pop((m, n), None) and s.tell(m, 'declined', n)
        elif do not in ('invite', 'join', 'accept', 'bring'): return
        elif not there: s.tell(n, 'gone')
        elif do == 'invite':
            if m in s.of(n): return
            if len(s.of(n)) >= MOST: return s.tell(n, 'full', n)
            s.asked[n, m] = time.time()
        elif do in ('accept', 'bring') and (m, n) not in s.asked: s.tell(n, 'late', m)
        elif do == 'bring' and s.lead(n) == n:      # "Yes, bring them with me.": all of them or nobody
            l = s.of(n)[:]
            if m not in l: s.tell(n, 'full', m) if len(l) + len(s.of(m)) > MOST else [s.enter(x, m) for x in l]
        else: s.enter(n, m)
def whole(f):
    """One at a time: every line has a thread of its own, and the bridge's news goes through all of it four times a second."""
    @functools.wraps(f)
    def g(s, *a, **k):
        with s.lock: return f(s, *a, **k)
    return g
for _n in ('of', 'lead', 'tell', 'here', 'away', 'out', 'drop', 'tidy', 'invited', 'enter', 'inside', 'order', 'told'): setattr(Fireteams, _n, whole(getattr(Fireteams, _n)))
