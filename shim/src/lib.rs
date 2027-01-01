//! Stand-ins for the Xbox One system functions Windows lacks. Everything not implemented says so in the log.
#![allow(non_snake_case, clippy::missing_safety_doc)]
use std::ffi::{c_char, c_void, CStr};
use std::fmt::Write as _;
use std::sync::atomic::{AtomicU32, AtomicUsize, Ordering::Relaxed};
type P = *mut c_void;
const E_NOTIMPL: i32 = 0x80004001u32 as i32;

#[link(name = "kernel32")]
extern "system" {
    fn GetModuleHandleW(n: *const u16) -> P;
    fn GetModuleFileNameW(h: P, b: *mut u16, n: u32) -> u32;
    fn GetModuleHandleExW(f: u32, a: *const c_void, h: *mut P) -> i32;
    fn CreateFileW(n: *const u16, a: u32, s: u32, sa: P, d: u32, f: u32, t: P) -> P;
    fn CreateFile2(n: *const u16, a: u32, s: u32, d: u32, p: P) -> P;
    fn WriteFile(h: P, b: *const u8, n: u32, w: *mut u32, o: P) -> i32;
    fn GetCurrentThreadId() -> u32;
    fn GetTickCount64() -> u64;
    fn GetLastError() -> u32;
    fn SetLastError(e: u32);
    fn AddVectoredExceptionHandler(f: u32, h: unsafe extern "system" fn(*mut Ptrs) -> i32) -> P;
    fn GetEnvironmentVariableW(n: *const u16, b: *mut u16, l: u32) -> u32;
    fn GetFileAttributesExW(n: *const u16, l: u32, o: P) -> i32;
    fn GetFileAttributesW(n: *const u16) -> u32;
    fn FindFirstFileW(n: *const u16, d: P) -> P;
    fn FindFirstFileExW(n: *const u16, l: u32, d: P, s: u32, f: P, a: u32) -> P;
    fn DeleteFileW(n: *const u16) -> i32;
    fn RemoveDirectoryW(n: *const u16) -> i32;
    fn MoveFileExW(a: *const u16, b: *const u16, f: u32) -> i32;
    fn SetFileAttributesW(n: *const u16, a: u32) -> i32;
    fn CreateDirectoryW(n: *const u16, s: P) -> i32;
    fn LoadLibraryExW(n: *const u16, h: P, f: u32) -> P;
    fn GetProcAddress(h: P, n: *const c_char) -> P;
    fn VirtualAlloc(a: P, s: usize, t: u32, p: u32) -> P;
    fn VirtualFree(a: P, s: usize, t: u32) -> i32;
    fn VirtualQuery(a: P, i: P, n: usize) -> usize;
    fn VirtualProtect(a: P, s: usize, p: u32, o: *mut u32) -> i32;
    fn RtlCaptureStackBackTrace(s: u32, n: u32, b: *mut usize, h: *mut u32) -> u16;
}
fn w(s: &str) -> Vec<u16> { s.encode_utf16().chain([0]).collect() }
unsafe fn ws(p: *const u16) -> String {
    if p.is_null() { return "(null)".into() }
    let n = (0..4096).take_while(|&i| *p.add(i) != 0).count();
    String::from_utf16_lossy(std::slice::from_raw_parts(p, n))
}
unsafe fn cs(p: *const c_char) -> String { if p.is_null() { "(null)".into() } else { CStr::from_ptr(p).to_string_lossy().into_owned() } }
fn env(n: &str) -> Option<String> {
    static SEEN: std::sync::RwLock<std::collections::BTreeMap<String, Option<String>>> = std::sync::RwLock::new(std::collections::BTreeMap::new());
    if n != "D1_LOG" { if let Some(v) = SEEN.read().unwrap().get(n) { return v.clone() } let v = env_now(n); SEEN.write().unwrap().insert(n.into(), v.clone()); return v } env_now(n)
}
fn env_now(n: &str) -> Option<String> {
    let mut b = [0u16; 32000];
    let l = unsafe { GetEnvironmentVariableW(w(n).as_ptr(), b.as_mut_ptr(), 32000) } as usize;
    (l > 0 && l < 32000).then(|| String::from_utf16_lossy(&b[..l]))
}
static LOG: AtomicUsize = AtomicUsize::new(0);
fn log(s: &str) {
    live::heard(s);
    unsafe {
        let e = GetLastError();
        let line = format!("{:>9} [{:>5}] {}\r\n", GetTickCount64() % 1_000_000_000, GetCurrentThreadId(), s);
        logbook::put(line.as_bytes());
        SetLastError(e);
    }
}
macro_rules! l { ($($a:tt)*) => { log(&format!($($a)*)) } }
mod cargo; mod seldom; mod cheap; mod vanish; mod unmade; mod foreign; mod hooks; mod tiny; mod logbook; mod feel; mod report; mod halt; mod fell;
mod layer; mod unlock;
mod pad;
mod pool;
mod tryon; mod director;
mod forge; mod recipes; mod ready; mod guard; mod sides; mod bench;
mod gpu;
mod mem;
mod kmd;
mod xhr;
mod aop;
mod user; mod native;
mod trace; mod prof; mod live;
mod mps;
mod party;
mod gamelog;
mod input;
mod gcn;
mod vk; mod scribe;
mod tile;
mod apu;
mod net;
mod scan; mod late; mod even; mod ledger; mod endless;
mod cores; mod view; mod place; mod rename; mod search; mod chosen; mod mouse; mod turns; mod padset; mod april; mod falloff; mod window; mod acts; mod controls; mod pace; mod tick; mod blend; mod bodies; mod things; mod eyes;
mod buffer; mod prompts; mod pages; mod chat; mod teams; mod called;
mod pm4;

