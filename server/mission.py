# SPDX-License-Identifier: GPL-2.0-or-later
"""Story missions that run by a list of steps (D1_STORY=1; without it nothing here is used, and only activities with a file server/data/mission/NUMBER.json are touched). Begun 28 Dec 2026 with A Guardian Rises, activity 164.
A step says when it comes and what the map's things are from then on (tools/missiondata.py makes the file). When:
  N                 seconds after the first console stands in the first area      +N   seconds after the step before
  @A,B|N            a console told event A or B (891 a film is over, 1726 it was skipped)      %A|N   a console is in area A
  ^GROUP/KIND/NUMBER|N   a console told that somebody went through this trigger      !GROUP:A,B|N   all these squads are dead (here N only writes a line: nobody is let past the living)
|N: seconds after which the step comes anyway. A trigger already passed is never told again, so no wait is without an end.
Areas, enemies, who runs them and what a death is: pve.py, one solution for all places with enemies. The list and the rules for steps, areas and triggers: Project Tiger (ps4/fixtures/56578/mission, d1-activity-host main.rs and state.rs, docs/activity/story/a-guardian-rises.md; GPL-2.0-or-later); this is a rewrite."""
import functools, json, os, struct, time
import match, near, pve, schema, fetch
HERE = os.path.dirname(os.path.abspath(__file__)); FOLDER = os.path.join(HERE, "data", "mission"); TRIGGER = 3403
THEIR_PLAYER, THEIR_HOST = bytes.fromhex("d100000000000201"), 0xD1A0000000000001      # whoever played in the test the list was made in, and its server: replaced
ECHO = 2.0      # an event this soon after a step still belongs to the step before (one film's end is told twice)
def on(): return os.environ.get("D1_STORY") == "1"
def data(index):
    try:
        with open(os.path.join(FOLDER, f"{int(index)}.json"), encoding="utf-8") as f: return json.load(f)
    except (OSError, ValueError): return None
def scripted(world):
    """The mission's own script, run by server/script (D1_SCRIPT=1), or None: then it goes by the list of steps."""
    if os.environ.get("D1_SCRIPT") != "1": return None
    try: import script
    except ImportError: return None
    return script
def landings(world):
    """{area: name of the spot to land at}, as a recording of the real servers has it (data/landings.tsv). Without a name the game takes "default": in Wolves' Gambit 294 m from where the team began, and A Kell Rising and The Silent Fang have none in the area they begin in."""
    try:
        with open(os.path.join(HERE, "data", "landings.tsv"), encoding="utf-8") as f: return {int(w[1]): int(w[2], 16) for w in (l.rstrip("\n").split("\t") for l in f if l[:1] != "#") if len(w) > 2 and w[0] == world}
    except (OSError, ValueError): return {}
def ours(index, world=None):
    """Is this activity one of these? Never a match or the Tower: Project Tiger's pack has scripts for twelve maps of the Crucible and for the Tower as well, and with D1_STORY=1 and D1_SCRIPT=1 a Clash on The Anomaly was run as a mission until 30 Dec 2026."""
    k = __import__("host").ACTIVITIES.get(int(index), {}).get("type", "")
    if not on() or k.startswith(("ACTIVITY_TYPE_PVP", "PVP", "ACTIVITY_TYPE_SOCIAL")): return False
    return (os.path.exists(os.path.join(FOLDER, f"{index}.json")) or bool(world and (x := scripted(world)) and x.has(world)))
def trigger(m):
    """The record an event is about, (group, kind, number), from the body of a player_trigger: at bit 303 the group, 7 bits kind + 1, 16 bits number + 0x8000."""
    b = int.from_bytes(m[0xD8:0xD8 + 48], "big"); at = lambda o, n: b >> 384 - o - n & (1 << n) - 1; return at(303, 32), at(335, 7) - 1, at(342, 16) - 0x8000
def swap(body, was, now, n=64):
    """The same bits with one number of n bits put for another, wherever it stands."""
    t = "".join(f"{x:08b}" for x in body).replace(f"{was:0{n}b}", f"{now:0{n}b}"); return bytes(int(t[i:i+8], 2) for i in range(0, len(t), 8))
class When:
    def __init__(s, t):
        t, _, n = t.partition("|"); s.kind = t[0] if t[0] in "+@%^!" else "="; s.limit = float(n) if n else None; r = t.lstrip("+@%^!")
        if s.kind in "+=": s.limit = float(r); s.what = None
        elif s.kind == "@": s.what = {int(x) for x in r.split(",")}
        elif s.kind == "%": s.what = int(r)
        elif s.kind == "^": s.what = tuple(int(x, 0) for x in r.split("/"))
        else: g, l = r.split(":"); s.what = [(int(g, 16), pve.SQUAD, int(x)) for x in l.split(",")]
def begin():
    """Tests: "phase N AREA" in D1_USER/mission.txt starts a scripted mission there."""
    try:
        with open(os.path.join(os.environ["D1_USER"], "mission.txt")) as f: n = [w.split()[1:] for w in f if w.startswith("phase ")]
        return dict(phase=int(n[0][0]), area=int(n[0][1]) if len(n[0]) > 1 else 0) if n else None
    except (KeyError, OSError, ValueError): return None
