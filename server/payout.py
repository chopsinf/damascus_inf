# SPDX-License-Identifier: GPL-2.0-or-later
"""What a finished mission, strike, Nightfall or arena gives, for every character: the ready-made ones at level 40 as well as those from the beginning. story.done calls paid() once at the end of an activity. The Crucible has nothing to do with this (career.py).
How much stands in the game itself, on the page of the activity in the Director: payouts.tsv (tools/missionbook.py, out of the player's own packages), "how many" and "(Weekly Bonus Remaining: n)". What the page only names, the real servers knew; for that:
  experience: measured on the real servers by Project Tiger (server/config/xp-rules.yaml, GPL-2.0-or-later): newborn-base.json "pay" for a mission's first time, 500 for every other, 2500 for a strike, 3500 for a Nightfall and 2500 for a heroic mission (these two its own choice after videos), 2400 for an arena, nothing for a raid
  Vanguard reputation: 40 for a strike, 120 for a heroic one (players' records, reputation-rules.yaml); 500 for each character's first Nightfall of the week (Bungie, notes of update 2.1.0, found by Ad Astra); the Prison of Elders at level 28: 65 with Variks and 25 (measured, the same file)
  the first time: firstclear.tsv, what recordings show (tools/firstclear.py)
  a Legendary Engram: the kinds of thing it can hold are the eight Project Tiger lets it hold (story-rewards.yaml, engram-pools.json: anything legendary that some vendor of the game sells). It lies in the bag until the Cryptarch opens it (engrams.py); without the table of the engrams it comes opened. In heroic strikes once a week for each character (Bungie, notes of The Taken King, found by Ad Astra). That the Nightfall's "Unknown Rewards" are one is that project's inference
Left out, as no source says how often or how much: "Vanguard Gear", what the lists of 2014 gave (Weekly Heroic, Vanguard Marks), raids (server/career.py knows nothing of their chests) and Glimmer and materials for level 40.
Kept for each character: career "paid" {"list:thing": [week, how often]}, "cleared" [flags]. A week is resets.py's: Tuesday, 12:00 in Central Europe. What was not fetched by then is gone, as it was on the console."""
import os
import career, light, objects, resets
MARKS, ENGRAM, GEAR, REP, XP, UNKNOWN, JUDGMENT = 4381, 4380, 759, 796, (792, 793), 799, 3627      # the names on the page; not things one can hold
THING = {4381: 4548, 752: 872}      # and which thing is meant: Legendary Marks, Strange Coins
HOLD = (4548, 6465, 7454, 3646, 3647, 3123)      # what is handed out as it stands there: Marks, Skeleton Key, Treasure of Ages, two cores of Judgment, Etheric Light
VANGUARD, VARIKS = 133, 191; PLACES = (6, 7, 8, 1, 2, 3, 4, 5)
def read_list():
    f = os.path.join(objects.HERE, "data", "payouts.tsv"); o = {}
    for r in (l.rstrip("\n").split("\t") for l in open(f, encoding="utf-8")):
        if r[0].isdigit(): o[int(r[0])] = (r[1], int(r[2]), int(r[4]), [tuple(map(int, x.split(":"))) for x in r[5].split(",")] if r[5] != "-" else [])
    return o
def lists():
    """{activity: (sort, level, the list it is played from, [(content, how many, how often a week)])}"""
    try: return objects.once(os.path.join(objects.HERE, "data", "payouts.tsv"), read_list)
    except (OSError, ValueError, IndexError): return {}
def read_first(): return {r[0]: r[1:] for r in (l.rstrip("\n").split("\t") for l in open(os.path.join(objects.HERE, "data", "firstclear.tsv"), encoding="utf-8")) if len(r) in (2, 5) and r[0] != "world"}
def firsts():
    try: return objects.once(os.path.join(objects.HERE, "data", "firstclear.tsv"), read_first)
    except (OSError, ValueError): return {}
def gives(row):
    """What the page says: the activity's own line and what the list adds that it is played from."""
    if not (x := lists().get(row)): return []
    l = list(x[3]); return l + [g for g in (lists().get(x[2]) or (0, 0, 0, []))[3] if g[0] not in {c for c, _, _ in l}]
def used(player, key, week, everybody):
    """How often this week. everybody: all characters of the account together."""
    n = 0
    for s in player.slots if everybody else [player.slots[player.at]]: w, k = (s.get("career") or {}).get("paid", {}).get(key, (0, 0)); n += k if w == week else 0
    return n
def left(player, key, most, everybody, now=None):
    """Is one more there this week? Then it counts as fetched."""
    week = resets.week(now); d = career.of(player).setdefault("paid", {})
    if used(player, key, week, everybody) >= most: return False
    w, k = d.get(key, (0, 0)); d[key] = [week, k + 1 if w == week else 1]; [d.pop(x) for x in [x for x, (w, _) in d.items() if w != week]]; return True
def worth(row, world, first):
    """Experience for the character."""
    import story; sort, _, _, _ = lists().get(row, ("", 0, 0, [])); own = next((n for c, n, _ in gives(row) if c in XP and n > 1), 0)
    if sort == "raid" or story.pay(world) == 0: return 0
    if own: return own
    if sort in ("strike", "weekly"): return 2500
    if sort == "nightfall": return 3500
    if sort == "arena": return 2400
    return 2500 if any(c == MARKS for c, _, _ in gives(row)) else story.pay(world) if first else 500
