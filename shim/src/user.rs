// SPDX-License-Identifier: GPL-2.0-or-later
//! The one local player. Slots come from the game's own calls (exe+0x32b060, 0x32c9f0, 0x32cd40, 0x32d260 to 0x32d980).
use super::*;
pub unsafe fn hstring(s: &str) -> P {
    let f = GetProcAddress(GetModuleHandleW(w("combase.dll").as_ptr()), c"WindowsCreateString".as_ptr()); if f.is_null() { return std::ptr::null_mut() }
    let f: unsafe extern "system" fn(*const u16, u32, *mut P) -> i32 = std::mem::transmute(f); let v: Vec<u16> = s.encode_utf16().collect(); let mut o = std::ptr::null_mut(); f(v.as_ptr(), v.len() as u32, &mut o); o
}
pub unsafe fn text(h: P) -> String {
    if h.is_null() { return String::new() } let f = GetProcAddress(GetModuleHandleW(w("combase.dll").as_ptr()), c"WindowsGetStringRawBuffer".as_ptr());
    let f: unsafe extern "system" fn(P, *mut u32) -> *const u16 = std::mem::transmute(f); ws(f(h, std::ptr::null_mut()))
}
/// Changed on the page "name & clan" (pages.rs) while the game runs.
pub static NEW: std::sync::Mutex<Option<String>> = std::sync::Mutex::new(None);
/// What the star we are on calls us (called.rs); at home and on a star that lets us have our own: None.
static STAR: std::sync::Mutex<Option<String>> = std::sync::Mutex::new(None);
pub fn told() -> Option<String> { STAR.lock().unwrap().clone() }
pub fn called(n: Option<String>) { let was = name(); { let mut s = STAR.lock().unwrap(); if *s == n { return } *s = n; } let new = name(); l!("CALLED here: {}", if told().is_some() { &new } else { "by our own name" }); rename::now(&coded(&was), &coded(&new)); }
#[cfg(test)] pub fn tell(n: &str) { *STAR.lock().unwrap() = Some(n.into()); }
pub fn name() -> String { told().unwrap_or_else(own) }
pub fn own() -> String { if let Some(n) = NEW.lock().unwrap().clone() { return n } env("D1_PLAYER").filter(|s| !s.is_empty() && s.chars().count() <= 15).unwrap_or_else(|| "Guardian".into()) }
/// A gamertag is one byte a letter inside the game (15 of them, and between the consoles). What it took were plain letters; everything else became "?" (exe+207820, exe+207c10, and back exe+2077c0).
/// Now a byte stands for the letter of that number (Latin letters with accents), and the 32 numbers that mean nothing there for signs people like in names. The same table on every PC.
const SIGNS: [char; 32] = ['€', '★', '☆', 'ƒ', '♥', '…', '†', '‡', '◊', '∞', 'Š', '‹', 'Œ', '♦', 'Ž', 'Ω', '♠', '‘', '’', '“', '”', '•', '–', '—', '☠', '™', 'š', '›', 'œ', 'ł', 'ž', 'Ÿ'];
pub fn sign(c: u32) -> Option<u32> { SIGNS.get((c & 0xffff).checked_sub(0x80)? as usize).map(|x| *x as u32) }
pub fn code(c: char) -> Option<char> { if (' '..='~').contains(&c) || ('\u{a1}'..='\u{ff}').contains(&c) && c != '\u{ad}' { return Some(c) } SIGNS.iter().position(|x| *x == c).and_then(|i| char::from_u32(0x80 + i as u32)) }
/// The other way round.
pub fn plain(s: &str) -> String { s.chars().map(|c| sign(c as u32).and_then(char::from_u32).unwrap_or(c)).collect() }
pub fn coded(s: &str) -> String { s.chars().map(|c| code(c).unwrap_or('?')).collect() }
pub unsafe fn letters() {
    let b = GetModuleHandleW(std::ptr::null()) as usize; let want: [(usize, &[u8], &[u8]); 4] = [(0x2077e3, &[0x3c, 0x7f, 0x77, 0x08], &[0x90; 4]), (0x2077e7, &[0x0f, 0xbe, 0xc0], &[0x0f, 0xb6, 0xc0]), (0x207850, &[0x0f, 0x46, 0xc8], &[0x8b, 0xc8, 0x90]), (0x207c9a, &[0x0f, 0x46, 0xc8], &[0x8b, 0xc8, 0x90])];
    for (at, old, _) in want { if std::slice::from_raw_parts((b + at) as *const u8, old.len()) != old { return l!("NAME: unexpected code at {at:#x}, names keep to plain letters") } }
    for (at, old, new) in want { let mut o = 0; VirtualProtect((b + at) as P, old.len(), 0x40, &mut o); std::ptr::copy_nonoverlapping(new.as_ptr(), (b + at) as *mut u8, new.len()); VirtualProtect((b + at) as P, old.len(), o, &mut o); mouse::fresh(b + at, old.len()); }
}
/// Shaped like an Xbox user ID, made from the sandbox's random console ID. It belongs to nobody we know of and never leaves this PC.
pub fn xuid() -> u64 { static X: std::sync::OnceLock<u64> = std::sync::OnceLock::new(); *X.get_or_init(|| { let c = buffer::console_id(); 0x0009_0000_0000_0000 | u32::from_le_bytes([c[0], c[1], c[2], c[3]]) as u64 }) }
pub const ID: u32 = 1;
/// Calls on the console's user classes; None means "not one of ours".
pub unsafe fn call(t: &str, n: usize, p: [usize; 6]) -> Option<i32> { let (a, b) = (p[0], p[1]);
    let obj = |o: usize, k: &str| { *(o as *mut P) = probe(k); Some(0) }; let flag = |o: usize, v: bool| { *(o as *mut u8) = v as u8; Some(0) }; let str = |o: usize, v: &str| { *(o as *mut P) = hstring(v); Some(0) };
    match (t, n) {
        ("Windows.Xbox.System.User", 9) => obj(a, "UserList"),                                   // get_Users
        ("UserList", 6) => if a == 0 { obj(b, "User") } else { Some(0x8000000Bu32 as i32) }, ("UserList", 7) => { *(a as *mut u32) = 1; Some(0) }
        ("Windows.Xbox.System.User", 14) => if a as u32 == ID { obj(b, "User") } else { *(b as *mut usize) = 0; Some(0) }, // GetUserById
        ("Windows.Xbox.Input.Controller", 15) => { *(b as *mut P) = if a == 1 { input::controller_object() } else { std::ptr::null_mut() }; Some(0) } // GetControllerById
        ("User", 6) => { *(a as *mut u32) = ID; Some(0) }                                        // Id
        ("User", 7) => obj(a, "AudioDevices(empty)"),                                            // no headset or microphone
        ("User", 9) => obj(a, "UserDisplayInfo"), ("UserDisplayInfo", 6) => str(a, &coded(&name())),     // GameDisplayName
        ("User", 10) => flag(a, false),                                                          // IsGuest
        ("User", 11) => flag(a, true),                                                           // IsSignedIn
        ("User", 15) => str(a, &xuid().to_string()),                                             // XboxUserId
        // CheckPrivilegeAsync(user, privilege, resolve, reason, out): 0 means no issue. This player may do everything on this PC.
        ("Windows.Xbox.ApplicationModel.Store.Product", 11) => { *(p[4] as *mut P) = aop::done(aop::Val::U32(0), 0); Some(0) }
        ("Microsoft.Xbox.Services.XboxLiveContext", 6) => obj(b, "XboxLiveContext"),             // new XboxLiveContext(user)
        ("DlcManager", 6) => { *(b as *mut P) = aop::done(aop::Val::Obj("DlcPackages(empty)".into()), 0); Some(0) } // FindPackagesAsync(type, out)
        // Desktop Windows has no store licence for an unpackaged program. The dump is the full game: active, not a trial.
        ("Windows.ApplicationModel.Store.CurrentApp", 6) => obj(a, "LicenseInformation"), ("LicenseInformation", 7) => flag(a, true), ("LicenseInformation", 8) => flag(a, false),
        // GetTokenAndSignatureAsync(method, url, headers, out). The token is a made-up local one; no Xbox account is involved.
        ("User", 16) => { l!("USER token wanted for {} {}", text(a as P), text(b as P)); *(p[3] as *mut P) = aop::done(aop::Val::Obj("TokenResult".into()), 0); Some(0) }
        // The same with a body to sign: (method, url, headers, size, bytes, out).
        ("User", 17) => { *(p[5] as *mut P) = aop::done(aop::Val::Obj("TokenResult".into()), 0); Some(0) }
        ("TokenResult", 6 | 7) => str(a, &format!("XBL3.0 x=0;d1-xb1-local-slot{n}")),
        ("XboxLiveContext", 7) => obj(a, "XboxLiveSettings"),
        // Privacy service: the lists of muted and avoided players are empty.
        ("XboxLiveContext", 18) => obj(a, "PrivacyService"), ("PrivacyService", 6 | 7) => { *(a as *mut P) = aop::done(aop::Val::Obj("PrivacyList(empty)".into()), 0); Some(0) }
        // Friends and who is online: nobody. Each request completes at once with an empty result.
        ("XboxLiveContext", 16) => obj(a, "PresenceService"), ("XboxLiveContext", 19) => obj(a, "SocialService"),
        ("PresenceService", 9..=12) | ("SocialService", 6..=9) => { *(b as *mut P) = aop::done(aop::Val::Obj(format!("{t} result(empty)")), 0); Some(0) }
        ("PresenceService", 7) => { *(p[2] as *mut P) = aop::done(aop::Val::None, 0); Some(0) } // SetPresenceAsync(active, data, out)
        // Statistics: (users, service id, names, out). None are recorded.
        ("XboxLiveContext", 24) => obj(a, "StatisticsService"), ("StatisticsService", 9) => { *(p[3] as *mut P) = aop::done(aop::Val::Obj("StatPlayers".into()), 0); Some(0) }
        ("StatPlayers" | "StatServices", 7) => { *(a as *mut u32) = 1; Some(0) } ("StatPlayers" | "StatServices", 6) => if a == 0 { obj(b, if t == "StatPlayers" { "StatPlayer" } else { "StatService" }) } else { Some(0x8000000Bu32 as i32) },
        // GetSingleUserStatisticsAsync(user, service id, name, out). Only "OverallReputationIsBad" is asked (exe+0x60bec4), before matchmaking; it reads player.7 services.6(i).7 statistics.6(i).8 value.
        ("StatisticsService", 8) => { l!("STATISTIC reputation asked: good"); *(p[3] as *mut P) = aop::done(aop::Val::Obj("RepPlayer".into()), 0); Some(0) }
        ("RepServices" | "RepStatistics", 7) => { *(a as *mut u32) = 1; Some(0) } ("RepServices" | "RepStatistics", 6) => if a == 0 { obj(b, if t == "RepServices" { "RepService" } else { "RepStatistic" }) } else { Some(0x8000000Bu32 as i32) },
        ("RepPlayer", 6) => str(a, &xuid().to_string()), ("RepPlayer", 7) => obj(a, "RepServices"), ("RepService", 7) => obj(a, "RepStatistics"), ("RepStatistic", 8) => str(a, "0"),
        ("StatPlayer", 6) => str(a, &xuid().to_string()), ("StatPlayer", 7) => obj(a, "StatServices"), ("StatService", 7) => obj(a, "Statistics(empty)"),
        _ => None,
    }
}
