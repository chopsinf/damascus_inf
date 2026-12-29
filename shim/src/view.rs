// SPDX-License-Identifier: GPL-2.0-or-later
//! Field of view and the shape of the picture (25 Dec 2026).
//! Field of view: the camera's director (exe+0x9210xx) takes the game's own (77 degrees across at 16:9) or, with a gun in hand, the gun's, which is smaller while aiming. Right after that choice, exe+0x9211a4, ours is put in:
//! the same enlargement as before, seen from the wider view. The place was found with Project Tiger's d1mouse.c (their 0x8F0300 on the PS4 build); the code is our own.
//! Shape: exe+0x81bcc0 tells the shape of a view. For whole-screen views it now tells the window's; the game itself then keeps the height and shows more at the sides (exe+0x921df0). The surfaces stay 1920x1080, only stretched when shown
//! (vk.rs present), so the game's flat interface is drawn narrower by as much (`squeeze`) and comes out in its own shape, in the middle.
use super::*;
pub const WIDE: f32 = 16.0 / 9.0;
/// Degrees across at 16:9, 0: the game's own. And the window's shape times 10000, 0: 16:9.
pub static FOV: AtomicU32 = AtomicU32::new(0); static SHAPE: AtomicU32 = AtomicU32::new(0);
/// A test's shape instead of the window's (`shape 2.37` on the live link).
pub static TRY: AtomicU32 = AtomicU32::new(0);
pub const FOVS: [u32; 11] = [70, 0, 80, 85, 90, 95, 100, 105, 110, 115, 120];
pub fn shape() -> f32 { match SHAPE.load(Relaxed) { 0 => WIDE, x => x as f32 / 10000.0 } }
/// The renderer says how large the window is, and whether the picture is to fill it in its own shape.
pub fn window(w: u32, h: u32, natural: bool) { let t = TRY.load(Relaxed); let a = if t != 0 { t as f32 / 10000.0 } else if natural && h > 0 && (1.0..=4.0).contains(&(w as f32 / h as f32)) { w as f32 / h as f32 } else { WIDE /* beyond that window::fit keeps 16:9 with bars */ }; let n = if (a - WIDE).abs() < 0.01 { 0 } else { (a * 10000.0) as u32 }; if SHAPE.swap(n, Relaxed) != n { let k = MARKS.load(Relaxed); if k != 0 { let (x, y) = squeeze(); unsafe { *(k as *mut [f32; 10]) = [1.0 / x, 1.0 / y, 1.0, 1.0, x, y, 1.0, 1.0, shape(), shape().min(WIDE)]; } } l!("VIEW shape {:.3}", shape()); } }
/// How much narrower and lower flat things are drawn, so that they keep their shape when the picture is stretched.
pub fn squeeze() -> (f32, f32) { let a = shape(); if a > WIDE { (WIDE / a, 1.0) } else { (1.0, a / WIDE) } }
/// The angle of the view in hundredths of the game's own: 100 from the hip, less through a sight (live link: zoom).
pub static ZOOM: AtomicU32 = AtomicU32::new(100);
/// Only one's own view in a match gets the chosen angle: orbit, the flight over the map and the line-up of the teams are framed for theirs (25 Dec 2026: at 110 the ship shrank and the planet slid away).
/// Seen in the running game: one's own view has the game's own angle, or, through a gun's sight, another one while the game takes aim; the others have angles of their own (44 to 71) and nobody aims. Whether it is a match is asked once a frame.
fn playing() -> bool { static WHEN: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(u64::MAX); static IS: AtomicU32 = AtomicU32::new(0); let f = kmd::frames(); if WHEN.swap(f, Relaxed) != f { IS.store(gamelog::latest().starts_with("activity:in_world") as u32, Relaxed); } IS.load(Relaxed) != 0 }
unsafe extern "system" fn seen(cam: usize) -> u32 {
    let was = *((cam + 0x794) as *const f32); if !was.is_finite() || !(0.02..2.7).contains(&was) { return was.to_bits() }
    let b = GetModuleHandleW(std::ptr::null()) as usize; let own: unsafe extern "system" fn() -> f32 = std::mem::transmute(b + 0x549dc0); let own = own(); let want = FOV.load(Relaxed); let half = |x: f32| (x / 2.0).tan();
    if playing() && own > 0.1 { ZOOM.store((was / own * 100.0) as u32, Relaxed); }
    let mut t = half(was); if want != 0 && own > 0.1 && playing() && ((was - own).abs() < 0.004 || mouse::steering()) { t *= half((want as f32).to_radians()) / half(own); }
    let a = shape(); if a < WIDE { t *= WIDE / a; }                                               // a taller window: as much at the sides as before, more above and below
    (2.0 * t.atan()).clamp(0.02, 2.6).to_bits()
}
static MARKS: AtomicUsize = AtomicUsize::new(0);
static OLD: AtomicUsize = AtomicUsize::new(0);
unsafe extern "system" fn aspect(view: usize) -> f32 { let f: unsafe extern "system" fn(usize) -> f32 = std::mem::transmute(OLD.load(Relaxed)); let a = f(view); { static SEEN: std::sync::Mutex<Vec<u32>> = std::sync::Mutex::new(Vec::new()); let mut s = SEEN.lock().unwrap(); let k = (a * 1000.0) as u32; if s.len() < 24 && !s.contains(&k) { s.push(k); l!("VIEW a view of shape {a:.3}"); } } if (a - WIDE).abs() < 0.02 { shape() } else { a } }
pub unsafe fn install() {
    let b = GetModuleHandleW(std::ptr::null()) as usize; let (at, sh) = (b + 0x9211a4, b + 0x81bcc0); let Some(c) = pace::near(b) else { return }; let c = c as usize;
    if *(at as *const [u8; 6]) != [0x8b, 0x87, 0x94, 0x07, 0, 0] || *(sh as *const [u8; 11]) != [0x48, 0x83, 0xec, 0x68, 0x0f, 0x28, 0x81, 0xe0, 0, 0, 0] { return l!("VIEW: unexpected game code, field of view and shape stay") }
    let mut t: Vec<u8> = vec![0x48, 0x89, 0xf9, 0x48, 0xb8]; t.extend((seen as *const () as usize).to_le_bytes()); t.extend([0xff, 0xe0]); std::ptr::copy_nonoverlapping(t.as_ptr(), c as *mut u8, t.len());      // mov rcx, rdi; jump to `seen`, which returns behind our call
    let g = c + 0x40; std::ptr::copy_nonoverlapping(sh as *const u8, g as *mut u8, 11); let mut j: Vec<u8> = vec![0xff, 0x25, 0, 0, 0, 0]; j.extend((sh + 11).to_le_bytes()); std::ptr::copy_nonoverlapping(j.as_ptr(), (g + 11) as *mut u8, j.len()); OLD.store(g, Relaxed);
    let h = c + 0x80; let mut j: Vec<u8> = vec![0xff, 0x25, 0, 0, 0, 0]; j.extend((aspect as *const () as usize).to_le_bytes()); std::ptr::copy_nonoverlapping(j.as_ptr(), h as *mut u8, j.len());
    let put = |a: usize, op: u8, to: usize, n: usize| { let mut o = 0; let mut x = vec![0x90u8; n]; x[0] = op; x[1..5].copy_from_slice(&((to as i64 - (a as i64 + 5)) as i32).to_le_bytes()); VirtualProtect(a as P, n, 0x40, &mut o); std::ptr::copy_nonoverlapping(x.as_ptr(), a as *mut u8, n); VirtualProtect(a as P, n, o, &mut o); };
    // Names above heads and other marks: exe+0x9001e0 lays a point of the world on the picture (-1 to 1), and the caller puts the mark there on the interface. That comes out narrower, so the point moves outwards by as much;
    // exe+0x9003e0 goes the other way. Both: our piece, which runs the first instructions of the original and jumps behind them.
    let k = c + 0x200; *(k as *mut [f32; 10]) = [1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, WIDE, WIDE]; let far = |to: usize| { let mut j: Vec<u8> = vec![0xff, 0x25, 0, 0, 0, 0]; j.extend(to.to_le_bytes()); j }; let copy = |v: &[u8], to: usize| std::ptr::copy_nonoverlapping(v.as_ptr(), to as *mut u8, v.len()); let rel = |from: usize, to: usize| ((to as i64 - from as i64) as i32).to_le_bytes();
    let (out, back) = (b + 0x9001e0, b + 0x9003e0);
    if *(out as *const [u8; 13]) == [0x48, 0x83, 0xec, 0x28, 0x41, 0x0f, 0x28, 0x28, 0x0f, 0x29, 0x74, 0x24, 0x10] && *(back as *const [u8; 11]) == [0x48, 0x8b, 0xc4, 0x48, 0x89, 0x58, 0x08, 0x48, 0x89, 0x70, 0x10] {
        let (o, r) = (c + 0xc0, c + 0x100); copy(&*(out as *const [u8; 13]), o); copy(&far(out + 13), o + 13); copy(&*(back as *const [u8; 11]), r); copy(&far(back + 11), r + 11);
        let p = c + 0x140; let mut s: Vec<u8> = vec![0x48, 0x83, 0xec, 0x28, 0xe8]; s.extend(rel(p + 9, o)); s.extend([0x0f, 0x28, 0x00, 0x0f, 0x59, 0x05]); s.extend(rel(p + 19, k)); s.extend([0x0f, 0x29, 0x00, 0x48, 0x83, 0xc4, 0x28, 0xc3]); copy(&s, p);      // call; [rax] *= k; return
        let q = c + 0x180; let mut s: Vec<u8> = vec![0x48, 0x83, 0xec, 0x48, 0x41, 0x0f, 0x28, 0x00, 0x0f, 0x59, 0x05]; s.extend(rel(q + 15, k + 16)); s.extend([0x4c, 0x8d, 0x44, 0x24, 0x30, 0x41, 0x0f, 0x29, 0x00, 0xe8]); s.extend(rel(q + 29, r)); s.extend([0x48, 0x83, 0xc4, 0x48, 0xc3]); copy(&s, q);      // r8 = a copy of [r8] * k; call; return
        // The character in the menus has a camera of its own (exe+0x973560), which works its shape out of the picture's points: it gets ours.
        let menu = b + 0x97377c; if *(menu as *const [u8; 5]) == [0xe8, 0xdf, 0xed, 0xff, 0xff] { let m = c + 0x1c0; let mut s: Vec<u8> = vec![0xf3, 0x0f, 0x10, 0x0d]; s.extend(rel(m + 8, k + 32)); s.extend(far(b + 0x972560)); copy(&s, m); put(menu, 0xe8, m, 5);
            // It frames its character by the width, too large in a wide window: the angle is worked out as at 16:9 there.
            let a = b + 0x97275b; if *(a as *const [u8; 12]) == [0xf3, 0x0f, 0x5e, 0xc6, 0xf3, 0x0f, 0x59, 0x05, 0x31, 0x43, 0x85, 0x00] { let m = c + 0x260; let mut s: Vec<u8> = vec![0xf3, 0x0f, 0x5e, 0x05]; s.extend(rel(m + 8, k + 36)); s.extend([0xf3, 0x0f, 0x59, 0x05]); s.extend(rel(m + 16, b + 0x11c6a98)); s.push(0xc3); copy(&s, m); put(a, 0xe8, m, 12); } } else { l!("VIEW: unexpected code at the menu's camera") }
        put(out, 0xe9, p, 13); put(back, 0xe9, q, 11); MARKS.store(k, Relaxed);
    } else { l!("VIEW: unexpected code at the marks") }
    put(at, 0xe8, c, 6); put(sh, 0xe9, h, 11); l!("VIEW ready");
}
