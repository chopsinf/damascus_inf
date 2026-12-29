# SPDX-License-Identifier: GPL-2.0-or-later
"""The steps of a quest that end by a deed and not at a counter: an activity finished, a level reached, the thing just given put on. The game does not say which deed that is, its servers knew. The table data/steps.tsv (tools/stepbook.py) and the rules here are after Ad Astra (lovingly, Jim): v2/internal/investment/quest_objective_events.go.
Only what is carried goes on, and only the goal the deed belongs to: nothing is made up for after the fact. A level counts at once if it is there already, as with them. D1_QUESTS=old: nothing of this."""
import os
import jobs, objects
FILE = os.path.join(objects.HERE, "data", "steps.tsv")
def read():
    r = {}
    with open(FILE, encoding="utf-8") as f:
        for x in (l.rstrip("\n").split("\t") for l in f if l[:1] not in "#\n"):
            if x[0] != "trigger": r.setdefault(int(x[2]), []).append((x[0], x[1], int(x[3])))
    return r
def table():
    try: return objects.once(FILE, read) if jobs.QUESTS != "old" else {}
    except (OSError, ValueError): return {}
def _go(player, true, log):
    """Every carried step with a goal for which true(kind, what) holds goes on; finished ones make room for the next at once. -> True if something changed"""
    any_ = False
    with player.lock:
        T = table()
        for j in list(jobs.held(player)):
            i = jobs.item(j["c"]); l = [g for kind, what, g in T.get(j["c"], ()) if j["at"][g] < i["need"][g][1] and true(kind, what)] if i else []
            if not l: continue
            any_ = True; at = list(j["at"])
            for g in l: at[g] = i["need"][g][1]
            j["at"] = at; log(f"   JOBS: {i['name']} {at} of {[n for _, n in i['need']]}")
            if jobs.done(j) and jobs.item(i["next"]):
                k = jobs.held(player); k[next(n for n, x in enumerate(k) if x is j)] = dict(jobs.new(i["next"]), s=j.get("s")); player.tell(jobs.ID + j["c"], 11); player.tell(jobs.ID + i["next"], 4); log(f"   JOBS: next step {jobs.item(i['next'])['name']}")
            elif jobs.done(j): log(f"   JOBS: {jobs.end(player, jobs.ID + j['c'])}")
        if any_: player.save()
    return any_
def finished(player, world, log=print):
    """An activity was played to its end; world: its name in activities.tsv. One that was left or lost is none. One deed is one step: a next step that wants the same world again waits for the next time."""
    return _go(player, lambda kind, what: kind == "activity" and what == world, log)
def look(player, level=40, log=print):
    """What can be seen on the character itself: its level and what it wears. After a quest was picked up or a step ended, and after something was put on; goes on as long as one leads to the next."""
    worn = {str(c) for c in player.gear.values()}; r = False
    for _ in range(12):
        if not _go(player, lambda kind, what: kind == "level" and level >= int(what) or kind == "equip" and bool(worn & set(what.split(","))), log): break
        r = True
    return r
