// SPDX-License-Identifier: GPL-2.0-or-later
//! Rust view of the GCN to SPIR-V translator in shim/gcn (taken from the d1native project, GPL-2.0-or-later).
use std::ffi::{c_char, c_int, c_void};
pub const MAX_RES: usize = 32;
#[repr(C)] #[derive(Clone, Copy, Default, Debug, PartialEq)] pub struct Ref { pub user: c_int, pub nlevels: c_int, pub offs: [u32; 3] }
#[repr(C)] #[derive(Clone, Copy, Default, Debug, PartialEq)] pub struct Res { pub binding: c_int, pub r: Ref, pub ty: u32, pub is_int: c_int }
#[repr(C)] #[derive(Clone, Copy, Default, Debug)] pub struct Flat { pub r: Ref, pub dwords: u16, pub at: u16 }
#[repr(C)] pub struct In { pub stage: c_int, pub code: *const u32, pub code_dwords: usize, pub fetch: *const u32, pub fetch_dwords: usize, pub ena: u32, pub addr: u32, pub cntl: [u32; 32],
    pub desc: Option<unsafe extern "C" fn(*mut c_void, *const Ref, c_int, *mut u32) -> c_int>, pub ctx: *mut c_void, pub image_base: c_int, pub sampler_base: c_int, pub flatten: c_int, pub col_format: u32, pub col_max: u32, pub no_kill: c_int, pub ubo: c_int, pub linear: c_int }
/// Constants through a buffer's description at a fixed offset, brought into the block: see GcnDeep in gcn_translate.h.
#[repr(C)] #[derive(Clone, Copy, Default, Debug, PartialEq)] pub struct Deep { pub v: u16, pub at: u16, pub dwords: u16, pub pad: u16, pub off: u32 }
#[repr(C)] pub struct Out { pub spirv: *mut u32, pub words: usize, pub images: [Res; MAX_RES], pub samplers: [Res; MAX_RES], pub nimages: c_int, pub nsamplers: c_int, pub outputs: u32, pub writes_depth: c_int,
    pub flat: [Flat; 96], pub nflat: c_int, pub flat_dwords: u32, pub flat_vsharp: [u16; 64], pub nflat_vsharp: c_int, pub deep: [Deep; 96], pub ndeep: c_int, pub unflat: c_int, pub unsupported: c_int, pub list: [c_char; 512], pub error: [c_char; 256] }
#[repr(C)] #[derive(Default)] pub struct Inst { pub enc: c_int, pub op: u32, pub dwords: u32, pub w0: u32, pub w1: u32, pub literal: u32, pub has_literal: c_int }
extern "C" {
    pub fn gcn_translate(i: *const In, o: *mut Out) -> c_int;
    pub fn gcn_translate_free(o: *mut Out);
    pub fn gcn_decode(c: *const u32, n: usize, o: *mut Inst) -> c_int;
    pub fn gcn_disasm(i: *const Inst, pc: u32, b: *mut c_char, n: usize) -> *mut c_char;
    pub fn gcn_rect_gs(mask: u32, n: *mut usize) -> *mut u32;
    pub fn gcn_free_words(p: *mut u32);
}
pub const SOPP: c_int = 4; pub const SOP1: c_int = 2;
/// Device addresses with their upper bits set (Intel: ffff8...)? The shaders must know, see dev_high in gcn_translate.c.
pub static HIGH: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);
/// D1_UBO: 1 the block of constants is a uniform buffer, 2 constants behind the buffers it names come along, 3 both; 0 as before.
pub fn ubo() -> c_int { static W: std::sync::OnceLock<c_int> = std::sync::OnceLock::new(); *W.get_or_init(|| crate::env("D1_UBO").and_then(|x| x.parse().ok()).unwrap_or(0) & 3) }
pub fn linear(on: bool) -> c_int { on as c_int * (1 + HIGH.load(std::sync::atomic::Ordering::Relaxed) as c_int) }
