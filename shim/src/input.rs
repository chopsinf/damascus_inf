// SPDX-License-Identifier: GPL-2.0-or-later
//! One Xbox gamepad for the game, fed by any XInput controller or a PlayStation one (pad.rs) plus the keyboard and mouse buttons, while our window is in front.
//! Slots were read from the game's own calls (exe+0x26bb60 to 0x26d080).
use super::*;
#[link(name = "user32")] extern "system" { fn GetForegroundWindow() -> P; }
#[repr(C)] #[derive(Clone, Copy, Default)] struct XState { packet: u32, buttons: u16, lt: u8, rt: u8, lx: i16, ly: i16, rx: i16, ry: i16 }
/// b: up down left right menu view LS RS LB RB A B X Y (slots 8..=21); a: LT RT LX LY RX RY (slots 22..=27)
#[derive(Clone, Copy, Default, PartialEq, Debug)] pub struct Pad { pub b: [bool; 14], pub a: [f32; 6] }
static ZOOM: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);
/// Is the left trigger (aim down sights) held?
pub fn zoomed() -> bool { ZOOM.load(Relaxed) }
const NAMES: [&str; 14] = ["Up", "Down", "Left", "Right", "Menu", "View", "LS", "RS", "LB", "RB", "A", "B", "X", "Y"];
const XMASK: [u16; 14] = [1, 2, 4, 8, 0x10, 0x20, 0x40, 0x80, 0x100, 0x200, 0x1000, 0x2000, 0x4000, 0x8000];
unsafe fn xinput(n: &CStr) -> usize {
    static H: AtomicUsize = AtomicUsize::new(0); let mut h = H.load(Relaxed); if h == 0 { h = LoadLibraryExW(w("xinput1_4.dll").as_ptr(), std::ptr::null_mut(), 0x800) as usize; H.store(h, Relaxed); } GetProcAddress(h as P, n.as_ptr()) as usize
}
static ACTIVE: AtomicU32 = AtomicU32::new(99);
/// The connected controller, if any. Empty ports are only rechecked every two seconds: asking about them is slow.
unsafe fn controller() -> Option<XState> {
    static F: AtomicUsize = AtomicUsize::new(0); if F.load(Relaxed) == 0 { F.store(xinput(c"XInputGetState"), Relaxed); } let f = F.load(Relaxed); if f == 0 { return None }
    let f: unsafe extern "system" fn(u32, *mut XState) -> u32 = std::mem::transmute(f); let mut s = XState::default(); let a = ACTIVE.load(Relaxed);
    if a < 4 { if f(a, &mut s) == 0 { return Some(s) } l!("INPUT controller {a} disconnected"); ACTIVE.store(99, Relaxed); }
    static NEXT: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0); let t = GetTickCount64(); if t < NEXT.load(Relaxed) { return None } NEXT.store(t + 2000, Relaxed);
    for i in 0..4 { if f(i, &mut s) == 0 { l!("INPUT controller {i} connected"); ACTIVE.store(i, Relaxed); return Some(s) } } None
}
/// The left stick is LX+ LX- LY+ LY- (LY+ is up), the right stick RX+ RX- RY+ RY-, pushed fully for that time; LT and RT are the triggers.
/// D1_PRESS=A@300,A@600+20,LY-@500+10 presses a button at a frame (for 6 frames, or the number after +): lets tests run without touching the PC.
const STICK: [&str; 10] = ["LX+", "LX-", "LY+", "LY-", "RX+", "RX-", "RY+", "RY-", "LT", "RT"];
fn push(p: &mut Pad, i: usize) { if i >= 8 { p.a[i - 8] = 1.0 } else { p.a[2 + i / 2] = if i % 2 == 0 { 1.0 } else { -1.0 } } }
pub fn name(n: &str) -> Option<usize> { NAMES.iter().chain(&STICK).position(|k| *k == n) }
/// Has the time for a press at a state passed? Those for the title and the choice of a character end with the orbit: they went on for up to 17 s, and one that fell on the director just opened launched the Tower, which lies under the cursor there
/// (all ten strays of 26 and 27 Dec 2026 had such a press, none of 207 starts without). Those for the orbit end when the live link has begun to steer: after every match their B four seconds later left the search the game had begun itself.
fn over(state: &str, base: u64, orbit: Option<u64>, steered: bool) -> bool { if state == "setup:orbit" { steered } else if state.starts_with("bootflow:") || state.starts_with("character:") { orbit.is_some_and(|o| o > base) } else { false } }
/// What a script's presses are timed by. The game's menus go by the clock, not by pictures, and after a slow picture the game makes up for 100 ms at most (pace.rs, catch_up); so does this. Counted in pictures of the rate asked for, as before 30 Dec 2026, a copy that drew 45
/// a second and was asked for 120 pushed the stick 1.4 s instead of 0.5, the cursor went past the characters and the test stood there for good (first press at 1656, 1701 and 1872 across; every start with 1581 or less got through). D1_PRESS_PICTURES=1: as before.
#[derive(Default)] struct Time { us: u64, last: Option<std::time::Instant>, /* state: its frame, our time then */ began: std::collections::BTreeMap<String, (u64, u64)>, pictures: bool }
static TIME: std::sync::Mutex<Time> = std::sync::Mutex::new(Time { us: 0, last: None, began: std::collections::BTreeMap::new(), pictures: false });
impl Time {
    fn read(&mut self) {
        let now = std::time::Instant::now(); let first = self.last.is_none(); if first { self.pictures = env("D1_PRESS_PICTURES").is_some_and(|x| x == "1"); } let by_pictures = kmd::frames() as u64 * 1_000_000 / pace::rate().max(1) as u64;
        if first || self.pictures { self.us = by_pictures; } else { self.pass(now.duration_since(self.last.unwrap()).as_micros() as u64); } self.last = Some(now);
    }
    fn pass(&mut self, us: u64) { self.us += us.min(100_000); }
    /// How long ago the game entered this state, at that frame; it counts from the first look after that.
    fn since(&mut self, state: &str, frame: u64) -> u64 {
        if state.is_empty() { return self.us } if self.pictures { return self.us.saturating_sub(frame * 1_000_000 / pace::rate().max(1) as u64) }
        match self.began.get(state) { Some(b) if b.0 == frame => self.us - b.1, _ => { self.began.insert(state.into(), (frame, self.us)); 0 } }
    }
}
/// Is a press due that begins `at` thirtieths of a second in and lasts `n`?
fn held(us: u64, at: u64, n: u64) -> bool { us * 30 >= at * 1_000_000 && us * 30 < (at + n) * 1_000_000 }
#[cfg(test)] mod time { use super::*;
    /// How long a push of 14 thirtieths lasts, in ms, when a picture takes so long.
    fn push(ms: u64) -> u64 { let mut t = Time::default(); t.since("character:signin", 7); let mut sum = 0; for _ in 0..4000 { t.pass(ms * 1000); if held(t.since("character:signin", 7), 70, 14) { sum += ms; } } sum }
    #[test] fn a_push_lasts_as_long_at_any_speed() { for ms in [4, 8, 16, 22, 33, 60] { let p = push(ms); assert!(p.abs_diff(467) <= ms, "{ms} ms a picture: {p}"); } }
    #[test] fn a_freeze_skips_no_press() { let mut t = Time::default(); t.since("s", 1); let mut n = 0; for _ in 0..100 { t.pass(5_000_000); n += held(t.since("s", 1), 95, 6) as u32; } assert!(n >= 1); }
    #[test] fn a_state_entered_again_counts_anew() { let mut t = Time::default(); assert_eq!(t.since("s", 1), 0); t.pass(50_000); assert_eq!(t.since("s", 1), 50_000); assert_eq!(t.since("s", 9), 0); t.pass(20_000); assert_eq!(t.since("s", 9), 20_000); assert_eq!(t.since("", 0), 70_000); }
}
fn script(p: &mut Pad) {
    for b in live::held(pace::beat()) { if b >= NAMES.len() { push(p, b - NAMES.len()); } else { p.b[b] = true; } }
    // Times are thirtieths of a second, after the start or after the game entered a state: A@character:signin/90.
    static S: std::sync::OnceLock<Vec<(usize, String, u64, u64)>> = std::sync::OnceLock::new();
    let list = S.get_or_init(|| env("D1_PRESS").unwrap_or_default().split(',').filter_map(|x| { let (b, r) = x.split_once('@')?; let (st, r) = r.split_once('/').unwrap_or(("", r)); let (f, n) = r.split_once('+').unwrap_or((r, "6"));
        Some((NAMES.iter().chain(&STICK).position(|k| *k == b)?, st.to_string(), f.parse().ok()?, n.parse().ok()?)) }).collect()); if list.is_empty() { return } let mut time = TIME.lock().unwrap(); time.read();
    for (b, state, at, n) in list {
        let Some(base) = gamelog::entered(state) else { continue }; if over(state, base, gamelog::entered("setup:orbit"), live::STEERS.load(Relaxed)) { continue } let b = *b;
        if held(time.since(state, base), *at, *n) { if state == "cleanup" && !gamelog::latest().starts_with("cleanup ") { continue } /* only as long as it stands there */ if b >= NAMES.len() { push(p, b - NAMES.len()); continue } p.b[b] = true; }
    }
}
/// Do keyboard and mouse belong to the game now: our window in front, or the live link's `keys`? Not while the live link presses gamepad buttons.
pub fn mine() -> bool { controls::faking() || env("D1_QUIET").is_none_or(|x| x == "focus") && unsafe { let w = vk::hwnd(); w != 0 && GetForegroundWindow() as usize == w } && window::held() && live::held(pace::beat()).is_empty() }
/// Was the controller in use at the last look? Then a nudged mouse does not take the game away from it between two looks (controls::act).
pub static PAD: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);
unsafe fn read() -> Pad {
    PAD.store(false, Relaxed); let mut p = Pad::default(); let win = if env("D1_QUIET").is_some_and(|x| x != "focus") { 0 } else { vk::hwnd() }; let c = if mem::blind() { None } else { controller() }; /* a copy without a window never looked at what came back; asking wakes up Wine's whole USB side */ // D1_QUIET: a test run ignores the person at the PC
    if win != 0 && GetForegroundWindow() as usize == win {
        let c = pad::read(c.map(|s| { let ax = |v: i16| (v as f32 / 32767.0).max(-1.0); Pad { b: XMASK.map(|m| s.buttons & m != 0), a: [s.lt as f32 / 255.0, s.rt as f32 / 255.0, ax(s.lx), ax(s.ly), ax(s.rx), ax(s.ry)] } })); let pad = c.as_ref().is_some_and(pad::used);
        if let Some(x) = c { p = x; padset::shape(&mut p); }
        PAD.store(pad, Relaxed); mouse::keys(); if window::held() && !acts::takes() { controls::read(&mut p, mouse::aiming()); }
        controls::device(if pad { Some(false) } else if controls::touched() { Some(true) } else { None });
    }
    if controls::faking() { if !acts::takes() { controls::read(&mut p, mouse::aiming()); } controls::device(Some(true)); } else if win == 0 && live::held(pace::beat()).len() > 0 { controls::device(Some(false)); }
    turns::picture(); let (x, y) = mouse::stick(); if x != 0.0 { p.a[2] = x; } if y != 0.0 { p.a[3] = y; }
    script(&mut p); eyes::watch(); director::tick(); search::tick(); if !cheap::on("pages") { pages::tick(&mut p); chat::tick(); } ZOOM.store(p.a[0] > 0.3 || acts::aims(), Relaxed); acts::EXTRA.store((p.b[4] as u32) << acts::MENU | (p.b[5] as u32) << acts::VIEW, Relaxed);
    static LAST: std::sync::Mutex<[bool; 14]> = std::sync::Mutex::new([false; 14]); let mut l = LAST.lock().unwrap();
    if *l != p.b { let on: Vec<_> = (0..14).filter(|&i| p.b[i]).map(|i| NAMES[i]).collect(); l!("INPUT buttons {on:?}"); if on.contains(&"A") && mouse::pointing() { let c = mouse::CURSOR.try_lock().map(|c| *c).unwrap_or_default(); l!("PAGES pressed at {:.0}, {:.0}", c.0, c.1); } *l = p.b; } p
}

