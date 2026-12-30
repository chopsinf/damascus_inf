# SPDX-License-Identifier: GPL-2.0-or-later
"""ranks.py: a new rank with somebody is collected from them, as the game itself has it: a flag brings up a question, one chooses a package (with factions, Vanguard: anything, armour, chroma or weapons), and one thing out of its own list is handed over (data/ranks.tsv, tools/rankdata.py). D1_SOCIAL=1; without it a rank puts something into the bag at once, as before.
How many things a package held was the real server's affair and is not in the game: one, as our packages always gave. The Crucible's ranks go on as before (career.finish)."""
import os, objects
def on(): return os.environ.get("D1_SOCIAL") == "1" and objects.ESTATE
def table(): return objects.once(os.path.join(objects.HERE, "data", "ranks.tsv"), read) if on() else ({}, {})
def read():
    """({track: flag}, {(vendor, question): (track, {sale: list})})"""
    flag, ask = {}, {}
    try:
        with open(os.path.join(objects.HERE, "data", "ranks.tsv"), encoding="utf-8") as f:
            for t, g, v, q, s, _, l in (map(int, x.split("\t")) for x in f if x[:1].isdigit()):
                if t != 134: flag[t] = g; ask.setdefault((v, q), (t, {}))[1][s] = l
    except OSError: pass
    return flag, ask
def owed(player): import career; return career.of(player).setdefault("ranks", {})
def reached(player, track):
    """A new rank. True: it waits at the vendor. False: this one has no such question."""
    if track not in table()[0]: return False
    o = owed(player); o[str(track)] = o.get(str(track), 0) + 1; return True
def flags(player):
    if not on(): return ()
    o = owed(player); return tuple(g for t, g in table()[0].items() if o.get(str(t), 0) > 0)
def answer(player, vendor, question, pick, r):
    """None: no such question. ValueError: not like this, and nothing has changed."""
    import career
    if (x := table()[1].get((vendor, question))) is None: return None
    with player.lock:
        t, l = str(x[0]), x[1]; o = owed(player)
        if o.get(t, 0) < 1: raise ValueError("no new rank here")
        if pick not in l and len(l) > 1: raise ValueError(f"which package? {pick} is none of {sorted(l)}")
        v = l.get(pick) or next(iter(l.values())); have = player.all_kinds()
        w = sorted({c for (a, _), (c, _, _) in career.wares().items() if a == v and objects.item_table().get(c, {}).get("place") in range(20) and career.fit(c, player.cls())})
        w = [c for c in w if c not in have] or [c for c in w if c not in objects.drips()]      # something new first; then one more gun or helmet, which has a roll of its own
        if not w: raise ValueError("everything out of this package is there already: choose another")
        c = r.choice(w); g, _ = career.grant(player, c, r, 8, "vendor"); o[t] -= 1; player.save(); return f"a package for a new rank: {objects.called(c)}, {g}"
