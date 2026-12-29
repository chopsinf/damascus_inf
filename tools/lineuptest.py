# SPDX-License-Identifier: GPL-2.0-or-later
"""The bots modifier on the servers' side, without a game: who waits for how many, who finds whom."""
import os, sys, tempfile; from pathlib import Path
R = Path(__file__).resolve().parent.parent; D = tempfile.mkdtemp(); os.environ.update(D1_USER=D, D1_ME='13', D1_PERSON='13', D1_BOTS='9,10,11,12'); os.environ.pop('D1_MIN_PLAYERS', None); sys.path.insert(0, str(R / 'server'))
import near, lineup, activity, schema
near.watch = lambda: None      # not the copies that happen to run on this PC
class T:
    log = staticmethod(lambda *a: None)
def way(w): open(os.path.join(D, 'lineup.txt'), 'w').write(w)
want = {'both': (6, [9, 10, 11, 12]), 'enemy': (4, [9, 10, 11]), 'mine': (4, [9, 10]), 'off': (2, [])}
for w, x in want.items():
    way(w); assert lineup.cast() == x, (w, lineup.cast()); assert activity.few() == x[0]
    near.adverts = lambda: [dict(what=5, slot=0, session='aa', name='bb', copy=n, way='enemy') for n in (9, 12)]
    said = []; T.log = staticmethod(said.append); activity.matchmaking(T, schema.enc([(2, 1), (5, 5)]) if hasattr(schema, 'enc') else bytes([0x10, 1, 0x28, 5])); found = said[-1].split(': ')[-1]
    assert found == ('copy 9' if w == 'enemy' else 'nobody found'), (w, found)
    assert activity.matchmaking(T, bytes([0x10, 4])) and activity.WAY[0] == w      # the settings for a match
# several people: guests 7 and 8 are here too, then also 9 to 11
for here, l in (({7, 8}, {'both': (6, 3), 'enemy': (6, 3), 'mine': (5, 2), 'off': (3, 0), '': (3, 0)}), ({7, 12}, {'both': (6, 4), 'off': (2, 0), '': (6, 4)}), ({7, 8, 9, 10, 11, 12}, {'both': (6, 0), 'enemy': (6, 0), 'mine': (6, 0), 'off': (6, 0), '': (6, 0)})):
    near.UP['copies'] = here
    for w, (n, k) in l.items(): way(w); c = lineup.cast(); assert (c[0], len(c[1])) == (n, k), ('three people or more', here, w, c)
# a friend who is here but does not look for a match: their place is kept for 45 seconds, then a bot takes it
import time
way('both'); near.UP['copies'] = {7, 8}
for mine, since, bots in ((10, {7: b'never', 8: b'4'}, 3), (60, {7: b'never', 8: b'50'}, 4), (60, {7: b'900', 8: b'2000'}, 4), (60, {}, 3), (60, {7: b'30', 8: b'40'}, 3), (400, {7: b'390', 8: b'410'}, 3)):
    near.SOUGHT[:] = 5, time.time() - mine; near.UP['since'] = since; c = lineup.cast(); assert (c[0], len(c[1])) == (6, bots), ('idle friends', mine, since, c)
way('enemy'); near.UP['copies'] = {7}; near.SOUGHT[:] = 5, time.time() - 60; near.UP['since'] = {7: b'never'}; c = lineup.cast(); assert (c[0], len(c[1])) == (4, 3), ('enemy: a friend in orbit is not waited for', c); near.UP['since'] = {7: b'50'}; c = lineup.cast(); assert (c[0], len(c[1])) == (5, 3), ('enemy: two against three', c); way('both')
near.SOUGHT[:] = 0, 0.0; near.UP['since'] = {}
print('lineup test: pass')
