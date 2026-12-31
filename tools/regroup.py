# SPDX-License-Identifier: GPL-2.0-or-later
"""Keeps waiting test players searching: regroup.py COPIES=1,2,3,4,5 [ASK=COPY whose server knows the bots modifier, the first of them] [FOLLOW=7: the person whose list they go to, when that is not the copy asked for the modifier: the stand-in's player 1 is a test player itself] [LEAD=1: a test player leads the group, so a change of the modifier means gathering anew] [SECS=7200]
The game gives up a search after ten minutes and goes back to orbit; and a group gathered for one choice does not fit another.
Also a module: tools/crew.py sets C, ASK, MENUS and WAITS itself and calls Group.turn()."""
import os, sys, json, subprocess, threading, time, socket, urllib.request, shutil; from concurrent.futures import ThreadPoolExecutor; from pathlib import Path
R = Path(__file__).resolve().parent.parent; os.chdir(R); a = dict(x.split('=', 1) for x in sys.argv[1:] if '=' in x); C = [int(x) for x in a.get('COPIES', '').split(',') if x]; ASK = int(a.get('ASK', C[0] if C else 1)); LEAD = a.get('LEAD') == '1'
BASH = shutil.which('bash') or ''; BASH = BASH if BASH and 'system32' not in BASH.lower() and 'windowsapps' not in BASH.lower() else r'C:\Program Files\Git\bin\bash.exe'
BOTS = ()      # every number that is a bot's, where the caller knows more than its own
LIVE = int(os.environ.get('D1_LIVE_BASE') or 8096); MENUS = True; WAITS = False      # MENUS: may tools/queue.sh click its way when the game does not know `search`? WAITS: nobody searches before the person has
def say(t): print(time.strftime('%H:%M:%S'), t, flush=True)
def live(n, *c):
    try:
        with socket.create_connection(('127.0.0.1', LIVE + n), 1) as s:
            f = s.makefile('r', encoding='utf-8', errors='replace'); s.settimeout(15); r = ''
            for x in c: s.sendall((x + '\n').encode()); r = f.readline()
            return r
    except OSError: return ''
QUICK = [False]      # do these copies know `search` and `leave` (shim/src/search.rs)?
STATES = ('setup:orbit', 'setup:matchmaking', 'setup:activity_session_creation', 'activity:in_world')
def where(n):
    if not (R / 'logs' / f'.now{n}').exists(): return ''      # not started: asking costs a second
    r = live(n, 'state'); return next((x + ' since' for x in STATES if x + ' since' in r), r[:60])
ALL = [()]      # every bot the asked server knows of: only these are sent out of a search
def lineup():
    try:
        with urllib.request.urlopen(f"http://127.0.{os.environ.get('D1_NET', '0')}.{ASK}:8090/local/lineup", timeout=2) as r: t = r.read().decode().split()
    except OSError: return None
    ALL[0] = [int(x) for x in t[3].split(',') if x.isdigit()] if len(t) == 4 else ()
    return ('', list(C)) if len(t) != 4 else (t[0], [int(x) for x in t[2].split(',') if x.isdigit()])
LISTS = {0x5459ec33: 'elimination', 0x40cb1b93: 'clash', 0xc0c6e343: 'trials', 0x05e233c7: 'rumble', 0xd7d8887b: 'salvage', 0x8431e527: 'control', 0x8e631e45: 'rift', 0x24a4f762: 'supremacy', 0xa69f1ab0: 'skirmish', 0xe732d0e4: 'zone', 0x5feed93e: 'doubles', 0xd7bece61: '357', 0xab87eae9: '361', 0x1bea1631: '366', 0x03d63cd2: '369', 0xea9cedd6: '362', 0xf8a55282: '363', 0x9d97917f: '364', 0xaf90f1eb: '365', 0xc60ca719: '351', 0xfef612a9: '352', 0x560b24d7: '353', 0x20a98900: '354', 0xe912436f: '355', 0x3cc61baf: '360', 0x647253aa: '367', 0xd72b1f06: '368'}      # the last sixteen go by their numbers, the eight of 30 Dec 2026 being Iron Banner's five, Inferno Rumble, Mayhem and Inferno Supremacy; the eight before: Mayhem Clash, Mayhem Rumble, Combined Arms, Rumble Supremacy, and the mixes Inferno 3v3 and 6v6, Freelance 3v3 and 6v6, by their numbers (shim/src/search.rs takes those as well). Without them the bots searched Elimination while the person waited (29 Dec 2026)
TOWER = 0xdf283afb
LIST = [os.environ.get('LIST') or 'elimination']; RAW = ['']      # RAW: what the person's server said last
def sought():
    """The list the person searches in, by the name queue.sh knows; '' as long as they have not searched, or another PC's older copy cannot say."""
    try:
        with urllib.request.urlopen(f"http://127.0.{os.environ.get('D1_NET', '0')}.{a.get('FOLLOW', ASK)}:8090/local/sought{'?own' if 'FOLLOW' in a else ''}", timeout=2) as r: RAW[0] = r.read().decode(); return LISTS.get(int(RAW[0], 16), '')
    except (OSError, ValueError): return ''
