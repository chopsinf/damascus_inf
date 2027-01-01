"""Start the game for a limited time and print its log. Only ever stops the process it started."""
import subprocess, sys, os, time, json
from pathlib import Path
R = Path(__file__).resolve().parent.parent; RUN = os.environ.get("D1_RUN", "run"); T = float(sys.argv[1]) if len(sys.argv) > 1 else 20
if not (R/RUN/"BUILD_OK").exists(): sys.exit("last build failed: fix it and run tools/build.py first")
(R/"logs").mkdir(exist_ok=True); 
while True:                                                                          # a log of one's own: two copies started within a second wrote into the same one
    lg = R/"logs"/time.strftime("%Y%m%d-%H%M%S.log")
    try: open(str(lg)[:-4] + ".server.log", "x").close(); break
    except FileExistsError: time.sleep(0.25)
u = R/os.environ.get("D1_USERDIR", "user"); (R/"logs"/f".now{os.environ.get('D1_ME') or 1}").write_text(f"logs/{lg.name}")   # so the tools find this copy's log
for d in "DTUS": (u/d).mkdir(parents=True, exist_ok=True)
e = dict(os.environ, D1_LOG=str(lg), D1_GAME=str(R/"game"/"mount"), D1_USER=str(u))
if not e.get("D1_PLAYER") and (u/"player.json").exists(): e["D1_PLAYER"] = str(json.loads((u/"player.json").read_text(encoding="utf-8")).get("name", ""))   # the gamertag, up to 15 letters
sys.path.insert(0, str(R/"tools")); import together, report, ready; together.together()
sys.path.insert(1, str(R/"server")); import switches; switches.settle(e, str(u))      # what is on outside the Crucible: the game itself reads some of it, and its server the same
HERE = f"127.0.{os.environ.get('D1_NET', '0')}.{os.environ.get('D1_ME') or 1}"
if together.taken(HERE): sys.exit(f"Player {os.environ.get('D1_ME') or 1} is already running on this PC ({HERE}): close that game (and its window) first.")
SOMEBODY = report.wanted(e); e["D1_REPORT"] = "01"[SOMEBODY]; e["D1_BUILD"] = report.build_of(R/RUN)                 # the page "Report a problem" and F8 are there for people only
if SOMEBODY and not ready.before(R, R/RUN, HERE, int(e.get("D1_LIVE_PORT", 0)) if e.get("D1_LIVE") else 0): sys.exit("*** The game was not started.")
def server(): return subprocess.Popen([sys.executable, "-I", str(R/"server"/"d1server.py"), str(lg)[:-4]+".server.log"], env=e)
srv = server()                                                                       # our own local server, stopped with the game
def until(p, end):
    """Until the game has ended. A server that is gone comes back: the game then only shows its error, goes to the title, and one signs in again; without a server that sign-in would never work."""
    global srv; last = 0.0
    while True:
        try: return p.wait(max(0.01, min(0.3, end - time.time())))
        except subprocess.TimeoutExpired:
            if time.time() >= end: raise
        if srv.poll() is not None and time.time() - last > 10: print(f"the server had ended ({srv.returncode}), started again", flush=True); last = time.time(); srv = server()
time.sleep(0.4)
beside = report.Beside(R, u, R/RUN, lg) if SOMEBODY else None; code = 0
try: p = subprocess.Popen([str(R/RUN/"tiger_release_final.exe")], cwd=R/RUN, env=e, creationflags=0x4000 if e.get("D1_NO_RENDER") else 0)   # without a picture: below normal priority, the player's own game comes first
except OSError as x: srv.kill(); t = ready.not_started(x); ready.tell(t) if SOMEBODY else 0; sys.exit('*** ' + t)
try: code = until(p, time.time() + T) & 0xffffffff; c = f"exited by itself, code {code:#x}"
except subprocess.TimeoutExpired: p.kill(); p.wait(); c = f"still running after {T:g}s, stopped by run.py"
srv.kill(); srv.wait()
BACK = code == 0xD1D10004 and e.get("D1_BACK") == "1"      # the graphics card was lost, and only a new start gets it back: tools/main.py does that at once, so no window stands in its way
if BACK and beside: beside.over = True
if SOMEBODY and not BACK: report.after(R, u, R/RUN, lg, code, beside)
print(c, "| log:", lg.name); t = lg.read_text(errors="replace").splitlines() if lg.exists() else ["(no log)"]
print("\n".join(t[:90])); print(f"... {len(t)} lines") if len(t) > 90 else None; print("\n".join(t[-50:])) if len(t) > 140 else None
