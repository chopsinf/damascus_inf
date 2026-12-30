# SPDX-License-Identifier: GPL-2.0-or-later
"""Films that only a state of their own of an area holds (area = 8 times the map part's number + state): everybody goes there, the film starts once they stand in it, and afterwards they come back on foot.
The rules, limits and the three tables: Project Tiger, d1-activity-host script_host/instance.rs (film_slice ..) and mod.rs (GPL-2.0-or-later); rewritten."""
ARRIVE, PLAY, AGAIN, NO_START, BACK = 20.0, 300.0, 10.0, 30.0, 5.0      # seconds: to get there, a whole film, until its start is told again, without any start, until the way back when no phase follows
SLOW = {"act_cosmo_m0_highway": 40.0, "cine_reveal": 40.0}      # to get there
SETTLE = {("act_cosmo_m0_highway", 1): 8.0, ("cine_reveal", 0): 1.0}      # stands there this long first. The first film of all: on a PS4 the Ghost was missing from it after 7 s and there after 17; a PC loads faster
RETURNS = {("act_venus_m01_engineering", 0x7B7AE5F8, 0): 24}      # back to another area than the film's own
DOORS = {("act_moon_m5_strength", 0x916E81AE, 10): [(0x43F9E8C3, 1), (0x43F9E8C3, 0), (0x43F9E8C3, 2)]}      # doors no script opens, open when the film ends
class Films:
    def __init__(s, run): s.run, s.f = run, None
    def area(s, key): l = s.run.facts.films.get((key[0], key[2]), ()); return min(l) if l and all(a & 7 for a in l) else None
    def there(s, area): w = s.run.where; return bool(w) and all(a == area for a in w.values())
    def start(s, key, first):
        """A script starts this film. -> True: it waits here for everybody to be in its area."""
        area = s.area(key); now = s.run.h.now
        if area is None: return False
        was = s.f
        if was and was["key"] == key and was["ended"] is None: return was["here"] is None
        s.f = f = dict(key=key, area=area, asked=now, here=None, began=None, told=None, ended=None, back=None, first=first); s.run.log(f"film {key[0]:08x}:{key[2]}: only area {area} has it" + ("" if s.there(area) else ": everybody goes there"))
        if was and was["skipped"] and (s.run.world, key[2]) == ("act_cosmo_m0_highway", 2): f["skipped"] = True; s.over("the film before it was skipped"); return True      # one started right after a skip leaves the picture black
        f["skipped"] = False
        if s.there(area) and was: f["here"] = f["told"] = now; return False
        if not s.there(area): s.go(area)
        return True
    def go(s, area): s.run.wants["region"] = area; s.run.wants["region_spawn"] = s.run.spawns.get(area)
    def heard(s, what):
        """what: started | skipped | over, of the film that plays."""
        f, now = s.f, s.run.h.now
        if not f or f["ended"] is not None: return
        if what == "started": f["began"] = f["began"] or now
        elif what == "skipped": f["skipped"] = True; f["ended"] = now
        elif f["here"] is not None: f["ended"] = now
    def over(s, why): f = s.f; f["ended"] = s.run.h.now; s.run.log(f"film {f['key'][0]:08x}:{f['key'][2]}: {why}, it is over for the script"); s.run.h.seen_film((f["key"][0], f["key"][2])); s.run.h.answer()
    def phase(s):
        """The next phase began: now is the time to go back."""
        if s.f and s.f["ended"] is not None and s.f["back"] is None: s.home()
    def home(s):
        f, r = s.f, s.run; g, _, n = f["key"]; f["back"] = r.h.now
        if r.wants.get("complete") or r.wants.get("ended") or r.only_films: s.f = None; return      # after the last film everybody stays where the results come; a place that is only films plays them one after the other
        s.go(RETURNS.get((r.world, g, n), f["area"] & ~7))
        for d in DOORS.get((r.world, g, n), ()):
            q = r.facts.at.get(d)
            if q and not r.h.objs.get(d): r.set(r.sink.one("object", q.key, {"present": False, "incarnation": 0, "device": (1.0, 1)}, True))
    def tick(s):
        f, r = s.f, s.run
        if not f: return
        now = r.h.now
        if f["ended"] is not None:
            if f["back"] is None and now - f["ended"] >= BACK: s.home()
            elif f["back"] is not None and (s.there(RETURNS.get((r.world, f["key"][0], f["key"][2]), f["area"] & ~7)) or now - f["back"] > NO_START): s.f = None
        elif f["here"] is None:
            f["stood"] = (f.get("stood") or now) if s.there(f["area"]) else None; settle = SETTLE.get((r.world, f["key"][2]), .5)
            if f["stood"] is not None and now - f["stood"] >= settle: f["here"] = f["told"] = now; r.log(f"film {f['key'][0]:08x}:{f['key'][2]}: everybody is there, it begins"); r.set(r.sink.one("film", f["key"], dict(playing=now), f["first"]))
            elif f["stood"] is None and now - f["asked"] > SLOW.get(r.world, ARRIVE): s.over(f"nobody came to area {f['area']}")
        elif f["began"] is None and now - f["here"] > NO_START + PLAY: s.over("no word of it")      # our game does not always say that a film began: only a whole film's time ends it
        elif f["began"] is not None and now - f["began"] > PLAY: s.over("it never ended")
