# SPDX-License-Identifier: GPL-2.0-or-later
"""What must never be in a zip that leaves this PC, and the look through a finished one: checkzip.py FILE.zip ..   Ends with 1 and says NOT CLEAN when anything is found.
Used by make_kit.py and make_source.py too: they pack under another name and only a clean zip gets the real one.
checkzip.py list FILE: writes down what a machine of the owner's without the project's private folders (the Mac mini) needs to look as well; private, like the signing key. D1_PRIVATE=FILE uses it. D1_NO_OWNER=1: a strange machine that only builds; the look for private words then comes later, at home.
The private words are read from the owner's own files each time. They are not written here, and a find names its kind, file and line, never the word."""
import ast, fnmatch, hashlib, json, os, re, socket, sys, zipfile; from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent)); from shapes import SHAPES
R = Path(os.environ.get('D1_ROOT') or Path(__file__).resolve().parent.parent).resolve()      # D1_ROOT: the project, when this file is tried out from a copy elsewhere

# ---- names of files. What is in server/data has to be named here: a new file there stops the packing until somebody has decided
DATA = set('CREDITS.md activities.tsv bundles.tsv control.json endgame.txt faces.json fields.tsv gates.json gear.json guns.json incidents.tsv items.tsv jobs-base.json locked-dyes.tsv matchmaking.json modes.json names.json options.json ornaments.tsv places.json pools.json presets.json quality.json rewards.json '
           'ground.bin rift.json rolls.json roster.json schemas.tsv scripts.zip slice-sets.tsv steps.tsv tower.tsv trees.tsv uncounted.tsv worlds.tsv geared unarmed zones paths'.split())      # uncounted.tsv: numbers of cards and, in our own words, what is still missing (server/shelf.py)
GAMES = set('catalogue.json flavour.json jobs.json icons.bin icons.json drip.json banners.bin '
            'collected.tsv events.tsv flags.tsv itemfacts.tsv jobs-more-base.json jobs-more.json mission missions.tsv newborn.json partysize.tsv payouts.tsv pve shop.tsv newborn-base.json firstclear.tsv landings.tsv raidpoints.tsv raidloot.tsv events-ps4.tsv ranks.tsv fieldtests.tsv social.tsv engrams.tsv killranks.tsv killunits.tsv killtags.tsv gearxp.json killxp.tsv queststeps.tsv engram-base.json engram-drops.tsv'.split())      # pictures and texts of the game: whoever has the game can make them, nobody gets them from us. The second line, all for what lies outside the Crucible: numbers and names read out of the game too, whole folders among them
WITH = {f'server/data/{n}' for n in 'collected.tsv events.tsv firstclear.tsv landings.tsv jobs-more-base.json newborn-base.json raidloot.tsv engram-base.json engram-drops.tsv killxp.tsv queststeps.tsv pve/plans.json pve/retail.json mission/164.json mission/165.json mission/167.json'.split()}      # of these the only ones that may go along, and not with D1_PACK_STORY=0: tables of Project Tiger's (GPL-2.0-or-later, CREDITS.md) that stand in no file of the game, so no player's PC can make them (tools/worldbook.py, COMES)
PATHS = ('.nav', '.net', '.leap', '.starts', '.bad', '.txt')                                                # of server/data/paths; .you, .lanes and .falls are a person's own ways
NEVER = {'the game or its pictures and texts': [*GAMES, 'icons-*', 'banner.bin', 'recipes*.bin', 'pipes2-*', 'pipelines-*', '*.pkg', '*.xvd', '*.exe', '*.asm', '*.dis', '*.spv', 'all-items.tsv', 'trees.json', 'items.json', 'perks.tsv', 'content-list.bin'],
         'an account or something a player wrote or did': ['account*', '*player.json', 'own.txt', 'who.json', 'who.txt', 'next.json', 'lately.json', 'more.txt', 'mine.txt', 'start.txt', 'peek.txt*', 'ship.txt', 'standing.txt', 'builder.txt', 'loadouts.txt', 'closet.txt*', 'closet.out*', 'closet.say*', 'dismantled.json', 'deleted.json', 'lineup.txt',
                                                           'lineup.now', 'party.txt', 'party.do', 'party.new', 'evening.txt', 'crew.txt', 'carry.json', 'carry.new', 'number.txt', 'maps.txt', 'chat.txt*', 'chat.out*', 'friends.txt', 'friend.txt', 'controls.txt', 'video.txt', 'mouse.txt', 'pad.txt', 'pace.txt', 'bots.txt', 'console_id.bin', 'report.ask*', 'report.say', 'report.bmp*', 'd1-report-*', 'session-*', 'logs.txt', 'host-request.*', '*-dim.txt', '*.you', '*.lanes', '*.falls', '*.mem', 'you-*'],
         'a way in, or a name of a PC': ['laptop.json', 'laptop-code*', '*-pair.txt', 'razer-code*', 'claude-tester*', 'invite*', 'address.txt', 'away.txt', 'last.txt', 'pc-names*', 'playit*', 'playit.pid', 'evening.txt', '*.pem', '*.key', '.env', 'id_rsa*'],
         'a log or a recording': ['*.log', '*.out', '*.rec', '*.play', '*.play.*', 'record-*.txt', 'lessons.json', '*.trk', '*.track', '*.walked', '*.wav', '*.ogg', '*.mp3', '*.flac', '*.wem', '*.bnk', '*.mp4', '*.mkv', '*.gif', '*.png', '*.jpg', '*.jpeg', '*.bmp', '*.webp', '*.dds', '*.tga'],
         'left over from building': ['*.pyc', '*.pdb', '*.obj', '*.lib', '*.orig', '*.rej', '*.bak', '*.zip', '*.pkl']}
