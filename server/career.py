# SPDX-License-Identifier: GPL-2.0-or-later
"""What a finished match leaves behind: the Trials card, Crucible reputation, something won. The one who hosts a match counts it and tells every player's own server (result, near.py "over"); each writes down only its own player, in account.json, slot "career".
The card: item 4867 in the mission slots, its wins and losses are the character's tracks 205 and 206, its three boons the nodes of tree 904: the game draws the rest. Nine wins fill it, three losses end it; the next match of Trials
begins a new one (rules after Project Tiger's pvp.rs TrialsPassage). Reputation is track 134, amounts Tiger's: 90, 120 for a win (75 and 100 in the older copy); every rank reached gives a package. How often something drops nobody outside Bungie knows: CHANCE is ours.
The things themselves are from the vendors' own lists (tools/rewards.py). A thing one has already is not given again, as everybody has one of each here."""
import base64, json, os, random, struct, threading, time
import light, near, objects
ID = 0xD100000000010000 + 4867
PASSAGE, SLOT, TREE, WINS, LOSSES, FAME = 4867, 133, 904, 205, 206, 134; FULL, END = 9, 3; REP, REP_WIN = 90, 30; STEPS = (1500, 2000, 2500); CHANCE = dict(won=.5, lost=.3)      # a rank: 1500, 2000, then 2500 each
PRIZES = {5: "trials", 7: "trials", 9: "adept"}      # wins on a card that give something for certain
COIN, PRICE, PURSE, EARN = 3124, 3, 9, dict(won=3, lost=1)      # Passage Coins: 3 a boon is the game's own price (table 0x80a5e27c, sets 0x289, 0x288, 0x286: logs/seq/prices.py); nine to begin with, and how many a match gives, are ours
NEW = dict(run=0, wins=0, losses=0, mercy=0, bold=0, boons="000", played=0, coins=PURSE, cards=0, flawless=0, fame=0, matches=0, won=0, xp=0, motes=10, strange=0)
XP, XP_KILL, MOTE = 2200, 70, 25000      # experience for a match and for a kill (measured in retail, Project Tiger, docs/state/progression.md; its armour's share is not needed, everything here is full); past level 40 every 25,000 are a Mote of Light (the game's own track 118). Ten Motes to begin with are ours
STANDING = (129, 130, 131, 132, 133, 135, 136, 137, 191, 192, 193)      # the other people's reputation: Cryptarch, Eris, Iron Banner, Queen, Vanguard, Dead Orbit, Future War Cult, New Monarchy, Judgment, Queen's Wrath, Gunsmith. All are in the profile from the start: if their number changes in the same push, the game announces no gain
BOX, EMBLEM = "0x52dd38d0", 5637      # the chest of the Lighthouse. Mercury's own map holds it (0x8155c062, at 134 172 11), always shut and without a flag, and opens it by itself; the console then tells incident 1247, whose name nobody knows, beside gather_material (1851). 5637 is Bastet's Dream, the emblem of the April Update (Destinypedia)
EMBLEMS, LUCK = (4429, 6160), .02      # Scarab Heart and Vigilant Disciple: each on its own, for every win on a card that is flawless already (the user, 29 Dec 2026; that they come from there: destinygamewiki)
SOLAR = 6161      # Solar Labor, the emblem of the Lighthouse in the third year
ADEPTS = (5122, 5125, 5128, 5131, 6350, 6352, 6355, 6357)      # what lay in it in the second year, April 2016 among it: the four Adept guns of The Taken King; the last four are those of the third year (the user, 29 Dec 2026)
PARIAH = (*range(5404, 5409), *range(5478, 5483), *range(5512, 5517))      # and the armour of the April Update; that one piece of it lies in the chest is ours, "Trials gear" is all the sources say
INSIDE = dict(coins=3, motes=3)      # Passage Coins and Motes of Light lay in it too (Destinypedia, Lighthouse); how many is ours
def held(player):
    """Is there a card? Flag 2815 says so to the game, which closes Vance's sale of a new one while it does (his sale 31: "not 2815"; Project Tiger, docs/state/trials-passages.md)."""
    return not objects.ESTATE or not of(player).get("none")
def weekly(player, now=None):
    """The weekly things finished since the reset on Tuesday (resets.py), by their places in the profile (objects.WEEKLY)."""
    return [] if not objects.ESTATE else [int(k) for k, until in of(player).get("weekly", {}).items() if until > (now or time.time()) and int(k) in objects.WEEKLY]
def week_done(player, place):
    import jobs; of(player).setdefault("weekly", {})[str(place)] = jobs.reset(0); player.save()
def fresh(): return dict(run=0, wins=0, losses=0, mercy=0, bold=0, boons="000", played=0, ended=0)      # an empty card; its boons are bought with coins before its first match (user, 27 Dec 2026)
def of(player):
    """The active character's record; without a character an empty one."""
    if not player.slots: return dict(NEW, **fresh())
    k = player.slots[player.at].setdefault("career", dict(NEW, **fresh()))
    if "boons" not in k: k.update(boons="111", coins=PURSE, ended=0, played=int(k["wins"] > 1 or k["losses"] > 0 or not k["mercy"] or not k["bold"]))      # a card from before the coins had all three
    for a, b in NEW.items(): k.setdefault(a, b)
    return k
