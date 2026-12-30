"""The rules of the Crucible beside gametest.py, without the game: who runs the map's things when somebody leaves, scores that stay, reviving by mode, the scoreboard, helpers, mercy, doors, status lines. crucibletest.py [WHICH ..]"""
import os, struct, sys, time; sys.path.insert(0, 'server'); os.environ.pop('D1_MATCH', None)
import match, host, schema
class Talk:
    over = False
    def __init__(s): s.sent = []
    def log(s, *a): print(*a) if '-v' in sys.argv else None
    def send(s, p): s.sent.append(p)
class M: options = {}; region = 0; mode = 410; index = 0; expected = []; world = host.WORLDS['pvp_anomaly']
def console(k): h = host.Host(Talk()); h.match = M; h.join = bytearray(0x100); h.join[0x10:0x18] = bytes([k] * 8); h.join[0x20:0x28] = bytes([k + 64] * 8); h.join[0x28:0x30] = bytes([k + 16] * 8); return h
def game(name='Clash', people=0, world='pvp_anomaly', **over):
    """A match with so many people in it, by the way real ones come: they sit, load, and play."""
    log = []; g = match.Game(host.records(world, 0), 1, {**match.rules(name, {}), **over}, lambda *a: (log.append(' '.join(map(str, a))), print(*a) if '-v' in sys.argv else None), world); g.lines = log; l = []
    for n in range(people): h = console(1 + n); h.game = g; g.sit(h); l.append(h)
    for h in l: h.playing = True; h.loaded = time.time()
    if people: g.phase = match.COUNTDOWN; g.go(match.PLAY); g.here = set(range(people))
    return g, l
def grant(g, h):
    """The number of the grant in this console's next message, or None."""
    h.last = 0; p = g.message(h); r = schema.Reader(p); r.take(8)
    if not r.take(1): return None
    assert r.take(65) and r.take(1); m = bytearray(schema.SIZE[0x80800CF7][0]); schema.walk(0x80800CF7, m, 0, r, set()); i = 4 + 12 * 64; assert m[i:i+8] == h.join[0x10:0x18], 'to somebody else'; return struct.unpack_from('<H', m, i + 8)[0]
def says(h, g, k, there):
    """This console reports of a crate: there or not."""
    w = schema.Writer(); w.put(0, 1); w.put(g.__dict__.get('gen', 0), 8); w.put(0, 1); m = bytearray(schema.SIZE[0x80800387][0]); m[0] = g.placed[k] & 255; m[4] = there; w.put(1, 1); schema.into(w, 0x808004B1, struct.pack('<IBxh', *k)); w.put(1, 1); schema.into(w, 0x80800387, m); w.put(0, 32); w.put(0, 1); g.sense(h, w.out())
TESTS = {}
def test(f): TESTS[f.__name__] = f; return f

