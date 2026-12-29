// SPDX-License-Identifier: GPL-2.0-or-later
//! Looking for a number in the running game (live link only): find VALUES.. EPS, refine VALUES.. EPS, poke ADDR VALUE, watch ADDR.
use super::*;
static HITS: std::sync::Mutex<Vec<(usize, f32)>> = std::sync::Mutex::new(Vec::new());
extern "system" { fn VirtualQuery(a: usize, i: *mut [usize; 6], n: usize) -> usize; fn ReadProcessMemory(p: P, a: usize, b: *mut u8, n: usize, got: *mut usize) -> i32; fn GetCurrentProcess() -> P;
    fn CloseHandle(h: P) -> i32; fn CreateToolhelp32Snapshot(f: u32, p: u32) -> P; fn Thread32First(h: P, e: *mut [u32; 7]) -> i32; fn Thread32Next(h: P, e: *mut [u32; 7]) -> i32; fn GetCurrentProcessId() -> u32; fn OpenThread(a: u32, i: i32, t: u32) -> P; fn SuspendThread(h: P) -> u32; fn ResumeThread(h: P) -> u32; fn GetThreadContext(h: P, c: *mut Ctx) -> i32; fn SetThreadContext(h: P, c: *const Ctx) -> i32; }
#[repr(C, align(16))] struct Ctx([u8; 1232]);
unsafe fn regions(mut f: impl FnMut(usize, usize)) { let mut p = 0x10000usize; let mut m = [0usize; 6]; while p < 0x7fff_ffff_0000 && VirtualQuery(p, &mut m, 48) != 0 { let (st, pr, ty) = (m[4] as u32, (m[4] >> 32) as u32, m[5] as u32); if st == 0x1000 && pr & 0x701 == 0 && pr & 0xcc != 0 && ty != 0x40000 { f(m[0], m[3]); } p = m[0] + m[3]; } } // writable, not files, not what the card reads directly (slow as nothing else)
pub unsafe fn readable(a: usize, n: usize) -> bool { if cheap::on("peek") { return cheap::there(a, n) } let mut b = vec![0u8; n]; let mut got = 0; ReadProcessMemory(GetCurrentProcess(), a, b.as_mut_ptr(), n, &mut got) != 0 }
/// A stretch of memory, whatever of it can be read; false if nothing there.
pub unsafe fn copy(a: usize, b: &mut [u8]) -> bool { let mut got = 0; if ReadProcessMemory(GetCurrentProcess(), a, b.as_mut_ptr(), b.len(), &mut got) != 0 { return true } let mut any = false; for (i, c) in b.chunks_mut(0x10000).enumerate() { let ok = ReadProcessMemory(GetCurrentProcess(), a + i * 0x10000, c.as_mut_ptr(), c.len(), &mut got) != 0; if !ok { c.fill(0); } any |= ok; } any }
/// Values that fit any of the numbers.
pub fn find(v: &[f32], eps: f32) -> String { unsafe {
    let t = std::time::Instant::now(); let mut parts = vec![]; regions(|a, n| { let mut o = 0; while o < n { let k = (n - o).min(16 << 20); parts.push((a + o, k)); o += k; } }); let total: usize = parts.iter().map(|x| x.1).sum(); let next = AtomicUsize::new(0); let out = std::sync::Mutex::new(vec![]);
    std::thread::scope(|s| { for _ in 0..6 { s.spawn(|| { let mut b = vec![0u8; 16 << 20]; loop { let i = next.fetch_add(1, Relaxed); let Some(&(a, n)) = parts.get(i) else { break }; let mut got = 0; if ReadProcessMemory(GetCurrentProcess(), a, b.as_mut_ptr(), n, &mut got) == 0 { continue } let mut l = vec![]; for (k, c) in b[..got].chunks_exact(4).enumerate() { let x = f32::from_le_bytes(c.try_into().unwrap()); if v.iter().any(|y| (x - y).abs() <= eps) { l.push((a + k * 4, x)); } } if out.lock().unwrap().len() < 5_000_000 { out.lock().unwrap().extend(l); } } }); } });
    let mut h = out.into_inner().unwrap(); h.sort_by_key(|x| x.0); let n = h.len(); *HITS.lock().unwrap() = h; format!("{n} places in {} MB, {:.1} s", total >> 20, t.elapsed().as_secs_f32()) } }
