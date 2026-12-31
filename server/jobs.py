# SPDX-License-Identifier: GPL-2.0-or-later
"""Bounties and quests of the Crucible's people in the Tower. What one carries lies in account.json, slot "career", "jobs": [{"c": content, "at": [progress of each goal]}]. The table is server/data/jobs.json (tools/jobs.py).
Picked up with message 901 (buy: vendor, sale; a bounty costs nothing) or 904 (a question of the vendor's: a quest). A bounty lies in backpack slots 262 to 277, a quest in 290 to 321, progress in the item itself at +0x98 (Project Tiger)."""
import json, os, random, re, struct, time
import objects, career
ID = 0xD100000000010000; BOUNTY, QUEST = range(262, 278), range(290, 322); FILE = os.path.join(objects.HERE, "data", "jobs.json"); CRUCIBLE = 790; NONE = dict(items={}, sales={}, quests={}, turn={})
def read():
    """jobs.json; with D1_ESTATE jobs-more.json too."""
    with open(FILE, encoding="utf-8") as f: b = json.load(f)
    if objects.ESTATE and os.path.exists(MORE):      # the other vendors' bounties and quests, a table beside the first one, which stays as it is
        with open(MORE, encoding="utf-8") as f: m = json.load(f)
        for k in ("items", "sales", "quests", "turn", "gone"): b[k] = {**m.get(k, {}), **b.get(k, {})}
    return b
MORE = os.path.join(objects.HERE, "data", "jobs-more.json")
def book():
    try: return objects.once(FILE, read)
    except (OSError, ValueError): return NONE
def item(c): return book()["items"].get(str(c))
QUESTS = os.environ.get("D1_QUESTS", "book")      # "book": the vendors' questions as the game's own files have them (tools/vendorbook.py): what a step gives, what one may choose, which value it has, and "speak to" steps that begin at 0. "all": the quests of all the other people too. "old": as until 28 Dec 2026
def ends(): return book().get("ends", {}) if QUESTS != "old" else {}
def asked(c):
    """The goals of a step that a vendor's question ends, not a deed. The real servers began them at 0 and only the talk itself ended them: Ad Astra (lovingly, Jim), db/quest_vendor_actions.go."""
    b = book(); r = b.get("asked")
    if r is None:
        r = {}
        for s, g, _ in b.get("ends", {}).values(): g >= 0 and r.setdefault(s, set()).add(g)
        if b is not NONE: b["asked"] = r
    return r.get(c, ()) if QUESTS != "old" else ()
def elsewhere(i): return i.get("far") and not re.search(r"\bCrucible\b|" + MODES, i["text"])      # a quest of somebody else's: what is done in a match does nothing for it unless its card says so
def held(player):
    """What is carried. A step that only says to go and see somebody is done from the start: those picked up before 27 Dec 2026 stood at 0 for ever, nothing could move them."""
    if not player.slots: return []
    l = career.of(player).setdefault("jobs", [])
    for j in l:
        if talk(j["c"]) and not all(j["at"]): j["at"] = [n for _, n in item(j["c"])["need"]]
        elif asked(j["c"]) and done(j) and not j.get("told"): j["at"] = [0 if g in asked(j["c"]) else n for g, n in enumerate(j["at"])]      # from before 28 Dec 2026, when we had it done from the start: the vendor asks only while his goal stands at 0, and one that was really over would not be carried any more
    return l
CROSSED = r"(Speak|Return|Go back|Visit)\b"
def talk(c):
    """ours: what the game's servers counted there is not known"""
    i = item(c)
    if not i or asked(c) or len(i["need"]) != 1: return False
    if not objects.ESTATE: return bool(re.match(CROSSED, i["text"]))
    return int(c) not in waits() and bool(re.match(r"(Speak|Return|Go back|Visit|Talk to|Accept the|Requisition a|Check on the status|Tell Tyra|Take the (Echoes|schematic)|The Speaker would like|Find the New Iron Banner)\b", i["text"]) or i["name"].startswith("Talk to "))
def seen(player, j):
    """How far it is, with what the match going on has added so far. That part is only shown, never written down: count() does that once, at the end."""
    v = getattr(player, "live", None); return v["at"].get(j["c"], j["at"]) if v and time.time() < v["until"] else j["at"]
def places(player):
    """[(backpack slot, content, id, progress)] of what is carried."""
    l = held(player); used = {j["s"] for j in l if j.get("s")}; r = []
    for j in l:      # each keeps its slot: one that moves up is announced as new by the game
        i = item(j["c"]); room = {4: BOUNTY, 12: QUEST}.get(i["kind"], ()) if i else ()
        if room and j.get("s") not in room: j["s"] = next((k for k in room if k not in used), None); used.add(j["s"])
        if room and j["s"]: r.append((j["s"], j["c"], 0xD100000000010000 + j["c"], seen(player, j)))
    import orders; r = r + orders.places(player) + __import__("factions").places(player); return r + __import__("engrams").places(player, orders.HELD)      # and what is ordered from the Gunsmith; the engrams last, for they lie where nothing else does
