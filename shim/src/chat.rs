// SPDX-License-Identifier: GPL-2.0-or-later
//! The box for text chat (the user, 26 Dec 2026; the game itself has none). Enter in a match opens a line, Enter sends it, Tab changes between the team and everybody, Esc leaves it. The lines come from user/chat.txt and go to
//! user/chat.out, both the server's (server/chat.py). Drawn with the letters and the layer of our pages (pages.rs, layer.rs), only while there is something to show; new lines stay for ten seconds.
use super::*; use std::sync::Mutex;
struct Line { ms: u64, side: u8, scope: bool, who: String, text: String }      // side: 0 me, 1 in my team, 2 against me; scope: for everybody
struct Box_ { open: bool, all: bool, line: String, lines: Vec<Line>, closed: u64 } static BOX: Mutex<Box_> = Mutex::new(Box_ { open: false, all: false, line: String::new(), lines: Vec::new(), closed: 0 });
static CHANGED: AtomicU32 = AtomicU32::new(1); static OPEN: AtomicBool = AtomicBool::new(false); static UNTIL: AtomicU64 = AtomicU64::new(0); static WORLD: AtomicBool = AtomicBool::new(false); static SHUT: AtomicU64 = AtomicU64::new(0);
const AT: [f32; 4] = [88.0, 356.0, 600.0, 250.0]; const ROW: f32 = 29.0; const STAY: u64 = 10_000; const LONGEST: usize = 120;
use std::sync::atomic::{AtomicBool, AtomicU64};
fn clock() -> u64 { std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_or(0, |d| d.as_millis() as u64) }
fn file(n: &str) -> String { format!("{}\\{n}", env("D1_USER").unwrap_or(".".into())) }
/// The switch on our page Screen & View (kept in user/video.txt, window.rs). Off: nothing is shown and Enter is the game's again; the lines are still read, so that those of the last seconds are there when it goes on.
static USED: AtomicBool = AtomicBool::new(true);
pub fn on() -> bool { USED.load(Relaxed) }
pub fn set(on: bool) { USED.store(on, Relaxed); if !on && OPEN.load(Relaxed) { close(); } }
/// Once per reading of the input: is this a match, without a menu? The file is read on a thread of its own.
pub fn tick() {
    static ON: std::sync::Once = std::sync::Once::new(); ON.call_once(|| { std::thread::spawn(|| { let mut was = None; loop { std::thread::sleep(std::time::Duration::from_millis(120)); WORLD.store(gamelog::latest().starts_with("activity:in_world"), Relaxed); if OPEN.load(Relaxed) && !WORLD.load(Relaxed) { close(); }
        let Ok(t) = std::fs::metadata(file("chat.txt")).and_then(|m| m.modified()) else { continue }; if was == Some(t) { continue } let Ok(s) = std::fs::read_to_string(file("chat.txt")) else { continue }; was = Some(t);
        let l: Vec<Line> = s.lines().filter_map(|l| { let w: Vec<&str> = l.split('\t').collect(); if w.len() != 6 { return None } Some(Line { ms: w[1].parse().ok()?, scope: w[2] == "all", side: match w[3] { "me" => 0, "mate" => 1, _ => 2 }, who: w[4].into(), text: w[5].into() }) }).collect();
        if let Some(x) = l.last() { UNTIL.store(x.ms + STAY, Relaxed); } if let Ok(mut b) = BOX.lock() { b.lines = l; NOTE.store(0, Relaxed); } CHANGED.fetch_add(1, Relaxed); } }); });
}
fn close() { if let Ok(mut b) = BOX.lock() { b.open = false; b.line.clear(); } OPEN.store(false, Relaxed); SHUT.store(clock(), Relaxed); CHANGED.fetch_add(1, Relaxed); }
/// The keys belong to the line: also until the one that closed it is let go, otherwise Esc would open the menu as well.
pub fn typing() -> bool { if OPEN.load(Relaxed) { return true } let s = SHUT.load(Relaxed); if s == 0 { return false } let held = unsafe { GetAsyncKeyState(0x0d) < 0 || GetAsyncKeyState(0x1b) < 0 }; if clock() > s + 150 && !held { SHUT.store(0, Relaxed); return false } true }
#[link(name = "user32")] extern "system" { fn GetAsyncKeyState(k: i32) -> i16; }
/// Enter is the chat's in a match without a menu (it accepts in menus).
pub fn mine() -> bool { on() && WORLD.load(Relaxed) && !mouse::pointing() && !pages::open() }
/// A key, before anything else sees it. 0: not for here, 1: taken, 2: taken, and Windows is to make a letter of it.
/// again: the key is only being held; the Enter that sent a line does not open the next one.
pub fn typed(msg: u32, wp: usize, again: bool) -> u32 {
    if !OPEN.load(Relaxed) { if msg == 0x100 && wp == 0x0d && mine() { if again { return 1 } OPEN.store(true, Relaxed); if let Ok(mut b) = BOX.lock() { b.open = true; b.line.clear(); } CHANGED.fetch_add(1, Relaxed); l!("CHAT open"); return 1 } return 0 }
    if !matches!(msg, 0x100 | 0x101 | 0x102 | 0x104 | 0x105) || matches!(msg, 0x100 | 0x104) && (0x70..=0x87).contains(&wp) || matches!(msg, 0x104 | 0x105) { return 0 } if msg == 0x100 { return 2 } if msg == 0x101 { return 1 }
    let Ok(mut b) = BOX.lock() else { return 1 }; match wp { 8 => { b.line.pop(); } 9 => b.all ^= true, 27 => { drop(b); close(); return 1 }
        13 => { let t = b.line.trim().to_string(); let all = b.all; drop(b); if !t.is_empty() { use std::io::Write; if let Ok(mut f) = std::fs::OpenOptions::new().append(true).create(true).open(file("chat.out")) { let _ = writeln!(f, "{}\t{t}", if all { "all" } else { "team" }); } } close(); return 1 }
        22 => for c in pages::pasted().chars() { add(&mut b.line, c); }, c => add(&mut b.line, char::from_u32(c as u32).unwrap_or(' ')) } drop(b); CHANGED.fetch_add(1, Relaxed); 1
}
fn add(l: &mut String, c: char) { if l.chars().count() < LONGEST && !c.is_control() && (c as u32) < 0x10000 && !(0xd800..0xf900).contains(&(c as u32)) && (c != ' ' || !l.is_empty()) { l.push(c); } }
/// A word of our own in the place of the chat, for eight seconds, also in menus and with the chat switched off (then alone).
static NOTE: AtomicU64 = AtomicU64::new(0); static LIFT: AtomicBool = AtomicBool::new(false);
pub fn note(t: &str) { LIFT.store(false, Relaxed); if let Ok(mut b) = BOX.lock() { b.lines.push(Line { ms: clock() - 2000, side: 0, scope: false, who: "F8".into(), text: t.into() }); } NOTE.store(clock() + STAY - 2000, Relaxed); CHANGED.fetch_add(1, Relaxed); }
/// The same from somebody else than F8, for example that a friend has come. Outside a match it stands higher: in orbit SET DESTINATION and our own line lie where the chat does.
pub fn tell(who: &str, t: &str) { note(t); if let Ok(mut b) = BOX.lock() { if let Some(l) = b.lines.last_mut() { l.who = who.into(); l.side = 1; } } LIFT.store(true, Relaxed); CHANGED.fetch_add(1, Relaxed); }
pub fn visible() -> bool { clock() < NOTE.load(Relaxed) && !pages::covers() || on() && (OPEN.load(Relaxed) || UNTIL.load(Relaxed) != 0 && clock() < UNTIL.load(Relaxed) && WORLD.load(Relaxed) && !mouse::pointing() && !pages::visible()) }
static MADE: Mutex<((u32, u32, u32, bool), Vec<([f32; 4], usize)>, Vec<u8>, bool)> = Mutex::new(((0, 0, 0, false), Vec::new(), Vec::new(), false));      // for what, its rows (and whose line: number + 1, 0 the one being written), the points, on the card?
/// As pages::picture: where it lies, its pieces with how much each hides, and its points when they changed.
pub fn picture(w: u32, h: u32, have: (u32, u32), put: impl FnOnce(&[u8]) -> bool) -> Option<([u32; 4], Vec<([f32; 4], f32)>)> {
    let k = w as f32 / 1920.0; let [x, y, bw, bh] = AT.map(|v| (v * k).round() as i32); if (y + bh) as u32 > h { return None } let now = clock(); let b = BOX.lock().ok()?; let mut m = MADE.lock().ok()?;
    let fresh = b.lines.iter().filter(|l| b.open || now < l.ms + STAY).count() as u32; let key = (CHANGED.load(Relaxed), w, fresh, b.open && now / 500 % 2 == 0);
    if m.0 != key { let mut p: Vec<u8> = [9u8, 13, 18, 255].repeat((bw * bh) as usize); let mut rows = vec![]; let mut at = if LIFT.load(Relaxed) && !b.open && !WORLD.load(Relaxed) { AT[3] - 134.0 } else { AT[3] }; let mut t = |x: f32, y: f32, c: [u8; 3], s: &str| pages::write(&mut p, bw, bh, x * k, y * k, 0, c, s) / k;
        if b.open { at -= 34.0; rows.push(([0.0, at, AT[2], 34.0], 0)); let l = if b.all { "ALL" } else { "TEAM" }; let c = if b.all { [240, 200, 90] } else { [120, 200, 240] }; let x = t(12.0, at + 17.0, c, l) + 12.0; let room = AT[2] - x - 24.0; let mut s = b.line.as_str(); while pages::long(s, 0) > room { let mut i = s.char_indices(); i.next(); s = i.next().map_or("", |z| &s[z.0..]); } let x = t(x, at + 17.0, [255; 3], s);
            if b.line.is_empty() { t(x + 8.0, at + 17.0, [120; 3], "Tab: team or all    Esc: close"); } if key.3 { t(x, at + 17.0, [255; 3], "|"); } at -= 4.0; }
        'all: for (n, l) in b.lines.iter().enumerate().rev().take(if b.open { 8 } else if on() { fresh as usize } else { 1 }) { let who = format!("{}{}:", if l.scope { "[all] " } else { "" }, l.who); let c = match l.side { 0 => [235, 235, 235], 1 => [120, 200, 240], _ => [245, 125, 95] }; let x0 = 12.0 + pages::long(&who, 0) + 8.0; let mut r: Vec<String> = vec![]; let mut room = AT[2] - x0 - 12.0;
            for z in l.text.split(' ') { match r.last_mut() { Some(q) if pages::long(&format!("{q} {z}"), 0) <= room => { q.push(' '); q.push_str(z); } _ => { if !r.is_empty() { room = AT[2] - 40.0; } r.push(z.into()); } } }
            for i in (0..r.len()).rev() { at -= ROW; if at < 0.0 { break 'all } if i == 0 { t(12.0, at + ROW / 2.0, c, &who); } let end = t(if i == 0 { x0 } else { 28.0 }, at + ROW / 2.0, [232; 3], &r[i]); rows.push(([0.0, at, if LIFT.load(Relaxed) && !b.open && r.len() == 1 { (end + 14.0).min(AT[2]) } else { AT[2] }, ROW], n + 1)); } }
        *m = (key, rows, p, false); }
    let pieces = m.1.iter().filter_map(|([rx, ry, rw, rh], n)| { let a = if *n == 0 { 0.88 } else { let l = b.lines.get(n - 1)?; if b.open { 0.72 } else { 0.68 * ((l.ms + STAY).saturating_sub(now) as f32 / 700.0).min(1.0) } }; Some(([(AT[0] + rx) * k, (AT[1] + ry) * k, rw * k, rh * k], a)) }).collect();
    if !m.3 || have != (bw as u32, bh as u32) { let p = std::mem::take(&mut m.2); m.3 = put(&p); m.2 = p; } Some(([x as u32, y as u32, bw as u32, bh as u32], pieces))
}