@test
def holder():
    """Seat 0 leaves in the middle of the match: the crates go on, by one console alone, and it stays so when seat 0 is back."""
    g, (a, b, c) = game('Clash', 3); assert grant(g, a) is None and [g.message(h) for h in (b, c)]; k, k2 = g.special[:2]
    for x in (k, k2): g.due[x] = 0
    g.crates_due(); [says(a, g, x, 1) for x in (k, k2)]; says(a, g, k, 0); assert k in g.due and k not in g.standing, 'taken'
    g.leave(a); assert g.values[k][0][1][8] == 0 and g.values[k2][0][1][8] == 1, 'the empty crate is not handed over'
    w = grant(g, b); assert w and w != 1, f'seat 1 gets them, with a word it does not know: {w}'; assert grant(g, c) is None and grant(g, b) is None, 'once, and nobody else'
    g.due = {k: 0}; g.crates_due(); assert g.values[k][0][1][8]; says(b, g, k, 1); says(b, g, k, 0); assert k in g.due, 'and its word counts'
    a.playing = False; g.sit(a); assert a.seat == 0; a.playing = True; assert grant(g, a) is None and g.message(b); m = b.members(); assert m[0x5020:0x5028] == b.join[0x10:0x18], 'who hosts the fight'
    g.due = {}; g.standing.add(k); says(a, g, k, 1); says(a, g, k, 0); assert k not in g.due, 'seat 0 is not asked any more'
    g.leave(b); assert g.holder == 0 and grant(g, a) not in (None, 1, w); g.leave(a); assert g.holder == 2 and grant(g, c)
    g, (a, b) = game('Clash', 2); b.playing = False; g.leave(a); assert g.holder == 1 and grant(g, b) and grant(g, b), 'still loading: with every list'
    g, (a, b, c, d) = game('Control', 4); z = g.zones; g.owner = {z[0]: 1}; n = [g.placed[k] for k in z]; g.leave(a); assert [g.placed[k] for k in z] == [x + 1 for x in n], 'flags are made anew, or nobody counts who stands there'
    v = g.values[z[0]][0][1]; assert v[8] and struct.unpack_from('<I', v, 0x20)[0] == 2 and struct.unpack_from('<I', v, 0x70)[0] == 0x808014E4 and v[0x80] == match.TEAM0 + 1, 'and stay whose they were'
    assert struct.unpack_from('<I', g.values[z[1]][0][1], 0x20)[0] == 1 and g.owner == {z[0]: 1}
    p = dict(g.points); names = lambda g, h, what, *who: g.heard(h, what, b'x', b'\1' + b''.join(b'\7\7' + bytes(x.join[0x28:0x30]) for x in (h, *who)) + b'\7'); names(g, b, ['pvp_dominion_zone_captured', 'pvp_zone_captured_a']); assert g.owner == {z[0]: 1} and g.points == p, 'a flag made with an owner says it was taken, by nobody'; names(g, b, ['pvp_dominion_zone_captured', 'pvp_zone_captured_a'], c); assert g.owner == {z[0]: 0}
@test
def back():
    """Somebody drops out and comes back: their numbers are still theirs; a stranger in the seat begins at nothing."""
    g, (a, b, c) = game('Clash', 3); g.stats[1].update(score=700, kills=6, deaths=2); g.points[1] = 700; g.did([1], 'zone'); g.down = {1}; mine = dict(g.stats[1])
    g.leave(b); g.sit(b); assert b.seat == 1 and g.stats[1] == mine and g.points == {0: 0, 1: 700}, (b.seat, g.stats[1], g.points); assert g.tallies[1]['all']['zone'] == 1 and 1 not in g.here and 1 not in g.down
    g.leave(b); d = console(9); g.held.clear(); g.sit(d); assert d.seat == 1 and g.stats[1]['kills'] == 0 and 1 not in g.tallies, 'a stranger'; assert g.points[1] == 700, "the team's points stay"
    g.sit(b); assert b.seat == 3 and b.team == 1 and g.stats[3] == mine and g.tallies[3]['all']['zone'] == 1, ('another seat, the same team', b.seat, g.stats[b.seat]); assert g.stats[1]['kills'] == 0
    g.leave(a); g.held.clear(); g.hold([bytes(a.join[0x10:0x38])]); assert list(g.held) == [0]
    g, (a, b, c) = game('Rumble', 3); g.stats[1].update(score=400, kills=4); g.points[1] = 400; g.leave(b); g.held.clear(); d = console(9); g.sit(d); assert g.points[1] == 0, 'Rumble: the points are the person\'s'; g.sit(b); assert g.points[b.team] == 400 and g.stats[b.seat]['kills'] == 4
    g, l = game('Elimination', 4); g.stats[2].update(kills=3, before=dict(kills=2, deaths=0, revives=0)); g.leave(l[2]); g.sit(l[2]); assert g.stats[2]['before']['kills'] == 2; g.score(); [schema.encode(*v) for v, _ in g.values.values()]
    g, l = game('Trials of Osiris', 6); l[0].team, l[3].team = 1, 0; g.leave(l[0]); g.held.clear(); g.sit(l[0]); assert l[0].seat == 0, ('six people, six seats', l[0].seat)
