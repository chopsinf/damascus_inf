# SPDX-License-Identifier: GPL-2.0-or-later
"""Bounties and steps of quests that ask for fallen enemies (D1_PREY). What the card says is what counts, and only where everything it asks for is told to us; every other one stays as it is, and the log names it.
  what a kill was   data/killtags.tsv by the events that come with it (tools/killtags.py: race, kind of gun, precision, ability), the rank from engrams.py
  who fell to whom  only one's own kills (Project Tiger counts the same way, bounty.rs)
  the element       nothing in a report says it: a gun's is that of the gun one wears in this place, an ability's that of the subclass, as it is when the kill is counted, half a second to a second after it. Whoever has changed the gun between the shot and the kill gets the one in hand at the kill. Our reading
Not told by anybody: damage taken, which grenade it was. Whoever runs the place tells what fell (kills.py), each player's own server counts."""
import hashlib, os, re, struct
import objects
ON = os.environ.get("D1_PREY") == "1"
def words(): import kills; return kills.table("killtags.tsv", lambda l: {int(r[0], 16): r[1].split() for r in l})
def on(): return ON and objects.ESTATE and bool(words())
def told(events):
    """What the events of one kill say about it, sorted; the rank is among them."""
    import engrams
    w = words(); return sorted({x for e in events for x in w.get(e, ())} | {"rank=" + engrams.rank(events)})
KNOWN = re.compile(r"(race|weapon|wtype|ability|rank|in|medal)=[a-z_]{1,20}|precision|died|orb")
# ---- where a kill was made: the world's own destination (data/worlds.tsv)
LANDS = dict(cosmo="earth", cosmo_plaguelands="plaguelands", moon="moon", moon_hive_raid1="moon", venus="venus", mars="mars", hiveship="dreadnaught", reef="reef")
def lands():
    def read():
        with open(os.path.join(objects.HERE, "data", "worlds.tsv"), encoding="utf-8") as f: return {r[0]: LANDS[r[8]] for r in (l.rstrip("\n").split("\t") for l in f if l[:1] != "#") if len(r) > 8 and r[8] in LANDS}
    try: return objects.once(os.path.join(objects.HERE, "data", "worlds.tsv") + "#lands", read)
    except (OSError, IndexError): return {}
# ---- what a card asks for
RACE, HIGH = r"(Cabal|Fallen|Hive|Vex|Taken)", ("major", "ultra")
ELEMENT = r"(Arc|Solar|Void)"
def sign(name, text):
    """The card's words stay in the game: a goal with a text of its own is known by the sha1 of its name and text."""
    return hashlib.sha1((name + "\n" + text.strip()).encode()).hexdigest()[:10]
SPLICED = dict(all=["race=fallen"], land="plaguelands")
SINGLE = {"a737c000de": dict(all=["race=fallen"], element="arc", by="any"),      # Fallen by Arc, whatever deals it
          "53b84fee42": SPLICED, "1d99ad6aa8": SPLICED, "44f0337b1f": SPLICED,      # Fallen in the Plaguelands, three cards
          "f7a066697d": dict(all=["race=taken"], rank=("ultra",)), "745fa32cc8": dict(all=["race=taken"]),      # Taken: the greatest ones, and all of them
          "803b8415f8": dict(all=["race=fallen"], land="earth"), "0d88d6e960": dict(all=["race=fallen"], land="moon"), "510ccf8dbc": dict(all=["race=fallen"], land="venus"),      # one quest, three places
          "1306e0bb75": dict(all=["wtype=sword"], rank=("major",))}      # majors by sword; its other goal is a matter of the Crucible