def engram(player, r):
    """What is in a Legendary Engram: one of its eight kinds, then anything of it that some vendor sells and this character can use. -> its handle, or None"""
    import engrams
    if engrams.on():
        try: return engrams.put(player, engrams.table()[1][r.randint(1, 8), "legendary"])[1]
        except ValueError: return None
    t, b, have = objects.item_table(), objects.book(), player.all_kinds(); l = {}
    for c in sorted({c for c, _, _ in career.wares().values()}):
        if (p := t.get(c, {}).get("place")) in PLACES and b.get(c, {}).get("rarity") == "legendary" and not light.old(c) and c not in have and career.fit(c, player.cls()): l.setdefault(p, []).append(c)
    return career.won(player, r.choice(l[r.choice(sorted(l))]), r, "package") if l else None
def opening(player, world, r):
    """What the first time brought in the recordings. -> handles; None: no recording of this one"""
    import story; x = firsts().get(world); t = objects.item_table(); got = []
    if not x: return None
    if x[0] == "none": return []
    if x[0] not in ("roll", "one"): l = [int(x[0]), int(x[1 + player.look.cls])]
    else:
        l = []      # a gun and a piece of armour: white below level 15, green from there on
        for places in ((6, 7, 8), (1, 2, 3, 4)) if x[0] == "roll" else (r.choice(((6, 7, 8), (1, 2, 3, 4))),):      # one: which of the two is ours, two guns and one piece of armour are recorded
            k = "common" if player.novice() and story.level(player) < 15 else "uncommon"; have = player.all_kinds(); q = sorted(c for c, i in objects.book().items() if i.get("rarity") == k and i.get("shown") and t.get(c, {}).get("place") in places and c not in have and objects.offered(i, player.cls())); q and l.append(r.choice(q))
    for c in l: c in t and c not in player.all_kinds() and (h := career.won(player, c, r)) and got.append(h)
    return got
def paid(player, row, world, first, r, log=print, now=None):
    """Everything but experience. The caller has the lock and saves. -> handles of what there is to wear"""
    sort, _, at, _ = lists().get(row, ("", 0, row, [])); got, said = [], []; l = gives(row); hard = any(c in (ENGRAM, MARKS) for c, _, _ in l)
    def rep(track, n): got.extend(career.esteem(player, track, n, r)); said.append(f"{n} reputation ({track})")
    if sort not in ("weekly", "raid", "patrol", "") and not (sort == "nightfall" and any(c == 797 for c, _, _ in l)):
        for c, n, often in l:
            c = THING.get(c, c)
            if c in HOLD:
                if c == 6465: often = 1      # "one guaranteed key a week" for the account (Project Tiger, story-rewards.yaml)
                if often and not left(player, f"{at}:{c}", often, True, now): continue
                if m := career.add(player, c, max(1, n)): player.tell(c, 3); said.append(f"{m} of {c}")
            elif c == JUDGMENT and n: rep(VARIKS, n)
            elif c == UNKNOWN and sort == "nightfall" or c == ENGRAM and (sort != "strike" or left(player, f"{at}:{c}", 1, False, now)):
                if h := engram(player, r): got.append(h); said.append("a Legendary Engram")
    if sort == "strike": rep(VANGUARD, 120 if hard else 40)
    elif sort == "nightfall": rep(VANGUARD, 500 if left(player, "nightfall", 1, False, now) else 40)
    elif sort == "arena" and any(c == REP and n for c, n, _ in l): rep(VARIKS, 65); rep(VANGUARD, 25)
    said and log(f"   REWARD: {', '.join(said)}"); return got
# ---- patrols
SMALL = dict(goal=(300, 40), event=(4000, 0))      # experience and Vanguard reputation for a goal from a beacon and for a public event that was won: xp-rules.yaml (both its own choice after videos: "untiered" for the event, a recorded one paid 5500 for gold) and reputation-rules.yaml (40 for "kill" and "collect", 50 for the others by players' records; which is which the server does not say yet, so 40, as that project has it)
COUNT, TOLD = [0], set()
def tell(place, seats, what):
    """From whoever runs the patrol to the server of each player it concerns (mission.hear): every one writes down only its own."""
    import base64, json, threading, mission, near
    COUNT[0] += 1; who = [h.join[0x20:0x28][::-1].hex() for n, h in place.seats.items() if n in seats]; q = base64.urlsafe_b64encode(json.dumps(dict(what=what, act=getattr(place, "index", 0) or 8, id=f"{near.ME}-{place.start:.0f}-{COUNT[0]}", who=who)).encode()).decode()
    who and threading.Thread(target=lambda: (mission.hear(q, place.log), list(near.others(f"mission?{q}"))), daemon=True).start()
def small(t, what, i, log, world=""):
    """t: one's own game. Once for each number."""
    p = t.player
    if i in TOLD or not p.slots or not objects.ESTATE or not lists(): return
    import random; TOLD.add(i); xp, n = SMALL[what]
    with p.lock: career.learn(p, xp); n and career.esteem(p, VANGUARD, n, random.Random()); __import__("engrams").found(p, what, random.Random(), log); p.save(); world and __import__("prey").did(p, {"goal": "patrol"}.get(what, what), world, log)
    t.dress("with a patrol goal done" if what == "goal" else "with a public event won"); log(f"   REWARD: {what}: {xp} experience, {n} reputation with the Vanguard")
