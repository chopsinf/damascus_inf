# SPDX-License-Identifier: GPL-2.0-or-later
"""One setting for the bots (user/crew.txt), from tools/party.py to the search of the person's server; without a game."""
import os, sys, tempfile, time; from pathlib import Path
R = Path(__file__).resolve().parent.parent; D = tempfile.mkdtemp(); U = os.path.join(D, 'user'); os.mkdir(U); ME = 8
os.environ.update(D1_USER=U, D1_ME=str(ME), D1_PARTY='1'); [os.environ.pop(k, None) for k in ('D1_MIN_PLAYERS', 'D1_MORE', 'D1_BOTS', 'D1_PERSON', 'STAND_IN', 'D1_PARTY_FILE')]
sys.path[:0] = [str(R / 'server'), str(R / 'tools')]; import near, lineup, activity, party, crew
near.own_way = lineup.own; near.watch = lambda: None; near.adverts = lambda: []; bad = 0
def ok(w, t):
    global bad; bad += not t; print('ok ' if t else 'BAD', w)
class Crew:
    """As many as the PC carries (`most`); they are up only when the test says so."""
    words = ''; most = 11
    def __init__(s): s.asked = []; s.up = 0
    def want(s, n): s.asked.append(n); s.n = n
    def expect(s): return [*crew.FIRST, *crew.MORE][:min(s.n, s.most)]
    def copies(s): return s.expect()[:s.up]
    def there(s): return len(s.copies())
    def names(s): return {}
def begin():
    c = Crew(); p = party.Party(U, ME, lambda *a: None, c); p.start(); return p, c
def cast(p, what, up=0, way=None, people=()):
    """What the person's server says when they search now."""
    if way is not None: open(os.path.join(U, 'lineup.txt'), 'w').write(way)
    p.crew.up = up; time.sleep(1.6); near.NOW[0] = 0; near.SOUGHT[:] = what, time.time(); near.UP['copies'] = {*p.crew.copies(), *people}; return lineup.cast()
