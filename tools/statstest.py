# SPDX-License-Identifier: GPL-2.0-or-later
"""The page STATS (server/stats.py), without the game: what is counted and for whom, people apart from bots, a match held here and one held by a star, leaving, two characters, a broken file, the past out of a log. statstest.py [WHICH ..]"""
import os, sys, tempfile, time
D = tempfile.mkdtemp(); os.environ.update(D1_USER=D, D1_ME='7', D1_PARTY='1', D1_CAREER='0'); [os.environ.pop(k, 0) for k in ('D1_MATCH', 'D1_NO_GAME', 'D1_BOTS', 'D1_NET', 'D1_WITH', 'D1_ALONE', 'STAND_IN')]
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path[:0] = [os.path.join(R, 'server'), os.path.join(R, 'tools')]
import career, host, json, match, near, schema, stats, struct
from crucibletest import Talk, killed
near.others = lambda path, wait=1.0: SENT.append(path) or iter(()); SENT = []; LOG = []; K = ['any_kill', 'kill', 'player_died']; TESTS = {}
def log(*a): LOG.append(' '.join(map(str, a))); '-v' in sys.argv and print(*a)
def test(f): TESTS[f.__name__] = f; return f
class Asked: mode, index, side, options = 343, 131, 6, {}
class Look:
    """Our game: two characters."""
    slots, at, cls = [dict(id=5), dict(id=6)], 0, lambda s: ('titan', 'hunter')[s.at]
class Game: player = Look(); home = True; over = False
career.finish = lambda *a: None      # rewards are careertest.py's; here only the book
import jobs; jobs.live = lambda *a: False; career.track = lambda *a: None
near.game = lambda: Game
def fresh():
    settle()
    for i in range(100):      # a page may still be on its way to the disk (a slow PC, 31 Dec 2026): only then again
        settle()
        try: [os.remove(os.path.join(D, f)) for f in os.listdir(D)]; break
        except (PermissionError, FileNotFoundError):
            if i == 99: raise
            time.sleep(.05)
    stats.BOOK.clear(); SENT.clear(); LOG.clear(); near.COUNTED.clear(); near.HELD.clear(); Game.player.at = 0
def settle():
    time.sleep(.15)
    for _ in range(1000):
        if not any('(write)' in t.name or 'lambda' in t.name or '(tell)' in t.name for t in __import__('threading').enumerate()): return
        time.sleep(.02)
def console(c):
    """Copy c of the game: 7 are we, 2 to 6 are bots, 8 and 9 people."""
    h = host.Host(Talk()); h.match = Asked; h.join = bytearray(0x100); h.join[0x10:0x18] = bytes([c] * 8); h.join[0x20:0x28] = (near.ACCOUNT + (c - 1 << 32)).to_bytes(8, 'little'); h.join[0x28:0x30] = bytes([c + 16] * 8); return h
def game(who, mode='Clash', began=60):
    world = 'pvp_anomaly'; g = match.Game(host.records(world, 0), 1, match.rules(mode, {}), log, world); g.asked = Asked; l = []
    for c in who: h = console(c); h.game = g; g.sit(h); l.append(h)
    for h in l: h.playing = True; h.loaded = time.time()
    g.phase = match.PLAY; g.began = time.time() - began; return g, l
def kill(g, a, b, *more, names=(), near_=()): g.__dict__.setdefault('fell', {}).clear(); g.heard(b, [*K, *names, *more], killed(a, b, *near_), b'')
def fall(g, b): g.__dict__.setdefault('fell', {}).clear(); g.heard(b, ['any_kill', 'architect_kill', 'player_died'], killed(None, b), b'')
def letter(g): return career.letter(g, career.sheet(g) or {})
def book(): settle(); stats.BOOK.clear(); return list(stats.read(log)['matches'].values())
def page():
    settle(); r = dict(sum={}, match=[], mode=[], who=[])
    with open(os.path.join(D, 'stats.txt'), encoding='utf-8') as f:
        for l in f.read().splitlines():
            w = l.split('\t')
            if w[0] == 'sum': r['sum'][tuple(map(int, w[1:4]))] = w[4:]
            elif w[0] in r: r[w[0]].append(w[1:])
    return r
def is_(what, x, y): assert x == y, f'{what}: {x}, not {y}'

