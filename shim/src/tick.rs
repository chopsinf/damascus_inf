// SPDX-License-Identifier: GPL-2.0-or-later
//! The world on its own clock (the user's wish, 26 Dec 2026): D1_TICK steps a second whatever the pictures do. The design and the list of what goes wrong on pictures without a step are Project Tiger's (native/src/d1interp.c, "Phase 0", GPL-2.0-or-later);
//! the places in this build were found from theirs. With the byte at exe+0x15D2860 off, the engine itself makes as many steps as real time asks for, none in most pictures.
use super::*; use std::time::Instant; use std::sync::{Mutex, atomic::AtomicBool};
pub fn on() -> bool { pace::apart() != 0 }
pub fn base() -> usize { static B: std::sync::OnceLock<usize> = std::sync::OnceLock::new(); *B.get_or_init(|| unsafe { GetModuleHandleW(std::ptr::null()) as usize }) }
/// The world's clock: steps so far and the length of one in seconds.
pub unsafe fn clock() -> Option<(u32, f32)> { let p = *((base() + 0x19db540) as *const usize); (p != 0).then(|| (*((p + 0xc) as *const u32), *((p + 8) as *const f32))) }
/// How far real time has gone into the next step, 0 to 1.
pub unsafe fn kept() -> f32 { let p = *((base() + 0x19db548) as *const usize); if p == 0 { 1.0 } else { (*((p + 8) as *const f32)).clamp(0.0, 1.0) } }
/// Seconds since the last picture, by the game's own record of it.
unsafe fn since() -> f32 { let i = *((base() + 0x19db680) as *const i32) as usize & 1; let t = *((base() + 0x19db610 + i * 0x38) as *const f32); if t.is_finite() { t.clamp(0.0, 0.1) } else { 0.0 } }

