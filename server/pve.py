# SPDX-License-Identifier: GPL-2.0-or-later
"""Places with the game's own enemies: patrols, and with a plan of their own story missions, strikes and raids (D1_PVE=1; without it nothing here is used). Begun 28 Dec 2026.
What stands where is data, not code:
  server/data/pve/WORLD.json   every squad of every area, its name, its authored size and its objective (tools/pvedata.py, out of the game's packages)
  server/data/pve/retail.json  what the real servers put into some open areas (Project Tiger's recordings)
  server/data/pve/plans.json   {world: {"start": area, "most": bodies, "back": seconds, "areas": {area: ["GROUP:NUMBER=BODIES", ..]}, "steps": [{"name", "when": [..], "do": [..]}]}}; what a world does not say is taken from "*"
when: "start", "area N", "cleared GROUP:NUMBER ..", "after SECONDS NAME" (a step), "told WORD" (an event a console reports). do: the orders of order().
Orders also come from D1_SQUADS and D1_USER/squads.txt, read again when it changes: GROUP:NUMBER=2 or =1,3 (bodies of each kind of unit), with /TASK/SELECTOR/OBJECTIVE behind it; "back SECONDS"; "wake" (all once more); "step NAME".
One console runs an area's enemies: whoever has been there longest; the others see its bodies. The records, the rule for a death, the counts of the open areas and the limit on bodies: Project Tiger (d1-preservation: squad_kill.rs, squad_sense.rs, squad_units.rs,
sensor_plane.rs, public_areas.rs, tower_retail.rs, docs/activity/ai-actor-budget-and-corpses.md, world-loading.md; GPL-2.0-or-later); this is a rewrite."""
import findings
import json, os, random, re, struct, time
import match, schema
HERE = os.path.dirname(os.path.abspath(__file__)); SQUAD, MEMBER, AIM = 1, 2, 3; VALUE = 0x8080071E; REPORT = {AIM: (0x80800830, bytes(632))}
KINDS = ("ACTIVITY_TYPE_EXPLORE", "Strike", "QUEST", "QUEST_SOLO", "ARENA", "ARENA_CHALLENGE"); BEGIN = ("ACTIVITY_TYPE_RAID", "RAID_", "STRIKE", "STORY", "ACTIVITY_TYPE_STORY", "ACTIVITY_TYPE_STRIKE", "ACTIVITY_TYPE_NIGHTFALL")
NOT_ALONE = re.compile(r"dropship(?!.*troop)|event|ring_of_blood|core_blight|vip|sq_patrol|(^|_)pow(_|\.)|ambush|reinforce|wave|taken_(invasion|hunt)|champ|strike\d|key_major|mimic_chest|siva_door|sp_td_")      # not switched on by themselves: ships, public events (the Taken's too), patrol targets, champions somebody calls, a strike's own, chests that bite, the second of two casts for one spot
OF_A_QUEST = re.compile("_of_crota")      # a group with one of these belongs to that quest as a whole
def ours(a):
    """Is this activity (a row of activities.tsv) one with the game's enemies, and are they allowed?"""
    k = a.get("type", ""); return os.environ.get("D1_PVE") == "1" and (k in KINDS or k.startswith(BEGIN))
def data(n):
    try:
        with open(os.path.join(HERE, "data", "pve", n + ".json"), encoding="utf-8") as f: return json.load(f)
    except OSError: return {}
def plan(world): p = data("plans"); return {**dict(most=26, back=120), **p.get("*", {}), **p.get(world, {})}      # 26 bodies an area: the game has room for 40, corpses count, above 38 they vanish at once (Project Tiger, measured on the PS4)
def region(a, w):
    """Where to start: D1_REGION, the plan, else the first private area; a public one wants a second host (README, the Lighthouse)."""
    if os.environ.get("D1_REGION"): return int(os.environ["D1_REGION"])
    s = plan(a.get("world")).get("start"); p = a.get("private_start", "-"); return s if s is not None else int(p) if p.isdigit() else int(a.get("start_region") or 0)
