# SPDX-License-Identifier: GPL-2.0-or-later
"""Playing with others, begun and ended from the page in the game while it runs: this PC hosts, joins a host, leaves again, as often as one likes, without a restart (D1_PARTY=1).
Runs inside tools/main.py: Party(user, number, log, crew).start(). The page writes user/party.do, a line; what is going on stands in user/party.txt, and our server (server/near.py party()) learns there who is here. The bridge is a program of its own that lives only while one hosts or is joined.
    party.do:   host | leave | join TEXT | new: another invitation, the old one lets nobody in any more
                star KEY: join the star this key is for and remember it (user/star.txt) | star leave: forget it | star off, star on: not now, again | invite N, join N, accept N, bring N (with everybody I lead), decline N, boot N, lead N, fireteam leave, fireteam lead (the leader is gone and our game leads), fireteam in (our game is in their fireteam now), fireteam coming (it is not, and tries), in N (N is really in ours): on a star
                How many bots there are nobody chooses: whether there are any stands in lineup.txt (the BOTS button above LAUNCH: both | enemy | mine | off); as many load as this PC carries (tools/crew.py), and the server seats as many as the mode has places left (server/lineup.py, star.py). Only the owner of a computer without the game says a number: bots N (0 to 11), and it stands in crew.txt. Nor how good they are: every bot has a skill of its own, by its name (tools/squad.py skill())
    party.txt:  state me person words invite way bots player.., see ONE EXE; and, for a guest whose router keeps the host out:  answer D1A-..  to be sent to the host, who pastes it as they would an invitation (join TEXT)
                host N: whose word counts for a search. carrier N: the guest who brings the party's bots, because the host has no game (D1_NO_GAME, mac/host.py); bots, expect and the names then come from there. person: whose match it is for the game's teams (shim/src/teams.rs): the host, or with a host without a game everybody's own number
                nogame yes: the host is a computer without the game
                waiting HAVE NEED REASON: while a search runs here: people and bots searching the same list, how many the match waits for, and why it does not begin: players | bots | loading | - (server/near.py waiting())
                star STATE NAME WORDS, always; and on a star  person NUMBER NAME STATE FIRETEAM MS TAG  for everybody,  invited NUMBER NAME  for each invitation that waits,  can WORD  for an order that not every star knows (bring, in),  coming N,N  who has said yes but whose game is not in the fireteam yet. The new "person" lines stand before the old one of two words, so that whoever takes the last one is still right
A STAR is a host that is always on (mac/host.py, tools/starkeys.py). With user/star.txt we connect to it by ourselves, at every start and after every break. Until it answers, and whenever it does not, everything is as if there were none: state solo, our own bots; and while a match runs here nothing is connected at all (busy()).
state "again": this PC's number is taken at the host. number.txt has the new one and Party.again the text to join with: whoever started the game starts it again and says do('join ' + again).
Ways from the internet, no router is touched: 1. a tunnel (app/playit or user/playit with playitd.exe and address.txt, the person's own account), always. 2. directly: both sides ask a STUN server for their outside address, and both send, so that both routers take the other for an answer. The host's address is in the
invitation; the guest's has to come back once, as the answer, unless the host's router lets in everybody who knows the address. With a router that has another door for every call ("many") nobody can be told where to knock: then only a tunnel, or somebody else hosts.
Invitations, answers and addresses are never logged."""
import os, sys, time, json, re, socket, struct, subprocess, threading, queue, hashlib, secrets, ctypes, http.client
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault('D1_PARTY', '1'); import bridge, starkeys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); PEOPLE, HELP = bridge.numbering.PEOPLE, bridge.numbering.BOTS; MOST, CALM = bridge.numbering.EACH, 180; PORT, TUNNEL = 31200, 24454      # where the bridge listens; where the tunnel delivers on this PC
LOADING = float(os.environ.get('D1_LOADING') or 60)
PUTTING = threading.Lock()
def put(f, t):
    """Written whole and replaced: whoever reads it never sees half."""
    with PUTTING:      # two threads with one file: one took the other's half-written one away (server/objects.py save(), 31 Dec 2026)
        with open(f + '.new', 'w', encoding='utf-8', newline='\n') as h: h.write(t)
        for _ in range(40):
            try: return os.replace(f + '.new', f)
            except OSError: time.sleep(.02)      # somebody is reading it
def sure(f):
    """What is in it, '' when there is none. PermissionError when it is there and Windows refuses it, for more than a second: whoever would write a new one afterwards may not. who.txt refused for a moment was "none yet", and this PC became somebody else for its star, for good."""
    try:
        with bridge.patient.look(f, encoding='utf-8-sig', errors='replace') as h: return h.read().strip()
    except PermissionError: raise
    except OSError: return ''
def get(f):
    try: return sure(f)
    except OSError: return ''
def identity(user):
    """Who this install is for a host, so that it gets its number back: made once. A folder copied from another PC gets one of its own, and a console number of its own too, or two people would be one. To be called before the server and the game start."""
    f = os.path.join(user, 'who.txt'); here = hashlib.sha256((os.environ.get('COMPUTERNAME', '') + os.path.abspath(user).lower()).encode()).hexdigest()[:16]; was = sure(f).split()
    if len(was) != 2 or was[1] != here:
        if was:
            try: os.remove(os.path.join(user, 'console_id.bin'))
            except OSError: pass
        was = [secrets.token_hex(16), here]; put(f, ' '.join(was))
    return was[0]
def number(user):
    """The lasting number of this install, chosen at the first start."""
    n = sure(os.path.join(user, 'number.txt'))
    if not n.isdigit() or int(n) not in PEOPLE: n = secrets.choice(bridge.numbering.OLD); put(os.path.join(user, 'number.txt'), str(n))
    return int(n)