class Mission(pve.Pve):
    """One mission. s.at: the next step; s.stood: when the last one came."""
    def __init__(s, recs, areas, rule, log, world="", index=0):
        pve.Pve.__init__(s, recs, areas, rule, log, world); s.rule = dict(s.rule, teams=1); d = data(index) or dict(steps=[]); x = scripted(world); s.run = x.open(world, log=log, saved=s.begins()) if x else None; kind = __import__("host").ACTIVITIES.get(index, {}).get("type", ""); s.run and setattr(s.run.h, "tale", "STORY" in kind or kind.startswith(("QUEST", "CREDITS"))); s.resumes = bool(s.begins()); s.people, s.stood_in, s.up, s.phase_ = None, {}, {}, None; s.index, s.steps = index, d["steps"]; s.events = gifts(d); s.waits = [When(x["when"]) for x in s.steps]; s.spawns = {**landings(world), **{int(k): int(v, 0) for k, v in d.get("spawns", {}).items()}}
        s.plan = dict(s.plan, back=0, steps=[dict(name="-", when=[], do=[])]); s.at, s.stood, s.told_, s.crossed, s.move, s.arrival = 0, None, [], [], None, None      # nothing comes by itself, nothing comes back
        s.ground = [*dict.fromkeys(a for x in s.steps for a in ([x["area"]] if "area" in x else []) + ([int(x["when"][1:].split("|")[0])] if x["when"][0] == "%" else []))]; s.first_area = None
        s.run and s.ground.extend(int(x["slice_set"]) for x in __import__("host").SLICES if x["world"] == world and int(x["slice_set"]) not in s.ground)
        log(f"   MISSION: activity {index}, " + ("its own script" if s.run else f"{len(s.steps)} steps"))
    def begins(s): return begin()      # where its own script begins, None: at the beginning. A raid has more to say here (raid.py)
    # ---- areas
    def ways(s, h): s.first_area = h.match.region if s.first_area is None else s.first_area; return sorted({s.first_area, *s.ground})
    def area(s, h):
        """Where a console is: the area its message 21 names (host.walks). Its player's record (+0) names only the bubble, area >> 3; before both, where it was sent."""
        l = s.ways(h); a, b = s.whereabouts(h, l)
        if a is not None: return a
        return next((x for x in (h.match.region, *l) if x >> 3 == b), h.match.region)
    def spawn(s, area): return s.spawns.get(area, match.EMPTY)
    def go_to(s, area):
        """Everybody to another area, by the server's word: message 11 asks for it (1 asks, 3 it is done), message 1 names it with the spot to land at, and both list it under the number of each console's next change (Project Tiger, set_slice_request)."""
        s.move = [1, area, time.time()]; s.met(); s.log(f"   MISSION: everybody to area {area}")
        for h in s.seats.values(): h.match.region = area; h.match.spawn = s.spawn(area); h.say(1, 0x80800E76, h.match.state())
    def moving(s, now):
        if not s.move: return
        state, area, t = s.move; there = bool(s.seats) and all(getattr(h, "stands", None) == area for h in s.seats.values())
        if state == 1 and (there or now - t > 60): s.move = [3, area, now]; s.met(); s.log(f"   MISSION: area {area}: " + ("everybody is there" if there else "nobody came"))
        elif state == 3 and now - t > 10: s.move = None; s.met()
    # ---- steps
    def when(s, *a): pass
    def ready(s, i, now):
        w = s.waits[i]; late = w.limit is not None and now - s.stood >= w.limit
        if w.kind in "+=": return late
        if w.kind == "@": return late or any(n in w.what and t - s.stood > ECHO for n, t in s.told_)
        if w.kind == "%": return late or any(s.area(h) == w.what for h in s.seats.values())
        if w.kind == "^":
            if w.what in s.crossed: s.crossed.remove(w.what); return True
            for x in s.waits[i+1:]:      # somebody is already where the way leads to: the trigger was passed without a word
                if x.kind == "^": break
                if x.kind == "%" and any(s.area(h) == x.what for h in s.seats.values()): s.log("   MISSION: already beyond it"); return True
            return late
        l = [s.squads.get(k) for k in w.what]
        if all(q is None or not q.want() or q.gone for q in l): return True
        if late and s.__dict__.get("nagged") != i: s.nagged = i; s.log("   MISSION: still alive: " + ", ".join(f"{q.name} {q.dead} of {q.want()}" for q in l if q and q.want() and not q.gone))
        return False
    def value(s, key, t, b):
        """A record out of the list, with the player here in place of theirs."""
        t = int(t, 16); me = next((bytes(h.join[0x28:0x30][::-1]) for _, h in sorted(s.seats.items())), THEIR_PLAYER); return t, bytearray(bytes.fromhex(b).replace(THEIR_PLAYER, me).ljust(schema.SIZE[t][0], b"\0"))
    def step(s, i):
        x = s.steps[i]; now = time.time(); s.log(f"   MISSION: step {i}, {x['name']}, {now - s.stood:.1f} s after the last ({x['when']})"); s.at, s.stood = i + 1, now
        for a in {s.area(h) for h in s.seats.values()} | set(s.ground): s.recs_of(a)
        with s.lock:
            for k, v in x["set"].items():
                g, c, n = k.split(":"); key = (int(g, 16), int(c), int(n)); t, m = s.value(key, *v); s.put(key, t, m)
            for k in x["unset"]: g, c, n = k.split(":"); s.values.pop((int(g, 16), int(c), int(n)), None)
            for h in s.seats.values(): h.due = (now, now + 1.5)      # the whole list, as they did it, and once more
        if "phase" in x: s.set(s.life, match.lifetime(x["phase"]))
        for c in x.get("give", ()): s.gift(c)
        if "complete" in x: s.complete(x["complete"])
        if "tell" in x:
            n, b = x["tell"]; b = swap(bytes.fromhex(b), THEIR_HOST, near.HOST_ID); m = bytearray(716); struct.pack_into("<II", m, 0, 1, n); struct.pack_into("<I", m, 0xD4, len(b)); m[0xD8:0xD8+len(b)] = b
            for h in list(s.seats.values()): h.say(18, 0x8080097D, m)
        if "area" in x: s.go_to(x["area"])
    def round(s, what, **more):
        """Tells every player's own server (hear() below): what is won, worn and written down is each one's own."""
        import base64, threading
        who = [h.join[0x20:0x28][::-1].hex() for h in s.seats.values()]; q = base64.urlsafe_b64encode(json.dumps(dict(what=what, act=s.index, id=f"{near.ME}-{s.start:.0f}", who=who, **more)).encode()).decode()
        def tell():
            got = [hear(q, s.log), *(a for _, a in near.others(f"mission?{q}", 8.0 if what == "end" else 1.0))]; w = {}      # the end: their server writes the reward down before it answers, 1.2 s on a laptop on 30 Dec 2026, and with one second to answer their places on the page stayed empty
            for a in got:      # what somebody's own server gave him stands in his row of the page
                if what == "end" and a[:4] == b"won ":
                    try: x = json.loads(a[4:]); w[str(x["who"])] = [(int(c), bytes.fromhex(b)) for c, b in x["got"] if 0 < int(c) < 0xFFFF and len(b) == 368][:4]
                    except (ValueError, KeyError, TypeError, OverflowError, RecursionError): s.log("   MISSION: an answer nobody understands")
            if w:
                with s.lock: s.prizes = {**s.__dict__.get("prizes", {}), **w}; s.score()
        threading.Thread(target=tell, daemon=True).start()
    def gift(s, c): s.round("give", item=c)
    def named(s):
        """What the end of a mission is about, as FNV-1: the activity, its sort twice, the planet (measured on A Guardian Rises, activities.tsv and Project Tiger's stand-ins agree; the other sorts by the same rule, not seen)."""
        import host; a = host.ACTIVITIES.get(s.index, {}); h = lambda t: functools.reduce(lambda x, c: (x * 0x01000193 & 0xFFFFFFFF) ^ c, t.encode(), match.EMPTY); w = (a.get("world") or "").split("_"); sort = (a.get("type") or "").rsplit("_", 1)[-1].lower() or "story"
        planet = next((p for k, p in dict(cosmo="earth", moon="moon", venus="venus", mars="mars").items() if k in w), "earth"); return [str(a.get("hash") or "0"), *[hex(h(sort))] * 2, hex(h(planet)), "gameplay"]
    def complete(s, w):
        """The mission is done: five events with one body, to every console about its own player (Project Tiger, completion.rs; the last two numbers are stand-ins of theirs)."""
        game = w[-1] == "gameplay"; b = bytearray(0x80); b[8] = 2; b[0x39], b[0x3A] = 3, 1; l = (965, 3235, 2937, 2009, 614) if game else (965, 2937, 2009, 614)
        struct.pack_into("<5I", b, 0x44, *(int(v, 0) for v in w[:3]), match.EMPTY, int(w[3], 0)); struct.pack_into("<4i", b, 0x60, 0, 0, *((1, 1) if game else (-1, -1)))
        for n, h in list(s.seats.items()):
            struct.pack_into("<I", b, 0, n + 1); struct.pack_into("<Q", b, 0x10, near.HOST_ID); struct.pack_into("<Q", b, 0x28, near.HOST_ID); b[0x18:0x20] = h.join[0x10:0x18]; e = schema.encode(0x80800595, b)
            m = bytearray(716); struct.pack_into(f"<I{len(l)}I", m, 0, len(l), *l); struct.pack_into("<I", m, 0xD4, len(e)); m[0xD8:0xD8+len(e)] = e; h.say(18, 0x8080097D, m)
        s.log("   MISSION: the mission is done"); s.finish()
    def tick(s):
        pve.Pve.tick(s); now = time.time()
        with s.lock:
            s.skips(); s.moving(now); here = [h for h in s.seats.values() if h.playing]
            if s.run and here: return s.play(now, here)
            if s.stood is None:
                if here and (any(getattr(h, "stands", None) == h.match.region for h in here) or now - min(h.loaded for h in here) > 25): s.stood = now; s.log("   MISSION: somebody is in the first area")
                return
            if not here or s.move and s.move[0] == 1: return      # nothing goes on while everybody is on the way
            if s.at < len(s.steps) and s.ready(s.at, now): s.step(s.at)
    def record(s, n, h):
        """A player's record with the tags the script has raised (+0x4C how many, +0x50 up to eight): gates, lifts and prompts of the map ask a player for them (0x80800952; the Black Garden's gate, Queen's Ransom's lift)."""
        t, v = pve.Pve.record(s, n, h); l = (s.run.wants.get("tags") or [])[:8] if s.run else []
        if l: v = bytearray(v); struct.pack_into(f"<I{len(l)}I", v, 0x4C, len(l), *l)
        return t, v
    def tagged(s):
        """Tags raised or taken back: everybody's record anew. And who is who, for things that say who carries them."""
        s.run.who = {n: bytes(h.join[0x28:0x30][::-1]) for n, h in s.seats.items()}; l = s.run.wants.get("tags") or []
        if l != s.__dict__.get("tags", []):
            s.tags = l; s.log("   MISSION: tags " + " ".join(f"{x:08x}" for x in l))
            for n, h in s.seats.items(): n in s.here and s.set(s.players[n], s.record(n, h))
    # ---- its own script instead of the list (server/script, the interface: swarm28/rises/FROM-RUNTIME.md)
    def play(s, now, here):
        """One beat of the script: who is there and where, then what it wants of the records, the areas and the end."""
        r = s.run; who = sorted(h.seat for h in here)
        if who and (new := {bytes(h.join[0x20:0x28]) for h in s.seats.values()} - s.__dict__.setdefault("begun", set())): s.begun |= new; s.round("begin")      # whoever comes later is told too: without a beginning nobody is paid at the end
        if s.__dict__.get("home_at") and now > s.home_at: s.home_at = None; t, v = s.lasts(match.PLAY); v[0] = s.OVER; s.set(s.life, (t, v)); s.log("   MISSION: " + ("back to orbit" if v[0] == match.OVER else "the page with the results"))
        if who != s.people: s.people = who; r.players(who, {n: s.players[n] for n in who})
        for h in here:
            up = s.alive(h); was = s.up.get(h.seat)
            if up != was: s.up[h.seat] = up; r.spawned(h.seat) if up else was and r.died(h.seat)
        for h in here:
            a = getattr(h, "stands", None)
            if a is None and now - h.loaded > 15: a = h.match.region      # it was put there and never said so
            # only what the console itself says (message 21): a film begins when everybody stands in its area
            if a is not None and a >= 0 and s.stood_in.get(h.seat) != a: s.stood_in[h.seat] = a; r.region(h.seat, a); s.log(f"   MISSION: seat {h.seat} is in area {a}")
        if s.__dict__.get("short") and (f := s.brief(r)):
            for k in f:
                t0 = s.__dict__.setdefault("rolled", {}).setdefault(k, [now, 0])
                if not t0[1] and now - t0[0] > s.short: t0[1] = now; s.off(k)
                if t0[1] and now - t0[1] > 2: s.rolled[k] = [now + 1e6, 0]; r.incident(891, here[0].seat, k)
        r.tick(now, s.stamp()); s.tagged(); new = r.take()
        if who != s.scored or s.due_score and now - s.due_score > 0 and now - s.score_at > 1: s.scored, s.due_score, s.score_at = who, 0, now; s.score()
        if ENDING and r.wants.get("complete") and s.index in CHAINED and "booked" not in s.told: s.told["booked"] = 1; s.round("booked")      # before the last film's record leaves, as the real servers did
        for k, (t, b) in new: s.put(k, t, bytearray(b))
        if new: s.busy = now, 0
        elif now - (b := s.__dict__.setdefault("busy", (now, 0)))[0] > 60 * (b[1] + 1): s.busy = b[0], b[1] + 1; s.log("   MISSION: nothing new for a minute; waited for: " + "; ".join(f"{x[0]}: {x[2]}" for x in r.waits() if x[2] and "main" in x[0])[:600])
        if os.environ.get("D1_STORYLOG") == "1" and now - s.__dict__.get("noted", 0) > 2: s.noted = now; s.note(r, here)
        w = r.wants; a = w.pop("region", None); now_ = repr([w.get(x) for x in ("phase", "state", "time_of_day")])
        if now_ != s.phase_ and s.__dict__.get("home_at", 1): s.phase_ = now_; s.set(s.life, s.lasts(match.PLAY)); s.log(f"   MISSION: phase {w.get('phase')}, state {w.get('state')}"); s.clock()      # the lifetime has a clock of its own in it and wipes ours
        sp = w.get("region_spawn")
        if a is not None and now - s.__dict__.get("film_off", 0) < 1.5: w["region"], a = a, None      # a film that ends has to end in its own area: first off, then away
        if s.__dict__.pop("resumes", None) and w.get("phase") and (b := w["phase"].get("bubble")) is not None and a is None and s.area(here[0]) >> 3 != b: a = next((x for x in s.ground if x >> 3 == b), None); s.log(f"   MISSION: begins in phase {w['phase'].get('name')}, area {a}")
        if a is not None and a != here[0].match.region:
            if sp: s.spawns[a] = sp
            s.go_to(a)
        if (a := w.pop("portal", None)) is not None and any(getattr(h, "stands", None) != a for h in here): s.go_to(a)      # a gateway goes by where people stand, not by the last area they were sent to: they may have walked away from it since
        if (w.get("ended") or (w.get("complete") or s.OVER == match.POSTGAME) and (w.get("state") or 0) >= 5) and not s.__dict__.get("over_"): s.over_ = 1; s.home_at = now + (6 if s.index in CHAINED or r.only_films else 30); x = next((x["complete"] for x in s.steps if x.get("complete")), None); s.clock(); s.complete(x or s.named()); __import__("kills").ended(s)      # a strike says no "complete", only the phase; until 30 Dec 2026 it was over for us when its page had come already, and what was won came too late for it
        fetch.look(s, now, here)      # whoever is left behind is brought to the team, D1_FETCH
    rules_, told_kills, scored, due_score, score_at = {}, (), None, 0, 0      # rules the activity adds to the game's own (strike.py); of the scoreboard: the last kills told, whose rows it had, when something new came, when it went out
    OVER = property(lambda s: match.OVER if not s.run or s.run.only_films or s.index in CHAINED else match.POSTGAME)      # the last phase. The real servers told 6, 30 s later 7, and no 8, in all nine recorded strikes and in The Dark Within: 7 is the page with the results, 8 sends everybody away before it is seen. 8 only after films
    # ---- the page after it: who did what (phase 7 shows the last scoreboard that came before it, and nothing else; without one it waits for ever)
    def score(s):
        """The scoreboard's record: a row for everybody, with the 23 numbers that the game's lists for missions and strikes have (statdefs 0x80aa3d95 and 0x80aa3d96); which of them the page shows, the lists say themselves. Raids and arenas have other lists: left out. The rules (one row for everybody from the start, the last one before phase 7, a new one at most each second): Project Tiger, story_scoreboard.rs."""
        import host; kind = (host.ACTIVITIES.get(s.index, {}).get("type") or "").upper()
        if not s.board or "RAID" in kind or "ARENA" in kind or s.__dict__.get("over_") and not s.__dict__.get("home_at"): return
        n_, at_ = __import__("kills").columns(s.index) or (23, None); v = bytearray(0x4D50); l = sorted(s.seats.items()); match.put(v, 0, "i", len(l)); match.put(v, 0x4D3C, "I", match.EMPTY)      # some strikes have a list of their own
        for i, (n, h) in enumerate(l):
            at = 0x10 + 0x4A0 * i; v[at:at+8] = h.join[0x28:0x30][::-1]; v[at+8] = bool(s.alive(h)); x = s.__dict__.get("did_", {}).get(bytes(h.join[0x20:0x28]), {}); match.put(v, at + 0xC, "i", n_); [match.put(v, at + 0x10 + 4 * c, "f", y) for c, y in (((c, x.get(k, 0)) for c, k in at_.items()) if at_ else ((c, y) for c, y in x.items() if c < 23))]; s.prize_row(v, at, h)
        s.set(s.board, (0x808008D0, v))
    def tally(s, host, names, b):
        """A kill or a death, out of its event: who did it, who helped, how. Two consoles may tell the same one: it counts once."""
        k = schema.kill(b)
        if not k: return
        now, mark = time.time(), b[13:]; s.told_kills = [x for x in s.told_kills if now - x[0] < 2]; did = s.__dict__.setdefault("did_", {}); of = {bytes(h.join[0x28:0x30])[::d]: bytes(h.join[0x20:0x28]) for h in s.seats.values() for d in (1, -1)}
        if any(x[1] == mark and x[2] != host.seat for x in s.told_kills): return
        s.told_kills.append((now, mark, host.seat)); by, who = of.get(k[0]), of.get(k[1]); add = lambda w, c: did.setdefault(w, {}).__setitem__(c, did[w].get(c, 0) + 1)
        if who: add(who, DEATHS)
        elif FOE in names and by: [add(by, c) for c in {0, *(HOW[x] for x in names if x in HOW)}]; [add(w, 1) for w in {of[x] for role, x in k[2] if role < 2 and x in of} - {by}]
        else: return
        s.due_score = s.due_score or now
    def clock(s):
        """"Mission end: seconds remaining" shows the lifetime's clock, as at the end of a match (match.py go). Until 30 Dec 2026 nobody set it here, and it stood at 0 for the whole half minute until the page with the results. After the lifetime's record, never before it."""
        if s.timer and s.OVER == match.POSTGAME and s.__dict__.get("over_") and (left := (s.__dict__.get("home_at") or 0) - time.time()) > 0: s.set(s.timer, match.timer(left, s.stamp()))
    def lasts(s, phase): t, v = match.lifetime(phase, s.rules_); return t, s.rescued(fetch.write(s, bytearray(s.run.lifetime(v))))
    def rescued(s, v):
        """The spot that gave a body after another one had given none (pve.black) stays the one for that area."""
        x = s.__dict__.get("rescue_")
        if x and (struct.unpack_from("<iI", v, 0x4C8) == (x[0], x[2]) or struct.unpack_from("<i", v, 0x4C8)[0] == -1 and time.time() - x[3] < 30): struct.pack_into("<iI", v, 0x4C8, *x[:2])
        return v
    def note(s, r, here):
        """Tests (tools/storyflight.py): D1_USER/story.now, what the script waits for, which way points are on and who stands where."""
        f = os.path.join(os.environ.get("D1_USER") or ".", "story.now"); on = [f"{k[0]:08x}:{k[1]}:{k[2]}" for k, (v, _) in s.values.items() if k[1] == 29 and len(v[1]) > 4 and v[1][4]]
        try:
            with open(f + ".new", "w", encoding="utf-8") as h: json.dump(dict(activity=s.index, phase=(r.wants.get("phase") or {}).get("name"), state=r.wants.get("state"), waits=[[x[0], x[2], x[3]] for x in r.waits() if x[2]], on=on, crossed=[f"{k[0]:08x}:{k[1]}:{k[2]}" for k in s.crossed], areas=dict(s.stood_in), up=dict(s.up), alive=[[q.name, q.want() - q.dead] for q in s.squads.values() if q.want() and not q.gone]), h)
            os.replace(f + ".new", f)
        except (OSError, ValueError): pass
    def put(s, key, t, m):
        """A record; a squad's new orders are told to pve.py's count of the dead too."""
        if key[1] == 6 and not m[8]: s.film_off = time.time()
        s.set(key, (t, m)); q = s.squads.get(key)
        if q:      # an order in the same life (where they go, a new place) counts nobody anew: until 30 Dec 2026 it did, and a squad that was sent somewhere with its first ones dead was never beaten
            n = struct.unpack_from("<i", m, 0x2C)[0]; q.bodies = list(struct.unpack_from(f"<{max(0, min(n, 8))}h", m, 0x30)); life = struct.unpack_from("<I", m, 0x44)[0]; new = life != q.life or not q.lit; q.life = life; q.lit = time.time()
            if new: q.fresh()
            elif q.dead < q.want(): q.gone = None
            new and q.want() and s.log(f"   MISSION: {q.name} {q.bodies}, life {q.life}")
    def sense(s, host, p):
        old = {k: bytes(m) for k, m in host.seen.items() if k != "no"} if s.run else {}; pve.Pve.sense(s, host, p)
        if s.run:
            with s.lock:
                for k, m in list(host.seen.items()):
                    if k == "no" or old.get(k) == bytes(m): continue
                    q = s.squads.get(k); s.run.report(k, bytes(m)) if q is None or s.run.by_itself(k) else s.run.dead(k, q.want() - q.dead, q.dead, q.life)
    def recount(s, k, q): s.run and not s.run.by_itself(k) and s.run.dead(k, q.want() - q.dead, q.dead, q.life)
    def finish(s): s.round("end", **(dict(rest=round(s.home_at - time.time() + .5, 1)) if s.__dict__.get("home_at") and s.OVER == match.POSTGAME else {}))      # rest: the reward screen counts until the page is there
    def alive(s, h):
        """By his own console's report: +9 has appeared, and stays 1 while he lies dead; +10 is down (seen in our own log of 28 Dec 2026, and on an original PS3: 0 to 1 at a death, back at the return). Until 28 Dec 2026 only +9 was read, and no script ever heard of a death."""
        m = getattr(h, "said", None); return bool(m and m[9] and not m[10])
    def brief(s, r):
        """For tests, "films N" in mission.txt: the films that are over after N seconds. Only those that take the picture and so have a state of an area to themselves (script/films.py); one that plays in the world while everybody goes on walking stays whole: the Ketch over the Divide comes some 8 s after its film began, which lasts 110 (recorded first mission: Ad Astra, lovingly, Jim)."""
        return {k for k in r.sink.sent_films() if r.films.area(k) is not None}
    def off(s, k):
        """A film that was begun, off under a new number, as in Project Tiger's flown list. Only while its area is still there: left running it goes on in the dark for ever, and the picture stays black (seen 28 Dec 2026)."""
        v = s.values.get(k)
        if v and struct.unpack_from("<I", v[0][1], 4)[0]: m = bytearray(v[0][1]); struct.pack_into("<iI", m, 0, 0, struct.unpack_from("<I", m, 4)[0] + 1); m[8], m[9] = 0, 1; s.set(k, (v[0][0], m)); s.film_off = time.time(); s.log(f"   MISSION: film {k[2]} off")
    def skips(s):
        """D1_USER/mission.txt for tests, read when it changes: "to N": all steps up to N come at once; "area N": everybody there."""
        try: f = os.path.join(os.environ["D1_USER"], "mission.txt"); t = os.path.getmtime(f)
        except (KeyError, OSError): return
        if t == s.__dict__.get("read") or s.stood is None and not s.run: return
        s.read = t
        with open(f) as x: l = x.read().split("\n")
        for w in (x.split() for x in l if x.strip()):
            if w[0] == "films": s.short = float(w[1])      # every film is over after so many seconds (its own script)
            if w[0] == "to" and not s.run:
                while s.at <= min(int(w[1]), len(s.steps) - 1): s.step(s.at)
            if w[0] == "area":
                if len(w) > 2: s.spawns[int(w[1])] = int(w[2], 0)
                s.go_to(int(w[1]))
            if w[0] == "life": s.set(s.life, match.lifetime(int(w[1])))
            if w[0] == "stop": [s.off(k) for k in list(s.values) if k[1] == 6]
    # ---- what consoles tell
    def heard(s, host, names, m, p):
        pve.Pve.heard(s, host, names, m, p); n = struct.unpack_from("<I", m)[0]; now = time.time()
        if "any_kill" in names:
            with s.lock: s.tally(host, names, bytes(m[0xD8:0xD8 + struct.unpack_from("<I", m, 0xD4)[0]]))
        for x in struct.unpack_from(f"<{min(n, 25)}I", m, 4):
            s.told_ = s.told_[-40:] + [(x, now)]
            for c in s.events.get(x, ()): s.gift(c)
            if s.run:
                with s.lock: s.run.incident(x, host.seat, trigger(m) if x == TRIGGER else None, m[0xD8:0xD8+struct.unpack_from("<I", m, 0xD4)[0]])
            if x == TRIGGER:
                k = trigger(m)
                if s.run: [s.gift(c) for c in s.events.get(f"{k[0]:08x}:{k[1]}:{k[2]}", ())]
                if k not in s.crossed: s.crossed.append(k); s.log(f"   MISSION: seat {host.seat} went through {k[0]:08x}:{k[1]}:{k[2]}")
