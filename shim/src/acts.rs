// SPDX-License-Identifier: GPL-2.0-or-later
//! Keyboard and mouse buttons straight to the game's own actions. The game turns buttons into actions with a table (class 0x80802aaa in xboxone_client_startup_global): for each situation (on foot, sword, Sparrow, turret ..) and button
//! lists of actions: on the press, while held, on letting go, after holding, on a second press. A gamepad has to share few buttons between many actions and needs those gestures; a key does not. For each key the wanted list is run here
//! at once, by the game's own routine for one entry, after the game has read its buttons; for the table the buttons stay empty. So Shadestep is the action behind "crouch twice", reload the one behind "X let go early".
//! Walking goes to the two numbers the game's own keyboard path fills (exe+0x933fc0), and like that path the button slots of the player's input are filled as well: the Ghost, the character page and the "hold" prompts read those.
//! Filling slots after the game's own update was first done by Project Tiger (GPL-2.0-or-later, native/src/d1mouse.c). D1_KEYS=pad, or the line "native 0" in user/controls.txt (read when the game starts): keys and mouse as before, on gamepad buttons.
use super::*; use std::sync::{Mutex, OnceLock, atomic::{AtomicBool, AtomicU64}};
pub const LT: usize = 0; pub const RT: usize = 1; pub const UP: usize = 2; pub const DOWN: usize = 3; pub const LEFT: usize = 4; pub const RIGHT: usize = 5; pub const MENU: usize = 6; pub const VIEW: usize = 7; pub const LS: usize = 8; pub const RS: usize = 9; pub const A: usize = 10; pub const B: usize = 11; pub const X: usize = 12; pub const Y: usize = 13; pub const LB: usize = 14; pub const RB: usize = 15;
/// The lists of one button in the table: where the number of entries stands (the entries' distance 8 further).
const PRESS: usize = 0x10; const LET_GO: usize = 0x20; const HELD: usize = 0x38; const AGAIN: usize = 0x60; const HELD_FOR: usize = 0x78; const LONG: usize = 0x88; const LATE: usize = 0x98; const EARLY: usize = 0xa8;
/// Wishes for one step of the game. hold: buttons whose key is down (bit = button; X is "interact" only); hit: went down since the last step, even if it is up again; walk: forward, left; once: actions of one moment;
/// slots: what the game's screens and prompts see as held; shared: one key for reload and interact; crouch: wanted state;
/// calm: no sprint now, though the game would go on with one.
#[derive(Clone, Copy, PartialEq, Debug)] pub struct Ask { pub hold: u32, pub hit: u32, pub walk: [f32; 2], pub once: u32, pub weapon: Option<u32>, pub slots: u32, pub shared: bool, pub calm: bool, pub crouch: Option<bool> }
impl Ask { pub const NONE: Ask = Ask { hold: 0, hit: 0, walk: [0.0; 2], once: 0, weapon: None, slots: 0, shared: false, calm: false, crouch: None }; }
pub const RELOAD: u32 = 1; pub const CROUCH: u32 = 2; pub const DODGE: u32 = 4; pub const SUPER: u32 = 8; pub const SWAP: u32 = 16;
static ASK: Mutex<Ask> = Mutex::new(Ask::NONE); static READY: AtomicBool = AtomicBool::new(false); static STEPS: AtomicU64 = AtomicU64::new(0); static AIMS: AtomicBool = AtomicBool::new(false);
type Step = unsafe extern "system" fn(); type Part = unsafe extern "system" fn(usize, *mut f32, *mut u8);
fn base() -> usize { static B: OnceLock<usize> = OnceLock::new(); *B.get_or_init(|| unsafe { GetModuleHandleW(std::ptr::null()) as usize }) }
/// Is this way switched on, and did it find the game's code?
pub fn on() -> bool { READY.load(Relaxed) }
/// Does it have the keys now: in the world, with our window in front and no page of ours over it?
pub fn takes() -> bool { on() && mouse::aiming() && !pages::open() && input::mine() }
/// Menu and view that the shim itself presses (input.rs; bits as in Ask.slots): they still reach the game while the slots are the keys'.
pub static EXTRA: AtomicU32 = AtomicU32::new(0);
pub fn aims() -> bool { AIMS.load(Relaxed) }
/// New wishes; what happened between two steps of the game adds up, so that a short press is never lost.
pub fn feed(n: Ask) { let mut a = ASK.lock().unwrap(); *a = added(*a, n); }
fn added(a: Ask, n: Ask) -> Ask { Ask { hit: a.hit | n.hit, once: a.once | n.once, weapon: n.weapon.or(a.weapon), crouch: n.crouch.or(a.crouch), ..n } }
// ---- the game's own records ----
/// Reads something of the game's by copying it, the system looks after the address: while a match loads, a body dies or a map goes, any place of its tables may be empty, null or given back. None: nothing there.
unsafe fn get<T: Copy>(a: usize) -> Option<T> { if !(0x1_0000..0x7fff_ffff_0000).contains(&a) { return None } let mut x = std::mem::MaybeUninit::<T>::zeroed(); let b = std::slice::from_raw_parts_mut(x.as_mut_ptr() as *mut u8, std::mem::size_of::<T>()); if scan::copy(a, b) { Some(x.assume_init()) } else { None } }
unsafe fn q(a: usize) -> Option<usize> { get(a) }
/// What lies behind a place in one of the game's tables. An empty place gives nothing at all (0): a body that was asked for while one was still coming into a match ended the game twice on the user's PC, 29 Dec 2026, 02:04 and 02:08 (0.1.15).
fn behind(o: usize, back: usize, mask: i32) -> Option<usize> { let x = o.wrapping_sub(back & mask as isize as usize); if o < 0x10000 || x < 0x10000 { None } else { Some(x) } }
/// Row n of a table: rows of `size` bytes from `at` on, in each at +8 how far the thing itself lies before it.
unsafe fn row(at: usize, size: u32, mask: i32, n: usize) -> Option<usize> { if at < 0x1_0000 { return None } let o = at.wrapping_add(n.wrapping_mul(size as usize)); behind(o, q(o.wrapping_add(8))?, mask) }
/// A piece of the game's data from its handle and distance.
unsafe fn piece(h: u32, p: usize) -> Option<usize> { if h == u32::MAX { return None } let e = (h as i32 >> 13) as u32; let k = ((e >> 18 | 0x3ff) & (e & 0xffff)) as usize; let t = q(q(base() + 0x186d528)?)?.wrapping_add(64 * k);
    row(q(t.wrapping_add(0x10))?, get(t.wrapping_add(0x30))?, get(t.wrapping_add(0x34))?, (h & 0x1fff) as usize).map(|x| x.wrapping_add(p)).filter(|x| get::<[u8; 0xc0]>(*x).is_some()) }
