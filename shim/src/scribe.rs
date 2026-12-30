// SPDX-License-Identifier: GPL-2.0-or-later
//! The second drawing thread. The first reads the game's packets and decides what is to be drawn; this one tells the driver, in the same order, and hands the portions to the GPU.
//! (Project Tiger's native build splits the work at the same place.) It also leaves out settings that are as they were at the draw before.
//! Only this thread touches command buffers and the queue while it runs: whoever else needs the queue (showing a picture, a new swapchain) calls `drain` first.
use super::*;
use ash::vk; use crate::vk as vk_; use std::cell::RefCell; use std::sync::{atomic::AtomicU64, Arc, Condvar, Mutex};
#[derive(Clone, Copy, PartialEq)] pub struct Face { pub ops: [vk::StencilOp; 3], pub func: i32, pub mask: u32, pub wmask: u32, pub re: u32 }
/// Whether the depth range is heeded; `bounds 0|1` on the live link (tests).
pub static BOUNDS: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(true);
#[derive(Clone, Copy)] pub struct State { pub pipe: vk::Pipeline, pub set: vk::DescriptorSet, pub push: [u32; 38], pub vp: [f32; 6], pub sc: [u32; 4], pub dc: u32, pub bounds: [f32; 2], /* constant, most, slope */ pub bias: [f32; 3], pub stencil: bool, pub blend: [f32; 4], pub faces: [Face; 2] }
/// The offset a surface's depth gets, which the game asks for in its shadow maps (slope 2 and 5 steps of 16 bits for most): without it a sunlit surface shadows itself in fine stripes. Left out until 30 Dec 2026. The registers and the slope's 16ths as in Project
/// Tiger (native/src/draw.c, GPL-2.0-or-later). The constant part counts steps of the console's format, 2^-16 for its 16-bit shadow maps; ours hold floats, where Vulkan counts steps of 2^(exponent - 23): right for depths from 0.5 to 1, less for nearer ones.
/// D1_BIAS=0 or `bias 0` on the live link: as before.
/// A clear of the stencil writes only the bits its write mask allows, on the console: the game keeps several marks in one stencil and clears one of them. Until 30 Dec 2026 ours wiped all eight (vkCmdClearAttachments knows no mask). Such a clear is a drawing step now
/// that replaces the masked bits, whatever culling was left behind (as Project Tiger does it, native/src/draw.c, `sclear`, GPL-2.0-or-later). D1_CLEARMASK=0 or `mask 0` on the live link: as before.
pub static MASK: std::sync::LazyLock<std::sync::atomic::AtomicBool> = std::sync::LazyLock::new(|| std::sync::atomic::AtomicBool::new(env("D1_CLEARMASK").is_none_or(|x| x != "0")));
/// Clears of the stencil: with the full mask, with a part of it.
pub static CLEARS: [std::sync::atomic::AtomicU32; 2] = [const { std::sync::atomic::AtomicU32::new(0) }; 2];
/// Is this a clear of only some bits, into nothing but depth and stencil?
pub fn soft(c: &[u32], depth: bool, colour: bool) -> bool { if !depth || c[0] & 2 == 0 { return false } let part = c[0x10c] >> 16 & 255 != 255; CLEARS[part as usize].fetch_add(1, Relaxed); part && !colour && MASK.load(Relaxed) }
pub static BIAS: std::sync::LazyLock<std::sync::atomic::AtomicBool> = std::sync::LazyLock::new(|| std::sync::atomic::AtomicBool::new(env("D1_BIAS").is_none_or(|x| x != "0")));
pub fn bias(on: bool, c: &[u32]) -> [f32; 3] {
    let su = c[0x205]; if !on || su >> 11 & 3 == 0 || !BIAS.load(Relaxed) { return [0.0; 3] } let f = |i: usize| { let v = f32::from_bits(c[i]); if v.is_finite() { v } else { 0.0 } }; let i = if su >> 11 & 1 != 0 { 0x2e0 } else { 0x2e2 };
    let steps = if c[0x2de] >> 8 & 1 != 0 { 1.0 } else { 2f32.powi((c[0x2de] & 0xff) as u8 as i8 as i32 + 24).clamp(1.0, 65536.0) }; [f(i + 1) * steps, f(0x2df), f(i) / 16.0]
}
/// What is drawn: indices from this buffer (null: ours) at that place (short ones?), or none; nothing at all for a clear.
#[derive(Clone, Copy)] pub enum What { Indexed(vk::Buffer, u64, bool, u32, u32), Plain(u32, u32), Nothing }
type Call = Box<dyn FnOnce(&ash::Device, vk::CommandBuffer)>;
pub enum Do { Begin(vk::CommandBuffer), Draw(State, What, /* its constants are still to be gathered, see press.rs */ Option<vk_::press::Late>), /* so many bytes of the game's memory to there; a sum to compare with, or 0 */ Copy(u64, usize, usize, u64), Map(vk_::press::Map), /* the lists wrote into so many bytes of the game's memory from there on */ Changed(u64, u64), Other(Call), /* where shaders find our constants from now on, and the buffer indices are read from (`Vk::twin`) */ Twin(u64, vk::Buffer), Submit(vk::Fence, Option<vk::Semaphore>, vk::CommandBuffer, Vec<Up>, /* constants and indices of this portion to the card first */ Option<Over>, Box<dyn FnOnce(bool)>) }
/// From the PC's memory to the card's own, the same places in both: what the first thread wrote there for this portion (slot, from, to); what the second one did it knows itself.
pub struct Over { pub from: vk::Buffer, pub to: vk::Buffer, pub slot: usize, pub part: (usize, usize) }
/// A texture to fill before the portion begins, from this buffer. new: the image has never been used.
pub struct Up { pub img: vk::Image, pub new: bool, pub from: vk::Buffer, pub parts: Vec<vk::BufferImageCopy> }
struct Hand { /* D1_UBO: the set with both blocks of constants, and the address its offsets count from */ ubo: Option<(vk::DescriptorSet, u64)>, press: Option<vk_::press::Press>, dev: ash::Device, q: vk::Queue, layout: vk::PipelineLayout, ix: vk::Buffer, cb: vk::CommandBuffer, last: Option<State>, short: Option<(vk::Buffer, bool)> }
unsafe impl Send for Hand {}
struct Batch(Vec<Do>); unsafe impl Send for Batch {}
#[derive(Default)] struct Tray { full: std::collections::VecDeque<Batch>, empty: Vec<Batch>, busy: bool, quit: bool }
struct Room { tray: Mutex<Tray>, bell: Condvar, hand: Mutex<Hand> }
pub static ON: AtomicU32 = AtomicU32::new(1);
/// D1_PROF: microseconds the thread worked, and the first one waited for it; settings left out and made.
pub static WORKED: AtomicU64 = AtomicU64::new(0); pub static WAITED: AtomicU64 = AtomicU64::new(0); pub static SAME: AtomicU64 = AtomicU64::new(0); pub static SET: AtomicU64 = AtomicU64::new(0);
pub struct Scribe { room: Arc<Room>, now: RefCell<Vec<Do>>, own: std::cell::Cell<bool>, thread: Option<std::thread::JoinHandle<()>> }
const MANY: usize = 192;
/// Where the two blocks of a draw lie in the buffer that begins at `base`; a program without one gets the buffer's start, which it does not read.
fn offsets(push: &[u32; 38], base: u64) -> [u32; 2] { [34, 36].map(|i| (push[i] as u64 | (push[i + 1] as u64) << 32).checked_sub(base).filter(|x| x >> 32 == 0).unwrap_or(0) as u32) }
/// Bytes of constants and indices copied to the card.
pub static BYTES: AtomicU64 = AtomicU64::new(0);
/// Stretches (from, to) as copies to the same place, widened to 256 bytes at both ends; empty ones left out.
fn pieces(v: &[(usize, usize)]) -> Vec<vk::BufferCopy> { v.iter().filter(|(a, b)| a < b).map(|&(a, b)| { let (a, b) = (a & !255, (b + 255) & !255); vk::BufferCopy { src_offset: a as u64, dst_offset: a as u64, size: (b - a) as u64 } }).collect() }
impl Hand {
    unsafe fn run(&mut self, x: Do) { match x {
        Do::Begin(cb) => { self.cb = cb; self.last = None; self.short = None; let _ = self.dev.begin_command_buffer(cb, &vk::CommandBufferBeginInfo::default().flags(vk::CommandBufferUsageFlags::ONE_TIME_SUBMIT)); }
        Do::Other(f) => f(&self.dev, self.cb),
        Do::Submit(fence, sig, pre, ups, over, told) => { let both = [pre, self.cb]; let over = over.map(|o| { let mut v = vec![o.part]; if let Some(p) = &self.press { v.extend(p.wrote(o.slot)); } let v = pieces(&v); BYTES.fetch_add(v.iter().map(|x| x.size).sum::<u64>(), Relaxed); (o.from, o.to, v) }).filter(|x| !x.2.is_empty()); let cbs = if ups.is_empty() && over.is_none() { &both[1..] } else { self.ahead(pre, &ups, over); &both[..] }; let _ = self.dev.end_command_buffer(self.cb); let sig: Vec<_> = sig.into_iter().collect();
            let r = self.dev.queue_submit(self.q, &[vk::SubmitInfo::default().command_buffers(cbs).signal_semaphores(&sig)], fence); self.cb = vk::CommandBuffer::null(); if let Err(e) = &r { l!("RENDERER submit failed: {e:?}"); } told(r.is_ok()); }
        Do::Twin(dev, ix) => { if let Some(u) = &mut self.ubo { u.1 = dev; } self.ix = ix; self.short = None; if let Some(p) = self.press.as_mut() { p.moved(dev); } }
        Do::Draw(..) if self.cb == vk::CommandBuffer::null() => stray("a draw"),
        Do::Draw(mut s, w, l) => { if let (Some(l), Some(p)) = (l, self.press.as_mut()) { p.fill(&l, &mut s.push); } self.draw(&s, w) }
        Do::Copy(a, to, n, sum) => vk_::press::copy(a, to, n, sum),
        Do::Map(m) => if let Some(p) = self.press.as_mut() { p.map = m; },
        Do::Changed(a, n) => if let Some(p) = self.press.as_mut() { p.changed(a, n); },
    } }
    /// The uploads of a portion in a list of their own, which the GPU gets in front of it: one stop for all of them together.
    unsafe fn ahead(&self, cb: vk::CommandBuffer, ups: &[Up], over: Option<(vk::Buffer, vk::Buffer, Vec<vk::BufferCopy>)>) {
        let (d, all) = (&self.dev, vk::PipelineStageFlags::ALL_COMMANDS); let (w, rw) = (vk::AccessFlags::MEMORY_WRITE, vk::AccessFlags::MEMORY_READ | vk::AccessFlags::MEMORY_WRITE); let _ = d.begin_command_buffer(cb, &vk::CommandBufferBeginInfo::default().flags(vk::CommandBufferUsageFlags::ONE_TIME_SUBMIT));
        let new: Vec<_> = ups.iter().filter(|u| u.new).map(|u| vk::ImageMemoryBarrier::default().image(u.img).old_layout(vk::ImageLayout::UNDEFINED).new_layout(vk::ImageLayout::GENERAL).src_queue_family_index(vk::QUEUE_FAMILY_IGNORED).dst_queue_family_index(vk::QUEUE_FAMILY_IGNORED).src_access_mask(w).dst_access_mask(rw)
            .subresource_range(vk::ImageSubresourceRange { aspect_mask: vk::ImageAspectFlags::COLOR, base_mip_level: 0, level_count: vk::REMAINING_MIP_LEVELS, base_array_layer: 0, layer_count: 1 })).collect();
        let m = [vk::MemoryBarrier::default().src_access_mask(w).dst_access_mask(rw)];
        // Before the stop: nothing the chip still works on reads this slot, so it copies while the last portion is being drawn.
        if let Some((a, b, v)) = over { d.cmd_copy_buffer(cb, a, b, &v); }
        if !ups.is_empty() { d.cmd_pipeline_barrier(cb, all, vk::PipelineStageFlags::TRANSFER, Default::default(), &m, &[], &new); }
        for u in ups { d.cmd_copy_buffer_to_image(cb, u.from, u.img, vk::ImageLayout::GENERAL, &u.parts); }
        d.cmd_pipeline_barrier(cb, vk::PipelineStageFlags::TRANSFER, all, Default::default(), &m, &[], &[]); let _ = d.end_command_buffer(cb);
    }
    unsafe fn draw(&mut self, s: &State, w: What) {
        let (d, cb) = (&self.dev, self.cb); let l = self.last.as_ref(); let (mut n, mut m) = (0u64, 0u64); let mut new = |x: bool| { if x { n += 1; } else { m += 1; } x };
        if new(l.is_none_or(|l| l.pipe != s.pipe)) { d.cmd_bind_pipeline(cb, vk::PipelineBindPoint::GRAPHICS, s.pipe); }
        if new(l.is_none_or(|l| l.set != s.set)) { d.cmd_bind_descriptor_sets(cb, vk::PipelineBindPoint::GRAPHICS, self.layout, 0, &[s.set], &[]); }
        if let Some((set, base)) = self.ubo { if new(l.is_none_or(|l| l.push[34..] != s.push[34..])) { d.cmd_bind_descriptor_sets(cb, vk::PipelineBindPoint::GRAPHICS, self.layout, 1, &[set], &offsets(&s.push, base)); } }
        // Only the stretch of the constants that differs.
        let (a, b) = match l { None => (0, 38), Some(l) => match (0..38).find(|&i| l.push[i] != s.push[i]) { None => (0, 0), Some(a) => (a, (a..38).rev().find(|&i| l.push[i] != s.push[i]).unwrap() + 1) } };
        if new(b > a) { d.cmd_push_constants(cb, self.layout, vk::ShaderStageFlags::ALL_GRAPHICS, a as u32 * 4, std::slice::from_raw_parts(s.push.as_ptr().add(a) as *const u8, (b - a) * 4)); }
        if new(l.is_none_or(|l| l.vp != s.vp)) { let v = s.vp; d.cmd_set_viewport(cb, 0, &[vk::Viewport { x: v[0], y: v[1], width: v[2], height: v[3], min_depth: v[4], max_depth: v[5] }]); }
        if new(l.is_none_or(|l| l.sc != s.sc)) { let v = s.sc; d.cmd_set_scissor(cb, 0, &[vk::Rect2D { offset: vk::Offset2D { x: v[0] as i32, y: v[1] as i32 }, extent: vk::Extent2D { width: v[2], height: v[3] } }]); }
        if new(l.is_none_or(|l| l.dc & 0x76 != s.dc & 0x76)) { let dc = s.dc; d.cmd_set_depth_test_enable(cb, dc & 2 != 0); d.cmd_set_depth_write_enable(cb, dc & 6 == 6); d.cmd_set_depth_compare_op(cb, vk::CompareOp::from_raw((dc >> 4 & 7) as i32)); }
        // The game's fourth bit: only where the depth already there lies in this stretch. It paints each stretch of the sun's shadow that way; without it every one of the four went over the whole picture (Project Tiger, tiger_vk_targets.cpp, GPL-2.0).
        let bound = |s: &State| (s.dc & 8 != 0 && BOUNDS.load(Relaxed)).then_some(s.bounds);
        if new(l.is_none_or(|l| bound(l) != bound(s))) { d.cmd_set_depth_bounds_test_enable(cb, bound(s).is_some()); let b = bound(s).unwrap_or([0.0, 1.0]); d.cmd_set_depth_bounds(cb, b[0], b[1]); }
        if new(l.is_none_or(|l| l.bias != s.bias)) { d.cmd_set_depth_bias(cb, s.bias[0], s.bias[1], s.bias[2]); }
        if new(l.is_none_or(|l| l.blend != s.blend)) { d.cmd_set_blend_constants(cb, &s.blend); }
        if new(l.is_none_or(|l| l.stencil != s.stencil)) { d.cmd_set_stencil_test_enable(cb, s.stencil); }
        for (i, face) in [vk::StencilFaceFlags::FRONT, vk::StencilFaceFlags::BACK].into_iter().enumerate() { let f = &s.faces[i]; if new(l.is_none_or(|l| l.faces[i] != *f)) {
            d.cmd_set_stencil_op(cb, face, f.ops[0], f.ops[1], f.ops[2], vk::CompareOp::from_raw(f.func)); d.cmd_set_stencil_compare_mask(cb, face, f.mask); d.cmd_set_stencil_write_mask(cb, face, f.wmask); d.cmd_set_stencil_reference(cb, face, f.re); } }
        match w { What::Nothing => {} What::Plain(c, i) => d.cmd_draw(cb, c, i, 0, 0),
            // The buffer stays bound from its start; the draw says where its indices begin (always a multiple of their size).
            What::Indexed(b, o, short, c, i) => { let b = if b == vk::Buffer::null() { self.ix } else { b }; if new(self.short != Some((b, short))) { d.cmd_bind_index_buffer(cb, b, 0, if short { vk::IndexType::UINT16 } else { vk::IndexType::UINT32 }); self.short = Some((b, short)); } d.cmd_draw_indexed(cb, c, i, (o / if short { 2 } else { 4 }) as u32, 0, 0) } }
        self.last = Some(*s); if prof::on() { SAME.fetch_add(m, Relaxed); SET.fetch_add(n, Relaxed); }
    }
}
fn work(r: Arc<Room>) { loop {
    let mut b = { let mut t = r.tray.lock().unwrap(); loop { if let Some(b) = t.full.pop_front() { t.busy = true; break b } if t.quit { return } t = r.bell.wait(t).unwrap(); } };
    let at = std::time::Instant::now(); { let mut h = r.hand.lock().unwrap(); for x in b.0.drain(..) { unsafe { h.run(x) } } } WORKED.fetch_add(at.elapsed().as_micros() as u64, Relaxed);
    let mut t = r.tray.lock().unwrap(); t.busy = false; if t.empty.len() < 32 { t.empty.push(b); } if t.full.is_empty() { r.bell.notify_all(); }
} }
/// A copy of what a slice holds, for a call made later.
macro_rules! later { ($s:ident, |$d:ident, $cb:ident| $e:expr) => { $s.put(Do::Other(Box::new(move |$d, $cb| { if $cb == vk::CommandBuffer::null() { return stray(stringify!($e)) } $e }))) } }
/// Something for a list when none is open: left out and said, since the driver would write into a list it has already put away.
fn stray(what: &str) { static N: AtomicU32 = AtomicU32::new(0); if N.fetch_add(1, Relaxed) < 20 { l!("RENDERER outside a list, left out: {what}"); } }
impl Scribe {
    pub fn new(dev: &ash::Device, q: vk::Queue, layout: vk::PipelineLayout) -> Scribe {
        if let Some(x) = env("D1_SCRIBE").and_then(|x| x.parse().ok()) { ON.store(x, Relaxed); }
        let room = Arc::new(Room { tray: Default::default(), bell: Condvar::new(), hand: Mutex::new(Hand { ubo: None, press: None, dev: dev.clone(), q, layout, ix: vk::Buffer::null(), cb: vk::CommandBuffer::null(), last: None, short: None }) });
        let r = room.clone(); Scribe { room, now: RefCell::new(Vec::with_capacity(MANY)), own: true.into(), thread: Some(std::thread::spawn(move || work(r))) }
    }
    pub fn press(&self, p: vk_::press::Press) { self.room.hand.lock().unwrap().press = Some(p); }
    pub fn blocks(&self, set: vk::DescriptorSet, base: u64) { self.room.hand.lock().unwrap().ubo = Some((set, base)); }
    pub fn indices(&self, b: vk::Buffer) { self.room.hand.lock().unwrap().ix = b; }
    pub fn put(&self, x: Do) { let mut n = self.now.borrow_mut(); n.push(x); if n.len() >= MANY { self.pass(&mut n); } }
    /// Hand over what was put down so far.
    pub fn send(&self) { let mut n = self.now.borrow_mut(); if !n.is_empty() { self.pass(&mut n); } }
    fn pass(&self, n: &mut Vec<Do>) {
        if !self.own.get() { let mut h = self.room.hand.lock().unwrap(); for x in n.drain(..) { unsafe { h.run(x) } } return }
        let mut t = self.room.tray.lock().unwrap(); let e = t.empty.pop().map_or_else(|| Vec::with_capacity(MANY), |b| b.0); t.full.push_back(Batch(std::mem::replace(n, e))); if !t.busy { self.room.bell.notify_all(); }
    }
    /// Wait until everything put down so far was told to the driver.
    pub fn drain(&self) { self.send(); let at = std::time::Instant::now(); let mut t = self.room.tray.lock().unwrap(); while t.busy || !t.full.is_empty() { t = self.room.bell.wait(t).unwrap(); } WAITED.fetch_add(at.elapsed().as_micros() as u64, Relaxed); }
    /// Called when a picture is shown: `scribe 0` on the live link lets the first thread do it all itself again, D1_TRY=scribe takes turns of 20 s.
    pub fn turn(&self) { static TRY: std::sync::OnceLock<bool> = std::sync::OnceLock::new(); if *TRY.get_or_init(|| env("D1_TRY").is_some_and(|x| x == "scribe")) { ON.store((unsafe { GetTickCount64() } / 20_000 % 2) as u32, Relaxed); }
        let w = ON.load(Relaxed) == 1; if w != self.own.get() { self.drain(); self.own.set(w); l!("TRY second drawing thread: {}", w as u32); } }
    pub fn stop(&mut self) { self.drain(); self.room.tray.lock().unwrap().quit = true; self.room.bell.notify_all(); if let Some(t) = self.thread.take() { let _ = t.join(); } }

