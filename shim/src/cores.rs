// SPDX-License-Identifier: GPL-2.0-or-later
//! Which processor cores the game's threads run on. The console has six for a game, and the game nails its threads to them by number. Taken literally that puts every copy on this PC onto the
//! same first six logical processors (three real cores), while the rest has nothing to do. So the player's copy gets a real core, both halves of it, for each of the console's, the fastest first;
//! copies without a picture may go anywhere but there. On a PC with fewer than eight cores nothing is nailed down. D1_CORES=console: as the game says, to compare.
use super::*;
extern "system" { fn GetLogicalProcessorInformationEx(r: u32, b: *mut u8, n: *mut u32) -> i32; fn SetThreadAffinityMask(t: P, m: usize) -> usize; fn GetSystemCpuSetInformation(b: *mut u8, n: u32, r: *mut u32, p: P, f: u32) -> i32; fn GetCurrentProcessorNumber() -> u32; fn SetThreadPriority(t: P, p: i32) -> i32; fn GetCurrentThread() -> P; }
/// Windows' own ranking of the logical processors (scheduling class; higher is faster). the second PC has four fast cores and four slow ones, which the efficiency class alone need not tell.
unsafe fn ranks() -> [u8; 64] { let mut o = [0u8; 64]; let mut n = 0u32; GetSystemCpuSetInformation(std::ptr::null_mut(), 0, &mut n, std::ptr::null_mut(), 0); let mut b = vec![0u8; n as usize + 64]; if n == 0 || GetSystemCpuSetInformation(b.as_mut_ptr(), n, &mut n, std::ptr::null_mut(), 0) == 0 { return o }
    let mut i = 0usize; while i + 24 <= n as usize { let size = u32::from_le_bytes(b[i..i + 4].try_into().unwrap()) as usize; if size == 0 { break } if b[i + 12] == 0 && b[i + 13] == 0 && b[i + 14] < 64 { o[b[i + 14] as usize] = b[i + 20]; } i += size; } o }
