//! Memory shared with the Xbox audio processor. Offsets into one 512 MB arena stand in for its 32-bit addresses.
//! The audio processor itself (hardware XMA decoding and mixing) is not implemented.
use super::*;
const SIZE: usize = 0x2000_0000; const PHYS: usize = 0x1000_0000;
struct Arena { base: usize, used: std::collections::BTreeMap<usize, usize> } // offset -> length
static A: std::sync::Mutex<Arena> = std::sync::Mutex::new(Arena { base: 0, used: std::collections::BTreeMap::new() });
#[no_mangle] pub unsafe extern "system" fn ApuAlloc(va: *mut P, pa: *mut u32, n: u32, align: u32) -> i32 {
    if va.is_null() || n == 0 { return 0x80070057u32 as i32 }
    let mut a = A.lock().unwrap(); if a.base == 0 { a.base = mem::low(SIZE, 0x10000, 0x3000, 4) as usize; if a.base == 0 { return 0x8007000Eu32 as i32 } }
    let al = (align.max(16) as usize).next_power_of_two(); let n = (n as usize + 15) & !15; let mut at = 0;
    for (&o, &l) in &a.used { let s = (at + al - 1) & !(al - 1); if s + n <= o { break } at = o + l; }
    let s = (at + al - 1) & !(al - 1); if s + n > SIZE { l!("ApuAlloc: arena full"); return 0x8007000Eu32 as i32 }
    a.used.insert(s, n); let p = a.base + s; std::ptr::write_bytes(p as *mut u8, 0, n); *va = p as P; if !pa.is_null() { *pa = (PHYS + s) as u32; } 0
}
#[no_mangle] pub unsafe extern "system" fn ApuFree(p: P) { let mut a = A.lock().unwrap(); let b = a.base; if !p.is_null() && a.used.remove(&(p as usize).wrapping_sub(b)).is_none() { l!("ApuFree of unknown {:#x}", p as usize); } }
#[no_mangle] pub unsafe extern "system" fn ApuMapVirtualAddress(p: P) -> u32 { let a = A.lock().unwrap(); let o = (p as usize).wrapping_sub(a.base); if a.base != 0 && o < SIZE { (PHYS + o) as u32 } else { 0 } }
#[no_mangle] pub unsafe extern "system" fn ApuIsVirtualAddressValid(p: P, _align: u32) -> i32 { let a = A.lock().unwrap(); (a.base != 0 && (p as usize).wrapping_sub(a.base) < SIZE) as i32 }

