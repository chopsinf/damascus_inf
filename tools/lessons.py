# SPDX-License-Identifier: GPL-2.0-or-later
"""How real people play, for the bots to learn from (the user, 30 Dec 2026: "make sure bots learn from every real player that plays on my star").
Written down by the program that plays the bots (player.py), from what the bots' own copies of the game are told of everybody in their match anyway. Nobody's game is asked for anything, no PC sends anything more, no server waits for it. A match without a bot in it is not seen.
On a star whose owner has switched it on (record-play.txt there) the lines of everybody who has not written `no` into app/user/play.txt (left_out()): their PC tells the star so (bridge.py), and the star tells the PC with the bots whose number may be written. A version that cannot say it counts as a no; somebody not known in the match: nothing at all.
Afterwards the match goes to that star (Post here, logbox.py), under a name of chance. The star looks at every word before it takes one in (settle()). Without a star, or on one without the switch: only somebody alone with bots, on their own PC, and nothing is sent.
user/record-play.txt (on a star mac/user/record-play.txt): `off` in it, and nothing is written; a number is the most megabytes kept (200), the oldest go first; a star writes and takes in only with this file.
In a recording there is no name, account, address, clan or word of the chat: p1, p2 .. are the people of one match and b1, b2 .. its bots, by chance and anew each time. logs/play/MAP-DATE.play.gz, private: tools/checkzip.py lets none into a release.
Lines:  T tenths since the beginning | WHO x y z (cm) health (100ths, 200 = full) low shots sees  |  K tenths killer victim weapon [precise]
  G WHO team, once for each
  B WHO class subclass skills ; three guns: kind, liked metres ; what the exotic armour does. Since play 2 (30 Dec 2026), at the beginning and when it changes: without it nobody could tell a shotgun's way in from a sniper's
  sees: numbers of the bots that have a free line to him; behind that of a bot its skill, what it is doing, the gun in its hands (g0 main, g1 special, g2 heavy) and which of grenade, super and melee it has. Behind that of the person at this PC the gun they hold, if their game says it; of people on other PCs it is not known, and nothing stands there
lessons.py table [FOLDER ..] [OUT=FILE]: works the table out of all recordings (server/data/lessons.json): a few dozen middle values, people only.
lessons.py show FILE: what is in one"""
import sys, os, subprocess, types, gzip, zlib, json, math, random, threading, time, collections, glob, re
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); HZ = 10; MOST = 200; MIN = 60      # MIN: seconds a match has to last to be kept
TOLD = {'HEAD': ('', 'map', 'mode', ''), 'ROW': ('', 'where you stand', 'where you stand', 'where you stand', 'your health', 'crouching', 'shots', 'when the bots can see you'), 'GUN': 'the gun in your hands', 'T': '', 'K': 'kills', 'G': 'your team', 'B': 'your class, subclass, kinds of guns', 'B SKILLS': 'your active skills', 'B ARMOUR': 'what your exotic armor does', 'NAME': 'date and time'}      # everything that is written down of a person -> how the question names it (main.py ASK). A new kind of thing goes in here and into the question; tools/lessonstest.py looks at a recording and at both
KINDS = (('melee', '1389b1ca', '1de23d6a', 'fb76245a'), ('super', '7225dcf5'), ('grenade', '2454d47c'), ('heavy', 'e73c1b15'), ('auto rifle', 'd0945716'), ('hand cannon', '2d48c7c1'), ('pulse rifle', '4fc93b16'), ('scout rifle', '10657965'), ('shotgun', '461f4620'), ('sniper', 'f56f6e6e'), ('fusion', '421ef1ad'), ('sidearm', 'cc4f434d'))
sys.path.append(os.path.join(R, 'server')); import numbering
PERSON = lambda n: n == 1 or n in numbering.PEOPLE      # the numbers of people; all others are test players
def wanted(root=R):
    """-> megabytes to keep, or 0: nothing is written."""
    for d in ('user', os.path.join('mac', 'user')):      # a PC, a star
        try:
            with open(os.path.join(root, d, 'record-play.txt'), encoding='utf-8', errors='replace') as h: t = h.read(200).strip().lower(); break
        except OSError: pass
    else: return 0 if os.path.isdir(os.path.join(root, 'mac', 'user')) else MOST      # a star has that folder: not by itself
    if t in ('off', 'no', '0'): return 0
    m = re.search(r'\d+', t); return min(5000, int(m[0])) if m else MOST
def place(root=R):
    if f := os.environ.get('D1_PARTY_FILE'): return os.path.dirname(f)      # as tools/crew.py
    d = os.path.join(root, 'mac', 'user'); return d if os.path.isdir(d) else os.path.join(root, 'user')      # a star, a PC
def yes(root=R):
    """user/play.txt, for the person at this PC: False with `no` in it (or anything but yes), None without the file."""
    try:
        with open(os.path.join(place(root), 'play.txt'), encoding='utf-8-sig', errors='replace') as h: return h.read(20).strip().lower() == 'yes'
    except OSError: return None
def agreed(root=R):
    """The numbers of those on the star who have said yes, as the star tells it (user/party.txt, written every three seconds). None: nothing is known. Whoever said no, was not asked yet or has a version from before the question is not among them."""
    f = os.path.join(place(root), 'party.txt')
    try:
        if time.time() - os.path.getmtime(f) > 20: return None
        with open(f, encoding='utf-8', errors='replace') as h: l = [x.split('\t') for x in h.read(60000).split('\n')]
        return {int(n) for x in l if x[0] == 'writes' and len(x) > 1 for n in x[1].split(',') if n.isdigit()}
    except (OSError, ValueError): return None
