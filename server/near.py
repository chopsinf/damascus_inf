# SPDX-License-Identifier: GPL-2.0-or-later
"""Several copies of the game, each with its own server. Copy N (D1_ME=N, 1 if unset) lives on 127.0.0.N with its own account, character and items.
The servers ask each other over HTTP (/local/...): who advertises a match, which account a console belongs to, how a player looks.
Some of them belong to somebody else (tools/bridge.py). A guest may be curious or broken: the server gives them only what OPEN names, and what they answer is looked at before anything here or the game gets it.
Inside a server every account has the numbers of copy 1 (0xD100000000000xxx); on the way out and in, copy N's get N - 1 in the middle (0xD100000N-1 ...)."""
import queue, base64, concurrent.futures, errno, http.client, itertools, json, os, re, socket, struct, sys, threading, time
ME = int(os.environ.get("D1_ME") or 1); HOST = f"127.0.0.{ME}"; NET = f"127.0.{os.environ.get('D1_NET', '0')}."; BIND = f"{NET}{ME}"; OFF = ME - 1; HOST_ID = 0xA400000000000000 + ME; ALWAYS = range(ME, ME + 1) if os.environ.get("D1_ALONE") else tuple(map(int, os.environ["D1_WITH"].split(","))) if os.environ.get("D1_WITH") else range(1, 13)      # D1_ALONE: does not look for others; D1_WITH=7,8: only for these
PARTY = os.environ.get("D1_PARTY") == "1"      # who is here changes while the game runs: user/party.txt, written by tools/party.py, says it
import patient, numbering; PEOPLE, HELP = tuple(n for n in numbering.PEOPLE if n in numbering.OLD or str(n) not in os.environ.get("D1_BOTS", "").split(",")), numbering.BOTS      # numbers of people; of the hosting PC's test players
def no_game(): return os.environ.get("D1_NO_GAME") == "1"      # this computer hosts and nobody plays on it (mac/host.py): what the party searches is what its guests search, and one of them may bring the bots
ALONE = dict(state="solo", me=ME, person=ME, host=ME, carrier=0, carriers=frozenset(), nogame=False, bots=0, there=frozenset(), expect=frozenset()); NOW = [0.0, None, ALONE, 0.0]      # when it was looked at, the file's stamp, what it says, when it was written
def party_file():
    """A test player's server reads the file of the one whose PC it runs on."""
    d = os.environ.get("D1_USER") or "."; return os.environ.get("D1_PARTY_FILE") or os.path.join(*((os.path.dirname(os.path.abspath(d)), "user") if ME in HELP else (d,)), "party.txt")
def party():
    """{state, me, host: whose word counts, carrier: the guest who brings the bots when the host has no game, or 0; nogame: has the host none (its guests' bridges learn it from its roster); person: whose match it is, that guest or else the host; bots: how many are wanted, expect: which of them are here or on the way (tools/crew.py), there: the numbers of the others}. Only the file's date is looked at, five times a second at most. Older than 20 s: tools/party.py is gone, and with it the line to everybody."""
    if time.time() - NOW[0] < .2: return NOW[2]
    NOW[0] = time.time()
    try:
        s = os.stat(party_file()); k = s.st_mtime_ns, s.st_size
        if k != NOW[1]:
            with open(party_file(), encoding="utf-8") as h: l = [x.rstrip("\n").split("\t") for x in h]
            o = {x[0]: x[1] for x in l if len(x) > 1 and x[0] != "player" and (x[0] != "person" or len(x) == 2)}; p = dict(names={int(x[1]): x[2] for k in ("player", "person") for x in l if x[0] == k and len(x) > 4 and x[1].isdigit() and x[2]}, clans=frozenset(int(n) for n in o["clans"].split(",") if n.isdigit()) if "clans" in o else None, called=o.get("called", ""), left=any(x[0] == "star" and (x[1] == "none" or x[3:] == ["Switched off for now."]) for x in l if len(x) > 1), teams={int(x[1]): int(x[4]) if x[4].isdigit() else 0 for x in l if x[0] == "person" and len(x) > 4}, coming=frozenset(int(n) for n in o.get("coming", "").split(",") if n.isdigit()), state=o["state"], me=int(o["me"]), host=int(o.get("host") or o["person"]), carrier=int(o.get("carrier") or 0), nogame=no_game() or o.get("nogame") == "yes", bots=int(o.get("bots") or 0), carriers=frozenset(int(n) for n in (o.get("carriers") or o.get("carrier") or "").split(",") if n.isdigit()), whose={int(n): int(m) for n, _, m in (y.partition(":") for y in o.get("whose", "").split(",")) if n.isdigit() and m.isdigit()}, expect=frozenset(int(n) for n in o.get("expect", "").split(",") if n.isdigit()) & {*HELP}, there=frozenset(int(x[1]) for x in l if x[0] == "player" and len(x) > 4) - {ME})
            p["person"] = p["carrier"] or p["host"]; NOW[1:] = k, p if p["state"] in ("hosting", "joined") else dict(p, names={}, clans=None, called="", person=p["me"], host=p["me"], carrier=0, carriers=frozenset(), nogame=no_game(), there=frozenset()), s.st_mtime
        if time.time() - NOW[3] > 20: NOW[1:3] = None, ALONE
    except FileNotFoundError: NOW[1:3] = None, ALONE
    except (OSError, ValueError, KeyError, IndexError): pass      # just being replaced: what it said before still counts
    return NOW[2]
# What people are called on a star is the star's word (31 Dec 2026): it stands in party.txt, which our own bridge had from the star. Everything here that shows somebody's name or clan goes by it, never by what their PC says.
def starry(): p = party(); return p.get("clans") is not None and p["state"] in ("joined", "hosting")
LAST, HOLD = [0.0, None], 120      # until when what a star said last still counts, and what it said
def word():
    """What the star says about names, or said last: its line breaks with each of its updates, and those from there still stand in our game. None: we are on none, and that is not just a gap."""
    p = party()
    if starry(): LAST[:] = time.time() + HOLD, p
    elif p["state"] in ("joined", "hosting") or time.time() > LAST[0]: LAST[1] = None
    return LAST[1]
