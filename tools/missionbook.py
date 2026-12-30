# SPDX-License-Identifier: GPL-2.0-or-later
"""missionbook.py: server/data/missions.tsv, the flag by which the game knows that a mission, strike or raid is done, and server/data/payouts.tsv, what each activity gives by the game's own word. Read from the packages, numbers only, none of the game's words.
What an activity is (class 0x80801915, tools/partysize.py finds it): +0x8C its level, +0x90 its Light, +0xA0 the flag (Project Tiger, docs/state/progression.md, GPL-2.0-or-later), +0xA2 its sort.
What it gives is the list on its page in the Director (0x80a5ffe1: a row for each activity, +0x20 the list, 24 bytes each: a text, then the things {content, how many}). How many is 0 where the game does not say it. "(Weekly Bonus Remaining: 3)" to 1 behind a thing: the first three in a week give it.
A strike out of a list says nothing itself, its list does (the row without a world of the same sort and level that stands before it): ours, the files do not name the list."""
import os, struct, sys; H = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.path.join(H, 'ui'), H]; sys.dont_write_bytecode = True
import partysize; D = os.path.join(H, '..', 'server', 'data')
PAGE, LEFT = 0x80a5ffe1, {4374: 1, 4375: 2, 4376: 3, 4377: 4, 4378: 5}      # "(Weekly Bonus Remaining: N)"
SORT = {0: 'story', 1: 'story', 4: 'strike', 5: 'strike', 6: 'nightfall', 18: 'raid', 19: 'raid', 20: 'arena', 21: 'patrol', 25: 'story', 32: 'quest', 36: 'weekly', 37: 'quest', 41: 'arena', 62: 'strike', 63: 'nightfall'}
def rows(f): return [l.rstrip('\n').split('\t') for l in open(os.path.join(D, f), encoding='utf-8') if l[:1].isdigit()]
def lists(b, n):
    """What stands on each activity's page: [[(content, how many), ..] of each line]"""
    q = lambda o: struct.unpack_from('<q', b, o)[0]; at = lambda o, c: (q(o), o + 24 + q(o + 8)) if q(o) > 0 and struct.unpack_from('<I', b, o + 16 + q(o + 8))[0] == c else (0, 0); r = []
    assert q(8) == n, (q(8), n)
    for i in range(n):
        p = 0x80 + 8 * i; p += q(p); o = []
        if q(p + 0x20):
            m, e = at(p + 0x20 + q(p + 0x20), 0x808033C9)
            for k in range(m): z, x = at(e + 24 * k + 8, 0x808033F0); o.append([struct.unpack_from('<ii', b, x + 8 * j) for j in range(z)])
        r.append(o)
    return r
def gives(l):
    """The same as [[content, how many, how often a week or 0]]"""
    o = []
    for x in l:
        for c, n in x:
            if c not in LEFT: o.append([c, n, 0])
            elif o: o[-1][2] = max(o[-1][2], LEFT[c])
    return o
def main():
    import pkg; S = pkg.Set(); d = partysize.book(S); A = rows('activities.tsv'); l = partysize.sizes(d, len(A)); page = lists(S.tag(PAGE), len(A)); done, out, head = [], [], {}
    assert all(int(A[i][1], 16) == h for i, h, *_ in l)
    for i, a in enumerate(A):
        p = partysize.ROWS + 16 * i + 8; p += struct.unpack_from('<q', d, p)[0]; level, lit = struct.unpack_from('<ii', d, p + 0x8C); flag, sort = struct.unpack_from('<HH', d, p + 0xA0); g = gives(page[i])
        if sort not in SORT: continue
        if a[4] == '-' and g: head[sort, level] = i
        mine = head.get((sort, level), i) if a[4] != '-' and all(x[0] == 792 for x in g) and SORT[sort] in ('strike', 'nightfall') and sort != 4 else i
        if flag != 0xFFFF: done.append((i, a[4], SORT[sort], flag, '-'))
        out.append((i, SORT[sort], level, lit, mine, ','.join(f'{c}:{n}:{w}' for c, n, w in g) or '-'))
    def put(name, text, r):
        f = os.path.join(D, name)
        with open(f + '.new', 'w', encoding='utf-8', newline='\n') as h: h.write('# SPDX-License-Identifier: GPL-2.0-or-later\n' + text + ''.join('\t'.join(map(str, x)) + '\n' for x in r))
        os.replace(f + '.new', f); print(name, len(r))
    put('missions.tsv', '# Missions, strikes, raids and patrols of build 56578 (tools/missionbook.py): activity, world, sort, the flag that it is done. The last column is no longer used\nrow\tworld\tsort\tdone\tnext\n', done)
    put('payouts.tsv', '# What each activity gives by its own page in the Director (tools/missionbook.py): its level and Light, the list it is played from (or itself), then content:how many (0: not said):how often a week (0: always)\nrow\tsort\tlevel\tlight\tlist\tgives\n', out)
if __name__ == '__main__': main()
