# SPDX-License-Identifier: GPL-2.0-or-later
"""Patrols one can play (D1_OPEN=1, on top of D1_PVE=1; without it nothing here is used): beacons that give a goal, the goal itself on the screen, its end, and the crashed Warsats. A class on pve.Pve, which has the areas and the enemies.
Order of the messages, the values of a beacon and of a Warsat: Ad Astra (lovingly, Jim): patrol_missions.go, patrol_scan.go, public_events.go. One goal for each player: Project Tiger, d1-activity/src/patrol_missions.rs (GPL-2.0-or-later). Which records belong together is data out of our own packages: tools/openworlddata.py -> D1_USER/open/WORLD.json.
What the game's files say and what not:
  known      which squad a "kill this one" goal means; what is scanned and by which number; that a Warsat takes 180 seconds to link and says itself when it is done (the object does that, no clock here)
  not known  which beacon gives which goal (here: any that has not just been done), how many "kill enemies" and "collect" want (D1_PATROL_KILLS=8, D1_PATROL_LOOT=5 .. give them; without it they are not given), when a second Warsat falls (D1_WARSAT; without it one for each area, as late as the first ones on record), when its next wave comes (here: when the last one is down), rewards
Orders in squads.txt besides those of pve.py: "goal NAME [SEAT]", "warsat [AREA]", "done [SEAT]"."""
import json, os, random, struct, time
import match, near, pve, schema, findings
from mission import TRIGGER, trigger
EMPTY = 0x811C9DC5; GOAL, FILTER, MONITOR = 32, 33, 28; NOBODY = struct.pack("<IBxh", EMPTY, 255, -1); PRESS, GIVE_UP = 0x80802F35, (0x80800587, 0x80800735)
CLEAR, CARD, TOLD, HOLD, REST = 1.3, 3.5, 2.7, 7.7, 12.9      # seconds, as Bungie's own server did it in the one patrol somebody recorded (Cosmodrome, "kill the target", 30 July 2026, in Ad Astra (lovingly, Jim), captures/ps3/traffic/20260730-222358): from the press till the beacons go and till the goal is on the screen; from the last kill till it says complete and till it is gone; from there till beacons offer again. For the other sorts of goals inferred
WALKER, MORE, COME, CREWS = 300, 3, 60, (90, 60, 60)      # seconds: to beat a Walker, until more of its crew come, until somebody has come to the first extraction crew, and for each of the three. All from one player's guide (bungie.net, forum post 71682455); Gamer Guides says 300 for the Walker too, and 121 s for a whole event of the other sort is on record
def walkers(v): return v if v in ("1", "alone", "once", "crew") else ""      # only these four are a yes: 0, no or a slip of the pen is not
WALKERS = walkers(os.environ.get("D1_WALKERS", ""))      # 1: they come. To find out what brings the game down: alone (without a crew), once (the crew does not come again), crew (without the Walker). Not set: the game crashed once 15 s after one had come (30 Dec 2026, exe+d9695a), and until that is understood they stay out
OFF, BACK = 61.6, 251.0      # seconds after a harvest
FIRST = 480.0, 500.0      # seconds an area is quiet before its first public event: 485 and 494 in the two on record from Bungie's server (5 November 2026; Project Tiger, public_events.rs). How long until a second one nobody has seen, so without D1_WARSAT there is only the first
SAID = 4.0      # half of what a Warsat's end stays on the screen; nobody has measured it
FULL, GATE, FALL, AGAIN, FILL = 100, 30, .45, 1.0, .1      # a race and a place to look at are shown as 0 to 100. A gate gives 30, 1 is lost every 0.45 s, a gate counts again after a second, a place fills by 1 each 0.1 s while somebody stands in it: measured on Bungie's own server in the Dreadnaught's quest Dread Patrol, whose race has the very card of the patrols (Project Tiger, deadflower_race.esu, quest_deadflower_mission1.esp). That the patrols count alike is inferred
SCAN = 2.0      # from the press to the end of a scan. The short scans of the missions last 1.25 to 2 s in videos (Project Tiger); a patrol's own was never timed
def on(): return os.environ.get("D1_OPEN") == "1"
def events(): return os.environ.get("D1_EVENTS") != "0"      # 0: no public events at all (Warsats, crews, Walkers), the rest of a patrol as before. The game crashed three times on 30 Dec 2026 while one was on; cause not known
def table(world):
    for d in filter(None, (os.environ.get("D1_OPENDATA"), os.environ.get("D1_USER") and os.path.join(os.environ["D1_USER"], "open"))):
        try:
            with open(os.path.join(d, world + ".json"), encoding="utf-8") as f: return json.load(f)
        except (OSError, ValueError): pass
def place(world):
    """Which class a world gets."""
    return Patrol if on() and table(world) else pve.Pve
def numbers(name, least=1):
    try: l = [float(x) for x in os.environ.get(name, "").split(",") if x.strip()]
    except ValueError: l = []
    return l if len(l) >= least else None
