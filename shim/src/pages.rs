// SPDX-License-Identifier: GPL-2.0-or-later
//! Our own pages inside the game's menu, in the place of windows behind F keys: "Screen & Keys" on the game's settings page (its button SCREEN BOUNDS, of no use on a PC) and the loadouts, D-pad up on the character screen.
//! Which of its pages the game shows is told by the texts it lays out (prompts.rs calls `heard`). While one of ours is open the game gets no input, and a panel of ours is laid over its picture just before it is shown
//! (vk.rs present). The letters are the game's own font, taken out of its font cache. All places in 1920 x 1080, like the game's cursor.
use super::*; use std::sync::{Mutex, atomic::{AtomicBool, AtomicU64}}; use input::Pad;
const NONE: u32 = 0; const CHARACTER: u32 = 1; const SETTINGS: u32 = 2; const LAUNCH: u32 = 3; const DIRECTOR: u32 = 4; const ARRIVED: u32 = 5; const ROSTER: u32 = 6; const OPTIONS: u32 = 7; static AT: AtomicU32 = AtomicU32::new(NONE); static DEEPER: AtomicBool = AtomicBool::new(false); static INSIDE: AtomicBool = AtomicBool::new(false); static OPEN: AtomicU32 = AtomicU32::new(0);
pub fn open() -> bool { OPEN.load(Relaxed) != 0 }
/// Does our page hide the game's now? Between the click and its first picture pass some tenths of a second, on a small PC a whole one: until then our buttons on the game's page stay (30 Dec 2026).
static COVERED: AtomicBool = AtomicBool::new(false); fn covered() -> bool { open() && COVERED.load(Relaxed) }
/// The game's character page itself, where Up opens the Enclave (controls.rs LOADOUTS).
pub fn character() -> bool { !open() && AT.load(Relaxed) == CHARACTER && !DEEPER.load(Relaxed) }
/// CONNECT WITH A STAR, with D1_PARTY=1: tab 5, and the line in orbit.
#[path = "friends.rs"] pub mod friends;
/// Tab 7: every match added up.
#[path = "stats.rs"] mod stats; #[path = "hint.rs"] mod hint; #[path = "message.rs"] mod message;
// ---- what the game writes ----
/// How far each of these is written; the letters come two or three times, the last time as the glyph's number (letter - 0x1e).
const WORDS: [(&[u8], u32); 22] = [(b"SCREEN BOUNDS", SETTINGS), (b"SUBCLASS", CHARACTER), (b"Invoke the Director", DIRECTOR), (b"Return to Vendor", DIRECTOR), (b"SEARCHING IN", ARRIVED), (b"ELIMINATION", LAUNCH), (b"SKIRMISH", LAUNCH), (b"TRIALS OF OSIRIS", LAUNCH), (b"CONTROL", LAUNCH), (b"CLASH", LAUNCH), (b"SALVAGE", LAUNCH), (b"DOUBLES", LAUNCH), (b"SUPREMACY", LAUNCH), (b"RIFT", LAUNCH), (b"MAYHEM", LAUNCH), (b"ZONE CONTROL", LAUNCH), (b"INFERNO", LAUNCH), (b"IRON BANNER", LAUNCH), (b"RUMBLE", LAUNCH), (b"GAME OPTIONS", OPTIONS), (b"Snap Party App", ROSTER), (b"TOWER", DIRECTOR)];
/// The launch screen (orbit with a destination): on its way in it writes "SEARCHING IN", then the mode's name. It stays the launch screen until the director or a menu opens.
static ORBIT: AtomicU32 = AtomicU32::new(0); static FAR: [AtomicU32; 22] = [const { AtomicU32::new(0) }; 22]; const INSTEAD: &[u8] = b"SCREEN & VIEW";
/// The hint of the game's button under our two on the roster gets other words of the same length. It is laid out while the page opens, right after another hint's "Select".
/// Every letter is asked for in font 1 first, then in the text's own (the third time it is a glyph's number, from the other table): only font 1 counts on.
const HINT: [(&[u8], &[u8], usize); 2] = [(b"SelectSNAP PARTY APP", b"SelectSTAR AND BOTS ", 8), (b"This option snaps the Xbox One party app on the side of your screen.", b"This option sets up your star, the people on it, and your bots.     ", 14)]; static AH: [AtomicU32; 2] = [const { AtomicU32::new(0) }; 2];
pub fn hint(c: u32, font: u16) -> Option<u32> {
    let c = c & 0xffff; let mut r = None;
    for (k, (old, new, from)) in HINT.iter().enumerate() { let mut n = AH[k].load(Relaxed) as usize; let is = |i: usize| old.get(i).is_some_and(|x| *x as u32 == c);
        if font == 1 { while n > 0 && !is(n) { n = (0..n).rev().find(|m| old[..*m] == old[n - m..n]).unwrap_or(0); } if is(n) { n += 1; } AH[k].store(n as u32, Relaxed); }
        if n >= *from && is(n - 1) { r = Some(new[n - 1] as u32); } }
    r
}
#[cfg(test)] #[test] fn the_hint_gets_other_words() {
    for (k, (old, new, from)) in HINT.iter().enumerate() { assert_eq!(old.len(), new.len()); assert_eq!(old[..*from - 1], new[..*from - 1]); let text = [b"SeSelect".as_slice(), old].concat(); let got: Vec<u8> = text.iter().map(|c| { let x = hint(*c as u32, 1); assert_eq!(hint(*c as u32, 5), x); x.map_or(*c, |x| x as u8) }).collect(); assert_eq!(&got[8..], *new, "{k}"); }
    assert!(b"SelectSNIPER".iter().filter(|c| hint(**c as u32, 1).is_some()).count() <= 1);
}
/// Text into Windows' clipboard.
fn copy(t: &str) -> bool {
    #[link(name = "user32")] extern "system" { fn OpenClipboard(w: usize) -> i32; fn EmptyClipboard() -> i32; fn SetClipboardData(f: u32, h: usize) -> usize; fn CloseClipboard() -> i32; }
    #[link(name = "kernel32")] extern "system" { fn GlobalAlloc(f: u32, n: usize) -> usize; fn GlobalLock(h: usize) -> *mut u16; fn GlobalUnlock(h: usize) -> i32; fn GlobalFree(h: usize) -> usize; }
    let w: Vec<u16> = t.encode_utf16().chain([0]).collect();
    unsafe { let h = GlobalAlloc(2, w.len() * 2); if h == 0 { return false } let p = GlobalLock(h); if p.is_null() { GlobalFree(h); return false } std::ptr::copy_nonoverlapping(w.as_ptr(), p, w.len()); GlobalUnlock(h);
        if OpenClipboard(0) == 0 { GlobalFree(h); return false } EmptyClipboard(); let ok = SetClipboardData(13, h) != 0; CloseClipboard(); if !ok { GlobalFree(h); } ok }
}
/// In a window station of its own, which has its own clipboard: the user's stays as it is.
#[cfg(test)] #[test] fn copies_text() {
    #[link(name = "user32")] extern "system" { fn CreateWindowStationW(n: usize, f: u32, a: u32, s: usize) -> usize; fn SetProcessWindowStation(h: usize) -> i32; fn OpenClipboard(w: usize) -> i32; fn GetClipboardData(f: u32) -> usize; fn CloseClipboard() -> i32; }
    #[link(name = "kernel32")] extern "system" { fn GlobalLock(h: usize) -> *const u16; fn GlobalUnlock(h: usize) -> i32; }
    unsafe { let h = CreateWindowStationW(0, 0, 0x37f, 0); assert!(h != 0 && SetProcessWindowStation(h) != 0, "no window station of its own"); let t = "a.example:1 AB-CD"; assert!(copy(t)); assert!(OpenClipboard(0) != 0);
        let d = GetClipboardData(13); let p = GlobalLock(d); assert!(!p.is_null()); let n = (0..).take_while(|i| *p.add(*i) != 0).count(); let got = String::from_utf16_lossy(std::slice::from_raw_parts(p, n)); GlobalUnlock(d); CloseClipboard(); assert_eq!(got, t);
        assert!(copy("Ðrïp★ ДЕН\nmore")); assert_eq!(pasted(), "Ðrïp★ ДЕН"); assert!(may(0, 'Ð') && may(0, '★') && !may(0, 'Д') && may(1, 'Д') && !may(1, '\n') && !may(0, '@') && !may(1, '\u{202e}')); }
    // a gamertag: one byte a letter, there and back; every sign offered fits
    assert!(PICK.chars().all(|c| may(0, c)));
    let c = user::coded("•Søul™ Tø★"); assert!(c.chars().all(|x| (x as u32) < 256)); assert_eq!(c.chars().map(|x| char::from_u32(user::sign(x as u32).unwrap_or(x as u32)).unwrap()).collect::<String>(), "•Søul™ Tø★");
}
/// Which of the copy buttons was used last (1 on; 0 none).
static COPIED: AtomicU32 = AtomicU32::new(0);
fn invite() -> Vec<(String, String)> { std::fs::read_to_string(worn_file("invite.txt")).unwrap_or_default().lines().filter_map(|l| l.split_once('\t')).map(|(a, b)| (a.to_string(), b.trim().to_string())).collect() }
/// Font and character map of the character page's headings: ours are written in it. (The settings page's lighter one gives empty letters this way.)
static FONT: AtomicU64 = AtomicU64::new(0);
/// Which list's name stood last in each font: the pop-up on the Crucible page and the launch screen's big title have one each. Friends clicked Trials and played Control on 30 Dec 2026, now and then, and no log said what the screen had shown.
static NAMED: Mutex<Vec<(u16, &'static [u8])>> = Mutex::new(Vec::new());
fn told(l: &mut Vec<(u16, &'static [u8])>, word: &'static [u8], font: u16) -> bool { match l.iter_mut().find(|x| x.0 == font) { Some(x) => { let new = x.1 != word; x.1 = word; new } None => { l.push((font, word)); true } } }
fn titled(word: &'static [u8], font: u16) { if NAMED.try_lock().is_ok_and(|mut l| told(&mut l, word, font)) { l!("PAGES the screen says {} (font {font})", String::from_utf8_lossy(word)); } }
/// Every letter the game asks for. Some: another letter in its place.
pub fn heard(ch: u32, font: u16, map: i32) -> Option<u32> {
    let c = ch & 0xffff; let mut r = None;
    if font == 7 && FONT.load(Relaxed) == 0 { l!("PAGES font 7 first seen with map {map}"); FONT.store(1 << 63 | 7 << 32 | map as u32 as u64, Relaxed); }      // the headings' font, for the launch screen before any menu was open
    for (k, (word, page)) in WORDS.iter().enumerate() { let i = FAR[k].load(Relaxed) as usize; let at = |j: usize| word.get(j).map(|x| *x as u32);
        let n = if at(i) == Some(c) { i + 1 } else if i > 0 && (at(i - 1) == Some(c) || at(i - 1).map(|x| x - 0x1e) == Some(c) || k == 0 && INSTEAD[i - 1] as u32 - 0x1e == c) { i } else { (at(0) == Some(c)) as usize };
        if k == 0 && n > 7 && at(n - 1) == Some(c) && !gamelog::latest().starts_with("bootflow") { r = Some(INSTEAD[n - 1] as u32); }
        // (Not at the very first start: its heading SET SCREEN BOUNDS became WET SCREEN & VIEW, 26 Dec 2026.)
        // a private match's launch screen: nothing is searched there, but it has a button of this name
        if *page == OPTIONS { if n == word.len() && i + 1 == n && ORBIT.swap(2, Relaxed) != 2 { l!("PAGES launch screen of a private match"); touch(); } }
        else if n == word.len() && i + 1 == n && (LAUNCH..=ARRIVED).contains(page) { match *page { ARRIVED => { ORBIT.store(1, Relaxed); friends::wait::list(""); } LAUNCH => { titled(*word, font); friends::wait::list(&String::from_utf8_lossy(word)); if ORBIT.load(Relaxed) == 1 { ORBIT.store(2, Relaxed); l!("PAGES launch screen: {}", String::from_utf8_lossy(word)); touch(); } } _ => ORBIT.store(0, Relaxed) } }
        else if n == word.len() && i + 1 == n { ORBIT.store(0, Relaxed); if *page != SETTINGS { INSIDE.store(false, Relaxed); } if AT.swap(*page, Relaxed) != *page { DEEPER.store(false, Relaxed); l!("PAGES the game shows its {} page", ["", "character", "settings", "", "", "", "roster"][*page as usize]); } if *page == CHARACTER { hint::unsure(false); FONT.store(1 << 63 | (font as u64) << 32 | map as u32 as u64, Relaxed); } }
        FAR[k].store(n as u32, Relaxed); }
    r
}
/// One letter: width, height, left, top, how far to the next, its points.
#[derive(Clone)] pub struct Letter { pub w: i32, pub h: i32, pub left: i32, pub top: i32, pub go: f32, pub px: Vec<u8> }
static ATLAS: Mutex<Vec<(i32, Vec<Option<Letter>>)>> = Mutex::new(Vec::new()); static WANT: AtomicBool = AtomicBool::new(false);
/// The game's cuts: font 5 for nearly everything, font 7 for the headings of groups. Our pages' small text, rows, our pages' titles, headings of groups, buttons of the settings page, LAUNCH's. (font, size, how much lower than the middle)
const CUTS: [(u16, f32, f32); 7] = [(5, 23.0, 0.0), (5, 27.0, 1.5), (7, 40.0, 0.0), (7, 32.0, 2.0), (5, 24.0, -2.0), (7, 23.0, 0.0), (7, 27.0, 0.5)]; static WIDE: AtomicU32 = AtomicU32::new(1600);
fn px(i: usize) -> i32 { (CUTS[i].1 * WIDE.load(Relaxed) as f32 / 1920.0).round() as i32 }
/// The game's font cache is at hand (prompts.rs, on the game's own thread): are letters needed? -> font, map, sizes
pub fn wanted(font: u16) -> Option<(u16, i32, i32)> { let f = FONT.load(Relaxed); if f == 0 { return None } let i = (0..CUTS.len()).find(|&i| CUTS[i].0 == font && cut(i).is_none())?; Some((font, f as u32 as i32, px(i))) }
/// The number the game's main font goes by, once it is known.
pub fn map() -> Option<i32> { match FONT.load(Relaxed) { 0 => None, f => Some(f as u32 as i32) } }
/// Is this cut there already? Its place in ATLAS.
fn cut(i: usize) -> Option<usize> { let k = CUTS[i].0 as i32 * 1000 + px(i); ATLAS.lock().ok()?.iter().position(|y| y.0 == k) }
/// A letter of the cut; one it does not have comes from Windows' own fonts.
fn glyph<'a>(l: &'a [Option<Letter>], c: char, size: i32) -> Option<&'a Letter> { let n = c as usize; if let Some(x) = (if n < 127 { n.checked_sub(32) } else if n >= 160 { Some(n - 65) } else { None }).and_then(|i| l.get(i)).and_then(|x| x.as_ref()) { return Some(x) } if n < 161 { return None } Some(prompts::foreign(c, size)) }
/// The cut, or what comes nearest to it as long as it is missing.
fn nearest(a: &[(i32, Vec<Option<Letter>>)], i: usize) -> Option<&Vec<Option<Letter>>> { let want = CUTS[i].0 as i32 * 1000 + px(i); a.iter().min_by_key(|x| (x.0 % 1000 - want % 1000).abs() * 100 + (x.0 / 1000 - want / 1000).abs()).map(|x| a.iter().find(|y| y.0 == want).map_or(&x.1, |y| &y.1)) }
pub fn letters(font: u16, size: i32, l: Vec<Option<Letter>>) { if let Some(d) = env("D1_LETTERS") { let mut o = vec![]; for x in &l { match x { None => o.extend([0i32; 6].iter().flat_map(|v| v.to_le_bytes())), Some(x) => { o.extend([1, x.w, x.h, x.left, x.top, x.go.to_bits() as i32].iter().flat_map(|v| v.to_le_bytes())); o.extend(&x.px); } } } let _ = std::fs::write(format!("{d}\\{font}-{size}.letters"), o); } l!("PAGES {} letters of the game's font {font} at {size}, ink {}, S is {:?}", l.iter().flatten().count(), l.iter().flatten().map(|x| x.px.iter().map(|v| *v as u64).sum::<u64>()).sum::<u64>(), l[51].as_ref().map(|x| (x.w, x.h, x.left, x.top, x.go))); let size = font as i32 * 1000 + size; if let Ok(mut a) = ATLAS.lock() { a.push((size, l)); if a.len() > 18 { a.remove(0); } } touch(); }
// ---- the bots modifier on the launch screen, above LAUNCH
const WAYS: [(&str, &str); 4] = [("both", "BOTH TEAMS"), ("enemy", "ENEMY TEAM"), ("mine", "YOUR TEAM"), ("off", "OFF")];
static WAY: AtomicU32 = AtomicU32::new(99);
fn way() -> usize { let w = WAY.load(Relaxed); if w < 4 { return w as usize } let t = std::fs::read_to_string(worn_file("lineup.txt")).unwrap_or_default(); let w = WAYS.iter().position(|x| x.0 == t.trim()).unwrap_or_else(|| if friends::on() || std::fs::read_to_string(worn_file("bots.txt")).is_ok_and(|b| b.trim() == "0") { 3 } else { 0 }); WAY.store(w as u32, Relaxed); w }
/// Is it to be seen now?
pub fn launching() -> bool { if ORBIT.load(Relaxed) != 0 && !gamelog::latest().starts_with("setup:orbit ") { ORBIT.store(0, Relaxed); }      // a search or a match clears the destination
    ORBIT.load(Relaxed) == 2 && chosen::crucible() && !open() && mouse::pointing() && gamelog::latest().starts_with("setup:orbit ") }
/// The button is drawn by the game's own interface shader, just before LAUNCH: under the cursor, with its movement and its fade. LAUNCH is 365 x 53 (six more under the cursor), first a black sheet; the frame of 2 lies
/// around it. Measured from a recorded frame: sheet 0.2 -> 0.48, frame 0.4 -> 1, fill 0.66 -> 0.58, letters 0.8 -> 1, a glow of 6 at 0.15.
struct Hung { mem: usize, turn: usize, key: (u32, usize, u32, usize), hover: f32, at: (f32, f32), frame: u64 } static HUNG: Mutex<Hung> = Mutex::new(Hung { mem: 0, turn: 0, key: (0, 0, 0, 0), hover: 0.0, at: (0.0, 0.0), frame: 0 });
const SHEET: (f32, f32) = (392.0, 80.0); const UP_BY: f32 = 92.0; const TURNS: usize = 8; const ROOM: usize = 448 * 96 * 4;
fn over() -> bool { let Ok(b) = HUNG.lock() else { return false }; if b.frame + 20 < pm4::pictures() as u64 { return false } let at = b.at; drop(b); mouse::CURSOR.lock().is_ok_and(|c| (c.0 - at.0).abs() <= 184.5 && (c.1 - at.1).abs() <= 28.5) }
pub fn wide(w: u32) { WIDE.store(w, Relaxed); }
/// A button of ours on a picture: its middle, half its size, how lit, a blue fill (LAUNCH has one), dark and not see-through (the rows of the roster), the small figure with a plus, its words with where they start (-1), sit (0) or end (1) and how strong.
/// dark: a ground on which white letters can be read whatever lies behind (the Ghost's bright green stripes under STATS, 30 Dec 2026); the game's own boxes stand beside him, not on him.
struct Plate<'a> { at: (f32, f32), half: (f32, f32), hot: f32, fill: bool, solid: bool, figure: bool, dark: bool, words: Vec<(&'a str, f32, i32, f32, usize)> }
/// The points. The game's shader multiplies the colour by the alpha itself.
fn face(w: usize, h: usize, pitch: usize, k: f32, plates: &[Plate], out: &mut [u8]) {
    let mut b = vec![[0f32; 4]; w * h]; let line = 2.0 * k; let a = ATLAS.lock().unwrap();
    let put = |p: &mut [f32; 4], c: [f32; 3], a: f32| { for z in 0..3 { p[z] = p[z] * (1.0 - a) + c[z] * a; } p[3] = p[3] * (1.0 - a) + a; };
    for q in plates { let hot = q.hot; let mix = |a: f32, z: f32| a + (z - a) * hot; let (mx, my) = q.at; let (hw, hh) = (q.half.0 + 3.0 * hot * k, q.half.1 + 3.0 * hot * k);
        for y in 0..h { for x in 0..w { let (dx, dy) = ((x as f32 + 0.5 - mx).abs() - hw, (y as f32 + 0.5 - my).abs() - hh); let d = dx.max(dy); if d > 6.0 * k { continue } let p = &mut b[y * w + x]; let inside = (0.5 - d).clamp(0.0, 1.0); let core = (0.5 - d - line).clamp(0.0, 1.0);
            if d > 0.0 { let far = dx.max(0.0).hypot(dy.max(0.0)) / (6.0 * k); put(p, [1.0; 3], 0.15 * hot * (1.0 - far).max(0.0)); }
            if q.solid { put(p, [mix(0.17, 0.10); 3], inside); } else { put(p, [0.0; 3], if q.dark { mix(0.58, 0.68) } else { mix(0.2, 0.48) } * core); } if q.fill { put(p, [0.62, 0.72, 0.80], mix(0.10, 0.16) * core); } put(p, [1.0; 3], mix(0.4, 1.0) * (inside - core).max(0.0)); } }
        if q.figure { let on = |d: f32| (0.5 - d).clamp(0.0, 1.0); for y in 0..h { for x in 0..w { let (dx, dy) = ((x as f32 + 0.5 - mx) / k, (y as f32 + 0.5 - my) / k); if dx.abs() > 30.0 || dy.abs() > 20.0 { continue }
            let head = (dx + 11.0).hypot(dy + 7.0) - 5.5; let body = ((((dx + 11.0) / 11.0).powi(2) + ((dy - 13.0) / 11.5).powi(2)).sqrt() - 1.0) * 11.0; let body = body.max(dy - 13.0); let bar = |a: f32, b: f32| (a.abs() - 7.0).max(b.abs() - 1.4); let plus = bar(dx - 13.0, dy + 1.0).min(bar(dy + 1.0, dx - 13.0)); let a = on(head.min(body).min(plus) * k); if a > 0.0 { put(&mut b[y * w + x], [1.0; 3], a * mix(0.8, 1.0)); } } } }
        for (t, x, side, m, i) in &q.words { let Some(l) = nearest(&a, *i) else { continue }; let g = |c: char| glyph(l, c, px(*i)); let space = if *i == 5 { k } else { 0.0 }; let long = |t: &str| t.chars().filter_map(g).map(|x| x.go + space).sum::<f32>();
            { let mut at = x - long(t) * (*side + 1) as f32 / 2.0; let base = (my + px(*i) as f32 * 0.36 + CUTS[*i].2 * k).round() as i32;
                for l in t.chars().filter_map(g) { let (lx, ly) = (at.round() as i32 + l.left, base - l.top); for j in 0..l.h { for i in 0..l.w { let (x, y) = (lx + i, ly + j); if x < 0 || y < 0 || x >= w as i32 || y >= h as i32 { continue } put(&mut b[y as usize * w + x as usize], [1.0; 3], m * l.px[(j * l.w + i) as usize] as f32 / 255.0); } } at += l.go + space; } } } }
    for y in 0..h { for x in 0..w { let q = b[y * w + x]; for z in 0..4 { out[(y * pitch + x) * 4 + z] = (if z < 3 { q[z] / q[3].max(0.004) } else { q[3] } * 255.0 + 0.5) as u8; } } }
}
// ---- our buttons on the game's settings page: one more below its left column ----
const ROW4: [(&str, u32); 3] = [("NAME & CLAN", 4), ("REPORT A PROBLEM", 6), ("STATS", 7)];      // bots and friends: on the roster
/// With D1_PARTY=1 CONNECT WITH A STAR stands between them, and STATS above it, in the line of HELMET.
const WITH4: [(&str, u32); 4] = [ROW4[0], ROW4[1], ROW4[2], ("CONNECT WITH A STAR", 5)]; fn row4() -> &'static [(&'static str, u32)] { if friends::on() { &WITH4 } else { &ROW4 } }
const SHEET4: (f32, f32) = (1284.0, 240.0); const ROOM4: usize = 1344 * 256 * 4;
/// slid: how far the page has moved with the cursor.
struct Four { mem: usize, turn: usize, key: (u32, [u32; 4], usize), hover: [f32; 4], slid: (f32, f32), frame: u64 } static FOUR: Mutex<Four> = Mutex::new(Four { mem: 0, turn: 0, key: (0, [0; 4], 0), hover: [0.0; 4], slid: (0.0, 0.0), frame: 0 });
/// The middle of a button, and half its height.
fn middle4(i: usize) -> (f32, f32, f32) { ([495.0, 1425.0, 960.0, 960.0][i.min(3)], if i == 2 && friends::on() { 773.0 } else { 893.0 }, 48.0) }
/// All of ours is counted in the pictures the drawing itself has finished: with kmd::frames() the count went on in the middle of one, the third button was taken for the first of a new picture, and ours were drawn twice, 240 apart (the user, 30 Dec 2026).
/// Was this drawn just now? A fifth of a second: pictures are left out now and then.
fn seen(f: u64) -> bool { f != 0 && f + (pace::rate() as u64 / 5).max(6) >= pm4::pictures() }
/// Is the settings page itself on the screen (not one of the pages behind its buttons)?
fn main4() -> bool { FOUR.lock().is_ok_and(|b| seen(b.frame)) }
/// Where the page lies now: 0, 0 with the cursor in the middle.
fn slid() -> (f32, f32) { FOUR.lock().map_or((0.0, 0.0), |b| b.slid) }
fn over4(slid: (f32, f32), c: (f32, f32)) -> Option<usize> { (0..row4().len()).find(|i| { let m = middle4(*i); (c.0 - m.0 - slid.0).abs() <= 165.0 && (c.1 - m.1 - slid.1).abs() <= m.2 }) }
/// Which of our four is lit (9: none), and how often that has changed: `four` on the live link.
static LIT4: AtomicU32 = AtomicU32::new(9); static TURNS4: AtomicU32 = AtomicU32::new(0);
pub fn four() -> String { let s = slid(); format!("slid {:.0} {:.0} lit {} changes {}{}", s.0, s.1, LIT4.load(Relaxed), TURNS4.load(Relaxed), if main4() { "" } else { " (not there)" }) }
/// The game's own left column, by which ours is laid: its rows are 120 apart, the first at 293 while the cursor is in the middle. The page goes up while the cursor goes down, and what has gone under the bar at the top is not drawn any more:
/// until 30 Dec 2026 the first row drawn was taken for the first there is, and with the cursor below the lowest button all of ours jumped down by one row (the user, from STATS down to FRIENDS). Now a finished picture tells how many rows
/// there are and where, and the next one is laid beside it. frame: the picture `ys` is of, up: the first row in it, most: so many rows the page has shown, at: how far it had slid in the picture before.
struct Rows { frame: u64, up: (f32, f32), ys: Vec<f32>, most: usize, at: Option<f32> }
impl Rows {
    fn begin(&mut self, frame: u64, m: (f32, f32), known: bool) { if known { self.most = self.most.max(self.ys.len()); let top = self.ys.iter().copied().fold(f32::MAX, f32::min); if self.ys.len() > 1 { self.at = Some(top - 293.0 - if top < 293.0 { 120.0 * (self.most - self.ys.len()) as f32 } else { 0.0 }); } } else { self.most = 0; self.at = None; } self.frame = frame; self.up = m; self.ys.clear(); self.ys.push(m.1); }
    fn put(&mut self, m: (f32, f32)) { if (m.0 - self.up.0).abs() < 3.0 && self.ys.iter().all(|y| (y - m.1).abs() > 3.0) { self.ys.push(m.1); } }
    /// How far the page has slid in this picture: whichever row the first one drawn is, the page has not gone far since the last picture.
    fn slid(&self) -> f32 { let y = self.up.1 - 293.0; y - self.at.map_or(0.0, |a| ((y - a) / 120.0).round().clamp(0.0, 4.0) * 120.0) }
}
/// What hangs on the game's pages is laid by the drawing's own count: kmd::frames() turns over in the middle of a picture above 30 a second (at 120 the lit button changed 152 times where it should 3, 31 Dec 2026).
#[test] fn a_picture_is_counted_where_it_is_drawn() { let was = pm4::pictures(); kmd::passed(); assert_eq!(pm4::pictures(), was); let s = include_str!("pages.rs");
    for f in ["hang4", "hang5", "hang6", "hang7"] { let b = &s[s.find(&format!("unsafe fn {f}(")).unwrap()..]; let b = &b[..b.find("\n}").unwrap()]; assert!(!b.contains("kmd::frames()"), "{f}"); } }
/// The whole way of the cursor, from the middle to the bottom, to the top and back, slowly and fast; the row under the cursor is drawn last; what is under the bars is not drawn.
#[cfg(test)] #[test] fn our_buttons_go_with_the_page() {
    for (step, over) in [(1.0f32, false), (9.0, false), (9.0, true), (60.0, false), (60.0, true)] { let mut u = Rows { frame: 0, up: (0.0, 0.0), ys: vec![], most: 0, at: None }; let (mut c, mut d, mut slid, mut n) = (540.0f32, step, 0.0f32, 0); let mut low = 0.0f32;
        for f in 1..4000u64 { c += d; if c >= 1079.0 { c = 1079.0; d = -step; } if c <= 1.0 { c = 1.0; d = step; } slid += (-0.65 * (c - 540.0) - slid) * 0.3; low = low.min(slid);
            let mut l: Vec<f32> = (0..5).map(|i| 293.0 + 120.0 * i as f32 + slid).filter(|y| y + 48.0 > 100.0 && y - 48.0 < 986.0).collect(); if l.len() < 5 { n += 1; } if over { if let Some(i) = l.iter().position(|y| (y - c).abs() < 48.0) { let y = l.remove(i); l.push(y); } }
            let mut got = None; for (i, y) in l.iter().enumerate() { if i == 0 { u.begin(f, (495.0, *y), f > 1); } else { u.put((495.0, *y)); if got.is_none() && (y - u.up.1 - 120.0).abs() < 1.0 { got = Some(u.slid()); } } }
            if f > 1 { if let Some(g) = got { assert!((g - slid).abs() < 0.5, "step {step}, cursor {c}: {g} and not {slid}"); } } } assert!(n > 5 && low < -250.0, "step {step}: {n} pictures with a row missing, lowest {low}"); } }