def buy(player, node):
    """Message 801 on the card: a boon for three coins, only before its first match (the game's own rule, value 58)."""
    with player.lock:
        if not player.slots: raise ValueError("no character")
        k = of(player)
        if k.get("none"): raise ValueError("there is no card")
        if node not in (0, 1, 2): raise ValueError("no such boon")
        if k["boons"][node] == "1": raise ValueError("it is on the card already")
        if k["played"]: raise ValueError("the card has been played")
        if k["coins"] < PRICE: raise ValueError(f"{k['coins']} coins, it costs {PRICE}")
        k["coins"] -= PRICE; k["boons"] = k["boons"][:node] + "1" + k["boons"][node+1:]
        if node == 0: k["mercy"] = 1
        elif node == 1: k["wins"] += 1
        else: k["bold"] = 1
        player.save(); return ("Mercy", "Favor", "Boldness")[node]
def discard(player):
    """The card thrown away (Discard on it, message 402): an empty one takes its place."""
    with player.lock: k = of(player); k.update(fresh()); k.pop("none", None); player.save()
def throw(player):
    """Discard on the card itself. It is gone; Brother Vance has a new one (sale 31), so do the matches of a new week."""
    with player.lock: k = of(player); k.update(fresh(), none=1); player.save()
def flawless(k, now=None):
    """A full card without a loss, in its week: it stays, and one may go on playing it as long as one keeps winning."""
    return k["wins"] >= FULL and not k["losses"] and k.get("lit") == week(now)
def streak(player):
    """0: no card that is flawless now; otherwise one more than the matches won in a row on it since it became so. For who one meets in Trials (tools/bar.py); nothing of it is shown."""
    k = of(player); return 1 + max(0, int(k.get("run", 0))) if player.slots and held(player) and flawless(k) else 0
def renew(player, now=None, home=False):
    """An ended card makes room for an empty one by itself, so that boons can be bought before the next match: 90 s after a third loss, ten minutes after the ninth win. home: they are back in orbit, so the end screen has shown it, and a third loss makes room at once. Whoever launched Trials within the 90 s stayed in orbit without a word while the bots searched alone (30 Dec 2026). -> True if it did."""
    if not player.slots: return False
    with player.lock:
        k = of(player); full = k["wins"] >= FULL
        if full and near.doing().startswith("match"): return False      # a flawless card whose week ends on Tuesday at noon was exchanged in the middle of a match, and that match then counted on the new card (31 Dec 2026)
        if flawless(k) or not (full or k["losses"] >= END) or (now or time.time()) - k.get("ended", 0) < (600 if full else 0 if home else 90): return False
        k.update(fresh()); player.save(); return True
def rank(fame):
    n = 0
    while fame >= STEPS[min(n, 2)]: fame -= STEPS[min(n, 2)]; n += 1
    return n
def pool(kind):
    try:
        with open(os.path.join(objects.HERE, "data", "rewards.json"), encoding="utf-8") as f: return json.load(f).get(kind, [])
    except (OSError, ValueError): return []
def fit(c, cls):
    """May this class have it? A friend's copy has no catalogue (tools/make_kit.py leaves it out), so there nothing was ever won: rewards.json says it for what the gear book knows."""
    i = objects.book().get(c, {}); return c in objects.drips() or objects.offered(i, cls) or not i.get("slot") and c in objects.trees() and (pool("wear") or {}).get(str(c), [None])[0] in ("", cls)
def give(player, kind, r, only=lambda c: True, source="match"):
    """One thing of a pool that this character can wear and does not have, nor the vault, with a roll of its own. source: where it is from, that says how much Light it can have (light.py). Things of the first year only when there is nothing else: with 170 Light they are a keepsake, and in 2017 they did not drop. -> its handle (objects.kind), or None."""
    if player.novice():
        import story
        if story.level(player) < 40: return (c := story.find(player, r, only)) and won(player, c, r, source)
    cls = player.cls(); have = player.all_kinds(); l = [c for c in pool(kind) if c not in have and only(c) and fit(c, cls)]
    if not l: return None
    return won(player, r.choice([c for c in l if not light.old(c) or objects.item_table().get(c, {}).get("place") not in objects.LIT] or l), r, source)
SAY = [print]      # d1server.py puts its log here
def won(player, c, r, source="match"):
    """grant() for a prize: -> its handle, or None where there is no room anywhere."""
    try: return grant(player, c, r, source=source)[1]
    except ValueError as e: SAY[0](f"   PRIZE LOST: {objects.called(c)} ({c}) from {source}: {e}"); return None
