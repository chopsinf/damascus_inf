# SPDX-License-Identifier: GPL-2.0-or-later
"""itemfacts.py: server/data/itemfacts.tsv, for every item of the game: its hash, the kind of place it lies in, how many make a stack, and what its button does. Read from the packages (item definition +0x80, +0x84, +0x88 and +0x8b, display record +0x08;
the offsets are Project Tiger's, d1-oracle item_def.rs and economy_tables.rs, GPL-2.0-or-later; +0x80 and +0x8b from the game's own check, exe+ffe270: of things with the same number there one can only be held once, 811c9dc5 means none; +0x8b: each is a thing of its own, no stack). Numbers and one letter only, none of the game's words: the file may go to friends."""
import sys, os, struct, collections
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, os.path.join(os.environ.get('D1_PROJECT') or R, 'tools', 'ui')); from pkg import *; import texts
GONE = {'Dismantle', 'Discard', 'Scrap', 'Delete', 'Abandon', 'Abandon Orders', 'Stow'}      # D: these make a thing go away (Project Tiger's list, item-actions.json; "Abandon Orders" is ours)
USE = {'Use', 'Open', 'Accept Reward', 'Collect', 'Commission', 'Learn', 'Combine', 'Convert to Key', 'Package', 'Shatter'}      # U: opened or used; anything else: -
def main():
    u = texts.u32; S = Set(); CL, SV = S.tag(0x80a58000), S.tag(0x80a58001); ct, it = S.tag(u(CL, 0x1d0)), S.tag(u(SV, 0x288)); N, f, _ = arr(ct, 8); n, g, _ = arr(it, 8, 0x808016bd); assert n == N, (n, N); T = texts.Texts(S, u(CL, 0x370)); c = collections.Counter(); out = []
    for k in range(N):
        d, e = S.tag(u(ct, f + 16 * k + 8)), S.tag(u(it, g + 24 * k + 16)); p = struct.unpack_from('<q', d, 8)[0]; w = ''
        if p:
            i, h = texts.i16(d, 8 + p), u(d, 12 + p)
            if 0 < i < T.n and h not in (0, 0x811c9dc5): w = ' '.join((T.lib(i).get(h) or '').replace('\0', '').split())
        a = 'D' if w in GONE else 'U' if w in USE else '-'; c[a] += 1; out.append(f"{k}\t{u(it, g + 24 * k):08x}\t{e[0x88]}\t{u(e, 0x84)}\t{a}\t{'-' if u(e, 0x80) == 0x811c9dc5 else format(u(e, 0x80), '08x')}\t{int(e[0x8b] != 0)}")
    x = S.tag(0x80a60004); m = u(x, 0x8c); out += [f"b{b}\t{a}\t{k}" for b, a, k in (struct.unpack_from('<III', x, 0x90 + 20 * j) for j in range(m))]      # the game's own table of places: first slot, how many
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'server', 'data', 'itemfacts.tsv'), 'w', encoding='utf-8', newline='\n') as h: h.write("# SPDX-License-Identifier: GPL-2.0-or-later\n# Every item of build 56578 (tools/itemfacts.py): the kind of place, the most in one stack, the button: D it goes away, U used or opened, what only one can be held of (the same number), a thing of its own. Below them the kinds of place: first slot, how many\ncontent\thash\tbucket\tstack\taction\tone\tthing\n" + '\n'.join(out) + '\n')
    print(N, 'items', dict(c))
if __name__ == '__main__': main()
