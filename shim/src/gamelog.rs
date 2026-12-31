// SPDX-License-Identifier: GPL-2.0-or-later
//! Destiny's own diagnostic messages. The game formats a line only when its category is enabled, then hands it to a sink;
//! both functions are replaced (build 56578 only, bytes checked first).
use super::*;
const ENABLED: (usize,) = (0x22deb0,); const SINK: (usize,) = (0x22dc50,);
pub unsafe fn detour(rva: usize, to: usize) -> bool {
    let a = GetModuleHandleW(std::ptr::null()) as usize + rva; let mut old = 0; if VirtualProtect(a as P, 14, 0x40, &mut old) == 0 { return false }
    *(a as *mut [u8; 6]) = [0xff, 0x25, 0, 0, 0, 0]; ((a + 6) as *mut usize).write_unaligned(to); VirtualProtect(a as P, 14, old, &mut old); true
}
/// The flare of a light is drawn on a condition of the graphics card's (SetPredication), and there the driver loses half the picture. The game has a way without it, for lights nobody asked about: always that one. How bright a flare is
/// follows from the same answer on the processor, so a hidden light stays dark. The red star of a sniper's scope is one of them (seen 26 Dec 2026). D1_ASKS=0: no flares, as before.
unsafe fn flares() {
    if env("D1_ASKS").and_then(|x| x.parse::<u32>().ok()).unwrap_or(1) == 0 { return } let b = GetModuleHandleW(std::ptr::null()) as usize; let at = [b + 0x86ea07, b + 0x86eb49];
    if at.iter().any(|a| *(*a as *const [u8; 2]) != [0x74, 0x41]) { return l!("FLARES: not the game expected, {:x?}", at.map(|a| *(a as *const [u8; 2]))) }
    for a in at { let mut old = 0; if VirtualProtect(a as P, 1, 0x40, &mut old) != 0 { *(a as *mut u8) = 0xeb; VirtualProtect(a as P, 1, old, &mut old); } } vk::ASKS.store(env("D1_ASKS").and_then(|x| x.parse().ok()).unwrap_or(1), Relaxed); l!("FLARES are drawn without a condition");
}
pub unsafe fn install() {
    flares();
    let b = GetModuleHandleW(std::ptr::null()) as usize; let ts = *((b + *((b + 0x3c) as *const u32) as usize + 8) as *const u32);
    if ts != 0x58ee8ba2 && env("D1_ANY_BUILD").is_none() { return l!("game log: unexpected build {ts:#x}, not hooked") }
    detour(ENABLED.0, enabled as *const () as usize); detour(SINK.0, sink as *const () as usize); detour(0xd21c08, console_text as *const () as usize); l!("game log hooked");
    // The content list must normally carry Bungie's signature, which nobody can make any more. The game has a switch for that
    // check (exe+0xff8598); it is turned off in memory only, so our own server's list of the installed packages is accepted.
    let f = (b + 0x1707300) as *mut u8; if *f == 1 { *f = 0; l!("content list signature check off"); } else { l!("content list switch not as expected: {}", *f); }
    // Destiny watches its main loop and ends the game when one round takes 20 s: right for a console, where that is a hang, wrong for a PC that is still loading. It has its own switch for that (read at exe+0x9078e5, never written).
    let c = (b + 0x9078e5) as *const [u8; 7]; if *c == [0x0f, 0xb6, 0x05, 0xf4, 0xe8, 0xf5, 0x01] { *((b + 0x28661e0) as *mut u8) = 1; l!("hang watch off"); } else { l!("hang watch not as expected"); }
}
/// The console's id as text, {8-4-4-4-12} and 39 UTF-16 units. The game reads it from the processor (cpuid 4000000A/B, set by the console's hypervisor); a PC answers
/// the same there for every copy, and a match needs machines that differ. The game's "machine" number is a hash of this (exe+0x25f2b0).
unsafe extern "system" fn console_text(to: *mut u16, n: usize) -> i32 {
    let c = buffer::console_id(); let h: String = c[..15].iter().chain([net::me()].iter()).map(|x| format!("{x:02X}")).collect(); let t = format!("{{{}-{}-{}-{}-{}}}\0", &h[..8], &h[8..12], &h[12..16], &h[16..20], &h[20..]);
    for (i, x) in t.encode_utf16().take(n).enumerate() { *to.add(i) = x } 0
}
unsafe extern "system" fn enabled(_category: u32, level: u32) -> u8 { static L: AtomicU32 = AtomicU32::new(99); let mut l = L.load(Relaxed); if l == 99 { l = env("D1_GAMELOG").and_then(|s| s.parse().ok()).unwrap_or(3); L.store(l, Relaxed); } (level >= l) as u8 }
/// Which cinematic the prologue state plays: rows {activity, rule}; the first row whose rule holds wins (exe+0xffaba0). For the log only.
unsafe fn prologue_rules() {
    let b = GetModuleHandleW(std::ptr::null()) as usize; let ctx: unsafe extern "system" fn() -> usize = std::mem::transmute(b + 0x2e2e40); let c = ctx();
    let get: unsafe extern "system" fn(usize) -> usize = std::mem::transmute(vt(c as P, 5)); let t = get(c); if t == 0 { return l!("PROLOGUE no table") }
    let at = |f: usize| f + *(f as *const i64) as usize; let n = *((t + 0x18) as *const i64); l!("PROLOGUE {n} rows");
    for i in 0..n.clamp(0, 16) as usize { let r = at(t + 0x20) + i * 24; let e = r + 0x18; let k = *(e as *const i64);
        let d = if (1..64).contains(&k) { let q = at(e + 8) + 0x10; (0..k as usize).map(|j| { let s = q + j * 8; format!("{}:{}", *(s as *const u8), *((s + 4) as *const u16)) }).collect::<Vec<_>>().join(" ") } else { String::new() };
        l!("PROLOGUE row {i}: activity {} rule {k} steps [{d}]", *((r + 0x10) as *const i16)); }
}
/// Frame at which the game last entered a state ("" = the start). Also moves D1_SHOT, D1_STAGES and D1_DUMP_FRAME times written as STATE/FRAMES.
static STATES: std::sync::Mutex<std::collections::BTreeMap<String, u64>> = std::sync::Mutex::new(std::collections::BTreeMap::new());
/// The map the game is on or loading, by its own name; empty: none.
pub static WORLD: std::sync::Mutex<String> = std::sync::Mutex::new(String::new());
/// The state entered last.
pub fn latest() -> String { STATES.lock().unwrap().iter().max_by_key(|x| x.1).map(|x| format!("{} since frame {}", x.0, x.1)).unwrap_or_default() }
pub fn entered(s: &str) -> Option<u64> { if s.is_empty() { Some(0) } else { STATES.lock().unwrap().get(s).copied() } }
/// Is `frame` one of the times listed in this variable?
pub fn due(var: &str, frame: u64) -> bool { env(var).is_some_and(|v| v.split(',').any(|x| { let (st, f) = x.split_once('/').unwrap_or(("", x)); entered(st).is_some_and(|b| f.parse::<u64>().is_ok_and(|f| b + f == frame)) })) }
/// Is this copy in a group with others? True from the first list of members with more than one, false again in orbit after everybody parted (rename.rs waits for that).
/// When the game last left its fireteam, as after "LEAVE FIRETEAM?" (B in orbit).
pub static LEAVING: std::sync::Mutex<Option<std::time::Instant>> = std::sync::Mutex::new(None);
pub static TOGETHER: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);
fn together(t: &str) -> Option<bool> {
    if let Some(x) = t.split("peers valid: 0x").nth(1) { let n = u32::from_str_radix(x.split(|c: char| !c.is_ascii_hexdigit()).next()?, 16).ok()?; return if n.count_ones() > 1 { Some(true) } else { None } }
    let r = t.split("Entering state 'setup:orbit' for reason '").nth(1)?.split('\'').next()?; if matches!(r, "activity_recycling" | "activity_recycling_previous_match_was_blowout") { None } else { Some(false) }
}
unsafe extern "system" fn sink(_id: u32, text: *const c_char) {
    static SEEN: std::sync::Mutex<std::collections::BTreeMap<String, u32>> = std::sync::Mutex::new(std::collections::BTreeMap::new());
    let t = cs(text); halt::heard(&t); if let Some(x) = t.split("successfully changed world to:").nth(1) { if let Ok(mut w) = WORLD.lock() { *w = x.trim().to_string(); } } if t.contains("Entering state '") && t.contains("for reason 'leaving_fireteam'") { *LEAVING.lock().unwrap() = Some(std::time::Instant::now()); } if let Some(x) = t.split("Entering state '").nth(1).and_then(|x| x.split('\'').next()) { STATES.lock().unwrap().insert(x.to_string(), kmd::frames()); } if t.contains("Entering state 'character:prologue'") { prologue_rules(); } if t.contains("Entering state '") && t.contains("for reason 'switching_profile'") { l!("QUIT to desktop, from the menu"); crate::live::end() } if let Some(x) = together(&t) { TOGETHER.store(x, Relaxed); } let mut s = SEEN.lock().unwrap(); if s.len() > 20000 { s.clear(); } let n = s.entry(t.clone()).or_insert(0); *n += 1; if *n <= 3 || *n % 500 == 0 || t.contains("Entering state '") || t.contains("checksum failed") {      // the states always: from the fourth match on nobody outside saw where a copy was (tools/bots.py, crew.sh read them here)
        l!("GAME {}{}", t.trim_end(), if *n > 1 { format!("  (x{n})") } else { String::new() }); }
}
