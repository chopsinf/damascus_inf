//! Import-table hooks for DLLs we use unmodified: WinRT activation and C runtime file calls.
use super::*;
pub unsafe fn hook_one(module: &str, name: &CStr, to: usize, keep: &AtomicUsize) {
    let b = GetModuleHandleW(std::ptr::null()) as usize;
    let real = GetProcAddress(GetModuleHandleW(w(module).as_ptr()), name.as_ptr()) as usize;
    let o = b + *((b + 0x3c) as *const u32) as usize + 24 + 112 + 12 * 8;
    let (t, n) = (b + *(o as *const u32) as usize, *((o + 4) as *const u32) as usize / 8);
    if real != 0 { for i in 0..n {
        let e = (t + 8 * i) as *mut usize;
        if *e == real {
            let mut old = 0; keep.store(real, Relaxed);
            VirtualProtect(e as P, 8, 4, &mut old); *e = to; VirtualProtect(e as P, 8, old, &mut old); return;
        }
    } }
    l!("HOOK FAILED {module} {name:?}");
}
/// The place in the import table of a module (at b) that leads to this function.
pub unsafe fn slot(b: usize, module: &str, name: &CStr) -> Option<*mut usize> {
    let real = GetProcAddress(GetModuleHandleW(w(module).as_ptr()), name.as_ptr()) as usize; if real == 0 { return None } let o = b + *((b + 0x3c) as *const u32) as usize + 24 + 112 + 12 * 8;
    let (t, n) = (b + *(o as *const u32) as usize, *((o + 4) as *const u32) as usize / 8); (0..n).map(|i| (t + 8 * i) as *mut usize).find(|e| unsafe { **e } == real)
}
pub unsafe fn install() {
    net::install();
    hook_one("combase.dll", c"CoCreateInstance", xhr::co_create as *const () as usize, &xhr::REAL);
    hook_one("vccorlib110.dll", c"?GetActivationFactoryByPCWSTR@@YAJPEAXAEAVGuid@Platform@@PEAPEAX@Z", activation_hook as *const () as usize, &REAL_GAF);
    for (i, (n, f)) in [(c"fopen", c_fopen as *const () as usize), (c"_wfopen", c_wfopen as *const () as usize), (c"_fsopen", c_fsopen as *const () as usize),
        (c"remove", c_remove as *const () as usize), (c"_wremove", c_wremove as *const () as usize), (c"rename", c_rename as *const () as usize), (c"_stat64", c_stat64 as *const () as usize)].iter().enumerate() {
        hook_one("msvcr110.dll", n, *f, &CRT[i]);
    }
}
static CRT: [AtomicUsize; 7] = [const { AtomicUsize::new(0) }; 7];
type F1 = unsafe extern "system" fn(P) -> i32;
type F2 = unsafe extern "system" fn(P, P) -> usize;
type F3 = unsafe extern "system" fn(P, P, i32) -> usize;
unsafe fn crt<T: Copy>(i: usize) -> T { let v = CRT[i].load(Relaxed); std::mem::transmute_copy(&v) }
/// The same functions for names in Windows' own wide letters: a folder may be called Žarko, and the ones for bytes only know the letters of this PC's language.
unsafe fn wide<T: Copy>(name: &std::ffi::CStr) -> Option<T> { let h = GetModuleHandleW(w("msvcr110.dll").as_ptr()); if h.is_null() { return None } let p = GetProcAddress(h, name.as_ptr() as _) as usize; (p != 0).then(|| std::mem::transmute_copy(&p)) }
fn wmode(path: &str, m: &str) -> bool { m.contains(['w', 'a', '+']) && pkg_write(path, 0x4000_0000, 3) }
unsafe extern "system" fn c_fopen(n: *const c_char, m: *const c_char) -> usize {
    let (o, md) = (cs(n), cs(m)); let r = redirect(&o); if wmode(&r, &md) { return 0 }
    let Some(f) = wide::<F2>(c"_wfopen") else { return 0 }; let h = f(w(&r).as_ptr() as P, w(&md).as_ptr() as P); l!("fopen {o:?} {md} -> {r:?} = {h:#x}"); h
}
unsafe extern "system" fn c_wfopen(n: *const u16, m: *const u16) -> usize {
    let (o, md) = (ws(n), ws(m)); let r = redirect(&o); if wmode(&r, &md) { return 0 }
    let f: F2 = crt(1); let h = f(w(&r).as_ptr() as P, m as P); l!("_wfopen {o:?} {md} -> {r:?} = {h:#x}"); h
}
unsafe extern "system" fn c_fsopen(n: *const c_char, m: *const c_char, s: i32) -> usize {
    let (o, md) = (cs(n), cs(m)); if halt::fatal(&o) && mem::blind() { halt::crashed() } let r = redirect(&o); if wmode(&r, &md) { return 0 }
    let Some(f) = wide::<F3>(c"_wfsopen") else { return 0 }; let h = f(w(&r).as_ptr() as P, w(&md).as_ptr() as P, s); l!("_fsopen {o:?} {md} -> {r:?} = {h:#x}"); h
}
unsafe extern "system" fn c_remove(n: *const c_char) -> i32 { let r = redirect(&cs(n)); if pkg_write(&r, 0x10000, 0) { return -1 } l!("remove {r:?}"); let Some(f) = wide::<F1>(c"_wremove") else { return -1 }; f(w(&r).as_ptr() as P) }
unsafe extern "system" fn c_wremove(n: *const u16) -> i32 { let r = redirect(&ws(n)); if pkg_write(&r, 0x10000, 0) { return -1 } l!("_wremove {r:?}"); let f: F1 = crt(4); f(w(&r).as_ptr() as P) }
unsafe extern "system" fn c_rename(a: *const c_char, b: *const c_char) -> i32 {
    let (x, y) = (redirect(&cs(a)), redirect(&cs(b))); if pkg_write(&x, 0x10000, 0) || pkg_write(&y, 0x10000, 0) { return -1 }
    l!("rename {x:?} -> {y:?}"); let Some(f) = wide::<F2>(c"_wrename") else { return -1 }; f(w(&x).as_ptr() as P, w(&y).as_ptr() as P) as i32
}
unsafe extern "system" fn c_stat64(n: *const c_char, o: P) -> i32 { let q = cs(n); let Some(f) = wide::<F2>(c"_wstat64") else { return -1 }; let r = f(w(&redirect(&q)).as_ptr() as P, o) as i32; l!("_stat64 {q:?} = {r}"); r }
