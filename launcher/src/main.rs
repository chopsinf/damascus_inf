// SPDX-License-Identifier: GPL-2.0-or-later
//! damascus_inf.exe: the one thing people click. It starts app\python\python.exe with app\tools\main.py, without a window of its own, and shows in a small window what that one prints, a line each:
//!   PROGRESS percent text | NOTE text | OPEN folder-or-address (opened after the next ERROR) | ERROR text (a box, then the end; \n in it begins a new line) | RUNNING window (the game is there: ours hides)
//!   ASK (how a new player wants to begin: the page of ask.rs; the answer goes back as a line, "new" or "ready"). D1_ASKS=1 tells main.py that this program knows the question.
//! Everything started here is in one job and ends with this program, however it ends. A second click brings the game to the front.
#![windows_subsystem = "windows"]
#![allow(clippy::missing_safety_doc)]
use std::{ffi::c_void, io::{BufRead, BufReader, Read, Write}, os::windows::{ffi::OsStrExt, io::FromRawHandle}, path::{Path, PathBuf}, ptr::{null, null_mut}, sync::{atomic::{AtomicBool, AtomicUsize, Ordering::Relaxed}, Mutex}};
mod ask;
type P = *mut c_void;
#[repr(C)] struct WndClass { style: u32, proc: unsafe extern "system" fn(P, u32, usize, isize) -> isize, a: i32, b: i32, inst: P, icon: P, cursor: P, bg: P, menu: *const u16, name: *const u16 }
#[repr(C)] struct Msg { h: P, m: u32, w: usize, l: isize, t: u32, x: i32, y: i32, z: u32 }
#[repr(C)] #[derive(Clone, Copy, Default)] struct Rect { l: i32, t: i32, r: i32, b: i32 }
#[repr(C)] struct Paint { dc: P, erase: i32, r: Rect, a: i32, b: i32, c: [u8; 32] }
#[repr(C)] struct Security { size: u32, d: P, inherit: i32 }
#[repr(C)] struct Startup { cb: u32, a: [P; 3], b: [u32; 8], show: u16, c: u16, d: P, i: P, o: P, e: P }
#[repr(C)] struct Started { process: P, thread: P, pid: u32, tid: u32 }
#[link(name = "user32")] extern "system" {
    fn RegisterClassW(c: *const WndClass) -> u16; fn CreateWindowExW(ex: u32, c: *const u16, n: *const u16, st: u32, x: i32, y: i32, w: i32, h: i32, p: P, m: P, i: P, l: P) -> P; fn DefWindowProcW(h: P, m: u32, w: usize, l: isize) -> isize; fn GetMessageW(m: *mut Msg, h: P, a: u32, b: u32) -> i32; fn TranslateMessage(m: *const Msg) -> i32; fn DispatchMessageW(m: *const Msg) -> isize;
    fn PostMessageW(h: P, m: u32, w: usize, l: isize) -> i32; fn PostQuitMessage(c: i32); fn SendMessageTimeoutW(h: P, m: u32, w: usize, l: isize, f: u32, t: u32, r: *mut usize) -> isize; fn ShowWindow(h: P, c: i32) -> i32; fn SetForegroundWindow(h: P) -> i32; fn IsIconic(h: P) -> i32; fn IsWindow(h: P) -> i32; fn FindWindowW(c: *const u16, n: *const u16) -> P; fn InvalidateRect(h: P, r: *const Rect, e: i32) -> i32;
    fn BeginPaint(h: P, p: *mut Paint) -> P; fn EndPaint(h: P, p: *const Paint) -> i32; fn FillRect(dc: P, r: *const Rect, b: P) -> i32; fn DrawTextW(dc: P, t: *const u16, n: i32, r: *mut Rect, f: u32) -> i32; fn GetClientRect(h: P, r: *mut Rect) -> i32; fn AdjustWindowRectExForDpi(r: *mut Rect, st: u32, m: i32, ex: u32, dpi: u32) -> i32; fn GetDpiForSystem() -> u32; fn GetSystemMetrics(i: i32) -> i32;
    fn LoadCursorW(i: P, n: usize) -> P; fn SetWindowPos(h: P, a: P, x: i32, y: i32, w: i32, hi: i32, f: u32) -> i32; fn GetWindowRect(h: P, r: *mut Rect) -> i32; fn LoadIconW(i: P, n: usize) -> P; fn MessageBoxW(h: P, t: *const u16, c: *const u16, f: u32) -> i32;
}
#[link(name = "gdi32")] extern "system" { fn CreateSolidBrush(c: u32) -> P; fn DeleteObject(o: P) -> i32; fn SetBkMode(dc: P, m: i32) -> i32; fn SetTextColor(dc: P, c: u32) -> u32; fn SelectObject(dc: P, o: P) -> P; fn CreateFontW(h: i32, w: i32, e: i32, o: i32, weight: i32, i: u32, u: u32, s: u32, cs: u32, op: u32, cp: u32, q: u32, pf: u32, f: *const u16) -> P; fn CreateCompatibleDC(dc: P) -> P; fn CreateCompatibleBitmap(dc: P, w: i32, h: i32) -> P; fn BitBlt(d: P, x: i32, y: i32, w: i32, h: i32, s: P, a: i32, b: i32, op: u32) -> i32; fn DeleteDC(dc: P) -> i32; }
#[link(name = "shell32")] extern "system" { fn ShellExecuteW(h: P, o: *const u16, f: *const u16, a: *const u16, d: *const u16, s: i32) -> P; }
#[link(name = "kernel32")] extern "system" {
    fn GetModuleHandleW(n: *const u16) -> P; fn CreateMutexW(s: P, own: i32, n: *const u16) -> P; fn GetLastError() -> u32; fn CreateJobObjectW(s: P, n: *const u16) -> P; fn SetInformationJobObject(j: P, c: i32, i: *const c_void, n: u32) -> i32; fn AssignProcessToJobObject(j: P, p: P) -> i32; fn CreatePipe(r: *mut P, w: *mut P, s: *const Security, n: u32) -> i32; fn SetHandleInformation(h: P, m: u32, f: u32) -> i32;
    fn CreateProcessW(app: *const u16, cmd: *mut u16, a: P, b: P, inherit: i32, f: u32, env: P, dir: *const u16, s: *const Startup, o: *mut Started) -> i32; fn ResumeThread(t: P) -> u32; fn TerminateProcess(p: P, c: u32) -> i32; fn WaitForSingleObject(h: P, t: u32) -> u32; fn GetExitCodeProcess(p: P, c: *mut u32) -> i32; fn CloseHandle(h: P) -> i32;
}
const STYLE: u32 = 0x00CA_0000; const NEWS: u32 = 0x8001; const GAME: u32 = 0x8002; const ENDED: u32 = 0x8003; const QUESTION: u32 = 0x8004; const TITLE: &str = "damascus_inf";
struct Say { percent: i32, text: String, note: String }
static SAY: Mutex<Say> = Mutex::new(Say { percent: 0, text: String::new(), note: String::new() }); static PLAYS: AtomicUsize = AtomicUsize::new(0); static HIDDEN: AtomicBool = AtomicBool::new(false); static BAD: Mutex<Option<(String, String)>> = Mutex::new(None); static DPI: AtomicUsize = AtomicUsize::new(96);
fn w(s: &str) -> Vec<u16> { s.encode_utf16().filter(|c| *c != 0).chain([0]).collect() }
fn wp(p: &Path) -> Vec<u16> { p.as_os_str().encode_wide().chain([0]).collect() }
fn quiet() -> bool { std::env::var_os("D1_NOBOX").is_some() }      // a test: nobody there to press OK
fn tell(h: P, t: &str) { if quiet() { let _ = writeln!(std::io::stderr(), "BOX {t}"); return } unsafe { MessageBoxW(h, w(t).as_ptr(), w(TITLE).as_ptr(), 0x51030); } }
fn front(h: P) { unsafe { if IsIconic(h) != 0 { ShowWindow(h, 9); } SetForegroundWindow(h); } }

