"""Does a recording become the right ground? A made-up walk: 20 m straight, a drop of 3 m, back round by a slope, and a stretch in a kill zone."""
import sys, os, math; sys.path.insert(0, 'tools'); import ground
g = ground.Ground('none'); g.z = [dict(name='softkill_x', lo=(5, 5, -9), hi=(9, 9, 9), pts=[(5, 5), (9, 5), (9, 9), (5, 9)])]
rows, t = [], 0.0
def go(a, b, floor=True, v=6):
    global t; n = max(1, int(math.dist(a, b) / v / .066))
    for i in range(n): t += .066; rows.append((t, tuple(a[k] + (b[k] - a[k]) * i / n for k in range(3)), floor, 0))
for _ in range(3): go((0, 0, 3), (20, 0, 3)); go((20, 0, 3), (23, 0, 0), False); go((23, 0, 0), (23, -10, 0)); go((23, -10, 0), (0, -10, 0)); go((0, -10, 0), (0, 0, 3))
go((0, 0, 3), (7, 7, 3)); g.learn(rows); g.finish(); a, b = g.near((18, 0, 3)), g.near((22.8, -3, 0)); w = g.way(a, b); back = g.way(b, a)
def length(w): return sum(math.dist(g.cells[x].p, g.cells[y].p) for x, y in zip(w, w[1:]))
ok = {'drop is a way down': length(w) < 10, 'but not up': length(back) > 35, 'no floor in the air': g.near((21.5, 0, 1.5), 0) is None, 'kill zone is no ground': g.near((7, 7, 3), 0) is None and g.refused > 0, 'edge is not firm': not g.firm((21.6, 1.5, 3), .55), 'the walk is firm': g.firm((10, .2, 3))}
f = 'logs/you/selftest-0.rec'; os.makedirs('logs/you', exist_ok=True); open(f, 'w').write('# input test\n' + ''.join(f'{t:.2f} 0 {p[0]:.2f} {p[1]:.2f} {p[2]:.2f} 0 0 2.00 {int(fl)} - 0\n' + f'{t:.2f} 3 1 1 1 9 9 2 - 1 -\n' for t, p, fl, _ in rows)); h = ground.load('selftest'); os.remove(f); ok['the same from a file'] = abs(len(h.good) - len(g.good)) < 25 and len(h.good) > 40
import ground as whole_; n = whole_.from_net('pvp_venus_hcc'); a = n.near((-37.85, 38.59, -1.6)); ok['the Salvage probe of Asylum can be walked to'] = a is not None and a in n.good
print('ground test:', 'pass' if all(ok.values()) else [k for k, v in ok.items() if not v])
