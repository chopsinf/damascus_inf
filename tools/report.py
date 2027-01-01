# SPDX-License-Identifier: GPL-2.0-or-later
"""A tester's report: one small zip on their own PC, which they give us on Discord themselves. Nothing here goes on a line. run.py calls it: when the page "Report a problem" asks (shim/src/report.rs), after a crash, and at the end when F8 was pressed and no report made.
report.py look FILE.zip      shows what is in one
What goes in is chosen, not what stays out: of the logs only the kinds of lines named here, of the PC only the fields named here. Then the words that belong to this person and to others are taken out, and at last everything is looked through once more: a line in which something is still found is dropped."""
import ctypes, hashlib, json, os, re, shutil, socket, struct, subprocess, sys, threading, time, zipfile, zlib; from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent)); from shapes import SHAPES; import ready
R = Path(__file__).resolve().parent.parent; LONGEST, MOST, AROUND = 240, 400_000, 120      # letters of the sentence; bytes of a log; seconds of it
NAMES = ('report.json', 'game.log.txt', 'server.log.txt', 'picture.png', 'WHAT IS IN HERE.txt'); SORTS = ('Something else', 'Picture', 'Sound', 'Slow or jerky', 'Controls', 'Connection to others', 'Bots', 'Match and rules', 'Items and menus')

# ---- which build
def build_of(run):
    """The number build.rs has put into d1shim.dll."""
    try: m = re.search(rb'D1BUILD ([0-9.]{4,20}) ', (Path(run) / 'd1shim.dll').read_bytes()); return m[1].decode() if m else 'before 27 Dec 2026'
    except OSError: return 'not known'
def parts_of(root):
    """Six letters for the server and the starters, which are not in that dll: another number, other files."""
    h = hashlib.sha256(); [h.update(p.name.encode() + p.read_bytes().replace(b'\r\n', b'\n')) for d in ('server', 'tools') for p in sorted((Path(root) / d).glob('*.py')) if d == 'server' or p.name in ('run.py', 'report.py', 'ready.py', 'bridge.py')]; return h.hexdigest()[:6]

# ---- the PC
def _reg(path, *names):
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as k:
            o = []
            for n in names:
                try: o.append(winreg.QueryValueEx(k, n)[0])
                except OSError: o.append(None)
            return o
    except OSError: return [None] * len(names)
def screens():
    u = ctypes.WinDLL('user32'); o = []
    for i in range(16):
        d = ctypes.create_string_buffer(840); struct.pack_into('<I', d, 0, 840)
        if not u.EnumDisplayDevicesW(None, i, d, 0): break
        if not struct.unpack_from('<I', d, 324)[0] & 1: continue                              # not part of the desktop
        m = ctypes.create_string_buffer(220); struct.pack_into('<H', m, 68, 220)
        if u.EnumDisplaySettingsW(ctypes.c_wchar_p(d.raw[4:68].decode('utf-16-le').split('\0')[0]), -1, m): w, h, _, hz = struct.unpack_from('<4I', m, 172); o.append(f'{w} x {h}, {hz} Hz')
    return o
def pc(root=R):
    """Only what tells one kind of PC from another. No name, no serial number, no address."""
    name, shown, build, rev = _reg(r'SOFTWARE\Microsoft\Windows NT\CurrentVersion', 'ProductName', 'DisplayVersion', 'CurrentBuild', 'UBR'); name = str(name or 'Windows'); name = name.replace('Windows 10', 'Windows 11') if str(build or '').isdigit() and int(build) >= 22000 else name      # Windows 11 still calls itself 10 there
    all_, free, more = ready.memory(); g = lambda x: round(x / ready.GB, 1); c = ready.cards(); cards = []; base = r'SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}' '\\'
    for i in range(12):
        n, v, date, size = _reg(base + f'{i:04}', 'DriverDesc', 'DriverVersion', 'DriverDate', 'HardwareInformation.qwMemorySize')
        if n: size = int.from_bytes(size, 'little') if isinstance(size, bytes) else size or 0; cards = [c for c in cards if c['name'] != n] + [dict(name=str(n), driver=str(v), date=str(date), memory_gb=g(size))]      # the entries of older drivers stay behind; the last one is in use
    return dict(windows=f'{name} {shown or ""} ({build}.{rev})', processor=' '.join(str(_reg(r'HARDWARE\DESCRIPTION\System\CentralProcessor\0', 'ProcessorNameString')[0]).split()), threads=os.cpu_count() or 0, memory_gb=g(all_), memory_free_gb=g(free), memory_left_gb=g(more), disk_free_gb=g(shutil.disk_usage(root).free), cards=cards, vulkan=(c or {}).get('cards', []), screens=screens())