/// The window gets another size inside, around the same middle.
unsafe fn size(h: P, wide: i32, high: i32) {
    let dpi = DPI.load(Relaxed) as i32; let mut r = Rect { l: 0, t: 0, r: wide * dpi / 96, b: high * dpi / 96 }; AdjustWindowRectExForDpi(&mut r, STYLE, 0, 0, dpi as u32); let (w, hi) = (r.r - r.l, r.b - r.t); let mut o = Rect::default(); GetWindowRect(h, &mut o);
    SetWindowPos(h, null_mut(), (o.l + o.r - w) / 2, ((o.t + o.b - hi) / 2).max(0), w, hi, 0x14);
}
unsafe fn paint(h: P) {
    let z = |x: i32| x * DPI.load(Relaxed) as i32 / 96; let mut p: Paint = std::mem::zeroed(); let to = BeginPaint(h, &mut p); let mut r = Rect::default(); GetClientRect(h, &mut r); let dc = CreateCompatibleDC(to); let bmp = CreateCompatibleBitmap(to, r.r, r.b); let old = SelectObject(dc, bmp);
    let fill = |c: u32, r: Rect| { let b = CreateSolidBrush(c); FillRect(dc, &r, b); DeleteObject(b); }; fill(0x241c18, r); SetBkMode(dc, 1);
    let put = |t: &str, y: i32, high: i32, size: i32, weight: i32, c: u32, how: u32| { let f = CreateFontW(-z(size), 0, 0, 0, weight, 0, 0, 0, 1, 0, 0, 5, 0, w("Segoe UI").as_ptr()); let o = SelectObject(dc, f); SetTextColor(dc, c); let mut q = Rect { l: z(24), t: z(y), r: r.r - z(24), b: z(y + high) }; DrawTextW(dc, w(t).as_ptr(), -1, &mut q, how); SelectObject(dc, o); DeleteObject(f); };
    if ask::on() { ask::paint(dc, r.r, DPI.load(Relaxed) as i32); BitBlt(to, 0, 0, r.r, r.b, dc, 0, 0, 0xCC0020); SelectObject(dc, old); DeleteObject(bmp); DeleteDC(dc); EndPaint(h, &p); return }
    let s = SAY.lock().unwrap(); put("DAMASCUS_INF", 16, 30, 20, 600, 0xf0f0f0, 0x20); put(&s.text, 54, 22, 14, 400, 0xd8d8d8, 0x8820);
    let bar = Rect { l: z(24), t: z(84), r: r.r - z(24), b: z(92) }; fill(0x40342c, bar); fill(0x3c7cf0, Rect { r: bar.l + (bar.r - bar.l) * s.percent.clamp(0, 100) / 100, ..bar }); put(&s.note, 102, 40, 12, 400, 0xa8a09a, 0x8810);
    drop(s); BitBlt(to, 0, 0, r.r, r.b, dc, 0, 0, 0xCC0020); SelectObject(dc, old); DeleteObject(bmp); DeleteDC(dc); EndPaint(h, &p);
}
unsafe extern "system" fn proc(h: P, m: u32, a: usize, b: isize) -> isize {
    if ask::on() { if let Some(x) = ask::message(h, m, a, b) { return x } }
    match m {
        0x0f => { paint(h); 0 }
        QUESTION => { if HIDDEN.swap(false, Relaxed) { ShowWindow(h, if quiet() { 4 } else { 5 }); } ask::begin(h); 0 }
        0x14 => 1,
        0x02 => { PostQuitMessage(0); 0 }      // closed while it was still preparing: the job ends the rest
        NEWS => { if HIDDEN.swap(false, Relaxed) { ShowWindow(h, if quiet() { 4 } else { 5 }); } InvalidateRect(h, null(), 0); 0 }
        GAME => { let g = PLAYS.load(Relaxed) as P; if a == 0 { if !g.is_null() && !quiet() { front(g); } HIDDEN.store(true, Relaxed); ShowWindow(h, 0); return 0 }      // a: 0 the game is there; 1 a second click asks for it
            if !g.is_null() && IsWindow(g) != 0 { g as isize } else { h as isize } }
        ENDED => {
            if HIDDEN.load(Relaxed) && BAD.lock().unwrap().is_none() { PostQuitMessage(0); return 0 }
            if let Some((t, open)) = BAD.lock().unwrap().take() { tell(h, &t); if !open.is_empty() && !quiet() { ShellExecuteW(null_mut(), w("open").as_ptr(), w(&open).as_ptr(), null(), null(), 5); } } PostQuitMessage(0); 0
        }
        _ => DefWindowProcW(h, m, a, b),
    }
}
/// What main.py says, until it ends. The window is told by messages, it belongs to the first thread.
fn hear(out: impl Read, process: usize, h: usize, log: PathBuf) {
    let (mut open, mut odd) = (String::new(), Vec::<String>::new()); let post = |m| unsafe { PostMessageW(h as P, m, 0, 0) }; let mut r = BufReader::new(out); let mut l = Vec::new();
    while { l.clear(); r.read_until(b'\n', &mut l).unwrap_or(0) > 0 } {
        let t = String::from_utf8_lossy(&l); let t = t.trim_end(); let (k, x) = t.split_once(' ').unwrap_or((t, ""));
        match k {
            "PROGRESS" => { let (n, x) = x.split_once(' ').unwrap_or((x, "")); let mut s = SAY.lock().unwrap(); s.percent = n.parse().unwrap_or(s.percent); s.text = x.into(); drop(s); post(NEWS); }
            "NOTE" => { SAY.lock().unwrap().note = x.into(); post(NEWS); }
            "OPEN" => open = x.into(), "ASK" => { post(QUESTION); }
            "ERROR" => { BAD.lock().unwrap().get_or_insert((x.replace("\\n", "\n"), std::mem::take(&mut open))); }
            "RUNNING" => { PLAYS.store(x.trim().parse().unwrap_or(0), Relaxed); post(GAME); }
            _ => if !t.is_empty() { odd.push(t.into()); if odd.len() > 40 { odd.remove(0); } },
        }
    }
    let mut code = 0; unsafe { WaitForSingleObject(process as P, 5000); GetExitCodeProcess(process as P, &mut code); }
    if code != 0 { let last = odd.last().cloned().unwrap_or_default(); BAD.lock().unwrap().get_or_insert_with(|| (format!("The start went wrong, and that is our fault, not yours.\n\n{last}\n(number {code:#x})\n\nTry once more. If it stays like this, tell us these words and send us the file that opens now."), if log.exists() { log.to_string_lossy().into() } else { String::new() })); }
    post(ENDED);
}
fn main() { unsafe {
    let exe = std::env::current_exe().unwrap_or_default(); let home = exe.parent().unwrap_or(Path::new(".")).to_path_buf(); let app = home.join("app"); let python = app.join("python").join("python.exe"); let script = app.join("tools").join("main.py");
    let id = exe.to_string_lossy().to_lowercase().bytes().fold(0xcbf29ce484222325u64, |h, b| (h ^ b as u64).wrapping_mul(0x100000001b3)); let class = w(&format!("CrucibleStart{id:016x}"));      // two folders are two installs, for whoever tries a newer one beside the old
    let _one = CreateMutexW(null_mut(), 0, class.as_ptr());
    if GetLastError() == 183 {
        for _ in 0..30 { let h = FindWindowW(class.as_ptr(), null()); if !h.is_null() { let mut g = 0; SendMessageTimeoutW(h, GAME, 1, 0, 2, 2000, &mut g); if g != 0 { front(g as P); } return } std::thread::sleep(std::time::Duration::from_millis(100)); }
        return
    }
    if !python.is_file() || !script.is_file() { return tell(null_mut(), "The folder \"app\" that belongs to this program is not beside it.\n\nIf you started it from inside the zip: unpack the whole zip first (right click on it, Extract All), into a folder of its own, and start damascus_inf.exe there.\n\nIf you did that, a virus scanner may have taken something away: Windows Security, Virus & threat protection, Protection history.") }
    // the window
    let inst = GetModuleHandleW(null()); let dpi = GetDpiForSystem().max(96); DPI.store(dpi as usize, Relaxed); let z = |x: i32| x * dpi as i32 / 96; let st = STYLE; let mut r = Rect { l: 0, t: 0, r: z(480), b: z(150) }; AdjustWindowRectExForDpi(&mut r, st, 0, 0, dpi); let (cw, ch) = (r.r - r.l, r.b - r.t);
    RegisterClassW(&WndClass { style: 3, proc, a: 0, b: 0, inst, icon: LoadIconW(inst, 1), cursor: LoadCursorW(null_mut(), 32512), bg: null_mut(), menu: null(), name: class.as_ptr() }); SAY.lock().unwrap().text = "Starting ...".into();
    let h = CreateWindowExW(if quiet() { 0x0800_0000 } else { 0 }, class.as_ptr(), w(TITLE).as_ptr(), st, (GetSystemMetrics(0) - cw) / 2, (GetSystemMetrics(1) - ch) / 2, cw, ch, null_mut(), null_mut(), inst, null_mut()); ShowWindow(h, if quiet() { 4 } else { 5 });
    // the job and the program in it: stopped at its first step until it is inside, so that nothing gets away
    let job = CreateJobObjectW(null_mut(), null()); let mut limit = [0u32; 36]; limit[4] = 0x2000; SetInformationJobObject(job, 9, limit.as_ptr() as _, 144);
    let sec = Security { size: std::mem::size_of::<Security>() as u32, d: null_mut(), inherit: 1 }; let (mut rd, mut wr) = (null_mut(), null_mut()); CreatePipe(&mut rd, &mut wr, &sec, 0); SetHandleInformation(rd, 1, 0);
    let (mut from, mut answer) = (null_mut(), null_mut()); CreatePipe(&mut from, &mut answer, &sec, 0); SetHandleInformation(answer, 1, 0); ask::ANSWER.store(answer as usize, Relaxed); std::env::set_var("D1_ASKS", "1");      // before the first thread of ours
    let mut s: Startup = std::mem::zeroed(); s.cb = std::mem::size_of::<Startup>() as u32; s.b[7] = 0x100; s.i = from; s.o = wr; s.e = wr; let mut p: Started = std::mem::zeroed();
    let mut line: Vec<u16> = Vec::new(); for (i, x) in [python.as_os_str(), "-I".as_ref(), "-Xutf8".as_ref(), "-u".as_ref(), script.as_os_str()].iter().enumerate() { if i > 0 { line.push(32); } line.push(34); line.extend(x.encode_wide()); line.push(34); } line.push(0);
    if CreateProcessW(wp(&python).as_ptr(), line.as_mut_ptr(), null_mut(), null_mut(), 1, 0x0800_0004, null_mut(), wp(&app).as_ptr(), &s, &mut p) == 0 { let e = GetLastError(); return tell(h, &format!("Windows could not start app\\python\\python.exe (error {e}).\n\nMost often a virus scanner is in the way: Windows Security, Virus & threat protection, Protection history. There you see whether it was this file, and can bring it back if you trust where you got this from.")) }
    if AssignProcessToJobObject(job, p.process) == 0 { let e = GetLastError(); TerminateProcess(p.process, 1); return tell(h, &format!("Windows blocked a part of this program (error {e}). Start it with a double click in its own folder.")) }
    ResumeThread(p.thread); CloseHandle(p.thread); CloseHandle(wr); CloseHandle(from);      // ours of the writing end has to go, or the end is never heard
    let (out, process, hw, log) = (std::fs::File::from_raw_handle(rd as _), p.process as usize, h as usize, app.join("logs").join("start.txt")); std::thread::spawn(move || hear(out, process, hw, log));
    let mut m: Msg = std::mem::zeroed(); while GetMessageW(&mut m, null_mut(), 0, 0) > 0 { TranslateMessage(&m); DispatchMessageW(&m); }
    CloseHandle(job);      // and with it everything that still runs
} }
