// SPDX-License-Identifier: GPL-2.0-or-later
//! Graphics memory for the textures Destiny streams, cut from pieces of 64 MB: asking the driver for each one took a laptop over a millisecond, about four times a frame.
use ash::vk; use ash::vk::Handle; use std::collections::{BTreeMap, HashMap};
use std::sync::{Mutex, atomic::{AtomicU64, Ordering::Relaxed}}; const PIECE: u64 = 64 << 20;
/// Bytes of graphics memory our images have from the driver (surfaces, textures and the pieces they are cut from; not buffers), and the most there ever were. A test: more than LIMIT is refused, as if the card were full (D1_TEST_MEMORY=MB, `memory MB` on the live link; 0: no limit).
pub static USED: AtomicU64 = AtomicU64::new(0); pub static PEAK: AtomicU64 = AtomicU64::new(0); pub static LIMIT: AtomicU64 = AtomicU64::new(0); static LARGE: Mutex<Option<HashMap<u64, u64>>> = Mutex::new(None);
/// How often the driver had none left and what gave us room: a hole in our own pieces, pictures the GPU was done with, old textures let go, another kind of memory; the last: nothing did. And imports of the game's memory tried again.
pub static HELPED: [AtomicU64; 6] = [const { AtomicU64::new(0) }; 6];
fn over(used: u64, size: u64, limit: u64) -> bool { limit != 0 && used + size > limit }
/// For the log and the live link.
pub fn told() -> String { let mb = |x: &AtomicU64| x.load(Relaxed) >> 20; let h: Vec<u64> = HELPED.iter().map(|x| x.load(Relaxed)).collect(); format!("images {} MB, most so far {}, of that textures {} and {} free in our pieces; the driver had none left: {} found a hole, {} after the GPU was done, {} after textures went, {} in other memory, {} left out; {} imports tried again; limit {}", mb(&USED), mb(&PEAK), mb(&super::vk::STORED), mb(&super::vk::IDLE), h[0], h[1], h[2], h[3], h[4], h[5], mb(&LIMIT)) }
/// Ask the driver, and keep count.
pub unsafe fn ask(dev: &ash::Device, size: u64, kind: u32) -> Result<vk::DeviceMemory, vk::Result> {
    if over(USED.load(Relaxed), size, LIMIT.load(Relaxed)) { return Err(vk::Result::ERROR_OUT_OF_DEVICE_MEMORY) } let m = dev.allocate_memory(&vk::MemoryAllocateInfo::default().allocation_size(size).memory_type_index(kind), None)?;
    LARGE.lock().unwrap().get_or_insert_with(HashMap::new).insert(m.as_raw(), size); let n = USED.fetch_add(size, Relaxed) + size; PEAK.fetch_max(n, Relaxed); Ok(m)
}
pub unsafe fn give(dev: &ash::Device, m: vk::DeviceMemory) { if m == vk::DeviceMemory::null() { return } if let Some(n) = LARGE.lock().unwrap().as_mut().and_then(|l| l.remove(&m.as_raw())) { USED.fetch_sub(n, Relaxed); } dev.free_memory(m, None); }
/// Everything went at once (ledger.rs): nothing is counted any more.
pub fn forget() { *LARGE.lock().unwrap() = None; USED.store(0, Relaxed); }
struct Piece { mem: vk::DeviceMemory, kind: u32, free: BTreeMap<u64, u64> }
#[derive(Default)] pub struct Pool { pieces: Vec<Piece>, held: HashMap<u64, (usize, u64, u64)>, /* the driver ran out once: from then on it gets empty pieces back */ pub short: bool }
fn empty(p: &Piece) -> bool { !p.mem.is_null() && p.free.len() == 1 && p.free.get(&0).is_some_and(|l| *l >= PIECE) }
/// A place for so many bytes in the pieces there are, of a kind that `bits` allows: (piece, start).
fn seek(pieces: &mut [Piece], bits: u32, size: u64, align: u64) -> Option<(usize, u64)> { pieces.iter_mut().enumerate().filter(|(_, p)| !p.mem.is_null() && p.kind < 32 && bits >> p.kind & 1 == 1).find_map(|(i, p)| cut(&mut p.free, size, align).map(|o| (i, o))) }
/// First place that fits: (start, how much is taken, the padding in front stays free).
fn cut(free: &mut BTreeMap<u64, u64>, size: u64, align: u64) -> Option<u64> {
    let (at, len, o) = free.iter().find_map(|(&at, &len)| { let o = at.next_multiple_of(align.max(1)); (o + size <= at + len).then_some((at, len, o)) })?; free.remove(&at);
    if o > at { free.insert(at, o - at); } if o + size < at + len { free.insert(o + size, at + len - o - size); } Some(o)
}
fn back(free: &mut BTreeMap<u64, u64>, mut at: u64, mut len: u64) {
    if let Some((&a, &l)) = free.range(..at).next_back() { if a + l == at { free.remove(&a); at = a; len += l; } } if let Some(&l) = free.get(&(at + len)) { free.remove(&(at + len)); len += l; } free.insert(at, len);
}
impl Pool {
    /// Memory for this image, bound to it. Large ones get their own piece.
    pub unsafe fn bind(&mut self, dev: &ash::Device, img: vk::Image, q: &vk::MemoryRequirements, kind: u32) -> Result<(), vk::Result> {
        for (i, p) in self.pieces.iter_mut().enumerate().filter(|(_, p)| p.kind == kind) { if let Some(o) = cut(&mut p.free, q.size, q.alignment) { self.held.insert(img.as_raw(), (i, o, q.size)); return dev.bind_image_memory(img, p.mem, o) } }
        let size = PIECE.max(q.size); let mem = ask(dev, size, kind)?; let mut free = BTreeMap::from([(0, size)]); let o = cut(&mut free, q.size, q.alignment).unwrap();
        let p = Piece { mem, kind, free }; let i = match self.pieces.iter().position(|p| p.mem.is_null()) { Some(i) => { self.pieces[i] = p; i } None => { self.pieces.push(p); self.pieces.len() - 1 } };
        self.held.insert(img.as_raw(), (i, o, q.size)); dev.bind_image_memory(img, mem, o)
    }
    /// Only where there is room already: for a surface that the driver has none for. Textures let go make room here and not at the driver, and for want of this look the world stood black for half a minute (30 Dec 2026).
    pub unsafe fn hole(&mut self, dev: &ash::Device, img: vk::Image, q: &vk::MemoryRequirements) -> bool { let Some((i, o)) = seek(&mut self.pieces, q.memory_type_bits, q.size, q.alignment) else { return false }; if dev.bind_image_memory(img, self.pieces[i].mem, o).is_err() { back(&mut self.pieces[i].free, o, q.size); return false } self.held.insert(img.as_raw(), (i, o, q.size)); true }
    /// Give one empty piece back to the driver.
    pub unsafe fn give_empty(&mut self, dev: &ash::Device) -> bool { let Some(p) = self.pieces.iter_mut().find(|p| empty(p)) else { return false }; give(dev, p.mem); p.mem = vk::DeviceMemory::null(); p.free.clear(); p.kind = u32::MAX; true }
    /// Bytes free in our pieces.
    pub fn idle(&self) -> u64 { self.pieces.iter().filter(|p| !p.mem.is_null()).map(|p| p.free.values().sum::<u64>()).sum() }
    /// After the image is destroyed. Not one of ours: nothing happens. Up to 16 empty pieces stay (2 once memory was short): giving one back held a laptop's frame up for as much as 0.39 s.
    pub unsafe fn free(&mut self, dev: &ash::Device, img: vk::Image) {
        let Some((i, o, n)) = self.held.remove(&img.as_raw()) else { return }; back(&mut self.pieces[i].free, o, n);
        if empty(&self.pieces[i]) && self.pieces.iter().filter(|p| empty(p)).count() > if self.short { 2 } else { 16 } { let p = &mut self.pieces[i]; give(dev, p.mem); p.mem = vk::DeviceMemory::null(); p.free.clear(); p.kind = u32::MAX; }
    }
    pub unsafe fn clear(&mut self, dev: &ash::Device) { for p in self.pieces.drain(..) { give(dev, p.mem); } self.held.clear(); }
}
#[cfg(test)] mod tests { use super::*;
    #[test] fn a_full_card_refuses() { assert!(!over(5, 5, 0) && !over(5, 5, 10) && over(5, 6, 10)); }
    #[test] fn a_surface_finds_room_among_the_textures() {
        let piece = |m: u64, kind, free: &[(u64, u64)]| Piece { mem: vk::DeviceMemory::from_raw(m), kind, free: free.iter().copied().collect() }; let mb = 1u64 << 20;
        let mut l = vec![piece(1, 0, &[(0, mb)]), piece(0, 1, &[(0, 64 * mb)]), piece(2, 3, &[(0, 64 * mb)]), piece(3, 1, &[(100, 7 * mb)])];      // too small; given back; of a kind the image may not have; the one
        assert_eq!(seek(&mut l, 0b0011, 6 * mb, 256), Some((3, 256))); assert_eq!(seek(&mut l, 0b0011, 6 * mb, 256), None); assert_eq!(seek(&mut l, 0b1000, 6 * mb, 256), Some((2, 0))); assert!(!empty(&l[2]) && !empty(&l[1]));
    }
    #[test] fn never_twice() { let mut f = BTreeMap::from([(0u64, 1 << 20)]); let mut have: Vec<(u64, u64)> = vec![]; let mut r = 12345u64;
        for _ in 0..20000 { r = r.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407); let x = r >> 33;
            if x % 5 < 3 { let n = 1 + x / 7 % 9000; if let Some(o) = cut(&mut f, n, 256) { assert!(o % 256 == 0 && o + n <= 1 << 20 && have.iter().all(|h| o + n <= h.0 || h.0 + h.1 <= o)); have.push((o, n)); } } else if !have.is_empty() { let i = (x / 5) as usize % have.len(); let (o, n) = have.swap_remove(i); back(&mut f, o, n); }
            assert_eq!(f.values().sum::<u64>() + have.iter().map(|h| h.1).sum::<u64>(), 1 << 20); }
        for (o, n) in have { back(&mut f, o, n); } assert_eq!(f, BTreeMap::from([(0, 1 << 20)])); }
}
