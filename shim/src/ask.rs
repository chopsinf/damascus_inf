// SPDX-License-Identifier: GPL-2.0-or-later
//! AN INVITATION IS ASKED BY THE GAME ITSELF (the owner, 28 Dec 2026: "use the same infrastructure as retail dont use your own popups or menus for this").
//! On the console the system told of an invitation, outside the game, and only a yes reached the game. What the game has of its own is what comes then: the question "Joining a new Fireteam: Do you want to join the remote Fireteam?" with
//! Join and Cancel (exe+0x970da0; the same kind of dialog as "Leave Fireteam?"), and for somebody who leads others "Do you want to join solo or bring your Fireteam?". It names nobody: the system's message had done that. It left the question
//! out for somebody alone in orbit, who had said yes to the system already. Here the shim is the system: a toast of the game's own says who it is, and the game's question is asked every time, because it is the only one.
//! The dialog belongs to the game: its picture, sound, cursor, buttons and keys. We only have it made, as exe+0x9713b0 does with "Leave Fireteam?", and look which button it was, as exe+0x97bc70 does.
//! A module of friends.rs. All of it on the game's own thread (pages::tick), only where the functions are where they were in this build.
use super::*;
pub fn on() -> bool { crate::native::on() }
const PLAIN: u32 = 0xe76d72cb; const BRING: u32 = 0x8e48f62a;      // of the game's table of dialogs: "Do you want to join the remote Fireteam?", ".. join solo or bring your Fireteam?"
const PLAIN_OUT: u32 = 0x813f625c; const BRING_OUT: u32 = 0xd4735e49;      // the same two with "Doing so will leave your current activity."
const SENT: u32 = 0x1c650b0f;      // "Invite Sent: An invitation to join your game has been sent.", said as it is
const JOINED: u32 = 0xa62aa0e5;      // of its table of toasts, for its looks and its five seconds; the words are put in as the game puts in "An error has occurred." (exe+0x97a76c)
#[derive(Clone, Copy, PartialEq, Debug)] pub enum Said { Join, Bring, No }
/// Which button it was, first to last. None: it went away without one (another screen, the end of orbit).
fn meant(dialog: u32, button: i32) -> Option<Said> { match (dialog, button) { (PLAIN | PLAIN_OUT, 0) => Some(Said::Join), (PLAIN | PLAIN_OUT, 1) => Some(Said::No), (BRING | BRING_OUT, 0) => Some(Said::Bring), (BRING | BRING_OUT, 1) => Some(Said::Join), (BRING | BRING_OUT, 2) => Some(Said::No), _ => None } }
/// Where somebody is: in orbit for so many ms; in the world, with the roster open or not, as the one who decides where the fireteam goes or not; on the way.
#[derive(Clone, Copy, PartialEq, Debug)] enum Place { Orbit(u64), World { roster: bool, leads: bool }, Between }
/// Which question, if any. In a match or the Tower nobody is asked, unless they open the roster themselves; who follows is asked in orbit, as only the leader can take a fireteam out. quiet: ms since the last button was let go, so that a press meant for something else is no answer; free: no page of ours and nothing being written.
fn which(p: Place, quiet: u64, free: bool, lead: bool) -> Option<u32> { if !free || quiet < 700 { return None } match p { Place::Orbit(t) if t >= 1500 => Some(if lead { BRING } else { PLAIN }), Place::World { roster: true, leads: true } => Some(if lead { BRING_OUT } else { PLAIN_OUT }), _ => None } }
/// A yes from out of an activity: first home to orbit, then the fireteam.
static LATER: Mutex<Option<(u32, Said, std::time::Instant)>> = Mutex::new(None);
/// After a match: is somebody waiting for our answer? Then the next search does not begin by itself, or the question would be gone again after five seconds. Only for who is alone: a group goes on together.
pub fn waits() -> bool { on() && star::caller().is_some() && !star::with_others() }
/// window: the dialog itself. owner: what a question belongs to in the game, {kind, token}: the dialog leaves its answer in the token (+0x89c, +0x8b0), and whoever asked looks there (exe+0x97bc70, as 15 places of the game do).
struct Asked { whose: u32, dialog: u32, window: usize, owner: [usize; 2] } static ASKED_: Mutex<Option<Asked>> = Mutex::new(None);
static TOASTS: Mutex<Vec<(String, String)>> = Mutex::new(Vec::new());
/// Does the question stand there? The buttons are its own then.
pub fn asking() -> bool { ASKED_.lock().is_ok_and(|a| a.is_some()) }
/// Can a question come where we are, or does one stand there? Then only the one it is about is named (star::listen).
static TURNS: AtomicBool = AtomicBool::new(false); pub fn turns() -> bool { TURNS.load(Relaxed) }
/// A line in the game's own toast. From any thread; it is shown with the next reading of the input.
pub fn say(head: &str, t: &str) { if let Ok(mut l) = TOASTS.lock() { if l.len() < 8 { l.push((head.into(), t.into())); } } }
pub fn sent() { say("Invite Sent", "An invitation to join your game has been sent."); }      // with the words: asked for by its number alone the game showed its bar empty (the user's picture, 31 Dec 2026)
unsafe fn at<F: Copy>(b: usize, f: usize) -> F { let p = b + f; std::mem::transmute_copy(&p) }
unsafe fn known(b: usize) -> bool { [(0x9795d0usize, [0x89u8, 0x11, 0xc7, 0x41, 4, 0, 0, 0]), (0x97c9a0, [0xf, 0xb6, 5, 0xb9, 0xce, 0xef, 1, 0xc3]), (0x97b980, [0xc7, 1, 0xc5, 0x9d, 0x1c, 0x81, 0xc7, 0x41]), (0x97be00, [0x48, 0x89, 0x5c, 0x24, 8, 0x57, 0x48, 0x83]), (0x97bc10, [0x48, 0x83, 0xec, 0x58, 0x45, 0x8b, 0x51, 4]), (0x97c9b0, [0x48, 0x8d, 0x5, 0xb8, 0xc5, 0xef, 0x1, 0x48]), (0x97b440, [0x48, 0x8d, 0x5, 0x69, 0x6b, 0xef, 0x1, 0xc3]), (0x9aa490, [0x48, 0x83, 0xec, 0x28, 0x8b, 0x5, 0x5a, 0x62]), (0x97bc70, [0x40, 0x55, 0x56, 0x41, 0x57, 0x48, 0x83, 0xec]), (0x9794d0, [0x48, 0x83, 0xec, 0x28, 0x48, 0x8b, 1, 0x48]), (0x97b030, [0x48, 0x83, 0xec, 0x38, 0x8b, 2, 0x48, 0x8d]), (0x979680, [0xc7, 0x81, 0x1c, 6, 0, 0, 0xc5, 0x9d])].iter().all(|(f, w)| { let is = *((b + f) as *const [u8; 8]); if is != *w { l!("ASK unexpected game code at {f:#x}: {is:02x?}"); return false } true }) }
#[repr(C, align(16))] struct Room([u8; 0x900]);
/// Does our dialog still stand? The game takes its windows away by itself as well, and says nothing then. It is there while it holds on to the token with us and is in one of the two lists of windows (exe+0x97dd90 goes through them the same way).
unsafe fn stands(b: usize, q: &Asked) -> bool {
    if q.owner[1] == 0 || *((q.owner[1] + 8) as *const i32) < 2 { return false } let root = at::<unsafe extern "system" fn() -> usize>(b, 0x97c9b0)();
    (0..2).any(|l| { let head = root + 0xd0 + 0x38 * l; let mut n = *(head as *const usize); for _ in 0..256 { if n == head || n == 0 { return false } if n == q.window + 0x540 { return true } n = *(n as *const usize); } false })
}
/// Which button, if one was pressed.
unsafe fn answer(b: usize, q: &mut Asked) -> Option<i32> { let mut r = [0u32; 16]; (q.owner[1] != 0 && at::<unsafe extern "system" fn(*mut usize, *mut u32) -> u8>(b, 0x97bc70)(q.owner.as_mut_ptr(), r.as_mut_ptr()) != 0).then_some(r[6] as i32) }
/// The question is over: `shut` also takes it off the screen, as the game closes one of its windows.
unsafe fn over(b: usize, mut q: Asked, shut: bool) { if shut && stands(b, &q) { at::<unsafe extern "system" fn(usize)>(b, 0x9aa490)(q.window); } if q.owner[1] != 0 { at::<unsafe extern "system" fn(*mut usize)>(b, 0x9794d0)(&mut q.owner[1]); } }
unsafe fn show(b: usize, dialog: u32, whose: u32) -> Option<Asked> {
    if at::<unsafe extern "system" fn() -> u8>(b, 0x97c9a0)() == 0 { return None }      // no dialogs just now
    let (mut o, mut q) = (Room([0; 0x900]), Room([0; 0x900])); let (o, q) = (o.0.as_mut_ptr(), q.0.as_mut_ptr()); let mut nobody = [b + 0x129b888, 0usize];      // it belongs to no page, so it stands in front of the menu as well
    at::<unsafe extern "system" fn(*mut u8, i32, i32) -> usize>(b, 0x9795d0)(o, 1, 4); at::<unsafe extern "system" fn(*mut u8) -> usize>(b, 0x97b980)(q); *(o.add(0x18) as *mut u32) = 0;
    if at::<unsafe extern "system" fn(*const u32, *mut u8) -> u8>(b, 0x97be00)(&dialog, q) == 0 { l!("ASK the game has no such dialog"); return None }
    let root = at::<unsafe extern "system" fn() -> usize>(b, 0x97c9b0)(); let w = at::<unsafe extern "system" fn(*mut usize, usize, *mut u8, *mut u8) -> usize>(b, 0x97bc10)(nobody.as_mut_ptr(), root, o, q); if w == 0 { return None } Some(Asked { whose, dialog, window: w, owner: nobody })
}
unsafe fn toast(b: usize, head: &str, t: &str) {
    if t.is_empty() { let who = at::<unsafe extern "system" fn() -> usize>(b, 0x97b440)(); at::<unsafe extern "system" fn(usize, *const u32, *const u8) -> i32>(b, 0x97b030)(who, &SENT, std::ptr::null()); return }
    let mut s = Room([0; 0x900]); let s = s.0.as_mut_ptr(); at::<unsafe extern "system" fn(*mut u8) -> usize>(b, 0x979680)(s); for (f, t) in [(0x200usize, head), (0x400, t)] { let mut w: Vec<u16> = t.encode_utf16().take(250).collect(); w.push(0); std::ptr::copy_nonoverlapping(w.as_ptr(), s.add(f) as *mut u16, w.len()); }
    let who = at::<unsafe extern "system" fn() -> usize>(b, 0x97b440)(); at::<unsafe extern "system" fn(usize, *const u32, *const u8) -> i32>(b, 0x97b030)(who, &JOINED, s);
}
/// With every reading of the input. held: is any button down?
pub unsafe fn tick(held: bool) {
    static OK: AtomicU32 = AtomicU32::new(0); static LAST: AtomicU64 = AtomicU64::new(0); static AGAIN: AtomicU64 = AtomicU64::new(0); if !on() { return } let now = GetTickCount64(); if held { LAST.store(now, Relaxed); }
    let l = gamelog::latest(); if l.is_empty() || l.starts_with("bootflow") || l.starts_with("character") { return } let b = GetModuleHandleW(std::ptr::null()) as usize; if OK.load(Relaxed) == 0 { let k = known(b); OK.store(2 - k as u32, Relaxed); l!("ASK {}", if k { "ready" } else { "the game is not asked" }); } if OK.load(Relaxed) != 1 { return }
    let line = TOASTS.lock().ok().and_then(|mut t| if t.is_empty() { None } else { Some(t.remove(0)) }); if let Some((h, t)) = line { l!("ASK a toast of the game's"); toast(b, &h, &t); }
    let place = if l.starts_with("setup:orbit ") { gamelog::entered("setup:orbit").map_or(Place::Between, |f| Place::Orbit((kmd::frames() as u64).saturating_sub(f) * 1000 / pace::rate().max(1) as u64)) } else if l.starts_with("activity:in_world") { Place::World { roster: AT.load(Relaxed) == ROSTER && mouse::pointing(), leads: !star::follows() } } else { Place::Between };
    if let Ok(mut w) = LATER.lock() { if let Some((n, s, t)) = *w { if matches!(place, Place::Orbit(x) if x >= 500) { *w = None; drop(w); return star::answer(n, s) } if t.elapsed().as_secs() < 60 { return } l!("ASK it never came to orbit"); *w = None; } }
    let Ok(mut a) = ASKED_.lock() else { return }; TURNS.store(a.is_some() || matches!(place, Place::Orbit(_) | Place::World { roster: true, leads: true }), Relaxed);
    if let Some(i) = a.as_mut().and_then(|w| answer(b, w)) {
        let Some(w) = a.take() else { return }; let (whose, said) = (w.whose, meant(w.dialog, i)); l!("ASK the game's question {:08x} was answered with button {i}: {said:?}", w.dialog); over(b, w, false); drop(a); let Some(s) = said else { AGAIN.store(now + 5000, Relaxed); return };
        if s != Said::No && matches!(place, Place::World { .. }) { if !search::home(b) { AGAIN.store(now + 5000, Relaxed); return } if let Ok(mut l) = LATER.lock() { *l = Some((whose, s, std::time::Instant::now())); } return }
        return star::answer(whose, s)
    }
    // orbit is over (a leader has started, a search has begun): the question goes with it and comes back in the next orbit. Left alone it would stay in front of everything, and its Join would do nothing
    if let Some(w) = a.take() {
        if !stands(b, &w) { l!("ASK the game has taken the question away"); over(b, w, false); AGAIN.store(now + 2000, Relaxed); return }
        if place == Place::Between { l!("ASK gone on without an answer: the question is closed"); return over(b, w, true) }
        if !star::invites(w.whose) { l!("ASK whoever it was invites no more: the question is closed"); return over(b, w, true) }
        *a = Some(w); return
    }
    let Some((whose, name, lead)) = star::caller() else { return }; if now < AGAIN.load(Relaxed) { return }
    let Some(d) = which(place, now - LAST.load(Relaxed), !open() && !chat::typing(), lead) else { return };
    let (may, tell) = star::may_ask(whose); if !may { return } *a = show(b, d, whose); if a.is_some() { l!("ASK the game asks: {d:08x}"); if tell { star::tell_who(whose, &name); } } else { AGAIN.store(now + 2000, Relaxed); }
}
// ---- Y in orbit ----
/// "Invite Friends" there asked the console for its list of people. The list there is here is the game's own, in its roster: the menu is opened and turned to it, by its own buttons.
static WAY: Mutex<Option<(u64, u64, u32)>> = Mutex::new(None);      // begun, last press, presses
pub fn roster() { if let Ok(mut w) = WAY.lock() { *w = Some((unsafe { GetTickCount64() }, 0, 0)); } }
#[derive(Clone, Copy, PartialEq, Debug)] pub enum Press { Menu, Left, None, Done }
/// at the roster: done. since: ms since the last press; n: how many there were.
fn next(there: bool, inside: bool, since: u64, n: u32, all: u64) -> Press { if there || all > 5000 || n > 6 { Press::Done } else if since < 100 && n > 0 { if n == 1 { Press::Menu } else { Press::Left } } else if n == 0 { Press::Menu } else if inside && since > 450 { Press::Left } else { Press::None } }
pub fn on_the_way(there: bool, inside: bool) -> Option<Press> { let mut w = WAY.lock().ok()?; let (from, last, n) = (*w)?; let t = unsafe { GetTickCount64() }; let p = next(there, inside, t - last, n, t - from); if p == Press::Done { *w = None; return None } if matches!(p, Press::Menu | Press::Left) && (n == 0 || t - last >= 100) { *w = Some((from, t, n + 1)); } Some(p) }
#[cfg(test)] mod tests { use super::*;
    #[test] fn only_a_button_is_an_answer() { assert_eq!((meant(PLAIN, 0), meant(PLAIN, 1), meant(BRING, 0), meant(BRING, 1), meant(BRING, 2)), (Some(Said::Join), Some(Said::No), Some(Said::Bring), Some(Said::Join), Some(Said::No))); for (d, i) in [(PLAIN, -1), (PLAIN, 2), (BRING, 3), (BRING, -1), (0x7823378b, 0)] { assert_eq!(meant(d, i), None); } }
    #[test] fn nobody_is_asked_in_a_match() {
        assert_eq!(which(Place::Orbit(1500), 700, true, false), Some(PLAIN)); assert_eq!(which(Place::Orbit(1500), 700, true, true), Some(BRING)); let w = |roster, leads| Place::World { roster, leads }; assert_eq!(which(w(false, true), 9999, true, false), None, "a match goes on"); assert_eq!(which(w(true, true), 9999, true, false), Some(PLAIN_OUT), "the roster was opened"); assert_eq!(which(w(true, true), 9999, true, true), Some(BRING_OUT));
        assert_eq!(which(w(true, false), 9999, true, false), None, "a follower is asked in orbit"); assert_eq!(which(Place::Between, 9999, true, false), None); assert_eq!(which(Place::Orbit(200), 9999, true, false), None, "it has only just begun"); assert_eq!(which(Place::Orbit(9999), 300, true, false), None, "a button was down a moment ago"); assert_eq!(which(Place::Orbit(9999), 9999, false, false), None, "something else is open"); }
    #[test] fn the_way_to_the_roster() { assert_eq!(next(false, false, 9, 0, 0), Press::Menu); assert_eq!(next(false, false, 50, 1, 50), Press::Menu); assert_eq!(next(false, false, 300, 1, 300), Press::None, "the menu is not there yet"); assert_eq!(next(false, true, 500, 1, 500), Press::Left); assert_eq!(next(false, true, 50, 2, 600), Press::Left); assert_eq!(next(true, true, 200, 3, 900), Press::Done); assert_eq!(next(false, false, 900, 1, 5001), Press::Done, "it never came"); }
}
