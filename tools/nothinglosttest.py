# SPDX-License-Identifier: GPL-2.0-or-later
"""Nothing is dropped, fetched, made or given up without the player doing it: nothinglosttest.py. Accounts of its own, nothing of anybody's."""
import sys, os, struct, tempfile, json, random, shutil, io, contextlib
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); os.chdir(R); sys.path.insert(0, 'server'); os.environ.update(D1_ESTATE='1', D1_NET='199', D1_ALONE='1', D1_PVE='1')
import objects as o, schema, career
bad = []; ok = lambda x, t: print('ok ' if x else 'BAD', t) or x or bad.append(t)
D = tempfile.mkdtemp(); F = os.path.join(D, 'account.json'); T = o.item_table(); base = json.load(open('start/account.json', encoding='utf-8')); pl = lambda h: T.get(o.kind(h), {}).get('place'); BOOK = o.book()
HOME = lambda p: range(o.PLACES[p], o.PLACES[p] + (3 if p == 0 else 10))
def start(d=None):
    if d is not None: json.dump(d, open(F, 'w'))
    for x in (o.SEATS, o.SAT, o.VSEATS, o.COUNTS): x.clear()
    o.WHOSE[0] = None; o.REVS.clear(); o.REVS['next'] = 1; o.VREVS.clear(); o.VREVS['next'] = 1; p = o.Player(1, F); p.chosen = True; return p
def rows(p, how):      # {handle: slot} of all gear in the profile that would go to the game
    m = schema.decode(0x80801714, how())[0]; r = {}
    for k in range(340):
        c, i = struct.unpack_from('<H', m, 0x38 + 32 * k)[0], struct.unpack_from('<Q', m, 0x40 + 32 * k)[0]
        if c != 0xFFFF and T.get(c, {}).get('place') in o.OUTFIT: r[o.handle(i, c)] = k
    return r
def filled(n, many):
    """The ready-made account, its character n with that many more of every kind."""
    d = json.loads(json.dumps(base)); x = d['slots'][n]; d['active'] = n; cls = ('titan', 'hunter', 'warlock')[n]
    for g in o.OUTFIT[1:]: x['own'] = list(dict.fromkeys([*x['own'], *[c for c, i in T.items() if i['place'] == g and BOOK.get(c, {}).get('rarity') == 'legendary' and o.offered(BOOK[c], cls)][:many]]))
    d.update({k: x[k] for k in ('character', 'gear', 'nodes', 'flags', 'own')}); return d
for n, cls in enumerate(('titan', 'hunter', 'warlock')):
    for many in (0, 6, 9, 10):
        p = start(filled(n, many)); a = rows(p, p.profile_); lost = {h for h in a if h not in {*o.EXTRA}}; b = rows(p, p.profile); w = f'{cls}, {many} more of each kind'
        ok(set(a) <= set(b), f'{w}: all {len(a)} things that were shown are still there {[o.called(h) for h in set(a) - set(b)]}'); ok(set(b) <= set(o.EXTRA), f'{w}: and belong to the character'); ok(len(set(b.values())) == len(b) and set(b) == {h for h in o.numbers() if pl(h) in o.OUTFIT}, f'{w}: each has a slot of its own, none is hidden')
        p = start(); c = rows(p, p.profile); ok(c == b, f'{w}: the same after a start, each in its slot')
        out = [h for h in c if c[h] not in HOME(pl(h))]
        if many == 9: ok(out, f'{w}: {len(out)} lie outside')
        if out:
            q = max(o.OUTFIT[1:], key=lambda g: sum(pl(h) == g for h in out)); two = [h for h in c if pl(h) == q and c[h] in HOME(q) and h not in p.gear.values()][:2]; [p.put_away(h) for h in two]; e = rows(p, p.profile)
            ok(set(e) == set(c) - set(two) and [o.kind(h) for h in p.vault] == [o.kind(h) for h in two], f'{w}: two into the vault, only those are gone'); came = [h for h in out if pl(h) == q and e[h] in HOME(q)]; ok(len(came) == min(2, sum(pl(h) == q for h in out)), f'{w}: {len(came)} from outside took the free places'); ok(all(e[h] == c[h] for h in e if h not in came), f'{w}: nothing else moved'); p = start(); ok(rows(p, p.profile) == e, f'{w}: and so after a start')
