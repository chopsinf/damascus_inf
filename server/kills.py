# SPDX-License-Identifier: GPL-2.0-or-later
"""Experience for every fallen enemy, at once: in missions, strikes and on patrol (D1_KILLXP). The Crucible has rules of its own and never comes here.
  how much    data/killxp.tsv by the kind that the game's own event names (data/killunits.tsv, tools/killunits.py)
  for whom    whoever made the kill and everybody of the same fireteam in the same part of the map, each by the own level; a stranger gets nothing, and raids give nothing for enemies (Project Tiger, xp_feed.rs and xp-rules.yaml, measured in retail; GPL-2.0-or-later)
  by level    an enemy above you: a tenth more for each level, by the exact fraction of a level, a fifth at most, rounded down. So the real servers paid all 460 kills and mission ends of three recordings (June and July 2026, on the PS3 servers, whose version stands at July 2016, build 51539; Ad Astra; lovingly, Jim). Below you: Tiger's measured table; there the recordings say too little
  where to    career.learn(): character, the subclass one wears, and with D1_RECORD the experience of this activity, all in one change
Whoever runs the place gathers what fell in half a second and tells it once; each player's own server writes it down and sends it with its next change, at most one in 1.2 seconds (bap.py)."""
import base64, json, math, os, struct, threading, time
import objects
ON = os.environ.get("D1_KILLXP") == "1"; GATHER, MANY, TWICE = .5, 60, 2.0      # seconds; so many in one message; the same death told by two consoles comes within that
BELOW = (100, 100, 94, 86, 73.6, 63.1, 56.8, 48.2, 37.7, 28.5, 25)      # percent for somebody 0, 1, 2 .. levels above it
COUNT, TOLD, LOCK, SAID = [0], set(), threading.Lock(), set()
HANDS = {0xA3B5012E: 6, 0x2EE2104F: 7, 0xC7803293: 8}      # events that come with a kill by the primary, special and heavy gun (mission.HOW; seen in every one of the 20 kills of a flight on 31 Dec 2026). Those by grenade, melee and super have others, and there no gun learns
def why(log, x):
    """Why somebody gets nothing, once for each reason."""
    if x not in SAID: SAID.add(x); log(f"   KILLS: nothing given: {x}")
def table(name, make):
    def read():
        with open(os.path.join(objects.HERE, "data", name), encoding="utf-8") as f: return make([l.rstrip("\n").split("\t") for l in f if l[:1] not in "#\n"][1:])
    read.__name__ = name
    try: return objects.once(os.path.join(objects.HERE, "data", name), read)
    except (OSError, ValueError, IndexError): return {}
def worths(): return table("killxp.tsv", lambda l: {r[0]: (int(r[1]), int(r[2])) for r in l})
def kinds(): return table("killunits.tsv", lambda l: {int(h, 16): {k for a, k in l if a == h} for h in {r[0] for r in l}})
def on(): return ON and objects.ESTATE and bool(worths()) and bool(kinds())
def worth(events):
    """(experience, is it never cut) for one enemy, by the events that came with its fall; None: no event says what it was."""
    import engrams
    w = worths(); k = set().union(*(kinds().get(e, ()) for e in events)); named = [w[x] for x in k if x in w and x != "enemy"]
    if not k: return None
    x = max(named) if named else w["enemy"]; rank = engrams.rank(events)
    return x if not x[0] or rank not in ("major", "ultra") else max(x, w[rank])      # a vehicle stays at nothing: its driver counts
def share(level, enemy):
    """What part of it somebody of this level gets."""
    return 1 + .1 * min(2, enemy - level) if enemy > level else BELOW[min(10, int(level) - enemy)] / 100
def exact(player):
    """One's level with its fraction; from 40 on Light counts, as the game itself puts it into levels."""
    import story
    n, l = (player.slots[player.at].get("grown", 0) if player.novice() else 1 << 30), 0
    for c in story.steps(117):
        if n < c: return max(l + n / c, story.tenths(player.light()) / 10)
        n -= c; l += 1
    return max(40.0, story.tenths(player.light()) / 10)
def cut(xp, whole, level, enemy): return xp if whole and level >= enemy else math.floor(xp * share(level, enemy) + 1e-9)
# ---- whoever runs the place
def ident(h): return bytes(h.join[0x20:0x28])
def person(h):
    import near
    return (int.from_bytes(ident(h), "little") - near.ACCOUNT >> 32) + 1
