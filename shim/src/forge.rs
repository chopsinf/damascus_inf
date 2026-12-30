// SPDX-License-Identifier: GPL-2.0-or-later
//! Pipelines are made here, by several threads, and what the driver made of them is kept in the user folder for the next start.
use super::*; use ash::vk; use std::{collections::{HashMap, VecDeque}, sync::{Arc, Condvar, Mutex}, time::{Duration, Instant}}; use crate::vk::{PipeKey, factor, op, R};
#[derive(Default)] struct Desk { todo: VecDeque<(PipeKey, Option<vk::ShaderModule>)>, done: Vec<(PipeKey, R<vk::Pipeline>)>, bake: Vec<recipes::Job>, linear: bool, baked: (usize, usize, usize), made: (usize, usize, f64), busy: usize, quit: bool, fresh: usize, saved: Option<Instant>, saving: bool }
pub struct Forge { desk: Arc<(Mutex<Desk>, Condvar)>, hands: Vec<std::thread::JoinHandle<()>>, dev: ash::Device, cache: vk::PipelineCache }
const MARK: &[u8; 8] = b"d1pipes1";
fn sum(b: &[u8]) -> u64 { b.chunks(8).fold(0xcbf2_9ce4_8422_2325u64, |h, c| { let mut x = [0u8; 8]; x[..c.len()].copy_from_slice(c); (h ^ u64::from_le_bytes(x)).wrapping_mul(0x9E37_79B9_7F4A_7C15).rotate_left(23) }) }
fn keep(dev: &ash::Device, cache: vk::PipelineCache, file: &str) {
    let Ok(b) = (unsafe { dev.get_pipeline_cache_data(cache) }) else { return }; let mut o = MARK.to_vec(); o.extend(sum(&b).to_le_bytes()); o.extend(&b); let t = format!("{file}.new");
    match std::fs::write(&t, &o).and_then(|_| std::fs::rename(&t, file)) { Ok(()) => l!("PIPELINES kept for the next start: {} KB", o.len() >> 10), Err(e) => l!("PIPELINES not kept: {e}") }
}
impl Forge {
    pub unsafe fn new(dev: &ash::Device, layout: vk::PipelineLayout, gpu: &vk::PhysicalDeviceProperties) -> Forge {
        let file = format!("{}\\pipes2-{:x}-{:x}.bin", env("D1_USER").unwrap_or(".".into()), gpu.vendor_id, gpu.device_id); let old = std::fs::read(&file).ok().filter(|b| b.len() > 16 && b[..8] == *MARK && b[8..16] == sum(&b[16..]).to_le_bytes()).map(|b| b[16..].to_vec()).unwrap_or_default();
        let make = |d: &[u8]| dev.create_pipeline_cache(&vk::PipelineCacheCreateInfo::default().initial_data(d), None); let cache = make(&old).or_else(|_| make(&[])).unwrap_or(vk::PipelineCache::null());
        let n = (std::thread::available_parallelism().map_or(4, |n| n.get()) / 2).clamp(2, 8); l!("PIPELINES {n} threads, {} KB from before", old.len() >> 10); let desk: Arc<(Mutex<Desk>, Condvar)> = Default::default();
        let hands = (0..n).map(|_| { let (dev, desk, file) = (dev.clone(), desk.clone(), file.clone()); std::thread::spawn(move || { extern "system" { fn SetThreadPriority(h: P, p: i32) -> i32; fn GetCurrentThread() -> P; } unsafe { SetThreadPriority(GetCurrentThread(), -1); }
            let mut l = desk.0.lock().unwrap(); loop {
                if l.quit { return }
                if let Some((k, rect)) = l.todo.pop_front() { l.busy += 1; drop(l); if let Some(t) = env("D1_SLOW_PIPES").and_then(|x| x.parse().ok()) { std::thread::sleep(Duration::from_millis(t)); } /* a test: a slow driver, ms for each */ let t = Instant::now(); let p = unsafe { make_one(&dev, layout, cache, &k, rect) }; let t = t.elapsed().as_secs_f64() * 1e3; l = desk.0.lock().unwrap(); l.made.0 += 1; l.made.1 += (t > 8.0) as usize; l.made.2 += t; let m = l.made; if m.0 % 100 == 0 { l!("PIPELINES made for the game {}, {} of them took over 8 ms, {:.0} ms together", m.0, m.1, m.2); } l.busy -= 1; l.fresh += 1; l.done.push((k, p)); desk.1.notify_all(); continue }
                // Nothing the game waits for: from the recipes, one at a time.
                if let Some(j) = l.bake.pop() { let linear = l.linear; l.busy += 1; drop(l); let ok = unsafe { bake_one(&dev, layout, cache, j, linear) }; l = desk.0.lock().unwrap(); l.busy -= 1; l.fresh += 1; l.baked.0 += 1; l.baked.2 += !ok as usize; let b = l.baked;
                    if b.0 % 500 == 0 || b.0 == b.1 { l!("BAKED {} of {}, {} failed", b.0, b.1, b.2); } if b.0 == b.1 { l.saved = None; } else if l.saved.is_none_or(|t| t.elapsed() > Duration::from_secs(60)) && !l.saving { l.saving = true; drop(l); keep(&dev, cache, &file); l = desk.0.lock().unwrap(); l.saving = false; l.saved = Some(Instant::now()); } continue }
                // Nothing to do: keep what is new, not more often than every 10 s, by one thread.
                if l.fresh > 0 && l.busy == 0 && !l.saving && l.saved.is_none_or(|t| t.elapsed() > Duration::from_secs(if gamelog::latest().starts_with("activity:in_world") { 600 } else { 30 }))      /* 70 MB: not in the middle of a match */ && cache != vk::PipelineCache::null() { l.saving = true; l.fresh = 0; drop(l); keep(&dev, cache, &file); l = desk.0.lock().unwrap(); l.saving = false; l.saved = Some(Instant::now()); continue }
                l = desk.1.wait_timeout(l, Duration::from_secs(3)).unwrap().0; } }) }).collect();
        Forge { desk, hands, dev: dev.clone(), cache }
    }
    /// D1_BAKE=1: make every pipeline a recipe is known for, beside the game. They end up in the driver's cache; when the game wants one it is there.
    pub fn bake(&self, linear: bool) { let desk = self.desk.clone(); std::thread::spawn(move || { let j = recipes::jobs(); l!("BAKED 0 of {}, 0 failed", j.len()); let mut l = desk.0.lock().unwrap(); l.linear = linear; l.baked = (0, j.len(), 0); l.bake = j; desk.1.notify_all(); }); }
    pub fn order(&self, k: PipeKey, rect: Option<vk::ShaderModule>, first: bool) { let mut l = self.desk.0.lock().unwrap(); if first { l.todo.push_front((k, rect)) } else { l.todo.push_back((k, rect)) } self.desk.1.notify_all(); }
    /// Take over what is ready, and wait up to that long for this one.
    pub fn collect<S: std::hash::BuildHasher>(&self, to: &mut HashMap<PipeKey, Option<R<vk::Pipeline>>, S>, k: &PipeKey, left: Duration) {
        let end = Instant::now() + left; let mut l = self.desk.0.lock().unwrap(); loop { for (k, p) in l.done.drain(..) { to.insert(k, Some(p)); } if matches!(to.get(k), Some(Some(_))) { return }
            if let Some(i) = l.todo.iter().position(|x| x.0 == *k).filter(|&i| i > 0 && left.as_secs() > 1) { let x = l.todo.remove(i).unwrap(); l.todo.push_front(x); }      // it is waited for: next
            let now = Instant::now(); if now >= end { return } l = self.desk.1.wait_timeout(l, end - now).unwrap().0; }
    }
    pub unsafe fn stop(&mut self) { { let mut l = self.desk.0.lock().unwrap(); l.quit = true; l.todo.clear(); l.bake.clear(); self.desk.1.notify_all(); } for h in self.hands.drain(..) { let _ = h.join(); } self.dev.destroy_pipeline_cache(self.cache, None); self.cache = vk::PipelineCache::null(); }
}
unsafe fn bake_one(dev: &ash::Device, layout: vk::PipelineLayout, cache: vk::PipelineCache, j: recipes::Job, linear: bool) -> bool {
    use vk::Handle; let Some(vs) = recipes::module(dev, &j.vs, linear) else { return false }; let mut mods = vec![vs]; let mut k = j.key; k.vs = vs.as_raw(); let mut ok = true; let mut rect = None;
    if let Some(p) = &j.ps { match recipes::module(dev, p, linear) { Some(m) => { k.ps = m.as_raw(); mods.push(m); } None => ok = false } }
    if k.rect != 0 { let mut n = 0; let p = gcn::gcn_rect_gs(k.rect & 0x7fff_ffff, &mut n); rect = dev.create_shader_module(&vk::ShaderModuleCreateInfo::default().code(std::slice::from_raw_parts(p, n)), None).ok(); gcn::gcn_free_words(p); match rect { Some(m) => mods.push(m), None => ok = false } }
    if ok { match make_one(dev, layout, cache, &k, rect) { Ok(p) => dev.destroy_pipeline(p, None), Err(_) => ok = false } } for m in mods { dev.destroy_shader_module(m, None); } ok
}
unsafe fn make_one(dev: &ash::Device, layout: vk::PipelineLayout, cache: vk::PipelineCache, k: &PipeKey, rect: Option<vk::ShaderModule>) -> R<vk::Pipeline> {
        let st = |m, s| vk::PipelineShaderStageCreateInfo::default().module(m).stage(s).name(c"main"); use vk::Handle; let mut stages = vec![st(vk::ShaderModule::from_raw(k.vs), vk::ShaderStageFlags::VERTEX)];
        if let Some(m) = rect { stages.push(st(m, vk::ShaderStageFlags::GEOMETRY)); } if k.ps != 0 { stages.push(st(vk::ShaderModule::from_raw(k.ps), vk::ShaderStageFlags::FRAGMENT)); }
        let (vi, ia) = (vk::PipelineVertexInputStateCreateInfo::default(), vk::PipelineInputAssemblyStateCreateInfo::default().topology(vk::PrimitiveTopology::from_raw(k.topo)).primitive_restart_enable(matches!(vk::PrimitiveTopology::from_raw(k.topo), vk::PrimitiveTopology::LINE_STRIP | vk::PrimitiveTopology::TRIANGLE_FAN | vk::PrimitiveTopology::TRIANGLE_STRIP))); let vp = vk::PipelineViewportStateCreateInfo::default().viewport_count(1).scissor_count(1);
        let mut cull = vk::CullModeFlags::NONE; if k.cull & 1 != 0 { cull |= vk::CullModeFlags::FRONT } if k.cull & 2 != 0 { cull |= vk::CullModeFlags::BACK }
        let rs = vk::PipelineRasterizationStateCreateInfo::default().line_width(1.0).depth_bias_enable(true).depth_clamp_enable(k.cull & 8 != 0).cull_mode(cull).front_face(if k.cull & 4 != 0 { vk::FrontFace::CLOCKWISE } else { vk::FrontFace::COUNTER_CLOCKWISE }); let ms = vk::PipelineMultisampleStateCreateInfo::default().rasterization_samples(vk::SampleCountFlags::TYPE_1); let ds = vk::PipelineDepthStencilStateCreateInfo::default();
        let n = k.fmt.iter().rposition(|x| *x != 0).map_or(0, |i| i + 1); let fm: Vec<_> = k.fmt[..n].iter().map(|x| vk::Format::from_raw(*x)).collect();
        let ba: Vec<_> = (0..n).map(|i| { let b = k.blend[i]; let mut a = vk::PipelineColorBlendAttachmentState::default().color_write_mask(vk::ColorComponentFlags::from_raw(k.mask >> (i * 4) & 15));
            if b >> 30 & 1 == 1 { let sep = b >> 29 & 1 == 1; let ab = if sep { b >> 16 } else { b }; a = a.blend_enable(true).src_color_blend_factor(factor(b)).color_blend_op(op(b >> 5)).dst_color_blend_factor(factor(b >> 8)).src_alpha_blend_factor(factor(ab)).alpha_blend_op(op(ab >> 5)).dst_alpha_blend_factor(factor(ab >> 8)); } a }).collect();
        let cb = vk::PipelineColorBlendStateCreateInfo::default().attachments(&ba);
        let dy = [vk::DynamicState::VIEWPORT, vk::DynamicState::SCISSOR, vk::DynamicState::DEPTH_TEST_ENABLE, vk::DynamicState::DEPTH_WRITE_ENABLE, vk::DynamicState::DEPTH_COMPARE_OP, vk::DynamicState::DEPTH_BOUNDS_TEST_ENABLE, vk::DynamicState::DEPTH_BOUNDS, vk::DynamicState::DEPTH_BIAS, vk::DynamicState::BLEND_CONSTANTS, vk::DynamicState::STENCIL_TEST_ENABLE, vk::DynamicState::STENCIL_OP, vk::DynamicState::STENCIL_COMPARE_MASK, vk::DynamicState::STENCIL_WRITE_MASK, vk::DynamicState::STENCIL_REFERENCE]; let dy = vk::PipelineDynamicStateCreateInfo::default().dynamic_states(&dy);
        let mut ri = vk::PipelineRenderingCreateInfo::default().color_attachment_formats(&fm).depth_attachment_format(vk::Format::from_raw(k.depth)).stencil_attachment_format(vk::Format::from_raw(k.depth));
        let ci = vk::GraphicsPipelineCreateInfo::default().stages(&stages).vertex_input_state(&vi).input_assembly_state(&ia).viewport_state(&vp).rasterization_state(&rs).multisample_state(&ms).depth_stencil_state(&ds).color_blend_state(&cb).dynamic_state(&dy).layout(layout).push_next(&mut ri).flags(if EXEC.get().is_some() { vk::PipelineCreateFlags::CAPTURE_STATISTICS_KHR } else { Default::default() });
        let p = dev.create_graphics_pipelines(cache, &[ci], None).map(|p| p[0]).map_err(|e| e.1); if let Ok(p) = p { isa(p, k); exec(p, k); } p
}
/// D1_EXEC=1: the driver's own numbers about each program (instructions, registers, what it spills), where it tells them.
pub static EXEC: std::sync::OnceLock<ash::khr::pipeline_executable_properties::Device> = std::sync::OnceLock::new();
unsafe fn exec(p: vk::Pipeline, k: &PipeKey) {
    let Some(d) = EXEC.get() else { return }; let Ok(l) = d.get_pipeline_executable_properties(&vk::PipelineInfoKHR::default().pipeline(p)) else { return }; let text = |c: &[std::ffi::c_char]| c.iter().take_while(|x| **x != 0).map(|x| *x as u8 as char).collect::<String>();
    for (i, e) in l.iter().enumerate() { let Ok(s) = d.get_pipeline_executable_statistics(&vk::PipelineExecutableInfoKHR::default().pipeline(p).executable_index(i as u32)) else { continue };
        let s: Vec<_> = s.iter().map(|s| format!("{} {}", text(&s.name), match s.format { vk::PipelineExecutableStatisticFormatKHR::FLOAT64 => format!("{:.2}", s.value.f64), vk::PipelineExecutableStatisticFormatKHR::BOOL32 => s.value.b32.to_string(), _ => s.value.u64.to_string() })).collect(); l!("EXEC {} of vs {:x} ps {:x}: {}", text(&e.name), k.vs, k.ps, s.join(", ")); }
}
/// D1_ISA=1, AMD only: what the driver made of our programs, counted by kind of instruction; the longest of the depth-only ones are kept whole next to the log.
pub static ISA: std::sync::OnceLock<ash::amd::shader_info::Device> = std::sync::OnceLock::new();
unsafe fn isa(p: vk::Pipeline, k: &PipeKey) {
    let Some(d) = ISA.get() else { return }; static TOP: Mutex<[usize; 2]> = Mutex::new([0; 2]);
    for (i, st) in [vk::ShaderStageFlags::VERTEX, vk::ShaderStageFlags::FRAGMENT].into_iter().enumerate() { if i == 1 && k.ps == 0 { continue }
        let used = d.get_shader_info_statistics(p, st).map(|s| format!("vgprs {} sgprs {} scratch {}", s.resource_usage.num_used_vgprs, s.resource_usage.num_used_sgprs, s.resource_usage.scratch_mem_usage_in_bytes)).unwrap_or_else(|e| format!("{e:?}"));
        let Ok(t) = d.get_shader_info_disassembly(p, st) else { l!("ISA {st:?} depth only {}: {used}, no listing", k.ps == 0); continue }; let t = String::from_utf8_lossy(&t); let mut c = std::collections::BTreeMap::<&str, u32>::new(); let mut n = 0;
        for l in t.lines() { let w = l.trim_start().split_whitespace().next().unwrap_or(""); let kind = if w.starts_with("s_load") || w.starts_with("s_buffer") { "scalar loads" } else if w.starts_with("global_") || w.starts_with("flat_") || w.starts_with("buffer_") || w.starts_with("tbuffer_") { "vector loads" } else if w.starts_with("image_") { "image" } else if w.starts_with("scratch_") { "scratch" } else if w.starts_with("s_cbranch") || w.starts_with("s_branch") { "branches" } else if w.starts_with("s_") { "scalar" } else if w.starts_with("v_") { "vector" } else { continue }; *c.entry(kind).or_default() += 1; n += 1; }
        l!("ISA {st:?} depth only {}: {n} instructions {c:?}; {used}", k.ps == 0);
        let mut m = TOP.lock().unwrap(); let j = (k.ps != 0) as usize; if i == 0 && n > m[j] { m[j] = n; let _ = std::fs::write(format!("{}.isa-{}.txt", env("D1_LOG").unwrap_or_default(), if j == 0 { "depth" } else { "colour" }), t.as_bytes()); }
    }
}
