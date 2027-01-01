# SPDX-License-Identifier: GPL-2.0-or-later
# Parts: Copyright 2026 Destiny 1 Preservation Project (server/crates/d1-bungiescript/src/host/natives and host/raid, GPL-2.0-or-later). Rewritten in Python for this server.
"""What a script can say to a handle: VERB[verb](host, handle, ..), ROW for kinds that answer a verb their own way, RAID for the handle types of the community's own scripts (raid, boss, receipt, fireteam ..). NO = "not mine, ask further"."""
import os, random
from .host import *
from .host import DOOR, Bound, Inst, Table, Meta, Seq, Obj, SQ, C, R, Arr, show, truthy, text_hash, unbound, FN, GEN, EMPTY, EPS, ScriptError
NO = object(); VERB, ROW, RAID = {}, {}, {}
def v(*names):
    def put(f):
        for n in names: VERB[n] = f
        return f
    return put
def rv(kind, *names):
    def put(f):
        for n in names: ROW[kind, n] = f
        return f
    return put
def ra(types_, *names):
    def put(f):
        for t in types_.split():
            for n in names: RAID[t, n] = f
        return f
    return put
def num(x, d=0): return d if x is None or isinstance(x, bool) or not isinstance(x, (int, float)) else x
def row_of(x, *kinds): r = x.row if type(x) is Bound else None; return r if r is not None and (not kinds or r.k in kinds) else None
def name_of(x):
    """A name's hash, from a name, a 0x word or a number."""
    if isinstance(x, bool): return None
    if isinstance(x, (int, float)): return int(x) & 0xFFFFFFFF
    if isinstance(x, str): return text_hash(x)
    return EMPTY if type(x) is Bound and x.row is None and x.path.rsplit(".", 1)[-1] == "invalid" else None
def kids(f):
    """For a group of squads: each of its children."""
    def g(h, b, *a):
        if b.children:
            for c in list(b.children): g(h, c, *a)
            return True
        return f(h, b, *a)
    return g
def total(f):
    def g(h, b, *a): return sum(g(h, c) for c in b.children) if b.children else f(h, b, *a)
    return g
# ---- what comes round every tick for some handles
def advance(h, b, dt):
    k = b.kind; keep = False
    if k == OBJECT and b.row:
        o = h.objs.get(b.row.key)
        if o and o.held: o.held = False; push_object(h, b) if o.rev or o.on or o.off or o.use_filter else None
        if o and o.cap and not o.cap_locked and (b.capture or 0) < 1 and cap_sense(h, b) is None: keep = True
    if k == ACTOR and b.script: keep = rearm(h, b, dt)
    t = b.timer
    if t and t["run"]: t["left"] = min(t["len"], max(t["left"] - dt * t["rate"], 0)); keep = True
    if b.life["end"] is not None:
        if h.now >= b.life["end"] - EPS: b.life.update(end=None, state=6); push_life(h, b); h.ended = True; h.out.append(("ended",)); h.note("activity ended")
        else: keep = True
    if not keep: h.live.pop(b.id, None)
def alive_(h, b): h.live[b.id] = b
# ---- squads
def key_life(h, m): return h.lives.get(m.at)
def named_only(h, r): m = h.named_members(r); return bool(m) and h.roster(r) <= len(m) and not h.sq(r)["carried"]
def life_over(h, m):
    l = h.lives.get(m.at)
    if not l: return False
    x = h.recs.get(m.at); return l["off"] or not l["await"] and bool(x and x.bound and x.bound[0])
def settle(h, b, r):
    if not named_only(h, r): return
    m = h.named_members(r)
    if not all(x.at in h.lives for x in m) or any(h.lives[x.at]["await"] for x in m) or alive_count(h, b) > 0: return
    retire(h, r)
def renews(h, b, r): settle(h, b, r); return named_only(h, r) and all(life_over(h, m) for m in h.named_members(r))
def retire(h, r):
    for m in h.named_members(r):
        if m.at in h.lives: h.lives[m.at]["off"] = True
def note_place(h, b, n):
    b.desired = n; r = row_of(b)
    if not r: return
    r = r.squad or r if r.k == ACTOR else r; b.inc_at = h.incident_deaths(r.at) or 0; h.place_kills[r.at] = b.inc_at
def set_bodies(h, b, n):
    r = row_of(b)
    if r and r.k == SQUAD: n = h.held(r, n)
    note_place(h, b, n)
    if r and r.k == SQUAD:
        h.bodies(r, n)
        if n > 0: place_named(h, b, r)
        else: retire(h, r)
    return True
def place_named(h, b, r):
    if h.sq(r)["carried"]: return
    for m in h.named_members(r):
        o = h.holders.get(m.at); anew = life_over(h, m); l = h.lives.get(m.at); inc = max(o.inc if o else 1, l["inc"] if l else 1) + anew
        h.lives[m.at] = {"inc": inc, "off": False, "await": anew or bool(l and l["await"])}
        if o:
            o.placed = None
            if anew: o.inc, o.kill, o.drops, o.drop_id = inc, None, [], 0
            push_actor(h, o)
        else: h.set("actor", m, dict(placed=True, incarnation=inc if inc > 1 else None))
def push_or(h, m, st):
    o = h.holders.get(m.at)
    if o: push_actor(h, o)
    else: h.set("actor", m, st)
def squad_there(h, b): r = row_of(b); r = r.squad if r else None; return r is not None and h.squad_bodies(r) > 0
def push_actor(h, b):
    r = row_of(b, ACTOR)
    if not r: return True
    h.holders[r.at] = b; st = dict(placed=b.placed if b.placed is not None else squad_there(h, b), carried=bool(r.squad and h.sq(r.squad)["carried"]))
    if b.beh: st["behaviour"] = dict(channels=list(b.channels.items()), hold=b.hold, incarnation=b.beh, temperaments=list(b.moods))
    if b.script: st["script"] = b.script
    if r.at in h.despawns: st["despawn"] = h.despawns[r.at]
    if b.drops: st["drop"] = dict(id=b.drop_id, squads=[x.key for x in b.drops])
    if b.kill: st["kill"] = b.kill
    if b.inc > 1: st["incarnation"] = b.inc
    h.set("actor", r, st); return True
def place_actor(h, b, on):
    if on and b.placed: b.inc += 1; b.drops, b.drop_id = [], 0
    b.placed = on; note_place(h, b, int(on)); return push_actor(h, b)
@v("place")
@kids
def place(h, b, *_):
    r = row_of(b)
    if not r: return True
    if r.k == ACTOR: return place_actor(h, b, True)
    if r.k == SQUAD: settle(h, b, r); return set_bodies(h, b, h.roster(r))
    return True
@v("remove")
@kids
def remove(h, b, x=None, *_):
    if b.kind == FILTER: return filter_row(h, b, x, True)
    if b.kind == ACTOR: return place_actor(h, b, False)
    return set_bodies(h, b, 0) if b.row else True
@v("respawn")
@kids
def respawn(h, b, *_):
    r = row_of(b, SQUAD)
    if not r: return alive_count(h, b) > 0 if b.row and alive_count(h, b) > 0 else place(h, b)
    if renews(h, b, r): return set_bodies(h, b, b.desired or h.roster(r))
    there = h.squad_bodies(r)
    if not b.desired and not there: return place(h, b)
    if felled(h, r):      # killed by the script since: all of them once more, as a new wave
        want = b.desired or h.roster(r); h.felled.pop(r.at); n = h.held(r, want); note_place(h, b, want); h.bodies(r, n, wave=h.sq(r)["wave"] + 1); return True
    if named_only(h, r): return True
    want = b.desired or h.roster(r); less = max(want - alive_count(h, b), 0)
    if not less: return True
    if h.held(r, there + less) <= there: h.bodies(r, there + less); return True
    h.bodies(r, there + less); note_place(h, b, want); b.pending = True; return True
@v("despawn")
@kids
def despawn(h, b, *_):
    r = row_of(b)
    if r and r.k == ACTOR: despawn_actor(h, b, r)
    elif r and r.k == SQUAD: note_place(h, b, 0); despawn_squad(h, r)
    return True
def despawn_actor(h, b, r): h.despawns[r.at] = h.despawns.get(r.at, 0) + 1; b.placed = False; push_actor(h, b)
def despawn_squad(h, r):
    h.bodies(r, 0, deleted=(h.sq(r)["deleted"] or 0) + 1); retire(h, r)
    for m in h.named_members(r):
        o = h.holders.get(m.at)
        if o: despawn_actor(h, o, m)
        else: h.despawns[m.at] = e = h.despawns.get(m.at, 0) + 1; h.set("actor", m, dict(placed=False, despawn=e))
def forget_body(h, r):
    """The room was cleared away around a squad: what its bodies and its boss last said is not true of the next ones (The Wakening's soul counted as there and was never called again. Project Tiger: renew_read_only_bosses)."""
    for m in r.members:
        x = h.recs.get(m.at)
        if x: x.health = None
    if is_raid(h): return      # a raid's script renews its bosses itself
    q = h.raid.squads.get(r.at)
    if q: q["away"] = True      # not placed any more: the dock of venus_portal_2_redux asks for that before it calls them again, and then waited 15 minutes for the death of nobody
    at = {r.at, *(m.at for m in r.members)}
    for p, l in h.raid.boss_binds.items():
        if any(q and q.at in at for q in l[:2]) and p in h.raid.bosses: h.raid.bosses[p].update(told=False, v=None, vmax=0, s=None, smax=0, seen=None)
def unplace(h, r):
    for m in h.named_members(r):
        o = h.holders.get(m.at)
        if o: o.placed = False; push_actor(h, o)
@v("kill")
@kids
def kill(h, b, *_):
    r = row_of(b)
    if r and r.k == ACTOR: b.kill = (b.kill or 0) + 1; return push_actor(h, b)
    if r and r.k == SQUAD: h.felled[r.at] = h.squad_bodies(r); h.squad(r, killed=(h.sq(r)["killed"] or 0) + 1); retire(h, r)
    return True
def felled(h, r):
    """kill() ends a squad's life and leaves its count as it was. A respawn() after it used to count on from there: the next life brought twice as many, and for the script they were never all dead (the Warpriest's second round of Adepts, Golgoroth's waves: each stood still until the script's own time limit)."""
    n = h.felled.get(r.at); return bool(n) and n == h.squad_bodies(r) and not named_only(h, r)
def member_placed(h, r, m): o = h.holders.get(m.at); return o.placed if o and o.placed is not None else h.squad_bodies(r) > 0
def members_alive(h, r):
    n = 0
    for m in h.named_members(r):
        l, x = h.lives.get(m.at), h.recs.get(m.at); spent = not (l and l["await"]) and bool(x and x.bound and x.bound[0]); n += member_placed(h, r, m) and not spent
    return n