def settings(user):
    """The choices of the pages: numbers and words of ours only."""
    o = {}
    for n in ('video', 'mouse', 'pad', 'pace', 'controls', 'bots', 'lineup'):
        try: t = (Path(user) / f'{n}.txt').read_text(encoding='utf-8', errors='replace')[:3000]
        except OSError: continue
        o[n] = [l.strip() for l in t.splitlines() if re.fullmatch(r'[a-z_0-9 .,:|+-]{1,60}', l.strip())][:80]
    return o

# ---- what must not go out
def _lines(f, how=str.splitlines):
    try: return how(Path(f).read_text(encoding='utf-8', errors='replace'))
    except (OSError, ValueError): return []
def _names(f): d = _lines(f, json.loads); return [d.get(k) for k in ('name', 'clan', 'tag')] if isinstance(d, dict) else []
SAID = [re.compile(x) for x in (r'\[(?:\d+\.){3}\d+:\d+##([^\]]{1,40})\]', r'channel (?:\d+\.){3}\d+:\d+##(.{1,40}?)\(id ', r'CHAT (?:team|all) (.{1,40}?): ', r"'name': '([^']{1,40})'")]      # where the logs name somebody
class Private:
    """Words of this person and of others, and what stands in their place."""
    def __init__(s, root, user, texts=()):
        root, user = Path(root), Path(user); s.put = {}; s.n = 0; me = _names(user / 'player.json'); add = lambda w, to: isinstance(w, str) and len(w := w.strip()) > 1 and not w.isdigit() and s.put.setdefault(w.lower(), to)
        for w in me: w not in ('Guardian', '') and add(w, '<me>')
        codes = [x for f in ('user/laptop-code.txt', 'user/playit/address.txt', 'last.txt', 'away.txt') for x in _lines(root / f, str.split)] + [l.split('\t')[-1] for l in _lines(root / 'user/invite.txt')] + [x for x in _lines(user / 'who.txt', str.split)]
        for f in (root / 'laptop.json', root / 'game/laptop/laptop.json'): codes += [y for v in (_lines(f, json.loads) or {}).values() for y in (v if isinstance(v, list) else [v]) if isinstance(y, str)]
        for w in codes: add(w, '<address or code>'); ':' in w and add(w.rpartition(':')[0], '<address or code>')
        try: add((user / 'console_id.bin').read_bytes().hex(), '<number>')
        except OSError: pass
        for w in (os.environ.get('USERNAME'), Path.home().name, *_reg(r'SOFTWARE\Microsoft\Windows NT\CurrentVersion', 'RegisteredOwner', 'RegisteredOrganization')): add(w, '<Windows name>')
        for w in (os.environ.get('COMPUTERNAME'), socket.gethostname(), os.environ.get('USERDOMAIN'), *[l.split('\t')[0] for l in _lines(root / 'user/pc-names.txt')]): add(w, '<PC>')
        others = [l.split('\t')[1] for l in _lines(user / 'friends.txt') if l.count('\t')] + [l.split('\t')[4] for l in _lines(user / 'chat.txt') if l.count('\t') > 4] + [x for f in sorted(root.glob('user*/player.json')) if f.parent != user for x in _names(f)] + [x for t in texts for p in SAID for x in p.findall(t)]
        for w in others:
            if isinstance(w, str) and len(w.strip()) > 1 and w.strip() != 'Guardian' and w.strip().lower() not in s.put: s.n += 1; add(w, f'Player {s.n}')
        s.of = re.compile('|'.join(rf'(?<!\w){re.escape(w)}(?!\w)' for w in sorted(s.put, key=len, reverse=True)) or r'(?!)', re.I); s.anywhere = [w for w in s.put if len(w) > 5 and w not in COMMON]
    def words(s, t): return s.of.sub(lambda m: s.put.get(m[0].lower(), '<name>'), t)
    def clean(s, t):
        """One line of a text of any kind."""
        for p, to in SHAPE: t = p.sub(to, t)
        return s.words(t)
    def finds(s, t):
        """The last look: what is still there. The words put in for others do not count."""
        t = re.sub(r'<[A-Za-z ]+>|Player \d+', ' ', t); b = t.encode('utf-8'); l = t.lower(); return [k for k, p in SHAPES if p.search(b)] + [to for w, to in s.put.items() if (w in l if w in s.anywhere else re.search(rf'(?<!\w){re.escape(w)}(?!\w)', l))] + [k for k, p in STILL if p.search(t)]
