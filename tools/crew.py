# SPDX-License-Identifier: GPL-2.0-or-later
"""The test players of whoever hosts, started and ended from inside a running game: whole copies of the game without a picture, their servers, and one program that plays them all (player.py). Needs nothing but this Python and Windows.
    c = Crew(root, person, log); c.want(3): three of them (0 to 11); again with another number at any time; c.there(): how many are ready; c.words: a sentence for the person, or ''; c.stop()
want() returns at once. want(0) and stop() end everything within two seconds, whatever it was doing: it all hangs in one Windows job, which also ends when the program that holds the Crew does.
The work is done by a second program, `crew.py serve`: it is started again when it breaks, and hundreds of small waits in it hold nobody up. Of what tools/friend.sh does, bots.py (new people after every match, who is lost), regroup.py (into the list the
person searches in, together again, out of what one gets stuck in) and roster.py (who they are) do their work here too.
Try it beside a running game, from a terminal: crew.py PERSON=1 BOTS=3 [SECS=900]; then `want 5`, `state` or `stop` and Enter."""
import ctypes, json, os, queue, re, subprocess, sys, threading, time, urllib.request; from ctypes import wintypes as w; from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parent.parent / 'server')); import patient, numbering
FIRST, MORE = numbering.BOTS[:5], numbering.BOTS[5:numbering.EACH]; MOST = len(FIRST) + len(MORE)      # with one person twelve, a full match of six against six. D1_MORE (tests): five wanted, and six more by themselves for such a list, as in bots.py
EACH, FREE = 1.1, 3.0                                           # GB counted for a copy (measured 28 Dec 2026 with three in a Clash match: asks for 0.83 to 0.98, in memory 0.9 while loading, 0.13 to 0.25 while playing), and GB that must stay free for the person's game and the PC
TOOLS = 'crew bots regroup roster people faces together player squad paths memory ground known netpack words team mood wits medic afoot lessons threat bar brain hands wheel'.split()      # the programs this needs, and what of server/data beside the server's own: for the packing of a release, and tools/crewtest.py plays with these alone
DATA = ('ground.bin', 'zones', 'places.json', 'names.json', 'roster.json', 'faces.json', 'rift.json', 'control.json')
HIDDEN, LOW = 0x08000000, 0x4000                                # no console window; below normal priority: the person's own game comes first
KEEP = ('D1_NET', 'D1_HOSTNET', 'D1_MAP', 'D1_MATCH', 'D1_MORE', 'D1_PARTY', 'D1_PARTY_FILE', 'D1_CORES', 'D1_PEOPLE', 'D1_LIVE_BASE', 'D1_WITS', 'D1_LEARNT', 'D1_HANDS', 'D1_HAND', 'D1_START', 'D1_CONTROL', 'D1_PEEK', 'D1_READY_FINGER', 'D1_NOTICE', 'D1_KEEP_GUN', 'D1_LATE_NADE', 'D1_ARRIVE', 'D1_STAND', 'D1_FIT', 'D1_DODGE', 'D1_SCOPE', 'D1_REACT', 'D1_OUTRANGED', 'D1_FAR_HOLD', 'D1_TWO_SHOTS', 'D1_COVERED_WAY', 'D1_SHOOT', 'D1_HOLD_DOOR', 'D1_OTHER_EDGE', 'D1_LANE_SENSE', 'D1_SENSE', 'D1_SAFE_HELP', 'D1_SEEN_NAME', 'D1_BEST_AIM', 'D1_TEAMPLAY', 'D1_CHAT', 'D1_ROAM', 'D1_GROUP', 'D1_CHEAP', 'D1_SCENE', 'D1_AWAIT', 'D1_WAITS')      # the last four: the savings of copies without a picture, to be turned off on somebody's PC without a new version. Everything else D1_.. is the person's own: codes, presses, folders
NT = os.name == 'nt' and not os.environ.get('D1_MAC_TEST'); K = ctypes.WinDLL('kernel32', use_last_error=True) if NT else None      # elsewhere mac/crew_mac.py puts in what is taken from Windows (at the end of this file)
for f, r, a in (('CreateJobObjectW', w.HANDLE, [ctypes.c_void_p, w.LPCWSTR]), ('SetInformationJobObject', w.BOOL, [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD]), ('QueryInformationJobObject', w.BOOL, [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD, ctypes.c_void_p]),
                ('AssignProcessToJobObject', w.BOOL, [w.HANDLE, w.HANDLE]), ('TerminateJobObject', w.BOOL, [w.HANDLE, w.UINT]), ('CloseHandle', w.BOOL, [w.HANDLE]), ('OpenProcess', w.HANDLE, [w.DWORD, w.BOOL, w.DWORD]), ('WaitForSingleObject', w.DWORD, [w.HANDLE, w.DWORD]), ('K32GetProcessMemoryInfo', w.BOOL, [w.HANDLE, ctypes.c_void_p, w.DWORD])) if NT else (): getattr(K, f).restype = r; getattr(K, f).argtypes = a
ISO, OWN = ('-I',), {}                                          # how our own programs are started: with nothing of the surroundings; and what the second program is started with besides
def way(exe, env, n): return [str(exe)], env                    # how the game of copy n is started
def leave(): os._exit(0)                                        # whoever started the second program is gone; the job ends the rest
class Job:
    """Processes that end together: when told, and when the last handle to this is gone, however the program that has it ended."""
    def __init__(s):
        s.h = K.CreateJobObjectW(None, None); i = ctypes.create_string_buffer(144); ctypes.c_uint32.from_buffer(i, 16).value = 0x2000
        if not s.h or not K.SetInformationJobObject(s.h, 9, i, 144): raise ctypes.WinError(ctypes.get_last_error())
    def add(s, p):
        if not K.AssignProcessToJobObject(s.h, int(p._handle)): raise ctypes.WinError(ctypes.get_last_error())
    def all(s): b = (ctypes.c_size_t * 257)(); K.QueryInformationJobObject(s.h, 3, b, ctypes.sizeof(b), None); return list(b[1:1 + (b[0] >> 32)])      # the numbers of the processes in it
    def end(s, wait=1.8):
        """True: nobody is left."""
        if not s.h: return True
        l = [h for p in s.all() if (h := K.OpenProcess(0x100000, False, p))]; K.TerminateJobObject(s.h, 1); stop = time.monotonic() + wait      # Windows counts them as gone before they have let go of files and ports: wait for each
        left = sum(bool(K.WaitForSingleObject(h, max(0, int((stop - time.monotonic()) * 1000)))) for h in l); [K.CloseHandle(h) for h in l]; K.CloseHandle(s.h); s.h = None; return not left