# ---- the player of this very server, told by whoever runs the mission
SEEN = set()      # missions that are written down
WON = {}      # what the end of each brought, for whoever asks again
FOE, DEATHS = "0x9b60ab3f", 22      # the event "somebody killed an enemy", and the numbers of the scoreboard (statdefs 0x80aa3d95): 0 kills, 1 assists, 3 melee, 6 super, 8 grenade, 10 primary, 12 special, 14 heavy, 18 precision
HOW = {"0x723ef0e5": 18, "0xa3b5012e": 10, "0x2ee2104f": 12, "0xc7803293": 14, "0x596ad118": 3, "0x43ed578b": 6, "0xe8a01496": 8}      # events that come with it and ask nothing but this, by the filters in the game's own table of events (0x81656529)
ENDING = os.environ.get("D1_ENDING") == "1"      # tests: "completed" and the mission's own mark are written down before the last film and stay until the next activity begins (recorded first mission and City arrival; Ad Astra, city_arrival.go, guardian_final.go). Off: after the film, for 0.4 s. Project Tiger warns that a "completed" older than two seconds can stop the game ("unable to activity-chain"), so look at it in the game first
CHAINED = {164, 165} | ({204, 241} if ENDING else set())      # these go over into the next by themselves: the game does it when the profile's "completed" (+0x2C38) rises while one is still in it (Project Tiger, reward_tracker_gameplay.rs, flights 27 and 28)
VISIT = {}      # the last time our own game asked for a host (near.HELD, activity.py find_host): "at", and the mission it is in since then: "id", "act"; "done" when that was paid
def visit(i, act, begins=False):
    """Is this the mission our own game is really in? Each way into an activity begins with its question for the host, and that question comes from our game, not from whoever hosts: one question, one mission, paid once. The first "begin" after it says which. Until 30 Dec 2026 every new id was paid again.
    What goes over by itself (CHAINED) may be followed by the next without a question: whether the game asks there again was not looked at."""
    at = max(near.HELD.values(), default=None)
    if at is None: return False
    if VISIT.get("at") != at or begins and VISIT["id"] != i and VISIT["done"] and VISIT["act"] in CHAINED and act not in VISIT["were"]:      # never back to one that was: 164 and 165 in turn would have been paid without end
        if not begins or STAY.get("at") == at and STAY["act"] != act and VISIT.get("at") != at: return False
        VISIT.update(at=at, id=i, act=act, done=False, were=(VISIT["were"] if VISIT.get("at") == at else set()) | {act})
    return VISIT["id"] == i and VISIT["act"] == act
