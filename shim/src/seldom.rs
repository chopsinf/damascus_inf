//! Copies without a picture made every picture all the same: 800 draws a step, what can be seen, the menus, the particles, and then all of it was read and thrown away here (27 Dec 2026).
//! The engine has a way of its own for a step nobody will see: when it has to hurry it makes several steps for one picture, and those before the last get a packet marked "not to be drawn" (packet +0x1fc48, exe+0x8a947a). All phases that
//! build or draw a picture ask for that mark (exe+0x8055c0, 0x805640, 0x8056e0, 0x805760, 0x805810 and the seven from 0x805280 on) and go past. The world's own phases ask the record of the step instead (+0x2b), which stays as it is:
//! movement, hits, camera and network go on by it. So here only one packet in N is to be drawn. The menus' and the HUD's job runs with the drawn ones only, hence in matches alone, and not one in hundreds.
//! D1_PICTURES=N (off without it); `pictures N` on the live link changes it in the running game (1: every one).
use super::*; use std::sync::atomic::AtomicBool;
static ONE_IN: AtomicU32 = AtomicU32::new(1); static READY: AtomicBool = AtomicBool::new(false); static THIN: AtomicBool = AtomicBool::new(false); pub static COUNT: [AtomicU32; 2] = [const { AtomicU32::new(0) }; 2];
/// While pictures are left out the steps count as frames, not the pictures: presses, the bots' hand and all waits go by that number.
pub fn counting() -> bool { THIN.load(Relaxed) }
/// So long after a match was entered everything is still drawn, seconds: loading and the line-up's film.
const CALM: f32 = 20.0;
/// In orbit and while a match is looked for as well (28 Dec 2026, D1_CHEAP "orbit"): there a copy only waits, and nine tenths of what it did were pictures. After the presses that take the cards away (D1_PRESS, five seconds).
const ORBIT: f32 = 10.0;
/// D1_CHEAP "calm": only so long after a match was entered; "loads": on the way there one picture in so many. Eleven copies on a Mac mini load at the same moment and then stand in the line-up together: that, not the fight, was what filled it (28 Dec 2026: five bots took 220 % of a core in those twenty seconds and 104 in the fight).
const SHORT: f32 = 2.0; const ROAD: u32 = 5;
fn wanted() -> u32 {
    let n = ONE_IN.load(Relaxed); if n <= 1 { return 1 } static IN: std::sync::Mutex<(u8, Option<std::time::Instant>)> = std::sync::Mutex::new((0, None)); let mut l = IN.lock().unwrap(); let at = gamelog::latest();
    let (k, calm) = if at.starts_with("activity:in_world") { (1, if cheap::on("calm") { SHORT } else { CALM }) } else if cheap::on("loads") && (at.starts_with("activity:") || at.starts_with("setup:activity_world") || at.starts_with("setup:orbit_outro")) { *l = (0, None); return n.min(ROAD) } else if (at.starts_with("setup:orbit ") || at.starts_with("setup:matchmaking ")) && cheap::on("orbit") { (2, ORBIT) } else { *l = (0, None); return 1 };
    if l.0 != k { *l = (k, None); } if l.1.get_or_insert_with(std::time::Instant::now).elapsed().as_secs_f32() < calm { 1 } else { n }
}
/// A picture that is drawn between steps that are not: the next steps went on without it, took things away and gave their places to others, and on a full processor the jobs of the picture came too late and met them (11 bots on an M1, 28 Dec 2026: two of 22 crashed, exe+0x8d17ee and
/// +0x847916, each time on the number of a freed place, 0xfefe....). With every picture drawn the game waits for the one before by itself. So the step after a drawn picture waits until that is shown, half a second at most. D1_AWAIT=0: as before.
static SHOWN: AtomicU32 = AtomicU32::new(0); static AFTER: AtomicU32 = AtomicU32::new(u32::MAX); /* waits, milliseconds in all, the longest, given up */ static AWAIT: [AtomicU32; 4] = [const { AtomicU32::new(0) }; 4];
pub fn shown() { SHOWN.fetch_add(1, std::sync::atomic::Ordering::SeqCst); }
/// From drawing every picture to drawing few: several may be under way, and nobody counted them. No new one begins while this waits, so they are through when none has been shown for a while; half a second at most.
fn drain() {
    let ord = std::sync::atomic::Ordering::SeqCst; let t = std::time::Instant::now(); let (mut n, mut at) = (SHOWN.load(ord), t);
    while at.elapsed().as_millis() < 120 && t.elapsed().as_millis() < 500 { std::thread::sleep(std::time::Duration::from_millis(2)); let x = SHOWN.load(ord); if x != n { n = x; at = std::time::Instant::now(); } } DRAINS.fetch_add(1, Relaxed);
}
static DRAINS: AtomicU32 = AtomicU32::new(0);
/// The picture that settle() did not wait for to the end: until it is shown an unseen step leaves the scene's orders alone, its first job may be carrying them out.
static LATE: AtomicU32 = AtomicU32::new(u32::MAX);
fn late() -> bool { let n = LATE.load(Relaxed); if n == u32::MAX { return false } if SHOWN.load(std::sync::atomic::Ordering::SeqCst) == n { return true } LATE.store(u32::MAX, Relaxed); false }
fn settle() {
    let n = AFTER.swap(u32::MAX, Relaxed); if n == u32::MAX || SHOWN.load(std::sync::atomic::Ordering::SeqCst) != n { return } let t = std::time::Instant::now();
    while SHOWN.load(std::sync::atomic::Ordering::SeqCst) == n { if t.elapsed().as_millis() > 500 { AWAIT[3].fetch_add(1, Relaxed); LATE.store(n, Relaxed); break } std::thread::sleep(std::time::Duration::from_millis(1)); } let ms = t.elapsed().as_millis() as u32; AWAIT[0].fetch_add(1, Relaxed); AWAIT[1].fetch_add(ms, Relaxed); AWAIT[2].fetch_max(ms, Relaxed);
}
/// What the world does to the pieces of the scene (make, move, take away) is only written down, and carried out by the first job of a drawn picture ("visibility_per_frame_update_job", exe+0x82b500: exe+0x7f0dd0, then 0x7f13b0). With 29 steps in 30 unseen the list grew over a whole second,
/// while the things themselves were given up step by step: a picture then met pieces whose thing was gone, and orders for a place that had another piece by now (28 Dec 2026, eleven bots: a crash in about every tenth copy and match, at exe+0x8d17ee, 0x847916, 0x86c08f, 0x86f2df).
/// So an unseen step carries its list out as well, where a seen one would begin its picture (exe+0x805640), by the engine's own way for a full list (exe+0x7f0db0, first until nobody reads the scene: exe+0x7f2360). D1_SCENE=0: as before.
static ORDERS: [AtomicU32; 4] = [const { AtomicU32::new(0) }; 4];      // steps, orders in all, the most in one step, somebody read for too long
unsafe extern "system" fn begin() -> usize {
    let b = tick::base(); let f: unsafe extern "system" fn() -> usize = std::mem::transmute(b + 0x7ecb90); let p = f(); if p == 0 || *((p + 0x1fc48) as *const u8) != 0 { return p }
    let (list, scene) = (*((b + 0x19efa50) as *const usize), *((b + 0x19efa38) as *const usize)); if list == 0 || scene == 0 { return p } let n = *((list + 0x4010) as *const u64) as u32; if n == 0 || late() { return p }
    let t = std::time::Instant::now(); while (*((scene + 0x16c0f0) as *const std::sync::atomic::AtomicI32)).load(std::sync::atomic::Ordering::SeqCst) > 0 { if t.elapsed().as_millis() > 20 { ORDERS[3].fetch_add(1, Relaxed); return p } std::thread::yield_now(); }
    let f: unsafe extern "system" fn() -> u32 = std::mem::transmute(b + 0x7f0db0); f(); ORDERS[0].fetch_add(1, Relaxed); ORDERS[1].fetch_add(n, Relaxed); ORDERS[2].fetch_max(n, Relaxed); p
}
/// In place of exe+0x2a2960 for the packet alone: is this one to be drawn?
unsafe extern "system" fn due() -> u8 {
    let f: unsafe extern "system" fn() -> u8 = std::mem::transmute(tick::base() + 0x2a2960); let r = f(); settle(); if r == 0 { return 0 } let n = wanted(); let thin = THIN.swap(n > 1, Relaxed); if n <= 1 { return r } if !thin && waits() { drain(); }
    static K: AtomicU32 = AtomicU32::new(0); kmd::passed(); let draw = K.fetch_add(1, Relaxed) % n == 0; COUNT[draw as usize].fetch_add(1, Relaxed); if draw { if waits() { AFTER.store(SHOWN.load(std::sync::atomic::Ordering::SeqCst), Relaxed); } r } else { 0 }
}
fn waits() -> bool { static ON: std::sync::OnceLock<bool> = std::sync::OnceLock::new(); *ON.get_or_init(|| env("D1_AWAIT").as_deref() != Some("0")) }
/// `pictures [N]`
pub fn set(n: Option<u32>) -> String {
    if !READY.load(Relaxed) { return "pictures: not in this copy".into() } if let Some(n) = n { ONE_IN.store(n.clamp(1, 30), Relaxed); } let c = |i: usize| COUNT[i].load(Relaxed); format!("one picture in {}, {}: {} drawn, {} left out; waited for {} of them, {} ms in all, {} at most, {} given up; the scene's orders carried out in {} unseen steps, {} in all, {} at most, {} times somebody read too long; {} times waited until all pictures were through", ONE_IN.load(Relaxed), if counting() { "now" } else { "not now" }, c(1), c(0), AWAIT[0].load(Relaxed), AWAIT[1].load(Relaxed), AWAIT[2].load(Relaxed), AWAIT[3].load(Relaxed), ORDERS[0].load(Relaxed), ORDERS[1].load(Relaxed), ORDERS[2].load(Relaxed), ORDERS[3].load(Relaxed), DRAINS.load(Relaxed))
}
unsafe fn put(rva: usize, was: &[u8], new: &[u8]) -> bool {
    let a = tick::base() + rva; if std::slice::from_raw_parts(a as *const u8, was.len()) != was { l!("SELDOM: other code at {rva:x}"); return false } let mut o = 0; if VirtualProtect(a as P, new.len(), 0x40, &mut o) == 0 { return false }
    std::ptr::copy_nonoverlapping(new.as_ptr(), a as *mut u8, new.len()); VirtualProtect(a as P, new.len(), o, &mut o); mouse::fresh(a, new.len()); true
}
/// exe+0x7eced0: the start of every picture lasts at least 4.5 ms (exe+0x15f6bc8), and the rest of them is spent asking the clock over and over: 13 % of a core in every copy (27 Dec 2026). Nothing else happens in it.
/// D1_SPIN=0, `spin 0/1` on the live link: without and with that wait. One byte, jae or jmp.
pub unsafe fn spin(on: bool) -> String {
    if env("D1_NO_RENDER").is_none() { return "spin: only without a picture".into() } let a = tick::base() + 0x7ecece; let now = *(a as *const u8); let to = if on { 0x73 } else { 0xeb };
    if *((a - 1) as *const u8) != 0 || !matches!(now, 0x73 | 0xeb) || *((a + 1) as *const [u8; 2]) != [0x2e, 0xe8] || now != to && !put(0x7ecece, &[now, 0x2e, 0xe8], &[to]) { return "spin: other code".into() } format!("the empty wait at a picture's start is {}", if on { "there" } else { "left out" })
}
/// The sound engine works everything out although the copy is silent: 6 to 10 % of a core. It has a loudness of its own below which a voice only keeps time and is neither decoded nor mixed (exe+0x16fb7c4 as a factor, +0x16fb7c8 in decibels, set by
/// exe+0xe185a0 at its start, -96). Above everything there is, all voices are such ones. D1_SOUND=0, `sound 0/1` on the live link.
static QUIET: AtomicBool = AtomicBool::new(false);
unsafe fn level(quiet: bool) { let b = tick::base(); let put = |o: usize, v: f32| *((b + o) as *mut f32) = v; let (k, d) = if quiet { (1000.0, 60.0) } else { (10f32.powf(-96.0 / 20.0), -96.0) }; put(0x16fb7c4, k); put(0x16fb7c8, d); }
pub unsafe fn sound(on: bool) -> String {
    if env("D1_NO_RENDER").is_none() { return "sound: only without a picture".into() } let was = QUIET.swap(!on, Relaxed); if was && on { level(false); }
    static ONCE: std::sync::Once = std::sync::Once::new(); if !on { ONCE.call_once(|| { std::thread::spawn(|| loop {      // the engine sets its own number when it starts: until then the file's -96.3 stands there
        if QUIET.load(Relaxed) && unsafe { *((tick::base() + 0x16fb7c8) as *const f32) } == -96.0 { unsafe { level(true); } l!("SELDOM: the sound engine only keeps time"); } std::thread::sleep(std::time::Duration::from_secs(1)); }); }); } format!("sound is {}", if on { "worked out" } else { "left out" })
}
pub unsafe fn install() {
    if env("D1_NO_RENDER").is_none() { return }
    if env("D1_SPIN").as_deref() == Some("0") { l!("SELDOM: {}", spin(false)); }
    if env("D1_SOUND").as_deref() == Some("0") { l!("SELDOM: {}", sound(false)); }
    let Some(n) = env("D1_PICTURES").and_then(|x| x.parse::<u32>().ok()) else { return }; let b = tick::base(); let Some(c) = pace::near(b) else { return };
    *(c as *mut [u8; 6]) = [0xff, 0x25, 0, 0, 0, 0]; ((c as usize + 6) as *mut usize).write_unaligned(due as *const () as usize); let to = (c as i64 - (b as i64 + 0x8a947a)) as i32; let mut call = [0xe8, 0, 0, 0, 0]; call[1..].copy_from_slice(&to.to_le_bytes());
    if put(0x8a9475, &[0xe8, 0xe6, 0x94, 0x9f, 0xff, 0x88, 0x86, 0x48, 0xfc, 1, 0], &call) { READY.store(true, Relaxed); l!("SELDOM: {}", set(Some(n))); }
    let was = |a: usize, x: &[u8]| std::slice::from_raw_parts((b + a) as *const u8, x.len()) == x; if env("D1_SCENE").as_deref() == Some("0") { return }
    if !was(0x7f0db0, &[0x40, 0x53, 0x48, 0x83, 0xec, 0x20, 0xe8, 0x15, 0, 0, 0, 0x8b, 0xd8, 0xe8]) || !was(0x80564b, &[0x48, 0x8b, 0xf8, 0x48, 0x85, 0xc0]) { l!("SELDOM: other code at the scene's orders"); return }
    let c = c as usize + 32; *(c as *mut [u8; 6]) = [0xff, 0x25, 0, 0, 0, 0]; ((c + 6) as *mut usize).write_unaligned(begin as *const () as usize); let mut call = [0xe8, 0, 0, 0, 0]; call[1..].copy_from_slice(&((c as i64 - (b as i64 + 0x80564b)) as i32).to_le_bytes()); let mut old = [0xe8, 0, 0, 0, 0]; old[1..].copy_from_slice(&(0x7ecb90i32 - 0x80564b).to_le_bytes());
    if !put(0x805646, &old, &call) { l!("SELDOM: the scene's orders wait for pictures"); }
}