/// Module name + offset, so addresses can be looked up in the exe.
fn at(a: usize) -> String {
    unsafe {
        let mut h: P = std::ptr::null_mut();
        if GetModuleHandleExW(6, a as P, &mut h) == 0 { return format!("{a:#x}") }
        let mut b = [0u16; 260]; let n = GetModuleFileNameW(h, b.as_mut_ptr(), 260) as usize;
        let s = String::from_utf16_lossy(&b[..n]);
        format!("{}+{:#x}", s.rsplit('\\').next().unwrap_or(""), a - h as usize)
    }
}
#[repr(C)] pub struct Rec { code: u32, flags: u32, next: P, addr: usize, n: u32, info: [usize; 15] }
#[repr(C)] pub struct Ptrs { rec: *mut Rec, ctx: *mut u8 }
static EXC: AtomicU32 = AtomicU32::new(0);
unsafe extern "system" fn veh(p: *mut Ptrs) -> i32 {
    let r = &*(*p).rec; if matches!(r.code, 0xC0000005 | 0xC0000006 | 0x80000001) && cheap::missed(r.addr, (*p).ctx) { return -1 } if r.code == 0xC0000005 && r.info[0] < 2 && mem::fill(r.info[1]) { if cargo::heap().contains(&r.info[1]) { cargo::touched(r.addr, r.info[1]); } return -1 }      // a test player touches memory that was only set aside
    if scan::hit(r.code, r.addr, (*p).ctx) { return -1 } if trace::event(r.code, r.addr, (*p).ctx) { return -1 }
    if r.code == 0x406D1388 || r.code == 0x4001_0006 || r.code == 0x4001_000A || EXC.fetch_add(1, Relaxed) > 60 { return 0 }
    let _now = logbook::loud(); let reg = |i: usize| *((*p).ctx.add(0x78 + 8 * i) as *const u64);
    let mut s = format!("EXCEPTION {:#x} at {}", r.code, at(r.addr));
    if r.code == 0xC0000005 { let _ = write!(s, " {} {:#x}", ["read", "write"].get(r.info[0]).unwrap_or(&"exec"), r.info[1]); }
    for (i, n) in ["rax", "rcx", "rdx", "rbx", "rsp", "rbp", "rsi", "rdi", "r8", "r9"].iter().enumerate() { let _ = write!(s, " {n}={:#x}", reg(i)); }
    log(&s);
    let (sp, base) = (reg(4) as usize, GetModuleHandleW(std::ptr::null()) as usize);
    let top: usize; std::arch::asm!("mov {}, gs:[8]", out(reg) top);
    let (mut out, mut k) = (String::from("  stack candidates:"), 0);
    for i in 0..600 {
        if sp + 8 * i + 8 > top || k >= 24 { break }
        let v = *((sp + 8 * i) as *const usize);
        if v > base + 0x1000 && v < base + 0x11b9d8d { let _ = write!(out, " {:#x}", v - base); k += 1; }
    }
    log(&out);
    if r.code == 0xC0000005 { let low: usize; std::arch::asm!("mov {}, gs:[16]", out(reg) low); for x in fell::told(r.info[0] == 8 && !at(r.addr).contains('+'), &std::array::from_fn(|i| reg(i) as usize), low, top) { log(&x); } }
    let mut f = [0usize; 62]; let n = RtlCaptureStackBackTrace(0, 62, f.as_mut_ptr(), std::ptr::null_mut()) as usize;
    let mut o = String::from("  BACKTRACE"); for &a in &f[..n] { let _ = write!(o, " | {}", at(a)); } log(&o);
    // Readable text anywhere near the top of the faulting stack: fatal-error handlers build their message there.
    if r.code == 0xC0000005 {
        let len = (top - sp).min(0x10000); let b = std::slice::from_raw_parts(sp as *const u8, len); let mut i = 0; let mut c = 0;
        while i < len && c < 60 {
            let e = (i..len).find(|&j| !(32..127).contains(&b[j])).unwrap_or(len);
            if e - i >= 12 { l!("  stack text +{i:#x}: {}", String::from_utf8_lossy(&b[i..e.min(i + 400)])); c += 1; } i = e + 1;
        }
    }
    0
}

