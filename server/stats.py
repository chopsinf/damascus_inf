# SPDX-License-Identifier: GPL-2.0-or-later
"""stats.py: the page STATS in the game's settings (shim/src/stats.rs): every Crucible match of this account's own player, for good.
Three parts. The host of a match, whoever that is, keeps for everybody how often they killed, fell and helped, apart for people and bots (match.py heard() calls killed, fell and helped; the kills and deaths are the scoreboard's own, "seat X killed seat Y").
That goes along in the letters that bring bounties and rewards to every player's own server (career.py live, results; near.py "live" and "over"). There hear() writes it down, on this PC, whoever held the match.
stats.json beside the account: a line that says since when, then one line for each match. stats.txt is what the page reads: everything added up already.

What counts: a death by one's own hand, by the map or by a teammate is a death, but neither people nor bots killed: it stands under Everybody only. Private matches stand apart and are in no other number.
Somebody who leaves keeps the kills and deaths they had by then, and the match counts as one that was not won. A match whose host was gone in the middle keeps its kills too, but was neither won nor lost."""
import base64, json, os, re, sys, threading, time
import patient, near
KINDS = (("Super", "0x7225dcf5"), ("Grenade", "0x2454d47c"), ("Melee", "0x1389b1ca", "0x1de23d6a", "0xfb76245a"), ("Auto Rifle", "0xd0945716"), ("Hand Cannon", "0x2d48c7c1"), ("Pulse Rifle", "0x4fc93b16"), ("Scout Rifle", "0x10657965"), ("Shotgun", "0x461f4620"), ("Sniper Rifle", "0xf56f6e6e"), ("Fusion Rifle", "0x421ef1ad"), ("Sidearm", "0xcc4f434d"), ("Heavy weapon", "0xe73c1b15"))
GUNS = {n: e for n, *l in KINDS[3:] for e in l}      # what the console's report of a kill calls it (jobs.py SEEN, MELEE). New ones only at the end: the file has their numbers
EMPTY = dict(pk=0, pd=0, pa=0, bk=0, bd=0, ba=0, s=0, ps=0, bs=0)      # kills, deaths, assists with people and with bots on the other side; the most kills in one life: all, of people, of bots
QUIET, SHORT, MOST = 150, 20, 60      # seconds without a word from the host until a match is over for us (it tells every 15, and the result for two minutes); a match shorter than this has no result (match.py go()); seconds between a match's end in the log and our result
# ---- the host of a match
def who(seat): return bytes(seat.join[0x20:0x28])
def kind(account):
    """p: a person, b: a bot."""
    import match; return "b" if match.copy_of(account) in match.bot_numbers() else "p"
def of(match, account):
    d = match.__dict__.setdefault("versus", {}); k = account[::-1].hex()
    if k not in d: d[k] = dict(EMPTY, life=[0, 0, 0], w={})
    return d[k]
def careful(f):
    """What is only counted for a page must never stop a match."""
    def g(match, *a):
        try: return f(match, *a)
        except Exception as e: match.log(f"   STATS FAILED: {f.__name__}: {type(e).__name__} {e}")
    return g
@careful
def killed(match, account, victim, names):
    x, v = of(match, account), kind(victim); x[v + "k"] += 1; i = 1 + (v == "b")
    for j, k in ((0, "s"), (i, v + "s")): x["life"][j] += 1; x[k] = max(x[k], x["life"][j])
    n = next((n for n, (_, *l) in enumerate(KINDS) if any(h in names for h in l)), None)
    if n is not None: k = f"{v}{n}"; x["w"][k] = x["w"].get(k, 0) + 1
@careful
def fell(match, account, by=None):
    """by: the account of the enemy who did it; None: nobody did."""
    x = of(match, account); x["life"] = [0, 0, 0]
    if by is not None: x[kind(by) + "d"] += 1
