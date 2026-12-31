# SPDX-License-Identifier: GPL-2.0-or-later
"""Who plays with whom on a star: a host without a game (mac/host.py) with many people on it, of whom not all belong together. Runs only in the star's own server (near.no_game()); everybody else asks it (near.py "lineup", lineup.view()).
A group is a match that is being gathered: people who search the same list, whole fireteams, as many as the list has room for. Several stand side by side: other lists, or one list with too many people. Who sits in orbit is waited for only by the own fireteam, and GRACE seconds at most.
The bots are one crew and gather in one list at a time (tools/regroup.py): they belong to one group, the first that wants them, until they are in its match; the next group gets them afterwards, or is made of people alone.
In a group everybody finds only those before them (lineup.rank()), so the first one's PC holds the match: whoever brings the bots, otherwise the first who began and whose version can tell the bots how it goes (near.py tale())."""
import threading, time
import near
GRACE, START, SOON, LOST = 45, 40, 6, 8      # seconds: a fireteam waits for one of its own; a group stays together while its match loads; what somebody has just told us counts; somebody who does not answer still counts
LOCK = threading.RLock(); GROUPS = []; PAST = []; TOLD = {}; BOT = [None]
class Group:
    def __init__(s, what): s.what = what; s.people = []; s.began = time.time(); s.last = {}; s.since = {}; s.closed = False; s.lead = 0; s.bots = (); s.way = 'both'; s.need = 2; s.seen = set(); s.away = {}; s.full = False      # last: when they were last seen to search; since: when they came in; closed: its match has begun; seen: lineup.choose(); away: which of its bots are in another match, since when; full: all its bots have been in its match
def shared(): import activity; return activity.lists()
def alone(): import activity; return activity.private()
def number(x, base=10):
    try: return int(x, base)
    except (TypeError, ValueError): return 0
def heard(n):
    """(list, state) of a person: the list only while they search it."""
    u = lambda k: near.UP.get(k, {}).get(n, b"").decode(errors="replace"); t = TOLD.get(n)
    if t and time.time() - t[1] < SOON: return t[0], "searching"
    sought = number(u("sought"), 16); ago = number(u("since")) if u("since").isdigit() else 1e9; seek = number(u("seek"), 16) if u("seek") not in ("none", "loading") else 0; state = u("doing").partition(" ")[0]
    if n in near.UP["old"]: return (sought, "searching") if sought in shared() and ago < 300 else (0, "orbit")      # cannot say what it does at this moment
    if sought in alone() and (not near.party().get("carrier") or n in (near.party()["carrier"], *near.party().get("carriers", ()))) and (state != "orbit" or ago < 600): return sought, "searching"      # a private match, from the moment it is opened to its end: the bots stay
    if seek in shared(): return seek, "searching"
    if state != "match" and sought in shared() and ago < SOON: return sought, "searching"      # its game has asked for the settings and is not in the search yet
    return 0, state or ("orbit" if u("seek") == "none" else "menu")
def mates(n): t = near.teams(); return [m for m in t if m != n and t[m] and t[m] == t.get(n)]
def room(what):
    import lineup; p = alone().get(what); return 12 if what in lineup.ROOMY or p and not any(x in p for x in lineup.SMALL) else 6
