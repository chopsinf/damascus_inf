# SPDX-License-Identifier: GPL-2.0-or-later
"""Who stands in the Reef and at the Iron Temple, out of the game's own packages: socialdata.py [OUT.tsv] -> server/data/social.tsv, in the form of tower.tsv. The packages name every squad, its people and the record of what each one does; Petra's and Variks' bodies know only one such thing, and that is taken.
Which of the 71 common ones the others do no package says: for the Reef it is Project Tiger's reading (social_ambient.rs IDLES, GPL-2.0-or-later, marked there as not seen in retail), for the Temple OURS: whoever does the same work in the Tower does it here as there. The names of what they do are the game's own hashes, worked out again from words (act_vendor_bounty, act_idle_wolf ..).
The places of a patrol are the objective's own list. Numbers only, none of the game's words but the records' names."""
import os, sys
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, H); sys.dont_write_bytecode = True
WORK = "0xc65d3d8d"; LOOP = "0xd59e5997"      # what every one of the Tower's 48 working people has in the recordings, and the second word of what they do
BOUNTY, DESK, TABLE, BEHIND, KEYS = 0x1448DB86, 0x30346F90, 0xA01D0AD1, 0x780A6C55, 0xE51D73FD      # act_vendor_bounty, act_vendor_workstation, act_mentor_standing_table, (arms behind the back, the Tower's name for it), act_vendor_standing_keyboard
WOLF, LYING, SITTING = 0xAFA7841B, 0xE33FA3D8, 0x3D940C4E      # act_idle_wolf, _laying, _sitting
DOES = {"p_left_guard": 0xAB40C90B, "p_keyboard_guard": 0x40127D73, "petra_guard03_performance": KEYS, "petra_guard04_performance": 0x40127D73, "variks_guard_performance": BEHIND, "eye_performance": KEYS, "postmaster_performance": BEHIND, "apprentice_performance": KEYS, "apprentice_guard_performance": BEHIND, "bounty_performance": BOUNTY,
        "fotc_door_guard1_performance": BEHIND, "fotc_door_guard2_performance": BEHIND, "awoken_door_guard1_performance": 0x3D4F466F, "xur_performance": 0x4DB24393, **{f"docking_port_fotc_guard{k}_performance": BEHIND for k in (1, 2, 3)},
        "squad_vendor_bounty_idle": BOUNTY, "squad_vendor_fotc_mailbox_idle": DESK, "squad_saladin_idle": BEHIND, "squad_vendor_iron_1_idle": TABLE, "squad_vendor_iron_2_idle": KEYS, "squad_vendor_efrideet_idle": BEHIND, **{f"squad_wolf_{k}_idle": (WOLF, LYING, SITTING)[k % 3] for k in range(1, 14)}}
def facts():
    """[(group, kind, number, name, more)] of both places. more: of a squad its bodies, of a person the squad, of what one does the person, of an objective its places."""
    import scriptdata as D; S, T, U, HW, Q, block = D.S, D.T, D.U, D.H, D.Q, D.block; o = {}
    def one(squad):
        """{person: the only thing the body can do}, for those with one."""
        r = {}
        for e in block(squad, 0x20, 0x808014D6, 0x38):
            for v in block(squad, e + 8, 0x80801348, 16):
                b = T(U(squad, v + 0x20)); l = []
                for x in block(b, 0x20, 0x80800715, 12):
                    if not S.ok(U(b, x)): continue
                    d = T(U(b, x)); i = -1
                    while (i := d.find(b"\x15\x23\x80\x80", i + 1)) >= 0:
                        if i >= 12 and U(d, i - 12) == 0x80800184: l += [U(d, i + 0x24 + 0x28 * k) for k in range(U(d, i - 8))]      # the list of what it can do: 0x28 bytes each, the name's hash and the thing's
                if len(l) == 1: r[U(squad, e)] = l[0]
        return r
    for w in ("social_landing", "social_observatory", "social_observatory_iron_banner"):
        for b in D.world(next(int(l.split("\t")[1], 16) for l in open(os.path.join(H, "..", "server", "data", "worlds.tsv"), encoding="utf-8") if l.startswith(w + "\t")))["bundles"]:
            d = T(b["tag"]); names = {r["number"]: r for r in b["rows"]}
            for e in block(d, 0x30, 0x808005E9, 0x28):
                for x in block(d, e + 0x18, 0x80804222, 4):
                    h = T(U(T(U(d, x)), 0x10)); a = 0x18 + Q(h, 0x18) if len(h) >= 0x60 else 0
                    if a < 4 or a + 0x70 > len(h) or h[a + 0x44] not in (1, 2, 3, 4, 6, 40) or U(h, a + 0x40) != b["group"]: continue
                    k, n = h[a + 0x44], HW(h, a + 0x46); r = names[n]; more = {1: lambda: (sum(r["bodies"]), one(T(U(h, a + 0x68)))), 2: lambda: (HW(h, a + 0x6E), U(h, a + 0x50)), 3: lambda: [t[1] for t in r["tasks"]], 40: lambda: HW(h, a + 0x6E)}.get(k, lambda: None)(); o[b["group"], k, n] = r["name"], more
    return o
def rows(F):
    g = lambda k: f"{k[0]:#010x}"
    for (k, (name, more)) in sorted(F.items()):
        if k[1] == 1:
            folk = sorted((n, *F[k[0], 2, n]) for q, kind, n in F if q == k[0] and kind == 2 and F[q, 2, n][1][0] == k[2]); walks = "patrol" in name; does = {F[x][1]: (x[2], F[x][0]) for x in F if x[0] == k[0] and x[1] == 40}
            if name == "xur_squad": m = folk[0][0]; yield "squad", g(k), k[2], more[0], name; yield "xur", g(k), k[2], m, does[m][0], f"{DOES['xur_performance']:#010x}", LOOP, WORK, "reef"; continue
            if walks:
                aim = next(x for x in F if x[0] == k[0] and x[1] == 3); at = F[aim][1]; yield "patrol", g(k), k[2], aim[2], ",".join(f"{t}:{at[t]}" for t in ((13, 14, 15, 7, 8, 10, 11, 12, 9) if "dock" in name else range(7))), 20, 9, name
            else: yield "squad", g(k), k[2], more[0], name
            for n, who, (_, ident) in folk:
                yield "member", g(k), k[2], n, "-" if walks else WORK, who
                if not walks: yield "performance", g(k), does[n][0], f"{more[1].get(ident) or DOES[does[n][1]]:#010x}", LOOP, does[n][1]
        elif k[1] == 6 and "flyby" in name: yield "flyby", g(k), k[2], name
        elif k[1] == 4 and "servitor_ball" in name: yield "one", g(k), k[2], name
if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(H, "..", "server", "data", "social.tsv"); l = list(rows(facts()))
    with open(out, "w", encoding="utf-8", newline="\n") as f: f.write("# Made by tools/socialdata.py from the game's packages of this PC, in the form of tower.tsv; what most of the people do is Project Tiger's reading (Reef) or ours (Iron Temple), see there. SPDX-License-Identifier: GPL-2.0-or-later\n" + "".join("\t".join(map(str, r)) + "\n" for r in l))
    print(len(l), "rows", out)
