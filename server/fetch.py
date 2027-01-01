# SPDX-License-Identifier: GPL-2.0-or-later
"""Whoever is left behind is brought to the team: "Joining Allies In 5". D1_FETCH=0: off.
The game does all of it: counting, the words on the screen, the way there. Inside it is called "activity_quarantine" (exe+53B7F0). The server only fills in three fields of the lifetime's record 0x808008A3, which nobody had a name for (Ad Astra, lovingly, Jim: Unknown4D8, Source, Unknown4E4):
  +0x4D8 the part of the map, -1 none; +0x4DC a trigger area in it, or none; +0x4E4 the name of the place to land at.
Every console looks by itself (exe+53BC50): its player is in another part, or alive outside of that area -> it counts, and after 5.0 seconds (exe+11D0DA0, the game's own number) goes there (exe+53BD40). Who walks in before that is not fetched. All read in the program.
NOT known: when the real servers filled them in. In 290 such records of Ad Astra's recordings they are empty, nearly all of people who play alone. So it is done where it was SEEN, and as OUR GUESS where the map has an area of that name ready. Nowhere else.
The areas themselves are left out: nobody has read where they are, and a place to land outside of one would fetch the same player for ever. So only whoever is in ANOTHER PART of the map is brought.
Our own rules, no source has them: only towards a part where somebody of the team stands alive; each player once for each start of the fight, until he has been in; nobody is fetched any more as soon as one who was in goes out again (he walks ahead, or back); LATE seconds without success, and it stops."""
import os, struct
import match
AT = 0x4D8, 0x4E4; LATE = 60.0; SEEN, GUESS = "seen in a recording", "our guess: the map has a quarantine area for it"
PLACES = {      # {world: {(number of the phase, the part of the map or None for the phase's own): where it is from}}
    "raid_epiphany": {(1, 8): SEEN, (2, None): SEEN, (3, None): GUESS, (5, None): GUESS, (7, None): GUESS, (8, None): GUESS},      # King's Fall: the Basilica (uRQg1TxQONA 952 s, the first number is 05), already while the first ones wait at the end of the ships
    "strike_reliquary": {(3, None): GUESS, (4, None): SEEN, (5, None): GUESS},      # Fallen S.A.B.E.R.: on the way into the bunker's arena, the darkness is up already (Ad Astra, strike-retail-support.json, second 900)
    "raid_promise": {(2, None): GUESS, (3, None): GUESS, (5, None): GUESS, (8, None): GUESS},
    "venus_raid_1": {(2, None): SEEN, (3, None): GUESS, (4, None): GUESS},
    "mars_portal_3_com01": {(3, None): GUESS, (4, None): GUESS}, "strike_overlord": {(4, None): GUESS, (5, None): GUESS}, "strike_pandora": {(4, None): GUESS, (5, None): GUESS, (6, None): GUESS}, "strike_starfish": {(5, None): GUESS, (6, None): SEEN}, "strike_turtle_dlc03": {(5, None): SEEN}, "cosmo_portal_2": {(6, None): SEEN},      # the Vault's Confluxes (dsMrXZjCSho 243 s), Sepiks Perfected (YBnRSnD9ONI 623 s), the Heist's Ogre (GjNQHgnBY1M 480 s, rJbKfbvBt4k 409 s), Omnigul (IabqDQXKMyY 494 s); all found by COUNTS
    "mission_darksnow": {(2, None): GUESS, (3, None): GUESS}, "mission_deja": {(2, None): GUESS, (5, None): GUESS}, "mission_destroyer": {(1, None): GUESS, (2, None): GUESS, (3, None): GUESS}, "mission_elevator": {(3, None): GUESS}, "mission_microwave": {(2, None): GUESS},
    "mission_mutt": {(6, None): GUESS, (7, None): GUESS}, "mission_paradox": {(2, None): GUESS}, "mission_pitbull": {(3, None): GUESS, (4, None): GUESS}, "mission_pug": {(5, None): GUESS}, "mission_souvenir": {(1, None): GUESS, (2, None): GUESS, (3, None): GUESS, (4, None): GUESS},
    "mission_toaster": {(2, None): GUESS, (3, None): GUESS}, "mission_topknot": {(4, None): GUESS, (7, None): GUESS, (8, None): GUESS}, "mission_turing": {(2, None): GUESS, (3, None): GUESS, (4, None): GUESS}, "quest_peekaboo": {(2, None): GUESS}, "quest_sightline": {(2, None): GUESS}}