def called(n):
    """What this number is called, as the party's list has it; "" if it is not known."""
    w = word(); return (w or party()).get("names", {}).get(n) or ("" if not w else f"Bot {n}" if n in HELP else "Guardian" if n in PEOPLE else "Star")
def clanless(n=ME):
    """Is this one on a star where they may have no clan of their own? Of bots the clan itself is looked at (unclanned)."""
    w = (party() if starry() else None) if n == ME else word(); return bool(w) and n not in HELP and n not in w["clans"]
ASKED = {}      # user number -> when it was last asked whose it is
def owner_of(x):
    """Whose user number is this, without waiting: 0 as long as it is not known, or if two people say it is theirs. The word of a person always goes before that of a bot, and a bot's counts only when everybody who brings bots has told their own number:
    the PC that brings them answers for them, and could have given its own person's number to one. A made number (MADE) is only for the game's list of friends, nobody plays under one."""
    if x == xuid(): return ME
    w = word() or party(); here = {*w.get("there", ()), *(w.get("expect") or ())}; n = WHOSE.get(x, (0, 0))[0]; l = {m for m, i in list(IDS.items()) if i == x and m in here and m not in HELP} | ({n} & here - {*HELP})
    if l: return l.pop() if len(l) == 1 else 0
    dumb = [m for m in w.get("carriers") or () if m in PEOPLE and m != ME and m not in IDS and m not in NONE]
    if n in HELP and n in here and not dumb: return n
    if time.time() - ASKED.get(x, 0) > 6:
        if len(ASKED) > 200: ASKED.clear()
        ASKED[x] = time.time(); threading.Thread(target=lambda: (tell(dumb), whose(x)), daemon=True).start()
    return 0
def named(body):
    """Our own game (shim/src/called.rs) tells whom it sees, `user number TAB name as it came` each. -> `me TAB name` (nothing: our own name), and on a star `star` and `user number TAB name to show` for all whose number is known; the shim calls the others "Guardian"."""
    import botnames; l = [(int(a), raw) for a, _, raw in (x.partition("\t") for x in body.decode("utf-8", "replace").splitlines()[:64]) if re.fullmatch("[0-9]{1,20}", a)]; w = word()
    if w and not starry():
        if any(owner_of(a) not in (0, ME) for a, _ in l): LAST[0] = time.time() + HOLD      # as long as one of them is still there
        elif party().get("left"): w = LAST[1] = None
    if not w: return b"me\t\n"
    mine = w.get("called", "") if ME not in HELP else ""; o = [f"me\t{mine}", "star"]      # a bot's server reads the list of whoever brings it, and there `called` is their name
    for a, raw in l:
        if not (n := owner_of(a)): continue
        if n in HELP and botnames.likely(raw): o.append(f"{a}\t{raw}")      # bots change between matches, and the list is a moment ahead of the game: any name of our own maker will do
        elif n == ME: o.append(f"{a}\t{mine or raw}")
        else: o.append(f"{a}\t{called(n)}")
    return ("\n".join(o) + "\n").encode()
def unclanned(n, fam, d):
    """What somebody's server gives about them, without the clan they may not have, whatever family it comes in, and a fireteam's panel (6) with the names of the star's list."""
    import botnames, objects
    if d and fam == 6 and word(): d = paneled(d)
    if not d or not (word() if n in HELP else clanless(n)): return d
    o = d[:25]; at = 25
    for _ in range(struct.unpack_from(">I", d, 21)[0]):
        t, i, k = struct.unpack_from(">IQI", d, at); b = d[at + 16:at + 16 + k]; at += 16 + k
        if t in (0x1D7BB8F6, 0x3E3ACE74) and not (n in HELP and botnames.clan_likely(*objects.clan_in(b))): b = objects.clan_card(i, "", "", objects.PLATE + (n - 1 << 32))      # this also says which card is theirs, by THEIR number: with ours nobody found the card of whoever has no clan, and each of their hits did a tenth (2 Jan 2027)
        o += struct.pack(">IQI", t, i, len(b)) + b
    return o
def paneled(d):
    """Somebody's own panel of their fireteam (fireteam.panel) names everybody in it: here they are called what they are called. Only its two objects, nothing else that came with them."""
    import chat, objects, schema; o = []; at = 25
    for _ in range(struct.unpack_from(">I", d, 21)[0]):
        t, i, k = struct.unpack_from(">IQI", d, at); b = d[at + 16:at + 16 + k]; at += 16 + k
        if t == 0xCD35804D:
            m, absent, _ = schema.decode(0x8080188A, b)
            for p in range(8, 8 + 48 * 12, 48):
                a = struct.unpack_from("<Q", m, p)[0]; n = (a - ACCOUNT >> 32) + 1; w = ("" if not a or not 0 < n < 256 else chat.name() if n == ME else called(n)).encode("utf-16-le")[:30]; m[p + 10:p + 40] = w.ljust(30, b"\0")
            b = schema.encode(0x8080188A, m, absent)
        elif t != 0x7C570C6C: continue
        o.append((t, i, b))
    return objects.family(6, struct.unpack_from(">Q", d, 8)[0], o, struct.unpack_from(">I", d, 16)[0], d[20])
def copies():
    """Who may be there to be asked."""
    if not PARTY: return ALWAYS
    p = party(); l = {*p["there"], p["person"], p.get("host") or p["person"], *(HELP[:numbering.EACH] if p["bots"] and (p["state"] not in ("joined", "joining", "again") or p.get("carrier") == p["me"]) else ())}; return sorted(l - {ME})
def __getattr__(n):
    if n == "COPIES": return copies()
    raise AttributeError(n)
ACCOUNT = 0xD100000000000001; MINE = ACCOUNT + (OFF << 32)
MPS = {}                                # console sessions this copy wrote: name -> (properties, itself as a member or "")
SOUGHT = [0, 0.0]                       # the activity this copy last searched a match for, and when it began to
OPEN = {"since", "over", "live", "chat", "teams", "few", "sought", "way", "lineup", "mps1", "ads", "who", "look", "standing", "seek", "tale", "now", "seats", "xuid", "ft", "chest", "beyond", "bar", "posts", "spare", "supply"}      # what a server of another PC may ask; the rest is for the game and the tools beside this one
if os.environ.get("D1_STORY") == "1": OPEN.add("mission")      # mission.py tells everybody's own server
MOST = 1 << 18                          # more bytes than any honest answer has
def far(ip):
    """Does this come from another PC? The bridge calls from 127.1.N.N, everything on this PC from 127.0.N.N."""
    return ip.startswith("127.1.")
