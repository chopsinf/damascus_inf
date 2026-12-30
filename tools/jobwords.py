# SPDX-License-Identifier: GPL-2.0-or-later
"""jobwords.py: server/data/jobs-base.json (numbers alone: it goes to friends) and the names and texts out of the game files of THIS PC -> server/data/jobs.json, which stays here; jobwords.py more: the same for jobs-more-base.json. Reads only. D1_GAME: another folder with the program and its packages."""
import sys, os, json; from pathlib import Path
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE / 'ui')); DATA = HERE.parent / 'server/data'
def fill(base, S=None):
    """The base's items with name, text, sort and the names of their goals."""
    import pkg, texts; u, arr = texts.u32, pkg.arr; S = S or pkg.Set(); CL = S.tag(0x80a58000); ct = S.tag(u(CL, 0x1d0)); _, f, _ = arr(ct, 8); T = texts.Texts(S, u(CL, 0x370))
    def words(c):
        d = S.tag(u(ct, f + 16 * c + 8)); o = []
        for a in range(0, len(d) - 7, 4):
            i = texts.i16(d, a)
            if 0 < i < T.n and u(d, a + 4) not in (0, 0x811c9dc5):
                try: x = T.lib(i).get(u(d, a + 4))
                except Exception: continue
                if x: o.append(' '.join(x.replace('\0', '').split()))
        return o
    goals, plain = S.tag(0x80a6000d), S.tag(0x80a5ffeb); n, g0, _ = arr(goals, 8); _, p0, _ = arr(plain, 8); number_of = {u(goals, g0 + 64 * k): k for k in range(n)}      # the goals (64 bytes each, the hash first) and beside them their names on the card (12 bytes each)
    def goal(h):
        k = number_of.get(h); i, x = (texts.i16(plain, p0 + 12 * k), u(plain, p0 + 12 * k + 4)) if k is not None else (-1, 0)
        return ' '.join((T.lib(i).get(x) or '').replace('\0', '').split()) if 0 < i < T.n else ''
    items = {}
    for c, b in base['items'].items():
        w = words(int(c)); items[c] = dict(name=w[0] if w else c, text=next((x for x in w[1:] if not x.endswith('Bounty') and x[:1] not in '"\u201c' and len(x) > 10), ''), sort=w[1] if len(w) > 1 else '', goals=[goal(o) for o, _ in b['need']], **b)
    return dict(base, items=items)
if __name__ == '__main__':
    N = 'jobs-more' if sys.argv[1:] == ['more'] else 'jobs'; r = fill(json.loads((DATA / f'{N}-base.json').read_text(encoding='utf-8'))); f = DATA / f'{N}.json.new'; f.write_text(json.dumps(r, ensure_ascii=False, separators=(',', ':')), encoding='utf-8'); os.replace(f, DATA / f'{N}.json'); print(len(r['items']), 'bounties and quests')