@careful
def helped(match, account, victim): of(match, account)[kind(victim) + "a"] += 1
@careful
def sheet(match, o):
    """{account: what this page wants of them}, those who left among them. o: career.sheet()."""
    here = {who(h): (h.team, match.stats.get(n, {}), 0) for n, h in match.seats.items()}; there = match.__dict__.setdefault("played", set()); there.update(here)
    l = {**{a: (g["team"], g["stats"], 1) for a, g in match.gone.items() if a in there}, **here}; top = sorted(match.points.values(), reverse=True); draw = len(top) > 1 and top[0] == top[1]; r = {}
    for a, (team, s, left) in l.items():
        x = of(match, a); foes = [kind(b) for b, y in l.items() if b != a and (y[0] != team or not match.rule["teams"])]; k = a[::-1].hex()
        r[k] = dict(k=s.get("kills", 0), d=s.get("deaths", 0), a=s.get("assists", 0), sc=s.get("score", 0), left=left, won=(o or {}).get(k, {}).get("won", 0) if not left else 0, draw=int(draw), fp=foes.count("p"), fb=foes.count("b"), w=x["w"], **{i: x[i] for i in EMPTY})
    return r
def extra(match, o):
    """What career.letter() takes along: the sheet, the map's number, and whether it was a private match."""
    a = getattr(match, "asked", None); mode = getattr(a, "mode", -1); return dict(st=sheet(match, o) or {}, map=getattr(a, "index", -1), private=int(400 <= mode <= 423 and not getattr(a, "side", 0)))      # a mix has a private match's number, but a side (host.py)
def went(match, log):
    """Somebody left in the middle: everybody hears it now, as the last one takes the match along."""
    if match.phase != 3 or not match.began: return
    import career
    try: m = career.letter(match, career.sheet(match) or {})
    except Exception as e: return log(f"   STATS FAILED: went: {type(e).__name__} {e}")
    threading.Thread(target=lambda: (hear(m, log, True), list(near.others(f"live?{m}"))), daemon=True).start()
# ---- our own player's server
LOCK = globals().get("LOCK") or threading.RLock(); BOOK = globals().get("BOOK") or {}      # BOOK: the file as it was read: since, filled, lines, matches {number: match}, open (the match that goes on)
def ours():
    """A bot keeps no book, and neither does a test copy unless D1_CAREER=1 (career.hear)."""
    import lineup; return os.environ.get("D1_CAREER") == "1" or not (near.no_game() or near.ME >= 12 and near.ME not in lineup.GUESTS or near.ME in lineup.BOTS)
def path(name): return os.path.join(os.environ.get("D1_USER") or ".", name)
def put(name, text):
    """Never a half-written file: a new one beside it, then in its place."""
    f = path(name)
    with open(f + ".new", "w", encoding="utf-8", newline="\n") as h: h.write(text); h.flush(); os.fsync(h.fileno())
    for n in range(40):
        try: return os.replace(f + ".new", f)
        except PermissionError:      # the page is reading it
            if n == 39: raise
            time.sleep(.02)
def line(x): return json.dumps(x, separators=(",", ":"), ensure_ascii=False)
def read(log=print):
    """The book, from the file at the first time. One that cannot be read is moved aside, never thrown away, and a new one begins. One that Windows refuses is looked at again later ("late"): until then the matches are only kept here, and nothing is written over it."""
    with LOCK:
        late = BOOK.get("of") == path("stats.json") and BOOK.get("late")
        if BOOK.get("of") == path("stats.json") and not late: return BOOK
        if late: return again(log)
        BOOK.clear(); BOOK.update(of=path("stats.json"), since=int(time.time()), filled=0, open=None, lines=[], matches={}, new=True)
        try:
            with patient.look(path("stats.json"), wait=1) as h: l = h.read().splitlines()
        except FileNotFoundError: return BOOK
        except PermissionError as e: log("   STATS: the file is refused, later once more"); BOOK["late"] = time.time() + 5; return BOOK      # refused is not broken: it stays where it is
        except (OSError, UnicodeDecodeError) as e: l = [repr(e)]
        try:
            top = json.loads(l[0]); assert top["stats"] == 1; o = top.get("open"); assert o is None or sound(o); m = {}
            for t in l[1:]: x = json.loads(t); assert sound(x); m[x["id"]] = x
            BOOK.update(since=int(top["since"]), filled=int(top["filled"]), open=o, matches=m, lines=[line(x) for x in m.values()], new=False)
        except (ValueError, KeyError, TypeError, AssertionError, IndexError, AttributeError, RecursionError) as e:
            aside = f"stats.broken-{time.strftime('%Y%m%d-%H%M%S')}.json"
            try: os.replace(path("stats.json"), path(aside)); log(f"   STATS: the file could not be read ({type(e).__name__}), it is {aside} now and a new one begins")
            except OSError as e: log(f"   STATS: the broken file cannot be moved: {e}"); BOOK["shut"] = True      # then nothing is written over it either
        return BOOK
