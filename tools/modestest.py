"""Rift, Supremacy, Zone Control and the end of an Elimination overtime against the match engine, without the game; and what the bots make of the server's log. The events have the shape the game sends, but no real Rift was ever recorded."""
import os, struct, sys, tempfile, time; H = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.path.join(H, '..', 'server'), H]; os.environ.pop('D1_MATCH', None)
import match, host, schema, near, jobs      # jobs here: tools has a file of that name too
class Talk:
    over = False
    def log(s, *a): pass
    def send(s, p): pass
class M: options = {}; region = 0; mode = 410
def play(name, world, seats=4):
    log = []; g = match.Game(host.records(world, 0), 1, match.rules(name), log.append, world); said = []; g.tell = lambda n, seat=None, team=None, kind=0, more=(), to=None: said.append((n, seat, team)); g.shown = []; g.popup = lambda n, what, p: g.shown.append((n, what, p))
    for n in range(seats):
        M.world = host.WORLDS[world]; h = host.Host(Talk()); h.match = M; k = 20 + n; h.join = bytearray(0x100); h.join[0x10:0x18] = bytes([k] * 8); h.join[0x28:0x30] = bytes([k + 16] * 8); h.join[0x20:0x28] = (0xD100000000000001 | n << 32).to_bytes(8, 'big')[::-1]
        h.game = g; h.seat = n; h.team = n % 2; h.playing = True; h.seen = {}; g.seats[n] = h; g.stats[n] = dict.fromkeys(('score', 'kills', 'deaths', 'assists'), 0); g.points[n % 2] = 0
    g.phase = match.COUNTDOWN; g.go(match.PLAY); said.clear(); return g, said, log
def tells(g, teller, names, *who): h = g.seats; g.heard(h[teller], names, bytearray(716), b'\1' + b''.join(b'\7\7' + bytes(h[n].join[0x28:0x30]) for n in (teller, *who)) + b'\7')
there = lambda g, k: k in g.values and g.values[k][0][1][8] == 1
orders = lambda g, k: [struct.unpack_from('<I', g.values[k][0][1], 0x30 + 64 * i)[0] for i in range(g.values[k][0][1][0x20])]
def packed(g): [schema.encode(*v) for v, _ in g.values.values()]
def lit(g): g.carry(); g.spark['at'] = time.time() + 10; g.carry(); g.spark['at'] = 0; g.carry()