@test
def reviving():
    """Bots help each other up where the game lets one (Skirmish, Doubles, Salvage, Elimination, Trials) and nowhere else, whatever they are told to think of."""
    sys.path.insert(0, 'tools'); keep = sys.argv; sys.argv = ['player.py']; import types, player, squad, wits; sys.argv = keep
    c = player.Crates([2]); c.now = 'x'; T = types.SimpleNamespace(falls={3: [1, 2]}, help={})
    def ask(mode, wits_, t=6, rounds=None):
        c.what['x'] = mode.encode(); c.how['x'] = (any(w in mode for w in ('Elimination', 'Trials', 'Crimson')), 0); p = types.SimpleNamespace(crates=c, w=wits_, known=lambda: [], hp=2); return player.Player.worth_it(p, 100 + t, (0, 0, 0), 3, 100, (4, 0, 0), T, {})
    for m in ('Skirmish', 'Doubles', 'Salvage', 'Inferno Skirmish', 'Freelance Salvage', 'Elimination', 'Trials of Osiris', 'Crimson Doubles'): assert ask(m, set()) and ask(m, {'rescue'}, 15), m
    for m in ('Clash', 'Control', 'Rumble', 'Rift', 'Zone Control', 'Supremacy', 'Mayhem Clash', 'Combined Arms', 'Iron Banner Clash', 'Inferno Control'): assert not ask(m, set(), 9) and not ask(m, {'rescue'}, 9), m
    assert ask('Skirmish', {'rescue'}, 6) and not ask('Elimination', {'rescue'}, 6), 'in Skirmish the second wait is as long as the first'
    p = types.SimpleNamespace(alone=False, crates=c, fell_at=100, sides={0: T}, team=0, num=3); w = lambda t: player.Player.awaits(p, 100 + t); T.help[3] = (2, 107, 5); c.what['x'] = b'Skirmish'; c.how['x'] = (False, 0); assert w(7) and not w(10.5) and not w(9), 'waits for the one who comes'
    c.what['x'] = b'Clash'; assert not w(7); T.help[3] = (2, 107, 40); c.what['x'] = b'Skirmish'; assert not w(7), 'too far away'
def row(g, n):
    """A seat's numbers on the board, and its team's."""
    v = g.values[g.board][0][1]; i = sorted(g.seats).index(n); at = 0x10 + 0x4A0 * i; a = struct.unpack_from('<i', v, at + 12)[0]; t = 0x4A14 + 56 * sorted(g.points).index(g.seats[n].team); b = struct.unpack_from('<i', v, t + 4)[0]
    schema.encode(*g.values[g.board][0]); return struct.unpack_from(f'<{a}f', v, at + 16), struct.unpack_from(f'<{b}f', v, t + 8)
def names(g, h, what, *who): g.heard(h, what, b'x', b'\1' + b''.join(b'\7\7' + bytes(x.join[0x28:0x30]) for x in (h, *who)) + b'\7')
@test
def board():
    """The columns that belong to one mode alone have their numbers."""
    g, (a, b) = game('Clash', 2); p, t = row(g, 0); assert len(p) == 40 and len(t) == 3
    g, (a, b) = game('Control', 2); names(g, a, ['pvp_dominion_zone_captured', 'pvp_zone_captured_a'], b); names(g, a, ['pvp_dominion_zone_captured', 'pvp_zone_captured_b'], b); g.score(); p, t = row(g, 1); assert p[40] == 2 and t[3] == 2 and row(g, 0)[0][40] == 0 and p[20] == g.stats[1]['score']
    g, (a, b) = game('Zone Control', 2); names(g, a, ['pvp_dominion_zone_captured', 'pvp_zone_captured_c'], b); p, t = row(g, 1); assert p[38] == 1 and t[1] == 1 and len(t) == 3
    g, l = game('Skirmish', 4); names(g, l[0], ['resurrection_ally'], l[2]); p, t = row(g, 2); assert p[40] == 1 and row(g, 0)[0][40] == 0, 'the helper has it'
    g, (a, b) = game('Salvage', 2); g.salvage(); g.dig['at'] = 0; g.salvage(); names(g, a, ['pvp_salvage_zone_captured'], b); names(g, a, ['pvp_salvage_probe_canceled'], a); g.dig['at'] = 0; g.salvage(); names(g, a, ['pvp_salvage_zone_captured'], a); g.dig['at'] = 0; g.salvage(); assert row(g, 1)[0][40:42] == (1, 0) and row(g, 0)[0][40:42] == (1, 1) and row(g, 0)[1][3] == 1 and row(g, 1)[1][3] == 0
    g, (a, b) = game('Supremacy', 2); g.crest(a, [match.CREST]); g.crest(a, [match.CREST_SAVED]); assert row(g, 0)[0][40:42] == (1, 1)
    g, (a, b) = game('Rift', 2, 'pvp_rooftops'); assert g.spark; g.spark.update(step='there'); names(g, a, [match.HELD]); assert row(g, 0)[0][40:42] == (0, 1); names(g, a, [match.DUNKS[0]]); p, t = row(g, 0); assert p[40:42] == (1, 1) and t[3:5] == (1, 1)
    g, l = game('Elimination', 4); assert len(row(g, 0)[0]) == 47 and len(row(g, 0)[1]) == 12