FOLDERS = {'__pycache__', 'target', 'game', 'run', 'latest', 'laptop', 'playit', 'zip27', 'port', 'shots', 'reports', 'facts', 'open', 'pvefacts', 'pveopen', 'flights'}      # facts, open: what tools/scriptdata.py and tools/openworlddata.py read out of one's own game; the last three: the same, laid beside a test flight
FINE = {'user7/account.json', 'user7/player.json', 'start/account.json', 'start/player.json'}      # made up for whoever unpacks it; looked at in people()
BOOKS = ('tools/catalogue.py', 'tools/gridbook.py', 'tools/gearbook.py', 'tools/mem.py', 'tools/flavour.py', 'tools/jobwords.py', *(f'tools/ui/{f}.py' for f in ('pkg', 'texts', 'icons', 'banners')), *(f'logs/perks/catalogue/{f}.py' for f in ('build', 'texts', 'pkg')), 'logs/iat.json')      # what tools/kit/books.py needs to make the texts and pictures out of the guest's own game files
OURS = ('d1shim.dll', 'kernelx.dll', 'd1ntx.dll', 'etwplus.dll', 'acphal.dll')
MAC = tuple('host.py keep.py star.py server.py relay.py crew_mac.py autostart.sh loopback.sh local.damascus.loopback.plist site/aes_anywhere.py site/sitecustomize.py'.split()) + ('READ ME.md', 'MAKE YOUR OWN STAR.md')      # of mac/, a star: exactly these, as app/tools/mac. Its user folder (keys, invitation, who was there) and everything else beside them stays here
STAR = ['starkeys.[!p]*', 'starplaces*', 'starseats*', '*keys.json*', '*keys.txt*', 'star.txt*', 'invitation*', 'state.json*', 'keep.json*', 'keep.do*', 'keep.log', 'host.say', 'update.say', 'update.bad', 'update.txt', 'journal.json', 'playitd*', '.private']      # what a star, or somebody who joined one, has of their own
SCRIPTS = 'server/data/scripts.zip'      # Project Tiger's mission scripts (tools/packscripts.py): the only zip that may be in a zip, and scripts() looks into it
PROGRAMS = ('damascus_inf.exe', 'app/ours/d1vcx11.dll')      # besides OURS: only at this place, and only the very bytes make_release.py has just made; of app/python/ see foreign()
MAGIC = [(b'\x89PNG\r\n', 'a picture'), (b'\xff\xd8\xff', 'a picture'), (b'GIF8', 'a picture'), (b'DDS ', 'a picture'), (b'ICON', 'a store of pictures'), (b'RIFF', 'a recording or picture'), (b'OggS', 'a recording'), (b'fLaC', 'a recording'), (b'ID3', 'a recording'), (b'BKHD', 'a recording'), (b'PK\x03\x04', 'a zip inside the zip'), (b'\x1f\x8b\x08', 'something packed'), (b'# play 1 |', 'a recording of how people play'), (b'MZ', 'a program')]

