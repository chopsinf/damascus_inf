# SPDX-License-Identifier: GPL-2.0-or-later
"""Destiny's main service connection ("BAP"), a TCP stream of frames: u8 version 1, u8 mode, u32be size, payload.
Mode 2 = plain (greeting and login), mode 1 = AES-128-GCM (tag first). Message = u16be type, u32be sequence, [u16be status in replies], body.
Protocol facts from the reference project (ps4/design/bap-transport.md, crates/d1-bap, GPL-2.0-or-later); this is a rewrite.
Requests are answered strictly in order: the game only matches replies against its oldest open request."""
import json, time, hmac, importlib, os, socket, struct, threading
import near, objects, activity, aes, fireteam, resets
LOGIN_KEYS = (bytes(16), bytes(16))          # must equal the two keys in the sign-on reply (d1server.signon)
PUTTING = threading.Lock(); SAVE = os.path.join(os.environ['D1_USER'], 'account.json') if os.environ.get('D1_USER') else None
ACCOUNT = 0xD100000000000001                 # our made-up account number
NAMES = {0x1e: "greeting", 0x19: "login", 0x79: "register for updates", 0x12e: "register relay client", 0xfa: "echo", 0x0a: "world server request", 0x0c: "subscribe",
         0x0e: "unsubscribe", 0x12: "client config", 0x15: "purchased offers", 0x17: "account id translation", 0x20: "user message", 0xab: "telemetry", 0x2a: "matchmaking", 0x22: "skill", 0x06: "start activity host", 0x10: "find activity host", 0x1d: "challenge answer"}

# ---- account replies. The bit layout and base bodies for build 56578 are the reference project's (crates/d1-bap/src/lib.rs). ----
# Unlock flags, as positions in this build's own flag table (at most 50). The first eight are what maps and modes ask for, 98 being the Crucible's place in the
# director; 2815 stands for a passage to the Trials of Osiris; 5642 opens the maps only PlayStation had (Sector 618, Icarus: `rule 149` on the live link shows what an activity asks for). The rest is the list the reference project uses for its test accounts; 2539 strikes, 2549 Moon to Reef, 3558 Moon, 3587 Venus.
# Never 308 and 3391: both are bans, and closed the Tower and the Lighthouse (Project Tiger's docs/UNLOCK-FLAGS.md; served here until 26 Dec 2026). 305 and 3389 close the patrols, for which there is nothing here.
# 5810 is Control's place on the Crucible page. The game gives and takes it by itself, a week each in turn with Clash (table 0x80a63adc, new every Tuesday), and every list on our page goes by it (shim/src/director.rs DOOR): so it is always given.
FLAGS = (98, 5642, 2815, 5810, 2480, 2497, 4998, 2311, 419, 440, 834, 2668, 5021, 5998, 6029, 305, 433, 2539, 2549, 2669, 2670, 3389, 3520, 3527, 3531, 3533, 3534, 3535, 3536, 3544, 3558, 3568, 3587, 3594, 3595)
if objects.ESTATE: FLAGS = tuple(f for f in FLAGS if f != 2815)      # with the estate a passage to the Trials is there while one is held (career.now); without it everybody has one, always
if "1" in (os.environ.get("D1_PVE"), os.environ.get("D1_STORY")): FLAGS = (*FLAGS[:2], 435, 2566, *(f for f in FLAGS[2:] if f not in (305, 3389)))      # with the game's enemies (pve.py): 305 and 3389 are what closes the patrols, "activity_failed_to_load_missing_permissions" (seen 28 Dec 2026); 435 and 2566 are asked for by missions, strikes and patrols (read from the running game, 29 Dec 2026, activity 306 refused without them)
GROWN = 2566      # "this character is at level 40". The game sets it by itself from the character's own track, 117, at its last step (Ad Astra, lovingly, Jim: 2026-10-14-quest-native-scalars.md), so somebody from the beginning must not be told it: the Spark of Light then has no Use at all (seen 31 Dec 2026, a Razer, in the Tower), and Trials, the Iron Banner and King of the Mountain, the only activities that ask for it, were open at level 1. The ready-made ones have no track and need it from here (career.now)
LATE = (2561,) if os.environ.get("D1_PVE") == "1" else ()      # like 2566 a flag no calendar and no place of the character has; only Blighted Chalice on the Moon asks for it, beside 5525 (the April Update, by the calendar). Whether one sees that node goes by the quest line (jobs.finished)
PROLOGUE = os.environ.get("D1_PROLOGUE") == "1"      # tests only: 2838 "the prologue is still to come", without 836 "it was seen" (activity 233 asks for just that). For real it belongs to one character: estate's story.py
if PROLOGUE: FLAGS = (2838, *FLAGS)
BASE_503 = "180000000d1000000000000010000000000000000bfffffffffffffffc0000000000000002095806 2f8134f81a3f81b8f8342f8a6cf8d3ff939df976ef978df0220000000100"
BASE_205 = "1bfffffffffffffffc0000000000000002095806 2f8134f81a3f81b8f8342f8a6cf8d3ff939df976ef978df0220000000100"
CLOCK = os.environ.get("D1_CLOCK") != "0"      # on for people; tools/env.sh turns it off for copies nobody sits at (the Trials page at weekends gets in the way of their clicks). It needs director.rs of 27 Dec 2026, 07:00: by the clock the playlist above changes, all five are Trials there
def unlocks(base, at, flags=FLAGS, values=()):
    """Rewrites the flag list inside a base body: 6-bit count at bit `at`, then 20 bits each: 1, index ^ 0x8000 (16), 1, value+1 (2). Value 2 = unlocked."""
    b = bytes.fromhex(base); bits = "".join(f"{x:08b}" for x in b); old = int(bits[at:at+6], 2)
    end = at + 6 + 20 * old; worth = "".join(f"1{i ^ 0x8000:016b}1{v ^ 0x80000000:032b}" for i, v in values)      # behind the flags one bit, then up to 50 values (how far a quest is) in the same way: Project Tiger, d1-bap splice_values
    import strikelist; off = strikelist.flags()[1]      # modifiers that are to be off although the game has them on by itself: value 1
    bits = bits[:at] + f"{len(flags):06b}" + "".join(f"1{i ^ 0x8000:016b}1{'10' if i in off else '11'}" for i in flags) + bits[end:end+1] + f"{len(values):06b}" + worth + bits[end+7:]
    if CLOCK:      # as resets.py moves it, so that the game's own new day comes at noon; the clock (layout 0x80801941 field 1, Unix seconds): the vendors pick their stock by it, and the game's own release calendar runs on it. It was 0 until 27 Dec 2026. Field 0 before it is the record's key: change that and the sign-in ends with "record not found"
        now = at - 71; assert bits[now:now+64] == "0" * 64; bits = bits[:now] + f"{int(resets.game()):064b}" + bits[now+64:]
    bits = bits.rstrip("0"); bits += "0" * (-len(bits) % 8); return bytes(int(bits[i:i+8], 2) for i in range(0, len(bits), 8)) + b"\0"