maps = [w for w in match.RIFT]; assert len(maps) == 31 and all(match.sparks(host.records(w, 0), w) for w in maps) and all(len(x['places']) == 3 for x in match.RIFT.values())
W = match.RIFT['pvp_wilderness_town']['places']; d = lambda a, b: match.math.dist(a[:2], b)      # which Rift is whose: the teams' first starts there, from our logs of 25 Dec 2026
assert d(W['singularity.flag_capture_zones[0]'], (-67, -100)) < d(W['singularity.flag_capture_zones[0]'], (-79, 50)) and d(W['singularity.flag_capture_zones[1]'], (-79, 50)) < d(W['singularity.flag_capture_zones[1]'], (-67, -100))
HELD, DROP, ZONE, BACK, SAID = (match.INCIDENTS[n] for n in (2986, 562, 1020, 274, 0))
for world in ('pvp_tomb', 'pvp_anomaly'):
    g, said, log = play('Rift', world); f, (r0, r1) = g.spark['flag'], g.spark['rifts']; g.carry(); assert f not in g.placed and abs(g.spark['at'] - g.began - 25) < .1
    g.spark['at'] = time.time() + 10; g.carry(); assert there(g, f) and orders(g, f) == [0x808027E9] and g.spark['step'] == 'coming'; tells(g, 1, [HELD], 1); assert g.spark['step'] == 'coming', 'unlit: nobody has it'
    g.spark['at'] = 0; g.carry(); assert orders(g, f) == [0x80802140] and [x[0] for x in said] == [match.SPARK_COMES, match.SPARK_HERE]; tells(g, 1, [ZONE], 1); assert g.points == {0: 0, 1: 0}, 'nobody carries it'
    tells(g, 1, [HELD], 1); assert g.spark['runner'] == 1 and there(g, r0) and not there(g, r1), "team 1 runs to team 0's Rift"; assert orders(g, r0) == [0x808014E4] and struct.unpack_from('<bxxxI', g.values[r0][0][1], 0x40) == (16, 1), 'the Rift is told whose it is'; tells(g, 0, [HELD], 0); assert g.spark['runner'] == 1
    tells(g, 1, [ZONE, DROP, BACK], 1); tells(g, 0, [ZONE], 1); assert g.points == {0: 0, 1: 2000} and g.stats[1]['score'] == 2000 and g.stats[3]['score'] == 0 and said.count((0, 1, None)) == 1 and g.shown == [(1, 'spark_collected', 300)] + 4 * [(1, 'distance_gained', 100)] + [(1, 'spark_scored', 800), (1, 'carry_bonus', 500)], (g.points, said)
    assert 29 < g.spark['at'] - time.time() <= 30; g.spark['shut'] = (r0, 0); g.carry(); assert not there(g, r0); packed(g)
    lit(g); tells(g, 2, [HELD], 2); assert there(g, r1) and not there(g, r0); g.heard(g.seats[2], ['any_kill', 'kill', 'player_died'], bytearray(716), b''.join(bytes(g.seats[n].join[0x28:0x30]) for n in (1, 2)))
    assert g.points[1] == 2300 and (1, 'runner_stopped', 200) in g.shown and g.tallies[1]['all']['runner stopped'] == 1; g.spark['lost'] = 0; g.carry(); assert g.spark['step'] == 'wait' and not there(g, r1) and said[-1] == (match.SPARK_LOST, 2, None)
    lit(g); tells(g, 0, [HELD], 0); tells(g, 0, [DROP], 0); assert g.spark['step'] == 'held'; tells(g, 0, [SAID], 0); assert g.points[0] == 2300, 'a goal right after "dropped" counts'; assert g.tallies[0]['all']['rift'] == 1
    lit(g); tells(g, 0, [HELD], 0); k = g.spark['sensor']; v = g.values[k][0][1]; turn = g.spark['turn']; packed(g); was = g.points[0]; far = lambda a, b, n=turn: g.nearer(struct.pack('<hhh', a, b, n))
    assert k[1] == 19 and struct.unpack_from('<IIBxh', v, 0) == (1, *r1) and struct.unpack_from('<IIBxh', v, 0x84) == (1, *g.players[0][:3]) and struct.unpack_from('<hhII', v, 0x108) == (0x7FFF, turn, match.fnv('runner_progress'), match.EMPTY)
    far(-1, -1); far(100, 100, turn - 1); far(100, 100); assert g.points[0] == was; far(78, 110); assert g.points[0] == was; far(75, 110); far(75, 110); assert g.points[0] == was + 100 and g.shown[-1] == (0, 'distance_gained', 100) and said[-1] == (match.Game.INBOUND, 0, None); far(52, 110); assert said[-1] == (match.Game.CLOSING, 0, None); far(3, 110); assert g.points[0] == was + 400
    tells(g, 0, [ZONE], 0); assert g.points[0] == was + 1700; far(1, 110); assert g.points[0] == was + 1700 and g.values[k][0][1][0] == 0; packed(g)
    lit(g); tells(g, 3, [HELD], 3); del g.seats[3]; g.carry(); assert g.spark['step'] == 'wait', 'the runner left'
g, _, _ = play('Clash', 'pvp_tomb'); assert not g.spark; print('rift test: pass')

g, said, log = play('Supremacy', 'pvp_tomb'); C = match.CREST; g.heard(g.seats[1], ['any_kill', 'kill', 'player_died'], bytearray(716), b''.join(bytes(g.seats[n].join[0x28:0x30]) for n in (0, 1))); assert g.points == {0: 0, 1: 0} and g.stats[0]['kills'] == 1, 'a kill alone is worth nothing'
tells(g, 0, [C], 0); assert g.points == {0: 1, 1: 0} and g.stats[0]['score'] == 1; tells(g, 1, [match.CREST_SAVED], 0); assert g.points == {0: 1, 1: 0}, 'a saved one is worth nothing'; tells(g, 0, [C], 3); tells(g, 3, [C], 0); assert g.points == {0: 2, 1: 1} and g.shown.count((0, 'crest_collected', 1)) == 2
was = dict(g.points); tells(g, 0, [C], 0, 1, 0); assert g.points[0] == was[0] + 2 and g.shown[-2:] == [(0, 'crest_collected', 1), (0, 'kill_credit', 1)], 'one\'s own kill: both points'; tells(g, 2, [C], 0, 1, 2); assert g.points[0] == was[0] + 4 and g.shown[-2:] == [(2, 'crest_collected', 1), (0, 'kill_credit', 1)] and g.stats[0]['credits'] == 2 and g.stats[2].get('credits') is None and g.points[1] == was[1], 'a friend picks it up'
tells(g, 0, [C], 3, 1, 0); assert g.points[0] == was[0] + 5, 'a kill of their own side gives nobody a credit'; packed(g)
g, _, _ = play('Clash', 'pvp_tomb'); tells(g, 0, [C], 0); assert g.points[0] == 0; print('supremacy test: pass')

