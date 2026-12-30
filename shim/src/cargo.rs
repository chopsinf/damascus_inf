//! What is loaded into the heap for pictures and shapes of a copy without a picture (27 Dec 2026): every memcpy of the game into it, by caller and size. D1_CARGO=1 writes a table every ten seconds. Only measuring.
use super::*; use std::collections::BTreeMap;
type Copy = unsafe extern "system" fn(*mut u8, *const u8, usize) -> *mut u8; static REAL: AtomicUsize = AtomicUsize::new(0); const HEAP: std::ops::Range<usize> = 0x10_4642_0000..0x10_e642_0000;
/// Where that heap lies in this copy: wherever the game's reservation of exactly this size came to lie. Nearly always the same place, higher with D1_HIGH; but should something else be in the way, mem::low goes on to the next place, on Windows too (30 Dec 2026: one start of 8 on the Razer, 0xa0000000 higher; everything that comes later lies as much higher).
static AT: AtomicUsize = AtomicUsize::new(0);
pub fn heap() -> std::ops::Range<usize> { let a = AT.load(Relaxed); if a != 0 { return a..a + (HEAP.end - HEAP.start) } let s = mem::shift(); HEAP.start + s..HEAP.end + s }
/// How much higher than usual the heap lies, and with it what the game loads behind it: for whoever looks for something in a fixed stretch of memory.
pub fn moved() -> usize { if aid() == 2 { return mem::shift() } over(heap().start) }
/// D1_TEST_HEAP, only for tests: 1: something else lies where the heap usually comes to lie (mem::low), so that it goes one place further on, as it did once by itself; 2: the same, and the searches look where they looked before 30 Dec 2026 (they find nothing then).
pub fn aid() -> u8 { static A: std::sync::OnceLock<u8> = std::sync::OnceLock::new(); *A.get_or_init(|| env("D1_TEST_HEAP").and_then(|x| x.parse().ok()).unwrap_or(0)) }
/// The first time the game asks for this heap, and only with that aid: is its usual place to be taken from it?
pub fn in_its_way(n: usize) -> bool { static DONE: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false); aid() != 0 && first(n, 0) && !DONE.swap(true, Relaxed) }
fn over(start: usize) -> usize { start.saturating_sub(HEAP.start) }
#[test] fn a_heap_that_lies_higher_takes_the_search_along() { assert_eq!(over(HEAP.start), 0); assert_eq!(over(0x10_e643_0000), 0xa001_0000); assert!(first(0xa000_0000, 0) && !first(0x1000, 0) && !first(0xa000_0000, 0x10_e643_0000)); }
/// Is this the game's reservation of that heap, and the first of it?
fn first(n: usize, at: usize) -> bool { n == HEAP.end - HEAP.start && at == 0 }
pub fn reserved(a: usize, n: usize) { if first(n, AT.load(Relaxed)) { if a != heap().start { l!("CARGO: the heap lies at {a:#x}, not at {:#x}", heap().start); } AT.store(a, Relaxed); } }
static SEEN: std::sync::Mutex<BTreeMap<(usize, usize, u32), (u64, u64)>> = std::sync::Mutex::new(BTreeMap::new());
/// Where the game's own table of imported functions holds this one.
pub unsafe fn slot(dll: &str, name: &str) -> Option<*mut usize> {
    let b = GetModuleHandleW(std::ptr::null()) as usize; let d = |o: usize| *((b + o) as *const u32) as usize; let s = |o: usize| cs((b + o) as *const c_char).to_string(); let mut i = d(d(0x3c) + 24 + 112 + 8);
    while d(i + 12) != 0 { if s(d(i + 12)).eq_ignore_ascii_case(dll) { let (n, a) = (if d(i) != 0 { d(i) } else { return None }, d(i + 16)); let mut k = 0; loop { let v = *((b + n + k * 8) as *const u64); if v == 0 { return None } if v >> 63 == 0 && s(v as usize + 2) == name { return Some((b + a + k * 8) as *mut usize) } k += 1; } } i += 20; } None
}
unsafe extern "system" fn copy(d: *mut u8, s: *const u8, n: usize) -> *mut u8 {
    if heap().contains(&(d as usize)) || heap().contains(&(s as usize)) { let base = GetModuleHandleW(std::ptr::null()) as usize; let mut st = [std::ptr::null_mut::<c_void>(); 6]; let got = CaptureStackBackTrace(1, 6, st.as_mut_ptr(), std::ptr::null_mut()) as usize; let who = |i: usize| if i < got { (st[i] as usize).wrapping_sub(base) } else { 0 };
        let way = if heap().contains(&(d as usize)) { 0 } else { 1 << 31 }; if let Ok(mut l) = SEEN.lock() { let e = l.entry((who(0), who(1), way | (n.max(1).ilog2()))).or_default(); e.0 += 1; e.1 += n as u64; } }
    std::mem::transmute::<usize, Copy>(REAL.load(Relaxed))(d, s, n)
}
/// Pieces of this size and more (pictures, shapes) are not stored in a copy without a picture: nobody reads them there. The small ones (descriptions, shaders) are, the driver reads those while loading.
static BIG: AtomicU32 = AtomicU32::new(0x1_0000); /* MB stored, MB left out, tidied for real, tidying left out (KB), and with D1_CARGODROP: dropped instead of moved, its old place given back */ static SUM: [AtomicUsize; 6] = [const { AtomicUsize::new(0) }; 6];
#[repr(C)] struct Place { to: usize, size: u32, from: u32 } #[repr(C)] struct Load { i: u32, n: u32, pos: u32, x: u32, l: *const Place }
/// D1_CARGODROP=1 (`cargo 0/1` on the live link): what was loaded into the heap longer ago than AGE seconds (D1_CARGOAGE, 20) is dropped as soon as the tidying wants to move it. The driver reads the small descriptions while loading, afterwards nobody
/// does (27 Dec 2026, who.py), yet a copy moved 33 GB of them about in one session, and its heap took 110 to 270 MB. By megabyte of the heap: when something was stored there last, in seconds since the start, 0 never.
static DROP: AtomicU32 = AtomicU32::new(0); static AGE: AtomicU32 = AtomicU32::new(20); static WROTE: [AtomicU32; (HEAP.end - HEAP.start) >> 20] = [const { AtomicU32::new(0) }; (HEAP.end - HEAP.start) >> 20];
fn clock() -> u32 { static T: std::sync::OnceLock<std::time::Instant> = std::sync::OnceLock::new(); T.get_or_init(std::time::Instant::now).elapsed().as_secs() as u32 + 1 }
fn megabytes(a: usize, n: usize) -> &'static [AtomicU32] { let s = heap().start; let m = |x: usize| (x - s) >> 20; &WROTE[m(a)..(m(a + n.max(1) - 1) + 1).min(WROTE.len())] }
fn stored(a: usize, n: usize, t: u32) { for w in megabytes(a, n) { w.fetch_max(t, Relaxed); } }
fn last(a: usize, n: usize) -> u32 { megabytes(a, n).iter().map(|w| w.load(Relaxed)).max().unwrap_or(0) }
pub fn told(on: Option<u32>) -> String { if let Some(x) = on { DROP.store((x != 0) as u32, Relaxed); } let s = |i: usize| SUM[i].load(Relaxed) >> 20; format!("dropping {}: {} MB stored, {} MB moved, {} MB dropped, {} MB given back", DROP.load(Relaxed), s(0), s(2), s(4), s(5)) }
/// The whole pages in here go back to Windows, if they would come again by a touch. How many bytes went.
unsafe fn give(a: usize, end: usize) -> usize {
    let (a, e) = ((a + 0xfff) & !0xfff, end & !0xfff); if e <= a || !mem::comes_back(a, e) { return 0 } let mut q = [0usize; 6]; let (mut p, mut n) = (a, 0);
    while p < e { if VirtualQuery(p as P, q.as_mut_ptr() as P, 48) == 0 { break } let z = (q[0] + q[3]).min(e); if q[4] as u32 == 0x1000 { VirtualFree(p as P, z - p, 0x4000); mem::gone(p, z); n += z - p; } p = z; } n
}
/// Whoever stores into the heap holds this for reading; the sweep, which gives memory back, alone.
static STORING: std::sync::RwLock<()> = std::sync::RwLock::new(());
/// D1_CHEAP "sweep": what was stored longer ago than AGE seconds goes back at once, not only when the tidying comes to it: some 100 MB of the 850 a copy holds. For eleven copies on a Mac with 16 GB, where memory is what ends first (28 Dec 2026).
unsafe fn sweep() -> usize {
    let (h, now, mut n) = (heap(), clock(), 0); for i in 1..WROTE.len() { let t = WROTE[i].load(Relaxed); if t == 0 || t + AGE.load(Relaxed) >= now { continue }
        let _alone = STORING.write().unwrap_or_else(|e| e.into_inner()); if WROTE[i].load(Relaxed) != t { continue } WROTE[i].store(0, Relaxed); n += give(h.start + (i << 20), (h.start + ((i + 1) << 20)).min(h.end)); } n
}
/// exe+0x27cbf0: the next stretch of what is being read goes to the places it belongs to.
unsafe extern "system" fn spread(src: *const u8, n: u32, d: *mut Load) {
    let _with = STORING.read().unwrap_or_else(|e| e.into_inner()); let d = &mut *d; let (pos, end) = (d.pos, n.wrapping_add(d.pos)); while d.i < d.n {
        let p = &*d.l.add(d.i as usize); let stop = p.size.wrapping_add(p.from); if p.from > end || stop < pos { break } let a = pos.max(p.from); let k = end.min(stop) - a; let to = p.to + (a - p.from) as usize; let out = p.size >= BIG.load(Relaxed) && heap().contains(&p.to);
        if !out { std::ptr::copy(src.add((a - pos) as usize), to as *mut u8, k as usize); } if heap().contains(&p.to) { if !out && k > 0 { stored(to, k as usize, clock()); } SUM[out as usize].fetch_add(k as usize, Relaxed); }
        if stop <= end { d.i += 1; } if stop > end { break } } d.pos = d.pos.wrapping_add(n);
}
/// exe+0x845c40: the game's tidying moves a block. What was never stored is not moved either, and the memory where it would go is given back.
unsafe extern "system" fn tidy(to: usize, from: usize, n: u32) {
    let _with = STORING.read().unwrap_or_else(|e| e.into_inner()); let n = n as usize & !0xff; if n == 0 { return } if !heap().contains(&to) || !heap().contains(&from) || to < from + n && from < to + n { std::ptr::copy(from as *const u8, to as *mut u8, n); return }
    let mut o = 0; while o < n { let mut m = [0usize; 6]; if VirtualQuery((from + o) as P, m.as_mut_ptr() as P, 48) == 0 { return } let k = (m[0] + m[3] - from - o).min(n - o);
        let there = m[4] as u32 == 0x1000; let when = if there { last(from + o, k) } else { 0 }; let old = there && DROP.load(Relaxed) != 0 && when + AGE.load(Relaxed) < clock();
        if there && !old { mem::need(to + o, k); std::ptr::copy_nonoverlapping((from + o) as *const u8, (to + o) as *mut u8, k); stored(to + o, k, when); SUM[2].fetch_add(k, Relaxed); }
        else { give(to + o, to + o + k); if old { SUM[4].fetch_add(k, Relaxed); SUM[5].fetch_add(give(from + o, from + o + k), Relaxed); } else { SUM[3].fetch_add(k, Relaxed); } } o += k; }
}
static BY: std::sync::Mutex<BTreeMap<(usize, usize), u32>> = std::sync::Mutex::new(BTreeMap::new());
/// Whose touch made a piece of the heap real (D1_CARGO=1). Called in the exception handler: no waiting for the lock.
pub unsafe fn touched(at: usize, _x: usize) { mem::FETCHED[0].fetch_add(1, Relaxed); if env_on() { if let Ok(mut l) = BY.try_lock() { let b = GetModuleHandleW(std::ptr::null()) as usize; *l.entry((at.wrapping_sub(b), 0)).or_default() += 1; } } }
fn env_on() -> bool { static ON: std::sync::OnceLock<bool> = std::sync::OnceLock::new(); *ON.get_or_init(|| env("D1_CARGO").is_some()) }
unsafe fn lead(rva: usize, to: usize, was: &[u8]) -> bool {
    let a = GetModuleHandleW(std::ptr::null()) as usize + rva; if std::slice::from_raw_parts(a as *const u8, was.len()) != was { l!("CARGO: other code at {rva:x}"); return false }
    let mut o = 0; if VirtualProtect(a as P, 14, 0x40, &mut o) == 0 { return false } *(a as *mut [u8; 6]) = [0xff, 0x25, 0, 0, 0, 0]; ((a + 6) as *mut usize).write_unaligned(to); VirtualProtect(a as P, 14, o, &mut o); mouse::fresh(a, 14); true
}
/// D1_CARGOKEEP=1: store everything, as before.
unsafe fn leave_out() {
    if env("D1_CARGOKEEP").is_some() { return } clock(); DROP.store(env("D1_CARGODROP").is_some_and(|x| x != "0") as u32, Relaxed); if let Some(n) = env("D1_CARGOAGE").and_then(|x| x.parse().ok()) { AGE.store(n, Relaxed); } if !lead(0x27cbf0, spread as *const () as usize, &[0x48, 0x89, 0x5c, 0x24, 0x18, 0x48, 0x89, 0x6c, 0x24, 0x20, 0x48, 0x89, 0x54, 0x24, 0x10]) { return } let t = lead(0x845c40, tidy as *const () as usize, &[0x4c, 0x8b, 0xdc, 0x48, 0x81, 0xec, 0xa8, 0, 0, 0]); l!("CARGO: big pieces are left out, tidying {t}");
    // exe+0x89cd00 puts the armour's pictures together, a quarter GB of them: "nothing to do" (its own way out) instead of asking how many
    let a = GetModuleHandleW(std::ptr::null()) as usize + 0x89cd2e; if *(a as *const [u8; 6]) == [0x0f, 0x84, 0x23, 4, 0, 0] { let mut o = 0; VirtualProtect(a as P, 2, 0x40, &mut o); *(a as *mut [u8; 2]) = [0x90, 0xe9]; VirtualProtect(a as P, 2, o, &mut o); mouse::fresh(a, 2); l!("CARGO: no armour pictures"); } else { l!("CARGO: other code at 89cd2e: {:x?}", *(a as *const [u8; 6])); }
    std::thread::spawn(|| loop { std::thread::sleep(std::time::Duration::from_secs(5)); if DROP.load(Relaxed) != 0 && cheap::on("sweep") { let n = sweep(); SUM[5].fetch_add(n, Relaxed); if n >> 20 > 9 { l!("CARGO: {} MB given back at once", n >> 20); } } });
    std::thread::spawn(|| loop { std::thread::sleep(std::time::Duration::from_secs(30)); let s = |i: usize| SUM[i].load(Relaxed) >> 20; l!("CARGO: {} MB stored, {} MB left out; tidied {} MB, not needed {} MB, dropped {} MB, given back {} MB; fetched {} by touch, {} for Windows {:x?}", s(0), s(1), s(2), s(3), s(4), s(5), mem::FETCHED[0].load(Relaxed), mem::FETCHED[1].load(Relaxed), BY.lock().map(|l| l.iter().map(|(k, v)| (k.0, *v)).collect::<Vec<_>>()).unwrap_or_default()); });
}
#[link(name = "kernel32")] extern "system" { #[link_name = "RtlCaptureStackBackTrace"] fn CaptureStackBackTrace(skip: u32, n: u32, out: *mut P, hash: *mut u32) -> u16; }
pub unsafe fn install() {
    if !mem::sparing() { return } leave_out(); if env("D1_CARGO").is_none() { return } let Some(p) = slot("MSVCR110.dll", "memcpy") else { return l!("CARGO: no memcpy") }; REAL.store(*p, Relaxed); let mut o = 0; VirtualProtect(p as P, 8, 4, &mut o); *p = copy as *const () as usize; VirtualProtect(p as P, 8, o, &mut o); l!("CARGO: watching");
    std::thread::spawn(|| loop { std::thread::sleep(std::time::Duration::from_secs(10)); let l: Vec<_> = SEEN.lock().unwrap().iter().map(|(k, v)| (*k, *v)).collect(); let mut t = String::new(); for ((a, b, n), (c, m)) in l { let _ = write!(t, "\n  {} {a:x}<{b:x} 2^{} : {c} times {} KB", if n >> 31 == 0 { "into" } else { "from" }, n & 63, m >> 10); } l!("CARGO at {}{t}\nCARGO end", gamelog::latest()); });
}