/// What the table says for a button now, and for the two of the super together.
unsafe fn button(c: usize, b: usize) -> Option<usize> { let s = c + 0xb0 + 0x30 * b; piece(get(s + 8)?, q(s + 0x10)?) }
unsafe fn both(c: usize) -> Option<usize> { let l = (c + 0x4a8).wrapping_add(q(c + 0x4a8)?); let e = (0..q(c + 0x4a0)?.min(8)).map(|i| l.wrapping_add(0x48 * i)).find(|e| get::<[u8; 2]>(e.wrapping_add(0x10)) == Some([LB as u8, RB as u8]))?; piece(get(e.wrapping_add(0x28))?, q(e.wrapping_add(0x30))?) }
/// Runs a list. An entry may claim the press for itself: then nothing else of this button counts until it is let go.
unsafe fn list(c: usize, o: *mut u8, p: usize, at: usize, only: &mut usize) -> bool {
    let f: unsafe extern "system" fn(usize, f32, usize, *mut u8) -> u8 = std::mem::transmute(base() + 0x109cbf0); let (Some(n), Some(d)) = (q(p + at), q(p + at + 8)) else { return false }; let first = (p + at + 0x18).wrapping_add(d); let mut any = false;
    for i in 0..n.min(16) { let e = first.wrapping_add(16 * i); if *only != 0 && *only != e { continue } let Some([to, _]) = get::<[usize; 2]>(e) else { break }; if to == 0 || get::<[u32; 4]>(e.wrapping_add(to)).is_none() { continue } if f(c, 1.0, e, o) != 0 { any = true; if *((e + 8) as *const u8) != 0 && *only == 0 { *only = e; } } } any }