g, said, log = play('Zone Control', 'pvp_anomaly'); assert len(g.zones) == 3 and all(there(g, z) for z in g.zones); take = lambda n, i: tells(g, n, ['pvp_dominion_zone_captured', f'pvp_zone_captured_{"abc"[i]}'], n)
take(0, 0); take(0, 1); assert g.points[0] == 0; g.holding(); assert g.points[0] == 20; g.holding(); assert g.points[0] == 20, 'every five seconds'; take(0, 2); assert g.points[0] == 20 and said[-1] == (match.ALL_ZONES, None, 0); take(0, 2); assert g.points[0] == 20
take(1, 1); take(0, 1); assert g.points[0] == 20, 'no 300 for all three'; g.held_at = 0; g.holding(); assert g.points == {0: 50, 1: 0}; packed(g); print('zone control test: pass')

def late(places, down=(), asleep=False):
    g, said, log = play('Elimination', 'pvp_anomaly'); g.round_since = time.time() - 121; g.here = set(range(4)); g.down = set(down); g.round(); assert g.over
    keep = near.standing, near.others; near.standing = lambda: places.get(0, ''); near.others = lambda path: [(near.ME + n, a.encode()) for n, a in places.items() if n]
    try:
        assert g.rules[match.fnv('d1_near')] == 1, 'they write down where they stand from its first second on'
        if not asleep: g.over = time.time() - 24; g.round(); assert not g.__dict__.get('step', (0, 0))[0] and not g.__dict__.get('asked'); g.over -= 2; g.round(); time.sleep(.3); g.over -= 5; g.round()
        else: g.over = time.time() - 30.04; g.round(); assert not g.__dict__.get('step', (0, 0))[0], 'first the answers'; time.sleep(.3); g.round()      # the server had no turn from the 26th to the 30th second (a match of 28 Dec 2026, 15:57)
    finally: near.standing, near.others = keep
    return g, said, log
if near.ME == 1:
    far, close = '30 30 -5', '-9 54 -5'; g, said, log = late({0: far, 1: close, 2: far, 3: far}); assert g.points == {0: 0, 1: 1} and said[-1] == (match.CLOSEST[1], None, 1), log[-6:]; g.step = (2, 0); g.round(); assert match.fnv('d1_near') not in g.rules and not g.asked
    g, _, _ = late({0: close, 2: far, 3: far}, down=[1]); assert g.points == {0: 1, 1: 0}, 'who is down does not count'
    for x in ({0: close, 1: far, 2: far}, {0: close, 1: close, 2: far, 3: far}): g, said, _ = late(x); assert g.points == {0: 0, 1: 0} and said[-1][0] == match.ROUND_TIED, 'one place unknown, or equally near: nobody'
    g, said, log = late({0: far, 1: close, 2: far, 3: far}, asleep=True); assert g.points == {0: 0, 1: 1} and said[-1] == (match.CLOSEST[1], None, 1), log[-6:]
    g, _, _ = play('Elimination', 'pvp_anomaly'); g.over = 1; g.stand = None; g.rounds = 3; keep = near.standing, near.others; near.standing, near.others = (lambda: close), (lambda path: []); g.whereabouts(2); assert g.stand is None, 'an answer of the round before'; g.whereabouts(3); assert g.stand; near.standing, near.others = keep
    print('nearest test: pass')

