# SPDX-License-Identifier: GPL-2.0-or-later
"""The enemies of any world as data for server/pve.py: pvedata.py WORLD [WORLD ..] -> server/data/pve/WORLD.json, out of the game's own packages.
{"areas": {AREA: {"squads": [[group, number, name, [authored bodies of each kind of unit], number of its objective or null]], "volumes": [[group, number, name]]}}}
pvedata.py retail FILE: Project Tiger's table of what the real servers put into the open areas (public_areas.rs, GPL-2.0-or-later, from recordings) -> server/data/pve/retail.json.
pvedata.py plans FILE: where each activity begins, and the parts of a raid (server/tools/capture-rig/activity-insertions-0129.tsv, the same project) -> server/data/pve/plans.json.
How a squad's sizes are found: Project Tiger, d1-oracle squad_def.rs: the squad's body names its definition at +0x28 (class 0x808012d9), whose first list has one entry for each kind of unit."""
import sys, os, json, re, struct; H = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [H, os.path.join(H, '..', 'server')]; OUT = os.path.join(H, '..', 'server', 'data', 'pve')
def sizes(m, t, g):
    """{number: [bodies of each kind of unit]} of one bundle; a squad that does not read as expected is left out."""
    o = {}
    for k, i, e in m.entries(t, g, 1):
        f = e.find(struct.pack('<I', g))
        while f >= 0 and struct.unpack_from('<HH', e, f + 4) != (1, i): f = e.find(struct.pack('<I', g), f + 4)
        if f < 0 or i in o: continue
        try: q = m.u(e, f + 0x28); d = m.S.tag(q) if m.S.cls(q) == 0x808012D9 else b''
        except Exception: continue
        a = d.find(struct.pack('<I', 0x80800184))
        if a < 0 or m.u(d, a + 12) != 0x808014D6: continue
        o[i] = [struct.unpack_from('<Q', d, a + 0x1C + 0x38 * j)[0] for j in range(m.u(d, a + 4))]
    return o
def world(w):
    import host, pvenames as p; o = {}; known = {}
    for r in host.SLICES:
        if r['world'] != w: continue
        rec = p.area(w, int(r['slice_set'])); n = {(g, c, i): x for g, c, i, x, t, q in rec}; back = {(g, x): i for (g, c, i), x in n.items() if c == 3}; l = []
        for g, c, i, x, t, q in rec:
            if c != 1: continue
            if (t, g) not in known: known[t, g] = sizes(p.m, t, g) if t else {}
            l.append([f'{g:08x}', i, x, known[t, g].get(i), back.get((g, re.sub(r'\._squad\[\d+\]$', '._objective', x)))])
        o[r['slice_set']] = dict(squads=l, volumes=[[f'{g:08x}', i, x] for (g, c, i), x in n.items() if c == 29])
    return dict(areas=o)
def retail(f):
    """[{"group", "name", "slots": [["all" | "pick" | "fill", how many, [[[number, [bodies], task, selector, objective, [flags]], ..], ..]]]}]"""
    t = re.sub(r'//.*', '', open(f, encoding='utf-8').read()); ids = {a: int(b.replace('_', ''), 16) for a, b in re.findall(r'const (\w+): u32 = (0x[0-9a-f_]+);', t)}; t = t[t.index('pub const AREAS'):]; t = t[:t.index('\n];')]; o = []
    squad = re.compile(r'\bsf?\(\s*(\d+),\s*&\[([\d, ]*)\],\s*(-?\d+),\s*(-?\d+),\s*(-?\d+),\s*(?:&\[([\w, ]*)\],\s*)?"([^"]*)"')
    for a in re.split(r'\bArea \{', t)[1:]:
        a, _, later = a.partition('later:'); s = []
        for x in re.split(r'Slot::', a)[1:]:
            kind = re.match(r'\w+', x)[0].lower(); n = re.match(r'\w+\(\s*(\d+)\s*,', x); g = []; depth = 0; cur = None
            for q in re.finditer(r'&\[\s*(?=sf?\()|' + squad.pattern, x):      # each inner list that begins with a squad is one encounter
                if q[0].startswith('&['): cur = []; g.append(cur); continue
                cur.append([int(q[1]), [int(v) for v in q[2].split(',') if v.strip()], int(q[3]), int(q[4]), int(q[5]), [int(v.replace('_', ''), 16) for v in (q[6] or '').split(',') if v.strip()], q[7]])
            s.append([kind, int(n[1]) if n else 0, g])
        o.append(dict(group=f"{ids[re.search(r'group: (\w+)', a)[1]]:08x}", name=re.search(r'name: "([^"]*)"', a)[1], slots=s))
    return o
if __name__ == '__main__':
    os.makedirs(OUT, exist_ok=True); put = lambda n, x: open(os.path.join(OUT, n + '.json'), 'w', encoding='utf-8', newline='\n').write(json.dumps(x, separators=(',', ':')).replace('],["', '],\n["'))
    if sys.argv[1] == 'retail': r = retail(sys.argv[2]); put('retail', r); [print(a['group'], a['name'], [(k, n, len(g), sum(len(e) for e in g)) for k, n, g in a['slots']]) for a in r]; sys.exit()
    if sys.argv[1] == 'plans':
        o = {'*': dict(most=26, back=120)}      # how many bodies an area holds, and after how many seconds a squad comes back: server/pve.py says why
        for r in (l.rstrip('\n').split('\t') for l in open(sys.argv[2], encoding='utf-8') if l[:1] not in '#\n'):
            if r[0] != 'world': x = o.setdefault(r[0], {}); x.update(start=int(r[2])) if r[1] == '-1' else x.setdefault('legs', {}).update({r[1]: int(r[2])})
        open(os.path.join(OUT, 'plans.json'), 'w', encoding='utf-8', newline='\n').write('{' + ',\n'.join(f'{json.dumps(k)}: {json.dumps(o[k])}' for k in sorted(o)) + '}\n'); print(len(o) - 1, 'worlds'); sys.exit()
    for w in sys.argv[1:]:
        x = world(w); put(w, x); l = [s for a in x['areas'].values() for s in a['squads']]; print(f"{w}: {len(x['areas'])} areas, {len(l)} squads, {sum(s[3] is None for s in l)} without a size, {sum(s[2] == '?' for s in l)} without a name, {sum(s[4] is not None for s in l)} with an objective")
