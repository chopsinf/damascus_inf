// SPDX-License-Identifier: GPL-2.0-or-later
//! Console texture memory layouts. Linear and 8x8 micro tiles are done here; the bank-swizzled ones ask Microsoft's own xg_x.dll.
use super::*;
pub struct Layout { pub size: usize, tile: u32, pitch: u32, bpe: u32, map: Option<std::sync::Arc<Vec<u32>>> }
impl Layout {
    /// pitch and rows are in elements (compressed blocks count as one)
    pub unsafe fn new(tile: u32, pitch: u32, rows: u32, bpe: u32, blk: u32, w: u32, h: u32, mips: u32) -> Option<Layout> {
        match tile { 8 => Some(Layout { size: (pitch * rows * bpe) as usize, tile, pitch, bpe, map: None }), 13 => { let p = (pitch + 7) & !7; Some(Layout { size: (p * ((rows + 7) & !7) * bpe) as usize, tile, pitch: p, bpe, map: None }) }
            _ => { let (size, m) = map(tile, bpe, blk, w, h, mips)?; Some(Layout { size, tile, pitch, bpe, map: Some(m) }) } }
    }
    pub fn untile(&self, s: &[u8], d: &mut [u8], w: u32, h: u32) {
        let b = self.bpe as usize; if let Some(m) = &self.map { return gather(b, &m[..(w * h) as usize], 0, s, d) }
        for y in 0..h { for x in 0..w {
            let e = match self.tile { 8 => (y * self.pitch + x) as usize * b,
                _ => { let m = (x & 1) | (y & 1) << 1 | (x & 2) << 1 | (y & 2) << 2 | (x & 4) << 2 | (y & 4) << 3; ((y >> 3) * (self.pitch >> 3) + (x >> 3)) as usize * 64 * b + m as usize * b } };
            let o = (y * w + x) as usize * b; d[o..o + b].copy_from_slice(&s[e..e + b]); } }
    }
}

/// Copy the elements at these places (less `lo`) one after the other. Large ones are shared out over a few threads.
fn piece(b: usize, map: &[u32], lo: usize, s: &[u8], d: &mut [u8]) {
    fn run<const B: usize>(map: &[u32], lo: usize, s: &[u8], d: &mut [u8]) { for (a, o) in map.iter().zip(d.chunks_exact_mut(B)) { let a = *a as usize - lo; o.copy_from_slice(&s[a..a + B]); } }
    let one = |m: &[u32], d: &mut [u8]| match b { 1 => run::<1>(m, lo, s, d), 2 => run::<2>(m, lo, s, d), 4 => run::<4>(m, lo, s, d), 8 => run::<8>(m, lo, s, d), 16 => run::<16>(m, lo, s, d), _ => for (a, o) in m.iter().zip(d.chunks_exact_mut(b)) { let a = *a as usize - lo; o.copy_from_slice(&s[a..a + b]); } };
    one(map, d)
}
pub fn gather(b: usize, map: &[u32], lo: usize, s: &[u8], d: &mut [u8]) {
    if map.len() < 40000 { return piece(b, map, lo, s, d) } let n = map.len().div_ceil(4);
    std::thread::scope(|t| { for (m, d) in map.chunks(n).zip(d.chunks_mut(n * b)) { t.spawn(move || piece(b, m, lo, s, d)); } });
}
type Off = unsafe extern "system" fn(P, u32, u32, u64, u32, u32, u32) -> u64;
/// Where every element of a level lies. xg_x.dll is asked for the corner of each 8x8 block; inside a block the pattern is always the same. Two more
/// places in every block are checked, and if one is off, all of them are asked for. D1_TILECHECK=1 compares everything.
unsafe fn places(off: Off, o: P, m: u32, ew: u32, eh: u32) -> Vec<u64> {
    let at = |x: u32, y: u32| off(o, 0, m, x as u64, y, 0, 0); let slow = || { let mut v = Vec::with_capacity((ew * eh) as usize); for y in 0..eh { for x in 0..ew { v.push(at(x, y)); } } v };
    if ew < 8 || eh < 8 { return slow() } let base = at(0, 0); let mut pat = [0u64; 64]; for i in 0..64 { pat[i as usize] = at(i & 7, i >> 3).wrapping_sub(base); }
    let mut v = vec![0u64; (ew * eh) as usize]; for ty in (0..eh).step_by(8) { for tx in (0..ew).step_by(8) { let c = at(tx, ty); let (nx, ny) = ((ew - tx).min(8), (eh - ty).min(8));
        for (x, y) in [(nx - 1, ny - 1), (nx / 2, ny / 3)] { if at(tx + x, ty + y) != c.wrapping_add(pat[(y * 8 + x) as usize]) { return slow() } }
        for y in 0..ny { for x in 0..nx { v[((ty + y) * ew + tx + x) as usize] = c.wrapping_add(pat[(y * 8 + x) as usize]); } } } }
    if env("D1_TILECHECK").is_some() { let good = v == slow(); l!("TILECHECK level {m} {ew}x{eh} {}", if good { "same" } else { "DIFFERENT" }); } v
}