COMMON = {'player', 'destiny', 'windows', 'desktop', 'renderer', 'server', 'normal', 'default', 'workgroup', 'microsoft'}      # somebody can be called so, and inside longer words it means nothing
SHAPE = [(re.compile(x, f), to) for x, f, to in (
    (r'''(?:\\\\[?.]\\)?\b[A-Za-z]:[\\/][^"'<>|*?\n]*|\\\\[\w.-]+\\[^"'<>|*?\n]*|/(?:c/)?(?:Users|home)/[^"'<>|*?\n]*''', 0, '<folder>'), (r'\b[a-z][a-z0-9+.-]*://[^\s"\')]+', re.I, '<link>'), (r'[\w.+-]+@[\w-]+(?:\.[\w-]+)+', 0, '<mail>'),
    (r'\b[A-Z2-9]{5}(?:-[A-Z2-9]{5}){3}\b', re.I, '<address or code>'), (r'\{?\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b\}?', re.I, '<number>'), (r'\bS-1-\d+(?:-\d+){2,}', 0, '<number>'), (r'(?<![\w.])(?:[0-9A-F]{2}[:-]){5,}[0-9A-F]{2}(?!\w)', re.I, '<number>'),
    (r'(?<![\d.])(?!127\.\d+\.\d+\.\d+)(?:\d{1,3}\.){3}\d{1,3}(?![\d.])(?::\d+)?', 0, '<address>'), (r'(?<![\w:])(?=[0-9a-f:]*[0-9a-f]{3})(?:[0-9a-f]{0,4}:){3,7}[0-9a-f]{0,4}(?![\w:])', re.I, '<address>'),
    (r'\b(?!127\.)[\w-]+(?:\.[\w-]+)+:\d{2,5}\b', 0, '<address>'), (r'\b[\w-]+(?:\.[\w-]+)*\.(?:gg|io|net|com|org|link|me|xyz|dev|de|uk|fr|eu|local|lan|home)\b', re.I, '<address>'),
    (r'\b(?:gh[pousr]_|github_pat_|sk-)[\w-]{10,}', 0, '<key>'), (r'(?:\b[0-9a-f]{2}\b[ ,]?){6,}', re.I, '<bytes> '), (r'\b(?:0x)?(?=[0-9a-f]*\d)[0-9a-f]{12,}\b', re.I, '<number>'), (r'\b\d{11,}\b', 0, '<number>'))]
STILL = [('an address', re.compile(r'(?<![\d.])(?!127\.)(?:\d{1,3}\.){3}\d{1,3}(?![\d.])')), ('a mail address', re.compile(r'\S@\w+\.\w')), ('a folder', re.compile(r'\b[A-Za-z]:\\|[\\/][Uu]sers[\\/]')), ('a long number', re.compile(r'\d{15,}'))]

# ---- the logs
MODULE = r'(?:[\w.-]+\+0x[0-9a-f]+|0x[0-9a-f]+)'; FAULT = [re.compile(x, re.I) for x in (rf'EXCEPTION 0x[0-9a-f]+ at {MODULE}(?: (?:read|write|exec) 0x[0-9a-f]+)?', r'  stack candidates:(?: 0x[0-9a-f]+)*', rf'  BACKTRACE(?: \| {MODULE})*', rf'  FELL registers:(?: r\w{{1,2}}=(?:{MODULE}|stack[+-]0x[0-9a-f]+|data))*',
    rf'  FELL way: (?:back from a system call at {MODULE}, its return address was overwritten|called from {MODULE}|unknown, on top of the stack lies {MODULE}|unknown|the stack pointer is not in the stack)', rf'  FELL stack: \d+ words to its end, \d+ of them 0 from here on, \d+ other than 0:(?: 0x[0-9a-f]+={MODULE})*')]      # taken as they are, and nothing behind them: "stack text" may hold anything
