// SPDX-License-Identifier: GPL-2.0-or-later
//! Vulkan renderer for the console's draws. Structure and register use follow d1native's draw.c (GPL-2.0-or-later, see
//! gcn/CREDITS-d1native.md), rewritten and simplified: every draw is its own render pass, and all work finishes before fences are released.
use super::*;
use crate::{gcn, pm4::{cpu, Draw, Regs}};
use ash::vk; use ash::vk::Handle;
use std::collections::{BTreeMap};
/// Tables with a quick key mix; the standard one is made to resist attackers, which costs time on every draw.
#[derive(Default, Clone, Copy)] pub struct Mix(u64);
impl std::hash::Hasher for Mix { fn finish(&self) -> u64 { self.0 ^ self.0 >> 32 } fn write(&mut self, b: &[u8]) { for c in b.chunks(8) { let mut v = [0u8; 8]; v[..c.len()].copy_from_slice(c); self.write_u64(u64::from_le_bytes(v)); } } fn write_u64(&mut self, v: u64) { self.0 = (self.0.rotate_left(5) ^ v).wrapping_mul(0x9E3779B97F4A7C15); } fn write_u32(&mut self, v: u32) { self.write_u64(v as u64) } fn write_usize(&mut self, v: usize) { self.write_u64(v as u64) } fn write_u8(&mut self, v: u8) { self.write_u64(v as u64) } }
type HashMap<K, V> = std::collections::HashMap<K, V, std::hash::BuildHasherDefault<Mix>>;

const BASE: usize = 0x10_0000_0000; // GCN_MEM_BASE
const _: () = assert!(UPLOAD_VA + UPLOAD <= BASE + (PAGES << 14) && FAST_VA + FAST <= UPLOAD_VA);      // past the window they would lie over the game's own memory
#[path = "keep.rs"] pub mod keep; #[path = "press.rs"] pub mod press;
const PAGES: usize = 1 << 21;                       // the shaders' page table: 16 KB pages over a 32 GB window
const SLOTS: usize = 12; // sets of buffers: one is being recorded while the GPU works through the others. The game hands over about eight portions a frame, each with its labels; with four sets it kept waiting
const UPLOAD_VA: usize = 0x17_E000_0000; const UP_SEG: usize = 40 << 20; const UPLOAD: usize = SLOTS * UP_SEG; // guest address our own data appears at
const FAST_VA: usize = 0x17_D000_0000; const FA_SEG: usize = 21 << 20; const FAST: usize = SLOTS * FA_SEG; // the same, for what shaders read again and again: it lies in the graphics card's own memory
/// Live link `omit HEX`: draws with the pixel shader at this address (without its last two digits) are left out, to see what they paint. 0: none.
pub static OMIT: AtomicU32 = AtomicU32::new(0);
/// `wipes 0/1` on the live link: a clear that no draw came after is lost (as before 28 Dec 2026), or made when the game closes the picture. LOST counts those.
pub static WIPES: AtomicU32 = AtomicU32::new(1); pub static LOST: AtomicU32 = AtomicU32::new(0);
pub static ONECUBE: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);
const GEN: vk::ImageLayout = vk::ImageLayout::GENERAL;

/// Is `a` the size `b` with the console's padding?
fn pads(a: u32, b: u32) -> bool { a >= b && a - b <= 64 && a <= b + b / 2 + 8 }
/// Is this the size of one of the screen's own steps: the screen itself, a fraction of it (800x450, 640x360, .. 80x45), or what the brightness and blur steps make of those? Painted anew in every frame out of the frame itself.
/// All else (icons, armour colours, shadows, tables) may be painted once and kept.
/// How large the game paints its world: 1600x900 as on the Xbox One, or the 1920x1080 it has built in as well. A graphics card of its own gets the larger one (half a millisecond more on an RTX 3080 Ti, 27 Dec 2026), a chip inside the processor stays at 900.
/// D1_SIZE=900|1080 says otherwise, `size` on the live link changes it. exe+0x15f6bd4 is the console's own request, taken with the next picture (Project Tiger, d1_render_res.c, GPL-2.0).
pub static LARGE: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);
unsafe fn sized() { let b = GetModuleHandleW(std::ptr::null()) as usize; let want = if LARGE.load(Relaxed) { 1080 } else { 900 }; let h = *((b + 0x15f6bd0) as *const u32); if h != want && matches!(h, 900 | 1080) { *((b + 0x15f6bd4) as *mut i32) = (want == 900) as i32; } }
fn screenish(w: u32, h: u32) -> bool { w >= 80 && w <= 1920 && (w * 9).abs_diff(h * 16) <= 16 || matches!((w, h), (320, 900) | (80, 90) | (40, 90) | (40, 1)) }
/// Which of the surfaces put away (its name: the size it was used with last; its real size; when it was drawn into) can stand in for a new one of this size? The latest that is large enough and differs by padding alone from what is asked, in its real size.
/// `kindred` does not carry over: 256x192 is kin to 256x160 and to 256x128, 256x128 to 256x96, but 256x96 no more to 256x160. A HUD surface drawn as 160, 192, 128 and 96 lines in turn was put away as 96 and never found as 160.
fn stand_in(all: impl Iterator<Item = ((u32, u32), (u32, u32), u64)>, asked: (u32, u32), fit: Option<(u32, u32)>) -> Option<(u32, u32)> { all.filter(|x| x.1.0 >= asked.0 && x.1.1 >= asked.1 && kindred(x.1, asked) && fit.is_none_or(|f| f == x.1)).max_by_key(|x| x.2).map(|x| x.0) }
#[test] fn a_piece_in_four_sizes_is_found() { let away = [((256, 96), (256, 192), 7u64), ((704, 160), (704, 192), 9), ((256, 128), (256, 128), 8)]; assert_eq!(stand_in(away.into_iter(), (256, 160), None), Some((256, 96))); assert_eq!(stand_in(away.into_iter(), (256, 160), Some((256, 160))), None); assert_eq!(stand_in(away.into_iter(), (1024, 160), None), None); }
/// `sizes 0/1` on the live link, D1_SIZES=0: a new one each time, as before.
pub static SIZES: AtomicU32 = AtomicU32::new(1);
fn kindred(a: (u32, u32), b: (u32, u32)) -> bool { pads(a.0.max(b.0), a.0.min(b.0)) && pads(a.1.max(b.1), a.1.min(b.1)) }
pub struct Image { img: vk::Image, mem: vk::DeviceMemory, view: vk::ImageView, w: u32, h: u32, fmt: vk::Format, size: u64 }
/// A copy the game asked for, while its original still looks the same: `real` if it was made, otherwise readers get the original.
struct Loan { src: (u64, i32), dst: (u64, i32), gen: u64, real: bool, missed: bool }
struct Target { /* a clear that was put off, see `fast_clear` */ owed: Option<([u32; 2], u32)>, pour: bool, used: (u32, u32), att: vk::ImageView, stencil: u64, im: Image, cmask: u64, clear: bool, gen: u64, /* the same, but not for stencil alone */ deep: u64, copies: HashMap<(u32, u32), (Image, u64)>, sels: HashMap<(u32, u32, u32), vk::ImageView> }
struct Tex { im: Image, hash: u64, seen: u64, views: HashMap<u32, vk::ImageView> }
/// What the GPU must finish before the game may hear of it: pictures to copy back to the game's memory, then the game's labels.
struct Back { from: usize, to: u64, row: usize, pitch: usize, rows: usize }
pub static SLOW: AtomicU32 = AtomicU32::new(0); pub static EAGER: AtomicU32 = AtomicU32::new(0); pub static EAGERLY: AtomicU32 = AtomicU32::new(0);
/// `early 1` on the live link, a test only: the game hears that a portion is done as soon as it is handed over. What the GPU still reads from the game's memory may change under it.
pub static EARLY: AtomicU32 = AtomicU32::new(0);
/// `early 2` on the live link: as 1, and tells which memory changed while the GPU may still have been reading it (sums when handed over and when done). `early 3`: only tells, labels as always.
/* passes and copies saved: see `mipped`, `copy`, `draw_`; `ahead`, `plain`, `plant` on the live link */ /* how many renderers there have been, and the last portion the chip has finished in this one: for pm4::over */ pub static LIFE: AtomicU32 = AtomicU32::new(0); pub static DONE: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0); pub static SOLO: AtomicU32 = AtomicU32::new(1); pub static HAND: AtomicU32 = AtomicU32::new(1); /* D1_PROF: pictures handed over, copied back */ pub static HANDED: [AtomicU32; 2] = [const { AtomicU32::new(0) }; 2]; /* `lend`, `under` on the live link; D1_PROF: copies saved, wrongly saved, depth read in place */ /* off since 26 Dec 2026: every wrong guess was a picture without its lighting, some 20 in eight minutes (the user saw them as flashes) */ pub static LEND: AtomicU32 = AtomicU32::new(0); pub static PEEK: AtomicU32 = AtomicU32::new(1); pub static LENT: [AtomicU32; 3] = [const { AtomicU32::new(0) }; 3]; pub static NARROW: AtomicU32 = AtomicU32::new(1); /* D1_PROF: how many */ pub static NARROWED: AtomicU32 = AtomicU32::new(0); pub static DIRECT: AtomicU32 = AtomicU32::new(1); /* D1_PROF: draws whose indices were not copied */ pub static STRAIGHT: AtomicU32 = AtomicU32::new(0); pub static SPARE: AtomicU32 = AtomicU32::new(1); pub static SPARED: AtomicU32 = AtomicU32::new(0); pub static AHEAD: AtomicU32 = AtomicU32::new(1); pub static PLAIN: AtomicU32 = AtomicU32::new(1); pub static PLANT: AtomicU32 = AtomicU32::new(1); pub static PLANTED: AtomicU32 = AtomicU32::new(0); pub static UPS: AtomicU32 = AtomicU32::new(0); pub static TRUST: AtomicU32 = AtomicU32::new(1); pub static SHELF: AtomicU32 = AtomicU32::new(1); pub static LAZY: AtomicU32 = AtomicU32::new(1); pub static OWED: AtomicU32 = AtomicU32::new(0); pub static PAID: AtomicU32 = AtomicU32::new(0); pub static MARK: AtomicU32 = AtomicU32::new(1); pub static MARKED: AtomicU32 = AtomicU32::new(0); pub static ALIKE: AtomicU32 = AtomicU32::new(1); pub static ALIKES: AtomicU32 = AtomicU32::new(0); pub static AGAIN: AtomicU32 = AtomicU32::new(0); static LOOKED: AtomicU32 = AtomicU32::new(0); static ODD: AtomicU32 = AtomicU32::new(0);
static TORN: std::sync::Mutex<std::collections::BTreeMap<(u64, u64), (u32, usize)>> = std::sync::Mutex::new(std::collections::BTreeMap::new());
struct Job { /* D1_PROF: the picture that is ready with this one */ picture: u64, draws: u32, sums: Vec<(u64, u64, u64)>, idle: bool, /* when the GPU got it */ at: std::sync::OnceLock<std::time::Instant>, seq: u64, fence: Option<vk::Fence>, back: Vec<Back>, asks: (vk::QueryPool, Vec<(u64, Vec<u32>)>), labels: Vec<(u64, Vec<u32>)> }
#[derive(Default)] struct Line { jobs: std::collections::VecDeque<std::sync::Arc<Job>>, done: u64, /* the last job the GPU was given */ sent: u64, lost: bool, quit: bool }
type Desk = std::sync::Arc<(std::sync::Mutex<Line>, std::sync::Condvar)>;
#[derive(Clone, Copy)] struct Slot { cb: vk::CommandBuffer, pre: vk::CommandBuffer, fence: vk::Fence, pool: vk::DescriptorPool, seq: u64 }
/// The helper thread: waits for the GPU, job after job, and hands out the results in order.
/// D1_PROF: the longest time from handing a portion to the GPU until it was done, microseconds.
/// D1_PROF: how long after their last portions the finished pictures were ready, sum in microseconds and number; from how many ms on a step is left out, and how often it was so.
/* the newest finished picture << 24 | that time, or the one before's if that was shorter */ static NEWEST: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0); pub static WAITS: (std::sync::atomic::AtomicU64, std::sync::atomic::AtomicU64) = (std::sync::atomic::AtomicU64::new(0), std::sync::atomic::AtomicU64::new(0)); pub static QUEUE: AtomicU32 = AtomicU32::new(42); pub static PILED: AtomicU32 = AtomicU32::new(0);
/// Is room made at once when graphics memory is short (`home`)? Bytes free in our own pieces, and bytes of kept textures, for the line EVEN.
pub static RELIEF: AtomicU32 = AtomicU32::new(1); pub static IDLE: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0); pub static STORED: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
/// A test (`lose`, `lose hang` on the live link, D1_LOSE=STATE/FRAMES with D1_LOSE_HOW=hang): the card is lost with the next picture. 1: only pretended, 2: really.
pub static LOSE: AtomicU32 = AtomicU32::new(0); static FAMILY: AtomicU32 = AtomicU32::new(0); pub static GONE: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);
pub static LAG: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
static BUSY: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0); /* [shown, skipped] steps apart */ pub static BUSY2: [std::sync::atomic::AtomicU64; 2] = [const { std::sync::atomic::AtomicU64::new(0) }; 2];
/// How much of something can be seen: the game has the pixels counted that a draw got past the depth of the scene (events 0x115 at an address and at the address + 8, eight pairs of 64 bits, the top bit: written) and shows
/// lights with a flare by it. Without an answer none of them was ever seen (26 Dec 2026). A step that is not drawn repeats the last answer.
unsafe fn answer(dev: &ash::Device, j: &Job, told: &mut HashMap<u64, u64>) {
    for (a, parts) in &j.asks.1 {
        let mut n = 0u64; if j.idle { n = told.get(a).copied().unwrap_or(0) } else { for q in parts { let mut x = [0u64; 1]; if dev.get_query_pool_results(j.asks.0, *q, &mut x, vk::QueryResultFlags::TYPE_64).is_ok() { n += x[0]; } } told.insert(*a, n); ASKED.0.fetch_add(1, Relaxed); if n > 0 { ASKED.1.fetch_add(1, Relaxed); } }
        ASKED.2.store(n, Relaxed); { let mut c = COUNTS.lock().unwrap(); c.push_back((*a, n)); if c.len() > 12 { c.pop_front(); } } let mode = ASKS.load(Relaxed); if mode == 2 { continue } if mode >= 3 { n = mode as u64 - 3; }
        if let Some(p) = cpu(*a, 0x80) { static PAGE: std::sync::Once = std::sync::Once::new(); PAGE.call_once(|| { let mut m = [0usize; 6]; VirtualQuery(p as P, m.as_mut_ptr() as P, 48); l!("ASK answers at {p:x}, memory {m:x?}"); }); let mut old = 0; if VirtualProtect(p as P, 0x80, 4, &mut old) != 0 { for i in 0..16 { std::sync::atomic::AtomicU64::from_ptr((p + i * 8) as *mut u64).store(1 << 63 | if i == 1 { n } else { 0 }, std::sync::atomic::Ordering::Release); } VirtualProtect(p as P, 0x80, old, &mut old); } }
    }
}
/// Questions answered on drawn steps, those with something to see, the last count. `asks 0/1` on the live link.
pub static ASKED: (std::sync::atomic::AtomicU64, std::sync::atomic::AtomicU64, std::sync::atomic::AtomicU64) = (std::sync::atomic::AtomicU64::new(0), std::sync::atomic::AtomicU64::new(0), std::sync::atomic::AtomicU64::new(0)); pub static ASKS: AtomicU32 = AtomicU32::new(0); /* gamelog.rs flares() turns it on (D1_ASKS=0: never) */ /// The last answers, for the live link. 0: none, 1: as it is, 2: count only, 3 and more: always this number less 3.
pub static COUNTS: std::sync::Mutex<std::collections::VecDeque<(u64, u64)>> = std::sync::Mutex::new(std::collections::VecDeque::new());
const ASK_MAX: u32 = 4096;
#[derive(Default)] struct Asks { pool: vk::QueryPool, n: u32, live: Option<u32>, open: Vec<(u64, Vec<u32>)>, done: Vec<(u64, Vec<u32>)> }
unsafe fn clerk(dev: ash::Device, desk: Desk) {
    let mut told: HashMap<u64, u64> = Default::default(); let mut told_lost = false;
    let mut last = std::time::Instant::now(); let mut before = 0u64; /* the picture before this one: one slow picture alone is no pile, a chip with time to spare works it off by itself */ loop {
        let (j, lost) = { let mut l = desk.0.lock().unwrap(); loop { if let Some(j) = l.jobs.front() { if j.fence.is_none() || l.sent >= j.seq { break (j.clone(), l.lost) } } if l.quit { return } l = desk.1.wait(l).unwrap(); } };
        let at = j.at.get().copied().unwrap_or(last); let bad = j.fence.and_then(|f| if lost { Some(vk::Result::ERROR_DEVICE_LOST) } else { dev.wait_for_fences(&[f], true, 3_000_000_000).err() }); if let Some(e) = bad { let ms = |t: std::time::Instant| t.elapsed().as_millis(); l!("RENDERER stopped at job {}: {e:?}; handed over {} ms ago, {} ms of it alone at the chip, {} draws, {}", j.seq, ms(at), ms(last.max(at)), j.draws, if j.idle { "a step that is not shown".into() } else if j.picture != 0 { format!("the end of picture {}", j.picture) } else { "the middle of a picture".to_string() });
            if !told_lost { told_lost = true; let n = desk.0.lock().unwrap().jobs.len(); l!("RENDERER LOST the graphics card: {} portions were open; {}; images {} MB; {}", n, even::full(), pool::USED.load(Relaxed) >> 20, gamelog::latest()); } }
        // `slow N` on the live link, a test: as if the GPU needed N tenths of a microsecond for every draw of a shown frame.
        let s = SLOW.load(Relaxed); if s > 0 && j.fence.is_some() && !j.idle { let end = last.max(at) + std::time::Duration::from_nanos(s as u64 * 100 * j.draws as u64); while std::time::Instant::now() < end { std::thread::yield_now(); } }
        if j.picture != 0 { mouse::finished(j.picture); if j.at.get().is_some() { let t = at.elapsed().as_micros() as u64; NEWEST.store(j.picture << 24 | t.min(before).min(0xff_ffff), Relaxed); before = t; WAITS.0.fetch_add(t, Relaxed); WAITS.1.fetch_add(1, Relaxed); } }
        if j.fence.is_some() { let now = std::time::Instant::now(); let took = now.duration_since(last.max(at)).as_micros() as u64; BUSY.fetch_add(took, Relaxed); BUSY2[j.idle as usize].fetch_add(took, Relaxed); even::SPENT[2].fetch_add(took, Relaxed); even::LONGEST.fetch_max(took, Relaxed); last = now; LAG.fetch_max(now.duration_since(at).as_micros() as u64, Relaxed); }
        for &(a, n, h) in &j.sums { if let Some(p) = cpu(a, n as usize) { let b = std::slice::from_raw_parts(p as *const u8, n as usize); if hash(b) != h { let mut t = TORN.lock().unwrap(); let e = t.entry((a, n)).or_insert((0, 0)); e.0 += 1; } } }
        if bad.is_none() { for b in &j.back { for y in 0..b.rows { if let Some(p) = cpu(b.to + (y * b.pitch) as u64, b.row) { let mut old = 0; if VirtualProtect(p as P, b.row, 4, &mut old) != 0 { std::ptr::copy_nonoverlapping((b.from + y * b.row) as *const u8, p as *mut u8, b.row); VirtualProtect(p as P, b.row, old, &mut old); } } } } } // mapped for the GPU to write only
        if bad.is_none() && !j.asks.1.is_empty() { answer(&dev, &j, &mut told); let l: Vec<_> = j.labels.iter().filter(|(a, v)| !j.asks.1.iter().any(|q| *a < q.0 + 0x80 && q.0 < *a + 4 * v.len() as u64)).cloned().collect(); pm4::release_labels(&l); } // the game empties the place before it asks: that must not come after the answer
        else { pm4::release_labels(&j.labels); }
        let mut l = desk.0.lock().unwrap(); l.jobs.pop_front(); l.done = j.seq; if bad.is_none() { DONE.store(j.seq, std::sync::atomic::Ordering::Release); } l.lost |= bad.is_some(); desk.1.notify_all();
    }
}
/// D1_PROF: how long the GPU spends on each kind of render pass.
struct Times { /* D1_COUNT=1: what each pass works on */ stat: vk::QueryPool, work: HashMap<String, [u64; 7]>, pool: vk::QueryPool, tick: f64, names: [Vec<String>; SLOTS], n: [u32; SLOTS], open: bool, sums: HashMap<String, (f64, u64)> }
/// A program asked for: where it lies, the registers its translation depends on, the kinds of its pictures; what was found. `same`: both name their pictures alike.
struct Asked { addr: u64, fetch: u64, frame: u64, regs: [u32; 47], sig: u64, first: std::rc::Rc<Shader>, last: std::rc::Rc<Shader>, same: bool }
/// The kinds of the pictures a program is given.
fn kinds(d: &[Option<[u32; 8]>]) -> u64 { d.iter().take(16).enumerate().fold(0u64, |s, (i, d)| { let (mut ty, mut int) = (9, 0); if let Some(d) = d { ty = (d[3] >> 28).max(8); int = matches!(d[1] >> 26 & 15, 4 | 5) as u32; } s | ((ty as u64 - 8) & 7 | (int as u64) << 3) << (4 * i) }) }
/// Two ways to the very same commands with less work for the drawing thread, `memo` and `gather` on the live link, D1_MEMO, D1_GATHER (that one has to be 1 or 2 at the start). 0: as before; 1: on; 2: on, and compared with the old way (slow, a test; CHECKED).
/// memo: the programs of the draw before, and each picture's description read once a draw instead of three times (the first half: notes/agents/draw-wins number 5). gather: see press.rs.
fn way(name: &str) -> u32 { env(name).and_then(|x| x.parse().ok()).unwrap_or(1) }
pub static MEMO: std::sync::LazyLock<AtomicU32> = std::sync::LazyLock::new(|| AtomicU32::new(way("D1_MEMO"))); pub static PRESS: std::sync::LazyLock<AtomicU32> = std::sync::LazyLock::new(|| AtomicU32::new(way("D1_GATHER")));
/// Compared with the old way and found different: memo, then gather. And D1_PROF: how often the short way was taken.
pub static CHECKED: [AtomicU32; 4] = [const { AtomicU32::new(0) }; 4]; pub static SHORT: AtomicU32 = AtomicU32::new(0);
/// See `Vk::fast_start`.
pub static TWIN: AtomicU32 = AtomicU32::new(1);
#[derive(Clone, Copy)] struct Twin { buf: vk::Buffer, dev: u64, host: u64, on: bool }
/// `twin` on the live link: megabytes copied since last asked, and pictures shown in that time.
pub fn twins() -> String { static WAS: AtomicU32 = AtomicU32::new(0); let s = SHOWN.load(Relaxed) as u32; format!("wanted {}, {:.1} MB to the card in {} pictures", TWIN.load(Relaxed), scribe::BYTES.swap(0, Relaxed) as f64 / 1048576.0, s.wrapping_sub(WAS.swap(s, Relaxed))) }
pub static FRESH: std::sync::LazyLock<AtomicU32> = std::sync::LazyLock::new(|| AtomicU32::new(way("D1_FRESH"))); /* how often a table was forgotten */ pub static FORGOT: AtomicU32 = AtomicU32::new(0);
/// Two shortcuts for a draw's pictures (30 Dec 2026; 2.5 ms of the drawing thread at 5,000 draws on the first PC). Off until measured and compared: D1_KEPT=1, D1_SETS=1, `kept 0/1/2`, `sets 0/1/2` on the live link. 2: looked up all the same and compared (`ANSWERS`).
/// kept: a new surface to draw into takes away only the answers of its own memory, not those of all pictures of this frame. sets: a draw takes the set of ANY draw of the open pass with the same programs and descriptors, not only that of the draw before.
pub static KEPT: std::sync::LazyLock<AtomicU32> = std::sync::LazyLock::new(|| AtomicU32::new(number("D1_KEPT"))); pub static SETS: std::sync::LazyLock<AtomicU32> = std::sync::LazyLock::new(|| AtomicU32::new(number("D1_SETS")));
fn number(n: &str) -> u32 { env(n).and_then(|x| x.parse().ok()).unwrap_or(0) }
/// Pictures asked for, looked up, times that all (or with `kept` some) answers were taken away in the middle of a frame, sets taken from an earlier draw; then compared and different: pictures, sets.
pub static ANSWERS: [AtomicU32; 8] = [const { AtomicU32::new(0) }; 8]; fn answer_(i: usize) { ANSWERS[i].fetch_add(1, Relaxed); }
/// Which answers stay when the surfaces drawn into are others now: those whose memory nobody draws into.
fn stay<V, N>(seen: &mut HashMap<[u32; 8], V>, near: &HashMap<u64, N>) { seen.retain(|t, _| !near.contains_key(&((t[0] as u64 | (t[1] as u64 & 0xff) << 32) << 8))); }
#[test] fn a_new_surface_takes_only_its_own_answers() { let mut s: HashMap<[u32; 8], u8> = HashMap::default(); s.insert([0x10, 0x5500_0011, 0, 0, 0, 0, 0, 0], 1); s.insert([0x20, 0x5500_0011, 0, 0, 0, 0, 0, 0], 2); let mut n: HashMap<u64, ()> = HashMap::default(); n.insert(0x11_0000_0010 << 8, ()); stay(&mut s, &n); assert_eq!(s.into_values().collect::<Vec<_>>(), vec![2]); }
/// How many pictures make a thirtieth of a second. Textures that stay as they are are looked at every fourth or eighth picture: at 30 a second that was a quarter of a second, at 120 it was fifteen times a second, for nothing.
/// `paced 0/1` on the live link, off unless D1_PACED=1 (a changed texture could show its old contents for up to 2 s at 120).
pub static PACED: std::sync::LazyLock<AtomicU32> = std::sync::LazyLock::new(|| AtomicU32::new((std::env::var("D1_PACED").as_deref() == Ok("1")) as u32)); fn beats() -> u64 { if PACED.load(Relaxed) == 0 { 1 } else { (pace::rate() as u64 / 30).max(1) } }
fn checked(k: usize, good: bool, what: impl FnOnce() -> String) { CHECKED[k * 2].fetch_add(1, Relaxed); if !good && CHECKED[k * 2 + 1].fetch_add(1, Relaxed) < 20 { l!("CHECK {} DIFFERENT: {}", ["memo", "gather"][k], what()); } }
pub fn checks() -> String { let c = |i: usize| CHECKED[i].load(Relaxed); let a = |i: usize| ANSWERS[i].load(Relaxed); format!("pictures kept {} compared, {} different; sets {} compared, {} different; memo {} compared, {} different; gather {} compared, {} different (by an old copy {}, because the memory changed {}, by {}); tables forgotten {}", a(4), a(5), a(6), a(7), c(0), c(1), c(2), c(3), press::ODD[0].load(Relaxed), press::ODD[1].load(Relaxed), press::whose(), FORGOT.load(Relaxed)) }
struct Shader { fmts: u64, deep: Vec<gcn::Deep>, vsharps: Vec<u16>, module: vk::ShaderModule, images: Vec<gcn::Res>, samplers: Vec<gcn::Res>, flat: Vec<gcn::Flat>, flat_dwords: u32, outputs: u32, bad: bool, code: Vec<u32> }
#[derive(PartialEq, Eq, Hash, Clone)] pub struct PipeKey { pub vs: u64, pub ps: u64, pub rect: u32, pub fmt: [i32; 8], pub depth: i32, pub blend: [u32; 8], pub mask: u32, pub topo: i32, pub cull: u32 }
#[derive(PartialEq, Eq, Hash, Clone, Copy)] struct ShKey { addr: u64, fetch: u64, ps: bool, link: u64, sig: u64 }
pub struct Vk { asks: Asks, /* big buffers the second thread met, and the bytes of constants ordered from it for this portion (press.rs) */ told: press::Told, ordered: usize,
    /// The last draw's registers for its targets, and what came of them.
    /// Draws recorded since the last portion was handed over.
    /// What the last set was made from, and a spare.
    words: (Vec<u32>, Vec<u32>), /* the picture this portion ends with; the last step left out */ ready: u64, left: u64, since: u32, /* each shader's last block of constants: when, the values, where */ blocks: HashMap<usize, ((usize, u64), Vec<u32>, u64)>, block: Vec<u32>, /* the last program of each kind, and the pictures of the present draw as read for it (or not) */ asked: [Option<Asked>; 2], got: [(Vec<Option<[u32; 8]>>, bool); 2], big: Vec<(u64, u64, u64)>, used: std::collections::HashSet<(u64, u64)>, odd: u32, pours: std::collections::HashSet<(u64, i32)>, pour_all: bool, fits: HashMap<(u64, i32), Vec<(u32, u32)>>, refits: HashMap<(u64, i32), u32>, fitting: bool, shelf: HashMap<((u64, i32), (u32, u32)), Target>, fresh: std::cell::Cell<bool>, loose: std::cell::Cell<bool>, /* the piece of game memory the last indices lay in: from, to, buffer */ lies: (usize, usize, vk::Buffer), /* see `hand_over`: whose picture lies with whom; how often one had to come back in a row, and until when it is copied */ lending: Vec<((u64, i32), (u64, i32), u64)>, backs: HashMap<((u64, i32), (u64, i32)), (u32, u64)>, /* window pictures whose black bars are drawn: which, where, when */ bars: Vec<(vk::Image, [u32; 4], u64)>, /* textures to be filled before this portion begins */ ahead: Vec<scribe::Up>, /* programs compared with memory in this frame */ sound: (u64, HashMap<(u64, usize), ()>),
    went: Option<Box<([u32; 128], ([Option<(u64, i32)>; 8], Option<(u64, i32)>, (u32, u32)))>>, fetches: HashMap<u64, bool>,
    last_set: ((usize, u64), Vec<(u32, i32, u64, u64)>, vk::DescriptorSet),
    /* passes opened so far; the sets made in the open one, by programs and descriptors (see SETS), and when that was: pass, slot, portion, frame, number of surfaces */ passes: u64, made: ((u64, usize, u64, u64, usize), HashMap<Vec<u32>, (vk::DescriptorSet, Vec<(u32, i32, u64, u64)>)>),
    /// Indices already copied into this portion: where they came from and how many bytes, where they lie. See `twice`.
    copied: HashMap<(usize, usize), usize>,
    /// The second drawing thread: all commands go through it.
    rec: scribe::Scribe,
    dev: ash::Device, q: vk::Queue, cb: vk::CommandBuffer, open: bool, sync: vk::Fence, slots: Vec<Slot>, cur: usize, seq: u64, desk: Desk, clerk: Option<std::thread::JoinHandle<()>>, back: Vec<Back>, sems: Vec<vk::Semaphore>, signal: Option<vk::Semaphore>, grave: Vec<(u64, Option<Image>, vk::ImageView)>, idle: bool, idles: u32, cmasks: HashMap<u64, ()>, testing: bool,
    host: ash::ext::external_memory_host::Device, sc_fn: ash::khr::swapchain::Device, surf_fn: ash::khr::surface::Instance, surf: vk::SurfaceKHR, pd: vk::PhysicalDevice,
    sc: vk::SwapchainKHR, sc_images: Vec<vk::Image>, sc_ext: vk::Extent2D, acq: vk::Semaphore, mem: vk::PhysicalDeviceMemoryProperties,
    /// The picture handed over for showing: not shown yet, and did it fail? See `aside`.
    showing: std::sync::Arc<(std::sync::Mutex<(bool, bool)>, std::sync::Condvar)>,
    last_col: Option<(u64, i32)>, staged: (u64, bool), tap: Option<(usize, u32)>, taps: u32, late: (u64, u32), lastonly: u32, counters: Option<(vk::QueryPool, vk::QueryPool)>, stats: bool, meshes: bool, table: *mut u64, table_dev: u64, imports: BTreeMap<usize, (usize, vk::Buffer, vk::DeviceMemory, u64)>, epoch: usize, zero_dev: u64,
    up: *mut u8, up_off: usize, up_buf: vk::Buffer, fa: *mut u8, fa_off: usize, fa_buf: vk::Buffer, /* see `fast_start`: the copy on the card, where the chip finds it and the one in the PC's memory, and whether it is used */ twin: Option<Twin>, consts: HashMap<(u64, u32), u64>, ts: Option<std::cell::RefCell<Times>>, targets: HashMap<(u64, i32), Target>, texs: HashMap<[u32; 7], Tex>, samplers: HashMap<[u32; 4], vk::Sampler>,
    shaders: HashMap<ShKey, std::rc::Rc<Shader>>, by_code: HashMap<ShKey, Vec<std::rc::Rc<Shader>>>, pipes: HashMap<PipeKey, Option<R<vk::Pipeline>>>, near: HashMap<u64, ()>, loans: Vec<Loan>, trust: HashMap<((u64, i32), (u64, i32)), (u32, u32)>, whole: bool, zw: bool, peek: bool, peeked: std::cell::Cell<bool>, synced: std::cell::Cell<u64>, fa_dev: u64, pub shared: bool, keep: keep::Keep, into: ([Option<(u64, i32)>; 8], Option<(u64, i32)>), inplace: bool, pool_: pool::Pool, forge: forge::Forge, waited: (u64, f64), rects: HashMap<u32, vk::ShaderModule>, dsl: vk::DescriptorSetLayout, layout: vk::PipelineLayout, pool: vk::DescriptorPool,
    /// Images to use again: (width, height, format, levels) -> the textures that have them, the longest unseen last. And how many were used again, how many made.
    stale: HashMap<(u32, u32, i32, u32), Vec<[u32; 7]>>, again: (u32, u32, u64),
    blank: HashMap<u32, vk::ImageView>, small: Option<Image>, sheet: Option<(Image, vk::DescriptorSet)>, piece: Option<([f32; 4], [f32; 2])>, scene: Option<[f32; 4]>, slip: Option<(Image, vk::DescriptorSet)>, layer: Option<layer::Layer>, pass: std::cell::Cell<Option<([Option<(u64, i32)>; 8], Option<(u64, i32)>, (u32, u32))>>, quick: HashMap<[u32; 7], (u64, u64)>, seen: (u64, usize, HashMap<[u32; 8], vk::ImageView>), spans: HashMap<[u32; 7], (usize, usize)>, skips: BTreeMap<String, u64>, gen: u64, pub draws: u64, frame: u64, selftests: u32, pub lost: bool, room: u64, short: bool, /* until this picture surfaces look into our own pieces first; from this moment on (ms) refused imports are tried again (0: none) */ tight: u64, redo: u64, old: Vec<[u32; 7]>, pub notes: std::collections::HashSet<u64, std::hash::BuildHasherDefault<Mix>>, reads: [HashMap<(u64, u64), ()>; SLOTS], early: std::collections::BTreeSet<u64>,
}
unsafe impl Send for Vk {}
/// The live link asks for photographs of every step of the next frame.
/// `live flow`: every copy, clear and pass of the next whole frame goes into the log (tools/flow.py reads it).
pub static FLOW: AtomicU32 = AtomicU32::new(0); fn flow() -> bool { FLOW.load(Relaxed) == 2 }
pub static STAGES: AtomicU32 = AtomicU32::new(0); pub static STAGE_FROM: AtomicU32 = AtomicU32::new(0); /** Widest photograph. Above 800 only the screen's own large steps are kept, unscaled if they fit, with their real fourth channel (the smoothing reads brightness there). */ pub static STAGE_WIDE: AtomicU32 = AtomicU32::new(800); static STAGE_N: AtomicU32 = AtomicU32::new(0);
static HWND: AtomicUsize = AtomicUsize::new(0);
/// Frames that reached the screen. The game counts its steps, and a step that came too late is not drawn.
pub static SHOWN: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
pub fn hwnd() -> usize { HWND.load(Relaxed) }