@v("alive_count")
@total
def alive_count(h, b, *_):
    r = row_of(b)
    if not r: return 0
    r = r.squad or r if r.k == ACTOR else r; at = r.at; q = h.raid.squads.get(at)
    if h.named_members(r) and (p := h.phase()) and h.root_of_writer() is p: h.foes = (h.index, (h.foes[1] if h.foes[0] == h.index else set()) | {at})      # as in boss(): the phase's own thread counts it, so the phase fights it (Sepiks Prime is put there by the ship's thread, before the phase)
    if q and q["told"]: return max(h.squad_bodies(r) - max(q["credit"], len(q["named"])), 0)
    inc, x = h.incident_deaths(at), h.recs.get(at); told = x.alive if x else None; tally = x.tally if x else None
    if b.pending:
        if not told: return b.desired
        b.pending = False
    if tally is not None:
        lost = sum(max(c, 0) for c in tally); named = sum(member_placed(h, r, m) for m in h.named_members(r)); n = 0 if told == 0 and lost > 0 else max(h.squad_bodies(r) - named - lost, 0) + members_alive(h, r)
        if inc is None: return n
        placed, base = (b.desired, b.inc_at) if b.desired > 0 else (h.squad_bodies(r), h.place_kills.get(at, 0)); return min(n, max(placed - (inc - base), 0))
    if inc is not None: placed, base = (b.desired, b.inc_at) if b.desired > 0 else (h.squad_bodies(r), 0); n = max(told or 0, placed - (inc - base), 0)
    else: n = told if told is not None else b.desired if b.desired > 0 else h.squad_bodies(r)
    if told is None and inc is None and b.desired <= 0 and not h.squad_bodies(r) and "ship" not in os.environ.get("D1_SCRIPT_OLD", "").split(",") and h.named_members(r): return members_alive(h, r)      # a ship called by itself, and no word of its squad yet: the pilot the script put there counts by his own record. Without it The Dark Beyond waited for ever for a ship that hung in the air, unless the console tells of the squad
    if h.named_members(r): n = min(n, max(h.squad_bodies(r) - sum(member_placed(h, r, m) for m in h.named_members(r)), 0) + members_alive(h, r))
    return n
@v("max_count")
@total
def max_count(h, b, *_): return h.roster(b.row) if b.kind == SQUAD else int(b.kind == ACTOR)
@v("current_in_combat_count", "count_at_firing_area")
@total
def combat(h, b, *_):
    r = row_of(b)
    if not r: return 0
    r = r.squad or r if r.k == ACTOR else r; x = h.recs.get(r.at); return x.combat if x and x.combat is not None else alive_count(h, b)
@v("is_bound")
def is_bound(h, b, *_):
    r = row_of(b, ACTOR)
    if not r: return False
    on = b.placed if b.placed is not None else squad_there(h, b); x = h.recs.get(r.at)
    if on and b.placed is None and (not x or x.bound is None) and "bound" not in os.environ.get("D1_SCRIPT_OLD", "").split(",") and (y := h.recs.get(r.squad.at)) and y.alive == 0 and (y.deaths or 0) >= h.squad_bodies(r.squad): return False      # he came with his squad, no word of himself, and the squad says all its bodies are dead: so is he. Without it Exclusion Zone waited 900 s beside its dead boss
    return on if not x or x.bound is None else on and x.bound[1] and not x.bound[0]
@v("add_child")
def add_child(h, b, c=None, *_):
    if type(c) is Bound: b.children.append(c)
    return True
@v("set_objective")
@kids
def set_objective(h, b, o=None, *_):
    r, o = row_of(b, SQUAD), row_of(o, OBJECTIVE)
    if r and o: h.squad(r, objective=o.key)
    return True
@v("set_task")
@kids
def set_task(h, b, t=None, *_):
    r = row_of(b, SQUAD)
    if not r: return True
    o = h.sq(r)["objective"]; o = h.facts.rows.get(o) if o else None; told = o is None; w = name_of(t); isn = isinstance(t, (int, float))
    if told: o = h.aims.get(r.at)
    if o is None and not isn:
        l = [x for x in h.facts.groups[r.g].rows if x.k == OBJECTIVE and any(y[0] == w for y in x.tasks)]; o = l[0] if len(l) == 1 else None
    if o is None: h.unresolved[f"{b.path}.set_task({show(t)})"] = "no objective"; return True
    n = t if isn else next((i for i, y in enumerate(o.tasks) if y[0] == w), None)
    more = None
    if n is None and (x := h.task_names.get(o.name.rsplit(".", 1)[-1], {}).get(w)) is not None: n, more = x if isinstance(x, tuple) else (x, None)      # names the packages do not hold, written down by Project Tiger
    elif n is None or not 0 <= n < max(len(o.tasks), 1): n = None
    if n is None: h.unresolved[f"{b.path}.set_task({show(t)})"] = o.name; return True
    ch = dict(task=n, selector=more, task_influencer=o.tasks[int(n)][1] if n == int(n) and n < len(o.tasks) else None)
    if told: ch["objective"] = o.key
    h.squad(r, **ch); return True
# moods, channels
def push_mood(h, b):
    r = row_of(b)
    if r and r.k == ACTOR: b.beh += 1; return push_actor(h, b)
    if r and r.k == SQUAD: h.squad(r, temperaments=tuple(b.moods))
    return True
def mood(on):
    @kids
    def f(h, b, t=None, *_):
        if not isinstance(t, str) or not b.row: return True
        x = text_hash(t)
        if on:
            if len(b.moods) >= 4: return True
            if x not in b.moods: b.moods.append(x)
        elif x in b.moods: b.moods.remove(x)
        return push_mood(h, b)
    return f
VERB["activate_temperament"], VERB["deactivate_temperament"] = mood(True), mood(False)
@v("set_behaviour_hold")
@kids
def set_hold(h, b, x=None, y=None, *_):
    if b.kind != ACTOR or not all(isinstance(q, (int, float)) and 0 <= q <= 255 for q in (x, y)): return True
    b.hold = [int(x), int(y)]; return push_mood(h, b)
@v("set_channel_scalar")
def channel_scalar(h, b, n=None, x=0, *_):
    if b.kind != ACTOR or not isinstance(n, str) or not n: return True
    k = lang.fnv(n)
    if k not in b.channels and len(b.channels) >= 4: return True
    b.channels[k] = num(x); return push_mood(h, b)
# ships that bring squads
def dropping(h, b):
    r = row_of(b, ACTOR)
    if not r or not b.drop_id: return False
    x = h.recs.get(r.at); a = x.ack if x else None
    return a[0] != b.drop_id or a[1] if a and a[0] is not None and a[0] >= b.drop_id else h.now - b.drop_since < 45
VERB["is_dropping"] = lambda h, b, *_: dropping(h, b)
@v("drop_squad")
def drop_squad(h, b, q=None, *_):
    r = row_of(b, ACTOR); l = [x for x in h.squads_of(q) if x.g == r.g] if r and type(q) is Bound else []
    if not l: return True
    if not dropping(h, b): b.drops = []
    for x in l:
        if x not in b.drops: b.drops.append(x)
        who = next((o for o in [q] + q.children if o.row is x), None); rec = h.recs.get(x.at); n = alive_count(h, who) if who else (rec.alive if rec else 0) or 0; lost = h.deaths(x.at) or 0; size = h.roster(x)
        if n <= 0: h.wave_deaths[x.at] = lost; h.bodies(x, size, carried=True, wave=h.sq(x)["wave"] + 1); squad_afresh(h, x.at)
        else: h.bodies(x, max(h.squad_bodies(x), size + max(lost - h.wave_deaths.get(x.at, 0), 0)), carried=True)
        for m in h.named_members(x):
            o = h.holders.get(m.at)
            if o: o.placed = None; push_actor(h, o)
            else: h.set("actor", m, dict(placed=True, carried=True))
    b.drop_since = h.now; b.drops = b.drops[-8:]; b.drop_id += 1; return push_actor(h, b)
class Builder:
    """__cs / a command_script function: a flight or a walk as a list of steps. A step = (kind, end, ..), end 0 its own | 1 at once | seconds."""
    __slots__ = ("h", "atoms", "path")
    def __init__(s, h, atoms=()): s.h, s.atoms, s.path = h, list(atoms), "__cs"
    def call(s, m, a):
        a = list(a) + [None] * (5 - len(a)); p = row_of(a[0], POINTS, ACTION); n = lambda i: num(a[i]); nm = lambda i: text_hash(show(a[i]))
        if m == "clear": s.atoms = []
        elif m in ("snap_to", "move_to", "face"): s.add((0 if m == "snap_to" else 3 if m == "move_to" else 8, 0, p.key, n(1), truthy(a[2]) if m == "move_to" else False)) if p else None
        elif m == "sleep": s.add((2, max(n(0), 1e-3), n(0)))
        elif m == "set_flag": s.add((5, 0, n(0), n(1)))
        elif m == "set_channel_scalar": s.add((7, 0, nm(0), n(1)))
        elif m == "scripted_sequence": s.add((1, 0, nm(0)))
        elif m == "ability": s.add((9, 0, nm(0), nm(1), None, -1, 0))
        elif m == "point_targeted_ability": q = row_of(a[2], POINTS, ACTION); s.add((9, 0, nm(0), nm(1), q.key if q else None, n(4) if a[4] is not None else -1, n(3)))
        elif m == "terminate_delay" and s.atoms: x = s.atoms[-1]; s.atoms[-1] = (x[0], max(n(0), 1e-3)) + x[2:]
        elif m == "terminate_immediate" and s.atoms: x = s.atoms[-1]; s.atoms[-1] = (x[0], 1) + x[2:]
        return True
    def add(s, x):
        if len(s.atoms) < 32: s.atoms.append(x)
@v("execute")
def execute(h, b, x=None, *_):
    if b.kind != ACTOR: return True
    if type(x) is list:      # a command_script function's list of (word, arguments)
        c = Builder(h)
        for m, a in x: c.call(m, a)
        x = c
    b.cookie += 1; b.since = h.now; b.watch_pc, b.rearms = None, 0; b.script = dict(atoms=tuple(x.atoms) if type(x) is Builder else (), cookie=b.cookie, pc=0); alive_(h, b); return push_actor(h, b)
@v("abort_command_script")
def abort(h, b, *_): return execute(h, b, Builder(h))
def rearm(h, b, dt):
    """A flight the client took but never begins is handed over again (6 s without a sign, ten times at most)."""
    x = h.recs.get(b.row.at) if b.row else None; s = x.script if x else None; pc = (s[1] or 0) if s else 0
    if not s or s[0] != b.script["cookie"]: b.watch_pc = None; return h.now - b.since < 60
    if pc != b.script["pc"] or pc >= len(b.script["atoms"]): b.watch_pc = None; return pc < len(b.script["atoms"])
    w = b.watch_pc
    if not w or w[:2] != [s[2], pc]: b.watch_pc = [s[2], pc, 0]; return True
    w[2] += dt
    if w[2] < 6 or b.rearms >= 10: return True
    b.rearms += 1; b.cookie += 1; b.since = h.now; b.watch_pc = None; b.script = dict(atoms=b.script["atoms"], cookie=b.cookie, pc=pc); push_actor(h, b); return True
@v("get_command_script_state")
def cs_state(h, b, *_):
    on = False
    if b.kind == ACTOR and b.script:
        x = h.recs.get(b.row.at); s = x.script if x else None; n = len(b.script["atoms"]); on = (s[1] or 0) < n if s and s[0] == b.script["cookie"] else n > 0 and h.now - b.since < 30
    return h.registry.get("e_command_script_state", ("", "e_command_script_state"))[1] + (".executing" if on else ".not_executing")
@v("bind_combatant")
def bind_combatant(h, b, x=None, *_):
    r, t = row_of(b, HEALTH), row_of(x)
    if r and t: b.health_inc += 1; h.set("health", r, dict(who=t.key, incarnation=b.health_inc))
    return True
def health(h, b): r = row_of(b, HEALTH); x = h.recs.get(r.at) if r else None; return x.health if x else None
VERB["is_ready"] = lambda h, b, *_: bool((q := health(h, b)) and q[0] >= 0)
VERB["get_health_fraction"] = lambda h, b, *_: q[0] / q[1] if (q := health(h, b)) and q[0] >= 0 and q[1] > 0 else 1
# ---- objects
def ob(h, b):
    k = b.row.key if b.row else b.path; o = h.objs.get(k)
    if o is None: o = h.objs[k] = Obj()
    return o
