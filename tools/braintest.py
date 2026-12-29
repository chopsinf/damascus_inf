"""The new brain against a pretend game (proves that nothing breaks and that each mode comes up; it proves nothing about how good it is)."""
import sys, math, time, random, collections; sys.path.insert(0, 'tools'); import ground, player, squad
class Fake:
    does = {}
    def __init__(s, g): s.g = g; s.ammo = [[9, 9, 30], [4, 4, 8], [0, 0, 0]]; s.me = [*g.cells[min(g.good)].p]; s.foe = [0, 0, 0]; s.able = None; s.see = False; s.hp = 2.0; s.said = collections.Counter(); s.yaw = 0
    def eyes(s): return 5, {0: (0, True, False, tuple(s.me), s.hp), 1: (1, False, s.see, tuple(s.foe), 1.5)}
    def rays(s, l): return [True if a[2] - b[2] > .5 and abs(a[0] - b[0]) < .01 else random.random() < .4 for a, b in l]
    def say(s, c):
        w = c.split(); s.said[w[0]] += 1
        if w[0] == 'look': s.yaw = float(w[1])
        for x in w[1:] if w[0] == 'tap' else (): s.said[x] += 1
        return f'aim 0 turn {s.yaw} tilt 0.0 body 1 at 0' if c == 'me' else 'ok'
if __name__ == '__main__':
    g = ground.load('pvp_rooftops', ['logs/seq/watch0.track', 'logs/seq/watch1.track']); p = player.Player(99, g, collections.defaultdict(player.Side), 3, 0, True, None); f = p.k = Fake(g); modes = collections.Counter(); random.seed(4); now = 1000.0
    for i in range(9000):
        now += .066; phase = i // 150 % 6; a = now * .7; r = {0: 60, 1: 22, 2: 10, 3: 15, 4: 5, 5: 60}[phase]; f.foe = [f.me[0] + r * math.cos(a), f.me[1] + r * math.sin(a), f.me[2]]; f.see = phase in (3, 4); f.hp = max(.2, f.hp - (.3 if i % 25 == 0 else 0)) if f.see else min(2, f.hp + .03); f.ammo[0][0] = 9 - i % 10
        p.tick(now); modes[p.mode] += 1
        if p.legs.way: q = g.cells[p.legs.way[min(1, len(p.legs.way) - 1)]].p; d = math.dist(q, f.me) or 1; f.me = [f.me[k] + (q[k] - f.me[k]) * min(1, .36 / d) for k in range(3)]
    print(dict(modes), 'said', dict(f.said.most_common(14)), dict(p.count)); need = {'look', 'fight', 'red', 'follow', 'hide'}; print('brain test:', 'pass' if need <= set(modes) and f.said['shoot'] > 20 else f'missing {need - set(modes)}')
