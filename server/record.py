# SPDX-License-Identifier: GPL-2.0-or-later
"""The record of the activity one is in, the way the real servers kept it in the profile (D1_RECORD=1). Read off recordings of June and July 2026 (Ad Astra's captures, 53 cases in Tower, Reef, patrol and missions; no strike, no raid and no match among them, those are inferred):
in: one change with the activity, its level, the number of its host, the time it began, and progression 115 (experience of this activity) back at 0. Before anything is won, or the reward screen counts nothing (Project Tiger, postgame-and-tracking.md).
end: one change with all of it: experience, what was won (in the waiting places 163.., news of kind 4) and "completed". Patrols and social places never say it.
out: when the player has really left, one change: the record is empty, what was won lies where it belongs, news of kind 7. Left in the middle: only the emptying. 115 stays until the next one begins.
Waiting is only how it is shown: the account has everything in its real place, or at the Postmaster, from the first moment, so nothing hangs on this change. The recordings never show more than two at a time; what is beyond the five waiting places, or at the Postmaster, stays where it is."""
import os, struct
import objects
SET = os.environ.get("D1_RECORD", "seen"); ON = SET in ("1", "seen"); NONE = (None, 0xFFFF); WAIT = range(163, 168); WON, HOME, EARNED = 4, 7, 115      # five places, kind 17 of the game's own table (itemfacts.tsv, b17)
def on(): return ON and objects.ESTATE
def covers(act):
    """1: everywhere. seen: only what was watched in the game from its beginning to orbit on 30 Dec 2026 (The Dark Within; The Undying Mind, alone and with a mate): story missions and strikes. Not the opening ones that go over into the next by themselves, no patrol, no raid, no social place, no match: there the profile is as it was."""
    if SET != "seen": return True
    import host, mission; k = (host.ACTIVITIES.get(act) or {}).get("type", "").upper(); return (k == "ACTIVITY_TYPE_STORY" or "STRIKE" in k) and act not in mission.CHAINED
def level(act):
    """As its page in the Director says: 2 for the second mission; 0 for the social places."""
    import payout; x = payout.lists().get(act); return x[1] if x else 0
def mine(p): return p.__dict__.get("rec") or {}
def look(p, new=False):
    """Follows the place one is in. new: a mission begins, even if it is the same number as before."""
    a = p.whereabouts(); r = p.__dict__.get("rec")
    if a in NONE:
        if r: r.update(act=None, done=0, wait=[])
    elif not covers(a): p.__dict__.pop("rec", None)
    elif not r or new or r["act"] != a: import uses; p.rec = dict(act=a, at=uses.clock(), xp=0, done=0, wait=[], inside=False)
def earned(p, n):
    if r := mine(p): r["xp"] += n
def tracks(p): return {EARNED: mine(p)["xp"]} if on() and mine(p) else {}
def finish(p, got):
    """It is over and paid for. got: the handles of what there is to wear."""
    r = mine(p)
    if not r or r["act"] is None: return
    r.update(done=1, wait=[h for h in dict.fromkeys(got) if h in objects.EXTRA and h not in p.post()][:len(WAIT)]); i = {objects.THING + h for h in got}; p.ring = [(n, x, WON if x in i else why) for n, x, why in p.ring]
def left(p, state):
    """Has the player gone out of what is being counted? Their game says where it is ("activity:in_world", then "cleanup", "setup:orbit_loading")."""
    r = mine(p)
    if p.track in NONE or not r or r["act"] != p.track or not state: return False
    if state.startswith("activity:"): r["inside"] = True; return False
    return r["inside"]
def leave(p):
    for h in mine(p).get("wait", ()): p.tell(objects.THING + h, HOME)
    p.track = 0xFFFF; p.latch = 0; look(p)
def shown(p, b):
    """The profile before its rows are numbered: what was won is moved into the waiting places."""
    l = mine(p).get("wait") if on() else None
    if not l: return b
    import schema
    m, absent, _ = schema.decode(0x80801714, b); at = {struct.unpack_from("<Q", m, 0x40 + 32 * k)[0]: k for k in range(163) if m[0x38+32*k:0x3A+32*k] != b"\xff\xff"}
    free = [k for k in WAIT if m[0x38+32*k:0x3A+32*k] == b"\xff\xff"]      # the emblem of the ready-made outfit lies in the first one
    for h, to in zip([h for h in l if objects.THING + h in at], free):
        k = at[objects.THING + h]
        m[0x38+32*to:0x58+32*to] = m[0x38+32*k:0x58+32*k]; m[0x38+32*k:0x58+32*k] = b"\xff\xff" + bytes(30)
    return schema.encode(0x80801714, m, absent)
def put(p, b):
    r = mine(p)
    if not on() or not r: return b
    import near, schema
    m, absent, _ = schema.decode(0x80801714, b); a = r["act"]; here = a is not None
    struct.pack_into("<HHiiiQB", m, 0x2C20, a if here else 0xFFFF, 0xFFFF, -1 if here else 0, level(a) if here else 0, 0, near.HOST_ID if here else 0, r["done"]); struct.pack_into("<q", m, 0x6FC0, r["at"])
    absent -= {0x2C20, 0x2C22, 0x2C24, 0x2C28, 0x2C30, 0x2C38, 0x6FC0}; return schema.encode(0x80801714, m, absent)