def killed(killer, victim, *near):
    """The event of a kill as a console sends it: the body in its own layout, near: (role, console)."""
    m = bytearray(schema.SIZE[0x80803021][0]); who = lambda o, h: m.__setitem__(slice(o, o + 8), bytes(h.join[0x28:0x30])); killer and who(0x74, killer); who(0xA4, victim); struct.pack_into('<i', m, 0xC0, len(near))
    for i, (role, h) in enumerate(near): m[0xC8 + 56 * i] = role; who(0xD0 + 56 * i, h)
    b = schema.encode(0x80803021, m); v = bytearray(716); struct.pack_into('<I', v, 0xD4, len(b)); v[0xD8:0xD8+len(b)] = b; return v
@test
def helpers():
    """Only who hit the fallen one has an assist, not who stood near; and a fall is nobody's kill."""
    K = ['any_kill', 'kill', 'player_died']; g, l = game('Clash', 8); g.heard(l[1], K + ['assist_damage'], killed(l[0], l[1], (2, l[2]), (0, l[4]), (3, l[6]), (3, l[3])), b'')
    assert g.stats[0]['kills'] == 1 and g.stats[1]['deaths'] == 1 and [n for n, x in g.stats.items() if x['assists']] == [4], g.stats; assert g.points == {0: 150, 1: 0}, g.points
    g, l = game('Clash', 4); g.heard(l[1], K, killed(l[0], l[1], (2, l[2])), b''); assert g.points == {0: 100, 1: 0}
    g, l = game('Clash', 4); g.heard(l[1], ['any_kill', 'architect_kill', 'player_died'], killed(None, l[1], (3, l[0]), (3, l[2])), b''); assert any('seat 1 died by their own hand' in x for x in g.lines) and g.points == {0: 0, 1: 0} and g.stats[1]['deaths'] == 1, 'the map killed him'
    g, l = game('Clash', 3); raw = b'\1' + b''.join(b'\7\7' + bytes(x.join[0x28:0x30]) for x in (l[1], l[0], l[1])) + b'\7'; g.heard(l[1], K, bytearray(716), raw); assert g.stats[0]['kills'] == 1, 'what cannot be read is searched through as before'
@test
def mercy():
    """When a match is lost: 60 to 20 % of the points, in Supremacy 50 to 16 %."""
    def lost(mode, a, b): g, _ = game(mode, 2); g.points = {0: a, 1: b}; g.nearly(); return bool(g.told.get('mercy'))
    assert lost('Supremacy', 75, 24) and not lost('Supremacy', 75, 25) and not lost('Supremacy', 74, 0), 'to 150'
    assert lost('Clash', 6000, 2000) and not lost('Clash', 5900, 0) and not lost('Clash', 6000, 2001)
@test
def status():
    """Who has the objective, in Salvage and Rift."""
    def line(g): v = g.values[g.board][0][1]; schema.encode(*g.values[g.board][0]); n = struct.unpack_from('<i', v, 0x4D18)[0]; return [(struct.unpack_from('<I', v, 0x4D1C + 16 * i)[0], bytes(v[0x4D20 + 16 * i:0x4D28 + 16 * i]), struct.unpack_from('<b', v, 0x4D28 + 16 * i)[0]) for i in range(n)]
    g, (a, b) = game('Salvage', 2); g.salvage(); g.dig['at'] = 0; g.salvage(); g.score(); assert line(g) == []; names(g, a, ['pvp_salvage_zone_captured'], b); assert line(g) == [], 'no such line in any match of 2016'; names(g, a, ['pvp_salvage_probe_canceled'], a); assert line(g) == []
    g.dig['at'] = 0; g.salvage(); names(g, a, ['pvp_salvage_zone_captured'], a); g.dig['at'] = 0; g.salvage(); assert line(g) == []
    g, (a, b) = game('Rift', 2, 'pvp_rooftops'); g.spark.update(step='there'); names(g, b, [match.HELD]); g.spark['lost'] = 0; g.carry(); assert line(g) == [], 'the Spark is lost'
    g, (a, b) = game('Rift', 2, 'pvp_rooftops'); g.spark.update(step='there'); names(g, b, [match.HELD]); assert g.spark['step'] == 'held' and line(g) == []; names(g, b, [match.DUNKS[0]]); assert line(g) == []
    g, _ = game('Clash', 2); g.score(); assert line(g) == []
