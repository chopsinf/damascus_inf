// SPDX-License-Identifier: GPL-2.0-or-later
//! WinRT asynchronous operations that have already finished. IAsyncOperation: 6 put_Completed, 7 get_Completed, 8 GetResults; IAsyncInfo: 6 Id, 7 Status, 8 ErrorCode, 9 Cancel, 10 Close.
use super::*;
#[derive(Clone)] pub enum Val { None, U32(u32), Obj(String), Text(String), Ptr(usize) }
#[repr(C)] struct Op { vt: *const [usize; 11], info: *const [usize; 11], refs: AtomicU32, val: Val, err: i32, handler: AtomicUsize }
const INFO: u128 = 0x46000000_000000C0_00000000_00000036; const IUNKNOWN: u128 = 0x46000000_000000C0_00000000_00000000;
unsafe extern "system" fn qi(t: *mut Op, g: *const u128, o: *mut P) -> i32 { let g = g.read_unaligned(); add(t); *o = if g == INFO { &mut (*t).info as *mut _ as P } else { let _ = IUNKNOWN; t as P }; 0 }
unsafe extern "system" fn add(t: *mut Op) -> u32 { (*t).refs.fetch_add(1, Relaxed) + 1 }
unsafe extern "system" fn rel(t: *mut Op) -> u32 { let n = (*t).refs.fetch_sub(1, std::sync::atomic::Ordering::AcqRel) - 1; if n == 0 { drop(Box::from_raw(t)); } n }
unsafe extern "system" fn nothing(_: P, a: *mut usize, _b: P) -> i32 { if !a.is_null() { *a = 0; } 0 }
unsafe extern "system" fn iids(_: P, n: *mut u32, o: *mut P) -> i32 { *n = 0; *o = std::ptr::null_mut(); 0 }
unsafe extern "system" fn put(t: *mut Op, h: P) -> i32 {
    if h.is_null() { return 0 } let f: unsafe extern "system" fn(P) -> u32 = std::mem::transmute(vt(h, 1)); f(h); (*t).handler.store(h as usize, Relaxed); add(t);
    // Tell the listener from another thread, as the real system does.
    let (t, h) = (t as usize, h as usize); std::thread::spawn(move || { let i: unsafe extern "system" fn(P, P, i32) -> i32 = std::mem::transmute(vt(h as P, 3)); let r = i(h as P, t as P, if (*(t as *mut Op)).err < 0 { 3 } else { 1 }); if r < 0 { l!("ASYNC listener returned {r:#x}"); }
        let f: unsafe extern "system" fn(P) -> u32 = std::mem::transmute(vt(h as P, 2)); f(h as P); rel(t as *mut Op); }); 0
}
unsafe extern "system" fn get(t: *mut Op, o: *mut usize) -> i32 {
    if (*t).err < 0 { return (*t).err } match &(*t).val { Val::None => {} Val::U32(v) => *(o as *mut u32) = *v, Val::Obj(n) => *o = probe(n) as usize, Val::Text(s) => *o = user::hstring(s) as usize, Val::Ptr(p) => *o = *p } 0
}
unsafe fn outer(t: P) -> *mut Op { (t as usize - std::mem::offset_of!(Op, info)) as *mut Op }
unsafe extern "system" fn qi2(t: P, g: *const u128, o: *mut P) -> i32 { qi(outer(t), g, o) }
unsafe extern "system" fn add2(t: P) -> u32 { add(outer(t)) }
unsafe extern "system" fn rel2(t: P) -> u32 { rel(outer(t)) }
unsafe extern "system" fn id(_: P, o: *mut u32) -> i32 { *o = 1; 0 }
unsafe extern "system" fn status(t: P, o: *mut i32) -> i32 { *o = if (*outer(t)).err < 0 { 3 } else { 1 }; 0 }
unsafe extern "system" fn error(t: P, o: *mut i32) -> i32 { *o = (*outer(t)).err; 0 }
unsafe extern "system" fn ok(_: P) -> i32 { 0 }
pub fn done(val: Val, err: i32) -> P {
    static T: std::sync::OnceLock<([usize; 11], [usize; 11])> = std::sync::OnceLock::new(); let n = nothing as *const () as usize; let i = iids as *const () as usize;
    let t = T.get_or_init(|| ([qi as *const () as usize, add as *const () as usize, rel as *const () as usize, i, n, n, put as *const () as usize, n, get as *const () as usize, n, n],
        [qi2 as *const () as usize, add2 as *const () as usize, rel2 as *const () as usize, i, n, n, id as *const () as usize, status as *const () as usize, error as *const () as usize, ok as *const () as usize, ok as *const () as usize]));
    Box::into_raw(Box::new(Op { vt: &t.0, info: &t.1, refs: AtomicU32::new(1), val, err, handler: AtomicUsize::new(0) })) as P
}
