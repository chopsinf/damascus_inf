# SPDX-License-Identifier: GPL-2.0-or-later
"""near.pals and account_of: the star's people as the game's own friends list gets them (shim/src/native.rs). No game, no line."""
import os, sys, tempfile
d = tempfile.mkdtemp(); u = os.path.join(d, "user"); os.makedirs(u); os.environ.update(D1_ME="7", D1_USER=u, D1_NATIVE_FRIENDS="1"); open(os.path.join(u, "console_id.bin"), "wb").write(bytes(range(1, 17)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server")); import near
P = os.path.join(u, "party.txt"); asked = []
near.ask = lambda n, path, wait=1.0, no=None: (asked.append((n, path)), {8: b"90000deadbeef", 9: None, 10: b"<html>"}.get(n))[1]
def say(*l): open(P, "w", encoding="utf-8").write("\n".join(("state\tjoined", "me\t7", "person\t8", *l)) + "\n")
def rows(): return [x.split("\t") for x in near.pals().split("\n") if x]
bad = []; ok = lambda what, x: bad.append(what) if not x else None
say("person\t7\tMe\torbit\t-\t-\tyou", "person\t8\tAnna\torbit\t8\t20\tfriend", "person\t9\tOld One\tmatch Clash\t-\t-\tfriend", "person\t10\tOdd\torbit\t-\t-\tfriend", "person\t11\tGone\toffline\t-\t-\tfriend"); r = rows()
ok("oneself is not in it", len(r) == 4 and all(x[2] != "Me" for x in r)); ok("states", [x[1] for x in r] == ["2", "2", "2", "0"]); ok("the real number", int(r[0][0]) == 0x90000deadbeef); ok("made numbers", [int(x[0]) for x in r[1:]] == [near.MADE + n for n in (9, 10, 11)])
ok("nobody away is asked", 11 not in [n for n, _ in asked]); asked.clear(); rows(); ok("a known one is not asked again", 8 not in [n for n, _ in asked])
acc = lambda n: near.ACCOUNT + (n - 1 << 32)
for x, n in zip(r, (8, 9, 10, 11)): ok(f"account of {n}", near.account_of(int(x[0])) == acc(n))
ok("my own", near.account_of(near.xuid()) == near.MINE); near.others = lambda path: iter(()); ok("a stranger is nobody", near.account_of(0x9000012345678) is None); ok("not a number of ours", near.account_of(near.MADE) is None and near.account_of(near.MADE + 300) is None)
ok("not for another PC", near.answer("friends", "", print, ip="127.1.9.9") is None); ok("our number for them", near.answer("xuid", "", print, ip="127.1.9.9") == f"{near.xuid():x}".encode())
import json, objects, schema
j = os.path.join(d, "a.json"); q = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "start", "account.json"), encoding="utf-8")); json.dump(q, open(j, "w")); p = objects.Player(near.MINE, j)
def card(p): b = p.delivery(2); return b
raw = next(bytes.fromhex(x["state"]) for x in q["slots"] if x.get("state")); ok("nothing said yet", p.policy() is None); one = card(p); p.keep_state(raw); say702 = p.policy(); ok("what the game says", len(say702) == 12 and say702[2] == 1 and say702[8] == 1); ok("it is in the card", card(p) != one)
# an older version: its plate card and family 6 as we make them, and somebody of today's version untouched
near.copies = lambda: (7, 8, 9); old = lambda b: near.swap(b, near.OFF, 8); plate = old(card(p)); now = {"doing": "match 40cb1b93", "emblem": 77}
near.ask = lambda n, path, wait=1.0, no=None: json.dumps(now).encode() if path == "now" else plate if path == "look?2" else None
def inside(b, want, sch):
    at = 25
    while at < len(b):
        t, i, k = near.struct.unpack_from(">IQI", b, at)
        if t == want: return schema.decode(sch, b[at + 16:at + 16 + k])[0]
        at += 16 + k
near.HEARD.clear(); m = inside(near.delivery(2, acc(9)), 0x0444D2D9, 0x80801810); at = near.struct.unpack_from("<hh", m, 8); ok("the older one's activity", at[0] == at[1] >= 0); ok("and closed", m[0x24:0x28] == bytes((0, 0, 3, 0))); d6 = near.delivery(6, acc(9)); ok("a panel for them", near.whole(d6, 6, acc(9))); m = inside(d6, 0xCD35804D, 0x8080188A); ok("their name in it", m[18:34] == "Old One".encode("utf-16-le") + bytes(2)); ok("one person", near.struct.unpack_from("<Q", m, 56)[0] == 0)
now["doing"] = "orbit"; near.HEARD.clear(); m = inside(near.delivery(2, acc(9)), 0x0444D2D9, 0x80801810); ok("in orbit", near.struct.unpack_from("<hh", m, 8) == (-1, -1)); now["doing"] = "match zz"; near.HEARD.clear(); ok("nonsense is orbit", near.where("match zz") == -1)
plate8 = near.swap(card(p), near.OFF, 7); near.ask = lambda n, path, wait=1.0, no=None: plate8 if path == "look?2" else None; ok("today's version as it came", near.delivery(2, acc(8)) == plate8 and near.delivery(6, acc(8)) is None)
near.ask = lambda n, path, wait=1.0, no=None: json.dumps(now).encode(); near.HEARD.clear(); import fireteam; m = inside(fireteam.panel(near.MINE, 5, [(7, "Me", 9), (8, "Anna", near.emblem_of(8))]), 0xCD35804D, 0x8080188A); ok("two with their emblems", near.struct.unpack_from("<QH", m, 8) == (acc(7), 9) and near.struct.unpack_from("<QH", m, 56) == (acc(8), 77)); now["emblem"] = "x"; near.HEARD.clear(); ok("no emblem from nonsense", near.emblem_of(8) == 0)
os.remove(P); ok("no star, nobody", near.pals() == "")
print("FAILED: " + "; ".join(bad) if bad else "all right"); sys.exit(bool(bad))