def collects(root=R):
    """On a star: is what people play there written down for the bots, and taken in? Only with the file record-play.txt and no `off` in it. Its members' PCs are told so (bridge.py), and nobody else's."""
    return any(os.path.exists(os.path.join(root, d, 'record-play.txt')) for d in ('user', os.path.join('mac', 'user'))) and bool(wanted(root))
ASKS = None      # tests: True on such a star, False anywhere else. None: as user/party.txt has it
SEEN = {}
def asks(root=R):
    """Is this PC on a star that collects? Then everybody there is written down who has not written `no` into app/user/play.txt; the owner has told those who play there, and READ ME says what it is (the user, 31 Dec 2026). Without a star, or on another one: only somebody alone with bots, on their own PC, without what they wear, and nothing is sent.
    A line that is just down does not change it for ten minutes: nobody who said no is to be written down because the star is not heard for a moment."""
    if ASKS is not None: return ASKS
    now = time.time(); l = []
    try:
        f = os.path.join(place(root), 'party.txt')
        if now - os.path.getmtime(f) <= 20:
            with open(f, encoding='utf-8', errors='replace') as h: l = [x.split('\t') for x in h.read(60000).split('\n')]
    except OSError: pass
    if any(x[0] == 'writes' for x in l): SEEN[root] = now; return True
    if l and not any(x[0] == 'state' and x[1:] and x[1] in ('again', 'joining') for x in l): SEEN.pop(root, None)
    return now - SEEN.get(root, -1e9) < 600
def fine(root=R):
    """May the person at this PC be written down with everything? On a star that collects: unless they said no."""
    y = yes(root); return y is not False if asks(root) else y is True
def agrees(n, root=R):
    """May anything about this person be kept: also the line of a match (player.py Sheet) and from where they fought the test players (memory.py)? A test player's number: yes. On a star that collects nobody who said no, or whose version cannot say it."""
    if not asks(root) or n is not None and not PERSON(n): return True
    if n is None: return False      # nobody knows who that is
    return fine(root) if str(n) in ('1', os.environ.get('D1_PERSON', '1')) else n in (agreed(root) or ())
def taken_back(people, root=R):
    """Has one of these, who are written down, said no meanwhile? Their own file here, and for others what the star says: only of those it has on it now, for one who has just left says nothing any more; and while the star is not heard, nobody has."""
    me = {'1', os.environ.get('D1_PERSON', '1')}
    if yes(root) is False and any(str(n) in me for n in people): return True
    a = agreed(root) if asks(root) else None
    if a is None: return False
    try:
        with open(os.path.join(place(root), 'party.txt'), encoding='utf-8', errors='replace') as h: l = [x.split('\t') for x in h.read(60000).split('\n')]
    except OSError: return False
    on = {x[1]: x[3] != 'offline' for x in l if x[0] == 'person' and len(x) > 3}; return any(str(n) not in me and n not in a and (not on or on.get(str(n), False)) for n in people if n is not None)
def silent(seat, root=R):
    """The seats of everybody in the match who may not be written down, also of those who are dead just now or whom only one bot sees."""
    return {i for i, n in seat.items() if PERSON(n) and not agrees(n, root)} if asks(root) else set()
def left_out(seat, there, root=R):
    """Of those there: whose line is not written. None: nothing may be written at all."""
    if any(seat.get(i) is None for i in there): return None
    if not asks(root): return set() if alone_here(seat, there) and yes(root) is not False else None
    if alone_here(seat, there) and fine(root): return set()
    me = {'1', os.environ.get('D1_PERSON', '1')}; ok = {str(n) for n in agreed(root) or ()} - me | (me if fine(root) else set()); p = {i for i in there if PERSON(seat[i])}; no = {i for i in p if str(seat[i]) not in ok}
    return None if no == p and not any(str(n) in ok for n in seat.values() if PERSON(n)) else no      # one who may be written down can be dead just now, and is in nobody's sight then: the match goes on, without a word about the others (three people on a star, 31 Dec 2026: every death of the only one ended the recording, and no piece was long enough to be kept)
def alone_here(seat, there):
    """Is the person at this PC the only real one among those there, and is every seat known?"""
    l = [seat.get(i) for i in there]; p = [str(n) for n in l if PERSON(n)]; return None not in l and len(p) == 1 and p[0] in ('1', os.environ.get('D1_PERSON', '1'))
def weapon(names):
    """What killed him, out of what the console calls the kill."""
    return next((k for k, *h in KINDS if any('0x' + x in names for x in h)), 'other'), '0xd05b479a' in names
def ready(p):
    """What of grenade, super and melee a bot has: 'GSM', '-' for one it has not."""
    a = getattr(p.k, 'able', None); return ''.join(c if a and len(a) > 2 * i + 1 and int(a[2 * i + 1]) & 1 else '-' for i, c in enumerate('GSM'))
