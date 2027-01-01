# SPDX-License-Identifier: GPL-2.0-or-later
"""Real fireteams: what the game asks our server about one (28 Dec 2026, D1_FIRETEAM=1).
Family 7 of a person: how to reach the fireteam they are in. The game asks for it when it joins somebody (exe+0x6bd870) and gives up after ten seconds without. Root {account, KEY}, body {KEY, 78 bytes to connect by, silo}. KEY is the PartyNonce of the leader's console session: with another one not a packet is sent.
Family 6 of a person: who is in that fireteam, for the panel of somebody's details. Layouts, KEY and the order of the 78 bytes: Destiny 1 Preservation Project / Project Tiger (d1-responder/src/party.rs, d1-account/src/families/fireteam.rs, GPL-2.0-or-later).
Everything in family 7 comes out of the console session the leader's game wrote itself (shim/src/mps.rs, near.py mps). The 78 bytes hold the key of the connection: they go to whoever joins, never into a log."""
import json, re, struct, time
import patient, near
ON = near.os.environ.get("D1_FIRETEAM") == "1"; SILO = 0x5001; LETTERS = "0123456789abcdefghijklmnopqrstuv"      # SILO: field 5 of our sign-on (1) | 0x5000; the game says 20481 in every log
MINE = ["", False]      # the console session our game's party has, as its shim says it, and whether it is in orbit
def record(t):
    """TransportDescription of a session -> security id 8, addresses 36, key 16, session id 18. Each field is padded to whole letters, five bits each, lowest first."""
    at = 0
    def field(n):
        nonlocal at; c = (8 * n + 4) // 5; x = t[at:at + c]; at += c
        if len(x) < c: raise ValueError
        return (sum(LETTERS.index(y) << 5 * i for i, y in enumerate(x)) & (1 << 8 * n) - 1).to_bytes(n, "little")
    try: sid, sec, key, ln = (field(n) for n in (18, 8, 16, 2)); adr = field(36) if ln == b"\x24\0" else b""
    except ValueError: return None
    return sec + adr + key + sid if at == len(t) and adr else None
def open_():
    """(KEY, record) of the session our fireteam is in, or None."""
    if not MINE[0]: return None
    try: c = json.loads(near.session(MINE[0]).decode(errors="replace").split("\n")[0].split("\t", 2)[2]); r = record(str(c["TransportDescription"])); k = str(c["PartyNonce"]); return (int(k.replace("-", ""), 16), r) if r and re.fullmatch("[0-9A-Fa-f]{8}-[0-9A-Fa-f]{8}", k) else None
    except (ValueError, KeyError, IndexError, TypeError): return None
def leader():
    """Who leads the fireteam we are in on the star; 0: we are in none."""
    try:
        with open(near.os.path.join(near.os.environ.get("D1_USER") or ".", "leader.txt")) as f: return int(f.read())      # tests without a star
    except (OSError, ValueError): return near.party().get("teams", {}).get(near.ME, 0)
def names():
    """{number: name} of everybody on the star."""
    try:
        with patient.look(near.party_file(), wait=.3) as h: return {int(w[1]): w[2] for w in (x.rstrip("\r\n").split("\t") for x in h) if w[0] == "person" and len(w) >= 5 and w[1].isdigit()}
    except (OSError, ValueError): return {}
def mates():
    """{number: name} of our fireteam, ourselves included, the leader first. Not those who are only on their way into it."""
    l = leader(); o = {}; c = near.party().get("coming") or ()
    try:
        with open(near.party_file(), encoding="utf-8") as h: o = {int(w[1]): w[2] for w in (x.rstrip("\r\n").split("\t") for x in h) if w[0] == "person" and len(w) >= 7 and w[1].isdigit() and l and w[4] == str(l) and int(w[1]) not in c}
    except (OSError, ValueError): pass
    return dict(sorted(o.items(), key=lambda x: x[0] != l)) or {near.ME: near.os.environ.get("D1_PLAYER") or "Guardian"}
