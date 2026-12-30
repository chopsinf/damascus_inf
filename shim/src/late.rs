// SPDX-License-Identifier: GPL-2.0-or-later
//! D1_PROF: what the game was at when one of its steps came late. On the second PC most frames over 50 ms were not the renderer's: it waited some 30 ms for the game, and nothing in the log said why (25 Dec 2026).
//! The game hands its work to a pool of threads, a different one hands over the picture each time. So a thread of ours notes how much each of them has run at every picture, and from 42 ms on looks every 4 ms where those are
//! that are running (each is stopped for some microseconds). Only a step of 48 ms and more is told: the busiest threads, how much of the step each ran, and where it was seen at how many ms.
use super::*; use std::sync::atomic::AtomicU64; use std::time::Instant;
extern "system" { fn CloseHandle(h: P) -> i32; fn CreateToolhelp32Snapshot(f: u32, p: u32) -> P; fn Thread32First(h: P, e: *mut [u32; 7]) -> i32; fn Thread32Next(h: P, e: *mut [u32; 7]) -> i32; fn GetCurrentProcessId() -> u32; fn OpenThread(a: u32, i: i32, t: u32) -> P; fn SuspendThread(h: P) -> u32; fn ResumeThread(h: P) -> u32;
    fn GetThreadContext(h: P, c: *mut Ctx) -> i32; fn QueryThreadCycleTime(h: P, c: *mut u64) -> i32; fn ReadProcessMemory(p: P, a: usize, b: *mut u8, n: usize, got: *mut usize) -> i32; fn GetCurrentProcess() -> P; fn GetSystemTimes(i: *mut u64, k: *mut u64, u: *mut u64) -> i32; fn SetThreadPriority(t: P, p: i32) -> i32; fn GetCurrentThread() -> P; fn GetModuleHandleExW(f: u32, a: usize, m: *mut P) -> i32; fn GetThreadDescription(t: P, s: *mut *mut u16) -> i32; }