def here(): p = near.party(); return {n for n in tuple(near.UP["copies"]) if n in near.PEOPLE and n in p["there"] and n != near.ME} | {n for n, t in list(CALLED.items()) if time.time() - t < SOON}      # who has just asked is there, though our own look has not seen them yet
def crew(): import lineup; p = near.party(); return [b for b in lineup.BOTS if b in near.UP["copies"] and b in near.copies() or b in p["expect"]]
def turn():
    """Look at everybody once more."""
    with LOCK:
        now = time.time(); there = here(); said = {n: heard(n) for n in there}
        for g in GROUPS:
            def stays(n):
                if n not in there: return now - g.last.get(n, 0) < LOST
                what, state = said[n]
                if what == g.what: g.last[n] = now; return True
                if state == "match" and now - g.last.get(n, 0) < START: g.closed = True; return True
                if n in g.last: return not what and now - g.last[n] < 3                          # between two states of the game
                return not what and state != "match" and now - g.since[n] < GRACE and any(said.get(m, (0,))[0] == g.what for m in mates(n))
            g.ever = set(g.people); g.people = [n for n in g.people if stays(n)]
        gone = [g for g in GROUPS if not any(n in g.last for n in g.people)]
        GROUPS[:] = [g for g in GROUPS if any(n in g.last for n in g.people)]; PAST[:] = [x for x in PAST if now - x[0] < 30] + [(now, g.ever, g) for g in gone if g.bots and not g.closed]; taken = {n for g in GROUPS for n in g.people}
        def put(g, l): g.people += l; g.since.update(dict.fromkeys(l, now)); [g.last.setdefault(n, now) for n in l if said[n][0] == g.what]; taken.update(l)
        for n in sorted((n for n in there if said[n][0]), key=lambda n: (-number(near.UP.get("since", {}).get(n)) if n not in TOLD else 0, n)):
            if n in taken: continue
            what = said[n][0]; own = mates(n); unit = [n, *(m for m in own if m in there and m not in taken and (said[m][0] == what or not said[m][0] and said[m][1] != "match"))]; l = [g for g in GROUPS if g.what == what and not g.closed]
            g = next((g for g in l if any(m in g.people for m in own) and len(g.people) + len(unit) <= room(what)), None) or next((g for g in l if what in shared() and len(g.people) + len(unit) <= room(what)), None)
            if not g:
                g = Group(what); GROUPS.append(g); old = next((x for x in reversed(PAST) if x[2].what == what and n in x[1]), None)
                if old: inherit(g, old[2]); PAST.remove(old)      # one look that missed them is no new search: the same bots
            put(g, unit)
        for g in list(GROUPS):      # two half-full ones of the same list become one
            for o in GROUPS[:GROUPS.index(g)]:
                if o.what == g.what and g.what in shared() and not o.closed and not g.closed and len(o.people) + len(g.people) <= room(g.what): o.people += g.people; o.last |= g.last; o.since |= g.since; o.bots or inherit(o, g); BOT[0] = o if BOT[0] is g else BOT[0]; GROUPS.remove(g); break
        [order(g) for g in GROUPS]; share(); return GROUPS
def inherit(g, o): g.bots, g.seen, g.away = o.bots, o.seen, o.away
def order(g):
    """The one whose PC holds the match first."""
    old = near.UP["old"]; l = [n for n in g.people if n in g.last]; c = near.party().get("carrier")
    if not g.closed: g.lead = c if c in l else g.lead if g.lead in l and g.lead not in old else next((n for n in l if n not in old), g.lead if g.lead in l else l[0] if l else 0)
    g.people.sort(key=lambda n: (n != g.lead, n not in g.last))
def share():
    """Who gets the bots, and how many each group waits for."""
    old = near.UP["old"]; all_ = crew(); busy = {b for b in all_ if near.UP.get("doing", {}).get(b, b"").startswith(b"match")}; open_ = [g for g in GROUPS if not g.closed]
    for g in GROUPS: g.way = way(g)
    for g in GROUPS: g.full = g.full or g.closed and not set(g.bots) & set(all_) - busy
    loading = next((g for g in GROUPS if g.closed and not g.full), None)                 # its match has begun and they are on their way into it: nobody calls them away. Once: those who come out of it again are free
    wants = [g for g in open_ if g.way != "off" and g.lead not in old and len(g.people) < room(g.what)]      # held by a version that cannot tell the bots how it goes: without them
    BOT[0] = loading or (BOT[0] if BOT[0] in wants else min(wants, key=lambda g: g.began, default=None))
    for g in GROUPS:
        if g.closed: continue
        g.away = {b: g.away.get(b, time.time()) for b in busy if b in g.bots or b in g.away}; mine = {b for b in g.bots if b not in g.away or time.time() - g.away[b] < START}
        free = [b for b in all_ if b not in busy or b in mine]; free += [b for b in soon(busy) if b not in free and b not in g.away]; g.need, g.bots = seats(g, free if g is BOT[0] else [])
    near.LED[0] = BOT[0].lead if BOT[0] else 0; near.SOUGHT[:] = (BOT[0].what, BOT[0].began) if BOT[0] else (0, 0.0)
def soon(busy):
    """Bots who are still in a match that every person has left: they are free in some seconds (tools/regroup.py strand()). The game is told once how many to wait for, when its search begins, so they count from then on; otherwise somebody with five bots began one against two."""
    d = near.UP.get("doing", {}); l = here(); old = near.UP["old"]
    if any(n in old or n not in d for n in l): return []
    on = {d[n] for n in l if heard(n)[1] == "match"}; tied = {b for g in GROUPS if g.closed for b in g.bots}
    return [] if any(number(x.decode().partition(" ")[2], 16) in alone() for x in on) else sorted(b for b in busy if d[b] not in on and b not in tied)      # in a private match they stand under the list they came from