OK_RESULT = bytes.fromhex("1800000000")               # "result: fine", shared by 504, 701 and 702
ANSWERS = {104: 0x808018F8, 105: 0x80801702, 305: 0x808016EA, 402: 0x80801953, 403: 0x80801834, 404: 0x808018AB, 405: 0x80801719, 406: 0x80801A40, 502: 0x808017F9, 504: 0x80801845, 505: 0x80801886, 506: 0x80801736, 601: 0x808017AB,
           701: 0x8080189B, 702: 0x8080194D, 801: 0x80801720, 802: 0x8080183D, 803: 0x80801792, 804: 0x808019EA, 901: 0x80801888, 903: 0x8080183A, 904: 0x808019B8, 905: 0x808019BC, 1201: 0x80801817, 1501: 0x808018A8, 1801: 0x80801042, 1802: 0x80801044, 1803: 0x80801047}   # number -> layout of its reply (reference project, queuez-replication.md)
def wanted(player):
    """Every flag this character has, the most important first. The first 50 go into messages 503 and 205, the rest into the account's own list (objects.with_money)."""
    import beyond, career, jobs, story, strikelist; FLAGS = (*globals()["FLAGS"], *(f for l in strikelist.flags() for f in l))      # with the week's modifiers: 15 at most, so that all are among the first 50
    low = __import__("shelf").flags()      # last: if there is no room for all, a card one cannot take is seen, and nothing else is missing
    if player.beside():      # 503 and 205 are asked for once, before one of the characters is chosen, and stay: what they do not share goes into the account's own list (objects.Player.spare)
        pages = story.books(); return list(dict.fromkeys((*(f for f in FLAGS if f not in pages and f != GROWN), *career.flags(player), *jobs.flags(player), *beyond.flags(player), *strikelist.stories(), *LATE, *low)))
    return [f for f in dict.fromkeys((*FLAGS, *player.flags, *career.flags(player), *jobs.flags(player), *beyond.flags(player), *strikelist.stories(), *LATE, *low)) if not PROLOGUE or f != 836]
def world(n, more=(), values=()):
    """Body of the reply to world server message n, or None when there is no answer yet."""
    FLAGS = [f for f in globals()["FLAGS"] if not more or f in more]      # what wanted() leaves out goes by the character and stays out: level 40, and the pages of the Director (story.flags). Until 31 Dec 2026 they were all put back here, and the Moon, Venus and Mars were open to a level 1 character
    if n == 503: return unlocks(BASE_503, 301, sorted(list(dict.fromkeys((*FLAGS, *more)))[:50]), values)
    if n == 205: return unlocks(BASE_205, 141, sorted(list(dict.fromkeys((*FLAGS, *more)))[:50]), values)
    if n in ANSWERS:      # every message the game can send: one left without an answer blocks the queue, and the NEXT answer ends the connection ("failed to find recipient"). 305 comes before Inspect, 1501 with a report
        import schema
        return schema.encode(ANSWERS[n], bytearray(schema.SIZE[ANSWERS[n]][0]), set())      # "fine", everything else empty

