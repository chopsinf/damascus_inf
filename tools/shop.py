# SPDX-License-Identifier: GPL-2.0-or-later
"""shop.py: server/data/shop.tsv, everything every vendor of the game sells, and server/data/flags.tsv, where each unlock flag is kept. Read from the packages (vendor table 0x80a6001d, sale rows of 0x70 bytes: +0x10 has a price of its own, +0x18 the price, +0x3C what, +0x40 how many,
+0x68 the flag that makes it free; flag table 0x80a6001b, rows of 8 bytes: hash, kind, place; both layouts after Project Tiger, docs/state/vendors.md and grants-and-entitlements.md, GPL-2.0-or-later). Numbers only, none of the game's words."""
import sys, os, struct, collections
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, os.path.join(R, 'tools', 'ui')); from pkg import *
u = lambda b, o: struct.unpack_from('<I', b, o)[0]; q = lambda b, o: struct.unpack_from('<q', b, o)[0]
def at(b, o):
    """A list: how many, where it begins."""
    n = q(b, o); return (n, o + 8 + q(b, o + 8) + 16) if n else (0, 0)
def write(name, head, rows):
    with open(os.path.join(R, 'server', 'data', name), 'w', encoding='utf-8', newline='\n') as h: h.write('# SPDX-License-Identifier: GPL-2.0-or-later\n' + head + '\n'.join('\t'.join(map(str, r)) for r in rows) + '\n')
    print(name, len(rows))
def main():
    S = Set(); T = S.tag(0x80a6001d); n = u(T, 8); rows = []
    for v in range(n):
        d = S.tag(u(T, 0x30 + 24 * v + 16)); m, p = at(d, 0x28)
        for k in range(m):
            r = p + 0x70 * k; c, z = struct.unpack_from('<H2xi', d, r + 0x3C); f = u(d, r + 0x68); cost = []
            if q(d, r + 0x10): x, y = at(d, r + 0x18); cost = [struct.unpack_from('<iH', d, y + 8 * j) for j in range(x)]
            rows.append((v, k, c, z, ','.join(f'{b}:{a}' for a, b in cost if a > 0) or '-', f if f < 8192 else '-'))
    write('shop.tsv', '# What every vendor of build 56578 sells (tools/shop.py): the item, how many, what for (item:how many), the flag that makes it free\nvendor\tsale\tcontent\tmany\tcosts\tfree\n', rows)
    F = S.tag(0x80a6001b); n, f, _ = arr(F, 8); rows = [(i, f'{u(F, f + 8 * i):08x}', *struct.unpack_from('<HH', F, f + 8 * i + 4)) for i in range(n)]; print(collections.Counter(r[2] for r in rows), rows[:3], rows[2815])
    write('flags.tsv', '# Unlock flags of build 56578 (tools/shop.py): number, hash, kind (0 only in a list, 1 and 2 the account, 3 the character), place\nflag\thash\tkind\tplace\n', rows)
if __name__ == '__main__': main()
