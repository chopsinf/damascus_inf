# SPDX-License-Identifier: GPL-2.0-or-later
"""A whole release from any machine of the owner's, also one that cannot build (the Mac mini): release.py VERSION
    release.py VERSION [--notes FILE]     all of it: look through the source, push it, let GitHub build, fetch, look again, sign here, let GitHub publish, download again and compare, the star
    release.py VERSION --dry [--build]    the same up to where something would leave this PC; --build: this PC builds in GitHub's place (needs Rust and Visual Studio), else --zip FILE. --last ZIP: compare with that instead of the newest release
    release.py VERSION --build-only       a try: the source goes to GitHub as the tag build-vVERSION alone (main stays), GitHub builds, the zip is fetched and looked through; nothing is signed or published to players
    release.py rebuild VERSION            on a PC that can build: does the source of that release give the programs that were published?
  for GitHub's runner (.github/workflows/release.yml): release.py build VERSION | release.py signed latest.json ZIP VERSION
What each machine needs, all in ~/.damascus_inf (nobody else may read it): release-key.json (tools/sign.py; only used through it), deploy_key (ssh, for this one repository), private.json (tools/checkzip.py list; not needed beside the project's own user folder).
The source: a clone of the repository (then what is committed there counts), or the project folder without git (then it is written into a clone in ~/damascus-release first).
Why the zip can be believed though GitHub built it: the run has to be the one of our own commit and our own workflow file; every text in the zip has to be the one of that commit; the DLLs that only pass calls on must hold no code; Python's files are known by their sums. d1shim.dll and damascus_inf.exe remain GitHub's word, until `rebuild` has made the same bytes."""
import hashlib, importlib.util, json, os, re, shutil, struct, subprocess, sys, tempfile, time, zipfile; from pathlib import Path
T = Path(__file__).resolve().parent; R = T.parent; sys.path.insert(0, str(T)); import update
REPO = '/'.join(update.PAGE.split('/')[3:5]); HOME = Path.home() / '.damascus_inf'; WORK = Path(os.environ.get('D1_RELEASE_WORK') or Path.home() / 'damascus-release'); KEY = HOME / 'deploy_key'; SIGN = Path(os.environ.get('D1_SIGNKEY') or HOME / 'release-key.json'); PRIVATE = HOME / 'private.json'
GITHUB = 'github.com ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIOMqqnkVzrm0SdG6UOoqKLsabgH5C9okWi0dh2l9GKJl\n'      # as api.github.com/meta gives it: nobody else can pretend to be GitHub
TESTS = ('checkziptest', 'updatetest', 'releasetest'); HOME = ('bridgetest', 'ciphertest'); MORE = 'shippedtest clockjumptest aestest baptest botstest bridgetest ciphertest chattest clocktest crucibletest errortest feeltest fireteamtest gamefilestest gametest groundtest helptest knocktest knowntest lineuptest logboxtest losttest lowmantest modestest moodtest nativetest newborntest netpacktest objectstest pagetest pipetest resetstest seattest skytest squadtest statstest teamtest waystest worntest'.split()      # MORE: on the machine that builds. The other tests need the game, or an account, or the simulation (afoottest, medictest: rock.py and arena.py are not given out); run those here before a release
OTHER = ('aestest', 'baptest')      # compare our ciphers with those of the library cryptography
ZIP = 'damascus_inf.zip'; PASSES = ('kernelx', 'd1ntx', 'etwplus', 'acphal', 'd1vcx11')
SOURCE = ('shim/src/*', 'shim/gcn/*', 'shim/exports/*.def', 'shim/Cargo.toml', 'shim/Cargo.lock', 'shim/build.rs', 'shim/vendor/**/*', 'launcher/src/*', 'launcher/Cargo.toml', 'launcher/Cargo.lock', 'server/*.py', 'start/*.json', '.github/workflows/*.yml')
def stop(t): sys.exit(f'*** STOPPED: {t}')
def say(*t): print(time.strftime('%H:%M:%S'), *t, flush=True)
def sha(b): return hashlib.sha256(b if isinstance(b, bytes) else Path(b).read_bytes()).hexdigest()
def tidy_env(): return {k: v for k, v in os.environ.items() if not k.startswith(('GH_', 'GITHUB_TOKEN', 'GIT_'))}
def run(*a, cwd=None, env=None, quiet=False):
    q = subprocess.run([str(x) for x in a], cwd=cwd, env=env, capture_output=True, text=True, encoding='utf-8', errors='replace', stdin=subprocess.DEVNULL)
    if q.returncode and not quiet: stop(f'{Path(str(a[0])).name} {a[1] if len(a) > 1 else ""}: {(q.stderr or q.stdout).strip()[-600:]}')
    return q.stdout.strip() if not q.returncode else None
