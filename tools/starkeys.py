# SPDX-License-Identifier: GPL-2.0-or-later
"""Keys of a star: a party host that is always on (mac/host.py). One key for one person, good until it is taken back; taking one back troubles nobody else.
    tier(ID, 'owner', 'own' or 'fixed')    call(ID, NAME or '')    names(on or off or None: what is it)      what somebody is called on the star, see Ring.called
    make(NAME) -> 'D1S-...'    list() -> [dict(id, name, made, seen, number)]    revoke(ID) -> was there such a one?        user=FOLDER: the star's private folder, otherwise D1_USER, otherwise mac/user
The text holds the ways to the star, as an invitation does, and 160 random bits. The star keeps no text and no secret, only what follows from the secret (code()): that is the code of tools/bridge.py for this one person, so the bridge's own encryption checks it and nothing new was invented for it.
Whoever steals starkeys.json can therefore not write down anybody's key, but could still come in with a program of their own: the file is private, and taking the key back helps against that, too.
Files in the star's folder: starkeys.json the keys (only this module writes it), starplaces.txt the star's addresses (tools/party.py), starseats.json who had which number and when (only the bridge). None of it is ever logged."""
import base64, json, os, re, secrets, struct, sys, time, zlib
sys.path += [os.path.join(os.path.dirname(os.path.abspath(__file__)), *x) for x in (('..', 'server'), ())]; from aes import hkdf; import patient
KEYS, PLACES, SEATS, MOST = 'starkeys.json', 'starplaces.txt', 'starseats.json', 250; LETTERS = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'
def folder(user=None): return os.path.abspath(user or os.environ.get('D1_USER') or os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'mac', 'user'))
def read(f):
    """{} when it is not there or damaged. One that is there and stays refused is an error: taken for empty, the next save() would throw every key away."""
    try:
        with patient.look(f) as h: return json.load(h)
    except PermissionError: raise
    except (OSError, ValueError): return {}
