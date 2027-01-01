// SPDX-License-Identifier: GPL-2.0-or-later
//! GPU command processor. Packet and register numbers follow AMD's public Sea Islands (GFX7) documentation.
//! Two streams run together: the constant engine (CE) prepares shader tables, the draw engine (DE) consumes them.
use super::*;
use std::fmt::Write as _;

pub struct Regs { pub ctx: Vec<u32>, pub sh: Vec<u32>, pub uc: Vec<u32>, pub cfg: Vec<u32> }
#[derive(Clone, Copy, Default, Debug)]
pub struct Draw { pub count: u32, pub index: u64, pub index_size: u32, pub instances: u32, pub base_vertex: u32 }
struct Gpu {
    vk: Option<vk::Vk>, vk_tried: bool,
    r: Regs, cram: Vec<u32>, submits: u64, unknown: std::collections::BTreeMap<u32, u64>,
    index_base: u64, index_max: u32, index_type: u32, instances: u32, ind_base: u64,
    /// Register shadowing (CONTEXT_CONTROL): memory images of context, shader and user-config registers.
    shadow: [u64; 3], shadowing: bool,
    ce_base: u64, sh_base: u64, scratch: [u32; 16],
    ce: Vec<(u64, usize, usize)>, ce_count: u64, de_count: u64, after: Vec<(u64, Vec<u32>)>, dispatches: u64, draws: u64, dump: Option<String>,
    /// Where the constant engine wrote lately.
    ring: Ring,
}
unsafe impl Send for Gpu {}
static GPU: std::sync::Mutex<Option<Gpu>> = std::sync::Mutex::new(None);
/// The driver's copy program, known by a sum (FNV-1a) of its disassembly: the text itself is Microsoft's and does not belong in our source.
const COPY_CS: u64 = 0x8b67_ec0f_93e2_8c85;
fn new() -> Gpu { Gpu { vk: None, vk_tried: false, r: Regs { ctx: vec![0; 0x400], sh: vec![0; 0x400], uc: vec![0; 0x2000], cfg: vec![0; 0xc00] }, cram: vec![0; 0x4000], submits: 0, unknown: Default::default(), index_base: 0, index_max: 0, index_type: 0, instances: 1, ind_base: 0, shadow: [0; 3], shadowing: false, ce_base: 0, sh_base: 0, scratch: [0; 16], ce: vec![], ce_count: 0, de_count: 0, after: vec![], dispatches: 0, draws: 0, dump: None, ring: Ring(vec![], u64::MAX) } }

/// The stretches the constant engine wrote since the second drawing thread was last waited for, and where the next one after the last begins. That thread gathers a draw's constants a little later (press.rs): before anything of theirs is
/// written over, it is waited for.
struct Ring(Vec<(u64, u64)>, u64);
impl Ring { fn over(&mut self, a: u64, n: u64) -> bool {
    let e = a + n; if let Some(l) = self.0.last_mut() { if a >= l.1 && a - l.1 < 4096 && e <= self.1 { l.1 = e; return false } }
    let hit = self.0.len() >= 128 || self.0.iter().any(|x| a < x.1 && x.0 < e); if hit { self.0.clear(); } self.1 = self.0.iter().map(|x| x.0).filter(|s| *s >= e).min().unwrap_or(u64::MAX); self.0.push((a, e)); hit
} }
unsafe fn constants(g: &mut Gpu, a: u64, o: usize, k: usize) { if vk::press::built() && g.ring.over(a & !3, k as u64 * 4) { if let Some(v) = g.vk.as_mut() { v.caught_up(); } } write(a, &g.cram[o..o + k], "constant dump"); }
/// GPU address to CPU address: identical except the driver's fixed block.
pub unsafe fn cpu(a: u64, n: usize) -> Option<usize> {
    let a = (a & 0xff_ffff_ffff) as usize;
    if (0x40_0000..0x40_8000).contains(&a) { let f = kmd::FIXED.load(Relaxed); return Some(if f != 0 { f + a - 0x40_0000 } else { a }) }
    mem::ok(a, n).then_some(a)
}
unsafe fn write(a: u64, v: &[u32], what: &str) {
    match cpu(a & !3, v.len() * 4) { Some(p) => { vk::press::wrote(p, v.len() * 4, match what { "constant dump" => "the constant engine", "label" | "time" => "a label", _ => "the register image" }); for (i, x) in v.iter().enumerate() { AtomicU32::from_ptr((p + i * 4) as *mut u32).store(*x, std::sync::atomic::Ordering::Release) } } None => l!("GPU {what}: bad address {a:#x}, write dropped") }
}
unsafe fn buf(a: u64, n: usize) -> Option<&'static [u32]> { cpu(a, n * 4).map(|p| std::slice::from_raw_parts(p as *const u32, n)) }

/// Ask for a text dump of the next whole frame's draws.
pub static DUMP: AtomicU32 = AtomicU32::new(0);
pub fn frame_edge(k: u64) {
    unsafe { trace::tick(k); }
    if env("D1_DUMP_FRAME").is_none() && DUMP.load(Relaxed) == 0 { return } if DUMP.load(Relaxed) == 3 || gamelog::due("D1_DUMP_FRAME", k) { GPU.lock().unwrap().as_mut().map(|g| g.dump = None); DUMP.store(1, Relaxed) } else if DUMP.load(Relaxed) != 0 {
        let mut g = GPU.lock().unwrap(); DUMP.store(0, Relaxed);
        if let Some(t) = g.as_mut().and_then(|g| g.dump.take()) { let _ = std::fs::write(format!("{}.frame.txt", env("D1_LOG").unwrap_or_default()), t); l!("frame {k} draws dumped"); }
    }
}