def object_state(o):
    st = dict(present=o.present, incarnation=o.inc, spot=o.spot)
    if o.held: return st
    if o.rev: st["device"] = (o.pos, o.rev)
    if o.cap: st["capture"] = dict(filter=o.cap_filter, icon=o.cap_icon, locked=o.cap_locked, lock=o.cap_lock, reset=o.cap_reset)
    if o.fac is not None: st["faction"] = (o.fac, o.fac_stamp)
    if o.use_filter: st["use"] = dict(on=o.use_not, filter=o.use_filter, stamp=o.use_stamp, used=o.use_value)
    elif o.on or o.off: st["use"] = dict(on=o.on, filter=None, stamp=o.use_stamp, used=o.use_value)
    if o.timer: st["timer"] = o.timer
    return st
def push_object(h, b):
    r = row_of(b, OBJECT)
    if r: h.set("object", r, object_state(ob(h, b)))
    elif b.row and b.row.k == DOOR and ob(h, b).rev: out(h, "channel", item=b.row.key, channel=2, target=ob(h, b).pos, revision=ob(h, b).rev)
    return True
def free_spot(h, b, o):
    """At which of its places an object is to stand. Several may have the same list (both amplifiers of The Warmind, the barrels of a room): no two of them at one place, and not where it stood the last time, as long as another is free.
    Until 1.24 each console chose by itself (recorded on 16 June 2026: two amplifiers made in one message, places 1 and 0; Ad Astra, lovingly, Jim); this build has a number for it in the record (+4), so the server chooses. Until 1 Jan 2027 all stood at the first. D1_SCRIPT_OLD=spots: as before."""
    p = b.row.places if b.row and b.row.k == OBJECT else ()
    if len(p) < 2 or "spots" in os.environ.get("D1_SCRIPT_OLD", "").split(","): return 0
    taken = {x.spot for k, x in h.objs.items() if x is not o and x.present and (r := h.facts.rows.get(k)) and r.g == b.row.g and r.places == p}
    l = [i for i in range(len(p)) if i not in taken] or list(range(len(p))); return random.choice([i for i in l if not o.inc or i != o.spot] or l)
@v("create", "create_anew")
def create(h, b, *_):
    if b.kind != OBJECT: return True
    o = ob(h, b); o.spot = free_spot(h, b, o); o.inc += 1; o.present = o.held = True; b.killed = False; alive_(h, b); return push_object(h, b)
@v("delete_object")
def delete_object(h, b, *_):
    if b.kind == OBJECT: o = ob(h, b); o.inc += 1; o.present = False; push_object(h, b)
    return True
@v("set_device_position")
def set_device(h, b, x=0, *_):
    o = ob(h, b); o.pos = num(x)
    if b.row: o.rev += 1; push_object(h, b)
    return True
VERB["get_device_position"] = lambda h, b, *_: ob(h, b).pos
@v("is_alive")
def is_alive(h, b, *_):
    if b.kind == ACTOR: return alive_count(h, b) > 0
    if b.kind != OBJECT: return False
    x = h.recs.get(b.row.at); return x.there if x and x.there is not None else ob(h, b).present and not b.killed
@v("set_object_timer")
def set_object_timer(h, b, top=0, base=0, dur=0, rate=1, *_):
    if b.kind == OBJECT: o = ob(h, b); o.timer = dict(active=True, core=dict(max=num(top), base=num(base), duration=num(dur), rate=num(rate, 1), epoch=((o.timer or {}).get("core") or {}).get("epoch", 0) + 1)); push_object(h, b)
    return True
def use_filter(neg):
    def f(h, b, x=None, *_):
        r = row_of(x, FILTER)
        if r: o = ob(h, b); o.on = o.off = False; o.use_not, o.use_filter = neg, r.key; push_object(h, b)
        return True
    return f
VERB["set_enabled_player_filter"], VERB["set_disabled_player_filter"] = use_filter(False), use_filter(True)
@v("enable_all_players")
def enable_all(h, b, *_):
    if b.kind == OBJECT: o = ob(h, b); o.on, o.off, o.use_not, o.use_filter = True, False, False, None; push_object(h, b)
    return True
def used(h, b):
    if b.used: return True
    r = row_of(b, OBJECT); x = h.recs.get(r.at) if r else None
    if not x or not x.use or not x.use[0] or x.use[1] < ob(h, b).use_stamp: return False
    b.used = True; return True
def clear_use(h, b):
    b.used = False; o = ob(h, b)
    if not (o.on or o.off or o.use_filter): return True
    o.use_stamp += 1; o.use_value = False
    if o.on: o.off, o.on = True, False
    return push_object(h, b)
# control points
def cap_sense(h, b): r = row_of(b, OBJECT); x = h.recs.get(r.at) if r else None; c = x.cap if x else None; return c if c and c["reset"] >= ob(h, b).cap_reset else None
def capture(field, val):
    def f(h, b, x=None, *_): o = ob(h, b); o.cap = True; setattr(o, field, val(o, x)); o.cap_lock += field == "cap_locked"; push_object(h, b); return True
    return f
VERB["lock"], VERB["unlock"], VERB["set_icon_index"] = capture("cap_locked", lambda o, x: True), capture("cap_locked", lambda o, x: False), capture("cap_icon", lambda o, x: num(x))
VERB["get_capture_progress"] = lambda h, b, *_: (c["tenths"] or 0) / 10 if (c := cap_sense(h, b)) else b.capture or 0
VERB["is_captured"] = lambda h, b, *_: bool((c := cap_sense(h, b)) and c["owner"] not in (-1, 255)) or VERB["get_capture_progress"](h, b) >= 1
VERB["get_owner_team_index"] = lambda h, b, *_: c["owner"] - 16 if (c := cap_sense(h, b)) and 16 <= c["owner"] <= 23 else -1
@v("set_faction")
def set_faction(h, b, f=0, *_): o = ob(h, b); o.fac, o.fac_at = num(f), h.now; o.fac_stamp += 1; return push_object(h, b)
VERB["set_team_index"] = lambda h, b, t=0, *_: set_faction(h, b, 16 + num(t))
@v("get_team_index")
def team_index(h, b, *_):
    if b.kind != OBJECT: return -1
    x = h.recs.get(b.row.at); o = ob(h, b); f = x.fac if x and x.fac is not None else o.fac if o.fac is not None and h.now > o.fac_at else -1; return f - 16 if 16 <= f <= 23 else -1
@v("import_identifier")
def import_identifier(h, b, *_): return f"0x{b.row.ident:08X}" if b.row and b.row.ident not in (None, EMPTY) else None
# filters
@v("set_filter", "clear_filter")
def set_filter(h, b, x=None, *_):
    r, f = row_of(b), row_of(x, FILTER)
    if not r or x is not None and not f: return True
    f = f.key if f else None
    if r.k in (SAFEZONE, MONITOR, HOPON): h.set({SAFEZONE: "safezone", MONITOR: "monitor", HOPON: "hopon"}[r.k], r, dict(filter=f))
    elif r.k == OBJECT: o = ob(h, b); o.cap, o.cap_filter = True, f; push_object(h, b)
    return True
def push_filter(h, b):
    r = row_of(b, FILTER)
    if r: h.set("filter", r, dict(preds=[dict(p) for p in b.preds]))
    return True
def filter_row(h, b, x, off):
    r = row_of(x)
    if r and b.kind == FILTER: b.preds.append(dict(t="squad" if r.k == SQUAD else "slot", item=r.key, off=off)); push_filter(h, b)
    return True
VERB["add"] = lambda h, b, x=None, *_: filter_row(h, b, x, False)
def add_pred(t, val):
    def f(h, b, x=None, *_):
        y = val(x)
        if y is not None and b.kind == FILTER: b.preds.append(dict(t=t, v=y)); push_filter(h, b)
        return True
    return f
def handle_name(x): return (x.handle or (x.row.name if x.row else x.path.rsplit(".", 1)[-1])) if type(x) is Bound else x if isinstance(x, str) else None
VERB["add_players_with_activity_flag"] = add_pred("flag", lambda x: text_hash(n) if (n := handle_name(x)) else None)
VERB["add_players_on_team"], VERB["add_combatant_type"] = add_pred("team", num), add_pred("kind", lambda x: lang.fnv(n) if (n := handle_name(x)) else None)
VERB["test_any_inside"] = lambda h, b, *_: h.player_count(b) > 0
VERB["any_objects_are_inside"] = lambda h, b, *_: b.kind == SAFEZONE and bool((x := h.recs.get(b.row.at)) and x.inside)
def flag_of(b): return text_hash(b.handle) if not b.row and b.handle else None
def set_flag(h, b, on):
    f = flag_of(b); str(b.handle)[:2].lower() == "0x" and h.tags.add(f)      # a flag bound to a number is the game's own tag: players carry it in their record
    if (f in h.flags) != on: (h.flags.add if on else h.flags.discard)(f); h.out.append(("flag", f, on))
    return True
# loot, passengers
@rv(LOOT, "enable", "disable", "reset", "get_count")
def _(h, b, *a): return NO
def loot(on):
    def f(h, b, *_):
        if on is None: b.loot_n = 0; b.loot_epoch += 1
        else: b.loot_on = on
        h.set("loot", b.row, dict(enabled=b.loot_on, epoch=b.loot_epoch)); return True
    return f
ROW[LOOT, "enable"], ROW[LOOT, "disable"], ROW[LOOT, "reset"], ROW[LOOT, "get_count"] = loot(True), loot(False), loot(None), lambda h, b, *_: loot_count(h, b)
def picked(h, row=None):
    """Something of the mission was picked up: which, no message says, so everything on offer counts one (a row: only that one)."""
    for b in list(h.objects):
        if b.kind == LOOT and b.loot_on and (row is None or b.row is row): b.loot_n += 1
def loot_count(h, b):
    q = h.loot_dead.get(text_hash(b.handle) if b.handle else b.row.ident)      # no pickup is told for this one: it counts once its owner is dead (Project Tiger, loot_stand_ins.json)
    if q and not b.loot_n and b.loot_on and any(r.name.rsplit(".", 1)[-1] == q and h.squad_bodies(r) and (h.deaths(r.at) or 0) >= h.squad_bodies(r) for r in h.facts.rows.values() if r.k == SQUAD): b.loot_n = 1
    return b.loot_n
@rv(PASSENGER, "seat")
def seat(h, b, x=None, *_):
    r = row_of(x, ACTOR)
    if r: h.set("passenger", b.row, dict(passenger=r.key, state=1))
    return True
@rv(PASSENGER, "release")
def release(h, b, *_): h.set("passenger", b.row, dict(passenger=None, state=2)); return True
# ---- sequences, films, timers, the activity's lifetime
def sq_(h, b):
    if b.kind != SEQUENCE: return b.seq
    q = h.seqs.get(b.row.at)
    if q is None: q = h.seqs[b.row.at] = Seq()
    return q
def push_seq(h, b):
    if b.kind == SEQUENCE: q = sq_(h, b); h.set("sequence", b.row, dict(pairs=list(q.pairs) or None, playing=q.playing, target=q.target))
    return True
@v("start")
def start(h, b, x=None, *_):
    if b.kind == CINEMATIC:
        b.film_done = False; h.set("film", b.row, dict(playing=h.now)); d = b.row.name.find("."); n = b.row.name[:d] if d > 0 else None
        if n and any(r.k == PHASE and r.name == n for r in h.facts.groups[b.row.g].rows) and not h.phase_flags.get(lang.fnv(n)):
            l = h.library("", "get_lifetime_sensor")
            if type(l) is Bound and l.life["state"] != 3 and l.life["state"] < 5: h.film = (b.row.at, l.life["state"]); l.life["state"] = 3; push_life(h, l)
        return True
    if b.kind != SEQUENCE: return timer_run(h, b, True)
    if b.row.blueprint is False: return True
    q = sq_(h, b); t = row_of(x); q.target = t.key if t else q.target; q.at, q.stopped, q.playing = h.now, False, (q.next, h.now); q.next = (q.next + 1) % 255; return push_seq(h, b)
