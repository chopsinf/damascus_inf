// SPDX-License-Identifier: GPL-2.0-or-later
//! Pictures between the world's steps, the rest: things without bones (doors, crates, what flies or turns), the places effects hang on, and the menus' clock of whole milliseconds. After Project Tiger's native/src/d1interp.c
//! ("rigid objects", "particle attachment", "UI ms clock", GPL-2.0-or-later); the places in this build were found from what theirs do.
use super::*; use bodies::Bone; use std::sync::{Mutex, OnceLock, atomic::AtomicBool};
/// `things 0/1` on the live link. SEEN: things blended, resting, new or cut; places of effects blended, untouched, without a picture.
pub static ON: AtomicBool = AtomicBool::new(true); pub static SEEN: [AtomicU32; 6] = [const { AtomicU32::new(0) }; 6]; pub static BY: [AtomicU32; 3] = [const { AtomicU32::new(0) }; 3];
struct Thing { who: u32, step: u32, was: u32, fresh: bool, all: [Bone; 2] }
fn things() -> &'static [Mutex<Option<Thing>>] { static S: OnceLock<Vec<Mutex<Option<Thing>>>> = OnceLock::new(); S.get_or_init(|| (0..8192).map(|_| Mutex::new(None)).collect()) }
/// far: 7.5 m in one step is a jump; the step after a jump is not blended either.
fn step(b: &mut Option<Thing>, who: u32, x: &mut Bone, now: u32, part: f32) -> usize {
    if !x.sound() { return 2 } let new = |fresh| Thing { who, step: now, was: now, fresh, all: [*x; 2] };
    let Some(s) = b.as_mut().filter(|s| s.who == who) else { if b.as_ref().is_some_and(|s| (1..=2).contains(&(s.step.wrapping_sub(now) as i32))) { return 2 } let n = new(false); *b = Some(n); return 2 };
    let d = now.wrapping_sub(s.step) as i32; if (-2..0).contains(&d) { return 2 }
    if d != 0 { let m = 7.5 * d.max(1) as f32; let gone = (0..3).map(|i| (x.ps[i] - s.all[1].ps[i]).powi(2)).sum::<f32>() > m * m; if !(1..=tick::SPAN).contains(&d) || gone { let n = new(true); *s = n; return 2 } if s.fresh { let n = new(false); *s = n; return 2 } s.was = s.step; s.step = now; s.all = [s.all[1], *x]; }
    let span = s.step.wrapping_sub(s.was); if s.all[0] == s.all[1] { return 1 } if !(1..=tick::SPAN as u32).contains(&span) || s.fresh { return 2 } let t = (span as f32 - 1.0 + part) / span as f32; if !(0.0..1.0).contains(&t) { return 1 } *x = Bone::between(&s.all[0], &s.all[1], t); 0
}
/// In place of exe+0x2bfeb0, for the renderer's three calls only: the thing's turn and place, between two steps, as a matrix.
unsafe fn matrix(out: usize, who: u32, by: usize) -> usize {
    #[repr(C, align(16))] struct Room(Bone); let mut x = Room(Bone { q: [0.0; 4], ps: [0.0; 4] }); let b = tick::base(); let get: unsafe extern "system" fn(*mut Bone, u32) -> *const Bone = std::mem::transmute(b + 0x2bfb10); let make: unsafe extern "system" fn(usize, *const Bone) -> usize = std::mem::transmute(b + 0x2c2eb0);
    get(&mut x.0, who); if ON.load(Relaxed) && blend::ON.load(Relaxed) != 0 { if let Some((now, _)) = tick::clock() { let r = { let mut s = things()[who as usize & 8191].lock().unwrap(); step(&mut s, who, &mut x.0, now, tick::part()) }; SEEN[r].fetch_add(1, Relaxed); if r == 0 { BY[by].fetch_add(1, Relaxed); } } } make(out, &x.0); out
}
unsafe extern "system" fn first(o: usize, w: u32) -> usize { matrix(o, w, 0) } unsafe extern "system" fn second(o: usize, w: u32) -> usize { matrix(o, w, 1) } unsafe extern "system" fn third(o: usize, w: u32) -> usize { matrix(o, w, 2) }