pub type Key = (u32, u32, u32, u32, u32, u32); type Val = Option<(usize, std::sync::Arc<Vec<u32>>)>;
/// Byte offset of every element, from XGCreateTexture2DComputer (checked against the formula above with tools/xgtest.py).
unsafe fn map(tile: u32, bpe: u32, blk: u32, w: u32, h: u32, mips: u32) -> Val {
    static CACHE: std::sync::Mutex<std::collections::BTreeMap<Key, Val>> = std::sync::Mutex::new(std::collections::BTreeMap::new());
    let k = (tile, bpe, blk, w, h, mips); let mut c = CACHE.lock().unwrap(); if let Some(v) = c.get(&k) { return v.clone() }
    let v = compute(k); if v.is_none() { l!("no layout for tile {tile} bpe {bpe} blk {blk} {w}x{h} mips {mips}"); } c.insert(k, v.clone()); v
}
unsafe fn compute((tile, bpe, blk, w, h, mips): Key) -> Val {
    let fmt = match (bpe, blk) { (8, 4) => 71, (16, 4) => 98, (1, 1) => 61, (2, 1) => 56, (4, 1) => 28, (8, 1) => 10, (16, 1) => 2, _ => return None }; // DXGI formats of that size
    let f = GetProcAddress(GetModuleHandleW(crate::w("xg_x.dll").as_ptr()), c"XGCreateTexture2DComputer".as_ptr()); if f.is_null() { return None }
    let f: unsafe extern "system" fn(*const u32, *mut P) -> i32 = std::mem::transmute(f); let d = [w, h, mips, 1, fmt, 1, 0, 0, 8, 0, 0, 0, 0, tile, 0, 0]; let mut o: P = std::ptr::null_mut(); if f(d.as_ptr(), &mut o) < 0 || o.is_null() { return None }
    let vt = *(o as *const *const usize); #[repr(C, align(16))] struct Lay([u64; 0x1b0]); let mut lay = Box::new(Lay([0; 0x1b0]));
    let get: unsafe extern "system" fn(P, *mut Lay) -> i32 = std::mem::transmute(*vt.add(2)); let off: unsafe extern "system" fn(P, u32, u32, u64, u32, u32, u32) -> u64 = std::mem::transmute(*vt.add(4)); let rel: unsafe extern "system" fn(P) -> u32 = std::mem::transmute(*vt.add(1));
    let ok = get(o, &mut *lay) >= 0; let size = lay.0[0] as usize; let (ew, eh) = (w.div_ceil(blk), h.div_ceil(blk));
    let v = if ok { places(off, o, 0, ew, eh) } else { vec![] }; rel(o); if v.iter().any(|a| *a as usize + bpe as usize > size) { return None } let m: Vec<u32> = v.iter().map(|a| *a as u32).collect(); ok.then(|| (size, std::sync::Arc::new(m)))
}

