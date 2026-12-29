// SPDX-License-Identifier: GPL-2.0-or-later
//! What differs where Windows is not Windows: test players on a Mac, through Wine and Rosetta 2 (mac/game.md, 28 Dec 2026). On a PC with Windows nothing here changes anything, but for a processor without F16C.
use super::*;
#[path = "seal.rs"] mod seal; #[path = "waits.rs"] mod waits; pub use waits::driver;
/// Wine says its version in ntdll. None: real Windows.
fn wine() -> Option<String> { unsafe { let f = GetProcAddress(GetModuleHandleW(w("ntdll.dll").as_ptr()), c"wine_get_version".as_ptr()); if f.is_null() { return None } let f: unsafe extern "system" fn() -> *const c_char = std::mem::transmute(f); Some(cs(f())) } }
unsafe fn put(rva: usize, was: &[u8], new: &[u8]) -> bool {
    let a = GetModuleHandleW(std::ptr::null()) as usize + rva; if std::slice::from_raw_parts(a as *const u8, was.len()) != was { l!("FOREIGN: other code at {rva:x}, left alone"); return false }
    let mut o = 0; if VirtualProtect(a as P, new.len(), 0x40, &mut o) == 0 { return false } std::ptr::copy_nonoverlapping(new.as_ptr(), a as *mut u8, new.len()); VirtualProtect(a as P, new.len(), o, &mut o); mouse::fresh(a, new.len()); true
}
/// exe+0x8bb9a0 unpacks three numbers of a picture format and stores them as four half floats, with the only two F16C instructions of the game (exe+0x8bba42, +0x8bba57: one for an even place on the stack, one for any).
/// Its end from exe+0x8bba39 on: lea rcx, [rsp+20h]; mov rdx, rbx; mov rax, halves; call rax; movaps xmm6, [rsp+30h]; add rsp, 40h; pop rbx; ret. The caller uses nothing that came back in a register.
const END: [u8; 54] = [0x48, 0x8d, 0x44, 0x24, 0x20, 0xa8, 0x0f, 0x75, 0x15, 0xc4, 0xe3, 0x79, 0x1d, 0xf0, 0, 0x66, 0x0f, 0xd6, 0x03, 0x0f, 0x28, 0x74, 0x24, 0x30, 0x48, 0x83, 0xc4, 0x40, 0x5b, 0xc3,
    0xc4, 0xe3, 0x79, 0x1d, 0xf1, 0, 0x0f, 0x10, 0xc6, 0x0f, 0x28, 0x74, 0x24, 0x30, 0x66, 0x0f, 0xd6, 0x0b, 0x48, 0x83, 0xc4, 0x40, 0x5b, 0xc3];
