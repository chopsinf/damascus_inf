// SPDX-License-Identifier: GPL-2.0-or-later
//! The console's party: one local player, on this PC only. Five events: 24 -> exe+0x1005f00, 20 -> 0x10064f0, 18 -> 0x10065a0, 22 -> 0x1006290, 16 -> 0x1006620.
//! The last one is what "waiting for party session register" waits for (flag exe+0x2a1098a, notice 0x1e, exe+0x6feec0); without it the game gives up after 20 s, in every orbit.
//! Slots from exe+0x1005f00 (session ready event), 0x10064f0 (party changed event),
//! 0x10054c0 (reading a party view) and 0x10092b0 to 0x100a660 (requests).
use super::*; use std::sync::atomic::{AtomicBool, AtomicU64}; use user::{hstring, text};
#[derive(Default)] struct Party { exists: bool, game: Option<String>, on_ready: Vec<usize>, on_change: Vec<usize>, on_game: Vec<usize>, others: Vec<u64>, led: String, mine: String, kept: u32 }      // led: the session of the one whose fireteam we follow; mine: our own from before; kept: how often ours was put aside for it
static P_: std::sync::Mutex<Party> = std::sync::Mutex::new(Party { exists: false, game: None, on_ready: Vec::new(), on_change: Vec::new(), on_game: Vec::new(), others: Vec::new(), led: String::new(), mine: String::new(), kept: 0 });
/// Tell the game from another thread, a moment later, as the console does.
fn raise(ready: bool) { let l: Vec<usize> = { let p = P_.lock().unwrap(); if ready { p.on_ready.iter().chain(&p.on_game).copied().collect() } else { p.on_change.clone() } }; std::thread::spawn(move || { std::thread::sleep(std::time::Duration::from_millis(100)); for h in l { unsafe {
    let f: unsafe extern "system" fn(P, P, P) -> i32 = std::mem::transmute(vt(h as P, 3)); let r = f(h as P, std::ptr::null_mut(), probe(if ready { "PaReady" } else { "PaChanged" })); l!("PARTY event {} -> {r:#x}", if ready { "session ready" } else { "party changed" }); } } }); }