def git(d, *a, quiet=False):
    e = tidy_env(); e.update(GIT_TERMINAL_PROMPT='0', TZ='UTC0')      # no time zone of the owner's in the commits
    if KEY.is_file():
        h = WORK / 'github.host'; h.parent.mkdir(exist_ok=True); h.write_text(GITHUB, newline='\n'); q = lambda p: '"' + Path(p).as_posix() + '"'
        e['GIT_SSH_COMMAND'] = f'ssh -F none -i {q(KEY)} -o IdentitiesOnly=yes -o BatchMode=yes -o ConnectTimeout=15 -o StrictHostKeyChecking=yes -o UserKnownHostsFile={q(h)} -o GlobalKnownHostsFile=none'
    return run('git', '-c', 'core.autocrlf=false', '-c', 'core.hooksPath=/dev/null', '-c', 'commit.gpgsign=false', '-c', 'tag.gpgsign=false', '-c', 'user.name=damascus_inf', '-c', 'user.email=damascus_inf@users.noreply.github.com', '-C', d, *a, env=e, quiet=quiet)      # never the owner's name and mail address
def there(tag):
    """The commit a tag on GitHub stands for, or '': a release that was cut off goes on where it was."""
    l = dict(reversed(x.split('\t')) for x in (run('git', 'ls-remote', f'https://github.com/{REPO}', f'refs/tags/{tag}', f'refs/tags/{tag}^{{}}', env=dict(tidy_env(), GIT_TERMINAL_PROMPT='0')) or '').splitlines()); return l.get(f'refs/tags/{tag}^{{}}') or l.get(f'refs/tags/{tag}') or ''
def api(p):
    """What GitHub tells everybody, without any key: 60 questions an hour."""
    return json.loads(update.fetch(f'https://api.github.com/repos/{REPO}/{p}', most=4 << 20, wait=15000))

# ---- the source
def written(R, out):
    """The project folder as a checkout: what the release is made of, private words tidied away as make_release.py does it."""
    import checkzip as cz, make_release as m
    l = {p for g in (*SOURCE, *(('server/script/*.py',) if m.STORY else ())) for p in R.glob(g) if p.is_file() and (m.STORY or p.relative_to(R).as_posix() not in cz.STORY) and '__pycache__' not in p.parts and p.suffix not in ('.orig', '.rej', '.bak', '.pyc')} | {R / 'tools' / n for n in (*(n for n in m.tools() if m.STORY or f'tools/{n}' not in cz.STORY), *m.BEHIND, 'braintest.py', *(f'{t}.py' for t in (*TESTS, *MORE)))} | {R / f for f in (*cz.BOOKS, *(f'mac/{x}' for x in cz.MAC))}
    for n in cz.DATA - {'paths'} - (set() if m.STORY else {'scripts.zip'}): p = R / 'server/data' / n; l |= {p} if p.is_file() else {x for x in p.rglob('*') if x.is_file()}
    l |= {R / n for n in cz.WITH} if m.STORY else set()
    gone = sorted(p.relative_to(R).as_posix() for p in l if not p.is_file())
    if gone: stop('not in the project: ' + ', '.join(gone))
    for p in out.iterdir():      # everything anew; README.md is the page's own
        if p.name not in ('.git', 'README.md'): shutil.rmtree(p) if p.is_dir() else p.unlink()
    for p in sorted(l): r = p.relative_to(R).as_posix(); q = out / r; q.parent.mkdir(parents=True, exist_ok=True); q.write_bytes(cz.tidy(r, p.read_bytes()))
    (out / 'LICENSE').write_bytes((R / 'shim/gcn/LICENSE').read_bytes()); (out / '.gitattributes').write_text('* -text\n', newline='\n'); (out / '.gitignore').write_text('__pycache__/\ntarget/\n/run/\n/out/\n/game/\n/user*/\n', newline='\n'); return len(l)
