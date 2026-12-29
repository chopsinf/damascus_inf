# SPDX-License-Identifier: GPL-2.0-or-later
"""The switch in the game's F10 menu: bots.py [NUMBER=5]. Runs beside the player's own game and does what user/bots.txt says: 0 none, 1 to 5 so many test players of that skill. Only for our own work with play.sh: in a release tools/party.py has the bots, and user/crew.txt says how many and how good.
Off: they leave at once. Another skill: only the players' heads change, the games stay. Ends, with the bots, when the player's game has ended."""
import ctypes, os, re, sys, subprocess, time, shutil, urllib.request; from pathlib import Path
R = Path(__file__).resolve().parent.parent; os.chdir(R); F = R / 'user' / 'bots.txt'; HOW = int(sys.argv[1]) if len(sys.argv) > 1 else 5
CREW = BASE = ' '.join(str(2 + i) for i in range(HOW)); MORE = '20 21 22 23 24 25'; BASH = shutil.which('bash') or r'C:\Program Files\Git\bin\bash.exe'
if 'system32' in BASH.lower() or 'windowsapps' in BASH.lower(): BASH = r'C:\Program Files\Git\bin\bash.exe'      # not the one of Windows' Linux
sys.path.insert(0, str(R / 'tools')); import roster
env = dict(os.environ, CREW=CREW, PLAYERS=str(HOW + 1 + int(os.environ.get('D1_FRIENDS', 0))), WAIT='5')
def say(t): print(time.strftime('%H:%M:%S'), t, flush=True)
def wanted():
    try: n = int(F.read_text().strip() or 0); n = n if 0 <= n <= 5 else 0
    except (OSError, ValueError): n = 0
    try: w = (R / 'user' / 'lineup.txt').read_text().strip()        # the bots modifier on the launch screen
    except OSError: w = ''
    if os.environ.get('STAND_IN'): return n                                              # then the choice is made on the other PC
    return 0 if w == 'off' else n or (3 if w else 0)
def mine():
    """Is the player's own game running?"""
    q = subprocess.run(['powershell', '-NoProfile', '-Command', "@(Get-CimInstance Win32_Process -Filter \"Name='tiger_release_final.exe'\" | Where-Object { $_.ExecutablePath -match 'd1-xb1.run.tiger' }).Count"], capture_output=True, text=True); return q.stdout.strip() not in ('', '0')
def crew(what, wait=False): p = subprocess.Popen([BASH, 'tools/crew.sh', what], env=env, stdout=open('logs/seq/crew-%s.txt' % what, 'w'), stderr=subprocess.STDOUT); wait and p.wait(); return p
def heads(skill, who=None, out='heads'): return subprocess.Popen([sys.executable, 'tools/player.py', 'COPIES=' + (who or BASE).replace(' ', ','), 'SECS=14400', f'SKILL={skill}', 'TRACK=logs/seq/%s-%s.track' % ('yours' if out == 'heads' else out, time.strftime('%m%d-%H%M%S'))], stdout=open(f'logs/{out}.txt', 'w'), stderr=subprocess.STDOUT)
def off(head):
    if head: head.kill()
    crew('stop', True)
PEOPLE = [os.environ.get('D1_PEOPLE') or str(int(time.time())), 0]      # seed and number of the match: who sits at the copies follows from these alone (tools/people.py); D1_PEOPLE=SEED brings the same people again
def seat(copies): return subprocess.run([sys.executable, 'tools/roster.py', copies.replace(' ', ','), *map(str, PEOPLE)], capture_output=True, text=True, encoding='utf-8', env=dict(os.environ, PYTHONIOENCODING='utf-8')).stdout
class Cycle:
    """After every match somebody new sits at each test player's copy (roster.py another): as soon as its game is back in orbit, and only there or in the search."""
    FREE = (b'setup:orbit', b'setup:activity_session_creation', b'setup:matchmaking')
    def __init__(s): s.at = {}; s.due = 0; s.done = set(); s.owed = {}; say(f'people from seed {PEOPLE[0]}')
    def change(s, n):
        if n in s.done or not s.done: PEOPLE[1] += 1; s.done = set()      # the first one back opens the next number, the others follow into it
        s.done.add(n)
        who = roster.another(n, [p['name'] for m in roster.SEATS if m != n and (p := roster.sits(m))], *PEOPLE); say(f'copy {n} is {who["name"]} now, match {PEOPLE[1]}' if who else f'copy {n}: nobody else of that class'); s.due = time.time() + 6
    def look(s):
        """True: everybody has changed, the players' heads have to be made anew."""
        for n in map(int, CREW.split()):
            try: f = (R / 'logs' / f'.now{n}').read_text().strip(); size = os.path.getsize(f)
            except OSError: continue
            if n not in s.at:      # a match may be on already when this begins (27 Dec 2026: that one was not seen, and nobody changed after it)
                with open(f, 'rb') as h: l = re.findall(rb"Entering state '(setup:orbit|activity:in_world)'", h.read(size))
                s.at[n] = (f, size, bool(l) and l[-1] == b'activity:in_world')
            was, pos, played = s.at[n]
            if was != f or size < pos: pos, played = 0, False
            with open(f, 'rb') as h: h.seek(pos); t = h.read(); size = pos + len(t)
            l = re.findall(rb"Entering state '([a-z_:]+)'", t)
            for x in l:
                if x == b'activity:in_world': played = True
                elif x == b'setup:orbit' and played: played = False; s.owed[n] = 2
            if l and l[-1] not in s.FREE: s.owed.pop(n, None)      # already on the way into the next match (this program was busy starting others): nobody changes in the middle of one
            if s.owed.get(n):
                s.owed[n] -= 1
                try: s.change(n); s.owed[n] = 0
                except Exception as e: s.done.discard(n); say(f'copy {n} stays who it is: {e!r}')
            s.at[n] = (f, size, played)
        if s.due and time.time() > s.due: s.due = 0; return True
        return False