def all_there(P): return {i for p in P for i in p.all_[1]}
TAGS = (('evade', 'air_dodge'), ('Shadestep', 'ground_dodge'), ('Double Jump', 'third_jump'), ('on Blink', 'after_blink'), ('Revive fallen', 'faster_revive'), ('grenade charge|Grenade charge|additional Fusion Grenade|extra Scatter|additional seeker', 'more_grenades'), ('full grenade energy', 'grenade_at_spawn'), ('melee charge|charge for all|full melee', 'more_melee'),
        ('sprint', 'faster_sprint'), ('while aiming your weapon|while crouching', 'faster_walk'), ('in the air will hold', 'hangs_in_the_air'), ('reload', 'faster_reload'), ('Shoulder Charge', 'shoulder_charge'), ('invisible|invisibility', 'invisible'), ('[Rr]adar', 'radar'), ('melee attack', 'against_melee'), ('Super|Golden Gun|Arc Blade|Nova Bomb|Radiance|Ward|Storm|Fist of Havoc', 'super'))      # what the game's own words say an exotic does
JUMPS = ('Lift', 'Increased Height', 'Increased Control', 'Catapult', 'Glide', 'Focused Burst', 'Balanced Glide', 'Blink', 'Double Jump', 'Better Control', 'Triple Jump', 'Higher Jump')
def card_of(d, n):
    """The look card in what a server says to look?0 (server/near.py met()). None: it is not that."""
    import struct; sys.path[:0] = [x for x in (os.path.join(R, 'server'),) if x not in sys.path]
    try:
        at = 25
        for _ in range(min(64, struct.unpack_from('>I', d, 21)[0])):
            t, _, k = struct.unpack_from('>IQI', d, at); b = d[at + 16:at + 16 + k]; at += 16 + k
            if t == 0x67D97FC4: return b
    except (struct.error, TypeError): pass
def outfit(card):
    """What somebody wears and can do, by kind and never by name: 'titan striker jump=Lift melee.. | hand_cannon 11 26 | shotgun 0 5.5 | rocket 11 30 | air_dodge'. Out of the card every PC gets to see of them; the names of the game's own things in user/ stay out of it: whoever reads this can tell no person by it."""
    import struct; sys.path[:0] = [x for x in (os.path.join(R, 'server'), os.path.join(R, 'tools')) if x not in sys.path]
    import objects as o, people, schema
    m = schema.decode(o.CARD, card)[0]; B = o.book(); at = lambda p: o.kind(o.handle(struct.unpack_from('<Q', m, 0x218 + 64 * p)[0], struct.unpack_from('<h', m, 0x220 + 64 * p)[0])); text = lambda c: ' '.join(q.get('text') or '' for x in B[c]['nodes'][:1] for s in x['steps'] for q in s['options'])
    sub = at(0); w = next((x for x in o.SUBCLASSES.items() if x[0] == sub), None); have = set(); kinds = []
    for f in range(5): kinds.append(m[0x40 + 0x44 * f]); have |= set(struct.unpack_from('<16I', m, 0x44 + 0x44 * f)) - {o.NOBODY}
    skills = []
    for x in B.get(sub, {}).get('nodes', []):
        q = x['steps'][0]['options'][0] if x['steps'] and x['steps'][0]['options'] else {}; g, k = q.get('gives') or [], q.get('kinds') or []
        if q.get('name') and (g or k) and all(h in have for h, _ in g) and all(kinds[f] == h for h, f in k): skills.append(re.sub(r'[^A-Za-z]', '', q['name']))
    guns = []
    for p in (6, 7, 8):
        c = at(p); it = B.get(c)
        try: g = people.gun(c, o.starts(c), o.seeds_of(c)); guns.append(f"{g[1].replace(' ', '_')} {g[4][0]:g} {g[4][1]:g}{' exotic' if it.get('rarity') == 'exotic' else ''}")
        except (KeyError, IndexError, TypeError, ValueError): guns.append('-')
    worn = [n for p in range(1, 6) if (c := at(p)) in B and B[c].get('rarity') == 'exotic' for n in ([t for q, t in TAGS if re.search(q, text(c))][:2] or ['other'])]
    return ' '.join([w[1][1] if w else '-', SUBS.get(sub, '-'), *skills[:24]]) + ' ; ' + ' ; '.join(guns) + ' ; ' + (' '.join(worn) or '-')
SUBS = {710: 'striker', 711: 'defender', 4324: 'sunbreaker', 709: 'gunslinger', 708: 'bladedancer', 4322: 'nightstalker', 712: 'sunsinger', 713: 'voidwalker', 4326: 'stormcaller'}
class Outfits(threading.Thread):
    """Beside the recorder: asks every minute the servers of those in the match how they look, as every game in it does, and has outfit() read the cards in a program of its own at the lowest priority; reading the book of all items here would stop the bots for half a second. Only those are asked whose lines are written."""
    def __init__(s, root=R): super().__init__(daemon=True); s.cards = {}; s.told = {}; s.want = (); s.by = None; s.bell = threading.Event(); s.root = root
    def ask(s, n):
        import http.client; net = os.environ.get('D1_NET', '0')
        try:
            c = http.client.HTTPConnection(f'127.0.{net}.{n}', 8090, timeout=2, source_address=(f'127.0.{net}.{s.by}', 0) if s.by else None); c.request('GET', '/local/look?0'); r = c.getresponse(); b = r.read(1 << 17); c.close(); return b if r.status == 200 else None
        except (OSError, http.client.HTTPException): return None
    def run(s):
        while True:
            s.bell.wait(60); s.bell.clear()
            try: s.turn()
            except Exception as e: print('outfits:', type(e).__name__, flush=True); time.sleep(60)
    def turn(s):
        new = {}
        for n in tuple(s.want):
            d = card_of(s.ask(n), n)
            if d and s.cards.get(n) != d: new[n] = d
        if not new: return
        p = subprocess.run([*(() if os.name == 'nt' else ('/usr/bin/nice', '-n', '19')), sys.executable, *(['-I'] if sys.flags.isolated else []), os.path.abspath(__file__), 'outfit'], input=json.dumps({n: d.hex() for n, d in new.items()}), capture_output=True, text=True, timeout=60, creationflags=0x08000040 if os.name == 'nt' else 0)
        for n, x in json.loads(p.stdout or '{}').items(): s.told[int(n)] = x; s.cards[int(n)] = new[int(n)]
