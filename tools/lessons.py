# SPDX-License-Identifier: GPL-2.0-or-later
"""How real people play, for the bots to learn from (the user, 30 Dec 2026: "make sure bots learn from every real player that plays on my star").
Written down by the program that plays the bots (player.py), from what the bots' own copies of the game are told of everybody in their match anyway. Nobody's game is asked for anything, no PC sends anything more, no server waits for it. A match without a bot in it is not seen.
By itself only on the PC of the person who plays, and only while they are the one real person in the match, alone with bots: as soon as anybody else is there, or a seat is not known, nothing is written. It stays in logs/play on that PC: neither logbox.py nor report.py takes anything from there.
user/record-play.txt (on a star mac/user/record-play.txt): `off` in it, and nothing is written; a number is the most megabytes kept (200), the oldest go first; `all` writes down matches with other people too, and a star writes only with this file.
In a recording there is no name, account, address, clan or word of the chat: p1, p2 .. are the people of one match and b1, b2 .. its bots, by chance and anew each time. logs/play/MAP-DATE.play.gz, private: tools/checkzip.py lets none into a release.
Lines:  T tenths since the beginning | WHO x y z (cm) health (100ths, 200 = full) low shots sees  |  K tenths killer victim weapon [precise]
  G WHO team, once for each
  sees: numbers of the bots that have a free line to him; behind that of a bot its skill and what it is doing
lessons.py table [FOLDER ..] [OUT=FILE]: works the table out of all recordings (server/data/lessons.json): a few dozen middle values, people only.
lessons.py show FILE: what is in one"""
import sys, os, subprocess, types, gzip, json, math, random, threading, time, collections, glob, re
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); HZ = 10; MOST = 200; MIN = 60      # MIN: seconds a match has to last to be kept
KINDS = (('melee', '1389b1ca', '1de23d6a', 'fb76245a'), ('super', '7225dcf5'), ('grenade', '2454d47c'), ('heavy', 'e73c1b15'), ('auto rifle', 'd0945716'), ('hand cannon', '2d48c7c1'), ('pulse rifle', '4fc93b16'), ('scout rifle', '10657965'), ('shotgun', '461f4620'), ('sniper', 'f56f6e6e'), ('fusion', '421ef1ad'), ('sidearm', 'cc4f434d'))
PERSON = lambda n: n is not None and (n == 1 or 7 <= n < 12 or 26 <= n < 32)      # the numbers of people; all others are test players
def wanted(root=R):
    """-> megabytes to keep, or 0: nothing is written."""
    for d in ('user', os.path.join('mac', 'user')):      # a PC, a star
        try:
            with open(os.path.join(root, d, 'record-play.txt'), encoding='utf-8', errors='replace') as h: t = h.read(200).strip().lower(); break
        except OSError: pass
    else: return 0 if os.path.isdir(os.path.join(root, 'mac', 'user')) else MOST      # a star has that folder: not by itself
    if t in ('off', 'no', '0'): return 0
    m = re.search(r'\d+', t); return min(5000, int(m[0])) if m else MOST
def everybody(root=R):
    """May matches with other people in them be written down too? Only where the owner has put `all` into the file, or on the owner's star that has the file."""
    if os.path.exists(os.path.join(root, 'mac', 'user', 'record-play.txt')): return True
    try:
        with open(os.path.join(root, 'user', 'record-play.txt'), encoding='utf-8', errors='replace') as h: return 'all' in h.read(200).lower().split()
    except OSError: return False
def alone_here(seat, there):
    """Is the person at this PC the only real one among those there, and is every seat known?"""
    l = [seat.get(i) for i in there]; p = [str(n) for n in l if PERSON(n)]; return None not in l and len(p) == 1 and p[0] in ('1', os.environ.get('D1_PERSON', '1'))
def weapon(names):
    """What killed him, out of what the console calls the kill."""
    return next((k for k, *h in KINDS if any('0x' + x in names for x in h)), 'other'), '0xd05b479a' in names
