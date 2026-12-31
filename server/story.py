# SPDX-License-Identifier: GPL-2.0-or-later
"""A character that starts from the beginning, beside today's ready-made ones (offered on the page of a new character only with D1_BEGINNING=1, while the missions are being built): the twelve things the game gives its class, level 1, no money, one mission. Every mission done opens the next in the Director.
In its slot of account.json: novice 1, grown (experience on the character's own track), skill {subclass: experience}, done [flags]. Data: newborn.json, missions.tsv (tools/newborn.py).
What opens what is the order of the game's own questlines, and stands in newborn.json like all other tables here: nothing of the game's is in this file. Without that file such a character is not offered, and one that is there already waits at level 1. That a flag of its own shows a mission as the next one, and that the server has to take it back, is Project Tiger's finding
(docs/state/progression.md, "Story completion flag effects"; server/config/story-chain.tsv for the missions beside the way; GPL-2.0-or-later)."""
import os, json, bisect
import objects
ON = lambda: os.environ.get("D1_BEGINNING") == "1"
BARE = lambda: os.environ.get("D1_BAREHANDS") != "0"      # somebody new has no gun before the first mission hands him one, as in the live game (Ad Astra's recordings of 28 May and 30 July 2026: three new characters, nothing in slots 93 to 122 of the backpack until the Khvostov is picked up). 0: three plain ones from the first moment, as until 30 Dec 2026
LOCKS = (606, 608, 609, 610, 613, 614, 615, 616, 1182)      # the places on the character page that are shut on somebody new; here they are open: nothing would open them yet
def unlocked(player):
    """Which of LOCKS are open. Who began without a gun gets each gun place with the first gun for it, as on the real servers: 615 came in the same message as the Khvostov, 614 and 616 did not (Ad Astra, 28 May 2026, 07:04:03)."""
    if not (BARE() and player.slots and player.slots[player.at].get("bare")): return LOCKS
    t = objects.item_table(); have = {t.get(objects.kind(c), {}).get("place") for c in (*player.gear.values(), *player.has())}; shut = {615: 6, 616: 7, 614: 8}; return tuple(x for x in LOCKS if x not in shut or shut[x] in have)
def born():
    """newborn.json, or nothing when it is missing or damaged: whoever has a character from the beginning keeps the others then."""
    f = os.path.join(objects.HERE, "data", "newborn.json")
    try: d = objects.once(f, lambda: json.load(open(f, encoding="utf-8"))); return d if isinstance(d, dict) else {}
    except (OSError, ValueError): return {}
def part(name, make, none):
    """One table of it in the shape the code uses; `none` when it is not there or is not what it should be."""
    try: return make(born()[name])
    except (KeyError, ValueError, TypeError, AttributeError, IndexError): return none
def rows(name, make):
    f = os.path.join(objects.HERE, "data", name)
    def read(): return {int(r[0]): make(r) for r in (l.rstrip("\n").split("\t") for l in open(f, encoding="utf-8")) if r[0].isdigit()}
    read.__name__ = name
    try: return objects.once(f, read)
    except (OSError, ValueError, IndexError): return {}
def missions(): return rows("missions.tsv", lambda r: (r[1], r[2], int(r[3])))      # {activity: (world, sort, the flag that it is done)}
def places(): return rows("flags.tsv", lambda r: (int(r[2]), int(r[3])))
def steps(track): return part("steps", lambda d: [int(x) for x in d[str(track)]], [])
def chain(): return part("chain", lambda d: {int(k): tuple((int(a), int(b)) for a, b in v) for k, v in d.items()}, {})      # after which mission (its flag "done") which others are shown: (flag "this is next", their own flag "done")
def books(): return part("pages", lambda d: {int(k): (str(a), int(b)) for k, (a, b) in d.items()}, {})      # pages of the Director: what opens each, a mission that is done or a level
def pay(world):
    import queststeps
    return n if (n := queststeps.mission(world)) is not None else part("pay", lambda d: int(d.get(world, 3500)), 3500)      # experience for the first time; 3500 where nobody knows