/// The first black sheet of the page is LOG OUT's (330 x 96, up to six more under the cursor): ours are drawn with it.
unsafe fn hang4(r: &pm4::Regs, d: &pm4::Draw) -> Option<(pm4::Regs, pm4::Draw)> {
    let f = pm4::pictures() as u64; let hung = FOUR.lock().ok()?.frame == f; if !hung { if let Some(x) = hang5(r, d, f) { return Some(x) } }
    let (t, c, _, ink) = flat(r)?; if ink[0] != 0.0 || ink[1] != 0.0 || ink[2] != 0.0 || !(0.0..=0.5).contains(&ink[3]) || (c[0] - 1.0).abs() > 0.05 { return None } let (lo, hi) = extent(r, d)?; let (w, h) = (hi[0] - lo[0], hi[1] - lo[1]); let more = w - 330.0; if !(-0.6..=7.0).contains(&more) || (h - 96.0 - more).abs() > 1.2 { return None }
    let m = ((lo[0] + hi[0]) / 2.0, (lo[1] + hi[1]) / 2.0); if m.0 > 860.0 + 0.525 * (960.0 - mouse::CURSOR.lock().ok()?.0) { return None }      // the right column, or the left one with the cursor far to the left: the page goes half of its way
    // two of its buttons in the same picture, 120 apart, are the page, whatever was pressed or written before
    static ROWS: Mutex<Rows> = Mutex::new(Rows { frame: 0, up: (0.0, 0.0), ys: Vec::new(), most: 0, at: None }); let mut u = ROWS.lock().ok()?; if u.frame != f { let known = seen(u.frame); u.begin(f, m, known); return None } u.put(m); if hung || (m.0 - u.up.0).abs() > 1.0 || (m.1 - u.up.1 - 120.0).abs() > 1.0 { return None } let up = (u.up.0, u.slid()); drop(u);
    INSIDE.store(true, Relaxed); if AT.swap(SETTINGS, Relaxed) != SETTINGS { l!("PAGES the settings page is there"); } let slid = (up.0 - 495.0, up.1); let hot = mouse::CURSOR.lock().ok().and_then(|c| over4(slid, (c.0, c.1))); if LIT4.swap(hot.map_or(9, |i| i as u32), Relaxed) != hot.map_or(9, |i| i as u32) { TURNS4.fetch_add(1, Relaxed); } let mut b = FOUR.lock().ok()?; b.slid = slid;
    if b.mem == 0 { b.mem = mem::low(0x10000 + TURNS * ROOM4, 0x10000, 0x3000, 4) as usize; if b.mem == 0 { return None } l!("PAGES four buttons hang on the settings page"); }
    let step = 6.0 / pace::rate() as f32; for i in 0..4 { b.hover[i] = (b.hover[i] + if hot == Some(i) { step } else { -step }).clamp(0.0, 1.0); } b.frame = f;
    let k = WIDE.load(Relaxed) as f32 / 1920.0; let (pw, ph) = (((SHEET4.0 * k).round() as usize).min(1344), ((SHEET4.1 * k).round() as usize).min(256)); let (star, state) = if friends::on() { friends::star::standing() } else { Default::default() }; let key = (pw as u32, b.hover.map(|h| (h * 10.0).round() as u32), ATLAS.lock().unwrap().len()); static SAID4: Mutex<(String, String)> = Mutex::new((String::new(), String::new())); let new = { let mut w = SAID4.lock().ok()?; let now = (star.clone(), state.clone()); let n = *w != now; *w = now; n };
    if b.key != key || new { b.key = key; b.turn = (b.turn + 1) % TURNS; let a = b.mem + 0x10000 + b.turn * ROOM4; let mut plates: Vec<Plate> = vec![];
        for (i, (t, _)) in row4().iter().enumerate() { let hot = b.hover[i]; let (mx, my, _) = middle4(i); let x = (12.0 + 165.0 + mx - 495.0) * k; let mid = 180.0 + my - 893.0; let (t, second) = match i { 0 | 2 => (*t, ""), 1 => (*t, report::LABEL), _ => (star.as_str(), state.as_str()) }; let (at, side) = match i { 0 => (x + 147.0 * k, 1), 1 => (x - 147.0 * k, -1), _ => (x, 0) }; let up = if second.is_empty() { 0.0 } else { 12.0 };
            plates.push(Plate { at: (x, mid * k), half: (165.0 * k, 48.0 * k), hot, fill: false, solid: false, figure: false, dark: i > 1, words: if up == 0.0 { vec![(t, at, side, 0.8 + 0.2 * hot, 4)] } else { vec![] } });
            if up > 0.0 { for (t, y, m, c) in [(t, mid - up, 0.8 + 0.2 * hot, 4), (second, mid + 16.0, 0.6 + 0.2 * hot, 0)] { plates.push(Plate { at: (x, y * k), half: (-20.0, -20.0), hot: 0.0, fill: false, solid: false, figure: false, dark: false, words: vec![(t, at, side, m, c)] }); } } }
        face(pw, ph, 1344, k, &plates, std::slice::from_raw_parts_mut(a as *mut u8, 1344 * ph * 4)); mem::RENEWED.lock().unwrap().push((a, a + ROOM4)); }
    Some(sheet(r, d, t, &c, b.mem + (f % 16) as usize * 0x400, b.mem + 0x10000 + b.turn * ROOM4, [318.0 + slid.0, 713.0 + slid.1, SHEET4.0, SHEET4.1], (pw, ph, 1344), (ink[3] / 0.2).min(1.0)))
}
/// The roster: where the game has "Snap Party App" (the console's) lie two buttons of ours. They are drawn over it with the first player's row (474 x 45, not see-through), which comes later and lies 48 lower.
const TWO: [(f32, f32, &str, u32); 2] = [(0.0, 300.0, "Bots", 3), (303.0, 171.0, "", 5)]; const ONE6: [(f32, f32, &str, u32); 2] = [(0.0, 474.0, "Connect with a star", 5), (34.0, 0.0, "", 5)]; fn two() -> &'static [(f32, f32, &'static str, u32); 2] { if friends::on() { &ONE6 } else { &TWO } } const SHEET6: (f32, f32) = (1020.0, 264.0); const ROOM6: usize = 1024 * 272 * 4;
/// Who stands in the FRIENDS list of the roster (its own stays empty: what it asks the console for is never picked up by it): the people on the star with what they do, a press opens our page at them. hot: where the cursor is.
fn list6(hot: Option<usize>) -> Vec<friends::star::Row> { if native::on() { return vec![] } let mut l = friends::star::rows().unwrap_or_else(|| friends().into_iter().map(|(name, on)| friends::star::Row { n: 0, name, end: if on { "Online" } else { "Offline" }.into(), on, hot: false }).collect()); if let Some(r) = hot.and_then(|i| l.get_mut(i)) { r.hot = true; } l }
/// Its row under the cursor, whether somebody stands there or not.
fn row6(at: (f32, f32), c: (f32, f32)) -> Option<usize> { let (x, y) = (c.0 - at.0 - 522.0, c.1 - at.1); if !friends::on() || !(0.0..=474.0).contains(&x) || y < 0.0 || y % 48.0 > 45.0 { return None } Some((y / 48.0) as usize).filter(|i| *i < 5) }
/// Without a star: user/friends.txt, written by tools/bridge.py (number, name, on the line now). The first five, those on the line first; looked at once a second.
fn friends() -> Vec<(String, bool)> {
    static HAVE: Mutex<(u64, Vec<(String, bool)>)> = Mutex::new((0, vec![])); let now = unsafe { GetTickCount64() }; let Ok(mut h) = HAVE.lock() else { return vec![] }; if now < h.0 + 1000 && h.0 != 0 { return h.1.clone() } let f = worn_file("friends.txt");
    let fresh = std::fs::metadata(&f).and_then(|m| m.modified()).ok().and_then(|t| t.elapsed().ok()).is_none_or(|t| t.as_secs() < 25); h.0 = now;
    h.1 = std::fs::read_to_string(&f).unwrap_or_default().lines().filter_map(|l| { let mut w = l.split('\t').skip(1); Some((w.next()?.chars().take(15).collect(), w.next()? == "1" && fresh)) }).take(5).collect(); h.1.clone()
}
struct Six { mem: usize, turn: usize, key: (u32, [u32; 2], usize), who: (&'static str, Vec<friends::star::Row>), hover: [f32; 2], at: (f32, f32), frame: u64 } static SIX: Mutex<Six> = Mutex::new(Six { mem: 0, turn: 0, key: (0, [0; 2], 0), who: ("", vec![]), hover: [0.0; 2], at: (0.0, 0.0), frame: 0 });
fn over6(at: (f32, f32), c: (f32, f32)) -> Option<usize> { two().iter().position(|t| (0.0..=t.1).contains(&(c.0 - at.0 - t.0)) && (0.0..=45.0).contains(&(c.1 - at.1))) }
fn chosen6(c: (f32, f32)) -> Option<u32> { let b = SIX.lock().ok()?; if !seen(b.frame) { return None } over6(b.at, c).map(|i| two()[i].3).or_else(|| { let r = b.who.1.get(row6(b.at, c)?)?; friends::star::pick(r.n); Some(5) }) }
unsafe fn hang6(r: &pm4::Regs, d: &pm4::Draw) -> Option<(pm4::Regs, pm4::Draw)> {
    let f = pm4::pictures() as u64; if SIX.lock().ok()?.frame == f { return None } let (lo, hi) = extent(r, d)?; let more = hi[0] - lo[0] - 474.0; if !(-1.0..=16.0).contains(&more) || (hi[1] - lo[1] - 45.0 - more).abs() > 1.5 { return None } let (t, c, _, ink) = flat(r)?; if ink[3] <= 0.0 || ink[0] + ink[1] + ink[2] == 0.0 && ink[3] < 0.9 || (c[0] - 1.0).abs() > 0.05 { return None }
    let at = (lo[0] + more / 2.0, lo[1] + more / 2.0 - 48.0); let hot = mouse::CURSOR.lock().ok().and_then(|c| over6(at, (c.0, c.1))); let mut b = SIX.lock().ok()?; b.at = at; b.frame = f; if b.mem == 0 { b.mem = mem::low(0x10000 + TURNS * ROOM6, 0x10000, 0x3000, 4) as usize; if b.mem == 0 { return None } l!("PAGES two buttons hang on the roster at {at:?}"); }
    let step = 6.0 / pace::rate() as f32; for i in 0..2 { b.hover[i] = (b.hover[i] + if hot == Some(i) { step } else { -step }).clamp(0.0, 1.0); }
    let k = WIDE.load(Relaxed) as f32 / 1920.0; let (pw, ph) = (((SHEET6.0 * k).round() as usize).min(1024), ((SHEET6.1 * k).round() as usize).min(272)); let row = mouse::CURSOR.lock().ok().and_then(|c| row6(at, (c.0, c.1))); let who = (friends::star::title(), list6(row)); let key = (pw as u32, b.hover.map(|h| (h * 10.0).round() as u32), ATLAS.lock().unwrap().len());
    if b.key != key || b.who != who { b.key = key; b.who = who.clone(); b.turn = (b.turn + 1) % TURNS; let a = b.mem + 0x10000 + b.turn * ROOM6; let mut plates: Vec<Plate> = two().iter().enumerate().map(|(i, (x, w, t, _))| { let m = ((12.0 + x + w / 2.0) * k, (12.0 + 22.5) * k); Plate { at: m, half: if *w == 0.0 { (-20.0, -20.0) } else { (w / 2.0 * k, 22.5 * k) }, hot: b.hover[i], fill: false, solid: *w > 0.0, figure: t.is_empty(), dark: false, words: if t.is_empty() { vec![] } else { vec![(if friends::on() { who.0 } else { *t }, m.0, 0, 0.85 + 0.15 * b.hover[i], 1)] } } }).collect();
        // the friends: rows as the game's own, in its FRIENDS column
        for (i, z) in who.1.iter().enumerate() { let m = ((12.0 + 522.0 + 237.0) * k, (12.0 + 22.5 + 48.0 * i as f32) * k); let s = if z.on { 1.0 } else { 0.45 }; plates.push(Plate { at: m, half: (237.0 * k, 22.5 * k), hot: z.hot as u32 as f32, fill: z.on, solid: true, figure: false, dark: false, words: vec![(z.name.as_str(), m.0 - 220.0 * k, -1, s, 1), (z.end.as_str(), m.0 + 220.0 * k, 1, s * 0.8, 0)] }); }
        face(pw, ph, 1024, k, &plates, std::slice::from_raw_parts_mut(a as *mut u8, 1024 * ph * 4)); mem::RENEWED.lock().unwrap().push((a, a + ROOM6)); }
    Some(sheet(r, d, t, &c, b.mem + (f % 16) as usize * 0x400, b.mem + 0x10000 + b.turn * ROOM6, [at.0 - 12.0, at.1 - 12.0, SHEET6.0, SHEET6.1], (pw, ph, 1024), ink[3].min(1.0)))
}
/// The game's pages BUTTON LAYOUT and STICK LAYOUT get a group of ours beside their own rows, in the same lines: how far to the right of the first one, and its lines: a heading, or a row and the section it opens.
/// (The lists that fold open beside LOOK CONTROLS close as soon as the cursor leaves the game's own rows.)
const LISTS: [(f32, &[(&str, Option<usize>)]); 2] = [(510.0, &[("KEYBOARD & MOUSE", None), ("Keys", Some(0)), ("Mouse", Some(1))]), (540.0, &[("CONTROLLER", None), ("Look and sticks", Some(2)), ("Buttons", Some(5))])];
const SHEET5: (f32, f32) = (528.0, 172.0); const ROOM5: usize = 576 * 192 * 4;
/// at: the upper left corner of the group now (the page slides with the cursor).
struct Five { mem: usize, turn: usize, key: (u32, usize, [u32; 3], usize), hover: [f32; 3], which: usize, at: (f32, f32), frame: u64 } static FIVE: Mutex<Five> = Mutex::new(Five { mem: 0, turn: 0, key: (0, 9, [0; 3], 0), hover: [0.0; 3], which: 0, at: (0.0, 0.0), frame: 0 });
/// How far below the first row of the game's list each group begins. BUTTON LAYOUT has two columns, and a third one beside them ran off the picture until the cursor was at the right: there the group lies below the second column, its two buttons side by side; beside the one column of STICK LAYOUT they are as wide as the buttons of the settings page (30 Dec 2026).
const DOWN5: [f32; 2] = [208.0, 0.0];
/// Where a line of the group is, from the group's upper left corner: x, y, width, height.
fn line5(which: usize, i: usize) -> [f32; 4] { if i == 0 { [0.0, 0.0, [504.0, 330.0][which], 30.0] } else if which == 0 { [255.0 * (i - 1) as f32, 38.0, 249.0, 48.0] } else { [0.0, 38.0 + 54.0 * (i - 1) as f32, 330.0, 48.0] } }
/// The group's corner, by the middle of the game's first row.
fn at5(which: usize, row: (f32, f32)) -> (f32, f32) { (row.0 - 252.0 + LISTS[which].0, row.1 - 24.0 - 38.0 + DOWN5[which]) }
fn over5(at: (f32, f32), c: (f32, f32), which: usize) -> Option<usize> { let l = LISTS[which].1; (0..l.len()).find(|&i| { let [x, y, w, h] = line5(which, i); l[i].1.is_some() && (x..=x + w).contains(&(c.0 - at.0)) && (y..=y + h).contains(&(c.1 - at.1)) }) }
/// The first rows of both pages with the cursor in the middle (measured), and the page goes a third of the cursor's way: at the left edge of the screen, too, the whole group is in the picture, above the line with the buttons' names, and beside nothing of the game's.
#[cfg(test)] #[test] fn the_group_beside_a_layout_is_in_the_picture() {
    for (which, row) in [(0, (703.0, 712.0)), (1, (957.0, 700.0))] { for cursor in [0.0f32, 960.0] { let at = at5(which, (row.0 - 0.32 * (cursor - 960.0), row.1)); for i in 0..3 { let [x, y, w, h] = line5(which, i); assert!(at.0 + x >= 0.0 && at.0 + x + w <= 1920.0 && at.1 + y + h <= 986.0, "{which} {i} {cursor}");
        assert!(which == 1 || at.1 + y > row.1 + 108.0 + 24.0); if i > 0 { assert_eq!(over5(at, (at.0 + x + w / 2.0, at.1 + y + h / 2.0), which), Some(i)); } } } } }
fn chosen5(c: (f32, f32)) -> Option<usize> { let (w, f, at) = FIVE.lock().map(|b| (b.which, b.frame, b.at)).ok()?; if !seen(f) { return None } over5(at, c, w).and_then(|i| LISTS[w].1[i].1) }
/// The first row of such a page is 500 x 44, with its frame 504 x 48 (six more under the cursor): ours are drawn with it.
unsafe fn hang5(r: &pm4::Regs, d: &pm4::Draw, f: u64) -> Option<(pm4::Regs, pm4::Draw)> {
    if !INSIDE.load(Relaxed) || FOUR.lock().map_or(true, |b| b.frame + 3 > f) { return None }      // the main page is there; or one came from another page: the Grimoire's note on the character page has a box of this size too, and the group hung on it (30 Dec 2026)
    { let b = FIVE.lock().ok()?; if b.frame == f { return None } } let (lo, hi) = extent(r, d)?; if !(-6.0..=9.0).contains(&(hi[0] - lo[0] - 504.0)) || !(-6.0..=9.0).contains(&(hi[1] - lo[1] - 48.0)) { return None } let (t, c, _, ink) = flat(r)?; if ink[0] != 0.0 || ink[1] != 0.0 || ink[2] != 0.0 || (c[0] - 1.0).abs() > 0.05 { return None }
    // Which page? The game writes the words of both ahead, but their rows start at 451 and 705 (cursor in the middle; the page goes a third of the cursor's way).
    let x = (lo[0] + hi[0]) / 2.0 - 252.0 + 0.32 * (mouse::CURSOR.lock().ok()?.0 - 960.0); if !(300.0..900.0).contains(&x) { return None } let which = (x > 578.0) as usize; let l = LISTS[which].1; let at = at5(which, ((lo[0] + hi[0]) / 2.0, (lo[1] + hi[1]) / 2.0)); let hot = mouse::CURSOR.lock().ok().and_then(|c| over5(at, (c.0, c.1), which)); let mut b = FIVE.lock().ok()?; b.at = at;
    if b.mem == 0 { b.mem = mem::low(0x10000 + TURNS * ROOM5, 0x10000, 0x3000, 4) as usize; if b.mem == 0 { return None } l!("PAGES our group hangs on layout page {which} at {at:?}"); } if b.which != which { b.which = which; b.hover = [0.0; 3]; }
    let step = 6.0 / pace::rate() as f32; for i in 0..3 { b.hover[i] = (b.hover[i] + if hot == Some(i) { step } else { -step }).clamp(0.0, 1.0); } b.frame = f;
    let k = WIDE.load(Relaxed) as f32 / 1920.0; let (pw, ph) = (((SHEET5.0 * k).round() as usize).min(576), ((SHEET5.1 * k).round() as usize).min(192)); let key = (pw as u32, which, b.hover.map(|h| (h * 10.0).round() as u32), ATLAS.lock().unwrap().len());
    if b.key != key { b.key = key; b.turn = (b.turn + 1) % TURNS; let a = b.mem + 0x10000 + b.turn * ROOM5; let mut plates: Vec<Plate> = vec![];
        for (i, (t, to)) in l.iter().enumerate() { let [x, y, w, h] = line5(which, i); let (x, y) = (12.0 + x, 12.0 + y); let mid = (x + w / 2.0) * k; let hot = b.hover[i]; if to.is_some() { plates.push(Plate { at: (mid, (y + h / 2.0) * k), half: (w / 2.0 * k, h / 2.0 * k), hot, fill: false, solid: false, figure: false, dark: false, words: vec![(t, (x + 18.0) * k, -1, 0.8 + 0.2 * hot, 1)] }); }
            else { plates.push(Plate { at: (mid, (y + 14.0) * k), half: (-20.0, -20.0), hot: 0.0, fill: false, solid: false, figure: false, dark: false, words: vec![(t, 12.0 * k, -1, 0.5, 3)] }); } }
        face(pw, ph, 576, k, &plates, std::slice::from_raw_parts_mut(a as *mut u8, 576 * ph * 4)); mem::RENEWED.lock().unwrap().push((a, a + ROOM5)); }
    Some(sheet(r, d, t, &c, b.mem + (f % 16) as usize * 0x400, b.mem + 0x10000 + b.turn * ROOM5, [at.0 - 12.0, at.1 - 12.0, SHEET5.0, SHEET5.1], (pw, ph, 576), (ink[3] / 0.2).min(1.0)))
}
// ---- a private match's GAME OPTIONS: one more row, BOTS, below the game's own, with its list beside it
/// Measured with the cursor in the middle: GAME TYPE and MAP 330 x 96 and 108 apart, below them rows of 330 x 48, 60 apart (how many depends on the mode); a row's list lies 362 to the right, 491 x 44 each, 54 apart, around the row's middle.
/// big, small: the middles of the rows as this frame draws them, was: of the frame before (the one under the cursor is drawn last). open: the list is there.
struct Seven { mem: usize, turn: usize, key: (u32, [u32; 5], bool, usize, usize), hover: [f32; 5], frame: u64, big: Vec<(f32, f32)>, small: Vec<(f32, f32)>, was: Vec<(f32, f32)>, page: bool, at: (f32, f32), hung: u64, open: bool }
static SEVEN: Mutex<Seven> = Mutex::new(Seven { mem: 0, turn: 0, key: (0, [0; 5], false, 0, 0), hover: [0.0; 5], frame: 0, big: vec![], small: vec![], was: vec![], page: false, at: (0.0, 0.0), hung: 0, open: false });
const SHEET7: (f32, f32) = (877.0, 230.0); const ROOM7: usize = 896 * 240 * 4;
/// at: the middle of our row. 0: the row, 1 to 4: the choices.
fn over7(at: (f32, f32), open: bool, c: (f32, f32)) -> Option<usize> { let (x, y) = (c.0 - at.0 + 165.0, c.1 - at.1); if (0.0..=330.0).contains(&x) && y.abs() <= 24.0 { return Some(0) } if !open || !(362.0..=853.0).contains(&x) { return None } (0..4).find(|i| (y - (*i as f32 * 54.0 - 81.0)).abs() <= 22.0).map(|i| i + 1) }
fn options7() -> bool { SEVEN.lock().is_ok_and(|b| seen(b.hung)) }
fn chosen7(c: (f32, f32)) -> Option<usize> { let b = SEVEN.lock().ok()?; if !seen(b.hung) { return None } over7(b.at, b.open, c) }
unsafe fn hang7(r: &pm4::Regs, d: &pm4::Draw) -> Option<(pm4::Regs, pm4::Draw)> {
    let (lo, hi) = extent(r, d)?; let (w, h) = (hi[0] - lo[0], hi[1] - lo[1]); if !(-0.6..=7.0).contains(&(w - 330.0)) { return None } let more = w - 330.0; let big = (h - 96.0 - more).abs() < 1.2; if !big && (h - 48.0 - more).abs() > 1.2 { return None }
    let (t, c, _, ink) = flat(r)?; if ink[0] != 0.0 || ink[1] != 0.0 || ink[2] != 0.0 || (c[0] - 1.0).abs() > 0.05 { return None } let f = pm4::pictures() as u64; let m = ((lo[0] + hi[0]) / 2.0, (lo[1] + hi[1]) / 2.0); let mut b = SEVEN.lock().ok()?;
    if b.frame != f { let (x, y) = (b.big.clone(), std::mem::take(&mut b.small)); b.page = b.frame + 3 > f && x.len() == 2 && y.len() >= 2 && (x[0].0 - x[1].0).abs() < 1.0 && ((x[0].1 - x[1].1).abs() - 108.0).abs() < 1.0 && (x[0].0 - y[0].0).abs() < 1.0; b.was = y; b.big.clear(); b.frame = f; }
    if big { b.big.push(m); return None } b.small.push(m); if !b.page || b.small.len() != 1 { return None }
    let near = b.was.iter().copied().min_by(|p, q| (p.1 - m.1).abs().total_cmp(&(q.1 - m.1).abs()))?; let last = b.was.iter().map(|p| p.1).fold(f32::MIN, f32::max); let at = (m.0, m.1 + last - near.1 + 112.0); b.at = at;      // one row left free: the game's cursor holds on to its own rows up to 50 below them, and both lists would be open
    if b.mem == 0 { b.mem = mem::low(0x10000 + TURNS * ROOM7, 0x10000, 0x3000, 4) as usize; if b.mem == 0 { return None } l!("PAGES the row BOTS hangs in the game options at {at:?}"); }
    if !seen(b.hung) { b.open = false; b.hover = [0.0; 5]; } b.hung = f; let p = mouse::CURSOR.lock().map(|c| (c.0, c.1)).ok()?; let hot = over7(at, b.open, p); let (x, y) = (p.0 - at.0 + 165.0, p.1 - at.1);
    b.open = hot.is_some() || b.open && (0.0..=875.0).contains(&x) && y.abs() <= if x > 340.0 { 112.0 } else { 24.0 };      // on its way to the list, and between two choices, it stays
    let step = 6.0 / pace::rate() as f32; for i in 0..5 { b.hover[i] = (b.hover[i] + if hot == Some(i) || i == 0 && b.open { step } else { -step }).clamp(0.0, 1.0); }
    let k = WIDE.load(Relaxed) as f32 / 1920.0; let (pw, ph) = (((SHEET7.0 * k).round() as usize).min(896), ((SHEET7.1 * k).round() as usize).min(240)); let key = (pw as u32, b.hover.map(|h| (h * 10.0).round() as u32), b.open, way(), ATLAS.lock().unwrap().len());
    if b.key != key { b.key = key; b.turn = (b.turn + 1) % TURNS; let a = b.mem + 0x10000 + b.turn * ROOM7; let my = ph as f32 / 2.0; let bar = |x: f32| Plate { at: ((12.0 + x) * k, my), half: (2.0 * k, 24.0 * k), hot: b.hover[0], fill: false, solid: false, figure: false, dark: false, words: vec![] };
        let mut l = vec![Plate { at: (177.0 * k, my), half: (165.0 * k, 24.0 * k), hot: b.hover[0], fill: false, solid: false, figure: false, dark: false, words: vec![("BOTS", 30.0 * k, -1, 0.8 + 0.2 * b.hover[0], 6)] }, bar(322.0), bar(326.0)];
        let line = |i: usize| my + (i as f32 * 54.0 - 81.0) * k; if b.open { for (i, x) in WAYS.iter().enumerate() { let hot = b.hover[i + 1]; l.push(Plate { at: ((12.0 + 362.0 + 245.5) * k, line(i)), half: (245.5 * k, 22.0 * k), hot, fill: false, solid: false, figure: false, dark: false, words: vec![(LONG7[i], (12.0 + 362.0 + 18.0) * k, -1, 0.8 + 0.2 * hot, 1)] }); let _ = x; } }
        let out = std::slice::from_raw_parts_mut(a as *mut u8, 896 * ph * 4); face(pw, ph, 896, k, &l, out);
        if b.open { let (x0, y0, n) = ((374.0 * k) as usize, (line(way()) - 22.0 * k) as usize, (25.0 * k) as usize); for j in 0..n { for i in 0..n - j { if y0 + j < ph { out[((y0 + j) * 896 + x0 + i) * 4..][..4].copy_from_slice(&[74, 172, 245, 255]); } } } }      // the blue corner of what is chosen
        mem::RENEWED.lock().unwrap().push((a, a + ROOM7)); }
    Some(sheet(r, d, t, &c, b.mem + (f % 16) as usize * 0x400, b.mem + 0x10000 + b.turn * ROOM7, [at.0 - 165.0 - 12.0, at.1 - SHEET7.1 / 2.0, SHEET7.0, SHEET7.1], (pw, ph, 896), (ink[3] / 0.2).min(1.0)))
}
const LONG7: [&str; 4] = ["Both teams", "Enemy team", "Your team", "Off"];
/// The table of one of the interface's flat draws, its matrix, its corners and its colour; None: not one of those.
unsafe fn flat(r: &pm4::Regs) -> Option<(*const u32, Vec<f32>, Vec<f32>, Vec<f32>)> {
    let s = &r.sh; let table = s[0x4e] as u64 | (s[0x4f] as u64 & 0xff) << 32; if s[0x0c] as u64 | (s[0x0d] as u64 & 0xff) << 32 != table + 0x40 { return None } let t = pm4::cpu(table, 0xc0)? as *const u32;
    let words = |i: usize, n: usize| { let a = *t.add(i) as u64 | (*t.add(i + 1) as u64 & 0xffff) << 32; if *t.add(i + 1) >> 16 & 0x3fff != 16 { return None } pm4::cpu(a, n * 4).map(|p| std::slice::from_raw_parts(p as *const f32, n).to_vec()) }; Some((t, words(0, 16)?, words(8, 16)?, words(32, 4)?))
}
/// The same draw with our picture at x, y, w, h. `m`: a corner of our own for this frame's constants (four frames may still be on their way).
unsafe fn sheet(r: &pm4::Regs, d: &pm4::Draw, t: *const u32, c: &[f32], m: usize, pic: usize, at: [f32; 4], (pw, ph, pitch): (usize, usize, u32), fade: f32) -> (pm4::Regs, pm4::Draw) {
    std::ptr::copy_nonoverlapping(t, m as *mut u32, 48); let t = m as *mut u32; let [x, y, w, h] = at;
    let k0 = (m + 0x100) as *mut f32; for i in 0..16 { *k0.add(i) = c[i]; } *k0 = 1.0; *k0.add(5) = 1.0; *k0.add(3) = x.round(); *k0.add(7) = y.round(); for i in 16..19 { *k0.add(i) = 1.0; } *k0.add(19) = fade;
    let v = (m + 0x200) as *mut f32; for (i, x) in [0.0, 0.0, 0.0, 0.0, 0.0, h, 0.0, 1.0, w, h, 1.0, 1.0, w, 0.0, 1.0, 0.0].into_iter().enumerate() { *v.add(i) = x; }
    let ix = (m + 0x300) as *mut u16; for (i, x) in [0u16, 1, 2, 0, 2, 3].into_iter().enumerate() { *ix.add(i) = x; }
    for (i, a, n) in [(0, m + 0x100, 4u32), (8, m + 0x200, 4), (32, m + 0x140, 1)] { *t.add(i) = a as u32; *t.add(i + 1) = *t.add(i + 1) & 0xffff_0000 | (a >> 32) as u32 & 0xffff; *t.add(i + 2) = n; }
    let p = [(pic >> 8) as u32, (pic >> 40) as u32 & 0xff | 0x00a0_0000, (pw as u32 - 1) | (ph as u32 - 1) << 14 | 4 << 28, 0xd080_0fac, (pitch - 1) << 13, 0, 0, 0]; for (i, x) in p.into_iter().enumerate() { *t.add(16 + i) = x; }
    let mut n = pm4::Regs { ctx: r.ctx.clone(), sh: r.sh.clone(), uc: r.uc.clone(), cfg: r.cfg.clone() }; n.sh[0x4e] = m as u32; n.sh[0x4f] = (m >> 32) as u32; n.sh[0x0c] = (m + 0x40) as u32; n.sh[0x0d] = ((m + 0x40) >> 32) as u32;
    (n, pm4::Draw { index: (m + 0x300) as u64, index_size: 2, base_vertex: 0, ..*d })
}
/// The name card at the top right of the menu lies on a plain dark sheet (474 x 96 in a picture of its own), as the game finds nobody's emblem for it: the emblem's wide picture (user/banner.bin, from the server) goes in the sheet's place.
unsafe fn card(r: &pm4::Regs, d: &pm4::Draw) -> Option<(pm4::Regs, pm4::Draw)> {
    static HAVE: Mutex<(u64, Option<std::time::SystemTime>, usize, usize, bool)> = Mutex::new((0, None, 0, 0, false)); const ROOM: usize = 512 * 96 * 4;
    let (t, c, v, ink) = flat(r)?; let near = |a: f32, b: f32| (a - b).abs() < 0.6; if !near(v[8], 474.0) || !near(v[9], 96.0) || !near(c[3], 6.0) || !near(c[7], 6.0) || (ink[0] * 255.0).round() != 5.0 || (ink[1] * 255.0).round() != 5.0 || (ink[2] * 255.0).round() != 10.0 { return None }
    let mut h = HAVE.lock().ok()?; let now = GetTickCount64();
    if h.0 == 0 || now > h.0 + if SHOWN.load(Relaxed) == 2 { 60 } else { 500 } { h.0 = now; let f = worn_file("banner.bin"); let at = std::fs::metadata(&f).and_then(|m| m.modified()).ok(); if at != h.1 { h.1 = at; let b = std::fs::read(&f).unwrap_or_default(); h.4 = b.len() == 474 * 96 * 4;
        if h.4 { if h.2 == 0 { h.2 = mem::low(0x10000 + 4 * ROOM, 0x10000, 0x3000, 4) as usize; if h.2 == 0 { h.4 = false; return None } } h.3 = (h.3 + 1) % 4; let a = h.2 + 0x10000 + h.3 * ROOM; for y in 0..96 { std::ptr::copy_nonoverlapping(b.as_ptr().add(y * 474 * 4), (a + y * 2048) as *mut u8, 474 * 4); } mem::RENEWED.lock().unwrap().push((a, a + ROOM)); l!("PAGES the emblem's wide picture lies on the name card"); } } }
    if !h.4 { return None } SWAPPED.store(true, Relaxed); Some(sheet(r, d, t, &c, h.2 + (pm4::pictures() as usize % 16) * 0x400, h.2 + 0x10000 + h.3 * ROOM, [6.0, 6.0, 474.0, 96.0], (474, 96, 512), ink[3]))
}
/// The draw just handed out goes in the place of the game's own, not before it.
pub static SWAPPED: AtomicBool = AtomicBool::new(false);
/// Is this draw LAUNCH's black sheet? Then the draw of our button, which goes before it.
pub unsafe fn hang(r: &pm4::Regs, d: &pm4::Draw) -> Option<(pm4::Regs, pm4::Draw)> {
    if FLAT.load(Relaxed) && matches!(AT.load(Relaxed), SETTINGS | ROSTER) { boxes(r, d); }
    if d.count != 6 { return None } message::look(r, d); if let Some(x) = card(r, d) { return Some(x) } if friends::on() && !open() && mouse::pointing() { if let Some(x) = friends::hang(r, d) { return Some(x) } } if !covered() && mouse::pointing() { if AT.load(Relaxed) == ROSTER { if let Some(x) = hang6(r, d) { return Some(x) } } if !open() { if let Some(x) = hang7(r, d) { return Some(x) } } if ORBIT.load(Relaxed) != 2 { return hang4(r, d) } }
    if ORBIT.load(Relaxed) != 2 { return None } let (t, c, v, ink) = flat(r)?; if ink[0] != 0.0 || ink[1] != 0.0 || ink[2] != 0.0 || !(0.0..=0.5).contains(&ink[3]) || (c[0] - 1.0).abs() > 0.05 || v[0] != 0.0 || v[1] != 0.0 { return None } let (w, h) = (v[8], v[9]); let more = w - 365.0; if !(0.0..=6.5).contains(&more) || (h - 53.0 - more).abs() > 0.6 { return None }
    if !launching() { return None } let hot = over(); let mut b = HUNG.lock().ok()?; if b.mem == 0 { b.mem = mem::low(0x20000 + TURNS * ROOM, 0x10000, 0x3000, 4) as usize; if b.mem == 0 { return None } l!("PAGES the bots button hangs on LAUNCH at {},{}", c[3], c[7]); }
    { static LIT: AtomicU32 = AtomicU32::new(9); let n = (more > 3.0) as u32; if LIT.swap(n, Relaxed) != n { l!("PAGES LAUNCH lit {n}, cursor {:?}", mouse::CURSOR.lock().map(|c| (c.0, c.1)).ok()); } }
    let f = pm4::pictures() as u64; if b.frame != f { b.hover = (b.hover + if hot { 6.0 } else { -6.0 } / pace::rate() as f32).clamp(0.0, 1.0); } b.frame = f; b.at = (c[3] + w * c[0] / 2.0, c[7] + h * c[5] / 2.0 - UP_BY);
    let k = WIDE.load(Relaxed) as f32 / 1920.0; let (pw, ph) = (((SHEET.0 * k).round() as usize).min(448), ((SHEET.1 * k).round() as usize).min(96)); let key = (pw as u32, way() + 4 * chosen::alone() as usize, (b.hover * 10.0).round() as u32, ATLAS.lock().unwrap().len());
    if b.key != key { b.key = key; b.turn = (b.turn + 1) % TURNS; let a = b.mem + 0x10000 + b.turn * ROOM; let hot = b.hover; let (mx, my) = (pw as f32 / 2.0, ph as f32 / 2.0); let one = Plate { at: (mx, my), half: (184.5 * k, 28.5 * k), hot, fill: true, solid: false, figure: false, dark: false, words: vec![("BOTS", mx - 160.0 * k, -1, 0.5 + 0.25 * hot, 5), (says(way(), chosen::alone()), mx + 160.0 * k, 1, 0.8 + 0.2 * hot, 5)] };
        face(pw, ph, 448, k, &[one], std::slice::from_raw_parts_mut(a as *mut u8, 448 * ph * 4)); mem::RENEWED.lock().unwrap().push((a, a + ROOM)); }
    let at = [b.at.0 - SHEET.0 / 2.0, b.at.1 - SHEET.1 / 2.0, SHEET.0, SHEET.1]; Some(sheet(r, d, t, &c, b.mem + (f % 16) as usize * 0x400, b.mem + 0x10000 + b.turn * ROOM, at, (pw, ph, 448), (ink[3] / 0.2).min(1.0)))
}
/// Where a piece of the interface goes in a picture that is stretched afterwards: x becomes o[0] * x + o[1], y becomes o[2] * y + o[3] (1920 x 1080). See place.rs.
/// The menus' scenery behind the character is a stack of flat sheets, laid straight on the picture by a small shader of their own before the interface comes: a colour, the map, four rings and the sign of the class.
/// The first two cover everything and still do; the others keep their shape like the interface before them (the stretched Titan sign, seen by the user, 27 Dec 2026).
pub unsafe fn scenery(r: &pm4::Regs, d: &pm4::Draw) -> Option<[f32; 4]> {
    static KNOWN: Mutex<Vec<(u32, bool)>> = Mutex::new(Vec::new()); let vs = r.sh[0x48]; let mut k = KNOWN.lock().unwrap();
    let is = match k.iter().find(|x| x.0 == vs) { Some(x) => x.1, None => { let c = pm4::cpu(((r.sh[0x49] as u64 & 0xff) << 32 | vs as u64) << 8, 0x68)? as *const u32; let c = std::slice::from_raw_parts(c, 26); let h = c.iter().fold(0xcbf29ce4u32, |h, w| (h ^ w).wrapping_mul(0x01000193)); if h == SCENERY { l!("FLAT the menus' scenery is drawn by {vs:x}"); } if FLAT.load(Relaxed) { l!("FLAT shader {vs:x} is {h:x}"); } if k.len() > 400 { k.clear(); } k.push((vs, h == SCENERY)); h == SCENERY } };
    drop(k); if !is || d.index_size != 2 { return None } let t = pm4::cpu(r.sh[0x4e] as u64 | (r.sh[0x4f] as u64 & 0xff) << 32, 0x20)? as *const u32; let (at, step) = (*t.add(4) as u64 | (*t.add(5) as u64 & 0xffff) << 32, (*t.add(5) >> 16 & 0x3fff) as u64); if step != 20 { return None }
    let i = pm4::cpu(d.index, 12)? as *const u16; let (mut lo, mut hi) = ([f32::MAX; 2], [f32::MIN; 2]); for n in 0..6 { let p = pm4::cpu(at + step * *i.add(n) as u64, 8)? as *const f32; for (a, q) in [960.0 + 960.0 * *p, 540.0 - 540.0 * *p.add(1)].into_iter().enumerate() { lo[a] = lo[a].min(q); hi[a] = hi[a].max(q); } }
    if FLAT.load(Relaxed) { l!("FLAT sheet at {lo:?} {hi:?}"); } if !lo.iter().chain(&hi).all(|x| x.is_finite()) { return None } Some(place::place(view::squeeze(), Some((lo, hi))))
}
const SCENERY: u32 = 0x734bd1a3;
/// A panel with things on it that is wider than the screen (the band over a fallen player's picture, 2115 points): the game paints it as a picture of its own and lays that on, point for point. In a wide window it is no backdrop to be
/// stretched, its writing would be with it (seen by the user, 27 Dec 2026). It keeps its shape in the middle, and its plain ends run on to the picture's edges: each piece is a place and what may be seen of it, across.
pub unsafe fn band(r: &pm4::Regs, d: &pm4::Draw) -> Option<[([f32; 4], [f32; 2]); 3]> {
    let k = view::squeeze().0; if k >= 1.0 || d.count != 6 { return None } let (lo, hi) = corners(r, d)?; if lo[0] > 0.0 || hi[0] < 1920.0 || hi[1] - lo[1] > 700.0 { return None }
    let t = r.sh[0x4e] as u64 | (r.sh[0x4f] as u64 & 0xff) << 32; let t = pm4::cpu(t, 0x60)? as *const u32; let (at, size) = (*t.add(17), *t.add(18)); if at >> 20 & 0x3f == 0 || ((size & 0x3fff) as f32 + 1.0 - (hi[0] - lo[0])).abs() > 1.5 { return None }
    let s = |x: f32| 960.0 + (x - 960.0) * k; let m = s(PLAIN) / PLAIN; Some([([k, 960.0 * (1.0 - k), 1.0, 0.0], [s(PLAIN), s(1920.0 - PLAIN)]), ([m, 0.0, 1.0, 0.0], [0.0, s(PLAIN)]), ([m, 1920.0 * (1.0 - m), 1.0, 0.0], [s(1920.0 - PLAIN), 1920.0])])
}
/// So much of such a panel at either side of the screen is plain colour: the sign at the left begins at 93, the card at the right ends at 1819.
const PLAIN: f32 = 72.0;
pub unsafe fn settled(r: &pm4::Regs, d: &pm4::Draw) -> [f32; 4] { let e = corners(r, d); if FLAT.load(Relaxed) { note(r, d, &e); } place::place(view::squeeze(), e) }
/// Where a piece lies. Without a list of corners (three or four of them, made by the program itself) it is a step over the whole picture; every one in the frame lists of 23 to 26 Dec 2026 was, and what the table holds then is left over from another piece.
/// Else the table has the piece's matrix, the size of the picture it goes into, the corners; pieces with a picture over them (the menu's cursor, the sheen across a loading picture) have that picture's matrix first. Until 27 Dec 2026
/// that one was taken for the piece's own, and a sheen as wide as the window was drawn as if it were a small thing in the middle.
unsafe fn corners(r: &pm4::Regs, d: &pm4::Draw) -> Option<([f32; 2], [f32; 2])> {
    const WHOLE: Option<([f32; 2], [f32; 2])> = Some(([0.0; 2], [1920.0, 1080.0])); let few = matches!(d.count, 3 | 4); if few && d.index == 0 { return WHOLE } if !few && d.count != 6 { return None }
    let read = || { let table = r.sh[0x4e] as u64 | (r.sh[0x4f] as u64 & 0xff) << 32; let t = pm4::cpu(table, 0x40)? as *const u32;
        let words = |i: usize, n: usize| { let a = *t.add(4 * i) as u64 | (*t.add(4 * i + 1) as u64 & 0xffff) << 32; let s = (*t.add(4 * i + 1) >> 16 & 0x3fff) as usize; if a == 0 || !(12..=64).contains(&s) || s % 4 != 0 { return None } pm4::cpu(a, n * s).map(|p| (std::slice::from_raw_parts(p as *const f32, n * s / 4), s / 4)) };
        let size = |i: usize| words(i, 1).is_some_and(|(v, _)| v.len() > 3 && v[..4] == [1920.0, 1080.0, 960.0, 540.0]); let m = if !size(1) && size(2) { 1 } else { 0 };
        let ((c, cs), (v, vs)) = (words(m, 4)?, words(m + 2, 4.min(d.count as usize))?); if cs != 4 { return None } let (mut lo, mut hi) = ([f32::MAX; 2], [f32::MIN; 2]);
        for p in v.chunks_exact(vs) { let (x, y) = (p[0], p[1]); for (a, q) in [c[0] * x + c[1] * y + c[3], c[4] * x + c[5] * y + c[7]].into_iter().enumerate() { lo[a] = lo[a].min(q); hi[a] = hi[a].max(q); } }
        lo.iter().chain(&hi).all(|x| x.is_finite()).then_some((lo, hi)) }; let e = read(); if few { e.or(WHOLE) } else { e }
}
/// `flat 1` with the settings page open: every flat piece of one picture, for hanging something on them.
unsafe fn boxes(r: &pm4::Regs, d: &pm4::Draw) { static N: AtomicU32 = AtomicU32::new(0); static F: AtomicU64 = AtomicU64::new(0); let f = kmd::frames() as u64; let was = F.load(Relaxed); if was != f { if was != 0 && f < was + 120 { return } F.store(f, Relaxed); N.store(0, Relaxed); } if d.count > 200 { return }
    let Some((lo, hi)) = extent(r, d) else { return }; let s = &r.sh; let table = s[0x4e] as u64 | (s[0x4f] as u64 & 0xff) << 32; let Some(t) = pm4::cpu(table, 0xc0) else { return }; let t = std::slice::from_raw_parts(t as *const u32, 48);
    let at = |i: usize, n: usize| { let a = t[i] as u64 | (t[i + 1] as u64 & 0xffff) << 32; pm4::cpu(a, n * 4).map(|p| std::slice::from_raw_parts(p as *const f32, n).to_vec()) }; l!("BOX {} n{} {:.0?}..{:.0?} vs {:x} ps {:x} sc {:x?} ink {:?} pic {:x} {:x} strides {:x} {:x} fetch {}", N.fetch_add(1, Relaxed), d.count, lo, hi, s[0x48], s[0x08], (r.ctx[0x90], r.ctx[0x91], r.ctx[0x94], r.ctx[0x95]), at(32, 4), t[16], t[18], t[1] >> 16, t[9] >> 16, (s[0x0c] as u64).wrapping_sub(table & 0xffff_ffff)); }
/// `flat` on the live link: every new sort of flat piece in the log, with where it goes.
pub static FLAT: AtomicBool = AtomicBool::new(false);
unsafe fn note(r: &pm4::Regs, d: &pm4::Draw, e: &Option<([f32; 2], [f32; 2])>) {
    static SEEN: Mutex<Vec<(u32, u32, u32, bool)>> = Mutex::new(Vec::new()); let k = (d.count, r.sh[0x48], r.sh[0x08], e.is_some()); let mut s = SEEN.lock().unwrap(); if s.contains(&k) || s.len() > 200 { return } s.push(k); let table = r.sh[0x4e] as u64 | (r.sh[0x4f] as u64 & 0xff) << 32; let t: Vec<u32> = pm4::cpu(table, 0x40).map_or(vec![], |p| std::slice::from_raw_parts(p as *const u32, 16).to_vec());
    let first = |i: usize| { let a = *t.get(i)? as u64 | (*t.get(i + 1)? as u64 & 0xffff) << 32; pm4::cpu(a, 64).map(|p| std::slice::from_raw_parts(p as *const f32, 16).to_vec()) }; l!("FLAT count {} vs {:x} ps {:x} at {e:?} frame {} | user {:x?} | {:x?} | {:?} | {:?}", d.count, k.1, k.2, kmd::frames(), &r.sh[0x4c..0x54], t, first(0), first(8));
}
unsafe fn extent(r: &pm4::Regs, d: &pm4::Draw) -> Option<([f32; 2], [f32; 2])> {
    if d.count == 3 || d.count == 4 { return Some(([0.0; 2], [1920.0, 1080.0])) } if d.count != 6 { return None }
    let table = r.sh[0x4e] as u64 | (r.sh[0x4f] as u64 & 0xff) << 32; let t = pm4::cpu(table, 0x30)? as *const u32;      // the matrix first, the corners third; how far apart the corners lie differs (12 for a fade, 16, 20 for text)
    let words = |i: usize, n: usize| { let a = *t.add(i) as u64 | (*t.add(i + 1) as u64 & 0xffff) << 32; let s = (*t.add(i + 1) >> 16 & 0x3fff) as usize; if !(12..=64).contains(&s) || s % 4 != 0 { return None } pm4::cpu(a, n * s).map(|p| (std::slice::from_raw_parts(p as *const f32, n * s / 4), s / 4)) };
    let ((c, cs), (v, vs)) = (words(0, 4)?, words(8, 4)?); if cs != 4 { return None } let (mut lo, mut hi) = ([f32::MAX; 2], [f32::MIN; 2]);
    for i in 0..4 { let (x, y) = (v[vs * i], v[vs * i + 1]); for (a, q) in [c[0] * x + c[1] * y + c[3], c[4] * x + c[5] * y + c[7]].into_iter().enumerate() { lo[a] = lo[a].min(q); hi[a] = hi[a].max(q); } }
    if lo.iter().chain(&hi).all(|x| x.is_finite()) { Some((lo, hi)) } else { None }
}
fn next_way(d: i32) { set_way(after(way(), d, false)) }
/// Where everybody fights alone there is no team to fill: the button on the launch screen says only whether bots come, and a press turns them on or off (30 Dec 2026: BOTH TEAMS on Rumble).
fn after(w: usize, d: i32, alone: bool) -> usize { if alone { if w == 3 { 0 } else { 3 } } else { (w as i32 + d).rem_euclid(4) as usize } }
fn says(w: usize, alone: bool) -> &'static str { if alone && w != 3 { "ON" } else { WAYS[w].1 } }
#[cfg(test)] mod bots { use super::*;
    #[test] fn with_teams() { assert_eq!((0..4).map(|w| says(w, false)).collect::<Vec<_>>(), ["BOTH TEAMS", "ENEMY TEAM", "YOUR TEAM", "OFF"]); assert_eq!((0..4).map(|w| after(w, 1, false)).collect::<Vec<_>>(), [1, 2, 3, 0]); assert_eq!(after(0, -1, false), 3); }
    #[test] fn everybody_alone() { assert_eq!((0..4).map(|w| says(w, true)).collect::<Vec<_>>(), ["ON", "ON", "ON", "OFF"]); assert_eq!((0..4).map(|w| after(w, 1, true)).collect::<Vec<_>>(), [3, 3, 3, 0]); }
}
fn set_way(w: usize) { WAY.store(w as u32, Relaxed); let _ = std::fs::write(worn_file("lineup.txt"), WAYS[w].0); l!("PAGES bots: {}", WAYS[w].0); touch(); }
// ---- the pages ----
#[derive(Clone, PartialEq, Debug)] enum Act { Tab(u32), Key(usize), Flip(usize), Video(usize, i32), Speed(usize, i32), Preset(bool), Pad(usize, i32), Button(usize), Afresh(bool), Close, Keep, Wear(String), Drop(String), Over(String), Slot(usize), Cat(usize), Other, Kind(i32), Year(u8), Turn(i32), Item(usize), Roll(usize, usize), Stat(usize, i32), Light(i32), Make(bool), Lock, Stow, Break, Bots(i32), Friend(i32), Begin(usize), Type(usize), Put(char), Fold(usize), Copy(u32), Find, Name(String), Tell(u32), Party(usize, i32), Supply(u32), Stats(usize, i32), Bars, Bar(usize, i32), Most, Spread, Back }
const FIND: usize = 9;      // State.typing: the search line above a list, not one of YOU
const NAME: usize = 8;      // the same: a loadout's name
const TELL: usize = 7;      // the same: what was wrong (report.rs)
const ROWS: usize = 8;      // loadouts on one page
/// Emotes, shaders, vehicles, emblems: nothing to roll, so everything there is stands beside the one that is looked at (until 27 Dec 2026 one click more, and more than half the page empty).
const SIDE: usize = 10;
/// Armor and shaders: the own character stands in the middle, as on the game's page, and wears what is looked at (tryon.rs). The lists stand to the right of it.
fn figure(s: &State) -> bool { s.ltab == 1 && matches!(SLOTS[s.slot].1, 1..=5 | 13) }
/// How many stand beside each other in the narrow list.
fn side(s: &State) -> usize { if figure(s) { 7 } else { SIDE } }
fn beside(s: &State) -> bool { s.ltab == 1 && s.item.is_some_and(|k| book().items.get(k).is_some_and(|i| LOOKS.contains(&i.place) && i.nodes.is_empty())) }
fn per(s: &State) -> usize { if s.ltab == 0 { ROWS } else if beside(s) || figure(s) { side(s) * LINES } else { COLS * LINES } }
/// Signs to click while a name is being written: few people have them on a keyboard. All of them fit into a gamertag (user::code).
const PICK: &str = "★☆♥♦♠•◊∞☠†‡™®©ΩƒØøÐðÞþßłÅåÆæŒœÇçÀàÁáÂâÄäÉéÈèÊêËëÍíÎîÏïÑñÓóÖöÚúÜü×§¶«»¡¿";
/// bars: the tiers somebody sets for all that is worn, while that page is open (Can). back: there is a way back from what was applied there. deep: how far one has gone into a place: 0 what lies in it, 1 the list behind "Choose another", 2 something picked there. B goes back one step, as in the game's own menus. rename: a loadout's name, before and now. asked: which of the controller's buttons is being chosen, since when, and what was down at the last look. light: how much Light somebody wants on what is looked at, if less than it would have.
#[derive(Clone)] struct State { ltab: u32, slot: usize, kind: usize, year: u8, first: usize, item: Option<usize>, seeds: [u8; 8], on: Vec<u8>, tab: u32, at: (f32, f32), was: [bool; 14], wait: bool, sure: Option<String>, said: String, me: Option<[String; 3]>, typing: Option<usize>, fold: Option<usize>, find: String, deep: u8, sure_at: Option<std::time::Instant>, rename: Option<(String, String)>, asked: Option<(usize, std::time::Instant, [bool; padset::ALL])>, light: Option<i32>, bars: Option<[i32; 3]>, back: bool }
const START: State = State { ltab: 0, slot: 0, kind: 0, year: 0, first: 0, item: None, seeds: [0; 8], on: vec![], tab: 0, at: (960.0, 540.0), was: [false; 14], wait: false, sure: None, said: String::new(), me: None, typing: None, fold: None, find: String::new(), deep: 0, sure_at: None, rename: None, asked: None, light: None, bars: None, back: false };
static NOW: Mutex<State> = Mutex::new(START); static CHANGED: AtomicU64 = AtomicU64::new(1);
fn touch() { CHANGED.fetch_add(1, Relaxed); }
/// Something the page shows has changed elsewhere.
pub fn again() { touch(); }
/// Name, clan and clan tag, and how long each may be. They live in user/player.json, which the server writes (order "you").
const FOLDS: [(&str, &str); 6] = [("Keys", "what every key and mouse button does"), ("Mouse", "sensitivity, aiming, holding or toggling"), ("Look", "how fast the stick turns the view, its curve, inverting"), ("Dead zones", "of both sticks, with a picture of them"), ("Triggers and vibration", "where they begin and end, how strong"), ("Buttons", "what every button of the controller does")];
const YOU: [(&str, usize); 3] = [("Name", 15), ("Clan", 26), ("Clan tag", 4)];
static MINE: Mutex<Option<String>> = Mutex::new(None);      // player.json as it was last read
fn known() -> bool { let r = calm(&worn_file("player.json")); if gone(&r) { return true } if let Ok(t) = r { *MINE.lock().unwrap() = Some(t); } MINE.lock().unwrap().is_some() }
fn me() -> [String; 3] {
    let r = calm(&worn_file("player.json")); let t = if gone(&r) { String::new() } else { if let Ok(t) = r { *MINE.lock().unwrap() = Some(t); } MINE.lock().unwrap().clone().unwrap_or_default() }; let get = |k: &str| { let Some(i) = t.find(&format!("\"{k}\"")) else { return String::new() }; let r = &t[i + k.len() + 2..]; let Some(a) = r.find('"') else { return String::new() }; let mut o = String::new(); let mut c = r[a + 1..].chars();
        while let Some(x) = c.next() { match x { '"' => break, '\\' => match c.next() { Some('u') => { let h: String = c.by_ref().take(4).collect(); if let Some(x) = u32::from_str_radix(&h, 16).ok().and_then(char::from_u32) { o.push(x); } } Some(x) => o.push(x), None => break }, x => o.push(x) } } o };
    [user::own(), get("clan"), get("tag")]
}
pub fn typing() -> bool { static LAST: AtomicBool = AtomicBool::new(false); if !open() { return false } if let Ok(s) = NOW.try_lock() { LAST.store(s.typing.is_some(), Relaxed); } LAST.load(Relaxed) }
/// A key while a line is being written (the window's thread, before anything else sees it). True: it was for here.
pub unsafe fn typed(msg: u32, wp: usize) -> bool {
    if !open() || !matches!(msg, 0x100 | 0x101 | 0x102 | 0x104 | 0x105) { return false } let Ok(mut s) = NOW.lock() else { return false }; let Some(i) = s.typing else { let ours = OPEN.load(Relaxed) == 1 && s.tab == 5 && friends::on(); drop(s); return ours && friends::star::typed(msg, wp) }; if matches!(msg, 0x100 | 0x104) && (0x70..=0x87).contains(&wp) { return false }
    if i == NAME { if msg == 0x102 { let z = &mut *s; match wp { 13 | 9 => { z.typing = None; z.wait = true; named(z); } 27 => { z.typing = None; z.wait = true; z.rename = None; } _ => if let Some((_, n)) = z.rename.as_mut() { if wp == 8 { n.pop(); } else { let q = if wp == 22 { pasted() } else { char::from_u32(wp as u32).map(String::from).unwrap_or_default() }; for c in q.chars() { if n.chars().count() < 24 && may(1, c) && (c != ' ' || !n.is_empty()) { n.push(c); } } } } } } drop(s); touch(); return true }
    if i == FIND { if msg == 0x102 { match wp { 8 => { s.find.pop(); } 13 | 9 => { s.typing = None; s.wait = true; } 27 => { s.find.clear(); s.typing = None; s.wait = true; } 22 => { let q: String = pasted().chars().filter(|c| !c.is_control()).take(28).collect(); s.find = q; } c => if let Some(c) = char::from_u32(c as u32).filter(|c| !c.is_control()) { if s.find.chars().count() < 28 && (c != ' ' || !s.find.is_empty()) { s.find.push(c); } } } s.first = 0; } drop(s); touch(); return true }
    if i == TELL { if msg == 0x102 { if let Ok(mut f) = report::FORM.lock() { match wp { 8 => { f.text.pop(); } 13 | 9 | 27 => { s.typing = None; s.wait = true; } _ => { let q = if wp == 22 { pasted() } else { char::from_u32(wp as u32).map(String::from).unwrap_or_default() }; for c in q.chars() { if f.text.chars().count() < report::LONGEST && !c.is_control() && (c as u32) < 0x10000 && (c != ' ' || !f.text.is_empty()) { f.text.push(c); } } } } } } drop(s); touch(); return true }
    let State { me: Some(l), .. } = &mut *s else { return false }; match (msg, wp) {
        (0x102, 8) => { l[i].pop(); } (0x102, 9) => { s.typing = Some((i + 1) % 3); } (0x102, 13) => { s.typing = None; s.wait = true; keep(&mut s); } (0x102, 27) => { s.typing = None; s.wait = true; s.me = Some(me()); }
        (0x102, 22) => { for c in pasted().chars() { if l[i].chars().count() < YOU[i].1 && may(i, c) && (c != ' ' || !l[i].is_empty()) { l[i].push(c); } } }      // Ctrl+V
        (0x102, c) => { let c = char::from_u32(c as u32).unwrap_or(' '); if l[i].chars().count() < YOU[i].1 && may(i, c) && (c != ' ' || !l[i].is_empty()) { l[i].push(c); } } _ => {} } drop(s); touch(); true
}
/// Name (0): what the game can carry (user::code), but not what its identity is written with. Clan and tag: any letter, one that the game's font lacks is drawn by Windows. No letters above U+FFFF (emoji): the game's texts have 16 bits a letter.
fn may(i: usize, c: char) -> bool { !c.is_control() && !matches!(c, '"' | '\\' | '@') && (c as u32) < 0x10000 && !(0xe000..0xf900).contains(&(c as u32)) && !(0x200b..=0x200f).contains(&(c as u32)) && !(0x2028..=0x202e).contains(&(c as u32)) && c != '\u{feff}' && (i > 0 || user::code(c).is_some() && (!c.is_ascii() || c.is_ascii_alphanumeric() || matches!(c, ' ' | '-' | '_' | '\'' | '.'))) }
pub fn pasted() -> String { unsafe {
    #[link(name = "user32")] extern "system" { fn OpenClipboard(w: usize) -> i32; fn GetClipboardData(f: u32) -> usize; fn CloseClipboard() -> i32; } extern "system" { fn GlobalLock(h: usize) -> *const u16; fn GlobalUnlock(h: usize) -> i32; }
    if OpenClipboard(0) == 0 { return String::new() } let h = GetClipboardData(13); let mut o = String::new(); if h != 0 { let p = GlobalLock(h); if !p.is_null() { let mut n = 0; while n < 200 && *p.add(n) != 0 { n += 1; } o = String::from_utf16_lossy(std::slice::from_raw_parts(p, n)).lines().next().unwrap_or("").into(); GlobalUnlock(h); } } CloseClipboard(); o
} }
/// What was written goes to the server (for the others and the next start) and into the running game.
fn keep(s: &mut State) {
    let Some(l) = s.me.as_mut() else { return }; for x in l.iter_mut() { *x = x.trim().to_string(); } let was = me(); if l[0].is_empty() { l[0] = was[0].clone(); } if *l == was { s.said.clear(); return }
    if l[0] != was[0] { *user::NEW.lock().unwrap() = Some(l[0].clone()); if user::told().is_none() { rename::now(&user::coded(&was[0]), &user::coded(&l[0])); } } order(&format!("you {}\t{}\t{}", l[0], l[1], l[2])); s.said = "Saved.".into();
}
/// The mouse, while a page of ours is open.
/// The cursor has not moved since the page or the part of it turned: then it points at nothing on purpose.
static STILL: AtomicBool = AtomicBool::new(false);
pub fn moved(x: f32, y: f32) { if x != 0.0 || y != 0.0 { STILL.store(false, Relaxed); if let Ok(mut s) = NOW.try_lock() { s.at = within(s.at.0 + x, s.at.1 + y); } touch(); } }
/// Where the cursor may be: the game keeps its own off the edges and the two bars. Over orbit there are none, and "Back" lies down there.
fn within(x: f32, y: f32) -> (f32, f32) { let bare = friends::BARE.load(Relaxed); (x.clamp(48.0, 1872.0), y.clamp(if bare { 48.0 } else { 102.0 }, if bare { 1032.0 } else { 996.0 })) }
/// `cursor X Y` on the live link.
pub fn place(x: f32, y: f32) { STILL.store(false, Relaxed); if let Ok(mut s) = NOW.try_lock() { s.at = within(x, y); } touch(); }
/// Where the content lies; the page itself is everything between the game's own bar above and its hints below.
const PANELS: [[f32; 4]; 4] = [[0.0; 4], [300.0, 118.0, 1320.0, 846.0], [130.0, 96.0, 1660.0, 890.0], [130.0, 96.0, 1660.0, 890.0]]; const TOP: f32 = 102.0; const PAGE: [f32; 4] = [0.0, 0.0, 1920.0, 1056.0]; const FOOT: f32 = 996.0; /* below it: the bar with the game's hints. Those of the game's page under ours (damage types, lock, Xbox help) do nothing there and are covered; "Dismiss" beside them stays */ const HINTS: [f32; 2] = [1360.0, 1668.0]; const TITLE: [f32; 2] = [150.0, 520.0]; /* the Enclave's name */      /* down to TOP: the game's bar, as it was when the page opened */ const PLATE: [f32; 4] = [1350.0, 102.0, 474.0, 42.0];
/// Our colours on the game's background: most are glass. Colour, strength.
fn glass(c: [u8; 3]) -> ([u8; 3], f32) { match c { ROW => ([255; 3], 0.09), HOT => ([255; 3], 0.26), LINE => ([255; 3], 0.38), DARK => ([0; 3], 0.34), SHADE => ([0; 3], 0.20), DEEP => ([0; 3], 0.48), EDGE => ([255; 3], 0.40), TIP => (TIP, 0.95), _ => (c, 1.0) } }
// The game's picture at the moment a page opens: washed out it is the page's background, as it is it is what the page fades in over.
static BACK: Mutex<(u32, u32, Vec<u8>, Vec<u8>, u64, Vec<u8>)> = Mutex::new((0, 0, Vec::new(), Vec::new(), 0, Vec::new())); static FRESH: AtomicBool = AtomicBool::new(false);      // the last of BACK: the same with the window for the own character, see around()
/// The width a background is being made for (0: none), and which one it is: an older one that comes late is dropped.
static MAKES: AtomicU32 = AtomicU32::new(0); static TURN: AtomicU64 = AtomicU64::new(0);
pub fn wants_back(w: u32) -> bool { open() && (!FRESH.load(Relaxed) || MAKES.load(Relaxed) != w && BACK.lock().is_ok_and(|b| b.0 != w)) }
/// Washing it out takes 13 ms here and several times that on a small PC, and the game stood still for it when the Enclave opened. Now only the copy is made in the picture's time; until the rest is done the game's own page stays.
pub fn back(w: u32, h: u32, p: &[u8]) { let clock = std::time::Instant::now(); FRESH.store(true, Relaxed); MAKES.store(w, Relaxed); let turn = TURN.fetch_add(1, Relaxed) + 1; if let Ok(mut g) = BACK.lock() { g.0 = 0; } let mut q = vec![0u8; p.len()]; let part = (p.len() / 4).div_ceil(4) * 4; if part > 0 { std::thread::scope(|s| { for (o, i) in q.chunks_mut(part).zip(p.chunks(part)) { s.spawn(move || o.copy_from_slice(i)); } }); } cost("fetched", clock);
    std::thread::spawn(move || { if std::panic::catch_unwind(|| back1(w, h, &q, turn)).is_err() { l!("PAGES no background"); } if TURN.load(Relaxed) == turn { MAKES.store(0, Relaxed); } }); }
