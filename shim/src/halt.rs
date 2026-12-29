// SPDX-License-Identifier: GPL-2.0-or-later
//! When the game does not go on by itself. Two cases:
//! HALT: the game has met something it cannot live with (exe+968DB0). On a console it lays a dialog of the system over the picture and ends. The dialog comes over CoreDispatcher.RunAsync, which nothing else here uses (exe+C56CF0), and then
//! it waits for the answer without end (exe+9690D1), while the last picture goes on being shown: until 28 Dec 2026 it stood there until the person closed the window. Now its words go into the log and it ends with a number of its own (tools/ready.py CODES).
//! HANG: `cleanup`, the state between two places, has not finished after a minute, or the main loop has not come round for a minute. hang.txt in the user folder says so, and tools/main.py asks the person; gone again when it goes on.
use super::*; use std::sync::atomic::AtomicBool;
extern "system" { fn TerminateProcess(p: P, c: u32) -> i32; fn GetCurrentProcess() -> P; }
/// Number the program ends with after a HALT.
pub const CODE: u32 = 0xD1D1_0002;
pub unsafe fn halt() -> ! {
    let t = std::slice::from_raw_parts((GetModuleHandleW(std::ptr::null()) as usize + 0x286bb80) as *const u8, 0x400); let t = String::from_utf8_lossy(&t[..t.iter().position(|c| *c == 0).unwrap_or(t.len())]).replace(['\r', '\n'], " ");
    l!("HALT the game cannot go on: {t} | state {}", gamelog::latest()); logbook::flush(); TerminateProcess(GetCurrentProcess(), CODE); loop { std::thread::sleep(std::time::Duration::from_secs(1)) }
}
/// The game writes the same kind of folder for a mere note ("bug_now") and then goes on; only after a real crash it asks for the memory's picture as well. All logs until 28 Dec 2026: 86 with minidump.dmp, none of them went on; 4 notes, all without it, all went on.
pub fn fatal(name: &str) -> bool { name.contains("crash_folder_2") && name.ends_with("minidump.dmp") }
/// A copy without a picture has crashed and the game begins to write its report. It would stand there without end, a player in the match who does not move, and tools/crew.py saw nothing: the log still grew by what its head asked (28 Dec 2026). So it ends, and comes back.
pub unsafe fn crashed() -> ! { l!("HALT a copy without a picture has crashed | state {}", gamelog::latest()); logbook::flush(); TerminateProcess(GetCurrentProcess(), CODE); loop { std::thread::sleep(std::time::Duration::from_secs(1)) } }
static ROUND: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0); static SAID: AtomicBool = AtomicBool::new(false);
fn file() -> String { format!("{}\\hang.txt", env("D1_USER").unwrap_or(".".into())) }
/// The main loop came round (it asks the console for messages every time).
pub fn round() { ROUND.store(unsafe { GetTickCount64() }, Relaxed); }
fn hang(what: &str) { if !SAID.swap(true, Relaxed) { l!("HANG {what}"); let _ = std::fs::write(file(), what); } }
fn over(why: &str) { if SAID.swap(false, Relaxed) { l!("HANG over: {why}"); let _ = std::fs::remove_file(file()); } }
/// Bit of `cleanup` that waits for the person: the error stands on the screen until somebody presses A (exe+5F3EA0).
const PERSON: u64 = 1 << 32;
/// Every line of the game's log. `cleanup` counts its own time every 15 seconds: "After 60078ms, status: '2', tasks active: '0x..', pending: ..".
pub fn heard(t: &str) {
    if t.contains("Entering state '") { return over("another state") } let Some(x) = t.split("state:cleanup: After ").nth(1) else { return };
    let ms = x.split("ms").next().and_then(|x| x.parse::<u64>().ok()).unwrap_or(0); let on = x.split("tasks active: '0x").nth(1).and_then(|x| u64::from_str_radix(x.split('\'').next()?, 16).ok()).unwrap_or(0);
    if on == PERSON { over("it waits for the person") } else if ms >= 60_000 { hang(&format!("cleanup {on:#x}")) }
}
pub fn start() {
    let _ = std::fs::remove_file(file());
    std::thread::spawn(|| { let (mut last, mut still) = (0, 0u32); loop { std::thread::sleep(std::time::Duration::from_secs(5)); let r = ROUND.load(Relaxed);
        if r != last || r == 0 { last = r; if still >= 12 { over("the main loop goes round again"); } still = 0; } else { still += 1; if still == 12 { hang("main loop"); } } } });      // counted here and not by the clock: after a PC has slept the clock is far ahead and nothing hangs
}
#[cfg(test)] #[test] fn hears() {
    let l = |ms: u32, on: &str| heard(&format!("world_controller:state:cleanup: After {ms}ms, status: '2', tasks active: '{on}', pending: '0x000023e600000000', requested: '0x0004bfff9effcfbf'"));
    l(600780, "0x0000000100000000"); assert!(!SAID.load(Relaxed)); l(45000, "0x0000000600000000"); assert!(!SAID.load(Relaxed)); l(60078, "0x0000000600000000"); assert!(SAID.load(Relaxed)); heard("world_controller:state_manager: Entering state 'bootflow:start' for reason 'normal_flow'."); assert!(!SAID.load(Relaxed)); l(75078, "0x0000000000000000"); assert!(SAID.load(Relaxed)); over("the end of the test");
}
#[cfg(test)] mod tests { use super::*;
    #[test] fn a_note_is_no_crash() { let d = "T:\\utility\\temp\\crash_folder\\crash_folder_20261224_022812\\"; assert!(fatal(&format!("{d}minidump.dmp"))); for n in ["", "crash_info.txt", "bug_info.txt", "report_in_progress.txt"] { assert!(!fatal(&format!("{d}{n}"))); } assert!(!fatal("minidump.dmp")); }
}