STAY = {}      # the same for what comes many times in one visit: "at", "host", "act", and for each sort [how many may come now, since when, how many came]
MOST = dict(goal=(2, 45, 60), event=(1, 240, 12), found=(6, 5, 300), fell=(4, 5, 300), felled=(12, .5, 9000), chest=(2, 60, 12), point=(2, 20, 16))      # at once, seconds until there is one more, in one visit: our own numbers, wider than anybody plays, only so that a host who makes things up gets little for it
def stay(i, act, what):
    """May this still be counted? Only from the host of the place our own game is in, for the activity that place is, and no more than MOST. Until 30 Dec 2026 the sender chose the number each was counted by, and 20 made-up goals and events were 86,000 experience."""
    import host
    at = max(near.HELD.values(), default=None); a = host.ACTIVITIES.get(act) or {}; k = (a.get("type") or "").upper(); now = time.time(); who = "-".join(i.split("-")[:2])
    if at is None or not any(x in k for x in {"goal": ("EXPLORE",), "event": ("EXPLORE",), "chest": ("RAID",), "point": ("RAID",)}.get(what, ("STORY", "STRIKE", "RAID", "ARENA", "EXPLORE", "QUEST", "NIGHTFALL"))): return False
    if ours(act, a.get("world")):      # these tell their beginning
        if (VISIT.get("at"), VISIT.get("id"), VISIT.get("act")) != (at, who, act): return False
    elif VISIT.get("at") == at: return False
    if STAY.get("at") != at: STAY.clear(); STAY.update(at=at, host=who.split("-")[0], act=act, n={}, ids=set())
    elif STAY["host"] != who.split("-")[0] or STAY["act"] != act and VISIT.get("at") != at: return False
    if what in ("goal", "event", "found", "fell", "felled") and i in STAY["ids"]: return False      # told twice
    STAY["act"] = act; most, every, all_ = MOST[what]; n = STAY["n"].setdefault(what, [most, now, 0]); n[0], n[1] = min(most, n[0] + max(0, now - n[1]) / every), now
    if n[0] < 1 or n[2] >= all_: return False
    n[0] -= 1; n[2] += 1; STAY["ids"].add(i); return True
