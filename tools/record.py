# SPDX-License-Identifier: GPL-2.0-or-later
"""Writes down how a person walks and fights, for the bots to learn from (tools/ground.py). Reads numbers from the running game, changes nothing in it.
record.py [COPY=1] [SECS=7200] [HZ=15] [MAP=NAME] [INPUT=pad|mnk] -> logs/you/MAP-DATE.rec:  time who x y z yaw pitch hp floor sees shots   (who 0: the person; others only x y z)"""
import sys, os, time, math; R = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, os.path.join(R, 'tools')); import squad
KEEP = 40 << 20      # bytes of recordings in all; what was learned from an older one stays in user/bots/MAP.walks
def mine(n, end=None):
    """OWN=1 (tools/main.py, only if there is a file user/record-my-walks.txt): the player's own walks in Crucible matches, nobody else's, ten times a second, about 2 MB an hour, in logs/you on this PC and nowhere else.
    A match is written beside its place and put there when it is over: the bots' ground would else be worked out anew all through the match."""
    D = os.path.join(R, 'logs', 'you'); os.makedirs(D, exist_ok=True)
    try: import msvcrt; lock = open(os.path.join(D, 'recording'), 'w'); msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)      # one at a time: the game may be started again while the last one is still looking for it
    except ImportError: pass
    except OSError: return
    w = Maps([n]); k = out = None; quiet = time.time() + 600; name = None; look = last = rows = fired = 0; shots = None
    for f in os.listdir(D):
        if f.endswith('.part'): os.replace(os.path.join(D, f), os.path.join(D, f[:-5]))      # the PC went off in the middle
    def shut():
        nonlocal out, rows
        if not out: return
        f = out.name; out.close(); out = None; os.replace(f, f[:-5]) if rows > 300 else os.remove(f); rows = 0
        l = sorted((os.path.getmtime(p), os.path.getsize(p), p) for x in os.listdir(D) if x.endswith('.rec') for p in [os.path.join(D, x)])
        while len(l) > 1 and sum(x[1] for x in l) > KEEP: os.remove(l.pop(0)[2])
    while end is None or time.time() < end:
        t = time.time()
        try:
            if t - look > 3:
                look = t
                if w.look() or out and t - last > 45: shut()
            k = k or squad.Link(n); quiet = t + 60; age, all_ = k.eyes(); me = next((x for x in all_.values() if x[1]), None)
            if age > 400 or not me or not (w.name or '').startswith('pvp_'): time.sleep(1); continue      # in orbit, in the Tower, on a mission: one look a second
            p, hp = me[3], me[4]; q = k.rays([(squad.up(p, .4), squad.up(p, -.4))]); m = k.say('me').split(); yaw, pitch = (float(m[3]), float(m[5])) if len(m) > 5 else (9, 9); last = t
            if k.ammo: s = [x[0] for x in k.ammo]; fired += sum(max(0, b - c) for b, c in zip(shots, s)) if shots else 0; shots = s
            if not out: out = open(os.path.join(D, f"{w.name}-{time.strftime('%m%d-%H%M%S')}.rec.part"), 'w', encoding='utf-8')
            out.write(f"{t:.2f} 0 {p[0]:.2f} {p[1]:.2f} {p[2]:.2f} {yaw:.3f} {pitch:.3f} {hp:.2f} {int(q[0]) if len(q) == 1 else '-'} - {fired}\n"); rows += 1
        except (OSError, ValueError, IndexError): k = None; time.sleep(5)
        if t > quiet: break      # the game is gone
        time.sleep(max(.02, .1 - (time.time() - t)))
    shut()
def main():
    a = dict(x.split('=', 1) for x in sys.argv[1:] if '=' in x); n = int(a.get('COPY', 1))
    if a.get('OWN') == '1': return mine(n, time.time() + float(a['SECS']) if 'SECS' in a else None)
    end = time.time() + float(a.get('SECS', 7200)); beat = 1 / float(a.get('HZ', 15)); w = Maps([n], a.get('MAP')); out = name = k = None; look = rows = 0; shots = None; fired = 0
    while time.time() < end:
        t = time.time()
        try:
            if k is None: k = squad.Link(n); print(time.strftime('%H:%M:%S'), 'connected to copy', n, flush=True)
            if t - look > 3:
                look = t; w.look()
                if w.name and w.name != name:
                    name = w.name; out and out.close(); f = os.path.join(R, 'logs', 'you', f"{name}-{time.strftime('%m%d-%H%M%S')}.rec"); os.makedirs(os.path.dirname(f), exist_ok=True); out = open(f, 'w', buffering=1); out.write(f"# input {a.get('INPUT', 'unknown')}\n"); rows = 0; print(time.strftime('%H:%M:%S'), 'recording', os.path.relpath(f, R), flush=True)
            age, all_ = k.eyes(); mine = next(((i, x) for i, x in all_.items() if x[1]), None)
            if age > 400 or not mine or not out: time.sleep(.2); continue
            i, (team, _, _, p, hp) = mine; q = k.rays([(squad.up(p, .4), squad.up(p, -.4))]); m = k.say('me').split()
            yaw, pitch = (float(m[3]), float(m[5])) if len(m) > 5 else (9, 9)
            if k.ammo:
                s = [x[0] for x in k.ammo]
                if shots: fired += sum(max(0, b - c) for b, c in zip(shots, s))
                shots = s
            out.write(f"{t:.2f} 0 {p[0]:.2f} {p[1]:.2f} {p[2]:.2f} {yaw:.3f} {pitch:.3f} {hp:.2f} {int(q[0]) if len(q) == 1 else '-'} - {fired}\n"); rows += 1
            for j, x in all_.items():
                if j != i: out.write(f"{t:.2f} {j + 1} {x[3][0]:.2f} {x[3][1]:.2f} {x[3][2]:.2f} 9 9 {x[4]:.2f} - {'friend' if x[0] == team else int(x[2])} -\n")
            if rows % 900 == 1: print(time.strftime('%H:%M:%S'), rows, 'moments written', flush=True)
        except (OSError, ValueError, IndexError): k = None; time.sleep(3)
        time.sleep(max(.005, beat - (time.time() - t)))
class Maps(squad.World):
    """Only which map it is."""
    def load(s, name): s.name = name
    def __init__(s, copies, name=None): s.copies, s.fixed, s.at, s.name, s.held = copies, name, {}, name, {}
if __name__ == '__main__': main()