    // The driver's calls as the renderer makes them; the command buffer is the one last begun.
    /// Something of our own, with everything it needs (it brings its own pipeline: only where the game draws nothing any more in this list).
    pub unsafe fn own(&self, f: impl FnOnce(&ash::Device, vk::CommandBuffer) + Send + 'static) { later!(self, |d, cb| f(d, cb)) }
    pub unsafe fn cmd_end_rendering(&self) { later!(self, |d, cb| d.cmd_end_rendering(cb)) }
    pub unsafe fn cmd_begin_rendering(&self, r: &vk::RenderingInfo) {
        let att = std::slice::from_raw_parts(if r.color_attachment_count == 0 { std::ptr::NonNull::dangling().as_ptr() } else { r.p_color_attachments }, r.color_attachment_count as usize).iter().map(|a| (a.image_view, a.image_layout, a.load_op, a.store_op, a.clear_value)).collect::<Vec<_>>();
        let one = |p: *const vk::RenderingAttachmentInfo| if p.is_null() { None } else { let a = &*p; Some((a.image_view, a.image_layout, a.load_op, a.store_op, a.clear_value)) }; let (z, s, area, layers) = (one(r.p_depth_attachment), one(r.p_stencil_attachment), r.render_area, r.layer_count);
        later!(self, |d, cb| { let mk = |a: &(vk::ImageView, vk::ImageLayout, vk::AttachmentLoadOp, vk::AttachmentStoreOp, vk::ClearValue)| vk::RenderingAttachmentInfo::default().image_view(a.0).image_layout(a.1).load_op(a.2).store_op(a.3).clear_value(a.4);
            let att: Vec<_> = att.iter().map(mk).collect(); let (z, s) = (z.as_ref().map(mk), s.as_ref().map(mk)); let mut ri = vk::RenderingInfo::default().render_area(area).layer_count(layers).color_attachments(&att); if let Some(z) = &z { ri = ri.depth_attachment(z); } if let Some(s) = &s { ri = ri.stencil_attachment(s); } d.cmd_begin_rendering(cb, &ri) }) }
    pub unsafe fn cmd_pipeline_barrier(&self, a: vk::PipelineStageFlags, b: vk::PipelineStageFlags, f: vk::DependencyFlags, m: &[vk::MemoryBarrier<'static>], u: &[vk::BufferMemoryBarrier<'static>], i: &[vk::ImageMemoryBarrier<'static>]) { let (m, u, i) = (m.to_vec(), u.to_vec(), i.to_vec()); later!(self, |d, cb| d.cmd_pipeline_barrier(cb, a, b, f, &m, &u, &i)) }
    pub unsafe fn cmd_clear_color_image(&self, i: vk::Image, l: vk::ImageLayout, c: &vk::ClearColorValue, r: &[vk::ImageSubresourceRange]) { let (c, r) = (*c, r.to_vec()); later!(self, |d, cb| d.cmd_clear_color_image(cb, i, l, &c, &r)) }
    pub unsafe fn cmd_copy_image(&self, a: vk::Image, al: vk::ImageLayout, b: vk::Image, bl: vk::ImageLayout, r: &[vk::ImageCopy]) { let r = r.to_vec(); later!(self, |d, cb| d.cmd_copy_image(cb, a, al, b, bl, &r)) }
    pub unsafe fn cmd_blit_image(&self, a: vk::Image, al: vk::ImageLayout, b: vk::Image, bl: vk::ImageLayout, r: &[vk::ImageBlit], f: vk::Filter) { let r = r.to_vec(); later!(self, |d, cb| d.cmd_blit_image(cb, a, al, b, bl, &r, f)) }
    pub unsafe fn cmd_copy_buffer_to_image(&self, a: vk::Buffer, b: vk::Image, l: vk::ImageLayout, r: &[vk::BufferImageCopy]) { let r = r.to_vec(); later!(self, |d, cb| d.cmd_copy_buffer_to_image(cb, a, b, l, &r)) }
    pub unsafe fn cmd_copy_image_to_buffer(&self, a: vk::Image, l: vk::ImageLayout, b: vk::Buffer, r: &[vk::BufferImageCopy]) { let r = r.to_vec(); later!(self, |d, cb| d.cmd_copy_image_to_buffer(cb, a, l, b, &r)) }
    pub unsafe fn cmd_copy_buffer(&self, a: vk::Buffer, b: vk::Buffer, r: &[vk::BufferCopy]) { let r = r.to_vec(); later!(self, |d, cb| d.cmd_copy_buffer(cb, a, b, &r)) }
    pub unsafe fn cmd_clear_attachments(&self, a: &[vk::ClearAttachment], r: &[vk::ClearRect]) { let (a, r) = (a.to_vec(), r.to_vec()); later!(self, |d, cb| d.cmd_clear_attachments(cb, &a, &r)) }
    pub unsafe fn cmd_reset_query_pool(&self, p: vk::QueryPool, a: u32, n: u32) { later!(self, |d, cb| d.cmd_reset_query_pool(cb, p, a, n)) }
    pub unsafe fn cmd_begin_query(&self, p: vk::QueryPool, a: u32, f: vk::QueryControlFlags) { later!(self, |d, cb| d.cmd_begin_query(cb, p, a, f)) }
    pub unsafe fn cmd_end_query(&self, p: vk::QueryPool, a: u32) { later!(self, |d, cb| d.cmd_end_query(cb, p, a)) }
    pub unsafe fn cmd_write_timestamp(&self, s: vk::PipelineStageFlags, p: vk::QueryPool, a: u32) { later!(self, |d, cb| d.cmd_write_timestamp(cb, s, p, a)) }
}
#[cfg(test)] mod tests { use super::*;
    #[test] fn blocks_by_their_distance() { let mut p = [0u32; 38]; let b = 0x1_2345_0000u64; for (i, a) in [(34, b + 0x500), (36, 0)] { p[i] = a as u32; p[i + 1] = (a >> 32) as u32; } assert_eq!(offsets(&p, b), [0x500, 0]); }
    #[test] fn only_what_was_written_goes_to_the_card() { let v: Vec<_> = pieces(&[(0, 0), (512, 700), (1024, 1025), (4096, 4096)]).iter().map(|x| (x.src_offset, x.dst_offset, x.size)).collect(); assert_eq!(v, [(512, 512, 256), (1024, 1024, 256)]); }
    /// A driver none of whose functions is there: any call to it ends the test.
    #[test] fn a_stop_after_the_end_stays_with_us() {
        let dev = unsafe { ash::Device::load_with(|_| std::ptr::null(), vk::Device::null()) }; let r = Scribe::new(&dev, vk::Queue::null(), vk::PipelineLayout::null());
        unsafe { r.cmd_pipeline_barrier(vk::PipelineStageFlags::ALL_COMMANDS, vk::PipelineStageFlags::ALL_COMMANDS, Default::default(), &[vk::MemoryBarrier::default()], &[], &[]); r.cmd_end_rendering(); } r.drain(); let mut r = r; r.stop();
    }
}
