// SPDX-License-Identifier: GPL-2.0-or-later
//! Frame rate. The game steps its world once a frame, by a frame period it works out once at start (exe+0x46e380, seconds in, microseconds out) and that the
//! console build sets to 1/30 s. How many steps a frame needs, how long a step is and how long the main loop waits all come from that period, so another one
//! changes the rate and not the speed of the game. D1_FPS sets it (default 30, the console's). At 60 a heavy view takes the renderer 20 ms and more, and the world, one
//! step a frame, falls behind: 51 of 60 steps a second measured on The Anomaly. Needs a faster renderer first.
use super::*; use std::sync::Mutex;
static R: AtomicU32 = AtomicU32::new(0); pub fn rate() -> u32 { let r = R.load(Relaxed); if r != 0 { return r } let r = wish(); R.store(r, Relaxed); r }
/// Time in thirtieths of a second, by the pictures: what test scripts count in, so that a press lasts as long at any rate.
pub fn beat() -> u64 { kmd::frames() as u64 * 30 / rate() as u64 }
/// What the player asked for (user/video.txt, the video page): counts from the next start on. D1_FPS goes before it; a copy without a picture stays at 30.
static WISH: AtomicU32 = AtomicU32::new(0); pub const RATES: [u32; 4] = [30, 60, 120, 240];      // whole steps for every 30th of a second: shots and other rules count in those. Above 60 the drawing has a thread of its own (pm4.rs): in a bot fight on the first PC the world kept 119.9 steps and 107 pictures a second, while on one thread 90 gave 43 pictures
pub fn wish() -> u32 { let w = WISH.load(Relaxed); if w != 0 { return w } let r = env("D1_FPS").and_then(|x| x.parse::<u32>().ok()).or_else(|| if env("D1_NO_RENDER").is_some() { None } else { std::fs::read_to_string(format!("{}\\video.txt", env("D1_USER").unwrap_or(".".into()))).ok()?.lines().find_map(|l| l.strip_prefix("rate ")?.trim().parse().ok()) }).unwrap_or(30).clamp(30, 240) / 30 * 30; WISH.store(r, Relaxed); r }
pub fn next(way: i32) { let i = RATES.iter().position(|x| *x == wish()).unwrap_or(0) as i32; set(RATES[(i + way).rem_euclid(RATES.len() as i32) as usize]); }
/// Another number of pictures a second. With the world on a clock of its own at once, as in Project Tiger (d1rate.c: only the period of the pictures changes); else at the next start.
pub fn set(r: u32) { WISH.store(r, Relaxed); if live() { R.store(r, Relaxed); tick::pictures(r); l!("PACE now {r} pictures a second"); } }
pub fn live() -> bool { apart() != 0 }
/// D1_TICK=40: the world makes so many steps a second whatever the pictures do (the user, 26 Dec 2026; Project Tiger's D1_SIM_FPS). 0: one step a picture, as before.
pub fn apart() -> u32 { static T: std::sync::OnceLock<u32> = std::sync::OnceLock::new(); *T.get_or_init(|| if env("D1_NO_RENDER").is_some() { 0 } else { env("D1_TICK").map_or(40, |x| x.parse().ok().filter(|x| (20..=240).contains(x)).unwrap_or(0)) }) }
/// Steps of the world a second.
/// Never more steps than pictures (Project Tiger's rule too): at 30 pictures and 40 steps every third picture got two steps, and figures in the menus showed in one picture of three (27 Dec 2026, the second PC). So 30 with 30, as on the console.
pub fn asked() -> u32 { match apart() { 0 => rate(), t => if rate() <= 30 { t.min(30) } else { t } } }
/// The steps a second it is now; `tick::settle` brings it to what is asked for.
pub static NOW: AtomicU32 = AtomicU32::new(0);
pub fn tick() -> u32 { match NOW.load(Relaxed) { 0 => { let t = asked(); if tick::on() { NOW.store(t, Relaxed); } t } t => t } }
/// One step a picture, by the engine's own switch.
pub fn even() -> bool { apart() == 0 || tick() == rate() }
static OLD: AtomicUsize = AtomicUsize::new(0);
unsafe extern "system" fn period(o: *mut i64, c: *const f32) {
    let f: unsafe extern "system" fn(*mut i64, *const f32) = std::mem::transmute(OLD.load(Relaxed)); f(o, c); let r = rate(); let (was, ticks) = (*o.add(1), *(o.add(7) as *const i32));
    // out: 0 mode, 1 frame period, 2 longest wait before "late", 3 and 4 the window after a refresh, 5 refresh period, 6 shortest period in mode 2, 7 (32 bits) steps a second, 8 step
    if (r != 30 || tick() != 30) && ticks == 30 { let us = 1_000_000 / r as i64; *o.add(1) = if tick::on() { 1_000_000 / tick() as i64 } else { us }; *o.add(2) = us * 45 / 100; if us < *o.add(5) { *o.add(5) = us; } *(o.add(7) as *mut i32) = tick() as i32; *o.add(8) = 1_000_000 / tick() as i64; }
    l!("PACE frame period {was} -> {} us, {ticks} -> {} steps a second", *o.add(1), *(o.add(7) as *const i32));
}
/// The main loop sets "last frame" to now, so time lost to a slow frame was lost for good, and as each frame steps the world exactly once, the game ran in
/// slow motion below the set rate. Here "last" becomes the moment the frame was due (at most 100 ms ago), at 30 steps a second as well, and the next frames come early until it has caught up.
/// Due minus now at the main loop's last turn, microseconds: below zero the world is behind.
static BEHIND: std::sync::atomic::AtomicI64 = std::sync::atomic::AtomicI64::new(0);
unsafe fn catch_up(base: usize) {
    let at = base + 0x46eb7f; let old = *(at as *const [u8; 7]); if old != [0x48, 0x89, 0x6e, 0x10, 0x41, 0xb6, 0x01] { return l!("PACE: unexpected code at the frame timer {old:02x?}") } let Some(c) = near(base) else { return };
    // rdi = due - now, rbp = now: last = max(now + rdi, now - 100000)
    let mut b: Vec<u8> = vec![0x48, 0x8d, 0x44, 0x3d, 0x00, 0x48, 0x8d, 0x8d]; b.extend((-100000i32).to_le_bytes()); b.extend([0x48, 0x39, 0xc8, 0x48, 0x0f, 0x4c, 0xc1, 0x48, 0x89, 0x46, 0x10, 0x48, 0xb8]); b.extend((BEHIND.as_ptr() as usize).to_le_bytes()); b.extend([0x48, 0x89, 0x38, 0x41, 0xb6, 0x01, 0xe9]);      // and BEHIND = rdi
    let back = (at + 7) as i64 - (c as i64 + b.len() as i64 + 4); b.extend((back as i32).to_le_bytes()); std::ptr::copy_nonoverlapping(b.as_ptr(), c as *mut u8, b.len()); let mut j = [0xe9, 0, 0, 0, 0, 0x90, 0x90]; j[1..5].copy_from_slice(&((c as i64 - (at as i64 + 5)) as i32).to_le_bytes());
    let mut o = 0; VirtualProtect(at as P, 7, 0x40, &mut o); *(at as *mut [u8; 7]) = j; VirtualProtect(at as P, 7, o, &mut o); FlushInstructionCache(GetCurrentProcess(), at as P, 7);
}
/// One step a picture (the byte at exe+0x15D2860) made the world run slow whenever the PC could not keep the rate, and fast when it caught up: 83 to 120 steps a second in the user's match at 120 (26 Dec 2026). The engine can make several steps in one picture
/// (the same place in Project Tiger's build: 0x18DCAA4, d1rate.c); left to its own reckoning some pictures get none, which the camera and the view of the own hands do not like. So: one as always, and one more for each whole step the main loop is behind.
/// `steps 0/1` on the live link, D1_STEPS=0.
pub static STEPS: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(true); pub static MORE: [AtomicU32; 5] = [const { AtomicU32::new(0) }; 5]; const MOST: i64 = 4;
unsafe extern "system" fn steps() -> u32 {
    falloff::step(); let mut n = 1; if STEPS.load(Relaxed) && (rate() > 30 || tick::on()) { let step = 1_000_000 / rate() as i64; let more = (-BEHIND.load(Relaxed) / step - 1).clamp(0, MOST - 1);      /* up to two steps are hurried after unseen, as before */ if more > 0 && (rate() > 30 || gamelog::latest().starts_with("activity:in_world")) { let t = *((GetModuleHandleW(std::ptr::null()) as usize + 0x19d9e50) as *const usize); if t != 0 { *((t + 0x10) as *mut i64) += more * step; BEHIND.fetch_add(more * step, Relaxed); n += more; } } }
    MORE[n as usize].fetch_add(1, Relaxed); n as u32
}
unsafe fn several(base: usize) {
    let at = base + 0x474662; if *(at as *const [u8; 8]) != [0x41, 0x8b, 0xfd, 0xf3, 0x0f, 0x10, 0x78, 0x08] { return l!("PACE: unexpected code at the world's steps") } if env("D1_STEPS").is_some_and(|x| x == "0") || env("D1_NO_RENDER").is_some() { STEPS.store(false, Relaxed); }
    let Some(c) = near(base) else { return }; let mut b: Vec<u8> = vec![0x48, 0x83, 0xec, 0x28, 0x48, 0xb8]; b.extend((steps as usize).to_le_bytes()); b.extend([0xff, 0xd0, 0x48, 0x83, 0xc4, 0x28, 0x89, 0xc7, 0xf3, 0x0f, 0x2a, 0xf8, 0x48, 0xb9]); b.extend((base + 0x19db540).to_le_bytes()); b.extend([0x48, 0x8b, 0x09, 0xf3, 0x0f, 0x59, 0x79, 0x08, 0xc3]);      // edi = steps(), xmm7 = that many times the length of one ([clock+8])
    std::ptr::copy_nonoverlapping(b.as_ptr(), c as *mut u8, b.len()); let mut j = [0xe8, 0, 0, 0, 0, 0x90, 0x90, 0x90]; j[1..5].copy_from_slice(&((c as i64 - (at as i64 + 5)) as i32).to_le_bytes()); let mut o = 0; VirtualProtect(at as P, 8, 0x40, &mut o); *(at as *mut [u8; 8]) = j; VirtualProtect(at as P, 8, o, &mut o); FlushInstructionCache(GetCurrentProcess(), at as P, 8);
    l!("PACE several steps in a late picture: {}", STEPS.load(Relaxed));
}
/// The world's own count of its steps.
pub fn world() -> u32 { unsafe { let p = *((GetModuleHandleW(std::ptr::null()) as usize + 0x19db540) as *const usize); if p == 0 { 0 } else { *((p + 0xc) as *const u32) } } }
/// A page for code within reach of a 32-bit jump.
pub unsafe fn near(base: usize) -> Option<P> { let mut c: P = std::ptr::null_mut(); let mut a = (base & !0xffff) - 0x1_0000; while c.is_null() && a > base.saturating_sub(0x7000_0000) { c = VirtualAlloc(a as P, 0x1000, 0x3000, 0x40); a -= 0x1_0000; } if c.is_null() { l!("PACE: no room near the game"); None } else { Some(c) } }
/// How far behind, in tenths of a step, before a frame is left out. `late N` on the live link changes it.
pub static LIMIT: std::sync::atomic::AtomicI64 = std::sync::atomic::AtomicI64::new(8);
static SPREAD: [AtomicU32; 8] = [const { AtomicU32::new(0) }; 8];
/// D1_PROF: how often the world was how far behind, in half steps, since last asked.
pub fn spread() -> String { SPREAD.iter().map(|n| n.swap(0, Relaxed).to_string()).collect::<Vec<_>>().join(" ") }
/// With the world on its own clock a late picture holds nothing up, and leaving it out only halved what is seen: at 240 a second the first PC showed 65 of 130 (26 Dec 2026). `out 1` on the live link: as before.
pub static OUT: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);
/// Called once a frame by the renderer: is the world so far behind that the next frame should not be drawn, to let it catch up? Never twice in a row. By the main loop's own clock: a reckoning
/// of the renderer's own stayed behind for ever after one slow frame, though the game had caught up, and left out every second frame from then on (15 a second, 24 Dec 2026).
/// piled: pictures wait in front of the chip (vk.rs), so the mouse is seen late.
pub fn late(piled: bool) -> bool {
    static LAST: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false); let step = 1_000_000 / rate() as i64;
    static HALF: std::sync::OnceLock<bool> = std::sync::OnceLock::new();      // D1_HALF=1, a test: as if it were always behind
    static TRY: std::sync::OnceLock<bool> = std::sync::OnceLock::new(); if *TRY.get_or_init(|| env("D1_TRY").is_some_and(|x| x == "late")) { let n = if unsafe { GetTickCount64() } / 20_000 % 2 == 0 { 8 } else { 18 }; if LIMIT.swap(n, Relaxed) != n { l!("TRY left out when {} steps behind", n as f32 / 10.0); } }      // D1_TRY=late: by turns, 20 s each
    let b = -BEHIND.load(Relaxed); if prof::on() { let k = (b * 10 / step / 5).clamp(0, 7) as usize; SPREAD[k].fetch_add(1, Relaxed); }
    let l = (piled || (!tick::on() || OUT.load(Relaxed)) && b > (step * LIMIT.load(Relaxed) / 10).max(12_000) || *HALF.get_or_init(|| env("D1_HALF").is_some())) && !LAST.load(Relaxed); LAST.store(l, Relaxed); l
}
/// "Change Character": the game keeps a link to the played character's profile and only looks whether it still holds when a mark is set (+0xe84). Signing out takes the profile away without that mark,
/// and the next look through the link crashed (exe+0x5cbdc5). The check is two lookups and a compare, so it now runs every time.
pub unsafe fn fresh_profile() {
    let at = GetModuleHandleW(std::ptr::null()) as usize + 0x5cbf60; if *(at as *const [u8; 6]) != [0x0f, 0x84, 0xc6, 0, 0, 0] { return l!("PROFILE: unexpected code at the profile link") }
    let mut o = 0; VirtualProtect(at as P, 6, 0x40, &mut o); *(at as *mut [u8; 6]) = [0x66, 0x0f, 0x1f, 0x44, 0, 0]; VirtualProtect(at as P, 6, o, &mut o); FlushInstructionCache(GetCurrentProcess(), at as P, 6);
}
pub unsafe fn install() {
    let base = GetModuleHandleW(std::ptr::null()) as usize; let at = base + 0x46d349; let b = at as *const u8; if *b != 0xe8 || (at as i64 + 5 + (b.add(1) as *const i32).read_unaligned() as i64) as usize != base + 0x46e380 { return l!("PACE: unexpected game code") } OLD.store(base + 0x46e380, Relaxed); catch_up(base); several(base); tick::install();
    let Some(c) = near(base) else { return };
    let mut t: Vec<u8> = vec![0x48, 0xb8]; t.extend((period as *const () as usize).to_le_bytes()); t.extend([0xff, 0xe0]); std::ptr::copy_nonoverlapping(t.as_ptr(), c as *mut u8, t.len());
    let mut o = 0; VirtualProtect(at as P, 5, 0x40, &mut o); ((at + 1) as *mut i32).write_unaligned((c as i64 - (at as i64 + 5)) as i32); VirtualProtect(at as P, 5, o, &mut o); FlushInstructionCache(GetCurrentProcess(), at as P, 5);
}
/// Above 30 steps a second: what the game counts in steps of the console's 30th of a second, so that jumps, recoil and the like stay as they were. Which rules there are is known from Project Tiger's d1rate.c (PS4 addresses in
/// brackets); the places in this build and the code are our own. Shots need nothing: their pauses are whole 30ths, and the rate is a multiple of 30 (RATES).
unsafe extern "system" fn leap(x: f32) -> f32 { let b = GetModuleHandleW(std::ptr::null()) as usize; let g = *((b + 0x1941020) as *const *const f32); if g.is_null() { return x } let v = *g * (*g.add(4)).sqrt(); if v.is_finite() && v >= 0.0 { x + v * (1.0 / 30.0 - 1.0 / tick() as f32) * 0.5 } else { x } }
unsafe extern "system" fn held(x: f32, n: i32) -> f32 { let r = tick() as i64; let n = n as i64; if n > 0 && n * 30 / r == (n - 1) * 30 / r { 0.0 } else { x } }
/// A character on the move asks what the ground is like. The game either looks at once or hands it to a background job, whose record is read and used again at the end of the step without waiting for the job: above 60 steps a second
/// the first steps of a walk crashed it (exe+0x4e984a, +0x4e9a9e, 25 Dec 2026). Now it always looks at once, as in Project Tiger's d1guard.c (their 0x4D1504).
unsafe fn probes() { let a = GetModuleHandleW(std::ptr::null()) as usize + 0x4e9520; if *(a as *const [u8; 6]) != [0x44, 0x38, 0x7b, 0x10, 0x75, 0x25] { return l!("PACE: unexpected code at the ground probes") } let mut o = 0; VirtualProtect(a as P, 6, 0x40, &mut o); *((a + 4) as *mut u8) = 0xeb; VirtualProtect(a as P, 6, o, &mut o); FlushInstructionCache(GetCurrentProcess(), a as P, 6); l!("PACE ground probes at once"); }
pub unsafe fn rules() {
    probes();
    let r = tick(); if r <= 30 && !tick::on() { return } let b = GetModuleHandleW(std::ptr::null()) as usize; let Some(c) = near(b) else { return }; let c = c as usize;
    let is = |a: usize, w: &[u8]| std::slice::from_raw_parts((b + a) as *const u8, w.len()) == w; let put = |a: usize, w: &[u8]| { let a = b + a; let mut o = 0; VirtualProtect(a as P, w.len(), 0x40, &mut o); std::ptr::copy_nonoverlapping(w.as_ptr(), a as *mut u8, w.len()); VirtualProtect(a as P, w.len(), o, &mut o); FlushInstructionCache(GetCurrentProcess(), a as P, w.len()); };
    let copy = |to: usize, w: &[u8]| std::ptr::copy_nonoverlapping(w.as_ptr(), to as *mut u8, w.len()); let call = |a: usize, to: usize, len: usize| { let mut w = vec![0x90u8; len]; w[0] = 0xe8; w[1..5].copy_from_slice(&((to as i64 - (b + a + 5) as i64) as i32).to_le_bytes()); put(a, &w); };
    let mut said = String::new(); let mut say = |what: &str, ok: bool| { if !said.is_empty() { said += ", "; } said += what; if !ok { said += " NOT (unexpected code)"; } };
    // still "on the ground" this many steps after leaving it [0x4DABCB, 0x4DAC1B, 0x4D3D61]
    let ok = is(0x61a369, &[0x83, 0x79, 0x50, 4]) && is(0x61a7f6, &[0x83, 0x79, 0x50, 4]) && is(0x615ee0, &[0x49, 0xc7, 0x46, 0x50, 16, 0, 0, 0]); if ok { SPOTS.fetch_or(1, Relaxed); } say("ground", ok);
    // a jump: remembered for 10 steps before it can start, stronger for as long as the button is held, up to 15 steps; the boost once every 30th; and the first half step of falling [0x6F3CA9, 0x6F4619, 0x6F5A32, 0x6F5AA0, 0x6F5A97]
    let ok = is(0x509ff6, &[0xc7, 0x83, 0xb8, 1, 0, 0, 10, 0, 0, 0]) && is(0x50a62d, &[0xb9, 15, 0, 0, 0]) && is(0x50b806, &[0x66, 0x0f, 0x6e, 0x8b, 0xc0, 1, 0, 0]) && is(0x50ba02, &[0xf3, 0x0f, 0x58, 0xf0, 0xf3, 0x0f, 0x11, 0x73, 0x34]) && is(0x50ba2c, &[0xf3, 0x0f, 0x11, 0x43, 0x34]);
    if ok {
        JUMP.store(c + 13, Relaxed); SPOTS.fetch_or(2, Relaxed);
        let mut w: Vec<u8> = vec![0x50, 0x69, 0x83, 0xc0, 1, 0, 0, 30, 0, 0, 0, 0x99, 0xb9]; w.extend(r.to_le_bytes()); w.extend([0xf7, 0xf9, 0x66, 0x0f, 0x6e, 0xc8, 0x58, 0xc3]); copy(c, &w); call(0x50b806, c, 8);      // push rax; eax = [rbx+1c0h] * 30 / rate; xmm1 = eax; pop rax
        let far = |w: &mut Vec<u8>, f: usize| { w.extend([0x48, 0x83, 0xec, 0x28, 0x48, 0xb8]); w.extend(f.to_le_bytes()); w.extend([0xff, 0xd0, 0x48, 0x83, 0xc4, 0x28, 0xf3, 0x0f, 0x11, 0x43, 0x34, 0xc3]); };      // call it; [rbx+34h] = xmm0
        let mut w: Vec<u8> = vec![0xf3, 0x0f, 0x58, 0xc6]; far(&mut w, leap as *const () as usize); copy(c + 0x40, &w); call(0x50ba02, c + 0x40, 9);
        let mut w: Vec<u8> = vec![0x8b, 0x97, 0xc0, 1, 0, 0]; far(&mut w, held as *const () as usize); copy(c + 0x80, &w); call(0x50ba2c, c + 0x80, 5);
    } say("jump", ok);
    // recoil: the kick counts in steps, so it came as often as there are pictures [0x900BA2]
    let ok = is(0x92fc47, &[0xe8]) && is(0x92fc4c, &[0xf3, 0x0f, 0x5e, 0xf8]); if ok { *((c + 0x100) as *mut f32) = 30.0; copy(c + 0xc0, &[0xf3, 0x0f, 0x59, 0x3d, 0x38, 0, 0, 0, 0xc3]); call(0x92fc47, c + 0xc0, 9); } say("recoil", ok);
    numbers(r); l!("PACE rules for {r} steps a second: {said}");
}
static SPOTS: AtomicU32 = AtomicU32::new(0); static JUMP: AtomicUsize = AtomicUsize::new(0);
/// The counts of the rules above for so many steps a second; again whenever that changes.
pub unsafe fn numbers(r: u32) {
    let b = GetModuleHandleW(std::ptr::null()) as usize; let n = |at30: u32| ((at30 * r + 15) / 30).max(1); let on = SPOTS.load(Relaxed);
    let put = |a: usize, w: &[u8]| { let mut o = 0; VirtualProtect(a as P, w.len(), 0x40, &mut o); std::ptr::copy_nonoverlapping(w.as_ptr(), a as *mut u8, w.len()); VirtualProtect(a as P, w.len(), o, &mut o); FlushInstructionCache(GetCurrentProcess(), a as P, w.len()); };
    if on & 1 != 0 { let k = n(4).min(127) as u8; put(b + 0x61a36c, &[k]); put(b + 0x61a7f9, &[k]); put(b + 0x615ee4, &n(16).to_le_bytes()); }
    feel::numbers(r); if on & 2 != 0 { put(b + 0x509ffc, &n(10).to_le_bytes()); put(b + 0x50a62e, &n(15).to_le_bytes()); put(JUMP.load(Relaxed), &r.to_le_bytes()); }
}
extern "system" { fn FlushInstructionCache(p: P, a: P, n: usize) -> i32; fn GetCurrentProcess() -> P; }

