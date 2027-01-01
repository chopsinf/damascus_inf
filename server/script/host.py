# SPDX-License-Identifier: GPL-2.0-or-later
# Parts: Copyright 2026 Destiny 1 Preservation Project (server/crates/d1-bungiescript/src/host and src/hks/scheduler.rs, GPL-2.0-or-later). Rewritten in Python for this server.
"""Runs one world's mission scripts: names become records, script()s become threads (generators), phases follow each other, a wipe puts back what the phase wrote. Knows nothing of the wire: changes go out as (kind, (group, kind, number), state) in Host.out, reports come in through the seen_* methods.
Numbers of records' kinds are ours (match.py's keys); a row is named by (group, number) where Tiger's code says bundle:type_index."""
import os, types
from . import lang
from .lang import fnv, hash_literal, Many, Class, Type
GEN = types.GeneratorType; FN = types.FunctionType; EMPTY = 0x811C9DC5; EPS = 1e-6
SQUAD, ACTOR, OBJECTIVE, OBJECT, SEQUENCE, CINEMATIC, SCOREBOARD, LIFETIME, TIMER, HEALTH, HOPON, SAFEZONE, MONITOR, TRIGGER, TRIGGERS, GOAL, FILTER, WIPE, LOOT, PASSENGER, MACHINE, GROUP, NAV, ACTION, LOCATION, POINTS, VOLUME, ENCOUNTER, PHASE, GHOST = 1, 2, 3, 4, 5, 6, 15, 16, 17, 19, 24, 27, 28, 29, 30, 32, 33, 34, 35, 37, 40, 43, 44, 45, 55, 56, 58, 59, 60, 63
DOOR = 22
SCALAR = {"bool": False, "int": 0, "short": 0, "real": 0, "string_hash": 0}; PLACES = {"place", "respawn", "remove", "despawn"}
class ScriptError(Exception): pass
def text_hash(t): h = hash_literal(t); return fnv(t) if h is None else h
# ---- what the packages say of a world (tools/scriptdata.py)
class Row:
    __slots__ = ("g", "k", "n", "key", "at", "name", "hash", "ident", "names", "cells", "spawns", "tasks", "seconds", "blueprint", "place", "places", "members", "squad", "child", "home")
    def __init__(s, g, r):
        s.g, s.k, s.n, s.name = g, r["kind"], r["number"], r.get("name") or ""; s.key, s.at, s.hash = (g, s.k, s.n), (g, s.n), fnv(s.name); s.ident = r.get("ident"); s.names = r.get("names"); own = r.get("named") or ()
        s.cells = [0 if i in own else b for i, b in enumerate(r["bodies"])] if "bodies" in r else None; s.spawns = r.get("spawns") or (); s.tasks = [t if isinstance(t, list) else [t, -1] for t in r.get("tasks") or ()]; s.seconds = r.get("seconds"); s.blueprint = r.get("blueprint", s.seconds is not None or None); s.place = r.get("place"); s.places = r.get("places") or (); s.home = r.get("home"); s.members, s.squad, s.child = [], None, None
    def __repr__(s): return f"{s.name}<{s.g:08x}/{s.k}/{s.n}>"
class Bundle:
    def __init__(s, group, rows):
        s.group, s.rows = group, [Row(group, r) for r in rows]; s.names, s.keys, s.spaces, squad = {}, {}, [], None
        for r in s.rows:
            s.names.setdefault(r.hash, r); s.keys.setdefault(r.n, r); d = r.name.find(".")
            if d > 0 and r.name[:d] not in s.spaces: s.spaces.append(r.name[:d])
            if r.k == SQUAD: squad = r
            elif r.k == ACTOR and squad: r.squad = squad; squad.members.append(r)
class Scope:
    """Where a script's names are looked up: bundles in order. own = the script's own group."""
    def __init__(s, tags, own=None): s.tags, s.own, s.seen = tags, own, {}
    def named(s, name):
        h = fnv(name)
        for t in s.tags:
            r = t.names.get(h)
            if r is not None: return r
    def find(s, prefix, field, spaces=()):
        k = (prefix, field, spaces)
        if k in s.seen: return s.seen[k]
        s.seen[k] = r = s.look(prefix, field, spaces); return r
    def look(s, prefix, field, spaces):
        full = f"{prefix}.{field}" if prefix else field
        if prefix and (r := s.named(full)): return r
        for n in spaces:
            if prefix and (r := s.named(f"{n}.{full}")): return r
            if (r := s.named(f"{n}.{field}")): return r
        if (r := s.named(field)): return r
        found = None
        for t in s.tags:
            own = [n for n in t.spaces if n in spaces] or t.spaces
            for n in own:
                r = t.names.get(fnv(f"{n}.{full}"))
                if r is None: continue
                if found is not None: return None
                found = r
        return found
class Facts:
    def __init__(s, j):
        order, rows = [], {}
        for b in j["bundles"]:
            if b["group"] not in rows: order.append(b["group"]); rows[b["group"]] = b["rows"]
            elif len(b["rows"]) > len(rows[b["group"]]): rows[b["group"]] = b["rows"]
        s.bundles = [Bundle(g, rows[g]) for g in order]; s.groups = {b.group: b for b in s.bundles}; tag = {b["tag"]: b["group"] for b in j["bundles"]}; s.bubbles = {b["bubble"]: {tag[t] for t in b["tags"] if t in tag} for b in j["bubbles"]}; s.bubble_names = {b["bubble"]: b["name"] for b in j["bubbles"]}
        s.doors = {b["bubble"]: ({int(k): v for k, v in b["doors"].items()}, {int(k): v for k, v in b["starts"].items()}) for b in j["bubbles"] if "doors" in b}      # where people begin (tools/scriptdata.py, landing); not in facts made before 0.1.36
        s.phases = j.get("phases") or []; s.rows = {r.key: r for b in s.bundles for r in b.rows}; s.at = {r.at: r for b in s.bundles for r in b.rows}; s.scope = Scope(s.bundles)
        s.films = {(int(k.split("/")[0]), int(k.split("/")[1])): v for k, v in (j.get("films") or {}).items()}      # film: the areas that hold it
        s.idents = {}
        for r in s.rows.values():
            if r.k == SQUAD and r.ident not in (None, EMPTY): s.idents.setdefault(r.ident, []).append(r.at)
        s.one = {k: [r for r in s.rows.values() if r.k == k] for k in (SCOREBOARD, LIFETIME, WIPE)}
# ---- values of a script
class Table(dict):
    """A list or record of the script's: anything missing is nil."""
    __slots__ = ()
    def __missing__(s, k): return None
    __hash__ = object.__hash__
    def __eq__(s, o): return s is o
    def __ne__(s, o): return s is not o
    def items_(s):
        i = 0
        while (v := s.get(i)) is not None: yield v; i += 1
    def call(s, m, a):
        if m == "append": s[sum(1 for _ in s.items_())] = a[0]; return True
        f = s.get(m)
        if callable(f): return f(s, *a)
        r = None
        for v in list(s.items_()): r = C(v, m, *a)      # a verb on a list of handles means each of them
        if r is None and not s: raise ScriptError(f"{m}() on an empty list")
        return r
def Arr(items=()): return Table(enumerate(items))
class Vars(dict):
    __slots__ = ("inst",)
    def __missing__(s, f): return s.inst.h.field(s.inst, f)
class Inst:
    """A script at work: V holds its members; what is not there yet is looked up in the world once."""
    __slots__ = ("h", "cls", "V", "prefix", "spaces", "scope", "parent", "dead", "phase", "arrays", "__weakref__")
    def __init__(s, h, cls, prefix, spaces, scope, parent): s.h, s.cls, s.prefix, s.spaces, s.scope, s.parent, s.dead, s.phase = h, cls, prefix, spaces, scope, parent, False, cls.path.endswith(".esp"); s.V = Vars(); s.V.inst = s; s.V.update(cls.methods)
    def root(s):
        while s.parent: s = s.parent
        return s
    def label(s): return s.prefix or s.cls.stem
class Thread:
    """What a script calls a thread by: name.restart() and so on."""
    __slots__ = ("inst", "name")
    def __init__(s, inst, name): s.inst, s.name = inst, name
    def call(s, m, a):
        h, i, n = s.inst.h, s.inst, s.name; state = h.thread_state(i, n)
        def free(t):
            if t and h.now_thread and h.group_of(h.now_thread.inst) is None: t.free = True
        if m in ("restart", "start"): free(h.start_thread(i, n))
        elif m == "wake":
            if state == "running":
                for t in h.threads_of(i, n): t.wake(); free(t)
            elif state == "unstarted": free(h.start_thread(i, n))
        elif m in ("kill", "stop"): h.kill_thread(i, n)
        elif m in ("is_done", "is_finished"): return state == "finished"
        elif m == "is_running": return state == "running"
        elif m == "sleep_forever":
            for t in h.threads_of(i, n): t.gate = "never"
        else: return unbound(m)
        return True
class Run:
    """One running thread. gate: None ready | "time" | "ask" | "never"."""
    __slots__ = ("name", "gen", "inst", "gate", "at", "every", "end", "q", "text", "round", "free", "gone", "since", "line")
    def __init__(s, name, gen, inst, now): s.name, s.gen, s.inst, s.gate, s.at, s.every, s.end, s.q, s.text, s.round, s.free, s.gone, s.since = name, gen, inst, None, 0, 0, None, None, "", -1, False, False, now
    def wake(s): s.gate = None
