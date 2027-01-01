# SPDX-License-Identifier: GPL-2.0-or-later
"""Everything outside the Crucible that has to be read out of the game's own files, made on the player's own PC: worldbook.py. The first time 25 seconds on a quick PC and 0.8 GB of memory, then nothing. main.py starts it before the game unless every switch of server/switches.py is off, and what is not finished keeps its part off (switches.py lacks()); for whoever develops, the same command.
It goes step by step and writes down in D1_USER/worldbook.json which are done, and with which makers. So a start that was cut off goes on where it was, and a new version makes only what it reads in another way. While a step runs, what was there before waits beside it as NAME.old: if the step fails or is cut off, that comes back.
worldbook.py list     what is made, from what, and whether it is there        worldbook.py again   all of it once more
worldbook.py start    as main.py asks for it: what failed three times is left alone
What it cannot make, because it stands in no file of the game, comes along with the program: see COMES. D1_FACTS_ALL=1: also the worlds without a script (36 MB instead of 31)."""
import hashlib, json, os, subprocess, sys, time; from pathlib import Path
R = Path(__file__).resolve().parents[1]; D = R / 'server' / 'data'; T = R / 'tools'; U = Path(os.environ.get('D1_USER') or R / 'user').resolve(); STATE = U / 'worldbook.json'; ALL = os.environ.get('D1_FACTS_ALL') == '1'
COMES = {'scripts.zip': "Project Tiger's mission scripts (GPL-2.0-or-later; the base ones by Blam Network, MIT)", 'steps.tsv': 'which deed ends which step of a quest (Ad Astra, with permission; lovingly, Jim)', 'events.tsv': 'the same for missions, after Project Tiger (GPL-2.0-or-later)', 'collected.tsv': 'which flag stands for which thing found (Project Tiger, GPL-2.0-or-later)',
         'jobs-more-base.json': 'who sells which bounty and quest (Project Tiger, GPL-2.0-or-later)', 'newborn-base.json': 'which mission opens which, and what a mission is worth in experience (measured by Project Tiger, GPL-2.0-or-later)', 'firstclear.tsv': 'what a mission gave the first time in recordings (Project Tiger, GPL-2.0-or-later)',
         'engram-base.json': 'what the engrams hold (Project Tiger, GPL-2.0-or-later)', 'engram-drops.tsv': 'how often there is one (Project Tiger, GPL-2.0-or-later)', 'queststeps.tsv': 'what a step of a quest is worth in experience (Project Tiger, GPL-2.0-or-later)', 'killxp.tsv': 'what each enemy is worth in experience (Project Tiger, GPL-2.0-or-later)',
         'landings.tsv': 'where the real servers put a team down in a mission (Project Tiger, GPL-2.0-or-later)', 'raidloot.tsv': 'what the chests of a raid hold (Project Tiger, GPL-2.0-or-later)', 'pve/plans.json': 'where an activity begins (Project Tiger, GPL-2.0-or-later)', 'pve/retail.json': 'who stood where on patrol in recordings (Project Tiger, GPL-2.0-or-later)', 'mission/164.json': 'the steps of the first mission (Project Tiger, GPL-2.0-or-later)', 'mission/165.json': 'and of its films (the same)', 'mission/167.json': 'and of its films (the same)'}
def rows(f): return [l.rstrip('\r\n').split('\t') for l in open(D / f, encoding='utf-8') if l[:1] not in '#\n']
def worlds():
    """Every world with enemies in it."""
    return sorted({r[4] for r in rows('activities.tsv') if r[0].isdigit() and r[4] != '-' and not any(x in r[3] for x in ('PVP', 'SOCIAL', 'CREDITS'))} - {'world'})
def scripted(more):
    """Every world with a script, and those of the patrols."""
    import zipfile
    if ALL: return [r[0] for r in rows('worlds.tsv')[1:]]
    with zipfile.ZipFile(D / 'scripts.zip') as z: have = {*json.loads(z.read('index.json'))['start'], *more}
    return [r[0] for r in rows('worlds.tsv')[1:] if r[0] in have]
