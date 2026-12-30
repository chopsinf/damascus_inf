// SPDX-License-Identifier: GPL-2.0-or-later
//! Keys and mouse buttons for the game's actions, two for each, chosen in a window of their own (F10, Controls). In menus the usual ones hold besides: click, Enter, Space accept;
//! right click, Esc, Backspace go back. Kept in user/controls.txt.
use super::*; use std::sync::{Mutex, atomic::{AtomicBool, AtomicU64}}; use input::Pad;
#[link(name = "user32")] extern "system" {
    pub fn GetAsyncKeyState(k: i32) -> i16; fn RegisterClassW(c: *const WndClass) -> u16; fn CreateWindowExW(ex: u32, c: *const u16, n: *const u16, st: u32, x: i32, y: i32, w: i32, h: i32, p: P, m: P, i: P, l: P) -> P; fn DestroyWindow(h: P) -> i32; fn DefWindowProcW(h: P, m: u32, w: usize, l: isize) -> isize;
    fn SetWindowTextW(h: P, t: *const u16) -> i32; fn SendMessageW(h: P, m: u32, w: usize, l: isize) -> isize; fn GetDlgItem(h: P, i: i32) -> P; fn LoadCursorW(i: P, n: usize) -> P; fn GetSystemMetrics(i: i32) -> i32; fn SetForegroundWindow(h: P) -> i32; fn SetFocus(h: P) -> P; fn GetDpiForWindow(h: P) -> u32; fn GetWindowRect(h: P, r: *mut [i32; 4]) -> i32;
    fn GetKeyNameTextW(l: i32, t: *mut u16, n: i32) -> i32; fn MapVirtualKeyW(k: u32, t: u32) -> u32; fn AdjustWindowRect(r: *mut [i32; 4], st: u32, m: i32) -> i32; fn ShowWindow(h: P, c: i32) -> i32; fn RedrawWindow(h: P, r: *const [i32; 4], g: P, f: u32) -> i32;
}
#[link(name = "gdi32")] extern "system" { fn CreateFontW(h: i32, w: i32, e: i32, o: i32, b: i32, i: u32, u: u32, s: u32, c: u32, p: u32, q: u32, k: u32, f: u32, n: *const u16) -> P; }
#[repr(C)] struct WndClass { style: u32, proc: unsafe extern "system" fn(P, u32, usize, isize) -> isize, a: i32, b: i32, inst: P, icon: P, cursor: P, bg: P, menu: P, name: *const u16 }
const WHEEL_UP: i32 = 0x100; const WHEEL_DOWN: i32 = 0x101; const N: usize = 27;
/// name in the file, what it is called, our keys, Destiny 2's keys
const ACTS: [(&str, &str, [i32; 2], [i32; 2]); N] = [("forward", "Move forward", [0x57, 0], [0x57, 0]), ("back", "Move back", [0x53, 0], [0x53, 0]), ("left", "Move left", [0x41, 0], [0x41, 0]), ("right", "Move right", [0x44, 0], [0x44, 0]),
    ("fire", "Fire", [1, 0], [1, 0]), ("aim", "Aim down sights", [2, 0], [2, 0]), ("reload", "Reload", [0x52, 0], [0x52, 0]), ("interact", "Interact, revive (hold)", [0x45, 0], [0x45, 0]), ("jump", "Jump", [0x20, 0], [0x20, 0]), ("crouch", "Crouch, slide", [0x43, 0x11], [0x43, 0x11]),
    ("sprint", "Sprint", [0x10, 0], [0x10, 0]), ("melee", "Melee", [0x46, 0], [0x56, 0]), ("grenade", "Grenade", [0x47, 0], [0x51, 0]), ("super", "Super", [0x5A, 0], [0x46, 0]), ("swap", "Primary / special weapon", [0x51, WHEEL_DOWN], [0x58, WHEEL_DOWN]), ("heavy", "Heavy weapon", [0x33, WHEEL_UP], [0x33, WHEEL_UP]),
    ("ghost", "Ghost, scoreboard", [0x09, 0], [0x09, 0]), ("character", "Character, menu", [0x4D, 0], [0x49, 0]), ("emote1", "Emote up", [0x26, 0], [0x26, 0]), ("emote2", "Emote down", [0x28, 0], [0x28, 0]), ("emote3", "Emote left", [0x25, 0], [0x25, 0]), ("emote4", "Emote right", [0x27, 0], [0x27, 0]), ("mark", "Highlight player", [0x54, 0], [0x54, 0]), ("loadouts", "Loadouts (character page)", [0x57, 0], [0x57, 0]),
    ("primary", "Primary weapon", [0x31, 0], [0x31, 0]), ("special", "Special weapon", [0x32, 0], [0x32, 0]), ("dodge", "Shadestep and the like", [5, 0], [5, 0])];
