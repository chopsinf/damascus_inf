// SPDX-License-Identifier: GPL-2.0-or-later
//! Mouse look. The game adds this frame's turn (xmm8) and tilt (xmm11, down is positive) to the player's aim at exe+0x9397f8; just before, at 0x9397ed,
//! the mouse movement since the last time is added to both. So it is exact, has no dead zone or top speed, and the game's own limits still hold.
//! In menus the mouse moves the game's cursor itself, one count is one pixel of 1920x1080: at exe+0x9ac145 the game adds a developer's arrow keys (one pixel a frame) to the
//! cursor's place, and the mouse is added along with them. The game's own limits and highlights still hold. Where there is no cursor either, the mouse does nothing (it pushed the left stick until 28 Dec 2026; D1_NATIVE_MOUSE=0).
use super::*; use std::sync::atomic::{AtomicI32, AtomicU64};
static DX: AtomicI32 = AtomicI32::new(0); static DY: AtomicI32 = AtomicI32::new(0); static AIMED: AtomicU64 = AtomicU64::new(0); static SENS: AtomicU32 = AtomicU32::new(0); // f32 bits
#[link(name = "user32")] extern "system" { fn RegisterRawInputDevices(d: *const Raw, n: u32, s: u32) -> i32; fn GetRawInputData(h: isize, c: u32, d: *mut u8, n: *mut u32, s: u32) -> u32; fn GetForegroundWindow() -> P; fn GetAsyncKeyState(k: i32) -> i16; }
extern "system" { fn FlushInstructionCache(p: P, a: P, n: usize) -> i32; fn GetCurrentProcess() -> P; }
#[repr(C)] struct Raw { page: u16, usage: u16, flags: u32, h: P }
/// Mouse movement in counts.
pub fn add(x: i32, y: i32) { DX.fetch_add(x, Relaxed); DY.fetch_add(y, Relaxed); MOVED.store(true, Relaxed); }
static AIMED_AT: AtomicU64 = AtomicU64::new(0);
/// Did the game take aim input in this step or the one before? (`aiming` goes on for a quarter of a second, too long for a cut to another camera.)
pub fn steering() -> bool { kmd::frames() <= AIMED_AT.load(Relaxed) + 2 }
/// Is the game taking aim input right now?
pub fn aiming() -> bool { unsafe { GetTickCount64() < AIMED.load(Relaxed) + 250 } }
fn file() -> String { format!("{}\\mouse.txt", env("D1_USER").unwrap_or(".".into())) }
/// 1 = 0.05 degrees per count.
pub fn sens() -> f32 { let v = SENS.load(Relaxed); if v != 0 { return f32::from_bits(v) } let s = std::fs::read_to_string(file()).ok().and_then(|x| x.trim().parse::<f32>().ok()).filter(|x| (0.05..=20.0).contains(x)).unwrap_or(1.0); SENS.store(s.to_bits(), Relaxed); s }
/// Where the player's aim lives (turn at +0x38, tilt at +0x3c, radians), and the number of the player's body and the mask that goes with it. For test players (live.rs: me, look).
pub static AIM: AtomicUsize = AtomicUsize::new(0); pub static BODY: AtomicUsize = AtomicUsize::new(0); static WANT: std::sync::Mutex<Option<(f32, f32, f32)>> = std::sync::Mutex::new(None);
/// Turn towards this direction, so many degrees a frame at most, until it is reached.
pub fn look(turn: f32, tilt: f32, most: f32) { *WANT.lock().unwrap() = Some((turn, tilt, most.to_radians() * 30.0 / pace::rate() as f32)); }
/// D1_PROF: when the aim of each step was settled, by the number of the picture that is handed over next, and how long after that the picture was finished by the chip (tenths of a ms).
static SETTLED: [AtomicU64; 64] = [const { AtomicU64::new(0) }; 64]; static DELAYS: std::sync::Mutex<Vec<u32>> = std::sync::Mutex::new(Vec::new());
fn clock() -> u64 { static T: std::sync::OnceLock<std::time::Instant> = std::sync::OnceLock::new(); T.get_or_init(std::time::Instant::now).elapsed().as_micros() as u64 + 1 }
/// How many steps later than its own a movement is seen (tried with `mouse` and `clip` on the live link).
pub static STEPS_ON: AtomicU32 = AtomicU32::new(0);
pub fn finished(picture: u64) { let k = picture.wrapping_sub(STEPS_ON.load(Relaxed) as u64); let v = SETTLED[(k % 64) as usize].load(Relaxed); let now = clock(); if v != 0 && now > v && now - v < 1_000_000 { if let Ok(mut d) = DELAYS.lock() { if d.len() < 4000 { d.push(((now - v) / 100) as u32); } } } }
pub fn delays() -> String { let mut d = std::mem::take(&mut *DELAYS.lock().unwrap()); if d.is_empty() { return "none".into() } d.sort(); let g = |p: usize| d[(d.len() - 1) * p / 100] as f64 / 10.0; format!("typical {:.0}, quickest tenth {:.0}, slowest tenth {:.0} ms, {} pictures", g(50), g(10), g(90), d.len()) }
unsafe extern "system" fn take(o: *mut [f32; 2], aim: usize, body: u32, mask: u32) {
    TAKES.fetch_add(1, Relaxed); if prof::on() { let k = kmd::frames() + 1; SETTLED[(k % 64) as usize].store(clock(), Relaxed); if DX.load(Relaxed).abs() >= 700 { l!("MOUSE big turn, settled before picture {k}"); } }
    AIM.store(aim, Relaxed); if body != u32::MAX { BODY.store((body & mask) as usize, Relaxed); april::frame(body); } eyes::frame(); if let Some((t, p, most)) = eyes::aim(aim) { if let Ok(mut w) = WANT.try_lock() { *w = Some((t, p, most)); } }
    if let Ok(mut w) = WANT.try_lock() { if let Some((t, p, most)) = *w { let (ct, cp) = (*((aim + 0x38) as *const f32), *((aim + 0x3c) as *const f32)); let pi = std::f32::consts::PI; let (dt, dp) = ((t - ct + pi).rem_euclid(2.0 * pi) - pi, p - cp);
        AIMED.store(GetTickCount64(), Relaxed); AIMED_AT.store(kmd::frames(), Relaxed); DX.store(0, Relaxed); DY.store(0, Relaxed); *o = [dt.clamp(-most, most), dp.clamp(-most, most)]; if KICK.load(Relaxed) && BOTS.load(Relaxed) { let k = (aim + 0xf0) as *mut [f32; 2]; *k = credit(*k, o.read()[1]); } if dt.abs() < most && dp.abs() < most { *w = None; } return } }
    AIMED.store(GetTickCount64(), Relaxed); AIMED_AT.store(kmd::frames(), Relaxed); scope(aim); let mut f = FLOWN.lock().unwrap(); *o = angles(DX.swap(0, Relaxed), DY.swap(0, Relaxed)); if KICK.load(Relaxed) { let k = (aim + 0xf0) as *mut [f32; 2]; *k = credit(*k, o.read()[1]); } f[0] += o.read()[0]; f[1] -= o.read()[1]; if by_hand() { o.write(calm(aim, o.read())); }
}
/// Two things the game does to the view for a stick, and leaves out for no mouse of ours, because it only looks at what the pad (or its own mouse, which nobody feeds) gives: with "auto-look centering" on it levels the view while one
/// walks (it counts steps without tilt at aim+0xec, the order to level is the byte aim+0xe8, exe+0x93d9b4 and 0x939ba1); and near straight up and down it lets the view spring back in every step without tilt (exe+0x939e22). With the
/// mouse the view stays where the hand has put it: nothing is counted, and a step without tilt has one of a millionth of a millionth. Both read in Project Tiger's d1mouse.c (on_recenter, on_pitch_spring, GPL-2.0-or-later). D1_NATIVE_MOUSE=0,
/// `mnk 0/1` on the live link: as before.
pub static NATIVE: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(true);
/// Is it the mouse that aims, and may the game's help for sticks go? Not for bots, nor on a controller.
fn by_hand() -> bool { NATIVE.load(Relaxed) && controls::keys_last() && !eyes::awake() }
unsafe fn calm(aim: usize, o: [f32; 2]) -> [f32; 2] { *((aim + 0xe8) as *mut u8) = 0; *((aim + 0xec) as *mut i32) = 0; if o[1] == 0.0 { [o[0], 1e-12] } else { o } }
/// For acts.rs, which fills the game's record of the player's input (exe+0x2869e00): the byte that says keyboard and mouse. With it the game leaves out all it does to a stick (exe+0x9336cf, 0x93880e, 0x93c474), and what
/// was written for walking stays. The game's own mouse stays at rest: ours comes in later (take), exact to the count.
pub unsafe fn record(at: usize) -> bool { if !by_hand() { return false } *((at + 0x2a0) as *mut u8) = 1; for o in [0x2c8, 0x2d0, 0x2d8] { *((at + o) as *mut f32) = 0.0; } true }
/// Has the mouse moved since last asked? (For the game's watch over idle players.)
pub fn busy() -> bool { MOVED.swap(false, Relaxed) }
static MOVED: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);
/// `mnk` on the live link: turn and tilt, the order to level and its count, the limits of the tilt, what recoil is still to come back.
pub fn state() -> String { let a = AIM.load(Relaxed); if a == 0 { return "nobody aims".into() } unsafe { let Some(d) = scan::readable(a, 0x170).then(|| std::ptr::read_unaligned(a as *const [u8; 0x170])) else { return "nobody aims any more".into() }; let f = |o: usize| f32::from_le_bytes(d[o..o + 4].try_into().unwrap()); format!("native {} hand {} turn {:.6} tilt {:.6} level {} after {} limits {:.4} {:.4} recoil {:.5} {:.5} assisted {} left over {} {} thrown away {} base {:x}", NATIVE.load(Relaxed) as u8, by_hand() as u8, f(0x38), f(0x3c), d[0xe8], i32::from_le_bytes(d[0xec..0xf0].try_into().unwrap()), f(0x164), f(0x168), f(0xf0), f(0xf4), d[0x160], DX.load(Relaxed), DY.load(Relaxed), LOST.load(Relaxed), GetModuleHandleW(std::ptr::null()) as usize) } }
static LOST: AtomicU32 = AtomicU32::new(0);
/// What the guns' kicks have moved the view (tilt, turn) lies at aim+0xf0; after a burst the game takes it back (exe+0x93a990). A stick that pulls against it is taken off it (exe+0x93ac10), the mouse, added later, was not: what the
/// player had pulled down was then taken back once more, and the view sank below the target. Project Tiger's rule (d1port/native/KBM.md, "Recoil credit", GPL-2.0-or-later): along with the kick, or against it and at least as far:
/// nothing is left to take back; less: so much less. The turn never counts for more than the tilt, as in the game. `kick 0/1` on the live link, D1_KICK=0.
pub static KICK: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(true);
/// The same for the hand of a bot (eyes.rs aim), which pulls the kick down just as a mouse does: without it the game takes it back once more. Off until a match has shown that it helps: D1_BOT_KICK=1, `kick 1 1` on the live link.
pub static BOTS: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);
fn credit([tilt, turn]: [f32; 2], by: f32) -> [f32; 2] { if by == 0.0 || !by.is_finite() || tilt.abs() <= 1e-4 { return [tilt, turn] } if by * tilt > 0.0 || by.abs() >= tilt.abs() { return [0.0; 2] } let t = tilt + by; [t, turn.clamp(-t.abs(), t.abs())] }
/// Turn (left positive) and tilt (down positive) of so many counts.
fn angles(x: i32, y: i32) -> [f32; 2] { let z = [0, 1].map(|i| f32::from_bits(SCOPE[i].load(Relaxed))); let k = 0.05f32.to_radians() * sens(); [-(x as f32) * k * z[0], y as f32 * k * z[1] * if controls::invert() { -1.0 } else { 1.0 }] }
/// Through a sight the game divides the stick's turn by how much the gun in hand enlarges, times a number of the gun for turn and for tilt (exe+0x93c5e3). The mouse comes in behind that and had 0.6 for all guns: about right for a hand
/// cannon, far too fast through a sniper's scope. So the same sum is made here, with the game's own two functions: a target crosses the screen with the same movement of the hand at every enlargement. (Project Tiger's mouse goes
/// in before that sum and so has it too: d1port/native/KBM.md, GPL-2.0-or-later.) "While aiming" in the settings comes on top.
static SCOPE: [AtomicU32; 2] = [const { AtomicU32::new(0x3f80_0000) }; 2]; static SCOPES: AtomicU32 = AtomicU32::new(0);
fn through(zoom: f32, own: [f32; 2], ads: f32) -> [f32; 2] { if !(0.5..=30.0).contains(&zoom) || !own.iter().all(|x| (0.0..=4.0).contains(x)) { return [0.6 * ads; 2] } own.map(|x| x / zoom * ads) }
unsafe fn scope(aim: usize) {
    let base = GetModuleHandleW(std::ptr::null()) as usize; let known = match SCOPES.load(Relaxed) { 0 => { let ok = *((base + 0xcd2a40) as *const [u8; 10]) == [0x48, 0x83, 0xec, 0x28, 0x83, 0xc8, 0xff, 0x66, 0x3b, 0xc2] && *((base + 0xcd2ad0) as *const [u8; 10]) == [0x48, 0x89, 0x5c, 0x24, 0x08, 0x57, 0x48, 0x83, 0xec, 0x20]; SCOPES.store(1 + ok as u32, Relaxed); if !ok { l!("MOUSE through sights: unexpected game code, one speed for all"); } ok } n => n == 2 };
    let (body, level) = (*((aim + 0x20) as *const u32), *((aim + 0x6e) as *const u16)); let z = if !known { if input::zoomed() { [0.6 * controls::ads(); 2] } else { [1.0; 2] } } else if body == u32::MAX || level == u16::MAX { [1.0; 2] } else {
        let zoom: unsafe extern "system" fn(u32, u32) -> f32 = std::mem::transmute(base + 0xcd2a40); let own: unsafe extern "system" fn(u32, *mut f32, *mut f32) = std::mem::transmute(base + 0xcd2ad0); let mut o = [1.0f32; 2]; let (x, y) = o.split_at_mut(1); own(body, x.as_mut_ptr(), y.as_mut_ptr()); let k = zoom(body, level as u32); SEEN.store(k.to_bits(), Relaxed); through(k, o, controls::ads()) };
    for i in 0..2 { SCOPE[i].store(z[i].to_bits(), Relaxed); }
}
static SEEN: AtomicU32 = AtomicU32::new(0x3f80_0000);
/// `scope` on the live link.
pub fn scoped() -> String { let g = |x: &AtomicU32| f32::from_bits(x.load(Relaxed)); format!("last sight enlarges {:.3}, the mouse has {:.3} {:.3} now", g(&SEEN), g(&SCOPE[0]), g(&SCOPE[1])) }
#[cfg(test)] mod sights { use super::*;
    #[test] fn uneven_hands_are_told() { let c: Vec<u64> = (0..100).map(|i| i * 1000).chain((0..100).map(|i| 120_000 + i * 1000)).collect(); let s = evenness(&c, &[10_500, 18_800, 19_100, 27_000, 100_000, 110_000]);
        assert_eq!(s, "200 messages of the mouse; between two: usually 1000 us, one in a hundred over 1000, longest 21000; 5 pictures while it moved, 1 of them without anything new"); }
    #[test] fn the_view_stays_put() { let mut a = [0u8; 0x1a0]; a[0xe8] = 1; a[0xec] = 9; let p = a.as_mut_ptr() as usize; let o = unsafe { calm(p, [0.25, 0.0]) }; assert_eq!((a[0xe8], a[0xec]), (0, 0)); assert!(o[0] == 0.25 && o[1] != 0.0 && 1.2f32 + o[1] == 1.2 && 0.01f32 + o[1] == 0.01); assert_eq!(unsafe { calm(p, [0.0, -0.1]) }, [0.0, -0.1]); }
    #[test] fn by_enlargement() { assert_eq!(through(1.0, [1.0; 2], 1.0), [1.0; 2]); assert_eq!(through(4.0, [1.0, 0.8], 1.0), [0.25, 0.2]); assert_eq!(through(2.0, [1.0; 2], 0.5), [0.25; 2]); }
    #[test] fn nonsense_is_the_old_speed() { for z in [0.0, -1.0, f32::NAN, f32::INFINITY] { assert_eq!(through(z, [1.0; 2], 1.0), [0.6; 2]); } assert_eq!(through(2.0, [f32::NAN, 1.0], 1.0), [0.6; 2]); }
}
/// What the game has taken since the camera last moved (left, up), for blend.rs. The lock also keeps a movement from being missed or counted twice while it goes from the one to the other.
static FLOWN: std::sync::Mutex<[f32; 2]> = std::sync::Mutex::new([0.0; 2]); static TAKES: AtomicU32 = AtomicU32::new(0);
pub fn flown() -> [f32; 2] { std::mem::take(&mut *FLOWN.lock().unwrap()) }
/// How far the mouse is ahead of the camera (left, up); None: the mouse does not turn the view now.
pub fn ahead() -> Option<[f32; 2]> { if !aiming() || pages::open() { return None } drawn(); let f = FLOWN.lock().unwrap(); let a = angles(DX.load(Relaxed), DY.load(Relaxed)); Some([f[0] + a[0], f[1] - a[1]]) }
/// How often the game asked for aim input since last asked.
pub fn takes() -> u32 { TAKES.swap(0, Relaxed) }
/// In menus: how far to push the stick this time. The cursor cannot jump, so what is left over waits for the next frames (but not long).
pub fn stick() -> (f32, f32) {
    if aiming() || pointing() { return (0.0, 0.0) } if NATIVE.load(Relaxed) { nowhere(DX.swap(0, Relaxed), DY.swap(0, Relaxed)); return (0.0, 0.0) } let full = 18.0 * 30.0 / pace::rate() as f32; // counts the cursor covers in one frame at full push, about
    let part = |v: &AtomicI32| { let d = v.load(Relaxed) as f32; let s = (d / full).clamp(-1.0, 1.0); v.store(((d - s * full).clamp(-10.0 * full, 10.0 * full)) as i32, Relaxed); if s == 0.0 { 0.0 } else { s.signum() * (0.25 + 0.75 * s.abs()) } }; let (x, y) = (part(&DX), part(&DY)); (x, -y)
}
/// Movement while there is neither a view nor a cursor (dead, loading, a film) is nobody's: a mouse is not a stick, and kept for later it would turn the view with a jerk at the next life. Told once for each state of the game.
fn nowhere(x: i32, y: i32) { static SAID: std::sync::Mutex<(String, u32)> = std::sync::Mutex::new((String::new(), 0)); let n = x.unsigned_abs() + y.unsigned_abs(); if n == 0 { return } LOST.fetch_add(n, Relaxed); let Ok(mut s) = SAID.try_lock() else { return }; let now = gamelog::latest().split(' ').next().unwrap_or("").to_string();
    if s.0 != now { *s = (now, 0); } let was = s.1; s.1 = was.saturating_add(n); if was < 200 && s.1 >= 200 { l!("MOUSE moved where there is neither a view nor a cursor: {}", s.0); } }