/// What one's own view shows is forgotten before the camera is worked out anew. Only then: on a picture without a step the camera stays, and without this block the game leaves the first-person view.
static FORGET: AtomicBool = AtomicBool::new(false);
unsafe extern "system" fn forget() { FORGET.store(true, Relaxed); }
unsafe fn forgotten() { if FORGET.swap(false, Relaxed) { let f: unsafe extern "system" fn() = std::mem::transmute(base() + 0x91d690); f(); } }
/// The camera's runs: steps they went over in all, the step of the last one, and how often nothing may be blended across it. Written behind the run, for the picture that is built next.
static RUNS: [AtomicU32; 3] = [const { AtomicU32::new(0) }; 3]; static STILL: AtomicBool = AtomicBool::new(true);
pub fn runs() -> (u32, u32, u32) { (RUNS[0].load(std::sync::atomic::Ordering::Acquire), RUNS[1].load(Relaxed), RUNS[2].load(Relaxed)) }
pub fn still() -> bool { STILL.load(Relaxed) }
/// How far this picture is between two steps; 1 while the world stands still or is still making more steps for this picture.
pub unsafe fn part() -> f32 { if pace::even() { return 1.0 } let i = *((base() + 0x19db680) as *const i32) as usize & 1; if still() || *((base() + 0x19db610 + i * 0x38 + 0x2b) as *const u8) == 0 { 1.0 } else { kept() } }
fn ran(span: u32, step: u32, cut: bool) { STILL.store(false, Relaxed); RUNS[1].store(step, Relaxed); if cut { RUNS[2].fetch_add(1, Relaxed); } RUNS[0].fetch_add(span, std::sync::atomic::Ordering::Release); }
/// So many steps in one picture are still one movement (feel.rs `most`); more are a cut.
pub const SPAN: i32 = 3;
struct Last { step: u32, seen: Instant, moved: Instant }
static LAST: Mutex<Option<Last>> = Mutex::new(None);
/// Pictures without a step, with one, with more; and those where the world stood still (paused, loading).
pub static SEEN: [AtomicU32; 4] = [const { AtomicU32::new(0) }; 4];
/// The camera, once a picture until now with the length of a whole step: only when the world has moved, by as much as it has.
unsafe extern "system" fn director(dt: f32) {
    settle();
    let run = |dt: f32| { let f: unsafe extern "system" fn(f32) = std::mem::transmute(base() + 0x91d3d0); f(dt) };
    *CLOTH.load(Relaxed) = if CAPE.load(Relaxed) { since().min(1.0 / 30.0) } else { 1.0 / 30.0 };
    let Some((step, h)) = clock() else { forgotten(); return run(dt) }; let now = Instant::now(); let mut l = LAST.lock().unwrap();
    let Some(was) = l.as_mut() else { *l = Some(Last { step, seen: now, moved: now }); drop(l); forgotten(); run(dt); return ran(1, step, true) };
    let n = step.wrapping_sub(was.step) as i32;
    if n == 0 {
        if (now - was.moved).as_secs_f32() < 3.0 * h { SEEN[0].fetch_add(1, Relaxed); return }
        let gap = (now - was.seen).as_secs_f32().clamp(0.0005, 0.1); was.seen = now; drop(l); SEEN[3].fetch_add(1, Relaxed); STILL.store(true, Relaxed); forgotten(); return run(gap)       // stands still: the menus' cameras go on by real time
    }
    *was = Last { step, seen: now, moved: now }; drop(l); SEEN[if n == 1 { 1 } else { 2 }].fetch_add(1, Relaxed); forgotten(); let ok = (1..=SPAN).contains(&n); run(h * if ok { n as f32 } else { 1.0 }); ran(if ok { n as u32 } else { 1 }, step, !ok)
}
/// Fades and ages, once a step: by the length of a step instead of the picture's share of time.
macro_rules! fade { ($n:ident, $to:expr) => { unsafe extern "system" fn $n(dt: f32) { let f: unsafe extern "system" fn(f32) = std::mem::transmute(base() + $to); f(clock().map_or(dt, |c| c.1)) } } }
fade!(fade0, 0x809e30); fade!(fade1, 0x7f3d80); fade!(fade2, 0x810010); fade!(fade3, 0x8139f0);
/// Cloth went a 30th of a second further with every picture: four times too fast at 120. Capes have two steps of their own, the world's (exe+0x86337d) and the solver's (three places that hand it the address of a constant); both have to go,
/// one alone changes nothing (Project Tiger, d1_frame_knobs_cloth.c, GPL-2.0). exe+0x864bc6 reads the same number for a blend and keeps it.
unsafe fn capes(b: usize, k: usize, put: &dyn Fn(usize, i32)) {
    let l = [(b + 0x86337d, 4usize, &[0xf3u8, 0x0f, 0x10, 0x35][..], b + 0x1284160), (b + 0x8637fe, 3, &[0x4c, 0x8d, 0x2d][..], b + 0x1283d00), (b + 0x86398e, 3, &[0x4c, 0x8d, 0x2d][..], b + 0x1283d00), (b + 0x8639b3, 3, &[0x4c, 0x8d, 0x2d][..], b + 0x1283d00)];
    if !l.iter().all(|(a, n, w, to)| std::slice::from_raw_parts(*a as *const u8, *n) == *w && (*a as i64 + *n as i64 + 4 + ((a + n) as *const i32).read_unaligned() as i64) as usize == *to && (*(*to as *const f32) - 1.0 / 30.0).abs() < 1e-4) { return l!("TICK: unexpected code at the capes") }
    for (a, n, _, _) in l { put(a + n, (k as i64 - (a + n + 4) as i64) as i32); } l!("TICK capes move by the time of a picture");
}
/// "As long as this film lasts" is counted in steps, seconds times 30: with 40 steps a second such waits were a quarter too short (exe+0x47c4e6, 0x47c79f; Project Tiger, FRAMERATE.md 2.1).
static WAIT: std::sync::atomic::AtomicPtr<f32> = std::sync::atomic::AtomicPtr::new(std::ptr::null_mut());
/// Another number of pictures may ask for another number of steps (pace::asked): the game's clock (exe+0x474ea8 sets it the same way), the length of a step the main loop reckons with, the engine's switch, and all counts that go by steps.
unsafe fn settle() {
    let to = pace::asked(); let even = to == pace::rate(); let o = (base() + 0x15d2860) as *mut u8; let was = pace::tick(); if was == to && (*o != 0) == even { return }
    let (p, c) = (*((base() + 0x19db540) as *const usize), *((base() + 0x19d9e40) as *const usize)); if p == 0 || c == 0 { return }
    *((p + 4) as *mut u32) = to; *((p + 8) as *mut f32) = 1.0 / to as f32; let us = 1_000_000 / to as i64; *((c + 8) as *mut i64) = us; *((c + 0x38) as *mut u32) = to; *((c + 0x40) as *mut i64) = us;
    pace::numbers(to); let w = WAIT.load(Relaxed); if !w.is_null() { *w = to as f32; } pace::NOW.store(to, Relaxed); *o = even as u8; l!("TICK {was} -> {to} steps a second at {} pictures{}", pace::rate(), if even { ", one each" } else { "" });
}
unsafe fn waits(b: usize, w: usize, put: &dyn Fn(usize, i32)) {
    let l = [b + 0x47c4e6, b + 0x47c79f]; if !l.iter().all(|a| *(*a as *const [u8; 4]) == [0xf3, 0x0f, 0x59, 0x0d] && (*a as i64 + 8 + ((a + 4) as *const i32).read_unaligned() as i64) as usize == b + 0x12077b4) || *((b + 0x12077b4) as *const f32) != 30.0 { return l!("TICK: unexpected code at the waits") }
    WAIT.store(w as *mut f32, Relaxed); *(w as *mut f32) = pace::tick() as f32; for a in l { put(a + 4, (w as i64 - (a + 8) as i64) as i32); } l!("TICK waits for films last as long as the films");
}
/// `cape 0|1` on the live link: back to a 30th of a second a picture (tests).
pub static CAPE: AtomicBool = AtomicBool::new(true);
static CLOTH: std::sync::atomic::AtomicPtr<f32> = std::sync::atomic::AtomicPtr::new(std::ptr::null_mut());

