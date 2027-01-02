# SPDX-License-Identifier: GPL-2.0-or-later
"""Account data as the game's replicated objects. The game subscribes to (family, root); the server pushes objects of that family.
Layouts from the reference project (ps4/design/queuez-replication.md, crates/d1-bap/src/lib.rs, GPL-2.0-or-later); this is a rewrite."""
import threading, json, os, struct, time, unicodedata
import patient, light as rules
ESTATE = "1" in (os.environ.get("D1_ESTATE"), os.environ.get("D1_BEGINNING"))      # things with numbers of their own, money and every vendor's sales, the collections, quests of all vendors, the weekly things, a Trials card one can throw away. Without it everything is as it was before; a character from the beginning (story.py) needs it
ACCOUNT_TYPE, PROFILE_TYPE = 0x6B30D2B4, 0x003BC6E5   # build 56578
ROSTER_TYPE, CHARACTER_TYPE = 0xA2AC2C74, 0x3431F1BA

class Bits:
    """Writes most significant bit first, padded with zeros to a whole byte."""
    def __init__(s): s.v, s.n = 0, 0
    def put(s, v, n): s.v = s.v << n | v & (1 << n) - 1; s.n += n; return s
    def raw(s, b): return s.put(int.from_bytes(b, "big"), 8 * len(b))
    def out(s): p = -s.n % 8; return (s.v << p).to_bytes((s.n + p) // 8, "big")

def id_list(key, ids, absent):
    """Field 0: key; field 1: count (4) and that many ids; then `absent` missing fields. A 1 before each present field."""
    b = Bits().put(1, 1).put(key, 64).put(1, 1).put(len(ids), 4)
    for i in ids: b.put(i, 64)
    return b.put(0, absent)
def account(key, characters, profile=0, settings=b"", money=None, vault=(), flags=(), values=(), planes=None):
    """25 fields: 0 key, 1 characters, 3 the signed-in character's profile (absent = nobody chosen yet), 5 the game's own settings, as it sent them."""
    b = id_list(key, characters, 1)
    b.put(0, 1) if not profile else b.put(1, 1).put(profile, 64)
    b.put(0, 1)
    b.put(0, 1) if not settings else b.put(1, 1).raw(settings)
    return with_money(b.put(0, 19).out(), money, vault, flags, values, planes)
MONEY = {308: (869, 25000), 309: (873, 0), 310: (4548, 200)}      # slot of the account's own list -> Glimmer, Silver, Legendary Marks and how much one has (the most the game allows; nothing here has to be saved for)
VAULTS = ((range(1, 6), range(20, 128)), (range(6, 9), range(200, 308)), (range(0, 99), range(128, 200))); VSEATS = {}      # the vault's sections: armour, weapons, everything else (Project Tiger, docs/state/in-game-vault.md); and who lies where: nobody moves when another goes
THING = 0xD100000000010000      # the number of a thing in the game is this and its handle
def kind(h):
    """What sort of thing it is, its content number. A thing is known here by a HANDLE (since 28 Dec 2026): the first of its sort by the content number itself, as everything was until then, so that every account, loadout and order from before still means what it meant;
    every further one has a running number of the account on top (Player.another), 65536 times it. So there may be two Palindromes with two rolls. Whatever is looked up in the game's tables goes by kind(), whatever is somebody's own by the handle."""
    return h & 0xFFFF if h is not None else None
def handle(i, c):
    """The handle out of the number of a thing. The basic outfit has numbers of its own (0xD1000000000003xx, 4xx) and goes by its content."""
    return i - THING if THING <= i < THING + (1 << 32) else c
def mark_of(b): p = Patch(b); return handle(p.get(1, 64), p.get(ITEM_AT, 16) ^ U16)
def shelves(vault):
    """What lies in the vault -> its row in the account's list."""
    t = item_table(); [VSEATS.pop(c) for c in list(VSEATS) if c not in vault]
    for c in vault:
        if c in VSEATS or kind(c) not in t: continue
        r = next(r for pl, r in VAULTS if t[kind(c)].get("place") in pl); taken = set(VSEATS.values()); k = next((k for k in r if k not in taken), None)
        if k is not None: VSEATS[c] = k
    return dict(VSEATS)
# item -> the number of its last change (+0x14 of its row), and "next", the counter: the grids sort by it. One set for the character, one for the account's list with the vault, both kept in the account file: they were forgotten with every
# start until 30 Dec 2026, and everything lay in another order. What the real servers did with it (their own answers, recorded in 2026): something new, or back out of the vault, gets the counter's number, a stack that grows too; two things that take
# turns being worn swap their numbers (Gear); a lock, a perk or a stack that shrinks change nothing. Known by handle, so that the outfit's own numbers do not count as another thing.
REVS, VREVS, COUNTS = {"next": 1}, {"next": 1}, {}
def numbered(revs, k):
    if k not in revs: revs[k] = revs["next"]; revs["next"] += 1
    return revs[k]
def kept(d): return {int(k) if k != "next" else k: v for k, v in d.items()} if d.get("next") else {"next": 1}
class Gear(dict):
    """What is worn, {place: handle}."""
    def __setitem__(s, pl, c):
        w = s.get(pl)
        if w is not None and w != c: a, b = numbered(REVS, w), numbered(REVS, c); REVS[w], REVS[c] = b, a
        dict.__setitem__(s, pl, c)
    def update(s, d):
        for k, v in dict(d).items(): s[k] = v
def stamp(m, at, n, counter, revs):      # at: where the rows of 32 bytes begin
    there = set()
    for k in range(n):
        r = at + 32 * k; c = struct.unpack_from("<H", m, r)[0]
        if c == 0xFFFF: continue
        i, many = struct.unpack_from("<Qi", m, r + 8); h = handle(i, c) if i else c; w = (counter, h)
        if not i and many > COUNTS.get(w, many): revs.pop(h, None)
        if not i: COUNTS[w] = many
        there.add(h); struct.pack_into("<i", m, r + 0x14, numbered(revs, h))
    for h in [h for h in revs if h != "next" and h not in there]: del revs[h]      # gone: should it come back, it is new
    struct.pack_into("<I", m, counter, revs["next"])
def with_money(b, money=None, vault=(), flags=(), values=(), planes=None):
    """The account's list at +0x4C8, 326 rows of 32 bytes: content, id +8, how many +16 (Project Tiger, docs/state/vendors.md). Left out until 27 Dec 2026: 0 Glimmer everywhere."""
    import schema
    m, absent, _ = schema.decode(0x808018C7, b); absent.discard(0x4C0)
    for k in range(326): m[0x4C8+32*k:0x4E8+32*k] = b"\xff\xff" + bytes(30)
    for k, (c, n) in MONEY.items(): struct.pack_into("<H", m, 0x4C8 + 32 * k, c); struct.pack_into("<i", m, 0x4D8 + 32 * k, (money or {}).get(str(c), n))
    for c, k in shelves(vault).items(): struct.pack_into("<H", m, 0x4C8 + 32 * k, kind(c)); struct.pack_into("<Q", m, 0x4D0 + 32 * k, THING + c); struct.pack_into("<i", m, 0x4D8 + 32 * k, 1)
    if values:      # how far the quests are, 64 at most, at +0x4BCC: {how many, rows of (number, value)}. 503 and 205 carry them too, but the game asks for those only while signing in: until the next one Shaxx went on offering a quest one had
        absent.discard(0x4AC0); struct.pack_into("<I", m, 0x4BCC, len(values[:64]))
        for k, (i, v) in enumerate(values[:64]): struct.pack_into("<HxxI", m, 0x4BD0 + 8 * k, i, v)
    if flags:      # those that find no room among the 50 of messages 503 and 205: {how many +0x4AC8, rows of (flag, 2 = on)} (Project Tiger, account.rs "sparse pair lists")
        absent.discard(0x4AC0); struct.pack_into("<I", m, 0x4AC8, len(flags[:64]))
        for k, f in enumerate(flags[:64]): struct.pack_into("<HB", m, 0x4ACC + 4 * k, f, 2)
    for k, at, size, first in ((1, 0x383C, 3100, 0x383C), (2, 0x5430, 512, 0x5428)):      # the account's own flags, a byte each, 2 = on, at the places of flags.tsv (Project Tiger, account.rs OFF_DENSE_FLAGS_KIND1 and 2; its 0x51A0 is 0x5430 in this build)
        if planes and planes.get(k):
            absent.discard(first)
            for x in planes[k]:
                if x < size: m[at + x] = 2
    stamp(m, 0x4C8, 326, 0x4C0, VREVS); return schema.encode(0x808018C7, m, absent)
def collected(): return once(os.path.join(HERE, "data", "collected.tsv"), read_collected)
def read_collected():
    """[(flag, kind, place, the things that set it)]: what the kiosks in the Tower ask for (tools/collections_.py)."""
    try:
        with open(os.path.join(HERE, "data", "collected.tsv"), encoding="utf-8") as f: return [(int(r[0]), int(r[1]), int(r[2]), {int(x) for x in r[3].split(",") if x.isdigit()}) for r in (l.rstrip("\n").split("\t") for l in f) if r[0].isdigit()]
    except OSError: return []
def roster(key, characters): return id_list(key, characters, 2).out()     # 4 fields

def family(fam, root, objects, version=0, baseline=True):
    """One family's delivery. objects = [(type, id, payload)]"""
    b = struct.pack(">IIQIBI", 1, fam, root, version, baseline, len(objects))
    for t, i, p in objects: b += struct.pack(">IQI", t, i, len(p)) + p
    return b
def fetch_reply(span=None):
    """Reply to message 206: result 0 (4 bits, plus one), then the delivery: 1, length (16), bytes."""
    b = Bits().put(1, 4)
    return (b.put(0, 1) if span is None else b.put(1, 1).put(len(span), 16).raw(span)).out()

class Look:
    """What the create message (501) says about a character: race, gender, class (27 bits), appearance (234 bits), player name.
    A character card and a profile hold the first two in the same encoding."""
    def __init__(s, raw):
        v = int.from_bytes(raw[:50], "big"); n = len(raw[:50]) * 8
        if n < 397: raise ValueError(f"create message too short: {len(raw)} bytes")
        cut = lambda at, w: v >> (n - at - w) & (1 << w) - 1
        s.identity, s.appearance, s.appearance_front = cut(0, 27), cut(27, 234), cut(27, 200)
        s.race, s.gender, s.cls = (cut(9 * i + 1, 8) - 128 for i in range(3))
    def card(s, key, worn={}, chosen={}, last=lambda p: p):
        """The character's own card: id, identity, appearance, an absent field, then the outfit and progress, which are the last two fields of the peer
        card in the same encoding (peer card: id, identity, appearance, outfit, progress). The 3D preview is built from this outfit."""
        with open(os.path.join(KIT, "f0t1-d100000000000501.bin"), "rb") as f: p = f.read()
        if os.path.basename(KIT) == "geared": p = last(dress_card(p, s.cls, worn, chosen))
        n = len(p) * 8; v = int.from_bytes(p, "big"); at = 1 + 64 + 1 + 27 + 1 + 234
        if v >> (n - 66) & 1 != 1 or v >> (n - 94) & 1 != 1 or v >> (n - at - 1) & 1 != 1: raise ValueError("peer card layout not as expected")
        appearance = s.appearance & ~3 | v >> (n - at) & 3      # its last two bits are "show the helmet", which the create message leaves unset
        return Bits().put(1, 1).put(key, 64).put(1, 1).put(s.identity, 27).put(1, 1).put(appearance, 234).put(0, 1).put(v & (1 << (n - at)) - 1, n - at).out()
    def into_profile(s, p):
        """Bits 66..93 of a profile or peer card are the identity and 94..294 the appearance; the last place visited and helmet setting after them stay."""
        n = len(p) * 8; v = int.from_bytes(p, "big")
        if v >> (n - 1) != 1 or v >> (n - 66) & 1 != 1 or v >> (n - 94) & 1 != 1: raise ValueError("profile layout not as expected")
        for at, w, x in ((66, 27, s.identity), (94, 200, s.appearance_front)): sh = n - at - w; v = v & ~(((1 << w) - 1) << sh) | x << sh
        return v.to_bytes(len(p), "big")
    def __str__(s): n = lambda t, i: t[i] if 0 <= i < len(t) else f"#{i}"; return f"race {s.race}, gender {s.gender}, class {n(('Titan', 'Hunter', 'Warlock'), s.cls)}"

CHARACTER, PROFILE = 0xD100000000000101, 0xD100000000000201
PLATE = PROFILE      # the number of somebody's card (families 0 and 2). In a match a console names its character by the number of its PROFILE, and everybody looks the card up by that (the player table's +0x718, exe+0x64b830). It was ..501 until 27 Dec 2026: never found, so no emblem beside a name and level 0 on the death screen
def renumber(card):
    """The recorded cards begin with their old number."""
    p = Patch(card); assert p.get(0, 1) == 1 and p.get(1, 64) == 0xD100000000000501, hex(p.get(1, 64)); p.set(1, 64, PLATE); return p.out()
HERE = os.path.dirname(os.path.abspath(__file__))
# What the character owns: "geared" (three weapons) or "unarmed" (a new Titan before the first rifle; the game never shows a figure with an empty weapon slot).
KIT = os.path.join(HERE, "data", os.environ.get("D1_KIT") or "geared")
ITEM_TYPE = 0xEF38431D
# Completion entries of the profile that take the padlock off a slot (numbers from the reference project; seen changing one by one between its profiles).
SLOTS = {"ship": 610, "heavy": 614, "primary": 615, "special": 616, "vehicle": 613, "artifact": 1182}
# Completion entries of every story mission, strike and raid that has one (index -> entry from the reference project's activities.tsv): the campaign counts
# as finished, which is what opens the Moon, Venus, Mars, the Reef and the Dreadnaught in the director.
DONE = (23, 24, 25, 26, 36, 37, 38, 39, 40, 41, 42, 43, 44, 46, 48, 50, 52, 53, 54, 55, 56, 57, 58, 59, 60, 62, 63, 64, 67, 68, 69, 70, 71, 78, 82, 85, 88,
        91, 106, 107, 108, 113, 118, 126, 129, 145, 146, 147, 148, 149, 150, 151, 153, 797, 798, 899, 900,
        902, 903, 904, 905, 906, 907, 908, 909, 910, 911, 912, 913, 914, 915, 916, 917, 918, 919, 920, 921, 922, 923, 924, 925, 926, 927, 928, 929, 930, 931,
        932, 933, 934, 935, 936, 937, 938, 939, 940, 941, 942, 943, 944, 945, 946, 947, 948, 949, 950, 962, 964, 965, 966, 967, 968, 969, 970, 971, 972, 973,
        974, 975, 976, 977, 978, 979, 980, 981, 982, 983, 984, 985, 986, 987, 988, 989, 990, 991, 992, 993, 1246, 1247, 1248, 1249, 1250, 1252, 1253, 1275,
        1277, 1279, 1281, 1283, 1286, 1287, 1288, 1289, 1290, 1295, 1296, 1297, 1298, 1299, 1300, 1301, 1303, 1306, 1308, 1314, 1315, 1316, 1317, 1318, 1319,
        1320, 1321, 1322, 1323, 1324, 1325, 1326, 1327, 1328, 1329, 1330, 1331, 1332, 1333, 1334, 1335, 1336, 1337, 1338, 1339, 1340, 1341, 1342, 1343, 1344,
        1363, 1372, 1560, 1561, 1563, 1599, 1600)
WEEKLY = (424, 425, 426, 427, 722, 723, 724, 725, 726, 727)      # the Weekly Heroic and Nightfall, the six weekly challenges of the Prison of Elders: finished until Tuesday, not for ever. They stood among DONE until 28 Dec 2026 (career.weekly)
if not ESTATE: DONE = (*DONE, *WEEKLY)
def open_slots(p, names):
    """An entry is 3 bits: 1 (present), then 10 = not done, 11 = done. Entry 615 ends at bit 117987."""
    n = len(p) * 8; v = int.from_bytes(p, "big")
    for x in names:
        sh = n - 1 - (117987 + 3 * ((x if isinstance(x, int) else SLOTS[x]) - 615))
        if v >> sh + 1 & 3 != 3: raise ValueError("profile completions not where expected")
        v |= 1 << sh
    return v.to_bytes(len(p), "big")

# ---- gear: the kit's files with some items replaced or added. Positions were measured in the kit's files; the tables are the reference project's.
U16 = 0x8000
PLACES = {0: 40, 1: 43, 2: 53, 3: 63, 4: 73, 5: 83, 6: 93, 7: 103, 8: 113, 9: 123, 10: 143, 11: 153, 12: 163, 15: 240, 16: 280}   # equipment place -> first backpack slot of its kind
LOOKS = {12: range(210, 220), 13: (*range(223, 230), 220, 221, 222), 14: range(230, 240)}      # where the game keeps emblems, shaders and emotes (its own table, tag 0x80a60004: kind, first slot, how many)
SHADERS = 223      # the first backpack slot of the shaders: only from there the character screen takes the worn one's colours
# place: (content index, item id). 3933: the Year 2 Trials of Osiris Titan helmet (the user's choice); 3012 would be Helm of the Exile, the Year 1 one; 3517 the ship the game itself lists as default gear
SWAP = {1: (3933, 0xD100000000000306), 9: (3517, 0xD10000000000030E)}
def clan_card(key, clan, tag, plate=PLATE):
    """What links a clan (27 letters) and its tag (5) to somebody's card."""
    b = Bits().put(1, 1).put(key, 64).put(1, 1).put(plate, 64)
    for x, n in ((clan, 27), (tag, 5)):
        b.put(1, 1)
        for c in [ord(c) for c in x] + [0] * (n - len(x)): b.put(c ^ 0x8000, 16)
    return b.out()
def clan_in(b):
    """(clan, tag) out of what clan_card() made. ValueError: something else."""
    v = int.from_bytes(b, "big"); n = 8 * len(b); at = [0]
    if len(b) != 81: raise ValueError("no clan card")
    def take(k): at[0] += k; return v >> n - at[0] & (1 << k) - 1
    o = []; take(130)
    for k in (27, 5):
        if not take(1): raise ValueError("no clan card")
        o.append("".join(chr(c) for c in [take(16) ^ 0x8000 for _ in range(k)] if c))
    return tuple(o)
PLAYER = [{}]
def player_file(sure=False):
    """user/player.json: {"name": gamertag, "clan": up to 26 characters, "tag": up to 4, "emblem": content index}. Resurrectionist is 1536."""
    try:
        with patient.look(os.path.join(os.environ["D1_USER"], "player.json")) as h: PLAYER[0] = json.load(h); return dict(PLAYER[0])
    except PermissionError:
        if sure: raise      # whoever writes it afterwards: a file that could not be read is not written over
        return dict(PLAYER[0])      # what was known
    except (KeyError, OSError, ValueError): return {}
if player_file().get("emblem"): SWAP[12] = (int(player_file()["emblem"]), 0xD10000000000030F)
# D1_ICONS=2948,3012: show these items' icons in the gear slots of the character screen (to find out what an item is; the figure suffers).
ICONS = [int(x) for x in (os.environ.get("D1_ICONS") or "").split(",") if x]
SWAP_PROFILE = dict(SWAP); SWAP_PROFILE.update({pl: (c, 0xD100000000000320 + n) for n, (pl, c) in enumerate(zip((1, 2, 3, 4, 5, 6, 7, 8, 11, 16), ICONS))})
# More items to carry, not worn: their content indices. D1_BAG=2085,2090 replaces the list for a test.
BAG = [int(x) for x in (os.environ.get("D1_BAG") or "5077,6322,6375,5122,2156,6314,7378,5084").split(",") if x]
ITEM_LAYOUT, TREE_AT, NODES_AT, SEEDS_AT = 0x80801732, 0x58, 0x5A, 0x7E   # schema of an item object; in it the number of its upgrade tree and 36 node states (1 = active)
def trees():
    """Content index -> (upgrade tree, nodes on at first); the gear book first, then trees.tsv, read from the item definitions of the running game (tools/trees.py). Without its tree a weapon has no scope, perks or barrel."""
    return whole("trees", read_trees)
KEPT = {}
def whole(name, make):
    """As once(), for what hangs on several files of data/."""
    def at(f):
        try: return os.stat(os.path.join(HERE, "data", f)).st_mtime_ns
        except OSError: return 0
    now = [at(f) for f in ("gear.json", "catalogue.json", "rolls.json", "trees.tsv", "drip.json", "presets.json")]; k = KEPT.get(name)
    if not k or k[0] != now: k = KEPT[name] = now, make()
    return k[1]
def read_trees():
    f = os.path.join(HERE, "data", "trees.tsv"); known = {c: (x["tree"], starts(c)) for c, x in book().items() if x["nodes"]}
    if not os.path.exists(f): return known
    with open(f, encoding="utf-8") as h: return {int(l.split("\t")[0]): (int(l.split("\t")[1]), (l.rstrip("\n").split("\t") + [""])[2]) for l in h if l[0].isdigit()} | known
READ = {}
def once(f, make):
    """What make() gets out of a file, kept until the file changes. A look was worked out in 133 ms, most of it reading the gear book again and again; with six games loading the others gave up waiting."""
    try: at = os.stat(f).st_mtime_ns
    except OSError: return make()
    k = READ.get((f, make.__name__))
    if not k or k[0] != at: k = READ[f, make.__name__] = at, make()
    return k[1]
def sharing():
    """For json.load: what is equal is there once. The catalogue names the same options hundreds of times over: 9 MB instead of 30 in every server, a quarter of a second more at the start. Nothing in there may be changed afterwards, only copies (read_all does)."""
    kept, words = {}, {}
    def one(d):
        for k, v in d.items():
            if type(v) is str: d[k] = words.setdefault(v, v)
        return kept.setdefault(repr(d), d)
    return one
def book(): return whole("book", read_all)
def read_all():
    """Every item: the catalogue (tools/catalogue.py: names, stats, perks and trees of all of them, from the packages), over it the gear book, read in the running game and tried in matches."""
    f, b = os.path.join(HERE, "data", "catalogue.json"), {}
    if os.path.exists(f):
        with open(f, encoding="utf-8") as h: d = json.load(h, object_hook=sharing())
        for c, i in d["items"].items(): t = d["trees"][i["tree"]] if i["tree"] is not None else {}; b[int(c)] = dict(i, nodes=t.get("nodes", []), track=t.get("track", 0), slots=t.get("slots", []))
    for c, v in read_book().items():
        for x, y in zip(v["nodes"], b.get(c, {}).get("nodes", [])):      # the gear book has numbers only: names and places on the screen from the catalogue
            x.update({k: y[k] for k in ("row", "column")})
            for t, u in zip(x["steps"], y["steps"]):
                for o, q in zip(t["options"], u["options"]): o.update({k: q[k] for k in ("name", "text") if k in q})
        b[c] = dict(b.get(c, {}), **v)
    for l in (SUBCLASSES, RELICS):                       # the catalogue has neither kind nor class for these
        for c, v in l.items():
            if c in b: b[c].update(zip(("slot", "cls", "damage", "type", "rarity", "era", "best"), (*v[:4], *(v[4:] or ("legendary",)), "1a" if c < 4000 else "2a" if c < 6000 else "3a", 1)))
    # Everything has a place in the loadout editor (the user, 26 Dec 2026), Year 1 and the common things too; of several that are the same in all one can see, only one: the best, then the newest.
    one, places, alike = {}, item_table(), {}
    for c, i in b.items():
        if not i.get("name") or i.get("slot") not in SLOT or places.get(c, {}).get("place") != SLOT[i["slot"]]: continue      # the catalogue calls ships artifacts
        k = (i["name"], i["slot"], i.get("cls"), i.get("type"), i.get("rarity"), i.get("era"), i.get("tree"), tuple(i.get("perks") or ())); o = one.get(k); alike[c] = k
        if o is None or (bool(i.get("best")), c) > (bool(b[o].get("best")), o): one[k] = c
    for c in one.values(): b[c]["shown"] = 1
    for c, k in alike.items(): b[c]["as"] = one[k]      # which of them stands in the list for it
    for c, v in presets().get("items", {}).items(): b.setdefault(int(c), v)      # what a new character starts with, where there is no catalogue (a friend's PC): without its numbers a gun is a blank
    return b
def begun():
    """What the game has saved about a character that has seen the notices of 2016 (message 702; start/account.json): a new one gets it too, else they all come up one after the other."""
    try:
        with open(os.path.join(HERE, "..", "start", "account.json"), encoding="utf-8") as f: x = next((x["state"] for x in json.load(f)["slots"] if x.get("state")), "")
        return {"state": x} if x and bytes.fromhex(x) else {}
    except (OSError, ValueError, KeyError, TypeError, AttributeError): return {}
def presets(): return once(os.path.join(HERE, "data", "presets.json"), read_presets)
def read_presets():
    """The outfits a new character can choose from, three for each class (tools/presets.py); without the file it starts in the kit as before."""
    try:
        with open(os.path.join(HERE, "data", "presets.json"), encoding="utf-8") as f: return json.load(f)
    except (OSError, ValueError): return {}
SUBCLASSES = {c: ("subclass", k, e, "Subclass") for c, k, e in ((710, "titan", "arc"), (711, "titan", "void"), (4324, "titan", "solar"), (709, "hunter", "solar"), (708, "hunter", "arc"), (4322, "hunter", "void"), (712, "warlock", "solar"), (713, "warlock", "void"), (4326, "warlock", "arc"))}
RELICS = {c: ("artifact", k, "", "Artifact", r) for a, z, k, r in ((4250, 4255, "hunter", "legendary"), (4256, 4258, "hunter", "rare"), (4259, 4267, "hunter", "legendary"), (4268, 4273, "hunter", "rare"), (4274, 4279, "titan", "legendary"), (4280, 4282, "titan", "rare"), (4283, 4291, "titan", "legendary"), (4292, 4297, "titan", "rare"),
    (4298, 4303, "warlock", "legendary"), (4304, 4306, "warlock", "rare"), (4307, 4315, "warlock", "legendary"), (4316, 4321, "warlock", "rare"), (6103, 6114, "", "legendary"), (6115, 6117, "hunter", "legendary"), (6118, 6120, "titan", "legendary"), (6121, 6123, "warlock", "legendary"), (6779, 6787, "hunter", "legendary"), (6788, 6796, "warlock", "legendary"), (6797, 6805, "titan", "legendary")) for c in range(a, z + 1)}      # all 120; 6103 to 6110 are the Iron Lords'
def called(c): c = kind(c); return (drips().get(c) or [0, ""])[1] or book().get(c, {}).get("name") or rolls().get(c, {}).get("name") or presets().get("names", {}).get(str(c)) or f"item {c}"
def read_book():
    """The gear book (tools/gearbook.py): per item its base stats, own perks and upgrade tree with every node's options."""
    f = os.path.join(HERE, "data", "gear.json")
    if not os.path.exists(f): return {}
    with open(f, encoding="utf-8") as h: return {int(k): v for k, v in json.load(h).items()}
NOBODY = 0x811C9DC5   # "no group"
def switch(nodes, states, n):
    """Choose node n: the others of its group go off. states: a text of one character a node."""
    if not 0 <= n < len(nodes): return None
    g = nodes[n]["group"]; return "".join("1" if j == n else "0" if g != NOBODY and x["group"] == g else states[j:j+1] or "0" for j, x in enumerate(nodes))
def offered(it, cls): return bool(it.get("shown") and it.get("cls") in ("", cls))
SLOT = {"primary": 6, "special": 7, "heavy": 8, "helmet": 1, "arms": 2, "chest": 3, "legs": 4, "class item": 5, "artifact": 16, "ghost": 11, "subclass": 0}
def pickable(x):
    """Is this node one to choose something at: named options, not the element, not infusion or an ornament."""
    o = [o for t in x["steps"] for o in t["options"]]; n = [y.get("name", "") for y in o]
    return bool(n) and all(n) and (len(x["steps"]) == 1 or x["seed"] < 8 and bool(several(x))) and x["column"] >= 0 and not x["flags"] & 24 and not x["flags"] & 32 and not any(y.endswith(" Damage") or y in ("Infuse", "Sequel", "Addendum") for y in n)
def drips():
    """What is only for looks: content -> place, name, kind, rarity, era, picture (tools/ui/icons.py)."""
    return whole("drip", read_drips)
def read_drips():
    try:
        with open(os.path.join(HERE, "data", "drip.json"), encoding="utf-8") as f: return {int(k): v for k, v in json.load(f).items()}
    except (OSError, ValueError): return {}
RANK = ("exotic", "legendary", "rare", "uncommon", "common")
def pictures():
    """icons.json (tools/ui/icons.py): content -> picture, tree -> node -> option -> picture. Without the file: names only."""
    try:
        with open(os.path.join(HERE, "data", "icons.json"), encoding="utf-8") as f: d = json.load(f); return {int(k): v for k, v in d["items"].items()}, {int(k): v for k, v in d["trees"].items()}
    except (OSError, ValueError, KeyError): return {}, {}
def flavours():
    """The lines below an item's name (tools/flavour.py); not there on a friend's PC."""
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "flavour.json"), encoding="utf-8") as h: return json.load(h)
    except (OSError, ValueError): return {}