FIRST = (402, 403, 405, 406, 601, 801, 802, 804, 901, 903, 904, 905)      # what a character has is another after these. The real servers sent the change first and then the answer, which names the change (all of more than 200 in recordings of 2026, Ad Astra; the same in Project Tiger's, investment_ops.rs, GPL-2.0-or-later).
# Until 30 Dec 2026 the answer came first: the game took its next order against the old backpack, and ten quick clicks on one emblem were ten orders, of which nine were refused without a word
def named(n, r, version):
    """The answer with the number of the change it stands for; 402's says 0. One that was refused looks the same with the number the game has already: it completes any answer of this sort without looking into it, and one with an error in it would only fail the request (Project Tiger, docs/state/vendors.md). What it cannot buy it greys out by itself, out of what it has."""
    if n not in ANSWERS or n in (402, 601): return r
    import schema
    m = bytearray(schema.SIZE[ANSWERS[n]][0]); struct.pack_into("<i", m, 4, version); return schema.encode(ANSWERS[n], m, set())
def date(p):
    """What clock stands in a 503 or 205 as it goes out, read back from it, for the log: "Tue 2027-01-05 09:05", the game's own time (its day begins at 9:00)."""
    v = int.from_bytes(p, "big"); n = len(p) * 8; k = 301 - 71 if p[:1] == bytes.fromhex(BASE_503[:2]) else 141 - 71; t = v >> n - k - 64 & (1 << 64) - 1; return time.strftime("%a %Y-%m-%d %H:%M", time.gmtime(t)) if t else "none"
def frame(mode, p): return struct.pack(">BBI", 1, mode, len(p)) + p
def reply(kind, seq, body=b"", status=200): return struct.pack(">HIH", kind, seq, status) + body
def login_reply(seq, seed, key):
    """Hands the game its channel key: length, iv, AES-CBC(seed 12 + key 16), HMAC-SHA256 over all of it."""
    iv = os.urandom(16); p = seed + key; n = 16 - len(p) % 16
    ct = aes.cbc(LOGIN_KEYS[0], iv, p + bytes([n]) * n); b = struct.pack(">I", len(ct) + 48) + iv + ct
    return reply(0x1a, seq, b + hmac.digest(LOGIN_KEYS[1], b, "sha256"))
def fresh(log, seen=[0]):
    """activity.py, loaded again if the file changed."""
    m = os.path.getmtime(activity.__file__)
    if m != seen[0]:
        try:
            if seen[0]: importlib.reload(activity); log("activity.py loaded again")
        except Exception as e: log("activity.py is broken, the old one stays:", repr(e))
        seen[0] = m
    return activity
class Counter:
    """Per-direction message number: 12 bytes, little-endian, plus one after every message."""
    def __init__(s, seed): s.n = int.from_bytes(seed, "little")
    def take(s): v = s.n.to_bytes(12, "little"); s.n = (s.n + 1) % (1 << 96); return v

