# SPDX-License-Identifier: GPL-2.0-or-later
"""Matchmaking and the Activity Host: what the game asks after Launch. Layouts from the reference project (ps4/design/activity-host.md,
crates/d1-bap, GPL-2.0-or-later); this is a rewrite. bap.py loads this file again whenever it changes, so answers can be tried while the game runs."""
import importlib, json, os, struct, time
import near, schema, match, beyond, host
import lineup
for m in (schema, match, beyond, host): importlib.reload(m)   # this file is loaded again when it changes, and these with it
for g in host.GAMES.values():                             # a running match goes on with the new code
    g.__class__ = beyond.kind(g) or (match.Place if isinstance(g, match.Place) or type(g).__name__ == "Place" else match.Game); g.__dict__.setdefault("roster", 0); g.__dict__.setdefault("spare", 6000); g.__dict__.setdefault("held", {}); g.__dict__.setdefault("gone", {}); g.__dict__.setdefault("holder", min(g.seats, default=None)); g.__dict__.setdefault("down", {n for n, x in g.stats.items() if x["deaths"]} if g.rule.get("rounds") else set())
    for h in g.seats.values(): h.__class__ = host.Host; h.seen = getattr(h, "seen", {}); h.shown = getattr(h, "shown", {}); h.knows = getattr(h, "knows", g.roster)
HERE = os.path.dirname(os.path.abspath(__file__)); HOST_ID = near.HOST_ID; PORT = 3075
def vi(n):
    o = b""
    while n > 127: o += bytes([n & 127 | 128]); n >>= 7
    return o + bytes([n])
def msg(fields):
    """Protobuf: [(field, int | float in {"f32": x} | bytes | nested list)]"""
    o = b""
    for f, v in fields:
        if isinstance(v, str): v = int(v, 0)
        if isinstance(v, int): o += vi(f << 3) + vi(v)
        elif isinstance(v, dict): o += vi(f << 3 | 5) + struct.pack("<f", v["f32"])
        else: v = v if isinstance(v, bytes) else msg(v); o += vi(f << 3 | 2) + vi(len(v)) + v
    return o
def read(b, all_=False):
    """{field: first value}, or {field: [values]}."""
    i, o = 0, {}
    def v():
        nonlocal i; r = s = 0
        while True:
            x = b[i]; i += 1; r |= (x & 127) << s; s += 7
            if x < 128: return r
    while i < len(b):
        k = v(); w = k & 7
        if w == 0: x = v()
        elif w == 2: n = v(); x = b[i:i+n]; i += n
        else: n = 4 if w == 5 else 8; x = b[i:i+n]; i += n
        o.setdefault(k >> 3, []).append(x)
    return o if all_ else {k: v[0] for k, v in o.items()}

def private():
    """The private matches' activities, 400 to 423 of the table: each mode once more, launched without a search."""
    if not PRIVATE:
        for l in open(os.path.join(HERE, "data", "activities.tsv"), encoding="utf-8"):
            w = l.split("\t")
            if w[0].isdigit() and 400 <= int(w[0]) <= 423 and pvp(w): PRIVATE[int(w[1], 16)] = w[2]
    return PRIVATE
PRIVATE, LISTS = {}, set()
# Lists and private modes of the Crucible whose kind has no name in the game's texts, so that the table repeats the title there: by the word PVP alone they were left out until 30 Dec 2026, and no bot ever heard of a search in them.
# Iron Banner Rift, Crimson Doubles, Inferno Doubles, Inferno 3v3, Freelance 3v3 and 6v6; Iron Banner's Mayhem Clash, Supremacy and Rift, Inferno 3v3, Freelance 3v3 and 6v6; private: Inferno Rift, Zone Control, Doubles and Elimination
NAMELESS = {107, 115, 119, 121, 123, 124, 353, 354, 355, 362, 364, 365, 409, 415, 420, 423}
def pvp(w): return "PVP" in w[3] or int(w[0]) in NAMELESS
def lists():
    """The Crucible's lists: what somebody can search a match of. Not the Tower, no missions."""
    if not LISTS:
        for l in open(os.path.join(HERE, "data", "activities.tsv"), encoding="utf-8"):
            w = l.split("\t")
            if w[0].isdigit() and not 400 <= int(w[0]) <= 423 and pvp(w): LISTS.add(int(w[1], 16))
    return LISTS
def named(what):
    """What a list or a private match is called."""
    if not NAMES:
        for l in open(os.path.join(HERE, "data", "activities.tsv"), encoding="utf-8"):
            w = l.split("\t")
            if w[0].isdigit() and pvp(w): NAMES[int(w[1], 16)] = ("Private " if 400 <= int(w[0]) <= 423 else "") + w[2]
    return NAMES.get(what, "") if NAMES.get(what) != "-" else ""