// The console's GPU works through its lists while the game goes on. So does a thread of its own here where the processor is the slow part (chips that share the PC's memory; D1_ASYNC=1 or 0
// decides otherwise): on the second PC 33 ms of drawing and 11 ms of game came one after the other. At most one whole frame waits (depth); whoever frees memory waits until all is done.
enum Work { Lists(u64, u64), Show(u64, u32, u32, u64, usize) }
#[derive(Default)] struct Line { jobs: std::collections::VecDeque<Work>, frames: usize, busy: bool, /* jobs ever */ handed: u64 }
static LINE: (std::sync::Mutex<Line>, std::sync::Condvar) = (std::sync::Mutex::new(Line { jobs: std::collections::VecDeque::new(), frames: 0, busy: false, handed: 0 }), std::sync::Condvar::new());
static ASIDE: AtomicU32 = AtomicU32::new(0);      // 0 not decided, 1 on the game's thread, 2 on our own
/// Frames that may wait in the line besides the one being drawn. Two bring about 5 % more frames when our thread is the slow part (the first PC with a brake, 25 Dec 2026), for one step more
/// of delay between hand and picture: not worth it. D1_LINE sets another number.
fn depth() -> usize { let d = DEPTH.load(Relaxed); if d > 0 { return d } let d = env("D1_LINE").and_then(|x| x.parse().ok()).unwrap_or(1).clamp(1, 4); DEPTH.store(d, Relaxed); d }
/// The live link's `line N` changes it in the running game.
pub static DEPTH: AtomicUsize = AtomicUsize::new(0);
/// D1_PROF: how long the game waited for our thread, our thread for the game (microseconds).
pub static GAME_WAITS: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0); pub static WE_WAIT: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
/// `drag N` on the live link, a test: so many microseconds more for every draw of a shown frame, to have a slow PC's timing on a fast one.
pub static DRAG: AtomicUsize = AtomicUsize::new(0);
fn drag() { let d = DRAG.load(Relaxed) as u64; if d > 0 { let t = std::time::Instant::now(); while (t.elapsed().as_nanos() as u64) < d * 1000 { std::hint::spin_loop() } } }
/// D1_TRY=line: one or two frames in the line by turns, 20 s each, to compare within one match.
fn turns() { static T: std::sync::OnceLock<bool> = std::sync::OnceLock::new(); if *T.get_or_init(|| env("D1_TRY").is_some_and(|x| x == "line")) { let n = 1 + unsafe { GetTickCount64() } as usize / 20_000 % 2; if DEPTH.swap(n, Relaxed) != n { l!("TRY frames in the line: {n}"); } } }
/// Memory the game gives back may still be read by lists in the line and by the chip. `mark` is what was handed over so far, `over` whether all of that is drawn and done; nobody waits. None: no line, then ask `settle`.
pub fn mark() -> Option<u64> { (ASIDE.load(Relaxed) == 2).then(|| LINE.0.lock().unwrap().handed) }
static ENDS: std::sync::Mutex<std::collections::VecDeque<(u64, u32, u64)>> = std::sync::Mutex::new(std::collections::VecDeque::new()); static OVER: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
pub fn over(m: u64) -> bool {
    if OVER.load(Relaxed) >= m { return true } let mut q = ENDS.lock().unwrap(); let (g, d) = (vk::LIFE.load(Relaxed), vk::DONE.load(std::sync::atomic::Ordering::Acquire));
    while let Some(&(n, life, seq)) = q.front() { if life == g && d < seq { break } OVER.fetch_max(n, Relaxed); q.pop_front(); } OVER.load(Relaxed) >= m
}
fn work() { let mut read = 0u64; loop {
    let j = { let mut l = LINE.0.lock().unwrap(); loop { if let Some(j) = l.jobs.pop_front() { l.busy = true; break j } let t = std::time::Instant::now(); l = LINE.1.wait(l).unwrap(); let us = t.elapsed().as_micros() as u64; WE_WAIT.fetch_add(us, Relaxed); even::SPENT[1].fetch_add(us, Relaxed); } }; let show = matches!(j, Work::Show(..));
    turns(); unsafe { cores::draws(); match j { Work::Lists(d, c) => run(d, c), Work::Show(a, w, h, k, s) => { shown(a, w, h, k); kmd::flipped(s) } } }
    read += 1; if show { let e = GPU.lock().unwrap().as_ref().and_then(|g| g.vk.as_ref()).map_or(0, |v| v.ends()); ENDS.lock().unwrap().push_back((read, vk::LIFE.load(Relaxed), e)); }
    let mut l = LINE.0.lock().unwrap(); l.busy = false; if show { l.frames -= 1; } LINE.1.notify_all();
} }
fn hand(j: Work) { let show = matches!(j, Work::Show(..)); let mut l = LINE.0.lock().unwrap(); l.handed += 1; if show { l.frames += 1; } l.jobs.push_back(j); LINE.1.notify_all(); if show { let t = std::time::Instant::now(); while l.frames > depth() { l = LINE.1.wait(l).unwrap(); } let us = t.elapsed().as_micros() as u64; GAME_WAITS.fetch_add(us, Relaxed); even::SPENT[0].fetch_add(us, Relaxed); } }
/// Everything handed over so far has been read.
pub fn settle() { if ASIDE.load(Relaxed) != 2 { return } let mut l = LINE.0.lock().unwrap(); while l.busy || !l.jobs.is_empty() { l = LINE.1.wait(l).unwrap(); } }
pub unsafe fn submit(de: u64, ce: u64) {
    match ASIDE.load(Relaxed) { 2 => return hand(Work::Lists(de, ce)), 1 => { run(de, ce); if pace::rate() > 30 && pace::live() && env("D1_ASYNC").is_none() && ASIDE.compare_exchange(1, 2, Relaxed, Relaxed).is_ok() { std::thread::spawn(work); l!("GPU: works on a thread of its own from now on"); } return }, _ => run(de, ce) }
    let Some(s) = GPU.lock().unwrap().as_ref().and_then(|g| g.vk.as_ref()).map(|v| v.shared) else { return };
    let on = env("D1_ASYNC").map_or(s || pace::rate() > 30, |x| x == "1"); if ASIDE.compare_exchange(0, 1 + on as u32, Relaxed, Relaxed).is_ok() && on { std::thread::spawn(work); l!("GPU: works on a thread of its own"); }
}
pub unsafe fn present(a: u64, w: u32, h: u32, k: u64, slot: usize) { if ASIDE.load(Relaxed) == 2 { hand(Work::Show(a, w, h, k, slot)) } else { shown(a, w, h, k); kmd::flipped(slot) } }
/// An IB entry packs a 44-bit address and a size in dwords above it.
/// Both command streams run through a ring, each order right behind the one before it. As soon as something is drawn on a condition (SetPredication: the flare of a light, if any of it can be seen) the driver ends its section and
/// hands over only the last one: the order then begins later than the last one ended, and what lies between is the whole second half of the picture. So the lists are read from where the last ones ended (26 Dec 2026).
unsafe fn whole(de: u64, ce: u64) -> (u64, u64) {
    const A: u64 = 0xfff_ffff_ffff; static END: [std::sync::atomic::AtomicU64; 2] = [const { std::sync::atomic::AtomicU64::new(0) }; 2]; let end = |x: u64| ((x & A) + (x >> 44) * 4 + 31) & !31;
    let (d, c) = (END[0].swap(end(de), Relaxed), END[1].swap(end(ce), Relaxed)); let gap = |x: u64, e: u64| if e != 0 && x & A > e { (x & A) - e } else { 0 }; let (gd, gc) = (gap(de, d), gap(ce, c));
    if GAPS.load(Relaxed) == 0 || vk::ASKS.load(Relaxed) == 0 || gd == 0 || gd > 0x80000 || gc > 0x80000 || (de >> 44) + gd / 4 > 0xf_ffff || !packets(d, (gd / 4) as usize) || gc > 0 && !packets(c, (gc / 4) as usize) || gc == 0 && ce & A != c { return (de, ce) }
    static N: AtomicU32 = AtomicU32::new(0); let n = N.fetch_add(1, Relaxed); if n < 3 || n % 10_000 == 0 { l!("GPU: {} commands lay before the order and are read with it (time {})", gd / 4, n + 1); }
    (d | ((de >> 44) + gd / 4) << 44, c | ((ce >> 44) + gc / 4) << 44)
}
/// Nothing but commands from here on, up to exactly n words?
unsafe fn packets(a: u64, n: usize) -> bool { let Some(b) = buf(a, n) else { return false }; let mut i = 0; loop { match next(b, &mut i) { Ok(Some(_)) => {} Ok(None) => return i == n, Err(_) => return false } } }
/// 0: only what is handed over, as before (`gaps 0/1` on the live link).
pub static GAPS: AtomicU32 = AtomicU32::new(1);
unsafe fn run(de: u64, ce: u64) {
    let (de, ce) = whole(de, ce);
    let mut lk = GPU.lock().unwrap(); let _p = prof::scope(0); let g = lk.get_or_insert_with(new); g.submits += 1; let k = g.submits; if let Some(v) = g.vk.as_mut() { v.moved(); v.keep_check(); }
    g.ce.clear(); g.ce.push((ce & 0xfff_ffff_ffff, (ce >> 44) as usize, 0)); g.ce_count = 0; g.de_count = 0;
    if DUMP.load(Relaxed) == 1 && g.dump.is_none() { g.dump = Some(String::new()); }
    if let Some(d) = g.dump.as_mut() { let _ = writeln!(d, "SUBMIT {k} at {:#x} words {} | {:#x} words {}", de & 0xfff_ffff_ffff, de >> 44, ce & 0xfff_ffff_ffff, ce >> 44); }
    run_de(g, de & 0xfff_ffff_ffff, (de >> 44) as usize, 0);
    while ce_step(g) {}
    save(g, 3); let after = std::mem::take(&mut g.after); match g.vk.as_mut() { Some(v) if !v.lost => if !after.is_empty() { v.kick(after) }, _ => release_labels(&after) }
    if k == 1 || k % 1000 == 0 { l!("GPU: {k} submits, {} draws, {} dispatches (not run), unhandled packets {:x?}", g.draws, g.dispatches, g.unknown); }
}
/// Finish recorded draws, then release the fences and labels that were waiting for them.
unsafe fn flush(g: &mut Gpu) { let after = std::mem::take(&mut g.after); match g.vk.as_mut() { Some(v) if !v.lost => v.finish_with(after), _ => release_labels(&after) } }
/// Tell the game that work is done. An empty value stands for the time.
pub unsafe fn release_labels(l: &[(u64, Vec<u32>)]) { vk::press::TOLD[0].fetch_add(l.len() as u32, Relaxed); for (a, v) in l { if v.is_empty() { let t = kmd::gpu_ticks(); write(*a, &[t as u32, (t >> 32) as u32], "time"); } else { write(*a, v, "label"); } } }
/// The value the last of these labels gives an address; None inside: a time.
pub fn in_labels(l: &[(u64, Vec<u32>)], a: u64) -> Option<Option<u32>> { l.iter().rev().find_map(|(b, v)| { let n = if v.is_empty() { 2 } else { v.len() } as u64; (a >= *b && a < b + n * 4).then(|| v.get(((a - b) / 4) as usize).copied()) }) }

