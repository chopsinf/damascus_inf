// SPDX-License-Identifier: GPL-2.0-or-later
//! Three more rules that went by steps or pictures instead of time. What the rules are is known from Project Tiger (GPL-2.0-or-later; native/src/d1rate.c and d1port/native/FRAMERATE.md 2.3, 2.4; PS4 addresses in brackets);
//! the places in this build and the code are our own. All of them hold for 30 and 40 steps and while that changes.
use super::*; use std::sync::Mutex; use std::time::Instant;
fn off(name: &str) -> bool { env(name).is_some_and(|x| x == "0") }
/// Steps one picture may make at most. The game allows two, 66.7 ms at the console's 30; at 40 steps that was only 50 ms, and below 20 pictures a second the world went slow. So as many as fit into the console's time, rounded up: 3 at 40.
pub fn most(steps: u32) -> u32 { (2 * steps).div_ceil(30).max(2) }
static MOST: AtomicUsize = AtomicUsize::new(0);
pub unsafe fn numbers(steps: u32) { let m = MOST.load(Relaxed); if m != 0 { (*(m as *const AtomicU32)).store(most(steps), Relaxed); } }
/// In place of `cmp ebx, eax; cmovg ebx, eax` (ebx steps wanted, eax allowed): where the game allows two, ours, which stands 0x20 bytes behind this code. A match at another speed (its scale times two, 3 to 10) is left alone.
const CAP: [u8; 17] = [0x83, 0xf8, 2, 0x75, 6, 0x8b, 0x05, 0x15, 0, 0, 0, 0x3b, 0xd8, 0x0f, 0x4f, 0xd8, 0xc3];
/// The turning ring while something loads: both who draw it count one up for each picture (one of them for each round of 28 ms) and the ring takes that for thirtieths of a second [0x7E2CB0].
unsafe extern "system" fn ring(o: usize, w: u32, h: u32, _count: f32, seen: f32) {
    static SINCE: Mutex<Option<(Instant, Instant)>> = Mutex::new(None); let now = Instant::now();
    let at = { let mut s = SINCE.lock().unwrap(); let from = s.filter(|x| (now - x.1).as_secs_f32() < 1.0).map_or(now, |x| x.0); *s = Some((from, now)); (now - from).as_secs_f64() * 30.0 };
    let f: unsafe extern "system" fn(usize, u32, u32, f32, f32) = std::mem::transmute(tick::base() + 0x826010); f(o, w, h, at as f32, seen)
}
pub unsafe fn install() {
    let b = tick::base(); let Some(c) = pace::near(b) else { return }; let c = c as usize; let mut said = vec![];
    let is = |a: usize, w: &[u8]| std::slice::from_raw_parts((b + a) as *const u8, w.len()) == w; let calls = |a: usize, to: usize| is(a, &[0xe8]) && (a as i64 + 5 + ((b + a + 1) as *const i32).read_unaligned() as i64) as usize == to;
    let put = |a: usize, w: [u8; 5]| { let a = b + a; let mut o = 0; VirtualProtect(a as P, 5, 0x40, &mut o); *(a as *mut [u8; 5]) = w; VirtualProtect(a as P, 5, o, &mut o); mouse::fresh(a, 5); };
    let call = |a: usize, to: usize| { let mut w = [0xe8, 0, 0, 0, 0]; w[1..].copy_from_slice(&((to as i64 - (b + a + 5) as i64) as i32).to_le_bytes()); put(a, w); }; let far = |at: usize, f: usize| { *(at as *mut [u8; 6]) = [0xff, 0x25, 0, 0, 0, 0]; ((at + 6) as *mut usize).write_unaligned(f); };
    const THIRTY: [u8; 5] = [0xb8, 30, 0, 0, 0];      // mov eax, 30, in place of asking for the steps a second
    if tick::on() && !off("D1_STEPCAP") { let ok = is(0x47459c, &[0x3b, 0xd8, 0x0f, 0x4f, 0xd8]); if ok { *(c as *mut [u8; 17]) = CAP; MOST.store(c + 0x20, Relaxed); numbers(pace::tick()); call(0x47459c, c); } said.push(("steps in a late picture", ok)); }
    // Each round of a burst adds to the gun's recoil by its pause, rounded up to whole steps: 0.619 instead of 0.657 at 60 (Tiger's measurement), 25 % less to 12.5 % more at 40. Counted in the console's steps again [0x70489C, 0x7048C4].
    // (The other place that reads the same way, exe+0x632c01, is how long a kick lasts, and is left alone as with them.)
    if tick::on() && !off("D1_GROWTH") { let ok = calls(0x632909, 0x474a90) && calls(0x632924, 0x474ab0); if ok { *((c + 0x40) as *mut [u8; 9]) = [0xf3, 0x0f, 0x10, 0x05, 8, 0, 0, 0, 0xc3]; *((c + 0x50) as *mut f32) = 1.0 / 30.0; put(0x632909, THIRTY); call(0x632924, c + 0x40); } said.push(("recoil of a burst", ok));
        // Guns that shoot by their cycle and not by rounds a second: 1 / cycle, asked for by seven places, from the console's cycle (tick.rs gives the others one that carries the rest from shot to shot, no good as a rate).
        if tick::cycled() { let ok = calls(0x6330e4, 0x62dc40) && calls(0x6330f0, 0x474a90); if ok { far(c + 0x60, tick::plainly as *const () as usize); call(0x6330e4, c + 0x60); put(0x6330f0, THIRTY); } said.push(("rate by the cycle", ok)); } }
    if !off("D1_SPINNER") && env("D1_NO_RENDER").is_none() { let ok = calls(0x7ed768, 0x826010) && calls(0x809b58, 0x826010); if ok { far(c + 0x80, ring as *const () as usize); call(0x7ed768, c + 0x80); call(0x809b58, c + 0x80); } said.push(("loading ring", ok)); }
    l!("FEEL by time: {}", said.iter().map(|(n, ok)| if *ok { n.to_string() } else { format!("{n} NOT (unexpected code)") }).collect::<Vec<_>>().join(", "));
}
#[cfg(test)] mod tests {
    #[test] fn steps_fit_the_console_s_time() { assert_eq!([30, 40, 60, 120].map(super::most), [2, 3, 4, 8]); }
}
