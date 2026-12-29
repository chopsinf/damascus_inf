# SPDX-License-Identifier: GPL-2.0-or-later
"""Somebody new at every test player's copy, every match: name, clan, class, subclass with its nodes, guns and armour with their rolls, looks, temper. crowd(BASE, MATCH, {copy: class or None}) -> {copy: person};
the same numbers always give the same people. people.py BASE MATCH [COPIES=2,3,4,5,6]: shows them.
Only what was in the game with the update of April 2016, and only what the item can really roll (server/data/catalogue.json). Without that file (a friend's PC) there is no pool: roster.py then takes the people of roster.json."""
import sys, os, re, json, random, functools; R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, os.path.join(R, 'server')); import objects as o, faces
# Items lie in the order they came into the game (logs/perks/catalogue/build.py). 5600 to 5642 are the Taken guns and the vendor guns of April 2016; from 5668 on the cloaks of Rise of Iron begin. Before 3480 is Year 1: too little Light for Trials.
YEAR2, LAST = 3480, 5667
UNSURE = {5069, 5070}                                                          # Nova Mortis, Abbadon: in the files early, but we do not know whether anybody could have them by April 2016
OWNERS = {5134: 1, 5135: 1, 5136: 0, 5137: 0, 5138: 2, 5139: 2}                # the guns of the class quests (Ace of Spades, Stillpiercer, Fabian Strategy, Immobius, Susanoo, Tlaloc); the catalogue does not say whose they are
CLASS = ('titan', 'hunter', 'warlock'); UPPER = (1, 2, 3, 4); GUNS = (6, 7, 8); ELEMENT = 1241311385
KIND = {'Hand Cannon': 'hand cannon', 'Auto Rifle': 'auto rifle', 'Scout Rifle': 'scout rifle', 'Pulse Rifle': 'pulse rifle', 'Shotgun': 'shotgun', 'Sniper Rifle': 'sniper', 'Fusion Rifle': 'fusion', 'Sidearm': 'sidearm', 'Rocket Launcher': 'rocket', 'Machine Gun': 'machine gun'}
# What the players' hands can use in which place. Not: swords, Sleeper Simulant, and the primaries that are a shotgun or a sniper (Universal Remote, No Land Beyond), whose hands would have to change places.
USABLE = {6: ('hand cannon', 'auto rifle', 'scout rifle', 'pulse rifle'), 7: ('shotgun', 'sniper', 'fusion', 'sidearm'), 8: ('rocket', 'machine gun')}
# style: how bold, how patient (times), liked primaries and specials with their weights, and whether it wants range
STYLES = {'slayer': (.08, .8, (4, 2, 1, 3), (6, 2, 1.2, .8), .5), 'flanker': (.25, .55, (4, 5, 0, 1), (8, 0, .8, 1.2), .15), 'anchor': (-.15, 1.3, (2, 0, 4, 3), (0, 5, 3, 1), .9), 'support': (.0, 1.0, (1, 4, 2, 4), (4, 2, 2, 2), .5), 'marksman': (-.05, 1.15, (4, 0, 4, 2), (0, 1, 0, 0), .9)}
ORDER = tuple(STYLES)
GOOD = {'Rangefinder', 'Hidden Hand', 'Outlaw', 'Rifled Barrel', 'Reinforced Barrel', 'Hammer Forged', 'Smallbore', 'Luck in the Chamber', 'Third Eye', 'Icarus', 'Shot Package', 'Full Auto', 'Final Round', 'Unflinching', 'Snapshot', 'Quickdraw', 'Reactive Reload', 'Firefly', 'Headseeker', 'Perfect Balance',
        'Counterbalance', 'High Caliber Rounds', 'Braced Frame', 'Life Support', 'Hot Swap', 'Aggressive Ballistics', 'Field Choke', 'Tripod', 'Grenades and Horseshoes', 'Explosive Rounds', 'Triple Tap', 'Glass Half Full', 'Eye of the Storm', 'Hip Fire', 'Crowd Control', 'Linear Compensator'}
def names(it): return [q.get('name') or '' for x in it['nodes'] for s in x['steps'] for q in s['options']]
COLS = {}
@functools.cache
def book(): return o.book()      # once a program: the server's own looks at five files' dates at every call, which was two thirds of the time
@functools.cache
def title(c): return o.called(c)
@functools.cache
def pool():
    """place -> class -> what may be worn there; and of every exotic piece of armour who gets something out of it."""
    return make()