class Heads:
    """When the players' heads may start again: at once the first time, then after longer and longer waits. On 27 Dec 2026 one copy stood in the Tower, they ended with "nobody has walked this map yet" and were made anew 85 times in two minutes, without a word why."""
    def __init__(s): s.n = 0; s.begun = s.next = 0
    def start(s, now=None): s.begun = now or time.time()
    def ended(s, now=None):
        """True: start them now."""
        now = now or time.time()
        if not s.next:
            if now - s.begun > 60: s.n = 0      # these had worked for a while
            s.next = now + (0 if s.n == 0 else min(30, 2 ** s.n)); s.n += 1; say(f'the heads stopped, again in {s.next - now:.0f} s: {why()}')
        if now < s.next: return False
        s.next = 0; return True
def why(f='logs/heads.txt'):
    try: return ([x for x in (R / f).read_text(encoding='utf-8', errors='replace').splitlines() if x.strip()] or ['nothing said'])[-1][:120]
    except OSError: return 'nothing written'
class Watch:
    """A test player whose game is gone comes back (27 Dec 2026: after two hours four of five had ended by themselves, and the user waited at 2/12). Gone: its log has not grown for so many seconds."""
    LATE = 60; TITLE = 240      # so long may the way to the orbit take (twelve at once: 90 s)
    def __init__(s): s.at = {}; s.read = {}
    def title(s, n, f, size, now):
        """Has this copy stood before the orbit (title, sign-in, choice of a character) for too long? Its log grows all the while, so it did not count as gone."""
        was, pos, since = s.read.get(n, (None, 0, now))
        if was != f or size < pos: pos, since = 0, now
        with open(f, 'rb') as h: h.seek(pos); l = re.findall(rb"Entering state '([a-z]+):?[a-z_]*'", h.read(size - pos))
        if l: since = (since or now) if l[-1] in (b'bootflow', b'character') else None
        s.read[n] = (f, max(0, size - 200) if size > pos else pos, since); return since is not None and now - since > s.TITLE
    def look(s, now=None):
        now = now or time.time(); gone = []
        for n in map(int, CREW.split()):
            try:
                f = (R / 'logs' / f'.now{n}').read_text().strip()
                with open(f, 'rb') as h: size = h.seek(0, 2)
            except OSError: f, size = None, -1
            if s.at.get(n, (0, 0, 0))[:2] != (f, size):
                late = bool(f) and s.title(n, f, size, now); s.at[n] = (f, size, now + 120 if late else now)
                if late: gone.append(n); s.read.pop(n)
            elif now - s.at[n][2] > s.LATE: gone.append(n); s.at[n] = (f, size, now + 120)      # the new one needs its time
        return gone
def back(l):
    c = ' '.join(map(str, l)); e = dict(env, CREW=c); run = lambda what: subprocess.Popen([BASH, 'tools/crew.sh', what], env=e, stdout=open('logs/seq/crew-%s.txt' % what, 'w'), stderr=subprocess.STDOUT)
    say(f'gone, started again: {c}'); run('stop').wait(); run('start'); run('queue')