def waits(): return {} if not objects.ESTATE else objects.once(os.path.join(objects.HERE, "data", "events.tsv"), read_waits)
def read_waits():
    """{step of a quest: {goal: (what, of what)}}: what moves it outside the Crucible (tools/questevents.py)."""
    r = {}
    try:
        with open(os.path.join(objects.HERE, "data", "events.tsv"), encoding="utf-8") as f:
            for a in (l.rstrip("\n").split("\t") for l in f):
                if a[0].isdigit(): r.setdefault(int(a[0]), {})[int(a[1])] = (a[2], a[3])
    except OSError: pass
    return r
# whose reputation a card names -> the track of it: Vanguard, Eris Morn, Gunsmith, House of Judgment, Queen's Wrath, Iron Banner, Cryptarch
REPUTATION = {796: 133, 2619: 130, 4382: 193, 3627: 191, 3626: 192, 789: 131, 788: 129}
def reward(player, t, r, picked=None):
    """What stands on the card of a bounty or of a finished step. -> (Crucible reputation, [what was given])"""
    k = career.of(player); career.learn(player, sum(n for c, n in t["gives"] if c == 792))
    if not objects.ESTATE: s = k.setdefault("standing", {}); s["133"] = s.get("133", 0) + sum(n for c, n in t["gives"] if c == 796); more = []
    else: more = [objects.called(h) for c, n in t["gives"] if c in REPUTATION for h in career.esteem(player, REPUTATION[c], n, r)]
    fame = sum(n for c, n in t["gives"] if c == CRUCIBLE); before = career.rank(k["fame"]); k["fame"] += fame; got = [objects.called(h) for h in __import__("factions").along(player, fame, r)]
    for _ in range(career.rank(k["fame"]) - before): c = career.give(player, "crucible", r, source="package"); c and got.append(objects.called(c))
    return fame, more + got + career.spoils(player, t["name"], t["gives"] if picked is None else [x for x in t["gives"] if x[0] not in (*career.UPGRADE, *LABELS, picked)], r)
def onward(player, j, log=print, r=random):
    """A finished step of a quest: what stands on its card, and the next one in its place, which may be finished already (a level that is reached, something one wears)."""
    l = held(player)
    if not objects.ESTATE:
        i = item(j["c"])
        if done(j) and i["kind"] == 12 and item(i["next"]): player.tell(ID + j["c"], 11); player.tell(ID + i["next"], 4); log(f"   JOBS: next step {item(i['next'])['name']}"); l[l.index(j)] = dict(new(i["next"]), s=j.get("s"))
        return
    import queststeps
    while (i := item(j["c"])) and i["kind"] == 12 and done(j) and item(i["next"]) and not talk(j["c"]):
        queststeps.pay(player, j["c"], log=log); reward(player, i, r); player.tell(ID + j["c"], 11); player.tell(ID + i["next"], 4); log(f"   JOBS: next step {item(i['next'])['name']}"); n = dict(new(i["next"]), s=j.get("s")); l[l.index(j)] = n; j = n; ready(player, j)
def ready(player, j):
    """Goals that are reached before one begins."""
    import story
    for k, (what, of) in waits().get(j["c"], {}).items():
        if k < len(j["at"]) and what == "equip" or what == "level" and (not player.novice() or story.level(player) >= int(of)): j["at"][k] = item(j["c"])["need"][k][1]
    i = item(j["c"]); x = re.match(r"Fully upgrade the (\w+) subclass", i["text"]); y = re.search(r"Iron Banner Rank (\d)", " ".join(i["goals"]))
    if x and len(j["at"]) == 1 and (not player.novice() or any(objects.book().get(objects.kind(int(h)), {}).get("name") == x[1] and story.rank(objects.book()[objects.kind(int(h))]["track"], n) >= 28 for h, n in player.slots[player.at].get("skill", {}).items())): j["at"] = [i["need"][0][1]]
    if y and len(j["at"]) == 1 and story.rank(131, career.of(player).get("standing", {}).get("131", 0)) >= int(y[1]): j["at"] = [i["need"][0][1]]
def scrapped(player, h):
    """A gun was taken apart, for a step of the Gunsmith's quests that asks for parts of one sort of gun. How many parts one gives nobody knows: one, a legendary two. OURS."""
    g = objects.book().get(objects.kind(h), {}); n = {"rare": 1, "legendary": 2}.get(g.get("rarity"), 0)
    for j in list(held(player)):
        i = item(j["c"])
        if n and (x := re.match(r"Dismantle Rare or Legendary ([\w ]+?)s to salvage", i["text"])) and x[1] == g.get("type") and not done(j): j["at"][0] = min(i["need"][0][1], j["at"][0] + n); onward(player, j)