/// These run with every picture and went on by a whole step each time: turning with the stick (exe+0x9393c0 and what leads to it), the sway of the gun, particles, what surfaces get as the time since the last picture. Now they get the picture's own time.
/// Found with `askers`: of all that ask for the length of a step, those that do so on pictures without one.
unsafe extern "system" fn share() -> f32 { if still() { clock().map_or(1.0 / 30.0, |c| c.1) } else { since() } }
const SHARES: [(usize, usize); 9] = [(0x4e0d7b, 0x474ab0), (0x93975f, 0x474ab0), (0x939771, 0x474ab0), (0x939c7d, 0x474ab0), (0x939e6e, 0x474ab0), (0x939fb0, 0x474ab0), (0x93d4a4, 0x474ab0), (0x7fbd63, 0x298150), (0x8b16fb, 0x298150)];
/// The clocks moving surfaces go by: also what has passed of the next step.
unsafe extern "system" fn surfaces(o: usize, x: i32) { let f: unsafe extern "system" fn(usize, i32) = std::mem::transmute(base() + 0x8b1690); f(o, x); if still() { return } let add = part() * clock().map_or(0.0, |c| c.1); if add >= 1.0 { return } let at = |k: usize| (o + k) as *mut f32; let same = *at(0x18) == *at(0xc); for k in [0xc, 0x10, 0x14] { *at(k) += add; } if same { *at(0x18) = *at(0xc); } }

/// The same for a picture's packet, once its view lies in it.
unsafe extern "system" fn opened(o: usize, x: i32) { bodies::open(o - 0x18960); surfaces(o, x) }

/// A test (`askers` on the live link): who asks for the length of a step on pictures without one? Whoever adds it up there goes too fast. By the place of the call: how often in all, how often on such a picture.
pub static ASKERS: Mutex<Option<std::collections::HashMap<usize, (u32, u32)>>> = Mutex::new(None);
std::arch::global_asm!(".globl d1_length", "d1_length:", "push rcx", "push rdx", "push r8", "push r9", "push r10", "push r11", "sub rsp, 0x78", "movups [rsp+0x20], xmm1", "movups [rsp+0x30], xmm2", "movups [rsp+0x40], xmm3", "movups [rsp+0x50], xmm4", "movups [rsp+0x60], xmm5", "mov rcx, [rsp+0xa8]", "call {f}",
    "movups xmm1, [rsp+0x20]", "movups xmm2, [rsp+0x30]", "movups xmm3, [rsp+0x40]", "movups xmm4, [rsp+0x50]", "movups xmm5, [rsp+0x60]", "add rsp, 0x78", "pop r11", "pop r10", "pop r9", "pop r8", "pop rdx", "pop rcx", "ret", f = sym asked);