def hear(q, log):
    """what: begin (the activity's number into the profile, before anything is won: the reward screen counts from then), give (a gun of the mission), end."""
    import base64
    try: m = json.loads(base64.urlsafe_b64decode(q)); what, act, me, i, c = str(m["what"]), int(m["act"]), f"{near.MINE:016x}" in m["who"], str(m["id"])[:60], int(m.get("item", 0))
    except (ValueError, KeyError, TypeError, OverflowError): return b"no"
    t = near.game(); import record
    if not me or not t or t.over or not t.player.chosen or not on() or not 0 < act < 0xFFFF: return b"not here"
    if what == "end" and i in WON: return WON[i]      # told again: the same answer, nothing is given twice
    p = t.player; again = VISIT.get("id") == i and VISIT.get("at") == max(near.HELD.values(), default=None)
    if what in ("goal", "event", "fell", "felled", "found") and not stay(i, act, what): log(f"   MISSION: {what} of {act} refused: not where our game is, or more than can be"); return b"not here"
    if what in ("goal", "event"):      # on patrol (payout.py, SMALL)
        import payout; payout.small(t, what, i, log, str((__import__("host").ACTIVITIES.get(act) or {}).get("world", ""))); return b"seen"
    if what == "fell": import engrams; engrams.fell(t, m, i, log); return b"seen"      # an enemy of ours left an engram
    if what == "felled": import kills; kills.felled(t, m, i, log); return b"seen"      # experience for enemies (kills.py)
    if what in ("begin", "give", "end", "booked") and not visit(i, act, what == "begin"): log(f"   MISSION: {what} of {act} refused: our game is in another activity"); return b"not here"
    if what == "begin" and again: return b"seen"      # told again because somebody else came
    if what == "begin":
        if p.track not in (None, 0xFFFF):
            p.track = 0xFFFF
            if ENDING and p.__dict__.get("latch"): p.latch = 0
            record.on() and record.leave(p)
            t.dress("without the last activity")
        p.track = act; record.on() and record.look(p, True); t.dress("with the mission"); log(f"   MISSION: {act} is written down as the activity one is in")
    elif what == "found": import findings; import host; findings.got(t, c, str(host.ACTIVITIES[act].get("world", "")), i, log)      # on patrol: a plant, a chest
    elif what == "give" and any(c in (v if isinstance(v, list) else [v]) for v in (data(act) or {}).get("events", {}).values()): give(t, c, log)      # only what this mission has to give
    elif what in ("end", "booked") and i not in SEEN:
        SEEN.add(i); VISIT["done"] = True; import random, threading; won = []; stays = m.get("rest"); stays = min(60.0, max(.4, stays)) if type(stays) in (int, float) else .4
        try: import story; x = story.done(p, act, random.Random(), log, won) if hasattr(story, "done") else None
        except ImportError: x = None
        if record.on() and record.mine(p).get("act") == act:      # all of it in one change, and it stays until the player has gone (record.left, from bap.py)
            record.finish(p, won); t.dress("with a mission done and completed"); log(f"   MISSION: {act} is completed, {len(won)} things to wear, until one leaves")
            if what == "end" and won: import objects; WON[i] = b"won " + json.dumps(dict(who=f"{near.MINE:016x}", got=[(objects.kind(c), objects.one(c).hex()) for c in won[:4]])).encode(); return WON[i]
            return b"seen"
        x is not None and t.dress("with a mission done")
        if act in CHAINED: p.track, p.latch = act, 1; t.dress("with the mission completed"); log("   MISSION: completed, the game goes on by itself")
        if what == "booked": return b"seen"      # stays until the next one begins
        def rest():
            if stays > .4 and p.track != act: return      # the next one has begun meanwhile
            p.latch = 0; p.track = 0xFFFF; t.over or t.dress("with the mission behind")
        threading.Timer(stays, rest).start()
        if won: import objects; WON[i] = b"won " + json.dumps(dict(who=f"{near.MINE:016x}", got=[(objects.kind(c), objects.one(c).hex()) for c in won[:4]])).encode(); return WON[i]
    return b"seen"
