// SPDX-License-Identifier: GPL-2.0-or-later
//! Pictures between the world's steps: the camera (tick.rs has the clock). After Project Tiger's native/src/d1interp.c, Phase 1 and 4 (GPL-2.0-or-later): each picture shows the world between the last two steps, so far as real time has gone into the
//! next one, and one's own view is turned by the mouse movement the world has not taken yet. The game's own camera is never changed, only what the picture's view is built from (exe+0x4e0950).
use super::*; use std::cell::Cell; use std::sync::{Mutex, atomic::AtomicBool};
pub type V3 = [f32; 3];
#[derive(Clone, Copy, PartialEq, Debug)] #[repr(C)] pub struct Pose { pub pos: V3, pub fwd: V3, pub up: V3, pub fov: f32, pub hand: f32, pub dof: V3 }
pub fn dot(a: V3, b: V3) -> f32 { a[0] * b[0] + a[1] * b[1] + a[2] * b[2] }
pub fn cross(a: V3, b: V3) -> V3 { [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]] }
pub fn unit(v: V3) -> V3 { let l = dot(v, v).sqrt(); if l > 1e-6 { v.map(|x| x / l) } else { v } }
fn mix(a: V3, b: V3, t: f32) -> V3 { [0, 1, 2].map(|i| a[i] + (b[i] - a[i]) * t) }
fn about(v: V3, axis: V3, a: f32) -> V3 { let (s, c) = a.sin_cos(); let k = cross(axis, v); let d = dot(axis, v) * (1.0 - c); [0, 1, 2].map(|i| v[i] * c + k[i] * s + axis[i] * d) }
impl Pose {
    unsafe fn read(cam: usize) -> Pose { let v = |o: usize| *((cam + o) as *const V3); let f = |o: usize| *((cam + o) as *const f32); Pose { pos: v(0x46c), fwd: v(0x494), up: v(0x4a0), fov: f(0x4ac), hand: f(0x554), dof: v(0x530) } }
    fn sound(&self) -> bool { self.pos.iter().chain(&self.fwd).chain(&self.up).chain(&self.dof).chain([&self.fov, &self.hand]).all(|x| x.is_finite()) }
    fn square(&mut self) { self.fwd = unit(self.fwd); let k = dot(self.up, self.fwd); self.up = unit([0, 1, 2].map(|i| self.up[i] - self.fwd[i] * k)); }
    /// Turned to the left and up, radians, with the game's limit of 85.5 degrees.
    pub fn turned(mut self, yaw: f32, pitch: f32) -> Pose {
        if yaw.abs() > 1e-6 { let z = [0.0, 0.0, 1.0]; self.fwd = about(self.fwd, z, yaw); self.up = about(self.up, z, yaw); }
        if pitch.abs() > 1e-6 { const MOST: f32 = 1.4922565; let now = self.fwd[2].clamp(-1.0, 1.0).asin(); let d = (now + pitch).clamp(-MOST.max(now.abs()), MOST.max(now.abs())) - now; if d.abs() > 1e-6 { let mut a = cross(self.fwd, [0.0, 0.0, 1.0]); if dot(a, a) < 1e-6 { a = cross(self.fwd, self.up); } let a = unit(a); self.fwd = about(self.fwd, a, d); self.up = about(self.up, a, d); } }
        self.square(); self
    }
    pub fn between(a: &Pose, b: &Pose, t: f32) -> Pose {
        let l = |x: f32, y: f32| x + (y - x) * t; let mut p = Pose { pos: mix(a.pos, b.pos, t), fwd: mix(a.fwd, b.fwd, t), up: mix(a.up, b.up, t), fov: l(a.fov, b.fov), hand: if a.hand > 0.0 && b.hand > 0.0 { l(a.hand, b.hand) } else { b.hand }, dof: mix(a.dof, b.dof, t) };
        if dot(p.fwd, p.fwd) < 1e-6 { p.fwd = b.fwd; } if dot(p.up, p.up) < 1e-6 { p.up = b.up; } p.square(); p
    }
    /// Another camera, a new life, a teleport: nothing in between.
    fn cut(a: &Pose, b: &Pose, span: f32) -> bool {
        let d = [0, 1, 2].map(|i| b.pos[i] - a.pos[i]); let far = dot(d, d); if far > (2.5 * span).powi(2) || span < 2.0 && far > 1.0 && dot(unit(a.fwd), unit(b.fwd)) < 0.0 { return true }
        (b.fov - a.fov).abs() > (if far < 0.25 { 60f32 } else { 20.0 }).to_radians() * span
    }
}
struct Two { old: Pose, new: Pose, runs: u32, snaps: u32, step: u32, span: u32, /* one more pair before anything is blended */ fresh: bool, /* mouse the world took between the two */ hand: [f32; 2] }
static TWO: Mutex<Option<Two>> = Mutex::new(None);
/// What this picture is drawn with: the game's own camera, and ours in its place.
#[derive(Clone, Copy)] struct Serve { live: Pose, ours: Pose }
/// The same for every view of one picture, the mouse moves on meanwhile.
static MADE: Mutex<Option<((i32, u32, u32, u32), Option<Serve>)>> = Mutex::new(None); static COUNT: AtomicU32 = AtomicU32::new(0);
thread_local! { static SERVE: Cell<Option<Serve>> = const { Cell::new(None) }; static OUT: Cell<[usize; 3]> = const { Cell::new([0; 3]) }; }
/// `blend 0/1` on the live link, and the mouse's part `blend 2` (camera only, no mouse ahead).
pub static ON: AtomicU32 = AtomicU32::new(1);
/// Pictures blended, cuts, turned by the mouse, not touched.
pub static SEEN: [AtomicU32; 4] = [const { AtomicU32::new(0) }; 4];
unsafe fn work(cam: usize) -> Option<Serve> {
    let live = Pose::read(cam); if !live.sound() || ON.load(Relaxed) == 0 { return None } let (runs, step, snaps) = tick::runs(); let mut g = TWO.lock().ok()?;
    if tick::still() { *g = None; mouse::flown(); return None }
    let fresh = |hand| Two { old: live, new: live, runs, snaps, step, span: 1, fresh: true, hand };
    match g.as_mut() {
        None => { mouse::flown(); *g = Some(fresh([0.0; 2])); SEEN[1].fetch_add(1, Relaxed); }
        Some(t) if t.runs != runs => { let span = runs.wrapping_sub(t.runs).clamp(1, 8); let hand = mouse::flown();
            if snaps != t.snaps || Pose::cut(&t.new, &live, span as f32) { *t = fresh([0.0; 2]); SEEN[1].fetch_add(1, Relaxed); } else if t.fresh { *t = Two { fresh: false, ..fresh([0.0; 2]) }; }
            else { let mut hand = hand; let p = |x: &Pose| x.fwd[2].clamp(-1.0, 1.0).asin(); let now = p(&live); if now.abs() > 1.47 { let did = now - p(&t.new); if hand[1] * now > 0.0 && hand[1].abs() > did.abs() { hand[1] = did; } } *t = Two { old: t.new, new: live, runs, snaps, step, span, fresh: false, hand }; } }
        _ => {}
    }
    let t = g.as_ref()?; let ahead = tick::clock().map_or(0, |c| c.0.wrapping_sub(t.step) as i32).clamp(0, 2) as f32; let at = ((t.span as f32 - 1.0 + tick::part() + ahead) / t.span as f32).clamp(0.0, 1.0);
    let eyes = *((cam + 0x550) as *const u32); let own = (eyes == 0 || eyes == 2) && live.hand > 0.0; let late = if own && !t.fresh && ON.load(Relaxed) == 1 { mouse::ahead() } else { None };
    let hand = if late.is_some() { t.hand } else { [0.0; 2] }; let mut ours = if at < 1.0 && t.old != t.new { SEEN[0].fetch_add(1, Relaxed); Pose::between(&t.old.turned(hand[0], hand[1]), &t.new, at) } else { live };
    if let Some([y, p]) = late { if y.abs() > 1e-6 || p.abs() > 1e-6 { SEEN[2].fetch_add(1, Relaxed); ours = ours.turned(y, p); } } (ours != live).then_some(Serve { live, ours })
}
// The picture's view asks the camera three things, in this order: how wide, where, and how one's own hands are seen.
unsafe extern "system" fn wide() -> f32 {
    let f: unsafe extern "system" fn() -> f32 = std::mem::transmute(tick::base() + 0x91cd00); let cam = *((tick::base() + 0x2867230) as *const usize); let s = if cam == 0 { None } else { let c = tick::clock().map_or(0, |c| c.0); let part = tick::part(); let key = (*((tick::base() + 0x19db680) as *const i32), tick::runs().0, c, part.to_bits()); let mut m = MADE.lock().unwrap(); if m.is_none_or(|x| x.0 != key) || tick::still() { let s = work(cam); *m = Some((key, s)); let live = Pose::read(cam); let ours = s.map_or(live, |s| s.ours); let eyes = *((cam + 0x550) as *const u32); let own = (eyes == 0 || eyes == 2) && live.hand > 0.0;
        bodies::taken(bodies::Shot { no: COUNT.fetch_add(1, Relaxed) + 1, step: c, part, hands: if own { bodies::facing(live.fwd, live.up).zip(bodies::facing(ours.fwd, ours.up)) } else { None } }); s } else { m.unwrap().1 } }; if s.is_none() { SEEN[3].fetch_add(1, Relaxed); } SERVE.set(s); let v = f(); match s { Some(s) if v == s.live.fov => s.ours.fov, _ => v }
}
unsafe extern "system" fn place(pos: *mut V3, fwd: *mut V3, up: *mut V3) -> u8 {
    let f: unsafe extern "system" fn(*mut V3, *mut V3, *mut V3) -> u8 = std::mem::transmute(tick::base() + 0x91c400); let r = f(pos, fwd, up); if let Some(s) = SERVE.get() { if *pos == s.live.pos && *fwd == s.live.fwd && *up == s.live.up { *pos = s.ours.pos; *fwd = s.ours.fwd; *up = s.ours.up; } } r
}
unsafe extern "system" fn hands(v: usize) {
    let f: unsafe extern "system" fn(usize) = std::mem::transmute(tick::base() + 0x91c600); f(v); let Some(s) = SERVE.take() else { return }; let at = |o: usize| (v + o) as *mut f32; let swap = |o: usize, a: f32, b: f32| { let p = at(o); if *p == a { *p = b; true } else { false } };
    swap(4, s.live.fov, s.ours.fov); if !(s.live.hand > 0.0 && s.ours.hand > 0.0 && swap(8, s.live.hand, s.ours.hand)) { swap(8, s.live.fov, s.ours.fov); } swap(0xc, s.live.dof[1], s.ours.dof[1]); swap(0x10, s.live.dof[2], s.ours.dof[2]); swap(0x14, s.live.dof[0], s.ours.dof[0]);
}
pub fn places() -> [(usize, usize, usize); 3] { [(0x4e0982, 0x91cd00, wide as *const () as usize), (0x4e099a, 0x91c400, place as *const () as usize), (0x4e09a6, 0x91c600, hands as *const () as usize)] }
#[cfg(test)] mod tests { use super::*;
    fn near(a: V3, b: V3) -> bool { (0..3).all(|i| (a[i] - b[i]).abs() < 1e-4) }
    #[test] fn turning_and_blending() {
        let p = Pose { pos: [1.0, 2.0, 3.0], fwd: [1.0, 0.0, 0.0], up: [0.0, 0.0, 1.0], fov: 1.0, hand: 0.8, dof: [0.0; 3] }; let q = p.turned(std::f32::consts::FRAC_PI_2, 0.0); assert!(near(q.fwd, [0.0, 1.0, 0.0]) && near(q.up, [0.0, 0.0, 1.0]));
        let u = p.turned(0.0, 0.5); assert!((u.fwd[2] - 0.5f32.sin()).abs() < 1e-4 && dot(u.fwd, u.up).abs() < 1e-5); assert!(p.turned(0.0, 9.0).fwd[2].asin() < 1.4923);
        let m = Pose::between(&p, &p.turned(0.2, 0.0), 0.5); assert!((m.fwd[1].atan2(m.fwd[0]) - 0.1).abs() < 1e-3); assert!(!Pose::cut(&p, &q, 1.0)); assert!(Pose::cut(&p, &Pose { pos: [9.0, 2.0, 3.0], ..p }, 1.0));
    }
}
