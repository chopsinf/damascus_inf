# SPDX-License-Identifier: GPL-2.0-or-later
"""The bots modifier of the launch screen (shim/src/pages.rs writes it into lineup.txt beside the person's account): both | enemy | mine | off. Teams of three, or of six (side()).
The person: copy 1, or copy 7 while the first PC only stands in with bots (STAND_IN); D1_PERSON for tests. Every server asks the person's; the one whose game leads the group tells its game with lineup.now (shim/src/teams.rs)."""
import json, os, threading, time
import patient, near
WAYS = ("both", "enemy", "mine", "off"); KEPT = [0.0, ""]; BIG = {0x40cb1b93, 0x8431e527, 0xc60ca719, 0xfef612a9}      # with D1_MORE: Clash and Control, Iron Banner's too, six against six, everything else three against three
ROOMY = BIG | {0x8e631e45, 0x24a4f762, 0xe732d0e4, 0xd7bece61, 0x1bea1631, 0xf8a55282, 0xaf90f1eb, 0x560b24d7, 0x20a98900, 0xe912436f, 0x647253aa, 0xd72b1f06}; SMALL = ("Skirmish", "Elimination", "Salvage", "Doubles", "Trials")      # with a party: the lists with room for six a side (Rift, Supremacy, Zone Control, Mayhem Clash, Combined Arms and both mixes, Iron Banner's Mayhem Clash, Supremacy and Rift, Mayhem and Inferno Supremacy: every list of 343 to 369 whose record in the game says "most players 12", tools/partysize.py; server/data/modes.json); of the private matches all but these
STANDS_IN = bool(os.environ.get("STAND_IN")); FIXED = int(os.environ.get("D1_PERSON") or (7 if STANDS_IN else 1)); FRIENDS = 0 if STANDS_IN else int(os.environ.get("D1_FRIENDS", 0) or 0); GUESTS = near.PEOPLE      # server/numbering.py
BOTS = [int(x) for x in os.environ["D1_BOTS"].split(",")] if os.environ.get("D1_BOTS") else [1, 2, 3, 4, 5] if STANDS_IN else [*near.numbering.BOTS[:5]]
MORE = near.numbering.BOTS[5:None if near.PARTY else near.numbering.EACH]; FULL = bool(os.environ.get("D1_MORE")); BOTS += MORE if FULL or near.PARTY else ()      # six more for the 6v6 lists; tools/bots.py starts them when the person searches one
def boss():
    """Whose server decides about a search: the host's. The same as person(), except when the host is a computer without a game (near.no_game())."""
    return near.party().get("host") or person() if near.PARTY else FIXED
def person():
    """The one who hosts. With D1_PARTY that may change at any time, and be any number. When the host has no game: the guest who brings the bots, and it is their PC the match belongs on: most of those who play are there, and what is told of the match stands in its log."""
    return near.party()["person"] if near.PARTY else FIXED
def __getattr__(n):
    if n == "PERSON": return person()
    raise AttributeError(n)
MATES = set()      # on a star: the people of the group we last searched in
def starred():
    """On a star that sorts people into groups: those of ours, in their order. (): not on one."""
    v = SAID.get(near.ME in BOTS); return v[2][4] if v and v[1] == of() and v[2] and len(v[2]) > 4 and near.PARTY and near.party().get("nogame") else ()
def rank(n):
    """Who finds whom in the search: each finds only those before oneself. The person comes first whatever their number is, so that the match is held on the PC everybody has a line to; the test players come last."""
    if (l := starred()): return l.index(n) if n in l else 100 + n
    return n if not near.PARTY else 0 if n == person() else n + 100 * (n in BOTS)
HOME = f"127.0.{os.environ.get('D1_HOSTNET', '0')}."      # the hosting PC's own; D1_HOSTNET: tools/friendstest.py
NOT_NOW = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "logs", "seq", "more.off"); LISTED = [0.0, 0]      # bots.py says there: no room for them (memory), or they did not come
def roomy():
    """Has what the person searches in, or the private match they have open, room for six a side?"""
    import activity; what = {near.SOUGHT[0] if near.no_game() else 0, *(a["what"] for a in list(near.ADS.values()))} & set(activity.private()); return not any(x in activity.private()[w] for w in what for x in SMALL) if what else near.SOUGHT[0] in ROOMY
def side(n=0):
    """Players on a side in the list the person searches in. With a party there are six only where the mode has room and more than six are here or on the way (n): five bots alone would stand one against five."""
    if near.PARTY: return 6 if n > 6 and roomy() else 3
    if not FULL or os.path.exists(NOT_NOW): return 3
    if near.ME == person(): return 6 if near.SOUGHT[0] in BIG else 3
    if time.time() - LISTED[0] > .8:
        try: LISTED[:] = time.time(), int(near.ask(person(), "sought?own") or b"0", 16)
        except ValueError: LISTED[:] = time.time(), 0
    return 6 if LISTED[1] in BIG else 3
