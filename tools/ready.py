# SPDX-License-Identifier: GPL-2.0-or-later
"""Is everything there that the game needs? Asked before every start with somebody at the screen (run.py) and by the kit's setup. Without it the game ended, or ran without a picture, and said nothing.
ready.py          says what is wrong on this PC, or that nothing is
Every answer is (stop?, what is wrong and what to do about it). Nothing is changed or repaired here."""
import ctypes, json, os, shutil, socket, struct, subprocess, sys; from pathlib import Path
R = Path(__file__).resolve().parent.parent; GB = 1 << 30
OURS = ('d1shim.dll', 'kernelx.dll', 'd1ntx.dll', 'etwplus.dll', 'acphal.dll'); THEIRS = ('d3d11_x.dll', 'umd.dll', 'xg_x.dll', 'sc_dll.dll', 'd3dcompiler_46.dll', 'msmmd.dll', 'tiger_release_final.exe'); STAMP = 0x58ee8ba2      # when the exe of build 56578 was made; shim/src/gamelog.rs asks for the same
SERVER = ('d1server.py', 'record.py', 'bap.py', 'near.py', 'host.py', 'match.py', 'objects.py', 'activity.py', 'career.py', 'light.py', 'resets.py', 'strikelist.py', 'chat.py', 'botnames.py', 'numbering.py', 'star.py', 'fireteam.py', 'jobs.py', 'lineup.py', 'schema.py', 'aes.py', 'story.py', 'beyond.py', 'folk.py', 'orders.py', 'factions.py', 'engrams.py', 'fieldtests.py', 'findings.py', 'ranks.py', 'refund.py', 'payout.py', 'uses.py', 'supplies.py', 'stats.py', 'raid.py', 'strike.py', 'mission.py', 'switches.py', 'pve.py', 'hall.py', 'steps.py', 'openworld.py', 'kills.py', 'queststeps.py', 'prey.py', 'shelf.py', 'partysize.py')
SCANNER = 'Most often a virus scanner took it away. In Windows: Windows Security, Virus & threat protection, Protection history; there you see whether it was this file, and can bring it back if you trust where you got the game from.'

# ---- the graphics card, asked the way the game asks (shim/src/vk.rs init). In a program of its own: a broken driver ends that one and not us
NEEDS = {2: 'imageCubeArray', 3: 'independentBlend', 4: 'geometryShader', 11: 'depthClamp', 12: 'depthBiasClamp', 14: 'depthBounds', 22: 'textureCompressionBC', 23: 'occlusionQueryPrecise', 24: 'pipelineStatisticsQuery', 37: 'shaderClipDistance', 40: 'shaderInt64'}      # places in VkPhysicalDeviceFeatures
EXTENSIONS = ('VK_KHR_swapchain', 'VK_EXT_external_memory_host')
def ask_vulkan():
    v = ctypes.WinDLL('vulkan-1.dll'); P, U = ctypes.c_void_p, ctypes.c_uint32; n = U(0); keep = []
    class App(ctypes.Structure): _fields_ = [('t', U), ('next', P), ('name', ctypes.c_char_p), ('v', U), ('engine', ctypes.c_char_p), ('ev', U), ('api', U)]
    class Make(ctypes.Structure): _fields_ = [('t', U), ('next', P), ('flags', U), ('app', P), ('nl', U), ('l', P), ('ne', U), ('e', P)]
    a = App(0, None, None, 0, None, 0, 1 << 22 | 3 << 12); m = Make(1, None, 0, ctypes.addressof(a), 0, None, 0, None); i = P()
    if r := v.vkCreateInstance(ctypes.byref(m), None, ctypes.byref(i)): return dict(error=r, cards=[])
    if r := v.vkEnumeratePhysicalDevices(i, ctypes.byref(n), None): return dict(error=r, cards=[])
    l = (P * n.value)(); v.vkEnumeratePhysicalDevices(i, ctypes.byref(n), l); o = []
    v.vkGetInstanceProcAddr.restype = P; v.vkGetInstanceProcAddr.argtypes = [P, ctypes.c_char_p]
    for d in l[:n.value]:
        d = P(d); p = ctypes.create_string_buffer(4096); v.vkGetPhysicalDeviceProperties(d, p); api, drv, ven, _, kind = struct.unpack_from('<5I', p); name = p.raw[20:276].split(b'\0')[0].decode('utf-8', 'replace')
        f = (U * 55)(); v.vkGetPhysicalDeviceFeatures(d, f); miss = [t for k, t in NEEDS.items() if not f[k]]; z = U(0); v.vkEnumerateDeviceExtensionProperties(d, None, ctypes.byref(z), None); e = ctypes.create_string_buffer(260 * z.value + 1); v.vkEnumerateDeviceExtensionProperties(d, None, ctypes.byref(z), e)
        have = {e.raw[260 * k:260 * k + 256].split(b'\0')[0].decode('latin-1') for k in range(z.value)}; miss += [x for x in EXTENSIONS if x not in have]
        if api >= 1 << 22 | 3 << 12 and (g := v.vkGetInstanceProcAddr(i, b'vkGetPhysicalDeviceFeatures2')):      # what came with Vulkan 1.2 and 1.3: a chain of three structures
            f13 = ctypes.create_string_buffer(16 + 15 * 4 + 4); f12 = ctypes.create_string_buffer(16 + 47 * 4 + 4); f2 = ctypes.create_string_buffer(16 + 55 * 4 + 4); struct.pack_into('<IIQ', f13, 0, 53, 0, 0); struct.pack_into('<IIQ', f12, 0, 51, 0, ctypes.addressof(f13)); struct.pack_into('<IIQ', f2, 0, 1000059000, 0, ctypes.addressof(f12))
            ctypes.WINFUNCTYPE(None, P, P)(g)(d, ctypes.addressof(f2)); miss += [t for b, k, t in ((f12, 38, 'bufferDeviceAddress'), (f13, 12, 'dynamicRendering')) if not struct.unpack_from('<I', b, 16 + 4 * k)[0]]
        o.append(dict(name=name, vulkan=f'{api >> 22 & 127}.{api >> 12 & 1023}.{api & 4095}', driver=driver(ven, drv), own=kind == 2, inside=kind == 1, missing=miss))
    v.vkDestroyInstance(i, None); return dict(error=0, cards=o)
