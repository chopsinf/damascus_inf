# SPDX-License-Identifier: GPL-2.0-or-later
"""uses.py: "Use" on a thing out of a stack (message 402), with D1_ESTATE=1: the Spark of Light and the Subclass Boost (boost()), and the three ammo syntheses. After Project Tiger (consumable_use.rs and docs/state/consumables.md, GPL-2.0-or-later), whose numbers these are, read out of the same game data:
one leaves the stack; the profile's time number 0 is 300 s ahead (all three share it: that is the five minutes players knew); and the character's own card carries for 10 s the effect that fills the ammunition.
Whether it may be used here the game itself decides, by flag 1618, "Combat Zone", of the activity one is in (profile +0x2C20): not in the Tower, not in the Crucible. Nothing of that is decided here; walk() only says where one is."""
import os, struct
import objects, resets
SYNTHS = {716: 2, 718: 3, 714: 1}      # Ammo, Special Ammo, Heavy Ammo Synthesis: the effect
MOTE, WORTH = 889, 1000      # a Mote of Light: that much for each thing one wears (Project Tiger, xp-rules.yaml, measured; GPL-2.0-or-later)
SPARK, BOOST = 6471, 6472      # Spark of Light, the one of Rise of Iron, and Subclass Boost (the user, 30 Dec 2026). The older ones, 4955 and 4956, belong to level 25
NAMES = {716: "Ammo Synthesis", 718: "Special Ammo Synthesis", 714: "Heavy Ammo Synthesis", SPARK: "Spark of Light", BOOST: "Subclass Boost"}
WAIT, LASTS, SHARED = 300, 10, 0
TIMES, ROWS = 0x6DC0, 0x718      # 64 times in the profile (0x80800fa9); eight rows of 16 bytes in the card, {effect, -1 for none; until when} (0x80801889)
def named(c): return NAMES.get(c) or objects.called(c)
NOWHERE = 0xFFFF
MATCH = {"row": None, "none": NOWHERE}.get(os.environ.get("D1_MATCH_PLACE"), 0)      # what a match of the Crucible says: 0 as it always was (a Tower: the only wrong word that costs nothing), "row" its list. Not "none": where no activity stands, the game leaves out the score and the time it shows in a match (exe+6BED72)
def place():
    """The number of the place our own game stands in, as the profile says it. The game copies the flags of that activity: "in the Tower", "Combat Zone" ..; 0 is a Tower too, so that number said nothing meant the Tower everywhere, and Banshee's Armsday window came up at the Lighthouse (the user, 30 Dec 2026).
    The real servers wrote it on arriving in the Tower, the Reef, a mission, and 0xFFFF for orbit (recordings). Missions, strikes and raids write it themselves (mission.hear, player.track): that one is stronger, and it alone means that something goes on which is won or lost."""
    import beyond, host, near
    if not near.state().startswith("activity:in_world"): return NOWHERE
    a = near.where(); a = beyond.DOORS.get(a, a); k = (host.ACTIVITIES.get(a) or {}).get("type", "").upper()
    if a <= 0: return NOWHERE
    if "SOCIAL" in k or "EXPLORE" in k: return a
    return NOWHERE if any(x in k for x in ("STORY", "STRIKE", "RAID", "ARENA", "QUEST", "NIGHTFALL", "CREDITS")) else a if MATCH is None else MATCH
def walk(player):
    """Keeps it up to date. -> what to log when the profile has to go out again."""
    a = place()
    if a == player.place: return None
    was, player.place = player.place, a
    return f"with the place one is in, {a}" if a != NOWHERE else f"without a place, {was} is behind"
def clock(): return int(resets.game())      # the time the game was told (bap.unlocks)
def kept(player): import career; return career.of(player).setdefault("timers", {}) if player.slots else {}
def social():
    """Does our own game stand in the Tower, the Reef or the Iron Temple? Written on both things."""
    import beyond, host, near
    a = near.where(); return near.state().startswith("activity:in_world") and "SOCIAL" in (host.ACTIVITIES.get(beyond.DOORS.get(a, a)) or {}).get("type", "").upper()
def lacks(player, h):
    """How much experience this subclass is short of its last step."""
    import story
    return max(0, sum(story.steps(objects.book()[objects.kind(h)]["track"])) - player.slots[player.at].get("skill", {}).get(str(h), 0))
def pointless(player, c):
    """Why this one could do nothing for the character, or "". The ready-made characters are at level 40 with every subclass filled."""
    import story
    if c == SPARK: return "" if player.novice() and story.level(player) < 40 else "this character is level 40 already"
    h = player.gear.get(0) if player.novice() else None
    return "" if h is not None and lacks(player, h) else "the subclass you have equipped is fully leveled already"