STATE = re.compile(r"GAME [\w:]*state_manager: Entering state '([a-z_:0-9]+)' for reason '([a-z_:.0-9]+)'")
GAME = re.compile('|'.join((r'D1BUILD ', r'NOW ', r'EVEN ', r'READS', r'LONG picture', r'HALT ', r'HANG ', r'NO PICTURE', r'REPORT ', r'RENDERER (?!volume type|sees game|target|channels|texture |copy |saved)', r'GPU(?! constant)', r'LOW MEMORY', r'UNMADE: ', r'GONE: ', r'WINDOW ', r'CORES ', r'PACE ', r'TICK ', r'VIEW ', r'KEEP ', r'PIPELINES ', r'BAKED ', r'SHADER rejected', r'MOUSE ', r'AIM ', r'FEEL ', r'AUDIO (?!CHIP|voice)', r'XAudio2 ', r'PAD ', r'INPUT controller ', r'CONTROLS ',
    r'ROUND ', r'APRIL a (?:match|round)', r'REVIVE', r'SIDES', r'FADES', r'DIRECTOR', r'CHOSEN', r'TEAMS (?:ready|bots|unexpected)', r'TEAMS: ', r'BOTS ', r'FRIEND ', r'GUARD', r'CHAT (?:open|switched)', r'PAGES (?!order|builder|\d+ letters|font)', r'PRIVATE', r'PARTY (?:started|left)', r'NET: ', r'HOOK FAILED', r'QUIT ', r'window closed', r'ended through', r'process detaching', r'game log', r'content list', r'hang watch', r'CARGO: \d+ MB', r'\w+(?: [\w\' ]+)?: (?:unexpected|no room|not the)',
    r'GAME world_controller:state', r'GAME networking:stream_manager:retail: Local peer'))); SERVER = re.compile('|'.join((r'ready$', r'build ', r'STUN \d+ unavailable', r'content list', r'BAP (?:listening|connection|channel|bad|encrypted|FAILED|waits|has no)', r'HOST FAILED', r'SIGN-ON', r'NO ANSWER', r'no answer', r'THE MAP IS LOADED', r'MATCH:', r'GAME:(?! this names| seat \d+ is held)', r'PLACE: (?!seat \d+ says)', r'CAREER:', r'JOBS', r'JOB ', r'CARD:', r'BOON', r'EQUIP', r'PERK', r'VENDOR', r'VAULT', r'INFUSED', r'not infused', r'MARKED', r'DISMANTLED', r'not dismantled', r'CLOSET FAILED',
    r'seat [\d-]+(?:: report not read| reports:| is used again| wants| cannot reach| goes to| is in generation)', r'matchmaking s', r'a match may start', r'the person has a private', r'where is host', r'subscribed to family \d+ of \S+ NO ANSWER', r'world server message number \d+: NO', r'activity.py', r'another copy asks for family \d+: nothing')))
# A game often goes on for minutes after an EXCEPTION, with one of its threads gone (27 Dec 2026: 60 to 200 s in five logs), so the time around the last ones is taken too, not only the end.
def ends(f, head=300_000, tail=24_000_000):
    """The beginning and the last part of a log, which can have hundreds of megabytes; whole lines only."""
    try:
        with open(f, 'rb') as h: a = h.read(head); z = os.fstat(h.fileno()).st_size; h.seek(max(head, z - tail) if z > head else z); b = h.read(tail)
    except OSError: return [], []
    if z > head: a = a[:a.rfind(b'\n') + 1] if z - tail > head else a
    d = lambda x: x.decode('utf-8', 'replace').splitlines()
    return (d(a), d(b)[1:]) if z - tail > head else (d(a + b), [])
def parse(lines, server=False):
    """[time in seconds, text] of each line; one without a time belongs to the line before it and is left out here."""
    p = re.compile(r'\s*(\d+\.\d+) (.*)' if server else r'\s*(\d+) \[\s*\d+\] (.*)'); o = []
    for l in lines:
        if m := p.match(l): o.append((float(m[1]) if server else int(m[1]) / 1000, m[2]))
    return o
def tidy(l, private, server):
    """One line as it may go out, or None."""
    if not server:
        for p in FAULT:
            if m := p.match(l): return m[0]
        if m := STATE.match(l): return f"GAME state {m[1]}, reason {m[2]}"
    t = l.strip() if server else l
    if not (SERVER if server else GAME).match(t): return None
    t = private.clean(re.split(r'; message |, starts |: message ', t)[0])[:600]; t = re.sub(r'''(["'])((?:(?!\1).){25,})\1''', r'\1...\1', t); return None if private.finds(t) else t