/// How many of the wanted steps a second this PC made in the last match (user/pace.txt: rate, steps). Too few and the world runs slower than it should: the second PC at 60 made 48 (26 Dec 2026). The video page says so.
static MADE: AtomicU32 = AtomicU32::new(0);
pub fn meter() {
    let Some(file) = env("D1_USER").map(|u| format!("{u}\\pace.txt")) else { return };
    if let Some((r, n)) = std::fs::read_to_string(&file).ok().and_then(|t| { let mut w = t.split_whitespace().filter_map(|x| x.parse::<u32>().ok()); Some((w.next()?, w.next()?)) }) { MADE.store(r << 16 | n & 0xffff, Relaxed); }
    std::thread::spawn(move || { let (mut steps, mut secs) = (0u64, 0f64); let mut was = None; loop {
        std::thread::sleep(std::time::Duration::from_secs(5)); let now = (kmd::frames(), std::time::Instant::now()); let on = gamelog::latest().starts_with("activity:in_world");
        if on { if let Some((f, t)) = was { let (f, t): (u64, std::time::Instant) = (f, t); steps += now.0 - f; secs += (now.1 - t).as_secs_f64(); } was = Some(now); } else { was = None; steps = 0; secs = 0.0; }
        if secs >= 60.0 { let n = (steps as f64 / secs).round() as u32; MADE.store(rate() << 16 | n, Relaxed); let _ = std::fs::write(&file, format!("{} {n}\n", rate())); steps = 0; secs = 0.0; }
    } });
}
/// For the video page: a word about it, if the rate was too high for this PC.
pub fn advice() -> String { let m = MADE.load(Relaxed); let (r, n) = (m >> 16, m & 0xffff); if r > 30 && r == wish() && n * 100 < r * 92 { format!(" - too high for this PC, last match ran at {n} of {r}") } else { String::new() } }
/// Windows rounds every short wait up to its 15.6 ms tick unless told otherwise, and Windows 11 slows programs down that it thinks nobody looks at. Both off, as Project Tiger does. D1_TIMER_RES=0: leave it.
pub unsafe fn awake() {
    extern "system" { fn SetProcessInformation(p: P, c: i32, i: *const [u32; 3], n: u32) -> i32; fn GetCurrentProcess() -> P; } #[link(name = "ntdll")] extern "system" { fn NtSetTimerResolution(want: u32, set: u8, now: *mut u32) -> i32; fn NtQueryTimerResolution(a: *mut u32, b: *mut u32, now: *mut u32) -> i32; }
    let (mut a, mut b, mut was, mut now) = (0u32, 0u32, 0u32, 0u32); NtQueryTimerResolution(&mut a, &mut b, &mut was); if env("D1_TIMER_RES").is_some_and(|x| x == "0") { return l!("PACE timer left at {:.1} ms", was as f64 / 1e4) }
    let p = SetProcessInformation(GetCurrentProcess(), 4, &[1, 1 | 4, 0], 12); let t = NtSetTimerResolution(5000, 1, &mut now); NtQueryTimerResolution(&mut a, &mut b, &mut now); l!("PACE timer {:.1} ms, was {:.1}{}; Windows may not slow us down: {}", now as f64 / 1e4, was as f64 / 1e4, if t < 0 { " (refused)" } else { "" }, p != 0);
}