#[no_mangle] pub unsafe extern "system" fn DllMain(_h: P, why: u32, _: P) -> i32 {
    if env("D1_BARE").is_some() { return 1 }      // only as a library for xg_x.dll in our tools (tools/ui/icons.py)
    if why == 1 {
        let f = env("D1_LOG").unwrap_or_else(|| "d1shim.log".into());
        LOG.store(CreateFileW(w(&f).as_ptr(), 4, 3, std::ptr::null_mut(), 2, 0x80, std::ptr::null_mut()) as usize, Relaxed);
        l!("d1shim attached, exe base {:#x}", GetModuleHandleW(std::ptr::null()) as usize); gcn::check(); mem::settle_down(); report::start(); halt::start();
        AddVectoredExceptionHandler(1, veh); logbook::start(); hooks::install(); tiny::install(); foreign::install(); cargo::install(); seldom::install(); cheap::install(); vanish::install(); unmade::install(); gamelog::install(); mouse::install(); turns::install(); padset::install(); guard::install(); sides::install(); controls::install(); acts::install(); prompts::install(); user::letters(); teams::install(); party::install(); called::install(); pace::install(); unlock::install(); tryon::install(); pace::rules(); feel::install(); pace::awake(); pace::meter(); pace::fresh_profile(); view::install(); net::patient(); trace::install(); gpu::redirect_syscalls("d3d11_x.dll");
    } else if why == 0 { std::mem::forget(logbook::loud()); l!("process detaching (normal exit path)"); }
    1
}

// ---- files: console drive letters are redirected into the game folder ----
/// Only D1_GAME (assembled game) and D1_USER (writable data) are ever used for console paths.
fn redirect(p: &str) -> String {
    let c: Vec<char> = p.chars().take(3).collect();
    let q = p.strip_prefix("\\\\?\\").unwrap_or(p);
    let r = q.get(2..).unwrap_or("").trim_start_matches(['\\', '/']);
    if c.len() >= 2 && q.as_bytes().get(1) == Some(&b':') {
        let game = env("D1_GAME").unwrap_or_default(); let user = env("D1_USER").unwrap_or_default();
        let low = q.to_lowercase();
        if low.starts_with(&game.to_lowercase()) || low.starts_with(&user.to_lowercase()) { return p.into() }
        return match q.as_bytes()[0].to_ascii_uppercase() {
            b'G' => format!("{game}\\{r}"),
            d @ (b'D' | b'T' | b'U' | b'S') => format!("{user}\\{}\\{r}", d as char),
            _ => p.into(),
        };
    }
    p.into()
}

/// Packages are hard links to the user's original files: never let anything open them for writing.
fn pkg_write(path: &str, access: u32, disp: u32) -> bool {
    let b = path.to_lowercase().contains(".pkg") && (access & 0x500D_0156 != 0 || disp != 3);
    if b { l!("REFUSED write access to package {path:?} access={access:#x} disp={disp}"); unsafe { SetLastError(5) } } b
}
/// The game reads its packages past Windows' file cache (FILE_FLAG_NO_BUFFERING), as on a console where it is alone: every copy takes everything off the drive itself, 1.4 GB only to reach orbit, and seven copies read a map seven times. Somebody with six bots on their own PC stood at the loading map for 111 s and gave up (1 Jan 2027).
/// So the test players' copies read through the cache: the first one reads, the others find it in memory. What lies there Windows gives up before anything else when somebody needs memory; with less than 3 GB free they read as before. The person's own game always does. D1_CACHE=0: nobody, 1: every copy.
fn shares() -> bool { static ON: std::sync::OnceLock<bool> = std::sync::OnceLock::new(); *ON.get_or_init(|| {
    extern "system" { fn GlobalMemoryStatusEx(m: *mut u64) -> i32; } let mut m = [0u64; 8]; m[0] = 64; unsafe { GlobalMemoryStatusEx(m.as_mut_ptr()); } let free = m[2] >> 20;
    let on = match env("D1_CACHE").as_deref() { Some("0") => false, Some(_) => true, None => env("D1_NO_RENDER").is_some() && free > 3072 }; l!("READS: packages {}, {free} MB free", if on { "through Windows' cache" } else { "past Windows' cache" }); on }) }