def cut(lines, private, server=False, when=None):
    """What is left of these lines: [(time, text)]. The same line again and again (only its numbers differ) stands there forty times at most."""
    n = {}; o = []; gone = 0
    for at, l in lines:
        if when and not any(a <= at <= b for a, b in when): continue
        t = tidy(l, private, server)
        if t is None: gone += 1; continue
        k = re.sub(r'[0-9a-f]*\d[0-9a-f]*', '#', t)[:80]; n[k] = n.get(k, 0) + 1
        if n[k] <= 40: o.append((at, t))
    return o, gone + sum(max(0, x - 40) for x in n.values())
def write_down(first, l, gone):
    b = [f'{at - first:10.3f}  {t}' for at, t in l]; size = 0; keep = []
    for x in reversed(b):
        size += len(x.encode()) + 1
        if size > MOST: break
        keep.append(x)
    return '\n'.join([f'({gone} lines of kinds that are of no use here, or that could hold something private, are left out)', *reversed(keep)]) + '\n'
def logs(log, private_of, mark=True):
    """The two logs, and what is told by them: {state, map, mode, ...}. private_of: gets the raw text, for the names in it."""
    log = Path(log); ga, gb = ends(log); sa, sb = ends(str(log)[:-4] + '.server.log', 300_000, 40_000_000); private = private_of(['\n'.join(x) for x in (ga, gb, sa, sb)]); a, b = parse(ga), parse(gb); g = a + b; s = parse(sa, True) + parse(sb, True); f = {}
    if not g: return private, 'No log of the game: it did not get that far.\n', write_down(0, *cut(s, private, True)), f
    first, last = g[0][0], g[-1][0]
    if last < first - 1: g = [(t + (1_000_000 if t < first - 1 else 0), x) for t, x in g]; last = g[-1][0]      # the shim's clock starts again at 0 after 11 days
    marks = [t for t, x in g if x == 'REPORT this moment'][-3:] if mark else []; when = [(first, first + 45), (last - AROUND, last)] + [(t - 60, t + 20) for t in marks] + [(t - 20, t + 2) for t in [t for t, x in g if x.startswith('EXCEPTION')][-3:]]; l, gone = cut(g, private, False, when)
    away = first - .4; sl, sgone = cut(s, private, True, [(x - away, y - away) for x, y in when])      # run.py starts the server 0.4 s before the game
    for t, x in g:
        if m := STATE.match(x): f['state'] = m[1]
        elif x.startswith('NOW ') and (m := re.match(r'NOW ([\w:]+), (\d+) pictures a second, the worst second (\d+), wanted (\d+), memory (\d+) MB', x)): f.update(pictures=int(m[2]), worst=int(m[3]), wanted=int(m[4]), game_memory_mb=int(m[5]))
        elif x.startswith('NOW stuck'): f['stuck'] = True
        elif x.startswith('NOW it goes on'): f.pop('stuck', None)
        elif x.startswith(('window closed by the user', 'QUIT to desktop', 'ended through the live link')): f['ended'] = True
        elif x.startswith('EXCEPTION'): f['fault_ago'] = round(last - t, 1)
    for _, x in s:
        if m := re.match(r'\s*MATCH: (.{1,40}?) \((-?\d+)\) on (.{1,40}?) \((-?\d+)\)', x): f.update(mode=private.clean(m[1]), map=private.clean(m[3]))
        elif m := re.match(r"\s*matchmaking settings .*: the '([\w ]{1,40})' ones", x): f['searched'] = m[1] if m[1] != 'mission' else ''      # that is every list without settings of its own
    f['minutes'] = round((last - first) / 60, 1); return private, write_down(first, l, gone), write_down(.4, sl, sgone), f