def driver(ven, n):
    if ven == 0x10de: return f'{n >> 22}.{n >> 14 & 255:02}'                                      # NVIDIA counts in its own way, Intel on Windows too
    return f'{n >> 14}.{n & 16383}' if ven == 0x8086 else f'{n >> 22}.{n >> 12 & 1023}.{n & 4095}'
_CARDS = []
def cards():
    """{error, cards} or None when nothing sensible came back. Asked once."""
    if not _CARDS:
        try: q = subprocess.run([sys.executable, '-I', str(Path(__file__).resolve()), 'cards'], capture_output=True, text=True, encoding='utf-8', timeout=25, creationflags=0x0800_0000); _CARDS.append(json.loads(q.stdout))
        except (OSError, ValueError, subprocess.SubprocessError): _CARDS.append(None)
    return _CARDS[0]
def picked(l, want=''):
    """The card the game will take: D1_GPU's, else one of its own before one inside the processor; of equals the last."""
    return max(enumerate(l), key=lambda x: (bool(want) and want.lower() in x[1]['name'].lower(), x[1]['own'], x[0]))[1] if l else None
def graphics(c, want=''):
    if c is None: return []                                                                       # not known: the game itself will tell (report.rs no_picture)
    NEW = 'Get the newest driver for your graphics card from NVIDIA, AMD or Intel (not from Windows Update), install it and restart the PC.'
    if c['error'] == 'no dll': return [(True, 'This PC has no Vulkan, which the game needs for its picture. It comes with the driver of the graphics card. ' + NEW)]
    if c['error'] in (-9, 'no driver') or not c['cards']: return [(True, 'No graphics card with a Vulkan driver was found. ' + NEW)]
    if c['error']: return [(True, f'The graphics driver does not start (Vulkan answers {c["error"]}). ' + NEW)]
    p = picked(c['cards'], want)
    if tuple(map(int, p['vulkan'].split('.')))[:2] < (1, 3): return [(True, f'The driver of your {p["name"]} is too old: it has Vulkan {p["vulkan"]}, the game needs 1.3. {NEW} If it is the newest already, the card itself is too old for this version.')]
    if p['missing']: return [(True, f'Your {p["name"]} with driver {p["driver"]} lacks something the game needs: {", ".join(p["missing"])}. {NEW} If that does not help, tell us these words: other cards may lack it too.')]
    return []

# ---- files
def stamp(f):
    with open(f, 'rb') as h: b = h.read(4096)
    if b[:2] != b'MZ': return 0
    a = struct.unpack_from('<I', b, 0x3c)[0]; return struct.unpack_from('<I', b, a + 8)[0] if a < 4000 else 0