def again(log):
    """The file was refused before. Once it can be read, what came meanwhile is put to it."""
    if time.time() < BOOK["late"]: return BOOK
    try: patient.look(path("stats.json"), wait=.1).close()
    except FileNotFoundError: pass
    except OSError: BOOK["late"] = time.time() + 5; return BOOK
    was = dict(BOOK); BOOK.clear(); b = read(log)
    if b.get("late"): BOOK.clear(); BOOK.update(was, late=time.time() + 5); return BOOK
    b.update({k: v for k, v in was.items() if k not in ("of", "since", "filled", "open", "lines", "matches", "new", "late")}); x = b["open"]; b["matches"].update(was["matches"]); b["open"] = was["open"] or x
    if x and was["open"] and was["open"]["id"] != x["id"] and x["id"] not in b["matches"] and x["t"] - x.get("from", x["t"]) >= SHORT: b["matches"][x["id"]] = dict({k: v for k, v in x.items() if k != "from"}, end="left")      # our server ended in the middle of that one
    b["lines"] = [line(x) for x in b["matches"].values()]; return b
def sound(x): return isinstance(x["id"], str) and isinstance(x["mode"], str) and isinstance(x["w"], dict) and isinstance(x["end"], str) and all(isinstance(x[k], int) for k in ("t", "map", "k", "d", "a", "fp", "fb", *EMPTY))
def save(log=print, page=True):
    b = read(log)
    if b.get("late") and not b.get("asks"): b["asks"] = True; threading.Thread(target=later, args=(log,), daemon=True).start()
    if b.get("shut") or b.get("late"): return
    try: put("stats.json", "\n".join([line(dict(stats=1, since=b["since"], filled=b["filled"], open=b["open"])), *b["lines"]]) + "\n"); page and put("stats.txt", told(list(b["matches"].values()), b["since"]))
    except OSError as e: log(f"   STATS: not written: {e}")
def later(log):
    """The file was refused when something was to be written: looked at until it is free, also when no other match comes."""
    while True:
        time.sleep(5)
        with LOCK:
            if not read(log).get("late"): save(log); return
def keep(x, log=print):
    """One match more, or in place of what was only supposed of it. -> was it new?"""
    b = read(log); was = b["matches"].get(x["id"])
    if was and (was["end"] not in ("cut", "left") or x["end"] in ("cut", "left") and x["k"] + x["d"] + x["a"] <= was["k"] + was["d"] + was["a"]): return False
    b["matches"][x["id"]] = x
    if was: b["lines"] = [line(y) for y in b["matches"].values()]
    else: b["lines"].append(line(x))
    log(f"   STATS: {x['mode']}, {x['end']}: {x['k']} kills, {x['d']} deaths, {x['a']} assists; against people {x['pk']}:{x['pd']}, bots {x['bk']}:{x['bd']}"); return True
def number(x, top): return max(0, min(int(x), top))
def understood(q):
    """Our own line of a letter from a host, who may be anybody: (match, left?), or None if we are not in it. Only numbers that can have happened."""
    import match; m = json.loads(base64.urlsafe_b64decode(q)); i, mode, me = str(m["id"]), str(m["mode"]), f"{near.MINE:016x}"
    if not re.fullmatch(r"\d{1,3}-\d{1,12}", i) or not re.fullmatch(r"[A-Za-z' ]{3,40}", mode) or match.base(mode) not in match.MODES: return None
    x = (m.get("st") or {}).get(me); old = x is None and me in m["who"]      # old: a host from before this page. What was done to whom is not known then: the match stands under Everybody only
    if x is None and not old: return None
    if old: z = m["who"][me]; x = dict(k=z["kills"], d=z["deaths"], a=z["assists"], sc=z["score"], won=z["won"], s=(z.get("most") or {}).get("kill", 0))
    r = dict(id=i, t=int(time.time()), mode=mode, map=number(m.get("map", 0), 9999), priv=int(m.get("private", 0) == 1), sc=number(x.get("sc", 0), 1000000), **{k: number(x[k], 500) for k in ("k", "d", "a")}, **{k: number(x.get(k, 0), 500) for k in EMPTY}, fp=number(x.get("fp", 0), 31), fb=number(x.get("fb", 0), 31))
    r["w"] = {f"{k[0]}{int(k[1:])}": number(n, 500) for k, n in list((x.get("w") or {}).items())[:40] if re.fullmatch(r"[pb]\d{1,2}", str(k)) and int(k[1:]) < len(KINDS)}
    for k in "kda":
        if r["p" + k] + r["b" + k] > r[k]: raise ValueError("more than all")
    r["end"] = "won" if x.get("won") == 1 else "draw" if x.get("draw") == 1 else "lost"; return r, x.get("left") == 1