class Hand(threading.Thread):
    """Which gun the person at this PC holds: their own game is asked for that one number six times a second while their match is written down (`slot`, shim/src/live.rs: reads memory only, and does not make the game think that a bot plays it, as `eyes` would). Of people on other PCs nobody knows it."""
    def __init__(s, link=None): super().__init__(daemon=True); s.n = None; s.until = 0; s.gun = None; s.at = 0; s.link = link; s.k = None
    def held(s, n, t):
        """0 main, 1 special, 2 heavy, None: not known. Asking keeps it going."""
        s.n, s.until = n, t + 3; s.ident is None and s.start(); return s.gun if t - s.at < .6 else None
    def step(s):
        try: s.k = s.k or (s.link or __import__('squad').Link)(s.n); a = s.k.say('slot'); s.gun = int(a[5]) if re.fullmatch(r'Some\([012]\)', a) else None; s.at = time.time()
        except (OSError, ValueError): s.k = None; s.gun = None; return 5
        return .16
    def run(s):
        while True: time.sleep(s.step() if time.time() < s.until else .5)
class Recorder(threading.Thread):
    """Looks ten times a second at what the heads have just been told; writes packed pieces of 15 s from its own thread. A full disk or any other fault ends the recording, never the bots."""
    def __init__(s, crew, crates, world, root=R, r=None):
        super().__init__(daemon=True); s.crew, s.crates, s.world, s.root, s.r = crew, crates, world, root, r or random.Random(); s.file = None; s.lines = []; s.kills = collections.deque(maxlen=200); s.spent = 0.0; s.looks = 0; s.why = ''; crates.told = s.told; s.kits = Outfits(root) if os.environ.get('D1_KIT') != '0' else None; s.worn = {}; s.hand = Hand() if s.kits else None
    may = full = False      # may, full: with what one wears and holds, as fine() has it. Otherwise a match alone with bots is written without any of it (the bots see it all the same while they play: threat.py)
    skip = frozenset(); skip_at = 0; people = None      # skip: whose lines are left out; people: which seats have lines already
    def told(s, g, text):
        """The new lines of the server's log that holds our match: only the kills are taken from it."""
        names = ''
        for m in re.finditer(r'seat \d+ reports: ([^\n]*)|GAME: seat (\d+) (?:killed seat (\d+)|died by)', text):
            if m[1] is not None: names = m[1] if 'kill' in m[1] or 'died' in m[1] else names
            else: s.kills.append((g, time.time(), int(m[2]) if m[3] else None, int(m[3] or m[2]), *weapon(names)))
    def run(s):
        most = 0; asked = 0
        while True:
            t = time.time()
            try:
                if t - asked > 5: asked = t; most = wanted(s.root); not most and s.file and s.shut()
                if most: a = time.perf_counter(); s.look(t, most); s.spent += time.perf_counter() - a; s.looks += 1
            except Exception as e:
                if repr(e) != s.why: s.why = repr(e); print('recording: ' + s.why, flush=True)
                f, s.file, s.lines = s.file, None, []
                try: f and os.path.exists(f) and os.replace(f, f[:-5])      # what there is, is kept
                except OSError: pass
                time.sleep(5)
            time.sleep(max(.02, 1 / HZ - (time.time() - t)) if most else 5)
    def look(s, t, most):
        s.doomed and s.wipe()
        c = s.crates; seat = c.seats.get(c.now, {}); P = [types.SimpleNamespace(n=p.n, num=p.num, skill=p.skill, mode=p.mode, k=p.k, pulls=getattr(p, 'pulls', None), gun=getattr(p, 'gun', 0), able=ready(p), all_=a) for p in s.crew if p.alive and (a := p.all_) and t - a[0] < .5 and seat.get(p.num) == p.n]      # taken once: the heads go on meanwhile, and whoever fell between two looks had nothing to read any more (a match in three pieces, 30 Dec 2026)
             # only where the seats' numbers are the ones the eyes tell
        if s.file and (s.match != (c.match, s.world()) or t - s.last > 45): s.shut()
        if not P or os.environ.get('D1_LESSONS') != 'bots' and not any(PERSON(seat.get(i)) for p in P[:1] for i in p.all_[1]): s.kills and not s.file and s.kills.clear(); return      # nobody to learn from
        if os.environ.get('D1_LESSONS') != 'bots':
            there = all_there(P)      # whom any of the bots sees, not only the first one: the lines below come from whichever looked last, and somebody with a no stood in them for a moment at the start of a round (31 Dec 2026)
            if asks(s.root): there = {i for i in there if seat.get(i) is not None}      # a seat not known yet is in no line, and the others go on
            if t - s.skip_at > 3 or s.skip_for != (there, seat): s.skip_at, s.skip_for = t, (there, dict(seat)); s.skip = left_out(seat, there, s.root); s.skip = s.skip if s.skip is None else s.skip | silent(seat, s.root); s.may = fine(s.root)
            if s.skip is None: s.file and (s.away if taken_back(s.people, s.root) else s.shut)(); return      # somebody is in it who has not said yes, and nobody who has
            if s.file and s.skip_at == t and taken_back(s.people, s.root): s.away(); return      # said no in the middle of it: what there is of this match goes
        if not s.file: s.begin(t, most, seat)
        s.people |= {seat.get(i) for i in all_there(P) if PERSON(seat.get(i)) and i not in s.skip}
        s.last = t; q = max(P, key=lambda p: p.all_[0]); all_ = q.all_[1]; does = q.k.does; s.count(P); of = {p.num: p for p in P}; n = int((t - s.t0) * 10); l = [f'T{n}']
        while s.kills:
            g, at, k, v, w, x = s.kills.popleft()
            hush = {i for i in (k, v) if i in s.skip or seat.get(i) is None}      # not known yet, or not to be written down: nobody
            if g == c.now and at >= s.t0 and not {k, v} <= hush: l.insert(0, f"K{int((at - s.t0) * 10)} {s.who(None if k in hush else k, seat)} {s.who(None if v in hush else v, seat)} {w.replace(' ', '_')}{' precise' if x else ''}")
        own = os.environ.get('D1_PERSON', '1'); own = int(own) if own.isdigit() else 1; mine = next((i for i in all_ if seat.get(i) in (1, own) and i not in s.skip), None); held = s.hand.held(seat[mine], t) if s.hand and mine is not None and s.full and s.may else None
        for i, x in all_.items():
            if i in s.skip or seat.get(i) is None: continue      # s.skip: everybody in the match, whoever saw them (silent())
            q = x[3]; me = of.get(i); d = does.get(i, (False, -1, 0))
            sees = (','.join(s.who(p.num, seat)[1:] for p in P if p is not me and (y := p.all_[1].get(i)) and y[2]) or '-') + (f' {me.skill:g} {me.mode}' + (f' g{me.gun} {me.able}' if s.full else '') if me else f' g{held}' if i == mine and held is not None else '')
            l.append(f'{s.who(i, seat)} {q[0] * 100:.0f} {q[1] * 100:.0f} {q[2] * 100:.0f} {x[4] * 100:.0f} {int(d[0])} {s.shots[i]} {sees}')
        if s.kits and s.full and s.may and (t - s.kit_at > 30 or not s.kit_at):
            s.kit_at = t; s.kits.want = [seat[i] for i in all_ if i not in s.skip and seat.get(i) is not None]; s.kits.by = P[0].n; s.kits.ident is None and s.kits.start(); s.kits.bell.set()
        for i in all_ if s.kits and s.full and s.may else ():
            if i not in s.skip and (w := s.kits.told.get(seat.get(i))) and s.worn.get(i) != w: s.worn[i] = w; l.insert(0, f'B{s.who(i, seat)} {w}')      # again when it changes in the middle of a match
        while s.new: i = s.new.pop(); i in all_ and l.insert(0, f'G{s.no[i]} {all_[i][0]}')
        s.lines.append('|'.join(l)); len(s.lines) > 15 * HZ and s.pour()
    def count(s, P):
        """Shots of everybody since the beginning. Each copy counts for itself what it has heard: of several the one that heard most, over the whole match; look by look the same shot counted twice when two copies told it a moment apart. A copy does not hear its own player, whose trigger counts instead (30 Dec 2026)."""
        for p in P:
            was, s.heard[p.n, 'own'] = s.heard.get((p.n, 'own')), p.pulls if p.pulls is not None else s.heard.get((p.n, 'own'))
            if p.pulls is not None and was is not None and 0 < p.pulls - was < 40: s.sum[p.n, p.num] += p.pulls - was
            s.shots[p.num] = max(s.shots[p.num], s.sum[p.n, p.num])
            for i, d in p.k.does.items():
                if len(d) < 3 or i == p.num: continue
                was, s.heard[p.n, i] = s.heard.get((p.n, i), d[2]), d[2]
                if 0 < d[2] - was < 40: s.sum[p.n, i] += d[2] - was; s.shots[i] = max(s.shots[i], s.sum[p.n, i])
    def who(s, i, seat):
        if i is None: return '-'
        if i not in s.no: k = 'p' if PERSON(seat.get(i)) else 'b'; free = [x for x in range(1, 25) if f'{k}{x}' not in s.no.values()]; s.no[i] = f'{k}{s.r.choice(free[:12])}'; s.new.append(i)
        return s.no[i]
    def begin(s, t, most, seat):
        s.may = s.full = fine(s.root)
        d = os.path.join(s.root, 'logs', 'play'); os.makedirs(d, exist_ok=True); keep(d, most)
        for f in glob.glob(os.path.join(d, '*.part')): f not in s.doomed and t - os.path.getmtime(f) > 120 and os.replace(f, f[:-5])      # left over from a PC that went off; a younger one is still being written by somebody
        s.t0 = s.last = t; s.people = set(); s.worn = {}; s.kit_at = 0; s.no = {}; s.new = []; s.heard, s.shots, s.sum = {}, collections.Counter(), collections.Counter(); s.match = s.crates.match, s.world(); s.kills = collections.deque((k for k in s.kills if t - k[1] < 2), maxlen=200); what = s.crates.what.get(s.crates.now, b'').decode('utf-8', 'replace'); s.lines = [f'# play {1 + s.full} | {s.world()} | {what} | alone {int(s.crates.alone)}']
        s.file = os.path.join(d, f"{s.world()}-{time.strftime('%m%d-%H%M%S', time.localtime(t))}-{os.getpid() % 1000}.play.gz.part"); s.pour()
    def pour(s):
        l, s.lines = s.lines, []; b = gzip.compress(('\n'.join(l) + '\n').encode(), 5, mtime=0) if l else b''
        with open(s.file, 'ab') as h: h.write(b)
    skip_for = None; kit_at = 0
    doomed = ()
    def away(s): f, s.file, s.lines = s.file, None, []; s.doomed = (*s.doomed, f); s.wipe()
    def wipe(s):
        """What has to go goes, also when another program (a virus scanner) holds the file just then: emptied if it lets us, and tried again at every look. Until 0.1.44 it stayed there, and counted as a match two minutes later."""
        left = []
        for f in s.doomed:
            try: os.remove(f)
            except FileNotFoundError: pass
            except OSError:
                left.append(f)
                try: open(f, 'wb').close()
                except OSError: pass
        s.doomed = tuple(left)
    def shut(s):
        f, s.file = s.file, None; l, s.lines = s.lines, []
        if l:
            with open(f, 'ab') as h: h.write(gzip.compress(('\n'.join(l) + '\n').encode(), 5, mtime=0))
        print(f'recording: {s.last - s.t0:.0f} s, {s.looks} looks, {1000 * s.spent / max(1, s.looks):.2f} ms each', flush=True); s.looks, s.spent = 0, 0.0
        if s.last - s.t0 < MIN: return os.remove(f)
        os.replace(f, f[:-5]); d = os.path.dirname(f)      # and what follows from it for the bots here, worked out beside, at the lowest priority
        if os.environ.get('D1_LESSONS') != 'bots': [subprocess.Popen([*(() if os.name == 'nt' else ('/usr/bin/nice', '-n', '19')), sys.executable, *c], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=0x08000040 if os.name == 'nt' else 0) for c in ((os.path.abspath(__file__), 'table', d, 'OUT=' + os.path.join(d, 'lessons.json')), (os.path.join(R, 'tools', 'learnmap.py'), d, 'OUT=' + os.path.join(d, 'control.json')))]      # the second: where to play on this map