#[link(name = "user32")] extern "system" {
    fn RegisterClassW(c: *const WndClass) -> u16; fn CreateWindowExW(ex: u32, c: *const u16, n: *const u16, st: u32, x: i32, y: i32, w: i32, h: i32, p: P, m: P, i: P, l: P) -> P;
    fn GetMessageW(m: *mut [u64; 6], h: P, a: u32, b: u32) -> i32; pub fn TranslateMessage(m: *const [u64; 6]) -> i32; fn DispatchMessageW(m: *const [u64; 6]) -> isize; fn DefWindowProcW(h: P, m: u32, w: usize, l: isize) -> isize; fn LoadCursorW(i: P, n: usize) -> P;
}
#[repr(C)] struct WndClass { style: u32, proc: unsafe extern "system" fn(P, u32, usize, isize) -> isize, a: i32, b: i32, inst: P, icon: P, cursor: P, bg: P, menu: P, name: *const u16 }
unsafe extern "system" fn wndproc(h: P, m: u32, wp: usize, lp: isize) -> isize { if m == 0x8001 { if let Some(r) = window::message(h, m, wp, lp) { return r } } if env("D1_QUIET").is_none() { mouse::message(h, m, lp); if let Some(r) = window::message(h, m, wp, lp) { return r } }

    if m == 0x10 { l!("window closed by the user: ending the game"); live::end() } DefWindowProcW(h, m, wp, lp)
}
/// The name of the player's window, with the version that is installed (app/version.txt, beside the user folder). The project itself has no such file: then without a number.
fn title(version: Option<String>) -> String {
    let v = version.unwrap_or_default(); let v = v.trim_start_matches('\u{feff}').trim(); if v.is_empty() || v.len() > 16 || !v.bytes().all(|c| c.is_ascii_digit() || c == b'.') { "YOUR GAME - Destiny".into() } else { format!("YOUR GAME - Destiny - damascus_inf {v}") }
}
#[test] fn the_title_has_the_version() { assert_eq!(title(Some("0.1.11\r\n".into())), "YOUR GAME - Destiny - damascus_inf 0.1.11"); for x in [None, Some("".into()), Some("<html>".into())] { assert_eq!(title(x), "YOUR GAME - Destiny"); } }
fn window() -> P {
    let h = HWND.load(Relaxed); if h != 0 { return h as P } // starting again after a lost device: same window
    std::thread::spawn(|| unsafe {
        window::real_pixels(); let (inst, name) = (GetModuleHandleW(std::ptr::null()), w("D1Window"));
        let c = WndClass { style: 3, proc: wndproc, a: 0, b: 0, inst, icon: std::ptr::null_mut(), cursor: LoadCursorW(std::ptr::null_mut(), 32512), bg: std::ptr::null_mut(), menu: std::ptr::null_mut(), name: name.as_ptr() }; RegisterClassW(&c);
        let h = CreateWindowExW(if env("D1_QUIET").is_some_and(|x| x != "keys") { 0x0800_0000 } else { 0 } /* a test: do not take the focus */, name.as_ptr(), w(&if env("D1_QUIET").is_some() { "CLAUDE TEST - don't touch".to_string() } else { title(std::fs::read_to_string(std::path::Path::new(&env("D1_USER").unwrap_or_default()).with_file_name("version.txt")).ok()) }).as_ptr(), if env("D1_QUIET").is_some() { 0x00CF_0000 } else { 0x10CF_0000 } /* a test: hidden until it has its place */, 80, 60, 1296, 759, std::ptr::null_mut(), std::ptr::null_mut(), inst, std::ptr::null_mut());
        if env("D1_QUIET").is_none() && env("D1_WINDOWED").is_none() { window::start(h); } else { window::watched(h); } HWND.store(h as usize, Relaxed); if env("D1_QUIET").is_none() { mouse::listen(h); } let mut m = [0u64; 6]; while GetMessageW(&mut m, std::ptr::null_mut(), 0, 0) > 0 { if controls::taken(&m) { continue } TranslateMessage(&m); DispatchMessageW(&m); }
    });
    for _ in 0..500 { let h = HWND.load(Relaxed); if h != 0 { return h as P } std::thread::sleep(std::time::Duration::from_millis(10)); } std::ptr::null_mut()
}
pub(crate) type R<T> = Result<T, vk::Result>;

/// How much the kept textures may take. `room` is a part of the card's size; Windows may allow this program less than that leaves: with 6 GB, 55 % for textures and everything beside them came to 5.5 GB of the 5.3 allowed with one copy alone (30 Dec 2026).
/// So no more than what is kept now and what is still free up to 92 % of the allowed; what lies empty in our own pieces counts as free. Never under 512 MB. Off unless D1_BUDGET=1 (30 Dec 2026: on a card counted as 4 GB nothing measurably better, nothing worse); otherwise `room` only.
/// A still texture is looked at in its turn only, every fourth or eighth picture; in between it is shown as it is. But not when nobody has drawn with it for a while: by then the game may have loaded another one of the same size to the same place, and a wall wore the old
/// one until its turn came (one picture, the second PC, 30 Dec 2026). Then it is looked at at once. D1_BACK=0, `back 0` on the live link: as before. BACK[1]: how often that found another texture there, each of them a wrong picture before.
pub static BACK: [AtomicU32; 2] = [AtomicU32::new(1), AtomicU32::new(0)];
/// (it is not its turn, and it was drawn with just now)
fn unlooked(frame: u64, seen: u64, still: u64, turn: u64, b: u64) -> (bool, bool) { (frame > still + 30 * b && (frame + turn) % if frame > still + 90 * b { 8 * b } else { 4 * b } != 0, frame <= seen.saturating_add(4 * b)) }
#[cfg(test)] #[test] fn a_texture_that_comes_back_is_looked_at_at_once() {
    for f in 1000..1008 { assert_eq!(unlooked(f, f - 1, 100, 0, 1), (f % 8 != 0, true)); assert!(!unlooked(f, 500, 100, 0, 1).1, "away for long: never as it is"); }      // drawn all the time: in its turn
    assert!(!unlooked(120, 119, 100, 0, 1).0, "changed a moment ago"); assert!(unlooked(1001, 997, 100, 0, 1).1 && !unlooked(1001, 996, 100, 0, 1).1); assert!(unlooked(4001, 3985, 100, 0, 4).1);
}
/// Reflections (cubes) come to a new address nearly every time, two or three a second, and each got an image of its own that stayed until the whole store was full: 3,000 of them in 25 minutes of patrol, 3 GB on the second PC (31 Dec 2026), 10 GB in an evening of matches.
/// Now a new one takes the image of an old one of its kind, as all other textures do, and what nobody has drawn with for two minutes goes, one every fourth picture. Off unless D1_HEIRS=1 (or `heirs 1` on the live link): on a GTX 1060 a hard upright edge was seen on the Tower floor with it, cause unknown (31 Dec 2026). HEIRS[1]: taken over, [2]: let go.
pub static HEIRS: [AtomicU32; 3] = [AtomicU32::new(0), AtomicU32::new(0), AtomicU32::new(0)];
/// All that has to be the same: size, format, levels, tiling, type and layers. Everything but the address and the way channels are chosen (views know that themselves).
fn cube_kind(k: &[u32; 7]) -> Option<[u32; 4]> { (k[5] == 1 && k[6] == 0 && k[3] >> 28 == 11).then_some([k[1] & 0x3ff0_0000, k[2], k[3], k[4]]) }
/// The one that has not been drawn with for longest, if that is at least `long` pictures of the game.
fn heir<'a>(all: impl Iterator<Item = (&'a [u32; 7], u64)>, kind: Option<[u32; 4]>, frame: u64, long: u64) -> Option<[u32; 7]> {
    all.filter(|(k, seen)| *seen != u64::MAX && seen + long <= frame && cube_kind(k).is_some_and(|c| kind.is_none_or(|w| w == c))).min_by_key(|x| x.1).map(|x| *x.0)
}
#[cfg(test)] #[test] fn an_old_reflection_gives_its_image_to_a_new_one_of_its_kind() {
    let cube = |a: u32, fmt: u32, size: u32, w3: u32| [a, fmt << 20 | a >> 28, size, 11 << 28 | w3, 6, 1, 0]; let l = [(cube(1, 35, 100, 0x7_0000), 50u64), (cube(2, 35, 100, 0x7_0000), 20), (cube(3, 10, 100, 0x7_0000), 1), (cube(4, 35, 200, 0x7_0000), 1), (cube(5, 35, 100, 0x6_0000), 1), (cube(6, 35, 100, 0x7_0000), u64::MAX),
        ([7, 35 << 20, 100, 10 << 28 | 0x7_0000, 6, 1, 0], 1), ([8, 35 << 20, 100, 11 << 28 | 0x7_0000, 6, 0, 3], 1)];      // a table of colours; one with levels
    let want = cube_kind(&cube(0xf000_0009, 35, 100, 0x7_0000)); let find = |kind, frame, long| heir(l.iter().map(|x| (&x.0, x.1)), kind, frame, long).map(|k| k[0]);
    assert_eq!(find(want, 1000, 900), Some(2), "the oldest of the same kind, whatever its address"); assert_eq!(find(want, 1000, 960), Some(2)); assert_eq!(find(want, 1000, 981), None, "drawn with too lately"); assert_eq!(find(None, 1000, 981), Some(3), "any cube"); assert_eq!(cube_kind(&l[6].0), None); assert_eq!(cube_kind(&l[7].0), None);
}
fn allowed(room: u64, kept: u64, idle: u64, used: u64, share: u64) -> u64 { if share == 0 { return room } (kept + idle + share / 100 * 92).saturating_sub(used).max(512 << 20).min(room) }
#[cfg(test)] mod allow { use super::allowed;
    #[test] fn the_store_follows_what_windows_allows() { const M: u64 = 1 << 20;
        assert_eq!(allowed(3000 * M, 2500 * M, 0, 5000 * M, 0), 3000 * M);      // not known
        assert_eq!(allowed(3000 * M, 1000 * M, 0, 3000 * M, 10000 * M), 3000 * M);      // plenty
        assert_eq!(allowed(3000 * M, 2500 * M, 0, 5600 * M, 5000 * M), 1500 * M);      // over: a thousand must go
        assert_eq!(allowed(3000 * M, 1500 * M, 1000 * M, 5600 * M, 5000 * M), 1500 * M);      // gone, though the driver has it not back yet: no further
        assert_eq!(allowed(3000 * M, 600 * M, 0, 9000 * M, 5000 * M), 512 * M);
    } }
impl Vk {
    pub unsafe fn new() -> Option<Vk> { static L: std::sync::Once = std::sync::Once::new(); L.call_once(live::start); match Self::init() { Ok(v) => Some(v), Err(e) => { l!("RENDERER could not start: {e:?}"); crate::ledger::close(); pool::forget(); None } } }      // what was made until then must not stay: the next attempt would find it in its way
    unsafe fn init() -> R<Vk> {
        let dll = LoadLibraryExW(w("vulkan-1.dll").as_ptr(), std::ptr::null_mut(), 0x800); let f = GetProcAddress(dll, c"vkGetInstanceProcAddr".as_ptr()); if f.is_null() { return Err(vk::Result::ERROR_INITIALIZATION_FAILED) }
        let entry = crate::ledger::entry(dll as usize, f as usize);
        let app = vk::ApplicationInfo::default().api_version(vk::API_VERSION_1_3);
        let ie = [ash::khr::surface::NAME.as_ptr(), ash::khr::win32_surface::NAME.as_ptr()];
        let inst = entry.create_instance(&vk::InstanceCreateInfo::default().application_info(&app).enabled_extension_names(&ie), None)?; crate::ledger::instance(&inst);
        let pd = *inst.enumerate_physical_devices()?.iter().max_by_key(|&&p| { let q = inst.get_physical_device_properties(p); let n = q.device_name_as_c_str().map(|c| c.to_string_lossy().to_lowercase()).unwrap_or_default(); l!("RENDERER could use {n}, {:?}", q.device_type); (env("D1_GPU").is_some_and(|x| !x.is_empty() && n.contains(&x.to_lowercase())) as u32) << 1 | (q.device_type == vk::PhysicalDeviceType::DISCRETE_GPU) as u32 })      /* D1_GPU=part of a name: that one */.ok_or(vk::Result::ERROR_INITIALIZATION_FAILED)?;
        let name = inst.get_physical_device_properties(pd); l!("RENDERER on {}", name.device_name_as_c_str().map(|c| c.to_string_lossy().into_owned()).unwrap_or_default());
        LARGE.store(match env("D1_SIZE").as_deref() { Some("1080") => true, Some("900") => false, _ => inst.get_physical_device_properties(pd).device_type == vk::PhysicalDeviceType::DISCRETE_GPU }, Relaxed);
        let qf = inst.get_physical_device_queue_family_properties(pd).iter().position(|q| q.queue_flags.contains(vk::QueueFlags::GRAPHICS)).unwrap_or(0) as u32;
        let mut de = vec![ash::khr::swapchain::NAME.as_ptr(), ash::ext::external_memory_host::NAME.as_ptr()]; let isa = env("D1_ISA").is_some() && inst.enumerate_device_extension_properties(pd)?.iter().any(|e| e.extension_name_as_c_str() == Ok(ash::amd::shader_info::NAME)); if isa { de.push(ash::amd::shader_info::NAME.as_ptr()); }
        let exec = env("D1_EXEC").is_some() && inst.enumerate_device_extension_properties(pd)?.iter().any(|e| e.extension_name_as_c_str() == Ok(ash::khr::pipeline_executable_properties::NAME)); if exec { de.push(ash::khr::pipeline_executable_properties::NAME.as_ptr()); } let mut fex = vk::PhysicalDevicePipelineExecutablePropertiesFeaturesKHR::default().pipeline_executable_info(true);
        let mut f12 = vk::PhysicalDeviceVulkan12Features::default().buffer_device_address(true);      // not shader_float16: none of our shaders uses it, and asking for it would shut out every card that lacks it
        let mut f13 = vk::PhysicalDeviceVulkan13Features::default().dynamic_rendering(true);
        let feat = vk::PhysicalDeviceFeatures::default().shader_int64(true).geometry_shader(true).image_cube_array(true).independent_blend(true).depth_bias_clamp(true).texture_compression_bc(true).depth_clamp(true).depth_bounds(true).shader_clip_distance(true).pipeline_statistics_query(true).occlusion_query_precise(true);
        let qi = [vk::DeviceQueueCreateInfo::default().queue_family_index(qf).queue_priorities(&[1.0])];
        let mut di = vk::DeviceCreateInfo::default().queue_create_infos(&qi).enabled_extension_names(&de).enabled_features(&feat).push_next(&mut f12).push_next(&mut f13); if exec { di = di.push_next(&mut fex); } let dev = inst.create_device(pd, &di, None).inspect_err(|e| l!("RENDERER the card gives no device: {e:?}"))?; crate::ledger::device(&dev); FAMILY.store(qf, Relaxed); if exec { let _ = crate::forge::EXEC.set(ash::khr::pipeline_executable_properties::Device::new(&inst, &dev)); }
        if isa { let _ = crate::forge::ISA.set(ash::amd::shader_info::Device::new(&inst, &dev)); } else if env("D1_ISA").is_some() { l!("ISA not told by this driver"); }
        let mem = inst.get_physical_device_memory_properties(pd); let q = dev.get_device_queue(qf, 0); bench::run(&inst, pd, &dev, q, qf);
        let cp = dev.create_command_pool(&vk::CommandPoolCreateInfo::default().queue_family_index(qf).flags(vk::CommandPoolCreateFlags::RESET_COMMAND_BUFFER), None)?;
        let cb = dev.allocate_command_buffers(&vk::CommandBufferAllocateInfo::default().command_pool(cp).command_buffer_count(SLOTS as u32 * 2))?;
        let sync = dev.create_fence(&vk::FenceCreateInfo::default(), None)?;
        let ws = ash::khr::win32_surface::Instance::new(&entry, &inst); let hwnd = window();
        let surf = ws.create_win32_surface(&vk::Win32SurfaceCreateInfoKHR::default().hinstance(GetModuleHandleW(std::ptr::null()) as isize).hwnd(hwnd as isize), None)?; crate::ledger::surface(surf);
        let b: Vec<_> = (0..64).map(|i| vk::DescriptorSetLayoutBinding::default().binding(i).descriptor_count(1).stage_flags(vk::ShaderStageFlags::ALL_GRAPHICS).descriptor_type(if i < 32 { vk::DescriptorType::SAMPLED_IMAGE } else { vk::DescriptorType::SAMPLER })).collect();
        let dsl = dev.create_descriptor_set_layout(&vk::DescriptorSetLayoutCreateInfo::default().bindings(&b), None)?;
        let bb: [_; 2] = std::array::from_fn(|i| vk::DescriptorSetLayoutBinding::default().binding(i as u32).descriptor_count(1).stage_flags(vk::ShaderStageFlags::ALL_GRAPHICS).descriptor_type(vk::DescriptorType::UNIFORM_BUFFER_DYNAMIC)); let dsl_blocks = dev.create_descriptor_set_layout(&vk::DescriptorSetLayoutCreateInfo::default().bindings(&bb), None)?;
        let layout = dev.create_pipeline_layout(&vk::PipelineLayoutCreateInfo::default().set_layouts(&if gcn::ubo() & 1 != 0 { vec![dsl, dsl_blocks] } else { vec![dsl] }).push_constant_ranges(&[vk::PushConstantRange { stage_flags: vk::ShaderStageFlags::ALL_GRAPHICS, offset: 0, size: 152 }]), None)?;
        let ps = [vk::DescriptorPoolSize { ty: vk::DescriptorType::SAMPLED_IMAGE, descriptor_count: 131072 }, vk::DescriptorPoolSize { ty: vk::DescriptorType::SAMPLER, descriptor_count: 131072 }];
        let mut slots = vec![]; for (i, c) in cb[..SLOTS].iter().enumerate() { slots.push(Slot { cb: *c, pre: cb[SLOTS + i], fence: dev.create_fence(&vk::FenceCreateInfo::default(), None)?, pool: dev.create_descriptor_pool(&vk::DescriptorPoolCreateInfo::default().max_sets(8192).pool_sizes(&ps), None)?, seq: 0 }); } let (cb, pool) = (slots[0].cb, slots[0].pool);
        DONE.store(0, Relaxed); LIFE.fetch_add(1, Relaxed); let desk: Desk = Default::default(); let clerk = { let (d, k) = (dev.clone(), desk.clone()); Some(std::thread::spawn(move || clerk(d, k))) };
        let forge_ = forge::Forge::new(&dev, layout, &name);
        let rec = scribe::Scribe::new(&dev, q, layout);
        let mut v = Vk { told: Default::default(), ordered: 0, rec, host: ash::ext::external_memory_host::Device::new(&inst, &dev), sc_fn: ash::khr::swapchain::Device::new(&inst, &dev), surf_fn: ash::khr::surface::Instance::new(&entry, &inst), surf, pd, dev, q, cb, sync, open: false, slots, cur: 0, seq: 0, desk, clerk, back: vec![], sems: vec![], signal: None,
            copied: HashMap::default(),
            asks: Default::default(), sc: vk::SwapchainKHR::null(), sc_images: vec![], sc_ext: Default::default(), acq: vk::Semaphore::null(), mem, last_col: None, staged: (u64::MAX, false), tap: None, taps: 0, late: (0, 0), lastonly: env("D1_STAGE_LAST").and_then(|x| x.parse().ok()).unwrap_or(0), counters: None, stats: env("D1_STAGE_STATS").is_some(), meshes: env("D1_STAGE_MESHES").is_some(), table: std::ptr::null_mut(), table_dev: 0, imports: BTreeMap::new(), epoch: usize::MAX, zero_dev: 0, up: std::ptr::null_mut(), up_off: 0, up_buf: vk::Buffer::null(), fa: std::ptr::null_mut(), fa_off: 0, fa_buf: vk::Buffer::null(), twin: None, consts: HashMap::default(), ts: None,
            showing: Default::default(),
            passes: 0, made: Default::default(), words: Default::default(), loans: vec![], trust: HashMap::default(), whole: false, zw: true, peek: false, peeked: Default::default(), synced: Default::default(), ready: 0, left: 0, since: 0, blocks: HashMap::default(), block: vec![], asked: [None, None], got: Default::default(), big: vec![], used: Default::default(), odd: 0, pours: Default::default(), pour_all: env("D1_POUR").is_some(), fits: HashMap::default(), refits: HashMap::default(), fitting: env("D1_PADDED").is_none(), shelf: HashMap::default(), lies: (1, 0, vk::Buffer::null()), lending: vec![], backs: HashMap::default(), bars: vec![], fresh: std::cell::Cell::new(false), loose: std::cell::Cell::new(true), ahead: vec![], sound: Default::default(), went: None, fetches: HashMap::default(), last_set: ((usize::MAX, 0), vec![], vk::DescriptorSet::null()), grave: vec![], idle: false, idles: 0, cmasks: HashMap::default(), testing: env("D1_SELFTEST").is_some(), targets: HashMap::default(), texs: HashMap::default(), samplers: HashMap::default(), shaders: HashMap::default(), by_code: HashMap::default(), pipes: HashMap::default(), near: HashMap::default(), fa_dev: 0, shared: name.device_type == vk::PhysicalDeviceType::INTEGRATED_GPU, keep: Default::default(), into: Default::default(), inplace: env("D1_COPIES").is_none(), pool_: Default::default(), forge: forge_, waited: (0, 0.0), rects: HashMap::default(), dsl, layout, pool, blank: HashMap::default(), stale: Default::default(), again: (0, 0, 900), small: None, sheet: None, piece: None, scene: None, slip: None, layer: None, pass: Default::default(), quick: HashMap::default(), seen: Default::default(), spans: HashMap::default(), skips: BTreeMap::new(), gen: 0, draws: 0, frame: 0, selftests: 0, lost: false, room: 0, short: false, tight: 0, redo: 0, old: vec![], notes: Default::default(), reads: Default::default(), early: Default::default() };
        // From here on threads work with the device: after an error they have to end before it goes.
        if let Err(e) = v.furnish(dsl_blocks, &name) { v.discard(); return Err(e) } even::minute(); std::mem::forget((entry, inst)); Ok(v)
    }
    /// The second half of the start: memory, tables, the window's pictures.
    unsafe fn furnish(&mut self, dsl_blocks: vk::DescriptorSetLayout, name: &vk::PhysicalDeviceProperties) -> R<()> {
        let v = self; let (_, p, d) = v.card_buffer(PAGES * 8)?; v.table = p as *mut u64; v.table_dev = d;
        let (_, z, d) = v.host_buffer(0x8000)?; std::ptr::write_bytes(z, 0, 0x8000); v.zero_dev = d; gcn::HIGH.store(d >> 47 & 1 != 0, Relaxed);
        for i in 0..PAGES { v.set_page(i, v.zero_dev.wrapping_sub((i << 14) as u64)); }
        let (b, p, d) = v.host_buffer(UPLOAD)?; v.up = p; v.up_buf = b; for k in 0..UPLOAD >> 14 { let a = UPLOAD_VA + (k << 14); v.set_page(Self::idx(a), d.wrapping_sub((UPLOAD_VA - BASE) as u64)); }
        for h in 0..v.mem.memory_heap_count as usize { let t: Vec<_> = (0..v.mem.memory_type_count).filter(|&i| v.mem.memory_types[i as usize].heap_index == h as u32).map(|i| format!("{i}: {:?}", v.mem.memory_types[i as usize].property_flags)).collect(); l!("RENDERER memory {h}: {} MB, {}", v.mem.memory_heaps[h].size >> 20, t.join("; ")); }
        v.fast_start()?;
        if gcn::ubo() & 1 != 0 { let ps = [vk::DescriptorPoolSize { ty: vk::DescriptorType::UNIFORM_BUFFER_DYNAMIC, descriptor_count: 2 }]; let pool = v.dev.create_descriptor_pool(&vk::DescriptorPoolCreateInfo::default().max_sets(1).pool_sizes(&ps), None)?; let set = v.dev.allocate_descriptor_sets(&vk::DescriptorSetAllocateInfo::default().descriptor_pool(pool).set_layouts(&[dsl_blocks]))?[0];
            let bi = [vk::DescriptorBufferInfo { buffer: v.fa_buf, offset: 0, range: 16384 }]; let w: [_; 2] = std::array::from_fn(|i| vk::WriteDescriptorSet::default().dst_set(set).dst_binding(i as u32).descriptor_type(vk::DescriptorType::UNIFORM_BUFFER_DYNAMIC).buffer_info(&bi)); v.dev.update_descriptor_sets(&w, &[]); v.rec.blocks(set, v.fa_dev); }
        l!("RENDERER constants: way {} (D1_UBO)", gcn::ubo());
        if env("D1_RELIEF").is_some_and(|x| x == "0") { RELIEF.store(0, Relaxed); } if env("D1_BACK").is_some_and(|x| x == "0") { BACK[0].store(0, Relaxed); } if env("D1_HEIRS").is_some_and(|x| x == "1") { HEIRS[0].store(1, Relaxed); } if let Some(n) = env("D1_TEST_MEMORY").and_then(|x| x.parse::<u64>().ok()) { pool::LIMIT.store(n << 20, Relaxed); l!("TEST AID D1_TEST_MEMORY: images get {n} MB at most"); }
        let small = env("D1_TEST_CARD").and_then(|x| x.parse::<u64>().ok()).unwrap_or(0); if small != 0 { even::SMALL.store(small, Relaxed); l!("TEST AID D1_TEST_CARD: this card counts as one of {small} MB"); }
        let follow = env("D1_BUDGET").is_some_and(|x| x != "0"); if follow || small != 0 { even::watch(follow); }
        v.room = env("D1_TEXTURES_MB").and_then(|x| x.parse::<u64>().ok()).map(|x| x << 20).unwrap_or_else(|| (0..v.mem.memory_heap_count as usize).map(|i| v.mem.memory_heaps[i]).filter(|h| h.flags.contains(vk::MemoryHeapFlags::DEVICE_LOCAL)).map(|h| h.size).max().unwrap_or(8 << 30).min(if small == 0 { u64::MAX } else { small << 20 }) / 100 * 55);
        // Each one by turns on and off in a match on the first PC (26 Dec 2026, logs/seq/cuts.py): these twelve gave 3 % together and no difference in the picture. What does not earn its place is off (the user); chips that share the memory keep them until measured there. D1_SHORT=1/0.
        if LIFE.load(Relaxed) == 0 && !env("D1_SHORT").map_or(v.shared, |x| x != "0") { for s in [&HAND, &PEEK, &PLAIN, &PLANT, &SHELF, &LAZY, &ALIKE, &SOLO, &AHEAD, &SPARE, &NARROW, &DIRECT] { s.store(0, Relaxed); } l!("RENDERER without the twelve small shortcuts"); }
        if env("D1_SIZES").is_some_and(|x| x == "0") { SIZES.store(0, Relaxed); }
        if v.shared { EAGER.store(env("D1_EAGER").and_then(|x| x.parse().ok()).unwrap_or(100), Relaxed); }
        if prof::on() { let pool = v.dev.create_query_pool(&vk::QueryPoolCreateInfo::default().query_type(vk::QueryType::TIMESTAMP).query_count(SLOTS as u32 * 2048), None)?; use vk::QueryPipelineStatisticFlags as F; let stat = if env("D1_COUNT").is_some() { v.dev.create_query_pool(&vk::QueryPoolCreateInfo::default().query_type(vk::QueryType::PIPELINE_STATISTICS).query_count(SLOTS as u32 * 1024).pipeline_statistics(F::INPUT_ASSEMBLY_VERTICES | F::INPUT_ASSEMBLY_PRIMITIVES | F::VERTEX_SHADER_INVOCATIONS | F::CLIPPING_INVOCATIONS | F::CLIPPING_PRIMITIVES | F::FRAGMENT_SHADER_INVOCATIONS), None)? } else { vk::QueryPool::null() }; v.ts = Some(std::cell::RefCell::new(Times { stat, work: HashMap::default(), pool, tick: name.limits.timestamp_period as f64, names: Default::default(), n: [0; SLOTS], open: false, sums: HashMap::default() })); }
        v.keep_start(); if press::built() { v.rec.press(press::Press::new(v.fa, v.fa_dev, v.zero_dev, !v.keep.on, v.told.clone())); } ready::start(!v.keep.on); if env("D1_BAKE").map_or_else(recipes::brought, |x| x != "0") { v.forge.bake(!v.keep.on); } v.swapchain()?; Ok(())
    }
    fn idx(a: usize) -> usize { ((a - BASE) >> 14) & (PAGES - 1) }
    unsafe fn set_page(&self, i: usize, v: u64) { *self.table.add(i) = v; }
    fn mem_type(&self, bits: u32, want: vk::MemoryPropertyFlags) -> Option<u32> { (0..self.mem.memory_type_count).find(|&i| bits >> i & 1 == 1 && self.mem.memory_types[i as usize].property_flags.contains(want)) }
    unsafe fn host_buffer(&self, n: usize) -> R<(vk::Buffer, *mut u8, u64)> { self.mapped(n, vk::MemoryPropertyFlags::empty()) }
    /// In the card's own memory but written by the CPU (only written: reading it back is very slow). Normal memory if the card cannot do that.
    unsafe fn card_buffer(&self, n: usize) -> R<(vk::Buffer, *mut u8, u64)> { self.mapped(n, vk::MemoryPropertyFlags::DEVICE_LOCAL).or_else(|e| { l!("RENDERER no fast memory: {e:?}"); self.host_buffer(n) }) }
    /// Constants and indices, which the chip reads for every corner and every pixel. Best in memory of the card's own the processor can write to; but without a resizable BAR a card shows only 214 to 256 MB that way, and this is 252 MB beside the table of pages.
    /// Until 30 Dec 2026 it then lay in the PC's memory altogether (GTX 1060: "no fast memory"). Now the processor writes it there and the chip copies what a portion needs to a place of its own before it draws. D1_TWIN=0: as before; 2: this way on every card.
    unsafe fn fast_start(&mut self) -> R<()> {
        let way = env("D1_TWIN").and_then(|x| x.parse::<u32>().ok()).unwrap_or(0); let straight = if way == 2 { Err(vk::Result::ERROR_OUT_OF_DEVICE_MEMORY) } else { self.mapped(FAST, vk::MemoryPropertyFlags::DEVICE_LOCAL) };
        let ((b, p, d), no) = match straight { Ok(x) => (x, None), Err(e) => (self.host_buffer(FAST)?, Some(e)) }; self.fa = p; self.fa_buf = b; self.rec.indices(b); self.fast_at(d); let Some(e) = no else { return Ok(()) };
        l!("RENDERER no fast memory: {e:?} for {} MB the processor can write to", FAST >> 20); TWIN.store((way != 0) as u32, Relaxed); if way == 0 || self.shared && way != 2 { return Ok(()) }
        match self.keep_buffer(FAST, vk::BufferUsageFlags::INDEX_BUFFER) { Ok((buf, dev)) => { l!("TWIN {} MB on the card, filled by the chip", FAST >> 20); self.twin = Some(Twin { buf, dev, host: d, on: false }); self.twin_turn(); } Err(e) => l!("TWIN none: {e:?}") } Ok(())
    }
    unsafe fn fast_at(&mut self, d: u64) { self.fa_dev = d; for k in 0..FAST >> 14 { let a = FAST_VA + (k << 14); self.set_page(Self::idx(a), d.wrapping_sub((FAST_VA - BASE) as u64)); } }
    /// `twin 0/1` on the live link, looked at between two pictures: nothing the chip still reads may move.
    unsafe fn twin_turn(&mut self) {
        let want = TWIN.load(Relaxed) != 0; let Some(t) = self.twin else { return }; if t.on == want || self.lost { return } self.finish(); self.rec.drain(); let (d, ix) = if want { (t.dev, t.buf) } else { (t.host, self.fa_buf) };
        self.fast_at(d); self.consts.clear(); self.blocks.clear(); self.rec.put(scribe::Do::Twin(d, ix)); self.twin = Some(Twin { on: want, ..t }); l!("TWIN constants and indices are read from {}", if want { "the card" } else { "the PC's memory" });
    }
    unsafe fn mapped(&self, n: usize, more: vk::MemoryPropertyFlags) -> R<(vk::Buffer, *mut u8, u64)> {
        let u = vk::BufferUsageFlags::STORAGE_BUFFER | vk::BufferUsageFlags::SHADER_DEVICE_ADDRESS | vk::BufferUsageFlags::TRANSFER_SRC | vk::BufferUsageFlags::TRANSFER_DST | vk::BufferUsageFlags::INDEX_BUFFER | vk::BufferUsageFlags::UNIFORM_BUFFER;
        let b = self.dev.create_buffer(&vk::BufferCreateInfo::default().size(n as u64).usage(u), None)?; let r = self.dev.get_buffer_memory_requirements(b);
        let t = self.mem_type(r.memory_type_bits, vk::MemoryPropertyFlags::HOST_VISIBLE | vk::MemoryPropertyFlags::HOST_COHERENT | more).ok_or(vk::Result::ERROR_OUT_OF_HOST_MEMORY)?;
        let mut fl = vk::MemoryAllocateFlagsInfo::default().flags(vk::MemoryAllocateFlags::DEVICE_ADDRESS);
        let m = self.dev.allocate_memory(&vk::MemoryAllocateInfo::default().allocation_size(r.size).memory_type_index(t).push_next(&mut fl), None)?; self.dev.bind_buffer_memory(b, m, 0)?;
        let p = self.dev.map_memory(m, 0, vk::WHOLE_SIZE, Default::default())? as *mut u8; Ok((b, p, self.dev.get_buffer_device_address(&vk::BufferDeviceAddressInfo::default().buffer(b))))
    }
    /// Give the GPU direct access to every committed page of the game's GPU-visible memory.
    unsafe fn import(&mut self) {
        let e = mem::EPOCH.load(Relaxed); let now = GetTickCount64(); let again = self.redo != 0 && now >= self.redo; if e == self.epoch && !again { return } self.redo = 0; self.epoch = e; let had = self.imports.len(); let _p = prof::scope(12); let mut again = vec![];
        let new = mem::arrivals(); let all = if self.imports.is_empty() { vec![(mem::LO, mem::top())] } else { new }; // asking Windows about all of it takes 12 ms
        for (mut p, end) in all { while p < end {
            let mut m = [0usize; 6]; if VirtualQuery(p as P, m.as_mut_ptr() as P, 48) == 0 { break } let (b, n) = (m[0], m[3].min(end - m[0])); let st = m[4] as u32; let pr = (m[4] >> 32) as u32; p = b + n;
            if st != 0x1000 || pr != 4 { continue }
            let mut a = b; while a < b + n { // only the parts not imported yet
                if let Some((&s, &(l, ..))) = self.imports.range(..=a).next_back() { if a < s + l { a = s + l; continue } }
                let stop = self.imports.range(a..).next().map_or(b + n, |(&s, _)| s.min(b + n)).min(a + (1 << 30));
                let mut r = self.import_one(a, stop - a);
                // Refused when memory is short: make room and try once more, then twice a second. It was tried again only at the game's next change of memory: 58 seconds later in one case, and as long everything in it was read as nothing (30 Dec 2026).
                // By the clock: counted in pictures, half a second was two at 14 a second. And up to four pieces of ours go for it, not one: 5 seconds in one case. AMD calls a full memory ERROR_INVALID_EXTERNAL_HANDLE here (every case in 1443 logs came after memory had run out).
                if r.is_err() && RELIEF.load(Relaxed) == 1 { self.tight = self.frame + 10 * pace::rate() as u64; self.pool_.short = true; pool::HELPED[5].fetch_add(1, Relaxed); self.redo = now + 500;
                    for _ in 0..4 { if !self.pool_.give_empty(&self.dev) { self.let_go(512); if !self.pool_.give_empty(&self.dev) { break } } r = self.import_one(a, stop - a); if r.is_ok() { break } } }
                if let Err(e) = r { let n = self.skips.entry(format!("memory import {e:?}")).or_insert(0); *n += 1; if *n <= 40 { l!("RENDERER could not import {a:#x}+{:#x}: {e:?}", stop - a); } again.push((a, stop)); } a = stop;
            }
        } } for (a, e) in again { mem::retry(a, e); } if self.imports.len() != had { self.tell(); }
    }
    unsafe fn import_one(&mut self, a: usize, n: usize) -> R<()> {
        let ty = vk::ExternalMemoryHandleTypeFlags::HOST_ALLOCATION_EXT;
        let mut pr = vk::MemoryHostPointerPropertiesEXT::default(); (self.host.fp().get_memory_host_pointer_properties_ext)(self.dev.handle(), ty, a as *const _, &mut pr).result()?;
        let mut ex = vk::ExternalMemoryBufferCreateInfo::default().handle_types(ty);
        let u = vk::BufferUsageFlags::STORAGE_BUFFER | vk::BufferUsageFlags::SHADER_DEVICE_ADDRESS | vk::BufferUsageFlags::TRANSFER_SRC | vk::BufferUsageFlags::TRANSFER_DST | vk::BufferUsageFlags::INDEX_BUFFER;
        let b = self.dev.create_buffer(&vk::BufferCreateInfo::default().size(n as u64).usage(u).push_next(&mut ex), None)?; let r = self.dev.get_buffer_memory_requirements(b);
        let t = self.mem_type(r.memory_type_bits & pr.memory_type_bits, vk::MemoryPropertyFlags::HOST_COHERENT).ok_or(vk::Result::ERROR_FEATURE_NOT_PRESENT)?;
        let mut fl = vk::MemoryAllocateFlagsInfo::default().flags(vk::MemoryAllocateFlags::DEVICE_ADDRESS); let mut im = vk::ImportMemoryHostPointerInfoEXT::default().handle_type(ty).host_pointer(a as *mut _);
        let m = match self.dev.allocate_memory(&vk::MemoryAllocateInfo::default().allocation_size(n as u64).memory_type_index(t).push_next(&mut fl).push_next(&mut im), None) { Ok(m) => m, Err(e) => { self.dev.destroy_buffer(b, None); return Err(e) } };
        self.dev.bind_buffer_memory(b, m, 0)?; let d = self.dev.get_buffer_device_address(&vk::BufferDeviceAddressInfo::default().buffer(b));
        for i in Self::idx(a)..=Self::idx(a + n - 1) { self.set_page(i, d.wrapping_sub((a - BASE) as u64)); }
        self.imports.insert(a, (n, b, m, d)); l!("RENDERER sees game memory {a:#x}+{n:#x}"); Ok(())
    }
    /// Memory is about to be freed: let go of it first.
    pub unsafe fn release(&mut self, a: usize) {
        self.finish(); let end = { let mut m = [0usize; 6]; VirtualQuery(a as P, m.as_mut_ptr() as P, 48); let base = m[1]; let mut p = a; loop { if VirtualQuery(p as P, m.as_mut_ptr() as P, 48) == 0 || m[1] != base { break p } p = m[0] + m[3]; } };
        self.keep_drop(a, end); let k: Vec<usize> = self.imports.range(a..end).map(|x| *x.0).collect();
        self.lies = (1, 0, vk::Buffer::null()); for s in k { let (n, b, m, _) = self.imports.remove(&s).unwrap(); for i in Self::idx(s)..=Self::idx(s + n - 1) { self.set_page(i, self.zero_dev.wrapping_sub((i << 14) as u64)); } self.dev.destroy_buffer(b, None); self.dev.free_memory(m, None); mem::retry(s, s + n); }
        self.epoch = usize::MAX; self.tell();
    }