def player():
    """The character that plays: "number class", as the select screen has it; "" if no game is there."""
    t = near.game(); p = t and t.player
    try: return f"{p.slots[p.at].get('id', p.at)} {p.cls()}" if p and p.slots else ""
    except (AttributeError, IndexError, KeyError, TypeError): return ""
def hear(q, log, now=False):
    """A letter from the host of a match. now: it still goes on. Writing happens on a thread of its own: this may be the host's own, in the middle of the match."""
    try:
        if not ours() or not (z := understood(q)): return
        x, left = z; c = player()
        with LOCK:
            b = read(log); o = b["open"]; same = bool(o) and o["id"] == x["id"]; x["who"] = o["who"] if same and o.get("who") else c or (o or {}).get("who", "")
            if not now:
                if left: x["end"] = "left"
                new = keep(x, log); same and b.update(open=None)
                if new or same: threading.Thread(target=write, args=(log,), daemon=True).start()
                return
            if x["id"] in b["matches"] and b["matches"][x["id"]]["end"] not in ("cut", "left"): return      # a late letter
            if o and not same: close(log)
            x["end"] = "left" if left else ""; x["from"] = o["from"] if same else x["t"]; b["open"] = x; b["heard"] = time.time()
            if not same or left and o["end"] != "left" or time.time() - b.get("wrote", 0) > 10 and any(o[k] != x[k] for k in "kda"): threading.Thread(target=write, args=(log, False), daemon=True).start()
            if not b.get("waits"): b["waits"] = True; threading.Thread(target=wait, args=(log,), daemon=True).start()
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError, RecursionError) as e: log(f"   STATS: a letter nobody understands: {e!r}"[:160])
def write(log, page=True):
    with LOCK: read(log)["wrote"] = time.time(); save(log, page)
def close(log, gone=False):
    """The match that went on ended without a word. gone: with our own server, so it was us who left."""
    b = read(log); x = b["open"]; b["open"] = None
    if not x or x["t"] - x.pop("from", x["t"]) < SHORT or time.time() - b.get("closed", 0) < 120: return False      # the last: a host who makes up one match after another gets no further than with results (near.countable)
    b["closed"] = time.time()
    x["end"] = "left" if gone or x["end"] == "left" else "cut"; return keep(x, log)
def wait(log):
    while True:
        time.sleep(5)
        with LOCK:
            b = read(log)
            if b["open"] is None: b["waits"] = False; return
            if time.time() - b.get("heard", 0) > QUIET: close(log); b["waits"] = False; save(log); return
def begin(log):
    """The game is there (bap.py): what stood open when this server last ended is closed, the page gets its numbers, and once the logs of this copy are read."""
    if not ours(): return
    try:
        with LOCK:
            b = read(log)
            if b.get("begun"): return
            b["begun"] = True; b["open"] and b.get("heard") is None and close(log, True); save(log)
        if not b["filled"] and not b.get("late"): fill(log)
    except Exception as e: log(f"   STATS FAILED: begin: {type(e).__name__} {e}")
