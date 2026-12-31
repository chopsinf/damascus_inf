// SPDX-License-Identifier: GPL-2.0-or-later
//! The one question at the very first start: a Guardian of one's own from the beginning, or three finished ones. By mouse, keyboard and controller (any for XInput, and PlayStation's by raw input). Nothing is chosen by itself: no button is lit at first, there is no clock, and closing the window decides nothing (main.py then ends without having made an account).
use super::*;
#[link(name = "user32")] extern "system" { fn SetTimer(h: P, id: usize, ms: u32, f: P) -> usize; fn KillTimer(h: P, id: usize) -> i32; fn GetForegroundWindow() -> P; fn RegisterRawInputDevices(d: *const Raw, n: u32, s: u32) -> i32; fn GetRawInputData(l: isize, c: u32, d: *mut u8, n: *mut u32, head: u32) -> u32; fn GetRawInputDeviceInfoW(h: usize, c: u32, d: *mut u16, n: *mut u32) -> u32; }
#[link(name = "kernel32")] extern "system" { fn LoadLibraryExW(n: *const u16, f: P, how: u32) -> P; fn GetProcAddress(h: P, n: *const u8) -> *const c_void; fn WriteFile(h: P, b: *const u8, n: u32, done: *mut u32, o: P) -> i32; }
#[repr(C)] struct Raw { page: u16, usage: u16, flags: u32, h: P }
#[repr(C)] #[derive(Default)] struct XState { packet: u32, buttons: u16, lt: u8, rt: u8, lx: i16, ly: i16, rx: i16, ry: i16 }
pub static ANSWER: AtomicUsize = AtomicUsize::new(0); static ON: AtomicBool = AtomicBool::new(false);
/// lit: the button that is chosen, not yet taken. held: the one the mouse went down on. was: what XInput's and PlayStation's controller held last; at first everything, so that a button still held from before counts for nothing.
struct State { lit: Option<usize>, held: Option<usize>, was: [u16; 2], port: u32, next: u64 }
static STATE: Mutex<State> = Mutex::new(State { lit: None, held: None, was: [0xffff; 2], port: 9, next: 0 });
const WIDE: i32 = 600; const HIGH: i32 = 372; const CARDS: [(i32, i32); 2] = [(92, 100), (204, 100)];      // top and height of each button, in units of 96 dpi
const WORDS: [(&str, &str, &str); 2] = [
    ("New Guardian", "You make your own character and play from the first mission, at level 1. The Enclave has an item that raises it to level 40 once you are in the Tower.", "new\n"),
    ("Three finished Guardians", "A Titan, a Hunter and a Warlock at level 40, Light 400, with full gear. They fill all three character slots: delete one in the game to make your own.", "ready\n")];