class Recorder(threading.Thread):
    """Looks ten times a second at what the heads have just been told; writes packed pieces of 15 s from its own thread. A full disk or any other fault ends the recording, never the bots."""
    def __init__(s, crew, crates, world, root=R, r=None):
        super().__init__(daemon=True); s.crew, s.crates, s.world, s.root, s.r = crew, crates, world, root, r or random.Random(); s.file = None; s.lines = []; s.kills = collections.deque(maxlen=200); s.spent = 0.0; s.looks = 0; s.why = ''; crates.told = s.told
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
        c = s.crates; seat = c.seats.get(c.now, {}); P = [types.SimpleNamespace(n=p.n, num=p.num, skill=p.skill, mode=p.mode, k=p.k, pulls=getattr(p, 'pulls', None), all_=a) for p in s.crew if p.alive and (a := p.all_) and t - a[0] < .5 and seat.get(p.num) == p.n]      # taken once: the heads go on meanwhile, and whoever fell between two looks had nothing to read any more (a match in three pieces, 30 Dec 2026)
             # only where the seats' numbers are the ones the eyes tell
        if s.file and (s.match != (c.match, s.world()) or t - s.last > 45): s.shut()
        if not P or os.environ.get('D1_LESSONS') != 'bots' and not any(PERSON(seat.get(i)) for p in P[:1] for i in p.all_[1]): s.kills and not s.file and s.kills.clear(); return      # nobody to learn from
        if os.environ.get('D1_LESSONS') != 'bots' and not everybody(s.root) and not alone_here(seat, P[0].all_[1]): s.file and s.shut(); return      # a friend is in it: not one line
        if not s.file: s.begin(t, most, seat)
        s.last = t; q = max(P, key=lambda p: p.all_[0]); all_ = q.all_[1]; does = q.k.does; s.count(P); of = {p.num: p for p in P}; n = int((t - s.t0) * 10); l = [f'T{n}']
        while s.kills:
            g, at, k, v, w, x = s.kills.popleft()
            if g == c.now and at >= s.t0: l.insert(0, f"K{int((at - s.t0) * 10)} {s.who(k, seat)} {s.who(v, seat)} {w.replace(' ', '_')}{' precise' if x else ''}")
        for i, x in all_.items():
            q = x[3]; me = of.get(i); d = does.get(i, (False, -1, 0))
            sees = (','.join(s.who(p.num, seat)[1:] for p in P if p is not me and (y := p.all_[1].get(i)) and y[2]) or '-') + (f' {me.skill:g} {me.mode}' if me else '')
            l.append(f'{s.who(i, seat)} {q[0] * 100:.0f} {q[1] * 100:.0f} {q[2] * 100:.0f} {x[4] * 100:.0f} {int(d[0])} {s.shots[i]} {sees}')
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
        d = os.path.join(s.root, 'logs', 'play'); os.makedirs(d, exist_ok=True); keep(d, most)
        for f in glob.glob(os.path.join(d, '*.part')): t - os.path.getmtime(f) > 120 and os.replace(f, f[:-5])      # left over from a PC that went off; a younger one is still being written by somebody
        s.t0 = s.last = t; s.no = {}; s.new = []; s.heard, s.shots, s.sum = {}, collections.Counter(), collections.Counter(); s.match = s.crates.match, s.world(); s.kills = collections.deque((k for k in s.kills if t - k[1] < 2), maxlen=200); what = s.crates.what.get(s.crates.now, b'').decode('utf-8', 'replace'); s.lines = [f'# play 1 | {s.world()} | {what} | alone {int(s.crates.alone)}']
        s.file = os.path.join(d, f"{s.world()}-{time.strftime('%m%d-%H%M%S', time.localtime(t))}-{os.getpid() % 1000}.play.gz.part"); s.pour()
    def pour(s):
        l, s.lines = s.lines, []; b = gzip.compress(('\n'.join(l) + '\n').encode(), 5) if l else b''
        with open(s.file, 'ab') as h: h.write(b)
    def shut(s):
        f, s.file = s.file, None; l, s.lines = s.lines, []
        if l:
            with open(f, 'ab') as h: h.write(gzip.compress(('\n'.join(l) + '\n').encode(), 5))
        print(f'recording: {s.last - s.t0:.0f} s, {s.looks} looks, {1000 * s.spent / max(1, s.looks):.2f} ms each', flush=True); s.looks, s.spent = 0, 0.0
        if s.last - s.t0 < MIN: return os.remove(f)
        os.replace(f, f[:-5]); d = os.path.dirname(f)      # and what follows from it for the bots here, worked out beside, at the lowest priority
        if os.environ.get('D1_LESSONS') != 'bots': subprocess.Popen([*(() if os.name == 'nt' else ('/usr/bin/nice', '-n', '19')), sys.executable, os.path.abspath(__file__), 'table', d, 'OUT=' + os.path.join(d, 'lessons.json')], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=0x08000040 if os.name == 'nt' else 0)
def keep(d, most):
    l = sorted((os.path.getmtime(f), os.path.getsize(f), f) for f in glob.glob(os.path.join(d, '*.play.gz')))
    while l and sum(x[1] for x in l) > most << 20: os.remove(l.pop(0)[2])
