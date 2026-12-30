// SPDX-License-Identifier: GPL-2.0-or-later
//! The Crucible page of the director: which lists stand on it and where (PAGE and plan() below; the user, 25, 29 and 30 Dec 2026). The game takes every activity's record by its number from one function of its
//! book (exe+0x2e2e40 gives the book, entry 101 of its table the record); that function can hand out another record for a test (D1_DIRECTOR=345:343; it crashed for Trials). D1_DIRECTOR=0 leaves the page as it is.
use super::*;
static REAL: AtomicUsize = AtomicUsize::new(0); static DONE: AtomicU32 = AtomicU32::new(0); static PAIRS: std::sync::OnceLock<Vec<(u16, u16)>> = std::sync::OnceLock::new();
fn pairs() -> &'static Vec<(u16, u16)> { PAIRS.get_or_init(|| env("D1_DIRECTOR").unwrap_or_default().split(',').filter_map(|x| { let (a, b) = x.split_once(':')?; Some((a.parse().ok()?, b.parse().ok()?)) }).collect()) }
/// D1_DIRLOG=1 (tests): who asks for one of these records, each place once.
unsafe fn asked(i: u16) {
    static ON: std::sync::OnceLock<bool> = std::sync::OnceLock::new(); static SEEN: std::sync::Mutex<std::collections::BTreeSet<(u16, u32)>> = std::sync::Mutex::new(std::collections::BTreeSet::new());
    if !*ON.get_or_init(|| env("D1_DIRLOG").is_some()) { return } let mut s = [0usize; 12]; let n = RtlCaptureStackBackTrace(1, 12, s.as_mut_ptr(), std::ptr::null_mut()) as usize; let b = GetModuleHandleW(std::ptr::null()) as usize;
    let w: Vec<String> = s[..n].iter().filter(|x| **x > b && **x < b + 0x1200000).map(|x| format!("{:x}", x - b)).collect(); if !matches!(i, 345 | 349 | 358) && !w.iter().any(|x| x == "734218") { return } let mut h = 0u32; for x in w.join(" ").bytes() { h = h.wrapping_mul(31) ^ x as u32; } if SEEN.lock().unwrap().insert((i, h)) { l!("DIRECTOR {i} asked for by {}", w.join(" ")); }
}
unsafe extern "system" fn record(book: usize, i: u16) -> usize { asked(i); let real: unsafe extern "system" fn(usize, u16) -> usize = std::mem::transmute(REAL.load(Relaxed)); solo(book, i, real); let i = pairs().iter().find(|p| p.0 == i).map_or(i, |p| p.1); real(book, i) }
/// A Guardian Rises (164) and its last film (165) are for one person (the user, 28 Dec 2026); the data say up to three, as for every story mission. A definition points (+0x20) at {name, name, fewest, largest fireteam, most players, ..}, and
/// some 200 activities share the one for three, so nothing is written into it: these two point to the one of the game's own solo quests (226, 1 1 1) instead. The rest is the game's: before a start it compares the fireteam with it (exe+704150)
/// and gives up with error.fireteam_size_requirment_failed. Only with the story on; D1_SOLO=0 leaves them as they are.
unsafe fn solo(book: usize, i: u16, real: unsafe extern "system" fn(usize, u16) -> usize) {
    static SEEN: [AtomicUsize; 2] = [const { AtomicUsize::new(0) }; 2]; const WHO: [(u16, u32); 2] = [(164, 0x6e0dae89), (165, 0x6eaf0959)]; let Some(k) = WHO.iter().position(|w| w.0 == i) else { return };
    static ON: std::sync::OnceLock<bool> = std::sync::OnceLock::new(); if !*ON.get_or_init(|| env("D1_STORY").is_some_and(|x| x == "1") && env("D1_SOLO").is_none_or(|x| x != "0")) { return }
    let r = real(book, i); if r == 0 || SEEN[k].load(Relaxed) == r || *(r as *const u32) != WHO[k].1 { return } let q = real(book, 226); if q == 0 || *(q as *const u32) != 0x076413cb { return l!("DIRECTOR: the solo quest is not where expected") }
    let to = |r: usize| (r + 0x20).wrapping_add(*((r + 0x20) as *const i64) as usize); let size = |p: usize| *((p + 8) as *const [u32; 3]); let (was, one) = (to(r), to(q)); SEEN[k].store(r, Relaxed);
    if size(one) != [1, 1, 1] || size(was) != [1, 3, 3] { return l!("DIRECTOR: {i}: party sizes not as expected, {:?} and {:?}", size(was), size(one)) } *((r + 0x20) as *mut i64) = one as i64 - (r + 0x20) as i64; l!("DIRECTOR: {i} is for one person");
}
/// WHAT STANDS WHERE on the Crucible page: the one place to change it. (which of the page's 21 entries, x, y). Every playlist this build has is an entry of its own, with its own name, text, picture and activity; an entry that is not
/// named here is shut. Two at one place: the later one wins. The places are the game's own: the row at y 496, the one above it and the private match as in this build's data (xboxone_investment_globals_0130_6, entry 50), and those of the
/// page of April 2016 (0130_4, entry 50): two featured lists beside the top, and the three Classic lists under the row, where the private match stood higher to make room. Numbers are the upper left corner of a picture 128 wide on 1920x1080.
const PAGE: [(usize, u16, u16); 9] = [
    (CONTROL, 608, 496), (CLASH, 752, 496), (ELIMINATION, 896, 496), (SALVAGE, 1040, 496), (RUMBLE, 1184, 496),
    (SUPREMACY, 736, 730), (SKIRMISH, 896, 730), (RIFT, 1056, 730),      // the test nodes, once Classic 6v6, Classic 3v3 and Classic Free-For-All
    (PRIVATE, 896, 610),
];
/// The main node at the top follows the calendar, as in the real game (the user, 30 Dec 2026): an Iron Banner in its week, Trials of Osiris from Friday to the reset on Tuesday, else the week's own list out of the five the game's data has at
/// this very place, one after the other, a new one every Tuesday (table 0x80a63adc). On every day Trials are not up there they stand beside the test nodes (SPARE, in the same row; a full step further, at 1216, it touched the footer while the cursor was high on the page), so they can be played all week.
const MAIN: (u16, u16) = (896, 312); const SPARE: (u16, u16) = (1188, 730);
const WEEKLY: [usize; 5] = [COMBINED_ARMS, ZONE_CONTROL, MAYHEM_CLASH, DOUBLES, MAYHEM_RUMBLE];
/// Iron Banner's lists, the usual ones first. A second and a third one go beside the top, where the page of April 2016 had its two featured lists.
const BANNER: [usize; 5] = [4, 1, 6, 8, 2]; const BESIDE: [(u16, u16); 2] = [(754, 331), (1038, 331)];
/// What stands where, pure. `open`: which entries the game itself would show today by their own conditions (its flags and its rotation); `weekend`: Trials are on.
fn plan(open: &[bool; 21], weekend: bool) -> Vec<(usize, u16, u16)> {
    let mut l = PAGE.to_vec(); let at = |k: usize, p: (u16, u16)| (k, p.0, p.1); let banner: Vec<usize> = BANNER.into_iter().filter(|k| open[*k]).collect(); let week = WEEKLY.into_iter().find(|k| open[*k]);
    let main = if let Some(k) = banner.first() { *k } else if weekend { TRIALS } else { week.unwrap_or(TRIALS) };      // no clock, no rotation (test players): Trials, as it was
    l.push(at(main, MAIN)); if main != TRIALS { l.push(at(TRIALS, SPARE)); } for (k, p) in banner.iter().skip(1).zip(BESIDE) { l.push(at(*k, p)); } l
}
/// From Friday, noon in Central Europe, to the reset on Tuesday, noon: Trials are on. The same clock as the server's (server/resets.py): UTC seconds, winter time from the last Sunday of October to the last of March, changed at 1:00 UTC.
fn weekend(t: i64) -> bool { (t + if summer(t) { 7200 } else { 3600 } - 86400 - 43200).rem_euclid(604800) < 4 * 86400 }      // 1 January 1970 was a Thursday
fn summer(t: i64) -> bool {
    let z = t.div_euclid(86400) + 719468; let era = z.div_euclid(146097); let d = z.rem_euclid(146097); let y = (d - d / 1460 + d / 36524 - d / 146096) / 365; let day = d - (365 * y + y / 4 - y / 100); let m = (5 * day + 2) / 153; let year = y + era * 400 + (m >= 10) as i64;
    let sunday = |month: i64| { let y = if month <= 2 { year - 1 } else { year }; let n = y.div_euclid(400) * 146097 + { let q = y.rem_euclid(400); q * 365 + q / 4 - q / 100 } + (153 * (if month > 2 { month - 3 } else { month + 9 }) + 2) / 5 + 30 - 719468; (n - (n + 4).rem_euclid(7)) * 86400 + 3600 };
    sunday(3) <= t && t < sunday(10)
}
/// Now, by this PC's clock; D1_AHEAD=SECONDS (tests) as for the server.
fn now() -> i64 { std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_or(0, |d| d.as_secs() as i64) + env("D1_AHEAD").and_then(|x| x.parse::<f64>().ok()).unwrap_or(0.0) as i64 }
const CLASH: usize = 0; const CONTROL: usize = 3; const SUPREMACY: usize = 5; const RIFT: usize = 7; const TRIALS: usize = 9; const ELIMINATION: usize = 10; const SKIRMISH: usize = 11; const SALVAGE: usize = 12; const RUMBLE: usize = 13; const PRIVATE: usize = 20;
const COMBINED_ARMS: usize = 15; const ZONE_CONTROL: usize = 16; const MAYHEM_CLASH: usize = 17; const DOUBLES: usize = 18; const MAYHEM_RUMBLE: usize = 19;      // 14, Rumble Supremacy, stands nowhere. 1, 2, 4, 6 and 8 are Iron Banner's: Clash, Mayhem Clash, Control, Supremacy, Rift
/// The entries' names in their order: how the page is known, and that nothing in it was moved.
const NAMES: [u32; 21] = [0x77a7caea, 0x2ba71e4c, 0x16b0ad3c, 0xdfaa02e6, 0x6896ba80, 0xdda3d1f9, 0x9ad31b0b, 0x67f7fa35, 0xafe850ef, 0x2dbebe5e, 0x83fe5604, 0xc7b5d542, 0x4c964c9d, 0x4505a7e4, 0xf786445c, 0x13c1089c, 0x3d69637f, 0x2a3a7206, 0x3d4a7a8b, 0xe511eff4, 0x683c3bcb];
/// The conditions an entry gets from us: one state without any condition, 4 (open) or 0 (not there), as entries of the game's own have them. Until 0.1.32 those on the page had Control's and the others Iron Banner Clash's:
/// in a week with an Iron Banner that would have shut every list but the private match, as Control gives way to it.
static OPEN: [u64; 5] = [0, 0, 4, 0, 0]; static SHUT: [u64; 5] = [0, 0, 0, 0, 0];
/// The page as decided last; the game's own conditions of all entries {how many, where}, kept before ours are written.
static PLAN: std::sync::Mutex<Vec<(usize, u16, u16)>> = std::sync::Mutex::new(Vec::new()); static OWN: std::sync::Mutex<[(i64, i64); 21]> = std::sync::Mutex::new([(0, 0); 21]);
/// The page's list of entries is in memory with everything in its place?
unsafe fn page(first: usize) -> bool { scan::readable(first, 21 * 40) && NAMES.iter().enumerate().all(|(i, n)| *((first + i * 40) as *const u32) == *n) }
/// Which entries are open is decided while orbit loads, entry by entry (state() below): before the first answer all of them get the conditions they need, so the game itself finds them open, shows no padlock and lets them start. An entry has
/// 40 bytes: name, how many activities (+8), how far on they lie (+0x10), how many conditions (+0x18), how far on those lie (+0x20). Until 29 Dec 2026 two entries were given the contents of others; that way there was no more room than before.
/// `ask`: the game's own answer for an entry (0: not there); it is asked with the conditions the entry had from the game, so its rotation of the week and its flags decide what the main node shows. Anew each time orbit loads, with the first entry.
unsafe fn arrange(e: usize, ask: &dyn Fn(usize) -> i32, weekend: bool) {
    let id = *(e as *const u32); let Some(i) = NAMES.iter().position(|n| *n == id) else { return }; if i == TRIALS && REAL.load(Relaxed) != 0 { admit(); } let first = e - i * 40; if !page(first) { return }
    let (open, shut) = ((1i64, OPEN.as_ptr() as i64), (1i64, SHUT.as_ptr() as i64)); let has = |k: usize| { let p = first + k * 40; (*((p + 0x18) as *const i64), (p as i64 + 0x20).wrapping_add(*((p + 0x20) as *const i64))) };
    let fresh = ![open, shut].contains(&has(CLASH)); if !fresh && i != 0 { return } let Ok(mut own) = OWN.lock() else { return }; if fresh { for k in 0..21 { own[k] = has(k); } }
    let mut is = [false; 21]; for k in WEEKLY.into_iter().chain(BANNER) {
        let mut c = [0u64; 5]; std::ptr::copy_nonoverlapping((first + k * 40) as *const u64, c.as_mut_ptr(), 5); let acts = (first as i64 + k as i64 * 40 + 0x10).wrapping_add(c[2] as i64); let w = c.as_mut_ptr(); let q = w as usize;      // a copy of the entry with its own conditions
        *w.add(2) = acts.wrapping_sub(q as i64 + 0x10) as u64; *w.add(3) = own[k].0 as u64; *w.add(4) = own[k].1.wrapping_sub(q as i64 + 0x20) as u64; is[k] = ask(q) != 0;
    }
    let l = plan(&is, weekend); for k in 0..PRIVATE { let p = first + k * 40; let c = if l.iter().any(|x| x.0 == k) { open } else { shut }; *((p + 0x18) as *mut i64) = c.0; *((p + 0x20) as *mut i64) = c.1.wrapping_sub(p as i64 + 0x20); }      // the private match keeps its own
    let Ok(mut was) = PLAN.lock() else { return }; if *was != l || fresh { l!("DIRECTOR: {} lists on the Crucible page, at the top entry {}, Trials at {:?}; the game's own for today: {:?}, weekend {weekend}", l.len(), l[PAGE.len()].0, l.iter().find(|x| x.0 == TRIALS).map(|x| (x.1, x.2)), (0..21).filter(|k| is[*k]).collect::<Vec<_>>()); } *was = l;
}
/// For a search without the page (search.rs), where arrange() never came by: Trials' conditions made ready. False: too early, the book has not been asked yet.
pub unsafe fn ready() -> bool { if REAL.load(Relaxed) == 0 { return false } admit(); true }
/// Trials asks for a passage and a full fireteam of three. Both stand in a block of 48 bytes its record points to (+0x20: name, name, fewest and most in a fireteam, players, .., the item asked for): from the third word on it gets
/// what Elimination has, 1 to 3 and nothing asked. The record's +0x90 is the Light it is meant for (370, with level 57 at +0x8c): the launch screen's plate shows it, as the real one did (LIGHT 370, NORMAL for somebody with 383: youtube divPqbx8Rvc, 6:48, October 2016). The passage itself is asked for by a rule: flag 2815, sent by the server (bap.py FLAGS).
unsafe fn admit() {
    if !on() { return } let real: unsafe extern "system" fn(usize, u16) -> usize = std::mem::transmute(REAL.load(Relaxed)); let c = (std::mem::transmute::<usize, unsafe extern "system" fn() -> usize>(GetModuleHandleW(std::ptr::null()) as usize + 0x2e2e40))();
    let at = |i: u16, hash: u32| { let r = real(c, i); if r == 0 || *(r as *const u32) != hash { return None } let p = r + 0x20 + *((r + 0x20) as *const i64) as usize; let w = std::slice::from_raw_parts(p as *const u32, 12); if w[3] == 3 && w[4] == 6 { Some((r, p)) } else { None } };
    let (Some((_, e)), Some((rt, t))) = (at(349, 0x5459ec33), at(350, 0xc0c6e343)) else { return l!("DIRECTOR: Trials' conditions not where expected") }; if *((t + 8) as *const u32) == 1 { return }
    for k in 2..12 { *((t + k * 4) as *mut u32) = *((e + k * 4) as *const u32); } l!("DIRECTOR: Trials: one to three in a fireteam, for Light {}", *((rt + 0x90) as *const u32)); teams();
}
/// The match itself wants three in each team as well, or nobody ever starts: in the rules of the match, which lie some 140 KB before the records in the same data, the kind of match is followed by 3 2 2 FEWEST 3 0 FEWEST 3 1, with 3 for Trials
/// and 1 for Elimination.
unsafe fn teams() {
    let real: unsafe extern "system" fn(usize, u16) -> usize = std::mem::transmute(REAL.load(Relaxed)); let c = (std::mem::transmute::<usize, unsafe extern "system" fn() -> usize>(GetModuleHandleW(std::ptr::null()) as usize + 0x2e2e40))();
    let a = real(c, 350) & !0xfff; let (mut p, mut done) = (a - 0x40000, false);
    while p < a { if scan::readable(p, 0x1000) { let w = std::slice::from_raw_parts_mut(p as *mut u32, 0x400); for i in 0..0x400 - 9 { if w[i] == 0xd7966266 && w[i + 1..i + 9] == [3, 2, 2, 3, 3, 0, 3, 3] { w[i + 4] = 1; w[i + 7] = 1; done = true; l!("DIRECTOR: Trials starts with one in each team ({:x} before its record)", real(c, 350) - (p + i * 4)); } } } p += 0x1000 - 0x40; }
    if !done { l!("DIRECTOR: Trials' match rules not found, or done before"); }
}
/// D1_DIRECTOR=0 leaves the page as this build has it.
fn on() -> bool { static ON: std::sync::OnceLock<bool> = std::sync::OnceLock::new(); *ON.get_or_init(|| env("D1_DIRECTOR").is_none_or(|x| x != "0")) }
/// A button of the director has several variants {name, list of activities, list of states with their conditions}; exe+0xffa120 says which state a variant is in, and the best one is shown. D1_DIRLOG=1 writes them all down once.
unsafe extern "system" fn state(ctx: usize, e: usize, cell: usize) -> i32 {
    let real: unsafe extern "system" fn(usize, usize) -> i32 = std::mem::transmute(GetModuleHandleW(std::ptr::null()) as usize + 0xffa120); if on() { arrange(e, &|q| real(ctx, q), weekend(now())); } let r = real(ctx, e); if env("D1_DIRLOG").is_none() { return r }
    static SEEN: std::sync::Mutex<std::collections::BTreeSet<usize>> = std::sync::Mutex::new(std::collections::BTreeSet::new()); if !SEEN.lock().unwrap().insert(e) { return r }
    let to = |f: usize| f + *(f as *const i64) as usize + 0x10; let l = to(e + 0x10); let acts: Vec<String> = (0..(*((e + 8) as *const i32)).clamp(0, 40) as usize).map(|j| (*((l + j * 24 + 4) as *const u16)).to_string()).collect();
    let s = to(e + 0x20); let n = (*((e + 0x18) as *const i64)).clamp(0, 12) as usize; let states: Vec<String> = (0..n).map(|j| { let x = s + j * 24; let k = *((x + 8) as *const i64); let steps = if (1..60).contains(&k) { let q = to(x + 16); (0..k as usize).map(|i| format!("{}:{}", *((q + i * 8) as *const u8), *((q + i * 8 + 4) as *const u16))).collect::<Vec<_>>().join(" ") } else { format!("<{k}>") }; format!("{}[{steps}]", *(x as *const i8)) }).collect();
    l!("VARIANT {e:x} (cell {cell:x}) {:016x} is {r}; activities {}; states {}", *(e as *const u64), acts.join(","), states.join(" ")); r
}
/// How a button looks stands in a second table, 80 bytes for every variant in the same order (exe+0x732920 finds the line of an iterator {+8 the page's list, +0x19 the number, +0x20 the page's looks}). This is that function, with a look first.
unsafe extern "system" fn look(it: usize) -> usize {
    let (list, n, t) = (*((it + 8) as *const usize), *((it + 0x19) as *const i8) as isize, *((it + 0x20) as *const usize)); let lines = t + 0x18 + *((t + 0x18) as *const i64) as usize + 0x10; dress(list, lines); if *((list + 8) as *const i32) == 21 { trees(t); } (lines as isize + n * 80) as usize
}
/// The golden tree of the Iron Banner is not part of an entry: the page has two of them as pictures of their own (+0x30 how many, +0x38 how far on; 40 bytes each, the place first), behind Control's and behind Clash's place in the row, and the
/// banner's flags show one or the other (3916 with 3918, 3919 or 3920, and 3916 with 3921 or 3922). There the real game had the banner's list instead of the normal one. Ours stands on the main node, so that Control and Clash can still be
/// played that week (the user's wish), and the tree goes with it: as far left of and above the picture as it was.
const TREES: [(u16, u16); 2] = [(521, 412), (665, 412)]; const TREE: (u16, u16) = (608 - 521, 496 - 412);
fn tree(l: &[(usize, u16, u16)]) -> Option<(u16, u16)> { BANNER.iter().find_map(|k| l.iter().find(|x| x.0 == *k)).map(|x| (x.1 - TREE.0, x.2 - TREE.1)) }
unsafe fn trees(t: usize) {
    if !on() || *((t + 0x30) as *const i64) != 2 { return } let to = { let Ok(l) = PLAN.try_lock() else { return }; let Some(p) = tree(&l) else { return }; p }; let first = t + 0x38 + *((t + 0x38) as *const i64) as usize + 0x10;
    let at = |k: usize| (first + k * 40) as *mut (u16, u16); if (0..2).all(|k| *at(k) == TREES[k]) { for k in 0..2 { *at(k) = to; } l!("DIRECTOR: the Iron Banner's tree goes to {to:?}"); }
}
unsafe fn dress(list: usize, lines: usize) {
    let first = list + 0x10 + *((list + 0x10) as *const i64) as usize + 0x10; if !on() || *(first as *const u32) != NAMES[0] || *((list + 8) as *const i32) != 21 { return }
    let Ok(l) = PLAN.try_lock() else { return }; let at = |k: usize| (lines + k * 80 + 0x18) as *mut [u16; 2]; if l.iter().all(|x| *at(x.0) == [x.1, x.2]) || !page(first) { return }      // +0x10 the picture's name, +0x18 its place on the page
    for x in l.iter() { *at(x.0) = [x.1, x.2]; } l!("DIRECTOR: every list in its place");
    if env("D1_DIRLOG").is_some() { for i in 0..21 { l!("LOOK {i} at {:x}: {}", lines + i * 80, (0..20).map(|k| format!("{:08x}", *((lines + i * 80 + k * 4) as *const u32))).collect::<Vec<_>>().join(" ")); } }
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
/// That alone was not enough: in the first match after a start the pictures take long, the light had come 0.4 s (the first PC) or 2.8 s (the second PC) before, and black won for ten seconds in every film of a first match (D1_FADELOG, 29 Dec 2026). No length of
/// time fits both, the order of the two does: as the world is entered, an order to have the films' darkness (57572dac) there at once is out of date if the last word on it since the loading began was "light". Everywhere else, and for every other
/// darkness, nothing changes: the loading screen's own (2028e118) must close when it is told to.
static LIT: std::sync::Mutex<Option<u64>> = std::sync::Mutex::new(None);      // the frame of the last order for light, none once it was told to be dark
const FILMS: u32 = 0x57572dac;
/// Pure, so that it can be tested: `began` the loading's first frame, `there` the frame of entering the world (0 or an older one while still loading), `inside` is the latest state the world?
fn stale(lit: Option<u64>, began: Option<u64>, there: Option<u64>, inside: bool, now: u64) -> bool { let (Some(l), Some(b)) = (lit, began) else { return false }; l >= b && if inside { there.is_some_and(|t| now.saturating_sub(t) < 5) } else { true } }
#[cfg(test)] mod darkness { use super::stale;
    #[test] fn order() {
        assert!(stale(Some(120), Some(100), Some(200), true, 201)); assert!(stale(Some(120), Some(100), None, false, 199));      // first match: light, then dark on entering, or a moment before
        assert!(!stale(None, Some(100), Some(200), true, 201));      // the flight ended with darkness, as it should
        assert!(!stale(Some(90), Some(100), Some(200), true, 201));      // light from before this loading
        assert!(!stale(Some(120), Some(100), Some(200), true, 500)); assert!(!stale(Some(120), None, None, false, 130));      // later in the match, or no match at all
    }
}
static ONWARD: AtomicUsize = AtomicUsize::new(0);
unsafe extern "system" fn darken(m: usize, id: *const u32, colour: usize, secs: f32, late: f32) {
    let b = GetModuleHandleW(std::ptr::null()) as usize; let l = *((b + 0x19e9a48) as *const usize); let n = (*(l as *const i32)).clamp(0, 16) as usize;
    let state = gamelog::latest(); let now = kmd::frames() as u64; told("dark", *id, secs, late, &state);
    let old = *id == FILMS && secs < 0.05 && state.starts_with("activity:") && stale(LIT.try_lock().ok().and_then(|x| *x), gamelog::entered("activity:initial_slice_set_loading"), gamelog::entered("activity:in_world"), state.starts_with("activity:in_world "), now);
    if old || (0..n).any(|i| { let e = l + 0x10 + i * 48; *(e as *const u32) == *id && *((e + 4) as *const u8) == 0 && *((e + 8) as *const f32) > 0.6 }) { let mut s = [0usize; 8]; let k = RtlCaptureStackBackTrace(1, 8, s.as_mut_ptr(), std::ptr::null_mut()) as usize;
        l!("FADES: a late order to go dark ({secs:.2} s) is not heard, {}; from {}", if old { "the map's film has asked for light" } else { "the light has just come" }, s[..k].iter().map(|x| format!("{:x}", x.wrapping_sub(b))).collect::<Vec<_>>().join(" ")); return }
    if *id == FILMS { if let Ok(mut x) = LIT.try_lock() { *x = None; } }
    let real: unsafe extern "system" fn(usize, *const u32, usize, f32, f32) = std::mem::transmute(ONWARD.load(Relaxed)); real(m, id, colour, secs, late)
}
/// Into orbit after a match the planet stood there for a quarter of a second, bright, then black again, then the real beginning (the user's "blue artifact", 26 Dec 2026). The match's darkness (2028e118) lifts in half a second under the
/// loading screen; the loading screen goes when it has lifted, and the next cover (stage 0x21, orbit not ready yet) takes a quarter of a second to close. The lifting (exe+0x53a680, its last argument: how much later) now begins `D1_ORBIT` seconds later (0.8), so the covers change in the dark.
static UPWARD: AtomicUsize = AtomicUsize::new(0);
unsafe extern "system" fn lighten(m: usize, id: *const u32, colour: usize, secs: f32, late: f32) {
    static MORE: std::sync::OnceLock<f32> = std::sync::OnceLock::new(); let more = *MORE.get_or_init(|| env("D1_ORBIT").and_then(|x| x.parse().ok()).unwrap_or(0.8));
    let s = *((GetModuleHandleW(std::ptr::null()) as usize + 0x19e0d30) as *const usize); let hold = *id == 0x2028e118 && s != 0 && *((s + 0x84) as *const u32) == 0x21; if hold { l!("FADES: into orbit, the light comes {more:.2} s later"); }
    if *id == FILMS { if let Ok(mut x) = LIT.try_lock() { *x = Some(kmd::frames() as u64); } } told("light", *id, secs, late, &gamelog::latest());
    let real: unsafe extern "system" fn(usize, *const u32, usize, f32, f32) = std::mem::transmute(UPWARD.load(Relaxed)); real(m, id, colour, secs, if hold { late + more } else { late })
}
/// D1_FADELOG=1: every order as it is given.
fn told(what: &str, id: u32, secs: f32, late: f32, state: &str) { static ON: std::sync::OnceLock<bool> = std::sync::OnceLock::new(); if *ON.get_or_init(|| env("D1_FADELOG").is_some()) { l!("FADES {what} asked for {id:x}, {secs:.2} s, {late:.2} s later, in {state}"); } }
/// Puts `darken` before the function: its first 15 bytes (whole instructions that do not care where they stand) move to a place of their own, from where it goes on.
unsafe fn before(b: usize) { ahead(b, 0x53a7d0, &ONWARD, darken as *const () as usize); ahead(b, 0x53a680, &UPWARD, lighten as *const () as usize); }
unsafe fn ahead(b: usize, f: usize, onward: &AtomicUsize, ours: usize) {
    let at = b + f; let old = *(at as *const [u8; 15]); if old != [0x48, 0x89, 0x5c, 0x24, 0x08, 0x48, 0x89, 0x74, 0x24, 0x10, 0x57, 0x48, 0x83, 0xec, 0x30] { return l!("FADES: unexpected game code {old:02x?}") } let c = mouse::room(b); if c.is_null() { return l!("FADES: no room near the game") }
    let mut w = old.to_vec(); w.push(0xe9); let d = (at as i64 + 15 - (c as i64 + 20)) as i32; w.extend(d.to_le_bytes()); std::ptr::copy_nonoverlapping(w.as_ptr(), c as *mut u8, w.len()); onward.store(c as usize, Relaxed); replace(b, f, &old, ours);
}
/// The private matches' modes (activities 400 to 423). Nobody ever searches for these; the server tells a searching bot of the person's private match (server/activity.py) and the bot's game would call it "wrong-game-mode".
const PRIVATES: [u32; 24] = [0x4ed83454, 0x3afb1e33, 0x2c843eab, 0x52292e6e, 0x6488b18a, 0xd94c9686, 0xc6d0c7cd, 0x7addfb2f, 0x0960c2c5, 0x4ccaa0f5, 0x63478458, 0x19bc2182, 0x537d69a0, 0xfb5d13a3, 0x699d170e, 0x8d8334da, 0xcc58e77a, 0x5dbe3fc3, 0x6d714c3a, 0x34f0b50c, 0x4cf3758f, 0x473037de, 0x9a2c02c8, 0x5fa344cd];
static COMPARE: AtomicUsize = AtomicUsize::new(0);
/// Does a session found fit what is searched (exe+0xc47500: 0x12 yes, 7 wrong mode)? A private match is compared as if it had been searched for.
unsafe extern "system" fn fits(want: usize, found: usize) -> i32 {
    let real: unsafe extern "system" fn(usize, usize) -> i32 = std::mem::transmute(COMPARE.load(Relaxed)); let r = real(want, found); if r != 7 { return r } let mode = *((found + 8) as *const u32); let was = *((want + 4) as *const u32);
    if !PRIVATES.contains(&mode) && !PRIVATES.contains(&was) { return r }      // the bot looks at the match, and then the match at the bot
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
        let mut b = vec![0u8; 1 << 20]; let (mut p, mut n) = (0x10_e000_0000usize + cargo::moved(), 0);
        while p < 0x11_0000_0000 + cargo::moved() { if unsafe { scan::copy(p, &mut b) } { for (i, c) in b.chunks_exact(4).enumerate() { if c == [0x96, 0xed, 0x8a, 0xe0] { for o in [0xccusize, 0x11c] { unsafe {
            let q = (p + i * 4 + o) as *mut u32; if scan::readable(p + i * 4, 0x140) && *((p + i * 4 + 4) as *const [u32; 2]) == [0xbfcedaa5, 0x72730527] && matches!(*q, 0x0bd96ea1 | 0xd2775a2b) && *(q.add(1) as *const [u32; 5]) == [0, 1, 9, 3, 6] { *(q.add(2) as *mut [u32; 5]) = [0; 5]; n += 1; } } } } } } p += 1 << 20; }
        if n > 0 { return l!("DIRECTOR: the Lighthouse, {n} areas private") } std::thread::sleep(std::time::Duration::from_millis(1500));
    });
}
/// D1_PVE=1 (server/pve.py): the same for every world with the game's enemies. A world's record has a list for each area (class 808006a8): 0, how many, the name's number, 0, then 1 and three sizes for a public one and 0 0 0 0 for a private one, then a count
/// of its own, which stays. The sizes are 9 3 6, 6 2 6 or 9 3 9 (365, 50 and 22 areas of all worlds; the 1 agrees with the table of public areas everywhere). Until 30 Dec 2026 only 9 3 6 was looked for: the Cosmodrome's areas 0 and 96, Mars 112 and Venus 224 stayed public and nobody could go in.
/// Read out of the packages of the Moon and Mercury, 28 Dec 2026. Asked again for a while: the record comes with the load.
/// The looks above run beside the game and race it: a tenth of a second on the first PC, 0.4 s on the Razer. The game chooses "PUB96" or "PRV96" some 60 ms after it enters activity:initial_slice_set_loading; when the first look was over only 31 ms after that, it
/// chose PUB, waited for a public host that nobody is, and the screen stayed black (30 Dec 2026, twice in seven starts there; 20 starts with the look over in time were all good). So there is one more look at that very step, by the game's own thread: it cannot go on before.
unsafe fn areas() {
    if env("D1_PVE").is_none_or(|x| x != "1") { return } static IN: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
    if let Some(f) = anew(gamelog::entered("activity:initial_slice_set_loading"), &IN) { let t = std::time::Instant::now(); let n = shut_public(); l!("DIRECTOR: {n} public areas made private before the game goes on (frame {f}), {} ms", t.elapsed().as_millis()); }
    static AT: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0); let Some(f) = gamelog::entered("setup:prologue_intro_loading") else { return }; if AT.swap(f, Relaxed) == f { return }
    l!("DIRECTOR: looks for public areas"); std::thread::spawn(|| { let t = std::time::Instant::now(); let mut all = 0; for k in 0..12 {
        let n = unsafe { shut_public() };
        if n > 0 { all += n; l!("DIRECTOR: {n} public areas made private, look {k}, {} ms after the start", t.elapsed().as_millis()); } std::thread::sleep(std::time::Duration::from_millis(400));
    } if all == 0 { l!("DIRECTOR: no public area found") } });
}
/// The game entered this state again since we were here last.
fn anew(entered: Option<u64>, had: &std::sync::atomic::AtomicU64) -> Option<u64> { entered.filter(|f| had.swap(*f, Relaxed) != *f) }
/// Every public area that is in memory now becomes a private one. How many there were.
unsafe fn shut_public() -> usize {
    let mut b = vec![0u8; (1 << 20) + 32]; let (mut p, mut n) = (0x10_e000_0000usize + cargo::moved(), 0);
    while p < 0x11_0000_0000 + cargo::moved() { if scan::copy(p, &mut b) { for i in public(&b) { let q = p + i * 4; if scan::readable(q, 36) && public(std::slice::from_raw_parts(q as *const u8, 36)) == [0] { *((q + 20) as *mut [u32; 4]) = [0; 4]; n += 1; } } } p += 1 << 20; } n
}
/// Where in this piece of memory a public area's words begin, counted in words.
fn public(b: &[u8]) -> Vec<usize> {
    let w = |i: usize| u32::from_le_bytes([b[i * 4], b[i * 4 + 1], b[i * 4 + 2], b[i * 4 + 3]]); if b.len() < 36 { return vec![] }
    (0..=b.len() / 4 - 9).filter(|&i| w(i) == 0x808006a8 && w(i + 1) == 0 && w(i + 2) == 1 && w(i + 3) != 0 && w(i + 4) == 0 && w(i + 5) == 1 && matches!([w(i + 6), w(i + 7), w(i + 8)], [9, 3, 6] | [6, 2, 6] | [9, 3, 9])).collect()
}
#[cfg(test)] mod areas_tests { use super::*;
    #[test] fn once_each_time() { let had = std::sync::atomic::AtomicU64::new(0); assert_eq!(anew(None, &had), None); assert_eq!(anew(Some(1500), &had), Some(1500)); assert_eq!(anew(Some(1500), &had), None); assert_eq!(anew(Some(9000), &had), Some(9000)); }
    #[test] fn finds() { let f = |v: &[u32]| public(&v.iter().flat_map(|x| x.to_le_bytes()).collect::<Vec<u8>>()); let one = [0x808006a8, 0, 1, 0xb45790fd, 0, 1, 9, 3, 6, 2]; let own = [0x808006a8, 0, 1, 0x528ca41a, 0, 0, 0, 0, 0, 7]; assert_eq!(f(&one), [0]); assert_eq!(f(&own), []); assert_eq!(f(&[&[5, 6][..], &one, &own, &one].concat()), [2, 22]); assert_eq!(f(&one[..8]), []);
        for s in [[6, 2, 6], [9, 3, 9]] { let mut x = one; x[6..9].copy_from_slice(&s); assert_eq!(f(&x), [0]); } let mut x = one; x[6..9].copy_from_slice(&[7, 7, 7]); assert_eq!(f(&x), []); }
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
    fades(); lighthouse(); areas();
    if DONE.load(Relaxed) != 0 { return } 
    let b = GetModuleHandleW(std::ptr::null()) as usize; let book: unsafe extern "system" fn() -> usize = std::mem::transmute(b + 0x2e2e40); let c = book(); if c == 0 { return } DONE.store(1, Relaxed); listen(b);
    let at = *(c as *const usize) + 101 * 8; let real = *(at as *const usize); let mut o = 0; REAL.store(real, Relaxed); if VirtualProtect(at as P, 8, 4, &mut o) == 0 { return l!("DIRECTOR: the table cannot be written") }
    *(at as *mut usize) = record as *const () as usize; VirtualProtect(at as P, 8, o, &mut o); l!("DIRECTOR: {:?}, was exe+{:x}", pairs(), real.wrapping_sub(b));
}
#[cfg(test)] mod tests { use super::*;
    const NONE: [bool; 21] = [false; 21]; fn with(l: &[usize]) -> [bool; 21] { let mut o = NONE; for k in l { o[*k] = true; } o }
    fn at(l: &[(usize, u16, u16)], k: usize) -> Option<(u16, u16)> { l.iter().find(|x| x.0 == k).map(|x| (x.1, x.2)) }
    /// Whatever the day: no list twice, no two in one another's way (a picture is 128 wide, about 110 high to the eye), none beyond the page, Trials and the private match always there.
    #[test] fn the_page() { let mut days: Vec<[bool; 21]> = WEEKLY.iter().map(|k| with(&[*k])).collect(); days.extend([NONE, with(&[4]), with(&[4, 1, 19]), with(&[1, 2, 4, 6, 8, 15])]);
        for o in days { for w in [false, true] { let l = plan(&o, w); for (i, a) in l.iter().enumerate() { assert!(a.0 < 21 && a.1 + 128 <= 1920 && a.2 + 128 <= 1080); for b in &l[i + 1..] { assert!(a.0 != b.0 && (a.1.abs_diff(b.1) >= 128 || a.2.abs_diff(b.2) >= 110), "{a:?} {b:?}"); } } for k in [CLASH, CONTROL, TRIALS, PRIVATE] { assert!(at(&l, k).is_some()); } } } }
    /// The main node: the week's list on a weekday with Trials beside the test nodes, Trials at the weekend, an Iron Banner before both, and Trials when nothing is known.
    #[test] fn the_top() {
        for k in WEEKLY { let l = plan(&with(&[k]), false); assert_eq!((at(&l, k), at(&l, TRIALS)), (Some(MAIN), Some(SPARE))); let l = plan(&with(&[k]), true); assert_eq!((at(&l, k), at(&l, TRIALS)), (None, Some(MAIN))); }
        for w in [false, true] { let l = plan(&with(&[1, 4, 19]), w); assert_eq!((at(&l, 4), at(&l, 1), at(&l, TRIALS), at(&l, 19)), (Some(MAIN), Some(BESIDE[0]), Some(SPARE), None)); assert_eq!(at(&plan(&NONE, w), TRIALS), Some(MAIN)); }
    }
    /// The tree stands behind the banner's list wherever that is, and nowhere else is anything moved: not without a banner, not on a page with other pictures.
    #[test] fn the_tree() {
        assert_eq!(tree(&plan(&with(&[4]), false)), Some((MAIN.0 - 87, MAIN.1 - 84))); assert_eq!(tree(&plan(&with(&[1, 19]), true)), Some((809, 228))); assert_eq!(tree(&plan(&with(&[19]), false)), None); assert_eq!((608 - TREE.0, 752 - TREE.0), (TREES[0].0, TREES[1].0));
        let page = |x: u16| { let mut m = vec![0u64; 300]; let b = m.as_mut_ptr() as usize; unsafe { *((b + 0x30) as *mut i64) = 2; *((b + 0x38) as *mut i64) = 0x6d8; for (k, p) in [(x, 412u16), (665, 412)].into_iter().enumerate() { *((b + 0x720 + k * 40) as *mut (u16, u16)) = p; } } m };
        let see = |m: &[u64]| unsafe { let b = m.as_ptr() as usize; [*((b + 0x720) as *const (u16, u16)), *((b + 0x748) as *const (u16, u16))] }; let set = |l: Vec<(usize, u16, u16)>| *PLAN.lock().unwrap() = l; let _one = ALONE.lock().unwrap();
        for (days, x, want) in [(&[4usize][..], 521u16, [(809, 228); 2]), (&[19], 521, TREES), (&[4], 520, [(520, 412), (665, 412)])] { set(plan(&with(days), false)); let m = page(x); unsafe { trees(m.as_ptr() as usize); trees(m.as_ptr() as usize); } assert_eq!(see(&m), want); }
    }
    static ALONE: std::sync::Mutex<()> = std::sync::Mutex::new(());      // two tests write the plan
    /// Central European noon, in winter and in summer, on the days that count.
    #[test] fn the_calendar() {
        for (t, on, what) in [(1798628400i64, false, "Wed 30 Dec 2026 12:00"), (1798801140, false, "Fri 1 Jan 2027 11:59"), (1798801260, true, "Fri 1 Jan 12:01"), (1799146740, true, "Tue 5 Jan 11:59"), (1799146860, false, "Tue 5 Jan 12:01"), (1799405940, false, "Fri 8 Jan 11:59"), (1799406060, true, "Fri 8 Jan 12:01"),
            (1814522340, false, "Fri 2 Jul 2027 11:59, summer"), (1814522460, true, "Fri 2 Jul 12:01"), (1814867940, true, "Tue 6 Jul 11:59"), (1814868060, false, "Tue 6 Jul 12:01")] { assert_eq!(weekend(t), on, "{what}"); }
        assert!(!summer(1806195599) && summer(1806195600) && summer(1824944399) && !summer(1824944400));      // 28 March and 31 October 2027, 1:00 UTC
    }
    /// The page as it lies in memory: entries, then the conditions they point to. The game's answer is asked with each entry's own conditions, also the second time; what is planned is open, the rest is not there, the private match is left alone.
    #[test] fn doors() { let _one = ALONE.lock().unwrap(); let mut m = vec![0u64; 21 * 5 + 64]; let b = m.as_mut_ptr() as usize; for k in 0..21 { unsafe { *((b + k * 40) as *mut u32) = NAMES[k]; *((b + k * 40 + 0x18) as *mut i64) = 2 + k as i64; *((b + k * 40 + 0x20) as *mut i64) = (21 * 40 + k * 16) as i64 - (k * 40 + 0x20) as i64; } }
        let see = |k: usize| unsafe { (*((b + k * 40 + 0x18) as *const i64), b as i64 + (k * 40 + 0x20) as i64 + *((b + k * 40 + 0x20) as *const i64)) }; let mine = |k: usize| (2 + k as i64, (b + 21 * 40 + k * 16) as i64);
        let asked = std::sync::Mutex::new(vec![]); let day = |week: usize, l: &'static [usize]| { let asked = &asked; move |q: usize| unsafe { let k = NAMES.iter().position(|n| *n == *(q as *const u32)).unwrap(); assert_eq!((*((q + 0x18) as *const i64), q as i64 + 0x20 + *((q + 0x20) as *const i64)), mine(k), "entry {k} is asked with its own conditions"); asked.lock().unwrap().push(k); (k == week || l.contains(&k)) as i32 * 3 } };
        let check = |l: Vec<(usize, u16, u16)>| for k in 0..21 { let want = if k == PRIVATE { mine(k) } else if l.iter().any(|x| x.0 == k) { (1, OPEN.as_ptr() as i64) } else { (1, SHUT.as_ptr() as i64) }; assert_eq!(see(k), want, "entry {k}"); };
        unsafe { arrange(b + 11 * 40, &day(19, &[]), false) }; check(plan(&with(&[19]), false)); let n = asked.lock().unwrap().len(); unsafe { arrange(b + 12 * 40, &day(15, &[]), true) }; assert_eq!(asked.lock().unwrap().len(), n, "only the first entry decides anew");
        unsafe { arrange(b, &day(19, &[]), true) }; check(plan(&with(&[19]), true)); unsafe { arrange(b, &day(15, &[4]), false) }; check(plan(&with(&[15, 4]), false)); assert!(unsafe { *(OPEN.as_ptr().add(2) as *const i8) } == 4);
    }
}
