"""Who the test players are. Every match somebody new (tools/people.py: made up, with name, clan, subclass, guns, armour, rolls and temper); where the catalogue is missing, the 48 of server/data/roster.json.
roster.py COPIES [SEED [MATCH]] : seats new ones in these copies (writes userN/account.json, player.json, own.txt and who.json, which tools/squad.py reads), classes too. Only for copies of test players, never copy 1.
roster.py another COPIES : the same between two matches in the running games, each in the class it has."""
import sys, os, json, random, time; R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, os.path.join(R, 'tools')); import faces; PLACE = {5263: 7, 2156: 7, 6314: 7}; HEAVY = (6323, 5084, 7378)      # Gjallarhorn, Truth, Harrowed Qullim's Terminus
sys.path.append(os.path.join(R, 'server')); import numbering; SEATS = numbering.BOTS      # one crowd for all of these, so that nobody of a match is like another
def identity(raw, cls, face=None):
    """The character's 50 bytes with another class (bits 19..26 of the message; 128 = Titan, 129 = Hunter, 130 = Warlock), and with a race, gender and face of its own if there is one (tools/faces.py). FACES=0: all keep the one they have."""
    if face and os.environ.get('FACES') != '0': raw = faces.put(raw, face)
    n = len(raw) * 8; v = int.from_bytes(raw, 'big'); sh = n - 19 - 8; return (v & ~(255 << sh) | (128 + cls) << sh).to_bytes(len(raw), 'big')
def load(*f):
    with open(os.path.join(R, *f), encoding='utf-8') as h: return json.load(h)
def put(x, *f):
    """Whole or not at all: the player's head may be reading it."""
    f = os.path.join(R, *f)
    with open(f + '.t', 'w', encoding='utf-8') as h: json.dump(x, h, indent=1)
    os.replace(f + '.t', f)
def outfit(who, book):
    """(armour by place, shader and ship included; emblem): always the same for the same person of roster.json."""
    c = str(book['subclasses'][who['sub']]['cls']); r = random.Random('looks ' + who['name']); sets = book.get('sets', {}).get(c) or {}; a = {int(k): v for k, v in book['gear'][c].items()}
    if sets: a.update({int(k): v for k, v in sets[r.choice(sorted(sets))].items()})
    if book.get('shaders'): a[13] = r.choice(book['shaders'])
    emblem = r.choice(book.get('emblems') or [1536])
    if book.get('ships'): a[9] = r.choice(book['ships'])
    return a, emblem
def whole(who, book):
    """One of roster.json's people with everything people.py gives its own."""
    if 'gear' in who: return who
    armor, emblem = outfit(who, book); sub = book['subclasses'][who['sub']]; who = dict(who, heavy=random.Random('heavy ' + who['name']).choice(HEAVY))
    gear = {0: sub['item'], **armor, **{PLACE.get(g, 6): g for g in who['guns']}, 8: who['heavy'], 12: emblem}; return dict(who, tag=book['clans'][who['clan']], cls=sub['cls'], face=faces.some(who['name'], sub['cls']), gear={str(k): v for k, v in sorted(gear.items())}, nodes={}, seeds={})
def remember(n, who):
    """Who sits there, and in a file of its own how good they are: the game that gives out the sides reads it (shim/src/teams.rs fair())."""
    import squad; put(who, f'user{n}', 'who.json'); put(squad.skill(who), f'user{n}', 'skill.txt')
def card(who): return dict(name=who['name'], clan=who['clan'], tag=who['tag'], emblem=who['gear']['12'])
def seat(n, who):
    """Before the copy starts."""
    u = f'user{n}'; a = load(u, 'account.json')
    if len(a.get('slots') or ()) > 1: a['active'] = 1      # test players press the second character (0xD100000000000102); until then the first match of a new folder was played as the hunter who stood there, with guns tools/player.py knew nothing of
    top = dict(character=identity(bytes.fromhex(a['character']), who['cls'], who.get('face')).hex(), gear=who['gear'], nodes=who['nodes'], own=[], gone=[]); a.update(top)
    if a.get('slots'): a['slots'][min(max(0, a.get('active', 0)), len(a['slots']) - 1)].update(top, seeds=who['seeds'], stats={})
    else: a['slots'] = [dict(top, id=0xD100000000000101, flags=a.get('flags', []), seeds=who['seeds'])]      # the rolls stand only there
    put(a, u, 'account.json'); put(card(who), u, 'player.json'); remember(n, who)
    with open(os.path.join(R, u, 'own.txt'), 'w') as h: h.write(' '.join(str(c) for c in dict.fromkeys(who['gear'].values())))
def class_of(a): b = bytes.fromhex(a['character']); return (int.from_bytes(b, 'big') >> len(b) * 8 - 27 & 255) - 128
def sits(n):
    try: return load(f'user{n}', 'who.json')
    except (OSError, ValueError): return None
def classes(copies=()):
    """copy -> its class; None, to be drawn, for those that are being seated."""
    r = {}
    for n in sorted({*SEATS, *copies}):
        try: r[n] = None if n in copies else class_of(load(f'user{n}', 'account.json'))
        except (OSError, ValueError, KeyError): pass
    return r
