"""The bots' temper without the game: who makes them angry and for how long, waves and the heavy ammo, and a whole Player against a pretended link. moodtest.py [SERVER LOG with a heavy round]"""
import sys, os, re, time, random, collections; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); os.environ['MEMORY'] = '0'
import mood, squad, player; mood.WAVES = None      # any emote will do here
bad = 0
def ok(what, x):
    global bad; bad += not x; print('ok ' if x else 'BAD', what)
def dead(does, near=(1, 0, 0), more=None, secs=5, hz=10):
    """One lies at 0 0 0 from t=100; enemy 3 does as told: does(t since) -> (crouched, shots)."""
    a = mood.Anger(); a.fell(100, (0, 0, 0)); got = None
    for i in range(int(secs * hz)): t = i / hz; low, n = does(t); w = a.watch(100 + t, {3: (near, low, -1, n), **(more or {})}, [3]); got = got or (w is not None and round(t, 1)) or got
    return got, a
bag = lambda t: (int(t * 4) % 2 == 1, 7)
got, a = dead(bag); ok(f'crouching on the body: angry after {got} s', got and got < 2.5 and a.at == 3)
ok('not when he does it 6 m away', not dead(bag, (6, 0, 0))[0]); ok('not two floors higher', not dead(bag, (0, 0, 5))[0])
ok('one crouch is no insult', not dead(lambda t: (t > 1, 7))[0]); ok('nor one who was crouching all along', not dead(lambda t: (True, 7))[0])
got, _ = dead(lambda t: (False, 7 + int(max(0, t - 1.2) * 3))); ok(f'shooting the body: angry after {got} s', got)
ok('the end of the burst that killed does not count', not dead(lambda t: (False, 7 + min(9, int(t * 10))))[0]); ok('nor shots with somebody else to shoot at', not dead(lambda t: (False, 7 + int(t * 5)), more={5: ((9, 0, 0), False, -1, 0)})[0])
a.back(108); ok('hunts him', a.target(110, {3}) == 3 and a.target(167, {3}) == 3); ok('calm after a minute', a.target(169, {3}) is None and a.at is None)
_, a = dead(bag); a.back(108); ok('he dies by another: still angry', a.target(120, {1}) is None and a.at == 3 and a.target(126, {3}) == 3); a.killed(130); ok('got him: calm', a.target(130.3, {1}) is None and a.target(131, {3}) is None)
S = player.Crates.stage; h = (None, 0); h = S(h, 'is coming'); h = S(h, 'is coming'); ok('two crates, one time of heavy', h == ('open', 1)); h = S(h, 'is there'); ok('still open', h == ('open', 1))
p = mood.Pact(); p.agree(10, h, 0, 1); ok('both sides hold', p.holds(0, 11, h) and p.holds(1, 200, h)); h2 = S(h, 'was taken'); ok('somebody takes it: off for both', not p.holds(0, 201, h2) and not p.holds(1, 201, h2)); ok('and not on again by the next', not p.holds(0, 300, S(h2, 'is coming')))
p.agree(10, h, 0); ok('who did not agree does not hold', not p.holds(1, 11, h)); p.leave(0); ok('a person of the team wants it', not p.holds(0, 11, h))
p = mood.Pact(); p.agree(10, (None, 0), 0); ok('waved early: holds when it comes', p.holds(0, 20, (None, 0)) and p.holds(0, 90, S((None, 0), 'is coming'))); p = mood.Pact(); p.agree(10, (None, 0), 0); ok('too early: forgotten', not p.holds(0, 60, (None, 0)))
p = mood.Pact(); p.agree(10, h, 0); ok('over with the round', not p.holds(0, 50, S(h, None)))
def meet(hurt=-99, seen=(), deal=True, done=False, sees=True, seed=1, n=60):
    g = mood.Greeter(random.Random(seed)); o = []
    for i in range(n): t = i / 15; o.append((t, g.look(t, {4: 1 if t < 2.5 else -1}, lambda i: sees, hurt(t) if callable(hurt) else hurt, seen, deal, done)))
    return [t for t, x in o if x and x[1] == 'now'], g
w, _ = meet(); ok(f'waves back once, after {w[0]:.1f} s' if w else 'waves back', len(w) == 1 and .6 < w[0] < 1.8); ok('though it is an enemy he sees', len(meet(seen=(4,))[0]) == 1)
ok('not under fire', not meet(hurt=-1)[0]); ok('not with another enemy there', not meet(seen=(4, 6))[0]); ok('not when shot at before he waves', not meet(hurt=lambda t: .5 if t > .5 else -99)[0]); ok('not what he does not see', not meet(sees=False)[0])
n = sum(len(meet(deal=False, seed=i)[0]) for i in range(300)); ok(f'otherwise now and then ({n} of 300)', 90 < n < 180)
# a whole Player, its game pretended
class Cell: p = (0, 0, 0); out = leap = {}; n = 0; bad = 0
class Ground:
    cells = {0: Cell()}; good = {0}; goals = {0}; walk = {0}; failed = collections.Counter(); lane = {}; trust = 0; name = 'x'
    def near(s, *a): return 0
    def firm(s, *a): return True
    def deadly(s, *a): return False
    def way(s, *a): return None
class Link(squad.Link):
    def __init__(s): s.ammo = s.able = None; s.does = {}; s.said = []; s.eye = ''; s.sign = 'signs'; s.most = 700
    def say(s, c): s.said.append(c); return s.eye if c == 'eyes' else s.sign if c == 'signs' else '100' if c == 'zoom' else 'aim 0 turn 0.0 tilt 0 body 1 at 1' if c == 'me' else 'ok'
    def rays(s, l): return [len(l) == 1 and l[0][0][2] > l[0][1][2]] * len(l)
