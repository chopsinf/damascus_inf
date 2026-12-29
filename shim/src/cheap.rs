// SPDX-License-Identifier: GPL-2.0-or-later
//! What the game does in vain in a copy without a picture, found by looking at where its threads are 500 times a second (28 Dec 2026). Each cut has a name; all are on in such a copy, none in one with a picture.
//! D1_CHEAP=0: none. D1_CHEAP=-wake,-ears: all but these. D1_CHEAP=wake,rest: only these. `cheap` on the live link lists them, `cheap NAME 0|1` switches one in the running game.
use super::*; use std::sync::atomic::{AtomicBool, AtomicI32, AtomicU64, Ordering::SeqCst};
/// Cuts that are a few bytes in the game's code: name, places with what stands there and what comes there.
struct Cut { name: &'static str, at: &'static [(usize, &'static [u8], &'static [u8])] }
const CUTS: &[Cut] = &[
    // The main loop sleeps until 3 ms before the next step and asks the clock over and over for the rest, up to a tenth of a core. A step that comes a millisecond later is caught up by the next (pace.rs catch_up). exe+0x46d942: jump to the sleep (at least 1 ms) instead.
    Cut { name: "rest", at: &[(0x46d942, &[0xf3, 0x41, 0x0f, 0x59, 0xf0], &[0xeb, 0x54, 0x90, 0x90, 0x90])] },
    // The job "audio: occlusion" works out how much of every sound walls let through, with hundreds of rays, though nothing is heard. The job ends at once, as it does by itself when it has no listener.
    Cut { name: "ears", at: &[(0x7e7800, &[0x40, 0x55, 0x53, 0x56], &[0xc3, 0x55, 0x53, 0x56])] },
    // exe+0x24c750 notes which pictures should be loaded in their sharpest form too, asked by three places that draw: 4 to 5 MB a second were read, checked and unpacked all through a match, to be thrown away (cargo.rs "left out"). It notes nothing.
    Cut { name: "sharp", at: &[(0x24c750, &[0x48, 0x83, 0xec, 0x48, 0x8b, 0xd1], &[0xc3, 0x83, 0xec, 0x48, 0x8b, 0xd1])] },
    // Every block read from the packages is checked against its SHA-1 (exe+0x27cb70, bcrypt). The person's game reads the same files and checks them, and the starter has looked at them as well. exe+0x27cbb4: past the sum and past the comparison.
    Cut { name: "sums", at: &[(0x27cbb4, &[0xe8, 0x67, 0x1a, 0x01, 0x00, 0x48, 0x3b, 0x5f, 0x20], &[0xeb, 0x1b, 0x90, 0x90, 0x90, 0x48, 0x3b, 0x5f, 0x20])] },
];
static ON: AtomicU32 = AtomicU32::new(0); static GOOD: AtomicU32 = AtomicU32::new(0);
/// Cuts that are done elsewhere, asked for by name: sweep in cargo.rs, orbit, calm and loads in seldom.rs, words in live.rs, mixer in apu.rs, pages (our own pages and the chat box, which ask for their files with every step) in input.rs, peek here.
const ELSE: [&str; 8] = ["sweep", "calm", "loads", "orbit", "words", "mixer", "pages", "peek"]; static ASKED: AtomicU32 = AtomicU32::new(0);
pub fn on(name: &str) -> bool { ELSE.iter().position(|x| *x == name).is_some_and(|i| ASKED.load(Relaxed) >> i & 1 == 1) }
/// Whether D1_CHEAP wants this one.
pub fn wants(name: &str) -> bool {
    if env("D1_NO_RENDER").is_none() { return false } let Some(l) = env("D1_CHEAP") else { return true }; if l == "0" { return false } if l == "1" || l.is_empty() { return true }
    let mut only = false; for x in l.split(',') { if let Some(x) = x.strip_prefix('-') { if x == name { return false } } else { only = true; if x == name { return true } } } !only
}
unsafe fn is(rva: usize, b: &[u8]) -> bool { std::slice::from_raw_parts((tick::base() + rva) as *const u8, b.len()) == b }
unsafe fn put(rva: usize, b: &[u8]) { let a = tick::base() + rva; let mut o = 0; if VirtualProtect(a as P, b.len(), 0x40, &mut o) == 0 { return } std::ptr::copy_nonoverlapping(b.as_ptr(), a as *mut u8, b.len()); VirtualProtect(a as P, b.len(), o, &mut o); mouse::fresh(a, b.len()); }
unsafe fn turn(i: usize, on: bool) { for (a, was, new) in CUTS[i].at { put(*a, if on { new } else { was }); } if on { ON.fetch_or(1 << i, Relaxed); } else { ON.fetch_and(!(1 << i), Relaxed); } }