class Post:
    """In main.py, asked once a second: hands the matches written down on this PC to the star, one at a time, never while one is being written. Only to a star that collects, only what was played on one, and nothing with a no in user/play.txt."""
    def __init__(s, root=R): s.root = root; s.d = os.path.join(root, 'logs', 'play'); s.out = os.path.join(s.d, 'send'); s.now = None; s.at = 0; s.next = 0; s.no = {}
    def sent(s):
        try:
            with open(os.path.join(s.d, 'sent.txt'), encoding='utf-8') as h: return set(h.read().split())
        except OSError: return set()
    def turn(s, party, t=None):
        t = t or time.time()
        if s.now:
            f, name = s.now; got = party and party.last.get('logs') == name
            if not got and t - s.at < 120: return
            if got:
                with open(os.path.join(s.d, 'sent.txt'), 'a', encoding='utf-8') as h: h.write(os.path.basename(f) + '\n')
            else: s.no[f] = s.no.get(f, 0) + 1; s.next = t + 600      # a star that does not want them, or knows none: again in ten minutes
            s.now = None
            try: os.remove(os.path.join(s.out, name))
            except OSError: pass
        if t < s.next or not party or party.state != 'joined' or not (party.last.get('star') or {}).get('asks') or not os.path.isdir(s.d) or yes(s.root) is False or glob.glob(os.path.join(s.d, '*.part')): return
        s.next = t + 5; p = os.path.join(place(s.root), 'play.txt'); since = os.path.getmtime(p) if os.path.exists(p) else 0; done = s.sent()
        f = next((f for f in sorted(glob.glob(os.path.join(s.d, '*.play.gz')), key=os.path.getmtime) if os.path.basename(f) not in done and s.no.get(f, 0) < 2 and os.path.getsize(f) > 400 and began(f) > since and on_star(f)), None)      # one that is empty or that the star refused twice is no reason to keep the others waiting: it stood before all of the owner's for two days (2 Jan 2027)
        if not f: return
        with open(f, 'rb') as h: b = h.read()
        os.makedirs(s.out, exist_ok=True); name = f'play-{os.urandom(8).hex()}.play.gz'      # no time and no number in it
        with open(os.path.join(s.out, name), 'wb') as h: h.write(b)
        s.now = f, name; s.at = t; party.tell('logs ' + name)