def idles():
    """Does the person not play at all? Nothing searched yet, or in the Tower. An unknown list is a private match, and there the test players are wanted (server/activity.py)."""
    return RAW[0] in ('', 'none', f'{TOWER:x}')
def theirs(n):
    """The list test player n searches in itself: one still signing in when the person chose another list went on into the old one, and stayed there (26 Dec 2026)."""
    try:
        with urllib.request.urlopen(f"http://127.0.{os.environ.get('D1_NET', '0')}.{n}:8090/local/sought?own", timeout=2) as r: x = int(r.read().decode(), 16); return 'elsewhere' if x == TOWER and not os.environ.get('D1_ROAM') else LISTS.get(x, '')      # only the Tower: a list not known here may be a match all the same. 'none', not searched yet, is no number
    except (OSError, ValueError): return ''
def leave(l):
    """Out of the search. Once others are in it (2/6) the game asks "Exit Matchmaking?" and wants A as well: with B alone a grouped test player stayed in the old list for good (27 Dec 2026)."""
    l = [n for n in sorted(l, reverse=True) if not live(n, 'leave').startswith('left')]      # the game's own way first, one after the other, whoever leads the group last: all at once they hand it to each other and hang. An older build says "unknown command"
    if not l: return
    [live(n, 'press B') for n in l]
    for _ in range(3):
        time.sleep(2); l = [n for n in l if 'matchmaking' in where(n)]
        if not l: return
        [live(n, 'press A') for n in l]
def queue(l, what=None):
    """Into the search for what, or LIST[0]: by the game's own way, all at once; whoever that does not move goes through the menus."""
    with ThreadPoolExecutor(len(l) or 1) as x: r = dict(zip(l, x.map(lambda n: live(n, f'search {what or LIST[0]}'), l)))
    QUICK[0] = QUICK[0] or any(t.startswith('searching') for t in r.values()); l = [n for n in l if not r[n].startswith(('searching', 'on its way'))]
    if l and not MENUS: say(f'did not begin to search: { {n: r[n].strip()[:80] for n in l} }')
    if not l or not MENUS: return
    say(f'by the menus: { {n: r[n].strip()[:60] for n in l} }'); p = [subprocess.Popen([BASH, 'tools/queue.sh'], env=dict(os.environ, D1_ME=str(n), D1_LIVE_PORT=str(LIVE + n), D1_NO_RENDER='1', FAST='1', LIST=what or LIST[0]), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) for n in l]; [x.wait() for x in p]
def lead(go, what=None):
    """The first one opens the group; the others come when it is there. All at once, each opens its own and they take half a minute to merge."""
    first, rest = go[:1], go[1:]; queue(first, what); stop = time.time() + 12
    while rest and time.time() < stop and 'matchmaking' not in where(first[0]): time.sleep(.5)
    time.sleep((1 if QUICK[0] else 2.5) if rest else 0); rest and queue(rest, what)
def mend(at, still, slow):
    """What a test player gets into and does not leave by itself. Never the person's copy: only those of COPIES are touched."""
    t = time.time()
    for n in C:
        if ('in_world' in at[n] or 'matchmaking' in at[n]) and theirs(n) == 'elsewhere':      # on the way to the Tower or in it, while its team waits
            say(f'copy {n} strayed: {live(n, "leave world" if "in_world" in at[n] else "leave").strip()[:80]}')
        slow[n] = slow.get(n, t) if 'session_creation' in at[n] else t      # usually a second; 90 s when somebody vanished out of the group, and then "error.state_timed_out"
        if t - slow[n] > 20: say(f'copy {n} hangs before the search: {live(n, "leave").strip()[:80]}'); slow[n] = t
        still[n] = still.get(n, t) if 'setup:orbit' in at[n] else t      # who takes no part sits in orbit, and after 65 minutes the game sends them back to the title (twice two copies on 26 and 27 Dec 2026)
        if t - still[n] > 900: live(n, 'press B'); still[n] = t
