# SPDX-License-Identifier: GPL-2.0-or-later
"""Items keep their backpack slot: whatever comes in, goes out or is put on, nothing else may move (the game announces what moved as new)."""
import os, sys, tempfile, shutil, random; from pathlib import Path
R = Path(__file__).resolve().parent.parent; D = tempfile.mkdtemp(); os.environ['D1_USER'] = D; sys.path.insert(0, str(R / 'server')); import objects as o
T = o.item_table(); rnd = random.Random(5); L = {pl: [c for c, v in T.items() if v.get('place') == pl][20:60] for pl in (1, 6, 7, 8, 9, 10, 12, 13, 14)}; o.SEATS.clear(); l = [c for pl in L for c in L[pl][:4]]; worn = {pl: L[pl][0] for pl in L}; was = o.settle(l, set(worn.values())); moved = 0
for step in range(3000):
    pl = rnd.choice(list(L)); have = [c for c in l if T[c]['place'] == pl]; new = None
    if rnd.random() < .5 and len(have) < 8: new = rnd.choice([c for c in L[pl] if c not in l]); l.append(new); worn[pl] = new if rnd.random() < .5 else worn[pl]
    elif len(have) > 2: c = rnd.choice([c for c in have if c != worn[pl]]); l.remove(c)
    else: worn[pl] = rnd.choice(have)
    rnd.shuffle(l) if rnd.random() < .1 else None; now = o.settle(l, set(worn.values()))
    assert set(now) == set(l) and len(set(now.values())) == len(now), 'two in one slot'; moved += sum(1 for c in now if c in was and was[c] != now[c])
    for c, k in now.items(): p = T[c]['place']; assert k in (o.LOOKS.get(p) or range(o.PLACES[p] + 1, o.PLACES[p] + 10)), (c, k)
    was = now
assert moved == 0, moved; print('seat test: pass,', len(was), 'items at the end, none ever moved')
