"""Plays a match against the match engine, without the game: phases, clock, score, two consoles, and that every message can be packed."""
import os, struct, sys, time; sys.path.insert(0, 'server'); os.environ['D1_MATCH'] = 'time=3,score=300,countdown=1,gap=0.2,tour=0.3,wait=0.6,film=0.5,results=1,after=1'
import match, host, schema
class Talk:
    over = False
    def __init__(s): s.sent = []
    def log(s, *a): print(*a) if '-v' in sys.argv else None
    def send(s, p): s.sent.append(p)
class M: options = {}; world = next(w for w in [host.WORLDS['pvp_anomaly']]); region = 0; mode = 410
def console(k):
    t = Talk(); h = host.Host(t); h.match = M; h.join = bytearray(0x100); h.join[0x10:0x18] = bytes([k] * 8); h.join[0x28:0x30] = bytes([k + 16] * 8); h.game = host.game_for(M, t.log); h.game.sit(h); return h
a = console(1); b = console(2); g = a.game; assert g is b.game and (a.seat, b.seat, a.team, b.team) == (0, 1, 0, 1)
g.team(a, 1); g.team(b, 0); assert (a.team, b.team) == (1, 0) and set(g.points) == {0, 1} and g.values[g.players[0]][0][1][0x38] == 1, 'the consoles choose the teams'
g.team(a, 0); g.team(b, 1); g.team(a, -1); assert (a.team, b.team) == (0, 1)
a.seen = {g.players[0]: match.player(a.join, 0)[1]}; w = g.reset(); assert w[g.players[0]][1][8:16] == bytes(8) and len(match.frame(g.recs, {}, 1, 1, None, 0, w)) > len(match.frame(g.recs, {}, 1, 1)) + 20; a.seen = {}
f = g.message(a); assert f and len(f) > 500; f2 = g.message(b); assert len(f2) < len(f), 'only the first console gets the authority'
assert {k[1] for k in g.values} - {match.OBJECT} == {match.LIFETIME, match.BOARD, match.PLAYER} == {16, 15, 12}, 'a console only lands when it has these'
m = a.members(); schema.encode(host.MEMBERS, m, lead=True); a.playing = b.playing = True; seen = []; t = time.time(); kills = 0
while g.phase != match.OVER and time.time() - t < 12:
    g.tick(); [g.message(h) for h in (a, b)]
    if g.phase not in seen: seen.append(g.phase)
    if g.phase == match.PLAY and kills < 3 and time.time() - g.began > 0.3 * (kills + 1) and not g.__dict__.setdefault("fell", {}).clear(): kills += 1; im = bytearray(0x400); im[0xF0:0xF8] = a.join[0x28:0x30]; im[0x120:0x128] = b.join[0x28:0x30]; g.heard(b, ['any_kill', 'kill', 'player_died'], im); g.heard(b, ['player_died', 'any_kill'], im)
    time.sleep(0.02)
assert seen == [1, 2, 3, 6, 7, 8], seen; assert g.points == {0: 300, 1: 0} and g.stats[1]['deaths'] == 3, (g.points, g.stats)
a.end(); assert list(g.seats) == [1]; print('match test: pass')

# rounds: a team goes down, a point, the board, everybody back; and a revival in time calls it off
g = match.Game(host.records(M.world['world'], 0), 1, {**match.rules('Elimination', {}), 'time': None}, lambda *a: None, M.world['world']); a = console(3); b = console(4)
for n, h in enumerate((a, b)): h.game = g; h.seat = h.team = n; h.seen = {}; g.seats[n] = h; g.stats[n] = dict.fromkeys(('score', 'kills', 'deaths', 'assists'), 0); g.points[n] = 0
match.DOWN, match.SHOWN = .3, 1.2; g.phase = match.PLAY; g.began = time.time(); a.playing = b.playing = True; g.stock(); g.round(); g.down.add(1); g.round(); assert g.step[0] == 1; g.down.clear(); g.round(); assert g.step[0] == 0 and g.points == {0: 0, 1: 0}, 'called off'
g.down.add(1); t = time.time(); steps = []
while time.time() - t < 9 and not (steps and g.step[0] == 0):
    g.round(); steps += [g.step[0]] if g.step[0] not in steps else []; a.members(); time.sleep(.02)
