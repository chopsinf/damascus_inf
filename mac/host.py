# SPDX-License-Identifier: GPL-2.0-or-later
"""The always-on host without a game, a "star": our server, the party line and the letter box for logs. Bots: its own on a Mac that is set up for them (mac/crew_mac.py), else one of the members brings them (D1_NO_GAME: tools/bridge.py choose()). python3 mac/host.py [FOLDER=mac/user] [NUMBER=31]
It writes FOLDER/invitation.txt (only you can read it) as soon as friends can come, FOLDER/host.log, and FOLDER/state.json: how it goes, for mac/keep.py and mac/star.py; names are in it, no address and no key. Ctrl+C ends it.
Usually mac/keep.py starts it (D1_KEPT: ends when its input ends). mac/MAKE YOUR OWN STAR.md says how to set one up."""
import json, os, shutil, sys, time, signal, subprocess, threading
M = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(M); SITE = os.path.join(M, 'site')
NT = os.name == 'nt' and not os.environ.get('D1_MAC_TEST')
if not NT and SITE not in os.environ.get('PYTHONPATH', '').split(os.pathsep):      # once more, with mac/site: this Python and every one it starts
    os.environ['PYTHONPATH'] = SITE; p = subprocess.Popen([sys.executable, '-u', *sys.argv]); signal.signal(signal.SIGTERM, lambda *a: p.terminate())
    while True:
        try: sys.exit(p.wait())
        except KeyboardInterrupt: pass
USER = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(M, 'user')); ME = int(sys.argv[2]) if len(sys.argv) > 2 else 31; os.makedirs(USER, mode=0o700, exist_ok=True)
if os.name != 'nt': import resource; h = resource.getrlimit(resource.RLIMIT_NOFILE)[1]; resource.setrlimit(resource.RLIMIT_NOFILE, (4096 if h == resource.RLIM_INFINITY else min(4096, h), h))      # macOS starts it with 256 open files; a full star needs more
# D1_CRUCIBLE_ONLY: every activity runs on the PC of whoever starts it (server/activity.py start_host, find_host), never here, so a star needs none of what lies outside the Crucible (server/switches.py) and none of its tables
os.environ.update(D1_PARTY='1', D1_ME=str(ME), D1_USER=USER, D1_NO_GAME='1'); [os.environ.setdefault(k, '1') for k in ('D1_FIRETEAM', 'D1_NATIVE_FRIENDS', 'D1_CRUCIBLE_ONLY')]; os.environ.setdefault('D1_LOGBOX', os.path.join(USER, 'logs')); os.environ.setdefault('D1_PLAYIN', os.path.join(ROOT, 'logs', 'play', 'in')); sys.path[:0] = [os.path.join(ROOT, 'tools')]
import party, aes, crew_mac      # party first: it knows the way to server/
n = party.get(os.path.join(USER, 'bots.txt')).strip(); n.isascii() and n.isdigit() and len(n) < 4 and os.environ.setdefault('D1_CARRIED', n)      # how many bots this star deals out altogether; no file or nonsense: server/numbering.py CARRIED
lock = threading.Lock(); PEOPLE_TAGS = ('you', 'bot'); MOST = 20 << 20
def short(f, most=MOST):
    """A log may not fill the disk, whatever somebody makes us write: what there is becomes FILE.old and it begins anew. Emptied, not moved, as somebody else has it open."""
    try:
        if os.path.getsize(f) > most: shutil.copyfile(f, f + '.old'); os.truncate(f, 0)
    except OSError: pass
LOG = open(os.path.join(USER, 'host.log'), 'a', encoding='utf-8', buffering=1)
def log(*a):
    with lock: print(time.strftime('%d %b %H:%M:%S'), *a, file=LOG)
