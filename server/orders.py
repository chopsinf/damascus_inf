# SPDX-License-Identifier: GPL-2.0-or-later
"""orders.py: the Gunsmith's foundry orders (D1_SOCIAL=1 with D1_ESTATE=1). One pays for a weapon on Armsday and collects it from him the Wednesday after, one of up to three versions of it.
Out of the game's own tables: what can be ordered and for how much, that an order is a thing among one's weapons, that it is the price of the finished gun (shop.tsv), and that he takes no more while track 125 (orders placed) is not below track 127 (orders allowed). His ranks raise the flags for ordering and for the second and third version (track 193, its first three steps); the game works these out itself.
From guides of the time: one order at a time for every rank with him. Wednesday: the order's own text."""
import os, time
import objects, resets
GUNSMITH, TRACK, PLACED, ALLOWED = 25, 193, 125, 127; HELD = set()      # HELD: the backpack slots that orders lie in, so that no weapon is put there (objects.settle)
def on(): return os.environ.get("D1_SOCIAL") == "1" and objects.ESTATE
def table():
    """{order: [the sales that hand over its weapon, the first version first]}: whatever he sells for exactly one other thing that he sells himself."""
    return objects.once(os.path.join(objects.HERE, "data", "shop.tsv"), read_orders) if on() else {}
def read_orders():
    import career; w = career.wares(); mine = {c for (v, _), (c, _, p) in w.items() if v == GUNSMITH and 869 in p}; r = {}
    for (v, n), (_, _, p) in sorted(w.items()):
        if v == GUNSMITH and len(p) == 1 and (c := next(iter(p))) in mine and p[c] == 1: r.setdefault(c, []).append(n)
    return r
def placed(player): import career; return career.of(player).setdefault("orders", []) if player.slots else []
def rank(player): import career, story; return min(5, story.rank(TRACK, career.of(player).get("standing", {}).get(str(TRACK), 0)))
def armsday(t):
    """The first Wednesday morning after t, when his shelf is new (his own rhythm in the packages: every week, on Wednesday at 9:00 of the game's clock)."""
    return resets.after(t) + 86400 if resets.after(t) - 7 * 86400 + 86400 <= t else resets.after(t) - 6 * 86400
def place(c):
    import career; return objects.item_table()[career.wares()[GUNSMITH, table()[c][0]][0]]["place"]
def slots(pl): return range(objects.PLACES[pl] + (not objects.ownall()), objects.PLACES[pl] + 10)
def lying(player, pl):
    """How many orders take a place among the weapons of this kind."""
    return (sum(place(j["c"]) == pl for j in placed(player)) if on() else 0) + __import__("engrams").lying(player, pl)      # and the engrams (engrams.py)
def places(player):
    """As jobs.places: [(backpack slot, content, id, progress)]"""
    HELD.clear(); r = []
    if not on(): return r
    for n, j in enumerate(placed(player)):
        if j["c"] not in table(): continue
        free = [k for k in slots(place(j["c"])) if k not in HELD]; k = j.get("s")
        if k not in free or k in objects.SEATS.values(): k = next((k for k in reversed(free) if k not in objects.SEATS.values()), None)
        if k is None: continue
        j["s"] = k; HELD.add(k); r.append((k, j["c"], 0xD100000000010000 + j["c"], []))
    return r
def tracks(player): return {PLACED: len(placed(player)), ALLOWED: rank(player)} if on() else {}
def sale(player, vendor, n, r):
    """Message 901 at the Gunsmith. None: neither an order nor a delivery. ValueError: not like this, and nothing has changed."""
    if not on() or vendor != GUNSMITH: return None
    import career
    if (x := career.wares().get((vendor, n))) is None: return None
    c, _, price = x; l = placed(player); now = time.time() + resets.AHEAD
    if c in table():
        if len(l) >= rank(player): raise ValueError(f"{len(l)} orders are open, with this rank there can be {rank(player)}")
        if any(j["c"] == c for j in l): raise ValueError("this one is ordered already")
        pl = place(c)
        if sum(objects.item_table().get(objects.kind(h), {}).get("place") == pl for h in objects.EXTRA) + lying(player, pl) >= objects.most(pl): raise ValueError("no room for the order among the weapons of its kind")
        career.pay(player, price); l.append(dict(c=c, t=int(now))); player.tell(0xD100000000010000 + c, 8); player.save(); return f"order {c}, arrives {time.strftime('%d.%m. %H:%M', time.localtime(armsday(now)))}"
    o = next((o for o in price if o in table()), None)
    if o is None: return None
    j = next((j for j in l if j["c"] == o), None); version = table()[o].index(n) % 3      # each version stands there twice, for two bands of level
    if j is None: raise ValueError("this was not ordered")
    if now < armsday(j["t"]): raise ValueError(f"the order arrives {time.strftime('%d.%m. %H:%M', time.localtime(armsday(j['t'])))}")
    if version and rank(player) <= version: raise ValueError(f"the version number {version + 1} needs rank {version + 1}")
    l.remove(j)
    try: w, _ = career.grant(player, c, r, 8, "vendor")
    except ValueError: l.append(j); raise
    player.save(); return f"an order delivered: {objects.called(c)}, version {version + 1}, {w}"
def drop(player, i):
    """Message 402 for an order: it is thrown away, the Glimmer is gone. None: no order."""
    j = next((j for j in placed(player) if 0xD100000000010000 + j["c"] == i), None) if on() else None
    if j: placed(player).remove(j); player.save(); return f"order {j['c']} thrown away"