ADS, TALKS = {}, []; NUMBERS = itertools.count(1)      # NUMBERS: of offers, never the same twice, or taking back an old one takes back the new one
                      # what this copy advertises: id -> {...}; its connections, newest last
KNOWN = {1, 0x101, 0x102, 0x103, 0x201, 0x501, *range(0x300, 0x500), *range(0x10000, 0x12000)}   # the low halves of the numbers given out
def swap(b, old, new):
    """Numbers sit at any bit in these messages: look for whole ones and change their middle part."""
    if old == new or len(b) < 8: return b
    n = 0; s = bin(int.from_bytes(b"\1" + b, "big"))[3:]
    def one(m):
        nonlocal n
        if int(m[2], 2) not in KNOWN: return m[0]
        n += 1; return m[1][:-16] + f"{new:016b}" + m[2]
    s = re.sub(f"(1101000100000000{old:016b})(0{{15}}[01]{{17}})", one, s); return int("1" + s, 2).to_bytes(len(b) + 1, "big")[1:] if n else b
def outward(b): return swap(b, 0, OFF)
def inward(b): return swap(b, OFF, 0)
def xuid():
    """This copy's Xbox user number, as shim/src/user.rs makes it."""
    try:
        with open(os.path.join(os.environ["D1_USER"], "console_id.bin"), "rb") as f: return 0x0009000000000000 | struct.unpack("<I", f.read(4))[0]
    except (KeyError, OSError, struct.error): return 0
def hang_up(c):
    """tools/bridge.py hang_up()."""
    try: c.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("hh" if os.name == "nt" else "ii", 1, 0))
    except (OSError, AttributeError): pass
    c.close()
def ask(n, path, wait=1.0, no=None):      # no: what a refusal counts as, for whoever must tell it from silence.      # another PC (tools/bridge.py) may be a tenth of a second away
    try:
        for a in ((BIND, 0), None):      # from our own number: on the way to another PC the bridge tells by it who asks, and a bot is not the one on whose PC it runs
            c = http.client.HTTPConnection(f"{NET}{n}", 8090, timeout=wait, source_address=a)
            try: c.connect(); break
            except OSError as e:
                if a is None or e.errno not in (errno.EADDRNOTAVAIL, 10049): raise
        try: c.request("GET", f"/local/{path}"); r = c.getresponse(); s = c.sock; b = r.read(MOST + 1); s and hang_up(s); return b if r.status == 200 and len(b) <= MOST else no
        finally: c.close()
    except Exception: return None
def standing():
    """Where this copy's player stands, "x y z", as the shim writes it down near the end of an overtime (shim/src/eyes.rs); nothing if that is older than three seconds: he is down."""
    try:
        f = os.path.join(os.environ["D1_USER"], "standing.txt")
        with open(f) as h: return h.read(99).strip() if time.time() - os.path.getmtime(f) < 3 else ""
    except (KeyError, OSError): return ""
def others(path, wait=1.0):
    """(copy, answer) of every other server that is up."""
    watch(); l = copies() if PARTY else (); l = sorted(n for n in tuple(UP["copies"]) if not PARTY or n in l)
    if len(l) < 2: a = [ask(n, path, wait) for n in l]
    else:
        with concurrent.futures.ThreadPoolExecutor(len(l)) as x: a = list(x.map(lambda n: ask(n, path, wait), l))      # all at once: each may be on another PC
    yield from ((n, y) for n, y in zip(l, a) if y is not None)
UP = {"copies": set(), "watched": False, "since": {}, "sought": {}, "seek": {}, "doing": {}, "way": {}, "old": set()}      # of people: when they began their last search, for which list, and what they search at this moment; old: people whose version cannot tell a match held on their PC to the bots of another one (tale())
def watch():
    if not UP["watched"]: UP["watched"] = True; look(); threading.Thread(target=lambda: [(rest(), look()) for _ in iter(int, 1)], daemon=True).start()
def rest():
    """Two seconds, or until somebody joins or leaves."""
    was = copies()
    for _ in range(8):
        time.sleep(.25)
        if PARTY and copies() != was: return
MISSED = {}
def look():
    """Which other servers are up? Asking one that is not costs seconds on Windows, so this happens beside the game's questions."""
    def one(n):
        try: hang_up(socket.create_connection((f"{NET}{n}", 8090), 0.5)); UP["copies"].add(n); MISSED.pop(n, None)
        except OSError:
            MISSED[n] = MISSED.get(n, 0) + 1
            if MISSED[n] >= 3: UP["copies"].discard(n)      # once is nothing on a busy PC
    l = copies(); told = set(l) & set(party()["there"]) if PARTY and party().get("nogame") and not no_game() else set()      # on a star it says who is there, and the line opens nobody's door before that. Everybody knocking at everybody else's every two seconds were 780 connections a second with 40 people, all of them through the star (31 Dec 2026)
    UP["copies"] |= told - {ME}; [MISSED.pop(n, None) for n in told]
    t = [threading.Thread(target=one, args=(n,), daemon=True) for n in l if n != ME and n not in told]; [x.start() for x in t]; [x.join() for x in t]; UP["copies"].intersection_update(l)      # who was left behind is not asked any more
    import lineup
    if no_game(): return gaze()
    f = [n for n in UP["copies"] if n in lineup.GUESTS or n in (lineup.PERSON, lineup.boss())] if not lineup.starred() and not (PARTY and party().get("nogame")) else ()      # on a star only the star has to know what everybody searches
    if f:
        with concurrent.futures.ThreadPoolExecutor(len(f)) as x: UP["since"] = {n: a for n, a in zip(f, x.map(lambda n: ask(n, "since"), f)) if a and (a == b"never" or a.isdigit() and len(a) < 12)}; UP["sought"] = {n: a for n, a in zip(f, x.map(lambda n: ask(n, "sought?own"), f)) if a and len(a) < 12}; UP["seek"] = {n: a for n, a in zip(f, x.map(lambda n: ask(n, "seek"), f)) if a and len(a) < 12}
        UP["old"] = {n for n in f if n not in UP["seek"]}
