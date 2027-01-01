// SPDX-License-Identifier: GPL-2.0-or-later
//! Tests only: a program for the graphics card that never ends. After two seconds Windows takes the card away from us, as with a real fault.
use ash::vk;
fn op(v: &mut Vec<u32>, o: u32, a: &[u32]) { v.push((a.len() as u32 + 1) << 16 | o); v.extend(a); }
fn words(s: &str) -> Vec<u32> { let mut b = s.as_bytes().to_vec(); b.push(0); while b.len() % 4 != 0 { b.push(0); } b.chunks(4).map(|c| u32::from_le_bytes(c.try_into().unwrap())).collect() }
/// Adds 2 to a number in memory until it was 1, which it never is; the compiler cannot know that.
fn code() -> Vec<u32> {
    let mut w = vec![0x0723_0203, 0x0001_0300, 0, 60, 0]; let v = &mut w; op(v, 17, &[1]); op(v, 17, &[5347]); op(v, 10, &words("SPV_KHR_physical_storage_buffer")); op(v, 14, &[5348, 1]); op(v, 15, &[&[5, 1][..], &words("main")].concat()); op(v, 16, &[1, 17, 1, 1, 1]);
    for s in [5, 7] { op(v, 71, &[s, 2]); op(v, 72, &[s, 0, 35, 0]); } op(v, 19, &[2]); op(v, 33, &[3, 2]); op(v, 21, &[4, 32, 0]); op(v, 20, &[14]); op(v, 30, &[5, 4]); op(v, 32, &[6, 5349, 5]); op(v, 30, &[7, 6]); op(v, 32, &[8, 9, 7]); op(v, 59, &[8, 9, 9]); op(v, 32, &[11, 9, 6]); op(v, 32, &[12, 5349, 4]); for (i, c) in [(10, 0), (13, 1), (15, 2)] { op(v, 43, &[4, i, c]); }
    op(v, 54, &[2, 1, 0, 3]); op(v, 248, &[20]); op(v, 65, &[11, 21, 9, 10]); op(v, 61, &[6, 22, 21]); op(v, 65, &[12, 23, 22, 10]); op(v, 249, &[30]); op(v, 248, &[30]); op(v, 246, &[33, 32, 0]); op(v, 249, &[31]); op(v, 248, &[31]); op(v, 234, &[4, 24, 23, 13, 10, 15]); op(v, 171, &[14, 25, 24, 13]); op(v, 250, &[25, 32, 33]); op(v, 248, &[32]); op(v, 249, &[30]); op(v, 248, &[33]); op(v, 253, &[]); op(v, 56, &[]); w
}
/// `at`: the device address of four bytes that are 0. Everything made here goes with the rest (ledger.rs).
pub unsafe fn hang(d: &ash::Device, q: vk::Queue, family: u32, at: u64) -> Result<(), vk::Result> {
    let c = code(); let m = d.create_shader_module(&vk::ShaderModuleCreateInfo::default().code(&c), None)?; let r = [vk::PushConstantRange { stage_flags: vk::ShaderStageFlags::COMPUTE, offset: 0, size: 8 }]; let l = d.create_pipeline_layout(&vk::PipelineLayoutCreateInfo::default().push_constant_ranges(&r), None)?;
    let s = vk::PipelineShaderStageCreateInfo::default().stage(vk::ShaderStageFlags::COMPUTE).module(m).name(c"main"); let p = d.create_compute_pipelines(vk::PipelineCache::null(), &[vk::ComputePipelineCreateInfo::default().stage(s).layout(l)], None).map_err(|e| e.1)?[0];
    let cp = d.create_command_pool(&vk::CommandPoolCreateInfo::default().queue_family_index(family), None)?; let cb = d.allocate_command_buffers(&vk::CommandBufferAllocateInfo::default().command_pool(cp).command_buffer_count(1))?[0];
    d.begin_command_buffer(cb, &vk::CommandBufferBeginInfo::default())?; d.cmd_bind_pipeline(cb, vk::PipelineBindPoint::COMPUTE, p); d.cmd_push_constants(cb, l, vk::ShaderStageFlags::COMPUTE, 0, &at.to_le_bytes()); d.cmd_dispatch(cb, 1, 1, 1); d.end_command_buffer(cb)?; d.queue_submit(q, &[vk::SubmitInfo::default().command_buffers(&[cb])], vk::Fence::null())
}
