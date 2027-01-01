// SPDX-License-Identifier: GPL-2.0-or-later
//! What people are called on a star (31 Dec 2026): the star's word, never what somebody's own game sends. A name goes from game to game in two places: the group's list of members, which has a checksum over it and is therefore never written to,
//! and the world's record of a player (exe+2867090, 0x2AF0 bytes each), which keeps it twice: as it came at +0x760, and as it is shown at +0x6A8 and +0x73C (scoreboard, name plates). There the shown one is replaced; from the group's list
//! it is replaced only where the game takes it out to draw it (SITES). Nothing here may touch what feeds that list, our own name least of all: on 1 Jan 2027 every copy of 17 letters was changed, the host's own name flipped between two texts in its own list,
//! and whoever joined got a wrong checksum and left within a second. Who somebody is says their Xbox user number, and whose that is our own server (/local/names: `number TAB name as it came` -> `number TAB name to show`). Not known: "Guardian". Off a star nothing is touched.
use super::*;
use std::collections::{HashMap, HashSet};
use std::sync::{atomic::{AtomicBool, AtomicUsize, Ordering::Relaxed}, Mutex};
/// Are we on a star? And is the game's code or its table of players another than the one this was written for: then everybody is "Guardian".
static ON: AtomicBool = AtomicBool::new(false); static MEND: AtomicBool = AtomicBool::new(false); static STRANGE: AtomicBool = AtomicBool::new(false); static ODD: AtomicBool = AtomicBool::new(false);
/// Where the records begin, 0: there are none. And how many.
static AT: AtomicUsize = AtomicUsize::new(0); static MANY: AtomicUsize = AtomicUsize::new(0);
/// by: user number -> name to show; came: who came under which name; swap: name that came -> name to show, for a text without a number beside it; looked: texts of the last moment that are nobody's.
#[derive(Default)] struct Names { by: HashMap<u64, String>, came: Vec<(u64, String)>, swap: HashMap<String, String>, looked: HashSet<String> }
static NAMES: Mutex<Option<Names>> = Mutex::new(None);
/// Where things stand in one member of the group's list, 0xE8 bytes: the user number, the name, a second name (mostly empty). The game itself reads the number there (exe+6a0d45, c4c0b7). From +0x20 on a record has the same twice: as shown at +0x6A8, as it came at +0x760.
const NUMBER: usize = 0x48; const NAME: usize = 0x20; const SECOND: usize = 0xb4; const SHOWN: usize = 0x6a8; const CAME: usize = 0x760;
const RECORD: usize = 0x2af0; const LONG: usize = 17; const STRANGER: &str = "Guardian";
/// A user number of ours: 0009, and nothing in the next 16 bits but the mark of a made one (near.py MADE).
fn number(x: u64) -> bool { x >> 48 == 9 && matches!(x >> 32 & 0xffff, 0 | 0x4000) && x & 0xffff_ffff != 0 }
fn text(b: &[u8]) -> String { let v: Vec<u16> = b.chunks_exact(2).map(|c| u16::from_le_bytes([c[0], c[1]])).take_while(|c| *c != 0).collect(); String::from_utf16_lossy(&v) }
fn wide(s: &str) -> [u8; LONG * 2] { let mut o = [0u8; LONG * 2]; for (i, c) in s.encode_utf16().take(LONG - 1).enumerate() { o[i * 2..i * 2 + 2].copy_from_slice(&c.to_le_bytes()); } o }
impl Names {
    /// The name to show for this one who calls themself `raw`; None: as it came. Who is not known is "Guardian", only we ourselves are never a stranger here.
    fn show(&self, x: u64, raw: &str) -> Option<String> { if x == user::xuid() && !self.by.contains_key(&x) { return None } let w = self.by.get(&x).map_or(STRANGER, |s| s); (w != raw).then(|| w.to_string()) }
    /// Texts without a number beside them: only names that came from somebody and that nobody here has. Two under one text: "Guardian".
    fn work(&mut self) { let mut m: HashMap<String, String> = HashMap::new(); for (x, r) in &self.came { if r.is_empty() || self.by.values().any(|b| b == r) { continue } if let Some(w) = self.show(*x, r) { m.entry(r.clone()).and_modify(|o| if *o != w { *o = STRANGER.into() }).or_insert(w); } } self.swap = m; }
    /// Is this text already judged: somebody's name here, one that came, or looked for a moment ago?
    fn judged(&self, raw: &str) -> bool { self.by.values().any(|b| b == raw) || self.came.iter().any(|(_, r)| r == raw) || self.looked.contains(raw) }
}
#[cfg(not(test))] fn base() -> usize { unsafe { GetModuleHandleW(std::ptr::null()) as usize } }
#[cfg(not(test))] unsafe fn bodies() -> Vec<[u8; 0xe8]> { party::bodies() }
#[cfg(test)] use tests::{base, bodies};
/// The table of players: where the records begin and how many there are. None: there is no table yet, or it is another one than expected (said once); then nothing is followed and nothing written.
unsafe fn table(b: usize) -> Option<(usize, usize)> {
    let (mut p, mut h) = ([0u8; 8], [0u8; 0x20]); let q = |h: &[u8], i: usize| usize::from_le_bytes(h[i..i + 8].try_into().unwrap());
    let t = if scan::copy(b + 0x2867090, &mut p) { q(&p, 0) } else { 0 }; let d = if t >= 0x10000 && scan::copy(t, &mut h) { q(&h, 8) } else { 0 }; if d < 0x10000 { AT.store(0, Relaxed); return None }
    let (size, n) = (q(&h, 16), q(&h, 24) & 0xffff_ffff); let odd = STRANGE.load(Relaxed) || size != RECORD || n > 64; MANY.store(if odd { 0 } else { n }, Relaxed); AT.store(d, Relaxed);
    if odd != ODD.swap(odd, Relaxed) && odd { l!("CALLED the game keeps its players in another way than expected ({n} of {size:#x} bytes): on a star everybody is called {STRANGER}"); } (!odd).then_some((d, n))
}
/// The records in use: where each is.
unsafe fn records(b: usize) -> Vec<usize> { let Some((d, n)) = table(b) else { return vec![] }; (0..n).map(|i| d + i * RECORD).filter(|a| { let mut s = [0u8; 2]; scan::copy(*a, &mut s) && s != [0, 0] }).collect() }
/// Whose record this is: the number that came with the name, else the one beside the shown name, else the one the name plates take. 0: none of ours.
unsafe fn whose(r: usize) -> u64 { [CAME + NUMBER - NAME, SHOWN + NUMBER - NAME, 0x638].iter().filter_map(|a| at(r + a)).next().unwrap_or(0) }
/// The user number standing there, if one does.
unsafe fn at(a: usize) -> Option<u64> { let mut x = [0u8; 8]; (scan::copy(a, &mut x) && number(u64::from_le_bytes(x))).then(|| u64::from_le_bytes(x)) }
/// A record: whose, the name as it came, the two that are shown.
unsafe fn read(r: usize) -> Option<(u64, String, [String; 2])> {
    let (mut a, mut c, mut d) = ([0u8; LONG * 2], [0u8; LONG * 2], [0u8; LONG * 2]); if !(scan::copy(r + 0x760, &mut a) && scan::copy(r + 0x6a8, &mut c) && scan::copy(r + 0x73c, &mut d)) { return None }
    Some((whose(r), text(&a), [text(&c), text(&d)]))
}
/// Puts the name to show into a record, on whatever thread: the same few bytes again and again, and only if they are others.
unsafe fn mend(r: usize) {
    if !ON.load(Relaxed) || !MEND.load(Relaxed) { return } let Some((x, raw, now)) = read(r) else { return }; if raw.is_empty() && now[0].is_empty() && now[1].is_empty() { return } let g = NAMES.lock().unwrap(); let Some(n) = g.as_ref() else { return }; let w = n.show(x, &raw).unwrap_or(raw); let v = wide(&w); drop(g);
    if now[0] != w { std::ptr::copy_nonoverlapping(v.as_ptr(), (r + 0x6a8) as *mut u8, v.len()); } if !now[1].is_empty() && now[1] != w { std::ptr::copy_nonoverlapping(v.as_ptr(), (r + 0x73c) as *mut u8, v.len()); }
}
static TAKEN: AtomicUsize = AtomicUsize::new(0);
/// exe+90F640: what is known about a player goes into their record.
unsafe extern "system" fn taken(i: u32, from: P, first: u8) {
    let f: unsafe extern "system" fn(u32, P, u8) = std::mem::transmute(TAKEN.load(Relaxed)); f(i, from, first); if let Some((d, n)) = table(base()) { let i = (i & 0xffff) as usize; if i < n { mend(d + RECORD * i); } }
}
fn owner(b: &[u8; 0xe8]) -> Option<u64> { Some(u64::from_le_bytes(b[NUMBER..NUMBER + 8].try_into().unwrap())).filter(|x| number(*x)) }
static COPY: AtomicUsize = AtomicUsize::new(0);
/// The places where the game copies a name to draw it (exe+207140, a text of at most n - 1 letters): out of a record, for the scoreboard and whoever else asks (914250) and for the name plates; for the list of players (its own copy of the group's list, and what goes into the row);
/// and for four texts of the page over the game. NEVER: 96c667 and 988d5f (our own name on its way into the group's list), c4b286 to c4c79d (what the console is told).
const SITES: [usize; 10] = [0x914275, 0x50f485, 0x6a0ce8, 0x69f91a, 0x9b3228, 0xa2d594, 0xa2d5e7, 0xa2de5c, 0xabe428, 0xb3ac7d];
/// In the place of exe+207140, there only. A name out of a record is known by where it stands, however long the other place is; one out of the group's list by the number beside it; else by its text. What is replaced is never written first: nothing of it may stay behind the end.
unsafe extern "system" fn copied(to: *mut u16, from: *const u16, n: i32) -> *mut u16 {
    let most = (n as isize - 1).max(0) as usize; let mut raw = Vec::with_capacity(most.min(64)); while raw.len() < most { let c = *from.add(raw.len()); if c == 0 { break } raw.push(c); }
    let v = if raw.is_empty() || !ON.load(Relaxed) { None } else { instead_of(from as usize, &String::from_utf16_lossy(&raw)) }.map_or(raw, |w| w.encode_utf16().take(most.min(LONG - 1)).collect());
    std::ptr::copy_nonoverlapping(v.as_ptr(), to, v.len()); if v.len() < most { *to.add(v.len()) = 0; } *to.offset(n as isize - 1) = 0; to
}
/// The name to show for the text `raw` that stands at `a`; None: as it is.
unsafe fn instead_of(a: usize, raw: &str) -> Option<String> {
    let d = AT.load(Relaxed); let off = a.wrapping_sub(d); if d != 0 && off < 64 * RECORD && [SHOWN, SHOWN + SECOND - NAME, CAME, CAME + SECOND - NAME].contains(&(off % RECORD)) {
        let r = off / RECORD; return if r < MANY.load(Relaxed) { named(whose(d + r * RECORD), raw) } else { Some(STRANGER.into()) } }
    if let Some(x) = at(a + NUMBER - NAME).or_else(|| at(a.wrapping_sub(SECOND - NUMBER))) { named(x, raw) } else { alone(raw) }
}
fn named(x: u64, raw: &str) -> Option<String> { match NAMES.lock().unwrap().as_ref() { Some(n) => n.show(x, raw), None => Some(STRANGER.into()) } }
/// A text without a number: whoever came in since the last look is looked for once.
unsafe fn alone(raw: &str) -> Option<String> {
    { let g = NAMES.lock().unwrap(); let n = g.as_ref()?; if n.judged(raw) { return n.swap.get(raw).cloned() } } let l = seen(base()); let mut g = NAMES.lock().unwrap(); let n = g.as_mut()?;
    if l.iter().any(|(_, r)| r == raw) { n.came = l; n.work(); } else { n.looked.insert(raw.into()); } n.swap.get(raw).cloned()
}
/// The answer of our server: `me TAB name` (nothing: our own), `star`, `number TAB name`.
fn answer(t: &str) -> (Option<String>, Option<HashMap<u64, String>>) {
    let (mut me, mut on, mut m) = (None, false, HashMap::new()); for l in t.lines() { let mut w = l.split('\t'); match (w.next().unwrap_or(""), w.next()) { ("star", _) => on = true, ("me", Some(n)) if !n.is_empty() => me = Some(n.chars().take(15).collect()), (x, Some(n)) => if let Ok(x) = x.parse::<u64>() { m.insert(x, user::coded(n)); }, _ => {} } } (me, on.then_some(m))
}
/// What is seen of everybody: out of the records first, and out of the group's list.
unsafe fn seen(b: usize) -> Vec<(u64, String)> {
    let mut o: Vec<(u64, String)> = vec![]; for r in records(b) { if let Some((x, raw, _)) = read(r) { o.push((x, raw)); } } for p in bodies() { o.push((owner(&p).unwrap_or(0), text(&p[0x20..0x20 + LONG * 2]))); }
    let mut k = HashSet::new(); o.retain(|z| !z.1.is_empty() && k.insert(z.clone())); o
}
/// D1_CALLED=log (tests): where in a record and in the group's list a user number stands, once for each.
unsafe fn places(b: usize) {
    static SAID: Mutex<Vec<(u64, usize)>> = Mutex::new(Vec::new()); let find = |m: &[u8]| (0..m.len() - 7).step_by(4).filter(|i| number(u64::from_le_bytes(m[*i..*i + 8].try_into().unwrap()))).map(|i| format!("+{i:x} {:x}", u64::from_le_bytes(m[i..i + 8].try_into().unwrap()))).collect::<Vec<_>>().join(", ");
    let mut say = |k: (u64, usize), t: String| { let mut s = SAID.lock().unwrap(); if !s.contains(&k) && s.len() < 60 { s.push(k); drop(s); l!("CALLED {t}"); } };
    for r in records(b) { let mut m = vec![0u8; RECORD]; if scan::copy(r, &mut m) { let raw = text(&m[0x760..0x782]); if !raw.is_empty() { say((whose(r), 1), format!("record: {raw} [{}] {} {}", find(&m), text(&m[0x6a8..0x6ca]), text(&m[0x73c..0x75e]))); } } }
    for p in bodies() { say((owner(&p).unwrap_or(0), 2), format!("group: {} [{}] {}", text(&p[0x20..0x42]), find(&p), text(&p[0xb4..0xd6]))); }
}
fn watch() {
    let log = wanted(env("D1_CALLED").as_deref())[2];
    let b = unsafe { GetModuleHandleW(std::ptr::null()) } as usize; let (mut told, mut again, mut said) = (String::new(), 0u32, String::new());
    loop {
        std::thread::sleep(std::time::Duration::from_millis(200)); let l = unsafe { seen(b) }; let mut k = HashSet::new(); let mut v: Vec<String> = l.iter().filter(|(x, _)| number(*x) && k.insert(*x)).map(|(x, r)| format!("{x}\t{}", user::plain(r))).collect(); v.sort(); let t = v.join("\n");
        if t != told || again == 0 {      // somebody new, and every second: the star's owner may have said something
            let Ok((200, _, _, r)) = xhr::exchange("POST", "http://local/local/names", &[], t.as_bytes()) else { continue }; let (me, m) = answer(&String::from_utf8_lossy(&r)); told = t; again = 5; user::called(me);
            let mut g = NAMES.lock().unwrap(); ON.store(m.is_some(), Relaxed); let mut n = Names { by: m.unwrap_or_default(), came: l, ..Default::default() }; if ON.load(Relaxed) { n.work(); }
            let k = if ON.load(Relaxed) { let mut k: Vec<String> = n.came.iter().filter_map(|(x, r)| n.show(*x, r).map(|w| format!("{x:x} is shown as {}", user::plain(&w)))).collect(); k.sort(); format!("on a star, {} seen, {}", n.came.len(), if k.is_empty() { "all as they came".into() } else { k.join(", ") }) } else { "no star".into() }; *g = Some(n); drop(g); if k != said { l!("CALLED {k}"); said = k; }
        } else { again -= 1; }
        if log { unsafe { places(b); } } if ON.load(Relaxed) && MEND.load(Relaxed) { unsafe { for r in records(b) { mend(r); } } }
    }
}
/// exe+914257, 91425D to 914275: the name out of the record of number cx, 0x2AF0 bytes each, at +0x6A8. If this is there, the places above are those of this game.
const GETS: [(usize, &[u8]); 2] = [(0x914250, &[0x48, 0x8b, 5]), (0x91425d, &[0x48, 0x8b, 0x50, 8, 0x4c, 0x69, 0xc9, 0xf0, 0x2a, 0, 0, 0x48, 0x81, 0xc2, 0xa8, 6, 0, 0])];
unsafe fn same(b: usize) -> bool { GETS.iter().all(|(a, c)| std::slice::from_raw_parts((b + a) as *const u8, c.len()) == *c) && 0x914257 + *((b + 0x914253) as *const i32) as usize == 0x2867090 }
/// D1_CALLED: `0` nothing at all; for tests `taken` (the records) or `copier` (the texts on their way to be drawn) alone, and `log` with or without them. -> taken, copier, log.
fn wanted(e: Option<&str>) -> [bool; 3] { let v: Vec<&str> = e.unwrap_or("").split(',').map(str::trim).collect(); let (t, c) = (v.contains(&"taken"), v.contains(&"copier")); let all = !t && !c && !v.contains(&"0"); [t || all, c || all, v.contains(&"log")] }
pub unsafe fn install() {
    let e = env("D1_CALLED"); if e.as_deref() == Some("0") { return } let [t, c, _] = wanted(e.as_deref()); let b = base(); let s = same(b); STRANGE.store(!s, Relaxed); MEND.store(t, Relaxed);
    let a = if t { [0x9115fd, 0x9161f2, 0xc67e50].iter().filter(|p| party::instead(b, **p, 0x90f640, &TAKEN, taken as *const () as usize)).count() } else { 3 };
    let n = if c { SITES.iter().filter(|p| party::instead(b, **p, 0x207140, &COPY, copied as *const () as usize)).count() } else { SITES.len() };
    if s && a == 3 && n == SITES.len() { l!("CALLED ready{}", match (t, c) { (true, true) => "", (true, _) => ", records only", _ => ", texts only" }); } else { l!("CALLED unexpected game code: records {s}, {a} of 3 ways in, {n} of {} texts. On a star not every name may be the star's", SITES.len()); } std::thread::spawn(watch);
}
#[cfg(test)] mod tests { use super::*; use std::sync::{MutexGuard, OnceLock};
    // The game's memory, made here: its table of players and the group's list. One test at a time: there is one star.
    static TURN: Mutex<()> = Mutex::new(()); static THEIRS: Mutex<Vec<[u8; 0xe8]>> = Mutex::new(Vec::new()); static BASE: OnceLock<usize> = OnceLock::new(); const ROWS: usize = 70;
    pub fn base() -> usize { *BASE.get_or_init(|| Box::leak(vec![0u8; 0x2868000].into_boxed_slice()).as_mut_ptr() as usize) } pub unsafe fn bodies() -> Vec<[u8; 0xe8]> { THEIRS.lock().unwrap().clone() }
    const MAL: u64 = 0x9_0000_0000_000b; const MAX: u64 = 0x9_0000_0000_0008; const ODD_ONE: u64 = 0x9_0001_0000_000c; const BAD: &str = "very bad words";
    struct Game { table: usize, rows: usize, _turn: MutexGuard<'static, ()> }
    impl Game {
        fn new(by: &[(u64, &str)]) -> Game { let turn = TURN.lock().unwrap_or_else(|e| e.into_inner()); let rows = Box::leak(vec![0u8; RECORD * ROWS].into_boxed_slice()).as_mut_ptr() as usize; let table = Box::leak(Box::new([0usize, rows, RECORD, 12])).as_ptr() as usize; unsafe { *((base() + 0x2867090) as *mut usize) = table; } THEIRS.lock().unwrap().clear(); STRANGE.store(false, Relaxed);
            *NAMES.lock().unwrap() = Some(Names { by: by.iter().map(|(x, s)| (*x, s.to_string())).collect(), ..Default::default() }); ON.store(true, Relaxed); MEND.store(true, Relaxed); unsafe { table_now(); } Game { table, rows, _turn: turn } }
        fn put(&self, i: usize, at: usize, b: &[u8]) { unsafe { std::ptr::copy_nonoverlapping(b.as_ptr(), (self.rows + i * RECORD + at) as *mut u8, b.len()); } }
        fn row(&self, i: usize, x: u64, raw: &str) { self.put(i, 0, &[1, 0]); for a in [0x638, 0x6d0, 0x788] { self.put(i, a, &x.to_le_bytes()); } for a in [0x760, 0x6a8, 0x73c] { self.put(i, a, &wide(raw)); } }
        fn shown(&self, i: usize) -> [String; 2] { [0x6a8, 0x73c].map(|a| text(unsafe { std::slice::from_raw_parts((self.rows + i * RECORD + a) as *const u8, LONG * 2) })) }
        /// As exe+914250 does it for the scoreboard.
        fn gets(&self, i: usize, n: usize) -> String { let mut o = vec![7u16; n]; unsafe { copied(o.as_mut_ptr(), (self.rows + i * RECORD + 0x6a8) as *const u16, n as i32); } text(&o.iter().flat_map(|c| c.to_le_bytes()).collect::<Vec<_>>()) }
        fn header(&self, i: usize, v: usize) { unsafe { *((self.table + i * 8) as *mut usize) = v; table_now(); } }
    }
    impl Drop for Game { fn drop(&mut self) { ON.store(false, Relaxed); AT.store(0, Relaxed); *NAMES.lock().unwrap() = None; unsafe { *((base() + 0x2867090) as *mut usize) = 0; } } }
    unsafe fn table_now() { table(base()); }
    /// As the real game has it (flight of 1 Jan 2027, "group: Guardian1111 [+48 900007ee1d6d8]"): at +4 the machine's own number, which is none of ours.
    fn member(x: u64, n: &str) -> [u8; 0xe8] { let mut b = [0u8; 0xe8]; b[4..12].copy_from_slice(&0xd100_0008_0000_0001u64.to_le_bytes()); b[0x48..0x50].copy_from_slice(&x.to_le_bytes()); b[0x20..0x42].copy_from_slice(&wide(n)); b }
    fn out_of(b: &[u8], at: usize) -> String { let mut o = [7u16; LONG]; unsafe { copied(o.as_mut_ptr(), b.as_ptr().add(at) as *const u16, LONG as i32); } String::from_utf16_lossy(&o[..o.iter().position(|c| *c == 0).unwrap()]) }
    fn listed(b: &[u8; 0xe8]) -> String { out_of(b, 0x20) }
    #[test] fn a_member_as_the_game_has_it() { let _g = Game::new(STAR); let mut b = member(MAL, BAD); b[0xb4..0xd6].copy_from_slice(&wide(BAD)); assert_eq!(owner(&b), Some(MAL)); let was = b; assert_eq!((out_of(&b, 0x20), out_of(&b, 0xb4)), ("Guardian0011".into(), "Guardian0011".into())); assert_eq!(b, was, "the list itself is never written to"); }
    #[test] fn nobody_is_a_stranger_to_themselves() { let g = Game::new(&[]); let me = user::xuid(); let mine = member(me, "Guardian1111"); THEIRS.lock().unwrap().push(mine); let l = unsafe { seen(base()) }; assert_eq!(l, [(me, "Guardian1111".into())]); { let mut n = NAMES.lock().unwrap(); let n = n.as_mut().unwrap(); n.came = l; n.work(); assert!(n.swap.is_empty()); }
        assert_eq!(listed(&mine), "Guardian1111"); let mut b = [0u8; 0x80]; b[0x40..0x62].copy_from_slice(&wide("Guardian1111")); assert_eq!(out_of(&b, 0x40), "Guardian1111"); g.row(1, me, "Guardian1111"); unsafe { mend(g.rows + RECORD); } assert_eq!((g.shown(1), g.gets(1, 17)), (["Guardian1111".into(), "Guardian1111".into()], "Guardian1111".into())); }
    /// The checksum goes over all 34 bytes of a name: what is longer must not leave its end behind.
    #[test] fn nothing_stays_behind_a_shorter_name() { let _g = Game::new(&[]); let b = member(MAL, "Guardian1111"); let mut o = [0u16; LONG]; unsafe { copied(o.as_mut_ptr(), b.as_ptr().add(0x20) as *const u16, LONG as i32); } let o: Vec<u8> = o.iter().flat_map(|c| c.to_le_bytes()).collect(); assert_eq!(o, wide(STRANGER)); }
    /// Of a record only the two shown names change, never what came.
    #[test] fn only_the_shown_names_of_a_record_change() { let g = Game::new(STAR); g.row(1, MAL, BAD); let all = || unsafe { std::slice::from_raw_parts((g.rows + RECORD) as *const u8, RECORD).to_vec() }; let was = all(); unsafe { mend(g.rows + RECORD); } let now = all(); let v: Vec<usize> = (0..RECORD).filter(|i| was[*i] != now[*i]).collect(); assert!(!v.is_empty() && v.iter().all(|i| (0x6a8..0x6ca).contains(i) || (0x73c..0x75e).contains(i))); }
    #[test] fn the_number_beside_the_name_counts_first() { let g = Game::new(STAR); g.row(1, MAL, BAD); g.put(1, 0x638, &[0; 8]); assert_eq!(g.gets(1, 17), "Guardian0011"); g.put(1, 0x638, &MAX.to_le_bytes()); assert_eq!(g.gets(1, 17), "Guardian0011"); }
    /// All of the game's own code that brings a name into the group's list, or to the console: none of it is ever ours. And every place of ours is a copy of a text, in the real program if it is here.
    #[test] fn nothing_on_the_way_into_the_list() {
        const LIST: [(usize, usize); 9] = [(0x96c5b0, 0x96c687), (0x988ca0, 0x988f29), (0x98db40, 0x98dbf0), (0xc0d560, 0xc0d82d), (0xc0fa70, 0xc10000), (0xc18000, 0xc31000), (0xc4b1e0, 0xc4c7ea), (0xcc5df0, 0xcc6200), (0x207140, 0x20718d)];
        for p in SITES { assert!(!LIST.iter().any(|(a, z)| (*a..*z).contains(&p)), "{p:#x}"); }
        let Ok(f) = std::fs::read(concat!(env!("CARGO_MANIFEST_DIR"), "/../run/tiger_release_final.exe")) else { return }; let u = |a: usize| u32::from_le_bytes(f[a..a + 4].try_into().unwrap()) as usize; let h = u(0x3c); let t = h + 24 + (u(h + 20) & 0xffff); let (va, raw) = (u(t + 12), u(t + 20));
        for p in SITES { let o = p - va + raw; assert!(matches!(f[o], 0xe8 | 0xe9) && (p as i64 + 5 + u(o + 1) as u32 as i32 as i64) == 0x207140, "{p:#x}"); }
    }
    #[test] fn the_switch() { for (e, w) in [(None, [true, true, false]), (Some("1"), [true, true, false]), (Some("log"), [true, true, true]), (Some("taken"), [true, false, false]), (Some("copier,log"), [false, true, true]), (Some("taken,copier"), [true, true, false]), (Some("0"), [false; 3])] { assert_eq!(wanted(e), w); } }
    const STAR: &[(u64, &str)] = &[(MAL, "Guardian0011"), (MAX, "Max")];
    #[test] fn who_has_just_come_is_never_shown_raw() { let g = Game::new(STAR); g.row(0, MAX, "Max"); let b = member(MAL, BAD); assert_eq!((out_of(&b, 0x20), listed(&b)), ("Guardian0011".into(), "Guardian0011".into())); assert_eq!((g.gets(0, 17), listed(&member(MAX, "Max"))), ("Max".into(), "Max".into())); }
    #[test] fn a_number_that_is_none_is_a_stranger() { let g = Game::new(STAR); g.row(1, ODD_ONE, BAD); g.row(2, 0, BAD); g.row(3, 0xdeadbeef, BAD); for i in 1..4 { assert_eq!(g.gets(i, 17), STRANGER); unsafe { mend(g.rows + i * RECORD); } assert_eq!(g.shown(i), [STRANGER; 2]); } for x in [ODD_ONE, 0] { assert_eq!(listed(&member(x, BAD)), STRANGER); } }
    #[test] fn nothing_where_it_came_from_and_still_something_to_show() { let g = Game::new(STAR); g.row(3, MAL, BAD); g.put(3, 0x760, &[0; 34]); unsafe { mend(g.rows + 3 * RECORD); } assert_eq!(g.shown(3), ["Guardian0011"; 2]); }
    #[test] fn whoever_asks_the_record_for_64_or_256_letters() { let g = Game::new(STAR); g.row(1, MAL, BAD); for n in [17, 64, 256] { assert_eq!(g.gets(1, n), "Guardian0011"); } assert_eq!(g.gets(1, 5), "Guar"); }
    #[test] fn a_text_without_a_number_beside_it() { let g = Game::new(STAR); let mut b = [0u8; 0x80]; b[0x40..0x62].copy_from_slice(&wide(BAD)); assert_eq!(out_of(&b, 0x40), BAD); NAMES.lock().unwrap().as_mut().unwrap().looked.clear(); THEIRS.lock().unwrap().push(member(MAL, BAD)); assert_eq!(out_of(&b, 0x40), "Guardian0011"); g.row(1, ODD_ONE, "other words"); b[0x40..0x62].copy_from_slice(&wide("other words")); assert_eq!(out_of(&b, 0x40), STRANGER); }
    #[test] fn records_of_another_size_or_number() { for (i, v) in [(2, 0x2b00), (2, 0), (3, 65)] { let g = Game::new(STAR); g.row(1, MAL, BAD); g.header(i, v); unsafe { assert!(records(base()).is_empty()); extern "system" fn none(_: u32, _: P, _: u8) {} TAKEN.store(none as *const () as usize, Relaxed); taken(1, std::ptr::null_mut(), 0); } assert_eq!(g.shown(1), [BAD; 2], "nothing is written"); assert_eq!((g.gets(1, 17), g.gets(1, 64)), (STRANGER.into(), STRANGER.into())); assert!(ODD.load(Relaxed)); } }
    #[test] fn a_player_beyond_the_table() { let g = Game::new(STAR); g.row(12, MAL, BAD); extern "system" fn none(_: u32, _: P, _: u8) {} TAKEN.store(none as *const () as usize, Relaxed); unsafe { taken(12, std::ptr::null_mut(), 0); } assert_eq!(g.shown(12), [BAD; 2]); assert_eq!(g.gets(12, 17), STRANGER); }
    #[test] fn no_table() { let g = Game::new(STAR); for p in [0usize, 0x20, 0x7fff_ffff_0000] { unsafe { *((base() + 0x2867090) as *mut usize) = p; assert!(table(base()).is_none()); extern "system" fn none(_: u32, _: P, _: u8) {} TAKEN.store(none as *const () as usize, Relaxed); taken(1, std::ptr::null_mut(), 0); } } g.header(1, 0); unsafe { *((base() + 0x2867090) as *mut usize) = g.table; assert!(table(base()).is_none()); } }
    #[test] fn off_a_star_nothing_is_touched() { let g = Game::new(STAR); ON.store(false, Relaxed); g.row(1, MAL, BAD); unsafe { mend(g.rows + RECORD); } assert_eq!((g.gets(1, 17), g.shown(1)), (BAD.into(), [BAD.into(), BAD.into()])); }
    fn names(by: &[(u64, &str)], came: &[(u64, &str)]) -> Names { let mut n = Names { by: by.iter().map(|(x, s)| (*x, s.to_string())).collect(), came: came.iter().map(|(x, s)| (*x, s.to_string())).collect(), ..Default::default() }; n.work(); n }
    #[test] fn a_liar_is_shown_as_the_star_says() { let n = names(&[(1, "Guardian4821"), (2, "Max")], &[(1, "bad words"), (2, "Max"), (3, "nobody knows")]);
        assert_eq!((n.show(1, "bad words").as_deref(), n.show(2, "Max"), n.show(3, "nobody knows").as_deref()), (Some("Guardian4821"), None, Some("Guardian"))); assert_eq!(n.swap.get("bad words").map(|s| &s[..]), Some("Guardian4821")); assert_eq!(n.swap.len(), 2); }
    #[test] fn two_under_one_text() { let n = names(&[(1, "Guardian4821"), (2, "Guardian0007")], &[(1, "bad words"), (2, "bad words")]); assert_eq!(n.swap.get("bad words").map(|s| &s[..]), Some("Guardian")); }
    #[test] fn who_takes_the_owners_name_does_not_take_it_from_them() { let n = names(&[(1, "Guardian4821"), (2, "Max")], &[(1, "Max"), (2, "Max")]); assert_eq!((n.show(1, "Max").as_deref(), n.show(2, "Max")), (Some("Guardian4821"), None)); assert!(n.swap.is_empty()); }
    #[test] fn the_answer() { let (me, m) = answer("me\tGuardian0007\nstar\n2533274790395905\tMax\nx\ty\n"); assert_eq!(me.as_deref(), Some("Guardian0007")); assert_eq!(m.unwrap().len(), 1); assert_eq!(answer("me\t\n"), (None, None)); assert!(answer("me\t\nstar\n").1.is_some()); }
    #[test] fn copies_as_the_game_did() { let _g = TURN.lock().unwrap_or_else(|e| e.into_inner()); let s: Vec<u16> = "Guardian\0".encode_utf16().collect(); let mut o = [7u16; 6]; unsafe { copied(o.as_mut_ptr(), s.as_ptr(), 6); } assert_eq!(String::from_utf16_lossy(&o[..5]), "Guard"); assert_eq!(o[5], 0); let mut o = [7u16; 12]; unsafe { copied(o.as_mut_ptr(), s.as_ptr(), 12); } assert_eq!((o[8], o[9], o[11]), (0, 7, 0)); }
    #[test] fn numbers() { assert!(number(0x0009_0000_1234_5678) && number(0x0009_4000_0000_0007) && !number(0x0009_0000_0000_0000) && !number(0xd100_0000_0000_0001)); assert_eq!(owner(&member(0x0009_0000_1234_5678, "Max")), Some(0x0009_0000_1234_5678)); assert_eq!(owner(&[0; 0xe8]), None); assert_eq!(text(&wide("Max")), "Max"); }
}