def grant(player, c, r, why=3, source="match"):
    """One of this sort, with a roll of its own. Where: Player.hand. -> (where, its handle)"""
    sort = c; c = player.new(c); it = objects.book().get(sort, {}); objects.ROLLED.pop(c, None); objects.LIGHTS.pop(c, None); objects.EARNED.pop(c, None); player.nodes.pop(c, None); c != sort and objects.SEEDS.pop(c, None)
    if (l := it.get("slots") or (pool("wear") or {}).get(str(sort), [0, []])[1]): objects.SEEDS[c] = bytes(r.randint(0, v) if 0 < v < 255 else v if v == 255 else 0 for v in (list(l) + [0] * 8)[:8]).hex()
    if objects.item_table().get(sort, {}).get("place") in objects.LIT:
        if player.novice(): import story; objects.LIGHTS[c] = story.worth(player, r)
        else: objects.LIGHTS[c] = light.won(sort, source, player.light(), r, it.get("rarity", ""))
    if objects.grows(sort): objects.EARNED[c] = objects.MARK * random.randint(1, 4)      # as on live: nothing earned yet, and a planet of its own for the material its nodes ask for (each as likely as the others: assumed, nobody knows how the real servers chose)
    try: w = player.hand(c)
    except ValueError: [d.pop(c, None) for d in (objects.SEEDS, objects.LIGHTS, objects.EARNED)]; raise
    player.tell(objects.THING + c, why); return w, c
def gear(player, m):
    """What one wears learns from the kills of a match, by the measured rule for enemies: the whole of each to the armour, and to the gun that made it. How much gear got in the Crucible nobody has measured, Project Tiger says so too and gives none there; so this carries its rule over, and the end of the match gives gear nothing, as everywhere."""
    import stats
    did = m.get("all") or {}; player.feed(XP_KILL * m.get("kills", 0))
    for name, e in stats.GUNS.items():
        if (n := did.get(e, 0)) and (g := player.gun_of(name)): player.feed_gun(XP_KILL * n, g)
def learn(player, n):
    """Experience. Every 25,000 a Mote of Light."""
    __import__("record").earned(player, n)
    if player.novice(): import story; n = story.grow(player, n)
    k = of(player); m = (k["xp"] + n) // MOTE - k["xp"] // MOTE; k["xp"] += n; k["motes"] += m
    if m: player.tell(889, 3)
def exotic(player, r):
    """An exotic gun or piece of armour this character does not have yet."""
    have = player.all_kinds(); l = [c for c, i in objects.book().items() if i.get("rarity") == "exotic" and i.get("slot") in ("primary", "special", "heavy", "helmet", "arms", "chest", "legs") and i.get("best") and i.get("era", "")[:1] != "1" and c not in have and objects.offered(i, player.cls())]; return won(player, r.choice(l), r, "exotic") if l else None
UPGRADE = {772: (6,), 773: (6,), 768: (7,), 777: (8,), 767: (8,), 760: (1, 2, 3, 4)}      # "Primary Weapon Upgrade" .. on a quest's card: which place
def spoils(player, name, gives, r):
    """What stands on a bounty's or a quest's card besides reputation: "Legendary Weapon", "Unknown Rewards" .. The real servers filled those in; which pool belongs to which bounty is Project Tiger's bounty-reward-pools.yaml (tools/rewards.py). -> [what was given]"""
    k, got = of(player), []; note = lambda c: c and got.append(objects.called(c)); table = pool("bounty"); places = lambda c: objects.item_table().get(c, {}).get("place")
    if any(c in (766, 784, 799, 811, 812) for c, _ in gives):
        for chance, options in (table.get(name) if table else None) or [[100, [[1, "crucible"]]]]:
            if r.random() * 100 >= chance: continue
            w = r.choices(options, [x[0] for x in options])[0][1]
            if w == "strange": n = r.randint(17, 20); k["strange"] += n; player.tell(872, 3); got.append(f"{n} Strange Coins")
            else: note(exotic(player, r) if w == "exotic" else give(player, w, r, source="bounty") or give(player, "crucible", r, source="bounty"))
    for c, n in gives:
        if c in UPGRADE: note(give(player, "crucible", r, lambda x: places(x) in UPGRADE[c], "bounty"))
        elif c == 4806: k["coins"] += 3; player.tell(COIN, 3); got.append("3 Passage Coins")      # Trials Reward, Bronze, Silver, Gold: what is in them is ours
        elif c in (4807, 4808): note(give(player, "trials" if c == 4807 else "adept", r, source="trials bounty"))
        elif fit(c, player.cls()) and c not in player.all_kinds(): note(won(player, c, r, "bounty"))
    return got
# ---- money, materials and shops
OWN = {3124: "coins", 889: "motes", 872: "strange"}      # what has a place of its own in the record (from before 28 Dec 2026); everything else lies in "stuff"
FREE = {869: 25000, 873: 0, 4548: 200, 1604: 200, 870: 200, 871: 200}      # what a character with the ready-made outfit has without end: nothing here has to be saved for
SHUT = {*range(44, 63), *range(64, 100), *range(101, 120)}      # vendors that are only a look into a package
def wares(): return objects.once(os.path.join(objects.HERE, "data", "shop.tsv"), read_wares)
def read_wares():
    """{(vendor, sale): (what, how many, {for what: how many})} (tools/shop.py)"""
    try:
        with open(os.path.join(objects.HERE, "data", "shop.tsv"), encoding="utf-8") as f: return {(int(r[0]), int(r[1])): (int(r[2]), int(r[3]), {int(a): int(b) for a, b in (x.split(":") for x in r[4].split(",") if ":" in x)}) for r in (l.rstrip("\n").split("\t") for l in f) if r[0].isdigit()}
    except OSError: return {}
