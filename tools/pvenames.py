# SPDX-License-Identifier: GPL-2.0-or-later
"""What the things of a PvE area are called, and how many bodies each squad has: pvenames.py WORLD AREA [WORD ..]. Reads the game's packages as mapnames.py does.
The table of bundles has the PS4's numbers for the files; on the Xbox they lie elsewhere, so the file is found by its group (+12) and by its things having the right kinds."""
import sys, struct, os, functools; H = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.path.join(H, 'ui'), H, os.path.join(H, '..', 'server')]
import host, mapnames as m
BOOK = m.S.cls(0x8172e000 & 0 or next(t for t in [m.bundle('pvp_tomb')[0]]))      # the class of such files, from one that is known
@functools.lru_cache(None)
def books(prefix):
    """{group: [file]} in every package whose name begins so."""
    o = {}
    for i, (_, p) in m.S.best.items():
        if not p.name.startswith(prefix): continue
        for e, x in enumerate(m.S.package(i).entries):
            if x[0] != BOOK: continue
            t = 0x80000000 | (i >> 10) + 1 << 23 | (i & 0x3ff) << 13 | e
            try: o.setdefault(m.u(m.S.tag(t), 12), []).append(t)
            except Exception: pass
    return o
def area(w, z):
    """[(group, kind, number, name, file)] of every record of that area."""
    r = next(x for x in host.SLICES if x["world"] == w and int(x["slice_set"]) == z); tags = [t for c in ("global", "authoritative", "private") for t in r[c].split(",") if t != "-"]; o = []
    for b in host.BUNDLES:
        if b["bundle_tag"] not in tags or b["lookup_bubble"] not in ("-1", r["bubble"]): continue
        g = int(b["group"], 16); want = [tuple(map(int, c.split(":")[:2])) for c in b["clients"].split()]; best = (0, (), 0)
        for t in books("xboxone_").get(g, ()):
            try: n = m.names(t)
            except Exception: continue
            best = max(best, (sum(i < len(n) and n[i][0] == c for c, i in want) / len(want), n, t), key=lambda x: x[0])
        o += [(g, c, i, best[1][i][1] if i < len(best[1]) else "?", best[2], best[0]) for c, i in want]
    return o
if __name__ == "__main__":
    for g, c, i, n, t, q in area(sys.argv[1], int(sys.argv[2])):
        if len(sys.argv) < 4 or any(x in n or x == f"kind{c}" for x in sys.argv[3:]): print(f"{g:08x} {c:3} {i:4} {n} {t:08x}{'' if q == 1 else f'  ({q:.0%})'}")
