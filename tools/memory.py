"""What the test players remember of a map, from round to round and from match to match: memory.py MAP [FOLDER] shows it.
A file of short lines that only grows (user/bots/MAP.mem), written from what the server counted ("seat 5 killed seat 2") and from where the player himself was:
  M time            a match began
  D x y z           one of us died here            d x y z   was on the way here in the 12 s before
  K x y z           one of us killed from here     k x y z   the same for a kill
  P x y z           a person fought us from here, as the one they fought saw it
  O team lives x y z   where a life's first way led, 12 s after its beginning
  R how x y z d h s n   a try to help a friend up who lay there, by one d metres away and h above him, s seconds long, n of them known: 1 he stood up, 0 nothing happened, -1 killed at it, -2 driven off (medic.py)
It decides where somebody goes and by which way, never how he aims or moves. It goes slowly: a place has to be good or bad several times before that counts, old matches fade."""
import os, sys, math, time, random, types, collections, threading
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); C, H = 5.0, 3.5; FADE, MOST, SURE = .88, 40, 4.0; TAIL = 4 << 20; W = {'D': 1.0, 'd': .22, 'K': 1.0, 'k': .22}
def zone(p): return (math.floor(p[0] / C), math.floor(p[1] / C), math.floor(p[2] / H))
class Memory:
    def __init__(s, name, folder=None):
        s.name, s.file, s.lock = name, os.path.join(folder or os.environ.get('BOT_MEMORY') or os.path.join(R, 'user', 'bots'), name + '.mem'), threading.Lock(); s.began = False; s.seen = -1; s.rez = collections.deque(maxlen=300); s.read()
    def read(s):
        """What somebody wrote since the last look (the other players' program does too). Only that: a match is kept as its counts per zone."""
        try: n = os.path.getsize(s.file)
        except OSError: n = 0
        if n == s.seen: return
        if n < s.seen or s.seen < 0: s.at, s.M, s.past = max(0, n - TAIL), [s.fresh()], None; cut = s.at > 0      # another file than before; of a very long one only the end, older matches count for nothing
        else: cut = False
        t = b''
        if n:
            try:
                with open(s.file, 'rb') as f: f.seek(s.at); t = f.read(n - s.at)
            except OSError: return
        e = t.rfind(b'\n') + 1; L = t[:e].decode('utf-8', 'replace').split('\n'); s.at += e      # a line half written waits for the next look
        if cut: L = L[next((i for i, l in enumerate(L) if i and l[:1] == 'M'), len(L)):]
        for l in L:
            w = l.split()
            if not w: continue
            try: v = tuple(map(float, w[1:]))
            except ValueError: continue
            if w[0] == 'M':                                                                # two programs write for one match: the second beginning within two minutes is the same
                t = v[0] if v else 0; m = s.M[-1]
                if m.t is None or t - m.t > 120:
                    if m.any: s.M.append(s.fresh())
                    s.M[-1].t = t
                continue
            m = s.M[-1]; m.any = True; k = w[0]
            if k in ('K', 'k', 'D', 'd', 'P') and len(v) == 3: m.c[k, zone(v)] += 1
            elif k == 'R' and len(v) == 8: s.rez.append(v)
            elif k == 'O' and len(v) == 5: m.o.append((int(v[0]), zone(v[2:])))
        s.M = s.M[-MOST - 1:]; M = [m for m in s.M if m.any][-MOST:]; old = M[:-1]
        if s.past is None or s.past[0] != len(s.M) or s.past[1] != len(old): s.past = (len(s.M), len(old), s.sum(old, 1))      # the matches before this one change no more
        g, b, p = s.past[2]; G, B, P = s.sum(M[-1:], 0); first = collections.Counter()
        for c, d in ((G, g), (B, b), (P, p)):
            for z, v in d.items(): c[z] += v
        for age, o in enumerate(reversed([o for m in M for o in m.o][-24:])): first[o] += .9 ** age
        s.good, s.bad, s.person, s.first, s.matches, s.seen, s.known = G, B, P, first, len(M), n, {}
    past = None
    @staticmethod
    def sum(M, age):
        """Kills, deaths and persons per zone over these matches; the last of them is so many matches old."""
        g, b, p = (collections.Counter() for _ in range(3))
        for i, m in enumerate(reversed(M)):
            for (k, z), c in m.c.items(): (p if k == 'P' else g if k in 'Kk' else b)[z] += FADE ** (i + age) * c * W.get(k, 1)
        return g, b, p
    @staticmethod
    def fresh(): return types.SimpleNamespace(t=None, any=False, c=collections.Counter(), o=[])
    def write(s, lines):
        with s.lock:
            os.makedirs(os.path.dirname(s.file), exist_ok=True)
            with open(s.file, 'a', encoding='utf-8') as f: f.write(''.join([] if s.began else [f'M {time.time():.0f}\n']) + ''.join(k + ''.join(f' {x:.1f}' for x in v) + '\n' for k, v in lines)); s.began = True
    def about(s, c, z):
        """A count with the eight zones around it, half as much."""
        return c[z] + .5 * sum(c[z[0] + x, z[1] + y, z[2]] for x in (-1, 0, 1) for y in (-1, 0, 1) if x or y)
    def value(s, p):
        """-1 (one dies there) .. 1 (one wins there), near 0 while there is little to go by."""
        z = zone(p); v = s.known.get(z)
        if v is None: g, b = s.about(s.good, z), s.about(s.bad, z); v = s.known[z] = (g - b) / (g + b + SURE)
        return v
    def stale(s, team, p):
        """How often the first ways of late led there, 0..1: the enemy knows it by now."""
        z = zone(p); return min(1, sum(s.first[team, (z[0] + x, z[1] + y, z[2])] * (1 if not x and not y else .5) for x in (-1, 0, 1) for y in (-1, 0, 1)) / 3)
    def haunt(s, p):
        """How much a person likes to fight from there, 0..1."""
        return min(1, s.about(s.person, zone(p)) / 4)
