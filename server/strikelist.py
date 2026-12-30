# SPDX-License-Identifier: GPL-2.0-or-later
"""The strike playlists and the Nightfall with its modifiers (D1_STRIKE=1; without it every question here is answered with nothing).
A playlist is an activity without a map; its strikes are the activities of the same sort, the same Light and the same level that stand behind it in this build's own table of activities (investment_globals, +0x8C level and +0x90 Light of a definition: read 30 Dec 2026).
The modifiers are what the Director lists on the playlist (Project Tiger saw that on the PS4). The definitions of the single strikes have no list of modifiers of their own, so whether they do anything inside the strike is NOT known: nobody has seen it.
The game has to be told the strike itself and not the list, or it plays at the wrong level (Project Tiger, docs/activity/pve-playlists-56578.md)."""
import os, random
import resets
R = lambda a, b: tuple(range(a, b + 1))
LISTS = {280: R(311, 319), 281: (*R(282, 287), 298, 299, 301), 320: R(321, 331), 425: (427, 430, 433, *R(435, 455)[::2]), 505: R(506, 519), 461: R(462, 482), 71: R(72, 92), 483: R(484, 504), 627: R(628, 648)}      # not in here, for want of a script: 556, 559, 562, 564 to 569, 649 to 651, the last versions of The Shadow Thief, The Nexus and The Will of Crota
NIGHTFALLS = 627, 483, 461, 71; HEROICS = 505, 320
# Modifiers. Each is a flag that the playlist's definition asks for, the same list in both: name -> (Nightfall, SIVA Crisis Heroic). The flags and which picture each belongs to stand in this build's own definitions of 627 and 505;
# which picture has which name: Project Tiger, docs/activity/skulls.md (seen on the PS4, there two numbers lower).
FLAG = dict(epic=(7161, 0), daybreak=(7162, 0), arc_burn=(3419, 3438), solar_burn=(3433, 3452), void_burn=(3435, 3453), berserk=(3418, 3437), brawler=(3421, 3440), lightswitch=(3429, 3447), specialist=(3432, 3451), small_arms=(3431, 3450), juggler=(3428, 3446), grounded=(3426, 3444),
            bloodthirsty=(3420, 3439), chaff=(3423, 3442), fresh_troops=(3424, 3443), ironclad=(3427, 3445), match_game=(3430, 3448), airborne=(3417, 3436), catapult=(3422, 3441), exposure=(3425, 3449), trickle=(3434, 0))
# What each does, out of its own definition in the packages (tags 0x80a5ea7c to 97, 0x80a5eaaf, 0x80a63c0d: a hashed name and a number each). Names in quotes were found again from their hash, the others are known by hash only:
#   chaff "radar_disabled" 1; fresh_troops "activity_tier" 0x301; bloodthirsty "ai_aggression_tier" 0x402; ironclad "ai_shield_tier" 0x302; match_game "ai_resistance_tier" 2; epic "ai_aggression_tier" 0x502, and -2.0, 1.0; daybreak the same and three times 7.0
#   each burn 2.0, 2.0; small_arms and specialist 2.0, 0.75, 0.75; brawler 3.0, 1.5; catapult 3.0; airborne and grounded 2.0; lightswitch 4.0; trickle three times 0.25; exposure 0.01, 5.0; berserk 1; juggler 0, 0
# The game applies them itself; what it has to be told so that it does so inside a strike is not known.
BY_ITSELF = ("chaff", "fresh_troops", "exposure", "small_arms"), ("berserk", "brawler", "solar_burn")      # on without a word from the server (seen by Project Tiger): these are told to be off
# Real weeks of 2017, as far as magazines of the time tell them: map, Nightfall, heroic playlist. They come again in this order; no week here is made up. Not as it was: The Shadow Thief, The Nexus and The Will of Crota were played in their last versions then, for which there is no script; here it is the older one. (gamingbolt.com, psu.com, mein-mmo.de; the date is the Tuesday)
WEEKS = (("strike_vampire", "daybreak void_burn arc_burn solar_burn ironclad", "arc_burn specialist juggler"),      # 28 March
         ("venus_portal_1", "epic arc_burn specialist juggler ironclad", "solar_burn brawler chaff"),      # 4 April
         ("strike_turtle_dlc03", "epic berserk small_arms chaff fresh_troops", "small_arms fresh_troops airborne"),      # 11 April
         ("cosmo_portal_2", "epic brawler grounded chaff match_game", "specialist chaff airborne"),      # 2 May
         ("venus_portal_2", "epic specialist chaff ironclad exposure", "solar_burn specialist fresh_troops"),      # 16 May
         ("strike_oath", "daybreak arc_burn small_arms juggler airborne", "void_burn brawler ironclad"),      # 23 May
         ("mars_portal_1", "epic berserk small_arms chaff match_game", "solar_burn berserk brawler"),      # 30 May
         ("venus_portal_2", "daybreak void_burn berserk small_arms fresh_troops", "solar_burn chaff specialist"))      # 25 July
def on(): return os.environ.get("D1_STRIKE") == "1"
def week(now=None): return WEEKS[resets.week(now) % len(WEEKS)]
def pick(mode, worlds, playable=lambda a: True, now=None):
    """Which strike a playlist plays now, or None. worlds: {activity: its map}. The Nightfall is the same for everybody and for the whole week."""
    l = [a for a in LISTS.get(mode, ()) if a in worlds and playable(a)] if on() else []
    if not l: return None
    if os.environ.get("D1_MIX", "").isdigit() and int(os.environ["D1_MIX"]) in l: return int(os.environ["D1_MIX"])      # tests: always that one
    if mode in NIGHTFALLS: return next((a for a in l if worlds[a] == week(now)[0]), l[resets.week(now) % len(l)])
    return random.choice(l)
def flags(now=None):
    """-> (flags that are on, flags that are told to be off)"""
    if not on(): return (), ()
    up, off = [], []
    for i, l in enumerate(week(now)[1:]): l = l.split(); up += [FLAG[n][i] for n in l]; off += [FLAG[n][i] for n in BY_ITSELF[i] if n not in l]
    return tuple(up), tuple(off)
