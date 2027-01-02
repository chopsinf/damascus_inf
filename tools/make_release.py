# SPDX-License-Identifier: GPL-2.0-or-later
"""The download for everybody, damascus_inf.zip: unpack, put the game's folders "mount" and "xvd" beside damascus_inf.exe, click it. The same one for whoever hosts and whoever joins. make_release.py
Our own things only, nothing of the game and nothing of the owner's (tools/checkzip.py looks, and a zip with a find is thrown away). D1_ROOT=PROJECT D1_OUT=FOLDER: take from there, write here. D1_RUN: the folder with the finished build (run).
What of tools/ comes along is worked out: everything main.py and what it starts name, by import or as a file."""
import ast, hashlib, json, os, re, shutil, sys, zipfile; from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent)); import checkzip as cz, make_exe, make_python, vc110
R = cz.R; OUT = Path(os.environ.get('D1_OUT') or R).resolve(); os.chdir(R); sys.path[1:1] = [str(R / 'tools'), str(R / 'server')]; import objects as o, starter, crew; RUN = R / os.environ.get('D1_RUN', 'run')
START = ('main.py', 'update.py', 'logbox.py', 'run.py', 'kit/books.py', *(f'{n}.py' for n in crew.TOOLS)); BEHIND = {'build.py', 'imports.py', 'make_exe.py', 'make_python.py', 'make_release.py', 'checkzip.py', 'packscripts.py', 'release.py', 'sign.py', 'python-files.json'}      # BEHIND: for whoever builds, goes to source/
READ = '''DAMASCUS_INF: DESTINY 1 ON PC

A fan project. Your own copy of Destiny for the Xbox One runs on Windows: alone, with bots or with friends.
Nothing of the game is in this download.

WHAT YOU NEED
- Your own copy of Destiny for the Xbox One with its last update (build 56578).
  That is two folders, often called "Destiny (Game)" and "Destiny (Update)".
- Windows 10 or 11, 64 bit, and a drive with the format NTFS (such as C:).
- A graphics card that supports Vulkan 1.3, with a current driver from NVIDIA, AMD or Intel.
- Free memory for bots: each one is a whole game without a picture and needs about 1 GB, and 3 GB stay free for you.
  With less, fewer bots come. The game says so.

HOW TO START
1. Unpack this zip into a folder of its own (right click, Extract All). Not inside "Program Files".
2. Put your two folders of the game into it, beside damascus_inf.exe. Do not move, rename or merge anything inside.
   The program puts them together by itself. On the same drive that takes hardly any extra room.
3. Double-click damascus_inf.exe. The first start reads names, pictures and missions out of your game files.
   That takes a minute or two on a quick PC and longer on a slow one. Later starts are quick.
4. The first start asks how you want to begin: with a new Guardian of your own at level 1 and the first mission,
   or with three finished ones at level 40. For a new one the Enclave has a Spark of Light: used in the Tower,
   it raises that Guardian to level 40.

If Windows says "Windows protected your PC": More info, Run anyway. Windows does not know this program yet.
If the Windows firewall asks about Python: Allow. That is the connection to your friends.

HOW TO PLAY WITH FRIENDS
Open the roster and choose CONNECT WITH A STAR. It is on the settings page too.
- A star is a server that is always on. Its owner gives you a key: copy it, choose "Paste a key or an invitation", done.
  From then on your friends are in your friends list, and you invite each other to a fireteam.
- Without a star: "Open this game to friends" on the same page, then COPY INVITATION. Your friend copies what you send
  and pastes it on that page. You can then see each other's internet address, so only invite people you trust.
Everybody needs their own copy of the game. For a mission, form a fireteam first; then the leader starts it.
You want a star of your own? app\\tools\\mac\\MAKE YOUR OWN STAR.md (for Windows and Mac).

GOOD TO KNOW
- Bots: the BOTS button above LAUNCH. The Enclave, for loadouts and gear: D-pad up (arrow up) on the character page.
- Keys, controller, picture, name and clan: the game's settings page. F11 is full screen, Enter in a match is text chat.
- What works and what does not yet stands in the notes of each version:
  https://github.com/chopsinf/damascus_inf/releases
- It looks for a newer version at every start and gets it by itself. Your characters stay (app\\user).
  You do not want that? Make a file app\\user\\update.txt with the word no in it.

SOMETHING IS WRONG?
Press F8 at that moment, then REPORT A PROBLEM on the settings page, and write one sentence.
On a star the report is sent to the star. Without one it stays on your PC in app\\reports: send us the file on Discord.
Its picture shows what was on your screen, names too.

WHAT IS SENT
After every game a small cleaned log is put into the folder "logs" beside damascus_inf.exe, the newest ten.
Names, addresses, invitations and accounts are taken out. If you were on a star or in a friend's game, a copy goes
to the owner of that star or to that friend by itself, to find faults. To nobody else.
When you open your game to others, their logs arrive in logs\\from-friends.
You do not want that? Make a file app\\user\\logs.txt with the word no in it: no log is kept, and nothing is sent,
your reports included.

On a star whose owner has switched it on, the bots learn from how everybody there plays. Your Crucible matches with
bots are then written down (app\\logs\\play) and go to the owner of that star: where you stand, your health,
crouching, shots and kills, your class, subclass, kinds of guns and what your exotic armor does, also the map, mode,
date and time, your team, your active skills, the gun in your hands, and when the bots can see you. No name, account,
address or chat. You do not want that? Make a file app\\user\\play.txt with the word no in it: nothing about you is
written down any more, and a match that is just being written is thrown away. What the star has already got stays
there; nothing in it says who it was.
Without a star, or on any other one, only matches you play alone with bots are written down, without what you wear,
and they stay on your PC; the same file ends that too.
While you play, the bots look at what you carry, as the inspect screen shows it, whatever that file says.

HOW TO GET RID OF IT
Close the game, move your two folders of the game out of this folder, then delete the folder. Your characters are in it.
Nothing is installed anywhere else. If you allowed Python in the Windows firewall, that entry stays until you remove it.

Do not pass on this folder once you have started it: it then holds parts of the game and your account. Pass on the zip.

Free software, GPL-2.0-or-later, the source is in app\\source. Whose work it stands on: app\\server\\data\\CREDITS.md.
Not affiliated with Bungie. The game belongs to Bungie.
'''
STORY = os.environ.get('D1_PACK_STORY') != '0'      # the missions, their scripts (2 MB) and Project Tiger's tables for them go along since 0.1.29 (the user, 30 Dec 2026); 0: without, as before; also in make_kit.py
VERSION = os.environ.get('D1_VERSION') or '1.0.16'      # one higher for every release: people's copies only take a higher one
def tools():
    """Names under tools/, and those that are named but not there."""
    got, todo, T = set(), list(START), R / 'tools'; todo += [f'{m.split(".")[0]}.py' for f in cz.MAC if f.endswith('.py') for m in make_python.needs((R / 'mac' / f).read_text(encoding='utf-8'))]      # a star (mac/) needs its own: starkeys.py, together.py
    while todo:
        n = todo.pop()
        if n in got or n in BEHIND or n not in START and not (T / n).is_file() or not STORY and f'tools/{n}' in cz.STORY: continue      # what stays at home brings nobody along either
        got.add(n)
        if not n.endswith('.py'): continue
        t = ast.parse((T / n).read_text(encoding='utf-8')); doc = {id(x.body[0].value) for x in ast.walk(t) if isinstance(x, (ast.Module, ast.ClassDef, ast.FunctionDef)) and x.body and isinstance(x.body[0], ast.Expr)}; here = n.rpartition('/')[0]
        for m in make_python.needs((T / n).read_text(encoding='utf-8')): todo += [f'{d}{m.split(".")[0]}.py' for d in ('', f'{here}/' if here else '')]
        for x in ast.walk(t):
            if isinstance(x, ast.Constant) and isinstance(x.value, str) and id(x) not in doc: todo += [q.removeprefix('tools/') for q in re.findall(r'[\w./-]+\.(?:py|txt|json|tsv)\b', x.value)]
    return sorted(got)