def event(player, what, of, log=print, r=random):
    """Something was done outside the Crucible: "activity" and its world, "level" and which. Whoever runs missions, strikes and raids calls story.done, and that comes here. -> True if a quest went on."""
    if not player.slots: return False
    with player.lock:
        hit = False
        for j in list(held(player)):
            for k, (a, b) in waits().get(j["c"], {}).items():
                if a == what and (int(b) <= int(of) if a == "level" else b == of) and k < len(j["at"]) and j["at"][k] < (n := item(j["c"])["need"][k][1]): j["at"][k] = n; hit = True; log(f"   JOBS: {item(j['c'])['name']} {j['at']}"); __import__("queststeps").pay(player, j["c"], k, log)
            done(j) or ready(player, j); onward(player, j, log, r)
        hit and player.save(); return hit
CLASS = {0: 2509, 1: 2487, 2: 2516}      # "a Titan, a Hunter, a Warlock": what the vendors ask for class goods
def flags(player):
    """What the vendors want to know: the class, and which weekly or daily bounties are done until the shelf is new (each has a flag of its own that hides it, jobs.json "gone")."""
    if not player.slots: return ()
    k = career.of(player); now = time.time(); return (CLASS.get(player.look.cls, 2509), *[int(f) for f, until in k.get("shut", {}).items() if until > now], *__import__("ranks").flags(player), *__import__("factions").flags(player))      # more than the messages hold go into the account (bap.wanted)
def reset(vendor, now=None):
    """When a vendor's shelf is next new: Xander every day, the others on Tuesday (resets.py)."""
    import resets; return resets.after(now, vendor == 7)
def done(j): i = item(j["c"]); return bool(i) and all(a >= n for a, (_, n) in zip(j["at"], i["need"]))
def new(c):
    """Freshly picked up."""
    i = item(c); return dict(c=c, at=[n if talk(c) else 0 for _, n in i["need"]])
def take(player, c):
    """Pick one up. -> what to say; ValueError with the reason if not."""
    i = item(c); l = held(player)
    if not i: raise ValueError(f"{c} is no bounty or quest known here")
    if any(j["c"] == c for j in l): raise ValueError(f"{i['name']} is carried already")
    if sum((item(j["c"]) or {}).get("kind") == i["kind"] for j in l) >= len(BOUNTY if i["kind"] == 4 else QUEST): raise ValueError("no room for more")
    l.append(new(c)); player.tell(ID + c, 8 if i["kind"] == 4 else 4); objects.ESTATE and (ready(player, l[-1]), onward(player, l[-1], lambda *a: None)); player.save(); return f"picked up {i['name']}: {i['text']}"
def shut(player, now=None):
    """The flags of the bounties handed in that are off the shelf until it is new, the latest last."""
    return [int(f) for f, until in career.of(player).get("shut", {}).items() if until > (now or time.time())] if player.slots else []
def buy(player, vendor, sale):
    c = book()["sales"].get(f"{vendor}:{sale}")
    if c is None: return None
    f = book().get("gone", {}).get(f"{vendor}:{sale}")
    if c in __import__("shelf").cards(): raise ValueError(f"{item(c)['name']} is not offered: nothing here can count it yet")
    if f in shut(player): raise ValueError(f"{item(c)['name']} was handed in already, the shelf is not new yet")      # the game may go on showing it until the next sign-in
    __import__("career").offered(player, vendor, sale); z = take(player, c); j = held(player)[-1]; j["from"] = [vendor, sale]
    if "Weekly Bounties Complete" in item(c)["goals"]: j["at"] = [min(n, sum(book()["gone"].get(k) in shut(player) for k in book()["sales"] if k.startswith("21:"))) for _, n in item(c)["need"]]      # those of this week that are done already count
    player.save(); return z
LABELS = {756, 757, 761, 762, 766, 769, 770, 774, 775, 778, 3629}      # "Legendary Weapon", "Armor Upgrade" .. on a card whose vendor lets one choose: they announce just that thing, it is not a second one
def chosen(b):
    """Message 904: which sale of the vendor's was picked as the reward, 4 bytes from the 7th on with the first bit turned, -1 for none (measured by Ad Astra)."""
    return struct.unpack_from(">I", b, 7)[0] - (1 << 31) if len(b) > 10 else -1
def unknown(x):
    """A reward no bag here holds yet: materials, marks and other things with a number. A step that ends with one ends all the same, and the account keeps what is owed ("owed" beside the jobs: [content, how many, step]), to be given once they exist: waiting for it, the whole quest came to a dead end (Shaxx, "Return to Shaxx"; review of 29 Dec 2026)."""
    return x[1] not in objects.item_table() or x[2] != 1