/// The page is drawn narrower like the rest of the interface: what lies behind it is taken from there.
fn back1(w: u32, h: u32, p: &[u8], turn: u64) { let (kx, ky) = view::squeeze(); if (kx, ky) == (1.0, 1.0) { return back_(w, h, p, turn) } let (cx, cy) = (w as f32 / 2.0, h as f32 / 2.0); let mut q = vec![255u8; p.len()]; let xs: Vec<usize> = (0..w).map(|x| ((cx + (x as f32 + 0.5 - cx) * kx) as usize).min(w as usize - 1) * 4).collect();
    for y in 0..h as usize { let r = ((cy + (y as f32 + 0.5 - cy) * ky) as usize).min(h as usize - 1) * w as usize * 4; for (x, f) in xs.iter().enumerate() { let o = (y * w as usize + x) * 4; q[o..o + 4].copy_from_slice(&p[r + f..r + f + 4]); } } back_(w, h, &q, turn) }
fn back_(w: u32, h: u32, p: &[u8], turn: u64) { let clock = std::time::Instant::now(); let k = w as f32 / 1920.0; let (y0, y1) = ((PAGE[1] * k).round() as usize, ((PAGE[1] + PAGE[3]) * k).round() as usize); let (w0, h0) = (w as usize, y1.min(h as usize) - y0); let src = &p[y0 * w0 * 4..(y0 + h0) * w0 * 4]; let was = src.to_vec(); let bare = friends::BARE.load(Relaxed);      // opened from orbit: no bar of the game's above or below
    // the name card stays as it is, above the page: its colour does not run into the background
    let (px0, px1, py1) = (((PLATE[0] - 14.0) * k) as usize, ((PLATE[0] + PLATE[2] + 14.0) * k) as usize, ((TOP + PLATE[3] + 14.0) * k) as usize); let top = if bare { 0 } else { (TOP * k).round() as usize };
    let ghost = !bare && OPEN.load(Relaxed) == 1;      // the settings page: the menu's background is always more blue than green, the stripes of the Ghost before it are not and must not colour the page
    const C: usize = 16; let (cw, ch) = (w0.div_ceil(C), h0.div_ceil(C)); let mut a = vec![[0f32; 4]; cw * ch]; for cy in 0..ch { for cx in 0..cw { let mut n = 0.0; let mut t = [0f32; 3]; for y in (cy * C..((cy + 1) * C).min(h0)).step_by(3) { for x in (cx * C..((cx + 1) * C).min(w0)).step_by(3) { if y < top || !bare && y < py1 && x >= px0 && x < px1 { continue } let i = (y * w0 + x) * 4; let l = (was[i] as f32 + was[i + 1] as f32 + was[i + 2] as f32) / 3.0; let m = if l > 165.0 || ghost && was[i + 1] as i32 > was[i + 2] as i32 + 12 { 0.002 } else { (l / 100.0).min(1.1).powi(3) + 0.001 }; for z in 0..3 { t[z] += was[i + z] as f32 * m; } n += m; } } a[cy * cw + cx] = [t[0], t[1], t[2], n]; } }
    for _ in 0..3 { let r = 9i32; for dir in 0..2 { let q = a.clone(); for cy in 0..ch as i32 { for cx in 0..cw as i32 { let mut t = [0f32; 4]; for d in -r..=r { let (x, y) = if dir == 0 { ((cx + d).clamp(0, cw as i32 - 1), cy) } else { (cx, (cy + d).clamp(0, ch as i32 - 1)) }; for z in 0..4 { t[z] += q[(y * cw as i32 + x) as usize][z]; } } a[(cy * cw as i32 + cx) as usize] = t; } } } } for v in a.iter_mut() { let n = v[3].max(1e-6); for z in 0..3 { v[z] /= n; } }
    if OPEN.load(Relaxed) == 1 { for row in a.chunks_mut(cw) { for z in 0..3 { let mut l: Vec<f32> = row.iter().map(|v| v[z]).collect(); let h = l.len() / 2; let m = *l.select_nth_unstable_by(h, f32::total_cmp).1; for v in row.iter_mut() { v[z] = v[z] * 0.25 + m * 0.75; } } } }      // each row mostly the middle one of its colours
    let mut b = vec![255u8; w0 * h0 * 4]; let high = h0.div_ceil(6); let a = &a; std::thread::scope(|s| { for (c, band) in b.chunks_mut(high * w0 * 4).enumerate() { s.spawn(move || for (row, out) in band.chunks_mut(w0 * 4).enumerate() { let y = c * high + row; let fy = ((y as f32 + 0.5) / C as f32 - 0.5).clamp(0.0, (ch - 1) as f32); let (y0, ty) = (fy as usize, fy.fract()); let y1 = (y0 + 1).min(ch - 1); let edge = (1.0 - (h0 - y) as f32 / h0 as f32) * 0.25; for x in 0..w0 { let fx = ((x as f32 + 0.5) / C as f32 - 0.5).clamp(0.0, (cw - 1) as f32); let (x0, tx) = (fx as usize, fx.fract()); let x1 = (x0 + 1).min(cw - 1); let i = x * 4;
        for z in 0..3 { let v = (a[y0 * cw + x0][z] * (1.0 - tx) + a[y0 * cw + x1][z] * tx) * (1.0 - ty) + (a[y1 * cw + x0][z] * (1.0 - tx) + a[y1 * cw + x1][z] * tx) * ty; out[i + z] = (v * (0.94 - edge) + ((x * 7 + y * 13) % 4) as f32 * 0.25) as u8; } } }); } });
    b[..top * w0 * 4].copy_from_slice(&was[..top * w0 * 4]); for y in top..if bare { 0 } else { (((TOP + PLATE[3]) * k) as usize).min(h0) } { let (x0, x1) = ((PLATE[0] * k) as usize, ((PLATE[0] + PLATE[2]) * k) as usize); let r = (y * w0 + x0) * 4..(y * w0 + x1) * 4; b[r.clone()].copy_from_slice(&was[r]); }
    for y in (FOOT * k).round() as usize..h0 { let q = (y * w0 + (40.0 * k) as usize) * 4; let c = if bare { [3, 3, 5, 255] } else { [was[q], was[q + 1], was[q + 2], 255] }; for x in b[y * w0 * 4..(y + 1) * w0 * 4].chunks_exact_mut(4) { x.copy_from_slice(&c); } }      // the bar below: its own colour
    // The game's bar lets a little of the page behind it through, and that page stood still in it from then on. What differs only faintly from the bar becomes the bar's colour; words and lines stay.
    let edge = ((PLATE[0] - 14.0) * k) as usize; const PARTS: usize = 3; let middle = |v: &mut Vec<u8>| { let h = v.len() / 2; *v.select_nth_unstable(h).1 };
    let rows: Vec<[[u8; 3]; PARTS]> = (0..top).map(|y| std::array::from_fn(|n| std::array::from_fn(|z| middle(&mut (edge * n / PARTS..edge * (n + 1) / PARTS).step_by(5).map(|x| b[(y * w0 + x) * 4 + z]).collect())))).collect();
    let mid = |y: usize| -> [[u8; 3]; PARTS] { std::array::from_fn(|n| std::array::from_fn(|z| middle(&mut rows[y.saturating_sub(6)..(y + 7).min(top)].iter().map(|r| r[n][z]).collect()))) };      // over a few rows: a row through the middle of the words is no colour of the bar
    for y in 0..top { let m = mid(y); for x in 0..edge { let f = (x as f32 / edge as f32 * PARTS as f32 - 0.5).clamp(0.0, (PARTS - 1) as f32); let (n, q) = (f as usize, f.fract()); let i = (y * w0 + x) * 4; let d: [f32; 3] = std::array::from_fn(|z| m[n][z] as f32 * (1.0 - q) + m[(n + 1).min(PARTS - 1)][z] as f32 * q); let far = (0..3).map(|z| (b[i + z] as f32 - d[z]).abs()).fold(0.0, f32::max);
        // faint differences go, clear ones stay, and in between it is a matter of degree: letters keep their soft edges
        let keep = ((far - 9.0) / 9.0).clamp(0.0, 1.0); if keep < 1.0 { for z in 0..3 { b[i + z] = (d[z] + (b[i + z] as f32 - d[z]) * keep).round() as u8; } } } }
    let f = if OPEN.load(Relaxed) == 2 { around(&was, &b, w0, h0, k) } else { Vec::new() };
    if let Ok(mut g) = BACK.lock() { if TURN.load(Relaxed) != turn { return } *g = (w, h, was, b, turn, f); } touch(); cost("background", clock); }
fn ease(t: f32) -> f32 { let t = t.clamp(0.0, 1.0); t * t * (3.0 - 2.0 * t) }
/// How much our page hides of the game's character page at this place (1: all), where the own character stands. The game's page is not where it is with the cursor in the middle: ours waits at the top (MID) and the page slides against it, its words and
/// places 210 points down, the character 82, the cursor's ring reaches down to 150 (measured in the game, 27 Dec 2026). So the level's number ends at 786 between 397 and 480, the Light below it at 740 up to 528, the class sign, which slides 90, at 786 up to 775;
/// to the right Light begins at 1158 from 430 on, the three stats at 1209 and end at 820; the places end at 613 and begin at 1353. A gun in the hand begins at 787 and 500. The window is as wide as that allows at each height, so that hands stay whole.
/// Whoever moves MID measures again.
fn hides(x: f32, y: f32) -> f32 {
    const LEFT: [(f32, f32, f32); 8] = [(0.0, 702.0, 768.0), (366.0, 702.0, 768.0), (390.0, 785.0, 806.0), (486.0, 785.0, 806.0), (502.0, 768.0, 790.0), (784.0, 768.0, 790.0), (844.0, 702.0, 768.0), (2000.0, 702.0, 768.0)];      // from this height on: hidden up to here, open from there; straight in between
    const RIGHT_: [(f32, f32, f32); 8] = [(0.0, 1150.0, 1300.0), (380.0, 1150.0, 1300.0), (422.0, 1104.0, 1152.0), (492.0, 1104.0, 1152.0), (512.0, 1116.0, 1198.0), (824.0, 1116.0, 1198.0), (880.0, 1150.0, 1300.0), (2000.0, 1150.0, 1300.0)];
    let at = |l: &[(f32, f32, f32); 8]| { let i = l.iter().rposition(|p| p.0 <= y).unwrap_or(0).min(6); let (a, b) = (l[i], l[i + 1]); let t = ease((y - a.0) / (b.0 - a.0)); (a.1 + (b.1 - a.1) * t, a.2 + (b.2 - a.2) * t) };
    let ((a, b), (c, d)) = (at(&LEFT), at(&RIGHT_)); let open = ease((x - a) / (b - a)) * (1.0 - ease((x - c) / (d - c))) * ease((y - 154.0) / 44.0); 1.0 - open }
/// The page's background with that window in it. Beside the window it takes on the colours the game's page has there (`was`, the middle one of each stretch, smooth from row to row) and loses them again further out: no seam between the two, whatever the picture.
fn around(was: &[u8], b: &[u8], w0: usize, h0: usize, k: f32) -> Vec<u8> {
    const N: usize = 48; let (a, e) = (150.0f32, FOOT - 12.0); let row = |i: f32| a + (e - a) * i / (N - 1) as f32; let zones = [[640.0f32, 766.0], [1090.0, 1146.0]];
    let gaps: [Vec<[f32; 3]>; 2] = zones.map(|z| { let mid = |v: &mut Vec<f32>| { let h = v.len() / 2; if v.is_empty() { 0.0 } else { *v.select_nth_unstable_by(h, f32::total_cmp).1 } };
        let raw: Vec<[f32; 3]> = (0..N).map(|i| { let y0 = row(i as f32 - 0.5); let y1 = row(i as f32 + 0.5); std::array::from_fn(|c| { let mut v = vec![]; let mut y = y0; while y < y1 { let mut x = z[0]; while x < z[1] { let q = ((y * k) as usize).min(h0 - 1) * w0 + ((x * k) as usize).min(w0 - 1); v.push(was[4 * q + c] as f32 - b[4 * q + c] as f32); x += 3.0; } y += 3.0; } let h = v.len() * 3 / 4; if v.is_empty() { 0.0 } else { *v.select_nth_unstable_by(h, f32::total_cmp).1 } }) }).collect();      // the lighter part: whoever stands there is darker than what is behind them
        let near = |v: &[[f32; 3]], i: usize, r: usize| v[i.saturating_sub(r)..(i + r + 1).min(N)].to_vec(); let calm: Vec<[f32; 3]> = (0..N).map(|i| { let l = near(&raw, i, 9); std::array::from_fn(|c| mid(&mut l.iter().map(|x| x[c]).collect()).clamp(-24.0, 60.0)) }).collect();
        (0..N).map(|i| { let l = near(&calm, i, 5); std::array::from_fn(|c| l.iter().map(|x| x[c]).sum::<f32>() / l.len() as f32) }).collect() });
    let mut o = b.to_vec(); let high = h0.div_ceil(6); let gaps = &gaps; let foot = ((FOOT * k) as usize).min(h0); let from = ((TOP * k).ceil() as usize).min(foot);
    std::thread::scope(|s| { for (n, band) in o.chunks_mut(high * w0 * 4).enumerate() { s.spawn(move || for (j, line) in band.chunks_mut(w0 * 4).enumerate() { let y = n * high + j; if y < from || y >= foot { continue } let v = (y as f32 + 0.5) / k; let t = ((v - a) / (e - a)).clamp(0.0, 1.0) * (N - 1) as f32; let (i, q) = ((t as usize).min(N - 2), t - (t as usize).min(N - 2) as f32); let g: [[f32; 3]; 2] = std::array::from_fn(|z| std::array::from_fn(|c| gaps[z][i][c] * (1.0 - q) + gaps[z][i + 1][c] * q)); let down = ease((v - TOP) / 46.0);
        for (x, p) in line.chunks_exact_mut(4).enumerate() { let u = (x as f32 + 0.5) / k; if v < TOP + PLATE[3] && u > PLATE[0] && u < PLATE[0] + PLATE[2] { continue }
            let m = ((u - 737.0) / (1118.0 - 737.0)).clamp(0.0, 1.0); let far = if u < 737.0 { 1.0 - ease((737.0 - u) / 620.0) } else if u > 1118.0 { 1.0 - ease((u - 1118.0) / 620.0) } else { 1.0 } * down; let grain = ((x * 7 + y * 13) % 4) as f32 * 0.25;
            for c in 0..3 { p[c] = (p[c] as f32 + (g[0][c] * (1.0 - m) + g[1][c] * m) * far + grain).clamp(0.0, 255.0) as u8; } if u > 690.0 && u < 1320.0 { p[3] = (hides(u, v) * 255.0 + 0.5) as u8; } } }); } }); o }