def make():
    B, T = book(), o.item_table(); P = {pl: {c: [] for c in range(3)} for pl in (*UPPER, 5, 6, 7, 8, 11, 16)}; subs = {c: v[1] for c, v in o.SUBCLASSES.items()}
    for c, i in sorted(B.items()):
        if not (i.get('shown') and i.get('best') and YEAR2 <= c <= LAST and c not in UNSURE and i.get('rarity') in ('legendary', 'exotic') and i.get('nodes')): continue
        pl = o.SLOT[i['slot']]
        if pl not in P or pl in GUNS and KIND.get(i['type']) not in USABLE[pl] or pl not in (*GUNS, 11) and i['cls'] not in CLASS: continue
        for k in range(3):
            if i['cls'] in ('', CLASS[k]) and OWNERS.get(c, k) == k and T[c]['art'][k]: P[pl][k].append(c)
    fits = {}
    for pl in UPPER:
        for k in range(3):
            for c in P[pl][k]:
                if B[c]['rarity'] == 'exotic': fits[c] = serves(B[c], {s: B[s] for s, x in subs.items() if x == CLASS[k]})
    looks = {}
    for c, v in sorted(o.drips().items()):
        if c <= LAST and v[0] in (9, 12, 14): looks.setdefault(v[0], {})[v[1], v[5]] = c      # the game has every emote twice, once for each year: one of them
    words = {n.lower() for i in B.values() for n in (i.get('name') or '', *names(i))} | {v[1].lower() for v in o.drips().values()}
    return dict(items=P, fits=fits, looks={k: sorted(v.values()) for k, v in looks.items()}, words=words)
def serves(it, subs):
    """What an exotic does is written in its perks. -> {subclass item: nodes that must be on for it}; one that names nothing of a subclass serves all three. A node it gives for free is not taken as well."""
    text = ' '.join(q.get('text') or '' for x in it['nodes'][:1] for s in x['steps'] for q in s['options']); free = bool(re.search(r'Unlocks|Provides|trigger|^Gain \w+ for', text)); own = {'No Backup Plans': 'Disintegrate', 'Purifier Robes': 'Fireborn'}.get(it['name']); r = {}
    if own: text, free = own, False
    for s, b in subs.items():
        n = [j for j, x in enumerate(b['nodes']) if len(w := x['steps'][0]['options'][0].get('name') or '') > 4 and w not in ('Smoke', 'Sprint', 'Punch', 'Force', 'Shatter', 'Surge', 'Vortex', 'Lance') and re.search(r'\b' + re.escape(w) + r'\b', text)]
        if n: r[s] = [] if free else n
    return r or {s: [] for s in subs}
def groups(it):
    """The columns one may choose in: group -> its nodes."""
    g = {}
    for j, x in enumerate(it['nodes']):
        if x['group'] != o.NOBODY: g.setdefault(x['group'], []).append(j)
    return g
def node(it, j, q):
    """The option node j has with these seed bytes."""
    x = it['nodes'][j]; s = q[x['seed']] if x['seed'] < 8 else 0; l = x['steps'][s % len(x['steps'])]['options']; return l[s % len(l)] if l else {}
def columns(c):
    """(states at first, highest seed bytes, [(group, its nodes, 'perks', 'chroma', how many elements, or None: leave it)]), worked out once for each item."""
    k = COLS
    if c not in k:
        it = book()[c]; l = []
        for g, m in groups(it).items():
            x = [it['nodes'][j] for j in m]; n = [q.get('name') or '' for y in x for s in y['steps'] for q in s['options']]
            l.append((g, m, 'chroma' if any('Chroma' in y for y in n) else 'perks' if all(map(o.pickable, x)) else len(x[0]['steps']) if g == ELEMENT and len(m) == 1 and x[0]['seed'] > 7 else None))
        k[c] = o.starts(c), (list(it.get('slots') or []) + [0] * 8)[:8], l
    return k[c]
