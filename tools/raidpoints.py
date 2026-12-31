# SPDX-License-Identifier: GPL-2.0-or-later
"""The checkpoints the Director knows, out of the game's own packages: raidpoints.py [ROOT] -> server/data/raidpoints.tsv (activity, number, the phase's hash, the character's flag). Reads only.
They stand in the file of the activity definitions (class 0x80801915, tools/partysize.py) as 49 lists of {phase, flag, a second flag or -1} (0x808017F8), the first seven in the order of the activities 12 to 16, 160 and 161: Vault of Glass three times, Crota's End twice, King's Fall twice, each with phases of its own world and flags of its own.
Lists 43 and 44 are Wrath of the Machine's, by their phases: 380 and 381. Which is whose the file does not say in a way we can read, so each gets its own by the order, and the other's flag beside it (raid.py raises both). The raids of April 2017 (619 to 626, lists 45 to 48) are left out: they always begin at the beginning.
Meaning of the list: Ad Astra, notes/crotas-end.md (lovingly, Jim)."""
import os, struct, sys; H = os.path.dirname(os.path.abspath(__file__)); R = sys.argv[1] if len(sys.argv) > 1 else os.path.join(H, '..'); sys.path[:0] = [os.path.join(R, 'tools', 'ui'), H]; sys.dont_write_bytecode = True
ORDER, LIST = (12, 13, 14, 15, 16, 160, 161), 0x808017F8; WRATH = {380: (43, 44), 381: (44, 43)}; NEST = 0xDBECB617      # the climb to Vosik's room, a phase of no other raid
def lists(d):
    q = lambda o: struct.unpack_from('<q', d, o)[0]; h = 0x38 + 8 + q(0x40); assert q(h) == q(0x38) == 49
    for i in range(49): a = h + 16 + 16 * i; n = q(a); b = a + 8 + q(a + 8); assert q(b) == n and struct.unpack_from('<I', d, b + 8)[0] == LIST; yield [struct.unpack_from('<IHH', d, b + 16 + 8 * j) for j in range(n)]
if __name__ == '__main__':
    import pkg, partysize; o = list(lists(partysize.book(pkg.Set())))
    with open(os.path.join(H, '..', 'server', 'data', 'raidpoints.tsv'), 'w', encoding='utf-8', newline='\n') as f: f.write('# activity, checkpoint, phase, flag, a second flag or none (tools/raidpoints.py, out of the activity definitions of this build)\n' + ''.join(f'{a}\t{n}\t{p:08x}\t{x}\n' for a, l in zip(ORDER, o) for n, (p, x, _) in enumerate(l)) + ''.join(f'{a}\t{n}\t{p:08x}\t{x}\t{o[j][n][1]}\n' for a, (i, j) in WRATH.items() if NEST in {p for p, *_ in o[i]} and [p for p, *_ in o[i]] == [p for p, *_ in o[j]] for n, (p, x, _) in enumerate(o[i])))
    print(sum(map(len, o[:len(ORDER)])), 'checkpoints')