/// The console's CreateXAudio2Object(out, flags, processor, extension) in terms of desktop XAudio2Create.
pub unsafe extern "system" fn create_xaudio2(out: *mut P, flags: u32, processor: u32, ext: usize) -> i32 {
    let f = GetProcAddress(GetModuleHandleW(w("xaudio2_9.dll").as_ptr()), c"XAudio2Create".as_ptr()); if f.is_null() { return 0x80004001u32 as i32 }
    let f: unsafe extern "system" fn(*mut P, u32, u32) -> i32 = std::mem::transmute(f);
    let r = f(out, 0, 1); if r == 0 && (env("D1_NO_RENDER").is_some() || env("D1_QUIET").is_some()) { silence(*out); } if r == 0 && env("D1_WAV").is_some() { record(*out); } l!("XAudio2 created (console flags {flags:#x} processor {processor:#x} ext {ext:#x}) = {r:#x}"); r
}
/// Copies nobody looks at are not heard either: their master voice is created at volume 0. IXAudio2 entry 7 is CreateMasteringVoice, a voice's entry 12 SetVolume.
static MASTER: AtomicUsize = AtomicUsize::new(0);
type Mastering = unsafe extern "system" fn(P, *mut P, u32, u32, u32, usize, usize, i32) -> i32;
unsafe extern "system" fn master(x: P, o: *mut P, a: u32, b: u32, c: u32, d: usize, e: usize, f: i32) -> i32 {
    if cheap::on("mixer") { l!("AUDIO no device (D1_CHEAP mixer)"); if !o.is_null() { *o = std::ptr::null_mut(); } return 0x8007_0490u32 as i32 }      // ERROR_NOT_FOUND, as on a PC without any
    let real: Mastering = std::mem::transmute(MASTER.load(Relaxed)); let r = real(x, o, a, b, c, d, e, f);
    if r == 0 { let v = *o; let set: unsafe extern "system" fn(P, f32, u32) -> i32 = std::mem::transmute(*(*(v as *const *const usize)).add(12)); l!("AUDIO silent: {:#x}", set(v, 0.0, 0)); } r
}
unsafe fn silence(x: P) {
    let at = (*(x as *const *mut usize)).add(7); if *at == master as *const () as usize { return } MASTER.store(*at, Relaxed); let mut old = 0;
    if VirtualProtect(at as P, 8, 4, &mut old) != 0 { *at = master as *const () as usize; VirtualProtect(at as P, 8, old, &mut old); }
}
/// D1_WAV=FILE: what the game hands to its source voices, as it is (tools/hear.py), also from a silent copy. FILE.N for the Nth voice; the log has the format and when it began.
static SOURCE: AtomicUsize = AtomicUsize::new(0); static SUBMIT: AtomicUsize = AtomicUsize::new(0); static VOICES: std::sync::Mutex<Vec<(usize, std::fs::File)>> = std::sync::Mutex::new(Vec::new());
unsafe extern "system" fn source(x: P, o: *mut P, fmt: *const u16, a: u32, b: f32, c: usize, d: usize, e: usize) -> i32 {
    let real: unsafe extern "system" fn(P, *mut P, *const u16, u32, f32, usize, usize, usize) -> i32 = std::mem::transmute(SOURCE.load(Relaxed)); let r = real(x, o, fmt, a, b, c, d, e); if r != 0 { return r }
    let mut v = VOICES.lock().unwrap(); let n = v.len(); let f = std::slice::from_raw_parts(fmt, 9); l!("AUDIO voice {n}: format {:#x}, {} channels, {} Hz, {} bits", f[0], f[1], f[2] as u32 | (f[3] as u32) << 16, f[7]);
    if n < 40 { if let Ok(h) = std::fs::File::create(format!("{}.{}.{n}", env("D1_WAV").unwrap_or_default(), env("D1_ME").unwrap_or_default())) { v.push((*o as usize, h)); let at = (*(*o as *const *mut usize)).add(21); if *at != submit as *const () as usize { SUBMIT.store(*at, Relaxed); let mut old = 0; if VirtualProtect(at as P, 8, 4, &mut old) != 0 { *at = submit as *const () as usize; VirtualProtect(at as P, 8, old, &mut old); } } } } r
}
unsafe extern "system" fn submit(v: P, b: *const u8, w: usize) -> i32 {
    use std::io::Write; { let mut l = VOICES.lock().unwrap(); if let Some((i, x)) = l.iter_mut().enumerate().find(|x| x.1.0 == v as usize) { let (n, p) = (*(b.add(4) as *const u32) as usize, *(b.add(8) as *const *const u8)); static BEGUN: AtomicUsize = AtomicUsize::new(0); if i < 40 && BEGUN.fetch_or(1 << i, Relaxed) >> i & 1 == 0 { l!("AUDIO voice {i} begins, {n} bytes at a time"); } if !p.is_null() { let _ = x.1.write_all(std::slice::from_raw_parts(p, n)); } } }
    let real: unsafe extern "system" fn(P, *const u8, usize) -> i32 = std::mem::transmute(SUBMIT.load(Relaxed)); real(v, b, w)
}
unsafe fn record(x: P) { let at = (*(x as *const *mut usize)).add(5); if *at == source as *const () as usize { return } SOURCE.store(*at, Relaxed); let mut old = 0; if VirtualProtect(at as P, 8, 4, &mut old) != 0 { *at = source as *const () as usize; VirtualProtect(at as P, 8, old, &mut old); } }
static SHAPE: AtomicUsize = AtomicUsize::new(0);
/// ACP_SHAPE_CONTEXTS, from acphal.dll+0x1fe8: six counts, six pointers at +0x18, six 32-bit chip addresses at +0x48.
/// The PCM contexts directly follow the XMA ones. Sizes per entry: 32, 160, 32, 16, 64, 32 bytes.
#[no_mangle] pub unsafe extern "system" fn AcpHalAllocateShapeContexts(s: usize) -> i32 {
    if SHAPE.load(Relaxed) != 0 { return 0x8AC80001u32 as i32 }
    let n: [u32; 6] = *(s as *const [u32; 6]);
    if n[4] > 0x200 || n[5] > 0xe00 || n[..4].iter().any(|&c| c > 0x1000) || ((n[0] != 0 || n[5] != 0) && n[0] != n[4] + n[5]) { return 0x80070057u32 as i32 }
    let sizes = [n[0] * 32, n[1] * 160, n[2] * 32, n[3] * 16, n[4] * 64 + n[5] * 32]; let (mut v, mut p) = ([0usize; 6], [0u32; 6]);
    for i in 0..5 { if sizes[i] > 0 { let mut a: P = std::ptr::null_mut(); let r = ApuAlloc(&mut a, &mut p[i], sizes[i], 64); if r < 0 { return r } v[i] = a as usize; } }
    if n[5] != 0 { v[5] = v[4] + n[4] as usize * 64; p[5] = p[4] + n[4] * 64; } if n[4] == 0 { v[4] = 0; p[4] = 0; }
    *((s + 0x18) as *mut [usize; 6]) = v; *((s + 0x48) as *mut [u32; 6]) = p; SHAPE.store(s, Relaxed);
    l!("AcpHalAllocateShapeContexts counts {n:?}"); 0
}
#[no_mangle] pub unsafe extern "system" fn AcpHalReleaseShapeContexts() -> i32 {
    let s = SHAPE.swap(0, Relaxed); if s == 0 { return 0x8AC80002u32 as i32 }
    let v = *((s + 0x18) as *const [usize; 6]); for i in 0..4 { ApuFree(v[i] as P); } ApuFree(if v[4] != 0 { v[4] } else { v[5] } as P); 0
}
// IAcpHal: 0 Connect(commands, messages), 1 Disconnect, 2 SubmitCommand(type, id, frame, data, size), 3 PopMessage(out).
// Commands are accepted but NOT performed: there is no decoder yet, so compressed sound stays silent.
static CMDS: [AtomicU32; 32] = [const { AtomicU32::new(0) }; 32];
unsafe extern "system" fn h_connect(_: P, c: u32, m: u32) -> i32 { l!("AUDIO CHIP connect commands={c} messages={m}"); 0 }
unsafe extern "system" fn h_disconnect(_: P) -> i32 { l!("AUDIO CHIP disconnect"); 0 }
unsafe extern "system" fn h_submit(_: P, ty: u32, id: usize, frame: u32, data: usize, size: u32) -> i32 {
    let k = CMDS[ty as usize & 31].fetch_add(1, Relaxed); if k < 2 { l!("AUDIO CHIP command NOT PERFORMED type={ty} id={id:#x} frame={frame:#x} data={data:#x} size={size:#x}"); } 0
}
unsafe extern "system" fn h_pop(_: P, _out: usize) -> i32 { 0 }
unsafe extern "system" fn h_other<const N: usize>(_: P, a: usize, b: usize, c: usize) -> i32 { l!("NOT IMPLEMENTED IAcpHal slot {N} ({a:#x}, {b:#x}, {c:#x})"); E_NOTIMPL }
#[no_mangle] pub unsafe extern "system" fn AcpHalCreate(o: *mut P) -> i32 {
    static V: std::sync::OnceLock<[usize; 10]> = std::sync::OnceLock::new();
    let v = V.get_or_init(|| [h_connect as *const () as usize, h_disconnect as *const () as usize, h_submit as *const () as usize, h_pop as *const () as usize, h_other::<4> as *const () as usize, h_other::<5> as *const () as usize, h_other::<6> as *const () as usize, h_other::<7> as *const () as usize, h_other::<8> as *const () as usize, h_other::<9> as *const () as usize]);
    *o = Box::into_raw(Box::new(v.as_ptr())) as P; 0
}
