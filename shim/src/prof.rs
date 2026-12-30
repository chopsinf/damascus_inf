// SPDX-License-Identifier: GPL-2.0-or-later
//! D1_PROF=1: where the time goes, printed every 60 frames. Times of nested parts are taken out of the outer one.
use super::*; use std::cell::RefCell; use std::sync::atomic::AtomicU64;
pub const NAMES: [&str; 16] = ["packets", "wait for the GPU", "draw: other", "shaders", "textures: other", "texture hash", "texture upload", "indices", "record", "copy", "present", "constants", "memory import", "geometry watch", "texture creation", "clean-up"];
static T: [AtomicU64; 16] = [const { AtomicU64::new(0) }; 16]; static N: [AtomicU64; 16] = [const { AtomicU64::new(0) }; 16];
/// The processor's counter: Windows' clock costs several times as much, and it is read a hundred thousand times a step (Project Tiger found the same). `T` counts in its ticks.
fn tick() -> u64 { unsafe { std::arch::x86_64::_rdtsc() } }
/// The stopwatch itself takes time: some ten starts and stops a draw, 7,000 draws a step. So the parts of a draw are only timed in one step of eight (FULL); in the others all of it counts as "packets", and the whole of a step stays right.
/// `gauge 0/1` on the live link: in every step, as before (0), or one of eight; D1_PROF=2: always in every step.
static FULL: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(true); pub static WATCH: AtomicU32 = AtomicU32::new(1);
/// What the steps timed in full came to: ticks, counts, and how many steps.
static FT: [AtomicU64; 16] = [const { AtomicU64::new(0) }; 16]; static FS: AtomicU64 = AtomicU64::new(0);
fn always() -> bool { static A: std::sync::OnceLock<bool> = std::sync::OnceLock::new(); *A.get_or_init(|| env("D1_PROF").is_some_and(|x| x == "2")) || WATCH.load(Relaxed) == 0 }
/// Nanoseconds in a tick, measured since the first call.
fn nano() -> f64 { static A: std::sync::OnceLock<(std::time::Instant, u64)> = std::sync::OnceLock::new(); let (t, n) = *A.get_or_init(|| (std::time::Instant::now(), tick())); let d = t.elapsed().as_nanos() as f64; if d < 1e8 { 0.3 } else { d / (tick() - n) as f64 } }
thread_local! { static STACK: RefCell<Vec<(usize, u64, u64)>> = const { RefCell::new(Vec::new()) } }
static ON: AtomicUsize = AtomicUsize::new(2);
pub fn on() -> bool { match ON.load(Relaxed) { 2 => { let v = env("D1_PROF").is_some(); ON.store(v as usize, Relaxed); v } v => v == 1 } }
/// Why the GPU had to be waited for: counted, and named every 60 frames.
static WHY: std::sync::Mutex<std::collections::BTreeMap<String, u32>> = std::sync::Mutex::new(std::collections::BTreeMap::new());
pub fn why(f: impl FnOnce() -> String) { if on() { *WHY.lock().unwrap().entry(f()).or_insert(0) += 1; } }
/// What is hashed in full, by bytes: the heaviest are named every 60 frames.
static WEIGHT: std::sync::Mutex<std::collections::BTreeMap<String, (u32, usize)>> = std::sync::Mutex::new(std::collections::BTreeMap::new());
pub fn weigh(f: impl FnOnce() -> String, n: usize) { if on() && FULL.load(Relaxed) { let mut w = WEIGHT.lock().unwrap(); let e = w.entry(f()).or_insert((0, 0)); e.0 += 1; e.1 += n; } }
/// Finer than the scopes, for looking at one draw's steps: `let _s = prof::spot(n)`. Told every 60 frames as time and count a step.
static SPOTS: [(AtomicU64, AtomicU64); 17] = [const { (AtomicU64::new(0), AtomicU64::new(0)) }; 17];
pub struct Spot(usize, u64); impl Drop for Spot { fn drop(&mut self) { if self.1 != 0 { SPOTS[self.0].0.fetch_add(tick().saturating_sub(self.1), Relaxed); SPOTS[self.0].1.fetch_add(1, Relaxed); } } }
/// D1_PROF=2 only: two dozen readings a draw are not free.
pub fn spot(i: usize) -> Spot { static ON2: std::sync::OnceLock<bool> = std::sync::OnceLock::new(); Spot(i, if *ON2.get_or_init(|| env("D1_PROF").is_some_and(|x| x == "2")) { tick() } else { 0 }) }
/// The same with D1_PROF=1 too, for what happens a few times a picture.
pub fn few(i: usize) -> Spot { Spot(i, if on() { tick() } else { 0 }) }
const SPOT: [&str; 17] = ["targets", "shaders", "import", "pictures and samplers", "pipeline", "set known", "set made", "constants", "attachments", "after the draw", "drawn surfaces read", "whole draw", "waited for unpacked textures", "pass times read (stopwatch only)", "register images written", "register images read", "waited for the window's picture"];
pub struct Scope(bool);
pub fn scope(i: usize) -> Scope { let o = on() && (matches!(i, 0 | 1 | 6 | 9 | 10 | 12.. ) || FULL.load(Relaxed)); if o { STACK.with(|s| s.borrow_mut().push((i, tick(), 0))); } Scope(o) }
impl Drop for Scope { fn drop(&mut self) { if self.0 { STACK.with(|s| { let mut s = s.borrow_mut(); let (i, t, inner) = s.pop().unwrap(); let d = tick().saturating_sub(t); T[i].fetch_add(d.saturating_sub(inner), Relaxed); if FULL.load(Relaxed) { N[i].fetch_add(1, Relaxed); } if let Some(p) = s.last_mut() { p.2 += d; } }); } } }
/// Shown steps and skipped ones apart: steps, time from one to the next, the drawing thread's work, its waiting for the chip and for the game (microseconds).
static STEP: [[AtomicU64; 5]; 2] = [const { [const { AtomicU64::new(0) }; 5] }; 2];
pub fn step(skipped: bool) {
    if !on() { return } static H: std::sync::Mutex<Option<(std::time::Instant, [u64; 16], u64)>> = std::sync::Mutex::new(None); let mut h = H.lock().unwrap(); let now: [u64; 16] = std::array::from_fn(|i| T[i].load(Relaxed)); let t = std::time::Instant::now(); let game = pm4::WE_WAIT.load(Relaxed);
    if let Some((a, old, g)) = h.as_ref() { if now.iter().zip(old).all(|(n, o)| n >= o) { let us = |i: usize| ((now[i] - old[i]) as f64 * nano() / 1e3) as u64; let s = &STEP[skipped as usize]; s[0].fetch_add(1, Relaxed); s[1].fetch_add(t.duration_since(*a).as_micros() as u64, Relaxed); s[2].fetch_add((0..16).filter(|i| *i != 1).map(us).sum(), Relaxed); s[3].fetch_add(us(1), Relaxed); s[4].fetch_add(game.saturating_sub(*g), Relaxed); } }
    if FULL.load(Relaxed) { if let Some((_, old, _)) = h.as_ref() { for i in 0..16 { FT[i].fetch_add(now[i].saturating_sub(old[i]), Relaxed); } FS.fetch_add(1, Relaxed); } }
    static K: AtomicU64 = AtomicU64::new(0); FULL.store(always() || K.fetch_add(1, Relaxed) % 8 == 0, Relaxed); *h = Some((t, now, game));
}
pub fn frame(k: u64) {
    // A frame that took over 50 ms is named with what took it (more than 3 ms).
    if on() { static H: std::sync::Mutex<Option<(std::time::Instant, [u64; 16], u64)>> = std::sync::Mutex::new(None); let k0 = nano(); let now: [u64; 16] = std::array::from_fn(|i| (T[i].load(Relaxed) as f64 * k0) as u64); let t = std::time::Instant::now(); let mut h = H.lock().unwrap();
        if let Some((a, old, n)) = h.as_ref() { let ms = t.duration_since(*a).as_secs_f64() * 1e3; if ms > 50.0 && *n + 1 == k { let mut o = format!("HITCH frame {k}: {ms:.0} ms |"); for i in 0..16 { let d = now[i].wrapping_sub(old[i]); if now[i] >= old[i] && d > 3_000_000 { let _ = write!(o, " {} {:.0} ms |", NAMES[i], d as f64 / 1e6); } } l!("{o}"); } } *h = Some((t, now, k)); }

    if !on() || k % 60 != 0 { return }
    l!("PROF line: a step the game waited {:.1} ms for the drawing thread, the drawing thread {:.1} ms for the game; a portion was done {:.0} ms after it was handed over at the latest; {:.1} portions a step handed over early; behind by 0, 0.5, 1 .. steps: {}; it ran on cores {}", pm4::GAME_WAITS.swap(0, Relaxed) as f64 / 6e4, pm4::WE_WAIT.swap(0, Relaxed) as f64 / 6e4, vk::LAG.swap(0, Relaxed) as f64 / 1e3, vk::EAGERLY.swap(0, Relaxed) as f64 / 60.0, pace::spread(), cores::seen());
    { let n = vk::WAITS.1.swap(0, Relaxed).max(1); l!("PROF delay: from the aim to the finished picture: {}; {:.0} ms of it after the last portion; piled up {} times", mouse::delays(), vk::WAITS.0.swap(0, Relaxed) as f64 / n as f64 / 1e3, vk::PILED.swap(0, Relaxed)); }
    { let g = |i: usize| mem::SPENT[i].swap(0, Relaxed) as f64; let (n, k, t, m, h) = (g(0), g(1), g(2), g(3), g(4)); l!("PROF memory a step: the game asked {:.1} times, {:.2} ms, the longest one {:.1} ms; emptied by itself {:.0} KB, by the helper {:.0} KB", n / 60.0, t / 6e4, m / 1e3, k / 60.0, h / 60.0); }
    { let mut o = String::from("PROF apart:"); for (i, w) in ["shown", "skipped"].into_iter().enumerate() { let v: Vec<f64> = STEP[i].iter().map(|x| x.swap(0, Relaxed) as f64).collect(); let c = vk::BUSY2[i].swap(0, Relaxed) as f64; if v[0] > 0.0 { let g = |x: f64| x / v[0] / 1e3; let _ = write!(o, " {w} x{:.0}: {:.1} ms, drawing thread {:.1}, waits for the chip {:.1}, for the game {:.1}, chip busy {:.1} |", v[0], g(v[1]), g(v[2]), g(v[3]), g(v[4]), g(c)); } } let f = |i: usize| mem::SHELVED[i].swap(0, Relaxed); l!("{o} {} left out | memory given back {}, taken again {}, freed with a wait {} | indices read in place {} | narrow stops {} | handed over {}, back {}", vk::SPARED.swap(0, Relaxed), f(0), f(1), f(2), vk::STRAIGHT.swap(0, Relaxed), vk::NARROWED.swap(0, Relaxed), vk::HANDED[0].swap(0, Relaxed), vk::HANDED[1].swap(0, Relaxed)); } { let n = |i: usize| vk::LENT[i].swap(0, Relaxed); let (a, b, c) = (n(0), n(1), n(2)); if a + b + c > 0 { l!("PROF lent: copies left out {a}, needed after all {b}, depth read in place {c}"); } }
    { let n = |x: &AtomicU32| x.swap(0, Relaxed) as f64 / 60.0; l!("PROF looked up less: {:.0} programs as at the draw before, {:.1} portions without a draw not asked about | {}", n(&vk::SHORT), n(&vk::keep::SPARED), vk::checks()); }
    { let n = |i: usize| vk::DEEP[i].swap(0, Relaxed); l!("PROF constants behind buffers: {} dwords past an end, {} pieces of buffers not wholly there, {} dwords not there", n(0), n(1), n(2)); }
    { let mut o = String::from("PROF steps of a draw:"); for i in 0..17 { let (t, n) = (SPOTS[i].0.swap(0, Relaxed) as f64 * nano() / 6e7, SPOTS[i].1.swap(0, Relaxed) / 60); if n > 0 { let _ = write!(o, " {} {t:.2} ms x{n} |", SPOT[i]); } } l!("{o}"); { let a = |i: usize| vk::ANSWERS[i].swap(0, Relaxed) as f64 / 60.0; l!("PROF pictures of draws: asked for {:.0} a step, looked up {:.0}, answers taken away within a frame {:.1} times; {:.0} sets of an earlier draw", a(0), a(1), a(2), a(3)); } l!("PROF draws with the pictures of the one before: {} a step; {:.1} lights marked in the painting pass; {:.1} clears put off, {:.1} made after all; {:.1} cut-out pieces in the painting pass, {:.1} textures filled ahead", vk::ALIKES.swap(0, Relaxed) / 60, vk::MARKED.swap(0, Relaxed) as f64 / 60.0, vk::OWED.swap(0, Relaxed) as f64 / 60.0, vk::PAID.swap(0, Relaxed) as f64 / 60.0, vk::PLANTED.swap(0, Relaxed) as f64 / 60.0, vk::UPS.swap(0, Relaxed) as f64 / 60.0); }
    { use scribe::*; let g = |x: &AtomicU64, d: f64| x.swap(0, Relaxed) as f64 / d; l!("PROF second thread: worked {:.1} ms a step, waited for {:.2} ms a step; {:.1} thousand settings made, {:.1} left out; {:.1} thousand blocks of constants used again", g(&WORKED, 6e4), g(&WAITED, 6e4), g(&SET, 6e4), g(&SAME, 6e4), vk::AGAIN.swap(0, Relaxed) as f64 / 6e4); }
    let full = FS.swap(0, Relaxed).max(1) as f64; /* steps timed in full */
    { let w = std::mem::take(&mut *WEIGHT.lock().unwrap()); let all: usize = w.values().map(|x| x.1).sum(); let single: usize = w.iter().filter(|x| x.0.starts_with("single")).map(|x| x.1.1).sum(); let mut v: Vec<_> = w.into_iter().collect(); v.sort_by_key(|x| std::cmp::Reverse(x.1.1)); l!("PROF hashed {:.1} MB a frame, {:.1} of it single, {} textures: {}", all as f64 / 1e6 / full, single as f64 / 1e6 / full, v.len(), v.iter().take(6).map(|x| format!("{} x{} {:.1} MB", x.0, x.1.0, x.1.1 as f64 / 1e6)).collect::<Vec<_>>().join(" | ")); }
    { let w = std::mem::take(&mut *WHY.lock().unwrap()); if !w.is_empty() { l!("PROF stops in 60 frames: {w:?}"); } } static L: std::sync::Mutex<Option<std::time::Instant>> = std::sync::Mutex::new(None); let mut l = L.lock().unwrap(); let now = std::time::Instant::now();
    if let Some(b) = *l { let s = now.duration_since(b).as_secs_f64(); static WAS: AtomicU64 = AtomicU64::new(0); let shown = vk::SHOWN.load(Relaxed); let drawn = shown - WAS.swap(shown, Relaxed).min(shown); let mut o = format!("PROF frame {k}: {:.1} shown a second, {:.1} steps, {:.1} ms a step |", drawn as f64 / s, 60.0 / s, s * 1000.0 / 60.0); for i in 0..16 { let (t, n) = (FT[i].swap(0, Relaxed) as f64 * nano() / 1e6 / full, (N[i].swap(0, Relaxed) as f64 / full) as u64); if t > 0.05 { let _ = write!(o, " {} {t:.1} ms x{n} |", NAMES[i]); } } l!("{o}"); } *l = Some(now);
}
