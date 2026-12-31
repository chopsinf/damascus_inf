// SPDX-License-Identifier: GPL-2.0-or-later
//! What was clicked on the director is what starts. On 30 Dec 2026 a friend picked Trials of Osiris and twice in six times his own game asked for Control; how it came to that was not found. So this is a guard for the outcome, and it writes down who changed the choice.
//! A node that is pressed hands over its activity at exe+0xa7dda4 (the page of the launch screen at 0xa46729): 0x9c bytes, the activity at +2, the level at +4. exe+0x4d29b0 makes that the fireteam's destination, or asks the session's host for it if that is not us (exe+0xc15e90: right after a match the session is still being made).
//! Others write the destination as well: what is kept for "start this next" (exe+0x5f6220, 0x5f6738), orbit itself for a destination without a level (exe+0x5f731b) and the choice of a level on the launch screen (exe+0xb2ca1d, 0xb2c96f). From the click until the ship sets out the destination
//! has to be the clicked one; if it is not, the click is given to the game once more, by the game's own function. Only for whoever leads the fireteam, only in orbit. A level chosen on the launch screen, a destination given up and an order of search.rs end it. D1_CHOSEN=0: only written down.
use super::*; use std::sync::Mutex;
const LONG: usize = 0x9c; const ORBIT: i32 = 0x1b;
#[repr(C, align(8))] #[derive(Clone, Copy)] struct Record([u8; LONG]);
#[derive(Clone, Copy)] struct Click { what: Record, at: u64, asked: u64, tries: u32, seen: bool }
static CLICK: Mutex<Option<Click>> = Mutex::new(None); static LAST: Mutex<(Option<u16>, Option<u16>)> = Mutex::new((None, None));      // LAST: clicked, and the destination seen last
static GOAL: AtomicU32 = AtomicU32::new(u32::MAX);      // the destination, for whoever draws; none outside of orbit
/// Is the destination a list where everybody fights for themselves? The four of 343 to 369 the server knows without teams (server/match.py rules()): Rumble, Inferno Rumble, Mayhem Rumble, Rumble Supremacy.
pub fn alone() -> bool { everybody_alone(GOAL.load(Relaxed)) }
fn everybody_alone(a: u32) -> bool { matches!(a, 347 | 360 | 361 | 369) }
/// Is it a list of the Crucible, where there are places for bots? 343 to 369 are all of them (server/lineup.py). Nothing known: as if it were one, so that the button does not get lost.
pub fn crucible() -> bool { a_list(GOAL.load(Relaxed)) }
fn a_list(a: u32) -> bool { a == u32::MAX || (343..=369).contains(&a) }
static SET: AtomicUsize = AtomicUsize::new(0); static SET2: AtomicUsize = AtomicUsize::new(0); static KEPT: AtomicUsize = AtomicUsize::new(0); static KEPT2: AtomicUsize = AtomicUsize::new(0); static SETTLE: AtomicUsize = AtomicUsize::new(0); static LEVEL: AtomicUsize = AtomicUsize::new(0); static LEVEL2: AtomicUsize = AtomicUsize::new(0);
impl Record { fn activity(&self) -> u16 { u16::from_le_bytes([self.0[2], self.0[3]]) } }
#[derive(Clone, Copy, PartialEq, Debug)] enum Do { Nothing, Again, Forget }
/// Pure, so that it can be tested. to: the destination now. A wish may be on its way to the host for a while; once the click has arrived, another destination is wrong at once, and none means that it was given up.
fn next(c: &mut Click, to: Option<u16>, now: u64) -> Do {
    if to == Some(c.what.activity()) { c.seen = true; c.tries = 0; return Do::Nothing }
    if to.is_none() && c.seen { return Do::Forget }
    if !c.seen && now < c.at + 400 || now < c.asked + 500 { return Do::Nothing }
    if c.tries >= 8 { return Do::Forget } c.tries += 1; c.asked = now; Do::Again
}
unsafe fn at<F: Copy>(f: usize) -> F { let p = GetModuleHandleW(std::ptr::null()) as usize + f; std::mem::transmute_copy(&p) }
unsafe fn leads() -> bool { at::<unsafe extern "system" fn(i32) -> u8>(0x4da8d0)(0) != 0 }
/// The fireteam's destination as the game itself asks for it.
unsafe fn destination() -> Option<u16> { let p = at::<unsafe extern "system" fn() -> *const u8>(0x4d28f0)(); if p.is_null() { return None } let a = *(p.add(2) as *const u16); (a != u16::MAX).then_some(a) }
fn called(a: Option<u16>) -> String { a.map_or("nothing".into(), |n| search::called(n).map_or(n.to_string(), |s| format!("{s} ({n})"))) }
unsafe fn clicked(c: *const u8, real: &AtomicUsize) -> u8 {
    let f: unsafe extern "system" fn(*const u8) -> u8 = std::mem::transmute(real.load(Relaxed)); let r = f(c); let what = Record(*(c as *const [u8; LONG])); let a = what.activity(); if a == u16::MAX { return r }
    l!("CHOSEN: {} was clicked, {}; the destination is {} now", called(Some(a)), if r != 0 { "taken" } else { "refused" }, called(destination()));
    if r != 0 && leads() { let t = GetTickCount64(); if let Ok(mut k) = CLICK.lock() { *k = Some(Click { what, at: t, asked: 0, tries: 0, seen: false }); } if let Ok(mut l) = LAST.lock() { l.0 = Some(a); } } r
}
unsafe extern "system" fn node(c: *const u8) -> u8 { clicked(c, &SET) }
unsafe extern "system" fn other(c: *const u8) -> u8 { clicked(c, &SET2) }
unsafe fn kept(c: *const u8, real: &AtomicUsize) -> u8 { l!("CHOSEN: the game takes what it has kept: {}", if c.is_null() { "nothing".into() } else { called(Some(*(c.add(2) as *const u16)).filter(|a| *a != u16::MAX)) }); let f: unsafe extern "system" fn(*const u8) -> u8 = std::mem::transmute(real.load(Relaxed)); f(c) }
unsafe extern "system" fn kept1(c: *const u8) -> u8 { kept(c, &KEPT) }
/// Asked in every step while nothing is chosen: only a real one is worth a line.
unsafe extern "system" fn kept2(c: *const u8) -> u8 { if !c.is_null() && *(c.add(2) as *const u16) != u16::MAX { kept(c, &KEPT2) } else { let f: unsafe extern "system" fn(*const u8) -> u8 = std::mem::transmute(KEPT2.load(Relaxed)); f(c) } }
unsafe extern "system" fn settle(s: usize) -> u8 { let was = destination(); let f: unsafe extern "system" fn(usize) -> u8 = std::mem::transmute(SETTLE.load(Relaxed)); let r = f(s); let is = destination(); if was != is { l!("CHOSEN: orbit itself made {} of {}", called(is), called(was)); } r }
fn own() { if let Ok(mut k) = CLICK.lock() { *k = None; } }
unsafe extern "system" fn level(s: usize) -> u8 { let f: unsafe extern "system" fn(usize) -> u8 = std::mem::transmute(LEVEL.load(Relaxed)); let r = f(s); own(); l!("CHOSEN: a level on the launch screen, the destination is {} now", called(destination())); r }
unsafe extern "system" fn level2(s: usize, l: usize) -> u8 { let f: unsafe extern "system" fn(usize, usize) -> u8 = std::mem::transmute(LEVEL2.load(Relaxed)); let r = f(s, l); own(); l!("CHOSEN: options on the launch screen, the destination is {} now", called(destination())); r }
/// An order without the director (search.rs): what was clicked before counts no more.
pub fn forget() { own(); }
/// With every reading of the input, on the thread that also runs the states; b: the game's place in memory.
pub unsafe fn tick(b: usize) {
    static OK: AtomicU32 = AtomicU32::new(0); static GUARDS: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    if OK.load(Relaxed) == 0 {
        let known = [(0x4d28f0usize, 0x000003b928ec8348u64), (0x4d29b0, 0x83485708245c8948), (0x4d6640, 0xfff037e828ec8348), (0x4d68d0, 0x0042c7e828ec8348), (0x4da8d0, 0x3301506551058b48)].iter().all(|&(f, want)| *((b + f) as *const u64) == want); let mut n = 0; let all = [
            (0xa7dda4usize, 0x4d29b0usize, &SET, node as *const () as usize), (0xa46729, 0x4d29b0, &SET2, other as *const () as usize), (0x5f6220, 0x4d2a30, &KEPT, kept1 as *const () as usize), (0x5f6738, 0x4d2a30, &KEPT2, kept2 as *const () as usize),
            (0x5f731b, 0x9837e0, &SETTLE, settle as *const () as usize), (0xb2ca1d, 0x9837e0, &LEVEL, level as *const () as usize), (0xb2c96f, 0x983b20, &LEVEL2, level2 as *const () as usize)];
        if known { for (place, target, real, ours) in all { n += party::instead(b, place, target, real, ours) as usize; } } OK.store(if known && n == all.len() { 1 } else { 2 }, Relaxed); l!("CHOSEN: {}", if known && n == all.len() { "what is clicked on the director is what starts".into() } else { format!("unexpected game code, {n} of {} places", all.len()) });
    }
    if OK.load(Relaxed) != 1 { return } let state = at::<unsafe extern "system" fn() -> i32>(0x4d6640)(); let goal = at::<unsafe extern "system" fn(i32) -> i32>(0x4d68d0)(0);
    if state != ORBIT || goal != ORBIT { GOAL.store(u32::MAX, Relaxed); own(); if let Ok(mut l) = LAST.lock() { if let (Some(c), to) = *l { l!("CHOSEN: the ship sets out for {}, {} was clicked", called(to), called(Some(c))); } *l = (None, None); } return }
    let to = destination(); GOAL.store(to.map_or(u32::MAX, u32::from), Relaxed); if let Ok(mut l) = LAST.lock() { if to != l.1 && l.0.is_some() { l!("CHOSEN: the destination is {}", called(to)); } if to.is_some() || l.0.is_some() { l.1 = to; } }
    let Some(mut c) = CLICK.lock().ok().and_then(|k| *k) else { return }; if !leads() { return own() } let what = next(&mut c, to, GetTickCount64()); if what == Do::Forget { own(); if to.is_some() { l!("CHOSEN: the game stays with {}, given up", called(to)); } else if let Ok(mut l) = LAST.lock() { *l = (None, None); } return }
    if let Ok(mut k) = CLICK.lock() { *k = Some(c); } if what != Do::Again { return }
    if !*GUARDS.get_or_init(|| env("D1_CHOSEN").is_none_or(|x| x != "0")) { return l!("CHOSEN: {} instead of {}, left as it is", called(to), called(Some(c.what.activity()))) }
    let r = at::<unsafe extern "system" fn(*const u8) -> u8>(0x4d29b0)(c.what.0.as_ptr()); l!("CHOSEN: {} instead of {}: the click once more, {}", called(to), called(Some(c.what.activity())), if r != 0 { "taken" } else { "refused" });
}
#[cfg(test)] mod tests { use super::*;
    fn click(a: u16) -> Click { let mut r = Record([0; LONG]); r.0[2..4].copy_from_slice(&a.to_le_bytes()); Click { what: r, at: 1000, asked: 0, tries: 0, seen: false } }
    #[test] fn a_click_that_arrives_is_left_alone() { let mut c = click(350); assert_eq!(next(&mut c, Some(344), 1100), Do::Nothing); assert_eq!(next(&mut c, Some(350), 1200), Do::Nothing); assert!(c.seen); assert_eq!(next(&mut c, Some(350), 9000), Do::Nothing); }
    #[test] fn another_destination_is_put_right() { let mut c = click(350); next(&mut c, Some(350), 1050); assert_eq!(next(&mut c, Some(344), 1060), Do::Again); assert_eq!(next(&mut c, Some(344), 1070), Do::Nothing); assert_eq!(next(&mut c, Some(350), 1100), Do::Nothing); assert_eq!(c.tries, 0); }
    #[test] fn a_lost_click_is_given_again() { let mut c = click(350); assert_eq!(next(&mut c, Some(344), 1399), Do::Nothing); assert_eq!(next(&mut c, Some(344), 1400), Do::Again); let mut d = click(350); assert_eq!(next(&mut d, None, 1500), Do::Again); }
    #[test] fn given_up_is_given_up() { let mut c = click(350); next(&mut c, Some(350), 1050); assert_eq!(next(&mut c, None, 1060), Do::Forget); }
    #[test] fn who_fights_alone() { assert_eq!((343..370).filter(|a| everybody_alone(*a)).collect::<Vec<_>>(), [347, 360, 361, 369]); assert!(!everybody_alone(u32::MAX)); }
    #[test] fn bots_only_in_the_crucible() { assert!([343, 350, 369, u32::MAX].iter().all(|a| a_list(*a)) && ![0, 7, 342, 370, 1000].iter().any(|a| a_list(*a))); }
    #[test] fn not_for_ever() { let mut c = click(350); let n = (0..100).filter(|i| next(&mut c, Some(344), 1400 + i * 500) == Do::Again).count(); assert_eq!(n, 8); assert_eq!(next(&mut c, Some(344), 90_000), Do::Forget); }
}
