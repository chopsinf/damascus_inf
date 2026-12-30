//! Geometry that does not change is read from the graphics card's own memory instead of the game's. The shaders find every 16 KB page through a table, so a page
//! moves by changing its entry. Windows notes which pages are written (write watch, set when the memory is taken); a page that was goes back to the game's memory at once.
//! D1_KEEP_MB=0 turns it off. (The idea of the write watch: Project Tiger, 25 Dec 2026.)
use super::*;
#[link(name = "kernel32")] extern "system" { fn GetWriteWatch(flags: u32, base: P, n: usize, list: *mut usize, count: *mut usize, size: *mut u32) -> u32; }
const PAGE: usize = 1 << 14;
#[derive(Clone, Copy, PartialEq)] enum At { Game, Copying(u64), Card, Never }
/// For comparing in one and the same scene: the live link's "keep" turns it off and on.
pub static OFF: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false); pub static SOME: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);
/// Asking Windows what was written took the drawing thread 0.5 ms a picture. A thread of ours asks now, while the drawing thread goes on, and the answers are used before the portion is handed to the chip: only then does it look at the
/// table of pages, so they are in time for every draw. D1_KEEP_ASIDE=0: as before.
struct Asker { ask: std::sync::mpsc::Sender<Vec<(usize, usize)>>, told: std::sync::mpsc::Receiver<Vec<Wrote>>, /* the frame, and which runs were asked about */ open: Option<(u64, Vec<usize>)> }
/// Five of a match's eight portions a picture draw nothing (they only carry labels), but each was asked for, a third of a millisecond for 19,000 pages in 480 pieces, and there the drawing thread had nothing to do but wait: 1.6 to 2 ms a picture on the first PC
/// (`geometry watch`, 27 Dec 2026). Only draws read the table of pages; so the first draw of a portion asks. Windows goes on noting what is written until then, nothing is missed. `unasked 0` on the live link, D1_UNASKED=0: for every portion, as before.
pub static UNASKED: std::sync::LazyLock<AtomicU32> = std::sync::LazyLock::new(|| AtomicU32::new(env("D1_UNASKED").is_none_or(|x| x != "0") as u32)); /* D1_PROF: portions nobody asked for */ pub static SPARED: AtomicU32 = AtomicU32::new(0);
/// The pages of ours in which something was written, in order; None: Windows does not watch there.
type Wrote = Option<Vec<usize>>;
unsafe fn written(a: usize, b: usize, list: &mut Vec<usize>) -> Wrote {
    let n = (b - a + 1) * PAGE; list.resize((n / 4096).max(list.len()), 0); let (mut c, mut size) = (n / 4096, 0u32);
    // Asking is cheap; starting over makes Windows forget its translations for all of it, so only where something was written.
    if GetWriteWatch(0, (a * PAGE) as P, n, list.as_mut_ptr(), &mut c, &mut size) == 0 && c == 0 { return Some(vec![]) } c = n / 4096;
    if GetWriteWatch(1, (a * PAGE) as P, n, list.as_mut_ptr(), &mut c, &mut size) != 0 { return None }
    let mut v: Vec<usize> = list[..c].iter().map(|w| w / PAGE).collect(); v.dedup(); Some(v)
}
fn asker() -> Option<Asker> {
    if env("D1_KEEP_ASIDE").is_some_and(|x| x == "0") { return None } let (ask, asked) = std::sync::mpsc::channel::<Vec<(usize, usize)>>(); let (tell, told) = std::sync::mpsc::channel();
    std::thread::spawn(move || { let mut list = vec![]; for v in asked { if tell.send(v.into_iter().map(|(a, b)| unsafe { written(a, b, &mut list) }).collect()).is_err() { return } } }); Some(Asker { ask, told, open: None })
}
struct Page { hits: u32, host: u64, at: At, slot: u32, since: u64, tries: u32, seen: u64 }
#[derive(Default)] pub struct Keep { buf: vk::Buffer, dev: u64, pub on: bool, free: Vec<u32>, grave: Vec<(u64, u32)>, pages: BTreeMap<usize, Page>, ranges: HashMap<(u64, u64), u64>, runs: Vec<(usize, usize, u64)>, first: u64, stale: bool, copying: Vec<usize>, list: Vec<usize>, last: u64, back: u64, asker: Option<Asker>, /* a portion has begun and nobody has asked for it yet */ pub(super) due: bool }
impl Vk {
    pub(super) unsafe fn keep_start(&mut self) {
        let mut mb = env("D1_KEEP_MB").and_then(|x| x.parse::<usize>().ok()).unwrap_or(if gcn::HIGH.load(Relaxed) { 256 } else if self.shared { 0 } else { 512 });      // where the chip shares the PC's memory a copy gained nothing (the second PC, 25 Dec 2026) and cost 6 ms a frame of processor time. Intel: on, because the shaders go through the page table then; with the addresses put straight into the descriptors the UHD 770 lost its device as soon as a map was drawn (26 Dec 2026, cause not found)
        while mb >= 32 { let n = mb << 20; if let Ok((b, d)) = self.keep_buffer(n, vk::BufferUsageFlags::empty()) { self.keep.buf = b; self.keep.dev = d; self.keep.on = true; self.keep.asker = asker(); self.keep.free = (0..(n / PAGE) as u32).rev().collect(); l!("KEEP {mb} MB of graphics memory for geometry"); return } mb /= 2; }
        l!("KEEP off");
    }
    /// In the card's own memory, filled by the chip only.
    pub(super) unsafe fn keep_buffer(&self, n: usize, more: vk::BufferUsageFlags) -> R<(vk::Buffer, u64)> {
        let u = vk::BufferUsageFlags::STORAGE_BUFFER | vk::BufferUsageFlags::SHADER_DEVICE_ADDRESS | vk::BufferUsageFlags::TRANSFER_DST | more; let b = self.dev.create_buffer(&vk::BufferCreateInfo::default().size(n as u64).usage(u), None)?; let r = self.dev.get_buffer_memory_requirements(b);
        let t = self.mem_type(r.memory_type_bits, vk::MemoryPropertyFlags::DEVICE_LOCAL).ok_or(vk::Result::ERROR_OUT_OF_DEVICE_MEMORY)?; let mut fl = vk::MemoryAllocateFlagsInfo::default().flags(vk::MemoryAllocateFlags::DEVICE_ADDRESS);
        match self.dev.allocate_memory(&vk::MemoryAllocateInfo::default().allocation_size(r.size).memory_type_index(t).push_next(&mut fl), None) { Ok(m) => { self.dev.bind_buffer_memory(b, m, 0)?; Ok((b, self.dev.get_buffer_device_address(&vk::BufferDeviceAddressInfo::default().buffer(b)))) } Err(e) => { self.dev.destroy_buffer(b, None); Err(e) } }
    }
    /// A draw reads these bytes on the graphics card.
    pub(super) unsafe fn keep_seen(&mut self, a: u64, n: u64) {
        if !self.keep.on || (a as usize) < mem::LO || n > 64 << 20 { return } let _p = prof::scope(6); let f = self.frame;
        if let Some(x) = self.keep.ranges.get_mut(&(a, n)) { if f < *x { return } *x = f + 500 + (a >> 8) % 256; } else { self.keep.ranges.insert((a, n), f + 500 + (a >> 8) % 256); }
        // Many draws point into the same large buffers: their pages are marked in one walk, and only rarely.
        // A new piece of a buffer that was walked a moment ago: at the start of a match thousands of those come at once, and walking the same pages again for each was 3 ms a picture. A page missed this way comes with the next walk.
        let (i0, i1) = (a as usize / PAGE, (a + n - 1) as usize / PAGE); { let near = |i: usize| self.keep.pages.get(&i).is_some_and(|p| f < p.seen + 60); if near(i0) && (i1 == i0 || near(i1) && (i1 - i0 < 3 || near((i0 + i1) / 2))) { return } } let mut had = 0; for (_, p) in self.keep.pages.range_mut(i0..=i1) { p.seen = f; had += 1; } if had == i1 - i0 + 1 { return }
        for i in a as usize / PAGE..=(a + n - 1) as usize / PAGE {
            if let Some(p) = self.keep.pages.get_mut(&i) { p.seen = f; continue }
            let g = i * PAGE; let Some((&s, &(l, _, _, d))) = self.imports.range(..=g).next_back() else { continue }; if g + PAGE > s + l { continue }
            self.keep.pages.insert(i, Page { hits: 0, host: d.wrapping_sub((s - BASE) as u64), at: At::Game, slot: 0, since: f, tries: 0, seen: f }); self.keep.stale = true;
        }
    }
    /// Before each portion of the game's drawing: what was written meanwhile, what has arrived on the card, what can go there.
    pub unsafe fn keep_check(&mut self) {
        if self.keep.due { SPARED.fetch_add(1, Relaxed); } self.keep.due = self.keep.on && UNASKED.load(Relaxed) == 1; if !self.keep.due { self.keep_ask(); }
    }
    pub(super) unsafe fn keep_ask(&mut self) {
        self.keep.due = false; self.keep_join(); if !self.keep.on || self.keep.pages.is_empty() || self.lost { return } let _p = prof::scope(13); let f = self.frame; let k = &mut self.keep;
        if k.stale { k.stale = false; k.runs.clear(); for (&i, p) in &k.pages { if p.at == At::Never { continue } match k.runs.last_mut() { Some(r) if i - r.1 <= 4 && i - r.0 < 128 => { r.1 = i; r.2 = r.2.max(p.since); } _ => k.runs.push((i, i, p.since)) } } }      // pieces of memory taken apart lie further from each other than this. In blocks: where something is written all the time only that block is looked at again and again
        // All of it before every portion. Until 26 Dec 2026 all only once a picture, and before its other portions only where something had been written in the last 120 pictures: at 120 a second that is one, and memory left alone for longer and written between
        // two portions was drawn once with what had been there before (a wedge of one colour over the picture, now and then, mostly at a new life). `keep some` on the live link: as it was.
        let all = f != k.first || !SOME.load(Relaxed); k.first = f;
        let which: Vec<usize> = (0..k.runs.len()).filter(|&i| all || f <= k.runs[i].2 + 120).collect();
        if let Some(x) = k.asker.as_mut() { if x.ask.send(which.iter().map(|&i| (k.runs[i].0, k.runs[i].1)).collect()).is_ok() { x.open = Some((f, which)); return } }
        let mut list = std::mem::take(&mut k.list); let v = which.iter().map(|&i| written(k.runs[i].0, k.runs[i].1, &mut list)).collect(); k.list = list; self.keep_apply(f, which, v);
    }
    /// The answers to what was asked for this portion, before it goes to the chip.
    pub(super) unsafe fn keep_join(&mut self) {
        let Some(x) = self.keep.asker.as_mut() else { return }; let Some((f, which)) = x.open.take() else { return }; let _p = prof::scope(13); let v = x.told.recv(); if self.lost { return }
        match v { Ok(v) => self.keep_apply(f, which, v), Err(_) => self.keep.asker = None }
    }
    unsafe fn keep_apply(&mut self, f: u64, which: Vec<usize>, wrote: Vec<Wrote>) {
        let mut k = std::mem::take(&mut self.keep); let done = self.desk.0.lock().unwrap().done; let mut bad = vec![];
        for (n, w) in which.into_iter().zip(wrote) { let (a, b, _) = k.runs[n]; let Some(w) = w else { bad.push((a, b)); continue }; if w.is_empty() { continue }
            k.runs[n].2 = f; for i in w { let Some(p) = k.pages.get_mut(&i) else { continue };
                match p.at { At::Card => { self.set_page(Self::idx(i * PAGE), p.host); k.grave.push((self.seq + 1, p.slot)); p.at = At::Game; p.tries += 1; k.back += 1; } At::Copying(_) => { k.grave.push((self.seq + 1, p.slot)); p.at = At::Game; p.tries += 1; } At::Game => { p.hits += 1; } _ => {} } p.since = f; if p.at == At::Game && (p.hits > 40 || p.tries > 6) { p.at = At::Never; k.stale = true; } } }      // written all the time: left alone, and no longer watched
        for (a, b) in bad { static SAID: AtomicUsize = AtomicUsize::new(0); if SAID.fetch_add(1, Relaxed) < 5 { l!("KEEP no write watch at {:#x}+{:#x}", a * PAGE, (b - a + 1) * PAGE); } for (&i, p) in k.pages.range_mut(a..=b) { match p.at { At::Card => { self.set_page(Self::idx(i * PAGE), p.host); k.grave.push((self.seq + 1, p.slot)); } At::Copying(_) => k.grave.push((self.seq + 1, p.slot)), _ => {} } p.at = At::Never; } k.stale = true; }
        if OFF.load(Relaxed) { for (&i, p) in k.pages.iter_mut() { if p.at == At::Card { self.set_page(Self::idx(i * PAGE), p.host); k.grave.push((self.seq + 1, p.slot)); p.at = At::Game; p.since = f; } } }
        // Copied, and not written since: from now on it is read there.
        let c = std::mem::take(&mut k.copying); for i in c { let Some(p) = k.pages.get_mut(&i) else { continue }; if let At::Copying(q) = p.at { if q <= done { self.set_page(Self::idx(i * PAGE), (k.dev + p.slot as u64 * PAGE as u64).wrapping_sub((i * PAGE - BASE) as u64)); p.at = At::Card; } else { k.copying.push(i); } } }
        { let free = &mut k.free; k.grave.retain(|&(q, s)| if q <= done { free.push(s); false } else { true }); }
        let b = beats(); if f >= k.last + 4 * b && !OFF.load(Relaxed) { k.last = f;
            // Still for a while (longer each time it was not), and in use.
            let go: Vec<usize> = k.pages.iter().filter(|(_, p)| p.at == At::Game && f > p.since + ((8u64 << p.tries.min(7)) * (pace::rate() as u64 / 30).max(1)) && f < p.seen + 1500).map(|x| *x.0).take(1024.min(k.free.len())).collect();
            if !go.is_empty() { self.begin(); self.barrier(); let mut by: HashMap<vk::Buffer, Vec<vk::BufferCopy>> = HashMap::default();
                for i in go { let g = i * PAGE; let Some((&s, &(l, b, _, _))) = self.imports.range(..=g).next_back() else { continue }; if g + PAGE > s + l { continue } let slot = k.free.pop().unwrap(); by.entry(b).or_default().push(vk::BufferCopy { src_offset: (g - s) as u64, dst_offset: slot as u64 * PAGE as u64, size: PAGE as u64 }); let p = k.pages.get_mut(&i).unwrap(); p.slot = slot; p.at = At::Copying(self.seq + 1); k.copying.push(i); }
                for (b, c) in by { self.rec.cmd_copy_buffer(b, k.buf, &c); } self.barrier(); }
            // Not used for almost a minute: forgotten.
            if f % 256 < 4 * b { let q = self.seq + 1; let mut off = vec![]; for (&i, p) in &k.pages { if f > p.seen + 1600 && !matches!(p.at, At::Copying(_)) { off.push(i); } } for i in off { let p = k.pages.remove(&i).unwrap(); if p.at == At::Card { self.set_page(Self::idx(i * PAGE), p.host); k.grave.push((q, p.slot)); } k.stale = true; } k.ranges.retain(|_, x| f < *x + 900);
                if prof::on() { l!("KEEP {} pages known, {} on the card, {} went back, {} runs, {} free", k.pages.len(), k.pages.values().filter(|p| p.at == At::Card).count(), k.back, k.runs.len(), k.free.len()); } k.back = 0; }
        }
        self.keep = k;
    }
    /// The game's own lists wrote there, in the middle of a portion. Windows is asked once for each order of the game (`keep_ask`), so the draws after such a write still read the card's copy, with what had been there before, until the next order. Those pages go back
    /// at once. (Whoever still read the old bytes has been waited for: pm4.rs `early`, `flush`.) D1_KEEP_LISTS=0: as before 30 Dec 2026.
    pub(super) unsafe fn keep_wrote(&mut self, a: u64, n: u64) {
        static T: std::sync::OnceLock<bool> = std::sync::OnceLock::new(); if !self.keep.on || n == 0 || !*T.get_or_init(|| env("D1_KEEP_LISTS").is_none_or(|x| x != "0")) { return }
        let a = (a & 0xff_ffff_ffff) as usize; let (f, q) = (self.frame, self.seq + 1); let hit: Vec<usize> = self.keep.pages.range(a / PAGE..=(a + n as usize - 1) / PAGE).filter(|(_, p)| matches!(p.at, At::Card | At::Copying(_))).map(|x| *x.0).collect();
        for i in hit { let p = self.keep.pages.get_mut(&i).unwrap(); let (was, host, slot) = (p.at, p.host, p.slot); p.at = At::Game; p.tries += 1; p.since = f; if was == At::Card { self.set_page(Self::idx(i * PAGE), host); self.keep.back += 1; } self.keep.grave.push((q, slot)); }
    }
    /// Memory is about to be freed (the GPU has finished everything).
    pub(super) unsafe fn keep_drop(&mut self, a: usize, end: usize) {
        let gone: Vec<usize> = self.keep.pages.range(a / PAGE..end.div_ceil(PAGE)).map(|x| *x.0).collect(); for i in gone { let p = self.keep.pages.remove(&i).unwrap(); if matches!(p.at, At::Card | At::Copying(_)) { self.set_page(Self::idx(i * PAGE), p.host); self.keep.free.push(p.slot); } self.keep.stale = true; }
        self.keep.ranges.retain(|k, _| k.0 as usize + k.1 as usize <= a || k.0 as usize >= end);
    }
}
