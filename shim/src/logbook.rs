// SPDX-License-Identifier: GPL-2.0-or-later
//! The log is written by a thread of its own: whoever has something to say only puts the line in a list, so a slow disk or a virus scanner looking at the file never holds up a picture. When the game crashes or ends,
//! everything is written at once and in order, as before. D1_LOGTHREAD=0: every thread writes for itself, as before.
use super::*; use std::sync::{Condvar, Mutex, atomic::AtomicBool}; use std::time::Duration;
static LINES: Mutex<Vec<u8>> = Mutex::new(Vec::new()); static BELL: Condvar = Condvar::new(); static RUNS: AtomicBool = AtomicBool::new(false);
/// Held from taking the lines out of the list until they are in the file: `flush` waits for it, or lines just taken would be lost with the process.
static PEN: Mutex<()> = Mutex::new(());
/// Above 0: something is going wrong or ending, write at once.
static LOUD: AtomicU32 = AtomicU32::new(0);
fn write(b: &[u8]) { let mut n = 0; unsafe { WriteFile(LOG.load(Relaxed) as P, b.as_ptr(), b.len() as u32, &mut n, std::ptr::null_mut()); } }
/// One line, with its end.
pub fn put(line: &[u8]) {
    if RUNS.load(Relaxed) && LOUD.load(Relaxed) == 0 { let mut l = LINES.lock().unwrap(); let first = l.is_empty(); l.extend_from_slice(line); drop(l); if first { BELL.notify_one(); } return }
    flush(); write(line);
}
/// What is still in the list goes into the file now. Never waits for long: at the end of the process, or in a crash, the thread that has the lock may not run any more.
pub fn flush() {
    if !RUNS.load(Relaxed) { return } let soon = |i: u32| if i > 0 { std::thread::sleep(Duration::from_millis(1)) };
    let _pen = (0..50).find_map(|i| { soon(i); PEN.try_lock().ok() }); let all = (0..50).find_map(|i| { soon(i); LINES.try_lock().ok().map(|mut l| std::mem::take(&mut *l)) }); if let Some(a) = all { if !a.is_empty() { write(&a); } }
}
/// Until this is dropped every line is written at once.
pub struct Loud; pub fn loud() -> Loud { LOUD.fetch_add(1, Relaxed); flush(); Loud }
impl Drop for Loud { fn drop(&mut self) { LOUD.fetch_sub(1, Relaxed); } }
pub fn start() {
    if env("D1_LOGTHREAD").is_some_and(|x| x == "0") { return }
    std::thread::spawn(|| { RUNS.store(true, Relaxed); loop {
        { let mut l = LINES.lock().unwrap(); while l.is_empty() { l = BELL.wait(l).unwrap(); } }
        std::thread::sleep(Duration::from_millis(2));      // what comes together is written together
        let _pen = PEN.lock().unwrap(); let all = std::mem::take(&mut *LINES.lock().unwrap()); if !all.is_empty() { write(&all); }
    } });
}
