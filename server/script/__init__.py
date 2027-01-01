# SPDX-License-Identifier: GPL-2.0-or-later
"""Mission scripts: open(world) -> Run, or None if there is no script for that world or nothing is known of it yet.
  run.players([seats]) · run.region(seat, area) · run.report(key, bytes) · run.incident(number, seat, key, raw) · run.dead(key, n) · run.tick(now) ten times a second
  for key, value in run.take(): place.set(key, value)      run.wants: what is no record: area, phase, complete, wipe ..      run.save() -> open(world, saved=..)
The scripts: server/data/scripts.zip (Project Tiger, GPL-2.0-or-later and MIT; tools/packscripts.py). What the packages say of a world: D1_USER/facts/WORLD.json, made on each player's own PC (tools/scriptdata.py), never part of a release.
Everything here is one thread's work: call it under the place's lock. lang.py reads the language, host.py runs it, verbs.py is what it can say, sink.py writes the game's records."""
import io, json, os, struct, time, zipfile
from . import lang, host, sink, films
HERE = os.path.dirname(os.path.abspath(__file__)); PACK = os.path.join(HERE, "..", "data", "scripts.zip"); _pack = {}
FILM_OVER, FILM_SKIP, FILM_BEGAN, KILL, CROSSED, USED, PICKED, DESTROYED = 891, 1726, 2681, 1825, 3403, 3569, 3642, 1804      # numbers of the incidents in this build (server/data/incidents.tsv)
GATES = {("act_mars_m07_lowergarden", "phase_valley"): ((0xE80A9810, 0x530DB6CC), 0x866B68DF, 7, 41)}      # the Black Garden's gate on Mars, which no script names: it takes only a player who carries both numbers (the first to go in, the second to come out; both stand in our packages), its way in has to be there and its ring up (Ad Astra, seen in its game). When the real servers gave them is not known: Ad Astra after the six guards, here as long as the script is in the valley
PORTALS = {("mission_topknot", 0x0E42ADDB, 37): 0, ("mission_topknot", 0x0E42ADDB, 49): 128, ("mission_souvenir", 0x6828D1A7, 39): 32}      # Regicide: the gateway at the wall, the one in the tower; Last Rites: the way out of the Abyss
class Pack:
    """The scripts and their index, read once."""
    def __init__(s, path=PACK):
        with open_(path, "rb") as f: s.zip = zipfile.ZipFile(io.BytesIO(f.read()))
        j = lambda n: json.loads(s.zip.read(n)); x = j("index.json"); s.decl, s.start, s.phases = x["decl"], x["start"], x["phases"]; s.bundle = {int(k): v for k, v in x["bundle"].items()}; s.own = set(x["own"]); s.sleepy, s.many = set(x["sleepy"]), set(x["many"]); s.names = {k: tuple(v) for k, v in j("names.json").items()}; s.loot = j("loot.json"); s.has = set(s.zip.namelist()); s.homes = {}
        s.tasks = {o: {(int(n, 16) if n[:2] == "0x" else lang.fnv(n)): (v["row"], v.get("selector")) if isinstance(v, dict) else v for n, v in l.items()} for o, l in j("tasks.json").items()}
        for p in sorted(s.has):
            w = p.split("/")
            if w[0] == "es" and len(w) > 2: s.homes.setdefault(w[2].removesuffix(".es"), w[1])
        for w, p in s.start.items(): s.homes.setdefault(w, p.split("/")[1])
    def read(s, name): p = s.decl.get(name) or (name if name in s.has else None); return (s.zip.read(p).decode("utf-8"), p) if p else None
    def folder(s, p): x = p.split("/"); return "/".join(x[:3]) + "/" if len(x) >= 4 and x[0] == "es" else None
    def script(s, group, world):
        """Which script drives this group of the world's things: the world's own, else its planet's, else the common one."""
        l = s.bundle.get(group, []); pre = f"es/{s.homes.get(world)}/"; own = [f"{pre}{world}/"] + [f for f in [s.folder(s.start.get(world, ""))] if f and f.startswith(pre)]
        return next((p for p in l if any(p.startswith(o) for o in own)), None) or next((p for p in l if p.startswith(pre) and s.folder(p) not in s.own), None) or next((p for p in l if p.endswith(".bs")), None)