@test
def people_and_bots():
    """Two people and two bots: every kill, death and assist by who was hit; the sums are the scoreboard's own. A fall and a teammate's shot are deaths, but nobody's kill."""
    fresh(); g, (me, bot, friend, person) = game((7, 2, 3, 8)); is_('teams', [h.team for h in (me, bot, friend, person)], [0, 1, 0, 1])
    kill(g, me, bot, names=['0x2d48c7c1', '0xd05b479a']); kill(g, me, person, names=['0x461f4620']); kill(g, me, bot, names=['0x7225dcf5']); kill(g, person, me); kill(g, me, person); kill(g, bot, me); fall(g, me); kill(g, friend, me, 'betrayal'); kill(g, friend, person, 'assist_damage', near_=((0, me),)); kill(g, friend, bot, 'assist_damage', near_=((0, me),)); kill(g, friend, bot, 'assist_damage', near_=((0, me),))
    s = g.stats[0]; is_('the scoreboard', (s['kills'], s['deaths'], s['assists']), (4, 4, 3)); assert not [x for x in LOG if 'FAILED' in x], LOG
    career.hear(letter(g), log); x, = book(); is_('ours', [x[k] for k in ('k', 'd', 'a', 'pk', 'pd', 'pa', 'bk', 'bd', 'ba', 's', 'ps', 'bs', 'fp', 'fb')], [4, 4, 3, 2, 1, 1, 2, 1, 2, 3, 1, 2, 1, 1]); is_('with what', x['w'], {'b4': 1, 'p7': 1, 'b0': 1})
    p = page()['sum']; is_('everybody', p[0, 0, 0][:10], ['1', '1', '0', '4', '4', '3', '1.00', '1.38', '100 %', '3']); is_('people', p[1, 0, 0][:10], ['1', '1', '0', '2', '1', '1', '2.00', '2.50', '100 %', '1']); is_('bots', p[2, 0, 0][:10], ['0', '0', '0', '2', '1', '2', '2.00', '3.00', '-', '2'])
@test
def own_pc():
    """The match runs here: the result tells it once, however often, and the page has it."""
    fresh(); g, l = game((7, 2)); kill(g, l[0], l[1]); g.go(match.RESULTS); settle(); time.sleep(.3); m = next(x for x in SENT if x.startswith('over?'))[5:]; [career.hear(m, log) for _ in range(3)]; x, = book(); is_('once', (x['end'], x['k'], x['mode'], x['map'], x['fb'], x['fp']), ('won', 1, 'Clash', 131, 1, 0)); assert page()['match'][0][3] == 'The Anomaly', page()['match']
@test
def star():
    """The match runs somewhere else: the letters come as they really do, over near.answer, from the star's address and only while we are in its match."""
    fresh(); g, l = game((8, 7, 2, 9)); kill(g, l[1], l[0]); m = letter(g); far = '127.1.1.1'
    assert near.answer('over', m, log, b'', far) is None; assert not book(), 'a star we never were with'
    near.HELD[1] = time.time(); near.answer('live', m, log, b'', far); assert stats.BOOK['open']['k'] == 1; kill(g, l[1], l[2]); near.answer('over', letter(g), log, b'', far); x, = book(); is_('from the star', (x['end'], x['k'], x['pk'], x['bk'], x['fp'], x['fb']), ('won', 2, 1, 1, 1, 1)); assert stats.BOOK['open'] is None
    was = near.no_game; near.no_game = lambda: True; fresh(); career.hear(m, log); near.no_game = was; assert not os.path.exists(os.path.join(D, 'stats.json')), 'a star keeps no book of its own'
@test
def older_host():
    """A star from before this page: the match counts, but nobody makes up against whom."""
    fresh(); g, l = game((7, 2)); kill(g, l[0], l[1]); m = json.loads(stats.base64.urlsafe_b64decode(letter(g))); [m.pop(k) for k in ('st', 'map', 'private')]; career.hear(stats.base64.urlsafe_b64encode(json.dumps(m).encode()).decode(), log); x, = book(); is_('old', (x['k'], x['pk'], x['bk'], x['s'], x['end']), (1, 0, 0, 1, 'won')); p = page()['sum']; assert (0, 0, 0) in p and (2, 0, 0) not in p