extern "C" { fn d1_length(); }
unsafe extern "system" fn asked(from: usize) -> f32 {
    let h = clock().map_or(1.0 / 30.0, |c| c.1); let i = *((base() + 0x19db680) as *const i32) as usize & 1; let none = *((base() + 0x19db610 + i * 0x38 + 0x14) as *const i32) == 0;
    if let Ok(mut m) = ASKERS.try_lock() { let e = m.get_or_insert_with(Default::default).entry(from - base() - 5).or_default(); e.0 += 1; e.1 += none as u32; } h
}
pub fn askers() -> String { let m = ASKERS.lock().unwrap().take().unwrap_or_default(); let mut v: Vec<_> = m.into_iter().filter(|x| x.1.1 > 0).collect(); v.sort(); v.iter().map(|(a, (n, z))| format!("{a:x} {n}/{z}")).collect::<Vec<_>>().join(", ") }
pub unsafe fn watch() { gamelog::detour(0x474ab0, d1_length as usize); }

/// How many steps apart two shots are. The console's guns fire on whole 30ths of a second; at another rate the pause before the n-th shot in a row is as many steps as keep the whole burst on that rhythm (Tiger's weapon_gate).
pub fn pause(want: f32, shot: i32, rate: u32) -> f32 {
    if rate == 30 || shot <= 0 || !(want > 0.0 && want < 1e6) { return want } let t30 = (want as f64 * 30.0 / rate as f64 - 1e-4).ceil().max(1.0) as u64; let (all, n) = (t30 * rate as u64, shot as u64); let part = all % 30; (all / 30 + (n * part).div_ceil(30) - ((n - 1) * part).div_ceil(30)) as f32
}
/// Besides that pause a gun has a cycle in whole steps, and the longer of the two counts (exe+0x62dc40: seconds times the rate, cut off; Tiger, d1port FRAMERATE.md 2.4). One-phase guns shoot every a + 1 steps, two-phase ones every a, their
/// second part begins at b. At 40 steps the cutting off made some guns up to 12.5 % faster than the console's: count at 30 as it did, then turn that into steps, the rest carried from shot to shot like above.
pub fn cycle(seconds: f32, share: f32, shot: i32, rate: u32) -> (i32, i32) {
    let (a, b) = ((seconds * 30.0) as i32, ((1.0 - share) * seconds * 30.0) as i32); let more = (b == 0) as i32; let n = a + more; if n <= 0 { return (a, b) }
    let steps = pause(n as f32 * rate as f32 / 30.0, shot, rate).round() as i32; let a = (steps - more).max(0); (a, ((b as f32 * rate as f32 / 30.0).round() as i32).min(a))
}
static CYCLE: AtomicUsize = AtomicUsize::new(0);
unsafe extern "system" fn cycles(gun: usize, a: *mut i32, b: *mut i32) {
    let f: unsafe extern "system" fn(usize, *mut i32, *mut i32) = std::mem::transmute(CYCLE.load(Relaxed)); f(gun, a, b); let rate = pace::tick(); if rate == 30 || *a <= 0 { return }
    if let Some((s, h)) = made_of(gun, *a, *b, rate as f32) { let was = (*a, *b); (*a, *b) = cycle(s, h, *((gun + 0x1440) as *const i32), rate);
        static TOLD: Mutex<Vec<(u32, u32)>> = Mutex::new(vec![]); if let Ok(mut t) = TOLD.try_lock() { let me = (s.to_bits(), h.to_bits()); if t.len() < 40 && !t.contains(&me) { t.push(me); l!("TICK a gun's cycle of {s:.4} s, share {h:.2}: {was:?} -> {:?} steps", (*a, *b)); } } }
}
/// Seconds and share behind a cycle. The gun's numbers lie in two sets; which one it took shows in what came out.
unsafe fn made_of(gun: usize, a: i32, b: i32, r: f32) -> Option<(f32, f32)> { let at = |i: usize| *((gun + i * 48 + 0x11c) as *const f32); (0..2).map(|k| (at(4 + k), at(0x1c + k))).find(|(s, h)| (s * r) as i32 == a && ((1.0 - h) * s * r) as i32 == b) }
pub fn cycled() -> bool { CYCLE.load(Relaxed) != 0 }
/// The cycle as the console counts it, in 30ths, whatever the steps are: for a gun's rounds a second (feel.rs).
pub unsafe extern "system" fn plainly(gun: usize, a: *mut i32, b: *mut i32) {
    let f: unsafe extern "system" fn(usize, *mut i32, *mut i32) = std::mem::transmute(CYCLE.load(Relaxed)); f(gun, a, b); let rate = pace::tick(); if rate == 30 || *a <= 0 { return }
    let r = rate as f32; (*a, *b) = made_of(gun, *a, *b, r).map_or_else(|| { let k = |x: i32| (x as f32 * 30.0 / r).round() as i32; (k(*a).max(1), k(*b)) }, |(s, h)| ((s * 30.0) as i32, ((1.0 - h) * s * 30.0) as i32));
}
unsafe fn rounds(b: usize) {
    let at = b + 0x62dc40; if *(at as *const [u8; 5]) != [0x48, 0x89, 0x5c, 0x24, 0x10] || *((at + 14) as *const [u8; 4]) != [0x48, 0x83, 0xec, 0x30] { return l!("TICK: unexpected code at the guns' cycle") }
    let t = VirtualAlloc(std::ptr::null_mut(), 64, 0x3000, 0x40) as usize; if t == 0 { return } std::ptr::copy_nonoverlapping(at as *const u8, t as *mut u8, 14); *((t + 14) as *mut [u8; 6]) = [0xff, 0x25, 0, 0, 0, 0]; ((t + 20) as *mut usize).write_unaligned(at + 14);
    CYCLE.store(t, Relaxed); if gamelog::detour(0x62dc40, cycles as *const () as usize) { l!("TICK the guns' cycles are counted as on the console"); }
}
unsafe extern "system" fn gate(gun: usize, want: f32) -> f32 { pause(want, *((gun + 0x1440) as *const i32), pace::tick()) }
/// The table's period belongs to the world now (the engine makes its steps by it), so the main loop waits for the next picture by this one, microseconds. It may change at any time.
static PERIOD: std::sync::atomic::AtomicI64 = std::sync::atomic::AtomicI64::new(33_333);
pub fn pictures(rate: u32) { PERIOD.store(1_000_000 / rate.max(1) as i64, Relaxed); }
unsafe fn due(b: usize, c: usize) -> bool {
    let at = b + 0x46ea55; if *(at as *const [u8; 9]) != [0x49, 0x8b, 0x40, 0x08, 0x49, 0x03, 0x41, 0x10, 0xc3] { return false }
    let mut w: Vec<u8> = vec![0x48, 0xa1]; w.extend((PERIOD.as_ptr() as usize).to_le_bytes()); w.extend([0x49, 0x03, 0x41, 0x10, 0xc3]); std::ptr::copy_nonoverlapping(w.as_ptr(), c as *mut u8, w.len());      // rax = PERIOD + [r9+10h]
    let mut o = 0; VirtualProtect(at as P, 5, 0x40, &mut o); *(at as *mut u8) = 0xe9; ((at + 1) as *mut i32).write_unaligned((c as i64 - (at + 5) as i64) as i32); VirtualProtect(at as P, 5, o, &mut o); true
}
unsafe fn shots(b: usize, c: usize) {
    let at = b + 0x62e0b0; if *(at as *const u8) != 0xe8 || *((at + 5) as *const [u8; 6]) != [0x2b, 0x83, 0x34, 0x14, 0, 0] { return l!("TICK: unexpected code at the shots") }
    let mut w: Vec<u8> = vec![0x48, 0x83, 0xec, 0x28, 0x48, 0x89, 0xd9, 0x0f, 0x28, 0xce, 0x48, 0xb8]; w.extend((gate as *const () as usize).to_le_bytes()); w.extend([0xff, 0xd0, 0x0f, 0x28, 0xf0, 0x48, 0xb8]); w.extend((b + 0x474320).to_le_bytes()); w.extend([0xff, 0xd0, 0x48, 0x83, 0xc4, 0x28, 0xc3]);      // xmm6 = gate(rbx, xmm6); eax = the step it is now, as before
    std::ptr::copy_nonoverlapping(w.as_ptr(), c as *mut u8, w.len()); let mut o = 0; VirtualProtect(at as P, 5, 0x40, &mut o); ((at + 1) as *mut i32).write_unaligned((c as i64 - (at + 5) as i64) as i32); VirtualProtect(at as P, 5, o, &mut o); l!("TICK shots keep the console's rhythm");
}
#[cfg(test)] mod tests {
    #[test] fn cycles_keep_the_console_s_time() { for rate in [40u32, 60, 120, 240] { for i in 2..=60 { for share in [1.0f32, 0.8, 0.5] { let s = i as f32 * 0.025; let (a, b) = ((s * 30.0) as i32, ((1.0 - share) * s * 30.0) as i32); let more = (b == 0) as i32;
        let real = (a + more) as f64 / 30.0; let all: i32 = (1..=30).map(|n| super::cycle(s, share, n, rate).0 + more).sum(); assert!((all as f64 / rate as f64 - 30.0 * real).abs() < 1.01 / rate as f64, "{rate} {s} {share}: {all}"); } } } }
    #[test] fn bursts_keep_the_console_s_time() { for rate in [40u32, 45, 50, 60, 75, 90, 120, 144, 240] { for t30 in 1..=40u32 { let want = t30 as f32 * rate as f32 / 30.0; let mut all = 0.0; for n in 1..=30 { all += super::pause(want, n, rate); assert!((all as f64 - n as f64 * want as f64) < 1.01 && all as f64 >= n as f64 * want as f64 - 0.01, "{rate} {t30} {n} {all}"); } assert!((all - want * 30.0).abs() < 0.01); } } assert_eq!(super::pause(2.6, 1, 30), 2.6); assert_eq!(super::pause(10.4, 1, 120), 12.0); }
}

