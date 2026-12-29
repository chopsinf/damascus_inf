"""Talent grids straight from the game's packages, no running game needed (tools/gearbook.py reads the same out of memory). Checks the gear book against them and adds what it lacked:
`every`: names of what an option adds to EVERY ability (target 255), which the match card has a list of its own for (+0x194). gridbook.py [write]"""
import sys, struct, json, os, collections; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ui')); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import pkg; from gearbook import lst, stats
TABLE, F = 0x80A5E261, 'server/data/gear.json'; u = lambda b, o: struct.unpack_from('<I', b, o)[0]
def grids():
    S = pkg.Set(); d = S.tag(TABLE); i = d.find(struct.pack('<4I', 1405, 0, 0x808017cb, 0)) + 16
    def grid(t): w = u(d, i + 24 * t + 16); return S.tag(w) if w else None
    return grid
def nodes(g, at):
    """at: where the first node lies."""
    r = []
    for j in range(u(g, at - 0x40)):
        n = at + 64 * j; k, p, _ = lst(g, n + 0x18); steps = []
        for y in range(k):
            P = p + 0x90 * y; k2, p2, _ = lst(g, P); o = []
            for z in range(k2):
                E = p2 + 0x58 * z; m, w, q = lst(g, E + 0x10), lst(g, E + 0x20), lst(g, E); G = [[u(g, q[1] + 16 * v), g[q[1] + 16 * v + 4]] for v in range(q[0])] if q[2] == 0x808018e8 else []; G = [v for v in G if v[0] not in (0x811c9dc5, 0)]
                o.append(dict(gives=[v for v in G if v[1] != 255], every=[v[0] for v in G if v[1] == 255], stats=stats(g, m, 0x80801787), perks=[struct.unpack_from('<h', g, w[1] + 2 * v)[0] for v in range(w[0])] if w[2] == 0x80804628 else []))
            steps.append(o)
        r.append((u(g, n), steps))
    return r
if __name__ == '__main__':
    B = json.load(open(F)); grid = grids(); at = collections.Counter(); bad = same = n = 0; who = []
    for c, x in B.items():
        if not x['nodes']: continue
        g = grid(x['tree']); h = struct.pack('<I', x['nodes'][0]['hash']); p = [i for i in range(0, min(len(g), 0x200), 4) if g[i:i+4] == h] if g else []; a = p[0] if p else None
        if a is None: bad += 1; print(c, 'grid', x['tree'], 'not matched'); continue
        at[a] += 1; N = nodes(g, a)
        if len(N) != len(x['nodes']): bad += 1; print(c, 'nodes', len(N), len(x['nodes']), 'at', a); continue
        for (hs, S2), y in zip(N, x['nodes']):
            for A, Z in zip(S2, y['steps']):
                for o, q in zip(A, Z['options']):
                    ok = o['perks'] == q['perks'] and o['stats'] == q['stats'] and o['gives'] == q.get('gives', []) and hs == y['hash']; same += ok; bad += not ok
                    if o['every']: q['every'] = o['every']; n += 1; who.append((c, [hex(v) for v in o['every']]))
    print('first node at', dict(at), 'options the same', same, 'different', bad); print('options for every ability:', n, 'items', len({c for c, _ in who}), who[:14])
    if 'write' in sys.argv and not bad: json.dump(B, open(F + '.new', 'w'), separators=(',', ':')); os.replace(F + '.new', F); print('written')