def roll(c, r, like):
    """(node states, seed bytes) as the game could have given the item. like(option) says how much its owner wants a perk: of what was rolled, the best of each column is on. The rest (element, infusion, what is always on) as at the start."""
    it = book()[c]; on, top, cols = columns(c); q = [0 if v == 255 else r.randint(0, v) for v in top]; on = list(on)
    for g, l, what in cols:
        k = None
        if what == 'chroma': k = r.choice(l)
        elif what == 'perks': k = max(l, key=lambda j: (like(node(it, j, q)), r.random()))
        if k is not None:
            for j in l: on[j] = '1' if j == k else '0'
        elif what: on[l[0]] = str(r.randint(1, what))      # solar, arc or void: such a node counts its steps in its state
    return ''.join(on), q
def tiers(c, place, on, q):
    """[intellect, discipline, strength], as the server works them out (objects.rolled)."""
    v = [0, 0, 0]
    for x in o.active(book()[c], on, bytes(q)):
        for k, _, most, _ in x.get('weights', []): v[k - 5] += most * 516 * o.SHARE[place] / 60
    return v
def temper(name, r): bold, wait = STYLES[name][:2]; return round(min(.4, max(-.3, bold + r.gauss(0, .09))), 2), round(min(1.6, max(.4, wait * r.uniform(.8, 1.25))), 2)      # how good somebody is comes from the name alone: squad.py skill()
def gun(c, on, q):
    """What squad.Gun wants to know: name, kind, magazine, seconds between shots, liked metres, last metres, frames held, metres from which the sight pays, seconds to swap and to load. From the numbers of this roll; the scales are ours, set by the eleven guns the players were tried with."""
    it = book()[c]; s, _ = o.worth(it, on, bytes(q)); f = lambda k, d=50: min(100, max(0, s.get(k, d))); k = KIND[it['type']]; rate, reach, load, mag, charge = f(12), f(14), f(23), f(20), f(15)
    beat, near, far, more, hold, sights, slow, m = {'hand cannon': (.56 - .0025 * rate, 9 + .05 * reach, 20 + .1 * reach, 10, 0, 6, 2.0, 7 + mag / 25), 'auto rifle': (.10, 6, 15 + .08 * reach, 9, 10, 7, 2.0, 22 + mag * .35), 'scout rifle': (.50 - .002 * rate, 15, 40 + .1 * reach, 14, 0, 8, 2.1, 12 + mag / 12), 'pulse rifle': (.62 - .0022 * rate, 11, 26 + .1 * reach, 10, 0, 7, 2.0, 21 + mag / 10),
        'shotgun': (1.0 - .004 * rate, 0, 5 + .012 * reach, 1, 0, 99, 2.6, 4 + mag / 50), 'sniper': (1.1 - .004 * rate, 22, 60, 30, 0, 0, 2.8, 3 + mag / 40), 'fusion': (1.5 - .007 * charge, 6, 14 + .08 * reach, 4, round(33 - .13 * charge), 9, 2.6, 4 + mag / 30), 'sidearm': (.20, 0, 11 + .04 * reach, 5, 0, 8, 1.7, 9 + mag / 14),
        'rocket': (1.6, 11, 30, 15, 0, 99, 3.2, 1 + mag / 60), 'machine gun': (.3, 8, 22 + .05 * reach, 14, 32, 9, 4.0, 40)}[k]
    return [title(c), k, round(m), round(beat, 2), [round(near, 1), round(far, 1)], round(far + more, 1), hold, sights, {'rocket': 1.3, 'machine gun': 1.3, 'sniper': .8}.get(k, .65), round(slow * (1.2 - .004 * load), 2)]
def one_of(r, l, used, w=None):
    """One of them that nobody in this match has yet, as long as there is one."""
    free = [x for x in l if x not in used] or l; x = r.choices(free, [w(y) for y in free])[0] if w else r.choice(free); used.add(x); return x
