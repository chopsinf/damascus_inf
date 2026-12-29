# SPDX-License-Identifier: GPL-2.0-or-later
"""One against three and two against three in Trials, on a star and at home, without a game (the user, 29 Dec 2026: it has to stay possible). "Enemy team" gives three opponents to whoever is alone and to a fireteam of two, and nobody to help them: nothing here may even the teams out. How good the three are comes from their names, as always (tools/squad.py skill()), so nothing is asked about it here."""
import os, sys, tempfile; from pathlib import Path
R = Path(__file__).resolve().parent.parent; D = tempfile.mkdtemp(); [os.environ.pop(k) for k in list(os.environ) if k.startswith('D1_') or k == 'STAND_IN']; os.environ.update(D1_USER=D, D1_ME='7', D1_PARTY='1', D1_FIRETEAM='1'); sys.path[:0] = [str(R / 'server'), str(R / 'tools')]
import near, star, lineup
TRIALS = 0xc0c6e343; FREE = [2, 3, 4, 5, 6, 20, 21, 22, 23, 24, 25]; near.watch = lambda: None; bad = 0
def ok(what, is_, want):
    global bad; bad += is_ != want; print('ok ' if is_ == want else 'BAD', what, is_, '' if is_ == want else f'and not {want}')
def seats(ways, teams, there):
    """-> what counts for the group, the players its match waits for, the bots in it"""
    near.teams = lambda: teams; near.UP['way'] = {n: w.encode() for n, w in ways.items()}; g = star.Group(TRIALS); g.people = list(ways); g.lead = g.people[0]; g.way = star.way(g); n, bots = star.seats(g, FREE[:there]); return g.way, n, len(bots)
for there in (11, 5, 3):
    ok(f'star, {there} bots: one person has three opponents', seats({7: 'enemy'}, {7: 7}, there), ('enemy', 4, 3))
    for mate in ('both', 'mine', 'off', ''): ok(f'star, {there} bots: a fireteam of two has three, though the mate says {mate or "nothing"}', seats({7: 'enemy', 8: mate}, {7: 7, 8: 7}, there), ('enemy', 5, 3))
    ok(f'star, {there} bots: a fireteam of three has three', seats({7: 'enemy', 8: '', 9: 'both'}, {7: 7, 8: 7, 9: 7}, there), ('enemy', 6, 3))
for there, n in ((11, 4), (5, 4), (3, 2)): w, all_, bots = seats({7: 'enemy', 8: 'enemy'}, {7: 7, 8: 8}, there); ok(f'star, {there} bots: two who do not know each other have even sides', (all_, bots), (2 + n, n))
near.copies = lambda: [*FREE, 8, 9]; near.SOUGHT[:] = TRIALS, 0.0
for there in (11, 5, 3):
    near.party = lambda: dict(state='hosting', me=7, host=7, person=7, carrier=0, nogame=False, bots=11, expect=FREE[:there], there=[])
    for way, l in (('enemy', ((), 4, 3)), ('enemy', ((8,), 5, 3)), ('enemy', ((8, 9), 6, 3))):
        Path(D, 'lineup.txt').write_text(way); near.UP['copies'] = {*FREE[:there], *l[0]}; c = lineup.cast(); ok(f'home, {there} bots, {1 + len(l[0])} on one side: three opponents', (c[0], len(c[1])), l[1:])
print('lowman test:', 'pass' if not bad else f'{bad} BAD'); sys.exit(bool(bad))