FILLER = {"Upgrade Defense", "Upgrade Damage", "Ascend", "Reforge Ready", "Ornament", "Infuse", ""}      # steps of the old trees that made a thing stronger: always on, nothing to choose
def builder(cls):
    """builder.txt for the page in the game: O option, name, stats, text; I item, place, rarity, kind, element, era, base stats, seeds and states at first, name; under it N node, seed byte, its highest value, group, options."""
    pi, pt = pictures(); fl = flavours(); ids, threes, out = {}, {}, []; clean = lambda t: " ".join((t or "").split()); two = lambda l: ",".join(f"{a}:{v}" for a, v in l if v) or "-"
    for c, it in sorted(book().items(), key=lambda x: (RANK.index(x[1].get("rarity")) if x[1].get("rarity") in RANK else 9, x[1].get("name", ""), x[1].get("era", "")[:1] != "3", -x[0])):
        if not offered(it, cls): continue
        top = (list(it["slots"]) + [0] * 8)[:8]; q = SEEDS.get(c) or bytes(255 if v == 255 else 0 for v in top).hex(); I = [f"I\t{c}\t{SLOT[it['slot']]}\t{it['rarity']}\t{it['type']}\t{it['damage'] or '-'}\t{it['era']}\t{two(it['stats'])}\t{q}\t{unfold(it, starts(c)) or '-'}\t{clean(it['name'])}\t{pi.get(c, pi.get(6111, -1) if it['slot'] == 'artifact' else -1)}"]; P = pt.get(it.get("tree"), [])
        for j, x in sorted(enumerate(it["nodes"]), key=lambda y: (y[1]["column"], y[1]["row"])):
            if j not in sockets(c) and any(v and it["nodes"][k]["steps"][0]["options"][0].get("name") == x["steps"][0]["options"][0].get("name") for k, v in sockets(c).items()): continue      # the step that says an ornament is owned: no perk
            if it["slot"] != "subclass" and {clean(o.get("name") or "") for o in x["steps"][0]["options"]} <= FILLER: continue
            if not pickable(x) or it["slot"] == "subclass" and sum(y["group"] == x["group"] for y in it["nodes"]) < 2: continue      # a subclass's own abilities, always on
            l = []
            for z, o in enumerate(several(x) or x["steps"][0]["options"]):
                k = (clean(o["name"]), two(o["stats"]), clean(o.get("text")), P[j][z] if j < len(P) and z < len(P[j]) else -1)
                if k not in ids: ids[k] = len(ids); out.append(f"O\t{ids[k]}\t{k[0]}\t{k[1]}\t{k[2]}\t{k[3]}")
                l.append(ids[k])
            I.append(f"N\t{j}\t{x['seed']}\t{top[x['seed']] if x['seed'] < 8 else 0}\t{x['group']}\t{','.join(map(str, l))}")
        for z, o in enumerate(several(it["nodes"][elements(it)[0]]) if elements(it)[1] else ()):      # a gun that can be void, solar or arc: until 27 Dec 2026 every one built here was the first of them
            k = (clean(o["name"]), two(o["stats"]), clean(o.get("text")), -1)
            if k not in ids: ids[k] = len(ids); out.append(f"O\t{ids[k]}\t{k[0]}\t{k[1]}\t{k[2]}\t{k[3]}")
            I.append(f"N\t{len(it['nodes']) + z}\t255\t0\t{it['nodes'][elements(it)[0]]['group']}\t{ids[k]}")
        if o := sockets(c):      # its ornaments, none first; armour's have no names of their own
            named = [clean(it["nodes"][j]["steps"][0]["options"][0].get("name")) for j, v in sorted(o.items()) if v]; k = 0
            for j, v in sorted(o.items(), key=lambda y: (y[1] is not None, y[0])):
                name = "No ornament" if v is None else named[k] if len(set(named)) == len(named) and named[k] != "Ornament" else f"Ornament {k + 1}"; k += v is not None
                y = (name, "-", "" if v is None else "Changes how it looks.", P[j][0] if v and j < len(P) and P[j] else -1)
                if y not in ids: ids[y] = len(ids); out.append(f"O\t{ids[y]}\t{y[0]}\t{y[1]}\t{y[2]}\t{y[3]}")
                I.append(f"N\t{j}\t255\t0\t{it['nodes'][j]['group']}\t{ids[y]}")
        if z := ways(c):      # the three stats have a place of their own on the page: "S" says which of the lists of "W"
            z = ";".join(",".join(map(str, x)) for x in z)
            if z not in threes: threes[z] = len(threes); out.append(f"W\t{threes[z]}\t{z}")
            I.append(f"S\t{threes[z]}\t{''.join('ff' if t == 255 else '00' for t in top)}")
        if clean(fl.get(str(c))): I.insert(1, f"T\t{clean(fl[str(c)])}")
        out += I
    one = {}      # the game has every emote twice, some emblems and sparrows from two years: once is enough, the one that is owned rather than the other
    for c, v in drips().items(): k = (v[0], v[1], v[5]); one[k] = max(one.get(k, c), c, key=lambda x: (x in EXTRA, x))
    for c, (pl, name, kind, rare, era, p) in sorted(((c, v) for c, v in drips().items() if one[v[0], v[1], v[5]] == c), key=lambda x: (RANK.index(x[1][3]) if x[1][3] in RANK else 9, x[1][1], -x[0])): out.append(f"I\t{c}\t{pl}\t{rare}\t{kind}\t-\t{era}\t-\t{'0' * 16}\t-\t{clean(name)}\t{p}" + (f"\nT\t{clean(fl[str(c)])}" if clean(fl.get(str(c))) else ""))
    return "\n".join(out) + "\n"
def active(it, states, seeds=b""):
    """The option every active node has: which one, the item's seed byte with the node's seed number says. A node without a seed counts its steps in its state: 1 is the first."""
    r = []
    for j, x in enumerate(it["nodes"]):
        if states[j:j+1] in ("", "0") or not x["steps"]: continue
        s = seeds[x["seed"]] if x["seed"] < len(seeds) else 0 if x["seed"] < 8 else -1; k = x["steps"][step(x, states[j], seeds)]["options"]
        if k: r.append(k[s % len(k)] if len(x["steps"]) == 1 else k[-1])
    return r
def step(x, state, seeds):
    """Which step of an active node counts, from 0. A node with a seed byte: that byte; without one: its state, which counts from 1 (exe+0x1045cb0; the same in Project Tiger, weapon_perks.rs, selected_variants)."""
    n = len(x["steps"]); return (seeds[x["seed"]] if x["seed"] < len(seeds) else int(state, 36) - 1 if x["seed"] > 7 else 0) % n
def several(x):
    """A node with several steps to choose between: the element of a gun, the chroma of an armour piece, the first perk of a helmet of the Exile. -> its options, one a step"""
    l = [t["options"][0] for t in x["steps"] if len(t["options"]) == 1]; return l if len(x["steps"]) > 1 and len(l) == len(x["steps"]) and all(o.get("name") for o in l) else []
def elements(it):
    """The one node whose step stands in its state alone, a gun's element: the builder shows its steps as nodes of their own behind the real ones (fold, unfold). -> number of the node, how many"""
    return next(((j, len(x["steps"])) for j, x in enumerate(it.get("nodes", [])) if x["seed"] > 7 and several(x)), (0, 0))
def unfold(it, states):
    j, n = elements(it); k = int(states[j:j+1] or "0", 36) if n else 0; return states if not n else states[:j] + ("1" if k else "0") + states[j+1:] + "".join("1" if y + 1 == k else "0" for y in range(n))
def fold(it, states):
    """Back again. Without the nodes behind it is an old order: the first element."""
    j, n = elements(it); m = len(it["nodes"]); e = states[m:]
    if not n or not e: return states
    if len(e) != n or e.count("1") > 1: raise ValueError("no such choice of perks")
    return states[:j] + str(e.find("1") + 1 or 1) + states[j+1:m]
def worth(it, states, seeds=b""):
    """(stats, perks) of an item: its own, and those of the option each active node has. Which option: the item's seed byte with the node's seed number."""
    st, perks = dict((a, v) for a, v in it["stats"]), list(it["perks"])
    for o in active(it, states, seeds):
        perks += o["perks"]
        for a, v in o["stats"]: st[a] = st.get(a, 0) + v
    return st, perks
CARD = 0x808017FD; GUNS = {6: (0x8B8, 0x7D8), 7: (0x938, 0x7F8), 8: (0x9B8, 0x818)}   # place: where its stats and its perks lie in the card
WEIGHT = {**dict.fromkeys((6, 7, 8), 12), **dict.fromkeys((1, 2, 3, 4), 10), **dict.fromkeys((5, 11, 16), 8)}      # of 100: what each place adds to a player's Light in the game: three guns, helmet, arms, chest, legs, then class item, ghost, artifact
def worn_light(worn):
    """The Light of who wears these, for the card the others see and the killer's card. For everybody the same way, bots too: it used to be a number of its own (385 for people, 368 to 385 by chance for bots) while every
    item had 400, and in the Trials Light counts (the user, 28 Dec 2026)."""
    l = [(WEIGHT[p], light_of(c)) for p, c in worn.items() if p in WEIGHT and c > 0]; return sum(w * n for w, n in l) // sum(w for w, _ in l) if l else 400