/// Where an effect hangs: only its place is blended; its turn, size and particles stay the game's. One that moves within a step has a motion of its own and is left alone.
#[derive(Clone, Copy)] struct Spot { who: u32, on: u32, at: usize, step: u32, pair: bool, own: bool, was: [f32; 3], is: [f32; 3] }
static SPOTS: Mutex<[[Option<Spot>; 2]; 512]> = Mutex::new([[None; 2]; 512]);
fn spot(o: &mut Option<Spot>, who: u32, on: u32, at: usize, now: u32, part: f32, p: &mut [f32; 3]) -> bool {
    if !p.iter().all(|x| x.is_finite()) { return false } let new = Spot { who, on, at, step: now, pair: false, own: false, was: *p, is: *p }; let Some(s) = o else { *o = Some(new); return false }; let d = now.wrapping_sub(s.step) as i32; if (-2..0).contains(&d) { return false }
    if !(0..=1).contains(&d) || (s.who, s.on, s.at) != (who, on, at) { *s = new; return false }
    if d == 1 { s.pair = !s.own && (0..3).map(|i| (p[i] - s.is[i]).powi(2)).sum::<f32>() < 7.5 * 7.5; s.was = s.is; } else if s.is != *p { s.own = true; s.pair = false; }
    s.step = now; s.is = *p; if s.pair && (0.0..1.0).contains(&part) && s.was != s.is { for i in 0..3 { p[i] = s.was[i] + (s.is[i] - s.was[i]) * part; } return true } false
}
/// The job that readies the effects for a picture (exe+0x8d3080) has worked out where one hangs. Its record lies on the job's stack: the picture's packet 0x490 behind it, the effect's number 0x60 and its age 0x110 before it.
unsafe extern "system" fn hung(rec: usize, heap: usize) -> u8 {
    let f: unsafe extern "system" fn(usize, usize) -> u8 = std::mem::transmute(tick::base() + 0x8a5b80); let r = f(rec, heap); if r & 1 == 0 || !ON.load(Relaxed) || blend::ON.load(Relaxed) == 0 { return r }
    let (n, who, on, packet) = (*((rec - 0x60) as *const usize) / 0x30, *((rec - 0x110) as *const u32), *((rec + 0x20) as *const u32), *((rec + 0x490) as *const usize)); let b = |o: usize| *((rec + o) as *const u8); if n >= 512 || who == u32::MAX || on == u32::MAX || b(0x78) & 4 != 0 || b(0x84) != 1 || b(0x85) != 1 { return r }
    let Some(shot) = bodies::shot(packet) else { SEEN[5].fetch_add(1, Relaxed); return r }; let to = *((heap + 0x30) as *const usize); if to < 0x10000 { return r }
    for i in 0..2 { let at = *((rec + 0xa8 + i * 8) as *const usize); if b(0xb8 + i) != 1 || at == 0 || at & 15 != 0 || at > 0x33000 - 32 { continue } let p = &mut *((to + at + 16) as *mut [f32; 3]); let ok = spot(&mut SPOTS.lock().unwrap()[n][i], who, on, at, shot.step, shot.part, p); SEEN[4 - ok as usize].fetch_add(1, Relaxed); } r
}
/// The figure in a menu (a vendor's window, the character page). The menus, built once a picture, name the figure they want; the game looks at that name once a step, forgets it, and puts away every figure not named. With two steps in one picture
/// the second found no name: the figure went and needed about three pictures to come back (Rahool gone in 127 of 224 pictures, 30 Dec 2026). The console makes one step a picture and never met it. So the name now holds until the picture's last step.
/// `figure 0/1` on the live link, D1_FIGURE=0.
pub static FIGURE: AtomicBool = AtomicBool::new(true); pub static HELD: AtomicU32 = AtomicU32::new(0);
fn hold(last: bool, was: i32, now: i32) -> i32 { if !last && now == -1 { was } else { now } }
unsafe extern "system" fn figure() {
    let b = tick::base(); let look: unsafe extern "system" fn() = std::mem::transmute(b + 0x973e20); if !FIGURE.load(Relaxed) || *((b + 0x286fb60) as *const u8) == 0 { return look() }
    let name = (((b + 0x286ec1f) & !15) + 0x584) as *mut i32; let was = *name; look(); let i = *((b + 0x19db680) as *const i32) as usize & 1; let last = *((b + 0x19db610 + i * 0x38 + 0x2b) as *const u8) != 0;
    let to = hold(last, was, *name); if to != *name { *name = to; HELD.fetch_add(1, Relaxed); }
}
pub fn places() -> [(usize, usize, usize); 5] { if env("D1_FIGURE").as_deref() == Some("0") { FIGURE.store(false, Relaxed); } [(0x47689f, 0x973e20, figure as *const () as usize), (0x86f4ba, 0x2bfeb0, first as *const () as usize), (0x86f7fa, 0x2bfeb0, second as *const () as usize), (0x8f5a33, 0x2bfeb0, third as *const () as usize), (0x8d33db, 0x8a5b80, hung as *const () as usize)] }

