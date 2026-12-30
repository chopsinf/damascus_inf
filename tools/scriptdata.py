# SPDX-License-Identifier: GPL-2.0-or-later
"""What the mission scripts (server/script) have to know of a world, out of the game's own packages: scriptdata.py OUT_FOLDER [WORLD ..] [new] -> OUT_FOLDER/WORLD.json, only for worlds that have a script (all: "all").
Every record's kind, number and name; of squads their bodies, named ones and spawn points; of objectives the tasks; of sequences and films their length; of objects the place; every area (8 times its map part's number + its state) with what is loaded there, and the films that only a state of their own holds.
THIS IS GAME DATA: made on each player's own PC (D1_USER/facts), never in a release or the source zip (tools/checkzip.py). Reads only.
Written after Project Tiger's d1-oracle/src/bs_bundles.rs and sensor_type4_derive.rs (GPL-2.0-or-later), the first itself after Blam Network's bullshcript (MIT)."""
import sys, struct, json, os, time, collections; from pathlib import Path
H_ = Path(__file__).resolve().parent; sys.dont_write_bytecode = True; sys.path[:0] = [str(H_ / "ui"), str(H_.parent / "server")]; import pkg
S = pkg.Set(); U = lambda b, o: struct.unpack_from("<I", b, o)[0]; I = lambda b, o: struct.unpack_from("<i", b, o)[0]; H = lambda b, o: struct.unpack_from("<H", b, o)[0]; Q = lambda b, o: struct.unpack_from("<q", b, o)[0]; NONE = 0x811C9DC5
def block(b, f, cls, n):
    """A list inside a file: where each of its elements begins."""
    k = Q(b, f)
    if not k: return []
    h = f + 8 + Q(b, f + 8)
    if U(b, h - 4) != 0x80800184 or cls and U(b, h + 8) != cls or Q(b, h) != k: raise ValueError(f"list at {f:x}: {U(b, h - 4):x} {U(b, h + 8):x} {Q(b, h)} {k}")
    return [h + 16 + i * n for i in range(k)]
def text(b, f):
    r = Q(b, f)
    if not r: return ""
    a = f + r; return b[a:b.find(b"\0", a)].decode("latin1")
tags, squads = {}, {}
def T(t):
    if t not in tags: tags[t] = S.tag(t)
    return tags[t]
def squad(t):
    if t not in squads:
        b = T(t); m = block(b, 0x20, 0x808014D6, 0x38); squads[t] = dict(names=[U(b, e) for e in m], bodies=[len(block(b, e + 8, 0x80801348, 16)) for e in m], spawns=[[round(x, 2) for x in struct.unpack_from("<3f", b, e)] for e in block(b, 0x30, 0x8080132B, 0x30)])
    return squads[t]
def spot(t):
    """Where an object stands: its record names the object's file (+0x0C), and in there the list of its placements stands behind its name: a turn (four numbers) and the place."""
    try:
        b = T(t)
        for s in range(0, len(b) - 0x18, 8):
            n, r = Q(b, s + 8), Q(b, s + 0x10)
            if 0 < n < 64 and 0 < r < len(b):
                l = s + 0x10 + r
                if l + 32 < len(b) and Q(b, l) == n and U(b, l + 8) == 0x80800406:
                    e = l + 16; a = e + 8 + Q(b, e + 8)
                    if 0 < a < len(b) - 32: p = struct.unpack_from("<3f", b, a + 16); return [round(x, 2) for x in p] if all(abs(x) < 1e5 for x in p) else None
    except (ValueError, struct.error, KeyError, IndexError): pass