// ---- objects ----
#[repr(C)] struct Obj { vt: *const [usize; 32], refs: AtomicU32, pad: Pad }
unsafe extern "system" fn add(t: *mut Obj) -> u32 { (*t).refs.fetch_add(1, Relaxed) + 1 }
unsafe extern "system" fn rel(t: *mut Obj) -> u32 { let n = (*t).refs.fetch_sub(1, std::sync::atomic::Ordering::AcqRel) - 1; if n == 0 { drop(Box::from_raw(t)); } n }
unsafe extern "system" fn none(_: P, a: *mut usize) -> i32 { if !a.is_null() { *a = 0; } 0 }
unsafe extern "system" fn iids(_: P, n: *mut u32, o: *mut P) -> i32 { *n = 0; *o = std::ptr::null_mut(); 0 }
unsafe extern "system" fn missing<const K: usize, const N: usize>(_: P, a: usize, b: usize) -> i32 { l!("NOT IMPLEMENTED {} slot {N} ({a:#x}, {b:#x})", ["gamepad list", "gamepad", "controller", "reading"][K]); E_NOTIMPL }
const ICONTROLLER: [u8; 16] = [0x56, 0xff, 0x76, 0x97, 0xfd, 0x9b, 0x81, 0x45, 0xad, 0x45, 0xb6, 0x45, 0xbb, 0xa5, 0x26, 0xd6];
unsafe extern "system" fn qi<const K: usize>(t: *mut Obj, g: *const [u8; 16], o: *mut P) -> i32 {
    if K == 1 && *g == ICONTROLLER { *o = make(2, Pad::default()); return 0 } add(t); *o = t as P; 0
}
macro_rules! table { ($k:literal: $($n:literal)*) => {{ let mut v = [none as *const () as usize; 32]; $( v[$n] = missing::<$k, $n> as *const () as usize; )*
    v[0] = qi::<$k> as *const () as usize; v[1] = add as *const () as usize; v[2] = rel as *const () as usize; v[3] = iids as *const () as usize; v }} }