QUIET = {79, 80, 81, 142, 208, 256, 517}      # perks that stand in the trees but never in a card of the real servers (fill_card): "has a grenade", "has a super" and the like
CARDLIKE = {0, 2, 3, 4, 5, 6, 7, 28, 32, 33, 34, 35}      # the stats a body has there. 28 is the sum of the sights of all three guns, 32 to 35 are the sword's: swing, guard, what a hit costs, energy
def fill_card(b, chosen={}, light=0):
    """The match takes the numbers of a gun (impact, range, zoom..) and its perks from the card, not from the items. Without them every gun is a blank.
    What goes where is taken from 107 cards of Bungie's own servers (recorded on a PS3, only read; tools/perktest.py checks the rules): no own perks of a gun, only those of its nodes; the same perk on two pieces stands there twice, and counts twice;
    numbers of 0 or less are left out; places without anything are -1. We sent every perk once, the guns' own ones too, and filled up with 256, which is a perk (Double Jump)."""
    import schema
    m, absent, _ = schema.decode(CARD, b); light = light or worn_light({p: handle(struct.unpack_from("<Q", m, 0x218 + 64 * p)[0], struct.unpack_from("<h", m, 0x220 + 64 * p)[0]) for p in range(20)}); g, body, extra, worn, every = book(), {}, [], [], []
    def put(at, st):
        for k in range(16): a, v = (sorted(st.items()) + [(-1, 0)] * 16)[k]; struct.pack_into("<b3xi", m, at + 8 * k, a, v)
    def fill(at, l, n): struct.pack_into("<%dh" % n, m, at, *([x for x in l if x not in QUIET] + [-1] * n)[:n])
    for f, x in GUNS.values(): put(f, {}); fill(x, [], 16)
    for place in range(20):
        c = struct.unpack_from("<h", m, 0x220 + 64 * place)[0]; it = g.get(c); c = handle(struct.unpack_from("<Q", m, 0x218 + 64 * place)[0], c)
        if not it: continue
        q = seeds_of(c); l = active(it, chosen.get(c) or starts(c), q); st, perks = worth(it, chosen.get(c) or starts(c), q)
        if place: worn += [v for o in l for v in o.get("gives", [])]      # what a thing adds to an ability: Twilight Garrison's evade, Nighthawk's one shot; guns too (Kneepads)
        every += [v for o in l for v in o.get("every", [])]
        if place in GUNS:
            st = {a: v for a, v in st.items() if v > 0}; own = light_of(c); st[11] = own; st[0] = max(1, own * WEIGHT[place] // 100); put(GUNS[place][0], st); fill(GUNS[place][1], [x for o in l for x in o["perks"]] + (it["perks"] if os.environ.get("D1_OWNPERKS") else []), 16)
            for a, v in st.items():
                if a > 27 and a in CARDLIKE: body[a] = body.get(a, 0) + v
        else:
            for a, v in st.items(): body[a] = body.get(a, 0) + v
            for a, v in zip((5, 6, 7), rolled(c, chosen.get(c))): body[a] = body.get(a, 0) + v      # how fast super, grenade and melee come back
            extra += perks
    # The abilities: five fields (super, melee, jump, grenade, and one all share) of a kind and up to 16 names. Active nodes of the subclass say which kind goes into which field, others add names to a kind.
    # Nothing else decides what somebody can do; left as the kit had them, every Hunter and Warlock was a Striker inside.
    sub = handle(struct.unpack_from("<Q", m, 0x218)[0], struct.unpack_from("<h", m, 0x220)[0]); on = []
    for n, x in zip(g.get(kind(sub), {}).get("nodes", []), chosen.get(sub) or starts(sub)):
        if x != "0" and n["steps"] and n["steps"][0]["options"]: on.append(n["steps"][0]["options"][0])
    kinds = {f: k for o in on for k, f in o.get("kinds", [])}
    if kinds:
        m[0x40:0x40 + 5 * 0x44] = bytes(5 * 0x44)
        for f in range(5):
            names = [h for h, k in [v for o in on for v in o.get("gives", [])] + worn if k == kinds.get(f)][:16]      # the same name twice counts twice: Gift of the Sun and Starfire Protocol make three Fusion Grenades
            m[0x40 + 0x44 * f] = kinds.get(f, 255); struct.pack_into("<16I", m, 0x44 + 0x44 * f, *(names + [NOBODY] * 16)[:16])
    struct.pack_into("<32I", m, 0x194, *(every + [NOBODY] * 32)[:32])      # what armour adds to every ability at once (tools/gridbook.py); repeats count, NOBODY = nothing
    if os.environ.get("D1_QUICK"): body.update({5: int(os.environ["D1_QUICK"]), 6: int(os.environ["D1_QUICK"]), 7: int(os.environ["D1_QUICK"])})      # tests: supers without the wait
    if not absent & {0x30, 0x34, 0x38, 0x3C}: level = struct.unpack_from("<i", m, 0x30)[0]; struct.pack_into("<3f", m, 0x34, level, max(level, light / 5 if light <= 200 else 20 + light / 10), light)      # level with its fraction, the rank that Light makes of it, and Light: 40, 53.5 and 335 on a real card (rule from 50 cards of Bungie's servers: ad-astra, notes/bap-schema-bitstream.md). The death screen makes the killer's Light of the rank (exe+0x9b22ba); 40 is 200
    if 0xA38 not in absent: struct.pack_into("<I", m, 0xA3C, 0)      # the Grimoire score. In 107 cards of the real servers it is never the Light, which stood here until 30 Dec 2026 (the user: "grimoire shouldnt be the same as my light"). Nobody has a score here, and none is made up. The death screen takes its Light from the rank at +0x38
    if extra: body = {a: v for a, v in body.items() if a in CARDLIKE and v > 0}; body[0] = light; put(0x838, body); fill(0x798, extra, 32)
    return schema.encode(CARD, m, absent)
# A gun's attack (stat 11) is that gun's own Light, as on the real cards. Where levels count (Trials) the game does 1.02^(level of the gun - level of who is hit), the level of 400 being 60, and less for who is far below. Never a number of our own here:
# 200 for every gun, fitted on 26 Dec 2026 to people of level 40, made every hit 0.67 of what it should be once they stood at 60 (28 Dec 2026, The Last Word: 51 for 75). Defence (stat 1) stands on no real card and is not read.
KIT_NODES = {710: "111110010110110000011000101000"}   # the Striker as the kit has it. As a thing of one's own it is made from the plain template and needs its tree written in: without it the worn subclass had none (30 Dec 2026)
def rolls(): return once(os.path.join(HERE, "data", "rolls.json"), read_rolls)
def read_rolls():
    """data/rolls.json: name and roll of the guns handed out. seeds = the eight bytes that say which option each node has; on = nodes chosen at first."""
    f = os.path.join(HERE, "data", "rolls.json")
    if not os.path.exists(f): return {}
    with open(f, encoding="utf-8") as h: return {int(k): v for k, v in json.load(h).items()}
SAVING = threading.RLock(); SEEDS, ROLLED = {}, {}      # the active character's own rolls: item -> seed bytes (hex); item -> [intellect, discipline, strength]
LIGHTS = {}      # item -> its Light, written down when it comes (light.py). One without is from before 28 Dec 2026, when everything had 400, and keeps that
EARNED = {}      # item -> the experience it has earned, written down as 0 when it is given out (career.grant). One without such a note, or with one that cannot be read, is complete: everything from before 31 Dec 2026, and what the Enclave makes
LAID = {}      # rolls of what lies in the vault: item -> {seeds, stats, light, nodes}. They used to stay with the character who put it there, and another one who took it out got the plain roll
def seeds_of(c):
    """The eight bytes of its roll. Those that say how good intellect, discipline and strength are (highest value 255) stood at 0 in what we hand out and in the test players: the game's own screens worked with the worst roll, the match with the best.
    0 is the best one now."""
    q = SEEDS.get(c) or LAID.get(str(c), {}).get("seeds") or rolls().get(kind(c), {}).get("seeds", ""); top = (list(book().get(kind(c), {}).get("slots") or []) + [0] * 8)[:8]
    if 255 not in top: return bytes.fromhex(q)
    if ROLLED.get(c): return bytes.fromhex(q)      # numbers read from a real item: they stand for themselves
    return bytes(255 if t == 255 and not v else v for v, t in zip(bytes.fromhex(q).ljust(8, b"\0"), top))
SHARE = {1: 9, 2: 8, 3: 12, 4: 11, 5: 5, 11: 5, 16: 10}      # of 60: how much of the points of intellect, discipline and strength (light.py: 516 from 340 Light on) each place carries (stat-curves.json)
def rolled(c, states="", seeds=None):
    """[intellect, discipline, strength] of an item: its own numbers, otherwise the best roll of its active nodes (`weights` in the gear book). seeds: as if it had these."""
    if ROLLED.get(c): return ROLLED[c]
    it, pl, r = book().get(kind(c)), item_table().get(kind(c), {}).get("place"), [0, 0, 0]
    if not it or pl not in SHARE: return ()
    q = seeds or seeds_of(c)
    for o in active(it, states or starts(c), q):
        for k, lo, hi, by in o.get("weights", []): r[k - 5] += int((lo + (hi - lo) * q[by] / 255 if by < len(q) else lo) * rules.points(light_of(c)) * SHARE[pl] / 60)      # exe+0x1045f00; the points follow the Light: 516 from 340 on, 170 for a thing of the first year
    return r if any(r) else ()
def ways(c):
    """Every way a piece can carry intellect, discipline and strength, at its best roll and the highest Light (the page takes away what less Light costs: points): [(intellect, discipline, strength, seed byte, its value, node)]. A piece has two of the three (a seed byte says which), and one of two nodes gives one of them more. -1: nothing to choose there."""
    it, pl = book().get(c), item_table().get(c, {}).get("place")
    if not it or pl not in SHARE: return []
    w = [j for j, x in enumerate(it["nodes"]) if any(o.get("weights") for t in x["steps"] for o in t["options"])]
    if not w: return []
    top = (list(it["slots"]) + [0] * 8)[:8]; k = next((it["nodes"][j]["seed"] for j in w if it["nodes"][j]["seed"] < 8), -1); more = [j for j in w if it["nodes"][j]["group"] != NOBODY] or [-1]; r = []
    for v in range(top[k] + 1) if k >= 0 else [-1]:
        q = bytearray(255 if t == 255 else 0 for t in top)
        if k >= 0: q[k] = v
        for n in more:
            on = [j for j in w if j == n or it["nodes"][j]["group"] == NOBODY]; z = [0, 0, 0]
            for o in active(it, "".join("1" if j in on else "0" for j in range(len(it["nodes"]))), bytes(q)):
                for s, lo, hi, by in o.get("weights", []): z[s - 5] += int((lo + (hi - lo) * q[by] / 255 if by < len(q) else lo) * rules.points(rules.CAP) * SHARE[pl] / 60)
            r.append((*z, k, v, n))
    return r
TIER, STEPS = 60, 5      # intellect, discipline, strength: 300 points at most in each (level_40), five steps of 60
def tiers(z): return tuple(min(v // TIER, STEPS) for v in z)
def turns(c, now):
    """The ways a piece as it lies there can carry its points: [(new pair?, seeds, states)], the one it has first, then what its own nodes allow (as on the game's page of its details), then the other pairs of the three (as on the Enclave's page of a piece, Player.build).
    A pair is one byte of the roll; how good the roll is, its other perks and its Light stay, so the sum of its points does too. Only the one it has: most of the first year, class items without stats, numbers read from a real item, and a piece none of whose two nodes is on yet: that one stays shut."""
    it = book().get(kind(c)); q = seeds_of(c); r = [(False, q, now)]
    if not it or ROLLED.get(c) or item_table().get(kind(c), {}).get("place") not in SHARE: return r
    w = [j for j, x in enumerate(it["nodes"]) if any(o.get("weights") for t in x["steps"] for o in t["options"])]; two = [j for j in w if it["nodes"][j]["group"] != NOBODY]; on = [it["nodes"][j]["group"] for j in two if now[j:j+1] not in ("", "0")]
    if not w or two and not on: return r
    states = [now] + [x for j in two if it["nodes"][j]["group"] in on and within(c, now, j) for x in [switch(it["nodes"], now, j)] if x != now]; r += [(False, q, x) for x in states[1:]]; k = it["nodes"][w[0]]["seed"]
    if k >= 8 or len(q) < 8: return r
    rest = lambda q: [q[k] % len(several(x) or x["steps"][0]["options"]) for j, x in enumerate(it["nodes"]) if x["seed"] == k and j not in w and x["steps"]]      # one byte can hold two perks at once
    part = lambda q, x: sum(lo + (hi - lo) * q[by] / 255 if by < len(q) else lo for o in active(it, x, q) for _, lo, hi, by in o.get("weights", []))      # some rolls put it all into one stat, and a few of those have more or less of it in all than the others (artifacts, helmets, gloves, an exotic chest): only those with as much
    for v in range((list(it["slots"]) + [0] * 8)[k] + 1):
        z = q[:k] + bytes([v]) + q[k + 1:]
        if v != q[k] and rest(z) == rest(q): r += [(True, z, x) for x in states if abs(part(z, x) - part(q, now)) < 0.0005]
    return r
LIT = {1, 2, 3, 4, 5, 6, 7, 8, 11, 16}      # the places whose things have Light: armour, class item, guns, ghost, artifact
def lit(b):
    """Every piece of gear with the Light it has (light_of). An item's attack or defence is a curve over its level (+0x18; the game's own table, stat-curves.json: 40 is 200, 45 250, 50 300, 60 400). All of them stood at 40: no matter where levels
    do not count, but Trials halved a First Curse (0.34 of 2 for 0.73, 26 Dec 2026)."""
    n = next((int(x.split(":")[-1]) for x in os.environ.get("D1_ITEM_LEVEL", "").split(",") if x and (":" not in x or x.split(":")[0] == os.environ.get("D1_ME", "1"))), 60)      # a test: 40, or 12:80,13:20 for each copy its own
    if item_table().get(item_content(b), {}).get("place") not in LIT: return b
    import schema
    whole, tenths = rules.split(light_of(mark_of(b))) if n == 60 else (n, 0); m, absent, _ = schema.decode(ITEM_LAYOUT, b); struct.pack_into("<i", m, 0x18, whole); n == 60 and struct.pack_into("<h", m, 0x20, tenths - quality(m))      # +0x20: tenths of a level (Project Tiger, native_gear.rs primary_stat): level 59 and 4 is 394
    return schema.encode(ITEM_LAYOUT, m, absent)
def quality(m):
    """What the active nodes add to the level, in tenths ("Upgrade Defense", "Upgrade Damage" of the Year 1 trees, 40 and more in all; exe+0x1046f50, Project Tiger weapon_perks.rs quality_offset). Not taken off again, such an item showed up to 460 Light."""
    t = struct.unpack_from("<H", m, TREE_AT)[0]; l = once(os.path.join(HERE, "data", "quality.json"), read_quality).get(t)
    return sum(l.get((j, y), 0) for j in range(36) for y in [m[NODES_AT + j] - 1] if y >= 0) if l else 0
def read_quality():
    """{tree: {(node, step): tenths}} (tools/quality.py, out of the packages)"""
    try:
        with open(os.path.join(HERE, "data", "quality.json"), encoding="utf-8") as f: return {int(t): {tuple(map(int, k.split("."))): v for k, v in d.items()} for t, d in json.load(f).items()}
    except (OSError, ValueError): return {}
def light_of(c):
    """What the character has on it counts first; the vault's only for what lies there: another character's copy of the same thing, stored with less, pulled an old one down from its 400 (found in the review of 28 Dec 2026)."""
    return min(400, max(1, LIGHTS.get(c) or c not in EXTRA and c not in WEARS and LAID.get(str(c), {}).get("light") or 400))
def with_stats(b, chosen={}):
    """The item's own intellect, discipline and strength (stats 5, 6, 7): which at +0x88, how much at +0x98 of the item object. The character screen adds them up into the tiers."""
    c = mark_of(b); v = rolled(c, chosen.get(c))
    if not v: return b
    import schema
    m, absent, _ = schema.decode(ITEM_LAYOUT, b); struct.pack_into("<8h", m, 0x88, *([5, 6, 7] + [-1] * 5)); struct.pack_into("<8i", m, 0x98, *(list(v) + [0] * 5)); return schema.encode(ITEM_LAYOUT, m, absent)
def starts(c): return bare(c, begins(c) if earned(c) is None else fresh(c))
NOWHERE_ = {1605, 1606}      # Ascendant Shards and Energy: here they are only changed for each other, so nobody ever gets the first one. What asks for them (273 and 96 things of the first year, prizes of the Trials and the Crucible among them) stays complete as before: its last nodes could never be bought
def gearxp():
    """What each level of a piece of gear takes and what its nodes cost (tools/gearxp.py, out of the game's packages); {} where that is not there or switched off: then everything is complete, as it was."""
    return once(os.path.join(HERE, "data", "gearxp.json"), read_gearxp) if ESTATE and os.environ.get("D1_GEARXP") == "1" else {}
def read_gearxp():
    try:
        with open(os.path.join(HERE, "data", "gearxp.json"), encoding="utf-8") as f: x = json.load(f); x["closed"] = {t for t, l in x["costs"].items() if any(m in NOWHERE_ for q in l.values() for r in q for m, _ in r)}; return x if x["tracks"] and x["costs"] else {}
    except (OSError, ValueError, KeyError, TypeError): return {}
def noted(d):
    """The notes out of an account file; one that is no number is none, and that thing is complete."""
    return {int(k): v for k, v in d.items() if str(k).isdigit() and type(v) is int and v >= 0} if type(d) is dict else {}
def grows(c):
    """Does this sort begin with nothing earned? Gear with nodes and a track of its own; a subclass goes by its character (story.py)."""
    i = book().get(kind(c), {}); return bool(i.get("nodes")) and i.get("slot") in SLOT and i["slot"] != "subclass" and str(i.get("track")) in gearxp().get("tracks", {}) and str(i.get("tree")) not in gearxp()["closed"]
def earned(h):
    """The experience of this very thing; None: it is complete. What lies in the vault has its note there."""
    e = EARNED.get(h)
    if e is None and h not in EXTRA and h not in WEARS: e = LAID.get(str(h), {}).get("earned")
    return e % MARK if type(e) is int and e >= 0 and grows(h) else None
def takes(c, level):
    """How much experience a thing of this sort needs for that level. The last step of most tracks repeats (Project Tiger, gen_item_xp.py)."""
    on, *l = gearxp()["tracks"][str(book()[kind(c)]["track"])]; return sum(l[:level]) + (l[-1] * max(0, level - len(l)) if on else 0)
MARK, WHICH = 1 << 28, 1      # above the experience the same note says which of the four prices of a node counts for this thing, from 1 on; without it the second, which everything had until 31 Dec 2026
def which(h):
    """Which of the four prices of a node, 0 to 3: they differ in the planet of the material. The real servers wrote a number of its own into each new thing, two of one kind had two (52 of 626 things in recordings of 2026, Ad Astra; lovingly, Jim). The game reads it at +0x86 and shows that price (Project Tiger, talents.rs)."""
    if earned(h) is None: return WHICH
    e = EARNED.get(h, LAID.get(str(h), {}).get("earned", 0) if h not in EXTRA and h not in WEARS else 0); return (e // MARK - 1) % 4 if e >= MARK else WHICH
def price(h, n, k=0):
    """[(content, how many)] for a node of this thing at this step, as its page shows it."""
    l = gearxp()["costs"].get(str(book()[kind(h)]["tree"]), {}).get(f"{n}.{k}", [[]]); return l[which(h)] if len(l) > 1 else l[0]
def needs(x): return x["steps"][0]["level"] if x["steps"] else 1 << 30
def top_of(c): return takes(c, max((needs(x) for x in book()[kind(c)]["nodes"] if x["steps"]), default=0))      # nothing left to reach: there it stops
def fresh(c):
    """The nodes of a new thing: those that ask for no level, one of each group. So stood all 57 new ones in recordings of the real servers, common to rare (Ad Astra; lovingly, Jim); a legendary one could not be read there and goes by the same rule and its own nodes."""
    r, seen = "", set()
    for x in book()[kind(c)]["nodes"]: ok = needs(x) == 0 and (x["group"] == NOBODY or x["group"] not in seen); ok and seen.add(x["group"]); r += "1" if ok else "0"
    return r
def within(h, now, n):
    """May this one have node n on, by what it has earned and without paying? A node beside one of the same group that is on: changing is free (all four times in recordings), and only the level counts."""
    e = earned(h); l = book()[kind(h)]["nodes"]
    return e is None or n in sockets(h) or 0 <= n < len(l) and takes(h, needs(l[n]) if l[n]["steps"] else 0) <= e and bool(l[n]["steps"]) and (now[n:n+1] not in ("", "0") or l[n]["group"] != NOBODY and any(now[j:j+1] not in ("", "0") for j, x in enumerate(l) if x["group"] == l[n]["group"]))
def lawful(h, now, states):
    """These states, or those it has if they would light what it has not earned (a loadout from another thing of its sort)."""
    return states if earned(h) is None or all(v == "0" or within(h, now, j) for j, v in enumerate(states)) else now
def begins(c):
    """The nodes that are on at first: the roll's, otherwise the first of each group."""
    c = kind(c)
    if c in KIT_NODES: return KIT_NODES[c]
    nodes = book().get(c, {}).get("nodes") or []; r = ""; seen = {nodes[n]["group"] for n in rolls().get(c, {}).get("on", [])}; on = set(rolls().get(c, {}).get("on", []))
    if any(o.get("kinds") for x in nodes for t in x["steps"][:1] for o in t["options"]) and not on:      # a subclass: of each group the one a new Guardian gets first
        level = lambda j: nodes[j]["steps"][0]["level"] if nodes[j]["steps"] else 99; first = {}
        for j, x in enumerate(nodes):
            if x["group"] != NOBODY and (x["group"] not in first or level(j) < level(first[x["group"]])): first[x["group"]] = j
        return "".join("1" if x["group"] == NOBODY or first[x["group"]] == j else "0" for j, x in enumerate(nodes))
    for j, x in enumerate(nodes): ok = j in on or x["group"] == NOBODY or x["group"] not in seen; seen.add(x["group"]); r += "1" if ok else "0"
    return r
def xp(c):
    pl = item_table().get(c, {}).get("place"); e = os.environ.get("D1_XP"); r = dict(tuple(int(v) for v in p.split(":")) for p in e.split(",")).get(pl, 5_000_000) if e else 5_000_000; return r, 0, 0
def skills(m, it, states):
    """Which node carries each of the five abilities, +0x48: {node, step, entry} for grenade, super, melee, jump, sprint; -1 where nothing does, as on every other item (so in the items of the real servers). All of them said "node 0"."""
    m[0x48:0x57] = b"\xff" * 15
    for j, x in enumerate(it.get("nodes", [])):
        for _, f in x["steps"][0]["options"][0].get("kinds", []) if states[j:j+1] not in ("", "0") and x["steps"] and x["steps"][0]["options"] else (): m[0x48 + 3 * f:0x4B + 3 * f] = bytes((j, 0, 0))
def grow(b, t, chosen={}):
    """Give an item object its upgrade tree, with these nodes ("1" = active). One node of each group at most: two of one group
    crash the game. An item whose nodes are not known stays without a tree."""
    import schema
    m, absent, _ = schema.decode(ITEM_LAYOUT, b); h = mark_of(b); c = kind(h)
    it = book().get(c, {}); full = lambda: struct.pack_into("<iiiH", m, 0x38, *((GROWN.get(h, 0), 0, 0) if NOVICE[0] and it.get("slot") == "subclass" else (earned(h), 0, 0) if earned(h) is not None else xp(c)), it["track"]) if it.get("nodes") else None   # experience on the tree's own track: every node may be chosen
    skills(m, it, chosen.get(h) or starts(h))
    if earned(h) is not None: m[0x86] = which(h)
    if c in KIT_NODES: m[TREE_AT:TREE_AT+2] = (t[c][0] if c in t else struct.unpack_from("<H", m, TREE_AT)[0]).to_bytes(2, "little"); full(); m[NODES_AT:NODES_AT+36] = bytes(int(x) for x in (chosen.get(h) or (KIT_NODES[c] if earned(h) is None else starts(h))).ljust(36, "0")[:36]); return schema.encode(ITEM_LAYOUT, m, absent)
    if c not in t or not t[c][1] or int.from_bytes(m[TREE_AT:TREE_AT+2], "little") != 0xFFFF: return schema.encode(ITEM_LAYOUT, m, absent)
    full(); m[TREE_AT:TREE_AT+2] = t[c][0].to_bytes(2, "little"); n = (chosen.get(h) or (t[c][1] if earned(h) is None else starts(h))).ljust(36, "0")[:36]; z = ornament(c, n); m[0x26:0x28] = (z["content"] if z else 0xFFFF).to_bytes(2, "little");      # the ornament it carries: from there the game dresses the own figure (Project Tiger, talent_node.py)
    q = seeds_of(h); m[NODES_AT:NODES_AT+36] = bytes(int(x, 36) if x == "0" or j >= len(it.get("nodes", [])) or len(it["nodes"][j]["steps"]) < 2 else step(it["nodes"][j], x, q) + 1 for j, x in enumerate(n)); m[SEEDS_AT:SEEDS_AT+len(q)] = q
    return schema.encode(ITEM_LAYOUT, m, absent)
def card(b, state):
    """The Trials Passage with its tree of three boons and, at +0x98, how far its six objectives (54 to 59) are, in the order of the item's own list (Project Tiger: a quest step keeps them there)."""
    import schema
    m, absent, _ = schema.decode(ITEM_LAYOUT, b); m[TREE_AT:TREE_AT+2] = (904).to_bytes(2, "little"); m[NODES_AT:NODES_AT+36] = bytes(int(x) for x in (state or ("111",))[0].ljust(36, "0")); at = [int(x) for x in os.environ["D1_CARD"].split(",")] if os.environ.get("D1_CARD") else (state or (0, []))[1]; struct.pack_into("<%dI" % len(at), m, 0x98, *at); return schema.encode(ITEM_LAYOUT, m, absent)
def purse(p, l):
    """Materials and things to use: [(slot, content, how many)] (career.stacks). A row there has no item object of its own, only the number at +16. One of which there is nothing leaves its slot empty: the others stay where they are."""
    import schema
    m, absent, _ = schema.decode(0x80801714, p)
    for k, c, n in l:
        if n <= 0: continue
        m[0x38+32*k:0x58+32*k] = bytes(32); struct.pack_into("<H", m, 0x38 + 32 * k, c); struct.pack_into("<i", m, 0x48 + 32 * k, n)
    for k in range(340):      # everything else is there once. It said 0 times until 27 Dec 2026, and what one has 0 of the vault does not take
        if m[0x38+32*k:0x3A+32*k] != b"\xff\xff" and not any(m[0x48+32*k:0x4C+32*k]): struct.pack_into("<i", m, 0x48 + 32 * k, 1)
    absent.discard(0x30); stamp(m, 0x38, 340, 0x30, REVS); return schema.encode(0x80801714, m, absent)
RISEN = os.environ.get("D1_RISEN") == "1"      # Player.risen
POST = range(189, 209)      # the Postmaster's Lost Items, 20 places (Project Tiger, docs/state/postmaster.md). From 250 on settle() puts what finds no place among its own kind
def news(p, ring, track=None, latch=None):
    """The list of what is new (profile +0x2AB8: next place, next number, 16 rows of 12 bytes {number, the item's revision, why}): the reward screen shows only things that stand in it. why: 3 a reward, 8 from a vendor, 4 a new step of a quest, 11 one done
    (Project Tiger, docs/activity/pvp/postgame-and-tracking.md, "The mutation journal"; 4, 8 and 11 from recordings of the real servers, zip27/astra.md 7). track: the activity one is in, +0x2C20, which starts the reward screen's own book-keeping; 0xFFFF ends it. +0x2C38 stays 0: late, it crashes the game. latch: 1 for a moment when a mission ends (mission.py), while everybody is still in it: the game goes on by itself to what follows (its activity chain: A Guardian Rises, then the flight to the Tower)."""
    if not ring and track is None: return p
    import schema
    m, absent, _ = schema.decode(0x80801714, p)
    for n, i, why in ring[-16:]: struct.pack_into("<H2xIH", m, 0x2ABC + 12 * (n % 16), n, REVS.get(handle(i, i), 0), why)      # why + 0x200: see Player.risen
    if ring: n = ring[-1][0] + 1; struct.pack_into("<hH", m, 0x2AB8, n % 16, n); absent.discard(0x2AB8)
    if track is not None: struct.pack_into("<H", m, 0x2C20, track); absent.discard(0x2C20)
    if ESTATE and track is not None: struct.pack_into("<Hi", m, 0x2C22, 0xFFFF, 0 if track == 0xFFFF else -1); absent -= {0x2C22, 0x2C24}      # the list it was started from and its number there: none. As the real servers wrote it (recordings); a 0 is a Tower here too
    if latch is not None: m[0x2C38] = latch; absent.discard(0x2C38)      # "completed" (mission.py): only for who has been through a mission, and then its 0 is said too, or it would never rise again
    return schema.encode(0x80801714, m, absent)
def goals(b, at):
    """How far a bounty's or a quest's goals are: +0x98, in the order of the item's own list."""
    import schema
    m, absent, _ = schema.decode(ITEM_LAYOUT, b); struct.pack_into("<%dI" % len(at), m, 0x98, *at); return schema.encode(ITEM_LAYOUT, m, absent)
def bag():
    """(place, backpack slot, content, id) of what is carried: up to nine behind the worn one of its kind."""
    f = os.environ.get("D1_BAGFILE"); carried = [int(x) for x in open(f).read().split()] if f and os.path.exists(f) else BAG    # for tests: read again when it changes
    if ownall(): return []
    t, n, r = item_table(), {}, []; most = lambda pl: 8 - sum(t.get(c, {}).get("place") == pl for c in own())     # nine places count, the first is the kit's: what the character owns comes before these
    for k, c in enumerate(carried):
        pl = t.get(c, {}).get("place")
        if pl not in PLACES or n.get(pl, 0) >= most(pl) or c in EXTRA: continue      # the character has one of its own
        if c in GONE: n[pl] = n.get(pl, 0) + 1; continue      # put away or dismantled: its place stays empty. The next one of the list used to move in, a gun nobody had won (27 Dec 2026)
        n[pl] = n.get(pl, 0) + 1; r.append((pl, PLACES[pl] + n[pl], c, 0xD100000000000400 + (c if f else k)))
    return r
def facts(): return once(os.path.join(HERE, "data", "itemfacts.tsv"), read_facts)
def read_facts():
    """({item: (kind of place, most in a stack, what its button does)}, {kind of place: (first slot, how many)}) (tools/itemfacts.py)"""
    t, b = {}, {}
    try:
        with open(os.path.join(HERE, "data", "itemfacts.tsv"), encoding="utf-8") as f:
            for r in (l.rstrip("\n").split("\t") for l in f):
                if r[0].isdigit(): t[int(r[0])] = int(r[2]), int(r[3]), r[4]
                elif r[0][:1] == "b" and r[0][1:].isdigit(): b[int(r[0][1:])] = int(r[1]), int(r[2])
    except OSError: pass
    return t, b
def ones(): return once(os.path.join(HERE, "data", "itemfacts.tsv"), read_ones)
def read_ones():
    """{item: (the number it shares with whatever counts as the same, or None: any number of them; is each one a thing of its own?)}, item definition +0x80 and +0x8b. A list from before 30 Dec 2026 does not have it: then nothing is said about it."""
    try:
        with open(os.path.join(HERE, "data", "itemfacts.tsv"), encoding="utf-8") as f: return {int(r[0]): (None if r[5] == "-" else r[5], r[6] == "1") for r in (l.rstrip("\n").split("\t") for l in f) if r[0].isdigit() and len(r) > 6}
    except OSError: return {}
def button(c):
    """What the button on this item does (message 402 is sent for every one of them): D it goes away, U it is used or opened, - something else."""
    return facts()[0].get(c, (0, 1, "D"))[2]
def item_table(): return once(os.path.join(HERE, "data", "items.tsv"), read_items)
def read_items():
    t = {}
    with open(os.path.join(HERE, "data", "items.tsv"), encoding="utf-8") as f:
        for l in f:
            r = l.rstrip("\n").split("\t")
            if r[0].isdigit(): t[int(r[0])] = dict(place=int(r[2]), art=[int(x) for x in r[3:6]], obj=int(r[6]), dyes=[tuple(map(int, x.split(":"))) for x in r[7].split(",")] if r[7] != "-" else [])
    return t
class Patch:
    """Overwrite and read bits of a finished message."""
    def __init__(s, b): s.v, s.n = int.from_bytes(b, "big"), len(b) * 8
    def get(s, at, w): return s.v >> (s.n - at - w) & (1 << w) - 1
    def set(s, at, w, x): sh = s.n - at - w; s.v = s.v & ~(((1 << w) - 1) << sh) | (x & (1 << w) - 1) << sh
    def out(s): return s.v.to_bytes(s.n // 8, "big")
def locked(): return once(os.path.join(HERE, "data", "locked-dyes.tsv"), read_locked)
def read_locked():
    """Item -> the channels of its own colours that a shader leaves alone."""
    with open(os.path.join(HERE, "data", "locked-dyes.tsv"), encoding="utf-8") as f: return {int(r[0]): {int(x.split(":")[0]) for x in r[1].strip().split(",") if ":" in x} for r in (l.split("\t") for l in f if l[0].isdigit()) if len(r) > 1}
def ornaments(): return once(os.path.join(HERE, "data", "ornaments.tsv"), read_ornaments)
def read_ornaments():
    """{tree: {node: None for the step that means none, else the ornament's looks}} (logs/perks/catalogue/ornaments.py). Until 27 Dec 2026 the first ornament of everything counted as on and nothing showed it."""
    r, pairs = {}, lambda t: [tuple(map(int, x.split(":"))) for x in t.split(",") if ":" in x]
    try:
        with open(os.path.join(HERE, "data", "ornaments.tsv"), encoding="utf-8") as f:
            for w in (l.rstrip("\n").split("\t") for l in f if l[0].isdigit()): r.setdefault(int(w[0]), {})[int(w[1])] = None if w[2] == "-" else dict(content=int(w[2]), art=[int(x) for x in w[3:6]], dyes=pairs(w[6]) + pairs(w[7]), locked={c for c, _ in pairs(w[7])})
    except OSError: pass
    return r
def sockets(c): return ornaments().get(book().get(kind(c), {}).get("tree"), {})
def bare(c, states):
    """The same states without an ornament."""
    o = sockets(c); return "".join("0" if o.get(j) else "1" if j in o else v for j, v in enumerate(states)) if o else states
def ornament(c, states):
    """The looks of the ornament that is on, or None."""
    return next((v for j, v in sockets(c).items() if v and states[j:j+1] not in ("", "0")), None)
def dress_card(b, cls, worn={}, chosen={}):
    """Peer card: 20 equipment entries of 469 bits from bit 4098: id, content, object, art, 8 extras, two numbers, 6 dyes (channel, dye). The kit has no dyes, which shows plain colours."""
    p, t = Patch(b), item_table(); shade = dict(t.get(kind(worn[13][0]), {}).get("dyes", [])) if 13 in worn else {}      # the shader's colours, by channel
    for place in range(20):
        at = 4098 + 469 * place
        if p.get(at, 1) != 1 or p.get(at + 65, 1) != 1: raise ValueError("equipment list not where expected")
        if place in worn or place in SWAP: c, i = worn.get(place) or SWAP[place]; p.set(at + 1, 64, i); p.set(at + 66, 16, kind(c) ^ U16)
        c = p.get(at + 66, 16) ^ U16; it = t.get(c); h = handle(p.get(at + 1, 64), c)
        if not it: continue
        z = ornament(c, chosen.get(h) or ""); keep = locked().get(c, ())
        if z: it = dict(it, art=z["art"], dyes=z["dyes"][:6] or it["dyes"]); keep = z["locked"] if z["dyes"] else keep      # its model in the place of the item's own (Project Tiger, player_store.rs: ornament_into_list, "replace")
        p.set(at + 100, 16, it["art"][cls if cls in (0, 1, 2) else 0] ^ U16)
        if it["obj"] != 65535: p.set(at + 83, 16, it["obj"] ^ U16)
        for k in range(6):
            ch, dye = (it["dyes"] + [(255, 65535)] * 6)[k]; dye = shade[ch] if place in (1, 2, 3, 4, 5) and ch in shade and ch not in keep else dye; d = at + 313 + 26 * k
            if p.get(d, 1) != 1 or p.get(d + 9, 1) != 1: raise ValueError("dyes not where expected")
            p.set(d + 1, 8, ch ^ 0x80); p.set(d + 10, 16, dye ^ U16)
    return p.out()
def feeds_itself(c):
    """A gun that makes its own ammo and carries none: Ice Breaker, of year one and of year three."""
    return bool(c) and (book().get(c) or {}).get("name") == "Ice Breaker"
def banner(c):
    """user/banner.bin: the wide picture of the emblem worn, 474 x 96 rgba, for the menu's name card (pages.rs). Out of server/data/banners.bin (tools/ui/banners.py); where that is missing the card stays dark."""
    import zlib
    f = os.path.join(os.environ.get("D1_USER", "."), "banner.bin"); b = b""
    try:
        with open(os.path.join(HERE, "data", "banners.bin"), "rb") as h:
            n = struct.unpack("<I", h.read(4))[0]; t = h.read(12 * n)
            for i in range(n):
                k, at, z = struct.unpack_from("<III", t, 12 * i)
                if k == c: h.seek(at); b = zlib.decompress(h.read(z)); break
    except (OSError, struct.error, zlib.error): return
    try:
        if os.path.exists(f):
            with open(f, "rb") as h:
                if h.read() == b: return
        with open(f + ".new", "wb") as h: h.write(b)
        os.replace(f + ".new", f)
    except OSError: pass
SEATS = {}      # which backpack slot each item of the active character has
SAT = {}; WHOSE = [None]      # the same of the other characters
def sit_again(i, seats=None):
    """The seats of this character, as they were. They used to be forgotten here, and everybody's card is made by going through all characters: the next change laid the whole backpack out anew, guns moved and were announced as new (27 Dec 2026)."""
    if WHOSE[0] == i: return
    if WHOSE[0] is not None: SAT[WHOSE[0]] = dict(SEATS)
    SEATS.clear(); SEATS.update(SAT.get(i) or {int(k): v for k, v in (seats or {}).items()}); WHOSE[0] = i
NAMED = {1: "helmet", 2: "pair of gauntlets", 3: "chest armor", 4: "leg armor", 6: "primary weapon", 7: "special weapon", 8: "heavy weapon"}
OUTSIDE = (*range(262, 278), *range(290, 340), *range(250, 262))      # where things lie that find no place among their kind. 278 and 279 are two of the materials (career.stacks): they were written over whatever lay there; 280 to 289 are the artifacts, and what one buys in stacks goes to 250 to 261, so those come last
TAKEN = set()      # the slots stacks lie in now (Player.profile_): some of those are among these, and the later one written hid the other
def settle(l, worn):
    """Item -> backpack slot. Whoever has one keeps it: the game announces an item in another slot as newly won (one thing out of the builder made half the backpack pop up, 25 Dec 2026).
    Among its own kind, nine behind the worn one: elsewhere the character screen shows an empty slot. Worn things never lie outside (a tenth one showed as an empty slot that loads for ever)."""
    t = item_table(); place = lambda c: t.get(kind(c), {}).get("place"); homes = lambda pl: LOOKS.get(pl) or (range(PLACES[pl] + (not (ownall() and (NOVICE[0] or pl in OUTFIT))), PLACES[pl] + (3 if pl == 0 else 10)) if pl in PLACES else range(0))
    for c in [c for c in SEATS if c not in l]: del SEATS[c]
    for c in sorted(dict.fromkeys(l), key=lambda c: (c not in worn, c not in SEATS, c not in worn and SEATS.get(c, 0))):      # who has waited outside takes a free place of its kind before something new does
        if c in SEATS and SEATS[c] in homes(place(c)): continue
        full = {k: x for x, k in SEATS.items() if x != c}; k = next((k for k in homes(place(c)) if k not in full and k not in __import__("orders").HELD), None)
        if k is None and c in worn and (x := next((full[k] for k in homes(place(c)) if full.get(k, next(iter(worn), None)) not in worn), None)) is not None: k = SEATS.pop(x)      # one that nobody wears makes room
        if k is None and c in SEATS and SEATS[c] in OUTSIDE and SEATS[c] not in TAKEN: continue      # nothing free: it stays where it is
        if k is None: k = next((k for k in OUTSIDE if k not in full and k not in TAKEN), None)
        if k is None: SEATS.pop(c, None); continue
        SEATS[c] = k
    for c in dict.fromkeys(l):
        if c not in SEATS and (k := next((k for k in (*homes(place(c)), *OUTSIDE) if k not in SEATS.values() and k not in TAKEN and k not in __import__("orders").HELD), None)) is not None: SEATS[c] = k
    return dict(SEATS)
def dress_profile(b, worn={}, jobs=(), passage=True):
    """Profile: the equipped item ids (20 x 64 bits from bit 62868) and the backpack (181 bits a slot from bit 363: content, id, ...). Everything equipped must also be in the backpack."""
    p = Patch(b); have = {i: c for _, i, c in items()}
    for place, (c, i) in SWAP_PROFILE.items(): p.set(62868 + 64 * place, 64, i)
    for place, slot in PLACES.items():
        i = p.get(62868 + 64 * place, 64); at = 363 + 181 * slot
        if p.get(at, 1) != 1 or p.get(at + 17, 1) != 1: raise ValueError("backpack not where expected")
        if i in have: p.set(at + 1, 16, item_content(have[i]) ^ U16); p.set(at + 18, 64, i)
    t = item_table(); kit = {pl: p.get(363 + 181 * slot + 1, 16) ^ U16 for pl, slot in PLACES.items()}; first = set(); none, some = p.get(363 + 181 * 339, 181), p.get(363 + 181 * PLACES[6], 181)
    if ADOPTED[0]: [(p.set(363 + 181 * PLACES[pl], 181, none), kit.pop(pl)) for pl in OUTFIT]      # it is among the character's own things now
    for pl in () if ADOPTED[0] else (0, 1, 2, 3, 4, 5, 16):       # the kit is a Titan: what this character wears of its own takes the kit's place (its Striker was one of the Hunter's subclasses)
        mine = [c for c in EXTRA if t.get(kind(c), {}).get("place") == pl]
        if pl in worn and worn[pl][0] in mine and worn[pl][0] != kit[pl]: c = mine[0]; i = THING + c; at = 363 + 181 * PLACES[pl]; p.set(at + 1, 16, kind(c) ^ U16); p.set(at + 18, 64, i); first.add(c); kit[pl] = c      # the kit's own Striker, worn, stays where it is under the kit's number; not worn, it lies among the others (it was in no slot at all then, 27 Dec 2026)
    put = f"{os.environ.get('D1_PUT', '')},"; lay = [(c, i) for _, _, c, i in bag()] + [(c, THING + c) for c in own() if c not in first and c not in kit.values() and f":{c}," not in put]
    ids = {}; [ids.setdefault(c, i) for c, i in lay]; ids.update({c: i for c, i in worn.values() if (c, i) in lay})      # the same thing twice (kit and own.txt): the one that is worn. Else a hand is empty, and the Crucible shows no playlists (25 Dec 2026)
    for c, slot in settle([c for c, _ in lay], {c for c, _ in worn.values()}).items():
        i = ids[c]; at = 363 + 181 * slot; p.set(at, 181, some); p.set(at + 1, 16, kind(c) ^ U16); p.set(at + 18, 64, i)
    for x in filter(None, os.environ.get("D1_PUT", "").split(",")):      # a test: D1_PUT=SLOT:CONTENT,.. lays further things there; the last one named is worn
        slot, c = map(int, x.split(":")); at = 363 + 181 * slot; p.set(at, 181, some); p.set(at + 1, 16, c ^ U16); p.set(at + 18, 64, 0xD100000000010000 + c)
    c = 4867; at = 363 + 181 * 133; passage and (p.set(at, 181, some), p.set(at + 1, 16, c ^ U16), p.set(at + 18, 64, 0xD100000000010000 + c))      # the Trials Passage, among the missions (career.py), while one is held
    for slot, c, i, _ in jobs: at = 363 + 181 * slot; p.set(at, 181, some); p.set(at + 1, 16, kind(c) ^ U16); p.set(at + 18, 64, i)
    for place, (_, i) in worn.items(): p.set(62868 + 64 * place, 64, i)     # the backpack stays as it is: it holds worn and spare ones alike
    return p.out()
def plain_profile(b, worn, jobs=(), passage=True, places=()):
    """Profile of a character from the beginning: the backpack holds what it has and nothing of the kit; a place with nothing stays empty. places: its own flags that are on (open_slots does the same for the others, on top of what the kit's profile says)."""
    import schema
    m, absent, _ = schema.decode(0x80801714, b); t = item_table(); none = b"\xff\xff" + bytes(30)
    for k in range(340): m[0x38+32*k:0x58+32*k] = none
    def lay(k, c, i): struct.pack_into("<H6xQi", m, 0x38 + 32 * k, kind(c), i, 1); m[0x4C+32*k:0x58+32*k] = bytes(12)
    for h, k in settle(own(), {h for h, _ in worn.values()}).items(): lay(k, h, THING + h)
    if passage: lay(133, 4867, THING + 4867)
    for k, c, i, _ in jobs: lay(k, c, i)
    for pl in range(20): struct.pack_into("<Q", m, 0x2B80 + 8 * pl, worn[pl][1] if pl in worn else 0)
    m[0x53C0:0x53C0+2048] = bytes(2048)
    for x in places: m[0x53C0+x] = 2
    return schema.encode(0x80801714, m, absent)
def level_40(p, more={}):
    """Experience on the character's own track (progression 117): 400,000 is past the last step, level 40. The level on the plate comes from the card; this one is what the game reckons with:
    without it intellect, discipline and strength had a most of 10 instead of 300, and any stat at all was tier 5."""
    import schema
    m, absent, _ = schema.decode(0x80801714, p); n = struct.unpack_from("<I", m, 0x3660)[0]; have = [struct.unpack_from("<H", m, 0x3664 + 16 * k + 12)[0] for k in range(n)]
    for t, v in {117: 400_000, **more}.items():
        if t not in have: struct.pack_into("<IIIHH", m, 0x3664 + 16 * n, v, 0, 0, t, 0); n += 1
    struct.pack_into("<I", m, 0x3660, n); return schema.encode(0x80801714, unpin(m), absent)
def unpin(m):
    """The kit's profile said "stat 0 is 385" (+0x6FDC: is there anything, +0x6FE0: seven rows of {stat, value}), and the game took that for the Light of whatever one wore. Without it it adds up what is worn (Project Tiger, docs/state/progression.md, "The cause";
    objects/profile.rs clear_stat_overrides, GPL-2.0-or-later). An empty row is stat -1: with 0 there the Light would be 0."""
    if ESTATE and os.environ.get("D1_PIN") != "1": struct.pack_into("<I", m, 0x6FDC, 0); [struct.pack_into("<b3xI", m, 0x6FE0 + 8 * k, -1, 0) for k in range(7)]
    return m
INSPECT_TOP, INSPECTED = 0x8080191C, 0x808017A5
ITEM_AT = 217    # bit of the content index in an item object
def item_content(b): return Patch(b).get(ITEM_AT, 16) ^ U16
def clan_of():
    if __import__("near").clanless(): return "", ""      # on a star that lets us have none; at home it is there again
    d = player_file(); plain = lambda w: "".join(c for c in unicodedata.normalize("NFC", str(d.get(w) or "")) if c.isprintable() and c < "\ue000").strip(); return plain("clan")[:26], plain("tag")[:4]      # 16 bits a letter: a smiley has more and shifted everything behind it
NOVICE, GROWN = [False], {}      # the active character began from the beginning (story.py): it has only what is in EXTRA, and its subclasses this much experience {handle: how much}
ADOPTED = [False]      # the active character owns its ready-made outfit piece by piece (Player.adopt)
OUTFIT = (0, 1, 2, 3, 4, 5, 6, 7, 8, 16)
def ownall(): return NOVICE[0] or ADOPTED[0]
def most(pl): return 3 if pl == 0 else 10 if pl in LOOKS or ownall() and (NOVICE[0] or pl in OUTFIT) else 9      # as many of a kind as the game has places for, the worn one too
EXTRA = []       # what the active character owns beside the usual, from its slot
GONE = set()     # what this character put away or dismantled: also things everybody is handed out (BAG)
WEARS = []       # what it wears without owning it: handed out all the same. A Stormcaller without the subclass among the items lost the whole super at once (26 Dec 2026)
def wears(gear):
    """An account put together by hand may wear things its list of own items does not name."""
    d = os.path.join(KIT, "items"); kit = {item_content(open(os.path.join(d, f), "rb").read()) for f in os.listdir(d)}; WEARS[:] = [int(c) for p, c in gear.items() if int(p) in PLACES and c not in EXTRA and c not in kit and c not in BAG]
def own(): return [c for c in dict.fromkeys(read_own() + EXTRA + WEARS) if c not in GONE]
def read_own():
    """D1_OWN=FILE: content indices of items to own as well. The file is read again whenever it changes (bap.py), while the game runs."""
    f = os.environ.get("D1_OWN")
    return [int(x) for x in open(f).read().split()] if f and os.path.exists(f) else []
def kit_numbers(): return once(os.path.join(KIT, "items"), read_kit)
def read_kit():
    d = os.path.join(KIT, "items"); r = {}
    for f in sorted(os.listdir(d)):
        with open(os.path.join(d, f), "rb") as h: b = h.read()
        r[int.from_bytes(b[:9], "big") >> 7 & (1 << 64) - 1] = item_content(b)
    return r
def numbers():
    """{handle: number} of what is on this character, without building the things themselves: has() and its like are asked all the time."""
    r = {} if NOVICE[0] else dict(kit_numbers())
    if ADOPTED[0]: t = item_table(); r = {i: c for i, c in r.items() if t.get(c, {}).get("place") not in OUTFIT}; r.update({i: c for pl, (c, i) in SWAP_PROFILE.items() if pl not in OUTFIT and t.get(c, {}).get("place") not in OUTFIT}); r.update({THING + h: h for h in own()}); r[THING + 4867] = 4867; return {handle(i, c): i for i, c in r.items()}
    if NOVICE[0]: r.update({THING + h: h for h in own()}); r[THING + 4867] = 4867; return {handle(i, c): i for i, c in r.items()}
    if os.path.basename(KIT) == "geared": r.update({i: c for c, i in SWAP_PROFILE.values()}); r.update({i: c for _, _, c, i in bag()}); r.update({THING + h: h for h in own()}); r[THING + 4867] = 4867
    o = {}
    for i, c in r.items(): o.setdefault(handle(i, c), i)
    return o
def by_id(i):
    """The handle of the thing with this number, or None. One thing can stand in the profile under two numbers, the outfit's and its own: numbers() keeps one of them, the console may name the other."""
    h = next((h for h, k in numbers().items() if k == i), None); return h if h is not None else next((handle(k, item_content(b)) for _, k, b in items() if k == i), None)
MADE, MADE_OF = {}, []      # number -> (what it was made from, the finished object); the tables it was made with
def made(i, b, t, chosen):
    """One finished item object, kept until something it is made from changes. Every purchase, every swap built all of them again, up to three times over: 1.1 s before the answer went out with 180 things, and the clicks piled up behind it (the user, 30 Dec 2026)."""
    of = [t, book(), rolls(), ornaments(), once(os.path.join(HERE, "data", "quality.json"), read_quality)]
    if len(MADE_OF) != len(of) or any(x is not y for x, y in zip(MADE_OF, of)) or len(MADE) > 3000: MADE.clear(); MADE_OF[:] = of
    h = handle(i, item_content(b)); s = ROLLED.get(h); key = (bytes(b), h, chosen.get(h), SEEDS.get(h), LAID.get(str(h), {}).get("seeds"), tuple(s) if s else None, light_of(h), earned(h), which(h), NOVICE[0], GROWN.get(h, 0), *map(os.environ.get, ("D1_ITEM_LEVEL", "D1_ME", "D1_XP"))); at = i, chosen.get(h); k = MADE.get(at)
    if not k or k[0] != key: k = MADE[at] = key, lit(with_stats(grow(b, t, chosen), chosen))
    return k[1]
def items(chosen={}):
    """What the profile's slots refer to: one object per item the character holds, keyed by the item's own id (its first field)."""
    d = os.path.join(KIT, "items"); r = {}
    for f in sorted(os.listdir(d)):
        with open(os.path.join(d, f), "rb") as h: b = h.read()
        r[int.from_bytes(b[:9], "big") >> 7 & (1 << 64) - 1] = b
    if os.path.basename(KIT) == "geared":
        plain = r[0xD100000000000305]       # the Ghost: an item without a talent tree, as a template
        if NOVICE[0]: r = {}
        for c, i in () if NOVICE[0] else SWAP_PROFILE.values(): p = Patch(plain); p.set(1, 64, i); p.set(ITEM_AT, 16, c ^ U16); r[i] = p.out()
        for _, _, c, i in bag(): p = Patch(plain); p.set(1, 64, i); p.set(ITEM_AT, 16, c ^ U16); r[i] = p.out()
        for c in dict.fromkeys((*own(), *chosen.get(-3, ()))):    # -3: what lies in the vault. Items in any backpack slot, so that the game loads their definitions (for tools/gearbook.py)
            p = Patch(plain); p.set(1, 64, THING + c); p.set(ITEM_AT, 16, kind(c) ^ U16); r[THING + c] = p.out()
        if chosen.get(-1, 0) is not None: c = 4867; p = Patch(plain); p.set(1, 64, 0xD100000000010000 + c); p.set(ITEM_AT, 16, c ^ U16); r[0xD100000000010000 + c] = card(p.out(), chosen.get(-1))
        for _, c, i, at in chosen.get(-2, ()): p = Patch(plain); p.set(1, 64, i); p.set(ITEM_AT, 16, c ^ U16); r[i] = goals(p.out(), at)      # bounties and quests (jobs.py)
        t = trees(); r = {i: made(i, b, t, chosen) for i, b in r.items()}
    return [(ITEM_TYPE, i, b) for i, b in r.items()]

def one(c, chosen={}):
    """A single item object in the game's own form (184 bytes), as the character gets it: for the prizes on the end screen."""
    import schema
    with open(os.path.join(KIT, "items", next(f for f in sorted(os.listdir(os.path.join(KIT, "items"))) if ghost(f))), "rb") as h: p = Patch(h.read())
    p.set(1, 64, THING + c); p.set(ITEM_AT, 16, kind(c) ^ U16); return bytes(schema.decode(ITEM_LAYOUT, lit(with_stats(grow(p.out(), trees(), chosen), chosen)))[0])
def ghost(f):
    with open(os.path.join(KIT, "items", f), "rb") as h: return int.from_bytes(h.read(9), "big") >> 7 & (1 << 64) - 1 == 0xD100000000000305

def alone(f):
    """One at a time with this account: cards() goes through all characters, and a change made meanwhile would be of the wrong one."""
    def g(s, *a, **k):
        with s.lock: return f(s, *a, **k)
    g.__doc__ = f.__doc__; return g
class Player:
    """One account with up to three characters, saved in user/account.json: `slots`, one entry each {id, character, gear, nodes, flags, own}, and `active`, the one last played.
    look, raw, gear, nodes and flags are always the active one's; they also stand at the top of the file, where the tools for test players read and write them."""
    MOST = 3
    def __init__(s, key, path=None):
        s.key, s.path, s.look, s.raw, s.settings, s.chosen, s.version, s.flags, s.gear, s.nodes = key, path, None, "", "", False, 0, [], {}, {}; s.fresh = False      # fresh: the first character made here begins at the beginning (tools/main.py account)
        s.slots, s.at, s.vault, s.loadouts, s.lock = [], 0, [], {}, threading.RLock(); s.place = 0xFFFF; s.rolls, s.ring, s.track, s.lying, s.serial, s.given, s.money, s.found = {}, [], None, {}, 0, {}, {}, []
        if path and os.path.exists(path):
            with patient.look(path) as f: d = json.load(f)      # the thread of the connection before may be saving: refused, it ended this one
            s.fresh = bool(d.get("fresh"))
            if ESTATE and "serial" not in d: s.before(path)
            s.serial = d.get("serial", 0); s.money = dict(d.get("money", {})); s.found = list(d.get("found", [])); s.vault = list(d.get("vault", [])); s.rolls = dict(d.get("rolls", {})); s.settings = d.get("settings", ""); top = {k: d.get(k) or e for k, e in (("character", ""), ("gear", {}), ("nodes", {}), ("flags", []), ("own", []))}
            s.slots = [dict(x) for x in d.get("slots", [])]; s.at = min(max(0, d.get("active", 0)), max(0, len(s.slots) - 1))
            if not s.slots and top["character"]: s.slots = [dict(top, id=CHARACTER)]
            elif s.slots: s.slots[s.at].update({k: v for k, v in top.items() if k in d})       # the top may have been edited by hand or by a tool
            if not d.get("ornaments"):      # from before 27 Dec 2026: the first ornament of everything counted as on, chosen by nobody
                off = lambda x: x.get("nodes") and x.__setitem__("nodes", {k: bare(int(k), v) for k, v in x["nodes"].items()})
                for x in s.slots: off(x); [off(l) for l in (x.get("loadouts") or {}).values()]
                for c, q in s.rolls.items(): q.get("nodes") and q.__setitem__("nodes", bare(int(c), q["nodes"]))
            VREVS.clear(); VREVS.update(kept(d.get("revs", {}))); COUNTS.clear(); s.load(); s.apart()
    def adopt(s):
        """Once: what is there of the ready-made outfit becomes this character's own. As something handed out on top it went away again when something was won or put on in its place (30 Dec 2026).
        All of it, however many there are of a kind already: nothing is ever dropped. What has no place among its kind lies outside (settle) until one is free."""
        x = s.slots[s.at] if s.slots else {}
        if not ESTATE or not s.look or NOVICE[0] or ADOPTED[0] or x.get("begin") or os.path.basename(KIT) != "geared": return
        t, b = item_table(), book(); place = lambda c: t.get(kind(c), {}).get("place"); old = s.marks(); l = [(c, i) for _, _, c, i in bag()]; swap = {place(c): (c, i) for c, i in SWAP_PROFILE.values()}; kit = {**{place(c): (c, i) for i, c in kit_numbers().items()}, **swap}
        for pl, (c, i) in kit.items():
            if pl in OUTFIT and (s.gear.get(pl, c) == c or c not in GONE and b.get(c, {}).get("cls") in ("", s.cls())): s.gear.setdefault(pl, c); l.insert(0, (c, i))
        ADOPTED[0] = x["adopted"] = True
        for c, i in l:
            if c in EXTRA: continue
            if c in s.post():      # one of its sort waits at the Postmaster under the same number: that one gets a number of its own, with its roll
                h = s.another(c); s.post()[s.post().index(c)] = h; c in s.lying and s.lying.__setitem__(h, s.lying.pop(c)); [d.__setitem__(h, d.pop(c)) for d in (SEEDS, ROLLED, LIGHTS, EARNED, s.nodes) if c in d]
            s.gain(c); f"{i:x}" in old and old.__setitem__(f"{THING + c:x}", old.pop(f"{i:x}"))
        s.apart(); s.save()
    def before(s, path):
        """The account as the last version left it, kept once beside it: account.before-estate.json."""
        import shutil; f = os.path.join(os.path.dirname(path) or ".", "account.before-estate.json")
        try: os.path.exists(f) or shutil.copyfile(path, f)
        except OSError: pass
    def another(s, h):
        """A handle nobody of this account has, for one more thing of the same sort."""
        used = {int(x) for z in s.slots for x in (*z.get("own", []), *z.get("post", []))} | {*EXTRA, *s.vault, *s.post()}; s.serial = s.serial % 0xFFF0 + 1
        while s.serial << 16 | kind(h) in used: s.serial = s.serial % 0xFFF0 + 1
        return s.serial << 16 | kind(h)
    def new(s, c):
        """The handle for something just won or bought: the content number while there is no other of its sort."""
        return c if not ESTATE or c not in s.has() and c not in s.vault and c not in s.post() else s.another(c)
    def all_kinds(s):
        """Every sort of thing this character can reach: on it, in the vault, at the Postmaster."""
        return {kind(h) for h in (*s.has(), *s.vault, *s.post())}
    def find(s, c, there=None):
        """Which one is meant by a content number (orders from the page in the game, loadouts from before): the very handle, else the worn one of its sort, else any. None: there is none."""
        l = list(s.has()) if there is None else list(there); return c if c in l else next((h for h in s.gear.values() if h in l and kind(h) == kind(c)), None) or next((h for h in sorted(l) if kind(h) == kind(c)), None)
    def apart(s):
        """What lies in the vault under a number this character has too (each of two characters had the same gun, and one put his away) gets one of its own."""
        if not ESTATE: return
        have = s.has()
        for c in [c for c in s.vault if c in have]:
            h = s.another(c); s.vault[s.vault.index(c)] = h
            for d in (s.rolls, LAID): str(c) in d and d.__setitem__(str(h), d.pop(str(c)))
    def recall_as(s, old, h):
        """A thing gets another handle, because there is one with its own where it goes: its roll and the loadouts of this character go along."""
        for d in (SEEDS, ROLLED, LIGHTS, EARNED, s.nodes):
            if old in d: d[h] = d.pop(old)
        m = s.marks(); f = m.pop(f"{THING + old:x}", None)
        if f: m[f"{THING + h:x}"] = f
        for l in s.loadouts.values():
            l["gear"] = {k: h if v == old else v for k, v in l["gear"].items()}
            for w in ("nodes", "seeds"): str(old) in l.get(w, {}) and l[w].__setitem__(str(h), l[w].pop(str(old)))
        return h
    def load(s):
        """The active slot becomes the character."""
        x = s.slots[s.at] if s.slots else {}; s.raw = x.get("character", ""); s.look = Look(bytes.fromhex(s.raw)) if s.raw else None
        s.gear = Gear({int(k): v for k, v in x.get("gear", {}).items()}); ADOPTED[0] = bool(x.get("adopted")); REVS.clear(); REVS.update(kept(x.get("revs", {}))); s.nodes = {int(k): v for k, v in x.get("nodes", {}).items()}; s.flags = list(x.get("flags", [])); s.loadouts = {k: dict(v) for k, v in x.get("loadouts", {}).items()}; EXTRA[:] = x.get("own", []); NOVICE[0] = bool(x.get("novice")); GROWN.clear(); GROWN.update({int(k): v for k, v in x.get("skill", {}).items()}); sit_again(x.get("id"), x.get("seats")); GONE.clear(); GONE.update(x.get("gone", [])); SEEDS.clear(); SEEDS.update({int(k): v for k, v in x.get("seeds", {}).items()}); ROLLED.clear(); ROLLED.update({int(k): v for k, v in x.get("stats", {}).items()}); LIGHTS.clear(); LIGHTS.update({int(k): v for k, v in x.get("lights", {}).items()}); EARNED.clear(); EARNED.update(noted(x.get("earned"))); LAID.clear(); LAID.update({k: v for k, v in s.rolls.items() if int(k) in s.vault}); wears(s.gear); [s.gain(c) for c in list(WEARS)]      # what it wears is its own from here on: it was gone after the next start with something else on
    def store(s):
        if s.slots: s.slots[s.at].update(character=s.raw, gear={str(k): v for k, v in s.gear.items()}, nodes={str(k): v for k, v in s.nodes.items()}, flags=s.flags, own=list(EXTRA), revs={str(k): v for k, v in REVS.items()}, seats={str(k): v for k, v in SEATS.items()}, gone=sorted(GONE), loadouts=s.loadouts, seeds={str(k): v for k, v in SEEDS.items()}, stats={str(k): v for k, v in ROLLED.items()}, **({"lights": {str(k): v for k, v in LIGHTS.items()}} if LIGHTS or "lights" in s.slots[s.at] else {}), **({"earned": {str(k): v for k, v in EARNED.items()}} if EARNED or "earned" in s.slots[s.at] else {}))
    def save(s):
        with SAVING: s.write()      # the closet's thread and the game's connection saved at the same moment: one took the other's file away, FileNotFoundError ended the connection and the game had to sign in anew, 40 s (flown 31 Dec 2026)
    def write(s):
        s.store()
        if not s.path: return
        t = s.path + ".new"; top = s.slots[s.at] if s.slots else {}
        with open(t, "w", encoding="utf-8") as f: json.dump({"character": s.raw, "settings": s.settings, "flags": s.flags, "gear": s.gear, "nodes": s.nodes, "own": top.get("own", []), "vault": s.vault, "rolls": s.rolls, **({"serial": s.serial, "money": s.money, "found": s.found} if ESTATE or s.serial or s.money or s.found else {}), "revs": {str(k): v for k, v in VREVS.items()}, "active": s.at, "slots": s.slots, **({"fresh": 1} if s.fresh else {}), "ornaments": 1, "saved": time.strftime("%Y-%m-%d %H:%M:%S")}, f, indent=1)
        for n in range(20):      # never leaves a half-written file
            try: os.replace(t, s.path); break
            except PermissionError:      # somebody has it open at this very moment: seen once in a test on 27 Dec 2026
                if n == 19: raise
                time.sleep(.02)
    def select(s, i):
        """The character with this id is played from now on. False: there is none."""
        n = next((n for n, x in enumerate(s.slots) if x["id"] == i), None)
        if n is None: return False
        s.store(); s.at = n; s.load(); s.apart(); s.afresh(); s.chosen = True; s.ring, s.track, s.lying = [], None, {}; s.__dict__.pop("rec", None); s.__dict__.pop("undo", None); s.save(); return True
    def afresh(s):
        """Whoever left the first mission halfway is sent into it again, films and all, whenever he is chosen: the recordings show it four times (Ad Astra, 28 May 2026, 23:48 to 00:57; 2838 stays on until the mission is done). For the game 836 says that all of it is over; here it comes with the opening film (WATCHED)."""
        import story
        if story.prologue(s) and 836 in s.flags: s.flags.remove(836)
    def leave(s):
        """Back to the character choice; everything stays saved."""
        s.save(); s.chosen = False
    @alone
    def change(s):
        """Family 4 as a change with only what is different from what the game has. With every item in it, each swap of a gun looked like getting them all again (drop animations).
        What is there no more must be said: a record of length 0, before everything else (Project Tiger, docs/protocol/queuez.md and replication.md). Until 28 Dec 2026 it was only left out, and stayed in the game's memory until the next sign-in."""
        o = [(ACCOUNT_TYPE, s.key, account(s.key, s.ids(), PROFILE, bytes.fromhex(s.settings), s.purse(), s.vault, s.spare(), s.quests(), s.planes())), (PROFILE_TYPE, PROFILE, s.profile())] + s.sent(); now = {x[:2] for x in o}; gone = [k for k in s.given if k not in now] if ESTATE else []; n = [(*k, b"") for k in gone] + ([x for x in o if s.given.get(x[:2]) != x[2]] or o[1:2])
        [s.given.pop(k) for k in gone]; s.given.update({(t, i): b for t, i, b in n if b}); s.version += 1; return family(4, s.key, n, s.version, False)
    MOST_THINGS = 500      # the game has room for 666 (one more ends the session: "object_instance_not_found"), and a delivery stays below 0x20000 bytes: 500 are 115 KB with everything else (Project Tiger, queuez.md)
    def sent(s):
        """The items that go to the game: all, or if there are too many of them without the last ones of the vault."""
        l = items(s.with_card())
        if not ESTATE or len(l) <= s.MOST_THINGS: return l
        far = {THING + h for h in s.vault}; keep = [x for x in l if x[1] not in far]; return keep + [x for x in l if x[1] in far][:max(0, s.MOST_THINGS - len(keep))]
    def left(s):
        """Family 4 with nobody playing: a fresh start without the profile. Only that makes the game leave (a change without it, an id of 0 and a fresh start that keeps it were all ignored). Needs pace.rs fresh_profile."""
        s.version = 0; s.given = {} if ESTATE else s.given; return family(4, s.key, [(ACCOUNT_TYPE, s.key, account(s.key, s.ids(), 0, bytes.fromhex(s.settings), None, s.vault))])
    def create(s, raw):
        """-> the new character's id, or None: all places taken."""
        free = next((CHARACTER + n for n in range(s.MOST) if all(x["id"] != CHARACTER + n for x in s.slots)), None)
        if free is None: return None
        Look(raw); s.store(); seen = [f for f in s.WATCHED.values() if any(f in x.get("flags", []) for x in s.slots)]      # the opening film belongs to the first one
        s.slots.append(dict(id=free, character=raw[:50].hex(), gear={}, nodes={}, flags=seen, own=[], **begun())); s.at = len(s.slots) - 1; s.load(); s.basics(); s.outfit(); s.chosen = True
        if s.fresh:      # chosen in the start window already; where the tables for it are missing the page in the game asks, as for every other one
            import story; s.fresh = False
            if story.ON() and story.outfit(s): story.start(s)
        s.save(); return free
    def basics(s):
        """What everybody is handed out has the Light of a beginner on a new character; on the ones from before it stays at 400."""
        for c in s.has(): s.handed(c, rules.START)
    def handed(s, c, n=None):
        """The Light of something that was not won."""
        if item_table().get(kind(c), {}).get("place") in LIT: LIGHTS[c] = rules.handed(kind(c), s.light() if n is None else n)
    def light(s):
        """The Light of the active character: of what it wears."""
        return worn_light(s.on([x for x in numbers() if item_table().get(kind(x), {}).get("place") in LIT]))
    def outfit(s):
        """What a new character starts with: the outfits for its class (presets) as loadouts, the first one on. `begin` stays with the slot until one is chosen on the page in the game (order "begin"). It used to wear the kit, and that is a Titan's."""
        l = presets().get("classes", {}).get(s.cls(), []); mine = set() if ESTATE else set(s.vault); its = {}      # things of its own: what lies in the vault stays there, whatever sort it is. Without numbers of their own two of a sort cannot be told apart, there it is fetched as before
        def new(c):
            if c not in its: its[c] = s.another(c) if ESTATE and (c in s.vault or c in s.post()) else c
            return its[c]
        for n, x in enumerate(l):
            g = {int(k): new(c) for k, c in x["gear"].items()}; own_ = [c for c in g.values() if c not in mine]; nodes, seeds = ({c: v for c, v in ((new(int(c)), v) for c, v in x[k].items()) if c in own_} for k in ("nodes", "seeds"))
            [(s.gain(c), s.handed(c, rules.START)) for c in own_]; s.nodes.update(nodes); SEEDS.update(seeds); s.loadouts[x["name"]] = dict(gear={str(k): c for k, c in g.items()}, nodes={str(c): v for c, v in nodes.items()}, seeds={str(c): v for c, v in seeds.items()})
        s.apart()
        if l: s.slots[s.at]["begin"] = 1; s.wear_loadout(l[0]["name"])
    def beginning(s):
        """start.txt for the page in the game: name, worn now?, what it is for, its things by name, their numbers. Empty: nothing to choose (any more)."""
        with s.lock:
            if not s.slots or not s.slots[s.at].get("begin"): return ""
            r = []
            import story
            for x in presets().get("classes", {}).get(s.cls(), []):
                g = {int(k): c for k, c in x["gear"].items()}; rare = [g[pl] for pl in (1, 2, 3, 4) if pl in g and book().get(g[pl], {}).get("rarity") == "exotic"]
                r.append("\t".join((x["name"], str(int(all(kind(s.gear.get(k, -1)) == c for k, c in g.items()))), x["line"], ", ".join(called(c) for c in (g[0], *(g[pl] for pl in (6, 7, 8)), *rare)), ",".join(str(g[pl]) for pl in (0, 6, 7, 8, 1, 2, 3, 4, 5, 16, 13, 11, 9) if pl in g))) + "\n")
            if story.ON() and story.outfit(s): r.append("\t".join(("From the beginning", "0", "Level 1, a plain gun and the first mission. Everything else you find, earn and buy yourself. What this character has now is gone then.", "", "0")) + "\n")
            return "".join(r)
    def begin(s, n):
        """Outfit n (from 1) is put on, or with 0 it stays as it is; the page does not ask again."""
        l = presets().get("classes", {}).get(s.cls(), [])
        if not s.slots[s.at].get("begin"): raise ValueError("this character has begun already")
        import story
        if n == len(l) + 1 and story.ON(): story.start(s); return "Your first mission waits on Earth"
        if not 0 <= n <= len(l): raise ValueError("no such outfit")
        if n: s.wear_loadout(l[n - 1]["name"])
        s.slots[s.at].pop("begin"); s.save(); return f"{l[n - 1]['name']} is equipped" if n else ""
    def delete(s, i):
        """Only the one named. -> its look, or None and nothing done. What was is kept in deleted.json beside the account."""
        n = next((n for n, x in enumerate(s.slots) if x["id"] == i), None)
        if n is None: return None
        s.store(); x = s.slots.pop(n); s.at = 0 if n == s.at else s.at - (n < s.at); s.load(); s.chosen = False; s.save()      # the last one may go too: then the game makes a new one
        if s.path:
            with open(os.path.join(os.path.dirname(s.path) or ".", "deleted.json"), "a", encoding="utf-8") as f: f.write(json.dumps(dict(x, deleted=time.strftime("%Y-%m-%d %H:%M:%S"))) + "\n")
        return str(Look(bytes.fromhex(x["character"])))
    def keep_settings(s, raw):
        if raw.hex() != s.settings: s.settings = raw.hex(); s.save(); return True
    # Prologue cinematic -> the unlock flag that stops it from playing again (printed by the shim as PROLOGUE, from the game's own rule).
    WATCHED = {233: 836}
    def watched(s, activity):
        f = s.WATCHED.get(activity)
        if f and f not in s.flags: s.flags.append(f); s.save()
        return f
    def equip(s, i):
        """Wear the item with this id. Returns its handle, or None for an item nobody has."""
        c = by_id(i); pl = item_table().get(kind(c), {}).get("place")
        if pl is None: return None
        s.gear[pl] = c; s.save(); return c
    # ---- the closet: loadouts, vault, dismantling. By handle (kind()). Everything is checked first; an order that cannot be done changes nothing (ValueError says why).
    def has(s): return set(numbers())
    def fits(s, c):
        c = kind(c); it = item_table().get(c)
        if not it or it["place"] not in PLACES and it["place"] not in range(20): raise ValueError(f"{c} is nothing one can wear")
        return it["place"]
    def lone(s, c):
        """One exotic weapon and one exotic piece of armour at a time, as the game has it: what has to go on in other places when c does. {place: item}"""
        rare = lambda x: book().get(kind(x), {}).get("rarity"); g = next((g for g in ((6, 7, 8), (1, 2, 3, 4)) if s.fits(c) in g), ()); r = {}
        if rare(c) != "exotic": return r
        for pl in g:
            mine = [h for h in numbers() if item_table().get(kind(h), {}).get("place") == pl]; now = s.gear.get(pl) or next(iter(mine), None)
            if pl == s.fits(c) or rare(now) != "exotic": continue
            r[pl] = next((x for x in mine if rare(x) not in ("exotic", None) and book()[kind(x)].get("cls") in ("", book()[kind(c)].get("cls") or book()[kind(x)].get("cls"))), None)
            if r[pl] is None: raise ValueError(f"only one exotic at a time: put another {NAMED.get(pl, 'thing')} on first")      # nothing is made for it (until 30 Dec 2026 a legendary was handed out)
        return r
    def with_card(s):
        import career, jobs; return {**s.nodes, -1: (career.boons(s), career.pips(s)) if career.held(s) else None, -2: jobs.places(s), -3: [c for c in dict.fromkeys((*s.vault, *s.post())) if kind(c) in item_table() or ESTATE and kind(c) in __import__("engrams").table()[0]]}
    def keep_loadout(s, name):
        name = " ".join(str(name).split())[:32]
        if not name: raise ValueError("a loadout needs a name")
        have = s.has(); g = {pl: c for pl, c in s.gear.items() if c in have}; [s.gain(c) for c in g.values() if c in WEARS]      # worn without being owned (a friend's first outfit): it was gone after the next start with something else on, and the loadout with it
        s.loadouts[name] = dict(gear={str(k): v for k, v in g.items()}, nodes={str(c): s.nodes[c] for c in g.values() if c in s.nodes}, seeds={str(c): SEEDS[c] for c in g.values() if c in SEEDS}); s.save(); return name
    def wear_loadout(s, name):
        l = s.loadouts.get(name)
        if not l: raise ValueError(f"no loadout named {name}")
        have = s.has(); g = {}; w = {}      # by now the very thing may be gone and another of its sort there
        for k, v in l["gear"].items():
            h = v if v in have or v in s.vault or v in s.post() else s.find(v, have) or s.find(v, s.vault) or v
            if h != v and v not in BAG: w[str(v)] = str(h)
            else: h = v
            g[int(k)] = h
        l = dict(l, **{x: {w.get(k, k): v for k, v in l.get(x, {}).items()} for x in ("nodes", "seeds")}); lost = [c for c in g.values() if c not in have and c not in s.vault and c not in s.post() and (c not in BAG or c in GONE)]; wrong = [c for pl, c in g.items() if s.fits(c) != pl]
        if lost or wrong: raise ValueError(f"{' and '.join(called(c) for c in lost or wrong)} {'is not here any more' if lost else 'does not fit there'}")
        [s.spot(pl) for pl, c in g.items() if c not in have]      # all of it is asked before anything is fetched
        for pl, c in g.items():      # out of the vault
            if c not in have: c in s.vault and s.lift(c); s.gain(c)
        s.gear.update(g); s.nodes.update({int(k): lawful(int(k), s.nodes.get(int(k)) or starts(int(k)), v) for k, v in l.get("nodes", {}).items()}); SEEDS.update({int(k): v for k, v in l.get("seeds", {}).items()}); s.save(); return g
    def name_loadout(s, old, new):
        """Another name, the same place in the list."""
        new = " ".join(str(new).split())[:32]
        if old not in s.loadouts: raise ValueError(f"no loadout named {old}")
        if not new: raise ValueError("a loadout needs a name")
        if new != old and new in s.loadouts: raise ValueError(f"there is a loadout named {new} already")
        s.loadouts = {new if k == old else k: v for k, v in s.loadouts.items()}; s.save(); return new
    def spot(s, pl):
        """Is there a place for one more of this kind? If not, the player decides what goes: nothing is put away by itself."""
        if sum(item_table().get(kind(x), {}).get("place") == pl for x in EXTRA) + __import__("orders").lying(s, pl) >= most(pl): raise ValueError("no room for this kind: put one in the vault or dismantle one first")
    def rows(s):
        """What lies in the 340 places of the backpack as the game has it: [(content or -1, how many)]."""
        import schema
        m = schema.decode(0x80801714, s.profile_())[0]; return [(-1 if c == 0xFFFF else c, n) for c, n in ((struct.unpack_from("<H", m, 0x38 + 32 * k)[0], struct.unpack_from("<i", m, 0x48 + 32 * k)[0]) for k in range(340))]
    def refuses(s, c, many=1, costs=()):
        """Why the game itself would not let this be bought, or "". Its own check (exe+ffe270, asked by exe+104f110 before message 901 goes out and for the greyed out sale): only one of what is the same can be on the character, the vault does not count, and there has to be a place among its kind,
        unless a thing of that kind is part of the price. So the server says no only where the game does, and whoever clicks quicker than the change comes back pays nothing."""
        kinds, homes = facts(); one = ones()
        if c not in kinds or c not in one or not s.slots or not s.look or os.path.basename(KIT) != "geared": return ""
        bucket, top, _ = kinds[c]; same, thing = one[c]
        if bucket not in homes or bucket in (31, 32, 33, 34, 35): return ""      # the currencies lie in the account's list
        l = s.rows()
        if same:
            for x, n in l:
                if x >= 0 and one.get(x, (None,))[0] == same and (x != c or thing or n + many > kinds[x][1]): return f"only one {called(c)} can be on a character" if thing or x != c else f"no more than {top} of {called(c)}"
        first, wide = homes[bucket]; l = l[first:first + wide]
        if any(x < 0 for x, _ in l) or not thing and sum(max(0, top - n) for x, n in l if x == c) >= many: return ""
        if top == 1 and any(kinds.get(x, (0, 0))[:2] == (bucket, 1) for x in costs): return ""      # what is paid with makes the place (exe+104f2c6..104f340): an engram at the Cryptarch
        return "no room for this kind: put one in the vault or dismantle one first"
    def shelf(s):
        """The loadouts as lines: name, worn now?, its guns and subclass as far as their names are known."""
        with s.lock:
            r = []
            for k, l in s.loadouts.items():
                g = {int(a): b for a, b in l["gear"].items()}; r.append(f"{k}\t{int(all(s.gear.get(a) == b for a, b in g.items()))}\t" + ", ".join(n for n in (called(g[pl]) for pl in (6, 7, 8) if pl in g) if not n.startswith("item ")) + "\t" + ",".join(str(kind(g[pl])) for pl in (0, 6, 7, 8, 1, 2, 3, 4, 5, 16, 13, 11, 10, 9, 14, 12) if pl in g))
            return "".join(x + "\n" for x in r)
    def drop_loadout(s, name):
        if s.loadouts.pop(name, None) is None: raise ValueError(f"no loadout named {name}")
        s.save()
    def part(s, c):
        """Off this character. Not what is worn, nor what the kit itself holds (every place needs something)."""
        if c not in s.has(): raise ValueError(f"{c} is not on this character")
        if c in s.gear.values(): raise ValueError(f"{c} is being worn")
        if c not in EXTRA and c not in [x[2] for x in bag()]: raise ValueError(f"{c} belongs to the basic outfit")
        if c in EXTRA: EXTRA.remove(c)
        if c < 65536: GONE.add(c)
    def carry(s, i, bucket, vendor=26):
        """Message 405, the vault in the Tower: the item with this id, and the kind of place it lies in now: 0x16 to 0x18 is the vault."""
        with s.lock:
            c = handle(i, -1)
            if vendor in (20, 36):      # the Postmaster of the Tower or the Reef: out of the Lost Items, into the backpack
                if c not in s.post(): raise ValueError("it is not at the Postmaster")
                if z := ESTATE and __import__("engrams").collect(s, c): return z
                s.room(s.fits(c)); s.gain(c); s.save(); return f"{called(c)} is collected from the Postmaster"
            if bucket in (0x16, 0x17, 0x18): return f"{called(s.take(c))} is out of the vault"
            c = by_id(i)
            if c is None: raise ValueError(f"no item {i:x}")
            if s.fits(c) in (0, 15): raise ValueError(f"{called(c)} stays on the character")      # subclasses and missions have no place there (Project Tiger, docs/state/in-game-vault.md)
            if not ESTATE and c in s.vault: raise ValueError(f"there is one {called(c)} in the vault already")      # another character's; things are known by their number here
            if len(shelves([*s.vault, s.another(c) if ESTATE else c])) <= len(shelves(s.vault)): raise ValueError("the vault is full")
            return f"{called(s.put_away(c))} is in the vault"
    def put_away(s, c):
        if not ESTATE and c in s.vault: raise ValueError(f"there is one {called(c)} in the vault already")
        s.part(c); c = s.lay(c); s.save(); return c
    def lay(s, c):
        """Into the vault, with its roll: whoever of the account takes it out gets it as it was. -> its handle: another one if the vault has one of that number from somebody else."""
        if c in s.vault: c = s.recall_as(c, s.another(c))
        s.vault.append(c); r = dict(seeds=SEEDS.get(c), stats=ROLLED.get(c), light=light_of(c) if item_table().get(kind(c), {}).get("place") in LIT else None, nodes=s.nodes.get(c)); r = {k: v for k, v in r.items() if v}; s.rolls.pop(str(c), None); LAID.pop(str(c), None); LIGHTS.pop(c, None)
        if (e := EARNED.pop(c, None)) is not None: r["earned"] = e      # 0 counts too
        if r: s.rolls[str(c)] = LAID[str(c)] = r
        return c
    def lift(s, c, own=True):
        """Out of the vault, with its Light. own: also with the roll it was put there with. What was put there before 27 Dec 2026 has none written down; its owner still has it."""
        s.vault.remove(c); r = s.rolls.pop(str(c), None); LAID.pop(str(c), None)
        if r and "light" in r: LIGHTS[c] = r["light"]
        EARNED.pop(c, None); r and "earned" in r and EARNED.update(noted({c: r["earned"]}))
        if r and own:
            for k, d in (("seeds", SEEDS), ("stats", ROLLED), ("nodes", s.nodes)): d.pop(c, None); k in r and d.__setitem__(c, r[k])
    def fetch(s, c):
        """Out of the vault and onto this character. -> its handle: another one if the character has one of that number."""
        if not ESTATE or c not in s.has(): s.lift(c); s.gain(c); return c      # without D1_ESTATE every thing keeps its number, also one the kit has too (28 Dec 2026)
        h = s.another(c); r = s.rolls.pop(str(c), None); LAID.pop(str(c), None); s.vault.remove(c)
        for k, d in (("seeds", SEEDS), ("stats", ROLLED), ("light", LIGHTS), ("earned", EARNED), ("nodes", s.nodes)): r and k in r and d.__setitem__(h, r[k])
        s.gain(h); return h
    def post(s): return s.slots[s.at].get("post", []) if s.slots else []
    def hand(s, c):
        """Something won or bought: into the backpack, or to the Postmaster if there is no place among its kind. Never into the vault: only the player puts things there (the user, 30 Dec 2026). -> where"""
        pl = s.fits(c)
        if sum(item_table().get(kind(x), {}).get("place") == pl for x in EXTRA) + __import__("orders").lying(s, pl) < most(pl): s.gain(c); return "in the backpack"
        return s.mail(c)
    def mail(s, c):
        """To the Postmaster. Full, the oldest thing there is gone for it, as in the live game. -> what to say"""
        l = s.slots[s.at].setdefault("post", []); lost = []
        while len(l) >= len(POST): h = l.pop(0); lost.append(called(h)); [d.pop(h, None) for d in (SEEDS, ROLLED, LIGHTS, EARNED, s.nodes)]; s.lying.pop(h, None)
        l.append(c); return "at the Postmaster" + (f", which was full: {', '.join(lost)} is lost" if lost else "")
    def tell(s, i, why):
        """This item is news (news()): a number of its own, and its row counts as just changed."""
        REVS.pop(handle(i, i), None); s.ring = [*s.ring, (s.ring[-1][0] + 1 if s.ring else 0, i, why)][-16:]
    def risen(s, i):
        """Something carried has a new level with something to choose on it: kind 4 with the mark 2 in the row's next byte (+9), and its row in the backpack keeps the number it had. In the recordings of the real servers it stands in the very change that brings the experience, at every one of 13 new levels of a subclass that have a node, and never at another gain (Ad Astra's captures, June and July 2026); Project Tiger names the mark "talent progress notice" (postgame-and-tracking.md)."""
        if RISEN: s.ring = [*s.ring, (s.ring[-1][0] + 1 if s.ring else 0, i, 4 | 2 << 8)][-16:]
    def spare(s):
        """The flags for which the messages have no room, and those that come while one plays: the way to the Lighthouse and the bounties handed in. 503 and 205 bring them at the next sign-in only (28 Dec 2026: a card
        filled without a loss, both 205 after it carried the three, and Mercury was not on the director until the account had them)."""
        import bap, beyond, career, jobs, story; l = bap.wanted(s); low = __import__("shelf").flags(); return list(dict.fromkeys((*career.flags(s), *career.now(s), *beyond.flags(s), *((*s.flags, *(story.flags(s) if s.novice() else story.books())) if s.beside() else ()), *(f for f in l[50:] if f not in low or f in jobs.shut(s)), *jobs.shut(s), *(f for f in low if f in l[50:]))))[:64]
    def quests(s): import jobs; return jobs.values(s)
    def planes(s):
        """{kind: places} of the flags this account and character have for good: what the collections show. Everything, for a character with the ready-made outfit."""
        if not ESTATE: return {1: (), 2: (), 3: ()}
        r = {1: set(), 2: set(), 3: set()}; mine = set(s.found) if s.novice() else None
        for _, k, place, by in collected():
            if mine is None or by & mine: r[k].add(place)
        import findings; r[3] |= findings.places(s); return r
    def take(s, c, save=True):
        if c not in s.vault: raise ValueError(f"{c} is not in the vault")
        if not ESTATE and (c in EXTRA or c in WEARS or c in s.gear.values() or c in [x[2] for x in bag()]): raise ValueError(f"there is one {called(c)} on this character already")      # two of a kind cannot be told apart then, and the one in the vault was lost
        s.room(s.fits(c)); c = s.fetch(c)
        if save: s.save()
        return c
    def room(s, pl):
        t = item_table(); n = sum(t.get(kind(c), {}).get("place") == pl for c in EXTRA) + __import__("orders").lying(s, pl)
        if n >= most(pl): raise ValueError(f"no room: {n} things of that kind already")
    def gain(s, c):
        if ESTATE and kind(c) in drips() and kind(c) not in s.found: s.found.append(kind(c))      # once found, the collection has it, whatever becomes of it
        GONE.discard(c); c in EXTRA or EXTRA.append(c); c in s.post() and s.post().remove(c)
    def give_item(s, c):
        s.own_ways(); pl = s.fits(c)
        if s.find(c) is not None: raise ValueError(f"{called(c) if ESTATE else c} is there already")
        s.room(pl); c in s.post() or s.handed(c); s.gain(c); s.save(); return c
    # ---- the builder: any good weapon or armour piece with the roll one wants, within what the game could give out (tools/catalogue.py; shim/src/pages.rs shows it)
    def novice(s):
        """A character that began at the beginning: what it has is what it found, earned and paid for (career.py). The others have the ready-made outfit, and money without end."""
        return bool(s.slots and s.slots[s.at].get("novice"))
    def beside(s): return any(x.get("novice") for x in s.slots)      # is there one of those among this account's characters? Then what the Director shows goes by the character (bap.wanted)
    def own_ways(s):
        """Somebody from the beginning does not order things on the page in the game."""
        if s.novice(): raise ValueError("this character finds its things by playing")
    def purse(s): return dict({"869": 0, "873": 0, "4548": 0}, **s.money) if s.novice() else None
    def cls(s): return ("titan", "hunter", "warlock")[s.look.cls]
    def build(s, c, seeds, states, wear, light=None):
        """The item with these eight seed bytes and node states, a new one with this Light, if somebody wants less than it would have. A roll the game could not have given, or two active nodes of one group (that crashes it), is refused; a second build of the same item changes the first."""
        s.own_ways(); it = book().get(c); states = "" if states == "-" else states      # "-": nothing to choose, the item has no perks
        if not it or not offered(it, s.cls()) or any("column" not in x for x in it["nodes"]): raise ValueError(f"{called(c)} cannot be built by this character")
        q, top, n = bytes.fromhex(seeds), it["slots"], it["nodes"]
        if len(q) != 8 or any(a > b for a, b in zip(q, list(top) + [0] * 8)): raise ValueError("no such roll")
        states = fold(it, states); first = bare(c, begins(c)); el = elements(it); own = sockets(c); keep = "".join(states[j:j+1] if pickable(x) or j in own or el[1] and j == el[0] and states[j:j+1] > "0" else first[j] for j, x in enumerate(n)); seen = set()
        if any(v not in "01" and (j, int(v, 36) <= el[1]) != (el[0], True) for j, v in enumerate(keep)) or len(keep) != len(n): raise ValueError("no such choice of perks")
        for x, v in zip(n, keep):
            if v != "0" and x["group"] != NOBODY:
                if x["group"] in seen: raise ValueError("only one perk of each column at a time")
                seen.add(x["group"])
        pl = s.fits(c); g = s.lone(c) if wear else {}; h = s.find(c)      # one of them is built anew, the worn one if there is one
        new = h is None and s.find(c, s.vault) is None and s.find(c, s.post()) is None and item_table().get(kind(c), {}).get("place") in LIT; light = rules.chosen(kind(c), s.light(), light) if new and light is not None else None      # what one has already keeps its Light. Asked before anything is moved
        if h is None:
            s.spot(pl); h = s.find(c, s.vault)
            if h is not None: s.lift(h, False)
            else: h = s.find(c, s.post()); h = c if h is None else h; new and s.handed(h)
            s.gain(h)
        c = h
        if light: LIGHTS[c] = light
        EARNED.pop(c, None)      # what the Enclave makes comes with all its experience (the user, 31 Dec 2026)
        if it["slot"] != "subclass": SEEDS[c] = q.hex(); ROLLED.pop(c, None)      # a subclass has no roll
        s.nodes[c] = keep
        if wear: s.gear[pl] = c; s.gear.update(g)
        s.save(); return f"{called(c)} is {'equipped' if wear else 'in your inventory'}{f' with {light} Light' if light else ''}"
    def dress_up(s, c, wear):
        """Something that is only for looks."""
        if c not in drips(): raise ValueError(f"{c} is nothing for looks")
        c in s.found or s.find(c) is not None or s.find(c, s.vault) is not None or s.own_ways()
        pl = s.fits(c); h = s.find(c)
        if h is None: s.spot(pl); h = s.find(c, s.vault); h is not None and s.lift(h); h = c if h is None else h; s.gain(h)
        c = h
        if wear: s.gear[pl] = c
        s.save(); return f"{called(c)} is {'equipped' if wear else 'in your inventory'}"
    def on(s, have):
        """What is worn in each place; where nothing was ever chosen, what the kit lays there."""
        r = {pl: c for pl, (c, _) in SWAP.items()}
        for c in have: r.setdefault(item_table().get(kind(c), {}).get("place"), c)
        return {**r, **s.gear}
    def state(s):
        """Everything mine() goes by, cheap enough to ask for all the time."""
        with s.lock: return repr((s.at, s.raw[:200], s.gear, s.nodes, SEEDS, LIGHTS, EARNED, LAID, s.vault, s.post(), s.marks(), own(), bag()))
    def mine(s):
        """What this character has, for the builder: item, seeds, node states, 1 for what is worn, which comes first, 1 for locked or 2 for in the vault, the three stats, its Light. The last line is no item: what Light a new one can have (page: Rule). Of several that look and roll the same the list knows one: a worn one goes by that one's number."""
        with s.lock:
            l = list(numbers()); on = set(s.on(l).values()); l = sorted(set(l), key=lambda c: (c not in on, c)); r = []; own = {}; mine = {}; lit_ = lambda c: item_table().get(kind(c), {}).get("place") in LIT; seen = set(); full = numbers()
            l = [c for c in l if not (kind(c) in seen or seen.add(kind(c)))]; which = {}      # the page knows sorts: of several of one sort it gets the worn one, else the first (find)
            for c in l:
                i = book().get(kind(c), {}); a = i.get("as", kind(c)) if c in on else kind(c); which[a] = c
                if offered(book().get(a, {}), s.cls()): r.append(f"{a}\t{seeds_of(c).hex() or '-'}\t{unfold(i, s.nodes.get(c) or starts(c)) or '-'}\t{int(c in on)}\n"); own[a] = ",".join(map(str, rolled(c, s.nodes.get(c) or ""))); mine[a] = light_of(c) if lit_(c) else "-"
            m = s.marks(); kit = set(s.fixed().values()); lock = lambda c: 1 if which.get(c, c) in kit else m.get(f"{full[which.get(c, c)]:x}", 0) & 1 if which.get(c, c) in full else 0
            r = [x[:-1] + f"\t{lock(int(x.split(chr(9))[0]))}\t{own.get(int(x.split(chr(9))[0])) or '-'}\t{mine.get(int(x.split(chr(9))[0]), '-')}\n" for x in r] + [f"{kind(c)}\t-\t-\t{int(c in on)}\t{lock(c)}\n" for c in l if kind(c) in drips()]
            # then the vault, with the rolls things were put there with (2: it lies there)
            for c in dict.fromkeys(s.vault):
                if kind(c) not in seen and (kind(c) in drips() or offered(book().get(kind(c), {}), s.cls())): seen.add(kind(c)); q = s.rolls.get(str(c), {}); r.append(f"{kind(c)}\t{q.get('seeds') or '-'}\t{unfold(book().get(kind(c), {}), q.get('nodes') or starts(c)) or '-'}\t0\t2\t-\t{q.get('light') or 400 if lit_(c) else '-'}\n")
            l0 = list(numbers()); can, z = s.splits(); r.append("tiers\t" + ",".join(map(str, z)) + "\t" + ";".join(",".join(map(str, x)) + ":" + ".".join(str(item_table()[kind(c)]["place"]) for c, w in can[x].items() if w[0]) for x in sorted(can)) + "\t" + ";".join(f"{pl}:" + ",".join(map(str, rolled(c, s.nodes.get(c) or "") or (0, 0, 0))) + ":" + " ".join(called(c).split()).replace(";", ",") for pl, c in s.on(l0).items() if pl in SHARE) + "\n")      # what the worn things come to, and all they could, each with the places whose piece gets another pair for it, and what each worn piece gives, one the list does not know too (page: Can)
            rest = ",".join(f"{kind(c)}:{light_of(c)}" for c in dict.fromkeys(s.post()) if lit_(c))      # what waits at the Postmaster keeps its Light too
            return "".join(r) + "\t".join(map(str, ("light", s.light(), rules.CAP, rules.FLOOR, rules.OLD, rules.YEAR2, ",".join(map(str, sorted(LIT))), rest or "-", ",".join(str(rules.points(n)) for n in range(1, rules.CAP + 1))))) + "\n"
    def dismantle(s, i, c=None):
        """Message 402. Gone from the character, but written down in dismantled.json beside the account: nothing here can be won back by playing."""
        l = numbers(); c = by_id(i) if c is None else c; import career
        if c is None: raise ValueError(f"no item {i:x}")
        i = i or l.get(c, 0)      # asked for by what it is (closet.txt): its lock was not looked at
        if s.marks().get(f"{i:x}", 0) & 1: raise ValueError("it is locked")
        if ESTATE and button(kind(c)) == "U": raise ValueError(f"{called(c)} is something to use, not to throw away: nothing here answers that yet")      # until 28 Dec 2026 it was gone
        was = light_of(c); s.part(c); career.scrap(s, c); LIGHTS.pop(c, None); EARNED.pop(c, None); s.save()
        if s.path:
            with open(os.path.join(os.path.dirname(s.path) or ".", "dismantled.json"), "a", encoding="utf-8") as f: f.write(json.dumps(dict(item=kind(c), **({"handle": c} if c > 65535 else {}), character=s.slots[s.at]["id"], nodes=s.nodes.get(c), light=was, when=time.strftime("%Y-%m-%d %H:%M:%S"))) + "\n")
        return c
    def infuse(s, i, k):
        """Message 804: the item i takes the Light of the donor k, which is gone then. The game's own rules: the donor unlocked, not worn, for the same place, and with more Light; one Mote of Light (Project Tiger, docs/state/infusion.md; its Glimmer, parts and marks are not counted here)."""
        import career
        with s.lock:
            a, b = by_id(i), by_id(k)
            if a is None or b is None or a == b: raise ValueError("no such two items")
            if s.fits(a) != s.fits(b) or s.fits(a) not in LIT: raise ValueError(f"{called(b)} does not go with {called(a)}")
            if light_of(b) <= light_of(a): raise ValueError(f"{called(b)} has {light_of(b)} Light, {called(a)} has {light_of(a)}")
            if career.of(s)["motes"] < 1: raise ValueError("no Mote of Light")
            was, more = light_of(a), light_of(b); s.dismantle(k, b); LIGHTS[a] = more; career.of(s)["motes"] -= 1; s.save(); return f"{called(a)} from {was} to {light_of(a)} Light, {called(b)} is gone"
    def meet(s):
        """A test player has the Light of the people it plays with, in every place: what they wear, on average (near.met). Nobody there to ask: as it was."""
        import near; n = near.met()
        if n: LIGHTS.update({c: n for c in own() if item_table().get(kind(c), {}).get("place") in LIT})
        return n
    def keep_state(s, raw):
        """Message 702, what the game itself saves about the character: the latest one, as it came. recall() gives it back."""
        s.said = raw      # not `live`: that is what a match has added to the bounties so far (jobs.py). Under one name every change of gear with a bounty in the bag ended the connection (28 Dec 2026)
        if s.slots and s.slots[s.at].get("state") != raw.hex(): s.slots[s.at]["state"] = raw.hex(); s.save(); return True
    def policy(s):
        """What our own game last said about its fireteam, 12 bytes as the plate card has them from +0x24 on: free places (for others, for who is in it already), who may join (0 anybody, 1 friends, 2 who is invited, 3 nobody), what forbids it now (bits), the fireteam's number, how many are in it.
        It stands in the same message 702 (0x808016CF +32, type 0x808018DB) and comes again whenever it changes. None: nothing said since the start (what lies in the account file is from another day)."""
        raw = getattr(s, "said", None)
        if not raw: return None
        import schema
        try: return bytes(schema.decode(0x808016CF, raw)[0][32:44])
        except (schema.Unknown, AssertionError, ValueError, OverflowError): return None
    def order(s, l):
        """One line of closet.txt -> an answer for closet.out. list | save NAME | wear NAME | drop NAME | rename NAME (tab) NAME | store ITEM | take ITEM | get ITEM | break ITEM | lock ITEM 1 or 0 | equip ITEM | tiers 5 4 3 | tiers back"""
        w, _, x = l.strip().partition(" "); say = ""
        with s.lock:
            try:
                if not s.slots: raise ValueError("no character yet")
                if w == "save": say = f"saved as {s.keep_loadout(x)}"
                elif w == "wear": s.wear_loadout(x); say = f"{x} is equipped"
                elif w == "drop": s.drop_loadout(x); say = f"{x} is deleted"
                elif w == "rename": a = x.split("\t"); say = f"{a[0]} is called {s.name_loadout(a[0], a[1])} now"
                elif w in ("store", "take", "get"): {"store": s.put_away, "take": s.take, "get": s.give_item}[w](s.meant(x, {"take": s.vault}.get(w))); say = f"{called(int(x))} is {'in the vault' if w == 'store' else 'in your inventory'}"
                elif w == "break": s.dismantle(0, s.meant(x)); say = f"{called(int(x))} is dismantled"
                elif w == "lock":      # ITEM 1 or 0, as the game's own message 406; a quest's bit stays
                    a = x.split(); h = s.meant(a[0]); i = numbers().get(h)
                    if i is None: raise ValueError(f"{called(int(a[0]))} is not on this character")
                    if a[1:] != ["1"] and i in s.fixed(): raise ValueError(f"{called(int(a[0]))} belongs to the basic outfit and stays locked")
                    s.mark(i, s.marks().get(f"{i:x}", 0) & ~1 | (a[1:] == ["1"])); say = f"{called(int(a[0]))} is {'locked' if a[1:] == ['1'] else 'unlocked'}"
                elif w == "begin": say = s.begin(int(x))
                elif w == "supply": say = __import__("supplies").order(s, x)      # supply card | card new | coins | stack ITEM
                elif w == "build": a = x.split(); n = next((int(t[6:]) for t in a[3:] if t.startswith("light=")), None); say = s.build(int(a[0]), a[1], a[2], "wear" in a[3:], n)      # light=N: from a page that lets one choose
                elif w == "tiers": say = s.unspread() if x == "back" else s.spread([int(y) for y in x.split()])      # INTELLECT DISCIPLINE STRENGTH
                elif w == "looks": a = x.split(); say = s.dress_up(int(a[0]), a[1:] == ["wear"])
                elif w == "equip":
                    h = s.meant(x)
                    if h not in s.has(): raise ValueError(f"{x} is not on this character")
                    g = s.lone(h); s.gear[s.fits(h)] = h; s.gear.update(g); s.save()
                elif w == "person":      # a test player becomes somebody else of the same class, between two matches (tools/roster.py another): next.json beside the account
                    d = os.path.dirname(s.path); q = json.load(open(os.path.join(d, "next.json"), encoding="utf-8")); g = {int(k): int(v) for k, v in q["gear"].items()}
                    if q["cls"] != s.look.cls: raise ValueError("another class: only with a new start")
                    face = Look(bytes.fromhex(q["character"])) if q.get("character") else None
                    if face and face.cls != s.look.cls: raise ValueError("a face of another class")
                    t = item_table(); bad = [c for k, c in g.items() if t.get(c, {}).get("place") != k]
                    if bad: raise ValueError(f"in the wrong place: {bad}")
                    with open(os.environ.get("D1_OWN") or os.path.join(d, "own.txt"), "w") as h: h.write(" ".join(str(c) for c in q["own"]))
                    if face: s.raw, s.look = q["character"], face      # race, gender and face as well (tools/faces.py)
                    s.gear = Gear(g); s.nodes = {int(k): v for k, v in q.get("nodes", {}).items()}; SEEDS.clear(); SEEDS.update({int(k): v for k, v in q.get("seeds", {}).items()}); ROLLED.clear(); LIGHTS.clear(); EARNED.clear(); f = os.path.join(d, "player.json")
                    with open(f + ".new", "w", encoding="utf-8") as h: json.dump(q["player"], h, indent=1)
                    patient.put(f + ".new", f); wears(s.gear); s.meet(); s.save(); say = q["player"]["name"]
                elif w == "you":      # name, clan, clan tag, from the page in the game; the emblem stays
                    a = ([y.strip() for y in x.split("\t")] + ["", ""])[:3]; d = player_file(True)
                    if not 0 < len(a[0]) <= 15: raise ValueError("a name has 1 to 15 letters")
                    d.update(name=a[0], clan=a[1][:26], tag=a[2][:4]); f = os.path.join(os.environ["D1_USER"], "player.json")
                    with open(f + ".new", "w", encoding="utf-8") as h: json.dump(d, h, indent=1)
                    patient.put(f + ".new", f)
                elif w != "list": raise ValueError(f"unknown order {w}")
                ok, why = True, say
            except (ValueError, KeyError, IndexError, OSError) as e: ok, why = False, str(e)
            return dict(ok=ok, why=why, changed=ok and w in ("wear", "store", "take", "get", "break", "lock", "equip", "build", "tiers", "looks", "you", "person", "begin", "supply"), character=s.slots[s.at]["id"] if s.slots else None, gear=s.gear, nodes=s.nodes, has=sorted(s.has()) if s.slots else [], vault=s.vault, loadouts=s.loadouts)
    def meant(s, x, there=None): h = s.find(int(x), there); return int(x) if h is None else h
    def choose(s, i, n):
        """Switch node n of the item with this id on. Returns the new states, or None."""
        c = by_id(i); it = book().get(kind(c))
        now = s.nodes.get(c) or starts(c); o = sockets(c)
        if o.get(n) and now[n:n+1] not in ("", "0"): n = next((j for j, v in o.items() if v is None), n)      # the ornament that is on chosen again: off
        r = switch(it["nodes"], now, n) if it else None
        import story
        if r and s.novice() and kind(c) in book() and book()[kind(c)].get("slot") == "subclass" and not story.reached(s, c, n): return None      # not learned yet
        if r and not within(c, now, n): return None      # not earned yet, or the first of its group, which is bought (node_bought)
        if r: s.nodes[c] = r; s.save()
        return r
    def splits(s):
        """Every set of tiers the worn pieces can come to, each with the fewest changes: as few new pairs as can be, then as few nodes: {(intellect, discipline, strength): {thing: (new pair?, seeds, states)}}; and the tiers now."""
        l = s.on(list(numbers())); l = [(c, s.nodes.get(c) or starts(c)) for c in (l.get(pl) for pl in SHARE) if c is not None]; key = repr([(c, on, seeds_of(c), ROLLED.get(c), light_of(c), earned(c)) for c, on in l]); was = s.__dict__.get("could")
        if was and was[0] == key: return was[1]
        # the three sums in one number, ten bits each; beside each what it costs (new pairs times 8, nodes) and, four bits a piece, which way: the smaller number is the better one
        sums, every, now = {0: 0}, [], 0
        for n, (c, on) in enumerate(l):
            w = {}
            for x in turns(c, on): z = tuple(rolled(c, x[2], x[1])) or (0, 0, 0); w.setdefault(z[0] | z[1] << 10 | z[2] << 20, x)
            every.append(list(w.values())); w = [(z, ((8 if x[0] else i > 0) << 32) + (i << 4 * n)) for i, (z, x) in enumerate(w.items())]; now += w[0][0]; new = {}
            for a, v in sums.items():
                for z, k in w:
                    k += v; z += a
                    if new.get(z, k) >= k: new[z] = k
            sums = new
        r = {}
        for z, k in sums.items():
            t = tiers((z & 1023, z >> 10 & 1023, z >> 20))
            if r.get(t, k) >= k: r[t] = k
        r = {t: {l[n][0]: w[k >> 4 * n & 15] for n, w in enumerate(every) if k >> 4 * n & 15} for t, k in r.items()}; s.could = key, (r, tiers((now & 1023, now >> 10 & 1023, now >> 20))); return s.could[1]
    def spread(s, want):
        """The worn pieces' points so that they come to exactly these three tiers: at each piece what one does by hand on its page, nothing else. Nothing is swapped, moved or made. How it was before is kept until something else happens to these pieces (unspread)."""
        can, now = s.splits(); want = tuple(want)
        if want not in can: raise ValueError("what you wear cannot do that any more")
        old = {}
        for c, (new, q, x) in can[want].items():
            old[c] = SEEDS.get(c), s.nodes.get(c)
            if new: SEEDS[c] = q.hex()
            s.nodes[c] = x
        s.undo = old, {c: (SEEDS.get(c), s.nodes.get(c)) for c in old}; s.save(); return f"T{sum(want)}: intellect {want[0]}, discipline {want[1]}, strength {want[2]}"
    def unspread(s):
        """The state before the last spread, exactly."""
        old, new = s.__dict__.pop("undo", None) or ({}, {}); have = s.has()
        if not old or any(c not in have or (SEEDS.get(c), s.nodes.get(c)) != v for c, v in new.items()): raise ValueError("these pieces have been changed since")
        for c, v in old.items():
            for d, x in zip((SEEDS, s.nodes), v): d.pop(c, None) if x is None else d.__setitem__(c, x)
        s.save(); return "as it was before"
    def node_bought(s, i, n):
        """Message 801: the first node of a group, or one that stands alone. Its price is the one the page shows (price). ValueError with the reason, and then nothing has changed."""
        import career
        with s.lock:
            c = by_id(i); it = book().get(kind(c), {}) if c is not None else {}
            if it.get("slot") == "subclass":      # costs nothing (three times in recordings); what is learned decides
                r = s.choose(i, n)
                if not r: raise ValueError("not learned yet")
                return f"{called(c)}: {r}"
            if c is None or earned(c) is None: raise ValueError("only the Passage's boons are bought, and what a thing has not earned yet")
            now = s.nodes.get(c) or starts(c); l = it["nodes"]; g = l[n]["group"] if 0 <= n < len(l) else None
            if g is None or not l[n]["steps"]: raise ValueError("no such node")
            if any(now[j:j+1] not in ("", "0") for j, x in enumerate(l) if j == n or g != NOBODY and x["group"] == g): raise ValueError("it is on, or another one of its group is")
            if earned(c) < takes(c, needs(l[n])): raise ValueError(f"it needs {takes(c, needs(l[n]))} experience, {called(c)} has {earned(c)}")
            step_ = step(l[n], "1", seeds_of(c)) if len(l[n]["steps"]) > 1 else 0; p = price(c, n, step_)
            career.pay(s, {a: k for a, k in p})
            s.nodes[c] = "".join("1" if j == n else now[j:j+1] or "0" for j in range(len(l))); s.save(); return f"{called(c)}, node {n} for {', '.join(f'{k} of {called(a)}' for a, k in p) or 'nothing'}"
    def feed_gun(s, n, guns): return s.feed(n, guns, ())
    def feed(s, n, guns=(), rest=(1, 2, 3, 4, 5, 11, 16)):
        """Experience for what one wears: armour, class item, Ghost and artifact, and of the three guns those in these places. -> [(thing, its level before, and now)] where it reached a new one."""
        r = []
        for pl in (*rest, *guns):
            c = s.gear.get(pl); e = earned(c) if c is not None else None
            if e is None or n <= 0: continue
            now = max(e, min(top_of(c), e + int(n))); EARNED[c] = now + EARNED.get(c, 0) // MARK * MARK; a, b = (sum(takes(c, k) <= v for k in sorted({needs(x) for x in book()[kind(c)]["nodes"] if x["steps"]})) for v in (e, now)); a != b and r.append((c, a, b))
        return r
    def gun_of(s, type_):
        """In which place the worn gun of this type is (stats.KINDS: a kill says no more), or ()."""
        return (8,) if type_ == "Heavy weapon" else next(((pl,) for pl in (6, 7, 8) if book().get(kind(s.gear.get(pl, -1)), {}).get("type") == type_), ())
    def worn(s):
        have = numbers()
        return {pl: (c, have[c]) for pl, c in s.gear.items() if c in have}
    def ids(s): return [x["id"] for x in s.slots]
    def emblem(s): return kind(s.gear.get(12)) or SWAP.get(12, (None,))[0]
    def figure(s, card):
        """The card of a character from the beginning: nothing in the places where it has nothing (the kit's things stood there), and its level and Light."""
        if not NOVICE[0]: return card
        import schema, story
        m, absent, _ = schema.decode(CARD, card); w = s.worn(); l, z = story.level(s), story.light(s)
        for k in range(20):
            if k not in w: m[0x218+64*k:0x258+64*k] = m[0x218+64*18:0x258+64*18]; m[0x222+64*k:0x224+64*k] = b"\xff\xff"      # no object: 0, as it stands in the kit's own empty places, is one (real servers: -1), and the button for the other gun reached for it: the hand stayed empty for good (Razer, 31 Dec 2026)
        for k, (stats, perks) in GUNS.items():      # an empty gun place has no perks and no numbers either, as on the real servers (Ad Astra, 28 May 2026, 07:01:06 and 07:04:03). The kit's stood there
            if k in w: continue
            less = sum(struct.unpack_from("<i", m, stats + 8 * i + 4)[0] for i in range(16) if m[stats + 8 * i] == 28); m[perks:perks+32] = b"\xff" * 32; m[stats:stats+128] = (b"\xff" + bytes(7)) * 16
            for i in range(16):      # the sum of the sights of all three
                at = 0x838 + 8 * i
                if m[at] == 28: n = struct.unpack_from("<i", m, at + 4)[0] - less; struct.pack_into("<i", m, at + 4, n); n > 0 or m.__setitem__(slice(at, at + 8), b"\xff" + bytes(7))
        struct.pack_into("<i3f", m, 0x30, l, l, max(l, z / 5 if z <= 200 else 20 + z / 10), z); return schema.encode(CARD, m, absent)
    def stands(s):
        """Level and Light as the plate shows them (+0x10, +0x14; 40 and 385 stood there for everybody). Only looked at, never reckoned with."""
        if not s.slots or not s.look: return 40, 385
        import story; return (story.level(s), story.light(s)) if s.novice() else (40, s.light())
    def shown(s, card):
        """The Light on one's own screen (character page and plate) is stat 0 of one's own look card (+0x838: rows of {stat, value}; seen in the game, 28 Dec 2026: the profile's own row, unpin, does not decide it).
        Somebody from the beginning, whose empty places count nothing; the card of the others says the Light of what they wear since light.py."""
        if not NOVICE[0]: return card
        import schema, story
        m, absent, _ = schema.decode(CARD, card); z = story.light(s)
        for k in range(16):
            if struct.unpack_from("<b", m, 0x838 + 8 * k)[0] == 0: struct.pack_into("<i", m, 0x83C + 8 * k, z)
        struct.pack_into("<f", m, 0x3C, z); return schema.encode(CARD, m, absent)
    def front(s, card):
        """The same for the screen where one chooses a character: it shows the Light of this card (+0x3C, +0x838 stat 0), and the kit's own, 385, stood there whatever was worn (the user's three Guardians of 400, 30 Dec 2026)."""
        card = s.figure(card)
        if not ESTATE: return card
        import schema
        m, absent, _ = schema.decode(CARD, card); l, z = s.stands()
        if not absent & {0x30, 0x34, 0x38, 0x3C}: struct.pack_into("<i3f", m, 0x30, l, l, max(l, z / 5 if z <= 200 else 20 + z / 10), z)
        for k in range(16):
            if 0x838 + 8 * k not in absent and struct.unpack_from("<b", m, 0x838 + 8 * k)[0] == 0: struct.pack_into("<i", m, 0x83C + 8 * k, z)
        if 0xA38 not in absent: struct.pack_into("<I", m, 0xA3C, 0)      # the Grimoire score, see fill_card
        return schema.encode(CARD, m, absent)
    @alone
    def cards(s):
        """A card for every character on the select screen, each in its own class and armour."""
        r = []; back = s.at; s.store()
        for n, x in enumerate(s.slots): s.at = n; s.load(); r.append((CHARACTER_TYPE, x["id"], s.look.card(x["id"], s.worn(), s.nodes, s.front)))
        s.at = back; s.load(); return r
    def profile(s):
        s.adopt(); b = REVS["next"]; import record; record.on() and record.look(s); p = record.put(s, __import__("uses").on_profile(s, s.profile_())); REVS["next"] != b and s.chosen and s.save(); return p
    def whereabouts(s):
        """The activity one is in, for the profile: a mission or a match that is being counted (track), else the place (uses.walk)."""
        return s.track if not ESTATE or s.track not in (None, 0xFFFF) else s.place
    def profile_(s):
        with open(os.path.join(KIT, "profile-titan.bin"), "rb") as f: p = s.look.into_profile(f.read())
        import career, jobs
        l = career.stacks(s) if ESTATE else [(k, c, n) for k, (c, n) in enumerate(((career.COIN, career.of(s)["coins"]), (889, career.of(s)["motes"]), (1604, 200), (872, career.of(s)["strange"])))]      # Passage Coins, Motes of Light, Weapon Parts (as many as one can carry, like the Glimmer), Strange Coins, and what else there is
        if os.path.basename(KIT) != "geared": return p
        TAKEN.clear(); TAKEN.update(k for k, _, n in l if n)
        q = s.lying; [q.pop(c) for c in list(q) if c not in s.post()]; [q.__setitem__(c, next(k for k in POST if k not in q.values())) for c in s.post()[:len(POST)] if c not in q]; more = [(k, c, THING + c, ()) for c, k in q.items() if c not in s.vault]      # who lies where stays
        if NOVICE[0]:
            import story; own_ = {*s.planes()[3]} | {place for f in (*story.gone(s), *story.crests(s)) for k, place in [story.places().get(f, (0, 0))] if k == 3}
            return __import__("engrams").on_ground(s, news(purse(__import__("record").shown(s, s.marked(s.recall(level_40(plain_profile(p, s.worn(), jobs.places(s) + more, career.held(s), (*story.unlocked(s), *career.weekly(s), *own_)), career.tracks(s))))), l), s.ring, s.whereabouts(), s.__dict__.get("latch")))
        return __import__("engrams").on_ground(s, news(purse(__import__("record").shown(s, s.marked(s.recall(level_40(open_slots(dress_profile(p, s.worn(), jobs.places(s) + more, career.held(s)), (*SLOTS, *DONE, *career.weekly(s), *s.planes()[3])), career.tracks(s))))), l), s.ring, s.whereabouts(), s.__dict__.get("latch")))
    def marks(s): return s.slots[s.at].setdefault("marks", {}) if s.slots else {}
    def fixed(s):
        """{item id: handle} of the gear that belongs to the basic outfit: part() lets none of it go. The game offered it for infusion and dismantling all the same, one held the button, and nothing happened (28 Dec 2026). Shown as locked it is not offered:
        "the dismantled gear must be unlocked" is the game's own rule, and the lock is there to be seen."""
        b = {x[2] for x in bag()}; return {i: c for _, i, x in items() if (c := handle(i, item_content(x))) not in EXTRA and c not in b and item_table().get(kind(c), {}).get("place") in LIT}
    def mark(s, i, f):
        """Message 406: an item locked (bit 0) or tracked (bit 1)."""
        with s.lock:
            m = s.marks(); m.pop(f"{i:x}", None)
            if f: m[f"{i:x}"] = f
            s.save()
    def marked(s, p):
        """The marks go into the item's row of the backpack, +0x18."""
        w = {int(i, 16): f for i, f in s.marks().items()}
        for i in s.fixed(): w[i] = w.get(i, 0) | 1
        if not w: return p
        import schema
        m, absent, _ = schema.decode(0x80801714, p)
        for k in range(340):
            f = w.get(struct.unpack_from("<Q", m, 0x40 + 32 * k)[0])
            if f: struct.pack_into("<I", m, 0x50 + 32 * k, f)
        return schema.encode(0x80801714, m, absent)
    def recall(s, p):
        """What the game itself saved about the character (message 702: notices and items already looked at) goes back into the profile: field 7 of the character data, +11328. Without it "Destination revealed" came at every sign-in
        (26 Dec 2026). Solution of Project Tiger, character_user_data.rs (GPL-2.0-or-later)."""
        raw = s.slots[s.at].get("state") if s.slots else None
        if not raw: return p
        import schema
        try:
            i, gone, _ = schema.decode(0x808016CF, bytes.fromhex(raw)); m, absent, _ = schema.decode(0x80801743, p)
            m[11328:11328 + 2592] = i; o = schema.encode(0x80801743, m, {a for a in absent if not 11328 <= a < 11328 + 2592} | {11328 + a for a in gone}); return o
        except (schema.Unknown, AssertionError, ValueError, OverflowError): return p
    def inspect(s):
        """Family 1, what the Inspect screen shows of somebody: a root naming the profile, the character (the look card laid out anew, plus two lists of what is worn), and every worn item itself.
        An item named but not sent ends the connection, so places whose item is not among ours are left empty. Layout: reference project, inspect_character_image. The character goes by the number the roster's card has (PLATE): under any other the screen shows level 0 and empty places."""
        import schema
        with open(os.path.join(KIT, "f0t1-d100000000000501.bin"), "rb") as f: card = f.read()
        c, _, _ = schema.decode(CARD, s.look.into_profile(s.figure(fill_card(dress_card(card, s.look.cls, s.worn(), s.nodes), s.nodes, s.stands()[1] if NOVICE[0] else 0)))); have = {i: b for _, i, b in items(s.with_card())}
        m = bytearray(schema.SIZE[INSPECTED][0]); m[:0x30] = c[:0x30]; m[0xB60:] = c[0x30:]; m[:8] = struct.pack("<Q", PLATE); sent = []
        for k in range(16):
            if not any(m[0x1368 + 8 * k:0x1370 + 8 * k]): m[0x1368 + 8 * k] = 0xFF
        for k in range(20):
            eq, slot = 0xD48 + 64 * k, 0x830 + 32 * k; i, n = struct.unpack_from("<QH", m, eq); struct.pack_into("<H", m, slot, 0xFFFF)
            if i in have and n != 0xFFFF and i not in sent: sent.append(i); struct.pack_into("<H", m, slot, n); struct.pack_into("<Q", m, slot + 8, i); struct.pack_into("<Q", m, 0xAB0 + 8 * k, i)
            else: struct.pack_into("<QH", m, eq, 0, 0xFFFF)
        struct.pack_into("<I", m, 0x828, len(sent)); top = bytearray(schema.SIZE[INSPECT_TOP][0]); struct.pack_into("<QQ", top, 0, s.key, PLATE)
        return [(0x536956F0, s.key, schema.encode(INSPECT_TOP, top, set())), (0x91B5E5A9, PLATE, schema.encode(INSPECTED, m, set()))] + [(ITEM_TYPE, i, have[i]) for i in sent]
    @alone
    def delivery(s, fam, baseline=True, own=True):
        """Family 4: the account, plus the profile once a character is chosen (giving it earlier skips the select screen). Family 3: the character list and cards."""
        v = 0 if baseline else s.version + 1
        if fam == 4:
            full = s.look and s.chosen; o = [(ACCOUNT_TYPE, s.key, account(s.key, s.ids(), PROFILE if full else 0, bytes.fromhex(s.settings), s.purse(), s.vault, s.spare(), s.quests() if full else (), s.planes()))]
            if full: o.append((PROFILE_TYPE, PROFILE, s.profile())); o += s.sent()
            s.given = {(t, i): b for t, i, b in o}; s.version = v; return family(4, s.key, o, v, baseline)
        if fam in (0, 2):   # 2: your name plate; 0: how you look to everyone, yourself included. Both: clan name (27 characters) and clan tag (5), linked to a card. The player's own name comes from the console account (shim/src/user.rs)
            b = clan_card(s.key, *clan_of())
            with open(os.path.join(KIT, f"f{fam}t1-d100000000000501.bin"), "rb") as f: card = renumber(f.read())
            if fam == 0 and s.look and os.path.basename(KIT) == "geared": card = s.figure(fill_card(dress_card(card, s.look.cls, s.worn(), s.nodes), s.nodes, s.stands()[1] if NOVICE[0] else 0)); card = __import__("uses").on_card(s, s.shown(card)) if own else card
            if fam == 2:      # the plate: +8 the emblem, +0x28 the fireteam. The roster draws one row a fireteam: with the same number (0) in everybody's card every row was oneself
                import schema
                m, absent, _ = schema.decode(0x80801810, card); import fireteam, near; ESTATE and struct.pack_into("<ii", m, 0x10, *s.stands()); struct.pack_into("<i", m, 0x28, fireteam.group())
                if s.emblem() is not None: struct.pack_into("<h", m, 8, s.emblem()); struct.pack_into("<h", m, 0x20, s.emblem())      # +8: the plate in orbit; +0x20: where Project Tiger (roster.rs) saw the roster read it. It was empty until 27 Dec 2026, and the Ghost's scoreboard showed nobody's emblem
                if near.TOGETHER:
                    a = near.where(); struct.pack_into("<hh", m, 8, a, a); m[0x24:0x28] = bytes((max(0, 6 - len(near.mates())),) * 2) + bytes(2); p = s.policy()      # what a friend's roster reads (exe+984860, and Project Tiger's mp.rs, GPL-2.0-or-later): +8 and +0xA the activity (-1: orbit), +0x24 the free places, +0x26 who may join (0 anybody), +0x27 what forbids it
                    if p: m[0x24:0x28] = p[:4]; m[0x2C:0x30] = p[8:]      # better: what the game itself says of its fireteam. Not the number at +0x28, that one is ours
                banner(s.emblem())
                card = schema.encode(0x80801810, m, absent)
            if fam == 2: s.plates = 0 if baseline else getattr(s, 'plates', 0) + 1; return family(2, s.key, [(0x3E3ACE74, s.key, b), (0x0444D2D9, PLATE, card)], s.plates, baseline)
            return family(0, s.key, [(0x1D7BB8F6, s.key, b), (0x67D97FC4, PLATE, s.look.into_profile(card))] if s.look else [])
        if fam == 1: return family(1, s.key, s.inspect()) if s.look and os.path.basename(KIT) == "geared" else None
        if fam == 3: return family(3, s.key, [(ROSTER_TYPE, s.key, roster(s.key, s.ids()))] + s.cards())
