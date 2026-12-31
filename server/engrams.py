# SPDX-License-Identifier: GPL-2.0-or-later
"""engrams.py: engrams as things (D1_ESTATE=1, everywhere but in the Crucible). An enemy leaves one, one walks over it, it lies in the bag among the things of its kind, and the Cryptarch in the Tower or the Reef opens it in the game's own window.
What there is: engrams.tsv (tools/engramdata.py): the engrams out of the packages, their contents as Project Tiger reconstructed them (GPL-2.0-or-later). How often: engram-drops.tsv, that project's own numbers. The real ones of both stood on Bungie's servers.
The way of a drop, found by Project Tiger (d1-state/src/loot.rs, out of this very build): the server puts nothing into the world. The profile has 64 rows for it (+0x3E90 a running number, from +0x3E98 rows of 0x38 bytes); for a row in state 3 the game itself lays an engram where the enemy fell, whose kill it reported under the same key {number, who told it}. Taken up it asks with message 601, and when the row is gone from the profile the engram is gone from the ground.
By level (Destinypedia, "Engram"): below 15 white and green ones drop and the white ones open in the field; from 15 on no white ones, green ones open in the field, blue, Legendary and Exotic ones are for the Cryptarch; at 40 a green one is Weapon Parts or Armor Materials (update of January 2017; that it is one of them is Project Tiger's estimate).
What was left lying: back in orbit the blue, Legendary and Exotic ones come to the Postmaster; whoever leaves in another way has lost them (Bungie's help page, "Destiny 1 known issues"). So the rows are nowhere written down."""
import os, random, struct, threading, time
import objects
CRYPTARCHS, TRACK = (17, 37, 121), 129; GROUND, ROWS, WIDE, MANY = 0x3E90, 0x3E98, 0x38, 64; LYING = 3
REP = dict(encoded=5, encrypted=30, decoherent=50, legendary=75, exotic=250)      # Cryptarch's reputation for each. 30 and 50: recordings of the real servers (May to July 2026, on the PS3 servers, whose version stands at July 2016, build 51539; Ad Astra; lovingly, Jim). 5, 75 and 250 have no measured source: Project Tiger, reputation-rules.yaml, cryptarch_decode, marked "notes" there
SOURCE = dict(exotic="exotic"); PARTS, MATERIALS = 1604, 4553; ORDER = ("minor", "elite", "major", "ultra")
def on(): return objects.ESTATE and bool(table()[0])
def table():
    """({engram: (place, rarity, what a vendor sells it as)}, {(place, rarity): the one that drops}, {(place, rarity, class or "-"): [what can be in it]}, {sold: carried})"""
    try: return objects.once(os.path.join(objects.HERE, "data", "engrams.tsv"), read)
    except (OSError, ValueError, IndexError): return {}, {}, {}, {}
def read():
    e, d, p = {}, {}, {}
    with open(os.path.join(objects.HERE, "data", "engrams.tsv"), encoding="utf-8") as f:
        for r in (l.rstrip("\n").split("\t") for l in f):
            if r[0] == "engram": e[int(r[1])] = int(r[2]), r[3], int(r[4])
            elif r[0] == "drop": d[int(r[2]), r[3]] = int(r[1])
            elif r[0] == "pool": p[int(r[1]), r[2], r[3]] = [int(x) for x in r[4].split(",")]
    return e, d, p, {s: c for c, (_, _, s) in e.items() if s}
def rates():
    try: return objects.once(os.path.join(objects.HERE, "data", "engram-drops.tsv"), lambda: read_rates("engram-drops.tsv"))
    except (OSError, ValueError, IndexError): return {}
def read_rates(f):
    o = {}
    with open(os.path.join(objects.HERE, "data", f), encoding="utf-8") as h:
        for r in (l.rstrip("\n").split("\t") for l in h):
            if len(r) == 3 and r[0][:1] != "#": o.setdefault(r[0], {})[r[1]] = float(r[2])
    return o
def ranks():
    def make():
        with open(os.path.join(objects.HERE, "data", "killranks.tsv"), encoding="utf-8") as h: return {int(r[0], 16): r[1] for r in (l.rstrip("\n").split("\t") for l in h) if r[0][:2] == "0x"}
    try: return objects.once(os.path.join(objects.HERE, "data", "killranks.tsv"), make)
    except (OSError, ValueError, IndexError): return {}