class Bound:
    """A handle on a record (or on a name without one), with what the host itself keeps about it."""
    __slots__ = ("h", "id", "path", "row", "type", "owner", "handle", "watched", "children", "extra", "bind", "live", "loot_n", "loot_on", "loot_epoch", "life", "film_done", "seq", "timer", "capture", "killed", "preds", "used", "hold", "beh", "channels", "desired", "inc_at", "pending", "moods", "drop_id", "drops", "drop_since", "health_inc", "inc", "kill", "placed", "script", "cookie", "since", "rearms", "watch_pc", "goal", "gen", "slot", "score", "notes", "watch", "iter", "who", "why", "members")
    def __init__(s, h, path, row, type, owner):
        s.h, s.path, s.row, s.type, s.owner = h, path, row, type, owner; h.ids += 1; s.id = h.ids; s.handle = s.watched = s.bind = s.watch = s.iter = s.who = s.why = None; s.children, s.extra, s.members, s.live = [], 0, {}, False
        s.beh = s.health_inc = s.loot_epoch = s.gen = s.cookie = 0; s.inc, s.kill, s.life, s.score = 1, None, dict(state=2, join=True, time=None, end=None), {}; s.notes = []; s.fresh()
    def fresh(s):
        """As new; what must only ever grow stays."""
        s.loot_n, s.loot_on, s.film_done, s.timer, s.capture, s.killed, s.preds, s.used = 0, False, False, None, None, False, [], False; s.hold, s.channels, s.desired, s.inc_at, s.pending, s.moods = None, {}, 0, 0, False, []
        s.drop_id, s.drops, s.drop_since, s.placed, s.script, s.since, s.rearms, s.watch_pc = 0, [], 0, None, None, 0, 0, None; s.goal = dict(stage=0, tier=None, progress=None, item=None, nav=None, area=None, markers=[]); s.slot = 0; s.seq = Seq(getattr(s, "seq", None))
    kind = property(lambda s: s.row.k if s.row else None)
    def call(s, m, a): return s.h.verb(s, m, a)
class Seq:
    __slots__ = ("next", "pairs", "at", "playing", "stopped", "target")
    def __init__(s, old=None): s.next, s.pairs, s.at, s.playing, s.stopped, s.target = old.next if old else 0, [], None, None, False, None
    def copy(s): n = Seq(s); n.pairs, n.at, n.playing, n.stopped, n.target = list(s.pairs), s.at, s.playing, s.stopped, s.target; return n
class Obj:
    """What the scripts have told about an object."""
    F = dict(present=False, inc=0, spot=0, held=False, pos=0, rev=0, cap=False, cap_filter=None, cap_icon=0, cap_locked=False, cap_lock=0, cap_reset=0, fac=None, fac_stamp=0, fac_at=0, on=False, off=False, use_filter=None, use_not=False, use_value=False, use_stamp=0, timer=None); __slots__ = tuple(F)
    def __init__(s, old=None):
        for k, v in s.F.items(): setattr(s, k, getattr(old, k) if old else v)
class Rec:
    """What the games reported of a record."""
    F = dict(alive=None, deaths=None, ref=None, proven=None, kills=None, tally=None, combat=None, bound=None, script=None, ack=None, cap=None, fac=None, health=None, infl=None, use=None, count=None, there=None, counts=None, inside=None, fired=None, read=False); __slots__ = tuple(F)
    def __init__(s, count=None, inside=None):
        for k, v in s.F.items(): setattr(s, k, v)
        s.count, s.inside = count, inside
SQ = dict(selector=None, bodies=None, roster=None, wave=0, killed=None, deleted=None, carried=False, placed_at=None, objective=None, task=None, task_influencer=None, influencer=None, temperaments=None)
def unbound(m): return False if m.startswith(("is_", "has_")) else 0 if m.startswith(("get_", "progress_")) or m.endswith("_count") else True
class Lib:
    """A class of the engine's own that a script asks (mathlib, c_player_script_utilities ..)."""
    __slots__ = ("h", "name")
    def __init__(s, h, name): s.h, s.name = h, name
    def call(s, m, a): return s.h.library(s.name, m, *a)
class Enum:
    __slots__ = ("path", "values")
    def __init__(s, path, values=None): s.path, s.values = path, values
class Static:
    __slots__ = ("h", "cls")
    def __init__(s, h, cls): s.h, s.cls = h, cls
    def call(s, m, a):
        f = s.cls.methods.get(m)
        if f is None: raise ScriptError(f"{s.cls.name}.{m}")
        return f(s, *a)
class Inert:
    __slots__ = ("h", "name")
    def __init__(s, h, name): s.h, s.name = h, name
    def call(s, m, a): return s.h.wipes_now() if m == "get_phase_wipes" else unbound(m)
class Meta:
    __slots__ = ("players", "kill")
    def __init__(s, players=(), kill=None): s.players, s.kill = list(players), kill
    def call(s, m, a): return unbound(m)
class Player:
    __slots__ = ("h", "seat")
    def __init__(s, h, seat): s.h, s.seat = h, seat
    def call(s, m, a):
        x = s.h.seats.get(s.seat)
        if m == "seat": return s.seat
        if m == "is_alive": return bool(x and x.alive)
        if m == "is_dead": return bool(x and x.dead)
        if m == "in_region": return bool(x and a and x.region == a[0])
        if m == "get_team_index": return x.team if x else -1
        return unbound(m)
class Seat:
    def __init__(s): s.joined = s.spawned = s.bound = s.dead = s.loaded = s.ready = False; s.death = s.hint = None; s.team = -1; s.region = None
    alive = property(lambda s: s.bound and not s.dead); cohort = property(lambda s: s.joined and s.spawned and s.bound)
class Manager:
    """encounters.add_ambient_encounter(..): starts one of its encounters when it is due."""
    def __init__(s, h, owner): s.h, s.owner, s.budget, s.list, s.apart = h, owner, float("inf"), [], []
    def call(s, m, a):
        h, e = s.h, a[0] if a else None; a = tuple(a) + (None,) * (6 - len(a))
        if m == "add_exclusion": s.apart.append((e, a[1])); return True
        if m == "suppress_encounter":
            for x in s.list:
                if x["i"] is e: x["quiet"] = a[1] not in (None, False)
            return True
        if not isinstance(e, Inst) or m not in ("add_ambient_encounter", "add_unmanaged_encounter"): return True
        amb = m == "add_ambient_encounter"; s.list.append(dict(i=e, cost=a[1] or 0, cool=a[4] or 0, amb=amb, state="waiting", quiet=False, wait=min(a[5] or 0, 30) if amb else 0))
        for n in ("main", "init")[:1 + amb]: h.kill_thread(e, n)
        return True
    def advance(s, dt):
        h = s.h
        if not s.list or not h.may_run(s.owner): return
        spent, started = 0, False
        for x in s.list:
            on = bool(h.threads_of(x["i"], "main"))
            if on: x["state"] = "active"
            elif x["state"] == "active": x["state"], x["wait"] = "cooling", x["cool"]
            if x["state"] == "active": spent += x["cost"]
        for x in s.list:
            if not x["amb"] or x["state"] == "active": continue
            x["wait"] = max(x["wait"] - dt, 0)
            if started or x["quiet"] or x["wait"] > 0 or spent + x["cost"] > s.budget: continue
            if any(x["i"] in p and h.threads_of(p[1] if p[0] is x["i"] else p[0], "main") for p in s.apart): continue
            if x["state"] == "cooling" and isinstance(m := x["i"].V["_player_monitor"], Bound) and h.player_count(m) > 0: continue
            f = x["i"].V["activate"]
            try:
                if isinstance(f, FN): h.owned(x["i"], lambda: R(f(x["i"])))
                else: h.start_thread(x["i"], "main")
            except Exception as e: h.failed(f"encounter {x['i'].label()}", e); continue
            x["state"] = "active"; spent += x["cost"]; started = True
# ---- what the generated functions call
def R(r):
    """A function that may sleep, asked from where nobody can: run through without sleeping."""
    if type(r) is GEN:
        try:
            while True: next(r)
        except StopIteration as e: return e.value
    return r
def C(o, m, *a):
    if type(o) is Inst:
        f = o.V[m]
        if type(f) is FN: return f(o, *a)
        if f is None: raise ScriptError(f"{o.label()} has no {m}()")
        if callable(f): return f(*a)
        raise ScriptError(f"{o.label()}.{m} is no function")
    if o is None: raise ScriptError(f"{m}() of nil")
    if isinstance(o, (str, int, float)): raise ScriptError(f"{m}() of a {type(o).__name__}")
    return o.call(m, a)
def G(o, f):
    t = type(o)
    if t is Inst: return o.V[f]
    if t is Table: return o[f]
    if t is Bound: return o.h.member(o, f)
    if t is Enum: return o.values.get(f) if o.values is not None else f"{o.path}.{f}"
    if t is Static: return next((x.value for x in o.cls.fields if x.name == f), None) if f not in o.cls.methods else o.cls.methods[f]
    if t is Manager: return o.budget if f == "actor_budget" else None
    if o is None: raise ScriptError(f".{f} of nil")
    return None
def X(o, i):
    if type(o) is Table: return o[i]
    if o is None: raise ScriptError(f"[{i}] of nil")
    if type(o) is Inst: return o.V.get(i)
    if type(o) is Bound: return o.members.get(i)
    return None
def put(o, k, v):
    if type(o) is Inst: o.V[k] = v
    elif type(o) is Table:
        if v is None: o.pop(k, None)
        else: o[k] = v
    elif type(o) is Manager and k == "actor_budget": o.budget = v
    elif type(o) is Bound: o.members[k] = v
    elif o is None: raise ScriptError(f".{k} = of nil")
def one(x): return (x[0] if x else None) if type(x) is Many else x
def spread(x, n): x = tuple(x) if type(x) is Many else (x,); return x[:n] + (None,) * (n - len(x))
def eq(a, b): return a == b if type(a) is type(b) or not (isinstance(a, bool) or isinstance(b, bool)) else False
def add(a, b): return show(a) + show(b) if isinstance(a, str) or isinstance(b, str) else a + b
def div(a, b): return a / b if b else (float("nan") if not a else float("inf") if a > 0 else float("-inf"))
def span(lo, hi):
    while lo < hi: yield lo; lo += 1
