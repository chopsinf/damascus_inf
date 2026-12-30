# SPDX-License-Identifier: GPL-2.0-or-later
"""How many people an activity allows, out of the game's own packages: partysize.py -> server/data/partysize.tsv (activity, least, largest fireteam, most players). Reads only.
The activity definitions are one file (class 0x80801915 in investment_globals): from 0xC0 on a row of {hash, where} for each activity; its definition points (+0x20) at {configuration, name, least +8, largest fireteam +12, most players +16}.
Found by comparing with the 407 activities of Bungie's public list (Project Tiger, fixtures/56578/activities/catalog.json, GPL-2.0-or-later): all 407 agree in both numbers; the 246 it leaves out, all story missions among them, stand only here."""
import os, struct, sys; H = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.path.join(H, 'ui')]; sys.dont_write_bytecode = True
CLASS, ROWS = 0x80801915, 0xC0
def book(S):
    for i, (_, p) in S.best.items():
        if 'investment_globals' in p.name:
            for e, x in enumerate(S.package(i).entries):
                if x[0] == CLASS: return S.tag(0x80000000 | (i >> 10) + 1 << 23 | (i & 0x3ff) << 13 | e)
def sizes(d, n):
    q = lambda o: struct.unpack_from('<q', d, o)[0]; o = []
    for i in range(n): a = ROWS + 16 * i; p = a + 8 + q(a + 8); r = p + 0x20 + q(p + 0x20); assert d[a:a + 4] == d[p:p + 4], i; o.append((i, struct.unpack_from('<I', d, a)[0], *(struct.unpack_from('<3I', d, r + 8) if r > p + 0x20 else (0, 0, 0))))
    return o
if __name__ == '__main__':
    import pkg; F = os.path.join(H, '..', 'server', 'data'); R = {int(r[0]): r for r in (l.rstrip('\n').split('\t') for l in open(os.path.join(F, 'activities.tsv'), encoding='utf-8')) if r[0].isdigit()}; l = sizes(book(pkg.Set()), len(R)); assert all(int(R[i][1], 16) == h for i, h, *_ in l)
    with open(os.path.join(F, 'partysize.tsv'), 'w', encoding='utf-8', newline='\n') as f: f.write('# activity, least, largest fireteam, most players (tools/partysize.py, out of the activity definitions of this build)\n' + ''.join(f'{i}\t{a}\t{b}\t{c}\n' for i, h, a, b, c in l))
    print(len(l), 'activities')