def main():
    new = [p.name for p in (R / 'server' / 'data').iterdir() if p.name not in cz.DATA | cz.GAMES]
    if new: sys.exit('*** new in server/data, decide first and name it in DATA or GAMES of tools/checkzip.py: ' + ', '.join(new))
    if not (RUN / 'BUILD_OK').exists(): sys.exit('*** the build is not finished: tools/build.py')
    K = OUT / 'damascus_inf'; A = K / 'app'; K.exists() and shutil.rmtree(K); A.mkdir(parents=True); (K / 'READ ME.txt').write_text(READ, encoding='utf-8', newline='\r\n'); exe = make_exe.make(K / 'damascus_inf.exe')
    copy = lambda a, b: (b.parent.mkdir(parents=True, exist_ok=True), shutil.copyfile(a, b)); T = [n for n in tools() if STORY or f'tools/{n}' not in cz.STORY]; [copy(R / 'tools' / n, A / 'tools' / n) for n in T]; [copy(R / f, A / f) for f in cz.BOOKS]; [copy(R / 'mac' / f, A / 'tools' / 'mac' / f) for f in cz.MAC]; (A / 'logs' / 'logs go here.txt').write_text('')
    [copy(p, A / p.relative_to(R)) for g in ('*.py', *(('script/*.py',) if STORY else ())) for p in (R / 'server').glob(g) if STORY or p.relative_to(R).as_posix() not in cz.STORY]; D = R / 'server' / 'data'; gone = [n for n in crew.DATA if not (D / n).exists()]
    if gone: sys.exit('*** the test players need these in server/data: ' + ', '.join(gone))
    for n in sorted(cz.DATA - {'paths'} - (set() if STORY else {'scripts.zip'})):      # not paths: 93 MB of ground, of which the test players only need the nets, and those are in ground.bin (tools/netpack.py)
        if (D / n).exists(): (shutil.copytree if (D / n).is_dir() else copy)(D / n, A / 'server' / 'data' / n)
    if STORY and not (D / 'scripts.zip').is_file(): sys.exit('*** server/data/scripts.zip is missing: without it no mission runs')
    if STORY: [copy(R / n, A / n) for n in sorted(cz.WITH)]      # one that is missing stops the packing: without it the missions do not run
    (A / 'server/data/paths').mkdir()      # empty: what a match teaches goes there
    [copy(RUN / f, A / 'ours' / f) for f in cz.OURS]; vc110.forwarder(R / 'game/xvd/windows/system32', A / 'ours')
    base = cz.read('start/account.json'); slots = starter.slots(base['character'], base['flags'], o.CHARACTER, base['slots']); (A / 'start').mkdir()      # as make_kit.py does it; the test players begin from these (crew.py), a person makes a character of their own in the game (main.py person)
    (A / 'start/account.json').write_text(json.dumps({**{k: slots[0][k] for k in ('character', 'gear', 'nodes', 'flags', 'own')}, 'settings': base['settings'], 'active': 0, 'slots': slots}, indent=1)); (A / 'start/player.json').write_text(json.dumps(dict(name='Guardian', clan='', tag='', emblem=1536), indent=1))
    G = R / 'game'; have = (G / 'mount/tiger_release_final.exe').is_file(); sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest(); real = ('d3d11_x.dll', 'umd.dll', 'xg_x.dll', 'sc_dll.dll', 'd3dcompiler_46.dll', 'msmmd.dll')
    if not have: copy(R / 'start/expected.json', A / 'start/expected.json')      # a machine without the game: the sums taken where it was
    else: (A / 'start/expected.json').write_text(json.dumps(dict(files={'tiger_release_final.exe': sha(G / 'mount/tiger_release_final.exe'), **{d: sha(G / 'xvd/windows/system32' / d) for d in real}}, packages={e.name: e.stat().st_size for e in os.scandir(G / 'mount/packages')})))
    S = A / 'source'; no = shutil.ignore_patterns('target', '*.orig', '*.rej', '*.bak', '__pycache__', '*.exe'); [shutil.copytree(R / d, S / d, ignore=no) for d in ('shim', 'launcher')]; [copy(R / 'tools' / n, S / 'tools' / n) for n in sorted(BEHIND)]; copy(R / 'shim/gcn/LICENSE', A / 'LICENSE')
    red = sorted(Path(r'C:\Program Files (x86)\Microsoft Visual Studio\2022').glob('*/VC/Redist/MSVC/14*/x64/Microsoft.VC143.CRT')) + sorted(Path(r'C:\Program Files\Microsoft Visual Studio\2022').glob('*/VC/Redist/MSVC/14*/x64/Microsoft.VC143.CRT'))
    ways = [p for p in A.rglob('*.py') if 'source' not in p.relative_to(A).parts]; make_python.make(A / 'python', ways, red[-1] if red else None); make_python.try_out(A / 'python', ways)
    for p in K.rglob('*'):        # names of PCs, folders and addresses in our remarks
        if p.suffix in ('.rs', '.py', '.txt', '.md', '.c', '.h', '.json') and 'python' not in p.parts and (c := cz.tidy(p.relative_to(K).as_posix(), b := p.read_bytes())) != b: p.write_bytes(c)
    (A / 'version.txt').write_text(VERSION); (A / 'files.txt').write_text(''); (A / 'files.txt').write_text('\n'.join(sorted(p.relative_to(K).as_posix() for p in K.rglob('*') if p.is_file())), 'utf-8')      # what is ours, so that an update can take away what is no longer needed (tools/update.py)
    z = OUT / 'damascus_inf.new'
    with zipfile.ZipFile(z, 'w', zipfile.ZIP_DEFLATED, compresslevel=9, strict_timestamps=False) as q: [q.write(p, p.relative_to(K).as_posix() + ('/' if p.is_dir() else '')) for p in sorted(K.rglob('*')) if p.is_file() or not any(p.iterdir())]
    cz.finish(z, OUT / 'damascus_inf.zip', programs={'damascus_inf.exe': sha(exe), **{f'app/python/{p.name}': sha(p) for p in (A / 'python').iterdir()}, 'app/ours/' + vc110.PASS: sha(A / 'ours' / vc110.PASS)}); by = {}
    with zipfile.ZipFile(OUT / 'damascus_inf.zip') as q:
        for i in q.infolist(): k = '/'.join(i.filename.split('/')[:2]); by[k] = by.get(k, 0) + i.compress_size
    [print(f'  {n / 1e6:6.2f} MB  {k}') for k, n in sorted(by.items(), key=lambda x: -x[1]) if n > 9999]; big = (OUT / 'damascus_inf.zip').stat().st_size; print(f'  {big / 1e6:6.2f} MB  together' + ('' if big < 10e6 else '   *** more than one upload may have (10 MB): take app/source out and give it as a download of its own beside this one'))
if __name__ == '__main__': main()
