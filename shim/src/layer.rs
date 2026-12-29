// SPDX-License-Identifier: GPL-2.0-or-later
//! A picture of our own laid over the game's with transparency, by the graphics card: our pages come in and go over the running game, and parts of them can let the game through (26 Dec 2026). Before, the CPU could only
//! put a finished picture in the game's place: closing faded to an old photograph of the menu and then jumped to the real one.
use super::*; use ash::vk; type E<T> = Result<T, vk::Result>;
fn op(v: &mut Vec<u32>, o: u32, a: &[u32]) { v.push((a.len() as u32 + 1) << 16 | o); v.extend(a); }
/// One triangle over everything, without any input.
fn vert() -> Vec<u32> { let mut w = vec![0x0723_0203, 0x0001_0000, 0, 60, 0]; let v = &mut w; op(v, 17, &[1]); op(v, 14, &[0, 1]); op(v, 15, &[0, 1, 0x6e69_616d, 0, 2, 3]); op(v, 71, &[2, 11, 0]); op(v, 71, &[3, 11, 42]);
    op(v, 19, &[4]); op(v, 33, &[5, 4]); op(v, 22, &[6, 32]); op(v, 23, &[7, 6, 4]); op(v, 21, &[8, 32, 1]); op(v, 32, &[11, 3, 7]); op(v, 32, &[12, 1, 8]); op(v, 59, &[11, 2, 3]); op(v, 59, &[12, 3, 1]);
    op(v, 43, &[8, 21, 1]); op(v, 43, &[8, 22, 2]); for (i, c) in [(24, 1f32), (25, 2.0), (26, 0.0)] { op(v, 43, &[6, i, c.to_bits()]); }
    op(v, 54, &[4, 1, 0, 5]); op(v, 248, &[30]); op(v, 61, &[8, 31, 3]); op(v, 196, &[8, 32, 31, 21]); op(v, 199, &[8, 33, 32, 22]); op(v, 199, &[8, 34, 31, 22]);
    for (i, o) in [(33, 35), (34, 38)] { op(v, 111, &[6, o, i]); op(v, 133, &[6, o + 1, o, 25]); op(v, 131, &[6, o + 2, o + 1, 24]); } op(v, 80, &[7, 41, 37, 40, 26, 24]); op(v, 62, &[2, 41]); op(v, 253, &[]); op(v, 56, &[]); w }
/// The picture's point under this one ((place - origin) * scale), with the transparency given times its own.
fn frag() -> Vec<u32> { let mut w = vec![0x0723_0203, 0x0001_0000, 0, 60, 0]; let v = &mut w; op(v, 17, &[1]); op(v, 14, &[0, 1]); op(v, 15, &[4, 1, 0x6e69_616d, 0, 2, 3]); op(v, 16, &[1, 7]); op(v, 71, &[2, 30, 0]); op(v, 71, &[3, 11, 15]); op(v, 71, &[10, 34, 0]); op(v, 71, &[10, 33, 0]); op(v, 71, &[15, 2]); op(v, 72, &[15, 0, 35, 0]); op(v, 72, &[15, 1, 35, 16]);
    op(v, 19, &[4]); op(v, 33, &[5, 4]); op(v, 22, &[6, 32]); op(v, 23, &[7, 6, 4]); op(v, 23, &[8, 6, 2]); op(v, 25, &[9, 6, 1, 0, 0, 0, 1, 0]); op(v, 27, &[11, 9]); op(v, 32, &[12, 0, 11]); op(v, 32, &[13, 3, 7]); op(v, 32, &[14, 1, 7]); op(v, 30, &[15, 7, 6]); op(v, 32, &[16, 9, 15]); op(v, 32, &[17, 9, 7]); op(v, 32, &[18, 9, 6]); op(v, 21, &[19, 32, 1]);
    op(v, 43, &[19, 20, 0]); op(v, 43, &[19, 21, 1]); op(v, 43, &[6, 22, 0]); op(v, 59, &[13, 2, 3]); op(v, 59, &[14, 3, 1]); op(v, 59, &[12, 10, 0]); op(v, 59, &[16, 23, 9]);
    op(v, 54, &[4, 1, 0, 5]); op(v, 248, &[30]); op(v, 61, &[7, 31, 3]); op(v, 65, &[17, 32, 23, 20]); op(v, 61, &[7, 33, 32]); op(v, 79, &[8, 34, 31, 31, 0, 1]); op(v, 79, &[8, 35, 33, 33, 0, 1]); op(v, 79, &[8, 36, 33, 33, 2, 3]); op(v, 131, &[8, 37, 34, 35]); op(v, 133, &[8, 38, 37, 36]);
    op(v, 61, &[11, 39, 10]); op(v, 88, &[7, 40, 39, 38, 2, 22]); op(v, 65, &[18, 41, 23, 21]); op(v, 61, &[6, 42, 41]); for i in 0..3 { op(v, 81, &[6, 43 + i, 40, i]); } op(v, 81, &[6, 47, 40, 3]); op(v, 133, &[6, 48, 42, 47]); op(v, 80, &[7, 46, 43, 44, 45, 48]); op(v, 62, &[2, 46]); op(v, 253, &[]); op(v, 56, &[]); w }