// ---- is something there to be read?
// eyes.rs asked that of the system (ReadProcessMemory) before each of some hundred numbers in every step, 3000 calls a second, and on Wine each may be a question to its server. Now the byte is simply read, and if nothing is there the exception handler goes on at the second way out.
std::arch::global_asm!(".globl d1_touch", ".globl d1_touched", "d1_touch:", "mov al, [rcx]", "mov eax, 1", "ret", "d1_touched:", "xor eax, eax", "ret");
extern "C" { fn d1_touch(a: usize) -> u32; fn d1_touched(); }
/// All of these bytes: one in each page is looked at.
pub unsafe fn there(a: usize, n: usize) -> bool { if a < 0x1_0000 || n == 0 || a.checked_add(n).is_none_or(|e| e > 0x7fff_ffff_0000) { return false } let mut p = a; loop { if d1_touch(p) == 0 { return false } p = (p | 0xfff) + 1; if p >= a + n { return true } } }
/// From the exception handler: was it that look? Rip lies at +0xf8 of the thread's registers.
pub unsafe fn missed(at: usize, ctx: *mut u8) -> bool { if at != d1_touch as *const () as usize { return false } *(ctx.add(0xf8) as *mut usize) = d1_touched as *const () as usize; true }

// ---- the job workers
/// The game has a job system of its own: eight workers at most, twelve queues, and a list of queues for each worker (exe+0x18e34b8 is the manager; worker i at +0x19600 + 0x30 i, its list at +8, the job it is in at +0x1c; queue q at +0x19390 + 0x30 q; flags "has been
/// called" at +0x14080, semaphores at +0x140a0). A worker without work slept 1 ms, looked ten times into every queue of its list and slept again: some 6000 wakings a second in every copy, whatever it did. And whoever put one job into a queue called all eight, those too
/// that never look into that queue. Now a worker sleeps until it is called (a tenth of a second at most, as a net), the flag is 0 only while it does, and putting a job in calls one of those who serve that queue, unless one is awake and on its way to it.
/// Two files change these workers, each in its own way: "wake" here, and waits.rs (in copies under Wine). Only one may, whichever comes first; the other leaves them alone. 0: nobody yet, else MINE or WAITS.
static WHOSE: AtomicU32 = AtomicU32::new(0); pub const WAITS: u32 = 1; const MINE: u32 = 2;
/// To be asked when everything is looked at and nothing is written yet. True for one of them alone, however often and in whatever order they ask.
pub fn workers_are(who: u32) -> bool { claim(&WHOSE, who) }
fn claim(w: &AtomicU32, who: u32) -> bool { match w.compare_exchange(0, who, SeqCst, SeqCst) { Ok(_) => true, Err(x) => x == who } }
static WAKE: AtomicBool = AtomicBool::new(false); /* sleeps, calls, put in with nobody to call, slept to the end of the net, and there was work then */ static SAW: [AtomicU64; 5] = [const { AtomicU64::new(0) }; 5];
unsafe fn flag(m: usize, i: usize) -> &'static AtomicI32 { &*((m + 0x14080 + 4 * i) as *const AtomicI32) }
unsafe fn handle(m: usize, i: usize) -> u32 { *((m + 0x140a0 + 4 * i) as *const u32) }
/// How many jobs lie in this queue: places taken, which count from before a job is put in until after it is taken out.
unsafe fn lies(m: usize, q: usize) -> i32 { let a = m + 0x19390 + 0x30 * q; (*((a + 8) as *const i32) - 1 - (*((a + 4) as *const AtomicI32)).load(SeqCst)).max(0) }
/// The same for a list of queues.
unsafe fn waiting(m: usize, list: u64) -> i32 { let mut n = 0; for q in list.to_le_bytes() { if q >= 12 { break } n += lies(m, q as usize); } n }
unsafe fn list(m: usize, i: usize) -> u64 { *((m + 0x19608 + 0x30 * i) as *const u64) }
/// Does a job lie there that nobody awake is on his way to? Twice, for one may be put in at this very moment.
unsafe fn owed(m: usize, l: u64) -> bool { (0..2).all(|_| { let r = waiting(m, l) > (0..8).filter(|k| list(m, *k) == l && flag(m, *k).load(SeqCst) == 1 && *((m + 0x1961c + 0x30 * k) as *const u16) == 0xffff).count() as i32; std::thread::yield_now(); r }) }
/// In place of exe+0x259fe0.
unsafe extern "system" fn sleep(m: usize, i: usize) {
    let i = i as u32 as usize; let wait: unsafe extern "system" fn(u32, u32) -> u8 = std::mem::transmute(tick::base() + 0x27a4c0); let f = flag(m, i); SAW[0].fetch_add(1, Relaxed);
    if !WAKE.load(Relaxed) { wait(handle(m, i), 1); let _ = f.compare_exchange(1, 0, SeqCst, SeqCst); return }
    f.store(0, SeqCst); if waiting(m, list(m, i)) + lies(m, 12) > 0 && f.compare_exchange(0, 1, SeqCst, SeqCst).is_ok() { return }      // put in just now by somebody who still saw it awake. Is the flag 1 already, then the call has come and the sleep ends at once
    if wait(handle(m, i), 100) == 0 { SAW[3].fetch_add(1, Relaxed); if owed(m, list(m, i)) { SAW[4].fetch_add(1, Relaxed); } } f.store(1, SeqCst);
}
/// As many of the workers are called as jobs lie there beyond those that wakeful ones without a job will take.
unsafe fn call(m: usize) {
    let ring: unsafe extern "system" fn(u32, usize) = std::mem::transmute(tick::base() + 0x27a350); std::sync::atomic::fence(SeqCst); let mut i = 0; let mut rang = false;
    while i < 8 { let l = list(m, i); let mut e = i + 1; while e < 8 && list(m, e) == l { e += 1; } let mut left = waiting(m, l);
        if left > 0 { for k in i..e { if flag(m, k).load(SeqCst) == 1 && *((m + 0x1961c + 0x30 * k) as *const u16) == 0xffff { left -= 1; } }
            for k in i..e { if left <= 0 { break } if flag(m, k).compare_exchange(0, 1, SeqCst, SeqCst).is_ok() { left -= 1; ring(handle(m, k), 0); rang = true; SAW[1].fetch_add(1, Relaxed); } } }
        i = e; }
    if !rang { SAW[2].fetch_add(1, Relaxed); }
}
/// In place of the eight loops that called everybody, and of exe+0x25a020: with every job calling for itself nothing is left to do.
unsafe extern "system" fn all() {
    if WAKE.load(Relaxed) { return } let m = *((tick::base() + 0x18e34b8) as *const usize); if m == 0 { return } let ring: unsafe extern "system" fn(u32, usize) = std::mem::transmute(tick::base() + 0x27a350);
    for i in 0..8 { if flag(m, i).compare_exchange(0, 1, SeqCst, SeqCst).is_ok() { ring(handle(m, i), 0); SAW[1].fetch_add(1, Relaxed); } }
}
/// exe+0x25a0d0 puts a job into its queue.
static PUT: AtomicUsize = AtomicUsize::new(0);
unsafe extern "system" fn puts(m: usize, job: usize, how: usize, d: usize) { let f: unsafe extern "system" fn(usize, usize, usize, usize) = std::mem::transmute(PUT.load(Relaxed)); f(m, job, how, d); if WAKE.load(Relaxed) { call(m); } }
/// exe+0x23e6f0 (a jump to 0x258760): what a job waited for has happened, and the job goes into a thirteenth queue. Everybody emptied that one on the way (exe+0x25adc0), with 7000 looks a second soon enough; now whoever puts it there does it at once.
unsafe extern "system" fn happened(a: usize) -> usize {
    let f: unsafe extern "system" fn(usize) -> usize = std::mem::transmute(tick::base() + 0x258760); let r = f(a); let m = *((tick::base() + 0x18e34b8) as *const usize); if WAKE.load(Relaxed) && m != 0 { let clear: unsafe extern "system" fn(usize) = std::mem::transmute(tick::base() + 0x25adc0); clear(m); } r
}
/// exe+0x25c28f, a call of 0x27a280 just after a worker has written down which job it took: between taking it and writing that down it looked free, and somebody may have counted on it.
unsafe extern "system" fn took(a: usize, b: usize) -> usize { let f: unsafe extern "system" fn(usize, usize) -> usize = std::mem::transmute(tick::base() + 0x27a280); let r = f(a, b); let m = *((tick::base() + 0x18e34b8) as *const usize); if WAKE.load(Relaxed) && m != 0 { call(m); } r }
/// Each loop: where it begins (lea reg,[reg+14080h], seven bytes) and where it goes on afterwards.
const LOOPS: [(usize, [u8; 3], usize); 8] = [(0x2593ca, [0x49, 0x8d, 0xb5], 0x2593f5), (0x259932, [0x48, 0x8d, 0x9e], 0x25995c), (0x259ad7, [0x48, 0x8d, 0x9d], 0x259afc), (0x259b20, [0x48, 0x8d, 0x9d], 0x259b42), (0x259c4c, [0x48, 0x8d, 0x9d], 0x259c71), (0x259c90, [0x48, 0x8d, 0x9d], 0x259cb2),
    (0x25a414, [0x48, 0x8d, 0x9d], 0x25a43c), (0x25a514, [0x49, 0x8d, 0x9e], 0x25a53c)];
