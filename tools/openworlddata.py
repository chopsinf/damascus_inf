# SPDX-License-Identifier: GPL-2.0-or-later
"""What server/openworld.py has to know of a patrol: openworlddata.py OUT_FOLDER [WORLD ..] -> OUT_FOLDER/WORLD.json: beacons, the goals they give (with the squad, the thing to scan, the place), and the crashed Warsats. Out of the game's own packages, by its own names and numbers.
THIS IS GAME DATA: made on each player's own PC (D1_USER/open), never in a release. Reads only. Which records belong together was learned from Ad Astra (lovingly, Jim): patrol_missions.go, public_events.go.
A goal to kill one enemy names its squad by a number of the game's own (the record of kind 61 beside it), so nothing is matched by spelling. A thing to scan does not always say in which part of the map it stands: then the nine nearest things with a known part decide (8 of 8 as in Ad Astra's table)."""
import sys, json, os, re, collections; from pathlib import Path
H_ = Path(__file__).resolve().parent; sys.dont_write_bytecode = True; sys.path[:0] = [p for p in (os.environ.get("D1_TOOLS"), str(H_), str(H_.parent / "server")) if p]
import scriptdata as D
WORLDS = ("patrol_deltas_com01", "patrol_accel_com01", "patrol_shat_com01", "patrol_plains_com01", "hiveship_patrols_1", "plaguelands_patrol"); GOAL = re.compile(r"(?:com_)?patrol_\w+$"); EVENT = re.compile(r"(pf_event_(?:countdown\w*|tank_drop|dropship_multipoint_fallen)\[\d+\])\.(.+)$")
GOODS = re.compile(r"(chest|thorium|coils|bloom|iron|material|breech|core_ch|cs)_\w+(\[\d+\])?$")      # chests, and what grows: Spinmetal, Helium, Spirit Bloom, Relic Iron, Wormspore
def spots(t):
    """All the places of an object that can stand at several: its record's file (+0x0C) has a list of them, 0x90 bytes each, behind each the offset of its turn (four numbers) and place. []: it is no such thing."""
    b = D.T(t)
    for s in range(0, len(b) - 0x18, 8):
        n, r = D.Q(b, s + 8), D.Q(b, s + 0x10); l = s + 0x10 + r
        if not (1 < n < 400 and 0 < r < len(b) and l + 16 + 0x90 * n <= len(b)) or D.Q(b, l) != n or D.U(b, l + 8) != 0x80800406: continue
        o = []
        for e in range(l + 16, l + 16 + 0x90 * n, 0x90):
            a = e + 8 + D.Q(b, e + 8); q = D.struct.unpack_from("<7f", b, a) if 0 < a <= len(b) - 28 else (0,) * 7
            if abs(sum(x * x for x in q[:4]) - 1) > .01: return []
            o.append([round(x, 2) for x in q[4:]])
        return o
    return []
def homes(facts):
    """{record: part of the map it stands in} (+0x48 of its head; -1: it does not say), and of what enemies let fall the number a console tells when it is picked up (+0x7C: Ad Astra (lovingly, Jim), loot_pickup_incident.go, source definition +0x50; the Mind Core's own number stands there in our packages too)."""
    o, drop, thing = {}, {}, {}
    for bd in facts["bundles"]:
        d = D.T(bd["tag"])
        for e in D.block(d, 0x30, 0x808005E9, 0x28):
            for x in D.block(d, e + 0x18, 0x80804222, 4):
                h = D.T(D.U(D.T(D.U(d, x)), 0x10))
                if len(h) < 0x60: continue
                a = 0x18 + D.Q(h, 0x18)
                if a < 4 or a + 0x68 > len(h) or D.U(h, a + 0x40) != bd["group"]: continue
                k = bd["group"], h[a + 0x44], D.H(h, a + 0x46); v = D.I(h, a + 0x48)
                if v >= 0: o[k] = v
                if k[1] == 35 and len(h) >= a + 0x80: drop[k] = D.U(h, a + 0x7C)
                if k[1] == 4: thing[k] = D.U(D.T(D.U(d, x)), 0x0C)
    return o, drop, thing