def hashes(rows):
    """What the game calls its events: a report carries only their rows in its own table (data/incidents.tsv), the tables of ranks and kinds go by the name. Until 31 Dec 2026 the rows went on as they were, and no enemy ever counted as more than a common one."""
    def make():
        with open(os.path.join(objects.HERE, "data", "incidents.tsv"), encoding="utf-8") as h: return {int(r[0]): int(r[1], 16) for r in (l.split("\t") for l in h) if r[0].isdigit()}
    t = objects.once(os.path.join(objects.HERE, "data", "incidents.tsv"), make); return tuple(t[x] for x in rows if x in t)
def rank(events):
    """The rank of who fell, by the events that came with the kill: the highest one named."""
    return max((ranks()[x] for x in events if x in ranks()), key=ORDER.index, default="minor")
def level(player): import story; return story.level(player) if player.novice() else 40
def drops(lv): return ("encoded", "encrypted") if lv < 15 else ("encrypted", "decoherent", "legendary", "exotic")
def roll(player, r):
    """Which engram: any place alike, the kinds as the table weighs them, out of those that this level finds."""
    k = [x for x in drops(level(player)) if rates().get("kind", {}).get(x, 0) > 0]; return table()[1][r.randint(1, 8), r.choices(k, [rates()["kind"][x] for x in k])[0]] if k else None
# ---- in the bag
def held(player): import career; return career.of(player).setdefault("engrams", []) if player.slots else []      # [{"h": handle, "s": backpack slot}]
def lying(player, pl):
    """How many places engrams take among the things of this kind."""
    return sum(table()[0].get(objects.kind(j["h"]), (None,))[0] == pl for j in player.slots[player.at].get("career", {}).get("engrams", ())) if player.slots and objects.ESTATE else 0
def places(player, taken):
    """As jobs.places: [(backpack slot, handle, id, progress)]. taken: the slots of other such things; those of the engrams go in too, so that nothing is laid there (objects.settle)."""
    r = []
    if not player.slots or not on() or not career_has(player): return r
    for j in held(player):
        if (x := table()[0].get(objects.kind(j["h"]))) is None: continue
        first = objects.PLACES[x[0]]; free = [k for k in range(first + (not objects.ownall()), first + 10) if k not in taken]; k = j.get("s")
        if k not in free or k in objects.SEATS.values(): k = next((k for k in reversed(free) if k not in objects.SEATS.values()), None)
        if k is None: continue
        j["s"] = k; taken.add(k); r.append((k, j["h"], objects.THING + j["h"], []))
    return r
def career_has(player): return bool(player.slots[player.at].get("career", {}).get("engrams"))
def handles(player):
    """Every engram anywhere on this character."""
    return [j["h"] for j in player.slots[player.at].get("career", {}).get("engrams", ())] + [h for h in player.post() if objects.kind(h) in table()[0]] if player.slots and objects.ESTATE else []
def new(player, c):
    used = {int(x) for z in player.slots for x in (*(j["h"] for j in (z.get("career") or {}).get("engrams", ())), *z.get("post", []))}
    if c not in used: return c
    while (h := player.another(c)) in used: pass
    return h
def full(player, pl): return sum(objects.item_table().get(objects.kind(x), {}).get("place") == pl for x in objects.EXTRA) + __import__("orders").lying(player, pl) >= objects.most(pl)
def put(player, c, why=3, post=True):
    """One of this sort into the bag, or to the Postmaster if there is no place among its kind. -> (where, its handle); ValueError if there is none anywhere, and then nothing has changed."""
    pl = table()[0][c][0]; h = new(player, c)
    if not full(player, pl): held(player).append(dict(h=h)); w = "in the bag"
    elif post: w = player.mail(h)
    else: raise ValueError("no room for an engram of this kind" + (", nor at the Postmaster" if post else ""))
    player.tell(objects.THING + h, why); return w, h
def hand(player, what, r, why=3):
    """What a reward calls an engram: a rarity ("legendary": any of its eight kinds) or the very one. A white, green or blue one below its level as if it had been picked up. -> what to say; ValueError if there is no room."""
    c = what if isinstance(what, int) else table()[1][r.randint(1, 8), what]
    if (z := field(player, c, r)) is not None: return z
    return f"{table()[0][c][1]} engram, {put(player, c, why)[0]}"
def field(player, c, r):
    """What opens at once when it is picked up. None: it stays an engram."""
    import career
    pl, rare, _ = table()[0][c]; lv = level(player)
    if rare == "encrypted" and lv >= 40: x = PARTS if pl > 5 else MATERIALS; n = career.add(player, x, 1); player.tell(x, 3); return f"a green engram, at this level one of {objects.called(x)}" + ("" if n else ", and there are as many as there can be")
    if rare == "encoded" or rare == "encrypted" and lv >= 15: w, h = opened(player, c, r, 3); return f"an {rare} engram, opened in the field: {objects.called(h)}, {w}"
