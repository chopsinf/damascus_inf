// SPDX-License-Identifier: GPL-2.0-or-later
//! The constants of a draw, gathered by the second drawing thread (scribe.rs) instead of the first. It is what `Vk::flat` does, with tables and room of its own; the first thread only says which programs a draw has.
//! The console's chip reads all this long after its lists were read, so the game leaves it alone until it is told that the work is done; what the lists themselves change is waited for (pm4.rs `Ring`, `Vk::caught_up`).
//! Only there with D1_GATHER=1 (or 2) at the start, until it has been looked at in the game. Then `gather 0/1/2` on the live link: by the first thread, by the second, compared (`proof`). Indices are copied here too.
use super::*; use std::sync::{Arc, Mutex};
pub fn built() -> bool { static T: std::sync::OnceLock<bool> = std::sync::OnceLock::new(); *T.get_or_init(|| env("D1_GATHER").is_some_and(|x| x != "0")) }
/// The end of each portion's fast memory is ours: first the blocks, then the small tables they point at.
/// (A stored fight picture of 6,938 draws: 15,122 blocks of some 400 bytes, a quarter of them used again; 453 tables, 2.1 MB.)
const BLOCKS: usize = 11 << 19; const TABLES: usize = 5 << 19; pub const ROOM: usize = BLOCKS + TABLES;
/// What the first thread may order for one portion, in bytes of `size` less what turned out not to be needed (BACK); it begins a new one before that. (Tables that find no room are read where the game has them.)
pub const MOST: usize = BLOCKS - (1 << 18); pub static BACK: [AtomicUsize; SLOTS] = [const { AtomicUsize::new(0) }; SLOTS];
pub(super) fn size(s: &Shader) -> usize { if s.flat.is_empty() { 0 } else { let a = if gcn::ubo() & 1 != 0 { 255 } else { 63 }; ((s.flat_dwords as usize + 16) * 4 + a) & !a } }      // a uniform buffer begins at a multiple of 256 on older cards
/// Pieces of game memory the chip knows: start, length, its address.
pub type Map = Arc<Vec<(usize, usize, u64)>>;
/// The programs of a draw (they stay until the renderer ends, which stops this thread first) and the portion it belongs to. proof: what the first thread saw, or 0.
#[derive(Clone, Copy)] pub struct Late { pub(super) vs: *const Shader, pub(super) ps: *const Shader, pub slot: usize, pub seq: u64, pub proof: u64 }
/// Big buffers met: slot, address, length. The first thread fetches them.
pub type Told = Arc<Mutex<Vec<(usize, u64, u64)>>>;
pub(super) type Tables = HashMap<(u64, u32), u64>;
/// The lists wrote into these bytes of the game's memory: tables copied from there are copied anew. Were there any? (30 Dec 2026: until then the rest of the portion was drawn with what had been there before.)
pub(super) fn forget(t: &mut Tables, a: u64, n: u64) -> bool { const M: u64 = 0xff_ffff_ffff; let (a, k) = (a & M, t.len()); t.retain(|x, _| { let b = x.0 & M; b >= a + n || b + x.1 as u64 <= a }); t.len() != k }
#[test] fn only_what_was_written_is_forgotten() { let mut t = Tables::default(); for a in [0x100u64, 0x200, 0x300] { t.insert((a, 0x100), a); } assert!(!forget(&mut t, 0x400, 16)); assert!(!forget(&mut t, 0, 0x100)); assert!(forget(&mut t, 0x2ff, 2)); assert_eq!(t.into_keys().collect::<Vec<_>>(), vec![(0x100, 0x100)]); }
/// `gather 2`, what differed: [the game's memory is as the first thread saw it, so a copy made earlier in the portion was old (the first thread's own way has the same fault); the memory changed before the second thread came to it].
pub static ODD: [AtomicU32; 2] = [const { AtomicU32::new(0) }; 2];
/// `gather 2` only: whose writing that was. The first thread notes every piece of a draw's constants (address, bytes, sum, its first words) and everything our own lists write; the second compares piece by piece.
#[derive(PartialEq)] struct Piece { at: u64, stride: usize, bytes: Vec<u8> }
/// What the first thread saw of a draw: its pieces, which vertices it takes by its indices (first, one past the last; None: not known; a program may add a start of its own, so the message shows what it was given: VGT_INDX_OFFSET, then its user words), what the game had been told by then (`TOLD`), and when.
struct Seen { given: Vec<u32>, proof: u64, pieces: Vec<Piece>, takes: Option<(u64, u64)>, told: [u32; 2], when: std::time::Instant }
/// How often the game has been told that something is done: by a label, by a picture shown. After that it may write.
pub static TOLD: [AtomicU32; 2] = [const { AtomicU32::new(0) }; 2]; fn told() -> [u32; 2] { [TOLD[0].load(Relaxed), TOLD[1].load(Relaxed)] }
/// First changed byte and one past the last.
fn changed_bytes(a: &[u8], b: &[u8]) -> Option<(usize, usize)> { let i = a.iter().zip(b).position(|(x, y)| x != y)?; Some((i, a.iter().zip(b).rposition(|(x, y)| x != y)? + 1)) }
/// Does the draw take any of the changed bytes? None: that cannot be said.
fn takes_them(stride: usize, takes: Option<(u64, u64)>, d: (usize, usize)) -> Option<bool> { let (lo, hi) = takes?; if stride == 0 || lo >= hi { return None } Some((d.0 as u64) < hi * stride as u64 && lo * (stride as u64) < d.1 as u64) }
#[test] fn changed_bytes_are_held_against_what_the_draw_takes() { assert_eq!(changed_bytes(&[1, 2, 3, 4], &[1, 9, 8, 4]), Some((1, 3))); assert_eq!(changed_bytes(&[1, 2], &[1, 2]), None);
    assert_eq!(takes_them(16, Some((0, 4)), (64, 80)), Some(false)); assert_eq!(takes_them(16, Some((0, 5)), (64, 80)), Some(true)); assert_eq!(takes_them(16, Some((5, 9)), (64, 80)), Some(false)); assert_eq!(takes_them(0, Some((0, 5)), (0, 4)), None); assert_eq!(takes_them(16, None, (0, 4)), None); }