const LOOKS: [usize; 7] = [9, 10, 11, 12, 13, 14, 15]; const COLS: usize = 16; const LINES: usize = 7; const CELL: f32 = 88.0;
/// Is there a list on the page whose pages can be turned? (The wheel used to turn the unseen list behind a weapon.)
fn lists(s: &State) -> bool { s.typing != Some(NAME) && s.bars.is_none() && (s.ltab == 0 || s.item.is_none() || beside(s)) }
/// The mouse wheel, while a page of ours is open.
pub fn wheel(up: bool) { if let Ok(mut s) = NOW.lock() { if OPEN.load(Relaxed) == 2 { if lists(&s) { unsafe { act(Act::Turn(if up { -1 } else { 1 }), &mut s); } } else if matches!(under(&s), Some(Act::Light(_))) { unsafe { act(Act::Light(if up { 1 } else { -1 }), &mut s); } } } } touch(); }
// ---- pictures: server/data/icons.bin (tools/ui/icons.py), 96 x 96 each, read one by one when they are shown
// They are read and made smaller on a thread of their own: a full page of new ones cost the picture 14 ms on the first PC at every turn. Until one is there its place has the colour of its rarity.
type Small = std::sync::Arc<Vec<u8>>; type Which = (usize, i32);
struct Pics { have: std::collections::BTreeMap<Which, (Option<Small>, u64)>, want: Vec<Which>, runs: bool, came: u64, clock: u64 }      // came: how many have arrived; clock: counts uses, the longest unused go first
static PICS: Mutex<Pics> = Mutex::new(Pics { have: std::collections::BTreeMap::new(), want: Vec::new(), runs: false, came: 0, clock: 0 });
/// Picture `i` at `n` x `n` points, if it is there already; else it is on its way.
fn pic(i: usize, n: i32) -> Option<Small> { if n <= 0 { return None } let mut g = PICS.lock().ok()?; g.clock += 1; let c = g.clock; if let Some(p) = g.have.get_mut(&(i, n)) { p.1 = c; return p.0.clone() } if !g.want.contains(&(i, n)) { g.want.push((i, n)); if g.want.len() > 400 { g.want.drain(..200); } } if !g.runs { g.runs = true; std::thread::spawn(fetch); } None }
fn fetch() {
    let mut f = (|| std::fs::File::open(std::path::Path::new(&env("D1_USER")?).parent()?.join("server").join("data").join("icons.bin")).ok())(); let mut told = std::time::Instant::now();
    loop { let next = { let Ok(mut g) = PICS.lock() else { return }; match g.want.pop() { Some(x) => x, None => { g.runs = false; drop(g); touch(); return } } };      // the latest first: whoever leafs quickly sees the page they stopped at
        let p = f.as_mut().and_then(|f| smaller(f, next.0, next.1)); let Ok(mut g) = PICS.lock() else { return }; let c = g.clock; g.have.insert(next, (p, c)); g.came += 1;
        if g.have.len() > 1200 { let mut u: Vec<u64> = g.have.values().map(|x| x.1).collect(); u.sort_unstable(); let m = u[u.len() / 3]; g.have.retain(|_, x| x.1 > m); }
        drop(g); if told.elapsed().as_millis() > 30 { told = std::time::Instant::now(); touch(); } }
}
/// Picture `i` at `n` x `n` points (each point the mean of what it covers), colours times alpha.
fn smaller(f: &mut std::fs::File, i: usize, n: i32) -> Option<Small> { use std::io::{Read, Seek, SeekFrom}; let mut b = vec![0u8; 96 * 96 * 4]; f.seek(SeekFrom::Start(8 + b.len() as u64 * i as u64)).ok()?; f.read_exact(&mut b).ok()?;
    let k = 96.0 / n as f32; let mut o = vec![0u8; (n * n * 4) as usize];
    // Larger than it is: drawn with a cubic (Catmull-Rom), which keeps edges, over 4 x 4 points; the plain mean of 2 x 2 made them soft. Never beyond what the points around it have: no bright seams.
    if n > 96 { let c = |t: f32| [((2.0 - t) * t - 1.0) * t / 2.0, ((3.0 * t - 5.0) * t * t + 2.0) / 2.0, ((4.0 - 3.0 * t) * t + 1.0) * t / 2.0, (t - 1.0) * t * t / 2.0]; let at = |v: i32| { let f = (v as f32 + 0.5) * k - 0.5; let i = f.floor(); let w = c(f - i); std::array::from_fn::<(usize, f32), 4, _>(|j| ((i as i32 - 1 + j as i32).clamp(0, 95) as usize, w[j])) }; let all: Vec<_> = (0..n).map(at).collect(); let g = |x: usize, y: usize, z: usize| { let q = 4 * (y * 96 + x); if z < 3 { b[q + z] as f32 * b[q + 3] as f32 / 255.0 } else { b[q + 3] as f32 } };
        // first along the rows, then down: 8 instead of 16 looks for each point
        let mut m = vec![0f32; 96 * n as usize * 4]; for y in 0..96 { for (x, w) in all.iter().enumerate() { for z in 0..4 { m[(y * n as usize + x) * 4 + z] = w.iter().map(|(u, w)| g(*u, y, z) * w).sum(); } } }
        for (y, v) in all.iter().enumerate() { for (x, u) in all.iter().enumerate() { for z in 0..4 { let q = v.iter().map(|(r, w)| m[(r * n as usize + x) * 4 + z] * w).sum::<f32>(); let mut e = [g(u[1].0, v[1].0, z), g(u[2].0, v[1].0, z), g(u[1].0, v[2].0, z), g(u[2].0, v[2].0, z)]; e.sort_by(f32::total_cmp); o[(y * n as usize + x) * 4 + z] = q.clamp(e[0], e[3]).round() as u8; } } } return Some(Small::new(o)) } let span = |v: i32| { let (a, e) = (v as f32 * k, (v + 1) as f32 * k); (a as usize..(e.ceil() as usize).min(96)).map(move |q| (q, (e.min(q as f32 + 1.0) - a.max(q as f32)).max(0.0))).collect::<Vec<_>>() }; let sp: Vec<_> = (0..n).map(span).collect();
    for y in 0..n as usize { for x in 0..n as usize { let mut c = [0f32; 5]; for (v, wv) in &sp[y] { for (u, wu) in &sp[x] { let q = 4 * (v * 96 + u); let w = wv * wu; let a = b[q + 3] as f32 / 255.0 * w; for z in 0..3 { c[z] += b[q + z] as f32 * a; } c[3] += a * 255.0; c[4] += w; } } let q = 4 * (y * n as usize + x); for z in 0..4 { o[q + z] = (c[z] / c[4]).round().min(255.0) as u8; } } }
    Some(Small::new(o)) }
/// Disc: middle, half width, inside, ring and its width. Pic: number, corner, size, strength of 255.
#[derive(Clone, PartialEq)] enum Op { Box([f32; 4], [u8; 3]), Text(f32, f32, usize, [u8; 3], i32, String), Disc(f32, f32, f32, [u8; 3], [u8; 3], f32), Pic(usize, f32, f32, f32, u32), Ring(f32, f32), Live(f32, f32, f32, [u8; 3]) }      // x, middle, size, colour, -1 left 0 middle 1 right
const DARK: [u8; 3] = [22, 30, 38]; const ROW: [u8; 3] = [38, 50, 61]; const HOT: [u8; 3] = [74, 96, 114]; const LINE: [u8; 3] = [116, 134, 148]; const SHADE: [u8; 3] = [0, 0, 1]; const DEEP: [u8; 3] = [0, 0, 2]; const EDGE: [u8; 3] = [255, 255, 254]; const CORNER: [u8; 3] = [74, 172, 245]; const WHITE: [u8; 3] = [235, 240, 243]; const GREY: [u8; 3] = [182, 198, 208]; const EXOTIC: [u8; 3] = [206, 174, 51]; const LEGEND: [u8; 3] = [82, 47, 100]; const ACTIVE: [u8; 3] = [63, 126, 170]; const FAINT: [u8; 3] = [206, 218, 225]; const TIP: [u8; 3] = [12, 16, 21]; const GOLD: [u8; 3] = [222, 196, 92];
/// Windows refuses a file for a moment while another program puts a new one in its place: that is not "empty" (server/patient.py).
pub fn calm(f: &str) -> std::io::Result<String> { tried(3, || std::fs::read_to_string(f)) }      // three short looks: pages are drawn on the way
pub fn tried<T>(most: u32, f: impl Fn() -> std::io::Result<T>) -> std::io::Result<T> { let mut n = 0; loop { match f() { Err(e) if n < most && matches!(e.raw_os_error(), Some(5 | 32)) => { n += 1; std::thread::sleep(std::time::Duration::from_millis(5)) } r => return r } } }
pub fn gone<T>(r: &std::io::Result<T>) -> bool { r.as_ref().is_err_and(|e| e.kind() == std::io::ErrorKind::NotFound) }
/// The person's settings (keys, pad, mouse, picture): a file that is there and stays refused is not written over in this run, or the first change would put the defaults in its place.
static REFUSED: Mutex<Vec<String>> = Mutex::new(vec![]);
pub fn settings(f: &str) -> Option<String> { let r = tried(40, || std::fs::read_to_string(f)); if r.is_err() && !gone(&r) { l!("SETTINGS refused, they count as new and are not written: {}", f.rsplit('\\').next().unwrap_or("")); REFUSED.lock().unwrap().push(f.into()); } r.ok() }
pub fn settle(f: &str, t: String) { if !REFUSED.lock().unwrap().iter().any(|x| x == f) { let _ = std::fs::write(f, t); } }
fn worn_file(n: &str) -> String { format!("{}\\{n}", env("D1_USER").unwrap_or(".".into())) }
/// What is made of a file the server writes: read again when it has changed, and looked at most every 60 ms (it was read for every movement of the cursor).
type Kept<T> = Mutex<Option<(std::time::Instant, Option<std::time::SystemTime>, std::sync::Arc<T>)>>;
fn kept<T>(at: &Kept<T>, n: &str, make: impl Fn(&str) -> T) -> std::sync::Arc<T> {
    let mut g = at.lock().unwrap(); if let Some(k) = g.as_ref() { if k.0.elapsed().as_millis() < if mem::blind() { 1000 } else { 60 } { return k.2.clone() } } let f = worn_file(n); let stamp = std::fs::metadata(&f).and_then(|m| m.modified()).ok(); let now = std::time::Instant::now();
    if let Some(k) = g.as_mut() { if k.1 == stamp { k.0 = now; return k.2.clone() } } let t = std::fs::read_to_string(&f); let no = t.as_ref().is_err_and(|e| e.kind() != std::io::ErrorKind::NotFound); if let (true, Some(k)) = (no, g.as_mut()) { k.0 = now; return k.2.clone() }      // refused for a moment: what was there stays, and it is looked at again
    let v = std::sync::Arc::new(make(&t.unwrap_or_default())); *g = Some((now, stamp.filter(|_| !no), v.clone())); v
}
/// loadouts.txt, kept by the server: name, worn now?, what is in it.
struct Set { name: String, on: bool, what: String, of: Vec<u32> } static SETS: Kept<Vec<Set>> = Mutex::new(None);
/// supplies.txt, kept by the server while there is something to give (supplies.py): the Trials Passage (none, new, begun, flawless, over; wins, losses; is a match on?), the Passage Coins and as many as one gets, the stacks (number, name, how many, how many at most).
#[derive(Default, Debug, PartialEq)] struct Supplies { card: Option<(String, i32, i32, bool)>, coins: (i32, i32), stacks: Vec<(u32, String, i32, i32)>, first: bool } static SUPPLIES: Kept<Supplies> = Mutex::new(None);
fn supplies() -> std::sync::Arc<Supplies> { kept(&SUPPLIES, "supplies.txt", Supplies::read) }
impl Supplies { fn read(t: &str) -> Supplies { let mut r = Supplies::default(); for l in t.lines() { let w: Vec<&str> = l.split('\t').collect(); let n = |i: usize| w.get(i).and_then(|x| x.parse::<i32>().ok()).unwrap_or(0); match w[0] { "card" if w.len() > 5 => r.card = Some((w[1].into(), n(2), n(3), n(5) == 1)), "coins" => r.coins = (n(1), n(2)), "first" => r.first = true, "stack" if w.len() > 4 => r.stacks.push((n(1) as u32, w[2].into(), n(3), n(4))), _ => {} } } r } }
/// The words of the bar at the top: loadouts, the places, and the supplies when there are any. Which one is open.
fn words() -> usize { GROUPS.len() + 1 + supplies().card.is_some() as usize }
fn word_now(s: &State) -> usize { match s.ltab { 0 => 0, 2 => GROUPS.len() + 1, _ => 1 + group(s.slot) } }
#[cfg(test)] #[test] fn supplies_are_read() { let r = Supplies::read("card\tbegun\t4\t1\t010\t1\ncoins\t2\t9\nstack\t714\tHeavy Ammo Synthesis\t7\t100\n"); assert_eq!(r, Supplies { card: Some(("begun".into(), 4, 1, true)), coins: (2, 9), stacks: vec![(714, "Heavy Ammo Synthesis".into(), 7, 100)], first: false }); assert!(Supplies::read("first\n").first); assert!(Supplies::read("").card.is_none()); }
fn loadouts() -> std::sync::Arc<Vec<Set>> { kept(&SETS, "loadouts.txt", |t| t.lines().filter_map(|l| { let mut w = l.split('\t'); Some(Set { name: w.next()?.to_string(), on: w.next()? == "1", what: w.next().unwrap_or("").to_string(), of: w.next().unwrap_or("").split(',').filter_map(|x| x.parse().ok()).collect() }) }).collect()) }
/// start.txt, kept by the server while a new character has its first outfit to choose (objects.py beginning): name, worn now?, what it is for, its things by name, their numbers.
struct First { name: String, on: bool, line: String, what: Vec<String>, of: Vec<u32> } static FIRSTS: Kept<Vec<First>> = Mutex::new(None);
fn firsts() -> std::sync::Arc<Vec<First>> { kept(&FIRSTS, "start.txt", |t| t.lines().filter_map(|l| { let mut w = l.split('\t'); Some(First { name: w.next()?.to_string(), on: w.next()? == "1", line: w.next()?.to_string(), what: w.next()?.split(", ").map(String::from).collect(), of: w.next()?.split(',').filter_map(|x| x.parse().ok()).collect() }) }).collect()) }
/// The page was shown for this character already; an outfit was clicked, and the page goes with the answer.
static ASKED: AtomicBool = AtomicBool::new(false); static BEGUN: AtomicBool = AtomicBool::new(false);
/// Is it time for the page of the first start? In orbit, with nothing chosen on the director, and only once the cursor has been there for two and a half seconds: not over the film, and not while orbit is still coming in.
fn beginning() -> bool {
    static SINCE: Mutex<Option<std::time::Instant>> = Mutex::new(None); let Ok(mut since) = SINCE.lock() else { return false }; let l = firsts(); if l.is_empty() { ASKED.store(false, Relaxed); }
    if l.is_empty() || ASKED.load(Relaxed) || FONT.load(Relaxed) == 0 || ORBIT.load(Relaxed) != 0 || !mouse::pointing() || !gamelog::latest().starts_with("setup:orbit ") { *since = None; return false }
    since.get_or_insert_with(std::time::Instant::now).elapsed().as_millis() > 2500
}
/// A name for what is worn now: its subclass and its gun; a number behind it when there is one of that name.
fn christen(l: &[Set]) -> String {
    let (b, have) = (book(), mine()); let of = |slot: usize| held(&b, &have, slot).map(|k| b.items[k].name.clone()); let fits = |t: String| (t.chars().count() <= 24).then_some(t);
    let n = match (of(15), of(0)) { (Some(a), Some(z)) => fits(format!("{a}, {z}")).or_else(|| fits(z)).or_else(|| fits(a)), (a, z) => z.or(a).and_then(fits) }.unwrap_or("Loadout 1".into());
    if !l.iter().any(|x| x.name == n) { return n } let base = n.trim_end_matches(" 1").to_string(); (2..).map(|i| format!("{base} {i}")).find(|n| !l.iter().any(|x| x.name == *n)).unwrap()
}
/// A loadout's new name goes to the server.
fn named(s: &mut State) { let Some((old, new)) = s.rename.take() else { return }; let new = new.split_whitespace().collect::<Vec<_>>().join(" "); if !new.is_empty() && new != old { order(&format!("rename {old}\t{new}")); s.said = "One moment ...".into(); } }
// ---- the builder: what can be built, written by the server (objects.py builder, mine)
struct Opt { name: String, stats: Vec<(i32, i32)>, text: String, pic: Option<usize> } struct Node { at: usize, seed: usize, top: u8, group: u32, opts: Vec<usize> }
/// What a gun's element is called in the game; the builder shows them as nodes of their own (server/objects.py unfold).
const DAMAGE: [&str; 3] = ["Void Damage", "Solar Damage", "Arc Damage"];
struct Item { content: u32, place: usize, rare: [u8; 3], kind: String, element: String, year: u8, stats: Vec<(i32, i32)>, seeds: [u8; 8], on: Vec<u8>, name: String, pic: Option<usize>, nodes: Vec<Node>, words: String, find: String, ways: Option<usize>, best: [u8; 8] }      // ways: which of Book::ways, best: the seed bytes that say how good a roll is; find: everything the search line looks at, in small letters
/// One way a piece can carry intellect, discipline and strength: how much of each, and what makes it so (the seed byte `seed` at `value`, the node `node`; -1: nothing to choose).
#[derive(Clone, Copy)] struct Way { z: [i32; 3], seed: i32, value: i32, node: i32 }
#[derive(Default)] struct Book { ways: Vec<Vec<Way>>, opts: Vec<Opt>, items: Vec<Item>, at: std::collections::BTreeMap<u32, usize>, stamp: Option<std::time::SystemTime> }
static BOOK: Mutex<Option<std::sync::Arc<Book>>> = Mutex::new(None);
fn pairs(t: &str) -> Vec<(i32, i32)> { t.split(',').filter_map(|x| { let (a, b) = x.split_once(':')?; Some((a.parse().ok()?, b.parse().ok()?)) }).collect() }
fn hex8(t: &str) -> [u8; 8] { std::array::from_fn(|i| t.get(2 * i..2 * i + 2).and_then(|x| u8::from_str_radix(x, 16).ok()).unwrap_or(0)) }
/// The list of everything, as far as it is read: a thread does that (a megabyte of text), begun as soon as the character page is there, so that the Enclave opens without waiting for it.
fn book() -> std::sync::Arc<Book> {
    static RUNS: AtomicBool = AtomicBool::new(false); static LOOKED: Mutex<Option<std::time::Instant>> = Mutex::new(None); let have = BOOK.lock().unwrap().clone();
    if let Ok(mut t) = LOOKED.try_lock() { if t.is_none_or(|t| t.elapsed().as_millis() >= 60) { *t = Some(std::time::Instant::now()); drop(t); let stamp = std::fs::metadata(worn_file("builder.txt")).and_then(|m| m.modified()).ok();
        if stamp.is_some() && have.as_ref().is_none_or(|b| b.stamp != stamp) && !RUNS.swap(true, Relaxed) { std::thread::spawn(|| { let b = std::panic::catch_unwind(read_book); if let Ok(Some(b)) = b { *BOOK.lock().unwrap() = Some(std::sync::Arc::new(b)); } RUNS.store(false, Relaxed); touch(); }); } } }
    have.unwrap_or_default()
}
/// None: refused, and the one there was stays.
fn read_book() -> Option<Book> {
    let f = worn_file("builder.txt"); let stamp = std::fs::metadata(&f).and_then(|m| m.modified()).ok();
    let t = match calm(&f) { Err(e) if e.kind() != std::io::ErrorKind::NotFound => return None, t => t.unwrap_or_default() }; let mut b = Book { stamp, ..Default::default() }; for l in t.lines() { let w: Vec<&str> = l.split('\t').collect(); match w.as_slice() {
        ["O", _, n, st, tx, i] => b.opts.push(Opt { name: n.to_string(), stats: pairs(st), text: tx.to_string(), pic: i.parse().ok() }),
        ["I", c, p, r, kind, el, era, st, q, on, n, pi] => b.items.push(Item { content: c.parse().unwrap_or(0), place: p.parse().unwrap_or(99), rare: match *r { "exotic" => EXOTIC, "legendary" => LEGEND, "rare" => [80, 118, 163], "uncommon" => [54, 111, 66], _ => [120, 116, 110] }, kind: kind.to_string(), element: if *el == "-" { String::new() } else { el.to_string() }, year: era.bytes().next().unwrap_or(b'0').saturating_sub(b'0'), stats: pairs(st), seeds: hex8(q), on: on.bytes().collect(), name: n.to_string(), pic: pi.parse().ok(), nodes: vec![], words: String::new(), find: String::new(), ways: None, best: [0; 8] }),
        ["W", _, l] => b.ways.push(l.split(';').filter_map(|w| { let v: Vec<i32> = w.split(',').filter_map(|x| x.parse().ok()).collect(); (v.len() == 6).then(|| Way { z: [v[0], v[1], v[2]], seed: v[3], value: v[4], node: v[5] }) }).collect()),
        ["S", k, q] => if let Some(i) = b.items.last_mut() { i.ways = k.parse().ok(); i.best = hex8(q); },
        ["T", t] => if let Some(i) = b.items.last_mut() { i.words = t.to_string(); },
        ["N", j, sd, top, g, o] => if let Some(i) = b.items.last_mut() { i.nodes.push(Node { at: j.parse().unwrap_or(0), seed: sd.parse().unwrap_or(255), top: top.parse().unwrap_or(0), group: g.parse().unwrap_or(0), opts: o.split(',').filter_map(|x| x.parse().ok()).collect() }); }, _ => {} } }
    let n = b.opts.len(); for (k, i) in b.items.iter_mut().enumerate() { for x in &mut i.nodes { x.opts.retain(|o| *o < n); } i.nodes.retain(|x| !x.opts.is_empty()); b.at.entry(i.content).or_insert(k); i.find = [&i.name, &i.kind, &i.element, rarity(i.rare)].into_iter().chain(i.nodes.iter().flat_map(|x| x.opts.iter().map(|o| b.opts[*o].name.as_str()))).collect::<Vec<_>>().join("\n").to_lowercase(); }
    l!("PAGES builder: {} items, {} perks", b.items.len(), n); Some(b)
}
/// What the character has: item, seed bytes, nodes, whether it is worn, (1) locked, (2) in the vault, the three stats, its Light.
struct Own { content: u32, seeds: Option<[u8; 8]>, on: Vec<u8>, worn: bool, lock: bool, vault: bool, three: Option<[i32; 3]>, light: Option<i32> } static OWNS: Kept<Vec<Own>> = Mutex::new(None);
fn mine() -> std::sync::Arc<Vec<Own>> { kept(&OWNS, "mine.txt", |t| t.lines().filter_map(|l| { let mut w = l.split('\t'); let far; Some(Own { content: w.next()?.parse().ok()?, seeds: w.next().filter(|x| x.len() == 16).map(hex8), on: w.next()?.bytes().collect(), worn: w.next() == Some("1"), lock: { let f = w.next().and_then(|x| x.parse().ok()).unwrap_or(0u32); far = f & 2 != 0; f & 1 != 0 }, vault: far, three: w.next().and_then(|t| { let v: Vec<i32> = t.split(',').filter_map(|x| x.parse().ok()).collect(); v.try_into().ok() }), light: w.next().and_then(|t| t.parse().ok()) }) }).collect()) }
/// What Light something new can have, as the server says it (the line "light" of mine.txt; an older one has none, and then nothing of it stands on the page): what one wears, the most and the least there is, what the first year has at most and where the second begins,
/// the places whose things have Light, what waits at the Postmaster with its own, and for each Light from 1 on how many points of intellect, discipline and strength it is worth.
struct Rule { worn: i32, cap: i32, floor: i32, old: i32, year2: u32, places: Vec<usize>, waits: Vec<(u32, i32)>, points: Vec<i32> } static RULE: Kept<Option<Rule>> = Mutex::new(None);
fn rule() -> std::sync::Arc<Option<Rule>> { kept(&RULE, "mine.txt", Rule::read) }
impl Rule {
    fn read(t: &str) -> Option<Rule> { let w: Vec<&str> = t.lines().find_map(|l| l.strip_prefix("light\t"))?.split('\t').collect(); let n = |i: usize| w.get(i)?.parse::<i32>().ok(); let l = |i: usize| w.get(i).map_or(vec![], |t| t.split(',').filter_map(|x| x.parse::<i32>().ok()).collect::<Vec<_>>());
        Some(Rule { worn: n(0)?, cap: n(1)?, floor: n(2)?, old: n(3)?, year2: n(4)? as u32, places: l(5).into_iter().map(|p| p as usize).collect(), waits: w.get(6).map_or(vec![], |t| t.split(',').filter_map(|x| { let (c, n) = x.split_once(':')?; Some((c.parse().ok()?, n.parse().ok()?)) }).collect()), points: l(7) }) }
    /// The most and the least a new one can come with: never more than it would have anyway (server/light.py handed and chosen; the server looks again).
    fn most(&self, c: u32) -> i32 { self.worn.min(self.cap).min(if c < self.year2 { self.old } else { self.cap }).max(1) } fn least(&self, c: u32) -> i32 { self.floor.min(self.most(c)) }
    /// The Light of what is looked at, and whether one can choose it: what one has already, or what waits at the Postmaster, has its own.
    fn of(&self, c: u32, place: usize, have: &[Own], want: Option<i32>) -> Option<(i32, bool)> { if !self.places.contains(&place) { return None } if let Some(h) = have.iter().find(|h| h.content == c) { return h.light.map(|n| (n, false)) }
        if let Some(x) = self.waits.iter().find(|x| x.0 == c) { return Some((x.1, false)) } let (a, z) = (self.least(c), self.most(c)); Some((want.unwrap_or(z).clamp(a, z), a < z)) }
    /// The part of the points at the highest Light that is left at this one.
    fn share(&self, n: i32) -> f32 { let p = |n: i32| self.points.get(n.max(1) as usize - 1).copied(); match (p(n), p(self.cap)) { (Some(a), Some(z)) if z > 0 => a as f32 / z as f32, _ => 1.0 } }
}
/// Every set of tiers (intellect, discipline, strength) that what is worn can come to, each with the places whose piece gets another pair of the three for it, and the one it has now, as the server counted them (the line "tiers" of mine.txt; objects.py splits). An older server has none, and then there is no such page.
struct Can { now: [i32; 3], all: Vec<([i32; 3], Vec<usize>)>, pieces: Vec<(usize, [i32; 3], String)> }      // pieces: what each worn one gives, and its name (the list does not know every one)
 static CAN: Kept<Option<Can>> = Mutex::new(None); fn can() -> std::sync::Arc<Option<Can>> { kept(&CAN, "mine.txt", Can::read) }
impl Can {
    fn read(t: &str) -> Option<Can> { let three = |t: &str| -> Option<[i32; 3]> { let v: Vec<i32> = t.split(',').filter_map(|x| x.parse().ok()).collect(); v.try_into().ok() }; let (now, all) = t.lines().find_map(|l| l.strip_prefix("tiers\t"))?.split_once('\t')?; let (all, pieces) = all.split_once('\t').unwrap_or((all, "")); let c = Can { pieces: pieces.split(';').filter_map(|x| { let w: Vec<&str> = x.splitn(3, ':').collect(); Some((w[0].parse().ok()?, three(w.get(1)?)?, w.get(2).unwrap_or(&"").to_string())) }).collect(), now: three(now)?, all: all.split(';').filter_map(|x| { let (t, p) = x.split_once(':')?; Some((three(t)?, p.split('.').filter_map(|p| p.parse().ok()).collect())) }).collect() }; c.has(c.now).then_some(c) }
    fn has(&self, set: [i32; 3]) -> bool { self.all.iter().any(|t| t.0 == set) }
    /// The places that get a new pair for this set.
    fn new(&self, set: [i32; 3]) -> &[usize] { self.all.iter().find(|t| t.0 == set).map_or(&[][..], |t| &t.1[..]) }
    fn fits(&self, set: [i32; 3]) -> bool { self.all.iter().any(|t| (0..3).all(|i| t.0[i] >= set[i])) }
    /// Where the bars stand; back at what is worn when that has changed below them and they fit no more, or nobody has touched them (-1).
    fn at(&self, set: [i32; 3]) -> [i32; 3] { if set.iter().all(|v| *v >= 0) && self.fits(set) { set } else { self.now } }
    /// The most there is with at least this in each; of several the one with the fewest new pairs, then the one closest to what is worn.
    fn best(&self, set: [i32; 3]) -> [i32; 3] { self.all.iter().filter(|t| (0..3).all(|i| t.0[i] >= set[i])).min_by_key(|(t, p)| (-t.iter().sum::<i32>(), p.len(), (0..3).map(|i| (t[i] - self.now[i]).abs()).sum::<i32>(), t.map(|v| -v))).map_or(self.now, |t| t.0) }
    /// What one gets with the bars like this: exactly that if there is such a set, else the best above it.
    fn gives(&self, set: [i32; 3]) -> [i32; 3] { let set = self.at(set); if self.has(set) { set } else { self.best(set) } }
    /// How far this bar goes while the other two keep at least what they are set to.
    fn reach(&self, set: [i32; 3], i: usize) -> i32 { let mut z = self.at(set); (0..=5).rev().find(|v| { z[i] = *v; self.fits(z) }).unwrap_or(0) }
    /// This bar at `to`, or as close as it goes; the other two stay. True: it went there.
    fn step(&self, set: [i32; 3], i: usize, to: i32) -> ([i32; 3], bool) { let mut z = self.at(set); let far = self.reach(z, i); z[i] = to.clamp(0, far); (z, to <= far) }
}
#[cfg(test)] #[test] fn bars_go_as_far_as_the_armor() {
    let c = Can::read("5000\t-\t-\t1\t0\ntiers\t4,5,1\t4,5,1:;3,5,2:;5,4,2:;5,5,1:3;1,5,5:1.3;2,5,3:;4,4,3:16;5,5,0:\t1:65,0,46:Mask: One;16:0,43,73\nlight\tx\n").unwrap(); assert_eq!(c.pieces, [(1, [65, 0, 46], "Mask: One".to_string()), (16, [0, 43, 73], String::new())]); assert_eq!(c.now, [4, 5, 1]); assert_eq!(c.gives(c.now), c.now); assert_eq!(c.at([-1; 3]), c.now); assert_eq!(c.gives([-1; 3]), c.now); assert_eq!(c.best([0; 3]), [5, 4, 2]); assert_eq!(c.best([5, 5, 0]), [5, 5, 1]); assert_eq!(c.new([1, 5, 5]), [1, 3]); assert!(c.new([4, 5, 1]).is_empty());
    for a in 0..6 { for b in 0..6 { for d in 0..6 { let set = [a, b, d]; let fits = c.all.iter().any(|(t, _)| t[0] >= a && t[1] >= b && t[2] >= d); let z = c.gives(set); assert!(c.has(z)); if c.has(set) { assert_eq!(z, set); } if fits { assert!((0..3).all(|i| z[i] >= set[i])); assert_eq!(c.at(set), set); } else { assert_eq!(z, c.now); }
        for i in 0..3 { for to in 0..6 { let from = c.at(set); let (n, went) = c.step(set, i, to); assert!((0..3).all(|k| k == i || n[k] == from[k])); let mut w = from; w[i] = to; assert_eq!(went, c.fits(w)); assert_eq!(went, n[i] == to); assert!(c.fits(n)); let mut more = n; more[i] += 1; assert!(went || !c.fits(more)); } } } } }
    assert!(Can::read("tiers\t1,2,3\t1,2,3:\n").unwrap().pieces.is_empty()); assert!(Can::read("light\t1\n").is_none()); assert!(Can::read("tiers\t1,2\t1,2,3:\n").is_none()); assert!(Can::read("tiers\t1,2,3\t\n").is_none());
}
/// The step k (1 to 5) of bar i on that page, and its three buttons: 0 the most, 1 the way back, 2 apply.
fn bar(i: usize, k: usize) -> [f32; 4] { [304.0 + 95.0 * (k.max(1) - 1) as f32, 306.0 + 118.0 * i as f32, 89.0, 44.0] }
fn under_bars(i: usize) -> [f32; 4] { [304.0 + 160.0 * i as f32, 880.0, 152.0, 40.0] }
/// The D-pad there (0 up, 1 down, 2 left, 3 right): up and down choose the bar, below the third the buttons; left and right the step. The cursor goes along, so A presses what one is at.
unsafe fn walk_bars(d: usize, s: &mut State) { let Some(set) = s.bars else { return }; let c = can(); let Some(c) = c.as_ref() else { return }; let set = c.at(set); let row = (0..3).find(|i| { let r = bar(*i, 1); s.at.0 < 790.0 && s.at.0 > 290.0 && s.at.1 > r[1] - 44.0 && s.at.1 < r[1] + 74.0 }).or((s.at.0 < 790.0 && s.at.0 > 290.0 && s.at.1 > 860.0 && s.at.1 < 930.0).then_some(3)); let here = (((s.at.0 - 300.0) / 160.0).max(0.0) as usize).min(2);
    let to = match (row, d) { (None, _) => bar(0, set[0] as usize), (Some(r), 0 | 1) => { let n = if d == 0 { r.saturating_sub(1) } else { (r + 1).min(3) }; if n == 3 { under_bars(if r == 3 { here } else { 2 }) } else { bar(n, set[n] as usize) } } (Some(3), _) => under_bars(if d == 3 { (here + 1).min(2) } else { here.saturating_sub(1) }), (Some(r), _) => { act(Act::Bar(r, set[r] + if d == 3 { 1 } else { -1 }), s); bar(r, s.bars.map_or(1, |b| b[r]) as usize) } };
    STILL.store(false, Relaxed); s.at = (to[0] + to[2] / 2.0, to[1] + to[3] / 2.0); }
/// The ways a piece can carry the three stats, with the Light it has here.
fn ways_now(b: &Book, it: &Item, have: &[Own], want: Option<i32>) -> Vec<Way> { let Some(w) = it.ways.and_then(|k| b.ways.get(k)) else { return vec![] }; let r = rule(); let f = r.as_ref().as_ref().and_then(|r| r.of(it.content, it.place, have, want).map(|n| r.share(n.0))).unwrap_or(1.0); w.iter().map(|w| Way { z: w.z.map(|v| (v as f32 * f).round() as i32), ..*w }).collect() }
/// How many steps a button that is held has made: one at once, after 0.4 s twenty a second, from the fifteenth on five at a time. Steps of ten come seven a second.
fn steps(ms: u128, tens: bool) -> i32 { let n = (ms.saturating_sub(400) / if tens { 150 } else { 50 }) as i32; 1 + if tens { n } else { n + (n - 15).max(0) * 4 } }
/// What is under the cursor.
fn under(s: &State) -> Option<Act> { layout(OPEN.load(Relaxed), s).1.into_iter().find(|(r, _)| s.at.0 >= r[0] && s.at.0 < r[0] + r[2] && s.at.1 >= r[1] && s.at.1 < r[1] + r[3]).map(|x| x.1) }
/// The thing on the page is a new one whose Light one can choose.
fn choosable(s: &State) -> bool { s.ltab == 1 && s.typing.is_none() && s.item.is_some_and(|k| book().items.get(k).is_some_and(|i| rule().as_ref().as_ref().and_then(|r| r.of(i.content, i.place, &mine(), s.light)).is_some_and(|l| l.1))) }
/// - and + held down (A, the mouse button), and the D-pad: left and right by one, up and down by ten. The first step of a click is done already where all clicks are.
unsafe fn hold(b: &[bool; 14], was: &[bool; 14], s: &mut State) {
    static HELD: Mutex<Option<(i32, std::time::Instant, i32)>> = Mutex::new(None); let mut held = HELD.lock().unwrap(); const A: usize = 10; const PAD: [(usize, i32); 4] = [(2, -1), (3, 1), (0, 10), (1, -10)]; let key = if b[A] { Some(A) } else { PAD.iter().map(|p| p.0).find(|i| b[*i]) };
    let Some(key) = key.filter(|_| choosable(s)) else { *held = None; return }; let dir = if key == A { match under(s) { Some(Act::Light(d)) => d, _ => 0 } } else { PAD.iter().find(|p| p.0 == key).map_or(0, |p| p.1) }; if dir == 0 { *held = None; return }
    if !was[key] { *held = Some((dir, std::time::Instant::now(), 1)); if key != A { act(Act::Light(dir), s); touch(); } return }
    let Some(h) = held.as_mut().filter(|h| h.0 == dir) else { *held = None; return }; let n = steps(h.1.elapsed().as_millis(), dir.abs() > 1); if n > h.2 { act(Act::Light(dir * (n - h.2)), s); h.2 = n; touch(); }
}
#[cfg(test)] #[test] fn less_light_never_more() {
    let points: Vec<String> = (1..=400).map(|n| n.to_string()).collect(); let t = format!("5000\tx\t1\t1\t0\t-\t385\nlight\t360\t400\t100\t170\t3597\t1,6\t5001:390\t{}\n", points.join(",")); let r = Rule::read(&t).unwrap();
    let own = |c, light| Own { content: c, seeds: None, on: vec![], worn: false, lock: false, vault: false, three: None, light }; let have = [own(5000, Some(385)), own(5003, None)]; let of = |c, want| r.of(c, 6, &have, want);
    assert_eq!(of(5002, None), Some((360, true))); assert_eq!(of(5002, Some(300)), Some((300, true))); assert_eq!(of(5002, Some(361)), Some((360, true))); assert_eq!(of(5002, Some(-9)), Some((100, true)));
    assert_eq!(of(3000, None), Some((170, true))); assert_eq!(of(3000, Some(300)), Some((170, true)));      // the first year
    assert_eq!(of(5000, Some(200)), Some((385, false))); assert_eq!(of(5001, Some(200)), Some((390, false))); assert_eq!(of(5003, None), None); assert_eq!(r.of(5002, 12, &have, None), None);      // one's own, at the Postmaster, not known, an emblem
    let low = Rule { worn: 60, ..Rule::read(&t).unwrap() }; assert_eq!(low.of(5002, 6, &have, Some(1)), Some((60, false))); assert_eq!(r.share(400), 1.0); assert_eq!(r.share(100), 0.25);
    assert!(Rule::read("5000\t-\t-\t1\t0\n").is_none()); assert!(Rule::read("light\tx\n").is_none()); assert!(Rule::read("").is_none());
}
#[cfg(test)] #[test] fn a_held_button_goes_faster() { assert_eq!([0, 399, 400, 449, 450].map(|t| steps(t, false)), [1, 1, 1, 1, 2]); assert_eq!(steps(1150, false), 16); assert_eq!(steps(1200, false), 21); let far = (0..9000).step_by(10).find(|t| steps(*t, false) > 100).unwrap(); assert!((1500..2500).contains(&far), "{far}"); assert_eq!([0, 400, 550, 700].map(|t| steps(t, true)), [1, 1, 2, 3]); assert!((0..5000).all(|t| steps(t + 1, false) >= steps(t, false))); }
impl Node { /// The options to show: one that a node has twice or three times stands there once.
    fn once(&self) -> Vec<usize> { (0..self.opts.len()).filter(|&v| !self.opts[..v].contains(&self.opts[v])).collect() }
    fn pick(&self, seeds: &[u8; 8]) -> usize { if self.seed < 8 { seeds[self.seed] as usize % self.opts.len() } else { self.opts.len() - 1 } } }
