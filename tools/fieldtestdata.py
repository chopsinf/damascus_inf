# SPDX-License-Identifier: GPL-2.0-or-later
"""fieldtests.py [OUT]: the Gunsmith's test weapons out of the game's packages -> server/data/fieldtests.tsv: the weapon, how much of its goal is wanted, the value that counts it, the flag that takes it off his shelf. Numbers only. A test weapon and its goal bear the same hash."""
import sys, os, struct; from pathlib import Path
R = Path(os.environ.get('D1_PROJECT') or Path(__file__).resolve().parents[1]); sys.path[:0] = [str(R / 'tools/ui'), str(Path(__file__).resolve().parent)]; sys.dont_write_bytecode = True
from pkg import Set, arr; import vendorbook as V
S = Set(); u = V.u; it = S.tag(0x80a6000c); n, f, _ = arr(it, 8); g = S.tag(0x80a6000d); m, g0, _ = arr(g, 8); goal = {u(g, g0 + 64 * k): (u(g, g0 + 64 * k + 32), u(g, g0 + 64 * k + 4, 'H')) for k in range(m)}
vt = S.tag(0x80a6001d); _, v0, _ = arr(vt, 8); d = S.tag(u(vt, v0 + 24 * 25 + 16)); q, s, _ = arr(d, 0x28); out = {}
for i in range(q):
    o = s + 0x70 * i; c = u(d, o + 0x3c, 'H'); r = V.rules(d, o); h = u(it, f + 24 * c)
    if len(r) == 1 and r[0][0] == 'flag' and r[0][2] == 0 and h in goal: out[c] = (c, *goal[h], r[0][1])
with open(sys.argv[1] if len(sys.argv) > 1 else R / 'server/data/fieldtests.tsv', 'w', encoding='utf-8', newline='\n') as w: w.write('# weapon\twanted\tvalue\tflag      tools/fieldtests.py, from the game\'s own packages\n' + ''.join('\t'.join(map(str, x)) + '\n' for _, x in sorted(out.items())))
print(len(out), 'test weapons')
