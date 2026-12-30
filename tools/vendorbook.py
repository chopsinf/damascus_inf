# SPDX-License-Identifier: GPL-2.0-or-later
"""vendorbook.py TIGER [IN OUT]: what every vendor's question asks for, what it ends or begins and what one may choose for it, read out of the game's own packages -> three more tables in server/data/jobs-base.json. Then run tools/jobwords.py for the names.
The way to read a question (its conditions, the group of sales one of which is the reward): Ad Astra (lovingly, Jim), tools/package_vendor_quest_rules.py and notes/quest-definition-rules.md; the numbers are those of our own build, none of theirs. What a step gives: Project Tiger's bounties.tsv, as in jobs.py. TIGER: the folder that jobs.py takes. Numbers only, no words of the game. Needs jobs.py to have run.
{"ends": {"vendor:question": [step, which goal of it (-1: none, all of them must be done), [[sale, content, how many, class (-1 any), costs something] ..]]}, "offers": {"vendor:question": [first step, [values that must be -1], class (-1 any)]}, items: {step: {.., "key": what the line's value is during it, "far": 1 for those jobs.py leaves out}}}"""
import sys, os, json, struct; from pathlib import Path
R = Path(os.environ.get('D1_PROJECT') or Path(__file__).resolve().parents[1]); sys.path.insert(0, str(R / 'tools/ui')); sys.dont_write_bytecode = True
from pkg import Set, arr
CLASS = {2509: 0, 2487: 1, 2516: 2}      # the flags "a Titan, a Hunter, a Warlock" (jobs.py); the number is the character's class
u = lambda d, o, f='I': struct.unpack_from('<' + f, d, o)[0]
def rule(d, o):
    """A condition: the list of (operator, operand) at o, in the order in which the game works it off."""
    if not u(d, o, 'Q'): return []
    n, p, _ = arr(d, o, 0x80801776); return [(d[p + 8 * i], u(d, p + 8 * i + 4)) for i in range(n)]
def parts(l):
    """What a condition asks for all together: ('flag', number, 1 or 0), ('value', number, what it must be); all else ('?', ..). 1 a flag, 2 not, 4 and, 8 equal, 10 a value, 11 a number, 21 minus."""
    s = []
    for a, b in l:
        if a == 1: s.append([('flag', b & 0xffff, 1)])
        elif a in (10, 11): s.append((a, b & 0xffff if a == 10 else b - (b >> 31 << 32)))
        elif a == 21: x = s.pop(); s.append((11, -x[1]) if x[0] == 11 else ('?', a, x))
        elif a == 2: x = s.pop(); s.append([('flag', x[0][1], 1 - x[0][2])] if isinstance(x, list) and len(x) == 1 and x[0][0] == 'flag' else [('?', a, x)])
        else:
            y, x = s.pop(), s.pop()
            if a == 4: s.append(x + y)
            elif a == 8 and isinstance(x, tuple) and isinstance(y, tuple) and (x[0], y[0]) == (10, 11): s.append([('value', x[1], y[1])])
            else: s.append([('?', a, x, y)])
    assert len(s) < 2, 'a condition that does not come out'; return s[0] if s else []
def rules(d, o):
    """The same for a list of conditions, as a sale has it: all of them together."""
    if not u(d, o, 'Q'): return []
    n, p, _ = arr(d, o, 0x808016e4); return [x for i in range(n) for x in parts(rule(d, p + 16 * i))]
def one_class(l): return next((CLASS[x[1]] for x in l if x[0] == 'flag' and x[1] in CLASS and x[2]), -1)
def after(d, tag):
    """Where the list of this kind inside a definition begins, and how long it is. (0, 0): there is none."""
    i = d.find(struct.pack('<I', tag)); return (i + 8, u(d, i - 8, 'Q')) if i >= 8 else (0, 0)
def lines(item, n):
    """{value number: (the quest, [(key, step content)..])}: a quest's own list says what its value is during each step. Mostly 100, 200 .., but not always: 300, 400 or 10, 20."""
    r = {}
    for c in range(n):
        d = item(c); p, m = after(d, 0x80801a1b)
        if p: r[u(d, p - 0x20, 'H')] = (c, [(u(d, p + 8 * k), u(d, p + 8 * k + 4, 'H')) for k in range(m)])
    return r
