// SPDX-License-Identifier: GPL-2.0-or-later
//! The way into the Enclave, in the bar below the game's character page, left of the game's own hints: the D-pad with its upper arm lit, or the key, and the word. Until 1.0.0 nothing on the screen told of it. It is there exactly while the
//! button works (pages.rs character()), and a click on it works too. Drawn like wait.rs, over the game's picture.
use super::*;
const AT: [f32; 4] = [1010.0, FOOT + 4.0, 330.0, 48.0]; const RIGHT: f32 = AT[0] + AT[2] - 6.0; const MID: f32 = FOOT + 28.0; const INK: [u8; 3] = [18, 20, 24]; const DIM: [u8; 3] = [110, 116, 122];
static SINCE: Mutex<Option<std::time::Instant>> = Mutex::new(None);
type Key = (u32, bool, String, bool, usize); static MADE: Mutex<(Option<Key>, Vec<u8>, bool)> = Mutex::new((None, Vec::new(), false));
/// What pages.rs remembers of the page outlives it after a press of A on nothing and then B: the word stood in orbit for eight seconds (30 Dec 2026). So after such a B it stays away until the game writes the page's heading again.
/// (The bar's own B cannot be asked for: it is a letter of the font, laid out once; prompts::shown() knows only the round pictures one holds. With that condition the hint never came, 31 Dec 2026.)
static UNSURE: AtomicBool = AtomicBool::new(false); pub fn unsure(on: bool) { UNSURE.store(on, Relaxed); }
pub fn visible() -> bool { let on = character() && mouse::pointing() && !UNSURE.load(Relaxed); let Ok(mut s) = SINCE.lock() else { return false }; if !on { *s = None; return false } s.get_or_insert_with(std::time::Instant::now).elapsed().as_millis() > 250 }      // a moment after the page, whose bar is still coming in then
pub fn over(c: (f32, f32)) -> bool { visible() && c.0 >= AT[0] + 90.0 && c.0 < AT[0] + AT[2] && c.1 >= FOOT - 12.0 && c.1 < AT[1] + AT[3] }      // a controller's cursor stops at 996, the bar's upper edge
/// key: its name; None: a controller.
fn sheet(key: Option<&str>, hot: bool) -> Vec<Op> {
    let word = RIGHT - long("Enclave", 0); let end = word - 10.0; let mut o = vec![Op::Text(RIGHT, MID, 0, if hot { WHITE } else { FAINT }, 1, "Enclave".into())];
    match key { None => { let x = end - 24.0; o.push(Op::Box([x, MID - 4.0, 24.0, 8.0], DIM)); o.push(Op::Box([x + 8.0, MID - 4.0, 8.0, 16.0], DIM)); o.push(Op::Box([x + 8.0, MID - 13.0, 8.0, 10.0], WHITE)); }
        Some(k) => { let w = (long(k, 0) + 14.0).max(26.0); o.push(Op::Box([end - w, MID - 13.0, w, 26.0], FAINT)); o.push(Op::Text(end - w / 2.0, MID, 0, INK, 0, k.into())); } } o
}
/// As pages::picture.
pub fn picture(w: u32, h: u32, have: (u32, u32), put: impl FnOnce(&[u8]) -> bool) -> Option<([u32; 4], Vec<([f32; 4], f32)>)> {
    if !visible() { return None } let k = w as f32 / 1920.0; let [x, y, bw, bh] = AT.map(|v| (v * k).round() as u32); if x + bw > w || y + bh > h { return None } let hot = mouse::CURSOR.lock().is_ok_and(|c| over((c.0, c.1)));
    let keys = controls::keys_last(); let key: Key = (w, keys, if keys { controls::enclave() } else { String::new() }, hot, ATLAS.lock().ok()?.len()); let mut m = MADE.lock().ok()?;
    if m.0.as_ref() != Some(&key) { let ops = sheet(keys.then_some(key.2.as_str()), hot); let mut p = vec![0u8; (bw * bh * 4) as usize]; paint(&mut p, [x as i32, y as i32, bw as i32, bh as i32], k, &ATLAS.lock().ok()?, &ops); *m = (Some(key), p, false); }
    if !m.2 || have != (bw, bh) { m.2 = put(&m.1); } Some(([x, y, bw, bh], vec![([x as f32, y as f32, bw as f32, bh as f32], 1.0)]))
}
#[cfg(test)] mod tests { use super::*;
    #[test] fn stays_in_its_field() { for k in [None, Some("W"), Some("Mouse 4"), Some("Wheel down")] { for o in sheet(k, false) { if let Op::Box(r, _) = o { assert!(r[0] >= AT[0] && r[0] + r[2] <= RIGHT && r[1] >= AT[1] && r[1] + r[3] <= AT[1] + AT[3], "{k:?} {r:?}"); } } } }
}