LED = [0]      # on a star: the one whose match the bots go to
def now_():
    """All that a star wants to know about our search, in one answer."""
    import lineup; return dict(since=f"{time.time() - SOUGHT[1]:.0f}" if SOUGHT[1] else "never", sought=f"{SOUGHT[0]:x}" if SOUGHT[0] else "none", seek=seek(), doing=doing(), way=lineup.own() or "none", **({"knows": 1} if ME in HELP else {}), **({"emblem": emblem()} if TOGETHER else {}))
def doing():
    """'menu', 'orbit', 'searching LIST', 'match LIST' or 'tower': where our player is. The list as hex."""
    s = state()
    if s.startswith(("bootflow", "character")): return "menu"
    if s.startswith(("activity:", "setup:activity_host", "setup:prologue_intro", "setup:orbit_outro", "setup:activity_world")):      # the last three: a match that loads; for 6.4 s they passed for orbit (the user's log of 29 Dec 2026)
        return "tower" if SOUGHT[0] == TOWER else f"match {SOUGHT[0]:x}"
    return f"searching {w}" if (w := seek()) not in ("none", "loading") else "menu" if w == "loading" else "orbit"
TOWER = 0xdf283afb
def gaze():
    """The star's own look: everybody at once, one question each; an older version gets the three it knows."""
    import star; l = [n for n in tuple(UP["copies"]) if n in PEOPLE or n in HELP]; began = time.time()
    def one(n):
        if (x := ask(n, "now", no=b"")) is None: return {}      # no answer in time is no older version: three questions more made a slow one slower
        try: x = json.loads(x); o = {k: str(x[k]) for k in ("since", "sought", "seek", "doing", "way")}; (KNOWS.add if x.get("knows") == 1 and n in HELP else KNOWS.discard)(n); return {k: v.encode() for k, v in o.items() if re.fullmatch("[a-z0-9 ]{1,24}", v)}
        except (ValueError, TypeError, KeyError, RecursionError): return {k: a for k, q in (("since", "since"), ("sought", "sought?own"), ("seek", "seek")) if (a := ask(n, q)) and re.fullmatch(b"[a-z0-9]{1,12}", a)}
    if l:
        with concurrent.futures.ThreadPoolExecutor(len(l)) as x: a = dict(zip(l, x.map(one, l)))
    else: a = {}
    with star.LOCK: UP.update({k: {n: v[k] for n, v in a.items() if k in v} for k in ("since", "sought", "seek", "doing", "way")}); UP["knows"] = {n for n in KNOWS if n in a}; UP["old"] = {n for n, v in a.items() if n in PEOPLE and v and "seek" not in v}; [star.TOLD.pop(n) for n, t in list(star.TOLD.items()) if t[1] < began and "doing" in a.get(n, {})]      # asked after they told us: this is newer
    with star.LOCK: l = star.big(); [star.SIDES.pop(n) for n in list(star.SIDES) if n not in l]
    for n in l:      # a match that could spare bots: who stands on which side of it
        try: x = {int(k): int(v) for k, v in json.loads(ask(n, "teams", .7) or b"").items() if int(v) in (0, 1)}
        except (ValueError, TypeError, AttributeError, RecursionError): continue
        with star.LOCK: star.SIDES.update({n: (time.time(), x)}) if x else star.SIDES.pop(n, None)
    star.turn()
KNOWS = set()      # bots whose carrier knows posts and spare (tools/regroup.py)
UNTOLD = {}; IDS = {}; NONE = set(); WENT = set()      # UNTOLD: when somebody who did not tell was asked last; number -> Xbox user number of somebody on the star, as they told it; NONE: people whose PC has none, since no game ever ran there; WENT: who left since they told: somebody else may have come in their place
def tell(l):
    """Asks these people for their own user number."""
    if not l: return
    UNTOLD.update(dict.fromkeys(l, time.time()))
    with concurrent.futures.ThreadPoolExecutor(len(l)) as p:
        for n, a in zip(l, p.map(lambda n: ask(n, "xuid", .7), l)):
            if a and re.fullmatch(b"9[0-9a-f]{12}", a): IDS[n] = int(a, 16); NONE.discard(n); WENT.discard(n)
            elif a == b"none": IDS.pop(n, None); NONE.add(n); WENT.discard(n)
def pals():
    """The people of our star for the game's own friends list (shim/src/native.rs): user number, 0 offline / 1 online / 2 in the game, name. Who does not tell their number (an older version, or away since we came) gets one that only this server knows, and account_of understands both."""
    try:
        with patient.look(party_file(), wait=.3) as h: l = [x.rstrip("\r\n").split("\t") for x in h]
    except OSError: return ""
    l = [x for x in l if x[0] == "person" and len(x) >= 5 and x[1].isdigit() and int(x[1]) != ME and 0 < int(x[1]) < 255]; WENT.update(int(x[1]) for x in l if x[3] == "offline")
    tell([int(x[1]) for x in l if (int(x[1]) not in IDS or int(x[1]) in WENT) and x[3] != "offline" and time.time() - UNTOLD.get(int(x[1]), -1e9) > 30])
    return "\n".join(f"{IDS.get(int(x[1]), MADE + int(x[1]))}\t{0 if x[3] == 'offline' else 2}\t{x[2]}" for x in l)
MADE = 0x0009400000000000; NATIVE = os.environ.get("D1_NATIVE_FRIENDS") == "1"; TOGETHER = NATIVE or os.environ.get("D1_FIRETEAM") == "1"
NEWS = {}      # number -> (when, what that person's server said about them last). Not HEARD: that is adverts()'s, further down, and in a search it put plain numbers in here
def heard(n):
    """What another person's server says about them (now_), not older than three seconds. For the friends list and the fireteam's panel; the star asks for itself (gaze)."""
    if time.time() - NEWS.get(n, (0,))[0] > 3:
        try: x = json.loads(ask(n, "now", .7) or b"")
        except (ValueError, RecursionError): x = None
        NEWS[n] = time.time(), x if isinstance(x, dict) else {}
    return NEWS[n][1]
def emblem():
    """The emblem our player wears, as its item number; 0: not known yet."""
    t = game(); e = t.player.emblem() if t else None; return e if isinstance(e, int) and 0 < e < 65536 else 0