def key(l): return int(l[0], 16), l[1], l[2]
def ref(k): return struct.pack("<IBxh", *key(k)) if k else NOBODY
put = match.put
# ---- the game's own records
def goal(k, stage=0, have=0, need=0, marks=(), mask=1, clock=None, from_=None, off=None):
    """A goal on the screen (0x80802A1B). stage: 0 none, 3 the one at hand, 4 done. marks: up to ten (kind, part of the map, place, what it stands at). from_: the thing whose own progress is shown; off: a volume in which the mark is not shown. mask: the players' seats."""
    b = bytearray(752); b[0] = stage; b[4:12] = ref(off); put(b, 16, "4xiiiiif", -0x80000000, 0x7FFFFFFF, 0, 0, 0, 1.0)
    if clock: b[16:44] = clock; b[0x2C] = 1
    put(b, 0x30, "ii", have, need); b[0x38:0x40] = ref(from_)
    for i in range(10): put(b, 0x44 + 64 * i, "8si12xf8s", NOBODY, -1, 1.0, NOBODY)
    for i, (kind, part, at, what) in enumerate(marks[:10]): b[0x40 + 64 * i] = kind; put(b, 0x4C + 64 * i, "i3f", part, *(at or (0, 0, 0))); b[0x60 + 64 * i:0x68 + 64 * i] = ref(what)
    put(b, 0x2C0, "I", mask); b[0x2D4:0x2DC] = NOBODY; put(b, 0x2E0, "I", EMPTY); return 0x80802A1B, bytes(b)
def said(tag, f, *v): b = bytearray(64); put(b, 0, "I", tag); put(b, 16, f, *v); return b
def use(mode, who=None, count=0, last=0): return said(0x80802140, "b3x8siB", mode, ref(who), count, last)      # mode 1: only whom the filter lets, 2: everybody but
def moved(at=0.0, count=0): return said(0x8080279A, "iifiifiif", 0, 0, 1.0, 0, 0, 0.0, count, 0, at)
def beacon(there): return [use(2 if there else 1, count=1), said(0x80802BA1, "B3x8sb3xIi2f", there, NOBODY, -1, EMPTY, 0, 0.0, 0.0), moved(float(there), 1)]
def capture(n, reset, held, who): return said(0x808029FE, "iiB3xi8s", n, reset, held, 0, ref(who))
def lets(*l):
    """A filter (0x80800750): nothing named = every player; ("token", number) = whoever carries it."""
    b = bytearray(400); put(b, 0, "I", len(l) or 1); put(b, 16, "I", 0x808008F2)
    for i, (_, x) in enumerate(l): put(b, 16 + 48 * i, "I", 0x80800952); put(b, 36 + 48 * i, "I", x)
    return 0x80800750, bytes(b)
def watch(who, n): return 0x808006EB, struct.pack("<8si", ref(who), n)
def talk(stamp): b = bytearray(32); put(b, 0, "iB", max(0, stamp - 1), 1); b[24:32] = NOBODY; return 0x808029A1, bytes(b)
def places(n, count):
    """An objective of squads with all its n places open."""
    b = bytearray(28); b[:n] = bytes([1 + count % 126]) * n; put(b, 24, "i", count); return 0x808004FA, bytes(b)
def body(m): return bytes(m[0xD8:0xD8 + struct.unpack_from("<I", m, 0xD4)[0]])
def whole(tag, b):
    """An event's body as this layout, or None if it is another."""
    try: m, _, n = schema.decode(tag, b)
    except (schema.Unknown, LookupError, ValueError, ArithmeticError, struct.error): return None
    return m if (n + 7) // 8 == len(b) and not int.from_bytes(b, "big") & (1 << 8 * len(b) - n) - 1 else None