/// FIRETEAM (D1_FIRETEAM=1, 28 Dec 2026). On the console an invitation is accepted outside the game: the system puts the player into the other's party, and the game learns of it only because the party's game session is another one. It reads that session
/// (mps.rs: PartyNonce, TransportDescription, UserId), compares the nonce with its own fireteam's (exe+0x6fe2d0), leaves its fireteam if somebody else is in it (exe+0x6fdaa2) and joins the other by itself (exe+0x6fdb15 -> 0x6bd080). So the whole of it happens here:
/// our server says whose fireteam we are in on the star and which session that one's game has registered, and our party gets this session. The other way round the party is gone, which makes the game leave and begin one of its own (exe+0x6fc540).
pub fn fireteam() -> bool { static ON: std::sync::OnceLock<bool> = std::sync::OnceLock::new(); *ON.get_or_init(|| env("D1_FIRETEAM").is_some_and(|x| x == "1")) }
/// Whose fireteam the star says we are in, "-" none; and the one we have left through the game's own "LEAVE FIRETEAM?", until the star knows it, too. Before 28 Dec 2026, 12:00 nobody told the star, and three seconds later the game was taken back.
static LEAD: std::sync::Mutex<String> = std::sync::Mutex::new(String::new()); static LEFT: std::sync::Mutex<Option<(String, u32)>> = std::sync::Mutex::new(None);
/// What to do about somebody we have left, once a second: (tell the star now, it is over).
fn parting(left: &str, lead: &str, n: u32) -> (bool, bool) { if lead != left || n > 30 { (false, true) } else { (n % 5 == 0, false) } }
fn name_of(r: &str) -> String { r.split('|').nth(1).unwrap_or("").into() }
// ---- "Boot Fireteam Member" and "Promote to Leader" in the roster ----
/// Who leads the fireteam in the game: ourselves, or the Xbox user number of somebody else (0: not known). The game chooses by itself when the leader goes, and the leader may hand it on; the star then has to know it, because it only listens to the leader's search.
/// The star believes only its own leader about that ("lead N"), or, once that one is gone, whoever leads now ("fireteam lead").
static LEADS: AtomicBool = AtomicBool::new(false); static LED: AtomicU64 = AtomicU64::new(0); static BOOTS: AtomicUsize = AtomicUsize::new(0);
/// Whose games are in our game's fireteam at this moment (Xbox user numbers, without ours). What the console's party says is earlier: ours names the leader's session from the first try on, and in the log of 28 Dec 2026 the game was in 1.5 s after it, or refused after 0.9.
static INSIDE: std::sync::Mutex<Vec<u64>> = std::sync::Mutex::new(Vec::new());
// ---- the launch waits for whoever is still coming ----
/// THE GAME'S OWN WAY: whoever leads works out in every step in orbit whether the fireteam may start (exe+0x5f66b0), everybody sees it, and the countdown of the Launch button is called off while the answer is not 0 (exe+0x5f6820). 0x15 is its answer while a join into the fireteam is under way
/// (exe+0xc09f60 -> reason 0xc of exe+0x703300 -> 0x15 of exe+0x703fa0). But its session hears of somebody only when their game knocks, and after a yes on the star that is a second or two later: 28 Dec 2026, 23:33 the leader searched 234 ms after the first try, and the knock came to a closed door.
/// So the same answer is given from the yes on, for PATIENCE at most. An activity that is already chosen (exe+0x5cd810: after a match, or our `search`) sets out past that question (exe+0x5f61b9); there it is asked, too.
/// PATIENCE: a join takes about two seconds, a second try after a refusal about eight; after a match the game itself gives up when fifteen have gone by (exe+0x2ca964, exe+0x5f6a70).
const PATIENCE: u64 = 12_000; static WAITS: AtomicBool = AtomicBool::new(false); static BIT: AtomicU32 = AtomicU32::new(0); static MAY: AtomicUsize = AtomicUsize::new(0); static HEADS: AtomicUsize = AtomicUsize::new(0);
/// seen: whom we wait for, since when; anew each time we are back in orbit.
fn waits(seen: &mut Vec<(u32, u64)>, l: &[u32], orbit: bool, now: u64) -> bool { if !orbit { seen.clear(); return false } seen.retain(|x| l.contains(&x.0)); for n in l { if !seen.iter().any(|x| x.0 == *n) { seen.push((*n, now)); } } seen.iter().any(|x| now.saturating_sub(x.1) < PATIENCE) }
pub fn waiting() -> bool { WAITS.load(Relaxed) }
/// In the place of exe+0x7033a0 at exe+0x5f67a5. o: activity 2, level 2, answer 4, whose fault it is 4 (one bit for each player).
unsafe extern "system" fn may(activity: u16, level: u16, o: *mut u32, x: *mut u32) { let f: unsafe extern "system" fn(u16, u16, *mut u32, *mut u32) = std::mem::transmute(MAY.load(Relaxed)); f(activity, level, o, x); if waiting() && *o.add(1) == 0 { *o.add(1) = 0x15; *o.add(2) = BIT.load(Relaxed); } }
/// In the place of exe+0x4da8d0 (do we lead?) at exe+0x5f61b9, where the next step would be to set out.
unsafe extern "system" fn heads(which: i32) -> u8 { let f: unsafe extern "system" fn(i32) -> u8 = std::mem::transmute(HEADS.load(Relaxed)); if waiting() { return 0 } let r = f(which); if r != 0 && search::too_many(GetModuleHandleW(std::ptr::null()) as usize) { 0 } else { r } }
/// The `call` (or the `jmp` a function ends with) at this place goes to ours instead; `real` keeps where it went.
pub unsafe fn instead(b: usize, place: usize, target: usize, real: &AtomicUsize, ours: usize) -> bool {
    let p = b + place; let mut was = [if *(p as *const u8) == 0xe9 { 0xe9u8 } else { 0xe8 }, 0, 0, 0, 0]; was[1..].copy_from_slice(&((target as i64 - place as i64 - 5) as i32).to_le_bytes()); if *(p as *const [u8; 5]) != was { return false } let c = mouse::room(b); if c.is_null() { return false } real.store(b + target, Relaxed);
    let mut w = vec![0x48u8, 0xb8]; w.extend(ours.to_le_bytes()); w.extend([0xff, 0xe0]); std::ptr::copy_nonoverlapping(w.as_ptr(), c as *mut u8, w.len()); let d = ((c as i64 - (p as i64 + 5)) as i32).to_le_bytes();
    let mut o = 0; VirtualProtect(p as P, 5, 0x40, &mut o); *((p + 1) as *mut [u8; 4]) = d; VirtualProtect(p as P, 5, o, &mut o); mouse::fresh(p, 5); true
}
/// The numbers there may be in what the game keeps about a player (0xe8 bytes) -> whose it is.
fn whose(l: &[u8], known: &[u64]) -> Option<u64> { let mut f = (0..l.len().saturating_sub(7)).step_by(4).filter_map(|i| { let x = u64::from_le_bytes(l[i..i + 8].try_into().ok()?); known.contains(&x).then_some(x) }); let x = f.next()?; f.all(|y| y == x).then_some(x) }
/// The game's fireteam session, while it stands (as exe+0xc0d4a0 asks), and what it keeps about a player of it: +0x1c50 how many, +0x1c54 which there are, from +0x1c58 on 0xe8 bytes each, +0xc of these the machine.
unsafe fn session(b: usize) -> Option<usize> { let get: unsafe extern "system" fn(i32, *mut usize) -> u8 = std::mem::transmute(b + 0x4da320); let mut s = 0usize; (get(0, &mut s) != 0 && s != 0 && *((s + 0x8c68) as *const i32) > 3 && *((s + 0x628) as *const i32) != -1).then_some(s) }
/// Everybody on the lists of the groups there are now, each as the game has them.
pub unsafe fn bodies() -> Vec<[u8; 0xe8]> { let mut o = vec![]; let Some(s) = session(GetModuleHandleW(std::ptr::null()) as usize) else { return o }; for i in 0..20 { if let Some(p) = player(s, i) { let mut b = [0u8; 0xe8]; b.copy_from_slice(p); o.push(b); } } o }
unsafe fn player(s: usize, i: usize) -> Option<&'static [u8]> { (i < 20 && *((s + 0x620 + 0x1c54) as *const u32) >> i & 1 != 0).then(|| std::slice::from_raw_parts((s + 0x620 + 0x1c58 + 0xe8 * i) as *const u8, 0xe8)) }
/// In the place of exe+0xc0cfa0 for that one button: the game boots them, and the star hears of it, or they would be brought back three seconds later. which 0: the fireteam's session.
unsafe extern "system" fn boots(which: i32, n: i32, why: i32) -> u8 {
    let known = P_.lock().unwrap().others.clone(); let who = if which == 0 && n >= 0 { session(GetModuleHandleW(std::ptr::null()) as usize).and_then(|s| player(s, n as usize)).and_then(|l| whose(l, &known)) } else { None };
    let real: unsafe extern "system" fn(i32, i32, i32) -> u8 = std::mem::transmute(BOOTS.load(Relaxed)); let r = real(which, n, why); l!("FIRETEAM boots player {n}: {}, {}", if r != 0 { "done" } else { "refused" }, if who.is_some() { "known" } else { "not known" });
    if let (true, Some(x)) = (r != 0, who) { std::thread::spawn(move || { let n = number(&x.to_string()); if n > 0 && pages::friends::on() { pages::friends::order(&format!("boot {n}")); } }); } r
}
/// With every reading of the input.
pub unsafe fn tick() {
    static OK: AtomicU32 = AtomicU32::new(0); if !fireteam() { return } let b = GetModuleHandleW(std::ptr::null()) as usize;
    if OK.load(Relaxed) == 0 { let fits = *((b + 0xc0d4a0) as *const u64) == 0x24548d4828ec8348 && *((b + 0x4da320) as *const u64) == 0x4501506b01058b48; OK.store(2 - fits as u32, Relaxed); if fits { hear(b); let a = instead(b, 0x5f67a5, 0x7033a0, &MAY, may as *const () as usize) && instead(b, 0x5f61b9, 0x4da8d0, &HEADS, heads as *const () as usize); l!("FIRETEAM {}", if a { "the launch waits for whoever is still joining" } else { "unexpected game code: the launch waits for nobody" }); } else { l!("FIRETEAM unexpected game code: Boot and a new leader stay between the games"); } }
    static NEXT: AtomicU64 = AtomicU64::new(0); let now = GetTickCount64(); if OK.load(Relaxed) != 1 || now < NEXT.load(Relaxed) { return } NEXT.store(now + 300, Relaxed);
    let (mut own, mut led, mut inside, mut bit) = (false, 0, vec![], 0u32); if let Some(s) = session(b) { let l = *((s + 0x62c) as *const i32); let me = *((s + 0x632c) as *const i32); own = l == me; let known = P_.lock().unwrap().others.clone();
        for i in 0..20 { let Some(p) = player(s, i) else { continue }; let m = i32::from_le_bytes([p[12], p[13], p[14], p[15]]); if m == me { bit |= 1 << i; } let w = whose(p, &known); if !own && l >= 0 && m == l && led == 0 { led = w.unwrap_or(0); } if let Some(w) = w { if m != me { inside.push(w); } } } }
    BIT.store(bit, Relaxed); *INSIDE.lock().unwrap() = inside;
    static SEEN: std::sync::Mutex<Vec<(u32, u64)>> = std::sync::Mutex::new(Vec::new()); let orbit = gamelog::latest().starts_with("setup:orbit since"); let w = own && waits(&mut SEEN.lock().unwrap(), &pages::friends::star::awaited(), orbit, now);
    if WAITS.swap(w, Relaxed) != w { l!("FIRETEAM {}", if w { "somebody is joining: the launch waits" } else { "the launch waits no longer" }); }
    if LEADS.swap(own, Relaxed) != own { l!("FIRETEAM {}", if own { "we lead it in the game" } else { "somebody else leads it in the game" }); } LED.store(led, Relaxed);
}
/// `jmp exe+0xc0cfa0` at exe+0x983636 goes by way of ours.
unsafe fn hear(b: usize) {
    let p = b + 0x983636; if *(p as *const [u8; 5]) != [0xe9, 0x65, 0x99, 0x28, 0] { return l!("FIRETEAM unexpected code at Boot") } let c = mouse::room(b); if c.is_null() { return l!("FIRETEAM no room near the game") } BOOTS.store(b + 0xc0cfa0, Relaxed);
    let mut w = vec![0x48u8, 0xb8]; w.extend((boots as *const () as usize).to_le_bytes()); w.extend([0xff, 0xe0]); std::ptr::copy_nonoverlapping(w.as_ptr(), c as *mut u8, w.len()); let d = ((c as i64 - (p as i64 + 5)) as i32).to_le_bytes();
    let mut o = 0; VirtualProtect(p as P, 5, 0x40, &mut o); *((p + 1) as *mut [u8; 4]) = d; VirtualProtect(p as P, 5, o, &mut o); mouse::fresh(p, 5);
}
/// Seconds in a row in which the star had another leader than the game -> is it time to say so? After three, then every eight.
fn claims(n: u32) -> bool { n >= 3 && (n - 3) % 8 == 0 }
fn follow() {
    static ONCE: std::sync::Once = std::sync::Once::new(); if !fireteam() { return }
    ONCE.call_once(|| { std::thread::spawn(|| { let (mut with, mut tries, mut odd, mut stay) = (String::new(), 0u32, 0u32, 0u32); let mut mine = 0u32; let (mut joined, mut shut, mut said) = (false, 0u32, 0u32); l!("FIRETEAM listens"); loop {
        std::thread::sleep(std::time::Duration::from_secs(1)); let own = P_.lock().unwrap().game.as_deref().map(name_of).unwrap_or_default(); let place = gamelog::latest(); let orbit = place.starts_with("setup:orbit since");
        let Ok((200, _, _, r)) = xhr::exchange("POST", "http://local/local/fireteam", &[], format!("{own}\t{}", orbit as u8).as_bytes()) else { continue }; let r = String::from_utf8_lossy(&r).into_owned();
        // whoever is in our fireteam's session is in our party, too: the game takes a session only from somebody who is (exe+0x6fe7e8)
        let all = |n: &str| mps::people(n).into_iter().filter(|x| *x != user::xuid()).collect::<Vec<_>>(); if orbit && !own.is_empty() { let l = all(&own); let mut q = P_.lock().unwrap(); if q.exists && q.others != l { l!("PARTY others here: {}", l.len()); q.others = l; drop(q); raise(false); } } let (lead, to) = r.split_once('\t').unwrap_or(("-", "")); *LEAD.lock().unwrap() = lead.into();
        { let mut l = LEFT.lock().unwrap(); if let Some((w, n)) = l.as_mut() { let (say, over) = parting(w, lead, *n); *n += 1; if over { *l = None; with.clear(); tries = 0; joined = false; } else { drop(l); if say && pages::friends::on() { l!("FIRETEAM left in the game: the star is told"); pages::friends::order("fireteam leave"); } continue } } }
        // who is really in: our own game says it of itself, whoever leads of the others, who may have an older version. The star forgets nothing, so it is said until it has heard it
        let inside = INSIDE.lock().unwrap().clone(); let star = pages::friends::on() && pages::friends::star::says_in(); said = said.saturating_sub(1);
        if star && said == 0 && !inside.is_empty() { if lead != "-" && pages::friends::star::coming() { if to == own { l!("FIRETEAM in {lead}'s now: the star is told"); pages::friends::order("fireteam in"); said = 3; } } else if LEADS.load(Relaxed) { let l = pages::friends::star::awaited(); if !l.is_empty() { for n in inside.iter().map(|x| number(&x.to_string())).filter(|n| l.contains(n)) { l!("FIRETEAM {n} is in ours now: the star is told"); pages::friends::order(&format!("in {n}")); said = 3; } } } }
        if lead == "-" { joined = false; shut = 0; if !with.is_empty() && !own.is_empty() && (orbit || place.starts_with("activity:")) {
            // whoever has nobody left with them has nothing to leave: their game would only load the orbit anew. Whoever led it gives the others ten seconds to go
            if all(&own).is_empty() { l!("FIRETEAM is over, nobody else in it"); with.clear(); tries = 0; stay = 0; let mut q = P_.lock().unwrap(); q.others.clear(); q.led.clear(); continue } if to == "stay" && stay < 10 { stay += 1; continue } stay = 0;
            l!("FIRETEAM left"); with.clear(); tries = 0; { let mut q = P_.lock().unwrap(); q.exists = false; q.game = None; q.others.clear(); q.led.clear(); } raise(false); } continue }
        // the star's leader is not the game's. They say it themselves; if they are gone, and nothing is heard of them, whoever leads now. In a match as well: until 28 Dec 2026, 21:30 the star heard of a Promote there only back in orbit
        let (first, led, leads) = (pages::friends::on() && pages::friends::star::leads(), LED.load(Relaxed), LEADS.load(Relaxed)); let other = (orbit || place.starts_with("activity:in_world")) && !own.is_empty() && if first { led != 0 && to == own } else { leads && to.is_empty() && pages::friends::star::follows() } && !all(&own).is_empty();
        if other { mine += 1; if claims(mine) { let n = if first { number(&led.to_string()) } else { 0 }; l!("FIRETEAM has another leader in the game: the star is told"); if n > 0 { pages::friends::order(&format!("lead {n}")); } else if !first { pages::friends::order("fireteam lead"); } } } else { mine = 0; }
        // their session is told only from orbit. Whoever was refused or came too late does not sit there without a word: they hear it once, and come in when it opens again
        if joined && !own.is_empty() && own != with && inside.is_empty() { joined = false; }      // the game has lost them
        if to.is_empty() && orbit && !own.is_empty() && !joined && inside.is_empty() { shut += 1; if shut == 3 { l!("FIRETEAM {lead}'s is closed: we wait for it"); pages::friends::ask::say("Fireteam Status", &format!("The Fireteam you tried to join is closed. You join {} when they are back in Orbit.", pages::friends::star::name_of(lead.parse().unwrap_or(0)))); } }
        if to.is_empty() || own.is_empty() || !orbit { continue } if shut > 0 { shut = 0; tries = 0; odd = 5; }
        if to == own { if !inside.is_empty() { if !joined { l!("FIRETEAM together with {lead}"); } joined = true; tries = 0; } with = to.into(); odd = 0; continue }
        // the leader's session is another one than ours: at first at once; later the game may just be changing it by itself (somebody left)
        // after a try of ours it is another one only when the game has given up and begun one of its own again (3.6 s after the first try in the log): that is a no, and it is tried again at once, four times in all
        if to != with { with = to.into(); tries = 0; odd = 5; } odd += 1; if odd < if tries > 0 { 2 } else { 6 } { continue } odd = 0; joined = false;
        if tries >= 4 { if tries == 4 { tries = 5; l!("FIRETEAM four tries for {lead}, no way in: the star is told"); pages::friends::ask::say("Fireteam Status", "Unable to join target player. Please try again later."); if pages::friends::on() { pages::friends::order("fireteam leave"); } } continue } tries += 1; if star && !pages::friends::star::coming() { pages::friends::order("fireteam coming"); }
        l!("FIRETEAM to {lead}, session {to}, try {tries}"); { let l = all(to); let mut q = P_.lock().unwrap(); q.exists = true; q.others = l; q.led = to.into(); q.kept = 0; q.game = Some(format!("PaRef|{to}||GenericSessionTemplate")); } raise(false); raise(true);
    } }); });
}
/// The second interface of the same class; lib.rs tells them apart by the number the game asks with.
pub const JOIN: &str = "Windows.Xbox.Multiplayer.Party, joining"; pub const JOINS: u128 = 0x0e06ddcd_5c1dce9c_41939165_4b907f32;
/// A list of texts the game made (IVectorView: 6 GetAt, 7 get_Size).
unsafe fn names(v: usize) -> Vec<String> {
    if v == 0 { return vec![] } let size: unsafe extern "system" fn(P, *mut u32) -> i32 = std::mem::transmute(vt(v as P, 7)); let at: unsafe extern "system" fn(P, u32, *mut P) -> i32 = std::mem::transmute(vt(v as P, 6)); let mut n = 0; if size(v as P, &mut n) < 0 { return vec![] }
    (0..n.min(16)).filter_map(|i| { let mut s: P = std::ptr::null_mut(); if at(v as P, i, &mut s) < 0 || s.is_null() { return None } Some(text(s)) }).collect()
}
/// An Xbox user number -> the number on the star, by our server. 0: nobody there.
fn number(x: &str) -> u32 { let Ok(x) = x.parse::<u64>() else { return 0 }; xhr::exchange("GET", &format!("http://local/local/number?{x:x}"), &[], b"").ok().and_then(|r| String::from_utf8_lossy(&r.3).trim().parse().ok()).unwrap_or(0) }
pub unsafe fn call(t: &str, n: usize, p: &[usize; 11]) -> Option<i32> {
    let obj = |o: usize, k: &str| { *(o as *mut P) = if k.is_empty() { std::ptr::null_mut() } else { probe(k) }; Some(0) }; let me = &t as *const _ as usize; let on_stack = |x: usize| x > me && x - me < 1 << 20;
    let finish = |o: usize, v: aop::Val| { *(o as *mut P) = aop::done(v, 0); Some(0) }; let game = || P_.lock().unwrap().game.clone().unwrap_or_default();
    match (t, n) {
        // new MultiplayerSessionReference(a, b, c): read back in the same order. Named PaRef|a|b|c.
        ("Windows.Xbox.Multiplayer.MultiplayerSessionReference", 6) => obj(p[3], &format!("PaRef|{}|{}|{}", text(p[0] as P), text(p[1] as P), text(p[2] as P))),
        ("Windows.Xbox.Multiplayer.Party", 16 | 18 | 20 | 22 | 24) => { let h = p[0]; if h != 0 { let add: unsafe extern "system" fn(usize) -> u32 = std::mem::transmute(vt(h as P, 1)); add(h); let mut q = P_.lock().unwrap(); if n == 24 { q.on_ready.push(h) } if n == 16 { q.on_game.push(h) } if n == 20 { q.on_change.push(h) } } *(p[1] as *mut u64) = n as u64; Some(0) }
        ("Windows.Xbox.Multiplayer.Party", 9) => { let e = P_.lock().unwrap().exists; *(p[0] as *mut P) = if e { aop::done(aop::Val::Obj("PaView".into()), 0) } else { aop::done(aop::Val::Ptr(0), 0) }; Some(0) }     // GetPartyViewAsync
        ("Windows.Xbox.Multiplayer.Party", 10) => { P_.lock().unwrap().exists = true; l!("PARTY started"); raise(false); finish(p[2], aop::Val::None) }                                               // AddLocalUsersAsync(user, users)
        ("Windows.Xbox.Multiplayer.Party", 11) => { l!("PARTY inactive players called into the game (nobody but us)"); finish(p[2], aop::Val::None) }   // PullInactivePlayersAsync(user, session): seen at a launch, from exe+0x1004d40
        ("Windows.Xbox.Multiplayer.Party", 6) if on_stack(p[1]) => { { let mut q = P_.lock().unwrap(); q.exists = false; q.game = None; q.others.clear(); q.led.clear(); } l!("PARTY left"); if fireteam() && gamelog::LEAVING.lock().unwrap().is_some_and(|t| t.elapsed().as_secs() < 5) { let w = LEAD.lock().unwrap().clone(); if !w.is_empty() && w != "-" { *LEFT.lock().unwrap() = Some((w, 0)); } } raise(false); finish(p[1], aop::Val::None) }   // RemoveLocalUsersAsync(users), first call of a second interface: exe+0x100a610
        ("Windows.Xbox.Multiplayer.Party", 6 | 7) if !on_stack(p[1]) => { let r = (*(p[1] as *const Probe)).name.clone(); l!("PARTY session registered (slot {n}): {r}"); { let mut q = P_.lock().unwrap(); let x = name_of(&r);
            // the first one who registers keeps it (Project Tiger, d1-party/src/xbl.rs): a guest's own session from before does not replace the leader's. A new one does: the game has moved the fireteam to it because its host has gone
            if !q.led.is_empty() && x == q.mine && x != q.led && q.kept < 3 { q.kept += 1; l!("PARTY keeps the leader's session"); } else { if q.led.is_empty() { q.mine = x; } q.game = Some(r); } } follow(); raise(true); raise(false); finish(p[2], aop::Val::None) }
        // The other interface, for "Join" on a row of the roster: who is in which party (exe+0x1010560 reads the first one's id out of slot 7), and into it. The star does the joining (tools/fireteams.py); follow() then brings the session.
        (JOIN, 8) => { let l = names(p[1]); let n: Vec<u32> = l.iter().map(|x| number(x)).filter(|n| *n > 0).collect(); l!("PARTY which party are {} in: {n:?}", l.len()); finish(p[2], aop::Val::Obj(match n.first() { Some(n) if fireteam() => format!("PaRows|{n}"), _ => "PaRows(empty)".into() })) }
        (JOIN, 10) => { let id = text(p[1] as P); let n: u32 = id.strip_prefix("d1star-").and_then(|x| x.parse().ok()).unwrap_or(0); l!("PARTY join {n}"); if n > 0 { if pages::friends::on() { pages::friends::order(&format!("join {n}")); }; } *(p[2] as *mut P) = aop::done(aop::Val::None, if n > 0 { 0 } else { 0x80004005u32 as i32 }); Some(0) }
        ("Windows.Xbox.Multiplayer.Party", 8) if fireteam() => { let l = names(p[1]); let n: Vec<u32> = l.iter().map(|x| number(x)).filter(|n| *n > 0).collect(); l!("PARTY invite {} -> {n:?}", l.len()); for n in &n { if pages::friends::on() { pages::friends::order(&format!("invite {n}")); } } if !n.is_empty() && pages::friends::on() && pages::friends::ask::on() { pages::friends::ask::sent(); } finish(p[2], aop::Val::None) }      // InviteToPartyAsync(user, users)
        (r, 6 | 7) if r.starts_with("PaRows|") => if n == 7 { *(p[0] as *mut u32) = 1; Some(0) } else { obj(p[1], &r.replace("PaRows", "PaRow")) },
        (r, 6..=8) if r.starts_with("PaRow|") => { *(p[0] as *mut P) = hstring(&if n == 7 { format!("d1star-{}", &r[6..]) } else { String::new() }); Some(0) }
        ("PaView", 7) | ("PaReady", 7) => obj(p[0], "PaMembers"), ("PaView", 6) => obj(p[0], "PaNobody(empty)"), ("PaView", 9) => obj(p[0], ""), ("PaView", 10) | ("PaReady", 6) => obj(p[0], &game()), ("PaView", 11) => { *(p[0] as *mut u8) = 0; Some(0) }
        ("PaChanged", 10) => obj(p[0], if P_.lock().unwrap().exists { "PaView" } else { "" }),
        ("PaMembers", 6) => if p[0] as u32 == 0 { obj(p[1], "PaMember") } else if let Some(x) = P_.lock().unwrap().others.get(p[0] as u32 as usize - 1) { obj(p[1], &format!("PaOther|{x}")) } else { Some(0x8000000Bu32 as i32) }, ("PaMembers", 7) => { *(p[0] as *mut u32) = 1 + P_.lock().unwrap().others.len() as u32; Some(0) }
        (r, 6) if r.starts_with("PaOther|") => { *(p[0] as *mut P) = hstring(&r[8..]); Some(0) } (r, 7) if r.starts_with("PaOther|") => { *(p[0] as *mut u8) = 0; Some(0) }
        ("PaMember", 6) => { *(p[0] as *mut P) = hstring(&user::xuid().to_string()); Some(0) }
        ("PaMember", 7) => { *(p[0] as *mut u8) = 1; Some(0) }                                                    // on this console
        (r, 6..=8) if r.starts_with("PaRef|") => { *(p[0] as *mut P) = hstring(r.split('|').nth(n - 5).unwrap_or("")); Some(0) }
        _ => None,
    }
}
/// THE END OF A MATCH WHILE SOMEBODY IS STILL LOADING ("apple", error.recycling_activity). Everybody in a fireteam tells the others why they cannot start now (exe+703300; the biggest number of all counts, exe+703fa0); 1 = "not all of my data has arrived yet" (exe+6b2700), which the leader's game reads as start status 19.
/// Back in orbit it looks at the status once in every step (exe+5f6a70): 2 it waits for, within a time limit of its own, 8 and 10 to 17 are the end, and so is everything it does not know there, 19 too: one member who loads for a moment threw out the whole fireteam. Here 19 is waited for like 2, and since 0.1.15 21, somebody who is joining; every other number goes where it went.
const STEP: usize = 0x5f6b49; const WAS: [u8; 30] = [0x83, 0xff, 0x02, 0x0f, 0x84, 0x62, 0x01, 0x00, 0x00, 0x83, 0xff, 0x08, 0x0f, 0x84, 0xdf, 0x00, 0x00, 0x00, 0x8d, 0x47, 0xf6, 0x83, 0xf8, 0x07, 0x0f, 0x86, 0xd3, 0x00, 0x00, 0x00]; const PATIENT: [u8; 30] = [0xb8, 0x04, 0x00, 0x28, 0x00, 0x0f, 0xa3, 0xf8, 0x0f, 0x82, 0x5d, 0x01, 0x00, 0x00, 0xb8, 0x00, 0xfd, 0x03, 0x00, 0x0f, 0xa3, 0xf8, 0x0f, 0x82, 0xd5, 0x00, 0x00, 0x00, 0x66, 0x90];
pub unsafe fn install() {
    extern "system" { fn FlushInstructionCache(p: P, a: P, n: usize) -> i32; fn GetCurrentProcess() -> P; }
    if !fireteam() { return } let a = (GetModuleHandleW(std::ptr::null()) as usize + STEP) as *mut [u8; 30]; if *a != WAS { return l!("PARTY unexpected game code, a member who still loads ends the fireteam's match") }
    let mut o = 0; VirtualProtect(a as P, 30, 0x40, &mut o); *a = PATIENT; VirtualProtect(a as P, 30, o, &mut o); FlushInstructionCache(GetCurrentProcess(), a as P, 30); l!("PARTY waits for a member who still loads");
}
#[cfg(test)] mod tests { use super::*;
    #[test] fn who_is_booted() { let mut l = vec![0u8; 0xe8]; assert_eq!(whose(&l, &[5, 6]), None); l[0x24..0x2c].copy_from_slice(&6u64.to_le_bytes()); assert_eq!(whose(&l, &[5, 6]), Some(6)); l[0x60..0x68].copy_from_slice(&6u64.to_le_bytes()); assert_eq!(whose(&l, &[5, 6]), Some(6)); l[0x80..0x88].copy_from_slice(&5u64.to_le_bytes()); assert_eq!(whose(&l, &[5, 6]), None, "two of them: nobody rather than the wrong one"); assert_eq!((0..30).filter(|n| claims(*n)).collect::<Vec<_>>(), [3, 11, 19, 27]); }
    #[test] fn the_launch_waits() {
        let mut s = vec![]; assert!(!waits(&mut s, &[], true, 5)); assert!(waits(&mut s, &[26], true, 1000)); assert!(waits(&mut s, &[26], true, 1000 + PATIENCE - 1)); assert!(!waits(&mut s, &[26], true, 1000 + PATIENCE), "it goes on without them");
        assert!(waits(&mut s, &[26, 11], true, 14_000), "somebody else has said yes meanwhile"); assert!(!waits(&mut s, &[26], true, 14_100), "and is in, or has gone again"); assert!(!waits(&mut s, &[26], false, 15_000)); assert!(waits(&mut s, &[26], true, 90_000), "back in orbit: they get their chance again"); assert!(!waits(&mut s, &[], true, 90_300));
    }
    #[test] fn the_answer_of_the_game_stays() {
        unsafe extern "system" fn real(_: u16, _: u16, o: *mut u32, _: *mut u32) { *o.add(1) = NEXT_.load(Relaxed); } static NEXT_: AtomicU32 = AtomicU32::new(0); unsafe extern "system" fn lead(_: i32) -> u8 { 1 }
        MAY.store(real as *const () as usize, Relaxed); HEADS.store(lead as *const () as usize, Relaxed); BIT.store(4, Relaxed); let ask = |s: u32| unsafe { NEXT_.store(s, Relaxed); let mut o = [0u32; 3]; may(350, 0, o.as_mut_ptr(), std::ptr::null_mut()); (o[1], o[2]) };
        WAITS.store(false, Relaxed); assert_eq!((ask(0), ask(8), unsafe { heads(0) }), ((0, 0), (8, 0), 1)); WAITS.store(true, Relaxed); assert_eq!((ask(0), ask(8), unsafe { heads(0) }), ((0x15, 4), (8, 0), 0)); WAITS.store(false, Relaxed);
    }
    /// The bytes themselves, run for every status: 1 waits, 2 the end with a reason, 3 the end as unknown.
    unsafe fn way(code: &[u8; 30], status: i32) -> i32 {
        let m = VirtualAlloc(std::ptr::null_mut(), 0x1000, 0x3000, 0x40) as *mut u8; let put = |at: usize, c: &[u8]| std::ptr::copy_nonoverlapping(c.as_ptr(), m.add(at), c.len());
        put(0, &[0x57, 0x89, 0xcf]); put(3, code); for (at, n) in [(3 + 0x16b, 1u8), (3 + 0xf1, 2), (3 + 30, 3)] { put(at, &[0xb8, n, 0, 0, 0, 0x5f, 0xc3]); }
        let f: extern "system" fn(i32) -> i32 = std::mem::transmute(m); f(status)
    }
    #[test] fn the_star_hears_of_it() { assert_eq!((parting("7", "7", 0), parting("7", "7", 1), parting("7", "7", 5)), ((true, false), (false, false), (true, false))); assert_eq!((parting("7", "-", 1), parting("7", "8", 0), parting("7", "7", 31)), ((false, true), (false, true), (false, true))); }
    #[test] fn only_nineteen_and_joining_are_new() { for s in 0..32 { let (a, b) = unsafe { (way(&WAS, s), way(&PATIENT, s)) }; assert_eq!(b, if s == 19 || s == 21 { 1 } else { a }, "{s}"); } unsafe { assert_eq!((way(&WAS, 19), way(&WAS, 2), way(&WAS, 8), way(&WAS, 17), way(&WAS, 9)), (3, 1, 2, 2, 3)); } }
}