def each(c):
    if type(c) is Table: yield from c.items_()
    elif c is None: raise ScriptError("for over nil")
    elif type(c) is Bound and c.children: yield from list(c.children)
def pairs(c):
    if type(c) is Table: yield from list(c.items())
def must(c, t):
    if c is None or c is False: raise ScriptError("assert " + t)
    return c
def fmt(a):
    t, out, i, n = show(a[0]) if a else "nil", "", 0, 1
    while i < len(t):
        if t[i] == "%" and i + 1 < len(t) and t[i+1] in "sdif": out += show(a[n]) if n < len(a) and a[n] is not None else t[i:i+2]; n += 1; i += 2; continue
        out += t[i]; i += 1
    return out
def show(v):
    if v is None: return "nil"
    if v is True or v is False: return str(v).lower()
    if isinstance(v, float): return format(v, "g")
    return v.path if type(v) in (Bound, Enum) else v.label() if type(v) is Inst else v.name if type(v) is Thread else str(v)
def truthy(v): return v is not None and v is not False
class Journal:
    """Everything told, so that a wipe can put a phase's writing back."""
    def __init__(s): s.sent, s.base, s.origin, s.touched, s.shadow, s.seq = {}, {}, None, {}, None, 0
    def note(s, kind, key, state, writer):
        k = (kind, key); s.seq += 1; s.sent[k] = (s.seq, state)
        if kind not in ("wipe", "lifetime", "scoreboard"): s.touched[k] = writer
    def begin(s, shadow):
        if s.origin is None: s.origin = dict(s.sent)
        s.base, s.touched, s.shadow = dict(s.sent), {}, shadow
    def put(s, k, state):
        s.seq += 1
        if state is None: s.sent.pop(k, None)
        else: s.sent[k] = (s.seq, state)