unsafe fn make(k: usize, pad: Pad) -> P {
    static T: std::sync::OnceLock<[[usize; 32]; 4]> = std::sync::OnceLock::new();
    let t = T.get_or_init(|| {
        let mut l = table!(0: 8 9 10 11); l[6] = get_at as *const () as usize; l[7] = size as *const () as usize;
        let mut g = table!(1: 8 9 10 11 12); g[6] = vibrate as *const () as usize; g[7] = current as *const () as usize;
        let mut c = table!(2: 7 9 10 11 12); c[6] = id as *const () as usize; c[8] = user as *const () as usize;
        let mut r = table!(3: 6 7 28 29 30); macro_rules! put { ($f:ident $($n:literal)*) => { $( r[$n] = $f::<$n> as *const () as usize; )* } } put!(button 8 9 10 11 12 13 14 15 16 17 18 19 20 21); put!(axis 22 23 24 25 26 27); [l, g, c, r] });
    Box::into_raw(Box::new(Obj { vt: &t[k], refs: AtomicU32::new(1), pad })) as P
}
pub unsafe fn controller_object() -> P { make(2, Pad::default()) }
pub unsafe fn list() -> P { make(0, Pad::default()) }
unsafe extern "system" fn get_at(_: P, i: u32, o: *mut P) -> i32 { if i != 0 { return 0x8000000Bu32 as i32 } *o = make(1, Pad::default()); 0 }
unsafe extern "system" fn size(_: P, o: *mut u32) -> i32 { *o = 1; 0 }
unsafe extern "system" fn current(_: P, o: *mut P) -> i32 { *o = make(3, read()); 0 }
unsafe extern "system" fn id(_: P, o: *mut u64) -> i32 { *o = 1; 0 }
unsafe extern "system" fn user(_: P, o: *mut P) -> i32 { *o = probe("User"); 0 }
unsafe extern "system" fn button<const N: usize>(t: *mut Obj, o: *mut u8) -> i32 { *o = (*t).pad.b[N - 8] as u8; 0 }
unsafe extern "system" fn axis<const N: usize>(t: *mut Obj, o: *mut f32) -> i32 { *o = (*t).pad.a[N - 22]; 0 }
/// Four levels: left motor, right motor, left trigger, right trigger. XInput has the first two.
unsafe extern "system" fn vibrate(_: P, v: *const [f32; 4]) -> i32 {
    static LAST: AtomicU32 = AtomicU32::new(0); let k = padset::buzz(); let l = |x: f32| ((x.clamp(0.0, 1.0) * k).min(1.0) * 65535.0) as u32; let n = l((*v)[0]) | l((*v)[1]) << 16; let a = ACTIVE.load(Relaxed); let new = LAST.swap(n, Relaxed) != n;
    if new { pad::rumble((n >> 8) as u8, (n >> 24) as u8); }
    if a < 4 && new { let f = xinput(c"XInputSetState"); if f != 0 { let f: unsafe extern "system" fn(u32, *const u32) -> u32 = std::mem::transmute(f); f(a, &n); } } 0
}