def gifts(d):
    """What the mission hands out, by the event a console tells: {number, or "group:class:number" of a place one goes through: guns}. The chest in the Wall was waited for as 1764 (Project Tiger's flight card), which never came: opened, it tells
    gather_material and 1131, tutorial_weapon_special, and stayed empty for whoever had no special weapon (Razer, 30 Dec 2026, 23:40)."""
    g = {int(k) if k.isdigit() else k: v for k, v in d.get("events", {}).items()}; 1764 in g and g.setdefault(1131, g[1764]); return g
CHEST = {3606: (3605, 3606, 3605)}      # the chest in the Wall: the Preacher Mk. 20 for a Titan and a Warlock, the Calcutta-LR2 for a Hunter. NOT out of a recording (nobody opens it there): it rests on the code of Project Tiger (instance.rs, rises_cache_open) and two films, a Warlock with the Preacher (youtube.com/watch?v=mGAvb6xhbXQ, 4:54) and somebody with the sniper (N_pR9SLiKYo, 15:05)
WAITS = 3.5      # seconds from the message to the gun in the hand, and a little
FILLS = {6: 2, 7: 3}      # by the gun's place: the effect of an Ammo Synthesis, of a Special Ammo Synthesis (uses.SYNTHS)
def fill(t, pl, log):
    """In the live game the rifle came with 25 rounds and well over a hundred more, the chest's gun with 17 or 18 (youtube.com/watch?v=mGAvb6xhbXQ, 3:32 and 5:02); here both were empty, and the Wall is full of Fallen (Razer, 31 Dec 2026). That was the mission's own doing
    and in no message of the recordings; the game's own way we have is what a synthesis does. None is used up, and the next one has not to wait. Once the gun is there: before that nothing is there to fill."""
    import bap, objects, uses; p = t.player
    if pl not in FILLS or not objects.ESTATE or not bap.CLOCK or not p.slots: return
    with p.lock: uses.kept(p).update(effect=FILLS[pl], until=uses.clock() + uses.LASTS)
    t.dress("with ammunition for it"); log(f"   MISSION: ammunition for the gun in place {pl}")
def give(t, c, log):
    """A gun of the mission, for a character who has none for that place yet (D1_STORY_GIVE=1, tests: for everybody); worn at once."""
    import career, objects, random, story
    if story.BARE(): c = CHEST.get(c, (c,) * 3)[t.player.look.cls]
    if c not in objects.item_table() or c in t.player.has(): return
    pl = objects.item_table()[c].get("place")
    if t.player.gear.get(pl) is not None and os.environ.get("D1_STORY_GIVE") != "1": return
    w = career.grant(t.player, c, random.Random()); w, h = w if isinstance(w, tuple) else (w, c); t.player.gear[pl] = h; story.BARE() and t.player.novice() and objects.LIGHTS.__setitem__(h, story.light_at(1)); t.player.save(); t.dress("with the mission's gun"); log(f"   MISSION: {objects.called(c)} {w}, worn")
    if story.BARE() and t.player.novice(): import threading; x = threading.Timer(WAITS, fill, (t, pl, log)); x.daemon = True; x.start()