const SLOTS: [(&str, usize); 17] = [("Primary", 6), ("Special", 7), ("Heavy", 8), ("Ghost", 11), ("Helmet", 1), ("Arms", 2), ("Chest", 3), ("Legs", 4), ("Class", 5), ("Shader", 13), ("Emote", 14), ("Sparrow", 10), ("Ship", 9), ("Emblem", 12), ("Horn", 15), ("Subclass", 0), ("Artifact", 16)];
const NUMBERS: [(i32, &str); 15] = [(12, "Rate of Fire"), (13, "Impact"), (14, "Range"), (15, "Charge Rate"), (16, "Velocity"), (17, "Blast Radius"), (18, "Stability"), (23, "Reload"), (20, "Magazine"), (22, "Equip Speed"), (26, "Aim Assist"), (27, "Recoil"), (2, "Armor"), (3, "Agility"), (4, "Recovery")];
/// The bar at the top of the builder: its places (their numbers in SLOTS).
const GROUPS: [(&str, &[usize]); 9] = [("subclass", &[15]), ("weapons", &[0, 1, 2]), ("armor", &[4, 5, 6, 7, 8]), ("artifact", &[16]), ("ghost", &[3]), ("emotes", &[10]), ("shaders", &[9]), ("vehicles", &[11, 12, 14]), ("emblems", &[13])];
const UPTO: [u8; 3] = [92, 178, 96]; const DOWN: [u8; 3] = [232, 98, 84]; const LESS: [u8; 3] = [255, 184, 170];      // LESS: DOWN for words on the blue page, where DOWN and UPTO cannot be read (31 Dec 2026); there more is GOLD
fn group(slot: usize) -> usize { GROUPS.iter().position(|g| g.1.contains(&slot)).unwrap_or(0) }
fn rarity(c: [u8; 3]) -> &'static str { match c { EXOTIC => "Exotic", LEGEND => "Legendary", [80, 118, 163] => "Rare", [54, 111, 66] => "Uncommon", _ => "Common" } }
/// What one was looking at in each place since the page opened, with its perks: going to another place and back loses nothing.
type Draft = Option<(u32, [u8; 8], Vec<u8>)>; static DRAFTS: Mutex<[Draft; 17]> = Mutex::new([const { None }; 17]);
fn drafted(s: &State, b: &Book) { if let (Some(i), Ok(mut d)) = (s.item.and_then(|k| b.items.get(k)), DRAFTS.lock()) { d[s.slot] = Some((i.content, s.seeds, s.on.clone())); } }
/// What is worn in a place. (An older server does not say what is worn: then the first the character has.) Until 27 Dec 2026 the squares at the left showed what had only been looked at, as if it were on.
fn held(b: &Book, have: &[Own], slot: usize) -> Option<usize> { let told = have.iter().any(|h| h.worn); have.iter().filter(|h| h.worn || !told).filter_map(|h| b.at.get(&h.content).copied()).find(|k| b.items[*k].place == SLOTS[slot].1) }
/// The numbers of an item with these perks.
fn total(b: &Book, it: &Item, seeds: &[u8; 8], on: &[u8]) -> Vec<(i32, i32)> { let mut z = it.stats.clone(); for n in it.nodes.iter().filter(|n| on.get(n.at) == Some(&b'1')) { for (a, v) in &b.opts[n.opts[n.pick(seeds)]].stats { match z.iter_mut().find(|z| z.0 == *a) { Some(z) => z.1 += v, None => z.push((*a, *v)) } } } z }
/// The perks something has: those of the character's own piece, else those it comes with.
fn rolls(it: &Item, have: &[Own]) -> ([u8; 8], Vec<u8>) { let h = have.iter().find(|h| h.content == it.content); (h.and_then(|h| h.seeds).unwrap_or(it.seeds), h.map(|h| h.on.clone()).filter(|v| v.len() == it.on.len()).unwrap_or(it.on.clone())) }
/// Intellect, discipline and strength of a piece with this roll: the real numbers of the character's own piece as long as nothing was changed, else those of the best roll.
fn three(b: &Book, it: &Item, have: &[Own], seeds: &[u8; 8], on: &[u8], want: Option<i32>) -> [i32; 3] {
    if let Some(z) = have.iter().find(|h| h.content == it.content).and_then(|h| h.three) { let r = rolls(it, have); if r.0 == *seeds && r.1 == on { return z } }
    let w = ways_now(b, it, have, want); let n = w.iter().map(|w| w.value).max().unwrap_or(0).max(0) + 1; let fits = |w: &&Way| w.seed < 0 || seeds[w.seed as usize & 7] as i32 % n == w.value;
    w.iter().find(|w| fits(w) && (w.node < 0 || on.get(w.node as usize) == Some(&b'1'))).or_else(|| w.iter().find(fits)).or(w.first()).map_or([0; 3], |w| w.z)
}
/// The real numbers of the character's own piece: one that was read from a real account has values between those of the best rolls.
fn own_three(it: &Item, have: &[Own]) -> Option<[i32; 3]> { have.iter().find(|h| h.content == it.content).and_then(|h| h.three) }
/// The levels one of the three can have on this piece, the lowest first.
fn levels(w: &[Way], i: usize) -> Vec<i32> { let mut v: Vec<i32> = w.iter().map(|w| w.z[i]).collect(); v.sort(); v.dedup(); v }
/// This one at this level, and of the ways to get there the one that changes the other two least.
fn nearest_way(w: &[Way], now: [i32; 3], i: usize, level: i32) -> Option<Way> { w.iter().filter(|w| w.z[i] == level).min_by_key(|w| (0..3).map(|k| (w.z[k] - now[k]).abs()).sum::<i32>()).copied() }
fn take_way(w: &[Way], it: &Item, way: Way, seeds: &mut [u8; 8], on: &mut [u8]) {
    for (s, best) in seeds.iter_mut().zip(it.best) { if best != 0 { *s = best; } } if way.seed >= 0 { seeds[way.seed as usize & 7] = way.value as u8; }
    if way.node >= 0 { for x in w { if let Some(v) = on.get_mut(x.node.max(0) as usize) { *v = b'0'; } } if let Some(v) = on.get_mut(way.node as usize) { *v = b'1'; } }
}
/// The three, with what each of them is for.
const THREE: [(&str, &str); 3] = [("Intellect", "Your super charges faster."), ("Discipline", "Your grenade charges faster."), ("Strength", "Your melee ability charges faster.")];
/// Choose this perk: one seed byte can hold two perks at once, so the next value that gives the wanted one here, if possible without changing the others.
fn roll(it: &Item, seeds: &mut [u8; 8], on: &mut [u8], j: usize, want: usize) { let n = &it.nodes[j]; if n.seed < 8 && n.pick(seeds) != want { let old = *seeds; let same = |v: u8| { let mut q = old; q[n.seed] = v; (n.pick(&q) == want).then(|| it.nodes.iter().filter(|x| x.seed == n.seed && x.pick(&q) != x.pick(&old)).count()) }; if let Some((_, v)) = (0..=n.top).filter_map(|v| same(v).map(|c| (c, v))).min() { seeds[n.seed] = v; } }
    if n.group != 0x811C9DC5 { for x in it.nodes.iter().filter(|x| x.group == n.group) { if let Some(v) = on.get_mut(x.at) { *v = b'0'; } } if let Some(v) = on.get_mut(n.at) { *v = b'1'; } } }
/// Behind the years stands what the character has, on it or in the vault.
const OWN: u8 = 4;
/// The kinds in this place, and the items of the chosen one (their numbers in the book).
fn choice(b: &std::sync::Arc<Book>, slot: usize, kind: usize, year: u8, find: &str) -> std::sync::Arc<(Vec<String>, Vec<usize>)> {
    // the last one is kept: the page asks for it with every movement of the cursor
    type Last = Option<(std::sync::Arc<Book>, (usize, usize, u8, String), std::sync::Arc<(Vec<String>, Vec<usize>)>)>; static LAST: Mutex<Last> = Mutex::new(None); let find = find.to_lowercase(); let own: Vec<u32> = if year == OWN { mine().iter().map(|h| h.content).collect() } else { vec![] }; let key = (slot, kind, year, format!("{find}\n{own:?}")); if let Some(l) = LAST.lock().unwrap().as_ref() { if std::sync::Arc::ptr_eq(&l.0, b) && l.1 == key { return l.2.clone() } }
    let words: Vec<&str> = find.split_whitespace().collect(); let p = SLOTS[slot].1; let mut k: Vec<String> = b.items.iter().filter(|i| i.place == p).map(|i| i.kind.clone()).collect(); k.sort(); k.dedup(); let want = if kind == 0 { None } else { k.get(kind - 1).cloned() }; let l = b.items.iter().enumerate().filter(|(_, i)| i.place == p && (year == 0 || i.year == year || year == OWN && own.contains(&i.content)) && want.as_ref().is_none_or(|w| *w == i.kind) && words.iter().all(|w| i.find.contains(w))).map(|x| x.0).collect();
    let r = std::sync::Arc::new((k, l)); *LAST.lock().unwrap() = Some((b.clone(), key, r.clone())); r
}
/// The server's last answer: number, done?, words.
fn answer() -> Option<(u64, bool, String)> { let t = std::fs::read_to_string(worn_file("closet.say")).ok()?; let mut w = t.trim_end().split('\t'); Some((w.next()?.parse().ok()?, w.next()? == "1", w.next().unwrap_or("").to_string())) }
// Orders go out one file at a time, and the next only when the last has been answered. Until 27 Dec 2026 a quick second order wrote over the first one before the server (which looks every 0.15 s) had fetched it: that click was lost.
struct Post { wait: Vec<String>, runs: bool, since: Option<std::time::Instant>, said: Option<(bool, bool, String)> }      // since: something is under way; said: done?, was something put on?, the server's words
static POST: Mutex<Post> = Mutex::new(Post { wait: Vec::new(), runs: false, since: None, said: None });
fn order(t: &str) { l!("PAGES order for the closet: {t}"); let Ok(mut p) = POST.lock() else { return }; if p.wait.last().is_none_or(|x| x != t) { p.wait.push(t.into()); } if t != "list" && p.since.is_none() { p.since = Some(std::time::Instant::now()); } if !p.runs { p.runs = true; std::thread::spawn(post); } }
/// Is an order under way? (After six seconds without an answer nothing waits for it any more.)
fn busy() -> bool { POST.lock().is_ok_and(|p| p.since.is_some_and(|t| t.elapsed().as_secs() < 6)) }
fn post() {
    let nap = |ms| std::thread::sleep(std::time::Duration::from_millis(ms)); let f = worn_file("closet.txt"); let say = |ok: bool, on: bool, t: &str| { if let Ok(mut p) = POST.lock() { p.said = Some((ok, on, t.into())); } touch(); };
    loop {
        let mut n = 0; while std::path::Path::new(&f).exists() { nap(25); n += 1; if n == 200 { say(false, false, "the server has not answered yet"); } }
        let l = { let Ok(mut p) = POST.lock() else { return }; if p.wait.is_empty() { p.runs = false; p.since = None; return } std::mem::take(&mut p.wait) }; let before = answer().map(|a| a.0); let real = l.iter().any(|x| x != "list");
        if std::fs::write(f.clone() + ".w", l.join("\n") + "\n").and_then(|_| std::fs::rename(f.clone() + ".w", &f)).is_err() { say(false, false, "the order could not be written"); continue }
        let t = std::time::Instant::now(); let got = loop { nap(20); if let Some(a) = answer().filter(|a| Some(a.0) != before) { break Some(a) } if t.elapsed().as_secs() >= 5 { break None } };
        if real { match got { Some((_, ok, t)) => say(ok, l.iter().any(|x| x.starts_with("wear ") || x.ends_with(" wear")), &t), None => say(false, false, "the server has not answered yet") } }
        if let Ok(mut p) = POST.lock() { if p.wait.is_empty() { p.since = None; } } for _ in 0..8 { nap(40); if POST.lock().is_ok_and(|p| !p.wait.is_empty()) { break } } touch();      // by now the server has written down what is worn
    }
}
/// How wide a text is, in the units of the page, by the game's own letters (a guess until they are there).
pub fn long(t: &str, size: usize) -> f32 { let k = WIDE.load(Relaxed) as f32 / 1920.0; let a = ATLAS.lock().unwrap(); let p = px(size); match nearest(&a, size) { Some(l) if k > 0.0 => t.chars().filter_map(|c| glyph(l, c, p)).map(|x| x.go).sum::<f32>() / k, _ => t.chars().count() as f32 * [11.6, 13.0, 18.0][size.min(2)] } }
/// A text in lines no wider than this.
fn wrap(t: &str, size: usize, w: f32) -> Vec<String> { let mut r: Vec<String> = vec![]; for x in t.split(' ') { if let Some(l) = r.last_mut() { let n = format!("{l} {x}"); if long(&n, size) <= w { *l = n; continue } } r.push(x.into()) } r }
/// What fits of a text: the hover box has all of it.
fn short(t: &str, w: f32) -> String { if long(t, 0) <= w { return t.into() } let mut s = t.to_string(); while s.pop().is_some() { let q = format!("{}...", s.trim_end()); if long(&q, 0) <= w { return q } } String::new() }
/// `fits` on the live link: the page of every item there is, laid out as it would be shown: which words lie on others or stand outside the page?
pub fn fits() -> String {
    let t = std::time::Instant::now(); while book().items.is_empty() && t.elapsed().as_secs() < 5 { std::thread::sleep(std::time::Duration::from_millis(20)); } let b = book(); let (mut bad, mut all) = (vec![], 0); for (k, i) in b.items.iter().enumerate() { let Some(slot) = SLOTS.iter().position(|s| s.1 == i.place) else { continue }; all += 1;
        let s = State { ltab: 1, slot, item: Some(k), seeds: i.seeds, on: i.on.clone(), at: (4.0, 540.0), ..START };
        let r: Vec<([f32; 4], String)> = { layout(2, &s) }.0.into_iter().filter_map(|o| if let Op::Text(x, y, z, _, side, t) = o { let w = long(&t, z); let h = [19.0, 24.0, 32.0][z.min(2)] * 0.72; Some(([x - match side { -1 => 0.0, 0 => w / 2.0, _ => w }, y - h / 2.0, w, h], t)) } else { None }).collect(); let edge = PAGE[0] + PAGE[2]; let hole = figure(&s);
        let mut e = None; for (n, (a, t)) in r.iter().enumerate() { if a[1] > 190.0 && a[0] + a[2] > edge { e = Some(format!("'{t}' outside")); break } if hole && a[1] > 190.0 && a[0] + a[2] > mid(2) && a[0] < mid(3) { e = Some(format!("'{t}' where the character stands")); break } if let Some((_, u)) = r[..n].iter().find(|(c, _)| a[0] + 2.0 < c[0] + c[2] && c[0] + 2.0 < a[0] + a[2] && a[1] + 2.0 < c[1] + c[3] && c[1] + 2.0 < a[1] + a[3]) { e = Some(format!("'{t}' {:.0?} on '{u}' {:.0?}", a, r[..n].iter().find(|x| x.1 == *u).map(|x| x.0).unwrap_or_default())); break } }
        if let Some(e) = e { bad.push(format!("{} {}: {e}", i.content, i.name)); } }
    for x in &bad { l!("FITS {x}"); } format!("{} of {all} pages do not fit: {}", bad.len(), bad.iter().step_by((bad.len() / 24).max(1)).take(24).cloned().collect::<Vec<_>>().join(" | "))
}
/// A text in lines of at most so many letters.
fn lines(t: &str, n: usize) -> Vec<String> { let mut r: Vec<String> = vec![]; for w in t.split(' ') { match r.last_mut() { Some(l) if l.len() + w.len() < n => { l.push(' '); l.push_str(w); } _ => r.push(w.into()) } } r }
thread_local! { static FRAMELESS: std::cell::Cell<bool> = const { std::cell::Cell::new(false) }; }
/// A field as the game draws its own (measured from LAUNCH and the settings): see-through black in a thin frame, darker and white under the cursor.
/// Not so in the Enclave and on the first page: there fields are flat, without a frame, and a white bar marks what is chosen (Project Tiger's style guide, the owner's choice of 27 Dec 2026).
fn frame(o: &mut Vec<Op>, r: [f32; 4], hot: bool, deep: bool) { if FRAMELESS.get() { return o.push(Op::Box(r, if hot || deep { HOT } else { DARK })) } let [x, y, w, h] = r; let c = if hot { WHITE } else { EDGE }; o.push(Op::Box(r, if hot || deep { DEEP } else { SHADE })); const T: f32 = 1.5; for b in [[x, y, w, T], [x, y + h - T, w, T], [x, y + T, T, h - 2.0 * T], [x + w - T, y + T, T, h - 2.0 * T]] { o.push(Op::Box(b, c)); } }
/// The blue corner of what is chosen.
fn corner(o: &mut Vec<Op>, r: [f32; 4]) { if FRAMELESS.get() { return o.push(Op::Box([r[0], r[1], 4.0, r[3]], WHITE)) } for i in 0..16 { o.push(Op::Box([r[0], r[1] + i as f32, 16.0 - i as f32, 1.0], CORNER)); } }
/// The arrow of a field that goes one on or back.
fn arrow(o: &mut Vec<Op>, r: [f32; 4], back: bool, hot: bool) { let (cx, cy) = (r[0] + r[2] / 2.0, r[1] + r[3] / 2.0); for i in 0..11 { let h = 16.0 - 1.5 * i as f32; let x = if back { cx + 5.0 - i as f32 } else { cx - 6.0 + i as f32 }; o.push(Op::Box([x, cy - h / 2.0, 1.0, h], if hot { WHITE } else { FAINT })); } }
/// Name, value and two arrows in one field; -> where the arrows are.
fn stepper(o: &mut Vec<Op>, at: (f32, f32), [x, y, w, h]: [f32; 4], name: String, value: String) -> [[f32; 4]; 2] {
    let over = |r: &[f32; 4]| at.0 >= r[0] && at.0 < r[0] + r[2] && at.1 >= r[1] && at.1 < r[1] + r[3]; frame(o, [x, y, w, h], false, false); o.push(Op::Text(x + 14.0, y + h / 2.0, 0, WHITE, -1, name)); o.push(Op::Text(x + w - 135.0, y + h / 2.0, 0, WHITE, 0, value));
    let l = [[x + w - 270.0, y, 44.0, h], [x + w - 44.0, y, 44.0, h]]; for (i, r) in l.iter().enumerate() { let hot = over(r); if hot { frame(o, *r, true, false); } arrow(o, *r, i == 0, hot); } l }
