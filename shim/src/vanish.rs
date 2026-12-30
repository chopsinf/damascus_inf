//! Back to orbit, and the game was gone: exe+0x8c43af read address 0x80 (the user on 30 Dec 2026 on the ordinary way back with his fireteam, and a test copy sent home for standing still; both within 16 ms of "cleanup").
//! A side thread sorts out what a view sees and goes through the view's own list of things (exe+0x8c42b0). Each number of the list names a place in the table at exe+0x15bdd78, and the thing lies where that place points back to.
//! The game knows "no thing" (-1), but leaving gives the things back while such a job may still run, and a place that was given back points to itself: the thing's address comes out as 0. Such a thing is passed over here, as -1 is, and nothing else.
//! At exe+0x8c43a5, where the address has just been worked out. D1_GONE=0: as the game has it.
use super::*; use std::sync::atomic::{AtomicUsize, Ordering::SeqCst};
const AT: usize = 0x8c43a5; const ON: usize = 0x8c43ac; const NEXT: usize = 0x8c43ee;      // sub rax, rdx; mov [rsp+20h], cl | what follows | the loop's end, where -1 goes to
const WAS: [u8; 14] = [0x48, 0x23, 0xd1, 0x0f, 0xb6, 0x0d, 0xec, 0x2c, 0xd3, 0, 0x48, 0x2b, 0xc2, 0x88]; const COUNT: usize = 64;
static HERE: AtomicUsize = AtomicUsize::new(0);
/// The piece of code, standing at `c`, in a game at `b`: the same two orders, and between them a look whether there is a thing.
fn code(c: usize, b: usize) -> Vec<u8> {
    let to = |t: &mut Vec<u8>, a: usize| { let d = a as i64 - (c + t.len() + 4) as i64; t.extend((d as i32).to_le_bytes()); };
    let mut t = vec![0x48, 0x2b, 0xc2, 0x74, 9, 0x88, 0x4c, 0x24, 0x20, 0xe9]; to(&mut t, b + ON); t.extend([0xf0, 0xff, 5]); to(&mut t, c + COUNT); t.push(0xe9); to(&mut t, b + NEXT); assert!(t.len() <= COUNT); t
}
unsafe fn mend(b: usize) -> Option<usize> {
    if std::slice::from_raw_parts((b + AT - 10) as *const u8, 14) != WAS || std::slice::from_raw_parts((b + NEXT) as *const u8, 2) != [0xff, 0xc3] { return None } let c = pace::near(b)? as usize;
    let t = code(c, b); std::ptr::copy_nonoverlapping(t.as_ptr(), c as *mut u8, t.len()); let mut j = [0xe9, 0, 0, 0, 0, 0x90, 0x90]; j[1..5].copy_from_slice(&((c as i64 - (b + AT + 5) as i64) as i32).to_le_bytes());
    let mut o = 0; if VirtualProtect((b + AT) as P, 7, 0x40, &mut o) == 0 { return None } std::ptr::copy_nonoverlapping(j.as_ptr(), (b + AT) as *mut u8, 7); VirtualProtect((b + AT) as P, 7, o, &mut o); mouse::fresh(b + AT, 7); Some(c + COUNT)
}
/// How many things were passed over so far.
fn passed() -> u32 { let a = HERE.load(SeqCst); if a == 0 { 0 } else { unsafe { (*(a as *const AtomicU32)).load(Relaxed) } } }
pub unsafe fn install() {
    if env("D1_GONE").as_deref() == Some("0") { l!("GONE: left as the game has it"); return }
    let Some(a) = mend(tick::base()) else { l!("GONE: other code where a view's things are gone through"); return }; HERE.store(a, SeqCst); l!("GONE: a view passes over things that were given back");
    std::thread::spawn(|| { let mut was = 0; loop { std::thread::sleep(std::time::Duration::from_secs(2)); let n = passed(); if n != was { was = n; l!("GONE: {n} things passed over so far, that were given back while a view was sorted out"); } } });
}
#[cfg(test)] mod tests { use super::*;
    static mut SEEN: [u32; 8] = [0; 8]; static mut N: usize = 0; static mut ROOM: [u64; 2] = [0; 2]; static mut SPOT: usize = 0;
    unsafe extern "system" fn nothing() {} unsafe extern "system" fn room() -> usize { SPOT = &raw const ROOM as usize; &raw const SPOT as usize } unsafe extern "system" fn found(_: usize, what: u32) { SEEN[N] = what; N += 1; }
    /// The game's own function, taken out of the game's file, with a table of five things made up here; the four functions it calls are replaced. BARE=1: without the repair, which ends the test with a crash.
    #[test] fn a_thing_given_back_is_passed_over() { unsafe {
        let f = std::env::var("D1_EXE").unwrap_or("../run/tiger_release_final.exe".into()); let Ok(d) = std::fs::read(&f) else { eprintln!("NOT RUN: no game file at {f}"); assert!(std::env::var("D1_EXE").is_err()); return };
        let g = |o: usize, n: usize| d[o..o + n].iter().rev().fold(0usize, |a, x| a << 8 | *x as usize); let pe = g(0x3c, 4); let b = VirtualAlloc(std::ptr::null_mut(), g(pe + 24 + 56, 4), 0x3000, 0x40) as usize; assert!(b != 0);
        for i in 0..g(pe + 6, 2) { let s = pe + 24 + g(pe + 20, 2) + 40 * i; let (v, n, o) = (g(s + 12, 4), g(s + 16, 4), g(s + 20, 4)); let n = n.min(d.len().saturating_sub(o)); std::ptr::copy_nonoverlapping(d[o..].as_ptr(), (b + v) as *mut u8, n); }
        for (a, to) in [(0x28f990, nothing as *const () as usize), (0x269dd0, room as *const () as usize), (0x8a5e40, found as *const () as usize), (0x805a30, nothing as *const () as usize)] { *((b + a) as *mut [u8; 6]) = [0xff, 0x25, 0, 0, 0, 0]; ((b + a + 6) as *mut usize).write_unaligned(to); }
        let m = VirtualAlloc(std::ptr::null_mut(), 0x4000, 0x3000, 4) as usize; let (table, thing, list, desc, out) = (m, |i: usize| m + 0x1000 + 0x200 * i, m + 0x2000, m + 0x3000, m + 0x3800);
        *((b + 0x15bdd78) as *mut usize) = table; *((b + 0x15bdd80) as *mut u32) = 0x20; *((b + 0x15bdd98) as *mut i32) = -1;
        for i in 0..5 { let s = table + 0x20 * i; *((s + 8) as *mut usize) = s.wrapping_sub(thing(i)); *((thing(i) + 0xc0) as *mut u32) = 100 + i as u32; }
        *((list + 0x188) as *mut u32) = 5; for (i, h) in [0u32, 0x2001, u32::MAX, 3, 4].iter().enumerate() { *((list + 0x18c + 4 * i) as *mut u32) = *h; }
        let f: unsafe extern "system" fn(usize, usize, usize, usize, usize, usize, usize) = std::mem::transmute(b + 0x8c42b0); let run = || { N = 0; f(0, 0, list, out, m + 0x3900, desc, 0); (0..N).map(|i| SEEN[i]).collect::<Vec<_>>() };
        assert_eq!(run(), [100, 101, 103, 104], "as the game has it, everything there");
        let count = if std::env::var("BARE").is_ok() { 0 } else { mend(b).unwrap() }; assert_eq!(run(), [100, 101, 103, 104], "mended, everything there"); assert!(count == 0 || *(count as *const u32) == 0);
        for i in [1, 4] { let s = table + 0x20 * i; *((s + 8) as *mut usize) = s; }      // given back
        assert_eq!(run(), [100, 103]); assert_eq!(*(count as *const u32), 2); assert!(mend(b).is_none(), "twice is not possible");
    } }
}
