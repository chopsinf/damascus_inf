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
def person(n, cls, sub, style, r, used, sets, shades, seen, clans, tag, how=None, special=None, fit=None):
    """One of them. used: what others of this match have already. special: the kind of gun in that place, fit(name): may they be called that (crowd(need))."""
    B, D = book(), pool(); P, S = D['items'], STYLES[style]; gear, nodes, seeds = {0: sub}, {}, {}; far = lambda c: dict(B[c]['stats']).get(14) or 50
    where = r.choices((0, 6, 7, 8), (45, 30, 10, 15))[0]                        # at most one exotic gun: in which place
    for pl, liked in ((6, S[2]), (7, S[3]), (8, (3, 2))):
        kind = special if special and pl == 7 else r.choices(USABLE[pl], liked)[0]; l = [c for c in P[pl][cls] if KIND[B[c]['type']] == kind and twins(c) not in used]; e = [c for c in l if B[c]['rarity'] == 'exotic']; l = e if pl == where and e else [c for c in l if c not in e]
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
    name = called(random.Random(f'{tag}:{n} name'), seen, D['words'], how, fit)      # dice of its own: a name that is taken somewhere changes nothing else
    seen.add(name.lower()); looks = D['looks']; gear.update({13: one_of(r, shades, used), 9: one_of(r, looks[9], used), 14: one_of(r, looks[14], used), 12: one_of(r, looks[12], used)})
    clan = r.choice(clans) if clans and r.random() < .2 else ('', '') if r.random() < .1 else clan_name(r); clans.append(clan) if clan[0] else None; nerve, wait = temper(style, r); s = o.SUBCLASSES[sub]
    guns = [gear[pl] for pl in GUNS]; return dict(name=name, clan=clan[0], tag=clan[1], cls=cls, sub=B[sub]['name'].lower(), style=style, guns=guns[:2], heavy=guns[2], nerve=nerve, wait=wait, stats=[round(v) for v in have],
        gear={str(k): v for k, v in sorted(gear.items())}, nodes={str(k): v for k, v in nodes.items()}, seeds={str(k): v for k, v in seeds.items()}, arms={str(c): gun(c, nodes[c], bytes.fromhex(seeds[c])) for c in guns}, face=faces.some(f'{tag}:{n}', cls), who=f'{style} with ' + ', '.join(title(c) for c in guns), match=tag)
def apart(seats, r):
    """copy -> (style, kind of special): nobody of these has what another has."""
    for _ in range(200):
        o, used, styles = {}, set(), r.sample(ORDER, len(ORDER))
        for n in sorted(seats):
            for x in styles:
                w = [0 if k in used else v for k, v in zip(USABLE[7], STYLES[x][3])]
                if any(w): o[n] = x, r.choices(USABLE[7], w)[0]; used.add(o[n][1]); styles.remove(x); break
        if len(o) == len(seats): return o
    return {}      # more than there are kinds
def crowd(base, match, seats, taken=(), need=None):
    """Everybody for one match. seats: {copy: 0 Titan, 1 Hunter, 2 Warlock, or None to be drawn}; the class of a running copy cannot change. taken: names that sit somewhere still. need: {copy: (from, to)}, how good these have to be (squad.skill(), tools/bar.py): among them nobody has another's style or special."""
    with open(os.path.join(o.HERE, 'data', 'roster.json'), encoding='utf-8') as h: b = json.load(h)
    D, tag = pool(), f'{base}:{match}'; used, seen, clans, out, rank = set(), {t.lower() for t in taken}, [], {}, {}; sets = [[s for s in b['sets'][str(c)].values() if all(v in D['items'][int(pl)][c] for pl, v in s.items())] for c in range(3)]; shades = [c for c in b['shaders'] if c <= LAST]
    r = random.Random(f'classes {tag}'); seats = dict(sorted(seats.items())); n = [sum(v == c for v in seats.values()) for c in range(3)]
    for k, v in seats.items():
        if v is None: c = seats[k] = min(range(3), key=lambda c: (n[c], r.random())); n[c] += 1
    turn = lambda what, l, m: random.Random(f'{what} {base} {m // len(l)}').sample(l, len(l))      # a shuffled round of all: nobody is the same twice running within it
    kinds = deck(random.Random(f'names {tag}'), len(seats)); two = apart(need, random.Random(f'apart {tag}')) if need else {}
    for i, (k, cls) in enumerate(seats.items()):
        r = random.Random(f'{tag}:{k}'); subs = sorted(c for c, v in o.SUBCLASSES.items() if v[1] == CLASS[cls]); j = rank[cls] = rank.get(cls, -1) + 1; m = match + j; sub = turn(f'sub {cls}', subs, match)[m % 3]
        style = turn('style', list(ORDER), match)[(match + i) % 5] if r.random() < .75 else r.choice(ORDER); style, special = two.get(k, (style, None)); out[k] = person(k, cls, sub, style, r, used, sets, shades, seen, clans, tag, kinds[i], special, good(*need[k]) if need and k in need else None)
    return out