def rule(name, text):
    """{words that all have to be there, rank: one of these, in: the place, element, fast: (how many, seconds)} for a goal. None: it asks for something nobody tells us, or for no enemy at all."""
    t = text.strip()
    if (m := re.fullmatch(rf"Defeat (?:\d+ )?{RACE}\.", t)): return dict(all=["race=" + m[1].lower()])
    if (m := re.fullmatch(rf"Defeat \d+ {RACE} Majors or Ultras\.", t)) or (m := re.fullmatch(rf"Kill {RACE} Majors and Ultras\.", t)): return dict(all=["race=" + m[1].lower()], rank=HIGH)
    if re.fullmatch(r"Generate \d+ Orbs of Light\.", t): return dict(all=["orb"])
    if re.fullmatch(r"Get \d+ precision kills\.", t): return dict(all=["precision"])
    if re.fullmatch(r"Get \d+ precision kills using a Primary Weapon\.", t): return dict(all=["precision", "weapon=primary"])
    if re.fullmatch(r"Get \d+ grenade kills\.", t): return dict(all=["ability=grenade"])
    if re.fullmatch(r"Get \d+ Super kills\.", t): return dict(all=["ability=super"])
    if (m := re.fullmatch(r"Get (\d+) (melee )?kills without dying\.", t)): return dict(all=["ability=melee"] if m[2] else [], alive=int(m[1]))
    if (m := re.fullmatch(rf"Get \d+ (?:kills with {ELEMENT} weapons|{ELEMENT} weapon kills)\.", t)): return dict(all=[], element=(m[1] or m[2]).lower(), by="gun")
    if (m := re.fullmatch(rf"Get \d+ kills with {ELEMENT} [Aa]bilities\.", t)): return dict(all=[], element=m[1].lower(), by="ability")
    if (m := re.fullmatch(r"Get (\d+) kills within (\d+) seconds \d+ times(?: using a (Heavy|Special) Weapon)?\.", t)): return dict(all=["weapon=" + m[3].lower()] if m[3] else [], fast=(int(m[1]), int(m[2])))
    if (m := medals(name, t)): return dict(all=[], medals=m)
    if (d := deeds(name, t)) and "kill" in d[0]: return dict(all=[], land=d[1])
    return SINGLE.get(sign(name, t))
THREE = ("streak", "spree", "rampage")
CARDS = {"bc20c71dca": ("concentrated_fire",), "e348008a2a": ("primary_streak", "special_streak", "heavy_streak"), "4564f57842": ("primary_spree", "special_spree", "heavy_spree"),      # helping others; three and six at once with any gun
         "798d47fb53": ("super",), "a025a7b6f6": ("explosive_streak",), "641f721493": ("takedown",), "e19ac438b3": ("cycle_of_light",),      # Super, grenades, melee, orbs
         "7e41c4326c": tuple("primary_" + x for x in THREE), "517c0644b8": tuple("special_" + x for x in THREE), "e173c30c3c": tuple("heavy_" + x for x in THREE),      # one kind of gun
         "94538108bc": ("brutal_efficiency",), "27e0ea42d3": ("indestructible",)}      # at the end of the strike: 150 kills together; nobody died
def medals(name, text):
    """Which medals a card of the SIVA strikes wants."""
    import kills
    return CARDS.get(sign(name, text)) if kills.medals_on() else None
# ---- what is found and done on patrol
POINTS = dict(kill=1, node=5, chest=5, patrol=10)      # of the Reconnaissance bounties. INFERRED, by Project Tiger (bounty-rules-vanilla.tsv, "retail point weights [I]"): neither the card nor the recordings say how much each is worth, and the card does not name the patrols at all
PATROLS = {"b5da4ddc2d": (POINTS, "mars"), "b3ff495b7d": (POINTS, "moon"), "1b1b70b362": (POINTS, "dreadnaught"), "acaba4cc94": (POINTS, "venus"), "1a9bdfc79d": (POINTS, "earth"),      # Reconnaissance, one for each place
           "071aa311ed": (dict(patrol=1), "plaguelands"), "9f54f43b4c": (dict(patrol=1), "plaguelands"), "eab7aefe46": (dict(event=1), "plaguelands")}      # patrol missions, two cards; public events