def curve(): return part("curve", lambda l: tuple((int(a), int(b)) for a, b in l), ())      # the game's own, from the level of a thing to its Light
def shares(): return part("shares", lambda d: {int(k): int(v) for k, v in d.items()}, {})      # of 100: how much each place counts
def outfit(player):
    """Everything start() needs, read and looked at before anything is changed. -> the things of this class, or None: then it is not offered."""
    t, b, k = objects.item_table(), objects.book(), player.look
    try: l = [int(c) for c in (*born()["starters"][str(k.cls)], *born()["subclasses"][k.cls], *GUNS)]
    except (KeyError, ValueError, TypeError, AttributeError, IndexError): return None
    crest = part("flags", lambda d: [int(x) for x in d[f"{k.cls}-{k.race}"]], [])
    whole = all(c in t and "place" in t[c] for c in l) and len(curve()) > 1 and shares() and len(steps(117)) > 1 and all(steps(b[c]["track"]) for c in l if t[c]["place"] == 0 and b.get(c, {}).get("nodes")) and chain() and books() and missions() and crest and all(f in places() for f in (*crest, *(m[2] for m in missions().values() if m[2] in chain())))
    return l if whole else None
def prologue(player):
    """Is A Guardian Rises still before this character?"""
    return bool(player.slots) and bool(player.slots[player.at].get("bare")) and 130 not in gone(player)      # bare: begun without a gun. Whoever began before stays as he is
def gone(player): return set(player.slots[player.at].get("done", []))
def level(player): return rank(117, player.slots[player.at].get("grown", 0))
def rank(track, n):
    """How many steps of a track this much experience is. The character's own first step costs nothing: level 1."""
    at, l = 0, 0
    if not (s := steps(track)): return 1
    for c in s:
        at += c
        if n < at: break
        l += 1
    return l
DOORS = (2539, 2549, 3558, 3587)      # the pages that stood open to everybody until 31 Dec 2026 (bap.FLAGS)
def after(n):
    """This mission and all that come after it in the questlines."""
    c, r, l = chain(), set(), [n]
    while l: a = l.pop(); a in r or (r.add(a), l.extend(o for _, o in c.get(a, ())))
    return r
def flags(player):
    """What the Director shows as next, and which of its pages are there. Whoever has done a mission further on, perhaps with friends, keeps the way to it. A character begun before 31 Dec 2026 has no "walks" and keeps every page it had: it may have been anywhere, and a visit is written down nowhere."""
    d, l, c = gone(player), level(player), chain(); old = not player.slots[player.at].get("walks")
    return [n for a in sorted(d) for n, own in c.get(a, ()) if own not in d] + [f for f, (what, n) in books().items() if old and f in DOORS or (bool(after(n) & d) if what == "done" else l >= n)]
def crests(player):
    """The flags the game itself gives with class and race."""
    k = player.look; return [f for f in part("flags", lambda d: d.get(f"{k.cls}-{k.race}", []), []) if f != 2838 or 130 not in gone(player)]      # 2838: "the prologue is still going on"
