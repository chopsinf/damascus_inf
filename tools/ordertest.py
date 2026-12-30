"""The order of the things one carries, as the real servers kept it, and that nothing vanishes: ordertest.py. An account of its own, nothing of anybody's."""
import sys, os, struct, tempfile
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); os.chdir(R); sys.path.insert(0, 'server'); os.environ.update(D1_ESTATE='1', D1_NET='199', D1_ALONE='1')
import objects as o, schema
bad = []; ok = lambda x, t: print('ok ' if x else 'BAD', t) or x or bad.append(t)
d = tempfile.mkdtemp(); f = os.path.join(d, 'account.json'); T = o.item_table(); G = o.OUTFIT
look = open(os.path.join(o.HERE, 'data', 'look.hex')).read().strip() if os.path.exists(os.path.join(o.HERE, 'data', 'look.hex')) else 'c0e070104551701010cd90cf50ce50d870d890d8afffeffff0d290caf02393b8ae3faf0f97274f0f74040404040404040400'
import json; json.dump(dict(character=look, gear={}, nodes={}, flags=[], own=[], vault=[], active=0, slots=[dict(id=0xD100000000000009, character=look, gear={}, nodes={}, flags=[], own=[])], ornaments=1, serial=0), open(f, 'w'))
def start():
    for x in (o.SEATS, o.SAT, o.VSEATS, o.COUNTS): x.clear()
    o.WHOSE[0] = None; o.REVS.clear(); o.REVS['next'] = 1; o.VREVS.clear(); o.VREVS['next'] = 1; p = o.Player(1, f); p.chosen = True; return p
def look_at(p):
    m, _, _ = schema.decode(0x80801714, p.profile()); r = {}
    for k in range(340):
        c = struct.unpack_from('<H', m, 0x38 + 32 * k)[0]
        if c != 0xFFFF and T.get(c, {}).get('place') in G: i = struct.unpack_from('<Q', m, 0x40 + 32 * k)[0]; r[o.handle(i, c)] = (k, struct.unpack_from('<i', m, 0x4C + 32 * k)[0])
    return r, struct.unpack_from('<I', m, 0x30)[0]
p = start(); a, n = look_at(p); of = lambda pl: [h for h in a if T[o.kind(h)]['place'] == pl]; ok(len(of(6)) == 5 and len(of(7)) == 3 and len(of(8)) == 3, 'the ready-made outfit is there, its guns too'); ok(all(h in o.EXTRA for h in a), 'and belongs to the character'); ok(len({v for _, v in a.values()}) == len(a), 'every thing has a number of its own')
w = p.gear[6]; x = next(h for h in of(6) if h != w); p.equip(o.numbers()[x]); b, m = look_at(p); ok(b[x] == (a[x][0], a[w][1]) and b[w] == (a[w][0], a[x][1]), 'put on and taken off: the two swap their numbers, nobody moves'); ok(all(b[h] == a[h] for h in a if h not in (x, w)) and m == n, 'nothing else changes, the counter neither')
p.equip(o.numbers()[w]); ok(look_at(p) == (a, n), 'and back again')
new = next(c for c, i in T.items() if i['place'] == 6 and c not in a and o.book().get(c, {}).get('rarity') == 'legendary'); p.hand(new); p.save(); c, m = look_at(p); ok(c.get(new, (0, 0))[1] == n and m == n + 1, "something won gets the counter's number"); ok(all(c.get(h) == a[h] for h in a), 'and nothing goes away for it or moves')
p = start(); ok(look_at(p) == (c, m), 'the same after a start')
p.lay(new) if not hasattr(p, 'stow') else p.stow(new); p.part(new) if new in p.has() else None; p.save(); e, q = look_at(p); ok(new not in e and all(e[h] == a[h] for h in a), 'into the vault: only it is gone'); p.take(new); e, q = look_at(p); ok(e[new][1] == m, 'out of the vault: it is the newest again')
while p.hand(p.new(new)) == 'in the backpack': p.save()
p.save(); e, _ = look_at(p); l = [k for h, (k, _) in e.items() if T[o.kind(h)]['place'] == 6]; ok(sorted(x for x in l if x < 189) == list(range(93, 103)) and [x for x in l if x >= 189] == [189], 'ten of a kind, the next one waits at the Postmaster')
V = list(p.vault); old = p.post()[0]
for _ in range(25): last = p.new(new); p.hand(last)
p.save(); ok(len(p.post()) == 20 and p.post()[-1] == last and old not in p.post(), 'the Postmaster holds twenty: the oldest is lost for a new one'); ok(p.vault == V, 'and nothing goes to the vault by itself')
have = p.has(); r = p.order(f'get {next(c for c, i in T.items() if i["place"] == 6 and c not in {o.kind(h) for h in have} and c in o.book())}'); ok(not r['ok'] and p.has() == have and p.vault == V, 'nor for the page in the game: it says that there is no room')
import shutil; shutil.rmtree(d); print('order test:', 'pass' if not bad else f'{len(bad)} BAD'); sys.exit(bool(bad))