assert steps == [1, 2, 3, 4, 5, 0] and g.points == {0: 1, 1: 0} and not g.down and g.anew == (0, 0), (steps, g.points)
keep = dict(g.points), dict(g.due); big = lambda: any(k in g.due for k in g.heavy); assert g.heavy and not big(), 'no heavy before the third win'
g.points = {0: 2, 1: 2}; g.stock(); assert not big(); g.points = {0: 3, 1: 2}; g.stock(); assert all(abs(g.due[k] - time.time() - 17) < 1 for k in g.heavy), 'the heavy round, 17 s in'
g.due = {}; g.points = {0: 3, 1: 3}; g.stock(); assert not big(), 'once a match'; g.points, g.due = keep; print('heavy round test: pass')
def says(p):
    o = []; was, tell, g.tell = g.points, g.tell, lambda e, *a, team=None, **k: o.append((e, team)); g.points = p; g.music = lambda *a, **k: None; g.who_leads(); del g.music; g.points, g.tell = was, tell; return o
assert says({0: 1, 1: 1}) == [(match.LEVEL, None)] and says({0: 1, 1: 2}) == [(match.LEADS, 1)] and says({0: 4, 1: 2}) == [(match.POINT, 0)] and says({0: 4, 1: 4}) == [(match.POINT_BOTH, None)]; print('standing test: pass')
g.here = {0}; g.check = 1; g.round(); assert g.anew[1] == 4, 'seat 1 is called again'; g.check = 1; g.round(); assert g.anew[1] == 0; g.here = {0, 1}; g.check = 1; g.round(); assert g.check is None and g.anew[1] == 0; print('rounds test: pass')
# one comes while the round is on: not alive, not called; one team by itself: no clock, a new round when somebody has loaded, else the end
c = console(5); c.game = g; c.seat, c.team, c.seen, c.playing, c.loaded = 2, 1, {}, True, time.time() + 1; g.seats[2] = c; g.stats[2] = dict.fromkeys(('score', 'kills', 'deaths', 'assists'), 0); g.here = {0, 1}; g.calls = 0; g.check = 1; g.round(); assert g.check is None and g.anew[1] == 0, 'who came later is not called'
g.down.add(1); g.round(); assert g.step[0] == 1, 'who came later does not keep the team up'; g.down.clear(); g.step = (0, 0)
g.here = {0}; c.loaded = 0; n = 0
for _ in range(20): g.check = 1; g.round(); n += g.anew[1] == 4
assert n == 4, ('called four times at most', n); del g.seats[1], g.seats[2]; g.anew = (0, 0); g.round_since = time.time() - 999; g.round(); assert g.step[0] == 0 and time.time() - g.round_since < 1, 'alone: no clock'
c.playing = False; g.seats[2] = c; g.round(); assert g.step[0] == 0, 'still loading'; c.playing = True; c.loaded = time.time(); g.round(); assert g.step[0] == 2, 'a new round for the one who came'
g.step = (0, 0); del g.seats[2]; g.round(); g.alone = time.time() - 60; g.round(); assert g.phase == match.RESULTS; print('late and alone test: pass')
g.held[3] = b'x' * 0x28; n = g.roster; g.go(match.POSTGAME); assert not g.held and g.roster > n, 'after the match nobody is waited for'; print('end screen test: pass')

# who killed whom, in the shapes the game sends: the victim's console tells it; with helpers the victim's own name comes first
def told(seats, who, *names, extra=()):
    host.GAMES.clear()
    g = match.Game(host.records(M.world['world'], 0), 1, match.rules('Elimination', {}), lambda *a: None, M.world['world']); g.phase = match.PLAY; g.began = time.time(); h = [console(k) for k in range(10, 10 + seats)]
    for n, x in enumerate(h): x.game = g; x.seat, x.team, x.seen = n, n % 2, {}; g.seats[n] = x; g.stats[n] = dict.fromkeys(('score', 'kills', 'deaths', 'assists'), 0); g.points.setdefault(n % 2, 0)
    b = 0
    for n in names: b = b << 75 | int.from_bytes(h[n].join[0x28:0x30], 'big')              # at odd bits, as in the real ones
    g.heard(h[who], ['any_kill', 'kill', 'player_died', *extra], bytearray(716), b.to_bytes(75, 'big')); return {n: (x['kills'], x['deaths']) for n, x in g.stats.items() if x['kills'] or x['deaths']}, g.down, [n for n, x in g.stats.items() if x['assists']]