def on_star(f):
    """Was it written on a star that collects (`# play 2`)? What somebody played alone before, or elsewhere, stays on their PC."""
    try:
        with gzip.open(f, 'rb') as h: return h.read(9) == b'# play 2 '
    except (OSError, EOFError, zlib.error): return False
def began(f):
    """When that match began, by its name."""
    m = re.search(r'-(\d{4}-\d{6})-\d+\.play\.gz$', f); e = os.path.getmtime(f)
    if not m: return 0
    try: q = m[1]; t = time.mktime((time.localtime(e).tm_year, *(int(q[i:i + 2]) for i in (0, 2, 5, 7, 9)), 0, 0, -1)); return t if t <= e + 60 else 0
    except ValueError: return 0
HEAD = re.compile(r"# play [12] \| [a-z0-9_]{1,40} \| [A-Za-z0-9 :'-]{0,40} \| alone [01]"); W_ = r'(?:[pb]\d{1,2}|-)'
CELL = re.compile(rf'T\d{{1,6}}|G[pb]\d{{1,2}} -?\d{{1,3}}|K\d{{1,6}} {W_} {W_} [a-z_]{{1,14}}(?: precise)?|[pb]\d{{1,2}}(?: -?\d{{1,7}}){{3}} \d{{1,3}} [01] \d{{1,5}} (?:-|\d{{1,2}}(?:,\d{{1,2}})*)(?: \d(?:\.\d{{1,2}})? [a-z]{{1,10}}(?: g[012] [GSM-]{{3}})?| g[012])?|B[pb]\d{{1,2}} (?:titan|hunter|warlock|-) (?:[a-z]{{1,12}}|-)(?: [A-Za-z]{{1,30}}){{0,24}}(?: ; (?:-|[a-z_]{{1,14}} \d{{1,2}}(?:\.\d)? \d{{1,3}}(?:\.\d)?(?: exotic)?)){{3}} ; [a-z_ -]{{1,60}}')
def sound(f, most=48 << 20):
    """Is this, from another PC, a recording and nothing else? Every word is looked at, and it is not unpacked beyond its size."""
    try:
        with gzip.open(f, 'rb') as h: b = h.read(most + 1)
        l = b.decode('ascii').split('\n'); return len(b) <= most and l[-1] == '' and len(l) > 60 * HZ // 2 and bool(HEAD.fullmatch(l[0])) and all(CELL.fullmatch(c) for x in l[1:-1] if x for c in x.split('|'))
    except (OSError, EOFError, ValueError, zlib.error): return False