type Key3 = (bool, u32, u32, u32, u32, u32, u32, u32);
/// Byte offset of every element of one level of a 3D texture (slice after slice) or of an array or cube (face after face), from xg_x.dll.
pub unsafe fn volume(k: Key3, m: u32) -> Val {
    static CACHE: std::sync::Mutex<std::collections::BTreeMap<(Key3, u32), Val>> = std::sync::Mutex::new(std::collections::BTreeMap::new()); let mut c = CACHE.lock().unwrap(); if let Some(v) = c.get(&(k, m)) { return v.clone() }
    let v = volume_(k, m); if v.is_none() { l!("no layout for volume {k:?} level {m}"); } c.insert((k, m), v.clone()); v
}
unsafe fn volume_((is3d, tile, bpe, blk, w, h, n, mips): Key3, lv: u32) -> Val {
    let fmt = match (bpe, blk) { (8, 4) => 71, (16, 4) => 98, (1, 1) => 61, (2, 1) => 56, (4, 1) => 28, (8, 1) => 10, (16, 1) => 2, _ => return None };
    let f = GetProcAddress(GetModuleHandleW(crate::w("xg_x.dll").as_ptr()), if is3d { c"XGCreateTexture3DComputer".as_ptr() } else { c"XGCreateTexture2DComputer".as_ptr() }); if f.is_null() { return None }
    let f: unsafe extern "system" fn(*const u32, *mut P) -> i32 = std::mem::transmute(f);
    let d = if is3d { [w, h, n, mips, fmt, 0, 8, 0, 0, 0, 0, tile, 0, 0, 0, 0] } else { [w, h, mips, n, fmt, 1, 0, 0, 8, 0, if n % 6 == 0 && w == h { 4 } else { 0 }, 0, 0, tile, 0, 0] };
    let mut o: P = std::ptr::null_mut(); let r = f(d.as_ptr(), &mut o); if r < 0 || o.is_null() { l!("xg_x refused volume: {r:#x}"); return None }
    let vt = *(o as *const *const usize); #[repr(C, align(16))] struct Lay([u64; 0x1b0]); let mut lay = Box::new(Lay([0; 0x1b0]));
    let get: unsafe extern "system" fn(P, *mut Lay) -> i32 = std::mem::transmute(*vt.add(2)); let off: unsafe extern "system" fn(P, u32, u32, u64, u32, u32, u32) -> u64 = std::mem::transmute(*vt.add(4)); let rel: unsafe extern "system" fn(P) -> u32 = std::mem::transmute(*vt.add(1));
    let ok = get(o, &mut *lay) >= 0; let size = lay.0[0] as usize; let (ew, eh) = ((w >> lv).max(1).div_ceil(blk), (h >> lv).max(1).div_ceil(blk)); let mut m = Vec::with_capacity((ew * eh * n) as usize); let mut seen = std::collections::HashSet::new();
    if ok { for z in 0..n { for y in 0..eh { for x in 0..ew { let a = off(o, 0, lv, x as u64, y, z, 0) as usize; if a + bpe as usize > size || !seen.insert(a) { l!("volume layout check failed at {x},{y},{z}: offset {a:#x} of {size:#x}"); rel(o); return None } m.push(a as u32); } } } }
    rel(o); ok.then(|| (size, std::sync::Arc::new(m)))
}

/// Byte offset of every element of one mip level, and the level's size in elements: (offsets, width, height).
pub unsafe fn level(k: Key, m: u32) -> Option<std::sync::Arc<(Vec<u32>, u32, u32)>> {
    static CACHE: std::sync::Mutex<std::collections::BTreeMap<(Key, u32), Option<std::sync::Arc<(Vec<u32>, u32, u32)>>>> = std::sync::Mutex::new(std::collections::BTreeMap::new()); let mut c = CACHE.lock().unwrap(); if let Some(v) = c.get(&(k, m)) { return v.clone() }
    let v = level_(k, m).map(std::sync::Arc::new); if v.is_none() { l!("no layout for level {m} of {k:?}"); } c.insert((k, m), v.clone()); v
}
unsafe fn level_((tile, bpe, blk, w, h, mips): Key, m: u32) -> Option<(Vec<u32>, u32, u32)> {
    let fmt = match (bpe, blk) { (8, 4) => 71, (16, 4) => 98, (1, 1) => 61, (2, 1) => 56, (4, 1) => 28, (8, 1) => 10, (16, 1) => 2, _ => return None };
    let f = GetProcAddress(GetModuleHandleW(crate::w("xg_x.dll").as_ptr()), c"XGCreateTexture2DComputer".as_ptr()); if f.is_null() { return None }
    let f: unsafe extern "system" fn(*const u32, *mut P) -> i32 = std::mem::transmute(f); let d = [w, h, mips, 1, fmt, 1, 0, 0, 8, 0, 0, 0, 0, tile, 0, 0]; let mut o: P = std::ptr::null_mut(); if f(d.as_ptr(), &mut o) < 0 || o.is_null() { return None }
    let vt = *(o as *const *const usize); let off: unsafe extern "system" fn(P, u32, u32, u64, u32, u32, u32) -> u64 = std::mem::transmute(*vt.add(4)); let rel: unsafe extern "system" fn(P) -> u32 = std::mem::transmute(*vt.add(1));
    let (ew, eh) = ((w >> m).max(1).div_ceil(blk), (h >> m).max(1).div_ceil(blk)); let v = places(off, o, m, ew, eh); rel(o);
    let good = v.iter().all(|a| *a <= 1 << 30); let v: Vec<u32> = v.iter().map(|a| *a as u32).collect(); good.then_some((v, ew, eh))
}

