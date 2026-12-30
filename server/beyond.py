# SPDX-License-Identifier: GPL-2.0-or-later
"""Everything outside the Crucible and how the match host gets to it: story missions, strikes and raids (D1_STORY=1, D1_SCRIPT=1, D1_STRIKE=1), patrols and their goals (D1_PVE=1, D1_OPEN=1), the Tower with a holder for each area (D1_AREAS=1).
All of them are off unless somebody sets them. Off means: none of those files is even read, and every question here has the answer of before, so an activity that is not social is a match in the Crucible, as ever.
The files themselves (NAMES, script/) go into a download only with D1_PACK_STORY=1 (tools/make_release.py); whoever sets a switch without them is told so in the log and stays with the Crucible."""
import importlib, os, sys
NAMES = ("partysize", "pve", "mission", "strike", "openworld", "hall"); ON = any(os.environ.get(k) == "1" for k in ("D1_STORY", "D1_PVE", "D1_AREAS")); AGAIN = "AGAIN" in globals(); M = {}; WHY = ""      # AGAIN: activity.py loads this file again when it changes, and then the others with it
if ON:
    try: M = {n: importlib.reload(sys.modules[n]) if AGAIN and n in sys.modules else importlib.import_module(n) for n in NAMES}
    except (ImportError, OSError) as e: M, WHY = {}, f"{type(e).__name__}: {e}"
def begin(m, a, world, log):
    """An activity was asked for (host.Match): where it starts. a: its row of activities.tsv."""
    if not ON: return
    if not M: return log(f"   BEYOND: switched on, but not all of it is here ({WHY}): the Crucible only")
    if M["mission"].ours(m.index, a.get("world")): m.region = (M["mission"].begin() or {}).get("area") or m.region; m.spawn = int(((M["mission"].data(m.index) or {}).get("spawns") or {}).get(str(m.region), "0x811C9DC5"), 0)      # most have a script of their own and no list of steps
    elif M["pve"].ours(a): m.region = M["pve"].region(a, world); log(f"   PVE: area {m.region}")
def place(index, a, world):
    """What runs this activity, called like match.Game, or None: the match host's own."""
    if not M: return None
    if M["mission"].ours(index, world): c = M["strike"].Strike if M["strike"].on() else M["mission"].Mission; return lambda *x: c(*x, index=index)
    if M["pve"].ours(a): return M["openworld"].place(world)
    if M["hall"].on() and a.get("type") == "ACTIVITY_TYPE_SOCIAL": return M["hall"].Hall
def kind(g):
    """A running one goes on with the new code after a reload: its class by its name, or None."""
    return next((getattr(M[m], c) for m, c in (("strike", "Strike"), ("mission", "Mission"), ("openworld", "Patrol"), ("pve", "Pve"), ("hall", "Hall")) if type(g).__name__ == c), None) if M else None
def full(index, game, who):
    """0, or how many this activity takes when there is no room for this account. Only for places with enemies."""
    return M["partysize"].of(index)[2] if M and game and isinstance(game, M["pve"].Pve) and M["partysize"].full(index, game.seats, who) else 0
def hear(q, log): return M["mission"].hear(q, log) if M else b"no"