def prize(player, l, pick):
    """What of the rewards behind a question this one gets: [sale, content, how many, class, costs something]. None: there is nothing. ValueError: not like this, and then nothing has changed yet."""
    l = [x for x in l if x[3] in (-1, player.look.cls)]
    if not l: return None
    x = next((x for x in l if x[0] == pick), None) or (l[0] if len(l) == 1 else None)
    if not x: raise ValueError(f"which reward? {pick} is none of {[x[0] for x in l]}")
    if x[4]: raise ValueError(f"{objects.called(x[1])} costs something that is not counted here yet")
    if unknown(x):
        if len({y[1] for y in l}) > 1: raise ValueError(f"the reward {x[1]}, {x[2]} of it, cannot be kept here yet")      # there is another to choose
        return x      # visit() writes it down as owed
    have = player.all_kinds()
    if x[1] in have and any(y[1] not in have for y in l): raise ValueError(f"{objects.called(x[1])} is there already, a second one cannot be kept here: choose another")
    return x
def visit(player, e, pick=-1, r=None):
    """One of the people a step sends to is spoken to: the goal that belongs to them is done, and with the last one the step. Some give something for it, some let one choose."""
    c, g, l = e
    with player.lock:
        j = next((j for j in held(player) if j["c"] == c), None); i = item(c)
        if not j: raise ValueError(f"{(i or {}).get('name', c)} is not carried")
        at = list(j["at"]); need = [n for _, n in i["need"]]
        if g >= 0 and at[g] >= need[g] and any(a < n for a, n in zip(at, need)): raise ValueError(f"{i['name']}: was here already, {at}")
        if g >= 0: at[g] = need[g]
        over = all(a >= n for a, n in zip(at, need))
        if g < 0 and not over: raise ValueError(f"{i['name']} is not finished, {at}")
        x = prize(player, l, pick); j.update(at=at, told=1); new = ""      # the reward first, then the step's end, which writes both down in one go: whatever stops the server in between, neither is there without the other
        if x and unknown(x): career.of(player).setdefault("owed", []).append([x[1], x[2], c]); new = f", and {x[2]} of {x[1]} is owed"
        elif x and x[1] not in player.all_kinds(): new = f", and {objects.called(x[1])}, {career.grant(player, x[1], r or __import__('random'), 8, 'vendor')}"
        z = (end(player, ID + c, x and x[1]) if over else f"{i['name']} {at} of {need}") + new
        if over and item(i["next"]): player.tell(ID + c, 11); player.tell(ID + i["next"], 4)
        player.save(); return z
def answer(player, vendor, question, pick=-1):
    """A question of the vendor's: either a new quest, or the end of a step that said to come here (table "turn", until 27 Dec 2026 without an answer)."""
    q = f"{vendor}:{question}"
    if q in ends(): return visit(player, ends()[q], pick)
    if (z := __import__("ranks").answer(player, vendor, question, pick, __import__("random")) or __import__("factions").answer(player, vendor, question, pick)): return z
    c = book().get("turn", {}).get(q)
    if c is not None:
        j = next((j for j in held(player) if j["c"] == c), None); w = VISITS.get(c, {}).get(vendor) if objects.ESTATE else None
        if j and w is not None:      # one step, several people to see
            j["at"][w] = item(c)["need"][w][1]
            if not done(j): player.save(); return f"{item(c)['name']}: {item(c)['goals'][w]}, done"
        if not j: raise ValueError(f"{(item(c) or {}).get('name', c)} is not carried")
        if not done(j): raise ValueError(f"{item(c)['name']} is not finished, {j['at']}")
        return end(player, ID + c)
    c = book()["quests"].get(q); o = book().get("offers", {}).get(q) if QUESTS != "old" else None
    if c is None and o and QUESTS == "all": c = o[0]
    if c is None: return None
    i = item(c); k = finished(player)
    if o and o[2] not in (-1, player.look.cls): raise ValueError(f"{i['name']} is for another class")
    if o and any(k.get(v) != 0xFFFFFFFF for v in o[1]): raise ValueError(f"{i['name']} comes after another quest")
    if i and i.get("line") and k.get(i["line"][0]) == 0xFFFFFFFF: raise ValueError(f"{i['name']} was finished before")
    return take(player, c)
VISITS = {8234: {38: 0, 37: 1, 35: 2}}      # "Welcome to the Reef": Variks, Master Ives, Brother Vance
WALKED = 1439, 1448, 1473      # "Pretender to the Throne" to "Blighted Chalice", "Bad Blood" and "King of the Mountain" to "A New Flame", the story of Rise of Iron
def finished(player):
    """{value number: -1} of the quest lines this character has behind it. Those with the ready-made outfit have the missions of WALKED marked as done (objects.DONE), but the value of the line stayed at 0, "never begun", and by that the game's own director (nodes 26, 30, 32, 33, 44 of the page
    0x80A6004D) hides Bad Blood, the patrol of the Plaguelands, Wrath of the Machine, the Iron Temple and The Wretched Eye: "its not there" (30 Dec 2026). Who carries a step of such a line is still on it, and a character from the beginning (novice) has to walk it. What the lines open at the vendors opens with them."""
    k = {int(v): n for v, n in career.of(player).get("lines", {}).items()}
    if os.environ.get("D1_PVE") == "1" and player.slots and not player.novice():
        on = {i["line"][0] for j in held(player) if (i := item(j["c"])) and i.get("line")}; [k.setdefault(v, 0xFFFFFFFF) for v in WALKED if v not in on]
    return k
