# SPDX-License-Identifier: GPL-2.0-or-later
"""Three characters for a second PC, each with an outfit, guns and a subclass of its own, and a second set in the bag. starter.py ACCOUNT.json : gives them to that account (settings and which one is active stay).
What is worn must be owned too (`own`): the server drops the rest, and what then shows is the kit's Titan armour on everybody (found 25 Dec 2026)."""
import sys, os, json; R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path[:0] = [os.path.join(R, 'tools'), os.path.join(R, 'server')]; import roster
#          subclass       worn                    second set           guns worn           guns in the bag        shader, ship (places in the lists)
WHO = (('sunbreaker', 'Iron Regalia', "Queen's Guard", (6375, 6314, 6323), (5077, 5122, 5263, 6311), 5, 33),
       ('nightstalker', 'Raku Vindicator', 'Vermilion Stripe 1.0', (5078, 5263, 7366), (6322, 5269, 6314, 6323), 17, 71),
       ('sunsinger', 'Talion Grace', 'Astrolord', (5043, 5086, 5084), (6313, 5085, 2156, 5268), 30, 104))
OTHER = {'sunbreaker': (710, 711), 'nightstalker': (709, 708), 'sunsinger': (713, 4326)}
ARTIFACT = {'nightstalker': 4263, 'sunsinger': 4300}, 'ffff020000000000'      # Hezen Totem, Sisyphus Project, with the roll of the kit's Wings of Apris-Fol: that one is a Titan's, and until 31 Dec 2026 both wore it
def slots(raw, flags, first, old=()):
    """old: the slots that were there; what the game has saved of them (`state`: the notices of 2016 are read) goes on."""
    b = json.load(open(os.path.join(R, 'server/data/roster.json'), encoding='utf-8')); t = {int(x[0]): int(x[2]) for x in (l.split('\t') for l in open(os.path.join(R, 'server/data/items.tsv'), encoding='utf-8')) if x[0].isdigit()}; out = []
    for i, (sub, worn, spare, guns, bag, shade, ship) in enumerate(WHO):
        s = b['subclasses'][sub]; c = str(s['cls']); g = {0: s['item'], **{int(k): v for k, v in {**b['gear'][c], **b['sets'][c][worn]}.items()}, 13: b['shaders'][shade], 9: b['ships'][ship]}
        for x in guns: assert t[x] in (6, 7, 8), x; g[t[x]] = x
        assert len({t[x] for x in guns}) == 3, guns; own = list(dict.fromkeys([*g.values(), *b['sets'][c][spare].values(), *bag, *OTHER[sub]])); a = ARTIFACT[0].get(sub); a and (g.update({16: a}), own.append(a))
        out.append(dict(id=first + i, character=roster.identity(bytes.fromhex(raw), s['cls']).hex(), gear={str(k): v for k, v in sorted(g.items())}, nodes={}, flags=flags, own=own, **({'seeds': {str(a): ARTIFACT[1]}} if a else {})))
    for n, h in zip(out, old): n.update({'state': h['state']} if h.get('state') else {})
    return out
def blank(base):
    """An account without a character: the game then opens with its own character creation, and the server hands out the first outfits (server/objects.py outfit)."""
    return dict(character='', gear={}, nodes={}, flags=[], own=[], settings=base['settings'], active=0, slots=[])
if __name__ == '__main__':
    a = json.load(open(sys.argv[1], encoding='utf-8')); n = a.get('active', 0); a['slots'] = slots(a['slots'][0]['character'], a['slots'][0]['flags'], int(a['slots'][0]['id']), a['slots']); a.update({k: a['slots'][n][k] for k in ('character', 'gear', 'nodes', 'flags', 'own')}); json.dump(a, open(sys.argv[1], 'w', encoding='utf-8'), indent=1)