assert told(5, 2, 4, 2, 3) == ({4: (1, 0), 2: (0, 1)}, {2}, []), 'plain: killer, victim, another'
assert told(5, 3, 3, 2, 3, 0, 1, extra=['assist_damage']) == ({2: (1, 0), 3: (0, 1)}, {3}, [0]), 'with helpers: victim, killer, victim, helpers'
assert told(5, 3, 3, extra=['suicide']) == ({3: (0, 1)}, {3}, []); assert told(2, 1, 0, 1) == ({0: (1, 0), 1: (0, 1)}, {1}, []); print('kills test: pass')

# the fallen are counted from the players' own records, and the board is sent once more after a change
g = match.Game(host.records(M.world['world'], 0), 1, match.rules('Elimination', {}), lambda *a: None, M.world['world']); a, b = console(20), console(21)
for n, h in enumerate((a, b)): h.game = g; h.seat = h.team = n; h.seen = {}; g.seats[n] = h; g.stats[n] = dict.fromkeys(('score', 'kills', 'deaths', 'assists'), 0); g.points[n] = 0
fallen = lambda: [g.values[g.players[n]][0][1][0xA] for n in (0, 1)]
g.score(); assert fallen() == [0, 0]; g.down = {1}; g.score(); assert fallen() == [0, 1]; c = g.changed; g.recount = time.time() - 1; g.tick(); assert g.changed > c and g.recount == 0; g.down = set(); g.score(); assert fallen() == [0, 0]; print('fallen test: pass')

# flags: Control and Salvage from the first capture to the points, with the events as the consoles send them (first the console that tells it, then who did it)
def pair(name):
    g = match.Game(host.records(M.world['world'], 0), 1, match.rules(name, {}), lambda *a: None, M.world['world']); l = [console(30), console(31)]
    for n, h in enumerate(l): h.game = g; h.seat = h.team = n; h.seen = {}; g.seats[n] = h; g.stats[n] = dict.fromkeys(('score', 'kills', 'deaths', 'assists'), 0); g.points[n] = 0
    g.phase = match.COUNTDOWN; g.go(match.PLAY); return g, l
def said(teller, *who): return b'\1' + bytes(teller.join[0x28:0x30]) + b''.join(b'\7\7' + bytes(h.join[0x28:0x30]) for h in who) + b'\7'
def there(g, k): return g.values[k][0][1][8]
g, (a, b) = pair('Control'); assert len(g.zones) == 3 and all(there(g, z) for z in g.zones) and there(g, g.shaxx)
g.heard(a, ['pvp_dominion_zone_captured', 'pvp_zone_captured_a'], b'x', said(a, b)); assert g.points == {0: 0, 1: 75} and g.owner[g.zones[0]] == 1 and g.held_bonus(1) == 50
g.heard(a, ['pvp_dominion_zone_captured', 'pvp_zone_captured_a'], b'x', said(a, a)); assert g.points == {0: 100, 1: 75} and g.owner[g.zones[0]] == 0
g, (a, b) = pair('Inferno Salvage'); z, p = g.dig['capture_zone'], g.dig['probe']; assert not g.zones; g.salvage(); assert z not in g.placed; g.dig['at'] = 0; g.salvage(); assert there(g, z) and g.dig['step'] == 'ring'
g.heard(a, ['pvp_salvage_zone_captured'], b'x', said(a, b)); assert g.points == {0: 0, 1: 100} and g.dig['step'] == 'probe' and there(g, p) and there(g, z); g.dig['fade'] = 1; g.salvage(); assert not there(g, z)
v = g.values[g.dig['sieve']][0]; k = next(g.players[n] for n, h in g.seats.items() if h.team == 0); assert v[0] == 0x80800750 and v[1][0] == 1 and struct.unpack_from('<I', v[1], 16)[0] == 0x808005F2 and struct.unpack_from('<IBxh', v[1], 36) == tuple(k[:3]), 'only the other team may press at a probe'
g.heard(a, ['pvp_salvage_probe_canceled'], b'x', said(a, b)); assert g.points == {0: 0, 1: 100} and g.dig['step'] == 'probe' and not there(g, p); g.dig['back'] = 1; g.salvage(); assert there(g, p), 'their own probe goes on'
g.heard(a, ['pvp_salvage_probe_canceled'], b'x', said(a, a)); assert g.points == {0: 150, 1: 100} and not there(g, z) and not there(g, p) and g.dig['step'] == 'wait' and 24 < g.dig['at'] - time.time() < 26, 'disabled: the relic is lost, the next one comes elsewhere'; was = g.dig['spot']; g.dig['at'] = 0; g.salvage(); assert there(g, z) and g.dig['spot'] != was
g.heard(a, ['pvp_salvage_zone_captured'], b'x', said(a, a)); g.dig['at'] = 0; g.salvage(); assert g.points == {0: 450, 1: 100} and not there(g, p) and g.dig['step'] == 'wait'
for k, (v, _) in g.values.items(): schema.encode(*v)      # all of it can be packed
g, _ = pair('Rumble'); assert not g.zones and not g.dig and there(g, g.shaxx)
for x, teams in (('Inferno Rumble', 0), ('Mayhem Clash', 2), ('Rumble Supremacy', 0), ('Trials of Osiris', 2)): assert match.rules(x)['teams'] == teams and match.VOICE.get(match.base(x)), x
print('flags test: pass')