open_ = open
def pack():
    if "pack" not in _pack: _pack["pack"] = Pack() if os.path.exists(PACK) else None
    return _pack["pack"]
def facts(world):
    for d in filter(None, (os.environ.get("D1_FACTS"), os.environ.get("D1_USER") and os.path.join(os.environ["D1_USER"], "facts"))):
        try:
            with open_(os.path.join(d, world + ".json"), encoding="utf-8") as f: return json.load(f)
        except (OSError, ValueError): pass
def has(world): p = pack(); return bool(p and world in p.start)
def open(world, log=None, saved=None, options=None, seed=None, known=None):      # noqa: A001 (the interface's own word)
    p, f = pack(), known or facts(world)
    if not p or not f or world not in p.start: return None
    return Run(p, world, f, log, saved, options, seed)
class Run:
    def __init__(s, p, world, facts, log=None, saved=None, options=None, seed=None):
        s.world, s.log, saved = world, log or (lambda t: None), saved or {}; s.stood = {}; s.pack = p; f = host.Facts(facts); s.facts = f; o = dict(options or {}); s.wants, s.beats, s.active = {}, [], None; s.films, s.only_films = films.Films(s), world.startswith("cine"); s.where, s.told, s.fell, s.who, s.count, s.last_kill = {}, {}, {}, {}, {}, -9; s.bodies = {}; s.pass_ = set()      # who: {seat: the 8 bytes a player is named by}
        s.h = h = host.Host(f, p.read, p.names, world, log=log, seed=seed or saved.get("seed") or 1, options=o); h.lib.sleepy |= p.sleepy; h.lib.many |= p.many; h.task_names = p.tasks; s.seed = seed or saved.get("seed") or 1; s.sink = sink.Sink(f.rows); s.sink.players = s.record_of; s.records = {}; s.begun = None; s.idents = {r.ident: r.key for r in f.rows.values() if r.k == host.OBJECT and r.ident not in (None, 0, host.EMPTY)}
        roots, where = {}, {}
        for b in f.bundles:
            q = p.script(b.group, world)
            if q: c = h.cls(q.rsplit("/", 1)[-1].rsplit(".", 1)[0]); roots[b.group] = c
        s.roots = roots; x = p.phases.get(p.start[world]) or {}; names = {n: b for b, n in f.bubble_names.items() if isinstance(n, int)}; names.update({lang.fnv(n): b for b, n in f.bubble_names.items() if isinstance(n, str)}); names.update({int(n, 16): b for b, n in f.bubble_names.items() if isinstance(n, str) and n[:2] == "0x"})
        if "names" not in sink.OLD: names.update({lang.fnv(t % n): b for n, b in list(names.items()) for t in ("0x%08X", "0x%08x")})      # 65 of 104 scripts write a part's name as "0x3C18FBCE", and the index holds the hash of these letters: without this no phase knew its part of the map, so no darkness zone

        raw = x.get("rows", []); own = {h_: i for i, h_ in enumerate(h_ for h_, _, _, r in raw if r is None)}      # a phase that runs under another one's row (@phase's third word: a round of the Prison of Elders, the second part of Aksis) has no row of its own: the game is told that one's, and it counts for nobody behind it
        s.rows = [(own[h_], h_, n, names.get(sl)) if r is None else (own.get(r[0], i), r[0], n, names.get(sl)) for i, (h_, n, sl, r) in enumerate(raw)]; s.first_bubble = names.get(x.get("first")); s.spawns = {int(k): v for k, v in (x.get("regions") or {}).items()}
        if x.get("time") is not None: s.wants["time_of_day"] = x["time"]
        if x.get("spawns"): s.wants["spawns"] = x["spawns"]
        h.raid.attempt, h.raid.loaded, h.raid.resumed = saved.get("attempt", 0), bool(saved), bool(saved.get("phase")); s.saved = saved; s.queue, s.held, s.links = [], {}, {}; h.loot_dead = {int(k, 16): v for k, v in p.loot.items()}; h.now_ = 0; h.set_active(set()); h.begin(roots, saved.get("phase", 0)); s.drain()
    # ---- what the place tells
    def players(s, seats, records=None):
        """Who is here. records: {seat: the key of that player's own record}."""
        s.records = records or s.records; now = set(seats)
        for n in [n for n, x in s.h.seats.items() if x.joined and n not in now]: s.h.seen_seat(n, joined=False); s.where.pop(n, None)
        for n in sorted(now): n in s.h.seats and s.h.seats[n].joined or s.h.seen_seat(n, joined=True)
        s.sink.seats = sum(1 << n for n in now if n < 31) or 1; s.answer()
    def record_of(s, seat): return s.records.get(seat)
    def spawned(s, seat): s.h.seen_seat(seat, spawned=True, bound=True); s.answer()
    def died(s, seat, by=None): s.h.seen_seat(seat, dead=True, killer=by); s.answer()
    def region(s, seat, area):
        if s.where.get(seat) == area or area is None or area < 0: return
        s.where[seat] = area; s.h.seen_seat(seat, region=area); g = set()
        for a in s.where.values(): g |= s.facts.bubbles.get(a >> 3, set())
        s.h.set_active(g); s.set(s.sink.moved({a >> 3 for a in s.where.values()}, area >> 3)); s.answer()
    def report(s, key, m):
        """A record as a console reports it (its image, laid out by server/schema.py)."""
        g, k, n = key; at = (g, n); h = s.h; u = lambda o, f="i": struct.unpack_from("<" + f, m, o)[0]
        if key not in s.facts.rows: return
        if k == host.SQUAD: return s.squad(key, m)
        if k == host.ACTOR:
            if u(0) != s.sink.gen.get(key, 0): return
            h.seen_actor(at, m[0x44] == 1, m[0x45] == 1); s.member(key, u(0), m[0x44] == 1, m[0x45] == 1); r = h.rec(at); r.script = (u(0x10), u(0xC), u(0x14)); r.ack = (u(0x30), m[0x34] == 1); s.set(s.sink.dropped(key, u(0x30), m[0x34] == 1)); v = u(0x3C, "f"), u(0x40, "f")
            if v[0] == v[0]: r.health = (max(0.0, v[0]), 1.0); h.v.seen_boss(h, at, v[0], v[1])
        elif k == host.OBJECT:
            r, st, seat = h.rec(at), s.sink.sent.get(key), None
            if st and u(0, "I") < st["incarnation"]: return      # still speaks of the one before
            if m[4]:
                if key not in s.stood and any(b.watch and b.watch["name"] == h.v.DESTROYED and b.watch["object"] == s.facts.rows[key].ident for b in h.objects): s.log(f"   SCRIPT: {s.facts.rows[key].name} stands there, to be destroyed")
                s.stood[key] = u(0, "I")
            elif s.stood.pop(key, None) == u(0, "I") and st and st["present"] and s.near(key): h.v.destroyed(h, h.v.names_of(s.facts.rows[key]))      # it stood there, the script still wants it, and it is gone: shot to pieces (Project Tiger reads it the same way; which of the two signs the game gives is not seen yet)
            r.there = bool(m[4]); h.raid.readings[at] = [u(0), u(8), r.there]; h.v.seen_there(h, at, r.there)
            for i in range(min(u(0x20, "I"), 3)):
                t, o = u(0x30 + 64 * i, "I"), 0x40 + 64 * i
                if t == 0x80802A74:
                    l = [(u(o + 12 * j, "I"), u(o + 12 * j + 4, "I"), u(o + 12 * j + 8, "f")) for j in range(3)]; s.set(s.sink.device(key, l))
                    for j, (n_, _, w) in enumerate(l): n_ < 0x7FFFFFFF and h.v.seen_device(h, at, j, n_, w)
                elif t == 0x80802021:
                    now = (bool(m[o]), u(o + 4)); was = s.told.get(key); s.told[key] = (u(0), *now); r.use = now
                    if now[0] and (not was or was != (u(0), *now)): h.v.interaction(h, h.v.names_of(s.facts.rows[key]))
                elif t == 0x8080244D: r.cap = dict(owner=m[o], locked=m[o + 1], reset=u(o + 8), tenths=round(u(o + 0xC, "f") * 10))
                elif t == 0x80800478: w = bytes(m[o:o + 32]); h.v.seen_carrier(h, at, next((n for n, x in s.who.items() if x and x in w), None) if w[0] else None)      # the first byte: does it hang on anybody at all (Project Tiger, read out of the game: raid-runtime-contract.md)
        elif k == host.MONITOR: h.seen_monitor(at, u(4) if len(m) >= 12 else 0, revision=u(8))      # +0 anybody, +1 everybody (also true of an empty room), +4 how many, +8 the number it answers to
        elif k == host.SAFEZONE: h.v.seen_object_count(h, at, u(0), u(4))      # things in a place (0x8080077E): +0 how many, +4 the number it answers to (Project Tiger, lua/convert.rs)
        elif k == host.GHOST: u(8) == s.links.get(key, 0) and h.v.seen_link(h, at, bool(m[0]), u(4, "f"))      # +0 scanning, +4 how far, +8 the number it answers to: a scan that was finished before this one was asked for does not count
        elif k == sink.DOOR: l = [(u(8 * i + 4), u(8 * i, "f")) for i in range(3)]; s.set(s.sink.door_told(key, l)); [h.v.seen_device(h, at, i, n_, w) for i, (n_, w) in enumerate(l)]
        else: return
        s.answer()
    def squad(s, key, m):
        """A squad's own report, for places that do not count it themselves: life (+0), bodies in their place (+12), a counter of bodies taken away for each side (+0x20 ..), which only grows. A body that walked off is not in its place and lives."""
        if len(m) < 0x40: return
        u = lambda o: struct.unpack_from("<I", m, o)[0]; life, st = s.sink.life.get(key, 0), s.sink.sent.get(key); n = st["bodies"] if st and st["bodies"] is not None else max(s.h.default_bodies(s.facts.rows[key]), u(12), (s.count.get(key) or [0] * 5)[4])      # a ship called by itself: its squad was never told a number
        if u(0) != life or u(0x1C) > 8 or not n: return
        c, x = sum(struct.unpack_from("<8i", m, 0x20)), s.count.get(key)
        if not x or x[0] != life: x = s.count[key] = [life, c, 0, 0, n, 0]      # life, counter at its beginning, dead, in place, bodies
        x[4] = n
        d = max(x[2], min(n, c - x[1])); place = u(12)
        if d == x[2] and place < x[3] and s.h.now - s.last_kill < .5 and d < n: x[1] -= 1; d += 1      # a named one dies without the counter
        x[5] = max(x[5], c - x[1])
        if place or d != x[2] or d >= n: x[2], x[3] = d, place; s.tell(key, n, d, life)
    def tell(s, key, n, d, life):
        """How many of a squad's n bodies are dead: by its own report d, or by its counter for the nameless and the named ones' own records, whichever is more."""
        l = s.sink.named(key); x = s.count.get(key)
        if l: d = max(d, min(n, (min(n - len(l), x[5]) if x and x[0] == life else 0) + sum(s.bodies.get(m.key) == (s.sink.gen.get(m.key, 0), True) for m in l)))
        s.dead(key, n - d, d, life)
    def member(s, key, gen, spent, there):
        """A named member's own record: there, or fallen. Its squad is told, which has no counter for it."""
        q = s.facts.rows[key].squad
        if q is None or key not in s.sink.own or not (spent or there) or s.bodies.get(key) == (gen, spent): return
        s.bodies[key] = gen, spent; st = s.sink.sent.get(q.key); n = (st and st["bodies"]) or 0; life = s.sink.life.get(q.key, 0); x = s.count.get(q.key)
        if n: s.tell(q.key, n, x[2] if x and x[0] == life else 0, life)
    def by_itself(s, key): """A squad with named members: only this file can count it, the place hands its report over as it came."""; return "twins" not in sink.OLD and bool(s.sink.named(key))
    def dead(s, key, there, died, life=None):
        """A squad as the place counts it (pve.Squad): bodies that live, bodies that died in this life of it. life: the number in the squad's record (+0x44) that the count belongs to."""
        g, _, n = key; r = s.h.rec((g, n)); now = s.sink.life.get(key, 0); life = now if life is None else life; was = s.fell.get((key, life), 0)
        if died > was: s.fell[key, life] = died; r.deaths = (r.deaths or 0) + died - was
        if life == now:
            r.alive = max(0, there); s.h.v.stale(s.h, (g, n), there or died)      # who died in this life stood there, also when nobody said so: a group of one that never came to its place was never known, and a raid's "all dead" waited for it until the time ran out (King's Fall, the portal's Wizard, 1 Jan 2027)
            if there > 0: [setattr(b, "pending", False) for b in s.h.objects if b.pending and b.row and b.row.at == (g, n)]      # it was seen alive, also when nobody asked just then
        s.answer()
    def crossed(s, key, seat=None): s.h.seen_trigger((key[0], key[2]), seat); s.portal(key); s.answer()
    def gate(s, phase):
        """The numbers and the parts of a gate that belong to this phase; the numbers go when it is over."""
        a = GATES.get((s.world, phase)) if "portals" not in sink.OLD else None; s.pass_ = set(a[0]) if a else set()
        if a: way, ring = (host.Bound(s.h, "gate", s.facts.rows[a[1], host.OBJECT, n], None, None) for n in a[2:]); s.h.verb(way, "create", ()); s.h.verb(ring, "create", ()); s.h.verb(ring, "set_device_position", (1,))
        s.tags()
    def tags(s):
        if "tags" not in sink.OLD: s.wants["tags"] = sorted(s.pass_) + sorted(s.sink.flags & s.h.tags - s.pass_)[:8 - len(s.pass_)]
    def portal(s, key):
        """A way that nobody can walk: whoever steps in is sent by the server, all of them (Ad Astra, seen in its game; our scripts only wait for the arrival)."""
        a = PORTALS.get((s.world, key[0], key[2])) if "portals" not in sink.OLD else None
        if a is not None and s.where and not any(x >> 3 == a >> 3 for x in s.where.values()): s.wants["portal"] = a
    def near(s, key):
        """Is somebody in the part of the map where this thing is? What is not loaded is not destroyed."""
        l = [n for n, x in s.facts.bubbles.items() if key[0] in x]; return len(l) != 1 or not s.where or any(x >> 3 == l[0] for x in s.where.values())
    def used(s, key, seat=None): r = s.facts.rows.get(key); r and s.h.v.interaction(s.h, s.h.v.names_of(r)); s.answer()
    def incident(s, number, seat=None, key=None, raw=None, name=None):
        """An event a console told: its number, whom it is about (a record), and its body as it came."""
        h = s.h
        if number in (FILM_OVER, FILM_SKIP, FILM_BEGAN): s.films.heard({FILM_OVER: "over", FILM_SKIP: "skipped", FILM_BEGAN: "started"}[number])
        if number in (FILM_OVER, FILM_SKIP):
            for b in list(h.objects):
                if b.kind == host.CINEMATIC and b.row.key in s.sink.sent_films() and (key is None or b.row.key == key): h.seen_film(b.row.at)
        elif number == CROSSED and key: h.seen_trigger((key[0], key[2]), seat); s.portal(key)
        elif number == USED: [s.used(s.idents[i], seat) for i in s.words(raw, s.idents)]; key and s.used(key, seat)
        elif number == PICKED: h.v.picked(h, None)
        elif number == DESTROYED: h.v.destroyed(h, s.words(raw, s.idents))
        elif number == KILL:
            s.last_kill = h.now      # its body names the squad, the body itself, and what kind of being died
            kinds = {l[3] for l in h.raid.boss_binds.values() if l[3] is not None} | {o.watch["dead"] for o in h.objects if o.watch and o.watch["dead"] not in (None, host.EMPTY)}; l = s.words(raw, s.facts.idents.keys() | s.idents.keys() | kinds)
            i = next((x for x in l if x in s.facts.idents), None); j = [x for x in l if x in s.idents or x == i]; what = next((x for x in l if x in kinds), None)
            if l: h.seen_kill(i, what=what, names=j, killer=seat)
        h.seen_incident(number, name, seat, key and (key[0], key[2])); s.answer()
    def words(s, raw, known):
        """Which of the known names stand in a message's body, at any bit."""
        if not raw or not known: return []
        v = int.from_bytes(raw, "big"); n = len(raw) * 8; o = []
        for i in range(n - 32, -1, -1):
            w = v >> i & 0xFFFFFFFF
            if w in known and w not in o: o.append(w)
        return o
    def answer(s): s.h.answer(); s.drain()
    def tick(s, now=None, stamp=None):
        """The scripts' clock: as many tenths as went by (never more than a second's worth at once)."""
        now = time.monotonic() if now is None else now; s.begun = now if s.begun is None else s.begun; n = int((now - s.begun) * 10 + 1e-6); s.passed = getattr(s, "passed", 0) + max(0, n) * 3; s.sink.at = s.passed if stamp is None else int(stamp)      # stamp: the place's own clock in the game's ticks (30 a second), the one that goes out with every message; a film's or timer's beginning is told by it. Until 28 Dec 2026 it stood at 3 for ever here, and nothing that was to come "a moment later" came
        if n > 10: s.begun += (n - 10) / 10; n = 10
        s.begun += n / 10
        for _ in range(n): s.h.tick(); s.clock = getattr(s, "clock", 0) + 1; s.drain(); s.films.tick()
        s.set(s.sink.tick(s.sink.at / sink.TICKS))
    # ---- what the place asks
    def set(s, l): s.queue += l
    ONE_BY_ONE = {5, 6, 29, 32}      # sounds, films, triggers, the players' objective: what happens in between is seen, so every step is told
    def take(s):
        """What changed: [(key, (type, bytes))], one value for each record. Two steps of one sound in the same moment come half a second apart."""
        o, wait, now, sent = {}, [], s.sink.at / sink.TICKS, set()
        for k, v in s.queue:
            if k[1] in s.ONE_BY_ONE and (k in o or now < s.held.get(k, 0)): (k in sent or k in o and "steps" in sink.OLD) and s.held.__setitem__(k, now + .5); wait.append((k, v)); o.setdefault(k, None)      # half a second from the step that went out. Until 30 Dec 2026 every look at two waiting steps began the half second anew: whoever had two never got another one, and a trigger stayed off for ever (The Dark Beyond, the court behind the gate)
            else: o[k] = v; sent.add(k)
        s.queue = wait; return [(k, v) for k, v in o.items() if v]
    def drain(s):
        out, s.h.out = s.h.out, []; w = s.wants
        for x in out:
            t = x[0]
            if t == "set" and x[1] == "film" and x[3]["playing"] is not None and s.films.start(x[2], x[4]): continue      # it waits until everybody is where it plays
            if t == "set": s.set(s.sink.one(x[1], x[2], x[3], x[4]))
            elif t == "clear": s.set(s.sink.clear(x[1], x[2]))
            elif t == "phase":
                s.films.phase()
                i = x[2]
                if i < len(s.rows): r, h_, n, b = s.rows[i]; w["phase"] = dict(index=r, hash=h_, name=n, bubble=b, number=i)
                else: w["phase"] = dict(index=i, hash=host.EMPTY, name=x[1], bubble=None, number=i)
                s.gate(w["phase"]["name"])
            elif t == "flag": s.set(s.sink.flag(x[1], x[2])); w["flags"] = sorted(s.sink.flags); s.tags()
            elif t in ("complete", "ended", "last"): w[t] = True
            elif t == "beat": s.beats = s.beats[-200:] + [(s.h.now, *x[1:])]
            elif t == "raid": s.raid(x[1], x[2])
        l = s.h.library("", "get_lifetime_sensor")
        if type(l) is host.Bound: w["state"], w["join"] = l.life["state"], l.life["join"]
        if l and type(l) is host.Bound and l.life["time"] is not None: w["time_of_day"] = l.life["time"]
        w["progress"] = s.h.progress
    def raid(s, what, a):
        w, h = s.wants, s.h
        if what == "checkpoint": w["checkpoint"] = a; h.v.committed(h)      # the place writes run.save() down when it sees this
        elif what == "finish": h.v.finished(h)
        elif what in ("transition", "wipe", "release", "darkness", "chest"): w[what] = a
        elif what == "cue": w.setdefault("cues", []).append(a["incident"])
        elif what == "link": n = s.links[a["item"]] = s.links.get(a["item"], 0) + bool(a["on"]); s.set([(a["item"], (0x808030CC, struct.pack("<iBxxx", n, a["on"])))])      # a higher number begins the scan anew
        elif what == "channel" and a["item"]: s.set(s.sink.part(a["item"], a["channel"], a["target"], a["revision"]))
        elif what == "owner" and a["item"] and a["item"][1] == host.OBJECT: s.set(s.sink.ask(a["item"]))
        elif what == "hold" and a["item"]:
            b = bytearray(48); struct.pack_into("<IIi", b, 0, a["state"], a["arg"] or host.EMPTY, a["revision"]); l = a["pairs"]; struct.pack_into("<i", b, 12, len(l) // 2)
            for i in range(4): struct.pack_into("<II", b, 16 + 8 * i, *(l[2*i:2*i+2] or (host.EMPTY, host.EMPTY)))
            s.set([(a["item"], (0x80800556, bytes(b)))])
        elif what == "target" and a["item"]: k = a["target"]; k = k and (s.record_of(k[1]) if k[0] == "seat" else k[1]); s.set([(a["item"], (0x80800820, sink.ref(k)))])
        else: s.gaps = getattr(s, "gaps", {}); s.gaps[what] = s.gaps.get(what, 0) + 1
    def dark(s): """The dark is up: the fight is taken down."""; s.h.v.raid_clear(s.h); s.drain()
    def again(s): """Everybody is back: the phase begins anew."""; r = s.h.v.raid_again(s.h); s.drain(); return r
    def wipe(s): """Everybody fell where that means starting the phase again (missions without a raid's own rules)."""; s.h.wipe_squads(); r = s.h.reset(); s.drain(); return r
    def lifetime(s, v):
        """The place's own lifetime record with this run's phase, light and door for late players in it: missions' things stand under a phase, and the game runs only the phase it is told."""
        v = bytearray(v); w = s.wants; p = w.get("phase"); v[0] = min(255, max(1 if s.only_films else 3, w.get("state", 2) + 1))      # places that are only films go 1, 4, 6, 8 and never 3 (recorded, Project Tiger and Ad Astra)
        if p: struct.pack_into("<iIi", v, 4, p["index"], p["hash"], -1 if p["bubble"] is None else p["bubble"])
        if w.get("time_of_day") is not None: v[0x4D0] = 1; struct.pack_into("<f", v, 0x4D4, w["time_of_day"])
        return bytes(v)
    def save(s): r = s.h.raid; return dict(world=s.world, phase=s.h.progress, attempt=r.attempt, seed=s.seed)
    def waits(s): """For a look: what every running thread waits for."""; return [(f"{t.inst.label() if t.inst else '?'}.{t.name}", t.gate, t.text, round(s.h.now - t.since, 1)) for t in s.h.threads]
