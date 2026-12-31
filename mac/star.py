# SPDX-License-Identifier: GPL-2.0-or-later
"""Your star, in plain words:
    star new NAME        a key for one person; it is copied, send it to them and to nobody else
    star list            who has a key, their tier and what they are called here, when they were last here, and who is here now
    star remove NAME     take a key back; nobody else notices
    star tier NAME owner | own | fixed      fixed, as everybody is at first: Guardian and four digits, no clan. own: they choose name and clan themselves. owner: the same, even when names are switched off
    star call NAME NEWNAME | off       another name for somebody who is fixed
    star names off | on                off: nobody but the owners has a name of their own
    star direct NAME on | off          a shorter line for somebody you trust: they see this home's address then
    star status          is it running, can friends get in, bots, how busy the computer is, which version
    star name NAME       what your star is called (15 letters)
    star tunnel ADDRESS  the address of your playit tunnel, so that friends from outside get in (NAME:PORT, or off)
    star bots N          how many bots this computer brings (0: a member's PC may bring them)
    star on | off        run now and at every start of the computer | stop, and stay off
    star restart         once more from the beginning
    star update [on | off | back]      look for a newer version now | by itself | never | the version before
    star update MINUTES  tell everybody in the game's chat, and update after that many minutes even if somebody plays
    star setup [FOLDER]  out of the download: make the star's own folder (only once)
"star" is the file star.cmd (Windows) or star (Mac, ./star) in the star's folder. mac/MAKE YOUR OWN STAR.md has the whole way.
Who has a key: tools/starkeys.py (make, list, revoke). A key is shown once, here; it is written to no log."""
import datetime, json, os, re, shutil, subprocess, sys, time
from pathlib import Path
M = Path(__file__).resolve().parent; ROOT = M.parent; sys.path[:0] = [str(M), str(ROOT if ROOT.name == 'tools' else ROOT / 'tools')]; import keep
NT = keep.NT; USER = Path(os.environ.get('D1_STAR_USER') or M / 'user').resolve(); f = lambda n: USER / n; WORD = 'star' if NT else './star'
class Oops(Exception): """Said to the person as it is."""
def guard(d):
    """The folder with the keys is the owner's alone."""
    d.mkdir(mode=0o700, parents=True, exist_ok=True); mark = d / '.private'
    if os.name != 'nt': os.chmod(d, 0o700)
    elif not mark.exists() and os.environ.get('USERNAME'):
        r = subprocess.run(['icacls', str(d), '/inheritance:r', '/grant:r', f'{os.environ.get("USERDOMAIN", ".")}\\{os.environ["USERNAME"]}:(OI)(CI)F'], capture_output=True); r.returncode or mark.touch()
def keys():
    guard(USER); os.environ['D1_USER'] = str(USER)
    if not NT and 'aes_anywhere' not in sys.modules: import runpy; runpy.run_path(str(M / 'site' / 'sitecustomize.py'))      # the ciphers for a computer without bcrypt.dll: mac/host.py had them, this program did not, and no key could be made on a Mac (28 Dec 2026)
    try: import starkeys
    except ImportError: raise Oops('This version cannot make keys yet. Look for a newer one: star update')
    os.umask(0o077); return starkeys
def part(k, *names):
    for n in names:
        if (v := k.get(n) if isinstance(k, dict) else getattr(k, n, None)) not in (None, ''): return v
    return ''