/// The menus' clock counts whole milliseconds and lost what was left over with every picture: at 240 a second 4.17 became 4, everything timed by it 4 % slow. What is left over now goes into the next one.
unsafe extern "system" fn whole(s: f32) -> i32 { static LEFT: AtomicU32 = AtomicU32::new(0); let (n, left) = carry(s, f32::from_bits(LEFT.load(Relaxed))); LEFT.store(left.to_bits(), Relaxed); n }
fn carry(s: f32, left: f32) -> (i32, f32) { let v = s * 1000.0 + left; if v.is_finite() && v.abs() < 1e9 { (v as i32, v - (v as i32) as f32) } else { (0, 0.0) } }
/// Both ways (the match's time, real time) now meet at the second: xmm6 = xmm7 and on; eax = whole(xmm6).
pub unsafe fn clock(room: usize) {
    let b = tick::base(); let (one, two) = (b + 0x96f2d2, b + 0x96f2e5); let is = |a: usize, w: &[u8]| std::slice::from_raw_parts(a as *const u8, w.len()) == w; if !is(one, &[0xf3, 0x0f, 0x59, 0x3d]) || !is(one + 8, &[0xf3, 0x0f, 0x2c, 0xc7, 0xeb, 0x11]) || !is(two, &[0xf3, 0x0f, 0x59, 0x35]) || !is(two + 8, &[0xf3, 0x0f, 0x2c, 0xc6]) { return l!("THINGS: unexpected code at the menus' clock") }
    *(room as *mut [u8; 6]) = [0xff, 0x25, 0, 0, 0, 0]; ((room + 6) as *mut usize).write_unaligned(whole as *const () as usize); let mut o = 0; VirtualProtect(one as P, 0x20, 0x40, &mut o);
    let mut w = vec![0x0f, 0x28, 0xc6, 0xe8]; w.extend(((room as i64 - (two + 8) as i64) as i32).to_le_bytes()); w.extend([0x0f, 0x1f, 0x40, 0]); std::ptr::copy_nonoverlapping(w.as_ptr(), two as *mut u8, 12); *(one as *mut [u8; 5]) = [0x0f, 0x28, 0xf7, 0xeb, 0x0e];      // on to `two`
    VirtualProtect(one as P, 0x20, o, &mut o);
}
pub fn told(secs: u64) -> String { SEEN.iter().chain(&BY).for_each(|x| x.store(0, Relaxed)); std::thread::sleep(std::time::Duration::from_secs(secs)); let v: Vec<u32> = SEEN.iter().chain(&BY).map(|x| x.load(Relaxed)).collect(); format!("in {secs} s: things blended, resting, new {:?} (by call {:?}); effects blended, untouched, without a picture {:?}", &v[..3], &v[6..], &v[3..6]) }
#[cfg(test)] mod tests { use super::*;
    #[test] fn a_figure_stays_named_until_the_last_step() {
        // two steps in one picture: the name survives the first and is used up by the last; none named stays none
        assert_eq!(hold(false, 3, -1), 3); assert_eq!(hold(true, 3, -1), -1); assert_eq!(hold(false, -1, -1), -1); assert_eq!(hold(false, 3, 5), 5);
    }
    #[test] fn between_steps() {
        let mut b = None; let go = |b: &mut Option<Thing>, x: f32, n, part| { let mut a = Bone { q: [0.0, 0.0, 0.0, 1.0], ps: [x, 0.0, 0.0, 1.0] }; (step(b, 7, &mut a, n, part), a.ps[0]) };
        assert_eq!(go(&mut b, 0.0, 10, 0.5), (2, 0.0)); assert_eq!(go(&mut b, 1.0, 11, 0.25), (0, 0.25)); assert_eq!(go(&mut b, 1.0, 11, 0.75), (0, 0.75)); assert_eq!(go(&mut b, 1.0, 12, 0.5), (1, 1.0)); assert_eq!(go(&mut b, 50.0, 13, 0.5), (2, 50.0)); assert_eq!(go(&mut b, 51.0, 14, 0.5), (2, 51.0)); assert_eq!(go(&mut b, 52.0, 15, 0.5), (0, 51.5)); assert_eq!(go(&mut b, 3.0, 14, 0.5).0, 2);
        let mut s = None; let mut at = |x: f32, n, part| { let mut p = [x, 0.0, 0.0]; (spot(&mut s, 1, 2, 16, n, part, &mut p), p[0]) }; assert_eq!(at(0.0, 5, 0.5), (false, 0.0)); assert_eq!(at(2.0, 6, 0.5), (true, 1.0)); assert_eq!(at(2.0, 6, 0.75), (true, 1.5)); assert_eq!(at(2.5, 6, 0.8), (false, 2.5)); assert_eq!(at(3.0, 7, 0.5), (false, 3.0));
        let (mut n, mut left) = (0, 0.0); for _ in 0..240 { let (a, l) = carry(1.0 / 240.0, left); n += a; left = l; } assert!((999..=1000).contains(&n));
    }
}
