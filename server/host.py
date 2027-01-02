# SPDX-License-Identifier: GPL-2.0-or-later
"""The Activity Host: the server a match runs on. The game asks for one (0x06), looks up where it is (0x10), opens a second connection and joins.
Messages from the game come in 0x08, ours go out in 0x09; each has a number (see NAMES) and a body packed by schema.py.
Offsets and rules from the reference project (ps4/design/activity-host.md, activity-launch.md, crates/d1-activity-host, GPL-2.0-or-later); this is a rewrite."""
import os, random, socket, struct, threading, time
import near, schema, match, beyond, lineup
HERE = os.path.dirname(os.path.abspath(__file__)); HOST_ID = near.HOST_ID; EMPTY = 0x811C9DC5   # hash of ""
REQUEST, JOIN, RESULT, STATE, SLOTS, MEMBERS = 0x808009C5, 0x80800E98, 0x80800A58, 0x80800E76, 0x80800DEF, 0x808009ED
NAMES = {42: "new generation", 24: "deletes object slots", 32: "lets an area go", 0: "object slots", 1: "activity state", 2: "world clock", 3: "join request", 4: "join result", 5: "match phase", 6: "senses", 11: "members", 12: "reserve a seat", 13: "release a seat", 14: "leaving", 15: "still here", 17: "send the state again",
    18: "incident", 19: "wants object slots", 20: "returns object slots", 21: "player state", 22: "player identity", 25: "abandons object slots", 26: "wants slots purged", 35: "connection trouble", 36: "members received", 45: "connection quality"}
def table(n):
    with open(os.path.join(HERE, "data", n), encoding="utf-8") as f: r = [l.rstrip("\n").split("\t") for l in f if l.strip() and not l.startswith("#")]
    return [dict(zip(r[0], x)) for x in r[1:]]
