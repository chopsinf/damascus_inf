# SPDX-License-Identifier: GPL-2.0-or-later
"""What the watchers do about a test player that got lost, without a game: the live link and the servers are played by this file."""
import os, sys, tempfile, time; from pathlib import Path
H = Path(__file__).resolve().parent; sys.path[:0] = [str(H), str(H.parent / 'server')]; os.environ.pop('D1_ROAM', None); os.environ.update(D1_ME='4', D1_PERSON='1', D1_BOTS='2,3,4,5,6', D1_USER=tempfile.mkdtemp())
sys.argv = ['bots.py']; import bots as b; sys.argv += ['COPIES=2,3,4,5,6', 'ASK=1']; import regroup as g
real = time.time; clock = [1000.0]; g.time.time = lambda: clock[0]; g.time.sleep = lambda s: clock.__setitem__(0, clock[0] + s); g.say = b.say = lambda *a: None
sent = []; state = {}; hears = True
def live(n, *c):
    for x in c: sent.append((n, x))
    if not hears: return 'unknown command'
    if c[0].startswith('search'): state[n] = 'setup:matchmaking since'; return 'searching: setup:matchmaking since frame 9'
    if c[0].startswith('leave'): state[n] = 'setup:orbit since'; return 'left: setup:orbit since frame 9'
    return state.get(n, '')
g.live = live; lists = {}
class Page:
    def __init__(s, t): s.t = t
    def __enter__(s): return s
    def __exit__(s, *a): pass
    def read(s): return s.t.encode()
g.urllib.request.urlopen = lambda u, timeout: Page(lists.get(int(u.split(':')[1].split('.')[-1]), 'none'))
# the list a copy is in: only the Tower counts as astray
lists.update({2: '40cb1b93', 3: '12345678', 4: 'df283afb'}); assert [g.theirs(n) for n in (2, 3, 4, 5)] == ['clash', '', 'elsewhere', '']
W, M, O, S = 'activity:in_world since', 'setup:matchmaking since', 'setup:orbit since', 'setup:activity_session_creation since'
still, slow = {}, {}; g.mend({2: W, 3: W, 4: W, 5: O, 6: ''}, still, slow); assert sent == [(4, 'leave world')], sent      # nobody in a match, known list or not, is touched
sent.clear(); g.mend({2: M, 3: M, 4: M, 5: O, 6: ''}, still, slow); assert sent == [(4, 'leave')], sent
# before the search: 90 s in the game, 20 here; once, not every round
sent.clear(); lists.clear(); at = {2: S, 3: W, 4: W, 5: O, 6: O}
for _ in range(20): g.mend(at, still, slow); clock[0] += 1.5
assert sent == [(2, 'leave')], sent
sent.clear(); clock[0] += 900; g.mend({**at, 2: W}, still, slow); assert sent == [(5, 'press B'), (6, 'press B')], sent      # long in orbit: kept awake
# out of the search one after the other, into it, and the menus for an older build
sent.clear(); g.leave([2, 3, 4]); assert sent == [(4, 'leave'), (3, 'leave'), (2, 'leave')], sent
menus = []; g.subprocess.Popen = lambda *a, env, **k: (menus.append(env['D1_ME']), type('P', (), {'wait': lambda s: 0})())[1]
g.queue([2, 3]); assert not menus and g.QUICK[0]; hears = False; g.queue([2, 3]); assert menus == ['2', '3'], menus
# the heads: at once, then ever slower, and at once again after they had worked for a while
h = b.Heads(); t = 5000.0; h.start(t); starts = 0
for i in range(80):      # two minutes in steps of 1.5 s, each time they end at once
    if h.ended(t): starts += 1; h.start(t)
    t += 1.5
assert 5 <= starts <= 9, starts; t += 100; assert h.ended(t)
# a game that hangs at the title although its log grows, and one that is silent
d = Path(tempfile.mkdtemp()); (d / 'logs').mkdir(); b.R = d; b.CREW = '2 3 4'; logs = {n: d / f'{n}.log' for n in (2, 3, 4)}
for n, f in logs.items(): (d / 'logs' / f'.now{n}').write_text(str(f)); f.write_bytes(b"GAME Entering state 'bootflow:start' for reason 'normal_flow'.\n")
w = b.Watch(); t = 9000.0; gone = []
for i in range(200):
    if i == 20: logs[2].open('ab').write(b"GAME Entering state 'setup:orbit' for reason 'normal_flow'.\n")
    logs[2].open('ab').write(b'x\n'); logs[3].open('ab').write(b'x\n'); gone += [(n, round(t - 9000)) for n in w.look(t)]; t += 1.5
assert [n for n, _ in gone].count(2) == 0 and [n for n, _ in gone].count(3) == 1 and 60 <= next(x for n, x in gone if n == 4) <= 65 and 240 <= next(x for n, x in gone if n == 3) <= 245, gone
print('lost: all well')
