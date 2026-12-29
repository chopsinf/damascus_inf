# SPDX-License-Identifier: GPL-2.0-or-later
"""Text chat without the game: the way of a line between servers, orders, what bots say and where an order leads them. chattest.py"""
import sys, os, json, time, base64, tempfile, collections, random; R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); os.chdir(R); sys.path[:0] = ['tools', 'server']; d = tempfile.mkdtemp(); os.environ['D1_USER'] = d; os.environ['D1_ME'] = '3'
import near, chat, words, player, ground
sent = []; near.ask = lambda n, q, wait=1: sent.append((n, q)); near.watch = lambda: None; near.UP['copies'] = {1, 2, 4, 5, 6}
def team(t): chat.ASKED[:] = time.time(), t
team({1: 0, 2: 1, 3: 0, 4: 1, 5: 0}); chat.send('team', ' he\tis   one\n', lambda x: None); time.sleep(.1); assert sorted(n for n, _ in sent) == [1, 5], sent; m = json.loads(base64.urlsafe_b64decode(sent[0][1].split('?')[1])); assert m['text'] == 'he is one' and m['scope'] == 'team'
q = sent[0][1].split('?')[1]; near.ME = 1; assert chat.hear(q) == b'heard' and chat.hear(q) == b'known'; l = [x.split('\t') for x in open(d + '/chat.txt', encoding='utf-8').read().splitlines()]; assert [x[3] for x in l] == ['me', 'mate'] and l[1][5] == 'he is one', l
sent.clear(); chat.send('all', 'gg', lambda x: None); time.sleep(.1); assert sorted(n for n, _ in sent) == [2, 4, 5, 6] or len(sent) == 5; team({}); sent.clear(); chat.send('team', 'hey', lambda x: None); time.sleep(.1); assert len(sent) == 5
assert chat.hear('nonsense') == b'no' and chat.hear(base64.urlsafe_b64encode(b'[]').decode()) == b'no'; chat.send('team', 'x' * 500, lambda x: None); assert len(open(d + '/chat.txt', encoding='utf-8').read().splitlines()[-1].split('\t')[5]) == 120
open(d + '/chat.out', 'w').write('team\tpush\nall\thi\n'); chat.poll(d, lambda x: None); assert not os.path.exists(d + '/chat.out')
for t, w in {'rez me pls': 'revive', 'res': 'revive', 'get heavy': 'heavy', 'push A': 'push', 'dont push': None, 'hold up': 'hold', 'on me': 'follow', 'fall back!': 'back', 'nice shot': None, 'gg': None, 'stick with me': 'follow', "don't go": None}.items(): assert words.order(t) == w, (t, words.order(t))
W = words.Words(random.Random(1)); out = []; W.write = lambda n, t, scope='team': out.append(t); assert W.say(3, 'seen', 100, many='two', where='at A') and not W.say(4, 'seen', 101, many='one', where='at B') and not W.say(4, 'down', 101) and W.say(4, 'down', 103); print('bots say', out)
near.ME = 3; W.listen(3, d + '/chat.txt', 0); chat.put('team', 'mate', 'person', 'heavy up'); chat.put('all', 'foe', 'other', 'push'); time.sleep(.02); assert W.listen(3, d + '/chat.txt', 0) == [('person', 'heavy', 'heavy up')] and W.listen(3, d + '/chat.txt', 0) == []
# where an order leads
g = ground.load('pvp_den', []); cells = sorted(g.good); r = random.Random(3); p = player.Player(3, g, collections.defaultdict(player.Side), 3, 0, True, None); p.team = 0; c = p.crates = player.Crates([3]); c.now = 'x'; c.sets['x'] = ('pvp_den', {}, {}); p.crew = [p]; p.num = 2; T = player.Side()
print('places', {n: p.spot(q) for n, q in dict(A=(36, 80, 1.6), B=(98, 30, 8.4), C=(40, -15, 1.8), heavy=(17, 30, 6.5), nowhere=(-900, 0, 0)).items()})
a, b = (g.cells[j].p for j in (cells[0], max(cells, key=lambda j: player.dist(g.cells[j].p, g.cells[cells[0]].p)))); p.will = ('follow', 1e12); w = p.wish(1, a, T, {0: b, 1: a}); assert w == 'stay' or player.dist(g.cells[w].p, b) < 4; p.crew = [p, type('X', (), dict(num=1, team=0))()]; w = p.wish(1, a, T, {0: b, 1: a}); assert w != 'stay' and player.dist(g.cells[w].p, b) < 4, 'follows the person, not the bot beside'
p.will = ('push', 1e12); T.seen[5] = (1, b); assert player.dist(g.cells[p.wish(1, a, T, {})].p, b) < 4; p.will = ('hold', 1e12); assert p.wish(1, a, T, {}) == 'stay'; p.will = ('hold', 0); assert p.wish(1, a, T, {}) is None and p.will is None
print('chat test: pass')
