//! Memory below 1 TB for everything the console GPU may address (its descriptors hold 40-bit addresses).
use super::*;
use std::collections::BTreeMap;
pub const WATCH: bool = true; pub const LO: usize = 0x10_1000_0000; // clear of the fixed GPU block at 0x400000 in the shaders' 32 GB page window
pub const HI: usize = 0xF0_0000_0000;
/// D1_HIGH=1, only in a copy without a picture: everything lies this much higher, from 448 GB on. macOS on Apple's chips keeps 64 to 448 GB for the graphics chip and gives nobody an address there. The low 37 bits of every address stay what they
/// were, and all of it stays below 512 GB, so the 40 bits of the console's descriptors hold it and the topmost of them is never set. With a picture nothing moves: the shaders are made for the window at 64 GB (gcn_translate.h).
pub const UP: usize = 0x60_0000_0000; static SHIFT: AtomicUsize = AtomicUsize::new(0);
pub fn shift() -> usize { SHIFT.load(Relaxed) }
pub fn lo() -> usize { LO + shift() }
/// Without a picture, so without Vulkan: nobody here reads or watches this memory but the game itself.
pub fn blind() -> bool { static ON: std::sync::OnceLock<bool> = std::sync::OnceLock::new(); *ON.get_or_init(|| env("D1_NO_RENDER").is_some()) }
/// Before anything is asked for: first thing in DllMain.
pub fn settle_down() { if blind() && env("D1_HIGH").is_some_and(|x| x != "0") { SHIFT.store(UP, Relaxed); NEXT.store(LO + UP, Relaxed); l!("MEMORY from {:#x} on (D1_HIGH)", lo()); } }
/// Bumped whenever GPU-visible memory may have changed.
pub static EPOCH: AtomicUsize = AtomicUsize::new(0);
/// Bumped only when some may have gone away: what was found valid stays valid until then.
pub static GONE: AtomicUsize = AtomicUsize::new(0);
/// Ranges that came since the renderer last looked.
static NEW: std::sync::Mutex<Vec<(usize, usize)>> = std::sync::Mutex::new(Vec::new());
pub fn came(a: usize, n: usize) { retry(a & !0xfff, (a + n + 0xfff) & !0xfff); EPOCH.fetch_add(1, Relaxed); }
/// Look at these again after the next change.
pub fn retry(a: usize, end: usize) { if a >= lo() && end <= HI { NEW.lock().unwrap().push((a, end)); } }
pub fn arrivals() -> Vec<(usize, usize)> { std::mem::take(&mut *NEW.lock().unwrap()) }
/// What Windows said about the memory: regions that are there, start to end.
static SEEN: std::sync::Mutex<BTreeMap<usize, usize>> = std::sync::Mutex::new(BTreeMap::new());
/// Where the allocation that starts (or lies) at `a` ends. To be asked before it is freed.
pub unsafe fn extent(a: usize) -> usize { let mut m = [0usize; 6]; if VirtualQuery(a as P, m.as_mut_ptr() as P, 48) == 0 { return a + 1 } let base = m[1]; let mut p = a; loop { if VirtualQuery(p as P, m.as_mut_ptr() as P, 48) == 0 || m[1] != base || m[3] == 0 { return p.max(a + 1) } p = m[0] + m[3]; } }
/// These bytes are gone or shut. Only what Windows said about them is forgotten: asking again about all the rest took 13 to 50 ms a frame while the game freed things beside the drawing.
/// (An answer starts at the page that was asked about, not at the start of the allocation, so several can overlap: every one that touches the piece goes. Leaving some froze the second PC, 25 Dec 2026.)
pub fn gone(a: usize, end: usize) {
    { let mut c = SEEN.lock().unwrap(); let old: Vec<usize> = c.range(..end).filter(|x| *x.1 > a).map(|x| *x.0).collect(); for s in old { c.remove(&s); } }
    GONE.fetch_add(1, Relaxed); EPOCH.fetch_add(1, Relaxed);
}
pub fn top() -> usize { NEXT.load(Relaxed) }
static NEXT: AtomicUsize = AtomicUsize::new(LO);
/// The game takes most of its memory in 64 KB pieces, thousands of them. They are cut from 4 MB blocks here, so that the graphics driver has to be told
/// about few large blocks instead, and nothing changes for it when a piece comes or goes.
struct Pieces { /* given back, still to be emptied: from when on */ later: std::collections::VecDeque<(usize, u64)>, blocks: std::collections::BTreeSet<usize>, free: Vec<usize>, used: std::collections::HashSet<usize> }
static PIECES: std::sync::Mutex<Option<Pieces>> = std::sync::Mutex::new(None); const PIECE: usize = 0x10000; const BLOCK: usize = 0x40_0000;
/// Memory given back is emptied by a thread of ours, a piece at a time and without the lock. Before, the next thread of the game that wanted one piece emptied all that had come back, with the lock held, and every other
/// one that needed memory stood and waited: the most common sight in the second PC's late steps (25 Dec 2026, `late.rs`). `tidy 0/1` on the live link: the old way, this one.
pub static TIDY: AtomicU32 = AtomicU32::new(1);
/// D1_PROF: what threads of the game spent here: calls, KB they emptied themselves, microseconds altogether, the longest one; KB the helper emptied.
pub static SPENT: [AtomicU32; 5] = [const { AtomicU32::new(0) }; 5];
struct Timed(std::time::Instant); impl Drop for Timed { fn drop(&mut self) { let t = self.0.elapsed().as_micros() as u32; SPENT[0].fetch_add(1, Relaxed); SPENT[2].fetch_add(t, Relaxed); SPENT[3].fetch_max(t, Relaxed); } }
unsafe fn empty(a: usize, n: usize) { std::ptr::write_bytes(a as *mut u8, 0, n); SPENT[1].fetch_add((n >> 10) as u32, Relaxed); }
fn helper() { static ONCE: std::sync::Once = std::sync::Once::new(); if blind() { return } /* what it empties waits for the graphics chip (pm4::mark), and there is none: it woke 500 times a second for nothing */ ONCE.call_once(|| { std::thread::spawn(|| loop {
    std::thread::sleep(std::time::Duration::from_millis(2)); if TIDY.load(Relaxed) == 0 { continue }
    loop { let b = { let mut l = PIECES.lock().unwrap(); let Some(p) = l.as_mut() else { break }; match p.later.front() { Some(&(b, m)) if pm4::over(m) => { p.later.pop_front(); b } _ => break } }; if keeping() > 0 { unsafe { hold(b, PIECE, 255); } continue } unsafe { std::ptr::write_bytes(b as *mut u8, 0, PIECE); } SPENT[4].fetch_add(64, Relaxed); PIECES.lock().unwrap().as_mut().unwrap().free.push(b); }
    loop { let (a, n) = { let mut l = SHELF.lock().unwrap(); let Some(s) = l.as_mut() else { break }; match s.lies.iter_mut().find(|x| x.3 == 0 && pm4::over(x.2)) { Some(x) => { x.3 = 1; (x.0, x.1) } None => break } }; unsafe { std::ptr::write_bytes(a as *mut u8, 0, n); } SPENT[4].fetch_add((n >> 10) as u32, Relaxed); if let Some(x) = SHELF.lock().unwrap().as_mut().unwrap().lies.iter_mut().find(|x| x.0 == a) { x.3 = 2; } }
}); }); }
/// D1_TEST_FREED=MB, only for tests: what the game gives back is filled with 0xDD instead of zeros and kept from everybody until so many MB of it lie here; then the oldest is emptied and may be used again. What would go on the shelf is
/// freed for good instead: its addresses never come again, so reading there stops the game at that very address. So a crash tells apart: 0xdddd.. = somebody read a block that had been given back; zeros = not from here.
pub fn keeping() -> usize { static K: std::sync::OnceLock<usize> = std::sync::OnceLock::new(); *K.get_or_init(|| { let n = env("D1_TEST_FREED").and_then(|x| x.parse::<usize>().ok()).unwrap_or(0) << 20; if n > 0 { l!("TEST AID D1_TEST_FREED: {} MB of what is given back are kept, filled with dd", n >> 20); } n }) }
struct Kept { lies: std::collections::VecDeque<(usize, usize, u8)>, bytes: usize }
impl Kept { /* One more; what has to go for it, the oldest first. */ fn put(&mut self, a: usize, n: usize, what: u8, most: usize) -> Vec<(usize, u8)> { self.lies.push_back((a, n, what)); self.bytes += n; let mut o = vec![]; while self.bytes > most { let Some((a, n, w)) = self.lies.pop_front() else { break }; self.bytes -= n; o.push((a, w)); } o } }
static KEPT: std::sync::Mutex<Kept> = std::sync::Mutex::new(Kept { lies: std::collections::VecDeque::new(), bytes: 0 });
#[test] fn what_was_given_back_first_is_used_first() { let mut k = Kept { lies: Default::default(), bytes: 0 }; assert!(k.put(1, 10, 255, 25).is_empty() && k.put(2, 10, 4, 25).is_empty()); assert_eq!(k.put(3, 10, 255, 25), vec![(1, 255)]); assert_eq!(k.put(4, 30, 255, 25), vec![(2, 4), (3, 255), (4, 255)]); assert_eq!(k.bytes, 0); }
/// A block nobody may use now, not even the graphics chip. what: 255 a piece, else the class of a small one.
unsafe fn hold(a: usize, n: usize, what: u8) {
    std::ptr::write_bytes(a as *mut u8, 0xDD, n); let old = KEPT.lock().unwrap().put(a, n, what, keeping());
    for (b, w) in old { if w == 255 { std::ptr::write_bytes(b as *mut u8, 0, PIECE); PIECES.lock().unwrap().as_mut().unwrap().free.push(b); } else { HEAP.lock().unwrap().free[w as usize].push(b); } }
}
unsafe fn piece() -> P {
    let mut l = PIECES.lock().unwrap(); let p = l.get_or_insert_with(|| Pieces { later: Default::default(), blocks: Default::default(), free: vec![], used: Default::default() });
    if TIDY.load(Relaxed) == 0 { while let Some(&(b, m)) = p.later.front() { if !pm4::over(m) { break } p.later.pop_front(); empty(b, PIECE); p.free.push(b); } }
    else if p.free.is_empty() && keeping() == 0 { if let Some(&(b, m)) = p.later.front() { if pm4::over(m) { p.later.pop_front(); p.used.insert(b); drop(l); empty(b, PIECE); return b as P } } }
    if p.free.is_empty() { let b = low(BLOCK, 0x10000, 0x3000, 4) as usize; if b == 0 { return std::ptr::null_mut() } p.blocks.insert(b); p.free.extend((0..BLOCK / PIECE).rev().map(|i| b + i * PIECE)); p.used.insert(b); p.free.pop(); return b as P }
    let a = p.free.pop().unwrap(); p.used.insert(a); a as P
}
/// The start of the piece that holds this address, if it is one.
pub fn piece_of(a: usize) -> Option<usize> { let l = PIECES.lock().unwrap(); let p = l.as_ref()?; let b = *p.blocks.range(..=a).next_back()?; (a < b + BLOCK).then_some(b + (a - b) / PIECE * PIECE) }
/// Free (or just empty) a piece; false when the address is not one.
pub unsafe fn piece_free(a: usize, n: usize, release: bool) -> bool {
    let Some(b) = piece_of(a) else { return false }; let mut o = 0; VirtualProtect(b as P, PIECE, 4, &mut o); if !release { if keeping() > 0 { static N: AtomicUsize = AtomicUsize::new(0); let k = N.fetch_add(1, Relaxed) + 1; if k.is_power_of_two() { l!("TEST AID D1_TEST_FREED: a part of a piece is emptied, not filled with dd: {a:#x}, {n:#x} bytes, number {k}"); } } let e = if n == 0 { b + PIECE } else { (a + n).min(b + PIECE) }; std::ptr::write_bytes(a as *mut u8, 0, e - a); return true }
    if SHELVE.load(Relaxed) == 1 { if let Some(m) = pm4::mark() { let mut l = PIECES.lock().unwrap(); let p = l.as_mut().unwrap(); if p.used.remove(&b) { p.later.push_back((b, m)); } return true } }
    if keeping() > 0 { pm4::settle(); let had = PIECES.lock().unwrap().as_mut().unwrap().used.remove(&b); if had { hold(b, PIECE, 255); } return true }
    pm4::settle(); std::ptr::write_bytes(b as *mut u8, 0, PIECE); let mut l = PIECES.lock().unwrap(); let p = l.as_mut().unwrap(); if p.used.remove(&b) { p.free.push(b); } true
}
/// The shelf. In every step Destiny takes a new buffer of 0xeb000 bytes and gives an old one back. Freeing it meant waiting until the chip had finished everything (about 10 ms a step on the second PC, and then the chip had nothing to do
/// until the game was under way again: 7 of 41 ms idle), and the new one had to be made known to the driver (2 ms). Now what is given back lies here, still known to the chip, until all work handed over before is done;
/// then it is emptied and goes to the next request of its size. `shelve 0/1` on the live link, D1_TRY=shelve by turns.
struct Shelf { ours: std::collections::HashMap<usize, usize>, /* start, length, from when on it may be used, 0 as it came back, 1 being emptied, 2 empty */ lies: Vec<(usize, usize, u64, u8)>, bytes: usize }
static SHELF: std::sync::Mutex<Option<Shelf>> = std::sync::Mutex::new(None); pub static SHELVE: AtomicU32 = AtomicU32::new(1); const MOST: usize = 96 << 20;
/// D1_PROF: put on the shelf, taken from it, freed the slow way.
pub static SHELVED: [AtomicU32; 3] = [const { AtomicU32::new(0) }; 3];
/// Handed out again since the renderer last asked: what it remembers of the textures in there no longer holds.
pub static RENEWED: std::sync::Mutex<Vec<(usize, usize)>> = std::sync::Mutex::new(Vec::new());
unsafe fn taken(size: usize, align: usize) -> P {
    helper(); let mut l = SHELF.lock().unwrap(); let i = loop { let Some(s) = l.as_mut() else { return std::ptr::null_mut() }; let Some((i, x)) = s.lies.iter().enumerate().filter(|(_, x)| x.1 == size && x.0 % align == 0 && pm4::over(x.2)).max_by_key(|(_, x)| [1, 0, 2][x.3 as usize]) else { return std::ptr::null_mut() }; if x.3 != 1 { break i } drop(l); std::thread::yield_now(); l = SHELF.lock().unwrap(); };      // the one being emptied is ready in a moment, a new one costs far more
    let s = l.as_mut().unwrap(); let (a, n, _, clean) = s.lies.swap_remove(i); s.bytes -= n; s.ours.insert(a, n); drop(l); if clean != 2 { empty(a, n); } SHELVED[1].fetch_add(1, Relaxed); RENEWED.lock().unwrap().push((a, a + n)); a as P
}
/// Give back the whole allocation that starts here. False: not one for the shelf, free it as usual.
pub unsafe fn shelve(a: usize) -> bool {
    if keeping() > 0 { if let Some(s) = SHELF.lock().unwrap().as_mut() { s.ours.remove(&a); } return false }
    let mut l = SHELF.lock().unwrap(); let Some(s) = l.as_mut() else { return false }; let Some(n) = s.ours.remove(&a) else { return false };
    // All of it still there and writable, as it was given out?
    let mut m = [0usize; 6]; let whole = VirtualQuery(a as P, m.as_mut_ptr() as P, 48) != 0 && m[0] == a && m[3] >= n && m[4] as u32 == 0x1000 && (m[4] >> 32) as u32 == 4;
    let k = if whole && SHELVE.load(Relaxed) == 1 && s.bytes + n <= MOST { pm4::mark() } else { None }; let Some(k) = k else { SHELVED[2].fetch_add(1, Relaxed); return false };
    s.lies.push((a, n, k, 0)); s.bytes += n; SHELVED[0].fetch_add(1, Relaxed); true
}
/// Copies without a picture (test players): the game takes 3.4 GB and touches 0.7. Windows counts what is taken, so eleven of them wanted 37 GB (27 Dec 2026). Blocks of 4 MB and more are only set aside for them; a quarter
/// megabyte becomes real when somebody first touches it (veh in lib.rs), or before Windows itself writes there (`need`: ReadFile). D1_EAGER=1: all at once, as in a copy with a picture.
static LAZY: std::sync::RwLock<BTreeMap<usize, usize>> = std::sync::RwLock::new(BTreeMap::new()); const BIT: usize = 0x4_0000; pub const MUCH: usize = 4 << 20;
pub fn sparing() -> bool { static ON: std::sync::OnceLock<bool> = std::sync::OnceLock::new(); *ON.get_or_init(|| env("D1_NO_RENDER").is_some() && env("D1_EAGER").is_none() && unsafe { GetProcAddress(GetModuleHandleW(w("kernelx.dll").as_ptr()), c"ReadFile".as_ptr()) as usize == s_ReadFile as *const () as usize }) } /* an older kernelx.dll beside this one goes past s_ReadFile: then nothing is put off */
pub fn put_off(a: usize, n: usize) { LAZY.write().unwrap().insert(a, a + n); }
fn put_off_at(x: usize) -> Option<(usize, usize)> { LAZY.read().unwrap().range(..=x).next_back().filter(|r| x < *r.1).map(|r| (*r.0, *r.1)) }
/// All of this would be fetched again when somebody touches it (the first megabyte of the picture heap would not).
pub fn comes_back(a: usize, end: usize) -> bool { put_off_at(a).is_some_and(|r| end <= r.1) }
/// The piece around this address becomes real. False: not one of these, or it is there and shut on purpose.
/// Quarter megabytes (in the picture heap 64 KB) fetched because of: a touch, Windows writing or the game changing the protection.
pub static FETCHED: [AtomicU32; 3] = [const { AtomicU32::new(0) }; 3];
pub unsafe fn fill(x: usize) -> bool {
    if !sparing() || x < lo() || x >= HI { return false } let Some((a, end)) = put_off_at(x) else { return false };
    let mut m = [0usize; 6]; if VirtualQuery(x as P, m.as_mut_ptr() as P, 48) == 0 { return false } if m[4] as u32 == 0x1000 { return (m[4] >> 32) as u32 == 4 }      // another thread was quicker
    let bit = if cargo::heap().contains(&x) { 0x4000 } else { BIT }; let s = (x & !(bit - 1)).max(a & !0xfff); let e = ((x & !(bit - 1)) + bit).min((end + 0xfff) & !0xfff); !VirtualAlloc(s as P, e - s, 0x1000, 4).is_null()
}
/// Windows is about to write here (or the game shuts it): that does not come by way of an exception.
pub unsafe fn need(a: usize, n: usize) { if !sparing() || n == 0 || a < lo() || a >= HI || put_off_at(a).is_none() && put_off_at(a + n - 1).is_none() { return } let mut p = a; while p < a + n { let mut m = [0usize; 6]; if VirtualQuery(p as P, m.as_mut_ptr() as P, 48) == 0 { return } if m[4] as u32 != 0x1000 { if cargo::heap().contains(&p) { FETCHED[1].fetch_add(1, Relaxed); if let Some((s, end)) = put_off_at(p) { let e = (a + n + 0xfff & !0xfff).min(m[0] + m[3]).min(end); let q = (p & !0xfff).max(s); if !VirtualAlloc(q as P, e - q, 0x1000, 4).is_null() { p = e; continue } } } fill(p); p = (p & !0x3fff) + 0x4000; } else { p = m[0] + m[3]; } } }
/// The heap for pictures and shapes (1.17 GB of a 2.5 GB reservation). In a copy without a picture nothing reads what is in it: over a whole match only the game's own tidying (exe+0x845c40, moving things about in it) and the
/// uploads touched it (27 Dec 2026, logs/seq/who.py). So all of its addresses show the same one megabyte. False: could not be done, take it the usual way. Not in use: the driver reads small descriptions there while loading (CreateSamplerState) and fell over the rubbish. D1_SINK=1: do it anyway.
pub unsafe fn sink(a: usize, n: usize) -> bool {
    #[link(name = "kernel32")] extern "system" { fn CreateFileMappingW(f: P, s: P, prot: u32, hi: u32, lo: u32, name: *const u16) -> P; fn MapViewOfFileEx(h: P, acc: u32, hi: u32, lo: u32, n: usize, at: P) -> P; }
    const ONE: usize = 1 << 20; if !sparing() || n < 1 << 30 || a % ONE != 0 && a % 0x10000 != 0 || n % 0x10000 != 0 || env("D1_SINK").as_deref() != Some("1") { return false }
    let mut m = [0usize; 6]; if VirtualQuery(a as P, m.as_mut_ptr() as P, 48) == 0 || m[4] as u32 != 0x2000 || m[0] + m[3] < a + n { return false } let base = m[1]; let end = extent(base);
    /* what lies before it (the heap's own small administration) is carried over */ let mut held: Vec<(usize, u32, Vec<u8>)> = vec![]; let mut q = [0usize; 6]; let mut p = base; while p < end { if VirtualQuery(p as P, q.as_mut_ptr() as P, 48) == 0 { return false } let e = (q[0] + q[3]).min(end); if q[4] as u32 == 0x1000 { let pr = (q[4] >> 32) as u32; if e > a || pr != 4 { l!("SINK: something is there already at {p:#x}"); return false } held.push((p, pr, std::slice::from_raw_parts(p as *const u8, e - p).to_vec())); } p = e; }
    let h = CreateFileMappingW(usize::MAX as P, std::ptr::null_mut(), 4, 0, ONE as u32, std::ptr::null()); if h.is_null() || VirtualFree(base as P, 0, 0x8000) == 0 { return false }
    let mut p = a; let mut bad = 0; while p < a + n { let k = ONE.min(a + n - p); if MapViewOfFileEx(h, 2, 0, 0, k, p as P).is_null() { bad += 1; VirtualAlloc(p as P, k, 0x3000, 4); } p += k; }
    if a > base { VirtualAlloc(base as P, a - base, 0x2000, 4); for (p, pr, v) in &held { if VirtualAlloc(*p as P, v.len(), 0x1000, *pr).is_null() { l!("SINK: the start is gone"); } else { std::ptr::copy_nonoverlapping(v.as_ptr(), *p as *mut u8, v.len()); } } } if end > a + n { VirtualAlloc((a + n) as P, end - a - n, 0x2000, 4); }
    l!("SINK: {} MB at {a:#x} show one megabyte ({bad} pieces taken the usual way)", n >> 20); true
}
pub fn let_go(a: usize) { if sparing() { LAZY.write().unwrap().remove(&a); } }
pub unsafe fn low(size: usize, align: usize, ty: u32, prot: u32) -> P {
    let _t = prof::on().then(|| Timed(std::time::Instant::now()));
    if size <= PIECE && align <= PIECE && ty == 0x3000 && prot == 4 { return piece() }
    let size = if ty == 0x3000 && prot == 4 { (size + 0xfff) & !0xfff } else { size }; let ours = ty == 0x3000 && prot == 4 && size != BLOCK && size <= 8 << 20; if ours { let p = taken(size, align.max(0x10000)); if !p.is_null() { return p } }
    let a = align.max(0x10000); let n = (size + 0xffff) & !0xffff;
    if cargo::in_its_way(size) { let s = (NEXT.load(Relaxed) + a - 1) & !(a - 1); let r = VirtualAlloc(s as P, 0x10000, 0x2000, 1); l!("TEST AID D1_TEST_HEAP={}: {:#x} is taken before the heap comes: {}", cargo::aid(), s, !r.is_null()); }
    for _ in 0..4096 {
        let c = NEXT.load(Relaxed); let s = (c + a - 1) & !(a - 1); if s + n > HI { break }
        if NEXT.compare_exchange(c, s + n + 0x10000, Relaxed, Relaxed).is_err() { continue }
        let off = ty == 0x3000 && prot == 4 && size >= MUCH && sparing(); let ty = if off { 0x2000 } else { ty };
        let r = VirtualAlloc(s as P, size, if ty & 0x2000 != 0 && WATCH && !blind() /* only keep.rs asks what was written, for the graphics card. On Wine every first touch of a page would cost an exception */ { ty | 0x20_0000 } else { ty }, prot); if !r.is_null() { if off { put_off(r as usize, size); } if ty & 0x3000 == 0x2000 { cargo::reserved(r as usize, size); } if ours { SHELF.lock().unwrap().get_or_insert_with(|| Shelf { ours: Default::default(), lies: vec![], bytes: 0 }).ours.insert(r as usize, size); } came(r as usize, size); return r }
    }
    l!("LOW MEMORY allocation failed: {size:#x}"); std::ptr::null_mut()
}
// XMemAlloc: power-of-two blocks (so naturally aligned) from 1 MB chunks; larger requests get their own pages.
const CH: usize = 1 << 20;
struct Heap { free: [Vec<usize>; 20], cur: [(usize, usize); 20], class: std::collections::BTreeMap<usize, (u8, usize)> }
static HEAP: std::sync::Mutex<Heap> = std::sync::Mutex::new(Heap { free: [const { Vec::new() }; 20], cur: [(0, 0); 20], class: std::collections::BTreeMap::new() });
pub unsafe fn alloc(n: usize, attr: u64) -> P {
    let al = 1usize << ((attr >> 24) & 31).clamp(4, 22);
    let c = n.max(al).max(16).next_power_of_two().trailing_zeros() as usize;
    if c >= 16 { let p = low(n.max(1), al, 0x3000, 4) as usize; if p != 0 { HEAP.lock().unwrap().class.insert(p, (255, n)); } return p as P }
    let mut h = HEAP.lock().unwrap();
    let p = if let Some(p) = h.free[c].pop() { p } else {
        if h.cur[c].0 == h.cur[c].1 { let b = low(CH, 0x10000, 0x3000, 4) as usize; if b == 0 { return std::ptr::null_mut() } h.cur[c] = (b, b + CH); h.class.insert(b, (c as u8, CH)); }
        h.cur[c].0 += 1 << c; h.cur[c].0 - (1 << c)
    };
    drop(h); std::ptr::write_bytes(p as *mut u8, 0, 1 << c); p as P
}
pub unsafe fn free(p: P) {
    if p.is_null() { return } let a = p as usize; let mut h = HEAP.lock().unwrap();
    let Some((&b, &(c, n))) = h.class.range(..=a).next_back() else { return l!("XMemFree of unknown {a:#x}") };
    if c == 255 && b == a { h.class.remove(&b); drop(h); if piece_free(a, 0, true) || shelve(b) { return } pm4::memory_freed(b); let e = extent(b); let_go(b); VirtualFree(p, 0, 0x8000); gone(b, e); } else if c < 16 && a < b + n { if keeping() > 0 { drop(h); hold(a, 1 << c, c); } else { h.free[c as usize].push(a) } } else { l!("XMemFree of unknown {a:#x}") }
}
/// True when [a, a+n) is committed memory in the GPU-visible range.
pub unsafe fn ok(a: usize, n: usize) -> bool {
    if a < lo() || a + n > HI { return false }
    // Each thread first looks at the regions it met last; this is asked dozens of times per draw.
    thread_local! { static NEAR: std::cell::RefCell<[(usize, usize, usize); 64]> = const { std::cell::RefCell::new([(0, 0, 0); 64]) } } let e = GONE.load(Relaxed); let w = a >> 21 & 63;
    if NEAR.with(|x| { let r = x.borrow()[w]; r.0 == e && r.1 <= a && a + n <= r.2 }) { return true }
    if !region_ok(a, n, w, |r| NEAR.with(|x| x.borrow_mut()[w] = r)) { return false } true
}
unsafe fn region_ok(a: usize, n: usize, _w: usize, keep: impl Fn((usize, usize, usize))) -> bool {
    // Windows is slow to describe huge regions, so answers are kept until something is freed.
    let e = GONE.load(Relaxed); let mut c = SEEN.lock().unwrap();
    let mut p = a; while p < a + n {
        if let Some((&s, &end)) = c.range(..=p).next_back() { if p < end { keep((e, s, end)); p = end; continue } }
        let mut m = [0usize; 6]; if VirtualQuery(p as P, m.as_mut_ptr() as P, 48) == 0 { return false }
        let st = (m[4] & 0xffff_ffff) as u32; let pr = (m[4] >> 32) as u32; if st == 0x2000 { if let Some((_, end)) = put_off_at(p) { let e = (m[0] + m[3]).min(end); c.insert(m[0].max(p), e); p = e; continue } }      /* only set aside so far (LAZY): it is there as soon as it is asked for. Before, every write of the drawing code there was dropped and logged, 17 million a bot */
        if st != 0x1000 || pr & 0x101 != 0 { return false } c.insert(m[0], m[0] + m[3]); p = m[0] + m[3];
    } true
}
/// Alone, since it moves everything: D1_NO_RENDER=1 D1_HIGH=1 cargo test high_up -- --ignored
#[cfg(test)] #[test] #[ignore] fn high_up() { unsafe {
    settle_down(); assert!(shift() == UP && lo() == LO + UP); let h = low(0xA000_0000, 0x10000, 0x2000, 4) as usize; let p = low(0x10000, 0x10000, 0x3000, 4) as usize; for a in [h, p] { assert!(a >= 448 << 30 && a < 512 << 30, "{a:#x}"); }
    *(p as *mut u32) = 7; assert!(ok(p, 4) && !ok(0x1000, 4)); assert_eq!(cargo::heap(), h..h + 0xA000_0000); assert_eq!(p & 0x1f_ffff_ffff, (p - UP) & 0x1f_ffff_ffff);
} }