def amount(player, c):
    """How many of this stack one has. None: as many as one likes."""
    if c in OWN: return of(player)[OWN[c]]
    if c in (869, 873, 4548) and player.novice(): return player.money.get(str(c), 0)
    if not player.novice() and c in FREE: return None
    return of(player).get("stuff", {}).get(str(c), [0, 0])[0]
def most(c): return objects.facts()[0].get(c, (0, 999999, ""))[1]
def add(player, c, n):
    """More or less of a stack, never above what the game allows. -> how many it was, with its sign"""
    now = amount(player, c)
    if now is None: return 0
    new = max(0, min(now + n, most(c)))
    if c in OWN: of(player)[OWN[c]] = new
    elif c in (869, 873, 4548): player.money[str(c)] = new
    else:
        z = of(player).setdefault("stuff", {}); first, many = objects.facts()[1].get(objects.facts()[0].get(c, (5,))[0], (0, 20))
        if new == 0: z.pop(str(c), None)
        elif str(c) in z: z[str(c)][0] = new
        else:
            used = {k for _, k in z.values()} | {0, 1, 2, 3} | set(objects.SEATS.values()); k = next((k for k in range(first, first + many) if k not in used), None)      # the first four are the Passage Coins, Motes, Weapon Parts and Strange Coins (Player.profile)
            if k is None: return 0
            z[str(c)] = [new, k]      # keeps its slot: one that moves is announced as new
    return new - now
def stacks(player):
    """[(slot, what, how many)] for the profile."""
    k = of(player); return [(0, COIN, k["coins"]), (1, 889, k["motes"]), (2, 1604, 200 if not player.novice() else k.get("stuff", {}).get("1604", [0])[0]), (3, 872, k["strange"])] + [(at, int(c), n) for c, (n, at) in k.get("stuff", {}).items() if c != "1604"] + ([] if player.novice() else [(278, 870, 200), (279, 871, 200)])
SCRAP = {"rare": (75, 2), "legendary": (150, 4), "exotic": (250, 6)}      # Glimmer, Weapon Parts for what is taken apart: A GUESS, no recording of the real servers shows one of these
# White and green: every case in the recordings of the real servers (Ad Astra's captures of June and July 2026), (Glimmer, how many of the material), as often as it came. Never 18 or 19 Glimmer, so nothing is made up in between. Green gives a material too, white none, and a white Ghost gave nothing at all (one case).
WHITE = [(16, 0)] * 11 + [(17, 0)] * 11 + [(20, 0)] * 7; GREEN = [(17, 1), (17, 1), (20, 1), (33, 2), (34, 2), (36, 3)]
STUFF = {"primary": 1604, "special": 1604, "heavy": 1604}      # what it is made of: Weapon Parts, everything else Armor Materials (4556 here, hash 5bed86b6; the recordings are of another build and call them 4581)
def scraps(it, r):
    """What a piece gives: [(what, how many)]."""
    k, slot = it.get("rarity"), it.get("slot")
    if k in ("common", "uncommon"): g, m = r.choice(WHITE if k == "common" else GREEN) if slot != "ghost" else (0, 0); return [(869, g), (STUFF.get(slot, 4556), m)]
    return [*zip((869, STUFF.get(slot, 4556)), SCRAP[k])] if k in SCRAP else []      # the same material as the recorded green ones: armour's nodes are paid with it
def scrap(player, h):
    """Somebody from the beginning gets something for what it takes apart; the others have most of it without end (FREE), but not the Armor Materials that nodes cost: add() leaves the endless ones alone."""
    if not objects.ESTATE: return
    import jobs; jobs.scrapped(player, h)
    if player.novice() or objects.gearxp(): [add(player, c, n) for c, n in scraps(objects.book().get(objects.kind(h), {}), __import__("random")) if n]
def afford(player, costs):
    """ValueError says what is missing."""
    for c, n in costs.items():
        if (h := amount(player, c)) is not None and h < n: raise ValueError(f"it costs {n} of {objects.called(c)}, there are {h}")
def pay(player, costs):
    """All of it or nothing."""
    afford(player, costs)
    for c, n in costs.items(): add(player, c, -n)
def offered(player, vendor, n):
    """Would the game itself sell this now? ValueError with the reason if not, before anything is paid or handed out."""
    x = wares().get((vendor, n)) if objects.ESTATE else None; why = player.refuses(*x) if x else ""
    if why: raise ValueError(why)