fn flags(path: &str, f: u32) -> u32 { if f & 0x2000_0000 != 0 && path.to_lowercase().ends_with(".pkg") && shares() { f & !0x2000_0000 } else { f } }
#[no_mangle] pub unsafe extern "system" fn s_CreateFileW(n: *const u16, a: u32, s: u32, sa: P, d: u32, f: u32, t: P) -> P {
    let o = ws(n); if let Some(h) = gpu::open_device(&o) { return h } let r = redirect(&o); if pkg_write(&r, a, d) { return usize::MAX as P } let h = CreateFileW(w(&r).as_ptr(), a, s, sa, d, flags(&r, f), t);
    l!("CreateFileW {o:?} -> {r:?} access={a:#x} disp={d} = {:#x} err={}", h as usize, GetLastError()); h
}
#[no_mangle] pub unsafe extern "system" fn s_CreateFileA(n: *const c_char, a: u32, s: u32, sa: P, d: u32, f: u32, t: P) -> P { s_CreateFileW(w(&cs(n)).as_ptr(), a, s, sa, d, f, t) }
#[no_mangle] pub unsafe extern "system" fn s_CreateFile2(n: *const u16, a: u32, s: u32, d: u32, p: P) -> P {
    let o = ws(n); let r = redirect(&o); if pkg_write(&r, a, d) { return usize::MAX as P } let mut x = [0u32; 8]; let mut p = p;
    if !p.is_null() && *(p as *const u32) == 32 { std::ptr::copy_nonoverlapping(p as *const u32, x.as_mut_ptr(), 8); x[2] = flags(&r, x[2]); p = x.as_mut_ptr() as P; }      // its flags are the third word
    let h = CreateFile2(w(&r).as_ptr(), a, s, d, p);
    l!("CreateFile2 {o:?} -> {r:?} access={a:#x} disp={d} = {:#x} err={}", h as usize, GetLastError()); h
}
#[no_mangle] pub unsafe extern "system" fn s_GetFileAttributesExW(n: *const u16, v: u32, o: P) -> i32 {
    let q = ws(n); let r = GetFileAttributesExW(w(&redirect(&q)).as_ptr(), v, o); l!("GetFileAttributesEx {q:?} = {r}"); r
}
#[no_mangle] pub unsafe extern "system" fn s_GetFileAttributesExA(n: *const c_char, v: u32, o: P) -> i32 { s_GetFileAttributesExW(w(&cs(n)).as_ptr(), v, o) }
#[no_mangle] pub unsafe extern "system" fn s_GetFileAttributesA(n: *const c_char) -> u32 {
    let q = cs(n); let r = GetFileAttributesW(w(&redirect(&q)).as_ptr()); l!("GetFileAttributesA {q:?} = {r:#x}"); r
}
#[no_mangle] pub unsafe extern "system" fn s_FindFirstFileW(n: *const u16, d: P) -> P {
    let q = ws(n); let r = FindFirstFileW(w(&redirect(&q)).as_ptr(), d); l!("FindFirstFileW {q:?} = {:#x}", r as usize); r
}
#[no_mangle] pub unsafe extern "system" fn s_FindFirstFileExA(n: *const c_char, v: u32, d: P, s: u32, f: P, a: u32) -> P {
    let q = cs(n); let mut t = [0u32; 160];      // asked in wide letters (the folder may have any name), answered in bytes: the same 44 bytes first, then the name (260) and the short one (14)
    let r = FindFirstFileExW(w(&redirect(&q)).as_ptr(), v, t.as_mut_ptr() as P, s, f, a); if r as isize != -1 && !d.is_null() { let (t, d) = (t.as_ptr() as *const u8, d as *mut u8); std::ptr::copy_nonoverlapping(t, d, 44); let x = t.add(44) as *const u16; for i in 0..274 { let c = *x.add(i); *d.add(44 + i) = if c < 256 { c as u8 } else { b'?' }; } } l!("FindFirstFileExA {q:?} = {:#x}", r as usize); r
}
#[no_mangle] pub unsafe extern "system" fn s_FindFirstFileA(n: *const c_char, d: P) -> P { s_FindFirstFileExA(n, 0, d, 0, std::ptr::null_mut(), 0) }
#[no_mangle] pub unsafe extern "system" fn s_CreateDirectoryW(n: *const u16, s: P) -> i32 {
    let q = ws(n); let r = CreateDirectoryW(w(&redirect(&q)).as_ptr(), s); l!("CreateDirectory {q:?} = {r}"); r
}
#[no_mangle] pub unsafe extern "system" fn s_CreateDirectoryA(n: *const c_char, s: P) -> i32 { s_CreateDirectoryW(w(&cs(n)).as_ptr(), s) }

// Without these the game would delete or move real G:/T:/D: paths on this PC instead of its sandbox.
#[no_mangle] pub unsafe extern "system" fn s_DeleteFileW(n: *const u16) -> i32 { let r = redirect(&ws(n)); if pkg_write(&r, 0x10000, 0) { return 0 } l!("DeleteFile {r:?}"); DeleteFileW(w(&r).as_ptr()) }
#[no_mangle] pub unsafe extern "system" fn s_DeleteFileA(n: *const c_char) -> i32 { s_DeleteFileW(w(&cs(n)).as_ptr()) }
#[no_mangle] pub unsafe extern "system" fn s_RemoveDirectoryW(n: *const u16) -> i32 { let r = redirect(&ws(n)); l!("RemoveDirectory {r:?}"); RemoveDirectoryW(w(&r).as_ptr()) }
#[no_mangle] pub unsafe extern "system" fn s_RemoveDirectoryA(n: *const c_char) -> i32 { s_RemoveDirectoryW(w(&cs(n)).as_ptr()) }
#[no_mangle] pub unsafe extern "system" fn s_MoveFileExW(a: *const u16, b: *const u16, f: u32) -> i32 {
    let (x, y) = (redirect(&ws(a)), redirect(&ws(b))); if pkg_write(&x, 0x10000, 0) || pkg_write(&y, 0x10000, 0) { return 0 }
    l!("MoveFileEx {x:?} -> {y:?}"); MoveFileExW(w(&x).as_ptr(), w(&y).as_ptr(), f)
}
#[no_mangle] pub unsafe extern "system" fn s_SetFileAttributesW(n: *const u16, a: u32) -> i32 { let r = redirect(&ws(n)); if pkg_write(&r, 0x100, 0) { return 0 } SetFileAttributesW(w(&r).as_ptr(), a) }
#[no_mangle] pub unsafe extern "system" fn s_SetFileAttributesA(n: *const c_char, a: u32) -> i32 { s_SetFileAttributesW(w(&cs(n)).as_ptr(), a) }

