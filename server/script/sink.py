# SPDX-License-Identifier: GPL-2.0-or-later
# Layouts and rules from the Destiny 1 Preservation Project, 2026 (server/crates/d1-activity-host/src/script_host/sink.rs, raid_runtime.rs, lua/convert.rs, d1-activity/src/objective_body.rs; GPL-2.0-or-later). Rewritten in Python for this server.
"""What a script told, as the game's own records: Sink.one(kind, key, state, first) -> [(key, (type, bytes))]. Stamps are the match's clock, 30 a second."""
import os, re, struct
OLD = set(os.environ.get("D1_SCRIPT_OLD", "").split(","))      # tests, what was wrong until 28 Dec 2026, one by one: twins, places, scene, hold, news, gone, doors, names, tags, portals; number: until 1 Jan 2027 no squad was told a number
COMPLETE = 0x9CD3EB24      # FNV-1 of "complete"
DOOR = 22      # a thing that is nothing but moving parts: doors, lifts, bridges, lights
EMPTY = 0x811C9DC5; TICKS = 30; NOBODY = struct.pack("<IBxh", EMPTY, 255, -1); AREA = struct.pack("<I", EMPTY)
SQUAD_BASE = bytes.fromhex("c59d1c81ff00ffff" * 2 + "00" * 56 + "c59d1c81" * 2 + "c59d1c81ff00ffff" * 2 + "00" * 20 + "ff000000c59d1c81")
# +0x40 of a squad's order, four equal bytes. All 3,809 recorded orders (Ad Astra's captures, lovingly, Jim) say 0 or nothing, but for the 72 squads of these names, the same in each of their 10 places: the script hands it over, it does not follow from the squad's file (its three sets hold the same creature there) nor from the world. A party's own lieutenant gets 0, only the one of the core gets 2. Seen in two recordings only; whether a harder activity raises it is not known. Any other name stays at 0.
NUMBERS = ((re.compile(r"(taken_invasion_party\[\d+\]\.tough_squad|mini_taken_invasion_core\.lieutenant_squad)$"), 2), (re.compile(r"(bridge_encounter_wave_\d+\.(primary|secondary|anchor)_squads\[\d+\]|taken_hunt_\w+\._blight(_group\[\d+\]\._blight)?\[\d+\]\._sq_taken\[\d+\])$"), 1))
def number(name): return next((n for p, n in NUMBERS if p.match(name or "")), 0) if "number" not in OLD else 0
def ref(k): return struct.pack("<IBxh", k[0], k[1], k[2]) if k else NOBODY
def put(b, at, f, *v): struct.pack_into("<" + f, b, at, *v)
def ticks(s): return max(-0x7FFFFFFF, min(0x7FFFFFFF, round(s * TICKS)))
def clock(b, at, on, lo, hi, base, length, stamp, rate=1.0): b[at] = on; put(b, at + 4, "iiiiif", lo, hi, base, length, stamp, rate)
def TRIG(on): return 0x80800463, struct.pack("<Bxxxi", on, 0)
def split(kinds, variants, n):
    """n bodies over a squad's kinds of enemy. kinds: the hashes of their names; variants: how many looks the package has for each (not bodies). -> one number for each kind, n in all.
    Evenly, the first ones one more: OURS, no source. Against the 110 recorded squads exact for 33; too few Dregs, Psions and Goblins, too many Vandals and anchors. A better rule goes in here and nowhere else."""
    q, more = divmod(n, len(variants)); return [q + (i < more) for i in range(len(variants))]