def shop(player, vendor, n, r):
    """Message 901 for anything a vendor sells. -> what to say, None if there is no such sale; ValueError with the reason if it cannot be done. The price is the game's own."""
    if (x := wares().get((vendor, n))) is None or vendor in SHUT: return None
    c, many, costs = x; bucket, top, _ = objects.facts()[0].get(c, (0, 1, "")); it = objects.item_table().get(c)
    if it and it["place"] in range(20):
        if c not in objects.drips() and c not in __import__("fieldtests").table() and not fit(c, player.cls()): raise ValueError(f"{objects.called(c)} is nothing for this character")
        if not objects.ones(): player.spot(player.fits(c))      # otherwise Player.refuses was asked (offered): no place among its kind, no sale, and nothing is paid. It is not put anywhere else (the user, 30 Dec 2026)
        afford(player, costs)
        __import__("fieldtests").taken(player, vendor, c); pay(player, costs)
        try: w, h = grant(player, c, r, 8, "vendor")
        except ValueError: [add(player, a, b) for a, b in costs.items()]; raise
        __import__("refund").note(player, h, costs); player.save(); return f"{objects.called(c)}, {w}"
    if top > 1 or bucket in (1, 5):      # materials and things to use
        if amount(player, c) is not None and amount(player, c) >= top: raise ValueError(f"no more than {top} of {objects.called(c)}")
        pay(player, costs)
        if amount(player, c) is not None and not add(player, c, many): [add(player, a, b) for a, b in costs.items()]; raise ValueError("no room for more")
        player.tell(c, 8); player.save(); return f"{many} of {objects.called(c)}"
    return None
PACKS = {129: (103,), 130: (119,), 133: (110, 111, 112, 113), 135: (44, 45, 46, 47), 136: (48, 49, 50, 51), 137: (52, 53, 54, 55), 191: (56,), 192: (118,)}      # whose reputation -> the vendors that are only a look into their packages: Cryptarch, Eris, Vanguard, Dead Orbit, Future War Cult, New Monarchy, House of Judgment, Queen's Wrath
def esteem(player, track, n, r):
    """Reputation with somebody; for each rank a thing out of that one's own package, as the game shows it (shop.tsv). -> handles"""
    import story
    s = of(player).setdefault("standing", {}); was = s.get(str(track), 0); s[str(track)] = was + n; got = __import__("factions").along(player, n, r) if track == 133 else []
    for _ in range(story.rank(track, was + n) - story.rank(track, was)):
        if __import__("ranks").reached(player, track): continue      # it is collected from them (D1_SOCIAL)
        have = player.all_kinds(); l = sorted({c for (v, _), (c, _, _) in wares().items() if v in PACKS.get(track, ()) and c not in have and objects.item_table().get(c, {}).get("place") in range(20) and fit(c, player.cls())}); h = won(player, r.choice(l), r, "package") if l else None; h and got.append(h)
    return got
BOONS = {25: 1, 26: 0, 27: 2}      # Vance's sales: Favor, Mercy, Boldness -> node of the card
def sale(player, vendor, n, r=random):
    """Message 901 for something that is no bounty: Brother Vance's coins, boons and cards; everything else in shop(). -> what to say, None if it is not known; ValueError with the reason if not."""
    with player.lock:
        if not player.slots: raise ValueError("no character")
        offered(player, vendor, n); k = of(player)
        if vendor == 35 and n in BOONS: return f"{buy(player, BOONS[n])} for {PRICE} coins"
        if vendor == 35 and n in (31, 32, 33):
            if held(player) and k["wins"] < FULL and k["losses"] < END: raise ValueError("there is a card already, and it is not over")
            pay(player, {869: 500}); discard(player); return "a new Trials Passage"
        if vendor == 35 and n == 34:
            if k["motes"] < 1: raise ValueError("no Mote of Light")
            k["motes"] -= 1; k["coins"] += 1; player.tell(COIN, 8); player.save(); return "a Passage Coin for a Mote of Light"
        if vendor == 35 and n == 35:
            if k["coins"] < 3: raise ValueError("a Mote costs 3 coins")
            k["coins"] -= 3; k["motes"] += 1; player.tell(889, 8); player.save(); return "a Mote of Light for 3 coins"
        if objects.ESTATE: return __import__("orders").sale(player, vendor, n, r) or __import__("factions").sale(player, vendor, n, r) or __import__("engrams").sale(player, vendor, n, r) or shop(player, vendor, n, r)
        c = (pool("shop") or {}).get(f"{vendor}:{n}")
        if c is None: return None
        if c in player.all_kinds(): raise ValueError(f"{objects.called(c)} is there already")
        if not fit(c, player.cls()): raise ValueError(f"{objects.called(c)} is nothing for this character")
        w, _ = grant(player, c, r, 8, "vendor"); player.save(); return f"{objects.called(c)}, {w}"
def counted(k, i):
    """Is this match written down already? Results are told again until somebody answers, so those of two matches can come in turns: the last twelve are remembered, not only the last."""
    return i == k.get("last") or i in k.get("ids", [])
def began(i):
    """When a match began, out of its number (letter())."""
    try: return float(str(i).rsplit("-", 1)[1])
    except (IndexError, ValueError): return None