HOLDERS = [lambda: [ASK]]      # whose servers may hold the match: the person's, and with bots in somebody else's party everybody's in it (tools/crew.py)
def strand(at, seen, bots):
    """Bots whose match every person has left go home: they played it to its end among themselves, and whoever searched anew waited for them for minutes (28 Dec 2026). seen: {holder: when the last person was in it}. A match of bots alone, for tests, never had one."""
    t = time.time()
    if not any('in_world' in x for x in at.values()): seen.clear(); return
    for h in HOLDERS[0]():
        try:
            with urllib.request.urlopen(f"http://127.0.{os.environ.get('D1_NET', '0')}.{h}:8090/local/seats", timeout=2) as r: l = [int(x) for x in json.loads(r.read())]
        except (OSError, ValueError, TypeError): continue      # an older version does not know the question
        if any(n not in bots for n in l): seen[h] = t
        elif not l: seen.pop(h, None)
        elif h in seen and t - seen[h] > 5:
            go = [n for n in l if n in C and 'in_world' in at[n]]; go and say(f'every person has left the match: {go} go home'); [live(n, 'leave world') for n in go]; seen.pop(h)
def ask(n, path):
    try:
        with urllib.request.urlopen(f"http://127.0.{os.environ.get('D1_NET', '0')}.{n}:8090/local/{path}", timeout=2) as r: return r.read().decode()
    except (OSError, ValueError): return ''
def posts():
    """What a star says about each bot (server/star.py posts()); None: not on a star, or one from before 0.1.54, and then all go to one list."""
    try: x = json.loads(ask(ASK, 'posts')); return dict(go={int(k): int(v, 16) for k, v in x['go'].items()}, watch={int(n) for n in x['watch']}, lent={int(n) for n in x['lent']})
    except (ValueError, KeyError, TypeError, AttributeError): return None
def down(n):
    """Is copy n in a match and not alive at this moment? As its head sees it (tools/player.py tick())."""
    w = live(n, 'eyes').split(); return bool(w) and w[0].isdigit() and int(w[0]) < 40000 and (int(w[0]) > 700 or not any(p[2] == '1' for x in w[1:] if len(p := x.split(',')) > 7))
PLAIN = ('clash', 'control', 'supremacy', 'zone')      # where nobody carries anything (as the Spark in Rift) and nobody is helped up: only there may one leave alive. In the mixed lists nobody knows which mode it is
LONG, FAR = 12, 35      # seconds until a bot that does not die may also leave alive, and how far everybody has to be then
def unseen(n):
    """Is copy n alive with nobody near and nobody in its sight, friend or enemy? Then nobody sees it go."""
    w = live(n, 'eyes').split(); l = [p for x in w[1:] if len(p := x.split(',')) > 7]; me = next((p for p in l if p[2] == '1'), None)
    try:
        if not me or int(w[0]) >= 300 or any(p[3] != '0' or sum((float(p[k]) - float(me[k])) ** 2 for k in (4, 5, 6)) < FAR ** 2 for p in l if p is not me): return False
        r = [' '.join(f'{float(q[4])} {float(q[5])} {float(q[6]) + 1.4}' for q in (me, p)) for p in l if p is not me and p[1] == me[1]]; return not r or live(n, 'rays ' + ' '.join(r)).strip() == '1' * len(r)      # the game tells a line of sight only to enemies: for friends a wall has to be between
    except ValueError: return False
