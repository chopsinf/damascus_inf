// SPDX-License-Identifier: GPL-2.0-or-later
//! How even the pace is, in every log and without D1_PROF: a mean of 80 pictures a second says nothing about the one that took 60 ms, and the logs of 30 Dec 2026 could not answer which there were. Every 15 seconds one line EVEN
//! (how many pictures took longer than 17, 25, 33, 50 and 100 ms, and the longest), and for single long pictures a line LONG with who waited for whom and what was made anew in that time. Costs a look at the clock a picture. D1_EVEN=0: off.
use super::*; use std::sync::atomic::{AtomicBool, AtomicU64};
/// Made since the start: surfaces to draw into, textures with memory of their own, cubes and volumes. Counted in vk.rs.
pub static MADE: [AtomicU64; 3] = [const { AtomicU64::new(0) }; 3];
/// Microseconds the game waited for the drawing, the drawing for the game, and the chip was busy, since the start. Of our own: the counters of prof.rs begin anew with every line of D1_PROF, and with it on this file's line said 2.5 ms for a chip that needed 57 (30 Dec 2026).
pub static SPENT: [AtomicU64; 3] = [const { AtomicU64::new(0) }; 3];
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
    let now = T.get_or_init(std::time::Instant::now).elapsed().as_micros() as u64 + 1; let last = LAST.swap(now, Relaxed); let is = [SPENT[0].load(Relaxed), SPENT[1].load(Relaxed), MADE[0].load(Relaxed), MADE[1].load(Relaxed), MADE[2].load(Relaxed)];
    let d: [u64; 5] = std::array::from_fn(|i| is[i].saturating_sub(WAS[i].swap(is[i], Relaxed)));
    if last == 0 || !PLAYS.load(Relaxed) { return } let us = now.saturating_sub(last).min(60_000_000) as u32; let usual = USUAL.load(Relaxed); USUAL.store(follow(usual, us), Relaxed);
    OVER[5].fetch_add(1, Relaxed); for (o, l) in OVER.iter().zip(LIMITS) { if us > l * 1000 { o.fetch_add(1, Relaxed); } } WORST.fetch_max(us, Relaxed);
    if usual > 0 && long(usual, us) && TOLD.fetch_add(1, Relaxed) < 40 { l!("LONG picture: {:.0} ms, usually {:.1}; the game waited {:.0} ms for the drawing, the drawing {:.0} ms for the game; made {} surfaces, {} textures, {} cubes", us as f64 / 1e3, usual as f64 / 1e3, d[0] as f64 / 1e3, d[1] as f64 / 1e3, d[2], d[3], d[4]); }
}
static BEGUN: [AtomicU64; 3] = [const { AtomicU64::new(0) }; 3];
/// Graphics memory of this program and what Windows allows it now, in MB, from the card where we use the most; (0, 0): not known.
unsafe fn card() -> (u64, u64) {
    static ALL: std::sync::OnceLock<Vec<usize>> = std::sync::OnceLock::new(); let vt = |o: usize, i: usize| *(*(o as *const *const usize)).add(i);
    let all = ALL.get_or_init(|| { let mut v = vec![]; let m = LoadLibraryExW(w("dxgi.dll").as_ptr(), std::ptr::null_mut(), 0x800); if m.is_null() { return v } let f = GetProcAddress(m, c"CreateDXGIFactory1".as_ptr()); if f.is_null() { return v }
        const FACTORY: [u8; 16] = [0x78, 0xae, 0x0a, 0x77, 0x6f, 0xf2, 0xba, 0x4d, 0xa8, 0x29, 0x25, 0x3c, 0x83, 0xd1, 0xb3, 0x87]; const ADAPTER3: [u8; 16] = [0xa4, 0x67, 0x59, 0x64, 0x92, 0x13, 0x10, 0x43, 0xa7, 0x98, 0x80, 0x53, 0xce, 0x3e, 0x93, 0xfd];
        let make: unsafe extern "system" fn(*const [u8; 16], *mut usize) -> i32 = std::mem::transmute(f); let mut o = 0usize; if make(&FACTORY, &mut o) < 0 || o == 0 { return v } let next: unsafe extern "system" fn(usize, u32, *mut usize) -> i32 = std::mem::transmute(vt(o, 12));
        for i in 0..8 { let mut a = 0usize; if next(o, i, &mut a) < 0 || a == 0 { break } let ask: unsafe extern "system" fn(usize, *const [u8; 16], *mut usize) -> i32 = std::mem::transmute(vt(a, 0)); let mut b = 0usize; if ask(a, &ADAPTER3, &mut b) >= 0 && b != 0 { v.push(b); } } v });      // kept until the end of the program
    all.iter().filter_map(|&a| { let info: unsafe extern "system" fn(usize, u32, u32, *mut [u64; 4]) -> i32 = std::mem::transmute(vt(a, 14)); let mut x = [0u64; 4]; (info(a, 0, 0, &mut x) >= 0).then_some((x[1] >> 20, small(x[0] >> 20, SMALL.load(Relaxed)))) }).max().unwrap_or((0, 0))
}
/// Used and allowed, looked at every two seconds, for the store of textures (vk.rs `tidy`). In MB; allowed 0: not known.
pub static CARD: [AtomicU64; 2] = [const { AtomicU64::new(0) }; 2];
/// A test: this PC's card counts as one of so many MB (D1_TEST_CARD=4096; 0: as it is), for all three that go by its size: the store of textures (vk.rs `room`), what Windows allows, and from where on images are refused.
pub static SMALL: AtomicU64 = AtomicU64::new(0);
/// Of 6144 MB Windows allowed 5263 (a GTX 1060, 30 Dec 2026): six sevenths.
fn small(share: u64, size: u64) -> u64 { if size == 0 || share == 0 { share } else { share.min(size * 6 / 7) } }
/// What that leaves for images, once buffers and the driver's own have theirs. 0 would be no limit.
fn leaves(share: u64, used: u64, images: u64) -> u64 { share.saturating_sub(used.saturating_sub(images)).max(1) }
/// For a lost card (vk.rs `clerk`): how full it is.
pub fn full() -> String { let (u, s) = unsafe { card() }; if s == 0 { return "card memory not known".into() } format!("card memory {u} of {s} MB allowed") }
/// The longest the chip has worked at one portion since the last line, microseconds. Windows takes the card away at two seconds.
pub static LONGEST: AtomicU64 = AtomicU64::new(0);
/// Once a minute, in every copy with a picture: how full the card is (from DXGI, the same numbers as VK_EXT_memory_budget, and they are still there after a loss), the most so far, and the longest portion.
pub fn minute() { static ONCE: std::sync::Once = std::sync::Once::new(); ONCE.call_once(|| { std::thread::spawn(|| { let mut most = 0; loop { for _ in 0..12 { std::thread::sleep(std::time::Duration::from_secs(5)); most = unsafe { card() }.0.max(most); } l!("EVEN card: {}, most so far {most}; images {} MB, of that textures {} and {} free in our pieces; longest portion {:.0} ms", full(), pool::USED.load(Relaxed) >> 20, vk::STORED.load(Relaxed) >> 20, vk::IDLE.load(Relaxed) >> 20, LONGEST.swap(0, Relaxed) as f64 / 1e3); } }); }); }
pub fn watch(follow: bool) { static ONCE: std::sync::Once = std::sync::Once::new(); ONCE.call_once(|| { std::thread::spawn(move || loop { let images = pool::USED.load(Relaxed) >> 20; let (u, s) = unsafe { card() }; if follow { CARD[0].store(u, Relaxed); CARD[1].store(s, Relaxed); } if s == 0 { return } if SMALL.load(Relaxed) != 0 { pool::LIMIT.store(leaves(s, u, images) << 20, Relaxed); } std::thread::sleep(std::time::Duration::from_secs(2)); }); }); }
/// Every 15 seconds (report.rs): the line, and everything begins anew; 40 lines LONG at most until then.
pub fn told() {
    if !on() { return } let n: [u32; 6] = std::array::from_fn(|i| OVER[i].swap(0, Relaxed)); let worst = WORST.swap(0, Relaxed); TOLD.store(0, Relaxed); static WAS: [AtomicU64; 3] = [const { AtomicU64::new(0) }; 3]; let m: [u64; 3] = std::array::from_fn(|i| { let x = MADE[i].load(Relaxed); x - WAS[i].swap(x, Relaxed).min(x) });
    static HAD: [AtomicU64; 3] = [const { AtomicU64::new(0) }; 3]; let w: [f64; 3] = std::array::from_fn(|i| { let x = SPENT[i].load(Relaxed); x.saturating_sub(HAD[i].swap(x, Relaxed)) as f64 / 1e3 / kmd::frames().saturating_sub(BEGUN[i].swap(kmd::frames(), Relaxed)).max(1) as f64 });
    // Who sets the pace, a picture: the chip when it is busy nearly all the time, the game when the drawing waits for it, else the drawing thread. And does the graphics card still hold everything? Over its share Windows moves some of it out to the PC's memory, and drawing gets slower for good.
    if n[5] > 0 { let (used, share) = unsafe { card() }; l!("EVEN a picture: the game waited {:.1} ms for the drawing, the drawing {:.1} ms for the game, the chip was busy {:.1} ms; graphics memory {used} of {share} MB", w[0], w[1], w[2]); }
    if n[5] > 0 { l!("EVEN memory: {}", pool::told()); }
    if n[5] > 0 { l!("EVEN of {} pictures over 17 ms {}, 25 ms {}, 33 ms {}, 50 ms {}, 100 ms {}; the longest {:.0} ms; made {} surfaces, {} textures, {} cubes", n[5], n[0], n[1], n[2], n[3], n[4], worst as f64 / 1e3, m[0], m[1], m[2]); }
    PLAYS.store(gamelog::latest().starts_with("activity:in_world"), Relaxed);
}
#[cfg(test)] mod tests { use super::*;
    #[test] fn a_card_made_small_for_a_test() { assert_eq!(small(5263, 0), 5263); assert_eq!(small(5263, 4096), 3510); assert_eq!(small(3000, 4096), 3000); assert_eq!(small(0, 4096), 0); assert_eq!(leaves(3510, 5000, 3200), 1710); assert_eq!(leaves(3510, 9000, 3200), 1); }
    #[test] fn a_freeze_stands_out_and_the_next_one_too() {
        let mut u = 0; for _ in 0..200 { u = follow(u, 8_300); } assert!((7_800..8_800).contains(&u), "{u}"); assert!(long(u, 40_000) && !long(u, 24_000) && !long(20_000, 45_000));
        u = follow(u, 400_000); assert!(long(u, 40_000)); for _ in 0..200 { u = follow(u, 16_600); } assert!((15_500..17_000).contains(&u), "{u}"); assert_eq!(follow(0, 0), 1);
    } }