fn ending(f: usize) -> Vec<u8> { let mut n = vec![0x48, 0x8d, 0x4c, 0x24, 0x20, 0x48, 0x89, 0xda, 0x48, 0xb8]; n.extend(f.to_le_bytes()); n.extend([0xff, 0xd0, 0x0f, 0x28, 0x74, 0x24, 0x30, 0x48, 0x83, 0xc4, 0x40, 0x5b, 0xc3]); n }
unsafe extern "system" fn halves(from: *const [f32; 4], to: *mut [u16; 4]) { let v = (*from).map(half); to.write_unaligned(v); }
/// As vcvtps2ph with 0 does it: to the nearest, a tie to the even one.
pub fn half(x: f32) -> u16 {
    let b = x.to_bits(); let s = (b >> 16 & 0x8000) as u16; let m = b & 0x7fff_ffff;
    if m > 0x7f80_0000 { return s | 0x7e00 | (m >> 13 & 0x3ff) as u16 }      // not a number: stays one, made a quiet one
    if m >= 0x4780_0000 { return s | 0x7c00 }                                // 65536 and more
    let (v, cut) = if m >= 0x3880_0000 { (m - 0x3800_0000, 13) } else { let e = m >> 23; if e < 102 { return s } ((m & 0x7f_ffff) | 0x80_0000, 126 - e) };      // below 2^-14 the steps no longer get finer; below 2^-25 there is nothing left
    let (h, rest, mid) = (v >> cut, v & ((1 << cut) - 1), 1u32 << (cut - 1)); s | (h + (rest > mid || rest == mid && h & 1 == 1) as u32) as u16
}
/// exe+0x2ae5e0 (is there a network?, is it a wireless one?) asks Windows for the network adapter; Wine 11.23 has a connection but says "not implemented" to that, and the game takes it for an error that ends it. Yes, and no:
/// mov byte [rcx], 1; mov byte [rdx], 0; ret. All its traffic stays on this computer anyway.
const NETWORK: [u8; 12] = [0x40, 0x55, 0x56, 0x57, 0x41, 0x56, 0x41, 0x57, 0x48, 0x83, 0xec, 0x40];
/// Windows writes the time from within the program, Wine asks its Unix side to: that side cannot make memory real that was only set aside (mem.rs LAZY) and would leave it unwritten without a word. So it gets a place of ours.
static CLOCK: AtomicUsize = AtomicUsize::new(0);
unsafe extern "system" fn clock(to: *mut i64) -> i32 { let f: unsafe extern "system" fn(*mut i64) -> i32 = std::mem::transmute(CLOCK.load(Relaxed)); let mut t = 0; let r = f(&mut t); *to = t; r }
pub unsafe fn install() {
    let f16c = std::arch::is_x86_feature_detected!("f16c") && env("D1_F16C").is_none_or(|x| x != "0"); if !f16c { l!("FOREIGN: no F16C here, half floats are worked out: {}", put(0x8bba39, &END, &ending(halves as *const () as usize))); }
    let v = wine(); waits::install(v.is_some()); let Some(v) = v else { return }; l!("FOREIGN: Wine {v}; network {}", put(0x2ae5e0, &NETWORK, &[0xc6, 0x01, 1, 0xc6, 0x02, 0, 0xc3])); l!("FOREIGN: messages sealed by us: {}", seal::install()); if mem::sparing() { hooks::hook_one("kernelx.dll", c"QueryPerformanceCounter", clock as *const () as usize, &CLOCK); }
}
#[cfg(test)] mod tests { use super::*;
    #[target_feature(enable = "f16c")] unsafe fn chip(x: f32) -> u16 { use std::arch::x86_64::*; _mm_extract_epi16(_mm_cvtps_ph(_mm_set_ss(x), 0), 0) as u16 }
    #[test] fn halves_as_the_chip_makes_them() {
        assert_eq!([0.0, 1.0, -2.0, 65504.0, 65520.0, 6.0e-8, 2047.0].map(half), [0, 0x3c00, 0xc000, 0x7bff, 0x7c00, 1, 0x67ff]); if !is_x86_feature_detected!("f16c") { return }
        let mut b = 0u32; loop { let x = f32::from_bits(b); assert_eq!(half(x), unsafe { chip(x) }, "{b:#x}"); let (n, o) = b.overflowing_add(251); if o { break } b = n; }
        for i in 0..0x1_0000u32 { for d in [0x0fff, 0x1000, 0x1001, 0] { let b = i << 13 | d; assert_eq!(half(f32::from_bits(b)), unsafe { chip(f32::from_bits(b)) }, "{b:#x}"); let b = b ^ 0x8000_0000; assert_eq!(half(f32::from_bits(b)), unsafe { chip(f32::from_bits(b)) }, "{b:#x}"); } }
    }
    /// The new end of the function, run as it stands behind a beginning like the game's.
    #[test] fn the_patch_runs() { unsafe {
        assert!(ending(0).len() <= END.len()); let c = VirtualAlloc(std::ptr::null_mut(), 0x1000, 0x3000, 0x40) as *mut u8;      // push rbx; sub rsp, 40h; movaps [rsp+30h], xmm6; mov rbx, rdx; movups xmm0, [rcx]; movaps [rsp+20h], xmm0; movaps xmm6, xmm0
        let mut b = vec![0x40u8, 0x53, 0x48, 0x83, 0xec, 0x40, 0x0f, 0x29, 0x74, 0x24, 0x30, 0x48, 0x89, 0xd3, 0x0f, 0x10, 0x01, 0x0f, 0x29, 0x44, 0x24, 0x20, 0x0f, 0x28, 0xf0]; b.extend(ending(halves as *const () as usize)); std::ptr::copy_nonoverlapping(b.as_ptr(), c, b.len());
        let f: unsafe extern "system" fn(*const [f32; 4], *mut [u16; 4]) = std::mem::transmute(c); let mut o = [9u16; 6]; f(&[1.0, 0.5, -3.0, 2047.0], o.as_mut_ptr().add(1) as *mut [u16; 4]); assert_eq!(o, [9, 0x3c00, 0x3800, 0xc200, 0x67ff, 9]);
    } }
}