def ago(t):
    """1766900000 -> '3 hours ago'"""
    try: s = time.time() - float(t)
    except (TypeError, ValueError): return 'never here yet'
    if not float(t): return 'never here yet'
    for one, n in ((86400, 'day'), (3600, 'hour'), (60, 'minute')):
        if s >= one: k = int(s // one); return f'{k} {n}{"s" * (k != 1)} ago'
    return 'just now'
def tell(t): print(t, flush=True)
def state(): d = keep.load(f('state.json')); return d if time.time() - d.get('at', 0) < 20 else {}
def keeper(): d = keep.load(f('keep.json')); return d if time.time() - d.get('at', 0) < 90 else {}      # at a change of version it may say nothing for a minute
def order(word): keep.put(f('keep.do'), word)
def party(line):
    """For the running host. It takes the file away; one that still lies there is waited for."""
    end = time.time() + 5
    while f('party.do').exists() and time.time() < end: time.sleep(.1)
    keep.put(f('party.do'), line + '\n')
def until(q, s):
    end = time.time() + s
    while time.time() < end:
        if q(): return True
        time.sleep(.3)
    return False
def copied(t):
    try: return subprocess.run(['clip.exe' if os.name == 'nt' else '/usr/bin/pbcopy'], input=t.encode('ascii'), timeout=5, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0      # by its input: every program can read a command line
    except (OSError, subprocess.SubprocessError): return False
def plain(t, most=40): return ' '.join(''.join(c if c.isprintable() else ' ' for c in str(t)).split())[:most]

# ---- people
def new(name):
    name = plain(name, 24)
    if not name: raise Oops(f'For whom? {WORD} new NAME')
    K = keys()
    if any(plain(part(k, 'name')).lower() == name.lower() for k in K.list()): raise Oops(f'{name} has a key already. Lost it? {WORD} remove {name}, then {WORD} new {name}. Somebody else? Use another name.')
    k = K.make(name); c = copied(k); tell(f'The key for {name}{", copied" if c else ""}:\n\n{k}\n\nSend it to {name} and to nobody else: whoever has it comes in as {name}.\nIn the game: Connect with a star, paste it, done. It stays good until you take it back ({WORD} remove {name}).')
    if not state(): tell(f'Your star is not running at the moment: {WORD} on')
    elif not state().get('tunnel', {}).get('there'): tell(f'So far this star is found only in your home network. For friends elsewhere first: {WORD} tunnel ADDRESS')
def remove(name):
    K = keys(); l = [k for k in K.list() if plain(part(k, 'name')).lower() == plain(name).lower() or str(part(k, 'id')) == name]
    if not l: raise Oops(f'Nobody called {plain(name)!r} has a key. {WORD} list shows who does.')
    if len(l) > 1: raise Oops('More than one has that name. Take the number: ' + ', '.join(str(part(k, 'id')) for k in l))
    if K.revoke(part(l[0], 'id')) is False: raise Oops('That did not work: the key is still good.')
    party('new') if state() else f('evening.txt').unlink(missing_ok=True); tell(f'{plain(part(l[0], "name"))} has no key any more. The invitation of today was changed too, so that it does not let them in either.')
def one(K, name):
    l = [k for k in K.list() if plain(part(k, 'name')).lower() == plain(name).lower() or str(part(k, 'id')) == name]
    if len(l) != 1: raise Oops(f'Nobody called {plain(name)!r} has a key. {WORD} list shows who does.' if not l else 'More than one has that name. Take the number: ' + ', '.join(str(part(k, 'id')) for k in l))
    return l[0]
def tier(name, t):
    if t not in ('owner', 'own', 'fixed') or not name: raise Oops(f'{WORD} tier NAME owner, own or fixed')
    K = keys(); k = one(K, name); w = plain(part(k, 'name'))
    if w == 'Owner' and t != 'owner': raise Oops('The key called Owner is you: always an owner.')
    if not K.tier(part(k, 'id'), t): raise Oops('That did not work.')
    k = one(K, str(part(k, 'id'))); tell(f'{w} has a name and a clan of their own now.' + ('' if k['own'] else f' But names are switched off for everybody at the moment: {WORD} names on') if t != 'fixed' else f'{w} is called {k["shown"]} here now, without a clan. {WORD} call {w} NEWNAME gives them another name.')
def call(a):
    """NAME NEWNAME: either may have several words, so the key's name is the longest beginning that is one."""
    K = keys(); l = {x.lower() for k in K.list() for x in (plain(part(k, 'name')), str(part(k, 'id')))}; n = next((n for n in range(len(a) - 1, 0, -1) if ' '.join(a[:n]).lower() in l), 1); new_ = plain(' '.join(a[n:]), 99)
    if not new_: raise Oops(f'{WORD} call NAME NEWNAME, or off')
    k = one(K, ' '.join(a[:n])); w = plain(part(k, 'name'))
    if new_.lower() != 'off' and (len(new_) > 15 or K.tidy(new_) != new_): raise Oops('A name has 15 letters at most.')
    if not K.call(part(k, 'id'), '' if new_.lower() == 'off' else new_): raise Oops('That did not work.')
    k = one(K, str(part(k, 'id'))); tell(f'{w} is called {k["called"]} here now.' if not k['own'] else f'Kept: {k["called"]}. But {w} has a name of their own, which counts. {WORD} tier {w} fixed changes that.')
def names(t):
    if t not in ('on', 'off'): raise Oops(f'{WORD} names on, or off')
    K = keys(); K.names(t == 'on'); tell('Whoever has the tier "own" has their own name and clan again.' if t == 'on' else f'Nobody but the owners has a name or a clan of their own now. The tiers are kept: {WORD} names on')
def direct(name, on):
    if on not in ('on', 'off') or not name: raise Oops(f'{WORD} direct NAME on, or off')
    K = keys(); l = [one(K, name)]
    if not K.allow(part(l[0], 'id'), on == 'on'): raise Oops('That did not work.')
    tell(f'{plain(part(l[0], "name"))}: ' + ('a direct line, less lag. Their PC sees the internet address of this home; do this only for people you trust.' if on == 'on' else 'through the tunnel from the next time they connect. An address they have seen already they still know.'))
def who(p):
    """One line of state.json's people: number, name, what they do, .., milliseconds, .."""
    p = [str(x) for x in p] + [''] * 6; return f'  {plain(p[1]):<18} {plain(p[2]):<24} {p[4] + " ms" if p[4].isdigit() else ""}'.rstrip()
def list_():
    l = list(keys().list()); tell(f'{len(l)} {"has a key" if len(l) == 1 else "have a key"}:' if l else f'Nobody has a key yet. {WORD} new NAME makes one.'); w = max([len(plain(part(k, 'name'))) for k in l] + [8])
    s = state(); p = [x for x in s.get('people', ()) if str(x[2:3] and x[2]) != 'offline']; there = {str(x[0]) for x in p}
    v = max([len(plain(k.get('shown') or '')) for k in l] + [8])
    for k in l: tell(f'  {plain(part(k, "name")):<{w}}  {k.get("tier", "fixed"):<5}  {plain(k.get("shown") or "-"):<{v}}  {"here now" if part(k, "number") and str(part(k, "number")) in there else "last here: " + ago(part(k, "seen", "last"))}{"  (direct line)" if part(k, "direct") else ""}')
    l and not keys().names() and tell(f'Names are switched off: only owners have one of their own ({WORD} names on).')
    tell('' if s else '\nThe star is not running.'); s and tell('Here now, by their names in the game:' if p else 'Nobody is here at the moment.'); [tell(who(x)) for x in p]

# ---- the star itself
def load():
    """(how busy the processors are, 0 to 100 or None; GB of memory still free or None)"""
    if NT:
        import ctypes; K = ctypes.WinDLL('kernel32'); q = lambda: (t := [ctypes.c_uint64() for _ in range(3)], K.GetSystemTimes(*map(ctypes.byref, t)))[0]; a = q(); time.sleep(1); b = q(); idle, kernel, user = (y.value - x.value for x, y in zip(a, b)); m = (ctypes.c_uint64 * 8)(); m[0] = 64; K.GlobalMemoryStatusEx(m); return round(100 * (1 - idle / max(1, kernel + user))), m[2] / 2**30
    try: busy = round(100 * os.getloadavg()[0] / (os.cpu_count() or 1))
    except (OSError, AttributeError): busy = None
    try: import crew_mac; return busy, crew_mac.memory() or None
    except Exception: return busy, None
def size(d): return sum(p.stat().st_size for p in d.rglob('*') if p.is_file()) if d.is_dir() else 0
def status():
    s, k = state(), keeper(); name = keep.load(f('player.json')).get('name') or 'no name yet'; t = s.get('tunnel', {}); up = s.get('state') == 'hosting' and bool(s.get('server')); o = [('Star', f'{plain(name)}')]
    if up: o.append(('Running', 'yes, since ' + time.strftime('%d %b %H:%M', time.localtime(s.get('since', 0)))))
    elif k or s: o.append(('Running', 'it is just starting' if s else 'NO, it does not come up: ' + (plain(keep.read(f('host.say')).splitlines()[-1:] and keep.read(f('host.say')).splitlines()[-1], 200) or 'mac/user/host.log says more')))
    else: o.append(('Running', f'NO. {WORD} on'))
    o.append(('Friends', 'can come from anywhere' if up and t.get('answers') else f'only from your home network: the tunnel does not answer. Is playit running?' if up and t.get('there') else f'only from your home network. {WORD} tunnel ADDRESS opens it to the others' if up else 'cannot come in'))
    if up: p = [x for x in s.get('people', ()) if str(x[2:3] and x[2]) != 'offline']; o.append(('Here now', f'{len(p)}' + (', and somebody is playing' if s.get('busy') and p else '')))
    want = keep.read(f('crew.txt'), '0 3').split(); b = [int(x) for x in s.get('bots', ()) if str(x).isdigit()]
    o.append(('Bots', f'{b[1]} of {b[0]} are there' + ('' if s.get('short', '-') == '-' else f'. {plain(s["short"], 200)}') if up and s.get('own') and len(b) > 1 else 'this computer brings none; one of the members may' if want[0] == '0' else f'{want[0]} wanted, but this computer is not set up for them' + (' (only a Mac can so far)' if NT else ' (mac/crew_mac.py)') if up else f'{want[0]} when it runs'))
    c, m = load(); o.append(('Computer', ', '.join(x for x in (f'{c} % busy' if c is not None else '', f'{m:.1f} GB of memory free' if m else '', f'{shutil.disk_usage(ROOT).free / 1e9:.0f} GB of disk free', f'logs of friends: {size(f("logs")) / 1e6:.0f} MB') if x)))
    v = keep.version() or 'put here by hand'; no = keep.read(f('update.txt')).lower() == 'no'; o.append(('Version', v + (f'. New ones: switched off ({WORD} update on)' if no else '. New ones come by themselves' if keep.version() else f'. It gets no new ones by itself until you say once: {WORD} update'))); (x := k.get('said') or keep.read(f('update.say'))) and o.append(('Last news', plain(x, 200)))
    for a, b in o: tell(f'  {a:<10} {b}')
def name_(t):
    t = plain(t, 60)[:15].strip()
    if not t: raise Oops(f'{WORD} name NAME, 15 letters at most')
    guard(USER); d = keep.load(f('player.json')); d['name'] = t; keep.put(f('player.json'), json.dumps(d)); tell(f'Your star is called {t}.')      # the bridge reads it for everybody who comes in (tools/bridge.py own_name)
def restart():
    if not keeper(): raise Oops(f'It is not running. {WORD} on')
    order('restart'); tell('It starts once more. Everybody who was here comes back by themselves in a few seconds.')
def tunnel(a):
    d = f('playit')
    if a.lower() == 'off': (d / 'address.txt').unlink(missing_ok=True); tell('Without a tunnel: friends at home only.')
    elif not re.fullmatch(r'(?=.*[A-Za-z])[\w-]+(\.[\w-]+)+:\d{1,5}', a) or not 0 < int(a.rpartition(':')[2]) < 65536: raise Oops('That is no address of a tunnel. On playit.gg it stands beside your tunnel, like NAME.at.ply' + '.gg:12345')
    else: guard(USER); d.mkdir(mode=0o700, exist_ok=True); keep.put(d / 'address.txt', a + '\n'); tell('Kept. On playit.gg the tunnel has to be: UDP, to 127.0.0.1, port 24454.')
    keeper() and (order('restart'), tell(f'The star starts once more with it. In half a minute {WORD} status says whether friends can get in.'))
def bots(n):
    if not n.isdigit() or int(n) > 11: raise Oops(f'{WORD} bots N: 0 to 11')
    if int(n) and NT: raise Oops('A star on Windows brings no bots itself yet. A member who turns bots on in the game brings them for everybody.')
    if int(n):
        import crew_mac
        if (why := crew_mac.missing()): raise Oops('This Mac is not set up for bots yet: ' + why)
    guard(USER); s = state()
    if s.get('own') and int(n): party(f'bots {n}'); return tell(f'{n} bots. Each needs about a minute to get in.')
    if keeper() and s.get('busy'): raise Oops('Somebody is playing or searching. The star has to start once more for this: try again later.')
    keep.put(f('crew.txt'), f'{n} 3'); tell(f'{n} bots.' if int(n) else 'No bots from this computer; one of the members may bring them.'); keeper() and order('restart')
RUN = r'Software\Microsoft\Windows\CurrentVersion\Run'; ENTRY = 'damascus star'
def entry(on):
    """Windows: the star starts when you sign in. For this user only, no administrator is asked."""
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN) as k:
        if on: winreg.SetValueEx(k, ENTRY, 0, winreg.REG_SZ, f'"{sys.executable}" "{M / "star.py"}" begin')
        else:
            try: winreg.DeleteValue(k, ENTRY)
            except FileNotFoundError: pass
def begin(): subprocess.Popen([sys.executable, '-u', str(M / 'keep.py'), str(USER)], cwd=ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **keep.QUIET)      # no window; it stays when this one is closed
def agent(*a): return subprocess.run(['/bin/sh', str(M / 'autostart.sh'), *a], env=dict(os.environ, STAR_PYTHON=sys.executable)).returncode
def on():
    guard(USER); wrapper()
    if ROOT.name == 'tools': raise Oops('This is the download, not a star. First: star setup')
    if NT: entry(True); keeper() or begin()
    elif agent(): raise Oops('macOS did not take it.')
    if until(lambda: state().get('state') == 'hosting' and state().get('server'), 40): return tell(f'Your star is running, now and after every start of this computer.{"" if keep.load(f("player.json")).get("name") else f" Give it a name: {WORD} name NAME"}')
    raise Oops('It does not come up yet. ' + (keep.read(f('host.say'))[-300:] or f'{WORD} status says more in a moment.'))
def off():
    if NT: entry(False); order('stop')
    else: agent('off')
    if keeper() or state(): until(lambda: not f('keep.json').exists() or not keeper(), 30)
    f('keep.do').unlink(missing_ok=True); tell(f'Your star is off, and stays off. The keys stay good for when it is back ({WORD} on).')
def update_(k=''):
    guard(USER)
    if k in ('on', 'off'): keep.put(f('update.txt'), 'yes' if k == 'on' else 'no'); return tell('It gets new versions by itself, while nobody plays.' if k == 'on' else f'It stays at this version. {WORD} update on: again by itself.')
    late = k.isdigit() and 1 <= int(k) <= 60
    if k not in ('', 'now', 'back') and not late: raise Oops(f'{WORD} update [on | off | back | MINUTES (1 to 60)]')
    if not keeper(): raise Oops(f'It is not running. {WORD} on')
    was = keep.read(f('update.say')); order('back' if k == 'back' else f'update {k}' if late else 'update'); tell('One moment ...'); t = until(lambda: keep.read(f('update.say')) != was, 150); tell(keep.read(f('update.say'))[14:] if t else 'No news yet: star status shows it later.')

# ---- out of the download
def wrapper():
    if ROOT.name == 'tools' or not (M / 'keep.py').exists(): return
    try:
        if NT: (ROOT / 'star.cmd').write_text('@echo off\r\n' + ('"%~dp0python\\python.exe"' if Path(sys.executable).is_relative_to(ROOT) else f'"{sys.executable}"') + ' "%~dp0mac\\star.py" %*\r\n', 'utf-8', newline='')
        else: w = ROOT / 'star'; import shlex; w.write_text(f'#!/bin/sh\nexec {shlex.quote(sys.executable)} "$(dirname "$0")/mac/star.py" "$@"\n', newline='\n'); os.chmod(w, 0o755)
    except OSError as e: tell(f'(the short command was not written: {e.strerror})')
def setup(to=''):
    app = ROOT.parent
    if ROOT.name != 'tools' or not (app / 'files.txt').is_file(): raise Oops('This is the star already. "setup" is for the folder that came out of damascus_inf.zip.')
    if sys.version_info < (3, 11): raise Oops('This Python is too old: 3.11 or newer, from python.org.')
    top = Path(to or Path.home() / 'damascus-star').expanduser().resolve()
    if top.is_relative_to(app.parent): raise Oops('The star needs a folder of its own, not inside the download.')
    if top.exists() and any(top.iterdir()): raise Oops(f'{top} is not empty. A star that is there already gets new versions by itself.')
    n = 0
    for x in keep.read(app / 'files.txt').splitlines():      # only what came with the download, nothing a person made since
        if (t := keep.place(x)) and '..' not in t.split('/'): (top / t).parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(app.parent / x, top / t); n += 1
    guard(top / 'mac' / 'user'); py = top / 'python' / 'python.exe' if NT else sys.executable; subprocess.run([str(py), str(top / 'mac' / 'star.py'), 'wrapper'], check=True)
    tell(f'{n} files. Your star lives in {top}\n\nNext:\n  cd "{top}"\n' + ('' if NT else '  sudo sh mac/autostart.sh      (once: addresses inside this Mac; it asks for your password)\n') + f'  {WORD} name NAME\n  {WORD} on')
def main():
    a = sys.argv[1:]; k = a[0].lower() if a else ''; rest = ' '.join(a[1:])
    try:
        if k == 'new': new(rest)
        elif k == 'list': list_()
        elif k in ('remove', 'revoke'): remove(rest)
        elif k == 'tier': tier(' '.join(a[1:-1]), a[-1].lower())
        elif k == 'call': call(a[1:])
        elif k == 'names': names(rest.lower())
        elif k == 'direct': direct(' '.join(a[1:-1]), a[-1].lower())
        elif k == 'status': status()
        elif k == 'name': name_(rest)
        elif k == 'tunnel' and rest: tunnel(rest)
        elif k == 'bots' and a[1:]: bots(a[1])
        elif k in ('on', 'off', 'restart', 'begin', 'wrapper'): dict(on=on, off=off, restart=restart, begin=begin, wrapper=wrapper)[k]()
        elif k == 'update': update_(rest.lower())
        elif k == 'setup': setup(rest)
        else: tell(__doc__.partition('"star" is the file')[0].strip()); sys.exit(bool(k) and k != 'help')
    except Oops as e: tell(str(e)); sys.exit(1)
    except (ValueError, OSError) as e: tell(f'That did not work: {str(e)[:300]}' if k != 'new' or isinstance(e, OSError) else str(e)[:300]); sys.exit(1)      # starkeys.py says in words what is wrong
if __name__ == '__main__': main()
