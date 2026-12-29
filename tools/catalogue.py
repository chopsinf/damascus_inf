"""One book of all weapons, armour, ghosts, artifacts and class items: server/data/catalogue.json, from what logs/perks/catalogue/build.py read out of the game's packages (names, base stats, own perks, trees with every option)
plus what options add to every ability (tools/gridbook.py). catalogue.py          : make it, checked against the gear book, which was read in the running game and keeps the last word (server/objects.py: book)
catalogue.py find WORDS  : items by name, with all their perks. Holds the game's texts: for the user's own PCs, never in the friend kit."""
import sys, os, json, struct, collections
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); C, F = os.path.join(R, 'logs/perks/catalogue'), os.path.join(R, 'server/data/catalogue.json'); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
def load(f):
    with open(f, encoding='utf-8') as h: return json.load(h)
def lines(f):
    with open(f, encoding='utf-8') as h: k = h.readline().rstrip('\n').split('\t'); return [dict(zip(k, l.rstrip('\n').split('\t'))) for l in h]
def option(o):
    """In the gear book's form: `weights` are the stats taken from the curve (value 0): number, lowest and highest share, seed byte."""
    r = {k: o[k] for k in ('stats', 'perks', 'name', 'text', 'gives', 'kinds') if o.get(k) or k in ('stats', 'perks')}; sc = o.get('scale') or []; w = [s for s, (_, v) in zip(sc, o['stats']) if v == 0 and s[0] in (5, 6, 7)]
    if w: r['weights'] = w
    odd = [s for s, (_, v) in zip(sc, o['stats']) if v and s[1:3] != [1.0, 1.0]]
    if odd: r['scale'] = sc
    return r
def make():
    os.chdir(R); import gridbook; T, I = load(C + '/trees.json'), load(C + '/items.json'); L = {x['content']: x for x in lines(C + '/items.tsv')}; grid = gridbook.grids(); n = collections.Counter(); out = []
    for t, x in enumerate(T):
        N = [dict(hash=a['hash'], group=a['group'], flags=a['flags'], seed=a['seed'], row=a['row'], column=a['column'], steps=[dict(s, options=[option(o) for o in s['options']]) for s in a['steps']]) for a in x['nodes']]
        if N:
            g = grid(t); at = next(i for i in range(0, min(len(g), 0x200), 4) if struct.unpack_from('<I', g, i)[0] == N[0]['hash']); M = gridbook.nodes(g, at); assert len(M) == len(N), t
            for (h, S), y in zip(M, N):
                assert h == y['hash'], t
                for A, Z in zip(S, y['steps']):
                    for o, q in zip(A, Z['options']):
                        if o['every']: q['every'] = o['every']; n['options for every ability'] += 1
                        n['options'] += 1; n['with odd factors'] += 'scale' in q
        out.append(dict(track=x['track'], slots=x['slots'], nodes=N))
    items = {}
    for c, i in I.items():
        l = L.get(c, {}); items[c] = dict(hash=i['hash'], name=i['name'], stats=i['stats'], perks=i['perks'], tree=i['tree']); n['items'] += 1
        if l: items[c].update(type=l['type'], slot=l['slot'], cls=l['class'], rarity=l['rarity'], damage=l['damage'], best=int(l['endgame']), era=l['era'])
    G = load('server/data/gear.json') if os.path.exists('server/data/gear.json') else {}; bad = []      # without the gear book (nobody has read a running game here) there is nothing to compare
    for c, v in G.items():
        i = items.get(c)
        if not i or i['tree'] != v['tree'] or v['tree'] is None: continue
        for j, (a, b) in enumerate(zip(v['nodes'], out[v['tree']]['nodes'])):
            for s, q in zip(a['steps'], b['steps']):
                for o, p in zip(s['options'], q['options']):
                    for k in ('stats', 'perks', 'gives', 'every', 'weights', 'kinds'):
                        if o.get(k, []) != p.get(k, []): bad.append((c, j, k, o.get(k), p.get(k)))
    print(dict(n), 'against the gear book:', len(bad), 'different', bad[:6])
    with open(F + '.new', 'w', encoding='utf-8') as h: json.dump(dict(items=items, trees=out), h, separators=(',', ':'), ensure_ascii=False)
    os.replace(F + '.new', F); print(os.path.getsize(F) >> 10, 'KB')
def find(w):
    B = load(F)
    for c, i in B['items'].items():
        if all(x.lower() in i['name'].lower() for x in w):
            print(c, i['name'], '|', i.get('rarity'), i.get('type'), i.get('damage'), 'of', i.get('era'), 'tree', i['tree'], '| stats', i['stats'])
            for j, x in enumerate(B['trees'][i['tree']]['nodes'] if i['tree'] is not None else []): print('   ', j, ' / '.join(dict.fromkeys(o.get('name', '') for s in x['steps'] for o in s['options'])))
if __name__ == '__main__': find(sys.argv[2:]) if sys.argv[1:2] == ['find'] else make()