class Self:
    """One player's part of it: his last ways, his mood in this life, what to write down."""
    def __init__(s, mem, rng): s.m, s.r = mem, rng; s.life(0, 0)
    def life(s, now, team): s.at, s.team, s.trail, s.told, s.salt = now, team, collections.deque(maxlen=12), False, s.r.random() * 1e6; s.mood = {}; s.cost = {}
    def step(s, now, feet, lives):
        if s.trail and now - s.trail[-1][0] < 1: return
        s.trail.append((now, feet))
        if not s.told and 12 <= now - s.at < 14: s.told = True; s.m.write([('O', (s.team, lives, *feet))])
    def been(s, now, mark, feet):
        l = {zone(p): p for t, p in s.trail if now - t < 13}; l.pop(zone(feet), None); s.m.write([(mark, feet)] + [(mark.lower(), p) for p in l.values()])
    def goal(s, now, p):
        """Added to what a place is worth to go to (player.pick)."""
        return 2.5 * s.m.value(p) + .8 * s.m.haunt(p) - (2.0 * s.m.stale(s.team, p) if now - s.at < 15 else 0)
    def way(s, p):
        """Metres added to a step there: around places where one keeps dying, and in every life by a somewhat different way."""
        z = zone(p); early = time.time() - s.at < 15; c = s.cost.get(z)
        if c and c[0] == (early, s.m.seen): return c[1]
        k = (z[0] // 2, z[1] // 2); m = s.mood.get(k)
        if m is None: m = s.mood[k] = random.Random(hash((k, s.salt))).random() * .9
        v = m + 1.6 * max(0, -s.m.value(p)) + (.8 * s.m.stale(s.team, p) if early else 0); s.cost[z] = ((early, s.m.seen), v); return v
if __name__ == '__main__':
    m = Memory(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None); print(m.name, m.matches, 'matches'); f = lambda t, c: print(t, ', '.join('%d %d %d: %.1f' % (*(((x + .5) * (H if i == 2 else C)) for i, x in enumerate(z)), v) for z, v in c.most_common(8)))
    f('kills from ', m.good); f('deaths at  ', m.bad); f('persons    ', m.person); v = sorted({z for z in (*m.good, *m.bad)}, key=lambda z: m.value(tuple((x + .5) * (H if i == 2 else C) for i, x in enumerate(z))))
    for t, l in (('best', v[::-1][:6]), ('worst', v[:6])): print(t, ', '.join('%d %d %d: %+.2f' % (*(q := tuple((x + .5) * (H if i == 2 else C) for i, x in enumerate(z))), m.value(q)) for z in l))