def read(f):
    """-> (map, mode, alone, [(seconds, {who: (place, health, low, shots, sees)})], [(seconds, killer, victim, weapon, precise)])"""
    with gzip.open(f, 'rt', encoding='utf-8') as h: t = h.read().split('\n')
    a = [x.strip() for x in t[0].split('|')]; M, K = [], []; team = {}
    for l in t[1:]:
        now = None; d = {}
        for x in l.split('|'):
            v = x.split()
            if not v: continue
            if v[0][0] == 'G': team[v[0][1:]] = v[1]
            elif v[0][0] == 'K': K.append((int(v[0][1:]) / 10, v[1], v[2], v[3].replace('_', ' '), len(v) > 4))
            elif v[0][0] == 'T': now = int(v[0][1:]) / 10
            else: d[v[0]] = (tuple(int(q) / 100 for q in v[1:4]), int(v[4]) / 100, v[5] == '1', int(v[6]), v[7:])
        if now is not None: M.append((now, d))
    read.team = team; return a[1], a[2], a[-1].endswith('1'), M, K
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
            people += 1; add = lambda n, v: V[n].append((v, w)); st = stretches(S); T_ = [x[0] for x in S]
            for n, (i, j) in enumerate(st):
                a, b = S[i], S[j]; alive = j + 1 < len(S) and S[j + 1][0] - b[0] < 1; h = max(x[2] for x in S[i:j + 1]) - b[2]
                if not alive: continue
                if h < .25: add('seconds in sight, unhurt', b[0] - a[0]); continue
                add('health on breaking off', b[2]); e = min(b[4], key=lambda e: math.dist(e[1], b[1]), default=None); e and add('metres on breaking off', math.dist(e[1], b[1]))
                if n + 1 < len(st) and (x := S[st[n + 1][0]])[0] - b[0] < 15 and all(S[q + 1][0] - S[q][0] < 1 for q in range(j, st[n + 1][0])): add('seconds behind something', x[0] - b[0]); add('health on coming back', x[2])
            for i in range(5, len(S)):
                a, b = S[i - 5], S[i]
                if not .3 < b[0] - a[0] < 1: continue
                e = min((e for e in b[4] if e[3]), key=lambda e: math.dist(e[1], b[1]), default=None)
                if not e: continue
                r = math.dist(e[1], b[1]); v = (math.dist(e[1], a[1]) - r) / (b[0] - a[0]); s = 'ahead' if b[2] - e[2] > .3 else 'behind' if b[2] - e[2] < -.3 else 'even'; add(f"closing, {'under 6' if r < 6 else '6 to 20' if r < 20 else 'over 20'} m, {s}", v)
            for x in K:
                if x[1] != p or x[2] in ('-', p): continue
                import bisect
                i = min(len(M) - 1, bisect.bisect(T, x[0])); q = next((M[j][1] for j in range(i, max(0, i - 15), -1) if p in M[j][1] and x[2] in M[j][1]), None)
                q and add('metres: ' + x[3], math.dist(q[p][0], q[x[2]][0])); add('kills with ' + x[3], 1)
                nx = next((y[0] - x[0] for y in S if y[0] > x[0] and q and math.dist(y[1], q[p][0]) > 4), None); nx is not None and nx < 20 and add('seconds until elsewhere after a kill', nx)
    o = {n: dict(n=len(l), v=mid(l)) for n, l in sorted(V.items()) if len(l) >= least}; o['people'] = people; return o
def main():
    a = sys.argv[1:]; o = dict(x.split('=', 1) for x in a if '=' in x); a = [x for x in a if '=' not in x]
    if a[:1] == ['show']: m, mode, alone, M, K = read(a[1]); print(m, mode, len(M), 'moments', len(K), 'kills', sorted({w for _, d in M for w in d})); return
    if a[:1] != ['table']: return print(__doc__)
    F = [f for d in a[1:] or [os.path.join(R, 'logs', 'play')] for f in ([d] if os.path.isfile(d) else sorted(glob.glob(os.path.join(d, '*.play.gz')) + [x for x in glob.glob(os.path.join(d, '*.rec')) if '-1224-' not in x], key=os.path.getmtime))][-80:]; t = table(F)      # the newest eighty matches
    f = o.get('OUT') or os.path.join(R, 'server', 'data', 'lessons.json'); json.dump(t, open(f + '.new', 'w'), indent=1); os.replace(f + '.new', f); print(json.dumps(t, indent=1), f'\nout of {len(F)} recordings, into {f}')
if __name__ == '__main__': main()
