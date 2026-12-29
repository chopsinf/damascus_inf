// SPDX-License-Identifier: GPL-2.0-or-later
//! Settings of the controller: how fast the look stick turns, its curve, dead zones, triggers, vibration, and which button does what. The page is in pages.rs ("Controller"), the file user/pad.txt.
//! At first everything is as if this file did not exist: each step then hands its input on untouched, bit for bit (the tests at the end).
//! Dead zones, curve and triggers are worked out before the game sees them. The speed is not, because a stick cannot go beyond its edge: it is applied to the turn the game has made of the stick (`turn`).
use super::*; use std::sync::{Mutex, atomic::AtomicBool}; use input::Pad;
/// Buttons by number: 0 up 1 down 2 left 3 right 4 menu 5 view 6 LS 7 RS 8 LB 9 RB 10 A 11 B 12 X 13 Y (as in Pad), 14 LT, 15 RT.
pub const ALL: usize = 16;
/// dead: percent in the middle of the left and right stick, then along each axis; -1: the game's own. edge: percent before the edge where the stick counts as fully pushed. look: percent of the game's speed, across, up and down, and both once more while aiming.
/// flip: across, up and down. trig: where the left trigger begins and where it counts as fully pulled, then the right. buzz: percent. by[what]: the button that is pressed for it.
#[derive(Clone, Copy, PartialEq, Debug)] pub struct Set { pub dead: [i32; 4], pub edge: [i32; 2], pub look: [i32; 3], pub curve: usize, pub flip: [bool; 2], pub trig: [i32; 4], pub buzz: i32, pub by: [u8; ALL] }
pub const FIRST: Set = Set { dead: [-1; 4], edge: [0; 2], look: [100; 3], curve: 0, flip: [false; 2], trig: [0, 100, 0, 100], buzz: 100, by: [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15] };
static NOW: Mutex<Option<Set>> = Mutex::new(None);
fn file() -> String { format!("{}\\pad.txt", env("D1_USER").unwrap_or(".".into())) }
pub fn set() -> Set { *NOW.lock().unwrap().get_or_insert_with(|| parse(&std::fs::read_to_string(file()).unwrap_or_default())) }
fn put(s: Set) { let _ = std::fs::write(file(), text(&s)); *NOW.lock().unwrap() = Some(s); controls::changed(); }
/// The first line is all there was until 27 Dec 2026: the four dead zones. Then a name and its numbers in each line.
fn text(s: &Set) -> String {
    let l = |v: &[i32]| v.iter().map(|x| x.to_string()).collect::<Vec<_>>().join(" ");
    format!("{}\nedge {}\nlook {}\ncurve {}\ninvert {} {}\ntriggers {}\nvibration {}\nbuttons {}\n", l(&s.dead), l(&s.edge), l(&s.look), s.curve, s.flip[0] as u8, s.flip[1] as u8, l(&s.trig), s.buzz, l(&s.by.map(|x| x as i32)))
}
fn parse(t: &str) -> Set {
    let mut s = FIRST; let old: Vec<i32> = t.split_whitespace().map_while(|x| x.parse().ok()).collect(); for i in 0..4 { s.dead[i] = old.get(i).copied().unwrap_or(-1).clamp(-1, 40); }
    for l in t.lines() { let mut w = l.split_whitespace(); let Some(n) = w.next() else { continue }; let v: Vec<i32> = w.filter_map(|x| x.parse().ok()).collect(); let g = |i: usize, lo: i32, hi: i32, or: i32| v.get(i).map_or(or, |x| *x.clamp(&lo, &hi)); match n {
        "edge" => s.edge = [0, 1].map(|i| g(i, 0, 40, 0)), "look" => s.look = [0, 1, 2].map(|i| g(i, 10, 400, 100)), "curve" => s.curve = g(0, 0, CURVES.len() as i32 - 1, 0) as usize, "invert" => s.flip = [0, 1].map(|i| g(i, 0, 1, 0) == 1), "vibration" => s.buzz = g(0, 0, 200, 100),
        "triggers" => for k in [0, 2] { let from = g(k, 0, 80, 0); s.trig[k] = from; s.trig[k + 1] = g(k + 1, from + 5, 100, 100); },
        "buttons" => if (0..ALL as i32).all(|b| v.contains(&b)) && v.len() == ALL { for (a, b) in s.by.iter_mut().zip(&v) { *a = *b as u8; } }, _ => {} } } s
}
// ---- the sticks
/// The game's own dead zone; the usual one for this kind of controller.
const GAMES: f32 = 0.24;
/// What the look stick's way is bent to, over the curve the game itself has (which differs from gun to gun and is not known here): calmer near the middle; calm there and quicker further out; quicker at once.
pub const CURVES: [&str; 4] = ["Default", "Precise", "Dynamic", "Quick"];
pub fn bend(curve: usize, t: f32) -> f32 { match curve { 1 => t.powf(1.6), 2 => t - 0.11 * (std::f32::consts::TAU * t).sin(), 3 => t.powf(0.7), _ => t } }
/// Below the dead zone nothing; above it the stick starts where the game's own dead zone ends, so that a small one really is small. Along the axes: small movements to the side of a straight one are taken off.
fn stick(x: f32, y: f32, dead: i32, axis: i32, edge: i32, curve: usize) -> (f32, f32) {
    let (mut x, mut y) = (x, y); if axis >= 0 { let d = axis as f32 / 100.0; if x.abs() < d { x = 0.0; } if y.abs() < d { y = 0.0; } }
    if dead >= 0 || edge > 0 || curve != 0 { let d = if dead >= 0 { dead as f32 / 100.0 } else { GAMES }; let r = x.hypot(y);
        if r <= d.max(0.01) { if dead >= 0 { x = 0.0; y = 0.0; } } else { let to = 0.24 + 0.76 * bend(curve, ((r - d) / (1.0 - d - edge as f32 / 100.0)).min(1.0)); x *= to / r; y *= to / r; } }
    (x.clamp(-1.0, 1.0), y.clamp(-1.0, 1.0))
}
fn trigger(v: f32, from: i32, full: i32) -> f32 { if (from, full) == (0, 100) { return v } ((v - from as f32 / 100.0) / ((full - from) as f32 / 100.0)).clamp(0.0, 1.0) }
fn shaped(s: &Set, p: &Pad) -> Pad {
    let mut q = *p; for k in 0..2 { (q.a[2 + 2 * k], q.a[3 + 2 * k]) = stick(p.a[2 + 2 * k], p.a[3 + 2 * k], s.dead[k], s.dead[2 + k], s.edge[k], if k == 1 { s.curve } else { 0 }); q.a[k] = trigger(p.a[k], s.trig[2 * k], s.trig[2 * k + 1]); } q
}
// ---- the buttons
/// Which are down? A trigger that lies on a button counts from a third of its way on.
fn down(p: &Pad) -> [bool; ALL] { std::array::from_fn(|i| if i < 14 { p.b[i] } else { p.a[i - 14] > 0.3 }) }
fn moved(by: &[u8; ALL], p: &Pad) -> Pad {
    if *by == FIRST.by { return *p } let d = down(p); let mut q = *p; for i in 0..14 { q.b[i] = d[by[i] as usize]; }
    for i in 0..2 { let b = by[14 + i] as usize; q.a[i] = if b >= 14 { p.a[b - 14] } else { p.b[b] as u8 as f32 }; } q
}
/// `what` is done with this button from now on, and what the button did before goes to the one that is free now: nothing is ever without a button.
fn swap(by: &mut [u8; ALL], what: usize, button: usize) { if let Some(i) = by.iter().position(|b| *b as usize == button) { by.swap(what, i); } }
/// In a menu every button is what its name says, so that nobody can lock themselves out. What is held while the one gives way to the other does nothing until it is let go, if it means something else there: opening a menu must not press something in it.
struct Held { play: bool, stay: [bool; ALL] } static HELD: Mutex<Held> = Mutex::new(Held { play: false, stay: [false; ALL] });
fn placed(h: &mut Held, by: &[u8; ALL], play: bool, p: &Pad) -> Pad {
    if *by == FIRST.by { h.play = play; h.stay = [false; ALL]; return *p }
    let d = down(p); if h.play != play { h.play = play; h.stay = std::array::from_fn(|i| d[i] && by[i] as usize != i); } let mut q = *p;
    for i in 0..ALL { h.stay[i] &= d[i]; if h.stay[i] { if i < 14 { q.b[i] = false; } else { q.a[i - 14] = 0.0; } } } if play { moved(by, &q) } else { q }
}
/// What the hands do and what is made of it, for the picture on the page; when.
static LIVE: Mutex<(u64, Pad, Pad)> = Mutex::new((0, Pad { b: [false; 14], a: [0.0; 6] }, Pad { b: [false; 14], a: [0.0; 6] })); static AIMS: [AtomicBool; 2] = [const { AtomicBool::new(false) }; 2];
pub fn live() -> Option<(Pad, Pad)> { LIVE.lock().ok().filter(|l| unsafe { GetTickCount64() } < l.0 + 300).map(|l| (l.1, l.2)) }
pub fn pressed() -> [bool; ALL] { live().map_or([false; ALL], |l| down(&l.0)) }
/// Every reading of the person's controller.
pub fn shape(p: &mut Pad) {
    let s = set(); let q = shaped(&s, p); if let Ok(mut l) = LIVE.lock() { *l = (unsafe { GetTickCount64() }, *p, q); }
    *p = placed(&mut HELD.lock().unwrap(), &s.by, !mouse::pointing(), &q); AIMS[0].store(p.a[0] > 0.3, Relaxed); AIMS[1].store(p.b[8], Relaxed);
}
/// The motors' strength.
/// Not while keyboard and mouse are used: a controller lying beside them would hum on the table.
pub fn buzz() -> f32 { if mouse::NATIVE.load(Relaxed) && controls::keys_last() { 0.0 } else { set().buzz as f32 / 100.0 } }
/// The icon the game's texts show for a button, when something else is pressed for it in play: 0 A 1 B 2 X 3 Y 4 menu 5 view 6 RT 7 LT 8 LB 9 RB (prompts.rs). None: as it is.
pub fn icon(i: usize) -> Option<usize> { let what = *[10, 11, 12, 13, 4, 5, 15, 14, 8, 9].get(i)?; let b = set().by[what] as usize; (b != what).then_some(b) }
// ---- the speed
static TURNS: [AtomicU32; 5] = [const { AtomicU32::new(0) }; 5];
fn factors(s: &Set, aims: bool) -> [f32; 2] { std::array::from_fn(|i| { let k = s.look[i] as f32 / 100.0; let k = if aims { k * (s.look[2] as f32 / 100.0) } else { k }; if s.flip[i] { -k } else { k } }) }
/// v: how fast the stick turns and tilts the view in this step, after the game's sensitivity, curve and top speed, before the pull and the slowdown near a target. The mouse comes later (mouse.rs) and is not touched.
unsafe extern "system" fn turn(v: *mut [f32; 2]) {
    TURNS[0].fetch_add(1, Relaxed); if controls::keys_last() { return } let s = set(); if s.look == FIRST.look && s.flip == FIRST.flip { return }
    let k = factors(&s, AIMS[controls::bumpers() as usize].load(Relaxed)); let was = v.read(); if was == [0.0; 2] { return } *v = [was[0] * k[0], was[1] * k[1]]; for i in 0..2 { TURNS[1 + i].store(was[i].to_bits(), Relaxed); TURNS[3 + i].store((*v)[i].to_bits(), Relaxed); }
}
/// `pad` on the live link.
pub fn report() -> String { let f = |i: usize| f32::from_bits(TURNS[i].load(Relaxed)); format!("{} | asked {} times, last changed turn {:.4} {:.4} -> {:.4} {:.4}", text(&set()).trim().replace('\n', " | "), TURNS[0].load(Relaxed), f(1), f(2), f(3), f(4)) }
/// exe+0x93c657: the turn stands at rsp+0x40, the tilt at rsp+0x44. Nothing jumps into the nine bytes, and what they are followed by is a call, so no other register needs keeping.
pub unsafe fn install() {
    let base = GetModuleHandleW(std::ptr::null()) as usize; let at = base + 0x93c657; let old = *(at as *const [u8; 9]); if old != [0x8b, 0x4d, 0xa0, 0xf3, 0x0f, 0x10, 0x54, 0x3b, 0x38] { return l!("STICK speed: unexpected game code {old:02x?}") }
    let c = mouse::room(base); if c.is_null() { return l!("STICK speed: no room near the game") } let mut b: Vec<u8> = vec![0x48, 0x83, 0xec, 0x20, 0x48, 0x8d, 0x4c, 0x24, 0x60, 0x48, 0xb8]; b.extend((turn as *const () as usize).to_le_bytes()); b.extend([0xff, 0xd0, 0x48, 0x83, 0xc4, 0x20]); b.extend(&old);      // turn(rsp+0x40); then what stood there
    b.push(0xe9); let back = (at + 9) as i64 - (c as i64 + b.len() as i64 + 4); b.extend((back as i32).to_le_bytes()); std::ptr::copy_nonoverlapping(b.as_ptr(), c as *mut u8, b.len()); mouse::fresh(c as usize, b.len());
    let mut j = [0xe9, 0, 0, 0, 0, 0x90, 0x90, 0x90, 0x90]; j[1..5].copy_from_slice(&((c as i64 - (at as i64 + 5)) as i32).to_le_bytes()); let mut o = 0; VirtualProtect(at as P, 9, 0x40, &mut o); *(at as *mut [u8; 9]) = j; VirtualProtect(at as P, 9, o, &mut o); mouse::fresh(at, 9); l!("STICK speed ready");
}
// ---- for the page
const EDGE: usize = 4; pub const LOOK: usize = 6; pub const TRIG: usize = 10; pub const FLIP: usize = 15;
fn stepped(mut s: Set, i: usize, d: i32) -> Set {
    match i { 0..=3 => { let v = &mut s.dead[i]; *v = if *v < 0 { if d > 0 { 0 } else { -1 } } else if *v + 2 * d < 0 { -1 } else { (*v + 2 * d).min(40) }; } 4 | 5 => { let v = &mut s.edge[i - EDGE]; *v = (*v + 2 * d).clamp(0, 40); } 6..=8 => { let v = &mut s.look[i - LOOK]; *v = (*v + 5 * d).clamp(10, 400); }
        9 => s.curve = (s.curve as i32 + d).rem_euclid(CURVES.len() as i32) as usize, 10 | 12 => { let k = i - TRIG; s.trig[k] = (s.trig[k] + 5 * d).clamp(0, (s.trig[k + 1] - 5).min(80)); } 11 | 13 => { let k = i - TRIG; s.trig[k] = (s.trig[k] + 5 * d).clamp(s.trig[k - 1] + 5, 100); }
        14 => s.buzz = (s.buzz + 10 * d).clamp(0, 200), 15 | 16 => s.flip[i - FLIP] ^= true, _ => {} } s
}
pub fn step(i: usize, d: i32) { put(stepped(set(), i, d)); }
pub fn shown(i: usize) -> String {
    let s = set(); match i { 0..=3 => if s.dead[i] < 0 { "Default".into() } else { format!("{} %", s.dead[i]) }, 4 | 5 => format!("{} %", s.edge[i - EDGE]), 6..=8 => format!("x {:.2}", s.look[i - LOOK] as f32 / 100.0), 9 => CURVES[s.curve].into(), 10..=13 => format!("{} %", s.trig[i - TRIG]), 14 => if s.buzz == 0 { "Off".into() } else { format!("{} %", s.buzz) }, _ => if s.flip[i - FLIP] { "on" } else { "off" }.into() }
}
pub fn give(what: usize, button: usize) { let mut s = set(); swap(&mut s.by, what, button); put(s); }
pub fn afresh(buttons: bool) { put(if buttons { Set { by: FIRST.by, ..set() } } else { FIRST }); }
/// What a button does in the game's Default layout, in the order of the page.
pub const DOES: [(&str, usize); ALL] = [("Fire", 15), ("Aim down sights", 14), ("Melee", 9), ("Grenade", 8), ("Jump", 10), ("Crouch, slide", 11), ("Reload, interact", 12), ("Change weapon", 13), ("Sprint", 6), ("Highlight player", 7), ("Ghost, scoreboard", 5), ("Character, menu", 4), ("Emote up", 0), ("Emote down", 1), ("Emote left", 2), ("Emote right", 3)];
/// What is written on it.
pub fn called(b: usize) -> &'static str { let n: [&str; ALL] = if pad::playstation() { ["D-pad up", "D-pad down", "D-pad left", "D-pad right", "Options", "Touch pad, Create", "L3", "R3", "L1", "R1", "Cross", "Circle", "Square", "Triangle", "L2", "R2"] } else { ["D-pad up", "D-pad down", "D-pad left", "D-pad right", "Menu", "View", "LS", "RS", "LB", "RB", "A", "B", "X", "Y", "LT", "RT"] }; n[b.min(ALL - 1)] }
/// The same on an icon in the game's texts (prompts.rs has the shapes).
pub fn sign(b: usize) -> &'static str { let n: [&str; ALL] = if pad::playstation() { ["Up", "Down", "Left", "Right", "@m", "@v", "L3", "R3", "L1", "R1", "@x", "@o", "@s", "@t", "L2", "R2"] } else { ["Up", "Down", "Left", "Right", "Menu", "View", "LS", "RS", "LB", "RB", "!A", "!B", "!X", "!Y", "LT", "RT"] }; n[b.min(ALL - 1)] }
#[cfg(test)] mod tests { use super::*;
    /// Word for word what pages.rs did until 27 Dec 2026.
    fn before(p: &mut Pad, s: [i32; 4]) { for k in 0..2 { let (x, y) = (p.a[2 + 2 * k], p.a[3 + 2 * k]); let (mut x, mut y) = (x, y);
        if s[2 + k] >= 0 { let d = s[2 + k] as f32 / 100.0; if x.abs() < d { x = 0.0; } if y.abs() < d { y = 0.0; } }
        if s[k] >= 0 { let d = s[k] as f32 / 100.0; let r = x.hypot(y); if r <= d.max(0.01) { x = 0.0; y = 0.0; } else { let to = 0.24 + 0.76 * ((r - d) / (1.0 - d)).min(1.0); x *= to / r; y *= to / r; } }
        p.a[2 + 2 * k] = x.clamp(-1.0, 1.0); p.a[3 + 2 * k] = y.clamp(-1.0, 1.0); } }
    fn at(x: f32, y: f32) -> Pad { let mut p = Pad::default(); p.a = [x.abs(), y.abs(), x, y, y, x]; p.b[10] = x > 0.0; p } fn bits(p: &Pad) -> ([u32; 6], [bool; 14]) { (p.a.map(f32::to_bits), p.b) }
    fn whole(s: &Set, p: &Pad) -> Pad { let mut h = Held { play: false, stay: [false; ALL] }; placed(&mut h, &s.by, true, &shaped(s, p)) }
    #[test] fn nothing_changes_at_first() {
        let xb = |v: i32| (v as f32 / 32767.0).max(-1.0); let ps = |v: i32| ((v as f32 - 128.0) / 127.0).clamp(-1.0, 1.0); let mut n = 0u64;
        // the DualSense: every place the stick can report; Xbox: every value along both axes and a fine grid; both triggers go along
        let mut same = |x: f32, y: f32| { let p = at(x, y); assert_eq!(bits(&whole(&FIRST, &p)), bits(&p), "{x} {y}"); let mut q = p; before(&mut q, [-1; 4]); assert_eq!(bits(&q), bits(&p)); n += 1; };
        for x in 0..256 { for y in 0..256 { same(ps(x), ps(y)); same(ps(x), -ps(y)); } } for v in -32768..=32767 { same(xb(v), 0.0); same(0.0, xb(v)); same(xb(v), xb(v)); same(xb(v), xb((-v).min(32767))); } for x in (-32768..=32767).step_by(97) { for y in (-32768..=32767).step_by(97) { same(xb(x), xb(y)); } } println!("{n} places, all the same bits");
        assert_eq!(factors(&FIRST, false).map(f32::to_bits), [1.0f32.to_bits(); 2]); assert_eq!(factors(&FIRST, true).map(f32::to_bits), [1.0f32.to_bits(); 2]); assert_eq!((FIRST.buzz as f32 / 100.0).to_bits(), 1.0f32.to_bits()); assert_eq!(parse(""), FIRST); }
    /// Whoever has chosen dead zones already keeps exactly those.
    #[test] fn old_files_feel_the_same() { for old in ["-1 -1 -1 -1", "8 10 -1 -1", "0 0 0 0", "40 2 6 40", "-1 12 4 -1"] { let s = parse(old); assert_eq!(Set { dead: FIRST.dead, ..s }, FIRST); for x in 0..256 { for y in 0..256 { let f = |v: i32| ((v as f32 - 128.0) / 127.0).clamp(-1.0, 1.0); let p = at(f(x), f(y)); let mut q = p; before(&mut q, s.dead); assert_eq!(bits(&whole(&s, &p)), bits(&q), "{old}: {x} {y}"); } } } }
    #[test] fn the_file_keeps_everything() { let mut s = FIRST; for i in 0..17 { s = stepped(s, i, if i == 11 || i == 13 { -1 } else { 1 }); s = stepped(s, i, if i == 11 || i == 13 { -1 } else if i > 14 { continue } else { 1 }); } swap(&mut s.by, 10, 15); assert_ne!(s, FIRST); assert_eq!(parse(&text(&s)), s); assert_eq!(parse(&text(&s).replace('\n', "\r\n")), s);
        assert_eq!(parse("nonsense\nlook 9999 x\ncurve 77\ntriggers 90 3\nbuttons 1 1 1").by, FIRST.by); let t = parse("triggers 90 3"); assert!(t.trig[0] < t.trig[1]); let old: Vec<i32> = text(&s).split_whitespace().filter_map(|x| x.parse().ok()).take(4).collect(); assert_eq!(old, s.dead); }
    #[test] fn curves_and_edges() { for c in 0..CURVES.len() { let mut was = -1.0; for i in 0..=1000 { let v = bend(c, i as f32 / 1000.0); assert!(v > was && (-1e-6..=1.0 + 1e-6).contains(&v), "{c} {i}"); was = v; } assert!(bend(c, 0.0).abs() < 1e-6 && (bend(c, 1.0) - 1.0).abs() < 1e-6); }
        for c in 0..CURVES.len() { for (dead, edge) in [(-1, 0), (-1, 10), (0, 40), (12, 6), (40, 40)] { let mut was = 0.0; for i in 0..=2000 { let r = i as f32 / 2000.0; let (x, y) = stick(r * 0.6, r * 0.8, dead, -1, edge, c); let q = x.hypot(y); assert!(q >= was - 1e-5 && q <= 1.0001, "{c} {dead} {edge} {r}: {q} after {was}"); if q > 0.0 { assert!((x / q - 0.6).abs() < 1e-3); } was = q; } assert!((was - 1.0).abs() < 1e-3); let (x, _) = stick(1.0 - edge as f32 / 100.0 + 0.001, 0.0, dead, -1, edge, c); assert!((x - 1.0).abs() < 2e-2); } }
        assert_eq!(trigger(0.1, 10, 30), 0.0); assert_eq!(trigger(0.3, 10, 30), 1.0); assert!((trigger(0.2, 10, 30) - 0.5).abs() < 1e-5); }
    #[test] fn speed_and_direction() { let s = Set { look: [150, 80, 50], flip: [false, true], ..FIRST }; assert_eq!(factors(&s, false), [1.5, -0.8]); let k = factors(&s, true); assert!((k[0] - 0.75).abs() < 1e-6 && (k[1] + 0.4).abs() < 1e-6); }
    #[test] fn buttons_trade_places() { let mut by = FIRST.by; swap(&mut by, 10, 15); let mut p = Pad::default(); p.a[1] = 1.0; let q = moved(&by, &p); assert!(q.b[10] && q.a[1] == 0.0); let mut p = Pad::default(); p.b[10] = true; let q = moved(&by, &p); assert!(!q.b[10] && q.a[1] == 1.0);
        for (a, b) in [(3, 7), (14, 2), (15, 15), (0, 10), (8, 14)] { swap(&mut by, a, b); assert_eq!(by[a] as usize, b); let mut v = by; v.sort(); assert_eq!(v, FIRST.by); }
        // RB opens the menu: held on, it turns no page there; let go and pressed again it does
        let mut by = FIRST.by; swap(&mut by, 4, 9); let mut h = Held { play: true, stay: [false; ALL] }; let mut p = Pad::default(); p.b[9] = true; assert!(placed(&mut h, &by, true, &p).b[4]); let q = placed(&mut h, &by, false, &p); assert!(!q.b[4] && !q.b[9]); placed(&mut h, &by, false, &Pad::default()); assert!(placed(&mut h, &by, false, &p).b[9]);
        // what means the same in both goes on
        let mut p = Pad::default(); p.a[1] = 1.0; let mut h = Held { play: false, stay: [false; ALL] }; assert_eq!(placed(&mut h, &by, true, &p).a[1], 1.0); }
}