class More:
    """Six more test players while the person searches a 6v6 list (user, 27 Dec 2026: "clash is 6v6 buddy"). About five cores and 7 GB: they go again when another list has been wanted for a few minutes."""
    BIG, NEED, STAY, PATIENT = ('40cb1b93', '8431e527'), 0, 240, 200
    def __init__(s): s.on = False; s.head = None; s.skill = 0; s.at = s.small = s.since = 0; s.came = False; s.tried = -1e9
    def seeks(s):
        try:
            with urllib.request.urlopen(f"http://127.0.0.{7 if os.environ.get('STAND_IN') else 1}:8090/local/sought?own", timeout=1) as r: return r.read().decode().strip()
        except OSError: return ''
    def room(s):
        class M(ctypes.Structure): _fields_ = [('n', ctypes.c_uint32), ('load', ctypes.c_uint32)] + [(k, ctypes.c_uint64) for k in ('all', 'free', 'pages', 'left', 'v', 'vf', 'x')]
        m = M(); m.n = ctypes.sizeof(m); ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)); return min(m.free / 2**30 - 7, m.left / 2**30 - 10)      # what would be over: each takes 0.9 GB while loading (0.55 later), and Windows counts 1.3; and something for the rest of the PC (measured in a match, 27 Dec 2026)
    def note(s, why):
        f = R / 'logs' / 'seq' / 'more.off'
        if why: f.write_text(why)
        else: f.unlink(missing_ok=True)
    def run(s, what, wait=False): p = subprocess.Popen([BASH, 'tools/crew.sh', what], env=dict(env, CREW=MORE, D1_LATEST='1'), stdout=open('logs/seq/more-%s.txt' % what, 'w'), stderr=subprocess.STDOUT); wait and p.wait()
    def runs(s, n):
        try:
            with open((R / 'logs' / f'.now{n}').read_text().strip(), 'rb') as h: h.seek(max(0, h.seek(0, 2) - 3000000)); return b"Entering state 'setup:" in h.read()
        except OSError: return False
    def go(s, skill):
        free = s.room(); s.tried = time.time()
        if free < s.NEED: s.note('no room'); return say(f'no six more: {-free:.1f} GB short; 3v3 stays')
        s.note(''); say(f'six more for 6v6, {free:.1f} GB to spare'); s.run('stop', True); s.run('make', True)
        say(seat(MORE))
        s.run('start'); s.run('queue'); s.head = heads(skill, MORE, 'more'); s.on, s.skill, s.small, s.came = True, skill, 0, False
    def stop(s):
        if s.head: s.head.kill()
        s.head = None
        if s.on: s.on = False; s.run('stop', True); say('the six more are gone')
    def look(s, skill, anew=False):
        if s.on and (anew or s.skill != skill or s.head.poll() is not None): s.head.kill(); s.head = heads(skill, MORE, 'more'); s.skill = skill
        if time.time() - s.at < 3: return
        s.at = time.time(); l = s.seeks(); big = l in s.BIG
        if big: s.small = 0
        elif s.on: s.small = s.small or s.at
        if not s.on and s.at - s.tried > 60 and not big: s.note('' if s.room() >= s.NEED else 'no room')      # known before the search begins: the game asks only then how many a match needs
        if big and not s.on and s.at - s.tried > 60: s.go(skill)
        elif s.on and not s.came and s.at - s.tried > s.PATIENT:      # nobody waits at 2 of 12 for players who do not come
            s.came = all(s.runs(n) for n in MORE.split())
            if not s.came: s.note('they did not come'); say('the six did not all come; 3v3 until the next try'); s.stop(); s.tried = time.time() + 600
        elif s.on and s.small and s.at - s.small > s.STAY: s.stop()
def main():
    more = More() if os.environ.get('D1_MORE') else None; ready = Heads()
    cycle = Cycle(); watch = Watch()
    on, head, seen, last = 0, None, False, time.time(); again = None if os.environ.get('STAND_IN') else subprocess.Popen([sys.executable, 'tools/regroup.py', 'COPIES=' + ((BASE + ' ' + MORE) if more else BASE).replace(' ', ','), 'ASK=1', 'SECS=14400'], stdout=open('logs/seq/regroup.txt', 'w'), stderr=subprocess.STDOUT)
    try:
        while True:
            w = wanted()
            if w != on:
                if not on: say(f'bots on, skill {w}'); crew('stop', True); crew('make', True); PEOPLE[1] += 1; say(seat(CREW)); crew('start'); crew('queue'); head = heads(w)
                elif not w: say('bots off'); off(head); head = None; more and more.stop()
                else: say(f'skill {w}'); head.kill(); head = heads(w)
                on = w
            if head and head.poll() is not None and ready.ended(): head = heads(on); ready.start()
            anew = bool(on and cycle.look())
            if anew: head.kill(); head = heads(on)
            if on and more: more.look(on, anew); globals()['CREW'] = BASE + (' ' + MORE if more.on else '')
            if on and (l := watch.look()): back(l)
            if time.time() - last > 5:
                last = time.time(); m = mine(); seen |= m
                if seen and not m: say('the game has ended'); return
            time.sleep(.5)
    finally: again and again.kill(); more and more.stop(); off(head)
if __name__ == '__main__':
    import socket; sys.path.insert(0, str(R / 'tools')); import together; one = socket.socket()
    try: one.bind(('127.0.0.1', 8190))                                               # only one of these at a time, or every bot comes twice
    except OSError: sys.exit('the bot switch is running already')
    together.together(); main()