def twins(c): n = re.sub(r'^Harrowed | \(Adept\)$', '', title(c)); return n
def person(n, cls, sub, style, r, used, sets, shades, seen, clans, tag):
    """One of them. used: what others of this match have already."""
    B, D = book(), pool(); P, S = D['items'], STYLES[style]; gear, nodes, seeds = {0: sub}, {}, {}; far = lambda c: dict(B[c]['stats']).get(14) or 50
    where = r.choices((0, 6, 7, 8), (45, 30, 10, 15))[0]                        # at most one exotic gun: in which place
    for pl, liked in ((6, S[2]), (7, S[3]), (8, (3, 2))):
        kind = r.choices(USABLE[pl], liked)[0]; l = [c for c in P[pl][cls] if KIND[B[c]['type']] == kind and twins(c) not in used]; e = [c for c in l if B[c]['rarity'] == 'exotic']; l = e if pl == where and e else [c for c in l if c not in e]
        c = gear[pl] = r.choices(l, [.3 + max(0, 1 - abs(far(x) / 100 - S[4])) for x in l])[0]; used.add(twins(c))
        on, q = roll(c, r, lambda x: (x.get('name') in GOOD) + r.random() * .8); nodes[c], seeds[c] = on, bytes(q).hex()
    kinds = {next(k for k, v in KIND.items() if v == KIND[B[gear[pl]]['type']]) for pl in GUNS}
    e = [(pl, c) for pl in UPPER for c in P[pl][cls] if sub in D['fits'].get(c, ()) and c not in used and (B[c]['name'] != 'No Backup Plans' or 'Shotgun' in kinds) and (B[c]['name'] != 'The Taikonaut' or 'Rocket Launcher' in kinds) and B[c]['name'] != 'Astrocyte Verse']      # Astrocyte is for Blink, which nobody here uses
    if e and r.random() < .75: pl, c = r.choice(e); gear[pl] = c; used.add(c)
    lone = len(gear) > 4; suit = r.choice(sets[cls]) if r.random() < .5 else {}
    for pl in (*UPPER, 5, 16, 11):
        if pl in gear: continue
        l = [c for c in P[pl][cls] if B[c]['rarity'] == 'legendary']; x = [c for c in P[pl][cls] if pl == 5 and B[c]['rarity'] == 'exotic' and not lone and c not in (3696, 3890, 4073)]      # those three are for levelling a subclass
        c = suit.get(str(pl)); gear[pl] = c if c in l and c not in used else r.choice(x) if x and r.random() < .3 else one_of(r, l, used); used.add(gear[pl])
    want = [r.uniform(.3, 1) for _ in range(3)]; have = [0, 0, 0]
    for pl in (*UPPER, 5, 11, 16):
        c = gear[pl]; best = None
        for _ in range(8):
            on, q = roll(c, r, lambda x: any(k in (x.get('name') or '') for k in kinds) * 2 + r.random()); v = tiers(c, pl, on, q)
            good = sum(w * min(300, a + b) for w, a, b in zip(want, have, v)) + 20 * sum(any(k in (x.get('name') or '') for k in kinds) for x in o.active(B[c], on, bytes(q)))
            if best is None or good > best[0]: best = good, on, q, v
        _, on, q, v = best; nodes[c], seeds[c] = on, bytes(q).hex(); have = [a + b for a, b in zip(have, v)]
    # The subclass: one node of each column. The jump stays the one the players learned their way with (a Blink would carry them off the edge), and what the exotic is for is on.
    on, must = list(o.starts(sub)), next((D['fits'][c][sub] for c in gear.values() if c in D['fits']), []); N = B[sub]['nodes']
    for g, l in groups(B[sub]).items():
        if len(l) < 2 or any((N[j]['steps'][0]['options'][0].get('name') or '') in ('Increased Control', 'Better Control', 'Focused Control') for j in l): continue
        k = r.choice([j for j in l if j in must] or l)
        for j in l: on[j] = '1' if j == k else '0'
    nodes[sub] = ''.join(on)
    name = called(random.Random(f'{tag}:{n} name'), seen, D['words'])      # dice of its own: a name that is taken somewhere changes nothing else
    seen.add(name.lower()); looks = D['looks']; gear.update({13: one_of(r, shades, used), 9: one_of(r, looks[9], used), 14: one_of(r, looks[14], used), 12: one_of(r, looks[12], used)})
    clan = r.choice(clans) if clans and r.random() < .2 else ('', '') if r.random() < .1 else clan_name(r); clans.append(clan) if clan[0] else None; nerve, wait = temper(style, r); s = o.SUBCLASSES[sub]
    guns = [gear[pl] for pl in GUNS]; return dict(name=name, clan=clan[0], tag=clan[1], cls=cls, sub=B[sub]['name'].lower(), style=style, guns=guns[:2], heavy=guns[2], nerve=nerve, wait=wait, stats=[round(v) for v in have],
        gear={str(k): v for k, v in sorted(gear.items())}, nodes={str(k): v for k, v in nodes.items()}, seeds={str(k): v for k, v in seeds.items()}, arms={str(c): gun(c, nodes[c], bytes.fromhex(seeds[c])) for c in guns}, face=faces.some(f'{tag}:{n}', cls), who=f'{style} with ' + ', '.join(title(c) for c in guns), match=tag)