# ---- the picture: the shim's bitmap (960 wide at most) as a PNG, written here because the kit has nothing that could
def png(bmp):
    if len(bmp) < 54 or bmp[:2] != b'BM': return b''
    w, h = struct.unpack_from('<ii', bmp, 18); h = -h
    if not (0 < w <= 2000 and 0 < h <= 2000) or len(bmp) != 54 + w * h * 4: return b''
    o = bytearray(); was = bytes(w * 3)
    for y in range(h):
        r = bmp[54 + y * w * 4:54 + (y + 1) * w * 4]; n = bytearray(w * 3); n[0::3], n[1::3], n[2::3] = r[2::4], r[1::4], r[0::4]; o.append(2); o += bytes((a - b) & 255 for a, b in zip(n, was)); was = n
    part = lambda k, d: struct.pack('>I', len(d)) + k + d + struct.pack('>I', zlib.crc32(k + d)); return b'\x89PNG\r\n\x1a\n' + part(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0)) + part(b'IDAT', zlib.compress(bytes(o), 9)) + part(b'IEND', b'')

# ---- the zip
def about(d, pic):
    p = d['pc']; f = d['facts']; row = lambda n, x: f'  {n:<12}{x}'
    return '\n'.join(['A report about a problem with the game. It was made on the PC of the person who reports. If that PC plays on a star, it goes to that star when they press the button, and to nobody else; without a star it is not sent.', '', 'In it:', row('Sentence', f'"{d["text"]}"' if d['text'] else '(none was written)'), row('About', d['sort']), row('Build', f'{d["build"]}, other parts {d["parts"]}'),
        row('Where', ', '.join(str(x) for x in (f.get('state'), f.get('mode') or f.get('searched'), f.get('map')) if x) or 'not known'), row('Pictures', f'{f["pictures"]} a second, the worst second {f["worst"]}' if 'pictures' in f else 'not known'), row('Windows', p['windows']), row('Processor', f'{p["processor"]}, {p["threads"]} threads'), row('Memory', f'{p["memory_gb"]} GB, {p["memory_free_gb"]} free'),
        *[row('Card', f'{c["name"]}, driver {c["driver"]} of {c["date"]}, {c["memory_gb"]} GB') for c in p['cards']], *[row('Screen', x) for x in p['screens']], row('Settings', ', '.join(d['settings']) or 'as at first'), row('Logs', f'the start and the last {AROUND // 60} minutes of the game\'s and the server\'s log, chosen lines only'), row('Picture', 'what was on the screen when F8 was pressed, unchanged: NAMES THAT WERE ON THE SCREEN CAN BE READ IN IT. Delete picture.png from the zip if you do not want that' if pic else 'none'),
        '', 'Taken out: the Windows name and folders, the name of the PC, addresses, invite and join codes, chat, numbers of accounts and consoles. Other people are called Player 1, Player 2 and so on.', 'You can open every file in here with a double click and read it before you give it to anybody.', ''])
def make(root, user, run, log, kind='problem', text='', sort='', picture=True, code=None, out=None, name=None):
    """-> the finished zip. kind: problem, crash, freeze, start (it never got going)."""
    root, user = Path(root), Path(user); private, game, server, facts = logs(log, lambda t: Private(root, user, t)); clean = lambda x: '...' if private.finds(y := private.clean(x)) else y
    text = ' '.join(''.join(c if c.isprintable() else ' ' for c in text).split())[:LONGEST]; pic = b''
    if picture:
        try: pic = png((user / 'report.bmp').read_bytes())
        except OSError: pass
    try: machine = pc(root)
    except Exception as e: machine = dict(windows='not known: ' + type(e).__name__, processor='', threads=0, memory_gb=0, memory_free_gb=0, memory_left_gb=0, disk_free_gb=0, cards=[], vulkan=[], screens=[])      # a report without it is better than none
    d = dict(format=1, kind=kind, text=clean(text), sort=sort if sort in SORTS else SORTS[0], build=build_of(run), parts=parts_of(root), when=time.strftime('%Y-%m-%d %H:%M'), exit=f'{code:#x}' if code else '', facts={k: clean(v) if isinstance(v, str) else v for k, v in facts.items()}, pc=machine, settings=settings(user))      # the PC and the settings are chosen fields, and a driver's number looks like an address
    files = {'WHAT IS IN HERE.txt': about(d, pic).encode(), 'report.json': json.dumps(d, indent=1).encode(), 'game.log.txt': game.encode(), 'server.log.txt': server.encode()}
    for n, b in files.items():      # the last look, at the very bytes that go in
        if n.endswith('.log.txt') and (bad := [i for i, l in enumerate(b.decode().split('\n')) if private.finds(l)]): files[n] = '\n'.join('(left out)' if i in bad else l for i, l in enumerate(b.decode().split('\n'))).encode()
    if pic: files['picture.png'] = pic
    out = Path(out or root / 'reports'); out.mkdir(exist_ok=True); z = out / (name or f'D1-REPORT-{kind}-{time.strftime("%m%d-%H%M%S")}.zip')
    with zipfile.ZipFile(str(z) + '.new', 'w', zipfile.ZIP_DEFLATED) as q:
        for n in NAMES:
            if n in files: i = zipfile.ZipInfo(n); i.compress_type = zipfile.ZIP_DEFLATED; q.writestr(i, files[n])      # no times and no rights of the files here
    os.replace(str(z) + '.new', z); return z