def finish(player, m, log=print, r=random):
    """Write one match down: m = {id, mode, won, ..}. -> what was won, or None if it was counted already."""
    with player.lock:
        k = of(player)
        if not player.slots or any(counted(s.get("career") or {}, m["id"]) for s in player.slots if s): return None      # whichever character has it: told again after a change of character it must not count for both
        import resets; day = resets.day(); m = dict(m, today=int(k.get("day") != day), card=0); k["day"] = day      # the first match of a day (server/resets.py says when one begins)
        k["last"] = m["id"]; k["ids"] = ([*k.get("ids", []), m["id"]])[-12:]; player.live = None; k["matches"] += 1; k["won"] += bool(m["won"]); got = []; prize = lambda kind, source: (c := give(player, kind, r, source=source)) and (got.append(c) or c)
        gold = False
        if m["mode"].startswith("Trials") and held(player):      # without a card nothing is counted on one: nine such wins opened the Lighthouse
            gold = flawless(k) or flawless(k, began(m["id"]))      # a win on it leaves it as it is, a loss ends it; nor does a match that began before the reset begin a new card after it
            if not gold and (k["wins"] >= FULL or k["losses"] >= END): k.update(fresh())
            was = k["wins"]; k["played"] = 1
            if m["won"]: k["wins"] = min(FULL, k["wins"] + 1 + k["bold"]); k["bold"] = 0
            elif k["mercy"]: k["mercy"] = 0
            else: k["losses"] += 1
            if k["wins"] >= FULL or k["losses"] >= END: k["ended"] = time.time(); m["card"] = int(was < FULL)
            for n, kind in PRIZES.items():
                if was < n <= k["wins"]:
                    if n == FULL and not k["losses"] and week() not in (k.get("box"), k.get("opened")): k["box"] = week()      # lies in the chest on Mercury, opened(); a second such card in one week has its prize at once, as the chest pays once a week (ours)
                    else: prize(kind, "trials")
            if was < FULL <= k["wins"]: k["cards"] += 1; k["flawless"] += k["losses"] == 0; k["lit"] = week() if k["losses"] == 0 else k.get("lit")
            if gold: k["run"] = k.get("run", 0) + 1 if m["won"] else 0      # Mercy can save the card at a loss, not the row
            if gold and m["won"]:
                have = player.has() | {*player.vault, *player.post()}
                for c in EMBLEMS:
                    if r.random() < LUCK and c not in have and fit(c, player.cls()): grant(player, c, r); got.append(c)
        k["coins"] += EARN["won" if m["won"] else "lost"]; before = rank(k["fame"]); k["fame"] += REP + REP_WIN * bool(m["won"]); __import__("factions").along(player, REP + REP_WIN * bool(m["won"]), r)
        for _ in range(rank(k["fame"]) - before): prize("crucible", "package")
        if r.random() < float(os.environ.get("D1_CHANCE") or CHANCE["won" if m["won"] else "lost"]): gold and m["won"] and prize("year3", "trials") or prize(*(("trials", "trials") if m["mode"].startswith("Trials") else ("crucible", "match")))
        if player.novice(): add(player, 869, 150 if m["won"] else 100); add(player, 871, 3 if m["won"] else 2)      # Glimmer and Crucible Marks: a guess, what a match paid is not known
        learn(player, XP + XP_KILL * m.get("kills", 0)); gear(player, m); import jobs; jobs.count(player, m, log)
        player.save(); log(f"   CAREER: {m['mode']} {'won' if m['won'] else 'lost'}, card {k['wins']}:{k['losses']}, coins {k['coins']}, reputation {k['fame']}, given: {', '.join(objects.called(c) for c in got) or 'nothing'}"); return got
def opened(player, log=print, r=random):
    """The chest of the Lighthouse, once a week and character, only for a card without a loss. A card filled before 28 Dec 2026 had its Adept gun with the ninth win: then the rest is in it. -> what was in it, None if it is not for this player or was emptied before."""
    with player.lock:
        k = of(player); w = week()
        if not player.slots or k.get("lit") != w or k.get("opened") == w: return None
        k["opened"] = w; got = []; note = lambda c: c and got.append(c)
        if k.pop("box", None) == w: note(give(player, "adept", r, lambda c: c in ADEPTS, "lighthouse") or give(player, "adept", r, source="lighthouse") or give(player, "trials", r, source="lighthouse"))
        have = player.all_kinds()
        for c in (EMBLEM, SOLAR):
            if c not in have and fit(c, player.cls()): grant(player, c, r); note(c)
        note(give(player, "trials", r, lambda c: c in PARIAH, "lighthouse") or give(player, "trials", r, source="lighthouse"))
        for what, c in (("coins", COIN), ("motes", 889)): k[what] += INSIDE[what]; player.tell(c, 3)
        player.save(); log(f"   CAREER: the chest of the Lighthouse: {', '.join(objects.called(c) for c in got) or 'nothing new'}, {INSIDE['coins']} Passage Coins, {INSIDE['motes']} Motes of Light"); return got
def tracks(player):
    """What the profile says of it: {track: progress}."""
    k = of(player); return {**({117: player.slots[player.at].get("grown", 0)} if player.novice() else {}), WINS: k["wins"], LOSSES: k["losses"], FAME: k["fame"], 118: k["xp"], **{t: k.get("standing", {}).get(str(t), 0) for t in STANDING}, **__import__("orders").tracks(player), **__import__("record").tracks(player)}
def boons(player):
    """The card's nodes: Mercy, Favor, Boldness, as bought. That one is spent stands among the pips."""
    return of(player)["boons"]
def pips(player):
    """The six objectives of the card, in the order of the item's list."""
    k = of(player); b = [x == "1" for x in k["boons"]]; return [k["played"], k["wins"], k["losses"], int(b[0] and not k["mercy"]), int(b[1] and k["played"]), int(b[2] and not k["bold"])]