@test
def through():
    """The relic is salvaged when the probe says so: its clock stands still while somebody is disabling it."""
    def set_up(): g, (a, b) = game('Salvage', 2); g.salvage(); g.dig['at'] = 0; g.salvage(); names(g, a, ['pvp_salvage_zone_captured'], a); return g, a
    g, a = set_up(); g.dig['at'] = time.time() - 1; g.salvage(); assert g.dig['step'] == 'probe', 'its clock was held up'; names(g, a, ['pvp_salvage_probe_complete'], a); g.salvage(); assert g.dig['step'] == 'wait'
    g, a = set_up(); names(g, a, ['pvp_salvage_probe_complete'], a); g.salvage(); assert g.dig['step'] == 'probe', 'a console with 30 s'; g.dig['at'] = time.time() - 1; g.salvage(); assert g.dig['step'] == 'wait'
    g, a = set_up(); g.dig['at'] = time.time() - g.HELD_UP - 1; g.salvage(); assert g.dig['step'] == 'wait', 'nobody told'
    for n in range(3):      # any console may be the one that tells, and only one does: seats 3, 5 and 1 told of the probes while seat 0 ran the map and said nothing (shoot-170205 and shoot-174416, 29 Dec 2026). Believed only from the holder, each of these relics came 30 s late
        g, h = game('Salvage', 3); g.salvage(); g.dig['at'] = 0; g.salvage(); names(g, h[0], ['pvp_salvage_zone_captured'], h[1]); g.dig['at'] = time.time() - 1; names(g, h[n], ['pvp_salvage_probe_complete'], h[n]); g.salvage(); assert g.holder == 0 and g.dig['step'] == 'wait', f'seat {n} tells'
    def left(who, n=3):      # somebody leaves when the probe has 5 s to go
        g, h = game('Salvage', n); g.salvage(); g.dig['at'] = 0; g.salvage(); names(g, h[0], ['pvp_salvage_zone_captured'], h[1]); g.dig['at'] = time.time() + 5; k = g.placed[g.dig['probe']]; g.leave(h[who]); g.salvage(); return g, h, g.placed[g.dig['probe']] - k
    g, h, again = left(1); assert not again and g.dig['at'] < time.time() + 6, 'whoever took it leaves: the same probe goes on'
    names(g, h[0], ['pvp_salvage_probe_complete'], h[1]); g.salvage(); assert g.dig['step'] == 'probe' and g.dig['said'], 'told, though the one it speaks of has left'; g.dig['at'] = time.time() - 1; g.salvage(); assert g.dig['step'] == 'wait'
    g, h, again = left(0); assert g.holder == 1 and again == 1 and 44 < g.dig['at'] - time.time() < 46, 'the console that runs it leaves: a new probe, a new clock'
    g.dig['at'] = time.time() - g.HELD_UP + 2; g.salvage(); assert g.dig['step'] == 'probe'; g.dig['at'] -= 3; g.salvage(); assert g.dig['step'] == 'wait' and g.relics == {g.dig['team']: 1}, 'and if that one never tells either, it is over all the same, once'