OF = int(os.environ.get("D1_FRIEND_OF") or 0); SAID = {}      # for the bots or not -> when, whom we asked, what they said, for which search
def of():
    """Whose word counts for this copy's search. 0: its own."""
    return (boss() if boss() != near.ME else 0) if near.PARTY else OF if near.ME not in (person(), *BOTS) else 0
def friends():
    """Other people who are here now: the guests whose game runs (tools/bridge.py stands in for them). At least as many as the starter said."""
    if near.NET != HOME and not near.PARTY: return FRIENDS
    near.watch(); return max(FRIENDS, len({n for n in tuple(near.UP["copies"]) if n in GUESTS and n in near.copies()} - {boss(), near.ME}))
GRACE, RECENT = 45, 300      # seconds
def ago(n):
    """Seconds since n's last search began; None: not known, 1e9: never."""
    a = near.UP.get("since", {}).get(n); return None if a is None else 1e9 if a == b"never" else float(a)
def idle(who=None):
    """How many of the friends who are here do not look for a match: none began to in the last five minutes, or they search another list, or (where their server can say it) they search nothing at this moment. Counted only once the person has searched for 45 seconds, so that nobody loses their place for being a little later.
    Without this a friend who sat in orbit kept two seats empty, and the person's search never ended. A kit from before 26 Dec 2026 cannot say and counts as before."""
    me = time.time() - near.SOUGHT[1] if near.ME == boss() and near.SOUGHT[1] else ago(boss())
    if near.NET != HOME and not near.PARTY or me is None or not GRACE < me < 1e8: return 0
    get = lambda k, n: near.UP.get(k, {}).get(n); list_ = f"{near.SOUGHT[0]:x}".encode() if near.ME == boss() else get("sought", boss())
    out = lambda n: (ago(n) or 0) > RECENT and ago(n) > me + 120 or bool(list_ and get("sought", n)) and get("sought", n) not in (b"none", list_) or get("seek", n) == b"none" and (ago(n) or 0) > me + 3
    return sum(out(n) for n in tuple(near.UP["copies"]) if n in GUESTS and n not in (boss(), near.ME) and who in (None, n))
def absent():
    """The person is none of those we may ask: test copies by themselves (tools/farm.py names copy 99). Nobody is counted then who cannot come, and no place kept for them: until 30 Dec 2026 copy 7 and the absent one were two, that left four places for bots, and copy 6 was the bot too many; it searched 37 times and was given nobody. With a party there is always one."""
    return os.environ.get("D1_ABSENT", "1") == "1" and not near.PARTY and not STANDS_IN and person() != near.ME and person() not in near.copies()
def there():
    """Is the person here at all? Nobody plays on a host without a game. While the first PC stands in, friends may play without them."""
    return int(not absent() and not (near.no_game() or near.PARTY and near.party().get("nogame")) and (not STANDS_IN or near.ME == person() or not near.UP["watched"] or person() in near.UP["copies"]))
def file(name): return os.path.join(os.environ.get("D1_USER") or ".", name)
def own():
    try:
        with patient.look(file("lineup.txt"), wait=.3) as f: w = f.read().strip()
        return w if w in WAYS else ""
    except OSError: return ""
def way():
    """What the person chose; "" when they never chose or cannot be asked. For a host without a game: what whoever brings the bots chose."""
    if near.ME == person(): return "" if near.no_game() else own()
    if absent(): return ""      # asking them took a second in every search
    if time.time() - KEPT[0] > .8: w = (near.ask(person(), "way") or b"").decode(errors="replace"); KEPT[:] = time.time(), w if w in WAYS else ""
    return KEPT[1]
LOCK = threading.RLock(); NOTED = [None]
class Pick:
    """Who was picked for one search. bots: they; seen: those of them who were up at some time; key: the list it is for."""
    def __init__(s, key=None): s.key = key; s.bots = (); s.seen = set()
PICK = [Pick()]      # at home: for the host's search
def choose(p, crew, k):
    """k of these. One choice for a search: whoever was picked stays, although a bot further to the front is free now; only who is gone is replaced, one for one. Until 30 Dec 2026 it was always the first k: [5, 6, 20] while 2, 3 and 4 were still in the last match, [2, 3, 4] seventeen seconds later, and somebody alone against three had three bots beside them."""
    up = near.UP["copies"]; p.seen |= {b for b in p.bots if b in up}; gone = {b for b in p.bots if b in p.seen and b not in up}; keep = [b for b in p.bots if b in crew and b not in gone]
    p.bots = tuple((keep + sorted((b for b in crew if b not in keep), key=lambda b: (b in gone, b not in up)))[:k]); p.seen &= set(p.bots); return p.bots      # who still loads comes after those who are here
