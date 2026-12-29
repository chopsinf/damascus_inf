# SPDX-License-Identifier: GPL-2.0-or-later
"""jobs.py REFERENCE: the bounties and quests of the Crucible's people in the Tower -> server/data/jobs.json. Who sells what, which quest hangs on which question, goals and rewards: Project Tiger's tables
(vendor-sales.tsv, vendor-quests.tsv, data/social/bounties.tsv, GPL-2.0-or-later); names and texts out of the user's own game files, so the file never goes into the kit or the source zip.
{"items": {content: {name, kind (4 bounty, 12 quest step), text, need [[objective, how much]..], gives [[content, amount]..], next}}, "sales": {"vendor:sale": content}, "quests": {"vendor:question": content}, "turn": {"vendor:question": the step handed in there}}"""
import sys, os, json, struct; from pathlib import Path
R = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(R / 'tools/ui')); D = Path(sys.argv[1]).resolve() / 'ps4'; os.chdir(R)
from pkg import *; import texts
u = texts.u32; S = Set(); CL = S.tag(0x80a58000); ct = S.tag(u(CL, 0x1d0)); N, f, _ = arr(ct, 8); T = texts.Texts(S, u(CL, 0x370)); WHO = {7, 21, 24, 35}      # the bounty tracker, Shaxx, Arcite 99-40, Brother Vance
rows = lambda p: [l.rstrip('\n').split('\t') for l in open(p, encoding='utf-8') if l[:1].isdigit()]
def words(c):
    d = S.tag(u(ct, f + 16 * c + 8)); o = []
    for a in range(0, len(d) - 7, 4):
        i = texts.i16(d, a)
        if 0 < i < T.n and u(d, a + 4) not in (0, 0x811c9dc5):
            try: x = T.lib(i).get(u(d, a + 4))
            except Exception: continue
            if x: o.append(' '.join(x.replace('\0', '').split()))
    return o
pairs = lambda s: [[int(x) for x in p.split(':')] for p in s.split(';') if ':' in p]
B = {int(r[0]): dict(kind=int(r[1]), need=pairs(r[2]), gives=pairs(r[3]), next=int(r[4]), line=int(r[5])) for r in rows(D / 'd1-server/crates/d1-responder/data/social/bounties.tsv')}
sales = {f'{r[0]}:{r[1]}': int(r[3]) for r in rows(D / 'fixtures/56578/vendor/vendor-sales.tsv') if int(r[0]) in WHO and int(r[3]) in B}
quests, steps, owner = {}, {}, {o: c for c, b in B.items() for o, _ in b['need'] if b['kind'] == 12}      # a quest's step is found by its first goal: the tables name items by hash, the game by number
for r in [l.rstrip('\n').split('\t') for l in open(D / 'd1-server/crates/d1-responder/src/rewards/tables/quests.tsv', encoding='utf-8') if l[:1].isdigit()]:
    c = next((owner[int(o)] for o in r[3].split(',') if o.isdigit() and int(o) in owner), None)
    if c: steps.setdefault(int(r[1]), {})[int(r[2])] = c
turn, value = {}, {int(r[0], 16): int(r[1]) for r in (l.split() for l in open(D / 'fixtures/56578/vendor/quest-lines.tsv', encoding='utf-8')) if r and r[0].startswith('0x')}
line = {c: [value.get(q, 0), n, len(l)] for q, l in steps.items() for n, c in l.items()}      # the value the vendors ask for, which step, of how many
for r in rows(D / 'fixtures/56578/vendor/vendor-quests.tsv'):
    if int(r[0]) in WHO: quests[f'{r[0]}:{r[1]}'] = steps.get(int(r[2], 16), {}).get(0, -1)
ends = []
for r in rows(D / 'fixtures/56578/vendor/quest-turnins.tsv'):
    c = steps.get(int(r[2], 16), {}).get(int(r[3]) if r[3].isdigit() else -1)
    if c: ends.append((int(r[0]), f'{r[0]}:{r[1]}', c))
turn.update((k, c) for v, k, c in ends if v in WHO)
for q, l in steps.items():
    for n, c in l.items(): B[c]['next'] = l.get(n + 1, -1)
want = set(sales.values()) | {c for c in quests.values() if c > 0} | set(turn.values()); more = set(want)
while more: more = {B[c]['next'] for c in more if B[c]['next'] in B} - want; want |= more
turn.update((k, c) for _, k, c in ends if c in want)      # a step of theirs may end with somebody else: Shaxx sends one to the factions
goals, plain = S.tag(0x80a6000d), S.tag(0x80a5ffeb); n, g0, _ = arr(goals, 8); _, p0, _ = arr(plain, 8); number_of = {u(goals, g0 + 64 * k): k for k in range(n)}      # the goals (64 bytes each, the hash first) and beside them their names on the card (12 bytes each)
def goal(h):
    k = number_of.get(h); i, x = (texts.i16(plain, p0 + 12 * k), u(plain, p0 + 12 * k + 4)) if k is not None else (-1, 0)
    return ' '.join((T.lib(i).get(x) or '').replace('\0', '').split()) if 0 < i < T.n else ''
items = {}
for c in sorted(want):
    w = words(c); b = B[c]; items[c] = dict(name=w[0] if w else str(c), text=next((x for x in w[1:] if not x.endswith('Bounty') and x[:1] not in '"\u201c' and len(x) > 10), ''), sort=w[1] if len(w) > 1 else '', goals=[goal(o) for o, _ in b['need']], **{k: b[k] for k in ('kind', 'need', 'gives', 'next')})
vt = S.tag(0x80a6001d); q = lambda b, o: struct.unpack_from('<q', b, o)[0]; at = lambda b, o: (q(b, o), o + 8 + q(b, o + 8) + 16) if q(b, o) else (0, 0); gone = {}      # the flag that hides a bounty once it is done: asked for with "not" (operator 2) by this sale alone
for v in WHO:
    d = S.tag(u(vt, 0x30 + 24 * v + 16)); n, p = at(d, 0x28); no = {}
    for k in range(n):
        if f'{v}:{k}' not in sales: continue
        m, l = at(d, p + 0x70 * k + 0x58)
        for z in range(m):
            w, y = at(d, l + 16 * z); f = [struct.unpack_from('<II', d, y + 8 * i) for i in range(w)]; no.setdefault(k, set()).update(f[i][1] for i in range(w - 1) if f[i][0] == 1 and f[i + 1][0] == 2)
    for k, s in no.items():
        o = [x for x in s if x > 7000 and sum(x in y for y in no.values()) == 1]
        if len(o) == 1: gone[f'{v}:{k}'] = o[0]
for c in items:
    if c in line: items[c]['line'] = line[c]
json.dump(dict(items=items, sales=sales, quests={k: v for k, v in quests.items() if v > 0}, turn=turn, gone=gone), open('server/data/jobs.json', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':')); print(len(items), 'items,', len(sales), 'sales,', len(quests), 'questions,', len(turn), 'hand-ins')
with open('server/data/jobs-base.json', 'w', encoding='utf-8') as f: json.dump(dict(items={c: {k: v for k, v in i.items() if k in ('kind', 'need', 'gives', 'next', 'line')} for c, i in items.items()}, sales=sales, quests={k: v for k, v in quests.items() if v > 0}, turn=turn, gone=gone), f, separators=(',', ':'))      # the same without the game's words: this one goes to friends, whose PC puts in the words of its own game files (jobwords.py)