const START: [u8; 14] = [0x48, 0x83, 0xec, 0x68, 0x44, 0x0f, 0xb7, 0xda, 0x4c, 0x8b, 0xd1, 0x41, 0x8b, 0xc3];
unsafe fn workers() -> bool {
    let b = tick::base(); let goes = |a: usize, op: u8, to: usize| *((b + a) as *const u8) == op && (a as i64 + 5 + ((b + a + 1) as *const i32).read_unaligned() as i64) as usize == to;
    if !LOOPS.iter().all(|(a, w, _)| is(*a, w) && is(a + 3, &[0x80, 0x40, 1, 0])) || !is(0x259fe0, &[0x48, 0x89, 0x5c, 0x24, 8, 0x57, 0x48, 0x83, 0xec, 0x20, 0x8b, 0xda]) || !is(0x25a020, &[0x48, 0x89, 0x5c, 0x24, 8, 0x48, 0x89, 0x74, 0x24, 0x10]) || !is(0x25c31a, &[0x83, 0xff, 0x0a, 0x0f, 0x8c])
        || !is(0x25a0d0, &START) || !goes(0x23e6f0, 0xe9, 0x258760) || !goes(0x25c28f, 0xe8, 0x27a280) { return false }
    let Some(c) = pace::near(b) else { return false }; if !workers_are(MINE) { return false } let c = c as usize; let far = |a: usize, to: usize| { *(a as *mut [u8; 6]) = [0xff, 0x25, 0, 0, 0, 0]; ((a + 6) as *mut usize).write_unaligned(to); }; let near = |a: usize, to: usize| ((to as i64 - (b + a + 5) as i64) as i32).to_le_bytes();
    far(c, all as *const () as usize); far(c + 16, happened as *const () as usize); far(c + 32, took as *const () as usize); std::ptr::copy_nonoverlapping(START.as_ptr(), (c + 64) as *mut u8, 14); far(c + 78, b + 0x25a0de); PUT.store(c + 64, SeqCst);
    for (a, _, to) in LOOPS { let mut w = [0xe8, 0, 0, 0, 0, 0xeb, (to - a - 7) as u8]; w[1..5].copy_from_slice(&near(a, c)); put(a, &w); } put(0x23e6f1, &near(0x23e6f0, c + 16)); put(0x25c290, &near(0x25c28f, c + 32));
    gamelog::detour(0x25a020, all as *const () as usize) && gamelog::detour(0x259fe0, sleep as *const () as usize) && gamelog::detour(0x25a0d0, puts as *const () as usize)
}
unsafe fn wake(on: bool) { WAKE.store(on, SeqCst); put(0x25c31c, &[if on { 1 } else { 10 }]); }      // one look into the queues is enough: before it sleeps it looks once more whether something lies there