# the lines near the end: imminent, mercy, the verdict; and in rounds the last one standing and match point
def small(name, over, seats=2):
    g = match.Game(host.records(M.world['world'], 0), 1, {**match.rules(name, {}), **over}, lambda *a: None, M.world['world']); said = []; g.tell = lambda n, seat=None, team=None, kind=0, more=(): said.append((n, seat, team))
    for n in range(seats): h = console(20 + n); h.game.seats.clear(); h.game = g; h.seat = n; h.team = n % 2; h.playing = True; h.seen = {}; g.seats[n] = h; g.stats[n] = dict.fromkeys(('score', 'kills', 'deaths', 'assists'), 0); g.points[n % 2] = 0
    g.phase = match.PLAY; g.began = g.since = time.time(); return g, said
g, said = small('Clash', {'score': 10000, 'time': 720}); g.points = {0: 9100, 1: 8000}; assert not g.nearly() and said == [(match.IMMINENT, None, 0)]; g.nearly(); assert len(said) == 1; g.points[0] = 10000; g.verdict(); assert said[-1] == (match.GAME_OVER, None, 0)
g, said = small('Clash', {'score': 10000, 'time': 720}); g.points = {0: 6000, 1: 2000}; g.nearly(); assert said == [(match.MERCY, None, None)] and not g.nearly(); g.told['mercy'] -= 9; assert not g.nearly(), 'ten seconds'; g.told['mercy'] -= 2; assert g.nearly(); g.points = {0: 5, 1: 5}; g.verdict(); assert said[-1][0] == match.DRAW; g.points[0] = 6; g.verdict(); assert said[-1] == (match.MERCY_OVER, None, 0)
g, said = small('Clash', {'score': 10000, 'time': 720}); g.points = {0: 6000, 1: 2100}; g.nearly(); assert not said
g, said = small('Elimination', {}, 4); g.points = {0: 4, 1: 2}; g.down = {0}; g.stock(); g.round(); g.round(); assert said.count((match.LAST, 2, None)) == 1, said; g.point(); assert said[-1] == (match.POINT, None, 0); g.points[1] = 4; g.point(); assert said[-1][0] == match.POINT_BOTH
sent = []; g, said = small('Clash', {'score': 10000, 'time': 720}); g.seats[0].say = lambda *a: sent.append(a); g.seats[1].say = lambda *a: 1 / 0; g.popup(0, 'kill', 100); assert len(sent) == 1 and len(match.popups()) == 58 and g.worth(['0xfb76245a', '0x77679197']) == [('0xfb76245a', 10)] and g.worth(['kill', '0x7225dcf5', '0x9a695cc1']) == [('0x9a695cc1', 25)] and g.worth(['0x7225dcf5']) == [('0x7225dcf5', 25)] and g.extra(['0xd05b479a', '0x1389b1ca']) == 20; g.tallies = {0: dict(life={'kill': 5})}; assert g.streak(0) == 25 and len(sent) == 2; g.tallies[0]['life']['kill'] = 6; assert g.streak(0) == 0 and len(sent) == 2 and g.streak(1) == 0; print('lines test: pass')
# a kill, line by line: Salvage beside a probe, the leader of the match, Doubles without the last, Mayhem tenfold
import json; at = json.load(open('server/data/places.json'))
def lines(name, spot, team, k, best, names=(), world=None):
    g, _ = small(name, {}); g.rule = match.rules(name, {}); g.world = 'pvp_den'; g.dig = {'step': 'probe', 'team': team, 'spot': spot} if spot is not None else None; g.tallies = {0: {'life': {'kill': k}, 'all': {}, 'most': {}, 'by': None}}; g.stats[1]['score'] = best; g.fell_at = lambda i: [at['pvp_den']['salvage.probe'][1][0] + 2, *at['pvp_den']['salvage.probe'][1][1:]]; return g.earned(0, 1, names)