fn next(b: &[u32], i: &mut usize) -> Result<Option<(u32, usize, usize)>, u32> {
    while *i < b.len() {
        let h = b[*i]; if h >> 30 == 2 { *i += 1; continue } if h >> 30 != 3 { return Err(h) }
        let c = ((h >> 16) & 0x3fff) as usize + 1; let s = *i + 1; if s + c > b.len() { return Err(h) } *i = s + c; return Ok(Some(((h >> 8) & 0xff, s, c)));
    }
    Ok(None)
}
fn q(l: u32, h: u32) -> u64 { l as u64 | ((h as u64 & 0xffff) << 32) }

/// Run one constant-engine packet; false when the stream has ended.
unsafe fn ce_step(g: &mut Gpu) -> bool {
    let Some(&(a, n, i)) = g.ce.last() else { return false }; if n == 0 { g.ce.pop(); return !g.ce.is_empty() }
    let Some(b) = buf(a, n) else { l!("CE buffer {a:#x} unreadable"); g.ce.pop(); return !g.ce.is_empty() };
    let mut j = i; let p = next(b, &mut j); g.ce.last_mut().unwrap().2 = j;
    let (op, s, c) = match p { Ok(Some(x)) => x, Ok(None) => { g.ce.pop(); return !g.ce.is_empty() } Err(h) => { l!("CE: unexpected packet {h:#x}"); g.ce.pop(); return !g.ce.is_empty() } };
    let d = &b[s..s + c];
    if let Some(t) = g.dump.as_mut() { let _ = writeln!(t, "    ce {op:#x} {:x?}", &d[..c.min(20)]); }
    match op {
        0x80 if c >= 4 => { let (o, k) = ((d[3] & 0xffff) as usize / 4, (d[2] & 0x7fff) as usize); if let Some(v) = buf(q(d[0], d[1]), k) { if o + k <= g.cram.len() { g.cram[o..o + k].copy_from_slice(v); } else { l!("CE load out of range {o:#x}+{k:#x}"); } } }
        0x81 => { let o = (d[0] & 0xffff) as usize / 4; if o + c - 1 <= g.cram.len() { g.cram[o..o + c - 1].copy_from_slice(&d[1..]); } else { l!("CE write out of range"); } }
        0x83 if c >= 4 => { let (o, k) = ((d[0] & 0xffff) as usize / 4, (d[1] & 0x7fff) as usize); if o + k <= g.cram.len() { constants(g, q(d[2], d[3]), o, k); } else { l!("CE dump out of range"); } }
        // Xbox additions; names and fields from umd.dll's own packet disassembler (tools/pm4names.py).
        0x90 => g.ce_base = (d[0] as u64) << 8,                      // SET_CONST_RAM_BASE_ADDRESS
        0x8f if c >= 3 => { let (o, k) = ((d[0] & 0xffff) as usize / 4, (d[1] & 0x7fff) as usize); if o + k <= g.cram.len() { constants(g, g.ce_base + d[2] as u64, o, k); } }
        0x9b => { // DUMP_CONST_RAM_MULTI: destination offset, then pieces of {bytes:16, constant RAM byte offset:16} packed together
            let mut at = g.ce_base + d[0] as u64;
            for &p in &d[1..] { let (o, k) = ((p & 0xffff) as usize / 4, (p >> 16) as usize / 4); if o + k <= g.cram.len() { constants(g, at, o, k); } else { l!("CE multi dump out of range {p:#x}"); } at += k as u64 * 4; }
        }
        0x98 => { let o = (d[0] & 15) as usize; for (i, x) in d[1..].iter().enumerate() { if o + i < 16 { g.scratch[o + i] = *x; } } } // SET_CERAM_TEMP
        0x99 if c >= 3 => { let (k, o, t) = ((d[0] & 31) as usize, (d[1] & 15) as usize, (d[2] & 0xffff) as usize / 4); for i in 0..k { if o + i < 16 && t + i < g.cram.len() { g.cram[t + i] = g.scratch[o + i]; } } }
        0xa7 => g.ce_count += 1,                                     // INC_CE_COUNTER_AND_WAIT_ON_DE
        0x84 => g.ce_count += 1,
        0x37 if c >= 3 => g.after.push((q(d[1], d[2]), d[3..].to_vec())),
        0x33 | 0x3f if c >= 3 => { let e = (q(d[0], d[1]), (d[2] & 0xf_ffff) as usize, 0); if d[2] >> 20 & 1 == 1 { *g.ce.last_mut().unwrap() = e; } else { g.ce.push(e); } }
        0x10 | 0x88 | 0x8b => {}
        _ => unk(g, op | 0x1000, d),
    }
    true
}