    unsafe fn swapchain(&mut self) -> R<()> {
        window::real_pixels(); self.rec.drain(); let _ = self.dev.device_wait_idle(); let c = self.surf_fn.get_physical_device_surface_capabilities(self.pd, self.surf)?; if c.current_extent.width == 0 { return Err(vk::Result::NOT_READY) }
        // Newest picture first, without waiting for the screen; the game keeps its own time.
        let ms = self.surf_fn.get_physical_device_surface_present_modes(self.pd, self.surf).unwrap_or_default(); let mode = [vk::PresentModeKHR::MAILBOX, vk::PresentModeKHR::IMMEDIATE].into_iter().find(|m| ms.contains(m) && !window::vsync()).unwrap_or(vk::PresentModeKHR::FIFO);
        let fs = self.surf_fn.get_physical_device_surface_formats(self.pd, self.surf)?; let f = fs.iter().find(|f| f.format == vk::Format::B8G8R8A8_UNORM).copied().unwrap_or(fs[0]);
        let old = self.sc; let n = (c.min_image_count + 1).min(if c.max_image_count == 0 { 9 } else { c.max_image_count });
        self.sc = self.sc_fn.create_swapchain(&vk::SwapchainCreateInfoKHR::default().surface(self.surf).min_image_count(n).image_format(f.format).image_color_space(f.color_space).image_extent(c.current_extent).image_array_layers(1).image_usage(vk::ImageUsageFlags::TRANSFER_DST)
            .pre_transform(c.current_transform).composite_alpha(vk::CompositeAlphaFlagsKHR::OPAQUE).present_mode(mode).clipped(true).old_swapchain(old), None)?;
        if !old.is_null() { self.sc_fn.destroy_swapchain(old, None); } self.sc_images = self.sc_fn.get_swapchain_images(self.sc)?; self.bars.clear(); for x in std::mem::take(&mut self.sems) { self.dev.destroy_semaphore(x, None); } for _ in &self.sc_images { self.sems.push(self.dev.create_semaphore(&vk::SemaphoreCreateInfo::default(), None)?); } self.sc_ext = c.current_extent; Ok(())
    }
    unsafe fn begin(&mut self) { if !self.open { self.rec.put(scribe::Do::Begin(self.cb)); self.open = true; self.mark("(start)"); self.barrier(); } }
    /// Draws into the same surfaces share one render pass; whatever else is recorded ends it first (all of it goes through barrier, layout or finish).
    unsafe fn end_pass(&self) { if self.pass.take().is_some() { self.rec.cmd_end_rendering(); if let Some(t) = &self.ts { let mut t = t.borrow_mut(); if t.open { let k = self.cur; let i = (k * 2048) as u32 + t.n[k]; if t.stat != vk::QueryPool::null() { self.rec.cmd_end_query(t.stat, i / 2); } self.rec.cmd_write_timestamp(vk::PipelineStageFlags::BOTTOM_OF_PIPE, t.pool, i); t.n[k] += 1; t.open = false; } } } }
    /// Between steps of the GPU's own. What the CPU wrote is visible to a list from its start; what the CPU reads back needs `barrier_cpu` at its end. With the CPU in every one of them, a chip that shares its memory emptied its caches a hundred times a frame.
    /// A full stop, unless nothing was recorded since the last one.
    unsafe fn barrier_if(&self) { if self.pass.get().is_some() || !self.fresh.get() || !self.fitting { self.barrier(); } }
    /// From one pass to the next only the pixels wait: the next one's corners are worked out while the last one's pixels are still being painted. (Project Tiger orders its passes by the drawing stages alone too.)
    /// Whoever reads a picture in a vertex program needs the full stop (`loose`: there has been none since). `narrow 0/1` on the live link.
    unsafe fn barrier_narrow(&self) {
        if NARROW.load(Relaxed) == 0 { return self.barrier_if() } if !(self.pass.get().is_some() || !self.fresh.get() || !self.fitting) { return } self.end_pass(); self.peeked.set(false); self.synced.set(self.gen); self.fresh.set(true); self.loose.set(true); NARROWED.fetch_add(1, Relaxed); use vk::PipelineStageFlags as S;
        let m = [vk::MemoryBarrier::default().src_access_mask(vk::AccessFlags::MEMORY_WRITE).dst_access_mask(vk::AccessFlags::MEMORY_READ | vk::AccessFlags::MEMORY_WRITE)]; let s = S::EARLY_FRAGMENT_TESTS | S::LATE_FRAGMENT_TESTS | S::FRAGMENT_SHADER | S::COLOR_ATTACHMENT_OUTPUT | S::TRANSFER;
        self.rec.cmd_pipeline_barrier(s | S::VERTEX_SHADER, s, Default::default(), &m, &[], &[]);
    }
    unsafe fn barrier(&self) { self.end_pass(); self.peeked.set(false); self.synced.set(self.gen); self.fresh.set(true); self.loose.set(false);
        let m = [vk::MemoryBarrier::default().src_access_mask(vk::AccessFlags::MEMORY_WRITE).dst_access_mask(vk::AccessFlags::MEMORY_READ | vk::AccessFlags::MEMORY_WRITE)];
        self.rec.cmd_pipeline_barrier(vk::PipelineStageFlags::ALL_COMMANDS, vk::PipelineStageFlags::ALL_COMMANDS, Default::default(), &m, &[], &[]);
    }
    unsafe fn barrier_cpu(&self) { self.end_pass();
        let m = [vk::MemoryBarrier::default().src_access_mask(vk::AccessFlags::MEMORY_WRITE | vk::AccessFlags::HOST_WRITE).dst_access_mask(vk::AccessFlags::MEMORY_READ | vk::AccessFlags::MEMORY_WRITE | vk::AccessFlags::HOST_READ)];
        self.rec.cmd_pipeline_barrier(vk::PipelineStageFlags::ALL_COMMANDS | vk::PipelineStageFlags::HOST, vk::PipelineStageFlags::ALL_COMMANDS | vk::PipelineStageFlags::HOST, Default::default(), &m, &[], &[]);
    }
    unsafe fn layout(&self, i: vk::Image, asp: vk::ImageAspectFlags, a: vk::ImageLayout, b: vk::ImageLayout) { self.end_pass();
        let m = [vk::ImageMemoryBarrier::default().image(i).old_layout(a).new_layout(b).src_access_mask(vk::AccessFlags::MEMORY_WRITE).dst_access_mask(vk::AccessFlags::MEMORY_READ | vk::AccessFlags::MEMORY_WRITE).src_queue_family_index(vk::QUEUE_FAMILY_IGNORED).dst_queue_family_index(vk::QUEUE_FAMILY_IGNORED)
            .subresource_range(vk::ImageSubresourceRange { aspect_mask: asp, base_mip_level: 0, level_count: vk::REMAINING_MIP_LEVELS, base_array_layer: 0, layer_count: vk::REMAINING_ARRAY_LAYERS })];
        self.rec.cmd_pipeline_barrier(vk::PipelineStageFlags::ALL_COMMANDS, vk::PipelineStageFlags::ALL_COMMANDS, Default::default(), &[], &[], &m);
    }
    fn up_end(&self) -> usize { (self.cur + 1) * UP_SEG }
    fn fa_end(&self) -> usize { (self.cur + 1) * FA_SEG - if press::built() { press::ROOM } else { 0 } }
    /// What the second thread met so far: buffers the chip reads by itself.
    unsafe fn collect(&mut self) { if !press::built() { return } let v = std::mem::take(&mut *self.told.lock().unwrap()); for (slot, a, n) in v { if self.reads[slot].insert((a, n), ()).is_none() { self.keep_seen(a, n); } } }
    /// Before the game's memory is changed by its own lists: every draw so far has its constants and indices, and `unread` knows all of them.
    pub unsafe fn caught_up(&mut self) { if press::built() { self.rec.drain(); self.collect(); } }
    /// The game's lists wrote there: small tables copied from it for this portion are copied anew (press.rs `forget`). D1_FRESH=0, `anew 0` on the live link: not, as before 30 Dec 2026.
    pub unsafe fn changed(&mut self, a: u64, n: u64) { if FRESH.load(Relaxed) == 0 { return } if press::forget(&mut self.consts, a, n) { FORGOT.fetch_add(1, Relaxed); self.blocks.clear(); } if press::built() { self.rec.put(scribe::Do::Changed(a, n)); } }
    /// The second thread's list of the memory the chip knows. Only needed where shaders take addresses as they are.
    unsafe fn tell(&self) { if press::built() && !self.keep.on { self.rec.put(scribe::Do::Map(std::sync::Arc::new(self.imports.iter().map(|(s, x)| (*s, x.0, x.3)).collect()))); } }
    /// Send what was recorded to the GPU and go on recording in the next slot. The labels are written once the GPU is done with it, and with everything before it.
    /// The game asks (address) or stops asking (address + 8). Several questions can run at once, the chip counts one at a time: so the time between two events is one count, and a question adds up its own.
    pub unsafe fn ask(&mut self, a: u64) {
        static FROM: std::sync::Once = std::sync::Once::new(); FROM.call_once(|| if let Some(x) = env("D1_ASKS").and_then(|x| x.parse().ok()) { ASKS.store(x, Relaxed); }); if self.lost || ASKS.load(Relaxed) == 0 { return } if self.asks.pool == vk::QueryPool::null() { match self.dev.create_query_pool(&vk::QueryPoolCreateInfo::default().query_type(vk::QueryType::OCCLUSION).query_count(ASK_MAX), None) { Ok(p) => self.asks.pool = p, Err(_) => return } }
        self.begin(); self.barrier_if(); self.end_pass(); self.ask_stop();
        if a & 8 != 0 { if let Some(i) = self.asks.open.iter().position(|x| x.0 == a - 8) { let x = self.asks.open.remove(i); self.asks.done.push(x); } } else { self.asks.open.retain(|x| x.0 != a); self.asks.open.push((a, vec![])); }
        if !self.asks.open.is_empty() { let q = self.asks.n % ASK_MAX; self.asks.n = self.asks.n.wrapping_add(1); self.rec.cmd_reset_query_pool(self.asks.pool, q, 1); self.rec.cmd_begin_query(self.asks.pool, q, vk::QueryControlFlags::PRECISE); self.asks.live = Some(q); for x in &mut self.asks.open { x.1.push(q); } }
    }
    unsafe fn ask_stop(&mut self) { if let Some(q) = self.asks.live.take() { self.end_pass(); self.rec.cmd_end_query(self.asks.pool, q); } }
    pub unsafe fn kick(&mut self, labels: Vec<(u64, Vec<u32>)>) {
        self.ask_stop();
        self.keep_join(); { let _s = prof::few(12); tile::settle(); }
        let mut fence = None; if self.open && !self.lost {
            self.barrier_cpu(); self.mark("(end)"); fence = Some(self.slots[self.cur].fence); }
        self.open = false; if fence.is_none() && labels.is_empty() { return }
        let was = self.cur; let sums = if EARLY.load(Relaxed) >= 2 { LOOKED.fetch_add(self.used.len() as u32, Relaxed); ODD.fetch_add(std::mem::take(&mut self.odd), Relaxed); std::mem::take(&mut self.used).into_iter().filter_map(|(a, n)| cpu(a, n as usize).map(|p| (a, n, hash(std::slice::from_raw_parts(p as *const u8, n as usize))))).collect() } else { vec![] }; let labels = if matches!(EARLY.load(Relaxed), 1 | 2) { pm4::release_labels(&labels); vec![] } else { labels };
        self.seq += 1; let seq = self.seq; let job = std::sync::Arc::new(Job { picture: std::mem::take(&mut self.ready), draws: std::mem::take(&mut self.since), sums, idle: self.idle, at: Default::default(), seq, fence, back: std::mem::take(&mut self.back), asks: (self.asks.pool, std::mem::take(&mut self.asks.done)), labels }); { let mut l = self.desk.0.lock().unwrap(); l.jobs.push_back(job.clone()); if fence.is_none() { self.desk.1.notify_all(); } }
        if let Some(f) = fence { let desk = self.desk.clone(); self.rec.put(scribe::Do::Submit(f, self.signal.take(), self.slots[was].pre, std::mem::take(&mut self.ahead), self.twin.filter(|t| t.on).map(|t| scribe::Over { from: self.fa_buf, to: t.buf, slot: was, part: (was * FA_SEG, self.fa_off) }), Box::new(move |ok| { let _ = job.at.set(std::time::Instant::now()); let mut l = desk.0.lock().unwrap(); l.sent = seq; l.lost |= !ok; desk.1.notify_all(); }))); self.rec.send(); }
        if fence.is_some() { self.slots[self.cur].seq = self.seq; self.cur = (self.cur + 1) % SLOTS; let n = self.slots[self.cur]; self.until(n.seq); (self.cb, self.pool) = (n.cb, n.pool); self.bury(false);
            if n.seq != 0 { let _ = self.dev.reset_fences(&[n.fence]); let _ = self.dev.reset_descriptor_pool(n.pool, Default::default()); } { let _s = prof::few(13); self.times(); } self.up_off = self.cur * UP_SEG; self.fa_off = self.cur * FA_SEG; self.consts.clear(); self.copied.clear(); self.ordered = 0; press::BACK[self.cur].store(0, Relaxed); self.collect(); let c = self.cur; self.reads[c].clear(); }
    }
    /// D1_PROF: a mark that takes no time itself, so that what lies between it and the next pass shows as a gap.
    unsafe fn mark(&self, w: &str) { if self.ts.is_some() { self.time_begin(|| w.into()); let Some(t) = &self.ts else { return }; let mut t = t.borrow_mut(); if t.open { let k = self.cur; let i = (k * 2048) as u32 + t.n[k]; if t.stat != vk::QueryPool::null() { self.rec.cmd_end_query(t.stat, i / 2); } self.rec.cmd_write_timestamp(vk::PipelineStageFlags::BOTTOM_OF_PIPE, t.pool, i); t.n[k] += 1; t.open = false; } } }
    unsafe fn roll(&mut self) { self.kick(vec![]); }
    /// Do pictures pile up in front of the chip? As long as it needs less than a step for one, a picture is finished some 25 to 35 ms after its last portion was handed over. A little more than a step, and each comes later than
    /// the one before: from the aim to the finished picture 66 ms became 116 and more on the first PC with the second PC's load, and it stays, as the chip has nothing to spare to catch up with. Then one step is not drawn, at once.
    /// Only a picture from after the last step left out counts (older ones left out twice as many as needed), and only when about a whole step has piled up (with 25 ms the chip stood idle after it: 28.8 pictures a second became 25.7).
    /// Not at the cost of the rate: a chip that is too slow has to leave out as many either way. `queue MS` on the live link, 0: never.
    fn piled(&self) -> bool {
        let most = (QUEUE.load(Relaxed) as u64 * 1000).min(2_500_000 / pace::rate() as u64);      // at most two and a half steps
        if most == 0 { return false } let w = NEWEST.load(Relaxed); let (picture, t) = (w >> 24, w & 0xff_ffff); let p = picture > self.left && t > most; if p { PILED.fetch_add(1, Relaxed); } p
    }
    /// Wait until that job is done and its labels are written.
    pub fn torn() -> String { let t = std::mem::take(&mut *TORN.lock().unwrap()); let mut v: Vec<_> = t.iter().map(|(k, x)| (x.0, k.0, k.1)).collect(); v.sort_by_key(|x| std::cmp::Reverse(x.0)); format!("of {} pieces looked at ({} draws not told) {} changed too early, {} times, {} KB: {}", LOOKED.swap(0, Relaxed), ODD.swap(0, Relaxed), v.len(), v.iter().map(|x| x.0).sum::<u32>(), v.iter().map(|x| x.2).sum::<u64>() >> 10, v.iter().take(12).map(|x| format!("{:x}+{:x} x{}", x.1, x.2, x.0)).collect::<Vec<_>>().join(", ")) }
    fn until(&mut self, seq: u64) { let mut l = self.desk.0.lock().unwrap(); if l.done < seq { let _p = prof::scope(1); while l.done < seq { l = self.desk.1.wait(l).unwrap(); } } let bad = l.lost; drop(l); self.lost |= bad; }
    /// Submit what was recorded and wait: after this, everything the GPU produced is visible.
    pub unsafe fn finish(&mut self) { self.finish_with(vec![]) }
    pub unsafe fn finish_with(&mut self, labels: Vec<(u64, Vec<u32>)>) { self.kick(labels); let n = self.seq; self.until(n); }
    /// May this memory change now? Not while a draw that is not finished still reads it (big buffers are read when the GPU runs; all else was copied when recorded).
    pub fn unread(&self, a: u64, n: usize) -> bool {
        let done = self.desk.0.lock().unwrap().done; (0..SLOTS).all(|i| i != self.cur && self.slots[i].seq <= done || !self.reads[i].keys().any(|&(b, m)| b < a + n as u64 && a < b + m))
    }
    /// Is the GPU still to write a picture back into this memory?
    pub fn returning(&self, a: u64, n: usize) -> bool { let hit = |b: &Back| b.to < a + n as u64 && a < b.to + (b.rows * b.pitch) as u64; self.back.iter().any(hit) || self.desk.0.lock().unwrap().jobs.iter().any(|j| j.back.iter().any(hit)) }
    /// The value an unfinished job will still write to this address, if any (None inside: a time stamp).
    pub fn coming(&self, a: u64) -> Option<Option<u32>> {
        let l = self.desk.0.lock().unwrap(); for j in l.jobs.iter().rev() { if let Some(x) = pm4::in_labels(&j.labels, a) { return Some(x) } } None
    }
    #[track_caller] unsafe fn image(&mut self, w: u32, h: u32, fmt: vk::Format, usage: vk::ImageUsageFlags) -> R<Image> {
        if flow() { l!("FLOW made {w}x{h} {fmt:?} {usage:?} by line {}", std::panic::Location::caller().line()); }
        let _pc = prof::scope(14); let img = self.dev.create_image(&vk::ImageCreateInfo::default().image_type(vk::ImageType::TYPE_2D).format(fmt).extent(vk::Extent3D { width: w, height: h, depth: 1 }).mip_levels(1).array_layers(1).samples(vk::SampleCountFlags::TYPE_1).usage(usage), None)?;      // never seen in another format than its own; MUTABLE_FORMAT would cost the compression of colours on AMD
        let (mem, size) = self.home(img, true)?;
        let depth = fmt == vk::Format::D32_SFLOAT_S8_UINT; let view = self.view(img, fmt, 0x3ac, if depth { vk::ImageAspectFlags::DEPTH } else { vk::ImageAspectFlags::COLOR })?;
        self.begin(); let asp = if depth { vk::ImageAspectFlags::DEPTH | vk::ImageAspectFlags::STENCIL } else { vk::ImageAspectFlags::COLOR }; self.layout(img, asp, vk::ImageLayout::UNDEFINED, GEN); Ok(Image { img, mem, view, w, h, fmt, size })
    }
    /// Memory for this image, bound to it: (its own, or null if it lies in one of our pieces; how much). own: a piece of the driver's for it alone, as surfaces have. When the driver has none left, what can be made again goes, and at once, in this order until there is
    /// room: a hole among our textures; surfaces and copies the GPU is done with; textures nobody drew with for two seconds; another kind of memory (slower on a card, but there); all such textures. Before 30 Dec 2026 the surface was left out and the textures went a
    /// tenth a second, into our own pieces, where no surface looked. D1_RELIEF=0, `relief 0` on the live link: as then. On failure the image is gone.
    unsafe fn home(&mut self, img: vk::Image, own: bool) -> R<(vk::DeviceMemory, u64)> {
        let q = self.dev.get_image_memory_requirements(img); let kind = self.mem_type(q.memory_type_bits, vk::MemoryPropertyFlags::DEVICE_LOCAL).unwrap_or(0); let null = vk::DeviceMemory::null(); let relief = RELIEF.load(Relaxed) == 1;
        if relief && own && self.tight > self.frame && self.pool_.hole(&self.dev, img, &q) { pool::HELPED[0].fetch_add(1, Relaxed); return Ok((null, q.size)) }
        let mut last = match self.lodge(img, &q, kind, own) { Ok(m) => return Ok((m, q.size)), Err(e) => e };
        if relief && matches!(last, vk::Result::ERROR_OUT_OF_DEVICE_MEMORY | vk::Result::ERROR_OUT_OF_HOST_MEMORY) {
            self.tight = self.frame + 10 * pace::rate() as u64; self.pool_.short = true;
            for step in 0..5 {
                match step { 1 => self.bury(false), 2 => { self.short = true; self.let_go(256); } 4 => { self.let_go(usize::MAX); } _ => {} }
                if step != 3 { if self.pool_.hole(&self.dev, img, &q) { pool::HELPED[if step == 4 { 2 } else { step }].fetch_add(1, Relaxed); return Ok((null, q.size)) } if step > 0 { self.pool_.give_empty(&self.dev); } }
                for k in 0..self.mem.memory_type_count { if q.memory_type_bits >> k & 1 == 0 || (k == kind) == (step == 3) || step == 0 { continue } match self.lodge(img, &q, k, own) { Ok(m) => { pool::HELPED[if step == 4 { 2 } else { step }].fetch_add(1, Relaxed); return Ok((m, q.size)) } Err(e) => last = e } }
            }
        }
        self.short = true; pool::HELPED[4].fetch_add(1, Relaxed); self.dev.destroy_image(img, None); Err(last)
    }
    unsafe fn lodge(&mut self, img: vk::Image, q: &vk::MemoryRequirements, kind: u32, own: bool) -> R<vk::DeviceMemory> {
        if !own { return self.pool_.bind(&self.dev, img, q, kind).map(|_| vk::DeviceMemory::null()).inspect_err(|_| self.pool_.free(&self.dev, img)) }
        let m = pool::ask(&self.dev, q.size, kind)?; if let Err(e) = self.dev.bind_image_memory(img, m, 0) { pool::give(&self.dev, m); return Err(e) } Ok(m)
    }
    /// So many of the textures nobody has drawn with for two seconds go at once, the oldest first (`tidy` does the same a few at a time).
    unsafe fn let_go(&mut self, most: usize) -> usize {
        let old = 2 * pace::rate() as u64; let mut v: Vec<_> = self.texs.iter().filter(|(_, t)| t.seen != u64::MAX && t.seen + old <= self.frame).map(|(k, t)| (t.seen, *k)).collect(); v.sort_unstable_by_key(|x| x.0); v.truncate(most); let n = v.len(); for (_, k) in v { self.drop_tex(k); } n
    }
    unsafe fn drop_tex(&mut self, k: [u32; 7]) {
        let Some(t) = self.texs.remove(&k) else { return }; self.quick.remove(&k); self.spans.remove(&k);
        for (_, x) in t.views { self.dev.destroy_image_view(x, None); } if t.im.view != vk::ImageView::null() { self.dev.destroy_image_view(t.im.view, None); } self.dev.destroy_image(t.im.img, None); pool::give(&self.dev, t.im.mem); self.pool_.free(&self.dev, t.im.img);
    }
    /// sel: four 3-bit GCN channel selects (0 zero, 1 one, 4..7 x..w)
    unsafe fn view(&self, img: vk::Image, fmt: vk::Format, sel: u32, asp: vk::ImageAspectFlags) -> R<vk::ImageView> {
        let c = |s: u32| match s & 7 { 0 => vk::ComponentSwizzle::ZERO, 1 => vk::ComponentSwizzle::ONE, 4 => vk::ComponentSwizzle::R, 5 => vk::ComponentSwizzle::G, 6 => vk::ComponentSwizzle::B, 7 => vk::ComponentSwizzle::A, _ => vk::ComponentSwizzle::IDENTITY };
        let m = if sel == 0x3ac { Default::default() } else { vk::ComponentMapping { r: c(sel), g: c(sel >> 3), b: c(sel >> 6), a: c(sel >> 9) } };
        self.dev.create_image_view(&vk::ImageViewCreateInfo::default().image(img).view_type(vk::ImageViewType::TYPE_2D).format(fmt).components(m).subresource_range(vk::ImageSubresourceRange { aspect_mask: asp, base_mip_level: 0, level_count: 1, base_array_layer: 0, layer_count: 1 }), None)
    }
    /// Gone once the GPU is done with everything recorded up to now.
    unsafe fn destroy(&mut self, i: Image) { self.grave.push((self.seq + 1, Some(i), vk::ImageView::null())); }
    unsafe fn bury(&mut self, all: bool) {
        if self.grave.is_empty() { return } let done = if all { u64::MAX } else { self.desk.0.lock().unwrap().done }; let (go, stay): (Vec<_>, Vec<_>) = std::mem::take(&mut self.grave).into_iter().partition(|x| x.0 <= done); self.grave = stay;
        for (_, i, v) in go { if v != vk::ImageView::null() { self.dev.destroy_image_view(v, None); } if let Some(i) = i { self.dev.destroy_image_view(i.view, None); self.dev.destroy_image(i.img, None); pool::give(&self.dev, i.mem); self.pool_.free(&self.dev, i.img); } }
    }
    /// Is this one of the surfaces the present draw goes into?
    fn attached(&self, k: (u64, i32)) -> bool { !self.inplace || self.into.1 == Some(k) || self.into.0.contains(&Some(k)) }
    fn skip(&mut self, why: &str) { let n = self.skips.entry(why.into()).or_insert(0); *n += 1; if *n == 1 { l!("RENDERER first skip: {why}"); } }

    /// pour: a depth surface the game's copy program writes to. All others are made without TRANSFER_DST: with it AMD keeps depth uncompressed in the general layout, and all drawing against it took up to five times as long
    /// (`bench.rs` on the second PC, 25 Dec 2026: 13.1 ms or 2.5 for the same 40 layers). NVIDIA does not care. D1_POUR=1: with it for all, as before, to compare.
    unsafe fn new_target(&mut self, (w, h): (u32, u32), fmt: vk::Format, pour: bool) -> R<Target> {
        let depth = fmt == vk::Format::D32_SFLOAT_S8_UINT; let pour = pour || self.pour_all;
        let u = vk::ImageUsageFlags::SAMPLED | vk::ImageUsageFlags::TRANSFER_SRC | if !depth || pour { vk::ImageUsageFlags::TRANSFER_DST } else { vk::ImageUsageFlags::empty() } | if depth { vk::ImageUsageFlags::DEPTH_STENCIL_ATTACHMENT } else { vk::ImageUsageFlags::COLOR_ATTACHMENT };
        even::MADE[0].fetch_add(1, Relaxed); let im = self.image(w, h, fmt, u)?;
        let att = if depth { self.view(im.img, fmt, 0x3ac, vk::ImageAspectFlags::DEPTH | vk::ImageAspectFlags::STENCIL)? } else { im.view };
        if depth { let a = vk::RenderingAttachmentInfo::default().image_view(att).image_layout(GEN).load_op(vk::AttachmentLoadOp::CLEAR).store_op(vk::AttachmentStoreOp::STORE).clear_value(vk::ClearValue { depth_stencil: vk::ClearDepthStencilValue { depth: 0.0, stencil: 0 } });
            self.rec.cmd_begin_rendering(&vk::RenderingInfo::default().render_area(vk::Rect2D { offset: Default::default(), extent: vk::Extent2D { width: w, height: h } }).layer_count(1).depth_attachment(&a).stencil_attachment(&a)); self.rec.cmd_end_rendering(); }
        else { self.rec.cmd_clear_color_image(im.img, GEN, &vk::ClearColorValue { float32: [0.0; 4] }, &[COLOR]) } self.barrier();
        Ok(Target { owed: None, pour, used: (w, h), att, stencil: 0, im, cmask: 0, clear: false, gen: 0, deep: 0, copies: HashMap::default(), sels: HashMap::default() })
    }
    unsafe fn drop_target(&mut self, t: Target) { let at = self.seq + 1; if t.att != t.im.view { self.grave.push((at, None, t.att)); } for (_, v) in t.sels { self.grave.push((at, None, v)); } for (_, (c, _)) in t.copies { self.destroy(c); } self.destroy(t.im); }
    /// How large this surface really is, if a shader has read it yet.
    fn fit(&self, k: (u64, i32), asked: (u32, u32)) -> Option<(u32, u32)> { if self.refits.get(&k).is_some_and(|n| *n >= 8) { return None } self.fits.get(&k)?.iter().filter(|f| pads(asked.0, f.0) && pads(asked.1, f.1)).max().copied() }
    /// A shader reads the surface as w x h: is that its size without padding? Then it will be made so when it is drawn into the next time.
    fn learn(&mut self, k: (u64, i32), w: u32, h: u32) { let u = self.targets[&k].used; if self.fitting && pads(u.0, w) && pads(u.1, h) { let f = self.fits.entry(k).or_default(); if !f.contains(&(w, h)) { f.push((w, h)); } } }

    unsafe fn target(&mut self, addr: u64, w: u32, h: u32, fmt: vk::Format, cmask: u64) -> R<(u64, i32)> {
        if cmask != 0 { self.cmasks.insert(cmask, ()); } let k = (addr, fmt.as_raw()); if let Some(i) = self.loans.iter().position(|l| l.dst == k) { if self.whole || self.targets.get(&k).is_some_and(|t| t.clear) { self.forgive(i); } else { self.repay(k); } } let asked = (w, h); let (w, h) = asked;
        // The game takes the same memory for pictures of several sizes in turn: each size is a picture of its own here, the others wait on the shelf. Sizes that differ by padding alone are the same picture.
        // The console pads a surface (1600x928) that shaders then read by its true size (1600x900); Vulkan needs that very size, so ours is made as large as it gets read (`fits`). Before, every such read took a
        // copy with two full stops of the GPU, 79 a frame in a match, most of them tiny: with the game's own copies 21 of the second PC's 60 ms a picture (25 Dec 2026).
        while let Some(from) = self.lending.iter().find(|x| x.1 == k).map(|x| x.0) { self.come_back(from); } self.owing(k); let mut wipe = false; let fit = self.fit(k, asked);
        if let Some((used, im)) = self.targets.get(&k).map(|t| (t.used, (t.im.w, t.im.h))) { let one = kindred(used, asked);
            if !one { self.end_pass(); let mut t = self.targets.remove(&k).unwrap(); wipe = std::mem::take(&mut t.clear); let depth = t.stencil != 0; if let Some(o) = self.shelf.insert((k, used), t) { self.drop_target(o); }
                // Not there by this size, but by one that differs in padding alone: that picture (large enough, the latest). A HUD piece drawn as 384x160 and then as 384x192 was put away as the second and missed as the first:
                // two surfaces made and thrown away a frame, 13,550 in one match on the second PC, half a millisecond each (25 Dec 2026). `shelf 0` on the live link: as before.
                let name = if self.shelf.contains_key(&(k, asked)) || SHELF.load(Relaxed) == 0 { asked } else { self.shelf.iter().filter(|((q, u), t)| *q == k && kindred(*u, asked) && t.im.w >= w && t.im.h >= h && fit.is_none_or(|f| f == (t.im.w, t.im.h))).max_by_key(|(_, t)| t.gen).map_or(asked, |((_, u), _)| *u) };
                if let Some(mut t) = self.shelf.remove(&(k, name)) { t.clear |= wipe; if fit.is_some_and(|f| f != (t.im.w, t.im.h)) { self.drop_target(t); } else { self.targets.insert(k, t); } } if depth { self.seen.1 = usize::MAX; }
                // Still none: 183,000 surfaces of the HUD were made and thrown away in the user's two and a half hours for this (30 Dec 2026). One that is put away and really is large enough becomes the new one: emptied, and with nothing of its old life, so the picture is the same.
                if !depth && fmt != vk::Format::D32_SFLOAT_S8_UINT && !self.targets.contains_key(&k) && SIZES.load(Relaxed) == 1 { let name = stand_in(self.shelf.iter().filter(|((q, _), _)| *q == k).map(|((_, u), t)| (*u, (t.im.w, t.im.h), t.gen)), asked, fit);
                    if let Some(t) = name.and_then(|n| self.shelf.remove(&(k, n))) { self.begin(); self.barrier_if(); self.rec.cmd_clear_color_image(t.im.img, GEN, &vk::ClearColorValue { float32: [0.0; 4] }, &[COLOR]); self.barrier(); let clear = wipe | self.early.remove(&cmask); self.targets.insert(k, Target { owed: None, used: asked, stencil: 0, cmask: 0, clear, gen: 0, deep: 0, ..t }); } } }
            else if fit.map_or(im.0 < w || im.1 < h, |f| f != im) { self.end_pass(); let to = fit.unwrap_or((w.max(im.0), h.max(im.1))); let n = self.refits.entry(k).or_insert(0); *n += 1; if *n == 8 { l!("RENDERER {addr:#x} keeps changing size: left padded"); }
                let depth = fmt == vk::Format::D32_SFLOAT_S8_UINT; let new = self.new_target(to, fmt, self.pours.contains(&k))?; let old = self.targets.remove(&k).unwrap(); let l = vk::ImageSubresourceLayers { aspect_mask: if depth { vk::ImageAspectFlags::DEPTH | vk::ImageAspectFlags::STENCIL } else { vk::ImageAspectFlags::COLOR }, layer_count: 1, ..Default::default() };
                if !depth || new.pour /* else it begins empty: once for each surface, and what is drawn next begins with a clear */ { self.barrier(); self.rec.cmd_copy_image(old.im.img, GEN, new.im.img, GEN, &[vk::ImageCopy { src_subresource: l, dst_subresource: l, extent: vk::Extent3D { width: to.0.min(im.0), height: to.1.min(im.1), depth: 1 }, ..Default::default() }]); self.barrier(); }
                l!("RENDERER target {addr:#x} {fmt:?} from {}x{} to {}x{}", im.0, im.1, to.0, to.1); self.targets.insert(k, Target { used: old.used, stencil: old.stencil, cmask: old.cmask, clear: old.clear, gen: old.gen, deep: old.deep, ..new }); self.drop_target(old); } }
        if !self.targets.contains_key(&k) {
            let (w, h) = fit.unwrap_or(asked); let mut t = self.new_target((w, h), fmt, self.pours.contains(&k))?; t.clear = wipe | self.early.remove(&cmask); self.targets.insert(k, t); l!("RENDERER target {addr:#x} {w}x{h} {fmt:?}");
        }
        let early = cmask != 0 && self.early.remove(&cmask); // cleared before it was attached, or while attached in another format
        let t = self.targets.get_mut(&k).unwrap(); t.cmask = cmask; t.used = asked; if early { t.clear = true; } self.owing(k); Ok(k)
    }
    /// Most copies are only read while their original still looks the same: then the original can be read, and no copy is needed (nor its two full stops of the GPU). That it is so shows only afterwards; so each pair is
    /// watched first, and copied as always, until nobody wanted the copy later than that for 60 times in a row (twice as many after each mistake). If somebody does all the same, they get the original as it is by then, once, and the pair is copied again.
    fn stale(&self, l: &Loan) -> bool { self.targets.get(&l.src).is_none_or(|t| (if t.im.fmt == vk::Format::D32_SFLOAT_S8_UINT { t.deep } else { t.gen }) != l.gen || t.clear || t.owed.is_some()) }
    /// The copy is overwritten altogether: nobody can want it any more.
    fn forgive(&mut self, i: usize) { let l = self.loans.swap_remove(i); let e = self.trust.entry((l.src, l.dst)).or_insert((0, 0)); if !l.missed { e.0 += 1; } }
    /// Somebody wanted it after its original changed.
    fn missed(&mut self, i: usize) { let (p, real) = { let l = &mut self.loans[i]; if std::mem::replace(&mut l.missed, true) { return } ((l.src, l.dst), l.real) }; let e = self.trust.entry(p).or_insert((0, 0)); e.0 = 0; if !real { e.1 += 1; LENT[1].fetch_add(1, Relaxed); l!("RENDERER copy {:x} of {:x} was needed after all ({})", p.1.0, p.0.0, e.1); } }
    /// The copy itself is needed: something is drawn over a part of it, or it is copied on.
    unsafe fn repay(&mut self, q: (u64, i32)) {
        let Some(i) = self.loans.iter().position(|l| l.dst == q) else { return }; if self.stale(&self.loans[i]) { self.missed(i); self.loans.swap_remove(i); return } let l = self.loans.swap_remove(i); if l.real { return }
        let (Some(a), Some(b)) = (self.targets.get(&l.src).map(|t| (t.im.img, t.im.w, t.im.h, t.im.fmt)), self.targets.get(&q).map(|t| t.im.img)) else { return }; let s = vk::ImageSubresourceLayers { aspect_mask: if a.3 == vk::Format::D32_SFLOAT_S8_UINT { vk::ImageAspectFlags::DEPTH } else { vk::ImageAspectFlags::COLOR }, layer_count: 1, ..Default::default() };
        self.begin(); self.barrier_if(); self.rec.cmd_copy_image(a.0, GEN, b, GEN, &[vk::ImageCopy { src_subresource: s, dst_subresource: s, extent: vk::Extent3D { width: a.1, height: a.2, depth: 1 }, ..Default::default() }]); self.barrier();
    }
    /// Now this one is drawn into or read: do the clear that was put off.
    unsafe fn owing(&mut self, k: (u64, i32)) {
        if !self.lending.is_empty() { self.come_back(k); }
        let Some(t) = self.targets.get_mut(&k) else { return }; let Some((w, cf)) = t.owed.take() else { return }; if t.clear { return } let (i, f) = (t.im.img, t.im.fmt); PAID.fetch_add(1, Relaxed); self.begin(); self.barrier_if(); if flow() { l!("FLOW clear {:x}/{} after all", k.0, k.1); }
        self.rec.cmd_clear_color_image(i, GEN, &clear_value(f, w, cf), &[COLOR]); self.barrier();
    }
    /// The game paints in its scratch memory (the ESRAM) and copies every result out. Where the original is wiped next, nobody needs two of them: the two surfaces change images, and what now lies under the original is old.
    /// `lending` remembers that; whoever wants the original after all, or writes to the new one first, gets it copied back before (`come_back`). Then that pair is copied as before for a while, twice as long each time (1 to 64 seconds); a wipe, as hoped, ends the count. (Two cases for good was too strict: loading a match alone brought those.) `over 0/1` on the live link.
    unsafe fn hand_over(&mut self, k: (u64, i32), q: (u64, i32)) -> bool {
        if self.backs.get(&(k, q)).is_some_and(|b| self.frame < b.1) { return false } self.end_pass(); for l in self.loans.iter_mut().filter(|l| l.src == k) { l.gen = u64::MAX; } let Some(mut x) = self.targets.remove(&k) else { return false };
        { let y = self.targets.get_mut(&q).unwrap(); std::mem::swap(&mut x.im, &mut y.im); std::mem::swap(&mut x.att, &mut y.att); std::mem::swap(&mut x.sels, &mut y.sels); self.gen += 1; y.gen = self.gen; y.deep = self.gen; }
        self.targets.insert(k, x); self.lending.push((k, q, self.gen)); HANDED[0].fetch_add(1, Relaxed); true
    }
    unsafe fn come_back(&mut self, k: (u64, i32)) {
        let Some(i) = self.lending.iter().position(|x| x.0 == k) else { return }; let (_, q, gen) = self.lending.swap_remove(i); let Some(t) = self.targets.get(&k) else { return }; if t.clear || t.owed.is_some() { return } /* wiped anyway */ let to = (t.im.img, t.im.w, t.im.h);
        { let now = self.frame; let b = self.backs.entry((k, q)).or_insert((0, 0)); b.0 += 1; b.1 = now + (15 << b.0.min(7)); } HANDED[1].fetch_add(1, Relaxed); if flow() { l!("FLOW back {:x}/{} from {:x}", k.0, k.1, q.0); }
        let Some(from) = self.targets.get(&q).filter(|o| o.gen == gen && (o.im.w, o.im.h) == (to.1, to.2)).map(|o| o.im.img) else { return self.skip("a picture handed over is gone") }; let l = vk::ImageSubresourceLayers { aspect_mask: vk::ImageAspectFlags::COLOR, layer_count: 1, ..Default::default() };
        self.begin(); self.barrier_if(); self.rec.cmd_copy_image(from, GEN, to.0, GEN, &[vk::ImageCopy { src_subresource: l, dst_subresource: l, extent: vk::Extent3D { width: to.1, height: to.2, depth: 1 }, ..Default::default() }]); self.barrier();
    }
    /// The console clears a surface by filling its (tiny) compression data; the colour itself is in registers.
    unsafe fn fast_clear(&mut self, k: (u64, i32), words: [u32; 2], cf: u32) {
        if !self.targets[&k].clear { return } let st = self.staging(); self.gen += 1; let g = self.gen;
        // The same memory may be in use in several formats, each an image of its own here: wipe them all, the current one counting as the latest. The others only when somebody uses them (`owing`): it was a dozen full-screen clears a frame that nobody looked at. `lazy 0` on the live link: all at once.
        let all: Vec<_> = self.targets.iter().filter(|(q, t)| q.0 == k.0 && (t.clear || **q == k) && t.im.fmt != vk::Format::D32_SFLOAT_S8_UINT).map(|(q, t)| (*q, t.im.img, t.im.fmt)).collect(); self.begin(); self.barrier_if();
        if !self.lending.is_empty() { let b = &mut self.backs; self.lending.retain(|x| { let wiped = all.iter().any(|a| a.0 == x.0); if wiped { b.remove(&(x.0, x.1)); } !wiped }); }
        for (q, i, f) in all { if q != k && LAZY.load(Relaxed) == 1 { let t = self.targets.get_mut(&q).unwrap(); t.owed = Some((words, cf)); t.clear = false; t.gen = g - 1; OWED.fetch_add(1, Relaxed); continue } self.targets.get_mut(&q).unwrap().owed = None; if flow() { l!("FLOW clear {:x}/{} {}x{}", q.0, q.1, self.targets[&q].im.w, self.targets[&q].im.h); } if st { l!("WIPED {:#x} {f:?} words {words:x?}", q.0); } self.rec.cmd_clear_color_image(i, GEN, &clear_value(f, words, cf), &[COLOR]); let t = self.targets.get_mut(&q).unwrap(); t.clear = false; t.gen = if q == k { g } else { g - 1 }; }
        self.gen += 1; let g = self.gen; self.targets.get_mut(&k).unwrap().gen = g; self.targets.get_mut(&k).unwrap().deep = g; self.barrier();
    }

    unsafe fn sampler(&mut self, s: [u32; 4]) -> vk::Sampler {
        if let Some(x) = self.samplers.get(&s) { return *x }
        use vk::SamplerAddressMode as A; let am = [A::REPEAT, A::MIRRORED_REPEAT, A::CLAMP_TO_EDGE, A::CLAMP_TO_EDGE, A::CLAMP_TO_EDGE, A::CLAMP_TO_EDGE, A::CLAMP_TO_BORDER, A::CLAMP_TO_BORDER]; let fl = |v: u32| if v & 1 == 1 { vk::Filter::LINEAR } else { vk::Filter::NEAREST };
        let ci = vk::SamplerCreateInfo::default().mag_filter(fl(s[2] >> 20)).min_filter(fl(s[2] >> 22)).mipmap_mode(if s[2] >> 26 & 3 == 2 { vk::SamplerMipmapMode::LINEAR } else { vk::SamplerMipmapMode::NEAREST })
            .address_mode_u(am[(s[0] & 7) as usize]).address_mode_v(am[(s[0] >> 3 & 7) as usize]).address_mode_w(am[(s[0] >> 6 & 7) as usize]).border_color(vk::BorderColor::FLOAT_TRANSPARENT_BLACK)
            .min_lod((s[1] & 0xfff) as f32 / 256.0).max_lod(if s[2] >> 26 & 3 == 0 { 0.0 } else { (s[1] >> 12 & 0xfff) as f32 / 256.0 }).mip_lod_bias(((s[2] << 18) as i32 >> 18) as f32 / 256.0);      // which levels may be read, as the game asks: left out until 27 Dec 2026
        let x = self.dev.create_sampler(&ci, None).unwrap_or_default(); self.samplers.insert(s, x); x
    }
    unsafe fn blank(&mut self, ty: u32) -> vk::ImageView {
        if let Some(v) = self.blank.get(&ty) { return *v }
        use vk::ImageViewType as V; let (it, vt, layers, fl) = match ty { 8 => (vk::ImageType::TYPE_1D, V::TYPE_1D, 1, Default::default()), 10 => (vk::ImageType::TYPE_3D, V::TYPE_3D, 1, Default::default()), 11 => (vk::ImageType::TYPE_2D, V::CUBE, 6, vk::ImageCreateFlags::CUBE_COMPATIBLE), 12 => (vk::ImageType::TYPE_1D, V::TYPE_1D_ARRAY, 1, Default::default()), 13 => (vk::ImageType::TYPE_2D, V::TYPE_2D_ARRAY, 1, Default::default()), _ => (vk::ImageType::TYPE_2D, V::TYPE_2D, 1, Default::default()) };
        let f = vk::Format::R8G8B8A8_UNORM; let r = (|| -> R<vk::ImageView> {
            let i = self.dev.create_image(&vk::ImageCreateInfo::default().image_type(it).format(f).extent(vk::Extent3D { width: 1, height: 1, depth: 1 }).mip_levels(1).array_layers(layers).samples(vk::SampleCountFlags::TYPE_1).usage(vk::ImageUsageFlags::SAMPLED | vk::ImageUsageFlags::TRANSFER_DST).flags(fl), None)?;
            let q = self.dev.get_image_memory_requirements(i); let m = self.dev.allocate_memory(&vk::MemoryAllocateInfo::default().allocation_size(q.size).memory_type_index(self.mem_type(q.memory_type_bits, vk::MemoryPropertyFlags::DEVICE_LOCAL).unwrap_or(0)), None)?; self.dev.bind_image_memory(i, m, 0)?;
            self.begin(); self.layout(i, vk::ImageAspectFlags::COLOR, vk::ImageLayout::UNDEFINED, GEN); self.rec.cmd_clear_color_image(i, GEN, &vk::ClearColorValue { float32: [0.0; 4] }, &[vk::ImageSubresourceRange { layer_count: layers, ..COLOR }]); self.barrier();
            self.dev.create_image_view(&vk::ImageViewCreateInfo::default().image(i).view_type(vt).format(f).subresource_range(vk::ImageSubresourceRange { layer_count: layers, ..COLOR }), None) })().unwrap_or_default();
        self.blank.insert(ty, r); r
    }
    /// A picture for this texture: the image of an old one of the same size and kind that nothing has drawn with for a while, or a new one in memory of our own pool. True: it has never been used.
    /// (Destiny streams about 170 a second into new places, and a laptop's driver took 0.35 ms to make each.)
    unsafe fn picture(&mut self, key: [u32; 7], (w, h): (u32, u32), fmt: vk::Format, n: u32) -> Option<bool> {
        while let Some(k) = self.stale.get_mut(&(w, h, fmt.as_raw(), n)).and_then(|v| v.pop()) {
            if !self.texs.get(&k).is_some_and(|t| t.seen != u64::MAX && t.seen + self.again.2 < self.frame) { continue } let mut t = self.texs.remove(&k).unwrap(); self.quick.remove(&k); self.spans.remove(&k); t.hash = 0; t.seen = u64::MAX; self.texs.insert(key, t); self.again.0 += 1; return Some(false) }
        self.again.1 += 1; let _pc = prof::scope(14); let img = self.dev.create_image(&vk::ImageCreateInfo::default().image_type(vk::ImageType::TYPE_2D).format(fmt).extent(vk::Extent3D { width: w, height: h, depth: 1 }).mip_levels(n).array_layers(1).samples(vk::SampleCountFlags::TYPE_1).usage(vk::ImageUsageFlags::SAMPLED | vk::ImageUsageFlags::TRANSFER_DST), None).ok()?;
        let (mem, size) = self.home(img, false).ok()?;
        self.texs.insert(key, Tex { im: Image { img, mem, view: vk::ImageView::null(), w, h, fmt, size }, hash: 0, seen: u64::MAX, views: HashMap::default() }); Some(true)
    }
    /// A texture with mip levels. Only levels first..=last may be read: the game streams textures and leaves the sharper ones unloaded.
    unsafe fn mipped(&mut self, addr: u64, (w, h): (u32, u32), (df, nf): (u32, u32), (fmt, bpe, blk): (vk::Format, u32, u32), tile: u32, first: u32, last: u32, sel: u32) -> Option<vk::ImageView> {
        let key = [(addr >> 8) as u32, (addr >> 40) as u32 | df << 8 | nf << 16, w | h << 16, tile, first | last << 8, 0, 3]; let k = (tile, bpe, blk, w, h, last + 1); let b = bpe as usize;
        if self.texs.get(&key).is_some_and(|x| x.seen == self.frame) { return self.mip_view(key, fmt, sel) }
        // One that has not changed for a second is looked at every fourth frame only, after three seconds every eighth (a quarter second, as Project Tiger does), each at its own turn: 64 samples of a thousand textures are 64,000 waits for memory.
        let mut late = false; if let (Some(q), Some(x)) = (self.quick.get(&key), self.texs.get_mut(&key)) { if x.seen != u64::MAX { let (skip, near) = unlooked(self.frame, x.seen, q.1, (key[0] ^ key[0] >> 7) as u64, beats()); if skip && (near || BACK[0].load(Relaxed) == 0) { x.seen = self.frame; return self.mip_view(key, fmt, sel) } late = skip; } }
        // Still the same by its samples: the list of its levels is not needed then.
        let mut known = None; if let (Some(&(lo, hi)), true) = (self.spans.get(&key), self.texs.contains_key(&key)) { let bytes = { std::slice::from_raw_parts(cpu(addr + lo as u64, hi - lo)? as *const u8, hi - lo) }; let sum = { let _p = prof::scope(12); self.sum(key, bytes) }; known = Some(sum); let x = self.texs.get_mut(&key).unwrap(); if x.hash == sum { x.seen = self.frame; return self.mip_view(key, fmt, sel) } if late && BACK[1].fetch_add(1, Relaxed) < 40 { l!("RENDERER another texture at {addr:#x}, {w}x{h} format {df}/{nf}, not drawn with for {} pictures: before, the old one was shown", self.frame - x.seen); } }
        let mut lv = Vec::new(); for m in first..=last { lv.push(tile::level(k, m)?); } let (lo, hi) = match self.spans.get(&key) { Some(v) => *v, None => { let lo = lv.iter().filter_map(|l| l.0.iter().min()).min().copied()? as usize; let hi = lv.iter().filter_map(|l| l.0.iter().max()).max().copied()? as usize + b; self.spans.insert(key, (lo, hi)); (lo, hi) } };
        let bytes = std::slice::from_raw_parts(cpu(addr + lo as u64, hi - lo)? as *const u8, hi - lo); let fresh = self.texs.get(&key).is_some_and(|x| x.seen == self.frame); let sum = if fresh { 0 } else { match known { Some(s) => s, None => self.sum(key, bytes) } }; if let Some(x) = self.texs.get_mut(&key) { x.seen = self.frame; }
        let n = last - first + 1; let (tw, th) = ((w >> first).max(1), (h >> first).max(1));
        if !fresh && self.texs.get(&key).map(|x| x.hash) != Some(sum) {
            let len: usize = lv.iter().map(|l| (l.0.len() * b + 255) & !255).sum(); if len + 4096 > UP_SEG { return None } if self.up_off + len + 512 > self.up_end() { self.roll(); }
            // Filled ahead of the portion, not in the middle of it: about six a frame, and each ended the pass that was open and began it again (a full stop of the GPU on both sides). Within one frame a texture's contents are looked at
            // once and a portion never spans two, so nothing before it in the portion can want the old picture.
            let ahead = AHEAD.load(Relaxed) == 1; let mut new = false;
            // One of the same size and kind that nothing has drawn with for a while gives its image to the new one: Destiny streams about 170 a second into new places, and a laptop's driver took 0.35 ms to make each.
            let kind = (tw, th, fmt.as_raw(), n.min(32 - tw.max(th).leading_zeros())); if !self.texs.contains_key(&key) { while let Some(k) = self.stale.get_mut(&kind).and_then(|v| v.pop()) {
                if !self.texs.get(&k).is_some_and(|t| t.seen != u64::MAX && t.seen + self.again.2 < self.frame) { continue } let mut t = self.texs.remove(&k).unwrap(); self.quick.remove(&k); self.spans.remove(&k); t.hash = 0; t.seen = u64::MAX; self.texs.insert(key, t); self.again.0 += 1; break } }
            if !self.texs.contains_key(&key) {
                self.again.1 += 1; let _pc = prof::scope(14); let img = self.dev.create_image(&vk::ImageCreateInfo::default().image_type(vk::ImageType::TYPE_2D).format(fmt).extent(vk::Extent3D { width: tw, height: th, depth: 1 }).mip_levels(n.min(32 - tw.max(th).leading_zeros())).array_layers(1).samples(vk::SampleCountFlags::TYPE_1).usage(vk::ImageUsageFlags::SAMPLED | vk::ImageUsageFlags::TRANSFER_DST), None).ok()?;
                let (mem, size) = self.home(img, false).ok()?;
                if ahead { new = true; } else { self.begin(); let all = vk::ImageSubresourceRange { level_count: vk::REMAINING_MIP_LEVELS, ..COLOR }; self.rec.cmd_pipeline_barrier(vk::PipelineStageFlags::ALL_COMMANDS, vk::PipelineStageFlags::ALL_COMMANDS, Default::default(), &[], &[], &[vk::ImageMemoryBarrier::default().image(img).old_layout(vk::ImageLayout::UNDEFINED).new_layout(GEN).src_queue_family_index(vk::QUEUE_FAMILY_IGNORED).dst_queue_family_index(vk::QUEUE_FAMILY_IGNORED).subresource_range(all).src_access_mask(vk::AccessFlags::MEMORY_WRITE).dst_access_mask(vk::AccessFlags::MEMORY_READ | vk::AccessFlags::MEMORY_WRITE)]); }
                if self.testing { l!("RENDERER texture {addr:#x} {w}x{h} format {df}/{nf} tile {tile} levels {first}..{last}"); } self.texs.insert(key, Tex { im: Image { img, mem, view: vk::ImageView::null(), w: tw, h: th, fmt, size }, hash: 0, seen: u64::MAX, views: HashMap::default() });
            }
            let mut cp = Vec::new(); for (i, l) in lv.iter().take((32 - tw.max(th).leading_zeros()) as usize).enumerate() { let o = (self.up_off + 255) & !255; self.up_off = o + l.0.len() * b; tile::later(b, l.clone(), lo, bytes, self.up.add(o));
                cp.push(vk::BufferImageCopy { buffer_offset: o as u64, buffer_row_length: l.1 * blk, buffer_image_height: l.2 * blk, image_subresource: vk::ImageSubresourceLayers { aspect_mask: vk::ImageAspectFlags::COLOR, mip_level: i as u32, layer_count: 1, ..Default::default() }, image_extent: vk::Extent3D { width: (tw >> i).max(1), height: (th >> i).max(1), depth: 1 }, ..Default::default() }); }
            let x = self.texs.get_mut(&key).unwrap(); x.hash = sum; x.seen = self.frame; let img = x.im.img; self.begin(); if ahead { UPS.fetch_add(1, Relaxed); self.ahead.push(scribe::Up { img, new, from: self.up_buf, parts: cp }); } else { self.barrier_if(); self.rec.cmd_copy_buffer_to_image(self.up_buf, img, GEN, &cp); self.barrier(); }
        }
        self.mip_view(key, fmt, sel)
    }
    /// The hash of a texture's memory. One that has been still for 4 frames is only sampled, and checked in full every 8th frame, after 4 seconds every 64th.
    /// Small ones of a single level are always checked in full: font sheets get new letters all the time, and text flickered or lacked letters for two seconds. Not the block-compressed ones (formats 35 to 41): letters are never painted into those, and they were 8 of the 10 MB read every step.
    fn sum(&mut self, key: [u32; 7], b: &[u8]) -> u64 {
        let letters = key[6] == 0 && !(35..=41).contains(&(key[1] >> 20 & 0x3f)); let pages = !letters && b.len() > 128 << 10; let few = hash_few(b, if key[6] == 3 { 16 } else { 64 }); let old = self.texs.get(&key).map(|x| x.hash); if let (Some(h), Some(&(q, t))) = (old, self.quick.get(&key)) { let every = if letters && b.len() <= 2 << 20 { 1 } else { let b = beats(); if self.frame > t + 120 * b { 64 * b } else { 8 * b } }; if q == few && self.frame > t + 4 && (self.frame + (key[0] ^ key[0] >> 7) as u64) % every != 0 { return h } }
        prof::weigh(|| format!("{} {}x{} format {:x} at {:x}", if key[6] == 0 { "single" } else { "levels" }, if key[6] == 0 { (key[2] & 0x3fff) + 1 } else { key[2] & 0xffff }, if key[6] == 0 { (key[2] >> 14 & 0x3fff) + 1 } else { key[2] >> 16 }, if key[6] == 0 { key[1] >> 20 & 0x3f } else { key[1] >> 8 & 0xff }, key[0]), if pages { b.len() / 128 } else { b.len() });
        let h = if pages { hash_pages(b) } else { hash(b) }; if old != Some(h) || !self.quick.contains_key(&key) { self.quick.insert(key, (few, self.frame)); } h
    }
    unsafe fn mip_view(&mut self, key: [u32; 7], fmt: vk::Format, sel: u32) -> Option<vk::ImageView> {
        if let Some(v) = self.texs[&key].views.get(&sel) { return Some(*v) }
        let c = |s: u32| match s & 7 { 0 => vk::ComponentSwizzle::ZERO, 1 => vk::ComponentSwizzle::ONE, 4 => vk::ComponentSwizzle::R, 5 => vk::ComponentSwizzle::G, 6 => vk::ComponentSwizzle::B, 7 => vk::ComponentSwizzle::A, _ => vk::ComponentSwizzle::IDENTITY };
        let v = self.dev.create_image_view(&vk::ImageViewCreateInfo::default().image(self.texs[&key].im.img).view_type(vk::ImageViewType::TYPE_2D).format(fmt).components(vk::ComponentMapping { r: c(sel), g: c(sel >> 3), b: c(sel >> 6), a: c(sel >> 9) }).subresource_range(vk::ImageSubresourceRange { level_count: vk::REMAINING_MIP_LEVELS, ..COLOR }), None).ok()?;
        self.texs.get_mut(&key).unwrap().views.insert(sel, v); Some(v)
    }
    /// How many levels of a cube are taken over. Reflections of dull surfaces are read from the smaller, blurred ones; with only the largest there every floor was a mirror (the user, 27 Dec 2026).
    fn levels(ty: u32, w: u32, mips: u32) -> u32 { if ty == 11 { mips.min(32 - w.leading_zeros()) } else { 1 } }
    /// A volume or cube the GPU painted slice by slice (Destiny makes its colour grading table this way): the slices stacked into one image.
    unsafe fn drawn_volume(&mut self, addr: u64, w: u32, h: u32, n: u32, ty: u32, sel: u32) -> Option<vk::ImageView> {
        let latest = |me: &Self, z: u32| me.targets.iter().filter(|(k, _)| k.0 == addr | (z as u64) << 48).max_by_key(|(_, t)| t.gen).map(|(k, t)| (*k, t.gen)); latest(self, 1)?; for z in 0..n { if let Some((k, _)) = latest(self, z) { self.owing(k); } } let first = latest(self, 0)?;
        let parts: Vec<_> = (0..n).map(|z| latest(self, z)).collect(); let gen = parts.iter().flatten().map(|p| p.1).max()?; let fmt = self.targets[&first.0].im.fmt; let key = [addr as u32, (addr >> 32) as u32, w | h << 16, n, ty, fmt.as_raw() as u32, 2];
        let (d, layers) = if ty == 10 { (n, 1) } else { (1, n) };
        if !self.texs.contains_key(&key) {
            let _pc = prof::scope(14); let img = self.dev.create_image(&vk::ImageCreateInfo::default().image_type(if ty == 10 { vk::ImageType::TYPE_3D } else { vk::ImageType::TYPE_2D }).format(fmt).extent(vk::Extent3D { width: w, height: h, depth: d }).mip_levels(1).array_layers(layers).samples(vk::SampleCountFlags::TYPE_1).usage(vk::ImageUsageFlags::SAMPLED | vk::ImageUsageFlags::TRANSFER_DST).flags(if ty == 11 { vk::ImageCreateFlags::CUBE_COMPATIBLE } else { Default::default() }), None).ok()?;
            let (mem, size) = self.home(img, true).ok()?;
            self.begin(); self.layout(img, vk::ImageAspectFlags::COLOR, vk::ImageLayout::UNDEFINED, GEN); self.texs.insert(key, Tex { im: Image { img, mem, view: vk::ImageView::null(), w, h, fmt, size }, hash: 0, seen: u64::MAX, views: HashMap::default() }); l!("RENDERER painted volume {addr:#x} {w}x{h}x{n} {fmt:?}");
        }
        if self.texs[&key].hash != gen {
            let dst = self.texs[&key].im.img; if flow() { l!("FLOW volume {addr:x} {w}x{h}x{n}"); } self.begin(); self.barrier_if();
            for (z, p) in parts.iter().enumerate() { let Some((k, _)) = p else { continue }; let t = &self.targets[k].im; if t.fmt != fmt { continue } let l = |a: u32| vk::ImageSubresourceLayers { aspect_mask: vk::ImageAspectFlags::COLOR, layer_count: 1, base_array_layer: a, ..Default::default() };
                self.rec.cmd_copy_image(t.img, GEN, dst, GEN, &[vk::ImageCopy { src_subresource: l(0), dst_subresource: l(if ty == 10 { 0 } else { z as u32 }), dst_offset: vk::Offset3D { x: 0, y: 0, z: if ty == 10 { z as i32 } else { 0 } }, extent: vk::Extent3D { width: w.min(t.w), height: h.min(t.h), depth: 1 }, ..Default::default() }]); }
            self.barrier(); self.texs.get_mut(&key).unwrap().hash = gen;
        }
        self.volume_view(key, ty, sel, 0)
    }
    unsafe fn volume_view(&mut self, key: [u32; 7], ty: u32, sel: u32, first: u32) -> Option<vk::ImageView> {
        let one = ONECUBE.load(Relaxed); let sel = sel | (one as u32) << 31; if let Some(v) = self.texs[&key].views.get(&sel) { return Some(*v) }
        let c = |s: u32| match s & 7 { 0 => vk::ComponentSwizzle::ZERO, 1 => vk::ComponentSwizzle::ONE, 4 => vk::ComponentSwizzle::R, 5 => vk::ComponentSwizzle::G, 6 => vk::ComponentSwizzle::B, 7 => vk::ComponentSwizzle::A, _ => vk::ComponentSwizzle::IDENTITY };
        let v = self.dev.create_image_view(&vk::ImageViewCreateInfo::default().image(self.texs[&key].im.img).view_type(if ty == 10 { vk::ImageViewType::TYPE_3D } else { vk::ImageViewType::CUBE }).format(self.texs[&key].im.fmt).components(vk::ComponentMapping { r: c(sel), g: c(sel >> 3), b: c(sel >> 6), a: c(sel >> 9) })
            .subresource_range(vk::ImageSubresourceRange { layer_count: if ty == 10 { 1 } else { 6 }, base_mip_level: first, level_count: if one { 1 } else { vk::REMAINING_MIP_LEVELS }, ..COLOR }), None).ok()?; self.texs.get_mut(&key).unwrap().views.insert(sel, v); Some(v)
    }
    /// 3D textures (type 10, such as colour tables) and cubes (type 11). Contents are checked for changes once per frame.
    unsafe fn volume(&mut self, t: [u32; 8]) -> Option<vk::ImageView> {
        let ty = t[3] >> 28; let addr = (t[0] as u64 | (t[1] as u64 & 0xff) << 32) << 8; let (w, h) = ((t[2] & 0x3fff) + 1, (t[2] >> 14 & 0x3fff) + 1); let (df, nf, sel, tile, mips) = (t[1] >> 20 & 0x3f, t[1] >> 26 & 15, t[3] & 0xfff, t[3] >> 20 & 31, (t[3] >> 16 & 15) + 1);
        let n = if ty == 10 { (t[4] & 0x1fff) + 1 } else { 6 }; let many = Self::levels(ty, w.max(h), mips); let first = if ty == 11 { (t[3] >> 12 & 15).min(many - 1) } else { 0 }; let key = [t[0], t[1], t[2], t[3] & if ty == 11 { 0xf1ff_f000 } else { 0xf1f0_0000 }, n, 1, 0];
        if let Some(v) = self.drawn_volume(addr, w, h, n, ty, sel) { return Some(v) }
        if !self.texs.contains_key(&key) { even::MADE[2].fetch_add(1, Relaxed); l!("RENDERER volume type {ty} {addr:#x} {w}x{h}x{n} format {df}/{nf} tile {tile} mips {mips} words {t:x?} drawn {}", self.targets.keys().any(|k| k.0 == addr)); }
        let (fmt, bpe, blk) = tex_format(df, nf)?; let mut maps = Vec::new(); let mut size = 0; for m in first..many { let (s, v) = tile::volume((ty == 10, tile, bpe, blk, w, h, n, mips), m)?; size = s; maps.push(v); } let src = cpu(addr, size)?; let bytes = std::slice::from_raw_parts(src as *const u8, size); let b = bpe as usize;
        let fresh = self.texs.get(&key).is_some_and(|x| x.seen == self.frame); let sum = if fresh { 0 } else { self.sum(key, bytes) }; if let Some(x) = self.texs.get_mut(&key) { x.seen = self.frame; }
        if !fresh && self.texs.get(&key).map(|x| x.hash) != Some(sum) {
            let len: usize = maps.iter().map(|m| (m.len() * b + 255) & !255).sum(); if len + 4096 > UP_SEG { return None } if self.up_off + len + 256 > self.up_end() { self.roll(); }
            let (d, layers) = if ty == 10 { (n, 1) } else { (1, 6) };
            // Filled in whole below, after a full stop of the chip, exactly as when the game changes one in its place.
            if HEIRS[0].load(Relaxed) == 1 && !self.texs.contains_key(&key) { if let Some(k) = cube_kind(&key).and_then(|w| heir(self.texs.iter().map(|(k, t)| (k, t.seen)), Some(w), self.frame, 30 * pace::rate() as u64)) {
                let mut t = self.texs.remove(&k).unwrap(); self.quick.remove(&k); self.spans.remove(&k); self.quick.remove(&key); t.hash = 0; t.seen = u64::MAX; self.texs.insert(key, t); HEIRS[1].fetch_add(1, Relaxed); } }
            if !self.texs.contains_key(&key) {
                let _pc = prof::scope(14); let img = self.dev.create_image(&vk::ImageCreateInfo::default().image_type(if ty == 10 { vk::ImageType::TYPE_3D } else { vk::ImageType::TYPE_2D }).format(fmt).extent(vk::Extent3D { width: w, height: h, depth: d }).mip_levels(many).array_layers(layers).samples(vk::SampleCountFlags::TYPE_1).usage(vk::ImageUsageFlags::SAMPLED | vk::ImageUsageFlags::TRANSFER_DST).flags(if ty == 11 { vk::ImageCreateFlags::CUBE_COMPATIBLE } else { Default::default() }), None).ok()?;
                // From our own pieces, as all streamed textures: a match brings a new cube about eight times a second, and each asked the driver for memory (30 Dec 2026). D1_CUBES=1 turns it on (no gain shown on 30 Dec).
                let (mem, size) = self.home(img, !env("D1_CUBES").is_some_and(|x| x == "1")).ok()?;
                self.begin(); self.layout(img, vk::ImageAspectFlags::COLOR, vk::ImageLayout::UNDEFINED, GEN); self.texs.insert(key, Tex { im: Image { img, mem, view: vk::ImageView::null(), w, h, fmt, size }, hash: 0, seen: u64::MAX, views: HashMap::default() });
            }
            let mut cp = Vec::new(); for (i, map) in maps.iter().enumerate() { let m = first + i as u32; let (lw, lh) = ((w >> m).max(1), (h >> m).max(1)); let o = (self.up_off + 255) & !255; let out = std::slice::from_raw_parts_mut(self.up.add(o), map.len() * b); for (i, a) in map.iter().enumerate() { out[i * b..i * b + b].copy_from_slice(&bytes[*a as usize..*a as usize + b]); } self.up_off = o + map.len() * b;
                cp.push(vk::BufferImageCopy { buffer_offset: o as u64, buffer_row_length: lw.div_ceil(blk) * blk, buffer_image_height: lh.div_ceil(blk) * blk, image_subresource: vk::ImageSubresourceLayers { aspect_mask: vk::ImageAspectFlags::COLOR, mip_level: m, layer_count: layers, ..Default::default() }, image_extent: vk::Extent3D { width: lw, height: lh, depth: d }, ..Default::default() }); }
            let x = self.texs.get_mut(&key).unwrap(); x.hash = sum; x.seen = self.frame; let img = x.im.img; self.begin(); self.barrier_if();
            self.rec.cmd_copy_buffer_to_image(self.up_buf, img, GEN, &cp); self.barrier();
        }
        self.volume_view(key, ty, sel, first)
    }
    /// The answer for a texture out of the game's memory holds for the whole frame, unless a new surface to draw into appears. Drawn surfaces are looked up every time.
    unsafe fn texture(&mut self, t: [u32; 8]) -> vk::ImageView {
        let _p = prof::scope(4); if (self.seen.0, self.seen.1) != (self.frame, self.targets.len()) { let within = self.seen.0 == self.frame; if !within { self.fetches.clear(); self.renewed(); } else { answer_(2); } let keep = within && KEPT.load(Relaxed) > 0; self.seen.0 = self.frame; self.seen.1 = self.targets.len(); if !keep { self.seen.2.clear(); } self.near.clear(); for (k, x) in &self.targets { self.near.insert(k.0, ()); self.near.insert(k.0 & 0xffff_ffff_ffff, ()); if x.stencil != 0 { self.near.insert(x.stencil, ()); } } if keep { stay(&mut self.seen.2, &self.near); } }
        answer_(0); if let Some(v) = self.seen.2.get(&t).copied() { if KEPT.load(Relaxed) == 2 { answer_(4); if self.texture_(t) != v { answer_(5); } } return v } answer_(1); let v = self.texture_(t);
        let a = (t[0] as u64 | (t[1] as u64 & 0xff) << 32) << 8; let drawn = self.seen.1 != self.targets.len() || self.near.contains_key(&a); if !drawn { self.seen.2.insert(t, v); } v
    }
    /// Memory that went back to the game and came out again at the same address (mem.rs): its textures are looked at in full the next time, not in their turn every fourth or eighth frame.
    fn renewed(&mut self) {
        let mut r = std::mem::take(&mut *mem::RENEWED.lock().unwrap()); if r.is_empty() { return } r.sort_unstable();
        // Key 3 (levels) holds the address in 40 bits, the others as the descriptor does: the same place for both.
        self.quick.retain(|k, _| { let a = ((k[0] as u64 | (k[1] as u64 & 0xff) << 32) << 8) as usize; let i = r.partition_point(|x| x.0 <= a); i == 0 || a >= r[i - 1].1 });
    }
    unsafe fn texture_(&mut self, t: [u32; 8]) -> vk::ImageView {
        let ty = t[3] >> 28; let addr = (t[0] as u64 | (t[1] as u64 & 0xff) << 32) << 8; let (w, h) = ((t[2] & 0x3fff) + 1, (t[2] >> 14 & 0x3fff) + 1); let (df, nf) = (t[1] >> 20 & 0x3f, t[1] >> 26 & 15); let sel = t[3] & 0xfff; let tile = t[3] >> 20 & 31;
        if addr == 0 { return self.blank(ty) }
        if ty == 10 || ty == 11 { return self.volume(t).unwrap_or_else(|| { self.skip(&format!("texture type {ty} (stand-in used)")); self.blank(ty) }) }
        if ty != 9 && ty != 13 { self.skip(&format!("texture type {ty} (stand-in used)")); return self.blank(ty) }
        // The stencil half of a depth surface has its own address and is read as whole numbers.
        let drawn = self.near.contains_key(&addr);      // looked up here thousands of times a frame: no search through all surfaces for those nobody drew
        if drawn && (df, nf) == (1, 4) { if let Some(k) = self.targets.iter().filter(|(_, t)| t.stencil == addr).max_by_key(|(_, t)| t.gen).map(|x| *x.0) {
            let (tw, th, tg, f, img) = { let t = &self.targets[&k]; (t.im.w, t.im.h, t.gen, t.im.fmt, t.im.img) }; let key = (w | 1 << 31, h); let asp = vk::ImageAspectFlags::STENCIL;
            if (tw, th) == (w, h) && !self.attached(k) { let sk = (w | 1 << 31, h, u32::MAX); if let Some(v) = self.targets[&k].sels.get(&sk) { return *v } if let Ok(v) = self.view(img, f, 0x3ac, asp) { self.targets.get_mut(&k).unwrap().sels.insert(sk, v); return v } }
            self.learn(k, w, h);
            if self.targets[&k].copies.get(&key).map(|c| c.1) != Some(tg) {
                if !self.targets[&k].copies.contains_key(&key) { let Ok(mut i) = self.image(w, h, f, vk::ImageUsageFlags::SAMPLED | vk::ImageUsageFlags::TRANSFER_DST) else { return self.blank(ty) }; let Ok(v) = self.view(i.img, f, 0x3ac, asp) else { return self.blank(ty) }; self.dev.destroy_image_view(i.view, None); i.view = v; self.targets.get_mut(&k).unwrap().copies.insert(key, (i, 0)); }
                let s = vk::ImageSubresourceLayers { aspect_mask: asp, layer_count: 1, ..Default::default() }; let c = self.targets.get_mut(&k).unwrap().copies.get_mut(&key).unwrap(); c.1 = tg; let dst = c.0.img;
                self.begin(); self.barrier_if(); self.rec.cmd_copy_image(img, GEN, dst, GEN, &[vk::ImageCopy { src_subresource: s, dst_subresource: s, extent: vk::Extent3D { width: w.min(tw), height: h.min(th), depth: 1 }, ..Default::default() }]); self.barrier();
            }
            return self.targets[&k].copies[&key].0.view;
        } }
        // A surface the GPU drew: the most recent one at this address, cut to the texture's size.
        if let Some(k) = self.targets.iter().filter(|(k, _)| drawn && k.0 == addr).max_by_key(|(_, t)| t.gen).map(|x| *x.0) { let _s = prof::spot(10); let mut k = k;
            if let Some(i) = self.loans.iter().position(|l| l.dst == k) { let old = self.stale(&self.loans[i]); if old { self.missed(i); } if !self.loans[i].real && self.targets.contains_key(&self.loans[i].src) { k = self.loans[i].src; } } self.owing(k);
            let (tw, th, tg, f, img) = { let t = &self.targets[&k]; (t.im.w, t.im.h, if t.im.fmt == vk::Format::D32_SFLOAT_S8_UINT { t.deep } else { t.gen }, t.im.fmt, t.im.img) }; let depth = f == vk::Format::D32_SFLOAT_S8_UINT; let key = (w, h);
            // Same size, and not one of the surfaces this draw goes into: read where it is. A copy of each, with a full stop of the GPU on both sides, took more of a laptop's time than the drawing (34 of 62 ms in orbit, 25 Dec 2026).
            // The depth this draw is only tested against can be read where it is as well; what this pass drew into it before is waited for.
            let peek = depth && self.inplace && !self.zw && self.into.1 == Some(k) && PEEK.load(Relaxed) == 1; if peek && (tw, th) == (w, h) { LENT[2].fetch_add(1, Relaxed); self.peek = true; if tg > self.synced.get() { self.begin(); self.barrier(); } }
            let here = (tw, th) == (w, h) && (peek || !self.attached(k)); let stale = !here && self.targets[&k].copies.get(&key).map(|c| c.1) != Some(tg);
            if flow() && here { l!("FLOW read {:x}/{}", k.0, k.1); }
            if !here { self.learn(k, w, h); }
            if stale { if flow() { l!("FLOW texcopy {:x}/{} {tw}x{th} as {w}x{h} attached {}", k.0, k.1, self.attached(k)); }
                if !self.targets[&k].copies.contains_key(&key) { match self.image(w, h, f, vk::ImageUsageFlags::SAMPLED | vk::ImageUsageFlags::TRANSFER_DST) { Ok(i) => { self.targets.get_mut(&k).unwrap().copies.insert(key, (i, 0)); } Err(_) => return self.blank(ty) } }
                let asp = if depth { vk::ImageAspectFlags::DEPTH } else { vk::ImageAspectFlags::COLOR }; let s = vk::ImageSubresourceLayers { aspect_mask: asp, layer_count: 1, ..Default::default() }; let c = self.targets.get_mut(&k).unwrap().copies.get_mut(&key).unwrap(); c.1 = tg; let dst = c.0.img;
                self.begin(); self.barrier_if(); self.rec.cmd_copy_image(img, GEN, dst, GEN, &[vk::ImageCopy { src_subresource: s, dst_subresource: s, extent: vk::Extent3D { width: w.min(tw), height: h.min(th), depth: 1 }, ..Default::default() }]); self.barrier();
            }
            // Channel choice ("red as alpha, rest zero"), for surfaces of one or two channels. Those of four can be stored in another order than Vulkan's; they stay as they are.
            use vk::Format as F; let few = depth || matches!(f, F::R8_UNORM | F::R8_SNORM | F::R8_SRGB | F::R16_UNORM | F::R16_SNORM | F::R16_SFLOAT | F::R32_SFLOAT | F::R8G8_UNORM | F::R8G8_SNORM | F::R8G8_SRGB | F::R16G16_UNORM | F::R16G16_SNORM | F::R16G16_SFLOAT | F::R32G32_SFLOAT);
            if few && sel != 0x3ac { let sk = (if here { w | 1 << 31 } else { w }, h, sel); if let Some(v) = self.targets[&k].sels.get(&sk) { return *v }
                let i = if here { img } else { self.targets[&k].copies[&key].0.img }; if let Ok(v) = self.view(i, f, sel, if depth { vk::ImageAspectFlags::DEPTH } else { vk::ImageAspectFlags::COLOR }) { l!("RENDERER channels {sel:o} of drawn surface {addr:#x} {w}x{h} {f:?}"); self.targets.get_mut(&k).unwrap().sels.insert(sk, v); return v } }
            if here { return self.targets[&k].im.view } return self.targets[&k].copies[&key].0.view;
        }
        let Some((fmt, bpe, blk)) = tex_format(df, nf) else { if !self.skips.contains_key(&format!("texture format {df}/{nf}")) { l!("RENDERER unsupported texture {addr:#x} {w}x{h} tile {tile} words {t:x?}"); } self.skip(&format!("texture format {df}/{nf}")); return self.blank(ty) };
        let (first, last) = (t[3] >> 12 & 15, t[3] >> 16 & 15); if last > 0 && last >= first && tile != 8 { if let Some(v) = self.mipped(addr, (w, h), (df, nf), (fmt, bpe, blk), tile, first, last, sel) { return v } }
        let pitch = (t[4] >> 13 & 0x3fff) + 1; let key = [t[0], t[1], t[2], t[3] & 0x1f0_0000, pitch, 0, 0];
        let (ew, eh) = (w.div_ceil(blk), h.div_ceil(blk)); let Some(lay) = tile::Layout::new(tile, pitch.div_ceil(blk), eh, bpe, blk, w, h, (t[3] >> 16 & 15) + 1) else { self.skip(&format!("texture tile mode {tile}")); return self.blank(ty) };
        let Some(src) = cpu(addr, lay.size) else { if !self.skips.contains_key("texture memory not readable") { l!("RENDERER unreadable texture {addr:#x} {w}x{h} format {df}/{nf} tile {tile} words {t:x?}"); } self.skip("texture memory not readable"); return self.blank(ty) }; let bytes = std::slice::from_raw_parts(src as *const u8, lay.size);
        // Contents are checked for changes once per frame.
        let fresh = self.texs.get(&key).is_some_and(|x| x.seen == self.frame); let hash = if fresh { 0 } else { self.sum(key, bytes) };
        let small = w == h && (16..=96).contains(&w) && df == 10; let hash = if small && !fresh && prompts::is_button(hash) { hash ^ prompts::era() } else { hash };      // a button's picture changes with the keys and with who was used last
        if let Some(x) = self.texs.get_mut(&key) { x.seen = self.frame; }
        if !fresh && self.texs.get(&key).map(|x| x.hash) != Some(hash) {
            let n = (ew * eh * bpe) as usize; if n + 4096 > UP_SEG { self.skip("texture too large"); return self.blank(ty) } if self.up_off + n + 256 > self.up_end() { self.roll(); }
            // Icons, letters, small surfaces: 8,539 of them in one match on the second PC, each with memory of its own from the driver and up to three full stops of the chip in the middle of a portion; most of the frames over 50 ms had some.
            // Now like those with levels: an old one's image or our pool, and filled ahead of the portion (for the same reason: looked at once a frame, and a portion never spans two). `solo 0/1` on the live link.
            let ahead = SOLO.load(Relaxed) == 1; let mut new = false; if ahead && !self.texs.contains_key(&key) { match self.picture(key, (w, h), fmt, 1) { Some(x) => new = x, None => return self.blank(ty) } }
            if !self.texs.contains_key(&key) { match self.image(w, h, fmt, vk::ImageUsageFlags::SAMPLED | vk::ImageUsageFlags::TRANSFER_DST) { Ok(im) => { even::MADE[1].fetch_add(1, Relaxed); l!("RENDERER texture {addr:#x} {w}x{h} format {df}/{nf} tile {tile} pitch {pitch}"); self.texs.insert(key, Tex { im, hash: 0, seen: u64::MAX, views: HashMap::default() }); } Err(_) => return self.blank(ty) } }
            let o = (self.up_off + 255) & !255; lay.untile(bytes, std::slice::from_raw_parts_mut(self.up.add(o), n), ew, eh); self.up_off = o + n; let hash = if small { let q = std::slice::from_raw_parts_mut(self.up.add(o), n); prompts::button(hash, w, q) } else { hash };
            let x = self.texs.get_mut(&key).unwrap(); x.hash = hash; x.seen = self.frame; let img = x.im.img; self.begin();
            let part = vk::BufferImageCopy { buffer_offset: o as u64, image_subresource: vk::ImageSubresourceLayers { aspect_mask: vk::ImageAspectFlags::COLOR, layer_count: 1, ..Default::default() }, image_extent: vk::Extent3D { width: w, height: h, depth: 1 }, ..Default::default() };
            if ahead { UPS.fetch_add(1, Relaxed); self.ahead.push(scribe::Up { img, new, from: self.up_buf, parts: vec![part] }); } else { self.barrier_if(); self.rec.cmd_copy_buffer_to_image(self.up_buf, img, GEN, &[part]); self.barrier(); }
        }
        if let Some(v) = self.texs[&key].views.get(&sel) { return *v }
        let i = self.texs[&key].im.img; let v = self.view(i, fmt, sel, vk::ImageAspectFlags::COLOR).unwrap_or_default(); self.texs.get_mut(&key).unwrap().views.insert(sel, v); v
    }

    unsafe fn shader(&mut self, addr: u64, fetch: u64, ps: bool, user: &[u32], c: &[u32]) -> Option<std::rc::Rc<Shader>> {
        let _p = prof::scope(3); let w = ps as usize; self.got[w].1 = false; let m = MEMO.load(Relaxed); if m == 0 || self.tap.is_some() || TRUST.load(Relaxed) == 0 { return self.shader_(addr, fetch, ps, user, c).map(|x| x.1) }
        // Most draws have the programs of the draw before: then only the kinds of their pictures are looked at. (Within a frame, because a program's code is compared with the game's memory once a frame.)
        let mut regs = [0u32; 47]; regs[46] = gcn::way() as u32; if ps { regs[..36].copy_from_slice(&c[0x191..0x1b5]); regs[36] = c[0x1c5]; regs[37] = c[0x203] & 0x40; for i in 0..8 { regs[38 + i] = c[0x318 + i * 15 + 4]; } }
        if self.asked[w].as_ref().is_some_and(|a| (a.addr, a.fetch, a.frame) == (addr, fetch, self.frame) && a.regs == regs) { let a = self.asked[w].as_ref().unwrap(); let got = &mut self.got[w]; got.0.clear(); for x in &a.first.images { got.0.push(desc(user, &x.r, 8)); }
            if a.first.images.is_empty() || a.first.bad || kinds(&got.0) == a.sig { got.1 = a.same; let r = a.last.clone(); SHORT.fetch_add(1, Relaxed);
                if m == 2 { let o = self.shader_(addr, fetch, ps, user, c); let good = o.as_ref().is_some_and(|o| std::rc::Rc::ptr_eq(&o.1, &r)) && (!self.got[w].1 || r.images.iter().zip(&self.got[w].0).all(|(x, d)| desc(user, &x.r, 8) == *d)); checked(0, good, || format!("program {addr:x} pixel {ps}")); }
                return Some(r) } }
        let (first, last) = self.shader_(addr, fetch, ps, user, c)?; let got = &mut self.got[w]; got.0.clear(); for x in &first.images { got.0.push(desc(user, &x.r, 8)); } let same = first.images.len() == last.images.len() && first.images.iter().zip(&last.images).all(|(a, b)| a.r == b.r); got.1 = same;
        self.asked[w] = Some(Asked { addr, fetch, frame: self.frame, regs, sig: kinds(&got.0), first, last: last.clone(), same }); Some(last)
    }
    /// The program as it is in memory, and its translation for the pictures it has now.
    unsafe fn shader_(&mut self, addr: u64, fetch: u64, ps: bool, user: &[u32], c: &[u32]) -> Option<(std::rc::Rc<Shader>, std::rc::Rc<Shader>)> {
        let link = if ps { hash(std::slice::from_raw_parts(c[0x191..0x1b5].as_ptr() as *const u8, 0x24 * 4)) ^ (c[0x1c5] as u64 ^ ((c[0x203] & 0x40) as u64) << 40 | (col_max(c) as u64) << 32).wrapping_mul(0x9E3779B97F4A7C15) } else { 0 };
        let link = link ^ (gcn::way() as u64) << 61; let base = ShKey { addr, fetch, ps, link, sig: u64::MAX }; let first = self.shader_one(base, user, c)?; if first.images.is_empty() || first.bad { return Some((first.clone(), first)) }
        let sig = first.images.iter().take(16).enumerate().fold(0u64, |s, (i, r)| { let (mut ty, mut int) = (9, 0); if let Some(d) = desc(user, &r.r, 8) { ty = (d[3] >> 28).max(8); int = matches!(d[1] >> 26 & 15, 4 | 5) as u32; } s | ((ty as u64 - 8) & 7 | (int as u64) << 3) << (4 * i) });
        let own = first.images.iter().take(16).enumerate().fold(0u64, |s, (i, r)| s | ((r.ty as u64).wrapping_sub(8) & 7 | ((r.is_int != 0) as u64) << 3) << (4 * i));
        if sig == own { Some((first.clone(), first)) } else { let s = self.shader_one(ShKey { sig, ..base }, user, c)?; Some((first, s)) }
    }
    unsafe fn shader_one(&mut self, k: ShKey, user: &[u32], c: &[u32]) -> Option<std::rc::Rc<Shader>> {
        if let (true, Some(s)) = (self.tap.is_none() || !k.ps, self.shaders.get(&k)) { let n = s.code.len();
            // Its code is compared with the game's memory once a frame, like the textures: at every draw it was 16,000 programs read a frame. `trust 0` on the live link: every time.
            if TRUST.load(Relaxed) == 1 { if self.sound.0 != self.frame { self.sound.0 = self.frame; self.sound.1.clear(); } if self.sound.1.contains_key(&(k.addr, std::rc::Rc::as_ptr(s) as usize)) { return Some(s.clone()) } }
            if cpu(k.addr, n * 4).is_some_and(|p| std::slice::from_raw_parts(p as *const u32, n) == &s.code[..]) { self.sound.1.insert((k.addr, std::rc::Rc::as_ptr(s) as usize), ()); return Some(s.clone()) } }
        let n = length(k.addr, false)?; let mut code = std::slice::from_raw_parts(cpu(k.addr, n * 4)? as *const u32, n).to_vec(); if let (true, Some((o, g))) = (k.ps, self.tap) { if o + 3 <= n { code[o] = 0xF800_180F; code[o + 1] = g; code[o + 2] = 0xBF81_0000; code.truncate(o + 3); } } let fetch = if k.fetch != 0 { length(k.fetch, true).and_then(|n| Some((cpu(k.fetch, n * 4)? as *const u32, n))) } else { None };
        // The same program is met again at other addresses, and with other leftovers in registers it does not use: then it is not made again.
        let mut cntl = [0u32; 32]; if k.ps { cntl.copy_from_slice(&c[0x191..0x1b1]); let used = attributes(&code); for i in 0..32 { if used >> i & 1 == 0 { cntl[i] = 0; } } }
        let way = gcn::way(); let mut same = Vec::with_capacity(44); same.push(way as u32); same.extend_from_slice(&cntl); if k.ps { same.extend([c[0x1b3], c[0x1b4], c[0x1c5], col_max(c), c[0x203] & 0x40]); } let bytes = |w: &[u32]| hash(std::slice::from_raw_parts(w.as_ptr() as *const u8, w.len() * 4));
        let ck = ShKey { addr: bytes(&code), fetch: fetch.map_or(0, |f| bytes(std::slice::from_raw_parts(f.0, f.1))), ps: k.ps, link: bytes(&same), sig: k.sig };
        if self.tap.is_none() || !k.ps { if let Some(s) = self.by_code.get(&ck).and_then(|v| v.iter().find(|s| s.code == code && s.fmts == buffer_formats(s, user))).cloned() { self.shaders.insert(k, s.clone()); return Some(s) } } let mut u = recipes::Asked { user: [0u32; 16], log: vec![] }; u.user.copy_from_slice(&user[..16]);
        let i = gcn::In { stage: k.ps as i32, code: code.as_ptr(), code_dwords: n, fetch: fetch.map_or(std::ptr::null(), |f| f.0), fetch_dwords: fetch.map_or(0, |f| f.1), ena: c[0x1b3], addr: c[0x1b4], cntl, desc: Some(desc_cb), ctx: &mut u as *mut _ as *mut c_void, image_base: if k.ps { 16 } else { 0 }, sampler_base: if k.ps { 48 } else { 32 }, flatten: 1, col_format: c[0x1c5], col_max: if k.ps { col_max(c) } else { 0 }, no_kill: (k.ps && c[0x203] & 0x40 == 0) as i32, ubo: way, linear: gcn::linear(!self.keep.on) };
        let (mut o, r, there) = ready::translate(&i, self.tap.is_none() && way == gcn::ubo());
        let what = if k.ps { "pixel" } else { "vertex" }; let mut bad = r != 0 || o.spirv.is_null() || o.unsupported > 0;
        l!("SHADER {what} {:#x} {n} dwords -> {} words, {} images, {} samplers, unsupported {} {} {}", k.addr, o.words, o.nimages, o.nsamplers, o.unsupported, cs(o.list.as_ptr()), cs(o.error.as_ptr()));
        if bad || env("D1_SHADERS").is_some() { let f = format!("{}.{what}-{:x}.txt", env("D1_LOG").unwrap_or_default(), k.addr); let _ = std::fs::write(f, disasm(&code)); }
        let mut module = vk::ShaderModule::null();
        if !bad { match self.dev.create_shader_module(&vk::ShaderModuleCreateInfo::default().code(std::slice::from_raw_parts(o.spirv, o.words)), None) { Ok(m) => { module = m; use vk::Handle; if crate::forge::EXEC.get().is_some() { l!("MODULE {:x} is {what} {:#x}", m.as_raw(), k.addr); } if self.tap.is_none() { recipes::check(std::slice::from_raw_parts(o.spirv, o.words)); recipes::program(m.as_raw(), &i, &u.log); } } Err(e) => { bad = true; l!("SHADER rejected: {e:?}") } } }
        let s = std::rc::Rc::new(Shader { fmts: 0, deep: o.deep[..o.ndeep as usize].to_vec(), vsharps: o.flat_vsharp[..o.nflat_vsharp as usize].to_vec(), module, images: o.images[..o.nimages as usize].to_vec(), samplers: o.samplers[..o.nsamplers as usize].to_vec(), flat: o.flat[..o.nflat as usize].to_vec(), flat_dwords: o.flat_dwords, outputs: o.outputs, bad, code });
        let mut s = s; if let Some(x) = std::rc::Rc::get_mut(&mut s) { x.fmts = buffer_formats(x, user); }
        if there.is_none() { gcn::gcn_translate_free(&mut *o); } if self.tap.is_none() || !k.ps { self.shaders.insert(k, s.clone()); self.by_code.entry(ck).or_default().push(s.clone()); } Some(s)
    }
    /// Copy the constants a shader reads through known pointers; returns the block's guest address.
    unsafe fn flat(&mut self, s: &Shader, user: &[u32]) -> u64 {
        if s.flat.is_empty() { return 0 } let _p = prof::scope(11); let mut v = std::mem::take(&mut self.block); flat_into(s, user, &mut v);
        // The same values as this shader's last block in this portion: that block again (Project Tiger does the same).
        let sk = s as *const Shader as usize; let here = (self.cur, self.seq); if EARLY.load(Relaxed) < 2 { if let Some(b) = self.blocks.get(&sk) { if b.0 == here && b.1 == v { AGAIN.fetch_add(1, Relaxed); let r = b.2; self.block = v; return r } } } let mut raw = self.blocks.remove(&sk).map_or(vec![], |b| b.1); raw.clear(); raw.extend_from_slice(&v);
        // Small tables these point at come along, so that no pixel has to fetch its constants from the PC's memory. They cannot change while draws are being recorded.
        for &i in &s.vsharps { let i = i as usize; let (a, n) = (v[i] as u64 | (v[i + 1] as u64 & 0xffff) << 32, v[i + 2] as u64 * ((v[i + 1] >> 16 & 0x3fff) as u64).max(1)); let direct = !self.keep.on; let put = |v: &mut [u32], d: u64| { v[i] = d as u32; v[i + 1] = v[i + 1] & 0xffff_0000 | (d >> 32) as u32 & 0xffff; }; let nothing = |v: &mut [u32], z: u64| { put(v, z); v[i + 1] &= 0xffff; v[i + 2] = 1; };      // `direct`: the shader takes the address as the device's own
            if n == 0 { if direct { nothing(&mut v, self.zero_dev); } continue } if n > 16384 || a & 3 != 0 { if EARLY.load(Relaxed) >= 2 { self.big.push((a, n, (v[i + 1] >> 16 & 0x3fff) as u64)); } if self.reads[self.cur].insert((a, n), ()).is_none() { self.keep_seen(a, n); }
                // The shader goes through the page table once for the whole buffer then: all of it must lie in one piece, else only as much as does.
                if direct { let (left, d) = self.imports.range(..=a as usize).next_back().map_or((0, 0), |(&s, &(l, _, _, d))| ((s + l).saturating_sub(a as usize) as u64, d + (a as usize - s) as u64)); let st = ((v[i + 1] >> 16 & 0x3fff) as u64).max(1); if left < n { press::CUTS[3].fetch_add(1, Relaxed); } if left < st.max(4) { nothing(&mut v, self.zero_dev); } else { put(&mut v, d); if left < n { v[i + 2] = (left / st) as u32; } } } continue }
            let to = if let Some(&t) = self.consts.get(&(a, n as u32)) { t } else { let Some(p) = press::reach(a, n as usize) else { if direct { nothing(&mut v, self.zero_dev); } continue }; let o = (self.fa_off + 255) & !255; self.fa_off = o + n as usize; press::lay(p, self.fa.add(o), n as usize); let t = if direct { self.fa_dev + o as u64 } else { (FAST_VA + o) as u64 }; self.consts.insert((a, n as u32), t); t };
            put(&mut v, to); }
        let o = (self.fa_off + 255) & !255; self.fa_off = o + v.len() * 4; std::ptr::copy_nonoverlapping(v.as_ptr(), self.fa.add(o) as *mut u32, v.len());
        self.blocks.insert(sk, (here, raw, self.fa_dev + o as u64)); self.block = v; self.fa_dev + o as u64
    }

    /// D1_PROF: read the pass times after a wait, and every 60 frames say which passes cost most.
    unsafe fn times(&self) {
        let Some(t) = &self.ts else { return }; let mut t = t.borrow_mut(); let k = self.cur; let n = t.n[k] as usize; if n > 0 { let mut v = vec![0u64; n]; if self.dev.get_query_pool_results(t.pool, (k * 2048) as u32, &mut v, vk::QueryResultFlags::TYPE_64 | vk::QueryResultFlags::WAIT).is_ok() {
            for i in 1..n / 2 { let d = v[i * 2].saturating_sub(v[i * 2 - 1]) as f64 * t.tick / 1e6; let w = format!("GAP {} -> {}", t.names[k][i - 1], t.names[k][i]); let e = t.sums.entry(w).or_default(); e.0 += d; e.1 += 1; }      // between the passes: copies, clears, waiting
            if t.stat != vk::QueryPool::null() { let mut q = vec![[0u64; 6]; n / 2]; if self.dev.get_query_pool_results(t.stat, (k * 1024) as u32, &mut q, vk::QueryResultFlags::TYPE_64 | vk::QueryResultFlags::WAIT).is_ok() { for i in 0..n / 2 { let w = t.names[k][i].clone(); let e = t.work.entry(w).or_default(); for j in 0..6 { e[j] += q[i][j]; } e[6] += 1; } } }
            for (i, w) in std::mem::take(&mut t.names[k]).into_iter().enumerate() { if i * 2 + 1 < n { let d = v[i * 2 + 1].saturating_sub(v[i * 2]) as f64 * t.tick / 1e6; let e = t.sums.entry(w).or_default(); e.0 += d; e.1 += 1; } } } } t.n[k] = 0; t.names[k].clear();
        static LAST: AtomicUsize = AtomicUsize::new(0); let f = self.frame as usize; if f >= LAST.load(Relaxed) + 60 { LAST.store(f, Relaxed); let mut x: Vec<_> = std::mem::take(&mut t.sums).into_iter().collect(); x.sort_by(|a, b| b.1.0.total_cmp(&a.1.0)); let all: f64 = x.iter().map(|x| x.1.0).sum();
            static WAS: AtomicUsize = AtomicUsize::new(0); let shown = SHOWN.load(Relaxed) as usize; let n = shown.saturating_sub(WAS.swap(shown, Relaxed)).max(1) as f64; extern "system" { fn GetSystemPowerStatus(p: *mut [u8; 12]) -> i32; } let mut p = [0u8; 12]; GetSystemPowerStatus(&mut p);
            let gaps: f64 = x.iter().filter(|x| x.0.starts_with("GAP")).map(|x| x.1.0).sum(); let all = all - gaps; let mut g = format!("PROF GAPS a shown frame: {:.1} ms:", gaps / n); for (k, (ms, c)) in x.iter().filter(|x| x.0.starts_with("GAP")).take(16) { let _ = write!(g, " | {} {:.2} ms x{:.1}", &k[4..], ms / n, *c as f64 / n); } l!("{g}"); x.retain(|x| !x.0.starts_with("GAP"));
            if !t.work.is_empty() { let mut x: Vec<_> = std::mem::take(&mut t.work).into_iter().collect(); x.sort_by_key(|x| std::cmp::Reverse(x.1[2] * 4 + x.1[5])); let m = |v: u64| v as f64 / n / 1e6; let mut o = String::from("PROF WORK a shown frame, millions:"); for (k, e) in x.iter().take(12) { let _ = write!(o, " | {k}: indices {:.2} triangles {:.2} vertices {:.2} left after clipping {:.2} pixels {:.2}", m(e[0]), m(e[1]), m(e[2]), m(e[4]), m(e[5])); } l!("{o}"); }
            let mut o = format!("PROF GPU a shown frame: busy {:.1} ms{}, passes {:.1} ms; the same over all steps {:.1}:", BUSY.swap(0, Relaxed) as f64 / 1e3 / n, if p[0] == 0 { " (ON BATTERY)" } else { "" }, all / n, all / 60.0); for (k, (ms, n)) in x.iter().take(14) { let _ = write!(o, " | {k} {:.2} ms x{:.0}", ms / 60.0, *n as f64 / 60.0); } l!("{o}"); }
    }
    unsafe fn time_begin(&self, w: impl FnOnce() -> String) { let Some(t) = &self.ts else { return }; let mut t = t.borrow_mut(); let k = self.cur; let b = (k * 2048) as u32; if t.n[k] + 2 > 2048 { return } if t.n[k] == 0 { self.rec.cmd_reset_query_pool(t.pool, b, 2048); if t.stat != vk::QueryPool::null() { self.rec.cmd_reset_query_pool(t.stat, b / 2, 1024); } } self.rec.cmd_write_timestamp(vk::PipelineStageFlags::TOP_OF_PIPE, t.pool, b + t.n[k]); if t.stat != vk::QueryPool::null() { self.rec.cmd_begin_query(t.stat, (b + t.n[k]) / 2, vk::QueryControlFlags::empty()); } t.n[k] += 1; t.open = true; t.names[k].push(w()); }

    fn staging(&mut self) -> bool { if self.staged.0 != self.frame { self.staged = (self.frame, (gamelog::due("D1_STAGES", self.frame) || { let s = STAGES.swap(0, Relaxed) != 0; if s { STAGE_N.store(0, Relaxed); } s })); } self.staged.1 }
    /// D1_STAGES=FRAME photographs every intermediate picture of that frame: stages-NN-what.bmp next to the log, at most 800 wide, brightness clamped to 0..1.
    unsafe fn stage(&mut self, k: (u64, i32), what: &str) {
        if !self.staging() || self.lastonly > 0 && !what.starts_with("screen") { return }
        let n = STAGE_N.fetch_add(1, Relaxed); let from = STAGE_FROM.load(Relaxed); if n < from || n >= from + 90 || k.0 >> 48 != 0 { return } let (img, w, h, fmt) = { let t = &self.targets[&k].im; (t.img, t.w, t.h, t.fmt) }; if fmt == vk::Format::D32_SFLOAT_S8_UINT || format!("{fmt:?}").contains("INT") { return }
        let wide = STAGE_WIDE.load(Relaxed); let big = wide > 800; if big && w < 1280 { return } let (dw, dh) = (w.min(wide), (h * w.min(wide) / w).max(1)); let Ok(tmp) = self.image(dw, dh, vk::Format::R8G8B8A8_UNORM, vk::ImageUsageFlags::TRANSFER_SRC | vk::ImageUsageFlags::TRANSFER_DST | vk::ImageUsageFlags::SAMPLED) else { return };
        let l = vk::ImageSubresourceLayers { aspect_mask: vk::ImageAspectFlags::COLOR, layer_count: 1, ..Default::default() }; let e = |x: u32, y: u32| vk::Offset3D { x: x as i32, y: y as i32, z: 1 };
        self.begin(); self.barrier(); self.rec.cmd_blit_image(img, GEN, tmp.img, GEN, &[vk::ImageBlit { src_subresource: l, src_offsets: [Default::default(), e(w, h)], dst_subresource: l, dst_offsets: [Default::default(), e(dw, dh)] }], vk::Filter::NEAREST); self.barrier();
        let len = (dw * dh * 4) as usize; if self.up_off + len + 256 > self.up_end() { self.finish(); self.begin(); } let o = (self.up_off + 255) & !255; self.up_off = o + len;
        self.rec.cmd_copy_image_to_buffer(tmp.img, GEN, self.up_buf, &[vk::BufferImageCopy { buffer_offset: o as u64, image_subresource: l, image_extent: vk::Extent3D { width: dw, height: dh, depth: 1 }, ..Default::default() }]); self.finish();
        let p = std::slice::from_raw_parts(self.up.add(o), len); let mut f = Vec::with_capacity(len + 54); f.extend(b"BM"); for x in [(len + 54) as u32, 0, 54, 40, dw, (-(dh as i32)) as u32, 0x20_0001, 0, len as u32, 2835, 2835, 0, 0] { f.extend(x.to_le_bytes()); } let mut mx = [0u8; 4]; for c in p.chunks_exact(4) { f.extend([c[2], c[1], c[0], if big { c[3] } else { 255 }]); for i in 0..4 { mx[i] = mx[i].max(c[i]); } }
        let _ = std::fs::write(format!("{}.stages-{n:02}.bmp", env("D1_LOG").unwrap_or_default()), f); l!("STAGE {n:02} {what} {:#x} {w}x{h} {fmt:?} max {mx:?} after draw {}", k.0, self.draws); self.destroy(tmp);
    }
    /// The console driver's copy program: `size` pixels from image s (offset in its words 6 and 7) to image d. The game draws into
    /// scratch memory and keeps every result this way.
    pub unsafe fn copy(&mut self, s: [u32; 8], d: [u32; 8], size: (u32, u32)) {
        self.went = None; let _p = prof::scope(9); if self.lost { return }
        // In a frame nobody sees, the scratch memory holds the end of the last shown frame, not what the game thinks it keeps here: copying that would even be wrong.
        if self.idle && SPARE.load(Relaxed) == 1 && screenish(size.0, size.1) { SPARED.fetch_add(1, Relaxed); return } let at = |t: &[u32; 8]| (t[0] as u64 | (t[1] as u64 & 0xff) << 32) << 8; let dim = |t: &[u32; 8]| ((t[2] & 0x3fff) + 1, (t[2] >> 14 & 0x3fff) + 1); let (sa, da) = (at(&s), at(&d)); self.whole = false;
        let Some(k) = self.targets.iter().filter(|(k, _)| k.0 == sa).max_by_key(|(_, t)| t.gen).map(|x| *x.0) else { return self.skip(&format!("copy from memory the GPU never drew (format {})", s[1] >> 20 & 63)) }; self.owing(k); self.repay(k);
        let (dw, dh) = dim(&d); let fmt = self.targets[&k].im.fmt; self.whole = size.0 >= dw && size.1 >= dh && (s[6], s[7], d[6], d[7]) == (0, 0, 0, 0); let q = self.target(da, dw, dh, fmt, 0); let all = std::mem::replace(&mut self.whole, false); let Ok(q) = q else { return self.skip("copy: no room for the result") }; if q == k { return }
        let depth = fmt == vk::Format::D32_SFLOAT_S8_UINT; if depth && !self.targets[&q].pour { self.pours.insert(q); let size = (self.targets[&q].im.w, self.targets[&q].im.h); self.end_pass(); let Ok(new) = self.new_target(size, fmt, true) else { return self.skip("copy: no room for the result") };
            let old = self.targets.remove(&q).unwrap(); l!("RENDERER depth {:#x} {}x{} is copied to: made for that", q.0, size.0, size.1); self.seen.1 = usize::MAX; self.targets.insert(q, Target { used: old.used, stencil: old.stencil, cmask: old.cmask, clear: old.clear, gen: old.gen, deep: old.deep, ..new }); self.drop_target(old); } let l = vk::ImageSubresourceLayers { aspect_mask: if depth && PLAIN.load(Relaxed) == 1 && self.targets[&q].stencil == 0 { vk::ImageAspectFlags::DEPTH } else if depth { vk::ImageAspectFlags::DEPTH | vk::ImageAspectFlags::STENCIL } else { vk::ImageAspectFlags::COLOR }, layer_count: 1, ..Default::default() };      // the console's stencil lies elsewhere and its program copies only what it is given: no stencil for a surface that was never drawn into with one
        let (a, b) = (&self.targets[&k].im, &self.targets[&q].im); let (sx, sy, dx, dy) = (s[6], s[7], d[6], d[7]); let ext = (size.0.min(a.w.saturating_sub(sx)).min(b.w.saturating_sub(dx)), size.1.min(a.h.saturating_sub(sy)).min(b.h.saturating_sub(dy))); if ext.0 == 0 || ext.1 == 0 { return }
        if flow() { l!("FLOW copy {:x}/{} {}x{} used {:?} -> {:x}/{} {}x{} part {},{} -> {},{} {}x{}", k.0, k.1, a.w, a.h, self.targets[&k].used, q.0, q.1, b.w, b.h, sx, sy, dx, dy, ext.0, ext.1); }
        if HAND.load(Relaxed) == 1 && !depth && !self.idle && d[3] >> 20 & 31 != 8 && (sx, sy, dx, dy) == (0, 0, 0, 0) && ext == (b.w, b.h) { let (whole, big) = ((a.w, a.h) == ext, ext.0 >= 1024); if whole { if self.hand_over(k, q) { if !self.meshes { self.stage(q, "copy"); } return } } else if big { self.learn(k, ext.0, ext.1); } }
        if all && LEND.load(Relaxed) == 1 && !self.idle && self.inplace && d[3] >> 20 & 31 != 8 && ext.0 * ext.1 >= 300_000 && { let (a, b) = (&self.targets[&k], &self.targets[&q]); (a.im.w, a.im.h) == ext && (b.im.w, b.im.h) == ext && (!depth || b.stencil == 0 && l.aspect_mask == vk::ImageAspectFlags::DEPTH) } {
            let (n, m) = self.trust.get(&(k, q)).copied().unwrap_or((0, 0)); let real = n < 60 << m.min(8); let gen = { let t = &self.targets[&k]; if depth { t.deep } else { t.gen } }; self.loans.push(Loan { src: k, dst: q, gen, real, missed: false });
            if !real { if n == 60 << m.min(8) { l!("RENDERER copy {:x} of {:x} {}x{} is left out from now on", q.0, k.0, ext.0, ext.1); } LENT[0].fetch_add(1, Relaxed); self.gen += 1; let g = self.gen; let t = self.targets.get_mut(&q).unwrap(); t.gen = g; t.deep = g; return } }
        let (a, b) = (&self.targets[&k].im, &self.targets[&q].im); let (ai, bi) = (a.img, b.img); self.begin(); self.barrier_if(); self.rec.cmd_copy_image(ai, GEN, bi, GEN, &[vk::ImageCopy { src_subresource: l, src_offset: vk::Offset3D { x: sx as i32, y: sy as i32, z: 0 }, dst_subresource: l, dst_offset: vk::Offset3D { x: dx as i32, y: dy as i32, z: 0 }, extent: vk::Extent3D { width: ext.0, height: ext.1, depth: 1 } }]);
        self.barrier(); self.gen += 1; let g = self.gen; self.targets.get_mut(&q).unwrap().gen = g; self.targets.get_mut(&q).unwrap().deep = g; if !self.meshes { self.stage(q, "copy"); }
        // Linear results are meant to be read by the CPU: write them back to the game's memory.
        if d[3] >> 20 & 31 == 8 && !depth { if let Some((_, bpe, 1)) = tex_format(d[1] >> 20 & 63, d[1] >> 26 & 15) {
            let pitch = ((d[4] >> 13 & 0x3fff) + 1) as usize * bpe as usize; let row = ext.0 as usize * bpe as usize; if self.up_off + row * ext.1 as usize + 256 > self.up_end() { self.roll(); self.begin(); } let o = (self.up_off + 255) & !255; self.up_off = o + row * ext.1 as usize; self.begin(); self.barrier_if();
            self.rec.cmd_copy_image_to_buffer(ai, GEN, self.up_buf, &[vk::BufferImageCopy { buffer_offset: o as u64, image_subresource: l, image_offset: vk::Offset3D { x: sx as i32, y: sy as i32, z: 0 }, image_extent: vk::Extent3D { width: ext.0, height: ext.1, depth: 1 }, ..Default::default() }]); self.barrier();
            self.back.push(Back { from: self.up as usize + o, to: da + (dy as usize * pitch + dx as usize * bpe as usize) as u64, row, pitch, rows: ext.1 as usize });
        } }
    }
    /// The driver gave up on us (Windows does that when the GPU does not answer for 2 seconds). Let go of everything so that a new renderer can start: first who works with it, then what is counted here, then all the rest with device, window surface and instance (ledger.rs).
    pub unsafe fn discard(mut self) {
        tile::settle(); self.open = false; self.rec.stop(); { let mut l = self.desk.0.lock().unwrap(); l.quit = true; self.desk.1.notify_all(); } if let Some(c) = self.clerk.take() { let _ = c.join(); } self.forge.stop(); let _ = self.dev.device_wait_idle(); self.bury(true); let d = &self.dev;
        for (_, (_, b, m, _)) in std::mem::take(&mut self.imports) { d.destroy_buffer(b, None); d.free_memory(m, None); }
        let gone = |i: Image| { d.destroy_image_view(i.view, None); d.destroy_image(i.img, None); pool::give(d, i.mem); };
        let shelf = std::mem::take(&mut self.shelf).into_iter().map(|(k, t)| (k.0, t)); for (_, t) in std::mem::take(&mut self.targets).into_iter().chain(shelf) { if t.att != t.im.view { d.destroy_image_view(t.att, None); } for (_, v) in t.sels { d.destroy_image_view(v, None); } for (_, (c, _)) in t.copies { gone(c); } gone(t.im); } for (_, t) in std::mem::take(&mut self.texs) { gone(t.im); } self.pool_.clear(d);
        l!("RENDERER gives back {}", crate::ledger::count()); crate::ledger::close(); pool::forget();
    }
    pub fn idles_now(&self) -> bool { self.idle }
    /// The number of the portion that holds the last thing recorded so far.
    pub fn ends(&self) -> u64 { self.seq + self.open as u64 }
    pub unsafe fn draw(&mut self, r: &Regs, d: &Draw) {
        if self.lost { return } let o = OMIT.load(Relaxed); if o != 0 && o == r.sh[0x08] { return } if d.count == 6 && !self.idle { if let Some((r, d)) = pages::hang(r, d) { if let Err(e) = self.draw_(&r, &d) { self.skip(&format!("the bots button: {e}")); } if pages::SWAPPED.swap(false, Relaxed) { return } } }
        if d.count == 6 && !self.idle && view::squeeze().0 < 1.0 && r.ctx[0x10f] == 960f32.to_bits() && place::is_shown((r.ctx[0x318] as u64) << 8) { if let Some(p) = pages::band(r, d) { for q in p { self.piece = Some(q); if let Err(e) = self.draw_(r, d) { self.skip(&format!("a wide panel: {e}")); } } self.piece = None; return } }
        self.scene = if d.count == 6 && !self.idle && view::squeeze() != (1.0, 1.0) && r.ctx[0x10f] == r.ctx[0x110] && f32::from_bits(r.ctx[0x10f]) >= 640.0 && !place::is_shown((r.ctx[0x318] as u64) << 8) { pages::scenery(r, d) } else { None };
        self.draws += 1; if let Err(e) = self.draw_(r, d) { let n = self.skips.entry(e.clone()).or_insert(0); *n += 1; if *n == 1 { l!("RENDERER skipped a draw: {e}"); } }
        // D1_TAP=684/800.450/60:9.10.11.12,180:18.17.14.19 with D1_STAGES: redraw with the pixel shader of that many dwords ended at each offset (hex) and print those registers at that pixel.
        if self.staging() && !self.lost { if let Some(t) = env("D1_TAP") { let v: Vec<&str> = t.split('/').collect(); let pg = (r.sh[8] as u64) << 8 | (r.sh[9] as u64 & 0xff) << 40;
            if v.len() == 3 && r.ctx[0x8e] != 0 && length(pg, false) == v[0].parse().ok() { let at: Vec<u32> = v[1].split('.').filter_map(|x| x.parse().ok()).collect(); for t in v[2].split(',') { self.tap_one(r, d, t, at[0], at[1]); } } } }
        if self.draws % 1_000_000 == 0 { l!("RENDERER {} draws; skipped so far {:?}", self.draws, self.skips); }
    }
    unsafe fn tap_one(&mut self, r: &Regs, d: &Draw, t: &str, x: u32, y: u32) {
        let Some((o, g)) = t.split_once(':') else { return }; let Ok(o) = usize::from_str_radix(o, 16) else { return }; let g = g.split('.').enumerate().fold(0u32, |a, (i, x)| a | x.parse::<u32>().unwrap_or(0) << (8 * i));
        let a = (r.ctx[0x318] as u64) << 8; let Some(k) = self.targets.keys().filter(|k| k.0 == a && k.1 == vk::Format::R16G16B16A16_SFLOAT.as_raw()).next().copied() else { return }; let img = self.targets[&k].im.img;
        self.begin(); self.barrier(); self.rec.cmd_clear_color_image(img, GEN, &vk::ClearColorValue { float32: [0.0; 4] }, &[COLOR]); self.barrier(); self.tap = Some((o / 4, g)); let e = self.draw_(r, d); self.tap = None; self.begin(); self.barrier();
        let q = (self.up_off + 255) & !255; self.rec.cmd_copy_image_to_buffer(img, GEN, self.up_buf, &[vk::BufferImageCopy { buffer_offset: q as u64, image_subresource: vk::ImageSubresourceLayers { aspect_mask: vk::ImageAspectFlags::COLOR, layer_count: 1, ..Default::default() }, image_offset: vk::Offset3D { x: x as i32, y: y as i32, z: 0 }, image_extent: vk::Extent3D { width: 1, height: 1, depth: 1 }, ..Default::default() }]); self.up_off = q + 256; self.finish();
        let h = *(self.up.add(q) as *const [u16; 4]); if self.taps == 0 { let l = |a| vk::BufferImageCopy { buffer_offset: q as u64 + 64, image_subresource: vk::ImageSubresourceLayers { aspect_mask: a, layer_count: 1, ..Default::default() }, image_offset: vk::Offset3D { x: x as i32, y: y as i32, z: 0 }, image_extent: vk::Extent3D { width: 1, height: 1, depth: 1 }, ..Default::default() };
            let mut v: Vec<(String, vk::Image)> = vec![]; for (k, t) in &self.targets { if t.im.fmt == vk::Format::D32_SFLOAT_S8_UINT && t.im.w > x && t.im.h > y { v.push((format!("{:#x} gen {}", k.0, t.gen), t.im.img)); for (c, i) in &t.copies { if c.0 & 0x7fff_ffff > x && c.1 > y { v.push((format!("  copy {:#x}x{} gen {}", c.0, c.1, i.1), i.0.img)); } } } }
            for (n, i) in v { self.begin(); self.barrier(); self.rec.cmd_copy_image_to_buffer(i, GEN, self.up_buf, &[l(vk::ImageAspectFlags::STENCIL)]); self.finish(); let st = *self.up.add(q + 64); self.begin(); self.rec.cmd_copy_image_to_buffer(i, GEN, self.up_buf, &[l(vk::ImageAspectFlags::DEPTH)]); self.finish(); l!("TAP surface {n}: stencil {st:#x} depth {}", *(self.up.add(q + 64) as *const f32)); } } self.taps += 1; let f = h.map(|h| { let (s, e, m) = (if h >> 15 == 1 { -1.0 } else { 1.0 }, (h >> 10 & 31) as i32, (h & 1023) as f32); s * if e == 0 { m * 2f32.powi(-24) } else if e == 31 { if m == 0.0 { f32::INFINITY } else { f32::NAN } } else { (1.0 + m / 1024.0) * 2f32.powi(e - 15) } }); l!("TAP #{} at {t} -> {f:?} {e:?}", self.draws);
    }
    /// D1_STAGE_STATS=1 with D1_STAGES: what the GPU did with each draw of that frame.
    unsafe fn counters_begin(&mut self) {
        if self.counters.is_none() { let q = |t, f| self.dev.create_query_pool(&vk::QueryPoolCreateInfo::default().query_type(t).query_count(1).pipeline_statistics(f), None).unwrap(); use vk::QueryPipelineStatisticFlags as F;
            self.counters = Some((q(vk::QueryType::PIPELINE_STATISTICS, F::INPUT_ASSEMBLY_PRIMITIVES | F::CLIPPING_PRIMITIVES | F::FRAGMENT_SHADER_INVOCATIONS), q(vk::QueryType::OCCLUSION, F::empty()))); }
        let (a, b) = self.counters.unwrap(); self.rec.cmd_reset_query_pool(a, 0, 1); self.rec.cmd_reset_query_pool(b, 0, 1); self.rec.cmd_begin_query(a, 0, vk::QueryControlFlags::empty()); self.rec.cmd_begin_query(b, 0, vk::QueryControlFlags::PRECISE);
    }
    unsafe fn counters_end(&mut self, what: &str) {
        let (a, b) = self.counters.unwrap(); self.rec.cmd_end_query(a, 0); self.rec.cmd_end_query(b, 0); self.finish(); let (mut x, mut y) = ([[0u64; 3]; 1], [0u64; 1]); let f = vk::QueryResultFlags::TYPE_64 | vk::QueryResultFlags::WAIT;
        let _ = self.dev.get_query_pool_results(a, 0, &mut x, f); let _ = self.dev.get_query_pool_results(b, 0, &mut y, f); l!("COUNT #{} triangles {} on screen {} pixels shaded {} passed {} | {what}", self.draws, x[0][0], x[0][1], x[0][2], y[0]);
    }
    unsafe fn draw_(&mut self, r: &Regs, d: &Draw) -> Result<(), String> {
        let _p = prof::scope(2);
        let er = |e: vk::Result| format!("vulkan {e:?}"); let (c, s, u) = (&r.ctx, &r.sh, &r.uc); let mode = c[0x202] >> 4 & 7; let prim = u[0x242];
        if self.up_off + (8 << 20) > self.up_end() || self.fa_off + (8 << 20) > self.fa_end() || self.ordered > press::MOST + press::BACK[self.cur].load(Relaxed) { self.roll(); }
        // Has the GPU run out of work? Then it gets what there is, instead of waiting until the whole portion is recorded: it is done sooner, the game hears of it sooner and goes on sooner. `eager N` on the live link: from N draws on, 0 never.
        self.since += 1; let e = EAGER.load(Relaxed); if e > 0 && self.since >= e && self.since % 16 == 0 && !self.idle && self.open && self.desk.0.lock().unwrap().jobs.is_empty() { EAGERLY.fetch_add(1, Relaxed); self.roll(); }
        let f = |x: usize| f32::from_bits(c[x]);
        // A frame nobody will see (pace.rs): leave out what goes into the full-size surfaces, nearly all of the work. Smaller ones may be kept for later frames.
        if self.idle { let b = (0..8).map(|i| 0x318 + i * 15).find(|&b| c[0x8e] >> ((b - 0x318) / 15 * 4) & 15 != 0 && c[b] != 0 && c[b + 4] >> 2 & 31 != 0); let w = match b { Some(b) => ((c[b + 1] & 0x7ff) + 1) * 8, None => ((c[0x16] & 0x7ff) + 1) * 8 }; if (w >= 1600 || b.is_none() && w >= 1000) && mode <= 1 { return Ok(()) } }      // shadow maps too (1024 and 1536, depth only): they keep the last shown frame's shadows. Drawn twice for every picture they were a quarter of the second PC's work
        // And the steps made from those: bloom, haze, soft shadows, sharpening. Their sources have not changed, so what the last shown frame left is as good.
        if self.idle && SPARE.load(Relaxed) == 1 && mode <= 1 && screenish((2.0 * f(0x10f).abs()).round() as u32, (2.0 * f(0x111).abs()).round() as u32) { SPARED.fetch_add(1, Relaxed); return Ok(()) }
        let _whole = prof::spot(11); let sp = prof::spot(0);
        // Does this draw paint all of what it goes into? And does it change the depth?
        self.whole = d.count <= 6 && c[0x8e] & 15 == 15 && c[0x1e0] >> 30 & 1 == 0 && mode == 1 && c[0] & 3 == 0 && c[0x203] >> 6 & 1 == 0 && (c[0x10] & 3 == 0 || c[0x200] & 1 == 0 && (c[0x200] & 2 == 0 || c[0x200] >> 4 & 7 == 7)); /* a stencil or depth test, or a program that throws pixels away, leaves parts as they were: there the copy below still shows (the stuck picture in the flyovers, 26 Dec 2026) */ self.zw = c[0] & 3 != 0 || c[0x200] & 6 == 6; self.peek = false; if self.open /* else nothing is recorded yet, and `begin` puts a full stop first: one put down here went into the list the GPU had already got, and the driver fell over (29 Dec 2026) */ && self.zw && self.peeked.get() { self.barrier(); }
        // Colour targets
        let mut col: [Option<(u64, i32)>; 8] = [None; 8]; let mut size = (u32::MAX, u32::MAX);
        // Most draws go where the one before went: then its answer holds, as long as nothing was cleared, copied or made since. The registers that decide, all of them:
        let mut dep = None; let mut regs = [0u32; 128]; regs[..120].copy_from_slice(&c[0x318..0x390]); for (i, r) in [0x8e, 0x202, 5, 0x10, 0x12, 0x13, 0x16].into_iter().enumerate() { regs[120 + i] = c[r]; } regs[127] = self.targets.len() as u32;
        let special = prim == 6 && d.count == 3 && d.index == 0; let known = if special { None } else { self.went.as_ref().filter(|w| w.0 == regs).map(|w| w.1) };
        if let Some((k, z, n)) = known { (col, dep, size) = (k, z, n); } else { self.went = None;
        for i in 0..8 {
            let b = 0x318 + i * 15; if c[0x8e] >> (i * 4) & 15 == 0 || mode == 0 || c[b] == 0 { continue } let info = c[b + 4]; if info >> 2 & 31 == 0 { continue } // format 0: this slot is off (depth-only pass)
            let addr = (c[b] as u64) << 8 | ((c[b + 3] & 0x7ff) as u64) << 48; // slice of a 3D texture or cube
            // Drawing into another surface's compression data is how that surface gets cleared.
            let hit: Vec<_> = if !self.cmasks.contains_key(&addr) { vec![] } else { self.targets.iter().filter(|(k, t)| t.cmask == addr && k.0 != addr).map(|x| *x.0).collect() }; if !hit.is_empty() && self.staging() { l!("WIPE pass on {addr:#x} hits {hit:x?} after draw {}", self.draws); } if !hit.is_empty() { for k in hit { for (q, t) in self.targets.iter_mut() { if q.0 == k.0 { t.clear = true; } } } self.early.insert(addr); return Ok(()) }
            for x in [7, 9] { if c[b + x] != 0 && c[b + x] != c[b] { self.notes.insert((c[b + x] as u64) << 8); } }
            let Some(fmt) = cb_format(info >> 2 & 31, info >> 8 & 7) else { return Err(format!("target format {}/{}", info >> 2 & 31, info >> 8 & 7)) };
            let w = ((c[b + 1] & 0x7ff) + 1) * 8; let h = ((c[b + 2] & 0x3f_ffff) + 1) * 64 / w; if mode > 1 { let words = [c[b + 11], c[b + 12]]; 
                // That picture becomes the current one at this address, whatever else shares the memory: the copy that follows takes the latest. The driver calls it
                // whole numbers here, since it only moves bits. What will be read is the colour picture of the same layout, best of the same size.
                // A clear of a picture that waits on the shelf (its memory was last used in another size) is only noted in `early`, for the draw that follows. If none follows, this is the last chance: the map that bends
                // the picture behind a sniper's lens is cleared, painted if there is something to bend, closed and copied; without this the clear never happened.
                let own = if info >> 13 & 1 == 1 { (c[b + 7] as u64) << 8 } else { 0 }; let lost = own != 0 && self.early.contains(&own); let late = lost && WIPES.load(Relaxed) == 1;
                if lost { LOST.fetch_add(1, Relaxed); static TOLD: std::sync::Mutex<std::collections::BTreeSet<(u64, u32, u32)>> = std::sync::Mutex::new(std::collections::BTreeSet::new()); let mut t = TOLD.lock().unwrap(); if t.len() < 24 && t.insert((addr, w, h)) { l!("RENDERER {addr:#x} {w}x{h} is closed with a clear nobody drew after, {} (each surface is told once)", if late { "made now" } else { "lost" }); } }
                if late || self.targets.iter().any(|(k, t)| k.0 == addr && t.clear) {
                    let df = info >> 2 & 31; let whole = |n: u32| matches!(n, 4 | 5); let kin: Vec<i32> = (0..8).filter(|n| !whole(*n)).filter_map(|n| cb_format(df, n)).map(|f| f.as_raw()).collect();
                    let waits = if late && !self.targets.iter().any(|(k, t)| k.0 == addr && kin.contains(&k.1) && t.used == (w, h)) { self.shelf.iter().filter(|((k, u), _)| k.0 == addr && kin.contains(&k.1) && *u == (w, h)).max_by_key(|(_, t)| t.gen).map(|((k, _), _)| *k) } else { None };
                    let best = waits.or(self.targets.iter().filter(|(k, _)| k.0 == addr && kin.contains(&k.1)).max_by_key(|(k, t)| (k.1 == fmt.as_raw(), t.used == (w, h), t.gen)).map(|x| *x.0));
                    let k = match best { Some(k) => { let m = if late { own } else { self.targets[&k].cmask }; self.target(addr, w, h, vk::Format::from_raw(k.1), m).map_err(er)? } None => { let f = if whole(info >> 8 & 7) { cb_format(df, 0).or(cb_format(df, 7)).unwrap_or(fmt) } else { fmt }; self.target(addr, w, h, f, if info >> 13 & 1 == 1 { (c[b + 7] as u64) << 8 } else { 0 }).map_err(er)? } };
                    self.targets.get_mut(&k).unwrap().clear = true; self.fast_clear(k, words, df); }
                continue }
            if c[b + 5] & 31 == 8 && prim == 6 && d.count == 3 && d.index == 0 { if self.staging() { l!("WIPE early {addr:#x}"); } self.early.insert(addr); return Ok(()) } // clearing a surface we have not met yet
            self.whole &= (2.0 * f(0x10f).abs()) as u32 + 64 >= w && (2.0 * f(0x111).abs()) as u32 + 64 >= h; let k = self.target(addr, w, h, fmt, if info >> 13 & 1 == 1 { (c[b + 7] as u64) << 8 } else { 0 }).map_err(er)?; self.fast_clear(k, [c[b + 11], c[b + 12]], info >> 2 & 31); col[i] = Some(k); size = (size.0.min(self.targets[&k].im.w), size.1.min(self.targets[&k].im.h));
        }
        if mode > 1 { return Ok(()) }
        if c[5] != 0 { self.notes.insert((c[5] as u64) << 8); }
        self.whole = false; if c[0x10] & 3 != 0 && c[0x12] != 0 { let z = c[0x16]; let k = self.target((c[0x12] as u64) << 8, ((z & 0x7ff) + 1) * 8, ((z >> 11 & 0x7ff) + 1) * 8, vk::Format::D32_SFLOAT_S8_UINT, 0).map_err(er)?; { let t = self.targets.get_mut(&k).unwrap(); let at = (c[0x13] as u64) << 8; if t.stencil != at { t.stencil = at; self.seen.1 = usize::MAX; } } dep = Some(k); size = (size.0.min(self.targets[&k].im.w), size.1.min(self.targets[&k].im.h)); }
        if !special && size.0 != u32::MAX { regs[127] = self.targets.len() as u32; self.went = Some(Box::new((regs, (col, dep, size)))); } }
        if size.0 == u32::MAX { return Err("no render target".into()) }
        drop(sp); let sp = prof::spot(1);
        // Shaders
        let pg = |x: usize| (s[x] as u64) << 8 | (s[x + 1] as u64 & 0xff) << 40; let (vu, pu) = (&s[0x4c..0x5c], &s[0x0c..0x1c]);
        if c[0x2d5] != 0 { return Err(format!("shader stages {:#x}", c[0x2d5])) }
        let fetch = vu[0] as u64 | (vu[1] as u64 & 0xff) << 32; let fetch = if vu[1] != 0 && *self.fetches.entry(fetch).or_insert_with(|| cpu(fetch, 16).is_some() && length(fetch, true).is_some()) { fetch } else { 0 };
        let vs = self.shader(pg(0x48), fetch, false, vu, c).ok_or("vertex shader unreadable")?; // Depth only, and the game says the program neither discards pixels nor changes depth, stencil or coverage: then it does nothing. Shadows ran 14 million of them a frame.
        let idle_ps = col.iter().all(|k| k.is_none()) && c[0x203] & 0x1c7 == 0 && !self.staging();
        let ps = if pg(0x08) != 0 && !idle_ps { Some(self.shader(pg(0x08), 0, true, pu, c).ok_or("pixel shader unreadable")?) } else { None };
        if vs.bad || ps.as_ref().is_some_and(|p| p.bad) { return Err("shader not translated".into()) }
        // D1_TRAP=WORDS,IMAGES (tests): the first pictures with a certain pixel program, and in every second of them its draws left out.
        if let (Some(p), Some((n, k))) = (ps.as_ref(), live::trapped()) { if p.code.len() == n && p.images.len() == k { let im: Vec<String> = p.images.iter().map(|x| desc(pu, &x.r, 8).map_or("none".into(), |d| format!("{:x?}", d))).collect();
            if live::trap(self.frame, || format!("blend {:x} mask {:x} depth {:x} prim {prim} colours {:?} size {size:?} user {:x?} images {}", c[0x1e0], c[0x8e], c[0x200], col, pu, im.join(" | "))) { return Err("left out by the trap".into()) } } }
        drop(sp); { let _s = prof::spot(2); self.import(); if self.keep.due { self.keep_ask(); } }
        // Lights: the game marks each one's place in the stencil, without colour, and paints it right after, forty times a frame. Two passes each, and the second PC's chip took 2 ms a frame just to change between them.
        // The marking goes into the painting pass that is open, with all colours masked. `mark 0` on the live link: a pass of its own again.
        // Characters near by, above all in the intro and while they are beamed in: first a piece's depth with holes cut out, then its colours, piece after piece, up to 90 times a step, and again two passes each. The same way, but with their pixel program (it cuts the holes).
        let leaf = !idle_ps && ps.is_some() && dep.is_some() && prim != 17 && col.iter().all(|k| k.is_none()) && c[0x203] & 0x187 == 0 && c[0] & 3 == 0 && !self.staging() && PLANT.load(Relaxed) == 1;
        let mut pcol = col; let mut over = (idle_ps && MARK.load(Relaxed) == 1 || leaf) && self.tap.is_none() && match self.pass.get() { Some((c0, d0, s0)) if d0 == dep && s0 == size && c0.iter().any(|k| k.is_some()) => { pcol = c0; true } _ => false };
        let was = self.pass.get();
        self.into = (pcol, dep); let sp = prof::spot(3);
        // Images and samplers (these may record copies, so before the render pass)
        // Seven draws in eight have the pictures of the draw before. Same pass still open, same programs, same descriptors word for word: then the same set, without looking any of it up. Within an open pass only the surfaces
        // drawn into change, so it holds unless one of those is also read. `alike 0` on the live link: look everything up, to compare.
        let mut words = std::mem::take(&mut self.words.1); words.clear(); words.extend([vs.module.as_raw() as u32, (vs.module.as_raw() >> 32) as u32, ps.as_ref().map_or(0, |p| p.module.as_raw()) as u32, (ps.as_ref().map_or(0, |p| p.module.as_raw()) >> 32) as u32]); let mut into = false; let cut = dep.map(|k| self.targets[&k].stencil);
        for (w, sh, us) in [(0, Some(&vs), vu), (1, ps.as_ref(), pu)] { let Some(sh) = sh else { continue };
            for (i, x) in sh.images.iter().enumerate() { match if self.got[w].1 { self.got[w].0[i] } else { desc(us, &x.r, 8) } { Some(t) => { words.extend_from_slice(&t); let a = (t[0] as u64 | (t[1] as u64 & 0xff) << 32) << 8; into |= pcol.iter().flatten().chain(dep.iter()).any(|k| k.0 & 0xffff_ffff_ffff == a) || cut == Some(a) || self.loans.iter().any(|l| l.dst.0 == a && (dep == Some(l.src) || pcol.contains(&Some(l.src)))); } None => { words.push(1); into = true; } } }
            for x in &sh.samplers { words.extend_from_slice(&desc(us, &x.r, 4).unwrap_or_default()[..4]); } }
        let alike = !into && ALIKE.load(Relaxed) == 1 && self.pass.get() == Some((pcol, dep, size)) && self.last_set.0 == (self.cur, self.seq) && (self.seen.0, self.seen.1) == (self.frame, self.targets.len()) && self.words.0 == words && !self.testing && !self.staging();
        let here = (self.passes, self.cur, self.seq, self.frame, self.targets.len()); let sets = SETS.load(Relaxed); let inside = sets > 0 && !into && self.pass.get() == Some((pcol, dep, size)) && (self.seen.0, self.seen.1) == (self.frame, self.targets.len()) && !self.testing && !self.staging();
        let made = if alike || !inside { None } else if self.made.0 != here { self.made.0 = here; self.made.1.clear(); None } else { self.made.1.get(&words).map(|x| x.0) };
        let mut ii = Vec::new();
        if !alike && (made.is_none() || sets == 2) { for (w, sh, us) in [(0, Some(&vs), vu), (1, ps.as_ref(), pu)] { let Some(sh) = sh else { continue };
            for (i, x) in sh.images.iter().enumerate() { let v = match if self.got[w].1 { self.got[w].0[i] } else { desc(us, &x.r, 8) } { Some(t) => self.texture(t), None => { self.skip("texture descriptor unreadable"); self.blank(x.ty) } }; ii.push((x.binding as u32, vk::DescriptorType::SAMPLED_IMAGE, vk::DescriptorImageInfo { sampler: vk::Sampler::null(), image_view: v, image_layout: GEN })); }
            for x in &sh.samplers { let t = desc(us, &x.r, 4).unwrap_or_default(); let v = self.sampler([t[0], t[1], t[2], t[3]]); ii.push((x.binding as u32, vk::DescriptorType::SAMPLER, vk::DescriptorImageInfo { sampler: v, ..Default::default() })); } } }
        drop(sp); let sp = prof::spot(4);
        // Pipeline
        use vk::PrimitiveTopology as T; let topo = match prim { 1 => T::POINT_LIST, 2 => T::LINE_LIST, 3 => T::LINE_STRIP, 4 | 17 | 19 => T::TRIANGLE_LIST, 5 => T::TRIANGLE_FAN, 6 => T::TRIANGLE_STRIP, _ => return Err(format!("primitive type {prim}")) };
        let mut key = PipeKey { vs: vs.module.as_raw(), ps: ps.as_ref().map_or(0, |p| p.module.as_raw()), rect: if prim == 17 { vs.outputs | 0x8000_0000 } else { 0 }, fmt: [0; 8], depth: dep.map_or(0, |k| k.1), blend: [0; 8], mask: if over { 0 } else { c[0x8e] }, topo: topo.as_raw(), cull: c[0x205] & 7 };
        for i in 0..8 { if let Some(k) = pcol[i] { key.fmt[i] = k.1; key.blend[i] = if over { 0 } else { c[0x1e0 + i] }; } }
        // The pipeline for this is not there yet: it is ordered, and until then they get a pass of their own as before. Nobody waits.
        if over && leaf && !matches!(self.pipes.get(&key), Some(Some(Ok(_)))) {
            if !self.pipes.contains_key(&key) { recipes::pipeline(&key); self.pipes.insert(key.clone(), None); self.forge.order(key.clone(), None, false); } else if matches!(self.pipes.get(&key), Some(None)) { self.forge.collect(&mut self.pipes, &key, std::time::Duration::ZERO); }
            if !matches!(self.pipes.get(&key), Some(Some(Ok(_)))) { over = false; pcol = col; self.into = (col, dep); key.fmt = [0; 8]; key.blend = [0; 8]; key.mask = c[0x8e]; } }
        if over { if leaf { PLANTED.fetch_add(1, Relaxed); } else { MARKED.fetch_add(1, Relaxed); } }
        let pipe = match self.pipes.get(&key) { Some(Some(Ok(p))) => *p, _ => { let must = over || key.ps == 0 && !idle_ps || key.rect != 0 || d.count <= 6 && !(dep.is_some() && key.blend.iter().any(|b| b >> 30 & 1 == 1)) /* sparks and smoke in the world may come a few frames late; whole-screen steps and lettering are drawn once and kept */ || self.staging() || self.tap.is_some(); self.pipeline(&key, must)? } };
        drop(sp); let sp = prof::spot(5);
        // The same pictures as at the draw before, in the same command buffer: the same set again. Many draws in a row are of one material.
        let set = if alike { ALIKES.fetch_add(1, Relaxed); self.last_set.2 } else if let Some(set) = made { answer_(3);
            if sets == 2 { let what: Vec<_> = ii.iter().map(|(b, t, i)| (*b, t.as_raw(), i.sampler.as_raw(), i.image_view.as_raw())).collect(); answer_(6); if self.made.1.get(&words).is_none_or(|x| !x.1.is_empty() && x.1 != what) { answer_(7); } }
            /* what is in it is not known here: nothing equals this */ self.last_set.0 = (self.cur, self.seq); self.last_set.1.clear(); self.last_set.1.push((u32::MAX, 0, 0, 0)); self.last_set.2 = set; std::mem::swap(&mut self.words.0, &mut words); set } else { let what: Vec<_> = ii.iter().map(|(b, t, i)| (*b, t.as_raw(), i.sampler.as_raw(), i.image_view.as_raw())).collect(); let here = (self.cur, self.seq);
        let set = if self.last_set.0 == here && self.last_set.1 == what { self.last_set.2 } else { let _s = prof::spot(6);
        let mut set = self.dev.allocate_descriptor_sets(&vk::DescriptorSetAllocateInfo::default().descriptor_pool(self.pool).set_layouts(&[self.dsl])); if set.is_err() { self.roll(); set = self.dev.allocate_descriptor_sets(&vk::DescriptorSetAllocateInfo::default().descriptor_pool(self.pool).set_layouts(&[self.dsl])); } let set = set.map_err(er)?[0];
        let wr: Vec<_> = ii.iter().map(|(b, t, i)| vk::WriteDescriptorSet::default().dst_set(set).dst_binding(*b).descriptor_type(*t).image_info(std::slice::from_ref(i))).collect(); self.dev.update_descriptor_sets(&wr, &[]);
            self.last_set = ((self.cur, self.seq), what, set); set }; std::mem::swap(&mut self.words.0, &mut words);
            if inside && self.made.0 == (self.passes, self.cur, self.seq, self.frame, self.targets.len()) && self.pass.get().is_some() { let what = if sets == 2 { self.last_set.1.clone() } else { vec![] }; self.made.1.insert(self.words.0.clone(), (set, what)); } set }; self.words.1 = words;
        let mut push = [0u32; 38]; let put = |p: &mut [u32; 38], i: usize, v: u64| { p[i] = v as u32; p[i + 1] = (v >> 32) as u32; }; put(&mut push, 0, self.table_dev); push[2..18].copy_from_slice(vu); push[18..34].copy_from_slice(pu);
        drop(sp); let sp = prof::spot(7); self.big.clear();
        // The second thread gathers the constants (press.rs) and puts their addresses into `push`. (`early 2`, a test, needs them here.)
        let way = PRESS.load(Relaxed); let late = (press::built() && way > 0 && EARLY.load(Relaxed) < 2 && self.tap.is_none()).then(|| press::Late { vs: std::rc::Rc::as_ptr(&vs), ps: ps.as_ref().map_or(std::ptr::null(), |p| std::rc::Rc::as_ptr(p)), slot: self.cur, seq: self.seq, proof: if way == 2 { press::proof(&vs, vu, None) ^ ps.as_ref().map_or(0, |p| press::proof(p, pu, None).rotate_left(1)) | 1 } else { 0 } });
        if let Some(l) = late.as_ref().filter(|l| l.proof != 0) { let takes = if d.instances > 1 { None } else if d.index == 0 { Some((0, d.count as u64)) } else { cpu(d.index, d.count as usize * d.index_size as usize).and_then(|p| { let (mut lo, mut hi) = (u64::MAX, 0); for i in 0..d.count as usize { let x = if d.index_size == 4 { *((p + i * 4) as *const u32) } else { match *((p + i * 2) as *const u16) { 0xffff => u32::MAX, x => x as u32 } }; if x != u32::MAX { lo = lo.min(x as u64); hi = hi.max(x as u64 + 1); } } (lo < hi).then_some((lo, hi)) }) };
            press::note(&vs, vu, ps.as_ref().map(|p| (&**p, pu)), l.proof, takes, c[0x102]); }
        if late.is_some() { self.ordered += press::size(&vs) + ps.as_ref().map_or(0, |p| press::size(p)); } else { let a = self.flat(&vs, vu); put(&mut push, 34, a); if let Some(p) = &ps { let a = self.flat(p, pu); put(&mut push, 36, a); } } let big = std::mem::take(&mut self.big);
        drop(sp);
        // `early 2`: which bytes of the big buffers this draw takes its vertices from (by its lowest and highest index).
        if !big.is_empty() && !self.idle { let (mut lo, mut hi) = (0u64, d.count as u64); if d.index != 0 { if let Some(p) = cpu(d.index, d.count as usize * d.index_size as usize) { (lo, hi) = (u64::MAX, 0); for i in 0..d.count as usize { let x = if d.index_size == 4 { let x = *((p + i * 4) as *const u32); if x == u32::MAX { continue } x } else { let x = *((p + i * 2) as *const u16); if x == 0xffff { continue } x as u32 } as u64; lo = lo.min(x); hi = hi.max(x + 1); } } }
            for (a, n, st) in big { if st > 0 && lo < hi && hi * st <= n && d.instances <= 1 { self.used.insert((a + lo * st, (hi - lo) * st)); } else { self.odd += 1; } } }
        // Indices are copied into our buffer (quads become triangles)
        let (mut count, mut ix, mut short, mut from) = (d.count, None, false, vk::Buffer::null());
        if d.index != 0 || prim == 19 { let _p = prof::scope(7);
            let n = d.count as usize; let (sz, src) = (d.index_size as usize, if d.index != 0 { Some(cpu(d.index, n * d.index_size as usize).ok_or("index buffer unreadable")?) } else { None });
            let get = |i: usize| match src { Some(p) if sz == 4 => *((p + i * 4) as *const u32), Some(p) => *((p + i * 2) as *const u16) as u32, None => i as u32 };
            // In strips and fans one index value means "start a new strip"; Vulkan's value for that is all ones.
            let cut = if matches!(prim, 3 | 5 | 6) && c[0x2a5] & 1 == 1 { if sz == 4 { c[0x103] } else { c[0x103] & 0xffff } } else { u32::MAX }; let get = |i: usize| { let v = get(i); if v == cut { u32::MAX } else { v } };
            // Most draws can have their indices as they are: lists, and strips whose "new strip" value is the one Vulkan means. One by one is only for the rest.
            let plain = match src { Some(p) if prim == 4 || prim == 17 || matches!(prim, 1 | 2) || sz == 2 && cut == 0xffff || sz == 4 && cut == u32::MAX => Some(p), _ => None };
            // Where the chip shares the PC's memory it reads them where the game put them, like the vertices; the game keeps them until it is told that the work is done. (So does Project Tiger, everywhere.)
            // Copying them was 2.5 ms a step for 4,900 draws on the second PC. `direct 0/1/2` on the live link: never, where memory is shared, everywhere.
            let there = match (plain, DIRECT.load(Relaxed)) { (Some(p), m) if m == 2 || m == 1 && self.shared => { let p = p as usize; let e = p + n * sz; if !(self.lies.0 <= p && e <= self.lies.1) { self.lies = self.imports.range(..=p).next_back().map_or((1, 0, vk::Buffer::null()), |(s, x)| (*s, *s + x.0, x.1)); } /* mostly the piece of the draw before */ let (s, end, b) = self.lies; (s <= p && e <= end && (p - s) % sz == 0).then(|| (b, (p - s) as u64)) } _ => None };
            if let Some((b, o)) = there { from = b; short = sz == 2; ix = Some(o); STRAIGHT.fetch_add(1, Relaxed); }
            else if let Some(o) = plain.and_then(|p| self.copied.get(&(p as usize, n * sz)).copied()) { short = sz == 2; ix = Some(o as u64); }
            else if let Some(p) = plain { let o = (self.fa_off + 255) & !255; let bytes = n * sz; if o + bytes > self.fa_end() { return Err("index buffer too large".into()) } if twice() { self.copied.insert((p as usize, bytes), o); } if late.is_some() { self.rec.put(scribe::Do::Copy(d.index, self.fa.add(o) as usize, bytes, if way == 2 { hash(std::slice::from_raw_parts(p as *const u8, bytes)) | 1 } else { 0 })); } else { std::ptr::copy_nonoverlapping(p as *const u8, self.fa.add(o), bytes); } self.fa_off = o + bytes; short = sz == 2; ix = Some(o as u64); }
            else {
            let o = (self.fa_off + 255) & !255; let need = if prim == 19 { n / 4 * 6 } else { n }; if o + need * 4 > self.fa_end() { return Err("index buffer too large".into()) } let out = std::slice::from_raw_parts_mut(self.fa.add(o) as *mut u32, need);
            if prim == 19 { for q in 0..n / 4 { for (j, k) in [0, 1, 2, 0, 2, 3].iter().enumerate() { out[q * 6 + j] = get(q * 4 + k); } } } else { for (i, x) in out.iter_mut().enumerate() { *x = get(i); } } self.fa_off = o + need * 4; count = need as u32; ix = Some(o as u64); }
        }
        if self.testing && !ii.is_empty() && self.selftests < 3 { self.selftests += 1; for r in [0x4eusize] { let t = s[r] as usize | (s[r + 1] as usize) << 32; self.selftest(t); if let Some(p) = cpu(t as u64, 16) { self.selftest(*(p as *const usize) & 0xff_ffff_ffff); } } if let Some(p) = &ps { l!("SELFTEST images {:x?} descriptors {:x?}", p.images, ii.iter().map(|x| (x.0, x.1, x.2.image_view)).collect::<Vec<_>>()); } l!("SELFTEST push {push:x?}"); }
        { let now = col.iter().flatten().next().copied(); if self.last_col != now { if let Some(k) = self.last_col { if !self.meshes && self.targets.contains_key(&k) { self.stage(k, "drawn"); } } self.last_col = now; } }
        let _p2 = prof::scope(8); let count_it = self.stats && self.staging(); let pk = (pcol, dep, size); let peeks = !vs.images.is_empty(); let same = self.open && !count_it && self.pass.get() == Some(pk) && !(peeks && self.loose.get()); if !same { self.begin(); if peeks { if self.loose.get() { self.barrier(); } else { self.barrier_if(); } } else { self.barrier_narrow(); } self.fresh.set(false); }
        let area = vk::Rect2D { offset: Default::default(), extent: vk::Extent2D { width: size.0, height: size.1 } };
        let sp = prof::spot(8); let last = if same { 0 } else { pcol.iter().rposition(|x| x.is_some()).map_or(0, |i| i + 1) }; let att: Vec<_> = pcol[..last].iter().map(|k| vk::RenderingAttachmentInfo::default().image_view(k.map_or(vk::ImageView::null(), |k| self.targets[&k].im.view)).image_layout(GEN).load_op(vk::AttachmentLoadOp::LOAD).store_op(vk::AttachmentStoreOp::STORE)).collect();
        let da = vk::RenderingAttachmentInfo::default().image_view(dep.map_or(vk::ImageView::null(), |k| self.targets[&k].att)).image_layout(GEN).load_op(vk::AttachmentLoadOp::LOAD).store_op(vk::AttachmentStoreOp::STORE);
        let mut ri = vk::RenderingInfo::default().render_area(area).layer_count(1).color_attachments(&att); if dep.is_some() { ri = ri.depth_attachment(&da).stencil_attachment(&da); }
        drop(sp); let vte = c[0x206]; let g = |b: u32, r: usize, d: f32| if vte >> b & 1 == 1 { f(r) } else { d }; let (xs, xo, ys, yo, zs, zo) = (g(0, 0x10f, 1.0), g(1, 0x110, 0.0), g(2, 0x111, 1.0), g(3, 0x112, 0.0), g(4, 0x113, 1.0), g(5, 0x114, 0.0));
        // The flat interface keeps its shape in a window that is not 16:9 (view.rs): everything drawn straight into the 1920x1080 picture that is shown, except what fills it. (The world can be that large too, but goes into surfaces of its own.)
        let small = if xs == 960.0 && ys.abs() == 540.0 && xo == 960.0 && yo == 540.0 && view::squeeze() != (1.0, 1.0) && col.iter().flatten().next().is_some_and(|k| place::is_shown(k.0)) { self.piece.map_or_else(|| pages::settled(r, d), |p| p.0) } else { [1.0, 0.0, 1.0, 0.0] }; let (xs, xo, ys, yo) = (xs * small[0], xo * small[0] + small[1], ys * small[2], yo * small[2] + small[3]); let (xs, xo, ys, yo) = self.scene.map_or((xs, xo, ys, yo), |q| (xs * q[0], xo * q[0] + q[1] * xs / 960.0, ys * q[2], yo * q[2] + q[3] * ys.abs() / 540.0));
        let vp = vk::Viewport { x: xo - xs, y: yo - ys, width: 2.0 * xs, height: 2.0 * ys, min_depth: zo.clamp(0.0, 1.0), max_depth: (zo + zs).clamp(0.0, 1.0) }; if vp.width == 0.0 || vp.height == 0.0 { return Err("empty viewport".into()) }
        let (tl, br) = (c[0x90], c[0x91]); let (x0, y0) = (tl & 0x7fff, tl >> 16 & 0x7fff); let (x1, y1) = ((br & 0x7fff).min(size.0), (br >> 16 & 0x7fff).min(size.1)); let (x0, x1, y0, y1) = if small == [1.0, 0.0, 1.0, 0.0] { (x0, x1, y0, y1) } else { let m = |v: u32, k: f32, o: f32, w: u32| if v == 0 || v >= w { v } else { (v as f32 * k + o).round().max(0.0) as u32 }; (m(x0, small[0], small[1], 1920), m(x1, small[0], small[1], 1920), m(y0, small[2], small[3], 1080), m(y1, small[2], small[3], 1080)) }; let (x0, x1) = self.piece.map_or((x0, x1), |(_, [a, b])| (x0.max(a.round() as u32), x1.min(b.round() as u32))); if x0 >= x1 || y0 >= y1 { return Err("empty scissor".into()) }
        // D1_STAGE_CONST=36: for draws of that many corners, the constants and pictures the pixel shader gets.
        if self.stats && self.staging() && env("D1_STAGE_CONST").and_then(|x| x.parse().ok()) == Some(d.count) { if let Some(p) = &ps { let mut w = format!("CONST #{} ps {:x}", self.draws, pg(0x08));
            for f in &p.flat { if f.dwords != 4 { continue } if let Some(q) = chase(pu, &f.r, 4) { let v = *(q as *const [u32; 4]); let a = v[0] as u64 | (v[1] as u64 & 0xffff) << 32; if v[1] >> 16 & 0x3fff != 16 { continue }
                let n = (v[2] as usize).min(48); let _ = write!(w, "\n   constants at {a:#x}, slot {:x?}", &f.r.offs[..f.r.nlevels as usize]); if let Some(b) = cpu(a, n * 16) { for i in 0..n { let r = *((b + i * 16) as *const [f32; 4]); if r != [0.0; 4] { let _ = write!(w, "\n     +{:x} {r:?}", i * 16); } } } else { w += " unreadable"; } } }
            for x in &p.images { if let Some(t) = desc(pu, &x.r, 8) { let a = (t[0] as u64 | (t[1] as u64 & 0xff) << 32) << 8; let _ = write!(w, "\n   memory of image {} at {a:#x}: {:x?} drawn {:?}", x.binding, cpu(a, 64).map(|b| *(b as *const [u32; 8])), self.targets.iter().filter(|(k, t)| k.0 == a || t.stencil == a).map(|(k, t)| (k.0, t.im.w, t.im.h, t.im.fmt, t.gen)).collect::<Vec<_>>()); } }
            for x in &p.images { let _ = write!(w, "\n   image {} type {} int {} {:x?}", x.binding, x.ty, x.is_int, desc(pu, &x.r, 8)); } for x in &p.samplers { let _ = write!(w, "\n   sampler {} {:x?}", x.binding, desc(pu, &x.r, 4)); } l!("{w}"); } }
        if count_it { self.counters_begin(); }
        if !same && flow() { let vol = d.count; if col.iter().all(|k| k.is_none()) { l!("FLOW colourless: ps {} idle {idle_ps} over {over} ctl {:x} mode {mode} open {:?} mine {:?}", ps.is_some(), c[0x203], was.map(|p| (p.0.iter().flatten().count(), p.1, p.2)), (dep, size)); } l!("FLOW pass {} | {} | depth {:x}/{} test {} write {} func {} | {}x{} from {x0},{y0} count {vol} blend {:x} mask {:x}", col.iter().flatten().map(|k| format!("{:x}/{}", k.0, k.1)).collect::<Vec<_>>().join(" "), self.draws, dep.map_or(0, |k| k.0), dep.map_or(0, |k| k.1), c[0x200] >> 1 & 1, c[0x200] >> 2 & 1, c[0x200] >> 4 & 7, x1 - x0, y1 - y0, c[0x1e0] >> 30 & 1, c[0x8e]); }
        if !same { self.time_begin(|| format!("{}x{} {}{}", size.0, size.1, col.iter().flatten().map(|k| format!("{:?} ", vk::Format::from_raw(k.1))).collect::<String>(), if dep.is_some() { "depth" } else { "" })); self.rec.cmd_begin_rendering(&ri); self.pass.set(Some(pk)); self.passes += 1; } 
        let dc = if dep.is_some() { c[0x200] } else { 0 }; let mut st = scribe::State { pipe, set, push, vp: [vp.x, vp.y, vp.width, vp.height, vp.min_depth, vp.max_depth], sc: [x0, y0, x1 - x0, y1 - y0], dc, bounds: { let u = |v: f32| if v.is_finite() { v.clamp(0.0, 1.0) } else { 0.0 }; [u(f(8)), u(f(9)).max(u(f(8)))] }, bias: scribe::bias(dep.is_some(), c), stencil: dc & 1 != 0 && self.tap.is_none(), blend: [f(0x105), f(0x106), f(0x107), f(0x108)], faces: [scribe::Face { ops: [vk::StencilOp::KEEP; 3], func: 0, mask: 0, wmask: 0, re: 0 }; 2] };
        // Stencil. The console can write a value other than the one it compares with (op 4) and has logic ops; Vulkan writes the reference.
        { let two = dc >> 7 & 1 == 1; for (face, rm, sh, fs) in [(0usize, c[0x10c], 0, 8), (1, if two { c[0x10d] } else { c[0x10c] }, if two { 12 } else { 0 }, if two { 20 } else { 8 })] {
            use vk::StencilOp as O; let (test, mask, wmask, opval) = (rm & 255, rm >> 8 & 255, rm >> 16 & 255, rm >> 24); let func = dc >> fs & 7; let ops = [c[0x10b] >> sh & 15, c[0x10b] >> (sh + 4) & 15, c[0x10b] >> (sh + 8) & 15]; let free = func == 0 || func == 7; // the comparison ignores the reference
            let mut re = test; for o in ops { match o { 4 if free || !ops.contains(&3) && dc & 1 == 0 => re = opval, 2 if free => re = 255, _ => {} } }
            let op = |o: u32| match o { 0 => O::KEEP, 1 => O::ZERO, 2 | 3 | 4 => O::REPLACE, 5 => O::INCREMENT_AND_CLAMP, 6 => O::DECREMENT_AND_CLAMP, 7 => O::INVERT, 8 => O::INCREMENT_AND_WRAP, 9 => O::DECREMENT_AND_WRAP, _ => O::KEEP };
            if dc & 1 != 0 && ops.iter().any(|&o| o > 9 || o == 4 && !free && opval != test || (5..=9).contains(&o) && o != 7 && opval != 1) { self.skip(&format!("stencil op {ops:?} value {opval} against {test} (approximated)")); }
            st.faces[face] = scribe::Face { ops: [op(ops[0]), op(ops[1]), op(ops[2])], func: func as i32, mask, wmask, re };
        } }
        // A clear of depth or stencil is a rectangle with special switches; the values are in registers.
        if c[0] & 3 != 0 && dep.is_some() && x1 > x0 && y1 > y0 { let mut asp = vk::ImageAspectFlags::empty(); if c[0] & 1 != 0 { asp |= vk::ImageAspectFlags::DEPTH; } if c[0] & 2 != 0 { asp |= vk::ImageAspectFlags::STENCIL; }
            let r = |v: f32, o: f32, m: u32| ((o - v.abs()).max(0.0) as u32, ((o + v.abs()).ceil() as u32).min(m)); let ((vx0, vx1), (vy0, vy1)) = (r(xs, xo, size.0), r(ys, yo, size.1)); let (cx0, cy0, cx1, cy1) = (x0.max(vx0), y0.max(vy0), x1.min(vx1), y1.min(vy1));
            if cx1 > cx0 && cy1 > cy0 { self.rec.put(scribe::Do::Draw(st, scribe::What::Nothing, late)); self.rec.cmd_clear_attachments(&[vk::ClearAttachment { aspect_mask: asp, color_attachment: 0, clear_value: vk::ClearValue { depth_stencil: vk::ClearDepthStencilValue { depth: f(0xb).clamp(0.0, 1.0), stencil: c[0xa] & 255 } } }], &[vk::ClearRect { rect: vk::Rect2D { offset: vk::Offset2D { x: cx0 as i32, y: cy0 as i32 }, extent: vk::Extent2D { width: cx1 - cx0, height: cy1 - cy0 } }, base_array_layer: 0, layer_count: 1 }]); } }
        else { self.rec.put(scribe::Do::Draw(st, match ix { Some(o) => scribe::What::Indexed(from, o, short, count, d.instances), None => scribe::What::Plain(count, d.instances) }, late)); }
        if self.peek { self.peeked.set(true); } let _s = prof::spot(9); if count_it { self.end_pass(); self.counters_end(&format!("n{} vs {:x} ps {:x}", d.count, pg(0x48), pg(0x08))); } self.gen += 1; let g = self.gen; let z = c[0] & 3 != 0 || dc & 6 == 6 || dc & 1 != 0 && (c[0x10c] >> 16 | c[0x10d] >> 16) & 255 != 0; // depth only tested, not written: it has not changed
        for k in col.iter().flatten().chain(dep.iter().filter(|_| z)) { self.targets.get_mut(k).unwrap().gen = g; }
        // Lights mark their place in the stencil, one after another; the depth stays as it is, and so does the copy of it that they read (13 full-size copies a frame in orbit, half of a laptop's time).
        if c[0] & 1 != 0 || dc & 6 == 6 || !self.inplace { if let (Some(k), true) = (&dep, z) { self.targets.get_mut(k).unwrap().deep = g; } }
        // D1_STAGE_LAST=12: also a picture after each of the first 12 draws into the screen itself.
        if self.staging() && self.lastonly > 0 { if let Some(k) = col[0] { let w = self.targets[&k].im.w; if self.late.0 != self.frame { self.late = (self.frame, 0); } if w >= 1600 && (k.1 == vk::Format::R8G8B8A8_UNORM.as_raw() || k.1 == vk::Format::R8G8B8A8_SRGB.as_raw()) && d.count <= 6 && self.late.1 < self.lastonly { self.late.1 += 1; self.stage(k, &format!("screen n{} ps {:x}", d.count, pg(0x08))); } } }
        // D1_STAGES with D1_STAGE_MESHES=1: only the state after each draw of real geometry, with the textures it used.
        if self.meshes && self.staging() && d.count > 40 && d.index != 0 { if let Some(k) = col.iter().flatten().next().copied() { let mut w = format!("n{} vs {:x} ps {:x}", d.count, pg(0x48), pg(0x08)); if let Some(sh) = &ps { for x in &sh.images { if let Some(t) = desc(pu, &x.r, 8) { let _ = write!(w, " [{:x} {}x{} f{}/{} t{} ty{} m{}-{} sel{:x}]", (t[0] as u64 | (t[1] as u64 & 0xff) << 32) << 8, (t[2] & 0x3fff) + 1, (t[2] >> 14 & 0x3fff) + 1, t[1] >> 20 & 63, t[1] >> 26 & 15, t[3] >> 20 & 31, t[3] >> 28, t[3] >> 12 & 15, t[3] >> 16 & 15, t[3] & 0xfff); } } } self.stage(k, &w); } }
        Ok(())
    }
    /// The game's memory may have changed (a copy among its commands, or a new list): copy indices anew.
    pub unsafe fn moved(&mut self) { self.copied.clear(); self.collect(); }
    /// D1_SELFTEST: does the GPU read the same bytes the CPU wrote, and does a clear survive the capture path?
    unsafe fn selftest(&mut self, a: usize) {
        self.finish(); let Some((&s, &(_, b, _, d))) = self.imports.range(..=a).next_back() else { return l!("SELFTEST {a:#x} not imported") };
        self.begin(); self.rec.cmd_copy_buffer(b, self.up_buf, &[vk::BufferCopy { src_offset: (a - s) as u64, dst_offset: 0, size: 64 }]); self.finish();
        let (g, c) = (std::slice::from_raw_parts(self.up as *const u32, 16), std::slice::from_raw_parts(a as *const u32, 16)); let i = Self::idx(a); let e = *self.table.add(i);
        l!("SELFTEST {a:#x} gpu==cpu {} table entry gives {:#x}, expected {:#x}; gpu {g:x?}", g == c, e.wrapping_add((a - BASE) as u64), d + (a - s) as u64);
    }
    /// The pipeline for a draw. Made by the threads of forge.rs, several at once. A frame waits for new ones 50 ms at most, then draws come without that piece until it is there: some drivers take
    /// 0.1 s for each, a map brings hundreds, and Destiny ends itself when a frame takes 20 s. must: wait for it anyway (whole-screen steps and shadows, which may be drawn once and kept).
    unsafe fn pipeline(&mut self, k: &PipeKey, must: bool) -> Result<vk::Pipeline, String> {
        if !self.pipes.contains_key(k) {
            let mut rect = None; if k.rect != 0 { let m = k.rect & 0x7fff_ffff; if !self.rects.contains_key(&m) { let mut n = 0; let p = gcn::gcn_rect_gs(m, &mut n); let r = self.dev.create_shader_module(&vk::ShaderModuleCreateInfo::default().code(std::slice::from_raw_parts(p, n)), None); gcn::gcn_free_words(p); self.rects.insert(m, r.map_err(|e| format!("Vulkan: {e:?}"))?); } rect = Some(self.rects[&m]); }
            if self.tap.is_none() { recipes::pipeline(k); } self.pipes.insert(k.clone(), None); self.forge.order(k.clone(), rect, must); }
        if self.waited.0 != self.frame { self.waited = (self.frame, 0.0); } let t = std::time::Instant::now(); let left = std::time::Duration::from_secs_f64(if must { 60.0 } else { (0.016f64.min(0.5 / pace::rate() as f64) - self.waited.1).max(0.0) });
        let _p = prof::scope(8); self.forge.collect(&mut self.pipes, k, left); if !must { self.waited.1 += t.elapsed().as_secs_f64(); }
        match self.pipes[k] { Some(Ok(p)) => Ok(p), Some(Err(e)) => Err(format!("Vulkan: {e:?}")), None => Err("its pipeline is still being made".into()) }
    }

    /// Let go of textures that have not been drawn with for longest, once all of them take more than their share of the card's memory (55 %; at a third a big map threw out and fetched back hundreds a second). Destiny streams
    /// new ones in as one walks about; a map brought 13 GB in four minutes. They are made again if needed. Nothing the GPU may still be using is touched:
    /// 60 frames are many more submissions than there are slots.
    unsafe fn tidy(&mut self) {
        let _p = prof::scope(15); let short = std::mem::take(&mut self.short);
        if self.frame % 60 == 15 { self.stale.clear(); self.again.2 = if self.texs.values().map(|t| t.im.size).sum::<u64>() > self.room / 10 * 6 { 150 } else { 900 } * (pace::rate() as u64 / 30).max(1);     // steps unseen; sooner once the store fills up, or the clean-up below throws them out first
            let mut v: Vec<_> = self.texs.iter().filter(|(k, t)| (k[6] == 3 || k[6] == 0 && k[5] == 0 /* a cube is no picture for anybody else */ && t.im.mem == vk::DeviceMemory::null()) && t.seen != u64::MAX && t.seen + self.again.2 < self.frame).map(|(k, t)| (t.seen, *k, (t.im.w, t.im.h, t.im.fmt.as_raw(), if k[6] == 3 { (k[4] >> 8 & 0xff) - (k[4] & 0xff) + 1 } else { 1 }))).collect();
            v.sort_unstable_by(|a, b| b.0.cmp(&a.0)); for (_, k, (w, h, f, n)) in v { self.stale.entry((w, h, f, n.min(32 - w.max(h).leading_zeros()))).or_default().push(k); }
            if self.frame % 600 == 15 { l!("RENDERER streamed textures: {} took the image of an old one, {} were made", self.again.0, self.again.1); } }
        if self.frame % 30 == 0 || short && self.old.is_empty() { let all: u64 = self.texs.values().map(|t| t.im.size).sum(); if short { self.room = self.room.min(all / 10 * 9); } let room = { let (u, s) = (even::CARD[0].load(Relaxed) << 20, even::CARD[1].load(Relaxed) << 20); let r = allowed(self.room, all, self.pool_.idle(), u, s); if r < self.room { self.pool_.short = true; } r }; /* there is less than we were told: a new share, and no more of half the store in one go (0.42 s) */ if all > room || short { let goal = room / 10 * 9;
            let mut v: Vec<_> = self.texs.iter().filter(|(_, t)| t.seen != u64::MAX && t.seen + 2 * pace::rate() as u64 <= self.frame).map(|(k, t)| (t.seen, *k, t.im.size)).collect(); v.sort_by_key(|x| x.0); let mut left = all; self.old.clear(); for (_, k, size) in v { if left <= goal { break } left -= size; self.old.push(k); } self.old.reverse();
            l!("RENDERER textures: {} MB, letting go of {}{}", all >> 20, self.old.len(), if short { " (memory was short)" } else { "" }); } }
        for _ in 0..if self.old.len() > 400 { 30 } else { 12 } { let Some(k) = self.old.pop() else { break }; if !self.texs.get(&k).is_some_and(|t| t.seen + 2 * pace::rate() as u64 <= self.frame) { continue } self.drop_tex(k); } // a few per frame, so that nobody notices
        if HEIRS[0].load(Relaxed) == 1 && self.frame % 4 == 1 { if let Some(k) = heir(self.texs.iter().map(|(k, t)| (k, t.seen)), None, self.frame, 120 * pace::rate() as u64) { self.drop_tex(k); HEIRS[2].fetch_add(1, Relaxed); } }
        if self.frame % 60 == 0 { IDLE.store(self.pool_.idle(), Relaxed); STORED.store(self.texs.values().map(|t| t.im.size).sum(), Relaxed); }
    }
    /// Show the surface the game asked for, scaled to the window.
    /// Our page over the finished picture. Its own picture goes to the card only when something on it has changed.
    unsafe fn page(&mut self, addr: u64, w: u32, h: u32, talk: bool) {
        let Some((im, to, fmt, tw, th)) = self.targets.iter().filter(|(k, _)| k.0 == addr).max_by_key(|(_, t)| t.gen).map(|(_, t)| (t.im.img, t.im.view, t.im.fmt, t.im.w, t.im.h)) else { return }; let (aw, ah) = (tw, th); let (tw, th) = (w.min(tw), h.min(th));
        let have = self.sheet.as_ref().filter(|i| i.0.fmt == fmt).map_or((0, 0), |i| (i.0.w, i.0.h)); let (at, end, up) = ((self.up_off + 255) & !255, self.up_end(), self.up); let mut new = 0;
        let put = |b: &[u8]| if at + b.len() <= end { std::ptr::copy_nonoverlapping(b.as_ptr(), up.add(at), b.len()); new = b.len(); true } else { false }; let Some((rect, pieces)) = (if talk { chat::picture(tw, th, have, put) } else { pages::picture(tw, th, have, put) }) else { return }; let [x, y, pw, ph] = rect;
        if have != (pw, ph) { if new == 0 { return } if let Some(i) = self.sheet.take() { self.destroy(i.0); self.begin(); }
            if self.layer.as_ref().is_none_or(|l| !l.fits(fmt)) { match layer::Layer::new(&self.dev, fmt) { Ok(l) => { l!("RENDERER a layer for our pages, {fmt:?}"); self.layer = Some(l); } Err(e) => return self.skip(&format!("the pages' layer: {e:?}")) } }
            let Ok(i) = self.image(pw, ph, fmt, vk::ImageUsageFlags::TRANSFER_DST | vk::ImageUsageFlags::SAMPLED) else { return }; let set = self.layer.as_mut().unwrap().set(&self.dev, i.view); match set { Ok(s) => self.sheet = Some((i, s)), Err(_) => { self.destroy(i); return } } }
        let Some((t, set)) = self.sheet.as_ref().map(|i| (i.0.img, i.1)) else { return }; let l = self.layer.as_ref().unwrap(); let l = (l.pipe, l.pl, set); self.barrier();
        if new > 0 { self.up_off = at + new; self.rec.cmd_copy_buffer_to_image(self.up_buf, t, GEN, &[vk::BufferImageCopy { buffer_offset: at as u64, image_subresource: vk::ImageSubresourceLayers { aspect_mask: vk::ImageAspectFlags::COLOR, layer_count: 1, ..Default::default() }, image_extent: vk::Extent3D { width: pw, height: ph, depth: 1 }, ..Default::default() }]); self.barrier(); }
        // narrower like the rest of the interface, around the middle
        let (kx, ky) = view::squeeze(); let (cx, cy) = (tw as f32 / 2.0, th as f32 / 2.0); let m = |v: f32, c: f32, k: f32| c + (v - c) * k; let r = |v: f32| v.round() as i32;
        let pieces: Vec<layer::Piece> = pieces.iter().map(|([a, b, c, d], q)| { let (x0, y0, x1, y1) = (r(m(*a, cx, kx)), r(m(*b, cy, ky)), r(m(a + c, cx, kx)), r(m(b + d, cy, ky))); let (x0, x1) = if talk { (x0, x1) } else { (if *a <= 0.5 { 0 } else { x0 }, if a + c >= pw as f32 - 0.5 { tw as i32 } else { x1 }) };      // on a wide screen its edges run on to the picture's
            ([x0, y0, x1 - x0, y1 - y0], *q) }).collect();
        let (o, s) = ([m(x as f32, cx, kx), m(y as f32, cy, ky)], [1.0 / (pw as f32 * kx), 1.0 / (ph as f32 * ky)]); let _ = im; self.rec.own(move |d, cb| layer::lay(d, cb, l, to, (aw, ah), o, s, &pieces)); self.barrier();
    }
    pub unsafe fn present(&mut self, addr: u64, w: u32, h: u32, frame: u64) {
        place::shown(addr);
        if FLOW.load(Relaxed) > 0 { FLOW.store((FLOW.load(Relaxed) + 1) % 3, Relaxed); l!("FLOW frame {frame}"); }
        guard::tell(); self.fresh.set(false); self.frame = frame; gcn::turn(); prof::step(self.idle); prof::frame(frame); let _p = prof::scope(10); if self.lost { return } let hidden = self.idle; self.idle = pace::late(self.piled()) && !self.staging(); if self.idle { self.left = frame + 1; } if !hidden { SHOWN.fetch_add(1, Relaxed); } if hidden { self.idles += 1; self.roll(); return } self.tidy(); if frame % 600 < 2 && self.idles > 0 { l!("PACE {} frames not drawn so far", self.idles); } if gamelog::due("D1_LOSE", frame) { LOSE.store(if env("D1_LOSE_HOW").is_some_and(|x| x == "hang") { 2 } else { 1 }, Relaxed); }
        match LOSE.swap(0, Relaxed) { 0 => {} 1 => { l!("RENDERER test: pretending the device was lost"); self.lost = true; return }
            _ => { l!("RENDERER test: a program without end, the device will be lost"); let (q, at) = (self.q, self.zero_dev); self.rec.put(scribe::Do::Other(Box::new(move |d, _| { if let Err(e) = crate::endless::hang(d, q, FAMILY.load(Relaxed), at) { l!("RENDERER test: that did not work: {e:?}"); } }))); self.rec.send(); } }
        if self.sc.is_null() && self.swapchain().is_err() { return }
        if window::renew() && self.swapchain().is_err() { return }
        { let bad = { let mut l = self.showing.0.lock().unwrap(); while l.0 { l = self.showing.1.wait(l).unwrap(); } std::mem::take(&mut l.1) }; if bad && self.swapchain().is_err() { return } }      // the window's pictures belong to one thread at a time
        let _w = prof::few(16); let r = self.sc_fn.acquire_next_image(self.sc, 1_000_000_000, vk::Semaphore::null(), self.sync); let i = match r { Ok((i, _)) => i, Err(_) => { let _ = self.swapchain(); return } };
        let _ = self.dev.wait_for_fences(&[self.sync], true, 1_000_000_000); drop(_w); let _ = self.dev.reset_fences(&[self.sync]);
        let img = self.sc_images[i as usize]; self.begin();
        if let Some(k) = self.targets.iter().filter(|(k, _)| k.0 == addr).max_by_key(|(_, t)| t.gen).map(|x| *x.0) { self.owing(k); }
        let src = self.targets.iter().filter(|(k, _)| k.0 == addr).max_by_key(|(_, t)| t.gen).map(|(_, t)| (t.im.img, t.im.w, t.im.h));
        let s = vk::ImageSubresourceLayers { aspect_mask: vk::ImageAspectFlags::COLOR, layer_count: 1, ..Default::default() }; let o = |x: u32, y: u32| vk::Offset3D { x: x as i32, y: y as i32, z: 1 };
        // The picture keeps its shape: black bars where the window has another one.
        let (sw, sh) = (self.sc_ext.width, self.sc_ext.height); let (pw, ph) = src.map_or((w, h), |(_, tw, th)| (w.min(tw), h.min(th))); view::window(sw, sh, window::natural()); let (from, to) = window::fit(pw, ph, sw, sh); window::shown(pw, ph, sw, sh);
        // The bars stay in each of the window's pictures: they are painted once, and again every ten seconds in case something else got there. Before, all of the second PC's 2560x1600 were cleared in every frame.
        if self.bars.len() > 16 { self.bars.clear(); } let has = HAND.load(Relaxed) == 1 && self.bars.iter().any(|x| x.0 == img && x.1 == to && frame < x.2 + 300); if !has { self.bars.retain(|x| x.0 != img); }
        self.layout(img, vk::ImageAspectFlags::COLOR, if has { vk::ImageLayout::PRESENT_SRC_KHR } else { vk::ImageLayout::UNDEFINED }, GEN);
        if to != [0, 0, sw, sh] && !has { self.bars.push((img, to, frame)); self.rec.cmd_clear_color_image(img, GEN, &vk::ClearColorValue { float32: [0.0, 0.0, 0.0, 1.0] }, &[COLOR]); self.barrier(); }
        if let Some((im, tw, th)) = src.filter(|x| pages::wants_back(w.min(x.1))) { let (w, h) = (w.min(tw), h.min(th)); let o = (self.up_off + 255) & !255; let n = (w * h * 4) as usize; if o + n <= self.up_end() { self.barrier();
            self.rec.cmd_copy_image_to_buffer(im, GEN, self.up_buf, &[vk::BufferImageCopy { buffer_offset: o as u64, image_subresource: s, image_extent: vk::Extent3D { width: w, height: h, depth: 1 }, ..Default::default() }]); self.finish(); pages::back(w, h, std::slice::from_raw_parts(self.up.add(o), n)); self.begin(); } }
        // F8 (report.rs): the picture as the game made it, without our own page and the chat over it
        if let Some((im, tw, th)) = src.filter(|_| report::wants()) { let (w, h) = (w.min(tw), h.min(th)); let o = (self.up_off + 255) & !255; let n = (w * h * 4) as usize; if o + n <= self.up_end() { self.barrier();
            self.rec.cmd_copy_image_to_buffer(im, GEN, self.up_buf, &[vk::BufferImageCopy { buffer_offset: o as u64, image_subresource: s, image_extent: vk::Extent3D { width: w, height: h, depth: 1 }, ..Default::default() }]); self.finish(); report::picture(w, h, std::slice::from_raw_parts(self.up.add(o), n)); self.begin(); } }
        sized(); pages::wide(src.map_or(w, |x| w.min(x.1))); if pages::visible() { self.page(addr, w, h, false); } if chat::visible() { std::mem::swap(&mut self.sheet, &mut self.slip); self.page(addr, w, h, true); std::mem::swap(&mut self.sheet, &mut self.slip); }
        match src { Some((im, _, _)) => self.rec.cmd_blit_image(im, GEN, img, GEN, &[vk::ImageBlit { src_subresource: s, dst_subresource: s, src_offsets: [vk::Offset3D { x: from[0] as i32, y: from[1] as i32, z: 0 }, o(from[0] + from[2], from[1] + from[3])], dst_offsets: [vk::Offset3D { x: to[0] as i32, y: to[1] as i32, z: 0 }, o(to[0] + to[2], to[1] + to[3])] }], vk::Filter::LINEAR),
            None => { self.rec.cmd_clear_color_image(img, GEN, &vk::ClearColorValue { float32: [0.1, 0.0, 0.1, 1.0] }, &[COLOR]); self.skip("presented surface was never drawn"); } }
        self.layout(img, vk::ImageAspectFlags::COLOR, GEN, vk::ImageLayout::PRESENT_SRC_KHR);
        if let Some((im, tw, th)) = src { if env("D1_SELFTEST").is_some() && frame == 90 { self.barrier(); self.rec.cmd_clear_color_image(im, GEN, &vk::ClearColorValue { float32: [1.0, 0.0, 1.0, 1.0] }, &[COLOR]); } if gamelog::due("D1_SHOT", frame) { self.shot(im, w.min(tw), h.min(th), frame); } }
        // The live link's clips: shrunk by the GPU, read after the wait that happens here anyway.
        let mut snap = None; if let (Some((im, tw, th)), Some(whose)) = (src, live::due(frame)) { let sw = whose.0; let (w, h) = (w.min(tw), h.min(th)); let (sw, sh) = if sw >= w { (w, h) } else { (sw, ((sw * h) as f32 / w.max(1) as f32 * view::WIDE / view::shape()) as u32) };      /* asked for the whole size: pixel for pixel. A window that is not quite 16:9 made 1071 lines of 1080, and edges cannot be judged by that (30 Dec 2026) */ let n = (sw * sh * 4) as usize; let off = (self.up_off + 255) & !255;
            if self.small.as_ref().is_some_and(|i| (i.w, i.h) != (sw, sh)) { let i = self.small.take().unwrap(); self.destroy(i); self.begin(); }
            if self.small.is_none() { self.small = self.image(sw, sh, vk::Format::R8G8B8A8_UNORM, vk::ImageUsageFlags::TRANSFER_SRC | vk::ImageUsageFlags::TRANSFER_DST | vk::ImageUsageFlags::SAMPLED).ok(); }
            if let (Some(t), true) = (self.small.as_ref().map(|i| i.img), off + n <= self.up_end()) { self.barrier(); self.rec.cmd_blit_image(im, GEN, t, GEN, &[vk::ImageBlit { src_subresource: s, dst_subresource: s, src_offsets: [Default::default(), o(w, h)], dst_offsets: [Default::default(), o(sw, sh)] }], vk::Filter::LINEAR); self.barrier();
                self.rec.cmd_copy_image_to_buffer(t, GEN, self.up_buf, &[vk::BufferImageCopy { buffer_offset: off as u64, image_subresource: s, image_extent: vk::Extent3D { width: sw, height: sh, depth: 1 }, ..Default::default() }]); snap = Some((whose, sw, sh, off, n)); } }
        self.signal = self.sems.get(i as usize).copied(); let sem: Vec<_> = self.signal.into_iter().collect(); self.ready = frame; if snap.is_some() { self.finish(); } else { self.roll(); } if self.lost { return } if let Some((whose, w, h, off, n)) = snap { live::picture(whose, frame, w, h, std::slice::from_raw_parts(self.up.add(off), n).to_vec()); }
        // The second thread shows the picture as well, after what it is made of, and nobody waits for that. D1_ASIDE=0: this one waits for the other and shows it itself.
        let aside = { static T: std::sync::OnceLock<bool> = std::sync::OnceLock::new(); *T.get_or_init(|| env("D1_ASIDE").is_some_and(|x| x == "1")) };
        if aside { self.showing.0.lock().unwrap().0 = true; let (f, q, sc, s, sem) = (self.sc_fn.clone(), self.q, self.sc, self.showing.clone(), sem.clone()); self.rec.put(scribe::Do::Other(Box::new(move |_, _| { let r = f.queue_present(q, &vk::PresentInfoKHR::default().wait_semaphores(&sem).swapchains(&[sc]).image_indices(&[i])); let mut l = s.0.lock().unwrap(); *l = (false, r.is_err()); s.1.notify_all(); }))); self.rec.send(); } else { self.rec.drain(); }
        self.rec.turn(); self.twin_turn();
        { static TRY: std::sync::OnceLock<bool> = std::sync::OnceLock::new(); if *TRY.get_or_init(|| env("D1_TRY").is_some_and(|x| x == "watch")) { let n = (GetTickCount64() / 20_000 % 2) as u32; if prof::WATCH.swap(n, Relaxed) != n { l!("TRY stopwatch in one step of eight: {n}"); } } }      // D1_TRY=watch: by turns, 20 s each
         if !aside && self.sc_fn.queue_present(self.q, &vk::PresentInfoKHR::default().wait_semaphores(&sem).swapchains(&[self.sc]).image_indices(&[i])).is_err() { let _ = self.swapchain(); }
    }
    /// Save exactly what the game drew (not the window) as a BMP next to the log.
    unsafe fn shot(&mut self, im: vk::Image, w: u32, h: u32, frame: u64) {
        let o = (self.up_off + 255) & !255; let n = (w * h * 4) as usize; if o + n > self.up_end() { return } self.barrier();
        self.rec.cmd_copy_image_to_buffer(im, GEN, self.up_buf, &[vk::BufferImageCopy { buffer_offset: o as u64, image_subresource: vk::ImageSubresourceLayers { aspect_mask: vk::ImageAspectFlags::COLOR, layer_count: 1, ..Default::default() }, image_extent: vk::Extent3D { width: w, height: h, depth: 1 }, ..Default::default() }]); self.finish();
        let p = std::slice::from_raw_parts(self.up.add(o), n); let mut f = Vec::with_capacity(n + 54); f.extend(b"BM"); for x in [(n + 54) as u32, 0, 54, 40, w, (-(h as i32)) as u32, 0x20_0001, 0, n as u32, 2835, 2835, 0, 0] { f.extend(x.to_le_bytes()); } for c in p.chunks_exact(4) { f.extend([c[2], c[1], c[0], 255]); }
        let name = format!("{}.frame{frame}.bmp", env("D1_LOG").unwrap_or_default()); let _ = std::fs::write(&name, f); l!("RENDERER saved frame {frame}"); self.begin();
    }
}
const COLOR: vk::ImageSubresourceRange = vk::ImageSubresourceRange { aspect_mask: vk::ImageAspectFlags::COLOR, base_mip_level: 0, level_count: 1, base_array_layer: 0, layer_count: 1 };
/// The wipe colour from the two clear registers. cf: the console's colour format, needed for its compact HDR ones.
/// A piece is drawn several times in a picture (shadows, depth, colours): in a recorded fight 4,011 of 4,647 draws had the indices of an earlier one in the same portion, 6.9 of 9.4 MB. They are copied once then. D1_TWICE=0: for every draw, as before.
fn twice() -> bool { static T: std::sync::OnceLock<bool> = std::sync::OnceLock::new(); *T.get_or_init(|| env("D1_TWICE").is_none_or(|x| x != "0")) }
fn clear_value(f: vk::Format, c: [u32; 2], cf: u32) -> vk::ClearColorValue {
    use vk::Format as F; let b = c[0].to_le_bytes(); let half = |h: u32| { let (s, e, m) = (h >> 15 & 1, h >> 10 & 31, h & 1023); let v = if e == 0 { m as f32 / 1024.0 * 2f32.powi(-14) } else { (1.0 + m as f32 / 1024.0) * 2f32.powi(e as i32 - 15) }; if s == 1 { -v } else { v } };
    // 7e3: 3 exponent and 7 fraction bits; 6e4: 4 exponent and 6 fraction bits
    let small = |v: u32| { let (mb, bias) = if cf == 30 { (7, 3) } else { (6, 7) }; let (e, m) = (v >> mb, (v & ((1 << mb) - 1)) as f32 / (1 << mb) as f32); if e == 0 { m * 2f32.powi(1 - bias) } else { (1.0 + m) * 2f32.powi(e as i32 - bias) } };
    let fl = |x: [f32; 4]| vk::ClearColorValue { float32: x };
    match f {
        F::R16G16B16A16_SFLOAT if cf == 30 || cf == 31 => fl([small(c[0] & 1023), small(c[0] >> 10 & 1023), small(c[0] >> 20 & 1023), (c[0] >> 30) as f32 / 3.0]),
        F::R16G16B16A16_SFLOAT => fl([half(c[0] & 0xffff), half(c[0] >> 16), half(c[1] & 0xffff), half(c[1] >> 16)]), F::R16G16_SFLOAT => fl([half(c[0] & 0xffff), half(c[0] >> 16), 0.0, 1.0]),
        F::R16G16B16A16_UNORM => fl([c[0] & 0xffff, c[0] >> 16, c[1] & 0xffff, c[1] >> 16].map(|x| x as f32 / 65535.0)), F::A2B10G10R10_UNORM_PACK32 => fl([(c[0] & 1023) as f32 / 1023.0, (c[0] >> 10 & 1023) as f32 / 1023.0, (c[0] >> 20 & 1023) as f32 / 1023.0, (c[0] >> 30) as f32 / 3.0]),
        F::R32_SFLOAT | F::R32G32_SFLOAT => fl([f32::from_bits(c[0]), f32::from_bits(c[1]), 0.0, 1.0]), F::R8_UNORM => fl([b[0] as f32 / 255.0, 0.0, 0.0, 1.0]), F::R8G8_UNORM => fl([b[0] as f32 / 255.0, b[1] as f32 / 255.0, 0.0, 1.0]),
        F::R8G8B8A8_UNORM | F::R8G8B8A8_SRGB => fl(b.map(|x| x as f32 / 255.0)), F::R8G8B8A8_UINT => vk::ClearColorValue { uint32: b.map(|x| x as u32) }, _ => fl([0.0; 4]) }
}
/// The constants a shader reads through known pointers, as they are now.
unsafe fn flat_words(s: &Shader, user: &[u32]) -> Vec<u32> { let mut v = vec![]; flat_only(s, user, &mut v); v }
/// Without what lies behind the buffers: enough for their formats.
unsafe fn flat_only(s: &Shader, user: &[u32], v: &mut Vec<u32>) {
    v.clear(); v.resize(s.flat_dwords as usize + 16, 0); for f in &s.flat { let d = &mut v[f.at as usize..f.at as usize + f.dwords as usize]; if let Some(p) = chase(user, &f.r, d.len()) { d.copy_from_slice(std::slice::from_raw_parts(p as *const u32, d.len())); } }
}
unsafe fn flat_into(s: &Shader, user: &[u32], v: &mut Vec<u32>) {
    flat_only(s, user, v);
    // What the program reads of the buffers named there; past a buffer's end the console gives 0. Several pieces of one buffer follow each other.
    let (mut last, mut from) = ((u16::MAX, 0usize, 0usize), 0u64); for d in &s.deep {
        if d.v != last.0 { let w = &v[d.v as usize..d.v as usize + 3]; let a = w[0] as u64 | (w[1] as u64 & 0xffff) << 32; let n = (w[2] as u64 * ((w[1] >> 16 & 0x3fff) as u64).max(1)).min(1 << 20) as usize & !3; last = (d.v, if a & 3 == 0 && n > 0 { cpu(a, n.min(16384)).unwrap_or(0) } else { 0 }, n.min(16384)); from = a; }
        let (_, p, n) = last; let (o, want) = (d.off as usize, d.dwords as usize); let k = inside(o, want, n); if k < want { odd(s, 0, d, n, (want - k) as u32); } if k == 0 { continue }
        // Not all of the buffer is there: then only the piece asked for has to be.
        let p = if p != 0 { p + o } else { match if from & 3 == 0 { cpu(from + o as u64, k * 4) } else { None } { Some(p) => { DEEP[1].fetch_add(1, Relaxed); p } None => { odd(s, 2, d, n, k as u32); continue } } };
        v[d.at as usize..d.at as usize + k].copy_from_slice(std::slice::from_raw_parts(p as *const u32, k)); }
}
/// Constants fetched for the draws' blocks: dwords past a buffer's end (0 there), pieces of buffers that are not there as a whole, dwords that are not there at all (0 too).
pub static DEEP: [AtomicU32; 3] = [const { AtomicU32::new(0) }; 3];
/// Count it, and name each place once.
#[cold] fn odd(s: &Shader, what: usize, d: &gcn::Deep, n: usize, dwords: u32) {
    DEEP[what].fetch_add(dwords, Relaxed); static SEEN: std::sync::Mutex<std::collections::BTreeSet<(u64, u16, usize)>> = std::sync::Mutex::new(std::collections::BTreeSet::new());
    let m = s.module.as_raw(); let mut g = SEEN.lock().unwrap(); if g.len() < 300 && g.insert((m, d.at, what)) { l!("RENDERER constants: program {m:x} reads {} dwords at {} of a buffer of {n} bytes: {}", d.dwords, d.off, if what == 0 { "past its end" } else { "not there" }); }
}
/// How many of `want` dwords from byte `o` on lie in a buffer of `n` bytes.
fn inside(o: usize, want: usize, n: usize) -> usize { want.min(n.saturating_sub(o) / 4) }
#[test] fn nothing_past_the_end() { assert_eq!([inside(0, 4, 16), inside(8, 4, 16), inside(16, 1, 16), inside(400, 2, 0), inside(12, 2, 19)], [4, 2, 0, 0, 1]); }
/// The formats of the buffers it reads: they are built into the translation.
unsafe fn buffer_formats(s: &Shader, user: &[u32]) -> u64 { if s.vsharps.is_empty() { return 0 } let v = flat_words(s, user); s.vsharps.iter().fold(1, |h: u64, &i| (h ^ (v[i as usize + 3] & 0x7ffff) as u64).wrapping_mul(0x9E3779B97F4A7C15).rotate_left(7)) }
/// Which interpolated inputs a pixel program names, one bit each.
unsafe fn attributes(c: &[u32]) -> u32 { let (mut i, mut m) = (0, 0); while i < c.len() { let mut n = gcn::Inst::default(); if gcn::gcn_decode(c[i..].as_ptr(), c.len() - i, &mut n) != 0 || n.dwords == 0 { return u32::MAX } if c[i] >> 26 == 0x32 { m |= 1 << (c[i] >> 10 & 31); } i += n.dwords as usize; } m }
/// Which colour targets have the console's compact HDR formats, and so a highest value: 2 bits each, 1 = 7e3, 2 = 6e4.
fn col_max(c: &[u32]) -> u32 { (0..8).fold(0, |a, i| a | if c[0x1c5] >> (4 * i) & 15 == 0 { 0 } else { match c[0x318 + i * 15 + 4] >> 2 & 31 { 30 => 1, 31 => 2, _ => 0 } } << (2 * i)) }
pub(crate) fn factor(v: u32) -> vk::BlendFactor { use vk::BlendFactor as B; const F: [vk::BlendFactor; 21] = [B::ZERO, B::ONE, B::SRC_COLOR, B::ONE_MINUS_SRC_COLOR, B::SRC_ALPHA, B::ONE_MINUS_SRC_ALPHA, B::DST_ALPHA, B::ONE_MINUS_DST_ALPHA, B::DST_COLOR, B::ONE_MINUS_DST_COLOR, B::SRC_ALPHA_SATURATE, B::ONE, B::ONE, B::CONSTANT_COLOR, B::ONE_MINUS_CONSTANT_COLOR, B::SRC_COLOR, B::ONE_MINUS_SRC_COLOR, B::SRC_ALPHA, B::ONE_MINUS_SRC_ALPHA, B::CONSTANT_ALPHA, B::ONE_MINUS_CONSTANT_ALPHA]; F.get((v & 31) as usize).copied().unwrap_or(B::ONE) }
pub(crate) fn op(v: u32) -> vk::BlendOp { match v & 7 { 1 => vk::BlendOp::SUBTRACT, 2 => vk::BlendOp::MIN, 3 => vk::BlendOp::MAX, 4 => vk::BlendOp::REVERSE_SUBTRACT, _ => vk::BlendOp::ADD } }
/// Colour buffer format and number type. num: 0 unorm, 1 snorm, 4 uint, 5 sint, 6 srgb, 7 float
fn cb_format(f: u32, n: u32) -> Option<vk::Format> {
    use vk::Format as F; let p = |un, sn, ui, si, sr, fl| Some(match n { 1 => sn, 4 => ui, 5 => si, 6 => sr, 7 => fl, _ => un });
    match f { 1 => p(F::R8_UNORM, F::R8_SNORM, F::R8_UINT, F::R8_SINT, F::R8_SRGB, F::R8_UNORM), 2 => p(F::R16_UNORM, F::R16_SNORM, F::R16_UINT, F::R16_SINT, F::R16_UNORM, F::R16_SFLOAT), 3 => p(F::R8G8_UNORM, F::R8G8_SNORM, F::R8G8_UINT, F::R8G8_SINT, F::R8G8_SRGB, F::R8G8_UNORM),
        4 => p(F::R32_SFLOAT, F::R32_SFLOAT, F::R32_UINT, F::R32_SINT, F::R32_SFLOAT, F::R32_SFLOAT), 5 => p(F::R16G16_UNORM, F::R16G16_SNORM, F::R16G16_UINT, F::R16G16_SINT, F::R16G16_UNORM, F::R16G16_SFLOAT), 6 | 7 => Some(F::B10G11R11_UFLOAT_PACK32), 8 | 9 => Some(if n == 4 { F::A2B10G10R10_UINT_PACK32 } else { F::A2B10G10R10_UNORM_PACK32 }),
        10 => p(F::R8G8B8A8_UNORM, F::R8G8B8A8_SNORM, F::R8G8B8A8_UINT, F::R8G8B8A8_SINT, F::R8G8B8A8_SRGB, F::R8G8B8A8_UNORM), 11 => p(F::R32G32_SFLOAT, F::R32G32_SFLOAT, F::R32G32_UINT, F::R32G32_SINT, F::R32G32_SFLOAT, F::R32G32_SFLOAT), 12 => p(F::R16G16B16A16_UNORM, F::R16G16B16A16_SNORM, F::R16G16B16A16_UINT, F::R16G16B16A16_SINT, F::R16G16B16A16_UNORM, F::R16G16B16A16_SFLOAT),
        13 | 14 => p(F::R32G32B32A32_SFLOAT, F::R32G32B32A32_SFLOAT, F::R32G32B32A32_UINT, F::R32G32B32A32_SINT, F::R32G32B32A32_SFLOAT, F::R32G32B32A32_SFLOAT), 16 => Some(F::R5G6B5_UNORM_PACK16), 17 => Some(F::A1R5G5B5_UNORM_PACK16), 19 => Some(F::R4G4B4A4_UNORM_PACK16),
        30 | 31 => Some(F::R16G16B16A16_SFLOAT), _ => None } // Xbox One's compact HDR colours (7e3 and 6e4 floats); 16-bit floats hold every value of both
}
/// Texture format: (format, bytes per element, texels per element side)
fn tex_format(d: u32, n: u32) -> Option<(vk::Format, u32, u32)> {
    use vk::Format as F; let (s, sn) = (n == 9, n == 1 || n == 6); let bc = |a, b, c: bool, k| Some((if c { a } else { b }, k, 4));
    match d { 35 => return bc(F::BC1_RGBA_SRGB_BLOCK, F::BC1_RGBA_UNORM_BLOCK, s, 8), 36 => return bc(F::BC2_SRGB_BLOCK, F::BC2_UNORM_BLOCK, s, 16), 37 => return bc(F::BC3_SRGB_BLOCK, F::BC3_UNORM_BLOCK, s, 16), 38 => return bc(F::BC4_SNORM_BLOCK, F::BC4_UNORM_BLOCK, sn, 8), 39 => return bc(F::BC5_SNORM_BLOCK, F::BC5_UNORM_BLOCK, sn, 16), 40 => return bc(F::BC6H_SFLOAT_BLOCK, F::BC6H_UFLOAT_BLOCK, sn, 16), 41 => return bc(F::BC7_SRGB_BLOCK, F::BC7_UNORM_BLOCK, s, 16), _ => {} }
    let num = match n { 9 => 6, 6 => 1, 2 => 4, 3 => 5, x => x }; if d == 0 || d > 19 || num > 7 { return None } let b = match d { 1 => 1, 2 | 3 | 16 | 17 | 19 => 2, 4..=10 => 4, 11 | 12 => 8, 14 => 16, _ => return None }; Some((cb_format(d, num)?, b, 1))
}
/// A few samples from all over: enough to notice another texture in the same place.
fn hash_few(b: &[u8], many: usize) -> u64 { let n = b.len() / 8; let mut h = n as u64; for i in 0..many.min(n) { let o = i * (n - 1) / (many - 1) * 8; h = (h ^ u64::from_le_bytes(b[o..o + 8].try_into().unwrap())).wrapping_mul(0x9E3779B97F4A7C15); h ^= h >> 29; } h }
/// For the big textures of the world, 22 MB some: 64 bytes of every 2 KB. They are streamed in by whole levels, so a change is never smaller than that.
fn hash_pages(b: &[u8]) -> u64 { let _p = prof::scope(5); let mut h = b.len() as u64; for c in b.chunks(8192) { for x in c[..c.len().min(64)].chunks_exact(8) { h = (h ^ u64::from_le_bytes(x.try_into().unwrap())).wrapping_mul(0x9E3779B97F4A7C15).rotate_left(29); } } h }
fn hash(b: &[u8]) -> u64 { let _p = prof::scope(5); const K: u64 = 0x9E3779B97F4A7C15; let mut v = [0xcbf29ce484222325u64, 1, 2, 3]; let c = b.chunks_exact(32); let rest = c.remainder(); // four lanes, which the CPU works on at once
    for c in c { for i in 0..4 { v[i] = (v[i] ^ u64::from_le_bytes(c[i * 8..i * 8 + 8].try_into().unwrap())).wrapping_mul(K); v[i] ^= v[i] >> 29; } }
    for c in rest.chunks(8) { let mut x = [0u8; 8]; x[..c.len()].copy_from_slice(c); v[0] = (v[0] ^ u64::from_le_bytes(x)).wrapping_mul(K); v[0] ^= v[0] >> 29; } let mut h = v[0]; for x in &v[1..] { h = (h ^ x).wrapping_mul(K); h ^= h >> 29; } h }