/* by the draw's `proof`: one that was given up after all leaves its pieces behind */ static PIECES: Mutex<std::collections::VecDeque<Seen>> = Mutex::new(std::collections::VecDeque::new());
static WRITES: Mutex<std::collections::VecDeque<(u64, u64, &'static str, std::time::Instant)>> = Mutex::new(std::collections::VecDeque::new());
static WHOSE: Mutex<std::collections::BTreeMap<&'static str, u32>> = Mutex::new(std::collections::BTreeMap::new());
pub fn whose() -> String { format!("{:?}", WHOSE.lock().unwrap()) }
/// Our lists (or the thread that hands out their results) wrote there.
pub fn wrote(p: usize, n: usize, what: &'static str) { if !built() || PRESS.load(Relaxed) != 2 { return } let mut w = WRITES.lock().unwrap(); if w.len() >= 60_000 { w.pop_front(); } w.push_back((p as u64, (p + n) as u64, what, std::time::Instant::now())); }
unsafe fn piece(p: usize, n: usize, stride: usize) -> Piece { Piece { at: p as u64, stride, bytes: std::slice::from_raw_parts(p as *const u8, n).to_vec() } }
unsafe fn pieces(s: &Shader, user: &[u32], out: &mut Vec<Piece>) {
    for f in &s.flat { let n = f.dwords as usize; if let Some(p) = chase(user, &f.r, n) { out.push(piece(p, n * 4, 0)); } }
    let v = flat_words(s, user); for &i in &s.vsharps { let (a, n) = table(&v, i as usize); if n == 0 || n > 16384 || a & 3 != 0 { continue } if let Some((p, n)) = reach(a, n as usize) { out.push(piece(p, n, (v[i as usize + 1] >> 16 & 0x3fff) as usize)); } }
}
pub(super) unsafe fn note(vs: &Shader, vu: &[u32], ps: Option<(&Shader, &[u32])>, proof: u64, takes: Option<(u64, u64)>, offset: u32) { let mut v = vec![]; pieces(vs, vu, &mut v); if let Some((p, u)) = ps { pieces(p, u, &mut v); } PIECES.lock().unwrap().push_back(Seen { given: [&[offset][..], vu].concat(), proof, pieces: v, takes, told: told(), when: std::time::Instant::now() }); }
unsafe fn compare(l: &Late, push: &[u32; 38], seen: Seen) { let was = seen.pieces; let since = told(); let since = [since[0].wrapping_sub(seen.told[0]), since[1].wrapping_sub(seen.told[1])]; let lag = seen.when.elapsed().as_micros();
    let mut now = vec![]; pieces(&*l.vs, &push[2..18], &mut now); if !l.ps.is_null() { pieces(&*l.ps, &push[18..34], &mut now); } let say = |t: String| { static N: AtomicU32 = AtomicU32::new(0); if N.fetch_add(1, Relaxed) < 60 { l!("{t}"); } }; let count = |k: &'static str| *WHOSE.lock().unwrap().entry(k).or_insert(0) += 1;
    if now.len() != was.len() { count("other pieces"); return say(format!("CHECK pieces: {} were {}", now.len(), was.len())) }
    let mut any = false; for (i, (a, b)) in was.iter().zip(&now).enumerate() { if a == b { continue } any = true;
        let who = |p: u64, n: usize| WRITES.lock().unwrap().iter().rev().find(|w| w.0 < p + n as u64 && p < w.1).map(|w| (w.2, w.3.elapsed().as_micros())); let (k, t) = who(b.at, b.bytes.len()).unwrap_or(("the game itself", 0)); let d = if a.bytes.len() == b.bytes.len() { changed_bytes(&a.bytes, &b.bytes) } else { None }; let used = d.and_then(|d| takes_them(b.stride, seen.takes, d));
        let k = if a.at != b.at { "it lies elsewhere now" } else if k != "the game itself" { k } else { match (used, since) { (Some(false), _) => "the game itself, bytes the draw does not take", (Some(true), [0, 0]) => "the game itself, bytes the draw takes, nothing was said", (Some(true), [_, 0]) => "the game itself, bytes the draw takes, after a label", (Some(true), _) => "the game itself, bytes the draw takes, after a picture was shown", (None, [0, 0]) => "the game itself, not known if taken, nothing was said", (None, _) => "the game itself, not known if taken, after a label or picture" } }; count(k);
        say(format!("CHECK piece {i} of {} portion {}: {:x}+{:x} now {:x}+{:x}, by {k} {t} us ago; bytes {d:?} changed, {} each, the draw takes {:?}; {lag} us after the first thread, labels told since {}, pictures {}; {:02x?} now {:02x?}; given {:x?}", was.len(), l.seq, a.at, a.bytes.len(), b.at, b.bytes.len(), b.stride, seen.takes, since[0], since[1], d.map(|d| &a.bytes[d.0..d.1.min(d.0 + 16)]), d.map(|d| &b.bytes[d.0..d.1.min(d.0 + 16)]), seen.given)); }
    if !any { count("the same again"); }
}
/// The table a description names: address and length.
fn table(v: &[u32], i: usize) -> (u64, u64) { (v[i] as u64 | (v[i + 1] as u64 & 0xffff) << 32, v[i + 2] as u64 * ((v[i + 1] >> 16 & 0x3fff) as u64).max(1)) }
/// A small table, as far as it can be read. The game often gives a table's length in bytes where we take records of the table's stride: 120 for ten corners of 12 bytes, so we ask for 1,440. Where such a table lies shortly before the end of a piece of memory
/// the whole length cannot be read, and until 30 Dec 2026 the program then got zeros instead of the table, on PCs whose chip shares the PC's memory: all corners of the Moon's haze box had the texture's middle, a flat blue wall in the sky (the second PC). Page by page
/// now, also across two pieces that touch; what is missing after that reads as 0. D1_CUT=0 or `cut 0` on the live link: as before.
pub static CUT: std::sync::LazyLock<AtomicU32> = std::sync::LazyLock::new(|| AtomicU32::new(env("D1_CUT").is_none_or(|x| x != "0") as u32));
/// Copies of tables that could be read only in part, that lie across two pieces, and of which nothing could be read; and large tables cut short.
pub static CUTS: [AtomicU32; 4] = [const { AtomicU32::new(0) }; 4];
pub unsafe fn reach(a: u64, n: usize) -> Option<(usize, usize)> {
    if let Some(p) = cpu(a, n) { return Some((p, n)) } if CUT.load(Relaxed) == 0 { CUTS[2].fetch_add(1, Relaxed); return None }
    let mut m = (4096 - (a as usize & 4095)).min(n); let Some(p) = cpu(a, m) else { CUTS[2].fetch_add(1, Relaxed); return None };
    while m < n { let k = (n - m).min(4096); if cpu(a + m as u64, k) != Some(p + m) { break } m += k; }
    CUTS[(m == n) as usize].fetch_add(1, Relaxed); Some((p, m))
}
/// The copy of such a table, zeros after what could be read.
pub unsafe fn lay(from: (usize, usize), to: *mut u8, n: usize) { std::ptr::copy_nonoverlapping(from.0 as *const u8, to, from.1); if from.1 < n { std::ptr::write_bytes(to.add(from.1), 0, n - from.1); } }
pub fn cuts() -> String { let c = |i: usize| CUTS[i].load(Relaxed); format!("on {}, copies of small tables: {} in part, {} across two pieces, {} not at all; large ones cut short {}", CUT.load(Relaxed), c(0), c(1), c(2), c(3)) }
/// A sum over a program's constants and all its small tables: as the game has them (None), or as they were copied (the tables of this portion, and where offset 0 lies). Both must be the same for the same draw.
pub(super) unsafe fn proof(s: &Shader, user: &[u32], copies: Option<(&Tables, *const u8, u64)>) -> u64 {
    if s.flat.is_empty() { return 0 } let mut v = vec![]; flat_into(s, user, &mut v); let sum = |h: u64, p: *const u8, n: usize| (h ^ super::hash(std::slice::from_raw_parts(p, n))).wrapping_mul(0x9E3779B97F4A7C15).rotate_left(23); let mut h = sum(1, v.as_ptr() as *const u8, v.len() * 4);
    for &i in &s.vsharps { let (a, n) = table(&v, i as usize); if n == 0 || n > 16384 || a & 3 != 0 { continue } let Some((here, m)) = reach(a, n as usize) else { continue }; let here = here as *const u8; let p = match copies { Some((t, base, zero)) => t.get(&(a, n as u32)).map_or(here, |x| base.add((*x - zero) as usize)), None => here }; h = sum(h, p, m); }
    h
}
/// Indices to the card. sum: what the first thread saw.
pub unsafe fn copy(a: u64, to: usize, n: usize, sum: u64) { if let Some(p) = cpu(a, n) { std::ptr::copy_nonoverlapping(p as *const u8, to as *mut u8, n); if sum != 0 { checked(1, super::hash(std::slice::from_raw_parts(to as *const u8, n)) | 1 == sum, || format!("indices {a:x}+{n:x}")); } } }
pub struct Press { pub fa: *mut u8, pub fa_dev: u64, pub zero_dev: u64, pub direct: bool, pub map: Map, pub told: Told, here: (usize, u64), at: [usize; 2], consts: Tables, blocks: HashMap<usize, (Vec<u32>, u64)>, block: Vec<u32>, reads: HashMap<(u64, u64), ()> }
impl Press {
    pub fn new(fa: *mut u8, fa_dev: u64, zero_dev: u64, direct: bool, told: Told) -> Press { l!("GATHER the second thread gathers the constants"); Press { fa, fa_dev, zero_dev, direct, map: Default::default(), told, here: (usize::MAX, 0), at: [0; 2], consts: HashMap::default(), blocks: HashMap::default(), block: vec![], reads: HashMap::default() } }
    /// The stretches of a slot's fast memory filled here for the portion that ends now.
    pub fn wrote(&self, slot: usize) -> [(usize, usize); 2] { if self.here.0 != slot { return [(0, 0); 2] } let end = (slot + 1) * FA_SEG; [(end - ROOM, self.at[0]), (end - TABLES, self.at[1].min(end))] }
    /// Our memory lies elsewhere for the chip from now on: nothing already placed counts any more. (Only between two portions.)
    pub fn moved(&mut self, dev: u64) { self.fa_dev = dev; self.here = (usize::MAX, 0); }
    /// Puts the addresses of both blocks where the shaders look for them.
    pub unsafe fn fill(&mut self, l: &Late, push: &mut [u32; 38]) {
        if self.here != (l.slot, l.seq) { self.here = (l.slot, l.seq); let end = (l.slot + 1) * FA_SEG; self.at = [end - ROOM, end - TABLES]; self.consts.clear(); self.reads.clear(); for b in self.blocks.values_mut() { b.1 = 0; } }
        let mut seen = 0; for (s, user, to) in [(l.vs, 2, 34), (l.ps, 18, 36)] { if s.is_null() { continue } let user: [u32; 16] = push[user..user + 16].try_into().unwrap(); let a = self.flat(&*s, &user); push[to] = a as u32; push[to + 1] = (a >> 32) as u32;
            if l.proof != 0 { seen ^= proof(&*s, &user, Some((&self.consts, self.fa, if self.direct { self.fa_dev } else { FAST_VA as u64 }))).rotate_left((to == 36) as u32); } }
        if l.proof != 0 { let was = { let mut q = PIECES.lock().unwrap(); loop { match q.pop_front() { Some(v) if v.proof == l.proof => break v, Some(_) => {} None => break Seen { given: vec![], proof: 0, pieces: vec![], takes: None, told: told(), when: std::time::Instant::now() } } } }; let good = seen | 1 == l.proof; if !good { compare(l, push, was); } let old = good || { let of = |s: *const Shader, u: usize| if s.is_null() { 0 } else { let user: [u32; 16] = push[u..u + 16].try_into().unwrap(); proof(&*s, &user, None) }; let old = (of(l.vs, 2) ^ of(l.ps, 18).rotate_left(1)) | 1 == l.proof; ODD[!old as usize].fetch_add(1, Relaxed); old };
            checked(1, good, || format!("constants in portion {}, {}", l.seq, if old { "an old copy" } else { "the memory changed" })); }
    }
    /// See `forget`; the blocks may point at such a table.
    pub fn changed(&mut self, a: u64, n: u64) { if forget(&mut self.consts, a, n) { for b in self.blocks.values_mut() { b.1 = 0; } } }
    unsafe fn flat(&mut self, s: &Shader, user: &[u32]) -> u64 {
        if s.flat.is_empty() { return 0 } let mut v = std::mem::take(&mut self.block); flat_into(s, user, &mut v);
        // The same values as this shader's last block in this portion: that block again.
        let last = self.blocks.entry(s as *const Shader as usize).or_default(); if last.1 != 0 && last.0 == v { AGAIN.fetch_add(1, Relaxed); BACK[self.here.0].fetch_add(size(s), Relaxed); let r = last.1; self.block = v; return r } last.0.clear(); last.0.extend_from_slice(&v);
        let o = self.at[0]; self.at[0] = o + size(s); last.1 = self.fa_dev + o as u64; let end = (self.here.0 + 1) * FA_SEG; debug_assert!(self.at[0] <= end - TABLES);
        for &i in &s.vsharps { let i = i as usize; let (a, n) = table(&v, i); let direct = self.direct;
            let put = |v: &mut [u32], d: u64| { v[i] = d as u32; v[i + 1] = v[i + 1] & 0xffff_0000 | (d >> 32) as u32 & 0xffff; }; let nothing = |v: &mut [u32], z: u64| { put(v, z); v[i + 1] &= 0xffff; v[i + 2] = 1; };
            if n == 0 { if direct { nothing(&mut v, self.zero_dev); } continue }
            let small = n <= 16384 && a & 3 == 0; if small { if let Some(&t) = self.consts.get(&(a, n as u32)) { put(&mut v, t); continue } }
            let room = self.at[1] + n as usize <= end;
            if !small || !room { if self.reads.insert((a, n), ()).is_none() { self.told.lock().unwrap().push((self.here.0, a, n)); }
                // The shader goes through the page table once for the whole buffer then: all of it must lie in one piece, else only as much as does.
                if direct { let m = &self.map; let k = m.partition_point(|x| x.0 <= a as usize); let (left, d) = if k == 0 { (0, 0) } else { let (s, l, d) = m[k - 1]; ((s + l).saturating_sub(a as usize) as u64, d + (a as usize - s) as u64) }; let st = ((v[i + 1] >> 16 & 0x3fff) as u64).max(1);
                    if left < n { CUTS[3].fetch_add(1, Relaxed); } if left < st.max(4) { nothing(&mut v, self.zero_dev); } else { put(&mut v, d); if left < n { v[i + 2] = (left / st) as u32; } } } continue }
            let Some(p) = reach(a, n as usize) else { if direct { nothing(&mut v, self.zero_dev); } continue }; let o = self.at[1]; self.at[1] = (o + n as usize + 255) & !255; lay(p, self.fa.add(o), n as usize);
            let t = if direct { self.fa_dev + o as u64 } else { (FAST_VA + o) as u64 }; self.consts.insert((a, n as u32), t); put(&mut v, t); }
        std::ptr::copy_nonoverlapping(v.as_ptr(), self.fa.add(o) as *mut u32, v.len()); self.block = v; self.fa_dev + o as u64
    }
}