def programs(root, run):
    """What we brought and what setup made: is it still all there?"""
    miss = [f'{run.name}/{n}' for n in OURS + THEIRS if not (run / n).is_file() or not (run / n).stat().st_size]; miss += [f'server/{n}' for n in SERVER if not (root / 'server' / n).is_file()]; miss += [f'tools/{n}' for n in ('report.py', 'shapes.py', 'together.py') if not (root / 'tools' / n).is_file()]
    return [(True, f'{"A file is" if len(miss) == 1 else f"{len(miss)} files are"} gone: {", ".join(miss[:4])}{" ..." if len(miss) > 4 else ""}. {SCANNER} Then start the setup again.')] if miss else []
def game(root, run):
    m = root / 'game' / 'mount'; e = m / 'tiger_release_final.exe'; k = m / 'packages'; w = next((f for f in (root / 'expected.json', root / 'start' / 'expected.json') if f.is_file()), None)
    if not e.is_file() or not k.is_dir(): return [(True, f'The files of the game are not where they were: {os.path.realpath(m)}. Is it on a drive that is not plugged in, or was the folder moved? Put it back, or run the setup again and show it the new place.')]
    try:
        if stamp(e) != STAMP or (run / e.name).is_file() and stamp(run / e.name) != STAMP: return [(True, 'These are the files of another version of the game. Only Xbox One, build 56578, works.')]
        have = {x.name: x.stat().st_size for x in os.scandir(k)}; want = json.loads(w.read_text(encoding='utf-8'))['packages'] if w else {}
    except (OSError, ValueError, struct.error) as x: return [(True, f'The files of the game cannot be read ({type(x).__name__}). Is the drive all right, and may you read that folder?')]
    bad = [n for n, z in want.items() if have.get(n) != z]
    return [(True, f'{len(bad)} of the {len(want)} files in "packages" are missing or not whole, for example {bad[0]}. Copy or unpack the game again; it has to be Xbox One, build 56578.')] if bad else []

# ---- the PC
def memory():
    """(all of it, free, still to be had with the swap file), in bytes."""
    b = ctypes.create_string_buffer(64); struct.pack_into('<I', b, 0, 64); ctypes.WinDLL('kernel32').GlobalMemoryStatusEx(b); q = struct.unpack_from('<IIQQQQ', b); return q[2], q[3], q[5]
def room(mem, disk):
    """The numbers are careful guesses: how much the game takes at most has not been measured on many PCs. NOW in the log says it from now on."""
    all_, free, more = mem; o = []; g = lambda x: f'{x / GB:.1f} GB'
    if more < 2 * GB: o.append((True, f'Too little memory: {g(more)} are left, swap file and all. Close other programs (browsers take most), or let Windows manage the size of its swap file.'))
    elif free < 3 * GB: o.append((False, f'Little memory is free: {g(free)} of {g(all_)}. The game may be jerky or stop. Close other programs first (browsers take most).'))
    if disk < 1 * GB: o.append((True, f'The drive with this folder is full: {g(disk)} are free. The game writes a log and keeps what it has worked out; make at least 5 GB free.'))
    elif disk < 5 * GB: o.append((False, f'The drive with this folder is nearly full: {g(disk)} are free.'))
    return o
def beyond(root, user):
    """Unless every switch of server/switches.py is off: is there what the missions need? Without it the Crucible works, so this never stops the start."""
    (d := str(Path(__file__).resolve().parents[1] / 'server')) in sys.path or sys.path.append(d); import switches
    if not {'D1_STORY', 'D1_PVE', 'D1_AREAS', 'D1_ESTATE', 'D1_SOCIAL'} & {*switches.wanted()} or not (root / 'tools' / 'worldbook.py').is_file(): return []
    try:
        sys.path.insert(0, str(root / 'tools')); import worldbook as b; b.U, b.STATE = user, user / 'worldbook.json'; gone, x = b.missing(), [s[1] for s in b.steps() if s[0] not in b.skipped() and not all(p.is_file() for p in s[2])]
    except (OSError, ValueError, KeyError, StopIteration) as e: gone, x = [type(e).__name__], []
    return [(False, 'Missions, strikes and patrols are not ready on this PC' + (f'; missing: {", ".join(x)}' if x else '') + (f'; gone from the download: {", ".join(gone[:3])}' if gone else '') + '. The Crucible works all the same. Starting again makes what is missing; the reason is in app\\logs\\start.txt.')] if gone or x else []