NAMES = {}
def few():
    """Fewest players for a match: D1_MIN_PLAYERS, or six while test players are switched on in the F10 menu, otherwise two."""
    c = lineup.tell() if near.PARTY or near.ME == lineup.PERSON or near.ME in lineup.BOTS else None      # with D1_PARTY a guest's too: their game may lead a group, and shim/src/teams.rs reads the file
    if c: return c[0]
    if os.environ.get("D1_MIN_PLAYERS"): return int(os.environ["D1_MIN_PLAYERS"])
    if lineup.of(): return int(near.ask(lineup.of(), "few") or 2)      # a second PC does what the hosting one says
    if lineup.STANDS_IN: return 6
    try:
        with open(os.path.join(os.environ.get("D1_USER") or ".", "bots.txt")) as f: return 6 if int(f.read().strip() or 0) else 2
    except (OSError, ValueError): return 2
TOLD = [""]; WAY = [""]        # the bots modifier when this copy began to gather a group: a group from before a change is not joined
def matchmaking(t, b):
    """0x2a -> 0x2b. Kind 1 search, 2 advertise, 3 take the advertisement back, 4 configuration for an activity. Kind and nonce are echoed."""
    r = read(b); kind, head = r.get(2), [(1, r.get(2, 4)), (2, r.get(3, 0))]
    if kind == 4:
        k = read(r.get(11, b"")); h = k.get(2, 0); near.SOUGHT[:] = k.get(1, 0), time.time(); all_ = json.load(open(os.path.join(HERE, "data", "matchmaking.json"), encoding="utf-8"))["configurations"]
        c = next((c for c in all_ if any(int(x, 16) == h for x in c["content_hashes"])), None) or next(c for c in all_ if c["name"] == "mission")
        t.log(f"   matchmaking settings for activity {k.get(1, 0):#x}, kind of match {h:#x}: the '{c['name']}' ones"); 
        # f4.1: 2 fewest players for a match, 3 seconds to wait for more, 4 seconds between two searches (5), 6 seconds one goes on hosting before joining somebody else (20). The recorded ones want 6 and 30.
        v = lineup.view(); WAY[0] = v[0] if v else ""; n, w = (1, 0) if c["name"] == "social" else (few(), int(os.environ.get("D1_START_WAIT", 3)))      # one is enough for the Tower
        if c["name"] == "social" and near.ME in lineup.BOTS and not os.environ.get("D1_ROAM"): n, w = 12, 60; t.log("   a test player strayed to the Tower: it waits in the search until tools/regroup.py fetches it")      # twice on 27 Dec 2026 copy 4 stood there alone, and the user's match lacked one. D1_ROAM=1: they may go
        one = [(f, {2: n, 3: w, 4: 2, 6: 3}.get(f, v)) for f, v in c["f4"][0][1]]
        t.log(f"   a match may start with {n} player(s) after {w} s"); return msg(head + [(4, [(1, one)] + [tuple(x) for x in c["f4"][1:]])])
    if kind == 1:
        near.PARTY and near.party().get("nogame") and lineup.view(True)                          # on a star somebody may have come into our group just now
        star = lineup.starred()      # who offers a session for this activity (field 5)? Their own words go to the searcher unchanged: connection card and name
        why = {}; all_ = near.adverts(); heard = dict(near.HEARD); l = [a for a in all_ if a["what"] == r.get(5, 0) and a["slot"] == r.get(4, 0) and a["session"]]; [why.setdefault(a["copy"], "another list" if a["what"] != r.get(5, 0) else "another slot" if a["slot"] != r.get(4, 0) else "no session yet") for a in all_]
        def left(l, reason, was): [why.__setitem__(a["copy"], reason) for a in was if a not in l]; return l
        l = left([a for a in l if lineup.rank(a["copy"]) < lineup.rank(near.ME)], "comes after us", l)      # only those below oneself: two who found each other both went on hosting, for up to 20 s; so the lowest number hosts, the user when they play
        if near.PARTY: own = {a["session"] for a in list(near.ADS.values())}; l = left([a for a in l if a["session"] not in own and (not star or a["copy"] in star) and (a["copy"] != lineup.boss() or lineup.boss() == lineup.person())], "our own, or not of our group", l)      # a host without a game only repeats what whoever brings the bots offers (near.py "ads"), for older versions
        ours = (*range(2, 7), *lineup.MORE)
        if near.ME in ours and near.PARTY: l = left([a for a in l if a["copy"] not in ours and (a["copy"] in star[:1] or a["copy"] == lineup.person() or not near.party().get("carrier") or near.ask(a["copy"], "seek") is not None)], "a test player, and so are we", l)      # with a host without a game a match may be held by somebody whose version cannot tell our heads how it goes (tools/crew.py Far)
        elif near.ME in ours and (os.environ.get("D1_WITH") or "1").split(",")[0] == "1": l = left([a for a in l if a["copy"] not in ours], "a test player, and so are we", l)      # the user's test players come to people only: a group of their own took up to 40 s to merge with the user's
        c = lineup.view()
        if c: out = set(c[3]) - set(c[2]); l = left([] if near.ME in out else [a for a in l if a["copy"] not in out and (star or a.get("way", "") == c[0] or near.PARTY and not a.get("way"))], "WE ARE NOT PICKED for this match" if near.ME in out else "not picked, or another choice of bots", l)      # a group begun before the host had friends or bots has no way yet, and the host's friends shall find it; the bots modifier: who does not take part finds nobody and is found by nobody
        # A private match is announced too, but nobody ever searches there: a bot in a search is told of the person's, whatever it searches for, and comes into it as into a running match.
        if near.ME in lineup.BOTS and c and near.ME in c[2]:
            p = [a for a in all_ if a["copy"] == (star[0] if star else lineup.PERSON) and a["what"] in private() and a["session"] and not a["slot"]]
            if p: l = p[-1:]; t.log(f"   the person has a private match open: {PRIVATE[p[-1]['what']]}")
        l.sort(key=lambda a: lineup.rank(a["copy"]))
        found = {a["copy"] for a in l}; told = "; ".join(x for x in ("asked " + (", ".join(map(str, heard)) or "nobody, no other server is up"), "NO ANSWER in time from " + ", ".join(str(n) for n, k in heard.items() if k is None) if None in heard.values() else "", "no offer from " + ", ".join(str(n) for n, k in heard.items() if k == 0) if 0 in heard.values() else "", *(f"left out, {x}: " + ", ".join(str(n) for n in sorted(why) if why[n] == x and n not in found) for x in dict.fromkeys(why.values()) if any(why[n] == x and n not in found for n in why))) if x)
        if told != TOLD[0]: TOLD[0] = told; t.log("   " + told)      # who was asked, who was silent and who was left out, only when that changes
        t.log(f"   matchmaking search for {r.get(5, 0):#x}: " + (", ".join(f"copy {a['copy']}" for a in l) or "nobody found"))
        return msg(head + [(3, [(1, [(1, bytes.fromhex(a["session"])), (2, bytes.fromhex(a["name"])), (3, {"f32": 1.0}), (5, {"f32": 1.0})]) for a in l[:50]] + [(2, 400)])])
    if kind == 2:
        ad = read(r.get(8, b"")); d = read(ad.get(2, b"")); a = ad.get(1) or (near.ME << 32 | next(near.NUMBERS)); [near.ADS.pop(k, None) for k, x in list(near.ADS.items()) if x["what"] != r.get(5, 0)]      # one game searches one list: an offer for another is left over
        near.ADS[a] = {"what": r.get(5, 0), "slot": r.get(4, 0), "session": d.get(2, b"").hex(), "name": d.get(3, b"").hex(), "at": time.time(), "way": WAY[0]}
        t.log(f"   session advertised as {a:#x} for {r.get(5, 0):#x}: {len(d.get(2, b''))} bytes, name {d.get(3, b'')!r}, attributes { {k: v if isinstance(v, int) else v.hex() for k, v in read(d.get(1, b'')).items()} }"); return msg(head + [(5, [(1, a)])])
    if kind == 3: a = read(r.get(9, b"")).get(1); t.log(f"   advert {a or 0:#x} taken back: {bool(near.ADS.pop(a, None))}"); return msg(head + [(5, b"")])
    t.log(f"   matchmaking kind {kind}"); return msg(head)