const FIRE: usize = 4; const AIM: usize = 5; const RELOAD: usize = 6; const CROUCH: usize = 9; const SPRINT: usize = 10; const SWAP: usize = 14; const HEAVY: usize = 15; const GHOST: usize = 16; const PRIMARY: usize = 24; const SPECIAL: usize = 25; const DODGE: usize = 26; const LOADOUTS: usize = 23;      // the last one: Up on the controller, W like it (the user, 27 Dec 2026). Only where a cursor is, so it may be the key for walking as well
#[derive(Clone, Copy)] struct Set { keys: [[i32; 2]; N], aim_toggle: bool, crouch_hold: bool, sprint_hold: bool, invert: bool, ads: f32, native: bool }
impl Set { const fn new() -> Set { let mut k = [[0; 2]; N]; let mut i = 0; while i < N { k[i] = ACTS[i].2; i += 1; } Set { keys: k, aim_toggle: false, crouch_hold: false, sprint_hold: false, invert: false, ads: 1.0, native: true } } }
static NOW: Mutex<Option<Set>> = Mutex::new(None); static WHEEL: [AtomicU64; 2] = [AtomicU64::new(0), AtomicU64::new(0)];
fn file() -> String { format!("{}\\controls.txt", env("D1_USER").unwrap_or(".".into())) }
fn set() -> Set {
    let mut s = NOW.lock().unwrap(); *s.get_or_insert_with(|| { std::fs::read_to_string(file()).map_or(Set::new(), |t| parsed(&t)) })
}
fn parsed(t: &str) -> Set {
    let mut o = Set::new(); let mut named = [false; N]; { for l in t.lines() { let w: Vec<&str> = l.split_whitespace().collect(); if w.len() < 2 { continue } let on = w[1] == "1";
        match w[0] { "aim_toggle" => o.aim_toggle = on, "crouch_hold" => o.crouch_hold = on, "sprint_hold" => o.sprint_hold = on, "invert" => o.invert = on, "native" => o.native = on, "aiming" => o.ads = w[1].parse().ok().filter(|x| (0.05..=3.0).contains(x)).unwrap_or(1.0), "ads" => if let Some(x) = w[1].parse::<f32>().ok() { o.ads = (x / 0.6).clamp(0.05, 3.0); },      // until 28 Dec 2026: 0.6 for every gun, now on top of the gun's own
            n => if let Some(i) = ACTS.iter().position(|a| a.0 == n) { named[i] = true; o.keys[i] = [0, 1].map(|j| w.get(j + 1).and_then(|x| x.parse().ok()).filter(|x| (0..=WHEEL_DOWN).contains(x)).unwrap_or(0)); } } } }
    // a file from before 1 and 2 were weapons of their own: the 1 of Destiny 2's keys, until then "the other weapon", becomes the primary; a key chosen for something else stays that
    if !named[PRIMARY] && named[SWAP] { let free = !o.keys.iter().any(|k| k.contains(&0x58)); for j in 0..2 { if o.keys[SWAP][j] == 0x31 { o.keys[SWAP][j] = if free { 0x58 } else { 0 }; } } }
    for i in [PRIMARY, SPECIAL, DODGE] { if !named[i] && (0..N).any(|a| a != i && o.keys[a].contains(&o.keys[i][0])) { o.keys[i][0] = 0; } } o
}
fn put(s: Set) {
    let mut t = String::new(); for (i, a) in ACTS.iter().enumerate() { t += &format!("{} {} {}\n", a.0, s.keys[i][0], s.keys[i][1]); } t += &format!("aim_toggle {}\ncrouch_hold {}\nsprint_hold {}\ninvert {}\naiming {:.2}\nnative {}\n", s.aim_toggle as u8, s.crouch_hold as u8, s.sprint_hold as u8, s.invert as u8, s.ads, s.native as u8);
    let _ = std::fs::write(file(), t); *NOW.lock().unwrap() = Some(s); ERA.fetch_add(2, Relaxed);
}
// for the page in the game (pages.rs)
pub fn names() -> Vec<&'static str> { ACTS.iter().map(|a| a.1).collect() }
pub unsafe fn key(i: usize, j: usize) -> String { called(set().keys[i][j]) }
pub fn asking() -> usize { ASKING.load(Relaxed) }
pub fn ask(id: usize) { ASKING.store(id, Relaxed); }
pub fn option(i: usize) -> bool { let s = set(); [s.aim_toggle, s.crouch_hold, s.sprint_hold, s.invert][i] }
pub fn flip(i: usize) { let mut s = set(); match i { 0 => s.aim_toggle ^= true, 1 => s.crouch_hold ^= true, 2 => s.sprint_hold ^= true, _ => s.invert ^= true } put(s); }
pub fn ads_step(d: f32) { let mut s = set(); s.ads = (s.ads + d).clamp(0.05, 3.0); put(s); }
pub fn preset(two: bool) { let mut s = set(); if two { for i in 0..N { s.keys[i] = ACTS[i].3; } } else { s.keys = Set::new().keys; } put(s); }
/// While aiming: slower by this; and is up down?
pub fn ads() -> f32 { set().ads }
pub fn invert() -> bool { set().invert }
/// Keys straight to the game's actions (acts.rs)? "native 0" in controls.txt: as gamepad buttons, the way back should something not work.
pub fn native() -> bool { set().native }
/// Each direction of the wheel is a key of its own (the user, 28 Dec 2026: scroll up and down hard to change weapons). A turn the other way ends the one before at once and is a press of its own, also where both lie on one action; notches in one direction count as one press until the wheel rests.
pub fn wheel(up: bool) { let (t, k) = (unsafe { GetTickCount64() }.max(1), !up as usize); if anew(WHEEL[k].load(Relaxed), WHEEL[1 - k].load(Relaxed), t) { TURNED[k].store(true, Relaxed); } WHEEL[1 - k].store(0, Relaxed); WHEEL[k].store(t, Relaxed); }
static TURNED: [AtomicBool; 2] = [const { AtomicBool::new(false) }; 2];
/// same, other: when the wheel last went this way and the other way (0: the turn is over).
fn anew(same: u64, other: u64, t: u64) -> bool { same == 0 || other != 0 || t >= same + 90 }
/// `keys CODE FRAMES ..` on the live link: as if these were held, to try the keys without a keyboard. (code, until this frame)
pub static FAKE: Mutex<Vec<(i32, u64)>> = Mutex::new(Vec::new());
pub fn faking() -> bool { let now = pace::beat(); FAKE.lock().is_ok_and(|f| f.iter().any(|x| now < x.1 + 60)) }
unsafe fn down(k: i32) -> bool { if FAKE.lock().is_ok_and(|f| f.iter().any(|x| x.0 == k && pace::beat() < x.1)) { return true } match k { 0 => false, _ if faking() => (0..256).contains(&k) && BRIEF[k as usize].load(Relaxed), k if k > 6 && k < 256 && (pages::typing() || chat::typing()) => false, 0x0D if chat::mine() => false, WHEEL_UP | WHEEL_DOWN => GetTickCount64() < WHEEL[(k - WHEEL_UP) as usize].load(Relaxed) + 90, _ => GetAsyncKeyState(k) < 0 || BRIEF[k as usize & 255].load(Relaxed) } }
/// The state of a key at the moment of asking misses one that went down and up between two askings (25 ms apart at 40 steps, more in a slow picture). So the window's own messages are kept as well: such a key counts as down for one asking.
static HITS: [AtomicU64; 256] = [const { AtomicU64::new(0) }; 256]; static BRIEF: [AtomicBool; 256] = [const { AtomicBool::new(false) }; 256];
/// With the mouse buttons swapped in Windows the messages name the swapped ones, GetAsyncKeyState the real ones: turned back here, or every aim would also fire.
pub fn pressed(m: u32, wp: usize, lp: isize) { let k = match m { 0x100 | 0x104 if lp & 0x4000_0000 == 0 => wp & 255, 0x201 | 0x203 => 1, 0x204 | 0x206 => 2, 0x207 | 0x209 => 4, 0x20b | 0x20d => if wp >> 16 & 1 != 0 { 5 } else { 6 }, _ => return }; let k = if k < 3 && unsafe { GetSystemMetrics(23) } != 0 { 3 - k } else { k }; HITS[k].store(unsafe { GetTickCount64() }.max(1), Relaxed); }
fn gather(now: u64) { for (h, b) in HITS.iter().zip(&BRIEF) { if h.load(Relaxed) != 0 || b.load(Relaxed) { let t = h.swap(0, Relaxed); b.store(t != 0 && now < t + 250, Relaxed); } } }
/// Straight to one weapon. The game only knows "the other one" (Y, when it is let go: from the heavy weapon that is the primary) and "heavy" (Y held for about 0.3 s). The weapon in the hand is read from the game; it changes only when the
/// old one is down, 0.4 s after Y, so what is on its way is kept here as well. Nothing is pressed for the weapon already there or coming, and from the heavy to the special weapon two taps follow each other at once.
struct Hands { want: Option<(u32, u64)>, coming: Option<(u32, u64)>, down: Option<u64>, up: u64, taps: u32, perhaps: u64 }      // perhaps: until then a heavy weapon that was asked for may still show; without ammunition for it none ever comes
impl Hands { const fn new() -> Hands { Hands { want: None, coming: None, down: None, up: 0, taps: 0, perhaps: 0 } }
    fn ask(&mut self, to: u32, t: u64) { self.want = Some((to, t)); self.taps = 0; }
    fn now(&mut self, slot: Option<u32>, t: u64) -> Option<u32> { if self.coming.is_some_and(|c| slot == Some(c.0) || t >= c.1) { self.coming = None; } self.coming.map(|c| c.0).or(slot) }
    /// The key for "the other one" was pressed.
    fn other(&mut self, slot: Option<u32>, t: u64) { let n = self.now(slot, t); self.want = None; self.down = None; self.coming = n.map(|n| ((n == 0) as u32, t + 900)); }
    /// Is Y down now?
    fn step(&mut self, slot: Option<u32>, t: u64) -> bool {
        let now = self.now(slot, t); if let Some(d) = self.down {
            let heavy = self.want.is_some_and(|w| w.0 == 2); if if heavy { t < d + 330 || slot != Some(2) && t < d + if slot.is_some() { 1000 } else { 700 } } else { t < d + TAP } { return true }
            self.down = None; self.up = t; if t >= d + 300 { if slot.is_some() { self.coming = None; self.perhaps = d + 850; if heavy && slot != Some(2) { self.want = None; } } else { self.coming = Some((2, t + 900)); self.want = None; } } else { self.coming = now.map(|n| ((n == 0) as u32, t + 900)); if now.is_none() { self.want = None; } } return false }
        let Some((to, at)) = self.want else { return false }; if t < self.perhaps && slot != Some(2) { return false } if now == Some(to) || t > at + 2000 || self.taps > 2 { self.want = None; return false } if t < self.up + 60 { return false } self.down = Some(t); self.taps += 1; true
    } }
