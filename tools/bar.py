# SPDX-License-Identifier: GPL-2.0-or-later
"""Who somebody with a flawless card meets in Trials (the user, 31 Dec 2026: with one you only meet others who have one; "every team of bots gets players at a 7.5/10 or higher", "they can still have one bad player to simulate other people doing scarab carries but the bar should go way up if you keep the flawless going", "with good variety").
The person's server says how many matches were won in a row on the card (server/career.py streak(), server/lineup.py bar()), a number and nothing else, and only while Trials is their list. The program that has the bots (crew.py) then seats people who are that good at the copies that will play against them, and their servers say so to the game that deals the sides (lineup.py note()).
Whoever could not be exchanged in time plays that well for this match (player.py). Those beside the person stay who they are."""
import itertools, json, os, random, urllib.request; R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
BAR = (3.75, 3.75, 4.0, 4.3, 4.3, 5.0)      # how good everybody against them is at least (squad.skill()), after 0, 1, 2 .. matches won in a row on the flawless card; the last for all that follow
CARRY, WEAK, TOP = 1 / 3, (2.8, 3.5), 5.0      # in so many of the teams one is carried: that good; and one of the others is this good. Only in a team of three and more, never two
MATCHES = 10                                # nobody out of so many matches before comes again
KEEP = 15 * MATCHES                         # names kept for that: eleven copies, and up to four exchanged once more
def least(run): return BAR[min(max(0, run), len(BAR) - 1)]
def needs(run, seats, r):
    """copy -> (from, to) for the copies of one team."""
    o = {n: (least(run), 5.0) for n in seats}
    if len(seats) > 2 and r.random() < CARRY: weak, top = r.sample(sorted(seats), 2); o[weak] = WEAK; o[top] = (TOP, 5.0)
    return o
def pick(copies, k, classes, r):
    """k of these copies: with as many different classes as there are, each choice as likely as the next. A running copy keeps its class, so this is what mixes them."""
    l = list(itertools.combinations(sorted(copies), k)); m = max((len({classes.get(n) for n in c}) for c in l), default=0); return r.choice([c for c in l if len({classes.get(n) for n in c}) == m]) if l else ()
def against(x):
    """(matches won in a row, the bots that take part, how many of them play against the person) out of what a server says ("bars"); None: nobody with such a card, or the sides are not ours to foresee."""
    if not x or not x.get('bars'): return None
    l, w = x['bots'], x['way']; people = x['need'] - len(l); k = len(l) if w == 'enemy' else x['need'] // 2 if w == 'both' and 0 < people <= x['need'] // 2 else 0
    return (max(x['bars'].values()) - 1, l, k) if 0 < k <= len(l) else None
def heard(n, wait=2):
    """What the server of copy n of this PC says: {bars: {number of a person: matches won in a row + 1}, way, need, bots}; None: nothing."""
    try:
        with urllib.request.urlopen(f"http://127.0.{os.environ.get('D1_NET', '0')}.{n}:8090/local/bars", timeout=wait) as r: x = json.loads(r.read(9999)); return dict(bars={int(k): int(v) for k, v in x['bars'].items() if int(v) > 0}, way=str(x['way']), need=int(x['need']), bots=[int(b) for b in x['bots']], trials=bool(x['trials']))
    except (OSError, ValueError, KeyError, TypeError, AttributeError): return None
def met(name=None):
    """The names of the last matches; with one: it is added."""
    f = os.path.join(R, 'logs', 'crew', 'met.json')
    try:
        with open(f, encoding='utf-8') as h: l = [str(x) for x in json.load(h)][-KEEP:]
    except (OSError, ValueError, TypeError): l = []
    if name:
        l = [x for x in l if x != name][-KEEP + 1:] + [name]
        try:
            os.makedirs(os.path.dirname(f), exist_ok=True)
            with open(f + '.t', 'w', encoding='utf-8') as h: json.dump(l, h)
            os.replace(f + '.t', f)
        except OSError: pass
    return l
