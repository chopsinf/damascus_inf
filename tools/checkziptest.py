# SPDX-License-Identifier: GPL-2.0-or-later
"""checkzip.py finds what is planted: checkziptest.py. An owner made up in a scratch folder, one zip for each thing that must never be in one; a harmless zip has to pass. Reads nothing of the real owner's."""
import json, os, sys, tempfile, zipfile; from pathlib import Path
T = Path(tempfile.mkdtemp()); H = T / 'home'; H.mkdir(); os.environ.update(D1_ROOT=str(T), USERNAME='zorblatt', USERPROFILE=str(H), COMPUTERNAME='QUUXTOWER')
def put(f, x): p = T / f; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(x if isinstance(x, bytes) else (x if isinstance(x, str) else json.dumps(x)).encode())
CODE = '-'.join(('K7MQ2', 'XW4RT', '9HJPC', 'B3VND')); SAY = 'The seventh lamp burns only for those who wait.'; WAV = b'RIFF' + bytes(60)
put('user/player.json', dict(name='Frobnicator', clan='Vexing Marmots', tag='VXM')); put('user/account.json', dict(settings='aa' * 50, slots=[dict(gear={'1': 5}), dict(gear={'1': 6})])); put('user/pc-names.txt', 'PLOVERBOX\tthe first PC\n'); put('user/laptop-code.txt', CODE); put('user/playit/address.txt', 'gate.example.test:24454')
put('user/friends.txt', '7\tWaldoGrault\t1\n'); put('user/bots/x.mem', b'\1\2\3' * 40); put('user2/player.json', dict(name='Quill', clan='Socks')); put('user2/who.json', {}); put('server/data/roster.json', dict(players=[dict(name='Quill', clan='Socks')])); put('server/data/flavour.json', {'1': SAY}); put('server/data/jobs.json', dict(items={})); put('server/data/icons.json', dict(items=list(range(50)))); put('server/data/mission/9.json', dict(steps=list(range(60)))); put('server/data/pve/deep/a.json', dict(foes=list(range(70))))
(H / '.gitconfig').write_text('[user]\n\tname = Corge Garply\n\temail = corge@example.test\n')
sys.path.insert(0, str(Path(__file__).resolve().parent)); import checkzip as cz
ACC = dict(character='00', gear={}, nodes={}, flags=[], own=[], settings='bb', active=0, slots=[dict(gear={'1': 9})]); PLAIN = {'LICENSE': 'free', 'server/match.py': 'x = 1  # Quill of Socks, 127.0.0.1, AAAAA-BBBBB-CCCCC-DDDDD', 'start/account.json': json.dumps(ACC), 'start/player.json': '{"name": "Guardian"}'}
def finds(more, less=()):
    f = T / 'x.zip'
    with zipfile.ZipFile(f, 'w') as z: [z.writestr('top/' + n, x) for n, x in {**PLAIN, **more}.items() if n not in less]
    return cz.check(f, say=lambda *a: None)
bad = [] if not (x := finds({})) else [('a harmless zip', x)]; t = lambda x: {'tools/a.py': '# ' + x}
PLANT = {'gamertag': t('by Frobnicator'), 'gamertag in 16 bits': {'tools/a.dat': 'xx'.encode() + 'FROBNICATOR'.encode('utf-16-le')}, 'clan': t('vexing marmots'), 'friend': t('WaldoGrault'), 'user name': t('zorblatt'), 'PC': t('on ploverbox'), 'this PC': t('quuxtower'), 'PC in a file name': {'tools/ploverbox.py': ''}, 'lasting code': t(CODE), 'another code': t('Z' + CODE[1:]),
         'tunnel address': t('gate.example.test'), 'tunnel shape': t('abc-def.at.' + 'ply.gg'), 'home address': t('192.168.' + '4.7'), 'mail': t('someone.else@' + 'gmail.com'), 'git name': t('Corge Garply'), 'folder': t('C:/Users/' + 'whoever/x'), 'folder in bash': t('/c/Users/' + 'whoever/x'), 'token': t('ghp_' + 'a1' * 18), 'sentence of the game': t(SAY.lower()),
         'game table renamed': {'tools/a.tsv': json.dumps(dict(items=list(range(50))))}, 'a mission renamed': {'tools/b.tsv': json.dumps(dict(steps=list(range(60))))}, 'enemies of a world renamed': {'tools/c.tsv': json.dumps(dict(foes=list(range(70))))}, 'memory renamed': {'tools/a.dat': b'\1\2\3' * 40}, 'recording renamed': {'tools/a.dat': WAV}, 'people playing, renamed': {'tools/a.dat': __import__('gzip').compress(b'# play 1 | pvp_x')}, 'people playing, unpacked': {'tools/a.tsv': '# play 1 | pvp_x | Rumble'}, 'picture renamed': {'tools/a.dat': b'\x89PNG\r\n\x1a\n'}, 'a program': {'ours/d1shim.dll': b'MZ' + bytes(50)}, 'new table': {'server/data/new.json': '{}'}, 'pyc': {'tools/__pycache__/a.pyc': 'x'},
         "the owner's settings": {'start/account.json': json.dumps({**ACC, 'settings': 'aa' * 50})}, "the owner's character": {'start/account.json': json.dumps({**ACC, 'slots': [dict(gear={'1': 6})]})}, 'a played account': {'start/account.json': json.dumps({**ACC, 'career': 1})}, 'a named player': {'start/player.json': '{"name": "Bob"}'},
         'missing module': {'play.py': 'import elsewhere'}, 'missing table': {'play.py': '', 'server/match.py': 'f("data", "gone.tsv")'}, **{n: {n: 'x'} for n in ('server/data/' + f for f in cz.GAMES)},
         **{n: {n: 'x'} for n in ('user/recipes.bin', 'tools/recipes-maps.bin', 'user2/next.json', 'logs/seq/lately.json', 'user/more.txt', 'user/lineup.txt', 'user/chat.txt', 'tools/chat.out.now', 'server/data/paths/a.you', 'server/data/paths/a.lanes', 'user/bots/a.falls', 'logs/a.log', 'logs/a.wav', 'logs/play/pvp_x-1230-101010.play.gz', 'logs/play/a.play.gz.part', 'user/record-play.txt', 'user/record-my-walks.txt', 'server/data/lessons.json', 'tools/laptop.json', 'tools/invite.txt', 'user/pc-names.txt', 'shim/a.asm')}}