def emblem_of(n):
    e = emblem() if n == ME else heard(n).get("emblem"); return e if isinstance(e, int) and 0 < e < 65536 else 0
def aged(n, fam, d):
    """Somebody whose version knows nothing of fireteams (or has them switched off), for the game's own friends list: where they are as the star's list says it, and that nobody can join them. Without it the panel said "In Orbit" about everybody."""
    import objects, schema; key = ACCOUNT + (n - 1 << 32); card = objects.PLATE + (n - 1 << 32)
    try:
        if fam == 2:
            o = []; at = 25; at_ = where(str(heard(n).get("doing", "")))
            for _ in range(struct.unpack_from(">I", d, 21)[0]):
                t, i, k = struct.unpack_from(">IQI", d, at); b = d[at + 16:at + 16 + k]; at += 16 + k
                if t == 0x0444D2D9: m, absent, _ = schema.decode(0x80801810, b); struct.pack_into("<hh", m, 8, at_, at_); m[0x24:0x28] = bytes((0, 0, 3, 0)); b = schema.encode(0x80801810, m, absent)      # +0x26 = 3: closed
                o.append((t, i, b))
            return objects.family(2, key, o, struct.unpack_from(">I", d, 16)[0], d[20])
        import fireteam; return fireteam.panel(key, card, [(n, fireteam.names().get(n, ""), 0)])
    except Exception: return d      # their own word, as it came
WHERE = {}
def where(d=None):
    """The number of the activity our player is in, for the card a friend's roster reads: "Clash", "Tower"; -1 in orbit and while searching."""
    d = doing() if d is None else d; what = TOWER if d == "tower" else int(d[6:], 16) if re.fullmatch("match [0-9a-f]{1,8}", d) else 0
    if what and not WHERE:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "activities.tsv"), encoding="utf-8") as h: [WHERE.setdefault(int(w[1], 16), int(w[0])) for w in (l.split("\t") for l in h) if w[0].isdigit()]
    return WHERE.get(what, -1)
def teams():
    """{number: whose fireteam they are in}, as the star says it. Without those who have said yes and whose games are not in it yet: nobody plays with them or waits for them in a match."""
    p = party(); c = p.get("coming") or (); return {n: 0 if n in c else l for n, l in (p.get("teams") or {}).items()}
def mates():
    """The numbers of our fireteam, ourselves included, as the star says it."""
    import fireteam; t = teams(); mine = fireteam.leader() if not t else t.get(ME, 0); return {ME} | ({n for n, x in t.items() if x == mine} if mine else set())
def account_of(x):
    if x == xuid(): return MINE
    n = next((n for n, i in IDS.items() if i == x), x - MADE if 0 < x - MADE < 255 else 0)
    if n: return ACCOUNT + (n - 1 << 32)
    n = whose(x); return ACCOUNT + (n - 1 << 32) if n else None
WHOSE, PATIENT = {}, 4.0      # user number -> (number, when it was last said); how long somebody who does not answer is asked again, seconds
def whose(x):
    """Whose Xbox user number is this? 0: everybody was reached and it is nobody's, or somebody could not be reached for PATIENT seconds and it is not known from before either.
    The game asks this once as a match begins and never again; told "nobody" about one who plays, it throws ITSELF out after 91 seconds. One look that came to nothing did that to three bots in one match, and to two in the next (the user's PC, 29 Dec 2026)."""
    end = time.time() + PATIENT; no = set(); PARTY or watch(); p = party() if PARTY else {}; live = {*UP["copies"], *p.get("there", ()), *(p.get("expect") or ()), p.get("person")}      # who may be busy; a bot number that never ran here is not waited for
    def one(n, q):
        a = None
        try: a = ask(n, f"who?{x:x}", no=b"not me")
        finally: q.put((n, a))      # whatever happens: somebody waits for it
    while True:
        l = [n for n in sorted(copies() if PARTY else tuple(UP["copies"])) if n != ME and n not in no]; q = queue.Queue(); [threading.Thread(target=one, args=(n, q), daemon=True).start() for n in l]
        left = set(l); bot = 0; until = 0
        while left and not (bot and not left - {*HELP}):
            try: n, a = q.get(timeout=max(0, until - time.time()) if bot else None)
            except queue.Empty: break
            left.discard(n)
            if a == f"{ACCOUNT + (n - 1 << 32):x}".encode():      # everybody only for themselves; nobody waits for the others then
                if n not in HELP or not starry(): WHOSE[x] = n, time.time(); return n
                bot = bot or n; until = until or time.time() + .3      # on a star somebody else's PC says it for the bot: if a person says the same in the next moment, it is theirs
            elif a is not None: no.add(n)
        if bot:
            if (n := WHOSE.get(x, (0, 0))[0]) and n not in HELP and n in live: return n      # we had it from that person before
            WHOSE[x] = bot, time.time(); return bot
        silent = (set(l) & live if PARTY else set(l)) - no; n, at = WHOSE.get(x, (0, 0))
        if n in set(l) - no and time.time() - at < 1800: return n      # they are busy, and we know them
        if not silent or time.time() > end: return 0
        time.sleep(.25)
def delivery(fam, root):
    """Another player's objects, with that player's numbers. None: nobody's, or nothing to give."""
    n = (root - ACCOUNT >> 32) + 1
    d = ask(n, f"look?{fam}", 2.0) if n in copies() and n != ME and root & 0xFFFFFFFF == 1 else None
    d = d if d and whole(d, fam, root) else None
    if d:
        import schema
        try: d = unclanned(n, fam, d)
        except (struct.error, ValueError, IndexError, AssertionError, OverflowError, KeyError, schema.Unknown): d = None
    return aged(n, fam, d) if NATIVE and n in UNTOLD and n not in IDS and (fam == 6 or fam == 2 and d) else d
def whole(d, fam, root):
    """Is this a delivery of that family about that player, to the last byte (objects.family)? The game believes every length it is told."""
    try:
        one, f, r, _, _, n = struct.unpack_from(">IIQIBI", d); at = 25
        if (one, f, r) != (1, fam, root) or n > 64 or len(d) > 0xFFFF: return False
        for _ in range(n): at += 16 + struct.unpack_from(">I", d, at + 12)[0]
        return at == len(d)
    except struct.error: return False
