// SPDX-License-Identifier: GPL-2.0-or-later
//! Into a search and out of it without the menus, for test players (27 Dec 2026). Until then tools/queue.sh put the cursor on four places of the director and pressed A; a press too many, and a bot stood in the Tower.
//! The game has a place of its own for "start this next" (*(exe+0x15ec5d8): sort, activity, level, ..; 0x8c bytes): the state "setup:orbit" looks there every step (exe+0x5f6070) and, if the sort is 1 or 2 and this player leads the fireteam,
//! sets out at once (exe+0x5f6e00), as it does by itself after a match. The game fills it the same way at exe+0x5efc13. The clean-up empties it again unless it leads into that very activity (exe+0x5f2859), so nothing starts twice.
//! Out again: the fireteam's goal becomes "setup:orbit" with the reason "matchmaking_backout", which is what "Exit Matchmaking?" does (exe+0x5f8e67, 0x5f8f18).
//! Both only on the game's own thread (tick), in the states they are meant for. Read out of the code, not taken from another project.
use super::*;
/// What tools/regroup.py and queue.sh call the lists, and their numbers in the table of activities.
const LISTS: [(&str, u16); 11] = [("clash", 343), ("supremacy", 345), ("rift", 348), ("control", 344), ("rumble", 347), ("elimination", 349), ("trials", 350), ("zone", 358), ("salvage", 356), ("skirmish", 346), ("doubles", 359)];
const ORBIT: i32 = 0x1b; const CREATES: i32 = 0x1c; const SEARCHES: i32 = 0x1d; const WORLD: i32 = 0x24;      // places in the game's list of states, exe+0x12276b0
const BACKOUT: i32 = 3; const TO_ORBIT: i32 = 10;                                                                // .. and of reasons, exe+0x15d43b0
#[derive(Clone, Copy, PartialEq)] pub enum Way { Into(u16), Out, Home }
static ORDER: std::sync::Mutex<Option<Way>> = std::sync::Mutex::new(None); static ANSWER: std::sync::Mutex<Option<String>> = std::sync::Mutex::new(None); static ONE: std::sync::Mutex<()> = std::sync::Mutex::new(());
/// By name, or any number of the table of activities (tests: 348 is Rift, 345 Supremacy).
pub fn number(w: &str) -> Option<u16> { LISTS.iter().find(|x| x.0 == w).map(|x| x.1).or_else(|| w.parse().ok()) }
/// The other way round, for the log.
pub fn called(n: u16) -> Option<&'static str> { LISTS.iter().find(|x| x.1 == n).map(|x| x.0) }
/// From the live link: hands the order to the game's thread and waits for what came of it.
pub fn order(w: Way) -> String {
    let _one = ONE.lock(); if let Ok(mut a) = ANSWER.lock() { *a = None; } if let Ok(mut o) = ORDER.lock() { *o = Some(w); } let t = std::time::Instant::now();
    let said = loop { if let Some(a) = ANSWER.lock().ok().and_then(|mut a| a.take()) { break a } if t.elapsed().as_secs() >= 3 { if let Ok(mut o) = ORDER.lock() { *o = None; } return "the game does not answer".into() } std::thread::sleep(std::time::Duration::from_millis(10)) };
    if said != "ok" { return said }
    // on its way? The states follow a moment later
    let there = |l: &str| match w { Way::Into(_) => !l.starts_with("setup:orbit since"), _ => !l.starts_with("setup:matchmaking") && !l.starts_with("setup:activity_session") && !l.starts_with("activity:") };
    while t.elapsed().as_secs() < if matches!(w, Way::Into(_)) && party::waiting() { 24 } else { 9 } { let l = gamelog::latest(); if there(&l) { return format!("{}: {l}", if matches!(w, Way::Into(_)) { "searching" } else { "left" }) } std::thread::sleep(std::time::Duration::from_millis(30)); }
    format!("taken, but nothing moved: {}", gamelog::latest())
}
unsafe fn at<F: Copy>(b: usize, f: usize) -> F { let p = b + f; std::mem::transmute_copy(&p) }
/// Are the functions where they were in this build?
unsafe fn known(b: usize) -> bool {
    [(0x4d6850usize, 0x74894808245c8948u64), (0x4d6640, 0xfff037e828ec8348), (0x4da8d0, 0x3301506551058b48), (0x4d68d0, 0x0042c7e828ec8348), (0x2be500, 0x83485708245c8948), (0x314440, 0x4c08428d4c02b60f), (0x57fb60, 0x48ec834857415740), (0x102f400, 0x0f4420ec83485340), (0x102f560, 0x4156182444894466), (0x5cd810, 0xc30101edc1058b48)].iter().all(|&(f, want)| *((b + f) as *const u64) == want)
}
unsafe fn act(b: usize, w: Way) -> String {
    let now = at::<unsafe extern "system" fn() -> i32>(b, 0x4d6640)(); let leads = at::<unsafe extern "system" fn(i32) -> u8>(b, 0x4da8d0)(0) != 0; let goal = at::<unsafe extern "system" fn(i32) -> i32>(b, 0x4d68d0)(0);
    let aim = |reason: i32| if at::<unsafe extern "system" fn(i32, i32, i32) -> u8>(b, 0x4d6850)(0, ORBIT, reason) != 0 { "ok".to_string() } else { "the game refuses".into() };
    if !leads { return format!("not the one who leads the fireteam (state {now:#x})") }
    match w {
        Way::Into(n) => {
            if now != ORBIT { return format!("not in orbit: state {now:#x}") } if goal != ORBIT { return format!("on its way already, to {goal:#x}") }
            if n == 350 && !director::ready() { return "Trials is not ready yet".into() }
            let r = at::<unsafe extern "system" fn() -> usize>(b, 0x5cd810)(); if r == 0 { return "no place for the order".into() } chosen::forget();
            #[repr(C, align(16))] struct Choice([u8; 512]); let mut c = Choice([0; 512]); let p = c.0.as_mut_ptr(); at::<unsafe extern "system" fn(*mut u8)>(b, 0x2be500)(p);      // empty, as the game makes one (0x8c bytes)
            *p = 1; *(p.add(2) as *mut u16) = n; *p.add(4) = 0xff; let who = at::<unsafe extern "system" fn(i32) -> usize>(b, 0x57fb60)(4);
            if who != 0 && at::<unsafe extern "system" fn(usize, u16) -> u8>(b, 0x102f400)(who, n) != 0 { let mut l = [0u8; 16]; let q = at::<unsafe extern "system" fn(*mut u8, usize, u16) -> *const u8>(b, 0x102f560)(l.as_mut_ptr(), who, n); if !q.is_null() { *p.add(4) = *q; } }
            at::<unsafe extern "system" fn(usize, *const u8)>(b, 0x314440)(r, p); pages::friends::wait::list(LISTS.iter().find(|x| x.1 == n).map_or("", |x| if n == 350 { "Trials of Osiris" } else { x.0 })); l!("SEARCH: activity {n}, level {}, for the orbit to start", *p.add(4)); "ok".into()
        }
        Way::Out => if now == SEARCHES || now == CREATES { l!("SEARCH: out of it, state {now:#x}"); aim(BACKOUT) } else { format!("no search here: state {now:#x}") },
        Way::Home => if now == WORLD { l!("SEARCH: home to orbit"); aim(TO_ORBIT) } else { format!("not in a world: state {now:#x}") },
    }
}
/// A fireteam too big for what is chosen to start next. The Launch button asks the game's own rule first (exe+0x5f66b0 -> 0x7033a0 -> 0x704150: 9 too many) and never counts down; an activity that is already chosen sets out past that question, and with two people on
/// A Guardian Rises both looked at a black picture for 91 s (flight of 30 Dec 2026, 01:42). So the rule is asked here, too. What follows is what the game itself does when a fireteam does not fit what it was about to start (exe+0x5f6c9d): orbit anew, with reason 0x118,
/// error.fireteam_size_requirment_failed. The order goes, as the clean-up empties it, or it would try again for ever. Only with the story on, as director.rs solo(). Read in the code; not seen in the game yet.
pub unsafe fn too_many(b: usize) -> bool {
    static ON: std::sync::OnceLock<bool> = std::sync::OnceLock::new(); const SIZE: i32 = 0x118; const MANY: u32 = 9;
    if !*ON.get_or_init(|| env("D1_STORY").is_some_and(|x| x == "1") && env("D1_SOLO").is_none_or(|x| x != "0") && known(b) && *((b + 0x704150) as *const u64) == 0x4857_5308_244c_8966) { return false }
    let r = at::<unsafe extern "system" fn() -> usize>(b, 0x5cd810)(); if r == 0 || !matches!(*(r as *const u8), 1 | 2) { return false } let n = *((r + 2) as *const u16); if n == 0xffff { return false }
    let mut o = [0u32; 4]; at::<unsafe extern "system" fn(u16, *mut u32)>(b, 0x704150)(n, o.as_mut_ptr()); if o[1] != MANY { return false }
    #[repr(C, align(16))] struct Choice([u8; 512]); let mut c = Choice([0; 512]); let p = c.0.as_mut_ptr(); at::<unsafe extern "system" fn(*mut u8)>(b, 0x2be500)(p); at::<unsafe extern "system" fn(usize, *const u8)>(b, 0x314440)(r, p);
    let done = at::<unsafe extern "system" fn(i32, i32, i32) -> u8>(b, 0x4d6850)(0, ORBIT, SIZE); l!("SEARCH: the fireteam is too big for activity {n}: not started, {}", if done != 0 { "the game says so" } else { "and the game refuses to say so" }); true
}
/// Out of the activity and into orbit, for a yes to an invitation (ask.rs). On the game's own thread.
pub unsafe fn home(b: usize) -> bool { if !known(b) { return false } let a = act(b, Way::Home); if a != "ok" { l!("SEARCH: {a}"); } a == "ok" }
/// With every reading of the input, on the thread that also runs the states.
pub unsafe fn tick() {
    static OK: AtomicU32 = AtomicU32::new(0); let b = GetModuleHandleW(std::ptr::null()) as usize;
    if OK.load(Relaxed) == 0 { let k = known(b); OK.store(if k { 1 } else { 2 }, Relaxed); if k { alone(b); } l!("SEARCH {}", if k { "ready" } else { "unexpected game code, the menus have to do" }); }
    chosen::tick(b); let Some(w) = ORDER.try_lock().ok().and_then(|mut o| o.take()) else { return }; let a = if OK.load(Relaxed) == 1 { act(b, w) } else { "unexpected game code".into() }; if let Ok(mut s) = ANSWER.lock() { *s = Some(a); }
}
/// After a match of Clash, Control, Elimination and the like the whole group stays together and searches on; after Trials everybody parts and searches again (exe+0x4afae0 says which, asked at exe+0x5ff1fd). With test players the first went
/// wrong: they get another name now, and a changed name in a group that goes on is a wrong checksum: thrown out, the others wait up to 90 s for them (83 to 314 s to the next match, against 28 to 47 s after Trials, 26 and 27 Dec 2026).
/// So with test players in the match everybody parts as after Trials; a fireteam stays together either way. D1_GROUP=1: as the game has it.
static PARTS: AtomicUsize = AtomicUsize::new(0);
/// Trials of Osiris does not search again by itself: after a match everybody goes to orbit and stays there until the leader starts the next one (the owner, 28 Dec 2026, from the console). What the game asks at the end of a match (exe+0x5ff1ec) is "does this activity
/// start again?" (exe+0x4afa10): the activity's own data says it (+0x88), and the live service could overrule that for single activities (its settings, five places at +0x1cc8 with a yes and a no each). Ours sends none, so the no for Trials is said here.
/// What the data of this build says (read in the running game): the Crucible's lists, strikes and Nightfall search again, everybody together; the Trials list we use (350) too, but with the fireteam only; the older Trials entry (104) only under a condition that is not met. So for Trials this follows the owner's word against the plain data.
/// After a no the game goes the way it goes after a strike: to orbit, no search, and it asks nothing about parting. The leader's and the follower's game ask alike, and so do the bots', who then wait for the next search (tools/regroup.py). Every other list keeps the game's own answer.
static AGAIN: AtomicUsize = AtomicUsize::new(0); const TRIALS: [u32; 2] = [0xdac3c217, 0xc0c6e343];
fn once(a: [u32; 2]) -> bool { a.iter().any(|x| TRIALS.contains(x)) }
/// The activity that is going on and the list it came from, by their names' numbers; 0: none.
unsafe fn going(b: usize) -> [u32; 2] {
    [0x5c4e40usize, 0x5c4ec0].map(|f| { let mut i = [0xffffu16; 4]; at::<unsafe extern "system" fn(*mut u16) -> *mut u16>(b, f)(i.as_mut_ptr()); if i[0] == 0xffff { return 0 }
        let book = at::<unsafe extern "system" fn() -> usize>(b, 0x2e2e40)(); if book == 0 { return 0 } let get: unsafe extern "system" fn(usize, u16) -> usize = std::mem::transmute(vt(book as P, 101)); let d = get(book, i[0]); if d == 0 { 0 } else { *(d as *const u32) } })
}
unsafe extern "system" fn again() -> u8 {
    let real: unsafe extern "system" fn() -> u8 = std::mem::transmute(AGAIN.load(Relaxed)); let r = real(); let w = going(GetModuleHandleW(std::ptr::null()) as usize); let no = once(w); let asked = pages::friends::ask::waits(); l!("SEARCH: the match is over ({:08x}, {:08x}); the game would {}{}", w[0], w[1], if r != 0 { "search again" } else { "stay in orbit" }, if no && r != 0 { ", but not after Trials" } else if asked && r != 0 { ", but an invitation waits for an answer" } else { "" });
    if no || asked { 0 } else { r }
}
/// Does the bots modifier, as this copy's server wrote it down (lineup.now: the person, how, which bots), name any bots?
fn bots(said: &str) -> bool { said.split_whitespace().nth(2).is_some_and(|x| x != "-") }
unsafe extern "system" fn parts() -> u8 {
    let real: unsafe extern "system" fn() -> u8 = std::mem::transmute(PARTS.load(Relaxed)); let r = real(); if r != 0 { return r }
    let with = env("D1_USER").and_then(|u| std::fs::read_to_string(format!("{u}\\lineup.now")).ok()).is_some_and(|t| bots(&t)); if with { l!("SEARCH: test players were in it, everybody parts"); } with as u8
}
unsafe fn alone(b: usize) {
    instead(b, 0x5ff1ec, 0x4afa10, &AGAIN, again as *const () as usize, "end of a match"); if env("D1_GROUP").is_none() { instead(b, 0x5ff1fd, 0x4afae0, &PARTS, parts as *const () as usize, "parting"); }
}
/// The bytes of `call target; test al, al` at this place.
fn call(place: usize, target: usize) -> [u8; 7] { let d = (target as i64 - place as i64 - 5) as i32; let mut o = [0xe8, 0, 0, 0, 0, 0x84, 0xc0]; o[1..5].copy_from_slice(&d.to_le_bytes()); o }
/// The game calls ours at this one place; the function itself is kept in `real`.
unsafe fn instead(b: usize, place: usize, target: usize, real: &AtomicUsize, ours: usize, what: &str) {
    let p = b + place; if *(p as *const [u8; 7]) != call(place, target) { return l!("SEARCH: unexpected code at the {what}") } let c = mouse::room(b); if c.is_null() { return l!("SEARCH: no room near the game") }
    real.store(b + target, Relaxed); let mut w = vec![0x48u8, 0xb8]; w.extend(ours.to_le_bytes()); w.extend([0xff, 0xe0]); std::ptr::copy_nonoverlapping(w.as_ptr(), c as *mut u8, w.len()); let d = ((c as i64 - (p as i64 + 5)) as i32).to_le_bytes();
    let mut o = 0; VirtualProtect(p as P, 5, 0x40, &mut o); *((p + 1) as *mut [u8; 4]) = d; VirtualProtect(p as P, 5, o, &mut o); mouse::fresh(p, 5);
}
#[cfg(test)] mod tests { use super::*; #[test] fn only_trials_ends_in_orbit() { assert!(once([0xc0c6e343, 0]) && once([1, 0xdac3c217]) && !once([0, 0]) && !once([0x40cb1b93, 0x811c9dc5])); assert_eq!(call(0x5ff1fd, 0x4afae0), [0xe8, 0xde, 0x08, 0xeb, 0xff, 0x84, 0xc0]); assert_eq!(call(0x5ff1ec, 0x4afa10), [0xe8, 0x1f, 0x08, 0xeb, 0xff, 0x84, 0xc0]); }
    #[test] fn words() { assert_eq!(number("trials"), Some(350)); assert_eq!(number("skirmish"), Some(346)); assert_eq!(number("tower"), None); assert!(bots("1 both 2,3,4")); assert!(!bots("1 off -")); assert!(!bots("")); } }
