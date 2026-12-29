// SPDX-License-Identifier: GPL-2.0-or-later
//! Where a flat piece of the game's interface goes in a window that is not 16:9 (27 Dec 2026). The picture is stretched to the window's shape when it is shown (view.rs), so the interface is drawn smaller by as much, around the
//! middle. What goes across the whole picture still does, and a band along an edge stays at that edge while its other side keeps step with what stands beside it.
//! Numbers only, so that every edge and shape can be tried without the game: `rustc --test place.rs`.
//! Until now a piece counted as lying at the edge up to 2 points from it: one point further, and its outer side jumped by the whole margin (54 points at 16:10, 240 at 21:9). Pages slide with the cursor. Now nothing jumps: up to HOLD
//! points a piece is still held as if it lay there, from there to END it is let go bit by bit.
use std::sync::atomic::{AtomicU64, Ordering::Relaxed};
pub type Box2 = ([f32; 2], [f32; 2]);
const SIZE: [f32; 2] = [1920.0, 1080.0];
/// How far a page slides: its backdrop in the director is 24 points wider at the sides, 12 above and 15 below, just enough to cover (frame lists of 23 to 26 Dec 2026).
const HOLD: [f32; 2] = [32.0, 16.0]; const END: [f32; 2] = [96.0, 48.0];
/// A line this thin is not drawn out into a band, it goes along with the edge; from THICK on it is a band.
const THIN: f32 = 8.0; const THICK: f32 = 32.0;
fn ramp(v: f32, a: f32, b: f32) -> f32 { ((v - a) / (b - a)).clamp(0.0, 1.0) }
fn mix(a: (f32, f32), b: (f32, f32), w: f32) -> (f32, f32) { if w <= 0.0 { a } else if w >= 1.0 { b } else { (a.0 + (b.0 - a.0) * w, a.1 + (b.1 - a.1) * w) } }
/// Does it go across? How surely (0 to 1), and its place: full size, and what a slide has uncovered moves as the rest of the page does.
fn across(lo: f32, hi: f32, n: usize, k: f32) -> (f32, (f32, f32)) {
    let s = SIZE[n]; if hi - lo < s - 2.0 { return (0.0, (1.0, 0.0)) } let gap = lo.max(0.0) + (hi - s).min(0.0); (1.0 - ramp(gap.abs(), HOLD[n], END[n]), (1.0, (k - 1.0) * gap))
}
/// The place of a band between two edges it may lie at: the part that can be seen goes from here to there.
fn along(lo: f32, hi: f32, n: usize, k: f32) -> (f32, f32) {
    let s = SIZE[n]; let o = s * (1.0 - k) / 2.0; let (a, b) = (lo.max(0.0), hi.min(s)); let (at, to) = (1.0 - ramp(lo, HOLD[n], END[n]), 1.0 - ramp(s - hi, HOLD[n], END[n])); let band = ramp(b - a, THIN, THICK);
    let (x, y) = (k * a + o - o * at + o * to * (1.0 - band), k * b + o + o * to - o * at * (1.0 - band)); if b - a < 1.0 { return (k, o + o * (to - at)) } let m = (y - x) / (b - a); (m, x - m * a)
}
/// k: how much smaller across and down (view::squeeze). x becomes r[0] * x + r[1], y becomes r[2] * y + r[3]. None: a piece whose extent is not known, it stands with the rest.
pub fn place(k: (f32, f32), at: Option<Box2>) -> [f32; 4] {
    let k = [k.0, k.1]; let mid = |n: usize| (k[n], SIZE[n] * (1.0 - k[n]) / 2.0); let Some((lo, hi)) = at else { let (x, y) = (mid(0), mid(1)); return [x.0, x.1, y.0, y.1] };
    let w = [0, 1].map(|n| across(lo[n], hi[n], n, k[n])); let [x, y] = [0, 1].map(|n| { let m = mid(n); let other = w[1 - n].0; let m = if other > 0.0 { mix(m, along(lo[n], hi[n], n, k[n]), other) } else { m }; mix(m, w[n].1, w[n].0) }); [x.0, x.1, y.0, y.1]
}
/// The pictures the console shows in turn. Only into those is the interface drawn; since 27 Dec 2026 the world can be painted at 1920x1080 as well, and must not be made smaller with it.
static SHOWN: [AtomicU64; 8] = [const { AtomicU64::new(0) }; 8]; static NEXT: AtomicU64 = AtomicU64::new(0);
pub fn shown(addr: u64) { if !SHOWN.iter().any(|a| a.load(Relaxed) == addr) { SHOWN[NEXT.fetch_add(1, Relaxed) as usize % 8].store(addr, Relaxed); } }
pub fn is_shown(addr: u64) -> bool { SHOWN.iter().any(|a| a.load(Relaxed) == addr) }
#[cfg(test)] mod tests { use super::*;
    const SHAPES: [f32; 12] = [1.0, 1.25, 4.0 / 3.0, 1.5, 1.6, 1.7, 1.9, 2.0, 64.0 / 27.0, 43.0 / 18.0, 3.56, 4.0]; const WIDE: f32 = 16.0 / 9.0;
    fn k(a: f32) -> (f32, f32) { if a > WIDE { (WIDE / a, 1.0) } else { (1.0, a / WIDE) } }
    fn go(a: f32, p: [f32; 4]) -> [f32; 4] { let r = place(k(a), Some(([p[0], p[1]], [p[2], p[3]]))); [r[0] * p[0] + r[1], r[2] * p[1] + r[3], r[0] * p[2] + r[1], r[2] * p[3] + r[3]] }
    fn mid(a: f32, p: [f32; 4]) -> [f32; 4] { let (x, y) = k(a); std::array::from_fn(|i| if i % 2 == 0 { 960.0 + (p[i] - 960.0) * x } else { 540.0 + (p[i] - 540.0) * y }) }
    fn near(a: [f32; 4], b: [f32; 4], e: f32) -> bool { a.iter().zip(b).all(|(x, y)| (x - y).abs() <= e) }
    /// As it was until 27 Dec 2026.
    fn old(a: f32, p: [f32; 4]) -> [f32; 4] { let (kx, ky) = k(a); let mid = |k: f32, c: f32| (k, c * (1.0 - k)); let (mut x, mut y) = (mid(kx, 960.0), mid(ky, 540.0)); let ([l0, l1], [h0, h1]) = ([p[0], p[1]], [p[2], p[3]]);
        let edge = |lo: f32, hi: f32, size: f32, (k, o): (f32, f32)| { let (a, b) = (lo <= 2.0, hi >= size - 2.0); if a && b { (1.0, 0.0) } else if a { ((k * hi + o) / hi.max(1.0), 0.0) } else if b { let n = (size - (k * lo + o)) / (size - lo).max(1.0); (n, size * (1.0 - n)) } else { (k, o) } };
        if l0 <= 2.0 && h0 >= 1918.0 { x = (1.0, 0.0); y = edge(l1, h1, 1080.0, y); } else if l1 <= 2.0 && h1 >= 1078.0 { y = (1.0, 0.0); x = edge(l0, h0, 1920.0, x); } [x.0 * l0 + x.1, y.0 * l1 + y.1, x.0 * h0 + x.1, y.0 * h1 + y.1] }
    /// Pieces of the game as they lay in its frame lists.
    const SEEN: [[f32; 4]; 24] = [[0.0, 0.0, 1920.0, 1080.0], [-8640.0, -4860.0, 10560.0, 5940.0], [-24.0, -12.0, 1944.0, 1095.0], [0.0, 630.0, 1920.0, 1080.0], [-8640.0, -978.0, 10560.0, 102.0], [-8640.0, 996.0, 10560.0, 2076.0], [0.0, 93.0, 1920.0, 102.0], [-96.0, 216.0, 2016.0, 219.0], [-96.0, 219.0, 2016.0, 931.0],
        [-396.0, 219.0, 2604.0, 931.0], [-96.0, 931.0, 2016.0, 970.0], [-960.0, 106.0, 2880.0, 108.0], [-960.0, 108.0, 2880.0, 936.0], [0.0, 108.0, 1920.0, 936.0], [-960.0, 936.0, 2880.0, 938.0], [-960.0, 938.0, 2880.0, 976.0], [322.0, 732.0, 2242.0, 768.0], [-551.0, 803.0, 1474.0, 805.0], [-1340.0, 187.0, 781.0, 2308.0], [915.0, 169.0, 3036.0, 2290.0],
        [909.0, 489.0, 1011.0, 591.0], [63.0, 42.0, 1857.0, 45.0], [-3000.0, -3000.0, -2862.0, -2862.0], [-2142.0, 57.0, -2064.0, 59.0]];
    #[test] fn nothing_moves_at_16_9() { for p in SEEN { assert!(near(go(WIDE, p), p, 0.01), "{p:?}"); } let mut p = [0.0; 4]; for x in (-200..2100).step_by(37) { for w in [3.0, 330.0, 1920.0, 2112.0] { for y in (-200..1200).step_by(29) { for h in [2.0, 96.0, 1080.0, 1107.0] { p = [x as f32, y as f32, x as f32 + w, y as f32 + h]; assert!(near(go(WIDE, p), p, 0.01), "{p:?}"); } } } } let _ = p; }
    #[test] fn what_was_seen_lies_where_it_lay() { for a in SHAPES { for p in SEEN { assert!(near(go(a, p), old(a, p), 0.6), "{a} {p:?}: {:?}, before {:?}", go(a, p), old(a, p)); } } }
    #[test] fn small_pieces_stand_with_the_rest() { for a in SHAPES { for (w, h) in [(2.0, 2.0), (138.0, 138.0), (330.0, 96.0), (1794.0, 3.0), (1900.0, 40.0), (12.0, 1000.0)] { for x in (-200..2100).step_by(11) { for y in (-200..1200).step_by(13) { let p = [x as f32, y as f32, x as f32 + w, y as f32 + h]; assert!(near(go(a, p), mid(a, p), 0.02), "{a} {p:?}"); } } } } }
    /// Every piece slid through every place: a step of a quarter point never moves a side by more than a few.
    #[test] fn nothing_jumps() { let step = 0.25; for a in SHAPES { let o = (1920.0 * (1.0 - k(a).0) / 2.0).max(1080.0 * (1.0 - k(a).1) / 2.0); let most = step * (2.0 + 2.0 * o / 24.0) + 0.05;
        for (w, h) in [(1920.0, 2.0), (1920.0, 9.0), (1920.0, 20.0), (1920.0, 93.0), (1920.0, 450.0), (1920.0, 1080.0), (2112.0, 712.0), (1968.0, 1107.0), (1968.0, 30.0), (4.0, 1080.0), (300.0, 1080.0), (300.0, 1107.0), (330.0, 96.0)] {
            for down in [false, true] { for rest in [-24.0, 0.0, 5.0, 15.0] { let mut was: Option<[f32; 4]> = None; let (from, to) = if down { (-h - 60.0, 1140.0) } else { (-w - 60.0, 1980.0) }; let n = ((to - from) / step) as usize; for i in 0..n { let v = from + i as f32 * step; let p = if down { [rest, v, rest + w, v + h] } else { [v, rest, v + w, rest + h] }; let q = go(a, p);
                assert!(q.iter().all(|x| x.is_finite()) && q[2] > q[0] && q[3] > q[1], "{a} {p:?} {q:?}");
                // only what can be seen counts: the far side of a piece may lie anywhere outside
                let v = [q[0].clamp(0.0, 1920.0), q[1].clamp(0.0, 1080.0), q[2].clamp(0.0, 1920.0), q[3].clamp(0.0, 1080.0)]; if let Some(b) = was { assert!(near(v, b, most), "{a} {p:?}: {b:?} to {v:?}"); } was = Some(v); } } } } } }
    /// What covers the picture covers the window, and a band at an edge leaves no stripe there, also while the page slides; its inner side stays beside its neighbours.
    #[test] fn no_stripes() { for a in SHAPES { let (kx, ky) = k(a); for s in -12..=12 { let s = s as f32; let q = go(a, [-24.0 + s, -12.0 + s, 1944.0 + s, 1095.0 + s]); assert!(q[0] <= 0.01 && q[1] <= 0.01 && q[2] >= 1919.9 && q[3] >= 1079.9, "{a} {s} {q:?}");
        for h in [40.0, 93.0, 450.0] { let q = go(a, [s, s, 1920.0 + s, h + s]); assert!(q[1] <= (ky * s).max(0.0) + 0.01, "{a} {s} {h} {q:?}"); assert!((q[3] - (540.0 + (h + s - 540.0) * ky)).abs() < 0.02 || h + s - s.max(0.0) < THICK); assert!((q[0] - s.max(0.0) * kx).abs() <= 12.0 && q[2] >= 1920.0 + s.min(0.0) - 0.01, "{a} {s} {q:?}");
            let q = go(a, [s, 1080.0 - h + s, 1920.0 + s, 1080.0 + s]); assert!(q[3] >= 1080.0 + ky * s.min(0.0) - 0.01, "{a} {s} {h} {q:?}"); } } } }
    #[test] fn a_line_stays_a_line() { for a in SHAPES { for y in 0..1078 { let q = go(a, [0.0, y as f32, 1920.0, y as f32 + 2.0]); assert!(q[3] - q[1] < 2.01, "{a} {y} {q:?}"); } } }
    #[test] fn shown_pictures() { assert!(!is_shown(5)); for a in [5, 6, 7, 5, 6, 7] { shown(a); } assert!(is_shown(5) && is_shown(7) && !is_shown(8)); }
}