def boost(player, c):
    """By their descriptions the first lifts one character to level 40 at once, and the second fills up the subclass that is worn. The second carries 750,000 experience in its own definition, more than any subclass takes (519,000 or 535,000); the first names only a script of Bungie's servers (813), which nobody has.
    The rest is the game's: the last step of the character's track (117) sets flag 2566, that of a subclass one of its own, and with these it shuts the button by itself. The subclass gets nothing from a Spark (Destinypedia, "Spark of Light", for the one to 25). Nothing worn changes, no Light, no story.
    Live's Spark came with common gear; which is not known, and the user does not want it now (30 Dec 2026). The number in the message is how many lie in the stack, not how many are used (recordings: 3, 2, 1, each time one was gone)."""
    import career, jobs, story
    with player.lock:
        if not player.slots or not career.amount(player, c): raise ValueError(f"no {named(c)}")
        if why := pointless(player, c): raise ValueError(why)
        if not social(): raise ValueError("only in the Tower, the Reef or the Iron Temple")
        top = sum(story.steps(117)); x = player.slots[player.at]
        if not top: raise ValueError("the tables of experience are not made on this PC")
        if c == SPARK: x["grown"] = top; say = "level 40"
        else:
            h = player.gear[0]; k = x.setdefault("skill", {}); k[str(h)] = k.get(str(h), 0) + lacks(player, h); objects.GROWN.update({int(a): n for a, n in k.items()}); story.skills(player); say = f"{objects.called(h)} is fully leveled"
        career.add(player, c, -1); jobs.event(player, "level", story.level(player)); player.save(); return f"{named(c)}: {say}"
def use(player, c):
    """-> what to say; ValueError with the reason, and then nothing has changed."""
    import bap, career
    if c in (SPARK, BOOST): return boost(player, c)
    if c == MOTE and objects.gearxp():
        with player.lock:
            if not player.slots or not career.amount(player, c): raise ValueError("no Mote of Light")
            if not any((e := objects.earned(h)) is not None and e < objects.top_of(h) for h in player.gear.values()): raise ValueError("nothing you wear can learn any more")
            player.feed(WORTH, (6, 7, 8)); career.add(player, c, -1); player.save(); return f"Mote of Light: {WORTH} experience for everything worn"
    if c not in SYNTHS: raise ValueError(f"{objects.called(c)} is something to use, not to throw away: nothing here answers that yet")
    if not bap.CLOCK: raise ValueError("the game has no clock here, so nothing can run out")
    with player.lock:
        t, k = clock(), kept(player); left = k.get("wait", 0) - t; n = career.amount(player, c)
        if not player.slots or not n: raise ValueError(f"no {named(c)}")
        if 0 < left <= WAIT: raise ValueError(f"{left} s until the next synthesis")      # more than that: the clock was turned back meanwhile
        career.add(player, c, -1); k.update(wait=t + WAIT, effect=SYNTHS[c], until=t + LASTS); player.save(); return f"{named(c)}, {n - 1} left"
def asked(player, b):
    """Message 402 for a stack: it has no id, only what it is. None: this one means something else."""
    import schema
    if not objects.ESTATE: return None
    try: m = schema.decode(0x80801767, b)[0]
    except (schema.Unknown, AssertionError, ValueError, OverflowError, IndexError, struct.error): return None
    i, c = struct.unpack_from("<Q", m, 8)[0], struct.unpack_from("<H", m, 16)[0]
    return use(player, c) if not i and objects.button(c) == "U" else None
def tried(player, b):
    """(was it used, what to say), None if the message is about something else."""
    try: z = asked(player, b); return z and (True, z)
    except ValueError as e: return False, f"not used: {e}"
def running(player, what):
    """Until when, if it still runs. Not further ahead than it can be."""
    k = player.slots[player.at].get("career", {}).get("timers", {}) if player.slots else {}; t = clock(); u = k.get(what, 0); return u if t < u <= t + WAIT else 0
def on_profile(player, p):
    u = running(player, "wait") if objects.ESTATE else 0
    if not u: return p
    import schema
    m, absent, _ = schema.decode(0x80801714, p); struct.pack_into("<q", m, TIMES + 8 * SHARED, u); return schema.encode(0x80801714, m, absent)
def on_card(player, card):
    """The own look card, in the first row that is empty or run out (in the kit's card all eight say 0)."""
    u = running(player, "until") if objects.ESTATE else 0
    if not u: return card
    import schema
    m, absent, _ = schema.decode(objects.CARD, card); r = next((ROWS + 16 * j for j in range(8) if m[ROWS + 16 * j] == 0xFF or ROWS + 16 * j in absent or struct.unpack_from("<q", m, ROWS + 16 * j + 8)[0] <= clock()), None)
    if r is None: return card
    m[r] = player.slots[player.at]["career"]["timers"]["effect"]; struct.pack_into("<q", m, r + 8, u); absent.discard(r); absent.discard(r + 8); return schema.encode(objects.CARD, m, absent)