/// The menu cursor: when it last asked, where it is, and where a test order wants it (live.rs: cursor).
static POINTED: AtomicU64 = AtomicU64::new(0); pub static CURSOR: std::sync::Mutex<(f32, f32)> = std::sync::Mutex::new((0.0, 0.0)); pub static GO: std::sync::Mutex<Option<(f32, f32)>> = std::sync::Mutex::new(None);
/// Is there a cursor on the screen?
/// Gone is it only when both time has passed and the game has made several steps without it. By time alone a hang of 280 ms while a page of ours opened (the second PC) counted as a closed menu, and the page was shut again at once.
pub fn pointing() -> bool { unsafe { GetTickCount64() < POINTED.load(Relaxed) + 250 || kmd::frames() <= STEP.load(Relaxed) + 4 * (pace::rate() as u64 / 30).max(1) } }
static STEP: AtomicU64 = AtomicU64::new(0);
/// Movement for one cursor. With a pop-up open the page behind it still works its own cursor every frame, first; the one on top comes last: only that one gets the mouse.
unsafe extern "system" fn point(o: *mut [f32; 2], cursor: usize) {
    static TOP: std::sync::Mutex<(u64, usize, usize)> = std::sync::Mutex::new((0, 0, 0));     // frame, last one of this frame, last one of the frame before
    *o = [0.0; 2]; if aiming() { return } POINTED.store(GetTickCount64(), Relaxed); let now = kmd::frames(); STEP.store(now, Relaxed);
    let top = match TOP.try_lock() { Ok(mut t) => { if t.0 != now { *t = (now, cursor, t.1); } t.1 = cursor; t.2 } _ => return }; if top != cursor { return }
    let at = *((cursor + 0x380) as *const [f32; 2]); if let Ok(mut c) = CURSOR.try_lock() { *c = (at[0], at[1]); }
    if let Some((x, y)) = pages::steer() { *o = [x - at[0], y - at[1]]; let m = [DX.swap(0, Relaxed) as f32, DY.swap(0, Relaxed) as f32]; if let Ok(mut g) = GO.try_lock() { if let Some((x, y)) = g.take() { pages::place(x, y); return } } pages::moved(m[0], m[1]); return }
    if let Ok(mut g) = GO.try_lock() { if let Some((x, y)) = g.take() { if pages::open() { pages::place(x, y); return } *o = [x - at[0], y - at[1]]; return } }
    let m = [DX.swap(0, Relaxed) as f32, DY.swap(0, Relaxed) as f32]; if pages::open() { pages::moved(m[0], m[1]); return } *o = m;
}
/// PageUp and PageDown change the sensitivity by a tenth; it is remembered.
pub unsafe fn keys() {
    static WAS: AtomicU32 = AtomicU32::new(0); let now = (GetAsyncKeyState(0x21) < 0) as u32 | ((GetAsyncKeyState(0x22) < 0) as u32) << 1; let new = now & !WAS.swap(now, Relaxed); if new == 0 { return }
    faster(if new & 1 != 0 { 1.1 } else { 1.0 / 1.1 });
}
/// Raw movement, while the mouse is the game's (window.rs).
pub unsafe fn message(h: P, m: u32, l: isize) {
    if m != 0xff { return } let mut b = [0u64; 8]; let mut n = 64; let got = GetRawInputData(l, 0x1000_0003, b.as_mut_ptr() as *mut u8, &mut n, 24); let b: [u8; 64] = std::mem::transmute(b);
    if got != u32::MAX && b[0] == 0 && window::held() && GetForegroundWindow() == h { let i = |o: usize| i32::from_le_bytes(b[o..o + 4].try_into().unwrap()); if b[24] & 1 == 0 { add(i(36), i(40)); came(); controls::touch(); } }
}
/// When the real mouse's messages came, in microseconds: only noted while somebody asks (`mnk hand SECONDS` on the live link), to tell an uneven hand from an uneven picture. How many came, the usual time between two, the one only one in a hundred is
/// over, and the longest (a rest of 60 ms and more is the hand's own), and how many pictures in the middle of a movement got nothing new.
static CAME: std::sync::Mutex<Option<(Vec<u64>, Vec<u64>)>> = std::sync::Mutex::new(None);
fn micros() -> u64 { static T: std::sync::LazyLock<std::time::Instant> = std::sync::LazyLock::new(std::time::Instant::now); T.elapsed().as_micros() as u64 }
fn came() { if let Ok(mut c) = CAME.lock() { if let Some(c) = c.as_mut() { if c.0.len() < 400_000 { c.0.push(micros()); } } } }
/// A picture has asked for the newest movement.
fn drawn() { if let Ok(mut c) = CAME.lock() { if let Some(c) = c.as_mut() { if c.1.len() < 40_000 { c.1.push(micros()); } } } }
pub fn hand(secs: u64) -> String { micros(); *CAME.lock().unwrap() = Some(Default::default()); std::thread::sleep(std::time::Duration::from_secs(secs.min(60))); let Some((c, d)) = CAME.lock().unwrap().take() else { return "asked twice".into() }; evenness(&c, &d) }
fn evenness(c: &[u64], d: &[u64]) -> String {
    let mut g: Vec<u64> = c.windows(2).map(|w| w[1] - w[0]).filter(|x| *x < 60_000).collect(); g.sort(); if g.is_empty() { return format!("{} messages of the mouse, {} pictures", c.len(), d.len()) }
    let n = |t: u64| c.partition_point(|x| *x < t); let (mut moving, mut none) = (0, 0); for w in d.windows(2) { let (a, b) = (n(w[0]), n(w[1])); if a != b || a > 0 && b < c.len() && c[b] - c[a - 1] < 60_000 { moving += 1; none += (a == b) as u32; } }
    format!("{} messages of the mouse; between two: usually {} us, one in a hundred over {}, longest {}; {moving} pictures while it moved, {none} of them without anything new", c.len(), g[g.len() / 2], g[g.len() * 99 / 100], g[g.len() - 1])
}
/// Forget what has not been used yet.
pub fn rest() { DX.store(0, Relaxed); DY.store(0, Relaxed); }
pub fn faster(k: f32) { let s = (sens() * k).clamp(0.05, 20.0); SENS.store(s.to_bits(), Relaxed); let _ = std::fs::write(file(), format!("{s:.3}")); l!("MOUSE sensitivity {s:.2}"); }
pub unsafe fn listen(h: P) { if RegisterRawInputDevices(&Raw { page: 1, usage: 2, flags: 0, h }, 1, 16) == 0 { l!("MOUSE not available: {}", GetLastError()); } }
/// Room for a few bytes of code of ours, near enough to the game for a short jump.
pub unsafe fn room(base: usize) -> P { let mut c: P = std::ptr::null_mut(); let mut a = (base & !0xffff) - 0x1_0000; while c.is_null() && a > base.saturating_sub(0x7000_0000) { c = VirtualAlloc(a as P, 0x1000, 0x3000, 0x40); a -= 0x1_0000; } c }
unsafe fn menus(base: usize) {
    let at = base + 0x9ac145; let old = *(at as *const [u8; 7]); if old != [0x0f, 0x28, 0x9f, 0x80, 0x03, 0, 0] { return l!("MOUSE in menus: unexpected game code {old:02x?}") } let c = room(base); if c.is_null() { return l!("MOUSE in menus: no room near the game") }
    let mut b: Vec<u8> = vec![0x48, 0x83, 0xec, 0x40, 0x48, 0x8d, 0x4c, 0x24, 0x20, 0x48, 0x89, 0xfa, 0x48, 0xb8]; b.extend((point as *const () as usize).to_le_bytes()); b.extend([0xff, 0xd0]);     // point(rsp+0x20, rdi)
    b.extend([0xf3, 0x0f, 0x58, 0x7c, 0x24, 0x20, 0xf3, 0x0f, 0x58, 0x74, 0x24, 0x24, 0x48, 0x83, 0xc4, 0x40]); b.extend(&old);                               // addss xmm7, addss xmm6; then what stood there
    b.push(0xe9); let back = (at + 7) as i64 - (c as i64 + b.len() as i64 + 4); b.extend((back as i32).to_le_bytes()); std::ptr::copy_nonoverlapping(b.as_ptr(), c as *mut u8, b.len());
    let mut j = [0xe9, 0, 0, 0, 0, 0x90, 0x90]; j[1..5].copy_from_slice(&((c as i64 - (at as i64 + 5)) as i32).to_le_bytes()); let mut o = 0; VirtualProtect(at as P, 7, 0x40, &mut o); *(at as *mut [u8; 7]) = j; VirtualProtect(at as P, 7, o, &mut o); FlushInstructionCache(GetCurrentProcess(), at as P, 7); l!("MOUSE in menus ready");
}
pub unsafe fn fresh(at: usize, n: usize) { FlushInstructionCache(GetCurrentProcess(), at as P, n); }
/// No aim assist on the mouse. The game works out a pull towards the target and a slowdown near it (exe+0x9461c0: pull at rsp+0x60, slowdown at rsp+0x68), then asks at exe+0x93c925 whether
/// this body may have any; on a yes it leaves both out. The answer is yes while keyboard and mouse are used. On a controller, and for bots, the game's own answer stands.
/// Bullets bending towards the target is worked out elsewhere and is not touched. `assist auto/on/off` on the live link. (Tiger does the same for the slowdown, at the matching place of the PS4 game.)
pub static ASSIST: AtomicU32 = AtomicU32::new(0); static HELPED: [AtomicU32; 6] = [const { AtomicU32::new(0) }; 6];
unsafe extern "system" fn unassisted(body: u32, v: *const [f32; 4]) -> u32 {
    let v = *v; let some = v.iter().any(|x| x.abs() > 1e-6); let off = match ASSIST.load(Relaxed) { 1 => false, 2 => true, _ => controls::keys_last() && !eyes::awake() };
    if some { HELPED[off as usize].fetch_add(1, Relaxed); for i in 0..4 { HELPED[2 + i].store(v[i].to_bits(), Relaxed); } }
    if off { return 1 } let f: unsafe extern "system" fn(u32) -> u8 = std::mem::transmute(GetModuleHandleW(std::ptr::null()) as usize + 0x645260); f(body) as u32
}
/// Frames in which the game wanted to help: allowed, refused; the last pull and slowdown.
pub fn assisted() -> String { let g = |i: usize| HELPED[i].load(Relaxed); let f = |i: usize| f32::from_bits(g(i)); format!("assist: {} frames given, {} refused; last pull {:.4} {:.4}, slowdown {:.3} {:.3}", g(0), g(1), f(2), f(3), f(4), f(5)) }
unsafe fn assist(base: usize) {
    let at = base + 0x93c925; let old = *(at as *const [u8; 5]); if old[0] != 0xe8 || (at + 5).wrapping_add(i32::from_le_bytes([old[1], old[2], old[3], old[4]]) as isize as usize) != base + 0x645260 { return l!("AIM ASSIST: unexpected game code {old:02x?}, left on") } let c = room(base); if c.is_null() { return l!("AIM ASSIST: no room near the game, left on") }
    let mut b: Vec<u8> = vec![0x48, 0x8d, 0x54, 0x24, 0x68, 0x48, 0xb8]; b.extend((unassisted as *const () as usize).to_le_bytes()); b.extend([0xff, 0xe0]); std::ptr::copy_nonoverlapping(b.as_ptr(), c as *mut u8, b.len());     // lea rdx,[rsp+0x68]; jump there
    let mut j = [0xe8, 0, 0, 0, 0]; j[1..].copy_from_slice(&((c as i64 - (at as i64 + 5)) as i32).to_le_bytes()); let mut o = 0; VirtualProtect(at as P, 5, 0x40, &mut o); *(at as *mut [u8; 5]) = j; VirtualProtect(at as P, 5, o, &mut o); fresh(at, 5); l!("AIM ASSIST off on keyboard and mouse");
}
pub unsafe fn install() {
    if env("D1_KICK").is_some_and(|x| x == "0") { KICK.store(false, Relaxed); } if env("D1_BOT_KICK").is_some_and(|x| x == "1") { BOTS.store(true, Relaxed); } if env("D1_NATIVE_MOUSE").is_some_and(|x| x == "0") { NATIVE.store(false, Relaxed); } let base = GetModuleHandleW(std::ptr::null()) as usize; menus(base); assist(base); let at = base + 0x9397ed; let old = *(at as *const [u8; 7]); if old != [0x41, 0x0f, 0x28, 0xc8, 0x8b, 0xcb, 0xe8] { return l!("MOUSE look: unexpected game code {old:02x?}") }
    let mut c: P = std::ptr::null_mut(); let mut a = (base & !0xffff) - 0x1_0000; while c.is_null() && a > base.saturating_sub(0x7000_0000) { c = VirtualAlloc(a as P, 0x1000, 0x3000, 0x40); a -= 0x1_0000; } if c.is_null() { return l!("MOUSE look: no room near the game") }
    let mut b: Vec<u8> = vec![0x48, 0x8d, 0x14, 0x37, 0x45, 0x89, 0xf8, 0x45, 0x89, 0xe1, 0x48, 0x83, 0xec, 0x40, 0x48, 0x8d, 0x4c, 0x24, 0x20, 0x48, 0xb8]; b.extend((take as *const () as usize).to_le_bytes()); b.extend([0xff, 0xd0]);     // room on the stack; take(rsp+0x20)
    b.extend([0xf3, 0x44, 0x0f, 0x58, 0x44, 0x24, 0x20, 0xf3, 0x44, 0x0f, 0x58, 0x5c, 0x24, 0x24, 0x48, 0x83, 0xc4, 0x40]); b.extend(&old[..6]);                               // addss xmm8, addss xmm11; then what stood there
    b.push(0xe9); let back = (at + 6) as i64 - (c as i64 + b.len() as i64 + 4); b.extend((back as i32).to_le_bytes()); std::ptr::copy_nonoverlapping(b.as_ptr(), c as *mut u8, b.len());
    let mut j = [0xe9, 0, 0, 0, 0, 0x90]; j[1..5].copy_from_slice(&((c as i64 - (at as i64 + 5)) as i32).to_le_bytes()); let mut o = 0; VirtualProtect(at as P, 6, 0x40, &mut o); *(at as *mut [u8; 6]) = j; VirtualProtect(at as P, 6, o, &mut o); FlushInstructionCache(GetCurrentProcess(), at as P, 6); l!("MOUSE look ready, sensitivity {:.2}", sens());
}