def on(): return os.environ.get("D1_FETCH", "1") != "0"
def who(h): return bytes(h.join[0x20:0x28])      # the character: a seat is given to somebody else
def spot(s, n, b):
    """The name of the place to land at in part b: where a wipe puts everybody (raid.START, strike.door). None: the map has none we know of, and then nobody is fetched, for a name without a place is a black screen."""
    import raid
    f = s.run.facts; d = getattr(f, "doors", {}).get(b)
    if not d: return None
    doors, starts = d; l = [x[1] for i in (n, n + 1) if (x := raid.start(s.world, i)) and x[0] >> 3 == b][:1]; name = s.run.rows[n][1]; x = s.run.h.phases[n]
    w = s.run.wants.get("phase") or {}; l += [match.fnv(f"{s.world}_{w.get('name')}")] * (w.get("number") == n) + [name] + [s.spawns[a] for a in (b << 3,) if a in s.spawns]; way = doors.get(getattr(s, "came", {}).get(b), []); every = [x for y in doors.values() for x in y]; l += way * (len(way) == 1) + every * (len(every) == 1) + [match.fnv("default")]      # the only door before "default": in Last Rites that one is 1300 m away from it
    return next((x for x in l if x in starts), None)
def plan(s):
    """-> (number of the phase, part of the map, place to land, where it is from) or None."""
    p = (s.run.wants.get("phase") if s.run else None) or {}; n = p.get("number")
    for (i, b), why in PLACES.get(s.world, {}).items():
        b = p.get("bubble") if b is None else b
        if i == n and b is not None and (x := spot(s, n, b)) is not None: return n, b, x, why
def look(s, now, here):
    """One beat: should they be fetched now? Told to the consoles when it changes."""
    if not on() or s.world not in PLACES: return
    f = s.__dict__.setdefault("fetch_", dict(key=None)); was = f.get("on"); x = None if s.__dict__.get("wiping") or s.__dict__.get("over_") or s.__dict__.get("home_at") else plan(s); key = x and x[:2]
    if key != f["key"]: f.clear(); f.update(key=key, been=set(), since=None, shut=None, on=None)      # another fight, a wipe, the end: nothing of it is left
    if x:
        n, b, name, why = x; l = [(h, h.__dict__.get("stands")) for h in here]; l = [(h, a >> 3) for h, a in l if a is not None and a >= 0]; f["been"] |= {who(h) for h, a in l if a == b}; out = [h for h, a in l if a != b]
        if not f["shut"] and any(who(h) in f["been"] for h in out): f["shut"] = "somebody who was in went out again"
        go = bool(out) and not f["shut"] and not s.move and any(a == b and s.alive(h) for h, a in l)
        if not go: f["since"] = None
        elif f["since"] is None: f["since"] = now
        elif now - f["since"] > LATE: f["shut"] = f"nobody came in {LATE:.0f} s"; go = False
        f["on"] = (b, name) if go else None
        if f["on"] and not was: s.log(f"   FETCH: seats {[h.seat for h in out]} are left behind, they are brought to part {b}, place {name:08x} ({why})")
    if f.get("on") != was:
        if not f.get("on"): s.log("   FETCH: over" + (f", {f['shut']}" if f.get("shut") else ""))
        s.set(s.life, s.lasts(match.PLAY))
def write(s, v):
    """Into the lifetime's record."""
    x = on() and s.__dict__.get("fetch_", {}).get("on")
    if x: struct.pack_into("<i", v, AT[0], x[0]); struct.pack_into("<I", v, AT[1], x[1])
    return v
