// SPDX-License-Identifier: GPL-2.0-or-later
//! The character in the menus turned by one and the same angle for every picture in which the right stick was pushed (exe+0xa64e9b: angle = stick x the page's own speed, handed to
//! exe+0xa67d50, no time in it): right at the console's 30, twice as fast at 60, eight times at 240 (the user, 28 Dec 2026). The angle is taken by the time of the picture instead: exe+0xa64ea9 calls us.
//! The screen borders' page (exe+0xb970a0) adds the same way, stick x speed a picture; there the constant 1/32767 at exe+0xb97141 becomes a number of ours that goes with the time.
//! All the other sticks in menus were looked at and go by time already: the cursor (exe+0x9ac020), the maps and lists (exe+0xbc0600), cameras (exe+0x92a4ad, 0x95e124, 0x9602ee), holding to dismantle (exe+0x9d5ec4).
use super::*; use std::sync::{Mutex, atomic::AtomicI64}; use std::time::Instant;
static TURN: AtomicUsize = AtomicUsize::new(0);
/// The share of a console's picture (1/30 s) this one took. After a pause: as long as pictures are now. Never more than two of the console's.
fn share(gap: Option<f32>, rate: u32) -> f32 { let one = 30.0 / rate.max(1) as f32; match gap { Some(g) if g < 0.1 => (g * 30.0).clamp(0.0, 2.0), _ => one } }
/// The last reading of the input, and the share of the one before it to it. The menus get the sticks once with every reading; by the count of pictures handed to the chip it was a quarter too much at 120 (measured 28 Dec 2026).
static NOW: Mutex<(Option<Instant>, f32)> = Mutex::new((None, 1.0)); static CELL: AtomicI64 = AtomicI64::new(0);
fn now() -> f32 { NOW.lock().unwrap().1 }
/// With every reading of the input: the share of this picture, and with it the number the borders' page reckons with.
pub fn picture() { READS.fetch_add(1, Relaxed); let k = { let mut n = NOW.lock().unwrap(); let t = Instant::now(); *n = (Some(t), share(n.0.map(|b| (t - b).as_secs_f32()), pace::rate())); n.1 }; let c = CELL.load(Relaxed) as *mut f32; if !c.is_null() { unsafe { *c = k / 32767.0; } } }
/// The angles since last asked (`turns` on the live link): as given now, and as the game had it before.
static READS: AtomicU32 = AtomicU32::new(0); static SUM: Mutex<[f32; 2]> = Mutex::new([0.0; 2]); pub fn told() -> String { let s = std::mem::take(&mut *SUM.lock().unwrap()); format!("turned {:.4}, without the clock {:.4}; {} readings of the input", s[0], s[1], READS.swap(0, Relaxed)) }
unsafe extern "system" fn turn(who: u32, angle: f32) { let k = now(); { let mut s = SUM.lock().unwrap(); s[0] += angle * k; s[1] += angle; } let f: unsafe extern "system" fn(u32, f32) = std::mem::transmute(TURN.load(Relaxed)); f(who, angle * k) }
unsafe fn put(at: usize, w: [u8; 4]) { let mut o = 0; VirtualProtect(at as P, 4, 0x40, &mut o); (at as *mut [u8; 4]).write_unaligned(w); VirtualProtect(at as P, 4, o, &mut o); mouse::fresh(at, 4); }
pub unsafe fn install() {
    let b = GetModuleHandleW(std::ptr::null()) as usize; let c = mouse::room(b) as usize; if c == 0 { return l!("TURNS: no room near the game") } let to = |at: usize, t: usize| ((t as i64 - (at as i64 + 4)) as i32).to_le_bytes();
    // mulss xmm1, [rbx+0x1138]; call exe+0xa67d50
    let at = b + 0xa64ea1; let old = *(at as *const [u8; 13]); if old != [0xf3, 0x0f, 0x59, 0x8b, 0x38, 0x11, 0, 0, 0xe8, 0xa2, 0x2e, 0, 0] { l!("TURNS: unexpected code where the character turns {old:02x?}") } else {
        let mut j = [0x48u8, 0xb8, 0, 0, 0, 0, 0, 0, 0, 0, 0xff, 0xe0]; j[2..10].copy_from_slice(&(turn as *const () as usize).to_le_bytes()); *((c + 16) as *mut [u8; 12]) = j; mouse::fresh(c + 16, 12); TURN.store(b + 0xa67d50, Relaxed); put(at + 9, to(at + 9, c + 16)); l!("TURNS the character turns by the clock"); }
    // mulss xmm0, [1/32767]; mulss xmm0, [rbx+0x134]
    let at = b + 0xb97141; let old = *(at as *const [u8; 16]); if old != [0xf3, 0x0f, 0x59, 0x05, 0x9b, 0x2b, 0x6f, 0, 0xf3, 0x0f, 0x59, 0x83, 0x34, 0x01, 0, 0] { l!("TURNS: unexpected code at the borders' page {old:02x?}") } else { *(c as *mut f32) = 1.0 / 32767.0; CELL.store(c as i64, Relaxed); put(at + 4, to(at + 4, c)); }
}
#[cfg(test)] mod tests { use super::*;
    /// A second of the stick held: the sum of the shares is the console's 30 at every rate, steady or not.
    #[test] fn as_fast_at_every_rate() { for r in [30u32, 60, 120, 144, 240] { let s: f32 = (0..r).map(|_| share(Some(1.0 / r as f32), r)).sum(); assert!((s - 30.0).abs() < 0.01, "{r}: {s}"); }
        let s: f32 = [0.004, 0.012, 0.030, 0.020, 0.034].iter().map(|g| share(Some(*g), 120)).sum(); assert!((s - 3.0).abs() < 0.01, "{s}"); }
    #[test] fn after_a_pause_no_jump() { assert_eq!(share(None, 240), 0.125); assert_eq!(share(Some(5.0), 60), 0.5); assert_eq!(share(Some(0.09), 30), 2.0); }
}
