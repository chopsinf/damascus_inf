// SPDX-License-Identifier: GPL-2.0-or-later
//! PlayStation controllers read directly (DualSense, DualSense Edge, DualShock 4; USB and Bluetooth), so nobody needs a tool that turns them into an Xbox one.
//! Layouts of the reports: the Linux driver hid-playstation. The real one, or the one a tool like DSX makes: both are the same to us.
use super::*; use std::sync::Mutex; use input::Pad;
#[link(name = "user32")] extern "system" { fn GetRawInputDeviceList(l: *mut [usize; 2], n: *mut u32, s: u32) -> u32; fn GetRawInputDeviceInfoW(h: usize, c: u32, d: *mut u16, n: *mut u32) -> u32; }
#[link(name = "kernel32")] extern "system" { fn ReadFile(h: P, b: *mut u8, n: u32, got: *mut u32, o: P) -> i32; fn CloseHandle(h: P) -> i32; }
#[link(name = "hid")] extern "system" { fn HidD_GetPreparsedData(h: P, d: *mut P) -> u8; fn HidD_FreePreparsedData(d: P) -> u8; fn HidP_GetCaps(d: P, c: *mut [u16; 32]) -> i32; fn HidD_GetFeature(h: P, b: *mut u8, n: u32) -> u8; fn HidD_SetNumInputBuffers(h: P, n: u32) -> u8; }
struct Dev { path: String, name: &'static str, pad: Pad, h: usize, ds5: bool, usb: bool, out: usize }
static DEVS: Mutex<Vec<Dev>> = Mutex::new(Vec::new());
fn kind(path: &str) -> Option<(&'static str, bool)> {
    let u = path.to_uppercase(); if !u.contains("VID_054C") && !u.contains("VID&0002054C") { return None }
    let is = |p: &str| u.contains(&format!("PID_{p}")) || u.contains(&format!("PID&{p}"));
    if is("0DF2") { Some(("DualSense Edge", true)) } else if is("0CE6") { Some(("DualSense", true)) } else if is("05C4") || is("09CC") || is("0BA0") { Some(("DualShock 4", false)) } else { None }
}
/// One report as the game's pad. None: not a report with buttons.
pub fn parse(r: &[u8], ds5: bool, usb: bool) -> Option<Pad> {
    // o: where the left stick is. full: the DualSense's own order (sticks, triggers, count, buttons); otherwise the DualShock's (sticks, buttons, triggers).
    let (o, full) = match (*r.first()?, ds5, usb) { (1, true, true) => (1, true), (0x31, true, false) => (2, true), (1, _, _) => (1, false), (0x11, false, false) => (3, false), _ => return None };
    let d = r.get(o..o + if full { 10 } else { 9 })?; let (b0, b1, b2, l2, r2) = if full { (d[7], d[8], d[9], d[4], d[5]) } else { (d[4], d[5], d[6], d[7], d[8]) };
    let hat = b0 & 15; let h = |a: [u8; 3]| a.contains(&hat); let mut p = Pad::default();
    // Up Down Left Right Menu View LS RS LB RB A B X Y; the touch pad pressed in is View as well.
    p.b = [h([7, 0, 1]), h([3, 4, 5]), h([5, 6, 7]), h([1, 2, 3]), b1 & 0x20 != 0, b1 & 0x10 != 0 || b2 & 2 != 0, b1 & 0x40 != 0, b1 & 0x80 != 0, b1 & 1 != 0, b1 & 2 != 0, b0 & 0x20 != 0, b0 & 0x40 != 0, b0 & 0x10 != 0, b0 & 0x80 != 0];
    let ax = |v: u8| ((v as f32 - 128.0) / 127.0).clamp(-1.0, 1.0); p.a = [l2 as f32 / 255.0, r2 as f32 / 255.0, ax(d[0]), -ax(d[1]), ax(d[2]), -ax(d[3])]; Some(p)
}
unsafe fn paths() -> Vec<String> {
    let mut n = 0; GetRawInputDeviceList(std::ptr::null_mut(), &mut n, 16); let mut l = vec![[0usize; 2]; n as usize + 8]; let mut n = l.len() as u32; let k = GetRawInputDeviceList(l.as_mut_ptr(), &mut n, 16); if k == u32::MAX { return vec![] }
    l[..k as usize].iter().filter(|x| x[1] as u32 == 2).filter_map(|x| { let mut b = [0u16; 512]; let mut n = 512; let k = GetRawInputDeviceInfoW(x[0], 0x2000_0007, b.as_mut_ptr(), &mut n); if k == u32::MAX || k == 0 { return None } let e = b.iter().position(|c| *c == 0)?; Some(String::from_utf16_lossy(&b[..e])) }).collect()
}
unsafe fn follow(path: String, name: &'static str, ds5: bool) {
    static TOLD: Mutex<Vec<String>> = Mutex::new(Vec::new()); let bad = -1isize as P; let no = std::ptr::null_mut();
    let mut h = CreateFileW(w(&path).as_ptr(), 0xC000_0000, 3, no, 3, 0, no); if h == bad { h = CreateFileW(w(&path).as_ptr(), 0x8000_0000, 3, no, 3, 0, no); }
    if h == bad { let e = GetLastError(); let mut t = TOLD.lock().unwrap(); if !t.contains(&path) { l!("PAD {name} is there but another program keeps it to itself ({e})"); t.push(path); } return }
    let mut d = std::ptr::null_mut(); let mut c = [0u16; 32]; if HidD_GetPreparsedData(h, &mut d) != 0 { HidP_GetCaps(d, &mut c); HidD_FreePreparsedData(d); }
    let usb = !path.to_uppercase().contains("{00001124"); if c[1] != 1 || c[0] != 5 || c[2] < 10 { CloseHandle(h); return }
    HidD_SetNumInputBuffers(h, 3); if !usb { let mut f = [0u8; 64]; f[0] = if ds5 { 5 } else { 2 }; HidD_GetFeature(h, f.as_mut_ptr(), if ds5 { 41 } else { 37 }); }      // asking for this makes it send its full reports over Bluetooth
    l!("PAD {name} connected ({})", if usb { "USB" } else { "Bluetooth" }); DEVS.lock().unwrap().push(Dev { path: path.clone(), name, pad: Pad::default(), h: 0, ds5, usb, out: c[3] as usize });
    // A handle of its own for the motors: on one handle a write would wait for the next read.
    let o = CreateFileW(w(&path).as_ptr(), 0x4000_0000, 3, no, 3, 0, no); if o != bad { if let Some(x) = DEVS.lock().unwrap().iter_mut().find(|x| x.path == path) { x.h = o as usize; } }
    let mut b = vec![0u8; c[2] as usize]; let mut n = 0;
    while ReadFile(h, b.as_mut_ptr(), b.len() as u32, &mut n, no) != 0 { if let Some(p) = parse(&b[..n as usize], ds5, usb) { if let Some(x) = DEVS.lock().unwrap().iter_mut().find(|x| x.path == path) { x.pad = p; } } }
    CloseHandle(h); let mut l = DEVS.lock().unwrap(); l.retain(|x| x.path != path); drop(l); if o != bad { CloseHandle(o); } l!("PAD {name} disconnected");
}
fn start() {
    static O: std::sync::Once = std::sync::Once::new(); O.call_once(|| { std::thread::spawn(|| { let busy: &'static Mutex<Vec<String>> = Box::leak(Box::new(Mutex::new(vec![]))); loop {
        for p in unsafe { paths() } { let Some((name, ds5)) = kind(&p) else { continue }; { let mut b = busy.lock().unwrap(); if b.contains(&p) { continue } b.push(p.clone()); } std::thread::spawn(move || { unsafe { follow(p.clone(), name, ds5) }; busy.lock().unwrap().retain(|x| *x != p); }); }
        std::thread::sleep(std::time::Duration::from_secs(2)); } }); });
}
pub fn used(p: &Pad) -> bool { p.b.contains(&true) || p.a[0] > 0.12 || p.a[1] > 0.12 || p.a[2..].iter().any(|v| v.abs() > 0.27) }
/// Which one is played with: (the path, since when another one alone is in use). An empty path is the Xbox one.
struct Turn { now: String, other: Option<(String, u64)> }
/// One controller at a time, never the sum of two: with DSX the same hands can show up twice, as the real one and as the one it makes. An Xbox one takes over at once, another only when the present one has lain still for 150 ms while it is in use.
fn choose(t: &mut Turn, all: &[(&str, Pad)], ms: u64) -> Option<Pad> {
    let find = |n: &str| all.iter().find(|x| x.0 == n); let Some(cur) = find(&t.now).or(all.first()) else { t.other = None; return None }; if cur.0 != t.now { t.now = cur.0.into(); t.other = None; }
    if used(&cur.1) { t.other = None; return Some(cur.1) }
    let Some(o) = all.iter().find(|x| x.0 != cur.0 && used(&x.1)) else { t.other = None; return Some(cur.1) };
    let since = match &t.other { Some((n, s)) if n == o.0 => *s, _ => { t.other = Some((o.0.into(), ms)); ms } };
    if o.0.is_empty() || ms - since >= 150 { t.now = o.0.into(); t.other = None; return Some(o.1) } Some(cur.1)
}
/// Are PlayStation's symbols the right ones? When such a controller is played with, or is there while a tool like DSX passes it on as an Xbox one. D1_PADLOOK=ps or xbox: always so.
pub fn playstation() -> bool {
    static ASKED: std::sync::OnceLock<Option<bool>> = std::sync::OnceLock::new(); if let Some(x) = ASKED.get_or_init(|| env("D1_PADLOOK").map(|x| x == "ps")) { return *x }
    static WHEN: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0); static IS: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false); let now = unsafe { GetTickCount64() }; if now > WHEN.load(Relaxed) + 500 { WHEN.store(now, Relaxed); if let Ok(l) = DEVS.try_lock() { IS.store(!l.is_empty(), Relaxed); } } IS.load(Relaxed)
}
static TURN: Mutex<Turn> = Mutex::new(Turn { now: String::new(), other: None });
/// What the hands do, from the Xbox controller given or a PlayStation one.
pub fn read(xbox: Option<Pad>) -> Option<Pad> {
    start(); let l = DEVS.lock().unwrap(); let mut all: Vec<(&str, Pad)> = xbox.iter().map(|p| ("", *p)).collect(); all.extend(l.iter().map(|d| (d.path.as_str(), d.pad)));
    let mut t = TURN.lock().unwrap(); let was = t.now.clone(); let r = choose(&mut t, &all, unsafe { GetTickCount64() }); if t.now != was { l!("PAD now playing with {}", l.iter().find(|d| d.path == t.now).map_or("the Xbox controller", |d| d.name)); } r
}
/// The two motors, 0 to 255, for the one that is played with. Over Bluetooth it stays still: reports there need a checksum.
pub fn rumble(big: u8, small: u8) {
    let now = TURN.lock().unwrap().now.clone(); if now.is_empty() { return } let l = DEVS.lock().unwrap(); let Some(d) = l.iter().find(|d| d.path == now && d.usb && d.h != 0) else { return };
    let mut b = vec![0u8; d.out.max(if d.ds5 { 48 } else { 32 })]; if d.ds5 { b[0] = 2; b[1] = 3; b[3] = small; b[4] = big; } else { b[0] = 5; b[1] = 1; b[4] = small; b[5] = big; } let h = d.h; drop(l);
    static LINE: Mutex<Option<std::sync::mpsc::Sender<(usize, Vec<u8>)>>> = Mutex::new(None); let mut s = LINE.lock().unwrap();      // written by a thread of its own: the game must not wait for a cable
    let tx = s.get_or_insert_with(|| { let (tx, rx) = std::sync::mpsc::channel::<(usize, Vec<u8>)>(); std::thread::spawn(move || for (h, b) in rx { let mut n = 0; unsafe { WriteFile(h as P, b.as_ptr(), b.len() as u32, &mut n, std::ptr::null_mut()); } }); tx }); let _ = tx.send((h, b));
}
#[cfg(test)] mod tests { use super::*;
    fn on(p: &Pad) -> Vec<usize> { (0..14).filter(|&i| p.b[i]).collect() }
    #[test] fn dualsense_usb() { let mut r = [0u8; 64]; r[0] = 1; for i in 1..5 { r[i] = 128; } r[8] = 8; let p = parse(&r, true, true).unwrap(); assert!(on(&p).is_empty() && !used(&p));
        r[8] = 0x20 | 1; r[9] = 0x20 | 1; r[1] = 255; r[2] = 0; r[6] = 255; let p = parse(&r, true, true).unwrap(); assert_eq!(on(&p), [0, 3, 4, 8, 10]); assert_eq!(p.a, [0.0, 1.0, 1.0, 1.0, 0.0, 0.0]); }
    #[test] fn others() { let mut r = [0u8; 78]; r[0] = 0x31; for i in 2..6 { r[i] = 128; } r[9] = 8 | 0x80; r[6] = 255; let p = parse(&r, true, false).unwrap(); assert_eq!(on(&p), [13]); assert_eq!(p.a[0], 1.0);
        let mut r = [0u8; 78]; r[0] = 0x11; for i in 3..7 { r[i] = 128; } r[7] = 8 | 0x40; r[8] = 2; let p = parse(&r, false, false).unwrap(); assert_eq!(on(&p), [9, 11]);
        let mut r = [0u8; 10]; r[0] = 1; for i in 1..5 { r[i] = 128; } r[5] = 4; r[9] = 128; let p = parse(&r, true, false).unwrap(); assert_eq!(on(&p), [1]); assert!(p.a[1] > 0.4); }
    #[test] fn one_at_a_time() { let still = Pad::default(); let mut a = still; a.b[10] = true; let mut t = Turn { now: String::new(), other: None };
        assert_eq!(choose(&mut t, &[("", still), ("ps", a)], 0), Some(still)); assert_eq!(choose(&mut t, &[("", a), ("ps", a)], 8), Some(a)); assert_eq!(choose(&mut t, &[("", a), ("ps", still)], 16), Some(a)); assert_eq!(t.now, "");      // DSX: the real one is a little earlier, the Xbox one counts
        assert_eq!(choose(&mut t, &[("", still), ("ps", a)], 100), Some(still)); assert_eq!(choose(&mut t, &[("", still), ("ps", a)], 260), Some(a)); assert_eq!(t.now, "ps"); assert_eq!(choose(&mut t, &[("ps", still)], 300), Some(still)); assert_eq!(choose(&mut t, &[], 400), None); }
}
