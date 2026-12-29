// SPDX-License-Identifier: GPL-2.0-or-later
//! Waiting without wineserver, for test players on a Mac (28 Dec 2026). Wine answers every semaphore, event and wait of the game from one single thread in another program: 26 us a turn, two processes woken for it. Measured in orbit: 12,000 releases and 14,000
//! waits a second in one copy, 97 of 100 of them from the game's job system, and more than half of what a copy cost.
//!  1. Semaphores the game makes for itself (exe imports CreateSemaphoreExW, no name, no attributes) are numbers in this process; who waits sleeps on the number (WaitOnAddress, which Wine 11.23 does on macOS with os_sync_wait_on_address: no server).
//!     So do the events of the game's own class for them; one that somebody waits on who may be called away becomes Wine's at that moment.
//!  2. The job system (exe+0x258000 .. 0x25d000): seven workers, each with a semaphore. Whoever puts one job into a queue wakes all of them, although only some may take from that queue; they find nothing and sleep again, for 1 ms at most, because a few
//!     jobs are put in without waking anybody. Here a job wakes one sleeping worker that may take it, and none is ever put in without that, so nobody has to look every millisecond.
//! Only in copies without a picture. D1_WAITS=0: off; 1: also on Windows (tests); 2: semaphores and events, not the jobs: cheap.rs "wake" does those; 3: all but the events. Under Wine without a word: 2, or 1 when D1_CHEAP leaves "wake" out. In the same matches on an M1 copies with 2 took 3 to 9 % less than copies with 1 (28 Dec 2026). D1_WAITSTAT=1: every 10 s in the log how often everything was called.
use super::super::*; use std::sync::atomic::{fence, AtomicBool, AtomicI32, Ordering::SeqCst};
#[link(name = "synchronization")] extern "system" { fn WaitOnAddress(a: *const c_void, cmp: *const c_void, n: usize, ms: u32) -> i32; fn WakeByAddressSingle(a: *const c_void); fn WakeByAddressAll(a: *const c_void); }
const FOREVER: u32 = u32::MAX; const TIMEOUT: u32 = 258; const FAILED: u32 = u32::MAX;
// ---- 1. semaphores
struct Sem { count: AtomicI32, sleep: AtomicI32, max: AtomicI32 }      // max 0: nobody's
const MANY: usize = 2048; static SEMS: [Sem; MANY] = [const { Sem { count: AtomicI32::new(0), sleep: AtomicI32::new(0), max: AtomicI32::new(0) } }; MANY];
/// Our handles are addresses in the list above; Wine's are small numbers, multiples of four.
fn ours(h: P) -> Option<&'static Sem> { let (a, n) = (SEMS.as_ptr() as usize, std::mem::size_of::<Sem>()); let d = (h as usize).wrapping_sub(a); (d < n * MANY && d % n == 0).then(|| &SEMS[d / n]) }
impl Sem {
    fn take(&self) -> bool { let mut c = self.count.load(SeqCst); while c > 0 { match self.count.compare_exchange_weak(c, c - 1, SeqCst, SeqCst) { Ok(_) => return true, Err(x) => c = x } } false }
    fn wait(&self, ms: u32) -> u32 {
        if self.take() { return 0 } if ms == 0 { return TIMEOUT } let t = std::time::Instant::now(); self.sleep.fetch_add(1, SeqCst);
        let r = loop { if self.take() { break 0 } let left = if ms == FOREVER { FOREVER } else { let d = std::time::Duration::from_millis(ms as u64).saturating_sub(t.elapsed()); if d.is_zero() { break TIMEOUT } d.as_micros().div_ceil(1000) as u32 }; let none = 0i32; unsafe { WaitOnAddress(self.count.as_ptr() as P, &none as *const i32 as P, 4, left); } };
        self.sleep.fetch_sub(1, SeqCst); r
    }
    /// What it was before, or None: more than allowed, nothing changed.
    fn give(&self, n: i32) -> Option<i32> {
        let m = self.max.load(Relaxed); let was = self.count.fetch_update(SeqCst, SeqCst, |c| c.checked_add(n).filter(|x| *x <= m)).ok()?; let s = self.sleep.load(SeqCst); for _ in 0..n.min(s) { unsafe { WakeByAddressSingle(self.count.as_ptr() as P); } } Some(was)
    }
}
// ---- 1b. events of the game's own class for them (exe+0x22eb50 makes them, exe+0x22eb70 .. 0x22ec20 are all that is ever done with them)
/// kernel: one of Wine's instead, from the first wait on that may be called away (the thread that reads files waits like that, on an event of its own).
struct Event { up: AtomicU32, sleep: AtomicI32, kind: AtomicU32, kernel: AtomicUsize }      // kind 0: nobody's, 1 goes down again by itself, 2 stays up
static EVENTS: [Event; MANY] = [const { Event { up: AtomicU32::new(0), sleep: AtomicI32::new(0), kind: AtomicU32::new(0), kernel: AtomicUsize::new(0) } }; MANY];
fn event(h: P) -> Option<&'static Event> { let (a, n) = (EVENTS.as_ptr() as usize, std::mem::size_of::<Event>()); let d = (h as usize).wrapping_sub(a); (d < n * MANY && d % n == 0).then(|| &EVENTS[d / n]) }
extern "system" { fn CreateEventW(a: P, manual: i32, up: i32, n: *const u16) -> P; } type One = unsafe extern "system" fn(P) -> i32;
impl Event {
    fn take(&self) -> bool { if self.kind.load(Relaxed) == 2 { self.up.load(SeqCst) == 1 } else { self.up.swap(0, SeqCst) == 1 } }
    unsafe fn wait(&self, ms: u32) -> u32 {
        let k = self.kernel.load(SeqCst); if k != 0 { return real::<Wait>(2)(k as P, ms) } if self.take() { return 0 } if ms == 0 { return TIMEOUT } let t = std::time::Instant::now(); self.sleep.fetch_add(1, SeqCst);
        let r = loop { if self.take() { break 0 } let left = if ms == FOREVER { FOREVER } else { let d = std::time::Duration::from_millis(ms as u64).saturating_sub(t.elapsed()); if d.is_zero() { break TIMEOUT } d.as_micros().div_ceil(1000) as u32 }; let none = 0u32; WaitOnAddress(self.up.as_ptr() as P, &none as *const u32 as P, 4, left); };
        self.sleep.fetch_sub(1, SeqCst); r
    }
    unsafe fn set(&self) -> i32 {
        let k = self.kernel.load(SeqCst); if k != 0 { return real::<One>(6)(k as P) }
        if self.up.swap(1, SeqCst) == 0 && self.sleep.load(SeqCst) > 0 { if self.kind.load(Relaxed) == 2 { WakeByAddressAll(self.up.as_ptr() as P); } else { WakeByAddressSingle(self.up.as_ptr() as P); } }
        fence(SeqCst); let k = self.kernel.load(SeqCst); if k != 0 && self.up.swap(0, SeqCst) == 1 { real::<One>(6)(k as P); } 1      // it became one of Wine's meanwhile: one of the two sees it
    }
    unsafe fn reset(&self) -> i32 { let k = self.kernel.load(SeqCst); if k != 0 { return real::<One>(7)(k as P) } self.up.store(0, SeqCst); 1 }
    unsafe fn give_up(&self) -> P {
        let k = self.kernel.load(SeqCst); if k != 0 { return k as P } let n = CreateEventW(std::ptr::null_mut(), (self.kind.load(Relaxed) == 2) as i32, 0, std::ptr::null()); if let Err(k) = self.kernel.compare_exchange(0, n as usize, SeqCst, SeqCst) { real::<One>(5)(n); return k as P }
        if self.up.swap(0, SeqCst) == 1 { real::<One>(6)(n); } if self.sleep.load(SeqCst) > 0 { l!("WAITS: an event became Wine's while somebody slept on it"); } n
    }
    unsafe fn close(&self) -> i32 { let k = self.kernel.swap(0, SeqCst); if k != 0 { real::<One>(5)(k as P); } if self.kind.swap(0, SeqCst) != 0 { 1 } else { SetLastError(6); 0 } }
}
/// In place of exe+0x22eb50 (stays up?, up now?): CreateEventA without name and attributes.
unsafe extern "system" fn make_event(manual: u8, up: u8) -> P {
    for e in &EVENTS { if e.kind.load(Relaxed) == 0 && e.kind.compare_exchange(0, 1 + (manual != 0) as u32, SeqCst, SeqCst).is_ok() { e.kernel.store(0, SeqCst); e.sleep.store(0, SeqCst); e.up.store((up != 0) as u32, SeqCst); return e as *const Event as P } } CreateEventW(std::ptr::null_mut(), manual as i32, up as i32, std::ptr::null())
}
unsafe fn events() -> bool {
    const MAKE: [u8; 14] = [0x44, 0x0f, 0xb6, 0xc2, 0x0f, 0xb6, 0xd1, 0x45, 0x33, 0xc9, 0x33, 0xc9, 0x48, 0xff]; let a = GetModuleHandleW(std::ptr::null()) as usize + 0x22eb50; if *(a as *const [u8; 14]) != MAKE { l!("WAITS: other code where events are made: {:x?}", *(a as *const [u8; 14])); return false } gamelog::detour(0x22eb50, make_event as *const () as usize)
}
static REAL: [AtomicUsize; 12] = [const { AtomicUsize::new(0) }; 12]; unsafe fn real<T: Copy>(i: usize) -> T { std::mem::transmute_copy(&REAL[i].load(Relaxed)) }
const NAMES: [&str; 14] = ["sem made", "sem released", "waits on ours", "waits on Wine's", "waits for several", "closed", "SetEvent", "ResetEvent", "Sleep", "SleepEx", "yields", "jobs put in", "workers woken", "workers looked for nothing"];
static COUNT: [AtomicU32; 14] = [const { AtomicU32::new(0) }; 14]; fn count(i: usize) { COUNT[i].fetch_add(1, Relaxed); }
unsafe extern "system" fn make(a: P, first: i32, max: i32, name: *const u16, fl: u32, acc: u32) -> P {
    count(0); if a.is_null() && name.is_null() && max > 0 && (0..=max).contains(&first) { for s in &SEMS { if s.max.load(Relaxed) == 0 && s.max.compare_exchange(0, max, SeqCst, SeqCst).is_ok() { s.sleep.store(0, SeqCst); s.count.store(first, SeqCst); SetLastError(0); return s as *const Sem as P } } }
    real::<unsafe extern "system" fn(P, i32, i32, *const u16, u32, u32) -> P>(0)(a, first, max, name, fl, acc)
}
unsafe extern "system" fn release(h: P, n: i32, was: *mut i32) -> i32 {
    let Some(s) = ours(h) else { return real::<unsafe extern "system" fn(P, i32, *mut i32) -> i32>(1)(h, n, was) }; count(1);
    if n <= 0 { SetLastError(87); return 0 } match s.give(n) { Some(w) => { if !was.is_null() { *was = w; } 1 } None => { SetLastError(298); 0 } }
}
type Wait = unsafe extern "system" fn(P, u32) -> u32; type WaitEx = unsafe extern "system" fn(P, u32, i32) -> u32;
unsafe extern "system" fn wait(h: P, ms: u32) -> u32 { if let Some(e) = event(h) { count(2); return e.wait(ms) } match ours(h) { Some(s) => { count(2); s.wait(ms) } None => { count(3); real::<Wait>(2)(h, ms) } } }
/// One who may be called away while waiting (a file that is done, `alertable`) is not to be on a semaphore of ours; no place in the game does it. If one did: in turns, so that both work.
unsafe extern "system" fn wait_ex(h: P, ms: u32, alert: i32) -> u32 {
    if let Some(e) = event(h) { if alert == 0 { count(2); return e.wait(ms) } count(3); return real::<WaitEx>(3)(e.give_up(), ms, alert) }
    let Some(s) = ours(h) else { count(3); return real::<WaitEx>(3)(h, ms, alert) }; count(2); if alert == 0 { return s.wait(ms) }
    static SAID: std::sync::Once = std::sync::Once::new(); SAID.call_once(|| l!("WAITS: an alertable wait on a semaphore, from {}", callers())); extern "system" { fn SleepEx(ms: u32, a: i32) -> u32; } let t = std::time::Instant::now();
    loop { if s.take() { return 0 } if SleepEx((ms != 0) as u32, 1) == 0xc0 { return 0xc0 } if ms != FOREVER && t.elapsed().as_millis() >= ms as u128 { return if s.take() { 0 } else { TIMEOUT } } }
}
/// The game's only wait for several (exe+0xe837e0) is on its own events. With one of our semaphores among them: refused aloud rather than wrongly answered.
unsafe extern "system" fn several(n: u32, h: *const P, all: i32, ms: u32, alert: i32) -> u32 {
    count(4); if !h.is_null() && std::slice::from_raw_parts(h, n.min(64) as usize).iter().any(|h| ours(*h).is_some() || event(*h).is_some()) { l!("WAITS: one of ours among several, from {}", callers()); SetLastError(6); return FAILED } real::<unsafe extern "system" fn(u32, *const P, i32, u32, i32) -> u32>(4)(n, h, all, ms, alert)
}
unsafe extern "system" fn close(h: P) -> i32 { count(5); if let Some(e) = event(h) { return e.close() } match ours(h) { Some(s) => if s.max.swap(0, SeqCst) != 0 { 1 } else { SetLastError(6); 0 }, None => real::<unsafe extern "system" fn(P) -> i32>(5)(h) } }
unsafe extern "system" fn set(h: P) -> i32 { count(6); if let Some(e) = event(h) { return e.set() } real::<unsafe extern "system" fn(P) -> i32>(6)(h) } unsafe extern "system" fn reset(h: P) -> i32 { count(7); if let Some(e) = event(h) { return e.reset() } real::<unsafe extern "system" fn(P) -> i32>(7)(h) }
unsafe extern "system" fn sleep(ms: u32) { count(8); real::<unsafe extern "system" fn(u32)>(8)(ms) } unsafe extern "system" fn sleep_ex(ms: u32, a: i32) -> u32 { count(9); real::<unsafe extern "system" fn(u32, i32) -> u32>(9)(ms, a) }
unsafe extern "system" fn yields() -> i32 { count(10); real::<unsafe extern "system" fn() -> i32>(10)() }
// ---- 2. the job system
/// Of its record: a flag for each of eight workers (1: has been woken; whoever sets it releases the semaphore), the workers themselves (0x30 bytes each; at +8 the numbers of the queues it takes from, one byte each, the first first, 0xff none), a job (16 bytes): bits, queue.
const FLAG: usize = 0x14080; const WORKER: usize = 0x19608; const JOB: usize = 0x10009;
/// So long a worker sleeps at most. Nothing is known that would need it: a net, and the end of the game goes through it (exe+0x25b510).
const NET: u32 = 25;
static PUT: [AtomicU32; 32] = [const { AtomicU32::new(0) }; 32];      // jobs put into each queue so far
struct Worker { sleeps: AtomicU32, takes: AtomicU32, seen: AtomicU32 } static W: [Worker; 8] = [const { Worker { sleeps: AtomicU32::new(0), takes: AtomicU32::new(0), seen: AtomicU32::new(0) } }; 8];
fn so_far(m: u32) -> u32 { let mut n = 0u32; let mut m = m; while m != 0 { n = n.wrapping_add(PUT[m.trailing_zeros() as usize].load(SeqCst)); m &= m - 1; } n }
/// In place of exe+0x259fe0: worker i has looked through its queues ten times and found nothing. It comes back when there may be something. What was put in since it began to look counts as well (`seen`), so nothing is missed between looking and sleeping:
/// it says that it sleeps and then looks at the numbers, the other side raises the number and then looks who sleeps.
unsafe extern "system" fn idle(m: usize, i: u32) {
    let i = i as usize & 7; let w = &W[i]; (*((m + FLAG + 4 * i) as *const AtomicU32)).store(1, SeqCst);      // stays 1: then nobody releases its semaphore any more
    let q = (*((m + WORKER + 0x30 * i) as *const AtomicUsize)).load(SeqCst); let takes = q.to_le_bytes().iter().filter(|b| **b < 32).fold(0u32, |a, b| a | 1 << b);
    let n = so_far(takes); if n != w.seen.swap(n, Relaxed) { return }
    w.takes.store(takes, SeqCst); w.sleeps.store(1, SeqCst); fence(SeqCst);
    if so_far(takes) == n { let one = 1u32; WaitOnAddress(w.sleeps.as_ptr() as P, &one as *const u32 as P, 4, NET); } if w.sleeps.swap(0, SeqCst) == 1 { count(13); } w.seen.store(so_far(takes), Relaxed);
}
/// In front of exe+0x25a0d0, the one place that puts a job that may run into its queue.
unsafe extern "system" fn put_in(m: usize, job: u32, state: u32) {
    let r = m + JOB + 16 * (job & 0xffff) as usize; let (bits, q) = (*(r as *const u8), *((r + 1) as *const u8)); FIRST.get().map(|f| f(m, job, state)); if bits & 0x20 != 0 { return }      // 0x20: it is only to be over; those that waited for it come here themselves
    let q = (q as usize + (bits >> 3 & 1) as usize) & 31; count(11); PUT[q].fetch_add(1, SeqCst); fence(SeqCst);
    for w in &W { if w.sleeps.load(SeqCst) == 1 && w.takes.load(SeqCst) >> q & 1 == 1 && w.sleeps.compare_exchange(1, 0, SeqCst, SeqCst).is_ok() { count(12); WakeByAddressSingle(w.sleeps.as_ptr() as P); return } }
}
type PutIn = unsafe extern "system" fn(usize, u32, u32); static FIRST: std::sync::OnceLock<PutIn> = std::sync::OnceLock::new();
unsafe fn jobs() -> bool {
    const IDLE: [u8; 19] = [0x48, 0x89, 0x5c, 0x24, 8, 0x57, 0x48, 0x83, 0xec, 0x20, 0x8b, 0xda, 0x48, 0x8d, 0xb9, 0x80, 0x40, 1, 0]; const IN: [u8; 17] = [0x48, 0x83, 0xec, 0x68, 0x44, 0x0f, 0xb7, 0xda, 0x4c, 0x8b, 0xd1, 0x41, 0x8b, 0xc3, 0x45, 0x8b, 0xcb];
    let b = GetModuleHandleW(std::ptr::null()) as usize; let (i, p) = (b + 0x259fe0, b + 0x25a0d0); if *(i as *const [u8; 19]) != IDLE || *(p as *const [u8; 17]) != IN { l!("WAITS: other code in the job system: {:x?} {:x?}", *(i as *const [u8; 19]), *(p as *const [u8; 17])); return false }
    let t = VirtualAlloc(std::ptr::null_mut(), 0x1000, 0x3000, 0x40) as *mut u8; if t.is_null() || !cheap::workers_are(cheap::WAITS) { l!("WAITS: the workers belong to cheap.rs"); return false } std::ptr::copy_nonoverlapping(IN.as_ptr(), t, 17); *(t.add(17) as *mut [u8; 6]) = [0xff, 0x25, 0, 0, 0, 0]; (t.add(23) as *mut usize).write_unaligned(p + 17);
    let _ = FIRST.set(std::mem::transmute::<*mut u8, PutIn>(t)); gamelog::detour(0x25a0d0, put_in as *const () as usize) && gamelog::detour(0x259fe0, idle as *const () as usize)
}
/// The console's graphics driver has a thread of its own that it wakes for every packet; its imports are looked through when it is loaded (lib.rs s_LoadLibraryExW).
static DRIVER: AtomicBool = AtomicBool::new(false);
unsafe extern "system" fn event_a(a: P, manual: i32, up: i32, n: *const c_char) -> P { if a.is_null() && n.is_null() { return make_event((manual != 0) as u8, (up != 0) as u8) } extern "system" { fn CreateEventA(a: P, m: i32, u: i32, n: *const c_char) -> P; } CreateEventA(a, manual, up, n) }
pub unsafe fn driver() {
    if !DRIVER.load(Relaxed) { return } let u = GetModuleHandleW(w("umd.dll").as_ptr()) as usize; if u == 0 { return } static ONCE: std::sync::Once = std::sync::Once::new();
    // whoever gets a handle must know ours first: all or none
    ONCE.call_once(|| { let l = [(c"SetEvent", set as *const () as usize), (c"WaitForSingleObject", wait as *const () as usize), (c"CloseHandle", close as *const () as usize), (c"CreateEventA", event_a as *const () as usize)]; let at = l.map(|x| hooks::slot(u, "kernelx.dll", x.0)); let ok = at.iter().all(|a| a.is_some());
        if ok { for (a, (_, f)) in at.iter().zip(l) { let a = a.unwrap(); let mut o = 0; if VirtualProtect(a as P, 8, 4, &mut o) != 0 { *a = f; VirtualProtect(a as P, 8, o, &mut o); } } } l!("WAITS: the driver's events {}", if ok { "ours" } else { "stay the system's" }); });
}
/// Is this copy one of those? wine: under Wine.
pub unsafe fn install(wine: bool) {
    static ONCE: AtomicBool = AtomicBool::new(false); let stat = env("D1_WAITSTAT").is_some(); let way = env("D1_WAITS").and_then(|x| x.parse().ok()).unwrap_or(if !wine { 0u32 } else if cheap::wants("wake") { 2 } else { 1 }); if env("D1_NO_RENDER").is_none() || way == 0 && !stat || ONCE.swap(true, Relaxed) { return }
    let hook = |i: usize, n: &CStr, f: usize| hooks::hook_one("kernelx.dll", n, f, &REAL[i]);
    hook(1, c"ReleaseSemaphore", release as *const () as usize); hook(2, c"WaitForSingleObject", wait as *const () as usize); hook(3, c"WaitForSingleObjectEx", wait_ex as *const () as usize); hook(4, c"WaitForMultipleObjectsEx", several as *const () as usize); hook(5, c"CloseHandle", close as *const () as usize); hook(6, c"SetEvent", set as *const () as usize); hook(7, c"ResetEvent", reset as *const () as usize);
    let all = REAL[1..8].iter().all(|r| r.load(Relaxed) != 0); if way != 0 && all { hook(0, c"CreateSemaphoreExW", make as *const () as usize); }      // the last one: a handle of ours must be known everywhere before there is one
    let e = (way == 1 || way == 2) && all && events(); DRIVER.store(e, Relaxed); let j = (way == 1 || way == 3) && jobs(); l!("WAITS: events {}, semaphores {}, jobs {}", if e { "ours" } else { "the system's" }, if REAL[0].load(Relaxed) != 0 { "ours" } else { "the system's" }, if j { "wake one worker" } else { "as ever" });
    if stat { for (i, n, f) in [(8, c"Sleep", sleep as *const () as usize), (9, c"SleepEx", sleep_ex as *const () as usize), (10, c"SwitchToThread", yields as *const () as usize)] { hook(i, n, f); }
        std::thread::spawn(|| loop { std::thread::sleep(std::time::Duration::from_secs(10)); l!("WAITS a second: {}", COUNT.iter().zip(NAMES).map(|(c, n)| (c.swap(0, Relaxed), n)).filter(|x| x.0 > 0).map(|(c, n)| format!("{n} {:.1}", c as f32 / 10.0)).collect::<Vec<_>>().join(", ")); }); }
}
#[cfg(test)] mod tests { use super::*; use std::time::{Duration, Instant};
    fn sem(first: i32, max: i32) -> P { unsafe { let h = make(std::ptr::null_mut(), first, max, std::ptr::null(), 0, 0x1f0003); assert!(ours(h).is_some()); h } }
    /// The same questions to Windows' own semaphore and to ours.
    #[test] fn as_windows_does_it() { unsafe {
        extern "system" { fn CreateSemaphoreExW(a: P, f: i32, m: i32, n: *const u16, fl: u32, acc: u32) -> P; fn ReleaseSemaphore(h: P, n: i32, w: *mut i32) -> i32; fn WaitForSingleObject(h: P, ms: u32) -> u32; fn CloseHandle(h: P) -> i32; }
        REAL[0].store(CreateSemaphoreExW as *const () as usize, Relaxed); let (a, b) = (CreateSemaphoreExW(std::ptr::null_mut(), 1, 3, std::ptr::null(), 0, 0x1f0003), sem(1, 3)); assert!(ours(a).is_none());
        for (n, ms) in [(0, 0), (0, 0), (2, 0), (2, 0), (1, 5), (9, 0), (3, 0), (0, 0), (0, 3), (1, 0), (-1, 0), (3, 9), (0, 0), (0, 0), (0, 20)] { let (mut x, mut y) = (-7, -7); if n != 0 { SetLastError(0); let r = ReleaseSemaphore(a, n, &mut x); let e = GetLastError(); SetLastError(0); assert_eq!((release(b, n, &mut y), GetLastError()), (r, e), "{n}"); assert_eq!(x, y); } assert_eq!(wait(b, ms), WaitForSingleObject(a, ms), "{n} {ms}"); assert_eq!(wait_ex(b, 0, 0), WaitForSingleObject(a, 0)); }
        assert_eq!((close(b), close(b)), (1, 0)); CloseHandle(a); assert!(make(std::ptr::null_mut(), 4, 3, std::ptr::null(), 0, 0x1f0003).is_null());
        let c = sem(0, 1); let t = Instant::now(); assert_eq!(wait(c, 30), TIMEOUT); assert!((29..200).contains(&t.elapsed().as_millis()), "{:?}", t.elapsed()); close(c);
    } }
    #[test] fn events_as_windows_does_them() { unsafe {
        extern "system" { fn SetEvent(h: P) -> i32; fn ResetEvent(h: P) -> i32; fn WaitForSingleObject(h: P, ms: u32) -> u32; fn WaitForSingleObjectEx(h: P, ms: u32, a: i32) -> u32; fn CloseHandle(h: P) -> i32; }
        for (i, f) in [(2, WaitForSingleObject as *const () as usize), (3, WaitForSingleObjectEx as *const () as usize), (5, CloseHandle as *const () as usize), (6, SetEvent as *const () as usize), (7, ResetEvent as *const () as usize)] { REAL[i].store(f, Relaxed); }
        for manual in [0u8, 1] { for up in [0u8, 1] { for alert in [99, 3] { let (a, b) = (CreateEventW(std::ptr::null_mut(), manual as i32, up as i32, std::ptr::null()), make_event(manual, up)); assert!(event(b).is_some());
            for (i, what) in [0, 0, 1, 0, 0, 1, 1, 0, 2, 0, 1, 2, 0, 0, 1, 0].into_iter().enumerate() { match what { 1 => assert_eq!(set(b), SetEvent(a)), 2 => assert_eq!(reset(b), ResetEvent(a)), _ if i >= alert => assert_eq!(wait_ex(b, 0, 1), WaitForSingleObjectEx(a, 0, 1), "{manual} {up} {i}"), _ => assert_eq!(wait(b, 0), WaitForSingleObject(a, 0), "{manual} {up} {i}") } } assert_eq!((close(b), close(b)), (1, 0)); CloseHandle(a); } } }
        // to and fro, 20,000 times, each waits for the other; and one that stays up lets everybody go
        let (a, b) = (make_event(0, 0) as usize, make_event(0, 0) as usize); std::thread::scope(|s| { s.spawn(move || for _ in 0..20_000 { assert_eq!(wait(a as P, 5000), 0); set(b as P); }); s.spawn(move || for i in 0..20_000 { set(a as P); assert_eq!(if i % 2 == 0 { wait(b as P, FOREVER) } else { wait(b as P, 5000) }, 0); }); });
        let m = make_event(1, 0) as usize; std::thread::scope(|s| { for _ in 0..5 { s.spawn(move || assert_eq!(wait(m as P, 5000), 0)); } std::thread::sleep(Duration::from_millis(20)); set(m as P); });
        let t = Instant::now(); assert_eq!(wait(a as P, 30), TIMEOUT); assert!(t.elapsed().as_millis() >= 29); for h in [a, b, m] { close(h as P); }
        // one thread sets while another turns it into Wine's: never lost
        for _ in 0..300 { let e = make_event(0, 0) as usize; std::thread::scope(|s| { s.spawn(move || set(e as P)); s.spawn(move || assert_eq!(wait_ex(e as P, 3000, 1), 0)); }); close(e as P); }
    } }
    /// Four give, four take, some with a limit: nothing is lost and nothing is there twice.
    #[test] fn none_is_lost() {
        let h = sem(0, 1 << 30) as usize; let got = AtomicU32::new(0); const N: u32 = 40_000;
        std::thread::scope(|s| { for k in 0..4 { let got = &got; s.spawn(move || unsafe { for i in 0..N { release(h as P, 1, std::ptr::null_mut()); if (i + k) % 512 == 0 { std::thread::sleep(Duration::from_micros(200)); } } }); s.spawn(move || unsafe { let mut n = 0; while n < N { if wait(h as P, if k & 1 == 0 { FOREVER } else { 1 }) == 0 { n += 1; got.fetch_add(1, Relaxed); } } }); } });
        assert_eq!(got.load(Relaxed), 4 * N); unsafe { assert_eq!(wait(h as P, 0), TIMEOUT); close(h as P); }
    }
    /// Workers and those who put in, with a queue of our own in place of the game's: every job is done, and soon although nobody looks by himself.
    #[test] fn every_job_is_done() {
        use std::{collections::VecDeque, sync::Mutex}; static Q: [Mutex<VecDeque<Instant>>; 12] = [const { Mutex::new(VecDeque::new()) }; 12]; static LONG: AtomicU32 = AtomicU32::new(0); static DONE: AtomicU32 = AtomicU32::new(0);
        unsafe extern "system" fn first(m: usize, job: u32, _: u32) { let q = *((m + JOB + 1 + 16 * job as usize) as *const u8); Q[q as usize].lock().unwrap().push_back(Instant::now()); } let _ = FIRST.set(first);
        let mut mem = vec![0u64; 0x19800 / 8]; let m = mem.as_mut_ptr() as usize; for j in 0..12 { unsafe { *((m + JOB + 1 + 16 * j) as *mut u8) = j as u8; } }
        let takes: [[u8; 8]; 7] = [[9, 8, 255, 255, 255, 255, 255, 255], [7, 6, 5, 4, 3, 2, 1, 0], [7, 6, 5, 4, 3, 2, 1, 0], [7, 6, 5, 4, 3, 2, 1, 0], [7, 6, 5, 4, 3, 2, 1, 0], [11, 10, 255, 255, 255, 255, 255, 255], [11, 10, 255, 255, 255, 255, 255, 255]]; for (i, t) in takes.iter().enumerate() { unsafe { *((m + WORKER + 0x30 * i) as *mut [u8; 8]) = *t; } }
        const N: u32 = 20_000; let end = AtomicBool::new(false); std::thread::scope(|s| {
            for (i, t) in takes.iter().enumerate() { let end = &end; s.spawn(move || while !end.load(Relaxed) { unsafe { idle(m, i as u32); } while let Some(a) = t.iter().filter(|q| **q < 12).find_map(|q| Q[*q as usize].lock().unwrap().pop_front()) { LONG.fetch_max(a.elapsed().as_micros() as u32, Relaxed); DONE.fetch_add(1, Relaxed); } }); }
            let l: Vec<_> = (0..3).map(|k| s.spawn(move || for i in 0..N { unsafe { put_in(m, (i * 7 + k) % 12, 2); } if i % 16 == 0 { std::thread::sleep(Duration::from_micros(50)); } })).collect(); for t in l { t.join().unwrap(); } let t = Instant::now(); while DONE.load(Relaxed) < 3 * N && t.elapsed().as_secs() < 5 { std::thread::sleep(Duration::from_millis(1)); } end.store(true, Relaxed); });
        assert_eq!(DONE.load(Relaxed), 3 * N); println!("the longest a job lay: {} us; woken {}, for nothing {}", LONG.load(Relaxed), COUNT[12].load(Relaxed), COUNT[13].load(Relaxed));
    }
}