def delivery(fam):
    """Family 6 or 7 of our own player, with the numbers as they go over the line: near.outward must not touch it, the others in family 6 have theirs already."""
    import objects, schema
    me = near.ACCOUNT + (near.OFF << 32)
    if not (ON or fam == 6 and near.NATIVE): return None      # 6 also without joining: the panel of a friend says "In Orbit" for everybody until it has this
    if fam == 7:
        x = open_()
        if not x: return None
        k, r = x; body = struct.pack("<QI", k, 78) + r; body += bytes(0x90 - len(body)) + struct.pack("<Q", SILO)
        return objects.family(7, me, [(0x3AE14227, me, schema.encode(0x8080192C, struct.pack("<QQ", me, k), set())), (0xA7952170, k, schema.encode(0x80801899, body, set()))])
    if fam == 6:
        return panel(me, objects.PLATE + (near.OFF << 32), [(n, name, near.emblem_of(n)) for n, name in mates().items()])
def panel(who, card, people):
    """Family 6 of `who`, whose plate card is `card`: the panel looks there where they are, and shows people = [(number, name, emblem)] (exe+a90b80: 48 bytes each, +0 the account, +8 the emblem, +0xA the name)."""
    import objects, schema; m = bytearray(1000); struct.pack_into("<Q", m, 0, card)
    for i, (n, name, e) in enumerate(people[:12]): struct.pack_into("<QH", m, 8 + 48 * i, near.ACCOUNT + (n - 1 << 32), e); b = name.encode("utf-16-le")[:30]; m[18 + 48 * i:18 + 48 * i + len(b)] = b
    return objects.family(6, who, [(0x7C570C6C, who, schema.encode(0x808018DC, struct.pack("<QQ", who, card), set())), (0xCD35804D, card, schema.encode(0x8080188A, bytes(m), set()))])
def told(body):
    """Our own game, once a second (shim/src/party.rs): its session and whether it is in orbit. -> the leader of our fireteam and the session of theirs, or "-"."""
    a = body.decode(errors="replace").split("\t"); MINE[:] = a[0][:99], a[-1] == "1"; l = leader()
    if not l:      # nobody is with us on the star any more. "stay": we led it and the others are all on their own now, so they are the ones who go; our game keeps the fireteam it has
        t = near.party().get("teams", {}); s = BEFORE[0] == near.ME and not any(t.get(n) for n in BEFORE[1]); return b"-\tstay" if s else b"-\t"
    BEFORE[:] = l, {n for n, x in near.party().get("teams", {}).items() if x == l} - {near.ME}
    x = MINE[0].encode() if l == near.ME else near.ask(l, "ft")
    if l != near.ME: follow(l, x == MINE[0].encode() and bool(x) and near.ME not in (near.party().get("coming") or ()))      # our shim says the leader's session from the moment it tries
    return f"{l}\t".encode() + (x if x and re.fullmatch(rb"[\w-]{1,99}", x) else b"")
BEFORE = [0, set()]      # who led our fireteam when we last had one, and who else was in it
WITH = [0, ""]      # whose fireteam our game is really in, and its session
def group():
    """The number at +0x28 of our card: the roster draws one row for everybody with the same one. The leader's, once the games are really together."""
    return WITH[0] if ON and WITH[0] and WITH[1] == MINE[0] else near.ME
def follow(l, same):
    """Whoever is taken along does not search themselves: their game sends no search to our server. For the star, the bots and the end of a match we are where the leader is, so their list counts as ours."""
    s = near.state()
    if same: WITH[:] = l, MINE[0]      # the leader tells it only from orbit, and may be out of it a moment before us: it holds for as long as our game keeps that session
    if WITH != [l, MINE[0]] or s == "setup:orbit": return
    try: x = json.loads(near.ask(l, "now") or b""); what = int(str(x["sought"]), 16); began = time.time() - float(x["since"])
    except (ValueError, TypeError, KeyError): return
    if what != near.SOUGHT[0] or abs(began - near.SOUGHT[1]) > 5: near.SOUGHT[:] = what, began
def number(x):
    """The number of whoever has this Xbox user number, 0: nobody here."""
    a = near.account_of(x); return (a - near.ACCOUNT >> 32) + 1 if a else 0