fn layout(page: u32, s: &State) -> (Vec<Op>, Vec<([f32; 4], Act)>) { FRAMELESS.set(page != 1);
    let panel = PANELS[page as usize]; let mut o: Vec<Op> = vec![]; let k = WIDE.load(Relaxed) as f32 / 1920.0; let whole = |v: f32| if k > 0.0 { (v * k).round() / k } else { v }; let float = (whole((960.0 - s.at.0) * 0.016), whole((540.0 - s.at.1) * 0.016));      // by whole points: between two of them only the cursor moves, and only that is drawn anew
     let at = (s.at.0 - float.0, s.at.1 - float.1); let mut hits: Vec<([f32; 4], Act)> = vec![]; let mut late: Vec<Op> = vec![]; let [px, py, pw, ph] = panel; let mut above: Option<f32> = None; let mut tip: Option<(String, String, Vec<String>, Vec<(&str, i32, i32)>)> = None; let inside = |r: &[f32; 4]| at.0 >= r[0] && at.0 < r[0] + r[2] && at.1 >= r[1] && at.1 < r[1] + r[3];
    macro_rules! button { ($r:expr, $t:expr, $on:expr, $a:expr) => {{ let r: [f32; 4] = $r; let a = $a; let main = a == Act::Make(true); let hot = inside(&r); let on: bool = $on; frame(&mut o, r, hot, main); if on && !main || main && page == 2 { corner(&mut o, r); } o.push(Op::Text(r[0] + r[2] / 2.0, r[1] + r[3] / 2.0, 0, WHITE, 0, $t)); hits.push((r, a)); }} }
    // a word to choose, as in the bar of the game's own pages: the chosen one white with a line below
    macro_rules! word { ($r:expr, $size:expr, $t:expr, $on:expr, $a:expr) => {{ let r: [f32; 4] = $r; let hot = inside(&r); o.push(Op::Text(r[0] + r[2] / 2.0, r[1] + r[3] / 2.0, $size, if $on || hot { WHITE } else { FAINT }, 0, $t)); if $on || hot { o.push(Op::Box([r[0] + 4.0, r[1] + r[3] - 1.0, r[2] - 8.0, if $on { 4.0 } else { 2.0 }], if $on { WHITE } else { LINE })); } hits.push((r, $a)); }} }
    let tall = if page == 1 && matches!(s.tab, 0 | 3) { 44.0 } else { 34.0 };
    macro_rules! step { ($x:expr, $y:expr, $w:expr, $name:expr, $value:expr, $a:expr) => {{ let f = $a; for (i, r) in stepper(&mut o, at, [$x, $y, $w, tall], $name, $value).into_iter().enumerate() { hits.push((r, f(if i == 0 { -1 } else { 1 }))); } }} }
    if page == 3 {
        // it lies over orbit, which has no bars of its own above and below: these are ours
        const BAND: [u8; 3] = [15, 20, 27]; for r in [[-40.0, -40.0, 2000.0, 190.0], [-40.0, FOOT, 2000.0, 100.0]] { o.push(Op::Box(r, BAND)); }
        o.push(Op::Text(px, 58.0, 2, WHITE, -1, "Welcome, Guardian".into())); o.push(Op::Text(px, 104.0, 0, GREY, -1, "Write your name and clan, then choose what you start with. You can change everything later.".into()));
        let who = s.me.clone().unwrap_or_else(me); let w = (pw - 40.0) / 3.0;
        for (i, (n, _)) in YOU.iter().enumerate() { let r = [px + (w + 20.0) * i as f32, 172.0, w, 44.0]; let on = s.typing == Some(i); let hot = inside(&r); frame(&mut o, r, hot || on, on);
            o.push(Op::Text(r[0] + 14.0, r[1] + 22.0, 0, GREY, -1, n.to_string())); let blink = on && kmd::frames() * 2 / pace::rate() as u64 % 2 == 0; o.push(Op::Text(r[0] + 130.0, r[1] + 22.0, 0, WHITE, -1, format!("{}{}", who[i], if blink { "|" } else { "" }))); hits.push((r, Act::Type(i))); }
        let (l, b) = (firsts(), book()); let (top, end) = (240.0, 930.0);
        for (i, z) in l.iter().take(3).enumerate() { let x = px + (w + 20.0) * i as f32; let r = [x, top, w, end - top]; o.push(Op::Box(r, DARK)); if inside(&r) { o.push(Op::Box(r, ROW)); } o.push(Op::Box([x, top, w, 3.0], if z.on { WHITE } else { LINE }));
            o.push(Op::Text(x + 20.0, top + 42.0, 2, WHITE, -1, z.name.clone())); for (j, t) in wrap(&z.line, 0, w - 40.0).into_iter().take(3).enumerate() { o.push(Op::Text(x + 20.0, top + 84.0 + 26.0 * j as f32, 0, GREY, -1, t)); }
            // subclass, guns and the exotic piece with their names; the pictures only where there are any (not on a friend's PC)
            let y = top + 178.0; for (j, t) in z.what.iter().take(5).enumerate() { let y = y + 70.0 * j as f32; let it = z.of.iter().filter_map(|c| b.at.get(c).and_then(|k| b.items.get(*k))).find(|k| k.name == *t); let q = [x + 20.0, y, 60.0, 60.0];
                o.push(Op::Box(q, it.map_or(ROW, |k| k.rare))); if let Some(p) = it.and_then(|k| k.pic) { o.push(Op::Pic(p, q[0], q[1], q[2], 255)); } o.push(Op::Text(x + 98.0, y + 20.0, 1, WHITE, -1, t.clone())); let kind = it.map_or(["Subclass", "Primary", "Special", "Heavy", "Exotic armor"][j].to_string(), |k| k.kind.clone()); o.push(Op::Text(x + 98.0, y + 46.0, 0, GREY, -1, kind)); }
            // away from the middle, where the cursor stands when the page comes up: a press meant for the game chooses nothing
            button!([x + 20.0, end - 66.0, w - 40.0, 46.0], format!("Begin with {}", z.name), z.on, Act::Begin(i + 1)); }
        if s.said.is_empty() { o.push(Op::Text(px, 962.0, 0, GREY, -1, "You get all three: the others wait under Loadouts in the Enclave (D-pad up on the character page). Go back to decide later.".into())); }
    } else if page == 1 {
        o.push(Op::Text(px + 30.0, py + 42.0, 3, WHITE, -1, ["Screen & View", "Controls", "Controller", "Bots", "Name & Clan", if friends::on() { friends::star::title() } else { "Friends" }, "Report a problem", "Stats"][s.tab as usize % 8].to_uppercase())); o.push(Op::Box([px + 30.0, py + 69.0, 1260.0, 1.5], LINE)); o.push(Op::Text(px + 1290.0, py + ph - 33.0, 0, GREY, 1, report::LABEL.into()));
        if matches!(s.tab, 1 | 2) { for (i, t, r) in [(1, "Keyboard & Mouse", [px + 850.0, py + 24.0, 220.0, 40.0]), (2, "Controller", [px + 1110.0, py + 24.0, 160.0, 40.0])] { word!(r, 0, t.into(), s.tab == i, Act::Tab(i)); } }
        let (x, y) = (px + 30.0, py + 96.0);
        match s.tab {
            0 => { let v = unsafe { window::video() }; for (i, (n, t)) in [("Full screen (F11)", if v.0 { "On".into() } else { "Off".to_string() }), ("Window size", format!("{} x {}", v.1, v.2)), ("Screen", format!("{} of {}", v.3 + 1, v.4)), ("Picture", ["16:9 with bars", "Stretched 16:9", "16:9, edges cut", "Whole window"][v.6 as usize % 4].into()), ("Vertical sync", if v.5 { "On".into() } else { "Off".into() }), ("Field of view", match view::FOV.load(Relaxed) { 0 => "Default, 77".into(), x => x.to_string() }), ("Frame rate", if pace::wish() == pace::rate() { format!("{}", pace::rate()) } else { format!("{}, after a restart", pace::wish()) }), ("Text chat", if chat::on() { "On".into() } else { "Off".into() })].into_iter().enumerate() { step!(x, y + 54.0 * i as f32, 1260.0, if i == 6 { format!("{n}{}", pace::advice()) } else { n.to_string() }, t, |d| Act::Video(i, d)); } }
            1 | 2 => { let mut y = y; for (k, (name, note)) in FOLDS.iter().enumerate() { if (k > 1) != (s.tab == 2) { continue } let on = s.fold == Some(k); let r = [x, y, 1260.0, 40.0]; let hot = inside(&r); frame(&mut o, r, hot, on); if on { o.push(Op::Box([x, y, 5.0, 40.0], WHITE)); } o.push(Op::Text(x + 20.0, y + 20.0, 1, WHITE, -1, name.to_string()));
                    o.push(Op::Text(x + 1200.0, y + 20.0, 0, GREY, 1, if on { String::new() } else { note.to_string() })); o.push(Op::Box([x + 1220.0, y + 19.0, 18.0, 2.0], WHITE)); if !on { o.push(Op::Box([x + 1228.0, y + 11.0, 2.0, 18.0], WHITE)); } hits.push((r, Act::Fold(k))); y += 48.0; if !on { continue }
                    match k {
                        0 => { let n = controls::names(); let half = n.len().div_ceil(2); for (i, t) in n.iter().enumerate() { let (cx, cy) = (x + 640.0 * (i / half) as f32, y + 38.0 * (i % half) as f32); frame(&mut o, [cx, cy, 620.0, 34.0], false, false); o.push(Op::Text(cx + 14.0, cy + 17.0, 0, WHITE, -1, t.to_string()));
                                for j in 0..2 { let id = 100 + 2 * i + j; let ask = controls::asking() == id; button!([cx + 312.0 + 154.0 * j as f32, cy, 154.0, 34.0], if ask { "press a key".into() } else { unsafe { controls::key(i, j) } }, ask, Act::Key(id)); } }
                            y += 38.0 * half as f32 + 6.0; button!([x, y, 620.0, 36.0], "Reset keys to default".into(), false, Act::Preset(false)); button!([x + 640.0, y, 620.0, 36.0], "Use the keys of Destiny 2".into(), false, Act::Preset(true)); y += 48.0; }
                        1 => { step!(x, y, 1260.0, "Sensitivity".to_string(), format!("{:.2}", mouse::sens()), |d| Act::Speed(0, d)); step!(x, y + 40.0, 1260.0, "While aiming".to_string(), format!("x {:.2}", controls::ads()), |d| Act::Speed(1, d)); y += 84.0;
                            for (i, t) in ["Toggle aim", "Hold to crouch", "Hold to sprint", "Invert look"].iter().enumerate() { let on = controls::option(i); button!([x + 317.0 * i as f32, y, 309.0, 34.0], format!("{t}: {}", if on { "on" } else { "off" }), on, Act::Flip(i)); } y += 48.0; }
                        // what the controller's sticks do is drawn beside the rows: white the thumb, gold what the game gets. The dots (Live) move without the page being drawn anew.
                        2 => { for (i, n) in ["Turning left and right", "Looking up and down", "Both, while aiming down sights", "Response curve"].iter().enumerate() { step!(x, y + 40.0 * i as f32, 880.0, n.to_string(), padset::shown(padset::LOOK + i), |d| Act::Pad(padset::LOOK + i, d)); }
                            for (i, t) in ["Invert left and right", "Invert up and down"].iter().enumerate() { let v = padset::shown(padset::FLIP + i); button!([x + 444.0 * i as f32, y + 166.0, 436.0, 34.0], format!("{t}: {v}"), v == "on", Act::Pad(padset::FLIP + i, 1)); }
                            let c = padset::set().curve; let (gx, gy, g) = (x + 995.0, y, 200.0); o.push(Op::Box([gx, gy, g, g], DARK)); for i in 0..=40 { let t = i as f32 / 40.0; if c != 0 { o.push(Op::Box([gx + g * t - 1.0, gy + g * (1.0 - t) - 1.0, 2.0, 2.0], LINE)); } o.push(Op::Box([gx + g * t - 2.0, gy + g * (1.0 - padset::bend(c, t)) - 2.0, 4.0, 4.0], GOLD)); }
                            o.push(Op::Text(x, y + 220.0, 0, GREY, -1, "Works on top of the game's own sensitivity. x 1.00 and Default change nothing.".into())); y += 244.0; }
                        3 => { for (i, (n, k)) in [("Left stick, center", 0), ("Left stick, each axis", 2), ("Left stick, outer edge", 4), ("Right stick, center", 1), ("Right stick, each axis", 3), ("Right stick, outer edge", 5)].into_iter().enumerate() { step!(x, y + 40.0 * i as f32, 880.0, n.to_string(), padset::shown(k), |d| Act::Pad(k, d)); }
                            let v = padset::set(); let l = padset::live(); for k in 0..2 { let (cx, cy, r) = (x + 1000.0 + 180.0 * k as f32, y + 84.0, 80.0); let part = |p: i32| p as f32 / 100.0; o.push(Op::Disc(cx, cy, r, DARK, LINE, 2.0)); if v.edge[k] > 0 { o.push(Op::Disc(cx, cy, r * (1.0 - part(v.edge[k])), DARK, LINE, 1.0)); }
                                let a = r * part(v.dead[2 + k]); if a > 0.0 { o.push(Op::Box([cx - r, cy - a, 2.0 * r, 2.0 * a], ROW)); o.push(Op::Box([cx - a, cy - r, 2.0 * a, 2.0 * r], ROW)); } let d = if v.dead[k] < 0 { 24 } else { v.dead[k] }; if d > 0 { o.push(Op::Disc(cx, cy, r * part(d), ROW, LINE, 1.0)); } o.push(Op::Text(cx, cy + 104.0, 0, GREY, 0, ["Left", "Right"][k].into()));
                                if let Some((p, q)) = &l { for (p, c) in [(p, WHITE), (q, GOLD)] { late.push(Op::Live(cx + r * p.a[2 + 2 * k], cy - r * p.a[3 + 2 * k], 5.0, c)); } } }
                            o.push(Op::Text(x + 1090.0, y + 220.0, 0, GREY, 0, "White: thumb. Gold: game.".into())); o.push(Op::Text(x, y + 256.0, 0, GREY, -1, "Default is the game's own, about 24 %. Outer edge: how much earlier the stick counts as fully pushed.".into())); y += 280.0; }
                        4 => { for (i, n) in ["Left trigger begins at", "Left trigger is fully pulled at", "Right trigger begins at", "Right trigger is fully pulled at", "Vibration"].iter().enumerate() { step!(x, y + 40.0 * i as f32, 880.0, n.to_string(), padset::shown(padset::TRIG + i), |d| Act::Pad(padset::TRIG + i, d)); }
                            let v = padset::set().trig; let l = padset::live(); for k in 0..2 { let (tx, ty, w) = (x + 940.0, y + 37.0 + 80.0 * k as f32, 300.0); let at = |v: f32| tx + w * v; let (a, z) = (at(v[2 * k] as f32 / 100.0), at(v[2 * k + 1] as f32 / 100.0)); o.push(Op::Box([tx, ty - 3.0, w, 6.0], ROW)); o.push(Op::Box([a, ty - 3.0, z - a, 6.0], LINE)); for m in [a, z] { o.push(Op::Box([m - 1.0, ty - 10.0, 2.0, 20.0], WHITE)); }
                                if let Some((p, q)) = &l { late.push(Op::Live(at(p.a[k]), ty, 5.0, WHITE)); late.push(Op::Live(at(q.a[k]), ty, 5.0, GOLD)); } }
                            o.push(Op::Text(x + 1090.0, y + 177.0, 0, GREY, 0, "White: finger. Gold: game.".into())); o.push(Op::Text(x, y + 216.0, 0, GREY, -1, "A PlayStation controller vibrates only when connected by cable.".into())); y += 240.0; }
                        _ => { let by = padset::set().by; for (i, (t, what)) in padset::DOES.iter().enumerate() { let (cx, cy) = (x + 640.0 * (i / 8) as f32, y + 38.0 * (i % 8) as f32); frame(&mut o, [cx, cy, 620.0, 34.0], false, false); o.push(Op::Text(cx + 14.0, cy + 17.0, 0, WHITE, -1, t.to_string()));
                                let ask = s.asked.as_ref().is_some_and(|a| a.0 == *what); button!([cx + 312.0, cy, 308.0, 34.0], if ask { "press a button".into() } else { padset::called(by[*what] as usize).to_string() }, ask, Act::Button(*what)); }
                            y += 310.0; button!([x, y, 620.0, 36.0], "Reset buttons to default".into(), false, Act::Afresh(true)); o.push(Op::Text(x + 654.0, y + 18.0, 0, GREY, -1, "The two buttons trade places. Names: Default layout.".into())); y += 56.0; o.push(Op::Text(x, y, 0, GREY, -1, "In menus the buttons do not change.".into())); y += 24.0; }
                    } }
                if s.tab == 2 { let sure = s.sure.as_deref() == Some("pad") && s.sure_at.is_some_and(|t| t.elapsed().as_secs() < 5); button!([x, y + 8.0, 620.0, 36.0], if sure { "Sure?".into() } else { "Reset the controller to default".into() }, sure, Act::Afresh(false)); } }
            3 => { step!(x, y, 1260.0, "Bots".to_string(), LONG7[way()].to_string(), |d| Act::Bots(d));
                o.push(Op::Text(x, y + 76.0, 0, GREY, -1, "The same setting as the BOTS button above LAUNCH.".into())); o.push(Op::Text(x, y + 104.0, 0, GREY, -1, "Some are good and some are not, like real people.".into())); }
            4 => { let l = s.me.clone().unwrap_or_else(me); for (i, (n, most)) in YOU.iter().enumerate() { let y = y + 54.0 * i as f32; let on = s.typing == Some(i); let r = [x, y, 1260.0, 44.0]; let hot = inside(&r); frame(&mut o, r, hot || on, on);
                    o.push(Op::Text(x + 14.0, y + 22.0, 0, WHITE, -1, n.to_string())); let blink = on && kmd::frames() * 2 / pace::rate() as u64 % 2 == 0; o.push(Op::Text(x + 330.0, y + 22.0, 0, WHITE, -1, format!("{}{}", l[i], if blink { "|" } else { "" }))); o.push(Op::Text(x + 1246.0, y + 22.0, 0, GREY, 1, format!("{} of {most}", l[i].chars().count()))); hits.push((r, Act::Type(i))); }
                o.push(Op::Text(x, y + 184.0, 0, GREY, -1, if s.typing.is_some() { "Enter saves, Escape cancels, Tab goes to the next line, Ctrl+V pastes. Or select a character:" } else if user::told().is_some() { "" } else { "Select a line to change it. Others see a new name from the next match on, a new clan at once." }.into())); if let Some(n) = user::told().filter(|_| s.typing.is_none()) { o.push(Op::Text(x, y + 184.0, 0, WHITE, -1, format!("On this star you are {n}. Only its owner can change that."))); o.push(Op::Text(x, y + 212.0, 0, GREY, -1, "What stands above is yours everywhere else.".into())); }  if s.typing.is_some() { for (n, c) in PICK.chars().enumerate() { let r = [x + 45.0 * (n % 28) as f32, y + 210.0 + 45.0 * (n / 28) as f32, 41.0, 41.0]; let hot = inside(&r); frame(&mut o, r, hot, false); o.push(Op::Text(r[0] + 20.5, r[1] + 20.5, 0, if hot { WHITE } else { FAINT }, 0, c.to_string())); hits.push((r, Act::Put(c))); } } }
            5 if friends::on() => friends::layout(s, x, y, at, &mut o, &mut hits),
            5 => { let l = invite(); let done = COPIED.load(Relaxed); let name = |i: u32, t: &str| if done == i { "Copied".to_string() } else { t.to_string() };
                if l.is_empty() { o.push(Op::Text(x, y + 17.0, 0, WHITE, -1, "No line to other PCs is open.".into())); o.push(Op::Text(x, y + 45.0, 0, GREY, -1, "Start the game with PLAY WITH FRIENDS and what a friend has to type stands here.".into())); }
                else { o.push(Op::Text(x, y + 17.0, 0, GREY, -1, "Your friend starts PLAY on their PC and types this. From then on they are in your matches.".into())); }
                for (i, (a, b)) in l.iter().take(3).enumerate() { let y = y + 46.0 + 46.0 * i as f32; o.push(Op::Box([x, y, 1126.0, 38.0], ROW)); o.push(Op::Text(x + 14.0, y + 19.0, 0, WHITE, -1, a.clone())); o.push(Op::Text(x + 400.0, y + 19.0, 1, GOLD, -1, b.clone())); button!([x + 1134.0, y, 126.0, 38.0], name(i as u32 + 1, "Copy"), done == i as u32 + 1, Act::Copy(i as u32 + 1)); }
                if l.len() > 1 { button!([x, y + 192.0, 620.0, 38.0], name(9, "Copy address and code together"), false, Act::Copy(9)); o.push(Op::Text(x + 640.0, y + 211.0, 0, GREY, -1, "Your friend pastes it where PLAY asks for the address.".into())); }
                step!(x, y + 260.0, 1260.0, "A friend plays".to_string(), ["On either side", "With you", "Against you"][teams::wish()].to_string(), |d| Act::Friend(d)); o.push(Op::Text(x, y + 320.0, 0, GREY, -1, "Counts from the next match on.".into())); }
            6 => { let Ok(f) = report::FORM.lock() else { return (o, hits) }; let on = s.typing == Some(TELL); let r = [x, y + 30.0, 1260.0, 112.0]; let hot = inside(&r); let kept = report::kept();
                o.push(Op::Text(x, y + 10.0, 0, WHITE, -1, "What was wrong? One or two sentences help the most.".into())); frame(&mut o, r, hot || on, on); let blink = on && kmd::frames() * 2 / pace::rate() as u64 % 2 == 0;
                if f.text.is_empty() && !on { o.push(Op::Text(x + 14.0, y + 50.0, 0, FAINT, -1, "Select this and write, for example: my shots went through him behind the crate.".into())); } let l = wrap(&f.text, 0, 1226.0); let n = l.len().min(4); let cut = l.len() - n; for (i, t) in l.iter().skip(cut).enumerate() { o.push(Op::Text(x + 14.0, y + 48.0 + 25.0 * i as f32, 0, WHITE, -1, format!("{t}{}", if blink && i + 1 == n { "|" } else { "" }))); } if blink && n == 0 { o.push(Op::Text(x + 14.0, y + 48.0, 0, WHITE, -1, "|".into())); }
                o.push(Op::Text(x + 1260.0, y + 10.0, 0, GREY, 1, format!("{} of {}", f.text.chars().count(), report::LONGEST))); hits.push((r, Act::Tell(0))); step!(x, y + 154.0, 1260.0, "What is it about?".to_string(), report::SORTS[f.sort % report::SORTS.len()].to_string(), |d| Act::Tell(if d < 0 { 1 } else { 2 }));
                match kept { Some(m) => button!([x, y + 200.0, 1260.0, 36.0], format!("The picture from when you pressed F8, {}: {}", match m { 0 => "just now".into(), 1 => "a minute ago".to_string(), m => format!("{m} minutes ago") }, if f.picture { "goes in (select to leave it out)" } else { "stays out (select to put it in)" }), f.picture, Act::Tell(3)), None => o.push(Op::Text(x, y + 218.0, 0, GREY, -1, "No picture yet: press F8 at the moment you see the problem, anywhere in the game, then come here.".into())) }
                button!([x, y + 252.0, 620.0, 44.0], if f.busy { "One moment ...".into() } else { "Send the report".into() }, false, Act::Tell(4)); if f.made { button!([x + 640.0, y + 252.0, 620.0, 44.0], "Open the folder".into(), false, Act::Tell(5)); }
                for (i, t) in wrap(&f.said, 0, 1240.0).into_iter().take(2).enumerate() { o.push(Op::Text(x, y + 320.0 + 25.0 * i as f32, 0, GOLD, -1, t)); }
                let mut y = y + 400.0; for (t, c) in [("If you play on a star, the report is sent to it. Without a star it stays on your PC: send us the file on Discord.", WHITE), ("In it: your sentence, the picture, the last minutes of the game's and the server's log, frame rate, graphics card and driver, Windows, screens, memory, processor and settings, the map and the mode.", GREY),
                    ("Taken out: your Windows name and folders, the PC's name, addresses, codes, chat, accounts. Other people become Player 1, 2, 3.", GREY), ("The picture is not changed: it shows what was on your screen, names too. The file WHAT IS IN HERE in the report says all this again.", GREY)] { for l in wrap(t, 0, 1250.0) { o.push(Op::Text(x, y, 0, c, -1, l)); y += 26.0; } y += 6.0; } }
            7 => stats::page(&mut o, &mut hits, at, x, y),
            _ => {} }
    } else {
        // the bar at the top as in the user's picture (notes/loadout-editor-layout.md): loadouts, then the kinds of places
        let now = word_now(s); let names: Vec<&str> = std::iter::once("loadouts").chain(GROUPS.iter().map(|g| g.0)).chain((words() > GROUPS.len() + 1).then_some("supplies")).collect(); let guess = |t: &str| t.chars().map(|c| match c { 'i' | 'l' | 't' | 'f' => 6.5, 'r' => 8.5, 'm' | 'w' => 18.5, _ => 12.3 }).sum::<f32>(); let room = (PLATE[0] - 24.0 - px - 30.0 - names.iter().map(|t| guess(t)).sum::<f32>()) / (names.len() - 1) as f32; let mut wx = px + 30.0;
        for (i, t) in names.iter().enumerate() { let w = guess(t); word!([wx - room / 2.0, py + 18.0, w + room, 46.0], 0, t.to_string(), now == i, Act::Cat(i)); wx += w + room; }
        let (x, y) = (px + 30.0, py + 86.0); o.push(Op::Text(x, FOOT + 28.0, 3, WHITE, -1, "ENCLAVE".into()));      // in the bar below, at the left, where the game has nothing (pieces())
        if s.ltab == 1 {
            let b = book(); let have = mine(); let mut seen: Option<usize> = None; let c = choice(&b, s.slot, s.kind, s.year, &s.find); let (kinds, l) = (&c.0, &c.1); let worn = held(&b, &have, s.slot); let end = py + ph - 124.0; let foot = py + ph - 106.0;
            // a list of things to choose: search line, kinds, the things, pages and years below. $wide: the whole width is there for it
            macro_rules! list { ($x:expr, $cols:expr, $wide:expr) => {{ let (x, cols, wide): (f32, usize, bool) = ($x, $cols, $wide); let full = CELL * cols as f32 - 6.0;
                if !b.items.is_empty() { let r = [x + full - 300.0, y, 300.0, 34.0]; let on = s.typing == Some(FIND); let hot = inside(&r); frame(&mut o, r, hot || on, on); let blink = on && kmd::frames() * 2 / pace::rate() as u64 % 2 == 0;
                o.push(Op::Text(r[0] + 14.0, y + 17.0, 0, if s.find.is_empty() { FAINT } else { WHITE }, -1, if s.find.is_empty() && !on { if wide { "Search name or perk" } else { "Search name" }.into() } else { format!("{}{}", s.find, if blink { "|" } else { "" }) })); hits.push((r, Act::Find)); }
                if kinds.len() > 1 { let name = |i: usize| if i == 0 { "All".to_string() } else { kinds[i - 1].clone() }; let sum: f32 = (0..=kinds.len()).map(|i| long(&name(i), 0)).sum(); let gap = ((full - 320.0 - sum) / (kinds.len() + 1) as f32).clamp(4.0, 44.0); let mut kx = x; for i in 0..=kinds.len() { let w = long(&name(i), 0) + gap; word!([kx, y, w, 34.0], 0, name(i), i == s.kind, Act::Kind(i as i32)); kx += w; } }
                let y = y + 48.0; if b.items.is_empty() { for (i, t) in (if b.stamp.is_none() { ["The list is on its way ...", ""] } else { ["The names and pictures of the items are missing on this PC, so there is nothing to choose from.", "Your gear is on the game's own character page. Loadouts still work: open the first tab above."] }).iter().enumerate() { o.push(Op::Text(x, y + 30.0 + 28.0 * i as f32, 0, if i == 0 { WHITE } else { GREY }, -1, t.to_string())); } }
                for (i, k) in l.iter().skip(s.first).take(cols * LINES).enumerate() { let it = &b.items[*k]; let r = [x + CELL * (i % cols) as f32, y + CELL * (i / cols) as f32, CELL - 6.0, CELL - 6.0]; let hot = inside(&r); if hot && !STILL.load(Relaxed) { seen = Some(*k); } let own = have.iter().any(|h| h.content == it.content); let now = s.item == Some(*k); let on = worn == Some(*k);
                    if hot || now || on { let e = if hot || now { 3.0 } else { 1.5 }; o.push(Op::Box([r[0] - e, r[1] - e, r[2] + 2.0 * e, r[3] + 2.0 * e], WHITE)); } o.push(Op::Box(r, it.rare)); if let Some(p) = it.pic { o.push(Op::Pic(p, r[0], r[1], r[2], 255)); } else { o.push(Op::Text(r[0] + r[2] / 2.0, r[1] + r[3] / 2.0, 0, WHITE, 0, it.name.chars().take(7).collect())); }
                    if own { o.push(Op::Box([r[0], r[1] + r[3] - 6.0, r[2], 6.0], WHITE)); } if hot { let mut w = vec![]; if on { w.push("Equipped.".to_string()); } else if have.iter().any(|h| h.content == it.content && h.vault) { w.push("In your vault.".to_string()); } else if own { w.push("In your inventory.".to_string()); } if !wide && !on { w.push(if now { "Select again to equip it.".into() } else { "Select to look at it.".to_string() }); }
                        // a gun's numbers beside those of the one in the hand, as the game compares them
                        let bars = if (6..=8).contains(&it.place) { let of = |k: usize| { let i = &b.items[k]; let (q, on) = rolls(i, &have); total(&b, i, &q, &on) }; let (z, a) = (of(*k), worn.map(of)); let g = |z: &Vec<(i32, i32)>, n: i32| z.iter().find(|x| x.0 == n).map_or(0, |x| x.1); if let Some(i) = worn.filter(|_| !on) { w.push(format!("Compared with {}:", b.items[i].name)); } NUMBERS.iter().map(|(n, t)| (*t, g(&z, *n), a.as_ref().map_or(g(&z, *n), |a| g(a, *n)))).filter(|x| x.1 != 0 || x.2 != 0).collect() } else { vec![] };
                        tip = Some((it.name.clone(), format!("{} {} {}, Year {}", rarity(it.rare), it.element, it.kind, it.year).split_whitespace().collect::<Vec<_>>().join(" "), w, bars)); } hits.push((r, Act::Item(*k))); }
                // the empty places of a short page: only their corners, as in the game's own inventory
                if !l.is_empty() { for i in l.len().saturating_sub(s.first).min(cols * LINES)..cols * LINES { let (cx, cy, z) = (x + CELL * (i % cols) as f32, y + CELL * (i / cols) as f32, CELL - 6.0); for (a, e) in [(0.0, 0.0), (z - 9.0, 0.0), (0.0, z - 1.0), (z - 9.0, z - 1.0)] { o.push(Op::Box([cx + a, cy + e, 9.0, 1.0], ROW)); } for (a, e) in [(0.0, 0.0), (z - 1.0, 0.0), (0.0, z - 9.0), (z - 1.0, z - 9.0)] { o.push(Op::Box([cx + a, cy + e, 1.0, 9.0], ROW)); } } }
                let n = l.len().div_ceil(cols * LINES).max(1); if n > 1 { let w = if wide { 160.0 } else { 90.0 }; let m = if wide { 380.0 } else { 220.0 }; button!([x, foot, w, 40.0], "Back".into(), false, Act::Turn(-1)); o.push(Op::Text(x + m, foot + 20.0, 0, GREY, 0, if wide { format!("Page {} of {n}, {} items", s.first / (cols * LINES) + 1, l.len()) } else { format!("Page {} of {n}", s.first / (cols * LINES) + 1) })); button!([x + 2.0 * m - w, foot, w, 40.0], "Next".into(), false, Act::Turn(1)); }
                let slim = cols < 8; let (yx, yw) = if wide { (x + full - 590.0, 118.0) } else if slim { (x, full / 5.0) } else { (x + full - 405.0, 81.0) }; let foot = if slim { foot + 44.0 } else { foot }; const ERAS: [&str; 5] = ["All years", "Year 1", "Year 2", "Year 3", "Yours"]; if !b.items.is_empty() { let sum = ERAS.iter().map(|t| long(t, 0)).sum::<f32>(); let air = ((yw * 5.0 - sum) / 5.0).max(10.0); let mut ex = if slim { yx } else { x + full - sum - 5.0 * air }; for (i, t) in ERAS.iter().enumerate() { let w = long(t, 0) + air; word!([ex, foot, w, 34.0], 0, t.to_string(), s.year == i as u8, Act::Year(i as u8)); ex += w; } }
                if l.is_empty() && !b.items.is_empty() { o.push(Op::Text(x, y + 30.0, 0, GREY, -1, if s.find.is_empty() { if s.year == OWN { "You have nothing of this kind." } else { "Nothing of this kind from that year." }.into() } else { format!("No item or perk here is called \"{}\".", s.find) })); }
                if wide && n == 1 && !l.is_empty() { o.push(Op::Text(x, foot + 20.0, 0, GREY, -1, "A white line marks what you already have.".into())); }
            }} }
            // the places, one below the other, with what lies in them
            let g = GROUPS[group(s.slot)].1; let tall = 134.0; o.push(Op::Box([x, y, 124.0, tall * g.len() as f32], DARK));
            for (i, k) in g.iter().enumerate() { let r = [x, y + tall * i as f32, 124.0, tall]; let (on, hot) = (*k == s.slot && s.bars.is_none(), inside(&r)); if on || hot { o.push(Op::Box(r, if on { HOT } else { ROW })); } if on { o.push(Op::Box([r[0], r[1], 5.0, r[3]], WHITE)); }
                o.push(Op::Text(x + if long(&SLOTS[*k].0.to_uppercase(), 0) > 114.0 { 65.0 } else { 62.0 }, r[1] + 17.0, 0, if on || hot { WHITE } else { GREY }, 0, { let t = SLOTS[*k].0; let u = t.to_uppercase(); if long(&u, 0) > 123.0 { t.to_string() } else { u } })); let q = [x + 15.0, r[1] + 33.0, 94.0, 94.0]; let it = held(&b, &have, *k).and_then(|k| b.items.get(k));
                if let Some(i) = it { o.push(Op::Box([q[0] - 2.0, q[1] - 2.0, 98.0, 98.0], if on { WHITE } else { LINE })); o.push(Op::Box(q, i.rare)); } else { o.push(Op::Box(q, DARK)); for l in [[q[0], q[1], q[2], 1.5], [q[0], q[1] + q[3] - 1.5, q[2], 1.5], [q[0], q[1], 1.5, q[3]], [q[0] + q[2] - 1.5, q[1], 1.5, q[3]]] { o.push(Op::Box(l, LINE)); } o.push(Op::Text(q[0] + q[2] / 2.0, q[1] + q[3] / 2.0, 0, FAINT, 0, if b.items.is_empty() { "" } else { "Empty" }.into())); } if let Some(p) = it.and_then(|i| i.pic) { o.push(Op::Pic(p, q[0], q[1], q[2], 255)); } hits.push((r, Act::Slot(*k))); }
            let could = can(); let could = could.as_ref().as_ref().filter(|_| figure(s) && s.slot != 9); if let Some(c) = could { let r = [x, y + 690.0, 124.0, 88.0]; let (on, hot) = (s.bars.is_some(), inside(&r)); o.push(Op::Box(r, if on || hot { HOT } else { DARK })); if on { o.push(Op::Box([r[0], r[1], 5.0, r[3]], WHITE)); }      // all of it together: its tiers
                let (a, z) = (c.now.iter().sum::<i32>(), c.best([0; 3]).iter().sum::<i32>()); o.push(Op::Text(x + 62.0, r[1] + 17.0, 0, if on || hot { WHITE } else { GREY }, 0, "STATS".into())); o.push(Op::Text(x + 62.0, r[1] + 43.0, 1, WHITE, 0, format!("T{a}"))); if z > a { o.push(Op::Text(x + 62.0, r[1] + 70.0, 0, GOLD, 0, format!("up to T{z}"))); } hits.push((r, Act::Bars)); }
            let x = x + 144.0;
            if let (Some(set), Some(c)) = (s.bars, could) {
                // three bars, five steps each: white is what one sets, green what comes with it, dark what the worn pieces cannot do beside the other two
                let w = 472.0; let set = c.at(set); let z = c.gives(set); let sum = |t: [i32; 3]| t.iter().sum::<i32>(); let most = c.best([0; 3]); let all: Vec<i32> = (0..3).map(|i| c.all.iter().map(|t| t.0[i]).max().unwrap_or(0)).collect();
                o.push(Op::Box([x, y, w, 76.0], ROW)); o.push(Op::Text(x + 16.0, y + 25.0, 2, WHITE, -1, "Stats".into())); o.push(Op::Text(x + 16.0, y + 61.0, 0, WHITE, -1, "ALL YOU WEAR TOGETHER".into()));
                for i in 0..3 { let far = c.reach(set, i); let top = bar(i, 1)[1]; o.push(Op::Text(x, top - 18.0, 0, WHITE, -1, THREE[i].0.to_uppercase())); o.push(Op::Text(x + w - 3.0, top - 18.0, 0, if z[i] > c.now[i] { GOLD } else if z[i] < c.now[i] { LESS } else { WHITE }, 1, if z[i] != c.now[i] { format!("T{}, now T{}", z[i], c.now[i]) } else { format!("T{}", z[i]) }));
                    for k in 1..=5 { let r = bar(i, k); let k = k as i32; let hot = inside(&r) && !STILL.load(Relaxed); if hot { o.push(Op::Box([r[0] - 3.0, r[1] - 3.0, r[2] + 6.0, r[3] + 6.0], LINE)); } if k <= set[i] { o.push(Op::Box(r, WHITE)); } else if k <= z[i] { o.push(Op::Box(r, UPTO)); } else if k <= far { o.push(Op::Box(r, HOT)); o.push(Op::Box([r[0], r[1] + r[3] - 3.0, r[2], 3.0], WHITE)); } else { o.push(Op::Box(r, DARK)); } hits.push((r, Act::Bar(i, if k == 1 && set[i] == 1 { 0 } else { k }))); }
                    o.push(Op::Text(x, top + 62.0, 0, GREY, -1, { let t = ["Super", "Grenade", "Melee"][i]; if far < 5 { format!("{t} charges faster. Up to T{far}{}", if all[i] > far { " here." } else { "." }) } else { format!("{t} charges faster.") } })); }
                let m = y + 496.0; o.push(Op::Box([x, m - 18.0, w, 1.5], LINE)); o.push(Op::Text(x, m + 18.0, 2, WHITE, -1, format!("T{}", sum(z)))); o.push(Op::Text(x + 100.0, m + 18.0, 0, if sum(most) > sum(z) { GOLD } else { GREY }, -1, if sum(most) > sum(z) { format!("T{} is possible with this armor", sum(most)) } else { format!("T{} is the most with this armor", sum(most)) }));
                // before anything is done: which pieces get another two of the three
                let new = c.new(z); let named: Vec<String> = [1usize, 2, 3, 4, 5, 11, 16].iter().filter(|p| new.contains(p)).filter_map(|p| SLOTS.iter().find(|s| s.1 == *p).copied()).map(|s| if s.1 == 5 { "class item".into() } else { s.0.to_lowercase() }).collect(); let grey = |o: &mut Vec<Op>, r: [f32; 4], t: &str| { o.push(Op::Box(r, SHADE)); o.push(Op::Text(r[0] + r[2] / 2.0, r[1] + r[3] / 2.0, 0, GREY, 0, t.into())); };
                let say: Vec<(String, [u8; 3])> = if c.all.len() == 1 { vec![("Nothing you wear has a choice of stats.".into(), GREY)] } else { let mut l = vec![]; if z == c.now { l.push(("Bright steps are possible, dark ones are not.".to_string(), GREY)); l.push(("Lower a bar to raise another one.".into(), GREY)); } else if new.is_empty() { l.push(("Only nodes change, no new stats.".into(), WHITE)); } else { l.extend(wrap(&format!("{} new stats: {}.", if new.len() == 1 { "1 piece gets".to_string() } else { format!("{} pieces get", new.len()) }, named.join(", ")), 0, w).into_iter().map(|t| (t, WHITE))); } if z != set { l.push(("Green comes along with what you set.".into(), GREY)); } l }; for (n, (t, col)) in say.into_iter().take(4).enumerate() { o.push(Op::Text(x, m + 60.0 + 25.0 * n as f32, 0, col, -1, t)); }
                if set == most { grey(&mut o, under_bars(0), "Most"); } else { button!(under_bars(0), "Most".into(), false, Act::Most); } if s.back { button!(under_bars(1), "Undo".into(), false, Act::Back); } else { grey(&mut o, under_bars(1), "Undo"); } if z == c.now { grey(&mut o, under_bars(2), "Equipped"); } else { button!(under_bars(2), "Apply".into(), true, Act::Spread); }
                // to the right of the character: what is worn, and what each piece gives
                for (n, k) in [4usize, 5, 6, 7, 8, 3, 16].iter().enumerate() { let q = [RIGHT, y + 96.0 * n as f32, px + pw - 30.0 - RIGHT, 88.0]; o.push(Op::Box(q, DARK)); let known = c.pieces.iter().find(|p| p.0 == SLOTS[*k].1); let z = known.map(|p| p.1); let words = |z: [i32; 3]| { let t: Vec<String> = (0..3).filter(|i| z[*i] > 0).map(|i| format!("{} {}", THREE[i].0, z[i])).collect(); if t.is_empty() { "No stats".to_string() } else { t.join(", ") } }; let Some(it) = held(&b, &have, *k).map(|k| &b.items[k]) else { let name = if SLOTS[*k].1 == 5 { "Class item" } else { SLOTS[*k].0 }; o.push(Op::Text(q[0] + 104.0, q[1] + 28.0, 1, if z.is_some() { WHITE } else { FAINT }, -1, known.map(|p| p.2.clone()).filter(|n| !n.is_empty()).unwrap_or(name.to_string()))); o.push(Op::Text(q[0] + 104.0, q[1] + 61.0, 0, GREY, -1, z.map_or("Nothing".into(), words))); continue }; o.push(Op::Box([q[0], q[1], 88.0, 88.0], it.rare)); if let Some(p) = it.pic { o.push(Op::Pic(p, q[0], q[1], 88.0, 255)); }
                    o.push(Op::Text(q[0] + 104.0, q[1] + 28.0, 1, WHITE, -1, it.name.clone())); o.push(Op::Text(q[0] + 104.0, q[1] + 61.0, 0, GREY, -1, words(z.or(own_three(it, &have)).unwrap_or([0; 3])))); }
                o.push(Op::Text(RIGHT, foot + 20.0, 0, GREY, -1, "The pieces and their points stay as they are.".into()));
            } else if let Some(it) = s.item.and_then(|k| b.items.get(k)) {
                // the item: band, large picture, numbers; what the perk under the cursor would change shows in them
                let armor = (1..=5).contains(&it.place); let fig = figure(s); let w = if fig { mid(2) - 20.0 - x } else if it.place == 0 { 400.0 } else { 480.0 }; let far = if fig { RIGHT } else { x + w + 34.0 }; let weapon = [6, 7, 8].contains(&it.place); let looks = LOOKS.contains(&it.place) && it.nodes.is_empty(); let sub = it.place == 0; let relic = it.place == 16;
                o.push(Op::Box([x, y, w, 76.0], it.rare)); o.push(Op::Text(x + 16.0, y + 25.0, if long(&it.name, 2) > w - 28.0 { if long(&it.name, 1) > w - 28.0 { 0 } else { 1 } } else { 2 }, WHITE, -1, it.name.clone())); o.push(Op::Text(x + 16.0, y + 61.0, 0, WHITE, -1, format!("{} {}", if sub { &it.element } else { rarity(it.rare) }, it.kind).to_uppercase()));
                // its Light, a new one's with a - before and a + behind it: as much as one would get anyway or less (the user, 28 Dec 2026), and the page says what for
                let law = rule(); let light = law.as_ref().as_ref().and_then(|r| r.of(it.content, it.place, &have, s.light)); let less = light.filter(|l| l.1).and_then(|l| law.as_ref().as_ref().map(|r| (l.0, r.least(it.content), r.most(it.content))));
                let said = if it.words.trim().is_empty() { vec![] } else { wrap(&it.words, 0, w - 30.0) }; let tall = 24.0 * said.len().min(4) as f32 + if said.is_empty() { 0.0 } else { 10.0 }; o.push(Op::Box([x, y + 76.0, w, 32.0 + tall], DARK)); for (i, l) in said.into_iter().take(4).enumerate() { o.push(Op::Text(x + 16.0, y + 93.0 + 24.0 * i as f32, 0, WHITE, -1, l)); } let y = y + tall; o.push(Op::Text(x + 16.0, y + 92.0, 0, GOLD, -1, format!("YEAR {}", it.year))); let own_el = it.nodes.iter().filter(|n| s.on.get(n.at) == Some(&b'1')).filter_map(|n| n.opts.get(n.pick(&s.seeds))).map(|q| &b.opts[*q].name).find(|t| DAMAGE.contains(&t.as_str())); if weapon && !it.element.is_empty() { o.push(Op::Text(x + 130.0, y + 92.0, 0, GREY, -1, if let Some(t) = own_el { t.to_uppercase() } else if it.element.contains('/') { let t = it.element.to_uppercase(); if light.is_some() && it.element.matches('/').count() > 2 { "ALL ELEMENTS".into() } else { t } } else if less.is_some() { it.element.to_uppercase() } else { format!("{} DAMAGE", it.element.to_uppercase()) })); }
                if let Some((n, a, z)) = less { let (top, side) = (y + 76.0, 36.0); let from = x + w - 192.0; for (i, d) in [-1, 1].into_iter().enumerate() { let r = [if d < 0 { from } else { x + w - side }, top, side, 32.0]; let can = if d < 0 { n > a } else { n < z }; let hot = inside(&r) && can; o.push(Op::Box(r, if hot { HOT } else { ROW })); let c = if !can { LINE } else { WHITE }; let (cx, cy) = (r[0] + side / 2.0, top + 16.0); o.push(Op::Box([cx - 7.0, cy - 1.5, 14.0, 3.0], c)); if i == 1 { o.push(Op::Box([cx - 1.5, cy - 7.0, 3.0, 14.0], c)); } hits.push((r, Act::Light(d))); }
                    o.push(Op::Text(x + w - 96.0, top + 16.0, 0, if n < z { GOLD } else { WHITE }, 0, format!("LIGHT {n}"))); hits.push(([from + side, top, 192.0 - 2.0 * side, 32.0], Act::Light(0)));
                    if inside(&[from, top, 192.0, 32.0]) && !STILL.load(Relaxed) { let mut t = vec!["It comes with this Light and keeps it.".to_string(), format!("At least {a}, at most {z}:")]; t.push(if z < law.as_ref().as_ref().map_or(z, |r| r.worn) { "nothing from year one has more." } else { "as much as you wear now." }.into()); t.push("For more, earn gear and infuse it.".into()); tip = Some((format!("Light {n}"), "Hold to go faster".into(), t, vec![])); }
                    if s.said.is_empty() { o.push(Op::Text(px + 30.0, 976.0, 0, GREY, -1, if controls::keys_last() { "Light: click or hold - and +, or turn the wheel there" } else { "Light: D-pad left and right by 1, up and down by 10" }.into())); }
                } else if let Some((n, _)) = light { o.push(Op::Text(x + w - 14.0, y + 92.0, 0, WHITE, 1, format!("LIGHT {n}"))); }
                let sum = |seeds: &[u8; 8], on: &[u8]| total(&b, it, seeds, on); let own = have.iter().any(|h| h.content == it.content); let same = own && (it.nodes.is_empty() || { let (q, on) = rolls(it, &have); on == s.on && it.nodes.iter().all(|n| s.on.get(n.at) != Some(&b'1') || n.pick(&q) == n.pick(&s.seeds)) }) && have.iter().find(|h| h.content == it.content).and_then(|h| h.three).is_none_or(|z| z == three(&b, it, &have, &s.seeds, &s.on, s.light)); let on_now = same && worn == s.item; let has = have.iter().find(|h| h.content == it.content); let laid = has.is_some_and(|h| h.vault);
                // the columns: what belongs together (one of it is on) stands below each other, everything it can roll by name
                let mut groups: Vec<Vec<usize>> = vec![]; for (j, n) in it.nodes.iter().enumerate().filter(|(_, n)| it.ways.is_none() || !n.opts.iter().all(|q| b.opts[*q].name.starts_with("Increase "))) { match groups.last_mut() { Some(g) if it.nodes[g[0]].group == n.group && n.group != 0x811C9DC5 => g.push(j), _ => groups.push(vec![j]) } }
                let drest = groups.iter().position(|g| b.opts[it.nodes[g[0]].opts[0]].name == "No ornament").map(|k| groups.remove(k)); let plain = groups.len();      // the ornaments: a column of their own behind the perks, whose headings go by their own number
                // A column too many and the names run into each other: neighbours at the end with one perk each stand below each other instead (Hawkmoon: three traits).
                let one = |g: &Vec<usize>| (1..g.len()).all(|i| it.nodes[g[i]].group != it.nodes[g[i - 1]].group) && g.iter().all(|j| it.nodes[*j].once().len() == 1); while !sub && !armor && groups.len() > 4 && one(&groups[groups.len() - 1]) && one(&groups[groups.len() - 2]) { let l = groups.pop().unwrap(); groups.last_mut().unwrap().extend(l); }
                let plain = plain.min(groups.len()); groups.extend(drest);
                // Two nodes of a column can roll the same perk (the stats): it stands there once, for the node that has it now, else for the first.
                let cols = if sub { 4 } else if armor { groups.len().clamp(2, 3) } else if groups.len() > 4 { groups.len().div_ceil(2).max(3) } else { groups.len().max(3) }; let two = sub || groups.len() > 4 || armor && groups.len() > 3;      // more columns than fit beside each other: two rows of them, as for a subclass
                let shown = |g: &Vec<usize>| { let mut e: Vec<(usize, usize, usize)> = vec![]; for (gi, j) in g.iter().enumerate() { let n = &it.nodes[*j]; for v in n.once() { let name = &b.opts[n.opts[v]].name; let has = n.opts[n.pick(&s.seeds)] == n.opts[v] && s.on.get(n.at) == Some(&b'1'); match e.iter_mut().find(|x| it.nodes[x.1].group == n.group && b.opts[it.nodes[x.1].opts[x.2]].name == *name) { Some(x) => if has { *x = (x.0, *j, v); }, None => e.push((gi, *j, v)) } } } e };
                let y0 = py + 86.0; let (cx, cr) = (if fig { RIGHT + 8.0 } else { far }, px + pw - 30.0); let cw = (cr - cx) / cols as f32; let floor = end; let end = if it.ways.is_some() { end - 190.0 } else { end }; let (all, bottom) = (end, if two { y0 + (end - y0) / 2.0 - 12.0 } else { end }); let end = bottom; let size = |g: &Vec<usize>| { let e = shown(g); (e.len(), e.windows(2).filter(|w| w[0].0 != w[1].0).count()) }; let most = groups.iter().map(|g| size(g).0).max().unwrap_or(1).max(1) as f32; let gap = 8.0; let step = ((end - y0 - 34.0 - 2.0 * gap) / most).min(56.0); let d = (step - 6.0).min(36.0);
                let mut change: Option<(usize, usize)> = None; let mut before: Option<(f32, f32)> = None; let mut trait_ = 0; let mut tree_ = 0;
                for (c, g) in groups.iter().enumerate() {
                    let (n, breaks) = size(g); let nth = c; let row = if two { c / cols } else { 0 }; let c = c % cols; let y0 = y0 + row as f32 * (all - end); let end = end + row as f32 * (all - end); let mid = y0 + 34.0 + (end - y0 - 34.0) / 2.0; if c == 0 { before = None; } let x = cx + cw * c as f32; let h = step * n as f32 + gap * breaks as f32; let mut yy = (mid - h / 2.0).max(y0 + 34.0); let top = yy;
                    let names = |f: &dyn Fn(&str) -> bool| g.iter().any(|j| it.nodes[*j].opts.iter().any(|q| f(&b.opts[*q].name)));
                    let head = if sub { ["GRENADE", "JUMP", "SUPER", "MELEE", "ATTRIBUTES", "PERK 1", "ATTRIBUTES", "PERK 2"][(4 * row + c).min(7)].to_string() } else if nth == plain { "ORNAMENT".into() } else if looks || !weapon { if names(&|t| t.starts_with("Increase ")) { "STATS".into() } else { trait_ += 1; format!("PERK {trait_}") } } else if names(&|t| DAMAGE.contains(&t)) { "ELEMENT".into() } else if nth == 0 && g.len() > 1 { if names(&|t| t.ends_with(" IS") || t.contains("Scope") || t.contains("View") || t.contains("Sight")) { "SIGHTS".to_string() } else { "BARREL".into() } } else if g.len() > 1 && it.nodes[g[0]].group != it.nodes[g[1]].group { "TRAITS".into() } else if g.len() > 1 && (plain != 4 || nth == 2) { if groups.iter().skip(1).filter(|g| g.len() > 1).count() > 2 { tree_ += 1; format!("PERK {tree_}") } else { "MIDDLE TREE".into() } } else { trait_ += 1; format!("TRAIT {trait_}") };
                    o.push(Op::Text(x + 4.0, top - 18.0, 0, GREY, -1, head)); if c > 0 { o.push(Op::Box([x - 10.0, top + step / 2.0, 1.5, (h - step).max(1.0)], LINE)); }
                    let mut chosen = None;
                    let mut last = None; for (gi, j, v) in shown(g) { let j = &j; if last.is_some_and(|l| l != gi) { yy += gap; } last = Some(gi); let n = &it.nodes[*j]; { let p = &b.opts[n.opts[v]]; let m = yy + step / 2.0; let r = [x, yy, cw - 14.0, step]; let hot = inside(&r); let rolled = n.opts[n.pick(&s.seeds)] == n.opts[v]; let on = rolled && s.on.get(n.at) == Some(&b'1');
                        if c > 0 { o.push(Op::Box([x - 10.0, m, 10.0, 1.5], LINE)); } o.push(Op::Disc(x + d / 2.0, m, d / 2.0, if on { ACTIVE } else if hot { HOT } else { ROW }, if hot || on { WHITE } else { LINE }, if on || hot { 2.5 } else { 1.2 }));
                        if let Some(q) = p.pic { o.push(Op::Pic(q, x + d * 0.13, m - d * 0.37, d * 0.74, if on || hot { 255 } else { 190 })); }
                        let l = if step < 42.0 { vec![short(&p.name, cw - d - 22.0)] } else { wrap(&p.name, 0, cw - d - 26.0).into_iter().map(|l| short(&l, cw - d - 16.0)).collect() }; let k = l.len().min(if step > 52.0 && l.len() > 2 { 3 } else { 2 }); let gap = if k > 2 { 19.0 } else { 21.0 }; for (i, t) in l.iter().take(k).enumerate() { o.push(Op::Text(x + d + 8.0, m + gap * i as f32 - gap / 2.0 * (k - 1) as f32, 0, if on || hot { WHITE } else { GREY }, -1, t.clone())); }
                        if on { chosen = Some((x + d + 16.0 + 11.2 * l.iter().take(k).map(|t| t.chars().count()).max().unwrap_or(0) as f32, m)); }
                        if hot && !STILL.load(Relaxed) { change = Some((*j, v)); let mut t = lines(&p.text, 40); for (a, z) in p.stats.iter().filter(|z| z.1 != 0) { if let Some(q) = NUMBERS.iter().find(|q| q.0 == *a) { t.push(format!("{}{z} {}", if *z > 0 { "+" } else { "" }, q.1)); } } tip = Some((p.name.clone(), if on { "Chosen".into() } else { "Select to choose".into() }, t, vec![])); }
                        hits.push((r, Act::Roll(*j, v))); yy += step; } }
                    // a thin line from the chosen perk of the column before to this one
                    if let Some((fx, fy)) = before { let to = x - 10.0; if to > fx { o.push(Op::Box([fx, fy, to - fx, 1.5], LINE)); } let (a, z) = (top + step / 2.0, top + h - step / 2.0); if fy < a { o.push(Op::Box([to, fy, 1.5, a - fy], LINE)); } else if fy > z { o.push(Op::Box([to, z, 1.5, fy - z], LINE)); } } before = chosen;
                }
                // intellect, discipline and strength: what this piece has, the levels it can have, and the tier all that is worn comes to with it (60 points each, five at most)
                let ways = &ways_now(&b, it, &have, s.light); if !ways.is_empty() {
                    let now = three(&b, it, &have, &s.seeds, &s.on, s.light); let of_all = can(); let rest: [i32; 3] = if let Some(c) = of_all.as_ref().as_ref().filter(|c| !c.pieces.is_empty()) { std::array::from_fn(|i| c.pieces.iter().filter(|p| p.0 != it.place).map(|p| p.1[i]).sum()) } else { std::array::from_fn(|i| have.iter().filter(|h| h.worn && b.at.get(&h.content).is_some_and(|k| b.items[*k].place != it.place)).filter_map(|h| h.three).map(|z| z[i]).sum()) }; let w = (cr - cx).min(620.0); let (top, tall, from) = (floor - 178.0, 48.0, cx + 126.0); let pips = cx + w - 176.0;
                    o.push(Op::Box([cx, top - 8.0, w, 1.5], LINE)); o.push(Op::Text(cx + 4.0, top + 12.0, 0, GREY, -1, "STATS".into())); o.push(Op::Text(from, top + 12.0, 0, GREY, -1, "On this piece".into())); o.push(Op::Text(pips, top + 12.0, 0, GREY, -1, "All you wear".into()));
                    let real = own_three(it, &have); let l: Vec<Vec<i32>> = (0..3).map(|i| { let mut v = levels(ways, i); if let Some(z) = real.filter(|z| !v.contains(&z[i])) { v.push(z[i]); v.sort(); } v }).collect(); let go = ((pips - 14.0 - from) / l.iter().map(|l| l.len()).max().unwrap_or(1).max(1) as f32).min(76.0); let row = |i: usize| top + 32.0 + tall * i as f32; let cell = |i: usize, k: usize| [from + go * k as f32, row(i) + 3.0, go - 4.0, tall - 8.0];
                    let look = if STILL.load(Relaxed) { None } else { (0..3).flat_map(|i| (0..l[i].len()).map(move |k| (i, k))).find(|(i, k)| inside(&cell(*i, *k))).filter(|(i, k)| l[*i][*k] != now[*i]) }; let next = look.map_or(now, |(i, k)| nearest_way(ways, now, i, l[i][k]).map(|x| x.z).or(real).unwrap_or(now));
                    for i in 0..3 { let m = row(i) + tall / 2.0 - 1.0; o.push(Op::Text(cx + 4.0, m, 0, if now[i] > 0 { WHITE } else { GREY }, -1, THREE[i].0.into()));
                        for (k, v) in l[i].iter().enumerate() { let r = cell(i, k); let hot = inside(&r) && !STILL.load(Relaxed); let on = *v == now[i]; let soon = look.is_some() && *v == next[i] && !on; o.push(Op::Box(r, if on || hot { HOT } else { ROW })); if on || soon { o.push(Op::Box([r[0], r[1] + r[3] - 3.0, r[2], 3.0], if on { WHITE } else if next[i] > now[i] { UPTO } else { DOWN })); }
                            o.push(Op::Text(r[0] + r[2] / 2.0, m, 0, if on || hot { WHITE } else { GREY }, 0, v.to_string())); if l[i].len() > 1 { hits.push((r, Act::Stat(i, *v))); } }
                        let (a, z) = (rest[i] + now[i], rest[i] + next[i]); let tier = |t: i32| (t / 60).clamp(0, 5); for p in 0..5 { let r = [pips + 26.0 * p as f32, m - 8.0, 22.0, 16.0]; let part = |t: i32| r[2] * (t - 60 * p).clamp(0, 60) as f32 / 60.0; let (lo, hi) = (part(a.min(z)), part(a.max(z))); o.push(Op::Box(r, ROW)); if lo > 0.5 { o.push(Op::Box([r[0], r[1], lo, r[3]], if a.min(z) >= 60 * (p + 1) { WHITE } else { GREY })); } if hi - lo > 0.5 { o.push(Op::Box([r[0] + lo, r[1], hi - lo, r[3]], if z > a { UPTO } else { DOWN })); } }
                        o.push(Op::Text(cx + w - 2.0, m, 0, if tier(z) > tier(a) { GOLD } else if tier(z) < tier(a) { LESS } else { WHITE }, 1, format!("T{}", tier(z))));
                        if inside(&[cx, row(i), w, tall]) && !STILL.load(Relaxed) { let over = l[i].iter().enumerate().find(|(k, _)| inside(&cell(i, *k))).map(|(_, v)| *v); let mut t = vec![THREE[i].1.to_string(), format!("All you wear: {z}, tier {}{}", tier(z), if z >= 300 { ", the highest" } else { "" })]; above = Some(top - 16.0); if tier(z) < 5 { t.push(format!("Tier {} starts at {}", tier(z) + 1, 60 * (tier(z) + 1))); } for k in 0..3 { let d = next[k] - now[k]; if d != 0 { t.push(format!("{}{d} {}", if d > 0 { "+" } else { "" }, THREE[k].0)); } }
                            tip = Some((match over { Some(v) => format!("{} {v}", THREE[i].0), None => format!("{} {}", THREE[i].0, now[i]) }, match over { Some(v) if v != now[i] => "Select to choose", _ if l[i].len() > 1 => "Chosen", _ => "Fixed on this piece" }.into(), t, vec![])); } }
                }
                let end = floor; let was = sum(&s.seeds, &s.on); let will = change.map(|(j, v)| { let (mut q, mut on) = (s.seeds, s.on.clone()); roll(it, &mut q, &mut on, j, v); sum(&q, &on) }); let of = |z: &Vec<(i32, i32)>, k: i32| z.iter().find(|z| z.0 == k).map_or(0, |z| z.1);
                let nums: Vec<_> = NUMBERS.iter().map(|(k, t)| (*k, *t, of(&was, *k), will.as_ref().map_or(of(&was, *k), |z| of(z, *k)))).filter(|n| n.2 != 0 || n.3 != 0).collect(); let row = 27.0; let ny = end - row * nums.len() as f32;
                if let Some(p) = it.pic { let n = (ny - y - 108.0 - 24.0).min(if looks { 300.0 } else if sub || relic || armor { 200.0 } else { 260.0 }); let (qx, qy) = (x + (w - n) / 2.0, y + 108.0 + (ny - y - 108.0 - n) / 2.0); if looks || armor || weapon { o.push(Op::Box([qx - 2.0, qy - 2.0, n + 4.0, n + 4.0], LINE)); o.push(Op::Box([qx, qy, n, n], it.rare)); } o.push(Op::Pic(p, qx, qy, n, 255)); }
                for (i, (k, t, a, z)) in nums.iter().enumerate() { let m = ny + row * i as f32 + row / 2.0; let col = if z > a { UPTO } else if z < a { DOWN } else { WHITE }; o.push(Op::Text(x + 156.0, m, 0, GREY, 1, t.to_uppercase())); o.push(Op::Text(x + 206.0, m, 0, if z > a { GOLD } else if z < a { LESS } else { WHITE }, 1, z.to_string()));
                    if ![20, 2, 3, 4].contains(k) { let bar = |v: i32| 2.62 * v.clamp(0, 100) as f32; let bx = x + 218.0; o.push(Op::Box([bx, m - 8.0, 262.0, 16.0], ROW)); let (lo, hi) = (bar(*a.min(z)), bar(*a.max(z))); o.push(Op::Box([bx, m - 8.0, lo, 16.0], WHITE)); if hi > lo { o.push(Op::Box([bx + lo, m - 8.0, hi - lo, 16.0], col)); } } }
                // what is done already is no button
                macro_rules! done { ($r:expr, $t:expr) => {{ let r: [f32; 4] = $r; o.push(Op::Box(r, SHADE)); o.push(Op::Text(r[0] + r[2] / 2.0, r[1] + r[3] / 2.0, 0, GREY, 0, $t.into())); }} }
                let wear = if same || looks || sub { "Equip" } else { "Build and equip" }; let (r1, r2) = if looks { let h = (w - 10.0) / 2.0; ([x, foot, h, 40.0], [x + h + 10.0, foot, h, 40.0]) } else { let (bx, bw) = (far, (px + pw - 30.0 - far - 10.0) / 2.0); ([bx, foot, bw, 40.0], [bx + bw + 10.0, foot, bw, 40.0]) };
                if on_now { done!([r1[0], r1[1], r2[0] + r2[2] - r1[0], r1[3]], "Equipped"); } else { button!(r1, wear.into(), true, Act::Make(true)); } if on_now {} else if same { done!(r2, if laid { "In your vault" } else { "In your inventory" }); } else { button!(r2, "Add to inventory".into(), false, Act::Make(false)); }
                // what the game's own page of an item offers besides: lock, vault, dismantle
                if let Some(h) = has.filter(|_| !sub) { let z = (w - 20.0) / 3.0; let r = |i: usize| [x + (z + 10.0) * i as f32, foot + 46.0, z, 34.0]; let ask = s.sure.as_deref() == Some(&format!("x{}", it.content)) && s.sure_at.is_some_and(|t| t.elapsed().as_secs() < 5);
                    if laid { done!(r(0), if h.lock { "Locked" } else { "Lock" }); } else { button!(r(0), if h.lock { "Unlock" } else { "Lock" }.into(), h.lock, Act::Lock); }
                    if h.worn { done!(r(1), "To the vault"); done!(r(2), "Dismantle"); } else { button!(r(1), if laid { "Take out" } else { "To the vault" }.into(), false, Act::Stow); if h.lock || laid { done!(r(2), "Dismantle"); } else { button!(r(2), if ask { "Sure?" } else { "Dismantle" }.into(), ask, Act::Break); } } }
                if looks { list!(far, side(s), false); } else { button!([x, foot, w, 40.0], format!("Choose another: {}", SLOTS[s.slot].0.to_lowercase()), false, Act::Other); }
            } else if figure(s) {
                // the list to the right of the character, and to the left of it what is under the cursor, else what is worn
                list!(RIGHT, side(s), false); let w = mid(2) - 20.0 - x;
                if let Some(it) = seen.or(worn).and_then(|k| b.items.get(k)) { o.push(Op::Box([x, y, w, 76.0], it.rare)); o.push(Op::Text(x + 16.0, y + 25.0, (0..3).rev().find(|z| long(&it.name, *z) <= w - 28.0).unwrap_or(0), WHITE, -1, it.name.clone())); o.push(Op::Text(x + 16.0, y + 61.0, 0, WHITE, -1, format!("{} {}", rarity(it.rare), it.kind).to_uppercase()));
                    let said = if it.words.trim().is_empty() { vec![] } else { wrap(&it.words, 0, w - 30.0) }; let n = said.len().min(5); if n > 0 { o.push(Op::Box([x, y + 76.0, w, 24.0 * n as f32 + 18.0], DARK)); } for (i, l) in said.into_iter().take(n).enumerate() { o.push(Op::Text(x + 16.0, y + 97.0 + 24.0 * i as f32, 0, WHITE, -1, l)); }
                    if let Some(p) = it.pic { let q = x + w / 2.0 - 100.0; o.push(Op::Box([q - 2.0, 478.0, 204.0, 204.0], LINE)); o.push(Op::Box([q, 480.0, 200.0, 200.0], it.rare)); o.push(Op::Pic(p, q, 480.0, 200.0, 255)); } let h = have.iter().find(|h| h.content == it.content); o.push(Op::Text(x + 16.0, foot + 20.0, 0, GREY, -1, if h.is_some_and(|h| h.worn) { "Equipped" } else if h.is_some_and(|h| h.vault) { "In your vault" } else if h.is_some() { "In your inventory" } else { "Select it for its perks" }.into())); }
                tip = None;      // it stands at the left already
            } else {
                list!(x, COLS, true);
            }
            HOVER.store(seen.map_or(0, |k| k as u32 + 1), Relaxed);
        } else if s.ltab == 2 {      // what one can have on any day, whoever stands in the Reef (the user, 30 Dec 2026)
            HOVER.store(0, Relaxed); let z = supplies(); let ask = s.sure.as_deref() == Some("card") && s.sure_at.is_some_and(|t| t.elapsed().as_secs() < 5); let mut rows: Vec<(String, String, String, String, bool, u32)> = vec![];
            if let Some((state, w, l, on)) = &z.card { let holds = format!("{w} {}, {l} {}", if *w == 1 { "win" } else { "wins" }, if *l == 1 { "loss" } else { "losses" });
                let (t, b) = match state.as_str() { "none" => ("You have none. Trials of Osiris needs one.".into(), "Take one"), "new" => ("You have a new one. Buy boons on the Passage itself, before its first match.".into(), "You have it"), "over" => (format!("Yours is used up: {holds}."), "Take a new one"), "flawless" => (format!("{holds}: the Lighthouse is open until the reset, with a new one too."), "Replace it"), _ => (format!("Yours has {holds}. What is on it is gone if you replace it."), "Replace it") };
                rows.push(("Trials Passage".into(), if *on { "Not during a match or a mission.".into() } else { t }, String::new(), if ask { "Sure?".into() } else { b.into() }, ask || state == "new", 0));
                rows.push(("Passage Coins".into(), format!("Three buy a boon for the Passage. This fills them up to {}.", z.coins.1), z.coins.0.to_string(), if z.coins.0 >= z.coins.1 { "Enough" } else { "Fill up" }.into(), z.coins.0 >= z.coins.1, 1)); }
            for (c, name, n, top) in &z.stacks { let (line, more): (String, &str) = match c { 6471 if z.first => ("Level 40 for this character. Use it in the Tower, after your first mission.".into(), "Take one"), 6472 if z.first => ("Fully levels the subclass you have equipped. Use it in the Tower, after your first mission.".into(), "Take one"), 6471 => ("Level 40 for this character. Use it from your inventory in the Tower, the Reef or the Iron Temple.".into(), "Take one"), 6472 => ("Fully levels the subclass you have equipped. Use it from your inventory in the Tower or the Reef.".into(), "Take one"), _ => (format!("Fills your {} ammunition, one every five minutes. The game does not allow it in the Crucible.", match c { 714 => "heavy", 718 => "special", _ => "primary" }), "Fill up") };
                rows.push((name.clone(), line, format!("{n} of {top}"), if n >= top { "Full" } else { more }.into(), n >= top, *c)); }
            o.push(Op::Text(x, y + 22.0, 0, GREY, -1, "Here on any day, to try things out. Brother Vance and the other vendors keep their own days and prices.".into()));
            for (i, (name, line, n, t, on, what)) in rows.into_iter().enumerate() { let y = y + 56.0 + 92.0 * i as f32; o.push(Op::Box([x, y, 1360.0, 84.0], ROW)); o.push(Op::Text(x + 20.0, y + 27.0, 1, WHITE, -1, name)); o.push(Op::Text(x + 20.0, y + 59.0, 0, GREY, -1, line)); if !n.is_empty() { o.push(Op::Text(x + 1336.0, y + 42.0, 1, WHITE, 1, n)); } button!([x + 1368.0, y, 232.0, 84.0], t, on, Act::Supply(what)); }
        } else { let l = loadouts(); let b = book(); let y = y + 10.0; button!([x, y, 1600.0, 46.0], "Save what you are wearing now".into(), false, Act::Keep); let first = s.first.min(l.len().saturating_sub(1) / ROWS * ROWS);
        if l.is_empty() { o.push(Op::Text(x, y + 90.0, 0, GREY, -1, "No loadouts yet. Save one, and one press equips all of it again.".into())); }
        for (i, z) in l.iter().skip(first).take(ROWS).enumerate() { let (n, on) = (&z.name, z.on); let y = y + 60.0 + 72.0 * i as f32; let write = s.rename.as_ref().filter(|r| s.typing == Some(NAME) && r.0 == *n); o.push(Op::Box([x, y, 1040.0, 66.0], ROW)); if on { o.push(Op::Box([x, y, 5.0, 66.0], WHITE)); }
            let r = [x, y, 400.0, 66.0]; let hot = inside(&r); if hot || write.is_some() { o.push(Op::Box(r, ROW)); } if write.is_some() { o.push(Op::Box([x, y + 63.0, 400.0, 3.0], WHITE)); } let blink = kmd::frames() * 2 / pace::rate() as u64 % 2 == 0;
            o.push(Op::Text(x + 16.0, y + 21.0, 1, WHITE, -1, match write { Some(r) => format!("{}{}", r.1, if blink { "|" } else { "" }), None => n.clone() })); o.push(Op::Text(x + 16.0, y + 47.0, 0, GREY, -1, if write.is_some() { if controls::keys_last() { "Enter saves, Escape cancels" } else { "B cancels" }.into() } else if hot { "Select to rename".into() } else { short(&z.what, 380.0) })); if write.is_none() { hits.push((r, Act::Name(n.clone()))); }
            let of: Vec<(&Item, usize)> = z.of.iter().filter_map(|c| b.at.get(c).and_then(|k| b.items.get(*k)).and_then(|i| i.pic.map(|p| (i, p)))).collect(); let go = (620.0 / of.len().max(1) as f32).min(56.0); let e = go - 4.0;      // sixteen of them ran into the button beside
            for (j, (it, p)) in of.into_iter().enumerate() { let r = [x + 412.0 + go * j as f32, y + 33.0 - e / 2.0, e, e]; if inside(&r) { o.push(Op::Box([r[0] - 2.0, r[1] - 2.0, e + 4.0, e + 4.0], WHITE)); tip = Some((it.name.clone(), format!("{} {}", rarity(it.rare), it.kind), vec![], vec![])); } o.push(Op::Box(r, it.rare)); o.push(Op::Pic(p, r[0], r[1], e, 255)); }
            let ask = |k: &str| s.sure.as_deref() == Some(&format!("{k}{n}")) && s.sure_at.is_some_and(|t| t.elapsed().as_secs() < 5); button!([x + 1046.0, y, 180.0, 66.0], if on { "Equipped".into() } else { "Equip".into() }, on, Act::Wear(n.clone())); button!([x + 1232.0, y, 180.0, 66.0], if ask("o") { "Sure?".into() } else { "Overwrite".into() }, ask("o"), Act::Over(n.clone())); button!([x + 1418.0, y, 182.0, 66.0], if ask("d") { "Sure?".into() } else { "Delete".into() }, ask("d"), Act::Drop(n.clone())); }
        let n = l.len().div_ceil(ROWS); if n > 1 { let foot = y + 60.0 + 72.0 * ROWS as f32 + 8.0; button!([x, foot, 160.0, 40.0], "Back".into(), false, Act::Turn(-1)); o.push(Op::Text(x + 420.0, foot + 20.0, 0, GREY, 0, format!("Page {} of {n}, {} loadouts", first / ROWS + 1, l.len()))); button!([x + 680.0, foot, 160.0, 40.0], "Next".into(), false, Act::Turn(1)); } }
    }
    // A name without a keyboard: its letters stand below the line, for the controller's cursor. A capital at the beginning of each word comes by itself.
    if page == 2 && s.typing == Some(NAME) && !controls::keys_last() { if let Some(i) = s.rename.as_ref().and_then(|r| loadouts().iter().skip(s.first).take(ROWS).position(|l| l.name == r.0)) { let row = py + 156.0 + 72.0 * i as f32; let tall = 5.0 * 52.0 + 14.0; let (x, y) = (px + 30.0, if i < 4 { row + 72.0 } else { row - tall - 6.0 }); let mut keys = vec![]; o.push(Op::Box([x, y, 780.0, tall], TIP));
        let mut key = |r: [f32; 4], t: String, c: char| { let hot = inside(&r); o.push(Op::Box(r, if hot { HOT } else { ROW })); if hot { o.push(Op::Box([r[0], r[1] + r[3] - 3.0, r[2], 3.0], WHITE)); } o.push(Op::Text(r[0] + r[2] / 2.0, r[1] + r[3] / 2.0, 0, WHITE, 0, t)); keys.push((r, Act::Put(c))); };
        for (j, l) in ["1234567890", "QWERTYUIOP", "ASDFGHJKL-", "ZXCVBNM.'&"].iter().enumerate() { for (n, c) in l.chars().enumerate() { key([x + 10.0 + 76.0 * n as f32, y + 10.0 + 52.0 * j as f32, 72.0, 46.0], c.to_string(), c); } } for (n, (t, c)) in [("Space", ' '), ("Back", '\u{8}'), ("Save", '\r'), ("Cancel", '\u{1b}')].iter().enumerate() { key([x + 10.0 + 190.0 * n as f32, y + 218.0, 186.0, 46.0], t.to_string(), *c); }
        keys.push(([x, y, 780.0, tall], Act::Put('\0'))); keys.append(&mut hits); hits = keys; tip = None; } }      // first in the row: what lies below is not clicked
    if !s.said.is_empty() { o.push(Op::Text(px + 30.0, if page == 2 && s.ltab == 1 { 976.0 } else { py + ph - 33.0 }, 0, GOLD, -1, s.said.clone())); }
    if let Some((name, kind, t, bars)) = tip.filter(|_| !STILL.load(Relaxed)) { let below = 72.0 + if t.is_empty() { 0.0 } else { 12.0 + 25.0 * t.len() as f32 }; let (w, h) = (470.0, below + if bars.is_empty() { 0.0 } else { 14.0 + 24.0 * bars.len() as f32 }); let (mut x, mut y) = (at.0 + 44.0, at.1 + 30.0); let fig = page == 2 && figure(s); let (left, right) = if !fig { (px, px + pw) } else if at.0 < mid(3) { (px, mid(2) - 20.0) } else { (RIGHT, px + pw) }; if x + w > right - 6.0 { x = if fig { right - w - 6.0 } else { at.0 - w - 40.0 }; } x = x.max(left); if let Some(a) = above { y = a - h; } else if y + h > py + ph - 6.0 { y = (at.1 - h - 34.0).max(py + 6.0); }
        o.push(Op::Box([x - 2.0, y - 2.0, w + 4.0, h + 4.0], LINE)); o.push(Op::Box([x, y, w, h], TIP)); o.push(Op::Box([x, y, w, 66.0], ROW)); o.push(Op::Text(x + 14.0, y + 22.0, 1, WHITE, -1, name)); o.push(Op::Text(x + 14.0, y + 49.0, 0, GREY, -1, kind)); for (i, l) in t.into_iter().enumerate() { let c = match l.as_bytes() { [b'+', b'0'..=b'9', ..] => UPTO, [b'-', b'0'..=b'9', ..] => DOWN, _ => WHITE }; o.push(Op::Text(x + 14.0, y + 88.0 + 25.0 * i as f32, 0, c, -1, l)); }
        for (i, (t, z, a)) in bars.into_iter().enumerate() { let m = y + below + 16.0 + 24.0 * i as f32; let col = if z > a { UPTO } else if z < a { DOWN } else { WHITE }; o.push(Op::Text(x + 160.0, m, 0, GREY, 1, t.to_uppercase())); o.push(Op::Text(x + 206.0, m, 0, col, 1, z.to_string())); if t != "Magazine" { let bar = |v: i32| 2.36 * v.clamp(0, 100) as f32; let (lo, hi) = (bar(a.min(z)), bar(a.max(z))); let bx = x + 218.0; o.push(Op::Box([bx, m - 7.0, 236.0, 14.0], ROW)); o.push(Op::Box([bx, m - 7.0, lo, 14.0], WHITE)); if hi > lo { o.push(Op::Box([bx + lo, m - 7.0, hi - lo, 14.0], col)); } } } }
    o.append(&mut late);
    for v in o.iter_mut() { match v { Op::Box(r, _) => { r[0] += float.0; r[1] += float.1; } Op::Text(x, y, ..) | Op::Disc(x, y, ..) | Op::Pic(_, x, y, ..) | Op::Ring(x, y) | Op::Live(x, y, ..) => { *x += float.0; *y += float.1; } } } for (r, _) in hits.iter_mut() { r[0] += float.0; r[1] += float.1; }
    o.push(Op::Ring(s.at.0, s.at.1)); (o, hits)
}
// ---- the own character in the middle: the game's own character page lies below ours and shows it there; ours is left open where it stands, and tryon.rs puts on it what is looked at.
// (Until 27 Dec 2026 the page of the worn piece's details was opened below, six steps with waits: 1 to 2 seconds, and it showed only what had been equipped.)
/// Where the game's cursor waits meanwhile (its page slides a little against the cursor; up there it touches nothing), and from where to where the page is open. `mid X Y LEFT RIGHT TOP` on the live link moves them.
pub static MID: [AtomicU32; 5] = [AtomicU32::new(960), AtomicU32::new(40), AtomicU32::new(796), AtomicU32::new(1146), AtomicU32::new(172)]; fn mid(i: usize) -> f32 { MID[i].load(Relaxed) as f32 }
/// Where what stands to the right of the character begins; the row of tabs above it stays closed.
const RIGHT: f32 = 1166.0;
/// The thing in the list under the cursor (its number in the book, + 1); 0: none.
static HOVER: AtomicU32 = AtomicU32::new(0);
/// What of the game shows through our page: 1 the character, 2 the name card with the emblem looked at.
static SHOWN: AtomicU32 = AtomicU32::new(0);
/// Where the game's own cursor is to go while our page is open (mouse.rs).
pub fn steer() -> Option<(f32, f32)> { (OPEN.load(Relaxed) == 2).then(|| (mid(0), mid(1))) }
/// The thing looked at goes on the character, an emblem on the name card (peek.txt, for the server, which has the wide pictures). One that the cursor only passes over does not: each makes the figure anew.
fn wish(s: &State) {
    static LAST: Mutex<(Option<u32>, Option<std::time::Instant>, Option<u32>)> = Mutex::new((None, None, None)); let page = OPEN.load(Relaxed) == 2 && s.ltab == 1; let place = SLOTS[s.slot].1; let on = if page && figure(s) { 1 } else if page && place == 12 { 2 } else { 0 }; if SHOWN.swap(on, Relaxed) != on { touch(); }
    let b = book(); let k = match HOVER.load(Relaxed) { 0 => s.item, h => Some(h as usize - 1) }.filter(|k| on != 0 && b.items.get(*k).is_some_and(|i| i.place == place)); let on_him = held(&b, &mine(), s.slot); let was = k.map(|k| b.items[k].content); let k = k.filter(|k| on_him != Some(*k)).map(|k| b.items[k].content);
    // just equipped: the server says so up to 1.2 s before the game has it, and until then the old piece would come back
    let Ok(mut l) = LAST.lock() else { return }; let late = k.is_none() && was.is_some() && l.2 == was; if l.0 != k { l.0 = k; l.1 = Some(std::time::Instant::now()); } if l.2 == k || (k.is_some() || late) && l.1.is_some_and(|t| t.elapsed().as_millis() < if late { 3000 } else { 110 }) { return } let old = std::mem::replace(&mut l.2, k); drop(l);
    tryon::want(k.filter(|_| on == 1)); let card = |c: Option<u32>| c.is_some_and(|c| b.at.get(&c).is_some_and(|i| b.items[*i].place == 12)); if card(k) || card(old) { let f = worn_file("peek.txt"); if std::fs::write(f.clone() + ".w", k.filter(|_| on == 2).unwrap_or(0).to_string()).and_then(|_| std::fs::rename(f.clone() + ".w", f)).is_err() { if let Ok(mut l) = LAST.lock() { l.2 = old; } } }      // the server was reading it: again with the next step
}
/// A test (`stall MS` on the live link): so much time passes before the page asks for the first time whether the menu is still there, as on a slow PC.
pub static STALL: AtomicU32 = AtomicU32::new(0);
static HANG: AtomicBool = AtomicBool::new(false);
/// The page is closed but still to be seen: it goes, and the game's own page comes out from behind it.
static LEAVES: AtomicBool = AtomicBool::new(false);
pub fn visible() -> bool { covers() || friends::wait::visible() || hint::visible() }
/// A page of ours itself, not only the word on what a search waits for (wait.rs).
pub fn covers() -> bool { open() || LEAVES.load(Relaxed) }
/// Is a page of the game's menu open, as far as its texts tell, or one of ours?
fn menu() -> bool { covers() || !matches!(AT.load(Relaxed), NONE | DIRECTOR) && mouse::pointing() }      // the director is behind whoever searches, and orbit has a cursor too
/// Something else stands on the page now: it does not jump there but comes in over what was there before.
static TURNED: AtomicBool = AtomicBool::new(false);
/// The game's own cursor goes where ours was: the menu slides with it, and does so while our page still covers it.
fn leave(at: (f32, f32)) { if let Ok(mut g) = mouse::GO.lock() { *g = Some(at); } let mut c = COMING.lock().unwrap(); c.since = None; c.goes = true; c.from.clear(); LEAVES.store(true, Relaxed); }
fn show(n: u32) { HANG.store(STALL.load(Relaxed) != 0, Relaxed); if n == 0 { let at = NOW.try_lock().map(|s| s.at).unwrap_or((960.0, 540.0)); leave(at); } else { COVERED.store(false, Relaxed); FRESH.store(false, Relaxed); LEAVES.store(false, Relaxed); COMING.lock().unwrap().since = None; COMING.lock().unwrap().goes = false; COMING.lock().unwrap().from.clear(); TURNED.store(false, Relaxed); } if n == 3 { friends::BARE.store(true, Relaxed); } OPEN.store(n, Relaxed); if let Ok(mut s) = NOW.try_lock() { s.sure = None; s.said.clear(); s.find.clear(); s.typing = None; s.rename = None; s.asked = None; s.deep = 0; } CLICKS.store(0, Relaxed); if n == 1 { friends::opened(); } if n == 2 { if let Ok(mut d) = DRAFTS.lock() { *d = [const { None }; 17]; } if let Ok(mut p) = POST.lock() { p.said = None; } let (b, k) = (book(), WIDE.load(Relaxed) as f32 / 1920.0); for h in mine().iter().filter(|h| h.worn) { if let Some(p) = b.at.get(&h.content).and_then(|i| b.items[*i].pic) { pic(p, (94.0 * k).round() as i32); } } } l!("PAGES {}", ["closed", "Screen & Keys", "loadouts", "the first start"][n as usize]); touch(); }
unsafe fn act(a: Act, s: &mut State) {
    if s.typing == Some(FIND) && a != Act::Find { s.typing = None; }
    if let (Some(NAME), Act::Put(c)) = (s.typing, &a) { let z = &mut *s; match c { '\r' => { z.typing = None; named(z); } '\u{1b}' => { z.typing = None; z.rename = None; } _ => if let Some((_, n)) = z.rename.as_mut() { if *c == '\u{8}' { n.pop(); } else if *c != '\0' && n.chars().count() < 24 && (*c != ' ' || !n.is_empty()) { let first = n.chars().last().is_none_or(|x| x == ' '); n.extend(if first { c.to_uppercase().collect::<Vec<_>>() } else { c.to_lowercase().collect() }); } } } return }
    if s.typing == Some(NAME) { s.typing = None; named(s); }
    if a == Act::Find { s.typing = Some(FIND); return }
    if let Act::Light(d) = a { if d != 0 && choosable(s) { if let (Some(i), Some(r)) = (s.item.and_then(|k| book().items.get(k).map(|i| (i.content, i.place))), rule().as_ref()) { let z = r.most(i.0); let n = r.of(i.0, i.1, &mine(), s.light).map_or(z, |l| l.0); s.light = Some((n + d).clamp(r.least(i.0), z)).filter(|n| *n < z); } s.said.clear(); } return }
    if let (Act::Bar(i, to), Some(set), Some(c)) = (&a, s.bars, can().as_ref()) { let (z, went) = c.step(set, *i, *to); s.bars = Some(z); s.said = if went || *to > 5 { String::new() } else { let n = THREE[*i].0; if c.all.iter().any(|t| t.0[*i] > z[*i]) { format!("{n} stops at T{} beside the other two. Lower one of them for more.", z[*i]) } else { format!("{n} stops at T{} with this armor.", z[*i]) } }; return }
    if let (Act::Most, Some(_), Some(c)) = (&a, s.bars, can().as_ref()) { s.bars = Some(c.best([0; 3])); s.said.clear(); return }
    if let (Act::Spread, Some(set), Some(c)) = (&a, s.bars, can().as_ref()) { let z = c.gives(set); s.bars = Some(z); if z != c.now && !busy() { s.back = true; order(&format!("tiers {} {} {}", z[0], z[1], z[2])); s.said = "One moment ...".into(); if let Ok(mut d) = DRAFTS.lock() { *d = [const { None }; 17]; } } return }
    if let (Act::Back, Some(_)) = (&a, s.bars) { if s.back && !busy() { s.back = false; s.bars = Some([-1; 3]); order("tiers back"); s.said = "One moment ...".into(); if let Ok(mut d) = DRAFTS.lock() { *d = [const { None }; 17]; } } return }
    let had = s.bars.take().is_some(); s.back = false; TURNED.store(true, Relaxed); if a == Act::Bars { STILL.store(true, Relaxed); s.item = None; s.deep = 1; s.said.clear(); s.bars = can().as_ref().as_ref().map(|_| [-1; 3]); return } if had && a == Act::Close { act(Act::Slot(s.slot), s); } if matches!(a, Act::Cat(_) | Act::Slot(_) | Act::Item(_) | Act::Other) { STILL.store(true, Relaxed); }
    let picked = |s: &State| s.item.filter(|k| *k < book().items.len());
    match &a {
        // a place opens with what lies in it; the one that is open already shows everything there is for it
        Act::Slot(i) => { let again = s.ltab == 1 && *i == s.slot && s.item.is_some(); s.ltab = 1; s.slot = *i; s.kind = 0; s.year = 0; s.first = 0; s.item = None; s.deep = again as u8; s.find.clear(); if !again || LOOKS.contains(&SLOTS[*i].1) { let b = book(); let was = DRAFTS.lock().ok().and_then(|d| d[*i].as_ref().and_then(|d| b.at.get(&d.0).copied())).filter(|k| b.items[*k].place == SLOTS[*i].1); if let Some(k) = was.or_else(|| held(&b, &mine(), *i)) { act(Act::Item(k), s); s.deep = 0; if beside(s) { s.first = choice(&b, s.slot, 0, 0, "").1.iter().position(|x| *x == k).unwrap_or(0) / per(s) * per(s); } } } return }
        Act::Cat(0) => { s.ltab = 0; s.first = 0; s.item = None; s.deep = 0; return } Act::Cat(i) if *i > GROUPS.len() => { s.ltab = 2; s.first = 0; s.item = None; s.deep = 0; s.said.clear(); return } Act::Turn(_) if s.ltab == 2 => return, Act::Cat(i) => { if had || s.ltab != 1 || group(s.slot) != i - 1 { s.item = None; act(Act::Slot(GROUPS[i - 1].1[0]), s); } return } Act::Other => { s.item = None; s.deep = 1; return }
        Act::Kind(d) => { s.kind = *d as usize; s.first = 0; return }
        Act::Year(y) => { s.year = *y; s.first = 0; return }
        Act::Turn(d) => { let n = if s.ltab == 0 { loadouts().len() } else { choice(&book(), s.slot, s.kind, s.year, &s.find).1.len() }; let to = s.first as i32 + d * per(s) as i32; if to >= 0 && (to as usize) < n { s.first = to as usize; } return }
        Act::Item(k) if beside(s) && s.item == Some(*k) => { if held(&book(), &mine(), s.slot) != Some(*k) || busy() { act(Act::Make(true), s); } return }
        Act::Item(k) => { let b = book(); let Some(it) = b.items.get(*k) else { return }; if s.item.is_none() { s.deep = 2; } s.item = Some(*k); s.light = None; s.said.clear(); let was = DRAFTS.lock().ok().and_then(|d| d[s.slot].clone()).filter(|d| d.0 == it.content && d.2.len() == it.on.len()); (s.seeds, s.on) = was.map(|d| (d.1, d.2)).unwrap_or_else(|| rolls(it, &mine())); drafted(s, &b); return }
        Act::Stat(i, level) => { let b = book(); if let Some(it) = picked(s).map(|k| &b.items[k]) { let w = &ways_now(&b, it, &mine(), s.light); if !w.is_empty() { let now = three(&b, it, &mine(), &s.seeds, &s.on, s.light); if let Some(x) = nearest_way(w, now, *i, *level) { take_way(w, it, x, &mut s.seeds, &mut s.on); drafted(s, &b); } else if own_three(it, &mine()).is_some() { let (q, on) = rolls(it, &mine()); s.seeds = q; for x in w { if let (Some(v), Some(o)) = (s.on.get_mut(x.node.max(0) as usize), on.get(x.node.max(0) as usize)) { *v = *o; } } drafted(s, &b); } } } return }
        Act::Roll(j, want) => { let b = book(); if let Some(it) = picked(s).map(|k| &b.items[k]) { if *j < it.nodes.len() { roll(it, &mut s.seeds, &mut s.on, *j, *want); drafted(s, &b); } } return }
        Act::Make(wear) => { let b = book(); if let Some(it) = picked(s).map(|k| &b.items[k]) { if *wear { s.deep = 0; } if LOOKS.contains(&it.place) && it.nodes.is_empty() { order(&format!("looks {}{}", it.content, if *wear { " wear" } else { "" })); } else { order(&format!("build {} {} {}{}", it.content, s.seeds.iter().map(|x| format!("{x:02x}")).collect::<String>(), String::from_utf8_lossy(&s.on), told_light(it, s) + if *wear { " wear" } else { "" })); } s.said = "One moment ...".into(); } return }
        _ => {}
    }
    if s.typing.is_some() && !matches!(a, Act::Type(_) | Act::Put(_)) { s.typing = None; keep(s); }
    // "Sure?" wants a second click, not the second half of a double click
    let quick = s.sure_at.is_some_and(|t| t.elapsed().as_millis() < 400); if quick && s.sure.is_some() && match &a { Act::Over(n) => s.sure == Some(format!("o{n}")), Act::Drop(n) => s.sure == Some(format!("d{n}")), Act::Break => s.sure.as_ref().is_some_and(|x| x.starts_with('x')), Act::Afresh(false) => s.sure.as_deref() == Some("pad"), Act::Party(..) => s.sure.as_deref() == Some("leave"), Act::Supply(0) => s.sure.as_deref() == Some("card"), _ => false } { return } let old = s.sure_at.take().is_none_or(|t| t.elapsed().as_secs() >= 5); let sure = s.sure.take().filter(|_| !old); match a {
        Act::Tab(n) => if OPEN.load(Relaxed) == 2 { s.ltab = n } else { s.tab = n }, Act::Close => { leave(s.at); OPEN.store(0, Relaxed); l!("PAGES closed"); } Act::Key(id) => controls::ask(id), Act::Flip(i) => controls::flip(i), Act::Video(i, d) => window::ask(i, d), Act::Preset(two) => controls::preset(two),
        Act::Speed(0, d) => mouse::faster(if d > 0 { 1.1 } else { 1.0 / 1.1 }), Act::Speed(_, d) => controls::ads_step(d as f32 * 0.05),
        Act::Pad(i, d) => padset::step(i, d), Act::Button(i) => { s.asked = Some((i, std::time::Instant::now(), [true; padset::ALL])); s.wait = true; }
        Act::Afresh(true) => padset::afresh(true), Act::Afresh(false) => if sure.as_deref() == Some("pad") { padset::afresh(false); } else { s.sure = Some("pad".into()); s.sure_at = Some(std::time::Instant::now()); },
        Act::Lock | Act::Stow | Act::Break => { let b = book(); let have = mine(); if let Some(h) = picked(s).and_then(|k| have.iter().find(|h| h.content == b.items[k].content)) { let c = h.content; let now = std::time::Instant::now();
            if a == Act::Break && sure != Some(format!("x{c}")) { s.sure = Some(format!("x{c}")); s.sure_at = Some(now); return } if a == Act::Break { s.light = None; } order(&match a { Act::Lock => format!("lock {c} {}", !h.lock as u8), Act::Stow => format!("{} {c}", if h.vault { "take" } else { "store" }), _ => format!("break {c}") }); s.said = "One moment ...".into(); } }
        Act::Supply(0) => { let ask = supplies().card.as_ref().is_some_and(|c| !c.3 && matches!(c.0.as_str(), "begun" | "flawless")); if ask && sure.as_deref() != Some("card") { s.sure = Some("card".into()); s.sure_at = Some(std::time::Instant::now()); } else { order(if ask { "supply card new" } else { "supply card" }); s.said = "One moment ...".into(); } }
        Act::Supply(n) => { order(&if n == 1 { "supply coins".into() } else { format!("supply stack {n}") }); s.said = "One moment ...".into(); }
        Act::Keep => { let n = christen(&loadouts()); order(&format!("save {n}")); s.said = "One moment ...".into(); }
        Act::Wear(n) => { order(&format!("wear {n}")); s.said = "One moment ...".into(); if let Ok(mut d) = DRAFTS.lock() { *d = [const { None }; 17]; } }
        Act::Over(n) => if sure == Some(format!("o{n}")) { order(&format!("save {n}")); s.said = "One moment ...".into(); } else { s.sure = Some(format!("o{n}")); s.sure_at = Some(std::time::Instant::now()); },
        Act::Begin(n) => { BEGUN.store(true, Relaxed); order(&format!("begin {n}")); s.said = "One moment ...".into(); }
        Act::Name(n) => { s.rename = Some((n.clone(), n)); s.typing = Some(NAME); s.said.clear(); }
        Act::Tell(0) => s.typing = Some(TELL), Act::Tell(4) => report::make(), Act::Tell(5) => report::folder(), Act::Tell(n) => if let Ok(mut f) = report::FORM.lock() { let l = report::SORTS.len(); match n { 1 => f.sort = (f.sort + l - 1) % l, 2 => f.sort = (f.sort + 1) % l, _ => f.picture ^= true } },
        Act::Copy(i) => { let l = invite(); let t = if i == 9 { l.first().zip(l.last()).map(|(a, c)| format!("{} {}", a.1, c.1)) } else { l.get(i as usize - 1).map(|x| x.1.clone()) }; COPIED.store(if t.is_some_and(|t| copy(&t)) { i } else { 0 }, Relaxed); touch(); }
        Act::Fold(i) => s.fold = if s.fold == Some(i) { None } else { Some(i) }, Act::Type(i) => { if s.me.is_none() && known() { s.me = Some(me()); } if s.me.is_some() { s.typing = Some(i); s.said.clear(); } else { s.said = "Your name cannot be read just now. Please try again.".into(); } } Act::Put(c) => { if let (Some(i), Some(l)) = (s.typing, s.me.as_mut()) { if l[i].chars().count() < YOU[i].1 { l[i].push(c); } } } Act::Find | Act::Slot(_) | Act::Cat(_) | Act::Other | Act::Kind(_) | Act::Year(_) | Act::Turn(_) | Act::Item(_) | Act::Roll(..) | Act::Stat(..) | Act::Light(_) | Act::Make(_) | Act::Bars | Act::Bar(..) | Act::Most | Act::Spread | Act::Back => {} Act::Bots(d) => next_way(d), Act::Stats(i, d) => stats::turn(i, d), Act::Party(i, d) => friends::act(i, d, sure.as_deref() == Some("leave"), s), Act::Friend(d) => { let w = (teams::wish() as i32 + d).rem_euclid(3) as usize; let _ = std::fs::write(teams::file(), ["any", "with", "against"][w]); }
        Act::Drop(n) => if sure == Some(format!("d{n}")) { order(&format!("drop {n}")); s.said = "One moment ...".into(); } else { s.sure = Some(format!("d{n}")); s.sure_at = Some(std::time::Instant::now()); } }
}
/// The Light in an order, only where somebody chose less.
fn told_light(it: &Item, s: &State) -> String { rule().as_ref().as_ref().and_then(|r| r.of(it.content, it.place, &mine(), s.light).filter(|l| l.1 && l.0 < r.most(it.content))).map_or(String::new(), |l| format!(" light={}", l.0)) }
/// B inside a place: from what was picked back to the list, from the list back to what is worn. False: nothing to go back to, the page closes.
fn upward(s: &mut State) -> bool { if s.ltab != 1 || s.deep == 0 { return false } TURNED.store(true, Relaxed); STILL.store(true, Relaxed); s.said.clear();
    if let Ok(mut d) = DRAFTS.lock() { d[s.slot] = None; } if s.deep == 2 { s.item = None; s.deep = held(&book(), &mine(), s.slot).is_some() as u8; } else { s.item = None; s.deep = 0; unsafe { act(Act::Slot(s.slot), s); } } true }