def circle(place, killer):
    """Whose kill it is too. A mission, a strike: everybody in it came as one fireteam. On patrol there are strangers."""
    import near, openworld
    part = lambda h: None if (a := place.area(h)) is None else a >> 3; here = part(killer); o = [h for h in place.seats.values() if h is killer or None in (here, part(h)) or part(h) == here]      # only two known, different parts divide them (Project Tiger)
    if not isinstance(place, openworld.Patrol): return o
    t = near.teams(); mine = t.get(person(killer)); return [h for h in o if h is killer or mine and t.get(person(h)) == mine]
def heard(place, host, events, b):
    """A kill of an enemy, told by any console: the one that moves the enemies tells those of others too."""
    import payout, prey, schema
    if not on() and not prey.on(): return
    if (x := schema.kill(b)) is None: return why(place.log, "a report nobody can read")
    if x[0] is None: return why(place.log, "the report names nobody who did it")
    act = getattr(getattr(host, "match", None), "index", 0) or getattr(place, "index", 0)
    killer = next((h for h in place.seats.values() if x[0] in (bytes(h.join[0x28:0x30]), bytes(h.join[0x28:0x30][::-1]))), None); now, mark = time.time(), b[13:]
    if killer is None: return why(place.log, f"nobody here is {x[0].hex()}")
    with LOCK:
        s = place.__dict__.setdefault("felled_", dict(told=[], due={}, prey={}, clock=None)); s["told"] = [t for t in s["told"] if now - t[0] < TWICE]
        if any(t[1] == mark and t[2] != host.seat for t in s["told"]): return
        s["told"].append((now, mark, host.seat))
        if prey.on(): s["prey"].setdefault(ident(killer), []).append([round(now, 1), *prey.told(events), *(["in=" + l] if (l := prey.lands().get(getattr(place, "world", None))) else [])])      # one's own kills only
        if on() and (w := paid(place, act, events)):
            gun = next((g for e, g in HANDS.items() if e in events), None)
            for h in circle(place, killer): s["due"].setdefault(ident(h), []).append([*w, gun] if gun and h is killer else list(w))      # only who made the kill learns with the gun
        if s["clock"] is None and (s["due"] or s["prey"]): s["clock"] = threading.Timer(GATHER, tell, (place, act)); s["clock"].daemon = True; s["clock"].start()
def died(place, host, b):
    """One of the players fell: whoever carries a bounty that asks to stay alive begins again (prey.py)."""
    import prey, schema
    if not prey.on() or (x := schema.kill(b)) is None or x[1] is None: return
    who = next((h for h in place.seats.values() if x[1] in (bytes(h.join[0x28:0x30]), bytes(h.join[0x28:0x30][::-1]))), None); act = getattr(getattr(host, "match", None), "index", 0) or getattr(place, "index", 0)
    if who is None: return
    with LOCK:
        s = place.__dict__.setdefault("felled_", dict(told=[], due={}, prey={}, clock=None)); s["prey"].setdefault(ident(who), []).append([round(time.time(), 1), "died"])
        if s["clock"] is None: s["clock"] = threading.Timer(GATHER, tell, (place, act)); s["clock"].daemon = True; s["clock"].start()
# ---- the medals of the SIVA strikes (D1_MEDALS)
MEDALS_ON = os.environ.get("D1_MEDALS") == "1"
# The game gives these by itself, in every mission and strike, and tells it as an event of its own (kind 20); its text table 0x80aadc56 names each under the event's own number. 311 of them stood in our flights' logs of December 2026, and the kill beside each fits its name (three, six and nine quick ones with that kind of gun; melee; grenade)
MEDALS = {0x42bdc4ee: "primary_streak", 0xe3229dd8: "primary_spree", 0x45a77331: "primary_rampage", 0x961c5995: "special_streak", 0x8e5443e7: "special_spree", 0x5c95e3d0: "special_rampage", 0x4e944c8d: "heavy_streak", 0x9b6cf2df: "heavy_spree", 0x6adef468: "heavy_rampage",
          0xb86d16ba: "explosive_streak", 0x3f96396f: "takedown", 0xf0f0ee15: "cycle_of_light", 0xcc702a0a: "concentrated_fire",
          # one for each Super. Seen with a Super: the first only; the others stand beside it in the game's own list, each named after one
          0x1aa18709: "super", 0xe70d0239: "super", 0x34d762d6: "super", 0xfd333b31: "super", 0x37d9cc66: "super", 0x8abc4ad8: "super", 0x4345d1bb: "super", 0x479c7631: "super"}
