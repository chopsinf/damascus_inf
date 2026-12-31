# SPDX-License-Identifier: GPL-2.0-or-later
"""Experience for a finished step of a quest (D1_QUESTXP): data/queststeps.tsv. Our cards say "Experience" without a number, the real servers knew it. To the character and the subclass, never cut by level (Project Tiger, xp_bridge.rs; GPL-2.0-or-later).
Each step, and each goal that pays by itself, once for a character, whatever is given up, taken again or played again: career "steps" in account.json. What a character had behind it before this was there counts as paid.
Known gap: a quest given up before that left no trace, so its steps pay if it is taken again.
With it the missions whose amount the recordings show apart from their step give that amount, and the first time counts by level like a kill (kills.py)."""
import os
import objects
ON = os.environ.get("D1_QUESTXP") == "1"
def read():
    steps, worlds = {}, {}
    with open(os.path.join(objects.HERE, "data", "queststeps.tsv"), encoding="utf-8") as f:
        for r in (l.rstrip("\n").split("\t") for l in f):
            if r[0].isdigit(): steps[int(r[0]), r[1]] = int(r[2])
            elif r[0] == "mission": worlds[r[1]] = int(r[2])
    return steps, worlds
def table():
    try: return objects.once(os.path.join(objects.HERE, "data", "queststeps.tsv"), read)
    except (OSError, ValueError, IndexError): return {}, {}
def on(): return ON and objects.ESTATE and bool(table()[0])
def mission(world):
    """What a mission gives the first time, or None: as it was."""
    return table()[1].get(world) if on() else None
def paid(player, now=None):
    """The steps that were paid. The first time: all that lie behind what it carries, and those of finished quests; now: the one this is asked for, which has just been reached."""
    import career, jobs
    k = career.of(player)
    if "steps" not in k:
        at = {i["line"][0]: i["line"][1] for j in jobs.held(player) if (i := jobs.item(j["c"])) and i.get("line")}; over = {v for v, n in jobs.finished(player).items() if n == 0xFFFFFFFF}; l = []
        for c, g in table()[0]:
            i = jobs.item(c); v, n = (i.get("line") or (None, 0))[:2] if i else (None, 0)
            if v in over or v in at and n < at[v]: l.append(f"{c}:{g}")
        for j in jobs.held(player): l += [f"{j['c']}:{g}" for g, a in enumerate(j["at"]) if (j["c"], str(g)) in table()[0] and a >= jobs.item(j["c"])["need"][g][1]]      # a goal that was reached already
        k["steps"] = [x for x in l if x != now]
    return k["steps"]
def pay(player, c, goal="-", log=print):
    """Called with the player's lock held, before what else belongs to the deed. -> how much"""
    if not on() or not player.slots: return 0
    name = f"{c}:{goal}"; n, l = table()[0].get((int(c), str(goal)), 0), paid(player, name)
    if not n or name in l: return 0
    import career
    l.append(name); career.learn(player, n); log(f"   QUEST STEP: {name}: {n} experience"); return n