/// Clicks as Windows reports them (window.rs). The buttons are only looked at once a picture: of two quick clicks at 30 pictures a second one was sometimes never seen.
static CLICKS: AtomicU32 = AtomicU32::new(0);
pub fn clicked() { if open() && env("D1_QUIET").is_none_or(|x| x == "focus") { CLICKS.fetch_add(1, Relaxed); } }
pub fn told_click() { if open() { CLICKS.fetch_add(1, Relaxed); } }      // from the live link
/// How many clicks this reading brings. seen: the button was found pressed anew. The report may come before or after that; the same click counts once.
fn presses(seen: bool, told: u32, owed: &mut Option<std::time::Instant>) -> u32 { if seen { *owed = (told == 0).then(std::time::Instant::now); return told.max(1) } if told > 0 && owed.take().is_some_and(|t| t.elapsed().as_millis() < 150) { return told - 1 } told }
#[cfg(test)] #[test] fn a_click_counts_once() { let mut o = None; assert_eq!(presses(true, 0, &mut o), 1); assert_eq!(presses(false, 1, &mut o), 0); assert_eq!(presses(true, 1, &mut o), 1); assert_eq!(presses(false, 0, &mut o), 0); assert_eq!(presses(false, 1, &mut o), 1); assert_eq!(presses(true, 2, &mut o), 2); }
/// The D-pad turns the pages of a list like Back and Next: left or up back, right or down on; 0 when nothing of it was just pressed.
fn turned(b: &[bool; 14], was: &[bool; 14]) -> i32 { let e = |i: usize| b[i] && !was[i]; (e(1) || e(3)) as i32 - (e(0) || e(2)) as i32 }
#[cfg(test)] #[test] fn the_dpad_turns_pages() { let none = [false; 14]; let one = |i: usize| { let mut b = none; b[i] = true; b }; for (i, d) in [(0, -1), (1, 1), (2, -1), (3, 1), (4, 0), (8, 0), (10, 0)] { assert_eq!(turned(&one(i), &none), d); assert_eq!(turned(&one(i), &one(i)), 0); } }
/// Every reading of the input passes here last. While a page of ours is open the game gets nothing of it.
pub unsafe fn tick(p: &mut Pad) {
    let Ok(mut s) = NOW.try_lock() else { if open() { *p = Pad::default(); } return }; let was = std::mem::replace(&mut s.was, p.b); let edge = |i: usize| p.b[i] && !was[i]; const UP: usize = 0; const MENU: usize = 4; const LB: usize = 8; const RB: usize = 9; const A: usize = 10; const B: usize = 11; const Y: usize = 13;
    if s.wait { CLICKS.store(0, Relaxed); if p.b.contains(&true) { *p = Pad::default(); return } s.wait = false; }
    if friends::on() { friends::watch(); friends::ask::tick(p.b.contains(&true)); party::tick(); }
    if !open() { if let Some(w) = friends::ask::on_the_way(AT.load(Relaxed) == ROSTER, mouse::pointing() && AT.load(Relaxed) != NONE || AT.load(Relaxed) == CHARACTER) { use friends::ask::Press; *p = Pad::default(); match w { Press::Menu => p.b[MENU] = true, Press::Left => p.b[LB] = true, _ => {} } return } }
    if !open() {
        if friends::ask::asking() { return }      // the game's question stands in front: every button is its own. Up or A opened a page of ours over it, and it was hidden there (31 Dec 2026)
        if beginning() { ASKED.store(true, Relaxed); BEGUN.store(false, Relaxed); let c = *mouse::CURSOR.lock().unwrap(); drop(s); show(3); if let Ok(mut s) = NOW.try_lock() { s.at = c; s.wait = true; s.me = None; } *p = Pad::default(); return }
        // in orbit: the line above SET DESTINATION, or the button of the game's own "Invite Friends", which leads nowhere on a PC
        if friends::on() && friends::there() && mouse::pointing() { let o = friends::over(); let key = edge(Y); if key && friends::ask::on() { if friends::ask::asking() { return } friends::ask::roster(); p.b[Y] = false; return } if o && edge(A) || key { let c = *mouse::CURSOR.lock().unwrap(); s.tab = 5; s.at = c; friends::BARE.store(true, Relaxed); let to = if key { friends::first(&s) } else { None }; drop(s); show(1); if let Ok(mut s) = NOW.try_lock() { s.at = to.unwrap_or(c); s.wait = true; } *p = Pad::default(); return } if o || p.b[Y] { if o { p.b[A] = false; } p.b[Y] = false; return } }
        if options7() { let c = mouse::CURSOR.lock().map(|c| (c.0, c.1)).unwrap_or_default(); if let Some(i) = chosen7(c) { if p.b[A] { if !was[A] && i > 0 { set_way(i - 1); } p.b[A] = false; } } return }
        if launching() { let o = over(); static WAS: AtomicBool = AtomicBool::new(false); if WAS.swap(o, Relaxed) != o { touch(); } if o && p.b[A] { if !was[A] { set_way(after(way(), 1, chosen::alone())); } p.b[A] = false; return } }
        let at = AT.load(Relaxed); if at == NONE && !(mouse::pointing() && (main4() || FIVE.lock().is_ok_and(|b| seen(b.frame)))) { return } if !mouse::pointing() { AT.store(NONE, Relaxed); INSIDE.store(false, Relaxed); return } let c = *mouse::CURSOR.lock().unwrap(); let deeper = DEEPER.load(Relaxed); let mut go = 0;
        if at == ROSTER && edge(A) { if let Some(t) = chosen6((c.0, c.1)) { go = 1; s.tab = t; COPIED.store(0, Relaxed); } }
        // by what is on the screen: clicking a button that only folds a list open once counted as a page deeper, and SCREEN & VIEW answered no more (25 Dec 2026)
        if go == 0 && edge(A) { if let Some(k) = chosen5((c.0, c.1)) { go = 1; s.tab = 1 + (k > 1) as u32; s.fold = Some(k); }
            else if main4() { let o = slid(); if let Some(i) = over4(o, (c.0, c.1)) { go = 1; s.tab = row4()[i].1; } else if (331.0..=659.0).contains(&(c.0 - o.0)) && (484.0..=580.0).contains(&(c.1 - o.1)) { go = 1; s.tab = 0; } } }
        if at == CHARACTER { book(); } if at == CHARACTER && !deeper && (edge(UP) || edge(A) && hint::over((c.0, c.1))) { go = 2; } else if at == CHARACTER && edge(A) { DEEPER.store(true, Relaxed); }
        if go != 0 { friends::BARE.store(false, Relaxed); drop(s); show(go); if let Ok(mut s) = NOW.try_lock() { s.at = c; s.wait = true; } *p = Pad::default(); return }
        if edge(B) && DEEPER.load(Relaxed) { hint::unsure(true); } if edge(B) && !DEEPER.swap(false, Relaxed) || edge(LB) || edge(RB) || edge(MENU) { AT.store(NONE, Relaxed); } if edge(LB) || edge(RB) || edge(MENU) { INSIDE.store(false, Relaxed); } return
    }
    if HANG.swap(false, Relaxed) { std::thread::sleep(std::time::Duration::from_millis(STALL.load(Relaxed) as u64)); }
    if !mouse::pointing() { OPEN.store(0, Relaxed); wish(&s); AT.store(NONE, Relaxed); INSIDE.store(false, Relaxed); LEAVES.store(false, Relaxed); l!("PAGES closed: the game's menu is gone"); return }
    // another character has another list: what was open by its number in the old one is let go
    static OF: Mutex<Option<std::time::SystemTime>> = Mutex::new(None); { let b = book(); let mut of = OF.lock().unwrap(); if *of != b.stamp { let had = of.is_some(); *of = b.stamp; if had { s.item = None; s.bars = None; s.first = 0; s.kind = 0; s.deep = 0; if let Ok(mut d) = DRAFTS.lock() { *d = [const { None }; 17]; } touch(); } } }
    if controls::asking() != 0 { s.wait = true; *p = Pad::default(); return }
    // a button of the controller is being chosen: the next one pressed on it. A click, a key or ten seconds leave it as it was
    if let Some((what, since, had)) = s.asked { let now = padset::pressed(); let new = (0..padset::ALL).find(|&i| now[i] && !had[i]); let end = new.is_some() || edge(A) || edge(B) || CLICKS.swap(0, Relaxed) > 0 || since.elapsed().as_secs() >= 10;
        if let Some(b) = new { padset::give(what, b); l!("PAGES {} is now on {}", padset::called(what), padset::called(b)); } s.asked = if end { None } else { Some((what, since, now)) }; if end { s.wait = true; touch(); } *p = Pad::default(); return }
    // the picture of sticks and triggers moves with them
    if OPEN.load(Relaxed) == 1 && s.tab == 2 && matches!(s.fold, Some(3 | 4)) { static SEEN: Mutex<Option<[i32; 6]>> = Mutex::new(None); let now = padset::live().map(|l| l.0.a.map(|v| (v * 80.0).round() as i32)); let mut was = SEEN.lock().unwrap(); if *was != now { *was = now; touch(); } }
    let (x, y) = (p.a[2], p.a[3]); let r = x.hypot(y); if r > 0.2 { STILL.store(false, Relaxed); let on = layout(OPEN.load(Relaxed), &s).1.iter().any(|(q, _)| s.at.0 >= q[0] && s.at.0 < q[0] + q[2] && s.at.1 >= q[1] && s.at.1 < q[1] + q[3]); let k = 32.4 * 30.0 / pace::rate() as f32 * if on { 0.5 } else { 1.0 } * (r - 0.2) / 0.8 / r; s.at = within(s.at.0 + x * k, s.at.1 - y * k); touch(); }
    // while a line is being written the keyboard is no controller (controls::down); a real one's A picks another place, B leaves the line as it was
    static OWED: Mutex<Option<std::time::Instant>> = Mutex::new(None); let press = presses(edge(A), CLICKS.swap(0, Relaxed), &mut OWED.lock().unwrap());
    if s.typing.is_some() && press == 0 { if edge(B) { if s.typing == Some(FIND) { s.find.clear(); s.first = 0; } else if s.typing == Some(NAME) { s.rename = None; } else if s.typing != Some(TELL) { s.me = Some(me()); } s.typing = None; s.wait = true; touch(); } *p = Pad::default(); return }
    // as on the game's own pages: Menu closes the whole menu, LB and RB turn to the page beside it (the bar with both stands above ours too). The press goes on to the game.
    if OPEN.load(Relaxed) == 1 && !friends::BARE.load(Relaxed) && (edge(MENU) || edge(LB) || edge(RB)) { OPEN.store(0, Relaxed); AT.store(NONE, Relaxed); INSIDE.store(false, Relaxed); l!("PAGES closed, the game turns on"); let mut q = Pad::default(); for i in [MENU, LB, RB] { q.b[i] = p.b[i]; } *p = q; touch(); return }
    if OPEN.load(Relaxed) == 1 && s.typing.is_none() { if let Some(c) = friends::go(&p.b, &was, &s) { STILL.store(false, Relaxed); s.at = c; touch(); } }
    let page = OPEN.load(Relaxed); for _ in 0..press.min(4) { if !open() { break } let h = layout(page, &s).1; let at = s.at; if let Some((_, a)) = h.into_iter().find(|(r, _)| at.0 >= r[0] && at.0 < r[0] + r[2] && at.1 >= r[1] && at.1 < r[1] + r[3]) { act(a, &mut s); } touch(); }
    if page == 2 && (edge(LB) || edge(RB)) { let n = words() as i32; let now = word_now(&s) as i32; act(Act::Cat((now + if edge(RB) { 1 } else { -1 }).rem_euclid(n) as usize), &mut s); touch(); }
    if page == 2 && OPEN.load(Relaxed) == 2 && !lists(&s) { hold(&p.b, &was, &mut s); }
    if page == 2 && s.bars.is_some() { if let Some(d) = (0..4).find(|&i| edge(i)) { walk_bars(d, &mut s); touch(); } }
    if page == 2 && lists(&s) && s.typing.is_none() { let d = turned(&p.b, &was); if d != 0 { act(Act::Turn(d), &mut s); touch(); } }
    let told = POST.try_lock().ok().and_then(|mut p| p.said.take()); if let Some((ok, _, t)) = told { if ok && (!t.is_empty() || s.said.ends_with("...")) { let mut c = t.chars(); s.said = c.next().map_or("Done.".into(), |x| x.to_uppercase().collect::<String>() + c.as_str()); } else if !ok { s.said = format!("Not done: {t}"); } if page == 3 && BEGUN.swap(false, Relaxed) && ok { act(Act::Close, &mut s); } touch(); }
    if edge(B) && page == 2 && upward(&mut s) { touch(); } else if edge(B) || edge(MENU) { act(Act::Close, &mut s); touch(); }
    *p = Pad::default(); wish(&s);
    if !open() { s.wait = true; }
}
/// A text into a picture of somebody else's (chat.rs), its middle at y; without the game's letters yet, in those of Windows. -> where it ends
pub fn write(b: &mut [u8], bw: i32, bh: i32, x: f32, y: f32, size: usize, c: [u8; 3], t: &str) -> f32 {
    let a = ATLAS.lock().unwrap(); let p = px(size); let l = nearest(&a, size); let none = vec![]; let l = l.unwrap_or(&none); let base = (y + p as f32 * 0.36).round() as i32; let mut at = x;
    for ch in t.chars() { let l = match glyph(l, ch, p) { Some(l) => l, None => prompts::foreign(ch, p) }; let (lx, ly) = (at.round() as i32 + l.left, base - l.top); for j in 0..l.h { for i in 0..l.w { let (x, y) = (lx + i, ly + j); if x < 0 || y < 0 || x >= bw || y >= bh { continue } let m = l.px[(j * l.w + i) as usize] as u32; let n = ((y * bw + x) * 4) as usize; for q in 0..3 { b[n + q] = ((b[n + q] as u32 * (255 - m) + c[q] as u32 * m) / 255) as u8; } } } at += l.go; } at
}
// ---- the picture ----
static MADE: Mutex<(u64, u32, u64, Vec<u8>)> = Mutex::new((0, 0, 0, Vec::new()));
/// The page without the cursor: what it was made of (the operations; size, background, letters, pictures), and its points. A movement of the mouse alone copies them and draws the ring: 0.5 instead of 3 ms.
static DRAWN: Mutex<(Vec<Op>, (u32, u64, usize, u64, bool), Vec<u8>)> = Mutex::new((Vec::new(), (0, 0, 0, 0, false), Vec::new()));
/// D1_PAGELOG=1 (tests): what the pages cost, step by step.
fn cost(what: &str, t: std::time::Instant) { static ON: std::sync::OnceLock<bool> = std::sync::OnceLock::new(); if *ON.get_or_init(|| env("D1_PAGELOG").is_some()) { l!("PAGECOST {what} {:.1} ms, picture {}", t.elapsed().as_secs_f32() * 1000.0, kmd::frames()); } }
/// `c` with strength `m` over a point of the page that may itself be see-through: what lies there shines through as before, and what is written on it does not.
#[inline] fn onto(p: &mut [u8], c: [f32; 3], m: f32) { let a = p[3] as f32 / 255.0; let n = m + a * (1.0 - m); if n > 0.0 { for z in 0..3 { p[z] = ((c[z] * m + p[z] as f32 * a * (1.0 - m)) / n).min(255.0) as u8; } p[3] = (n * 255.0 + 0.5) as u8; } }
/// Puts these on a page of points.
fn paint(b: &mut [u8], [bx, by, bw, bh]: [i32; 4], k: f32, a: &[(i32, Vec<Option<Letter>>)], ops: &[Op]) {
        for o in ops { match o.clone() {
            Op::Box(r, c) => { let (c, part) = glass(c); let [x, y, x1, y1] = [r[0], r[1], r[0] + r[2], r[1] + r[3]].map(|v| (v * k).round() as i32); for y in (y - by).max(0)..(y1.max(y + 1) - by).min(bh) { for x in (x - bx).max(0)..(x1.max(x + 1) - bx).min(bw) { let i = ((y * bw + x) * 4) as usize; if part >= 1.0 { b[i..i + 3].copy_from_slice(&c); b[i + 3] = 255; } else if b[i + 3] != 255 { onto(&mut b[i..i + 4], c.map(|v| v as f32), part); } else { for z in 0..3 { b[i + z] = (b[i + z] as f32 * (1.0 - part) + c[z] as f32 * part) as u8; } } } } }
            Op::Ring(x, y) => { let (x, y) = (x * k - bx as f32, y * k - by as f32); let r = 47.0 * k; for py in (y - r) as i32..=(y + r) as i32 { for px in (x - r) as i32..=(x + r) as i32 { if px < 0 || py < 0 || px >= bw || py >= bh { continue } let d = (px as f32 + 0.5 - x).hypot(py as f32 + 0.5 - y) / r; if d >= 1.0 { continue }
                let (v, a) = if d < 0.72 { (20.0, 0.20) } else if d < 0.80 { let t = (d - 0.72) / 0.08; (20.0 + 215.0 * t, 0.20 + 0.45 * t) } else { (235.0, 0.65 * ((1.0 - d) / 0.20).powf(1.3)) }; let i = ((py * bw + px) * 4) as usize; if b[i + 3] != 255 { onto(&mut b[i..i + 4], [v; 3], a); continue } for z in 0..3 { b[i + z] = (b[i + z] as f32 * (1.0 - a) + v * a) as u8; } } } }
            Op::Disc(x, y, r, c, ring, wide) => { let ((c, ca), (ring, ra)) = (glass(c), glass(ring)); let (x, y, r, t) = (x * k - bx as f32, y * k - by as f32, r * k, (wide * k).max(1.0)); for py in (y - r) as i32..=(y + r) as i32 { for px in (x - r) as i32..=(x + r) as i32 { if px < 0 || py < 0 || px >= bw || py >= bh { continue } let d = (px as f32 + 0.5 - x).hypot(py as f32 + 0.5 - y); let a = (r - d).clamp(0.0, 1.0); if a <= 0.0 { continue } let q = (r - t - d).clamp(0.0, 1.0); let i = ((py * bw + px) * 4) as usize; let m = a * (ca * q + ra * (1.0 - q)); if b[i + 3] != 255 { onto(&mut b[i..i + 4], std::array::from_fn(|z| (c[z] as f32 * ca * q + ring[z] as f32 * ra * (1.0 - q)) / (ca * q + ra * (1.0 - q)).max(0.001)), m); continue } for z in 0..3 { let v = (c[z] as f32 * ca * q + ring[z] as f32 * ra * (1.0 - q)) / (ca * q + ra * (1.0 - q)).max(0.001); b[i + z] = (b[i + z] as f32 * (1.0 - m) + v * m) as u8; } } } }
            Op::Live(x, y, r, c) => paint(b, [bx, by, bw, bh], k, a, &[Op::Disc(x, y, r, c, c, 1.0)]),
            Op::Pic(i, x, y, n, m) => { let (x0, y0, n) = ((x * k).round() as i32 - bx, (y * k).round() as i32 - by, (n * k).round() as i32); let Some(p) = pic(i, n) else { continue }; for y in 0..n { for x in 0..n { let (px, py) = (x0 + x, y0 + y); if px < 0 || py < 0 || px >= bw || py >= bh { continue } let q = ((y * n + x) * 4) as usize; let a = p[q + 3] as u32 * m / 255; if a == 0 { continue } let i = ((py * bw + px) * 4) as usize; if b[i + 3] != 255 { let e = p[q + 3].max(1) as f32; onto(&mut b[i..i + 4], std::array::from_fn(|z| (p[q + z] as f32 * 255.0 / e).min(255.0)), a as f32 / 255.0); continue } for z in 0..3 { b[i + z] = ((b[i + z] as u32 * (255 - a) + p[q + z] as u32 * m) / 255).min(255) as u8; } } } }
            Op::Text(x, y, size, c, side, t) => { let p = self::px(size); let Some(l) = nearest(a, size) else { continue }; let g = |c: char| glyph(l, c, p); let wide: f32 = t.chars().filter_map(g).map(|x| x.go).sum();
                let mut at = x * k - bx as f32 - match side { -1 => 0.0, 0 => wide / 2.0, _ => wide }; let base = (y * k - by as f32 + p as f32 * 0.36).round() as i32;
                for l in t.chars().filter_map(g) { let (lx, ly) = (at.round() as i32 + l.left, base - l.top); for j in 0..l.h { for i in 0..l.w { let (x, y) = (lx + i, ly + j); if x < 0 || y < 0 || x >= bw || y >= bh { continue } let m = l.px[(j * l.w + i) as usize] as u32; let n = ((y * bw + x) * 4) as usize; if b[n + 3] != 255 { onto(&mut b[n..n + 4], c.map(|v| v as f32), m as f32 / 255.0); continue } for q in 0..3 { b[n + q] = ((b[n + q] as u32 * (255 - m) + c[q] as u32 * m) / 255) as u8; } } } at += l.go; } } } }
}
/// What of ours lies on this picture, and never on a message of the game's (message.rs).
pub unsafe fn picture(w: u32, h: u32, have: (u32, u32), put: impl FnOnce(&[u8]) -> bool) -> Option<([u32; 4], Vec<([f32; 4], f32)>)> { picture_(w, h, have, put).map(|(at, l)| (at, message::over(l, w as f32 / 1920.0))) }
/// The page for a picture of this size: where it lies (x, y, width, height) and its pieces with how much each hides of the game. `put` gets its points (RGBA) when they are not those the card has (`have`: the size of its picture).
unsafe fn picture_(w: u32, h: u32, have: (u32, u32), put: impl FnOnce(&[u8]) -> bool) -> Option<([u32; 4], Vec<([f32; 4], f32)>)> {
    if !covers() { return if friends::wait::visible() { friends::wait::picture(w, h, have, put) } else { hint::picture(w, h, have, put) } }
    let k = w as f32 / 1920.0; let page = OPEN.load(Relaxed); let [bx, by, bw, bh] = PAGE.map(|v| (v * k).round() as i32); if (by + bh) as u32 > h || (bx + bw) as u32 > w { return None } let t = kmd::frames() * 2 / pace::rate() as u64; let v = CHANGED.load(Relaxed); let mut m = MADE.lock().unwrap();
    let leaves = page == 0; if !leaves && ((m.0, m.1) != (v, w) || m.2 != t) {
        let clock = std::time::Instant::now();
        let back = { let g = BACK.lock().unwrap(); if g.0 != w || g.3.len() != (bw * bh * 4) as usize { return None } g.4 }; let s = { let Ok(s) = NOW.lock() else { return None }; s.clone() }; let fig = page == 2 && figure(&s); let mut ops = layout(page, &s).0; let n = ops.iter().rposition(|o| !matches!(o, Op::Ring(..) | Op::Live(..))).map_or(0, |n| n + 1); let over = ops.split_off(n);
        let a = ATLAS.lock().unwrap(); let key = (w, back, a.len(), PICS.lock().map_or(0, |g| g.came), fig); let mut d = DRAWN.lock().unwrap(); let d = &mut *d; let same = d.1 == key && d.0 == ops;
        if !same { let g = BACK.lock().unwrap(); if g.4 != back { return None } d.2.clear(); d.2.extend_from_slice(if fig && g.5.len() == g.3.len() { &g.5 } else { &g.3 }); drop(g); paint(&mut d.2, [bx, by, bw, bh], k, &a, &ops); d.0 = ops; d.1 = key; }
        if TURNED.swap(false, Relaxed) && m.1 == w && m.3.len() == d.2.len() { let mut c = COMING.lock().unwrap(); if c.part() >= 256 { c.from = std::mem::take(&mut m.3); c.since = None; } }
        let mut b = std::mem::take(&mut m.3); b.clear(); b.extend_from_slice(&d.2); paint(&mut b, [bx, by, bw, bh], k, &a, &over);
        *m = (v, w, t, b); SENT.store(false, Relaxed);
        cost("drawn", clock);
    }
    // A new page comes in over a sixth of a second and goes in a tenth, by the clock, not by pictures, over the running game (layer.rs). From one part of a page to the next it is mixed here.
    let to = [bx as u32, by as u32, bw as u32, bh as u32]; let mut c = COMING.lock().unwrap(); let a = c.part(); if m.1 != w || m.3.is_empty() || leaves && a == 0 { LEAVES.store(false, Relaxed); return None } let c = &mut *c;
    if !c.from.is_empty() && c.from.len() == m.3.len() && a < 256 { let from = &c.from; let mix = &mut c.mix; mix.resize(m.3.len(), 255); let n = (m.3.len() / 4).div_ceil(4) * 4; let clock = std::time::Instant::now();
        std::thread::scope(|s| { for ((o, d), f) in mix.chunks_mut(n).zip(m.3.chunks(n)).zip(from.chunks(n)) { s.spawn(move || for ((o, d), f) in o.iter_mut().zip(d).zip(f) { *o = ((*d as u16 * a as u16 + *f as u16 * (256 - a) as u16) >> 8) as u8; }); } });
        cost(&format!("mixed {a}"), clock); put(mix); SENT.store(false, Relaxed); return Some((to, pieces(k, 1.0))) }
    if a >= 256 { c.from.clear(); if !leaves { COVERED.store(true, Relaxed); } } if !SENT.load(Relaxed) || have != (to[2], to[3]) { SENT.store(put(&m.3), Relaxed); } Some((to, pieces(k, if c.from.is_empty() { a as f32 / 256.0 } else { 1.0 })))
}
/// Was the last page opened the Enclave? Its title goes with it while it goes.
static ENCLAVE: AtomicBool = AtomicBool::new(false);
/// Does the card have the page as it is now?
static SENT: AtomicBool = AtomicBool::new(false);
/// All of the page hides `a` of the game; but the name card comes through where it is about emblems. Where the own character stands the page's own points say how much of the game they hide (around(); layer.rs takes both together).
fn pieces(k: f32, a: f32) -> Vec<([f32; 4], f32)> {
    match OPEN.load(Relaxed) { 0 => {} n => ENCLAVE.store(n == 2, Relaxed) }
    if friends::BARE.load(Relaxed) { return vec![([PAGE[0], -9000.0, PAGE[2] * k, 18000.0], a)] }      // the whole picture, whatever its shape: beyond the page its outermost points go on
    static CARD: Mutex<(bool, Option<std::time::Instant>)> = Mutex::new((false, None)); let on = OPEN.load(Relaxed) == 2 && SHOWN.load(Relaxed) == 2;
    // a moment later than the page's own change: the game's page has come to rest by then
    let card = { let mut s = CARD.lock().unwrap(); if s.0 != on { *s = (on, Some(std::time::Instant::now())); } let x = ease(s.1.map_or(1.0, |t| (t.elapsed().as_secs_f32() - if on { 0.06 } else { 0.0 }) / 0.15)); a * if on { 1.0 - x } else { x } };
    let end = PAGE[0] + PAGE[2]; let [cx, cy, cw, ch] = [PLATE[0], 48.0, PLATE[2], 96.0]; let y = cy + ch;
    let mut l: Vec<([f32; 4], f32)> = if ENCLAVE.load(Relaxed) { vec![([TITLE[0] * k, FOOT * k, (TITLE[1] - TITLE[0]) * k, (PAGE[3] - FOOT) * k], a)] } else { vec![] };
    l.extend([([HINTS[0], FOOT, HINTS[1] - HINTS[0], PAGE[3] - FOOT], a), ([0.0, 0.0, cx, y], a), ([cx, 0.0, cw, cy], a), ([cx, cy, cw, ch], card), ([cx + cw, 0.0, end - cx - cw, y], a), ([0.0, y, end, FOOT - y], a)].into_iter().map(|(r, q)| (r.map(|v| v * k), q))); l
}
/// How far a page is there: since when it comes (its first picture) or goes.
struct Coming { since: Option<std::time::Instant>, goes: bool, mix: Vec<u8>, from: Vec<u8> }      // from: the part of the page that was there before; empty: the game's own page
static COMING: Mutex<Coming> = Mutex::new(Coming { since: None, goes: false, mix: Vec::new(), from: Vec::new() });
impl Coming {
    /// 0 to 256, quick at first and slow at the end.
    fn part(&mut self) -> u32 { let x = self.since.get_or_insert_with(std::time::Instant::now).elapsed().as_secs_f32() / if self.goes || !self.from.is_empty() { 0.10 } else { 0.17 }; let x = (x + 0.12).min(1.0); let y = 1.0 - (1.0 - x) * (1.0 - x); ((if self.goes { 1.0 - y } else { y }) * 256.0) as u32 }
}