assert lines('Salvage', 1, 0, 5, 0, ['0x1389b1ca']) == [('kill', 100), ('0x1389b1ca', 10), ('probe_defense', 25)]; assert lines('Salvage', 1, 1, 1, 0) == [('kill', 100), ('probe_assault', 25)]; assert lines('Salvage', 2, 0, 1, 0) == [('kill', 100)]
assert lines('Clash', None, 0, 10, 50) == [('kill', 100), ('first_place', 50)]; assert len(lines('Doubles', None, 0, 1, 50)) == 1; assert lines('Elimination', None, 0, 5, 50) == []; assert sum(p for _, p in lines('Mayhem Clash', None, 0, 5, 50)) == 1500; print('worth test: pass')
# two of one team at a flag: each is paid, and the team twice; the same for an enemy flag brought down
g, _ = small('Control', {}, 4); h = g.seats; g.heard(h[0], ['pvp_dominion_zone_captured', 'pvp_zone_captured_a'], b'x', said_ := b'\1' + b''.join(b'\7\7' + bytes(x.join[0x28:0x30]) for x in (h[0], h[0], h[2])) + b'\7'); assert g.points == {0: 150, 1: 0} and [g.stats[n]['score'] for n in range(4)] == [75, 0, 75, 0], (g.points, g.stats)
g.heard(h[1], [match.NEUTRAL[0]], b'x', b'\1' + b''.join(b'\7\7' + bytes(x.join[0x28:0x30]) for x in (h[1], h[1], h[3])) + b'\7'); assert g.points == {0: 150, 1: 50} and sum(g.stats[n]['score'] for n in (1, 3)) == 50; print('flag pay test: pass')
for name, pays in (('Rumble', 25), ('Inferno Clash', 0)):
    g, said = small(name, {'score': 2500, 'time': 600}); g.phase = match.PLAY; got = []; g.popup = lambda n, what, p: got.append((n, what, p)); was = g.stats[0]['score']; g.heard(g.seats[0], [match.OWN_WAY], None); assert g.stats[0]['score'] == was + pays and got == [(0, 'self_resurrect', 25)] * bool(pays), name
print('self-resurrect test: pass')
g, said = small('Clash', {'score': 10000, 'time': 720}); g.points = {0: 9500, 1: 8000}; g.began -= 700; g.nearly(); assert not said, 'not in the last half minute'
g, said = small('Clash', {'score': 10000, 'time': 720}); g.points = {0: 7000, 1: 0}; g.nearly(); assert g.values[g.timer][0] == match.timer(10, g.stamp()), 'the clock says ten seconds'; g.warn(); assert len(said) == 1

# overtime: the zone in the middle; who takes it has the round, as has who is left standing; nobody's after thirty seconds
def late(names, over={}):
    g, said = small('Elimination', over, 4); g.round_since = time.time() - 121; g.here = set(range(4)); g.round(); assert said == [(match.SUDDEN, None, None)] and g.over; assert all(there(g, k) for k in g.tie) and len(g.tie) == 2
    assert g.values[g.timer][0] == match.timer(30, g.stamp()); g.round(); assert len(said) == 1; h = g.seats; names and g.heard(h[0], ['pvp_dominion_zone_captured'], b'x', b'\1' + b''.join(b'\7\7' + bytes(h[n].join[0x28:0x30]) for n in names)); return g, said
g, said = late((0, 1)); assert g.points == {0: 0, 1: 1} and g.step[0] == 2 and g.won == 1 and said[-1] == (match.ALPHA_WINS + 1, None, 1); g.step = (2, 0); g.round(); assert not g.over and not any(there(g, k) for k in g.tie)
g, said = late((0, 0, 2)); assert g.points == {0: 1, 1: 0}
g, said = late((0,)); assert g.points == {0: 0, 1: 0} and g.over, 'nobody named: it goes on'; g.down |= {1, 3}; g.round(); assert g.step[0] == 1; g.step = (1, 0); g.round(); assert g.points == {0: 1, 1: 0}
g, said = late(()); g.asked = 1; g.stand = {}; g.over -= 31; g.round(); assert said[-1][0] == match.ROUND_TIED and g.step[0] == 2 and g.points == {0: 0, 1: 0}
g, said = small('Elimination', {}, 4); g.heard(g.seats[0], ['pvp_dominion_zone_captured'], b'x', b'\1' + bytes(g.seats[1].join[0x28:0x30])); assert g.points == {0: 0, 1: 0}, 'no overtime, no point'
g, said = small('Elimination', {}, 4); g.won = 0; g.down = {0, 1, 2, 3}; g.round(); g.step = (1, 0); g.round(); assert g.won is None and said[-1][0] == match.ROUND_TIED and g.points == {0: 0, 1: 0}, 'both teams down'; print('overtime test: pass')