fn set(v: &mut [u32], d: &[u32]) { let o = ((d[0] & 0xffff) as usize).min(v.len()); let n = (d.len() - 1).min(v.len() - o); v[o..o + n].copy_from_slice(&d[1..1 + n]); }
/// The hardware writes registers through to their memory image; here the image is brought up to date before anything can read it.
unsafe fn save(g: &mut Gpu, which: usize) {
    if !g.shadowing { return } let _s = prof::few(14);
    for (k, v) in [&g.r.ctx, &g.r.sh, &g.r.uc].into_iter().enumerate() { if (which == 3 || which == k) && g.shadow[k] != 0 { image(g.shadow[k], v); } }
}
/// 40 KB, some 57 times in a recorded fight's frame, and only read back by `load`: so in one go, not word by word like a label. D1_IMAGE=0: word by word.
unsafe fn image(a: u64, v: &[u32]) {
    static T: std::sync::OnceLock<bool> = std::sync::OnceLock::new(); if !*T.get_or_init(|| env("D1_IMAGE").is_none_or(|x| x != "0")) { return write(a, v, "register image") }
    match cpu(a & !3, v.len() * 4) { Some(p) => { vk::press::wrote(p, v.len() * 4, "the register image"); std::ptr::copy_nonoverlapping(v.as_ptr(), p as *mut u32, v.len()); std::sync::atomic::fence(std::sync::atomic::Ordering::Release); } None => l!("GPU register image: bad address {a:#x}, write dropped") }
}
unsafe fn load(g: &mut Gpu, k: usize, d: &[u32]) { // {image address, then (offset, count) pairs}
    let _s = prof::few(15); let b = q(d[0], d[1]); g.shadow[k] = b; // (values set while shadowing was off are meant to be lost here)
    if let Some(t) = g.dump.as_mut() { let _ = writeln!(t, "  LOAD {} {d:x?}", ["context", "shader", "uconfig"][k]); }
    let v = [&mut g.r.ctx, &mut g.r.sh, &mut g.r.uc]; let v = v.into_iter().nth(k).unwrap();
    for p in d[2..].chunks_exact(2) { let (o, n) = ((p[0] & 0xffff) as usize, (p[1] & 0x3fff) as usize); if n > 0 && o + n <= v.len() { if let Some(s) = buf(b + o as u64 * 4, n) { v[o..o + n].copy_from_slice(s); } } }
}
unsafe fn run_de(g: &mut Gpu, a: u64, n: usize, depth: u32) {
    if n == 0 || a == 0 { return } let Some(b) = buf(a, n) else { return l!("GPU: command buffer {a:#x} not readable") };
    let mut i = 0;
    loop {
        let (op, s, c) = match next(b, &mut i) { Ok(Some(x)) => x, Ok(None) => return, Err(h) => return l!("GPU: unexpected packet {h:#010x}, rest of buffer skipped") };
        let d = &b[s..s + c]; if let Some(t) = g.dump.as_mut() { let _ = writeln!(t, "   raw {op:#04x} {:x?}{}", &d[..c.min(14)], if c > 14 { " .." } else { "" }); }
        match op {
            0x69 => set(&mut g.r.ctx, d), 0x76 | 0x77 => set(&mut g.r.sh, d), 0x79 => set(&mut g.r.uc, d), 0x68 => set(&mut g.r.cfg, d),
            0x61 => load(g, 0, d), 0x5f => load(g, 1, d), 0x5e => load(g, 2, d),
            0x28 if c >= 2 => { save(g, 3); if d[1] >> 31 == 1 { g.shadowing = d[1] & 0x0101_8002 != 0; } if let Some(t) = g.dump.as_mut() { let _ = writeln!(t, "  CONTEXT_CONTROL {d:x?}"); } }
            0x86 => { let t = g.de_count; while g.ce_count <= t && ce_step(g) {} } 0x85 => g.de_count += 1,
            0x95 => g.sh_base = (d[0] as u64) << 8,                  // SET_SH_REG_BASE_ADDRESS
            0x96 if c >= 2 => { let (r, a) = ((d[0] & 0xffff) as usize, g.sh_base + d[1] as u64); if r + 1 < g.r.sh.len() { g.r.sh[r] = a as u32; g.r.sh[r + 1] = (a >> 32) as u32; } }
            0x9d => for i in 0..(d[0] & 31) as usize { g.r.ctx[0x191 + i] = i as u32; }, // SET_IDENTITY_PS_INPUT_CNTL
            0x9e => g.r.uc[0x242] = d[0] >> 9 & 31,                  // DRAW_PREAMBLE_FAST
            0x36 if c >= 3 => { g.r.uc[0x242] = d[0]; g.r.ctx[0x2aa] = d[1]; g.r.ctx[0x2d6] = d[2]; } // DRAW_PREAMBLE
            0xa0 if c >= 3 => { g.r.ctx[0x1b1] = d[0] >> 3 & 0x3f; g.r.ctx[0x1c3] = d[1] >> 16; g.r.ctx[0x207] = d[2] & 0x3ff_ffff; }
            0xa1 if c >= 6 => { let x = &mut g.r.ctx; x[0x1b3] = d[0] >> 16; x[0x1b4] = d[0] >> 16; x[0x1b6] = d[1] & 0x407f; x[0x1c4] = d[1] >> 8 & 15; x[0x203] = d[2] & 0x7fff; x[0x1b8] = d[2] >> 16; x[0x1c5] = d[3]; x[0x293] = d[4]; x[0x8f] = d[5];
                // A pixel shader that writes colour also takes the colour block out of "disabled": after a depth-only draw (CB_COLOR_CONTROL mode 0) the game
                // sends only this packet and then uses the colour result, so the console must do it here. Inferred, no field name says so.
                if d[5] != 0 && x[0x202] >> 4 & 7 == 0 { x[0x202] |= 1 << 4; } }
            0xa2 | 0xa5 if c >= 3 => { // SET_SHADER_SPI, and the form that also passes a fetch shader in user data 0 and 1
                let b = (d[0] >> 29) as usize * 0x40 + 8; let (lo, r1) = if op == 0xa5 { (d[2], d[3]) } else { (d[1], d[2]) };
                if b + 6 < g.r.sh.len() { g.r.sh[b..b + 4].copy_from_slice(&[lo, 0, r1, d[0] & 0x1fff_ffff]); if op == 0xa5 { g.r.sh[b + 4] = d[1] << 8; g.r.sh[b + 5] = d[1] >> 24; } }
            }
            0x2c | 0x30 if c >= 3 => { // QUICK_DRAW: with CE, it also waits for the tables and then releases them
                if op == 0x30 { let t = g.de_count; while g.ce_count <= t && ce_step(g) {} }
                g.instances = d[0]; let ix = g.index_base + d[1] as u64 * if g.index_type & 1 == 1 { 4 } else { 2 };
                draw(g, Draw { count: d[2], index: ix, ..Default::default() }, a); if op == 0x30 { g.de_count += 1; }
            }
            0x34 => {} // stream-out bookkeeping, unused by anything drawn so far
            0x13 => g.index_max = d[0], 0x26 if c >= 2 => g.index_base = q(d[0], d[1]), 0x2a => g.index_type = d[0] & 3, 0x2f => g.instances = d[0], 0x11 if c >= 3 => if d[0] == 1 { g.ind_base = q(d[1], d[2]) },
            0x2d => draw(g, Draw { count: d[0], ..Default::default() }, a),
            0x27 if c >= 5 => { let ix = q(d[1], d[2]); draw(g, Draw { count: d[3], index: ix, ..Default::default() }, a) }
            0x35 if c >= 4 => { let ix = g.index_base + d[1] as u64 * if g.index_type & 1 == 1 { 4 } else { 2 }; draw(g, Draw { count: d[2], index: ix, ..Default::default() }, a) }
            0x24 | 0x25 => { if let Some(p) = buf(g.ind_base + d[0] as u64, 5) { let old = g.instances; g.instances = p[1]; if op == 0x24 { draw(g, Draw { count: p[0], ..Default::default() }, a) } else { let ix = g.index_base + p[2] as u64 * if g.index_type & 1 == 1 { 4 } else { 2 }; draw(g, Draw { count: p[0], index: ix, ..Default::default() }, a) } g.instances = old; } }
            0x15 | 0x16 => { g.dispatches += 1; { // the first time each compute shader is seen, its code goes next to the log
                static K: std::sync::Mutex<std::collections::BTreeMap<u64, bool>> = std::sync::Mutex::new(std::collections::BTreeMap::new()); let cs = (g.r.sh[0x20c] as u64) << 8 | (g.r.sh[0x20d] as u64 & 0xff) << 40;
                let is_copy = *K.lock().unwrap().entry(cs).or_insert_with(|| { let Some(l) = vk::length(cs, false) else { return false }; let t = vk::disasm(std::slice::from_raw_parts(cpu(cs, l * 4).unwrap_or(0) as *const u32, l));
                    let c = t.lines().flat_map(|l| l.bytes().chain([10])).fold(0xcbf2_9ce4_8422_2325u64, |h, b| (h ^ b as u64).wrapping_mul(0x100_0000_01b3)) == COPY_CS; l!("COMPUTE {cs:#x} {}", if c { "is the copy program" } else { "NOT RUN, code saved next to the log" }); if !c { let _ = std::fs::write(format!("{}.compute-{cs:x}.txt", env("D1_LOG").unwrap_or_default()), t); } c });
                // d = threads or groups in x, y, z, then the initiator; bit 5: the numbers are threads. Groups are 8 by 8.
                if is_copy && d.len() >= 4 { let k = if d[3] >> 5 & 1 == 1 { 1 } else { 8 }; let u = |i: usize| -> [u32; 8] { g.r.sh[0x240 + i..0x248 + i].try_into().unwrap() }; let (s, t) = (u(0), u(8)); if let Some(v) = g.vk.as_mut() { v.copy(s, t, (d[0] * k, d[1] * k)); } } }
            if let Some(t) = g.dump.as_mut() { let _ = writeln!(t, "  DISPATCH cs={:#x} {:x?}", (g.r.sh[0x20c] as u64) << 8 | (g.r.sh[0x20d] as u64 & 0xff) << 40, d); } }
            0x37 if c >= 3 => { let e = (d[0] >> 8) & 15; if e == 5 || e == 2 { g.after.push((q(d[1], d[2]), d[3..].to_vec())) } }
            0x47 if c >= 5 => match d[2] >> 29 { 1 => g.after.push((q(d[1], d[2]), vec![d[3]])), 2 => g.after.push((q(d[1], d[2]), vec![d[3], d[4]])), 3 | 4 => g.after.push((q(d[1], d[2]), vec![])), _ => {} },
            0x48 if c >= 4 => if d[2] >> 29 == 2 { g.after.push((q(d[1], d[2]), vec![d[3]])) },
            0x49 if c >= 6 => match d[1] >> 29 { 1 => g.after.push((q(d[2], d[3]), vec![d[4]])), 2 => g.after.push((q(d[2], d[3]), vec![d[4], d[5]])), 3 | 4 => { let t = kmd::gpu_ticks(); g.after.push((q(d[2], d[3]), vec![t as u32, (t >> 32) as u32])) } _ => {} },
            0x3c if c >= 6 => if d[0] >> 4 & 1 == 1 && !met(g, q(d[1], d[2]) & !3, d[3], d[4], d[0] & 7) { prof::why(|| format!("label {:#x} f{} r{:x} m{:x} is {:x?} coming {:?}", q(d[1], d[2]), d[0] & 7, d[3], d[4], cpu(q(d[1], d[2]) & !3, 4).map(|p| *(p as *const u32)), g.vk.as_ref().and_then(|v| v.coming(q(d[1], d[2]) & !3)))); flush(g); wait(q(d[1], d[2]), d[3], d[4], d[0] & 7) },
            0x50 if c >= 6 && ready(g, d) && early(g, d) => { dma(d); if let Some(v) = g.vk.as_mut() { v.moved(); v.changed(q(d[3], d[4]), (d[5] & 0x1f_ffff) as u64); } } // no need to stop for it
            0x50 if c >= 6 && same(g, d) => {} // nothing would change: no need to stop for it
            0x50 if c >= 6 => { prof::why(|| format!("DMA {:#x} from {:#x} {} bytes", q(d[3], d[4]), q(d[1], d[2]), d[5] & 0x1f_ffff)); flush(g); dma(d); if let Some(v) = g.vk.as_mut() { v.changed(q(d[3], d[4]), (d[5] & 0x1f_ffff) as u64); } }
            0x3f if c >= 3 && depth < 4 => run_de(g, q(d[0], d[1]), (d[2] & 0xf_ffff) as usize, depth + 1),
            0x46 if c >= 3 && d[0] & 0x3f == 0x15 => if let Some(v) = g.vk.as_mut() { v.ask(q(d[1], d[2]) & !7) }, // how much of the next draws can be seen
            0x10 | 0x12 | 0x42 | 0x43 | 0x46 | 0x58 | 0x8b => {} // no-op, state shadow control, cache flushes and events: nothing cached here
            _ => unk(g, op, d),
        }
    }
}
fn holds(v: u32, r: u32, f: u32) -> bool { match f { 1 => v < r, 2 => v <= r, 3 => v == r, 4 => v != r, 5 => v >= r, 6 => v > r, _ => true } }
/// Is what the GPU is told to wait for already true, or will it be once the work before it is done? Draws run in order here, so then there is nothing to wait for.
/// (Mostly the console's GPU waiting for its own label, over a hundred times a frame.)
unsafe fn met(g: &Gpu, a: u64, r: u32, m: u32, f: u32) -> bool {
    if let Some(x) = in_labels(&g.after, a).or_else(|| g.vk.as_ref().and_then(|v| v.coming(a))) { return x.is_some_and(|x| holds(x & m, r, f)) }
    cpu(a, 4).is_some_and(|p| holds(AtomicU32::from_ptr(p as *mut u32).load(std::sync::atomic::Ordering::Acquire) & m, r, f))
}
unsafe fn wait(a: u64, r: u32, m: u32, f: u32) {
    let Some(p) = cpu(a & !3, 4) else { return l!("GPU wait on bad address {a:#x}") };
    let t = std::time::Instant::now();
    loop {
        let v = AtomicU32::from_ptr(p as *mut u32).load(std::sync::atomic::Ordering::Acquire) & m;
        if holds(v, r, f) { return }
        if t.elapsed().as_millis() > 100 { return l!("GPU wait gave up: [{a:#x}]&{m:#x}={v:#x} function {f} reference {r:#x}") } std::thread::yield_now();
    }
}
static PICTURES: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(1);
/// Pictures drawn to their end, counted where they are drawn. kmd::frames() goes on when the game hands a picture in, and by then the drawing may be in the middle of it.
pub fn pictures() -> u64 { PICTURES.load(Relaxed) }
unsafe fn shown(a: u64, w: u32, h: u32, k: u64) { PICTURES.fetch_add(1, Relaxed); if let Some(v) = GPU.lock().unwrap().as_mut().and_then(|g| g.vk.as_mut()) { v.present(a, w, h, k); v.caught_up(); /* the game may use the picture's memory again as soon as it hears of it: a step that was not drawn went on here without waiting for the second thread, which still gathered its constants (30 Dec 2026) */ } }
/// After a lost device: start again, at most 5 times; after ten minutes without a loss the count begins anew (a laptop that goes to sleep and wakes up all evening).
unsafe fn revive(g: &mut Gpu) {
    static N: std::sync::atomic::AtomicU32 = std::sync::atomic::AtomicU32::new(0); if !g.vk.as_ref().is_some_and(|v| v.lost) { return } static LAST: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0); let now = GetTickCount64(); if now > LAST.swap(now, Relaxed) + 600_000 { N.store(0, Relaxed); } let n = N.fetch_add(1, Relaxed); if n >= 5 { if n == 5 { report::no_picture(false); } return }
    g.vk.take().unwrap().discard(); let t = std::time::Instant::now(); let away = env("D1_LOSE_FOR").and_then(|x| x.parse().ok()).unwrap_or(0);      // a test: the card stays away for so many ms
    g.vk = again(&WAITS, |ms| std::thread::sleep(std::time::Duration::from_millis(ms)), || if vk::GONE.load(Relaxed) || t.elapsed().as_millis() < away { None } else { vk::Vk::new() }); l!("RENDERER started again ({} of 5): {}", n + 1, if g.vk.is_some() { "ok" } else { "failed" }); if g.vk.is_none() { report::no_picture(false); }
}
/// One attempt 0.2 to 0.6 s after the loss was all there was, and when it failed the game ran on without a picture (Razer, twice on 30 Dec
/// 2026: ERROR_INITIALIZATION_FAILED; the first PC, 24 Dec: ERROR_INCOMPATIBLE_DRIVER, the driver itself was still away). So: ask again, for 6 s at first; that was
/// too short once more (1 Jan 2027), and the Razer's GeForce gave the same program no device again at all (three real losses, 1 Jan 2027, asked for 12 s, with everything given back and the library unloaded), but every new program at once. So about 6 s here, for cards that do come back, and then a new start of the game (tools/main.py).
const WAITS: [u64; 7] = [0, 250, 250, 500, 1000, 1500, 2500];
fn again<T>(waits: &[u64], rest: impl Fn(u64), mut f: impl FnMut() -> Option<T>) -> Option<T> { for (i, &ms) in waits.iter().enumerate() { if ms > 0 { rest(ms); } if let Some(x) = f() { if i > 0 { l!("RENDERER came back at attempt {}", i + 1); } return Some(x) } } None }
#[cfg(test)] #[test] fn a_lost_card_gets_more_than_one_chance() { let slept = std::cell::Cell::new(0); let rest = |ms| slept.set(slept.get() + ms); let mut n = 0; assert_eq!(again(&WAITS, rest, || { n += 1; (n == 4).then_some(n) }), Some(4)); assert_eq!(slept.take(), 1000); let mut n = 0; assert_eq!(again(&WAITS, rest, || { n += 1; None::<u32> }), None); assert_eq!((n, slept.take()), (WAITS.len(), 6_000)); let mut n = 0; assert_eq!(again(&WAITS, rest, || { n += 1; Some(n) }), Some(1)); assert_eq!((n, slept.take()), (1, 0)); }
/// Called before GPU-visible memory goes away. (Never from inside the command processor, which does not free memory.)
pub unsafe fn memory_freed(a: usize) { settle(); if let Some(v) = GPU.lock().unwrap().as_mut().and_then(|g| g.vk.as_mut()) { v.release(a); } }
/// Would this copy change nothing? Destiny copies the same few tables (compression notes of its surfaces) every frame.
unsafe fn same(g: &Gpu, d: &[u32]) -> bool {
    let n = (d[5] & 0x1f_ffff) as usize; let (ss, ds) = (d[0] >> 29 & 3, d[0] >> 20 & 3); if n == 0 || ds != 0 && ds != 3 || ss != 0 && ss != 3 { return false } let (a, b) = (q(d[1], d[2]), q(d[3], d[4]));
    if g.vk.as_ref().is_some_and(|v| v.returning(a, n) || v.returning(b, n)) { return false } let (Some(x), Some(y)) = (cpu(a, n), cpu(b, n)) else { return false }; std::slice::from_raw_parts(x as *const u8, n) == std::slice::from_raw_parts(y as *const u8, n)
}
/// Can this copy be done now, although draws before it are not finished? Yes if none of them reads or writes the memory (or if it is compression notes, which nobody here reads).
unsafe fn early(g: &Gpu, d: &[u32]) -> bool {
    let n = (d[5] & 0x1f_ffff) as usize; let Some(v) = g.vk.as_ref() else { return true }; let (a, b) = (q(d[1], d[2]) & 0xff_ffff_ffff, q(d[3], d[4]) & 0xff_ffff_ffff); if d[0] >> 29 & 3 != 2 && v.returning(a, n) || v.returning(b, n) { return false } v.notes.contains(&b) || v.unread(b, n)
}
/// The second thread has all that this copy may write over (but for compression notes, which nobody reads). Always true.
unsafe fn ready(g: &mut Gpu, d: &[u32]) -> bool { if let Some(v) = g.vk.as_mut() { if !v.notes.contains(&(q(d[3], d[4]) & 0xff_ffff_ffff)) { v.caught_up(); } } true }
unsafe fn dma(d: &[u32]) {
    let n = (d[5] & 0x1f_ffff) as usize; let (ss, ds) = (d[0] >> 29 & 3, d[0] >> 20 & 3); if n == 0 || (ds != 0 && ds != 3) { return }
    let Some(t) = cpu(q(d[3], d[4]), n) else { return l!("GPU DMA to bad address") }; vk::press::wrote(t, n, "a copy of the lists");
    match ss { 0 | 3 => if let Some(s) = cpu(q(d[1], d[2]), n) { std::ptr::copy(s as *const u8, t as *mut u8, n) }, 2 => for i in 0..n / 4 { *((t + i * 4) as *mut u32) = d[1]; }, _ => {} }
}
unsafe fn draw(g: &mut Gpu, mut d: Draw, _ib: u64) {
    d.instances = g.instances.max(1); d.index_size = if g.index_type & 1 == 1 { 4 } else { 2 }; g.draws += 1;
    if !g.vk_tried { g.vk_tried = true; if env("D1_NO_RENDER").is_none() { g.vk = vk::Vk::new(); if g.vk.is_none() { report::no_picture(true); } } else { live::start(); lean(); } }
    revive(g); if let Some(v) = g.vk.as_mut() { v.draw(&g.r, &d); if !v.idles_now() { drag(); } }
    if let Some(t) = g.dump.as_mut() {
        let (c, s, u) = (&g.r.ctx, &g.r.sh, &g.r.uc); let pg = |r: usize| (s[r] as u64) << 8 | (s[r + 1] as u64 & 0xff) << 40;
        let _ = writeln!(t, "  DRAW #{} prim={} count={} inst={} index={:#x}/{} vs={:#x} ps={:#x} stages={:#x} mask={:#x} colctl={:#x} dbctl={:#x} dbrender={:#x} z={:#x}@{:#x} vte={:#x} su={:#x} ena={:#x}/{:#x} aa={:x}/{:x}/{:x} a2m={:x} mask={:x}/{:x} loc={:x?} st={:x}/{:x}/{:x} dsc={:x}",
            g.draws, u[0x242], d.count, d.instances, d.index, d.index_size, pg(0x48), pg(0x08), c[0x2d5], c[0x8e], c[0x202], c[0x200], c[0], c[0x10], (c[0x12] as u64) << 8, c[0x206], c[0x205], c[0x1b3], c[0x1b4], c[0x2f8], c[0x201], c[0x292], c[0x2dc], c[0x30e], c[0x30f], &c[0x2fe..0x302], c[0x10b], c[0x10c], c[0x10d], c[0x203]);
        for i in 0..8 { if c[0x8e] >> (i * 4) & 15 != 0 { let b = 0x318 + i * 15; if c[b] != 0 { let _ = writeln!(t, "     RT{i} base={:#x} pitch={:#x} slice={:#x} view={:#x} info={:#x} attrib={:#x} dcc/cmask={:#x} blend={:#x}", (c[b] as u64) << 8, c[b + 1], c[b + 2], c[b + 3], c[b + 4], c[b + 5], c[b + 7], c[0x1e0 + i]); } } }
        let f = |r: usize| f32::from_bits(c[r]); let _ = writeln!(t, "     viewport scale=({},{},{}) offset=({},{},{}) screen={:x}-{:x} generic={:x}-{:x} vsuser={:x?} psuser={:x?}", f(0x10f), f(0x111), f(0x113), f(0x110), f(0x112), f(0x114), c[0xc], c[0xd], c[0x90], c[0x91], &s[0x4c..0x5c], &s[0x0c..0x1c]);
        for (n, k) in [("VS", 0x4e), ("PS", 0x0c)] { peek(t, n, q(s[k], s[k + 1]), 20); }
    }
}