def done(player, row, r=None, log=print, won=None):
    """A mission, a strike or a raid is finished: by the row of its activity. -> what is new, or None: not one that is written down, or was already. Whoever runs the missions calls this once at their end. won: a list that gets what there was to wear, for the page after it."""
    import career; m = missions().get(row)
    if not m or not player.slots: return None
    if not player.novice(): return again(player, row, m, r, log, won)
    with player.lock:
        x = player.slots[player.at]; first = m[2] not in x.setdefault("done", []); xp = __import__("payout").worth(row, m[0], first)
        if first: x["done"].append(m[2]); m[2] == 130 and 836 not in player.flags and player.flags.append(836)
        import payout; got = (payout.opening(player, m[0], r) if first and r else []) or []      # what recordings show; of the other missions nobody has any:
        if first and r and not got and m[0] not in payout.firsts(): got = [career.give(player, "crucible", r)]      # something to wear, by one's own level (Project Tiger, story-rewards.yaml "gear_roll")
        got += payout.paid(player, row, m[0], first, r, log) if r else []; won is not None and won.extend(x for x in got if x)
        import queststeps; steps_ = queststeps.on()
        if steps_:      # the step of the quest first, then the mission by the level that is then reached: so the recordings have it (2588 of 2500)
            import jobs, kills; first and jobs.begins(player, m[2], log); jobs.event(player, "activity", m[0], log); s = payout.lists().get(row, ("", 0)); xp = kills.cut(xp, 0, kills.exact(player), s[1]) if first and s[0] == "story" else xp
            if m[2] == 130: xp = 0      # its 500 are those of the quest step that ends with it: one recording of the real servers has them once (1210 before, 1710 after; 28 May 2016, Ad Astra)
        # Glimmer: a mission or a film gives none. In Ad Astra's recordings of the real servers (28 May, 16 June, 28 and 30 July 2016) not one of the missions that end in them changes the purse (slot 308); until 31 Dec 2026 each gave 250. For the others no recording shows an end: still a guess
        career.learn(player, xp); g = (250 if first else 125) if payout.lists().get(row, ("",))[0] in ("strike", "weekly", "nightfall", "raid", "arena") else 0; g and career.add(player, 869, g); player.save(); import jobs; first and not steps_ and jobs.begins(player, m[2], log); steps_ or jobs.event(player, "activity", m[0], log); jobs.event(player, "level", level(player), log); player.save(); log(f"   STORY: {m[0]} is done, {'for the first time' if first else 'again'}: {xp} experience, level {level(player)}; next: {[n for n, own in chain().get(m[2], ()) if own not in x['done']]}"); return m[2] if first else 0
def again(player, row, m, r, log, won):
    """The same for a character with the ready-made outfit: it has every page of the Director already, so nothing opens; what the activity gives it gets like anybody else. Which missions it has really finished stands in its career ("cleared")."""
    import career, payout, jobs
    if not objects.ESTATE or not payout.lists(): return None
    with player.lock:
        x = career.of(player).setdefault("cleared", []); first = m[2] not in x; xp = payout.worth(row, m[0], first); first and x.append(m[2])
        got = ((payout.opening(player, m[0], r) or []) if first and r else []) + (payout.paid(player, row, m[0], first, r, log) if r else [])
        won is not None and won.extend(got); career.learn(player, xp); jobs.event(player, "activity", m[0], log); player.save(); log(f"   STORY: {m[0]} is done, {'for the first time' if first else 'again'}: {xp} experience, {len(got)} things"); return m[2] if first else 0
# ---- its subclasses: one node after the other, by their own experience
def skills(player):
    """The nodes of its subclasses that are reached; in each group what was chosen, else the first there is."""
    x = player.slots[player.at]; b = objects.book()
    if not steps(117): return      # nothing to reckon with: they stay as they are
    for h in [h for h in player.has() if objects.item_table().get(objects.kind(h), {}).get("place") == 0]:
        it = b.get(objects.kind(h), {}); n = it.get("nodes") or []; l = rank(it["track"], x.setdefault("skill", {}).get(str(h), 0)) if n else 0; lv = lambda j: n[j]["steps"][0]["level"] if n[j]["steps"] else 99
        was = player.nodes.get(h, ""); on = {}
        for j in sorted(range(len(n)), key=lambda j: (was[j:j + 1] in ("", "0"), lv(j))):
            if lv(j) <= l: on.setdefault(n[j]["group"] if n[j]["group"] != objects.NOBODY else -j - 1, j)
        player.nodes[h] = "".join("1" if j in on.values() else "0" for j in range(len(n)))
def reached(player, h, j):
    n = objects.book().get(objects.kind(h), {}).get("nodes") or []
    return j >= len(n) or not n[j]["steps"] or n[j]["steps"][0]["level"] <= rank(objects.book()[objects.kind(h)]["track"], player.slots[player.at].get("skill", {}).get(str(h), 0))