def settle(d, most=MOST):
    """What came from the PCs of people on this star: good ones to the others, the rest away."""
    n = 0
    for f in glob.glob(os.path.join(d, 'in', 'play-*.play.gz')):
        if sound(f): os.replace(f, os.path.join(d, os.path.basename(f))); n += 1
        else: os.remove(f)
    keep(d, most)
    if n: subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'learnmap.py'), d, 'OUT=' + os.path.join(d, 'control.json')], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=0x08000040 if os.name == 'nt' else 0)      # the star: what everybody's matches say about the maps
    return n
def keep(d, most):
    l = sorted((os.path.getmtime(f), os.path.getsize(f), f) for f in glob.glob(os.path.join(d, '*.play.gz')))
    while l and sum(x[1] for x in l) > most << 20: os.remove(l.pop(0)[2])
def read(f):
    """-> (map, mode, alone, [(seconds, {who: (place, health, low, shots, sees)})], [(seconds, killer, victim, weapon, precise)])"""
    with gzip.open(f, 'rt', encoding='utf-8') as h: t = h.read().split('\n')
    a = [x.strip() for x in t[0].split('|')]; M, K = [], []; team = {}; kits = []
    for l in t[1:]:
        now = None; d = {}
        for x in l.split('|'):
            v = x.split()
            if not v: continue
            if v[0][0] == 'G': team[v[0][1:]] = v[1]
            elif v[0][0] == 'B': kits.append((now or (M[-1][0] if M else 0), v[0][1:], [y.split() for y in ' '.join(v[1:]).split(' ; ')]))
            elif v[0][0] == 'K': K.append((int(v[0][1:]) / 10, v[1], v[2], v[3].replace('_', ' '), len(v) > 4))
            elif v[0][0] == 'T': now = int(v[0][1:]) / 10
            else: d[v[0]] = (tuple(int(q) / 100 for q in v[1:4]), int(v[4]) / 100, v[5] == '1', int(v[6]), v[7:])
        if now is not None: M.append((now, d))
    read.team = team; read.kits = kits; return a[1], a[2], a[-1].endswith('1'), M, K
def old(f):
    """The same out of a recording of tools/record.py or you.py (logs/you/MAP-*.rec): the person is p1, no weapons and no kills in it."""
    M = {}
    for l in open(f, encoding='utf-8'):
        v = l.split()
        if l[0] == '#' or len(v) < 11 or v[9] == 'friend': continue
        t = round(float(v[0]), 1); M.setdefault(t, {})['p1' if v[1] == '0' else 'b' + v[1]] = (tuple(map(float, v[2:5])), float(v[7]), False, int(v[10]) if v[1] == '0' and v[10].isdigit() else 0, ['+' if v[9] == '1' else '-'])      # '+': in sight, by whom is not told; a number is always a bot's
    read.team = {}; T = sorted(M); return '', '', True, [(t - T[0], M[t]) for t in T], []
def scenes(M, p, team, alone):
    """Of one person: [(seconds, place, health, shots, [(foe, place, health, free line?)])]. A line between two people is not known, only between a person and a bot."""
    o = []
    for t, d in M:
        if p not in d: continue
        me = d[p]; L = d[p][4][0].split(',')
        o.append((t, me[0], me[1], me[3], [(w, x[0], x[1], w[1:] in L if '+' not in (me[4][0], x[4][0]) else x[4][0] == '+') for w, x in d.items() if w != p and w[0] == 'b' and (alone or team.get(w) != team.get(p))]))
    return o
def stretches(S):
    """[(first, last)] of the moments in sight of somebody, gaps of up to .25 s closed, no life's end in between."""
    o = []; i = 0; see = [any(e[3] for e in x[4]) for x in S]
    while i < len(S):
        if not see[i]: i += 1; continue
        j = i
        while j + 1 < len(S) and S[j + 1][0] - S[j][0] < 1 and (see[j + 1] or j + 2 < len(S) and see[j + 2]): j += 1
        o.append((i, j)); i = j + 1
    return o