def world(scenario):
    b = T(scenario); parts, areas, order = [], {}, []
    for i, e in enumerate(block(b, 0x48, 0x8080060C, 0x18)):
        for j, x in enumerate(block(b, e + 8, 0x808006A8, 0x3C)):
            try: s = T(U(T(U(b, x + 0x34)), 0x1C)); l = [U(s, y) for f in (8, 0x18, 0x28) for y in block(s, f, 0x808040D3, 4)]
            except (ValueError, struct.error, KeyError):
                if not j: raise
                continue
            if not j: parts.append(dict(bubble=i, name=U(b, e), tags=l))
            areas[8 * i + j] = l; order += [t for t in l if t not in order]
    raw, facts, cells = [], collections.defaultdict(lambda: collections.defaultdict(dict)), collections.defaultdict(lambda: collections.defaultdict(set)); films = collections.defaultdict(set)
    for t in order:
        d = T(t); g = U(d, 12); rows = [(d[e], text(d, e + 8)) for e in block(d, 0x18, 0x808007D3, 0x10)]
        for e in block(d, 0x30, 0x808005E9, 0x28):
            for x in block(d, e + 0x18, 0x80804222, 4):
                h = T(U(T(U(d, x)), 0x10))
                if len(h) < 0x60: continue
                a = 0x18 + Q(h, 0x18)
                if a < 4 or a + 0x68 > len(h) or U(h, a - 4) in (0x80800633, 0x8080067A, 0x808008B0, 0x808007CF) or U(h, a + 0x40) != g: continue
                k, n = h[a + 0x44], H(h, a + 0x46); f = facts[g][n]
                if U(h, a + 0x50) != NONE: f["ident"] = U(h, a + 0x50)
                if k == 1: f.update(squad(U(h, a + 0x68)))
                elif k == 2: cells[g][H(h, a + 0x6E)].add(U(h, a + 0x74))
                elif k == 3: nm = [U(h, x) for x in block(h, a + 0x68, 0x80800070, 4)]; f["tasks"] = [[nm[i + 1] if i + 1 < len(nm) else 0, I(h, y + 12)] for i, y in enumerate(block(h, a + 0x78, 0x8080050B, 0x28))]
                elif k == 4 and "place" not in f: p = spot(U(T(U(d, x)), 0x0C)); p and f.update(place=p)
                elif k == 5: f["seconds"] = round(struct.unpack_from("<f", h, a + 0x6C)[0], 2); f["blueprint"] = U(h, a + 0x68) != 0xFFFFFFFF
                elif k == 6: films[g, n].add(t)
                elif k == 29 and I(h, a + 0x48) >= 0: f["home"] = sorted({*f.get("home", ()), I(h, a + 0x48)})      # the parts of the map it stands in: a console takes its arming only there
        raw.append((t, g, rows))
    out = []
    for t, g, rows in raw:
        L = []
        for n, (k, name) in enumerate(rows):
            r = dict(kind=k, number=n, name=name, **facts[g][n])
            if k == 1 and cells[g][n]: r["named"] = sorted(cells[g][n])
            L.append(r)
        out.append(dict(tag=t, group=g, rows=L))
    where = {k: sorted(a for a, l in areas.items() if v & set(l)) for k, v in films.items()}
    return dict(bubbles=parts, bundles=out, areas={str(a): l for a, l in areas.items()}, films={f"{g}/{n}": l for (g, n), l in where.items()})
if __name__ == "__main__":
    out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True); a = sys.argv[2:]; new = "new" in a; want = {x for x in a if x not in ("new", "all")}; t0 = time.time(); n = bad = 0
    with open(H_.parent / "server/data/worlds.tsv", encoding="utf8") as f: lines = [l.split("\t") for l in f if l[0] != "#"][1:]
    names = {}      # the packages say themselves what a world's file is called; worlds.tsv can be of another build
    for i in sorted(S.best):
        try: P = S.package(i)
        except Exception: continue
        for x in P.named:
            if x[2].endswith(":scenario_client"): names[x[2][:-16]] = x[0] if x[0] >> 31 else x[1]
    if not want and "all" not in a: import script; want = set(script.pack().start)
    for l in lines:
        w = l[0]; s = names.get(w, int(l[1], 16)); p = out / (w + ".json")
        if want and w not in want or p.exists() and not new: continue
        try:
            r = world(s); q = p.with_suffix(".new"); q.write_text(json.dumps(r, separators=(",", ":")), encoding="utf-8"); os.replace(q, p); n += 1; c = collections.Counter(x["kind"] for b in r["bundles"] for x in b["rows"]); print(f"{w}: {len(r['areas'])} areas, {len(r['bundles'])} bundles, {sum(c.values())} records, {c[1]} squads, {sum('place' in x for b in r['bundles'] for x in b['rows'])} of {c[4]} objects placed, {time.time() - t0:.0f} s", flush=True)
        except Exception as e: bad += 1; print(f"{w}: NOT READ, {e!r:.150}", flush=True)
        if len(tags) > 60000: tags.clear()
    print(f"{n} worlds in {time.time() - t0:.0f} s, {bad} bad")