# ---- once: what the logs of this copy still know
FIRST = (26, 1228, 2212)      # the build from which a fall from the map was no kill of whoever stood near (match.py fallen())
def fill(log, folder=""):
    """The matches that were held on this PC, out of its last logs. Only where our seat is certain: this server had one number all the time, and exactly one seat was kept for its account."""
    f = near.log_of(".server.log"); d = os.path.dirname(f) if f else ""; d = folder or d; l = []
    for n in sorted(os.listdir(d)) if d else ():
        if re.fullmatch(r"\d{8}-\d{6}\.server\.log", n) and os.path.join(d, n) != f:
            try: l += past(os.path.join(d, n))
            except (OSError, ValueError, IndexError, KeyError) as e: log(f"   STATS: {n} is left out: {type(e).__name__} {e}")
    with LOCK:
        b = read(log); have = [x["t"] for x in b["matches"].values()]; l = [x for x in l if all(abs(x["t"] - t) > 60 for t in have)]
        if l: b["matches"] = {x["id"]: x for x in sorted((*l, *b["matches"].values()), key=lambda x: x["t"])}; b["lines"] = [line(x) for x in b["matches"].values()]; b["since"] = min(b["since"], min(x["t"] for x in l))
        b["filled"] = 1; save(log); log(f"   STATS: {len(l)} matches out of the logs")