/// Not to save anything: a picture's list of shapes named one whose content was not there (any more), and the job went on with address 0 (exe+0x8d17ee, one of eleven copies on a full M1, 28 Dec 2026; never seen before). Such a piece is passed over: to the end of
/// the loop at exe+0x8820c3, where everything is fetched from the stack again. At exe+0x881db0: add rsi, [rdx+rcx+10h] becomes a jump to the same with a look before it. D1_CHEAP=-gone: as the game has it.
static PASSED: AtomicUsize = AtomicUsize::new(0); static DARK: AtomicUsize = AtomicUsize::new(0);
unsafe fn gone() -> bool {
    if !is(0x881da6, &[0x8b, 0x74, 0x0a, 0x30, 0x0f, 0xaf, 0xf0, 0x8b, 0x43, 0x18, 0x48, 0x03, 0x74, 0x0a, 0x10, 0x66, 0x41, 0x23, 0xc4]) || !is(0x8820c3, &[0x0f, 0xb7, 0xac, 0x24, 0x18, 1, 0, 0, 0x0f, 0xb7, 0x7c, 0x24, 0x40, 0x4c, 0x8b, 0x7c, 0x24, 0x58, 0x48, 0x8b, 0x5c, 0x24, 0x48]) { return false }
    let Some(c) = pace::near(tick::base()) else { return false }; let c = c as usize; let mut t = vec![0x48, 0x83, 0x7c, 0x0a, 0x10, 0, 0x74, 10, 0x48, 0x03, 0x74, 0x0a, 0x10, 0xe9]; let to = |t: &mut Vec<u8>, a: usize| { let d = a as i64 - (c + t.len() + 4) as i64; t.extend((d as i32).to_le_bytes()); };
    to(&mut t, tick::base() + 0x881db5); t.extend([0xf0, 0xff, 0x05]); to(&mut t, c + 64); t.push(0xe9); to(&mut t, tick::base() + 0x8820c3); std::ptr::copy_nonoverlapping(t.as_ptr(), c as *mut u8, t.len()); PASSED.store(c + 64, SeqCst);
    let mut j = [0xe9, 0, 0, 0, 0]; j[1..].copy_from_slice(&((c as i64 - (tick::base() + 0x881db5) as i64) as i32).to_le_bytes()); put(0x881db0, &j); true
}