/// Every core: (how fast its kind is, its logical processors), the fastest first.
fn cores() -> &'static Vec<(u8, usize)> {
    static C: std::sync::OnceLock<Vec<(u8, usize)>> = std::sync::OnceLock::new();
    C.get_or_init(|| unsafe { let mut n = 0u32; GetLogicalProcessorInformationEx(0, std::ptr::null_mut(), &mut n); let mut b = vec![0u8; n as usize + 64]; if n == 0 || GetLogicalProcessorInformationEx(0, b.as_mut_ptr(), &mut n) == 0 { return vec![] }
        let (mut v, mut o) = (vec![], 0usize); while o + 48 <= n as usize { let p = b.as_ptr().add(o); let size = (p.add(4) as *const u32).read_unaligned() as usize; if size == 0 { break } if (p.add(40) as *const u16).read_unaligned() == 0 { v.push((*p.add(9), (p.add(32) as *const usize).read_unaligned())); } o += size; }
        let k = ranks(); let rank = |m: usize| (0..64).filter(|i| m >> i & 1 == 1).map(|i| k[i]).max().unwrap_or(0); v.sort_by_key(|x| (std::cmp::Reverse(x.0), std::cmp::Reverse(rank(x.1)), x.1)); l!("CORES fastest first (kind, rank, processors): {}", v.iter().map(|x| format!("{}/{}/{:x}", x.0, rank(x.1), x.1)).collect::<Vec<_>>().join(" ")); v })
}
/// The console's mask in terms of this PC. None: leave the thread free.
pub fn place(mask: usize, seen: bool, cores: &[(u8, usize)]) -> Option<usize> {
    if cores.len() < 8 { return None } let all = cores.iter().fold(0, |a, c| a | c.1); let six = cores[..7].iter().fold(0, |a, c| a | c.1);      // six for the game and the first for our drawing thread
    if !seen { let rest = all & !six; return Some(if rest.count_ones() >= 4 { rest } else { all & !cores[0].1 }) }      // eight real cores leave only one: then anywhere but on the drawing thread's. Until 28 Dec 2026 they went there as well, on the second PC five of them
    let m = (0..6).filter(|i| mask >> i & 1 == 1).fold(0, |a, i| a | cores[i + 1].1); if m == 0 { None } else { Some(m) }
}
#[no_mangle] pub unsafe extern "system" fn s_SetThreadAffinityMask(t: P, mask: usize) -> usize {
    static SAID: std::sync::Once = std::sync::Once::new(); let c = cores(); let seen = env("D1_NO_RENDER").is_none();
    SAID.call_once(|| l!("CORES {} real ones, {} logical; this copy {}", c.len(), c.iter().map(|x| x.1.count_ones()).sum::<u32>(), if c.len() < 8 { "is not nailed to any" } else if seen { "has the seven fastest" } else if env("D1_CORES").is_some_and(|x| x == "all") { "may use all (nobody plays on this PC)" } else { "keeps off the seven fastest" }));
    if env("D1_CORES").is_some_and(|x| x == "console") { return SetThreadAffinityMask(t, mask) }
    let all = c.iter().fold(0, |a, x| a | x.1); let r = SetThreadAffinityMask(t, if env("D1_CORES").is_some_and(|x| x == "all") { None } else { place(mask, seen, c) }.unwrap_or(if all != 0 { all } else { mask })); if r != 0 || !seen { mask } else { 0 }
}
/// The drawing thread is the slowest part on a PC like the second PC, and nobody had given it a place: it gets the fastest core for itself. `core off` on the live link lets it go anywhere, to compare.
pub static OWN: AtomicU32 = AtomicU32::new(1);
pub unsafe fn draws() { static NOW: AtomicU32 = AtomicU32::new(0); let c = cores(); if c.len() < 8 { return } static TRY: std::sync::OnceLock<bool> = std::sync::OnceLock::new(); if *TRY.get_or_init(|| env("D1_TRY").is_some_and(|x| x == "core")) { OWN.store((GetTickCount64() / 20_000 % 2) as u32, Relaxed); }      // D1_TRY=core: by turns, 20 s each, to compare within one match
    let w = OWN.load(Relaxed); if NOW.swap(w, Relaxed) != w { let all = c.iter().fold(0, |a, x| a | x.1); let r = SetThreadAffinityMask(GetCurrentThread(), if w == 1 { c[0].1 } else { all }); SetThreadPriority(GetCurrentThread(), if w == 1 { 1 } else { 0 }); l!("CORES drawing thread {} ({r:x})", if w == 1 { "has the fastest" } else { "goes anywhere" }); }
    if prof::on() { let i = GetCurrentProcessorNumber(); if let Some(k) = c.iter().position(|x| x.1 >> i & 1 == 1) { SEEN[k.min(31)].fetch_add(1, Relaxed); } } }
static SEEN: [AtomicU32; 32] = [const { AtomicU32::new(0) }; 32];
/// D1_PROF: on which cores (0 the fastest) the drawing thread was found, since last asked.
pub fn seen() -> String { SEEN.iter().enumerate().filter_map(|(i, n)| { let n = n.swap(0, Relaxed); (n > 0).then(|| format!("{i}x{n}")) }).collect::<Vec<_>>().join(" ") }
#[cfg(test)] mod tests { use super::*;
    #[test] fn places() {
        let pc: Vec<(u8, usize)> = (0..8).map(|i| (1, 3 << (2 * i))).chain((16..24).map(|i| (0, 1 << i))).collect(); assert_eq!(place(1, true, &pc), Some(0xc)); assert_eq!(place(0x30, true, &pc), Some(0x3c00)); assert_eq!(place(1, false, &pc), Some(0xffc000));
        assert_eq!(place(1, true, &pc[..6]), None); let eight: Vec<(u8, usize)> = (0..8).map(|i| (0, 1 << i)).collect(); assert_eq!(place(1, false, &eight), Some(0xfe)); let a12: Vec<(u8, usize)> = (0..8).map(|i| (0, 3 << (2 * i))).collect(); assert_eq!(place(1, false, &a12), Some(0xfffc)); assert_eq!(place(1, false, &pc[..6]), None); assert_eq!(place(0x20, true, &eight), Some(0x40));
    } }