def steps():
    """[(name, what the person reads, the files it makes, the maker and its words, what else it depends on)]"""
    d = lambda *n: [D / x for x in n]; w = worlds(); ui = ['ui/pkg.py']; txt = ui + ['ui/texts.py']; open_ = __import__('re').findall(r'"(\w+)"', next(l for l in (T / 'openworlddata.py').read_text(encoding='utf-8').splitlines() if l.startswith('WORLDS')).split(';')[0]); known = scripted(open_)
    return [('items', 'the items', d('itemfacts.tsv'), ['itemfacts.py'], txt), ('shops', 'the vendors', d('shop.tsv', 'flags.tsv'), ['shop.py'], ui), ('engrams', 'the engrams', d('engrams.tsv'), ['engramdata.py'], txt + [D / 'engram-base.json']), ('foes', 'who is a boss', d('killranks.tsv'), ['killranks.py'], ui), ('gear', 'what gear has to learn', d('gearxp.json'), ['gearxp.py'], ui), ('kinds', 'the kinds of enemies', d('killunits.tsv'), ['killunits.py'], ui), ('deeds', 'what a kill was', d('killtags.tsv'), ['killtags.py'], ui), ('people', 'the size of a fireteam', d('partysize.tsv'), ['partysize.py'], ui), ('missions', 'missions and rewards', d('missions.tsv', 'payouts.tsv'), ['missionbook.py'], ui + ['partysize.py']), ('raids', 'the raids', d('raidpoints.tsv'), ['raidpoints.py'], ui + ['partysize.py']), ('ranks', 'the packages for a new rank', d('ranks.tsv'), ['rankdata.py'], ui + ['vendorbook.py']), ('tests', 'the weapons to be tested', d('fieldtests.tsv'), ['fieldtestdata.py'], ui + ['vendorbook.py']), ('social', 'the people of the Tower and the Reef', d('social.tsv'), ['socialdata.py'], ui + ['scriptdata.py', D / 'worlds.tsv']),
            ('beginning', 'a new character', d('newborn.json'), ['newborn.py'], ui + [D / 'newborn-base.json']), ('quests', 'bounties and quests', d('jobs-more.json'), ['jobwords.py', 'more'], txt + [D / 'jobs-more-base.json']),
            ('enemies', 'the enemies', d(*(f'pve/{x}.json' for x in w)), ['pvedata.py', *w], ui + ['pvenames.py', 'mapnames.py']), ('worlds', 'the worlds', [U / 'facts' / f'{x}.json' for x in known], ['scriptdata.py', U / 'facts', *known], ui + [D / 'scripts.zip', D / 'worlds.tsv']),
            ('patrols', 'the patrols', [U / 'open' / f'{x}.json' for x in open_], ['openworlddata.py', U / 'open', *open_], ui + ['scriptdata.py'])]
def skipped():
    (d := str(Path(__file__).resolve().parents[1] / 'server')) in sys.path or sys.path.append(d); import switches
    return () if {'D1_STORY', 'D1_PVE', 'D1_AREAS'} & {*switches.wanted()} else ('raids', 'enemies', 'worlds', 'patrols')      # the vendors alone (D1_ESTATE, D1_SOCIAL) need none of these; by hand everything is made
def how(s):
    """With what a step is made: when this is another, it is made again."""
    h = hashlib.sha256()
    for p in (T / s[3][0], *(x if isinstance(x, Path) else T / x for x in s[4])): h.update(p.name.encode() + (p.read_bytes() if p.is_file() else b''))
    h.update(' '.join(Path(x).name if isinstance(x, Path) else str(x) for x in s[3][1:]).encode()); return h.hexdigest()[:16]
def state():
    try: x = json.loads(STATE.read_text(encoding='utf-8')); return x if isinstance(x, dict) else {}
    except (OSError, ValueError): return {}
def keep(x): U.mkdir(parents=True, exist_ok=True); n = STATE.with_suffix('.new'); n.write_text(json.dumps(x), encoding='utf-8'); os.replace(n, STATE)
old = lambda p: p.with_name(p.name + '.old')
def back(files):
    """What was there before a step that did not get to its end. A file that has no older one was made by that step: away with it, half of one is worse than none."""
    for p in files: os.replace(old(p), p) if old(p).exists() else p.unlink(missing_ok=True)