def write(f, t):
    """Whole or not at all, and for this account only (on a Mac; on Windows the folder of the user is)."""
    n = f'{f}.{os.getpid()}.new'; h = os.open(n, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(h, 'w', encoding='utf-8', newline='\n') as o: o.write(t)
    for _ in range(40):
        try: return os.replace(n, f)
        except PermissionError: time.sleep(.02)      # somebody is reading it
    os.remove(n); raise OSError('the file is in use')
def code(secret): return base64.b32encode(hkdf(secret.encode(), 32, b'', b'd1-xb1 star key')).decode().rstrip('=')
def text(where, secret): d = f'1 {where} {secret}'.encode(); return 'D1S-' + base64.b32encode(d + struct.pack('>I', zlib.crc32(d))).decode().rstrip('=')
def parse(t):
    """(ways, secret) of the key somewhere in this text; None: there is none. ValueError, with words for the person: it is damaged."""
    m = re.search(r'D1S-([A-Z2-7\s]+)', t.upper()[:4000])
    if not m: return None
    l = m[1].split()
    for n in range(1, len(l) + 1):      # a chat may break it into lines, and a word may follow it
        x = ''.join(l[:n])
        try:
            b = base64.b32decode(x + '=' * (-len(x) % 8)); d = b[:-4]
            if len(b) > 4 and struct.pack('>I', zlib.crc32(d)) == b[-4:]:
                w = d.decode().split(' ')
                if w[0] != '1' or len(w) != 3: raise KeyError
                if re.fullmatch('[A-Z2-7]{32}', w[2]): return w[1], w[2]
        except KeyError: raise ValueError('This key is for a newer version of the game: download the newest release.') from None
        except ValueError: pass
    raise ValueError('This key is not whole. Copy all of it, from D1S- to the end.')
class Lock:
    """Two tools at once must not lose each other's key."""
    def __init__(s, f): s.f = f + '.lock'
    def __enter__(s):
        for _ in range(200):
            try: return os.close(os.open(s.f, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
            except (FileExistsError, PermissionError):
                try: time.time() - os.path.getmtime(s.f) > 10 and os.remove(s.f)      # left over from one that fell over
                except OSError: pass
            time.sleep(.02)
        raise OSError('the keys are in use')
    def __exit__(s, *a):
        try: os.remove(s.f)
        except OSError: pass
def all_(d):
    """The keys in the file, as far as they make sense: {id: {...}}."""
    k = read(os.path.join(d, KEYS)); k = k.get('keys') if isinstance(k, dict) else None
    return {str(i): x for i, x in k.items() if isinstance(x, dict) and re.fullmatch('[A-Z2-7]{52}', str(x.get('code')))} if isinstance(k, dict) else {}
def save(d, k, **more):
    """The keys, and what else stands in the file."""
    x = read(os.path.join(d, KEYS)); x = {a: b for a, b in x.items() if a != 'keys'} if isinstance(x, dict) else {}; x.update(more); write(os.path.join(d, KEYS), json.dumps(dict({a: b for a, b in x.items() if b is not None}, keys=k), indent=1))
def tidy(t):
    """A name as the game can carry it: 15 letters, nothing that cannot be seen."""
    return ' '.join(''.join(c for c in str(t) if c.isprintable() and c < '\ue000').split())[:15].strip()
def fresh(taken):
    """Guardian and four digits, by chance: out of nobody's own words, and nobody else's."""
    taken = {str(t).lower() for t in taken}; return next(n for n in iter(lambda: f'Guardian{secrets.randbelow(10000):04}', '') if n.lower() not in taken)
def used(k): return [y for x in k.values() for y in (x.get('guardian'), x.get('called')) if y]
TIERS = 'owner', 'own', 'fixed'
def rank(x):
    """owner: name and clan of their own, whatever is switched off; several may be it. own: the same, until names are switched off. fixed: everybody of whom nothing is written. The key called Owner is one without a word."""
    return 'owner' if x.get('name') == 'Owner' else x['tier'] if x.get('tier') in ('owner', 'own') else 'fixed'
def own(x, off=False):
    """May this one have a name and a clan of their own?"""
    return rank(x) == 'owner' or rank(x) == 'own' and not off
def fill(d, k):
    """Everybody has a Guardian name, from their first day on, whether it is shown or not. -> was one missing"""
    l = [x for x in k.values() if not re.fullmatch(r'Guardian\d{4}', str(x.get('guardian')))]
    for x in l: x.pop('guardian', None); x['guardian'] = fresh(used(k))
    return bool(l)
def change(id, user, f):
    """f(key, all keys) with nobody else writing. -> is there such a key"""
    d = folder(user)
    with Lock(os.path.join(d, KEYS)):
        k = all_(d); x = k.get(str(id).strip().upper())
        if x is not None: fill(d, k); f(x, k); save(d, k)
    return x is not None
def tier(id, t, user=None):
    if t not in TIERS: raise ValueError(f'A tier is one of {", ".join(TIERS)}.')
    return change(id, user, lambda x, k: x.pop('tier', None) if t == 'fixed' else x.update(tier=t))
def call(id, name, user=None):
    """The owner's name for somebody, in place of the Guardian one; '' takes it away. ValueError, in words: that will not do."""
    name = tidy(name)
    def f(x, k):
        if name and name.lower() in {str(y).lower() for z in k.values() if z is not x for y in (z.get('guardian'),) if y}: raise ValueError('Somebody else has that Guardian name.')      # the same name for several keys is fine: one person may have more than one
        x.pop('called', None); x.update(dict(called=name) if name else {})
    return change(id, user, f)
def names(on=None, user=None):
    """Are names of one's own allowed at all? True or False sets it first."""
    d = folder(user)
    if on is not None:
        with Lock(os.path.join(d, KEYS)): save(d, all_(d), names=None if on else 'off')
    x = read(os.path.join(d, KEYS)); return not (isinstance(x, dict) and x.get('names') == 'off')
def make(name, user=None):
    d = folder(user); name = ' '.join(''.join(c for c in str(name) if c.isprintable()).split())[:24]
    if not name: raise ValueError('Whose key is it? Give a name.')
    try:
        with open(os.path.join(d, PLACES), encoding='utf-8') as h: where = h.read().strip()
    except OSError: where = ''
    if not where or ' ' in where: raise ValueError('The star does not know its own addresses yet. Start it once, wait half a minute and try again.')
    s = base64.b32encode(secrets.token_bytes(20)).decode()
    with Lock(os.path.join(d, KEYS)):
        k = all_(d)
        if len(k) >= MOST: raise ValueError(f'There are {MOST} keys already. Take one back first.')
        i = next(i for i in iter(lambda: ''.join(secrets.choice(LETTERS) for _ in range(6)), '') if i not in k); k[i] = dict(name=name, made=int(time.time()), code=code(s)); fill(d, k); save(d, k)
    return text(where, s)
def list(user=None):
    d = folder(user); s = read(os.path.join(d, SEATS)); s = s if isinstance(s, dict) else {}; g = lambda i, n: (s.get(i) if isinstance(s.get(i), dict) else {}).get(n)
    return [dict(id=i, name=x.get('name', ''), made=x.get('made', 0), seen=g(i, 'seen'), number=g(i, 'number'), direct=x.get('direct') is True, own=own(x, off), tier=rank(x), called=x.get('called') or x.get('guardian') or '', shown=g(i, 'name') or x.get('name', '') if own(x, off) else x.get('called') or x.get('guardian') or '') for off in [not names(None, d)] for i, x in all_(d).items()]
def allow(id, on, user=None):
    """May this person have a direct line, and so see the star's own address? -> is there such a key"""
    d = folder(user)
    with Lock(os.path.join(d, KEYS)):
        k = all_(d); x = k.get(str(id).strip().upper())
        if x is not None: x.pop('direct', None); x.update(dict(direct=True) if on else {}); save(d, k)
    return x is not None
def revoke(id, user=None):
    d = folder(user)
    with Lock(os.path.join(d, KEYS)):
        k = all_(d); was = k.pop(str(id).strip().upper(), None)
        if was: save(d, k)
    return bool(was)
class Ring:
    """The bridge's side: which codes are good at this moment, and which number belongs to whom."""
    def __init__(s, d):
        s.d = d; s.stamp = 0; s.keys = {}; s.off = False; s.guests = {}; s.shut = False; s.look()
        try: x = read(os.path.join(d, SEATS))
        except OSError: x = {}; s.shut = True      # refused: who had which number is not written over
        s.seats = {i: v for i, v in x.items() if isinstance(v, dict)} if isinstance(x, dict) else {}
    def look(s):
        """Looks at the file's date only. -> has something changed?"""
        try: st = os.stat(os.path.join(s.d, KEYS)); n = st.st_mtime_ns, st.st_size, st.st_ino
        except OSError: n = None
        if n == s.stamp: return False
        try: k = read(os.path.join(s.d, KEYS)) if n else {}; l = all_(s.d)
        except OSError: return False      # as below
        if n and not (isinstance(k, dict) and isinstance(k.get('keys'), dict)): return False      # there, but not to be read just now: what was good stays good, and the next look tries again
        s.stamp = n; s.off = isinstance(k, dict) and k.get('names') == 'off'; s.keys = l
        if s.keys and fill(s.d, dict(s.keys)):      # keys from before there were names: each gets one now, and keeps it
            try: change(next(iter(s.keys)), s.d, lambda x, k: None); s.keys = all_(s.d); fill(s.d, s.keys)
            except OSError: pass      # these are good until the file can be written, then others: better than none
        return True
    def own(s, i): return i in s.keys and own(s.keys[i], s.off)
    def called(s, i, says, who=b''):
        """What somebody is called here. Their own words count only for those who may have a name of their own; everybody else has the owner's name for them, or their Guardian one. Without a key (the invitation of the day): a Guardian one, too, the same for the same place (who) while the star runs."""
        if s.own(i): return says
        if x := s.keys.get(i): return x.get('called') or x.get('guardian') or 'Guardian'
        if who not in s.guests: len(s.guests) > 999 and s.guests.pop(next(iter(s.guests))); s.guests[who] = fresh([*used(s.keys), *s.guests.values()])
        return s.guests[who]
    def codes(s): return [(i, x['code']) for i, x in s.keys.items()]
    def reserved(s, n, but=None): return any(i != but and i in s.keys and v.get('number') == n for i, v in s.seats.items())
    def sit(s, i, n, name):
        s.seats = {**{k: v for k, v in [*s.seats.items()] if k in s.keys}, i: dict(number=n, name=name, seen=int(time.time()))}      # whole at once: news() goes through it at the same time
        if s.shut:      # what stood there counts, and what has come since
            try: x = read(os.path.join(s.d, SEATS)); s.seats = {**{a: v for a, v in x.items() if isinstance(v, dict)}, **s.seats}; s.shut = False
            except (OSError, AttributeError): return
        try: write(os.path.join(s.d, SEATS), json.dumps(s.seats))
        except OSError: pass
    def away(s, on):
        """Those with a key who are not here: [(number, name)]."""
        return [(v.get('number'), s.called(i, v.get('name') or '') or s.keys[i].get('guardian') or 'Guardian') for i, v in s.seats.items() if i in s.keys and v.get('number') not in on]
