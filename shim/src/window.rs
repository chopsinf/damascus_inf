// SPDX-License-Identifier: GPL-2.0-or-later
//! The window: whole screen or not, its size, the screen it is on, vertical sync, and who has the mouse. F10 (or a right click on the title bar) opens the menu, F11 or
//! Alt+Enter switches between whole screen and window. The mouse belongs to the game only from a click into the picture on; F10, Alt+Tab, moving or sizing the window set it free.
//! The choices are kept in user/video.txt.
use super::*; use std::sync::atomic::AtomicBool;
#[link(name = "user32")] extern "system" {
    fn SetWindowLongPtrW(h: P, i: i32, v: isize) -> isize; fn SetWindowPos(h: P, after: P, x: i32, y: i32, w: i32, t: i32, f: u32) -> i32; fn MonitorFromWindow(h: P, f: u32) -> P; fn GetMonitorInfoW(m: P, i: *mut [i32; 10]) -> i32;
    fn EnumDisplayMonitors(d: P, r: P, f: unsafe extern "system" fn(P, P, *mut [i32; 4], isize) -> i32, l: isize) -> i32; fn AdjustWindowRect(r: *mut [i32; 4], st: u32, m: i32) -> i32; fn GetWindowRect(h: P, r: *mut [i32; 4]) -> i32; fn GetForegroundWindow() -> P;
    fn CreatePopupMenu() -> P; fn AppendMenuW(m: P, f: u32, id: usize, t: *const u16) -> i32; fn TrackPopupMenu(m: P, f: u32, x: i32, y: i32, z: i32, h: P, r: P) -> i32; fn DestroyMenu(m: P) -> i32; fn GetCursorPos(p: *mut [i32; 2]) -> i32; fn PostMessageW(h: P, m: u32, w: usize, l: isize) -> i32;
    fn GetClientRect(h: P, r: *mut [i32; 4]) -> i32; fn ClientToScreen(h: P, p: *mut [i32; 2]) -> i32; fn ClipCursor(r: *const [i32; 4]) -> i32; fn LoadCursorW(i: P, n: usize) -> P; fn SetCursor(c: P) -> P; fn GetDpiForWindow(h: P) -> u32; fn SetThreadDpiAwarenessContext(c: isize) -> isize; fn SetProcessDpiAwarenessContext(c: isize) -> i32;
}
const FRAMED: u32 = 0x10CF_0000; const BARE: u32 = 0x9000_0000; const SIZES: [(i32, i32); 12] = [(1280, 720), (1280, 800), (1600, 900), (1680, 1050), (1920, 1080), (1920, 1200), (2560, 1080), (2560, 1440), (2560, 1600), (3440, 1440), (3840, 1600), (3840, 2160)];
static FULL: AtomicBool = AtomicBool::new(false); static HELD: AtomicBool = AtomicBool::new(false); static VSYNC: AtomicBool = AtomicBool::new(false); static RENEW: AtomicBool = AtomicBool::new(false); static FIT: AtomicU32 = AtomicU32::new(3);
/// The window's size when it is one (inside), and which screen.
static SIZE: std::sync::Mutex<(i32, i32, usize)> = std::sync::Mutex::new((1280, 720, 0));
pub fn held() -> bool { HELD.load(Relaxed) }
pub fn vsync() -> bool { VSYNC.load(Relaxed) }
/// Windows tells programs that do not say otherwise a smaller screen when it is set to 125 % and the like; a picture made for that fills only part of the window. Every thread that asks for sizes calls this.
pub fn real_pixels() { unsafe { SetProcessDpiAwarenessContext(-4); SetThreadDpiAwarenessContext(-4); } }
/// Where the picture (w x h) goes in the window (sw x sh): (what of the picture, where in the window), each x, y, width, height. Shape kept with bars, stretched, or the window filled and the edges cut.
pub fn fit(w: u32, h: u32, sw: u32, sh: u32) -> ([u32; 4], [u32; 4]) {
    if FIT.load(Relaxed) == 3 && sw > 0 && sh > 0 && (1.0..=4.0).contains(&(sw as f32 / sh as f32)) { return ([0, 0, w, h], [0, 0, sw, sh]) }      // the game draws it in the window's shape (view.rs)
    let (a, b) = (sw as u64 * h as u64, sh as u64 * w as u64); if w == 0 || h == 0 || a == b { return ([0, 0, w, h], [0, 0, sw, sh]) } let wide = a > b;
    match FIT.load(Relaxed) { 1 => ([0, 0, w, h], [0, 0, sw, sh]),
        2 => { let (cw, ch) = if wide { (w, (w as u64 * sh as u64 / sw as u64) as u32) } else { ((h as u64 * sw as u64 / sh as u64) as u32, h) }; ([(w - cw) / 2, (h - ch) / 2, cw, ch], [0, 0, sw, sh]) }
        _ => { let (dw, dh) = if wide { ((b / h as u64) as u32, sh) } else { (sw, (a / w as u64) as u32) }; ([0, 0, w, h], [(sw - dw) / 2, (sh - dh) / 2, dw, dh]) } }
}
/// For the log: what the renderer shows where.
pub fn shown(w: u32, h: u32, sw: u32, sh: u32) {
    static LAST: std::sync::Mutex<[u32; 5]> = std::sync::Mutex::new([0; 5]); let now = [w, h, sw, sh, FIT.load(Relaxed)]; let mut l = LAST.lock().unwrap(); if *l == now { return } *l = now; let (s, d) = fit(w, h, sw, sh);
    unsafe { let p = vk::hwnd() as P; let mut r = [0i32; 4]; GetClientRect(p, &mut r); l!("WINDOW picture {w} x {h}, of it {s:?}, to {d:?} of a surface of {sw} x {sh}; the window's inside {} x {}, scaling {} %, screens {:?}", r[2], r[3], GetDpiForWindow(p) * 100 / 96, screens()); }
}
pub fn natural() -> bool { FIT.load(Relaxed) == 3 }
/// The renderer asks once a frame: is another swapchain wanted?
pub fn renew() -> bool { RENEW.swap(false, Relaxed) }
fn file() -> String { format!("{}\\video.txt", env("D1_USER").unwrap_or(".".into())) }
fn save() { let s = SIZE.lock().unwrap(); let _ = std::fs::write(file(), format!("fullscreen {}\nwidth {}\nheight {}\nscreen {}\nvsync {}\nfit {}\nfov {}\nrate {}\nchat {}\nshapes 1\n", FULL.load(Relaxed) as u8, s.0, s.1, s.2, vsync() as u8, FIT.load(Relaxed), view::FOV.load(Relaxed), pace::wish(), chat::on() as u8)); }
unsafe fn screens() -> Vec<[i32; 4]> { unsafe extern "system" fn each(_: P, _: P, r: *mut [i32; 4], l: isize) -> i32 { (*(l as *mut Vec<[i32; 4]>)).push(*r); 1 } let mut v: Vec<[i32; 4]> = vec![]; EnumDisplayMonitors(std::ptr::null_mut(), std::ptr::null_mut(), each, &mut v as *mut _ as isize); v }
/// The mouse is the game's: hidden and kept inside. Or the person's.
unsafe fn hold(h: P, on: bool) {
    if on { let mut r = [0i32; 4]; let mut p = [0i32; 2]; GetClientRect(h, &mut r); ClientToScreen(h, &mut p); if r[2] <= 0 { return } ClipCursor(&[p[0], p[1], p[0] + r[2], p[1] + r[3]]); SetCursor(std::ptr::null_mut()); }
    else { ClipCursor(std::ptr::null()); SetCursor(LoadCursorW(std::ptr::null_mut(), 32512)); mouse::rest(); }
    if HELD.swap(on, Relaxed) != on { l!("MOUSE {}", if on { "in the game" } else { "free" }); }
}
unsafe fn place(h: P) {
    let (w, t, n) = *SIZE.lock().unwrap(); let all = screens(); let Some(s) = all.get(n).or(all.first()).copied() else { return }; let (sw, st) = (s[2] - s[0], s[3] - s[1]);
    if FULL.load(Relaxed) { SetWindowLongPtrW(h, -16, BARE as i32 as isize); SetWindowPos(h, std::ptr::null_mut(), s[0], s[1], sw, st, 0x24); }
    else { SetWindowLongPtrW(h, -16, FRAMED as isize); let mut r = [0, 0, w, t]; AdjustWindowRect(&mut r, FRAMED, 0); let (ow, ot) = ((r[2] - r[0]).min(sw), (r[3] - r[1]).min(st)); SetWindowPos(h, std::ptr::null_mut(), s[0] + (sw - ow) / 2, s[1] + (st - ot) / 2, ow, ot, 0x24); }
    RENEW.store(true, Relaxed); l!("WINDOW {} on screen {n} ({sw} x {st})", if FULL.load(Relaxed) { "fills the screen".to_string() } else { format!("{w} x {t}") });
}
/// Which screen is the window on now?
unsafe fn screen_of(h: P) -> usize { let mut i = [0i32; 10]; i[0] = 40; if GetMonitorInfoW(MonitorFromWindow(h, 2), &mut i) == 0 { return 0 } screens().iter().position(|s| s[..] == i[1..5]).unwrap_or(0) }
unsafe fn toggle(h: P) { let n = screen_of(h); SIZE.lock().unwrap().2 = n; FULL.fetch_xor(true, Relaxed); let was = held(); hold(h, false); place(h); if was { hold(h, true); } save(); }
/// A test's window: where one can watch it, on top at first, but it never becomes the active one and takes no input. Its title says whose it is.
pub unsafe fn watched(h: P) { for z in [-1isize, -2] { SetWindowPos(h, z as P, 60, 60, 1618, 947, 0x50); } }
/// At the start: as it was left, the whole screen the first time.
pub unsafe fn start(h: P) {
    FULL.store(true, Relaxed); if let Ok(t) = std::fs::read_to_string(file()) { let v = |k: &str| t.lines().find_map(|l| l.strip_prefix(k)?.trim().parse::<i32>().ok()); let mut s = SIZE.lock().unwrap();
        if let Some(x) = v("fullscreen") { FULL.store(x != 0, Relaxed); } if let (Some(w), Some(t)) = (v("width"), v("height")) { if w >= 320 && t >= 180 { s.0 = w; s.1 = t; } } if let Some(n) = v("screen") { s.2 = n.max(0) as usize; } VSYNC.store(v("vsync") == Some(1), Relaxed); FIT.store(v("fit").filter(|x| (0..4).contains(x) && (*x != 0 || v("shapes").is_some())).unwrap_or(3) as u32, Relaxed); view::FOV.store(v("fov").filter(|x| (60..=120).contains(x)).unwrap_or(0) as u32, Relaxed); chat::set(v("chat") != Some(0)); }
    place(h);
}
/// For the page in the game: whole screen, width, height, which screen, how many, vertical sync, how the picture fits.
pub unsafe fn video() -> (bool, i32, i32, usize, usize, bool, u32) { let (w, t, n) = *SIZE.lock().unwrap(); (FULL.load(Relaxed), w, t, n, screens().len(), vsync(), FIT.load(Relaxed)) }
/// The window's own thread does it (message 0x8001).
pub unsafe fn ask(what: usize, way: i32) { PostMessageW(vk::hwnd() as P, 0x8001, what, way as isize); }
unsafe fn pick(h: P, what: usize, way: i32) {
    let was = held(); match what { 0 => return toggle(h), 1 => { let all = screens(); let Some(a) = all.get(screen_of(h)).copied() else { return }; let l: Vec<_> = SIZES.iter().filter(|s| s.0 <= a[2] - a[0] && s.1 <= a[3] - a[1]).collect(); if l.is_empty() { return } let mut s = SIZE.lock().unwrap(); let i = l.iter().position(|x| (x.0, x.1) == (s.0, s.1)).map_or(0, |i| (i as i32 + way).rem_euclid(l.len() as i32) as usize); (s.0, s.1) = (l[i].0, l[i].1); drop(s); FULL.store(false, Relaxed); hold(h, false); place(h); }
        2 => { let n = screens().len().max(1) as i32; { let mut s = SIZE.lock().unwrap(); s.2 = (s.2 as i32 + way).rem_euclid(n) as usize; } hold(h, false); place(h); } 3 => FIT.store((FIT.load(Relaxed) as i32 + way).rem_euclid(4) as u32, Relaxed), 6 => pace::next(way), 5 => { let now = view::FOV.load(Relaxed); let i = view::FOVS.iter().position(|x| *x == now).unwrap_or(1) as i32; view::FOV.store(view::FOVS[(i + way).rem_euclid(view::FOVS.len() as i32) as usize], Relaxed); l!("VIEW field of view {}", view::FOV.load(Relaxed)); } 4 => { VSYNC.fetch_xor(true, Relaxed); RENEW.store(true, Relaxed); } 7 => { chat::set(!chat::on()); l!("CHAT switched {}", if chat::on() { "on" } else { "off" }); } _ => {} } save(); if was { hold(h, true); }
}
unsafe fn menu(h: P) {
    let was = held(); hold(h, false); let m = CreatePopupMenu(); let (w, t, n) = *SIZE.lock().unwrap(); let all = screens(); let full = FULL.load(Relaxed); let here = screen_of(h);
    let add = |id: usize, on: bool, x: String| { AppendMenuW(m, if on { 8 } else { 0 }, id, super::w(&x).as_ptr()); }; let line = || { AppendMenuW(m, 0x800, 0, std::ptr::null()); };
    add(1, full, "Full screen\tF11".into()); for (i, s) in SIZES.iter().enumerate() { if all.get(here).is_some_and(|a| s.0 <= a[2] - a[0] && s.1 <= a[3] - a[1]) { add(200 + i, !full && *s == (w, t), format!("Window {} x {}", s.0, s.1)); } }
    if all.len() > 1 { line(); for (i, a) in all.iter().enumerate() { add(30 + i, i == here, format!("Screen {} ({} x {})", i + 1, a[2] - a[0], a[3] - a[1])); } } line();
    for (i, x) in ["Picture: keep its shape (bars)", "Picture: stretch to fill", "Picture: fill, cut the edges", "Picture: fill, see more"].iter().enumerate() { add(50 + i, FIT.load(Relaxed) == i as u32, x.to_string()); } line(); add(2, vsync(), "Vertical sync".into()); line(); add(3, false, format!("Mouse faster (now {:.2})\tPage Up", mouse::sens())); add(4, false, "Mouse slower\tPage Down".into()); line(); let b = bots(); let sub = CreatePopupMenu(); for (i, x) in ["Off", "Easy", "Casual", "Good", "Very good", "Merciless"].iter().enumerate() { AppendMenuW(sub, if b == i { 8 } else { 0 }, 40 + i, super::w(x).as_ptr()); } AppendMenuW(m, 0x10, sub as usize, super::w(if b == 0 { "Bots (off)" } else { "Bots (on)" }).as_ptr()); let sub = CreatePopupMenu(); let f = teams::wish(); for (i, x) in ["Either side", "With me", "Against me"].iter().enumerate() { AppendMenuW(sub, if f == i { 8 } else { 0 }, 60 + i, super::w(x).as_ptr()); } AppendMenuW(m, 0x10, sub as usize, super::w(["Friend (either side)", "Friend (with me)", "Friend (against me)"][f]).as_ptr()); add(7, false, "Controls...\tF9".into()); if report::on() { add(8, false, "Keep this moment for a report\tF8".into()); } add(5, false, "Back to the game".into()); add(6, false, "Close the game".into()); let _ = n;
    let mut p = [0i32; 2]; GetCursorPos(&mut p); let id = TrackPopupMenu(m, 0x100, p[0], p[1], 0, h, std::ptr::null_mut()) as usize; DestroyMenu(m);
    match id { 1 => return toggle(h), 2 => { VSYNC.fetch_xor(true, Relaxed); RENEW.store(true, Relaxed); } 3 => mouse::faster(1.1), 4 => mouse::faster(1.0 / 1.1), 6 => { PostMessageW(h, 0x10, 0, 0); return } 7 => return controls::open(h), 8 => report::mark(),
        200..=211 => { let mut s = SIZE.lock().unwrap(); (s.0, s.1) = SIZES[id - 200]; s.2 = here; drop(s); FULL.store(false, Relaxed); place(h); } 50..=53 => FIT.store(id as u32 - 50, Relaxed), 40..=45 => if pages::friends::on() { pages::friends::bots(id as u32 - 40) } else { set_bots(id - 40) }, 60..=62 => { let x = ["any", "with", "against"][id - 60]; let _ = std::fs::write(teams::file(), x); l!("FRIEND wanted: {x}, from the next match on"); } 30..=39 => { SIZE.lock().unwrap().2 = id - 30; place(h); } _ => {} }
    save(); if (was && (1..6).contains(&id)) || id == 5 || was && id == 8 { hold(h, true); }
}
/// How good the bots shall be, 1 to 5; 0: none. In a release (D1_PARTY=1) that is what CONNECT WITH A STAR shows, user/lineup.txt (off or not) and user/crew.txt; without it user/bots.txt, for tools/bots.py. Until 27 Dec 2026 F10 wrote bots.txt in a release as well, and nobody read it.
fn botfile() -> String { format!("{}\\bots.txt", env("D1_USER").unwrap_or(".".into())) }
pub fn set_bots(n: usize) { if pages::friends::on() { return pages::friends::good(n as u32) } let _ = std::fs::write(botfile(), n.to_string()); l!("BOTS wanted: {n}"); }
pub fn bots() -> usize { if pages::friends::on() { return if !pages::friends::any() { 0 } else { pages::friends::skill() as usize } } std::fs::read_to_string(botfile()).ok().and_then(|x| x.trim().parse().ok()).filter(|x| *x <= 5).unwrap_or(0) }
/// The window's messages; Some: dealt with, and this is the answer.
pub unsafe fn message(h: P, m: u32, wp: usize, lp: isize) -> Option<isize> {
    if held() { controls::pressed(m, wp, lp); }
    match m {
        0x104 if wp == 0x79 => { menu(h); Some(0) } 0x105 if wp == 0x79 => Some(0),                                       // F10
        0x100 if wp == 0x7a => { if lp & 0x4000_0000 == 0 { toggle(h); } Some(0) } 0x104 if wp == 0x0d => { if lp & 0x4000_0000 == 0 { toggle(h); } Some(0) }     // F11, Alt+Enter
        0x100 if wp == 0x77 => { if lp & 0x4000_0000 == 0 { report::mark(); } Some(0) }                                 // F8
        0x100 if wp == 0x78 => { hold(h, false); controls::open(h); Some(0) }                                         // F9
        0x112 if wp & 0xfff0 == 0xf100 => Some(0),                                                                       // Alt alone does not stop the game for a window menu
        0xa5 if wp == 2 => { menu(h); Some(0) } 0xa4 if wp == 2 => Some(0),                                               // right click on the title bar
        0x201 | 0x204 => { if !held() { hold(h, true); } else if m == 0x201 { pages::clicked(); } None }
        0x08 | 0x231 => { hold(h, false); None }                                                                        // another window, or this one is being moved or sized
        0x20a if pages::open() => { pages::wheel((wp >> 16) as i16 > 0); Some(0) }
        0x20a if held() => { controls::wheel((wp >> 16) as i16 > 0); Some(0) }
        0x8001 => { pick(h, wp, lp as i32); Some(0) }
        0x7e => { let was = held(); hold(h, false); let n = screens().len(); { let mut z = SIZE.lock().unwrap(); if z.2 >= n { z.2 = 0; } } place(h); if was { hold(h, true); } None }       // a screen came, went or changed its size
        0x232 => { if !FULL.load(Relaxed) { let mut r = [0i32; 4]; GetClientRect(h, &mut r); let n = screen_of(h); let mut s = SIZE.lock().unwrap(); if r[2] > 0 { *s = (r[2], r[3], n); } drop(s); save(); } None }
        0x05 if held() => { hold(h, true); None }
        0x20 if lp as u32 & 0xffff == 1 && held() => { SetCursor(std::ptr::null_mut()); Some(1) }
        _ => None }
}