// ---- modules and debug text ----
/// The console driver files live in the run folder here, not in this PC's system32.
unsafe fn console_dll(n: &str) -> Option<String> {
    let b = n.to_lowercase().strip_prefix("c:\\windows\\system32\\")?.to_string(); if !b.starts_with("umd") { return None }
    let mut m = [0u16; 1024]; let k = GetModuleFileNameW(std::ptr::null_mut(), m.as_mut_ptr(), 1024) as usize;
    let me = String::from_utf16_lossy(&m[..k]); Some(format!("{}\\{b}", me.rsplit_once('\\')?.0))
}
#[no_mangle] pub unsafe extern "system" fn s_GetFileAttributesW(n: *const u16) -> u32 {
    let q = ws(n); let r = GetFileAttributesW(w(&console_dll(&q).unwrap_or_else(|| redirect(&q))).as_ptr()); l!("GetFileAttributesW {q:?} = {r:#x}"); r
}
#[no_mangle] pub unsafe extern "system" fn s_LoadLibraryExW(n: *const u16, h: P, f: u32) -> P { let r = match console_dll(&ws(n)) { Some(p) => { let m = LoadLibraryExW(w(&p).as_ptr(), h, 8); gpu::redirect_syscalls("umd.dll"); foreign::driver(); m } None => { let m = LoadLibraryExW(n, h, f); if ws(n).eq_ignore_ascii_case("msmmd.dll") { gpu::redirect_syscalls("msmmd.dll"); } m } }; l!("LoadLibraryEx {:?} flags={f:#x} = {:#x}", ws(n), r as usize); r }
#[no_mangle] pub unsafe extern "system" fn s_LoadLibraryExA(n: *const c_char, h: P, f: u32) -> P { s_LoadLibraryExW(w(&cs(n)).as_ptr(), h, f) }
#[no_mangle] pub unsafe extern "system" fn s_GetProcAddress(h: P, n: *const c_char) -> P {
    let mut r = GetProcAddress(h, n);
    if r.is_null() && n as usize > 0xffff && cs(n) == "CreateXAudio2Object" { r = apu::create_xaudio2 as *const () as P; }
    if n as usize > 0xffff { l!("GetProcAddress {:?} = {:#x}", cs(n), r as usize); } r
}
#[no_mangle] pub unsafe extern "system" fn s_OutputDebugStringA(n: *const c_char) { let t = cs(n); l!("DEBUG {}", t.trim_end()); unmade::refused(&t); }