# every variant's numbers, and what the private match menu changes; without the test's own times
keep = os.environ.pop('D1_MATCH'); R = match.rules; at = lambda n, *k: tuple(R(n).get(x) for x in k)
assert at('Mayhem Clash', 'score', 'time', 'teams', 'heavy', 'special') == (110000, 420, 2, 90, 30) and R('Mayhem Rumble')['points'] == {'player_kill': 1000, 'assist': 250} and R('Mayhem Rumble')['teams'] == 0
assert at('Inferno Rumble', 'score', 'time', 'heavy_times') == (1500, 480, 0) and at('Inferno Control', 'score', 'special_again') == (15000, 120) and R('Inferno Control')['points'] == R('Control')['points'] == R('Iron Banner Control')['points']
def asked(mode):      # what a console asks for, and what it is told
    m = bytearray(schema.SIZE[host.REQUEST][0]); struct.pack_into('<hhh', m, 0xe, mode, 0, -1); p = schema.encode(host.REQUEST, m); x = host.Match(bytes(0x203) + struct.pack('>H', len(p)) + p, lambda *a: None); w = x.state()
    assert struct.unpack_from('<h', w, 0x5f6)[0] == struct.unpack_from('<h', w, 0x682)[0] == x.mode and struct.unpack_from('<h', w, 0x5fa)[0] == x.map; return host.ACTIVITIES[x.mode]['name'], x.map