@test
def panel():
    """The panel at the upper left: the record "hud", exactly as the game wants it for Salvage and Rift."""
    def read(g):
        tag, v = g.values[g.hud][0]; schema.encode(tag, v); assert tag == 0x808023BA and len(v) == 128 and schema.decode(tag, schema.encode(tag, v))[0] == bytes(v), 'comes out as it went in'
        n, m = struct.unpack_from('<i', v, 4)[0], struct.unpack_from('<i', v, 0x48)[0]; return [struct.unpack_from('<If', v, 8 + 8 * i) for i in range(n)], [struct.unpack_from('<IIbxh', v, 0x4C + 12 * i) for i in range(m)]
    none = (match.EMPTY, -1, -1); g, (a, b) = game('Salvage', 2); assert g.hud[1] == 8; zone, probe = g.dig['capture_zone'], g.dig['probe']
    both = [(0x4A1C42D6, *zone), (0x1EB385B5, *probe)]; show = lambda: (g.panel(), read(g))[1]; assert show() == ([(0xDA0B1813, 0)], both), 'nothing yet'
    g.salvage(); g.dig['at'] = 0; g.salvage(); assert show()[1] == both, 'a relic to take'
    names(g, a, ['pvp_salvage_zone_captured'], a); assert show()[1] == both, 'the probe works'; k = g.changed; g.panel(); assert g.changed == k, 'said once'
    names(g, b, ['pvp_salvage_probe_canceled'], b); assert show()[0] == [(0xDA0B1813, 2)] and show()[1] == both; g.outcome = (2, 0); assert show()[0] == [(0xDA0B1813, 0)], 'after a while nothing'
    g, (a, b) = game('Rift', 2, 'pvp_rooftops'); show = lambda: (g.panel(), read(g))[1]; g.spark.update(step='there'); assert show()[1] == [(0xFDED3C08, *none), (0x1FA31381, *g.spark['flag'])]
    names(g, b, [match.HELD]); g.spark['gained'] = 3; n, t = show(); assert n == [(0x34F78D5B, 4), (0x22F8282B, 3), (0xABFAC328, 0)] and t == [(0xFDED3C08, *g.players[g.spark['runner']]), (0x1FA31381, *none)]
    names(g, b, [match.DUNKS[0]]); assert show()[0][2] == (0xABFAC328, 1); g, _ = game('Control', 2); g.panel(); assert g.hud not in g.values, 'Control needs none'
    for name in ('Salvage', 'Rift'):      # a whole match by its own clock, with the look round the map before it
        g, _ = game(name, 2, 'pvp_rooftops'); g.phase = match.PREGAME; g.ended = g.toured = time.time() - 99; g.tick(); assert g.hud in g.values
        for p in (match.COUNTDOWN, match.PLAY, match.RESULTS, match.POSTGAME): g.go(p); g.tick(); g.tick(); read(g)
@test
def films():
    """No film is on once play has begun, however short the countdown: one that stays on covers the whole match in black."""
    for name in ("Clash", "Control", "Trials of Osiris", "Rumble"):
        g, _ = game(name, 2, "pvp_rooftops", countdown=4); g.phase = match.PREGAME; g.go(match.COUNTDOWN); assert g.showing, (name, "the line-up runs"); g.go(match.PLAY); assert not g.showing, (name, g.showing)
@test
def neutral():
    """An enemy flag that is down is nobody's until somebody takes it, and is paid once."""
    g, (a, b) = game('Control', 2); names(g, a, ['pvp_dominion_zone_captured', 'pvp_zone_captured_b'], b); assert g.points == {0: 0, 1: 75} and g.held_bonus(1) == 50
    names(g, a, ['0x712f1e9c', '0xd7c4ad9b'], a); assert g.points == {0: 25, 1: 75} and g.held_bonus(1) == 0 and not g.owner, (g.points, g.owner); names(g, a, ['0x712f1e9c', '0xd7c4ad9b'], a); assert g.points[0] == 25, 'once'
    names(g, a, ['pvp_dominion_zone_captured', 'pvp_zone_captured_b'], a); assert g.points == {0: 100, 1: 75} and g.stats[0]['score'] == 100 and row(g, 0)[1][3] == 1
    names(g, a, ['pvp_dominion_zone_captured', 'pvp_zone_captured_b'], b); assert g.points[1] == 175, 'never told that it was down: both at the capture, as before'
    said = []; g, (a, b) = game('Zone Control', 2); g.popup = lambda n, what, p: said.append((n, what, p)); [names(g, a, ['pvp_dominion_zone_captured', 'pvp_zone_captured_' + x], b) for x in 'abc']; assert g.points[1] == 0; names(g, a, ['0xd7c4ad98'], a); g.holding(); assert (1, 'held 2', 20) in said and g.points[1] == 20 and None not in g.points