def values(player):
    """[(value number, how far)] of the quests, for messages 503 and 205: 100 for the first step, 200 for the second ..; the vendors stop offering a quest that is not at 0. A finished one is -1 (Project Tiger, docs/state/vendors.md)."""
    if not player.slots: return []
    v = finished(player)
    for j in held(player):
        i = item(j["c"])
        if i and i.get("line"): v[i["line"][0]] = i.get("key") if QUESTS != "old" and "key" in i else 100 * (i["line"][1] + 1)      # mostly 100, 200 .., but the last step of Xander's and Shaxx's lines is asked for with 400, 600 or 1300
    v.update(__import__("fieldtests").values(player)); return sorted((k, n) for k, n in v.items() if 0 < k < 2048)[:50]
def early(player):
    """What of this goes into messages 503 and 205: nothing. The game asks for those once, at sign-in, and what stands in them beats the account (objects.with_money), which follows every change: Shaxx asked for a finished quest again and again, and nobody could hand in a second one (seen 29 Dec 2026)."""
    return values(player) if QUESTS == "old" else ()

MODES = r"\b(Clash|Control|Rift|Rumble|Skirmish|Salvage|Elimination|Supremacy|Crimson Doubles)\b"
SEEN = {"Primary Kills": "0xa0ad4e14", "Special Kills": "0x097bc9f5", "Special Weapon Kills": "0x097bc9f5", "Heavy Weapon Kills": "0xe73c1b15", "Precision Kills": "0xd05b479a", "Grenade Kills": "0x2454d47c", "Super Kills": "0x7225dcf5", "Ability Kills": "0xff4cc71c",
        "Auto Rifle Kills": "0xd0945716", "Hand Cannon Kills": "0x2d48c7c1", "Pulse Rifle Kills": "0x4fc93b16", "Scout Rifle Kills": "0x10657965", "Shotgun Kills": "0x461f4620", "Sniper Rifle Kills": "0xf56f6e6e", "Fusion Rifle Kills": "0x421ef1ad", "Sidearm Kills": "0xcc4f434d",
        "Guardian Kills": "0x73a708f3", "Arc Ability Kills": "0x77679197", "Solar Ability Kills": "0xc4956342", "Void Ability Kills": "0x38c771fb", "Blink Strike Kill": "0xb0dc6519", "Shoulder Charge Kill": "0x1e4a15c7", "Scorch Kill": "0xd6e5b280", "Smoke Kill": "0x290f1f22"}
# name of a goal -> what the console's report of a kill calls it (match.py tally): the game's own table of kills (tag 0x81656529), its labels found by Project Tiger (d1-oracle incident_defs.rs); checked against 2,946 kills of ours, no contradiction. Fusion rifle, sidearm and sword: not one in our logs yet
MELEE = ("0x1389b1ca", "0x1de23d6a", "0xfb76245a")      # melee; the throwing knife and Thunderstrike have numbers of their own
ELSEWHERE, HERE = re.compile(r"\b(Fallen|Hive|Vex|Cabal|Taken|SIVA|Splicers?|[Ss]trikes?|[Pp]atrols?|[Mm]issions?|[Rr]aids?|Prison of Elders|enem(y|ies)|minions?|Dreadnaught|Plaguelands|Archon.s Forge|Court of Oryx)\b"), re.compile(r"Guardian|Crucible|any activity|opponent|PvP|match|Trials|Iron Banner|enemy (Rift|Runner|team|player)|playlist")      # what is said on the cards of the Vanguard's, the Reef's and the Iron Lords' people is not done in a match
def goal(name, text, m):
    """What one finished match adds to a goal, by its name on the card and the words above it. None: not counted here yet."""
    if objects.ESTATE and ELSEWHERE.search(text) and not HERE.search(text): return None
    n = plain(name, text, m); return rough(name, text, m) if n is None else n
