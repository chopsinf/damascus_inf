# SPDX-License-Identifier: GPL-2.0-or-later
"""Raids: a Strike (strike.py) for six, with checkpoints that last until the reset, an own starting point for each encounter, its chests and its end. Switched on by D1_RAID=1, with D1_STORY=1, D1_SCRIPT=1 and D1_STRIKE=1; without it nothing here is used.
The encounters themselves are the scripts in scripts.zip (Project Tiger, GPL-2.0-or-later). What is here is what they ask of the place:
  checkpoint   the encounter is behind them: written down by every player's own server, for that character, until Tuesday (resets.py). The Director offers it by itself once its flag is up (flags() below), and says with the launch which one was chosen: -1 is a fresh start (Ad Astra, notes/crotas-end.md, "Director checkpoint launch contract")
  transition   everybody to another area; chest: one draw for each player, once a week for each chest; finish: the results after 30 s, as in a strike
Where an encounter begins (START) is Project Tiger's activity-insertions-0129.tsv; Crota's End all flown there, of the others only a few: see the notes beside them. Which flag belongs to which checkpoint: data/raidpoints.tsv, out of the game's own table (tools/raidpoints.py).
The rule for those who fall: in the dark nobody comes back by himself; everybody down starts the encounter anew. In an encounter that is not dark everybody comes back when he asks.
D1_RAIDPOINT=N (tests): begin at checkpoint N, whoever has it or not. This is a rewrite."""
import base64, json, os, random, struct, time
import match, mission, near, pve, resets, strike
HERE = os.path.dirname(os.path.abspath(__file__)); U = strike.U
def on(): return os.environ.get("D1_RAID") == "1" and mission.on() and strike.on()
def ours(index, a): return on() and any(x in (a.get("type") or "").upper() for x in ("RAID", "ARENA")) and mission.ours(index, a.get("world"))
# ---- where each encounter begins: {world: [(area, landing spot, its number for the scripts) for each phase of the script, in order]}; None: the source has no spot there
S = 0x2EA8FB98
START = {
    "moon_raid_1": [(16, S, -1), (0, 0x17C888D2, 0), (32, 0xDC84314B, 1), (32, 0x0C76999D, 2), (32, 0x73253222, 3), (32, 0x10BE84B5, 4)],
    "venus_raid_1": [(224, S, -1), (128, 0x6BD11A08, 0), (128, 0x6BD11A08, 0), (128, 0x6BD11A08, 1), (128, 0x6BD11A08, 2), (136, 0xA3BE311F, 3), (136, 0xA3BE311F, 3), (144, 0xE2207C3B, 4), (144, 0x3D67A168, 5), (144, 0x3D67A168, 6)],
    "raid_epiphany": [(72, 0x567C32F0, -1), None, (64, 0x3EFCF2FC, 1), (64, 0x3EFCF2FC, 2), (64, 0x8E751313, 3), (32, 0x2EC7C3BD, 4), (144, 0xF332CC92, 5), (120, 0x896DD4A5, 6), (120, 0x896DD4A5, 7)],
    "raid_promise": [(168, 0x04EB550B, -1), (192, 0x7892B07E, 4), (192, 0x94DA5263, 0), (192, 0x94DA5263, 5), (184, 0xAE5E79E3, 6), (184, 0xAE5E79E3, 1), (184, 0x34167400, 7), (184, 0x34167400, 8), (72, 0x16FCD284, 9), (72, 0x471AD214, 2), (72, 0x471AD214, 3)]}
def start(world, i): l = START.get(world) or []; return l[i] if 0 <= i < len(l) else None
# ---- checkpoints
TWIN = {}      # {flag: the flag of the same checkpoint in the other list}: Wrath of the Machine, tools/raidpoints.py
def points():
    """{activity: [(the phase's hash, its flag)]} in the game's order; a fresh start is none of them."""
    import objects; f = os.path.join(HERE, "data", "raidpoints.tsv")
    def read():
        o = {}
        with open(f, encoding="utf-8") as h:
            for l in h:
                w = l.split()
                if w and w[0].isdigit(): o.setdefault(int(w[0]), []).append((int(w[2], 16), int(w[3]))); len(w) > 4 and TWIN.__setitem__(int(w[3]), int(w[4]))
        return o
    try: return objects.once(f, read)
    except (OSError, ValueError, IndexError): return {}
def phases(world):
    """The hashes of the script's phases, in order."""
    try: import script; p = script.pack(); return [r[0] for r in (p.phases.get(p.start.get(world)) or {}).get("rows", [])] if p else []
    except (ImportError, OSError, ValueError, KeyError): return []