LIGHTHOUSE = (434, 435, 3914)      # 435 and 3914 are what the activities 162 and 551 ask for beside the lifted ban (live link: rule 551), 434 and 3914 what the button by the sun wants (logs/seq/lh.py)
HOLDS = 2815      # "a passage to the Trials of Osiris is held"
def flags(player):
    """The way to Mercury: for the week in which a card was filled without a loss, as it was."""
    return LIGHTHOUSE if player.slots and of(player).get("lit") == week() else ()      # they go into the account as well (objects.Player.spare), or nothing changes before the next sign-in
def now(player):
    """What can stop being true while one plays goes into the account's own list, which is sent with every change; messages 503 and 205 are asked for only while signing in."""
    import bap, story
    up = (bap.GROWN,) if bap.GROWN in bap.FLAGS and player.beside() and (not player.novice() or story.level(player) >= 40) else ()      # with somebody from the beginning on the account it goes by the character
    return (*((HOLDS,) if objects.ESTATE and held(player) else ()), *up)
def week(now=None): import resets; return resets.week(now)      # ends with the reset on Tuesday, as in retail: the Lighthouse closes, and what nobody fetched from its chest is gone (the user, 28 Dec 2026)
# ---- from the host to the players
def sheet(match):
    """What everybody has done so far: {account: ..}, or None."""
    top = sorted(match.points.items(), key=lambda x: -x[1]); draw = len(top) > 1 and top[0][1] == top[1][1]; o = {}
    if not top: return None
    rounds = bool(match.rule.get("rounds")); most = lambda t: match.points.get(t, 0); alone = not match.rule["teams"]; first = {t for t, _ in top[:3 if alone and len(top) > 3 else 1]}
    for n, h in match.seats.items():
        x = match.stats.get(n, {}); y = match.__dict__.get("tallies", {}).get(n, {}); pts = lambda q: match.stats.get(q, {}).get("score", 0); mates = [q for q, g in match.seats.items() if g.team == h.team]
        o[h.join[0x20:0x28][::-1].hex()] = dict(won=int(h.team in first and not draw), **{w: x.get(w, 0) for w in ("kills", "deaths", "assists", "revives", "score")}, all=y.get("all", {}), most=y.get("most", {}), rank=1 + sum(pts(q) > pts(n) for q in match.seats), place=1 + sum(pts(q) > pts(n) for q in mates), mates=len(mates), players=len(match.seats), team=h.team, best=int(max(map(pts, mates)) >= max(map(pts, match.seats))), rounds=most(h.team) if rounds else 0, lost=sum(p for t, p in top if t != h.team) if rounds else 0)
    return o
def ours(who, me):
    """What the whole team did, added up: for bounties where a teammate's count too."""
    l = [x for x in who.values() if x.get("team") == me.get("team")] if me.get("mates", 1) > 1 else [me]; o = {}
    for x in l:
        for w, n in x.get("all", {}).items(): o[w] = o.get(w, 0) + n
    return o
def letter(match, o): return base64.urlsafe_b64encode(json.dumps(dict(act=getattr(getattr(match, "asked", None), "mode", -1), id=f"{near.ME}-{match.began or time.time():.0f}", mode=match.rule["name"], who=o, **__import__("stats").extra(match, o))).encode()).decode()
def live(match, log):
    """The host, every tick while they play: how far everybody is goes round at most every 3 s when something was done, and every 15 s so that it stays (jobs.live). The game's own servers told it after every kill too (Project Tiger)."""
    now = time.time(); d = match.__dict__
    if now < d.get("live_at", 0): return
    d["live_at"] = now + 3; o = sheet(match); k = json.dumps(o, sort_keys=True) if o else None
    if not o or k == d.get("live_was") and now < d.get("live_due", 0): return
    d["live_was"], d["live_due"] = k, now + 15; m = letter(match, o)
    def tell(): hear(m, log, True); list(near.others(f"live?{m}"))
    threading.Thread(target=tell, daemon=True).start()
def again(m, late, log):
    """The result once more, for up to two minutes, to those who have not said that they have it."""
    log(f"   CAREER: no answer yet from {sorted(late)}, {len(m)} letters: told again"); e = time.time() + 120
    while late and time.time() < e:
        time.sleep(2); late = {n for n in late if near.ask(n, f"over?{m}", 6.0) in (None, b"nobody")}      # nobody: their server is there, their game is not connected at this moment
    log(f"   CAREER: {'never reached ' + str(sorted(late)) if late else 'everybody has it now'}")
def results(match, log):
    """The host, when a match goes over to its results."""
    o = sheet(match)
    if not o: return
    m = letter(match, o)
    def tell():      # every player's own server says what was won: it stands on the end screen then
        import lineup; l = dict(near.others(f"over?{m}")); got = [hear(m, log)] + list(l.values()); w = {}
        # once, with a second to answer, was too little for somebody on another PC: a card stayed empty (27 Dec 2026). hear() counts a match only once, however often it is told
        people = {(int(k, 16) - near.ACCOUNT >> 32) + 1 for k in o if k[:2] == "d1"} & {*lineup.GUESTS, *((lineup.PERSON,) if near.PARTY else ())}; late = people - {near.ME} - {n for n, a in l.items() if a != b"nobody"}; late and threading.Thread(target=again, args=(m, late, log), daemon=True).start()
        for a in got:
            if a[:4] == b"won ":
                try: x = json.loads(a[4:]); w[str(x["who"])] = [(int(c), bytes.fromhex(b)) for c, b in x["got"] if 0 < int(c) < 0xFFFF and len(b) == 368][:4]      # an item of another length would break the message for everybody
                except (ValueError, KeyError, TypeError, OverflowError, RecursionError): log("   CAREER: an answer nobody understands")
        if w:
            with match.lock: match.__dict__["prizes"] = w; match.score()
    threading.Thread(target=tell, daemon=True).start()