/// Follow a descriptor or constant reference from user data to its address.
unsafe fn chase(u: &[u32], r: &gcn::Ref, n: usize) -> Option<usize> {
    let i = r.user as usize; let mut p = *u.get(i)? as u64 | (*u.get(i + 1)? as u64 & 0xff) << 32;
    for l in 0..r.nlevels as usize { let a = p + r.offs[l] as u64; if l + 1 == r.nlevels as usize { return cpu(a, n * 4) } p = *(cpu(a, 8)? as *const u64) & 0xff_ffff_ffff; } None
}
unsafe fn desc(u: &[u32], r: &gcn::Ref, n: usize) -> Option<[u32; 8]> {
    let mut o = [0u32; 8]; if r.nlevels == 0 { let i = r.user as usize; o[..n].copy_from_slice(u.get(i..i + n)?); } else { o[..n].copy_from_slice(std::slice::from_raw_parts(chase(u, r, n)? as *const u32, n)); } Some(o)
}
unsafe extern "C" fn desc_cb(c: *mut c_void, r: *const gcn::Ref, n: i32, o: *mut u32) -> i32 { let c = &mut *(c as *mut recipes::Asked); let d = desc(&c.user, &*r, n as usize); let mut a = [0u32; 15]; a[..6].copy_from_slice(&recipes::words(&*r, n)); a[6] = d.is_none() as u32;
    let r = match d { Some(d) => { std::ptr::copy_nonoverlapping(d.as_ptr(), o, n as usize); a[7..7 + n as usize].copy_from_slice(&d[..n as usize]); 0 } None => -1 }; if !c.log.iter().any(|x| x[..6] == a[..6]) { c.log.push(a); } r }
pub unsafe fn length(a: u64, fetch: bool) -> Option<usize> {
    let mut i = 0; while i < 1 << 16 { let p = cpu(a + i as u64 * 4, 16)?; let mut n = gcn::Inst::default(); if gcn::gcn_decode(p as *const u32, 4, &mut n) != 0 || n.dwords == 0 { return None } i += n.dwords as usize; if !fetch && n.enc == gcn::SOPP && n.op == 1 { return Some(i) } if fetch && n.enc == gcn::SOP1 && n.op == 32 { return Some(i) } } None
}
pub unsafe fn disasm(c: &[u32]) -> String { let (mut s, mut i) = (String::new(), 0); while i < c.len() { let mut n = gcn::Inst::default(); if gcn::gcn_decode(c[i..].as_ptr(), c.len() - i, &mut n) != 0 || n.dwords == 0 { break } let mut b = [0 as c_char; 256]; gcn::gcn_disasm(&n, i as u32 * 4, b.as_mut_ptr(), 256); let _ = writeln!(s, "{:05x} {}", i * 4, cs(b.as_ptr())); i += n.dwords as usize; } s }