@v("stop")
def stop(h, b, *_):
    if b.kind != SEQUENCE: return timer_run(h, b, False)
    q = sq_(h, b); q.stopped, q.playing = True, None; return push_seq(h, b)
@v("set_state")
def set_state(h, b, n=None, x=None, *_):
    n = name_of(n)
    if n is None or b.kind != SEQUENCE: return True
    q = sq_(h, b); x = name_of(x) or 0; i = next((i for i, p in enumerate(q.pairs) if p[0] == n), None)
    if i is not None: q.pairs[i] = (n, x)
    else: q.pairs = (q.pairs + [(n, x)])[-2:]
    return push_seq(h, b)
@v("set_switch_mask")
def switch_mask(h, b, n=None, *_):
    n = name_of(n)
    if n is not None and b.kind == SEQUENCE: sq_(h, b).pairs = [(n, EMPTY)]; push_seq(h, b)
    return True
@v("is_done")
def is_done(h, b, *_):
    if b.kind == CINEMATIC: return b.film_done
    if b.kind != SEQUENCE: return b.row is None
    q, r = sq_(h, b), b.row
    if r.blueprint is False: return True
    if q.at is None: return False
    if q.stopped: return True
    if not r.seconds: return r.seconds is None      # 0 with something behind it = music that waits for stop()
    return h.now >= q.at + r.seconds - EPS
def tm(b):
    if b.timer is None: b.timer = dict(bar=False, len=0, rate=1, left=0, run=False, begun=False)
    return b.timer
def timer_set(h, b, sec, run):
    t = tm(b); t["len"] = num(sec, t["len"]); t.update(left=t["len"], rate=1, run=run, begun=run); return push_timer(h, b)
def timer_run(h, b, on): t = tm(b); t["run"] = on; t["begun"] |= on; return push_timer(h, b)
def push_timer(h, b):
    t = tm(b); alive_(h, b)
    if b.kind == OBJECT: ob(h, b).timer = dict(active=t["begun"], running=(t["rate"], t["left"], h.now) if t["run"] else None); push_object(h, b)
    elif b.kind == TIMER: h.set("timer", b.row, dict(running=dict(bar=t["bar"], rate=t["rate"], seconds=t["left"], at=h.now) if t["run"] else None))
    return True
def tset(k, val):
    def f(h, b, x=None, *_): tm(b)[k] = val(x); return push_timer(h, b)
    return f
VERB["set_rate_multiplier"], VERB["show_progress_bar"], VERB["hide_progress_bar"] = tset("rate", lambda x: num(x, 1)), tset("bar", lambda x: True), tset("bar", lambda x: False)
VERB["get_remaining_time_in_seconds"] = VERB["timer_get_current"] = lambda h, b, *_: tm(b)["left"]
VERB["is_expired"] = lambda h, b, *_: tm(b)["left"] <= 0
@v("timer_activate")
def count_load(h, b, x=0, *_): x = num(x); tm(b).update(len=x, left=x, rate=1, run=False, begun=False); return push_goal(h, b)
def count_run(on):
    def f(h, b, *_): t = tm(b); t["run"] = on; t["begun"] |= on; alive_(h, b); return push_goal(h, b)
    return f
VERB["timer_start"], VERB["timer_pause"] = count_run(True), count_run(False)
@v("timer_clear")
def count_clear(h, b, *_): b.timer = None; return push_goal(h, b)
VERB["timer_is_complete"] = lambda h, b, *_: bool(b.timer and b.timer["begun"] and b.timer["left"] <= 0)
def push_life(h, b):
    if b.kind == LIFETIME: h.set("lifetime", b.row, dict(state=b.life["state"], join=b.life["join"], time=b.life["time"]))
    return True
LIFE = {"active": 2, "countdown": 1, "pregame": 0}
@rv(LIFETIME, "set_state")
def life_state(h, b, x=None, *_):
    if isinstance(x, (int, float)) and not isinstance(x, bool):
        if not 0 <= x <= 255: return False
    else: x = LIFE.get(x.rsplit(".", 1)[-1]) if isinstance(x, str) else None
    if x is not None: b.life["state"] = x; push_life(h, b)
    return True
@rv(LIFETIME, "allow_join_in_progress")
def life_join(h, b, x=None, *_): b.life["join"] = truthy(x); return push_life(h, b)
@rv(LIFETIME, "set_time_of_day")
def life_time(h, b, x=None, *_):
    if isinstance(x, (int, float)): b.life["time"] = x; push_life(h, b)
    return True
@rv(LIFETIME, "end_game")
def end_game(h, b, hold=None, after=None, *_):
    sec = hold if num(hold) > 0 else 0; b.life.update(state=5, join=False, end=h.now + (after if num(after) > 0 else sec)); alive_(h, b); r = b.watched or h.facts.scope.named("lifetime_timer")
    if r and r.k == TIMER: h.set("timer", r, dict(running=dict(bar=False, rate=1, seconds=sec, at=h.now)))
    return push_life(h, b)
ROW[LIFETIME, "get_phase_wipes"] = lambda h, b, *_: h.wipes_now()
@rv(LIFETIME, "set_darkness")
def set_darkness(h, b, x=None, *_):
    p = h.phase()
    if num(x, -1) < 0 or not p or not p.cls.decl.hard_wipe: return False
    if h.raid.dark_at != h.index: h.raid.dark_at, h.raid.dark = h.index, True; h.out.append(("raid", "darkness", dict(bubble=int(x))))
    return True
@rv(LIFETIME, "clear_darkness")
def clear_darkness(h, b, *_):
    if h.raid.dark: h.raid.dark = False; h.out.append(("raid", "darkness", dict(bubble=None)))
    return True
def complete(h):
    if not hold_complete(h): h.out.append(("complete",)); h.note("set_activity_complete()")
# ---- objectives: the players' (goal) and the squads'
def push_goal(h, b):
    r = row_of(b, GOAL)
    if not r: return True
    g, t = b.goal, b.timer; h.set("goal", r, dict(stage=g["stage"], tier=g["tier"], progress=g["progress"], item=g["item"], area=g["area"], markers=list(g["markers"]), nav=g["nav"], timer=(h.now, t["len"], t["left"], t["run"]) if t and t["len"] > 0 else None)); return True
def goal(**kw):
    def f(h, b, *_):
        if b.kind == GOAL: b.goal.update(kw); push_goal(h, b)
        return True
    return f
for n_, s_ in (("set_incoming", 1), ("set_active", 2), ("set_complete", 3), ("set_failed", 4)): VERB[n_] = goal(stage=s_)
VERB["nav_point_clear"], VERB["area_clear"], VERB["progress_clear"], VERB["nav_point_clear_all"] = goal(nav=None), goal(area=None), goal(progress=None, item=None), lambda h, b, *_: True
VERB["set_public_event_tier"] = lambda h, b, x=0, *_: goal(tier=num(x))(h, b)
VERB["progress_activate"] = lambda h, b, lo=0, hi=0, *_: goal(progress=(num(lo), num(hi)))(h, b)
VERB["progress_update"] = lambda h, b, x=0, *_: goal(progress=(num(x), b.goal["progress"][1] if b.goal["progress"] else 0))(h, b)
VERB["progress_is_complete"] = lambda h, b, *_: bool(b.kind == GOAL and b.goal["progress"] and b.goal["progress"][0] >= b.goal["progress"][1])
VERB["progress_get_current"] = lambda h, b, *_: b.goal["progress"][0] if b.goal["progress"] else 0
VERB["progress_bind"] = lambda h, b, x=None, *_: goal(item=r.key)(h, b) if (r := row_of(x, SQUAD, ACTOR, OBJECT)) else True
def nav(h, b, x, other=None):
    r = row_of(x)
    if r and r.k == NAV: p = dict(item=r.key, at=r.place)
    else:
        r = row_of(other) if other is not None else r; at = r and (r.spawns[0] if r.k == SQUAD and r.spawns else (r.places[h.objs[r.key].spot] if r.places and r.key in h.objs else r.place) if r.k == OBJECT else None)
        if not at: h.unresolved[f"{b.path}.nav_point_activate({show(x)})"] = "no place known"; return True
        p = dict(item=None, at=at)
    return goal(nav=p)(h, b)
VERB["nav_point_activate"] = lambda h, b, x=None, *_: nav(h, b, x)
VERB["nav_point_activate_with_fallback"] = lambda h, b, o=None, x=None, *_: nav(h, b, x, o)
VERB["area_activate"] = lambda h, b, x=None, *_: goal(area=r.key)(h, b) if (r := row_of(x, VOLUME)) else True
@v("object_marker_activate")
def marker(h, b, x=None, *_):
    r = row_of(x, OBJECT)
    if r and r.key not in b.goal["markers"]: b.goal["markers"].append(r.key)
    return push_goal(h, b)
@v("object_marker_clear")
def marker_off(h, b, x=None, *_):
    r = row_of(x, OBJECT); b.goal["markers"] = [m for m in b.goal["markers"] if r and m != r.key]; return push_goal(h, b)
VERB["get_engaged_player_count"] = lambda h, b, *_: int(any(engaged(h, o) for o in h.engage.get(b.path, ())))
def slot(x):
    def f(h, b, *_):
        r = row_of(b, OBJECTIVE)
        if r: b.slot = x; h.set("objective", r, dict(slots=[x], unk1=None))
        return True
    return f
VERB["objective_begin"] = VERB["objective_begin_immediate"] = slot(1); VERB["objective_end"] = VERB["objective_end_silent"] = slot(0)
@v("add_squad")
def add_squad(h, b, q=None, *_):
    if b.kind == OBJECTIVE and type(q) is Bound:
        if h.options.get("add_squad_binds", True): set_objective(h, q, b)
        if q.row: slot(1)(h, b)
    return True
# ---- listeners and triggers
def watch(b):
    if b.watch is None: b.watch = dict(n=0, off=False, name=None, who=None, bubble=None, dead=None, object=None, squads=None, base=0, f=None, me=None)
    return b.watch
def handler(h, b, name, meta):
    w = b.watch
    if w and w["f"]: h.run_handler(w["f"], w["me"], name, meta)
def ask29(h, b): q = h.asked29.get(b.row.at); h.asked29[b.row.at] = (q[0] if q and h.now - q[1] <= 2 else h.now, h.now)      # host.used_up
@v("is_triggered")
def is_triggered(h, b, *_):
    if b.kind == TRIGGER:
        x = h.recs.get(b.row.at); on = bool(x and x.fired is not None)
        if not on and b.row.key not in h.armed: h.armed.add(b.row.key); h.out.append(("set", "trigger", b.row.key, dict(at=h.now, enabled=True), True))      # asked for and never switched on by any script: the packages' own ones do not wait for a word, ours get it
        if on: x.read = True
        else: ask29(h, b)
        return on
    return h.stands_in(b.row) if b.kind == LOCATION else False
def arm(h, b, *_):
    r = row_of(b, TRIGGER)
    if not r: return True
    h.armed.add(r.key); h.set("trigger", r, dict(at=h.now, enabled=True)); x = h.recs.get(r.at)
    if x and x.fired is not None and x.read and (h.now - x.fired > 10 or b.row.at in h.shut): x.fired = None      # a crossing nobody has read yet stays; one that was read goes at once when the script had put the trigger off (the Warpriest's plates: the first one stepped on counted as the next one, too)
    h.shut.discard(r.at)
    if r.at in h.raid.witness: h.raid.witness[r.at][0].clear()
    if b.watch: b.watch["off"] = False
    return True
VERB["enable"] = VERB["reset_trigger_in_bubble"] = arm
@v("disable")
def disarm(h, b, *_):
    if b.kind == TRIGGER:
        if b.watch: b.watch["off"] = True
        h.armed.add(b.row.key); h.shut.add(b.row.at); h.set("trigger", b.row, dict(at=h.now, enabled=False))
    return True
