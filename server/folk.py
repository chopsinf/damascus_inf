# SPDX-License-Identifier: GPL-2.0-or-later
"""Who is in the social places besides the Tower, and what moves in them (D1_SOCIAL=1; without it nothing here is asked): the Reef's and the Iron Temple's people, Xur in the Reef too, patrols that walk, ships that fly by.
data/social.tsv (tools/socialdata.py) has them in the form of tower.tsv. How a patrol, a flyby and the servitor are told is Project Tiger's (social_ambient.rs, tower_retail.rs; GPL-2.0-or-later), and so are the Reef's times, marked there as not known from retail: 20 s to the next place and 9 s there, a ship every 2 to 10 s and each at most once a minute.
The Tower's four pairs of walkers go by what the real servers did (four recorded visits, Tiger's PATROL_STEPS)."""
import os, random, struct, time
import match
FILE = os.path.join(match.HERE, "data", "social.tsv"); STEPS = (37, 5, 19, 5, 20, 5); REST = 60
TEMPLE = [(0x2D745A7A, 22, k) for k in (58, 59)]      # d_tomb_door_l and _r, the two wings of the Iron Temple's great door. Nobody said a word to them until 30 Dec 2026, and it stayed shut in front of the hall and the vendor behind it (the user)
def doors(have):
    """{record: value} of the doors that stand open here, whoever else is there. A door's record (0x80803217): three parts, each {where 0..1, number, at once}; open from the beginning, not swinging for everybody who lands. The layout and that these two take it so: Project Infinity, temple_doors.inl (with permission).
    d_iron_tower_gate (60), the gate to Felwinter Peak, stays shut: on the real servers only an Isenfyre Token in the fire opened it (a report of September 2016)."""
    return {k: (0x80803217, struct.pack("<fhBx", 1.0, 1, 1) * 3) for k in TEMPLE if k in have}
def on(): return os.environ.get("D1_SOCIAL") == "1"
def lines(file):
    try:
        with open(file, encoding="utf-8") as f: return [l.rstrip("\n").split("\t") for l in f if l[:1] not in "#\n"]
    except OSError: return []
def walker(bodies, group, aim, task, selector, flags=()):
    """A squad on its way to one place of its objective (+0). Its life's number stays, or the people would be made anew."""
    v = bytearray(match.SOMEBODY); struct.pack_into("<IBxh", v, 0, group, 3, aim); struct.pack_into("<ih", v, 0x2C, 1, bodies); struct.pack_into("<ii", v, 0x68, selector, task)
    if flags: struct.pack_into(f"<I{len(flags)}I", v, 0x10, len(flags), *flags)
    return 0x8080071E, bytes(v)
def places(n):
    """An objective whose n places are all open, as the real servers sent the Tower's."""
    v = bytearray(28); v[:n] = b"\2" * n; v[24] = 2; return 0x808004FA, bytes(v)
def does(what, argument, count): return 0x80800556, struct.pack("<IIII8I", what, argument, count, 0, *[match.NOTHING] * 8)
class Life:
    """What moves in one place. step() is asked with every tick and says what is new: [(record, value)]."""
    def __init__(s, have, stamp, now=None, r=random):
        """have: the records of the place; stamp: its clock."""
        s.r, s.stamp, now = r, stamp, time.time() if now is None else now; s.walks, s.flies, s.first, s.next_ = [], {}, [], now; n = lambda x: int(x, 0); one = []
        for l in lines(os.path.join(match.HERE, "data", "tower.tsv")) + lines(FILE):
            g = n(l[1])
            if l[0] == "walker" and (g, 1, n(l[2])) in have and (g, 3, n(l[4])) in have: s.walks.append(dict(key=(g, 1, n(l[2])), bodies=n(l[3]), aim=n(l[4]), flags=(n(l[5]),), at=[(k, k + 1) for k in range(3)], steps=STEPS, i=0, due=now)); s.first.append(((g, 3, n(l[4])), places(3)))
            elif l[0] == "patrol" and (g, 1, n(l[2])) in have:
                at = [tuple(map(int, x.split(":"))) for x in l[4].split(",")]; s.walks.append(dict(key=(g, 1, n(l[2])), bodies=0, aim=n(l[3]), flags=(), at=at, steps=(n(l[5]) + n(l[6]),), i=r.randrange(len(at)), due=now)); s.first.append(((g, 3, n(l[3])), places(16)))
            elif l[0] == "flyby" and (g, 6, n(l[2])) in have: s.flies[g, 6, n(l[2])] = [0, 0.0]
            elif l[0] == "one" and (g, 4, n(l[2])) in have: one.append((g, 4, n(l[2])))
        if one: s.first.append((r.choice(one), match.thing(1, True)))
        s.door = now + float(os.environ["D1_XURDOOR"]) if os.environ.get("D1_XURDOOR") and (0xE525F723, 4, 0) in have else None      # tests only: after so many seconds the thing called xur_door_controller is there; what it does nobody has written down
    def step(s, now=None):
        now = time.time() if now is None else now; o, s.first = s.first, []
        if s.door and now >= s.door: s.door = None; o.append(((0xE525F723, 4, 0), match.thing(1, True)))
        for w in s.walks:
            if now >= w["due"]: t, z = w["at"][w["i"] % len(w["at"])]; o.append((w["key"], walker(w["bodies"], w["key"][0], w["aim"], t, z, w["flags"]))); w["due"] = now + w["steps"][w["i"] % len(w["steps"])]; w["i"] += 1
        for k, f in s.flies.items():
            if f[1] and now >= f[1] + REST: f[1] = 0.0; o.append((k, match.scene(f[0], False, s.stamp())))      # long over; stopped in the air it made Tiger's game end
        if s.flies and now >= s.next_:
            s.next_ = now + s.r.uniform(2, 10); free = [k for k, f in s.flies.items() if not f[1]]
            if free: k = s.r.choice(free); f = s.flies[k]; f[0] += 1; f[1] = now; o.append((k, match.scene(f[0], True, s.stamp())))
        return o