/// The same for the scene's orders. What the world does to a piece of the scene is written down and carried out later (exe+0x7f0dd0): make, move, change, take away, each with the number of a place that names the piece. When the list spanned
/// a whole second (seldom.rs, mended there), a place was given up and taken by the next piece within it, and an order for the old one then found none (-1): written to address 0x10 (exe+0x847916; two of about thirty copies, 28 Dec 2026). An order from 8 on (8 to 16 change
/// a piece, 3 to 7 make one) whose piece has no content is passed over like order 0. At exe+0x7f0fa1, where the piece's number is in edx.
unsafe fn dark() -> bool {
    let b = tick::base(); if !is(0x7f0f97, &[0x8b, 0x50, 0x04, 0x4c, 0x8d, 0x05]) || !is(0x7f0fa1, &[0x48, 0x0f, 0xbe, 0x45, 0, 0x41, 0x8b, 0x84, 0x80, 0x64, 0x13, 0x7f, 0]) || !is(0x7f1318, &[0x41, 0xff, 0xc4, 0x44, 0x3b, 0xe7]) { return false }
    let Some(c) = pace::near(b) else { return false }; let c = c as usize; let t = orders(c, b); std::ptr::copy_nonoverlapping(t.as_ptr(), c as *mut u8, t.len()); DARK.store(c + 96, SeqCst);
    let mut j = [0xe9, 0, 0, 0, 0]; j[1..].copy_from_slice(&((c as i64 - (b + 0x7f0fa6) as i64) as i32).to_le_bytes()); put(0x7f0fa1, &j); true
}
/// The piece of code for it, standing at `c`, in a game at `b`.
fn orders(c: usize, b: usize) -> Vec<u8> {
    let to = |t: &mut Vec<u8>, a: usize| { let d = a as i64 - (c + t.len() + 4) as i64; t.extend((d as i32).to_le_bytes()); };
    let mut t = vec![0x48, 0x0f, 0xbe, 0x45, 0, 0x3c, 8, 0x7c, 0]; let near = t.len();      // movsx rax, [rbp]; cmp al, 8; jl back
    t.extend([0x8b, 0xc2, 0xc1, 0xf8, 0x0d, 0x8b, 0xc8, 0xc1, 0xe9, 0x12, 0x81, 0xc9, 0xff, 3, 0, 0, 0x23, 0xc8, 0x0f, 0xb7, 0xc9, 0xc1, 0xe1, 6, 0x48, 0xa1]); t.extend((b as u64 + 0x186d528).to_le_bytes());      // ecx: which part of the table, as at exe+0x8478c0; rax: the table
    t.extend([0x48, 0x8b, 0, 0x48, 0x83, 0x7c, 8, 0x10, 0, 0x48, 0x0f, 0xbe, 0x45, 0, 0x74, 5]);      // cmp [rax+rcx+10h], 0; movsx rax, [rbp]; je over
    t[near - 1] = (t.len() - near) as u8; t.push(0xe9); to(&mut t, b + 0x7f0fa6); t.extend([0xf0, 0xff, 5]); to(&mut t, c + 96); t.push(0xe9); to(&mut t, b + 0x7f1318); assert!(t.len() <= 96); t
}