SHAPES = [*SHAPES, ('a key to a star, an invitation or an answer', re.compile(rb'\bD1[SJA]-[A-Z2-7]{24,}'))]
NEVER['a way in, or a name of a PC'] += STAR

# ---- words
LIST = json.loads(Path(os.environ['D1_PRIVATE']).read_text('utf-8')) if os.environ.get('D1_PRIVATE') else {}
def read(f, how=json.loads):
    if f in LIST.get('files', {}) and not (R / f).exists(): return how(LIST['files'][f])
    try: return how((R / f).read_text(encoding='utf-8', errors='replace'))
    except (OSError, ValueError): return None
def words():
    """{word: kind}: names, clans, addresses and codes, out of the owner's files."""
    w = dict(LIST.get('words', {})); put = lambda kind, *l: [w.setdefault(x.strip(), kind) for x in l if isinstance(x, str) and x.strip()]
    made = read('server/data/roster.json') or dict(players=[]); invented = {x for p in made['players'] for x in (p.get('name'), p.get('clan'))}; me = read('user/player.json') or {}
    for f in R.glob('user*/player.json'):      # guests in a rehearsal and test players carry names of the roster
        d = read(f) or {}; own = f.parent.name == 'user'; bot = (f.parent / 'who.json').exists() and not own; [put('a name in the game', d[k]) for k in ('name', 'clan') if d.get(k) and (own or d[k] not in invented and not bot)]
    for f in (*R.glob('user*/friends.txt'), *R.glob('logs/laptop/friends.txt')): put('a name of a friend', *[l.split('\t')[1] for l in f.read_text(encoding='utf-8', errors='replace').splitlines() if l.count('\t') and l.split('\t')[1] not in invented - {me.get('name'), me.get('clan')}])
    put('the user name', os.environ.get('USERNAME', ''), Path.home().name); put('a name of a PC', os.environ.get('COMPUTERNAME', ''), socket.gethostname(), *[a for a, _ in PCS])
    for f in ('user/laptop-code.txt', 'user/playit/address.txt'): put('an address or a code', *(read(f, str.split) or []))
    for l in read('user/invite.txt', str.splitlines) or []: put('an address or a code', *l.split('\t')[1:])
    for v in (read('game/laptop/laptop.json') or {}).values(): put('an address or a code', *(v if isinstance(v, list) else [v]))
    put('an address or a code', *[x.rpartition(':')[0] for x in list(w) if re.fullmatch(r'\S+\.\S+:\d+', x)])
    try: put('a name or mail address for git', *re.findall(r'^\s*(?:name|email)\s*=\s*(.+)$', (Path.home() / '.gitconfig').read_text(encoding='utf-8', errors='replace'), re.M))
    except OSError: pass
    return {x: k for x, k in w.items() if len(x) > 2 and not x.isdigit() and x.lower() not in ('laptop', 'guardian', 'player', 'user')}
def pcs(): return [l.split('\t')[:2] for l in (read('user/pc-names.txt', str.splitlines) or []) if '\t' in l]      # names of the owner's PCs and what stands in their place
PCS = pcs()
def pattern(w):
    """Whole words only for short ones: three letters turn up in the middle of anything. As bytes and as Windows' 16-bit letters."""
    b, u = re.escape(w.lower().encode()), re.escape(w.lower().encode('utf-16-le')); return re.compile(b if len(w) > 4 else rb'(?<![a-z0-9_])' + b + rb'(?![a-z0-9_])'), re.compile(u)