ACTIVITIES = {int(r["index"]): r for r in table("activities.tsv")}; WORLDS = {r["world"]: r for r in table("worlds.tsv")}
def put(m, at, fmt, *v): struct.pack_into("<" + fmt, m, at, *v)
def pool(mode, now=None):
    """The maps of a mode (data/pools.json). Trials has one a week, from Friday on; all others draw at random."""
    import json, resets; now = now or time.time() + resets.AHEAD
    with open(os.path.join(HERE, "data", "pools.json"), encoding="utf-8") as f: p = json.load(f)
    if mode == "Trials of Osiris" and (m := next((m for m, t in p.get("until", ()) if t > now), None)): return [m]      # maps until a certain moment, one after the other (the user, 30 Dec 2026: Last Exit until Friday, 1 January, noon, The Burning Shrine for the first weekend of version 1, from 8 January Last Exit for a week)
    if mode == "Trials of Osiris": l = p[mode]; return [l[int((now - 86400) // 604800) % len(l)]]
    l = p.get(mode) or p.get((mode or "").removeprefix("Iron Banner ")) or p["year2"]; knows = lambda m: os.path.exists(f := os.path.join(HERE, "data", "paths", ACTIVITIES[m]["world"] + ".nav")) and os.path.getsize(f) > 300000      # the test players find their way on maps they have learnt (tools/tour_maps.sh)
    l = [m for m in l if m not in p.get("resting", ())] or l; return [m for m in l if knows(m)] or l      # resting: maps taken out for a while. In a release there are no .nav files, so nobody is known to know anything: until 29 Dec 2026 the resting ones came back in there
def listed():
    """user/maps.txt: map numbers for the next matches, one after the other (tools/tour_maps.sh). -> the next, or None."""
    f = os.environ.get("D1_MAPS") or os.path.join(os.environ.get("D1_USER") or ".", "maps.txt")      # D1_MAPS: one list for several copies, whichever of them holds the match
    if not os.path.exists(f): return None
    with open(f) as h: l = h.read().split()
    with open(f, "w") as h: h.write(" ".join(l[1:]))
    return int(l[0]) if l else None
def bits(p): n = len(p) // 4; return struct.pack(f"<{n}I", *struct.unpack(f">{n}I", p))      # a set of object numbers as a console sends it, words of 32 bits with the highest first -> as in an image (schema.encode turns them round again). Seen in the log of 1 Jan 2027: only so are the numbers one run, 5 to 46, with 3 and 4 in the other message
def people(m, count, at):
    """A list of identities (machine, player, account, character, session player; 8 bytes each)."""
    return [bytes(m[at+40*i:at+40*i+40]) for i in range(max(0, min(struct.unpack_from("<i", m, count)[0], 20)))]
MIX = {"Inferno 6v6": (411, 412), "Inferno 3v3": (418, 419, 423), "Freelance 6v6": (400, 401, 408), "Freelance 3v3": (407, 410, 416)}      # lists that are no mode of their own: one of these for each match, by their texts in the game ("A mix of Inferno Control and Inferno Clash."). Until 29 Dec 2026 such a list was played as Skirmish by its bare name, Inferno with heavy ammo and all
THREES = ("Skirmish", "Elimination", "Salvage", "Doubles", "Trials", "3v3")      # the lists of three a side, by their names (as lineup.SMALL); Doubles too, because lineup.side() fills it with three
def sides(mode):
    """How many a side the list has that this match was searched in. 0: no list of the Crucible (343 to 369 of the table), or a private match (400 to 422), where people choose the sides."""
    return 0 if not 343 <= mode <= 369 else 3 if any(x in ACTIVITIES.get(mode, {}).get("name", "") for x in THREES) else 6
def modifier():
    """(the person, enemy | mine | both | off, the bots picked), from the same file the leader's game made the sides by (lineup.now); (0, "", []) without one."""
    try:
        with open(lineup.file("lineup.now")) as f: w = f.read().split()
        l = [int(x) for x in w[2].split(",") if x.isdigit()]; b = next((x[5:] for x in w[3:] if x.startswith("both=")), None); return int(w[0]), w[1] if b is None else "both", l if b is None else l + [int(x) for x in b.split(",") if x.isdigit()]      # both=: lineup.py dealt()
    except (OSError, ValueError, IndexError): return 0, "", []
class Match:
    """What the game asked for: activity (the mode) and, in a private match, the map, which is an activity of its own."""
    def __init__(s, body, log):
        s.born = int(time.time())      # when this place began, whole seconds, the same for everybody and as long as it lasts: the game makes the time of day of it, once round in an hour or two (Project Tiger, docs/activity/activity-host.md). In milliseconds and new with every message, two people had different skies (the user, 28 Dec 2026)
        n = struct.unpack_from(">H", body, 0x203)[0]; m, _, _ = schema.decode(REQUEST, body[0x205:0x205+n]); s.mode, _, s.map = struct.unpack_from("<hhh", m, 0xe)
        s.expected = people(m, 0x698, 0x6a0)                                                                               # everybody in the session: a seat is held for each
        s.chosen = bytes(m[0xc:0x98]); n = struct.unpack_from("<i", m, 0x14)[0]; s.options = dict(struct.unpack_from("<hh", m, 0x18 + 4 * i) for i in range(max(0, min(n, 32))))   # mode, map and the options of a private match
        s.side, s.how = sides(s.mode), modifier()      # for match.py gate(); before a mix becomes one of its modes, whose numbers are the private matches'
        mix = MIX.get(ACTIVITIES.get(s.mode, {}).get("name"))
        if mix: log(f"   MATCH: {ACTIVITIES[s.mode]['name']} ({s.mode}) is a mix"); s.mode = int(os.environ.get("D1_MIX") or random.choice(mix)); s.chosen = s.chosen[:2] + struct.pack("<h", s.mode) + s.chosen[4:]      # D1_MIX=412: always that one, for a test
        s.mode, s.chosen = beyond.strike(s.mode, s.chosen, log)      # a strike playlist: one of its strikes
        if s.map <= 0 and ACTIVITIES.get(s.mode, {}).get("world") not in WORLDS and not beyond.mapless(s.mode, ACTIVITIES.get(s.mode, {}), WORLDS):                                         # a playlist: the server picks the map from the mode's pool (D1_MAP=131 always that one)
            s.map = listed() or int(os.environ.get("D1_MAP") or random.choice(pool(ACTIVITIES.get(s.mode, {}).get("name")))); s.chosen = s.chosen[:6] + struct.pack("<h", s.map) + s.chosen[8:]
        a = ACTIVITIES.get(s.map if s.map > 0 else s.mode, {}); s.index = s.map if s.map > 0 else s.mode; w = WORLDS.get(a.get("world"), None); s.world = w
        log(f"   MATCH: {ACTIVITIES.get(s.mode, {}).get('name')} ({s.mode}) on {a.get('name')} ({s.index}), world {a.get('world')}" + ("" if w else ": WORLD NOT KNOWN") + f", options {s.options}")
        s.region = int(a.get("start_region", "0")) if a.get("start_region", "-").isdigit() else 0
        if str(a.get("world")).startswith("city_tower") and os.environ.get("D1_REGION"): s.region = int(os.environ["D1_REGION"])      # a test: 16 the hangar, 0 Tower North
        beyond.begin(s, a, w, log)
        if os.environ.get("D1_SOCIAL") == "1" and "social_observatory" in str(a.get("world")): s.region = 8      # the Iron Temple: everybody who stands there is in the second area, the first holds nobody (tools/socialdata.py)
        if str(a.get("world")).endswith("mercury_social"): s.region = 8      # the landing spot is in the second area; started in the first, nobody ever appears (26 Dec 2026)
    def state(s):
        m = bytearray(schema.SIZE[STATE][0]); w = s.world; m[0] = 1
        if w:
            n = int(w["bubble_count"]); put(m, 0x10, "I", n); m[0x14:0x14+n] = b"\xff" * n                                # areas of the map: 255 = not used
            for r in w["chosen"].split(","):
                if r.strip("-"): lo, _, hi = r.partition("-"); m[0x14+int(lo):0x15+int(hi or lo)] = bytes(int(hi or lo) - int(lo) + 1)   # 0 = used
            put(m, 0x5c, "I", int(w["private_checksum"], 16)); name = w["world"].encode(); m[0x688:0x688+len(name)] = name
        put(m, 0x54, "II", s.region, getattr(s, "spawn", EMPTY)); m[0x5f4:0x680] = s.chosen; put(m, 0x520, "Q", s.born); put(m, 0x680, "Hhi", s.index, s.mode, 0); return m
CURRENT = globals().get("CURRENT", [None])   # kept when this file is loaded again; the last match asked for
SLICES, BUNDLES = table("slice-sets.tsv"), table("bundles.tsv"); LIFETIME = 0x10; GO = 3
def records(world, region):
    """Every record the map's start area waits for: [(group, kind, number, has value A, has value B)]. The game drops a match message while one is missing."""
    if world.startswith("city_tower"):      # walked through from end to end: the records of all its areas (Project Tiger, tools/ps4_setup/d1-tower-npcs.py)
        return list(dict.fromkeys(r for x in SLICES if x["world"] == world and x.get("private_checksum") != "" for r in area(world, int(x["slice_set"]))))
    return area(world, region)
def area(world, region):
    r = next(x for x in SLICES if x["world"] == world and int(x["slice_set"]) == region); tags = [t for c in ("global", "authoritative", "private") for t in r[c].split(",") if t != "-"]; o = []
    for b in BUNDLES:
        if b["bundle_tag"] in tags and b["lookup_bubble"] in ("-1", r["bubble"]):
            for c in b["clients"].split(): k, n, ab = c.split(":"); o.append((int(b["group"], 16), int(k), int(n), ab[0] == "1", ab[1] == "1"))
    return list(dict.fromkeys(x for x in o if x[3] or x[4]))
GAMES = globals().get("GAMES", {})           # host id -> the match everybody on that host is in
def game_for(m, log):
    """The running match, or a new one when nobody is left in the old one."""
    g = GAMES.get(HOST_ID)
    if g is None or not g.seats or g.phase >= match.RESULTS or g.asked is not m:
        w = m.world; g = GAMES[HOST_ID] = (beyond.place(getattr(m, "index", m.mode), ACTIVITIES.get(getattr(m, "index", m.mode), {}), w["world"]) or (match.Place if ACTIVITIES.get(getattr(m, "index", m.mode), {}).get("type") == "ACTIVITY_TYPE_SOCIAL" else match.Game))(records(w["world"], m.region), int(w["bubble_count"]), match.rules(ACTIVITIES.get(m.mode, {}).get("name"), m.options), log, w["world"]); g.asked = m; g.hold(getattr(m, "expected", []))
    return g
class Host:
    """One game's connection to the host."""
    def __init__(s, talk): s.t, s.match, s.join, s.n, s.on, s.last, s.playing, s.gone = talk, CURRENT[0], None, 0, True, 0, False, 0; s.game, s.seat, s.team, s.told, s.sent = None, 0, 0, 0, 0; s.knows = 0
    def say(s, kind, tag, image, lead=False):
        p = schema.encode(tag, image, lead=lead)
        s.t.log(f"HOST -> {NAMES[kind]} ({kind}), {len(p)} bytes") if kind != 1 or not s.last else None
        s.t.send(struct.pack(">HIBQII", 9, s.n, 1, HOST_ID, kind, len(p)) + p); s.n += 1; s.last = time.time()
    def tower(s): return ((s.match.world or {}).get("world") or "").startswith("city_tower") or s.enemies()
    def enemies(s): return getattr(s.game, "WALKS", False)      # a place with the game's enemies (pve.py): its areas are walked like the Tower's
    key = 1; goal = None      # the number of the area change this console is at, and where it is going
    mirror = b""
    def walks(s, p):
        """Message 21: only what is new of where a console is (+0xB8) and goes (+0x158 its descriptor, +0x160 the area), the number of the change (+0x1F8) and how far it is (+0x1FA). One bit comes before everything (Project Tiger, d1-activity sensors/client_auth.rs)."""
        r = schema.Reader(p); m = bytearray(schema.SIZE[0x80800C56][0]); no = set(); s.mirror = bytearray(s.mirror or 3)
        try: r.take(1) and schema.walk(0x80800C56, m, 0, r, no)
        except (schema.Unknown, IndexError): return False      # its first one, of the session, says nothing about areas
        if 0x200 not in no: s.anew_ = (m[0x200], m[0x201]); beyond.ON and s.t.log(f"   seat {s.seat}: a new start, stage {m[0x200]}, number {m[0x201]}")
        if 0x208 not in no: s.goes = m[0x208]; beyond.ON and s.t.log(f"   seat {s.seat}: sent to an area, stage {s.goes}")
        if 0xB8 not in no: s.stands = struct.unpack_from("<i", m, 0xC0)[0]; s.stood = time.time(); s.stands < 0 and hasattr(s.game, "emptied") and s.game.emptied(s); beyond.ON and s.t.log(f"   seat {s.seat} stands in area {s.stands}")
        some = 0xB8 not in no or bool(no & {0x158, 0x1F8, 0x1F9, 0x1FA}) or any(m[0x158:0x1FB])      # is there anything about areas? 0xB8 is the name of the whole part AND of its first piece, the place: a report with only a new number was taken for none, and at the second wipe everybody waited for that number until the game gave up (31 Dec 2026)
        for o in (0x1F8, 0x1F9, 0x1FA):      # how far its area change is: with a numbered one every console waits until it has read the same three bytes of all the others (host.members)
            if some and o not in no: s.mirror[o - 0x1F8] = m[o]      # without the whole part its pieces are not named as missing
        if s.game and s.game.__dict__.get("ttok") and some and not {0x1F8, 0x1F9, 0x1FA} <= no: beyond.ON and s.t.log(f"   seat {s.seat}: area change {list(s.mirror)}"); s.game.met()
        if 0xB8 in no and not any(m[0x158:0x1FB]) and not no & {0x158, 0x1F8, 0x1F9, 0x1FA}: return False      # nothing about areas at all
        key = m[0x1F8] if 0x1F8 not in no and m[0x1F8] else s.key; goal = struct.unpack_from("<i", m, 0x160)[0] if 0x158 not in no else s.goal; new = (key, goal) != (s.key, s.goal); s.key, s.goal = key, goal; return new
    def keys(s):
        """How far from a console's present number the areas are listed. Seven of them fit. Until 27 Dec 2026 they were 1 to 7 for everybody: after the seventh change the way on was shut."""
        if s.enemies(): return range(0, 7)      # up to 29 areas: the change that is under way comes first
        return range(-1, 6) if min([h.key for h in (s.game.seats.values() if s.game else [s])]) > 1 else range(0, 7)
    def members(s):
        """Everybody in the match, each as they introduced themselves; the console that runs the map's things hosts the fight."""
        m = bytearray(schema.SIZE[MEMBERS][0]); seats = dict(s.game.seats) if s.game else {0: s}; first = s.game.holder if s.game and s.game.holder in seats else min(seats); mask = inside = 0
        put(m, 0x2e48, "I", s.match.region); put(m, 0x2e48 + 0xd8, "i", -1)                                                 # area records: this one; then the end
        held = dict(s.game.held) if s.game else {}
        for n, who in held.items(): at = 8 + 0x250 * n; m[at:at+0x28] = who                                                 # not here yet: only who they are. The session's host lets them come once they are listed
        for n, h in seats.items():
            j = h.join; at = 8 + 0x250 * n; m[at:at+0x28] = j[0x10:0x38]; m[at+0x28:at+0xe0] = j[0x38:0xf0]; mask |= 1 << n; inside |= h.playing << n
            if s.game and s.game.__dict__.get("ttok") and h.mirror: m[at+0x28+0x1F8:at+0x28+0x1FB] = h.mirror      # (Project Tiger, teleport.rs: "Waiting on PAH peer mask to synchronize transition" without it)
            m[0x2e48+0x38+n] = h.key if s.tower() else 1                                                                    # in this area since their first change
        if s.tower():      # the Tower's other areas: a console goes into one when it finds it here with the number of its own next change (Project Tiger, docs/activity/world-loading.md)
            for z, (area, off) in enumerate([(a, k) for k in s.keys() for a in (s.game.ways(s) if s.enemies() else (24, 16, 0, 8, 32)) if (a, k) != (s.match.region, 0)][:38]):
                at = 0x2e48 + 0xd8 * (z + 1); put(m, at, "i", area); m[at+0x38:at+0x38+20] = bytes((seats[n].key if n in seats else 1) + off & 255 for n in range(20))      # each console has numbers of its own: two people do not walk about equally much
            put(m, 0x2e48 + 0xd8 * (z + 2), "i", -1)
        if s.game and s.game.__dict__.get("move"): q, a, _ = s.game.move; m[0x5010] = q; m[0x5014] = s.game.__dict__.get("ttok", 0); put(m, 0x5018, "iI", a, s.game.spawn(a))      # the server sends everybody to another area (mission.py)
        g, w = s.game.__dict__.get("anew", (0, 0)) if s.game else (0, 0); m[0x5008], m[0x5009] = g, w                              # everybody back to the start (exe+4E0030): 1 = go dark and clear up, 4 = bring them back, 0 = nothing
        s.told += 1; put(m, 0, "I", s.told); m[0x5020:0x5028] = seats[first].join[0x10:0x18]; put(m, 0x5028, "III", mask, mask | sum(1 << n for n in held), inside); return m
    def raw(s, kind, p, tell=True):
        if tell: s.t.log(f"HOST -> {NAMES[kind]} ({kind}), {len(p)} bytes")
        s.t.send(struct.pack(">HIBQII", 9, s.n, 1, HOST_ID, kind, len(p)) + p); s.n += 1; s.last = time.time()
    def everything(s, first):
        s.say(2, 0x80800DC1, bytearray(struct.pack("<If", 1, 1000 / 30)))    # the world's clock runs, a tick every 1/30 s; without this the match timer stands still
        s.say(0, SLOTS, s.game.numbers(s) if first and s.game else bytes(0x600)); s.say(1, STATE, s.match.state()); s.say(11, MEMBERS, s.members(), True)
    out = False
    def dismiss(s):
        """A bot too many: its seat is free at once and its connection is ended. That is the one it has to this match, not the one to its own server (near.py)."""
        s.out = True; s.end()
        try: s.t.c.shutdown(socket.SHUT_RDWR)
        except (OSError, AttributeError): pass
    def hear(s, kind, p):
        if s.out: return      # what was still on its way: the seat may be somebody else's by now
        if kind == 3:
            s.join, _, _ = schema.decode(JOIN, p); s.t.log(f'   introduces itself: {bytes(s.join[:0x100]).hex()}'); r = bytearray(schema.SIZE[RESULT][0]); r[:0x100] = s.join; put(r, 8, "Q", HOST_ID); sid = b"d1-xb1"; r[0x101:0x101+len(sid)] = sid
            put(r, 0x196, "HH", 10000, 2000);   # patience and "still here" interval, ms
            i = getattr(s.match, "index", -1)
            if beyond.closed(i, ACTIVITIES.get(i, {}), (s.match.world or {}).get("world")): r[0x100] = 1; s.say(4, RESULT, r); s.join = None; return s.t.log(f"   NOT READY: activity {i} is not built yet, sent back to orbit")
            if s.match.world: s.game = game_for(s.match, s.t.log)
            if most := beyond.full(getattr(s.match, "index", -1), s.game, bytes(s.join[0x20:0x28])): r[0x100] = 1; s.game = None; s.say(4, RESULT, r); s.join = None; return s.t.log(f"   NOT LET IN: activity {s.match.index} is for {most} at most")
            if s.game and beyond.enemies(s.game) and not beyond.fit(bytes(s.join[0x20:0x28]), s.t.log): r[0x100] = 1; s.game = None; s.say(4, RESULT, r); s.join = None; return s.t.log("   NOT LET IN: this PC is not ready for places with the game's enemies (an older version, or its first start is not finished), sent back to orbit")
            if why := s.game and s.game.barred(bytes(s.join[0x20:0x28])): r[0x100] = 1; s.game = None; s.say(4, RESULT, r); s.join = None; return s.t.log(f"   NOT LET IN: a bot, {why}")
            s.game and s.game.sit(s)
            if g := s.game and s.number(): r[0x194] = s.epoch = g      # the number its world begins with: every later 24 and 42 has to be exactly one more, or the game stops on purpose (Project Tiger, epoch_rule.rs)
            s.say(4, RESULT, r); s.everything(True); threading.Thread(target=s.beat, daemon=True).start()
        elif kind == 17 and s.join: s.everything(False)
        elif kind in (25, 32):
            if kind == 32 and p: s.__dict__.setdefault("down_", set()).add(p[0])      # the part of the map it has put down (pve.tick gives it back)
            hasattr(s.game, "lets_go") and s.game.lets_go(s, kind, bits(p[1:0x601]))
        elif kind == 26 and len(p) > 0x600 and getattr(s.game, "PURGES", False): s.game.lets_go(s, kind, bits((int.from_bytes(p[:0x601], "big") >> 5 & (1 << 0x3000) - 1).to_bytes(0x600, "big")))      # three bits come before the numbers
        elif kind == 19 and s.join: s.say(0, SLOTS, s.game.numbers(s, int.from_bytes(p[:4], "big")) if s.game else bytes(0x600))
        elif kind == 6 and not s.playing:
            s.playing = True; s.loaded = time.time(); s.game and s.game.met(); s.t.log(f"   THE MAP IS LOADED, after {s.gone} tries")
        if kind == 6 and s.game: s.game.sense(s, p)
        elif kind == 21 and s.join and s.tower():
            if s.walks(p): s.t.log(f"   seat {s.seat} goes to area {s.goal}, change {s.key}"); s.playing and s.raw(11, schema.encode(MEMBERS, s.members(), lead=True), False)
        elif kind == 18 and s.game:
            try: m, _, _ = schema.decode(0x8080097D, p)
            except schema.Unknown as e: return s.t.log(f"   seat {s.seat}: an event not read ({e}): {p.hex()}")
            n = struct.unpack_from("<I", m)[0]; names = [match.INCIDENTS.get(x, str(x)) for x in struct.unpack_from(f"<{min(n, 25)}I", m, 4)]
            s.t.log(f"   seat {s.seat} reports: {', '.join(names)}"); s.game.heard(s, names, m, p)
        elif kind == 12 and s.game: m, _, _ = schema.decode(0x80800BB9, p); s.game.hold(people(m, 8, 0x10))                     # seats for more people, please
        elif kind == 13 and s.game: m, _, _ = schema.decode(0x80800A1D, p); s.game.unhold(bytes(m[8:16]))
        elif kind == 14: s.end()
        elif kind == 35 and s.game:      # names the machine that could NOT be reached, not the one that tells it (Project Tiger, fresh_seat.rs); until 27 Dec 2026 the teller was thrown out
            who = next((h for h in list(s.game.seats.values()) if h is not s and bytes(h.join[0x10:0x18]) == bytes(p[:8]) or h is not s and bytes(p[:8]) in bytes(h.join[:0x100])), None); s.t.log(f"   seat {s.seat} cannot reach {'seat ' + str(who.seat) if who else 'somebody who is gone'}"); who and getattr(who.t, "over", False) and who.end()
    def end(s):
        if s.on: s.on = False; s.game and s.game.leave(s)
    def counts(s):
        """The number of the lists went up. From now on only lists of this number count; without this they are thrown away. Always exactly one more. What everybody has let go of is deleted with it (strike.lets_go)."""
        g, n = s.number(), getattr(s, "epoch", 0); x = s.game.__dict__.get("gone", b""); left = s.game.__dict__.get("swept_", {})      # left: {number: what was let go of on the way into a film or out of it} (strike.emptied)
        if not s.playing or g == n or x is None: return
        while n != g:
            n = n + 1 & 255; why, m = (4, left[n]) if n in left else (1, x if n == g else b"")      # 4: on the way to another area, 1: a new start, both as the real servers said it (Ad Astra's recordings, lovingly, Jim)
            s.epoch = n; s.raw(24, schema.encode(0x80800D10, bytes([why, n, 0, 0]) + m)) if m else s.raw(42, bytes([n, 0]))
    def number(s):
        """The number of the world. It goes up with every new start, as that of the lists does, and with every 24 on the way to another area, where the lists keep theirs (seen in the recordings: 24 with 2, 4, 6 ... and the lists at 0 all along)."""
        return s.game.__dict__.get("gen", 0) + s.game.__dict__.get("more", 0) & 255
    def beat(s):
        """Move the match on and pass its news on. The game leaves a host that is silent for 20 seconds."""
        full = 0; state = time.time()
        while s.on and not getattr(s.t, "over", False):
            time.sleep(0.1)
            try:
                if s.game and s.game.seats:
                    s.game.tick()
                    s.counts()
                    if s.game.roster != s.knows: s.knows = s.game.roster; s.say(11, MEMBERS, s.members(), True)        # somebody came, left or finished loading
                    if s.playing or time.time() - full > (1 if s.gone < 90 else 3) and s.gone < 700:    # the full list is dropped without a word until the map is loaded; the game then answers with its senses (6). Half an hour: whoever loads longer than we go on telling them stands before a loading map for ever. Until 31 Dec 2026 it was a minute and a half, and a PC that loaded the map for itself and five bots at once never got into a match
                        p = s.game.message(s)
                        if p: s.raw(5, p, s.gone == 0 or s.playing and len(p) > 8); s.gone += not s.playing; full = time.time()
                if time.time() - state > 5 and s.playing and s.tower(): s.raw(11, schema.encode(MEMBERS, s.members(), lead=True), False)      # asked for again only when its number changes
                if time.time() - state > 5: state = time.time(); s.say(1, STATE, s.match.state())
            except OSError: break
            except Exception as e: s.t.log("HOST FAILED", repr(e)); time.sleep(1)
        s.end()
def message(t, b):
    """0x08: host id (8), 1, number, length, 0, body."""
    _, _, kind, n, _ = struct.unpack_from(">QBIII", b); p = b[21:21+n]
    if kind not in (6, 15, 21, 47) or os.environ.get("D1_HOST_ALL"): t.log(f"HOST <- {NAMES.get(kind, 'number')} ({kind}), {n} bytes: {p[:64].hex(' ')}")
    if not getattr(t, "host", None): t.host = Host(t)
    t.host.hear(kind, p)