def squad(bodies, life=0, kill=1, task=0, selector=0, aim=None, flags=()):
    """A squad's record. +0 the objective it belongs to (without one it stands at its spot), +0x10 flags, +0x2C bodies of each kind of unit, +0x44 its life's number: only a new one clears away what is left of the last, +0x74 how those go (0 gone, 1 killed), +0x68 selector, +0x6C which place of the objective."""
    v = bytearray(match.SOMEBODY); b = list(bodies)[:8]
    if any(not 0 <= n <= 15 for n in b): raise ValueError(f"bodies {b}")
    v[0x30:0x40] = bytes(16); struct.pack_into(f"<i{len(b)}h", v, 0x2C, len(b), *b); struct.pack_into("<I", v, 0x44, life); v[0x74] = kill; struct.pack_into("<ii", v, 0x68, selector, task)
    if aim: struct.pack_into("<IBxh", v, 0, aim[0], AIM, aim[2])
    if flags: struct.pack_into(f"<I{len(flags[:4])}I", v, 0x10, len(flags[:4]), *flags[:4])
    return VALUE, bytes(v)
def armed(): v = bytearray(28); v[0:3] = b"\2\2\2"; v[0x18] = 2; return 0x808004FA, bytes(v)      # an objective with three places, all open, as the real servers sent it
class Squad:
    """One squad and what became of it. A body leaves its place when it walks off with an objective, so "in place" is not "alive": the dead are counted by the counters (+0x20, one for each side), which go up with every body taken away."""
    def __init__(s, key, area, name="?", authored=None, aim=None): s.key, s.area, s.name, s.authored, s.aim = key, area, name, authored or [1], aim; s.bodies, s.more, s.life, s.lit = [], {}, 0, 0.0; s.fresh()
    def fresh(s): s.base, s.place, s.dead, s.gone, s.fell = None, 0, 0, None, None
    def want(s): return sum(s.bodies)
    def value(s): return squad(s.bodies or [0], s.life, **s.more)
    def ask(s, bodies, now, **more):
        s.life += s.lit > 0; s.bodies, s.more, s.lit = list(bodies), more, now; s.fresh()
    def report(s, m, now, killed=0.0):
        """What the console that runs it says. -> bodies newly dead. killed: when a player's last kill was told."""
        u = lambda at: struct.unpack_from("<I", m, at)[0]
        if u(0) != s.life or u(0x1C) > 8 or not s.want(): return 0
        place, c = u(12), sum(struct.unpack_from("<8i", m, 0x20)); was, s.place = s.place, place
        if s.base is None: s.base = c; return 0
        d = max(0, min(s.want(), c - s.base)); new = max(0, d - s.dead)
        if not new and place < was and now - killed < .5 and s.dead < s.want(): s.base -= 1; new = 1      # a named one dies without the counter
        s.dead += new
        if s.dead >= s.want() and place == 0 and s.gone is None: s.gone = now
        return new
