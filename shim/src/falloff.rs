// SPDX-License-Identifier: GPL-2.0-or-later
//! Hand cannons of April 2016 in the Crucible. This build (April 2017) weakened them afterwards: their damage falls from nearer on, ends sooner and lower (2.3.0 June 2016, 2.5.0.2 February 2017, 2.6.0 March 2017), and the help in aiming ends sooner.
//! The old numbers are not made up: the package files still hold the earlier versions of the same rows (patch 1, 18 August 2015, update 2.0.0); of the notes from then to April 2016 none names the falloff of hand cannons.
//! damage at a distance = base x (least + (1 - least) x curve(t)), t = the way from start to end of the falloff. The base is another row and stays as it is, so nothing hits harder up close.
//! The game keeps those files in its memory; they are found there by their tag. Every number must be the one we know before a single one is written, and they are put back as soon as this is no Crucible match any more.
//! Not touched, though they differ from 2015 as well: how exactly the first shot goes where it is aimed (better today) and how much ammo is carried (April 2016 gave more).
use super::*; use std::sync::atomic::{AtomicU64, AtomicUsize};
/// The rule by which the server says that this is the Crucible (host.py, only on the Crucible's maps).
const RULE: u32 = april::fnv(b"d1_hands");
/// The table of all hand cannons' stats, and the three kinds of bullets they fire. Sidearms stand in the same table, in rows of their own, and fire others.
const TABLE: u32 = 0x80aa_2d40; const BULLETS: [(u32, usize); 3] = [(0x80a6_a41f, 0x5ef8), (0x80a6_a425, 0x7938), (0x80a7_e3a7, 0x5ef8)];
/// The Salvage probe on every map: the clock beside its mark runs down from this number, whatever the server says. 45 seconds until update 2.4.0 (September 2016), 30 since.
const PROBE: (u32, usize) = (0x80ad_20f0, 0x814);
type Row = (usize, Vec<f32>, Vec<f32>);      // where in the file; today; April 2016
/// By the range stat, 0 to 100 in steps of ten: where the damage begins to fall and where it ends falling; the same for the help in aiming, from the hip and through the sights.
fn table() -> Vec<Row> { let aim = [17.0, 17.5, 18.0, 18.5, 19.0, 19.5, 20.0, 21.0, 22.0, 23.0, 24.0f32];
    (0..11).map(|i| { let k = i as f32; (0x1480 + 0x20 * i, vec![10.0 + 0.5 * k, 35.0], vec![12.75 + 0.75 * k, 60.0]) }).chain((0..11).map(|i| { let k = i as f32; (0x1160 + 0x30 * i, vec![aim[i], 50.0, aim[i] + 5.0, 55.0], vec![17.0 + k, 60.0, 22.0 + k, 60.0]) })).collect() }
/// A bullet's last formula: x^3, x^2, x and 1 of the curve, the t from which on it is 0, the least, the most (four numbers each). The second kind had a rounder curve in 2015.
fn bullet(tag: u32, at: usize) -> Row { let all = |cubic: f32, square: f32, line: f32, knee: f32, least: f32| { let one = |x| [x, 0.0, 0.0, 0.0]; [one(cubic), one(square), one(line), one(1.0), [0.0, knee, 1.0, 1.0], [least; 4], [1.0; 4]].concat() };
    (at + 8, all(0.0, 0.0, -1.5015009641647339, 0.6660000085830688, 0.33333298563957214), if tag == 0x80a6_a425 { all(5.830904006958008, -6.122448921203613, 0.0, 0.699999988079071, 0.5) } else { all(0.0, 0.0, -1.4285709857940674, 0.699999988079071, 0.5) }) }
