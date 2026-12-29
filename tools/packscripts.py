# SPDX-License-Identifier: GPL-2.0-or-later
"""Project Tiger's mission scripts (packs-authored/bungiescript: destiny1 MIT, overlay GPL-2.0-or-later; both with their notes left in) as one file for the server: packscripts.py THEIR_FOLDER [OUT = server/data/scripts.zip]. Reads texts only, runs nothing.
In it: every script (where both have one, the overlay's), index.json {"decl": {name: file}, "bundle": {group: [files]}, "start": {world: file}, "own": [folders of one world], "phases": {file: ..}}, names.json (what the engine's own classes are called), tasks.json."""
import sys, os, json, re, zipfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "server"))
from script import lang
V = "v56578_17_04_12_1251_evil"
def folder(p): x = p.split("/"); return "/".join(x[:3]) + "/" if len(x) >= 4 and x[0] == "es" else None
def collect(top):
    b = top + "/packs-authored/bungiescript"; text = {}
    for root in (f"{b}/destiny1/{V}", f"{b}/overlay/destiny1/{V}"):
        for d, _, fs in os.walk(root):
            for f in fs:
                if f.rsplit(".", 1)[-1] in ("bs", "es", "esp", "esu"):
                    p = os.path.join(d, f).replace("\\", "/")
                    with open(p, encoding="utf-8") as x: text[p[len(root)+1:]] = x.read()
    sleepy, many = set(), set(); ix = dict(decl={}, bundle={}, start={}, own=set(), phases={})
    alldecls = []
    for r in sorted(text):
        for d in (l := lang.parse(text[r], r)):
            ix["decl"].setdefault(d.name, r)
            if d.bundle is not None: ix["bundle"].setdefault(str(d.bundle), []).append(r)
            if d.start:
                if folder(r): ix["own"].add(folder(r))
                for a in d.start.activities: ix["start"].setdefault(a, r)
                ix["phases"][r] = dict(first=d.start.slice[0] if d.start.slice else None, time=d.start.time, spawns=d.start.transition, regions=d.start.regions, rows=[[n[0], n[1], sl[0] if sl else None, row] for n, sl, row in d.start.phases])
        alldecls += l
        if r.endswith(".es"):
            s = r.rsplit("/", 1)[-1][:-3]; h = int(s[8:], 16) if re.fullmatch("unknown_[0-9a-f]{8}", s) else lang.fnv(s); l = ix["bundle"].setdefault(str(h), []); r in l or l.append(r)
    lang.sleepers(alldecls, sleepy, many); ix.update(sleepy=sorted(sleepy), many=sorted(many)); ix["own"] = sorted(ix["own"]); load = lambda p: json.load(open(p, encoding="utf-8")); o = f"{b}/overlay/destiny1/{V}"
    names = {x["name"]: [x["kind"], x["path"]] for x in load(top + "/server/crates/d1-bungiescript/data/import_registry.json")}; tasks = {k: v for k, v in load(o + "/task_names.json").items() if k[0] != "#"}; loot = {k: v["squad_dead"] for k, v in load(o + "/loot_stand_ins.json").items() if k[0] != "#"}
    return text, ix, names, tasks, loot
if __name__ == "__main__":
    out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(lang.__file__), "..", "data", "scripts.zip"); text, ix, names, tasks, loot = collect(sys.argv[1].replace("\\", "/").rstrip("/"))
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        def add(n, t): i = zipfile.ZipInfo(n, (2026, 12, 27, 0, 0, 0)); i.compress_type = zipfile.ZIP_DEFLATED; z.writestr(i, t)
        for n, j in (("index.json", ix), ("names.json", names), ("tasks.json", tasks), ("loot.json", loot)): add(n, json.dumps(j, separators=(",", ":"), sort_keys=True))
        for r in sorted(text): add(r, text[r])
    print(f"{len(text)} scripts, {os.path.getsize(out)} bytes: {os.path.abspath(out)}")