TRIALS, CLASH, RIFT = 0xc0c6e343, 0x40cb1b93, 0x8e631e45
p, c = begin(); time.sleep(1.5); ok('a fresh install has none', c.asked == [0] and cast(p, TRIALS) is None)
c.most = 5; ok('turned on, this PC carries five, none loaded, nobody hosts: Trials waits for six', cast(p, TRIALS, way='both') == (6, [2, 3, 4, 5, 6]) and c.asked[-1] == 11); ok('two have loaded: still six', cast(p, TRIALS, 2) == (6, [2, 3, 4, 5, 6]) and near.party()['state'] == 'solo')
ok('both teams, in the file as the page writes it', cast(p, TRIALS, 2, 'both') == (6, [2, 3, 4, 5, 6])); ok('the same in Clash: three against three', cast(p, CLASH, 5) == (6, [2, 3, 4, 5, 6])); ok('their team only', cast(p, TRIALS, 5, 'enemy') == (4, [2, 3, 4])); ok('off', cast(p, TRIALS, 5, 'off') == (2, []))
c.most = 11; ok('eleven, Clash: twelve', cast(p, CLASH, 11, 'both') == (12, [2, 3, 4, 5, 6, 20, 21, 22, 23, 24, 25])); ok('and Rift', cast(p, RIFT, 0)[0] == 12); ok('and Trials has room for five', cast(p, TRIALS, 11) == (6, [2, 3, 4, 5, 6])); p.do('bots 3'); time.sleep(.5); ok('a page from before sends a number: it means yes, no more', p.bots == 11 and near.own_way() == 'both')
near.ADS[1] = dict(what=0x537d69a0); ok('a private Rift too', cast(p, TRIALS, 11)[0] == 12); near.ADS[1] = dict(what=0x6d714c3a); ok('a private Elimination not', cast(p, CLASH, 11)[0] == 6); near.ADS.clear()
c.most = 2; c.words = crew.tight(8, 2, 'memory'); ok('memory for two: one against one, and the page is told', cast(p, TRIALS, 0) == (2, [2]) and 'only 2 bots' in party.get(p.file('party.txt'))); c.most = 11
said = []; keep = p.state, p.child, p.tell; p.child, p.tell, p.state = True, said.append, 'joined'; p.bots = 5; c.most = 1; p.offer(); p.state, p.child, p.tell = keep; ok('a party is promised only what this PC carries, nothing else changes', '"bots":1' in said[0] and p.bots == 5); c.most = 11
p.do('skill 5'); time.sleep(.5); p.stop(); p, c = begin(); time.sleep(1.2); ok('they come by themselves after a restart; a skill from an old page is nobody\'s business, nothing is written down', c.asked == [11] and not os.path.exists(p.file('crew.txt')) and not os.path.exists(p.file('skill.txt'))); ok('with the test players\' servers', set(near.HELP[:near.numbering.EACH]) <= set(near.copies()))
p.state = 'joined'; time.sleep(1.5); ok("in a friend's game ours go", c.asked[-1] == 0); p.state = 'solo'; time.sleep(.5); ok('and come back', c.asked[-1] == 11)
for x in ('joining', 'again'): p.state = x; p.staff(); ok(f'none while {x}', c.asked[-1] == 0); p.state = 'solo'; p.staff()
j = Crew(); q = party.Party(U, ME, lambda *a: None, j); q.call = lambda: None; q.do('join ' + party.bridge.invitation('127.0.0.1:9', '-'.join(['ABCDE'] * 4))); q.start(); time.sleep(.6); ok('started with an invitation: ours never begin', q.state == 'joining' and j.asked and all(x == 0 for x in j.asked)); q.state = 'solo'; q.stop()
p.do('bots 0'); time.sleep(1); ok('a page from before says none: none at once', c.asked[-1] == 0); open(p.file('lineup.txt'), 'w').write('mine'); time.sleep(.6); ok('then a team is chosen for them: they come', c.asked[-1] == 11)
open(p.file('lineup.txt'), 'w').write('off'); time.sleep(.6); ok('off: three minutes to think again', c.asked[-1] == 11); p.had -= party.CALM; time.sleep(.6); ok('and then they go', c.asked[-1] == 0); p.stop()
# what an older version has left behind
def left(crewfile, way):
    for f, t in (('crew.txt', crewfile), ('lineup.txt', way), ('skill.txt', '99')): (os.path.exists(p.file(f)) and os.remove(p.file(f))) if t is None else open(p.file(f), 'w').write(t)
    q = party.Party(U, ME, lambda *a: None, Crew()); return q.bots, party.get(p.file('lineup.txt')), party.get(p.file('crew.txt'))