// ---- unpacking beside the drawing ----
/// Textures are unpacked into the upload buffer by a few threads while drawing goes on; the GPU reads them only once the list is handed over, and `settle` is called before that (and before game memory goes away).
struct Work { b: usize, l: std::sync::Arc<(Vec<u32>, u32, u32)>, from: usize, to: usize, lo: usize, src: (usize, usize), dst: usize }
#[derive(Default)] struct Bench { todo: std::collections::VecDeque<Work>, open: usize, staff: bool }
static BENCH: std::sync::Mutex<Option<Bench>> = std::sync::Mutex::new(None); static CALL: std::sync::Condvar = std::sync::Condvar::new(); static DONE: std::sync::Condvar = std::sync::Condvar::new();
unsafe fn work(w: &Work) { piece(w.b, &w.l.0[w.from..w.to], w.lo, std::slice::from_raw_parts(w.src.0 as *const u8, w.src.1), std::slice::from_raw_parts_mut((w.dst + w.from * w.b) as *mut u8, (w.to - w.from) * w.b)); }
/// The source and the target must stay until `settle`.
pub unsafe fn later(b: usize, l: std::sync::Arc<(Vec<u32>, u32, u32)>, lo: usize, src: &[u8], dst: *mut u8) {
    let n = l.0.len(); let mut g = BENCH.lock().unwrap(); let x = g.get_or_insert_with(Bench::default);
    if !x.staff { x.staff = true; for _ in 0..(std::thread::available_parallelism().map_or(4, |n| n.get()) / 4).clamp(1, 4) { std::thread::spawn(|| { let mut g = BENCH.lock().unwrap(); loop {
        if let Some(w) = g.as_mut().and_then(|x| x.todo.pop_front()) { drop(g); unsafe { work(&w) }; g = BENCH.lock().unwrap(); let x = g.as_mut().unwrap(); x.open -= 1; if x.open == 0 { DONE.notify_all(); } } else { g = CALL.wait(g).unwrap(); } } }); } }
    let mut at = 0; while at < n { let to = (at + 32768).min(n); x.todo.push_back(Work { b, l: l.clone(), from: at, to, lo, src: (src.as_ptr() as usize, src.len()), dst: dst as usize }); x.open += 1; at = to; } drop(g); CALL.notify_all();
}
/// Everything handed to `later` is done when this returns. The caller helps.
pub fn settle() {
    let mut g = BENCH.lock().unwrap(); if g.as_ref().is_none_or(|x| x.open == 0) { return } let _p = prof::scope(6);
    loop { let x = g.as_mut().unwrap(); if x.open == 0 { return } if let Some(w) = x.todo.pop_front() { drop(g); unsafe { work(&w) }; g = BENCH.lock().unwrap(); g.as_mut().unwrap().open -= 1; } else { g = DONE.wait(g).unwrap(); } }
}
#[cfg(test)] mod tests { use super::*;
    #[test] fn beside_is_the_same() { let n = 200_000usize; let map: Vec<u32> = (0..n).map(|i| ((i * 7919) % n * 8 + 64) as u32).collect(); let src: Vec<u8> = (0..n * 8 + 64).map(|i| (i * 31 >> 3) as u8).collect(); let l = std::sync::Arc::new((map, 0, 0));
        for _ in 0..20 { let (mut a, mut b) = (vec![0u8; n * 8], vec![0u8; n * 8]); gather(8, &l.0, 64, &src, &mut a); unsafe { later(8, l.clone(), 64, &src, b.as_mut_ptr()); } settle(); assert!(a == b); b.clear(); } }
}
