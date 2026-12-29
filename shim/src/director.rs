// SPDX-License-Identifier: GPL-2.0-or-later
//! The Crucible page of the director: Clash where Supremacy stands, Trials of Osiris where Zone Control stands (asked for by the user, 25 Dec 2026). The game takes every activity's record by its number from one function of its
//! book (exe+0x2e2e40 gives the book, entry 101 of its table the record); that function hands out the other record for these two. D1_DIRECTOR=0 leaves the page as it is, D1_DIRECTOR=345:343,358:350 is what is done without it.
use super::*;
static REAL: AtomicUsize = AtomicUsize::new(0); static DONE: AtomicU32 = AtomicU32::new(0); static PAIRS: std::sync::OnceLock<Vec<(u16, u16)>> = std::sync::OnceLock::new();
fn pairs() -> &'static Vec<(u16, u16)> { PAIRS.get_or_init(|| env("D1_DIRECTOR").unwrap_or_default().split(',').filter_map(|x| { let (a, b) = x.split_once(':')?; Some((a.parse().ok()?, b.parse().ok()?)) }).collect()) }
/// D1_DIRLOG=1 (tests): who asks for one of these records, each place once.
unsafe fn asked(i: u16) {
    static ON: std::sync::OnceLock<bool> = std::sync::OnceLock::new(); static SEEN: std::sync::Mutex<std::collections::BTreeSet<(u16, u32)>> = std::sync::Mutex::new(std::collections::BTreeSet::new());
    if !*ON.get_or_init(|| env("D1_DIRLOG").is_some()) { return } let mut s = [0usize; 12]; let n = RtlCaptureStackBackTrace(1, 12, s.as_mut_ptr(), std::ptr::null_mut()) as usize; let b = GetModuleHandleW(std::ptr::null()) as usize;
    let w: Vec<String> = s[..n].iter().filter(|x| **x > b && **x < b + 0x1200000).map(|x| format!("{:x}", x - b)).collect(); if !matches!(i, 345 | 349 | 358) && !w.iter().any(|x| x == "734218") { return } let mut h = 0u32; for x in w.join(" ").bytes() { h = h.wrapping_mul(31) ^ x as u32; } if SEEN.lock().unwrap().insert((i, h)) { l!("DIRECTOR {i} asked for by {}", w.join(" ")); }
}
unsafe extern "system" fn record(book: usize, i: u16) -> usize { asked(i); let real: unsafe extern "system" fn(usize, u16) -> usize = std::mem::transmute(REAL.load(Relaxed)); let i = pairs().iter().find(|p| p.0 == i).map_or(i, |p| p.1); real(book, i) }
/// The Crucible page's own variants, by their names: Clash (hidden behind Control) goes where Supremacy is, Trials of Osiris (hidden behind Elimination) where Zone Control is. Name and activities come from the new one, the conditions
/// stay those of the place, so it is open as before. The place of Zone Control has five entries (366, Zone Control, Mayhem Clash, Doubles, Mayhem Rumble) and the game's calendar opens one of them: with the real clock on that was Doubles
/// (the user, 27 Dec 2026), so all five are Trials. The lists are found by their distance, which is made anew. The page lists the hidden ones first.
unsafe fn swap(e: usize) {
    static FROM: [AtomicUsize; 2] = [const { AtomicUsize::new(0) }; 2]; const NEW: [u32; 2] = [0x77a7caea, 0x2dbebe5e]; const OLD: [&[u32]; 2] = [&[0xdda3d1f9], &[0x3d69637f, 0x13c1089c, 0x2a3a7206, 0x3d4a7a8b, 0xe511eff4]]; let id = *(e as *const u32);
    if id == NEW[1] { admit(); }
    if let Some(k) = NEW.iter().position(|x| *x == id) { if FROM[k].load(Relaxed) == 0 || *(FROM[k].load(Relaxed) as *const u32) != id { FROM[k].store(e, Relaxed); } }
    if let Some(k) = OLD.iter().position(|x| x.contains(&id)) { let f = FROM[k].load(Relaxed); if f == 0 || !on(k) { return } if !scan::readable(f, 40) || *(f as *const u32) != NEW[k] { FROM[k].store(0, Relaxed); return }
        *((e + 0x10) as *mut i64) = *((f + 0x10) as *const i64) + f as i64 - e as i64; *((e + 8) as *mut i64) = *((f + 8) as *const i64); *(e as *mut u64) = *(f as *const u64); l!("DIRECTOR: {} in its place", ["Clash", "Trials of Osiris"][k]); }
}
/// For a search without the page (search.rs), where swap() never came by: Trials' conditions made ready. False: too early, the book has not been asked yet.
pub unsafe fn ready() -> bool { if REAL.load(Relaxed) == 0 { return false } admit(); true }
/// Trials asks for a passage and a full fireteam of three. Both stand in a block of 48 bytes its record points to (+0x20: name, name, fewest and most in a fireteam, players, .., the item asked for): from the third word on it gets
/// what Elimination has, 1 to 3 and nothing asked. The record's +0x90 is the light it wants (370). The passage itself is asked for by a rule: flag 2815, sent by the server (bap.py FLAGS).
unsafe fn admit() {
    if !on(1) { return } let real: unsafe extern "system" fn(usize, u16) -> usize = std::mem::transmute(REAL.load(Relaxed)); let c = (std::mem::transmute::<usize, unsafe extern "system" fn() -> usize>(GetModuleHandleW(std::ptr::null()) as usize + 0x2e2e40))();
    let at = |i: u16, hash: u32| { let r = real(c, i); if r == 0 || *(r as *const u32) != hash { return None } let p = r + 0x20 + *((r + 0x20) as *const i64) as usize; let w = std::slice::from_raw_parts(p as *const u32, 12); if w[3] == 3 && w[4] == 6 { Some((r, p)) } else { None } };
    let (Some((re, e)), Some((rt, t))) = (at(349, 0x5459ec33), at(350, 0xc0c6e343)) else { return l!("DIRECTOR: Trials' conditions not where expected") }; if *((t + 8) as *const u32) == 1 { return }
    for k in 2..12 { *((t + k * 4) as *mut u32) = *((e + k * 4) as *const u32); } for k in [0x8c, 0x90] { *((rt + k) as *mut u32) = *((re + k) as *const u32); } l!("DIRECTOR: Trials: one to three in a fireteam, any light"); teams();
}
/// The match itself wants three in each team as well, or nobody ever starts: in the rules of the match, which lie some 140 KB before the records in the same data, the kind of match is followed by 3 2 2 FEWEST 3 0 FEWEST 3 1, with 3 for Trials
/// and 1 for Elimination.
unsafe fn teams() {
    let real: unsafe extern "system" fn(usize, u16) -> usize = std::mem::transmute(REAL.load(Relaxed)); let c = (std::mem::transmute::<usize, unsafe extern "system" fn() -> usize>(GetModuleHandleW(std::ptr::null()) as usize + 0x2e2e40))();
    let a = real(c, 350) & !0xfff; let (mut p, mut done) = (a - 0x40000, false);
    while p < a { if scan::readable(p, 0x1000) { let w = std::slice::from_raw_parts_mut(p as *mut u32, 0x400); for i in 0..0x400 - 9 { if w[i] == 0xd7966266 && w[i + 1..i + 9] == [3, 2, 2, 3, 3, 0, 3, 3] { w[i + 4] = 1; w[i + 7] = 1; done = true; l!("DIRECTOR: Trials starts with one in each team ({:x} before its record)", real(c, 350) - (p + i * 4)); } } } p += 0x1000 - 0x40; }
    if !done { l!("DIRECTOR: Trials' match rules not found, or done before"); }
}
/// D1_DIRECTOR=clash, trials, or 0 for neither; both without it.
fn on(k: usize) -> bool { env("D1_DIRECTOR").is_none_or(|x| x.contains(["clash", "trials"][k])) }
/// A button of the director has several variants {name, list of activities, list of states with their conditions}; exe+0xffa120 says which state a variant is in, and the best one is shown. D1_DIRLOG=1 writes them all down once.
unsafe extern "system" fn state(ctx: usize, e: usize, cell: usize) -> i32 {
    let real: unsafe extern "system" fn(usize, usize) -> i32 = std::mem::transmute(GetModuleHandleW(std::ptr::null()) as usize + 0xffa120); swap(e); let r = real(ctx, e); if env("D1_DIRLOG").is_none() { return r }
    static SEEN: std::sync::Mutex<std::collections::BTreeSet<usize>> = std::sync::Mutex::new(std::collections::BTreeSet::new()); if !SEEN.lock().unwrap().insert(e) { return r }
    let to = |f: usize| f + *(f as *const i64) as usize + 0x10; let l = to(e + 0x10); let acts: Vec<String> = (0..(*((e + 8) as *const i32)).clamp(0, 40) as usize).map(|j| (*((l + j * 24 + 4) as *const u16)).to_string()).collect();
    let s = to(e + 0x20); let n = (*((e + 0x18) as *const i64)).clamp(0, 12) as usize; let states: Vec<String> = (0..n).map(|j| { let x = s + j * 24; let k = *((x + 8) as *const i64); let steps = if (1..60).contains(&k) { let q = to(x + 16); (0..k as usize).map(|i| format!("{}:{}", *((q + i * 8) as *const u8), *((q + i * 8 + 4) as *const u16))).collect::<Vec<_>>().join(" ") } else { format!("<{k}>") }; format!("{}[{steps}]", *(x as *const i8)) }).collect();
    l!("VARIANT {e:x} (cell {cell:x}) {:016x} is {r}; activities {}; states {}", *(e as *const u64), acts.join(","), states.join(" ")); r
}
/// How a button looks stands in a second table, 80 bytes for every variant in the same order (exe+0x732920 finds the line of an iterator {+8 the page's list, +0x19 the number, +0x20 the page's looks}). This is that function, with a look first.
unsafe extern "system" fn look(it: usize) -> usize {
    let (list, n, t) = (*((it + 8) as *const usize), *((it + 0x19) as *const i8) as isize, *((it + 0x20) as *const usize)); let lines = t + 0x18 + *((t + 0x18) as *const i64) as usize + 0x10; dress(list, lines); (lines as isize + n * 80) as usize
}
unsafe fn dress(list: usize, lines: usize) {
    static LAST: AtomicUsize = AtomicUsize::new(0); let first = list + 0x10 + *((list + 0x10) as *const i64) as usize + 0x10; if *(first as *const u32) != 0x77a7caea || *((list + 8) as *const i32) < 17 || LAST.swap(lines, Relaxed) == lines { return }
    for (new, place) in [(0usize, 5usize), (9, 15), (9, 16), (9, 17), (9, 18), (9, 19)] { if on((new == 9) as usize) { *((lines + place * 80 + 0x10) as *mut u32) = *((lines + new * 80 + 0x10) as *const u32); } }      // +0x10 the picture's name, +0x18 its place on the page
    if env("D1_DIRLOG").is_some() { for i in 0..*((list + 8) as *const i32) as usize { l!("LOOK {i} at {:x}: {}", lines + i * 80, (0..20).map(|k| format!("{:08x}", *((lines + i * 80 + k * 4) as *const u32))).collect::<Vec<_>>().join(" ")); } }
}
unsafe fn replace(b: usize, at: usize, old: &[u8], to: usize) {
    let at = b + at; if std::slice::from_raw_parts(at as *const u8, old.len()) != old { return l!("DIRECTOR: unexpected code at {:x}", at - b) } let mut w = [0u8; 12]; w[..2].copy_from_slice(&[0x48, 0xb8]); w[2..10].copy_from_slice(&to.to_le_bytes()); w[10..].copy_from_slice(&[0xff, 0xe0]);
    let mut o = 0; VirtualProtect(at as P, 12, 0x40, &mut o); *(at as *mut [u8; 12]) = w; VirtualProtect(at as P, 12, o, &mut o); mouse::fresh(at, 12);
}
unsafe fn listen(b: usize) {
    before(b); private(b); farewell(b);
    replace(b, 0x732920, &[0x4c, 0x8b, 0x41, 0x20, 0x48, 0x0f, 0xbe, 0x51, 0x19], look as *const () as usize);
    let at = b + 0x7340e3; if *(at as *const u8) != 0xe8 { return l!("DIRECTOR: unexpected code at the variants") } let c = mouse::room(b); if c.is_null() { return }
    let mut w = vec![0x4du8, 0x89, 0xe0, 0x48, 0xb8];      // r12, where the answer will be written, is the third argument
    w.extend((state as *const () as usize).to_le_bytes()); w.extend([0xff, 0xe0]); std::ptr::copy_nonoverlapping(w.as_ptr(), c as *mut u8, w.len()); let d = ((c as i64 - (at as i64 + 5)) as i32).to_le_bytes();
    let mut o = 0; VirtualProtect(at as P, 5, 0x40, &mut o); *((at + 1) as *mut [u8; 4]) = d; VirtualProtect(at as P, 5, o, &mut o); mouse::fresh(at, 5);
}
/// The look round the map stayed black in some matches, up to ten seconds with nothing but the map's name (the user's "dark screen"). Two films meet when the world appears: the ship's flight ends with "stay black", the map's film begins
/// with "let there be light". Mostly in this order; when the map's film is a tenth of a second ahead, black wins until its end. So an order to go dark (exe+0x53a7d0, whoever gives it) is not heard while that same darkness has only just begun to lift.
static ONWARD: AtomicUsize = AtomicUsize::new(0);
unsafe extern "system" fn darken(m: usize, id: *const u32, colour: usize, secs: f32, late: f32) {
    let b = GetModuleHandleW(std::ptr::null()) as usize; let l = *((b + 0x19e9a48) as *const usize); let n = (*(l as *const i32)).clamp(0, 16) as usize;
    if (0..n).any(|i| { let e = l + 0x10 + i * 48; *(e as *const u32) == *id && *((e + 4) as *const u8) == 0 && *((e + 8) as *const f32) > 0.6 }) { let mut s = [0usize; 8]; let k = RtlCaptureStackBackTrace(1, 8, s.as_mut_ptr(), std::ptr::null_mut()) as usize;
        l!("FADES: a late order to go dark ({secs:.2} s) is not heard, the light has just come; from {}", s[..k].iter().map(|x| format!("{:x}", x.wrapping_sub(b))).collect::<Vec<_>>().join(" ")); return }
    let real: unsafe extern "system" fn(usize, *const u32, usize, f32, f32) = std::mem::transmute(ONWARD.load(Relaxed)); real(m, id, colour, secs, late)
}
/// Into orbit after a match the planet stood there for a quarter of a second, bright, then black again, then the real beginning (the user's "blue artifact", 26 Dec 2026). The match's darkness (2028e118) lifts in half a second under the
/// loading screen; the loading screen goes when it has lifted, and the next cover (stage 0x21, orbit not ready yet) takes a quarter of a second to close. The lifting (exe+0x53a680, its last argument: how much later) now begins `D1_ORBIT` seconds later (0.8), so the covers change in the dark.
static UPWARD: AtomicUsize = AtomicUsize::new(0);
unsafe extern "system" fn lighten(m: usize, id: *const u32, colour: usize, secs: f32, late: f32) {
    static MORE: std::sync::OnceLock<f32> = std::sync::OnceLock::new(); let more = *MORE.get_or_init(|| env("D1_ORBIT").and_then(|x| x.parse().ok()).unwrap_or(0.8));
    let s = *((GetModuleHandleW(std::ptr::null()) as usize + 0x19e0d30) as *const usize); let hold = *id == 0x2028e118 && s != 0 && *((s + 0x84) as *const u32) == 0x21; if hold { l!("FADES: into orbit, the light comes {more:.2} s later"); }
    let real: unsafe extern "system" fn(usize, *const u32, usize, f32, f32) = std::mem::transmute(UPWARD.load(Relaxed)); real(m, id, colour, secs, if hold { late + more } else { late })
}
/// Puts `darken` before the function: its first 15 bytes (whole instructions that do not care where they stand) move to a place of their own, from where it goes on.
unsafe fn before(b: usize) { ahead(b, 0x53a7d0, &ONWARD, darken as *const () as usize); ahead(b, 0x53a680, &UPWARD, lighten as *const () as usize); }
unsafe fn ahead(b: usize, f: usize, onward: &AtomicUsize, ours: usize) {
    let at = b + f; let old = *(at as *const [u8; 15]); if old != [0x48, 0x89, 0x5c, 0x24, 0x08, 0x48, 0x89, 0x74, 0x24, 0x10, 0x57, 0x48, 0x83, 0xec, 0x30] { return l!("FADES: unexpected game code {old:02x?}") } let c = mouse::room(b); if c.is_null() { return l!("FADES: no room near the game") }
    let mut w = old.to_vec(); w.push(0xe9); let d = (at as i64 + 15 - (c as i64 + 20)) as i32; w.extend(d.to_le_bytes()); std::ptr::copy_nonoverlapping(w.as_ptr(), c as *mut u8, w.len()); onward.store(c as usize, Relaxed); replace(b, f, &old, ours);
}
/// The private matches' modes (activities 400 to 422). Nobody ever searches for these; the server tells a searching bot of the person's private match (server/activity.py) and the bot's game would call it "wrong-game-mode".
const PRIVATE: [u32; 20] = [0x6488b18a, 0xd94c9686, 0xc6d0c7cd, 0x7addfb2f, 0x0960c2c5, 0x4ccaa0f5, 0x63478458, 0x19bc2182, 0x537d69a0, 0xfb5d13a3, 0x699d170e, 0x8d8334da, 0xcc58e77a, 0x5dbe3fc3, 0x6d714c3a, 0x34f0b50c, 0x4cf3758f, 0x473037de, 0x9a2c02c8, 0x5fa344cd];
static COMPARE: AtomicUsize = AtomicUsize::new(0);
/// Does a session found fit what is searched (exe+0xc47500: 0x12 yes, 7 wrong mode)? A private match is compared as if it had been searched for.
unsafe extern "system" fn fits(want: usize, found: usize) -> i32 {
    let real: unsafe extern "system" fn(usize, usize) -> i32 = std::mem::transmute(COMPARE.load(Relaxed)); let r = real(want, found); if r != 7 { return r } let mode = *((found + 8) as *const u32); let was = *((want + 4) as *const u32);
    if !PRIVATE.contains(&mode) && !PRIVATE.contains(&was) { return r }      // the bot looks at the match, and then the match at the bot
    *((want + 4) as *mut u32) = mode; let r = real(want, found); *((want + 4) as *mut u32) = was;
    static SAID: AtomicU32 = AtomicU32::new(0); if SAID.swap(mode ^ r as u32, Relaxed) != mode ^ r as u32 { l!("PRIVATE match {mode:x} instead of {was:x}: {}", if r == 0x12 { "fits".into() } else { format!("no, reason {r}") }); } r
}
unsafe fn private(b: usize) {
    let at = b + 0xc47500; let old = *(at as *const [u8; 16]); if old != [0x48, 0x89, 0x5c, 0x24, 0x08, 0x57, 0x48, 0x83, 0xec, 0x20, 0x48, 0x8b, 0xda, 0x48, 0x8b, 0xf9] { return l!("PRIVATE: unexpected game code {old:02x?}") } let c = mouse::room(b); if c.is_null() { return l!("PRIVATE: no room near the game") }
    let mut w = old.to_vec(); w.push(0xe9); let d = (at as i64 + 16 - (c as i64 + 21)) as i32; w.extend(d.to_le_bytes()); std::ptr::copy_nonoverlapping(w.as_ptr(), c as *mut u8, w.len()); COMPARE.store(c as usize, Relaxed); replace(b, 0xc47500, &old, fits as *const () as usize);
    // Somebody new in a private match is added to the console's voice chat (Microsoft.Xbox.GameChat, exe+0xcb7b80), which is not here: null, and the host's game was gone. The part that adds people is passed over.
    let at = b + 0xcb7d7d; if *(at as *const [u8; 2]) != [0x0f, 0x84] || *((at - 9) as *const [u8; 4]) != [0x41, 0x80, 0xbc, 0x24] { return l!("PRIVATE: unexpected code at the voice chat") } let mut o = 0; VirtualProtect(at as P, 2, 0x40, &mut o); *(at as *mut [u8; 2]) = [0x90, 0xe9]; VirtualProtect(at as P, 2, o, &mut o); mouse::fresh(at, 2);
}
/// D1_FADELOG=1 (tests): every change in the game's list of darkenings (exe+0x19e9a48: how many, then 48 bytes each from +0x10: name, at work?, how dark, ..).
unsafe fn fades() {
    static ON: std::sync::OnceLock<bool> = std::sync::OnceLock::new(); if !*ON.get_or_init(|| env("D1_FADELOG").is_some()) { return } static WAS: std::sync::Mutex<Vec<(u32, u8, i32)>> = std::sync::Mutex::new(vec![]);
    // and the interface's stage (exe+0x19e0d30, +0x80 and +0x84; 0x13 is the loading screen)
    static STAGE: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0); let s = *((GetModuleHandleW(std::ptr::null()) as usize + 0x19e0d30) as *const usize);
    if s != 0 && scan::readable(s, 0x90) { let v = *((s + 0x80) as *const u64); if STAGE.swap(v, Relaxed) != v { l!("STAGE {:x}, within it {:x}", v as u32, v >> 32) } }
    let l = *((GetModuleHandleW(std::ptr::null()) as usize + 0x19e9a48) as *const usize); if l == 0 || !scan::readable(l, 0x200) { return } let n = (*(l as *const i32)).clamp(0, 16) as usize;
    let now: Vec<(u32, u8, i32)> = (0..n).map(|i| { let e = l + 0x10 + i * 48; (*(e as *const u32), *((e + 4) as *const u8), (*((e + 8) as *const f32) * 4.0).round() as i32) }).collect(); let Ok(mut w) = WAS.try_lock() else { return };
    if *w != now { l!("FADES at {l:x}: {}", now.iter().map(|x| format!("{:x}:{}:{}/4", x.0, x.1, x.2)).collect::<Vec<_>>().join(" ")); *w = now; }
}
/// With every reading of the input, until the book is there.
/// The Lighthouse has only public areas (word +4 of each: 1, then the sizes 9 3 6 of its groups), and for those the game waits for a second, public host, which is not here. With these words at 0, as on every map of the
/// Crucible, it takes the areas from the one host it has. The map's record comes into memory as the ship sets out: looked for then, on a thread of its own, three times at most (26 Dec 2026). Which record: name e08aed96, then its two checksums.
unsafe fn lighthouse() {
    static AT: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0); let Some(f) = gamelog::entered("setup:prologue_intro_loading") else { return }; if AT.swap(f, Relaxed) == f { return }
    std::thread::spawn(|| for _ in 0..3 {
        let mut b = vec![0u8; 1 << 20]; let (mut p, mut n) = (0x10_e000_0000usize + mem::shift(), 0);
        while p < 0x11_0000_0000 + mem::shift() { if unsafe { scan::copy(p, &mut b) } { for (i, c) in b.chunks_exact(4).enumerate() { if c == [0x96, 0xed, 0x8a, 0xe0] { for o in [0xccusize, 0x11c] { unsafe {
            let q = (p + i * 4 + o) as *mut u32; if scan::readable(p + i * 4, 0x140) && *((p + i * 4 + 4) as *const [u32; 2]) == [0xbfcedaa5, 0x72730527] && matches!(*q, 0x0bd96ea1 | 0xd2775a2b) && *(q.add(1) as *const [u32; 5]) == [0, 1, 9, 3, 6] { *(q.add(2) as *mut [u32; 5]) = [0; 5]; n += 1; } } } } } } p += 1 << 20; }
        if n > 0 { return l!("DIRECTOR: the Lighthouse, {n} areas private") } std::thread::sleep(std::time::Duration::from_millis(1500));
    });
}
/// Settings, Log Out, "Switch Profile": the console's sign-out, which is not here and ended in a crash. It now reads "Quit to Desktop" and does that (gamelog.rs: the game leaves for the reason switching_profile), after the game's own question (the user, 26 Dec 2026).
/// The game reads its texts from the package files again with every menu, so they are changed where every block of a file comes out of the unpacker (exe+0x26998b and 0x269bf5: 128 KB, half a block, are ready and go on to whoever asked), three comparisons each. All that is changed lies in the first half.
/// A text's record: +8 how far on its letters lie (within the table), +20 how many bytes, +22 how many letters, +24 how much too low each is stored (31). The label is a letter longer than the old one and lies in the place of a text the table
/// has three times (its second record is sent to the first's letters); the question is shorter and stays where it was. Block and place of the tables 80aad77a, 80aad604 and 81657dc2: tools/ui/pkg.py.
unsafe extern "system" fn unpacked(b: *mut u8, n: usize) {
    if n < 0x20000 || b.is_null() { return } let same = |at: usize, s: &str| s.bytes().enumerate().all(|(i, c)| *b.add(at + i) == c - 31); let put = |at: usize, s: &str| for (i, c) in s.bytes().enumerate() { *b.add(at + i) = c - 31 };
    let aim = |rec: usize, to: usize| *(b.add(rec + 8) as *mut i64) = to as i64 - (rec + 8) as i64; let len = |rec: usize, n: usize| *(b.add(rec + 20) as *mut [u16; 2]) = [n as u16; 2]; let is = |rec: usize, n: u16| *(b.add(rec + 20) as *const [u16; 3]) == [n, n, 31];
    let said = |w: &str| { static N: AtomicU32 = AtomicU32::new(0); if N.fetch_add(1, Relaxed) < 4 { l!("DIRECTOR: quit to desktop, the {w}") } };
    let t = 0x14080; let far = |rec: usize| *(b.add(rec + 8) as *const usize); let (new, twin) = ("Quit to Desktop", "Fireteam is not currently joinable");
    if far(t + 0x63d0) == 0x69f3 && far(t + 0x8ed0) == 0x4c74 && same(t + 0xb088, twin) && same(t + 0xb988, twin) && is(t + 0x63d0, 14) && is(t + 0x8ed0, 14) && is(t + 0x2c10, 34) {
        aim(t + 0x2c10, t + 0xb088); put(t + 0xb988, new); for r in [t + 0x63d0, t + 0x8ed0] { aim(r, t + 0xb988); len(r, new.len()); } said("label"); }
    let (old, new) = ("Are you sure that you would like to quit your current session and return to the login screen?", "Are you sure that you would like to quit Destiny and return to the desktop?");
    for (at, far) in [(0x130deusize, 0xe686usize), (0xdb0 + 0x139a3, 0xeccb)] { if same(at, old) { let r = at - far - 8; if is(r, 93) { put(at, new); len(r, new.len()); said("question"); } } }
}
unsafe fn farewell(b: usize) {
    // two places of the same kind: mov rcx, [r14+10h]; call [r14+70h], and with rbx (what was left over from the reading before). The three arguments are taken anew after ours
    let ways: [(usize, &[u8], &[u8]); 2] = [(0x26998b, &[0x49, 0x8b, 0x4e, 0x10, 0x41, 0xff, 0x56, 0x70], &[0x4d, 0x8b, 0x46, 0x78, 0x49, 0x8b, 0x56, 0x20]), (0x269bf5, &[0x48, 0x8b, 0x4b, 0x10, 0xff, 0x53, 0x70], &[0x4c, 0x8b, 0x43, 0x78, 0x48, 0x8b, 0x53, 0x20])];
    for (f, was, args) in ways {
        let at = b + f; let old = std::slice::from_raw_parts(at as *const u8, was.len()); if old != was { l!("DIRECTOR: unexpected code at the unpacker {old:02x?}"); continue } let c = mouse::room(b); if c.is_null() { return l!("DIRECTOR: no room near the game") }
        let mut w: Vec<u8> = was[..4].to_vec(); w.extend([0x48, 0xb8]); w.extend((unpacked as *const () as usize).to_le_bytes()); w.extend([0xff, 0xd0]); w.extend(args); w.extend(was); w.push(0xe9);
        let d = (at as i64 + was.len() as i64 - (c as i64 + w.len() as i64 + 4)) as i32; w.extend(d.to_le_bytes()); std::ptr::copy_nonoverlapping(w.as_ptr(), c as *mut u8, w.len());
        let mut j = vec![0xe9u8]; j.extend(((c as i64 - (at as i64 + 5)) as i32).to_le_bytes()); j.resize(was.len(), 0x90); let mut o = 0; VirtualProtect(at as P, was.len(), 0x40, &mut o); std::ptr::copy_nonoverlapping(j.as_ptr(), at as *mut u8, j.len()); VirtualProtect(at as P, was.len(), o, &mut o); mouse::fresh(at, was.len());
    }
}
pub unsafe fn tick() {
    fades(); lighthouse();
    if DONE.load(Relaxed) != 0 { return } 
    let b = GetModuleHandleW(std::ptr::null()) as usize; let book: unsafe extern "system" fn() -> usize = std::mem::transmute(b + 0x2e2e40); let c = book(); if c == 0 { return } DONE.store(1, Relaxed); listen(b);
    let at = *(c as *const usize) + 101 * 8; let real = *(at as *const usize); let mut o = 0; REAL.store(real, Relaxed); if VirtualProtect(at as P, 8, 4, &mut o) == 0 { return l!("DIRECTOR: the table cannot be written") }
    *(at as *mut usize) = record as *const () as usize; VirtualProtect(at as P, 8, o, &mut o); l!("DIRECTOR: {:?}, was exe+{:x}", pairs(), real.wrapping_sub(b));
}
