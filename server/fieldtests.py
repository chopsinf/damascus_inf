# SPDX-License-Identifier: GPL-2.0-or-later
"""fieldtests.py: the Gunsmith's test weapons (D1_SOCIAL=1 with D1_ESTATE=1): one takes one along for nothing, uses it, and at the end there is reputation with him.
Out of the game: which weapons, how much of "Data Gathered" each one wants, and the flag that takes it off his shelf (data/fieldtests.tsv, tools/fieldtests.py). What counts for which is on the cards; read as Project Tiger reads them (server/config/bounty-rules-vanilla.tsv, GPL-2.0-or-later), also that every kill counts where the card says double-kills. The reputation is theirs too: factions.WORTH.
Ours: "with this weapon" is a kill with its sort of weapon while it is worn, for the console tells the sort and not the weapon. The shelf is new on Wednesday, like the rest of his. What asks for Fallen, Hive, Vex, Cabal or their leaders is not counted: nothing tells us yet what was killed."""
import os, time
import factions, objects, orders
AUTO, HAND, PULSE, FUSION, SHOT, SNIPER, HEAVY = "0xd0945716", "0x2d48c7c1", "0x4fc93b16", "0x421ef1ad", "0x461f4620", "0xf56f6e6e", "0xe73c1b15"; REPUTATION = factions.GIFTS["field test"]
IN_CRUCIBLE = {4996: AUTO, 4999: FUSION, 4989: HAND, 5000: PULSE, 5005: HEAVY, 5007: SHOT, 5010: SNIPER}; PRECISE = {4997: AUTO, 4991: HAND, 5001: PULSE}; ANY = {4990: HAND, 5008: SNIPER}
on = orders.on
def table(): return objects.once(os.path.join(objects.HERE, "data", "fieldtests.tsv"), read_tests) if on() else {}
def read_tests():
    """{weapon: (how much, the value that counts, the flag "done")}"""
    try:
        with open(os.path.join(objects.HERE, "data", "fieldtests.tsv"), encoding="utf-8") as f: return {a[0]: a[1:] for a in (tuple(map(int, l.split("\t"))) for l in f if l[:1].isdigit())}
    except OSError: return {}
def going(player): import career; return career.of(player).setdefault("tests", {}) if player.slots else {}
def taken(player, vendor, c):
    """He is about to hand one over. ValueError if not."""
    if vendor != orders.GUNSMITH or c not in table(): return
    import career
    if career.of(player).get("shut", {}).get(str(table()[c][2]), 0) > time.time(): raise ValueError(f"{objects.called(c)} was tested already, his shelf is new on Wednesday")
    if not objects.ones() and c in player.all_kinds(): raise ValueError(f"{objects.called(c)} is there already")
    going(player)[str(c)] = 0
def match(player, m, log=print):
    """A match in the Crucible is over."""
    if not on() or not player.slots: return
    import career, orders as o
    A = m.get("all", {}); t = going(player); worn = {objects.kind(h) for h in player.gear.values()}
    for k in list(t):
        c = int(k)
        if c not in table() or c not in player.all_kinds(): del t[k]; continue      # taken apart before it was done
        n = A.get(IN_CRUCIBLE.get(c) or ANY.get(c), 0) or A.get("precise " + PRECISE.get(c, "-"), 0)
        if not n or c not in worn: continue
        most, _, flag = table()[c]; t[k] = min(most, t[k] + n); log(f"   FIELD TEST: {objects.called(c)} {t[k]} of {most}")
        if t[k] >= most: del t[k]; career.of(player).setdefault("shut", {})[str(flag)] = int(o.armsday(time.time())); career.esteem(player, o.TRACK, REPUTATION, __import__("random")); log(f"   FIELD TEST: {objects.called(c)} done, {REPUTATION} reputation with the Gunsmith")
def values(player): return [(table()[int(c)][1], n) for c, n in going(player).items() if int(c) in table() and n] if on() else []
def names(l):
    """For match.tally: a precise kill with this sort of weapon, as one word of its own."""
    return ["precise " + x for x in (AUTO, HAND, PULSE) if x in l and "0xd05b479a" in l] if os.environ.get("D1_SOCIAL") == "1" else []