for (f, w), x in {('5 2', None): (11, 'both', ''), ('11 4', 'enemy'): (11, 'enemy', ''), ('0 4', 'both'): (0, 'off', ''), ('0 3', None): (0, 'off', ''), ('6 5', 'off'): (0, 'off', ''), ('2', 'mine'): (11, 'mine', '2'), ('2', None): (0, '', '2'), ('99 -7', 'both'): (11, 'both', '99 -7'), ('x y z', 'both'): (11, 'both', 'x y z'), (None, None): (0, '', '')}.items(): y = left(f, w); ok(f'crew.txt {f!r}, button {w}: {y}', y == x)
party.bridge.NOGAME = True; y = left('3 2', None); party.bridge.NOGAME = False; ok('the owner of a star keeps their number', y == (3, '', '3 2'))
party.bridge.NOGAME = True; q = party.Party(U, ME, lambda *a: None, Crew()); q.order('bots 5'); party.bridge.NOGAME = False; ok('and says another; a version from before could read it', party.get(p.file('crew.txt')) == '5 3' and q.owned == 5)
# who is how good: by the name alone
import collections, player, squad
l = [squad.skill(dict(name=f'Somebody {i}')) for i in range(20000)]; n = collections.Counter(0 if x < 2.8 else 1 if x < 3.5 else 2 if x < 4 else 3 if x < 5 else 4 for x in l); ok(f'spread, nine of ten from 3.5 up: {[round(n[i] / 200, 1) for i in range(5)]} %', all(abs(n[i] / 200 - x) < 1.2 for i, x in enumerate((0, 10, 30, 35, 25))) and min(l) >= 2.8 and all(x == 5 or x <= 4.6 for x in l))
ok('the same name, the same skill, on every PC and for ever', [squad.skill(dict(name=x)) for x in ('Quillfeather', ' quillFeather ', 'Wall Seven')] == [4.22, 4.22, 5.0]); ok('an old who.json with a skill of its own changes nothing', squad.skill(dict(name='Quillfeather', skill=1)) == squad.skill(dict(name='Quillfeather', skill=-1))); ok('nobody there: 3', squad.skill(None) == 3)
class Ground: cells = {}; good = goals = walk = {0}; failed = collections.Counter(); lane = {}
now_ = squad.SPREAD; squad.SPREAD = ((.18, 1.0, 1.6), (.82, 5.0, 5.0))      # a weak one is still possible, and has to play like one
top, low = (next(x for x in (f'Somebody {i}' for i in range(999)) if a <= squad.skill(dict(name=x)) <= b) for a, b in ((5, 5), (1, 1.6))); who = lambda x: dict(name=x, sub='gunslinger', style='slayer', nerve=0, wait=1, guns=[], arms={}); real = squad.person, squad.armed; squad.armed = lambda w: list(squad.GUNS.values())[:3]
squad.person = lambda n: who(top if n == 2 else low); a, b = (player.Player(n, Ground(), {}, squad.skill(squad.person(n)), 0, True, None) for n in (2, 3)); row = squad.HANDS
ok('one of skill 5 beside a burger: each has their own hand', a.top and not b.top and (round(a.near, 4), b.near) == (.45, .7) and a.hand == player.BEST and b.hand == row[1][:5] and a.react == player.QUICK[5][0] and b.react > .8 and a.headshots == .4)
a.other = who(low), squad.skill(who(low)); a.steady = False; a.reset(0); ok('somebody else sits down there: from the next life on as good as they are', a.who['name'] == low and not a.top and a.near == .7 and a.hand == b.hand and a.steady is None and a.other is None); squad.person, squad.armed = real; squad.SPREAD = now_
import roster, tempfile as tf; roster.R = tf.mkdtemp(); os.mkdir(os.path.join(roster.R, 'user5')); roster.remember(5, dict(name='Quillfeather')); ok('how good somebody is lies beside who it is, for the game that gives out the sides', party.get(os.path.join(roster.R, 'user5', 'skill.txt')) == '4.22' and roster.sits(5)['name'] == 'Quillfeather')
# what a PC promises
k = crew.Crew.__new__(crew.Crew); free = [40.0]; crew.cores, crew.memory = lambda: 8, lambda: free[0]
class B: limit = staticmethod(lambda: (99, 0, ''))
k.beside, k.p, k.state, k.wish, k.can, k.weighed = B, None, {}, 0, 0, -1e9; ok('room for thirty, the processor for eight', k.most == 8); free[0] = 4.0; ok('not weighed anew at every look', k.most == 8); k.weighed = -1e9; ok('memory for two', k.most == 2); free[0] = 1; k.weighed = -1e9; ok('none', k.most == 0); k.p, k.wish, k.state = 1, 11, dict(expect=[2, 3, 4]); ok('while they run: who is here or on the way', k.most == 3); B.limit = staticmethod(lambda: (1, 0, 'slow')); ok('less when the game became slow', k.most == 1)
print('bots test:', 'pass' if not bad else f'{bad} BAD'); sys.exit(bool(bad))