def opened(player, c, r, why):
    import career
    pl, rare, _ = table()[0][c]; p = table()[2]; l = p.get((pl, rare, "-")) or p.get((pl, rare, player.cls())) or []; l = [x for x in l if x in objects.item_table()]
    if not l: raise ValueError(f"nothing is known of what an engram {objects.kind(c)} holds")
    return career.grant(player, r.choice(l), r, why, SOURCE.get(rare, "package"))
def out(player, h):
    """Off the character. ValueError if it is not in the bag."""
    j = next((j for j in held(player) if j["h"] == h), None)
    if j is None: raise ValueError("no such engram in the bag")
    held(player).remove(j); return j
def decode(player, h, r):
    """The Cryptarch opens it. -> what to say"""
    import career
    c = objects.kind(h); j = out(player, h)
    try: w, i = opened(player, c, r, 8)
    except ValueError: held(player).append(j); raise
    more = career.esteem(player, TRACK, REP[table()[0][c][1]], r); player.save(); return f"{table()[0][c][1]} engram opened: {objects.called(i)}, {objects.light_of(i)} Light, {w}" + (f"; from the Cryptarch: {', '.join(objects.called(x) for x in more)}" if more else "")
def sale(player, vendor, n, r=random):
    """Message 901 at a Cryptarch: an engram opened (its only price is that engram), or one bought. None: neither. ValueError: not like this, and nothing has changed."""
    if vendor not in CRYPTARCHS or not on(): return None
    import career
    if (x := career.wares().get((vendor, n))) is None: return None
    c, _, price = x; t = table()
    if len(price) == 1 and (e := next(iter(price))) in t[0]:
        h = next((j["h"] for j in held(player) if objects.kind(j["h"]) == e), None)
        if h is None: raise ValueError("there is no such engram in the bag")
        return decode(player, h, r)
    e = t[3].get(c, c)
    if e not in t[0]: return None
    if full(player, t[0][e][0]): raise ValueError("no room for an engram among the things of its kind")
    career.pay(player, price); w, _ = put(player, e, 8, False); player.save(); return f"a {t[0][e][1]} engram, {w}"
def given(player, i, r=random):
    """Message 903, an engram handed to a Cryptarch. None: no engram."""
    h = objects.handle(i, None); return decode(player, h, r) if h is not None and objects.kind(h) in table()[0] and any(j["h"] == h for j in held(player)) else None
def drop(player, i):
    """Message 402: thrown away. None: no engram of ours."""
    if not objects.ESTATE: return None      # held() would write an empty list into the account
    h = objects.handle(i, None)
    if h is None or not any(j["h"] == h for j in held(player) if player.slots): return None
    out(player, h); player.save(); return f"engram {objects.kind(h)} thrown away"
def collect(player, h):
    """Message 405, from the Postmaster into the bag. None: no engram."""
    if objects.kind(h) not in table()[0]: return None
    if full(player, table()[0][objects.kind(h)][0]): raise ValueError("no room for an engram among the things of its kind")
    player.post().remove(h); held(player).append(dict(h=h)); player.save(); return "an engram is collected from the Postmaster"
# ---- on the ground
def ground(player): return player.__dict__.setdefault("ground", dict(n=0, rows={}, when=[]))      # only as long as the game is connected: n the running number, rows {place in the table: (engram, number of the kill, who told it, n when it came)}
def same(who):
    """An identity as our own game has it: over the line its middle is that of this copy (near.outward)."""
    import near; return who & ~(0xFFFF << 32) if who >> 32 & 0xFFFF == near.OFF else who
def fall(player, nonce, who, r, now=None):
    """An enemy of ours left one. -> what, or None: enough of them lately"""
    if not player.slots or not on(): return None
    now = now or time.time(); g = ground(player); g["when"] = [x for x in g["when"] if now - x < 600]; most = rates().get("most", {}).get("10", 0)
    if len(g["when"]) >= most or any(x[1:3] == (nonce, who) for x in g["rows"].values()) or (c := roll(player, r)) is None: return None
    g["when"].append(now); g["n"] += 1; k = next((k for k in range(MANY) if k not in g["rows"]), None)
    if k is None: k = min(g["rows"], key=lambda k: g["rows"][k][3])      # the oldest makes room, as the game itself does it
    g["rows"][k] = c, nonce, who, g["n"]; return c