def crowd(base, match, seats, taken=()):
    """Everybody for one match. seats: {copy: 0 Titan, 1 Hunter, 2 Warlock, or None to be drawn}; the class of a running copy cannot change. taken: names that sit somewhere still."""
    with open(os.path.join(o.HERE, 'data', 'roster.json'), encoding='utf-8') as h: b = json.load(h)
    D, tag = pool(), f'{base}:{match}'; used, seen, clans, out, rank = set(), {t.lower() for t in taken}, [], {}, {}; sets = [[s for s in b['sets'][str(c)].values() if all(v in D['items'][int(pl)][c] for pl, v in s.items())] for c in range(3)]; shades = [c for c in b['shaders'] if c <= LAST]
    r = random.Random(f'classes {tag}'); seats = dict(sorted(seats.items())); n = [sum(v == c for v in seats.values()) for c in range(3)]
    for k, v in seats.items():
        if v is None: c = seats[k] = min(range(3), key=lambda c: (n[c], r.random())); n[c] += 1
    turn = lambda what, l, m: random.Random(f'{what} {base} {m // len(l)}').sample(l, len(l))      # a shuffled round of all: nobody is the same twice running within it
    for i, (k, cls) in enumerate(seats.items()):
        r = random.Random(f'{tag}:{k}'); subs = sorted(c for c, v in o.SUBCLASSES.items() if v[1] == CLASS[cls]); j = rank[cls] = rank.get(cls, -1) + 1; m = match + j; sub = turn(f'sub {cls}', subs, match)[m % 3]
        style = turn('style', list(ORDER), match)[(match + i) % 5] if r.random() < .75 else r.choice(ORDER); out[k] = person(k, cls, sub, style, r, used, sets, shades, seen, clans, tag)
    return out
# Names are put together from words here and from syllables. Nobody's real one was looked at; that no real player happens to be called the same cannot be promised.
ADJ = 'amber,ashen,blunt,borrowed,bronze,careful,chilly,clumsy,copper,crooked,curious,dizzy,dusty,eager,early,electric,empty,faded,fearless,foggy,forgotten,frosty,gentle,gilded,grumpy,hasty,hidden,hollow,humble,idle,jolly,late,lazy,little,lonely,loud,lucky,mellow,midnight,mild,modest,muddy,narrow,nervous,noisy,odd,orbital,pale,patient,peculiar,polite,proud,purple,quick,quiet,rapid,reckless,restless,rusty,salty,second,secret,shy,silent,silver,sleepy,slow,smoky,solar,spare,stubborn,sudden,tidy,tiny,tired,uneven,unlucky,velvet,wandering,warm,wicked,wild,windy,wobbly,wooden,young'.split(',')
NOUN = 'acorn,anvil,atlas,badger,bagel,banjo,barrel,beacon,biscuit,blanket,bobcat,bottle,bramble,breeze,brick,bucket,cactus,candle,canyon,casket,cedar,cobra,comet,compass,cricket,crow,dagger,donut,ember,falcon,ferret,fiddle,flint,forge,fox,gecko,ginger,goose,gravel,hammer,harbor,hatchet,heron,hornet,iguana,jackal,kettle,kite,ladder,lantern,lemon,lizard,magpie,mammoth,maple,marble,meadow,mitten,moose,moth,muffin,needle,noodle,oak,onion,orchid,otter,owl,paddle,panda,parsnip,pebble,pepper,pickle,pigeon,pilot,pine,pirate,pretzel,puddle,quarry,rabbit,radish,raven,ribbon,river,rocket,saddle,sailor,scarf,shovel,signal,sparrow,spoon,squid,static,stone,sultan,teapot,thistle,thunder,ticket,toast,tundra,turnip,walnut,walrus,willow,winter,wizard,wombat,yeti,zephyr'.split(',')
VERB = 'reloads,naps,forgets,slides,jumps,waits,wanders,misses,respawns,blinks,snores,trips,drifts,returns,peeks'.split(',')
HEAD, MID, TAIL = 'b,br,c,d,dr,f,g,gr,h,j,k,kr,l,m,n,p,qu,r,s,sk,st,t,th,tr,v,w,y,z'.split(','), 'a,e,i,o,u,ai,ea,oo,y'.split(','), 'bb,ck,d,ff,l,lk,ll,m,n,nd,nk,r,rn,rr,sh,sk,st,t,x,zz'.split(',')
BAND = 'accident,alliance,assembly,brigade,bureau,choir,circus,club,collective,company,crew,division,embassy,guild,league,lodge,office,orchestra,outfit,parade,patrol,posse,rangers,society,squad,syndicate,union,workshop'.split(',')
BAD = re.compile(r'ass|cum|tit|nig|fag|sex|kkk|naz|rap|fuc|fuk|shi|cun|coc|cok|dic|dik|pus|slu|who|jew|gay|kik|pak|spi|chin|twat|wank|hoe|coon|goon|koo|poo|pis|anal|semen|hit', re.I)
def number(r): return r.choice((str(r.randint(2, 9)), str(r.randint(10, 99)), str(r.randint(100, 999)))).replace('69', '68').replace('88', '87').replace('14', '15').replace('666', '667').replace('420', '421')
def sound(r):
    while True:
        w = r.choice(HEAD) + r.choice(MID) + r.choice(TAIL) + (r.choice(MID) + r.choice(('', 'n', 'r', 's', 'x', 'l', 'th')) if r.random() < .75 else '')
        if len(w) > 3 and not BAD.search(w): return w