SUPER = {"Arc Blade Multikill": "0x9afdf531", "Golden Gun Multikill": "0x3f134b50", "Fist of Havoc Multikill": "0x805960da", "Hammer of Sol Multikill": "0x5b090dce", "Stormtrance Multikill": "0x49bb9cd7", "Nova Bomb Multikill": "0x9a695cc1", "Radiance Multikill": "0x5568fd9d"}
SUPER.update({n: SUPER[o] for n, o in {"Arc Blade Multikills": "Arc Blade Multikill", "Golden Gun Multikills": "Golden Gun Multikill", "Fist of Havoc Multikills": "Fist of Havoc Multikill", "Hammer Multikills": "Hammer of Sol Multikill", "Stormtrance Multikills": "Stormtrance Multikill", "Nova Bomb Multikills": "Nova Bomb Multikill", "Get Radiance Multikills": "Radiance Multikill"}.items()})      # as the quests of the subclasses write it
WORD = {"Throwing Knife Precision Kill": "knife, precise", "Shadowshot Kills": "void super", "Disintegrate Kill": "void melee", "Energy Drain Kill": "void melee", "Sunstrike Kill": "solar melee", "Thunderstrike Kill": "arc melee", "Disintegrate Kills": "void melee", "Energy Drain Kills": "void melee", "Sunstrike Kills": "solar melee", "Scorch Kills": "solar melee", "Thunderstrike Kills": "arc melee", "Storm Fist Kills": "arc melee", "Blink Strike Kills": "arc melee", "Throwing Knife Kills": "0x1de23d6a", "Arc Grenade Kills": "arc grenade", "Solar Grenade Kills": "solar grenade", "Void Grenade Kills": "void grenade", "Buffed Kills": "buffed_kill", "Crossfire": "flanked_kill",
        "Kills with Teammates Alive": "all up", "Proximity Kills": "one up", "Relic Salvaged": "relic", "Probes Deployed": "probe", "Probe Disabled": "disabled", "Kills with 2+ Control Zones": "two zones", "Rift Ignited": "rift", "Runner Stopped": "runner stopped", "Runner Defense Kill": "own runner", "Kills with Active Runner": "own runner"}
def rough(name, text, m):
    """The goals plain() leaves out, most of them read as Project Tiger reads them (server/config/bounty-rules-vanilla.tsv, GPL-2.0-or-later): their own reading, not the real servers'. A fireteam is whoever is in one's team, two or more; who carries the Spark and who stands near whom nobody tells us."""
    import match
    A, won, mode = m.get("all", {}), m["won"], match.base(m["mode"]); n = lambda w: A.get(w, 0); team, group = m.get("ours", A), m.get("mates", 1) >= 2; kills = m.get("kills", 0)
    if "Trials" in text and mode != "trials" or "SIVA" in text or "Vanguard" in text: return 0
    if name in SUPER: return n("twice " + SUPER[name])
    if name in WORD: return n(WORD[name])
    if name == "Kills" and "Probe" in text: return n("own probe")
    if name == "Kills" and "both your teammates" in text: return n("all up")
    if name in ("Assisted Kill", "Assisted Kills"): return m.get("assists", 0)
    if (x := re.match(r"(Clash|Rumble|Skirmish) Kills$", name)): return kills if mode == x[1].lower() else 0
    if name == "Ability Kills" and "eammate" in text: return team.get(SEEN[name], 0)
    if name == "Precision Kills" and "eammate" in text: return team.get(SEEN[name], 0)
    if name == "Points" and "round wins (+3)" in text: return 3 * m.get("rounds", 0) + m.get("lost", 0)
    if name == "Points" and "inning rounds" in text and m.get("rounds", 0) + m.get("lost", 0): return 5 * m["rounds"] + m["lost"]
    if name in ("Points", "Points Earned"): x = re.search(r"[Ww]ins .*?are worth (\d)|worth (\d)", text); x = x and [x[0], x[1] or x[2]]; return (int(x[1]) if x else 3) if won else 1
    if name == "Weekly Bounties Complete": return 0      # end() counts these
    if name == "Daily Playlist Reward": return m.get("today", 0)
    if name == "Rounds Won": return m.get("rounds", 0)
    if name == "Matches Completed": return 5 if won and "win 1" in text else 1
    if name == "Trials of Osiris Passage": return m.get("card", 0)
    if name == "Fireteam Kill Streak": return group and x if (x := m.get("most", {}).get("kill", 0)) >= 3 else 0
    if "ireteam" in text or name.startswith("Fireteam"):
        if not group: return 0
        if name == "Top 3 Finish": return int(m.get("place", 9) <= 3 and m.get("mates", 0) >= 4)
        return {"Matches Complete": 1, "Win a Match": int(won), "Fireteam Kills": kills, "Fireteam Assisted Kills": m.get("assists", 0), "Fireteam Revives": m.get("revives", 0), "Fireteam Precision Kills": n(SEEN["Precision Kills"]), "Fireteam Grenade Kills": n(SEEN["Grenade Kills"]),
                "Fireteam Highest Score": m.get("best", 0)}.get(name)