def table(facts):
    at = collections.defaultdict(set); rows, where = {}, collections.defaultdict(set)
    for a, l in facts["areas"].items(): [at[t].add(int(a)) for t in l]
    for b in facts["bundles"]:
        for r in b["rows"]: k = b["group"], r["kind"], r["number"]; rows.setdefault(k, r); where[k] |= at[b["tag"]]
    home, drop, thing = homes(facts); name = {(k[0], r["name"]): k for k, r in rows.items() if r["name"]}; ctl = {k[0] for k, r in rows.items() if (r["name"] or "").endswith("._meta_objective")}
    cloud = [(next(iter({a >> 3 for a in where[k]})), p) for k, r in rows.items() if k[0] not in ctl and len({a >> 3 for a in where[k]}) == 1 for p in ([r["place"]] if r.get("place") else []) + (r.get("spawns") or [])]
    def part(k):
        if k in home: return home[k]
        p = rows[k].get("place"); l = sorted((sum((x - y) ** 2 for x, y in zip(q, p)), z) for z, q in cloud)[:9] if p else []; return collections.Counter(z for _, z in l).most_common(1)[0][0] if l else -1
    ref = lambda k: [f"{k[0]:08x}", k[1], k[2]]; squads = {r["ident"]: k for k, r in sorted(rows.items(), key=lambda x: "comet" not in (x[1]["name"] or "")) if k[1] == 1 and r.get("ident")}      # a target to be killed is there twice under one number, plain and "comet": the one real patrol on record had the plain one (Ad Astra (lovingly, Jim), 2026-10-05-patrol-missions.md). When the other was taken is not known
    def squad(k): r = rows[k]; return dict(key=ref(k), name=r["name"], bodies=r["bodies"], area=min(where[k], default=-1))
    o = dict(meta=None, beacons=[], goals=[], warsats=[], walkers=[], crews=[], goods=[], tasks={f"{k[0]:08x}:{k[2]}": [x[1] for x in r["tasks"]] for k, r in rows.items() if k[1] == 3 and r.get("tasks")})
    for k, r in rows.items():
        n = r["name"] or ""
        if k[1] == 32 and n.endswith("._meta_objective"): o["meta"] = ref(k)
        elif k[1] == 4 and re.match(r"patrol_terminal\w*\._terminal$", n): o["beacons"].append(dict(key=ref(k), name=n.split(".")[0], token=r.get("ident", 0), place=r.get("place"), part=part(k)))
        elif k[1] == 32 and k[0] in ctl and n.endswith("._player_objective") and GOAL.match(m := n.split(".")[0]):
            f = lambda x: name.get((k[0], m + x)); g = dict(key=ref(k), name=m, text=r.get("ident", 0)); nav = f("._nav_point"); q = f("._squad"); t = f("._placement._object")
            if nav: g["nav"] = ref(nav)
            if q and rows[q].get("ident") in squads:
                s = squads[rows[q]["ident"]]; stem = re.sub(r"\._squad\[\d+\]$", "", rows[s]["name"]); l = [x for x, y in rows.items() if x[0] == s[0] and x[1] == 1 and x != s and re.fullmatch(re.escape(stem) + r"\._squad\[\d+\]", y["name"] or "")]
                g.update(sort="target", target=squad(s), others=[squad(x) for x in sorted(l)], part=min(where[s], default=-8) >> 3)
            elif t and f("._placement._object_filter"): g.update(sort="scan", token=rows[t].get("ident", 0), thing=ref(t), filter=ref(f("._placement._object_filter")), shown=ref(f("._object")) if f("._object") else None, off=ref(f("._nav_excl")) if f("._nav_excl") else None, place=rows[t].get("place"), part=part(t))
            elif re.match(r"patrol_kill_(enemy|any)", m): g["sort"] = "kills"
            elif f("._sighting_trigger") and f(".pm_bubble"):      # a place to walk into: the monitor (kind 28) names the volume itself
                w = f(".pm_bubble"); g.update(sort="sight", monitor=ref(w), part=home.get(w, -1), **{x: ref(k_) for x, k_ in (("attract", f("._seq_attract")), ("ping", f("._seq_enter_ping"))) if k_})
            elif re.match(r"(com_)?patrol_loot_", m) and (l := sorted(x for x, y in rows.items() if x[0] == k[0] and x[1] == 35 and (y["name"] or "").startswith(m + "._loot["))): g.update(sort="loot", drops=[[ref(x), drop.get(x, 0)] for x in l])
            elif re.match(r"(com_)?patrol_race_", m) and (l := [(x, name[k[0], y["name"].replace("._player_trigger", "._checkpoint")]) for x, y in sorted(rows.items()) if x[0] == k[0] and x[1] == 29 and (y["name"] or "").startswith(m + "._patrol_race_trigger") and (k[0], y["name"].replace("._player_trigger", "._checkpoint")) in name]):
                p = collections.Counter(part(c) for _, c in l).most_common(1)[0][0]; nav = f("._nav_pt"); g.update(sort="race", gates=[[ref(x), ref(c)] for x, c in l], part=p, **({"nav": ref(nav)} if nav else {}))
            else: g["sort"] = "other"
            o["goals"].append(g)
    for k, r in sorted(rows.items()):
        if k[1] == 4 and GOODS.match(r["name"] or "") and k in thing and (l := spots(thing[k])): o["goods"].append(dict(key=ref(k), name=r["name"], chest=bool(re.match("chest|cs_(?!mat)", r["name"])), areas=sorted(where[k]), places=l))
    ev = collections.defaultdict(dict)
    for k, r in rows.items():
        m = EVENT.match(r["name"] or "")
        if m: ev[k[0], m[1]][m[2]] = k
    for (g, n), p in sorted(ev.items()):
        if all(x in p for x in ("pf_preset.po_event_tank", "sq_tank", "obj_tank")):      # a Fallen Walker, with those who come with it
            q = rows[p["sq_tank"]]; o["walkers"].append(dict(name=n, area=min(where[p["sq_tank"]]), place=q["spawns"][0], objective=ref(p["pf_preset.po_event_tank"]), squad=squad(p["sq_tank"]), waves=[[squad(p[x]) for x in ("sq_tank_minions", "sq_tank_fodder") if x in p]], aim=ref(p["obj_tank"]), tasks=rows[p["obj_tank"]].get("tasks", []),
                talk={x: ref(p["pf_preset.seq_tank_" + x + "_generic"]) for x in ("announce", "engage", "complete_gold", "complete_failure") if "pf_preset.seq_tank_" + x + "_generic" in p})); continue
        if "pf_preset.po_event_dropship_multipoint" in p:      # extraction crews: one after the other, each at a point of its own
            l = [[p.get(f"pf_point[{i}].{x}") for x in ("sq_event_dropship_troops", "obj_event_dropship_pt", "o_event_dropship_beacon_pt", "pt_event_dropship")] for i in range(9) if f"pf_point[{i}].sq_event_dropship_troops" in p]
            if l and all(all(x) for x in l): o["crews"].append(dict(name=n, area=min(where[l[0][0]]), objective=ref(p["pf_preset.po_event_dropship_multipoint"]), points=[dict(squad=squad(q), aim=ref(a), tasks=rows[a].get("tasks", []), mark=ref(b), place=rows[b]["place"], near=ref(t)) for q, a, b, t in l],
                talk={x: ref(p["pf_preset.seq_glimmer_" + x + "_generic"]) for x in ("announce", "engage", "update_wave", "complete_gold", "complete_failure") if "pf_preset.seq_glimmer_" + x + "_generic" in p}))
            continue
        need = ("pf_preset.po_event_countdown", "o_event_countdown_object_spawner", "o_event_countdown_beacon", "o_event_countdown_ghost", "_object_filter", "pm_event_countdown_sudden_death")
        if any(x not in p for x in need) or not (aim := p.get("obj_event") or p.get("obj_event_enemy_enter")): continue
        w = collections.defaultdict(list)
        for x, k in sorted(p.items()):
            if m := re.search(r"_wave\[(\d+)\]$", x): w[int(m[1])].append(squad(k))
        s = p[need[1]]; o["warsats"].append(dict(name=n, group=f"{g:08x}", area=min(where[s]), place=rows[s].get("place"), objective=ref(p[need[0]]), spawner=ref(s), beacon=ref(p[need[2]]), ghost=ref(p[need[3]]), filter=ref(p[need[4]]), monitor=ref(p[need[5]]), aim=ref(aim), tasks=rows[aim].get("tasks", []), covers=[ref(k) for x, k in sorted(p.items()) if x.startswith("o_warsat_cover")], waves=[w[i] for i in sorted(w)],
            talk={x: ref(p["pf_preset.seq_warsat_" + x + "_generic"]) for x in ("announce", "engage", "complete_gold", "complete_failure") if "pf_preset.seq_warsat_" + x + "_generic" in p}))
    return o
if __name__ == "__main__":
    out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True); facts = Path(os.environ["D1_FACTS"])      # made by scriptdata.py
    for w in sys.argv[2:] or WORLDS:
        t = table(json.loads((facts / (w + ".json")).read_text(encoding="utf-8"))); (out / (w + ".json")).write_text(json.dumps(t, separators=(",", ":")), encoding="utf-8"); c = collections.Counter(g["sort"] for g in t["goals"]); print(f"{w}: {len(t['beacons'])} beacons in {len({b['part'] for b in t['beacons']})} parts, goals {dict(c)}, {len(t['warsats'])} Warsats in areas {sorted(x['area'] for x in t['warsats'])}, {sum(x['chest'] for x in t['goods'])} chests, {sum(not x['chest'] for x in t['goods'])} materials, meta {t['meta']}")
