# SPDX-License-Identifier: GPL-2.0-or-later
"""After an error the game comes back by itself: the parts of that which can be tried without the game. errortest.py [folder with server and tools]
In the game: D1_BREAK=FILE lets server/bap.py do on purpose what goes wrong otherwise (`version`, `cut`, `match`, `mute SECONDS`)."""
import hashlib, os, shutil, struct, subprocess, sys, tempfile, threading, time; from pathlib import Path
R = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent).resolve(); T = Path(tempfile.mkdtemp()); (T / 'packages').mkdir(); (T / 'user').mkdir(); os.environ.update(D1_GAME=str(T), D1_USER=str(T / 'user'), D1_NOBOX='1'); sys.argv = sys.argv[:1]; sys.path[:0] = [str(R / 'server'), str(R / 'tools')]; bad = []
def ok(what, x): x or bad.append(what); print('ok  ' if x else 'BAD ', what)

# the content list: what the game loads by itself, before it has a list, must not stand in it; it gives back whatever does on the way to the title (exe+4D2220), and then cannot draw the title any more
OWN = [f'xboxone_{n}_{v}_0.pkg' for n in ('client_bootstrap', 'ui_startup', 'ui_bootflow') for v in ('unpatchable', 'unp3', 'unp4')]; REST = ['xboxone_client_bootstrap_patc_0172_4.pkg', 'xboxone_bootstrap_01a3_0.pkg', 'xboxone_ui_startup_0044_0.pkg']
for i, n in enumerate(OWN + REST): h = bytearray(0x140); struct.pack_into('<HxxQ', h, 4, 0x100 + i, i + 1); (T / 'packages' / n).write_bytes(h)
import d1server
old = hashlib.sha256(repr(sorted((e.name, e.stat().st_size, int(e.stat().st_mtime)) for e in os.scandir(T / 'packages'))).encode()).digest(); wrong = b'the list of an older version, with unp4 in it'; (T / 'user' / 'content-list.bin').write_bytes(old + hashlib.sha256(wrong).digest() + wrong)
b = d1server.manifest(); ok('none of the nine boot packages stands in the content list', not any(n.encode() in b for n in OWN)); ok('all others do', all(n.encode() in b for n in REST)); ok('a list kept by an older version is made anew', wrong not in b); ok('and then kept', d1server.manifest() == b and b in (T / 'user' / 'content-list.bin').read_bytes())

# the last resort: hang.txt of shim/src/halt.rs
import main
main.U = T / 'user'; f = main.U / 'hang.txt'; f.write_text('left over'); asked = []; main.Hang.ask = lambda s, k: asked.append(k); h = main.Hang(); ok('what an earlier game left lying is not believed', not f.exists() and not h.look() and not asked)
f.write_text('cleanup 0x600000000'); [h.look() for _ in range(5)]; time.sleep(.1); ok('asked once', len(asked) == 1 and h.what.startswith('cleanup')); ok('nothing is ended before the answer', not h.look()); h.yes = True; ok('ended after it', h.look()); h.yes = False; f.unlink(); ok('it went on by itself', not h.look()); time.sleep(.02); f.write_text('main loop'); h.look(); time.sleep(.1); ok('asked again the next time', len(asked) == 2)
(T / 'tools').mkdir(); (T / 'logs').mkdir(); (T / 'tools' / 'run.py').write_text("import os, sys, time; open(os.path.join(os.path.dirname(__file__), '..', 'pid'), 'w').write(str(os.getpid())); time.sleep(60)"); main.R, main.OUT = T, T; main.box = lambda: None; main.window = lambda: 1; main.progress = main.say = lambda *a: None; sys.modules['together'] = type(sys)('together'); sys.modules['together'].taken = lambda ip: False
def yes(s, k): s.yes = True
main.Hang.ask = yes; threading.Timer(1.5, lambda: (T / 'user' / 'hang.txt').write_text('main loop')).start(); t = time.time(); r = main.play('x', 31, None); ok('a game that stands still is ended when the person says so, and started again', r == main.AGAIN and 1.5 < time.time() - t < 10 and subprocess.run(['tasklist', '/FI', f'PID eq {(T / "pid").read_text()}'], capture_output=True, text=True).stdout.count('python') == 0)
import ready, report
ok('a game that gave up has words for the person', 0xD1D10002 in ready.CODES); (T / 'l').write_text("1000 [1] GAME x\n60000 [1] HALT the game cannot go on: failed to load | state cleanup\n"); ok('and counts as a crash', report.how_it_ended(0xD1D10002, T / 'l') == 'crash')
(T / 'l').write_text("1000 [1] d1shim attached, exe base 0x7ff\n1000 [1] WRONG BUILD: the two halves of d1shim.dll do not belong together\n"); ok('a file put together wrong has words too, and counts as not started', 0xD1D10003 in ready.CODES and report.how_it_ended(0xD1D10003, T / 'l') == 'start')
(T / 'l').write_text("1000 [1] d1shim attached, exe base 0x7ff\n900000 [1] NO PICTURE: the renderer could not go on\n"); ok('a graphics card that did not come back has words, and counts as a crash', 0xD1D10004 in ready.CODES and report.how_it_ended(0xD1D10004, T / 'l') == 'crash')
import main; x = 'exited by itself, code 0xd1d10004 | log: x'; ok('a lost graphics card: the game starts again by itself', main.back(x, 5000)); ok('but not twice in ten minutes', not main.back(x, 5300)); ok('and after that again', main.back(x, 5700)); ok('a crash does not', not main.back('exited by itself, code 0xc0000005 | log: x', 9000))
ok('the reason of an error stands in the report', report.STATE.match("GAME world_controller:state_manager: Entering state 'cleanup' for reason 'error.lost_bap_connection'."))
print('error test:', 'pass' if not bad else 'FAIL ' + '; '.join(bad)); shutil.rmtree(T, True); sys.exit(bool(bad))