def phase_of(index, world, n):
    """Checkpoint n of the Director -> the phase of the script. The first one of Crota's End has a name of its own that no phase bears: the beginning."""
    l = points().get(index) or []; p = phases(world); return p.index(l[n][0]) if 0 <= n < len(l) and l[n][0] in p else 0
def point_of(index, world, i):
    """The other way round: the checkpoint that phase i begins at, or None (the hall before the first one of King's Fall has none)."""
    p = phases(world); return next((n for n, (h, _) in enumerate(points().get(index) or []) if i < len(p) and h == p[i]), None)
def book(player, now=None):
    """What this character has reached this week: {"points": {activity: checkpoint}, "chests": [name]}. A new week begins with nothing."""
    if not player.slots: return dict(week=resets.week(now), points={}, chests=[])
    x = player.slots[player.at]; b = x.get("raids")
    if not isinstance(b, dict) or b.get("week") != resets.week(now): b = x["raids"] = dict(week=resets.week(now), points={}, chests=[])
    return b
def flags(player):
    """The flags of the checkpoints this character may go on from (bap.wanted): the Director shows its Resume by them."""
    if not on(): return []
    b = book(player)["points"]; l = [f for i, l in points().items() for n, (_, f) in enumerate(l) if str(i) in b and n <= b[str(i)]]; return list(dict.fromkeys((*l, *(TWIN[f] for f in l if f in TWIN))))
NEXT = globals().get("NEXT", {})      # {activity: the phase its next place begins with}
def begin(m, a):
    """An activity was asked for (host.Match): which encounter it begins with. The request says it behind the activity's number: one signed byte, the checkpoint, -1 for a fresh start."""
    n = struct.unpack_from("<b", m.chosen, 4)[0]; t = near.game(); mine = book(t.player)["points"].get(str(m.index)) if t and getattr(t, "player", None) else None; world = a.get("world"); test = os.environ.get("D1_RAIDPOINT"); why = "a fresh start"
    if test: n = int(test); i = phase_of(m.index, world, n) or (n if m.index not in points() else 0); why = "a test"
    elif n < 0: i = 0
    elif mine is None or n > mine: i, why = 0, f"checkpoint {n} was asked for, this character has {'none' if mine is None else mine}"
    else: i, why = phase_of(m.index, world, n), f"checkpoint {n}"
    NEXT[m.index] = i; x = start(world, i); b = mission.begin()
    if b: x = (b.get("area") or (x or (m.region,))[0], (start(world, b["phase"]) or (0, match.EMPTY))[1])
    if x: m.region, m.spawn = x[:2]
    return f"   RAID: phase {b['phase'] if b else i}, {why}, area {m.region}, spot {getattr(m, 'spawn', 0):08x}"
