"""The timers as the game reads them (exe+2BDE80 the clock, exe+103A420 the time left), fed with the server's own messages: they tick to the end of the match, also when messages come late."""
import math, os, struct, sys; sys.path.insert(0, 'server'); os.environ['D1_MATCH'] = 'countdown=8'
import match, host, schema
class Clock:
    """The game's: the last stamp, counted on at 30 a second since it came, never backwards."""
    def __init__(s): s.stamp = s.high = 0; s.came = None
    def hear(s, stamp, now): s.came is None or s.now(now); s.stamp, s.came = stamp, now
    def now(s, now): s.high = max(s.high, s.stamp + math.floor((now - s.came) * 30 + 1e-6)); return s.high
    def left(s, t, now):
        on, least, most, base, long, start, rate = t; e = min(max(math.floor((s.now(now) - start) * rate) + base, least), most) - base if on else 0
        return (long - e) // 30
def read(p):
    """A message 5 without authority: its stamp, and the timer if it is in it."""
    r = schema.Reader(p); r.take(8); assert not r.take(1); stamp = r.take(32); r.take(1); t = None
    while r.take(1):
        k = bytearray(8); schema.walk(0x808004B1, k, 0, r, set()); n = r.take(32); v = r.take(n)
        if k[4] == match.TIMER: b = schema.Reader((v << -n % 8).to_bytes((n + 7) // 8, 'big')); assert b.take(2) == 3; m = bytearray(36); schema.walk(0x80800725, m, 0, b, set()); t = (m[0], *struct.unpack_from('<5if', m, 4))
    return stamp, t
class Time:                                               # the server's own time, so that nobody has to wait
    t = 1000.0
    def time(s): return s.t
class Seat: seat = team = 0; playing = True; join = bytearray(0x100); sent = last = 0; seen = {}; say = lambda s, *a: None
def end(name, late=(), stamps=None):
    """Play the last seconds of a match and its end; late: (from, to) seconds after the end without messages. -> what the screen shows, twice a second."""
    old = match.STAMPS; match.STAMPS = stamps or old; match.time = T = Time()
    try:
        w = host.WORLDS['pvp_anomaly']['world']; g = match.Game(host.records(w, 0), 1, match.rules(name, {}), lambda *a: None, w); h = Seat(); g.seats[0] = h; g.stats[0] = dict.fromkeys(('score', 'kills', 'deaths', 'assists'), 0); g.points = {0: 0, 1: 0}
        g.go(match.PLAY); T.t += 13; g.began = None; g.go(match.RESULTS); over = T.t; c = Clock(); h.sent = 0; timer = None; shown = []; wait = []
        for i in range(int(10 * (g.rule['results'] + g.rule['after']))):
            T.t = over + i / 10; h.last = 0
            if i and i % 5 == 0: shown.append(c.left(timer, T.t))
            wait.append(g.message(h))
            if not late or not late[0] <= i / 10 < late[1]:
                for p in wait: s, t = read(p); c.hear(s, T.t); timer = t or timer
                wait = []
            if i == 10 * g.rule['results']: g.go(match.POSTGAME)
        return shown
    finally: match.STAMPS = old; match.time = __import__('time')
def stands(shown): return max(sum(1 for _ in g) for _, g in __import__('itertools').groupby(shown)) / 2      # seconds the longest unchanged number was on the screen
assert match.STAMPS == match.TICKS, 'the game counts on at 30 a second by itself'
for name in ('Trials of Osiris', 'Elimination', 'Clash', 'Rumble'):
    for late in ((), (3, 5), (0.1, 6), (10, 40)):      # two clocks one after the other: 7 seconds, then 45 for the pages (server/match.py rules)
        r = match.rules(name, {}); s = end(name, late); k = 2 * r['results']
        for p, long in ((s[:k], r['results']), (s[k:], r['after'])): assert p[0] in (long - 1, long) and p[-1] in (0, 1) and p == sorted(p, reverse=True) and stands(p) <= 1.5, (name, late, long, p)
s = end('Trials of Osiris', (3, 5), 10); assert stands(s) >= 2.5, ('with 10 stamps a second it stood still', s)
print(f'timer test: pass (with 10 stamps a second and two seconds without messages it stood still for {stands(s):.1f} s)')