@test
def leaving():
    """Who leaves keeps their numbers and has not won, also when their side does; who comes back goes on; a host that is gone leaves neither."""
    fresh(); g, l = game((7, 2, 3, 4)); kill(g, l[0], l[1]); kill(g, l[1], l[0]); career.hear(letter(g), log, True); g.leave(l[0]); settle(); time.sleep(.2); is_('at once', stats.BOOK['open']['end'], 'left')
    g.go(match.RESULTS); time.sleep(.3); x, = book(); is_('left', (x['end'], x['k'], x['d']), ('left', 1, 1)); p = page()['sum'][0, 0, 0]; is_('no win', (p[0], p[1], p[2], p[8]), ('1', '0', '1', '0 %'))
    fresh(); g, l = game((7, 2, 3, 4)); kill(g, l[0], l[1]); g.leave(l[0]); time.sleep(.2); g.sit(l[0]); kill(g, l[0], l[1]); career.hear(letter(g), log, True); is_('back', (stats.BOOK['open']['end'], stats.BOOK['open']['k']), ('', 2)); g.go(match.RESULTS); time.sleep(.3); x, = book(); is_('and won', (x['end'], x['k'], x['s']), ('won', 2, 2))
    fresh(); g, l = game((7, 2)); kill(g, l[0], l[1]); career.hear(letter(g), log, True); stats.BOOK['open']['from'] -= 60; g2, l2 = game((7, 2), began=5); career.hear(letter(g2), log, True); x = next(iter(stats.BOOK['matches'].values())); is_('the host was gone', x['end'], 'cut'); settle(); stats.save(log); p = page()['sum'][0, 0, 0]; is_('neither', (p[0], p[1], p[2], p[3], p[8]), ('1', '0', '0', '1', '-'))
    fresh(); g, l = game((7, 2)); kill(g, l[0], l[1]); career.hear(letter(g), log, True); settle(); stats.BOOK['open']['from'] -= 60; stats.save(log); stats.BOOK.clear(); stats.begin(log); x, = book(); is_('the game was closed in the middle', x['end'], 'left')
@test
def two_characters():
    """Each for itself and both together; private matches in no other number."""
    fresh()
    for n, at in enumerate((0, 1, 1)): Game.player.at = at; g, l = game((7, 2), began=60 + 100 * n); [kill(g, l[0], l[1]) for _ in range(n + 1)]; career.hear(letter(g), log)
    Asked.mode, Asked.side = 400, 0; g, l = game((7, 2), began=900); kill(g, l[0], l[1]); career.hear(letter(g), log); Asked.mode, Asked.side = 343, 6; p = page(); is_('who', [w[1] for w in p['who']], ['Titan', 'Hunter']); is_('modes', [w[1] for w in p['mode']], ['Clash', 'Private matches']); s = p['sum']
    is_('kills', (s[0, 0, 0][3], s[0, 0, 1][3], s[0, 0, 2][3], s[0, 2, 0][3], s[0, 1, 0][0]), ('6', '1', '5', '1', '3'))
@test
def broken_file():
    """One that cannot be read is moved aside and a new one begins; half a file never appears."""
    for bad in ('{"stats":1,"si', 'rubbish', '[]\n', '{"stats":1,"since":1,"filled":1,"open":null}\n{"id":"7-1"}\n', '\0' * 99, ''):
        fresh(); open(os.path.join(D, 'stats.json'), 'w').write(bad); g, l = game((7, 2)); kill(g, l[0], l[1]); career.hear(letter(g), log); assert len(book()) == 1, bad; a = [f for f in os.listdir(D) if f.startswith('stats.broken-')]; assert len(a) == 1 and open(os.path.join(D, a[0])).read() == bad, (bad, os.listdir(D))
    assert not [f for f in os.listdir(D) if f.endswith('.new')]
@test
def nonsense():
    """Letters from somebody who means harm: nothing is written, nothing breaks, numbers are cut."""
    fresh(); g, l = game((7, 2)); good = json.loads(stats.base64.urlsafe_b64decode(letter(g))); me = f'{near.MINE:016x}'; pack = lambda m: stats.base64.urlsafe_b64encode(json.dumps(m).encode()).decode()
    for change in (dict(mode='Clash\tx\nsum'), dict(mode='No such mode'), dict(id='../../x'), dict(id=['a']), dict(st=[1]), dict(st={me: [1]}), dict(st={me: dict(good['st'][me], k='x')}), dict(st={me: dict(good['st'][me], pk=400)}), dict(st={me: dict(good['st'][me], w=[1, 2])}), dict(map='x'), dict(st={me: dict(good['st'][me], k=1e999)})): career.hear(pack({**good, **change}), log); career.hear(pack({**good, **change}), log, True)
    career.hear('%%%', log); career.hear(pack([]), log); assert not book(), book(); career.hear(pack({**good, 'st': {me: dict(good['st'][me], k=10**9, w={'p99': 5, 'x': 1, 'b4': 10**9})}}), log); x, = book(); is_('cut', (x['k'], x['w']), (500, {'b4': 500}))
    fresh()
    for n in range(50): career.hear(pack({**good, 'id': f'8-{n + 1}'}), log, True)
    assert len(book()) <= 1, 'made-up matches that go on'