def listen(*keys):
    def f(h, b, *a):
        w = watch(b)
        for k, x in zip(keys, a + (None,) * len(keys)): w[k] = name_of(x)
        return True
    return f
VERB["bind_hash"], VERB["bind_incident_name_hash"], VERB["bind_object_identifier"] = listen("name", "who"), listen("name"), listen("object")
VERB["bind_audience_hash"] = VERB["bind_audience"] = listen("who"); VERB["bind_bubble_name_hash"] = VERB["bind_bubble_name"] = listen("bubble"); VERB["bind_dead_combatant_name_hash"] = VERB["bind_dead_combatant_name"] = listen("dead")
@v("bind_squad", "bind_squad_identifier")
def bind_squad(h, b, x=None, *_):
    w = watch(b); l = [r.at for r in h.squads_of(x)] if type(x) is Bound else []
    if not l and isinstance(x, str):
        i = text_hash(x); l = [r.at for r in h.facts.rows.values() if r.k == SQUAD and r.ident == i]
        if not l: r = h.by_name(x); l = [q.at for q in h.squads_of(r)] if r else []
    w["squads"] = l or None; w["base"] = h.scope_deaths(l) if l else 0; return True
@v("set_handler")
def set_handler(h, b, f=None, *_):
    w = watch(b)
    if type(f) is Bound and f.path.endswith(".d_handle_engagement_incident"): h.engage.setdefault(f.path[:-29], []).append(b); return True
    w["f"], w["me"] = f if isinstance(f, FN) else None, h.now_thread.inst if h.now_thread else h.owner; return True
def engaged(h, b):
    if not b.watch or b.watch["off"]: return False
    return is_triggered(h, b) if b.kind == TRIGGER else count(h, b) > 0
@v("get_count")
def count(h, b, *_):
    w = b.watch
    if w: return max(min(h.scope_deaths(w["squads"]), h.kill_incidents if h.kill_incidents else 1e9) - w["base"], 0) if w["squads"] else w["n"]
    if b.kind == OBJECTIVE: x = h.recs.get(b.row.at); return (x.counts or {}).get(0, 0) if x else 0
    return h.player_count(b)
AUD = {lang.fnv(n): g for g, l in dict(all=["all_players"], killer=["killing_object_player", "killing_player", "participant_player"], kteam=["killing_object_fireteam", "killing_fireteam", "killing_object_faction", "killing_faction", "participant_fireteam", "participant_faction"], dead=["dead_object_player", "dead_player"], dteam=["dead_object_fireteam", "dead_fireteam", "dead_object_faction", "dead_faction"]).items() for n in l}
def audience(h, who, k):
    g = AUD.get(who); one = k["killer"] if g in ("killer", "kteam") else k["victim"]
    return h.joined() if g == "all" else [] if g is None or one is None else [one] if g in ("killer", "dead") else h.joined()
KILLS = {lang.fnv(n) for n in ("any_kill", "kill", "suicide", "betrayal", "buffed_kill", "flanked_kill")}
def names_of(r): return [x for x in (r.ident, r.hash) if x not in (None, EMPTY)]
def own_names(h, b): r = h.by_name(b.handle); return [text_hash(b.handle)] + (names_of(r) if r else [])
def any_kill(h, k):
    set_ = lambda x: x is not None and x != EMPTY
    for b in list(h.objects):
        w = b.watch
        if w and not w["squads"] and not w["off"] and b.bind is None and b.kind != TRIGGER:
            own = None if b.row or not b.handle else own_names(h, b)
            if (not set_(w["name"]) or w["name"] in KILLS) and (not set_(w["bubble"]) or w["bubble"] == k["bubble"]) and (not set_(w["dead"]) or w["dead"] == k["what"]) and (w["object"] in k["names"] if set_(w["object"]) else own is None or any(x in k["names"] for x in own)) and (w["who"] in (None, lang.fnv("all_players")) or audience(h, w["who"], k)): w["n"] += 1; handler(h, b, w["name"] or lang.fnv("kill"), Meta(h.joined(), k))
        if k["names"] and b.kind == OBJECT and not b.killed and any(x in k["names"] for x in names_of(b.row)): b.killed = True
    if k["what"] is not None:
        for p, x in h.raid.bosses.items():
            if x["on"] and x["seen"] is None and (h.raid.boss_binds.get(p) or [0] * 4)[3] == k["what"]: x["seen"] = h.now
def interaction(h, names):
    """Somebody used something that carries one of these names."""
    for b in list(h.objects):
        if b.kind == OBJECT: b.used = b.used or any(x in names for x in names_of(b.row))
        elif not b.row and b.handle and b.type != "activity_flag" and any(x in names for x in own_names(h, b)): watch(b)["n"] += 1
def dispatch(h, name, meta, seat=None, at=None):
    for b in list(h.objects):
        w = b.watch
        if w and not w["off"] and w["name"] == name: w["n"] += 1; b.who, b.why = seat, at; handler(h, b, name, meta)
def incident_number(h, n, seat, at, kill):
    l = [b for b in h.objects if b.bind and b.bind[0] == "incident" and b.bind[1] == n]
    if not l: return
    h.raid.arrivals += 1
    for b in l:
        w = watch(b)
        if not w["off"]: w["n"] += 1; b.who, b.why = seat, at if at is not None else str(h.raid.arrivals); handler(h, b, n, Meta([seat] if seat is not None else [], kill))
# who took part (a handler walks through the players)
@v("begin")
def begin(h, b, it=None, who=None, meta=None, *_):
    who = name_of(who); l = h.joined() if type(meta) is not Meta else meta.players if not meta.kill else h.joined() if who is None else audience(h, who, meta.kill); b.iter = [0, list(l)]; return True
VERB["is_valid"] = lambda h, b, *_: bool(b.iter and b.iter[0] < len(b.iter[1]))
@v("next")
def next_(h, b, *_):
    if b.iter: b.iter[0] += 1
    return True
VERB["get_character_id"] = lambda h, b, *_: b.iter[1][b.iter[0]] if VERB["is_valid"](h, b) else None
VERB["get_sensor"] = lambda h, b, *_: h.player(b.iter[1][b.iter[0]]) if VERB["is_valid"](h, b) else h.player(None)
# ---- verbs whose meaning hangs on the record
@v("import_only_bind")
def bind(h, b, x=None, *_):
    if isinstance(x, str):
        b.handle = x
        if b.kind == OBJECT:
            r = h.by_name(x)
            if r and r.k == OBJECT and r is not b.row and b.row.ident != text_hash(x):
                old = b.row
                for o in h.objects:
                    if o.row is old: o.row = r
    elif type(x) is Bound:
        if b.row is None: b.row = x.row
        else: b.watched = x.row
    return True
@v("import_only_bind_object")
def bind_object(h, b, x=None, *_):
    if isinstance(x, str) and b.row is None: b.row = h.by_name(x)
    return True
VERB["import_only_clear_slice_set_assignment"] = lambda h, b, *_: True
@v("append")
def append(h, b, x=None, *_): b.members[b.extra] = Table(x) if type(x) is Table else x; b.extra += 1; return True
@v("is_active")
def is_active(h, b, *_):
    if b.kind == OBJECT: return used(h, b)
    if not b.handle: return b.goal["stage"] == 2 if b.kind == GOAL else b.row is not None
    return flag_of(b) in h.flags or bool(h.options.get("named", {}).get(b.handle))
VERB["is_complete"] = lambda h, b, *_: False
VERB["get_active"] = lambda h, b, *_: b.kind == OBJECT and used(h, b)
def trigger_group(h, b, on): w = b.watched; h.set("triggers", b.row, dict(state=int(on), volume=w.key if w else None)); return True
@v("activate")
def activate(h, b, x=None, *_):
    if b.kind == TRIGGERS: return trigger_group(h, b, True)
    if b.kind == GOAL: return VERB["set_incoming"](h, b)
    return set_flag(h, b, True) if flag_of(b) is not None else timer_set(h, b, x, True)
VERB["deactivate"] = lambda h, b, *_: trigger_group(h, b, False) if b.kind == TRIGGERS else True
@v("reset")
def reset(h, b, x=None, *_):
    if b.kind == OBJECT: o = ob(h, b); o.cap = True; o.cap_reset += 1; b.capture = 0; return push_object(h, b)
    if b.kind == OBJECTIVE: b.slot = 2 if b.slot == 1 else 1; b.gen += 1; h.set("objective", b.row, dict(slots=[b.slot], unk1=b.gen)); return True
    if b.kind == TRIGGER: return arm(h, b)
    if b.watch: b.watch["n"] = 0; b.watch["base"] = h.scope_deaths(b.watch["squads"]) if b.watch["squads"] else 0; return True
    return timer_set(h, b, x, False)
@v("clear")
def clear(h, b, *_):
    if b.kind == GOAL: b.goal.update(stage=0, tier=None, progress=None, item=None, area=None, markers=[]); b.timer = None; return push_goal(h, b)
    if flag_of(b) is not None: return set_flag(h, b, False)
    if b.kind == OBJECT: return clear_use(h, b)
    if b.kind == FILTER: b.preds = [dict(t="none", item=None, off=True)]; return push_filter(h, b)      # emptied on purpose: nobody (sink.k_filter). It went out as everybody, and what was to be taken off Golgoroth by pointing at the empty filter stayed on him
    b.children = []; return True
VERB["insertion_point"] = VERB["display"] = lambda h, b, *_: True
VERB["t30_hack_bind_host"] = lambda h, b, *_: bool(h.joined())
def machine(cue):
    def f(h, b, n=None, *_):
        n = name_of(n)
        if b.kind != MACHINE or n is None: return True
        m = dict(h.machines.get(b.row.key) or dict(cues=[], name=None, gen=0))
        if cue: m["cues"] = (m["cues"] + [n])[-4:]
        else: m["name"], m["gen"] = n, m["gen"] + 1
        h.machines[b.row.key] = m; h.set("machine", b.row, m); return True
    return f
VERB["start_performance"], VERB["cue_performance"] = machine(False), machine(True)
# scores (only what a script keeps itself; rules of the engine's own tables are not known here)
SCORE = lang.fnv("score")
@rv(SCOREBOARD, "add_player_score")
def add_score(h, b, who=None, n=0, team=None, *_):
    if who is None: return True
    for k in [("p", who)] + ([("t", h.seats[who].team)] if truthy(team) and who in h.seats else []): b.score[k] = b.score.get(k, 0) + num(n)
    h.set("scoreboard", b.row, dict(score=dict(b.score), notes=list(b.notes))); return True
def team_scores(b): return sorted(((n, k[1]) for k, n in b.score.items() if k[0] == "t"), reverse=True)
ROW[SCOREBOARD, "get_team_score"] = lambda h, b, t=-1, *_: b.score.get(("t", t), 0); ROW[SCOREBOARD, "is_tied"] = lambda h, b, *_: len(l := team_scores(b)) < 2 or l[0][0] == l[1][0]
ROW[SCOREBOARD, "get_leading_team_score"] = lambda h, b, *_: 0 if ROW[SCOREBOARD, "is_tied"](h, b) else team_scores(b)[0][0]; ROW[SCOREBOARD, "get_leading_team_index"] = lambda h, b, *_: -1 if ROW[SCOREBOARD, "is_tied"](h, b) else team_scores(b)[0][1]
@rv(SCOREBOARD, "activate_notification_for_team", "clear_notifications")
def notes(h, b, n=None, t=None, *_):
    b.notes = (b.notes + [(name_of(n), t)])[-2:] if n is not None else []; h.set("scoreboard", b.row, dict(score=dict(b.score), notes=list(b.notes))); return True