/// The pages as pictures without the game: D1_LETTERS=FOLDER (what a run with it wrote there), D1_USER=FOLDER (lists of a run), D1_SHOTS=FOLDER, D1_WIDTH=1920. cargo test shots -- --ignored
#[cfg(test)] #[test] #[ignore] fn shots() {
    let k = env("D1_WIDTH").and_then(|x| x.parse().ok()).unwrap_or(1920u32); WIDE.store(k, Relaxed); FONT.store(1 << 63, Relaxed); let d = env("D1_SHOTS").unwrap();
    if env("D1_LETTERS").is_none() { for i in 0..CUTS.len() { let p = px(i); letters(CUTS[i].0, p, (0..191u32).map(|n| char::from_u32(if n < 95 { n + 32 } else { n + 65 }).map(|c| prompts::foreign(c, p).clone())).collect()); } }
    for f in env("D1_LETTERS").and_then(|d| std::fs::read_dir(d).ok()).into_iter().flatten().flatten() { let n = f.file_name().into_string().unwrap(); let Some((a, z)) = n.trim_end_matches(".letters").split_once('-') else { continue }; let b = std::fs::read(f.path()).unwrap(); let at = |i: usize| i32::from_le_bytes(b[i..i + 4].try_into().unwrap()); let (mut i, mut l) = (0, vec![]);
        while i + 24 <= b.len() { if at(i) == 0 { l.push(None); i += 24; continue } let (w, h) = (at(i + 4), at(i + 8)); let n = (w * h) as usize; l.push(Some(Letter { w, h, left: at(i + 12), top: at(i + 16), go: f32::from_bits(at(i + 20) as u32), px: b[i + 24..i + 24 + n].to_vec() })); i += 24 + n; } letters(a.parse().unwrap(), z.parse().unwrap(), l); }
    let wait = || { for _ in 0..600 { std::thread::sleep(std::time::Duration::from_millis(20)); if !PICS.lock().unwrap().runs { break } } }; let t = std::time::Instant::now(); while book().items.is_empty() && t.elapsed().as_secs() < 8 { std::thread::sleep(std::time::Duration::from_millis(30)); }
    let want: Vec<String> = env("D1_ONLY").map(|x| x.split(',').map(String::from).collect()).unwrap_or_default();
    let mut l: Vec<(String, u32, State)> = (0..8).map(|t| (format!("set{t}"), 1, State { tab: t, ..START })).collect(); for f in 0..6 { l.push((format!("set-fold{f}"), 1, State { tab: 1 + (f > 1) as u32, fold: Some(f), ..START })); }
    let b = book(); l.push(("enc-loadouts".into(), 2, START)); for (n, g) in GROUPS.iter() { let mut s = State { ltab: 1, slot: g[0], ..START }; unsafe { act(Act::Slot(g[0]), &mut s); } s.at = (4.0, 540.0); l.push((format!("enc-{n}"), 2, s.clone())); let mut s = State { item: None, deep: 1, ..s }; l.push((format!("enc-{n}-list"), 2, s.clone())); s.at = (360.0, 330.0); STILL.store(false, Relaxed); l.push((format!("enc-{n}-tip"), 2, s)); } let _ = &b;
    for (j, x) in env("D1_NEW").unwrap_or_default().split(',').filter_map(|x| { let (c, n) = x.split_once(':')?; Some((c.parse::<u32>().ok()?, n.parse::<i32>().ok()?)) }).enumerate() { let Some(k) = b.at.get(&x.0).copied() else { continue }; let slot = SLOTS.iter().position(|s| s.1 == b.items[k].place).unwrap(); let mut s = State { ltab: 1, slot, ..START }; unsafe { act(Act::Item(k), &mut s); act(Act::Light(x.1), &mut s); } s.at = if j == 0 { (700.0, 336.0) } else { (4.0, 540.0) }; l.push((format!("new-{}", x.0), 2, s)); }      // D1_NEW=CONTENT:-85,..: the page of something new with so much less Light, the first with the cursor on it
    { let mut s = State { ltab: 1, slot: 4, at: (4.0, 540.0), ..START }; unsafe { act(Act::Bars, &mut s); l.push(("enc-stats-now".into(), 2, s.clone())); s.at = (700.0, 440.0); act(Act::Bar(0, 0), &mut s); l.push(("enc-stats-less".into(), 2, s.clone())); walk_bars(1, &mut s); act(Act::Most, &mut s); l.push(("enc-stats-most".into(), 2, s.clone())); act(Act::Bar(2, 5), &mut s); act(Act::Bar(1, 5), &mut s); act(Act::Bar(0, 5), &mut s); l.push(("enc-stats-far".into(), 2, s)); } }
    if let Some(n) = env("D1_SHOWN") { user::tell(&n); }
    if env("D1_FITS").is_some() { println!("{}", fits()); return }
    l.push(("first".into(), 3, START)); STILL.store(false, Relaxed);
    for (n, page, s) in l { if !want.is_empty() && !want.iter().any(|w| n.starts_with(w.as_str())) { continue } let ops = layout(page, &s).0; let [bw, bh] = [k as i32, (k * 9 / 16) as i32]; let mut b = vec![]; for go in 0..2 { b = [38u8, 50, 60, 255].repeat((bw * bh) as usize); paint(&mut b, [0, 0, bw, bh], k as f32 / 1920.0, &ATLAS.lock().unwrap(), &ops); if go == 0 { wait(); } }
        let mut f = format!("P6 {bw} {bh} 255\n").into_bytes(); f.extend(b.chunks(4).flat_map(|c| [c[0], c[1], c[2]])); std::fs::write(format!("{d}/{n}.ppm"), f).unwrap(); } }
#[cfg(test)] mod names { use super::told; #[test] fn once_each() { let mut l = vec![]; assert!(told(&mut l, b"TRIALS OF OSIRIS", 7) && !told(&mut l, b"TRIALS OF OSIRIS", 7) && told(&mut l, b"TRIALS OF OSIRIS", 3) && told(&mut l, b"CONTROL", 7) && !told(&mut l, b"TRIALS OF OSIRIS", 3)); } }
#[cfg(test)] mod refused {
    use std::os::windows::fs::OpenOptionsExt;
    /// A settings file that somebody holds: waited for when it is short, and never written over when it is long.
    #[test] fn a_refused_file_is_not_an_empty_one() {
        let d = std::env::temp_dir().join(format!("refused-{}", std::process::id())); std::fs::create_dir_all(&d).unwrap(); let f = d.join("keys.txt").to_string_lossy().into_owned(); let hold = |f: &str| std::fs::OpenOptions::new().read(true).share_mode(0).open(f).unwrap();
        super::settle(&f, "one".into()); let h = hold(&f); let t = std::thread::spawn(move || { std::thread::sleep(std::time::Duration::from_millis(60)); drop(h) }); assert_eq!(super::settings(&f).as_deref(), Some("one")); t.join().unwrap(); super::settle(&f, "two".into()); assert_eq!(std::fs::read_to_string(&f).unwrap(), "two");
        let g = d.join("pad.txt").to_string_lossy().into_owned(); assert_eq!(super::settings(&g), None); super::settle(&g, "new".into()); assert_eq!(std::fs::read_to_string(&g).unwrap(), "new");      // none there: made
        let h = hold(&g); assert_eq!(super::settings(&g), None); drop(h); super::settle(&g, "defaults".into()); assert_eq!(std::fs::read_to_string(&g).unwrap(), "new"); let _ = std::fs::remove_dir_all(&d);
    }
}