/// One key on one button: since when it is down, which entry has claimed it, the button's place in the table then, held for long?
#[derive(Clone, Copy)] struct Key { since: u64, only: usize, at: usize, long: bool }
const UP_KEY: Key = Key { since: 0, only: 0, at: 0, long: false };
/// What a button's key does in this step: the lists to run, in the game's order (exe+0x109c2f0), without those that are gestures.
fn due(k: &Key, down: bool, t: u64, hold: u64, early: bool) -> Vec<usize> { let mut l = vec![];
    if down { if k.since == 0 { l.push(PRESS); } else if t >= k.since + hold { if !k.long { l.push(HELD_FOR); } l.push(LONG); } l.push(HELD); }
    else if k.since != 0 && k.only == 0 { if k.long { l.push(LATE); } else if early { l.push(EARLY); } l.push(LET_GO); } l }
/// Crouch as long as the key is held: the game only knows "the other way", so it is asked for that until the body is as wanted, for a second after the key moved and never again within a quarter of a second (the body follows a little later). Only then is the body looked at; and what was wanted ends with the life it was wanted in.
struct Stand { want: bool, until: u64, next: u64 }
static STAND: Mutex<Stand> = Mutex::new(Stand { want: false, until: 0, next: 0 });
impl Stand { fn step(&mut self, new: Option<bool>, is: impl FnOnce() -> Option<bool>, t: u64) -> bool { if let Some(w) = new { self.want = w; self.until = t + 1000; } if t >= self.until || t < self.next || is().is_none_or(|i| i == self.want) { return false } self.next = t + 250; true } }
unsafe extern "system" fn first(c: usize, i: *mut f32, o: *mut u8) {
    if *((c + 0x90) as *const i32) == 1 && takes() && controls::keys_last() { std::ptr::write_bytes(i.add(16), 0, 21); }      // the table sees no buttons: what the keys want is run below
    let f: Part = std::mem::transmute(base() + 0x109bcd0); f(c, i, o)
}
unsafe extern "system" fn last(c: usize, i: *mut f32, o: *mut u8) {
    let f: Part = std::mem::transmute(base() + 0x109c230); f(c, i, o); if *((c + 0x90) as *const i32) != 1 || !on() { return } STEPS.fetch_add(1, Relaxed);
    static KEYS: Mutex<[Key; 16]> = Mutex::new([UP_KEY; 16]); let mut keys = KEYS.lock().unwrap(); let t = GetTickCount64().max(1);
    let mine = takes() && controls::keys_last(); if !mine { STAND.lock().unwrap().until = 0; *LATER.lock().unwrap() = None; *AGAIN_SWAP.lock().unwrap() = None; if keys.iter().all(|k| k.since == 0) { *ASK.lock().unwrap() = Ask::NONE; return } }      // nobody at the keys, a controller, loading, dead: nothing of the game's is looked at
    let a = { let mut l = ASK.lock().unwrap(); if !mine { *l = Ask::NONE; } let a = *l; *l = Ask { hit: 0, once: 0, weapon: None, crouch: None, ..a }; a };
    let mut told = vec![]; let log = LOG.load(Relaxed);
    for (b, k) in keys.iter_mut().enumerate() {
        let down = (a.hold | a.hit) >> b & 1 != 0; if !down && k.since == 0 { continue } let Some(p) = button(c, b) else { *k = if down { Key { since: t, only: usize::MAX, at: 0, long: false } } else { UP_KEY }; continue };
        if k.since != 0 && k.at != p { k.only = usize::MAX; }      // another situation (onto a Sparrow, a sword in the hand): a key still down counts again after it was let go, as the game has it
        let hold = (get::<f32>(p + 0x70).unwrap_or(0.3) * 1000.0) as u64; for x in due(k, down, t, hold, b == X && a.shared) { if list(c, o, p, x, &mut k.only) && log && x != HELD && x != LONG { told.push((b, x)); } }
        if down { if k.since == 0 { k.since = t; k.at = p; } k.long = t >= k.since + hold; } else { *k = UP_KEY; } }
    let mut one = |p: Option<usize>, l: &[usize]| { let mut only = 0; if let Some(p) = p { for x in l { if list(c, o, p, *x, &mut only) { if log { told.push((99, *x)); } if only != 0 { break } } } } };
    if a.once & CROUCH != 0 || STAND.lock().unwrap().step(a.crouch, || crouched(), t) { one(button(c, B), &[PRESS]); } if a.once & RELOAD != 0 { one(button(c, X), &[EARLY]); } if a.once & DODGE != 0 { one(button(c, B), &[AGAIN]); }
    if a.once & SUPER != 0 { one(both(c), &[PRESS]); } let was = wanted(); if a.once & SWAP != 0 { one(button(c, Y), &[PRESS, EARLY]); }
    { let mut g = GHOST.lock().unwrap(); let empty = april::slot().is_none(); *g = ghost(*g, a.slots >> VIEW & 1 != 0, empty, t); let mut l = AGAIN_SWAP.lock().unwrap(); if a.weapon.is_some() { *l = None; } else if a.once & SWAP != 0 { *l = was.filter(|_| *g != 0 && empty).map(|w| (w, t)); }
      if let Some((w, from)) = *l { match swap_now(w, from, wanted(), t) { None => *l = None, Some(true) => { let f: unsafe extern "system" fn(usize, u32) = std::mem::transmute(base() + 0x47e4a0); f(c, 1); if wanted() != Some(w) { *l = None; } } Some(false) => {} } } }
    { let mut l = LATER.lock().unwrap(); if let Some(w) = a.weapon { let done = weapon(c, w); *l = later(w, done, !done && april::slot().is_none(), t); if log { told.push((100, w as usize)); } } else if let Some((w, end)) = *l { if a.once & SWAP != 0 || t >= end || weapon(c, w) { *l = None; } } }
    // X held means both to the game: use (+0x78 bit 1) and reload (bit 0). The key for "use" says only the first.
    let bits = (c + 0x4c4) as *mut u32; if mine && a.hold >> X & 1 != 0 && *bits >> 16 & 1 != 0 && !a.shared { *bits &= !(1 << 16); *(o.add(0x78) as *mut u32) |= 2; }
    if !told.is_empty() { l!("ACTS step {} {told:x?} actions {:x}", STEPS.load(Relaxed), *((c + 0x4c4) as *const u32)); }
}
/// The body whose aim the game asks for (mouse.rs), the one `me` on the live link names.
unsafe fn body() -> Option<usize> { if mouse::AIM.load(Relaxed) == 0 || !mouse::aiming() { return None } let (b, n) = (base(), mouse::BODY.load(Relaxed)); let x = row(q(b + 0x15bdd78)?, get(b + 0x15bdd80)?, get(b + 0x15bdd98)?, n);
    if x.is_none() { static LAST: AtomicU64 = AtomicU64::new(u64::MAX); if LAST.swap(n as u64, Relaxed) != n as u64 { l!("ACTS place {n:x} is empty: no body now"); } } x }