def skill(t, b):
    """0x22 -> 0x23: everybody's skill for an activity. Asked: 1 activity, 2 players {1 account, 2 character}, 3 bracket. Told: 1 per player {1 account, 2 activity, 3 bracket, 4 value (f32)}."""
    r = read(b, True); a, k = r.get(1, [0])[0], r.get(3, [0])[0]; t.log(f"   skill of {len(r.get(2, []))} player(s): neutral")
    return msg([(1, [(1, read(p).get(1, 0)), (2, a), (3, k), (4, {"f32": 0.0})]) for p in r.get(2, [])])
def start_host(t, b):
    """0x06 -> 0x07: start an Activity Host for a match. The answer names it: 2, id, 128 bytes of text."""
    open(os.path.join(os.environ.get("D1_USER") or ".", "host-request.bin"), "wb").write(b); host.CURRENT[0] = host.Match(b, t.log)
    return struct.pack(">BQ", 2, HOST_ID) + f"{near.HOST}:{PORT}".encode().ljust(128, b"\0")
def find_host(t, b): i = struct.unpack(">Q", b[:8])[0]; n = i & 255 or near.ME; near.HELD[n] = time.time(); t.log(f"   where is host {i:#x}? at copy {n}'s server"); return struct.pack(">Q4BI", i, 127, 0, 0, n, PORT)   # 0x10 -> 0x11
ANSWERS = {0x22: (0x23, skill), 0x2a: (0x2b, matchmaking), 0x06: (0x07, start_host), 0x10: (0x11, find_host)}

def message(t, kind, seq, b, raw):
    """True when handled. t.send(t.reply(kind, seq, body)) answers."""
    if kind in ANSWERS: k, f = ANSWERS[kind]; t.send(t.reply(k, seq, f(t, b))); return True
    if kind == 8: host.message(t, b); return True
    return False
