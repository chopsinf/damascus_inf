# SPDX-License-Identifier: GPL-2.0-or-later
"""Everything outside the Crucible and how the match host gets to it: story missions, strikes (D1_STORY=1, D1_SCRIPT=1, D1_STRIKE=1), raids (D1_RAID=1 as well), patrols and their goals (D1_PVE=1, D1_OPEN=1), the Tower with a holder for each area (D1_AREAS=1).
server/switches.py sets them, all of them on by themselves where their tables are there. Off means: none of those files is even read, and every question here has the answer of before, so an activity that is not social is a match in the Crucible, as ever.
The files themselves (NAMES, script/) go into every download (tools/make_release.py, unless D1_PACK_STORY=0); whoever sets a switch without them is told so in the log and stays with the Crucible."""
import importlib, os, sys
NAMES = ("partysize", "pve", "mission", "strike", "raid", "openworld", "hall"); ON = any(os.environ.get(k) == "1" for k in ("D1_STORY", "D1_PVE", "D1_AREAS")); AGAIN = "AGAIN" in globals(); M = {}; WHY = ""      # AGAIN: activity.py loads this file again when it changes, and then the others with it
if ON:
    try: M = {n: importlib.reload(sys.modules[n]) if AGAIN and n in sys.modules else importlib.import_module(n) for n in NAMES}
    except (ImportError, OSError) as e: M, WHY = {}, f"{type(e).__name__}: {e}"
DOORS = {397: 398, 551: 162, 332: 27}      # nodes of the Director that are lists without a map, and the place behind each: the one activity of the same name and sort that has a map all year round (this build's table of activities; 399 is the Iron Temple during the Iron Banner, 554 the Lighthouse at Halloween; 27 is the Prison of Elders whose script runs to its end in the model, nobody has seen it in the game; 333 and 334, Challenge of the Elders, have a scoring of their own that nothing here runs: refused)
def mapless(mode, a, worlds):
    """A list outside the Crucible that nothing here can play (Challenge of the Elders 333 and 334): refused by closed() below. Without this it got a map of the Crucible (30 Dec 2026)."""
    return os.environ.get("D1_REFUSE") == "1" and a.get("world") not in worlds and any(w in (a.get("type") or "").upper() for w in ENEMIES)
def strike(mode, chosen, log):
    """A strike playlist or the Nightfall: the strike it plays now, in place of the list. -> (activity, what the console chose, with that number in it); everything else as it came."""
    import struct
    if M and mode in DOORS: a = DOORS[mode]; log(f"   PLACE: {mode} is a list, it leads to {a}"); return a, chosen[:2] + struct.pack("<h", a) + chosen[4:]
    if not M or not M["strike"].on(): return mode, chosen
    import host, strikelist; w = {i: r.get("world") for i, r in host.ACTIVITIES.items()}; a = strikelist.pick(mode, w, lambda i: M["mission"].ours(i, w[i]))
    if a is None: return mode, chosen
    log(f"   STRIKE: {host.ACTIVITIES[mode]['name']} ({mode}) plays {host.ACTIVITIES[a]['name']} ({a})"); return a, chosen[:2] + struct.pack("<h", a) + chosen[4:]
def begin(m, a, world, log):
    """An activity was asked for (host.Match): where it starts. a: its row of activities.tsv."""
    if not ON or world is None and a.get("world") in (None, "-"): return
    if not M: return log(f"   BEYOND: switched on, but not all of it is here ({WHY}): the Crucible only")
    if M["strike"].on(): m.region = M["strike"].START.get(a.get("world"), m.region)
    if M["raid"].ours(m.index, a): log(M["raid"].begin(m, a))
    elif M["mission"].ours(m.index, a.get("world")): m.region = (M["mission"].begin() or {}).get("area") or m.region; m.spawn = int(((M["mission"].data(m.index) or {}).get("spawns") or {}).get(str(m.region), "0"), 0) or M["strike"].spots(a).get(m.region) or M["mission"].landings(a.get("world")).get(m.region) or 0x811C9DC5      # most have a script of their own and no list of steps
    elif M["pve"].ours(a): m.region = M["pve"].region(a, world); log(f"   PVE: area {m.region}")
def place(index, a, world):
    """What runs this activity, called like match.Game, or None: the match host's own."""
    if not M: return None
    if M["raid"].ours(index, a): return lambda *x: M["raid"].Raid(*x, index=index)
    if M["mission"].ours(index, world): c = M["strike"].Strike if M["strike"].on() else M["mission"].Mission; return lambda *x: c(*x, index=index)
    if M["pve"].ours(a): return M["openworld"].place(world)
    if M["hall"].on() and a.get("type") == "ACTIVITY_TYPE_SOCIAL": return M["hall"].Hall
ENEMIES = ("STORY", "STRIKE", "RAID", "ARENA", "EXPLORE", "QUEST", "NIGHTFALL")
def closed(index, a, world):
    """D1_REFUSE=1: an activity with the game's enemies that nothing here can run is refused, and the game goes back to orbit. Without it, it is loaded as a match in the Crucible: the whole map, and nobody in it (29 Dec 2026, somebody's Crota's End: about 60 s of an empty Hellmouth, then he closed the game)."""
    k = (a.get("type") or "").upper()
    if os.environ.get("D1_REFUSE") != "1" or str(a.get("world")).startswith("pvp_") or not any(w in k for w in ENEMIES): return False
    return world is None or (not (M and M["raid"].ours(index, a)) if "RAID" in k else place(index, a, world) is None)      # a raid without raid.py is only its map with the squads of an open area (pve.py): not ready either
def kind(g):
    """A running one goes on with the new code after a reload: its class by its name, or None."""
    return next((getattr(M[m], c) for m, c in (("raid", "Raid"), ("strike", "Strike"), ("mission", "Mission"), ("openworld", "Patrol"), ("pve", "Pve"), ("hall", "Hall")) if type(g).__name__ == c), None) if M else None
def enemies(game): return bool(M) and isinstance(game, M["pve"].Pve)
def full(index, game, who):
    """0, or how many this activity takes when there is no room for this account. Only for places with enemies."""
    return M["partysize"].of(index)[2] if M and game and isinstance(game, M["pve"].Pve) and M["partysize"].full(index, game.seats, who) else 0
def fit(who, log):
    """May this account come into a place with the game's enemies, told by its own server? b"no": its PC has not made its tables yet, or has these parts off; an older version (up to 0.1.28) does not know the question and refuses it. Its game would lack what the shim and its server do for such a place (shim/src/director.rs, bap.py FLAGS), and might load without an end. No answer at all is not a no: a slow line must not send anybody away."""
    import match, near; n = match.copy_of(who)
    if n == near.ME or n not in near.copies(): return True
    a = near.ask(n, "beyond", 2.0, b"no")
    if a is None: log(f"   copy {n} does not say whether it is ready for this place: let in")
    return a != b"no"
def flags(player): return M["raid"].flags(player) if M else []      # what a character may go on from: the checkpoints of its raids
def hear(q, log): return (M["raid"].hear(q, log) or M["mission"].hear(q, log)) if M else b"no"