class Pve(match.Place):
    WALKS = True      # host.py: people walk from area to area here
    COUNT = Squad      # strike.py has one of its own
    def __init__(s, recs, areas, rule, log, world=""):
        mine = {r[0] for r in recs if r[1] == match.PLAYER}; recs = sorted(recs, key=lambda r: r[0] not in mine)      # the players' own group first: a patrol has more than one "lifetime", and Game takes the first
        match.Place.__init__(s, recs, areas, rule, log, world); s.players = [r[:3] for r in recs if r[1] == match.PLAYER][:16]; s.rule = dict(s.rule, teams=1)      # one side for all: with 0 everybody is for himself, and friends would be enemies
        s.plan, s.places, s.squads, s.here, s.holds, s.turn = plan(world), {}, {}, set(), {}, {}; s.file, s.done, s.kill = None, {}, 0.0; s.first = None; s.book = data(world).get("areas", {})
        s.known = {int(a) for a in s.book}; log(f"   PVE: {world}, {len(s.known)} areas known" + ("" if s.book else ": NO DATA, make it with tools/pvedata.py")); s.start = time.time()
    # ---- areas
    def whereabouts(s, h, known):
        """-> (the area a console says it stands in, or None if that does not count yet; the bubble its player's record names, or None). For area() here and in mission.py.
        The two can differ for good: in the story and on patrol the record went on naming the area one came from (seen 29 and 30 Dec 2026, activities 168 and 93: nothing lived in the next area, no trigger was heard). Then the later word counts, when it has stood for a second and a half."""
        a = getattr(h, "stands", None); m = getattr(h, "said", None); b = m[0] if m and m[0] != 255 else None; t = getattr(h, "stood", 0)
        return a if a in known and (b in (None, a >> 3) or t > getattr(h, "arrived", (0,))[0] and time.time() - t > 1.5) else None, b
    def area(s, h):
        """Where a console is: the area its message 21 names (host.walks). Its player's record (+0) names only the bubble, area >> 3; before both, where it is going or where the match began.
        See whereabouts() for when the two differ."""
        a, b = s.whereabouts(h, s.known)
        if a is not None: return a
        g = getattr(h, "goal", None); now = g if g in s.known else s.match_region(h)
        return now if b is None else next((x for x in (now, *sorted(s.known)) if x >> 3 == b), now)
    def room(s, area):
        """The players' records of an area. The public parts of a map have a set of their own beside the one that all have, and in 53 of 130 worlds they come first there: a console reports its player by the first set of the area it stands in, and shows by it who is there."""
        l = s.__dict__.setdefault("rooms", {})
        if area not in l: l[area] = [r[:3] for r in s.recs_of(area) if r[1] == match.PLAYER][:16]
        return l[area]
    def rehouse(s):
        """Everybody's record goes along into the set of the area they are in, and those who are elsewhere stand in it too. Until 30 Dec 2026 the set of the first area counted for good: in the dome of 168 nobody's record was told or heard any more, and the page with the results stayed empty."""
        for n, h in s.seats.items():
            l = s.room(s.area(h))
            if n < len(l) and n < len(s.players) and l[n] != s.players[n]:
                m, b = h.seen.get(l[n]), getattr(h, "said", None)
                if m and b and m[0] != b[0] == s.area(h) >> 3: h.seen[l[n]] = bytearray(b)      # what it said in there on an earlier visit names the part it then went to: read again it sent everybody back and forth ten times a second, for ever (a wipe on the strikes' own test)
                s.players[n] = l[n]; s.people = None; s.log(f"   PVE: seat {n} has its record in {l[n][0]:08x} now")      # people: the script hears anew which record is whose (mission.py)
                if n in s.__dict__.get("here", ()): s.set(l[n], s.record(n, h))
        for l in {tuple(s.room(s.area(h))) for h in s.seats.values()}:
            for n, k in enumerate(l):
                if n in s.seats and n in s.here and k != s.players[n]:
                    v = s.record(n, s.seats[n])
                    if s.values.get(k, (None,))[0] != v: s.set(k, v)
                elif n not in s.seats and k in s.values and n < len(s.players) and k != s.players[n]: s.values.pop(k)
    def strange(s, host):
        """The players' records that are not of the set of this console's area: it gets them empty, as ever."""
        l = s.room(s.area(host)); return {k for k in s.values if k[1] == match.PLAYER and k not in l} if l else ()
    def match_region(s, h): return h.match.region
    def ways(s, h):
        """The areas a console may walk into, for message 11 (host.members): the nearest numbers of a change first, as many as fit."""
        return sorted(s.known)
    def recs_of(s, area):
        import host
        if area not in s.places:
            r = host.area(s.world, area); mine = {x[0] for x in r if x[1] == match.PLAYER}; s.places[area] = sorted(r, key=lambda x: x[0] not in mine); have = {x[:3] for x in r}
            for g, n, name, size, aim in s.book.get(str(area), {}).get("squads", []):
                k = (int(g, 16), SQUAD, n)
                if k in have: s.squads.setdefault(k, s.COUNT(k, area, name, size, (k[0], AIM, aim) if aim is not None else None))
        return s.places[area]
    def enter(s, area):
        """Somebody is there for the first time: its enemies."""
        s.recs_of(area); l = [q for q in s.squads.values() if q.area == area]; s.log(f"   PVE: area {area}, {len(l)} squads known"); own = s.plan.get("areas", {}).get(str(area))
        if os.environ.get("D1_SQUADS") is not None: s.order(os.environ["D1_SQUADS"].replace(";", "\n"))
        elif own is not None: s.order("\n".join(own))
        elif not s.plan.get("steps"): s.ambient(area, l)
        s.when("area", str(area))
    def ambient(s, area, l):
        """An open area's own mix: the real servers' where it is known, else the authored squads one after the other while there is room."""
        room = s.plan["most"]; real = {a["group"]: a for a in data("retail") or []}; seen = set()
        for g in {q.key[0] for q in l}:
            a = real.get(f"{g:08x}")
            if not a: continue
            seen.add(g); take = []
            for kind, n, groups in a["slots"]:
                if kind == "all": take += [x for e in groups for x in e]
                elif kind == "pick": take += [x for e in random.sample(groups, min(n, len(groups))) for x in e]
                else:
                    for e in random.sample(groups, len(groups)):
                        z = sum(sum(x[1]) for x in e)
                        if z <= n: n -= z; take += e
            for num, bodies, task, sel, aim, flags, name in take:
                q = s.squads.get((g, SQUAD, num))
                if q and sum(bodies) <= room: room -= sum(bodies); s.light(q, bodies, task=task, selector=sel, aim=(g, AIM, aim), flags=flags)
        quest = {q.key[0] for q in l if OF_A_QUEST.search(q.name)}
        for q in l:
            if q.key[0] in seen or q.key[0] in quest or NOT_ALONE.search(q.name) or not 0 < sum(q.authored) <= room or max(q.authored) > 15: continue
            room -= sum(q.authored); s.light(q, q.authored, aim=q.aim, **({"selector": 1} if q.aim else {}))
        s.log(f"   PVE: area {area} has {s.plan['most'] - room} bodies")
    # ---- orders
    def order(s, text):
        for l in text.splitlines():
            w = l.split()
            if not w or w[0][0] == "#": continue
            try:
                if w[0] == "back": s.plan["back"] = float(w[1]); continue
                if w[0] == "wake": [s.light(q, q.bodies, **q.more) for q in list(s.squads.values()) if q.want()]; continue
                if w[0] == "step": s.step(w[1]); continue
                k, _, v = w[0].partition("="); g, n = k.split(":"); q = s.squads.get((int(g, 16), SQUAD, int(n))); v, *x = v.split("/"); b = [int(i) for i in v.split(",")]
                if not q: s.log(f"   PVE: no squad {k} where anybody has been"); continue
                aim = (q.key[0], AIM, int(x[2])) if len(x) > 2 else q.aim if len(x) > 0 else None
                if sum(p.want() - p.dead for p in s.squads.values() if p.area == q.area and p is not q) + sum(b) > 38: s.log(f"   PVE: {k} left out: more than 38 bodies in area {q.area}"); continue
                s.light(q, b, task=int(x[0]) if x else 0, selector=int(x[1]) if len(x) > 1 else 0, aim=aim)
            except (ValueError, IndexError): s.log(f"   PVE: not understood: {l[:60]!r}")
    def light(s, q, bodies, **more):
        squad(bodies, 0, **more)      # what cannot be sent is refused here, before anything changes
        with s.lock:
            q.ask(bodies, time.time(), **more); aim = more.get("aim")
            if aim: s.set(aim, armed())
            s.set(q.key, q.value()); s.log(f"   PVE: {q.name} ({q.key[0]:08x}:{q.key[2]}) {q.bodies}, life {q.life}" + (f", objective {aim[2]} place {more.get('task', 0)}" if aim else ""))
    # ---- steps: a mission as data
    def when(s, what, *w):
        for x in s.plan.get("steps", []):
            if x["name"] in s.done: continue
            for c in x["when"]:
                k, *a = c.split()
                if k == what and (k == "start" or k in ("area", "told") and a[0] == w[0]) or k == "cleared" == what and all((q := s.squads.get((int(i.split(":")[0], 16), SQUAD, int(i.split(":")[1])))) and q.gone for i in a) or k == "after" == what and a[1] in s.done and time.time() - s.done[a[1]] >= float(a[0]): s.step(x["name"]); break
    def step(s, name):
        x = next((x for x in s.plan.get("steps", []) if x["name"] == name), None)
        if x: s.done[name] = time.time(); s.log(f"   PVE: step {name}"); s.order("\n".join(x["do"]))
    # ---- what consoles are told
    def grant(s, h):
        """The areas this console runs (match.authority for all of them, here for some): a word that differs from the last makes it take over. The last slot, the world's own things, goes with the first console.
        First taken away, then given: an area another one still holds waits until that one has been told; and who has lost his last one gets the table all the same, with nothing in it for him. Until 28 Dec 2026 he got none and went on running it beside the next (rule: Ad Astra (lovingly, Jim), tower_shared_state.go)."""
        v = bytearray(4 + 12 * 65); mask = 0
        for slot, n in list(s.holds.items()):
            who = s.seats.get(n)
            if who is None or slot > 64: continue
            v[4+12*slot:12+12*slot] = who.join[0x10:0x18]; match.put(v, 12 + 12 * slot, "H", s.turn[slot])
            if n == h.seat and not s.held_by_other(slot, h): mask |= 1 << (64 - slot)
        had = getattr(h, "hands", None); h.hands = {slot for slot in s.holds if slot <= 64 and mask >> (64 - slot) & 1}
        return (mask, v) if mask or had else None
    def held_by_other(s, slot, h): return any(slot in getattr(x, "hands", ()) for x in s.seats.values() if x is not h)
    def sides(s, host, recs): return {r[:3]: REPORT[r[1]] for r in recs if r[1] in REPORT and r[4]}      # what we say in the consoles' stead
    def share(s):
        """Whoever has an area keeps it while they are there; then the next one there gets it. -> consoles that got something."""
        new = set()
        at = {n: s.area(h) >> 3 for n, h in s.seats.items() if h.playing or len(s.seats) == 1}
        for slot in {*at.values(), 64} if at else ():
            if (n := s.holds.get(slot)) in at and (slot == 64 or at[n] == slot): continue
            if n in s.seats: new.add(n)      # it has to hear that it runs this no longer
            s.holds[slot] = n = min(n for n, a in at.items() if slot in (a, 64)); s.turn[slot] = s.turn.get(slot, 0) % 65535 + 1; new.add(n); s.log(f"   PVE: seat {n} runs {'the world' if slot == 64 else f'area {slot * 8}'}")
        for slot, n in s.holds.items():      # what waited for the last one to let go
            if n in at and slot not in getattr(s.seats[n], "hands", ()) and not s.held_by_other(slot, s.seats[n]): new.add(n)
        return new
    def message(s, host):
        """As in a match, but every console gets the records of the area it is in, and the word on who runs it."""
        with s.lock:
            for n in s.share(): s.seats[n].due = (time.time(), time.time() + 2)
            now = s.changed; gen = s.__dict__.get("gen", 0); recs = s.recs_of(s.area(host)); due = getattr(host, "due", ()); not_ = s.strange(host); full = not host.playing or due and time.time() >= due[0]
            if full:
                if host.playing: host.due = due[1:]
                host.sent = now; return match.frame([r for r in recs if r[:3] == s.life] + [r for r in recs if r[:3] != s.life], {k: v for k, (v, _) in s.values.items() if k not in not_}, s.stamp(), 1, s.grant(host), gen, s.sides(host, recs))
            new = [r for r in recs if r[:3] in s.values and s.values[r[:3]][1] > host.sent and r[:3] not in not_]
            if new: host.sent = now; return match.frame(new, {k: v for k, (v, _) in s.values.items()}, s.stamp(), 0, None, gen)
            if time.time() - host.last > 0.08: return match.frame([], {}, s.stamp(), 0, None, gen)
    # ---- what consoles tell
    def sense(s, host, p):
        old = {k: bytes(m) for k, m in host.seen.items() if k != "no" and k[1] == SQUAD}; match.Place.sense(s, host, p); now = time.time()
        for k, m in list(host.seen.items()):
            q = s.squads.get(k) if k != "no" else None
            if q is None or bytes(m) == old.get(k): continue
            if s.holds.get(q.area >> 3) != host.seat: continue
            if now < getattr(host, "moved", 0) + 3: host.__dict__.setdefault("late", set()).add(k); continue      # an area that is only just being loaded: heard a little later (late())
            s.heed(q, m, now)
    def heed(s, q, m, now):
        was = q.place, q.dead; n = q.report(m, now, s.kill)
        if (q.place, q.dead) != was: s.log(f"   PVE: {q.name}: {q.place} in place, {q.dead} of {q.want()} dead" + (" CLEARED" if q.gone else ""))
        if q.gone and n: s.when("cleared")
        return (q.place, q.dead) != was
    def late(s, host, now):
        """What a console said of squads in its first three seconds in an area. A console tells only what is new: until 30 Dec 2026 such a report was lost, the first one dead was taken for the beginning of the count, and a squad of one could never be beaten."""
        l = host.__dict__.get("late")
        if not l or now < getattr(host, "moved", 0) + 3: return
        host.late = set()
        for k in l:
            q, m = s.squads.get(k), host.seen.get(k)
            if q and m and s.holds.get(q.area >> 3) == host.seat and s.heed(q, m, now): s.recount(k, q)
    def recount(s, k, q): pass      # mission.py: its script wants to know
    def record(s, n, h):
        """As in a social place, and somebody who fell may come back when he asks (+0x70, see match.Game.record)."""
        t, v = match.Place.record(s, n, h); v = bytearray(v)
        if n in s.__dict__.get("here", ()): v[0x70] = 1
        return t, v
    def tick(s):
        match.Place.tick(s); now = time.time()
        with s.lock:
            for n, h in list(s.seats.items()):
                s.late(h, now); m = getattr(h, "said", None)
                if m and m[9] and n not in s.here: s.here.add(n); s.set(s.players[n], s.record(n, h)); s.log(f"   PVE: seat {n} is in the place")
                for r in s.recs_of(s.area(h)):
                    if r[1] == match.LIFETIME and r[:3] not in s.values: s.set(r[:3], match.lifetime(s.phase)); h.due = (now, now + 2)      # an open world has a "lifetime" for each of its groups, and the game asks the FIRST in its own order (exe+ff36f0): left at phase 0 it loads for ever (seen 28 Dec 2026)
                a, was = s.area(h), h.__dict__.get("last_area"); h.last_area = a      # kept with the console: its own word arrives between two ticks, and a change seen only within one was missed (30 Dec 2026: back in the first area nobody fought any more)
                if was is not None and a != was:
                    h.moved = now; h.due = (now + .3, now + 2.5); s.log(f"   PVE: seat {n} from area {was} to {a}"); b = a >> 3; been = h.__dict__.setdefault("been", {was >> 3})
                    if b != was >> 3 and b in been and s.holds.get(b) == n:      # back again: it put the area down as it left, and only a word that differs from the last makes it take it up (93, 30 Dec 2026: it fought there and reported no squad any more)
                        s.turn[b] = s.turn.get(b, 0) % 65535 + 1; s.log(f"   PVE: seat {n} runs area {a} again"); again = getattr(s, "handed", None); again and again(b, h); h.__dict__.get("down_", set()).discard(b)
                    been.add(b)
                b = a >> 3; w = s.__dict__.get("wiping")
                if b in h.__dict__.get("down_", ()) and s.holds.get(b) == n and getattr(h, "stands", None) == a and not (w and w.get("load") not in (None, "done")):
                    # It put the part down (message 32) and its area is still, or again, in the same part: a film has an area of its own in the part it plays in, so the part never changed and nobody gave it back. From then on it took no word about anything there: the gate of the launch tubes stayed shut (174, 1 Jan 2027). Said as it leaves, the new word waits for it there: so it was flown, both ways of the film. What it put down stays without an owner: two of the locks hang in the open gate.
                    # Project Tiger found the same: the word for a part is spent with message 32, and the same word again leaves the game without it (d1-activity-host link/mod.rs, release_abdicated_word, GPL-2.0-or-later).
                    h.down_.discard(b); s.turn[b] = s.turn.get(b, 0) % 65535 + 1; h.due = (now, now + 2); s.log(f"   PVE: seat {n} put part {b} down (area {a}): it gets it again"); again = getattr(s, "handed", None); again and again(b, h)
                if h.playing and s.area(h) not in s.__dict__.setdefault("open", set()): s.open.add(s.area(h)); s.enter(s.area(h)); h.due = (now, now + 2)
            s.black(now)
            s.rehouse()
            if s.first is None and any(h.playing for h in s.seats.values()): s.first = now; s.when("start")
            s.when("after")
            try: f = os.path.join(os.environ["D1_USER"], "squads.txt"); t = os.path.getmtime(f)
            except (KeyError, OSError): t = None
            if t and t != s.file and s.first: 
                s.file = t
                with open(f) as x: s.order(x.read())
            if s.plan["back"]:
                for q in list(s.squads.values()):      # one at a time, and not while the last bodies still fall
                    if q.gone and now - q.gone >= s.plan["back"] and not s.plan.get("steps") and any(s.area(h) == q.area for h in s.seats.values()): s.light(q, q.bodies, **q.more); break
            for a in list(s.__dict__.get("open", ())):      # nobody there for a minute: the next visit finds it full again
                if any(s.area(h) == a for h in s.seats.values()): s.__dict__.setdefault("left", {}).pop(a, None)
                elif now - s.__dict__.setdefault("left", {}).setdefault(a, now) > 60 and not s.plan.get("steps"): s.open.discard(a); s.left.pop(a); s.holds.pop(a >> 3, None); [s.light(q, [0]) for q in s.squads.values() if q.area == a and q.want()]
    BLACK = 12.0; DEFAULT = 0x2EA8FB98      # FNV-1 of "default"
    def black(s, now):
        """Somebody is in the place by his own console's word, and no body comes: a black screen for good. Seen in two of 497 arrivals in our own flights (King's Fall with a starting spot that is on the game's list and still gives none, and the second player in Crota's End); in all others the body was there at most 7.9 s after that word, or after the film that was running. Then the place's default spot is named, once for each player. Why a spot of the list gives no body is not known. D1_BLACK=0: off."""
        if os.environ.get("D1_BLACK", "1") == "0" or s.__dict__.get("wiping") or s.__dict__.get("over_") or s.__dict__.get("home_at"): return
        for n, h in s.seats.items():
            b = h.__dict__.setdefault("body_", dict(got=False, film=False, since=None, done=False))
            if b["got"] or b["done"] or not h.playing or n not in s.here: continue
            if b["film"]: b["since"] = None; continue
            if b["since"] is None: b["since"] = now
            if now - b["since"] < s.BLACK: continue
            b["done"] = True; s.unblack(n, h)
    def unblack(s, n, h):
        a = getattr(h, "stands", None); a = s.area(h) if a is None or a < 0 else a; was = getattr(h.match, "spawn", match.EMPTY); r = getattr(s, "run", None); d = (getattr(r.facts, "doors", {}) if r else {}).get(a >> 3)
        say = f"   PVE: seat {n} is in area {a} for {s.BLACK:.0f} s and has no body (spot {was:08x})"
        if was in (match.EMPTY, s.DEFAULT): s.log(say + ": that is the default spot already"); return
        if d and s.DEFAULT not in d[1]: s.log(say + ": this part of the map has no default spot"); return
        s.log(say + ": it gets the default spot"); s.rescue_ = (a, s.DEFAULT, was, time.time()); s.__dict__.get("spawns", {}).pop(a, None); h.match.region, h.match.spawn = a, s.DEFAULT; h.say(1, 0x80800E76, h.match.state())
        for k in [k for k in s.values if k[1] == match.LIFETIME]:
            t, v = s.values[k][0]; v = bytearray(v); struct.pack_into("<iI", v, 0x4C8, a, s.DEFAULT); s.set(k, (t, v))
        h.due = (now := time.time(), now + 2)
    def leave(s, host):
        host.hands = set(); match.Place.leave(s, host); s.here.discard(getattr(host, "seat", None))
    def heard(s, host, names, m, p):
        b = host.__dict__.setdefault("body_", dict(got=False, film=False, since=None, done=False))      # black()
        if "player_spawned" in names: b["got"] = True
        elif "cinematic_started" in names: b["film"] = True
        elif "cinematic_finished" in names: b["film"] = False
        if any("kill" in x for x in names): s.kill = time.time()
        if "0x9b60ab3f" in names and "any_kill" in names:
            e, x = __import__("engrams").hashes(struct.unpack_from(f"<{min(struct.unpack_from('<I', m)[0], 25)}I", m, 4)), bytes(m[0xD8:0xD8 + struct.unpack_from("<I", m, 0xD4)[0]]); __import__("engrams").heard(s, host, e, x); __import__("kills").heard(s, host, e, x)      # what the enemy leaves behind, and the experience
        elif "any_kill" in names: __import__("kills").died(s, host, bytes(m[0xD8:0xD8 + struct.unpack_from("<I", m, 0xD4)[0]]))
        else: k_, b_ = __import__("kills"), bytes(m[0xD8:0xD8 + struct.unpack_from("<I", m, 0xD4)[0]]); k_.medal(s, host, names, b_); k_.orb(s, host, names, b_)
        findings.heard(s, host, m)
        for x in names: s.when("told", x)
