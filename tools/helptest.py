"""Bots help up whoever falls, the user too, who tells them nothing: a friend whose body is gone is marked where they fell, only the nearest bot goes, and one who is up again is forgotten. helptest.py [FILE of the bots' code]"""
import sys, os, importlib.util, types, collections
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(R, 'tools')); os.chdir(R)
sp = importlib.util.spec_from_file_location('player', sys.argv[1] if len(sys.argv) > 1 else os.path.join(R, 'tools', 'player.py')); P = importlib.util.module_from_spec(sp); sys.modules['player'] = P; sp.loader.exec_module(P)
B = next(c for c in vars(P).values() if isinstance(c, type) and hasattr(c, 'missed')); T = P.Side(); me = lambda n: types.SimpleNamespace(num=n, beside={}, count=collections.Counter())
a, b = me(1), me(2); t = 100.0
for k in range(10): t += .1; B.missed(a, t, {0: (5, 5, 0), 2: (1, 0, 0)}, T); B.missed(b, t, {0: (5, 5, 0), 1: (0, 0, 0)}, T)
assert not T.down, 'nobody fell yet'
t += .3; B.missed(a, t, {2: (1, 0, 0)}, T); assert not T.down, 'too early: a moment without a body is no death'
t += .3; B.missed(a, t, {2: (1, 0, 0)}, T); assert T.down.get(0, (0, 0))[1] == (5, 5, 0), 'the user fell and nobody noticed'
assert B.mine_to_help(b, t, 0, 20, T); assert B.mine_to_help(a, t, 0, 7, T), 'the nearer one takes over'; assert not B.mine_to_help(b, t + .2, 0, 20, T), 'the farther one goes on fighting'; assert B.mine_to_help(b, t + 3, 0, 20, T), 'the helper fell himself: the next one goes'
print('help test: pass')