def way(g):
    """The bots modifier: what the fireteam chose whose match it is. Fireteams that do not know each other: both sides alike, or none if nobody wants any."""
    t = near.teams(); units = {t.get(n) or n for n in g.people}; said = near.UP.get("way", {}); get = lambda n: (said.get(n) or b"").decode(errors="replace"); l = [get(u) or get(g.lead) for u in units] if len(units) > 1 else [get(t.get(g.lead) or g.lead) or get(g.lead)]
    l = [w if w in ("both", "enemy", "mine", "off") else "" for w in l]; w = l[0] if len(l) == 1 else "off" if all(w == "off" for w in l) else "both"; return w or "both"
def seats(g, free):
    """(players it waits for, its bots). As many on one side as on the other."""
    n = len(g.people); m = 6 if room(g.what) == 12 and n + len(free) > 6 else 3; k = {"both": 2 * m - n, "enemy": m, "mine": m - 1, "off": 0}[g.way]; k = max(0, min(k, 2 * m - n, len(free)))
    if g.way == "both" and k and (n + k) % 2: k -= 1
    if n > 1 and not k and near.os.environ.get("D1_FIRETEAM") == "1" and g.what not in alone():      # one real fireteam and nobody else: the game does not tear it apart and begins nothing without an opponent (seen 28 Dec 2026), so say that somebody is missing
        t = near.teams()
        if len({t.get(x) or x for x in g.people}) == 1: return n + 1, ()
    import lineup; return max(2, n + k, m + 1 if g.way == "mine" and free else 0), lineup.choose(g, free, k)
def group(n): return next((g for g in GROUPS if n in g.people), None)
def fresh(n):
    """Somebody with an older version asks for the settings of a search, or who offers one: what they search we have to ask them ourselves, once a second at most."""
    if n not in near.UP.get("doing", {}) and time.time() - ASKED.get(n, 0) > 1:
        ASKED[n] = time.time(); a, b = near.ask(n, "sought?own"), near.ask(n, "since")
        if a and b and b.isdigit() and len(b) < 12 and number(a, 16) in shared(): near.UP["sought"][n], near.UP["since"][n] = a, b; turn()
ASKED, CALLED = {}, {}
def answer(n, query):
    """near.py "lineup". n: whose line it came over, 0 for this computer itself (its own bots). -> way, players, bots who take part, all bots; for who asks with a query also the people in their order, how many of the group search at this moment, and its fireteams."""
    import lineup; far = n and query != "bots" and n not in near.HELP
    if far and n in near.PEOPLE: CALLED[n] = time.time()
    if far:
        if number(query, 16) in shared(): TOLD[n] = number(query, 16), time.time(); near.UP["old"].discard(n)
        else: fresh(n)
    with LOCK:
        far and turn(); g = group(n) if far else BOT[0] or next((g for g in GROUPS if g.lead not in near.UP["old"]), None) or next(iter(GROUPS), None)
        if not g:
            if far: c = (max(2, 1 + len(mates(n))), ()); w = "both"; l = [n]
            else: w = lineup.way(); c = lineup.cast(w); w = w or "both"; l = []
            if not c: return b"none"
        else: w, c, l = g.way, (g.need, g.bots), g.people
        o = f"{w} {c[0]} {','.join(map(str, c[1])) or '-'} {','.join(map(str, lineup.BOTS))}"
        if query: have = sum(1 for x in l if g and heard(x)[0] == g.what) + sum(1 for b in c[1] if g and number(near.UP.get("seek", {}).get(b), 16) == g.what); t = near.teams(); s = {}; [s.setdefault(t.get(x) or x, []).append(str(x)) for x in l]; o += f" {','.join(map(str, l)) or '-'} {have} {','.join('+'.join(x) for x in s.values()) or '-'}"
        return o.encode()
def ads(n):
    """The group of whoever is first in the asker's, under our number: a version from before looks at the host's first and at nobody's with a higher number than its own."""
    fresh(n)
    with LOCK: g = group(n); c = g.lead if g else 0 if GROUPS else near.party().get("carrier")
    return [dict(x, id=i) for i, x in enumerate(near.checked(c, near.ask(c, "ads", .7) or b"[]"))] if c and c != n else []
def people():
    """For tools/party.py: what everybody is doing, in words."""
    import lineup, activity; o = {}
    for n in here():
        what, state = heard(n); at = number(near.UP.get("doing", {}).get(n, b"").decode(errors="replace").partition(" ")[2], 16); name = activity.named(what or at)
        o[n] = f"{state} {name}".strip() if state in ("searching", "match") else state if state in ("orbit", "tower", "menu") else "orbit"
    return o
