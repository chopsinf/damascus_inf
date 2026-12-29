//! The Xbox GPU kernel driver, as seen by Microsoft's unmodified user-mode driver (umd.dll).
use super::*;
#[link(name = "kernel32")]
extern "system" {
    fn DeviceIoControl(h: P, c: u32, i: P, il: u32, o: P, ol: u32, r: *mut u32, ov: P) -> i32;
    fn CloseHandle(h: P) -> i32;
}
pub const FAKE: usize = 0x0D1D_0000;
static NAMES: std::sync::Mutex<Vec<String>> = std::sync::Mutex::new(Vec::new());
/// Device paths get a private handle; ordinary files are untouched.
pub fn open_device(p: &str) -> Option<P> {
    if !p.starts_with("\\\\.\\") { return None }
    let mut n = NAMES.lock().unwrap(); n.push(p.into()); let h = FAKE + n.len() * 4;
    l!("DEVICE open {p:?} = {h:#x}"); Some(h as P)
}
fn name(h: usize) -> Option<String> { if h > FAKE && h < FAKE + 0x1000 { NAMES.lock().unwrap().get((h - FAKE) / 4 - 1).cloned() } else { None } }
unsafe fn hex(p: P, n: usize) -> String {
    if p.is_null() { return "-".into() }
    let q = p as *const u32; (0..(n / 4).min(64)).map(|i| format!("{:08x}", q.add(i).read_unaligned())).collect::<Vec<_>>().join(" ")
}
#[no_mangle] pub unsafe extern "system" fn s_CloseHandle(h: P) -> i32 { if let Some(n) = name(h as usize) { l!("DEVICE close {n}"); return 1 } CloseHandle(h) }
#[no_mangle] pub unsafe extern "system" fn s_DeviceIoControl(h: P, c: u32, i: P, il: u32, o: P, ol: u32, r: *mut u32, ov: P) -> i32 {
    let Some(n) = name(h as usize) else { return DeviceIoControl(h, c, i, il, o, ol, r, ov) };
    static HUNG: AtomicU32 = AtomicU32::new(0); if c == 0x7900c1a8 && HUNG.fetch_add(1, Relaxed) > 2 { if !r.is_null() { *r = 4 } *(o as *mut u32) = 0; return 1 }
    let mut f = [0usize; 6]; let k = RtlCaptureStackBackTrace(1, 6, f.as_mut_ptr(), std::ptr::null_mut()) as usize;
    l!("IOCTL {n} code={c:#x} in[{il:#x}]={} out[{ol:#x}]={} from {}", hex(i, il as usize), hex(o, ol as usize), f[..k].iter().map(|&a| at(a)).collect::<Vec<_>>().join(" < "));
    if !r.is_null() { *r = 0 }
    match crate::kmd::ioctl(c, i as usize, il as usize, o as usize, ol as usize) {
        Some(k) => { if !r.is_null() { *r = k as u32 } if k > 0 { l!("  -> {}", hex(o, k)); } 1 }
        None => { l!("NOT IMPLEMENTED ioctl {c:#x}"); SetLastError(50); 0 }
    }
}
#[no_mangle] pub unsafe extern "system" fn MapTitlePhysicalPages(va: P, n: usize, ty: u32, prot: u32, pfn: *const usize) -> P {
    l!("NOT IMPLEMENTED MapTitlePhysicalPages va={:#x} pages={n:#x} type={ty:#x} prot={prot:#x} list={:#x}", va as usize, pfn as usize); std::ptr::null_mut()
}
#[no_mangle] pub unsafe extern "system" fn NtQueryUserPhysicalPages(a: usize, b: usize, c: usize, d: usize) -> i32 {
    l!("NOT IMPLEMENTED NtQueryUserPhysicalPages ({a:#x}, {b:#x}, {c:#x}, {d:#x})"); 0xC0000002u32 as i32
}
#[no_mangle] pub unsafe extern "system" fn XMemAlloc(n: usize, a: u64) -> P { XMemAllocDefault(n, a) }
#[no_mangle] pub unsafe extern "system" fn XMemFree(p: P, a: u64) { XMemFreeDefault(p, a) }