class Voice: say = write = lambda *a, **k: None; listen = lambda *a: []
def bot(num=0, team=0, crates=None):
    b = player.Player(8, Ground(), collections.defaultdict(player.Side), 3, 1e18, True, None); b.k = Link(); b.num = num; b.crates = crates; b.no = {}; b.crew = [b]; return b
c = player.Crates([8]); c.now = 'g'; c.mode['g'] = 2; c.sets['g'] = ('x', {(True, 48): (3, 0, 0), (False, 1): (5, 0, 0)}, {}); c.big_['g'] = ('open', 1)
tail = ' ammo:5:10:50:0:5:9:0:2:0 able:0:0:0:0:0:0'; b = bot(crates=c); T = [1000.0]; real = time.sleep; time.sleep = lambda x: None
def eyes(them='', me='0,0,1,0,0,0,0,2,0,-1,0'): b.k.eye = f'5 {me} {them}{tail}'
def go(n): [(b.tick(T[0]), T.__setitem__(0, T[0] + .066)) for _ in range(n)]
eyes(); go(5); ok('two sorts of crate, he wants the heavy one', b.supply(T[0], (0, 0, 0), {}) and b.fetch == (True, 48))
eyes('4,1,0,1,9,0,0,2,0,1,0'); b.face = 0; go(30); taps = [x for x in b.k.said if x.startswith('tap') and 'Up 4' in x]; ok('he waves back at an enemy, once', len(taps) == 1); ok('and does not shoot meanwhile', not any(x.startswith('shoot') for x in b.k.said))
b.supply(T[0], (0, 0, 0), {}); ok('no heavy for him', b.fetch != (True, 48) and b.truce(T[0])); ok('nor for the other side', c.pact.holds(1, T[0], c.heavy)); eyes('4,1,0,1,9,0,0,2,0,-1,0'); go(60); ok('then the fight goes on', b.mode == 'fight' and any(x.startswith('shoot') for x in b.k.said))
c.big_['g'] = c.stage(c.big_['g'], 'was taken'); b.supply(T[0], (0, 0, 0), {}); ok('broken: he may again', b.fetch == (True, 48))
calm = b.nerve; b.k.eye = '9999' + tail; k = 0
while k < 60: b.k.sign = f'signs 4,1,1,0,0,{int(k // 4 % 2)},-1,3'; b.tick(T[0]); T[0] += .08; k += 1
ok('dead, and somebody crouches on him: angry', b.anger.at == 4); eyes('4,1,0,1,9,0,0,2,0,-1,3'); b.k.said.clear(); go(90); h = [x for x in b.k.said if x.startswith('hand')]
ok(f'a steadier hand against him ({h}, was {b.hand})', len(h) in (1, 2) and abs(float(h[-1].split()[4]) / b.hand[3] - .92) < .01 and b.nerve == .95)
T[0] += 70; go(20); ok('as before when it is over', b.nerve == calm and [float(x) for x in b.k.said if x.startswith('hand') for x in x.split()[1:]][-5:] == list(b.hand))
b.k = Link(); b.k.signs(); b.k.sign = 'unknown command signs'; ok('an older shim: nothing breaks', b.k.signs() == {}); b.k.eye = '5 0,0,1,0,0,0,0,2' + tail; go(3); ok('nor with its shorter eyes', b.k.does == {})
eyes('4,1,0,0,9,0,0,2,0,-1,0 5,0,0,0,3,3,0,2,0,-1,0'); t0 = time.perf_counter(); [b.greet(T[0], (0, 0, 0), {0: (0, 1, 0, (0, 0, 0), 2)}, {}) or b.anger.target(T[0], ()) for _ in range(20000)]; print(f'    new work in a quiet decision: {(time.perf_counter() - t0) / 20000 * 1e6:.1f} us'); time.sleep = real
if len(sys.argv) > 1:                                                                         # a real log, cut into pieces as it would grow
    text = open(sys.argv[1], encoding='utf-8', errors='replace').read(); L = text.splitlines(True); tmp = os.path.join(os.environ.get('TEMP', '.'), 'moodtest'); os.makedirs(tmp, exist_ok=True); f = os.path.join(tmp, 'x.server.log'); ptr = os.path.join(tmp, 'now')
    open(ptr, 'w').write(f[:-11] + '.log'); squad.logs = lambda c: [ptr]; player.R = ''; c = player.Crates([8]); was = None; steps = []; g = None; c.map.update({m: {i: (0, 0, 0) for i in range(100)} for m in re.findall(r'world (\w+)', text)})
    with open(f, 'w', encoding='utf-8') as o:
        for l in L:
            o.write(l); o.flush()
            if 'ammo' in l or 'back to the start' in l or 'MATCH:' in l:
                c.look(); g = next(iter(c.sets), None); x = (*c.big_.get(g, (None, 0)), sum(k[0] for k in (c.sets.get(g) or (0, {}, {}))[1]))
                if x != was: steps.append(x); was = x
    print('    heavy in', os.path.basename(sys.argv[1]), steps); ok('from the log: open, taken, gone', [x[0] for x in steps if x[0] or steps.index(x)] [:2] == ['open', 'open'] and any(x[0] == 'taken' for x in steps))
print('all well' if not bad else f'{bad} BAD'); sys.exit(bool(bad))