def met():
    """The Light of the people a test player plays with, on average, as their own cards say it: any version of their server gives the card. None: nobody there. Only who is up is asked, all at once: asking the others cost three and a half seconds."""
    import lineup, objects, schema; watch(); l = []; who = sorted({lineup.person(), *PEOPLE} & set(copies()) & set(UP["copies"]) - {ME})
    if not who: return None
    with concurrent.futures.ThreadPoolExecutor(len(who)) as x: cards = list(x.map(lambda n: ask(n, "look?0", .7), who))
    for n, d in zip(who, cards):
        if not d or not whole(d, 0, ACCOUNT + (n - 1 << 32)): continue
        at = 25
        for _ in range(struct.unpack_from(">I", d, 21)[0]):
            t, _, k = struct.unpack_from(">IQI", d, at); b = d[at+16:at+16+k]; at += 16 + k
            if t != 0x67D97FC4: continue
            try: x = struct.unpack_from("<f", schema.decode(objects.CARD, b)[0], 0x3C)[0]; 0 < x <= 400 and l.append(x)
            except (schema.Unknown, AssertionError, ValueError, OverflowError, struct.error): pass
    return round(sum(l) / len(l)) if l else None
LOOKS, LOOKING = {}, threading.Lock()
def game():
    """The connection of the game beside this server, or None. "The newest one" was wrong for whoever holds a match: that is his own second one or a bot's, with an account of its own read from the file. The result of a match went there: it threw the owner out as his match ended (28 Dec 2026), and was gone with the next thing saved."""
    return next((t for t in reversed(TALKS) if t.home and not t.over and t.player.look), None)
def look_of(p, fam, log):
    """How this copy's player looks to others, worked out once until something about it changes."""
    k = repr((fam, p.raw, sorted(p.gear.items()), sorted(p.nodes.items()), (clan(), clanless()), (sorted(mates()), where(), p.policy(), sys.modules['fireteam'].group() if 'fireteam' in sys.modules else ME) if TOGETHER else None, len(p.flags), [sorted(d.items()) for d in (sys.modules['objects'].SEEDS, sys.modules['objects'].ROLLED, sys.modules['objects'].LIGHTS, *((p.slots[p.at].get('skill', {}), {'xp': p.slots[p.at].get('grown', 0)}) if getattr(p, 'slots', None) and p.novice() else ()))]))
    with LOOKING:
        if k not in LOOKS: d = p.delivery(fam, own=False); LOOKS[k] = outward(d) if d else None; log(f"another copy asks for family {fam}: {len(d) if d else 'nothing'}")
        return LOOKS[k]
def clan():
    try: return os.stat(os.path.join(os.environ["D1_USER"], "player.json")).st_mtime_ns
    except (KeyError, OSError): return 0
HEARD = {}      # the last time: copy -> how many offers it named, None: it did not answer in time
def adverts():
    """What the others offer."""
    HEARD.clear()
    import lineup; l = lineup.starred()
    if l: l = [n for n in l if n != ME]      # on a star nobody else's offer is for us
    elif PARTY and party().get("nogame") and not no_game(): return []      # the star has not said in time who belongs to our group. Then nobody, the game asks again in a few seconds: until 31 Dec 2026 it was everybody, and a star that was slow for a moment got so many more questions that it stood still for a quarter of a minute
    else: watch(); l = copies() if PARTY else (); l = sorted(n for n in tuple(UP["copies"]) if not PARTY or n in l)
    if not l: return []
    with concurrent.futures.ThreadPoolExecutor(len(l)) as x: o = [(n, None if a is None else checked(n, a)) for n, a in zip(l, x.map(lambda n: ask(n, "ads"), l))]
    HEARD.update((n, None if a is None else len(a)) for n, a in o); return [y for _, a in o for y in a or ()]
def checked(n, a):
    """What copy n says it advertises."""
    o = []
    try:
        for x in json.loads(a)[:20]:      # one odd word in here ended the connection of everybody who searched
            if bytes.fromhex(x["session"]) is not None and bytes.fromhex(x["name"]) is not None and max(len(x["session"]), len(x["name"])) < 9000: o.append(dict(what=int(x["what"]), slot=int(x["slot"]), session=x["session"], name=x["name"], way=str(x.get("way", "")), copy=n))
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError): pass
    return o
LOG_AT = {}; READING = threading.Lock()      # file -> where we are in it, what was left of the last line
def log_of(kind):
    """The log of our own server ('.server.log') or of the game beside it ('.log'), as tools/run.py and crew.py name them. '': there is none."""
    f = sys.argv[1] if len(sys.argv) > 1 else ""; f = f[:-11] + kind if f.endswith(".server.log") else ""; return f if f and os.path.exists(f) else ""
STATE = [""]
def state():
    """Where the game beside us is, by its own log: 'setup:matchmaking', 'activity:in_world' ..; '' when that is not known."""
    if not (f := log_of(".log")): return ""
    with READING:
        try:
            with open(f, "rb") as h: n = h.seek(0, 2); at, rest = LOG_AT.get(f, (max(0, n - (4 << 20)), b"")); h.seek(at); t = h.read()
        except OSError: return STATE[0]
        LOG_AT[f] = at + len(t), (rest + t)[-120:]; l = re.findall(rb"Entering state '([a-z_:]+)'", rest + t)
        if l: STATE[0] = l[-1].decode()
        return STATE[0]
def seek():
    """The list this copy searches at this moment, as hex; 'loading' while its game is not in orbit yet; otherwise 'none'."""
    if no_game(): return "none"
    import activity; s = state(); what = SOUGHT[0] if SOUGHT[0] in activity.lists() or SOUGHT[0] in activity.private() else 0
    if s.startswith(("bootflow", "character")) or not s and ME in HELP: return "loading"
    return f"{what:x}" if what and (s in ("setup:matchmaking", "setup:activity_session_creation") or not s and time.time() - SOUGHT[1] < 600) else "none"      # without a game's log: the game gives up after ten minutes
