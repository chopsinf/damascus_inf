# SPDX-License-Identifier: GPL-2.0-or-later
"""Text chat (the user, 26 Dec 2026): the game has none of its own, only voice. A line goes from one server to the others (near.py "chat"), never through the game, so whoever writes, person or bot, keeps the hands free.
In: user/chat.out, a line each `team|all TAB text`, from the box in the game (shim/src/chat.rs), or near.py "say" from the bots' heads (tools/words.py). Out: user/chat.txt, the last lines: number, ms, scope, mate|foe|me, name, text.
A team line goes only to the servers of that team; who is on which the match's host knows ("teams"). Without a match, or alone against all, everybody gets it."""
import base64, collections, json, os, threading, time
import near, objects
LINES = collections.deque(maxlen=40); LOCK = threading.Lock(); COUNT = [0]; ASKED = [0.0, {}]; LONGEST = 120; RECENT = collections.deque(maxlen=60); HEARD = collections.deque(maxlen=30)      # thirty lines in ten seconds is nobody typing
def clean(t): return " ".join("".join(c if c.isprintable() else " " for c in str(t)).split())[:LONGEST]
def name():
    """Who writes: the gamertag as everybody sees it; of a bot the one of its roster (tools/roster.py)."""
    n = near.party().get("called") if near.starry() and near.ME not in near.HELP else ""
    n = n or objects.player_file().get("name")
    if n: return clean(n)[:24]
    try:
        with open(os.path.join(os.environ.get("D1_USER", ""), "who.json"), encoding="utf-8") as h: return clean(json.load(h)["name"])[:24]
    except (OSError, ValueError, KeyError): return f"Guardian {near.ME}"
def here():
    """The match this server hosts: {copy: team}, or {}."""
    import host
    g = host.GAMES.get(near.HOST_ID)
    if not g or not g.seats or not g.rule["teams"]: return {}
    return {((int.from_bytes(h.join[0x20:0x28][::-1], "big") >> 32) & 0xFFFF) + 1: h.team for h in list(g.seats.values())}
def seats():
    """Who sits in the match this server hosts, or has a seat kept for coming back: the numbers of the copies. For the bots, who go home when no person is left (tools/regroup.py)."""
    import host
    g = host.GAMES.get(near.HOST_ID)
    if not g or g.phase >= 6: return []      # from the results on everybody goes by themselves
    return sorted({((int.from_bytes(w[:8][::-1], "big") >> 32) & 0xFFFF) + 1 for w in [bytes(h.join[0x20:0x28]) for h in list(g.seats.values())] + [bytes(w[16:24]) for w in list(g.held.values())]})
def teams():
    """{copy: team} of the match we are in; asked anew every two seconds at most."""
    if time.time() - ASKED[0] < 2: return ASKED[1]
    t = here()
    if near.ME not in t:
        for _, a in near.others("teams"):
            try: x = {int(k): v for k, v in json.loads(a).items()}
            except (ValueError, AttributeError, TypeError): continue
            if near.ME in x: t = x; break
        else: t = {}
    ASKED[:] = time.time(), t; return t
def put(scope, side, who, text):
    """A line for our own player, and for the bots' heads."""
    with LOCK:
        COUNT[0] += 1; LINES.append((COUNT[0], int(time.time() * 1000), scope, side, who, text)); d = os.environ.get("D1_USER")
        if not d: return
        f = os.path.join(d, "chat.txt")
        try:
            with open(f + ".new", "w", encoding="utf-8") as h: h.write("".join("\t".join(map(str, l)) + "\n" for l in LINES))
        except OSError: return
        for _ in range(10):
            try: return os.replace(f + ".new", f)
            except OSError: time.sleep(.01)      # somebody is reading it
def send(scope, text, log=print):
    """Our player says something."""
    text = clean(text); t = teams(); mine = t.get(near.ME)
    if not text: return
    scope = "all" if scope == "all" or mine is None else "team"; m = dict(id=f"{near.ME}-{time.time():.3f}", copy=near.ME, scope=scope, who=name(), text=text); q = base64.urlsafe_b64encode(json.dumps(m).encode()).decode(); put(scope, "me", m["who"], text); log(f"CHAT {scope} {m['who']}: {text}")
    def tell(n):
        if scope == "all" or t.get(n) == mine: near.ask(n, f"chat?{q}")
    near.watch(); [threading.Thread(target=tell, args=(n,), daemon=True).start() for n in sorted(near.UP["copies"])]
def hear(q, log=print, line=0):
    """Somebody else said something. line: the number whose line it came over, 0: from this PC. The name is that of the party's list, never the one in the message; near.py talks() has seen to it that nobody speaks for another."""
    try: m = json.loads(base64.urlsafe_b64decode(q)); i, n, scope, who, text = str(m["id"]), int(m["copy"]), "all" if m["scope"] == "all" else "team", clean(m["who"])[:24], clean(m["text"])
    except (ValueError, KeyError, TypeError, OverflowError): return b"no"
    if line or near.word(): who = clean(near.called(n))[:24] or (f"Bot {n}" if n in near.HELP else f"Guardian {n}")
    now = time.time(); HEARD.append(now)
    if len(HEARD) == HEARD.maxlen and now - HEARD[0] < 10: return b"too much"
    if i in RECENT or not text: return b"known"
    RECENT.append(i); t = teams(); put(scope, "mate" if scope == "team" or n in t and t[n] == t.get(near.ME) else "foe", who, text); return b"heard"
def poll(d, log=print):
    """What was written in the box."""
    f = os.path.join(d, "chat.out")
    if not os.path.exists(f): return
    try: os.replace(f, f + ".now")
    except OSError: return      # being written
    with open(f + ".now", encoding="utf-8", errors="replace") as h: l = h.read().splitlines()
    for x in l[-5:]: s, _, t = x.partition("\t"); send(s, t, log)