def view(fresh=False, bots=False):
    """look(), and while our game searches lineup.now follows it: the game reads it when the match begins, and it said what counted when the search began."""
    v = look(fresh, bots)
    if v and near.PARTY and (near.ME in BOTS or not bots) and near.seek() not in ("none", "loading"): note(v)
    return v
def look(fresh=False, bots=False):
    """What counts for this copy's search: (way, players, who takes part, all bots) or None. A second PC asks the hosting one. A star adds the people of our group, the one who holds the match first, how many of the group search already, and its fireteams.
    bots: what counts for the bots we bring, not for ourselves. fresh: not what was said a moment ago."""
    if (o := of()):
        bots = bots or near.ME in BOTS; k = tuple(near.SOUGHT); a = SAID.get(bots)
        if fresh or not a or time.time() - a[0] > .8 or a[1] != o or a[3] != k:
            t = (near.ask(o, "lineup?" + ("bots" if bots else f"{k[0]:x}" if time.time() - k[1] < 6 else "me")) or b"none").decode(errors="replace").split(); n = lambda x: [int(i) for i in x.split(",") if i.isdigit()]
            try: v = (t[0], int(t[1]), n(t[2]), n(t[3]), *((n(t[4]), int(t[5]), t[6]) if len(t) == 7 else ())) if len(t) in (4, 7) and t[0] in WAYS else None
            except ValueError: v = None
            a = SAID[bots] = time.time(), o, v, k
            if v and len(v) > 4 and not bots and len(v[4]) and near.seek() != "none": MATES.clear(); MATES.update(v[4])
        return a[2]
    if near.ME not in (boss(), *BOTS) or absent(): return None      # nobody has chosen: all of them find each other
    w = way(); c = cast(w); return (w or "both", *c, BOTS) if c else None
def cast(w=None):
    """(players a match waits for, the bots who take part), or None: no choice made, everything as before."""
    w = way() if w is None else w; people = there() + friends(); may = near.copies() if near.PARTY else (); crew = [b for b in BOTS if b in near.UP["copies"] and b in may or b in near.party()["expect"]] if near.PARTY else [b for b in BOTS if not absent() or b in near.copies()]      # with a party the test players come and go: those count who are there or on the way. Only those who were there, until 27 Dec 2026: whoever searched while they still loaded got a match with two of five, both against them
    if near.no_game() and crew and near.LED[0] in near.UP["old"] and (idle(person()) or person() not in near.UP["copies"]): crew = []      # the match would be held by somebody whose version cannot tell the bots how it goes
    if not w and (people > 1 or near.PARTY and crew or people and crew and absent()): w = "both" if STANDS_IN or near.PARTY and crew or near.UP["copies"] & set(BOTS) else "off"      # more than one person and nobody chose: the bots, if there are any, fill up what is left
    if not w: return None
    if w in ("both", "off", "enemy") and people > 1: people = max(1, people - idle())      # without bots, too: two who search get their match although a third sits in orbit
    m = side(people + len(crew)); k = {"both": 2 * m - people, "enemy": m, "mine": m - 1, "off": 0}[w]; k = max(0, min(k, 2 * m - people, len(crew) if near.PARTY or absent() else 99))
    if near.PARTY and w == "both" and k and (people + k) % 2: k -= 1      # as many on one side as on the other. Until 29 Dec 2026 only on a star: a PC that carries two bots gave one person two opponents
    if near.PARTY and near.SOUGHT[1]:
        with LOCK:
            if PICK[0].key != near.SOUGHT[0]: PICK[0] = Pick(near.SOUGHT[0])      # the same list once more: a friend may still be in it with these
            crew = list(choose(PICK[0], crew, k))
    return max(2, people + k, m + 1 if w == "mine" and (crew or not near.PARTY) else 0), crew[:k]
def tell():
    v = look() if near.PARTY else None; c = v and v[1:3] if near.PARTY else cast()
    if c: NOTED[0] = None; note(v, c)
    else:
        try: NOTED[0] = None; os.path.exists(file("lineup.now")) and os.remove(file("lineup.now"))
        except OSError: pass
    return c
def named(w, bots):
    """The bots as lineup.now names them. With "enemy" and "mine" the leader's game (shim/src/teams.rs split) takes everybody who is not named for a person and puts them beside the person; so there every bot is named, the picked ones first (30 Dec 2026: four against one). How many come is cast()'s to say, and match.py gate() sees to it."""
    return ",".join(map(str, [*bots, *(n for n in BOTS if n not in bots and bots and w in ("enemy", "mine") and n != person())])) or "-"
