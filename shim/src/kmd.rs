//! Behaviour of the Xbox GPU kernel driver. Meanings come from reading umd.dll/d3d11_x.dll at each call site.
use super::*;
use std::sync::atomic::AtomicU64;
#[link(name = "kernel32")] extern "system" { fn QueryPerformanceCounter(v: *mut u64) -> i32; fn QueryPerformanceFrequency(v: *mut u64) -> i32; }
unsafe fn dw(p: usize, o: usize) -> u32 { ((p + o) as *const u32).read_unaligned() }
unsafe fn qw(p: usize, o: usize) -> u64 { ((p + o) as *const u64).read_unaligned() }
/// GPU clock: 100 MHz, the console's reference clock.
pub fn gpu_ticks() -> u64 { unsafe { let (mut a, mut f) = (0, 1); QueryPerformanceCounter(&mut a); QueryPerformanceFrequency(&mut f); (a as u128 * 100_000_000 / f as u128) as u64 } }
fn qpc() -> u64 { let mut a = 0; unsafe { QueryPerformanceCounter(&mut a) }; a }
/// Returns bytes written to the output buffer, or None when the request is not understood.
pub unsafe fn ioctl(code: u32, i: usize, il: usize, o: usize, ol: usize) -> Option<usize> {
    match code & 0xfff {
        0x190 | 0x194 if ol == 0 => Some(0),                       // open / close
        0x198 if il == 0x20 && ol == 0x18 => {                     // allocate {size, 0, flags, _, alignment or address}
            let (size, flags, al) = (qw(i, 0) as usize, dw(i, 0x10), qw(i, 0x18) as usize);
            // The driver wants this small block at a fixed GPU address; Windows can usually give that address too.
            let fixed = flags & 0x8000_0000 == 0;
            let p = if fixed { VirtualAlloc(al as P, size, 0x3000, 4) } else { mem::low(size, if al.is_power_of_two() { al } else { 0x10000 }, 0x3000, 4) } as usize;
            let (gpu, cpu) = if fixed && p == 0 { let q = mem::low(size, 0x10000, 0x3000, 4) as usize; l!("GPU block {al:#x} is elsewhere on the CPU: {q:#x}"); FIXED.store(q, Relaxed); (al, q) } else { (p, p) };
            if cpu == 0 { return None }
            *(o as *mut [u64; 3]) = [gpu as u64, cpu as u64, 0]; Some(0x18)
        }
        0x1b0 if il == 4 && ol == 0x10 => { let p = mem::low(0x10000, 0x10000, 0x3000, 4) as u64; *(o as *mut [u64; 2]) = [p, 0x10000]; Some(0x10) } // JPEG block registers: plain memory, no decoder behind it
        0x1f0 if ol == 0x10 => {                                   // two shared pages: display status, and 32 flip counters (umd+0x23802)
            let mut p = SHARED.load(Relaxed); if p == 0 { p = mem::low(0x10000, 0x10000, 0x3000, 4) as usize; SHARED.store(p, Relaxed); }
            *(o as *mut [u64; 2]) = [p as u64, p as u64 + 0x1000]; Some(0x10)
        }
        0x1ac if il == 0x418 => {                                  // map ESRAM pages {flags, va, count, u16 page[]}; unmap has flag 0x20000001
            let (fl, va, n) = (dw(i, 0), qw(i, 8) as usize, dw(i, 0x10) as usize);
            if fl & 1 == 0 && VirtualAlloc(va as P, n * 0x10000, 0x1000, 4).is_null() { l!("ESRAM map failed at {va:#x}"); return None } Some(0)
        }
        0x1a8 if ol == 4 => { *(o as *mut u32) = 0; Some(4) }      // device removed? no
        0x19c | 0x1c4 | 0x334 => Some(0),                          // power/priority, debug marker, unmap
        _ => None,
    }
}
/// CPU address backing the driver's fixed GPU block at 0x400000, when Windows could not place it there.
pub static FIXED: AtomicUsize = AtomicUsize::new(0);
pub static SHARED: AtomicUsize = AtomicUsize::new(0);
static FRAMES: AtomicU64 = AtomicU64::new(0);
pub fn frames() -> u64 { FRAMES.load(Relaxed) }
/// A step of the world while pictures are left out (seldom.rs).
pub fn passed() { FRAMES.fetch_add(1, Relaxed); }
pub unsafe fn syscall(n: usize, a: usize, b: usize, c: usize, d: usize) -> i32 {
    let note = |s: &str| l!("SYSCALL {:#x} {s} ({a:#x}, {b:#x}, {c:#x}, {d:#x})", 0x1000 + n);
    match n {
        0 => { if a != 0 { *(a as *mut u32) = 0; } 0 }              // frame statistics {count, entries}: none recorded
        1 => { note("tiled-resource table (empty)"); if a != 0 { *(a as *mut u64) = 0; } 0 }
        6 => { let (de, ce) = (qw(a, 0), qw(a, 8)); pm4::submit(de, ce); 0 }
        15 => {
            let k = if seldom::counting() { FRAMES.load(Relaxed) } else { FRAMES.fetch_add(1, Relaxed) + 1 }; late::beat();
            if k <= 3 || k % 300 == 0 { l!("PRESENT #{k}: {}", (0..56).map(|i| format!("{:08x}", dw(a, i * 4))).collect::<Vec<_>>().join(" ")); }
            // Frame descriptor: +0x10 surface address, +0x48 buffer slot. Showing one frame releases the one before it,
            // which the driver sees as a change in that slot's counter.
            pm4::present(qw(a, 0x10) & 0xff_ffff_ffff, dw(a, 0x20), dw(a, 0x28), k, dw(a, 0x48) as usize & 31); pace_flip();
            if b != 0 { *(b as *mut [u64; 2]) = [k, qpc()]; } seldom::shown(); 0
        }
        _ => { note("NOT IMPLEMENTED"); 0xC0000002u32 as i32 }
    }
}

fn pace_flip() {
    static NEXT: AtomicU64 = AtomicU64::new(0);
    // The display's pace: 60 Hz as on the console, faster when the game is set to be (pace.rs).
    let (now, due) = (gpu_ticks(), NEXT.load(Relaxed)); let step = 100_000_000 / if pace::rate() > 30 { pace::rate() as u64 * 4 } else { 60 }; // above 30 the game's own timer does it, and must be free to catch up
    if due > now { std::thread::sleep(std::time::Duration::from_nanos((due - now) * 10)); }
    NEXT.store(due.max(now) + step, Relaxed);
    static K: AtomicU64 = AtomicU64::new(0); pm4::frame_edge(K.fetch_add(1, Relaxed) + 1);
}
/// The frame is on its way to the screen: the one before it is free. The game takes this as "the GPU is past it" and uses its memory again, so it comes from whoever has worked through the frame.
pub fn flipped(slot: usize) { crate::vk::press::TOLD[1].fetch_add(1, std::sync::atomic::Ordering::Relaxed);
    static LAST: AtomicUsize = AtomicUsize::new(99);
    let prev = LAST.swap(slot, Relaxed); let p = SHARED.load(Relaxed);
    if prev != 99 && prev != slot && p != 0 { unsafe { AtomicU32::from_ptr((p + 0x1000 + prev * 4) as *mut u32).fetch_add(1, std::sync::atomic::Ordering::Release); } }
    // First page: the same kind of counter for the GPU's own wait (it waits for the value to change).
    if prev != 99 && prev != slot && p != 0 { unsafe { AtomicU32::from_ptr((p + prev * 4) as *mut u32).fetch_add(1, std::sync::atomic::Ordering::Release); } }
}