class Raid(strike.Strike):
    """One raid. at_: the phase it knows of."""
    def __init__(s, recs, areas, rule, log, world="", index=0):
        s.at_, s.shut_, s.index = None, (), index; strike.Strike.__init__(s, recs, areas, rule, log, world, index=index); s.rules_ = {}; s.resumes = False      # begin() has chosen the area already
        if s.run and (b := s.begins()) and (x := start(world, b["phase"])): h = s.run.h.raid; h.insertion, h.resumed = x[2], b["phase"] > 0
        if s.run and world == "arena_champion": s.run.h.raid.launch = index - 1      # which row was launched: the rounds, the boss and the chests of the script depend on it. Its numbers are the PS4 table's (26 Level 28, 27 to 36 the five challenges, 37 Skolas), ours are one higher (27, 28 to 37, 38: the same names in the same order)
        log(f"   RAID: {world}, " + (f"phase {s.begins()['phase']}" if s.begins() else "from the beginning"))
    def begins(s):
        """What the script is opened with (mission.Mission): the encounter the Director's choice begins with."""
        b = mission.begin(); n = NEXT.get(s.index, 0); return b or (dict(phase=n) if n else None)
    # ---- the dark
    def shut(s, h):
        """Is this console where nobody comes back by himself?"""
        d = s.dark(); return d is not None and s.area(h) >> 3 == d and not s.wiping
    def record(s, n, h):
        t, v = strike.Strike.record(s, n, h)
        if s.run and s.shut(h): v = bytearray(v); v[0x70] = 0
        return t, v
    # ---- what the script asks for
    def play(s, now, here):
        r, w = s.run, s.run.wants; strike.Strike.play(s, now, here); i = (w.get("phase") or {}).get("number")
        if i is not None and i != s.at_ and i < len(r.rows): s.at_ = i; s.arrive(i)
        if (d := tuple(n for n, h in sorted(s.seats.items()) if s.shut(h))) != s.shut_: new = set(d) ^ set(s.shut_); s.shut_ = d; [s.set(s.players[n], s.record(n, s.seats[n])) for n in new if n in s.here and n in s.seats]; s.log(f"   RAID: nobody of seats {list(d)} comes back by himself" if d else "   RAID: whoever falls may come back")
        if s.world == "raid_promise": s.spinners()
        for n in w.pop("cues", ()): s.tell(n)
        if x := w.pop("transition", None): s.led(x)
        if x := w.pop("chest", None): s.log(f"   RAID: the chest of {x['segment']}"); s.round("chest", world=s.world, chest=str(x["segment"]))
        if x := w.pop("checkpoint", None): s.reached(x)
        if w.get("last") and w.get("complete") and "end" not in s.told: s.told["end"] = 1; l = r.h.library("", "get_lifetime_sensor"); r.h.v.end_game(r.h, l, 30); r.drain(); s.log("   RAID: finished")      # the scripts leave the end to the host; the strikes' own way: "end_game(30)", in six of their scripts
        if s.seats and not s.move and i is not None and i < len(r.rows) and (x := start(s.world, i)) and all(getattr(h, "stands", None) == x[0] for h in s.seats.values()):      # whoever comes later begins here too
            for h in s.seats.values(): h.match.region, h.match.spawn = x[:2]
    def spinners(s):
        """Only for the log: how full Vosik's three spinners are and whether the script counts the shank at each as alive, a line per change. The script's own lines end after a fixed number: on 30 Dec 2026 nobody could tell afterwards why ten minutes of filling never filled all three."""
        V = next((i.V for i in s.run.h.instances.values() if not i.dead and "drain_at" in i.V and "deliveries" in i.V), None); now = V and (tuple(V["deliveries"].get(l, 0) for l in range(3)), tuple(V["eater_seen_at"].get(l, 0) > 0 for l in range(3))); was = s.__dict__.get("spin_"); s.spin_ = now
        if not now or not was: return
        for l, side in enumerate(("centre", "right", "left")):
            if now[0][l] != was[0][l]: s.log(f"   RAID: spinner {l} ({side}) {was[0][l]} -> {now[0][l]}" + (", drained" if now[0][l] == was[0][l] - 1 and not V["producing"] else "") + f", all three {now[0]}")
            if now[1][l] != was[1][l]: s.log(f"   RAID: the shank at spinner {l} ({side}) counts as " + ("alive" if now[1][l] else "dead"))
    def fighter(s, k, m, came, now, host):
        """Only for the log: a boss's health as his console tells it, at every twentieth it moves, at most once a second. Vosik may leave by his health (footage), and nobody knows yet whether it is told at all."""
        strike.Strike.fighter(s, k, m, came, now, host); r = s.run.facts.rows.get(k)
        if 0x3C not in came or not r or "__boss" not in (r.name or ""): return
        v = struct.unpack_from("<f", m, 0x3C)[0]; l = s.__dict__.setdefault("hp_said", {}); o = l.get(k)
        if not o or o[0] != U(m, 0) or abs(o[1] - v) >= .05 and now - o[2] >= 1: l[k] = U(m, 0), v, now; s.log(f"   RAID: {r.name} has {v:.0%} of his health")
    def credit(s, k, x):
        """The kill's own line knows only the kind (\"one of 3\"); by now it is known which body it was."""
        strike.Strike.credit(s, k, x); r = s.run.facts.rows.get(k); s.log(f"   RAID: it was {r.name if r else k}, life {x['life']}")
    def inside(s, now):
        """Only for the phase's own thread, which would stand still. An ambush beside it waits until somebody walks in: after a wipe in the Abyss all six came at once, though the two players had met them one by one over 140 s on the way and stood at the start again (30 Dec 2026)."""
        if s.again: s.again["done"].update(l for l, *_ in s.run.waits() if not l.endswith(".main"))
        strike.Strike.inside(s, now)
    def arrive(s, i):
        x = start(s.world, i)
        if x: s.spawns[x[0]] = x[1]; s.set(s.life, s.lasts(match.PLAY))
    def led(s, x):
        a = int(x["region"]); i = s.at_
        if x.get("spawns"): s.spawns[a] = x["spawns"] if isinstance(x["spawns"], int) else match.fnv(x["spawns"])
        elif i is not None and (y := start(s.world, i)) and y[0] == a: s.spawns[a] = y[1]
        if any(getattr(h, "stands", None) != a for h in s.seats.values()) and not (s.move and s.move[:2] == [1, a]): s.go_to(a)
    def reached(s, x):
        i = (s.run.wants.get("phase") or {}).get("number", 0); i = s.at_ if s.at_ is not None else i; last = i + 1 >= len(s.run.rows)
        n = -1 if last else point_of(s.index, s.world, i + 1); s.log(f"   RAID: {x['segment']} is behind them" + (", and with it the raid" if last else f", checkpoint {n}")); n is not None and s.round("point", point=n)
    def lasts(s, phase):
        """The place's record with the spot this encounter begins at: after a wipe everybody stands there (Project Tiger, reserve_raid_spawn)."""
        t, v = strike.Strike.lasts(s, phase); p = s.run.wants.get("phase") if s.run else None; x = p and start(s.world, p.get("number", -1))
        if x and p.get("bubble") == x[0] >> 3: struct.pack_into("<iI", v, 0x4C8, *x[:2])
        return t, s.rescued(v)
    # ---- the page at the end
    def score(s):
        """A raid's own lists (statdefs 0x80aa3ee9, Crota's End 0x80aaec0a) have the kills in the second place and show nothing else by default; the screen after a wipe reads the same row by the missions' list: first the kills, 18 precision, 22 deaths. So both are filled (Project Tiger, story_scoreboard.rs)."""
        if not s.board or s.__dict__.get("over_") and not s.__dict__.get("home_at"): return
        many = 23 if s.world == "moon_raid_1" else 34; v = bytearray(0x4D50); l = sorted(s.seats.items()); match.put(v, 0, "i", len(l)); match.put(v, 0x4D3C, "I", match.EMPTY)
        for i, (n, h) in enumerate(l):
            at = 0x10 + 0x4A0 * i; v[at:at+8] = h.join[0x28:0x30][::-1]; v[at+8] = bool(s.alive(h)); x = s.__dict__.get("did_", {}).get(bytes(h.join[0x20:0x28]), {}); match.put(v, at + 0xC, "i", many)
            for c, y in ((0, x.get(0, 0)), (1, x.get(0, 0)), (18, x.get(18, 0)), (22, x.get(22, 0))): match.put(v, at + 0x10 + 4 * c, "f", y)
            s.prize_row(v, at, h)
        s.set(s.board, (0x808008D0, v))