#[link(name = "ntdll")] extern "system" { fn NtQueryInformationThread(t: P, c: i32, o: *mut usize, n: u32, r: *mut u32) -> i32; }
#[repr(C, align(16))] struct Ctx([u8; 1232]);
/// The step's number, the thread that hands pictures over.
static BEAT: AtomicU64 = AtomicU64::new(0); static WHO: AtomicU32 = AtomicU32::new(0);
/// A picture is handed over.
pub fn beat() { even::beat(); if !prof::on() || env("D1_NO_RENDER").is_some() { return } static ONCE: std::sync::Once = std::sync::Once::new(); WHO.store(unsafe { GetCurrentThreadId() }, Relaxed); BEAT.fetch_add(1, Relaxed); ONCE.call_once(|| { std::thread::spawn(|| unsafe { look() }); }); }
/// One look: where it is, and up to five places in the exe it was called from.
type Look = (usize, [usize; 5]);
/// While the thread is stopped nothing of ours may ask for memory: it might hold the lock of the heap.
unsafe fn peek(h: P, base: usize, c: &mut Ctx, st: &mut [usize; 512]) -> Option<Look> {
    if SuspendThread(h) == u32::MAX { return None } let p = c.0.as_mut_ptr(); *(p.add(0x30) as *mut u32) = 0x10_0001; let ok = GetThreadContext(h, c) != 0; let (sp, ip) = (*(p.add(0x98) as *const usize), *(p.add(0xf8) as *const usize)); let mut got = 0; if ok { ReadProcessMemory(GetCurrentProcess(), sp, st.as_mut_ptr() as *mut u8, 4096, &mut got); } ResumeThread(h); if !ok { return None }
    let mut o = [0usize; 5]; let mut k = 0; for &v in &st[..got / 8] { if v > base + 0x1010 && v < base + 0x11b_9d8d && k < 5 { let b = v as *const u8; if *b.sub(5) == 0xe8 || *b.sub(6) == 0xff && *b.sub(5) == 0x15 || *b.sub(2) == 0xff && *b.sub(1) & 0xf8 == 0xd0 || *b.sub(3) == 0xff && *b.sub(2) & 0xf8 == 0x50 || *b.sub(6) == 0xff && *b.sub(5) & 0xf8 == 0x90 { o[k] = v - base; k += 1; } } } Some((ip, o))
}
unsafe fn place(a: usize, base: usize) -> String {
    if a > base && a < base + 0x3000_0000 { return format!("{:x}", a - base) } let mut m: P = std::ptr::null_mut(); if GetModuleHandleExW(6, a, &mut m) == 0 || m.is_null() { return "?".into() }
    let mut n = [0u16; 260]; let k = GetModuleFileNameW(m, n.as_mut_ptr(), 260) as usize; let s = String::from_utf16_lossy(&n[..k]); format!("{}+{:x}", s.rsplit('\\').next().unwrap_or("?").trim_end_matches(".dll"), a - m as usize)
}
unsafe fn told((ip, c): &Look, base: usize) -> String { let mut s = place(*ip, base); for x in c.iter().filter(|x| **x != 0) { let _ = write!(s, "<{x:x}"); } s }
unsafe fn name(h: P, id: u32, base: usize) -> String {
    let mut s: *mut u16 = std::ptr::null_mut(); if GetThreadDescription(h, &mut s) >= 0 && !s.is_null() { let n = (0..64).take_while(|i| *s.add(*i) != 0).count(); if n > 0 { return String::from_utf16_lossy(std::slice::from_raw_parts(s, n)) } } let mut a = 0usize; NtQueryInformationThread(h, 9, &mut a, 8, std::ptr::null_mut()); format!("{id} from {}", place(a, base))
}
unsafe fn threads(old: &mut Vec<(u32, P)>) {
    for (_, h) in old.drain(..) { CloseHandle(h); } let (me, pid) = (GetCurrentThreadId(), GetCurrentProcessId()); let h = CreateToolhelp32Snapshot(4, 0); let mut e = [0u32; 7]; e[0] = 28; let mut ok = Thread32First(h, &mut e);
    while ok != 0 { if e[3] == pid && e[2] != me { let t = OpenThread(0x4a, 0, e[2]); if !t.is_null() { old.push((e[2], t)); } } ok = Thread32Next(h, &mut e); } CloseHandle(h);
}
unsafe fn look() {
    let base = GetModuleHandleW(std::ptr::null()) as usize; SetThreadPriority(GetCurrentThread(), 2); let mut c = Ctx([0; 1232]); let mut st = [0usize; 512]; let mut all: Vec<(u32, P)> = vec![]; let mut listed: Option<Instant> = None;
    let cyc = |h: P| { let mut x = 0u64; QueryThreadCycleTime(h, &mut x); x }; let tsc = || std::arch::x86_64::_rdtsc(); let sys = || { let (mut i, mut k, mut u) = (0, 0, 0); GetSystemTimes(&mut i, &mut k, &mut u); (i, k + u) };
    let (mut was, mut at, mut t0, mut s0, mut good) = (0u64, Instant::now(), 0u64, (0u64, 0u64), false); let (mut start, mut before): (Vec<u64>, Vec<u64>) = (vec![], vec![]); let mut tb = 0u64; let mut looks: Vec<(u32, usize, Look)> = Vec::with_capacity(512); let mut said = 0u32;
    loop {
        std::thread::sleep(std::time::Duration::from_millis(4)); let b = BEAT.load(Relaxed); let ms = at.elapsed().as_secs_f64() * 1e3;
        if b != was {
            let mut line = None; if b == was + 1 && (48.0..1000.0).contains(&ms) && good && said < 3000 {
                let (t1, s1) = (tsc(), sys()); let pc = if s1.1 > s0.1 { 100.0 * (1.0 - (s1.0 - s0.0) as f64 / (s1.1 - s0.1) as f64) } else { 0.0 }; let hander = WHO.load(Relaxed);
                let mut v: Vec<(f64, usize)> = all.iter().enumerate().map(|(i, x)| (cyc(x.1).saturating_sub(start[i]) as f64 / (t1 - t0).max(1) as f64 * ms, i)).collect(); v.sort_by(|a, b| b.0.total_cmp(&a.0)); let mut o = format!("LATE step {b}: {ms:.0} ms, the PC was {pc:.0} % busy, threads added up {:.0} ms", v.iter().map(|x| x.0).sum::<f64>());
                for (n, (ran, i)) in v.into_iter().enumerate() { let mine: Vec<_> = looks.iter().filter(|x| x.1 == i).collect(); if n >= 8 || ran < 2.0 && mine.is_empty() { break } let _ = write!(o, " | {}{} ran {ran:.0}", name(all[i].1, all[i].0, base), if all[i].0 == hander { " (hands over)" } else { "" }); let mut last = String::new(); for (m, _, l) in mine { let s = told(l, base); if s != last { let _ = write!(o, " {m}:{s}"); last = s; } } }
                said += 1; line = Some(o);
            }
            was = b; if let Some(o) = line { l!("{o}"); good = false; at = Instant::now(); looks.clear(); continue }      // the writing took time: the step after it is not judged
            if listed.is_none_or(|x| x.elapsed().as_secs() >= 10) { threads(&mut all); listed = Some(Instant::now()); start = vec![0; all.len()]; before = start.clone(); good = false; at = Instant::now(); looks.clear(); continue }
            at = Instant::now(); t0 = tsc(); tb = t0; s0 = sys(); looks.clear(); for (i, x) in all.iter().enumerate() { start[i] = cyc(x.1); } before.copy_from_slice(&start); good = true; continue
        }
        if ms < 42.0 { if ms > 34.0 && good { for (i, x) in all.iter().enumerate() { before[i] = cyc(x.1); } tb = tsc(); } continue }
        if good && looks.len() < 400 { let t = tsc(); let d = (t - tb).max(1); for i in 0..all.len() { let n = cyc(all[i].1); if (n.saturating_sub(before[i])) as f64 > d as f64 * 0.2 { if let Some(l) = peek(all[i].1, base, &mut c, &mut st) { looks.push((ms as u32, i, l)); } } before[i] = n; } tb = t; }
    }
}