def on_ground(player, p):
    """The rows into the profile. Nothing has ever fallen: the profile as it is."""
    g = player.__dict__.get("ground")
    if not g or not g["n"]: return p
    import schema
    m, absent, _ = schema.decode(0x80801714, p); struct.pack_into("<i", m, GROUND, g["n"])
    for k in range(MANY):
        at = ROWS + WIDE * k; m[at:at + WIDE] = bytes(WIDE); x = g["rows"].get(k)
        if x: struct.pack_into("<HxxiB7xI4xQI", m, at, x[0], 1, LYING, x[1], x[2], x[3])
        else: struct.pack_into("<H", m, at, 0xFFFF)
    return schema.encode(0x80801714, m, {a for a in absent if not GROUND <= a < ROWS + WIDE * MANY})
def taken(player, b, r=random):
    """Message 601. -> (the answer, what to say): 0 it is ours, 1 it stays where it is"""
    import schema
    m = schema.decode(0x80801757, b)[0]; nonce, who, age = struct.unpack_from("<I4xQI", m, 8)
    def answer(n): o = bytearray(32); o[0] = n; o[8:32] = m[8:32]; return schema.encode(0x808017AB, o, set())
    with player.lock:
        g = player.__dict__.get("ground") or dict(rows={}); k = next((k for k, x in g["rows"].items() if x[1] == nonce and same(x[2]) == same(who) and x[3] == age), None)
        if k is None: return answer(1), "no such engram on the ground"
        c = g["rows"][k][0]
        try: z = field(player, c, r) or f"{table()[0][c][1]} engram, {put(player, c, 3, False)[0]}"
        except ValueError as e: return answer(1), f"it stays there: {e}"
        del g["rows"][k]; g["n"] += 1; player.save(); return answer(0), z
def home(player, log=print):
    """Back in orbit: what was left lying. -> True if the profile is another"""
    g = player.__dict__.get("ground")
    if not g or not g["rows"]: return False
    with player.lock:
        for c, *_ in sorted(g["rows"].values(), key=lambda x: x[3]):
            if table()[0][c][1] not in ("decoherent", "legendary", "exotic"): continue
            h = new(player, c); w = player.mail(h); player.tell(objects.THING + h, 3); log(f"   ENGRAM: {table()[0][c][1]}, left lying, is {w}")
        g["rows"].clear(); g["n"] += 1; player.save(); return True
# ---- whoever runs the activity: who gets one
COUNT, TOLD = [0], set()
def heard(place, host, events, b, r=random):
    """A kill of an enemy. Only for the console whose player did it: the engram lies where this very console saw the enemy fall, under the key it gave the kill."""
    import schema
    if (x := schema.kill(b)) is None or (o := schema.origin(b)) is None or x[0] is None or not on(): return
    me = bytes(host.join[0x28:0x30]); chance = rates().get("kill", {}).get(rank(events), 0)
    if x[0] not in (me, me[::-1]) or not chance or r.random() >= chance: return
    tell(place, host, "fell", nonce=o[0], by=o[1]); return rank(events)
def tell(place, host, what, **more):
    import base64, json, mission, near
    COUNT[0] += 1; q = base64.urlsafe_b64encode(json.dumps(dict(what=what, act=getattr(place, "index", 0) or 8, id=f"{near.ME}-{place.start:.0f}-e{COUNT[0]}", who=[host.join[0x20:0x28][::-1].hex()], **more)).encode()).decode()
    threading.Thread(target=lambda: (mission.hear(q, place.log), list(near.others(f"mission?{q}"))), daemon=True).start()
def fell(t, m, i, log, r=random):
    """t: one's own game. Once for each number."""
    try: n, by = int(m["nonce"]) & 0xFFFFFFFF, int(m["by"]) & (1 << 64) - 1
    except (KeyError, TypeError, ValueError, OverflowError): return
    if i in TOLD: return
    TOLD.add(i)
    with t.player.lock: c = fall(t.player, n, by, r)
    if c is not None: t.waiting = True; log(f"   ENGRAM: {table()[0][c][1]}, place {table()[0][c][0]}, lies where an enemy fell")      # sent with the next change, at most one in 1.2 s (bap.watch)
def found(player, what, r, log=print):
    """A chest, a goal, a public event: maybe one, straight to its owner. -> what to say or None"""
    if not player.slots or not on() or r.random() >= rates().get("find", {}).get(what, 0) or (c := roll(player, r)) is None: return None
    try: z = hand(player, c, r)
    except ValueError as e: z = f"lost: {e}"
    log(f"   ENGRAM: from a {what}: {z}"); return z