def private(f, t):
    with os.fdopen(os.open(f + '.new', os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w', encoding='utf-8') as o: o.write(t)
    party.put(f, t) if NT else os.replace(f + '.new', f)
def busy(l):
    """Is anybody searching or in a match? l: the lines of party.txt. The long line `person` says what somebody does (the short one, person N, is an old one about something else); of somebody without one nothing is known, and then they count as playing."""
    state = {x[1]: x[3] for x in l if x[0] == 'person' and len(x) > 3}; on = {x[1] for x in l if x[0] == 'player' and len(x) > 4 and x[4] not in PEOPLE_TAGS}
    return any(s.startswith(('match', 'searching')) for s in state.values()) or bool(on - set(state))
class Tunnel:
    """The tunnel's own program runs by itself, beside us; here is only its address (FOLDER/playit/address.txt) and whether it answers. party.py's own one starts playitd.exe."""
    def __init__(s, user, log): s.log, s.up, s.answers, s.ip, s.next = log, False, False, '', 0; w = party.get(os.path.join(user, 'playit', 'address.txt')).split(); s.at = w[0] if w and ':' in w[0] else ''
    def start(s):
        if s.at and not s.up: s.up = True; threading.Thread(target=s.ask, daemon=True).start()
    def find(s, h):
        """Where the name is, as numbers; kept for ten minutes, and for longer when nobody can say. Asked apart from the call itself, which has five seconds: on a Mac whose name service was busy it took up to five alone, and a tunnel that worked "did not answer" 125 times in a day (31 Dec 2026)."""
        if time.time() >= s.next:
            import socket; t = time.time()
            try: l = sorted({(f != socket.AF_INET, a[0]) for f, _, _, _, a in socket.getaddrinfo(h, None, type=socket.SOCK_DGRAM)}); s.ip = l[0][1]; s.next = time.time() + 600
            except OSError: s.next = time.time() + 30
            (n := time.time() - t) > 1 and s.log(f'the name service of this computer took {n:.1f} s for one name')
        return s.ip or h
    def ask(s):
        while s.up:
            h, _, p = s.at.rpartition(':'); h = s.find(h)
            try: party.bridge.pipe_to(h, int(p), 5).close(); ok = True
            except OSError: ok = False
            if ok != s.answers: s.log('the tunnel ' + ('answers' if ok else 'does not answer'))
            s.answers = ok; s.next = s.next if ok else min(s.next, time.time() + 30); time.sleep(60 if ok else 5)      # it may have moved
    def stop(s): s.up = s.answers = False
def answers():
    """Does our server really take calls? That its process is there says little."""
    import socket
    try: socket.create_connection((f'127.0.{os.environ.get("D1_NET", "0")}.{ME}', 8090), 1).close(); return True
    except OSError: return False
def addresses():
    """The addresses a Mac does not have by itself (mac/loopback.sh). -> what is missing"""
    import socket; o = []; net = os.environ.get('D1_NET', '0')
    for a in (f'127.0.{net}.{ME}', f'127.0.{net}.7', f'127.1.{net}.7'):
        with socket.socket() as x:
            try: x.bind((a, 0))
            except OSError: o.append(a)
    return o
def main():
    if (l := addresses()): log('these addresses are missing:', *l); sys.exit(f'This computer does not have the addresses {", ".join(l)} yet. Run once: sudo sh mac/loopback.sh')
    log('---- start, number', ME, 'ciphers:', getattr(aes, 'WITH', 'Windows'), 'Python', sys.version.split()[0]); party.identity(USER); end = threading.Event(); child = [None]; own = party.Tunnel; party.Tunnel = lambda u, l: t if NT and (t := own(u, l)).at else Tunnel(u, l)      # on Windows a playitd.exe that lies beside address.txt is started by us, as for everybody who hosts
    if NT: import together; together.together()      # everything we start ends with us, however we end
    if os.environ.get('D1_KEPT'): threading.Thread(target=lambda: (sys.stdin.read(), end.set()), daemon=True).start()
    for x in (signal.SIGTERM, signal.SIGINT): signal.signal(x, lambda *a: end.set())
    def server():
        while not end.is_set():
            f = os.path.join(USER, 'server.log')
            short(f); child[0] = subprocess.Popen([sys.executable, os.path.join(M, 'server.py'), f], stdin=subprocess.DEVNULL, **(dict(creationflags=0x08000000) if NT else {})); child[0].wait()      # not our own input: a Windows program that is given the pipe we are reading from stands still
            if not end.wait(2): log('the server had ended: started again')
    threading.Thread(target=server, daemon=True).start(); n = party.get(os.path.join(USER, 'crew.txt')).split(); crew = None if NT or not n or not n[0].isdigit() or not int(n[0]) else crew_mac.for_host(USER, ME, log); os.environ.update({'D1_OWN_BOTS': '1'} if crew else {}); p = party.Party(USER, ME, lambda *a: log(*a), crew); p.start(); p.do('host'); told = None; f = os.path.join(USER, 'invitation.txt'); was = None, 0; since = time.time()
    try:
        with open(os.path.join(ROOT, 'version.txt'), encoding='utf-8') as h: now_is = h.read().strip()
    except OSError: now_is = ''
    while not end.wait(2):
        l = [x.split('\t') for x in party.get(p.file('party.txt')).splitlines() if '\t' in x]; d = {x[0]: x[1] for x in l if x[0] not in ('player', 'person', 'invited')}; i = d.get('invite', ''); [short(os.path.join(USER, x)) for x in ('host.log', 'server.log')]
        x = dict(token=os.environ.get('D1_KEPT', ''), pid=os.getpid(), version=now_is, since=since, state=d.get('state', ''), busy=busy(l), tunnel=dict(there=bool(p.tunnel.at), answers=bool(p.tunnel.answers)), server=answers(), people=[x[1:] for x in l if x[0] == 'person' and len(x) > 3 and x[-1] != 'you'] or [[x[1], x[2], 'here', '-', x[3], x[4]] for x in l if x[0] == 'player' and len(x) > 4 and x[4] not in PEOPLE_TAGS], bots=next((x[1:] for x in l if x[0] == 'bots'), []), short=d.get('short', '-'), own=bool(crew))
        if x != was[0] or time.time() - was[1] > 5: was = x, time.time(); private(os.path.join(USER, 'state.json'), json.dumps(dict(x, at=time.time())))
        if i and i != told:
            told = i; private(f, i + '\n'); log('a new invitation lies in invitation.txt')
        if p.child is not None and p.child.poll() is not None and d.get('state') not in ('hosting',): p.do('host'); end.wait(10)
    p.stop(); crew and crew.stop(); child[0] and child[0].poll() is None and child[0].terminate()
    try: os.remove(os.path.join(USER, 'state.json'))
    except OSError: pass
    log('end')
if __name__ == '__main__': main()