class Seats:
    """For crew.py: who is to sit where. roster: tools/roster.py; free(n): may copy n be somebody else now; people: [seed, number of the match], as bots.PEOPLE."""
    def __init__(s, roster, free, people, say=print): s.r, s.free, s.people, s.say = roster, free, people, say; s.told = None; s.key = None; s.need = {}; s.last = {}
    def ask(s, person): s.told = heard(person)
    def plan(s):
        """copy -> (from, to) for the next match. The same as long as nothing changes; who sits right already stays."""
        a = against(s.told)
        if not a: s.key, s.need = None, {}; return s.need
        run, l, k = a; key = (s.people[1], run, tuple(sorted(l)), k)
        if key != s.key:
            r = random.Random(f'bar {s.people[0]}:{key}'); have = [n for n in l if (s.r.sits(n) or {}).get('against') == s.people[1]]
            s.need = {n: s.last[n] if s.last.get(n) == WEAK else (max(s.last.get(n, (0,))[0], least(run)), 5.0) for n in have} if len(have) == k and set(have) == set(s.last) else needs(run, pick(l, k, s.r.classes(), r), r)
            s.key, s.last = key, dict(s.need)
        return s.need
    def fits(s, n):
        import squad; w = s.r.sits(n) or {}; x = s.need[n]; return w.get('against') == s.people[1] and x[0] <= squad.skill(w) <= x[1]
    def another(s, n, taken=(), base=None, match=0):
        """roster.another() with the bar: somebody new for copy n."""
        x = s.plan()
        if n not in x: return s.r.another(n, taken, base, match)
        return s.r.another(n, {*taken, *met()}, f'{base}:bar', match, need=x, mark=dict(against=s.people[1], carried=x[n] == WEAK))
    def turn(s):
        """Between two matches. -> did somebody change?"""
        x = s.plan(); done = False; told = s.told      # once: ask() runs beside this and sets it to None when the star does not answer in time. Between two looks that ended the whole program and all the bots of this PC with it (seen eleven times in tools/herdtest.py, 31 Dec 2026)
        if told is None: return False
        wrong = [n for n in x if not s.fits(n)] + [n for n in s.r.SEATS if n not in x and (x or not told['trials']) and (s.r.sits(n) or {}).get('against') is not None]      # and whoever was one of them goes when another list is searched, or when they are beside the person now
        for n in wrong:
            if not s.free(n): continue
            try: w = s.another(n, [p['name'] for m in s.r.SEATS if m != n and (p := s.r.sits(m))], *s.people); done = done or bool(w); w and s.say(f'copy {n} is {w["name"]} now' + (f", {'carried' if x[n] == WEAK else 'at least %g' % x[n][0]} for a flawless card" if n in x else ''))
            except Exception as e: s.say(f'copy {n} stays who it is: {e!r}')
        return done
class Lift:
    """For player.py: at least how good everybody plays who stands against such a card in this match."""
    def __init__(s, copies): s.copies, s.at, s.bars, s.match, s.said = copies, 0, {}, None, set()
    def look(s, now, match):
        if match != s.match: s.match, s.bars, s.said = match, {}, set()
        if now - s.at < 4: return
        s.at = now; x = heard(s.copies[0], 1) or {}; s.bars = {n: max(v, s.bars.get(n, 0)) for n, v in {**s.bars, **x.get('bars', {})}.items()}      # a card counts to the end of the match it came with
    def good(s, crates, n, who, k):
        """k, or what the bar asks for. Whoever is carried stays as they are."""
        t = crates.team.get(crates.now, {}); c = crates.seats.get(crates.now, {}); mine = next((t.get(i) for i, x in c.items() if x == n), None); run = max((s.bars.get(x, 0) for i, x in c.items() if mine is not None and t.get(i) not in (None, mine)), default=0)
        if not run or (who or {}).get('carried') or k >= least(run - 1): return k
        n in s.said or print('player', n, f'plays at {least(run - 1):g} in this match: against a flawless card', flush=True); s.said.add(n); return least(run - 1)