/// Which way does this file have to be changed? Some(true): it is as `from`; Some(false): it is as `to` already; None: neither, hands off.
fn stands(have: &[Vec<f32>], from: &[&Vec<f32>], to: &[&Vec<f32>]) -> Option<bool> { let same = |w: &[&Vec<f32>]| have.len() == w.len() && have.iter().zip(w).all(|(a, b)| a.len() == b.len() && a.iter().zip(b.iter()).all(|(x, y)| x.to_bits() == y.to_bits() || (*x == 0.0 && *y == 0.0))); if same(to) { Some(false) } else if same(from) { Some(true) } else { None } }
unsafe fn r<T: Copy>(p: usize) -> Option<T> { if p > 0x10000 && scan::readable(p, std::mem::size_of::<T>()) { Some((p as *const T).read_unaligned()) } else { None } }
/// Where the game has a file, by its tag (exe+186D528: 64 bytes for each package: the list at +10, how long an entry is at +30, the mask at +34).
pub unsafe fn file(b: usize, tag: u32) -> Option<usize> { let p = r::<usize>(r::<usize>(b + 0x186_d528)?)? + 64 * (tag >> 13 & 0xffff) as usize; let e = r::<usize>(p + 0x10).filter(|x| *x != 0)? + (tag & 0x1fff) as usize * r::<u32>(p + 0x30)? as usize; Some(e.wrapping_sub(r::<usize>(e + 8)? & r::<i32>(p + 0x34)? as isize as usize)) }
unsafe fn read(a: usize, n: usize) -> Option<Vec<f32>> { if a > 0x10000 && scan::readable(a, 4 * n) { Some((0..n).map(|i| ((a + 4 * i) as *const f32).read_unaligned()).collect()) } else { None } }
/// 0: as the server says; 1: always today's numbers; 2: always April's (`falloff` on the live link, D1_FALLOFF; only for tests).
static FORCE: AtomicU32 = AtomicU32::new(u32::MAX); static SAID: [AtomicU32; 5] = [const { AtomicU32::new(0) }; 5]; static AT: [AtomicUsize; 5] = [const { AtomicUsize::new(0) }; 5]; static NEXT: AtomicU64 = AtomicU64::new(0);
unsafe fn wanted(b: usize) -> bool { let f = FORCE.load(Relaxed); match if f == u32::MAX { let f = env("D1_FALLOFF").and_then(|x| x.parse().ok()).unwrap_or(0); FORCE.store(f, Relaxed); f } else { f } { 1 => false, 2 => true, _ => gamelog::latest().starts_with("activity:in_world") && april::rule(b, RULE) == Some(1) } }
/// Once in a while, from the world's own steps: every file has the numbers that belong here. Also in orbit and everywhere else, so that they go back after a match however it ended, and a file that was loaded again in the meantime is seen.
pub unsafe fn step() {
    let t = GetTickCount64(); if t < NEXT.load(Relaxed) { return } NEXT.store(t + 250, Relaxed); let b = GetModuleHandleW(std::ptr::null()) as usize; let april = wanted(b);
    static FILES: std::sync::OnceLock<Vec<(u32, Vec<Row>)>> = std::sync::OnceLock::new(); let files = FILES.get_or_init(|| std::iter::once((TABLE, table())).chain(BULLETS.iter().map(|&(t, at)| (t, vec![bullet(t, at)]))).chain([(PROBE.0, vec![(PROBE.1, vec![30.0], vec![45.0])])]).collect());
    for (i, (tag, rows)) in files.iter().enumerate() {
        let said = |n: u32, w: &str| if SAID[i].swap(n, Relaxed) != n { l!("FALLOFF {tag:08x}: {w}"); };
        let Some(a) = file(b, *tag) else { continue }; let Some(have) = rows.iter().map(|x| read(a + x.0, x.1.len())).collect::<Option<Vec<_>>>() else { said(3, "not in memory"); continue };
        let (now, then): (Vec<_>, Vec<_>) = rows.iter().map(|x| (&x.1, &x.2)).unzip(); let (from, to) = if april { (now, then) } else { (then, now) };
        match stands(&have, &from, &to) { None => said(4, "not the numbers we know, left alone"), Some(false) => { AT[i].store(a, Relaxed); said(if april { 2 } else { 1 }, if april { "as in April 2016" } else { "as in this build" }); }
            Some(true) => { let mut ok = true; for (x, v) in rows.iter().zip(&to) { let (p, n) = (a + x.0, 4 * v.len()); let mut o = 0; if VirtualProtect(p as P, n, 4, &mut o) == 0 { ok = false; break } for (k, y) in v.iter().enumerate() { ((p + 4 * k) as *mut f32).write_unaligned(*y); } VirtualProtect(p as P, n, o, &mut o); }
                AT[i].store(a, Relaxed); if ok { said(if april { 2 } else { 1 }, if april { "as in April 2016" } else { "as in this build" }) } else { said(5, "cannot be written") } } }
    } }
/// `falloff [0|1|2]`: what stands where (0 nothing seen, 1 today's, 2 April's, 3 not loaded, 4 unknown numbers, 5 not writable).
pub unsafe fn told(set: Option<u32>) -> String { if let Some(f) = set { FORCE.store(f, Relaxed); NEXT.store(0, Relaxed); } let b = GetModuleHandleW(std::ptr::null()) as usize; format!("rule {:?} want {} {}", april::rule(b, RULE), wanted(b), (0..5).map(|i| format!("{}@{:x}", SAID[i].load(Relaxed), AT[i].load(Relaxed))).collect::<Vec<_>>().join(" ")) }
#[cfg(test)] mod tests { use super::*;
    fn at(least: f32, line: f32, knee: f32, start: f32, end: f32, d: f32) -> f32 { let t = ((d - start) / (end - start)).clamp(0.0, 1.0); least + (1.0 - least) * if t < knee { 1.0 + line * t } else { 0.0 } }
    #[test] fn only_known_numbers_are_changed() { let (a, b, c) = (vec![1.0f32, 0.0], vec![2.0f32, 0.0], vec![1.0f32, 3.0]); assert_eq!([stands(&[a.clone()], &[&a], &[&b]), stands(&[b.clone()], &[&a], &[&b]), stands(&[c], &[&a], &[&b]), stands(&[], &[&a], &[&b])], [Some(true), Some(false), None, None]); }
    #[test] fn nothing_gets_weaker_and_nothing_stronger_up_close() { for (o, now, then) in table().iter().filter(|x| x.0 >= 0x1480) { assert!(then[0] > now[0] && then[1] > now[1], "{o:x}"); for d in 0..80 { let d = d as f32; let (x, y) = (at(0.333333, -1.5015, 0.666, now[0], now[1], d), at(0.5, -1.428571, 0.7, then[0], then[1], d)); assert!(y >= x - 1e-4 && y <= 1.0, "{d} m: {x} {y}"); if d <= now[0] { assert_eq!((x, y), (1.0, 1.0)); } } } }
    #[test] fn the_rows_do_not_overlap() { let mut v: Vec<(usize, usize)> = table().iter().map(|x| (x.0, x.0 + 4 * x.1.len())).collect(); v.sort(); assert_eq!(v.len(), 22); assert!(v.windows(2).all(|w| w[0].1 <= w[1].0)); assert_eq!(bullet(0x80a6_a41f, 0x5ef8).1.len(), 28); }
}