# the same sort waits at the Postmaster under the number the outfit's piece has
d = filled(0, 0); p = start(d); a = rows(p, p.profile_); c = next(h for h in a if h not in o.EXTRA and pl(h) == 6); d['slots'][0]['post'] = [c]; p = start(d); b = rows(p, p.profile); ok(c in b and len(p.post()) == 1 and o.kind(p.post()[0]) == c and p.post()[0] != c, 'one of its sort at the Postmaster stays there')
# stacks never lie on things
p = start(filled(0, 9)); b = rows(p, p.profile); st = {k for k, _, m in career.stacks(p) if m}; ok(not st & set(b.values()), 'no stack lies where a thing lies')
# a new character and the vault (the number of a thing there may change, not the thing)
kinds = lambda p: [o.kind(h) for h in p.vault]
for cls, l in o.presets().get('classes', {}).items():
    n = ('titan', 'hunter', 'warlock').index(cls); d = json.loads(json.dumps(base)); mine = sorted({int(c) for x in l for c in x['gear'].values()}); d['vault'] = mine; d['rolls'] = {str(c): dict(seeds='0102030405060708') for c in mine}; look = d['slots'][n]['character']; d['slots'] = [x for k, x in enumerate(d['slots']) if k != n]; d['active'] = 0
    p = start(d); before = {x['id']: json.dumps(x['own']) for x in p.slots}; p.create(bytes.fromhex(look).ljust(120, b'\0')); ok(kinds(p) == mine and all(p.rolls[str(h)]['seeds'] == '0102030405060708' for h in p.vault), f'a new {cls} takes nothing out of the vault'); ok(all(json.dumps(x['own']) == before[x['id']] for x in p.slots if x['id'] in before), f'nor from the other characters')
    ok(all({o.kind(int(c)) for c in p.loadouts[x['name']]['gear'].values()} == {int(c) for c in x['gear'].values()} and all(int(c) in p.has() and int(c) not in p.vault for c in p.loadouts[x['name']]['gear'].values()) for x in l), 'its loadouts name things of its own'); ok(all(o.SEEDS.get(h, '') == next(x['seeds'][str(o.kind(h))] for x in reversed(l) if str(o.kind(h)) in x['seeds']) for x in l[-1:] for h in map(int, p.loadouts[x['name']]['gear'].values()) if str(o.kind(h)) in x['seeds']), 'with the rolls of the outfit')
    ok([r.split('\t')[1] for r in p.beginning().splitlines()][:3] == ['1', '0', '0'], 'the page marks the first as worn'); p.begin(2); ok(kinds(p) == mine and {o.kind(h) for h in p.gear.values()} >= {int(c) for c in l[1]['gear'].values()}, 'another one chosen: put on, the vault as before'); p = start(); p.profile(); ok(kinds(p) == mine, 'and after a start')
# one exotic at a time: nothing is made for it
p = start(filled(0, 0)); p.profile(); rare = lambda h: BOOK[o.kind(h)].get('rarity'); [p.part(h) for h in list(o.numbers()) if pl(h) == 8 and rare(h) != 'exotic' and h not in p.gear.values()]; ex = next(h for h in o.numbers() if pl(h) == 8 and rare(h) == 'exotic'); p.gear[8] = ex; [p.part(h) for h in list(o.numbers()) if pl(h) == 8 and rare(h) != 'exotic']; p.save()
x = next(h for h in o.numbers() if pl(h) == 6 and rare(h) == 'exotic'); had, on, file = set(o.numbers()), dict(p.gear), open(F).read(); r = p.order(f'equip {x}'); ok(not r['ok'] and 'put another heavy weapon on first' in r['why'], f"an exotic where only exotics are left: refused ({r['why']})"); ok((set(o.numbers()), dict(p.gear)) == (had, on) and (json.loads(open(F).read())['slots'] == json.loads(file)['slots']), 'and nothing has changed')
y = next(c for c, i in T.items() if i['place'] == 8 and BOOK.get(c, {}).get('rarity') == 'legendary' and o.offered(BOOK[c], 'titan')); p.gain(y); r = p.order(f'equip {x}'); ok(r['ok'] and p.gear[8] == y and p.gear[6] == x, 'with a legendary there it goes on as before')
# a prize that cannot be handed over is told
said = []; getattr(career, 'SAY', [None])[0:1] = [lambda *a: said.append(' '.join(map(str, a)))]; hand = p.hand; p.hand = lambda c: (_ for _ in ()).throw(ValueError('a reason')); ok(career.won(p, y, random.Random(1)) is None and hasattr(career, 'SAY') and len(said) == 1 and 'a reason' in said[0] and str(y) in said[0], 'a lost prize is one line in the log'); p.hand = hand
shutil.rmtree(D); print('nothing lost test:', 'pass' if not bad else f'{len(bad)} BAD'); sys.exit(bool(bad))