// ---- memory ----
#[link(name = "kernel32")] extern "system" { fn ReadFile(h: P, b: *mut u8, n: u32, got: *mut u32, o: P) -> i32; fn ReadFileEx(h: P, b: *mut u8, n: u32, o: P, done: P) -> i32; }
/// Windows fills these buffers itself: they must be there (mem.rs, LAZY). In a copy with a picture nothing is asked.
#[no_mangle] pub unsafe extern "system" fn s_ReadFile(h: P, b: *mut u8, n: u32, got: *mut u32, o: P) -> i32 { mem::need(b as usize, n as usize); mem::need(got as usize, 4); mem::need(o as usize, 32); ReadFile(h, b, n, got, o) }
#[no_mangle] pub unsafe extern "system" fn s_ReadFileEx(h: P, b: *mut u8, n: u32, o: P, done: P) -> i32 { mem::need(b as usize, n as usize); mem::need(o as usize, 32); reads::ex(h, b, n, o, done) }
/// How long the game waits for what it reads, for the log: on a friend's PC six bots and the game itself loaded a map for minutes, and nothing said whether it was the drive (1 Jan 2027). Only ReadFileEx: the packages come that way.
mod reads {
    use super::*; use std::{collections::HashMap, sync::Mutex, time::Instant}; type Done = unsafe extern "system" fn(u32, u32, P);
    static OPEN: Mutex<Option<HashMap<usize, (Instant, usize)>>> = Mutex::new(None); /* number, bytes, sum and longest in microseconds, over a tenth of a second, most at once */ static SUM: Mutex<[u64; 6]> = Mutex::new([0; 6]);
    unsafe extern "system" fn done(e: u32, n: u32, o: P) {
        let x = OPEN.lock().unwrap().as_mut().and_then(|m| m.remove(&(o as usize))); let Some((t, f)) = x else { return };
        let u = t.elapsed().as_micros() as u64; { let mut s = SUM.lock().unwrap(); s[0] += 1; s[1] += n as u64; s[2] += u; s[3] = s[3].max(u); s[4] += (u > 100_000) as u64; }
        std::mem::transmute::<usize, Done>(f)(e, n, o)
    }
    pub unsafe fn ex(h: P, b: *mut u8, n: u32, o: P, f: P) -> i32 {
        if f.is_null() || o.is_null() { return ReadFileEx(h, b, n, o, f) }
        { let mut m = OPEN.lock().unwrap(); if m.is_none() { *m = Some(HashMap::new()); std::thread::spawn(tell); } let m = m.as_mut().unwrap(); m.insert(o as usize, (Instant::now(), f as usize)); let k = m.len() as u64; let mut s = SUM.lock().unwrap(); s[5] = s[5].max(k); }
        let r = ReadFileEx(h, b, n, o, done as *const () as P); if r == 0 { let e = GetLastError(); OPEN.lock().unwrap().as_mut().unwrap().remove(&(o as usize)); SetLastError(e); } r
    }
    fn tell() { loop { std::thread::sleep(std::time::Duration::from_secs(15)); let s = std::mem::take(&mut *SUM.lock().unwrap()); if s[0] > 0 { l!("READS {} of {} MB in 15 s, on average {} ms, the longest {} ms, {} over 100 ms, at most {} at once", s[0], s[1] >> 20, s[2] / s[0] / 1000, s[3] / 1000, s[4], s[5]); } } }
}
#[no_mangle] pub unsafe extern "system" fn s_VirtualAlloc(a: P, s: usize, t: u32, p: u32) -> P {
    // Console-only page-size/GPU bits have no Windows meaning; keep commit/reserve/reset/top-down and the CPU protection.
    let r = if a.is_null() { mem::low(s, if t & 0x8000_0000 != 0 { 0x40_0000 } else { 0x1_0000 }, t & 0x0008_3000, p & 0xff) } else if mem::sparing() && s >= mem::MUCH && t & 0x3000 == 0x1000 && p & 0xff == 4 && (mem::lo()..mem::HI).contains(&(a as usize)) { if !mem::sink(a as usize, s) { mem::put_off(a as usize, s); } a } else { VirtualAlloc(a, s, t & 0x0008_3000, p & 0xff) };
    if !a.is_null() && !r.is_null() && mem::piece_of(a as usize).is_none() { mem::came(a as usize, s); }
    if s >= 0x100_0000 || r.is_null() { l!("VirtualAlloc {:#x} size={s:#x} type={t:#x} prot={p:#x} = {:#x} err={}", a as usize, r as usize, GetLastError()); } r
}
#[no_mangle] pub unsafe extern "system" fn s_VirtualFree(a: P, s: usize, t: u32) -> i32 { if mem::piece_free(a as usize, s, t & 0x8000 != 0) { return 1 } if (mem::lo()..mem::HI).contains(&(a as usize)) { if t & 0x8000 != 0 && s == 0 && mem::shelve(a as usize) { return 1 } pm4::memory_freed(a as usize); let e = if s == 0 { mem::extent(a as usize) } else { a as usize + s }; if t & 0x8000 != 0 { mem::let_go(a as usize); } let r = VirtualFree(a, s, t); mem::gone(a as usize, e); return r } VirtualFree(a, s, t) }
#[no_mangle] pub unsafe extern "system" fn s_VirtualQuery(a: P, i: P, n: usize) -> usize {
    let r = VirtualQuery(a, i, n);
    if r >= 48 { if let Some(b) = mem::piece_of(a as usize) { let m = i as *mut usize; let end = (*m + *m.add(3)).min(b + 0x10000); *m = (*m).max(b); *m.add(1) = b; *m.add(3) = end - *m; } } // pieces look like allocations of their own
    // The console reports large GPU pages in the type field and the driver insists on them.
    if r >= 48 && (mem::lo()..mem::HI).contains(&(a as usize)) { *((i as usize + 0x28) as *mut u32) |= 0x8000_0000; } r
}
#[no_mangle] pub unsafe extern "system" fn s_VirtualProtect(a: P, s: usize, p: u32, o: *mut u32) -> i32 { mem::need(a as usize, s); let r = VirtualProtect(a, s, p & 0xff, o); if p & 0x101 != 0 { mem::gone(a as usize, a as usize + s.max(1)); } r }
#[no_mangle] pub unsafe extern "system" fn XMemAllocDefault(n: usize, attr: u64) -> P { mem::alloc(n, attr) }
#[no_mangle] pub unsafe extern "system" fn XMemFreeDefault(p: P, _attr: u64) { mem::free(p) }
#[no_mangle] pub unsafe extern "system" fn XMemSetAllocationHooks(a: P, f: P) { l!("XMemSetAllocationHooks {} {}", at(a as usize), at(f as usize)); }

// ---- telemetry: success, nothing recorded ----
#[no_mangle] pub extern "system" fn EtxRegister() -> u32 { l!("EtxRegister"); 0 }
#[no_mangle] pub extern "system" fn EtxUnregister() -> u32 { 0 }
#[no_mangle] pub extern "system" fn EtxEventWrite() -> u32 { 0 }
#[no_mangle] pub extern "system" fn EtxFillCommonFields_v7() -> u32 { 0 }