def evening(user, new=False):
    """The code in the invitation: the same for the evening, also after a restart; another one the next day (a day begins at six) or when it is wished."""
    f = os.path.join(user, 'evening.txt'); keep = True; day = lambda t: time.localtime(t - 21600)[:3]
    try: w = sure(f).split()
    except OSError: w = []; keep = new      # refused: a code for this time only, the file stays
    if not new and len(w) == 2 and w[0].isdigit() and re.fullmatch(f'[{bridge.LETTERS}]{{5}}(-[{bridge.LETTERS}]{{5}}){{3}}', w[1]):
        age = time.time() - int(w[0])
        if 0 <= age < 14400 or 0 <= age < 43200 and day(int(w[0])) == day(time.time()): return w[1]
    c = '-'.join(''.join(secrets.choice(bridge.LETTERS) for _ in range(5)) for _ in range(4)); keep and put(f, f'{int(time.time())} {c}'); return c
def at_home():
    """This PC's addresses in its own network, the one that leads out first."""
    if os.environ.get('D1_HOME'): return os.environ['D1_HOME'].split(',')      # tests
    l = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s: s.connect(('192.0.2.1', 9)); l.append(s.getsockname()[0])      # sends nothing: Windows only says which way it would go
    except OSError: pass
    try: l += socket.gethostbyname_ex(socket.gethostname())[2]
    except OSError: pass
    return [a for a in dict.fromkeys(l) if re.match(r'10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.', a)][:3]