def past(f):
    """The matches of one server log, in which our own seat is certain."""
    import lineup, match; q = os.path.basename(f); start = time.mktime((*(int(q[i:j]) for i, j in ((0, 4), (4, 6), (6, 8), (9, 11), (11, 13), (13, 15))), 0, 0, -1)); me, build, r, g, mix = set(), None, [], None, False; bots = {*near.HELP}; last = (); new = []; num = re.compile(r"seat (\d+)")
    def end(how):
        nonlocal g
        if g and g["away"] and not 0 < g["over"] < g["away"]: how = "left"
        if g and g["mine"] is not None and g["on"] and (g["k"] or g["d"] or how in ("won", "lost")) and g["pk"] + g["bk"] <= g["k"] and g["pd"] + g["bd"] <= g["d"]:
            foes = [c for n, c in g["kinds"].items() if n != g["mine"] and (g["alone"] or g["team"].get(n) != g["team"].get(g["mine"]))]
            if foes and len(set(foes)) == 1 and foes[0]: g[foes[0] + "a"] = g["a"]      # the log does not say against whom somebody helped: known only where all the others were of one kind
            r.append(dict(id=g["id"], t=int(g["t"]), mode=g["mode"], map=g["map"], priv=g["priv"], sc=0, **{k: g[k] for k in ("k", "d", "a", *EMPTY)}, fp=foes.count("p"), fb=foes.count("b"), w=g["w"], end=how, who="", past=1))
        g = None
    with open(f, encoding="utf-8", errors="replace") as h:
        for n, l in enumerate(h):
            n % 4000 or time.sleep(.002)      # the game beside it goes first
            if " GAME: " in l or " MATCH: " in l or " reports: " in l or "STUN step" in l or " CAREER: " in l or " introduces itself: " in l or build is None and " build 26." in l: pass
            else: continue
            at, _, t = l.strip().partition(" "); t = t.strip()
            if t.startswith("build "): build = tuple(map(int, t[6:].split(".")[:3])); continue
            if t.startswith("STUN step"): z = re.search(r"from 127\.0\.0\.(\d+):", t); z and me.add(int(z[1])); continue
            if t.startswith("MATCH: "):
                z = re.match(r"MATCH: ([A-Za-z' ]+) \((\d+)\) on .* \((\d+)\), world pvp_", t); end("cut"); was, mix = mix, " is a mix" in t      # one of a mix's modes has a private match's number
                if z and match.base(z[1]) in match.MODES: g = dict(EMPTY, id="", t=0, mode=z[1], map=int(z[3]), mine=None, on=False, over=0, alone=not match.rules(z[1])["teams"], kinds={}, team={}, k=0, d=0, a=0, w={}, life=[0, 0, 0], away=0, left=set(), priv=int(400 <= int(z[2]) <= 423 and not was))
                continue
            if g is None: continue
            if t.startswith("introduces itself: "): new.append(t[19:].split()[0][64:80]); continue
            now = start + float(at)
            if t.startswith("CAREER: ") and g["over"] and (z := re.match(re.escape(g["mode"]) + r" (won|lost),", t[8:])): end(z[1] if now - g["over"] < MOST else "cut"); continue
            if " reports: " in t and t.startswith("seat "): last = (int(num.match(t)[1]), t.partition(" reports: ")[2].split(", ")); continue
            if not t.startswith("GAME: "): continue
            t = t[6:]; z = num.match(t); s = int(z[1]) if z else None
            if s is not None and re.fullmatch(r"seat \d+, team \d+", t):      # somebody no seat was kept for: who it is stands in their introduction just before, if it was the only one
                if len(new) == 1 and len(new[0]) == 16 and not g["kinds"].get(s) and s != g["mine"]: c = (int.from_bytes(bytes.fromhex(new[0])[::-1], "big") - near.ACCOUNT >> 32) + 1; g["kinds"][s] = "b" if c in bots else "p" if c in near.PEOPLE else None
                new = []
            if s is not None and (y := re.search(r" is held for account ([0-9a-f]{16})$", t)):
                c = (int(y[1], 16) - near.ACCOUNT >> 32) + 1; own = len(me) == 1 and c in (1, *me)      # in here our own has the numbers of copy 1 (match.py copy_of)
                if own: g["mine"] = s if g["mine"] in (None, s) else -1
                g["kinds"][s] = "p" if own or c not in bots else "b"
            elif s is not None and (y := re.match(r"seat \d+(?:, team (\d+)$| is in team (\d+) )", t)):
                g["team"][s] = int(y[1] or y[2]); g["left"].discard(s)
                if s == g["mine"]: g["away"] = 0
            elif s is not None and t.endswith(" is free again") or s is not None and "is free again, nobody came" in t: 
                if s in g["left"] and s != g["mine"]: g["kinds"][s] = None      # one that nobody left in this match: the last match says it, two minutes late
                elif g["away"]: end("left")
            elif s is not None and " is back with " in t and g["mine"] is not None and s != g["mine"] and g["away"]: g["mine"] = -1      # perhaps we came back in another seat
            elif t.startswith("phase 3 "): g["on"] = True; g["t"] = now; g["id"] = f"{next(iter(me), 0)}-{now:.0f}"
            elif t.startswith("phase 6 "): g["over"] = now; g["t"] = now
            elif s is not None and re.fullmatch(r"seat \d+ left", t):
                g["left"].add(s)
                if s == g["mine"]: g["away"] = now
            elif s is not None and (y := re.match(r"seat (\d+) (?:killed seat (\d+)|died by their own hand|was killed by somebody who has left)", t)) and g["on"] and not g["over"]:
                a, b = int(y[1]), int(y[2]) if y[2] else None
                if b is not None and a == g["mine"]:
                    c = g["kinds"].get(b); g["life"][0] += 1; g["s"] = max(g["s"], g["life"][0])
                    if c: i = 1 + (c == "b"); g[c + "k"] += 1; g["life"][i] += 1; g[c + "s"] = max(g[c + "s"], g["life"][i])
                    q = next((q for q, (_, *o) in enumerate(KINDS) if c and last and last[0] in (a, b) and any(e in last[1] for e in o)), None)
                    if q is not None: g["w"][f"{c}{q}"] = g["w"].get(f"{c}{q}", 0) + 1
                elif (b if b is not None else a) == g["mine"]: g["life"] = [0, 0, 0]; c = g["kinds"].get(a) if b is not None else None; c and g.__setitem__(c + "d", g[c + "d"] + 1)
            elif t[:1] == "{" and g["mine"] is not None and (y := re.search(rf"[{{ ]{g['mine']}: {{'score': \d+, 'kills': (\d+), 'deaths': (\d+), 'assists': (\d+)", t)): g["k"], g["d"], g["a"] = map(int, y.groups())
            if g and g["mine"] == -1: g = None
            if g and t.startswith("phase 8 "): g["away"] and end("cut"); g = None      # over without a result of ours: too short, or no game was there
    g and not g["over"] and end("cut")
    return r if build and build >= FIRST and len(me) == 1 and next(iter(me)) not in bots else []
# ---- the page
def maps():
    """{number of an activity: its name}"""
    if not MAPS:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "activities.tsv"), encoding="utf-8") as h: MAPS.update({int(w[0]): w[2] for w in (l.split("\t") for l in h) if w[0].isdigit() and len(w) > 2 and w[2] != "-"})
    return MAPS