# the bots: the server's lines, in a log of our own
import player, squad, ground, types, collections
with tempfile.TemporaryDirectory() as t:
    s = player.Crates([1, 2]); f = os.path.join(t, 'latest'); keep = squad.logs, player.R; squad.logs = lambda c: [f]; R = keep[1]
    with open(f, 'w') as h: h.write('x.log')
    def add(*l):
        with open(os.path.join(t, 'x.server.log'), 'a') as h: h.write('\n'.join(l) + '\n')
        s.look()
    os.makedirs(os.path.join(t, 'server')); player.R = t; import shutil; shutil.copytree(os.path.join(H, '..', 'server', 'data'), os.path.join(t, 'server', 'data'), ignore=shutil.ignore_patterns('icons*'))
    try:
        add('MATCH: x world pvp_tomb', '   GAME: seat 0 is held for account d100000000000001', '   GAME: seat 1 is held for account d100000100000001'); assert s.spark(1) is None; P = [tuple(match.RIFT['pvp_tomb']['places']['singularity.' + x]) for x in ('flag_object', 'flag_capture_zones[0]', 'flag_capture_zones[1]')]
        add('   GAME: the Spark is there'); assert s.spark(1) == (P[0], 'take'); add("   GAME: the Spark is seat 1's, to rift 0"); assert s.spark(2) == (P[1], 'run') and s.spark(1) == (P[1], 'with'); add('   GAME: the Spark is in the Rift, by seat 1'); assert s.spark(1) is None
        add('   GAME: the Spark is there', '   GAME: the Spark is lost'); assert s.spark(2) is None
        # overtime: when it comes and where, from the lines the server itself writes
        log = []; match.Game(host.records('pvp_venus_hcc', 0), 1, {**match.rules('Trials of Osiris', {}), 'time': None}, log.append, 'pvp_venus_hcc'); add('MATCH: x world pvp_venus_hcc', log[-1]); now = time.time(); assert s.rounds and s.overtime(now) is None and s.lasts[s.now] == 120, log[-1]
        add('   GAME: phase 3 (PLAY)'); at, left = s.overtime(now); assert at == (41.15, 34.9, 5.28) and 119 < left <= 121 and abs(s.overtime(now + 100)[1] - 20) < 1
        add('   GAME: overtime', "   GAME: zone 49 place 0 is nobody's"); assert s.overtime(now) == (at, 0); add('   GAME: zone 49 is gone', '   GAME: a new round'); assert s.overtime(time.time())[1] > 119
        b = types.SimpleNamespace(crates=s, no={}, count=collections.Counter(), g=ground.load('pvp_venus_hcc')); fin = player.Player.final; here = (-18, 44, 0); r = s.round_at
        assert fin(b, r + 60, here) is None and fin(b, r + 100, here)[0] == at and fin(b, r + 100, (30, 35, 3)) is None and fin(b, r + 114, (30, 35, 3)), 'whoever has further to go goes sooner'
        add('MATCH: x world pvp_tomb', '   GAME: Clash, teams: 2, to 10000 points', '   GAME: phase 3 (PLAY)'); assert not s.rounds and s.overtime(time.time()) is None and fin(b, r + 119, here) is None
    finally: squad.logs, player.R = keep
for world in ('pvp_moonbase', 'pvp_marsbattle', 'pvp_cosmobattle'):      # Combined Arms: what one drives is there from the start and comes back
    g, said, log = play('Combined Arms', world); n = match.named(g.recs, world); a, p = n['interceptors_init[1]'], n['pikes_init[3]']
    assert len(g.rides) == (9 if world == 'pvp_moonbase' else 8) and there(g, a) and struct.unpack_from('<I', g.values[p][0][1], 4)[0] == 3 and not g.placed.get(n['pikes_respawn[3]']); packed(g)
    g.wrecked(a); g.wrecked(p); g.rides_due(); assert not said and len(g.wrecks) == 2
    for w in g.wrecks: w[0] -= 25
    g.rides_due(); g.rides_due(); assert [x[0] for x in said] == [697]
    for w in g.wrecks: w[0] -= 30
    g.rides_due(); assert [x[0] for x in said] == [697, 645, 1668] and there(g, n['pikes_respawn[3]']) and n['pikes_respawn[3]'] in g.rides; g.wrecks[0][0] = 0; g.rides_due(); assert said[-1][0] == 2063 and not g.wrecks
g, said, log = play('Control', 'pvp_moonbase'); assert not g.rides
print('bots test: pass')
import collections, types
cell = lambda p: types.SimpleNamespace(p=p); b = types.SimpleNamespace(crates=types.SimpleNamespace(spark=lambda n: ((0, 0, 0), 'take')), n=1, no={}, count=collections.Counter(), g=types.SimpleNamespace(cells={5: cell((1, 0, 0)), 6: cell((9, 0, 0))}, good={5, 6}, near=lambda p, r: 5))
assert player.Player.rifting(b, 10, (8, 0, 0)) == ((0, 0, 0), 5, 'take'); b.g.good = {6}; assert player.Player.rifting(b, 10, (8, 0, 0)) is None and b.no; assert player.Player.rifting(b, 11, (8, 0, 0)) is None
m = dict(all={'rift': 2, 'runner stopped': 1, 'own runner': 3, 'crest': 6, 'credit': 4}, most={}, won=False, mode='Rift', kills=9)
assert [jobs.goal(n, x, m) for n, x in (('Rift Ignited', 'Ignite the enemy Rift.'), ('Runner Stopped', 'Stop an opposing Runner in a Rift match.'), ('Kills with Active Runner', 'Defeat opposing Guardians while your team has an active Runner in the Rift playlist.'))] == [2, 1, 3]
assert jobs.goal('Kill Credits', 'Defeat opposing Guardians and collect their Crests, or have an ally collect them.', {**m, 'mode': 'Supremacy'}) == 4; print('bounties test: pass')