names = lambda mode: {asked(mode)[0] for _ in range(60)}; INFERNO = {'Inferno Skirmish', 'Inferno Salvage', 'Inferno Elimination'}
assert names(363) == names(122) == {'Inferno Control', 'Inferno Clash'} and names(362) == INFERNO and names(365) == {'Control', 'Clash', 'Rift'} and names(364) == {'Skirmish', 'Salvage', 'Elimination'} and names(359) == {'Doubles'}, 'lists that are a mix'
assert all(R(n)['bare'] and R(n)['heavy_times'] == 0 for n in INFERNO | names(363)) and all(m in host.pool('Rift') for n, m in (asked(365) for _ in range(60)) if n == 'Rift')
assert R('Crimson Doubles')['rounds'] and R('Inferno Elimination')['bare'] and not R('Elimination').get('bare') and R('Zone Control')['points']['zone_captured'] == 0
assert R('Elimination', {11: 2, 12: 3})['rounds'] == dict(wins_needed=7, time_limit_s=180, respawn=False) and R('Elimination', {12: 1})['rounds']['time_limit_s'] == 120 and R('Elimination')['rounds']['wins_needed'] == 5
assert (lambda r: (r['time'], r['special'], r['heavy']))(R('Clash', {13: 0})) == (300, 30, 180) and R('Clash', {13: 5})['heavy_times'] == 5 and R('Mayhem Clash', {15: 1})['special_again'] == 30
for n in match.MODES: assert match.opening(n) or n in ('sparrow_racing', 'arsenal', 'mayhem_supremacy', 'inferno_supremacy'), n
assert at('Sparrow Racing', 'time') == (900,) and at('Arsenal', 'score') == (5000,), 'the rows of the game\'s own table'
assert set(host.pool('Iron Banner Rift')) == set(host.pool('Rift')) != set(host.pool('Clash')) and set(host.pool('Iron Banner Clash')) == set(host.pool('Clash')), 'the Iron Banner has the maps of the mode it plays'
import re, activity; H = lambda i: int(host.ACTIVITIES[i]['hash'], 16)
assert {H(i) for i in range(400, 424)} == set(activity.private()) and activity.named(H(423)) == 'Private Inferno Elimination', 'every private mode is one'
assert {H(i) for i in range(343, 370) if host.ACTIVITIES.get(i, {}).get('name', '-') != '-'} <= activity.lists() and not activity.lists() & set(activity.private()) and activity.named(H(362)) == 'Inferno 3v3', 'every list of the Crucible is one'
assert set(re.findall(r'0x([0-9a-f]{8})', re.search(r'const PRIVATES: .*', open('shim/src/director.rs', encoding='utf-8').read())[0])) == {f'{x:08x}' for x in activity.private()} if os.path.exists('shim/src/director.rs') else True, 'the game\'s side knows the same'
os.environ['D1_MATCH'] = keep
def ammo(name): g, said = small(name, {k: v for k, v in {**match.rules(name), 'time': 720}.items()}); g.stock(); return g, said
g, _ = pair('Inferno Clash'); g.tallies = {0: dict(all={}, life={'kill': 5}, most={}, by=None)}; assert g.earned(0, 1, ['0xd05b479a', '0x7225dcf5', '0x3f134b50']) == [('kill', 100)] and g.streak(0) == 0; b = dict(g.points); g.award(0, 'assist'); assert g.points == b
g, _ = pair('Clash'); g.tallies = {0: dict(all={}, life={'kill': 5}, most={}, by=None)}; assert sum(p for _, p in g.earned(0, 1, ['0xd05b479a'])) == 110 and g.streak(0) == 25; g.award(0, 'assist'); assert sum(g.points.values()) == 50
g, _ = ammo('Inferno Clash'); assert not any(k in g.due for k in g.heavy) and all(k in g.due for k in g.special); g.ring(); assert match.fnv('d1_round') not in g.rules
g, _ = ammo('Clash'); k, w = g.heavy[0], g.special[0]; T = time.time(); g.due = {k: T + 100, w: T + 100}; g.crates_due(); assert w in g.coming and k not in g.coming and w in g.called, 'special stands there shut from the beginning, heavy does not'
n = g.placed[w]; g.due[w] = T + 10; g.crates_due(); assert g.placed[w] == n and w not in g.called; g.due[w] = T - 1; g.crates_due(); assert w not in g.due and w not in g.coming and g.placed[w] == n + 1
g.empty = {w}; g.due[w] = T + 119; g.crates_due(); assert w not in g.coming; g.due[w] = T + 110; g.crates_due(); assert w in g.coming and w not in g.empty; print('shut crates test: pass')
g, _ = ammo('Clash'); k = g.heavy[0]; g.due = {k: time.time() - 1}; g.crates_due(); assert k not in g.due and there(g, k), 'once a match'
g, said = ammo('Mayhem Clash'); k = g.heavy[0]; g.due = {k: time.time() - 1}; g.crates_due(); assert 88 < g.due[k] - time.time() < 90, 'by the clock'; g.due[k] = time.time() + 5; g.crates_due(); assert k in g.coming and [x[0] for x in said] == [1202, 1797]
g, _ = pair('Salvage'); assert (g.FIRST, g.PROBE, g.NEXT) == (15, 45, 25); print('variants test: pass')

# who hears what: the lead, the clock near the end, the variants' openings, the last round, a revive by the last one, and the music's record
def killed(g): g.stats[0]['kills'] = 1; g.told['blood'] = 1
g, said = small('Clash', {'score': 10000}); killed(g); g.points = {0: 100, 1: 0}; g.lead(); g.points[1] = 200; g.lead(); assert said == [(878, None, 0), (878, None, 1), (1438, None, 1)], said; g.points[0] = 10000; g.lead(); assert len(said) == 3
g, said = small('Rumble', {}); killed(g); g.points = {0: 100, 1: 0}; g.lead(); g.points[1] = 200; g.lead(); assert said == [(1342, 0, None), (1342, 1, None), (match.LOST, None, 0)], said
def calls(name, a, b, left):
    g, said = small(name, {'time': 720}); g.points = {0: a, 1: b}; g.told = {e: 1 for t, e in g.WARN if t > left + 1}; g.began = time.time() - 720 + left; g.warn(); return said
