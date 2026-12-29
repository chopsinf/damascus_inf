"""Set down where nobody has walked, with floor everywhere, a wall and an edge: does he come back to known ground, never over the edge?"""
import sys, math, collections, random; sys.path.insert(0, 'tools'); import ground, player
from braintest import Fake
def run(seed):
    g = ground.Ground('none'); rows = [(i * .066, (i * .3 % 20, (i // 67) % 8 + .0, 5.0), True, 0) for i in range(1600)]; g.learn(rows); g.finish(); random.seed(seed)
    p = player.Player(99, g, collections.defaultdict(player.Side), 3, 0, False, None); p.r.seed(seed); f = p.k = Fake(g); f.foe = [90, 90, 5]; f.me = [random.uniform(4, 16), -9.0, 5.0]
    def wall(a, b): return any((a[1] + 4) * (b[1] + 4) < 0 and 5 < a[0] + (b[0] - a[0]) * t < 13 for t in (.5,))      # a wall at y -4 from x 5 to 13
    def floor(q): return -12 < q[1] and -3 < q[0] < 23
    def rays(l): return [floor(a) and b[2] < 5.0 if a[2] - b[2] > .1 and abs(a[0] - b[0]) < .01 and abs(a[1] - b[1]) < .01 else wall(a, b) for a, b in l]
    f.rays = rays; now = 50.0
    for i in range(700):
        now += .066; seen = f.said['tap']; f.taps = []; say = Fake.say
        def s2(c): f.taps += c.split()[1:] if c.startswith('tap') else []; return say(f, c)
        f.say = s2; p.tick(now); fw = ('LY+' in f.taps) - ('LY-' in f.taps); lf = ('LX-' in f.taps) - ('LX+' in f.taps)
        if fw or lf:
            h = f.yaw + math.atan2(lf, fw); q = [f.me[0] + .33 * math.cos(h), f.me[1] + .33 * math.sin(h), 5.0]
            if not wall(f.me, q): f.me = q
        if not floor(f.me): return 'fell'
        if g.firm(f.me, .3): return 'home after %.0f s' % (now - 50)
    return 'never: %s %s' % ([round(x, 1) for x in f.me], dict(p.count))
r = [run(i) for i in range(12)]; print('feel test:', 'pass' if all(x.startswith('home') for x in r) else 'FAIL', r)
