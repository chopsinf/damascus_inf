// SPDX-License-Identifier: GPL-2.0-or-later
//! THE GAME'S MESSAGES OVER OUR PAGES ("PLAYER LEFT .. has left your Fireteam."). They come in a bar of their own along the lower edge, over the hints: a red line and a dark field are wiped in from the left to the right, then the words
//! come, and in the end all of it fades together. Our pages cover the hints of the game's page under them, and hid the middle of such a message with them (the user, 31 Dec 2026). So where the bar is in this very picture nothing of ours is, as
//! far as it has come and as strongly as it is there, and the hints never come out from under it. (On the console they shine through a bar at its nine tenths too: the PS4 recording deIgPJIzE9E at 7:22.)
//! It is read from the game's own draws, not from its state (exe+0x2871fb0: two places at +0x6918, 0x18 apart; one shows while the token at +8 of what is there has a count above 1, as exe+0x97b380 looks): that belongs to a thread which
//! is a picture or two ahead, and does not know how far the bar has come.
use super::*;
/// A piece of the bar in one picture, from the left edge to `edge`: `part` of its full strength. When one message follows another there are two of each for a moment.
#[derive(Clone, Copy, PartialEq, Debug)] struct Bar { top: f32, end: f32, edge: f32, part: f32 }
static DRAWN: Mutex<(u64, Vec<Bar>)> = Mutex::new((0, Vec::new()));
/// Is this one of its two sheets? As measured in 0.1.49: the line from -162, 981 to 1998, 987 in (150, 48, 48), the field from -162, 987 to 1998, 1437 in (35, 35, 35) at nine tenths. The interface's own bar, from 996, is another colour and much wider.
fn is(lo: [f32; 2], hi: [f32; 2], ink: impl FnOnce() -> Option<Vec<f32>>) -> Option<Bar> {
    let near = |a: f32, b: f32| (a - b).abs() < 1.5; if !near(lo[0], -162.0) { return None } let line = near(lo[1], 981.0) && near(hi[1], 987.0); if !line && !(near(lo[1], 987.0) && near(hi[1], 1437.0)) || hi[0] <= 0.0 { return None }
    let ink = ink()?; let (c, full) = if line { ([150.0, 48.0, 48.0], 1.0) } else { ([35.0; 3], 0.9) }; if ink.len() < 4 || (0..3).any(|i| (ink[i] * 255.0 - c[i]).abs() > 2.0) { return None }
    Some(Bar { top: lo[1], end: if line { hi[1] } else { f32::MAX }, edge: if hi[0] >= 1919.0 { f32::MAX } else { hi[0] }, part: (ink[3] / full).clamp(0.0, 1.0) })
}
/// Every flat draw of the interface passes here. Asked once a picture: does anything of ours lie on it?
pub unsafe fn look(r: &pm4::Regs, d: &pm4::Draw) {
    static ON: (AtomicU64, AtomicBool) = (AtomicU64::new(0), AtomicBool::new(false)); let f = pm4::pictures(); if ON.0.swap(f, Relaxed) != f { ON.1.store(visible(), Relaxed); } if !ON.1.load(Relaxed) { return }
    let Some((lo, hi)) = extent(r, d) else { return }; let Some(b) = is(lo, hi, || flat(r).map(|x| x.3)) else { return }; if let Ok(mut s) = DRAWN.lock() { if s.0 != f { s.0 = f; s.1.clear(); } s.1.push(b); }
}
/// Our pieces, in points of a picture k times 1920 wide, without what lies on a message. The picture is finished and counted by now.
pub fn over(l: Vec<([f32; 4], f32)>, k: f32) -> Vec<([f32; 4], f32)> { let Ok(s) = DRAWN.lock() else { return l }; if s.0 + 1 < pm4::pictures() { return l } s.1.iter().fold(l, |l, b| without(l, k, b)) }
fn without(l: Vec<([f32; 4], f32)>, k: f32, b: &Bar) -> Vec<([f32; 4], f32)> {
    let to = |v: f32| if v == f32::MAX { v } else { (v * k).round() }; let (top, end, edge) = (to(b.top), to(b.end), to(if b.edge == f32::MAX { b.edge } else { b.edge - 8.0 } /* so exactly the picture agrees with the numbers of the draw */)); let mut o = Vec::with_capacity(l.len() + 4);
    // while it fades the hints would be lighter for a moment than under the whole bar: ours is back a little sooner than the bar has gone
    let left = 1.0 - b.part.powi(3);
    for ([x, y, w, h], a) in l { let (x1, y1) = (x + w, y + h); if y1 <= top || y >= end || x >= edge { o.push(([x, y, w, h], a)); continue } let (t, e, z) = (y.max(top), x1.min(edge), y1.min(end));
        if t > y { o.push(([x, y, w, t - y], a)); } if z < y1 { o.push(([x, z, w, y1 - z], a)); } if e < x1 { o.push(([e, t, x1 - e, z - t], a)); } if left > 0.0 { o.push(([x, t, e - x, z - t], a * left)); } } o
}
#[cfg(test)] mod tests { use super::*;
    const LINE: [f32; 3] = [0.5882353, 0.1882353, 0.1882353]; const FIELD: [f32; 3] = [0.13725491; 3];
    fn sheet(line: bool, edge: f32, a: f32) -> Option<Bar> { let (y, c) = if line { ([981.0, 987.0], LINE) } else { ([987.0, 1437.0], FIELD) }; is([-162.0, y[0]], [edge, y[1]], || Some(vec![c[0], c[1], c[2], a])) }
    /// How much of the game is hidden at a point.
    fn at(l: &[([f32; 4], f32)], x: f32, y: f32) -> f32 { l.iter().filter(|(r, _)| (r[0]..r[0] + r[2]).contains(&x) && (r[1]..r[1] + r[3]).contains(&y)).map(|p| p.1).sum() }
    /// A page of ours in the menu with the Enclave's name, and one over the whole picture from orbit.
    fn pages(k: f32) -> [Vec<([f32; 4], f32)>; 2] { [vec![([1360.0, 996.0, 308.0, 60.0], 1.0), ([150.0, 996.0, 370.0, 60.0], 1.0), ([0.0, 144.0, 1920.0, 852.0], 1.0)], vec![([0.0, -9000.0, 1920.0, 18000.0], 1.0)]].map(|p| p.into_iter().map(|(r, a)| (r.map(|v: f32| v * k), a)).collect()) }
    fn on(p: &[([f32; 4], f32)], k: f32, bars: &[Option<Bar>]) -> Vec<([f32; 4], f32)> { bars.iter().flatten().fold(p.to_vec(), |l, b| without(l, k, b)) }
    #[test] fn the_bar_and_nothing_else() { assert!(sheet(true, 647.0, 1.0).is_some()); assert_eq!(sheet(false, -162.0, 0.9), None, "it has not begun"); assert_eq!(sheet(false, 1363.0, 0.9).unwrap().edge, 1363.0); assert_eq!(sheet(false, 1998.0, 0.72).map(|b| (b.edge, (b.part * 100.0).round())), Some((f32::MAX, 80.0)));
        assert_eq!(is([-8640.0, 996.0], [10560.0, 2076.0], || panic!("told by its place")), None, "the interface's own bar"); assert_eq!(is([-162.0, 987.0], [1998.0, 1437.0], || Some(vec![0.0, 0.0, 0.0, 0.9])), None); }
    #[test] fn a_message_is_whole_and_the_hints_stay_hidden() {
        for k in [1.0f32, 1280.0 / 1920.0, 2.0] { for p in pages(k) { let see = |bars: &[Option<Bar>], x: f32, y: f32| at(&on(&p, k, bars), x * k, y * k); let full = [sheet(true, 1998.0, 1.0), sheet(false, 1998.0, 0.9)];
            for x in [10.0, 200.0, 1000.0, 1364.0, 1500.0, 1660.0, 1900.0] { for y in [983.0, 990.0, 1000.0, 1050.0] { assert_eq!(see(&full, x, y), 0.0, "{x} {y}"); } assert_eq!(see(&full, x, 970.0), 1.0, "the page above it is whole"); assert_eq!(see(&[], x, 970.0), 1.0); }
            // on its way in, the line ahead of the field: ours is there still where it has not come to
            let comes = [sheet(true, 1889.0, 1.0), sheet(false, 1550.0, 0.9)]; for (x, y, q) in [(1800.0, 983.0, 0.0), (1900.0, 983.0, 1.0), (1500.0, 1020.0, 0.0), (1560.0, 1020.0, 1.0), (1660.0, 1020.0, 1.0)] { assert_eq!(see(&comes, x, y), q, "{x} {y}"); }
            // going, and the next one coming over it: never much more of the hints than under the whole bar, which lets a tenth through
            for i in 0..=100 { let part = i as f32 / 100.0; let goes = [sheet(false, 1998.0, 0.9 * part)]; let ours = see(&goes, 1500.0, 1020.0); assert!((1.0 - ours) * (1.0 - 0.9 * part) < 0.15, "{part}"); if i == 0 { assert_eq!(ours, 1.0); }
                let two = [goes[0], sheet(false, 1400.0, 0.9)]; assert_eq!(see(&two, 1380.0, 1020.0), 0.0, "the new one is whole"); assert_eq!(see(&two, 1500.0, 1020.0), ours); }
            assert!(on(&p, k, &full).iter().chain(&on(&p, k, &comes)).all(|(r, _)| r[2] > 0.0 && r[3] > 0.0)); } } }
}