assert calls('Clash', 5000, 4600, 29.9) == [(1873, None, None)] and calls('Clash', 5000, 4000, 29.9) == [(1337, None, None)] and calls('Clash', 2000, 5000, 9.9) == [(235, None, 1)] and calls('Clash', 300, 0, 299.9) == [(1794, None, None)] and calls('Rumble', 2000, 900, 29.9) == [(1760, None, 0)] and calls('Mayhem', 20000, 16000, 9.9) == [(2227, None, None)] and calls('Clash', 5000, 0, 59.9) == [(2772, None, None)]
assert [match.opening(x) for x in ('Clash', 'Trials of Osiris', 'Mayhem Clash', 'Inferno Control', 'Iron Banner Clash', 'Rumble Supremacy', 'Doubles', None)] == [(254, 2241), (1067, 2421), (3033, 2583), (2741, 24), (3050, 2243), (623, 668), (1908, 901), None]
for x in ('Clash', 'Trials of Osiris'):        # the music from the line-up to the result, as the game would read it
    g, said = small(x, {'time': 720} if x == 'Clash' else {}); assert g.song; g.phase = match.PREGAME; g.go(match.COUNTDOWN); song = lambda: struct.unpack_from('<iB3xi3I', g.values[g.song][0][1]); assert song()[1:] == (1, 3, 2, 0, 0); g.go(match.PLAY); g.finale(); assert song()[3] == 2
    if x == 'Clash': g.points = {0: 8000, 1: 7000}; g.finale(); assert song()[3:] == (8, 0, 1)
    else:      # a match point sounds like every round; the end's music is the overtime's (the user, 28 Dec 2026: it went on for a whole round at 4:0)
        for p in ((4, 0), (4, 4)):
            g.points = {0: p[0], 1: p[1]}; g.point(); assert song()[3:] == (2, 0, 0), song(); g.finale(); assert song()[3] == 2
            g.overtime(time.time()); assert song()[3:] == (8, 0, 2); g.clinch(1, time.time()); assert song()[3] == 4; g.over = 0
    g.go(match.RESULTS); assert song()[3] == 4; t, v = g.values[g.song][0]; assert schema.decode(t, schema.encode(t, v))[0] == v
for won, lines in ((2, [(match.WIPED, None, 0)]), (4, [])):        # Team Eliminated, but not in the round that ends the match
    g, said = small('Elimination', {}, 4); g.points = {0: 0, 1: won}; g.down = {0, 2}; g.last = {0, 1}; g.step = (1, 0); g.round(); assert said == lines and g.points[1] == won + 1, said
g, _ = small('Elimination', {}, 6); told = []; g.tell = lambda n, seat=None, team=None, to=None: told.append((n, seat, sorted(to))); g.phase = match.PLAY; g.down = {4}; g.alone_up(2, g.__dict__.get("gen"), 0); assert told == [(match.COMEBACK, 2, [1, 2, 3, 5])], told; g.helped = {2: time.time()}; g.alone_up(2, g.__dict__.get("gen"), 0); g.helped = {}; g.down = {2}; g.alone_up(2, g.__dict__.get("gen"), 0); g.down = set(); g.step = (3, 0); g.alone_up(2, g.__dict__.get("gen"), 0); assert len(told) == 1      # helped up, down again, or between two rounds: no line
g, said = small('Clash', {'time': 300}); g.stock(); k = g.heavy[0]; g.due = {k: time.time() + 10}; g.began = time.time() - 290; g.crates_due(); assert k in g.coming and not said; g.began += 60; g.coming.clear(); g.crates_due(); assert said == [(1797, None, None)]
# the line-up: both teams in Trials alone, one's own everywhere else, everybody without teams
for name, n, want in (('Trials of Osiris', 6, [(3, 6, 0)]), ('Trials of Osiris', 4, [(3, 4, 0)]), ('Elimination', 6, [(0, 3, 3), (1, 3, 3)]), ('Skirmish', 6, [(0, 3, 3), (1, 3, 3)]), ('Doubles', 4, [(0, 2, 2), (1, 2, 2)]), ('Clash', 2, [(0, 1, 1), (1, 1, 1)]), ('Control', 12, [(0, 6, 6), (1, 6, 6)]), ('Rumble', 6, [(2, 6, 0)])):
    g, _ = small(name, {}, n); f = []; t_ = []; g.film = lambda w, on=True, cast=(), watchers=(), team=None: f.append((w, len(cast), len(watchers))) or t_.append(team); g.introduce(); assert f == want, (name, n, f); assert t_ == ([0, 1] if len(want) == 2 else [None]), (name, t_)      # each team's film for its own consoles only
assert [match.scene(1, True, 0, team=x)[1][0x14] for x in (None, 0, 1)] == [255, match.TEAM0, match.TEAM0 + 1]
print('announcer test: pass')