pub struct Layer { fmt: vk::Format, pub pipe: vk::Pipeline, pub pl: vk::PipelineLayout, dsl: vk::DescriptorSetLayout, sm: vk::Sampler, pool: vk::DescriptorPool, left: u32 }
/// A piece of the picture: x, y, width, height in points of the target, and how much of the game it hides (0 to 1).
pub type Piece = ([i32; 4], f32);
impl Layer {
    pub unsafe fn new(dev: &ash::Device, fmt: vk::Format) -> E<Layer> {
        let sm = dev.create_sampler(&vk::SamplerCreateInfo::default().mag_filter(vk::Filter::LINEAR).min_filter(vk::Filter::LINEAR).address_mode_u(vk::SamplerAddressMode::CLAMP_TO_EDGE).address_mode_v(vk::SamplerAddressMode::CLAMP_TO_EDGE).address_mode_w(vk::SamplerAddressMode::CLAMP_TO_EDGE), None)?;
        let b = [vk::DescriptorSetLayoutBinding::default().binding(0).descriptor_type(vk::DescriptorType::COMBINED_IMAGE_SAMPLER).descriptor_count(1).stage_flags(vk::ShaderStageFlags::FRAGMENT)]; let dsl = dev.create_descriptor_set_layout(&vk::DescriptorSetLayoutCreateInfo::default().bindings(&b), None)?;
        let pr = [vk::PushConstantRange { stage_flags: vk::ShaderStageFlags::FRAGMENT, offset: 0, size: 20 }]; let ls = [dsl]; let pl = dev.create_pipeline_layout(&vk::PipelineLayoutCreateInfo::default().set_layouts(&ls).push_constant_ranges(&pr), None)?;
        let ps = [vk::DescriptorPoolSize { ty: vk::DescriptorType::COMBINED_IMAGE_SAMPLER, descriptor_count: 64 }]; let pool = dev.create_descriptor_pool(&vk::DescriptorPoolCreateInfo::default().max_sets(64).pool_sizes(&ps), None)?;
        let (vw, fw) = (vert(), frag()); let vm = dev.create_shader_module(&vk::ShaderModuleCreateInfo::default().code(&vw), None)?; let fm = dev.create_shader_module(&vk::ShaderModuleCreateInfo::default().code(&fw), None)?;
        let st = [vk::PipelineShaderStageCreateInfo::default().stage(vk::ShaderStageFlags::VERTEX).module(vm).name(c"main"), vk::PipelineShaderStageCreateInfo::default().stage(vk::ShaderStageFlags::FRAGMENT).module(fm).name(c"main")];
        let (vi, ia) = (vk::PipelineVertexInputStateCreateInfo::default(), vk::PipelineInputAssemblyStateCreateInfo::default().topology(vk::PrimitiveTopology::TRIANGLE_LIST)); let vp = vk::PipelineViewportStateCreateInfo::default().viewport_count(1).scissor_count(1); let rs = vk::PipelineRasterizationStateCreateInfo::default().line_width(1.0); let ms = vk::PipelineMultisampleStateCreateInfo::default().rasterization_samples(vk::SampleCountFlags::TYPE_1); let ds = vk::PipelineDepthStencilStateCreateInfo::default();
        let ba = [vk::PipelineColorBlendAttachmentState::default().blend_enable(true).src_color_blend_factor(vk::BlendFactor::SRC_ALPHA).dst_color_blend_factor(vk::BlendFactor::ONE_MINUS_SRC_ALPHA).src_alpha_blend_factor(vk::BlendFactor::ZERO).dst_alpha_blend_factor(vk::BlendFactor::ONE).color_write_mask(vk::ColorComponentFlags::RGBA)]; let cb = vk::PipelineColorBlendStateCreateInfo::default().attachments(&ba);
        let dy = vk::PipelineDynamicStateCreateInfo::default().dynamic_states(&[vk::DynamicState::VIEWPORT, vk::DynamicState::SCISSOR]); let cf = [fmt]; let mut ri = vk::PipelineRenderingCreateInfo::default().color_attachment_formats(&cf);
        let ci = vk::GraphicsPipelineCreateInfo::default().stages(&st).vertex_input_state(&vi).input_assembly_state(&ia).viewport_state(&vp).rasterization_state(&rs).multisample_state(&ms).depth_stencil_state(&ds).color_blend_state(&cb).dynamic_state(&dy).layout(pl).push_next(&mut ri);
        let pipe = dev.create_graphics_pipelines(vk::PipelineCache::null(), &[ci], None).map(|v| v[0]).map_err(|e| e.1)?; dev.destroy_shader_module(vm, None); dev.destroy_shader_module(fm, None); Ok(Layer { fmt, pipe, pl, dsl, sm, pool, left: 64 })
    }
    pub fn fits(&self, fmt: vk::Format) -> bool { self.fmt == fmt && self.left > 0 }
    /// The set that reads this picture (made anew with each new picture: when the size changes).
    pub unsafe fn set(&mut self, dev: &ash::Device, view: vk::ImageView) -> E<vk::DescriptorSet> { self.left -= 1; let ls = [self.dsl]; let s = dev.allocate_descriptor_sets(&vk::DescriptorSetAllocateInfo::default().descriptor_pool(self.pool).set_layouts(&ls))?[0];
        let i = [vk::DescriptorImageInfo { sampler: self.sm, image_view: view, image_layout: vk::ImageLayout::GENERAL }]; dev.update_descriptor_sets(&[vk::WriteDescriptorSet::default().dst_set(s).dst_binding(0).descriptor_type(vk::DescriptorType::COMBINED_IMAGE_SAMPLER).image_info(&i)], &[]); Ok(s) }
}
/// Into the picture `to` (w x h): the pieces of a layer whose upper left corner lies at o, s: 1 / its width and height there.
pub unsafe fn lay(d: &ash::Device, cb: vk::CommandBuffer, (pipe, pl, set): (vk::Pipeline, vk::PipelineLayout, vk::DescriptorSet), to: vk::ImageView, (w, h): (u32, u32), o: [f32; 2], s: [f32; 2], pieces: &[Piece]) {
    let area = vk::Rect2D { offset: Default::default(), extent: vk::Extent2D { width: w, height: h } }; let a = [vk::RenderingAttachmentInfo::default().image_view(to).image_layout(vk::ImageLayout::GENERAL).load_op(vk::AttachmentLoadOp::LOAD).store_op(vk::AttachmentStoreOp::STORE)];
    d.cmd_begin_rendering(cb, &vk::RenderingInfo::default().render_area(area).layer_count(1).color_attachments(&a)); d.cmd_set_viewport(cb, 0, &[vk::Viewport { x: 0.0, y: 0.0, width: w as f32, height: h as f32, min_depth: 0.0, max_depth: 1.0 }]); d.cmd_bind_pipeline(cb, vk::PipelineBindPoint::GRAPHICS, pipe); d.cmd_bind_descriptor_sets(cb, vk::PipelineBindPoint::GRAPHICS, pl, 0, &[set], &[]);
    for ([x, y, pw, ph], alpha) in pieces { let (x0, y0, x1, y1) = ((*x).max(0), (*y).max(0), (x + pw).min(w as i32), (y + ph).min(h as i32)); if x1 <= x0 || y1 <= y0 || *alpha <= 0.0 { continue } d.cmd_set_scissor(cb, 0, &[vk::Rect2D { offset: vk::Offset2D { x: x0, y: y0 }, extent: vk::Extent2D { width: (x1 - x0) as u32, height: (y1 - y0) as u32 } }]);
        let c = [o[0], o[1], s[0], s[1], alpha.min(1.0)]; d.cmd_push_constants(cb, pl, vk::ShaderStageFlags::FRAGMENT, 0, std::slice::from_raw_parts(c.as_ptr() as *const u8, 20)); d.cmd_draw(cb, 3, 1, 0, 0); }
    d.cmd_end_rendering(cb);
}
