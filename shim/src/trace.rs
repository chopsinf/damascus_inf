// SPDX-License-Identifier: GPL-2.0-or-later
//! D1_TRACE=730e20,731044:20 logs the registers each time the game reaches those addresses (hex, relative to the exe; default 12 times each).
//! A breakpoint byte is written in memory; on a hit it is lifted for one step and put back.
use super::*;
struct Bp { a: usize, old: u8, left: u32, last: Option<std::collections::BTreeMap<usize, usize>> } static BPS: std::sync::Mutex<Vec<Bp>> = std::sync::Mutex::new(Vec::new()); static STEP: std::sync::Mutex<Vec<(u32, usize)>> = std::sync::Mutex::new(Vec::new());
extern "system" { fn VirtualQuery(a: usize, i: *mut [usize; 6], n: usize) -> usize; fn FlushInstructionCache(p: P, a: P, n: usize) -> i32; fn GetCurrentProcess() -> P; }
/// Not readable? (Asks the system instead of trying, which would raise exceptions of its own.)
#[allow(non_snake_case)] unsafe fn IsBadReadPtr(p: usize, n: usize) -> i32 { let mut i = [0usize; 6]; if VirtualQuery(p, &mut i, 48) == 0 { return 1 } let (st, pr) = (i[4] as u32, (i[4] >> 32) as u32); (st != 0x1000 || pr & 0x101 != 0 || pr == 0 || p + n > i[0] + i[3]) as i32 }
fn n_changes(x: &str) -> Option<std::collections::BTreeMap<usize, usize>> { x.ends_with('d').then(Default::default) }
unsafe fn poke(a: usize, v: u8) { let mut o = 0; VirtualProtect(a as P, 1, 0x40, &mut o); *(a as *mut u8) = v; VirtualProtect(a as P, 1, o, &mut o); FlushInstructionCache(GetCurrentProcess(), a as P, 1); }
/// D1_TRACE_AT=STATE/FRAMES: arm the breakpoints only then (default: from the start). 63a150:40d logs a hit only when the first 8 bytes at rcx differ from last time.
pub unsafe fn tick(k: u64) { if env("D1_TRACE_AT").is_some() && gamelog::due("D1_TRACE_AT", k) { arm(); } }
pub unsafe fn install() { if env("D1_TRACE_AT").is_none() { arm(); } }
/// More places, given while the game runs.
pub unsafe fn live(v: &str) { arm_list(v.into()); }
unsafe fn arm() { if let Some(v) = env("D1_TRACE") { arm_list(v); } }
unsafe fn arm_list(v: String) {
    let base = GetModuleHandleW(std::ptr::null()) as usize; let mut b = BPS.lock().unwrap();
    for x in v.split(',') { let (a, n) = x.split_once(':').unwrap_or((x, "12")); let (Ok(a), Ok(n)) = (usize::from_str_radix(a.trim(), 16), n.trim_end_matches('d').parse()) else { continue }; if a < 0x1000 || a > 0x11b9d8d { continue } let a = base + a; if let Some(q) = b.iter_mut().find(|q| q.a == a) { q.left = n; continue } b.push(Bp { a, old: *(a as *const u8), left: n, last: n_changes(x) }); }
    for x in b.iter() { poke(x.a, 0xCC); } // several D1_TRACE_AT times arm them again
    l!("TRACE {} places", b.len());
}
/// Called first by the exception handler. True = handled, carry on.
pub unsafe fn event(code: u32, addr: usize, ctx: *mut u8) -> bool {
    let me = GetCurrentThreadId(); let flags = ctx.add(0x44) as *mut u32;
    if code == 0x8000_0004 { let mut s = STEP.lock().unwrap(); let Some(i) = s.iter().position(|x| x.0 == me) else { return false }; let (_, a) = s.swap_remove(i); poke(a, 0xCC); *flags &= !0x100; return true }
    if code != 0x8000_0003 { return false } let mut b = BPS.lock().unwrap(); let Some(x) = b.iter_mut().find(|x| x.a == addr) else { return false };
    let rcx = *(ctx.add(0x80) as *const usize); if let Some(m) = x.last.as_mut() { let v = if IsBadReadPtr(rcx, 8) == 0 { *(rcx as *const usize) } else { 0 }; if m.insert(rcx, v) == Some(v) { *(ctx.add(0xF8) as *mut usize) = addr; poke(addr, x.old); *flags |= 0x100; STEP.lock().unwrap().push((me, addr)); return true } }
    let r = |i: usize| *(ctx.add(0x78 + 8 * i) as *const usize); let base = GetModuleHandleW(std::ptr::null()) as usize; let mut s = format!("TRACE {:#x}", addr - base);
    for (i, n) in ["rax", "rcx", "rdx", "rbx", "rsp", "rbp", "rsi", "rdi", "r8", "r9", "r10", "r11", "r12", "r13", "r14", "r15"].iter().enumerate() { if i == 4 { continue } let v = r(i); let _ = write!(s, " {n}={v:x}"); if matches!(i, 1 | 2 | 8 | 9) && v > 0x10000 && IsBadReadPtr(v, 16) == 0 { let _ = write!(s, "[{:x} {:x}]", *(v as *const usize), *((v + 8) as *const usize)); } }
    let sp = r(4) as *const usize; s += " calls"; let mut k = 0; for i in 0..200 { if k >= 6 || IsBadReadPtr(sp.add(i) as usize, 8) != 0 { break } let v = *sp.add(i); if v > base + 0x1000 && v < base + 0x11b9d8d && *((v - 5) as *const u8) == 0xE8 { let _ = write!(s, " {:x}", v - base); k += 1; } } log(&s);
    *(ctx.add(0xF8) as *mut usize) = addr; poke(addr, x.old); x.left = x.left.saturating_sub(1); if x.left > 0 { *flags |= 0x100; STEP.lock().unwrap().push((me, addr)); } true
}