@test
def own_way():
    """A Warlock's own return, if the console says so itself: one line, at once; and still one if it does not."""
    ev = ['ability_resurrection', 'player_resurrected', '0xdf80a7d2']; told = []; g, l = game('Trials of Osiris', 4); g.step = (0, 0); g.tell = lambda n, seat=None, team=None, to=None, **k: told.append((n, seat, sorted(to or []))); g.down = {2}
    g.heard(l[2], ev, bytearray(716), b''); assert told == [(match.COMEBACK, 2, [1, 2, 3])] and 2 not in g.down, told; time.sleep(1.8); assert len(told) == 1, told
    g.down = {3}; g.helped = {}; g.heard(l[3], ['player_resurrected'], bytearray(716), b''); assert len(told) == 1; time.sleep(1.8); assert told[1:] == [(match.COMEBACK, 3, [0, 2, 3])], told
    told.clear(); g, l = game('Clash', 4); g.tell = lambda n, **k: told.append(n); g.heard(l[2], ev, bytearray(716), b''); assert match.COMEBACK not in told
@test
def left():
    """A grenade of somebody who has just left still kills: the kill is their team's, and theirs when they come back; it is nobody's own hand."""
    K = ['any_kill', 'kill', 'player_died', '0x2454d47c']; g, l = game('Clash', 4); g.stats[0].update(score=200, kills=2); g.points[0] = 200; g.leave(l[0]); g.heard(l[1], K + ['assist_damage'], killed(l[0], l[1], (0, l[2])), b'')
    assert g.points == {0: 360, 1: 0} and g.stats[1]['deaths'] == 1 and g.stats[2]['assists'] == 1 and 1 in g.down, (g.points, g.stats); assert any('seat 1 was killed by somebody who has left' in x for x in g.lines) and not any('own hand' in x for x in g.lines)
    g.sit(l[0]); assert l[0].seat == 0 and g.stats[0]['kills'] == 3 and g.stats[0]['score'] == 310 and g.points[0] == 360, (l[0].seat, g.stats[0], g.points)
    g, l = game('Rumble', 3); g.points[0] = 100; g.leave(l[0]); g.heard(l[1], K, killed(l[0], l[1]), b''); assert g.points[l[1].team] == 0 and g.points[l[2].team] == 0; g.sit(l[0]); assert g.points[l[0].team] == 210 and g.stats[l[0].seat]['kills'] == 1
    g, l = game('Trials of Osiris', 6); g.leave(l[0]); g.heard(l[1], K, killed(l[0], l[1]), b''); assert g.points == {0: 0, 1: 0} and 1 in g.down, 'rounds: a kill is no point'
    g, l = game('Clash', 4); g.leave(l[0]); g.heard(l[1], ['any_kill', 'architect_kill', 'player_died'], killed(None, l[1]), b''); assert any('own hand' in x for x in g.lines) and g.points[0] == 0, 'the map itself is still nobody'