# ---- the community's own handles
class Raid:
    """What the raid set keeps. stage: 0 at work, 1 a checkpoint is being written, 2 wipe asked, 3 clearing, 4 waiting for the release."""
    def __init__(s): s.attempt, s.loaded, s.entry, s.insertion, s.resumed, s.launch, s.stage, s.pending, s.committed, s.told, s.finish, s.finished, s.final, s.ended, s.chests, s.wipe = 0, False, None, None, False, None, 0, None, False, False, None, False, False, False, set(), None; s.cues, s.beats, s.monitors, s.witness, s.arrivals, s.objects, s.devices, s.chan, s.readings, s.counts, s.links, s.squads, s.deaths, s.bosses, s.boss_binds, s.targets, s.revs, s.hops = set(), set(), {}, {}, 0, {}, {}, {}, {}, {}, {}, {}, {}, {}, {}, {}, {}, []; s.zone, s.epoch, s.defeated, s.recheck, s.dark_at, s.dark, s.region, s.on, s.is_raid = None, 0, False, False, None, False, None, {}, None
    def forget(s, gone): s.hops = [x for x in s.hops if x.id not in gone]
def out(h, w, **k): h.out.append(("raid", w, k))
def is_raid(h):
    if h.raid.is_raid is None or h.raid.is_raid[0] != h.ids: h.raid.is_raid = (h.ids, any(b.bind and b.bind[0] == "raid" for b in h.objects))
    return h.raid.is_raid[1]
def raid_bind(h, i): return next((b.bind for b in h.objects if b.type == "raid" and b.bind and b.bind[0] == "raid" and b.owner and b.owner.root() is i), None)
def segment(h): p = h.phase(); b = raid_bind(h, p) if p else None; return b[1] if b else None
def segments(h): return [b[1] for p in h.phases if (b := raid_bind(h, p)) and b[1]]
def label(h): p = h.phase(); return segment(h) or (p.label() if p else "activity")
def late(h): i = h.root_of_writer(); return i is not None and i is not h.phase() and i is not h.root
@ra("raid", "import_only_bind")
def raid_import(h, b, *a):
    i = b.owner.root() if b.owner else None
    if i and i.phase:
        l = [x if isinstance(x, str) else f"0x{int(x):08x}" for x in a if isinstance(x, (str, int, float))]; b.bind = ("raid", l[0] if a and isinstance(a[0], str) else None, l[1] if a and isinstance(a[0], str) and len(l) > 1 else l[0] if l and not isinstance(a[0], str) else None, [int(y) for x in a if type(x) is Table for y in x.items_()])
    elif len(a) == 3: b.bind = ("raid", None, None, a)
    h.raid.is_raid = None; return True
@ra("raid", "checkpoint")
def checkpoint(h, b, kind=None, id=None, *_):
    r, g = h.raid, segment(h)
    if late(h) or not g or not kind or not id: return False
    if r.pending: return r.pending[2:] == (str(kind), str(id))
    if r.stage: return False
    r.pending, r.committed, r.stage = (g, max(r.attempt, 1), str(kind), str(id)), False, 1; out(h, "checkpoint", segment=g, attempt=max(r.attempt, 1), kind=str(kind), id=str(id)); return True
@ra("raid", "finish")
def raid_finish(h, b, *_):
    l = segments(h)
    if late(h) or not l or segment(h) != l[-1] or h.raid.finish: return False
    h.raid.finish = True; out(h, "finish", segment=l[-1]); return True
@ra("raid", "chest")
def chest(h, b, g=None, *_):
    g = str(g) if g is not None else segment(h)
    if late(h) or not g or h.raid.stage >= 2: return False
    if g not in h.raid.chests: h.raid.chests.add(g); out(h, "chest", segment=g)
    return True
@ra("raid", "fail")
def fail(h, b, why=None, *_): return not late(h) and start_wipe(h, str(why or "fail"))
RAID.update({("raid", "is_committed"): lambda h, b, *_: bool(h.raid.pending and h.raid.committed), ("raid", "is_finished"): lambda h, b, *_: h.raid.finished, ("raid", "attempt"): lambda h, b, *_: max(h.raid.attempt, 1), ("raid", "insertion"): lambda h, b, *_: -1 if h.raid.insertion is None else h.raid.insertion, ("raid", "is_resumed"): lambda h, b, *_: h.raid.resumed, ("raid", "launch_row"): lambda h, b, *_: -1 if h.raid.launch is None else h.raid.launch})
@ra("raid", "transition_region")
def transition(h, b, r=None, spawns=None, *_):
    if late(h) or not isinstance(r, (int, float)) or r != int(r) or h.raid.stage >= 2: return False
    out(h, "transition", region=int(r), spawns=name_of(spawns)); return True
def start_wipe(h, why):
    if not h.phase() or not is_raid(h) or h.raid.stage: return False
    h.raid.stage, h.raid.wipe = 2, dict(why=why, at=h.now, wait=[]); out(h, "wipe", why=why, attempt=max(h.raid.attempt, 1)); return True
def hold_complete(h):
    if not is_raid(h) or not segments(h): return False
    return True
def hold_completion(h, p):
    r = h.raid
    if r.stage >= 2: return True
    g = raid_bind(h, p)
    if not g or not g[1]: return False
    if not r.pending:
        if not r.told: r.told = True; h.note(f"{g[1]}: main ended without a checkpoint; the phase does not advance")
        return True
    return not r.committed
def committed(h):
    """The checkpoint a phase asked for is written down: it may end."""
    if h.raid.pending: h.raid.committed = True; h.raid.stage = 0; h.raid.final = segments(h)[-1:] == [h.raid.pending[0]]; finished(h, h.raid.finished)
def finished(h, on=True):
    r = h.raid; r.finished = on
    if r.final and on and not r.ended: r.ended = True; h.out.append(("complete",))
def phase_completed(h, p): 
    if is_raid(h): hops_off(h, lambda o: o.owner and o.owner.root() is p); [h.raid.on.pop(k) for k in ("on_joined", "on_left", "on_respawned") if k in h.raid.on and h.raid.on[k][1] is p]; h.stop([p])
def phase_started(h, p, how):
    r = h.raid; g = raid_bind(h, p); r.attempt = (r.attempt or 1) if not r.loaded else r.attempt + bool(how or g and g[1]); r.loaded = True; r.stage, r.pending, r.committed, r.told, r.wipe, r.defeated, r.recheck = 0, None, False, False, None, False, True
    if is_raid(h): hops_off(h, lambda o: o.owner and o.owner.root().phase); out(h, "phase", index=h.index, segment=g[1] if g else None, attempt=r.attempt, spawns=g[2] if g else None, regions=g[3] if g else [], retry=bool(how))
def raid_tick(h):
    r = h.raid
    if r.recheck and not r.stage: r.recheck = False; check_defeat(h)
    if r.stage == 3:
        r.wipe["wait"] = [at for at in r.wipe["wait"] if (x := h.recs.get(at)) and x.alive]
        if not r.wipe["wait"] or h.now - r.wipe["at"] >= 10: r.stage = 4; out(h, "release", late=bool(r.wipe["wait"]))
def raid_clear(h):
    """The dark is up on every screen: take the attempt down."""
    r, p = h.raid, h.phase()
    if not p or r.stage != 2: return False
    r.wipe.update(at=h.now, wait=[at for at, st in h.squads.items() if (st["bodies"] or 0) > 0]); h.wipe_squads(); r.on = {}; r.bosses = {}; r.stage = 3; return True
def raid_again(h): """Everybody is ready again."""; h.raid.stage = 0; return h.reset()
def check_defeat(h):
    if not is_raid(h) or h.raid.defeated: return
    l = [x for x in h.seats.values() if x.joined and x.loaded]
    if not l or not all(x.spawned and x.bound and x.dead for x in l) or h.raid.zone == h.index: return
    if h.raid.stage == 1: h.raid.recheck = True; return
    h.raid.defeated = True; start_wipe(h, "fireteam_defeated")
def roster_changed(h):
    h.raid.epoch += 1; l = h.joined()
    for m in h.raid.monitors.values(): m["ok"] = False
    for b in h.objects:
        if any(p.get("all") for p in b.preds):
            for p in b.preds:
                if p.get("all"): p["v"] = l
            push_filter(h, b)
def seat_event(h, k, seat):
    f = h.raid.on.get(k)
    if f: h.run_handler(f[0], f[1], h.player(seat))
# -- squads' death counts for raids
def squad_afresh(h, at):
    if is_raid(h): h.raid.squads[at] = dict(on=True, told=False, credit=0, named=set(), wait=True, off=None)
    x = h.recs.get(at)
    if x and x.alive is not None: x.alive = None
    h.raid.deaths.pop(at, None)
    for p, l in h.raid.boss_binds.items():      # a boss that is only read here (its squad is placed, it is never "fielded") begins with this body: what the last one said, half dead or dead, does not count for it (Project Tiger, renew_read_only_bosses)
        y = h.raid.bosses.get(p)
        if any(r and r.at == at for r in l[:2]) and not (y and (y["on"] or y["ready"])):
            if y: y.update(told=False, v=None, vmax=0, s=None, smax=0, seen=None, off=None)
            if l[1] and (z := h.recs.get(l[1].at)): z.health = None
def squad_note(h, at, **k): h.raid.squads.setdefault(at, dict(on=False, told=False, credit=0, named=set(), wait=False, off=None)).update(k, **(dict(away=False) if k.get("on") else {}))
def stale(h, at, n):
    q = h.raid.squads.get(at)
    if not q or not q["on"] or not q["wait"]: return False
    if n > 0: q["wait"] = False; return False
    return True
def named_reading(h, at, spent):
    r = h.facts.at.get(at)
    if not spent or not is_raid(h) or not r or not r.squad: return
    q = h.raid.squads.get(r.squad.at)
    if q and q["on"] and r in h.named_members(r.squad): q["named"].add(at); q["told"] = True
def squad_verb(f):
    def g(h, b, *a):
        r = row_of(b, SQUAD); return f(h, b, r, *a) if r else NO
    return g
def stands_so(h, r, n, c=None):
    """Placed once more with the number it has already: for the game no new order, nobody comes (sink.k_squad), so what is known of it stays. Overlord's guards were counted alive for ever after such a second word, and the door behind them waited its 180 s."""
    o = h.sq(r); return not is_raid(h) and n > 0 and (o["bodies"] or 0) == n and (c is None or o["roster"] == c)
@ra("squad", "place", "respawn")
@squad_verb
def _place(h, b, r, *_):
    if stands_so(h, r, h.roster(r)) and not renews(h, b, r): return NO
    if b.desired == 0 and h.squad_bodies(r) == 0 or renews(h, b, r) or not is_raid(h): squad_afresh(h, r.at); squad_note(h, r.at, on=True, wait=True)
    return NO
@ra("squad", "respawn")
@squad_verb
def _respawn(h, b, r, *_):
    if felled(h, r) or not b.desired and not h.squad_bodies(r) or renews(h, b, r): squad_afresh(h, r.at)
    else: squad_note(h, r.at, on=True, off=None)      # the same life goes on: what is known of it stands (Project Tiger, squad_respawned)
    return NO
@ra("squad", "remove", "kill", "despawn")
@squad_verb
def _remove(h, b, r, *_): squad_note(h, r.at, on=False, wait=False, off=h.now); return NO
def alive_told(h, r): x = h.recs.get(r.at); return x.alive if x else None
RAID["squad", "is_placed"] = squad_verb(lambda h, b, r, *_: bool((q := h.raid.squads.get(r.at)) and q["on"] and not (q.get("away") and not h.squad_bodies(r) and not h.lies(r.at))))
RAID["squad", "is_known"] = squad_verb(lambda h, b, r, *_: bool((q := h.raid.squads.get(r.at)) and q["on"] and (alive_told(h, r) is not None and not q["wait"] or q["told"])))
@ra("squad", "is_empty")
@squad_verb
def is_empty(h, b, r, *_):
    q = h.raid.squads.get(r.at)
    if q and q["on"]: return False
    return not alive_told(h, r) or not q or q["off"] is None or h.now - q["off"] >= 10