# ---- the player of this very server, told by whoever runs the raid
def hear(q, log):
    """what: point (a checkpoint, -1: the raid is done) and chest. -> None: not for here (mission.hear)."""
    try: m = json.loads(base64.urlsafe_b64decode(q)); what = m["what"]
    except (ValueError, KeyError, TypeError): return None
    if what not in ("point", "chest"): return None
    try: act, me, i = int(m["act"]), f"{near.MINE:016x}" in m["who"], str(m["id"])[:60]
    except (ValueError, KeyError, TypeError): return b"no"
    t = near.game()
    if not me or not t or t.over or not t.player.chosen or not on() or not 0 < act < 0xFFFF: return b"not here"
    import host; world = str((host.ACTIVITIES.get(act) or {}).get("world", "")); name = str(m.get("chest", ""))[:40]      # what raid it is says our own table, not the host: until 30 Dec 2026 every made-up number was another raid, whose chest was still shut this week
    if what == "chest" and (world, name) not in table() or not mission.stay(i, act, what): log(f"   RAID: {what} of {act} refused: not where our game is, or more than can be"); return b"not here"
    p = t.player
    with p.lock:
        b = book(p)
        if what == "point":
            k = str(act)
            try: n = int(m.get("point", 0))
            except (TypeError, ValueError, OverflowError): return b"no"
            if n < 0: b["points"].pop(k, None)
            elif 0 <= n < min(32, len(START.get(world) or range(32))): b["points"][k] = max(n, b["points"].get(k, 0))
            p.save(); log(f"   RAID: checkpoint of {act}: {b['points'].get(k, 'none')}"); t.dress("with a checkpoint"); return b"seen"
        got = chest(p, act, world, name, random.Random(), log)
        if got: p.save(); t.dress("with a raid's chest")
    return b"seen"