TRACK = os.environ.get("D1_TRACKER") == "1"      # not seen in the game yet, so off: the game's own list of what a match brought (reputation, experience, things) needs to know beforehand which activity one is in (Project Tiger, postgame-and-tracking.md, E1)
def track(t, match, act, log):
    """While a match goes on: its number in the profile, on its own and before anything is won. The game compares gains first, so both in one push show a gain of nothing."""
    if not TRACK or not 0 <= act < 0xFFFF or getattr(t, "tracked", None) == match: return
    if t.player.track not in (None, 0xFFFF): t.player.track = 0xFFFF; t.dress("without the last activity"); return      # the last one never ended: rest first, the next letter begins the new one
    t.tracked = match; t.player.track = act; log(f"   CAREER: activity {act} is written down for the reward screen"); t.dress("with the activity")
def untrack(t):
    if not t.over and t.player.track not in (None, 0xFFFF): t.player.track = 0xFFFF; t.dress("with the activity over")
def box(account, log):
    """The host: this player's console says that it opened the chest. Their own server gives what is in it, on this PC or another; asked for up to two minutes, and it pays only once."""
    if account >> 56 != 0xD1: return
    n = (account - near.ACCOUNT >> 32) + 1
    def tell():
        e = time.time() + 120
        while (a := unbox("", log) if n == near.ME else near.ask(n, "chest", 6.0)) in (None, b"nobody") and time.time() < e: time.sleep(2)
        log(f"   CAREER: the chest of the Lighthouse, player {n}: {(a or b'no answer').decode(errors='replace')[:20]}")
    threading.Thread(target=tell, daemon=True).start()
def unbox(q, log):
    """Our player opened the chest, says the host of the Lighthouse."""
    import lineup; t = near.game()
    if os.environ.get("D1_CAREER") != "1" and (near.ME >= 12 and near.ME not in lineup.GUESTS or near.ME in lineup.BOTS): return b"not here"
    if not t: return b"nobody"
    got = opened(t.player, log)
    if got is None: return b"empty"
    threading.Timer(1.0, lambda: t.over or not t.player.chosen or t.dress("after the chest")).start(); return b"opened"
def sane(x, deep=3):
    """A sheet that may come from another PC: words and numbers that can have happened, nothing else."""
    if isinstance(x, dict) and deep: return {str(k)[:60]: sane(v, deep - 1) for k, v in list(x.items())[:200]}
    return max(-1, min(int(x), 1000000)) if isinstance(x, (int, float)) and abs(x) < 1e9 else 0
def hear(q, log, now=False):
    """A match is over. Bots win nothing, and neither do test copies unless D1_CAREER=1."""
    import lineup, stats; stats.hear(q, log, now)      # for the page of numbers in the settings
    try: m = json.loads(base64.urlsafe_b64decode(q)); m = dict(who={str(k): sane(v) for k, v in m["who"].items()}, id=str(m["id"])[:60], mode=str(m["mode"])[:60], act=int(m.get("act", -1))); me = m["who"].get(f"{near.MINE:016x}"); me = me and dict(me, ours=ours(m["who"], me))
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as e: log(f"   CAREER: a result nobody understands: {e!r}"[:200]); return b"no"
    if me is None or os.environ.get("D1_CAREER") != "1" and (near.ME >= 12 and near.ME not in lineup.GUESTS or near.ME in lineup.BOTS): now or me is not None or log(f"   CAREER: a result without this player ({near.MINE:016x}): {sorted(m['who'])}"); return b"not here"
    t = near.game()
    if not t: now or log("   CAREER: a result, but no game is connected here"); return b"nobody"
    if now:
        import jobs; track(t, str(m["id"]), m.get("act", -1), log)
        if jobs.live(t.player, dict(me, id=str(m["id"]), mode=str(m["mode"]), won=0), log) and t.player.chosen: t.dress("after a kill that counts")
        return b"seen"
    got = finish(t.player, dict(me, id=str(m["id"]), mode=str(m["mode"]), won=int(me["won"])), log)
    import record; hold = TRACK and record.on() and record.mine(t.player).get("act") is not None; got is not None and hold and record.finish(t.player, got)
    if got is not None: threading.Timer(4.0, lambda: t.over or not t.player.chosen or t.dress("after a match")).start(); TRACK and not hold and threading.Timer(8.0, untrack, (t,)).start()      # once the board stands
    if got: return b"won " + json.dumps(dict(who=f"{near.MINE:016x}", got=[(objects.kind(c), objects.one(c).hex()) for c in got[:4]])).encode()
    return b"counted" if got is not None else b"known"