AFAR = {0x1e, 0x19, 0xfa, 8}      # what a game on another PC says here: good day, its login, still there, and the words to the match's host. All its other business it has with the server beside it (34 such connections in the log of a night's matches, not one other word)
class Talk:
    home = False      # the connection of the game beside this server, which has its account from here (family 4). Not every one from this PC is: who holds a match has a second one here as a player of it, and the bots have theirs (near.game)
    far = False      # from another PC (near.far): without this rule it could have played with the account here, sold its things and changed its files
    def __init__(s, c, log, far=False): s.far = far; s.c, s.log, s.key, s.pushes, s.player = c, log, None, 0, objects.Player(ACCOUNT, SAVE); s.due = None; s.asking = set(); s.lock = threading.RLock(); s.seen = {}; s.vers = {}; s.plate = objects.clan_of(); far or near.TALKS.append(s)
    def exact(s, n):
        b = b""
        while len(b) < n:
            d = s.c.recv(n - len(b))
            if not d: raise EOFError
            b += d
        return b
    def send(s, p, plain=False):
        """plain: the numbers in it are already everybody's."""
        if near.OFF and not plain and p[:2] != b"\0\x09": p = near.outward(p)
        with s.lock: s.c.sendall(frame(1, (lambda x: x[-16:] + x[:-16])(s.key.encrypt(s.out.take(), p, None))) if s.key else frame(2, p))
    def push(s, body, what, plain=False):
        with s.lock: s.log(f"BAP -> push {what}, {len(body)} bytes"); s.send(struct.pack(">HI", 0x7b, s.pushes) + body, plain); s.pushes += 1
    def give(s, what, all_=False):
        """The profile again, as a change."""
        s.own((lambda: s.player.delivery(4, False)) if all_ else s.player.change, what)
    def own(s, make, what, new=False):
        """A delivery about this player: made, numbered and sent in one go. The game throws the player out ("queuez version out of order") if a change does not bear the very next number of its family; a fresh start sets it to 0 (tiger_release_final.exe +649D60).
        So the numbers are counted here, for each family: the player's own (Player.version, plates) also move when somebody else asks how he looks."""
        with s.lock:
            d = make(); f = d[7] if d else None
            if objects.ESTATE and d and not new and f not in s.vers: s.log(f"   {what}: not sent, the game does not follow family {f} now"); return None
            if d: s.push(s.number(d), what)
        return d
    def number(s, d):
        """The next number of its family on this connection. A fresh start may bear any and is 0; a change that does not follow the last one ends the session."""
        f = d[7]; s.vers[f] = 0 if d[20] & 1 else s.vers.get(f, 0) + 1; return d[:16] + struct.pack(">I", s.vers[f]) + d[20:]
    def drop(s, f, root):
        """Message 0x0e: the game stops following this. Until 28 Dec 2026 it was only said "fine", and everything went on being sent; it asks again (0x0c) and gets a fresh start then."""
        with s.lock:
            s.asking.discard((f, root)); s.seen.pop((f, root), None)
            if root == near.MINE and objects.ESTATE: s.vers.pop(f, None)
    def follow(s, f, root, d):
        """Another player's look, sent again whenever it changes: the game asks only once, and went on showing (and simulating) the old guns and perks."""
        if f not in (0, 6, 7) and not (f == 2 and near.NATIVE): return      # 2: the card a friend's row shows, where they are and whether one can join
        with s.lock:
            x = s.seen.get((f, root))
            if x: x[0] = d
            else: x = s.seen[f, root] = [d]; threading.Thread(target=s.keep, args=(f, root, x), daemon=True).start()
    def keep(s, f, root, x):
        while not s.over:
            time.sleep(2)
            if s.seen.get((f, root)) is not x: return      # the game does not watch it any more
            d = near.delivery(f, root)
            with s.lock:
                if d and s.seen.get((f, root)) is x and d != x[0]: x[0] = d; s.push(d, f"family {f} of another player, {root:x}, changed", True)
    def watch(s):
        """D1_OWN: hand over the items of that file whenever it changes."""
        s.had = objects.own(), objects.bag()
        while not s.over:
            time.sleep(1); new = objects.own(), objects.bag()
            if new != s.had and s.player.chosen: s.had = new; s.give(f"the profile with {len(new[0]) + len(new[1])} other items owned")
    had, due_at, waiting, back = None, 0.0, False, False
    def dress(s, why):
        """The profile and the look after a change of gear, once (watch() must not send the same again)."""
        s.had = objects.own(), objects.bag(); s.due_at = time.time() + 1.2; s.waiting = False; s.own(lambda: s.player.delivery(0), f"the look {why}"); s.give(f"the profile {why}")      # the look first: so did the real servers in all but one of some 90 recorded cases where both changed (Ad Astra, lovingly, Jim)
        if s.plate != objects.clan_of(): s.plate = objects.clan_of(); s.own(lambda: s.player.delivery(2), f"the name plate {why}")      # the clan stands on the plate too: without this a new one was not seen before the next start (the user, 27 Dec 2026)
    def closet(s):
        """closet.txt beside the account: orders for loadouts and vault, one a line (Player.order), from tools/closet.py. The last answer goes to closet.out."""
        d = os.path.dirname(s.player.path or "") or "."; f = os.path.join(d, "closet.txt")
        lone = told = made = has = worn = seen = ship = first = had = None; again = peek = 0; n = int(time.time() * 10); fresh_at = 0
        def put(n, t):
            with PUTTING:      # after a broken line the thread of the old connection may still be writing the same page
                with open(os.path.join(d, n + ".new"), "w", encoding="utf-8") as h: h.write(t)
                for _ in range(20):
                    try: return os.replace(os.path.join(d, n + ".new"), os.path.join(d, n))
                    except OSError: time.sleep(.02)      # the page is reading it
        import chat; crowd = None; crowd_at = plate_at = 0
        try: os.remove(os.path.join(d, "peek.txt"))      # from a game that ended while one was looked at
        except OSError: pass
        while not s.over:
            time.sleep(.15); chat.poll(d, s.log)
            if s.player.chosen and s.player.slots:      # for the page in the game (shim/src/pages.rs)
                try:      # peek.txt: the emblem looked at in the Enclave lies on the menu's name card as long as it is looked at (0: none)
                    with open(os.path.join(d, "peek.txt")) as h: q = int(h.read() or 0)
                except (OSError, ValueError): q = 0
                if q != peek: peek = q; objects.banner(q or s.player.emblem())
                if not s.waiting and objects.kind(s.player.gear.get(9)) != ship: ship, before = objects.kind(s.player.gear.get(9)), ship; before is not None and put("ship.txt", f"{ship}\n")      # gone to the game: the one in orbit is to follow (tryon.rs)
                import record
                if record.on() and time.time() >= s.due_at and record.left(s.player, near.state()): record.leave(s.player); s.log("   MISSION: left, its record is empty"); s.dress("with the activity behind")
                if objects.ESTATE and time.time() >= s.due_at and (t := __import__("uses").walk(s.player)): s.due_at = time.time() + 1.2; s.log(f"   PLACE: {t}"); s.give(f"the profile {t}")
                if (q := objects.feeds_itself(objects.kind(s.player.gear.get(7)))) != lone: lone = q; put("alone.txt", f"{int(q)}\n")      # for the special ammo at a respawn (shim/src/april.rs)
                t = s.player.shelf()
                if t != told:
                    told = t
                    put("loadouts.txt", t)
                if (w := (s.player.emblem(), *(s.player.stands() if objects.ESTATE else ()))) != worn: worn, before = w, worn; before and before[0] == w[0] or objects.banner(peek or w[0]); before is not None and s.own(lambda: s.player.delivery(2, False), "the name plate with another emblem, level or Light" if objects.ESTATE else "the name plate with another emblem")      # the menu's name card
                if fireteam.ON and time.time() > crowd_at:      # who is with us changes the card: one row of the roster for all of a fireteam, and how many still have room
                    crowd_at = time.time() + 1; x = fireteam.group(), len(near.mates())
                    if x != crowd: crowd, before = x, crowd; before is not None and s.own(lambda: s.player.delivery(2, False), "the name plate with another fireteam")
                if made != s.player.cls():
                    made = s.player.cls()
                    try: l = objects.builder(made)
                    except Exception as e: l = ""; s.log(f"   CLOSET FAILED: no list of items: {type(e).__name__} {e}")      # it ended this thread and with it every order, and the page showed the list of last time with the pictures of today (the second PC, 26 Dec 2026)
                    put("builder.txt", l)
                k = s.player.state()      # the list takes 20 ms: made anew every time it was 13 to 15 % of a core for every copy, bots and people, day and night (27 Dec 2026). Now when something it goes by has changed, and now and then all the same
                if k != seen or time.time() > again:
                    seen, again = k, time.time() + 10; t = s.player.mine()
                    if t != has: has = t; put("mine.txt", t)
                t = __import__("supplies").told(s.player) if objects.ESTATE else None
                if t != had: had = t; put("supplies.txt", t or "")
                t = s.player.beginning()
                if t != first: first = t; put("start.txt", t)      # a new character has an outfit to choose
            if s.player.chosen and s.player.slots and (time.time() > fresh_at or s.back):
                import career
                fresh_at = time.time() + 10; home, s.back = s.back, False
                if s.player.__dict__.get("ground") and near.doing().startswith(("orbit", "searching")) and __import__("engrams").home(s.player, s.log): s.waiting = True      # what was left lying
                if career.renew(s.player, home=home): s.log("   CARD: a new Trials Passage, no boons on it"); s.waiting = True
            if s.player.chosen and s.player.slots and time.time() > max(plate_at, s.due_at):
                plate_at = time.time() + 1; s.plate != objects.clan_of() and s.dress("with the clan that counts here")      # we came to a star or left it, or its owner has said something about us
            if s.waiting and s.player.chosen and time.time() >= s.due_at: s.dress("after orders for the closet")      # with three or four updates a second the game breaks after a minute or two, each time somewhere else (25 Dec 2026)
            if not s.player.chosen or not os.path.exists(f): continue
            try: os.replace(f, f + ".now")
            except OSError: continue
            with open(f + ".now", encoding="utf-8") as h: l = [x for x in h.read().splitlines() if x.strip()]
            r = [s.player.order(x) for x in l]; [s.log(f"   CLOSET {x}: {'done' if y['ok'] else y['why']}") for x, y in zip(l, r)]
            s.waiting |= any(y["changed"] for y in r)
            if s.waiting and time.time() >= s.due_at: s.dress("after orders for the closet")
            put("closet.out", json.dumps(r[-1] if r else {})); n += 1; q = next((x for x in r if not x["ok"]), r[-1] if r else None); put("closet.say", f"{n}\t{int(q['ok'])}\t{q['why']}\n" if q else "")      # of several orders the one that went wrong is told; the number goes on after a new start too: the page waits for one it has not seen
    over = False
    def again(s, f, root):
        """The game itself asks again only every 15 seconds, and until then that player is a shimmer without a body: so keep asking for it."""
        for _ in range(120):
            time.sleep(0.5)
            if s.over or (f, root) not in s.asking: break
            if d := near.delivery(f, root): s.push(d, f"family {f} of another player, {root:x}, late", True); s.follow(f, root, d); break
        s.asking.discard((f, root))
    def run(s):
        if s.player.path and not s.far: threading.Thread(target=s.closet, daemon=True).start(); threading.Thread(target=__import__("stats").begin, args=(s.log,), daemon=True).start()
        if (os.environ.get("D1_OWN") or os.environ.get("D1_BAGFILE")) and not s.far: threading.Thread(target=s.watch, daemon=True).start()
        while True:
            ver, mode, size = struct.unpack(">BBI", s.exact(6))
            if ver != 1 or size > 1 << 20: return s.log(f"BAP bad frame: version {ver} mode {mode} size {size}")
            p = s.exact(size)
            if mode == 1:
                if not s.key: return s.log("BAP encrypted message before login")
                p = s.key.decrypt(s.inn.take(), p[16:] + p[:16], None)
            kind, seq = struct.unpack_from(">HI", p); s.message(kind, seq, p[6:], p)
    reply = staticmethod(reply)
    def message(s, kind, seq, b, p=b""):
        if kind not in (0xfa, 8): s.log(f"BAP <- {NAMES.get(kind, 'UNKNOWN')} ({kind:#x}) seq {seq}, {len(b)} bytes: {b[:200].hex(' ')}")
        if s.far and kind not in AFAR: return s.log("   from another PC: refused")
        wire = b
        if kind != 8: b = near.inward(b)
        if kind == 0x1e: s.send(reply(0x1f, seq, bytes(128)))
        elif kind == 0x19:
            seed, key = os.urandom(12), os.urandom(16); s.send(login_reply(seq, seed, key))
            s.key = aes.AESGCM(key); s.out = Counter(seed); s.inn = Counter(seed[:11] + bytes([seed[11] ^ 1])); s.log("BAP channel is encrypted from here")
        elif kind in (0x79, 0xfa, 0x0e, 0x12e):
            if kind == 0x0e and len(wire) >= 9 and (objects.ESTATE or fireteam.ON or near.NATIVE): s.drop(*struct.unpack_from(">BQ", wire))
            s.send(reply(kind + 1, seq))
        elif kind == 0x0c and wire[0] in (6, 7) and (fireteam.ON or near.NATIVE) and struct.unpack_from(">Q", wire, 1)[0] == near.MINE:      # our own fireteam, with everybody's own numbers in it
            s.send(reply(0x0d, seq)); d = fireteam.delivery(wire[0]); d and s.push(d, f"family {wire[0]} of our own", True)
        elif kind == 0x0c:
            f, root = struct.unpack_from(">BQ", wire)
            s.send(reply(0x0d, seq)); s.home |= f == 4 and root == near.MINE; d = s.own(lambda: s.player.delivery(f), f"family {f}", True) if root == near.MINE else near.delivery(f, root)
            if d and root != near.MINE: s.push(d, f"family {f} of another player, {root:x}", True)
            if d and root != near.MINE: s.follow(f, root, d)
            else:
                s.log(f"   subscribed to family {f} of {root:#x}: NO ANSWER YET")
                if root != near.MINE and (f, root) not in s.asking: s.asking.add((f, root)); threading.Thread(target=s.again, args=(f, root), daemon=True).start()
        elif kind == 0x15: s.send(reply(0x16, seq))                      # no purchased offers
        elif kind == 0x20: s.send(reply(0x21, seq, b"\x20\x00"))         # one required number
        elif kind == 0x12: s.send(reply(0x13, seq, b"\x08\x00\x10\x00")) # two required numbers
        elif kind == 0x17 and len(b) >= 4 and b[2] in (1, 7):   # platform ids to accounts: kind 1 = Xbox user id (8 bytes), kind 7 = PlayStation name (36)
            n, w = struct.unpack_from(">H", b)[0], 8 if b[2] == 1 else 36; ids = [b[4+w*i:4+w*i+w] for i in range(n)]
            who = [(near.account_of(int.from_bytes(x, "big")) or 0) if b[2] == 1 else near.MINE for x in ids]     # nobody we know: 0, never "you"
            s.log("   " + ", ".join(f"{x.hex()} is {a:#x}" for x, a in zip(ids, who))); s.send(reply(0x18, seq, struct.pack(">HBB", n, b[2], 255) + b[4:4+w*n] + b"".join(struct.pack(">Q", a) for a in who)), True)
        elif kind == 0xab: pass                                          # telemetry takes no reply
        elif kind == 0x0a:
            other = sent = False; n = struct.unpack_from(">H", b)[0]; import career, jobs; r = world(n, wanted(s.player), jobs.early(s.player)); r and n in (503, 205) and s.log(f"   the date the game gets: {date(r)}")
            if n == 206:   # fetch family: family + 1 (4 bits), account (64 bits)
                v = int.from_bytes(wire[2:11], "big"); f, root = (v >> 68) - 1, v >> 4 & (1 << 64) - 1; other = root != near.MINE; d = near.delivery(f, root) if other else None if objects.ESTATE else s.player.delivery(f)
                if not other and objects.ESTATE:      # a delivery like any other: numbered and sent before the next one can be. Its number was not counted until 28 Dec 2026
                    with s.lock: d = s.player.delivery(f); d = d and s.number(d); s.send(reply(0x0b, seq, b[:2] + objects.fetch_reply(d))); sent = True
                s.log(f"   wants family {f} of {root:#x}: {'delivered with the reply' if d else 'nothing to give'}"); r = objects.fetch_reply(d)
                if other and d: s.follow(f, root, d)
            elif n == 501:   # create character: answer with its id; the list and profile follow
                i = s.player.create(b[2:]); s.log(f"   NEW CHARACTER: {s.player.look}; message {b.hex()}" if i else "   no room for a fourth character"); r = objects.Bits().raw(OK_RESULT[:4]).put(0, 4).put(i or objects.CHARACTER, 64).out(); s.due = "new"
            elif n == 105: a = struct.unpack_from(">H", b, 2)[0] - 0x8000; s.log(f"   watched cinematic {a}: flag {s.player.watched(a)}")
            elif n == 403: i = int.from_bytes(b[2:10], "big"); c = s.player.equip(i); s.log(f"   EQUIP item {i:x}: " + ("no such item" if c is None else f"content {c}")); c is not None and __import__("steps").look(s.player, log=s.log); s.due = "equip" if c is not None else None
            elif n == 801:      # a node bought: the boons of the Trials Passage, and what gear and subclasses have learned
                i, k = int.from_bytes(b[2:10], "big"), b[10] - 0x80
                try:
                    if i != 0xD100000000010000 + career.PASSAGE: s.log(f"   NODE bought: {s.player.node_bought(i, k)}"); s.due = "equip"
                    else: s.log(f"   BOON {career.buy(s.player, k)} bought (node {k}), {career.of(s.player)['coins']} coins left"); s.due = "equip"
                except ValueError as e: s.log(f"   node {k} of item {i:x} not bought: {e}")
            elif n == 802: i, k = int.from_bytes(b[2:10], "big"), b[10] - 0x80; z = s.player.choose(i, k); s.log(f"   PERK node {k} of item {i:x}: {z or 'not known'}"); s.due = "equip" if z else None
            elif n == 502: i = int.from_bytes(b[2:10], "big"); z = s.player.delete(i); s.log(f"   delete character {i:x}: {z or 'no such character, nothing deleted'}; message {b.hex()}"); s.due = "gone" if z else None
            elif n == 504 and not s.player.chosen: i = int.from_bytes(b[2:10], "big"); ok = s.player.select(i); ok and near.ME in __import__("lineup").BOTS and (n_ := s.player.meet()) and s.log(f"   LIGHT of the people here: {n_}, ours too"); s.log(f"   PLAYS character {i:x}: {s.player.look if ok else 'no such one'}"); s.due = "chosen" if ok else None
            elif n == 505: s.player.leave(); s.due = "left"; s.log("   CHANGE CHARACTER: back to the choice")      # the game goes there once its account names no character any more
            elif n == 402:      # item action: is it one of a kind? (1 bit), its id (64), its content index (16), which action (32); 1 = dismantle, as in the reference project
                v = int.from_bytes(b[2:17].ljust(15, b"\0"), "big"); i, a = v >> 55 & (1 << 64) - 1, (v >> 7 & 0xFFFFFFFF) - (1 << 31)
                import jobs
                if i == 0xD100000000010000 + career.PASSAGE: (career.throw if objects.ESTATE else career.discard)(s.player); s.log("   CARD: thrown away, " + ("Brother Vance has a new one" if objects.ESTATE else "a new Trials Passage")); s.due = "equip"
                elif (z := __import__("uses").tried(s.player, b[2:])): s.log(f"   USED: {z[1]}"); s.due = "equip" if z[0] else None      # a thing out of a stack
                elif (z := __import__("orders").drop(s.player, i) or __import__("factions").drop(s.player, i) or __import__("engrams").drop(s.player, i) or jobs.end(s.player, i)): s.log(f"   JOB {i:x}, action {a}: {z}"); s.due = "equip"
                else:
                    try: c = s.player.dismantle(i); s.log(f"   DISMANTLED item {i:x}: content {c}, action {a}"); s.due = "equip"
                    except ValueError as e: s.log(f"   not dismantled, action {a}: {e}")
            elif n == 601 and objects.ESTATE:      # walked over an engram (engrams.py)
                r, z = __import__("engrams").taken(s.player, b[2:]); s.log(f"   ENGRAM taken up: {z}"); s.due = "equip"
            elif n == 406:      # lock (bit 0) or track (bit 1) an item: its flags as they shall be
                import schema
                m, _, _ = schema.decode(0x80801A03, b[2:]); i, f = struct.unpack_from("<Q", m, 8)[0], struct.unpack_from("<I", m, 24)[0]; s.player.mark(i, f); s.log(f"   MARKED item {i:x}: flags {f}"); s.due = "equip"
            elif n in (901, 904):      # at a vendor: buy (vendor, sale) or an answer to a question of theirs (vendor, question); bounties and quests so far
                import jobs, career
                v, k = b[2] - 0x80, struct.unpack_from(">H", b, 3)[0] - 0x8000
                try: z = (jobs.buy(s.player, v, k) or career.sale(s.player, v, k)) if n == 901 else jobs.answer(s.player, v, k, jobs.chosen(b)); z and __import__("steps").look(s.player, log=s.log); s.log(f"   VENDOR {v}, {'sale' if n == 901 else 'question'} {k}: {z or 'not known here'}; message {b.hex()}"); s.due = "equip" if z else None
                except ValueError as e: s.log(f"   VENDOR {v}, {k}: not done, {e}")
            elif n in (903, 905) and __import__("refund").on():      # give something back to a vendor
                try: s.log(f"   VENDOR, {'sold' if n == 903 else 'returned'}: {__import__('refund').asked(s.player, n, b[2:])}"); s.due = "equip"
                except ValueError as e: s.log(f"   VENDOR, message {n}: not done, {e}; message {b.hex()}")
            elif n == 804:      # infusion: +0 the item, +8 the node, +16 the one that is used up
                import schema
                m, _, _ = schema.decode(0x80801A1F, b[2:]); i, k = struct.unpack_from("<Q", m, 0)[0], struct.unpack_from("<Q", m, 16)[0]
                try: s.log(f"   INFUSED: {s.player.infuse(i, k)}")
                except ValueError as e: s.log(f"   not infused, {k:x} into {i:x}: {e}")
                s.due = "equip"
            elif n == 405:      # vault: +0 the vendor (26), +1 the kind of place it lies in now, +8 the item
                import schema
                m, _, _ = schema.decode(0x808018CE, b[2:]); i = struct.unpack_from("<Q", m, 8)[0]
                try: s.log(f"   VAULT: {s.player.carry(i, m[1], m[0])}")
                except ValueError as e: s.log(f"   VAULT: {i:x} from {m[1]:#x} not moved: {e}")
                s.due = "equip"
            elif n == 702:
                was = s.player.policy(); s.player.keep_state(b[2:]) and s.log(f"   the character's own state saved, {len(b) - 2} bytes"); now = s.player.policy()
                if now and was and was[3] and not now[3] and now[0] > 5: s.back = True      # out of a match (forbidden by 0x1 on the way) and into orbit: eleven free places, in a match five or none
                if near.NATIVE and s.home and now and now != was: s.log(f"   FIRETEAM says the game: free places {now[0]}, who may join {now[2]}, forbidden by {now[3]:#x}, {now[8]} in it"); s.own(lambda: s.player.delivery(2), "the name plate with the fireteam")
            elif n == 701 and s.player.keep_settings(b[2:]): s.log("   settings saved")
            s.log(f"   world server message number {n}:", "NO ANSWER YET" if r is None else f"answered, {len(r)} bytes")
            if n in FIRST and s.home and r is not None:
                if s.due == "equip": s.due = None; s.dress("with other gear on")
                r = named(n, r, s.vers.get(4, 0))
            if r is not None and not sent: s.send(reply(0x0b, seq, b[:2] + r), other)
            if s.due == "equip": s.due = None; s.dress("with other gear on")
            if s.due == "gone": s.due = None; s.own(lambda: s.player.delivery(4, False), "the account without the deleted one")      # the list with the cards the game fetches again itself (Project Tiger, publication.rs)
            if s.due == "left": s.due = None; s.again_ = True; s.own(s.player.left, "the account without a character")
            if s.due and n in (206, 504) and getattr(s, "again_", False): s.again_ = False; s.due = None; s.give("another character's profile", True); s.own(lambda: s.player.delivery(0), "another character's look")
            if s.due and n in (206, 504): base = s.due == "new"; s.due = None; s.own(lambda: s.player.delivery(4, base), "the character's profile")
        elif not fresh(s.log).message(s, kind, seq, b, p): s.log("   NO ANSWER YET")