def tidy(name, b):
    """Harmless names in our remarks become plain words; whatever is left over is a find."""
    if name.endswith(('.zip', '.bin', '.spv', '.dll', '.nav', '.net')) or '/vendor/' in '/' + name: return b
    if name.endswith('roster.json') and (me := read('user/player.json')):      # some test players are in the owner's clan
        if me.get('clan'): b = b.replace(me['clan'].encode(), b'Lantern Thieves')
        if me.get('tag'): b = b.replace(b'"' + me['tag'].encode() + b'"', b'"LTN"')
    for a, w in PCS: b = re.sub(rb'\b' + re.escape(a.encode()) + rb'\b', w.encode(), b, flags=re.I)
    b = re.sub(rb'\b192\.168\.\d{1,3}\.\d{1,3}\b', b'192.0.2.1', b); return re.sub(rb'([Cc]:[/\\]+|/c/)([Uu]sers[/\\]+)\w+', rb'\1\2someone', b)
def tidy_name(n):
    for a, w in PCS: n = re.sub(re.escape(a), w.replace(' ', '-'), n, flags=re.I)
    return n

# ---- the game's sentences: the first six words of each, looked for in every text
def sentences():
    o = set(LIST.get('sentences', ())); add = lambda t: len(x := re.findall(r"[a-z']+", (t or '').lower())) > 5 and o.add(' '.join(x[:6])); [add(t) for t in (read('server/data/flavour.json') or {}).values()]
    for i in (read('server/data/jobs.json') or {}).get('items', {}).values(): add(i.get('text'))
    for t in (read('server/data/catalogue.json') or {}).get('trees', []): [add(p.get('text')) for n in t['nodes'] for s in n['steps'] for p in s['options']]
    return o
def owners():
    """{size: [files]} of what is private or the game's, to know it again under another name."""
    s = {int(k): list(v) for k, v in LIST.get('owners', {}).items()}; l = [*R.glob('user*/*'), *R.glob('user/bots/*'), *R.glob('user/playit/*'), *R.glob('logs/you/*'), *R.glob('logs/play/*'), *R.glob('logs/laptop/*'), *(q for f in GAMES for p in (R / 'server/data' / f,) for q in (p.rglob('*') if p.is_dir() else (p,)) if os.environ.get('D1_PACK_STORY') == '0' or q.relative_to(R).as_posix() not in WITH), *R.glob('user*/facts/*.json'), *R.glob('server/data/paths/*.you'), *R.glob('server/data/paths/*.lanes'), *R.glob('game/mount/*.exe'), *R.glob('game/xvd/windows/system32/*.dll')]
    known = lambda p: 'laptop' not in p.parts or any(fnmatch.fnmatch(p.name.lower(), x) for v in NEVER.values() for x in v)      # logs/laptop also holds copies of our own programs
    for p in l:
        if p.is_file() and known(p) and (z := p.stat().st_size) > 40: s.setdefault(z, []).append(p)      # an empty file or a single number is nobody's
    return s

def made(new):
    """What the three characters everybody begins with wear: whoever has not changed one of them yet has it in common with the kit, and that is nothing private."""
    try: sys.path[1:1] = [str(R / 'tools'), str(R / 'server')]; import starter, objects as o; return json.loads(json.dumps([new['gear'], *(s['gear'] for s in starter.slots(new['character'], new['flags'], o.CHARACTER))]))
    except Exception: return [new.get('gear')]
def people(name, b, look):
    """An account in the zip: made up, not the owner's."""
    d = json.loads(b); mine = read('user/account.json') or {}; new = read('start/account.json') or {}; bad = []
    if name.endswith('player.json'): return [] if d.get('name') in ('Guardian', '') and not d.get('clan') and not d.get('tag') else ['a player with a name of its own']
    if set(d) - {'character', 'gear', 'nodes', 'flags', 'own', 'settings', 'active', 'slots'}: bad.append('an account with more in it than a new one has: ' + ', '.join(sorted(set(d) - {'character', 'gear', 'nodes', 'flags', 'own', 'settings', 'active', 'slots'})))
    if mine and d.get('settings') == mine.get('settings') != new.get('settings'): bad.append("the owner's settings")
    if mine and any(s.get('gear') == m.get('gear') not in made(new) for s in d.get('slots', []) for m in mine.get('slots', [])): bad.append("a character of the owner's")
    return bad