def goes(user):
    """Do reports go to a star from this PC by themselves? With a key to one, and unless user/logs.txt says no."""
    try: import logbox; return logbox.allowed(user) and 'D1S' in (Path(user) / 'star.txt').read_text(encoding='utf-8', errors='replace')
    except (OSError, ImportError): return False
def send(z, wait=0):
    """Lay it out for tools/logbox.py Mail in the program that started the game. -> has the star got it within so many seconds?"""
    w = Path(str(z) + '.wait'); w.write_text('', encoding='utf-8'); e = time.time() + wait
    while w.exists() and time.time() < e: time.sleep(.2)
    return not w.exists()
def folder(z):
    """Windows' own window with the file marked."""
    if not os.environ.get('D1_NOBOX'): subprocess.Popen(f'explorer /select,"{z}"')

# ---- beside the game
def wanted(e):
    """Does somebody sit here who can write a sentence? Not for test players and test runs. D1_REPORT=0 or 1 decides otherwise."""
    return e['D1_REPORT'] == '1' if e.get('D1_REPORT') in ('0', '1') else not any(e.get(k) for k in ('D1_NO_RENDER', 'D1_QUIET', 'D1_PRESS'))
class Beside:
    """Answers the page in the game while it runs."""
    def __init__(s, root, user, run, log):
        s.a = (Path(root), Path(user), Path(run), Path(log)); s.last = None; s.over = s.sent = False; [(s.a[1] / f).unlink(missing_ok=True) for f in ('report.ask', 'report.say', 'report.bmp')]; threading.Thread(target=s.go, daemon=True).start()
    def go(s):
        while not s.over: time.sleep(.3); s.look()
    def look(s):
        root, user, run, log = s.a; f = user / 'report.ask'
        if not f.exists(): return
        try: q = dict(l.split('\t', 1) for l in f.read_text(encoding='utf-8', errors='replace').splitlines() if '\t' in l); f.unlink()
        except OSError: return
        if 'open' in q: s.last and folder(s.last); return
        try: s.last = z = make(root, user, run, log, 'problem', q.get('text', ''), q.get('sort', ''), q.get('picture') == '1'); (user / 'report.bmp').unlink(missing_ok=True); s.sent = goes(user); a = f'1\tDone: {z.name}, {max(1, z.stat().st_size >> 10)} KB, in the folder app\\reports. Drag it into Discord. The folder also opens when you close the game.' if not s.sent else '1\tSent. Thank you! A copy is in the folder app\\reports.' if send(z, 40) else '1\tSaved. Your star cannot be reached right now: the report is sent by itself as soon as it can.'
        except Exception as e: a = f'0\tThat did not work ({type(e).__name__}). The report was not made.'
        try: (user / 'report.say.w').write_text(a + '\n', encoding='utf-8'); os.replace(user / 'report.say.w', user / 'report.say')
        except OSError: pass
def how_it_ended(code, log):
    """'' when it was meant: closed, quit, or stopped by somebody. A program ended by force from the Task Manager has code 1: then only a game that stood still is worth a report."""
    f = facts_only(log)
    if f.get('ended') or code == 0: return ''
    if code == 0xD1D10001 or code >= 0xC0000000 and f.get('minutes', 0) < .2 and 'fault' not in f: return 'start'
    if code >= 0xC0000000 or f.get('fault_ago', 99) < 10: return 'crash'
    return 'freeze' if f.get('stuck') else ''
def facts_only(log):
    f = {}; a, b = ends(log, 300_000, 3_000_000); g = parse(a) + parse(b)
    for t, x in g:
        if x.startswith(('window closed by the user', 'QUIT to desktop', 'ended through the live link')): f['ended'] = True
        elif x.startswith('EXCEPTION'): f['fault'] = t
        elif x.startswith('NOW stuck'): f['stuck'] = True
        elif x.startswith('NOW it goes on'): f.pop('stuck', None)
    if g: f['minutes'] = (g[-1][0] - g[0][0]) / 60
    if g and 'fault' in f: f['fault_ago'] = g[-1][0] - f['fault']
    return f