class Crew:
    GAME = None      # tests: a Python file that stands in for the game
    numbers = ()      # deal()
    def __init__(s, root, person, log=None):
        s.root, s.person, s.log = Path(root).resolve(), int(person), log or (lambda t: None); s.wish = 0; s.state = {}; s.lock = threading.RLock(); s.p = s.job = None; s.tries = 0; s.next = 0; s.beside = Beside(s.root, s.person, s.log); s.limit = None; s.look = 0; s.can = 0; s.weighed = -1e9
        threading.Thread(target=s._keep, daemon=True).start()
    def deal(s, l):
        """Only these numbers are ours: on a star somebody else brings the rest. (): all of them."""
        with s.lock:
            s.numbers = tuple(int(n) for n in l if int(n) in numbering.BOTS); s.weighed = -1e9
            if s.wish and s.p and s.p.poll() is None: s._tell()
    def want(s, n):
        """So many from now on. How good each one is comes from the name (squad.py skill())."""
        n = max(0, min(MOST, int(n)))
        with s.lock:
            s.wish = n
            if not n: s._end()
            elif s.p and s.p.poll() is None: s._tell()
            else: s.next = 0; s._start()
    @property
    def most(s):
        """So many can run here beside the person's own game, as far as is known: what a party may be promised, and by what it chooses the PC that brings them. What the memory and the processor carry, and what Beside has learned. While they run: how many of them are here or on the way.
        Until 29 Dec 2026 only what Beside had learned: the number came from a setting, and a PC could promise more than it has room for."""
        now = time.monotonic()
        k = len(s.numbers) or MOST; l = [n for n in s.expect() if not s.numbers or n in s.numbers]
        if s.p and s.wish >= MOST and l and (len(l) < k or k == MOST or len(l) > s.can): s.can = len(l); s.weighed = now      # all that were dealt to us are here: there may be room for more, so it is weighed anew. More than was thought: it is known at once (until 31 Dec 2026 one said 1 for a minute while three were there, because the first had been named first)
        elif now - s.weighed > 60: s.can = min(cores(), len(s.copies()) + room(memory(), 0.0, len(s.copies()))); s.weighed = now      # not at every look: other programs take and give memory all the time
        return max(0, min(MOST, s.beside.limit()[0], s.can))
    def there(s): return len(s.copies())
    def copies(s):
        """The numbers of those who are in orbit or further."""
        return list(s.state.get('there', ()))
    def expect(s):
        """The numbers of those who are here or on the way: what a match may wait for."""
        return list(s.state.get('expect', ()))
    @property
    def words(s): return s.state.get('words', '')
    def names(s):
        """{number: name} of those who are there."""
        return {int(k): v for k, v in s.state.get('names', {}).items()}
    def stop(s):
        """None any more, as want(0). Whoever hosts again just wants some again."""
        s.want(0)
    def _tell(s):
        try: s.limit = s.beside.limit(time.monotonic() - s.began); s.p.stdin.write('most %d %d %s\n' % s.limit + f'who {",".join(map(str, s.numbers)) or "-"}\n' + 'want %d\n' % s.wish); s.p.stdin.flush()
        except (OSError, ValueError): pass      # it has just ended: _keep sees to it
    def _start(s):
        try:
            s.job = Job(); s.p = subprocess.Popen([sys.executable, *ISO, str(Path(__file__).resolve()), 'serve', str(s.root), str(s.person), *([str(s.GAME)] if s.GAME else [])], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace', cwd=s.root, creationflags=HIDDEN, **OWN)
            s.job.add(s.p); s.began = time.monotonic(); threading.Thread(target=s._read, args=(s.p,), daemon=True).start(); s._tell()      # it starts nobody before it has read this line, so everything it starts is in the job
        except OSError as e: s.log(f'the test players cannot be started: {e}'); s.state = {'words': 'The test players could not be started: ' + (e.strerror or 'Windows refused') + '.'}; s._kill()
    def _kill(s):
        if s.p and s.p.poll() is None and not (s.job and s.job.h and s.job.all()): s.p.kill()      # not in the job yet
        if s.job and not s.job.end(): s.log('some of the test players did not end at once')
        s.p = s.job = None
    def _end(s): was = s.p; s._kill(); s.state = {}; s.tries = 0; was and (sweep(s.root), s.log('the test players have ended'))
    def _read(s, p):
        for l in p.stdout:
            if l.startswith('STATE '):
                try: x = json.loads(l[6:])
                except ValueError: continue
                with s.lock:
                    if p is s.p: s.state = x
            elif l.strip(): s.log(l.rstrip())
    def _keep(s):
        while True:
            time.sleep(.5)
            if time.monotonic() >= s.look:      # also without bots: that is when one learns how the person's game runs by itself
                s.look = time.monotonic() + 2
                try: s.beside.turn(len({*s.expect(), *s.copies()}))      # also those who only play their match to the end
                except Exception as e: s.log(f'the pace of the game was not read: {e!r}')
            with s.lock:
                if not s.wish: continue
                if s.p and s.p.poll() is None and s.beside.limit(time.monotonic() - s.began) != s.limit: s._tell()
                if s.p:
                    if s.p.poll() is None: continue
                    s.tries = 1 if time.monotonic() - s.began > 120 else s.tries + 1; s.log(f'the program for the test players has ended ({s.p.returncode}), again in {min(60, 2 ** s.tries)} s'); s._kill(); sweep(s.root); s.state = {}
                    s.next = time.monotonic() + min(60, 2 ** s.tries); continue
                if s.next is not None and time.monotonic() >= s.next: s.next = time.monotonic() + 30; s._start()
def sweep(root):
    """What a killed crew leaves lying about."""
    for f in (*(root / 'logs').glob('.nowfar*'), *(root / 'logs' / 'crew').glob('far*.server.log'), *(root / 'logs' / f'.now{n}' for n in numbering.BOTS), root / 'logs' / 'seq' / 'more.off', *(root / f'user{n}' / x for n in numbering.BOTS for x in ('closet.txt', 'lineup.now'))):
        try: f.unlink()
        except OSError: pass

# ---- how many this PC can take
def used(p):
    """GB a process has taken for itself."""
    b = ctypes.create_string_buffer(80); ctypes.c_uint32.from_buffer(b).value = 80; return ctypes.c_uint64.from_buffer(b, 72).value / 2**30 if K.K32GetProcessMemoryInfo(int(p._handle), b, 80) else 0
def memory():
    """GB that can still be had, whichever ends first: the memory itself or what Windows lends with its swap file."""
    b = (ctypes.c_uint64 * 8)(); b[0] = 64; K.GlobalMemoryStatusEx(b); return min(b[2], b[4]) / 2**30
TEAM, LEAST = 3, 1.5      # the first three are a whole team of opponents in Trials: for them less has to stay free. With 3 GB for everybody two people met only two bots (the user, 31 Dec 2026: 4.4 GB free, 1.7 of it kept for the two that loaded)
def room(free, owed=0.0, have=TEAM):
    """How many more fit beside the ones that run (have)."""
    n = max(0, int((free - FREE - owed) / EACH)); return max(n, min(TEAM - have, int((free - min(FREE, LEAST) - owed) / EACH))) if have < TEAM else n
ONCE = 99      # how many may load at the same time; mac/crew_mac.py sets 2: more, and their sign-in takes too long and is given up
def real():
    """The processor's real cores, not the two halves Windows shows of each."""
    try: n = w.DWORD(0); f = K.GetLogicalProcessorInformationEx; f(0, None, ctypes.byref(n)); b = ctypes.create_string_buffer(n.value); ok = f(0, b, ctypes.byref(n))
    except (AttributeError, OSError): return 0
    i = k = 0
    while ok and i + 8 <= n.value and (z := int.from_bytes(b.raw[i + 4:i + 8], 'little')): i += z; k += 1
    return k
def cores(n=None, r=None):
    """How many the processor carries. The person's game keeps about five real cores busy, a bot 0.3 to 0.9 of one, its server and head a little (README); the second half of a core is worth about a third of the first. A guess for every PC but the first PC. Until 28 Dec 2026 the halves counted as whole ones: a laptop with 8 real cores was given up to eleven. Until 31 Dec 2026 a bot counted as a whole core: a friend's PC with 8 cores and 48 GB free was given five. Measured then, in a match, with its server: 0.1 of a core on the first PC (11 copies), 0.24 on a laptop of 2016; .45 leaves room for loading and the heads."""
    if n is None and os.environ.get('D1_BOTS_MOST', '').isdigit(): return int(os.environ['D1_BOTS_MOST'])
    n = n or os.cpu_count() or 4; r = r or real() or max(1, n // 2); return max(5 if r >= 6 and n > r else 1, min(MOST, int((r - 5 + .3 * (n - r)) / .45)))      # six real cores with a second half each carried five before, a very common PC for games: they keep them, and Beside looks after it
def shared(r=None):
    """How many beside a game that is drawn by the processor's own graphics: both live on one allowance of power, heat and memory. the second PC (8 real cores, Radeon 860M) had five on 28 Dec 2026: unplayable, and fine at once without. That it carries one is a guess; Beside looks."""
    r = r or real() or (os.cpu_count() or 4) // 2; return 0 if r < 8 else 1 if r < 12 else 3
class Beside:
    """The person's own game comes first. Every fifteen seconds it writes into its log how many pictures it shows (shim/src/report.rs now()); here that is held against how it runs without bots on this PC. Clearly slower in most of a minute of play: fewer bots, after the match; half as fast: at once. One more again only after two good matches, and a number that was too many not within a day.
    limit(): (how many, 1: at once, why). What the person has wished stays in user/crew.txt. What was learned stands in user/carry.json; without the file everything is learned anew."""
    NOW = re.compile(rb'NOW ([\w:]+), (\d+) pictures a second, the worst second \d+, wanted (\d+)'); CARD, TYPE = re.compile(rb'RENDERER on ([^\r\n]+)'), re.compile(rb'RENDERER could use ([^\r\n]+), (\w+)')
    SLOW, BAD, GOOD, FIRST, DAY = .8, .5, .93, 3, 86400      # parts of the usual; so many windows at the start of a match do not count: programs for the chip are still being made (the second PC, 28 Dec 2026, no bots: 21 to 22 of 30)
    def __init__(s, root, person, log=lambda t: None):
        s.now, s.log = root / 'logs' / f'.now{person}', log; s.file = root / os.environ.get('D1_USERDIR', 'user') / 'carry.json'; s.shut = False; s.path = None; s.at = 0; s.own = None if NT else False; s.types = {}; s.seen = 0; s.l = []; s.all = []; s.here = 0; s.cut = s.hard = False; s.said, s.sure = '', False
        try: d = json.loads(patient.calm(s.file.read_text, encoding='utf-8')); s.usual = {int(k): [int(x) for x in v][-40:] for k, v in d['usual'].items()}; s.most = None if d['most'] is None else max(0, int(d['most'])); s.failed = {int(k): float(v) for k, v in d['failed'].items()}; s.good = int(d['good'])
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as e: s.usual, s.most, s.failed, s.good = {}, None, {}, 0; s.shut |= isinstance(e, PermissionError)      # there, but refused: it is not written over this time
        s.last = s.drew(); s.cards = None
        if NT: s.own = s.last['inside'] if s.last else None; threading.Thread(target=s.ask, daemon=True).start()
    def drew(s):
        """Which card drew the game the last time, {name, driver, inside: is it a part of the processor}, or None. A PC promised eleven until its game had said that the processor draws it, and then brought one (the second PC, 31 Dec 2026)."""
        try: d = json.loads(patient.calm(s.file.read_text, encoding='utf-8'))['card']; return dict(name=str(d['name']), driver=str(d['driver']), inside=d['inside'] is True)
        except PermissionError: s.shut = True; return None
        except (OSError, ValueError, KeyError, TypeError): return None
    def ask(s):
        """Which cards are there now (tools/ready.py asks as the game does)? Another one than the last time: what was remembered does not count. Nothing remembered: only if all there are belong to the processor it is known already. In any other case, and in doubt, nothing is known until the game says it."""
        try: import ready; c = ready.cards(); l = c['cards'] if c and not c['error'] else []; p = ready.picked(l, os.environ.get('D1_GPU') or '')
        except Exception as e: s.log(f'the graphics cards were not told: {type(e).__name__}'); return
        s.cards = l
        if s.said and (s.sure or not l or any(x['name'].lower() == s.said.lower() for x in l)): return s.remember()      # the game was quicker, and it knows best what draws it, whatever Windows lists. Only a log of the last time may speak of a card that is gone: then it counts for nothing
        s.said = ''
        if s.last and l and p and (p['name'], p['driver']) != (s.last['name'], s.last['driver']): s.log('another graphics card or driver than the last time'); s.last = s.own = None
        if s.last is None and l and all(x.get('inside') for x in l): s.own = True
    def save(s):
        if s.shut: return
        try: t = s.file.with_name('carry.new'); t.write_text(json.dumps(dict(usual=s.usual, most=s.most, failed=s.failed, good=s.good, card=s.last)), encoding='utf-8'); patient.put(t, s.file)
        except OSError: pass
    def fixed(s): return shared() if s.own and not os.environ.get('D1_BOTS_MOST') else 99
    def limit(s, age=99):
        """age: seconds since the crew began. The game says within two seconds what draws it; until then one bot."""
        if s.own is None and age < 8: return 1, 0, 'wait'
        f = s.fixed(); return (s.most, int(s.hard), 'slow') if s.most is not None and s.most < f else (f, 0, 'shared')
    def card(s, t, now=True):
        """now: the game that runs says it, not one of some time ago."""
        s.types.update((a.strip().lower(), b) for a, b in s.TYPE.findall(t))
        for n in s.CARD.findall(t)[-1:]:
            s.own = s.types.get(n.strip().lower()) == b'INTEGRATED_GPU'; s.said, s.sure = n.strip().decode('utf-8', 'replace'), now; s.remember()
    def remember(s):
        w = next((dict(name=x['name'], driver=x['driver'], inside=s.own) for x in s.cards or () if s.said and x['name'].lower() == s.said.lower()), None)
        if w and w != s.last: s.last = w; s.save()
    def turn(s, here):
        """Now and then; here: how many bots run on this PC."""
        try: p = s.now.parent.parent / s.now.read_text(encoding='utf-8').strip(); at = p.stat(); size = at.st_size
        except (OSError, ValueError): return
        with open(p, 'rb') as h:
            if p != s.path or size < s.at: s.over(); s.path = p; s.card(h.read(1 << 18), time.time() - at.st_mtime < 30); s.at = size      # the first look at it: what stands there already may be from the last time
            h.seek(s.at); t = h.read(1 << 22); t = t[:t.rfind(b'\n') + 1]; s.at += len(t)
        if here != s.here: s.here = here; s.l = []      # who loads costs more, and the windows before were with another number
        s.card(t); [s.window(m[1], int(m[2]), int(m[3])) for m in s.NOW.finditer(t)]
    def window(s, state, shown, wanted):
        """Fifteen seconds of the person's game."""
        if state != b'activity:in_world': return s.over()
        s.seen += 1
        if s.seen <= s.FIRST or not wanted: return
        if not s.here: u = s.usual.setdefault(wanted, []); u.append(shown); del u[:-40]
        u = sorted(s.usual.get(wanted, ())); x = shown / max(1, min(wanted, 30, u[len(u) // 2] if len(u) >= 8 else 30)); s.l.append(x); s.all.append(x); n = s.here      # not known yet how it runs alone: 30 is what the console had
        if not n: return
        if len(s.l) >= 4 and max(s.l[-4:]) < s.BAD: s.fewer(n, True)
        elif not s.cut and len(s.l) >= 5 and sum(v < s.SLOW for v in s.l[-5:]) >= 4: s.fewer(n, False)
    def fewer(s, n, hard):
        l = sorted(s.l[-5:]); m = l[len(l) // 2]; s.failed[n] = time.time(); s.most = min(99 if s.most is None else s.most, n // 2 if m < .65 else n - 1); s.cut, s.hard, s.good, s.l = True, hard, 0, []; s.save(); s.log(f'with {n} bots the game runs at {m:.0%} of its usual pace: {s.most} from now on' + ('' if hard else ', after this match'))
    def over(s):
        """The match is over, or there was none."""
        l = sorted(s.all)
        if len(l) >= 8 and not s.cut and s.most is not None and s.here == s.most:
            s.good = s.good + 1 if l[len(l) // 2] >= s.GOOD else 0
            if s.good >= 2 and time.time() - s.failed.get(s.most + 1, 0) > s.DAY: s.most, s.good = s.most + 1, 0; s.most = None if s.most >= min(MOST, s.fixed()) else s.most; s.log('the game keeps its pace: one bot more may come')
        l and s.save(); s.seen = 0; s.l, s.all, s.cut, s.hard = [], [], False, False
def missing(free):
    """GB more that have to be free before the first bot comes, up to the next half: room() is 1 from LEAST + EACH on."""
    return max(1, -int(-2 * (min(FREE, LEAST) + EACH - free) // 1)) / 2
TOLD = [None]
def steady(free):
    """The free memory as it is told: another figure only after a change of 0.6 GB. It goes up and down by 0.1 all the time, and the notice said 8 and 7.5 GB in turns, every few seconds (30 Dec 2026)."""
    if TOLD[0] is None or abs(free - TOLD[0]) >= .6: TOLD[0] = free
    return TOLD[0]
def tight(n, k, why, free=None):
    """The sentence for the person when only k of n can be there. free: GB that can be had now; with none there it says how much is missing (shim/src/wait.rs reads it out of this)."""
    if k >= n: return ''
    if why in ('shared', 'slow'): return (f"This PC can carry {'1 bot' if k == 1 else f'{k} bots'} beside the game: " if k else 'This PC cannot carry bots beside the game: ') + ('its graphics are a part of the processor, and ' + ('more' if k else 'they') + ' would slow your own game down.' if why == 'shared' else 'with ' + ('more of ' if k else '') + 'them your own game became slow.') + ' With a friend whose PC brings the bots there can be more.'
    return ('There is no room for bots on this PC right now: ' if not k else f"There is room for only {'one bot' if k == 1 else f'{k} bots'} on this PC right now: ") + ('each one is a whole game and needs about 1 GB of memory, and some has to stay free for your own game. Closing other programs helps.' + (f' Missing for the first: {missing(free):g} GB.' if free is not None and not k else '') if why == 'memory' else 'the processor has to have enough left for your own game.')

# ---- the program behind it
def presses():
    """What a copy presses by itself, frames after each state: through the title, a character, and the cards that open in the orbit (tools/play.sh TEST=1)."""
    O = 'setup:orbit'; return ','.join(['A@bootflow:start/60', 'LX+@character:signin/70+14', 'LY+@character:signin/72+3', *(f'A@character:signin/{i}' for i in range(95, 501, 14)), *(f'A@{O}/{i}' for i in range(40, 105, 16)), f'B@{O}/124', f'B@{O}/144', *(f'B@cleanup/{i}' for i in range(300, 9001, 300))])      # cleanup: only an error still stands there after ten seconds, and it waits for B
class Copy:
    """One test player: its folders, its server, its game."""
    def __init__(s, n): s.n = n; s.game = s.server = None; s.refused = 0; s.began = 0; s.fails = 0; s.next = 0; s.ready = False; s.at = 0; s.tail = b''; s.log = None
    def on(s): return bool(s.game and s.game.poll() is None and s.server.poll() is None)
    def end(s):
        for p in (s.game, s.server):
            if p and p.poll() is None: p.kill()
        for p in (s.game, s.server):
            try: p and p.wait(3)
            except subprocess.TimeoutExpired: pass
        s.game = s.server = None; s.ready = False
    def look(s):
        """Ready: signed in and in orbit, where it can be asked to search."""
        if s.ready or not s.game: return s.ready
        try:
            with open(s.log, 'rb') as h: h.seek(s.at); t = h.read()
        except OSError: return False
        s.at += len(t); s.tail += t; e = s.tail.rfind(b"for reason 'error."); s.refused = 0 if s.tail.rfind(b"Entering state 'bootflow:start'") > e else s.refused or (time.time() if e >= 0 else 0); s.orbit = s.orbit or b"Entering state 'setup:orbit'" in s.tail; s.signed = s.signed or b'indeterminate --> ready' in s.tail; s.tail = s.tail[-200:]; s.ready = s.orbit and s.signed; return s.ready
class Far:
    """A match that is held on another guest's PC: a party on a computer without a game, and whoever has the bots does not play along. The heads read in the holder's server log how the match goes; that server tells it (server/near.py tale()), and here it becomes a log as if it stood on this PC.
    One file for each match, and only while it runs: heads that are made anew take the last match they read of for theirs."""
    LINE = re.compile(r"MATCH: x world \w+|GAME: [\w ,:'-]{1,120}")
    def __init__(s, root, person): s.root, s.person = root, person; s.at, s.file, s.next, s.heard = {}, {}, {}, {}; s.n = 0; s.party = Path(os.environ.get('D1_PARTY_FILE') or root / os.environ.get('D1_USERDIR', 'user') / 'party.txt'); [f.unlink(missing_ok=True) for d, p in ((root / 'logs', '.nowfar*'), (root / 'logs' / 'crew', 'far*.server.log')) for f in d.glob(p)]
    def people(s):
        """The others who may hold one: only when the bots are here for a party of somebody else's."""
        try: l = [x.split('\t') for x in s.party.read_text(encoding='utf-8').splitlines()]
        except OSError: return []
        return [int(x[1]) for x in l if x[0] == 'player' and len(x) > 4 and x[4] == 'friend' and x[1].isdigit()] if ['carrier', str(s.person)] in l else []
    def turn(s, now=None):
        now = now or time.time(); l = s.people(); [s.over(n) for n in list(s.file) if n not in l or now - s.heard[n] > 900]; [s.at.pop(n) for n in list(s.at) if n not in l]
        for n in l:
            if now >= s.next.get(n, 0): s.next[n] = now + (.4 if n in s.file else 2); s.ask(n, now)
    def ask(s, n, now):
        try:
            with urllib.request.urlopen(f"http://127.0.{os.environ.get('D1_NET', '0')}.{n}:8090/local/tale?{s.at.get(n, '')}", timeout=2) as r: t = r.read(1 << 19).decode('utf-8', 'replace').split('\n')
            at = int(t[0])
        except (OSError, ValueError): return
        new = n not in s.at; s.at[n] = at; t = [x for x in t[1:] if s.LINE.fullmatch(x)]
        if new: t = t[max((i for i, x in enumerate(t) if x[0] == 'M'), default=len(t)):]; t = [] if any(x.startswith(('GAME: phase 7', 'GAME: phase 8')) for x in t) else t      # what is over is of no use
        for x in t:
            if x[0] == 'M': s.over(n); s.n += 1; s.file[n] = s.root / 'logs' / 'crew' / f'far{n}-{s.n}.server.log'
            if n not in s.file: continue
            s.heard[n] = now
            with open(s.file[n], 'a', encoding='utf-8', newline='\n') as h: h.write(x + '\n')
        if n in s.file and t: (s.root / 'logs' / f'.nowfar{n}').write_text(f'logs/crew/{s.file[n].name[:-11]}.log')      # after its first lines: those are what was before for whoever reads it now
        if any(x.startswith('GAME: phase 8') for x in t) and t[-1][0] != 'M': s.over(n)
    def over(s, n): s.file.pop(n, None); (s.root / 'logs' / f'.nowfar{n}').unlink(missing_ok=True)
class Serve:
    held = [], 0.0      # who waits for room, and when the log was told
    who = ()      # the numbers that are ours, (): all
    STEP = 1.3      # seconds between two starts
    def fights(s, now):
        """Is the person in a match with somebody to play against? Then one copy loads after another: their pictures count more than the seconds. Once the enemies are gone or the match has its results, the bots are what they wait for (31 Dec 2026). A match on somebody else's PC, and one without sides, counts as a fight to its end."""
        if now - s.__dict__.get('asked_at', 0) > 3:
            s.asked_at = now
            def one(q):
                with urllib.request.urlopen(f"http://127.0.{os.environ.get('D1_NET', '0')}.{s.person}:8090/local/{q}", timeout=2) as r: return json.loads(r.read(9999))
            try: s.fight = str(one('now').get('doing', '')).startswith('match') and (not (t := one('teams')) or len(set(t.values())) > 1 and bool(one('seats')))      # "match LIST"; server/chat.py here(), seats()
            except (OSError, ValueError, AttributeError): s.fight = False
        return s.__dict__.get('fight', False)
    def __init__(s, root, person, game=None):
        s.root, s.person, s.standin = root, person, game; s.n = 0; s.copies = {}; s.head = None; s.playing = (); s.changed = 0; s.last = 0; s.said = None; s.words = ''; s.off = 0; s.big = s.small = 0; s.tried = -1e9; s.seated = set(); s.orders = queue.Queue(); s.live = []; s.lock = threading.Lock(); s.spare = 0; s.due = []; s.limit = 99, False, ''
        sys.argv = ['bots.py']; sys.path.insert(0, str(root / 'tools')); os.chdir(root); import bots, regroup, roster, together
        s.b, s.g, s.r, s.t = bots, regroup, roster, together; bots.CREW = ''; s.cycle = bots.Cycle(); import bar; s.bar = bar.Seats(roster, s.open, bots.PEOPLE, s.say); s.cycle.other = s.bar.another; s.watch = bots.Watch(); s.heads = bots.Heads()
        regroup.C = []; regroup.ASK = person; regroup.BOTS = numbering.BOTS; regroup.LEAD = False; regroup.MENUS = False; regroup.WAITS = True; regroup.QUICK[0] = True; regroup.a.clear(); roster.TELL = lambda n, l: regroup.live(n, l); s.group = regroup.Group()
        (root / 'logs' / 'crew').mkdir(parents=True, exist_ok=True); (root / 'logs' / 'seq').mkdir(exist_ok=True)
    say = staticmethod(lambda t: print(time.strftime('%H:%M:%S'), t, flush=True))
    # -- one copy
    def folder(s, n):
        """run<n> as run: the same files under a second name where the drive can do that, which costs nothing, else copies. A folder that was there before stays one of copies: tools/build.py writes into those, and would write through the second name."""
        a, b = s.root / 'run', s.root / f'run{n}'; new = not b.exists() or (b / 'LINKED').exists(); b.mkdir(exist_ok=True); new and (b / 'LINKED').touch()
        if not (a / 'BUILD_OK').exists(): raise OSError('the folder run is not finished')
        for f in a.iterdir():
            if not f.is_file() or f.suffix == '.log': continue
            t = b / f.name; x = f.stat()
            if t.exists() and ((y := t.stat()).st_ino == x.st_ino or (y.st_size, y.st_mtime_ns) == (x.st_size, x.st_mtime_ns)): continue
            q = b / (f.name + '.new'); q.unlink(missing_ok=True)
            try:
                if not new: raise OSError
                os.link(f, q)
            except OSError: import shutil; shutil.copy2(f, q)
            os.replace(q, t)
    def account(s, n):
        """An account of its own, begun from the one everybody begins with; roster.py puts somebody in, the copy's server does the rest."""
        u = s.root / f'user{n}'; u.mkdir(exist_ok=True); [(u / d).mkdir(exist_ok=True) for d in 'DTUS']
        try: s.r.class_of(json.loads(patient.calm((u / 'account.json').read_text, encoding='utf-8'))); return
        except PermissionError: return      # refused is not missing: this bot keeps its account
        except (OSError, ValueError, KeyError, TypeError): pass
        d = json.loads((s.root / 'start' / 'account.json').read_text(encoding='utf-8')); s.r.put(d, f'user{n}', 'account.json')
    def environ(s, n=None):
        e = {k: v for k, v in os.environ.items() if not k.startswith('D1_') and k not in ('STAND_IN', 'LIST', 'MAP', 'PLAYERS', 'CREW', 'PIC', 'PICTURE', 'WAIT', 'KNOWN', 'MERGE', 'MEMORY', 'EARLY', 'BOT_MEMORY') or k in KEEP}; e['D1_PERSON'] = str(s.person); e.setdefault('D1_CRUCIBLE_ONLY', '1')      # test players play in the Crucible and nowhere else: nothing of what lies outside (server/switches.py)
        if n is None: e['D1_WITH'] = ','.join([*map(str, sorted({s.person, *numbering.BOTS})), *(f'far{k}' for k in numbering.PEOPLE if k != s.person)]); return e      # whose logs player.py reads; far..: Far
        u = s.root / f'user{n}'; e.update(D1_ME=str(n), D1_RUN=f'run{n}', D1_USERDIR=f'user{n}', D1_USER=str(u), D1_GAME=str(s.root / 'game' / 'mount'), D1_LIVE='1', D1_LIVE_PORT=str(s.g.LIVE + n), D1_NO_RENDER='1', D1_PICTURES=os.environ.get('D1_PICTURES', '30'), D1_CARGODROP='1', D1_SPIN='0', D1_SOUND='0', D1_QUIET='1', D1_REPORT='0', D1_CLOCK='0', D1_START_WAIT='5', D1_MIN_PLAYERS=str(max(2, s.n + 1)), D1_PRESS=presses(), D1_OWN=str(u / 'own.txt'),
                                                D1_WITH=','.join(map(str, (1, *sorted({s.person, *numbering.PEOPLE, *numbering.BOTS} - {1})))))      # 1 first: test players come to people and make no group of their own (server/activity.py, without D1_PARTY)
        try: e['D1_PLAYER'] = str(json.loads((u / 'player.json').read_text(encoding='utf-8')).get('name', ''))
        except (OSError, ValueError): pass
        e.update({k: os.environ[k] for k in ('D1_CLOCK', 'D1_AHEAD') if k in os.environ}); return e      # a clock asked for (tests) comes through. Until 29 Dec 2026 both were dropped here without a word, and a test of days to come had shown the page without any clock
    def start(s, c):
        n = c.n; c.began = time.time(); net = os.environ.get('D1_NET', '0')
        if s.t.taken(f'127.0.{net}.{n}'): raise OSError(f'the place of test player {n} is taken: is another copy of this program running?')
        s.folder(n); s.account(n)
        if n not in s.seated:
            if not s.seated: s.b.PEOPLE[1] += 1
            [s.say(f"copy {m}: {x['name']}, {x['sub']}, {x['who']}") for m, x in s.r.fill([n], *s.b.PEOPLE).items()]; s.seated.add(n)
        old = sorted((s.root / 'logs' / 'crew').glob(f'{n}-*.log'))
        for f in old[:-4]:      # two starts of each are kept, the game's log and the server's
            try: f.unlink()
            except OSError: pass
        c.log = s.root / 'logs' / 'crew' / time.strftime(f'{n}-%Y%m%d-%H%M%S.log'); c.at = 0; c.tail = b''; c.ready = c.orbit = c.signed = False; c.refused = 0; e = dict(s.environ(n), D1_LOG=str(c.log)); now = s.root / 'logs' / f'.now{n}'; now.write_text(f'logs/crew/{c.log.name}')
        k = dict(env=e, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); c.server = subprocess.Popen([sys.executable, *ISO, str(s.root / 'server' / 'd1server.py'), str(c.log)[:-4] + '.server.log'], cwd=s.root, creationflags=HIDDEN, **k); time.sleep(.4)
        a, k['env'] = ([sys.executable, *ISO, s.standin, str(n)], e) if s.standin else way(s.root / f'run{n}' / 'tiger_release_final.exe', e, n); c.game = subprocess.Popen(a, cwd=s.root / f'run{n}', creationflags=HIDDEN | LOW, **k); s.say(f'copy {n} started')
    def drop(s, c, why):
        s.say(f'copy {c.n}: {why}'); c.end(); s.copies.pop(c.n, None); s.seated.discard(c.n); s.watch.at.pop(c.n, None); s.watch.read.pop(c.n, None); s.cycle.at.pop(c.n, None); (s.root / 'logs' / f'.now{c.n}').unlink(missing_ok=True)
    def lost(s, c, why):
        """Its game or its server is gone, or it hangs: again, and more and more slowly when it ends at once every time."""
        c.fails = 1 if time.time() - c.began > 180 else c.fails + 1; c.end(); c.next = time.time() + (0 if c.fails == 1 else min(120, 5 * 2 ** c.fails)); s.cycle.at.pop(c.n, None); s.say(f'copy {c.n} {why}, again' + (f' in {c.next - time.time():.0f} s' if c.fails > 1 else ''))
    # -- the whole
    def open(s, n):
        """May somebody else sit at copy n now? In orbit or in the search, as for bots.Cycle."""
        c = s.copies.get(n); return bool(c and c.ready and c.on() and not s.busy(n) and 'in_world' not in (w := s.g.where(n)) and w.endswith(' since'))
    def busy(s, n): return bool(s.cycle.at.get(n, (0, 0, False))[2])      # in a match, or on the way out of one
    def target(s, now):
        """Which copies are wanted."""
        try: off = (s.root / os.environ.get('D1_USERDIR', 'user') / 'lineup.txt').read_text().strip() == 'off'
        except OSError: off = False
        s.off = (s.off or now) if off else 0
        if s.off and now - s.off > 180: return []      # the bots modifier says none: they sit in orbit for three minutes, in case the person thinks again, and then make room
        l = list((s.who or (*FIRST, *MORE))[:s.n])
        if os.environ.get('D1_MORE') and s.n == 5: l += s.six(now)
        return l
    def six(s, now):
        """Six more while the person searches a list for six against six, as bots.py's More: only all of them or none, and server/lineup.py is told when there is no room."""
        on = any(n in s.copies for n in MORE); big = s.g.RAW[0] in s.b.More.BIG; s.small = 0 if big else s.small or now; f = s.root / 'logs' / 'seq' / 'more.off'
        if on:
            if s.small and now - s.small > s.b.More.STAY: return []
            if now - s.big > s.b.More.PATIENT and not all(n in s.copies and s.copies[n].ready for n in MORE): f.write_text('they did not come'); s.say('the six more did not all come'); s.tried = now + 600; return []
            return list(MORE)
        if now - s.tried < 60: return []
        s.tried = now; ok = room(memory()) >= 6 and cores() >= 11; f.unlink(missing_ok=True) if ok else f.write_text('no room')
        if big and ok: s.big = now; return list(MORE)
        return []
    def step(s):
        now = time.time(); wish = s.target(now); most, hard, because = s.limit; want = wish[:most]
        for c in list(s.copies.values()):
            if c.n not in want and (not wish or hard or not s.busy(c.n)): s.drop(c, 'not wanted any more')      # fewer than before: whoever is in a match plays it to the end. None at all: at once
            elif c.game and not c.on(): s.lost(c, f'has ended ({c.game.poll()})' if c.game.poll() is not None else 'has lost its server')
            elif c.game and c.refused and not c.ready and now - c.refused > 12: s.lost(c, 'was turned away at the sign-in')      # it stays at that message for ever, and everybody waited for it (the M1, 28 Dec 2026)
        run = [c for c in s.copies.values() if c.game]; s.b.CREW = ' '.join(str(c.n) for c in run)
        for n in s.watch.look(time.monotonic()) if run else (): s.lost(s.copies[n], 'hangs')
        why = ''; new = [n for n in want if n not in s.copies]; dead = [c for c in s.copies.values() if not c.game and c.n in want and now >= c.next]; owed = sum(max(0, EACH - used(c.game)) for c in run if c.game and now - c.began < 90)      # those that are still loading take theirs in a moment
        most = max(cores(), len(want) if s.standin and not os.environ.get('D1_BOTS_MOST') else 0) + (6 if os.environ.get('D1_MORE') and any(n in MORE for n in want) else 0)
        full = sum(bool(c.game) for c in s.copies.values()); free = memory(); left = MOST if s.standin else room(free, owed, full); fit = min(left, max(0, most - full)); rest = [n for n in want if not (n in s.copies and s.copies[n].game)]; good = [n for n in rest if n not in s.copies or s.copies[n].fails < 3]
        due = sorted({*(n for n in want if n not in rest), *good[:fit]})      # who is here or will come. Told before they have loaded: a search waits for these and no others, and who asks for eight and can have two knows it at once
        if fit < len(good): why = 'memory' if left <= most - full else 'processor'
        if why and good[fit:] != s.held[0] and now - s.held[1] > 20: s.held = good[fit:], now; s.say(f"no room yet for {', '.join(map(str, good[fit:]))}: {why}, {free:.1f} GB free, {FREE:.0f} stay free, {owed:.1f} kept for those that load")      # until 30 Dec 2026 the log only showed that nothing happened
        elif not why: s.held = [], s.held[1]
        if (new or dead) and fit and now - s.last > s.STEP and sum(bool(c.game) and not getattr(c, 'orbit', False) and now - c.began < 80 for c in run) < (1 if s.fights(now) else ONCE): s.last = now; s.begin(dead[0] if dead else Copy(new[0]))
        if not why and len(want) < len(wish) and because != 'wait': why = because
        s.due, s.spare = due, (s.spare or now) if why else 0
        s.words = tight(len(wish), len(due), why, steady(memory())) if why and now - s.spare > 2 else next((f'The bots crash again and again. They are tried once more by themselves. The reason is in app\\logs\\crew.' for c in s.copies.values() if c.fails > 3), '') or s.wrong
        for c in s.copies.values(): c.look()
        with s.lock: s.live = [c.n for c in s.copies.values() if c.ready]
        s.play(now); s.tell(now)
    wrong = ''
    def begin(s, c):
        s.copies[c.n] = c
        try: s.start(c); s.wrong = ''
        except (OSError, ValueError, KeyError) as e: c.fails += 1; c.end(); c.next = time.time() + min(60, 5 * 2 ** c.fails); s.say(f'copy {c.n} could not be started: {e!r}'); s.wrong = 'A test player could not be started: ' + (e.strerror or str(e) if isinstance(e, OSError) else 'its files are damaged') + '.'
    def play(s, now):
        """The program that plays them. It is made anew when somebody else sits there, and when others are there than it knows; for the last one not in the middle of a match, unless one plays without a head."""
        all_ = tuple(sorted(c.n for c in s.copies.values() if c.game)); anew = s.cycle.look() if all_ else False
        if all_ and s.bar.turn(): s.cycle.due = now + 3
        if all_ != s.playing: s.changed = s.changed or now
        else: s.changed = 0
        if not any(c.ready for c in s.copies.values()): s.quiet(); return
        fight = [n for n in all_ if s.busy(n)]
        if s.head is None: why = 'start'
        elif s.head.poll() is not None: why = 'stopped' if s.heads.ended() else ''
        elif anew: why = 'new people'
        elif s.changed and now - s.changed > 3 and (not fight or any(n not in s.playing for n in fight)): why = 'others'
        else: why = ''
        if not why: return
        s.quiet(); s.shelve(); f = open(s.root / 'logs' / 'crew' / 'heads.txt', 'w'); s.head = subprocess.Popen([sys.executable, *ISO, str(s.root / 'tools' / 'player.py'), 'COPIES=' + ','.join(map(str, all_)), 'SECS=9999999'], cwd=s.root, env=s.environ(), stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT, creationflags=HIDDEN); f.close()
        s.heads.start(); s.playing, s.changed = all_, 0; s.say(f'heads for {all_}: {why}')
    def shelve(s, most=12):
        """What the last heads wrote (why somebody was not helped up, what they learned) stays for a while as heads-DATE.txt: the last dozen, 3 MB at most each."""
        d = s.root / 'logs' / 'crew'; f = d / 'heads.txt'
        try:
            if f.stat().st_size > 2000: os.replace(f, d / time.strftime('heads-%Y%m%d-%H%M%S.txt', time.localtime(f.stat().st_mtime)))
            for x in sorted(d.glob('heads-2*.txt'))[:-most]: x.unlink()
            for x in d.glob('heads-2*.txt'):
                if x.stat().st_size > 3 << 20: b = x.read_bytes(); x.write_bytes(b[-(3 << 20):])
        except OSError: pass
    def quiet(s):
        if s.head and s.head.poll() is None: s.head.kill(); s.head.wait()
        s.head = None
    def tell(s, now):
        t = [c.n for c in s.copies.values() if c.ready and c.on()]; x = dict(there=sorted(t), expect=[] if s.off else s.due, wanted=s.n, words=s.words, names={n: p['name'] for n in t if (p := s.r.sits(n))})
        if x != s.said: s.said = x; print('STATE ' + json.dumps(x), flush=True)
    def together(s):
        """Beside the rest, because it waits for many small things: into the person's list, and out of whatever one is stuck in."""
        while True:
            time.sleep(1.5)
            with s.lock: s.g.C = list(s.live)
            if s.g.C or s.n:
                try:
                    s.bar.ask(s.person)      # in here: an answer that breaks off is no OSError, and it ended the thread that sends the bots into a search
                    if s.g.C: s.group.turn()
                    else: s.g.sought()
                except Exception as e: s.say(f'regroup: {e!r}')
    def far(s):
        f = Far(s.root, s.person); s.g.HOLDERS[0] = lambda: [s.person, *f.people()]
        while True:
            time.sleep(.2)
            try: s.copies and f.turn()
            except Exception as e: s.say(f'a match elsewhere: {e!r}'); time.sleep(5)
    def run(s):
        threading.Thread(target=s.far, daemon=True).start()
        def hear():
            for l in sys.stdin: s.orders.put(l.split())
            leave()
        threading.Thread(target=hear, daemon=True).start(); s.order(s.orders.get()); s.order(s.orders.get()); threading.Thread(target=s.together, daemon=True).start(); why = s.b.why; s.b.why = lambda f='logs/crew/heads.txt': why(f)
        while True:
            while not s.orders.empty(): s.order(s.orders.get())
            s.step(); time.sleep(.5)
    def order(s, l):
        if len(l) == 4 and l[0] == 'most': s.limit = int(l[1]), l[2] == '1', l[3]
        if len(l) == 2 and l[0] == 'who': s.who = tuple(int(n) for n in l[1].split(',') if n.isdigit())
        if len(l) == 2 and l[0] == 'want': s.n = int(l[1]); s.say(f'wanted: {s.n}')
def main():
    if sys.argv[1:2] == ['serve']: sys.stdout.reconfigure(encoding='utf-8', errors='replace'); sys.stderr = sys.stdout; return Serve(Path(sys.argv[2]), int(sys.argv[3]), (sys.argv + [None])[4]).run()
    a = dict(x.split('=', 1) for x in sys.argv[1:] if '=' in x); sys.stdout.reconfigure(encoding='utf-8', errors='replace'); c = Crew(a.get('ROOT') or Path(__file__).resolve().parent.parent, a.get('PERSON', 1), lambda t: print(t, flush=True)); c.want(int(a.get('BOTS', 3))); q = queue.Queue(); threading.Thread(target=lambda: [q.put(l) for l in sys.stdin], daemon=True).start(); end = time.time() + float(a.get('SECS', 1e9)); was = None
    try:
        while time.time() < end:
            try: l = q.get(timeout=.5).split()
            except queue.Empty: l = []
            if l[:1] == ['stop']: break
            if l[:1] == ['want'] and len(l) > 1: c.want(int(l[1]))
            if (x := (c.there(), c.wish, c.words)) != was or l[:1] == ['state']: was = x; print(f'--- {c.there()} of {c.wish} there: {c.names()} {c.words}', flush=True)
    except KeyboardInterrupt: pass
    t = time.monotonic(); c.stop(); print(f'ended in {time.monotonic() - t:.2f} s')
if not NT: sys.path.append(str(Path(__file__).resolve().parent.parent / 'mac')); __import__('crew_mac').put_in(globals())
if __name__ == '__main__': main()
