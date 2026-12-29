// SPDX-License-Identifier: GPL-2.0-or-later
//! THE GAME'S OWN FRIENDS LIST (28 Dec 2026, D1_NATIVE_FRIENDS=1): the roster's FRIENDS column filled by the console's answers instead of by our rows, so that the rows, what they say and their menu are the game's.
//! What the game does (exe): 1084xxx..108dxxx ask the console: PresenceService slot 11 (everybody of the social group "People") and SocialService slot 9 (their profiles) at once, 1088020 joins the two by the user number and makes entries of 0x58 bytes
//! (+0 the number, +0x30 the gamertag, +0x44: 0 offline, 1 online, 2 in this game); 103b4f0 copies them (0x17A60 bytes a user at *(exe+2a461d0), count +0x17A30); 6a08a0 makes roster rows of them.
//! It always took our answer: an empty list gave an empty column. Nothing was ever logged for the empty list (lib.rs "(empty)"), which looked like "never picked up".
//! Who they are says our own server: /local/friends, a line for each: user number, 0 offline / 1 online / 2 in the game, name.
use super::*;
use std::sync::{Mutex, OnceLock};
pub fn on() -> bool { static O: OnceLock<bool> = OnceLock::new(); *O.get_or_init(|| env("D1_NATIVE_FRIENDS").as_deref() == Some("1")) }
/// The lists that were given out; the game reads one to its end while a newer one may already be there.
static GIVEN: Mutex<Vec<Vec<String>>> = Mutex::new(vec![]); static LAST: AtomicUsize = AtomicUsize::new(usize::MAX);
/// Objects by what they say: the same one again for the same words, because nothing here is ever freed.
unsafe fn thing(name: String) -> P { static M: Mutex<std::collections::BTreeMap<String, usize>> = Mutex::new(std::collections::BTreeMap::new()); *M.lock().unwrap().entry(name).or_insert_with_key(|n| probe(n) as usize) as P }
fn ask() -> Option<Vec<String>> {
    let (code, _, _, b) = xhr::exchange("GET", "http://local/local/friends", &[], b"").ok()?; if code != 200 { return None }
    Some(String::from_utf8_lossy(&b).lines().filter(|l| l.split('\t').count() == 3 && l.split('\t').next().is_some_and(|x| x.parse::<u64>().is_ok())).take(100).map(|l| l.to_string()).collect())
}
fn given(l: Vec<String>) -> usize { let mut g = GIVEN.lock().unwrap(); if g.get(LAST.load(Relaxed)) != Some(&l) { l!("NATIVE the game gets {} friend(s), {} in the game", l.len(), l.iter().filter(|x| x.split('\t').nth(1) == Some("2")).count()); let i = g.iter().position(|x| *x == l).unwrap_or(g.len()); if i == g.len() { g.push(l); } LAST.store(i, Relaxed); } LAST.load(Relaxed) }
/// A list that is not the friends list.
fn keep(l: Vec<String>) -> usize { let mut g = GIVEN.lock().unwrap(); g.iter().position(|x| *x == l).unwrap_or_else(|| { g.push(l); g.len() - 1 }) }
/// The numbers in a list of the game's own (IVectorView of strings).
unsafe fn wanted(v: usize) -> Vec<String> {
    if v == 0 { return vec![] } let mut n = 0u32; let size: unsafe extern "system" fn(P, *mut u32) -> i32 = std::mem::transmute(vt(v as P, 7)); if size(v as P, &mut n) < 0 { return vec![] } let at: unsafe extern "system" fn(P, u32, *mut P) -> i32 = std::mem::transmute(vt(v as P, 6));
    (0..n.min(200)).map(|i| { let mut h = std::ptr::null_mut(); if at(v as P, i, &mut h) < 0 { String::new() } else { user::text(h) } }).collect()
}
/// Both questions of one round come within a moment of each other: the same answer for both.
fn list() -> usize { static L: Mutex<Option<(std::time::Instant, usize)>> = Mutex::new(None); let mut l = L.lock().unwrap(); if let Some((t, i)) = *l { if t.elapsed().as_millis() < 500 { return i } } let i = given(ask().unwrap_or_default()); *l = Some((std::time::Instant::now(), i)); i }
pub unsafe fn call(t: &str, n: usize, p: [usize; 6]) -> Option<i32> {
    if !on() { return None } let obj = |o: usize, k: String| { *(o as *mut P) = thing(k); Some(0) }; let num = |o: usize, v: u32| { *(o as *mut u32) = v; Some(0) }; let str = |o: usize, v: &str| { *(o as *mut P) = user::hstring(v); Some(0) };
    match (t, n) {
        // GetPresenceForSocialGroupAsync(group, out), and the one that brings the profiles of the same people
        ("PresenceService", 11) | ("SocialService", 9) => { watch(); let k = format!("NfPals:{}", list()); let _ = thing(k.clone()); *(p[1] as *mut P) = aop::done(aop::Val::Ptr(thing(k) as usize), 0); return Some(0) }
        // The same two questions for certain people, (their numbers, out): asked for clan-mates and others who are no friends (exe+104b8f0). Whom we do not know is left out, which the game bears.
        ("PresenceService", 9) | ("SocialService", 8) => { let who = wanted(p[0]); let now = list(); let all = GIVEN.lock().unwrap().get(now).cloned().unwrap_or_default(); let l = who.iter().filter_map(|i| all.iter().find(|x| x.split('\t').next() == Some(i)).cloned()).collect(); let i = keep(l); *(p[1] as *mut P) = aop::done(aop::Val::Ptr(thing(format!("NfPals:{i}")) as usize), 0); return Some(0) }
        _ => {}
    }
    let (k, v) = t.strip_prefix("Nf")?.split_once(':')?;
    if k == "Pals" { let g = GIVEN.lock().unwrap(); let l = g.get(v.parse::<usize>().ok()?)?; return match n { 6 => match l.get(p[0] as u32 as usize) { Some(x) => { let x = x.clone(); drop(g); obj(p[1], format!("NfPal:{x}")) } None => Some(0x8000000Bu32 as i32) }, 7 => num(p[0], l.len() as u32), _ => None } }
    let mut w = v.splitn(3, '\t'); let (id, st, name) = (w.next()?, w.next()?, w.next().unwrap_or(""));
    match (k, n) {
        // PresenceRecord: 6 XboxUserId, 7 State (1 online, 3 offline), 8 the titles. Profile of the same person: 13 Gamertag, 15 XboxUserId
        ("Pal", 6 | 15) => str(p[0], id), ("Pal", 7) => num(p[0], if st == "0" { 3 } else { 1 }), ("Pal", 8) => obj(p[0], format!("NfTitles:{v}")), ("Pal", 13) => str(p[0], &user::coded(name)),
        ("Titles", 7) => num(p[0], (st == "2") as u32), ("Titles", 6) => if st == "2" && p[0] as u32 == 0 { obj(p[1], format!("NfTitle:{v}")) } else { Some(0x8000000Bu32 as i32) },
        // PresenceTitleRecord: 7 TitleId (our XboxLiveConfiguration says none, which the game reads as 0), 10 IsTitleActive
        ("Title", 7) => num(p[0], 0), ("Title", 10) => { *(p[0] as *mut u8) = 1; Some(0) }
        _ => None,
    }
}
/// The game asks once and then waits for the console to tell of changes (a line to Xbox Live, which is not here). So: when our list has changed, its user is marked as "all of it again, now" (what exe+103c1f0 does, and the time of the last question away).
fn watch() {
    static ONCE: std::sync::Once = std::sync::Once::new(); ONCE.call_once(|| { std::thread::spawn(|| { loop {
        std::thread::sleep(std::time::Duration::from_secs(2)); let Some(l) = ask() else { continue }; if GIVEN.lock().unwrap().get(LAST.load(Relaxed)) == Some(&l) { continue }
        unsafe { let b = GetModuleHandleW(std::ptr::null()) as usize; let a = *((b + 0x2a461d0) as *const usize); if a == 0 { continue } for i in 0..4 { let u = a + i * 0x17a60; if *((u + 0x17a20) as *const u64) != 0 { *((u + 0x17a48) as *mut u64) = 0; *((u + 0x17a40) as *mut u32) = 2; } } }
    } }); });
}
/// `native` on the live link: what the game's own list holds: how many, and of each what it is (no names).
pub unsafe fn told() -> String {
    let b = GetModuleHandleW(std::ptr::null()) as usize; let a = *((b + 0x2a461d0) as *const usize); let q = *((b + 0x2a47fa0) as *const usize); if a == 0 || q == 0 { return "no list".into() }
    let mut s = format!("on {}, question state {} (4 ready, 5 failed)", on(), *((q + 0x2f4a4) as *const u32)); for i in 0..4 { let u = a + i * 0x17a60; if *((u + 0x17a20) as *const u64) == 0 { continue } let n = *((u + 0x17a30) as *const u32); s += &format!("; user {i}: {n} friends"); for k in 0..n.min(8) as usize { let e = u + k * 0x58; s += &format!(" [number {}, name {} letters, state {}]", *(e as *const u64) != 0, std::slice::from_raw_parts((e + 0x30) as *const u8, 16).iter().take_while(|x| **x != 0).count(), *((e + 0x44) as *const u32)); } } s
}
