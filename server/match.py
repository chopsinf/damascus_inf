# SPDX-License-Identifier: GPL-2.0-or-later
"""A Crucible match. The consoles fight it out among themselves; the server keeps the phases, the clock, the score and the results, and tells every console.
All of it travels as records of the map (message 5): a full list first, then only what changed. Field meanings from the reference project
(crates/d1-activity-host: pvp.rs, pvp_driver.rs, pvp_wire.rs, scoreboard_rows.rs, rows.rs; GPL-2.0-or-later); this is a rewrite."""
import json, math, os, struct, threading, time
import near, schema, stats
HERE = os.path.dirname(os.path.abspath(__file__)); EMPTY = 0x811C9DC5
PREGAME, COUNTDOWN, PLAY, RESULTS, POSTGAME, OVER = 1, 2, 3, 6, 7, 8
OBJECT, PLAYER, BOARD, LIFETIME, TIMER = 4, 12, 15, 16, 17        # kinds of records
TEAM0 = 16                                             # team ids start here
# A second has so many stamps of ours, and so many ticks of the world. They must be equal: between two messages the game counts on from the last stamp by itself, 30 a second (exe+2BDE80, with the 1000/30 ms of message 2),
# and never goes back. With 10 (until 27 Dec 2026) a pause of one second in the messages put its clock two seconds ahead, and every timer then stood still for two seconds. Project Tiger stamps 30 a second too (docs/client-clock.md).
STAMPS, TICKS = 30, 30
COLUMNS = {"kills": (0,), "deaths": (17, 19), "score": (20,), "assists": (21,), "kd_ratio": (24,), "round_kills": (40,), "round_deaths": (41,), "round_revives": (43,), "revives": (44,)}   # where the Crucible's scoreboards have their numbers; the first 40 are alike in all modes, those from 40 on are Elimination's (read from the running game: logs/seq/defs2.py)
# From 40 on (in Zone Control from 38) every mode has numbers of its own, and so has a team after its first three: {our name for it: place}. Read from the game's own tables of modes (0x80AA3D9B and its neighbours, 28 Dec 2026)
CELLS = {"control": {"zones": 40}, "combined_arms": {"zones": 40}, "zone_control": {"zones": 38}, "mayhem": {"zones": 40}, "skirmish": {"revives": 40}, "doubles": {"revives": 40}, "salvage": {"deploys": 40, "cancels": 41}, "rift": {"goals": 40, "runs": 41}, "supremacy": {"seized": 40, "saved": 41, "credits": 42}, "supremacy_rumble": {"seized": 40, "saved": 41, "credits": 42}}
TEAM_CELLS = {"control": {"zones_held": 3}, "combined_arms": {"zones_held": 3}, "zone_control": {"zones_held": 1}, "mayhem": {"zones_held": 3}, "salvage": {"relics": 3}, "rift": {"goals": 3, "runs": 4}}
def put(m, at, fmt, *v): struct.pack_into("<" + fmt, m, at, *v)
def load(n):
    with open(os.path.join(HERE, "data", n), encoding="utf-8") as f: return json.load(f)
def incidents():
    with open(os.path.join(HERE, "data", "incidents.tsv"), encoding="utf-8") as f: next(f); r = [l.rstrip("\n").split("\t") for l in f]
    return {int(x[0]): x[2] or x[1] for x in r if len(x) > 2}
INCIDENTS = incidents(); MODES = load("modes.json")
OPTIONS = load("options.json")                         # the game's own lists of choices in the private match menu: option number -> values, in menu order
SCORE_LISTS, TIME_LISTS = {*range(11), 50}, {*range(13, 19), 48}      # 11 and 12: rounds to win, seconds a round
AMMO = ("all", "no special", "no heavy", "no crates")
# Seconds until one may press for a new life; None: only a team mate brings one back. The game's own lists (tag 0x80a60010); 23's first choice and 25's second are 3 s with reviving. The consoles take the choice from the activity by themselves (Skirmish with choice 3: 5 s,
# 6 respawns from 9.25 s on), so here it is for the log only. Without a menu the mode's own record counts (tag 0x80b1a06e): 3.5 in Clash, Control and Rumble, 7 in Skirmish, Salvage and Rift, none in rounds; whoever does not press comes back 10 s later.
RESPAWN_LISTS = {23: (3, 0, 3, 5, 10), 24: (0, 3, 5, 10), 25: (None, 3, 0, 3, 5, 10), 26: (None, None)}
def base(name):
    """The mode a variant is made of: Inferno Control plays like Control, Mayhem Clash like Clash."""
    k = variant(name); k = k.removeprefix("inferno_").removeprefix("mayhem_"); return {"rumble_supremacy": "supremacy_rumble", "crimson_doubles": "elimination"}.get(k, k)
def variant(name): return (name or "").lower().replace(" ", "_").replace("trials_of_osiris", "trials").removeprefix("iron_banner_")
def rules(name, options={}):
    """Limits and points of a mode, by its name in the menu. D1_MATCH="time=60,score=300,countdown=5" changes them for a test."""
    k = base(name); own = MODES.get(variant(name), {}) if variant(name) != k else {}; r = dict({**(MODES.get(k) or MODES["skirmish"]), **own}, name=name or "Skirmish", countdown=8, tour=14, wait=35, gap=.4, film=8, results=7, after=45, ammo="all", respawn="the mode's own")
    if r["score"] is None and r["time"] is None and not r.get("rounds"): r["time"] = 600
    for o, c in options.items():                       # what was picked in the menu
        if not 0 <= o < len(OPTIONS) or not 0 <= c < len(OPTIONS[o]): continue
        if o in SCORE_LISTS: r["score"] = OPTIONS[o][c]
        elif o in TIME_LISTS:                          # a short or a long match has its own ammo times (the options' own values, build of September 2016)
            r["time"] = OPTIONS[o][c]; own or r.update({300: dict(special=30, special_again=45, heavy=180), 420: dict(special=30, special_again=45), 900: dict(heavy_times=2), 1800: dict(heavy_times=5)}.get(int(r["time"]), {}))
        elif o == 11 and r.get("rounds"): r["rounds"] = dict(r["rounds"], wins_needed=int(OPTIONS[o][c]))
        elif o == 12 and r.get("rounds") and c != 1: r["rounds"] = dict(r["rounds"], time_limit_s=int(OPTIONS[o][c]))      # choice 1, 90 s, is this build's default (2017); in April 2016 it was 120
        elif o in (21, 22): r["ammo"] = AMMO[c]
        elif o in RESPAWN_LISTS: r["respawn"] = RESPAWN_LISTS[o][c]
    for x in filter(None, (os.environ.get("D1_MATCH") or "").split(",")): a, b = x.split("="); r[a] = float(b)
    return r

BOOL, INT, FLOAT = 0x80800004, 0x80800007, 0x8080000F
def fnv(name):
    h = 0x811C9DC5
    for c in name.encode(): h = (h * 0x01000193 & 0xFFFFFFFF) ^ c
    return h
ROUND_VIEW, MATCH_VIEW = fnv("round"), fnv("match")
BLANK, NAME_AFTER = 5, 1.2      # a phase in which nothing is written on the screen; seconds the look round the map runs before its name comes
def lifetime(phase, rules={}):
    """The match's record: its phase, and up to 50 rules of the mode {name's hash: True | 5 | 5.0}, which the game looks up by that hash (exe+39F4D0)."""
    v = bytearray(0x504); v[:3] = bytes([phase & 255, 255, 1]); put(v, 0x10, "i", len(rules))
    for i, (h, x) in enumerate(sorted(rules.items())): put(v, 0x14 + 24 * i, "II", h, BOOL if x is True or x is False else INT if isinstance(x, int) else FLOAT); put(v, 0x1C + 24 * i, "f" if isinstance(x, float) else "i", x)
    for at, x in ((4, 0xFFFFFFFF), (8, EMPTY), (12, 0xFFFFFFFF), (0x4c8, 0xFFFFFFFF), (0x4cc, EMPTY), (0x4d8, 0xFFFFFFFF), (0x4dc, EMPTY), (0x4e0, 0xFFFF00FF), (0x4e4, EMPTY)): put(v, at, "I", x)
    return 0x808008A3, v
REVIVE = 7.0      # seconds before one who fell can be helped up, and as many more for every further death of the round: the game's own numbers for Elimination (rules 6a0c99d7 and pvp_revive_increase_amount)
def player(join, team, may=1, down=0, wait=None):
    """A player's record: who (character id, most significant byte first), may spawn, +0xA is down, team, and side: bodies of another side are enemies.
    The fallen of each team are counted from +0xA by the game itself (exe+6F2520), but only when a new scoreboard comes: the skulls under "Fireteam" and "Enemies". For its own player every console sets the byte by itself.
    wait: seconds the next fall keeps this player from being revived, as a half float at +2; every console reads it at the moment of death (exe+942490), shows it on the Ghost, and takes the mode's rule if there is none."""
    v = bytearray(0x78); put(v, 0, "iI", -1, EMPTY); wait is not None and put(v, 2, "e", wait); v[8] = v[9] = may; v[0xA] = down; put(v, 0x38, "i", team); v[0x40:0x48] = join[0x28:0x30][::-1]; v[0x49] = TEAM0 + team; return 0x808022A5, v
NEAREST_WITHIN = 2.5      # so long may the consoles take to say where they stand once the overtime is through
OVERTIME = 30      # seconds after a round's time in which the zone in the middle decides it (players' guides of 2015: overtime at 2:00, sudden death at 2:30)
ALONE = 25; DOWN, SHOWN = 4, 4.0                                 # seconds a team lies down before the round is over; seconds the game shows the round's board
def timer(seconds, stamp, runs=1):
    """Counts down from now: left = base - (stamps since start) x rate, in world ticks."""
    v = bytearray(36); v[0] = 1; n = int(seconds * TICKS); put(v, 4, "iiiii", 0, n, 0, n, stamp); put(v, 0x18, "f", runs * TICKS / STAMPS); return 0x80800725, v
SPECIAL, HEAVY = (180, 120), (300, None)               # seconds into play, and after each pickup (None: once a match): Bungie's notes for update 2.2.0, April 2016. Rounds have their own times, see stock()
NAMED = json.load(open(os.path.join(HERE, "data", "names.json")))
def named(recs, world):
    """What the map calls its objects, {name: record} (server/data/names.json, made by tools/mapnames.py from the game's own files). Many maps share a group and even the count, so only the map's name tells."""
    w = NAMED.get(world); o = {(k[0], k[2]): (k[0], k[1], k[2]) for k in recs}
    return {x: o[w["group"], int(n)] for n, x in w["names"].items() if (w["group"], int(n)) in o} if w else {}
def crates(recs, world):
    """Which of the map's objects are the ammo crates: (special, heavy). Heavy is one crate for each side; real matches of 2016 (Rumble, Skirmish, Clash) never show the third, "neutral" one."""
    n = named(recs, world); f = lambda t: [k for x, k in sorted(n.items()) if x.startswith(t)]
    return f("special_ammo_manager.special_ammo["), f("heavy_ammo_manager.heavy_ammo_spawner[")
def command(what, *v):
    """An order for one of the map's objects. use GROUP KIND NUMBER [MODE]: who may use it (a filter record), 1 = those, 2 = all but those. move POSITION [COUNT]: a device's position."""
    b = bytearray(0x40)
    if what == "use": g, k, n, mode = (*v, 1)[:4]; put(b, 0, "I", 0x80802140); put(b, 16, "b3xIBxh", mode, g, k, n)
    if what == "zone": put(b, 0, "I", 0x808029FE); put(b, 16, "i12xIBxh", v[0], EMPTY, 255, -1)      # which flag it is: A, B, C. Without it all three say A (Project Tiger, docs/activity/pvp/objective-objects.md)
    if what == "raw": x = bytes.fromhex(v[0]); put(b, 0, "I", int.from_bytes(x[:4], "big")); b[16:12+len(x)] = x[4:]      # for tests: TYPE + bytes
    if what == "wait": t, stamp = v; b[48] = str(t).endswith("s"); n = int(float(str(t).rstrip("s")) * TICKS); put(b, 0, "I", 0x808027E9); b[16] = b[20] = 1; put(b, 24, "iiiiif", 0, n, 0, n, int(stamp), TICKS / STAMPS)      # its own clock: a crate opens when it is through
    if what == "team": put(b, 0, "I", 0x808014E4); put(b, 16, "b3xI", TEAM0 + v[0], (*v, 1)[1])      # whose it is; heard if its count is higher than the last one, 0 in a new thing (exe+106D060). Without it a map's thing is nobody's (-2; the probe -3, everybody's enemy)
    if what == "move": x, c = (*v, 1)[:2]; put(b, 0, "I", 0x8080279A); put(b, 16, "iifiifiif", 0, 0, 1.0, 0, 0, 0.0, int(c), 0, x)
    return b
def thing(count, there, orders=(), spot=0):
    """One of the map's own objects (an ammo crate, a flag): there or not. A higher count makes a new one. spot: at which of its places (data/places.json); the two heavy crates share two."""
    v = bytearray(0xf0); put(v, 0, "I", count); v[8] = there; put(v, 4, "I", spot); put(v, 0xC, "IBxh", EMPTY, 255, -1); put(v, 0x20, "I", len(orders))
    for i, o in enumerate(orders): v[0x30+64*i:0x70+64*i] = o
    return 0x808007D9, v
def wipe(armed, live, start=None, seconds=3):
    """The round's end (and in raids the wipe): idle, or the big countdown in the middle of the screen from a stamp on. In it the same clock as in timer()."""
    v = bytearray(32); v[0], v[1] = armed, live; put(v, 8, "iiiiif", -0x80000000, 0x7FFFFFFF, 0, 0, 0, 1.0)
    if start is not None: v[4] = 1; n = int(seconds * TICKS); put(v, 8, "iiiiif", 0, n, 0, n, start, TICKS / STAMPS)
    return 0x808004A4, v
def scene(count, playing, stamp, cast=(), watchers=(), team=None):
    """One of the map's own films (records of kind 6; every Crucible map has five). It starts when the count goes up with playing on. cast: up to six players who stand in it, watchers: up to 16 who see it (nobody named = everybody). A player is the 8 bytes of player()+0x40.
    team: only consoles of this team start it at all (+0x14; Ad Astra calls the field Team, notes/visual-field-verification.md, lovingly, Jim). Until 30 Dec 2026 it was always nobody's: every console ran both teams' line-ups at once, and Bravo saw Alpha's banner at Alpha's place."""
    v = bytearray(0xD4); put(v, 0, "iI", stamp, count); v[8] = playing; put(v, 0xC, "IBxh", EMPTY, 255, -1); v[0x14] = 0xFF if team is None else TEAM0 + team
    for at, l, most in ((0x18, watchers, 16), (0x9C, cast, 6)):
        put(v, at, "i", len(l[:most]))
        for i, p in enumerate(l[:most]): v[at+4+8*i:at+12+8*i] = p
    return 0x8080254D, v
def event(number, host_id, counter, kind=0x80800C87, more=()):
    """Something the server says happened (message 18). The body is a layout of its own per sort of event; all begin with the same head: a count, who says so (2: a host) and its number.
    0x80800C87 is the head alone, for events about nobody: "Heavy Ammo Inbound!" 1797, "One Minute Remaining!" 2772 .. more: [(offset, struct format, value)]."""
    v = bytearray(schema.SIZE[kind][0]); put(v, 0, "I", counter); v[8] = 2; put(v, 16, "Q", host_id)
    for at, f, x in more: put(v, at, f, x)
    body = schema.encode(kind, v); m = bytearray(716); put(m, 0, "II", 1, number); put(m, 0xD4, "I", len(body)); m[0xD8:0xD8+len(body)] = body; return m
def key(host):
    """Whose side a player's body is on, as the game itself compares it: +0x49 of the record. Bodies with the same key are friends, and so are 0 and 3, where the people of the Tower, the Reef and the like belong; every other pair are foes (the packages' own list 0x80B1A00A; Project Tiger, docs/activity/pvp.md, "PvP in patrol worlds", GPL-2.0-or-later).
    A match has 16 and up. Everywhere else the real servers left it 0. Until 30 Dec 2026 it was 16 there too, as for the first team of a match: every vendor was a foe, red on the radar and over the head (the user)."""
    k = getattr(getattr(host, "game", None), "KEY", None); return TEAM0 + host.team if k is None else k
def whole(host):
    """A player as events name them (layout 0x80800D28, 40 bytes), the way the consoles write themselves in theirs."""
    j = host.join; return bytes(j[0x28:0x30][::-1]) + bytes([key(host)]) + bytes(7) + bytes(j[8:16]) + bytes(j[0x30:0x38]) + b"\0\1\1" + bytes(5)
def authority(join, areas, word=1):
    """Which console runs the map's own things (crates, doors): each area's block and the last one, to this machine. word: the number of this grant. (65-bit "changed" mask, table)"""
    v = bytearray(4 + 12 * 65); mask = 0
    for i in [*range(min(areas, 64)), 64]: v[4+12*i:12+12*i] = join[0x10:0x18]; put(v, 12 + 12 * i, "H", word); mask |= 1 << (64 - i)
    return mask, v
def frame(recs, values, stamp, full, grant=None, gen=0, reports={}):
    """Message 5. recs: [(group, kind, number, has value A, has value B)]; values: {(group, kind, number): (layout, image)}. A record without a value gets its default.
    reports: values of the B side, what consoles say themselves; only a wipe sets those."""
    w = schema.Writer(); w.put(gen, 8); w.put(grant is not None, 1)
    if grant: w.put(grant[0], 65); w.put(1, 1); schema.into(w, 0x80800CF7, grant[1])
    w.put(stamp, 32); w.put(full, 1)
    for g, k, n, a, b in recs:
        body = schema.Writer(); v = values.get((g, k, n))
        if a:
            body.put(1, 1); body.put(v is not None, 1)       # new, and given
            if v: schema.into(body, *v)
        if b:
            x = reports.get((g, k, n)); body.put(x is not None, 1)
            if x: body.put(0, 1); body.put(1, 1); body.put(1, 1); schema.into(body, *x); body.put(0, 32)
        w.put(1, 1); schema.into(w, 0x808004B1, struct.pack("<IBxh", g, k, n)); w.put(body.n, 32); w.put(body.v, body.n)
    w.put(0, 1); return w.out()

VOICE = {"control": (1080, 24), "zone_control": (284, 3844), "clash": (254, 2241), "mayhem": (3033, 2583), "rumble": (2266, 394), "salvage": (148, 55), "skirmish": (2041, 901), "doubles": (1908, 901), "elimination": (924, 2421), "trials": (1067, 2421),
         "rift": (2332, 3710), "combined_arms": (281, 3041), "supremacy": (623, 668), "supremacy_rumble": (623, 668)}      # pvp_game_type_.. and pvp_game_start_..: incidents the server tells; names found by their hashes (dominion Control, deathmatch Clash, ffa Rumble, 3v3 Skirmish, singularity Rift, kill_confirmed Supremacy)
