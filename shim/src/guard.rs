// SPDX-License-Identifier: GPL-2.0-or-later
//! exe+0xbe8ff0 updates an object that a job has on its list. When the object went away in the same moment, the look-up gives nothing, and the game reads through it (the second PC, 25 Dec 2026, joining a match under way, at the
//! first spawn). The functions next to it (exe+0xbe8eb0) leave out an object that is gone; so does this one now.
use super::*;
static GONE: std::sync::atomic::AtomicU32 = std::sync::atomic::AtomicU32::new(0); static TOLD: std::sync::atomic::AtomicU32 = std::sync::atomic::AtomicU32::new(0);
pub unsafe fn install() {
    let base = GetModuleHandleW(std::ptr::null()) as usize; let at = base + 0xbe9034; let old = *(at as *const [u8; 8]); if old != [0x0f, 0xb6, 0x4f, 0x01, 0x0f, 0xb6, 0x40, 0x01] { return l!("GUARD: unexpected game code {old:02x?}") } let c = mouse::room(base); if c.is_null() { return l!("GUARD: no room near the game") }
    let mut b: Vec<u8> = vec![0x48, 0x85, 0xc0, 0x74, 13]; b.extend(old); let jump = |b: &mut Vec<u8>, to: usize| { b.push(0xe9); let d = to as i64 - (c as i64 + b.len() as i64 + 4); b.extend((d as i32).to_le_bytes()); }; jump(&mut b, at + 8);      // test rax, rax; jz gone; what stood there; back
    b.extend([0x49, 0xbb]); b.extend((&GONE as *const _ as usize).to_le_bytes()); b.extend([0xf0, 0x41, 0xff, 0x03]); jump(&mut b, base + 0xbe9075);                              // gone: count it, and to the function's end
    std::ptr::copy_nonoverlapping(b.as_ptr(), c as *mut u8, b.len()); let mut j = [0xe9, 0, 0, 0, 0, 0x90, 0x90, 0x90]; j[1..5].copy_from_slice(&((c as i64 - (at as i64 + 5)) as i32).to_le_bytes());
    let mut o = 0; VirtualProtect(at as P, 8, 0x40, &mut o); *(at as *mut [u8; 8]) = j; VirtualProtect(at as P, 8, o, &mut o); mouse::fresh(at, 8); l!("GUARD ready"); quiet();
}
/// Once a frame.
pub fn tell() { let n = GONE.load(Relaxed); if TOLD.swap(n, Relaxed) != n { l!("GUARD: {n} updates for objects that were gone, left out (each would have ended the game)"); } }

/// The green plus on every item and UPGRADE in orbit: the game remembers per slot up to which experience the player has looked at things, and ours come with all of it at once, so everything stayed "new" for ever.
/// All three hints (exe+6b40ba orbit, ab62f0, baa2b0 the item's square) go through one list of what is new; "is there an entry?" (exe+757f40) says no. Experience and the choice of perks are not touched. D1_HINTS=1 leaves them.
unsafe fn quiet() {
    if env("D1_HINTS").is_some() { return } let at = GetModuleHandleW(std::ptr::null()) as usize + 0x757f40; if *(at as *const [u8; 5]) != [0x48, 0x83, 0x79, 0x10, 0x00] { l!("HINTS not where expected: left alone"); return }
    let mut o = 0; if VirtualProtect(at as P, 3, 0x40, &mut o) == 0 { return } *(at as *mut [u8; 3]) = [0x31, 0xc0, 0xc3]; VirtualProtect(at as P, 3, o, &mut o); mouse::fresh(at, 3); l!("HINTS about upgrades are off");
}