def complete(names, body):
    """Only for the kit: every module and every table its programs ask for has to be there, or be one that is left out on purpose."""
    have = {n.rpartition('/')[2] for n in names} | {n.split('/')[-2] + '.py' for n in names if n.endswith('/__init__.py')}; bad = []      # a folder with __init__.py is a module too
    for n in names:
        if not n.endswith('.py') or n.startswith('source/'): continue
        t = body[n].decode('utf-8'); at = ast.parse(t)
        mods = {(a.name if isinstance(x, ast.Import) else x.module or '').split('.')[0] for x in ast.walk(at) if isinstance(x, (ast.Import, ast.ImportFrom)) and not getattr(x, 'level', 0) for a in (x.names if isinstance(x, ast.Import) else x.names[:1])}
        bad += [(n, f'needs {m}.py, which is not in the kit') for m in mods if m not in sys.stdlib_module_names and m != 'cryptography' and m + '.py' not in have]
        if n.startswith('server/'): bad += [(n, f'reads data/{f}, which is not in the kit') for f in set(re.findall(r'''["']data["'], ["']([\w.-]+\.\w+)["']''', t)) if f not in have | GAMES]
    return bad
def scripts(b):
    """server/data/scripts.zip: mission scripts as text and their index, nothing else. '' or what is wrong."""
    import io
    try:
        with zipfile.ZipFile(io.BytesIO(b)) as z:
            for i in z.infolist():
                if not re.search(r'\.(bs|es|esp|esu|esh|json)$', i.filename): return i.filename + ' in it is no script'
                d = z.read(i); d.decode('utf-8')
                if m := re.search(rb'[a-z]:[/\\]+users[/\\]+(?!public\b)[a-z0-9._-]{2,}', d.lower()): return 'a folder of a person in ' + i.filename
                if k := next((k for k, p in SHAPES if p.search(d)), ''): return f'{k} in {i.filename}'
    except (zipfile.BadZipFile, UnicodeDecodeError) as e: return 'not to be read: ' + type(e).__name__
    return ''
def foreign(name, b, sums):
    """'' when a program, or the small Python's library, may be there: it was made or copied in this very run, and what is Python's or Microsoft's is, byte for byte, what is installed on this PC or lies in Visual Studio's folder of things to pass on."""
    if hashlib.sha256(b).hexdigest() != (sums or {}).get(name): return 'a program or a zip nobody has vouched for'
    if name in PROGRAMS: return ''
    if not name.startswith('app/python/'): return 'a program in the wrong place'
    base = name.rpartition('/')[2]
    if re.fullmatch(r'python\d+\.zip', base): return ''      # looked into, file by file, in check()
    if hashlib.sha256(b).hexdigest() in (read('tools/python-files.json') or {}).get(base, ()): return ''      # the files of earlier releases, known by their sums
    l = [Path(sys.base_prefix) / base, Path(sys.base_prefix) / 'DLLs' / base, *(q for r in (r'C:\Program Files (x86)', r'C:\Program Files') for q in (Path(r) / 'Microsoft Visual Studio' / '2022').glob(f'*/VC/Redist/MSVC/*/x64/Microsoft.VC143.CRT/{base}'))]
    return '' if any(p.is_file() and p.read_bytes() == b for p in l) else 'a program that is not the one installed here'
def inside(b, P, say_bad):
    """A library of compiled Python: nothing but that in it, no private word, no path of this PC."""
    import io
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        for i in z.infolist():
            if not i.filename.endswith('.pyc'): say_bad(i.filename + ' in it is no compiled Python')
            d = z.read(i); l = d.lower()
            for w, k, p, u in P:
                if p.search(l) or u.search(l) or p.search(i.filename.lower().encode()): say_bad(f'{k} ({len(w)} letters) in {i.filename}')
            if m := re.search(rb'[a-z]:[/\\]+users[/\\]+(?!public\b)[a-z0-9._-]{2,}', l): say_bad(f'a folder of a person in {i.filename}')