def waiting():
    """'HAVE NEED REASON' while our own game searches: how many search the same list, people and bots, how many the match waits for, and why it does not begin: 'players' people are missing, 'loading' the bots are not in it yet, 'bots' one is alone where the host has no game and nobody brings bots, 'coming' bots are on their way out of another match, 'taken' all of them are in matches that keep them, 'off' the bots are switched off by whoever searches, '-' enough are there (shim/src/wait.rs says it). tools/party.py asks every second and a half; nobody else is asked anything while nothing is searched."""
    mine = seek()
    if mine in ("none", "loading"): return "none"
    import lineup, activity; v = lineup.view()
    if v and len(v) > 4:      # on a star, which knows it all
        have, need = max(1, v[5]), v[1]; why = (ask(lineup.of(), "supply", .7) or b"").decode(errors="replace") if have < need and lineup.of() else ""
        if why in ("coming", "taken"): return f"{have} {need} {why}"
        return f"{have} {need} {'-' if have >= need else 'off' if v[0] == 'off' else 'bots' if len(v[4]) < 2 and not v[2] else 'players' if have < len(v[4]) or not v[2] else 'loading'}"
    need = v[1] if v else activity.few(); bots = set(v[2]) if v else set(); said = {n: a.decode(errors="replace") for n, a in others("seek")}
    for n in [n for n in tuple(UP["copies"]) if n in PEOPLE and n not in said]:      # a version from before this question: what it searched last, if that was not long ago
        a = UP["since"].get(n); a and a.isdigit() and int(a) < 600 and said.__setitem__(n, (ask(n, "sought?own") or b"none").decode(errors="replace"))
    alone = party().get("nogame") and not party().get("carrier") and not any(n in PEOPLE and n != lineup.boss() for n in tuple(UP["copies"]))
    have = 1 + sum(a == mine and (n in PEOPLE or n in bots) for n, a in said.items()); late = [b for b in bots if b != ME and said.get(b) != mine]
    return f"{have} {need} {'-' if have >= need else 'off' if v and v[0] == 'off' else 'bots' if alone else 'players' if need - have > len(late) else 'loading'}"
TALE = re.compile(rb"MATCH: [^\r\n]*(world \w+)|GAME: (?:[A-Z][\w ]*, teams: \d+|a new round|everybody back to the start|seat \d+(?:, team \d+| is in team \d+| is held for account \w+| killed seat \d+| died by their own hand| was killed by somebody who has left)|(?:special|heavy) ammo \d+ (?:is there|was taken|is coming)|zone \d+(?: place \d+)? is (?:nobody|team \d+)|zone \d+ is gone|phase \d|the Spark is (?:there|lost|in the Rift|seat \d+'s, to rift \d))")
def tale(at):
    """The match this server holds, for the heads of bots on another PC (tools/crew.py Far): what tools/player.py reads in the server's log, and nothing else of it. First line: from where to ask on."""
    if not (f := log_of(".server.log")): return b"0\n"
    with open(f, "rb") as h: n = h.seek(0, 2); at = int(at) if at.isdigit() and int(at) <= n else max(0, n - (2 << 20)); h.seek(at); t = h.read(2 << 20)
    t = t[:t.rfind(b"\n") + 1]; l = [b"MATCH: x " + m[1] if m[1] else m[0] for m in TALE.finditer(t)]; return b"\n".join([b"%d" % (at + len(t)), *l])[:MOST]
def session(name):
    """A console session as everybody sees it: the properties line of its creator, then the members, creator first."""
    parts = [MPS[name]] if name in MPS else []
    for _, a in others(f"mps1?{name}"): h, _, m = a.decode(errors="replace").partition("\n"); m = m.partition("\n")[0]; h.count("\t") >= 2 and (not m or m.count("\t") == 3) and parts.append((h, m))      # each only for itself
    parts.sort(key=lambda x: not x[0].split("\t")[-1].strip()); return "\n".join([parts[0][0] if parts else "0\t0\t", *(m for _, m in parts if m)]).encode()
def caller(ip):
    """The number of whoever asks from another PC, 0 for this one. The bridge gives everybody the address of their own."""
    return int(ip.rsplit(".", 1)[1]) if far(ip) and ip.rsplit(".", 1)[1].isdigit() else 0
HELD = {}      # whose PC held the matches our game was in, and when it asked for the last time (activity.py find_host)
AWAY = {}
def turned_away(ip):
    """May this refusal stand in the log? Once a minute for each, or somebody fills the disk with them."""
    now = time.time(); n = caller(ip) or ip
    if now - AWAY.get(n, -1e9) < 60: return False
    len(AWAY) > 99 and AWAY.clear(); AWAY[n] = now; return True
def talks(query, n):
    """May n say this in the chat? In their own name, or in that of a bot they bring; and on a star nobody talks into a match they are not in, but the star itself: it says when it is about to be updated."""
    import lineup
    try: c = int(json.loads(base64.urlsafe_b64decode(query))["copy"])
    except (ValueError, KeyError, TypeError, RecursionError): return False
    return (c == n or c in HELP and (n in HELP or n in (party().get("carrier"), party()["host"]))) and (c == n == party()["host"] and bool(party().get("nogame")) or not (c in PEOPLE and lineup.MATES and c not in lineup.MATES and doing().startswith("match")))
COUNTED = {}
def countable(n, query):
    """May n tell the end of one more match? One for each time our game asked where n's match is, and one more every two minutes, three at most in store, one from the start (a result may come late). Which number a match has is n's own word: until 30 Dec 2026 twenty made-up ones were twenty wins and what they bring. The same one told again is career.py's to know."""
    try: i = str(json.loads(base64.urlsafe_b64decode(query))["id"])[:60]
    except (ValueError, KeyError, TypeError, RecursionError): return True      # nothing in it to count
    now = time.time(); r = COUNTED.setdefault(n, [1.0, now, None, []])
    if i in r[3]: return True
    asked = HELD.get(n); r[0] = min(3.0, r[0] + max(0, now - r[1]) / 120 + (asked != r[2])); r[1:3] = now, asked
    if r[0] < 1: return False
    r[0] -= 1; r[3] = [*r[3][-11:], i]; return True