/// A short press of Y, ms: the game swaps when it is let go, so every ms more is a later weapon.
const TAP: u64 = 50;
/// Has something become true just now?
fn again(was: &AtomicBool, now: bool) -> bool { !was.swap(now, Relaxed) && now }
/// How long, in ms, a short press counts at least, and at most (0: as long as it is held).
const fn length(i: usize) -> (u64, u64) { match i { HEAVY => (700, 0), RELOAD => (90, 120), SWAP => (TAP, TAP), 13 => (120, 0), _ => (60, 0) } }
/// Crouch pressed twice from one key: that is how the game asks for Shadestep and the Twilight Garrison's dodge (the user's wish, 28 Dec 2026). 50 ms each: longer than a step of the game (33 ms), so none of the three is missed.
/// from: when the first press begins; a crouch still held before that is let go first. None: not (or no longer) under way.
fn twice(from: u64, t: u64) -> Option<bool> { if from == 0 || t >= from + 150 { None } else { Some(t >= from && (t - from) / 50 != 1) } }
/// Does the key count now? down: it is held, since: ms since it went down, whole: it may be held as long as one likes.
fn counts(i: usize, down: bool, since: u64, pressed: bool, whole: bool) -> bool { let (least, most) = length(i); down && (most == 0 || whole || since < most) || pressed && since < least }
/// Swapping is cut short in a fight: Y held there is the heavy weapon. Where the game asks to HOLD Y it must not be: in every menu, and for the Ghost's "Go to Orbit", which is no menu (until 27 Dec 2026 nobody could get to orbit with the keyboard's Y).
/// Known by the game's picture of that button; and for six seconds after the Ghost was called, should the picture not be noticed, until a weapon, grenade or the like is used.
fn whole(fighting: bool, asked: bool, ghost: u64, now: u64) -> bool { !fighting || asked || now < ghost }
/// The weapon's key was taken for Y because the game's picture was there (it counts 0.4 s longer than it is seen). It is the weapon after all when the picture goes while it is held, or when it was only tapped.
fn weapon_after_all(held: bool, since: u64, asked: bool) -> bool { if held { !asked } else { since < 350 } }
/// Another weapon was asked for while the key that may be Y is down: that one counts, the last wish wins (29 Dec 2026: 4 and the wheel 0.03 s later brought the heavy weapon).
fn another(y: usize, edge: &[bool; N]) -> bool { !edge[y] && [SWAP, PRIMARY, SPECIAL, HEAVY].iter().any(|i| *i != y && edge[*i]) }
/// Which key is the held Y. Whoever has only the wheel or nothing at all for "Primary / special weapon" could not get to orbit (the user, 29 Dec 2026): then it is the key for the heavy weapon, which is a held Y on the controller too, or one of the other two weapons'. The wheel cannot be held.
fn held_y(keys: &[[i32; 2]; N]) -> usize { [SWAP, HEAVY, PRIMARY, SPECIAL].into_iter().find(|i| keys[*i].iter().any(|k| *k > 0 && *k < WHEEL_UP)).unwrap_or(SWAP) }
/// In the world, once a step of the game: the keys go to the game's actions as they are (acts.rs). No button is pressed, nothing is timed.
pub unsafe fn act() { let mut p = Pad::default(); read(&mut p, true); if touched() && !input::PAD.load(Relaxed) { device(Some(true)); } }
/// The keys' buttons in the game's table of actions. Reload, crouch, the weapons, the super and the special action are no buttons here.
const ON: [(usize, usize); 11] = [(FIRE, acts::RT), (8, acts::A), (SPRINT, acts::LS), (11, acts::RB), (12, acts::LB), (22, acts::RS), (18, acts::UP), (19, acts::DOWN), (20, acts::LEFT), (21, acts::RIGHT), (7, acts::X)];
/// aim: aiming until now (stays where the key switches it). orbit: the key for the other weapon is a held Y, for "Go to Orbit".
unsafe fn direct(s: &Set, held: &[bool; N], edge: &[bool; N], up: &[bool; N], aim: &mut bool, orbit: bool, t: u64) {
    static LAST: AtomicU64 = AtomicU64::new(0); static LOOK: AtomicU64 = AtomicU64::new(0); let used = |k: i32| s.keys.iter().any(|x| x.contains(&k)); let mut a = wishes(s, held, edge, up, aim, LAST.load(Relaxed), t); if edge[CROUCH] { LAST.store(t, Relaxed); }
    static OFF: AtomicU64 = AtomicU64::new(0); if up[SPRINT] { OFF.store(t, Relaxed); } a.calm &= just(OFF.load(Relaxed), t);
    let esc = !used(0x1B) && down(0x1B); if esc { a.slots |= 1 << acts::MENU; } if orbit { a.slots |= 1 << acts::Y; } if esc || orbit || moved(held, edge, up) { touch(); } acts::feed(a);
    let turn = |lo, hi| if used(lo) || used(hi) { 0 } else { down(hi) as i32 - down(lo) as i32 }; let (x, y) = (turn(0x4A, 0x4C), turn(0x4B, 0x49)); let was = LOOK.swap(t, Relaxed); if x != 0 || y != 0 { let n = ((t - was).min(50) as f32 * 3.0 / mouse::sens().max(0.05)) as i32; mouse::add(x * n, -y * n); touch(); }      // IJKL look: 150 degrees a second, as mouse movement
}
/// Only right after the sprint key was let go may walking rest to end the sprint (two steps do): the game marks the run of a titan's super like a sprint, and that one must not be touched (seen 29 Dec 2026).
fn just(off: u64, t: u64) -> bool { off != 0 && t < off + 400 }
/// Did somebody really use a key? The wishes alone do not tell: with "sprint while held", one key for reload and use, or an aim left switched on they are never empty, and a controller got nothing through (found in the review of 29 Dec 2026).
fn moved(held: &[bool; N], edge: &[bool; N], up: &[bool; N]) -> bool { held.iter().chain(edge).chain(up).any(|x| *x) }
fn wishes(s: &Set, held: &[bool; N], edge: &[bool; N], up: &[bool; N], aim: &mut bool, last: u64, t: u64) -> acts::Ask {
    let mut a = acts::Ask::NONE; for (i, b) in ON { a.hold |= (held[i] as u32) << b; a.hit |= (edge[i] as u32) << b; }
    if s.aim_toggle { if edge[AIM] { *aim = !*aim; } } else { *aim = held[AIM]; if edge[AIM] { a.hit |= 1 << acts::LT; } } a.hold |= (*aim as u32) << acts::LT;
    let walk = |p: usize, q: usize| held[p] as i32 as f32 - held[q] as i32 as f32; a.walk = [walk(0, 1), walk(2, 3)]; if a.walk[0] != 0.0 && a.walk[1] != 0.0 { a.walk = a.walk.map(|x| x * 0.5f32.sqrt()); }      // the game does not limit it: diagonal was 7.1 m/s, straight 5.4
    // Firing and aiming end a sprint, and only a new press begins one: the key counts anew after them, and also when it went down before the one for walking.
    let run = held[SPRINT] && held[0] && !held[1] && !held[FIRE] && !*aim; a.hold = a.hold & !(1 << acts::LS) | (run as u32) << acts::LS; a.hit &= !(1 << acts::LS); a.calm = s.sprint_hold && !held[SPRINT];
    a.shared = s.keys[RELOAD].iter().any(|k| *k != 0 && s.keys[7].contains(k));      // one key for both cannot tell them apart by itself: a short press reloads, as on the controller
    let mut once = |on: bool, b: u32| if on { a.once |= b; }; once(edge[RELOAD] && !a.shared, acts::RELOAD); once(edge[13], acts::SUPER); once(edge[SWAP] && ![PRIMARY, SPECIAL, HEAVY].iter().any(|i| edge[*i]), acts::SWAP);      // one key for both (the wheel): the weapon it names
    let twice = s.keys[DODGE] == [0, 0] && edge[CROUCH] && last != 0 && t < last + 167;      // nobody has to give up the special action for want of a key: without one, crouch twice as in the game
    once(edge[DODGE] || twice, acts::DODGE); if s.crouch_hold { if edge[CROUCH] { a.crouch = Some(!twice); } else if up[CROUCH] { a.crouch = Some(false); } } else { once(edge[CROUCH] && !twice, acts::CROUCH); }
    for (i, to) in [(PRIMARY, 0), (SPECIAL, 1), (HEAVY, 2)] { if edge[i] { a.weapon = Some(to); } }
    a.slots = a.hold | a.hit; for (i, b) in [(GHOST, acts::VIEW), (17, acts::MENU)] { a.slots |= ((held[i] || edge[i]) as u32) << b; } a
}
/// Buttons: 0 up 1 down 2 left 3 right 4 menu 5 view 6 LS 7 RS 8 LB 9 RB 10 A 11 B 12 X 13 Y.  Asked once a frame while the window is in front and the mouse is the game's.
pub unsafe fn read(p: &mut Pad, fighting: bool) {
    static HOLD: AtomicBool = AtomicBool::new(false); static CALLED: AtomicU64 = AtomicU64::new(0); static WAS: Mutex<([bool; N], [u64; N], bool, [u64; 3])> = Mutex::new(([false; N], [0; N], false, [0; 3])); let mut w = WAS.lock().unwrap(); let s = set(); let t = GetTickCount64(); gather(t); let mut on = [false; N]; let mut edge = [false; N]; let mut up = [false; N]; let turned = [TURNED[0].swap(false, Relaxed), TURNED[1].swap(false, Relaxed)];
    for i in 0..N { let d = down(s.keys[i][0]) || down(s.keys[i][1]); edge[i] = d && (!w.0[i] || turned[0] && s.keys[i].contains(&WHEEL_UP) || turned[1] && s.keys[i].contains(&WHEEL_DOWN)); up[i] = !d && w.0[i]; if edge[i] { w.1[i] = t; } w.0[i] = d; }
    if edge[GHOST] { CALLED.store(t + 6000, Relaxed); } if [FIRE, AIM, 11, 12, 13].iter().any(|i| edge[*i]) { CALLED.store(0, Relaxed); }
    let y = held_y(&s.keys); let asked = prompts::shown(3); if y != SWAP && another(y, &edge) { HOLD.store(false, Relaxed); } let had = HOLD.load(Relaxed) && !edge[y]; if edge[y] || !w.0[y] { HOLD.store(false, Relaxed); } if w.0[y] && (y == SWAP || edge[y] || had || !fighting) && whole(fighting, asked, if y == SWAP { CALLED.load(Relaxed) } else { 0 }, t) { HOLD.store(true, Relaxed); }      // once begun it lasts until the key is let go
    for i in 0..N { on[i] = counts(i, w.0[i], t - w.1[i], w.1[i] != 0, i == y && HOLD.load(Relaxed)); }
    if y != SWAP && fighting && had && weapon_after_all(w.0[y], t - w.1[y], asked) { HOLD.store(false, Relaxed); edge[y] = true; }
    if y != SWAP && HOLD.load(Relaxed) { p.b[13] = true; edge[y] = false; }      // asked for by the game: it is Y now and no weapon
    if on.iter().any(|x| *x) { touch(); }
    let menu = !fighting && mouse::pointing(); if menu { p.b[8] |= on[2] && !on[3]; p.b[9] |= on[3] && !on[2]; for i in 0..4 { on[i] = false; } p.b[0] |= on[LOADOUTS] && pages::character(); }     // a menu with a cursor: left and right turn the pages (as in Destiny 2), the mouse has the cursor
    if on[0] != on[1] { p.a[3] = if on[0] { 1.0 } else { -1.0 }; } if on[2] != on[3] { p.a[2] = if on[3] { 1.0 } else { -1.0 }; }
    let used = |k: i32| s.keys.iter().any(|x| x.contains(&k)); for (i, lo, hi) in [(4, 0x4A, 0x4C), (5, 0x4B, 0x49)] { if !used(lo) && !used(hi) { let d = down(hi) as i32 - down(lo) as i32; if d != 0 { p.a[i] = d as f32; } } }      // IJKL look as well
    for (i, b) in [(16, 5), (17, 4), (18, 0), (19, 1), (20, 2), (21, 3), (7, 12), (14, 13), (12, 8), (11, 9), (8, 10)] { p.b[b] |= on[i]; }
    static HANDS: Mutex<Hands> = Mutex::new(Hands::new()); static RUN: AtomicBool = AtomicBool::new(false); let mut hands = HANDS.lock().unwrap(); if !fighting { *hands = Hands::new(); RUN.store(false, Relaxed); }
    if !fighting {                                                                      // menus, and lying on the ground
        p.b[10] |= down(1) || down(0x0D) || down(0x20); p.b[11] |= down(2) || down(0x1B) || down(0x08); p.b[7] |= on[22]; if menu { if down(0x10) { p.a[0] = 1.0; } if down(0x11) { p.a[1] = 1.0; } } for (k, b) in [(0x26, 0), (0x28, 1), (0x25, 2), (0x27, 3)] { p.b[b] |= down(k); } w.2 = false; return }
    if acts::on() { let held = w.0; direct(&s, &held, &edge, &up, &mut w.2, HOLD.load(Relaxed), t); return }
    if on[FIRE] { p.a[1] = 1.0; } if s.aim_toggle { if edge[AIM] { w.2 = !w.2; } } else { w.2 = on[AIM]; } if w.2 { p.a[0] = 1.0; }
    p.b[12] |= on[RELOAD]; let slot = april::slot(); if edge[SWAP] { hands.other(slot, t); } for (i, to) in [(PRIMARY, 0), (SPECIAL, 1), (HEAVY, 2)] { if edge[i] { hands.ask(to, t); } } p.b[13] |= hands.step(slot, t);
    p.b[7] |= on[22]; if on[13] { p.b[8] = true; p.b[9] = true; } if !used(0x1B) { p.b[4] |= down(0x1B); }
    // the game crouches and sprints from one press to the next; to hold instead, press again on letting go
    if edge[CROUCH] || s.crouch_hold && up[CROUCH] { w.3[0] = t + 70; } if t < w.3[0] { p.b[11] = true; }
    static TWICE: AtomicU64 = AtomicU64::new(0); let from = TWICE.load(Relaxed); if edge[DODGE] && t >= from + 200 { TWICE.store(if t < w.3[0] + 50 { w.3[0] + 50 } else { t }, Relaxed); w.3[0] = 0; } if let Some(b) = twice(TWICE.load(Relaxed), t) { p.b[11] = b; }
    // Firing and aiming end a sprint: with the key still held it goes on after them, and the key may go down before the one for walking.
    let again = again(&RUN, w.0[SPRINT] && w.0[0] && !on[FIRE] && !w.2); if edge[SPRINT] || again && (s.sprint_hold || edge[0]) { w.3[1] = t + 70; } if t < w.3[1] { p.b[6] = true; } if s.sprint_hold && up[SPRINT] { w.3[2] = t + 60; } if t < w.3[2] { p.a[2] = 0.0; p.a[3] = 0.0; }
}
// ---- which button does what in the game ----
/// The game asks every frame which button layout is chosen (exe+0x603f80, 0 to 7) and whether bumpers and triggers are swapped (exe+0x603e90), and picks its button map by the answers.
/// Those settings are for the controller. Keyboard and mouse press the buttons of the standard layout, so while they are used the answers are "standard" and "not swapped".
static KEYS_LAST: AtomicBool = AtomicBool::new(true);      // until a controller is touched
unsafe fn chosen(who: u32, at: usize) -> u8 { if who > 3 || KEYS_LAST.load(Relaxed) { return 0 } let f: unsafe extern "system" fn(u32) -> *const u8 = std::mem::transmute(GetModuleHandleW(std::ptr::null()) as usize + 0x976b70); let p = f(who); if p.is_null() { 0 } else { *p.add(at) } }
unsafe extern "system" fn layout(who: u32) -> i32 { chosen(who, 0x11) as i8 as i32 }
unsafe extern "system" fn swapped(who: u32) -> u8 { chosen(who, 0x23) }
/// Are bumpers and triggers swapped in the game's own settings: is LB the one that aims?
pub unsafe fn bumpers() -> bool { swapped(0) != 0 }
/// Is the person on keyboard and mouse (and not a controller)?
/// The name of the key that opens the Enclave on the character page.
pub fn enclave() -> String { let k = set().keys[LOADOUTS].into_iter().find(|k| *k != 0); k.map_or("Up".into(), |k| unsafe { called(k) }) }
pub fn keys_last() -> bool { KEYS_LAST.load(Relaxed) }
/// Called with every reading of the input: Some(true) keyboard or mouse, Some(false) the controller, None neither.
pub fn device(keys: Option<bool>) { if let Some(k) = keys { if KEYS_LAST.swap(k, Relaxed) != k { l!("CONTROLS now {}", if k { "keyboard and mouse: standard buttons" } else { "the controller: as chosen in the game" }); } } }
pub unsafe fn install() {
    extern "system" { fn FlushInstructionCache(p: P, a: P, n: usize) -> i32; fn GetCurrentProcess() -> P; }
    let b = GetModuleHandleW(std::ptr::null()) as usize; const A: [u8; 8] = [0x40, 0x53, 0x48, 0x83, 0xec, 0x20, 0x8b, 0xd9]; const B: [u8; 7] = [0x48, 0x83, 0xec, 0x28, 0x83, 0xf9, 0x03]; let (p, q) = (b + 0x603f80, b + 0x603e90);
    if *(p as *const [u8; 8]) != A || *(q as *const [u8; 7]) != B { return l!("CONTROLS: unexpected game code, one layout for all") }
    for (at, f) in [(p, layout as *const () as usize), (q, swapped as *const () as usize)] { let mut j = [0u8; 12]; j[..2].copy_from_slice(&[0x48, 0xb8]); j[2..10].copy_from_slice(&f.to_le_bytes()); j[10..].copy_from_slice(&[0xff, 0xe0]);
        let mut o = 0; VirtualProtect(at as P, 12, 0x40, &mut o); *(at as *mut [u8; 12]) = j; VirtualProtect(at as P, 12, o, &mut o); FlushInstructionCache(GetCurrentProcess(), at as P, 12); }
}
/// Did keyboard or mouse do anything just now?
static TOUCHED: AtomicU64 = AtomicU64::new(0);
pub fn touch() { TOUCHED.store(unsafe { GetTickCount64() }, Relaxed); }
pub fn touched() -> bool { unsafe { GetTickCount64() < TOUCHED.load(Relaxed) + 60 } }
// ---- the window ----
static DLG: AtomicUsize = AtomicUsize::new(0); static ASKING: AtomicUsize = AtomicUsize::new(0); static FONT: AtomicUsize = AtomicUsize::new(0); static MADE: AtomicBool = AtomicBool::new(false);
unsafe fn called(k: i32) -> String {
    match k { 0 => "-".into(), 1 => "Left mouse".into(), 2 => "Right mouse".into(), 4 => "Middle mouse".into(), 5 => "Mouse 4".into(), 6 => "Mouse 5".into(), WHEEL_UP => "Wheel up".into(), WHEEL_DOWN => "Wheel down".into(),
        _ => { let e = matches!(k, 0x21..=0x28 | 0x2d | 0x2e | 0x5b | 0x5c | 0x6f | 0x90); let mut t = [0u16; 40]; let n = GetKeyNameTextW((MapVirtualKeyW(k as u32, 0) << 16) as i32 | if e { 1 << 24 } else { 0 }, t.as_mut_ptr(), 40); if n > 0 { String::from_utf16_lossy(&t[..n as usize]) } else { format!("Key {k}") } } }
}
unsafe fn text(h: P, id: usize, t: &str) { SetWindowTextW(GetDlgItem(h, id as i32), w(t).as_ptr()); }
unsafe fn show(h: P) {
    if h.is_null() { return }
    let s = set(); let ask = ASKING.load(Relaxed); for i in 0..N { for j in 0..2 { let id = 100 + 2 * i + j; text(h, id, &if ask == id { "press a key...".into() } else { called(s.keys[i][j]) }); } }
    for (id, on) in [(200, s.aim_toggle), (201, s.crouch_hold), (202, s.sprint_hold), (203, s.invert)] { SendMessageW(GetDlgItem(h, id), 0xf1, on as usize, 0); } text(h, 210, &format!("Mouse sensitivity: {:.2}", mouse::sens())); text(h, 211, &format!("While aiming: x {:.2}", s.ads));
}
unsafe extern "system" fn proc(h: P, m: u32, wp: usize, lp: isize) -> isize {
    if m == 0x10 { ASKING.store(0, Relaxed); DLG.store(0, Relaxed); DestroyWindow(h); return 0 }
    if m == 0x111 && wp >> 16 == 0 { let mut s = set(); let id = wp & 0xffff;
        l!("CONTROLS window: {id}"); match id { 100..=199 => { ASKING.store(id, Relaxed); SetFocus(h); } 200 => { s.aim_toggle ^= true; put(s); } 201 => { s.crouch_hold ^= true; put(s); } 202 => { s.sprint_hold ^= true; put(s); } 203 => { s.invert ^= true; put(s); }
            220 => mouse::faster(1.0 / 1.1), 221 => mouse::faster(1.1), 222 => { s.ads = (s.ads - 0.05).max(0.05); put(s); } 223 => { s.ads = (s.ads + 0.05).min(3.0); put(s); }
            230 => { s.keys = Set::new().keys; put(s); } 231 => { for i in 0..N { s.keys[i] = ACTS[i].3; } put(s); } 232 => { SendMessageW(h, 0x10, 0, 0); return 0 } _ => return 0 } show(h); return 0 }
    DefWindowProcW(h, m, wp, lp)
}
/// Every message of the window's thread passes here first: true while a key is being asked for and this was it.
pub unsafe fn taken(m: &[u64; 6]) -> bool {
    match chat::typed(m[1] as u32, m[2] as usize, m[3] >> 30 & 1 != 0) { 0 => {} 1 => return true, _ => { vk::TranslateMessage(m); return true } }
    if pages::typed(m[1] as u32, m[2] as usize) { if m[1] as u32 == 0x100 { vk::TranslateMessage(m); } return true }
    let id = ASKING.load(Relaxed); let h = DLG.load(Relaxed) as P; if id == 0 || h.is_null() && !pages::open() { return false } let (msg, wp) = (m[1] as u32, m[2] as usize);
    let k = match msg { 0x100 | 0x104 => match wp { 0x1b => { ASKING.store(0, Relaxed); show(h); return true } 0x2e => 0, 0x77 | 0x79 | 0x7a => return true, k => k as i32 }, 0x201 => 1, 0x204 => 2, 0x207 => 4, 0x20b => if wp >> 16 & 1 != 0 { 5 } else { 6 }, 0x20a => if (wp >> 16) as i16 > 0 { WHEEL_UP } else { WHEEL_DOWN }, _ => return false };
    let mut s = set(); let (i, j) = ((id - 100) / 2, (id - 100) % 2); if k != 0 { for (a, x) in s.keys.iter_mut().enumerate() { if (a, i) != (RELOAD, 7) && (a, i) != (7, RELOAD) && (a == i || a != LOADOUTS && i != LOADOUTS) { for y in x.iter_mut() { if *y == k { *y = 0; } } } } }      // a key does one thing; only reload and interact may share theirs
    s.keys[i][j] = k; put(s); ASKING.store(0, Relaxed); show(h); l!("CONTROLS {} is {}", ACTS[i].0, called(k)); true
}
pub unsafe fn open(owner: P) {
    let h = DLG.load(Relaxed) as P; if !h.is_null() { SetForegroundWindow(h); return } let inst = GetModuleHandleW(std::ptr::null()); let class = w("D1Controls");
    if !MADE.swap(true, Relaxed) { RegisterClassW(&WndClass { style: 3, proc, a: 0, b: 0, inst, icon: std::ptr::null_mut(), cursor: LoadCursorW(std::ptr::null_mut(), 32512), bg: 16 as P, menu: std::ptr::null_mut(), name: class.as_ptr() }); }
    let d = GetDpiForWindow(owner).max(96) as i32; let z = |x: i32| x * d / 96; let mut o = [0i32; 4]; GetWindowRect(owner, &mut o); let mut r = [0, 0, z(780), z(730)]; AdjustWindowRect(&mut r, 0x80C8_0000, 0); let (cw, ch) = (r[2] - r[0], r[3] - r[1]);
    let h = CreateWindowExW(0, class.as_ptr(), w("Controls").as_ptr(), 0x80C8_0000, (o[0] + o[2] - cw) / 2, ((o[1] + o[3] - ch) / 2).max(0), cw, ch, owner, std::ptr::null_mut(), inst, std::ptr::null_mut()); if h.is_null() { return } DLG.store(h as usize, Relaxed);
    let f = CreateFontW(-z(13), 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, 5, 0, w("Segoe UI").as_ptr()); FONT.store(f as usize, Relaxed);
    let add = |c: &str, t: &str, st: u32, id: usize, x: i32, y: i32, cw: i32, ch: i32| { let k = CreateWindowExW(0, w(c).as_ptr(), w(t).as_ptr(), 0x5000_0000 | st, z(x), z(y), z(cw), z(ch), h, id as P, inst, std::ptr::null_mut()); SendMessageW(k, 0x30, f as usize, 1); };
    for (i, a) in ACTS.iter().enumerate() { let y = 14 + 26 * i as i32; add("STATIC", a.1, 0x200, 0, 16, y, 170, 24); for j in 0..2 { add("BUTTON", "", 0, 100 + 2 * i + j, 190 + 118 * j as i32, y, 114, 24); } }
    let x = 450; for (i, (id, t)) in [(200, "Aim: press once, not hold"), (201, "Crouch: hold, not press once"), (202, "Sprint: hold, not press once"), (203, "Look up and down swapped")].into_iter().enumerate() { add("BUTTON", t, 2, id, x, 14 + 28 * i as i32, 300, 24); }
    for (i, id) in [210usize, 211].into_iter().enumerate() { let y = 146 + 34 * i as i32; add("STATIC", "", 0x200, id, x, y, 180, 26); add("BUTTON", "-", 0, 220 + 2 * i, x + 190, y, 40, 26); add("BUTTON", "+", 0, 221 + 2 * i, x + 234, y, 40, 26); }
    add("STATIC", "Click a field, then press the key, mouse button or wheel you want there. Esc: leave it. Delete: empty it.\r\n\r\nIn menus the mouse moves the cursor; click, Enter and Space accept; right click, Esc and Backspace go back; the keys for left and right (A and D) turn the pages.", 0, 0, x, 236, 300, 110);
    add("BUTTON", "Keys as at first", 0, 230, x, 360, 300, 30); add("BUTTON", "Keys as in Destiny 2", 0, 231, x, 396, 300, 30); add("BUTTON", "Done", 0, 232, x, 590, 300, 34); show(h); ShowWindow(h, 5); RedrawWindow(h, std::ptr::null(), std::ptr::null_mut(), 0x185); SetForegroundWindow(h);      // shown when complete, and painted at once: field by field it took seconds beside the running game
}