/// `cheap [NAME 0|1]`
pub fn told(name: Option<&str>, to: Option<u32>) -> String { unsafe {
    if env("D1_NO_RENDER").is_none() { return "cheap: only without a picture".into() }
    if let (Some(n), Some(on)) = (name, to) { let on = on != 0; if n == "wake" && GOOD.load(Relaxed) >> 31 & 1 == 1 { wake(on); } else if let Some(i) = CUTS.iter().position(|c| c.name == n).filter(|i| GOOD.load(Relaxed) >> i & 1 == 1) { turn(i, on); } else if let Some(i) = ELSE.iter().position(|x| *x == n) { if on { ASKED.fetch_or(1 << i, Relaxed); } else { ASKED.fetch_and(!(1 << i), Relaxed); } } else { return format!("cheap: no {n} here") } }
    let s: Vec<u64> = SAW.iter().map(|x| x.load(Relaxed)).collect(); let l: Vec<String> = CUTS.iter().enumerate().map(|(i, c)| format!("{} {}", c.name, ON.load(Relaxed) >> i & 1)).chain(ELSE.iter().map(|n| format!("{n} {}", on(n) as u8))).collect();
    let p = PASSED.load(Relaxed); let p = if p == 0 { 0 } else { *(p as *const u32) }; let d = DARK.load(Relaxed); let d = if d == 0 { 0 } else { *(d as *const u32) };
    format!("without content passed over: {p} shapes, {d} orders; wake {}, {}; workers slept {} times, were called {}, nobody to call {}, slept {} to the end, {} of them with work nobody had been called for", WAKE.load(Relaxed) as u8, l.join(", "), s[0], s[1], s[2], s[3], s[4])
} }
pub unsafe fn install() {
    if env("D1_NO_RENDER").is_none() { return }
    for (i, n) in ELSE.iter().enumerate() { if wants(n) { ASKED.fetch_or(1 << i, Relaxed); } }
    for (i, c) in CUTS.iter().enumerate() { if !c.at.iter().all(|(a, was, _)| is(*a, was)) { l!("CHEAP: other code at {}", c.name); continue } GOOD.fetch_or(1 << i, Relaxed); if wants(c.name) { turn(i, true); } }
    if wants("gone") && !(gone() & dark()) { l!("CHEAP: other code where shapes are gone through"); }
    if WHOSE.load(SeqCst) == WAITS { l!("CHEAP: the workers are woken by waits.rs"); } else if wants("wake") || env("D1_CHEAP").is_some_and(|x| x != "0") { if workers() { GOOD.fetch_or(1 << 31, Relaxed); wake(wants("wake")); } else { l!("CHEAP: other code at the workers"); } } l!("CHEAP: {}", told(None, None));
}
#[cfg(test)] mod tests { use super::*;
    /// Whoever comes first has the workers, the other never; also when both ask at the same moment.
    #[test] fn an_order_without_a_light_is_passed_over() {
        unsafe { let b = VirtualAlloc(std::ptr::null_mut(), 0x1880000, 0x3000, 0x40) as usize; assert!(b != 0); let set = |a: usize, x: &[u8]| std::ptr::copy_nonoverlapping(x.as_ptr(), a as *mut u8, x.len());
            let c = b + 0x1000; set(c, &orders(c, b)); set(b + 0x7f0fa6, &[0x48, 0xc1, 0xe0, 8, 0xb0, 1, 0xc3]); set(b + 0x7f1318, &[0xb8, 2, 0, 0, 0, 0xc3]);      // on: the order * 256 + 1; over: 2
            let j = b + 0x2000; set(j, &[0x55, 0x48, 0x8b, 0xe9, 0xe8]); set(j + 5, &((c as i64 - (j + 9) as i64) as i32).to_le_bytes()); set(j + 9, &[0x5d, 0xc3]); let ask: unsafe extern "system" fn(*const u8, u32) -> usize = std::mem::transmute(j);
            let mut table = vec![0u64; 0x4000 * 8]; table[5 * 8 + 2] = 0x1234; table[0x3c01 * 8 + 2] = 0x1234; let at = Box::new(table.as_ptr() as usize); *((b + 0x186d528) as *mut usize) = &*at as *const usize as usize;
            let there = 5u32 << 13 | 77; for o in [8u8, 9, 10, 11, 13, 16] { assert_eq!(ask(&o, there), (o as usize) << 8 | 1); assert_eq!(ask(&o, u32::MAX), 2); assert_eq!(ask(&o, 0xfefe1feb), 2); assert_eq!(ask(&o, 6 << 13), 2); } for o in [0u8, 3, 7] { assert_eq!(ask(&o, u32::MAX), (o as usize) << 8 | 1); }
            assert_eq!(*((c + 96) as *const u32), 18); }
    }
    #[test] fn one_of_them_has_the_workers() {
        for (a, b) in [(WAITS, MINE), (MINE, WAITS)] { let w = AtomicU32::new(0); assert!(claim(&w, a)); assert!(!claim(&w, b)); assert!(claim(&w, a)); assert!(!claim(&w, b)); }
        for _ in 0..500 { let w = AtomicU32::new(0); let (x, y) = std::thread::scope(|s| { let x = s.spawn(|| claim(&w, WAITS)); let y = s.spawn(|| claim(&w, MINE)); (x.join().unwrap(), y.join().unwrap()) }); assert!(x != y); }
    }
}
