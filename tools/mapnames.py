"""What every object of every Crucible map is called, straight from the game's packages: server/data/names.json = {world: {record number: name}}. mapnames.py [write] [WORLD]"""
import sys, struct, json, os, collections; H = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.path.join(H, 'ui'), H, os.path.join(H, '..', 'server')]; import pkg, host
S = pkg.Set(); q = lambda b, o: struct.unpack_from('<Q', b, o)[0]
def names(t):
    """A map's record file: at +0x50 how many, then (kind, where its name lies)."""
    d = S.tag(t); o = []
    for i in range(q(d, 0x50)):
        a = 0x60 + 16 * i; p = a + 8 + q(d, a + 8); o.append((q(d, a), d[p:d.find(b'\0', p)].decode('latin1')))
    return o
def near(t, group):
    """The record file by its own ID: in a few packages the numbers differ a little from the PS4's, which the bundle table is from."""
    for k in sorted(range(-400, 401), key=abs):
        try:
            d = S.tag(t + k)
            if len(d) > 0x70 and struct.unpack_from('<I', d, 12)[0] == group and any('pvp_controller' in v for _, v in names(t + k)): return names(t + k)
        except Exception: pass
u = lambda d, o: struct.unpack_from("<I", d, o)[0]
def bundle(w):
    """The map's record file and its group."""
    s=next(x for x in host.SLICES if x["world"]==w and x["slice_set"]=="0"); tags=[t for c in("global","authoritative","private") for t in s[c].split(",") if t!="-"]
    for b in host.BUNDLES:
        if b["bundle_tag"] in tags:
            t0=int(b["bundle_tag"],16); g=int(b["group"],16)
            for k in sorted(range(-400,401),key=abs):
                try:
                    d=S.tag(t0+k)
                    if len(d)>0x70 and u(d,12)==g and any('pvp_controller' in v for _,v in names(t0+k)): return t0+k,g
                except Exception: pass
def entries(bt,g,want=4):
    """(kind, number, description) of everything in it: records, spawn points, landing spots."""
    d=S.tag(bt); i=0
    while True:
        i=d.find(struct.pack('<II',0x80804222,0),i+1)
        if i<0: return
        n=u(d,i-8)
        for t in struct.unpack_from(f'<{n}I',d,i+8):
            e=S.tag(u(S.tag(t),12)); f=e.find(struct.pack('<I',g))
            while f>=0 and e[f+4] != want: f=e.find(struct.pack('<I',g),f+4)
            if f>=0: yield e[f+4]|e[f+5]<<8, struct.unpack_from('<H',e,f+6)[0], e
def places(e):
    """Where a thing can stand: a rotation of length 1, then x y z 1."""
    o=[]
    for q in range(0,len(e)-31,4):
        r=struct.unpack_from('<8f',e,q)
        if u(e,q+28)==0x3f800000 and abs(sum(x*x for x in r[:4])-1)<1e-3 and all(abs(x)<2000 for x in r[4:7]) and any(abs(x)>.01 for x in r[4:7]): o.append((q,[round(x,2) for x in r[4:7]]))
    return o
def rift(w):
    """Rift's things: {"group", "names": {name: number}, "places": {name: [x, y, z]}}. On 13 maps they stand in the same file as the match's other things, on the others in a file of their own."""
    r = host.records(w, 0); kinds = {(x[0], x[2]): x[1] for x in r}; s = next(x for x in host.SLICES if x["world"] == w and x["slice_set"] == "0"); tags = [t for c in ("global", "authoritative", "private") for t in s[c].split(",") if t != "-"]
    for b in host.BUNDLES:
        if b["bundle_tag"] not in tags: continue
        t0, g = int(b["bundle_tag"], 16), int(b["group"], 16)
        for k in sorted(range(-400, 401), key=abs):
            try:
                d = S.tag(t0 + k); n = names(t0 + k) if len(d) > 0x70 and u(d, 12) == g else ()
            except Exception: continue
            if not n: continue
            o = {v: i for i, (c, v) in enumerate(n) if v.startswith("singularity.") and kinds.get((g, i)) == c}
            if "singularity.flag_object" in o: return {"group": g, "names": o, "places": {n[i][1]: p[0][1] for kk, i, e in entries(t0 + k, g, 4) if kk == 4 and i < len(n) and n[i][1] in o and (p := places(e))}}
            break
def world(w):
    s = next(x for x in host.SLICES if x["world"] == w and x["slice_set"] == "0"); tags = [t for c in ("global", "authoritative", "private") for t in s[c].split(",") if t != "-"]
    r = host.records(w, 0); best = None
    for b in host.BUNDLES:
        if b["bundle_tag"] not in tags: continue
        n = near(int(b["bundle_tag"], 16), int(b["group"], 16))
        if n: best = (int(b["group"], 16), n)
    if not best: return None
    g, n = best; mine = sorted((x[2], x[1]) for x in r if x[0] == g); return {"group": g, "names": {i: n[i][1] for i, k in mine if i < len(n)}, "wrong": [(i, k, n[i]) for i, k in mine if i >= len(n) or n[i][0] != k]}
if __name__ == "__main__" and "rift" in sys.argv:      # mapnames.py rift: server/data/rift.json
    O = {w: x for w in sorted({s["world"] for s in host.SLICES if s["world"].startswith("pvp_") and s["slice_set"] == "0"}) if (x := rift(w))}; json.dump(O, open("server/data/rift.json", "w"), separators=(",", ":")); print(len(O), "maps")
elif __name__ == "__main__":
    A = [a for a in sys.argv[1:] if a != "write"]; O = {}
    for w in A or sorted({s["world"] for s in host.SLICES if s["world"].startswith("pvp_") and s["slice_set"] == "0"}):
        try: x = world(w)
        except Exception as e: x = None; print(w, "error", e)
        if not x: print(w, "no match objects"); continue
        O[w] = x; N = x["names"]; f = lambda t: [i for i, v in N.items() if t in v]
        print(f"{w}: {len(N)} objects, kinds wrong {len(x['wrong'])} | heavy {f('heavy_ammo_spawner')} neutral {f('neutral_heavy')} special {f('.special_ammo[')}")
        if A: [print("  ", i, v) for i, v in N.items()]
    P = {}
    for w in O:
        bt, g = bundle(w); N = [x for _, x in names(bt)]; P[w] = {}
        for k in (4, 47):
            for kk, i, e in entries(bt, g, k):
                if kk == k and i < len(N) and (at := places(e)): P[w][N[i]] = [x for _, x in at]
        print(f"{w}: places of {len(P[w])} things, {sum(x.startswith('spawnpoint') for x in P[w])} spawn points, heavy {P[w].get('heavy_ammo_manager.heavy_ammo_spawner[0]')}")
    if "write" in sys.argv:
        json.dump(P, open("server/data/places.json", "w"), separators=(",", ":")); json.dump({w: {"group": x["group"], "names": x["names"]} for w, x in O.items()}, open("server/data/names.json", "w"), indent=0); print("written", len(O))
