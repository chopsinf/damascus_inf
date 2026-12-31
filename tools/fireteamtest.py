# SPDX-License-Identifier: GPL-2.0-or-later
"""Real fireteams on the server's side, without a game (server/fireteam.py): families 6 and 7, whose search counts for a follower, the watch on somebody's family, and that nothing of it is there without the switch."""
import json, os, struct, subprocess, sys, tempfile, time; from pathlib import Path
R = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(R / 'server'))
def on():
    import bap, fireteam, near, objects, star; A = fireteam.LETTERS; sid, sec, key, adr = (bytes(range(k, k + n)) for k, n in ((1, 18), (40, 8), (60, 16), (90, 36)))
    def words(b): v = int.from_bytes(b, 'little'); return ''.join(A[v >> 5 * i & 31] for i in range((8 * len(b) + 4) // 5))
    t = ''.join(map(words, (sid, sec, key, b'\x24\0', adr))); assert fireteam.record(t) == sec + adr + key + sid; assert fireteam.record(t[:-1]) is None and fireteam.record('') is None and fireteam.record(t + '0') is None and fireteam.record('!' * len(t)) is None
    me = near.ACCOUNT + (near.OFF << 32); held = {'sess': f'12\t5\t{{"PartyNonce":"68CA5AF7-F6B52D97","TransportDescription":"{t}"}}\n'.encode()}; near.session = lambda n: held.get(n, b'')
    assert fireteam.delivery(7) is None, 'no session yet'; fireteam.MINE[:] = 'sess', True; d = fireteam.delivery(7); assert near.whole(d, 7, me); held['sess'] = held['sess'].replace(b'2D97', b'2D98'); assert near.whole(fireteam.delivery(7), 7, me) and fireteam.delivery(7) != d, 'the nonce is in it'; held['sess'] = b'12\t5\t{}\n'; assert fireteam.delivery(7) is None, 'a session without a record'; assert near.whole(fireteam.delivery(6), 6, me)
    people = {7: 7, 8: 7, 9: 0}; near.party = lambda: dict(teams=people); st = ['setup:orbit']; near.state = lambda: st[0]; sess = [b'sess']; near.ask = lambda n, q, *a: sess[0] if q == 'ft' else json.dumps(dict(sought='40cb1b93', since='12')).encode() if q == 'now' else None
    assert near.mates() == {7, 8} and fireteam.told(b'own\t1') == b'7\tsess' and fireteam.group() == 8; assert fireteam.told(b'sess\t1') == b'7\tsess' and fireteam.group() == 7, 'one row of the roster once they are together'
    sess[0] = None; fireteam.told(b'sess\t1'); st[0] = 'setup:matchmaking'; fireteam.told(b'sess\t0'); assert near.SOUGHT[0] == 0x40cb1b93, 'the leader was out of orbit first: their search is ours'; near.SOUGHT[:] = 0, 0.0; fireteam.told(b'own\t0'); assert not near.SOUGHT[0], 'another session: not with them any more'
    people[8] = 0; assert fireteam.told(b'own\t1') == b'-\t' and near.mates() == {8}
    people.update({7: 8, 8: 8}); assert fireteam.told(b'own\t1') == b'8\town'; people.update({7: 0, 8: 0}); assert fireteam.told(b'own\t1') == b'-\tstay', 'we led it and the other one is on their own: our game stays as it is'; people.update({7: 8, 8: 8, 9: 8}); fireteam.told(b'own\t1'); people.update({7: 7, 8: 0, 9: 7}); assert fireteam.told(b'own\t1') == b'-\t', 'we led it and have left the others'; people[9] = 0
    people.update({7: 7, 8: 7}); g = star.Group(0x40cb1b93); g.way = 'both'; go = lambda p, f: (setattr(g, 'people', p), star.seats(g, f))[1]; assert go([7, 8], []) == (3, ()), 'one more is missing'; assert go([7, 8, 9], []) == (3, ()); n, b = go([7, 8], [2, 3, 4, 5, 6]); assert (n, len(b)) == (6, 4), 'three on each side'
    s = object.__new__(bap.__dict__[next(k for k, v in vars(bap).items() if isinstance(v, type) and hasattr(v, 'keep'))]); s.seen = {}; s.over = False; s.lock = __import__('threading').RLock(); said = []; s.push = lambda d, w, *a: said.append(d); now = [b'one']; near.delivery = lambda f, r: now[0]
    s.follow(7, 5, b'one'); time.sleep(.1); now[0] = b'two'; time.sleep(2.2); assert said == [b'two'], said; s.seen.pop((7, 5)); now[0] = b'three'; time.sleep(2.2); assert said == [b'two'], 'watched no longer'
def joins():
    """Said yes and not in yet: the 1-second case of 28 Dec 2026 (the leader searches while the other game still knocks), somebody who never gets in, one who goes while joining, and versions that cannot say it."""
    import types; sys.path.insert(0, str(R / 'tools')); import fireteams, near, star, fireteam; now = [1000.0]; fireteams.time = types.SimpleNamespace(time=lambda: now[0]); t = fireteams.Fireteams(); [t.here(n, b'%d' % n) for n in (10, 11, 26, 7)]; [t.order(n, 'tells') for n in (10, 11, 26)]
    came = lambda n: t.words.get(n, [0, '', 0])[1:]; coming = lambda: t.told()[2]; P = {}; near.party = lambda: P
    def world(): t.tidy(); P.update(state='hosting', me=31, teams={n: t.lead(n) for n in (7, 10, 11, 26)}, coming=frozenset(coming()))
    t.order(10, 'invite', 11); t.order(11, 'accept', 10); assert t.l == [[10, 11]] and coming() == [11] and came(10) == ['', 0], 'a place, and nobody is told that they are in'; t.order(11, 'in'); assert not coming() and came(10) == ['came', 11]; t.order(11, 'in'); assert t.words[10][0] == 1, 'said once'
    # one second before the leader searches
    t.order(10, 'invite', 26); t.order(26, 'accept', 10); world(); assert t.lead(26) == 10 and star.mates(10) == [11] and star.mates(26) == [], 'nobody waits in a match for 26'
    g = star.Group(0x40cb1b93); g.way = 'off'; g.people = [10, 11]; assert star.seats(g, []) == (3, ()), 'two and an opponent, without 26'
    now[0] += 1; t.order(26, 'coming'); assert t.coming[26] == 1000, 'refused and trying again: the same wait'; now[0] += 300; t.tidy(); assert coming() == [26], 'their game would say it: no time makes them somebody who is in'; t.order(26, 'in'); world(); assert star.mates(10) == [11, 26] and came(11) == ['came', 26]
    t.order(26, 'coming'); world(); assert star.mates(10) == [11], 'their game was started afresh: not in any more'; t.order(26, 'leave'); assert not coming() and t.l == [[10, 11]] and came(10) == ['left', 26], 'gone while joining'
    # whose word counts
    t.order(26, 'join', 10); t.order(11, 'in', 26); t.order(7, 'in', 26); t.order(26, 'in', 11); assert coming() == [26], 'nobody but they themselves and the leader'; t.order(10, 'in', 26); assert not coming(), 'the leader sees them in the game'; t.order(10, 'coming'); t.order(7, 'coming'); assert not coming(), 'not for whoever leads or is alone'
    # versions from before: 7 says nothing
    t.order(7, 'join', 10); assert coming() == [7]; t.order(7, 'in'); assert coming() == [7]; now[0] += fireteams.SURE + 1; t.tidy(); assert not coming() and came(10) == ['came', 7], 'nobody saw them come: after half a minute they count, as before'
    t = fireteams.Fireteams(); [t.here(n, b'%d' % n) for n in (7, 8)]; t.order(8, 'join', 7); assert t.l == [[7, 8]] and not coming() and came(7) == ['came', 8], 'two of them: as it was'
    # the leader goes while somebody is still coming
    t = fireteams.Fireteams(); [(t.here(n, b'%d' % n), t.order(n, 'tells')) for n in (7, 8, 9, 10)]; t.order(8, 'join', 7); t.order(9, 'join', 7); t.order(9, 'in'); t.order(7, 'leave'); assert t.l == [[9, 8]] and coming() == [8], 'who is in leads'; t.order(9, 'leave'); assert t.l == [] and coming() == []
    t.order(8, 'join', 7); t.away(8); t.here(8, b'8'); assert coming() == [8] and 8 not in t.tells, 'the line broke: the place stays, and their game says it once more'; t.drop(8); assert not coming()
    # our own server: with the leader's session named since the first try, but not in
    P.clear(); P.update(state='joined', me=near.ME, teams={7: 7, 8: 7}, coming=frozenset({8})); near.ask = lambda n, q, *a: b'sess' if q == 'ft' else None; near.state = lambda: 'setup:orbit'; assert fireteam.told(b'sess\t1') == b'7\tsess' and fireteam.group() == 8 and near.mates() == {8}; P['coming'] = frozenset(); fireteam.told(b'sess\t1'); assert fireteam.group() == 7 and near.mates() == {7, 8}
def says():
    """What stands in party.txt and goes over the line."""
    sys.path.insert(0, str(R / 'tools')); import bridge, party, near; x = dict(name='Mini', people=[[7, 'Me', 'orbit', 7, 0], [8, 'Anna', 'orbit', 7, 0]], can=['bring', 'in', 'fly'], coming=[8, 'x', 999, True], knows=False); r = bridge.star_told(x); assert (r['can'], r['coming'], r['knows']) == (['bring', 'in'], [8], False), r; o = bridge.star_told(dict(x, can=['bring'], coming=None, knows=None)); assert (o['can'], o['coming'], o['knows']) == (['bring'], [], False), 'a star from before'
    p = object.__new__(party.Party); p.state, p.last = 'joined', dict(star=r); sent = []; p.tell = sent.append; p.able(); p.able(); assert [json.loads(y[5:]) for y in sent] == [dict(do='tells', n=0)], 'once in three seconds'; p.abled = 0; r['knows'] = True; p.able(); p.last = dict(star=o); p.able(); assert len(sent) == 1, 'it knows, and an old one is not asked'
    os.environ['D1_FIRETEAM'] = '0'; p.last = dict(star=dict(r, knows=False)); p.able(); assert len(sent) == 1, 'real fireteams are off: our game would never say it'
    n = []; p.say = n.append; [p.order(w) for w in ('fireteam in', 'in 8', 'Fireteam coming')]; assert [json.loads(y[5:]) for y in sent[1:]] == [dict(do='in', n=0), dict(do='in', n=8), dict(do='coming', n=0)]
    f = Path(os.environ['D1_USER']) / 'party.txt'; f.write_text('person\t7\tMe\torbit\t7\t-\tyou\nperson\t8\tAnna\torbit\t7\t-\tfriend\ncoming\t8\nstate\tjoined\nme\t8\nperson\t8\nhost\t31\n', encoding='utf-8'); near.NOW[:3] = 0, None, near.NOW[2]; assert near.party()['coming'] == {8} and near.teams() == {7: 7, 8: 0}
def off():
    import fireteam, near; q = lambda *a: near.answer(*a, lambda *a: None, ip='127.0.0.8'); assert fireteam.delivery(6) is None and fireteam.delivery(7) is None and fireteam.group() == near.ME
    for p, x in (('ft', ''), ('fireteam', b'x\t1'), ('number', '1'), ('friends', ''), ('xuid', '')): assert not q(p, x), p
def told():
    """Who invited hears the no: in the game by a line `told` of its own, once each time; who comes and goes makes none, and what was said before we were there neither."""
    sys.path.insert(0, str(R / 'tools')); import party; p = object.__new__(party.Party); p.me, p.words, p.docked = 7, '', True; notes = []; p.say = notes.append; p.line = lambda d: ''; x = dict(name='Mini', people=[[7, 'Me', 'orbit', 0, 0], [8, 'Anna', 'orbit', 0, 0]])
    def star(w): x['say'] = w; p.starlit(x, {}); return getattr(p, 'tale', None)
    assert star([3, 'declined', 8]) is None and not notes, 'from before'; assert star([4, 'declined', 8]) == (4, 'Anna would rather not join right now.'); assert star([4, 'declined', 8])[0] == 4 and len(notes) == 1; assert star([5, 'came', 8])[0] == 4 and len(notes) == 2; assert star([6, 'declined', 8])[0] == 6
if sys.argv[1:]: globals()[sys.argv[1]]()
else:
    D = tempfile.mkdtemp()
    for w, e in (('on', dict(D1_FIRETEAM='1')), ('off', {}), ('told', dict(D1_FIRETEAM='1')), ('joins', dict(D1_FIRETEAM='1')), ('says', dict(D1_FIRETEAM='1'))): subprocess.run([sys.executable, __file__, w], check=True, env=dict({k: v for k, v in os.environ.items() if not k.startswith('D1_')}, D1_USER=D, D1_ME='8', D1_PARTY='1', **e))
    print('fireteam test: pass')