ONE_LIFE = {"Kills in One Life": "kill", "Heavy Kills in One Life": "0xe73c1b15", "Precision Kills in One Life": "0xd05b479a"}
def plain(name, text, m):
    import match
    A, M, won, mode = m.get("all", {}), m.get("most", {}), m["won"], match.base(m["mode"]); x = re.search(MODES, text); n = lambda w: A.get(w, 0); raw = m["mode"].lower().replace(" ", "_"); is_ = lambda w: w.lower().replace(" ", "_") in (mode, raw) or (w, mode) in (("Elimination", "trials"), ("Crimson Doubles", "doubles"))
    if text.startswith("Win one game in three"): return int(won and is_(name))
    if "Trials of Osiris" in text and mode != "trials" or x and not is_(x[1]): return 0
    if name in ("Kill Credits", "Crests Denied"): return n("credit" if name[0] == "K" else "denied")      # "Count of kills that result in a seized Crest" (the game's own words for the column), and friends' crests. Clash counted here too while it stood in Supremacy's place on the director (25 to 29 Dec 2026)
    if name in ONE_LIFE and (y := re.search(r"\d+", text)): return int(M.get(ONE_LIFE[name], 0) >= int(y[0]))      # "3 .. in one life" is one thing to do: one kill was enough until 27 Dec 2026, and "Get 2 Heavy .." counted as the Vanguard's
    if re.search(r"Fireteam|eatured|Daily|weekly|Iron Banner|round|[Tt]eammate (ability|precision|assist)|both your teammates|near at least|damaged by|while an allied", text) and name != "Assists": return None
    if re.match(r"Get (\d+|a) ", text) and "uardian" not in text and "Crucible" not in text: return 0      # the Vanguard's: not in the Crucible
    if name in SEEN: return n(SEEN[name])
    if name == "Melee Kills": return sum(n(w) for w in MELEE)
    if name == "Win with 9 Primary Kills": return int(won and n(SEEN["Primary Kills"]) >= 9) if "Primary Kills" in SEEN else None
    if (y := re.search(r"(?:Top 3 finishes|[Ww]ins) are worth (\d)", text)): return int(y[1]) if (m.get("rank", 9) <= 3 if "Top 3" in text else won) else 1
    if (y := re.search(r"score of at least ([\d,]+)|at least ([\d,]+) score", text)): return int(m.get("score", 0) >= int((y[1] or y[2]).replace(",", "")) and (won or not text.startswith("Win")))
    if (y := re.search(r"at least (\d+) kills and no more than (\d+) deaths", text)): return int(m.get("kills", 0) >= int(y[1]) and m.get("deaths", 0) <= int(y[2]))
    if name == "Highest Score": return int(m.get("rank") == 1)
    if name.startswith("Top 3"): team = "your team" in text; return int(m.get("place" if team else "rank", 9) <= 3 and ("minimum 4" not in text or m.get("mates" if team else "players", 0) >= 4))
    if name in ("Matches Complete", "Trials Matches Complete"): return 1
    if name in ("Wins", "Win a Match") or re.match(r"Win a \w+ Match$", name): return int(won)
    if name == "Kills": return M.get("kill", 0) if "single life" in text else m.get("kills", 0)
    return {"Strike First": n("first"), "Payback Kills": n("revenge"), "Kills While Leading": n("ahead"), "Advantage Kills": n("two zones"), "Multikill": n("pvp_kill_multi_3"), "Assists": m.get("assists", 0), "Assisted Kills": m.get("assists", 0),
            "Revives": m.get("revives", 0), "Zones Captured": n("zone"), "Captures": n("zone"), "Capture Zone B First": n("b first"), "B-Line": n("b first")}.get(name)
def count(player, m, log=print):
    """A match is over: what is carried goes on. A finished step of a quest gives the next one at once."""
    __import__("fieldtests").match(player, m, log)
    for j in list(held(player)):
        i = item(j["c"])
        if not i or done(j) or elsewhere(i): continue
        once = "single life" in i["text"] or "single match" in i["text"] or "one life" in i["text"]; dark = []      # the best of a match counts, matches do not add up
        for k, ((_, need), name) in enumerate(zip(i["need"], i["goals"])):
            if k in asked(j["c"]): continue
            g = goal(name, i["text"], m)
            if g is None: dark.append(name or "a goal without a name"); continue
            j["at"][k] = min(need, max(j["at"][k], g) if once else j["at"][k] + g)
        log(f"   JOBS: {i['name']} {j['at']} of {[n for _, n in i['need']]}{', done' if done(j) else ''}{', not counted yet: ' + ', '.join(dark) if dark else ''}")
        onward(player, j, log)
