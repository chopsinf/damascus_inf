# SPDX-License-Identifier: GPL-2.0-or-later
"""How much Light a thing has when it comes to somebody, by the rules of the real game (the user, 28 Dec 2026: "stop forcing light to 400 etc and just use the real games progression"). Once somebody has it, nothing here changes it: only infusion does.
What drops has one to five more than its finder wears, up to a most that depends on where it is from; what a vendor sells has a fixed Light. That rule is Project Tiger's (d1-state/src/decode_light.rs, GPL-2.0-or-later: engrams and rewards);
the mosts are Bungie's: updates 2.2.0, 2.4.0 and 2.4.1 (destiny.bungie.org/patchnotes/38, 51, 53), for 2.6.0 mein-mmo.de (vendors) and Project Tiger (engrams); bounties and the chest of the Lighthouse: gamerant.com/destiny-400-light-level-guide."""
import os, struct
CAP = int(os.environ.get("D1_LIGHTCAP") or 400)      # the one number: 400 is April 2017, this build; 335 the April Update of 2016. Up to 335 the second column of MOST counts, above it the first, and never more than this
MOST = dict(match=(400, 335), trials=(400, 335), lighthouse=(400, 335), bounty=(400, 330), package=(390, 330), exotic=(400, 335), **{"trials bounty": (390, 330)})      # guessed, as no source names them: match and bounty of 2016 (the notes have 335 only for the weekly Crucible)
BLUE = (385, 310)      # rare things and those below. For the green and white ones nobody names a most
SHOP = (380, 280)      # for Legendary Marks; 280 is The Taken King's, the notes of April 2016 say nothing of it
OLD, YEAR2 = int(os.environ.get("D1_OLDLIGHT") or 170), 3597      # a thing of the first year never has more than 170 (destinypedia.com/Light). Their content numbers end at 3430, the second year begins at 3597: so it needs no catalogue
START = int(os.environ.get("D1_STARTLIGHT") or 350)      # what a new character begins with: ours
FLOOR = 100      # ours: as low as one can ask for something in the builder. 100 is item level 20 on the game's curve below, where legendary gear began; under it are the numbers of somebody still levelling
def old(c): return c < YEAR2
def bound(c, n): return max(1, min(n, CAP, OLD if old(c) else CAP))
def won(c, source, mine, r, rarity=""):
    """mine: the Light of who gets it. r: the dice."""
    era = CAP <= 335
    if source == "vendor": return bound(c, SHOP[era])
    most = MOST[source][era]; return bound(c, min(mine + r.randint(1, 5), min(most, BLUE[era]) if rarity in ("rare", "uncommon", "common") else most))
def handed(c, mine):
    """What is not won: made in the builder, handed out. As strong as what one wears, so it brings nobody forward or back."""
    return bound(c, mine)
def chosen(c, mine, n):
    """The same with less Light than that, because somebody wants it so (the user, 28 Dec 2026: "adjust your level that way and not be too OP"). More than `handed` there is not: that is what winning is for."""
    most = handed(c, mine); least = min(FLOOR, most)
    if not least <= n <= most: raise ValueError(f"it can come with {least} to {most} Light, not with {n}")
    return n
# ---- how an item says it. Its attack or defence is a curve over its level (the game's own table, stat-curves.json); intellect, discipline and strength have another one
CURVE = ((0, 3), (1, 5), (20, 100), (40, 200), (45, 250), (50, 300), (60, 400), (70, 500), (80, 600))
POINTS = ((0, 5), (1, 10), (20, 100), (27, 128), (34, 170), (35, 188), (36, 206), (37, 226), (38, 248), (39, 272), (40, 300), (42, 320), (45, 365), (50, 440), (54, 516), (80, 516))
def along(table, x):
    for (a, b), (c, d) in zip(table, table[1:]):
        if x < c: return b + (x - a) / (c - a) * (d - b)
    return table[-1][1]
def level(n):
    """The level a Light stands for, with its fraction."""
    return along(tuple((b, a) for a, b in CURVE), max(3, n))
def points(n): return int(along(POINTS, level(n)) + 1e-9)      # 516 from 340 Light on
def short(x): return struct.unpack("<f", struct.pack("<f", x))[0]
def shows(whole, tenths):
    """What the game may make of it, reckoned in several ways: its rounding is not known, and for some numbers one of them gives one less."""
    r = set()
    for f in (float, short):
        for q in (f(-10 + f(f(f(tenths + 100) / 350) * 35)), f(tenths / 10)):
            x = f(whole + q); (a, b), (c, d) = next(z for z in zip(CURVE, CURVE[1:]) if x < z[1][0]); r.add(int(f(b + f(f(f(x - a) / f(c - a)) * f(d - b)))))
    return r
KNOWN = {}
def split(n):
    """Light -> (level, tenths of a level), as the item object has them (+0x18, +0x20). Of the ways to write it the one that every rounding shows right, if there is one."""
    if n not in KNOWN:
        x = round(level(n) * 10); l = [(w, t) for t in range(-10, 21) for y in (x, x + 1) if (y - t) % 10 == 0 and (w := (y - t) // 10) >= 0]; good = [z for z in l if shows(*z) == {n}]
        KNOWN[n] = min(good or l, key=lambda z: (max(abs(y - n) for y in shows(*z)), z[1] < 0, abs(z[1])))
    return KNOWN[n]