# Variants have lines of their own (the game's own table of modes 0x80B1A06E: game_type_announce, game_start_announce); None: the start line of the mode they are made of.
VARIANT = {"mayhem_clash": (3033, 2583), "mayhem_rumble": (1538, 2583), "mayhem_control": (3641, 2583), "mayhem_supremacy": (623, 2583), "inferno_clash": (2957, None), "inferno_control": (2741, None), "inferno_rumble": (3847, None), "inferno_skirmish": (2645, None), "inferno_salvage": (550, None),
           "inferno_rift": (2137, None), "inferno_elimination": (2047, None), "inferno_doubles": (2169, None), "crimson_doubles": (154, None), "iron_banner_clash": (3050, 2243), "iron_banner_control": (1738, 2243), "iron_banner_rumble": (2530, 2243), "iron_banner_skirmish": (2762, 2243), "iron_banner_salvage": (3315, 2243), "iron_banner_rift": (312, 2243), "iron_banner_supremacy": (3355, 2243)}
def family(name): return base(name).removeprefix("iron_banner_")
def opening(name):
    """The announcer's two lines at the beginning: the mode's name, and the start."""
    v, w = VOICE.get(family(name)), VARIANT.get((name or "").lower().replace(" ", "_")); return v if not w else (w[0], w[1] or v and v[1])
# pvp_team_announcement: whoever is in the team it names hears "Alpha team", the others "Bravo team" (recorded on both sides, 26 Dec 2026); pvp_round_tied: "This round is too close to call". 1327 and 1328 (Alpha wins, Bravo wins) are NOT for a round that is won: they belong to overtime (the user, 26 Dec 2026)
SIDE, SIDE_AFTER, ROUND_TIED, SUDDEN, ALPHA_WINS = 992, 3.0, 164, 2720, 1327      # 2720 "Overtime!", 1327 Alpha wins, 1328 Bravo
CLOSEST = 3874, 3873      # "Alpha team is closest to the zone", Bravo: an overtime in which nobody took it
LEADS, LEVEL = 3366, 1622      # "Alpha is in the lead." (your team is in the lead, or behind), "The match is tied."
# Lines the real servers gave and ours did not (which and when: Project Tiger's match_director.rs, GPL-2.0; the numbers are this build's, found by the names' hashes). With a team in it an event says one thing to that team and another to the rest.
GAME_OVER, MERCY, IMMINENT, NEARLY, ALL_ZONES, POINT, POINT_BOTH, WIPED, LAST = 3848, 2401, 3126, 1356, 3402, 1221, 3154, 2816, 506
# pvp_game_over_tie, pvp_mercy_rule_game_over, pvp_ffa_lost_the_lead, pvp_salvage_zone_spawned, the relic salvaged (one line for the team it names, one for the others; 2825, pvp_salvage_probe_complete, leads to no line at all), pvp_elimination_comeback_revive: names found by their hashes, who hears what read in the game's own table of lines 0x80B1A06C (27 Dec 2026)
OWN_WAY = "0xdf80a7d2"      # 3431, ability_resurrection_self: a Warlock's own return, by the words of their own console (exe+5D7570, kind 4). Not in any log yet (28 Dec 2026), so what alone_up() concludes stays beside it
DRAW, MERCY_OVER, LOST, NEW_RELIC, SALVAGED, COMEBACK = 1270, 3358, 1999, 425, 3805, 3437
MARGIN = {"clash": 1000, "control": 1000, "combined_arms": 1000, "rift": 1000, "salvage": 1000, "skirmish": 500, "doubles": 250, "zone_control": 200, "supremacy": 20, "rumble": 250, "supremacy_rumble": 10, "mayhem": 1000, "arsenal": 500}      # victory_spread: so near the end "Victory imminent" is said; ten times that in Mayhem (Game.times)
CLOSE = {"zone_control": 50, "supremacy": 5, "rumble": 250, "supremacy_rumble": 3, "elimination": 1, "trials": 1}      # close_game_spread: no more than this between the first two is a close game; 500 in the others. Both from the game's own table of modes 0x80B1A06E
NEUTRAL = "0xd7c4ad98", "0xd7c4ad9b", "0xd7c4ad9a"      # "Zone A Neutralized", B, C (pvp_zone_neutralized_..): the enemy's flag is down, some seconds before it is one's own
def popups():
    """What stands beside points in the feed: {name: event number}, by the hashes of the names."""
    want = {0xB00DB2B1: "kill", 0x439E3886: "0xd05b479a", 0x93DD19B6: "0x1389b1ca", 0x7099985C: "0x2454d47c", 0x4B127A91: "0x7225dcf5", 0xF546EA71: "0xe73c1b15", 0xDD604508: "assist", 0x79903BEE: "revive", 0x71AE2BE4: "zone 0", 0x98C5EE1D: "zone 1", 0x9FA9B482: "zone 2",
            0xE2476691: "neutral 0", 0x4B27ABA6: "neutral 1", 0x6DAD155F: "neutral 2", 0x0DA909B3: "zone_captured", 0x60BB99FC: "probe_canceled", 0x1CC59D87: "relic_salvaged", 0xE8C43109: "probe_defense", 0xE6283FD7: "probe_assault", 0x09E5C43F: "spark_collected", 0x4160F406: "carry_bonus", 0xC7A39D7E: "self_resurrect", 0xBF46C284: "first_place", 0xE7B65A0E: "bonus 1", 0xE7B65A0D: "bonus 2", 0xE7B65A0C: "bonus 3", 0x133C4D15: "spark_scored", 0x00D24CC7: "spark_runner", 0x0D2D314C: "distance_gained", 0x8C3C38E8: "runner_stopped", 0x33529B89: "crest_collected", 0x0FD2DD5A: "kill_credit", 0xB8F29C23: "streak 5", 0xB8F29C20: "streak 10", 0xB8F29C21: "streak 15", 0x1323CD33: "0x1de23d6a", 0x81F22484: "0x9a695cc1", 0xA8FB02FF: "0x3f134b50", 0xB311C32F: "0x805960da", 0x74AC2B31: "0x5b090dce", 0xABDFC832: "0x9afdf531", 0x9FB26F7E: "0x49bb9cd7", 0x4CCE94AE: "0xbbf2f2c5", 0x7BB73887: "0xfb76245a", 0x00EB9A43: "held 1", 0x00EB9A40: "held 2", 0x00EB9A41: "held 3", 0x02BCFABA: "runner_defense",
            0x64D516AA: "vehicle_kill", 0xDB9F2D7E: "turret_kill", 0xCCE3D32D: "interceptor_kill", 0x561A685F: "pike_kill", 0xD0DFFCC2: "sparrow_kill", 0xF32136F7: "vehicle_destroyed", 0x4CB04AD3: "turret_destroyed", 0x44E22C02: "interceptor_destroyed", 0xBAB49598: "pike_destroyed", 0x44CC333F: "sparrow_destroyed"}; o = {}
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "incidents.tsv"), encoding="utf-8") as f:
        for l in f:
            r = l.split("\t")
            if r[0].isdigit() and int(r[1], 16) in want: o[want[int(r[1], 16)]] = int(r[0])
    return o
POPUP = {}
# Rift. Which events tell what was read in the game's own files (27 Dec 2026): carrying the Spark raises "holds the Spark", "dropped" and "exploded"; the Rift raises pvp_singularity_flag_in_zone when it takes the Spark off the
# runner in it, and 274 besides if he came in backwards. 0 (pvp_singularity_flag_capture, "ignited the Rift") and 3054 were not found there: the server's to tell. Should a console tell them after all, they count too, once a Spark.
RIFT = load("rift.json"); HELD, BLOWN, DUNKS = INCIDENTS[2986], (INCIDENTS[562], INCIDENTS[233]), tuple(INCIDENTS[n] for n in (1020, 274, 0, 3054))
IGNITED, SPARK_LOST, SPARK_COMES, SPARK_HERE, CREST = 0, 2823, 2213, 2515, INCIDENTS[2807]; CREST_SAVED, CREST_OWN = '0xbfc5d739', INCIDENTS[337]      # 2213 and 2515: pvp_singularity_flag_inbound and .._flag_available, the announcer's
def sparks(recs, world):
    """Rift's three things on this map: the Spark, and the Rifts of team 0 and team 1 (server/data/rift.json, made by tools/mapnames.py rift); None if it has none."""
    w = RIFT.get(world); have = {r[:3] for r in recs}; k = [(w["group"], OBJECT, w["names"].get("singularity." + x)) for x in ("flag_object", "flag_capture_zones[0]", "flag_capture_zones[1]")] if w else []
    return dict(flag=k[0], rifts=k[1:], sensor=next((x for x in [(w["group"], 19, w["names"].get("singularity.flag_distance_sensor"))] if x in have), None)) if k and all(x in have for x in k) else None
def copy_of(who):
    """Whose account this is, as eight bytes the way a console writes them: the number of the copy. In here our own has the numbers of copy 1 (near.py)."""
    n = (int.from_bytes(bytes(who)[::-1], "big") >> 32 & 0xFFFF) + 1; return near.ME if n == 1 else n