// ---- raw system calls: every stub in the console DLLs is pointed here ----
unsafe extern "system" fn sys<const N: usize>(a: usize, b: usize, c: usize, d: usize) -> i32 { crate::kmd::syscall(N, a, b, c, d) }
pub unsafe fn redirect_syscalls(dll: &str) {
    if dll.to_lowercase().starts_with("umd") { watch_conditions(); }
    let h = GetModuleHandleW(w(dll).as_ptr()) as usize; if h == 0 { return l!("syscall redirect: {dll} not loaded") }
    let t: [usize; 16] = [sys::<0> as *const () as usize, sys::<1> as *const () as usize, sys::<2> as *const () as usize, sys::<3> as *const () as usize, sys::<4> as *const () as usize, sys::<5> as *const () as usize, sys::<6> as *const () as usize, sys::<7> as *const () as usize,
        sys::<8> as *const () as usize, sys::<9> as *const () as usize, sys::<10> as *const () as usize, sys::<11> as *const () as usize, sys::<12> as *const () as usize, sys::<13> as *const () as usize, sys::<14> as *const () as usize, sys::<15> as *const () as usize];
    let o = h + *((h + 0x3c) as *const u32) as usize; let s = o + 24 + *((o + 20) as *const u16) as usize;
    let (vs, va) = (*((s + 8) as *const u32) as usize, *((s + 12) as *const u32) as usize); let mut n = 0;
    let mut p = h + va; while p + 16 <= h + va + vs {
        let q = std::slice::from_raw_parts(p as *const u8, 11);
        if q[..4] == [0x4c, 0x8b, 0xd1, 0xb8] && q[8..11] == [0xcc, 0xcc, 0xc3] {
            let k = u32::from_le_bytes([q[4], q[5], q[6], q[7]]) as usize;
            if (0x1000..0x1010).contains(&k) {
                let mut old = 0; VirtualProtect(p as P, 16, 0x40, &mut old);
                *(p as *mut [u8; 6]) = [0xff, 0x25, 0, 0, 0, 0]; ((p + 6) as *mut usize).write_unaligned(t[k - 0x1000]); VirtualProtect(p as P, 16, old, &mut old); n += 1;
            }
        } p += 16;
    }
    l!("syscall redirect: {dll} {n} stubs");
}

/// D1_CONDLOG=1 (tests): each place that sets or clears a drawing condition (SetPredication, umd.dll+0x31150), with the state of its context.
static COND_REST: AtomicUsize = AtomicUsize::new(0);
unsafe extern "system" fn condition(c: usize, p: usize, v: usize) {
    static SEEN: std::sync::Mutex<std::collections::BTreeMap<String, u32>> = std::sync::Mutex::new(std::collections::BTreeMap::new()); let mut s = [0usize; 10]; let n = RtlCaptureStackBackTrace(1, 10, s.as_mut_ptr(), std::ptr::null_mut()) as usize; let e = GetModuleHandleW(std::ptr::null()) as usize; let u = GetModuleHandleW(w("umd.dll").as_ptr()) as usize;
    let r = |o: usize| if scan::readable(c + o, 8) { *((c + o) as *const u64) } else { 0xdead }; let at: Vec<String> = s[..n].iter().filter_map(|x| if *x > e && *x < e + 0x2e82000 { Some(format!("exe+{:x}", x - e)) } else if *x > u && *x < u + 0x17f000 { Some(format!("umd+{:x}", x - u)) } else { None }).take(6).collect();
    let k = format!("{} pred {} | 970 {:x} f740 {:x} f778 {:x} | {}", if p == 0 { "off" } else { "on" }, if p != 0 && scan::readable(p + 0x80, 8) { *((p + 0x80) as *const u64) } else { 0 }, r(0x970) & 0xffff, r(0xf740) & 0xff, r(0xf778) & 0xff, at.join(" ")); let mut m = SEEN.lock().unwrap(); let q = m.entry(k.clone()).or_insert(0); *q += 1; if matches!(*q, 1 | 1000) { l!("CONDITION x{} ctx {c:x} {k}", *q); } drop(m);
    let f: unsafe extern "system" fn(usize, usize, usize) = std::mem::transmute(COND_REST.load(Relaxed)); f(c, p, v)
}
pub unsafe fn watch_conditions() {
    if env("D1_CONDLOG").is_none() || COND_REST.load(Relaxed) != 0 { return } let u = GetModuleHandleW(w("umd.dll").as_ptr()) as usize; if u == 0 { return } let a = u + 0x31150;
    if *(a as *const [u8; 5]) != [0x48, 0x89, 0x5c, 0x24, 8] { return l!("CONDITION: not the driver expected") }
    let t = VirtualAlloc(std::ptr::null_mut(), 64, 0x3000, 0x40) as usize; std::ptr::copy_nonoverlapping(a as *const u8, t as *mut u8, 15); *((t + 15) as *mut [u8; 6]) = [0xff, 0x25, 0, 0, 0, 0]; ((t + 21) as *mut usize).write_unaligned(a + 15); COND_REST.store(t, Relaxed);
    let mut old = 0; VirtualProtect(a as P, 15, 0x40, &mut old); *(a as *mut [u8; 6]) = [0xff, 0x25, 0, 0, 0, 0]; ((a + 6) as *mut usize).write_unaligned(condition as *const () as usize); VirtualProtect(a as P, 15, old, &mut old); l!("CONDITION: watching");
}