def after(root, user, run, log, code, beside=None):
    """When the game has ended: a report by itself after a crash, or when F8 was pressed and nobody made one. In a window of its own, for the sentence; the report is there before the question, so closing the window loses nothing."""
    if beside: beside.over = True
    kind = how_it_ended(code, log); kept = (Path(user) / 'report.bmp').exists()
    if not kind and not kept:
        if beside and beside.last and not beside.sent: folder(beside.last)
        return None
    a = [sys.executable, str(Path(__file__).resolve()), 'after', str(root), str(user), str(run), str(log), kind or 'problem', str(code or 0)]
    if kind and code in ready.CODES: print('*** ' + ready.CODES[code], flush=True)
    try: subprocess.run(a, creationflags=0 if os.environ.get('D1_NOBOX') or os.environ.get('D1_PARTY') else 0x10, timeout=600)      # 0x10: a window of its own
    except subprocess.TimeoutExpired: pass
    return kind
def window(root, user, run, log, kind, code):
    """What the person sees after the game."""
    if os.environ.get('D1_PARTY') and not os.environ.get('D1_NOBOX'):      # damascus_inf.exe: no black window, nothing to type outside the game
        code = int(code); z = make(root, user, run, log, kind, code=code); (Path(user) / 'report.bmp').unlink(missing_ok=True); say = {'crash': 'The game crashed. That was not your fault.', 'freeze': 'The game froze and had to be closed.', 'start': 'The game did not start properly.', 'problem': 'You pressed F8 in the game: that moment is saved.'}[kind]
        to = goes(user); tell = f'A small report was made on this PC:\n{z.name}\n\nOK sends it to the star you play on. Cancel keeps it here.' if to else f'A small report was made on this PC. It was NOT sent anywhere:\n{z.name}\n\nOK opens its folder. Drag the file into Discord and write one sentence with it: what were you doing, what was wrong?'
        if ctypes.WinDLL('user32').MessageBoxW(None, f'{say}\n\n' + (ready.words(ready.CODES[code]) + '\n\n' if code in ready.CODES else '') + tell, 'damascus_inf', 0x51041) == 1: send(z) if to else folder(z)
        return
    quiet = bool(os.environ.get('D1_NOBOX'))      # a test: nobody to ask
    for n, how in (('stdin', 'r'), ('stdout', 'w')) if not quiet else (): setattr(sys, n, open('CONIN$' if how == 'r' else 'CONOUT$', how, encoding='utf-8', errors='replace'))
    quiet or os.system('title A report about the game'); code = int(code); z = make(root, user, run, log, kind, code=code); say = {'crash': 'The game crashed. That was not your fault.', 'freeze': 'The game froze and had to be closed.', 'start': 'The game did not start properly.', 'problem': 'You pressed F8 in the game: that moment is saved.'}[kind]
    print(f'\n  {say}\n  ' + (ready.CODES[code] + '\n  ' if code in ready.CODES else '') + f'A small report was made on this PC. It was NOT sent anywhere.\n  {z}\n'); print('\n'.join('  ' + l for l in zipfile.ZipFile(z).read('WHAT IS IN HERE.txt').decode().splitlines()[2:]))
    print('\n  What were you doing, what was wrong? One sentence helps the most. Then press Enter (or only Enter).'); t = '' if quiet else input('  > ')
    if t.strip(): make(root, user, run, log, kind, t, code=code, out=z.parent, name=z.name)
    (Path(user) / 'report.bmp').unlink(missing_ok=True); folder(z); print('\n  Thank you. Its folder opens now: drag the file into Discord.'); time.sleep(0 if quiet else 6)
if __name__ == '__main__':
    if sys.argv[1:2] == ['after'] and len(sys.argv) == 8: window(*sys.argv[2:])
    elif sys.argv[1:2] == ['look'] and len(sys.argv) == 3:
        with zipfile.ZipFile(sys.argv[2]) as z: print(z.read('WHAT IS IN HERE.txt').decode('utf-8', 'replace')); [print(f'  {i.filename}: {i.file_size} bytes') for i in z.infolist()]
    else: sys.exit(__doc__)
