"""Everything a character wears must lie in its backpack under the same id, for every test player here. worntest.py [ACCOUNT.json ..]"""
import sys, os, subprocess, glob
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); os.chdir(R)
def one(f):
    sys.path.insert(0, 'server'); d = os.path.dirname(os.path.abspath(f)); os.environ['D1_USER'] = d; w = os.path.join(d, 'own.txt')
    if os.path.exists(w) and 'NOOWN' not in os.environ: os.environ['D1_OWN'] = w
    import objects as o; bad = []; P = o.Player(0xd100000000000001, f); P.path = None
    for s in P.slots:
        P.select(s['id']); b = o.Patch(P.profile()); lies = {b.get(363 + 181 * k + 18, 64): (k, b.get(363 + 181 * k + 1, 16) ^ o.U16) for k in range(340) if b.get(363 + 181 * k, 1)}
        for place in range(20):
            i = b.get(62868 + 64 * place, 64)
            if i and i != 2**64 - 1 and i not in lies: bad.append((hex(s['id'])[-4:], place, hex(i), s['gear'].get(str(place)) or s['gear'].get(place)))
    print('worn test:', f, 'pass' if not bad else f'NOT in the backpack: {bad}', len(P.slots), 'characters'); return bad
if len(sys.argv) > 2 and sys.argv[1] == 'ONE': sys.exit(bool(one(sys.argv[2])))
fs = sys.argv[1:] or sorted(glob.glob('user*/account.json')); sys.exit(any([subprocess.run([sys.executable, __file__, 'ONE', f]).returncode for f in fs]))