fn unk(g: &mut Gpu, op: u32, d: &[u32]) {
    let e = g.unknown.entry(op).or_insert(0); *e += 1; let k = *e;
    if k <= 4 || (k == 200) { l!("PACKET? {}{:#x} n={} {:x?}", if op & 0x1000 != 0 { "CE " } else { "" }, op & 0xfff, d.len(), &d[..d.len().min(28)]); }
    if let Some(t) = g.dump.as_mut() { let _ = writeln!(t, "  PACKET? {op:#x} n={} {:x?}", d.len(), &d[..d.len().min(40)]); }
}

/// Dump helper: a shader's table of buffer descriptors and the start of what each points at.
unsafe fn peek(t: &mut String, n: &str, a: u64, k: usize) {
    let Some(b) = buf(a, k * 4) else { let _ = writeln!(t, "     {n} table {a:#x} unreadable"); return };
    for (i, v) in b.chunks(4).enumerate() { let p = v[0] as u64 | (v[1] as u64 & 0xff) << 32; let f: Vec<f32> = buf(p, 20).map(|x| x.iter().map(|y| f32::from_bits(*y)).collect()).unwrap_or_default(); let _ = writeln!(t, "     {n}+{:#x}: {v:08x?} -> {f:?}", i * 16); }
}

/// A copy without a picture keeps some 1.7 GB in memory that it only needed for loading; playing takes about 0.1. So it is handed back to Windows a while after every arrival, and now and then.
fn lean() {
    /* D1_LEAN=SECONDS between two of them, 180 without it */ let every = env("D1_LEAN").and_then(|x| x.parse::<u32>().ok()).unwrap_or(180).max(20) / 5;
    extern "system" { fn K32EmptyWorkingSet(p: P) -> i32; fn GetCurrentProcess() -> P; }
    std::thread::spawn(move || { let mut last = 0; let mut n = 0u32; loop { std::thread::sleep(std::time::Duration::from_secs(5)); let now = kmd::frames(); let at = ["activity:in_world", "setup:orbit"].iter().filter_map(|s| gamelog::entered(s)).max().unwrap_or(0); n += 1;
        if at != 0 && now > at + 15 * pace::rate() as u64 && (at != last || n > every) { last = at; n = 0; unsafe { K32EmptyWorkingSet(GetCurrentProcess()); } } } });
}