# Names as players of 2015 and 2016 had them (the user, 30 Dec 2026: no jokes, no "Team" or "Esports", "a lot of stuff was one word", deep lore, "not all the bots should wear the same theme"). Of 173 Call of Duty professionals of 2013 to 2016 three quarters wrote one plain word and 77 of 100 had six letters or fewer;
# people who wrote in Bungie's forum had longer ones, digits and spaces. The shares are our own judgement. Made up here; KNOWN keeps those of famous ones out. That nobody real happens to be called the same cannot be promised.
PLAIN = 'afterglow,alibi,amber,apnea,ashen,ashfall,aspen,atlas,autumn,backlit,balance,basalt,bishop,boreal,brindle,brisk,calyx,candid,canvas,carbon,chapter,cipher,cirrus,clover,coldsnap,comet,copper,crestfall,daybreak,decline,delay,detour,distant,divide,dormant,dovetail,downbeat,drywall,dusk,echo,eclipse,elapse,ember,exhale,fable,faded,falter,fathom,feint,ferro,fjord,flannel,flicker,focal,forfeit,fossil,fractal,freefall,frostline,fynn,glacier,glasswing,glint,graven,gravity,greylock,halflife,halogen,harbor,hazard,haze,hazel,hollow,hyde,hyphen,icarian,idle,idris,impulse,indigo,inertia,inkwell,ivory,jacket,jettison,journal,juno,kestrel,kilroy,kindle,kindred,lament,languid,lapse,latch,lately,legacy,limbo,linger,lowkey,lucent,lunar,lyric,margin,matte,mellow,memoir,method,midway,mirage,mistral,moment,mono,morrow,mosaic,motive,mural,muted,narrows,nectar,nemo,neutral,nimbus,noctis,nomadic,northbound,notice,notion,nulled,oaken,oath,oblique,offbeat,offset,opal,origin,osprey,outlier,outrun,overcast,ozone,pacing,paradox,parallax,parlay,patience,pattern,payphone,penumbra,phantom,pivot,placebo,placid,poet,polar,polaris,ponder,prism,quartz,quiet,quietus,quill,ransom,rarely,ravine,recall,redline,relapse,remain,reverb,reverie,ripple,rival,rivet,roan,rune,sable,saffron,salem,scarce,serif,settle,sever,shallow,sidewinder,silver,simmer,sincere,skyline,slate,slipstream,slumber,solace,sombre,spare,spiral,staccato,stagnant,standby,static,still,stoic,stray,strayed,streetlight,subtle,sundown,sway,syncro,tactic,tactile,tailwind,tempo,tender,tensor,theory,tidal,torn,trance,traverse,tremor,umber,undertow,unison,vacant,vague,vapor,velour,verity,verse,vesper,vinyl,visage,vista,vivid,void,wander,waning,whitlock,wilder,wither,yarrow,yonder,yuma,zenith,zephyr,zircon'.split(',')
MADE = 'aeson,ailen,akero,ambyr,arcturo,ardin,astrix,aurix,avelin,azuren,balto,bexley,bravin,cadenz,cavell,corvin,corvo,cryden,cygnal,dahlen,dalso,delvin,demiro,druvo,dusken,elixr,elvar,emrys,enzed,ephex,erisen,farrow,fennic,finch,galen,gavro,gravo,hadrix,halden,halvo,harken,hexley,ilvo,iridian,isen,ivarr,jorvik,kaelen,keir,kesto,kovar,kyren,leif,lerrin,leto,linden,lumis,malrik,marlo,marlowe,moxen,myro,naoki,nerik,neroli,nexen,nuvo,nyle,orrin,orvin,oryn,ossen,perrin,praxen,relvy,renko,rhyne,rhys,selwyn,senko,solvo,stylo,sylas,talven,tamsin,tarn,tavik,theron,tovin,tresk,tyrell,valen,vanto,vash,vexen,wrenn,yarrow,zael,zander,zelm'.split(',')
NAMES = 'amir,anselm,austin,bennett,brennan,calder,caleb,callumn,carver,connor,dawson,deckard,dominik,duarte,dylan,elliot,ellis,ethan,evander,felix,ferreira,fletcher,garrison,gavin,gideon,grant,grisham,harlan,hayes,henrik,hollis,holloway,isaac,jensen,jonah,jordan,julian,kasimir,kasper,keaton,keller,kovacs,kowalski,lachlan,langley,larkin,larsen,lindqvist,locke,lowry,lucas,maddox,marcus,mason,mateo,mercer,merrick,miles,milo,moreau,myles,nico,niles,noah,novak,odell,okafor,oscar,palmer,parker,petrov,porter,quinn,reid,remy,rhett,ridley,rossi,rowan,santoro,sawyer,silas,silva,simon,soren,spencer,sutton,teddy,theo,thorne,tommy,torben,trent,tristan,tyler,varga,vaughn,walker,weber,wes,wexley,wyatt,xander,yorick,zach'.split(',')
TWO = 'Late Summer,PaperCut,Cold Tea,Low Tide,Slow Hands,NightBus,Left Lane,Far Shore,Dry Ice,BackRow,Soft Reset,Quiet Room,Blue Hour,Half Asleep,Dead Air,Long Weekend,Red Eye,FirstSnow,Bad Signal,Side Street,Clean Slate,Warm Static,Last Bus,EastWing,Loose Change,Good Grief,Open Mic,Thin Air,NoContext,Deep End,Paper Moon,Cold Front,Long Shadow,Last Light,NorthWind,Empty Seat,Glass Floor,Hard Pass,Quick Exit,Late Checkout,Second Look,Paper Trail,Side Quest,Low Battery,LastRound,Night Swim,Early Exit,Common Ground,SlowBurn,Plan B,Better Days,Faint Praise,Closed Doors,Room Tone,Lost Luggage,Still Life,NoSignal,Flat White,Wet Paint,LongExposure,Black Coffee'.split(',')
CALM = 'linen,cedar,oatmeal,teacup,plum,saffron,clementine,juniper,gravel,porch,lantern,raincoat,sesame,pebble,maple,cardigan,almond,ferns,orchard,sundial,heron,fig,ginger,marble,velvet,thistle,biscuit,moss,apricot,wicker,birch,paprika'.split(',')
FOREIGN = 'Kaze,Hikari,Yoru,Sabaku,Ombre,Lueur,Brume,Velours,Orage,Lejos,Sombra,Ceniza,Luz,Ruhig,Nebel,Funke,Morgen,Stille,Tystnad,Regn,Skog,Vinter,Lumen,Umbra,Ignis,Noctis,Vento,Cenere,Alba,Niebla,Hiver'.split(',')
BRAND = 'Avelle,Corsano,Montane,Velaro,Aurelis,Solenne,Varenne,Lumiere,Cavalla,Novelle,Ardenne,Verano,Belmonte,Calisto,Sorelle,Levanto,Marquis,Atelier,Monaco,Riviera,Alcove,Serif,Vantone,Palermo,Encore'.split(',')
FRIEND = 'CoastalDan,Harbor Mike,NorthsideJay,RustyGate77,Coach Dave,SundayDriver,TallPaul22,Old Man Ross,CanadianBen,Weekend Will,Mountain Joe,Midwest Matt,RiverRat19,ChicagoTom,MrMayor33,TexasPete5,Farmer Phil,Jumpshot23,NightShiftNed'.split(',')
LORE = 'Aiat,Akka,Ammonite,Andal,Aurash,Auryx,Azzir,Bamberga,Brask,Carrhae,Carybdis,Chioma,Cybele,Dakaua,Dredgen,Dwindler,Eir,Eriana,Fenrir Heart,Fundament,Gensym,Illyn,Irxis,Jaren,Jolder,Kabr,Kaharn,Krughor,Loki Crown,Malahayati,Mihaylova,Nicha,Osmium,Pahanin,Palamon,Praedyth,Pujari,Qiao,Quria,Radegast,Rezyl,Sai Mota,Sathona,Sekrion,Silent Veles,Silimar,Skorri,Stormjoy,Sundaresh,Syzygy,Taishibethi,Taox,Tarlowe,Titanomachy,Toland,Ulan Tan,Voluspa,Vorlog,Wei Ning,Xi Ro,Yuga,Yuga Sundown'.split(',')      # out of the Grimoire of Destiny 1, each spelled as it stands there
SOUND = 'b,br,c,d,dr,f,g,h,j,k,kr,l,m,n,p,r,s,st,t,tr,v,z'.split(','), 'a,e,i,o,u,ae,y'.split(','), 'l,ll,n,r,s,v,x,d,lv,nd,rk,rv,st,sk,m,nn'.split(','), 'a,an,en,er,ex,ic,in,is,o,on,or,us,yn'.split(',')
KNOWN = set('00 nation,1 to l,100 thieves,1win,3 to e,3sup enterprises,4 to a,5 to s,7 to t. take only,9ine,9z team,abezy,accuracy,ace,aceu,aches,acidian,active,adapt,adren,adz,aeter,ago esports,agony,ahl,aleksib,alex,alfajer,ali-a,allegiance,allen,allu,amanek,ambush,and also after 0 to o,ant,anticity,apathy,apeks,apex,apg,approx,aqua,archi,arcitys,arekkz,aries,armada,arteezy,artic,aspas,assault,astralis,asuna,atk,attach,atzo,autimatic,automatic reload,avangar,avant gaming,ave,avenger,aware gaming,ax1le,axis,azafolk,azk,aztecross,azzi,b1t,bacabec,bad news bears,bad news eagles,bail,bald,bance,banks,barker,batchford,batmayne,baxter,believe the hype,benjiiiik,benno,benson,bestman,big,big tymer,bigtymer,bisu,bit,bjergsen,black ops,blackjack,blackjak,blame truth,blametruth,blaqkrow,blaziken,blessious,blfire,blizzard,boaster,bobby,boltz,bonfire,boo,boombl4,boreal esports,braaain,brake,bravado gaming,brax,brehze,broken,broky,broman,bubu dubu,bugha,buk 20,buk 57,bullet,bungie,burns,buster,butt3rz,buzzo,byali,byf,c6,cadian,cajunb,call of duty,calm,cammycakes,caps,carbon,carn,ceh9,cellium,censor,censored,cerq,chalkie,chaos esports club,charionna,checksix gaming,chef-koch,cherry,chiefs esports club,chig,chilean,chino,chovy,chrisj,chronic lies,chronicle,cizzorz,clan complete,clan redeem,classic,clayster,clipz,clix,cloakzy,cloud,cloud 9,cloud9,clutch,cmg,cody,cogu,coldzera,colechan,colt,commonly,compare without capitals,complexity gaming,conquest,conspiracy,contra,copenhagen flames,counter,courage,couragejd,cozmo,cpt anarchy,cr4zy,crashies,cratos,creepeazy,criis,crimsix,crowder,curse,cxlii,cyx,dads of destiny,daigo,dakotaz,damage,danoxide,danyknight,dare,dark,darkscorpion,darth,dashy,dastroyed,datto,dattowatto,dazed,deadzone,dean,dedo,deej,deft,defy,delpan,demon,demon d,dendi,denial,denial esports,dennis,denz,derke,desire,destin,destiny,destiny tracker,detach,dev1ce,device,diabolic,dignitas,dizzy,dje the king,dmg04,dominator,donut,doodle,dosia,doublelift,dpj,dqvee,dr disrespect,dragoniak,draven,drdisrespect,dream team,drewsky,drift,drlupo,dsn,dualitat,duel,dupreeh,dylan envoy,dynamo eclot,dynasty,dyrus,dysmo,earthroot gaming,echo fox,eco,ecstatic,edward,ehroar,ekuegan,el town,elamite,electronic,element,elevate,elige,elioh,elumnite,eminence,emonkeyz,empire,enable,ence,endpoint,endura,enigma6,enigma6 group,entropiq,envoy,envy,envyus,epsilon esports,era,era eternity,esoterickk,esports,eternal fire,ethan,eunited,evil,ex6tenz,excel esports,excelsior,excite,exertus esports,exib,exile,exile5,extra salt,f0rest,fable esports,faccento,face,factor,faker,fakie,falcated,fallen,fallout plays,fantasy,fariko,fariko impact,fatal ambition,fate,faze,faze clan,faze rain,fear,fearitself,fears,felo,felps,fer,fiddyownsu,fifflaren,fighta,final boss,fisker,fl1t,flamesword,flamie,flash,flatra,flipsid3 tactics,flipside,flusha,flux,fnatic,fnx,fonzi,forest,formal,forze esports,foulacy,fragxr,freakazoid,friberg,friis,frod,frostbolt,frosty,frozen,furia,fuse,fusion,fuzion,fwiz,fyrr73,g2 esports,gabriel,galindez,gambit,gambit esports,game,gamebattles,gamerlegion,gamers first,gaming,gandhi,gen.g esports,general,geniuses,gernaderjake,get right,getright,gh057ayame,ghost,ghost ayame,ghostayame,ghosts619,giants gaming,gigz,gilkey,gizmo,gla1ve,gladd,gob b,godsent,golden,golden modem squad,goldenboy,goodfornothing,goofy,goonjar,gore,gosu,gotaga,gothalion,grayhound gaming,grubby,gspot,guardian,gucci,gunless,gunny629,gunshy,gux,guydra,h2k,h3cz,hali,hally,halo,hankey,happy,harts,havok,havu gaming,hawqehh,heaton,hector,heeziaaa,heinz,hel1,hellraisers,heretics,heroic,hewy,hiko,hitch,hobbit,hokum,holcar,hollers,holtzmann,hooch,hooxi,hopey,houndish,housecat,hpx,hslightking,huhdle,huk,huke,hungrybox,hunter,hunter jjx,huntsmen,hutch,hydra,hyspe,hysteria,ibuypower,icons,idra,ifrostbolt,igamespot,ihearne,ijustine,illey,illskill,illuminar gaming,imaqtpie,immortals,impact,imperial esports,infinity,ins,insight,instinct,interz,invictus gaming,invigorate,ishtar collective,iskatuu,isurus gaming,itwasluck,ivy,jackz,jaedong,jame,jankos,jawz,jaxen,jerax,jev,jimbo,jinx,jk7,jkap,jks,joee,john,johnny r.,joshh,jungle,junior,jurd,justus,jw,k0nfig,k23,kade,kaliber,kapio,karma,karrigan,kay,kenny,kennys,khrystal,kidd,killa,killern,killerpie,kimbo,kinggothalion,kinguin,kioshima,kitty,kjaerbye,kjhovey,kotaku,krimz,krnage,ksi,kuben,kuroky,lacefield,lazarus,ldlc,leffen,legal,legend,legendjrg,legion,legit,lekr0,less,lethul,leverage,lex,lgend,linkzy,lirik,llamagod,logic gaming,london,loony,loord,lowkin,lrazor,lucid,lufekzion,luke smith,lumi,luminosity,luminosity gaming,lunchbox,lunny,lupo,luq,lurppis,lux gaming,lxt,m0nesy,mack,macka,mackeo,mad lions,mad max,madcat,madmax,magisk,malls,mang0,mango,maniac,markeloff,markyb,maru,marved,maven,maxxie,mayhem,mazer gaming,mboze,mcgavin,mech,mehdax,mein-mmo,melloz,melo,mentality esports,merk,mesa sean,mesasean,method,methodz,mew2king,mibr,midnite,mikk,mikwen,millenium,mimic,mindfreak,miracle,mirx,misaa,misfits,miyagi,mje,mkleo,mlg,mobius,mochila,mock-it esports,moddii,moderntryhard,mongraal,moniz,monkey,monte,moon,moose,moreconsole,mose,moto,mou,mousesports,mouz,movistar riders,mr elusive,mrownage,mruiz,mtashed,muddawg,murfman,musa,mutineers,mvp,mynameisbyf,mystk,myth,myztro gaming,n0thing,naded,nadeshot,naf,nafany,nagafen,nai,naikon,nak,nameless,nasu,national team,nats,natus vincere,navi,nbk,neighbor,nemassist,nemiga gaming,neo,neptune,neslo,nexa,nexus,nfinite,niall,nick mercs,nickmercs,nigma galaxy,niko,nimble,ninja,ninjas in pyjamas,nip,nitr0,nkuch,noble esports,nocturnalkernal,nolson,north,notail,nothing,noxide,nrg,nv,obey,obey alliance,octane,og,ogre1,ogre2,ola,olofmeister,on3,optic,optic gaming,opticj,order,oskar,osmium order,outlaws,outsiders,overshield,owl sector,pacman,pacmayne,pact,pain gaming,pamaj,pan,pancada,parasite,pashabiceps,peatie,penguin,penta sports,perfecto,perkz,phaze,phil,phizzurp,phlux,pioneers,pistol,pistola,pittsburgh knights,planet destiny,pluto,poon,potti,pred,predevonator,prestinni,prevail,priestahh,primeguard,pro,professorbroman,pronax,proofy,prophecy,prototype,prplxd,puckett,pulse gaming,punishr,punk,puppey,pyrocy,pyth,qikert,qristola,quad,quantic,qwiker,rain,ramblinnn,rambo,ramby,ramirez,rammyy,ranbow,rated,ray,rayne,rbg esports,reaction,realize,realkraftyy,rebelize,red,red alert,red reserve,redeem,reedy,reign,rekkles,remy,renegade,renegades,replays,reps,resistance,respectful,revan,rez,rick kackis,ricky,riotz,ripper,rise,rise nation,riskin,rival,riven,rizzo,robban,robbie b,robz,rogue,roman,roman r.,romjke,ronin esports,rookie,ropz,roy,royal 2,royal ravens,royal2,royalty,rpk,ruler,rush,russian,ryanoob,s1lent shot,s1mple,saadhak,sabinater,sacy,sadpanda,sage esports,saints,saiyan,sakula,sally,sammy,samurai,santana,savage,saw,saynotorage,scrap,scrubtwista,scump,seananners,seangares,seduce,selfless,semphis,sender,sensei,sentinels,septiq,sergio,serral,seth,sh1ro,shaguar,shane,sharks esports,sharp,shazam,she snaps,shele,shesnaps,shock,shockwav3,shockz,shook,shooter,shotzzy,showmaker,shox,shroud,silent,silly,silverson,simp,simple,simplicity esports,sinatraa,sinners esports,sir dimetrious,sjuush,sk,sk gaming,skade,skadoodle,skrapz,slacked,slasher,slayerage,slg,slim,slumber,smithzz,smoltz,snajdan,snakebite,snakey,snappi,snax,sneaky,snip3down,snip3drone,snipedown,snoop,soar,solar,soldier187,solo,sonicfox,soviet,space soldiers,spacely,spaces and signs,spark,spartan,spawn,speed,spinx,splyce,spratt,sprout,stainville,stanislaw,starix,starz,status quo,stavn,steel,stellur,stewie,stewie2k,storm,str8 rippin,str8 sick,strictly business,strongside,studyy,styko,subliners,sumail,summit,summit1g,sundance,sunde,sunman,sunnyb,supremacy,suspector,swag,swanny,sweatcicle,swift kill,swiftazor,swiftor,swifty,symfuhny,syndicate,synergy,sypher,sypherpk,tabsen,taco,tainted minds,tapping buttons,tarik,taz,tcm,tcm gaming,team,team alternate,team chaotic,team curse,team envy,team immunity,team infused,team kaliber,team ldlc.com,team liquid,team mantra,team naventic,team one,team orbit,team reciprocity,team saw,team singularity,team spirit,team vitality,teawrex,teepee,teeqo,tefty,tejbz,temp,temperrr,tempo storm,tentpole,tenz,termi,teses,tfue,the gosu crew,the imperial,the osmium order,thelegendhimself,theory,thesyndicateproject,theteawrex,threat,timeliestbrute,timthetatman,tipsy,titan,titan esports,tixo,tizoxic,tjhaly,tk,tmartn,tmartn2,tojor,tokido,tommey,topson,totz,tox gaming,toxin,tr1p,trace,tricked,trident esports,triggers down,triplewreck,tripppey,trippy,truevanguard,tsm,tsquared,tufoxy,tupac,tusk,twistzz,twylight,tylenul,tyler1,tyloo,typical gamer,typicalgamer,ultra,umg,unite,unite gaming,unknown player,unknownplayer03,uprising,urban,valde,valiant,vanguard,vanquish,vash,vega squadron,vegetto,verhulst,verygames,vesslan,vexed,vexed gaming,vici gaming,victor,victory x,vikkstar,vikkstar123,virtus,virtus.pro,vitality,volcano,voltage,vortex,vp,vsauce,waldox,wallah,walle,walshy,wardell,warden,wartek,watson,whea7s,whimp,whiteboy7thst,wingsofredemption,wizards,wonka,woody,woodysgamertag,wunder,xantares,xek,xeqtr,xhoundishx,xizt,xjawz,xtrem1st,xxx,xyp9x,yasuo,yay,yekindar,youtubers and casters,yungcity,zain,zayrox,zed,zer0,zerkil,zero,zeroo,zet,zeus,zeuss,zicknex,zkmushroom,zonic,zoomaa,zydar,zylewr,zyos,zywoo'.split(','))
BAD = re.compile(r'ass|cum|tit(?!an)|nig(?!ht)|fag|sex|kkk|naz|rap|fuc|fuk|shi(?!ft)|cun|coc|cok|dic|dik|pus|slu|who|jew|gay|kik|pak|spi(?!n)|chin|twat|wank|hoe|coon|goon|koo|poo|pis|anal|semen|hit(?!l|e)|rex(?=on)|dyk|kum', re.I)
DECK = dict(plain=22, changed=15, made=12, two=9, name=10, front=7, letter=5, lore=7, calm=5, foreign=4, brand=2, friend=4, odd=2, spaced=1)      # so many of 100 people; a match draws from a shuffled deck, so a lobby never wears one kind
ONCE = dict(letter=1, lore=2, friend=2, odd=1, spaced=1, foreign=1, brand=1, calm=2)      # the most of it in one match; three of any other
def deck(r, many):
    """The kinds of name for one match."""
    l, n = [], {}
    while len(l) < many:
        d = [k for k, v in DECK.items() for _ in range(v)]; r.shuffle(d)
        for k in d:
            if len(l) < many and n.get(k, 0) < ONCE.get(k, 3) * (1 + len(l) // 12): l.append(k); n[k] = n.get(k, 0) + 1
    return l
def sound(r): a, b, c, d = SOUND; return r.choice(a) + r.choice(b) + r.choice(c) + r.choice(d)
def changed(r, w):
    """One thing changed, never two: the end doubled, a vowel gone, a letter that sounds alike, a loose z at the end; seldom a digit."""
    can = [w + w[-1]] if w[-1] not in 'aeiouyxw' and w[-1] != w[-2] else []
    can += [w[:m.start()] + w[m.end():] for m in re.finditer(r'(?<=[^aeiou])[aeiou](?=[^aeiou]$)|(?<=[^aeiou])e(?=[^aeiou][^aeiou]$)', w)] + [w.replace(a, b, 1) for a, b in (('c', 'k'), ('i', 'y'), ('ph', 'f'), ('f', 'ph'), ('ck', 'k')) if a in w[:-1] and not (a == 'c' and re.search('c[eiyhk]', w))]
    if r.random() < .12: can = [w[0] + w[1:].replace(a, b, 1) for a, b in (('o', '0'), ('e', '3')) if a in w[1:]] or can
    return r.choice(can or [w + 'z'])
def case(r, t):
    if t != t.lower() or ' ' in t: return t if r.random() < .8 else t.lower()
    return r.choices((t.title(), t, t.upper()), (62, 34, 4 if len(t) < 6 else 0))[0]
def one(r, kind):
    base = lambda: r.choice(r.choices((PLAIN, MADE, NAMES), (5, 3, 3))[0])
    if kind == 'plain': return case(r, r.choice(PLAIN))
    if kind == 'changed': return case(r, changed(r, r.choice(r.choices((PLAIN, NAMES), (5, 1))[0])))
    if kind == 'made': return case(r, r.choice(MADE) if r.random() < .5 else sound(r))
    if kind == 'two': return case(r, r.choice(TWO))
    if kind == 'name': n = r.choice(NAMES); return r.choices((case(r, n), n.title() + ' ' + r.choice('BCDJKLMRSTVW'), case(r, n + n[-1]) if n[-1] not in 'aeiouy' else case(r, n)), (70, 15, 15))[0]
    if kind == 'front': return r.choices(('Its', 'Im', 'Not', 'Just', 'Oh', 'Mr', 'Only', 'Hey'), (6, 4, 4, 3, 2, 2, 1, 1))[0] + r.choice((' ', ' ', '')) + base().title()
    if kind == 'letter': b = base().title(); return r.choices((lambda: 'i' + b, lambda: 'v' + b, lambda: 'z' + b, lambda: 'x' + b, lambda: b + r.choice(('7', '9', '11', '21', '23'))), (3, 4, 3, 2, 3))[0]()
    if kind == 'lore': n = r.choice(LORE); return r.choices((lambda: n, lambda: n.lower(), lambda: 'Its ' + n, lambda: changed(r, n.lower()).title()), (62, 18, 8, 12))[0]()
    if kind == 'odd': w = r.choice(PLAIN); return r.choice((w[0].upper() + w[1:-1] + w[-1].upper(), w[0] + w[1:].upper(), ''.join(c.upper() if i % 2 == 0 else c for i, c in enumerate(w))))
    if kind == 'spaced': return ' '.join(r.choice([w for w in (*PLAIN, *NAMES, *MADE) if 4 <= len(w) <= 6]).upper())
    return case(r, r.choice(dict(calm=CALM, foreign=FOREIGN, brand=BRAND, friend=FRIEND)[kind])) if kind != 'calm' else r.choice(CALM)
def good(a, b): import squad; return lambda t: a <= squad.skill(dict(name=t)) <= b
def called(r, seen, words, kind=None, fit=None):
    """A gamertag as the console allowed it: a letter first, then letters, digits and single spaces, 4 to 15 of them. Never one of the game's own words: the shim changes a name wherever it stands alone in the memory (shim/src/rename.rs)."""
    k = kind or r.choices(list(DECK), list(DECK.values()))[0]; tries = 0
    while True:
        t = one(r, k); tries += 1
        if tries > (400 if fit else 60): k = 'made'
        low = t.lower(); tight = low.replace(' ', ''); flat = tight.replace('0', 'o').replace('3', 'e'); core = re.sub(r'^[ixzv](?=[A-Z])|[\dxz]+$', '', t).lower()
        if 4 <= len(t) <= 15 and re.fullmatch(r'[A-Za-z][A-Za-z0-9]*( [A-Za-z0-9]+)*', t) and not re.search(r'(.)\1\1|[^aeiouy\d]{5}', flat) and not {low, tight, flat, core} & (KNOWN | words) and low not in seen and not BAD.search(flat) and (not fit or fit(t)): return t
CLANS = "Vow|VOW,Resolve|RSLV,Tenor|TNR,Austere|AUST,Relent|RLNT,Covet|CVT,Hollow|HLW,Sever|SVR,Lyric|LYRC,Rook|ROOK,Abide|ABDE,Candor|CNDR,Vantage|VNTG,Solstice|SOL,Atone|ATNE,Tenet|TNT,Mirage|MRG,Poise|POIS,HaZe|HaZe,LyriK|LyK,ReVeL|RVL,Klarity|KLR,AuRa|AuRa,eXhale|eXh,Nxva|NXVA,KaDence|KDC,Evoke|EvK,SoLace|SLC,Verano|VRN,Kairo|KAI,Novus|NOV,Altera|ALT,Orison|ORSN,Vesper|VSPR,Lumenis|LMN,Aether|ATHR,Corvane|CRV,Solari|SLRI,Meridia|MRDA,Black Harbor|BH,North Shore|NSHR,Red Letter|RL,West End|WE,Grey Area|GREY,Ninth Hour|9HR,Blue Monday|BLUM,White Noise|WN,Second Wind|2ND,Zero Hour|0HR,No Comment|NC,Nothing Personal|NP,Same Time Sunday|SAME,Last Two|L2,Mercy Rule|MRCY,On Tilt|TILT,Osmium Court|OSMC,Helium Drinkers|HD,Gift Mast|GIFT,Syzygy|SYZ,Palamon|PLMN,Holborn's Host|HOST,Praxic Fire|PRXC,Six Fronts|VI,Burning Lake|LAKE,False Tidings|FT,Silent Fang|FANG,Carrhae White|CW,Yuga Sundown|YUGA,House of Rain|RAIN,Blade Transform|BT,Titanomachy|TTNM,Deep Stone|DSC,Ammonite|AMMO,Dwindler's Ridge|DR,Sol Divisive|SD,RVN|RVN,KTO|KTO,NTH|NTH,OBV|OBV,VRS|VRS,The Night Shift|NITE,The Regulars|REGS,Second Shift|2S,The Back Nine|NINE,Old Habits|OLD,The Usual|USL,After Hours|AFTR,Sunday League|SUN,Halcyon|HLCY,Vanta|VNTA,Obsidian|OBS,Afterimage|AFT,Nocturne|NCTN,Meridian|MRDN,Parallel|PRLL,Overtime|OT,Northgate|NRTH,Monolith|MNLT,Mosaic|MSC,Polaris|PLRS,Redshift|RSFT,Reverence|RVR,Undertow|UTOW,Zenith|ZEN,Kestrel|KSTL,Lynx|LYNX,Everest|EVST,Daybreak|DAY,Contour|CNTR,Cascade|CSCD,Caldera|CLDR,Borealis|BRLS,Blackline|BLK,Arclight|ARC,Apogee|APG,Altair|ALTR,Ardent|ARD,Bravura|BRV,Monsoon|MNSN,Outrun|OUT,Sable|SBL,Spectra|SPCT,Vertex|VTX,Vigil|VGL,Kinetic|KNTC,Epoch|EPCH,Encore|ENCR,Tempest|TMPS,Lumen|LUMN,Books of Sorrow|BOS,Sword Logic|SWRD,Tablets of Ruin|RUIN,Taishibethi|TSHB,High War|HWAR,Harmonious Flotilla|HFLT,Great Hunt|HUNT".split(',')
def orgs():
    """Every clan there is, [(name, tag)]: each has one name and one tag, always the same."""
    return [tuple(x.rsplit('|', 1)) for x in CLANS]
def clan_name(r):
    """(name, tag): at most 26 and 4 letters."""
    return r.choice(orgs())
if __name__ == '__main__':
    a = sys.argv[1:]; l = [int(x) for x in next((x[7:] for x in a if x.startswith('COPIES=')), '2,3,4,5,6').split(',')]
    for k, p in crowd(a[0], int(a[1]), dict.fromkeys(l)).items(): print(f"{k}: {p['name']} [{p['tag']}] {p['clan']} | {p['sub']}, {p['style']}, {p['stats']} | " + ', '.join(title(p['gear'][x]) for x in '6 7 8 1 2 3 4 5 16 11 13 12 14'.split() if x in p['gear']))
