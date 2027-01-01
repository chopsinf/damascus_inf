# SPDX-License-Identifier: GPL-2.0-or-later
"""Strikes and raids for several people: a Mission (mission.py) in which one console runs an area's enemies, its word alone counts for them, and everybody down in a dark room starts the room anew.
Switched on by D1_STRIKE=1, with D1_STORY=1 and D1_SCRIPT=1; without it mission.py goes on as before. Parts of it by themselves:
  D1_WIPE=0    no wipe
  D1_DOOR=0    a new start names no place to begin at (as before): the game then treats it as any single death and puts everybody 50 m from where they fell, in the middle of the enemies that come up again
  D1_CARRY=1   a console that takes an area over is told the last one's count of the dead (reasoned, never tried)
Where it is from: the order of a wipe, whose reports count, what a dead boss looks like: Ad Astra (lovingly, Jim), from real shared strikes; the rule for named ones and the squads' counters: Project Tiger (d1-activity-host squad_kill.rs, raid_runtime.rs, GPL-2.0-or-later);
the two bytes that lead a new round, and their times: our own Elimination (match.Game.round, README "A new round"). This is a rewrite."""
import os, re, struct, time
import match, mission, pve, schema
ACTOR, OBJECT, WIPE, KILL = 2, 4, 34, 1825; U = lambda m, o: struct.unpack_from("<I", m, o)[0]
SETTLE, NEAR = .25, .5      # seconds: a kill that old may stand for a named one, and so far apart fall and kill may be told (measured by Project Tiger: a plain one's counter comes within 0.22 s)
LOST = 2.0                  # seconds a body may be gone without a kill before it is decided (the kill comes 6 ms to 0.56 s before it, Ad Astra)
FULL = 38                   # bodies the game carries (pve.plan)
COUNT, PATIENCE = 4.0, 15   # the wipe's countdown, 3.8 to 4.3 s in three recordings of real ones; then so long at most for a console that does not answer
SLOWEST = 180              # so long the word "bring them back" stands for a console that went dark and has not taken it yet: two games on a laptop of 2016 were ready 99 and 103 s after it (31 Dec 2026). Ours, and only the end of the wait: who leaves is not waited for. D1_SLOWEST=0: as it was
GATHER = 90.0               # seconds after the first one is up in which the dark still waits for the others of the start: the patience the raids' own scripts have with all_players_are_ready
INSIDE = 8.0                # seconds after a new start; then a trigger that was gone through before, and that the script waits for again, counts without a word: the game tells of one only when somebody comes in from outside, once for each time it is there (Project Tiger, docs/activity/raids/vog/confluxes-spec.md), and a new start puts everybody down inside (The Undying Mind's hall, 30 Dec 2026: two new starts, both times nothing until the script's own two minutes were over)
DARK_WAIT = 0x11FEC628      # seconds until somebody comes back by himself where that is held back. In our own packages (56578): 30.0 in the strikes' two lists of rules, 80a585aa and 80a585cf
START = {"mars_portal_3_com01": 104}      # where a strike begins, if the table of activities is wrong: there The Undying Mind of the Taken King begins in the hall of its boss; its script begins in the Lower Garden, as the recorded one of the other version does (Project Tiger, activity-insertions-0129.tsv)
def on(): return os.environ.get("D1_STRIKE") == "1"
class Squad(pve.Squad):
    """The dead of one life. Orders for the same life change the number only. resets: does the game's counter begin at 0 with a new life? Two sources disagree; the first squad that shows it decides."""
    resets = None
    def fresh(s): pve.Squad.fresh(s); s.old = s.__dict__.get("old") if s.__dict__.get("raw") is None else s.raw; s.raw = None      # old: the counter's last word before this life
    def order(s, bodies, life, now):
        if life != s.life or not s.lit: s.life = life; s.fresh()
        s.bodies, s.lit = bodies, now
        if s.dead < s.want(): s.gone = None
    def handed(s): s.base = None if s.raw is None else ("on", s.raw)      # somebody else counts from here
    def alive(s): return max(s.want() - s.dead, s.place)      # more bodies than asked for do stand there (seen in A Guardian Rises: 1 wanted, 2 in place): the last one counts too
    def read(s, m, now, fight):
        """-> bodies newly dead."""
        if U(m, 0) != s.life or U(m, 0x1C) > 8 or not s.want(): return 0
        c = sum(struct.unpack_from("<8i", m, 0x20)); was, s.place = s.place, U(m, 12)
        if type(s.base) is tuple: s.base = c - s.dead if c < s.base[1] else s.base[1] - s.dead      # the new one began at 0, or goes on where the last one was
        elif s.base is None:
            if s.old and c < s.old: fight.resets = True
            elif s.old and s.place: fight.resets = False
            s.base = s.old if s.old and c >= s.old and not fight.resets else 0
        d = max(s.dead, min(s.want(), c - s.base)); new = d - s.dead; s.raw = c; step = max(0, new); s.dead = d
        if step: fight.spend(step)
        elif s.place < was: fight.falls += [(now, s, s.life)] * (was - s.place)
        return s.done(now, new)
    def named(s, now):
        """One died that no counter tells of."""
        if s.dead >= s.want(): return 0
        s.dead += 1; s.base -= 1; return s.done(now, 1)
    def done(s, now, new):
        if s.dead >= s.want() and s.place == 0 and s.gone is None: s.gone = now
        return new
