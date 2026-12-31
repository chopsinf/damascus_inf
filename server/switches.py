# SPDX-License-Identifier: GPL-2.0-or-later
"""The one place that decides what is on outside the Crucible: story missions, strikes, raids, patrols, the Tower with several people, vendors and things with numbers of their own. All of it is on by itself since 0.1.29 (the user, 30 Dec 2026).
  NAME=0 turns one off, NAME=1 turns it on whatever is missing (tests). D1_CRUCIBLE_ONLY=1: all of them are off unless NAME=1 says otherwise, as in 0.1.28.
A part whose files are not there, or were not made to the end (tools/worldbook.py makes them out of the player's own game), stays off by itself, and what builds on it too; the Crucible needs none of them. Never on by themselves: D1_WALKERS (brought the game down), D1_WIPE=2, D1_CARRY, and what is for tests.
settle() writes every one of them as 0 or 1 into the surroundings of whoever asks, and all other files go on reading those: server/d1server.py does it before anything else, tools/run.py for the game (shim/src/director.rs, search.rs read three of them) and its server alike."""
import json, os, shutil
HERE = os.path.dirname(os.path.abspath(__file__)); DATA = os.path.join(HERE, "data")
# name: (the switches it builds on, the steps of worldbook.py it needs, its files in server/data; a folder counts when something is in it)
MISSIONS = ("scripts.zip", "worlds.tsv", "activities.tsv", "partysize.tsv", "missions.tsv", "payouts.tsv", "newborn-base.json", "firstclear.tsv", "events.tsv", "pve/plans.json", "pve/retail.json", "mission/164.json", "mission/165.json", "mission/167.json")
THINGS = ("itemfacts.tsv", "shop.tsv", "flags.tsv", "engrams.tsv", "engram-base.json", "engram-drops.tsv", "killranks.tsv", "missions.tsv", "payouts.tsv", "jobs-more.json", "collected.tsv")
PARTS = {"D1_REFUSE": ((), (), ()), "D1_PVE": ((), ("people", "enemies", "worlds"), MISSIONS), "D1_STORY": (("D1_PVE",), ("missions",), ()), "D1_SCRIPT": (("D1_STORY",), (), ()), "D1_STRIKE": (("D1_SCRIPT",), (), ()), "D1_RAID": (("D1_STRIKE",), ("raids",), ("raidpoints.tsv", "raidloot.tsv")),
         "D1_OPEN": (("D1_PVE",), ("patrols",), ()), "D1_AREAS": (("D1_PVE",), (), ()), "D1_ESTATE": ((), ("items", "shops", "engrams", "foes", "missions", "quests"), THINGS), "D1_KILLXP": (("D1_PVE", "D1_ESTATE"), ("kinds",), ("killunits.tsv", "killxp.tsv")), "D1_PREY": (("D1_PVE", "D1_ESTATE"), ("deeds",), ("killtags.tsv", "worlds.tsv")), "D1_MEDALS": (("D1_PREY", "D1_STRIKE"), (), ()), "D1_ORBS": (("D1_PREY",), (), ()), "D1_SHELF": (("D1_PREY",), (), ("uncounted.tsv",)), "D1_GEARXP": (("D1_ESTATE",), ("gear",), ("gearxp.json",)), "D1_QUESTXP": (("D1_ESTATE",), (), ("queststeps.tsv",)), "D1_RISEN": (("D1_STORY", "D1_ESTATE"), (), ()), "D1_SOCIAL": (("D1_ESTATE",), ("social", "ranks", "tests"), ("social.tsv", "ranks.tsv", "fieldtests.tsv")),
         "D1_BEGINNING": (("D1_STORY", "D1_SCRIPT", "D1_ESTATE"), ("beginning",), ("newborn.json", "newborn-base.json"))}
FOLDERS = {"worlds": ("facts", "D1_FACTS"), "patrols": ("open", "D1_OPENDATA")}      # steps that write into the player's own folder; a test has them elsewhere
def book(user):
    try:
        with open(os.path.join(user, "worldbook.json"), encoding="utf-8") as f: x = json.load(f); return x if isinstance(x, dict) else {}
    except (OSError, ValueError): return {}
def lacks(name, user, data=None):
    """What is not there for this one, in words; empty when it can be on. A step that was cut off, or did not work with the present program, counts as not there: half a table is worse than none."""
    data = data or DATA; b = book(user); below, steps, files = PARTS[name]; o = [f"{x} ({', '.join(l[:2])})" for x in below if (l := lacks(x, user, data))]
    broken = b.get("failed") if isinstance(b.get("failed"), dict) else {}; o += [f"{s}: {'not finished' if b.get('open') == s else 'did not work'}" for s in steps if b.get("open") == s or s in broken]
    for s in steps:
        if s in FOLDERS and not any(x.endswith(".json") for d in filter(None, (os.environ.get(FOLDERS[s][1]), os.path.join(user, FOLDERS[s][0]))) for x in listing(d)): o.append(f"{FOLDERS[s][0]}: empty")
        if s == "enemies" and len(listing(os.path.join(data, "pve"))) < 3: o.append("pve: empty")      # besides the two that come along
    return o + [f for f in files if not os.path.isfile(os.path.join(data, f))]
def listing(d):
    try: return os.listdir(d)
    except OSError: return []
def wanted(e=None):
    """Those somebody wants, whether their files are there or not: for these worldbook.py makes what they need."""
    e = os.environ if e is None else e; only = e.get("D1_CRUCIBLE_ONLY") == "1"; return [k for k in PARTS if e.get(k) == "1" or e.get(k) in (None, "") and not only]
def settle(e=None, user=None, log=None, data=None):
    """Every switch 0 or 1 from here on. -> {name: what it lacks} for those that would be on and are not."""
    e = os.environ if e is None else e; user = user or e.get("D1_USER") or "."; want = wanted(e); said = {k for k in PARTS if e.get(k) in ("0", "1")}; off = {}
    for k in PARTS:
        if k in said: continue
        why = [] if k not in want else [f"{x} is 0" for x in PARTS[k][0] if e.get(x) == "0"] or lacks(k, user, data); e[k] = "01"[k in want and not why]
        if why: off[k] = why
    if log: log("beyond the Crucible: " + (" ".join(k[3:].lower() for k in PARTS if e[k] == "1") or "nothing") + "".join(f"; {k[3:].lower()} is off: {', '.join(x[:3])}" for k, x in off.items()))
    return off
KEPT = "account-before-0.1.29.json"
def keep(user, e=None):
    """Once, before a server gives things numbers of their own for the first time (D1_ESTATE): the account as it was, beside it. Never written over. -> was it done now?"""
    e = os.environ if e is None else e; a, b = os.path.join(user, "account.json"), os.path.join(user, KEPT)
    if "1" not in (e.get("D1_ESTATE"), e.get("D1_BEGINNING")) or os.path.exists(b) or not os.path.isfile(a): return False
    try: shutil.copy2(a, b + ".new"); os.replace(b + ".new", b); return True
    except OSError: return False