/// A 32-bit number as it is, anywhere in the memory: at most 40 places, each with the 12 words from 8 before it.
pub fn seek(v: u32) -> String { unsafe {
    let base = GetModuleHandleW(std::ptr::null()) as usize; let mut o: Vec<usize> = vec![]; let mut b = vec![0u8; 16 << 20];
    regions(|a, n| { let mut p = 0; while p < n { let k = (n - p).min(b.len()); let mut got = 0; if ReadProcessMemory(GetCurrentProcess(), a + p, b.as_mut_ptr(), k, &mut got) != 0 { for (q, c) in b[..got].chunks_exact(4).enumerate() { if u32::from_le_bytes(c.try_into().unwrap()) == v { o.push(a + p + q * 4); } } } p += k; } });
    let mut s = format!("{} places", o.len()); for x in o.iter().take(40) { let mut w = [0u8; 48]; let mut got = 0; ReadProcessMemory(GetCurrentProcess(), x - 8, w.as_mut_ptr(), 48, &mut got); s += &format!(" | {}{:x}: {}", if *x >= base && *x < base + 0x3000_0000 { "exe " } else { "" }, x, w.chunks_exact(4).map(|c| format!("{:08x}", u32::from_le_bytes(c.try_into().unwrap()))).collect::<Vec<_>>().join(" ")); } s } }
pub fn refine(v: &[f32], eps: f32) -> String { unsafe { let mut h = HITS.lock().unwrap(); h.retain_mut(|x| { let mut b = [0u8; 4]; let mut got = 0; if ReadProcessMemory(GetCurrentProcess(), x.0, b.as_mut_ptr(), 4, &mut got) == 0 { return false } x.1 = f32::from_le_bytes(b); v.iter().any(|y| (x.1 - y).abs() <= eps) }); let base = GetModuleHandleW(std::ptr::null()) as usize;
    format!("{} left: {}", h.len(), h.iter().take(60).map(|x| if x.0 >= base && x.0 < base + 0x3000_0000 { format!("exe+{:x}={}", x.0 - base, x.1) } else { format!("{:x}={}", x.0, x.1) }).collect::<Vec<_>>().join(" ")) } }
/// One byte, reading as well as writing, instead of writes to four.
pub static READS: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);
static SEEN: std::sync::Mutex<Vec<(usize, usize, String)>> = std::sync::Mutex::new(vec![]); static WATCH: AtomicUsize = AtomicUsize::new(0);
/// Stop at every write to 4 bytes, on all threads (the CPU's own watch register); reports who wrote.
pub unsafe fn watch(a: usize) -> usize {
    WATCH.store(a, Relaxed); SEEN.lock().unwrap().clear(); let me = GetCurrentThreadId(); let h = CreateToolhelp32Snapshot(4, 0); let mut e = [0u32; 7]; e[0] = 28; let mut n = 0; let pid = GetCurrentProcessId(); let mut ok = Thread32First(h, &mut e);
    while ok != 0 { if e[3] == pid && e[2] != me { let t = OpenThread(0x5a, 0, e[2]); if !t.is_null() { SuspendThread(t); let mut c = Ctx([0; 1232]); let p = c.0.as_mut_ptr(); *(p.add(0x30) as *mut u32) = 0x10_0010; if GetThreadContext(t, &mut c) != 0 { *(p.add(0x48) as *mut usize) = a; *(p.add(0x70) as *mut usize) = if a != 0 { 0x1 | if READS.load(Relaxed) { 0x3 << 16 } else { 0xd << 16 } } else { 0 }; *(p.add(0x30) as *mut u32) = 0x10_0010; n += (SetThreadContext(t, &c) != 0) as usize; } ResumeThread(t); CloseHandle(t); } } ok = Thread32Next(h, &mut e); } CloseHandle(h); n
}
/// From the exception handler: was it our watch? The instruction after the writer is reported once per place.
pub unsafe fn hit(code: u32, addr: usize, ctx: *mut u8) -> bool {
    let d6 = ctx.add(0x68) as *mut usize; if code != 0x8000_0004 || WATCH.load(Relaxed) == 0 || *d6 & 1 == 0 { return false } *d6 = 0; let base = GetModuleHandleW(std::ptr::null()) as usize;
    if let Ok(mut s) = SEEN.try_lock() { if let Some(x) = s.iter_mut().find(|x| x.0 == addr) { x.1 += 1; } else if s.len() < 64 { let r = |i: usize| *(ctx.add(0x78 + 8 * i) as *const usize); let mut o = String::new(); for (i, n) in ["rax", "rcx", "rdx", "rbx", "rsp", "rbp", "rsi", "rdi", "r8", "r9", "r10", "r11", "r12", "r13", "r14", "r15"].iter().enumerate() { let _ = write!(o, " {n}={:x}", r(i)); }
        let sp = r(4) as *const usize; let mut k = 0; for i in 0..200 { let v = *sp.add(i); if v > base + 0x1000 && v < base + 0x11b_9d8d { let _ = write!(o, "{}{:x}", if k == 0 { " stack " } else { " " }, v - base); k += 1; if k > 9 { break } } } s.push((addr, 1, o)); } } true
}
pub unsafe fn writers() -> String { let base = GetModuleHandleW(std::ptr::null()) as usize; SEEN.lock().unwrap().iter().map(|(a, n, r)| format!("exe+{:x} x{n}{r}", a.wrapping_sub(base))).collect::<Vec<_>>().join(" ; ") }