def missing(): return [n for n in COMES if not (D / n).is_file()]
def wanting(given_up=False):
    """The steps that have to be done, in their order. One that failed three times in the same way is left alone until its maker is another, or somebody starts this by hand (given_up)."""
    s = state(); no = s.get('failed', {}); return [x for x in steps() if (given_up or x[0] not in skipped()) and (s.get(x[0]) != how(x) or not all(p.is_file() for p in x[2])) and (given_up or no.get(x[0], ['', 0])[0] != how(x) or no[x[0]][1] < 3)]
def make(say=lambda what, part: None, log=print, only=None):
    """-> the names of the steps that did not work"""
    todo = steps() if only == 'again' else wanting(only == 'hand'); bad = []; weight = dict(enemies=14, worlds=12, patrols=4); total = sum(weight.get(x[0], 1) for x in todo) or 1; at = 0; e = {**os.environ, 'D1_USER': str(U), 'D1_FACTS': str(U / 'facts'), 'PYTHONUTF8': '1'}
    if not (D / 'names.json').is_file(): (D / 'names.json').write_text('{}')      # match.py wants one before any world can be read
    for x in todo:
        name, words, files, cmd, _ = x; way = how(x)
        say(words, at / total); t = time.time(); s = state(); s.pop(name, None); s['open'] = name
        if state().get('open') == name: back(files)      # cut off in this very step the last time
        keep(s); [p.parent.mkdir(parents=True, exist_ok=True) for p in files]; [os.replace(p, old(p)) for p in files if p.is_file()]
        try:
            r = subprocess.run([sys.executable, '-B', str(T / cmd[0]), *map(str, cmd[1:])], cwd=R, env=e, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding='utf-8', errors='replace', creationflags=0x0800_0000 if os.name == 'nt' else 0); x = [p.name for p in files if not p.is_file() or not p.stat().st_size]; ok = not r.returncode and not x; why = r.stderr.strip()[-400:] or r.stdout.strip()[-200:] if r.returncode else 'not made: ' + ', '.join(x[:3])
        except OSError as x: ok, why = False, repr(x)
        if ok: [old(p).unlink(missing_ok=True) for p in files]; s = state(); s.pop('open', None); s[name] = way; s.get('failed', {}).pop(name, None); keep(s)
        else: back(files); s = state(); s.pop('open', None); f = s.setdefault('failed', {}); f[name] = [way, f.get(name, ['', 0])[1] + 1 if f.get(name, [''])[0] == way else 1]; keep(s); bad.append(name)
        at += weight.get(name, 1); size = sum(p.stat().st_size for p in files if p.is_file()); log(f'  {name}: ' + (f'done, {len(files)} file{"s" * (len(files) > 1)}, {size / 1e6:.1f} MB, {time.time() - t:.0f} s' if ok else f'did not work: {why}'))
    say('', 1); return bad
if __name__ == '__main__':
    a = sys.argv[1:]
    if a == ['list']:
        todo = {x[0] for x in wanting(True)}
        for n, w, f, c, _ in steps(): print(f'{n:10} {"to do" if n in todo else "there":6} {len(f):4} files {sum(p.stat().st_size for p in f if p.is_file()) / 1e6:6.1f} MB  by {c[0]}: {f[0].name}{" .." if len(f) > 1 else ""}')
        for n, w in COMES.items(): print(f'{"":10} {"there" if (D / n).is_file() else "GONE":6} {n}: {w}')
        sys.exit()
    if m := missing(): print('  missing, no PC can make these:', ', '.join(m))
    b = time.time(); bad = make(lambda w, x: print(f'PART {x:.2f} {w}', flush=True), lambda t: print(t, flush=True), a[0] if a else 'hand'); print(f'  {time.time() - b:.0f} seconds' + (', not complete: ' + ', '.join(bad) if bad else '')); sys.exit(bool(bad))