PORTS = [('tcp', 3075), ('tcp', 8090), ('udp', 1200), ('udp', 3074), ('udp', 3075)]
def ports(ip, live=0):
    """The game's own servers answer at these, on this PC only."""
    for kind, ip, n in [(k, ip, n) for k, n in PORTS] + ([('tcp', '127.0.0.1', live)] if live else []):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM if kind == 'tcp' else socket.SOCK_DGRAM) as s:
            try: s.bind((ip, n))      # as the servers do it: somebody who only listens at every address is not in their way
            except OSError as e:
                if e.errno == 10013 or getattr(e, 'winerror', 0) == 10013: return [(True, f'Windows does not give out port {n} ({kind}), which the game needs on this PC. Another program has it, or Windows set it aside for Hyper-V, WSL or Docker. Restarting the PC often helps; if not, close those programs and try again.')]
                return [(True, f'Another program uses port {n} ({kind}), which the game needs on this PC. Is the game, or its window, still open from before? Look in the Task Manager for tiger_release_final and python. If it is something else, close that program.')]
    return []
CODES = {0xD1D10002: 'The game met something it cannot go on with and ended itself. Start it again; what you have earned is kept.',      # shim/src/halt.rs
         0xD1D10003: 'A file of the game (d1shim.dll) was put together wrong, so the game does not start with it. That is our fault, not your PC\'s. Get the newest version and run the setup again.',      # shim/src/gcn.rs
         0xD1D10004: 'The graphics card stopped answering, and the game could not get it going again, so it ended itself. What you have earned is kept. Start it again. If this comes back: get the newest driver from NVIDIA, AMD or Intel, and take back any overclocking; a card that gets too hot does this too.',      # shim/src/report.rs
         0xC0000135: 'Windows did not find a file (DLL) the game needs. Run the setup again; if it finds nothing, install Microsoft\'s Visual C++ Redistributable, x64, of 2012 and of 2015-2022.', 0xC000007B: 'One of the files beside the game is broken or for another kind of Windows. Run the setup again.', 0xC0000139: 'One of the files beside the game is of another build. Run the setup again.', 0xC0000022: 'Windows does not let the game start: access denied. ' + SCANNER,
         0xC0000142: 'A file (DLL) of the game could not start. Restart the PC and try again.', 0xC0000017: 'There was not enough memory.', 0xC000012D: 'There was not enough memory, swap file and all. Close other programs.', 0xC0000428: 'Windows does not let the game start, because it is not signed (Smart App Control or a rule of whoever looks after this PC).'}
def not_started(e):
    """Windows would not even start the program."""
    n = getattr(e, 'winerror', 0)
    if n in (225, 226): return 'A virus scanner does not let the game start. ' + SCANNER
    if n == 2: return 'The program of the game is gone (tiger_release_final.exe). ' + SCANNER + ' Then start the setup again.'
    if n == 5: return 'Windows does not let the game start: access denied. ' + SCANNER
    if n in (4551, 1260, 577): return CODES[0xC0000428]
    return f'Windows could not start the game (error {n}).'
def wrong(root, run, ip='127.0.0.1', live=0):
    """All of it, the worst first."""
    return sorted(programs(root, run) or game(root, run) + graphics(cards(), os.environ.get('D1_GPU') or '') + room(memory(), shutil.disk_usage(root).free) + ports(ip, live) + beyond(root, Path(os.environ.get('D1_USER') or root / os.environ.get('D1_USERDIR', 'user'))), key=lambda x: not x[0])
def words(t):
    """One who has only damascus_inf.exe knows no setup."""
    return t.replace('start the setup again', 'start damascus_inf.exe again').replace('Run the setup again', 'Start damascus_inf.exe again').replace('run the setup again and show it the new place', 'put the two folders beside damascus_inf.exe') if os.environ.get('D1_PARTY') else t
def tell(text, ask=False):
    """Written, and in a window of its own: what stands in a black window is closed or never seen. True: go on. D1_NOBOX=1: written only."""
    text = words(text); print('*** ' + text, flush=True)
    if os.environ.get('D1_NOBOX'): return ask
    return ctypes.WinDLL('user32').MessageBoxW(None, text + ('\n\nStart anyway?' if ask else ''), 'damascus_inf', (0x31 if ask else 0x10) | 0x51000) == 1 and ask
def before(root, run, ip, live=0):
    """False: do not start."""
    l = wrong(root, run, ip, live); stop = [t for s, t in l if s]
    if stop: tell('The game cannot start.\n\n' + '\n\n'.join(stop)); return False
    return not l or tell('\n\n'.join(t for _, t in l), True)
if __name__ == '__main__':
    if sys.argv[1:] == ['cards']:
        try: r = ask_vulkan()
        except OSError: r = dict(error='no dll', cards=[])
        sys.stdout.reconfigure(encoding='utf-8'); print(json.dumps(r)); sys.exit()
    l = wrong(R, R / os.environ.get('D1_RUN', 'run')); [print('STOP ' if s else 'NOTE ', t) for s, t in l]; print('nothing is wrong here' if not l else ''); sys.exit(any(s for s, _ in l))