def called(r, seen, words):
    """A gamertag as the console allowed it: a letter first, then letters, digits and single spaces, at most 15. Never one of the game's own words: the shim changes a name wherever it stands alone in the memory (shim/src/rename.rs)."""
    while True:
        a, b, c = r.choice(ADJ), r.choice(NOUN), r.choice(NOUN); x = sound(r); t = r.choices((a.title() + b.title(), f'{a} {b}', f'{b.title()} {number(r)}', b + number(r), f'{b} {r.choice(VERB)}', x.title(), x.title() + number(r), f'{x.title()} {b.title()}', f'{r.choice(("the", "mr", "ms", "dr", "sir", "uncle", "aunt", "captain"))} {b}', b.title() + c.title(), f'{b} {r.choice(("dad", "enjoyer", "fan", "thief", "jr", "expert", "club"))}', f'no {b} today', a.upper() + number(r)),
            (16, 14, 5, 6, 8, 8, 8, 7, 7, 9, 6, 3, 3))[0]
        if 3 < len(t) <= 15 and t.lower() not in seen and t.lower() not in words and b != c: return t
def clan_name(r):
    """(name, tag): at most 26 and 4 letters."""
    while True:
        a, b, c = r.choice(ADJ).title(), r.choice(NOUN).title(), r.choice(BAND).title(); t = r.choice((f'{a} {b} {c}', f'{b} {c}', f'The {a} {c}', f'{c} Of The {b}')); w = [x for x in t.split() if x not in ('The', 'Of')]
        g = r.choice((''.join(x[0] for x in w), w[0][:4], w[-1][:4], re.sub('[aeiou]', '', w[0])[:4], re.sub('[aeiou]', '', w[-1])[:3])).upper()
        if len(t) <= 26 and 2 <= len(g) <= 4 and not BAD.search(g): return t, g
if __name__ == '__main__':
    a = sys.argv[1:]; l = [int(x) for x in next((x[7:] for x in a if x.startswith('COPIES=')), '2,3,4,5,6').split(',')]
    for k, p in crowd(a[0], int(a[1]), dict.fromkeys(l)).items(): print(f"{k}: {p['name']} [{p['tag']}] {p['clan']} | {p['sub']}, {p['style']}, {p['stats']} | " + ', '.join(title(p['gear'][x]) for x in '6 7 8 1 2 3 4 5 16 11 13 12 14'.split() if x in p['gear']))