pub unsafe fn install() {
    if !on() { return } let b = base(); let Some(c) = pace::near(b) else { return }; let c = c as usize;
    let mut calls: Vec<(usize, usize, usize)> = vec![(0x4b8923, 0x91d3d0, director as *const () as usize), (0x476c06, 0x91d690, forget as *const () as usize), (0x476861, 0x809e30, fade0 as *const () as usize), (0x476870, 0x7f3d80, fade1 as *const () as usize), (0x47687a, 0x810010, fade2 as *const () as usize), (0x4768b2, 0x8139f0, fade3 as *const () as usize)];
    calls.extend(SHARES.map(|(a, to)| (a, to, share as *const () as usize))); calls.extend([(0x82b122, 0x8b1690, opened as *const () as usize), (0x895cba, 0x8b1690, surfaces as *const () as usize)]); calls.extend(blend::places()); calls.extend(bodies::places()); calls.extend(things::places()); let cloth = b + 0x8696c0; let ok = calls.iter().all(|(a, to, _)| { let a = b + a; *(a as *const u8) == 0xe8 && (a as i64 + 5 + ((a + 1) as *const i32).read_unaligned() as i64) as usize == b + to }) && *(cloth as *const [u8; 4]) == [0xf3, 0x0f, 0x10, 0x35] && *((b + 0x15d2860) as *const u8) <= 1;
    if !ok || !due(b, c + 0x8c0) { return l!("TICK: unexpected game code, the world stays with the pictures") }
    let put = |a: usize, v: i32| { let mut o = 0; VirtualProtect(a as P, 4, 0x40, &mut o); (a as *mut i32).write_unaligned(v); VirtualProtect(a as P, 4, o, &mut o); };
    for (i, (a, _, f)) in calls.iter().enumerate() { let s = c + i * 16; *(s as *mut [u8; 6]) = [0xff, 0x25, 0, 0, 0, 0]; ((s + 6) as *mut usize).write_unaligned(*f); put(b + a + 1, (s as i64 - (b + a + 5) as i64) as i32); }
    things::clock(c + 0x7e0); shots(b, c + 0x880); if env("D1_CYCLE").as_deref() != Some("0") { rounds(b); } let k = (c + 0x800) as *mut f32; *k = 1.0 / 30.0; CLOTH.store(k, Relaxed); put(cloth + 4, (k as i64 - (cloth + 8) as i64) as i32); capes(b, k as usize, &put); waits(b, k as usize + 4, &put);
    pictures(pace::rate()); let o = b + 0x15d2860; let mut old = 0; VirtualProtect(o as P, 1, 4, &mut old); *(o as *mut u8) = pace::even() as u8; l!("TICK the world makes {} steps a second by the engine's own clock", pace::tick());
}