LIVE = {*SEEN, "Melee Kills", "Heavy Kills in One Life", "Precision Kills in One Life", "Kills", "Kills in One Life", "Strike First", "Payback Kills", "Kills While Leading", "Advantage Kills", "Multikill", "Assists", "Assisted Kills", "Revives", "Zones Captured", "Captures", "Capture Zone B First", "B-Line", *SUPER, *(set(WORD) - {"Relic Salvaged"}), "Relic Salvaged", "Assisted Kill", "Clash Kills", "Rumble Kills", "Skirmish Kills", "Fireteam Kills", "Fireteam Assisted Kills", "Fireteam Revives", "Fireteam Precision Kills", "Fireteam Grenade Kills"}
LIVE |= {"Kill Credits", "Crests Denied"}
def live(player, m, log=print):
    """In the middle of a match: what is carried, as it would be if it ended now, without what only the end decides (wins, places, matches). -> True if something to be seen has changed."""
    if career.counted(career.of(player), m["id"]): return False
    old = getattr(player, "live", None); at = {}
    for j in held(player):
        i = item(j["c"])
        if not i or done(j) or elsewhere(i): continue
        once = "single life" in i["text"] or "single match" in i["text"] or "one life" in i["text"]; l = list(j["at"])
        for k, ((_, need), name) in enumerate(zip(i["need"], i["goals"])):
            g = goal(name, i["text"], m) if name in LIVE and k not in asked(j["c"]) and not re.search(r"worth \d|score of|Win ", i["text"]) else None
            if g: l[k] = min(need, max(l[k], g) if once else l[k] + g)
        if l != j["at"]: at[j["c"]] = l
    was = old["at"] if old and old["id"] == m["id"] and time.time() < old["until"] else {}; player.live = dict(id=m["id"], at=at, until=time.time() + 45)
    if at != was: log(f"   JOBS so far: {', '.join(item(c)['name'] + ' ' + str(l) for c, l in at.items()) or 'nothing'}")
    return at != was
# Quests nobody offers: the last step of one -> the first of the next, for characters from the beginning (Project Tiger, server/config/quest-chain.tsv). "A Titan Rises", "Nothing Left but the Fall", "Against the Hive", "Fruit of the Garden"
AFTER = {7869: 8214, 7861: 8214, 7877: 8214, 8232: 8254}
FIRST = {130: {"titan": 7863, "hunter": 7855, "warlock": 7871}, 134: 8226}      # after which mission (story.py, its flag) one begins
def begins(player, flag, log=print):
    c = FIRST.get(flag); c = c.get(player.cls()) if isinstance(c, dict) else c
    if c is not None and item(c) and not any(j["c"] == c for j in held(player)):
        try: log("   JOBS: " + take(player, c))
        except ValueError as e: log(f"   JOBS: {e}")
def end(player, i, picked=None):
    """Message 402 for something carried here: handed in if it is finished, given up if not. -> what happened, or None if it is none of ours. picked: what a vendor gave for it."""
    j = next((j for j in held(player) if 0xD100000000010000 + j["c"] == i), None)
    if not j: return None
    with player.lock:
        t = item(j["c"]); held(player).remove(j); k = career.of(player)
        if not done(j): player.save(); return f"{t['name']} given up"
        if t.get("line") and t["next"] < 0: k.setdefault("lines", {})[str(t["line"][0])] = 0xFFFFFFFF
        v, f = (j.get("from") or [0])[0], book().get("gone", {}).get("%s:%s" % tuple(j.get("from") or (0, 0)))
        if f: k["shut"] = {**{x: u for x, u in k.get("shut", {}).items() if u > time.time()}, str(f): reset(v)}      # off the shelf until it is new
        n = AFTER.get(j["c"], t["next"]); n = n.get(player.cls(), -1) if isinstance(n, dict) else n
        if not objects.ESTATE: item(t["next"]) and held(player).append(new(t["next"]))
        elif item(n) and not any(o["c"] == n for o in held(player)) and (n == t["next"] or player.novice()): held(player).append(new(n)); o = held(player)[-1]; ready(player, o); onward(player, o, lambda *a: None)
        for o in list(held(player)):      # some wait for just this
            i = item(o["c"])
            if not i or done(o): continue
            for x, name in enumerate(i["goals"]):
                if name == "Bounties Completed" and i["text"].endswith(" Vanguard bounties.") and t.get("sort") == "Vanguard Bounty" and __import__("prey").on() or name == "Weekly Bounties Complete" and v == 21 or v == 7 and i["text"].startswith("Complete a bounty given out"): o["at"][x] = min(i["need"][x][1], o["at"][x] + 1)
            if objects.ESTATE: onward(player, o, lambda *a: None)
            elif done(o) and i["kind"] == 12 and item(i["next"]): player.tell(ID + i["next"], 4); held(player)[held(player).index(o)] = dict(new(i["next"]), s=o.get("s"))
        __import__("queststeps").pay(player, j["c"]); fame, got = reward(player, t, random, picked); player.feed(sum(n for c, n in t["gives"] if c == 792) // 5, (6, 7, 8))      # a fifth of its experience to each thing one wears, all three guns too (measured, Project Tiger, xp-rules.yaml; a step of a quest gives gear none)
        k["handed"] = k.get("handed", 0) + 1; player.save(); return f"{t['name']} handed in, {fame} reputation, given: {', '.join(got) or 'nothing'}"
