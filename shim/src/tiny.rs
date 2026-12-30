// SPDX-License-Identifier: GPL-2.0-or-later
//! Tiny numbers count as zero in the game's threads. A 32-bit float below 1.2e-38 is "denormal". Windows starts every thread (MXCSR 0x1f80) so that such numbers are reckoned with, but the processor's quick 1 / square root takes
//! them for 0 and answers infinity. The game's physics makes the length of a body's spin out of it: for a spin that dies away the length was minus infinity for some seconds, and the body's box became thousands of metres wide.
//! Seen on the Fallen Walker of the patrols after it had killed its target, 30 Dec 2026: exactly while the square of the spin lay between about 1e-37 and 1e-45. With both switches on (results: 0x8000, operands: 0x40) the square is 0 and so is the length.
//! The PS4's threads run with 0x9fc0, which has both (the shadPS4 fork's thread.cpp, as the reference project's notes say); for the Xbox One no source is known, so that part is inferred.
//! It has to be set in the thread itself: after DllMain Windows gives a new thread the mode 0x1f80 again (tried). The game starts its threads only by CreateThread, and uses no fibers and no thread pool; the threads of the shim and of the graphics driver do not come this way and stay as they were.
//! D1_TINY=0: as before.
use super::*;
pub const ZERO: u32 = 0x8040;
pub fn mode() -> u32 { let mut m = 0u32; unsafe { std::arch::asm!("stmxcsr [{}]", in(reg) &mut m, options(nostack)); } m }
/// The mode a game's thread gets: everything else (rounding, which faults are reported) stays.
pub fn wanted(m: u32) -> u32 { m | ZERO }
unsafe fn here() { let m = wanted(mode()); std::arch::asm!("ldmxcsr [{}]", in(reg) &m, options(nostack, readonly)); }
static REAL: AtomicUsize = AtomicUsize::new(0);
type Body = unsafe extern "system" fn(P) -> u32; type Make = unsafe extern "system" fn(P, usize, P, P, u32, *mut u32) -> P;
struct Start { body: Body, with: P }
unsafe extern "system" fn begin(p: P) -> u32 { let Start { body, with } = *Box::from_raw(p as *mut Start); here(); body(with) }
/// The game's CreateThread. Whoever calls it is one of the game's threads too: the first one has no other start of ours.
unsafe extern "system" fn create(a: P, stack: usize, body: P, with: P, flags: u32, id: *mut u32) -> P {
    let real: Make = std::mem::transmute(REAL.load(Relaxed)); here(); if body.is_null() { return real(a, stack, body, with, flags, id) }
    let s = Box::into_raw(Box::new(Start { body: std::mem::transmute::<P, Body>(body), with })); let h = real(a, stack, begin as *const () as P, s as P, flags, id);
    if h.is_null() { let e = GetLastError(); drop(Box::from_raw(s)); SetLastError(e); } h
}
pub unsafe fn install() {
    if env("D1_TINY").is_some_and(|x| x == "0") { return l!("TINY numbers as Windows has them (D1_TINY=0)") }
    hooks::hook_one("kernelx.dll", c"CreateThread", create as *const () as usize, &REAL); l!("TINY numbers {} in the game's threads", if REAL.load(Relaxed) != 0 { "count as zero" } else { "NOT changed: the game's CreateThread was not found" });
}
#[cfg(test)] mod tests { use super::*; use std::arch::x86_64::*; use std::hint::black_box;
    /// The quick length as physics code makes it: x * r * (3 - x * r * r) / 2 with r from the processor's table, and 0 where x is not above 0.
    #[inline(never)] fn length(v: f32) -> f32 { unsafe { let x = _mm_mul_ss(_mm_set_ss(black_box(v)), _mm_set_ss(black_box(v))); let r = _mm_rsqrt_ss(x); let k = _mm_sub_ss(_mm_set_ss(3.0), _mm_mul_ss(_mm_mul_ss(x, r), r));
        let l = _mm_mul_ss(_mm_mul_ss(x, _mm_mul_ss(r, _mm_set_ss(0.5))), k); _mm_cvtss_f32(_mm_and_ps(l, _mm_cmpgt_ss(x, _mm_setzero_ps()))) } }
    const SPINS: [f32; 4] = [1e-19, 1e-20, 1e-21, 1.3e-22];      // squares from 1e-38 down to 1.7e-44
    unsafe extern "system" fn body(p: P) -> u32 { let o = &mut *(p as *mut (u32, [f32; 4], f32)); *o = (mode(), SPINS.map(length), length(0.25)); 77 }
    #[link(name = "kernel32")] extern "system" { fn CreateThread(a: P, s: usize, f: P, p: P, g: u32, i: *mut u32) -> P; fn WaitForSingleObject(h: P, t: u32) -> u32; fn GetExitCodeThread(h: P, c: *mut u32) -> i32; }
    unsafe fn run(make: Make) -> (u32, [f32; 4], f32) { let mut o = (0u32, [1f32; 4], 0f32); let h = make(std::ptr::null_mut(), 0, body as *const () as P, &mut o as *mut _ as P, 0, std::ptr::null_mut()); assert!(!h.is_null()); assert_eq!(WaitForSingleObject(h, 9999), 0); let mut c = 0; GetExitCodeThread(h, &mut c); assert_eq!(c, 77); o }
    #[test] fn a_spin_that_dies_away_has_no_length() { std::thread::spawn(|| unsafe {
        let (m, l, q) = run(CreateThread); assert_eq!(m & ZERO, 0); assert!(l.iter().all(|x| *x == f32::NEG_INFINITY), "without it: {l:?}"); assert!((q - 0.25).abs() < 1e-4);      // the fault itself
        REAL.store(CreateThread as *const () as usize, Relaxed); let (n, l, q) = run(create); assert_eq!(n & 0xffc0, (m | ZERO) & 0xffc0); assert_eq!(l, [0.0; 4]); assert!((q - 0.25).abs() < 1e-4);
        assert_eq!(mode() & ZERO, ZERO);      // whoever started it has it as well
        let (m, _, _) = run(CreateThread); assert_eq!(m & ZERO, 0);      // a thread that is not the game's
    }).join().unwrap(); }
}