class Host:
    TICK = 0.1
    def __init__(s, facts, read, registry, world, log=None, seed=1, options=None, wipe_reload=True):
        """read(name) -> (text, path) of the script that declares that name (or stands under that path), None if there is none."""
        s.facts, s.read, s.registry, s.world, s.log, s.options, s.wipe_reload = facts, read, registry, world, log, options or {}, wipe_reload
        s.lib = lang.Library(read, s.env()); s.now, s.ticks, s.rounds, s.ids, s.rand = 0.0, 0, 0, 0, seed % 2147483646 + 1; s.threads, s.started, s.now_thread, s.owner, s.asking = [], set(), None, None, None
        s.objects, s.instances, s.shared, s.managers, s.phases, s.index, s.progress = [], {}, {}, [], [], -1, 0; s.root = None; s.completing = s.broken = s.ended = False; s.out, s.errors, s.unresolved, s.polls = [], [], {}, {}
        s.squads, s.seqs, s.flags, s.objs, s.machines, s.recs, s.ident_kills, s.kill_incidents = {}, {}, set(), {}, {}, {}, {}, 0; s.holders, s.despawns, s.lives, s.wave_deaths, s.place_kills, s.engage, s.felled = {}, {}, {}, {}, {}, {}, {}
        s.spent, s.asked29, s.attempt = {}, {}, 0; s.shut = set(); s.counts, s.aims, s.gates, s.starts_placed, s.restarted, s.group_sets = {}, {}, {}, set(), {}, {}; s.fought = (None, set()); s.active, s.spawned, s.seats, s.players_, s.journal, s.film, s.phase_flags = None, False, {}, {}, Journal(), None, {}; s.tags = set(); s.task_names, s.loot_dead, s.armed = {}, {}, set(); s.sensors, s.live, s.held_wipe, s.zeroed, s.wipes, s.gate_seen = {}, {}, None, None, (-1, 0), None
        from . import verbs; s.v = verbs; s.VERB, s.ROW, s.RAID = verbs.VERB, verbs.ROW, verbs.RAID; s.raid = verbs.Raid()
    def note(s, t):
        if s.log: s.log(f"[{s.now:.1f}] {t}")
    def poll(s, key, t):
        if s.log and s.polls.get(key) != t: s.polls[key] = t; s.note(t)
    def failed(s, who, e): t = f"{who}: {type(e).__name__}: {e}"; s.errors.append(t); s.note("FAILED " + t)
    # -- names the generated functions use
    def env(s):
        def lv(level): return lambda *a: s.note(f"event {level}: {fmt(a)}")
        def pick(n, *c):
            pool = [x for v in c for x in (v.items_() if type(v) is Table else (v,)) if x is not None]; out = []
            while len(out) < n and pool: out.append(pool.pop(min(int(s.random_int(0, len(pool) - 1)), len(pool) - 1)))
            return Many(out)
        def is_instance(o, t): return isinstance(o, Table) and getattr(t, "cls", t) is s.made.get(id(o))
        s.made = {}
        def allocate(t=None): r = Table(); s.made[id(r)] = getattr(t, "cls", t); return r
        def length(v): return sum(1 for _ in v.items_()) if type(v) is Table else len(v) if isinstance(v, str) else len(v.children) if type(v) is Bound else 0
        return dict(GEN=GEN, C=C, G=G, X=X, R=R, put=put, one=one, spread=spread, eq=eq, add=add, div=div, span=span, each=each, pairs=pairs, Arr=Arr, Many=Many, must=must, static=s.static, enum=s.enum, KNOWN=s.registry, b_print=lambda *a: s.note("print " + " ".join(map(show, a))), b_len=length, b_schema=lambda o: s.made.get(id(o)), b_is_instance=is_instance, b_allocate=allocate, b_enum_to_int=lambda v: v if isinstance(v, (int, float)) else None, b_pick_random_count=pick, b_event_message=lv("message"), b_event_error=lv("error"), b_event_warning=lv("warning"), b_vector4=lambda x=0, y=0, z=0, w=0, *_: Table(x=x or 0, y=y or 0, z=z or 0, w=w or 0))
    def static(s, name):
        r = s.sensors.get(("static", name))
        if r is None:
            d = s.lib.decls.get(name); c = s.lib.classes.get(name)
            if d is not None and d.kind == "enum": r = Enum(name, d.values)
            elif c is not None: r = Static(s, c)
            else: kind, path = s.registry.get(name, ("class", name)); r = Enum(path) if kind == "enum" else Lib(s, name)
            s.sensors["static", name] = r
        return r
    def enum(s, t, m, lib):
        d = lib.decls.get(t)
        return d.values.get(m) if d is not None and d.kind == "enum" else f"{s.registry.get(t, ('', t))[1]}.{m}"
    # -- which script belongs to which bundle, and which to which encounter record
    def cls(s, name):
        """The class of that name (a file's stem or a declaration), loaded with all it needs."""
        for n in (name, "c_encounter__" + name):
            if n in s.lib.missing: continue
            c = s.lib.classes.get(n) or s.lib.load([n]).get(n)
            if c is not None: return s.prepare(c)
    def prepare(s, want):
        for c in list(s.lib.classes.values()):
            if hasattr(c, "stem"): continue
            c.stem = c.name[13:] if c.name.startswith("c_encounter__") else c.name; c.by = {f.name: f for f in c.fields}; c.calls, c.names, c.children_ = {}, set(), set()
            for k in s.lib.chain(c):
                for b in [x[3] for x in k.decl.methods] + [x[1] for x in k.decl.threads] + [x[2] for x in k.decl.commands]:
                    for x in lang.walk(b):
                        if x[0] in ("name", "attr"): c.names.add(x[-1])
                        if x[0] == "call" and x[2][0] == "attr":
                            o = x[2][2]; o = o[2] if o[0] == "index" else o
                            if o[0] in ("name", "attr"): c.calls.setdefault(o[-1], set()).add(x[2][3])
                            if x[2][3] == "add_child": c.children_ |= {a[-1] for a in x[3] if a[0] in ("name", "attr")}
            for f in c.fields: e = f.type.element; f.inner = e or f.type; f.many = e is not None; f.cls = s.lib.classes.get(f.inner.name) if (d := s.lib.decls.get(f.inner.name)) and d.kind == "class" else None; f.enum = d is not None and d.kind == "enum"
        return want
    def missions(s, c): return [f for f in c.fields if f.cls and f.cls.path.endswith(".esp")]
    def spaces(s, c):
        """A mission's records stand under its member's name in the root script (or phaseNN)."""
        n = s.space.get(c.name)
        if n: return (n,)
        d = c.name.rstrip("0123456789"); t = c.name[len(d):]
        return (f"phase{int(t) - 1:02}",) if t and d.endswith("mission") and int(t) >= 1 else ()
    def assign(s, roots):
        """roots: {group: class}. Fills Row.child for every encounter record, and slots {last name part: class}."""
        s.space = {}
        for g, c in roots.items():
            for f in s.missions(c): s.space.setdefault(f.cls.name, f.name)
        def arch(c, into):
            for f in c.fields:
                if f.cls: into.setdefault(f.name, f.cls)
        scopes, all_, allp = {}, {}, {}
        for g, c in roots.items():
            m, p = {}, {}; arch(c, m)
            for f in s.missions(c):
                arch(f.cls, m); n = s.spaces(f.cls)
                if n and n[0] not in p: p[n[0]] = q = {}; arch(f.cls, q)
            scopes[g] = (m, p)
            for k, v in m.items(): all_.setdefault(k, v)
            for k, v in p.items(): allp.setdefault(k, v)
        def strip(x): return x[:x.rfind("[")] if x.endswith("]") and "[" in x else x
        def look(name, m):
            *path, last = [strip(x) for x in name.split(".")]
            for x in path:
                if x in m: n = {}; arch(m[x], n); m = n
            return m.get(last)
        s.slots = {}
        for b in s.facts.bundles:
            m, p = scopes.get(b.group) or ({}, {})
            if not m: m, p = all_, allp
            for r in b.rows:
                if r.k == ENCOUNTER:
                    q = p.get(r.name.split(".")[0]); c = (look(r.name, q) if q is not None else None) or look(r.name, m); r.child = c if c is None or not c.path.endswith(".esp") else None
                    if r.child: s.slots[r.name.rsplit(".", 1)[-1]] = r.child
        for c in list(s.lib.classes.values()):
            for f in c.fields:
                if f.cls and not f.many and not f.cls.path.endswith(".esp"): s.slots.setdefault(f.name, f.cls)
        s.handles, s.tables = set(), set()
        for c in s.lib.classes.values(): s.handles |= set(c.calls)
    # -- building
    def owned(s, inst, f):
        was, s.owner = s.owner, inst
        try: return f()
        finally: s.owner = was
    def bound(s, path, row, type=None, owner=0):
        b = Bound(s, path, row, type, s.owner if owner == 0 else owner); s.objects.append(b)
        if row is not None and row.key in s.restarted: s.catch_up(b, s.restarted[row.key])
        return b
    def catch_up(s, b, st):
        k = b.kind
        if k == ACTOR: b.inc = max(b.inc, st.get("incarnation") or 1); b.beh = max(b.beh, (st.get("behaviour") or {}).get("incarnation", 0))
        elif k == LOOT: b.loot_epoch = max(b.loot_epoch, st["epoch"])
        elif k == OBJECTIVE: b.gen = max(b.gen, st.get("unk1") or 0)
    def build(s, c, prefix, inherited, scope, parent):
        spaces = tuple(dict.fromkeys(s.spaces(c) + tuple(inherited))); i = Inst(s, c, prefix, spaces, scope, parent); V = i.V
        for f in c.fields:
            t = f.type.name
            if f.many:
                if f.value is not None: V[f.name] = Table(f.value) if isinstance(f.value, Table) else f.value
            elif t in SCALAR: V[f.name] = SCALAR[t] if f.value is None else f.value
            elif f.value is not None: V[f.name] = f.value
        s.owned(i, lambda: s.notes(i))
        if prefix: s.reserve_children(i)
        else: s.instances[c.stem] = i
        return i
    def notes(s, i):
        """@member_counts, @objective, @task above the members."""
        c, F = i.cls, lambda n: i.scope.find(i.prefix, n, i.spaces)
        def bad(f, w): raise ScriptError(f"{c.path}:{f.line}: {f.name}: {w}")
        def leaves(name, v):
            if isinstance(v, list):
                for n, x in enumerate(v): yield from leaves(f"{name}[{n}]", x)
            else: yield name, v
        for f in c.fields:
            if f.counts is not None:
                for name, v in leaves(f.name, f.counts):
                    todo = [(name, v)]
                    if isinstance(v, dict) and f.cls: todo = [(f"{name}.{t}", x) for t, y in v.values() if isinstance(y, (dict, list)) and t in f.cls.by for t, x in leaves(t, y)] or todo
                    for name, v in todo:
                        if not isinstance(v, dict): continue
                        r = F(name)
                        if r is None or r.k != SQUAD: bad(f, f"no squad is named {name}")
                        cells, own = list(r.cells or ()), [not x for x in r.cells or ()]
                        for h, (t, n) in v.items():
                            at = [q for q, x in enumerate(r.names or ()) if x == h]; n = n if isinstance(n, list) else [n]
                            if len(at) != len(n): bad(f, f"{name} has {len(at)} members named {t}, not {len(n)}")
                            for q, x in zip(at, n): cells[q] = x
                        s.counts[r.at] = (cells, own)
            if f.aim is not None:
                def aims(path, v):
                    if isinstance(v, dict):
                        for t, x in v.items(): yield from aims(f"{path}.{t}", x)
                    else: yield path, v
                for path, target in aims(f.name + ("[]" if f.many else ""), f.aim):
                    t = F(target)
                    if t is None or t.k != OBJECTIVE: bad(f, f"@objective {target} is no objective")
                    for r in s.family(path, F):
                        if r.k == SQUAD: s.aims[r.at] = t
            for t in f.tasks:
                r = F(f"{f.name}.{t['objective']}" if t["objective"] else f.name)
                if r is None or r.k != OBJECTIVE: bad(f, f"@task {t['name']}: no objective")
                q = F(t["squad"]) if t["squad"] else None; s.gates.setdefault(r.at, {}).setdefault(t["hash"], (t["condition"], q, i))
    def family(s, path, F):
        at = path.find("[]")
        if at < 0: r = F(path); return [r] if r else []
        out, home = [], None
        for n in range(64):
            l = s.family(f"{path[:at]}[{n}]{path[at+2:]}", F)
            if not l or home not in (None, l[0].g): break
            home = l[0].g; out += l
        return out
    def reserve_children(s, i):
        for n in sorted(i.cls.names | {f.name for f in i.cls.fields}):
            f = i.cls.by.get(n)
            if f is None or f.cls or f.type.name in SCALAR: continue
            m = i.cls.calls.get(n); quiet = m and not (m & PLACES)
            for x in range(-1, 8):
                if x < 0 and quiet: continue
                r = i.scope.find(i.prefix, n if x < 0 else f"{n}[{x}]", i.spaces)
                if r is None or r.k != SQUAD:
                    if x >= 0: break
                    continue
                if s.sq(r)["bodies"] is None: s.squad(r, bodies=0)
    def child(s, i, c, row, field, prefix=None):
        """The script behind a member: shared when it has a record, else part of the asker."""
        prefix = i.prefix if prefix is None else prefix; path = f"{prefix}.{field}" if prefix else field; key = row.key if row and row.k == ENCOUNTER else None
        if key in s.shared: return s.shared[key]
        scope, spaces, parent = i.scope, i.spaces, s.owner or i
        if key and not i.prefix:
            o = next((x for x in s.instances.values() if not x.dead and x is not i and x.scope.own == row.g and (f := x.cls.by.get(field.split("[")[0])) and f.cls and x.scope.find("", field, x.spaces) is row), None)
            if o and i.scope.own != row.g: scope, spaces, parent = o.scope, o.spaces, o
        if row:
            t = [b for b in scope.tags if b.group == row.g]; scope = Scope(t, scope.own) if t else scope
        n = s.build(c, path, spaces, scope, parent)
        if key: s.shared[key] = n
        s.owned(n, lambda: c.bind(n))
        if key:
            s.out.append(("encounter", field))
            for t, (f, up) in c.threads.items():
                if up: s.start_thread(n, t)
        return n
    def field(s, i, f):
        """A member that has no value yet."""
        c = i.cls; V = i.V
        if f in c.delegates or f.startswith("d_"):
            if f"{f}_impl" in c.methods: V[f] = r = c.methods[f"{f}_impl"]; return r
        if f in c.threads: V[f] = r = Thread(i, f); return r
        if f == "encounters": V[f] = r = Manager(s, i); s.managers.append(r); return r
        if f == "__cs": V[f] = r = s.v.Builder(s); return r
        n = s.native(i, f)
        if n is not None: V[f] = n; return n
        for a, atoms in ((x[0], x) for k in s.lib.chain(c) for x in k.decl.commands):
            if a == f: return None
        r = s.owned(i, lambda: s.resolve(i, f))
        if r is not None: V[f] = r
        return r
    def native(s, i, f):
        if f == "get_outer": return lambda *a: s.root
        if f == "set_activity_complete": return lambda *a: s.v.complete(s)
        if f == "insertion_point": return lambda *a: None
        if f == "get_current_activity_time": return lambda *a: s.now
        if f.startswith("get_activity_option_"):
            zero = "" if f.endswith("string_hash") else False if f.endswith("bool") else 0
            def get(o, n=None, *a):
                v = s.options.get(o if isinstance(o, (int, float)) else o.path if type(o) is Bound else fnv(str(o)), zero)
                if f.endswith("array"): v = v[int(n or 0)] if isinstance(v, (list, tuple)) and int(n or 0) < len(v) else 0
                return v
            return get
    def resolve(s, i, f):
        d = i.cls.by.get(f)
        if not i.prefix and (d is None or not d.cls) and f in s.instances and s.instances[f].cls.name.startswith("c_encounter__"): return s.instances[f]
        if d and d.cls and d.cls.path.endswith(".esp"): return next((p for p in s.phases if p.cls is d.cls), None) or s.instances.get(d.cls.stem)
        path = f"{i.prefix}.{f}" if i.prefix else f; F = lambda n: i.scope.find(i.prefix, n, i.spaces); row = F(f)
        c = (row.child if row.k == ENCOUNTER else None) if row else None
        if c is None and d and d.cls and not d.many: c = d.cls
        if c is None and (row is None and not d or row and row.k == ENCOUNTER): c = s.slots.get(f)
        if c: return s.child(i, c, row, f)
        if row is None:
            if d and d.type.name in ("common_reference", "typed_pointer", "weak_reference"): return None
            l, home = [], None
            for n in range(256):
                r = F(f"{f}[{n}]")
                if r is None or home not in (None, r.g): break
                home = r.g; k = r.child if r.k == ENCOUNTER else None; k = k or (d.cls if d else None); l.append(s.child(i, k, r, f"{f}[{n}]") if k else s.bound(f"{path}[{n}]", r, d.inner.name if d else None))
            if l: return Arr(l)
            if f.startswith("dev_"):
                for n in range(256):
                    r = F(f"o_{f[4:]}[{n}]")
                    if r is None: break
                    l.append(s.bound(f"{path}[{n}]", r))
                if l: return Arr(l)
            if d and d.many:
                if d.type.name == "dynamic_array" or d.inner.name in SCALAR or d.enum or d.inner.name in ("string", "vector", "vector4"): return Table()
                n = int(d.type.count if d.type.count is not None else d.type.args[1] if len(d.type.args) > 1 else 0)
                return Arr([s.child(i, d.cls, None, f"{f}[{x}]") if d.cls else s.loose(f"{path}[{x}]", d.inner.name) for x in range(n)])
            if d and d.enum: return None
            if d is None and f not in s.handles: return None
            return s.loose(path, d.type.name if d else None)
        return s.bound(path, row, d.inner.name if d else None)
    ROWLESS = {"receipt", "raid", "cue", "boss", "fireteam", "activity_flag", "incident_listener", "kill_incident_listener", "engagement_incident_listener", "interactable_incident_listener", "c_command_script", "encounter_manager", "timer"}
    def loose(s, path, type):
        if type not in s.ROWLESS: s.unresolved[path] = type
        return s.bound(path, None, type)
    def member(s, b, f):
        """handle.name: a record under the handle's own name."""
        if f in b.members: return b.members[f]
        row = s.facts.scope.find(b.path, f)
        if row is None and b.row: row = s.facts.scope.find(b.row.name, f)
        if row: r = s.bound(f"{b.path}.{f}", row, owner=b.owner)
        else:
            l = []
            while (x := s.facts.scope.find(b.path, f"{f}[{len(l)}]")): l.append(s.bound(f"{b.path}.{f}[{len(l)}]", x, owner=b.owner))
            if l: r = Arr(l)
            elif f in s.handles: r = s.bound(f"{b.path}.{f}", None, owner=b.owner); s.unresolved[r.path] = None
            else: return None
        b.members[f] = r; return r
    def by_name(s, ident):
        r = s.facts.scope.find("", ident)
        if r: return r
        h = text_hash(ident); return next((r for b in s.facts.bundles for r in b.rows if r.ident == h and r.k == OBJECT), None)
    def make_top(s, c, group):
        scope = Scope([b for b in s.facts.bundles if b.group == group] + [b for b in s.facts.bundles if b.group != group], group) if group in s.facts.groups else s.facts.scope
        i = s.build(c, "", (), scope, None); s.owned(i, lambda: c.bind(i)); return i
    def begin(s, roots, start_at=0):
        """roots: {group: class}, in the world's order."""
        s.roots = roots; s.assign(roots); tops = []
        for g, c in roots.items():
            for k, grp in [(c, g)] + [(f.cls, g) for f in s.missions(c)]:
                if any(t.cls is k for t in tops): continue
                try: i = s.make_top(k, grp); tops.append(i)
                except Exception as e: s.failed(f"script {k.stem} did not load", e); continue
                if i.phase: s.phases.append(i)
                elif s.root is None or k.decl.start and not s.root.cls.decl.start: s.root = i
        for i in tops:
            if not i.phase: s.archetypes(i)
        for i in tops:
            for n in [n for n, m in i.cls.calls.items() if m & (PLACES | {"drop_squad"})] + sorted(i.cls.children_):
                r = i.scope.find("", n, i.spaces)
                if r and r.k == SQUAD: s.squad(r, first=True, bodies=0)
        s.cargo(); s.placed_at_start()
        if s.phases and start_at < len(s.phases): s.index = start_at; s.progress = start_at; s.start_phase(s.phases[start_at])
        for i in tops:
            if not i.phase and not i.dead: s.autostart(i)
    def autostart(s, i):
        for t, (f, up) in i.cls.threads.items():
            if up: s.start_thread(i, t)
    def archetypes(s, i):
        for f in i.cls.fields:
            if f.cls or f.many:
                r = i.scope.find("", f"{f.name}[0]" if f.many else f.name, i.spaces)
                if r and r.k == ENCOUNTER and (r.child or f.cls):
                    try: i.V[f.name]
                    except Exception as e: s.failed(f"{i.label()}.{f.name}", e)
    def cargo(s):
        for slot, c in s.slots.items():
            if not any("drop_squad" in m for m in c.calls.values()): continue
            for b in s.facts.bundles:
                one = Scope([b])
                for n in c.names:
                    for x in range(-1, 8):
                        r = one.find(slot, n if x < 0 else f"{n}[{x}]")
                        if r is None or r.k != SQUAD:
                            if x >= 0: break
                            continue
                        if r.members: continue
                        s.squad(r, first=True, carried=True)
                        if s.sq(r)["bodies"] is None: s.squad(r, first=True, bodies=0)
    def placed_at_start(s):
        for b in s.facts.bundles:
            for e in b.rows:
                if e.k != ENCOUNTER: continue
                c = e.child or s.slots.get(e.name.rsplit(".", 1)[-1])
                if not c: continue
                for f in c.fields:
                    if not f.placed: continue
                    r = b.names.get(fnv(f"{e.name}.{f.name}"))
                    if r is None or r.k != SQUAD: continue
                    s.starts_placed.add(r.at); st = s.sq(r)
                    if st["bodies"] is not None or st["carried"] or not s.default_bodies(r): continue
                    for m in s.named_members(r): s.v.push_or(s, m, dict(placed=True))
    # -- threads
    def group_of(s, i): return i.scope.own if i else None
    def may_run(s, i):
        g = s.group_of(i); return s.active is None or g is None or g in s.active
    def threads_of(s, i, n): return [t for t in s.threads if t.inst is i and t.name == n]
    def thread_state(s, i, n): return "running" if s.threads_of(i, n) else "finished" if (i, n) in s.started else "unstarted"
    def start_thread(s, i, n):
        f = i.cls.threads.get(n)
        if not f: return None
        s.kill_thread(i, n); t = Run(n, f[0](i), i, s.now); s.threads.append(t); s.started.add((i, n)); s.note(f"thread {i.label()}.{n} start"); return t
    def kill_thread(s, i, n):
        for t in s.threads_of(i, n): s.drop(t)
    def drop(s, t):
        t.gone = True
        if t in s.threads: s.threads.remove(t)
        if t is not s.now_thread: t.gen.close()
    def run_handler(s, f, inst, *a):
        if not isinstance(f, FN): return
        def g():
            r = f(inst, *a)
            if type(r) is GEN: yield from r
        t = Run("handler", g(), inst, s.now); t.free = True; s.threads.append(t)
    def resume(s, t):
        s.now_thread = t; t.round = s.rounds; was, s.owner = s.owner, t.inst
        try: g = next(t.gen)
        except StopIteration:
            t.gone = True
            if t in s.threads: s.threads.remove(t)
        except Exception as e:
            t.gone = True
            if t in s.threads: s.threads.remove(t)
            s.failed(f"thread {t.inst.label() if t.inst else '?'}.{t.name}", e); s.main_failed(t)
        else:
            t.since = s.now; k = g[0]
            if k == "s": v = g[1] if isinstance(g[1], (int, float)) else 0; t.gate, t.at, t.text = "time", s.now + max(0.5, v, s.TICK), f"sleep({v:g})"
            else: t.gate, t.q, t.text, t.at = "ask", g[1], g[3], s.now + s.TICK; v = g[2]; t.every, t.end = (max(v or 0, s.TICK), None) if k == "u" else (1.0, s.now + v if v is not None else None)
        finally: s.now_thread, s.owner = None, was
    def main_failed(s, t):
        p = s.phase()
        if p and t.inst is p and t.name == "main": s.broken = True; s.note(f"mission {p.label()} main failed - held")
    def run_threads(s):
        s.rounds += 1; now = s.now + EPS
        for t in list(s.threads):
            if t.gone or t.gate is None or t.gate == "never" or not (t.free or s.may_run(t.inst)): continue
            if t.gate == "time":
                if now >= t.at: t.gate = None
            elif t.end is not None and now >= t.end: t.gate = None
            elif now >= t.at:
                t.at = s.now + t.every; s.asking = t; was, s.owner = s.owner, t.inst
                try:
                    if t.q(): t.gate = None
                except Exception as e: s.failed(f"thread {t.inst.label() if t.inst else '?'}.{t.name} waiting for {t.text}", e); s.drop(t); s.main_failed(t)
                finally: s.asking, s.owner = None, was
        for _ in range(8):
            ready = [t for t in s.threads if t.gate is None and t.round != s.rounds and (t.free or s.may_run(t.inst))]
            if not ready: break
            for t in ready:
                if not t.gone: s.resume(t)
    # -- time
    def tick(s):
        """One step of a tenth of a second."""
        s.ticks += 1; s.now = round(s.ticks * s.TICK, 6)
        if s.ended: return
        for b in list(s.live.values()): s.owned(b.owner, lambda: s.v.advance(s, b, s.TICK))
        for m in s.managers: m.advance(s.TICK)
        s.used_up(); s.run_threads(); s.missions_on(); s.v.raid_tick(s); s.influencers()
    def answer(s):
        """A report came in: questions are asked again at once instead of at their next turn."""
        if s.ended: return
        for t in s.threads:
            if t.gate == "ask" and t.at > s.now and s.now - t.since >= s.TICK - EPS: t.at = s.now
        s.run_threads(); s.influencers()
    def phase(s): return s.phases[s.index] if 0 <= s.index < len(s.phases) else None
    def missions_on(s):
        p = s.phase()
        if not p or s.broken or s.zeroed is not None or s.threads_of(p, "main"): return
        if not s.completing:
            if s.v.hold_completion(s, p): return
            s.completing = True; s.note(f"mission {p.label()} main finished"); s.start_thread(p, "complete"); return
        if s.threads_of(p, "complete"): return
        s.completing = False; s.v.phase_completed(s, p); s.index += 1
        if s.index >= len(s.phases): s.index = -1; s.arm_wipe(False); s.out.append(("last",)); s.note(f"mission {p.label()} complete, no mission after"); return
        s.progress = s.index; s.out.append(("progress", s.index)); s.start_phase(s.phases[s.index])
    def shadow(s): return dict(squads={k: dict(v) for k, v in s.squads.items()}, seqs={k: v.copy() for k, v in s.seqs.items()}, flags=set(s.flags), objs={k: Obj(v) for k, v in s.objs.items()}, machines={k: dict(v) for k, v in s.machines.items()})
    def start_phase(s, p, how=""):
        s.attempt = s.now; s.asked29.clear()
        if how != "(hard wipe)": s.fallen, s.anew = (s.index, s.fallen_now()), set()
        s.note(f"mission {p.label()} starting {how}"); s.journal.begin(s.shadow()); s.arm_wipe(p.cls.decl.hard_wipe); s.out.append(("phase", p.label(), s.index)); s.archetypes(p)
        for n in ["init", "main"] + [t for t, (f, up) in p.cls.threads.items() if up and t not in ("init", "main", "complete")]: s.start_thread(p, n)
        s.v.phase_started(s, p, how)
    def arm_wipe(s, on):
        for r in s.facts.one[WIPE][:1]:
            if s.journal.sent.get(("wipe", r.key), (0, {}))[1].get("enabled", False) != on: s.set("wipe", r, dict(enabled=on))
    # -- telling
    def root_of_writer(s):
        i = s.now_thread.inst if s.now_thread else s.owner; return i.root() if i else None
    def set(s, kind, row, state, first=False): s.journal.note(kind, row.key, state, s.root_of_writer()); s.out.append(("set", kind, row.key, state, first))
    def sq(s, row): return s.squads.get(row.at) or SQ
    def squad(s, row, first=False, **ch):
        old = s.sq(row); st = {**old, **ch}; c = s.counts.get(row.at)
        if st["objective"] is None and row.at in s.aims and "aims" not in os.environ.get("D1_SCRIPT_OLD", "").split(","): st["objective"] = s.aims[row.at].key      # @objective above a squad, also where no script gives it a task: without it they shoot out of the door they came by and never leave it (seen by players, Dust Palace, 30 Dec 2026; Project Tiger, docs/activity/authoring-recipes.md 5.2). Task 0, the first place
        if c: st["roster"] = spread_cells(c, st["bodies"] or 0); st["beside"] = any(x and o for x, o in zip(*c))      # beside: a script wrote down bodies of the very kind that has a name; they come beside the named one
        s.squads[row.at] = st
        if any(st[k] != old[k] for k in ("wave", "killed", "deleted")) and row.at in s.recs: s.recs[row.at].tally = None
        s.set("squad", row, st, first)
    def bodies(s, row, n, **ch):
        n = s.held(row, n)
        if n > (s.sq(row)["bodies"] or 0): ch["placed_at"] = s.now
        s.squad(row, bodies=n, **ch)
    def held(s, row, n):
        if n > 0 and s.held_wipe and s.held_wipe[0] == s.index and row.at in s.held_wipe[1] and not (s.tale and s.fought[0] == s.index and row.at in s.fought[1]) and s.root_of_writer() is not s.phase(): return 0
        return n
    # -- counting
    def rec(s, at):
        r = s.recs.get(at)
        if r is None: r = s.recs[at] = Rec()
        return r
    def roster(s, row):
        c = s.counts.get(row.at)
        if c: return sum(c[0]) + sum(c[1])
        if row.cells: return sum(max(x, 1) for x in row.cells)
        return len(row.members) or 1
    def default_bodies(s, row): return s.roster(row) if row.at in s.starts_placed else 0
    def named_members(s, row): return row.members if row.cells and not any(row.cells) and len(row.members) == len(row.cells) else []
    def squad_bodies(s, row): b = s.sq(row)["bodies"]; return s.default_bodies(row) if b is None else b
    def lone(s, at):
        """The name kills report for this squad, and whether it is the squad's alone."""
        r = s.facts.at.get(at); i = r.ident if r and r.ident not in (None, EMPTY) else None; return i, i is not None and len(s.facts.idents.get(i, ())) == 1
    def incident_deaths(s, at):
        i, alone = s.lone(at)
        if i is None: return None
        r = s.recs.get(at); k = s.ident_kills.get(i, 0) if alone else (r.kills if r else 0) or 0
        return max(k, (r.deaths if r else 0) or 0)
    def deaths(s, at):
        i, alone = s.lone(at); r = s.recs.get(at)
        if alone: return max(s.ident_kills.get(i, 0), (r.deaths if r else 0) or 0)
        return None if r is None else r.deaths if r.kills is None else max(r.kills, r.deaths or 0)
    def scope_deaths(s, ats):
        n, by = 0, {}
        for at in dict.fromkeys(ats):
            i, _ = s.lone(at); r = s.recs.get(at); d = (r.deaths if r else 0) or 0
            if i is None: n += d
            else: by[i] = by.get(i, 0) + d
        return n + sum(max(d, s.ident_kills.get(i, 0)) for i, d in by.items())
    def squads_of(s, b_or_row):
        """A squad, or everything under a group of squads: rows."""
        row = b_or_row.row if type(b_or_row) is Bound else b_or_row
        if row is None or row.k not in (SQUAD, GROUP): return []
        if row.k == SQUAD: return [row]
        o = b_or_row if type(b_or_row) is Bound and b_or_row.children else next((o for o in s.objects if o.row is row and o.children), None); out = []
        for c in o.children if o else ():
            for r in s.squads_of(c):
                if r not in out: out.append(r)
        return out
    def occupied(s, g):
        m = [r for r in s.facts.groups[g].rows if r.k == MONITOR] if g in s.facts.groups else []
        if len(m) != 1: return None
        r = s.recs.get(m[0].at); return None if r is None or r.count is None else r.count > 0
    def stands_in(s, row):
        """Is anybody at a "location"? Its group's own room counter says so; where there is none, or it says nothing, the part of the map with the location's name does (every location of the scripts bears the name of one). Without this The Tracker's boss room waited 300 s for somebody who stood in it."""
        o = s.occupied(row.g)
        if o is not None: return o
        n = text_hash(row.name.rsplit(".", 1)[-1]); l = {b for b, x in s.facts.bubble_names.items() if x == n}
        return any(x.joined and x.region is not None and x.region >> 3 in l for x in s.seats.values())
    def player_count(s, b):
        if b.kind == MONITOR: r = s.recs.get(b.row.at); return (r.count if r else 0) or 0
        return 1 if b.kind == LOCATION and s.stands_in(b.row) else 0
    # -- where squads go: their objective's tasks
    def influencers(s):
        if not s.aims: return
        by = {}
        for at, o in s.aims.items(): by.setdefault(o.at, []).append(at)
        for at, squads in by.items():
            o = s.facts.at[at]
            if not o.tasks: continue
            v = o.tasks[0][1]      # the packages' lists carry no tree that is read (as in Tiger's): every squad stands on the first task's influencer
            for q in squads:
                r = s.rec(q)
                if r.infl != v: r.infl = v; s.squad(s.facts.at[q], influencer=v)
    # -- chance (Lehmer, as in the original's port: a seed gives the same mission again)
    def random(s): s.rand = s.rand * 48271 % 2147483647; return s.rand
    def random_int(s, lo, hi): r = s.random(); lo, hi = int(lo // 1), int(hi // 1); return lo + r % max(hi - lo + 1, 1)
    # -- the engine's own classes
    def library(s, lib, m, a=None, b=None, *_):
        if m == "random_int_inclusive": return s.random_int(a or 0, b or 0)
        if m == "random_int_never_highest_value": return s.random_int(a or 0, (1 if b is None else b) - 1)
        if m == "random_real": return s.random() / 2147483647 * (a or 0)
        if m in ("get_lifetime_sensor", "get_scoreboard", "get_lifetime_timer"):
            if m not in s.sensors:
                if m == "get_lifetime_timer": r = s.facts.scope.named("lifetime_timer"); r = r if r and r.k == TIMER else None
                else: l = s.facts.one[LIFETIME if m == "get_lifetime_sensor" else SCOREBOARD]; r = next((x for x in l if x.name == "lifetime"), l[0] if l else None)
                s.sensors[m] = s.bound(m[4:], r, owner=None) if r else Inert(s, m[4:])
            return s.sensors[m]
        if m == "all_players_are_ready": l = [x for x in s.seats.values() if x.joined]; return all(x.ready for x in l) if l else s.spawned
        if m in ("get_player_count", "get_ready_player_count"): l = [x for x in s.seats.values() if x.joined and (x.ready or m == "get_player_count")]; return len(l) if s.seats else int(s.spawned)
        if m == "get_player_sensor": return s.player(a) if isinstance(a, int) and a in s.seats else None
        if m in ("submit_incident_hash", "submit_incident_with_team"):
            h = s.v.name_of(a)
            if h is not None: s.v.dispatch(s, h, None)
            return True
        return unbound(m)
    def player(s, seat):
        if seat not in s.players_: s.players_[seat] = Player(s, seat)
        return s.players_[seat]
    def joined(s): return [k for k, x in sorted(s.seats.items()) if x.joined]
    def wipes_now(s): return s.wipes[1] if s.wipes[0] == s.index else 0
    READS = {"alive_count", "is_dead", "is_alive", "vitality", "get_health_fraction"}
    def note_fought(s, b, m):
        """The phase's main thread asks whether these live: that is what the phase fights. After a wipe they stand again even if they stood before it began (Project Tiger, reset.rs: fought_boss_parent_keys, there for bosses only; for the other squads it is our own reading [I])."""
        t = s.asking or s.now_thread; p = s.phase()
        if not t or t.name != "main" or p is None or t.inst.root() is not p: return
        r = b.row; l = [r] if r and r.k == SQUAD else [r.squad] if r and r.k == ACTOR and r.squad else [(s.raid.boss_binds.get(b.path) or [None])[0]] if b.type == "boss" else s.squads_of(b) if not r and b.children else []
        if s.fought[0] != s.index: s.fought = (s.index, set())
        s.fought[1].update(x.at for x in l if x)
    def verb(s, b, m, a):
        t = b.type
        if m in s.READS: s.note_fought(b, m)
        if t:
            f = s.RAID.get(("object" if t == "device" else t, m))
            if f and (r := f(s, b, *a)) is not s.v.NO: return r
        elif m in ("is_carried", "carrier") and b.kind == OBJECT or m == "place_counts" and b.kind == SQUAD: return s.RAID["object" if b.kind == OBJECT else "squad", m](s, b, *a)
        k = b.row.k if b.row else None; f = s.ROW.get((k, m))
        if f and (r := f(s, b, *a)) is not s.v.NO: return r
        f = s.VERB.get(m)
        if f: return f(s, b, *a)
        if not t and k in s.KINDS and (f := s.RAID.get((s.KINDS[k], m))) and (r := f(s, b, *a)) is not s.v.NO: return r      # a thing reached through another script's handle has no type written down: its record says what it is (the lift of Cayde's Stash)
        s.unresolved[f"{b.path}.{m}()"] = t; return unbound(m)
    KINDS = {SQUAD: "squad", OBJECT: "object", DOOR: "object", MONITOR: "player_monitor", GHOST: "ghost_link"}
    # -- the games' reports. at = (group, number)
    def seen_alive(s, at, n):
        """Bodies of a squad that live, as the owner of its area counts them."""
        if s.v.stale(s, at, n): return 0
        r = s.rec(at); ref, r.ref = r.ref if r.ref is not None else r.alive, None; died = 0
        if ref is not None and n < ref: died = ref - n; r.deaths = (r.deaths or 0) + died
        r.alive = n; return died
    def seen_dead(s, at, n):
        """Deaths told one by one (beside the living), for squads whose count came late."""
        r = s.rec(at); r.proven = (r.proven or 0) + n
        if r.proven > (r.deaths or 0): r.deaths = r.proven
    def seen_actor(s, at, spent, there):
        s.rec(at).bound = (spent, there)
        if there and not spent and at in s.lives: s.lives[at]["await"] = False
        s.v.named_reading(s, at, spent)
    OWN_WAY = {(0xF72ADF7F, 92)}      # triggers whose script has another way of its own after a wipe: the plate in the Abyss (tools/abyssexit.py)
    ANEW = {(0x43F9E8C0, 71), (0x43F9E8C0, 72)}      # put on anew by their own script without a wipe, to be gone through once more: the two of the Launch Tubes' court, when the gate opens. Who had been there before stood in front of the locked door for ever
    def used_up(s):
        """The game tells of a trigger once for each seat and activity, whatever is done to it afterwards (Project Tiger, gorgons-spec.md; 85 of our games, 31 Dec 2026: none told twice). After a wipe the scripts ask for it again and would wait for ever, or for their longest time limit (Shield Brothers' garden: five minutes twice).
        So one that was gone through before counts by itself, if it is asked for and somebody is in its part of the map: as long after the new start as it took these people the first time, and as long after the question. That is their own pace and no number of ours. Somebody it has not told of yet still sets it off himself.
        Without a wipe only for a place somebody is sent to: who ran ahead has been there. The music's script had read it, the objective began afterwards, put it on anew and waited for ever (moon_portal_2, act_moon_m1_launchtubes). And for the few that a script puts on anew itself (ANEW): as long after that question as after the first."""
        if not s.spent or "spent" in os.environ.get("D1_SCRIPT_OLD", "").split(","): return
        run = (s.index, s.wipes_now())
        for at, (since, last) in list(s.asked29.items()):
            x = s.spent.get(at)
            if not x or at in s.OWN_WAY or x[3] == run or s.now - last > 2 or x[4] == s.index and (s.now - s.attempt < x[0] or s.now - since < x[1]): continue      # one of an earlier phase had told before this one began
            r = s.facts.at.get(at)
            if s.wipes_now() <= 0 and not (r and (r.name or "").endswith("._player_trigger") and s.now - since >= 1 or at in s.ANEW and s.now - since >= x[1]): continue
            home = r and getattr(r, "home", None); here = [k for k, q in s.seats.items() if q.joined and not q.dead and (not home or q.region is not None and q.region >> 3 in home)]
            if not here: continue
            x[3] = run; s.note(f"{r.name if r else at} counts, {s.now - s.attempt:.0f} s after the new start: the game tells of it only once"); told = [k for k in here if k in x[2]] or here[:1]
            for k in told: s.seen_trigger(at, k)
    def seen_trigger(s, at, seat=None):
        if at not in s.spent: q = s.asked29.get(at); s.spent[at] = [s.now - s.attempt, s.now - q[0] if q and s.now - q[1] <= 2 else 0, set(), None, s.index]
        if seat is not None: s.spent[at][2].add(seat)
        r = s.rec(at); r.fired, r.read = s.now, False
        if seat is not None:
            w = s.raid.witness.setdefault(at, [[], None]); w[1] = seat
            if seat in s.seats and s.seats[seat].joined and seat not in w[0]: w[0].append(seat)
        b = next((o for o in s.objects if o.row and o.row.at == at and o.kind == TRIGGER), None)
        if b and b.watch and not b.watch["off"]: b.watch["n"] += 1; s.v.handler(s, b, fnv("player_trigger"), Meta(s.joined()[:1]))
    def seen_film(s, at):
        for b in list(s.objects):
            if b.row and b.row.at == at and b.kind == CINEMATIC and not b.film_done: b.film_done = True; s.set("film", b.row, dict(playing=None))
        if s.film and s.film[0] == at:
            was, s.film = s.film[1], None; l = s.library("", "get_lifetime_sensor")
            if was == 2 and type(l) is Bound and l.life["state"] == 3: l.life["state"] = was; s.v.push_life(s, l)
    def seen_incident(s, number, name=None, seat=None, at=None, kill=None):
        """number = the incident's number in the game's table; name = its name's hash if known."""
        s.v.incident_number(s, number, seat, at, kill)
        if name is not None: s.v.dispatch(s, name, Meta([seat] if seat is not None else s.joined()[:1], kill), seat, at)
    def seen_kill(s, ident=None, where=None, what=None, killer=None, victim=None, names=(), bubble=None):
        s.kill_incidents += 1; k = dict(ident=ident, what=what, killer=killer, victim=victim, names=names, bubble=bubble)
        if ident is not None:
            s.ident_kills[ident] = s.ident_kills.get(ident, 0) + 1; ats = s.facts.idents.get(ident, ())
            if len(ats) > 1:
                near = [q for q in ats if where and any(sum((x - y) ** 2 for x, y in zip(p, where)) <= 1 for p in s.facts.at[q].spawns)]; l = [q for q in near if s.recs.get(q) and s.recs[q].alive is not None] or near or ats
                q = max(l, key=lambda q: s.squad_bodies(s.facts.at[q]) - ((s.recs[q].kills if q in s.recs else 0) or 0)); r = s.rec(q); r.kills = (r.kills or 0) + 1
        s.v.any_kill(s, k)
    def seen_seat(s, seat, joined=None, spawned=None, bound=None, dead=None, team=None, region=None, killer=None):
        x = s.seats.get(seat); new = x is None or joined and not x.joined
        if joined is False:
            if x: del s.seats[seat]; s.v.roster_changed(s); s.v.seat_event(s, "on_left", seat); s.v.dispatch(s, fnv("player_left"), Meta([seat]), seat); s.v.check_defeat(s)
            return
        if x is None: x = s.seats[seat] = Seat()
        if joined and not x.joined: x.joined = True; s.v.roster_changed(s); s.v.seat_event(s, "on_joined", seat); s.v.dispatch(s, fnv("player_joined"), Meta([seat]), seat)
        if team is not None: x.team = team
        if region is not None: x.region = region; s.raid.region = region
        if spawned: x.spawned = x.loaded = x.ready = True; x.bound = x.dead = False; s.spawned = True; s.raid.epoch += 1; s.v.seat_event(s, "on_respawned", seat)
        if bound and x.spawned and not x.dead: x.bound = True
        if dead and x.cohort and not x.dead: x.dead = True; x.ready = False; x.death = (s.now, killer); s.v.seat_event(s, "on_died", seat); s.v.check_defeat(s)
    def seen_monitor(s, at, n, seats=None, revision=None):
        s.rec(at).count = n; m = s.raid.monitors.setdefault(at, dict(rev=None, n=0, seats=None, ok=False, stale=None))
        if revision is not None and m["stale"] is not None and revision <= m["stale"]: return
        m.update(rev=revision if revision is not None else (m["rev"] or 0) + 1, n=n, seats=seats, ok=True, stale=None)
    def set_active(s, groups): s.active = set(groups) if groups is not None else None
    # -- a wipe: the running phase begins again
    def tree(s, roots):
        def under(i):
            while i:
                if i in roots: return True
                i = i.parent
            return False
        return under
    def stop(s, roots):
        under = s.tree(roots); l = [t for t in s.threads if under(t.inst)]
        for t in l: s.drop(t)
        return len(l)
    def writers(s): return [w for w in dict.fromkeys(s.journal.touched.values()) if w and not w.phase and not w.dead and w is not s.root]
    def wipe_squads(s):
        """The dark: everything the phase put there stops and goes; reset() then starts it again."""
        p = s.phase()
        if not p: return
        if s.fallen[0] == s.index:      # who was dead when the part began and was called again in it
            for at in s.fallen[1]:
                st, k = s.squads.get(at), s.journal.base.get(("squad", s.facts.at[at].key))
                if st and (st["bodies"] or 0) > 0 and ((st["placed_at"] or -1) >= s.attempt or k and st["wave"] != k[1]["wave"]): s.anew.add(at)
        s.stopped = s.writers(); s.stop([p] + s.stopped); s.zeroed = [r for at, st in list(s.squads.items()) if (st["bodies"] or 0) > 0 for r in (s.facts.at[at],)]
        for r in s.zeroed: s.bodies(r, 0); s.v.unplace(s, r); s.v.forget_body(s, r)
    def reset(s):
        p = s.phase()
        if not p: return False
        if s.zeroed is not None:
            lit = {k[1][::2] for k, (q, st) in s.journal.base.items() if k[0] == "squad" and (st["bodies"] or 0) > 0}; old = s.held_wipe[1] if s.held_wipe and s.held_wipe[0] == s.index else set(); s.held_wipe = (s.index, old | lit)
        others = list(dict.fromkeys([*s.writers(), *(w for w in s.stopped if not w.dead and not s.tale)])); s.stopped = []      # who was stopped in the dark is started again: taking the bodies away writes over who had put them there, and The Devils' Lair's boss room stayed without its script
        roots = [p] + others; mine = {o.row.key for o in s.objects if o.row and s.tree(others)(o.owner)}; keys = [k for k in s.journal.sent if k in s.journal.touched or k[1] in mine and k[0] not in ("wipe", "lifetime", "scoreboard")]; dark = {r.at for r in s.zeroed or ()}
        s.discard(roots)
        for k in keys: s.restore(k, k[1] in mine)
        if s.zeroed is not None: s.leave_fallen() if s.tale else s.empty(roots)
        for o in s.objects:
            if o.row and (o.row.key in mine or o.row.at in dark): o.fresh(); s.catch_up(o, s.restarted[o.row.key]) if o.row.key in s.restarted else None; s.place_kills.pop(o.row.at, None); s.felled.pop(o.row.at, None); s.wave_deaths.pop(o.row.at, None)
        s.flags = set(s.journal.shadow["flags"]); s.wipes = (s.index, s.wipes_now() + 1); s.rebuild(roots); s.zeroed = None; s.completing = s.broken = False; s.start_phase(s.phase(), "(hard wipe)")
        for i in [s.instances[o.cls.stem] for o in others]: s.archetypes(i); s.autostart(i)
        return True
    tale = False      # a mission of the story or a quest (mission.py): there everybody who stood in the room comes again. The rule of empty() is from a recording of a strike; in Queen's Ransom, The Ruling House and A Kell Rising the script waited for ever for the death of squads it had taken away (30 Dec 2026)
    stopped = []
    fallen, anew = (-1, {}), frozenset()      # (phase, {squad that was dead when it began: its deaths}), and those of them called again since
    def fallen_now(s):
        """Whose bodies are all dead at this moment: told so by their owner, killed by the script, or every one of them has a name and is spent."""
        out = {}
        for at, st in s.squads.items() if s.tale and "fallen" not in os.environ.get("D1_SCRIPT_OLD", "").split(",") else ():
            r, x, n = s.facts.at.get(at), s.recs.get(at), st["bodies"] or 0
            if r is None or n <= 0 or any(o.row is r and o.pending for o in s.objects): continue      # pending: called again, and what was told last is of the life before
            inc = s.incident_deaths(at)
            if x and x.alive is not None: dead = x.alive <= 0
            elif s.v.named_only(s, r): dead = s.v.members_alive(s, r) == 0
            else: dead = inc is not None and inc - s.place_kills.get(at, 0) >= n
            if dead or s.felled.get(at) == n: out[at] = (x.deaths if x else None) or inc or n
        return out
    def leave_fallen(s):
        """A mission's wipe: everybody who stood in the room when the part began comes again, but who was dead by then stays dead. They all came back, and in Kings of Decay the first part's boss and his two waves, 31 bodies, left no room for the three turrets the second part is about (RAIDS, 1 Jan 2027)."""
        if s.fallen[0] != s.index: return
        for at, died in s.fallen[1].items():
            if s.sq(s.facts.at[at])["bodies"]: s.bodies(s.facts.at[at], 0); s.v.unplace(s, s.facts.at[at])
            x = s.rec(at); x.alive, x.deaths = 0, died      # a script that asks whether they are dead hears what it heard before
        if s.held_wipe: s.held_wipe = (s.held_wipe[0], {a for a in s.held_wipe[1] - s.anew if a in s.fallen[1] or s.sq(s.facts.at[a])["bodies"]})      # whom the part itself calls again may come; so may who stood here and is not put back, because his own script begins anew and calls him (The Dark Beyond, after the second fall in one part: his kill was missing for ever)
    def lies(s, at): return s.fallen[0] == s.index and at in s.fallen[1] and not s.sq(s.facts.at[at])["bodies"]
    foes = -1, frozenset()        # (phase, the squads with a named member that its own threads have counted)
    fights = -1, frozenset()      # (phase, the "boss" names its own threads have asked for)
    def empty(s, roots):
        """After a wipe only what the phase puts there itself comes: whoever stood there before it began stays away, dead or alive. Without this The Undying Mind's hall got all the enemies of the way to her once more, and her own had to wait for a place among the 38 the game carries.
        One exception: a boss from before that this phase fights stands again (The Shadow Thief's tank). Rule: Project Tiger, d1-bungiescript host/reset.rs, after a recording of the real servers (The Devils' Lair with wipes: the waves came again, the refinery's enemies never)."""
        l = [x for p, x in s.raid.boss_binds.items() if s.fights[0] == s.index and p in s.fights[1]]; fought = {x[0].at for x in l if x[0]} | (set(s.foes[1]) if s.foes[0] == s.index else set()); s.held_wipe = (s.index, s.held_wipe[1] - fought)
        for at, st in list(s.squads.items()):
            r = s.facts.at[at]
            if not (st["bodies"] or 0) > 0: continue
            if at in fought:
                for m in s.named_members(r):
                    o = s.holders.get(m.at)
                    if o: o.placed = None; s.v.push_actor(s, o)
            else: s.bodies(r, 0); s.v.unplace(s, r)
    def restore(s, k, anew):
        kind, key = k; now = s.journal.sent[k]; row = s.facts.rows[key]; before = (s.journal.origin or {}).get(k) if anew else s.journal.base.get(k)
        if before and before[0] == now[0]: return
        cur = now[1]; st = dict(before[1]) if before else None; at = row.at
        if kind == "squad": st = {**(st or {**SQ, "bodies": 0}), "wave": max((st or cur)["wave"], cur["wave"]) + 1}; s.squads[at] = st
        elif kind == "actor":
            if st is None: st = dict(placed=False, incarnation=cur.get("incarnation"))
            elif st.get("placed"): st["incarnation"] = max(st.get("incarnation") or 1, cur.get("incarnation") or 1) + 1; st.pop("kill", None)
        elif kind == "object":
            o = Obj((s.journal.shadow["objs"].get(key)) if not anew else None); c = s.objs.get(key) or Obj()
            o.inc = max(o.inc, c.inc) + 1
            for f in ("rev", "use_stamp", "cap_lock", "cap_reset", "fac_stamp"): setattr(o, f, max(getattr(o, f), getattr(c, f)) + 1 if getattr(c, f) else 0)
            if st is None: o.present = False
            s.objs[key] = o; st = s.v.object_state(o)
        elif kind == "objective": st = dict(slots=(st or {}).get("slots", []), unk1=max((st or {}).get("unk1") or 0, cur.get("unk1") or 0) + 1)
        elif kind == "loot": st = dict(enabled=bool(st and st["enabled"]), epoch=max((st or cur)["epoch"], cur["epoch"]) + 1)
        elif kind == "passenger": st = st or dict(passenger=None, state=0)
        elif kind == "sequence":
            q = s.journal.shadow["seqs"].get(at); s.seqs[at] = q.copy() if q else Seq(s.seqs.get(at)); st = st or dict(pairs=None, playing=None, target=None)
        elif kind == "machine": m = s.journal.shadow["machines"].get(key); s.machines.pop(key, None); s.machines.update({key: dict(m)} if m else {})
        s.journal.put(k, st); r = s.recs.get(at)
        if r: s.recs[at] = Rec(r.count, r.inside)
        if st is None: s.out.append(("clear", kind, key))
        else:
            s.out.append(("set", kind, key, st, False))
            if anew: s.restarted[key] = st
    def discard(s, roots):
        s.stop(roots); under = s.tree(roots); gone = set()
        for o in s.objects:
            if o.owner and under(o.owner): gone.add(o.id)
        s.objects = [o for o in s.objects if o.id not in gone]; s.live = {k: b for k, b in s.live.items() if k not in gone}; s.holders = {k: b for k, b in s.holders.items() if b.id not in gone}
        s.engage = {k: [b for b in l if b.id not in gone] for k, l in s.engage.items()}; s.managers = [m for m in s.managers if not under(m.owner)]
        for m in s.managers: m.list = [x for x in m.list if not under(x["i"])]
        s.shared = {k: i for k, i in s.shared.items() if not under(i)}; s.started = {x for x in s.started if not under(x[0])}; s.raid.forget(gone); s.under = under
    def rebuild(s, roots):
        """The same scripts afresh; whoever held an old one gets the new one (or finds it again by name)."""
        new = {}
        for o in roots:
            g = o.scope.own; o.dead = True; n = s.build(o.cls, "", (), o.scope, None); new[o] = n
            if o in s.phases: s.phases[s.phases.index(o)] = n
            if s.root is o: s.root = n
        for i in list(s.instances.values()) + list(s.shared.values()):
            if i in new.values(): continue
            for k, v in list(i.V.items()):
                if type(v) is Inst and s.under(v): i.V[k] = new[v] if v in new else None; None if v in new else i.V.pop(k)
        for n in new.values(): s.owned(n, lambda: n.cls.bind(n))
    def jump(s, index):
        """To a phase by number (a checkpoint, a debug step)."""
        p = s.phase()
        if p: s.discard([p]); s.rebuild([p])
        s.index = s.progress = index; s.wipes = (-1, 0); s.completing = s.broken = False; s.start_phase(s.phases[index], "(jump)")
def spread_cells(c, bodies):
    """A squad's bodies over its kinds of members, in the proportions a script wrote down (largest remainders first)."""
    w, own = c; total = sum(w)
    if not total: return list(w)
    n = max(bodies - sum(own), 0); exact = [n * x / total for x in w]; out = [int(x) for x in exact]; left = n - sum(out)
    for i in sorted(range(len(w)), key=lambda i: (-(exact[i] - out[i]), i)):
        if left <= 0: break
        out[i] += 1; left -= 1
    return out
