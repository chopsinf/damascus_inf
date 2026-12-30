# SPDX-License-Identifier: GPL-2.0-or-later
"""A character from the beginning (D1_BEGINNING=1, server/story.py) on a PC that has not made the tables for it, or has damaged ones: newborntest.py [folder of the server]
On 29 Dec 2026 a reviewer found: the page offered it, the character was emptied before the missing file was read, that was saved, and from then on nobody of the account could be chosen. So: not offered, nothing changed, and an account that has such a character (made on another PC, or when the tables were there) opens with everybody in it, the switches on or off."""
import sys, os, json, shutil, subprocess, tempfile
R = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')); NEED = ('newborn.json', 'missions.tsv', 'flags.tsv')
def child(srv, d, what):
    sys.dont_write_bytecode = True; sys.path.insert(0, srv); import objects as o, bap; f = os.path.join(d, 'account.json'); bad = []; p = o.Player(0xD100000000000001, f)
    if what == 'pick':
        v = ''.join(f'1{128 + x:08b}' for x in (0, 0, 1)).ljust(400, '0'); p.select(p.create(int(v, 2).to_bytes(50, 'big'))); a = json.dumps([p.gear, p.nodes, o.EXTRA, p.flags, p.slots[p.at]], sort_keys=True, default=str)
        if 'From the beginning' in p.beginning(): bad.append('it is offered')
        x = p.order(f"begin {len(o.presets().get('classes', {}).get(p.cls(), [])) + 1}")
        if x['ok']: bad.append('it began')
        if json.dumps([p.gear, p.nodes, o.EXTRA, p.flags, p.slots[p.at]], sort_keys=True, default=str) != a: bad.append('the character was changed')
        p.save(); p = o.Player(0xD100000000000001, f)
    if what == 'make':
        p.select(p.slots[-1]['id']); p.slots[p.at]['begin'] = 1; n = len(o.presets().get('classes', {}).get(p.cls(), [])) + 1; x = p.order(f'begin {n}'); x['ok'] or bad.append(x['why']); p.novice() or bad.append('no novice')
    had = [(s['id'], s.get('grown'), dict(s.get('gear', {})), list(s.get('own', []))) for s in p.slots]
    for s in list(p.slots):
        try: p.select(s['id']); [p.delivery(k) for k in (3, 4, 0, 2)]; bap.world(503, bap.wanted(p)); p.beginning(); import story; story.skills(p) if p.novice() else None; story.grow(p, 0) if p.novice() else None; p.save()
        except Exception as e: bad.append(f"character {s['id'] & 15}: {e!r}"[:160])
    if len(p.slots) != len(had) or any(s['id'] != i or s.get('grown') != g or any(s.get('gear', {}).get(k) != v for k, v in w.items()) or set(l) - set(s.get('own', [])) for s, (i, g, w, l) in zip(p.slots, had)): bad.append('somebody lost something')
    print('; '.join(bad)); return bool(bad)
def main():
    srv = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.join(R, 'server'); T = tempfile.mkdtemp(); bad = []; none = os.path.join(T, 'server'); whole = all(os.path.exists(os.path.join(srv, 'data', f)) for f in NEED)
    shutil.copytree(srv, none, ignore=shutil.ignore_patterns('__pycache__', 'paths', 'pve', *NEED)); shutil.copytree(os.path.join(R, 'start'), os.path.join(T, 'start')); ON, OFF = dict(D1_BEGINNING='1'), {}
    def run(what, s, d, e, name):
        x = subprocess.run([sys.executable, '-B', os.path.abspath(__file__), '--', s, d, what], env={**{k: v for k, v in os.environ.items() if not k.startswith('D1_')}, 'D1_USER': d, 'D1_ME': '1', **e}, capture_output=True, text=True); r = x.stdout.strip() if x.returncode < 2 and not x.stderr else x.stderr[-300:]
        print('ok ' if not r and not x.returncode else 'BAD', name, r); r or x.returncode and bad.append(name); r and bad.append(name)
    def user(change=None):
        d = tempfile.mkdtemp(dir=T); a = json.load(open(os.path.join(R, 'start', 'account.json'), encoding='utf-8')); change and change(a); json.dump(a, open(os.path.join(d, 'account.json'), 'w')); return d
    d = user(lambda a: a['slots'].pop()); run('pick', none, d, ON, 'without the tables it is not offered and changes nothing'); run('open', none, d, OFF, '.. and with the switches off everybody is there')
    for w, t in dict(empty='', half='{"starters": {"0": [1', other='[1, 2]', hollow=json.dumps(dict(starters={}, steps={'117': 'x'}, flags=[], chain=3, pages={'a': 1}, curve=[[1]], shares=0))).items():
        [open(os.path.join(none, 'data', f), 'w').write(t if f.endswith('json') else '1\tx\n2\n') for f in NEED]; run('pick', none, user(lambda a: a['slots'].pop()), ON, f'damaged tables ({w}): the same')
    [os.remove(os.path.join(none, 'data', f)) for f in NEED]
    def novice(a): a['slots'][1].update(novice=1, grown=5000, skill={}, done=[130, 134], gone=[], own=[], gear={})      # as one stands in an account
    d = user(novice); run('open', none, d, ON, 'an account with such a character, without the tables'); run('open', none, d, OFF, '.. and with the switches off')
    if whole:
        d = user(); run('make', srv, d, ON, 'made with the tables'); run('open', none, d, ON, '.. opened without them'); run('open', none, d, OFF, '.. and with the switches off'); run('open', srv, d, OFF, '.. with the tables, switches off'); run('open', srv, d, ON, '.. and back')
    else: print('--  the part with the real tables is left out: they are not made here')
    shutil.rmtree(T, ignore_errors=True); print('newborn test:', 'pass' if not bad else f'FAIL {bad}'); return bool(bad)
if __name__ == '__main__': sys.exit(child(*sys.argv[2:5]) if sys.argv[1:2] == ['--'] else main())
