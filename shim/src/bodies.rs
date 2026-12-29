// SPDX-License-Identifier: GPL-2.0-or-later
//! Pictures between the world's steps: everybody's bones, the own hands and the gun in them (blend.rs: the camera). After Project Tiger's native/src/d1interp.c, Phase 2 (GPL-2.0-or-later).
//! The game enters each body into the picture's list (exe+0x8b1cec) with a fresh record: +0x18 how many bones, +0x20 where, +0x30 turn, place and size of the whole, +0x70 the same for the own hands. Once the bones are worked out and before they go
//! to the chip (exe+0x8b2660, hands exe+0x8b26ac), they are put between the last two steps, by the same share as this picture's camera.
use super::*; use blend::{V3, cross, dot, unit}; use std::sync::{Mutex, OnceLock};
#[derive(Clone, Copy, PartialEq, Debug)] #[repr(C)] pub struct Bone { pub q: [f32; 4], pub ps: [f32; 4] }
impl Bone {
    pub fn sound(&self) -> bool { self.q.iter().chain(&self.ps).all(|x| x.is_finite()) }
    pub fn between(a: &Bone, b: &Bone, t: f32) -> Bone {
        let d: f32 = (0..4).map(|i| a.q[i] * b.q[i]).sum(); let s = if d < 0.0 { -1.0 } else { 1.0 }; let q: [f32; 4] = std::array::from_fn(|i| a.q[i] + (b.q[i] * s - a.q[i]) * t); let l: f32 = q.iter().map(|x| x * x).sum();
        Bone { q: if l > 1e-12 { let k = 1.0 / l.sqrt(); q.map(|x| x * k) } else { b.q }, ps: std::array::from_fn(|i| a.ps[i] + (b.ps[i] - a.ps[i]) * t) }
    }
    /// Turned about the origin of its space.
    fn turned(&self, q: [f32; 4]) -> Bone {
        let u = [q[0], q[1], q[2]]; let p = [self.ps[0], self.ps[1], self.ps[2]]; let v = cross(u, p); let w = cross(u, v); let r = [self.q[0], self.q[1], self.q[2]]; let c = cross(u, r); let e = |i: usize| q[3] * r[i] + u[i] * self.q[3] + c[i];
        Bone { ps: [p[0] + 2.0 * (q[3] * v[0] + w[0]), p[1] + 2.0 * (q[3] * v[1] + w[1]), p[2] + 2.0 * (q[3] * v[2] + w[2]), self.ps[3]], q: [e(0), e(1), e(2), q[3] * self.q[3] - dot(u, r)] }
    }
}
/// Which way a camera looks, as a turn (forward, left, up).
pub fn facing(fwd: V3, up: V3) -> Option<[f32; 4]> {
    let l = cross(up, fwd); if dot(fwd, fwd) < 1e-6 || dot(l, l) < 1e-6 { return None } let f = unit(fwd); let l = unit(l); let m = [f, l, cross(f, l)]; let tr = m[0][0] + m[1][1] + m[2][2]; let mut q = [0f32; 4];
    if tr > 0.0 { q[3] = 0.5 * (1.0 + tr).sqrt(); let k = 0.25 / q[3]; q[0] = (m[1][2] - m[2][1]) * k; q[1] = (m[2][0] - m[0][2]) * k; q[2] = (m[0][1] - m[1][0]) * k; }
    else { let mut i = (m[1][1] > m[0][0]) as usize; if m[2][2] > m[i][i] { i = 2; } let (j, k) = ((i + 1) % 3, (i + 2) % 3); q[i] = 0.5 * (1.0 + m[i][i] - m[j][j] - m[k][k]).sqrt(); let s = 0.25 / q[i]; q[j] = (m[i][j] + m[j][i]) * s; q[k] = (m[i][k] + m[k][i]) * s; q[3] = (m[j][k] - m[k][j]) * s; } Some(q)
}
/// What a picture was built with: the step it shows, how far it is from the one before to that one, and how the game's camera and the picture's look (none: not one's own view).
#[derive(Clone, Copy)] pub struct Shot { pub no: u32, pub step: u32, pub part: f32, pub hands: Option<([f32; 4], [f32; 4])> }
static NOW: Mutex<Option<Shot>> = Mutex::new(None); static OPEN: Mutex<[(usize, Option<Shot>); 6]> = Mutex::new([(0, None); 6]);
/// What the picture with this packet was built with.
pub fn shot(packet: usize) -> Option<Shot> { OPEN.lock().unwrap().iter().find(|x| x.0 == packet).and_then(|x| x.1) }
pub fn taken(s: Shot) { *NOW.lock().unwrap() = Some(s); }
struct Body { who: u32, step: u32, was: u32, fresh: bool, all: [Bone; 2], old: Vec<Bone>, new: Vec<Bone> }
const MOST: usize = 8192;
fn slots(hands: bool) -> &'static [Mutex<Option<Body>>] { static S: [OnceLock<Vec<Mutex<Option<Body>>>>; 2] = [const { OnceLock::new() }; 2]; S[hands as usize].get_or_init(|| (0..MOST).map(|_| Mutex::new(None)).collect()) }
/// Blended, new or cut, without a picture; the same for the hands. `blend` on the live link.
pub static SEEN: [AtomicU32; 6] = [const { AtomicU32::new(0) }; 6];
/// far: further than that in one step is a jump, metres.
fn step(b: &mut Option<Body>, who: u32, all: &mut Bone, bones: &mut [Bone], now: u32, part: f32, far: f32) -> usize {
    if !all.sound() { return 2 } let new = |fresh| Body { who, step: now, was: now, fresh, all: [*all; 2], old: bones.to_vec(), new: bones.to_vec() };
    let Some(s) = b.as_mut().filter(|s| s.who == who && s.new.len() == bones.len()) else { if b.as_ref().is_some_and(|s| (1..=2).contains(&(s.step.wrapping_sub(now) as i32))) { return 2 } let n = new(false); *b = Some(n); return 1 };
    let d = now.wrapping_sub(s.step) as i32; if (-2..0).contains(&d) { return 2 }
    if d != 0 {
        let gone = { let p = |i: usize| all.ps[i] - s.all[1].ps[i]; let m = far * d.max(1) as f32; p(0) * p(0) + p(1) * p(1) + p(2) * p(2) > m * m };
        if !(1..=tick::SPAN).contains(&d) || gone { let n = new(true); *s = n; return 1 } if s.fresh { let n = new(false); *s = n; return 1 }
        s.was = s.step; s.step = now; s.all = [s.all[1], *all]; std::mem::swap(&mut s.old, &mut s.new); s.new.copy_from_slice(bones);
    }
    let span = s.step.wrapping_sub(s.was); if !(1..=tick::SPAN as u32).contains(&span) || s.fresh { return 1 } let t = (span as f32 - 1.0 + part) / span as f32; if !(0.0..1.0).contains(&t) { return 0 }
    *all = Bone::between(&s.all[0], &s.all[1], t); for (i, b) in bones.iter_mut().enumerate() { let (x, y) = (&s.old[i], &s.new[i]); if x != y && x.sound() && y.sound() { *b = Bone::between(x, y, t); } } 0
}
unsafe fn put(acc: usize, list: usize, rec: usize, hands: bool) {
    let slot = *((acc + 0x68) as *const i32) as usize; if slot >= MOST || rec == 0 || blend::ON.load(Relaxed) == 0 { return } let packet = list - 0x10658 - slot * 4; let h = hands as usize * 3;
    let Some((shot, who)) = owner(packet, slot) else { SEEN[h + 2].fetch_add(1, Relaxed); return };
    let (mut n, at) = (*((rec + 0x18) as *const i32) as usize, *((rec + 0x20) as *const usize)); if n == 0 || n > 512 || at < 0x10000 { return } let all = &mut *((rec + 0x30) as *mut Bone); let mut own = *all;
    if hands { let Some((live, _)) = shot.hands else { return }; if !own.sound() { return } own = own.turned([-live[0], -live[1], -live[2], live[3]]); let body = *((packet + 0x658 + slot * 8) as *const usize); if body != 0 && *((body + 0x79) as *const u8) != 0 { n = 1; } }      // then the other bones were made from the first body's, which is blended already
    let r = { let mut b = slots(hands)[slot].lock().unwrap(); step(&mut b, who, &mut own, std::slice::from_raw_parts_mut(at as *mut Bone, n), shot.step, shot.part, 4.0) }; SEEN[h + r].fetch_add(1, Relaxed);
    *all = match shot.hands { Some((_, view)) if hands => own.turned(view), _ => own };
}
type Draw = unsafe extern "system" fn(usize, usize, usize, usize, usize, u32) -> usize;
unsafe extern "system" fn body(acc: usize, list: usize, rec: usize, d: usize, e: usize, f: u32) -> usize { put(acc, list, rec, false); let g: Draw = std::mem::transmute(tick::base() + 0x8b2ac0); g(acc, list, rec, d, e, f) }
unsafe extern "system" fn hand(acc: usize, list: usize, rec: usize, d: usize, e: usize, f: u32) -> usize { put(acc, list, rec, true); let g: Draw = std::mem::transmute(tick::base() + 0x8b2ac0); g(acc, list, rec, d, e, f) }
/// Whose body a slot of a picture's list holds: the game picks one of the body's meshes for every picture, one's own clothes give another from time to time, within a single step too. By the mesh (+8) it was a new body then, for one picture not
/// blended: up to a whole step ahead, one's own figure twitched about once a second (28 Dec 2026). The object's own number stays (Project Tiger, on_pose_owner), taken as the body is entered, with the picture's number before it.
static OWNERS: [[std::sync::atomic::AtomicU64; MOST]; 6] = [const { [const { std::sync::atomic::AtomicU64::new(0) }; MOST] }; 6];
unsafe fn entered(acc: usize, packet: usize) {
    let slot = *((acc + 0x68) as *const i32) as usize; let Some((i, no)) = OPEN.lock().unwrap().iter().enumerate().find_map(|(i, x)| if x.0 == packet { x.1.map(|s| (i, s.no)) } else { None }) else { return };
    let b = tick::base(); let at = *((b + 0x15bdd78) as *const usize) + (*(acc as *const u16) as u32 & 0x1fff).wrapping_mul(*((b + 0x15bdd80) as *const u32)) as usize; let back = *((at + 8) as *const usize) & *((b + 0x15bdd98) as *const i32) as isize as usize;      // the game has just read the same words (exe+0x8b3290)
    let who = *((at - back + 0x68) as *const u32); if slot < MOST && who as usize & (MOST - 1) == slot { OWNERS[i][slot].store(mark(no, who), Relaxed); }
}
fn mark(no: u32, who: u32) -> u64 { (no as u64) << 32 | who as u64 }
fn owner(packet: usize, slot: usize) -> Option<(Shot, u32)> { let (i, s) = OPEN.lock().unwrap().iter().enumerate().find_map(|(i, x)| if x.0 == packet { x.1.map(|s| (i, s)) } else { None })?; let v = OWNERS[i][slot].load(Relaxed); ((v >> 32) as u32 == s.no).then_some((s, v as u32)) }
/// This packet holds the picture built last. Known from the first body entered, and since 26 Dec 2026 before that, from the clock of the surfaces (tick.rs opened): a picture without bodies has effects too.
pub fn open(packet: usize) {
    if let Some(s) = *NOW.lock().unwrap() { let mut o = OPEN.lock().unwrap(); if !o.iter().any(|x| x.0 == packet && x.1.is_some_and(|y| y.no == s.no)) { let i = o.iter().position(|x| x.0 == packet).unwrap_or_else(|| (0..6).min_by_key(|&i| o[i].1.map_or(0, |y| y.no)).unwrap()); o[i] = (packet, Some(s)); } }
}
unsafe extern "system" fn enter(acc: usize, room: usize, packet: usize, own: u8) -> usize {
    open(packet); entered(acc, packet);
    let g: unsafe extern "system" fn(usize, usize, usize, u8) -> usize = std::mem::transmute(tick::base() + 0x8ccc60); g(acc, room, packet, own)
}
pub fn places() -> [(usize, usize, usize); 3] { [(0x8b1cec, 0x8ccc60, enter as *const () as usize), (0x8b2660, 0x8b2ac0, body as *const () as usize), (0x8b26ac, 0x8b2ac0, hand as *const () as usize)] }
#[cfg(test)] mod tests { use super::*;
    #[test] fn a_body_is_the_same_whichever_mesh_was_picked() {
        let at = |x: f32| Bone { q: [0.0, 0.0, 0.0, 1.0], ps: [x, 0.0, 0.0, 1.0] }; let (packet, slot) = (0x7000_0000usize, 94usize); let mut b = None;
        let mut go = |no: u32, now: u32, part: f32, x: f32| { let s = Shot { no, step: now, part, hands: None }; OPEN.lock().unwrap()[5] = (packet, Some(s)); assert!(owner(packet, slot).is_none(), "the number of another picture counts"); OWNERS[5][slot].store(mark(no, 0x1405e), Relaxed);
            let (s, who) = owner(packet, slot).unwrap(); let mut a = at(x); (step(&mut b, who, &mut a, &mut [at(x)], s.step, s.part, 4.0), a.ps[0]) };
        go(1, 10, 0.5, 0.0); assert_eq!(go(2, 11, 0.25, 1.0), (0, 0.25)); assert_eq!(go(3, 11, 0.5, 1.0), (0, 0.5)); assert_eq!(go(4, 11, 0.75, 1.0), (0, 0.75)); assert_eq!(go(5, 12, 0.0, 2.0), (0, 1.0)); OPEN.lock().unwrap()[5] = (0, None);
    }
    #[test] fn steps_and_turns() {
        let at = |x: f32| Bone { q: [0.0, 0.0, 0.0, 1.0], ps: [x, 0.0, 0.0, 1.0] }; let mut b = None; let go = |b: &mut Option<Body>, x: f32, n: u32, part: f32| { let mut a = at(x); let mut v = [at(x), at(2.0 * x)]; let r = step(b, 7, &mut a, &mut v, n, part, 4.0); (r, a.ps[0], v[1].ps[0]) };
        assert_eq!(go(&mut b, 0.0, 10, 0.3), (1, 0.0, 0.0)); assert_eq!(go(&mut b, 1.0, 11, 0.5), (0, 0.5, 1.0)); assert_eq!(go(&mut b, 1.0, 11, 0.75), (0, 0.75, 1.5)); assert_eq!(go(&mut b, 2.0, 12, 0.0), (0, 1.0, 2.0)); assert_eq!(go(&mut b, 1.0, 11, 0.5).0, 2); assert_eq!(go(&mut b, 50.0, 13, 0.5), (1, 50.0, 100.0));
        let q = facing([0.0, 1.0, 0.0], [0.0, 0.0, 1.0]).unwrap(); let p = at(1.0).turned(q); assert!((p.ps[1] - 1.0).abs() < 1e-5 && p.ps[0].abs() < 1e-5); let back = p.turned([-q[0], -q[1], -q[2], q[3]]); assert!((back.ps[0] - 1.0).abs() < 1e-5 && (back.q[3].abs() - 1.0).abs() < 1e-5);
    }
}