def answer(path, query, log, body=b"", ip=""):
    """Another server asks. -> bytes, or None for no."""
    if far(ip) and path not in OPEN: turned_away(ip) and log(f"another PC asked for {path[:40]!r}: refused"); return None
    if far(ip) and path in ("over", "live", "chest", "mission") and time.time() - HELD.get(caller(ip), -1e9) > 3600: turned_away(ip) and log("another PC told how a match went that we were not in: refused"); return None      # anybody in the party could have given us wins and losses. An hour: a result may come late
    no_game() and watch()
    if path == "seek": return seek().encode()
    if path == "tale": return tale(query)
    if path == "waiting": return waiting().encode()
    if path == "bar": import lineup; return lineup.bar().encode()
    if path == "bars": import lineup; return json.dumps(lineup.bars()).encode()      # tools/bar.py on this PC
    if path == "now": return json.dumps(now_()).encode()
    if path == "people": import star; return json.dumps(star.people() if no_game() else {}).encode()
    if path == "mps":                    # our own game
        if body:
            h, _, m = body.decode().partition("\n"); old = MPS.get(query, ("", ""))
            if m and not h.split("\t")[-1] in ("", None) and any(x.decode(errors="replace").split("\n")[0].split("\t")[-1] == h.split("\t")[-1] for _, x in others(f"mps1?{query}")): h = "0\t0\t"   # the words are the creator's, learnt from us
            MPS[query] = h, m; log(f"console session {query}: {'member ' + m.split(chr(9))[0] if m else 'left'}")
        return session(query)
    if path == "since": return f"{time.time() - SOUGHT[1]:.0f}".encode() if SOUGHT[1] else b"never"      # seconds since it began its last search
    if path == "over" and far(ip) and not countable(caller(ip), query): turned_away(ip) and log("another PC told of more matches than there can have been: refused"); return None
    if path == "over": import career; return career.hear(query, log)
    if path == "live": import career; return career.hear(query, log, True)
    if path == "chest": import career; return career.unbox(query, log)      # the host of the Lighthouse: our player opened it
    if path == "mission" and far(ip) and HELD.get(caller(ip)) != max(HELD.values(), default=None): turned_away(ip) and log("another PC told of a mission that is not on it: refused"); return None      # only who holds the place we are in now
    if path == "mission" and "mission" in OPEN: import beyond; return beyond.hear(query, log)
    if path == "beyond": return b"yes" if os.environ.get("D1_PVE") == "1" == os.environ.get("D1_STORY") else b"no"      # may we come into a place with the game's enemies? (beyond.py fit())
    if path == "chat": import chat; return chat.hear(query, log, caller(ip)) if not far(ip) or talks(query, caller(ip)) else b"no"
    if path == "standing": return standing().encode()
    if path == "seats": import chat; return json.dumps(chat.seats()).encode()
    if path == "teams": import chat; return json.dumps(chat.here()).encode()
    if path == "say": import chat, urllib.parse; s, _, t = urllib.parse.unquote(query).partition(":"); chat.send(s, t, log); return b"said"      # a bot's head (tools/words.py)
    if path == "few": import activity; return str(activity.few()).encode()
    if path == "sought": import lineup; return (f"{SOUGHT[0]:x}".encode() if SOUGHT[0] else b"none") if ME == lineup.boss() or query else ask(lineup.boss(), "sought?own") or b"none"      # which list the person last searched: the bots go there too (tools/regroup.py)
    if path == "way": import lineup; return ((lineup.way() if no_game() else lineup.own()) or "none").encode()
    if path == "lineup": 
        import lineup
        if no_game(): import star; return star.answer(caller(ip), query)
        if PARTY and ME != lineup.boss() and not far(ip): v = lineup.view(bots=True); return (f"{v[0]} {v[1]} {','.join(map(str, v[2])) or '-'} {','.join(map(str, v[3]))}" if v else "none").encode()      # tools/regroup.py on the PC of a guest who brings the bots: the host's word
        w = lineup.way(); c = lineup.cast(w); return (f"{w or 'both'} {c[0]} {','.join(map(str, c[1])) or '-'} {','.join(map(str, lineup.BOTS))}" if c else "none").encode()      # tools/regroup.py
    if path in ("posts", "spare", "supply"):      # a star's: which bot goes where (tools/regroup.py), may this one leave its match, why does this search have none (waiting())
        import lineup
        if no_game():
            import star; n = int(ip.rsplit(".", 1)[1]) if ip.rsplit(".", 1)[-1].isdigit() else 0
            return json.dumps(star.posts()).encode() if path == "posts" else star.supply(n) if path == "supply" else star.spare(n) if n in HELP else b"stay"
        return ask(lineup.boss(), path) if PARTY and not far(ip) and ME != lineup.boss() and party().get("nogame") else None
    if path in ("fireteam", "ft", "number") and TOGETHER:
        import fireteam
        if path == "fireteam": return fireteam.told(body)
        if path == "number": return str(fireteam.number(int(query, 16))).encode() if re.fullmatch("[0-9a-f]{1,16}", query) else b"0"
        return fireteam.MINE[0].encode() if fireteam.ON and fireteam.MINE[1] and fireteam.MINE[0] else None      # only from orbit: nobody is joined in the middle of a match
    if path == "mps1": return "\n".join(MPS[query]).encode() if query in MPS else None
    if path == "ads" and no_game(): import star; return json.dumps(star.ads(caller(ip))).encode()
    if path == "ads" and far(ip) and (n := caller(ip)) in PEOPLE and party()["state"] == "joined": 
        import lineup
        if n != lineup.boss() and lineup.starred() and n not in lineup.starred() and n not in ((lineup.view(True) or ()) + ((),) * 5)[4]: return b"[]"      # on a star, and not of our group: a version from before would come in all the same
    if path == "ads": return json.dumps([dict(a, id=i) for i, a in ADS.items() if time.time() - a["at"] < 3600]).encode()
    if path == "names": return named(body) if not far(ip) else None
    if path == "friends" and NATIVE: return pals().encode() if not far(ip) else None
    if path == "xuid": return (f"{xuid():x}".encode() if xuid() else b"none" if starry() else None) if TOGETHER or starry() else None      # none: a PC that only brings bots never had a game that made one
    if path == "who": return f"{MINE:x}".encode() if int(query, 16) == xuid() else None
    if path == "look" and query in ("6", "7") and TOGETHER: import fireteam; return fireteam.delivery(int(query))
    if path == "look":
        t = game(); return look_of(t.player, int(query), log) if t else None
