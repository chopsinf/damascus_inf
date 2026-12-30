# SPDX-License-Identifier: GPL-2.0-or-later
"""Every node of the Crucible page (PAGE in shim/src/director.rs) opens a list our server knows, has rules and maps for, and the test players follow into: a node whose search finds nobody must not stand there. pagetest.py"""
import json, os, re, sys; from pathlib import Path; R = Path(__file__).resolve().parent.parent; sys.dont_write_bytecode = True; sys.path.insert(0, str(R / 'server')); import activity, match
ENTRY = {0: 343, 1: 352, 2: 353, 4: 351, 6: 354, 8: 355, 3: 344, 5: 345, 7: 348, 9: 350, 10: 349, 11: 346, 12: 356, 13: 347, 14: 369, 15: 366, 16: 358, 17: 357, 18: 359, 19: 361}; PRIVATE = 20      # the page's entries and their activities (xboxone_investment_globals_0130_6, entry 73)
src = (R / 'shim/src/director.rs').read_text(encoding='utf-8'); number = {k: int(v) for k, v in re.findall(r'const ([A-Z_]+): usize = (\d+);', src)}; page = [number[x] for x in re.findall(r'\(([A-Z_]+), \d+, \d+\)', src.split('const PAGE')[1].split('];')[0])]; week = [number[x] for x in re.findall(r'[A-Z_]+', src.split('const WEEKLY: [usize; 5] = [')[1].split(']')[0])]; banner = [int(x) for x in src.split('const BANNER: [usize; 5] = [')[1].split(']')[0].split(',')]
assert len(set(week)) == len(set(banner)) == 5 and not {*week, *banner, number['TRIALS']} & set(page), 'the main node'; page += [number['TRIALS'], *week, *banner]      # what the main node can show, by the calendar
hashes = {int(l.split('\t')[0]): int(l.split('\t')[1], 16) for l in (R / 'server/data/activities.tsv').read_text(encoding='utf-8').splitlines() if l.split('\t')[0].isdigit()}
follow = {int(a, 16): b for a, b in re.findall(r"(0x[0-9a-f]{8}): '(\w+)'", (R / 'tools/regroup.py').read_text(encoding='utf-8'))}; search = {a: int(b) for a, b in re.findall(r'\("(\w+)", (\d+)\)', (R / 'shim/src/search.rs').read_text(encoding='utf-8'))}
pools = json.loads((R / 'server/data/pools.json').read_text(encoding='utf-8')); assert len(page) >= 7 and PRIVATE in page, page
for e in page:
    if e == PRIVATE: continue
    n = ENTRY[e]; h = hashes[n]; name = activity.named(h); assert h in activity.lists(), f'{name}: the server does not know it'; assert match.base(name) in match.MODES, f'{name}: no rules'; assert pools.get(name) or pools['year2'], f'{name}: no maps'
    assert h in follow, f'{name}: no test player follows'; assert search.get(follow[h], int(follow[h]) if follow[h].isdigit() else None) == n, f'{name}: `search {follow[h]}` goes elsewhere'
print(f'page test: pass, {len(page)} nodes')