@ra("squad", "place_counts")
@squad_verb
def place_counts(h, b, r, *a):
    c = [y for x in a for y in (x.items_() if type(x) is Table else (x,)) if isinstance(y, (int, float))]
    if not c or min(c) < 0: return False
    n = sum(c); stands_so(h, r, n, c) or (squad_afresh(h, r.at), squad_note(h, r.at, on=True, wait=True)); note_place(h, b, n); k = h.counts.pop(r.at, None); ch = dict(placed_at=h.now) if n > (h.sq(r)["bodies"] or 0) else {}; h.squad(r, bodies=n, roster=c, **ch)
    if k: h.counts[r.at] = k
    if n: place_named(h, b, r)
    return True
# -- bosses: a squad's named member with its own health and abilities
def boss(h, b):
    if (p := h.phase()) and h.root_of_writer() is p: h.fights = (h.index, (h.fights[1] if h.fights[0] == h.index else set()) | {b.path})      # the phase's own thread asks for this one: the phase fights it
    return h.raid.bosses.setdefault(b.path, dict(on=False, ready=False, life=0, off=None, v=None, vmax=0, s=None, smax=0, seen=None, told=False, no=False, rev=0))
@ra("boss", "import_only_bind")
def boss_bind(h, b, *a):
    l = [x.row for x in a if type(x) is Bound and x.row]; b.bind = ("boss",); h.raid.boss_binds[b.path] = [l[0] if l else None, l[1] if len(l) > 1 else None, next((x for x in a if isinstance(x, (int, float))), None), next((text_hash(x) for x in a if isinstance(x, str)), None)]; return True
def boss_squad(h, b):
    r = (h.raid.boss_binds.get(b.path) or [None])[0]; l = [o for o in h.objects if o.row is r and o.type == "squad"] if r else []; return next((o for o in l if o.owner is b.owner), l[0] if l else None)
def boss_do(what):
    def f(h, b, *a):
        x = boss(h, b); q = boss_squad(h, b)
        if what in ("prepare", "field"):
            if x["on"]:
                if what == "field" and q and not h.squad_bodies(q.row): h.verb(q, "place", ())
                return True
            if x["ready"] and what == "prepare": return True
            if not x["ready"]: x.update(life=x["life"] + 1, v=None, vmax=0, s=None, smax=0, seen=None, told=False, off=None)
            x["ready"], x["on"] = True, what == "field"; out(h, "boss", path=b.path, do=what, squad=q.row.key if q else None)
            if what == "field" and q: h.verb(q, "place", ())
        elif what == "retire":
            if not (x["on"] or x["ready"]): return True
            x.update(on=False, ready=False, off=h.now); out(h, "boss", path=b.path, do=what, squad=q.row.key if q else None)
            if q: h.verb(q, "remove", ())
        else:
            if not (x["on"] or x["ready"]) or x["no"]: return False
            x["rev"] += 1; out(h, "boss", path=b.path, do=what, squad=q.row.key if q else None, args=[y.row.key if type(y) is Bound and y.row else y for y in a], revision=x["rev"])
        return True
    return f
for n_ in ("prepare", "field", "retire", "ability", "ability_at", "ability_off", "behavior", "signals", "channel"): RAID["boss", n_] = boss_do(n_)
def boss_health(h, b, x):
    """Health and shield as the owner of the area counts them: from the boss's own report, else its actor's."""
    if x["told"]: return x["v"], x["vmax"]
    r = (h.raid.boss_binds.get(b.path) or [None, None])[1]; y = h.recs.get(r.at) if r else None; return y.health if y and y.health else (None, 0)
@ra("boss", "is_dead")
def boss_dead(h, b, *_):
    x = boss(h, b); l = h.raid.boss_binds.get(b.path) or [None] * 4
    if l[0] and h.lies(l[0].at): return True      # dead since before this part of the mission, which began anew
    if l[3] is not None: return x["seen"] is not None and h.now - x["seen"] >= 1
    if x["told"]: return x["v"] == 0
    q = boss_squad(h, b); r = l[0]
    if not r: return False
    y = h.recs.get(r.at)
    if not x["on"] and not is_raid(h): return bool(h.squad_bodies(r) and y and (y.deaths or 0) >= h.squad_bodies(r) and y.alive is not None and y.alive <= 0)      # placed by its squad and never heard of by itself: dead with all of them (Project Tiger, mission_parent_dead; Dust Palace's last one in the Taken version stands in a squad of two)
    return bool(x["on"] and h.squad_bodies(r) and (h.incident_deaths(r.at) or (y.deaths if y else 0) or 0) and (alive_count(h, q) if q else y.alive or 0) <= 0)
RAID["boss", "is_admitted"] = lambda h, b, *_: (x := boss(h, b))["on"] and bool(x["told"] or (r := (h.raid.boss_binds.get(b.path) or [None])[0]) and alive_told(h, r))
@ra("boss", "is_empty")
def boss_empty(h, b, *_):
    x = boss(h, b); r = (h.raid.boss_binds.get(b.path) or [None])[0]
    return not x["on"] and x["off"] is not None and (not r or not alive_told(h, r) or h.now - x["off"] >= 10)
RAID["boss", "vitality"] = lambda h, b, *_: None if (q := boss_health(h, b, boss(h, b)))[0] is None else q[0] / q[1] if q[1] > 0 else 0
RAID["boss", "secondary"] = lambda h, b, *_: None if not (x := boss(h, b))["told"] or x["s"] is None else x["s"] / x["smax"] if x["smax"] > 0 else 0
def seen_boss(h, at, vit=None, sec=None):
    for p, l in h.raid.boss_binds.items():
        if any(r and r.at == at for r in l[:2]):
            x = h.raid.bosses.get(p) or boss(h, type("P", (), dict(path=p))); x["told"] = True
            if vit is not None: x["v"], x["vmax"] = vit, max(x["vmax"], vit)
            if sec is not None: x["s"], x["smax"] = sec, max(x["smax"], sec)
# -- spoken lines, notes
EVENTS = {}
def event_of(n):
    """An event's number in our build. The scripts name it by its number in the PlayStation build 01.29 (Voltage delivered: 100 there, 107 here); from 65536 on it is our own number already (Project Tiger, client_build.rs and its Oracle scripts). tools/raidevents.py makes the table."""
    if not EVENTS:
        try:
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "events-ps4.tsv"), encoding="utf-8") as f: next(f); EVENTS.update(tuple(map(int, l.split("\t"))) for l in f)
        except OSError: EVENTS[0] = 0      # without the table the numbers stay as they are
    return n - 65536 if n >= 65536 else EVENTS.get(n, n)
@ra("cue", "import_only_bind")
def cue_bind(h, b, n=None, *_): b.bind = ("cue", event_of(int(num(n)))); return True
def token(h, b, n): return f"{label(h)}.{b.path.rsplit('.', 1)[-1]}.{max(h.raid.attempt, 1)}.{num(n):g}"
@ra("cue", "play")
def cue_play(h, b, n=0, *_):
    t = token(h, b, n)
    if t in h.raid.cues: return True
    if not b.bind or not b.bind[1]: return False
    h.raid.cues.add(t); out(h, "cue", incident=b.bind[1], token=t); return True
RAID["cue", "is_played"] = lambda h, b, n=0, *_: token(h, b, n) in h.raid.cues
@ra("receipt", "import_only_bind")
def receipt_bind(h, b, *a): b.bind = ("receipt", a[0] if a else "RAID"); return True
@ra("receipt", "beat")
def beat(h, b, n=0, name=None, via=None, *_):
    k = (max(h.raid.attempt, 1), label(h), num(n))
    if k not in h.raid.beats: h.raid.beats.add(k); h.out.append(("beat", label(h), num(n), name, via)); h.note(f"STAGE {label(h)}.{num(n):g} {show(name)} via {show(via)}")
    return True
# -- watching things and people
def om(h, b): return h.raid.counts.get(b.row.at if b.row else b.path) or dict(n=0, rev=0, ok=False, falls=0, rises=0)
RAID.update({("object_monitor", "get_count"): lambda h, b, *_: m["n"] if (m := om(h, b))["ok"] else 0, ("object_monitor", "revision"): lambda h, b, *_: m["rev"] if (m := om(h, b))["ok"] else 0, ("object_monitor", "is_known"): lambda h, b, *_: om(h, b)["ok"], ("object_monitor", "falls"): lambda h, b, *_: om(h, b)["falls"], ("object_monitor", "rises"): lambda h, b, *_: om(h, b)["rises"]})
def seen_object_count(h, at, n, rev=None):
    m = h.raid.counts.setdefault(at, dict(n=0, rev=0, ok=False, falls=0, rises=0))
    if rev is not None and m.get("stale") is not None and rev <= m["stale"]: return      # still answers the filter before this one
    m["stale"] = None
    if m["ok"]: m["falls"] += max(m["n"] - n, 0); m["rises"] += max(n - m["n"], 0)
    m.update(n=n, rev=rev if rev is not None else m["rev"] + 1, ok=True)
def refilter(t, d):
    def f(h, b, *_):
        m = getattr(h.raid, d).get(b.row.at) if b.row else None
        if m: m["ok"] = False; m["stale"] = m.get("rev")
        return NO
    RAID[t, "set_filter"] = RAID[t, "clear_filter"] = f
refilter("object_monitor", "counts"); refilter("player_monitor", "monitors")
def monitor(h, b): return h.raid.monitors.get(b.row.at) if b.row else None
def cohort(h, b):
    st = h.journal.sent.get(("monitor", b.row.key)) if b.row else None; f = st[1]["filter"] if st else None; o = next((o for o in h.objects if o.row and o.row.key == f), None) if f else None
    l = [s for p in o.preds if p["t"] == "players" for s in p["v"]] if o and any(p["t"] == "players" for p in o.preds) else None; return [k for k, x in sorted(h.seats.items()) if x.cohort and (l is None or k in l)]
def inside(h, b, m):
    if m["seats"] is not None: return m["seats"]
    c = cohort(h, b); return [] if m["n"] <= 0 else c if c and m["n"] >= len(c) else None
def players(h, l): return Arr(h.player(x) for x in l)
RAID["player_monitor", "inside"] = lambda h, b, *_: players(h, inside(h, b, m) or [] if (m := monitor(h, b)) and m["ok"] else [])
def all_in(living):
    def f(h, b, *_):
        m = monitor(h, b)
        if not m or not m["ok"]: return False
        c = cohort(h, b); c = [x for x in c if not h.seats[x].dead] if living else c
        if not c or any(h.seats[x].dead for x in c): return False
        l = inside(h, b, m); return all(x in l for x in c) if l is not None else m["n"] >= len(c)
    return f
RAID["player_monitor", "all_inside"], RAID["player_monitor", "all_inside_living"] = all_in(False), all_in(True)
RAID["player_monitor", "is_known"] = lambda h, b, *_: bool((m := monitor(h, b)) and m["ok"]); RAID["player_monitor", "revision"] = lambda h, b, *_: m["rev"] if (m := monitor(h, b)) and m["rev"] is not None else -1
def wit(h, b):
    x = h.raid.witness.get(b.row.at, [[], None]) if b.row else [[], None]
    if b.row and not x[0]: ask29(h, b)
    return x
RAID["player_trigger", "entered"] = lambda h, b, *_: players(h, wit(h, b)[0]); RAID["player_trigger", "last_player"] = lambda h, b, *_: h.player(x) if (x := wit(h, b)[1]) is not None else None
RAID["player_trigger", "all_entered"] = lambda h, b, *_: bool(c := [k for k, x in h.seats.items() if x.cohort]) and all(k in wit(h, b)[0] for k in c)
@ra("incident_listener", "import_only_bind")
def listener_bind(h, b, n=None, *_):
    if not isinstance(n, (int, float)) or n <= 0: return NO
    b.bind = ("incident", event_of(int(n))); watch(b); return True
