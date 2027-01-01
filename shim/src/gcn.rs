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
    fn gcn_layout(n: *mut u32) -> *const u32;
}
/// The structures shared with the C half, in the order of gcn_layout in gcn_translate.c: name, size, and where each field begins.
struct Kind { name: &'static str, size: usize, at: &'static [(&'static str, usize)] }
use std::mem::{offset_of, size_of};
const LAYOUT: &[Kind] = &[
    Kind { name: "GcnShaderIn", size: size_of::<In>(), at: &[("stage", offset_of!(In, stage)), ("code", offset_of!(In, code)), ("code_dwords", offset_of!(In, code_dwords)), ("fetch", offset_of!(In, fetch)), ("fetch_dwords", offset_of!(In, fetch_dwords)), ("ps_input_ena", offset_of!(In, ena)), ("ps_input_addr", offset_of!(In, addr)), ("ps_input_cntl", offset_of!(In, cntl)), ("desc", offset_of!(In, desc)), ("desc_ctx", offset_of!(In, ctx)), ("image_binding_base", offset_of!(In, image_base)), ("sampler_binding_base", offset_of!(In, sampler_base)), ("flatten", offset_of!(In, flatten)), ("ps_col_format", offset_of!(In, col_format)), ("ps_col_max", offset_of!(In, col_max)), ("no_kill", offset_of!(In, no_kill)), ("ubo", offset_of!(In, ubo)), ("linear", offset_of!(In, linear))] },
    Kind { name: "GcnShaderOut", size: size_of::<Out>(), at: &[("spirv", offset_of!(Out, spirv)), ("spirv_words", offset_of!(Out, words)), ("images", offset_of!(Out, images)), ("samplers", offset_of!(Out, samplers)), ("nimages", offset_of!(Out, nimages)), ("nsamplers", offset_of!(Out, nsamplers)), ("outputs", offset_of!(Out, outputs)), ("writes_depth", offset_of!(Out, writes_depth)), ("flat", offset_of!(Out, flat)), ("nflat", offset_of!(Out, nflat)), ("flat_dwords", offset_of!(Out, flat_dwords)), ("flat_vsharp", offset_of!(Out, flat_vsharp)), ("nflat_vsharp", offset_of!(Out, nflat_vsharp)), ("deep", offset_of!(Out, deep)), ("ndeep", offset_of!(Out, ndeep)), ("unflat_loads", offset_of!(Out, unflat)), ("unsupported", offset_of!(Out, unsupported)), ("unsupported_list", offset_of!(Out, list)), ("error", offset_of!(Out, error))] },
    Kind { name: "GcnRef", size: size_of::<Ref>(), at: &[("user", offset_of!(Ref, user)), ("nlevels", offset_of!(Ref, nlevels)), ("offs", offset_of!(Ref, offs))] },
    Kind { name: "GcnResource", size: size_of::<Res>(), at: &[("binding", offset_of!(Res, binding)), ("ref", offset_of!(Res, r)), ("type", offset_of!(Res, ty)), ("is_int", offset_of!(Res, is_int))] },
    Kind { name: "GcnFlat", size: size_of::<Flat>(), at: &[("ref", offset_of!(Flat, r)), ("dwords", offset_of!(Flat, dwords)), ("at", offset_of!(Flat, at))] },
    Kind { name: "GcnDeep", size: size_of::<Deep>(), at: &[("v", offset_of!(Deep, v)), ("at", offset_of!(Deep, at)), ("dwords", offset_of!(Deep, dwords)), ("pad", offset_of!(Deep, pad)), ("off", offset_of!(Deep, off))] },
    Kind { name: "GcnInst", size: size_of::<Inst>(), at: &[("enc", offset_of!(Inst, enc)), ("op", offset_of!(Inst, op)), ("dwords", offset_of!(Inst, dwords)), ("w0", offset_of!(Inst, w0)), ("w1", offset_of!(Inst, w1)), ("literal", offset_of!(Inst, literal)), ("has_literal", offset_of!(Inst, has_literal))] },
];
/// Were both halves made from the same description? On 1 Jan 2027 a DLL had C objects a week older than its Rust: the shaders came out wrong and one copy took 11 GB instead of 6. -> what does not fit.
fn fits(c: &[u32]) -> Result<(), String> {
    let mut i = 0; let mut next = || { i += 1; c.get(i - 1).map(|x| *x as usize) }; for k in LAYOUT { let s = next(); if s != Some(k.size) { return Err(format!("{} has {} bytes in the C half and {} in the Rust half", k.name, s.map_or("no".into(), |s| s.to_string()), k.size)) }
        for (f, a) in k.at { let s = next(); if s != Some(*a) { return Err(format!("{}.{f} stands at {} in the C half and at {a} in the Rust half", k.name, s.map_or("no place".into(), |s| s.to_string()))) } } }
    if next().is_some() { Err("the C half knows more fields than the Rust half".into()) } else { Ok(()) }
}
fn theirs() -> &'static [u32] { unsafe { let mut n = 0; let p = gcn_layout(&mut n); std::slice::from_raw_parts(p, n as usize) } }
/// Number the program ends with then (tools/ready.py CODES has the words, the launcher shows them in its window: a window from in here would wait inside DllMain, and on a bot's PC for ever).
pub const CODE: u32 = 0xD1D1_0003;
/// First thing of all, before the game's own code runs.
pub fn check() {
    use crate::log; let Err(e) = fits(theirs()) else { return }; extern "system" { fn TerminateProcess(p: *mut c_void, c: u32) -> i32; fn GetCurrentProcess() -> *mut c_void; }
    l!("WRONG BUILD: the two halves of d1shim.dll do not belong together, so the game does not start: {e}. Build again with tools/build.py, never with cargo alone and old objects in shim/target/gcn"); crate::logbook::flush(); unsafe { TerminateProcess(GetCurrentProcess(), CODE); } loop { std::thread::sleep(std::time::Duration::from_secs(1)) }
}
#[test] fn both_halves_belong_together() {
    let t = theirs(); assert_eq!(fits(t), Ok(())); for i in 0..t.len() { let mut v = t.to_vec(); v[i] += 4; assert!(fits(&v).is_err()); let mut v = t.to_vec(); v.remove(i); assert!(fits(&v).is_err(), "field {i} missing"); } assert!(fits(&[t, &[0]].concat()).is_err()); assert!(fits(&[]).is_err());
    let mut v = t.to_vec(); let i = 1 + LAYOUT[0].at.iter().position(|f| f.0 == "linear").unwrap(); v[i] -= 4; assert!(fits(&v).unwrap_err().starts_with("GcnShaderIn.linear stands at"));
}
pub const SOPP: c_int = 4; pub const SOP1: c_int = 2;
/// Device addresses with their upper bits set (Intel: ffff8...)? The shaders must know, see dev_high in gcn_translate.c.
pub static HIGH: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);
/// D1_UBO: 1 the block of constants is a uniform buffer, 2 constants behind the buffers it names come along, 3 both; 0 as before.
pub fn ubo() -> c_int { static W: std::sync::OnceLock<c_int> = std::sync::OnceLock::new(); *W.get_or_init(|| crate::env("D1_UBO").and_then(|x| x.parse().ok()).unwrap_or(3) & 3) }
/// The way new programs are made just now: `ubo 0..3` on the live link, to look at one scene both ways. Programs of both ways lie beside each other. What the start did not prepare (uniform buffers) cannot be switched on.
static WANT: std::sync::atomic::AtomicI32 = std::sync::atomic::AtomicI32::new(-1); static NOW: std::sync::atomic::AtomicI32 = std::sync::atomic::AtomicI32::new(-1);
/// Only between two pictures, by the drawing thread: a program's key and its translation have to agree.
pub fn turn() { NOW.store(WANT.load(std::sync::atomic::Ordering::Relaxed), std::sync::atomic::Ordering::Relaxed); }
pub fn way() -> c_int { let n = NOW.load(std::sync::atomic::Ordering::Relaxed); if n < 0 { ubo() } else { n } }
pub fn switch(n: c_int) -> c_int { let n = allowed(n, ubo()); WANT.store(n, std::sync::atomic::Ordering::Relaxed); n }
fn allowed(n: c_int, start: c_int) -> c_int { n & 2 | n & start & 1 }
#[test] fn uniform_buffers_only_when_prepared() { assert_eq!([allowed(3, 3), allowed(0, 3), allowed(3, 0), allowed(1, 2), allowed(7, 1)], [3, 0, 2, 0, 3]); }
pub fn linear(on: bool) -> c_int { on as c_int * (1 + HIGH.load(std::sync::atomic::Ordering::Relaxed) as c_int) }