MORE = {0x82862244: "explosive"}      # medals too, but no card asks for them: only the page counts them
SIVA = 425, 505      # the lists "SIVA Crisis" and "SIVA Crisis Heroic"
def crisis(place): import strikelist; return getattr(place, "index", 0) in {a for l in SIVA for a in strikelist.LISTS.get(l, ())}
# ---- the page with "Medals" and "Team Score". Which list of columns a page has hangs on the kind of the activity (the game's table 0x80b1a06e): 0x8d8d4498, the strikes of SIVA Crisis and its Heroic, has 0x80aa8a21, 0x148adb33, the Nightfalls of Rise of Iron, 0x80aa8a22. Every other mission and strike has 23 numbers in the order of mission.py
CRISIS = frozenset((425, 427, 430, *range(433, 456, 2), *range(505, 520), 556, 559, 562, 567, 568, 569)); NIGHTFALL = frozenset((*range(483, 505), 564, 565, 566, *range(627, 652)))
MEDAL = 23      # our own number for the medals, behind the 23 of mission.py
def columns(index):
    """(how many numbers a row has, {its place in the row: our number}) by the game's own list; None: the usual one. Nobody tells what the game's servers gave points for, so "Team Score" (9), "Time Bonus" (10) and "Score" (11) stay 0."""
    if index in CRISIS: return 14, {6: MEDAL, 7: 0, 8: 1, 12: 22}
    if index in NIGHTFALL: return 14, {7: 0, 8: 1, 12: 22}      # shows Kills, Time Bonus, Team Score; no medals (its own place for them is there, but not on the page)
def won(place, h):
    d = place.__dict__.setdefault("did_", {}).setdefault(ident(h), {}); d[MEDAL] = d.get(MEDAL, 0) + 1; place.due_score = getattr(place, "due_score", 0) or time.time()
def medals_on(): import prey; return MEDALS_ON and prey.on()
def give(place, h, medal, word="medal="):
    with LOCK:
        s = place.__dict__.setdefault("felled_", dict(told=[], due={}, prey={}, clock=None)); s["prey"].setdefault(ident(h), []).append([round(time.time(), 1), word + medal])
        if s["clock"] is None: s["clock"] = threading.Timer(GATHER, tell, (place, getattr(place, "index", 0))); s["clock"].daemon = True; s["clock"].start()
def medal(place, host, names, b):
    """A console tells of a medal. It belongs to the player the message names (layout 0x80800854; all 396 in our logs fit it to the last bit), whoever tells it, and once if two tell it."""
    import schema
    l = [w for x in names if x[:2] == "0x" and (w := MEDALS.get(int(x, 16)) or MORE.get(int(x, 16)))] if medals_on() and getattr(place, "index", 0) in CRISIS else []
    if not l: return
    try: who = bytes(schema.decode(0x80800854, b)[0][0x18:0x20])
    except (schema.Unknown, KeyError): return why(place.log, "a medal nobody can read")
    h = next((h for h in place.seats.values() if who in (bytes(h.join[0x28:0x30]), bytes(h.join[0x28:0x30][::-1]))), None)
    if h is None: return why(place.log, f"a medal for {who.hex()}, who is not here")
    now = time.time()
    with LOCK: s = place.__dict__.setdefault("medals_", []); s[:] = [t for t in s if now - t[0] < TWICE]; new = [w for w in l if not any(t[1] == who and t[2] == w and t[3] != host.seat for t in s)]; s += [(now, who, w, host.seat) for w in new]
    for w in new: won(place, h); w in MORE.values() or not crisis(place) or give(place, h, w)      # a card counts in the two playlists only, the page wherever it has the column
# ---- orbs of Light (D1_ORBS): one event for each of the nine Supers. The game's own scoreboards add 1 to "orbs created" of the player the event names for each of them (their scoring rules, 0x80aa3d96 and the others), whatever number stands beside it (1 in most of 580, now and then 2 or 4). It comes one to three seconds after one's own kill with a Super, also when one is alone and nobody could pick an orb up, and in all 580 the console told it of its own player
ORBS_ON = os.environ.get("D1_ORBS") == "1"; ORBS = {"0xfc5bbb64", "0x38cec8ef", "0x0fcf1d52", "0xd551a61d", "0xec5b3038", "0xea3db6a3", "0x99807d46", "0xbe97a561", "0xa9cc7e6c"}
def orb(place, host, names, b):
    import prey, schema
    if not ORBS_ON or not prey.on() or not ORBS & set(names): return
    try: m = bytes(schema.decode(0x808002EF, b)[0])
    except (schema.Unknown, KeyError): return why(place.log, "an orb nobody can read")
    if m[0x18:0x20] in (bytes(host.join[0x28:0x30]), bytes(host.join[0x28:0x30][::-1])): give(place, host, "orb", "")      # each console tells of its own only