def spots(a):
    """{area: name of the place to begin at} of a strike, as its script names them (@region_spawn_transition). Without a name the game takes the part's "default", and that is not always the start: in The Undying Mind it is the way OUT of the Lower Garden (-608, -1065), the recorded strike began at (-866, -1292) (Project Tiger, worlds/spawn-transitions.tsv, after a recording; the places: tools/scriptdata.py, landing). Strikes only: the same names of the story missions have not been flown. a: the row of activities.tsv."""
    if not any(x in (a.get("type") or "").upper() for x in ("STRIKE", "NIGHTFALL")): return {}
    c = mission.scripted(a.get("world")); p = c and c.pack(); x = p and p.phases.get(p.start.get(a.get("world"))) or {}; return {int(k): v for k, v in (x.get("regions") or {}).items()}
class Strike(mission.Mission):
    COUNT = Squad; GATHER = GATHER
    def __init__(s, *a, **k):
        s.falls, s.kills, s.resets, s.back, s.bodies, s.slain, s.risen, s.wiping, s.last, s.changing, s.homes, s.past, s.again, s.came = [], [], None, [], {}, {}, set(), None, {}, {}, {}, {}, None, {}; mission.Mission.__init__(s, *a, **k)
        kind = __import__("host").ACTIVITIES.get(s.index, {}).get("type", ""); s.rules_ = {DARK_WAIT: 30.0} if "STRIKE" in kind.upper() else {}; s.spawns.update(spots(__import__("host").ACTIVITIES.get(s.index, {})))
        s.log(f"   STRIKE: {s.world}, everybody down {'starts the room anew' if s.wipes() else 'changes nothing'}")
    def wipes(s): return os.environ.get("D1_WIPE") != "0" and bool(s.run) and s.wiper() is not None
    def wiper(s): return next((k for k in s.values if k[1] == WIPE), None) or next((r[:3] for r in s.recs if r[1] == WIPE), None)
    # ---- who runs what
    def home(s, k):
        """The parts of the map a record belongs to; 64: the world's own."""
        if not s.run: return {s.squads[k].area >> 3} if k in s.squads else {64}
        if k[0] not in s.homes: b = {n for n, g in s.run.facts.bubbles.items() if k[0] in g}; s.homes[k[0]] = b if len(b) == 1 else {64}      # in nine of ten strikes every group with enemies has one part of the map; what is loaded in all of them is the world's
        return s.homes[k[0]]
    def share(s):
        """As in pve.py, but the last one is told first that he has it no longer, and only then the next one gets it."""
        now = time.time(); told = set(); at = {n: s.area(h) >> 3 for n, h in s.seats.items() if h.playing or len(s.seats) == 1}
        for slot in {*at.values(), 64} if at else ():
            n = s.holds.get(slot)
            if n in at and (slot == 64 or at[n] == slot): s.changing.pop(slot, None); continue
            if n in s.seats:      # still connected: take it away
                s.holds[slot] = None; s.turn[slot] = s.turn.get(slot, 0) % 65535 + 1; s.changing[slot] = (n, now); told.add(n); s.log(f"   PVE: seat {n} runs {'the world' if slot == 64 else f'area {slot * 8}'} no longer"); continue
            if slot in s.changing:
                o, t = s.changing[slot]; h = s.seats.get(o)
                if h and now - t < 5 and (h.__dict__.get("dealt", {}).get(slot) != s.turn[slot] or now - h.dealt_at < .1): continue
                s.changing.pop(slot)
            ran = slot in s.turn; s.holds[slot] = n = min(n for n, a in at.items() if slot in (a, 64)); s.turn[slot] = s.turn.get(slot, 0) % 65535 + 1; told.add(n); s.log(f"   PVE: seat {n} runs {'the world' if slot == 64 else f'area {slot * 8}'}"); ran and s.handed(slot, s.seats[n])
        return told
    def handed(s, slot, h):
        """Another console runs this from now on. Squads that are beaten are asked for with nobody in them, in the same life: it would fill them up again."""
        h.__dict__.get("down_", set()).discard(slot)
        for k, q in s.squads.items():
            if slot not in s.home(k) or not q.want(): continue
            q.handed(); v = s.values.get(k)
            if q.gone and v: m = bytearray(v[0][1]); m[0x30:0x40] = bytes(16); s.set(k, (v[0][0], m))
        for k, x in s.bodies.items():
            if x.get("dead") and slot in s.home(k) and (v := s.values.get(k)) and U(v[0][1], 0) == x["life"]: s.past[k] = x["life"]; m = bytearray(v[0][1]); m[6] = 0; s.set(k, (v[0][0], m))      # a dead one that is still asked for stood up again in Ad Astra's game
        if os.environ.get("D1_CARRY") == "1": h.carry = h.__dict__.get("carry", set()) | {slot}
    def sides(s, host, recs):
        o = pve.Pve.sides(s, host, recs); c = host.__dict__.pop("carry", None)
        return {**o, **{r[:3]: (schema.SENSES[r[1]], s.last[r[:3]]) for r in recs if r[4] and r[:3] in s.last and s.home(r[:3]) & c}} if c else o
    def grant(s, h):
        """Always the whole table, also for somebody who has nothing in it any more."""
        v = bytearray(4 + 12 * 65); mask = 0; l = dict(s.turn)
        if l != h.__dict__.get("dealt"): h.dealt, h.dealt_at = l, time.time()
        for slot, n in s.holds.items():
            who = s.seats.get(n)
            if who and slot <= 64: v[4+12*slot:12+12*slot] = who.join[0x10:0x18]; mask |= (n == h.seat) << (64 - slot)
            if slot <= 64: match.put(v, 12 + 12 * slot, "H", s.turn[slot])
        return mask, v
    def runs(s, h, k): return any(s.holds.get(b) == h.seat and h.__dict__.get("dealt", {}).get(b) == s.turn.get(b) for b in s.home(k))
    # ---- orders
    def play(s, now, here):
        if "known" not in s.told: s.told["known"] = 1; [s.recs_of(a) for a in s.ground]      # all squads before the first order: one that is not known is not counted
        s.run.who = {n: bytes(h.join[0x28:0x30][::-1]) for n, h in s.seats.items()}
        for h in here: s.alive(h) and s.risen.add(h.seat)
        s.risen &= set(s.seats); [s.digest(h, now) for h in here]; s.pair(now); s.gathers(now); s.walked(now, here); s.wipe(now, here)
        s.inside(now)
        if s.back: l, s.back = s.back, []; [s.put(*x) for x in l]
        mission.Mission.play(s, now, here)
        for n in s.run.wants.pop("cues", ()): s.tell(n)      # a line of text the script shows (S.A.B.E.R.'s "Heatsinks extended"); until 1 Jan 2027 only raids sent them out
    def gathers(s, now):
        """The dark waits until everybody of the start is up. The first byte of its record (kind 34) means: nobody comes to life in this part of the map, and whoever arrives late arrives dead (seen 30 Dec 2026 in the Abyss begun at its checkpoint: one was in 30 s before the other, who was up for a third of a second and lay there for the rest).
        Ad Astra (lovingly, Jim) found the byte in the game and sends it only once everybody is there. Who joins a fight that is under way finds it as the game has it. D1_GATHER=0: as before."""
        if s.__dict__.get("gathered"): return
        l = [h for h in s.seats.values()]; up = [h for h in l if h.seat in s.risen]
        if up and "first_up" not in s.__dict__: s.first_up = now      # not "first": pve.py keeps there when the first one had LOADED the map, and until 31 Dec 2026 the wait was counted from then
        whole = bool(l) and len(up) == len(l) and not s.held
        if not whole and not (up and now - s.first_up > s.GATHER): return
        s.gathered = True; d, s.waits_ = s.__dict__.get("waits_"), None
        if d: s.log("   STRIKE: " + ("everybody is up, it may be dark now" if whole else f"{len(up)} are up, it gets dark without the others")); s.put(*d)
    def alive(s, h): m = getattr(h, "said", None); return bool(m and m[8] and m[9] and not m[0xA])
    def put(s, key, t, m):
        q = s.squads.get(key)
        if s.wiping and key[1] == WIPE: s.wiping["was"] = (t, m); return
        if key[1] == WIPE and s.wipes() and not s.__dict__.get("gathered") and os.environ.get("D1_GATHER") != "0":
            s.waits_ = (key, t, m) if m[0] else None
            if m[0]: m = bytearray(m); m[0] = 0
        if key[1] == ACTOR and key in s.past and s.past[key] == U(m, 0): m = bytearray(m); m[6] = 0      # dead before the area changed hands
        if q is None: return mission.Mission.put(s, key, t, m)
        now = time.time(); n = struct.unpack_from("<i", m, 0x2C)[0]; b = list(struct.unpack_from(f"<{max(0, min(n, 8))}h", m, 0x30)); life = U(m, 0x44); wait = [i for i, x in enumerate(s.back) if x[0] == key]
        if wait: s.back[wait[0]] = (key, t, m); return      # its turn has not come yet: the newest order counts
        if sum(b) and life != q.life and m[0x75] != 3 and (any(x[0] in s.squads and s.squads[x[0]].area == q.area for x in s.back) or sum(s.stand(p) for p in s.squads.values() if p.area == q.area and p is not q) + max(sum(b), s.size(q) if s.own(key) else 0) > FULL):      # what is on board of a ship goes out in one message with it. Whoever waits holds up only his own area: until 30 Dec 2026 two squads left waiting on the Wall kept the next areas of A Guardian Rises empty for good
            s.back.append((key, t, m)); s.log(f"   STRIKE: {q.name} waits, {FULL} bodies in area {q.area} is all the game carries") if key not in s.told else None; s.told[key] = 1; return
        s.told.pop(key, None); new = life != q.life or not q.lit; more = sum(b) > q.want(); q.order(b, life, now)
        if q.gone and not more: m = bytearray(m); m[0x30:0x40] = bytes(16)
        s.set(key, (t, m)); new and q.want() and s.log(f"   MISSION: {q.name} {q.bodies}, life {q.life}")
    # ---- reports
    def sense(s, host, p):
        if not s.run: return mission.Mission.sense(s, host, p)      # a mission by a list of steps
        old = {k: bytes(m) for k, m in host.seen.items() if k != "no"}; match.Place.sense(s, host, p); f = host.__dict__.setdefault("news", {}); came = host.__dict__.get("came", {})
        with s.lock:
            for k, m in host.seen.items():
                if k != "no" and (old.get(k) != bytes(m) or k[1] == ACTOR and k in came): f[k] = f.get(k, set()) | came.get(k, set())
            came.clear(); s.digest(host, time.time())
    def digest(s, host, now):
        """What is new of a console's reports. Those on enemies only from the one who runs them; while an area is changing hands they wait, and are not lost."""
        f = host.__dict__.get("news", {})
        for k in list(f):
            m = bytes(host.seen.get(k) or b"")
            if not m: f.pop(k); continue
            if k[1] in (pve.SQUAD, ACTOR):
                if now < getattr(host, "moved", 0) + 3 and (len(s.seats) > 1 or s.seats and "alone" not in os.environ.get("D1_SCRIPT_OLD", "").split(",")) and not s.runs(host, k): continue      # with one player, too: whoever came back to a room and killed at once was not yet the one who runs it, the report was thrown away, and a console tells nothing twice (30 Dec 2026, the Hive in the rocket yard, 389)
                came = f.pop(k)
                if not s.runs(host, k): continue
                s.last[k] = m; q = s.squads.get(k); s.fighter(k, m, came, now, host) if k[1] == ACTOR else q and s.count(q, m, now)
            else:
                f.pop(k)
                if k[1] == OBJECT:      # there or not: by the word of whoever runs it; used, carried, taken: anybody's
                    if s.runs(host, k): s.last[k] = m
                    elif (l := s.last.get(k)) and l[:4] == m[:4]: m = m[:4] + l[4:5] + m[5:]
                    elif not m[4] and any(s.holds.get(b) not in (None, host.seat) for b in s.home(k)): continue
                s.run.report(k, m)
    def count(s, q, m, now):
        if s.own(q.key):      # its report as it came; no guess from a kill nearby: the named ones have records of their own
            t, s.run.last_kill = s.run.last_kill, -9; s.run.report(q.key, m); s.run.last_kill = t; was, q.place = q.place, U(m, 12); return
        if not q.want():
            if U(m, 0) == q.life: q.raw = sum(struct.unpack_from("<8i", m, 0x20)); s.run.dead(q.key, U(m, 12), 0, q.life)
            return      # sent away: still there, or gone (a raid's new start waits for it)
        was = q.place, q.dead; q.read(m, now, s); (q.place, q.dead) != was and s.counted(q)
    def counted(s, q): s.log(f"   PVE: {q.name}: {q.place} in place, {q.dead} of {q.want()} dead" + (" CLEARED" if q.gone else "")); s.run.dead(q.key, q.alive(), q.dead, q.life)
    def spend(s, n): del s.kills[:n]
    def pair(s, now):
        """Named ones die without the counter: a body fewer in place, and a kill beside it that no counter has used up."""
        s.falls = [f for f in s.falls if now - f[0] < 1.5]; s.kills = [t for t in s.kills if now - t < 1.5]
        for t in [t for t in s.kills if now - t >= SETTLE]:
            f = next((f for f in s.falls if abs(f[0] - t) <= NEAR and f[1].life == f[2]), None)
            if f: s.falls.remove(f); s.kills.remove(t); f[1].named(now) and s.counted(f[1])
    def fighter(s, k, m, came, now, host):
        """A named one's own report (0x808005D9): +0 its life, +0x3C health, +0x40 shield, +0x44 gone, +0x45 there. What the console leaves out it has not said: health stays unknown until it comes, or a boss would be dead before anybody touched him."""
        x = s.bodies.get(k); life = U(m, 0)
        if x is None or x["life"] != life: x = s.bodies[k] = dict(life=life, known=set(), hurt=0, gone=None, since=now)
        x["known"] |= came; b = bytearray(m)
        if 0x3C in x["known"]: x["hurt"] = max(x["hurt"], struct.unpack_from("<f", m, 0x3C)[0])
        else: struct.pack_into("<f", b, 0x3C, float("nan"))
        if 0x40 not in x["known"]: struct.pack_into("<f", b, 0x40, 0.0)
        for o in (0x44, 0x45):
            if o not in x["known"]: b[o] = 0
        if 0x3C in x["known"] and not b[0x44] and x["hurt"] and not s.shot(k, x) and struct.unpack_from("<f", m, 0x3C)[0] == 0: struct.pack_into("<f", b, 0x3C, 1e-6)      # a last rest rounds to 0; while he stands he lives
        v = s.values.get(k); here = bool(v and v[0][1][6] and not v[0][1][4])      # we want it there and have not killed it ourselves
        if b[0x44] and here and not s.wiping and not s.shot(k, x, True):
            x["gone"] = x["gone"] or (now, host.seat, s.turns(k)); x["m"] = bytes(b); return      # gone, and nobody was told a kill: wait a moment (lost())
        x["gone"] = None; b[0x44] and here and s.credit(k, x); s.run.report(k, bytes(b))
    def credit(s, k, x):
        """A boss whose script waits for a kill of his own sort (Aksor, Alak-Hul) is dead too when this very body is: not every console's kill names the sort."""
        x["dead"] = True; h = s.run.h; at = s.run.facts.rows[k].at if k in s.run.facts.rows else None
        for p, l in h.raid.boss_binds.items():
            if l[1] and l[1].at == at and (x := h.raid.bosses.get(p)) and x["on"] and x["seen"] is None: x["seen"] = h.now
    def shot(s, k, x, take=False):
        """Was a kill told that names him, in this life? Several of one name (the pilots of ships): one kill for one of them."""
        i = s.run.facts.rows[k].ident if k in s.run.facts.rows else None; l = s.slain.get(i) or []; t = next((t for t in l if t >= x["since"]), None)
        if take and t: l.remove(t)
        return t is not None
    def own(s, k): f = getattr(s.run, "by_itself", None); return bool(f and f(k))      # a squad with named members is counted by server/script, out of their own records
    def size(s, q): return max(q.want(), (s.run.sink.sent.get(q.key) or {}).get("bodies") or 0) if s.own(q.key) else q.want()
    def stand(s, q):
        if not s.own(q.key): return q.alive() if q.want() else 0
        n = s.run.h.rec((q.key[0], q.key[2])).alive; return s.size(q) if n is None else n
    def turns(s, k): return [s.turn.get(b) for b in sorted(s.home(k))]
    def lost(s, now):
        """Gone without a kill. Its console still stands there and nothing changed hands: then it died of something else, and that counts. Otherwise the area was only taken down around it: it comes again, whole."""
        for k, x in s.bodies.items():
            if not x["gone"] or s.wiping or not (shot := s.shot(k, x, True)) and now - x["gone"][0] < LOST: continue
            if not shot and s.sent_off(k): s.log(f"   STRIKE: {s.run.facts.rows[k].name} is gone, and the script had sent him away"); x["gone"] = None; s.run.report(k, x["m"]); continue
            t, n, turns = x["gone"]; h = s.seats.get(n); x["gone"] = None; name = s.run.facts.rows[k].name if k in s.run.facts.rows else k[2]
            if shot or h and s.turns(k) == turns and s.runs(h, k) and (s.home(k) == {64} or s.area(h) >> 3 in s.home(k)) and now - getattr(h, "moved", 0) > LOST + 1: s.log(f"   STRIKE: {name} is dead" + ("" if shot else ", of something else than a shot")); s.credit(k, x); s.run.report(k, x["m"]); continue
            s.log(f"   STRIKE: {name} was lost, not killed: it comes again"); s.whole(k)
    def sent_off(s, k):
        """Has the script taken his squad away meanwhile? Then nobody comes again: Vosik fell on his way out of the yard, the players were up already, and he stood on his podium for good (31 Dec 2026)."""
        r = s.run.facts.rows.get(k); q = r and r.squad; x = q and s.run.h.raid.squads.get(q.at); return bool(x and not x["on"])
    def whole(s, k):
        """This body once more, unhurt. (Not "anew": lead() keeps the state of a new start under that name, and after the first wipe a body that was lost ended everything with a TypeError.)"""
        h, row = s.run.h, s.run.facts.rows.get(k)
        if not row: return
        o = h.holders.get(row.at); g = max(s.run.sink.gen.get(k, 1), 1) + 1
        if o: o.inc = g; h.v.push_actor(h, o)
        else: h.set("actor", row, dict(placed=True, incarnation=g))
        if row.at in h.lives: h.lives[row.at]["inc"] = g
        s.run.drain()
    def heard(s, host, names, m, p):
        n = [x for x in struct.unpack_from(f"<{min(U(m, 0), 25)}I", m, 4)]; now = time.time()
        if s.run and any("kill" in x or "destroy" in x for x in names) and "player_died" not in names:
            with s.lock:
                raw = bytes(m[0xD8:0xD8 + U(m, 0xD4)]); s.kills.append(now); rows = s.run.facts.rows; l = {}
                for k in s.values:
                    if k[1] == ACTOR and k in rows and rows[k].ident not in (None, 0, match.EMPTY): l.setdefault(rows[k].ident, []).append(k)
                for i in s.run.words(raw, l): s.slain[i] = s.slain.get(i, [])[-7:] + [now]; s.log(f"   STRIKE: a kill names {rows[l[i][0]].name}" + (f", one of {len(l[i])}" if len(l[i]) > 1 else ""))
        mission.Mission.heard(s, host, names, m, p)
    # ---- everybody down
    def dark(s):
        """The part of the map in which nobody comes back at once, or None: the script's own word (record of kind 34) and the phase's place."""
        v = s.values.get(s.wiper()); p = s.run.wants.get("phase"); return p.get("bubble") if v and v[0][1][0] and p else None
    def beaten(s):
        """Everybody in the dark lies there. Somebody who loads, or stands elsewhere, or has not been up yet, keeps it from being the end; who has left does not count."""
        d = s.dark(); return d is not None and bool(s.seats) and all(h.playing and h.seat in s.risen and not s.alive(h) and getattr(h, "said", b"\0" * 11)[0xA] and s.area(h) >> 3 == d for h in s.seats.values())
    def stage(s, n, least=True):
        """Have all consoles got that far? They tell it themselves (message 21, host.walks); None: none of them ever said."""
        l = [h.__dict__.get("anew_") for h in s.seats.values() if h.playing]
        return None if not any(l) else all(x is not None and (x[0] >= n if least else x[0] == n) for x in l)
    def untold(s):
        """No trigger was gone through yet. The second and third console tell of one after the script has gone on, and that word would still stand there: the new start ran through all its waits at once."""
        for k in s.run.facts.rows:
            if k[1] == 29 and (x := s.run.h.recs.get((k[0], k[2]))): x.fired = None
    def inside(s, now):
        """See INSIDE. One trigger for each thread, the first it comes to: what lies further in is walked into as ever."""
        a = s.again
        if not a or s.wiping: return
        if now > a["at"] + 30 or s.run.wants.get("phase", {}).get("number") != a["phase"]: s.again = None; return
        if now < a["at"]: return
        for label, _, text, _ in s.run.waits():
            if label in a["done"] or not text: continue
            for k in a["keys"] - set(s.crossed):
                r = s.run.facts.rows.get(k); n = r and r.name and r.name.split("._")[0].split(".")[-1]
                if n and re.search(rf"(?<![A-Za-z0-9_]){re.escape(n)}(?![A-Za-z0-9_])", text): a["done"].add(label); s.crossed.append(k); s.log(f"   STRIKE: {n} counts: they were put down behind it"); s.run.crossed(k, min(s.seats)); break
    def lead(s, n): s.__dict__["anew"] = (s.__dict__.get("gen", 0), n); s.met()      # its number is always the one on the lists of records too: with another one a console throws every list away and stays down (seen 31 Dec 2026)
    # What the map does by itself (the lamps of Crota's Abyss) is each console's own, and no record of ours reaches it. The real servers sent everybody out of the area and into the same one at each wipe: message 11 with the area change at 2 and the new start at 2, 0.3 s after the countdown's end; at 3 when they are there again, at 0 when they have heard that, and only then the new start at 4 (a recording of The Devils' Lair, read by Project Tiger: cosmo_portal_1.md, teleport.rs STAGE_RELOAD, GPL-2.0-or-later).
    # D1_RELOAD=1 does the same. Flown 31 Dec 2026, two copies, three wipes in a row: everybody is back, but without message 24 a used lamp stays burnt and takes no weight away, but it keeps its burnt look and did not explode in a minute. Loading alone, without new numbers for the lists, leaves the lamp dead; so do new numbers before the loading, and the way through another area. Off until that is like live.
    # Leaving an area only leaves its things without an owner: a lamp that burnt out stays burnt in its place, and is found there again. What deletes them is message 24: the number of the lists, one higher, and the things everybody has let go of (messages 25 and 32). The real servers answered with it at once
    # (a recording read by Ad Astra, lovingly, Jim: checkpoint_release.go; the rule for its number: Project Tiger, authority.rs, GPL-2.0-or-later). We only said the number (42) until 31 Dec 2026. D1_SCRIPT_OLD=purge: so again.
    def lets_go(s, h, kind, mask):
        """A console names what it has let go of: 25 what it held itself, 32 what it ran for everybody."""
        if f := s.__dict__.get("film_"):
            with s.lock: f["let"] = bytes(a | b for a, b in zip(f["let"], mask))
        if s.move and s.move[0] == 2 and s.__dict__.get("gone", b"") is None:
            with s.lock: s.let = bytes(a | b for a, b in zip(s.let, mask)); kind == 32 and s.gave.add(h.seat)
    def purge(s, last=False):
        """Everybody is out: now it is deleted. last: they are in again, so nothing more is waited for."""
        if s.__dict__.get("gone", b"") is None and (last or s.holds.get(s.move[1] >> 3, -1) in s.gave):
            s.gone = s.let if any(s.let) else b""; s.log(f"   STRIKE: {sum(x.bit_count() for x in s.let)} old things of area {s.move[1]} are deleted")
    LOADS = 30
    def go_to(s, area):
        """Not while the room is loaded anew: the order would take the place of that one, and the old things would stay. It is carried out as soon as everybody is in again (loads)."""
        if s.move and s.move[0] in (2, 3) and s.wiping and "load" in s.wiping and s.wiping["load"] != "done" and not s.__dict__.get("over_"): s.wiping["later"] = area; s.log(f"   STRIKE: area {area} waits, the room is being loaded"); return
        s.film_ = dict(let=bytes(0x600), out=set(), at=time.time()) if os.environ.get("D1_FILMPURGE", "1") != "0" else None
        mission.Mission.go_to(s, area)
    def sweep(s, h):
        """Everybody is sent to another area, into a film or out of it, and the last one is out of the old one: what they let go of there is deleted, or it stays without an owner beside the new ones (the locks of the launch tubes' gate hung in the open gate, 174, 1 Jan 2027). D1_FILMPURGE=0: off.
        In Ad Astra's recordings (lovingly, Jim) the real servers did it 0.1 to 0.5 s after a console put its part down: they offered the things to somebody first (23), and deleted what nobody could take (26, 24). Ours leaves the offer out: everybody goes. Who does not go in ten seconds keeps everything as it was."""
        f = s.__dict__.get("film_")
        if not f: return
        f["out"].add(h.seat)
        if time.time() - f["at"] > 10 or s.move and s.move[0] == 2: s.film_ = None; return
        if not {n for n, x in s.seats.items() if x.playing} <= f["out"]: return
        s.film_ = None
        if not any(f["let"]): return
        with s.lock:
            s.more = s.__dict__.get("more", 0) + 1; n = h.number(); l = s.__dict__.setdefault("swept_", {}); l[n] = f["let"]; l.pop(n + 128 & 255, None); s.log(f"   STRIKE: {sum(x.bit_count() for x in f['let'])} things they left behind are deleted, the world has number {n}")
    def room_(s):
        """The area the encounter begins in again: the one of its phase, not the one somebody was last sent to."""
        p = s.run.wants.get("phase") or {}; b = p.get("bubble"); l = [s.area(h) for h in s.seats.values()]; l = [a for a in l if b is None or a >> 3 == b] or [a for a in sorted(s.ground) if a >> 3 == b]
        return next((a for a in l if not a & 7), None)      # only a whole area can be loaded, not a film's
    def emptied(s, h):
        """A console has left its area (host.walks). What it told of the things in there is over: their new ones count from nothing, and it tells only what is not nothing."""
        s.sweep(h)
        if not s.move or s.move[0] != 2: return
        with s.lock: h.left = True; b = s.move[1] >> 3; [d.pop(k, None) for d in (h.seen, h.__dict__.get("news", {}), h.__dict__.get("came", {})) for k in list(d) if k != "no" and k[1] != match.PLAYER and b in s.home(k)]
    def loads(s, w, now):
        """The area is loaded anew while it is dark. True: not done yet."""
        if os.environ.get("D1_RELOAD") != "1" or w.get("load") == "done": return False
        if w.get("load") is None:
            x = s.stage(1)
            if not x and now < w["at"]: return True
            a = s.room_() if x else None
            if a is None or s.move and s.move[0] == 1: w["load"] = "done"; s.log("   STRIKE: the room is not loaded anew"); return False
            w["load"] = now; s.let, s.gave, s.gone = bytes(0x600), set(), b"" if "purge" in os.environ.get("D1_SCRIPT_OLD", "") else None; s.__dict__["gen"] = s.__dict__.get("gen", 0) + 1 & 255; s.set(s.life, s.lasts(0)); s.log(f"   STRIKE: the lists have number {s.gen}")
            s.__dict__["ttok"] = s.last_ttok = s.__dict__.get("last_ttok", 0) % 255 + 1      # with a number of its own the change waits until everybody is in it
            for h in s.seats.values(): h.due = (now, now + 1.3); h.left = False; h.match.region, h.match.spawn = a, s.spawn(a)
            s.move = [2, a, now]; s.lead(2); s.log(f"   STRIKE: area {a} is loaded anew"); return True
        state, a, t = s.move or (0, 0, 0); l = [h for h in s.seats.values() if h.playing]
        if state == 2:
            there = [h for h in l if h.__dict__.get("left") and getattr(h, "stands", None) == a]
            if all(h.__dict__.get("left") for h in l): s.purge(len(there) == len(l))
            if len(there) < len(l) and now - t < s.LOADS: return True
            s.gone = s.gone or b""
            s.move = [3, a, now]; s.met(); w["end"] = now + PATIENCE; s.log(f"   STRIKE: area {a}: " + ("everybody has loaded it" if len(there) == len(l) else f"only {len(there)} of {len(l)} have loaded it, on without the others"))
            b = a >> 3; n = s.holds.get(b)
            if len(there) == len(l) and s.run: h_ = s.run.h; [h_.spent.pop(k, None) for k in list(h_.spent) if (r_ := h_.facts.at.get(k)) and b in (r_.home or ())]      # loaded anew the game tells of its triggers again (seen 31 Dec 2026, the Abyss: all six, in the same order): nothing counts by itself then (host.used_up)
            for h in there: h.moved = now; h.due = (now + .3, now + 2.5)      # everything once more: what came while they had no area was dropped
            if n in s.seats: s.turn[b] = s.turn.get(b, 0) % 65535 + 1; s.log(f"   PVE: seat {n} runs area {a} again"); s.handed(b, s.seats[n])      # it put the area down as it left: only a word that differs from the last makes it take it up
            return True
        if state == 3 and not (now - t > .5 and all(h.__dict__.get("goes", 0) == 0 for h in l) or now - t > 10): return True
        if state == 3: s.move = None; s.met()
        w["load"] = "done"; s.__dict__["ttok"] = 0
        if (a := w.pop("later", None)) is not None: s.go_to(a)
        return False
    def wipe(s, now, here):
        """1 the countdown; 2 dark: the fight is taken down; 3 it is put up again, everybody back on his feet; 4 the room is dark again. A revive during the countdown ends it."""
        s.lost(now); w = s.wiping; r = s.run; raid = r.wants.get("wipe")
        if not s.wipes() or s.__dict__.get("over_"): return
        if w is None:
            if not raid and (not s.beaten() or r.h.v.is_raid(r.h)): return      # a raid's script says itself when an attempt is over
            k = s.wiper(); v = s.values.get(k); s.wiping = dict(step=1, at=now + COUNT, was=v[0] if v else match.wipe(0, 0), raid=raid, phase=r.wants.get("phase", {}).get("number")); s.set(k, match.wipe(1, 1, s.stamp(), COUNT)); s.log("   STRIKE: everybody is down" if s.beaten() else f"   STRIKE: the script ends the attempt: {raid}"); return
        def go(n, wait=0): w["step"], w["at"] = n, now + wait
        late = now >= w["at"]
        if w["step"] == 1:
            if not s.beaten() and not (w["raid"] and "defeated" not in str(w["raid"].get("why"))) or r.wants.get("phase", {}).get("number") != w["phase"]:
                s.wiping = None; s.set(s.wiper(), w["was"]); s.log("   STRIKE: back on their feet, it goes on")
                if w["raid"]: r.wants.pop("wipe", None); x = r.h.raid; x.stage, x.wipe, x.defeated = 0, None, False
            elif late:
                s.set(s.wiper(), match.wipe(0, 0)); [h.__dict__.pop("anew_", None) for h in s.seats.values()]; s.lead(1); s.back = []; s.kills, s.falls = [], []
                if w["raid"]: r.wants.pop("wipe"); r.wants.pop("release", None); r.dark()
                else: r.h.wipe_squads(); r.drain()
                s.flush(True); go(2, 5.7); w["end"] = now + PATIENCE; w["door"] = s.door(); w["door"] and s.set(s.life, s.lasts(match.PLAY)); s.log("   STRIKE: dark" + (f", to begin again in area {w['door'][0]} at {w['door'][1]:08x}" if w["door"] else ""))      # 5.7: Elimination's time, for consoles that do not tell their stage
        elif w["step"] == 2:
            if s.loads(w, now): return
            x = s.stage(3)      # dark and cleared up. 4 they say only after the word to begin (seen in every flight that logged it, with and without D1_RELOAD): waiting for it was 15 s of dark each time, until the patience ended
            if not (x is not False and late or now >= w["end"]) or w["raid"] and "release" not in r.wants: return
            r.wants.pop("release", None)
            for n, x in r.h.seats.items(): x.dead = x.spawned = x.bound = False; s.up[n] = False      # nobody is up yet: else the same defeat would count twice
            r.again() if w["raid"] else (s.untold(), r.h.reset(), r.drain()); s.slain.clear(); s.bodies.clear(); s.last.clear(); s.again = dict(keys={k for k in s.crossed if k[1] == 29}, at=now + 1e9, phase=w["phase"], done=set()); s.crossed.clear(); s.flush()
            w["up"] = 1; s.set(s.life, s.lasts(match.PLAY)); [s.set(s.players[n], s.record(n, h)) for n, h in s.seats.items()]; s.risen.clear(); s.lead(4); go(3, 2); w["end"] = now + PATIENCE; w["last"] = now + int(os.environ.get("D1_SLOWEST") or SLOWEST); s.log("   STRIKE: the room begins anew")
        elif w["step"] == 3:
            x = s.stage(0, False)
            slow = [h.seat for h in s.seats.values() if h.playing and (h.__dict__.get("anew_") or (0,))[0]]      # they went dark and are not back. Taken away before they are ready, the word leaves them on "The Darkness consumed you" for ever
            if x or x is None and late or now >= w["end"] and not (slow and now < w["last"]): s.lead(0); go(4, 3); slow and s.log(f"   STRIKE: seats {slow} have not taken the new start in time")
        elif w["step"] == 4:
            if s.again and s.again["at"] > now + 1e6 and any(s.alive(h) for h in here): s.again["at"] = now + INSIDE
            if all(s.alive(h) for h in here): s.wiping = None; s.set(s.wiper(), w["was"]); w.get("door") and s.set(s.life, s.lasts(match.PLAY)); s.log("   STRIKE: everybody is back")
            elif late and w.get("calls", 0) < 4: w["calls"] = w.get("calls", 0) + 1; s.lead(4); go(3, 1.5); w["end"] = now + PATIENCE; s.log("   STRIKE: somebody is not back yet, called again")
            elif late: s.wiping = None; s.set(s.wiper(), w["was"]); w.get("door") and s.set(s.life, s.lasts(match.PLAY))
    def flush(s, clear=False):
        """What the script wrote, at once. clear: who is asked for no more goes too; without a new life they would stand there through the dark."""
        for k, (t, b) in s.run.take():
            b = bytearray(b); q = s.squads.get(k)
            if clear and q and (q.want() or s.own(k)) and not any(b[0x30:0x40]): n = s.run.sink.life[k] = max(s.run.sink.life.get(k, 0), q.life) + 1; struct.pack_into("<I", b, 0x44, n); b[0x74] = 0
            s.put(k, t, b)
    def record(s, n, h):
        t, v = mission.Mission.record(s, n, h)
        if s.wiping and s.wiping.get("up"): v = bytearray(v); v[0xA] = 0
        return t, v
    def walked(s, now, here):
        """Which part of the map each part was entered from last: a door has a name of its own on either side."""
        for h in here:
            b, a = s.area(h) >> 3, h.__dict__.get("part")
            if b != a: h.part = b; s.alive(h) and a is not None and s.came.__setitem__(b, a)
    def door(s):
        """-> (area, name of the place to begin at) for a new start, or None: the game then chooses by itself. A recording of the real servers (The Devils' Lair, three wipes, Project Tiger): the lifetime names the door the fireteam came in by, at a wipe the phase's own place WORLD_PHASE, where the map has one.
        Only names that have points in that part of the map (tools/scriptdata.py, landing): any other is a black screen. The start of the strike has no door: there the place is called "default", where everybody lands at the first."""
        d = getattr(s.run.facts, "doors", {}) if s.run else {}; l = [s.area(h) for h in s.seats.values()]
        if os.environ.get("D1_DOOR") == "0" or not l or s.run.h.v.is_raid(s.run.h): return
        p = s.run.wants.get("phase") or {}; a = max(l, key=lambda x: (l.count(x), p.get("bubble") == x >> 3)); b = a >> 3      # there is one name for all; who fell in another part of the map is put back by the game's own rule
        if a & 7 or b not in d: return
        doors, starts = d[b]; l = doors.get(s.came.get(b), []); n = [match.fnv(f"{s.world}_{p.get('name')}")] * (p.get("bubble") == b) + [s.spawns[x] for x in (a,) if x in s.spawns] + l * (len(l) == 1)
        if len(l) > 1 or s.first_area is not None and b == s.first_area >> 3: n.append(match.fnv("default"))      # two doors between the same parts (Dust Palace): which one they took is not known here, the part's own place is
        return next(((a, x) for x in n if x in starts), None)
    def lasts(s, phase):
        t, v = mission.Mission.lasts(s, phase)
        if s.wiping and (d := s.wiping.get("door")): struct.pack_into("<iI", v, 0x4C8, *d)
        return t, v
    def leave(s, host):
        n = getattr(host, "seat", None); mission.Mission.leave(s, host); s.risen.discard(n)
