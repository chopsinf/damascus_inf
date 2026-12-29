// SPDX-License-Identifier: GPL-2.0-or-later
//! Graphics memory for the textures Destiny streams, cut from pieces of 64 MB: asking the driver for each one took a laptop over a millisecond, about four times a frame.
use ash::vk; use ash::vk::Handle; use std::collections::{BTreeMap, HashMap};
const PIECE: u64 = 64 << 20;
struct Piece { mem: vk::DeviceMemory, kind: u32, free: BTreeMap<u64, u64> }
#[derive(Default)] pub struct Pool { pieces: Vec<Piece>, held: HashMap<u64, (usize, u64, u64)> }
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
        let size = PIECE.max(q.size); let mem = dev.allocate_memory(&vk::MemoryAllocateInfo::default().allocation_size(size).memory_type_index(kind), None)?; let mut free = BTreeMap::from([(0, size)]); let o = cut(&mut free, q.size, q.alignment).unwrap();
        let p = Piece { mem, kind, free }; let i = match self.pieces.iter().position(|p| p.mem.is_null()) { Some(i) => { self.pieces[i] = p; i } None => { self.pieces.push(p); self.pieces.len() - 1 } };
        self.held.insert(img.as_raw(), (i, o, q.size)); dev.bind_image_memory(img, mem, o)
    }
    /// After the image is destroyed. Not one of ours: nothing happens. Up to 16 empty pieces stay: giving one back held a laptop's frame up for as much as 0.39 s.
    pub unsafe fn free(&mut self, dev: &ash::Device, img: vk::Image) {
        let Some((i, o, n)) = self.held.remove(&img.as_raw()) else { return }; back(&mut self.pieces[i].free, o, n);
        let empty = |p: &Piece| !p.mem.is_null() && p.free.len() == 1 && p.free.get(&0).is_some_and(|l| *l >= PIECE); if empty(&self.pieces[i]) && self.pieces.iter().filter(|p| empty(p)).count() > 16 { let p = &mut self.pieces[i]; dev.free_memory(p.mem, None); p.mem = vk::DeviceMemory::null(); p.free.clear(); p.kind = u32::MAX; }
    }
    pub unsafe fn clear(&mut self, dev: &ash::Device) { for p in self.pieces.drain(..) { dev.free_memory(p.mem, None); } self.held.clear(); }
}
#[cfg(test)] mod tests { use super::*;
    #[test] fn never_twice() { let mut f = BTreeMap::from([(0u64, 1 << 20)]); let mut have: Vec<(u64, u64)> = vec![]; let mut r = 12345u64;
        for _ in 0..20000 { r = r.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407); let x = r >> 33;
            if x % 5 < 3 { let n = 1 + x / 7 % 9000; if let Some(o) = cut(&mut f, n, 256) { assert!(o % 256 == 0 && o + n <= 1 << 20 && have.iter().all(|h| o + n <= h.0 || h.0 + h.1 <= o)); have.push((o, n)); } } else if !have.is_empty() { let i = (x / 5) as usize % have.len(); let (o, n) = have.swap_remove(i); back(&mut f, o, n); }
            assert_eq!(f.values().sum::<u64>() + have.iter().map(|h| h.1).sum::<u64>(), 1 << 20); }
        for (o, n) in have { back(&mut f, o, n); } assert_eq!(f, BTreeMap::from([(0, 1 << 20)])); }
}