@test
def vehicles():
    """Combined Arms: a kill from an Interceptor says so and pays for it; an Interceptor destroyed is points for whoever did it and nobody's death. In Control, and for one's own side's or an empty one, nothing."""
    K = ['any_kill', 'kill', '0xcb08aead']; shown = []; g, l = game('Combined Arms', 4, 'pvp_moonbase'); g.popup = lambda n, w, p: shown.append((n, w, p)); g.stats[3]['score'] = 1
    g.heard(l[1], K + ['player_died', '0x99c3462b', '0x843b2e0a'], killed(l[0], l[1]), b''); assert shown == [(0, 'kill', 100), (0, 'interceptor_kill', 75)] and g.points == {0: 175, 1: 1} or g.points == {0: 175, 1: 0}, (shown, g.points)
    shown.clear(); d = g.stats[1]['deaths']; was = dict(g.points); boom = lambda *n, by=l[0], at=l[3], teller=l[3]: g.heard(teller, K + list(n), killed(by, at), b''); boom('enemy_vehicle_kill', '0x96fac9ae', '0x83c6a9a1'); boom('enemy_vehicle_kill', '0x96fac9ae', '0x83c6a9a1', teller=l[0])
    assert shown == [(0, 'interceptor_destroyed', 100)] and g.points[0] == was[0] + 100 and g.stats[3]['deaths'] == 0 and g.stats[1]['deaths'] == d and g.stats[0]['kills'] == 1 and 3 not in g.down, (shown, g.points, g.stats)
    boom('0x492624fd'); boom('0x6be01a6c', '0x83c6a9a1'); boom('0x937a2d61'); boom('0x83c6a9a1'); assert [x[1:] for x in shown[1:]] == [('pike_destroyed', 75), ('turret_destroyed', 50), ('sparrow_destroyed', 5), ('vehicle_destroyed', 50)], shown
    n = len(shown); boom('0x492624fd', 'friendly_vehicle_kill', by=l[2]); boom('0x492624fd', 'neutral_vehicle_kill', by=l[2]); boom('0x492624fd', by=l[2], at=l[0]); boom('0x492624fd', by=None); assert len(shown) == n
    g, l = game('Control', 4); g.heard(l[1], K + ['player_died', '0xfca7c56c'], killed(l[0], l[1]), b''); assert g.points[0] == 100; g.heard(l[3], K + ['0x492624fd'], killed(l[0], l[3]), b''); assert g.points[0] == 100 and g.stats[3]['deaths'] == 0
    P = match.popups(); assert all(w in P for w, _ in match.Game.DRIVING + match.Game.DESTROYED) and all(e in match.INCIDENTS.values() for _, e in match.Game.DRIVING + match.Game.DESTROYED)
@test
def runner():
    """Rift: who shoots the one who shoots at the runner has 50 for it."""
    names = lambda g, h, what, *who: g.heard(h, what, bytearray(716), b'\1' + b''.join(b'\7\7' + bytes(x.join[0x28:0x30]) for x in (h, *who, h)) + b'\7'); K = ['any_kill', 'kill', 'player_died', '0xcb08aead', '0x43ae7f2f']
    g, l = game('Rift', 6, 'pvp_rooftops'); shown = []; g.popup = lambda n, w, p: p and shown.append((n, w, p)); names(g, l[0], ['rescue'], l[2]); assert not shown, 'nobody carries it'
    g.spark.update(step='there'); names(g, l[0], [match.HELD]); shown.clear(); was = g.points[0]; names(g, l[2], ['rescue'], l[4]); names(g, l[0], ['rescue'], l[1]); assert not shown, 'another one was defended, or by an enemy'
    names(g, l[0], ['rescue', '0xd7b9cac9'], l[2]); assert shown == [(2, 'runner_defense', 50)] and g.points[0] == was + 50 and g.stats[2]['score'] == 50, (shown, g.points)
@test
def maps_of_trials():
    """Last Exit until Friday, 1 January 2027, noon here; then The Burning Shrine for a week, Last Exit for a week; then the usual one."""
    import calendar, host; noon = lambda d: calendar.timegm((2027, 1, d, 11, 0, 0)); at = lambda t: host.pool('Trials of Osiris', t)
    assert [at(noon(1) - 60), at(noon(1)), at(noon(1) + 60)] == [[376], [141], [141]]; assert host.ACTIVITIES[141]["world"] == "pvp_vex_tube"; assert [at(noon(8) - 60), at(noon(8) + 60), at(noon(15) - 60), at(noon(15) + 60)] == [[141], [376], [376], [140]], [at(noon(d) + x) for d in (8, 15) for x in (-60, 60)]
    assert host.ACTIVITIES[376]['world'] == 'pvp_subway' and at(noon(8)) == [376] and at(noon(15)) == [140] and 376 not in host.pool('Clash', noon(9)), 'only the Trials go there'
if __name__ == '__main__':
    bad = 0
    for n, f in TESTS.items():
        if [x for x in sys.argv[1:] if x[0] != '-'] and n not in sys.argv: continue
        try: f(); print(f'{n}: pass')
        except Exception as e: bad += 1; import traceback; print(f'{n}: FAIL {e!r}'); '-v' in sys.argv and traceback.print_exc() or print('   ', traceback.format_exc().strip().splitlines()[-3].strip(), traceback.format_exc().strip().splitlines()[-2].strip()[:200])
    print('crucible test:', 'pass' if not bad else f'FAIL, {bad}'); sys.exit(bad)
