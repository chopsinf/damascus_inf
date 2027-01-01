//! A genuine WinRT IBuffer (with IBufferByteAccess), readable by Windows' own DataReader.
use super::*;
#[repr(C)] struct Buf { vt: *const [usize; 9], ba: *const [usize; 4], refs: AtomicU32, data: Vec<u8> }
const IUNK: u128 = 0x46000000_000000C0_00000000_00000000;
fn guid(a: u32, b: u16, c: u16, d: [u8; 8]) -> u128 { let mut v = [0u8; 16]; v[..4].copy_from_slice(&a.to_le_bytes()); v[4..6].copy_from_slice(&b.to_le_bytes()); v[6..8].copy_from_slice(&c.to_le_bytes()); v[8..].copy_from_slice(&d); u128::from_le_bytes(v) }
pub unsafe fn make(data: &[u8]) -> P {
    static T: std::sync::OnceLock<([usize; 9], [usize; 4])> = std::sync::OnceLock::new();
    let t = T.get_or_init(|| ([qi as *const () as usize, add as *const () as usize, rel as *const () as usize, iids as *const () as usize, name as *const () as usize, trust as *const () as usize, cap as *const () as usize, len as *const () as usize, put as *const () as usize],
        [qi2 as *const () as usize, add2 as *const () as usize, rel2 as *const () as usize, bytes as *const () as usize]));
    Box::into_raw(Box::new(Buf { vt: &t.0, ba: &t.1, refs: AtomicU32::new(1), data: data.to_vec() })) as P
}
unsafe extern "system" fn qi(t: *mut Buf, g: *const u128, o: *mut P) -> i32 {
    let q = g.read_unaligned();
    let ibuffer = guid(0x905a0fe0, 0xbc53, 0x11df, [0x8c, 0x49, 0, 0x1e, 0x4f, 0xc6, 0x86, 0xda]); let access = guid(0x905a0fef, 0xbc53, 0x11df, [0x8c, 0x49, 0, 0x1e, 0x4f, 0xc6, 0x86, 0xda]);
    let insp = guid(0xaf86e2e0, 0xb12d, 0x4c6a, [0x9c, 0x5a, 0xd7, 0xaa, 0x65, 0x10, 0x1e, 0x90]); let agile = guid(0x94ea2b94, 0xe9cc, 0x49e0, [0xc0, 0xff, 0xee, 0x64, 0xca, 0x8f, 0x5b, 0x90]);
    *o = if q == access { &mut (*t).ba as *mut _ as P } else if [IUNK, ibuffer, insp, agile].contains(&q) { t as P } else { std::ptr::null_mut() };
    if (*o).is_null() { return 0x80004002u32 as i32 } (*t).refs.fetch_add(1, Relaxed); 0
}
unsafe extern "system" fn add(t: *mut Buf) -> u32 { (*t).refs.fetch_add(1, Relaxed) + 1 }
unsafe extern "system" fn rel(t: *mut Buf) -> u32 { let n = (*t).refs.fetch_sub(1, std::sync::atomic::Ordering::AcqRel) - 1; if n == 0 { drop(Box::from_raw(t)) } n }
unsafe extern "system" fn iids(_: *mut Buf, n: *mut u32, o: *mut P) -> i32 { *n = 0; *o = std::ptr::null_mut(); 0 }
unsafe extern "system" fn name(_: *mut Buf, o: *mut P) -> i32 { *o = std::ptr::null_mut(); 0 }
unsafe extern "system" fn trust(_: *mut Buf, o: *mut u32) -> i32 { *o = 0; 0 }
unsafe extern "system" fn cap(t: *mut Buf, o: *mut u32) -> i32 { *o = (*t).data.len() as u32; 0 }
unsafe extern "system" fn len(t: *mut Buf, o: *mut u32) -> i32 { *o = (*t).data.len() as u32; 0 }
unsafe extern "system" fn put(t: *mut Buf, n: u32) -> i32 { if n as usize == (*t).data.len() { 0 } else { 0x80070057u32 as i32 } }
unsafe fn outer(t: P) -> *mut Buf { (t as usize - std::mem::offset_of!(Buf, ba)) as *mut Buf }
unsafe extern "system" fn qi2(t: P, g: *const u128, o: *mut P) -> i32 { qi(outer(t), g, o) }
unsafe extern "system" fn add2(t: P) -> u32 { add(outer(t)) }
unsafe extern "system" fn rel2(t: P) -> u32 { rel(outer(t)) }
unsafe extern "system" fn bytes(t: P, o: *mut *mut u8) -> i32 { *o = (*outer(t)).data.as_mut_ptr(); 0 }
/// Random identity made once and kept in the game's sandbox; nothing from this PC goes into it.
pub fn console_id() -> Vec<u8> {
    let p = format!("{}\\console_id.bin", env("D1_USER").unwrap_or_default());
    let old = pages::tried(200, || std::fs::read(&p)); let keep = old.is_ok() || pages::gone(&old); if let Ok(v) = old { if v.len() == 64 { return v } }      // refused for a second: one for this time only, the file stays
    use std::hash::{BuildHasher, Hasher}; let mut v = Vec::new(); while v.len() < 64 { v.extend(std::collections::hash_map::RandomState::new().build_hasher().finish().to_le_bytes()); }
    if keep { let _ = std::fs::write(&p, &v); } v
}
// ---- Windows.Storage.Streams.DataReader where there is none (Wine 11.23): just what exe+0x25f2b0 does with it. FromBuffer (6) of the factory; of the reader how many bytes are left (6) and ReadBytes (14).
#[repr(C)] struct Reader { vt: *const [usize; 32], refs: AtomicU32, data: Vec<u8>, at: AtomicUsize }
unsafe extern "system" fn rqi(t: *mut Reader, _: *const u128, o: *mut P) -> i32 { radd(t); *o = t as P; 0 }
unsafe extern "system" fn radd(t: *mut Reader) -> u32 { (*t).refs.fetch_add(1, Relaxed) + 1 }
unsafe extern "system" fn rrel(t: *mut Reader) -> u32 { let n = (*t).refs.fetch_sub(1, std::sync::atomic::Ordering::AcqRel) - 1; if n == 0 { drop(Box::from_raw(t)) } n }
unsafe extern "system" fn rno(_: P) -> i32 { l!("NOT IMPLEMENTED DataReader"); E_NOTIMPL }
unsafe extern "system" fn left(t: *mut Reader, o: *mut u32) -> i32 { let t = &*t; *o = (t.data.len() - t.at.load(Relaxed)) as u32; 0 }
unsafe extern "system" fn read(t: *mut Reader, n: u32, o: *mut u8) -> i32 { let t = &*t; let (a, n) = (t.at.load(Relaxed), n as usize); if n > t.data.len() - a { return 0x8000000Bu32 as i32 } std::ptr::copy_nonoverlapping(t.data.as_ptr().add(a), o, n); t.at.store(a + n, Relaxed); 0 }
unsafe extern "system" fn from(_: *mut Reader, b: P, o: *mut P) -> i32 {
    if b.is_null() || o.is_null() { return 0x80004003u32 as i32 } let access = guid(0x905a0fef, 0xbc53, 0x11df, [0x8c, 0x49, 0, 0x1e, 0x4f, 0xc6, 0x86, 0xda]); let mut n = 0u32; let mut a: P = std::ptr::null_mut(); let mut p: *mut u8 = std::ptr::null_mut();
    let f: unsafe extern "system" fn(P, *mut u32) -> i32 = std::mem::transmute(vt(b, 7)); let r = f(b, &mut n); if r < 0 { return r } let f: unsafe extern "system" fn(P, *const u128, *mut P) -> i32 = std::mem::transmute(vt(b, 0)); let r = f(b, &access, &mut a); if r < 0 { return r }
    let f: unsafe extern "system" fn(P, *mut *mut u8) -> i32 = std::mem::transmute(vt(a, 3)); let r = f(a, &mut p); if r >= 0 { *o = reads(std::slice::from_raw_parts(p, n as usize).to_vec(), false); } let f: unsafe extern "system" fn(P) -> u32 = std::mem::transmute(vt(a, 2)); f(a); r
}
fn reads(data: Vec<u8>, factory: bool) -> P {
    static T: std::sync::OnceLock<[[usize; 32]; 2]> = std::sync::OnceLock::new(); let t = T.get_or_init(|| { let mut v = [rno as *const () as usize; 32]; v[..6].copy_from_slice(&[rqi as *const () as usize, radd as *const () as usize, rrel as *const () as usize, iids as *const () as usize, name as *const () as usize, trust as *const () as usize]);
        let mut f = v; f[6] = from as *const () as usize; v[6] = left as *const () as usize; v[14] = read as *const () as usize; [v, f] });
    Box::into_raw(Box::new(Reader { vt: &t[factory as usize], refs: AtomicU32::new(1), data, at: AtomicUsize::new(0) })) as P
}
pub fn reader() -> P { reads(vec![], true) }
#[cfg(test)] mod tests { use super::*;
    #[test] fn reads_a_buffer_as_the_game_does() { unsafe {
        let (f, b) = (reader(), make(&[7u8; 64])); let mut r: P = std::ptr::null_mut(); let g: unsafe extern "system" fn(P, P, *mut P) -> i32 = std::mem::transmute(vt(f, 6)); assert_eq!(g(f, b, &mut r), 0);
        let mut n = 0u32; let l: unsafe extern "system" fn(P, *mut u32) -> i32 = std::mem::transmute(vt(r, 6)); assert_eq!((l(r, &mut n), n), (0, 64)); let mut o = [0u8; 65]; let q: unsafe extern "system" fn(P, u32, *mut u8) -> i32 = std::mem::transmute(vt(r, 14)); assert_eq!(q(r, 64, o.as_mut_ptr()), 0); assert!(o[63] == 7 && o[64] == 0);
        assert!(q(r, 1, o.as_mut_ptr()) < 0); let e: unsafe extern "system" fn(P) -> u32 = std::mem::transmute(vt(r, 2)); assert_eq!(e(r), 0); let e: unsafe extern "system" fn(P) -> u32 = std::mem::transmute(vt(b, 2)); assert_eq!(e(b), 0);
    } }
}