RAID["incident_listener", "last_player"] = lambda h, b, *_: h.player(b.who) if b.who is not None else None; RAID["incident_listener", "last_key"] = lambda h, b, *_: b.why
def seats_where(f): return lambda h, b, *_: players(h, [k for k, x in sorted(h.seats.items()) if f(x)])
RAID.update({("fireteam", "defeated"): lambda h, b, *_: h.raid.defeated, ("fireteam", "joined"): seats_where(lambda x: x.joined), ("fireteam", "alive"): seats_where(lambda x: x.alive), ("fireteam", "all_alive"): lambda h, b, *_: bool(l := [x for x in h.seats.values() if x.joined]) and all(x.alive for x in l), ("fireteam", "any_bound"): lambda h, b, *_: any(x.bound for x in h.seats.values()), ("fireteam", "epoch"): lambda h, b, *_: h.raid.epoch, ("fireteam", "region"): lambda h, b, *_: h.raid.region, ("fireteam", "in_region"): lambda h, b, r=None, *_: any(x.region == r for x in h.seats.values()) if r is not None else False})
RAID["fireteam", "bundle_active"] = lambda h, b, *_: h.may_run(b.owner)
@ra("fireteam", "respawn_zone")
def respawn_zone(h, b, *_): h.raid.zone = h.index; return True
@ra("fireteam", "last_death")
def last_death(h, b, x=None, *_):
    s = h.seats.get(x.seat if hasattr(x, "seat") else x)
    if not s or not s.death: return None
    t = Table(at=s.death[0]); k = s.death[1]
    if k is not None: t["killer_kind"] = "seat" if k in h.seats else "other"; t["killer"] = h.player(k) if k in h.seats else None
    return t
def on_seat(k):
    def f(h, b, x=None, *_):
        if not isinstance(x, FN): return False
        h.raid.on[k] = (x, h.now_thread.inst if h.now_thread else h.owner); return True
    return f
for n_ in ("on_joined", "on_left", "on_respawned", "on_died"): RAID["fireteam", n_] = on_seat(n_)
def filter_players(what):
    def f(h, b, x=None, *_):
        if any(p["t"] in ("squad", "slot", "kind") for p in b.preds): return False
        s = lambda y: y.seat if hasattr(y, "seat") else y if isinstance(y, int) else None; now = [q for p in b.preds if p["t"] == "players" and not p.get("all") for q in p["v"]]; all_ = what == "all"
        l = h.joined() if all_ else list(dict.fromkeys(q for y in (x.items_() if type(x) is Table else ()) if (q := s(y)) is not None)) if what == "set" else now + [s(x)] * (s(x) is not None and s(x) not in now) if what == "add" else [q for q in now if q != s(x)]
        b.preds = [p for p in b.preds if p["t"] != "players"] + [dict(t="players", v=l, all=all_)]; return push_filter(h, b)
    return f
for n_, w_ in (("set_players", "set"), ("add_player", "add"), ("remove_player", "less"), ("add_all_players", "all")): RAID["object_filter", n_] = filter_players(w_)
@ra("object_filter", "add_players_with_effect")
def with_effect(h, b, x=None, *_):
    n = name_of(x)
    if n in (None, 0, EMPTY): return False
    b.preds = [dict(t="effect", v=n)]; return push_filter(h, b)
@ra("hop_on", "set_filter")
def hop(h, b, x=None, *_):
    if x is not None and b not in h.raid.hops: h.raid.hops.append(b)
    return NO
def hops_off(h, which):
    l = [b for b in h.raid.hops if which(b)]; h.raid.hops = [b for b in h.raid.hops if b not in l]
    for b in l:
        if b.row: h.set("hopon", b.row, dict(filter=None, off=True))
RAID["hop_on", "turn_off"] = lambda h, b, *_: hops_off(h, lambda o: o is b or o.path == b.path) or True
@ra("ai_target", "set_target", "clear")
def ai_target(h, b, x=None, *_):
    t = ("seat", x.seat) if hasattr(x, "seat") else ("item", x.row.key) if type(x) is Bound and x.row and x is not b else None
    if x is not None and not t: return False
    h.raid.targets[b.path] = x; out(h, "target", path=b.path, item=b.row.key if b.row else None, target=t); return True
RAID["ai_target", "target"] = lambda h, b, *_: h.raid.targets.get(b.path)
@ra("performance", "hold")
def perf_hold(h, b, st=None, arg=None, *more):
    l = [name_of(x) for x in more]
    if name_of(st) is None or len(l) % 2 or None in l: return False
    n = h.raid.revs[b.path] = h.raid.revs.get(b.path, 0) + 1; out(h, "hold", item=b.row.key if b.row else None, state=name_of(st), arg=name_of(arg), pairs=l, revision=n); return True
# -- objects with several moving parts, carried things, ghost links
@ra("object", "create", "create_anew")
def _create(h, b, *_):
    if b.kind == OBJECT: h.raid.objects[b.row.at] = dict(tries=max(h.raid.attempt, 1), since=None, dead=False, gone=False, by=(h.raid.objects.get(b.row.at) or {}).get("by"))
    return NO
@ra("object", "delete_object")
def _delete(h, b, *_):
    o = h.raid.objects.get(b.row.at) if b.row else None
    if o: o["gone"] = True; o["by"] = None      # what is not there is carried by nobody: a relic whose carrier died in a wipe still had him when the next attempt put it there again, if the console said nothing of the drop
    return NO
def chan(h, b, c): return ob(h, b).rev if c == 2 and b.row else h.raid.chan.get((b.row.at if b.row else b.path, c), (0, 0))[0]
@ra("object", "set_channel")
def set_channel(h, b, c=None, x=0, *_):
    if c not in (0, 1, 2): return False
    if c == 2: return set_device(h, b, x)
    k = (b.row.at if b.row else b.path, c); n = h.raid.chan.get(k, (0, 0))[0] + 1; h.raid.chan[k] = (n, num(x)); out(h, "channel", item=b.row.key if b.row else None, channel=c, target=num(x), revision=n); return True
def dev(h, b, c): return h.raid.devices.get((b.row.at if b.row else b.path, c))
def settled(h, b, c): d = dev(h, b, c); n = chan(h, b, c); return d if d and n > 0 and d["rev"] >= n else None
RAID.update({("object", "get_device_channel"): lambda h, b, c=None, *_: d["now"] if (d := dev(h, b, c)) else None, ("object", "get_device_revision"): lambda h, b, c=None, *_: d["rev"] if (d := dev(h, b, c)) else None, ("object", "is_settled"): lambda h, b, *_: settled(h, b, 2) is not None, ("object", "is_at"): lambda h, b, x=0, *_: bool((d := settled(h, b, 2)) and abs(d["now"] - num(x)) <= .001), ("object", "is_channel_at"): lambda h, b, c=None, x=0, *_: bool((d := settled(h, b, c)) and abs(d["now"] - num(x)) <= .001), ("object", "is_device_moving"): lambda h, b, c=None, w=1, *_: any((d := dev(h, b, i)) and d["at"] is not None and h.now - d["at"] <= num(w, 1) for i in ((0, 1, 2) if c is None else (c,)))})
def seen_device(h, at, c, rev, now):
    d = h.raid.devices.get((at, c)) or dict(rev=0, now=now, at=None)
    if d["now"] != now: d["at"] = h.now
    d["rev"], d["now"] = max(d["rev"], rev), now; h.raid.devices[at, c] = d
for n_, i_ in (("get_object_state", 0), ("get_variant", 1), ("get_object_present", 2)): RAID["object", n_] = lambda h, b, *_, i=i_: (h.raid.readings.get(b.row.at) or [None] * 3)[i] if b.row else None
def carrier(h, b):
    o = h.raid.objects.setdefault(b.row.at if b.row else b.path, dict(tries=None, since=None, dead=False, gone=False, by=None))
    if not o.get("asked"): o["asked"] = True; out(h, "owner", item=b.row.key if b.row else None)
    return o["by"]
RAID["object", "is_carried"] = lambda h, b, *_: carrier(h, b) is not None; RAID["object", "carrier"] = lambda h, b, *_: h.player(x) if (x := carrier(h, b)) is not None and x in h.seats else None
def seen_carrier(h, at, seat): h.raid.objects.setdefault(at, dict(tries=None, since=None, dead=False, gone=False, by=None))["by"] = seat
DESTROYED = lang.fnv("destructible_kill")
def destroyed(h, names):
    """A thing the scripts put there was destroyed: only listeners with the name destructible_kill hear of it, never one that waits for the death of a fighter (Project Tiger, destructible_kill_bridge and name_takes_kill). Once for each time it was put there."""
    l = [b for b in h.objects if b.kind == OBJECT and not b.killed and not b.used and ob(h, b).present and any(x in names for x in names_of(b.row))]
    if not l: return
    names = {x for b in l for x in names_of(b.row)}
    for b in l: b.killed = True
    h.note(f"destroyed: {l[0].path}")
    for b in list(h.objects):
        w = b.watch
        if w and not w["off"] and w["name"] == DESTROYED and w["object"] in names: w["n"] += 1; handler(h, b, DESTROYED, Meta(h.joined()))
def seen_there(h, at, there):
    o = h.raid.objects.get(at)
    if not o or o["dead"] or o["gone"]: return
    if there: o["since"] = h.now if o["since"] is None else o["since"]
    elif o["since"] is not None and h.now - o["since"] >= 1:
        o["dead"] = True
        for b in h.objects:
            if b.row and b.row.at == at: b.killed = True
def own_try(h, b): o = h.raid.objects.get(b.row.at) if b.row else None; return o if o and o["tries"] == max(h.raid.attempt, 1) else None
RAID["object", "is_dead"] = lambda h, b, *_: bool((o := own_try(h, b)) and o["dead"]); RAID["object", "is_known"] = lambda h, b, *_: bool((o := own_try(h, b)) and o["since"] is not None)
@ra("object", "set_state")
def obj_state(h, b, st=None, var=0, *_):
    if b.kind != OBJECT or not ob(h, b).present or not isinstance(st, (int, float)): return False
    out(h, "state", item=b.row.key, state=int(st), variant=int(num(var))); return True
@ra("object", "set_enabled")
def obj_enabled(h, b, on=None, *_):
    if b.kind != OBJECT or not ob(h, b).present: return False
    out(h, "enabled", item=b.row.key, on=truthy(on)); return True
def link(h, b): return h.raid.links.setdefault(b.row.at if b.row else b.path, dict(bound=False, p=None, done=False, n=0))
def link_on(on):
    def f(h, b, *_):
        if not b.row: return False
        if on: link(h, b)["done"] = False
        out(h, "link", item=b.row.key, on=on); return True
    return f
RAID.update({("ghost_link", "enable"): link_on(True), ("ghost_link", "disable"): link_on(False), ("ghost_link", "reset"): lambda h, b, *_: link(h, b).update(done=False) or True, ("ghost_link", "is_complete"): lambda h, b, *_: link(h, b)["done"], ("ghost_link", "is_bound"): lambda h, b, *_: link(h, b)["bound"], ("ghost_link", "progress"): lambda h, b, *_: link(h, b)["p"], ("ghost_link", "completions"): lambda h, b, *_: link(h, b)["n"]})
def seen_link(h, at, bound, p):
    l = h.raid.links.setdefault(at, dict(bound=False, p=None, done=False, n=0)); l["bound"], l["p"] = bound, p
    if p >= .999 and not l["done"]: l["done"] = True; l["n"] += 1