class Tunnel:
    """playit's program, if the person has it, as tools/friend.sh starts it. Ends with us; only the one we started is ever stopped."""
    def __init__(s, user, log):
        s.log, s.p, s.answers, s.at, s.mark = log, None, False, '', os.path.join(user, 'playit.pid'); s.next = s.asked = 0; s.up = False
        for d in (os.path.join(ROOT, 'playit'), os.path.join(user, 'playit')):
            a = get(os.path.join(d, 'address.txt')).split()
            if a and re.fullmatch(r'[\w.-]+:\d{1,5}', a[0]) and os.path.exists(os.path.join(d, 'playitd.exe')): s.at, s.dir = a[0], d; break
    def start(s):
        if not s.at or s.up: return
        s.up = True; s.left_over(); s.go(); threading.Thread(target=s.ask, daemon=True).start()
    def go(s):
        s.next = time.time() + 30; own = os.path.join(s.dir, 'playit.toml'); secret = own if os.path.exists(own) else os.path.join(os.environ.get('LOCALAPPDATA', ''), 'playit_gg', 'playit.toml')
        try:      # a name of its own for its pipe: one that is still there from before, whosever it is, does not stand in the way
            s.p = subprocess.Popen([os.path.join(s.dir, 'playitd.exe'), '--secret-path', secret, '--socket-path', r'\\.\pipe\d1playit' + secrets.token_hex(4)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=0x08000000); put(s.mark, f'{s.p.pid} {born(s.p.pid)[1]}')
        except OSError as e: s.p = None; s.log(f'PARTY the tunnel program does not start ({e.winerror})')
    def left_over(s):
        """One of ours that outlived us: the number, the time it was started and the place of its file must all be right."""
        w = get(s.mark).split()
        if len(w) != 2 or not w[0].isdigit(): return
        path, at = born(int(w[0]))
        if path and str(at) == w[1] and os.path.normcase(path) == os.path.normcase(os.path.abspath(os.path.join(s.dir, 'playitd.exe'))):
            k = ctypes.WinDLL('kernel32'); k.OpenProcess.restype = ctypes.c_void_p; h = k.OpenProcess(1, False, int(w[0]))
            if h: k.TerminateProcess(ctypes.c_void_p(h), 0); k.CloseHandle(ctypes.c_void_p(h)); s.log('PARTY a tunnel program of ours was left over: ended')
    def ask(s):
        """Call ourselves through it, from here over the internet and back: the only proof that friends get in. Again until it answers, then once a minute."""
        while s.up:
            if s.p is None or s.p.poll() is not None:
                s.answers = False
                if time.time() > s.next: s.go()
            elif time.time() > s.asked:
                h, _, p = s.at.rpartition(':')
                try: bridge.pipe_to(h, int(p), 5).close(); ok = True
                except OSError: ok = False
                if ok != s.answers: s.log('PARTY the tunnel ' + ('answers' if ok else 'does not answer'))
                s.answers = ok; s.asked = time.time() + (60 if ok else 5)
            time.sleep(.3)
    def stop(s):
        if not s.up: return      # the note of one that was left over stays for the next start
        s.up = s.answers = False; s.asked = 0; p, s.p = s.p, None
        if p and p.poll() is None: p.kill(); p.wait(5)
        try: os.remove(s.mark)
        except OSError: pass
def born(pid):
    """(the file a process runs from, when it was started), ('', 0) if there is none."""
    k = ctypes.WinDLL('kernel32'); k.OpenProcess.restype = ctypes.c_void_p; h = k.OpenProcess(0x101000, False, pid)
    if not h: return '', 0
    h = ctypes.c_void_p(h); b = ctypes.create_unicode_buffer(1024); n = ctypes.c_uint32(1024); t = [ctypes.c_uint64() for _ in range(4)]; ok = k.QueryFullProcessImageNameW(h, 0, b, ctypes.byref(n)); k.GetProcessTimes(h, *map(ctypes.byref, t)); on = k.WaitForSingleObject(h, 0) == 0x102; k.CloseHandle(h); return (b.value, t[0].value) if ok and on else ('', 0)
WHY = dict(address='The address in the invitation is not found. Is this PC on the internet?', nobody='That PC is there, but nobody hosts at the moment. It goes on by itself as soon as they do.', silent='No answer from the host yet. Are they hosting, and is the invitation the newest one?', full='All places are taken there. It goes on by itself when one is free.',
           stopped='The host has stopped. The game joins again by itself when they host; STOP ends the waiting.', lost='The connection to the host is gone. Trying again; STOP ends it.', code='The host did not let you in: this invitation is an old one. Ask for a new one.')
SAID = dict(full='Unable to join the target player. Their Fireteam is now full.', own='Your fireteam is full: six are the most.', gone='They are not here any more.', late='The Fireteam you tried to join is no longer available.', declined='{} would rather not join right now.', came='{} has joined your fireteam.', left='{} has left your fireteam.', booted='You are no longer in a Fireteam.')      # tools/fireteams.py says the word; full, late and booted are the game's own sentences
class Star:
    """user/star.txt: the key as it was given, where the star is by its own last word, its name. Private; never logged."""
    def __init__(s, user): s.file = os.path.join(user, 'star.txt'); s.key = s.at = s.name = ''; s.read()
    def read(s):
        l = (get(s.file).split('\n') + ['', '', ''])[:3]
        try: s.ways, s.secret = starkeys.parse(l[0]); s.key, s.at, s.name = l[0], l[1].strip('-'), bridge.clean_name(l[2].encode())
        except (ValueError, TypeError): s.key = ''
    def keep(s): put(s.file, f'{s.key}\n{s.at or "-"}\n{s.name}\n')
    def take(s, t):
        """A key out of the clipboard. ValueError, with words, if there is none."""
        if not (k := starkeys.parse(t)) or not bridge.places(k[0]): raise ValueError('There is no key in what was copied. Copy all of it, from D1S- to the end, and try again.')
        s.key, s.at, s.name = starkeys.text(*k), '', ''; s.ways, s.secret = k; s.keep()
    def heard(s, at, name):
        """The star says where it can be found from now on. The ways of the key stay good as well."""
        if not re.fullmatch(r'([=~]?[\w.:\[\]-]+:\d+(,|$)){1,8}', at): at = ''
        if (at or s.at, name or s.name) != (s.at, s.name): s.at, s.name = at or s.at, name or s.name; s.keep()
    def where(s): return ','.join(list(dict.fromkeys([x for x in s.at.split(',') if x] + s.ways.split(',')))[:8])
    def forget(s):
        s.key = s.at = s.name = ''
        try: os.remove(s.file)
        except OSError: pass
class Party:
    def __init__(s, user, number, log, crew=None):
        s.user, s.me, s.log, s.crew = os.path.abspath(user), int(number), log, crew; s.file = lambda n: os.path.join(s.user, n); s.who = identity(s.user); s.q = queue.Queue(); s.over = threading.Event(); s.again = None
        s.state, s.words, s.note, s.child, s.last, s.where, s.join, s.tries = 'solo', '', ('', 0), None, {}, None, '', 0; s.tunnel = Tunnel(s.user, log); s.there, s.names, s.due = 0, {}, []; s.since = 0; s.outside = ''; s.told = None, 0; s.lined = None, 0, ''; s.offered = '', 0; s.waits = None; s.star = Star(s.user); s.docked = False; s.shine = 'connecting', ''; s.dim = False; s.next = 0; s.slips = 0; s.wrong = '', 0; s.does = ''; s.apart = False; s.came = 0; s.heard = 0; s.held = s.placed = None; s.played = False      # docked: the bridge that runs is the one to the star; shine: how that stands; dim: not now (star off); does: what our game is at, by our server; apart: a search or match began here without the star
        w = get(s.file('crew.txt')).split(); w = w if len(w) in (1, 2) and all(x.isdigit() for x in w) else []; s.owned = min(MOST, int(w[0])) if w and bridge.NOGAME else 0; s.asked = None; s.had = -1e9; s.dealt = ()
        if len(w) == 2 and not bridge.NOGAME:      # as versions up to 0.1.16 wrote it, the number before the skill: 0 was none, whatever the button said. Once only: then the file goes. A number alone (0.1.17, 0.1.18) was the skill, and nobody reads it
            try: way = sure(s.file('lineup.txt'))
            except OSError: way = None      # refused: it stays as it is
            new = way if way is None else 'off' if not int(w[0]) else way if way in ('both', 'enemy', 'mine', 'off') else 'both'; new != way and put(s.file('lineup.txt'), new)
            try: way is None or os.remove(s.file('crew.txt'))      # refused: the next start carries it over
            except OSError: pass
        s.bots = s.number()
    def number(s):
        """How many bots we would have: all that a match may have room for, or none. Nobody chooses it; what this PC carries is for tools/crew.py, who gets a seat for the server. None when the button above LAUNCH says off (tools/crew.py waits as long before it sends them away: one may think again), or nobody has touched it yet."""
        if bridge.NOGAME: return s.owned      # its owner's word (mac/star.py bots N)
        if get(s.file('lineup.txt')).strip() in ('both', 'enemy', 'mine'): s.had = time.monotonic(); return MOST
        return MOST if time.monotonic() - s.had < CALM else 0
    def staff(s):
        """The bots who are wanted now: always, also when nobody hosts, except in a friend's game, where the host has some. Until 27 Dec 2026 they came only after HOST A GAME."""
        s.bots = s.number(); c = s.carry()
        if s.docked and s.state == 'joined' and not s.carrying() and not (c or {}).get('by') and not (c or {}).get('own') and time.time() - s.came < LOADING: return      # the star is just about to ask for ours: not away and back again. A minute: until 31 Dec 2026 five seconds, and four bots who had begun to load were ended, for nothing
        n = 0 if s.state in ('joining', 'again') or s.state == 'joined' and not s.carrying() else s.bots      # in a party on a computer without the game one guest brings them, once the host has given that guest their numbers
        if s.star.key and s.asked is not None and n > s.asked and s.does == 'match' and not s.carrying(): return      # the line to the star broke in a match: ours do not load in the middle of it. But they do when the star asks for ours: then whoever had brought them has left, and nobody is there to play against (31 Dec 2026: 45 s alone in a Clash, and not one began to load)
        l = tuple((c or {}).get('numbers') or ()) if s.carrying() else ()
        if l != s.dealt and hasattr(s.crew, 'deal'): s.dealt = l; s.crew.deal(l)      # on a star several may bring some: which ones are ours
        if n != s.asked: s.asked = n; s.want(n)
    def carry(s): return s.last.get('carry') if s.state in ('hosting', 'joined') else None
    def carrying(s): return s.state == 'joined' and bool((s.carry() or {}).get('mine'))
    def offer(s):
        """To our bridge: the bots we would bring, for a host who has none (bridge.py bring())."""
        if s.state != 'joined' or not s.child: s.offered = '', 0; return
        # without test players of its own a PC promises none: until 0.1.44 it said eleven, was given the bots on a star and had nobody (three people searched for seven minutes, 30 Dec 2026)
        mine = s.carrying(); x = json.dumps(dict(bots=min(s.bots, getattr(s.crew, 'most', MOST)) if s.crew else 0, expect=s.due if mine else [], names=s.names if mine else {}), separators=(',', ':')).replace(' ', '\\u0020')
        if x != s.offered[0] or time.time() - s.offered[1] > 5: s.offered = x, time.time(); s.tell('carry ' + x)
    def wait(s):
        """How far is our own search? Our server knows (server/near.py waiting()); asked beside everything else, as it may have to ask the others."""
        while not s.over.wait(1.5):
            try:
                a = f"127.0.{os.environ.get('D1_NET', '0')}.{s.me}"; c = http.client.HTTPConnection(a, 8090, timeout=4, source_address=(a, 0)); c.request('GET', '/local/waiting'); r = c.getresponse(); w = r.read(99).decode().split() if r.status == 200 else (); c.close()
                s.waits = w if len(w) == 3 else None
                if s.star.key: c = http.client.HTTPConnection(a, 8090, timeout=4, source_address=(a, 0)); c.request('GET', '/local/now'); r = c.getresponse(); d = str(json.loads(r.read(999)).get('doing', '')) if r.status == 200 else ''; c.close(); s.does = d.partition(' ')[0]
            except (OSError, ValueError, AttributeError, http.client.HTTPException): s.waits = None
    def people(s):
        """On a star: what everybody is doing, from our server (server/star.py), for the list everybody gets."""
        while not s.over.wait(.7):
            try: a = f"127.0.{os.environ.get('D1_NET', '0')}.{s.me}"; c = http.client.HTTPConnection(a, 8090, timeout=4, source_address=(a, 0)); c.request('GET', '/local/people'); r = c.getresponse(); w = json.loads(r.read(9999)) if r.status == 200 else {}; c.close(); s.child and s.state == 'hosting' and s.tell('states ' + json.dumps(w, separators=(',', ':')).replace(' ', '\\u0020'))
            except (OSError, ValueError, http.client.HTTPException): pass
    # ---- for main.py
    def start(s):
        for f in ('party.do', 'party.do.now'):      # an order from the last time is nobody's wish now
            try: os.remove(s.file(f))
            except OSError: pass
        s.write(); s.t = threading.Thread(target=s.run, daemon=True); s.t.start(); s.crew and threading.Thread(target=s.count, daemon=True).start(); threading.Thread(target=s.people if bridge.NOGAME else s.wait, daemon=True).start()
    def stop(s):
        s.over.set(); s.t.join(8)
    def do(s, line): s.q.put(line)
    # ----
    def run(s):
        while not s.over.is_set():
            try: s.step()
            except Exception as e: s.log(f'PARTY FAILED {type(e).__name__} at line {e.__traceback__.tb_next.tb_lineno if e.__traceback__.tb_next else 0}'); time.sleep(1)      # not its words: an address may be in them
            time.sleep(.1)
        s.quit()
        try: os.remove(s.file('party.txt'))      # as if there had never been one
        except OSError: pass
    def step(s):
        f = s.file('party.do')
        if os.path.exists(f):
            try: os.replace(f, f + '.now'); t = get(f + '.now'); os.remove(f + '.now'); [s.q.put(x) for x in ([t] if re.match(r'join\b(?!\s+\d{1,2}\s*(\n|$))|star\b.*D1S', t, re.I | re.S) else t.splitlines()[:5])]      # an invitation or a key may be broken into lines
            except OSError: pass      # being written
        while not s.q.empty(): s.order(s.q.get())
        s.news(); s.able(); s.shines(); s.staff(); s.offer(); s.speak(); s.write()
    def order(s, line):
        k, _, t = line.strip().partition(' '); k = k.lower(); t = t.strip(); s.note = '', 0
        if k == 'host': s.state in ('hosting', 'starting') or s.host()
        elif k == 'leave': s.dim = s.dim or s.docked; s.quit(); s.state = 'solo'
        elif k == 'star': s.starry(t)
        elif k in ('invite', 'join', 'accept', 'bring', 'decline', 'boot', 'lead', 'in') and re.fullmatch(r'\d{1,2}', t): s.team(k, int(t))
        elif k == 'fireteam' and t.lower() in ('leave', 'lead', 'in', 'coming'): s.team(t.lower(), 0)
        elif k == 'join': s.enter(t)
        elif k == 'bots' and t.isdigit():
            if bridge.NOGAME: s.owned = min(MOST, int(t[:3])); put(s.file('crew.txt'), f'{s.owned} {bridge.SKILL}')      # the second number for a version before 0.1.19, should one come back
            elif not int(t[:3]): put(s.file('lineup.txt'), 'off'); s.had = -1e9      # a page from before that still sends a number: none, or some
            else:
                try: sure(s.file('lineup.txt')) in ('both', 'enemy', 'mine') or put(s.file('lineup.txt'), 'both')
                except OSError: pass      # refused: it stays as it is
        elif k == 'new':
            c = evening(s.user, True)
            if s.state == 'hosting': s.code = c; s.tell('code ' + c); s.say('This is a new invitation. The old one lets nobody in any more; who is here stays.')
        elif k: s.log('PARTY an order nobody knows' + (f': {k[:20]!r}' if k.isalpha() else ''))      # a key by itself is none, and stays out of the log
    def team(s, do, n):
        if not (s.state == 'joined' and s.last.get('star')): return s.say('Fireteams need a star, and you are not connected to one right now.')
        s.tell('team ' + json.dumps(dict(do=do, n=n), separators=(',', ':')))
    def able(s):
        """The star hears that our game says itself when it is in a fireteam, until it knows. Whoever never says it (an older version, or real fireteams switched off) counts as in at once, as before."""
        x = s.last.get('star') if s.state == 'joined' and not bridge.NOGAME and os.environ.get('D1_FIRETEAM') == '1' else None
        if x and 'in' in x.get('can', ()) and not x.get('knows') and time.time() - s.__dict__.get('abled', 0) > 3: s.abled = time.time(); s.team('tells', 0)
    # ---- the star
    def starry(s, t):
        """star KEY | leave | off | on"""
        k = t.lower(); s.wrong = '', 0
        if k == 'leave':
            s.docked and s.quit(); s.star.forget(); s.dim = False
        elif k == 'off': s.dim = True; s.docked and s.quit()
        elif k == 'on': s.dim = False; s.next = 0; s.shine = 'connecting', ''
        else:
            try: s.star.take(t)
            except ValueError as e: s.wrong = str(e), time.time() + 12; return
            except OSError: s.wrong = 'The key could not be written down on this PC.', time.time() + 12; return
            s.quit(); s.state = 'solo'; s.dim = False; s.next = 0; s.slips = 0; s.shine = 'connecting', ''; s.log('PARTY a key for a star was given')
    def busy(s):
        """Is a search or match under way here that began without the star? Then it can wait."""
        on = s.does in ('match', 'searching'); s.apart = on and (s.apart if s.played else s.state != 'joined'); s.played = on; return s.apart
    def shines(s):
        """Connect when there is a star, nothing else is going on and nobody plays."""
        b = s.busy()
        if s.docked:
            if s.child and b != s.held: s.held = b; s.tell(f'hold {int(b)}')
            return
        if s.star.key and not s.dim and s.shine[0] != 'refused' and s.state in ('solo', 'failed') and not s.child and not b and time.time() > s.next:
            s.docked = True; s.held = None; s.came = 0; s.heard = 0; s.spawn('join', f'HOLE={20000 + int(s.who[:4], 16) % 20000}', D1_AT=s.star.where(), D1_CODE=starkeys.code(s.star.secret), D1_STAR='1')
    def moon(s, d):
        """News from the line to the star. The old state only ever says solo or joined for it."""
        k, why = d.get('state'), d.get('why')
        if k == 'again':
            n = int(d['number'])
            if n not in PEOPLE: s.quit(); s.state = 'solo'; s.shine = 'refused', 'The star gave out a number that does not exist.'; return
            put(s.file('number.txt'), str(n)); s.drop(); s.docked = False; s.again = 'star'; s.state, s.words = 'again', f'Your number is taken on the star. The game starts again as player {n} and connects by itself.'; s.log(f'PARTY start again as player {n}'); return
        if k == 'failed':
            s.quit(); s.state = 'solo'; s.log(f'PARTY the star does not let us in: {why}')
            s.shine = 'refused', ('The star has a newer version of the game. Close the game and start it again: it updates itself.' if d.get('newer') else 'The star has an older version of the game. Its owner has to update it.') if why == 'versions' else 'The star does not know this key any more. Ask its owner for a new one.'; return
        if k == 'joined':
            x = d.get('star') or {}
            if x and d.get('at') != s.heard: s.heard = d.get('at'); s.star.heard(x.get('at', ''), x.get('name', ''))
            if s.state != 'joined': s.state = 'joined'; s.came = time.time(); s.slips = 0; s.log('PARTY on the star')
            s.shine = 'connected', ''
        else:
            if s.state == 'joined': s.state = 'solo'; s.log('PARTY the line to the star is gone')
            s.shine = ('away', dict(twice='This key is in use on another PC at the moment.', full='All places on the star are taken. It goes on by itself when one is free.', address='The address of the star is not found. Is this PC on the internet?').get(why, 'The star does not answer. You can play on this PC meanwhile. It connects again by itself.')) if why else ('connecting', '')
    def say(s, t): s.note = t, time.time() + 12      # for a moment; then again what is going on
    def hear(s, n, k, t):
        """What the star has told this person alone. A no, or that it could not be done, is said in the game as well (line `told`); who comes and goes the game sees by itself."""
        s.say(t)
        if k in ('declined', 'full', 'gone', 'late', 'booted'): s.tale = n, t
    def want(s, n=None):
        if not s.crew: return
        try: s.crew.want(s.bots if n is None else n)      # 0 ends them; crew.stop() is for whoever made the crew: after it none come any more
        except Exception as e: s.log(f'PARTY the test players: {type(e).__name__} {e}')
    def count(s):
        told, beat = '', 0
        while not s.over.wait(1):
            if not s.asked: s.there, s.names, s.due = 0, {}, []; continue
            try: s.due = list(s.crew.expect()) if hasattr(s.crew, 'expect') else []; n = int(s.crew.there()); l = s.crew.copies() if hasattr(s.crew, 'copies') else range(2, 2 + n); w = s.crew.names() if hasattr(s.crew, 'names') else {}; s.names = {int(k): bridge.clean_name(str(w.get(k, '')).encode()) or f'Bot {k}' for k in l}; s.there = n; k = json.dumps(s.names, separators=(',', ':')).replace(' ', '\\u0020'); beat += 1; (k != told or beat % 5 == 0) and s.child and s.tell('names ' + k); told = k      # again now and then: the bridge may be a new one
            except Exception: s.there, s.names, s.due = 0, {}, []
    # ---- the bridge
    def spawn(s, *a, **e):
        env = {k: v for k, v in os.environ.items() if k not in ('D1_CODE', 'D1_CODE2', 'D1_AT', 'D1_WANT')}; env.update(D1_PARTY='1', D1_STARKEYS=s.user, D1_ME=str(s.me), D1_WHO=s.who, D1_FRIENDS=s.file('friends.txt'), D1_PLAYERFILE=s.file('player.json'), PYTHONIOENCODING='utf-8', **e)
        p = s.child = subprocess.Popen([sys.executable, *(['-I'] if sys.flags.isolated else []), '-u', os.path.join(ROOT, 'tools', 'bridge.py'), *a], env=env, cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace', creationflags=0x08000000); s.last = {}; s.since = time.time()
        def read():
            for x in p.stdout:
                if x[:1] == '@':
                    try: d = json.loads(x[1:]); s.child is p and s.last.update(d, at=time.time())
                    except ValueError: pass
                else: s.log('BRIDGE ' + re.sub(r'[A-Z2-9]{5}(-[A-Z2-9]{5}){2,}|D1[JAS]-\S+|(::ffff:)?\d+\.\d+\.\d+\.\d+(:\d+)?|[\w-]+(\.[\w-]+)+:\d+', '..', x.rstrip())[:300])
        threading.Thread(target=read, daemon=True).start()
    def tell(s, x):
        try: s.child.stdin.write(x + '\n'); s.child.stdin.flush()
        except (OSError, ValueError, AttributeError): pass
    def drop(s):
        """End the bridge, politely first: the others know at once. Every port it had is free afterwards."""
        p, s.child = s.child, None
        if not p: return
        try: p.stdin.write('bye\n'); p.stdin.flush()
        except (OSError, ValueError): pass
        try: p.wait(3)
        except subprocess.TimeoutExpired: p.kill(); p.wait(5)
        try: p.stdin.close()
        except OSError: pass
    def quit(s):
        was = s.state; s.docked = False; s.next = time.time() + 1; s.state = 'solo' if was != 'again' else was; s.join = ''; s.where = None; s.words = ''
        s.write(); s.drop(); s.tunnel.stop(); s.last = {}
        if s.over.is_set(): s.want(0)
    def host(s):
        s.quit(); s.tries = 0; s.state = 'starting'; s.outside = ''; s.write(); s.tunnel.start(); s.listen()
    def listen(s):
        s.code = evening(s.user); mine = ','.join(map(str, (s.me, *HELP))); shown = os.environ.get('D1_DIRECT') or ('1' if not s.tunnel.at or get(s.file('direct.txt')).lower() == 'yes' else '0'); s.spawn('host', f'PORT={os.environ.get("D1_PORT", PORT)}', f'MINE={mine}', 'THEIRS=' + ','.join(str(n) for n in PEOPLE if n != s.me), *([f'ALSO={os.environ.get("D1_ALSO", TUNNEL)}'] if s.tunnel.at else []), D1_CODE=s.code, D1_DIRECT=shown)
    def enter(s, t):
        """What was on the clipboard: an invitation, an answer from somebody who does not get in, or an address and a code."""
        if t.strip().lower() == 'star': s.next = 0; return      # after a start with another number: shines() does it
        if re.search('D1S-', t[:4000].upper()): return s.starry(t)      # a key, pasted where an invitation goes
        try:
            if re.search('D1A-', t[:2000].upper()):
                at = bridge.invited(t, 'D1A')[0]
                if s.state != 'hosting': return s.say('This is an answer: it is for the one who hosts. To join somebody you need their invitation.')
                [s.tell('hole ' + x) for x in at.split(',')[:2] if re.fullmatch(r'\d+\.\d+\.\d+\.\d+:\d+', x)]; s.log('PARTY a friend\'s answer: our side knocks too'); return s.say('Thanks: this PC now lets your friend in, if both routers allow it. Give it half a minute.')
            got = bridge.invited(t)
        except ValueError as e: return s.fail(str(e))
        if not got and (c := re.search(f'(?<![A-Z0-9])[{bridge.LETTERS}]{{5}}(-[{bridge.LETTERS}]{{5}}){{3}}(?![A-Z0-9])', t.upper())):
            a = next((x for x in (t[:c.start()] + ' ' + t[c.end():]).split() if re.fullmatch(r'[A-Za-z0-9][\w.-]*\.[\w.-]+(:\d{1,5})?', x)), None); got = a and (a, c[0])
        if not got or not bridge.places(got[0]): return s.fail('There is no invitation in what was copied. Copy all of it, from D1J- to the end, and try again.')
        if s.state in ('hosting', 'starting') and got[1] == s.code: return s.say('This is your own invitation: send it to your friends.')
        if s.state in ('joined', 'joining') and s.where == got: return
        s.quit(); s.where, s.join, s.state, s.tries = got, bridge.invitation(*got), 'joining', 0; s.write(); s.staff(); s.call()      # our own bots go first: the host's come under the same numbers
    def call(s): s.spawn('join', f'HOLE={20000 + int(s.who[:4], 16) % 20000}', D1_AT=s.where[0], D1_CODE=s.where[1])      # always the same port for this install: with many routers the door outside then stays the same, and an answer given before is still good
    def fail(s, why):
        """Something asked for cannot be done. Whoever hosts or is joined goes on."""
        if s.state in ('hosting', 'starting', 'joined', 'joining'): return s.say(why)
        s.state, s.words = 'failed', why
    def news(s):
        d = dict(s.last); p = s.child
        if s.docked:
            if d.get('state'): s.moon(d)
            if s.docked and p and p.poll() is not None and s.child is p: s.log(f'PARTY the bridge ended by itself, code {p.poll()}'); s.quit(); s.slips += 1; s.next = time.time() + min(300, 5 * s.slips); s.shine = 'away', 'The star could not be reached. Trying again.'
            return
        if s.state == 'starting' and d.get('port') and (d.get('nat') or time.time() - s.since > 4): s.state = 'hosting'; s.log('PARTY hosting')
        if s.state in ('joining', 'joined') and d.get('state'):
            if d['state'] == 'again':
                n = int(d['number'])
                if n in PEOPLE: j = s.join; put(s.file('number.txt'), str(n)); s.drop(); s.again = j; s.state, s.words = 'again', f'Your number is taken at the host. The game starts again as player {n} and joins by itself.'; s.log(f'PARTY start again as player {n}'); return
                s.drop(); s.state, s.words = 'failed', 'The host gave out a number that does not exist.'; return
            if d['state'] == 'failed':
                s.words = ('The two versions do not match: ' + ('the host has a newer one. Close the game and start it again: it updates itself.' if d.get('newer') else 'the host has an older one and has to close the game and start it again.')) if d['why'] == 'versions' else WHY['code'] if d['why'] == 'code' else 'The host was not reached. ' + ('Try the invitation again when they host.' if d['why'] in ('stopped', 'lost', 'nobody', 'full') else 'Is it the newest invitation, and are they hosting? If they are, one of the two routers keeps you apart: let somebody else host, or the host needs a tunnel.')
                s.drop(); s.state = 'failed'; s.log(f'PARTY not joined: {d["why"]}'); return
            if d['state'] != s.state: s.state = d['state']; s.log('PARTY ' + s.state)
        if p and p.poll() is not None and s.child is p and s.state in ('starting', 'hosting', 'joining', 'joined'):      # it fell over
            s.log(f'PARTY the bridge ended by itself, code {p.poll()}'); s.child = None; s.tries += 1
            if s.tries > 3: was = s.state; s.tunnel.stop(); s.state = 'failed'; s.words = 'This PC does not let the game open the connection. Is another copy of this game hosting here?' if was in ('starting', 'hosting') else 'The connection to the host broke off several times. Try to join once more; if it stays like this, press F8 and send the report.'
            elif s.state in ('starting', 'hosting'): s.state = 'starting'; s.listen()
            else: s.state = 'joining'; s.call()
    def speak(s):
        """The sentence for the page, and the invitation."""
        d = s.last; s.invite = s.way = s.answer = ''; now = time.time(); taken = d.get('taken')
        if s.state == 'solo': s.words = ''
        elif s.state == 'starting': s.words = 'Getting ready ...'
        elif s.state == 'hosting':
            if d.get('public'): s.outside = d['public']
            elif d.get('nat') == 'many': s.outside = ''
            home = [f'{a}:{d.get("port", PORT)}' for a in s.homes()]; out = ['=' + s.tunnel.at] if s.tunnel.at else ['~' + s.outside] if s.outside else []; s.way = 'internet' if s.tunnel.answers or not s.tunnel.at and out else 'home'; s.invite = bridge.invitation(','.join(home + out), s.code) if home or out else ''
            if s.tunnel.at: s.words = 'Friends can join, from anywhere. Send them the invitation.' if s.tunnel.answers else 'Friends in your home network can join. The tunnel to the internet does not answer yet; the invitation is good for both.'
            elif s.outside: s.words = 'Send your friends the invitation. At home it works at once. From the internet it depends on your routers: if somebody does not get in, their game shows an answer. They send it to you, you copy it and paste it here.'
            elif d.get('nat') == 'many': s.words = 'Only friends in your home network can join: your router does not let anybody find this PC from the internet. For friends elsewhere let one of them host.'
            else: s.words = 'Only friends in your home network can join: this PC could not learn its address on the internet.'
            if not home and not out: s.words = 'This PC is in no network: nobody can join.'
            at = ','.join(home + out)
            if at and (at, s.child) != s.placed: s.placed = at, s.child; put(s.file(starkeys.PLACES), at); s.tell('at ' + at)      # for new keys, and for those who have one
        elif s.state == 'joining':
            s.words = WHY.get(d.get('why'), 'Joining ...'); open_ = any(k == '~' for _, _, k in bridge.places(s.where[0]))
            if open_ and d.get('why') in ('silent', 'nobody') and now - s.since > 6:
                if d.get('public'): s.answer = bridge.invitation(d['public'], 'answer', 'D1A'); s.words = 'The host\'s router does not let you in yet. Send your answer to the host: they copy it, open this page and paste it. Then it goes on by itself.'
                elif d.get('nat') == 'many': s.words = 'The host\'s router does not let you in, and yours lets nobody answer. Try the other way round: you host and they join.'
        elif s.state == 'joined' and d.get('star'): s.words = s.starlit(d['star'], d.get('carry') or {})
        elif s.state == 'joined': s.words = s.alike(d['carry']) if d.get('carry') else 'You are in. Pick the same playlist as the host.' if any(x[0] == d.get('person') for x in d.get('on', ())) else 'Connected to the host. Waiting for their game.'
        if s.state in ('hosting', 'joined'): s.words += s.line(d)
        if taken and s.state in ('hosting', 'joined'): s.words = f'Player {taken[0]} cannot be shown here: another copy of the game on this PC has that number. Close it.'
    def alike(s, c):
        """The host has no game: nobody's playlist is the right one, and the bots are somebody's."""
        who = next((bridge.clean_name(str(x[1]).encode()) for x in s.last.get('on', ()) if x[0] == c.get('by')), '') or f'Player {c.get("by")}'
        return 'You are in. All pick the same playlist.' + (' Your bots play for the whole party.' if c.get('mine') else f' {who} brings the bots.' if c.get('by') else ' There are no bots here; whoever turns them on (BOTS, above LAUNCH) brings them.')
    def starlit(s, x, c):
        """On a star: what the others of our fireteam search, or how it goes here."""
        me = next((p for p in x['people'] if p[0] == s.me), None); team = [p for p in x['people'] if me and me[3] and p[3] == me[3] and p[0] != s.me]; w = x.get('say')
        if w and w[0] != getattr(s, 'word', 0):
            first = not hasattr(s, 'word'); s.word = w[0]
            if not first and w[1] in SAID: s.hear(w[0], w[1], SAID['own' if w[1] == 'full' and w[2] == s.me else w[1]].format(next((p[1] for p in x['people'] if p[0] == w[2]), '') or f'Guardian {w[2]}'))
        elif not w: s.word = 0
        if t := next((p for p in team if p[2].startswith('searching ')), None):
            if me[2] != t[2]: return f'{t[1] or "Your fireteam"} searches {t[2][10:]}' + ('.' if os.environ.get('D1_FIRETEAM') == '1' else ': pick it too, they wait for you for a moment.')
        return (f'You are on {x["name"] or "the star"}. ' if s.docked else 'You are in. ') + (('The leader of your fireteam picks the playlist, everybody goes along.' if os.environ.get('D1_FIRETEAM') == '1' else 'Your fireteam finds each other when all pick the same playlist.') if team else 'Pick any playlist: whoever searches the same one may come into your match.') + (' Bots fill up what is left.' if x.get('own') or c.get('by') else ' There are no bots here; whoever turns them on (BOTS, above LAUNCH) brings them.')
    def line(s, d):
        """' (direct, 38 ms)', with the names when one hosts. The number is a new one every ten seconds only: the page need not twitch."""
        w = d.get('ways') or {}; l = [(x[0], bridge.clean_name(str(x[1]).encode()) or f'player {x[0]}', w[str(x[0])], x[2]) for x in d.get('on', ()) if w.get(str(x[0])) in bridge.WAYS and x[2]]; k = s.state, [x[:3] for x in l]
        if k != s.lined[0] or time.time() - s.lined[1] > 10: s.lined = k, time.time(), ' (' + '; '.join((x[1] + ': ' if s.state == 'hosting' else '') + f'{bridge.WAYS[x[2]]}, {x[3]} ms' for x in l[:4]) + ')' if l else ''
        return s.lined[2]
    def homes(s):
        if time.time() - getattr(s, 'looked', 0) > 30: s.looked = time.time(); s.net = at_home()
        return s.net
    def name(s, f, other):
        try:
            with bridge.patient.look(f, wait=.3) as h: return bridge.clean_name(str(json.load(h).get('name', '')).encode()) or other
        except (OSError, ValueError, AttributeError): return other
    def lines(s):
        d = s.last; host = d.get('person') or s.me if s.state == 'joined' else s.me; c = s.carry(); by = (c or {}).get('by') or 0; person = s.me if c else host; words = s.note[0] if time.time() < s.note[1] else s.words; ms = lambda x: str(x) if x else '-'; g = lambda n, w: bridge.clean_name(str(w).encode()) or f'Guardian {n}'
        x = d.get('star') if s.state in ('hosting', 'joined') else None; o = []
        if s.wrong[0] and time.time() < s.wrong[1]: o.append(('star', s.shine[0] if s.star.key else 'none', s.star.name or '-', s.wrong[0]))
        elif not s.star.key: o.append(('star', 'none', '-', ''))
        elif s.docked or s.state in ('solo', 'failed', 'again') and not s.dim: o.append(('star', s.shine[0], s.star.name or '-', s.shine[1] or ('Connecting to the star ...' if s.shine[0] == 'connecting' else '')))      # connected says it all, the page has a line of its own
        else: o.append(('star', 'away', s.star.name or '-', 'Switched off for now.' if s.dim else 'You are in another game. When you leave it the star comes back.'))
        o += [('person', n, g(n, w), t or '-', l or '-', '-' if n == s.me or t == 'offline' else ms(z + self_ms if z and s.state == 'joined' else z), 'you' if n == s.me else 'friend') for self_ms in [next((y[2] for y in d.get('on', ()) if y[0] == host), 0) or 0] for n, w, t, l, z in (x or {}).get('people', ())]; o += [('can', c) for c in (x or {}).get('can', ())]; 'clans' in (x or {}) and (o.append(('clans', ','.join(map(str, x['clans'])) or '-')), x.get('called') and o.append(('called', x['called']))); 'writes' in (x or {}) and o.append(('writes', ','.join(map(str, x['writes'])) or '-')); (x or {}).get('coming') and o.append(('coming', ','.join(map(str, x['coming'])))); o += [('invited', n, next((g(n, p[1]) for p in x['people'] if p[0] == n), f'Guardian {n}')) for n in (x or {}).get('invited', ())]
        s.state == 'joined' and getattr(s, 'tale', None) and o.append(('told', *s.tale))
        o += [('state', s.state), ('me', s.me), ('person', person), ('host', host), ('words', words)]; by and o.append(('carrier', by)); (c or {}).get('all') and o.append(('carriers', ','.join(map(str, c['all'])))); (c or {}).get('whose') and o.append(('whose', ','.join(f'{n}:{m}' for n, m in c['whose'].items()))); (c or bridge.NOGAME) and o.append(('nogame', 'yes')); s.waits and o.append(('waiting', *s.waits))
        if s.state == 'hosting': o += [('invite', s.invite), ('way', s.way)]
        if s.state == 'joining' and s.answer: o += [('answer', s.answer)]
        if s.asked: o += [('expect', ','.join(map(str, s.due)) or '-'), ('short', getattr(s.crew, 'words', '') or '-')]      # who of them is here or on the way (server/lineup.py waits for these), and why not all
        elif s.state == 'hosting' and by: o += [('expect', ','.join(map(str, c['expect'])) or '-'), ('short', '-')]
        o += [('bots', c['bots'], sum(x[0] in HELP for x in d.get('on', ()))) if s.state == 'hosting' and by else ('bots', s.bots, s.there), ('player', s.me, (x or {}).get('called') or s.name(s.file('player.json'), f'Guardian {s.me}'), '-', 'you')]
        if s.state in ('hosting', 'joined'):
            o += [('player', n, bridge.clean_name(str(w).encode()) or f'Bot {n}' if n in HELP else g(n, w), ms(t), 'bot' if n in HELP else 'host' if n == host else 'friend') for n, w, t in d.get('on', ()) if n != s.me]
        if s.state == 'hosting' or s.carrying(): o += [('player', n, w, '-', 'bot') for n, w in sorted(s.names.items()) if n in HELP]
        if s.state == 'joined' and d.get('friend') in ('with', 'against'): o += [('friend', d['friend'])]      # what the host has chosen for their friends (shim/src/teams.rs): any game may be the one that gives out the teams
        return ''.join('\t'.join(' '.join(str(x).split()) for x in l) + '\n' for l in o)
    def write(s):
        """At every change, but not for every millisecond of the line; and every three seconds, so that readers see we are alive."""
        for k in ('invite', 'way', 'answer'): s.__dict__.setdefault(k, '')
        t = s.lines(); k = re.sub(r'(?m)^(player\t\d+\t[^\t]*\t|person(?:\t[^\t\n]*){4}\t)[^\t\n]*', r'\1', t)
        if k != s.told[0] or time.time() - s.told[1] > 3: put(s.file('party.txt'), t); s.told = k, time.time()
def main():
    """By itself, for tests: party.py USER NUMBER. Orders come through party.do."""
    import together; together.together(); os.environ['D1_PARTY'] = '1'; sys.stdout.reconfigure(errors='replace', encoding='utf-8'); p = Party(sys.argv[1], int(sys.argv[2]), lambda *a: print(*a, flush=True)); p.start()
    for _ in sys.stdin: break      # until whoever started us says something or is gone
    p.stop()
if __name__ == '__main__': main()