TRIALS = 0xc0c6e343; BARS = [0.0, {}]; ROLES = [0.0, (), []]
def bar():
    """For the others (near.py "bar"). A person: 0, or while Trials is their list and their card is flawless, one more than the matches won in a row on it. A test player: is it one of those seated against such a card (tools/bar.py)?"""
    if near.ME in BOTS:
        try:
            with open(file("who.json"), encoding="utf-8") as f: return "against" if json.load(f).get("against") is not None else "-"
        except (OSError, ValueError, AttributeError): return "-"
    import career; t = near.game() if near.SOUGHT[0] == TRIALS else None; return str(min(99, career.streak(t.player))) if t else "0"
def bars():
    """What tools/bar.py wants to know: such cards among the people the bots of this PC play with, and who takes part. A version from before refuses the question: no card."""
    import concurrent.futures
    v = look(bots=True) if near.PARTY and near.ME != boss() else None; w = v[0] if v else way() or "both"; c = v[1:3] if v else cast(); trials = near.SOUGHT[0] == TRIALS
    if near.no_game(): import star; t = star.answer(0, "bots").decode().split(); v = (t[0], int(t[1]), *([int(x) for x in y.split(",") if x.isdigit()] for y in t[2:5])) if len(t) == 7 else None; w, c = (v[0], v[1:3]) if v else ("both", None)
    if time.time() - BARS[0] > 2:
        near.watch(); who = set(v[4]) if v and len(v) > 4 else {*GUESTS, person(), boss()} & {*near.copies()}; who = [n for n in who if n != near.ME and n not in BOTS and n in near.UP["copies"]]; o = {near.ME: bar()} if near.ME not in BOTS and not near.no_game() and (not v or len(v) < 5 or near.ME in v[4]) else {}
        if who:
            with concurrent.futures.ThreadPoolExecutor(len(who)) as x: o.update(zip(who, x.map(lambda n: (near.ask(n, "bar", .7) or b"0").decode(errors="replace"), who)))
        BARS[:] = time.time(), {n: int(a) for n, a in o.items() if a.isascii() and a.isdigit() and 0 < int(a) < 100}
    if not trials:
        try: trials = int(near.ask(boss(), "sought?own") or b"0", 16) == TRIALS if boss() != near.ME else trials
        except ValueError: pass
    return dict(bars=BARS[1], trials=trials or bool(BARS[1]), way=w, need=c[0] if c else 0, bots=list(c[1]) if c else [])
def apart():
    """Were the other people wished against us (friend.txt, shim/src/teams.rs wish())? Then "enemy" would put the bots beside us over there."""
    try:
        with open(near.party_file(), encoding="utf-8") as f: l = f.read().split("\n")
        if near.PARTY and "state\tjoined" in l and (w := next((x[7:] for x in l if x.startswith("friend\t")), "")): return w == "against"
    except OSError: pass
    try:
        with open(file("friend.txt")) as f: return f.read().strip() == "against"
    except OSError: return False
def against(bots):
    """Those of these bots who were seated against a flawless card."""
    import concurrent.futures; bots = tuple(b for b in bots if b == near.ME or b in near.UP["copies"])
    if bots and (bots != ROLES[1] or time.time() - ROLES[0] > 1):
        with concurrent.futures.ThreadPoolExecutor(len(bots)) as x: ROLES[:] = time.time(), bots, [b for b, a in zip(bots, x.map(lambda b: bar().encode() if b == near.ME else near.ask(b, "bar", .7), bots)) if a == b"against"]
    return ROLES[2] if bots else []
def dealt(w, bots, players):
    """(way, bots as named, a word more) for lineup.now. "both" with a flawless card: the game is told "enemy" and only those who play against it are named, so that they are not dealt out by chance; the word more keeps for our own server who stands beside the person (host.py modifier())."""
    if w == "both" and near.SOUGHT[0] == TRIALS and bots and not apart():
        l = against(bots); mates = [b for b in bots if b not in l]
        if l and 2 * len(l) == players: return "enemy", ",".join(map(str, [*l, *(b for b in BOTS if b not in bots and b != person())])), " both=" + (",".join(map(str, mates)) or "-")
    return w, named(w, bots), ""
def note(v, c=None):
    """Write lineup.now, if it says something else by now."""
    c = c or v[1:3]; d = dealt((v[0] if v else way()) or "both", list(c[1]), c[0]); f = file("lineup.now"); t = (f"{v[4][0] if v and len(v) > 4 and v[4] and near.ME not in v[4] else near.ME if near.PARTY and boss() != person() and near.ME not in BOTS or v and len(v) > 4 and near.ME not in BOTS else person()} {d[0]} {d[1]}{' ' + v[6] if v and len(v) > 4 else ''}{d[2]}\n")      # the last word, on a star: the fireteams, 8+26,7
    with LOCK:
        if t == NOTED[0]: return
        try:
            with open(f + ".new", "w") as h: h.write(t)
            patient.put(f + ".new", f); NOTED[0] = t
        except OSError: pass
