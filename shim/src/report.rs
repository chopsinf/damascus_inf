// SPDX-License-Identifier: GPL-2.0-or-later
//! For the people who try the game: "Report a problem" (our page, tab 6 of pages.rs) and F8, which keeps the picture of this moment for it. Nothing here goes on a line: the page writes user/report.ask, and tools/report.py, called by
//! the program that started the game, makes a zip on this PC from it and answers in user/report.say. After a crash it does so by itself. Also here: the number of this build, how the game goes (NOW in the log), and the last words when no picture is possible.
use super::*; use std::sync::{Mutex, atomic::{AtomicBool, AtomicU64}};
/// build.rs makes the number. The words before it are what tools/report.py looks for in the finished d1shim.dll.
pub const LABEL: &str = concat!("Build ", env!("D1_BUILD")); const MARK: &str = concat!("D1BUILD ", env!("D1_BUILD"), " ");
/// Is there somebody who makes a report (tools/run.py says so)? Not for test players and test runs.
pub fn on() -> bool { env("D1_REPORT").is_some_and(|x| x == "1") }
fn file(n: &str) -> String { format!("{}\\{n}", env("D1_USER").unwrap_or(".".into())) }
pub const SORTS: [&str; 9] = ["Something else", "Picture", "Sound", "Slow or jerky", "Controls", "Connection to others", "Bots", "Match and rules", "Items and menus"];
pub const LONGEST: usize = 240;
/// What the page holds: the sentence, what it is about, the picture goes in; what came of the last one, and is one being made. Kept while the game runs, so that nobody has to write it twice.
pub struct Form { pub text: String, pub sort: usize, pub picture: bool, pub said: String, pub made: bool, pub busy: bool } pub static FORM: Mutex<Form> = Mutex::new(Form { text: String::new(), sort: 0, picture: true, said: String::new(), made: false, busy: false });
static WANT: AtomicBool = AtomicBool::new(false); static KEPT: AtomicU64 = AtomicU64::new(0);
/// How many minutes ago the kept picture was taken.
pub fn kept() -> Option<u64> { match KEPT.load(Relaxed) { 0 => None, t => Some((unsafe { GetTickCount64() } - t) / 60_000) } }
/// F8: this is the moment. The picture is taken from the next frame, before our own page and the chat are laid over it.
pub fn mark() {
    static LAST: AtomicU64 = AtomicU64::new(0); let t = unsafe { GetTickCount64() }; if !on() || t < LAST.swap(t, Relaxed) + 1000 { return }
    WANT.store(true, Relaxed); l!("REPORT this moment"); now(); chat::note("This moment is saved. Tell us what was wrong: settings, REPORT A PROBLEM.");
}
pub fn wants() -> bool { WANT.load(Relaxed) }
/// The picture (RGBA), 960 wide at most: enough to see what is meant, and small. Shrinking and writing are done aside.
pub fn picture(w: u32, h: u32, p: &[u8]) {
    WANT.store(false, Relaxed); let p = p.to_vec(); std::thread::spawn(move || { let (nw, nh, o) = shrink(w as usize, h as usize, &p, 960); let n = o.len(); let mut f = Vec::with_capacity(n + 54); f.extend(b"BM"); for x in [(n + 54) as u32, 0, 54, 40, nw as u32, (-(nh as i32)) as u32, 0x20_0001, 0, n as u32, 2835, 2835, 0, 0] { f.extend(x.to_le_bytes()); } f.extend(o);
        let to = file("report.bmp"); if std::fs::write(file("report.bmp.w"), f).and_then(|_| std::fs::rename(file("report.bmp.w"), to)).is_ok() { KEPT.store(unsafe { GetTickCount64() }.max(1), Relaxed); pages::again(); } else { l!("REPORT the picture could not be written"); } });
}
/// Smaller by the mean of the points; RGBA becomes the BGRA of a bitmap.
fn shrink(w: usize, h: usize, p: &[u8], most: usize) -> (usize, usize, Vec<u8>) {
    if w == 0 || h == 0 || p.len() < w * h * 4 { return (0, 0, vec![]) } let nw = w.min(most); let nh = (h * nw / w).max(1); let mut o = Vec::with_capacity(nw * nh * 4);
    for y in 0..nh { let (y0, y1) = (y * h / nh, ((y + 1) * h / nh).max(y * h / nh + 1)); for x in 0..nw { let (x0, x1) = (x * w / nw, ((x + 1) * w / nw).max(x * w / nw + 1)); let mut s = [0u32; 3]; for j in y0..y1 { for i in x0..x1 { let q = (j * w + i) * 4; for z in 0..3 { s[z] += p[q + z] as u32; } } } let n = ((y1 - y0) * (x1 - x0)) as u32; o.extend([(s[2] / n) as u8, (s[1] / n) as u8, (s[0] / n) as u8, 255]); } } (nw, nh, o)
}
/// The page's button. The answer comes within seconds; when nobody answers, the game was not started by our own starter.
pub fn make() {
    let ask = { let Ok(mut f) = FORM.lock() else { return }; if f.busy { return } if !on() { f.said = "Not possible: the game was not started with damascus_inf.exe.".into(); return } f.busy = true; f.made = false; f.said = "One moment ...".into(); format!("text\t{}\nsort\t{}\npicture\t{}\n", f.text.replace(['\t', '\n', '\r'], " "), SORTS[f.sort % SORTS.len()], (f.picture && kept().is_some()) as u8) };
    l!("REPORT asked for"); now(); std::thread::spawn(move || { let say = file("report.say"); let _ = std::fs::remove_file(&say); let sent = std::fs::write(file("report.ask.w"), ask).and_then(|_| std::fs::rename(file("report.ask.w"), file("report.ask"))).is_ok(); let t = std::time::Instant::now();
        let got = loop { if !sent { break None } std::thread::sleep(std::time::Duration::from_millis(100)); if let Ok(x) = std::fs::read_to_string(&say) { if x.ends_with('\n') { break Some(x) } } if t.elapsed().as_secs() > 60 { break None } };
        if let Ok(mut f) = FORM.lock() { f.busy = false; let (ok, t) = got.as_deref().and_then(|x| x.trim_end().split_once('\t')).unwrap_or(("0", "No report was made. Close the game, start it again and try once more.")); f.made = ok == "1"; f.said = t.to_string(); if f.made { f.text.clear(); KEPT.store(0, Relaxed); } } pages::again(); });
}
/// The folder with the reports, in Windows' own window. Only on a click: it comes in front of the game.
pub fn folder() { if on() { let _ = std::fs::write(file("report.ask.w"), "open\t1\n").and_then(|_| std::fs::rename(file("report.ask.w"), file("report.ask"))); } }
/// Pictures shown in each of the last seconds, the newest last.
static RATE: Mutex<Vec<u32>> = Mutex::new(Vec::new());
/// One line in the log: how it goes at this moment.
fn now() {
    extern "system" { fn K32GetProcessMemoryInfo(p: P, m: *mut [usize; 10], n: u32) -> i32; fn GetCurrentProcess() -> P; } let mut m = [0usize; 10]; m[0] = 80; unsafe { K32GetProcessMemoryInfo(GetCurrentProcess(), &mut m, 80); }
    let r = RATE.lock().map(|r| r.clone()).unwrap_or_default(); let s = gamelog::latest(); let s = s.split(' ').next().unwrap_or(""); let n = r.len().max(1) as u32;
    l!("NOW {}, {} pictures a second, the worst second {}, wanted {}, memory {} MB", if s.is_empty() { "start" } else { s }, r.iter().sum::<u32>() / n, r.iter().min().copied().unwrap_or(0), pace::rate(), m[9] >> 20);
}
/// Every fifteen seconds; and when for ten seconds no new picture has come, once: if the person has to end the game by force after that, tools/report.py knows why.
pub fn start() {
    l!("{}", MARK.trim_end()); if !on() { return } for f in ["report.ask", "report.say", "report.bmp"] { let _ = std::fs::remove_file(file(f)); }
    std::thread::spawn(|| { let (mut shown, mut frame, mut still, mut n) = (vk::SHOWN.load(Relaxed), 0, 0u32, 0u32); loop { std::thread::sleep(std::time::Duration::from_secs(1)); n += 1; let (s, f) = (vk::SHOWN.load(Relaxed), kmd::frames());
        if let Ok(mut r) = RATE.lock() { if r.len() >= 15 { r.remove(0); } r.push((s - shown).min(9999) as u32); } shown = s;
        if f == frame && f > 0 { still += 1; if still == 10 { l!("NOW stuck: no new picture for 10 seconds"); } } else { if still >= 10 { l!("NOW it goes on, after {still} seconds"); } still = 0; } frame = f; if n % 15 == 0 && still == 0 { now(); even::told(); } } });
}
/// The number the program ends with when the graphics card was lost and did not come back; tools/ready.py has the words, and the launcher shows them in its window.
pub const LOST: u32 = 0xD1D1_0004;
/// The renderer has given up: without this the game went on with nothing to see, and nobody knew why. Says so and ends; run.py knows the number. Lost on the way: every copy ends, one without a person too (tools/crew.py starts it again).
pub fn no_picture(first: bool) {
    l!("NO PICTURE: the renderer {}", if first { "did not start" } else { "could not go on" }); if !first { lost() } if !on() { return } logbook::flush();
    #[link(name = "user32")] extern "system" { fn MessageBoxW(h: P, t: *const u16, c: *const u16, f: u32) -> i32; } extern "system" { fn TerminateProcess(p: P, c: u32) -> i32; fn GetCurrentProcess() -> P; }
    let t = "The graphics card did not start, so the game has no picture.\n\nMost often the driver is too old: get the newest one from NVIDIA, AMD or Intel, restart the PC and try again. The card has to support Vulkan 1.3.";
    unsafe { MessageBoxW(std::ptr::null_mut(), w(&format!("{t}\n\nAfter OK a small report is made on this PC, in the folder logs. If you play on a star or in a friend's game, a cleaned copy goes there too.")).as_ptr(), w("damascus_inf").as_ptr(), 0x5_1010); TerminateProcess(GetCurrentProcess(), 0xD1D1_0001); }
}
fn lost() -> ! { logbook::flush(); extern "system" { fn TerminateProcess(p: P, c: u32) -> i32; fn GetCurrentProcess() -> P; } loop { unsafe { TerminateProcess(GetCurrentProcess(), LOST); } std::thread::sleep(std::time::Duration::from_secs(1)); } }
#[cfg(test)] #[test] fn smaller_by_the_mean() { let p: Vec<u8> = [[0u8, 10, 100, 9], [100, 30, 200, 9], [0, 10, 100, 9], [100, 30, 200, 9]].concat(); assert_eq!(shrink(2, 2, &p, 1), (1, 1, vec![150, 20, 50, 255])); let (w, h, o) = shrink(2560, 1080, &vec![7; 2560 * 1080 * 4], 960); assert_eq!((w, h, o.len()), (960, 405, 960 * 405 * 4)); assert_eq!(shrink(0, 0, &[], 9).0, 0); assert_eq!(shrink(2, 1, &p[..8], 960), (2, 1, vec![100, 10, 0, 255, 200, 30, 100, 255])); }