/// Both found by comparing the body's memory in a match, 28 Dec 2026: how far it is crouched (1, upright 0; checked against the height of the head on 29 Dec), and whether it sprints.
unsafe fn crouched() -> Option<bool> { get::<f32>(body()? + 0xbd0).map(|x| x > 0.5) }
unsafe fn sprints() -> bool { body().and_then(|b| get::<u8>(b + 0xa30)).is_some_and(|x| x != 0) }
/// Straight to one weapon, with the game's own routine (exe+0x47e4a0: 1 = the other of primary and special, 2 = heavy; it knows when no weapon may be changed or there is none). It changes the wanted weapon (exe+0x19dd8d0, +0x88) as
/// seen from the one wanted now; so that is set to the neighbour first, and back if the game refuses. The hands follow in their own time, and a new wish on the way counts at once.
unsafe fn weapon(c: usize, to: u32) -> bool {
    let Some((w, was)) = q(base() + 0x19dd8d0).and_then(|w| Some((w + 0x88, get::<u32>(w.wrapping_add(0x88))?))) else { return true }; let w = w as *mut u32; if was == to { return true } let f: unsafe extern "system" fn(usize, u32) = std::mem::transmute(base() + 0x47e4a0);
    if to == 2 { f(c, 2) } else { let from = 1 - to; *w = from; f(c, 1); if *w == from { *w = was; } }
    *w == to
}
/// The game refuses every weapon while the Ghost is being put away, about 0.4 s, and a short press was lost (29 Dec 2026). So with no weapon in the hand a refused wish is kept for 0.8 s and asked again at every step. With a weapon in the hand a no is a no.
static LATER: Mutex<Option<(u32, u64)>> = Mutex::new(None);
/// The key for "the other one" was lost in the same way, and it has no weapon to name: so (the weapon wanted before, when it was pressed), and the game's own change is asked for until another one is wanted. Only for the Ghost: whoever lays down a relic with this key has empty hands too, and must not get the other weapon for it.
static AGAIN_SWAP: Mutex<Option<(u32, u64)>> = Mutex::new(None);
/// Since when the Ghost is (or may still be) in the hand; 0: it is not.
static GHOST: Mutex<u64> = Mutex::new(0);
fn ghost(was: u64, pressed: bool, empty: bool, t: u64) -> u64 { if pressed && (was != 0 || !empty) { t } else if !empty && t > was + 1000 { 0 } else { was } }
/// Ask again now? None: it is over (another weapon is wanted, or 0.8 s have passed). The first 0.1 s belong to the press itself, whose answer may come a step later: asked at once, it would change there and back.
fn swap_now(was: u32, from: u64, wanted: Option<u32>, t: u64) -> Option<bool> { if wanted != Some(was) || t >= from + 800 { None } else { Some(t >= from + 100) } }
/// The weapon the game wants in the hand: 0 primary, 1 special, 2 heavy.
unsafe fn wanted() -> Option<u32> { get::<u32>(q(base() + 0x19dd8d0)?.wrapping_add(0x88)) }
fn later(to: u32, done: bool, empty: bool, t: u64) -> Option<(u32, u64)> { if done || !empty { None } else { Some((to, t + 800)) } }
// ---- the input record, after the game's own update ----
unsafe extern "system" fn update() {
    let r = base() + 0x2869e00; let flags: [u8; 21] = std::array::from_fn(|i| *((r + 0x14 * i + 4) as *const u8)); let f: Step = std::mem::transmute(base() + 0x932e60); f();
    static WAS: Mutex<([u64; 21], [u8; 21])> = Mutex::new(([0; 21], [0; 21])); let mut w = WAS.lock().unwrap(); let mine = takes(); if mine { controls::act(); } else { *ASK.lock().unwrap() = Ask::NONE; /* a press at the moment of death must not fire in the next life */ } if !mine || !controls::keys_last() { *w = ([0; 21], [0; 21]); AIMS.store(false, Relaxed); return }
    let a = *ASK.lock().unwrap(); AIMS.store(a.hold >> LT & 1 != 0, Relaxed); let t = GetTickCount64().max(1);
    for i in 0..21 { let s = r + 0x14 * i; let down = (a.slots | EXTRA.load(Relaxed)) >> i & 1 != 0; let was = w.1[i]; if !down { w.0[i] = 0; } else if w.0[i] == 0 { w.0[i] = t; } w.1[i] = if down { was.saturating_add(1) } else { 0 };
        *(s as *mut u16) = if down { (t - w.0[i]).clamp(1, 65535) as u16 } else { 0 }; *((s + 2) as *mut u8) = w.1[i]; *((s + 3) as *mut u8) = was; *((s + 4) as *mut u8) = if down { flags[i] } else { flags[i] & !1 }; *((s + 8) as *mut f32) = down as u8 as f32; if down != (was != 0) { awake(true); } }
    // The game keeps a sprint once begun and has no action to end it, only slower walking: so with the key let go the walk rests until the sprint is over.
    let k = if a.calm && sprints() { f32::from_bits(EASE.load(Relaxed)) } else { 1.0 }; if k != 1.0 && LOG.load(Relaxed) { l!("ACTS a step to end the sprint"); }
    *((r + 0x2a0) as *mut u8) = 1; *((r + 0x2c0) as *mut f32) = a.walk[0] * k; *((r + 0x2c4) as *mut f32) = a.walk[1] * k; mouse::record(r); if a.walk != [0.0; 2] || a.hold != 0 || a.once != 0 || mouse::busy() { awake(false); }
}
/// The game sends one who does nothing back to orbit, and looks at the gamepad itself for that (exe+0xc4bbf0): the buttons and the stick it remembers are made to differ, so that keys count as doing something.
unsafe fn awake(button: bool) { static GOOD: OnceLock<bool> = OnceLock::new(); let b = base(); if !*GOOD.get_or_init(|| *((b + 0xc4bca5) as *const [u8; 6]) == [0x41, 0xb8, 0xc0, 0, 0, 0] && *((b + 0xc4bede) as *const [u8; 7]) == [0x48, 0x39, 0x86, 8, 1, 0, 0]) { return } if button { *((b + 0x293abf2) as *mut u8) = 1; } *((b + 0x293acbf) as *mut u8) = 0x7f; }
static LOG: AtomicBool = AtomicBool::new(false); static EASE: AtomicU32 = AtomicU32::new(0);
/// `acts` on the live link: what is asked now, the weapon wanted, crouched or not; `acts log 1`: each list run goes into the log.
pub fn told(a: &[&str]) -> String { if a.get(1) == Some(&"log") { LOG.store(a.get(2) == Some(&"1"), Relaxed); } if let (Some(&"ease"), Some(x)) = (a.get(1).copied().as_ref(), a.get(2).and_then(|x| x.parse::<f32>().ok())) { EASE.store(x.to_bits(), Relaxed); } unsafe { let w = q(base() + 0x19dd8d0).and_then(|w| get::<u32>(w.wrapping_add(0x88))); format!("on {} takes {} steps {} wants {} crouched {:?} sprints {} {:?}", on(), takes(), STEPS.load(Relaxed), w.unwrap_or(9), crouched(), sprints(), *ASK.lock().unwrap()) } }
pub unsafe fn install() {
    extern "system" { fn FlushInstructionCache(p: P, a: P, n: usize) -> i32; fn GetCurrentProcess() -> P; }
    if env("D1_KEYS").is_some_and(|x| x == "pad") || !controls::native() { mouse::NATIVE.store(false, Relaxed); return l!("ACTS off: keys press gamepad buttons") } let b = base();
    let calls = [(b + 0x9050d4, [0xe8u8, 0x87, 0xdd, 0x02, 0x00], update as *const () as usize), (b + 0x109a87d, [0xe8, 0x4e, 0x14, 0, 0], first as *const () as usize), (b + 0x109a899, [0xe8, 0x92, 0x19, 0, 0], last as *const () as usize)];
    let known: [(usize, [u8; 5]); 2] = [(0x109cbf0, [0x48, 0x89, 0x6c, 0x24, 0x10]), (0x47e4a0, [0x88, 0x54, 0x24, 0x10, 0x55])];
    if calls.iter().any(|c| *(c.0 as *const [u8; 5]) != c.1) || known.iter().any(|k| *((b + k.0) as *const [u8; 5]) != k.1) { return l!("ACTS: unexpected game code, keys press gamepad buttons") }
    let c = mouse::room(b) as usize; if c == 0 { return l!("ACTS: no room near the game, keys press gamepad buttons") }
    for (k, (at, _, f)) in calls.into_iter().enumerate() { let t = c + 16 * k; let mut j = [0u8; 12]; j[..2].copy_from_slice(&[0x48, 0xb8]); j[2..10].copy_from_slice(&f.to_le_bytes()); j[10..].copy_from_slice(&[0xff, 0xe0]); *(t as *mut [u8; 12]) = j;
        let mut o = 0; VirtualProtect(at as P, 5, 0x40, &mut o); *((at + 1) as *mut [u8; 4]) = ((t as i64 - (at as i64 + 5)) as i32).to_le_bytes(); VirtualProtect(at as P, 5, o, &mut o); FlushInstructionCache(GetCurrentProcess(), at as P, 5); }
    READY.store(true, Relaxed); l!("ACTS ready: keys go straight to the game's actions");
}
#[cfg(test)] mod tests { use super::*;
    #[test] fn a_refused_swap_waits() { assert_eq!([swap_now(0, 1000, Some(0), 1033), swap_now(0, 1000, Some(0), 1100), swap_now(0, 1000, Some(1), 1100), swap_now(0, 1000, Some(0), 1800), swap_now(0, 1000, None, 1100)], [Some(false), Some(true), None, None, None]);
        let g = ghost(0, true, false, 5000); assert_eq!(g, 5000); assert_eq!(ghost(g, false, true, 60_000), 5000, "out for a minute"); assert_eq!(ghost(g, false, false, 5400), 5000); assert_eq!(ghost(g, false, false, 6001), 0); assert_eq!(ghost(0, true, true, 5000), 0, "a relic in the hand: no Ghost"); }
    #[test] fn a_refused_weapon_waits() { assert_eq!([later(2, true, false, 5), later(2, false, false, 5), later(2, false, true, 5)], [None, None, Some((2, 805))]); }
    #[test] fn a_short_press_is_kept() { let a = added(Ask { hit: 4, once: RELOAD, weapon: Some(1), ..Ask::NONE }, Ask { hold: 2, once: DODGE, ..Ask::NONE }); assert_eq!((a.hold, a.hit, a.once, a.weapon), (2, 4, RELOAD | DODGE, Some(1))); assert_eq!(added(a, Ask { weapon: Some(0), ..Ask::NONE }).weapon, Some(0)); }
    #[test] fn crouch_follows_the_key() { let mut s = Stand { want: false, until: 0, next: 0 }; assert!(!s.step(None, || Some(true), 5000)); assert!(s.step(Some(true), || Some(false), 6000)); assert!(!s.step(None, || Some(false), 6033)); assert!(!s.step(Some(false), || Some(false), 6060));      // let go before the body went down
        assert!(!s.step(None, || Some(true), 6100)); assert!(s.step(None, || Some(true), 6250)); assert!(!s.step(None, || Some(false), 6600)); assert!(!s.step(None, || panic!("nothing is wanted: the body must not be looked at"), 7100)); assert!(!s.step(Some(true), || None, 8000)); }
    /// A page as the game leaves it: there, then given back. The room behind it is kept empty, otherwise another test's memory may lie there (seen on GitHub's machine, 29 Dec 2026).
    unsafe fn page() -> usize { let p = VirtualAlloc(std::ptr::null_mut(), 0x50000, 0x2000, 4); assert!(!p.is_null()); VirtualAlloc(p, 0x4000, 0x1000, 4) as usize }
    unsafe fn gone(p: usize) { extern "system" { fn VirtualFree(p: P, n: usize, t: u32) -> i32; } assert!(VirtualFree(p as P, 0x4000, 0x4000) != 0); }      // emptied, but the place stays taken: given back, another test's memory could lie there at once (GitHub, 29 Dec 2026)
    #[test] fn reading_where_nothing_is() { unsafe { for a in [0, 8, 0xffff, usize::MAX, usize::MAX - 3, 0x7fff_ffff_0000, 0x8000_0000_0000] { assert_eq!((get::<u32>(a), get::<[u8; 0xc0]>(a)), (None, None)); }
        let p = page(); *((p + 16) as *mut u32) = 7; assert_eq!((get::<u32>(p + 16), get::<u32>(p + 0x3ffc), get::<usize>(p + 0x3ffc)), (Some(7), Some(0), None)); gone(p); assert_eq!(get::<u32>(p + 16), None); } }
    #[test] fn rows_of_a_table() { unsafe { let p = page(); let at = p + 0x2000; let put = |n: usize, v: usize| *((at + n * 0x20 + 8) as *mut usize) = v; put(0, 0x1000); put(1, at + 0x20); put(2, usize::MAX); put(3, 0);
        assert_eq!(row(at, 0x20, -1, 0), Some(at - 0x1000)); assert_eq!(row(at, 0x20, -1, 1), None, "the place is empty: the user's crash"); assert_eq!(row(at, 0x20, 0, 3), Some(at + 0x60)); assert_eq!(row(0, 0x20, -1, 0), None, "no table yet"); assert_eq!(row(at, 0x20, -1, 0x1fff), None, "beyond the end");
        let wild = row(at, 0x20, -1, 2).unwrap(); assert_eq!(get::<f32>(wild.wrapping_sub(at)), None); assert_eq!(row(at, u32::MAX, -1, usize::MAX), None); gone(p); assert_eq!(row(at, 0x20, -1, 0), None, "the map is gone"); } }
    #[test] fn a_list_that_is_not_there() { unsafe { let p = page(); let mut only = 0; let o = p as *mut u8; let l = p + 0x100; assert!(!list(p, o, l, HELD, &mut only)); *((l + HELD) as *mut usize) = 3; *((l + HELD + 8) as *mut usize) = 0x7000_0000_0000; assert!(!list(p, o, l, HELD, &mut only));      // counts three, lies nowhere
        *((l + HELD + 8) as *mut usize) = 0; assert!(!list(p, o, l, HELD, &mut only)); gone(p); assert!(!list(p, o, l, HELD, &mut only)); assert_eq!(only, 0); } }
    #[test] fn no_game_no_answer() { unsafe { assert_eq!((body(), crouched(), sprints()), (None, None, false)); let p = page(); assert_eq!((button(p, B), both(p)), (None, None)); *((p + 0x4a0) as *mut usize) = 2; *((p + 0x4a8) as *mut usize) = 0x7000_0000_0000; assert_eq!(both(p), None); gone(p); assert_eq!((button(p, X), both(p)), (None, None)); } }
    #[test] fn an_empty_place_is_no_body() { assert_eq!([behind(0x7000_0000, 0x7000_0000, -1), behind(0x7000_0000, 0x100, -1), behind(0x7000_0000, 0x100, 0), behind(0, 0, -1), behind(0x20000, 0x30000, -1).map(|_| 1)], [None, Some(0x6fff_ff00), Some(0x7000_0000), None, Some(1)]); }
    #[test] fn a_key_has_no_gestures() {
        let mut k = UP_KEY; assert_eq!(due(&k, true, 1000, 300, false), [PRESS, HELD]); k.since = 1000; assert_eq!(due(&k, true, 1100, 300, false), [HELD]); assert_eq!(due(&k, true, 1300, 300, false), [HELD_FOR, LONG, HELD]);
        assert_eq!(due(&k, false, 1100, 300, false), [LET_GO]); assert_eq!(due(&k, false, 1100, 300, true), [EARLY, LET_GO]); k.long = true; assert_eq!(due(&k, true, 1400, 300, false), [LONG, HELD]); assert_eq!(due(&k, false, 1400, 300, true), [LATE, LET_GO]);
        k.only = 5; assert!(due(&k, false, 1400, 300, true).is_empty()); assert!(due(&UP_KEY, false, 1400, 300, true).is_empty()); }
}