def read(tiger, base, S=None):
    S = S or Set(); it = S.tag(0x80a6000c); n, f, _ = arr(it, 8); item = lambda c: S.tag(u(it, f + 24 * c + 16)); L = lines(item, n)
    g = S.tag(0x80a6000d); m, g0, _ = arr(g, 8); goal = {u(g, g0 + 64 * k + 4, 'H'): (u(g, g0 + 64 * k), u(g, g0 + 64 * k + 32)) for k in range(m)}      # the goals: hash, the value it counts in, and how much is wanted
    def goals(c): d = item(c); p, k = after(d, 0x808019c3); return [u(d, p + 8 * i, 'H') for i in range(k)] if p else []
    pairs = lambda s: [[int(x) for x in p.split(':')] for p in s.split(';') if ':' in p]
    gives = {int(r[0]): pairs(r[3]) for r in (l.rstrip('\n').split('\t') for l in open(Path(tiger) / 'ps4/d1-server/crates/d1-responder/data/social/bounties.tsv', encoding='utf-8') if l[:1].isdigit())}
    items = {c: {k: v for k, v in i.items() if k not in ('key', 'far')} for c, i in base['items'].items() if not i.get('far')}; ends, offers, told = {}, {}, []
    for v, (q, l) in L.items():
        for k, (key, c) in enumerate(l):
            need = [[goal[x][0], goal[x][1]] for x in goals(c)]; i = items.setdefault(str(c), dict(kind=12, need=need, gives=gives.get(c, []), next=l[k + 1][1] if k + 1 < len(l) else -1, line=[v, k, len(l)], far=1)); i['key'] = key
            if i['need'] != need or i.get('line') != [v, k, len(l)]: told.append(f'step {c}: the packages say {need} {[v, k, len(l)]}, the table {i["need"]} {i.get("line")}')
    vt = S.tag(0x80a6001d); n, f, _ = arr(vt, 8)
    for v in range(n):
        d = S.tag(u(vt, f + 24 * v + 16)); n_, p, _ = arr(d, 0x38); m, s, _ = arr(d, 0x28); choice = {}
        for k in range(m if n_ else 0):
            o = s + 0x70 * k; choice.setdefault(d[o + 0x48], []).append([k, u(d, o + 0x3c, 'H'), u(d, o + 0x40), one_class(rules(d, o)), int(bool(u(d, o + 0x18, 'Q')))])
        for k in range(n_):
            a = parts(rule(d, p + 40 * k)); mine = [x for x in a if x[0] == 'value' and x[1] in L]; now = [x for x in mine if x[2] >= 0]; group = u(d, p + 40 * k + 32)
            if len(now) != 1: continue      # no quest hangs on it, or a present for one finished
            step = {key: c for key, c in L[now[0][1]][1]}; at = now[0][2]
            if at == 0: offers[f'{v}:{k}'] = [L[now[0][1]][1][0][1], [x[1] for x in mine if x[2] == -1], one_class(a)]; continue
            if at not in step: told.append(f'question {v}:{k} asks for {at}, no step has that'); continue
            w = goals(step[at]); z = [w.index(x[1]) for x in a if x[0] == 'value' and x[1] in w and x[2] == 0]; ends[f'{v}:{k}'] = [step[at], z[0] if z else -1, choice.get(group, []) if group != 0xffffffff else []]
    for k, c in base['turn'].items():
        if ends.get(k, [None])[0] != c: told.append(f'hand-in {k}: the packages say {ends.get(k)}, the table {c}')
    for k, c in base['quests'].items():
        if offers.get(k, [None])[0] != c: told.append(f'offer {k}: the packages say {offers.get(k)}, the table {c}')
    return dict(base, items=items, ends=ends, offers=offers), told
if __name__ == '__main__':
    a, b = (sys.argv[2:4] if len(sys.argv) > 3 else [R / 'server/data/jobs-base.json'] * 2); r, told = read(sys.argv[1], json.loads(Path(a).read_text(encoding='utf-8')))
    Path(str(b) + '.new').write_text(json.dumps(r, separators=(',', ':')), encoding='utf-8'); os.replace(str(b) + '.new', b); I = r['items']
    print(len(I), 'items,', sum(1 for i in I.values() if i.get('far')), 'of them new;', len(r['ends']), 'hand-ins,', sum(bool(x[2]) for x in r['ends'].values()), 'with something to choose or get;', len(r['offers']), 'offers;', sum(1 for i in I.values() if 'key' in i and i['key'] != 100 * (i['line'][1] + 1)), 'steps whose value is not 100, 200 ..'); [print('  ', x) for x in told]