def breaker(log):
    """D1_BREAK=FILE, for tests only (tools/errortest.py): what goes wrong on purpose. The file holds one order: `version` a change of family 4 that does not bear the next number (the game throws the player out), `cut` every connection of the game ended, `match` only the one it has as a player of its own match, `mute` SECONDS nothing is answered."""
    f = os.environ["D1_BREAK"]
    while True:
        time.sleep(.1)
        try:
            with open(f) as h: a = h.read().split()
            os.remove(f)
        except OSError: continue
        l = [t for t in near.TALKS if not t.over]; log("BREAK", a, [(t.home, t.pushes) for t in l])
        if a[:1] == ["version"]:
            for t in l:
                if t.home:
                    with t.lock: t.vers[4] = t.vers.get(4, 0) + 5
                    t.give("a wrong number, on purpose")
        elif a[:1] == ["mute"]:
            [t.lock.acquire() for t in l]; time.sleep(float(a[1])); [t.lock.release() for t in l]
        else:
            for t in l:
                if a[:1] == ["cut"] or not t.home:
                    try: t.c.shutdown(socket.SHUT_RDWR)
                    except OSError: pass

def serve(host, port, log):
    l = socket.socket(); os.name == "nt" or l.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)      # a Mac keeps the port for half a minute after a server has ended, Windows does not
    for i in range(240):      # somebody has it, mostly the server from before in its last moment. Without this port the game hangs at the sign-in for ever, and nobody said why (28 Dec 2026)
        try: l.bind((host, port)); break
        except OSError as e: i or log("BAP waits for port", port, e); time.sleep(.25)
    else: log("BAP has no port", port); os._exit(3)      # tools/run.py and tools/crew.py start a server that has ended again; one without this port only looked alive
    l.listen(8); log("BAP listening on", port); os.environ.get("D1_BREAK") and threading.Thread(target=breaker, args=(log,), daemon=True).start()
    def one(c, a):
        log("BAP connection from", a)
        t = Talk(c, log, near.far(a[0]))
        try: t.far and c.settimeout(120); t.run()
        except (EOFError, OSError) as e: log("BAP connection ended", type(e).__name__)
        except Exception as e: log("BAP FAILED", repr(e), " <- ".join(f"{os.path.basename(x.filename)}:{x.lineno} {x.name}" for x in reversed(__import__("traceback").extract_tb(e.__traceback__)[-6:])))
        finally: t.over = True; c.close()
    while True: threading.Thread(target=one, args=l.accept(), daemon=True).start()