def people(base, match, seats, only, taken, need=None):
    """copy -> person for the copies `only`. need: how good some of the copies have to be (tools/bar.py)."""
    try:
        import people as p
        if all(p.pool()['items'][pl][c] for pl in (1, 2, 3, 4, 5, 6, 7, 8) for c in range(3)): w = p.crowd(base, match, seats, taken, need); return {n: w[n] for n in only}
    except OSError: pass
    b = load('server', 'data', 'roster.json'); r = random.Random(f'{base}:{match}:{only}'); l = [p for p in b['players'] if p['name'] not in taken]; r.shuffle(l); out = {}; good = lambda p, n: not need or n not in need or need[n][0] <= __import__('squad').skill(p) <= need[n][1]      # too few of them here: then player.py makes up for it
    for n in only:
        w = next((p for p in l if seats[n] in (None, b['subclasses'][p['sub']]['cls']) and good(p, n)), None) or next((p for p in l if seats[n] in (None, b['subclasses'][p['sub']]['cls'])), None)
        if w: l.remove(w); out[n] = whole(w, b)
    return out
def order(n, line, wait=4.0):
    """One line of closet.txt for the running copy's server. ValueError when it was not done, and then it is taken back: it must not come true later, in the middle of a match."""
    d = os.path.join(R, f'user{n}'); f, out = os.path.join(d, 'closet.txt'), os.path.join(d, 'closet.out')
    try: os.remove(out)
    except FileNotFoundError: pass
    with open(f + '.t', 'w') as h: h.write(line + '\n')
    os.replace(f + '.t', f); end = time.time() + wait
    while time.time() < end + (0 if os.path.exists(f) else 12):      # taken but not answered yet: it is being done
        try: a = load(f'user{n}', 'closet.out')
        except (OSError, ValueError): time.sleep(.05); continue
        if not a.get('ok'): raise ValueError(a.get('why') or 'refused')
        return
    try: os.remove(f)
    except OSError: pass
    raise ValueError('its server does not answer')
TELL = None      # who runs in the same program as the watcher tells the game a name by itself: TELL(copy, line) -> what the game answers (tools/crew.py)
def another(n, taken=(), base=None, match=0, need=None, mark=None):
    """Between two matches copy n becomes somebody else of the same class (user, 27 Dec 2026: always the same ones gets stale). Its game keeps running: the server takes gear, rolls, clan and emblem (order "person"), the game the name.
    base and match: everybody who changes for the same match gives the same two (tools/bots.py). need, mark: how good the copies have to be, and what who.json says of this one besides (tools/bar.py). -> the new person, or None."""
    import subprocess
    seats = classes(); seats.setdefault(n, class_of(load(f'user{n}', 'account.json'))); old = (sits(n) or {}).get('name'); base = base or time.time_ns()
    who = people(base, match, seats, [n], {*taken, old} - {None}, need).get(n)
    if not who: return None
    who = {**who, **(mark or {})}
    if old: import bar; bar.met(old)
    raw = bytes.fromhex(load(f'user{n}', 'account.json')['character']); put(dict(cls=who['cls'], character=identity(raw, who['cls'], who.get('face')).hex(), gear=who['gear'], nodes=who['nodes'], seeds=who['seeds'], own=list(dict.fromkeys(who['gear'].values())), player=card(who)), f'user{n}', 'next.json'); order(n, 'person'); remember(n, who)
    if TELL:
        if not TELL(n, 'name ' + who['name']).startswith('ok'): print(f'copy {n}: the game did not take the name {who["name"]}', flush=True)
        return who
    r = subprocess.run([sys.executable, os.path.join(R, 'tools', 'live.py'), 'name ' + who['name']], env=dict(os.environ, D1_ME=str(n), D1_LIVE_PORT=str(8096 + n)), capture_output=True, timeout=20)
    if r.returncode: print(f'copy {n}: the game did not take the name {who["name"]}', flush=True)
    return who
def fill(copies, base=None, match=0):
    """Somebody new in each of these copies, before they start. -> {copy: person}"""
    assert 1 not in copies, 'copy 1 is the user'; here = {p['name'] for n in SEATS if n not in copies and (p := sits(n))}; w = people(time.time_ns() if base is None else base, match, classes(copies), copies, here)      # nobody twice
    [seat(n, who) for n, who in w.items()]; return w
def main():
    if sys.argv[1] == 'another':
        l = [int(x) for x in sys.argv[2].split(',')]; b = time.time_ns(); [print(n, (another(n, base=b) or {}).get('name')) for n in l]; return
    copies = [int(x) for x in sys.argv[1].split(',')]
    for n, who in fill(copies, *((sys.argv[2], int((sys.argv + ['0'])[3])) if len(sys.argv) > 2 else ())).items(): print(f"copy {n}: {who['name']} [{who['tag']}], {who['sub']}, {who['who']}")
if __name__ == '__main__': main()
