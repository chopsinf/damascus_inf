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
def spots(t):
    """All the places of an object that can stand at several: in its record's file (+0x0C), 0x90 bytes each, behind each the offset of its turn (four numbers) and place. Fewer than two, or no such list: []."""
    b = T(t)
    for s in range(0, len(b) - 0x18, 8):
        n, r = Q(b, s + 8), Q(b, s + 0x10); l = s + 0x10 + r
        if not (1 < n < 400 and 0 < r < len(b) and l + 16 + 0x90 * n <= len(b)) or Q(b, l) != n or U(b, l + 8) != 0x80800406: continue
        o = []
        for e in range(l + 16, l + 16 + 0x90 * n, 0x90):
            a = e + 8 + Q(b, e + 8); q = struct.unpack_from("<7f", b, a) if 0 < a <= len(b) - 28 else (0,) * 7
            if abs(sum(x * x for x in q[:4]) - 1) > .01: return []
            o.append([round(x, 2) for x in q[4:]])
        return o
    return []
def fits(b, f, cls, n):
    """The same kind of list with its number and class in front of it and no mark (the record of a destination)."""
    k = Q(b, f)
    if not k: return []
    h = f + 8 + Q(b, f + 8)
    if Q(b, h) != k or U(b, h + 8) != cls: raise ValueError(f"list at {f:x}: {Q(b, h)} {k} {U(b, h + 8):x}")
    return [h + 16 + i * n for i in range(k)]
family = lambda i: S.best[i][1].name.rsplit("_", 2)[0]
lands, landed = {}, {}
def landing(name, parts):
    """Where people begin on a map: -> {part: ({other part: [names of the doors between the two]}, {name: a place of it})}, only names that have points in that very part: any other one is a black screen.
    The record of the destination has its volumes (0 a part, 1 a door between parts) and each part's list of doors; a set of starting points hangs on an object, and a table of objects says by a mask of volumes where it belongs. A door's name is on the points just inside it, on either side.
    Read by Project Tiger (d1-oracle crossing_derive.rs and spawn_points.rs, GPL-2.0-or-later); that the table's mask counts those same volumes is our own finding (30 Dec 2026)."""
    if not lands:
        for i in S.best:
            P = S.package(i); base = 0x80000000 | ((i >> 10) + 1) << 23 | (i & 0x3FF) << 13
            for e, x in enumerate(P.entries):
                if x[0] == 0x80800636: d = T(base + e); lands.setdefault(U(d, 0x10), []).append((i, d))
    called = lambda d: [U(d, Q(d, 0x30) + 0x40 + 0xA0 * k) for k in range(Q(d, 0x28))]; l = [x for x in lands.get(name, ()) if all(n == dict(enumerate(called(x[1]))).get(k) for k, n in parts)]      # the Moon has a second record for its raid: the one with all of the world's parts
    if len(l) != 1: l and print(f"{len(l)} maps are called {name:08x}"); return {}
    i, d = l[0]; key = i, name
    if key in landed: return landed[key]
    own, sets, tables = {}, {}, []
    for j in S.best:
        if family(j) != family(i): continue
        P = S.package(j); base = 0x80000000 | ((j >> 10) + 1) << 23 | (j & 0x3FF) << 13
        for e, x in enumerate(P.entries):
            if x[0] == 0x80800701 and x[4] >= 0x30: b = S.tag(base + e); sets[base + e] = {U(b, o + 0x20): [round(v, 1) for v in struct.unpack_from("<3f", b, o + 0x10)] for o in fits(b, 8, 0x80800500, 48)}
            elif x[0] == 0x808009A2: own[base + e] = S.tag(base + e)
            elif x[0] == 0x80800343: tables.append(S.tag(base + e))
    words = lambda b: set(struct.unpack_from(f"<{len(b) // 4}I", b)); own = {k: words(b) & set(sets) for k, b in own.items()}; vol = [(U(d, e + 8), H(d, e + 12), I(d, e + 16)) for e in fits(d, 0x18, 0x808006DB, 0x18)]; here = collections.defaultdict(dict)
    for b in tables:
        m = int.from_bytes(b[8:24], "little")
        for o in words(b) & own.keys():
            for v, (_, k, part) in enumerate(vol):
                if m >> v & 1 and k == 0: [here[part].update({n: p for n, p in sets[q].items() if n != NONE}) for q in own[o]]
    t = Q(d, 0x30) + 0x40; doors = [{H(d, e) for e in fits(d, t + 0xA0 * k + 8, 0x80800442, 2)} for k in range(Q(d, 0x28))]
    landed[key] = r = {k: ({j: l for j, y in enumerate(doors) if j != k and (l := sorted(vol[v][0] for v in x & y if vol[v][0] in here[k]))}, here[k]) for k, x in enumerate(doors)}; return r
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
    try: l = landing(U(b, 0x38), [(p["bubble"], p["name"]) for p in parts])
    except (ValueError, struct.error, KeyError, IndexError) as e: l = {}; print(f"where people begin on {scenario:08x} was not read: {e!r}")      # they come back as before
    [p.update(doors=l[p["bubble"]][0], starts=l[p["bubble"]][1]) for p in parts if p["bubble"] in l]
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
                elif k == 4 and "place" not in f: z = U(T(U(d, x)), 0x0C); p = spot(z); l = spots(z) if p else []; p and f.update(place=p); l and f.update(places=l)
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