// ---- WinRT activation: log which console class is wanted, then ask the real runtime ----
static REAL_GAF: AtomicUsize = AtomicUsize::new(0);
unsafe extern "system" fn activation_hook(n: *const u16, g: *const u128, o: *mut P) -> i32 {
    let f: unsafe extern "system" fn(*const u16, *const u128, *mut P) -> i32 = std::mem::transmute(REAL_GAF.load(Relaxed));
    let name = ws(n);
    // Desktop Windows refuses to run this outside an app package, so the app model is ours.
    if name == "Windows.ApplicationModel.Core.CoreApplication" { l!("WinRT factory {name:?}: own implementation"); *o = probe("CoreApplication"); return 0 }
    if name == "Windows.UI.Core.CoreWindow" { l!("WinRT factory {name:?}: own implementation"); *o = probe("CoreWindowStatics"); return 0 }
    if ["Windows.Xbox.Input.Gamepad", "Windows.Xbox.System.User", "Windows.Xbox.Input.Controller", "Windows.Xbox.Services.XboxLiveConfiguration", "Windows.Xbox.ApplicationModel.Store.Product", "Microsoft.Xbox.Services.XboxLiveContext", "Windows.ApplicationModel.Store.CurrentApp"].contains(&name.as_str()) {
        static G: std::sync::Mutex<std::collections::BTreeMap<String, usize>> = std::sync::Mutex::new(std::collections::BTreeMap::new()); let mut m = G.lock().unwrap();
        *o = *m.entry(name.clone()).or_insert_with(|| { l!("WinRT factory {name:?}: own implementation"); probe(&name) as usize }) as P; return 0
    }
    let mut r = f(n, g, o); if r < 0 && name == "Windows.Storage.Streams.DataReader" { *o = buffer::reader(); r = 0; } if r < 0 && name == "Windows.Data.Json.JsonObject" { *o = probe("JsonStatics"); r = 0; } /* Wine 11.23 has none, and the game reads its own address with it at the start */ l!("WinRT factory {name:?} iid={:032x} = {r:#x}", g.read_unaligned());
    if r < 0 && (name.starts_with("Windows.Xbox.") || name.starts_with("Microsoft.Xbox.")) {
        // IActivationFactory: slot 6 is always ActivateInstance, whatever the class.
        let act = g.read_unaligned() == 0x46000000000000c00000000000000035 && !RETURNS.iter().any(|x| x.0 == name && x.1 == 6);
        *o = probe(&if act { format!("new {name}") } else if name == "Windows.Xbox.Multiplayer.Party" && g.read_unaligned() == party::JOINS && party::fireteam() { party::JOIN.into() } else { name }); return 0
    }
    r
}
// ---- probe objects: stand in for console-only WinRT classes and record how the game uses them ----
// A probe answers every interface query with itself. Methods return success and zero one plausible
// out-parameter; that is a tracing aid, not an implementation, so each call is logged as PROBE.
static ACTIVATED: AtomicUsize = AtomicUsize::new(0);
unsafe fn vt(o: P, n: usize) -> usize { *(*(o as *const *const usize)).add(n) }
/// CoreApplication.Run (documented order): CreateView, Initialize, SetWindow, Load, Activated, Run, Uninitialize.
unsafe fn run_app(src: P) -> i32 {
    type F1 = unsafe extern "system" fn(P, P) -> i32; type F0 = unsafe extern "system" fn(P) -> i32;
    let call = |o: P, n: usize, a: P, what: &str| -> i32 {
        l!("app model: {what} {}", at(vt(o, n))); let f: F1 = std::mem::transmute(vt(o, n)); let r = f(o, a); l!("app model: {what} returned {r:#x}"); r };
    let mut view: P = std::ptr::null_mut();
    let r = call(src, 6, &mut view as *mut P as P, "CreateView"); if r < 0 || view.is_null() { return r }
    let cv = probe("CoreApplicationView");
    for (n, a, what) in [(6, cv, "Initialize"), (7, probe("CoreWindow"), "SetWindow"), (8, std::ptr::null_mut(), "Load")] { let r = call(view, n, a, what); if r < 0 { return r } }
    let h = ACTIVATED.load(Relaxed) as P;
    if !h.is_null() {
        let f: unsafe extern "system" fn(P, P, P) -> i32 = std::mem::transmute(vt(h, 3));
        l!("app model: firing Activated"); let r = f(h, cv, probe("ActivatedEventArgs")); l!("app model: Activated returned {r:#x}"); if r < 0 { return r }
    }
    l!("app model: Run {}", at(vt(view, 9))); let f: F0 = std::mem::transmute(vt(view, 9)); let r = f(view); l!("app model: Run returned {r:#x}");
    let f: F0 = std::mem::transmute(vt(view, 10)); f(view); r
}
/// (class, slot, returned object), each worked out from the game's own code at the call site.
const RETURNS: &[(&str, usize, &str)] = &[
    ("Windows.Xbox.Networking.SecureDeviceAddress", 9, "SecureDeviceAddress"), // GetLocal, exe+0x25f346
    ("Windows.Xbox.Management.Deployment.DownloadableContentPackageManager", 6, "DlcManager"), // get_Current, exe+0x2db5b9
    ("instance of Microsoft.Xbox.GameChat.ChatManager", 6, "ChatSettings"), // exe+0xcb565e
    ("CoreWindowStatics", 6, "CoreWindow"), // GetForCurrentThread (public ICoreWindowStatic)
    ("CoreWindow", 7, "CoreDispatcher"),    // console window interface: exe+0x3c169 calls ProcessEvents on it
    ("Windows.Xbox.Management.Deployment.PackageTransferManager", 6, "PackageTransferManager"), // get_Current
];
#[repr(C)] pub struct Probe { vt: *const usize, name: String }
fn probe(name: &str) -> P {
    static VT: std::sync::OnceLock<Vec<usize>> = std::sync::OnceLock::new();
    let v = VT.get_or_init(|| { let mut v = vec![pr_qi as *const () as usize, pr_ref as *const () as usize, pr_ref as *const () as usize, pr_iids as *const () as usize, pr_name as *const () as usize, pr_trust as *const () as usize]; slots(&mut v); v });
    Box::into_raw(Box::new(Probe { vt: v.as_ptr(), name: name.into() })) as P
}
unsafe extern "system" fn pr_qi(t: *mut Probe, g: *const u128, o: *mut P) -> i32 { l!("PROBE {} QueryInterface {:032x}", (*t).name, g.read_unaligned()); *o = t as P; 0 }
unsafe extern "system" fn pr_ref(_: *mut Probe) -> u32 { 2 }
unsafe extern "system" fn pr_iids(_: *mut Probe, n: *mut u32, o: *mut P) -> i32 { *n = 0; *o = std::ptr::null_mut(); 0 }
unsafe extern "system" fn pr_name(_: *mut Probe, o: *mut P) -> i32 { *o = std::ptr::null_mut(); 0 }
unsafe extern "system" fn pr_trust(_: *mut Probe, o: *mut u32) -> i32 { *o = 0; 0 }
unsafe extern "system" fn pr_slot<const N: usize>(t: *mut Probe, a: usize, b: usize, c: usize, d: usize, e: usize, f: usize, g: usize, h: usize, i: usize, j: usize, k: usize) -> i32 {
    let top: usize; std::arch::asm!("mov {}, gs:[8]", out(reg) top);
    let here = &top as *const _ as usize;
    if let Some(r) = native::call(&(*t).name, N, [a, b, c, d, e, f]) { return r }      // not written down: names of people are in there
    if let Some(r) = mps::call(&(*t).name, N, &[a, b, c, d, e, f, g, h, i, j, k]).or_else(|| party::call(&(*t).name, N, &[a, b, c, d, e, f, g, h, i, j, k])).or_else(|| user::call(&(*t).name, N, [a, b, c, d, e, f])) { static K: std::sync::Mutex<std::collections::BTreeSet<(String, usize)>> = std::sync::Mutex::new(std::collections::BTreeSet::new()); if K.lock().unwrap().insert(((*t).name.clone(), N)) { l!("USER {} slot {N} answered", (*t).name); } return r }
    // Real behaviour of an empty IVectorView: GetAt, get_Size, IndexOf, GetMany.
    if (*t).name.ends_with("(empty)") { match N {
        6 => return 0x8000000Bu32 as i32, 7 => { *(a as *mut u32) = 0; return 0 }
        8 => { *(b as *mut u32) = 0; *(c as *mut u8) = 0; return 0 } 9 => { *(d as *mut u32) = 0; return 0 } _ => {}
    } }
    if (*t).name == "Windows.Xbox.Input.Gamepad" && N == 6 { *(a as *mut P) = input::list(); return 0 } // get_Gamepads
    if (*t).name == "CoreDispatcher" && N == 7 { halt::round(); return 0 } // ProcessEvents(all present): none pending
    if (*t).name == "CoreDispatcher" && N == 8 { halt::halt() }      // RunAsync: only the dialog of a game that cannot go on (exe+c56cf0)
    if (*t).name == "PackageTransferManager" && N == 8 { *(b as *mut u8) = 1; return 0 } // installed? yes, the whole game is on disk
    if (*t).name == "SecureDeviceAddress" && N == 8 { *(a as *mut P) = buffer::make(&buffer::console_id()); return 0 } // GetBytes buffer
    if (*t).name == "CoreApplication" && N == 13 { return run_app(a as P) }
    if (*t).name == "CoreApplicationView" && N == 7 {
        let add: unsafe extern "system" fn(usize) -> u32 = std::mem::transmute(vt(a as P, 1)); add(a);
        ACTIVATED.store(a, Relaxed); *(b as *mut u64) = 1; l!("CoreApplicationView.add_Activated {}", at(vt(a as P, 3))); return 0;
    }
    if N == 6 && (*t).name.starts_with("new ") { *(a as *mut P) = probe(&format!("instance of {}", &(&(*t).name)[4..])); l!("PROBE created {}", &(&(*t).name)[4..]); return 0 }
    if let Some((_, _, child)) = RETURNS.iter().find(|x| x.0 == (*t).name && x.1 == N) {
        *(a as *mut P) = probe(child); l!("PROBE {} slot {N} -> {child}", (*t).name); return 0;
    }
    // Out-parameters live on the caller's stack; only such pointers are written.
    let onstack = |x: usize| x > here && x + 8 <= top && x % 8 == 0;
    let k = [a, b].iter().position(|&x| onstack(x));
    if let Some(i) = k { *([a, b][i] as *mut usize) = 0; }
    static K: std::sync::Mutex<std::collections::BTreeMap<(String, usize), u32>> = std::sync::Mutex::new(std::collections::BTreeMap::new()); let mut m = K.lock().unwrap(); let q = m.entry(((*t).name.clone(), N)).or_insert(0); *q += 1;
    if *q <= 4 { l!("PROBE {} slot {N} ({a:#x}, {b:#x}, {c:#x}, {d:#x}, {e:#x}) zeroed-arg={k:?} from {}", (*t).name, callers()); } 0
}
macro_rules! sl { ($v:ident $($n:literal)*) => { $( $v.push(pr_slot::<$n> as *const () as usize); )* } }
fn slots(v: &mut Vec<usize>) { sl!(v 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20 21 22 23 24 25 26 27 28 29 30 31 32 33 34 35 36 37 38 39 40 41 42 43 44 45 46 47); }


/// Where in the game a call came from: return addresses inside the exe, nearest first.
unsafe fn callers() -> String {
    let mut f = [0usize; 24]; let n = RtlCaptureStackBackTrace(1, 24, f.as_mut_ptr(), std::ptr::null_mut()) as usize; let b = GetModuleHandleW(std::ptr::null()) as usize;
    f[..n].iter().filter(|&&a| a > b && a < b + 0x11b9e00).take(4).map(|a| format!("{:#x}", a - b)).collect::<Vec<_>>().join(" < ")
}