@test
def size():
    """Twelve players who did a lot: the letter still fits a request (64 KB), and five thousand matches are written in no time."""
    fresh(); g, l = game(range(2, 14)); labels = [k for _, *y in stats.KINDS for k in y]
    for n in range(240): a, b = l[n % 12], l[(n + 1 + 2 * (n // 12 % 5)) % 12]; a.team != b.team and kill(g, a, b, names=[labels[n * 7 % len(labels)], '0xd05b479a', 'flanked_kill'])
    m = letter(g); assert len(m) < 45000, len(m); career.hear(m, log); x, = book(); b = stats.read(log)
    for n in range(5000): stats.keep(dict(x, id=f'7-{n}', t=x['t'] - 1000 * n), lambda *a: None)
    t = time.time(); stats.save(log, False); a = time.time() - t; t = time.time(); stats.save(log); b = time.time() - t; assert a < .5 and b < 3, (a, b); print(f'   letter {len(m)}, 5000 matches: {a * 1000:.0f} ms, with the page {b * 1000:.0f} ms, {os.path.getsize(os.path.join(D, "stats.json")) >> 10} KB')
@test
def past():
    """Out of a log: our own seat by its account, the winner by our own result line; without certainty nothing."""
    A = lambda c: f'{near.ACCOUNT + (c - 1 << 32):016x}'; S = lambda k, d, a: f"{{0: 100, 1: 0}} {{0: {{'score': 100, 'kills': {k}, 'deaths': {d}, 'assists': {a}}}, 1: {{'score': 0, 'kills': {d}, 'deaths': {k}, 'assists': 0}}}}"
    def text(build='26.1230.0644', mine=A(1), stun='7'): return '\n'.join(f' {n}.5 {x}' for n, x in enumerate((f'STUN step 1 from 127.0.0.{stun}:1200 -> you are', f'build {build}', '  MATCH: Clash (343) on The Anomaly (131), world pvp_anomaly, options {}', f'  GAME: seat 0 is held for account {mine}', f'  GAME: seat 1 is held for account {A(2)}', '  GAME: seat 0, team 0', '  GAME: seat 1, team 1', '  GAME: phase 3 (PLAY)', '  seat 1 reports: any_kill, kill, 0x2d48c7c1', '  GAME: seat 0 killed seat 1', '  GAME: ' + S(1, 0, 0), '  GAME: seat 1 killed seat 0', '  GAME: ' + S(1, 1, 0), '  GAME: seat 0 died by their own hand', '  GAME: ' + S(1, 2, 0), '  GAME: phase 6 (results)', '  CAREER: Clash won, card 0:0, coins 1', '  GAME: phase 8 (over)', '  MATCH: Clash (343) on The Anomaly (131), world pvp_anomaly, options {}', f'  GAME: seat 0 is held for account {mine}', '  GAME: seat 0, team 0', '  GAME: phase 3 (PLAY)', '  GAME: seat 0 killed seat 1', '  GAME: ' + S(1, 0, 0), '  GAME: seat 0 left'))) + '\n'
    fresh(); L = tempfile.mkdtemp(); f = os.path.join(L, '20261230-120000.server.log'); open(f, 'w').write(text()); now = os.path.join(L, '20261230-130000.server.log'); open(now, 'w').write(text()); was = near.log_of; near.log_of = lambda kind: now; stats.begin(log); near.log_of = was; l = book(); is_('two, and not this session', [(x['end'], x['k'], x['d'], x['bk'], x['bd'], x['w'], x['past']) for x in l], [('won', 1, 2, 1, 1, {'b4': 1}, 1), ('left', 1, 0, 0, 0, {}, 1)]); s = stats.read(log); is_('since', (s['filled'], s['since']), (1, min(x['t'] for x in l))); assert open(os.path.join(D, 'stats.txt'), encoding='utf-8').readline().endswith('2026\t1\n')
    for k in (dict(build='26.1228.1641'), dict(mine=A(9)), dict(stun='2')): open(f, 'w').write(text(**k)); is_(str(k), stats.past(f), [])
    open(f, 'w').write(text().replace('from 127.0.0.7', 'from 127.0.0.7:1 -> x\n 0.6 STUN step 1 from 127.0.0.8')); is_('two numbers', stats.past(f), [])
if __name__ == '__main__':
    bad = 0
    for n, f in TESTS.items():
        if [x for x in sys.argv[1:] if x[0] != '-'] and n not in sys.argv: continue
        try: f(); print(f'{n}: pass')
        except Exception as e: import traceback; bad += 1; print(f'{n}: FAIL {type(e).__name__} {e}'); print(traceback.format_exc()[-900:])
    settle(); __import__('shutil').rmtree(D, ignore_errors=True); print('stats test:', 'pass' if not bad else f'FAIL, {bad}'); sys.stdout.flush(); os._exit(bool(bad))