def bot_numbers(): import lineup; return lineup.BOTS
class Game:
    """One match, shared by every console in it. Seats: number -> connection (host.Host)."""
    hud, outcome = None, (0, 0); tie, over, spark = (), 0, None      # also for a match that was running when this file was loaded again
    holder, words, empty = None, 1, frozenset()      # the seat whose console runs the map's own things, the number of its grant, and the crates it told are emptied
    def __init__(s, recs, areas, rule, log, world=""):
        s.recs, s.areas, s.rule, s.log, s.seats, s.lock = recs, areas, rule, log, {}, threading.RLock(); s.born = s.since = time.time(); s.phase = PREGAME; s.began = None; s.values, s.changed = {}, 0
        life = next(r for r in recs if r[1] == LIFETIME); s.group = life[0]; s.life = life[:3]; mine = lambda k: sorted(r[:3] for r in recs if r[0] == s.group and r[1] == k)
        s.players, s.board, s.timer = mine(PLAYER), (mine(BOARD) or [None])[0], (mine(TIMER) or [None])[0]; s.points, s.stats, s.told = {}, {}, {}; s.placed, s.on, s.bench_time = {}, set(), 0; s.world = world; s.special, s.heavy = crates(recs, world); s.due, s.standing, s.coming = {}, set(), set(); s.roster, s.spare = 0, 6000; s.held = {}; s.gone = {}      # gone: account -> what somebody who left had by then
        s.rules = {0xEFE064B1: False, **({fnv("d1_hands"): 1} if world.startswith("pvp_") else {}), **({fnv("d1_spawn"): int(time.time()) & 0xFFFFFF} if not rule.get("rounds") and not rule.get("bare") and rule.get("ammo") != "no special" else {}), **({0x1965982F: SHOWN, 0xF51735EB: False} if rule.get("rounds") else {})}      # the first: "no special ammo after a death" is off, as before February 2017 (Project Tiger, docs/activity/pvp/special-ammo.md)      # the board's time; and: do not keep the bodies of the living when all start again
        z = named(recs, world); s.zones = [z[x] for x in (f"dominion.zones[{i}]" for i in range(3)) if x in z] if "zone_captured" in rule["points"] and "relic_salvaged" not in rule["points"] else []; s.goal = z.get("dominion.player_objective") if s.zones else None; s.owner = {}; s.dig = {**{x: z.get("salvage." + x) for x in ("capture_zone", "probe")}, "relics": [z.get(f"salvage.relics[{i}]") for i in range(7)], "sieve": z.get("salvage.probe_interaction_filter")} if "relic_salvaged" in rule["points"] and "salvage.capture_zone" in z else None      # Control: the three flags, and whose each is
        s.tie = [z[x] for n in ("elimination.", "elimination_mangle.") for x in (n + "tiebreaker", n + "tiebreaker_distance") if x in z] if rule.get("rounds") else []; s.over = 0      # overtime: the zone in the middle and its mark; since when
        s.spark = sparks(recs, world) if "spark_scored" in rule["points"] and rule["teams"] == 2 else None; s.hud = (mine(8) or [None])[0]
        # Lord Shaxx: one of the map's things too. Without him no line of the announcer is heard, in any mode (26 Dec 2026, measured with D1_WAV). ..._dor, _fwc and _nmo are the factions' announcers.
        s.shaxx = z.get("pvp_controller.pvp_announcer_shaxx"); s.shaxx and s.place(s.shaxx); s.song = z.get("pvp_music.pvp_music_sequence")
        s.set(s.life, lifetime(PREGAME))
        log(f"   GAME: {rule['name']}, teams: {rule['teams']}, to {rule['score']} points or {rule['time']} s, ammo: {rule['ammo']}, respawn: {rule['respawn']}; {len(recs)} records, {len(s.players)} players at most, crates: {len(s.special)} special, {len(s.heavy)} heavy{'' if s.special else ' (NOT KNOWN on this map)'}" + (f", rounds of {os.environ.get('D1_ROUND_S') or rule['rounds'].get('time_limit_s') or 120} s" if rule.get("rounds") else ""))
    def stamp(s): return int((time.time() - s.born) * STAMPS)
    def set(s, key, value):
        """A record's new value; every console gets it with its next message."""
        if key is None: return
        with s.lock: s.changed += 1; s.values[key] = (value, s.changed)
    def sit(s, host):
        with s.lock:
            host.seen, host.shown = {}, {}; who = bytes(host.join[0x20:0x28]); n = next((i for i, w in s.held.items() if w[:8] == bytes(host.join[0x10:0x18])), None); n = s.free(who) if n is None else n; s.held.pop(n, None); back = s.gone.pop(who, None); s.seats[n] = host; host.seat = n; s.__dict__["most"] = max(n, s.__dict__.get("most", 0)); s.hand_on(); team = n % s.rule["teams"] if s.rule["teams"] else n; host.team = team
            # Whoever comes back into the match goes on with their own numbers, and somebody new does not get those of the seat's last owner. Until 28 Dec 2026 everybody began at zero, and in Rumble with the points of whoever had sat there
            s.met(); s.stats[n] = back["stats"] if back else dict.fromkeys(("score", "kills", "deaths", "assists"), 0); s.points.setdefault(team, 0); T = s.__dict__.setdefault("tallies", {}); T.pop(n, None); back and back["tally"] and T.__setitem__(n, back["tally"])
            if not s.rule["teams"]: s.points[team] = back["points"] if back else 0
            for x in ("down", "here"): s.__dict__.get(x, set()).discard(n)      # not on the map yet
            back and s.log(f"   GAME: seat {n} is back with {s.stats[n]}")
            s.set(s.players[n], s.record(n, host)); s.score(); s.log(f"   GAME: seat {n}, team {team}")
    def place(s, key, there=True, orders=(), again=True, spot=None):
        """Put one of the map's objects down (again), or take it away; or only give it orders (again=False)."""
        with s.lock: n = s.placed[key] = s.placed.get(key, 0) + again; s.set(key, thing(n, there, orders, spot if spot is not None else s.heavy.index(key) if key in s.heavy else 0))
    def sense(s, host, p):
        """What a console reports of the map's things."""
        g = (p[0] << 8 | p[1]) >> 7 & 255                # one bit, then the generation it speaks of
        if g != getattr(host, "gen", 0): host.gen = g; host.seen, host.shown = {}, {}; s.log(f"   seat {host.seat} is in generation {g}")
        try: new = schema.senses(p, host.seen, host.__dict__.setdefault("came", {}) if getattr(s, "WALKS", False) else None)
        except (schema.Unknown, LookupError, ValueError, ArithmeticError, struct.error) as e: new = []; host.seen.get("no") == str(e) or s.log(f"   seat {host.seat}: report not read ({e}), {len(p)} bytes: {p[:40].hex()}"); host.seen["no"] = str(e)
        for k, m in new:
            if k[1] == OBJECT and s.phase == PLAY and k in s.placed and k not in s.coming and k in s.special + s.heavy and host.seat == s.holder and m[4] == 0 and m[0] == s.placed[k] & 255 and k in s.standing:
                s.standing.discard(k); s.empty = s.empty | {k}; w = k in s.special; again = s.rule.get("special_again", 45 if s.rule.get("rounds") else SPECIAL[1]) if w else s.rule.get("again", HEAVY[1]); again and s.due.__setitem__(k, time.time() + again); s.log(f"   GAME: {'special' if w else 'heavy'} ammo {k[2]} was taken")
            elif k[1] == OBJECT and s.phase == PLAY and k in s.rides and k in s.standing and host.seat == s.holder and m[4] == 0 and m[0] == s.placed[k] & 255: s.wrecked(k)
            elif k[1] == OBJECT and m[4] and m[0] == s.placed.get(k, 0) & 255: s.standing.add(k)      # the one that is there now, not the shut one before it
            if k[1] == 19 and s.spark and k == s.spark.get("sensor"): s.nearer(m)
            if k[1] in (OBJECT, 24, 28, 19) and host.shown.get(k) != bytes(m):
                host.shown[k] = bytes(m); v = bytes(m).rstrip(b"\0"); s.log(f"   seat {host.seat} says {k[0]:08x} kind {k[1]} number {k[2]}: {v.hex(' ', 4)}")
    def team(s, host, t):
        """The consoles share out the teams among themselves while they gather, and each says which is its own. A player may only spawn while the server's record names that same team (exe+6F6380); otherwise the screen stays black."""
        if t == host.team or not 0 <= t < len(s.players): return
        with s.lock:
            s.log(f"   GAME: seat {host.seat} is in team {t} by its own word, not {host.team}"); host.team = t
            s.points = {h.team: s.points.get(h.team, 0) for h in s.seats.values()} if s.phase < PLAY else {**s.points, t: s.points.get(t, 0)}
            s.set(s.players[host.seat], s.record(host.seat, host)); s.score()
    SURE, WORDS, LATE = 1.0, 10, 25      # seconds a console's word about its team has to stand; that a word is waited for once everybody has loaded; that a bot still on its way is
    def bots(s):
        """The seats of bots: {seat: number of the copy}. Our own account has the numbers of copy 1 in here (near.py)."""
        return {n: c for n, h in s.seats.items() if (c := copy_of(h.join[0x20:0x28])) in bot_numbers()}
    def barred(s, who):
        """Why this account is not let in, or "". Only ever a bot, and only in a list: it was sent home a moment ago or twice, or all places are taken or kept for people."""
        most = getattr(getattr(s, "asked", None), "side", 0)
        if not most or s.rule["teams"] != 2 or copy_of(who) not in bot_numbers(): return ""
        n, at = s.__dict__.get("sent", {}).get(who, (0, 0))
        if n > 1 or time.time() - at < 30: return "it was sent home"
        with s.lock: l = {bytes(h.join[0x20:0x28]) for h in s.seats.values()} | {bytes(w[16:24]) for w in s.held.values() if copy_of(w[16:24]) not in bot_numbers()}
        return "all places are taken" if len(l - {who}) >= 2 * most else ""
    def gate(s):
        """The second line of defence against wrong sides, whatever went wrong in the search. -> True: do not begin yet.
        The leader's game deals the teams before it asks for a server (shim/src/teams.rs), and every console says its own once it has loaded; nothing said from here changes them. But a bot can be sent home: in a list never more than its three or six on a side, with "enemy" every bot against the person, with "mine" beside them, with "both" as many here as there.
        Before the tour everybody is looked at; during the match only who is new, so nobody goes because somebody else dropped out. People are never sent away. Private matches: nothing."""
        m = getattr(s, "asked", None); most = getattr(m, "side", 0)
        if not most or s.rule["teams"] != 2 or s.phase >= RESULTS or not (bot := s.bots()): return False
        d, now = s.__dict__, time.time(); person, way, picked = getattr(m, "how", (0, "", [])); early = s.phase == PREGAME and not d.get("toured")
        if early and not all(h.playing for h in s.seats.values()): d.pop("full", None); return True
        since = now - d.setdefault("full", now) if early else 0
        sure = {n: h.word[0] for n, h in s.seats.items() if getattr(h, "word", None) and now - h.word[1] >= s.SURE}
        if early and len(sure) < len(s.seats) and since < s.WORDS: return True
        side = lambda t: [n for n in sure if sure[n] == t]; new = {n for n in bot if n in sure and not getattr(s.seats[n], "passed", False)}
        def least(l): return max(l, key=lambda n: (n in new, bot[n] not in picked, s.seats[n].word[1], n))      # who goes first: the new one, one nobody picked, the last to load
        go = {}; mine = next((t for n, t in sure.items() if copy_of(s.seats[n].join[0x20:0x28]) == person), None)
        if way in ("enemy", "mine") and mine is not None:
            for n in (bot if s.phase < PLAY else new):
                if n in sure and (sure[n] == mine) != (way == "mine"): go[n] = f"on the wrong side for '{way}'"
        for t in (0, 1):
            while len(l := [n for n in side(t) if n not in go]) > most and (b := [n for n in l if n in bot]): go[least(b)] = f"more than {most} on a side"
        if way == "both" and len(sure) == len(s.seats):
            count = lambda: [len([n for n in side(t) if n not in go]) for t in (0, 1)]; coming = sum(copy_of(w[16:24]) in bot_numbers() and bytes(w[16:24]) not in d.get("sent", {}) for w in s.held.values())
            if early and coming and count()[0] != count()[1] and since < s.LATE and not go: return True      # the one who is missing may be on the way
            while True:
                a, b = count(); t = int(b > a); l = [n for n in side(t) if n in (bot if early else new) and n not in go]
                if abs(a - b) <= (0 if early else 1) or not l: break
                go[least(l)] = "one side has more than the other"
        for n in sure: s.seats[n].passed = True
        for n, why in go.items(): s.dismiss(n, bot[n], why)
        if early and not go: s.log(f"   GAME: the sides are {len(side(0))} against {len(side(1))}, bots '{way}', {most} a side at most")
        return bool(go) and early
    def dismiss(s, n, copy, why):
        h = s.seats[n]; who = bytes(h.join[0x20:0x28]); x = s.__dict__.setdefault("sent", {}); x[who] = x.get(who, (0, 0))[0] + 1, time.time()
        s.log(f"   GAME: the bot in seat {n} (copy {copy}) goes home: {why}"); h.dismiss()
        s.points = {t: s.points.get(t, 0) for t in {h.team for h in s.seats.values()}} if s.phase < PLAY else s.points; s.score()
    def bench(s):
        """For finding out what is what: D1_USER/objects.txt holds the numbers of the objects to have, like 44cefbec:11,12 or all."""
        try:
            f = os.path.join(os.environ["D1_USER"], "objects.txt"); t = os.path.getmtime(f)
            if t == s.bench_time: return
            s.bench_time = t; want = [w for l in open(f) if not l.startswith("do ") for w in l.split()]; on = set()
            for w in want:
                g, _, n = w.partition(":"); on |= {r[:3] for r in s.recs if r[1] == OBJECT and (w == "all" or r[0] == int(g, 16) and (not n or r[2] in map(int, n.split(","))))}
            for k in on - s.on: s.place(k)
            for l in open(f).read().splitlines():        # orders: do 44cefbec:29 use 44cefbec 33 46 1; move 1
                if l.startswith("do "):
                    t, _, o = l[3:].partition(" "); g, _, n = t.partition(":"); os_ = []
                    for x in o.split(";"): x = x.split(); os_.append(command("use", int(x[1], 16), *map(int, x[2:])) if x[0] == "use" else command("move", *map(float, x[1:])))
                    for z in n.split(","): s.place((int(g, 16), OBJECT, int(z)), True, os_, False)
            for k in s.on - on: s.place(k, False)
            s.on = on; s.log(f"   GAME: test objects {sorted((hex(k[0]), k[2]) for k in on)}")
        except (OSError, KeyError): pass
    def leave(s, host):
        with s.lock:
            if s.seats.get(getattr(host, "seat", None)) is host:
                # Whoever leaves stays listed until the group's leader gives the seat back (message 13). The leader's game remembers whom it has asked a seat for, and forgets it only through that;
                # gone from the list at once, it would never ask again, and the player could not come back into the running match (exe+4B6770).
                n = host.seat; del s.seats[n]; w = bytes(host.join[0x10:0x38]); s.log(f"   GAME: seat {n} left"); s.gone[w[16:24]] = dict(who=w[24:32], stats=s.stats[n], tally=s.__dict__.get("tallies", {}).get(n), points=s.points.get(host.team, 0), team=host.team); s.hand_on(); s.met(); stats.went(s, s.log)
                if s.seats and s.phase < RESULTS: s.held[n] = w; t = threading.Timer(120, s.lapse, (n, w)); t.daemon = True; t.start()
    def hand_on(s):
        """Who runs the map's own things (crates, flags, doors): one console, from its coming until it leaves. Then the lowest seat that is on the map gets them; whoever comes back does not take them again, or two would run them at once.
        Until 28 Dec 2026 the lowest seat had them by definition and was told only while it loaded: when it left in the middle of a match, nobody ran them, and no crate came again (seen in the log of 24 Dec 2026, 21:52). A console takes a table only if its word is another than the last one's (Project Tiger, schema 0x80800CF7), so that counts up."""
        h = s.seats.get(s.holder)
        if not s.seats or h and (h.playing or s.holder == min(s.seats)): return
        was, s.holder = s.holder, min([n for n, h in s.seats.items() if h.playing] or s.seats)
        if was is None or not s.seats[s.holder].playing: return      # still loading: it is told with every full list
        s.words = s.words % 0xFFFF + 1; s.log(f"   GAME: seat {s.holder} runs the map's things now, not seat {was}")
        if s.phase == PLAY:      # a crate that was emptied is still in the list as one that is there, and the next console would fill it again
            for k in s.empty: s.place(k, False)
            s.empty = set(); s.renew()
        s.seats[s.holder].granted = 0
    def renew(s):
        """The next console takes crates over as they stand, but not what counts who stands in it: in Control no flag was taken in the four minutes after seat 0 had left, and within ten seconds once they had been put down anew (three copies, 28 Dec 2026). So what is in play is made again, with its owner."""
        s.renewed = time.time()
        for i, k in enumerate(s.zones): s.place(k, orders=[command("zone", i)] + ([command("team", s.owner[k])] if s.owner.get(k) in (0, 1) else []))
        if s.tie and s.over and s.placed.get(s.tie[0]): s.place(s.tie[0], orders=[command("zone", 0)])
        d = s.dig or {}
        if d.get("step") == "ring": s.place(d["capture_zone"], spot=d["spot"])
        elif d.get("step") == "probe": s.probe(d["team"])
        d = s.spark or {}; f = d.get("flag")
        if d.get("step") == "coming": s.place(f, orders=[command("wait", max(1, d["at"] - time.time()), s.stamp())])
        elif d.get("step") == "there": s.place(f, orders=[command("use", EMPTY, 255, -1, 2)])
        elif d.get("step") == "held" and d["runner"] in s.seats: way, n = d.get("way"), d.get("gained", 0); s.place(d["rift"], orders=[command("team", d["rifts"].index(d["rift"]))]); s.measure(); d["way"], d["gained"] = way, n      # the parts of the way already paid stay paid
    def grant(s, host): return authority(host.join, s.areas, s.words) if host.seat == s.holder else None
    def lapse(s, n, w):
        """Nobody gave the seat back: it is free again."""
        with s.lock:
            if s.held.get(n) is w: del s.held[n]; s.met(); s.log(f"   GAME: seat {n} is free again, nobody came")
    def met(s): s.roster += 1
    def free(s, who=None):
        """The next seat nobody has; for somebody who was in this match before, one of their old team's if there is one among those that were in use: a fuller number (7 with six people) is none that a small list has."""
        l = [i for i in range(len(s.players)) if i not in s.seats and i not in s.held]; t = s.gone[who]["team"] if who in s.gone and s.rule["teams"] else None; return next((i for i in l if t is not None and i <= s.__dict__.get("most", 0) and i % s.rule["teams"] == t), l[0])
    def hold(s, people):
        """Keep a seat for each of these people until they come."""
        with s.lock:
            here = {bytes(h.join[0x10:0x18]) for h in s.seats.values()} | {w[:8] for w in s.held.values()}
            for w in people:
                if w[:8] not in here: n = s.free(w[16:24]); s.held[n] = w; here.add(w[:8]); s.met(); s.log(f"   GAME: seat {n} is held for account {w[16:24][::-1].hex()}")
    def unhold(s, machine):
        with s.lock:
            for n in [n for n, w in s.held.items() if w[:8] == machine]: del s.held[n]; s.met(); s.log(f"   GAME: seat {n} is free again")
    def numbers(s, host, more=None):
        """The numbers a console may give to things it creates: 500 for each seat, as the real hosts did, and further ones from 6000 on when it asks. A set of 12288 bits, lowest first."""
        with s.lock:
            used = s.__dict__.setdefault("used", {}); me = bytes(host.join[0x10:0x18]); again = more is None and used.get(host.seat, me) != me or more is None and getattr(host, "counted", 0) == 0 and host.seat in used
            if again and s.spare + 500 <= 0x3000: a, n = s.spare, 500; s.spare += 500; s.log(f"   seat {host.seat} is used again: new object numbers from {a}")      # the others may still hold things under the old numbers and would drop everything the returner sends (Project Tiger, docs/activity/joinability.md)
            elif more is None: a, n = 500 * host.seat, 500
            else: a, n = s.spare, max(32, min(more, 500)); n = min(n, 0x3000 - a); s.spare += n; s.log(f"   seat {host.seat} wants {more} more object numbers: {n} from {a}")
            if more is None: used[host.seat] = me; host.counted = 1
        return ((1 << n) - 1 << a).to_bytes(0x600, "little")
    def record(s, n, h):
        """A seat's player record as it should be now. After a death the longer wait for the next one is held back for two seconds: other consoles may still be reading the present one."""
        wait = None
        if s.rule.get("rounds"):
            x = s.stats.get(n, {}); k = x.get("deaths", 0) - x.get("before", {}).get("deaths", 0); fell = time.time() - s.__dict__.get("fell", {}).get(n, 0) < 2; wait = REVIVE * max(1, k + (not fell))
            if fell: s.__dict__["recount"] = time.time() + 2.1
        t, v = player(h.join, h.team, 1, n in s.__dict__.get("down", ()), wait)
        # +0x70: "may come back now" (exe+4C70B0). After the wait and the press a console asks for it (+0x3C of its own report) and stands waiting; nobody ever answered, and it helped itself only after about 4.4 s more, in every mode without
        # rounds (27 Dec 2026: Clash 8.0 to 9.4 s for a rule of 3.5, Salvage 11.3 to 12.8 for 7). Allowed beforehand to everybody who has been in the match once; the first arrival and the rounds stay as they were.
        if s.phase == PLAY and not s.rule.get("rounds") and n in s.__dict__.get("here", ()): v[0x70] = 1
        return t, v
    def prize_row(s, v, at, h):
        """What was won, for the end screen (layout and place: the astra notes of 27 Dec 2026): at most four, each {sort, item object, how many, content}."""
        for j, (c, item) in enumerate(s.__dict__.get("prizes", {}).get(h.join[0x20:0x28][::-1].hex(), ())):
            if len(item) == 184: put(v, at + 272, "i", j + 1); q = at + 288 + 224 * j; put(v, q, "I", 0x808019A8); v[q+16:q+200] = item; put(v, q + 200, "ih", 1, c)
    def score(s):
        """The scoreboard: per player and team, and the match clock (needs the host's id to run)."""
        for n, h in s.seats.items():             # a player's record may arrive after the board, which is when the game counts the fallen: once more a little later
            x = s.record(n, h)
            if s.values.get(s.players[n], (None,))[0] != x: s.set(s.players[n], x); s.__dict__["recount"] = time.time() + .4
        v = bytearray(0x4D50); seats = sorted(s.seats.items()); put(v, 0, "i", len(seats)); rounds = bool(s.rule.get("rounds")); mode = family(s.rule.get("name")); own = {} if rounds else CELLS.get(mode, {}); cells = 47 if rounds else max(40, *(c + 1 for c in own.values())) if own else 40
        for i, (n, h) in enumerate(seats):
            at = 0x10 + 0x4A0 * i; v[at:at+8] = h.join[0x28:0x30][::-1]; put(v, at + 0xC, "i", cells); v[at+8] = s.__dict__.get("row8", n not in s.__dict__.get("down", ()));      # alive, for "last guardian standing"
            s.prize_row(v, at, h)
            x = s.stats[n]; b = x.get("before", {})
            y = {**x, "kd_ratio": x["kills"] / max(1, x["deaths"]), "round_kills": x["kills"] - b.get("kills", 0), "round_deaths": x["deaths"] - b.get("deaths", 0), "round_revives": x.get("revives", 0) - b.get("revives", 0)}
            for name, slots in COLUMNS.items():
                for c in slots:
                    if c < (47 if rounds else 40): put(v, at + 0x10 + 4 * c, "f", y.get(name, 0))
            for name, c in own.items(): put(v, at + 0x10 + 4 * c, "f", x.get(name, 0))
        put(v, 0x4A10, "i", len(s.points))
        for i, (team, p) in enumerate(sorted(s.points.items())):
            at = 0x4A14 + 56 * i; mine = [s.stats[n] for n, h in seats if h.team == team]; v[at], v[at+1] = TEAM0 + team, 1; put(v, at + 4, "if", 12 if rounds else max([2, *TEAM_CELLS.get(mode, {}).values()]) + 1, p)
            if not rounds:
                z = {"zones_held": sum(o == team for o in s.owner.values()), "relics": s.__dict__.get("relics", {}).get(team, 0), **{w: sum(x.get(w, 0) for x in mine) for w in ("goals", "runs")}}
                for name, c in TEAM_CELLS.get(mode, {}).items(): put(v, at + 8 + 4 * c, "f", z[name])
            if rounds: put(v, at + 8 + 4 * 3, "ff", sum(x["kills"] for x in mine), sum(x["deaths"] for x in mine)); put(v, at + 8 + 4 * 9, "f", s.__dict__.get("won") == team)      # round_won: for the title of the round's board
        for (what, k), x in s.__dict__.get("extra", {}).items():                 # tests: other numbers of the board
            if what == "team": [put(v, 0x4A14 + 56 * i + 4, "i", 12) or put(v, 0x4A14 + 56 * i + 8 + 4 * k, "f", x) for i in range(len(s.points))]
            if what == "won" and s.__dict__.get("won") in s.points: i = sorted(s.points).index(s.won); put(v, 0x4A14 + 56 * i + 4, "i", 12); put(v, 0x4A14 + 56 * i + 8 + 4 * k, "f", x)
            if what == "stat": [put(v, 0x10 + 0x4A0 * i + 0xC, "i", 64) or put(v, 0x10 + 0x4A0 * i + 0x10 + 4 * k, "f", x) for i in range(len(seats))]
            if what == "all": put(v, 0x4CB4, "i", 24); put(v, 0x4CB8 + 4 * k, "f", x)
        # the line above the score that says who has the objective, two at most (+0x4D18; layout: Project Tiger, served-images-reader-audit.md): only for tests. The matches of 2016 looked at do not show it: not "Salvage Bonus!" while a probe works (youtube 6pqRHG1Td4s, 1:12 to 1:54), not "Your team has the Light!" while somebody carries the Spark (hu9OfQsD3aQ, 8 July 2016, 2:10 to 5:35; 6NhjfXCwlK4), so both are out since 29 Dec 2026
        for i, (name, team, who) in enumerate(s.__dict__.get("lines_") or ()): put(v, 0x4D18, "i", i + 1); at = 0x4D1C + 16 * i; put(v, at, "I", name); v[at+4:at+12] = who; put(v, at + 12, "b", TEAM0 + team if team >= 0 else -1)
        put(v, 0x4D3C, "I", EMPTY if not rounds else ROUND_VIEW if s.phase < RESULTS else MATCH_VIEW)      # which of the board's views; modes without rounds have one without a name
        if s.began: put(v, 0x4D40, "i4xQ", int((time.time() - s.began) * TICKS), near.HOST_ID)
        s.set(s.board, (0x808008D0, v)); s.phase == PLAY and s.lead()
    MERCY_LEFT = 10; MERCY_AT = {"supremacy": (.5, .16)}      # of the points it takes: one team has so many, the other no more than so many; everywhere else (.6, .2) (the game's own table 0x80b1a06e)
    def nearly(s):
        """Victory imminent, once; and the mercy rule: one team has 60 % of the points it takes, the other not more than 20 % (MERCY_AT), and the clock is set to ten seconds, after which it is over (the game's own table 0x80b1a06e; the ten seconds: Bungie's notes for update 2.0.0, destiny.bungie.org/patchnotes/24, which also silence "imminent" in the last half minute)."""
        d, top = s.told, sorted(((p, t) for t, p in s.points.items()), reverse=True); goal = s.rule["score"]
        if s.rule.get("rounds") or not goal or len(top) < 2: return False
        if d.get("mercy"): return time.time() - d["mercy"] > s.MERCY_LEFT
        left = s.rule["time"] - (time.time() - (s.began or time.time())) if s.rule["time"] else 1e9; near = s.rule.get("margin", MARGIN.get(family(s.rule.get("name")), 0) * s.times())
        if "near" not in d and left >= 30 and goal > top[0][0] >= goal - near and top[0][0] > top[1][0]:
            d["near"] = 1; s.tell(IMMINENT, team=top[0][1]) if s.rule["teams"] else s.tell(NEARLY, next((n for n, h in s.seats.items() if h.team == top[0][1]), None))
        a, b = s.MERCY_AT.get(family(s.rule.get("name")), (.6, .2))
        if s.rule["teams"] and goal > top[0][0] >= a * goal and top[1][0] <= b * goal: d["mercy"] = time.time(); s.log("   GAME: the mercy rule"); s.tell(MERCY); left > s.MERCY_LEFT and s.set(s.timer, timer(s.MERCY_LEFT, s.stamp()))
        return False
    def verdict(s):
        """"Game over": one line for those who won, another for the rest."""
        top = sorted(((p, t) for t, p in s.points.items()), reverse=True)
        if len(top) < 2 or s.__dict__.get("alone") or len({h.team for h in s.seats.values()}) < 2: return
        if top[0][0] == top[1][0]: s.tell(DRAW)
        else: s.tell(MERCY_OVER if s.told.get("mercy") else GAME_OVER, team=top[0][1])
    def lead(s):
        """Says who has taken the lead, and who drew first blood. In team modes a team gains or loses it; when everybody fights alone it is the player."""
        d = s.told; dead = sum(x["deaths"] for x in s.stats.values())
        if len(s.seats) < 2: return
        if "blood" not in d and any(x["kills"] for x in s.stats.values()): d["blood"] = 1; s.tell(845, max(s.stats, key=lambda n: s.stats[n]["kills"] if n in s.seats else -1))
        if s.rule.get("rounds"): return          # there it is said at the start of a round, who_leads()
        top = sorted(((p, t) for t, p in s.points.items()), reverse=True)
        if not top or top[0][0] <= 0 or len(top) > 1 and top[1][0] == top[0][0]: return          # nobody, or a tie: the last leader stays
        if s.rule["score"] and top[0][0] >= s.rule["score"]: return          # these points end the match: the result speaks, not the lead
        t, was = top[0][1], d.get("leader"); d["leader"] = t
        if t == was: return
        alone = all(sum(h.team == h2.team for h2 in s.seats.values()) == 1 for h in s.seats.values())
        if alone and not s.rule["teams"]: (w := next((n for n, h in s.seats.items() if h.team == t), None)) is not None and s.tell(1342, w); was is not None and s.tell(LOST, team=was)      # this one is heard by the one it names
        else: s.tell(878, team=t); was is not None and s.tell(1438, team=t)      # "lost the lead" is heard by everybody who is NOT in the team it names, so it names the new leaders too. Until 27 Dec 2026 the new leaders heard both lines and the others none
    # The five films of a Crucible map, in the order of their numbers (tried one by one on pvp_tomb, 24 Dec 2026). All 31 maps name them, in this order: landing_cinematic[0] and [1], ffa_landing_cinematic, trials_landing_cinematic, establishing_cinematic.
    ALPHA, BRAVO, SIX, VERSUS, TOUR = range(5)      # three of a team plant their banner (one film a team), six in a wedge (everybody for himself), three against three, and a look round the map without anybody
    def film(s, which, on=True, cast=(), watchers=(), team=None):
        """Start or stop one of the map's films. cast and watchers are seats. on=None names the cast without starting: the consoles fetch the Guardians meanwhile, otherwise the film runs without them."""
        k = sorted(r[:3] for r in s.recs if r[1] == 6)
        if len(k) != 5: return False                 # a map without (racing tracks)
        k = k[which]; c = s.__dict__.setdefault("films", {}); c[k] = c.get(k, 1) + (on is not None); who = lambda l: [bytes(player(h.join, h.team)[1][0x40:0x48]) for h in l]
        s.set(k, scene(c[k], bool(on), s.stamp() - STAMPS // 10, who(cast), who(watchers), team)); s.__dict__["showing"] = [*[x for x in s.__dict__.get("showing", []) if x != which], *([which] if on else [])]; s.log(f"   GAME: film {which} {'on' if on else 'off' if on is False else 'gets its cast'}"); return True
    def dark(s):
        for w in list(s.__dict__.get("showing", [])): s.film(w, False)
    def introduce(s, on=True):
        """The teams' film while the mode's banner is up. Trials shows both teams (video 1v3 Trials 26-0, 0:55; youtube divPqbx8Rvc, 9:04), everything else one's own only, whatever its size: six against six (Shirrako, Rise of Iron Crucible, 11:20 and 37:28), Skirmish (youtube xzNK1Riet4k, 0:39) and Elimination (H-PqLmWvYfY, 0:28). Until 30 Dec 2026 every match of at most three a side had the film of Trials, with the other team under one's own sign."""
        seats = sorted(s.seats.values(), key=lambda h: h.seat); teams = [[h for h in seats if h.team == t] for t in (0, 1)]
        if not s.rule["teams"]: s.film(s.SIX, on, seats)
        elif base(s.rule.get("name")) == "trials" and max(map(len, teams)) <= 3 and all(teams): s.film(s.VERSUS, on, teams[0] + teams[1])
        else:
            for w, t in ((s.ALPHA, teams[0]), (s.BRAVO, teams[1])):
                if t: s.film(w, on, t, t, t[0].team)
    def tour(s, here):
        """Before the match: the look round the map, until it has ended by itself on every console (they say so when it starts and ends; the ships fly on until then). The line-up has to start within 0.8 s of black: after that the game shows the map again (filmed 24 Dec 2026). The line-up ends by itself after 6.6 s; a countdown of 8 leaves about 3 s of black, as in the videos. Nobody is waited for longer than 25 seconds."""
        d = s.__dict__; now = time.time()
        if not d.get("toured"): d["toured"] = now; s.film(s.TOUR); s.introduce(None); s.set(s.life, lifetime(BLANK, d.get("rules", {}))); return      # the map's name waits until everybody sees the map
        watching = d.setdefault("watching", {}); all_in = all(h.seat in watching for h in here)
        if not d.get("named") and s.phase == PREGAME and (all_in and now - max(watching.values()) >= NAME_AFTER or now - d["toured"] >= 12): d["named"] = True; s.set(s.life, lifetime(PREGAME, d.get("rules", {}))); s.log("   GAME: the map's name")
        if d.get("ended"):
            if now - d["ended"] >= s.rule["gap"]: s.go(COUNTDOWN)
        elif all_in and all(h.seat in d.get("watched", {}) for h in here) or all_in and now - max(watching.values()) >= s.rule["tour"] or now - d["toured"] >= s.rule["wait"]: d["ended"] = now; s.dark()      # a film that starts while another runs is not seen: two seconds of black between them, as in the videos
    def go(s, phase):
        if phase == COUNTDOWN: s.introduce(); s.music(s.INTRO)
        # the announcer: the mode's name with the teams, its start line with the go (once a match)
        v = opening(s.rule.get("name"))
        if v and phase in (COUNTDOWN, PLAY) and s.seats and v[phase == PLAY]: s.tell(v[phase == PLAY])
        if phase == PLAY: s.dark()      # whatever the countdown was: with 4 seconds instead of 8 the opening film stayed on and the whole match was black (a test, 30 Dec 2026)
        s.phase, s.since = phase, time.time(); s.log(f"   GAME: phase {phase} ({ {1: 'before the match', 2: 'countdown', 3: 'PLAY', 6: 'results', 7: 'after the match', 8: 'over'}[phase]})")
        if phase == COUNTDOWN: s.set(s.timer, timer(s.rule["countdown"], s.stamp()))
        if phase == PLAY and s.rule.get("rounds"): s.ring()
        if phase == PLAY: s.began = time.time(); left = (s.rule.get("rounds") or {}).get("time_limit_s") or s.rule["time"]; left and s.set(s.timer, timer(left, s.stamp())); s.score()
        if phase == RESULTS:
            s.set(s.timer, timer(s.rule["results"], s.stamp()))      # "Mission end: seconds remaining" shows this clock: 7 s (activity_complete_timer in the game's own table of modes, and a match of September 2016, youtube SE2nySyXApQ), then 45 for the pages with what was won ("Next game in ..", activity_postgame_timer). Until 29 Dec 2026 15 and 10, which were nobody's; the match's own went on running after an early end (587 s, seen 27 Dec 2026)
            s.verdict(); s.music(s.STING); s.score(); s.due = {}; s.coming.clear()
            if s.began and time.time() - s.began > 20: import career; career.results(s, s.log)
        if phase == POSTGAME: s.set(s.timer, timer(s.rule["after"], s.stamp()))
        # Nobody comes back into a match that is over, and the others' end screen waits for every seat in the list: 25 Dec 2026 two minutes for one that had been shut down.
        with s.lock:
            if phase >= RESULTS and s.held: s.log(f"   GAME: seats {sorted(s.held)} are free again, the match is over"); s.held.clear(); s.met()
        if phase == PLAY:
            for i, k in enumerate(s.zones): s.place(k, orders=[command("zone", i)]); s.log(f"   GAME: zone {k[2]} is nobody's")
        if phase == PLAY:                                # when each crate comes
            s.stock()
        s.set(s.life, lifetime(phase, s.__dict__.get("rules", {})))
    def tick(s):
        """Move the match on. Called often, by any console's thread."""
        if not s.seats: return
        with s.lock:
            for n, h in list(s.seats.items()):
                m = h.seen.get(s.players[n])
                if m:
                    t = struct.unpack_from("<i", m, 0x38)[0]; s.team(h, t)
                    if 0 <= t < 2 and getattr(h, "word", (None,))[0] != t: h.word = t, time.time()
            wait = s.gate()
            if 0 < s.__dict__.get("recount", 0) < time.time(): s.__dict__["recount"] = 0; s.score()
            s.phase == PLAY and s.bench()
            s.phase == PLAY and s.round()
            s.phase == PLAY and s.deserted()
            s.phase == PLAY and s.hand()
            s.phase == PLAY and s.dig and s.salvage()
            s.phase == PLAY and s.spark and s.carry()
            s.panel()
            s.phase == PLAY and s.owner and s.rule["points"].get("zone_held") and s.holding()
            if s.phase == PLAY: s.crates_due(); s.__dict__.get("wrecks") and s.rides_due(); s.warn(); s.finale()
            if s.phase == PLAY and s.began: import career; career.live(s, s.log)
            t = time.time() - s.since; here = [h for h in s.seats.values() if h.playing]
            if s.phase == COUNTDOWN and t >= SIDE_AFTER and "side" not in s.told and s.rule["teams"] and len({h.team for h in s.seats.values()}) == 2: s.told["side"] = 1; s.tell(SIDE, team=0)      # after the mode's name
            if s.phase == PREGAME and here and len(here) == len(s.seats) and t > 1: wait or s.tour(here)
            elif s.phase == COUNTDOWN and s.__dict__.get("showing") and t >= s.rule["film"]: s.dark()
            elif s.phase == COUNTDOWN and t >= s.rule["countdown"]: s.go(PLAY)
            elif s.phase == PLAY and (s.rule["time"] and t >= s.rule["time"] or s.nearly() or max(s.points.values(), default=0) >= (s.rule["score"] or (s.rule.get("rounds") or {}).get("wins_needed") or 1e9)): s.go(RESULTS)
            elif s.phase == RESULTS and t >= s.rule["results"]: s.go(POSTGAME)
            elif s.phase == POSTGAME and t >= s.rule["after"]: s.go(OVER)
    def who(s, raw):
        """Which players an event names: [(bit, seat)]. Their numbers can start at any bit. Searched in the message as it came: a list in its middle changes its length when somebody assisted."""
        t = bin(int.from_bytes(b"\1" + bytes(raw), "big"))[3:]; o = []
        for n, h in s.seats.items():
            for k in {bytes(h.join[0x28:0x30]), bytes(h.join[0x28:0x30][::-1])}:
                f = f"{int.from_bytes(k, 'big'):064b}"; at = t.find(f)
                while at >= 0: o.append((at, n)); at = t.find(f, at + 1)
        return sorted(o)
    def fallen(s, image):
        """The seats of a kill as the message itself says it: (killer or None, victim, [who did damage besides]); None if it cannot be read that way."""
        if image is None or len(image) < 0xD8: return None
        r = schema.kill(bytes(image[0xD8:0xD8 + struct.unpack_from("<I", image, 0xD4)[0]])); of = {bytes(h.join[0x28:0x30])[::d]: n for n, h in s.seats.items() for d in (1, -1)}
        return (of.get(r[0]), of[r[1]], [of[w] for role, w in r[2] if role < 2 and w in of]) if r and r[1] in of else None
    def leaver(s, image):
        """What is kept of the killer, if the message names somebody who was in this match and is gone (a grenade that was still in the air, a burn). None for the map itself."""
        r = schema.kill(bytes(image[0xD8:0xD8 + struct.unpack_from("<I", image, 0xD4)[0]])) if image is not None and len(image) >= 0xD8 else None
        return next((g for g in s.gone.values() if r and r[0] and r[0] in (g.get("who"), (g.get("who") or b"")[::-1])), None)
    def posthumous(s, g, victim, names, image):
        """The kill of somebody who has left counts as any other: for their team, and for themselves should they come back. Until 30 Dec 2026 the fallen one had "died by their own hand", and in Clash the team went without its 100."""
        if g["team"] == s.seats[victim].team and s.rule["teams"] or "betrayal" in names: return
        p = sum(x for _, x in s.earned(None, victim, names, image, g["team"])); stats.killed(s, next(a for a, x in s.gone.items() if x is g), stats.who(s.seats[victim]), names); g["stats"]["kills"] += 1; g["stats"]["score"] += p; g["points"] = g.get("points", 0) + p
        if s.rule["teams"]: s.points[g["team"]] = s.points.get(g["team"], 0) + p
    def heard(s, host, names, image=None, raw=None):
        """What a console saw happen (incident names). A kill is told by one console, the victim's in the first match seen; should two tell it, it counts once."""
        if "cinematic_started" in names: s.__dict__.setdefault("watching", {}).setdefault(host.seat, time.time())
        if "cinematic_finished" in names and host.seat in s.__dict__.get("watching", {}): s.__dict__.setdefault("watched", {}).setdefault(host.seat, time.time())
        if s.phase != PLAY or s.__dict__.get("step", (0, 0))[0] > 1: return
        if s.tie and "pvp_dominion_zone_captured" in names: s.clinched(host, raw or image)
        if s.dig and ("pvp_salvage_zone_captured" in names or "pvp_salvage_probe_canceled" in names or "pvp_salvage_probe_complete" in names): s.dug(host, names, raw or image)
        if s.spark: s.sparked(host, names, raw or image); "rescue" in names and s.guarded(host, raw or image)
        if (CREST in names or CREST_SAVED in names) and "crest_collected" in s.rule["points"]: s.crest(host, names, raw or image)
        if s.zones and (i := next((i for i, x in enumerate(NEUTRAL) if x in names), None)) is not None and i < len(s.zones): s.neutral(host, i, raw or image)
        if "pvp_dominion_zone_captured" in names and s.zones: s.captured(host, names, raw or image)
        for w in ("pvp_kill_multi_3", "buffed_kill"):      # told on their own, by the console of the one who did it, never with the kill (77 and 193 in our logs)
            if w in names and "kill" not in names:
                with s.lock: s.did([host.seat], w)
        if "player_died" not in names and any(e in names for _, e in s.DESTROYED): return s.smashed(host, names, image, raw)
        with s.lock:
            if OWN_WAY in names and s.phase == PLAY and s.rule["points"].get("player_kill") and not s.rule.get("rounds") and not s.rule.get("bare"): s.pay(host.seat, "self_resurrect", 25 * s.times()); s.score()      # "Self-Resurrect +25" (youtube qZGb1xJbcAM, Rumble, 6:51 on the clock); nothing in Inferno
            if OWN_WAY in names and s.rule.get("rounds") and not s.__dict__.get("step", (0, 0))[0]: s.log(f"   GAME: seat {host.seat} says so itself: {names}"); s.__dict__.setdefault("helped", {})[host.seat] = time.time(); s.comeback(host.seat)      # at once, and the look of rise() finds it done
            if "player_spawned" in names: s.__dict__.setdefault("here", set()).add(host.seat)
            if "player_spawned" in names or "player_resurrected" in names: s.__dict__["recount"] = time.time() + .4      # its own record says "up" only from now on
            if "player_resurrected" in names and host.seat in s.__dict__.get("down", ()) and s.rule.get("rounds") and "resurrection_ally" not in names and "pvp_score_revive" not in names: s.rise(host.seat)
            if ("player_spawned" in names or "player_resurrected" in names) and host.seat in s.__dict__.setdefault("down", set()): s.down.discard(host.seat); s.score()
            died = "player_died" in names; kill = "kill" in names or "any_kill" in names; found = s.who(raw or image) if image is not None and len(s.seats) > 1 else []
            if kill and image is not None and len(s.seats) > 1: s.log(f"   GAME: this names (bit, seat) {found}; message {bytes(raw or image).hex()}")
            order = list(dict.fromkeys(n for _, n in found)); alone = "suicide" in names or len(s.seats) == 1; victim = killer = host.seat
            # the console that tells of a death is the victim's; the killer is the first other name (the victim's own can come before it), helpers follow
            if order and not alone and not died: killer = order[0]; victim = next((n for n in order if n != killer), victim)
            elif order and not alone: killer = next((n for n in order if n != victim), victim); alone = killer == victim
            told = s.fallen(image) if (died or kill) and len(s.seats) > 1 else None; left = s.leaver(image) if told and told[0] is None else None
            if told: killer, victim = told[0] if told[0] is not None else told[1], told[1]; alone = killer == victim or "suicide" in names      # nobody named as the killer: the map itself; until 28 Dec 2026 whoever stood near was taken for it
            if died or kill:
                if time.time() - s.__dict__.setdefault("fell", {}).get(victim, 0) < 2: return
                s.__dict__.setdefault("down", set()).add(victim); s.fell[victim] = time.time(); s.log("   GAME: " + (f"seat {victim} was killed by somebody who has left" if left else f"seat {victim} died by their own hand" if alone else f"seat {killer} killed seat {victim}")); s.stats[victim]["deaths"] += 1; stats.fell(s, stats.who(s.seats[victim]), None if "betrayal" in names else next(a for a, x in s.gone.items() if x is left) if left else None if alone else stats.who(s.seats[killer]))
            if (died or kill) and s.spark and s.spark.get("step") == "held" and victim == s.spark["runner"]: s.stopped(None if alone else killer)
            if kill and not alone and "betrayal" not in names: s.tally(killer, victim, names)
            elif died and victim in s.__dict__.get("tallies", {}): s.tallies[victim]["life"] = {}
            if kill and not alone and "betrayal" not in names: l = s.earned(killer, victim, names, image); q = s.streak(killer) if l else 0; s.stats[killer]["kills"] += 1; stats.killed(s, stats.who(s.seats[killer]), stats.who(s.seats[victim]), names); s.stats[killer]["score"] += q; s.points[s.seats[killer].team] += q; [s.pay(killer, w, x) for w, x in l]
            if kill and left: s.posthumous(left, victim, names, image)
            if died and "assist_damage" in names:                    # only those who hit; the message names bystanders too, and until 28 Dec 2026 they were paid as well, one assist in three
                for n in told[2] if told else order:
                    if n not in (killer, victim) and s.seats[n].team == (left["team"] if left else s.seats[killer].team): s.stats[n]["assists"] += 1; stats.helped(s, stats.who(s.seats[n]), stats.who(s.seats[victim])); s.award(n, "assist")
            if "resurrection_ally" in names or "pvp_score_revive" in names:      # told by the console of the one who was REVIVED; the helper is the other name (Project Tiger, death-and-kill-witness.md). Until 27 Dec 2026 the revived one got it
                for n in [n for n in order if n != host.seat][:1]: s.stats[n]["revives"] = s.stats[n].get("revives", 0) + 1; s.award(n, "revive"); s.__dict__.setdefault("helped", {})[host.seat] = time.time(); s.log(f"   GAME: seat {n} revived seat {host.seat}")
            if died or kill or "assist_damage" in names or "resurrection_ally" in names or "pvp_score_revive" in names: s.score(); s.log(f"   GAME: {s.points} {s.stats}")
    FADE = 1.2      # seconds that the ring outlasts its capture (ours): with a moment of neither ring nor probe the panel takes the probe for a new relic and says so for its first five seconds
    HELD_UP = 30      # seconds more than its time that a probe may take because somebody was disabling it; our own number, only for when no console tells of it
    FIRST, PROBE, NEXT = 15, 45, 25      # Salvage: seconds until the first relic, that a probe works, until the next relic: what they were before September 2016 (Bungie's notes for update 2.4.0, destiny.bungie.org/patchnotes/49)
    def rise(s, n):
        """Somebody who was down stands again. With a helper it is a plain revive, and the helper's event may come a moment later: so look then."""
        g = s.__dict__.get("gen")
        if s.__dict__.get("step", (0, 0))[0]: return      # between two rounds everybody gets up
        t = threading.Timer(1.5, s.alone_up, (n, g, time.time())); t.daemon = True; t.start()
    def alone_up(s, n, g, at):
        """Up without a helper: a Warlock's own way back (Fireborn). "Enemy Revived!" with its voice line for the enemies belongs to this alone (the user, 28 Dec 2026), not to somebody being helped up, as it was here before; the same event says "Game On!" to the one it is about. The game gives the line to everybody else, their own team too, so that team is not told."""
        with s.lock:
            if n not in s.seats or n in s.__dict__.get("down", ()) or time.time() - s.__dict__.get("helped", {}).get(n, 0) < 4 or s.phase != PLAY or s.__dict__.get("gen") != g or s.__dict__.get("step", (0, 0))[0]: return
            s.comeback(n)
    def comeback(s, n): mine = {k for k, h in s.seats.items() if h.team == s.seats[n].team}; s.log(f"   GAME: seat {n} got up without help"); s.tell(COMEBACK, n, to=[k for k in s.seats if k == n or k not in mine])
    def named_in(s, host, raw):
        """Who an event speaks of besides the console that tells it, the one who did it first."""
        n = [n for _, n in s.who(raw)] if raw is not None else []; n = n[1:] if n[:1] == [host.seat] else n; return list(dict.fromkeys(n[::-1])) or [host.seat]
    def each(s, seats, name):
        """Points of an objective: each of these gets them, and the team as many times (Salvage of 2016: two in the ring +200, three +300; a relic +600, a probe disabled +450: youtube 6pqRHG1Td4s and lLjTctMNnsg)."""
        for n in seats: s.pay(n, name, s.rule["points"].get(name, 0))
        s.score(); s.log(f"   GAME: {s.points} {s.stats}")
    ENDED = 5      # seconds that the panel shows how a relic or a run ended (from the films; the game has no number for it)
    def panel(s, how=0):
        """The panel at the upper left in Salvage and Rift: "Relic available", "Defend the probe! 0:43", "Defend the runner". The game draws it from one record, the only one of kind 8 ("hud"): up to eight numbers with names (+4) and up to four of the map's things with names (+0x48), and only if they are exactly these, in this order (exe+6EFD60; Salvage: exe+6F0C50, Rift: exe+6F00B0). Clock, team and who stands there it takes from the things themselves. Control needs none of it. Until 29 Dec 2026 nothing was sent, so the panel stayed empty.
        how: it just ended. 1 the relic is salvaged, the Spark is in the Rift; 2 the probe is disabled, the runner is stopped."""
        if s.hud is None or not (s.dig or s.spark): return
        now = time.time(); d = s.dig or s.spark; step = d.get("step") if s.phase == PLAY else None
        if how: s.outcome = (how, now + s.ENDED)
        how = s.outcome[0] if s.outcome[1] > now and step in ("wait", None) else 0
        if s.dig: n = [(0xDA0B1813, how)]; t = [(0x4A1C42D6, d["capture_zone"]), (0x1EB385B5, d["probe"])]      # both all the time: the panel sees by itself which of them is there. Named only while they were, "New relic available" stood red over an enemy probe for its first five seconds
        else: n = [(0x34F78D5B, s.STEPS), (0x22F8282B, d.get("gained", 0) if step == "held" else 0), (0xABFAC328, how)]; t = [(0xFDED3C08, s.players[d["runner"]] if step == "held" and d["runner"] in s.seats else None), (0x1FA31381, d["flag"] if step in ("coming", "there") else None)]
        v = bytearray(128); v[0] = 1; put(v, 4, "i", len(n)); put(v, 0x48, "i", len(t)); put(v, 0x7C, "I", EMPTY)
        for i, x in enumerate(n): put(v, 8 + 8 * i, "If", *x)
        for i, (x, k) in enumerate(t): put(v, 0x4C + 12 * i, "IIbxh", x, *(k[:3] if k else (EMPTY, -1, -1)))
        if s.values.get(s.hud, ((0, b""),))[0] != (0x808023BA, v): s.set(s.hud, (0x808023BA, v))
    def salvage(s):
        """One relic at a time, at one of the map's seven places: a ring to take, then a probe that works for a while, unless the others switch it off."""
        d, now = s.dig, time.time(); z = d["capture_zone"]
        if "at" not in d: d["at"], d["step"] = s.began + s.FIRST, "wait"
        if d.get("fade") and now >= d["fade"]: d["fade"] = 0; s.place(z, False)
        if d.get("back") and now >= d["back"]: d["back"] = 0; d["step"] == "probe" and s.probe(d["team"])
        d.get("step") == "probe" and s.sieve(d["team"])      # somebody came or left
        if now < d["at"]: return
        if d["step"] == "wait":
            n = next(i for i in sorted(range(7), key=lambda i: ((i * 5 + int(s.born * 10)) % 7 + 7 * d.setdefault("done", []).count(i)) if i != d.get("spot") else 99)); d["done"].append(n); d["spot"] = n; d["step"] = "ring"; d["at"] = 1e18
            d["relics"][n] and s.place(d["relics"][n]); s.place(z, spot=n); s.log(f"   GAME: zone {z[2]} place {n} is nobody's"); s.tell(NEW_RELIC)
        elif d["step"] == "probe":
            if not d.get("said", True) and now < d["at"] + s.HELD_UP: return      # the probe's own clock decides, this one only if nobody tells
            d["step"] = "wait"; s.panel(1); s.log(f"   GAME: the relic is salvaged, zone {z[2]} is gone"); s.tell(SALVAGED, team=d["team"]); x = s.__dict__.setdefault("relics", {}); x[d["team"]] = x.get(d["team"], 0) + 1; s.each([n for n, h in s.seats.items() if h.team == d["team"]], "relic_salvaged"); s.did([n for n, h in s.seats.items() if h.team == d["team"]], "relic"); s.place(d["probe"], False); d["relics"][d["spot"]] and s.place(d["relics"][d["spot"]], False); d["at"] = now + s.NEXT
    def sieve(s, team):
        """Who may press at the probe: the players of the other team, by name, in the filter the map has for it (salvage.probe_interaction_filter; it lets nobody through until it is filled. An entry names one player, 0x808005F2: Ad Astra). Its own team sees no prompt."""
        l = [s.players[n] for n, h in sorted(s.seats.items()) if h.team != team][:8]; v = bytearray(400); put(v, 0, "I", len(l))
        for i, k in enumerate(l): put(v, 16 + 48 * i, "I", 0x808005F2); put(v, 32 + 48 * i, "b3xIBxh", 0, *k[:3])
        k = s.dig["sieve"]; k and s.values.get(k, ((0, b""),))[0] != (0x80800750, v) and s.set(k, (0x80800750, v))
    def probe(s, team):
        """Their probe stands there: a blue shield for its owners, a red cross for the others. The clock beside it is the probe's own, no order changes it (its file holds the number: shim/src/falloff.rs)."""
        d = s.dig; s.sieve(team); d["at"], d["said"] = time.time() + s.PROBE, False      # one that is put down anew, because the console that ran it has left, starts at 0:45 again
        s.place(d["probe"], spot=d["spot"], orders=[command("use", *(d["sieve"] or (EMPTY, 255, -1)), 1 if d["sieve"] else 2)] + ([command("team", team)] if team in (0, 1) else []))
    def dug(s, host, names, raw):
        with s.lock:
            d = s.dig; who = s.named_in(host, raw); team = s.seats[who[0]].team; z = d["capture_zone"]; s.log(f"   GAME: salvage, by {who}: {names}; message {bytes(raw or b'').hex()}")
            if "pvp_salvage_zone_captured" in names and d.get("step") == "ring": d["team"], d["step"], d["fade"] = team, "probe", time.time() + s.FADE; s.probe(team); s.log(f"   GAME: zone {z[2]} place {d['spot']} is team {team}'s"); s.mark(who[:1], "deploys"); s.each([n for n in who if s.seats[n].team == team], "zone_captured"); s.did(who[:1], "probe")
            elif "pvp_salvage_probe_complete" in names and d.get("step") == "probe": d["said"] = True; d["at"] = time.time() if time.time() > d["at"] - 3 else d["at"]      # its clock is through; it stands still while somebody is disabling it (youtube 6pqRHG1Td4s: 0:43 at 6:39 and at 6:37). A console with 30 seconds in the file says it too early. From any seat: in three of four probes filmed on 29 Dec 2026 another console than the holder's reported it, and the holder's never did
            elif "pvp_salvage_probe_canceled" in names and d.get("step") == "probe" and team == d["team"]: s.place(d["probe"], False); d["back"] = time.time() + .5; s.log("   GAME: their own probe, it goes on")
            elif "pvp_salvage_probe_canceled" in names and d.get("step") == "probe": d["back"] = 0; d["step"], d["at"] = "wait", time.time() + s.NEXT; s.place(d["probe"], False); d["relics"][d["spot"]] and s.place(d["relics"][d["spot"]], False); s.panel(2); s.log(f"   GAME: the probe is disabled, zone {z[2]} is gone"); s.mark(who[:1], "cancels"); s.each([n for n, h in s.seats.items() if h.team == team], "probe_canceled"); s.did(who[:1], "disabled")      # the relic is lost: the next one comes at another place 25 s later (6pqRHG1Td4s, 6:33 to 6:08 on the clock; lLjTctMNnsg twice)
    SPARK, SPARK_AGAIN, HELD_MOST = 25, 30, 75      # Rift: seconds until the first Spark, and until the next one after a goal or a drop (the game's own table 0x80b1a06e, 7a7268d8 and 38586275); so long a runner has: "Runner Progress .. 1:15" (youtube yGfGiGCgVIE, 1:00 and 3:52; 120 of our own until 29 Dec 2026)
    INBOUND, CLOSING = 2224, 2841      # " is inbound!" with the first dot, " is closing in!" with the second (youtube yGfGiGCgVIE, 5:35 and 5:33 on the clock); no console of ours ever said them by itself
    STEPS, STEP, STOPPED = 4, 100, 200      # Rift: "Distance Gained +100" for each of four dots: equal parts of the way that end some 6 m before the Rift, read off the metres beside its mark (youtube 6NhjfXCwlK4, May 2016 or later, 8:27 to 8:40 and 10:00 to 10:13: from 82 m none at 64, one at 58 and 46, two at 38, three from 25, the fourth before the goal), "Runner Stopped +200" on top of the kill (the same video; both numbers stand in the mode's table 0x80b1a06e)
    SHORT, COLLECTED, CARRIED = 6, 300, 100      # metres; "Spark Collected +300" (e59ae069) for taking it; "Carry Bonus": 100 for each dot when the runner falls (two dots, 200), 500 with the goal (both videos, after 14 s and after 28 s, so it is not the time)
    def measure(s, on=True):
        """Rift: the map's own distance sensor (singularity.flag_distance_sensor, kind 19; exe+FE9B00, exe+FEA0B0). Two lists of the map's things, here the Rift and the runner; it reports the shortest and the longest way between them since its number changed, in whole metres and once a second, and writes the way into the channel of that name on the first list's things. The Rift has two channels, is_runner_active and runner_progress."""
        d = s.spark; k = d.get("sensor"); d["way"], d["gained"], d["turn"] = None, 0, d.get("turn", 1) + 1
        if not k: return
        v = bytearray(276); put(v, 0x108, "hhII", 0x7FFF, d["turn"], fnv("runner_progress") if on else EMPTY, EMPTY)
        if on:
            for at, x in ((0, d["rift"]), (0x84, s.players[d["runner"]])): put(v, at, "IIBxh", 1, *x[:3])
        s.set(k, (0x80800F2A, v))
    def nearer(s, m):
        """What the distance sensor says: every part of the way is worth something, once in a run."""
        near_, far, turn = struct.unpack_from("<hhh", m); d = s.spark
        with s.lock:
            if d.get("step") != "held" or turn != d.get("turn") or near_ < 0 or d["runner"] not in s.seats: return
            if d.get("way") is None: d["way"] = max(far, 1); s.log(f"   GAME: {d['way']} m to the Rift")
            n = min(s.STEPS, int((d["way"] - near_) * s.STEPS / max(1, d["way"] - s.SHORT))); new = n - d["gained"]
            if new > 0: d["gained"] = n; [s.pay(d["runner"], "distance_gained", s.STEP) for _ in range(new)]; [s.tell(w, d["runner"]) for k, w in ((1, s.INBOUND), (2, s.CLOSING)) if n - new < k <= n]; s.log(f"   GAME: {near_} m to the Rift, step {n}"); s.score()
    def carry(s):
        """Rift: the Spark stands in the middle unlit with its clock, then it can be taken, like an ammo crate (it is built of the same parts). While somebody carries it the enemies' Rift is there and no other. It takes the Spark only from an enemy of the team it belongs to (condition 0x8080295D in its pattern 0x80d8e150, exe+744540), so it is told whose it is."""
        d, now = s.spark, time.time(); f = d["flag"]
        if "step" not in d: d["step"], d["at"] = "wait", s.began + s.SPARK
        if d.get("shut") and now >= d["shut"][1]: s.place(d.pop("shut")[0], False)
        if d["step"] == "wait" and now >= d["at"] - s.COMING: d["step"] = "coming"; s.place(f, orders=[command("wait", max(1, d["at"] - now), s.stamp())]); s.tell(SPARK_COMES)
        elif d["step"] == "coming" and now >= d["at"]: d["step"] = "there"; s.place(f, orders=[command("use", EMPTY, 255, -1, 2)]); s.tell(SPARK_HERE); s.log("   GAME: the Spark is there")
        elif d["step"] == "held" and (d["runner"] not in s.seats or now >= d["lost"]):
            s.log("   GAME: the Spark is lost"); s.measure(False); d["runner"] in s.seats and s.tell(SPARK_LOST, d["runner"]); s.place(d["rift"], False); s.place(f, False); d["step"], d["at"] = "wait", now + s.SPARK_AGAIN; s.panel(2); s.score()
    def sparked(s, host, names, raw):
        """What the consoles tell of the Spark: who took it, that it is gone, that it is in the Rift. "Gone" may come with the goal itself, so it waits a second for that."""
        with s.lock:
            d, now = s.spark, time.time(); what = [n for n in names if n in (HELD, *BLOWN, *DUNKS)]
            if not what: return
            who = s.named_in(host, raw)[0]; s.log(f"   GAME: Rift, by {who}: {what}, the Spark is {d.get('step')}; message {bytes(raw or b'').hex()}")
            if HELD in names and d.get("step") == "there" and s.seats[who].team in (0, 1):
                d.update(step="held", fell=False, runner=who, lost=now + s.HELD_MOST, rift=d["rifts"][1 - s.seats[who].team])
                if d.get("shut"): s.place(d.pop("shut")[0], False)
                s.place(d["rift"], orders=[command("team", d["rifts"].index(d["rift"]))]); s.measure(); s.pay(who, "spark_collected", s.COLLECTED); s.mark([who], "runs"); s.did([who], "spark"); s.score(); s.log(f"   GAME: the Spark is seat {who}'s, to rift {d['rifts'].index(d['rift'])}")
            elif d.get("step") != "held": return
            elif any(n in names for n in DUNKS):
                r, got = d["runner"], d.get("gained", 0); d["step"], d["at"], d["shut"] = "wait", now + s.SPARK_AGAIN, (d["rift"], now + 3); s.place(d["flag"], False); s.measure(False); s.did([r], "rift"); s.panel(1)
                if r in s.seats: s.log(f"   GAME: the Spark is in the Rift, by seat {r}"); INCIDENTS[IGNITED] in names or s.tell(IGNITED, r); s.mark([r], "goals"); [s.pay(r, "distance_gained", s.STEP) for _ in range(s.STEPS - got)]; s.award(r, "spark_scored"); s.pay(r, "carry_bonus", s.CARRIED * (s.STEPS + 1)); s.score(); s.log(f"   GAME: {s.points} {s.stats}")
                else: s.log("   GAME: the Spark is lost")
            elif any(n in names for n in BLOWN): d["lost"] = min(d["lost"], now + 1)
    DEFENDED = 50      # in the mode's own row (0x9a5ebaa9 base_runner_defense_score)
    def guarded(s, host, raw):
        """"Runner Defense +50": the game's words for it are "defend an allied Runner against enemy fire" (0x80a5e9dd), and its own event for that is "rescue": somebody shot whoever was shooting at a friend. It is told by the console of the one who was defended (21 of 22 in our logs: a team mate of theirs had killed an enemy at that moment, 30 Dec 2026)."""
        with s.lock:
            d = s.spark
            if s.phase != PLAY or d.get("step") != "held" or host.seat != d["runner"]: return
            n = next((n for n in s.named_in(host, raw) if n != host.seat), None)
            if n is not None and s.seats[n].team == host.team: s.log(f"   GAME: seat {n} defended the runner"); s.pay(n, "runner_defense", s.DEFENDED); s.score()
    def stopped(s, killer):
        """The runner fell; heard() has the lock."""
        s.spark["lost"] = min(s.spark["lost"], time.time() + 1); r = s.spark["runner"]; r in s.seats and not s.spark.get("fell") and s.pay(r, "carry_bonus", s.CARRIED * s.spark.get("gained", 0)); s.spark["fell"] = True; killer is not None and s.seats[killer].team != s.seats[s.spark["runner"]].team and (s.did([killer], "runner stopped"), s.pay(killer, "runner_stopped", s.STOPPED))
    def crest(s, host, names, raw=None):
        """Supremacy: somebody picked up a crest. The crests are the game's own: its table of modes hangs a thing on every player that lets one fall when he dies.
        Told once, by the console of the one who did it (thirteen of thirteen in the match of 27 Dec 2026): 1200 with 2807 and 617 for an enemy's ("Alpha seized a Crest"; 337 too if it was his own kill), 1200 with 0xbfc5d739 for a friend's.
        It names who took it, who made the kill and whose crest it was, in this order (83 of 83 in the match of 29 Dec 2026). Two points: "Crest seized +1" for the one, "Kill credit +1" for the other, who may be the same
        (a match of September 2016, youtube SE2nySyXApQ: every score is even; Crests + Kill Credit of the rewards page = the player's score). Until 29 Dec 2026 the second was missing."""
        with s.lock:
            n = host.seat
            if CREST not in names: s.log(f"   GAME: a friend's crest is saved, by seat {n}"); s.mark([n], "saved"); s.did([n], "denied"); s.score(); return
            s.log(f"   GAME: a crest, by seat {n}")
            o = [x for _, x in s.who(raw)] if raw is not None else []; k = o[1] if len(o) > 2 else n if CREST_OWN in names else None
            s.mark([n], "seized"); s.award(n, "crest_collected"); s.did([n], "crest")
            if k in s.seats and s.seats[k].team == s.seats[n].team: s.mark([k], "credits"); s.award(k, "kill_credit"); s.did([k], "credit"); s.log(f"   GAME: kill credit for seat {k}")
            s.score(); s.log(f"   GAME: {s.points} {s.stats}")
    def tally(s, killer, victim, names):
        """For bounties (jobs.py): what each player did, over the match ("all") and the most in one life ("most")."""
        T = s.__dict__.setdefault("tallies", {}); new = lambda: dict(all={}, life={}, most={}, by=None); k, v = T.setdefault(killer, new()), T.setdefault(victim, new()); mine, own = s.seats[killer].team, s.points.get(s.seats[killer].team, 0)
        w = [n for n in names if n.startswith("0x") or n.startswith("pvp_") or n in ("buffed_kill", "flanked_kill")] + ["kill"]; mates = [n for n, h in s.seats.items() if h.team == mine and n != killer] if s.rule["teams"] else []; up = [n for n in mates if n not in s.__dict__.get("down", ())]
        w += [x + " melee" for x, e in (("arc", "0x77679197"), ("solar", "0xc4956342"), ("void", "0x38c771fb")) if e in names and ("0x1389b1ca" in names or "0xfb76245a" in names)]      # Thunderstrike, Sunstrike, Disintegrate and Energy Drain: the melee of one's element
        w += [x + " grenade" for x, e in (("arc", "0x77679197"), ("solar", "0xc4956342"), ("void", "0x38c771fb")) if e in names and "0xe8a01496" in names]      # the element comes with abilities only: 1356 grenades of our flights had one, no gun ever did (31 Dec 2026)
        w += __import__("fieldtests").names(names)
        if "0x1de23d6a" in names and "0xd05b479a" in names: w.append("knife, precise")
        if "0x7225dcf5" in names and "0xad42647a" in names: w.append("void super")
        for x in (*Game.SUPERS, "0x5568fd9d"):      # two kills with one super: within ten seconds (Project Tiger's reading)
            if x in names:
                if time.time() - k.setdefault("super", {}).get(x, 0) < 10: w.append("twice " + x); k["super"][x] = 0
                else: k["super"][x] = time.time()
        if len(up) >= 2 and len(up) == len(mates): w.append("all up")
        if up: w.append("one up")
        if (g := s.__dict__.get("dig")) and g.get("step") == "probe" and g.get("team") == mine: w.append("own probe")
        if (f := s.__dict__.get("spark")) and f.get("step") == "held" and f["runner"] in s.seats and s.seats[f["runner"]].team == mine: w.append("own runner")
        if s.rule["teams"] and own > max([p for x, p in s.points.items() if x != mine], default=0): w.append("ahead")
        if sum(o == mine for o in s.owner.values()) >= 2: w.append("two zones")
        if k["by"] == victim: w.append("revenge"); k["by"] = None
        if s.rule["teams"] and time.time() - v.get("struck", 0) < 10: w.append("avenged")      # somebody who had just killed one of ours
        k["struck"] = time.time()
        if not any(x["all"].get("kill") for x in T.values()): w.append("first")
        for n in dict.fromkeys(w): k["all"][n] = k["all"].get(n, 0) + 1; k["life"][n] = k["life"].get(n, 0) + 1; k["most"][n] = max(k["most"].get(n, 0), k["life"][n])
        v["by"], v["life"] = killer, {}
    def mark(s, seats, what):
        """One more in a column of the scoreboard that belongs to this mode (CELLS)."""
        for n in seats: s.stats[n][what] = s.stats[n].get(what, 0) + 1
    def did(s, seats, what):
        """Something for bounties that is no kill."""
        for n in seats: x = s.__dict__.setdefault("tallies", {}).setdefault(n, dict(all={}, life={}, most={}, by=None))["all"]; x[what] = x.get(what, 0) + 1
    def popup(s, n, what, points):
        """"Kill +100" in the feed of the one who earned it, and of nobody else."""
        if not POPUP: POPUP.update(popups() or {"": 0})
        h = s.seats.get(n)
        if points <= 0 and not (points == 0 and s.rule["points"].get("zone_held") and what[:5] in ("neutr", "zone ")) or what not in POPUP or h is None: return
        s.told["events"] = s.told.get("events", 0) + 1; h.say(18, 0x8080097D, event(POPUP[what], near.HOST_ID, s.told["events"], 0x80802E17, [(0x18, "40s", whole(h)), (0x40, "i", points)]))
    SUPERS = "0x9a695cc1", "0x3f134b50", "0x805960da", "0x5b090dce", "0x9afdf531", "0x49bb9cd7", "0xbbf2f2c5"      # Nova Bomb, Golden Gun, Fist of Havoc, Hammer of Sol, Arc Blade, Stormtrance (arc lightning), Shadowshot
    def worth(s, names):
        """[what a kill has beside "Kill", points]. A super is called by its name: "Nova Bomb +25" (Clash of 30 Apr 2016, youtube 1NzEBVcAKD8, 5:34; until 29 Dec 2026 it said "Super"). 0xfb76245a, arc without a super and without the melee's own number, is "Thunderstrike +10" (Iron Banner Clash of February 2016, CGG9zXEQE3U, 7:35). Radiance is no super kill for the game."""
        if s.rule.get("bare"): return []      # Inferno: a kill is 100 and nothing else, no streak (its line stands in the feed), nothing for the leader, "Assisted .." without points: Inferno Clash of 26 June 2016, youtube JSnmzC7Y3kA, over at 7500 to 7000 with nothing but round hundreds on the way
        return [(next((x for x in s.SUPERS if x in names), w) if w == "0x7225dcf5" else w, p) for w, p in s.WORTH if w in names]
    # Combined Arms: what the killer was driving, and what was destroyed. Read in the game's own table of events (0x81656529, 30 Dec 2026): each is a kill with one label on the killer's or on the fallen one's side: "interceptor", "pike", "sparrow", "fotc turret", "vehicle" (any of them, so it comes last).
    # Their points stand under base_.._score and base_.._destroyed_score in the mode's row of 0x80B1A06E, and nowhere else (modes.json).
    DRIVING = ("interceptor_kill", "0x99c3462b"), ("pike_kill", "0xfca7c56c"), ("sparrow_kill", "0x514c2d20"), ("turret_kill", "0xb491e794"), ("vehicle_kill", "0x843b2e0a")
    DESTROYED = ("interceptor_destroyed", "0x96fac9ae"), ("pike_destroyed", "0x492624fd"), ("sparrow_destroyed", "0x937a2d61"), ("turret_destroyed", "0x6be01a6c"), ("vehicle_destroyed", "0x83c6a9a1")
    def smashed(s, host, names, image, raw):
        """A vehicle or a turret was destroyed: nobody died of it. "Interceptor Kill +100" and so on for whoever did it, unless it was one's own side's or nobody's (friendly_vehicle_kill, neutral_vehicle_kill)."""
        with s.lock:
            what = next(w for w, e in s.DESTROYED if e in names); r = schema.kill(bytes(image[0xD8:0xD8 + struct.unpack_from("<I", image, 0xD4)[0]])) if image is not None and len(image) >= 0xD8 else None; of = {bytes(h.join[0x28:0x30])[::d]: n for n, h in s.seats.items() for d in (1, -1)}
            n, whose = (of.get(r[0]), of.get(r[1])) if r else (None, None); s.log(f"   GAME: {what} by {n}, it was {whose}'s: {names}; message {bytes(raw or image or b'').hex()}")
            if n is None or "friendly_vehicle_kill" in names or "neutral_vehicle_kill" in names or whose is not None and s.seats[whose].team == s.seats[n].team or time.time() - s.__dict__.setdefault("smashed_", {}).get((n, what), 0) < 1: return
            s.smashed_[n, what] = time.time(); s.award(n, what); s.score()
    WORTH = (("0xd05b479a", 10), ("0x1de23d6a", 10), ("0xfb76245a", 10), ("0x1389b1ca", 10), ("0x2454d47c", 10), ("0xe73c1b15", 15), ("0x7225dcf5", 25))
    def times(s): return 10 if s.rule["points"].get("player_kill", 0) >= 1000 else 1
    def extra(s, names):
        """What a kill is worth on top (the game's own table 0x80b1a06e): precision, melee and grenade 10, heavy 15, super 25; ten times that in Mayhem."""
        return sum(p for _, p in s.worth(names)) * s.times()
    STREAK = {5: 25, 10: 50, 15: 100}      # "5 Kill Streak +25": the game's own table 0x80b1a06e (0xa4b4092c, 0x90f182e3, 0x299290be, the same in all modes, ten times that in Mayhem); seen in Clash of April 2016, youtube 1NzEBVcAKD8, 1:34. Missing until 29 Dec 2026
    def streak(s, n):
        """The fifth, tenth and fifteenth kill without dying."""
        k = s.__dict__.get("tallies", {}).get(n, {}).get("life", {}).get("kill", 0); p = 0 if s.rule.get("bare") else s.STREAK.get(k, 0) * s.times(); s.popup(n, f"streak {k}", p); return p
    NEAR = 3      # metres from a probe: as far as one can stand to deploy or disable it before September 2016 (Bungie's notes for update 2.4.0: from 3 to 5)
    def earned(s, killer, victim, names, image=None, team=None):
        """The score lines of a kill besides streak(), one by one as the game shows them: [(line, points)]: "Kill +100", "1x Zone Control +50", "First Place Kill +50", "Melee +10", "Probe Defense +25" (youtube MPcDC1-33NM, 17 May 2016, 1:21 and 3:42; 6pqRHG1Td4s, 24 Jan 2016). Ten times that in Mayhem. Nothing in modes with rounds."""
        p = 0 if s.rule.get("rounds") else s.rule["points"].get("player_kill", 0); x = s.times(); team = s.seats[killer].team if team is None else team      # of somebody who has left it is given
        if not p: return []
        held = s.held_bonus(team); w = s.at_probe(team, image)
        return [("kill", p)] + ([(f"bonus {min(3, sum(o == team for o in s.owner.values()))}", held * x)] if held else []) + ([("first_place", 50 * x)] if s.leads(victim) and s.rule.get("size") != 2 else []) + [(n, q * x) for n, q in s.worth(names)] + [(w, s.rule["points"][w]) for w in [next((w for w, e in s.DRIVING if e in names), None)] if s.rule["points"].get(w)] + ([("spark_runner", 50 * x)] if s.spark and s.spark.get("step") == "held" and s.spark["runner"] == killer else []) + ([(w, 25 * x)] if w else [])
    def leads(s, n):
        """Has this player more points than anybody else in the match? A kill of them is worth 50 more (925e52df in the game's own table; 0 in Doubles)."""
        l = sorted((v["score"] for v in s.stats.values()), reverse=True); return not s.rule.get("bare") and len(l) > 1 and s.stats[n]["score"] == l[0] > l[1]
    def at_probe(s, team, image):
        """Did the victim fall beside a working probe? "Probe Defense" beside one's own, "Probe Assault" beside theirs."""
        at = s.fell_at(image); d = s.dig
        if at is None or not d or d.get("step") != "probe": return None
        there = load("places.json").get(s.world, {}).get("salvage.probe") or []
        return ("probe_defense" if d["team"] == team else "probe_assault") if d["spot"] < len(there) and math.dist(at, there[d["spot"]]) <= s.NEAR else None
    def fell_at(s, image):
        """Where a kill happened, x y z of the map, out of its message (0x80803021 +0x20)."""
        if image is None or len(image) < 0xD8: return None
        return schema.fell(bytes(image[0xD8:0xD8 + struct.unpack_from("<I", image, 0xD4)[0]]))
    def award(s, n, what):
        s.pay(n, what, 0 if s.rule.get("rounds") or what == "assist" and s.rule.get("bare") else s.rule["points"].get(what, 0))
    def pay(s, n, what, p):
        if p: s.stats[n]["score"] += p; s.points[s.seats[n].team] = s.points.get(s.seats[n].team, 0) + p; s.popup(n, what, p)
    def held_bonus(s, team): return (0, 50, 100, 200)[min(3, sum(o == team for o in s.owner.values()))]      # Control: a kill counts more with every zone held (Prima's guide and the Destiny wiki: 100, 150, 200, 300)
    def holding(s):
        """Zone Control: 10 points for every zone held, every 5 seconds (the game's own table 0x80b1a06e; once a second until 27 Dec 2026)."""
        if time.time() - s.__dict__.get("held_at", 0) < 5: return
        s.__dict__["held_at"] = time.time()
        for o in set(s.owner.values()):      # "2x Zones Controlled +20" for everybody in the team (youtube nUG-osTQpVw, all along)
            k = sum(x == o for x in s.owner.values()); p = k * s.rule["points"]["zone_held"]; s.points[o] = s.points.get(o, 0) + p
            for n, h in s.seats.items():
                if h.team == o: s.popup(n, f"held {k}", p)
        s.score()
    def aim(s, mode, sort, small=0, at=4, machine=-1, things=None):
        """The players' objective (record of kind 32): a mode and up to ten targets of 64 bytes each from +0x40: +0 its sort, +4 one of the map's things, +12 a machine, +28 1.0, +32 a point of the map (Project Tiger, sensor_objective.rs)."""
        if not s.goal: return
        v = bytearray(0x2F0); v[0] = mode; put(v, 4, "IBxh", EMPTY, 255, -1); put(v, 0x38, "IBxh", EMPTY, 255, -1); put(v, 0x2D4, "IBxh", EMPTY, 255, -1); put(v, 0x2C0, "i", -1)
        for i in range(10):
            o = 0x40 + 64 * i; put(v, o + 4, "IBxhi", EMPTY, 255, -1, -1); put(v, o + 28, "f", 1.0); put(v, o + 32, "IBxh", EMPTY, 255, -1)
        for i, k in enumerate(s.zones if things is None else things): o = 0x40 + 64 * i; v[o], v[o + 1] = sort, small; put(v, o + 12, "i", machine); put(v, o + at, "IBxh", k[0], k[1], k[2])
        s.set(s.goal, (0x80802A1B, v))
    def neutral(s, host, i, raw):
        """Control: an enemy flag is down. From now on it counts for nobody, and who did it is paid at once. All 15 takeovers in our logs had this event 5 to 51 seconds before the capture (28 Dec 2026); until then the server took flags for the old team's up to the capture, with their points for kills."""
        with s.lock:
            z = s.zones[i]; was = s.owner.get(z); order = s.named_in(host, raw); team = s.seats[order[0]].team
            if was is None or was == team: return
            del s.owner[z]; p = s.rule["points"].get("zone_neutralized", 0); s.points[team] = s.points.get(team, 0) + p * sum(s.seats[n].team == team for n in order); s.told.get("all") == was and s.told.__setitem__("all", None)
            for n in order:
                if s.seats[n].team == team: s.stats[n]["score"] += p; s.popup(n, f"neutral {i}", p)
            s.log(f"   GAME: zone {z[2]} is nobody's, by {order}"); s.score()
    def captured(s, host, names, raw):
        """Control: the console that runs the map's things tells which flag was taken and names those who stood there."""
        with s.lock:
            i = next((i for i, x in enumerate("abc") if f"pvp_zone_captured_{x}" in names), None); named_ = [n for _, n in s.who(raw)] if raw is not None else []; named_ = named_[1:] if named_[:1] == [host.seat] else named_; order = list(dict.fromkeys(named_[::-1])) or [host.seat]      # first the console that tells it, last the one who took it
            if i is None or i >= len(s.zones): return
            if not named_ and raw is not None and time.time() < s.__dict__.get("renewed", 0) + 5 and s.owner.get(s.zones[i]) is not None: s.log(f"   GAME: zone {s.zones[i][2]} is still team {s.owner[s.zones[i]]}'s"); return      # made anew with its owner, a flag tells that it was taken, by nobody (28 Dec 2026)
            z = s.zones[i]; team = s.seats[order[0]].team; p = s.rule["points"]["zone_captured"] + (s.rule["points"].get("zone_neutralized", 0) if s.owner.get(z) not in (None, team) else 0); new = s.owner.get(z) not in (None, team); s.owner[z] = team; s.points[team] = s.points.get(team, 0) + p * sum(s.seats[n].team == team for n in order)      # each who stood there, and the team as many times: four at the first flag 300, one 75 (youtube 4Y6Flpc8p1k, 3 May 2016, 11:46 and 11:37 on the clock; at the end six scores add up to the team's 20000)
            for n in order:
                if s.seats[n].team == team:
                    s.mark([n], "zones"); s.stats[n]["score"] += p; s.popup(n, f"zone {i}", s.rule["points"]["zone_captured"]); new and s.popup(n, f"neutral {i}", s.rule["points"].get("zone_neutralized", 0)); x = s.__dict__.setdefault("tallies", {}).setdefault(n, dict(all={}, life={}, most={}, by=None))["all"]; x["zone"] = x.get("zone", 0) + 1
                    if i == 1 and not s.__dict__.get("b_taken"): x["b first"] = 1
            if i == 1: s.__dict__["b_taken"] = True
            if len(s.zones) == 3 and all(s.owner.get(x) == team for x in s.zones) and s.told.get("all") != team: s.told["all"] = team; s.tell(ALL_ZONES, team=team)      # and nothing more in Zone Control: 920, 970, 1000 points while the third zone falls (youtube nUG-osTQpVw, 5:04 to 5:20; none in jQ6hgt43UFo either). The 300 of the table (base_zone_control_domination_score) were given here until 29 Dec 2026; what the real mode gives them for is not known
            elif s.told.get("all") not in (None, team): s.told["all"] = None
            s.log(f"   GAME: zone {z[2]} is team {team}'s, taken by {order}"); s.score(); s.log(f"   GAME: {s.points} {s.stats}")
    def hand(s):
        """For tests: D1_USER/say.txt with orders, one a line, done once. phase 5 | event 1202 | reset | crates | end"""
        f = os.path.join(os.environ.get("D1_USER") or ".", "say.txt")
        if not os.path.exists(f): return
        with open(f) as h: l = h.read().splitlines()
        os.remove(f)
        for x in l:
            w = x.split(); s.log(f"   GAME: by hand: {x}")
            if w[:1] == ["phase"]:                       # phase N [AT=HEX ..]: other bytes of the record
                t, v = lifetime(int(w[1]), s.__dict__.get("rules", {})); v = bytearray(v)
                for y in w[2:]: at, _, h = y.partition("="); h = bytes.fromhex(h); at = int(at, 16); v[at:at+len(h)] = h
                s.set(s.life, (t, v))
            elif w[:1] == ["event"]: a = dict(zip(w[2::2], w[3::2])); s.tell(int(w[1]), *(int(a[x]) if x in a else None for x in ("seat", "team")), int(a.get("kind", "80800C87"), 16))      # event NUMBER [seat N | team N [kind TYPE]]
            elif w[:1] == ["flags"]:                    # flags [SPOT0 SPOT1 SPOT2] [HEX of an order for all]: put down again
                for i, k in enumerate(s.zones): o = [command("raw", y.replace("#f", struct.pack("<f", i).hex()).replace("#h", struct.pack("<f", i / 2).hex()).replace("#", f"{i:02x}")) for y in w[4:]]; s.place(k, True, o, spot=int(w[1 + i]) if len(w) > 3 else 0)
            elif w[:1] == ["aim"]: s.aim(*map(int, w[1:6]))      # aim MODE TYPE SMALL OFFSET(4 or 32) MACHINE: the players' objective points at the flags
            elif w[:1] == ["rule"]:                     # rule HASH true|false|5|5.0 ..: rules of the mode, see lifetime()
                e = s.__dict__.setdefault("rules", {}); [e.__setitem__(int(h, 16), x == "true" if x in ("true", "false") else float(x) if "." in x else int(x)) for h, x in zip(w[1::2], w[2::2])]; s.set(s.life, lifetime(s.phase, e))
            elif w[:1] == ["scene"]: s.film(int(w[1]), w[2] == "1", sorted(s.seats.values(), key=lambda h: (h.team, h.seat)) if "cast" in w else [])      # scene N 1|0 [cast]
            elif w[:1] == ["popup"]: s.popup(int(w[1]), " ".join(w[3:]), int(w[2]))      # popup SEAT POINTS NAME
            elif w[:1] == ["points"]: s.points[int(w[1])] = int(w[2]); s.score()      # points TEAM NUMBER
            elif w[:1] == ["bump"]: s.__dict__["bump"] = int(w[1])
            elif w[:1] == ["anew"]: s.__dict__["anew"] = (int(w[2]) if len(w) > 2 else 0, int(w[1])); s.met()      # anew STATE [GENERATION]: see host.members
            elif w[:1] == ["may"]: [s.set(s.players[n], player(h.join, h.team, int(w[1]))) for n, h in s.seats.items()]
            elif w[:1] == ["player"]:                   # player SEAT [AT=HEX ..]
                h = s.seats[int(w[1])]; t, v = player(h.join, h.team)
                for y in w[2:]: at, _, x = y.partition("="); x = bytes.fromhex(x); at = int(at, 16); v[at:at+len(x)] = x
                s.set(s.players[int(w[1])], (t, v))
            elif w[:1] == ["wipe"]: s.set(s.wiper(), wipe(int(w[1]), int(w[2]), s.stamp() if len(w) > 3 else None, float(w[3]) if len(w) > 3 else 0))     # wipe ARMED LIVE [SECONDS]
            elif w[:1] == ["list"]: s.__dict__["lists"] = s.__dict__.get("lists", 0) + 1
            elif w[:1] == ["status"]: s.__dict__["lines_"] = [(int(w[1], 16), int(w[2]), bytes(s.seats[int(w[3])].join[0x28:0x30][::-1]) if len(w) > 3 else bytes(8))] if len(w) > 1 else []; s.score()      # status NAME TEAM [SEAT]: the line under the score
            elif w[:1] == ["clock"]: s.set(s.timer, timer(float(w[1]), s.stamp()))
            elif w[:1] in (["team"], ["stat"], ["all"], ["won"]):   # team|stat|all FIRST VALUE [VALUE ..]
                e = s.__dict__.setdefault("extra", {}); [e.__setitem__((w[0], int(w[1]) + i), float(y)) for i, y in enumerate(w[2:])]; s.score()
            elif w[:1] == ["plain"]: s.__dict__["extra"] = {}; s.score()
            elif w[:1] == ["row8"]: s.__dict__["row8"] = int(w[1]); s.score()
            elif w[:1] == ["thing"]:                    # thing NUMBER THERE AGAIN [wait SECONDS] [use MODE] [move POSITION]: an object with orders
                o = [command("wait", y, s.stamp()) if x == "wait" else command("use", EMPTY, 255, -1, int(y)) if x == "use" else command("raw", y) if x == "raw" else command("move", float(y), s.stamp()) for x, y in zip(w[4::2], w[5::2])]; s.place((s.heavy[0][0], OBJECT, int(w[1])), int(w[2]), o, int(w[3]))
            elif w[:1] == ["spark"] and s.spark: s.place([s.spark["flag"], *s.spark["rifts"]][int(w[1])], w[2] == "1", [command("use", EMPTY, 255, -1, 2)] if w[1] == "0" else [command("team", int(w[1]) - 1)])      # spark 0|1|2 1|0: the Spark, team 0's Rift, team 1's: there or not
            elif w[:1] == ["end"]: s.go(RESULTS)
    def deserted(s):
        """Two sides without rounds (Clash, Control ..), and everybody of the other one has left for good: the match is over as with rounds, and those who stayed have won. On 31 Dec 2026 somebody stood in a Clash by themselves, after the one with the bots had gone, until they closed the game.
        Not while an enemy may come back: whose line broke has their seat held as long as ever (leave()), and so has whoever is still on the way (hold()). Only a bot's seat does not count, once it has left: bots follow a search, never into a running match. Who began it alone (to look around, in tests, a private match) stays as long as they like."""
        if s.rule["teams"] != 2 or s.rule.get("rounds"): return
        d = s.__dict__; teams = {h.team for h in s.seats.values()}; now = time.time()
        if len({h.team for h in s.seats.values() if h.playing}) > 1: d["faced"] = True
        def back(w): g = s.gone.get(w[16:24]); return not g or g["team"] not in teams and copy_of(w[16:24]) not in bot_numbers()
        if len(teams) != 1 or not d.get("faced") or any(back(w) for w in s.held.values()): d["left_at"] = 0; return
        if not d.get("left_at"): d["left_at"] = now
        elif now - d["left_at"] > ALONE:
            t = min(teams); most = max([p for x, p in s.points.items() if x != t], default=0); s.points[t] = max(s.points.get(t, 0), most + 1); s.log("   GAME: nobody to play against any more, the match is over"); s.tell(GAME_OVER, team=t); s.go(RESULTS)
    def round(s):
        """Modes with rounds (Elimination, Trials). The last team standing gets the round once its enemies have been down for four seconds, then everybody starts again.
        For that the game has a sequence of its own (exe+4E0030), led by two bytes of the members list (host.members): at 1 it goes dark, shows the round's board and waits as many
        seconds as the rule 1965982F says; at 4 it brings the dead back, at 0 they appear. Times as in a video of Trials (October 2016): dark 2.5 s after the point, everybody back 7.5 s later. The game itself needs the rule's seconds and one more before it listens to the 4."""
        d = s.__dict__; down = d.setdefault("down", set()); limit = int(os.environ.get("D1_ROUND_S") or (s.rule.get("rounds") or {}).get("time_limit_s") or 120)
        if not s.rule.get("rounds"): return
        f = os.path.join(os.environ.get("D1_USER") or ".", "down.txt")          # for tests: seat numbers in it count as down
        if os.path.exists(f):
            with open(f) as h: down |= {int(x) for x in h.read().split()}; s.score()
            os.remove(f); s.log(f"   GAME: down by hand: {down}")
        now = time.time(); step, at = d.get("step", (0, 0)); teams = {h.team for h in s.seats.values()}; began = d.setdefault("round_since", s.began or now)
        # Who finished loading while the round was already on has not appeared yet and plays from the next round: neither alive nor to be called.
        waits = {n for n, h in s.seats.items() if not h.playing or getattr(h, "loaded", 0) > began and n not in d.get("here", ())}; up = {h.team for n, h in s.seats.items() if n not in down and n not in waits}
        def go(n, wait=0): d["step"] = (n, now + wait)
        # One team by itself: no clock runs. Is there somebody to play against again, on the map and not just on the way, a new round starts for all; if nobody comes the match is over. Before (25 Dec 2026) a bot
        # went on alone for 40 minutes, and whoever joined it was called to a round that had begun without them, every 4.5 seconds.
        ready = {h.team for h in s.seats.values() if h.playing}
        if step == 0 and len(ready) < 2 and os.environ.get("D1_ROUND_S"):        # tests by oneself: rounds of that many seconds
            if s.phase == PLAY and now - began > limit: s.log("   GAME: a test's round is over"); go(2)
            return
        if step == 0 and len(ready) < 2:
            d["round_since"] = now; since = d.setdefault("alone", now); d["check"] = None
            if s.phase == PLAY and now - since > ALONE and len(teams) < 2: s.log("   GAME: nobody to play against any more, the match is over"); d["alone"] = now; s.go(RESULTS)
            return
        if step == 0 and d.pop("alone", None): s.log("   GAME: somebody to play against again"); go(2, 5); d["won"] = None; d["calls"] = 0; return      # 5: a console appears on the map some seconds after it has loaded it
        if d.get("check") and now >= d["check"]:                                 # a console that was late still stands before the board: once more for it
            late = [n for n, h in s.seats.items() if n not in waits and n not in d.get("here", ())]
            if d.get("anew", (0, 0))[1] == 4: d["anew"] = (d["gen"], 0); d["check"] = now + 3; s.met()
            elif late and step == 0 and d.get("calls", 0) < 4: d["calls"] = d.get("calls", 0) + 1; s.log(f"   GAME: seats {late} are not back yet, calling them again"); d["anew"] = (d["gen"], 4); d["check"] = now + 1.5; s.met()
            else: d["check"] = None
        if step == 0:
            if d.get("says") and now >= d["says"]: d["says"] = 0; s.who_leads()
            for t in teams:
                mine = [n for n, h in s.seats.items() if h.team == t and n not in waits]; left = [n for n in mine if n not in down]
                if len(mine) > 1 and len(left) == 1 and t not in d.setdefault("last", set()): d["last"].add(t); s.tell(LAST, left[0])
            late = now - began > limit
            if len(teams) > 1 and len(up) < len(teams): s.set(s.wiper(), wipe(1, 1, s.stamp(), DOWN)); s.log("   GAME: a team is down"); go(1, DOWN)
            elif len(teams) > 1 and late and s.tie and not s.over: s.overtime(now)
            elif len(teams) > 1 and late and s.over and not d.get("asked") and now - s.over > OVERTIME - 5: d["asked"] = 1; d["stand"] = None; threading.Thread(target=s.follow, args=(d.get("rounds", 0),), daemon=True).start()
            elif len(teams) > 1 and late and OVERTIME < now - s.over < OVERTIME + NEAREST_WITHIN and d.get("stand") is None: pass      # the answers are on their way. Until 28 Dec 2026 they were asked for only between the 26th and the 30th second: a server that did not get its turn in these four seconds had none, and it was nobody's round
            elif len(teams) > 1 and late and now - s.over > OVERTIME and (t := s.nearest(teams)) is not None: s.clinch(t, now, CLOSEST)
            elif len(teams) > 1 and late and now - s.over > OVERTIME: d["won"] = None; s.score(); s.tell(ROUND_TIED); s.music(s.STING); s.log("   GAME: the round's time is up, nobody's round"); go(2)
        elif step == 1 and len(up) == len(teams): s.set(s.wiper(), wipe(1, 1)); s.log("   GAME: back on their feet, the round goes on"); go(0)
        elif now < at: return
        elif step == 1:
            last = any(s.points[t] + 1 >= (s.rule["rounds"].get("wins_needed") or 1e9) for t in up)      # the round that ends the match has "Game over", which came one millisecond after this
            if not last: s.music(s.STING); [s.tell(WIPED, team=t) for t in teams - up]
            d["won"] = None; up or s.tell(ROUND_TIED)      # both teams down: nobody's round
            for t in up: d["won"] = t; s.points[t] += 1; s.log(f"   GAME: round to team {t}, {s.points}")
            s.set(s.wiper(), wipe(1, 1)); s.still(limit, now); s.score(); go(2, 2.5)
        elif step == 2:
            d["gen"] = d.get("gen", 0) + d.get("bump", 0) & 255; d["anew"] = (d["gen"], 1); s.met(); s.due = {}; s.coming.clear(); s.standing.clear(); s.log("   GAME: everybody back to the start"); go(3, 1); s.over = 0
            d["asked"] = 0; d["stand"] = {}; s.rules.pop(fnv("d1_near"), None)
            for k in s.tie: s.placed.get(k) and s.place(k, False)
            if s.tie and s.placed.get(s.tie[0]): s.log(f"   GAME: zone {s.tie[0][2]} is gone")
            for k in [k for k in s.values if k[1] == OBJECT and k in s.special + s.heavy]: s.place(k, False)
            s.empty = set()
        elif step == 3: d["lists"] = d.get("lists", 0) + 2 * d.get("bump", 0); go(4, SHOWN + 0.7)
        elif step == 4:
            down.clear(); s.score(); d["round_since"] = now; s.set(s.life, lifetime(PLAY, d.get("rules", {})))
            for n, h in s.seats.items(): s.set(s.players[n], s.record(n, h))
            d["rounds"] = d.get("rounds", 0) + 1; s.ring(); s.log(f"   GAME: round {d['rounds'] + 1}, sides {'changed' if d['rounds'] & 1 else 'as at first'}"); d["anew"] = (d["gen"], 4); s.met(); go(5, 2)
        elif step == 5: d["anew"] = (d["gen"], 0); s.met(); d["round_since"] = now; s.set(s.timer, timer(limit, s.stamp())); [x.update(before={k: x.get(k, 0) for k in ("kills", "deaths", "revives")}) for x in s.stats.values()]; s.score(); s.stock(); s.log("   GAME: a new round"); d["last"] = set(); s.music(s.INTRO); d["says"] = now + 3; d["here"] = set(); d["calls"] = 0; d["check"] = now + 3; go(0)
    def still(s, limit, now):
        """The round's clock stops where it is."""
        s.set(s.timer, timer(max(0, OVERTIME - (now - s.over) if s.over else limit - (now - s.__dict__.get("round_since", now))), s.stamp(), 0))
    def overtime(s, now):
        """The time is up and both teams stand: thirty seconds more, and the zone in the middle of the map. Who takes it has the round; so has, as ever, who is left standing.
        When these are over too, the team with the player nearest to the zone gets it (nearest())."""
        s.over = now; s.tell(SUDDEN); s.music(s.FINALE, True); s.set(s.timer, timer(OVERTIME, s.stamp()))
        for i, k in enumerate(s.tie): s.place(k, orders=() if i else [command("zone", 0)])
        s.rules[fnv("d1_near")] = 1; s.set(s.life, lifetime(PLAY, s.rules))      # from now on the consoles write down where they stand (shim/src/eyes.rs)
        s.log("   GAME: overtime")
        s.log(f"   GAME: zone {s.tie[0][2]} place 0 is nobody's")
    def clinched(s, host, raw):
        """Overtime's zone is taken: the round is over. The console that runs the map's things tells it and stands first; whoever is named after it took the zone (Project Tiger, docs/activity/pvp/objective-objects.md)."""
        with s.lock:
            d = s.__dict__; now = time.time()
            if s.phase != PLAY or not s.over or d.get("step", (0, 0))[0]: return
            n = [n for _, n in s.who(raw)] if raw is not None else []; n = n[1:] if n[:1] == [host.seat] else n; took = {s.seats[x].team for x in n}; s.log(f"   GAME: the zone of overtime, by {n}; message {bytes(raw or b'').hex()}")
            if len(took) != 1: return
            s.clinch(took.pop(), now)
    def clinch(s, t, now, line=(ALPHA_WINS, ALPHA_WINS + 1)):
        """Overtime is decided: the round is team t's."""
        d = s.__dict__; d["won"] = t; s.points[t] += 1; s.log(f"   GAME: round to team {t}, {s.points}"); s.still(0, now); t in (0, 1) and s.tell(line[t], team=t); s.music(s.STING); s.score(); d["step"] = (2, now + 2.5)
    def follow(s, which):
        """The last seconds of an overtime: where everybody is, twice a second, so that the last answer counts and not the only one. (Asked for once, 1.2 s before the end, the first answer came more than 3.7 s later in a match of four, 28 Dec 2026.)"""
        while s.over and s.phase == PLAY and s.__dict__.get("rounds", 0) == which and not s.__dict__.get("step", (0, 0))[0]:
            t = time.time()
            try: s.whereabouts(which)
            except Exception as e: s.log(f"   GAME: where they stand is not known: {e!r}")
            time.time() - t > 1 and s.log(f"   GAME: {time.time() - t:.1f} s until all had said where they stand"); time.sleep(.5)
    def whereabouts(s, which=0):
        """Asks every console's own server where its player stands. No message of the game tells the match's host: the reports of a player (0x80802C30) have no place in them."""
        o = {}; here = {((int.from_bytes(h.join[0x20:0x28][::-1], "big") >> 32) & 0xFFFF) + 1: n for n, h in list(s.seats.items())}
        for c, a in [(near.ME, near.standing()), *near.others("standing")]:
            try: x = [float(v) for v in a.split()]
            except ValueError: continue
            if c in here and len(x) == 3 and all(map(math.isfinite, x)): o[here[c]] = x
        if s.over and s.__dict__.get("rounds", 0) == which: s.__dict__["stand"] = o      # a late answer is not the next round's
    def nearest(s, teams):
        """The team of the living player nearest to the zone; None if the place of one of them is not known, or if two teams are equally near."""
        d, o = s.__dict__, s.__dict__.get("stand") or {}; alive = [n for n, h in s.seats.items() if h.playing and n not in d.get("down", ())]; names_ = {k: x for x, k in named(s.recs, s.world).items()}
        at = (load("places.json").get(s.world, {}).get(names_.get(s.tie[0])) or [None])[0] if s.tie else None; far = {n: math.dist(o[n], at) for n in alive if at and n in o}; s.log(f"   GAME: metres to the zone: { {n: round(x, 1) for n, x in far.items()} }, alive {alive}")
        if not alive or len(far) < len(alive): return None
        best = sorted((min(x for n, x in far.items() if s.seats[n].team == t), t) for t in teams if any(s.seats[n].team == t for n in far)); return best[0][1] if len(best) == 1 or best[1][0] - best[0][0] > .05 else None
    def who_leads(s):
        """Three seconds into every round but the first: "Alpha is in the lead", or "The match is tied", in the feed and by voice; with a match point that is said instead.
        Elimination of 11 May 2016 (youtube d410GIPhzIs, 1:09, 1:43, 2:29) and of 11 Aug 2016 (mc8yIc8ocZI, 1:11, tied at 2:04). Missing until 29 Dec 2026."""
        p = sorted(((x, t) for t, x in s.points.items()), reverse=True)
        if s.point() or len(p) < 2: return
        s.tell(LEVEL) if p[0][0] == p[1][0] else s.tell(LEADS, team=p[0][1])
    def point(s):
        """A round begins that may be the last one: "Match point", for one team or for both."""
        w = (s.rule.get("rounds") or {}).get("wins_needed") or 99; at = [t for t, p in s.points.items() if p == w - 1]
        s.music(s.INTRO)      # as every round. Until 28 Dec 2026 a match point had the end's music from its first second on: for a whole round at 4:0 (the user: that one belongs to the overtime)
        if len(at) == 1: s.tell(POINT, team=at[0])
        elif at: s.tell(POINT_BOTH)
        return bool(at)
    def reset(s):
        """The players' own reports as a wipe hands them back: may spawn, has spawned and so on at 0. The console then fills them in again, and so starts anew."""
        o = {}
        for n, h in s.seats.items():
            m = h.seen.get(s.players[n]) if isinstance(getattr(h, "seen", None), dict) else None
            if m: m = bytearray(m); m[8:16] = bytes(8); o[s.players[n]] = (0x80802C30, m)
        return o
    def ring(s):
        """d1_flip: the teams change sides every round, as in the real mode (shim/src/sides.rs).
        Tell the consoles that a round begins, with a rule of our own the shim looks for (shim/src/april.rs): everybody starts it with special ammo, as in April 2016."""
        if not s.rule.get("bare"): s.__dict__.setdefault("rules", {})[fnv("d1_round")] = int(time.time()) & 0xFFFFFF      # Inferno gives no special ammo at the start of a life
        s.rules[fnv("d1_flip")] = s.__dict__.get("rounds", 0) & 1; s.rules[fnv("d1_first")] = int(s.__dict__.get("rounds", 0) == 0); s.set(s.life, lifetime(s.phase, s.rules))
    def wiper(s): return next((r[:3] for r in s.recs if r[0] == s.group and r[1] == 34), None)
    def tell(s, number, seat=None, team=None, kind=0x80800C87, more=(), to=None):
        """An event from the server to every console, about nobody, a player or a team: a line in the feed and the announcer's voice."""
        s.told["events"] = s.told.get("events", 0) + 1; s.log(f"   GAME: event {number}{'' if seat is None else f', seat {seat}'}{'' if team is None else f', team {team}'}")
        if seat is not None: kind, more = 0x80800854, [(0x18, "40s", whole(s.seats[seat]))]
        if team is not None: kind, more = kind if kind != 0x80800C87 else 0x80800DD4, [(0x18, "b", TEAM0 + team if getattr(s, "KEY", None) is None else s.KEY)]
        for h in [h for n, h in list(s.seats.items()) if to is None or n in to]: h.say(18, 0x8080097D, event(number, near.HOST_ID, s.told["events"], kind, more))
    COMING = 15                                         # seconds before a crate opens in which everybody sees where, with a clock; counted in videos of 2016
    rides = {}      # Combined Arms: record of a vehicle that is there -> (kind, which)
    RIDES = {"interceptors": (60, 1668, 2063), "pikes": (30, 697, 645), "turrets": (0, 0, 0)}; CALLED = 10      # seconds until the next one (interceptor_respawn_time 372df1d9, pike_respawn_time 5677846b in the game's own table; nothing is known for turrets: they do not come back), "Inbound!", "Online!" or "Deployed!", and how long before it that is said (youtube MUsLRMoDqcs, Oct 2016, 10:15 and 10:05, 8:23 and 8:13 on the clock)
    def garage(s):
        """Combined Arms: what one drives stands there from the start (the same video, 11:58 on the clock): at each side one Interceptor and two Pikes, and the map's turrets."""
        s.rides, s.wrecks = {}, []
        if "Combined Arms" not in str(s.rule.get("name")): return
        s.garages = named(s.recs, s.world)
        for x, k in s.garages.items():
            w, _, i = x.partition("["); kind = w.removesuffix("_init")
            if kind in s.RIDES and not w.endswith("_respawn"): i = int(i[:-1]); s.rides[k] = (kind, i); s.place(k, spot=i)
        s.log(f"   GAME: {len(s.rides)} vehicles and turrets")
    def wrecked(s, k):
        kind, i = s.rides.pop(k); s.standing.discard(k); s.empty = s.empty | {k}; t = s.RIDES[kind][0]; s.log(f"   GAME: {kind} {i} is gone"); t and s.wrecks.append([time.time() + t, kind, i, False])
    def rides_due(s):
        now = time.time(); say = set()
        for w in list(s.wrecks):
            t, kind, i, told = w; _, inbound, there = s.RIDES[kind]
            if now >= t: s.wrecks.remove(w); k = s.garages.get(f"{kind}_respawn[{i}]"); k and (s.rides.__setitem__(k, (kind, i)), s.__setattr__('empty', s.empty - {k}), s.place(k, spot=i), say.add(there))
            elif now >= t - s.CALLED and not told: w[3] = True; say.add(inbound)
        for e in sorted(say): s.tell(e)
    def crates_due(s):
        """The crates whose time has come. First they stand there shut, with their clock running, then they open: put down anew, for one that had a clock stays an outline of light and then nothing at all."""
        now = time.time(); heavy = set(); called = s.__dict__.setdefault("called", set()); end = s.began + s.rule["time"] - 1 if s.began and s.rule["time"] and not s.rule.get("rounds") else 1e18      # nobody is called to a crate that opens when all is over (a match of five minutes)
        for k, x in list(s.due.items()):
            big = k in s.heavy
            if now >= x: del s.due[k]; s.coming.discard(k); s.standing.discard(k); s.empty = s.empty - {k}; s.place(k, orders=[command("use", EMPTY, 255, -1, 2)]); s.log(f"   GAME: {'heavy' if big else 'special'} ammo {k[2]} is there"); big and x < end and heavy.add(1202); big and s.later(k, x)
            elif k in s.coming:
                if now >= x - s.COMING and k in called: called.discard(k); s.log(f"   GAME: special ammo {k[2]} is coming")
            elif now >= x - s.COMING or not big and (k not in s.empty or x - now < s.rule.get("special_again", 45 if s.rule.get("rounds") else SPECIAL[1]) - 5):      # special ammo stands there shut all the time, five seconds after it was emptied again; the game itself shows its clock only to those who are near (Elimination of 11 May 2016, d410GIPhzIs, 0:29; Clash of 30 Apr 2016, 1NzEBVcAKD8, 4:44). Until 29 Dec 2026 nothing was there. Heavy ammo with these orders is seen from everywhere, so it waits for its last 15 seconds
                early = now < x - s.COMING; called.discard(k); early and called.add(k); s.coming.add(k); s.standing.discard(k); s.empty = s.empty - {k}; s.log(f"   GAME: {'heavy' if big else 'special'} ammo {k[2]} {'stands there shut' if early else 'is coming'}"); s.place(k, orders=[command("wait", x - now, s.stamp()), command("use", EMPTY, 255, -1, 1)]); big and x < end and heavy.add(1797)
        for e in heavy: s.tell(e)
    def later(s, k, x):
        """Heavy ammo that comes more than once (Mayhem every 90 seconds, long matches every five minutes) keeps to the clock, taken or not."""
        n = s.__dict__.setdefault("drops", {}); n[k] = n.get(k, 0) + 1; every = s.rule.get("heavy_every", 300)
        if not s.rule.get("rounds") and n[k] < s.rule.get("heavy_times", 1) and (not s.rule["time"] or x + every < s.began + s.rule["time"]): s.due[k] = x + every
    WARN = ((300, 1794), (60, 2772), (30, 1337), (10, 190)); BLOWOUT = {1794: 3368, 1337: 1760, 190: 235}; NARROW = {1337: 1873, 190: 2227}      # the game's names for the others: .._remaining_blowout (one line for the leaders, one for the rest) and .._remaining_close (found by their hashes, 27 Dec 2026)
    def close(s):
        """Is it a close game? As the game's own table counts it."""
        p = sorted(s.points.values(), reverse=True); return len(p) > 1 and p[0] - p[1] <= CLOSE.get(family(s.rule.get("name")), 500) * s.times()
    def warn(s):
        """Five minutes, one minute, thirty and ten seconds left. A blowout: twice the others' points or more (blowout_multiplier, 2 in all modes)."""
        if not s.rule["time"] or s.rule.get("rounds") or s.told.get("mercy"): return
        left = s.rule["time"] - (time.time() - s.began)
        for t, e in s.WARN:
            if left <= t < s.rule["time"] and e not in s.told:
                s.told[e] = 1; top = sorted(((p, x) for x, p in s.points.items()), reverse=True); far = len(top) > 1 and not s.close() and top[0][0] >= 2 * top[1][0] and e in s.BLOWOUT
                if left > t - 3: s.tell(s.BLOWOUT[e], team=top[0][1]) if far else s.tell(s.NARROW.get(e, e) if s.close() else e)
    INTRO, STING, FINALE = 1, 2, 3
    def music(s, piece, close=None):
        """The match's music, one of the map's things (pvp_music.pvp_music_sequence, kind 5): when it starts, and three choices, each a mask of one bit: the piece (round_intro, round_complete, end_music_begin), a faction (all alike), and whether the game is close.
        It plays nothing until a piece is chosen; another choice moves on what plays. Layout and moments: Project Tiger, docs/activity/pvp/match-lifecycle.md 5.1 (GPL-2.0-or-later). D1_MUSIC=0: none."""
        if os.environ.get("D1_MUSIC") == "0" or not s.song or s.__dict__.get("piece") == piece: return
        c = 0 if piece == s.INTRO else 1 << (s.close() if close is None else close); s.__dict__["piece"] = piece; v = bytearray(32); put(v, 0, "iB3xi3I", max(0, s.stamp() - 1), 1, 3, 1 << piece, 0, c); put(v, 24, "IBxh", EMPTY, 255, -1); s.set(s.song, (0x808029A1, v)); s.log(f"   GAME: music {piece}, close: {c == 2}")
    def finale(s):
        """The last minute, or somebody has 80 % of the points: the end's music. In rounds it comes with the overtime alone (overtime())."""
        if s.rule.get("rounds") or s.__dict__.get("piece") != s.INTRO: return
        t, goal = s.rule["time"], s.rule["score"]
        if t and t > 65 and time.time() - s.began >= t - 60 or goal and max(s.points.values(), default=0) >= .8 * goal: s.music(s.FINALE)
    def stock(s):
        """When each ammo crate comes. In rounds: 30 seconds in, 45 after a pickup. Heavy in one round of a match alone, the first after a team has won three (Destinypedia, players' guides of 2015), 17 s into it (the game's own table 0x80B1A06E; clock 1:43 in Elimination of 11 May 2016)."""
        a = s.rule["ammo"]; t = time.time(); rounds = s.rule.get("rounds"); s.garage()
        if a in ("all", "no heavy"): s.due.update((k, t + s.rule.get("special", 30 if rounds else SPECIAL[0])) for k in s.special)
        big = not rounds or max(s.points.values(), default=0) >= 3 and not s.__dict__.get("heavy_round")
        big = big and s.rule.get("heavy_times", 1) > 0      # Inferno has none
        if a in ("all", "no special") and big: s.due.update((k, t + s.rule.get("heavy", 17 if rounds else HEAVY[0])) for k in s.heavy)
        if a in ("all", "no special") and big and rounds: s.__dict__["heavy_round"] = True; s.log("   GAME: the heavy round")
    def message(s, host):
        """The next message for this console, or None: everything until it answers, then changes, or just the time. The game's match clock moves only with these stamps, so they go out steadily."""
        with s.lock:
            now = s.changed
            gen = s.__dict__.get("gen", 0); again = getattr(host, "lists", 0) < s.__dict__.get("lists", 0) and time.time() - getattr(host, "asked", 0) > 1.4      # the whole list anew, twice after a wipe, as the real servers did
            if again: host.lists = getattr(host, "lists", 0) + 1
            if not host.playing or again: host.asked = time.time(); host.sent = now; return frame([r for r in s.recs if r[:3] == s.life] + [r for r in s.recs if r[:3] != s.life], {k: v for k, (v, _) in s.values.items()}, s.stamp(), 1, s.grant(host), gen, s.reset() if again else {})
            due = getattr(host, "arrived", None)      # in another area of the Tower: what belongs there was sent before the console had it, and was dropped. Everything once more, twice
            if due and time.time() >= due[0]: host.arrived = due[1:]; host.sent = now; return frame([r for r in s.recs if r[:3] == s.life] + [r for r in s.recs if r[:3] != s.life], {k: v for k, (v, _) in s.values.items()}, s.stamp(), 1, s.grant(host), gen)
            if host.seat == s.holder and getattr(host, "granted", s.words) != s.words: host.granted = s.words; host.sent = now; return frame([r for r in s.recs if r[:3] == s.life] + [r for r in s.recs if r[:3] != s.life], {k: v for k, (v, _) in s.values.items()}, s.stamp(), 1, s.grant(host), gen)
            new = [r for r in s.recs if r[:3] in s.values and s.values[r[:3]][1] > host.sent]
            if new: host.sent = now; return frame(new, {k: v for k, (v, _) in s.values.items()}, s.stamp(), 0, None, gen)
            if time.time() - host.last > 0.08: return frame([], {}, s.stamp(), 0, None, gen)
# The people of the Tower as the real servers sent them (four recorded visits; the table is Project Tiger's, server/data/tower.tsv): a squad says only how many it has, its named members who is there, and a record of kind 40 what each one does.
# SOMEBODY, one nameless body a squad, was the way until 27 Dec 2026; the four squads that walk about still have it.
SOMEBODY = bytes.fromhex("c59d1c81ff00ffffc59d1c81ff00ffff0000000000000000000000000000000000000000000000000000000001000000010000000000000000000000000000000000000002000000c59d1c81c59d1c81c59d1c81ff00ffffc59d1c81ff00ffff0000000000000000000000000000000000000000ff000000c59d1c81")
NOTHING = 0x811C9DC5
def tower(now=None):
    """{record: (tag, value)} for the Tower's people. Xur from Friday to Sunday, from reset to reset, each week at another of his six places. With D1_SOCIAL=1 the people of the Reef and the Iron Temple too (folk.py), and the Reef is Xur's seventh place."""
    import folk, resets; now = resets.game(now); o = {}; six = []; squad = bytearray(SOMEBODY); struct.pack_into("<i", squad, 0x30, 0); state = lambda a, b: struct.pack("<IIII8I", a, b, 1, 0, *[NOTHING] * 8)
    def body(does):
        """One person: there (+0), placed (+6), and with `does` at work (+44). The other parts (signals +8, orders +176, drops +2240) are left out: filled with zeros they made the game stop while loading (27 Dec 2026)."""
        m = bytearray(2312); struct.pack_into("<i", m, 0, 1); m[6] = 1
        if does:
            struct.pack_into("<i4xi6I", m, 0x2C, 1, 1, does, *[NOTHING] * 5); m[0x50:0x58] = bytes.fromhex("c59d1c81ff00ffff"); struct.pack_into("<i", m, 0x58, -1)
            for k in range(4): struct.pack_into("<I", m, 0x60 + 20 * k, NOTHING)
        return bytes(m), {8, 176, 2240} if does else {8, 44, 176, 2240}
    if not os.path.exists(f := os.path.join(HERE, "data", "tower.tsv")): return o      # not everybody has the table (tools/data.py): then the Tower is empty
    for r in folk.lines(f) + (folk.lines(folk.FILE) if folk.on() else []):
        n = lambda x: int(r[x], 0)
        if r[0] == "squad": struct.pack_into("<i", squad, 0x2C, n(3)); o[n(1), 1, n(2)] = 0x8080071E, bytes(squad)
        elif r[0] == "member": o[n(1), 2, n(3)] = 0x80800868, *body(0 if r[4] == "-" else n(4))
        elif r[0] == "performance": o[n(1), 40, n(2)] = 0x80800556, state(n(3), n(4))
        elif r[0] == "walker": o[n(1), 1, n(2)] = 0x8080071E, SOMEBODY
        elif r[0] == "xur": six.append((n(1), n(3), n(4), n(5), n(6), n(7)))
    if six and weekend(now): g, m, w, a, b, c = six[int((now - 86400 - 32400) // 604800) % len(six)]; o[g, 2, m] = 0x80800868, *body(c); o[g, 40, w] = 0x80800556, state(a, b)
    return o
def weekend(now=None): t = time.gmtime((now or time.time()) - 9 * 3600); return t.tm_wday in (4, 5)
class Place(Game):
    """Somewhere without a match, like the Lighthouse: everybody is there, nothing begins and nothing ends."""
    def __init__(s, recs, areas, rule, log, world=""):
        Game.__init__(s, recs, areas, dict(rule, teams=0, rounds=None, time=None, score=None, points={}), log, world); s.players = s.players or [None] * 9; s.phase = PLAY; s.began = time.time(); s.set(s.life, lifetime(PLAY)); import folk as life; folk = {k: v for k, v in tower().items() if k in {r[:3] for r in s.recs}} if world.startswith("city_tower") or life.on() else {}
        if folk and life.on(): s.moves = life.Life({r[:3] for r in s.recs}, s.stamp); folk.update(s.moves.step())      # before anybody comes: a walker told once standing and then walking would be two
        if life.on(): folk.update(life.doors({r[:3] for r in s.recs}))
        for k, v in folk.items(): s.set(k, v)
        log(f"   PLACE: {world}, no match here; {sum(k[1] == 2 for k in folk)} of its people")
    def record(s, n, h):
        """Here a player has no team (-1), and the record follows what the player's own console says of it: the area, may spawn, has spawned. It lets nobody appear before both name the same team (Project Tiger, row_encoders.rs mirror_player_state)."""
        tag, v = player(h.join, 0); m = getattr(h, "said", None); put(v, 0x38, "i", struct.unpack_from("<i", m, 0x38)[0] if m else -1); v[0x49] = s.KEY
        if m: v[0:4] = m[0:4]; v[8:13] = m[8:13]; v[0x48] = v[0x48] & ~1 | m[9] & 1; v[8] = v[9] = 1
        return tag, v
    KEY = 0      # key(): everybody here is a friend of everybody, and of the people who stand here
    moves = None      # what walks and flies here (folk.Life); None without D1_SOCIAL
    def tick(s):
        if not s.seats: return
        with s.lock:
            if s.moves:
                for k, v in s.moves.step(): s.set(k, v)
            for n, h in list(s.seats.items()):
                m = h.seen.get(s.players[n])
                if m and getattr(h, "said", None) and h.said[:4] != bytes(m[:4]): s.log(f"   PLACE: seat {n} goes from area {h.said[0]} to {m[0]}"); h.arrived = (time.time() + .3, time.time() + 2.5)
                if m and getattr(h, "said", None) != bytes(m): h.said = bytes(m); s.log(f"   PLACE: seat {n} says {h.said.rstrip(bytes(1)).hex(' ', 4)}"); s.set(s.players[n], s.record(n, h))
    def go(s, phase): pass
    def heard(s, host, names, m, p):
        """Nothing counts here but the chest at the end of the Lighthouse (career.py): the map has it, and the console of whoever opens it tells."""
        import career
        if career.BOX in names and "mercury_social" in s.world: career.box(int.from_bytes(host.join[0x20:0x28], "little"), s.log)
    def score(s): pass