const A: u16 = 0x1000; const BACK: u16 = 1 | 4; const ON_: u16 = 2 | 8;      // up or left, down or right
pub fn on() -> bool { ON.load(Relaxed) }
/// One step with keys or controller. -> what is lit now, and whether it is taken. Taking needs a lit one: the first press only lights the upper button.
fn step(lit: Option<usize>, press: u16) -> (Option<usize>, bool) {
    if press & A != 0 { return if lit.is_some() { (lit, true) } else { (Some(0), false) } }
    if press & BACK != 0 { (Some(0), false) } else if press & ON_ != 0 { (Some(if lit.is_some() { 1 } else { 0 }), false) } else { (lit, false) }
}
fn stick(x: i32, y: i32) -> u16 { if y > 60 { 1 } else if y < -60 { 2 } else if x < -60 { 4 } else if x > 60 { 8 } else { 0 } }      // -100 to 100, up is more
/// A report of a DualSense or a DualShock 4 (as shim/src/pad.rs reads them): the cross, the left stick and the button with the cross on it.
fn playstation(r: &[u8], ds5: bool, usb: bool) -> Option<u16> {
    let (o, full) = match (*r.first()?, ds5, usb) { (1, true, true) => (1, true), (0x31, true, false) => (2, true), (1, _, _) => (1, false), (0x11, false, false) => (3, false), _ => return None };
    let d = r.get(o..o + if full { 10 } else { 9 })?; let b = if full { d[7] } else { d[4] }; let hat = match b & 15 { 0 | 1 | 7 => 1, 3..=5 => 2, 6 => 4, 2 => 8, _ => 0 };
    Some(hat | stick((d[0] as i32 - 128) * 100 / 128, (128 - d[1] as i32) * 100 / 128) | if b & 0x20 != 0 { A } else { 0 })
}
unsafe fn xbox(s: &mut State) -> Option<u16> {
    static F: AtomicUsize = AtomicUsize::new(1); if F.load(Relaxed) == 1 { let l = LoadLibraryExW(w("xinput1_4.dll").as_ptr(), null_mut(), 0x800); F.store(if l.is_null() { 0 } else { GetProcAddress(l, c"XInputGetState".as_ptr() as _) as usize }, Relaxed); }
    let f = F.load(Relaxed); if f == 0 { return None } let f: unsafe extern "system" fn(u32, *mut XState) -> u32 = std::mem::transmute(f); let mut x = XState::default();
    if s.port > 3 || f(s.port, &mut x) != 0 { s.port = 9; if s.next > 0 { s.next -= 1; return None } s.next = 40; s.port = (0..4).find(|i| f(*i, &mut x) == 0)?; s.was[0] = 0xffff; }      // empty ports are slow to ask: every 40th time
    Some(x.buttons & (A | 15) | stick(x.lx as i32 / 328, x.ly as i32 / 328))
}
/// What a controller holds now: only what was not held a moment ago is a press.
unsafe fn pad(h: P, which: usize, now: u16) { let press = { let mut s = STATE.lock().unwrap(); let p = now & !s.was[which]; s.was[which] = now; p }; if press != 0 { pressed(h, press); } }
unsafe fn pressed(h: P, press: u16) { let (lit, take) = { let mut s = STATE.lock().unwrap(); let r = step(s.lit, press); s.lit = r.0; r }; if take { decide(h, lit.unwrap_or(0)); } else { InvalidateRect(h, null(), 0); } }
pub unsafe fn begin(h: P) {
    ON.store(true, Relaxed); size(h, WIDE, HIGH); SetTimer(h, 1, 25, null_mut()); let d = [Raw { page: 1, usage: 5, flags: 0, h }, Raw { page: 1, usage: 4, flags: 0, h }]; RegisterRawInputDevices(d.as_ptr(), 2, std::mem::size_of::<Raw>() as u32); InvalidateRect(h, null(), 0);
}
unsafe fn decide(h: P, i: usize) {
    if !ON.swap(false, Relaxed) { return } KillTimer(h, 1); size(h, 480, 150); let p = ANSWER.swap(0, Relaxed) as P; let mut n = 0; if !p.is_null() { WriteFile(p, WORDS[i].2.as_ptr(), WORDS[i].2.len() as u32, &mut n, null_mut()); CloseHandle(p); } InvalidateRect(h, null(), 0);
}
fn card(i: usize, wide: i32, dpi: i32) -> Rect { let z = |x: i32| x * dpi / 96; Rect { l: z(24), t: z(CARDS[i].0), r: wide - z(24), b: z(CARDS[i].0 + CARDS[i].1) } }
unsafe fn under(h: P, b: isize) -> Option<usize> { let (x, y) = ((b & 0xffff) as i16 as i32, (b >> 16 & 0xffff) as i16 as i32); let mut r = Rect::default(); GetClientRect(h, &mut r); let dpi = DPI.load(Relaxed) as i32; (0..2).find(|i| { let c = card(*i, r.r, dpi); x >= c.l && x < c.r && y >= c.t && y < c.b }) }
/// Messages while the question stands. None: as always.
pub unsafe fn message(h: P, m: u32, a: usize, b: isize) -> Option<isize> {
    match m {
        0x200 => { if let Some(i) = under(h, b) { let new = { let mut s = STATE.lock().unwrap(); s.lit.replace(i) != Some(i) }; if new { InvalidateRect(h, null(), 0); } } }
        0x201 => { let i = under(h, b); let mut s = STATE.lock().unwrap(); s.held = i; if i.is_some() { s.lit = i; } drop(s); InvalidateRect(h, null(), 0); }
        0x202 => { let i = under(h, b); let was = STATE.lock().unwrap().held.take(); if i.is_some() && i == was { decide(h, i.unwrap_or(0)); } }
        0x100 => { if b >> 30 & 1 != 0 { return Some(0) }      // held since before: the Enter that started the program is no answer
            let lit = STATE.lock().unwrap().lit; let p = match a { 0x26 | 0x25 => BACK, 0x28 | 0x27 => ON_, 9 => if lit == Some(1) { BACK } else { ON_ }, 13 | 32 => A, _ => return Some(0) }; pressed(h, p); }
        0x113 => { if GetForegroundWindow() == h { let now = { let mut s = STATE.lock().unwrap(); xbox(&mut s) }; if let Some(n) = now { pad(h, 0, n); } } else if !quiet() { STATE.lock().unwrap().was = [0xffff; 2]; } }
        0xff => { let mut l = [0u64; 64]; let mut n = 512; let k = GetRawInputData(b, 0x1000_0003, l.as_mut_ptr() as _, &mut n, 24); if k != u32::MAX && k >= 32 { let r = std::slice::from_raw_parts(l.as_ptr() as *const u8, k as usize); let word = |i: usize| u32::from_le_bytes([r[i], r[i + 1], r[i + 2], r[i + 3]]);
                if word(0) == 2 { let mut name = [0u16; 512]; let mut z = 512; GetRawInputDeviceInfoW(l[1] as usize, 0x2000_0007, name.as_mut_ptr(), &mut z); let name = String::from_utf16_lossy(&name[..(z as usize).min(512)]).to_uppercase();
                    if name.contains("VID_054C") || name.contains("VID&0002054C") { let ds5 = name.contains("0CE6") || name.contains("0DF2"); let one = &r[32..(32 + word(24) as usize).min(r.len())]; if let Some(p) = playstation(one, ds5, !name.contains("{00001124")) { pad(h, 1, p); } } } }
            return None }
        0x8010 if quiet() => pad(h, 0, a as u16),      // a test's controller: what it holds, as XInput says it
        _ => return None,
    }
    Some(0)
}
pub unsafe fn paint(dc: P, wide: i32, dpi: i32) {
    let z = |x: i32| x * dpi / 96; let s = STATE.lock().unwrap(); let fill = |c: u32, r: Rect| { let b = CreateSolidBrush(c); FillRect(dc, &r, b); DeleteObject(b); };
    let put = |t: &str, r: Rect, size: i32, weight: i32, c: u32, how: u32| { let f = CreateFontW(-z(size), 0, 0, 0, weight, 0, 0, 0, 1, 0, 0, 5, 0, w("Segoe UI").as_ptr()); let o = SelectObject(dc, f); SetTextColor(dc, c); let mut q = r; DrawTextW(dc, w(t).as_ptr(), -1, &mut q, how); SelectObject(dc, o); DeleteObject(f); };
    let line = |y: i32, high: i32| Rect { l: z(24), t: z(y), r: wide - z(24), b: z(y + high) }; put("DAMASCUS_INF", line(16, 30), 20, 600, 0xf0f0f0, 0x20); put("How do you want to begin? This is asked only once.", line(54, 24), 15, 400, 0xd8d8d8, 0x820);
    for (i, (name, what, _)) in WORDS.iter().enumerate() {
        let c = card(i, wide, dpi); let hot = s.lit == Some(i); let e = z(2); fill(if hot { 0x3c7cf0 } else { 0x40342c }, c); fill(if hot { 0x40342c } else { 0x2e2520 }, Rect { l: c.l + e, t: c.t + e, r: c.r - e, b: c.b - e });
        put(name, Rect { l: c.l + z(16), t: c.t + z(12), r: c.r - z(16), b: c.t + z(38) }, 17, 600, 0xf0f0f0, 0x820); put(what, Rect { l: c.l + z(16), t: c.t + z(42), r: c.r - z(16), b: c.b - z(6) }, 13, 400, if hot { 0xe0e0e0 } else { 0xb8b0a8 }, 0x810);
    }
    put("Click one, or use the arrow keys and Enter. Controller: D-pad and A, on PlayStation the cross button.", line(322, 36), 12, 400, 0xa8a09a, 0x810);
}
#[cfg(test)] mod tests { use super::*;
    #[test] fn nothing_is_taken_unseen() { assert_eq!(step(None, A), (Some(0), false)); assert_eq!(step(Some(0), A), (Some(0), true)); assert_eq!(step(Some(1), A), (Some(1), true)); assert_eq!(step(None, 0), (None, false)); }
    #[test] fn up_and_down() { assert_eq!(step(None, 2), (Some(0), false)); assert_eq!(step(Some(0), 2), (Some(1), false)); assert_eq!(step(Some(1), 8), (Some(1), false)); assert_eq!(step(Some(1), 1), (Some(0), false)); assert_eq!(step(Some(1), 4).0, Some(0)); }
    #[test] fn sticks() { assert_eq!([stick(0, 0), stick(0, 99), stick(0, -99), stick(-99, 0), stick(99, 0), stick(40, 40)], [0, 1, 2, 4, 8, 0]); }
    #[test] fn dualsense() { let mut r = [0u8; 64]; r[0] = 1; for i in 1..5 { r[i] = 128; } r[8] = 8; assert_eq!(playstation(&r, true, true), Some(0)); r[8] = 0x24; assert_eq!(playstation(&r, true, true), Some(A | 2)); r[8] = 8; r[2] = 0; assert_eq!(playstation(&r, true, true), Some(1));
        let mut r = [0u8; 78]; r[0] = 0x31; for i in 2..6 { r[i] = 128; } r[9] = 0x28; assert_eq!(playstation(&r, true, false), Some(A)); }
    #[test] fn dualshock() { let mut r = [0u8; 64]; r[0] = 1; for i in 1..5 { r[i] = 128; } r[5] = 0x20; assert_eq!(playstation(&r, false, true), Some(A | 1)); let mut r = [0u8; 78]; r[0] = 0x11; for i in 3..7 { r[i] = 128; } r[7] = 6; assert_eq!(playstation(&r, false, false), Some(4)); assert_eq!(playstation(&[1, 2], false, true), None); assert_eq!(playstation(&[], true, true), None); }
}