STORY = ('server/data/scripts.zip', *(f'tools/{n}.py' for n in 'worldbook scriptdata itemfacts shop partysize missionbook newborn pvedata openworlddata raidloot raidpoints raidevents rankdata fieldtestdata socialdata engramdata killranks killunits killtags'.split()), *(f'server/{f}.py' for f in ('partysize', 'pve', 'mission', 'strike', 'raid', 'openworld', 'hall')))      # the last seven: NAMES of server/beyond.py, which does without them
def digest(p): return bytes.fromhex(p) if isinstance(p, str) else hashlib.sha256(p.read_bytes()).digest()
def make_list(out):
    """All of the above in one file. Of the owner's files only sums, of the account only what people() compares."""
    me, acc = read('user/player.json') or {}, read('user/account.json') or {}; f = {'user/player.json': json.dumps({k: me.get(k) for k in ('name', 'clan', 'tag')}), 'user/account.json': json.dumps(dict(settings=acc.get('settings'), slots=[dict(gear=s.get('gear')) for s in acc.get('slots', [])])), 'user/pc-names.txt': read('user/pc-names.txt', str) or '', 'server/data/flavour.json': '{}'}
    d = dict(files=f, words=words(), sentences=sorted(sentences()), owners={k: [digest(p).hex() for p in v] for k, v in owners().items()}, look=look()); p = Path(out); p.touch(0o600); p.write_text(json.dumps(d), 'utf-8'); print('written:', len(d['words']), 'words,', len(d['sentences']), 'sentences,', sum(map(len, d['owners'].values())), 'sums of files,', len(d['look']), 'words for the last look. PRIVATE.')
def look():
    """The words of the last look by eye: from the list, or the ones the owner's own script logs/seq/lastlook.py has."""
    if LIST: return LIST['look']
    try: t = ast.parse((R / 'logs/seq/lastlook.py').read_text('utf-8'))
    except OSError: return []
    return next(([e.value for e in x.elts if isinstance(e, ast.Constant)] for x in ast.walk(t) if isinstance(x, ast.List) and len(x.elts) > 5), [])