BIG = (0x40cb1b93, 0x8431e527, 0xc60ca719, 0xfef612a9)      # tools/bots.py More.BIG: one of these among several searches, and the six more are wanted
class Group:
    """What the watcher remembers between two looks."""
    def __init__(s): s.now = None; s.new, s.since = None, 0; s.idle = {}; s.still = {}; s.slow = {}; s.seen = {}; s.sent = {}; s.watch = set(); s.lost = {}; s.thread = None
    def spare(s):
        """Beside the rest: who of ours stands in a big match while somebody else's search has no bots leaves it as people do, when it is down, if the star says so (server/star.py spare()): never in front of somebody."""
        gone, since = {}, {}
        while True:
            time.sleep(.4); since = {n: since.get(n, time.time()) for n in s.watch}
            for n in [n for n in C if n in s.watch and time.time() - gone.get(n, 0) > 15]:
                try:
                    if 'in_world' in where(n) and ((d := down(n)) or time.time() - since.get(n, 1e12) > LONG and theirs(n) in PLAIN and unseen(n)) and ask(n, 'spare') == 'go': a = live(n, 'leave world').strip(); gone[n] = time.time() if not a.startswith('not') else 0; say(f'copy {n} {"is down" if d else "is seen by nobody"} and leaves for another match: {a[:60]}')
                except Exception as e: say(f'spare: {e!r}')
    def deal(s, p):
        """On a star: every bot has a list of its own, several searches get bots at the same time."""
        now = time.time(); go = p['go']; s.watch = p['watch'] | p['lent']; at = {n: where(n) for n in C}
        if s.watch and not s.thread: s.thread = threading.Thread(target=s.spare, daemon=True); s.thread.start()
        out = []
        for n in C:
            w = LISTS.get(go.get(n)); astray = go and 'matchmaking' in at[n] and (n not in go or w and theirs(n) not in ('', w)); s.lost.setdefault(n, now) if astray else s.lost.pop(n, None)
            if astray and now - s.lost[n] >= (0 if n in go else 4) and now - s.sent.get(n, 0) > 10: out.append(n)      # nobody wants it: a look later, the next search may be a moment away
        if out: say(f'{out} leave the search'); s.sent.update(dict.fromkeys(out, now)); leave(out); at.update({n: where(n) for n in out})
        for n in C: s.idle[n] = s.idle.get(n, time.time()) if at[n].startswith('setup:orbit since') else time.time()      # not while orbit still loads: "not in orbit" was the answer
        mend(at, s.still, s.slow); strand(at, s.seen, BOTS or C); by = {}
        for n in C:
            if n in go and at[n].startswith('setup:orbit since') and time.time() - s.idle[n] > (.3 if n in p['lent'] else 8 if QUICK[0] else 25): by.setdefault(LISTS.get(go[n]) or LIST[0], []).append(n)      # a private match: any list will do
        if by:
            say(f'search: {by}'); l = [threading.Thread(target=lead, args=(v, k), daemon=True) for k, v in by.items()]; [x.start() for x in l]; [x.join(40) for x in l]; time.sleep(2 if QUICK[0] else 9)
            for n in sum(by.values(), []): s.idle[n] = 0 if where(n).startswith('setup:orbit since') else time.time()
        return True
    def turn(s):
        """One look, about every second and a half. False: the server that is asked does not answer."""
        p = posts()
        if p is not None: x = sought(); LIST[0] = x or LIST[0]; RAW[0] = next((f'{v:x}' for v in p['go'].values() if v in BIG), RAW[0]); return s.deal(p)
        s.watch = set(); l = lineup()
        if l is None: return False
        if l != s.new: s.new, s.since = l, time.time()
        if s.now is None: s.now = l
        idle = s.idle; at = {n: where(n) for n in C}
        other = sought(); wrong = [n for n in C if other and 'matchmaking' in at[n] and theirs(n) not in ('', other)]; moved = other and (other != LIST[0] or wrong)
        changed = LEAD and s.new != s.now or moved and other != LIST[0]      # everybody goes; otherwise only those in the wrong place
        if moved: say((f'the person searches {other}, not {LIST[0]}' if other != LIST[0] else f'the person searches {other}') + (f'; {wrong} search something else' if wrong else '')); LIST[0] = other
        if moved or s.new != s.now and time.time() - s.since > 2.5:             # not while somebody still goes through the choices
            if s.new != s.now: s.now = s.new; say(f"the modifier is now '{s.now[0]}': {s.now[1]} take part")
            if LEAD or moved:
                out = [n for n in C if 'matchmaking' in at[n] and (n in wrong or changed)]; leave(out); stop = time.time() + 25
                while time.time() < stop and any('setup:orbit' not in where(n) for n in out): time.sleep(1)
                say(f"left the old search: { {n: where(n)[:18] for n in out} }"); idle.update({n: 0 for n in out}); time.sleep(1.5 if QUICK[0] else 6); at = {n: where(n) for n in C}      # pressed one second after orbit began, the director does not open
        over = [n for n in C if n in ALL[0] and n not in s.now[1] and 'matchmaking' in at[n] and time.time() - s.sent.get(n, 0) > 10] if s.new == s.now else []      # who was replaced, or was never picked (a game searches on by itself after a match): in the person's group they would stand on the wrong side
        if over: say(f'{over} take no part and leave the search'); s.sent.update(dict.fromkeys(over, time.time())); leave(over); at.update({n: where(n) for n in over})
        for n in C: idle[n] = idle.get(n, time.time()) if 'setup:orbit' in at[n] else time.time()
        mend(at, s.still, s.slow); strand(at, s.seen, BOTS or C)
        go = [n for n in s.now[1] if n in C and time.time() - idle[n] > (8 if QUICK[0] else 25)] if not (WAITS and idles()) else []      # after a match the game searches on by itself one to three seconds later
        if go: say(f'{go} search'); lead(go); time.sleep(2 if QUICK[0] else 9); [idle.__setitem__(n, time.time()) for n in go]; at = {n: where(n) for n in go}; say(str({n: x[:24] for n, x in at.items()})); idle.update({n: 0 for n in go if 'setup:orbit' in at[n]})      # nine seconds: the countdown before a search still counts as orbit
        return True
def main():
    one = socket.socket()
    try: one.bind(('127.0.0.1', 8200 + C[0]))        # two of these would press buttons over each other
    except OSError: sys.exit('already running for these')
    seen = time.time(); end = seen + float(a.get('SECS', 7200)); g = Group()
    while time.time() < end:
        time.sleep(1.5)
        if g.turn(): seen = time.time()
        elif time.time() - seen > 120: return say('the test players are gone')
if __name__ == '__main__': main()