def ended(place):
    """The two that hang on the whole strike, when it is done: Indestructible, for who never fell; Brutal Efficiency, 150 enemies by the fireteam together (so the game says of that medal). The scoreboard's own count."""
    if not medals_on() or not crisis(place): return
    did = place.__dict__.get("did_", {}); all_ = sum(x.get(0, 0) for x in did.values())
    for h in list(place.seats.values()):
        if not did.get(ident(h), {}).get(22): won(place, h); give(place, h, "indestructible")
        if all_ >= 150: won(place, h); give(place, h, "brutal_efficiency")
def paid(place, act, events):
    """What such a kill is worth here, or None."""
    import payout
    if (payout.lists().get(act) or ("raid",))[0] == "raid": return why(place.log, f"activity {act} is a raid or not in the list")
    if (w := worth(events)) is None or not w[0]: return why(place.log, "no event says what it was, or it is worth nothing: " + " ".join(f"{e:08x}" for e in events))
    return w
def tell(place, act):
    try: tell_(place, act)
    except Exception: import traceback; place.log("   KILLS: went wrong: " + " | ".join(traceback.format_exc().splitlines()[-5:]))      # a timer's error is seen by nobody
def tell_(place, act):
    import mission, near
    with LOCK: s = place.felled_; due, s["due"], how, s["prey"], s["clock"] = s["due"], {}, s["prey"], {}, None
    for who in {**due, **how}:
        l, y = due.get(who, []), how.get(who, [])
        for i in range(0, max(len(l), len(y)), MANY):
            COUNT[0] += 1; q = base64.urlsafe_b64encode(json.dumps(dict(what="felled", act=getattr(place, "index", 0) or 8, at=act, id=f"{near.ME}-{place.start:.0f}-k{COUNT[0]}", who=[who[::-1].hex()], got=l[i:i + MANY], how=y[i:i + MANY])).encode()).decode(); mission.hear(q, place.log); list(near.others(f"mission?{q}"))
# ---- each player's own server
def felled(t, m, i, log):
    """Once for each number, and only amounts that stand in the table."""
    import career, payout, prey, stats, story
    if i in TOLD: return
    if prey.on() and m.get("how") and stats.ours() and t.player.slots:      # bounties and quests (prey.py)
        l = m["how"]
        if type(l) is not list or len(l) > MANY or not all(type(x) is list and 0 < len(x) < 12 and type(x[0]) in (int, float) and all(type(w) is str and prey.KNOWN.fullmatch(w) for w in x[1:]) for x in l): why(log, "words that stand in no table")
        else:
            with t.player.lock: t.waiting = prey.fell(t.player, l, log) or t.waiting
        if not m.get("got"): TOLD.add(i); return
    got, w, p = m.get("got"), set(worths().values()), t.player; row = payout.lists().get(m.get("at") if type(m.get("at")) is int else -1)
    if not on() or i in TOLD: return
    if not stats.ours(): return why(log, "this copy has no career")
    if not row or row[0] == "raid" or not p.slots: return why(log, f"no such activity ({m.get('at')}) or no character")
    if type(got) is not list or not 0 < len(got) <= MANY or not all(type(x) is list and (len(x) == 2 or len(x) == 3 and x[2] in HANDS.values()) and tuple(x[:2]) in w for x in got): return why(log, "amounts that stand in no table")
    TOLD.add(i)
    with p.lock:
        n, was, up = 0, story.level(p) if p.novice() else 40, []
        for xp, _, *gun in got: up += p.feed(xp, gun)      # gear takes the whole of it, not the share for the level (Project Tiger, measured; and in recordings of July 2026 the character got 21 or 37 where each thing got 20 or 35, and the end of a mission gave things nothing: Ad Astra; lovingly, Jim)
        if up: log("   KILLS: " + ", ".join(f"{objects.called(h)} reached step {b}" for h, _, b in up))
        for xp, whole, *_ in got: k = cut(xp, whole, exact(p), row[1]); n += k; k and career.learn(p, k)
        if p.novice() and (now := story.level(p)) != was: import jobs; jobs.event(p, "level", now, log); log(f"   KILLS: level {now}")
        p.save()
    if n: t.waiting = True; x = p.slots[p.at]; e = (p.__dict__.get("rec") or {}).get("xp"); log(f"   KILLS: {len(got)} fallen, {n} experience" + (f"; now {x.get('grown', 0)}" if p.novice() else "") + (f", {e} in this activity" if e is not None else ""))