def check(zipname, words_=None, say=print, programs=None, ours=None):
    z = zipfile.ZipFile(zipname); all_ = [i for i in z.infolist() if not i.is_dir()]; W = words() if words_ is None else words_; P = [(w, k, *pattern(w)) for w, k in W.items()]; T = sentences(); S = owners(); bad = []; body = {}; hashes = {}
    missing = [f for f in ('user/player.json', 'server/data/flavour.json', 'user/pc-names.txt') if read(f, str) is None]
    if missing and os.environ.get('D1_NO_OWNER') == '1': say('*** built away from home: NOT YET LOOKED THROUGH for the private words of the owner')
    elif missing: bad.append(('-', 'the owner\'s files are not here, so nothing can be compared: ' + ', '.join(missing)))
    ours = ours if ours is not None else {hashlib.sha256((R / 'run' / f).read_bytes()).digest() for f in OURS if (R / 'run' / f).exists()}
    for i in all_:
        full = i.filename; n = full.partition('/')[2] or full; b = body[n] = z.read(i); parts = n.split('/'); base = parts[-1].lower(); vendor = 'vendor' in parts; line = lambda at: 'line %d' % (b[:at].count(b'\n') + 1)
        # its name
        known = b[:2] in (b'MZ', b'PK') and (full in PROGRAMS or full.startswith('app/python/')) and base not in map(str.lower, OURS)      # one of the few places where a program may be: then it has to be exactly the right one
        if os.environ.get('D1_PACK_STORY') == '0' and full.startswith('app/') and (n in STORY or n.startswith('server/script/')): bad.append((n, 'part of the missions, which do not go along with D1_PACK_STORY=0'))
        if n == SCRIPTS:      # mission scripts: looked into, file by file, for private words too
            known = True
            if why := scripts(b): bad.append((n, why))
            else:
                import io
                with zipfile.ZipFile(io.BytesIO(b)) as y: bad += [(n, f'{k} ({len(w)} letters) in {q}') for q in y.namelist() if (d := y.read(q).lower()) is not None for w, k, p, u in P if p.search(d)]
        elif known and (why := foreign(full, b, programs)): bad.append((n, why))
        if known and b[:2] == b'PK' and n != SCRIPTS: inside(b, P, lambda t: bad.append((n, t)))
        with_ = n in WITH and full.startswith(('app/', 'repo/')) and os.environ.get('D1_PACK_STORY') != '0'
        if n not in FINE and not vendor and not known and not with_: bad += [(n, k) for k, l in NEVER.items() if any(fnmatch.fnmatch(base, x) for x in l)]
        if full.lower().startswith('logs/'): bad.append((full, 'a package of logs: the folder beside the exe is a person\'s own'))
        if set(parts[:-1]) & FOLDERS or parts[0].startswith(('user', 'run')) and n not in FINE: bad.append((n, 'a folder that stays here'))
        if parts[0] == 'mac' or parts[:2] == ['tools', 'mac'] and '/'.join(parts[2:]) not in MAC: bad.append((n, 'a file of mac/ that is not named in MAC of tools/checkzip.py, or not at app/tools/mac'))
        if n.startswith('server/data/'):
            if parts[2] not in DATA | GAMES: bad.append((n, 'a new file of server/data: decide, then name it in DATA or GAMES of tools/checkzip.py'))
            if parts[2] in GAMES and not with_: bad.append((n, 'read out of the game: whoever plays makes it from their own copy'))
            if parts[2] == 'paths' and not n.endswith(PATHS): bad.append((n, 'an unknown kind of path'))
        if n in FINE: bad += [(n, x) for x in people(n, b, W)]
        # what it is
        for m, k in MAGIC:
            if b.startswith(m) and not known and not (m == b'MZ' and base in OURS and hashlib.sha256(b).digest() in ours): bad.append((n, k))
        if len(b) in S:
            h = hashlib.sha256(b).digest()
            for p in S[len(b)]:
                if p not in hashes: hashes[p] = digest(p)
                if hashes[p] == h: bad.append((n, 'the same bytes as a private file or one of the game')); break
        # what stands in it
        l = b.lower(); who = n.lower().encode()
        for w, k, p, u in P:
            if p.search(who): bad.append((n, k + ' in the name of the file'))
            if m := p.search(l) or u.search(l): bad.append((n, f'{k} ({len(w)} letters)', line(m.start())))
        if not vendor and not (known and full.startswith('app/python/')):      # Python's own help texts have mail addresses of its authors; the private words above are looked for there all the same
            for k, p in SHAPES:
                if m := next((m for m in p.finditer(b) if k != 'a join code' or len(set(m[0])) > 5), None): bad.append((n, k, line(m.start())))      # AAAAA-BBBBB-.. is a test's
            if not n.endswith(PATHS[:2]) and parts[-2:-1] != ['paths']:
                x = [(m[0].decode(), m.start()) for m in re.finditer(rb"[a-z']+", l)]; hit = [x[j][1] for j in range(len(x) - 5) if ' '.join(q for q, _ in x[j:j + 6]) in T]
                if hit: bad.append((n, f'{len(hit)} sentences of the game', line(hit[0])))
    names = list(body)
    if 'play.py' in names or 'tools/main.py' in names: bad += complete(names, body)
    if star := {n[10:] for n in names if n.startswith('tools/mac/')}: bad += [('tools/mac/' + f, 'is missing: a star that updates itself needs all of them') for f in MAC if f not in star]
    if not any(n.endswith('LICENSE') for n in names): bad.append(('-', 'no LICENSE'))
    say(f'{Path(zipname).name}: {len(all_)} files looked through for {len(W)} private words, {len(SHAPES)} shapes, {len(T)} sentences of the game')
    if bad: say(f'\n*** NOT CLEAN: {len(bad)} finds. DO NOT GIVE THIS ZIP TO ANYBODY ***'); [say('   ', *x) for x in bad[:80]]
    else: say('clean')
    return bad
def finish(new, real, programs=None):
    """A finished zip gets its real name only when it is clean; else it is thrown away, and an older one stays as it was."""
    if check(new, programs=programs): os.remove(new); sys.exit(f'*** {Path(real).name} was NOT made')
    os.replace(new, real); print('packed', Path(real).name, round(Path(real).stat().st_size / 1e6, 1), 'MB')
if __name__ == '__main__':
    if len(sys.argv) < 2: sys.exit(__doc__)
    if sys.argv[1] == 'list': make_list(sys.argv[2]); sys.exit()
    sys.exit(1 if [f for f in sys.argv[1:] if check(f)] else 0)