def kind(site): return "walker" if "squad" in site else "crews" if "points" in site else "warsat"
class Patrol(pve.Pve):
    def __init__(s, recs, areas, rule, log, world=""):
        s.open_, s.own, s.jobs_, s.last, s.fall, s.kills = table(world) or {}, {}, {}, {}, {}, []; pve.Pve.__init__(s, recs, areas, rule, log, world); t = s.open_; s.begun = time.time()
        s.offers = {b["token"]: b for b in t.get("beacons", ()) if b["token"]}; s.meta = t.get("meta"); s.pick = {g["name"]: g for g in t.get("goals", ()) if g.get("sort") in ("target", "scan") or g.get("sort") in ("sight", "race") and g["part"] >= 0 or s.wanted(g.get("sort"))}
        for w in (*t.get("warsats", ()), *t.get("walkers", ()), *(dict(x, waves=[]) for x in t.get("crews", ()))):
            if events() and (kind(w) != "walker" or WALKERS): s.fall.setdefault(w["area"], dict(sites=[], n=0, step="", at=0.0, due=None))["sites"].append(w)
        if s.meta: s.set(key(s.meta), s.offer())
        for b in s.offers.values(): s.place(key(b["key"]), True, beacon(True))
        s.goods = {key(x["key"]): x for x in t.get("goods", ())}; s.lies, s.gone_, s.rest = {}, {}, {}      # where each of them lies now, and when what was taken
        log(f"   OPEN: {len(s.offers)} beacons, {len(s.pick)} goals, {sum(len(f['sites']) for f in s.fall.values())} Warsats, Walkers and crews" + ("" if t else ": NO DATA, make it with tools/openworlddata.py"))
    @staticmethod
    def wanted(sort):
        """How many of them; 0: nobody has said."""
        n = numbers({"kills": "D1_PATROL_KILLS", "loot": "D1_PATROL_LOOT"}.get(sort, "")); return int(n[0]) if n and 0 < n[0] < 1000 else 0
    # ---- one value for all, or one of its own for a console
    def mine(s, n, k, value):
        with s.lock: s.changed += 1; s.own.setdefault(n, {})[key(k)] = value, s.changed
    def message(s, host):
        with s.lock:
            o = s.own.get(host.seat)
            if not o: return pve.Pve.message(s, host)
            keep = s.values; s.values = {**keep, **o}
            try: return pve.Pve.message(s, host)
            finally: s.values = keep
    # ---- beacons and goals
    def offer(s):
        """The marks of the beacons: one for each part of the map, no more than ten."""
        l = {}; [l.setdefault(b["part"], (1, b["part"], b["place"], b["key"])) for b in s.offers.values()]; return goal(s.meta, 3, marks=list(l.values()), mask=0xFFFF)
    def beacons(s, only=None):
        """Beacons are the map's things, the same for all: away only when everybody has a goal. Put down anew, for one that was used gives nothing a second time."""
        there = any(s.idle(n) for n in s.seats) or not s.seats
        for b in s.offers.values() if only is None else [only]: s.place(key(b["key"]), there, beacon(there))
    def choose(s, n):
        l = [g for g in s.pick.values() if g["name"] != s.last.get(n)]; return random.choice(l) if l else None
    def accept(s, n, g, b=None):
        if n in s.jobs_ or n not in s.seats or not g: return
        j = s.jobs_[n] = dict(goal=g, have=0, need=s.wanted(g["sort"]) if g["sort"] in ("kills", "loot") else FULL if g["sort"] in ("sight", "race") else 1, at=0.0, scan=0.0); s.last[n] = g["name"]; s.log(f"   OPEN: seat {n} takes {g['name']}" + (f" at the beacon in part {b['part']}" if b else ""))
        now = time.time(); j["steps"] = [(now + CLEAR * bool(b), "clear", b), (now + CARD * bool(b), "card", b)]; s.rest.pop(n, None)
        if g["sort"] == "scan": s.set(key(g["filter"]), lets(("token", g["token"]))); s.place(key(g["thing"]), True, [use(1, g["filter"]), moved()]); s.set(s.players[n], s.record(n, s.seats[n]))
        if g["sort"] == "target": s.recs_of(g["target"]["area"]); s.target(g)
        if g["sort"] == "sight": s.look(n, j)
        if g["sort"] == "loot": s.loot(n, g, True)
        if g["sort"] == "race": [s.place(key(c), True) for _, c in g["gates"]]
        s.steps(n, now)
    def steps(s, n, now):
        """What of a goal's beginning is due."""
        j = s.jobs_[n]; due = [x for x in j["steps"] if now >= x[0]]; j["steps"] = [x for x in j["steps"] if now < x[0]]
        for _, w, b in due:
            if w == "clear": s.meta and s.mine(n, s.meta, goal(s.meta, mask=1 << n)); s.beacons(b if any(s.idle(x) for x in s.seats) else None)
            else: s.show(n)
    def idle(s, n): return n not in s.jobs_ and n not in s.rest
    def show(s, n):
        j = s.jobs_[n]; g = j["goal"]
        if any(w == "card" for _, w, _ in j["steps"]): return
        told = j["at"] and time.time() - j["at"] >= TOLD; at = [] if j["at"] or not g.get("nav") else [(9, g["part"], g["place"], g["nav"])] if g["sort"] == "scan" else [(1, -1, None, g["nav"])]      # the point in the map alone is enough for a mark: so do the missions' scripts (script/sink.py)
        s.mine(n, g["key"], goal(g["key"], 4 if told else 3, j["have"], j["need"], at, 1 << n, from_=g.get("shown") if not j["at"] else None, off=g.get("off") if not j["at"] else None))
    def look(s, n, j):
        """A place to walk into. A console says how many stand in it, and behind that the number it was asked with: an answer to an older question counts nothing."""
        g = j["goal"]; j["ask"] = s.watch_ = s.__dict__.get("watch_", 0) + 1; s.set(key(g["monitor"]), watch(None, j["ask"]))
        if g.get("attract"): s.mine(n, g["attract"], talk(s.stamp()))
    def looked(s):
        """Who has a place to walk into and stands in it. The report names nobody: of two with the same goal in one part of the map both have seen it."""
        for n, j in list(s.jobs_.items()):
            g = j["goal"]
            if g["sort"] != "sight" or j["at"] or s.area(s.seats[n]) >> 3 != g["part"]: continue
            if any((m := h.seen.get(key(g["monitor"]))) and m[0] and struct.unpack_from("<i", m, 4)[0] > 0 and struct.unpack_from("<i", m, 8)[0] >= j["ask"] for h in s.seats.values()):
                now = time.time()
                if not j.get("in"): j["in"] = now + 1.5 if not j.get("pinged") else now; j.get("pinged") or g.get("ping") and s.mine(n, g["ping"], talk(s.stamp())); j["pinged"] = True      # the fill began 1.5 s after the sound
                if now >= j["in"] + FILL: by = int((now - j["in"]) / FILL); j["in"] += by * FILL; s.score_(n, by)
            else: j["in"] = 0.0
    # ---- races
    def race_gate(s, t, on): s.set(key(t), (0x80800463, struct.pack("<Bxxxi", on, 0)))
    def race(s, now):
        """A console takes a gate's word "on" only while it stands in that part of the map (Project Tiger, flights of 27 Oct 2026), and a gate tells once: off, then on again."""
        for n, j in list(s.jobs_.items()):
            g = j["goal"]
            if g["sort"] != "race" or j["at"]: continue
            live = j.setdefault("live", {}); here = s.area(s.seats[n]) >> 3 == g["part"]
            for t, _ in g["gates"]:
                k = key(t)
                if not here: live.pop(k, None) is not None and s.race_gate(t, 0)
                elif live.get(k, 0) is not None and now >= live.get(k, 0): live[k] = None; s.race_gate(t, 1)
            if j["have"] and now - j["fell"] >= FALL: by = int((now - j["fell"]) / FALL); j["fell"] += by * FALL; j["have"] = max(0, j["have"] - by); s.show(n)
    def crossed(s, n, k):
        """Told by who went through."""
        [s.reached(f) for f in s.fall.values() if f["step"] == "crew" and key(f["near"]) == k]
        for x in ([n] if n in s.jobs_ else []):
            j = s.jobs_[x]; t = next((t for t, _ in j["goal"].get("gates", ()) if key(t) == k), None)
            if t and not j["at"] and k in j.get("live", {}) and j["live"][k] is None: now = time.time(); j["live"][k] = now + AGAIN; j["fell"] = now; s.race_gate(t, 0); s.score_(x, GATE); s.log(f"   OPEN: seat {x} went through gate {k[2]}, {j['have']} of {FULL}")
    def loot(s, n, g, on):
        """Enemies let fall what the goal asks for, by the game's own chances and only on the console of who has the goal. The number at the end makes it forget what still lay there."""
        s.watch_ = s.__dict__.get("watch_", 0) + 1; [s.mine(n, k, (0x80802317, struct.pack("<B3x8si", on, NOBODY, s.watch_))) for k, _ in g["drops"]]
    def target(s, g):
        """The one to be killed, with those around it."""
        for i, x in enumerate([g["target"], *g["others"]]):
            q = s.squads.get(key(x["key"]))
            if not q: s.log(f"   OPEN: {x['name']} is not known to this area"); continue
            if q.want() and not q.gone: continue
            if i and sum(p.want() - p.dead for p in s.squads.values() if p.area == q.area) + sum(x["bodies"]) > 38: continue
            s.light(q, x["bodies"], aim=q.aim)
    def light(s, q, bodies, **more):
        aim = more.get("aim"); t = s.open_.get("tasks", {}).get(f"{aim[0]:08x}:{aim[2]}") if aim else None; i = more.get("task", 0)
        if t and 0 <= i < len(t): more["selector"] = t[i]      # the number the real servers sent with a squad's place: 92 of 92 as the packages say (story part, 28 Dec 2026)
        pve.Pve.light(s, q, bodies, **more)
    def enter(s, area):
        pve.Pve.enter(s, area); s.lay(area)
        for j in s.jobs_.values():
            if j["goal"]["sort"] == "target" and not j["at"] and j["goal"]["target"]["area"] == area: s.target(j["goal"])
    # ---- chests and what grows
    def lay(s, area):
        """One of each kind of chest and plant at one of its places, by lot (as Project Tiger does, d1-activity/src/world_objects.rs). A chest that was opened comes back when an area is entered that nobody was in for a minute, like its enemies; how long the real servers waited is not known. A plant: grow()."""
        l = [k for k, x in s.goods.items() if area in x["areas"] and (k not in s.lies or k in s.gone_ and x["chest"])]
        for k in l: s.put_(k)
        if l: s.log(f"   OPEN: to find in area {area}: " + " ".join(f"{s.goods[k]['name']}@{','.join(str(round(a, 1)) for a in s.goods[k]['places'][s.lies[k]])}" for k in l))
    def put_(s, k): s.gone_.pop(k, None); s.lies[k] = i = random.randrange(len(s.goods[k]["places"])); s.place(k, True, spot=i)
    def grow(s, now):
        """What was harvested is switched off and grows again somewhere else, as recorded once (findings.py)."""
        for k, t in list(s.gone_.items()):
            if s.goods[k]["chest"]: continue
            if now - t >= BACK: s.put_(k)
            elif now - t >= OFF and s.lies[k] is not None: s.lies[k] = None; s.place(k, False)
    def took(s, n, token, at, names):
        """Told by whoever pressed: the number says only the sort, the place which one."""
        k = next((k for k, i in s.lies.items() if k not in s.gone_ and sum((a - b) ** 2 for a, b in zip(s.goods[k]["places"][i], at)) < 4), None)
        if k: s.gone_[k] = time.time()
        s.log(f"   OPEN: seat {n} took {s.goods[k]['name'] if k else 'something'}, {token:08x} at {[round(a) for a in at]} ({', '.join(names)})"); k and findings.tell(s, n, token); return k
    def score_(s, n, by=1):
        j = s.jobs_.get(n)
        if not j or j["at"]: return
        j["have"] = min(j["need"], j["have"] + by)
        if j["have"] >= j["need"]: j["at"] = time.time(); s.log(f"   OPEN: seat {n} has done {j['goal']['name']}"); __import__("payout").tell(s, [n], "goal"); s.clear(j, n)
        s.show(n)
    def clear(s, j, n=None):
        """What a goal put into the world goes, unless somebody else still needs it."""
        g = j["goal"]
        if g["sort"] == "loot": return n is not None and s.loot(n, g, False)      # each console has its own
        if any(x is not j and x["goal"] is g and not x["at"] for x in s.jobs_.values()): return
        if g["sort"] == "race": [(s.race_gate(t, 0), s.place(key(c), False)) for t, c in g["gates"]]
        if g["sort"] == "scan": s.place(key(g["thing"]), False, [use(1, g["filter"]), moved()]); [s.set(s.players[n], s.record(n, h)) for n, h in s.seats.items()]
        if g["sort"] == "target": [s.light(q, [0]) for x in [g["target"], *g["others"]] if (q := s.squads.get(key(x["key"]))) and q.want()]
    def finish(s, n, why):
        j = s.jobs_.pop(n, None)
        if not j: return
        s.log(f"   OPEN: seat {n}: {j['goal']['name']} is off the screen ({why})"); j["at"] or s.clear(j, n); s.mine(n, j["goal"]["key"], goal(j["goal"]["key"], mask=1 << n))
        if why == "done": s.rest[n] = time.time() + REST
        else: s.again(n)
    def again(s, n):
        """Beacons for him once more."""
        s.rest.pop(n, None)
        if s.meta: s.mine(n, s.meta, s.offer())
        s.beacons()
    def record(s, n, h):
        """What a player carries (+0x4C how many, +0x50 their numbers) decides what the Ghost may scan."""
        t, v = pve.Pve.record(s, n, h); v = bytearray(v); j = s.jobs_.get(n)
        if j and j["goal"]["sort"] == "scan" and not j["at"]: put(v, 0x4C, "iI", 1, j["goal"]["token"])
        return t, v
    # ---- what consoles tell
    def heard(s, host, names, m, p):
        pve.Pve.heard(s, host, names, m, p); b = body(m); n = host.seat
        with s.lock:
            if "kill" in names: return s.killed(host, b, p)
            if TRIGGER in struct.unpack_from(f"<{min(struct.unpack_from('<I', m)[0], 25)}I", m, 4): return s.crossed(n, trigger(m))
            x = whole(PRESS, b)
            if x:
                me = bytes(x[24:32]); n = next((i for i, h in s.seats.items() if me in (bytes(h.join[0x28:0x30]), bytes(h.join[0x28:0x30][::-1]))), n)      # who pressed stands in the event; the one who tells it can be another (Ad Astra, dark_within_ghost.go)
                t = struct.unpack_from("<I", x, 64)[0]; j = s.jobs_.get(n)
                if t in s.offers: s.log(f"   OPEN: seat {n} pressed a beacon ({', '.join(names)})"); return s.accept(n, s.choose(n), s.offers[t]) if not j else None
                if j and j["goal"].get("token") == t and not j["at"] and not j["scan"]: j["scan"] = time.time(); s.log(f"   OPEN: seat {n} scans")
                return
            x = findings.picked(b); n = findings.whose(s, x[0], n) if x else n; j = s.jobs_.get(n)
            if x:
                if j and j["goal"]["sort"] == "loot" and not j["at"] and x[1] in [t for _, t in j["goal"]["drops"]]: s.log(f"   OPEN: seat {n} picked one up ({', '.join(names)}), {j['have'] + 1} of {j['need']}"); s.score_(n)
                elif x[1] not in findings.GOLDEN: s.took(n, x[1], x[2], names)
                return
            for k in GIVE_UP:
                x = whole(k, b)
                if x and struct.unpack_from("<Q", x, 24)[0] == near.HOST_ID and n in s.jobs_ and not s.jobs_[n]["at"]: s.log(f"   OPEN: {', '.join(names)}"); return s.finish(n, "given up")
    def killed(s, host, b, p):
        f = getattr(schema, "kill", None); k = f(b) if f else None; who = next((n for n, h in s.seats.items() if k and k[0] and k[0] in (bytes(h.join[0x28:0x30]), bytes(h.join[0x28:0x30][::-1]))), None)
        if k is None: l = s.who(p); who = l[0][1] if l else host.seat
        now = time.time(); mark = b[13:]      # behind the teller's own head and count; the same death told by two consoles counts once
        s.kills = [x for x in s.kills if now - x[0] < 2]
        if who is None or any(x[1] == mark and x[2] != host.seat for x in s.kills): return
        s.kills.append((now, mark, host.seat)); j = s.jobs_.get(who)
        if j and j["goal"]["sort"] == "kills": s.score_(who)
    def sense(s, host, p):
        pve.Pve.sense(s, host, p)
        for a, f in s.fall.items():
            if f["step"] in ("down", "link") and s.holds.get(a >> 3) == host.seat and (m := host.seen.get(key(f["site"]["spawner"]))): s.warsat_says(a, f, bytes(m))
    def leave(s, host):
        n = getattr(host, "seat", None); here = s.seats.get(n) is host; pve.Pve.leave(s, host)
        if here:
            with s.lock: j = s.jobs_.pop(n, None); s.own.pop(n, None); s.rest.pop(n, None); j and not j["at"] and s.clear(j); s.seats and s.beacons()
    # ---- a Warsat: it falls, somebody sends the Ghost in, it links while somebody stands by it
    # Two other public events. A Fallen Walker with its crew: who destroys it in time wins (so does Project Tiger, d1-activity/src/public_events.rs). Extraction crews: three, each at its own drill, the next when the last is dead; the one on record was won with gold after 121 s.
    # Left out, as nothing says when or how: the ships that bring them, silver and bronze. The other two, "eliminate the target" and the Vex sacrifices, need to know how far an enemy has got, which no console tells.
    def bring(s, f, x, aim, tasks):
        """Not more in an area than for the waves at a Warsat; event_tick() asks again as long as there is no room."""
        q = s.squads.get(key(x["key"]))
        if q and sum(p.want() - p.dead for p in s.squads.values() if p.area == q.area and p is not q) + sum(x["bodies"]) <= 38: s.light(q, x["bodies"], aim=key(aim)); s.set(key(aim), places(max(1, len(tasks)), f["n"]))
    def walker(s, f):
        w = f["site"]; f.update(step="walker", at=time.time()); s.log(f"   OPEN: a Walker, {w['name']} in area {w['area']}, number {f['n']}"); s.warsat_show(f); [s.bring(f, x, w["aim"], w["tasks"]) for x in ([w["squad"]] if WALKERS != "crew" else []) + (w["waves"][0] if WALKERS != "alone" else [])]
    def crew(s, f, i):
        """The next one. The first is gone after a minute if nobody has come near or shot at it."""
        w = f["site"]; p = w["points"][i % len(w["points"])]; now = time.time(); old = f.get("near"); old and s.race_gate(old, 0)
        f.update(step="crew", wave=i, near=p["near"], met=now if i else None, since=now); i or f.update(at=now); s.log(f"   OPEN: extraction crew {i + 1} of {len(CREWS)}, {w['name']} in area {w['area']}, number {f['n']}"); s.warsat_show(f); s.race_gate(p["near"], 1); s.bring(f, p["squad"], p["aim"], p["tasks"])
    def reached(s, f):
        if f["step"] == "crew" and not f["met"]: f["met"] = f["since"] = time.time(); s.log("   OPEN: somebody is at the extraction crew"); s.warsat_show(f)
    def event_end(s, f, how):
        s.log(f"   OPEN: {f['site']['name']} is {how}, after {time.time() - f['at']:.0f} s"); s.warsat_end(f, how); f.get("near") and s.race_gate(f.pop("near"), 0)
        for x in (f["site"].get("squad"), *(p["squad"] for p in f["site"].get("points", ()))):
            if x and (q := s.squads.get(key(x["key"]))) and q.want() and not q.gone: s.light(q, [0])
    def event_show(s, f):
        w, step = f["site"], f["step"]; live = step in ("walker", "crew"); crew = "points" in w; i = f.get("wave", 0) if crew else 0; p = w["points"][i % len(w["points"])] if crew else None; many = len(CREWS) if crew else 1
        limit = f["at"] + WALKER if not crew else f["since"] + (CREWS[i] if f["met"] else COME); left = max(0, limit - time.time())
        s.set(key(w["objective"]), goal(w["objective"], 3 if live else 4 if step == "won" else 0, many if step == "won" else i, many, [(8, w["area"] >> 3, p["place"] if crew else w["place"], p["mark"] if crew else w["squad"]["key"])] if live else [], 0xFFFF, clock=match.timer(left, s.stamp())[1][:28] if live else None))
        x = dict(walker="announce", crew="announce" if not i and not f.get("met") else "engage" if not i else "update_wave", won="complete_gold", lost="complete_failure").get(step)
        if x in w["talk"]: s.set(key(w["talk"][x]), talk(s.stamp()))
    def event_tick(s, f, now):
        w = f["site"]
        if f["step"] == "walker":
            q = s.squads.get(key(w["squad"]["key"]))
            if q and q.gone: return s.event_end(f, "won")
            if q and not q.want() and WALKERS != "crew": s.bring(f, w["squad"], w["aim"], w["tasks"]); f["at"] = now; q.want() and s.warsat_show(f)
            if now - f["at"] >= WALKER: return s.event_end(f, "lost")
            for x in w["waves"][0] if WALKERS not in ("alone", "once") else ():
                if (q := s.squads.get(key(x["key"]))) and (not q.want() or q.gone and now - q.gone >= MORE): s.bring(f, x, w["aim"], w["tasks"])
        else:
            p = w["points"][f["wave"] % len(w["points"])]; q = s.squads.get(key(p["squad"]["key"]))
            if q and not q.want():      # its time does not run before it is there
                s.bring(f, p["squad"], p["aim"], p["tasks"]); f["since"] = now; q.want() and s.warsat_show(f)
            if q and q.dead: s.reached(f)
            if q and q.gone: return s.crew(f, f["wave"] + 1) if f["wave"] + 1 < len(CREWS) else s.event_end(f, "won")
            if now - f["since"] >= (CREWS[f["wave"]] if f["met"] else COME): s.event_end(f, "lost")
    def warsat(s, area=None, name=""):
        l = [a for a in s.fall if s.fall[a]["step"] == "" and (area is None or a == area) and any(s.area(h) == a for h in s.seats.values())]
        if not l: return s.log("   OPEN: no Warsat can fall where anybody is")
        a = random.choice(l); f = s.fall[a]; mixed = len({(kind(x)) for x in f["sites"]}) > 1; f.setdefault("from", random.randrange(len(f["sites"])) if mixed else 0); f["n"] += 1; l = [x for x in f["sites"] if name in x["name"]] or f["sites"]; f["site"] = l[(f["from"] + f["n"] - 1) % len(l)]
        if kind(f["site"]) != "warsat": f["due"] = None; return s.walker(f) if "squad" in f["site"] else s.crew(f, 0)
        f.update(step="down", ready=False, base=False, wave=-1, at=time.time(), due=None); s.log(f"   OPEN: Warsat {f['site']['name']} in area {a}, number {f['n']}"); s.warsat_show(f)
    def clocks(s):
        """FIRST,EVERY[,TO FIND,TO HOLD] in seconds (D1_WARSAT; "off": only by the order "warsat")."""
        t = numbers("D1_WARSAT", 2); return (*t, None, None)[:4] if t else (None,) * 4 if os.environ.get("D1_WARSAT") else (random.uniform(*FIRST), None, None, None)
    def warsat_show(s, f):
        if kind(f["site"]) != "warsat": return s.event_show(f)
        w, n, step = f["site"], f["n"], f["step"]; live, link = step in ("down", "link"), step == "link"; t = s.clocks(); t = t and t[3 if link else 2]; left = t and max(0, f["at"] + t - time.time())
        s.set(key(w["filter"]), lets()); s.place(key(w["spawner"]), live, [use(1, w["filter"], n, link), capture(n, 2 * n + link, not link, w["filter"])], again=step == "down" or not live)
        s.place(key(w["beacon"]), step == "down"); s.place(key(w["ghost"]), link); s.set(key(w["monitor"]), watch(w["filter"], n))
        if step != "link": [s.place(key(c), live) for c in w["covers"]]
        s.set(key(w["objective"]), goal(w["objective"], 3 if live else 4 if step == "won" else 0, 100 if step == "won" else 0, 100 if step else 0, [(8, w["area"] >> 3, w["place"], w["spawner"])] if live else [], 0xFFFF, clock=match.timer(left, s.stamp())[1][:28] if left and live else None, from_=w["spawner"] if live else None))
        x = dict(down="announce", link="engage", won="complete_gold", lost="complete_failure").get(step)
        if x in w["talk"]: s.set(key(w["talk"][x]), talk(s.stamp()))
    def wave(s, f, i):
        w = f["site"]; f["wave"] = i; s.set(key(w["aim"]), places(max(1, len(w["tasks"])), f["n"]))
        for x in w["waves"][i]:
            q = s.squads.get(key(x["key"]))
            if q and sum(p.want() - p.dead for p in s.squads.values() if p.area == q.area and p is not q) + sum(x["bodies"]) <= 38: s.light(q, x["bodies"], aim=key(w["aim"])); s.set(key(w["aim"]), places(max(1, len(w["tasks"])), f["n"]))
            else: s.log(f"   OPEN: no room for {x['name']}")
    def warsat_says(s, a, f, m):
        u = lambda o, c="i": struct.unpack_from("<" + c, m, o)[0]; w = f["site"]
        if u(0, "I") & 255 != s.placed.get(key(w["spawner"]), 0) & 255 or not m[4]: return
        for i in range(min(u(0x20, "I"), 3)):
            t, o = u(0x30 + 64 * i, "I"), 0x40 + 64 * i
            if t == 0x80802021 and f["step"] == "down" and u(o + 4) == f["n"]:
                if not m[o]: f["ready"] = True
                elif f["ready"]: f.update(step="link", at=time.time()); s.log("   OPEN: the Ghost is in the Warsat"); s.warsat_show(f); s.wave(f, 0); return
            elif t == 0x8080244D and f["step"] == "link":
                now = u(o, "b"), m[o + 1], u(o + 4), round(u(o + 0xC, "f"), 2)
                if now != f.get("told"): f["told"] = now; s.log(f"   OPEN: Warsat says side {now[0]}, held {now[1]}, number {now[2]}, {now[3]}")
                ours = now[0] in (0, match.TEAM0)
                if now[1] or now[2] != 2 * f["n"] + 1: continue
                if not ours: f["base"] = True
                elif f["base"]: return s.warsat_end(f, "won")
    def warsat_end(s, f, how):
        s.log(f"   OPEN: Warsat {how}"); f.update(step=how, at=time.time()); s.warsat_show(f); how == "won" and __import__("payout").tell(s, [n for n, h in s.seats.items() if s.area(h) >> 3 == f["site"]["area"] >> 3], "event")
        for w in f["site"]["waves"]: [s.light(q, [0]) for x in w if (q := s.squads.get(key(x["key"]))) and q.want()]
    # ---- the beat
    def tick(s):
        pve.Pve.tick(s); now = time.time()
        with s.lock:
            for n, j in list(s.jobs_.items()):
                g = j["goal"]; q = s.squads.get(key(g["target"]["key"])) if g["sort"] == "target" else None
                s.steps(n, now)
                if j["at"]:
                    if now - j["at"] >= HOLD: s.finish(n, "done")
                    elif now - j["at"] >= TOLD and not j.get("told"): j["told"] = True; s.show(n)
                elif q and q.gone: [s.score_(x) for x, y in list(s.jobs_.items()) if y["goal"] is g]
                elif j["scan"] and now - j["scan"] >= SCAN: s.score_(n)
            [s.again(n) for n, x in list(s.rest.items()) if now >= x]; s.looked(); s.race(now); s.grow(now); t = s.clocks()
            for a, f in s.fall.items():
                here = any(s.area(h) == a for h in s.seats.values())
                if f["step"] == "" and t:
                    if f["due"] is None and here and (wait := t[1] if f["n"] else t[0]) is not None: f["due"] = now + wait
                    if here and f["due"] and now >= f["due"]: s.warsat(a)
                elif f["step"] in ("walker", "crew"): s.event_tick(f, now)
                elif f["step"] in ("down", "link"):
                    limit = t and t[3 if f["step"] == "link" else 2]
                    if limit and now - f["at"] >= limit: s.warsat_end(f, "lost")
                    elif f["step"] == "link" and here:
                        l = [s.squads.get(key(x["key"])) for x in f["site"]["waves"][f["wave"]]]
                        if all(q is None or not q.want() or q.gone for q in l) and f["wave"] + 1 < len(f["site"]["waves"]): s.wave(f, f["wave"] + 1)
                elif f["step"] in ("won", "lost") and now - f["at"] >= 2 * SAID: f["step"] = ""; s.set(key(f["site"]["objective"]), goal(f["site"]["objective"], mask=0xFFFF))
    def order(s, text):
        rest = []
        for l in text.splitlines():
            w = l.split()
            if w and w[0] in ("goal", "warsat", "done"):
                try:
                    if w[0] == "warsat": s.warsat(int(w[1]) if len(w) > 1 else None, *w[2:3])
                    elif w[0] == "done": s.score_(int(w[1]) if len(w) > 1 else min(s.seats), 1000)
                    else: n = int(w[2]) if len(w) > 2 else min(s.seats); s.finish(n, "another one was ordered"); s.accept(n, next((g for g in s.open_.get("goals", ()) if g["name"] == w[1] and g["sort"] != "other"), None))
                except (ValueError, KeyError): s.log(f"   OPEN: not understood: {l[:60]!r}")
            else: rest.append(l)
        pve.Pve.order(s, "\n".join(rest))