class Sink:
    def __init__(s, rows): s.rows = rows; s.wanted, s.wire, s.parts = {}, {}, set(); s.life, s.sent, s.cargo, s.waves, s.gen, s.despawned, s.seen_dev, s.filters, s.flags, s.gated, s.at, s.later, s.turn, s.killed, s.seats, s.cues, s.home = {}, {}, {}, {}, {}, {}, {}, {}, set(), {}, 0, [], {}, {}, 1, {}, {}; s.own, s.announced, s.moves, s.base, s.asked = set(), False, {}, {}, set(); s.width = {}      # own: named members that came by a record of their own in this life of their squad; moves: orders for single parts of a thing; base: how far its own count was ahead of ours; width: how many numbers a squad has ever been sent; asked: whose carrier a script wants to know
    def one(s, kind, key, st, first=False):
        f = getattr(s, "k_" + kind, None); v = f(key, st, first) if f else None
        return [] if v is None else v if isinstance(v, list) else [(key, v)]
    def tick(s, now):
        """Second halves that must not travel with the first (a sound begins anew, a trigger is armed anew)."""
        l = [x for x in s.later if now >= x[0]]
        for x in l: s.later.remove(x)
        return [(k, v) for _, k, v in l]
    def soon(s, sec, key, v): s.later = [x for x in s.later if x[1] != key]; s.later.append((s.at / TICKS + sec, key, v))
    def up(s, key): s.turn[key] = s.turn.get(key, 0) + 1; return s.turn[key]
    # ---- squads
    def k_squad(s, key, st, first):
        """The count is how many this life may bring in all; only a new life number takes away what still stands. It goes up with every call and has no end below 16 bits: the real servers raised two groups of one mission to 17 and 21 (Project Tiger, enc_dome_c_portal2.es); held at 15, as here until 30 Dec 2026, a group that is called for ever stopped coming. +0x74: how it goes (0 gone, 1 killed). +0x75: 3 on board of a ship, 2 set down."""
        n = st["bodies"] or 0; old = s.sent.get(key) or dict(bodies=0, wave=0, killed=None, deleted=None); life, how = s.life.get(key, 0), s.killed.get(key, 0); s.sent[key] = st
        if (st["killed"] or 0) != (old["killed"] or 0): life += 1; how = 1; s.sent[key] = {**st, "_gone": n}; n = 0
        elif (st["deleted"] or 0) != (old["deleted"] or 0): life += 1; how = 0; n = 0
        elif old.get("_gone") == n and st["wave"] == old["wave"]: s.sent[key] = {**st, "_gone": n}; n = 0      # nothing new since the kill: it stays empty
        elif st["wave"] != old["wave"] or n and (not old["bodies"] or "_gone" in old) and key in s.life: life += 1
        s.life[key] = life; s.killed[key] = how
        if not st["carried"] and not n: s.cargo.pop(key, None); s.waves.pop(key, None)
        elif st["wave"] != old["wave"] and s.cargo.get(key) == 2: s.cargo.pop(key)
        b = bytearray(SQUAD_BASE); c = [0] if not n else [int(x) for x in st["roster"]][:8] if st["roster"] and (len(st["roster"]) > 1 or len(getattr(s.rows.get(key), "cells", None) or ()) < 2) else s.per_kind(key, n)
        if c != [0] and not any(c): c = [n]
        if not n and s.rows.get(key) is not None: s.own.difference_update(m.key for m in s.rows[key].members)
        c = c if st.get("beside") else s.others(key, c, n)
        if "short" not in OLD:      # the game keeps every number a record does not name: after [2, 2, 2] a plain [0] clears only the first kind, and the next life makes the other four anew. Seen 1 Jan 2027 at Crota's bridge: 18 Thrall at the start after every wipe, 10 + 4 + 4, for whom nobody had asked
            w = s.width[key] = max(s.width.get(key, 1), len(c)); c = list(c) + [0] * (w - len(c))
        put(b, 0x2C, f"i{len(c)}h", len(c), *c); put(b, 0x44, "I", life); b[0x74] = how; b[0x75] = s.cargo.get(key, 0); b[0x40:0x44] = bytes([number(getattr(s.rows.get(key), "name", ""))]) * 4
        o = st["objective"]
        if o: b[0:8] = ref(o); put(b, 0x6C, "i", int(st["task"] or 0)); put(b, 0x68, "i", s.place_of(o, st))
        m = st["temperaments"] or ()
        if m: put(b, 0x10, f"i{len(m[:6])}I", len(m[:6]), *m[:6])
        return 0x8080071E, bytes(b)
    def per_kind(s, key, n):
        """A squad nobody wrote counts for: one number for each of its kinds, as in all 110 such squads of Ad Astra's recordings (lovingly, Jim). D1_SCRIPT_OLD=flat: one for all, as before."""
        r = s.rows.get(key); k = len(r.cells or ()) if r is not None and r.k == 1 else 0
        return [n] if not 2 <= k <= 8 or "flat" in OLD else split(r.names or [0] * k, r.cells, n)
    def place_of(s, o, st):
        """+0x68: how a squad behaves at its place of the objective. The number stands beside each place in the packages (the objective's list 0x8080050B at +12): equal in 26 of 26 orders of the recorded first mission and in 66 of 66 of the recorded open worlds (28 Dec 2026). Until then nearly every squad got 0."""
        t = s.rows[o].tasks if o in s.rows else (); n = int(st["task"] or 0); told = st.get("selector")
        if told is None and "places" not in OLD and 0 <= n < len(t) and t[n][1] >= 0: told = t[n][1]
        return int(told or 0)
    def named(s, key): """The named members of a squad that stand there by a record of their own."""; r = s.rows.get(key); return [m for m in r.members if m.key in s.own] if r is not None and r.k == 1 else []
    def others(s, key, c, n):
        """The bodies a squad's record asks for: without the named ones, who come by themselves, or each of them stands there twice (seen 28 Dec 2026: a squad of three, six in its place; Project Tiger and Ad Astra say the same)."""
        l = s.named(key) if n and "twins" not in OLD else ()
        if not l: return c
        z = s.rows[key].cells or ()
        if len(c) == len(z) and sum(1 for x in z if not x) == len(l): return [x if z[i] else 0 for i, x in enumerate(c)]
        less = len(l); c = list(c)
        for i in range(len(c)): x = min(c[i], less); c[i] -= x; less -= x
        return c
    def k_actor(s, key, st, first):
        """A named member; when it comes or goes, its squad's own count is told anew in the same message."""
        was, on, aboard = key in s.own, bool(st.get("placed")), bool(st.get("carried")); q = s.rows[key].squad if key in s.rows else None
        if on and not aboard: s.own.add(key)
        if "twins" not in OLD and on and aboard and not st.get("kill") and not was and q is not None and not st.get("drop"): s.sent[key] = (st, (0x80800868, bytes(0x908))); return None      # brought by a ship it is one of its squad's bodies; told by itself as well it comes twice (Project Tiger, 2 Nov 2026)
        o = s.actor(key, st, first)
        if "twins" not in OLD and q is not None and was != (key in s.own) and s.sent.get(q.key): o += s.one("squad", q.key, s.sent[q.key])
        return o
    def actor(s, key, st, first):
        k = st.get("kill"); on = bool(st.get("placed")); g = max(st.get("incarnation") or int(on), k or 0, s.gen.get(key, 0)); d = st.get("despawn")
        if d and s.despawned.get(key, 0) < d and not on: s.despawned[key] = d; g += 1; s.home[key] = True
        elif on and s.home.pop(key, None): g += 1
        elif not on and not k and "gone" not in OLD and key in s.sent and s.sent[key][1][1][6]: g += 1; s.home[key] = True      # taken off under the same number it stays standing (Project Tiger, RETIRE_GENERATION)
        s.gen[key] = g; b = bytearray(0x908); put(b, 0, "i", g); b[4], b[5], b[6] = bool(k) and not s.home.get(key), bool(st.get("carried")), on; put(b, 0x50, "8s", NOBODY); h = st.get("behaviour")
        for i in range(6): put(b, 0x38 + 4 * i, "I", EMPTY)
        for i in range(4): put(b, 0x60 + 20 * i, "I", EMPTY)
        for i in range(4): put(b, 8 + 8 * i, "I", EMPTY)
        if h:
            put(b, 0x2C, "i", h["incarnation"]); m, c = h["temperaments"][:6], h["channels"][:4]
            if h["hold"]: b[0x30:0x32] = bytes(h["hold"])
            put(b, 0x34, f"i{len(m)}I", len(m), *m); put(b, 0x5C, "i", len(c))
            for i, (n, x) in enumerate(c): put(b, 0x60 + 20 * i, "I4f", n, x, 0, 0, 0)
        c = st.get("script")
        if c:
            put(b, 0xB0, "iii", c["cookie"], c["pc"], len(c["atoms"]))
            for i, a in enumerate(c["atoms"][:32]): s.atom(b, 0xC0 + 64 * i, a)
        for i in range(8): put(b, 0x8C4 + 8 * i, "8s", NOBODY)
        d = st.get("drop"); more = []
        if d:
            put(b, 0x8C0, "i", len(d["squads"][:8])); put(b, 0x904, "i", d["id"])
            for i, q in enumerate(d["squads"][:8]): put(b, 0x8C4 + 8 * i, "8s", ref(q))
            if s.turn.get(("drop", key)) != d["id"]:
                s.turn["drop", key] = d["id"]
                for q in d["squads"]:
                    if s.cargo.get(q) != 2: more += s.load(q, 3)
        v = (0x80800868, bytes(b)); s.sent[key] = (st, v); return [(key, v)] + more
    def load(s, q, n):
        """A squad on board (3) or set down (2)."""
        if s.cargo.get(q, 0) == n: return []
        s.cargo[q] = n; st = s.sent.get(q); return s.one("squad", q, st) if st else []
    def dropped(s, key, id, busy):
        """A ship says which of its drops is over."""
        x = s.sent.get(key); d = x and x[0].get("drop")
        if not d or busy or id < d["id"]: return []
        o = [y for q in d["squads"] if s.cargo.get(q) == 3 for y in s.load(q, 2)]
        if d["squads"] and d["id"] == id: o += s.actor(key, {**x[0], "drop": dict(id=id, squads=[])}, False)
        return o
    def atom(s, b, at, a):
        k, end = a[0], a[1]; b[at] = k
        if end == 1: b[at + 4] = 1
        elif end: b[at + 4] = 2; put(b, at + 8, "f", end)
        o = at + 16
        if k in (0, 3, 8): put(b, o, "8sB", ref(a[2]), int(a[3]) & 255); b[o + 12] = k == 3 and bool(a[4])
        elif k == 1: put(b, o, "I", a[2])
        elif k == 2: put(b, o, "f", a[2])
        elif k == 5: b[o], b[o + 1] = int(a[2]) & 255, int(a[3]) & 255
        elif k == 7: put(b, o, "I4f", a[2], a[3], 0, 0, 0)
        elif k == 9: put(b, o, "III8sbb", a[2], a[3], EMPTY if a[5] < 0 else 0, ref(a[4]), int(a[5]), int(a[6]))
    def k_objective(s, key, st, first):
        """A squads' objective: one byte for each of its places, 1 open."""
        n = max(1, min(24, len(s.rows[key].tasks))) if key in s.rows else 1; b = bytearray(28); l = [int(x) for x in st["slots"]][:n] or [0]
        if s.rows.get(key) and s.rows[key].tasks: l += [l[0]] * (n - len(l))      # a script opens or shuts all of it with one word
        b[:len(l)] = bytes(min(127, max(0, x)) for x in l); put(b, 24, "i", s.up(key)); return 0x808004FA, bytes(b)
    # ---- objects
    def part(s, key, c, to, n):
        """One moving part (0 to 2) of a thing: order number n, to the place to (0..1). A door's record names all three parts every time, so each keeps its last word."""
        s.moves.setdefault(key, {})[c] = (n, max(0.0, min(1.0, float(to))))
        if key[1] == DOOR: return [(key, s.door(key))] if "doors" not in OLD else []
        st = s.sent.get(key); return s.one("object", key, st) if st else []
    def door(s, key):
        """0x80803217, three times {where (0..1), number, at once}: a console moves a part only for a number above the last one it knows (Ad Astra; Project Infinity opens the Iron Temple so, in this build). Never "at once": what a script orders is to be seen moving."""
        b = bytearray(24); m = s.moves.get(key, {}); h = s.base.get(key, (0, 0, 0))
        for c, (n, to) in m.items(): put(b, 8 * c, "fh", to, (n + h[c]) & 0x7FFF)
        return 0x80803217, bytes(b)
    def door_told(s, key, l):
        """What a console says of a door's parts, [(number, where)]. When it already counted further than we (another run opened it), our orders go on from there."""
        if key in s.base: return []
        s.base[key] = tuple(max(0, n) for n, _ in l) if any(l[c][0] >= n and abs(l[c][1] - to) > .001 for c, (n, to) in s.moves.get(key, {}).items()) else (0, 0, 0)
        return [(key, s.door(key))] if any(s.base[key]) and key in s.moves else []
    def ask(s, key):
        """A script wants to know who carries this thing: the console tells only when the record asks for it (an empty argument 0x8080063A; Ad Astra)."""
        if key in s.asked: return []
        s.asked.add(key); st = s.sent.get(key); return s.one("object", key, st) if st else []
    def k_object(s, key, st, first):
        if key[1] == DOOR:
            d = st.get("device"); s.sent[key] = st
            return s.part(key, 2, d[0], d[1]) if d else None
        b = bytearray(240); put(b, 0, "II", st["incarnation"], st.get("spot") or 0); b[12:20] = NOBODY; r = []; there = st["present"]; use = st.get("use"); d = st.get("device") or ((0.0, 0) if s.moves.get(key) else None)
        if not there and d and s.rows.get(key) is not None and not st["incarnation"]: there = True      # a door of the map's own: moved, never made
        if d:
            pos, rev = d; seen = s.seen_dev.get(key); p = bytearray(48); c = [[0, 0, 0.0], [0, 0, 0.0], [rev, int(first), max(0.0, min(1.0, float(pos)))]]
            if seen:
                for i in (0, 1): c[i] = [seen[i][0], seen[i][1], seen[i][2]]
                base = seen[2][0]; s.home.setdefault(key, max(0, base - rev + 1) if base < 0x7FFFFFF0 else 0); c[2][0] = rev + s.home[key]; c[2][1] = seen[2][1] if seen[2][1] < 0x7FFFFFF0 else 0
            for i, (n, to) in s.moves.get(key, {}).items():      # single parts a script moves
                if i < 2 and "doors" not in OLD: c[i] = [n + (seen[i][0] if seen and seen[i][0] < 0x7FFFFFF0 else 0), 0, to]
            for i, x in enumerate(c): put(p, 12 * i, "IIf", x[0] & 0xFFFFFFFF, x[1] & 0xFFFFFFFF, x[2])
            r.append((0x8080279A, p))
        t = st.get("timer")
        if t:
            p = bytearray(48); p[0] = bool(t["active"]); c = t.get("core")
            if c: k = ("timer", key); e = s.turn.get(k); s.turn[k] = e = e if e and e[0] == c["epoch"] else (c["epoch"], max(0, s.at - 1)); clock(p, 4, 1, 0, ticks(c["max"]), ticks(c["base"]), ticks(c["duration"]), e[1], float(c["rate"]))
            elif t.get("running"): rate, left, _ = t["running"]; clock(p, 4, 1, 0, ticks(left), 0, ticks(left), s.at, float(rate))
            r.append((0x808027E9, p))
        c = st.get("capture")
        if c: p = bytearray(48); put(p, 0, "iiB", int(c["icon"]), c["lock"], bool(c["locked"])); put(p, 12, "i8s", c["reset"], ref(c["filter"])); r.append((0x808029FE, p))
        if st.get("faction"): p = bytearray(48); p[0] = int(st["faction"][0]) & 255; put(p, 4, "i", st["faction"][1]); r.append((0x808014E4, p))
        if use:
            p = bytearray(48); p[0] = 1 if use["filter"] and not use["on"] else 2 if use["filter"] else 0; p[4:12] = ref(use["filter"]); put(p, 12, "i", use["stamp"]); p[16] = bool(use["used"])
            if use["filter"] or not use["on"]: r.append((0x80802140, p))
        if key in s.asked and len(r) < 3: r.append((0x8080063A, bytes(48)))
        for i in range(3): put(b, 0x30 + 64 * i, "I", 0xFFFFFFFF)
        r = r[-3:]; b[8] = bool(there) and not (use and not use["on"] and not use["filter"]); put(b, 0x20, "I", len(r))
        for i, (tag, p) in enumerate(r): put(b, 0x30 + 64 * i, "I", tag); b[0x40 + 64 * i:0x70 + 64 * i] = p
        s.sent[key] = st; return 0x808007D9, bytes(b)
    def device(s, key, l):
        """What a console says of a thing's three moving parts: [(count, jumps, where)]. An order counts on from there."""
        new = key not in s.seen_dev; s.seen_dev[key] = l; st = s.sent.get(key); return s.one("object", key, st) if new and st and st.get("device") and st["device"][1] <= l[2][0] < 0x7FFFFFF0 else []
    def k_loot(s, key, st, first): return 0x80802317, struct.pack("<Bxxx8si", bool(st["enabled"]), NOBODY, st["epoch"])
    def k_passenger(s, key, st, first): return 0x80802213, struct.pack("<i8s", st["state"], ref(st["passenger"]))
    # ---- sounds, talk, films, clocks
    def k_sequence(s, key, st, first):
        """+4: 1 play, 255 ready again. What was played once needs the second before the first."""
        p = st["playing"]; m = next((n for n, x in st["pairs"] or () if x == EMPTY), 0)
        def body(flag, at): b = bytearray(32); put(b, 0, "iB", at, flag); m and put(b, 8, "i3I", 3, m, 0, 0); b[24:32] = ref(st["target"]) if not m else NOBODY; return 0x808029A1, bytes(b)
        was = s.turn.get(key)
        if not p:
            if was is None: return None
            s.turn.pop(key); return body(255, -1)
        if was == p[0]: return body(1, s.home.get(key, 0)) if m else None
        s.turn[key] = p[0]; at = max(0, s.at - 1); s.home[key] = at
        if was is None: return body(1, at)
        s.soon(.5, key, body(1, at + TICKS // 2)); return body(255, at)
    def sent_films(s): return s.films
    films = frozenset()
    def k_film(s, key, st, first):
        """Off is a new number, not playing, and "let go" (+9): without them the film goes on in the dark, and the picture stays black for good (seen 28 Dec 2026; Project Tiger, overlay_cinematic: the release edge retires the finished film)."""
        s.films = s.films | {key} if st["playing"] is not None else s.films - {key}; on = st["playing"] is not None; b = bytearray(0xD4); off = not on and key in s.turn; put(b, 0, "iI", max(0, s.at - 3) if on else 0, s.up(key) if on or off else 0); b[8], b[9] = on, off; b[12:20] = NOBODY; b[0x14] = 255; return 0x8080254D, bytes(b)
    def k_timer(s, key, st, first):
        b = bytearray(36); r = st["running"]
        if r: n = ticks(r["seconds"]); clock(b, 0, 1, 0, n, 0, n, s.at, float(r["rate"])); b[0x1C] = bool(r["bar"])
        else: clock(b, 0, 0, -0x80000000, 0x7FFFFFFF, 0, 0, 0)
        return 0x80800725, bytes(b)
    def k_wipe(s, key, st, first): b = bytearray(32); b[0] = bool(st["enabled"]); put(b, 8, "iiiiif", -0x80000000, 0x7FFFFFFF, 0, 0, 0, 1.0); return 0x808004A4, bytes(b)
    # ---- the players' own objective
    def k_goal(s, key, st, first):
        """1 announced, 2 changing, 3 the one at hand (only then with its way point), 4 done, 5 failed."""
        g = {0: 0, 1: 1, 2: 3, 3: 4, 4: 5}[st["stage"]]
        if g == 1 and s.announced and "news" not in OLD: g = 2      # only a mission's first is announced, the later ones change (Project Tiger and Ad Astra, recorded missions)
        s.announced = s.announced or g in (1, 3); p = st["progress"]; b = bytearray(752); b[0] = g; b[4:12] = ref(key); clock(b, 16, 0, -0x80000000, 0x7FFFFFFF, 0, 0, 0); t = st["timer"]; b[0x38:0x40] = ref(st["area"]) if st["area"] else NOBODY
        if t: _, whole, left, on = t; w, l = max(1, ticks(whole)), max(0, ticks(left)); l = min(l, w); clock(b, 16, bool(on), -0x80000000, w, w - l, l, s.at); b[0x2C] = 1
        lo, hi = (int(p[0]), int(p[1])) if p else (0, 0); put(b, 0x30, "ii", max(0, min(lo, hi)), max(hi, 0))
        for i in range(10): put(b, 0x44 + 64 * i, "8si12xf8s", NOBODY, -1, 1.0, NOBODY)
        put(b, 0x2C0, "I", max(1, s.seats)); b[0x2D4:0x2DC] = NOBODY; put(b, 0x2E0, "I", EMPTY)
        if g == 3:
            l = st["markers"] or ([st["nav"]["item"]] if st["nav"] and st["nav"]["item"] else [])
            for i, k in enumerate(l[:10]): b[0x40 + 64 * i] = 1; b[0x60 + 64 * i:0x68 + 64 * i] = ref(k)
            if not l and st["nav"] and st["nav"]["at"]: b[0x40] = 1; put(b, 0x50, "3f", *st["nav"]["at"][:3])
        return 0x80802A1B, bytes(b)
    # ---- who and where
    def k_trigger(s, key, st, first):
        """A trigger tells once: put off and on again it tells anew. And a console takes the word "on" only while it stands in the trigger's own part of the map; taken elsewhere it lies dead (Project Tiger, flights of 27 Oct 2026): so it is on only where somebody is at home."""
        want = s.wanted[key] = bool(st["enabled"]); on = want and s.at_home(key); was = s.wire.get(key); s.wire[key] = on; s.later = [x for x in s.later if x[1] != key]
        if was and on: s.soon(1.5, key, TRIG(1)); return TRIG(0)
        return TRIG(int(on))
    def at_home(s, key): h = s.rows[key].home if key in s.rows else None; return not h or bool(s.parts & set(h))
    def moved(s, parts, new):
        """Somebody came to another part of the map (new): what is wanted on there goes on now, and what nobody is near of goes off."""
        s.parts = parts; o = []
        for k, w in s.wanted.items():
            h = s.rows[k].home if k in s.rows else None
            if not w or not h: continue
            on = bool(parts & set(h)); was = s.wire.get(k)
            if on and was and new in h: s.soon(1.5, k, TRIG(1)); o.append((k, TRIG(0)))      # it was on for somebody else, the newcomer needs the step from off to on
            elif on != was: s.wire[k] = on; o.append((k, TRIG(int(on))))
        return o
    def k_triggers(s, key, st, first): return 0x8080040E, struct.pack("<8si", ref(st["volume"]), st["state"])
    def k_monitor(s, key, st, first): return (0x808006EB, struct.pack("<8si", ref(st["filter"]), s.up(key))) if st["filter"] else None
    def k_safezone(s, key, st, first): return (0x80800671, struct.pack("<8si", ref(st["filter"]), s.up(key))) if st["filter"] else None
    def k_hopon(s, key, st, first):
        f = st["filter"]; had = s.filters.get(key); keep = f or (had if key[0] == 0xFC0E45A3 or "hold" in OLD else None); s.filters[key] = f or had; b = bytearray(96)      # off lets the filter go, or a boss stays unhurt behind it (Project Tiger, Sepiks, 3 Nov 2026); only the Ghost's lamp of the first mission keeps it
        if not f and not had: return None
        if key[0] == 0xFC0E45A3 or "sequence" in OLD: b[0] = bool(f); put(b, 4, "i", s.up(key))      # "on", and a number that rises: for the Ghost's lamp of the first mission only, where it was tried. In the recordings of the real servers no other has them (Project Tiger, script_host/mod.rs, HOP_BODIES_ENV); with them the Undying Mind fell dead 0.12 s after her spawn-in effect was put on her, and in nine tries only then (30 Dec 2026)
        put(b, 8, "8sI", ref(keep), 0xFFFFFFFF); return 0x8080065C, bytes(b)
    def k_filter(s, key, st, first):
        s.gated.pop(key, None); l = []; r = []; on = True
        for p in st["preds"]:      # "remove" takes out again what was put in: Primus stayed unhurt behind the filter he had been taken from
            if p.get("off"): l = [q for q in l if q.get("item") != p["item"]]
            else: l.append(p)
        if st["preds"] and not l: return 0x80800750, bytes(400)      # all of them taken out: nobody. A filter in which nothing was ever put is everybody, as before
        for p in l:
            t = p["t"]
            if t in ("squad", "slot"): r.append((0x8080091D if p["item"][1] == 2 else 0x808006E5, ref(p["item"])))
            elif t == "players": r += [(0x808005F2, ref(k)) for i in p["v"] if (k := s.players(i))] or [(0, b"")]
            elif t == "effect": r.append((0x80800623, struct.pack("<I", p["v"])))
            elif t == "flag": s.gated[key] = (p["v"], st); on = p["v"] in s.flags
            elif t == "kind": r += [(0x808006E5, ref(k)) for k in s.kinds(p["v"])]
        r = [x for x in dict.fromkeys(r) if x[0]] if any(x[0] for x in r) else [] if not r else None
        b = bytearray(400)
        if r is None or not on: return 0x80800750, bytes(b)      # nobody
        if not r: r = [(0x808008F2, b"")]      # everybody
        put(b, 0, "I", len(r[:8]))
        for i, (t, x) in enumerate(r[:8]): o = 16 + 48 * i; put(b, o, "I", t); b[o + 20:o + 20 + len(x)] = x
        return 0x80800750, bytes(b)
    players = staticmethod(lambda seat: None)      # seat -> the key of its player's record; the place says it
    def kinds(s, h): return [k for k, r in s.rows.items() if k[1] == 1 and h in (r.names or ())][:8]
    def flag(s, f, on): (s.flags.add if on else s.flags.discard)(f); return [x for k, (g, st) in list(s.gated.items()) if g == f for x in s.one("filter", k, st)]
    def k_machine(s, key, st, first):
        n = len(st["cues"]), (st["cues"] or [0])[-1]; new = st["cues"] and s.cues.get(key) != n; s.cues[key] = n
        if st["name"] is None and not new: return None
        b = bytearray(48); put(b, 0, "IIi", st["name"] or EMPTY, COMPLETE if st["name"] is not None and not new and "scene" not in OLD else EMPTY, s.up(key))      # without a cue a scene is told to play to its end, else the enemy stands in it and never fights (Project Tiger: three of three recorded missions carry it)
        for i in range(4): put(b, 16 + 8 * i, "II", EMPTY, EMPTY)
        if new: put(b, 12, "i", 1); put(b, 16, "II", EMPTY, n[1])
        return 0x80800556, bytes(b)
    def clear(s, kind, key):
        """A record put back as if never touched."""
        s.sent.pop(key, None)
        if kind == "trigger": return s.one(kind, key, dict(enabled=True))
        if kind == "goal": return s.one(kind, key, dict(stage=0, progress=None, timer=None, area=None, markers=[], nav=None))
        if kind == "hopon": return s.one(kind, key, dict(filter=None))
        if kind == "timer": return s.one(kind, key, dict(running=None))
        if kind == "filter": return s.one(kind, key, dict(preds=[]))
        if kind == "film": return s.one(kind, key, dict(playing=None))
        return []
