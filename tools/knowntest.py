"""Is the kept ground (tools/known.py) the same as the one worked out from every recording? For all maps: from the start, loaded again, learned one recording at a time, and with the recordings moved away. Works in a folder of its own. knowntest.py [OLD: folder with another ground.py to compare with]"""
import sys, os, glob, math, random, shutil, tempfile, time, importlib.util; sys.path.insert(0, 'tools'); import ground, known; known.LIVE = -1e9
old = ground
if len(sys.argv) > 1: q = importlib.util.spec_from_file_location('oldground', os.path.join(sys.argv[1], 'ground.py')); old = importlib.util.module_from_spec(q); q.loader.exec_module(old); old.R = ground.R
def same(a, b):
    """Every cell, step, jump, number and list; not the order of a cell's steps."""
    bad = [k for k in ('good', 'walk', 'goals', 'lane', 'trust', 'netted', 'refused') if getattr(a, k) != getattr(b, k)]
    if len(a.cells) != len(b.cells) or a.next != b.next: return bad + ['cells']
    for k in ('p', 'n', 'leap', 'bad'):
        if any(getattr(a.cells[i], k) != getattr(b.cells[i], k) for i in a.cells): bad.append(k)
    if any(set(a.cells[i].out) != set(b.cells[i].out) or len(set(b.cells[i].out)) != len(b.cells[i].out) for i in a.cells): bad.append('steps')
    if {k: l for k, l in a.col.items() if l} != {k: l for k, l in b.col.items() if l}: bad.append('columns')
    return bad
def cost(g, w): return sum(math.dist(g.cells[i].p, g.cells[j].p) * (1 + .5 / g.cells[j].n ** .5) * g.off(j) + g.cells[j].bad * 4 + (3 if j not in g.cells[i].out else 0) for i, j in zip(w, w[1:]))
def ways(a, b, n=25):
    r = random.Random(1); G = sorted(a.good); eq = no = 0; off = 0.0
    for _ in range(n):
        i, j = r.sample(G, 2); v, w = a.way(i, j), b.way(i, j)
        if (v is None) != (w is None): off = 9e9; continue
        if v is None: no += 1; continue
        eq += v == w; off = max(off, abs(cost(a, v) - cost(a, w)))
    return eq, n - no, off
wrong = []; total = [0, 0, 0.0]; T = {'old': 0, 'first': 0, 'ready': 0}
for f in sorted(glob.glob(os.path.join(ground.R, 'server', 'data', 'paths', '*.net'))):
    m = os.path.basename(f)[:-4]; d = tempfile.mkdtemp(); t = [time.perf_counter()]; a = old.fresh(m) if hasattr(old, 'fresh') else old.load(m); t.append(time.perf_counter()); b = known.load(m, d); t.append(time.perf_counter()); how = []; c = known.load(m, d, say=how.append); t.append(time.perf_counter())
    for k, x, y in zip(T, t, t[1:]): T[k] += y - x
    R = {'first': same(a, b), 'ready': same(a, c)}; e, n, o = ways(a, c); total[0] += e; total[1] += n; total[2] = max(total[2], o)
    if how != ['ready']: R['how'] = how
    recs = sorted(glob.glob(os.path.join(ground.R, 'logs', 'you', m + '-*.rec')))
    if recs:
        r = tempfile.mkdtemp(); d2 = tempfile.mkdtemp(); L = known.LIVE; known.load(m, d2, r)
        for x in recs: shutil.copy2(x, r); os.utime(os.path.join(r, os.path.basename(x)), (1, 1)); how = []; g = known.load(m, d2, r, how.append); R['one by one'] = same(a, g) if x == recs[-1] else []
        if len(recs) > 1 and how != ['added']: R['how added'] = how
        for x in os.listdir(r): os.remove(os.path.join(r, x))
        R['recordings gone'] = same(a, known.load(m, d2, r)); os.remove(os.path.join(d2, m + '.known')); R['gone, from the walks'] = same(a, known.load(m, d2, r))
        shutil.rmtree(d2); d2 = tempfile.mkdtemp(); known.LIVE = 9e9; [shutil.copy2(x, r) for x in recs]; R['still being written'] = same(a, known.load(m, d2, r)); known.LIVE = L; shutil.rmtree(r); shutil.rmtree(d2)
    b = open(os.path.join(d, m + '.known'), 'rb').read(); open(os.path.join(d, m + '.known'), 'wb').write(b[:len(b) // 2]); R['damaged file'] = same(a, known.load(m, d)); shutil.rmtree(d)
    if any(R.values()): wrong.append((m, {k: v for k, v in R.items() if v}))
print('known test:', 'pass' if not wrong and total[2] < 1e-6 else wrong, '| ways: %d of %d the same step by step, the largest difference in cost %.2g' % tuple(total), '| ' + ', '.join(f'{k} {v:.2f} s' for k, v in T.items()), 'for all maps')