def table():
    """{(raid, chest): [(content, class, group, weight, chance, least, most)]} out of data/raidloot.tsv (Project Tiger, docs/catalogs/raid-chest-loot.tsv; what lies in which chest is from public lists, the odds are theirs: no source has the real ones)."""
    import objects; f = os.path.join(HERE, "data", "raidloot.tsv")
    def read():
        o = {}
        with open(f, encoding="utf-8") as h:
            for l in h:
                w = l.rstrip("\n").split("\t")
                if len(w) < 8 or l[0] == "#": continue
                a, _, z = w[7].partition("-"); [o.setdefault((w[0], c), []).append((int(w[2]), w[3], w[4], float(w[5]), float(w[6]), int(a), int(z or a))) for c in w[1].split(",")]
        return o
    try: return objects.once(f, read)
    except (OSError, ValueError): return {}
CLASS = ("titan", "hunter", "warlock")
VERSION = {161: ".hard", 621: ".390", 625: ".390", 381: ".hard", 622: ".390", 626: ".390"}      # King's Fall and Wrath of the Machine: which rows an activity has in raidloot.tsv; without a word here: those of the raid itself
HARD_ONLY = {12: {7371, 6919, 6813, 7025, 1880}, 15: {7359, 7361, 7363, 7369, 2702, 2719}}      # what the raid's rows hold and its normal version does not give. Vault of Glass: Vex Mythoclast, the helmets, "Aspect of Glass" (destinygamewiki.com; a tester in Project Tiger's issue 2138 says the same). Crota's End: the four primaries (destinygamewiki.com, the press of January 2015), Glowhoo, "Bane of Dark Gods" (Destinypedia). Which year's set the old versions gave at the end is open: one tester only
NORMAL = {161: 160, 13: 12, 14: 12, 16: 15, 381: 380}      # {hard: the normal one}. Of the Vault players wrote in 2014 that Hard first gave its own loot twice; Bungie's help speaks of every raid and is the later word: who wins an encounter on Hard first has earned both for the week, and the normal one then counts as won. The other way round Hard pays its own part only (Bungie's help, 360049201951, and its rules of October 2015). Whether 390 shares the week with them no source says: it counts by itself (ours)
def chest(p, act, world, name, r, log):
    """One draw of each group of this chest, once a week for each chest and activity. -> what was won"""
    b = book(p); k = f"{act}.{name}"
    if k in b["chests"]: log(f"   RAID: chest {name} was opened this week"); return []
    got = draw(p, act, world, name, r, log); n = NORMAL.get(act)
    if n and f"{n}.{name}" not in b["chests"]: log(f"   RAID: chest {name}: Hard came first, so the normal one's is earned too"); got += draw(p, n, world, name, r, log)
    return got
def draw(p, act, world, name, r, log):
    import career, engrams, objects; b = book(p); k = f"{act}.{name}"; got = []; held = []; groups = {}; cls = p.cls(); once = p.slots[p.at].setdefault("raid_once", [])
    for x in table().get((world + VERSION.get(act, ""), name), ()):
        if x[0] in HARD_ONLY.get(act, ()): continue
        if x[1] in ("any", CLASS[cls] if isinstance(cls, int) and 0 <= cls < 3 else str(cls).lower()): groups.setdefault(x[2], []).append(x)
    for g, l in groups.items():
        if g.startswith("once_"):      # once for each character, ever: it is ticked off when it was really given
            c = l[0][0]
            if c in once or c in p.all_kinds(): log(f"   RAID: {objects.called(c)} comes once for each character: it has it"); c in once or once.append(c)
            elif career.won(p, c, r, "lighthouse"): once.append(c); got.append(objects.called(c))
            continue
        if g == "engram" and engrams.on():      # which places and how often: the table, Project Tiger's
            if r.random() < l[0][4]:
                try: got.append(engrams.hand(p, r.choices(l, [x[3] for x in l])[0][0], r))
                except ValueError as e: got.append(f"an engram that is lost: {e}")
            continue
        if g == "engram" or l[0][4] < 1: held.append(g); continue      # how rarely the rest fell nobody has written down: the table's odds are its makers' own
        c, *_, lo, hi = r.choices(l, [x[3] for x in l])[0]; n = r.randint(lo, hi)
        if objects.item_table().get(c, {}).get("place") is not None: w = career.won(p, c, r, "lighthouse"); w and got.append(objects.called(c))      # up to 400 Light, as in April 2017
        elif c in objects.facts()[0] and career.add(p, c, n): p.tell(c, 3); got.append(f"{n} of {objects.called(c)}")
        else: log(f"   RAID: {objects.called(c)} cannot be given yet")
    b["chests"].append(k); log(f"   RAID: chest {name}: " + (", ".join(got) or "nothing") + (f"; left out: {', '.join(held)}" if held else "")); return got
