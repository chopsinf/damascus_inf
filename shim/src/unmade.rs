// SPDX-License-Identifier: GPL-2.0-or-later
//! On the way out of a map the game was gone: exe+0x82fb26 read address 0 (a test copy on 30 Dec 2026, one second after "cleanup"). While that map was loading, the same thread had been told "D3D UMD: Fatal out-of-memory error!": the
//! console's driver says so whenever its shader compiler answers with an error, however much memory there is. The game then writes down "nothing" for that shader and goes on, and when the map is given back it asks the shader that never was
//! to go. (The name of the thing that was refused stands in the log at once, with the map and what memory is left: `refused`.) Seven kinds of such things, seven places with the same nine bytes. One that was never made is passed over here, and nothing else changes. D1_UNMADE=0: as the game has it. Why the compiler fails is another matter.
use super::*; use std::sync::atomic::{AtomicUsize, Ordering::SeqCst};
const AT: [usize; 7] = [0x821e1a, 0x82f9e3, 0x82fb23, 0x82fc63, 0x82fe03, 0x82ff43, 0x830083]; const WAS: [u8; 9] = [0x48, 0x2b, 0xc8, 0x48, 0x8b, 1, 0xff, 0x50, 0x10];      // sub rcx, rax; mov rax, [rcx]; call [rax+10h]
const EACH: usize = 64; const COUNT: usize = 0xff0; static HERE: AtomicUsize = AtomicUsize::new(0);
/// The piece of code, standing at `p`, for the place `a`; the count at `n`. The call itself stays where it was, so that whoever looks at the stack finds the game there.
fn code(p: usize, a: usize, n: usize) -> Vec<u8> {
    let to = |t: &mut Vec<u8>, a: usize| { let d = a as i64 - (p + t.len() + 4) as i64; t.extend((d as i32).to_le_bytes()); };
    let mut t = vec![0x48, 0x2b, 0xc8, 0x74, 8, 0x48, 0x8b, 1, 0xe9]; to(&mut t, a + 6); t.extend([0xf0, 0xff, 5]); to(&mut t, n); t.push(0xe9); to(&mut t, a + 9); assert!(t.len() <= EACH); t
}
unsafe fn mend(b: usize) -> Option<usize> {
    if AT.iter().any(|a| std::slice::from_raw_parts((b + a) as *const u8, 9) != WAS) { return None } let c = pace::near(b)? as usize;
    for (i, a) in AT.iter().enumerate() {
        let (p, a) = (c + EACH * i, b + a); let t = code(p, a, c + COUNT); std::ptr::copy_nonoverlapping(t.as_ptr(), p as *mut u8, t.len()); let mut j = [0xe9, 0, 0, 0, 0, 0x90]; j[1..5].copy_from_slice(&((p as i64 - (a + 5) as i64) as i32).to_le_bytes());
        let mut o = 0; if VirtualProtect(a as P, 6, 0x40, &mut o) == 0 { return None } std::ptr::copy_nonoverlapping(j.as_ptr(), a as *mut u8, 6); VirtualProtect(a as P, 6, o, &mut o); mouse::fresh(a, 6);
    } Some(c + COUNT)
}
/// The game's functions that have such a thing made: where they go on when the driver comes back, how far above that its number lies on the stack, and what the game itself calls it.
const MAKES: [(usize, usize, &str); 8] = [(0x821ec5, 0x70, "a buffer"), (0x82fa8b, 0x50, "a pixel shader"), (0x82fbcb, 0x50, "a vertex shader"), (0x82fd3e, 0x60, "a geometry shader with stream out"), (0x82fd6d, 0x60, "a geometry shader"), (0x82feab, 0x50, "a compute shader"), (0x82ffeb, 0x50, "a hull shader"), (0x83012b, 0x50, "a domain shader")];
/// Which one it was, from the stack of the thread that asked: what, and its number in the game's files.
fn which(stack: &[usize], b: usize) -> Option<(&'static str, u32)> { stack.iter().enumerate().find_map(|(i, x)| MAKES.iter().find(|m| b + m.0 == *x).and_then(|m| Some((m.2, *stack.get(i + 1 + m.1 / 8)? as u32)))) }
fn line(what: Option<(&str, u32)>, map: &str, state: &str, card: [u64; 2], free: [u64; 2]) -> String {
    let w: String = what.map_or("something".into(), |(k, n)| format!("{k}, number {n:08x},")); let c: String = if card[1] == 0 { "graphics memory not known".into() } else { format!("graphics memory {} of {} MB used", card[0], card[1]) };
    format!("UNMADE: the driver refused {w} on map {}, state {}; {c}; free system memory {} MB, {} MB with the swap file", if map.is_empty() { "none" } else { map }, if state.is_empty() { "start" } else { state }, free[0], free[1])
}
/// The driver has said something: when it is that it could not make a thing, one line for the log and for testers' reports. Forty at most.
#[inline(never)] pub unsafe fn refused(said: &str) {
    if !said.contains("out-of-memory") { return } static N: AtomicU32 = AtomicU32::new(0); if N.fetch_add(1, Relaxed) >= 40 { return }
    #[repr(C)] struct Room { size: u32, load: u32, n: [u64; 7] } extern "system" { fn GlobalMemoryStatusEx(r: *mut Room) -> i32; } let mut m = Room { size: 64, load: 0, n: [0; 7] }; GlobalMemoryStatusEx(&mut m);
    let top: usize; std::arch::asm!("mov {}, qword ptr gs:[8]", out(reg) top, options(nostack, readonly, preserves_flags)); let here = &raw const top as usize & !7; let stack = std::slice::from_raw_parts(here as *const usize, (top.saturating_sub(here) / 8).min(4096));      // its own stack only, as far as it goes
    let s = gamelog::latest(); l!("{}", line(which(stack, tick::base()), &gamelog::WORLD.lock().map(|w| w.clone()).unwrap_or_default(), s.split(' ').next().unwrap_or(""), [even::CARD[0].load(Relaxed), even::CARD[1].load(Relaxed)], [m.n[1] >> 20, m.n[3] >> 20]));
}
fn passed() -> u32 { let a = HERE.load(SeqCst); if a == 0 { 0 } else { unsafe { (*(a as *const AtomicU32)).load(Relaxed) } } }
pub unsafe fn install() {
    if env("D1_UNMADE").as_deref() == Some("0") { l!("UNMADE: left as the game has it"); return }
    let Some(a) = mend(tick::base()) else { l!("UNMADE: other code where shaders are given back"); return }; HERE.store(a, SeqCst); l!("UNMADE: a shader that was never made is not given back either");
    std::thread::spawn(|| { let mut was = 0; loop { std::thread::sleep(std::time::Duration::from_secs(2)); let n = passed(); if n != was { was = n; l!("UNMADE: {n} things passed over so far that were never made; without this the game would have ended here"); } } });
}
#[cfg(test)] mod tests { use super::*;
    /// Needs no game, so GitHub's build runs it: seven functions of our own around the same nine bytes, at the same places.
    #[test] fn never_made_without_the_game() { unsafe {
        static mut WENT: [usize; 4] = [0; 4]; static mut K: usize = 0; unsafe extern "system" fn went(o: usize) -> u32 { WENT[K] = o; K += 1; 0 }
        let b = VirtualAlloc(std::ptr::null_mut(), 0x84_0000, 0x3000, 0x40) as usize; assert!(b != 0); assert!(mend(b).is_none(), "other code is left alone");
        for a in AT { let mut t = vec![0x48u8, 0x83, 0xec, 0x28, 0x48, 0x8b, 0x41, 8]; t.extend(WAS); t.extend([0x48, 0x83, 0xc4, 0x28, 0xc3]); std::ptr::copy_nonoverlapping(t.as_ptr(), (b + a - 8) as *mut u8, t.len()); }      // sub rsp, 28h; mov rax, [rcx+8]; the nine; add rsp, 28h; ret
        let table = [0usize, 0, went as *const () as usize]; let thing = [table.as_ptr() as usize]; let t = thing.as_ptr() as usize; let (mut made, mut never) = ([0usize; 2], [0usize; 2]); let (p, q) = (made.as_mut_ptr(), never.as_mut_ptr()); *p.add(1) = (p as usize).wrapping_sub(t); *q.add(1) = q as usize;
        let run = |a: usize, p: usize| { let f: unsafe extern "system" fn(usize) = std::mem::transmute(b + a - 8); K = 0; f(p); (0..K).map(|i| WENT[i]).collect::<Vec<_>>() };
        for a in AT { assert_eq!(run(a, p as usize), [t]); } let count = mend(b).unwrap(); for a in AT { assert_eq!(run(a, p as usize), [t]); } assert_eq!(*(count as *const u32), 0);
        for a in AT { assert!(run(a, q as usize).is_empty()); } assert_eq!(*(count as *const u32), 7); assert!(mend(b).is_none(), "twice is not possible");
    } }
    #[test] fn the_line_names_what_was_refused() {
        let b = 0x7ff6_0000_0000usize; let mut s = vec![5usize; 40]; s[7] = b + 0x82fbcb; s[8 + 0x50 / 8] = 0xdead_0000_8123_4567; let w = which(&s, b); assert_eq!(w, Some(("a vertex shader", 0x8123_4567))); assert_eq!(which(&s[..10], b), None); assert_eq!(which(&[1, 2], b), None);
        assert_eq!(line(w, "pvp_subway", "activity:in_world", [3000, 5263], [512, 2048]), "UNMADE: the driver refused a vertex shader, number 81234567, on map pvp_subway, state activity:in_world; graphics memory 3000 of 5263 MB used; free system memory 512 MB, 2048 MB with the swap file");
        assert_eq!(line(None, "", "", [0, 0], [1, 2]), "UNMADE: the driver refused something on map none, state start; graphics memory not known; free system memory 1 MB, 2 MB with the swap file");
    }
    static mut GOT: [usize; 8] = [0; 8]; static mut N: usize = 0; unsafe extern "system" fn gone(o: usize) -> u32 { GOT[N] = o; N += 1; 0 }
    /// The game's own seven functions, taken out of its file, with a table made up here. BARE=1: without the repair, which ends the test with a crash.
    #[test] fn a_shader_never_made_is_passed_over() { unsafe {
        let f = std::env::var("D1_EXE").unwrap_or("../run/tiger_release_final.exe".into()); let Ok(d) = std::fs::read(&f) else { eprintln!("NOT RUN: no game file at {f}"); assert!(std::env::var("D1_EXE").is_err()); return };
        let g = |o: usize, n: usize| d[o..o + n].iter().rev().fold(0usize, |a, x| a << 8 | *x as usize); let pe = g(0x3c, 4); let b = VirtualAlloc(std::ptr::null_mut(), g(pe + 24 + 56, 4), 0x3000, 0x40) as usize; assert!(b != 0);
        for i in 0..g(pe + 6, 2) { let s = pe + 24 + g(pe + 20, 2) + 40 * i; let (v, n, o) = (g(s + 12, 4), g(s + 16, 4), g(s + 20, 4)); let n = n.min(d.len().saturating_sub(o)); std::ptr::copy_nonoverlapping(d[o..].as_ptr(), (b + v) as *mut u8, n); }
        let m = VirtualAlloc(std::ptr::null_mut(), 0x4000, 0x3000, 4) as usize; let (row, place, thing, table) = (m + 0x100, |i: usize| m + 0x800 + 0x20 * i, |i: usize| m + 0x1000 + 0x100 * i, m + 0x3000);
        *((b + 0x186d528) as *mut usize) = m; *(m as *mut usize) = row; *((row + 0x10) as *mut usize) = place(0); *((row + 0x30) as *mut u32) = 0x20; *((row + 0x34) as *mut i32) = -1; *((table + 16) as *mut usize) = gone as *const () as usize;
        for i in 0..3 { *(thing(i) as *mut usize) = table; *((place(i) + 8) as *mut usize) = place(i).wrapping_sub(thing(i)); }
        let run = |f: usize| { let f: unsafe extern "system" fn(*mut [usize; 2], u32, u32) -> usize = std::mem::transmute(b + f); let mut o = [0; 2]; N = 0; for i in 0..3 { f(&mut o, 9, i); } (0..N).map(|i| GOT[i]).collect::<Vec<_>>() };
        let all = [0x821da0, 0x82f980, 0x82fac0, 0x82fc00, 0x82fda0, 0x82fee0, 0x830020]; for f in all { assert_eq!(run(f), [thing(0), thing(1), thing(2)], "as the game has it"); }
        let count = if std::env::var("BARE").is_ok() { 0 } else { mend(b).unwrap() }; for f in all { assert_eq!(run(f), [thing(0), thing(1), thing(2)], "mended, all made"); } assert!(count == 0 || *(count as *const u32) == 0);
        *((place(1) + 8) as *mut usize) = place(1); for f in all { assert_eq!(run(f), [thing(0), thing(2)]); } assert_eq!(*(count as *const u32), 7); assert!(mend(b).is_none(), "twice is not possible");
    } }
}
