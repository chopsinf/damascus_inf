// SPDX-License-Identifier: GPL-2.0-or-later
//! How even the pace is, in every log and without D1_PROF: a mean of 80 pictures a second says nothing about the one that took 60 ms, and the logs of 30 Dec 2026 could not answer which there were. Every 15 seconds one line EVEN
//! (how many pictures took longer than 17, 25, 33, 50 and 100 ms, and the longest), and for single long pictures a line LONG with who waited for whom and what was made anew in that time. Costs a look at the clock a picture. D1_EVEN=0: off.
use super::*; use std::sync::atomic::{AtomicBool, AtomicU64};
/// Made since the start: surfaces to draw into, textures with memory of their own, cubes and volumes. Counted in vk.rs.
pub static MADE: [AtomicU64; 3] = [const { AtomicU64::new(0) }; 3];
const LIMITS: [u32; 5] = [17, 25, 33, 50, 100];
static OVER: [AtomicU32; 6] = [const { AtomicU32::new(0) }; 6];      // how many went over each of them; the last: all pictures
static WORST: AtomicU32 = AtomicU32::new(0); static USUAL: AtomicU32 = AtomicU32::new(0);      // microseconds
/// Is a match or the like running? Set by `told`, so that no picture has to ask.
static PLAYS: AtomicBool = AtomicBool::new(false); static TOLD: AtomicU32 = AtomicU32::new(0);
fn on() -> bool { static ON: std::sync::OnceLock<bool> = std::sync::OnceLock::new(); *ON.get_or_init(|| env("D1_EVEN").is_none_or(|x| x != "0") && env("D1_NO_RENDER").is_none()) }
/// The next usual length: a sixteenth of the way to this one, which counts as twice the usual at most, so that one freeze does not hide the next.
fn follow(usual: u32, us: u32) -> u32 { if usual == 0 { return us.max(1) } let us = us.min(usual.saturating_mul(2)); (usual - usual / 16 + us / 16).max(1) }
/// Long enough for a line of its own: over 25 ms and two and a half times the usual.
fn long(usual: u32, us: u32) -> bool { us > 25_000 && us as u64 * 2 > usual as u64 * 5 }
/// The game hands over a picture (late.rs `beat`).
pub fn beat() {
    if !on() { return } static T: std::sync::OnceLock<std::time::Instant> = std::sync::OnceLock::new(); static LAST: AtomicU64 = AtomicU64::new(0); static WAS: [AtomicU64; 5] = [const { AtomicU64::new(0) }; 5];
    let now = T.get_or_init(std::time::Instant::now).elapsed().as_micros() as u64 + 1; let last = LAST.swap(now, Relaxed); let is = [pm4::GAME_WAITS.load(Relaxed), pm4::WE_WAIT.load(Relaxed), MADE[0].load(Relaxed), MADE[1].load(Relaxed), MADE[2].load(Relaxed)];
    let d: [u64; 5] = std::array::from_fn(|i| is[i].saturating_sub(WAS[i].swap(is[i], Relaxed)));      // D1_PROF sets the first two back to 0 now and then
    if last == 0 || !PLAYS.load(Relaxed) { return } let us = now.saturating_sub(last).min(60_000_000) as u32; let usual = USUAL.load(Relaxed); USUAL.store(follow(usual, us), Relaxed);
    OVER[5].fetch_add(1, Relaxed); for (o, l) in OVER.iter().zip(LIMITS) { if us > l * 1000 { o.fetch_add(1, Relaxed); } } WORST.fetch_max(us, Relaxed);
    if usual > 0 && long(usual, us) && TOLD.fetch_add(1, Relaxed) < 40 { l!("LONG picture: {:.0} ms, usually {:.1}; the game waited {:.0} ms for the drawing, the drawing {:.0} ms for the game; made {} surfaces, {} textures, {} cubes", us as f64 / 1e3, usual as f64 / 1e3, d[0] as f64 / 1e3, d[1] as f64 / 1e3, d[2], d[3], d[4]); }
}
/// Every 15 seconds (report.rs): the line, and everything begins anew; 40 lines LONG at most until then.
pub fn told() {
    if !on() { return } let n: [u32; 6] = std::array::from_fn(|i| OVER[i].swap(0, Relaxed)); let worst = WORST.swap(0, Relaxed); TOLD.store(0, Relaxed); static WAS: [AtomicU64; 3] = [const { AtomicU64::new(0) }; 3]; let m: [u64; 3] = std::array::from_fn(|i| { let x = MADE[i].load(Relaxed); x - WAS[i].swap(x, Relaxed).min(x) });
    if n[5] > 0 { l!("EVEN of {} pictures over 17 ms {}, 25 ms {}, 33 ms {}, 50 ms {}, 100 ms {}; the longest {:.0} ms; made {} surfaces, {} textures, {} cubes", n[5], n[0], n[1], n[2], n[3], n[4], worst as f64 / 1e3, m[0], m[1], m[2]); }
    PLAYS.store(gamelog::latest().starts_with("activity:in_world"), Relaxed);
}
#[cfg(test)] mod tests { use super::*;
    #[test] fn a_freeze_stands_out_and_the_next_one_too() {
        let mut u = 0; for _ in 0..200 { u = follow(u, 8_300); } assert!((7_800..8_800).contains(&u), "{u}"); assert!(long(u, 40_000) && !long(u, 24_000) && !long(20_000, 45_000));
        u = follow(u, 400_000); assert!(long(u, 40_000)); for _ in 0..200 { u = follow(u, 16_600); } assert!((15_500..17_000).contains(&u), "{u}"); assert_eq!(follow(0, 0), 1);
    } }