def words_more(have, old, seen_):
    """The last look: words of the owner's list (checkzip.py look) that stand in a file more often than in the last release. Only place and number are told, not the word."""
    import checkzip as cz
    W = [w.lower().encode() for w in cz.look() if w]; bad = [] if W else ['the words of the last look are missing']; seen = lambda b: tuple(max(b.lower().count(w), b.lower().count(w.decode().encode('utf-16-le'))) for w in W)
    for n, b in have.items():
        more = [i + 1 for i, (x, y) in enumerate(zip(seen(b), seen(old(n) or b''))) if x > y]
        if more and n not in seen_: bad.append(f'last look: {n} has words of the list (number {", ".join(map(str, more))}) more often than the last release, first in line {min(b[:max(0, b.lower().find(W[i - 1]))].count(10) + 1 for i in more)}. All right? --looked {n}')
    return bad
def looked(tree, last, seen_=()):
    """The files of the checkout through checkzip.py, in the places they have in a release."""
    import checkzip as cz, make_release as m
    place = lambda n: 'tools/' + n if n.startswith('mac/') else 'source/' + n if n.removeprefix('tools/') in m.BEHIND else n
    with tempfile.TemporaryDirectory() as d:
        z = Path(d) / 'source.zip'
        with zipfile.ZipFile(z, 'w') as q: [q.writestr('repo/' + place(n), (tree / n).read_bytes()) for n in git(tree, 'ls-files', '-c', '-o', '--exclude-standard').splitlines() if n not in ('.gitattributes', '.gitignore') and (tree / n).is_file()]
        bad = cz.check(z, ours=set())
    old = zipfile.ZipFile(last); names = set(old.namelist())
    def was(n):
        l = [x for x in ('app/tools/' + n if n.startswith('mac/') else 'app/' + n, 'app/source/' + n) if x in names]; return b'\n'.join(old.read(x) for x in l[:1])
    more = words_more({n: (tree / n).read_bytes() for n in git(tree, 'ls-files', '-c', '-o', '--exclude-standard').splitlines() if (tree / n).is_file()}, was, seen_); [print('  ***', x) for x in more]
    if bad or more: stop('the source is not clean, nothing was sent')
def checkout(version, notes, dry, last, seen_):
    """-> the clone, with everything committed"""
    if (R / '.git').exists():
        if git(R, 'status', '--porcelain'): stop('there are changes here that are not committed')
        looked(R, last, seen_); return R
    C = WORK / 'repo'
    if dry: C = Path(tempfile.mkdtemp(prefix='dry-', dir=WORK)) / 'repo'; C.mkdir(); git(C, 'init', '-q', '-b', 'main')
    elif not C.exists(): git(WORK, 'clone', '-q', f'https://github.com/{REPO}', C); git(C, 'remote', 'set-url', '--push', 'origin', f'git@github.com:{REPO}.git')
    else:
        git(C, 'fetch', '-q', 'origin', 'main'); mine, theirs = git(C, 'rev-parse', 'HEAD'), git(C, 'rev-parse', 'origin/main')
        if mine != theirs and git(C, 'merge-base', '--is-ancestor', theirs, mine, quiet=True) is None and git(C, 'diff', '--name-only', git(C, 'merge-base', mine, theirs), theirs).split() == ['README.md'] and not git(C, 'status', '--porcelain'):      # the front page alone was edited in the browser (30 Dec 2026): it is the owner's, taken as it is
            git(C, 'merge', '-q', '--no-ff', '-m', 'Take in the front page as edited on GitHub', theirs); mine = git(C, 'rev-parse', 'HEAD'); say('the front page was edited on GitHub: taken in as it is')
        if mine != theirs and git(C, 'merge-base', '--is-ancestor', theirs, mine, quiet=True) is None: stop(f'the source on GitHub was changed from another machine since the last release from here. Look, and bring it into the project first: git -C {C} diff HEAD origin/main ; then git -C {C} merge --ff-only origin/main')
    say(written(R, C), 'files written into', C)
    n = Path(notes) if notes else R / f'release/v{version}/notes.md'
    if not n.is_file(): stop('what is new? --notes FILE')
    (C / 'release-notes.md').write_bytes(n.read_bytes().replace(b'\r\n', b'\n')); looked(C, last, seen_); git(C, 'add', '-A'); git(C, 'diff', '--cached', '--quiet', quiet=True) is None and git(C, 'commit', '-q', '-m', f'v{version}'); return C

