# SPDX-License-Identifier: GPL-2.0-or-later
"""rankdata.py [OUT]: what a vendor asks when a new rank with them is reached: which flag brings the question up, which packages one may choose there, and which list holds what is in each -> server/data/ranks.tsv. All of it out of the game's own packages; numbers only.
A question whose choices are package items: the item's own definition names the vendor that shows its contents (the look behind the button "Preview")."""
import sys, os, struct; from pathlib import Path
R = Path(os.environ.get('D1_PROJECT') or Path(__file__).resolve().parents[1]); sys.path[:0] = [str(R / 'tools/ui'), str(Path(__file__).resolve().parent)]; sys.dont_write_bytecode = True
from pkg import Set, arr; import vendorbook as V
TRACK = {4915: 129, 4916: 135, 4917: 130, 4918: 136, 4920: 137, 4921: 133, 4922: 134, 3223: 192, 5602: 191}      # flag -> whose reputation, read off the vendors that ask and the names on the packages: Cryptarch, Dead Orbit, Eris Morn, Future War Cult, New Monarchy, Vanguard, Crucible, Queen's Wrath, House of Judgment (inferred: its package is called Judgment's Tribute and its list House of Judgment Package; Variks' other two of this sort, 5600 and 5601, are for the Challenge of the Elders)
S = Set(); u = V.u; vt = S.tag(0x80a6001d); n, f, _ = arr(vt, 8); ct = S.tag(u(S.tag(0x80a58000), 0x1d0)); _, cf, _ = arr(ct, 8); shut = {*range(44, 63), *range(103, 120)}; out = []
def look(c):
    d = S.tag(u(ct, cf + 16 * c + 8)); return next((u(d, o, 'H') for o in (0xec, 0xf8) if len(d) > o + 6 and u(d, o, 'H') in shut and u(d, o + 4, 'H') == 54), 0)
for v in range(n):
    d = S.tag(u(vt, f + 24 * v + 16)); q, p, _ = arr(d, 0x38); m, s, _ = arr(d, 0x28)
    for k in range(q if m else 0):
        r = V.parts(V.rule(d, p + 40 * k)); g = u(d, p + 40 * k + 32)
        if r and all(x[0] == 'flag' and x[2] == 1 for x in r) and r[0][1] in TRACK and len(r) <= 2:
            for i in range(m):
                o = s + 0x70 * i; c = u(d, o + 0x3c, 'H')
                if d[o + 0x48] == g and look(c): out.append((TRACK[r[0][1]], r[0][1], v, k, i, c, look(c)))
with open(sys.argv[1] if len(sys.argv) > 1 else R / 'server/data/ranks.tsv', 'w', encoding='utf-8', newline='\n') as h: h.write('# track\tflag\tvendor\tquestion\tsale\tpackage\tcontents (vendor)      tools/rankdata.py, from the game\'s own packages\n' + ''.join('\t'.join(map(str, x)) + '\n' for x in out))
print(len(out), 'packages,', len({x[2:4] for x in out}), 'questions')