def mid(l):
    """Weighted quarters: [(value, weight)] -> [25, 50, 75 of 100]"""
    l = sorted(l); a = sum(w for _, w in l); o = []
    for q in (.25, .5, .75):
        b = 0
        for v, w in l:
            b += w
            if b >= a * q: o.append(round(v, 2)); break
    return o
def table(files, least=30):
    """-> {what: {'n': how many, 'v': [quarters]}}. People only. Whoever wins more counts a little more, between .7 and 1.4: to lose against a very good one is no weak play. Less than `least` examples: left out."""
    V = collections.defaultdict(list); people = 0
    for f in files:
        m, mode, alone, M, K = (read if f.endswith('.gz') else old)(f); team = dict(read.team); T = [t for t, _ in M]
        for p in sorted({w for _, d in M for w in d if w[0] == 'p'}):
            S = scenes(M, p, team, alone); k = sum(x[1] == p != x[2] for x in K); d = sum(x[2] == p for x in K); w = min(1.4, max(.7, ((k + 1) / (d + 1)) ** .25)) if K else 1.0
            if len(S) < 600: continue
            people += 1; kits = sorted((x[0], x[2]) for x in read.kits if x[1] == p) if f.endswith('.gz') else []
            def add(n, v, t=None):
                """t: when. What has to do with the gun or the body holds only for somebody of the same class with the same special weapon: a way in with a shotgun is none for a sniper (the user, 30 Dec 2026). Without a loadout in the recording it is left out; what the kill itself tells is not."""
                if t is not None:
                    k = [x for a, x in kits if a <= t + 1]; k = k[-1] if k else None
                    if not k or len(k) < 3 or k[2][0] == '-': return
                    n = k[0][0] + ' | ' + k[2][0].replace('_', ' ') + ' | ' + n
                V[n].append((v, w))
            st = stretches(S); T_ = [x[0] for x in S]
            for n, (i, j) in enumerate(st):
                a, b = S[i], S[j]; alive = j + 1 < len(S) and S[j + 1][0] - b[0] < 1; h = max(x[2] for x in S[i:j + 1]) - b[2]
                if not alive: continue
                if h < .25: add('seconds in sight, unhurt', b[0] - a[0], b[0]); continue
                add('health on breaking off', b[2], b[0]); e = min(b[4], key=lambda e: math.dist(e[1], b[1]), default=None); e and add('metres on breaking off', math.dist(e[1], b[1]), b[0])
                if n + 1 < len(st) and (x := S[st[n + 1][0]])[0] - b[0] < 15 and all(S[q + 1][0] - S[q][0] < 1 for q in range(j, st[n + 1][0])): add('seconds behind something', x[0] - b[0], b[0]); add('health on coming back', x[2], b[0])
            for i in range(5, len(S)):
                a, b = S[i - 5], S[i]
                if not .3 < b[0] - a[0] < 1: continue
                e = min((e for e in b[4] if e[3]), key=lambda e: math.dist(e[1], b[1]), default=None)
                if not e: continue
                r = math.dist(e[1], b[1]); v = (math.dist(e[1], a[1]) - r) / (b[0] - a[0]); s = 'ahead' if b[2] - e[2] > .3 else 'behind' if b[2] - e[2] < -.3 else 'even'; add(f"closing, {'under 6' if r < 6 else '6 to 20' if r < 20 else 'over 20'} m, {s}", v, b[0])
            for x in K:
                if x[1] != p or x[2] in ('-', p): continue
                import bisect
                i = min(len(M) - 1, bisect.bisect(T, x[0])); q = next((M[j][1] for j in range(i, max(0, i - 15), -1) if p in M[j][1] and x[2] in M[j][1]), None)
                q and add('metres: ' + x[3], math.dist(q[p][0], q[x[2]][0])); add('kills with ' + x[3], 1)
                nx = next((y[0] - x[0] for y in S if y[0] > x[0] and q and math.dist(y[1], q[p][0]) > 4), None); nx is not None and nx < 20 and add('seconds until elsewhere after a kill', nx, x[0])
    o = {n: dict(n=len(l), v=mid(l)) for n, l in sorted(V.items()) if len(l) >= least}; o['people'] = people; return o
def main():
    a = sys.argv[1:]; o = dict(x.split('=', 1) for x in a if '=' in x); a = [x for x in a if '=' not in x]
    if a[:1] == ['show']: m, mode, alone, M, K = read(a[1]); print(m, mode, len(M), 'moments', len(K), 'kills', sorted({w for _, d in M for w in d})); return
    if a[:1] == ['outfit']:
        o = {}
        for n, h in json.load(sys.stdin).items():
            try: o[n] = outfit(bytes.fromhex(h))
            except Exception as e: print(type(e).__name__, file=sys.stderr)      # somebody's card of another kind: without it
        return print(json.dumps(o))
    if a[:1] == ['settle']: return print(settle(a[1]))
    if a[:1] != ['table']: return print(__doc__)
    F = [f for d in a[1:] or [os.path.join(R, 'logs', 'play')] for f in ([d] if os.path.isfile(d) else sorted(glob.glob(os.path.join(d, '*.play.gz')) + [x for x in glob.glob(os.path.join(d, '*.rec')) if '-1224-' not in x], key=os.path.getmtime))][-80:]; t = table(F)      # the newest eighty matches
    f = o.get('OUT') or os.path.join(R, 'server', 'data', 'lessons.json'); json.dump(t, open(f + '.new', 'w'), indent=1); os.replace(f + '.new', f); print(json.dumps(t, indent=1), f'\nout of {len(F)} recordings, into {f}')
if __name__ == '__main__': main()