bad += [(k, 'NOT FOUND') for k, x in PLANT.items() if not finds(x)]
if not finds({}, ['LICENSE']): bad.append(('no licence', 'NOT FOUND'))
# the release: programs only in their places, vouched for, and looked into (damascus_inf.exe and the small Python)
import hashlib, io
def pack(l): b = io.BytesIO(); z = zipfile.ZipFile(b, 'w', zipfile.ZIP_DEFLATED); [z.writestr(n, x) for n, x in l.items()]; z.close(); return b.getvalue()
def release(more, vouched=True):
    f = T / 'x.zip'; l = {'app/LICENSE': 'free', **more}
    with zipfile.ZipFile(f, 'w') as z: [z.writestr(n, x) for n, x in l.items()]
    return cz.check(f, say=lambda *a: None, programs={n: hashlib.sha256(x if isinstance(x, bytes) else x.encode()).hexdigest() for n, x in l.items()} if vouched else None)
os.environ['D1_PACK_STORY'] = '0'      # without the missions, as until 0.1.28
EXE, LIB = b'MZ' + bytes(60), pack({'os.pyc': 'fine'}); real = (Path(sys.base_prefix) / 'python.exe').read_bytes()
if x := release({'damascus_inf.exe': EXE, 'app/python/python314.zip': LIB, 'app/python/python.exe': real}): bad.append(('a harmless release', x))
if not release({'damascus_inf.exe': EXE}, False): bad.append(('a program nobody vouches for', 'NOT FOUND'))
WRONG = {'a name in damascus_inf.exe': {'damascus_inf.exe': EXE + 'zorblatt'.encode('utf-16-le')}, 'a name deep in the library': {'app/python/python314.zip': pack({'os.pyc': 'x' * 999 + 'Zorblatt'})}, 'a folder in the library': {'app/python/python314.zip': pack({'os.pyc': 'C:\\Users\\someone\\Lib'})}, 'a source in the library': {'app/python/python314.zip': pack({'os.py': 'x'})},
         'another Python': {'app/python/python.exe': EXE}, 'a program elsewhere': {'app/tools/a.exe': EXE}, 'the game': {'app/run/tiger_release_final.exe': EXE}, 'a zip elsewhere': {'app/tools/python314.zip': LIB}, 'a mission script': {'app/server/script/run.py': 'x = 1'}, 'what the missions need': {'app/tools/scriptdata.py': 'x = 1'}, 'what runs the missions': {'app/server/mission.py': 'x = 1'}, 'enemies of a world': {'app/server/data/pve/a.json': '{}'}, 'a mission by steps': {'app/server/data/mission/164.json': '{}'}, 'beside a test flight': {'app/tools/flights/306-places.json': '{}'}}
bad += [(k, 'NOT FOUND') for k, x in WRONG.items() if not release(x)]; PLANT.update(WRONG)
# by itself (since 0.1.29) the tables no PC can make go along, those made out of the game still never
os.environ.pop('D1_PACK_STORY'); put('server/data/pve/plans.json', dict(steps=list(range(80)))); fine = {'app/' + n: json.dumps(dict(steps=list(range(80)))) for n in cz.WITH}
if x := release(fine): bad.append(('the tables of the missions', x))
if x := release({'repo/' + n: v for n, v in ((k.removeprefix('app/'), v) for k, v in fine.items())}): bad.append(('the tables of the missions in the source', x))
bad += [(n + ' in the source', 'NOT FOUND') for n in ('pve/a.json', 'newborn.json', 'missions.tsv', 'itemfacts.tsv', 'mission/9.json') if not release({'repo/server/data/' + n: '{}'})]
bad += [(n + ' with the missions', 'NOT FOUND') for n in ('pve/a.json', 'newborn.json', 'missions.tsv', 'payouts.tsv', 'jobs-more.json', 'shop.tsv', 'mission/9.json') if not release({'app/server/data/' + n: '{}'})]; os.environ['D1_PACK_STORY'] = '0'
bad += [(n, 'NOT FOUND') for n in cz.WITH if not release({'app/' + n: '{}'})]
os.remove(T / 'user/player.json'); finds({}) or bad.append(("without the owner's files", 'passed'))
print('checkzip test:', f'pass, {len(PLANT) + 2} planted things found' if not bad else f'FAIL {bad}'); sys.exit(bool(bad))