/// The key for a button icon of the game's texts (number after U+E000), as short as it goes; None: leave the icon. In a menu the mouse's buttons accept and go back.
/// `!`: the letter on a face button's disc, `#`: the disc (see prompts.rs).
pub fn key_of(icon: usize) -> Option<String> {
    // `@`: a round disc, `@` and a letter: the dark disc with that symbol cut out
    if !KEYS_LAST.load(Relaxed) { if let Some(b) = padset::icon(icon).filter(|_| mouse::aiming()) { return Some(padset::sign(b).into()) } return if pad::playstation() { Some(match icon { 0x20 | 0x21 => "@", 0 => "@x", 1 => "@o", 2 => "@s", 3 => "@t", 4 => "@m", 5 => "@v", 6 => "R2", 7 => "L2", 8 => "L1", 9 => "R1", _ => return None }.to_string()) } else { None } } let s = set(); let menu = !mouse::aiming(); let say = |t: &str| Some(t.to_string());
    let act = match icon { 0x20 | 0x21 => return say("#"), 0 if menu => return say("!LMB"), 1 if menu => return say("!Esc"), 6 if menu => return say("Ctrl"), 7 if menu => return say("Shift"), 8 if menu => 2, 9 if menu => 3,
        0 => 8, 1 => CROUCH, 2 => 7, 3 => held_y(&s.keys), 4 => 17, 5 => 16, 6 => FIRE, 7 => AIM, 8 => 12, 9 => 11, _ => return None };
    let k = s.keys[act].into_iter().find(|k| *k != 0 && (icon != 3 || *k < WHEEL_UP)).or(s.keys[act].into_iter().find(|k| *k != 0))?;      // the wheel cannot be held: the key beside it is named
    let t = match k { 1 => "LMB".into(), 2 => "RMB".into(), 4 => "MMB".into(), 5 => "M4".into(), 6 => "M5".into(), WHEEL_UP => "Whl+".into(), WHEEL_DOWN => "Whl-".into(), 0x10 => "Shift".into(), 0x11 => "Ctrl".into(), 0x12 => "Alt".into(), 0x14 => "Caps".into(), 0x09 => "Tab".into(), 0x1b => "Esc".into(), 0x20 => "Space".into(), _ => unsafe { called(k) } };
    Some(if icon < 6 { format!("!{t}") } else { t })
}
static ERA: AtomicU64 = AtomicU64::new(2);
/// Other buttons were chosen: the texts of the game show them.
pub fn changed() { ERA.fetch_add(2, Relaxed); }
/// Changes with the keys chosen, and with keyboard or controller used last.
pub fn era() -> u64 { (ERA.load(Relaxed) | KEYS_LAST.load(Relaxed) as u64) << 1 | mouse::aiming() as u64 | (pad::playstation() as u64) << 48 }
#[cfg(test)] mod tests { use super::*;
    /// Held for four seconds, asked every 16 ms: how long it counts.
    fn held(i: usize, whole: bool) -> u64 { (0..250u64).filter(|k| counts(i, true, k * 16, true, whole)).count() as u64 * 16 }
    #[test] fn orbit_can_be_held() { assert_eq!(held(SWAP, true), 4000); assert!(held(SWAP, false) <= 128); assert!(held(RELOAD, false) <= 128); assert_eq!(held(7, false), 4000); }
    /// The game's side as measured on 28 Dec 2026: Y let go before 300 ms: the other weapon (from the heavy one the primary), held longer: the heavy one; in the hand `lag` ms later. The keys: (ms, weapon). (weapon at the end, how often Y went down)
    fn played(keys: &[(u64, u32)], from: u32, every: u64, lag: u64) -> (u32, u32) { let mut h = Hands::new(); let (mut slot, mut aim, mut due, mut down, mut n) = (from, from, 0, None::<u64>, 0); let mut t = 1000; let mut k = keys.iter().peekable();
        while t < 6000 { if t >= due { slot = aim; } while let Some(x) = k.next_if(|x| t >= 1000 + x.0) { h.ask(x.1, t); }
            match (h.step(Some(slot), t), down) { (true, None) => { down = Some(t); n += 1; } (true, Some(d)) if t >= d + 300 && aim != 2 => { aim = 2; due = t + lag; } (false, Some(d)) => { if t < d + 300 { aim = (aim == 0) as u32; due = t + lag; } down = None; } _ => {} } t += every; } (slot, n) }
    #[test] fn straight_to_a_weapon() { for every in [4, 8, 16, 25, 33] { for lag in [30, 200, 350, 500] { for to in 0..3 { for from in 0..3 { let (s, n) = played(&[(0, to)], from, every, lag); assert_eq!(s, to, "{from} to {to}, every {every}, lag {lag}"); assert_eq!(n, if to == from { 0 } else if from == 2 && to == 1 { 2 } else { 1 }, "{from} to {to}, every {every}, lag {lag}"); } } } } }
    #[test] fn the_last_key_counts() { for every in [4, 8, 25] { for lag in [200, 350] { for from in 0..3 { for a in 0..3 { for b in 0..3 { for gap in [30, 100, 250, 400, 700] { let (s, _) = played(&[(0, a), (gap, b)], from, every, lag); assert_eq!(s, b, "from {from}, {a} then {b} after {gap}, every {every}, lag {lag}"); } } } } } } }
    #[test] fn the_wheel_there_and_back() {
        // up, up, down, up, a rest, up: (ms, up?) and whether it is a new press
        let (mut w, mut n) = ([0u64; 2], vec![]); for (t, up) in [(1000, true), (1030, true), (1050, false), (1070, true), (1300, true)] { let k = !up as usize; n.push(anew(w[k], w[1 - k], t)); w[1 - k] = 0; w[k] = t; } assert_eq!(n, [true, false, true, true, true]);
        // the other weapon each time, however fast
        let mut h = Hands::new(); let mut slot = 0; for i in 0..6u64 { let t = 1000 + i * 90; h.other(Some(slot), t); slot = h.now(Some(slot), t).unwrap(); assert_eq!(slot, (i % 2 == 0) as u32); }
    }
    #[test] fn one_key_for_two_presses() {
        assert_eq!([990, 1000, 1049, 1050, 1099, 1100, 1149, 1150].map(|t| twice(1000, t)), [Some(false), Some(true), Some(true), Some(false), Some(false), Some(true), Some(true), None]); assert_eq!(twice(0, 40), None);
        for start in 0..33 { let seen: Vec<bool> = (0..6).filter_map(|i| twice(1000, 1000 + start + i * 33)).collect(); assert_eq!(seen.windows(2).filter(|w| !w[0] && w[1]).count() + seen[0] as usize, 2, "step of the game from {start}"); }
        let s = parsed("swap 81 257\n"); assert_eq!(s.keys[DODGE], [5, 0]); let s = parsed("melee 5 0\n"); assert_eq!((s.keys[11], s.keys[DODGE]), ([5, 0], [0, 0]));      // an older file: Mouse 4, unless it is used
    }
    fn wish(s: &Set, held: &[usize], edge: &[usize], up: &[usize], last: u64) -> acts::Ask { let f = |l: &[usize]| std::array::from_fn::<bool, N, _>(|i| l.contains(&i)); wishes(s, &f(held), &f(edge), &f(up), &mut false, last, 1000) }
    #[test] fn a_sprint_ends_only_with_its_key() { assert_eq!([(0, 100), (1000, 1000), (1000, 1399), (1000, 1400), (1000, 9000)].map(|(o, t)| just(o, t)), [false, true, true, false, false]); }
    #[test] fn a_key_is_one_action() {
        let s = Set::new(); let a = wish(&s, &[RELOAD], &[RELOAD], &[], 0); assert_eq!((a.once, a.hold, a.slots), (acts::RELOAD, 0, 0)); let a = wish(&s, &[7], &[7], &[], 0); assert_eq!((a.once, a.hold, a.slots), (0, 1 << acts::X, 1 << acts::X));
        let a = wish(&s, &[DODGE], &[DODGE], &[], 0); assert_eq!((a.once, a.hold, a.crouch), (acts::DODGE, 0, None)); assert_eq!(wish(&s, &[13], &[13], &[], 0).once, acts::SUPER); assert_eq!(wish(&s, &[HEAVY, PRIMARY], &[HEAVY], &[], 0).weapon, Some(2)); let a = wish(&s, &[SWAP, SPECIAL], &[SWAP, SPECIAL], &[], 0); assert_eq!((a.once, a.weapon), (0, Some(1)));
        assert!(parsed("").native && !parsed("native 0\n").native);
        let w = wish(&s, &[0, 2], &[], &[], 0).walk; assert!((w[0].hypot(w[1]) - 1.0).abs() < 1e-5 && w[0] > 0.0 && w[1] > 0.0); let w = wish(&s, &[1, 3], &[], &[], 0).walk; assert!((w[0].hypot(w[1]) - 1.0).abs() < 1e-5 && w[0] < 0.0 && w[1] < 0.0); assert_eq!([&[SPRINT][..], &[SPRINT, 0], &[SPRINT, 0, FIRE], &[SPRINT, 0, AIM], &[SPRINT, 0, 2]].map(|h| wish(&s, h, &[], &[], 0).hold >> acts::LS & 1), [0, 1, 0, 0, 1]); assert_eq!(wish(&s, &[0, 1], &[], &[], 0).walk, [0.0, 0.0]); assert_eq!(wish(&s, &[GHOST], &[], &[], 0).slots, 1 << acts::VIEW);
        assert_eq!(wish(&s, &[CROUCH], &[CROUCH], &[], 900).once, acts::CROUCH);      // two fast presses of crouch stay two of crouch, while the special action has a key
    }
    #[test] fn crouch_as_a_state_and_without_a_special_key() {
        let mut s = Set::new(); s.crouch_hold = true; assert_eq!((wish(&s, &[CROUCH], &[CROUCH], &[], 0).crouch, wish(&s, &[], &[], &[CROUCH], 0).crouch, wish(&s, &[CROUCH], &[], &[], 0).crouch), (Some(true), Some(false), None)); s.keys[DODGE] = [0, 0]; let a = wish(&s, &[CROUCH], &[CROUCH], &[], 900); assert_eq!((a.once, a.crouch), (acts::DODGE, Some(false))); s.crouch_hold = false;
        assert_eq!([0, 800, 850].map(|l| wish(&s, &[CROUCH], &[CROUCH], &[], l).once), [acts::CROUCH, acts::CROUCH, acts::DODGE]); s.keys[RELOAD] = s.keys[7]; let a = wish(&s, &[7, RELOAD], &[7, RELOAD], &[], 0); assert_eq!((a.shared, a.once), (true, 0)); }
    #[test] fn no_heavy_ammunition() { for at in [1400, 2100, 2500] { let mut h = Hands::new(); h.ask(2, 1000); let (mut n, mut was, mut asked) = (0, false, false); for t in (1000..4500).step_by(10) { if t >= at && !asked { asked = true; h.ask(0, t); } let y = h.step(Some(0), t); n += (y && !was) as u32; was = y; } assert_eq!(n, 1, "3, then 1 at {at}: the primary stays"); } }
    #[test] fn without_knowing_the_slot() { let mut h = Hands::new(); h.ask(2, 1000); assert!(h.step(None, 1000) && h.step(None, 1690) && !h.step(None, 1700) && !h.step(None, 1800)); h.ask(1, 3000); assert!(h.step(None, 3000) && h.step(None, 3049) && !h.step(None, 3050) && !h.step(None, 3200)); }
    #[test] fn a_sprint_goes_on() { let r = AtomicBool::new(false); assert_eq!([true, true, false, false, true, true, false, true].map(|n| again(&r, n)), [true, false, false, false, true, false, false, true]); }
    #[test] fn a_key_between_two_askings() { pressed(0x100, 0x46, 0); pressed(0x100, 0x47, 0x4000_0000); let t = unsafe { GetTickCount64() }; gather(t); assert!(BRIEF[0x46].load(Relaxed) && !BRIEF[0x47].load(Relaxed)); gather(t); assert!(!BRIEF[0x46].load(Relaxed)); pressed(0x100, 0x46, 0); gather(t + 5000); assert!(!BRIEF[0x46].load(Relaxed)); }
    #[test] fn files_from_before() {
        let s = parsed("swap 81 257\nheavy 51 256\nads 0.60\n"); assert_eq!((s.keys[SWAP], s.keys[PRIMARY], s.keys[SPECIAL]), ([81, 257], [0x31, 0], [0x32, 0])); assert!((s.ads - 1.0).abs() < 1e-4);
        let s = parsed("swap 49 257\n"); assert_eq!((s.keys[SWAP], s.keys[PRIMARY]), ([0x58, 257], [0x31, 0])); let s = parsed("melee 50 0\n"); assert_eq!((s.keys[11], s.keys[SPECIAL]), ([50, 0], [0, 0])); let s = parsed("primary 0 0\nspecial 5 0\naiming 0.80\n"); assert_eq!((s.keys[PRIMARY], s.keys[SPECIAL]), ([0, 0], [5, 0])); assert!((s.ads - 0.8).abs() < 1e-4); }
    #[test] fn a_tap_still_counts() { assert!(counts(SWAP, false, 40, true, true)); assert!(!counts(SWAP, false, 100, true, true)); assert!(!counts(SWAP, false, 40, false, false)); }
    #[test] fn only_real_keys_take_the_controller_away() {
        let no = [false; N]; for s in ["sprint_hold 1\n", "aim_toggle 1\n", "crouch_hold 1\n", ""] { let _ = parsed(s); assert!(!moved(&no, &no, &no)); }
        let mut one = no; one[FIRE] = true; assert!(moved(&one, &no, &no) && moved(&no, &one, &no) && moved(&no, &no, &one));
    }
    #[test] fn the_last_weapon_key_wins() { let e = |l: &[usize]| { let mut x = [false; N]; l.iter().for_each(|i| x[*i] = true); x }; assert_eq!([another(HEAVY, &e(&[])), another(HEAVY, &e(&[HEAVY])), another(HEAVY, &e(&[SPECIAL])), another(HEAVY, &e(&[FIRE]))], [false, false, true, false]); }
    #[test] fn a_tap_is_still_the_weapon() { assert_eq!([weapon_after_all(true, 100, true), weapon_after_all(true, 200, false), weapon_after_all(false, 120, true), weapon_after_all(false, 900, true)], [false, true, true, false]); }
    #[test] fn a_key_for_orbit() {
        let s = |x: &str| held_y(&parsed(x).keys); assert_eq!(s("swap 81 257\nheavy 51 256\n"), SWAP); assert_eq!(s("swap 0 0\nheavy 52 0\nprimary 256 0\nspecial 257 0\n"), HEAVY);      // the second: the user's own
        assert_eq!(s("swap 257 0\nheavy 256 0\nprimary 49 0\nspecial 50 0\n"), PRIMARY); assert_eq!(s("swap 0 0\nheavy 0 0\nprimary 256 0\nspecial 257 0\n"), SWAP); }
    #[test] fn where_it_may_be_held() { assert!(whole(false, false, 0, 9)); assert!(whole(true, true, 0, 9)); assert!(whole(true, false, 10, 9)); assert!(!whole(true, false, 0, 9)); }
}