def grow(player, n):
    """Experience for the character and the subclass it wears. -> what is left over at level 40."""
    x = player.slots[player.at]; top = sum(steps(117)) or 1 << 30; was = x.get("grown", 0); x["grown"] = min(top, was + n); h = player.gear.get(0)
    if h is not None: k = x.setdefault("skill", {}); had = k.get(str(h), 0); full = sum(steps(objects.book().get(objects.kind(h), {}).get("track", -1))) or 1 << 30; k[str(h)] = max(had, min(full, had + n)); objects.GROWN.update({int(k): v for k, v in x["skill"].items()}); it = objects.book().get(objects.kind(h), {}); now = k[str(h)]; any(rank(it["track"], had) < q["steps"][0]["level"] <= rank(it["track"], now) for q in it.get("nodes") or [] if q["steps"]) and player.risen(objects.THING + h)      # a new level with something to choose on it: news
    skills(player); return was + n - x["grown"]
# ---- Light
def light_at(level):
    if not (c := curve()): return 3
    for (a, x), (b, y) in zip(c, c[1:]):
        if level <= b: return round(x + (y - x) * (max(level, a) - a) / (b - a))
    return c[-1][1]
def tenths(light):
    """The level of a thing with this Light, in tenths."""
    c = curve()
    for (a, x), (b, y) in zip(c, c[1:]):
        if light <= y: return round(10 * (a + (b - a) * (max(light, x) - x) / (y - x)))
    return 600
def light(player): bare = 0 if player.novice() else 400; return sum(w * (objects.light_of(player.gear[p]) if p in player.gear else bare) for p, w in shares().items()) // 100      # a ready-made character wears the kit's own Ghost and artifact, which are not in its list
RARE = ((10, ("common", "uncommon")), (20, ("uncommon", "rare")), (40, ("rare", "rare", "rare", "rare", "legendary")))      # what is found below which level; a guess after the game's own steps (green from 3 on, blue from 20 on)
def find(player, r, only=lambda c: True):
    """Something to wear for somebody below level 40."""
    want = r.choice(next((l for n, l in RARE if level(player) < n), ("legendary",))); have = player.all_kinds(); cls = player.cls()
    l = [c for c, i in objects.book().items() if i.get("rarity") == want and i.get("shown") and i.get("slot") in ("primary", "special", "heavy", "helmet", "arms", "chest", "legs", "class item") and c not in have and only(c) and objects.offered(i, cls)]; return r.choice(l) if l else None
def worth(player, r):
    """The Light of what is found: that of one's own level, at level 40 a little more than one wears."""
    l = level(player); return light_at(l + r.randint(0, 1)) if l < 40 else max(200, min(400, light(player) + r.randint(0, 5)))
def start(player):
    """The active character begins at the beginning: everything it was handed out is gone. Nothing is touched before all that is needed is there (outfit): on 29 Dec 2026 a missing file left an empty character, and with it no list of characters."""
    mine = outfit(player)
    if not mine: raise ValueError("the tables for a character from the beginning are not made on this PC")
    x = player.slots[player.at]; [x.pop(k, None) for k in ("begin", "career", "post", "lights", "earned", "marks", "stats")]; x.pop("bare", None); BARE() and x.update(bare=1); x.update(novice=1, walks=1, grown=0, skill={}, done=[], gone=[]); objects.EXTRA[:] = []; objects.GONE.clear(); objects.WEARS[:] = []
    for d in (objects.SEEDS, objects.ROLLED, objects.LIGHTS, objects.EARNED, objects.GROWN, player.gear, player.nodes, player.loadouts): d.clear()
    objects.NOVICE[0] = True; t = objects.item_table(); player.flags = []
    for c in mine:
        if BARE() and t[c]["place"] in (6, 7, 8): continue
        h = player.new(c); player.gain(h); pl = t[c]["place"]; player.gear.setdefault(pl, h)
        if pl in objects.LIT: objects.LIGHTS[h] = light_at(1)
        if objects.grows(h): objects.EARNED[h] = 0
    skills(player); import career; k = career.of(player); k.update(coins=0, motes=0, strange=0, none=1); player.ring, player.lying = [], {}; player.save()
GUNS = (3605, 3601)      # a plain shotgun and machine gun of the same makers: the first missions hand them out, and until those can be played an empty hand hides the Crucible's playlists (25 Dec 2026)