def deeds(name, text):
    """{what: how much}, and the place, for a goal that counts what one does on patrol; None if it is no such goal."""
    return PATROLS.get(sign(name, text))
def did(player, what, world, log=print):
    """A plant, a chest, a patrol mission or a public event of one's own: node, chest, patrol, event. -> True if something one carries went on."""
    import jobs
    went, land = False, lands().get(world)
    if not on() or not land: return False
    for j in list(jobs.held(player)):
        i = jobs.item(j["c"])
        if not i or jobs.done(j): continue
        was = list(j["at"])
        for k, ((_, need), name) in enumerate(zip(i["need"], i["goals"])):
            if k not in jobs.asked(j["c"]) and (d := deeds(name, i["text"])) and d[1] == land: j["at"][k] = min(need, j["at"][k] + d[0].get(what, 0))
        if j["at"] != was: went = True; log(f"   PREY: {what}: {i['name']} {j['at']} of {[n for _, n in i['need']]}{', done' if jobs.done(j) else ''}"); jobs.onward(player, j, log)
    if went: player.save()
    return went
def element(player, how):
    """(by what, its element) of a kill, by what one wears: nothing in the report says it."""
    pl = next((n for w, n in (("weapon=primary", 6), ("weapon=special", 7), ("weapon=heavy", 8)) if w in how), None); by = "gun" if pl else "ability" if any(w.startswith("ability=") for w in how) else None
    h = player.gear.get(pl if pl else 0) if by else None; return by, (objects.book().get(objects.kind(h), {}) if h is not None else {}).get("damage")
def fits(r, how, player):
    if "medals" in r: return any("medal=" + m in how for m in r["medals"])
    if any(w.startswith("medal=") for w in how): return False      # a medal is no kill
    if ("orb" in how) != ("orb" in r["all"]): return False      # nor is an orb
    if "died" in how or any(w not in how for w in r["all"]) or r.get("land") and "in=" + r["land"] not in how: return False
    if r.get("rank") and not any("rank=" + x in how for x in r["rank"]): return False
    return "element" not in r or (e := element(player, how))[1] == r["element"] and r["by"] in (e[0], "any")
def fell(player, l, log=print):
    """[[seconds since the first, *words]..] of one's own kills. -> True if something one carries went on."""
    import jobs, time
    went = False; now = time.time()
    for j in list(jobs.held(player)):
        i = jobs.item(j["c"])
        if not i or jobs.done(j): continue
        was = list(j["at"])
        for k, ((_, need), name) in enumerate(zip(i["need"], i["goals"])):
            if k in jobs.asked(j["c"]) or j["at"][k] >= need or not (r := rule(name, i["text"])): continue
            if "alive" in r:      # a death takes back what was counted; a card that asks for "1" means the whole row of kills
                runs = player.__dict__.setdefault("runs", {}); n = runs.get((j["c"], k), 0) if need == 1 else j["at"][k]
                for x in l: n = n if n >= r["alive"] else 0 if "died" in x[1:] else n + fits(r, x[1:], player)
                if need == 1: runs[j["c"], k] = n; j["at"][k] = int(n >= r["alive"])
                else: j["at"][k] = min(need, n)
                continue
            hits = [x[0] for x in l if fits(r, x[1:], player)]
            if "fast" not in r: j["at"][k] = min(need, j["at"][k] + len(hits)); continue
            many, secs = r["fast"]; runs = player.__dict__.setdefault("runs", {}); q = runs.setdefault((j["c"], k), [])      # of the last few seconds only, kept nowhere
            for a in sorted(hits):
                q.append(a); q[:] = [b for b in q if a - b <= secs]
                if len(q) >= many: q.clear(); j["at"][k] = min(need, j["at"][k] + 1)
        if j["at"] != was: went = True; log(f"   PREY: {i['name']} {j['at']} of {[n for _, n in i['need']]}{', done' if jobs.done(j) else ''}"); jobs.onward(player, j, log)
    if went: player.save()
    return went