MAPS = {}
def ratio(a, b): return f"{a / max(1, b):.2f}"
def day(t, year=True): x = time.localtime(t); return f"{x.tm_mday} {'January February March April May June July August September October November December'.split()[x.tm_mon - 1]}" + (f" {x.tm_year}" if year else "")
def told(l, since):
    """stats.txt, one thing a line, words between tabs: since DAY, 1 if matches out of the logs are among them | mode NUMBER NAME | who NUMBER NAME | match NUMBER, when, mode, map, how it ended, kills deaths assists for everybody, people, bots |
    sum AGAINST MODE WHO, matches, wins, losses, kills, deaths, assists, K/D, KDA, wins in a hundred, best streak, numbers of the last ten matches, kills by what did it. AGAINST 0 everybody, 1 people, 2 bots; MODE and WHO 0: all. What never was has no line."""
    l = sorted(l, key=lambda x: x["t"]); count = {}; priv = "Private matches"
    for x in l: count[priv if x["priv"] else x["mode"]] = count.get(priv if x["priv"] else x["mode"], 0) + 1
    modes = [m for m in sorted(count, key=lambda m: (m == priv, -count[m], m))]; people = list(dict.fromkeys(x["who"] for x in l if x.get("who"))); cls = [p.partition(" ")[2].capitalize() or "Guardian" for p in people]
    name = [c if cls.count(c) == 1 else f"{c} {cls[:i + 1].count(c)}" for i, c in enumerate(cls)]; o = [f"since\t{day(since)}\t{int(any(x.get('past') for x in l))}"] + [f"mode\t{i + 1}\t{m}" for i, m in enumerate(modes)] + [f"who\t{i + 1}\t{n}" for i, n in enumerate(name)]; S = {}; used = set()
    for n, x in enumerate(l):
        p = bool(x["priv"]); m = 1 + modes.index(priv if p else x["mode"]); w = 1 + people.index(x["who"]) if x.get("who") else 0; side = 1 if x["fp"] else 2 if x["fb"] else 0
        for a in range(3):
            c = "" if not a else "pb"[a - 1]; k, d, h = (x[c + i] for i in "kda")
            if a and a != side and not k + d + h: continue
            for key in {(a, i, j) for i in ((m,) if p else (0, m)) for j in (0, w)}:
                z = S.setdefault(key, dict(n=0, won=0, lost=0, k=0, d=0, a=0, s=0, l=[], w={}))
                if a in (0, side): z["n"] += 1; z["won"] += x["end"] == "won"; z["lost"] += x["end"] in ("lost", "left"); z["l"].append(n)
                z["k"] += k; z["d"] += d; z["a"] += h; z["s"] = max(z["s"], x[c + "s"])
                for q, v in x["w"].items():
                    if not a or q[0] == c: z["w"][int(q[1:])] = z["w"].get(int(q[1:]), 0) + v
    for (a, m, w), z in sorted(S.items()):
        t = z["l"][-10:][::-1]; used.update(t); full = z["won"] + z["lost"] + sum(l[n]["end"] == "draw" for n in z["l"])
        o.append("\t".join(map(str, ("sum", a, m, w, z["n"], z["won"], z["lost"], z["k"], z["d"], z["a"], ratio(z["k"], z["d"]), ratio(z["k"] + z["a"] / 2, z["d"]), f"{100 * z['won'] / full:.0f} %" if full else "-", z["s"], ",".join(map(str, t)), ",".join(f"{KINDS[q][0]}:{v}" for q, v in sorted(z["w"].items(), key=lambda y: -y[1]))))))
    for n in sorted(used): x = l[n]; o.append("\t".join(map(str, ("match", n, f"{day(x['t'], False)}, {time.strftime('%H:%M', time.localtime(x['t']))}", ("Private " if x["priv"] else "") + x["mode"], maps().get(x["map"], ""), dict(won="Victory", lost="Defeat", draw="Draw", left="Left").get(x["end"], "Cut off"), *(x[c + i] for c in ("", "p", "b") for i in "kda")))))
    return "\n".join(o) + "\n"
if __name__ == "__main__":      # python server/stats.py LOGS USER: the matches in the server logs of the folder LOGS into the book in USER, only while no game is open. What the book has already stays as it is
    import subprocess
    if "damascus_inf.exe" in subprocess.run(["tasklist"], capture_output=True, text=True, errors="replace").stdout.lower(): sys.exit("Close the game first: it writes this book itself.")
    d, os.environ["D1_USER"] = map(os.path.abspath, sys.argv[1:3]); fill(print, d)