def anonymous(C):
    """No commit goes up with another name than the project's: git takes the PC's own name and address when somebody commits by hand (30 Dec 2026, caught before it went out)."""
    l = [x for x in git(C, 'log', 'origin/main..HEAD', '--format=%ae %ce').split() if not x.endswith('@users.noreply.github.com') and x != 'noreply@github.com']
    if l: stop(f'{len(l)} private addresses in commits that are not on GitHub yet. Nothing was sent. git -C {C} commit --amend --reset-author, with the name of the project')

# ---- building, on GitHub's runner or on a PC of our own
def why(t):
    """On GitHub the log is for people who are signed in; a note at the run can be read by everybody, and by fetched()."""
    if not os.environ.get('GITHUB_ACTIONS'): return
    l = t.splitlines(); at = sorted({j for i, x in enumerate(l) if re.match(r'error|thread .* panicked|.*(FAIL|Error:)', x) for j in range(i, min(i + 9, len(l)))}); t = '\n'.join([l[i] for i in at][:90] or l[-40:])[:3500]; print('::error title=why::' + t.replace('%', '%25').replace('\r', '').replace('\n', '%0A'), flush=True)
def build(version, tree=R):
    """Everything from the source alone, and all tests that need no game -> out/damascus_inf.zip"""
    c = git(tree, 'log', '-1', '--format=%ct'); number = time.strftime('%y.%m%d.%H%M', time.gmtime(int(c))); e = dict(tidy_env(), D1_BUILD=number, D1_VERSION=version, D1_OUT=str(tree / 'out'), CARGO_BUILD_JOBS='4', PYTHONDONTWRITEBYTECODE='1'); e.pop('D1_RUN', 0); e.pop('D1_ROOT', 0); e.pop('D1_PRIVATE', 0); e.pop('D1_NO_OWNER', 0); e.pop('CARGO_TARGET_DIR', 0); (tree / 'out').mkdir(exist_ok=True)      # the number is the time of the commit: built again, it is the same
    def do(*a, **k):
        say('>', *a[1:] if a[0] == sys.executable else a); t = time.time(); q = subprocess.run(a, cwd=k.get('cwd', tree), env=dict(e, **k.get('more', {})), stdout=open(tree / 'out/log.txt', 'ab'), stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        if q.returncode: k.get('quiet') or (print((tree / 'out/log.txt').read_text('utf-8', 'replace')[-3000:]), why((tree / 'out/log.txt').read_text('utf-8', 'replace'))); stop(' '.join(map(str, a[1:])))
        say('  fine,', round(time.time() - t), 's')
    do(sys.executable, 'tools/build.py', 'ours'); do('cargo', 'test', '--release', '--offline', cwd=tree / 'shim'); do(sys.executable, 'tools/make_release.py', more=dict(D1_NO_OWNER='1')); bad = []
    for t in (*TESTS, *MORE):      # all of them, so that one try shows everything that is wrong
        if t in OTHER and not importlib.util.find_spec('cryptography'): say(f'> {t} is not run here: it compares with the library cryptography; tests() does it at home before anything is sent'); continue
        a = (tree / 'out/log.txt').stat().st_size
        try: do(sys.executable, f'tools/{t}.py', *([str(tree / 'out' / ZIP)] if t == 'shippedtest' else []), quiet=True)
        except SystemExit: bad.append(t); why(f'{t}: ' + (tree / 'out/log.txt').read_bytes()[a:].decode('utf-8', 'replace')); print(f'===== {t}\n' + (tree / 'out/log.txt').read_bytes()[a:].decode('utf-8', 'replace')[-2500:], flush=True)
    if bad: stop('not in order: ' + ', '.join(bad))
    z = tree / 'out' / ZIP; say('built', number, z.stat().st_size, 'bytes'); print(f'::notice title={ZIP}::{sha(z)}', flush=True); return z
def fetched(commit, tag, dest):
    """Waits for the run of our commit and takes what IT says it has built."""
    t0 = time.time(); r = None; say('GitHub builds')
    while not r or r['status'] != 'completed':
        if time.time() - t0 > 3600: stop('no build after an hour')
        time.sleep(75); l = [x for x in api(f'actions/runs?head_sha={commit}&event=push&per_page=20')['workflow_runs'] if x['head_branch'] == tag and x['path'].split('@')[0] == '.github/workflows/release.yml']; r = l[0] if l else None
    if r['conclusion'] != 'success':
        for j in api(f'actions/runs/{r["id"]}/jobs')['jobs']: [print(x['message']) for x in api(f'check-runs/{j["id"]}/annotations') if x['title'] == 'why']
    if r['conclusion'] != 'success' or r['head_sha'] != commit: stop('the build failed: ' + r['html_url'])
    j = next(x for x in api(f'actions/runs/{r["id"]}/jobs')['jobs'] if x['name'] == 'build'); h = [a['message'] for a in api(f'check-runs/{j["id"]}/annotations') if a['title'] == ZIP]
    if len(h) != 1 or not re.fullmatch('[0-9a-f]{64}', h[0]): stop('the run does not say what it has built')
    dest.parent.mkdir(parents=True, exist_ok=True); update.fetch(f'https://github.com/{REPO}/releases/download/{tag}/{ZIP}', dest, wait=15000)
    if sha(dest) != h[0]: stop('what lies on GitHub is not what the run has built')
    return dest

# ---- looking through what came
def pe(b):
    """(names it hands out with where they go, does it hold code) of a DLL"""
    o = struct.unpack_from('<I', b, 60)[0]; n, so = struct.unpack_from('<H', b, o + 6)[0], struct.unpack_from('<H', b, o + 20)[0]; S = [struct.unpack_from('<4I', b, o + 32 + so + 40 * i) for i in range(n)]; flags = [struct.unpack_from('<I', b, o + 60 + so + 40 * i)[0] for i in range(n)]; entry = struct.unpack_from('<I', b, o + 40)[0]
    at = lambda r: next(r - va + rp for vs, va, rs, rp in S if va <= r < va + max(vs, rs)); z = lambda r: b[at(r):b.index(b'\0', at(r))].decode('latin1'); d, size = struct.unpack_from('<2I', b, o + 136); imports = struct.unpack_from('<2I', b, o + 144)[0]; r = {}
    if d:
        x = struct.unpack_from('<11I', b, at(d))
        for i in range(x[6]): a = struct.unpack_from('<I', b, at(x[7]) + 4 * struct.unpack_from('<H', b, at(x[9]) + 2 * i)[0])[0]; r[z(struct.unpack_from('<I', b, at(x[8]) + 4 * i)[0])] = z(a) if d <= a < d + size else ''
    return r, bool(entry or imports or any(f & 0x20000020 for f in flags))
def asks(b):
    """{dll!name} that a program asks Windows for"""
    from imports import PE
    with tempfile.TemporaryDirectory() as d: p = Path(d) / 'x'; p.write_bytes(b); return {f'{k}!{n}' for k, v in PE(p).imports().items() for n in v}
def before(version):
    """The newest release of ours that is signed, to compare with: from GitHub, or --last ZIP."""
    d = update.newest(); z = WORK / 'last' / f'{d["version"]}.zip'
    if not update.signed(d): stop('the release on GitHub is not signed by us')
    if update.version(d['version']) >= update.version(version): stop(f'{d["version"]} is out already: a higher number, please')
    if not z.is_file() or sha(z) != d['sha256']: z.parent.mkdir(parents=True, exist_ok=True); update.fetch(f'https://github.com/{REPO}/releases/download/v{d["version"]}/{ZIP}', z, wait=15000)
    if sha(z) != d['sha256']: stop('the last release did not come whole')
    return z
def runs(z):
    """Does everything in the package find its modules with the Python that goes along (packtest.py)? Only Windows can ask that Python."""
    if os.name != 'nt': return say('packtest: not on this system')
    with tempfile.TemporaryDirectory() as d:
        with zipfile.ZipFile(z) as q: q.extractall(d)
        r = subprocess.run([sys.executable, '-B', str(R / 'tools/packtest.py'), os.path.join(d, 'app')], capture_output=True, text=True, encoding='utf-8', errors='replace', stdin=subprocess.DEVNULL, timeout=120)
    if r.returncode: stop('the package does not run with its own Python: ' + (r.stdout + r.stderr).strip()[-600:])
    say('packtest:', r.stdout.strip().splitlines()[-1][:120] if r.stdout.strip() else 'fine')

def look(z, tree, version, last, seen_=()):
    """Everything in the zip has to be explained by our own commit. seen_: files whose words the owner has looked at (--looked FILE,FILE)."""
    import checkzip as cz, make_release as m
    q = zipfile.ZipFile(z); have = {n: q.read(n) for n in q.namelist() if not n.endswith('/')}; bad = []; own = 0; js = lambda b: json.loads(b); old = zipfile.ZipFile(last); oldn = set(old.namelist())
    if len(have) != len([n for n in q.namelist() if not n.endswith('/')]): stop('a name is there twice')
    update.names(q)      # what every player's copy asks before it takes a release
    PY = {n for n in have if n.startswith('app/python/')}; made = {'app/version.txt': version.encode(), 'READ ME.txt': m.READ.replace('\n', '\r\n').encode(), 'app/logs/logs go here.txt': b'', 'app/LICENSE': (tree / 'shim/gcn/LICENSE').read_bytes()}; want = set(made) | {'app/files.txt', 'damascus_inf.exe', *(f'app/ours/{x}.dll' for x in (*PASSES, 'd1shim'))} | PY
    for n, b in have.items():
        s = n.removeprefix('app/source/') if n.startswith('app/source/') else 'mac/' + n[14:] if n.startswith('app/tools/mac/') else n[4:] if n.startswith(('app/tools/', 'app/server/', 'app/start/', 'app/logs/')) else None
        if n in made: b != made[n] and bad.append(f'{n} is not as it should be')
        elif n in want: pass
        elif s and '..' not in s.split('/') and (tree / s).is_file():
            c = (tree / s).read_bytes(); own += 1
            if b != c and not (n.startswith('app/start/') and js(b) == js(c)): bad.append(f'{n} is not what our source has')
        else: bad.append(f'{n}: where does that come from?')
    if have.get('app/files.txt', b'').decode().splitlines() != sorted(have): bad.append('app/files.txt does not name what is there')
    if gone := sorted(want - set(have)): stop('is missing: ' + ', '.join(gone))
    for d in PASSES:
        e, code = pe(have[f'app/ours/{d}.dll']); l = dict(x.strip().split('=') for x in (tree / f'shim/exports/{d}.def').read_text().splitlines() if '=' in x)
        if code: bad.append(f'{d}.dll holds code, though it only has to pass calls on')
        if e != l: bad.append(f'{d}.dll hands out other names than our list')
    note = []
    for n in ('app/ours/d1shim.dll', 'damascus_inf.exe'):
        new = sorted(asks(have[n]) - asks(old.read(n))); note += [f'{n} asks Windows for something new: ' + ', '.join(new)] if new else []
        if n.endswith('.dll') and set(pe(have[n])[0]) != set(pe(old.read(n))[0]): note.append(n + ' hands out other names than before: ' + ', '.join(sorted(set(pe(have[n])[0]) ^ set(pe(old.read(n))[0]))))
    import io; pins = json.loads((tree / 'tools/python-files.json').read_text())
    for n in sorted(PY):
        base = n.rpartition('/')[2]
        if n.endswith(('.exe', '.dll', '.pyd')): sha(have[n]) in pins.get(base, ()) or bad.append(f'{n} is not one of the known files of Python (tools/python-files.json)')
        elif n.endswith('.zip'):
            a, b = zipfile.ZipFile(io.BytesIO(have[n])), zipfile.ZipFile(io.BytesIO(old.read(n))) if n in oldn else None; x = [i for i in a.namelist() if not b or i not in b.namelist() or a.read(i) != b.read(i)]; note += [f"{len(x)} of {len(a.namelist())} parts of Python's library are not those of the last release: " + ', '.join(x[:12])] if x else []
        elif n not in oldn or have[n] != old.read(n): note.append(n + ' is not as in the last release')
    own_programs = {f'app/ours/{d}.dll' for d in PASSES if d != 'd1vcx11'} | {'app/ours/d1shim.dll'}
    if cz.check(z, programs={n: sha(b) for n, b in have.items() if n in PY or n in cz.PROGRAMS}, ours={hashlib.sha256(have[n]).digest() for n in own_programs if n in have}): bad.append('checkzip.py found something')
    bad += words_more(have, lambda n: old.read(n) if n in oldn else None, seen_)
    [print('  worth a look:', x) for x in note]; [print('  ***', x) for x in bad[:60]]
    if bad: stop(f'{len(bad)} finds. Nothing was signed')
    say(own, 'files are our own source,', len(PY), "are Python's, everything is explained;", len(note), 'things worth a look')
def signed(j, z, version):
    d = json.loads(Path(j).read_text('utf-8')); b = Path(z).read_bytes()
    if not update.signed(d): stop('not signed by us')
    if set(d) != {'version', 'size', 'sha256', 'sign'} or d['version'] != version or d['size'] != len(b) or d['sha256'] != sha(b): stop('signed for something else')
    return d
def newer(version):
    for k in range(8):      # GitHub's page does not answer now and then: 0.1.42 and 0.1.44 were refused for that, and went through a minute later
        try: d = update.newest(); break
        except (update.No, OSError, ValueError) as e:
            if k == 7: stop(f'the last release cannot be read ({e})')
            time.sleep(6)
    if update.version(version) <= update.version(d['version']): stop(f'{d["version"]} is out already')

def star(version):
    """The star on this Mac or, from another PC, nothing: it looks by itself every three hours and changes only while nobody plays."""
    s = Path.home() / 'damascus'
    if not (s / 'star').is_file(): return say('the star asks for itself every three hours and takes it when nobody plays')
    say('star:', run(s / 'star', 'update', quiet=True) or 'does not answer now, it tries by itself'); say('star has', (s / 'version.txt').read_text().strip(), 'now; it changes when nobody is on it')
def tests(tree):
    e = dict(tidy_env(), PYTHONIOENCODING='utf-8'); e.pop('D1_PRIVATE', 0)
    l = [t for t in (*TESTS, *(OTHER if importlib.util.find_spec('cryptography') else [])) if os.name == 'nt' or t != 'checkziptest']      # that one plants python.exe: GitHub's Windows has run it
    if os.name == 'nt': l += HOME      # the line between two PCs: ten minutes on GitHub ended there on 30 Dec 2026
    from concurrent.futures import ThreadPoolExecutor as Pool
    with Pool(3) as pool: r = list(pool.map(lambda t: subprocess.run([sys.executable, str(tree / f'tools/{t}.py')], cwd=tree, env=e, capture_output=True, text=True, encoding='utf-8', errors='replace'), l))      # none uses what another one uses
    bad = [f'{t}: ' + (q.stdout + q.stderr)[-800:] for t, q in zip(l, r) if q.returncode]
    if bad: stop('\n'.join(bad))
    say('tests:', ', '.join(l), 'fine')
def main(a):
    if a[:1] == ['build']: return build(a[1])
    if a[:1] == ['signed']: signed(a[1], a[2], a[3]); newer(a[3]); return say('signed by us, for this very zip')
    o = lambda n: a[a.index(n) + 1] if n in a else None; dry = '--dry' in a; again = a[:1] == ['rebuild']; v = a[1] if again else a[0] if a else ''
    if not re.fullmatch(r'\d{1,4}\.\d{1,4}\.\d{1,4}', v): sys.exit(__doc__)
    WORK.mkdir(mode=0o700, exist_ok=True)
    if again: return rebuild(v)
    if 'D1_PRIVATE' not in os.environ and PRIVATE.is_file() and not (R / 'user/player.json').exists(): os.environ['D1_PRIVATE'] = str(PRIVATE)
    zip_ = o('--zip') and str(Path(o('--zip')).resolve()); last = Path(o('--last')).resolve() if o('--last') else before(v); seen_ = (o('--looked') or '').split(','); only = '--build-only' in a; C = checkout(v, o('--notes'), dry, last, seen_); commit = git(C, 'rev-parse', 'HEAD'); say('the source is committed as', commit[:12], 'and clean'); tests(C); b = f'build-v{v}'
    if dry:
        z = build(v, C) if '--build' in a else Path(zip_ or stop('--build or --zip FILE'))
    else:
        if not KEY.is_file(): stop(f'no key for GitHub in {KEY}. In the browser: upload all files of {C} (without .git) to the repository, make the tag {b}, and start this again with --from-github') if '--from-github' not in a else None
        if not only and not SIGN.is_file(): stop(f'no signing key here ({SIGN})')
        up = there(b)
        if up and up != commit: stop(f'{b} is on GitHub already, for another source: take the next number')
        if not up and '--from-github' not in a: anonymous(C); git(C, 'push', '-q', '--atomic', f'git@github.com:{REPO}.git', *([] if only else [f'{commit}:refs/heads/main']), f'{commit}:refs/tags/{b}')
        z = fetched(commit, b, WORK / f'v{v}' / ZIP)
    look(z, C, v, last, seen_)
    runs(z)
    if dry: say('DRY RUN: here it would be signed', 'with the key that lies here' if SIGN.is_file() else '(NO signing key on this machine)', 'and sent', 'with the key for GitHub that lies here' if KEY.is_file() else '(NO key for GitHub on this machine)', '. Nothing has left this PC:', z); return
    if only: return say(f'BUILD ONLY: GitHub built it and it is as it should be. Not signed, nobody gets it: {z}. Take {b} away on the page when you are done')
    run(sys.executable, T / 'sign.py', z); j = z.with_name('latest.json'); d = signed(j, z, v); say('signed'); git(C, 'tag', '-f', '-a', f'v{v}', '-m', j.read_text('utf-8'), commit)
    if there(f'v{v}') == commit: say('the signed tag is there already')
    elif KEY.is_file(): git(C, 'push', '-q', f'git@github.com:{REPO}.git', f'refs/tags/v{v}')
    else: say(f'no key for GitHub: in the browser, make the release v{v} and give it {z} and {j}')
    t0 = time.time(); say('GitHub publishes')
    while True:
        time.sleep(20)
        try:
            if update.newest() == d: break
        except (update.No, OSError, ValueError): pass
        if time.time() - t0 > 1800: stop(f'v{v} is not out after half an hour: https://github.com/{REPO}/actions')
    (WORK / 'back').mkdir(exist_ok=True); update.get(d, WORK / 'back' / ZIP); say('downloaded again, the same bytes, signed by us. v' + v, 'is out'); star(v)
def rebuild(v):
    """On a PC with Rust and Visual Studio: the published programs against our own build of the same commit."""
    D = Path(tempfile.mkdtemp(prefix='again-', dir=WORK)) / 'repo'; run('git', '-c', 'core.autocrlf=false', 'clone', '-q', '--depth', '1', '-b', f'v{v}', f'https://github.com/{REPO}', D); z = D.parent / 'published.zip'; update.fetch(f'https://github.com/{REPO}/releases/download/v{v}/{ZIP}', z, wait=15000); mine = build(v, D); compare(z, mine)
def compare(a, b):
    a, b = zipfile.ZipFile(a), zipfile.ZipFile(b); l = sorted(set(a.namelist()) | set(b.namelist())); x = [n for n in l if n not in a.namelist() or n not in b.namelist() or a.read(n) != b.read(n)]; say(len(l) - len(x), 'files the same;', 'different: ' + ', '.join(x) if x else 'none different: GitHub built what our source says'); return x
if __name__ == '__main__': main(sys.argv[1:])
