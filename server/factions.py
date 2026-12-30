# SPDX-License-Identifier: GPL-2.0-or-later
"""factions.py: Dead Orbit, Future War Cult and New Monarchy (D1_SOCIAL=1 with D1_ESTATE=1): one supports one of them, may change sides once a week, and gives them materials for reputation.
Out of the game's tables: the badge is sold as the answer to a question; the first costs Glimmer, a change costs the old badge; three flags, one for each, keep one from another badge until the week is over; the badge itself raises the flag their goods and donations ask for (the game does that). The card: supporters gain reputation there whenever they earn the Vanguard's or the Crucible's.
How much that is the game does not say, so SHARE is off. What a donation is worth was the real servers' affair too: WORTH, each number with whom it is from.
Somebody whose stack has no end here gives nothing away with it: no reputation for that."""
import time
import orders, resets
SIDES = {135: (13, 4946, 4810, (4, 6)), 136: (14, 4947, 4811, (4, 9)), 137: (15, 4948, 4812, (4, 6))}      # whose reputation: (vendor, badge, the flag "chosen this week", the questions that sell the badge)
BADGES = {b: t for t, (_, b, _, _) in SIDES.items()}; VENDOR = {v: t for t, (v, _, _, _) in SIDES.items()}; ROWS = range(134, 143)      # among the missions, behind the Trials Passage
SHARE = None      # of the Vanguard's or the Crucible's reputation, for the faction as well: (part, of). None: nothing. A players' guide of August 2016 (guidescroll.com, "Destiny Intensive Reputation Guide") has a won match at 108 and 54, a lost one at 90 and 45: that would be (1, 2)
WEB, STAND_IN = "Project Tiger, from the web", "Project Tiger, their stand-in"      # server/config/reputation-rules.yaml, GPL-2.0-or-later
WORTH = (      # reputation, for which contents, whose number, what it is
    (25, (4746, 4758, 4768), WEB, "one Heavy Ammo Synthesis"), (25, (4747, 4759, 4769), WEB, "four Special Ammo Syntheses"), (100, (4753, 4765, 4775), WEB, "five Motes of Light"),
    (50, (4754, 4766, 4776), WEB, "25 armor materials"), (50, (4755, 4767, 4777), WEB, "25 Weapon Parts"),
    (50, (4748, 4760, 4770), STAND_IN, "25 Spinmetal"), (50, (4749, 4761, 4771), STAND_IN, "25 Wormspore"), (50, (4750, 4762, 4772), STAND_IN, "25 Relic Iron"), (50, (4751, 4763, 4773), STAND_IN, "25 Helium Filaments"), (50, (4752, 4764, 4774), STAND_IN, "25 Spirit Bloom"),
    (250, ("field test",), WEB, "a test weapon of the Gunsmith's is done (fieldtests.py). What counts for it, too, is as Project Tiger reads the cards: any kill where one asks for double-kills"))
GIFTS = {c: n for n, l, _, _ in WORTH for c in l}
on = orders.on
def side(player):
    """Whom one supports: the track of their reputation, or None."""
    import career; return career.of(player).get("side") if on() and player.slots else None
def flags(player):
    import career
    l = career.of(player).get("sided") if on() and player.slots else None
    return (SIDES[l[0]][2],) if l and l[1] > time.time() else ()
def places(player): t = side(player); return [(ROWS[0], SIDES[t][1], 0xD100000000010000 + SIDES[t][1], [])] if t in SIDES else []
def join(player, vendor, n):
    import career
    c, _, price = career.wares()[vendor, n]; t, now = BADGES[c], side(player); l = career.of(player).get("sided")
    if now == t: raise ValueError("this side is supported already")
    if l and l[1] > time.time() and l[0] != t: raise ValueError("one choice a week, until Tuesday")
    old = next((BADGES[x] for x in price if x in BADGES), None)
    if old != now: raise ValueError("another badge is asked for in exchange" if old else "there is a badge of another side to give in exchange")
    if old is None: career.pay(player, price)
    career.of(player).update(side=t, sided=[t, int(resets.after())]); player.tell(0xD100000000010000 + c, 8); player.save(); return f"badge {c}: supported now"
def answer(player, vendor, question, pick):
    """Message 904. None: not one of these questions."""
    if not on() or vendor not in VENDOR or question not in SIDES[VENDOR[vendor]][3]: return None
    import career
    b = SIDES[VENDOR[vendor]][1]; now = SIDES[side(player)][1] if side(player) else None; l = {n: p for (v, n), (c, _, p) in career.wares().items() if v == vendor and c == b}
    n = pick if pick in l else next((n for n, p in l.items() if (now in p if now else not set(p) & set(BADGES))), None)
    if n is None: raise ValueError("this side is supported already")
    return join(player, vendor, n)
def sale(player, vendor, n, r):
    """Message 901. None: neither a badge nor a donation."""
    if not on() or vendor not in VENDOR: return None
    import career
    if (x := career.wares().get((vendor, n))) is None: return None
    c, _, price = x; t = VENDOR[vendor]
    if c in BADGES: return join(player, vendor, n)
    if c not in GIFTS: return None
    if side(player) != t: raise ValueError("only who supports them can give them something")
    if any(career.amount(player, a) is None for a in price): raise ValueError("of this there is no end here: it would be no gift")
    career.pay(player, price); got = career.esteem(player, t, GIFTS[c], r); player.save(); return f"a donation: {GIFTS[c]} reputation {t}" + (f", {len(got)} new" if got else "")
def along(player, n, r):
    """Reputation with the Vanguard or in the Crucible was earned."""
    import career
    n = n * SHARE[0] // SHARE[1] if SHARE else 0
    return career.esteem(player, side(player), n, r) if n > 0 and side(player) in SIDES else []
def drop(player, i):
    """Message 402, "Abandon". None: no badge."""
    t = side(player)
    if t and i == 0xD100000000010000 + SIDES[t][1]: import career; career.of(player).pop("side"); player.save(); return f"badge {SIDES[t][1]} abandoned"
