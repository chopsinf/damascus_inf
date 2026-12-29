// SPDX-License-Identifier: GPL-2.0-or-later
//! The keyboard's keys and the mouse's buttons in place of the controller's button icons in the game's texts, by the keys chosen under F10, Controls.
//! A button icon is one character, U+E000 and up. All text goes through two small functions of the game round FreeType's cache: which glyph is this character (exe+0x901c40, and 0x901cf0
//! for a second table), and give me the picture of this glyph (0x901d90). For an icon we give a glyph number of our own and then our own picture, drawn with Windows' fonts at the text's size.
//! Used while keyboard and mouse were used last; a text already on the screen keeps what it had. The idea is Project Tiger's (d1_kbm_prompts, d1prompts.c); the code is our own.
//! D1_PROMPTS=0 off, =codes shows each icon's number instead.
use super::*; use std::sync::Mutex; use std::sync::atomic::AtomicU64;
const OURS: u32 = 0xF800; const RESET: usize = 0xf5f5f0;
#[link(name = "gdi32")] extern "system" {
    fn CreateCompatibleDC(d: P) -> P; fn CreateDIBSection(d: P, i: *const [u32; 11], u: u32, b: *mut *mut u32, s: P, o: u32) -> P; fn SelectObject(d: P, o: P) -> P; fn DeleteObject(o: P) -> i32; fn DeleteDC(d: P) -> i32;
    fn CreateFontW(h: i32, w: i32, e: i32, o: i32, b: i32, i: u32, u: u32, s: u32, c: u32, p: u32, q: u32, k: u32, f: u32, n: *const u16) -> P; fn GetTextExtentPoint32W(d: P, t: *const u16, n: i32, s: *mut [i32; 2]) -> i32;
    fn TextOutW(d: P, x: i32, y: i32, t: *const u16, n: i32) -> i32; fn SetTextColor(d: P, c: u32) -> u32; fn SetBkMode(d: P, m: i32) -> i32; fn SetTextAlign(d: P, a: u32) -> u32; fn GdiFlush() -> i32;
}
/// FreeType's FT_BitmapGlyphRec as a 64-bit Windows program has it (long is 32 bits there).
#[repr(C)] struct Glyph { library: usize, class: usize, format: u32, advance: [i32; 2], pad: i32, left: i32, top: i32, rows: u32, width: u32, pitch: i32, pad2: i32, buffer: usize, grays: u16, mode: u8, palette_mode: u8, pad3: u32, palette: usize }
static LABELS: Mutex<Vec<String>> = Mutex::new(Vec::new()); static SEEN: [AtomicU64; 4] = [const { AtomicU64::new(0) }; 4];
fn mode() -> u8 { static M: AtomicU32 = AtomicU32::new(9); let m = M.load(Relaxed); if m != 9 { return m as u8 } let m = match env("D1_PROMPTS").as_deref() { Some("0") => 0, Some("codes") => 2, _ => 1 }; M.store(m, Relaxed); m as u8 }
/// Our glyph number for this character, if it is a button and keys are wanted.
fn ours(ch: u32) -> Option<u32> {
    let c = ch & 0xffff; if !(0xE000..0xE100).contains(&c) || mode() == 0 { return None } let i = (c - 0xE000) as usize;
    if SEEN[i / 64].fetch_or(1 << (i % 64), Relaxed) >> (i % 64) & 1 == 0 { l!("PROMPTS icon U+{c:04X}, a key: {:?}", controls::key_of(i)); }
    let t = if mode() == 2 { format!("{i:02X}") } else { controls::key_of(i)? }; let mut l = LABELS.lock().ok()?; let k = match l.iter().position(|x| *x == t) { Some(k) => k, None => { l.push(t); l.len() - 1 } }; Some(OURS + k as u32)
}
/// `texts` on the live link: which texts the game laid out in the last steps (step, text), to tell which of its screens is open.
static HEARD: Mutex<Vec<(u64, String)>> = Mutex::new(Vec::new()); pub static LISTEN: AtomicU32 = AtomicU32::new(0);
fn heard(ch: u32) { if LISTEN.load(Relaxed) == 0 { return } let n = kmd::frames(); if let (Ok(mut l), Some(c)) = (HEARD.lock(), char::from_u32(ch & 0xffff)) { if l.last().is_none_or(|x| x.0 != n) { l.push((n, String::new())); if l.len() > 90 { l.remove(0); } } let t = &mut l.last_mut().unwrap().1; if t.len() < 6000 { t.push(c); } } }
pub fn texts() -> String { LISTEN.store(1, Relaxed); let mut l = HEARD.lock().unwrap(); let r = l.iter().map(|x| format!("{}: {}", x.0, x.1.replace('\n', "/"))).collect::<Vec<_>>().join("\n"); l.clear(); if let Ok(mut b) = BYFONT.lock() { for (f, m, t) in b.iter() { l!("FONTS font {f} map {m}: {}", t.replace('\n', "/")); } b.clear(); } if let Ok(mut a) = ASKED.lock() { a.clear(); } for x in r.lines() { l!("TEXTS {x}"); } format!("{} characters, in the log", r.len()) }
/// With `texts` listening: which font writes what (font, map, text), and which sizes and flags the pictures are asked for with.
static BYFONT: Mutex<Vec<(u16, i32, String)>> = Mutex::new(Vec::new()); static ASKED: Mutex<Vec<(u16, u16, u32)>> = Mutex::new(Vec::new());
fn byfont(font: u16, map: i32, ch: u32) { if LISTEN.load(Relaxed) == 0 { return } if let (Ok(mut l), Some(c)) = (BYFONT.lock(), char::from_u32(ch & 0xffff)) { match l.iter_mut().find(|x| x.0 == font && x.1 == map) { Some(x) => if x.2.len() < 1500 { x.2.push(c) }, None => l.push((font, map, c.to_string())) } } }
unsafe fn asked(font: u16, size: u16, flags: u32, g: u32, out: usize) { if LISTEN.load(Relaxed) == 0 { return } let Ok(mut l) = ASKED.lock() else { return }; if l.contains(&(font, size, flags)) || l.len() > 200 { return } l.push((font, size, flags)); if out != 0 { let r = &*(out as *const Glyph); l!("FONTS picture: font {font} size {size} flags {flags:#x} glyph {g} format {:#x} mode {} {}x{} top {} go {}", r.format, r.mode, r.width, r.rows, r.top, r.advance[0] as f32 / 65536.0); } }
type Look = unsafe extern "system" fn(usize, usize, i32, u32, *mut u32) -> i32; type Pic = unsafe extern "system" fn(usize, *const [usize; 4], u32, u32, *mut usize, *mut usize) -> i32;
unsafe fn base() -> usize { GetModuleHandleW(std::ptr::null()) as usize }
unsafe fn look(this: usize, table: usize, f: usize, font: u16, map: i32, ch: u32, out: *mut u32) -> u8 {
    let ch = user::sign(ch).unwrap_or(ch);      // a sign in somebody's gamertag
    let c = *((this + table) as *const usize); if c == 0 { return 0 } heard(ch); if table == 8 { byfont(font, map, ch); } if LISTEN.load(Relaxed) == 2 { l!("LETTER font {font} table {table:#x} {ch:#x} {:?}", char::from_u32(ch & 0xffff)); } let ch = pages::heard(ch, font, map).or(if table == 8 { pages::hint(ch, font) } else { None }).unwrap_or(ch); if table == 8 { CACHE.store(this, Relaxed); } let g = ours(ch); let ch = if g.is_some() { 'M' as u32 } else { ch };      // any letter: it finds the text's own font, for the height of the line
    let f: Look = std::mem::transmute(base() + f); let id = 0xffff_0000usize | font as usize; let mut e = f(c, id, map, ch, out);
    if e == 0x40 { let r: unsafe extern "system" fn(usize) = std::mem::transmute(base() + RESET); r(*(this as *const usize)); e = f(*((this + table) as *const usize), id, map, ch, out); }
    if e == 0 { if let Some(g) = g { *out = g; } }
    // no such letter in the game's font: drawn by Windows
    if table == 8 && mode() != 0 && g.is_none() && ch > 0xa0 && (e != 0 || *out == 0) && !(0xd800..0xf900).contains(&ch) && ch < 0xfff0 { let c = *((this + table) as *const usize);
        if let Some(x) = char::from_u32(ch) { if f(c, id, map, 'M' as u32, out) == 0 { if let Ok(mut l) = LABELS.lock() { let t = format!("\u{1}{x}"); let k = l.iter().position(|x| *x == t).unwrap_or_else(|| { l.push(t); l.len() - 1 }); *out = OURS + k as u32; return 1 } } } }
    (e == 0) as u8
}
unsafe extern "system" fn look_a(this: usize, font: u16, map: i32, ch: u32, _unused: usize, out: *mut u32) -> u8 { look(this, 8, 0xf5fcd0, font, map, ch, out) }
unsafe extern "system" fn look_b(this: usize, font: u16, map: i32, ch: u32, out: *mut u32) -> u8 { look(this, 0x10, 0xf60000, font, map, ch, out) }
unsafe extern "system" fn picture(this: usize, fs: *const [u16; 2], g: u32, flags: u32, _unused: usize, out: *mut usize, node: *mut usize) -> u8 {
    let c = *((this + 0x18) as *const usize); if c == 0 { return 0 } let [font, size] = *fs; if let Some(x) = pages::wanted(font) { gather(this, x, flags); } if font == 5 && BIG.lock().is_ok_and(|b| b.is_none()) { if let Some(m) = pages::map() { if let Some(l) = take(this, (5, m, 64), flags) { *BIG.lock().unwrap() = Some(l); } } } let mine = g.checked_sub(OURS).filter(|k| LABELS.lock().is_ok_and(|l| (*k as usize) < l.len())); let g = if mine.is_some() { 0 } else { g };      // 0: a glyph every font has, for the cache's own counting
    // A letter this font lacks: the main font (5) has it more often than not. Left to itself the game takes it there too, but tears the line apart in some fields (names on the small scoreboard, 26 Dec 2026).
    let (font, g, mine) = match mine.and_then(|k| LABELS.lock().ok()?.get(k as usize)?.strip_prefix('\u{1}')?.chars().next()) { Some(x) => { let o = CACHE.load(Relaxed); let chars = if o == 0 { 0 } else { *((o + 8) as *const usize) }; let look: Look = std::mem::transmute(base() + 0xf5fcd0); let mut n = 0u32; match pages::map() { Some(m) if chars != 0 && look(chars, 0xffff_0005, m, x as u32, &mut n) == 0 && n != 0 => (5, n, None), _ => (font, g, mine) } } None => (font, g, mine) };
    let s = [0xffff_0000usize | font as usize, (size as usize) << 32, 1, 0]; let f: Pic = std::mem::transmute(base() + 0xf60700);
    let mut e = f(c, &s, flags, g, out, node); if e == 0x40 { let r: unsafe extern "system" fn(usize) = std::mem::transmute(base() + RESET); r(*(this as *const usize)); e = f(*((this + 0x18) as *const usize), &s, flags, g, out, node); }
    if e == 0 { asked(font, size, flags, g, *out); if let Some(k) = mine { *out = drawn(k as usize, size as i32, *out); } } (e == 0) as u8
}
static CACHE: AtomicUsize = AtomicUsize::new(0);
/// The letters from space to ~, and from U+00A0 to U+017E, of one of the game's fonts, for our own pages: asked for the way the game does, on its own thread, and copied.
unsafe fn gather(this: usize, (font, map, size): (u16, i32, i32), flags: u32) { if let Some(l) = take(this, (font, map, size), flags) { pages::letters(font, size, l); } }
/// The same letters large, for the names on the keys at any size.
static BIG: Mutex<Option<Vec<Option<pages::Letter>>>> = Mutex::new(None);
unsafe fn take(this: usize, (font, map, size): (u16, i32, i32), flags: u32) -> Option<Vec<Option<pages::Letter>>> {
    l!("PROMPTS font {font} is loaded with {flags:#x}");
    let o = CACHE.load(Relaxed); if o == 0 { return None } let (chars, pics) = (*((o + 8) as *const usize), *((this + 0x18) as *const usize)); if chars == 0 || pics == 0 { return None } let id = 0xffff_0000usize | font as usize; let f: Look = std::mem::transmute(base() + 0xf5fcd0); let q: Pic = std::mem::transmute(base() + 0xf60700);
    if std::env::var_os("D1_COVER").is_some() { let mut o = String::new(); let mut from = None; for c in 0x20..=0x10000u32 { let mut g = 0u32; let has = c < 0x10000 && f(chars, id, map, c, &mut g) == 0 && g != 0; match (has, from) { (true, None) => from = Some(c), (false, Some(a)) => { o += &format!("{a:04x}-{:04x}\n", c - 1); from = None; } _ => {} } } let _ = std::fs::write(format!("cover-{font}.txt"), o); }      // which letters the game's font has
    { let mut l = vec![None; 95 + 223]; for (i, x) in l.iter_mut().enumerate() { let mut g = 0u32; if f(chars, id, map, if i < 95 { 32 } else { 65 } + i as u32, &mut g) != 0 || g == 0 && i > 94 { continue } let (mut out, mut node) = (0usize, 0usize); if q(pics, &[id, (size as usize) << 32, 1, 0], flags, g, &mut out, &mut node) != 0 || out == 0 { continue }
            let r = &*(out as *const Glyph); if r.format != 0x62697473 || r.rows > 200 || r.width > 200 { continue } let (w, h) = (r.width as i32, r.rows as i32); let mut p = vec![0u8; (w * h) as usize]; for y in 0..h { for x in 0..w { let at = r.buffer as isize + y as isize * r.pitch as isize; p[(y * w + x) as usize] = if r.mode == 1 { (*((at + x as isize / 8) as *const u8) >> (7 - x % 8) & 1) * 255 } else { *((at + x as isize) as *const u8) }; } }
            *x = Some(pages::Letter { w, h, left: r.left, top: r.top, go: r.advance[0] as f32 / 65536.0, px: p }); }
        Some(l) }
}
/// A word in the game's font at this size: width, and how much of each point it covers, `h` high with the capitals in the middle. None: the font is not there yet, or a letter is not in it.
fn word(t: &str, em: f32, h: i32) -> Option<(i32, Vec<f32>)> {
    let b = BIG.lock().ok()?; let b = b.as_ref()?; let l: Vec<&pages::Letter> = t.chars().map(|c| b.get((c as usize).checked_sub(32)?)?.as_ref()).collect::<Option<_>>()?; let k = 64.0 / em; let wide = l.iter().map(|x| x.go).sum::<f32>() / k; let w = wide.ceil() as i32; let mut o = vec![0f32; (w * h).max(0) as usize];
    let cap = b.get(72 - 32)?.as_ref()?.top as f32; let mut at = 0.0f32; let n = 4;      // H: how high a capital is
    for x in l { for py in 0..h { for px in 0..w { let mut s = 0.0; for j in 0..n { for i in 0..n { let u = (px as f32 + (i as f32 + 0.5) / n as f32) * k - at - x.left as f32; let v = (py as f32 + (j as f32 + 0.5) / n as f32 - h as f32 / 2.0) * k - cap / 2.0 + x.top as f32; if u >= 0.0 && v >= 0.0 && u < x.w as f32 && v < x.h as f32 { s += x.px[(v as i32 * x.w + u as i32) as usize] as f32 / 255.0; } } } let q = &mut o[(py * w + px) as usize]; *q = (*q + s / (n * n) as f32).min(1.0); } } at += x.go; } Some((w, o))
}
/// Distance to one of the PlayStation controller's symbols, about 1 high and in the middle of (0, 0); below 0 on its line.
fn symbol(c: char, x: f32, y: f32) -> f32 {
    let t = 0.075; let line = |ax: f32, ay: f32, bx: f32, by: f32| { let (px, py, dx, dy) = (x - ax, y - ay, bx - ax, by - ay); let k = ((px * dx + py * dy) / (dx * dx + dy * dy)).clamp(0.0, 1.0); (px - dx * k).hypot(py - dy * k) };
    match c { 'x' => line(-0.36, -0.36, 0.36, 0.36).min(line(-0.36, 0.36, 0.36, -0.36)) - t, 'o' => (x.hypot(y) - 0.42).abs() - t, 's' => round(x, y, 0.38, 0.38, 0.02).abs() - t, 't' => line(0.0, -0.46, 0.46, 0.32).min(line(0.46, 0.32, -0.46, 0.32)).min(line(-0.46, 0.32, 0.0, -0.46)) - t,
        'm' => line(-0.34, -0.26, 0.34, -0.26).min(line(-0.34, 0.0, 0.34, 0.0)).min(line(-0.34, 0.26, 0.34, 0.26)) - t * 0.8, _ => round(x, y, 0.46, 0.3, 0.1).abs() - t * 0.8 }
}
/// Kept for good: the game reads a picture some frames after it asked.
unsafe fn drawn(k: usize, size: i32, like: usize) -> usize {
    static MADE: Mutex<Vec<(usize, i32, usize)>> = Mutex::new(Vec::new()); let mut m = MADE.lock().unwrap(); if let Some(x) = m.iter().find(|x| x.0 == k && x.1 == size) { return x.2 }
    let t = LABELS.lock().unwrap()[k].clone(); let r = &*(like as *const Glyph); l!("PROMPTS draws {t:?} at {size}; the font's own: format {:x} advance {:?} left {} top {} {}x{} pitch {} mode {}", r.format, r.advance, r.left, r.top, r.width, r.rows, r.pitch, r.mode);
    if let Some(c) = t.strip_prefix('\u{1}').and_then(|t| t.chars().next()) { let l = foreign(c, size); let g = Glyph { library: r.library, class: r.class, format: 0x62697473, advance: [(l.go * 65536.0) as i32, 0], pad: 0, left: l.left, top: l.top, rows: l.h as u32, width: l.w as u32, pitch: l.w, pad2: 0, buffer: l.px.as_ptr() as usize, grays: 256, mode: 2, palette_mode: 0, pad3: 0, palette: 0 }; let p = Box::leak(Box::new(g)) as *const Glyph as usize; m.push((k, size, p)); return p }
    let (w, h, b) = cap(&t, size.max(4)); let side = (size as f32 * 0.07).round() as i32; let g = Glyph { library: r.library, class: r.class, format: 0x62697473, advance: [if t == "#" || t == "@" { 0 } else { (w + 2 * side) << 16 }, 0], pad: 0, left: side, top: (size as f32 * 0.36 + h as f32 / 2.0).round() as i32, rows: h as u32, width: w as u32, pitch: w, pad2: 0, buffer: Box::leak(b.into_boxed_slice()).as_ptr() as usize, grays: 256, mode: 2, palette_mode: 0, pad3: 0, palette: 0 };
    let p = Box::leak(Box::new(g)) as *const Glyph as usize; if BIG.lock().is_ok_and(|b| b.is_some()) { m.push((k, size, p)); } p
}
/// A letter the game's fonts do not have, at their size, by Windows (Segoe UI and whatever it falls back to). Kept for good: there are few.
pub fn foreign(c: char, size: i32) -> &'static pages::Letter {
    static HAVE: Mutex<Vec<(char, i32, &'static pages::Letter)>> = Mutex::new(Vec::new()); let mut have = HAVE.lock().unwrap(); if let Some(x) = have.iter().find(|x| x.0 == c && x.1 == size) { return x.2 }
    let mut u = [0u16; 2]; let u = c.encode_utf16(&mut u); let size = size.max(4); let (base, h) = ((size as f32 * 1.1) as i32, (size as f32 * 1.5) as i32); let pad = size / 4 + 1; let mut l = pages::Letter { w: 1, h: 1, left: 0, top: 0, go: size as f32 * 0.5, px: vec![0] };
    unsafe { let d = CreateCompatibleDC(std::ptr::null_mut()); let f = CreateFontW(-size, 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, 4, 0, w("Segoe UI").as_ptr()); let old = SelectObject(d, f); let mut z = [0i32; 2]; GetTextExtentPoint32W(d, u.as_ptr(), u.len() as i32, &mut z);
        let wd = z[0].clamp(1, size * 3) + 2 * pad; let mut bits: *mut u32 = std::ptr::null_mut(); let bmp = CreateDIBSection(d, &[40, wd as u32, (-h) as u32, 1 | 32 << 16, 0, 0, 0, 0, 0, 0, 0], 0, &mut bits, std::ptr::null_mut(), 0);
        if !bmp.is_null() && !bits.is_null() { let was = SelectObject(d, bmp); SetBkMode(d, 1); SetTextColor(d, 0xffffff); SetTextAlign(d, 24); TextOutW(d, pad, base, u.as_ptr(), u.len() as i32); GdiFlush();
            l = pages::Letter { w: wd, h, left: -pad, top: base, go: z[0].max(1) as f32, px: (0..(wd * h) as usize).map(|i| (*bits.add(i) >> 8 & 0xff) as u8).collect() }; SelectObject(d, was); DeleteObject(bmp); } SelectObject(d, old); DeleteObject(f); DeleteDC(d); }
    // only the ink: the game makes a line of text smaller until its letters' boxes fit the field
    let ink = |x: i32, y: i32| l.px[(y * l.w + x) as usize] > 8; let rows: Vec<i32> = (0..l.h).filter(|y| (0..l.w).any(|x| ink(x, *y))).collect(); let cols: Vec<i32> = (0..l.w).filter(|x| (0..l.h).any(|y| ink(*x, y))).collect();
    if let (Some(&y0), Some(&y1), Some(&x0), Some(&x1)) = (rows.first(), rows.last(), cols.first(), cols.last()) { let px = (y0..=y1).flat_map(|y| (x0..=x1).map(move |x| (x, y))).map(|(x, y)| l.px[(y * l.w + x) as usize]).collect(); l = pages::Letter { w: x1 - x0 + 1, h: y1 - y0 + 1, left: l.left + x0, top: l.top - y0, go: l.go, px }; }
    let l: &'static pages::Letter = Box::leak(Box::new(l)); have.push((c, size, l)); l
}
/// Distance to a box with round corners in the middle of (0, 0); below 0 inside.
fn round(x: f32, y: f32, w: f32, h: f32, r: f32) -> f32 { let (a, b) = (x.abs() - w + r, y.abs() - h + r); (a.max(0.0).powi(2) + b.max(0.0).powi(2)).sqrt() + a.max(b).min(0.0) - r }
/// How wide the cap is that a face button's disc turns into: the same for all, since the disc comes before the letter and does not know it.
fn wide(size: i32) -> i32 { (size as f32 * 1.42).round() as i32 }
/// The game draws A, B, X, Y, Menu and View as two characters on top of each other: a disc in the button's colour (U+E020, U+E021), which does not move the pen, then a dark disc with the letter cut out, so that the colour shines through.
/// `#` is that disc: an empty cap. `!NAME` is the letter: a cap as wide, with the name cut out. Everything else:
/// A key: a filled cap with its name cut out. A mouse button: the mouse's outline with that button filled. One byte a point.
unsafe fn cap(t: &str, size: i32) -> (i32, i32, Vec<u8>) {
    let s = size as f32; let h = (s * 0.94).round() as i32; let cover = |d: f32| (0.5 - d).clamp(0.0, 1.0); let bare = t.starts_with('!'); let t = t.trim_start_matches('!');
    if let Some(c) = t.strip_prefix('@') { let c = c.chars().next(); let r = h as f32 / 2.0; let mut o = vec![0u8; (h * h) as usize]; for y in 0..h { for x in 0..h { let (px, py) = (x as f32 + 0.5 - r, y as f32 + 0.5 - r); let d = cover(px.hypot(py) - r + if c.is_none() { 1.0 } else { 0.0 }); let k = r * 1.12; let cut = c.map_or(0.0, |c| cover(symbol(c, px / k, py / k) * k)); o[(y * h + x) as usize] = (d * (1.0 - cut) * 255.0) as u8; } } return (h, h, o) }
    if t == "#" { let w = wide(size); let mut o = vec![0u8; (w * h) as usize]; for y in 0..h { for x in 0..w { o[(y * w + x) as usize] = (cover(round(x as f32 + 0.5 - w as f32 / 2.0, y as f32 + 0.5 - h as f32 / 2.0, w as f32 / 2.0 - 1.0, h as f32 / 2.0 - 1.0, s * 0.15)) * 255.0) as u8; } } return (w, h, o) }
    if let Some(b) = match t { "LMB" => Some(-1.0f32), "RMB" => Some(1.0), "MMB" => Some(0.0), _ => None } {
        let (h, all) = if bare { ((s * 0.8).round() as i32, h) } else { (h, h) }; let w = (h as f32 * 0.72).round() as i32; let (hw, hh) = (w as f32 / 2.0, h as f32 / 2.0); let line = (s * 0.075).max(1.2); let split = -hh + h as f32 * 0.42; let mut o = vec![0u8; (w * h) as usize];
        for y in 0..h { for x in 0..w { let (px, py) = (x as f32 + 0.5 - hw, y as f32 + 0.5 - hh); let d = round(px, py, hw, hh, hw * 0.95); let edge = cover((d + line / 2.0).abs() - line / 2.0); let across = cover((py - split).abs() - line / 2.0); let middle = cover(px.abs() - line / 2.0) * cover(py - split);
            let full = if b == 0.0 { cover(round(px, py - split + h as f32 * 0.1, line * 0.9, h as f32 * 0.12, line * 0.9)) } else { cover(-px * b) * cover(py - split) }; o[(y * w + x) as usize] = (edge.max(across.max(middle).max(full) * cover(d)) * 255.0) as u8; } }
        if !bare { return (w, h, o) } let wd = wide(size); let mut q = cap("!", size).2; for y in 0..h { for x in 0..w { q[((y + (all - h) / 2) * wd + x + (wd - w) / 2) as usize] = 255 - o[(y * w + x) as usize]; } } return (wd, all, q) }
    let u: Vec<u16> = t.encode_utf16().collect(); let em = (s * match (bare, u.len()) { (_, 1) => 0.76, (true, 5..) => 0.5, _ => 0.62 }).round().max(5.0) as i32;
    if let Some((tw, ink)) = word(t, em as f32 * 1.08, h) { let wd = if bare { wide(size) } else { (tw + (s * 0.42) as i32).max(h) }; let mut o = vec![0u8; (wd * h) as usize]; let from = (wd - tw) / 2; for y in 0..h { for x in 0..wd { let i = if x >= from && x < from + tw { ink[(y * tw + x - from) as usize] } else { 0.0 }; let c = cover(round(x as f32 + 0.5 - wd as f32 / 2.0, y as f32 + 0.5 - h as f32 / 2.0, wd as f32 / 2.0, h as f32 / 2.0, s * 0.17)); o[(y * wd + x) as usize] = (c * (1.0 - i) * 255.0) as u8; } } return (wd, h, o) }
    let d = CreateCompatibleDC(std::ptr::null_mut()); let f = CreateFontW(-em, 0, 0, 0, 700, 0, 0, 0, 1, 0, 0, 4, 0, w("Segoe UI").as_ptr()); let old = SelectObject(d, f);
    let mut z = [0i32; 2]; GetTextExtentPoint32W(d, u.as_ptr(), u.len() as i32, &mut z); let wd = if bare { wide(size) } else { (z[0] + (s * 0.42) as i32).max(h) }; let mut bits: *mut u32 = std::ptr::null_mut();
    let bmp = CreateDIBSection(d, &[40, wd as u32, (-h) as u32, 1 | 32 << 16, 0, 0, 0, 0, 0, 0, 0], 0, &mut bits, std::ptr::null_mut(), 0); let mut o = vec![0u8; (wd * h) as usize];
    if !bmp.is_null() && !bits.is_null() {
        let was = SelectObject(d, bmp); SetBkMode(d, 1); SetTextColor(d, 0xffffff); TextOutW(d, (wd - z[0]) / 2, (h - z[1]) / 2, u.as_ptr(), u.len() as i32); GdiFlush();
        for y in 0..h { for x in 0..wd { let i = (y * wd + x) as usize; let ink = *bits.add(i) >> 8 & 0xff; let c = cover(round(x as f32 + 0.5 - wd as f32 / 2.0, y as f32 + 0.5 - h as f32 / 2.0, wd as f32 / 2.0, h as f32 / 2.0, s * 0.17)); o[i] = (c * (255 - ink) as f32) as u8; } }
        SelectObject(d, was); DeleteObject(bmp);
    } SelectObject(d, old); DeleteObject(f); DeleteDC(d); (wd, h, o)
}
pub unsafe fn install() {
    if mode() == 0 { return } let b = base(); const A: [u8; 10] = [0x48, 0x89, 0x5c, 0x24, 0x18, 0x48, 0x89, 0x6c, 0x24, 0x20]; const B: [u8; 5] = [0x48, 0x89, 0x5c, 0x24, 0x10]; const C: [u8; 7] = [0x4c, 0x8b, 0xdc, 0x49, 0x89, 0x6b, 0x18];
    if *((b + 0x901c40) as *const [u8; 10]) != A || *((b + 0x901cf0) as *const [u8; 5]) != B || *((b + 0x901d90) as *const [u8; 7]) != C { return l!("PROMPTS: unexpected game code, the controller's icons stay") }
    for (at, f) in [(0x901c40, look_a as *const () as usize), (0x901cf0, look_b as *const () as usize), (0x901d90, picture as *const () as usize)] { gamelog::detour(at, f); } l!("PROMPTS keys in place of buttons");
}

// ---- buttons that are pictures ----
/// The ring one holds a button in ("Heavy Ammo", "Revive!") draws the button as a small picture. Known by its look: corners empty, the rest a black disc
/// with one letter in the button's colour, A green, B red, X blue, Y yellow (seen: X, 42 by 42, sum f5fca6..).
fn face(n: u32, px: &[u8]) -> Option<usize> {
    if !(28..=96).contains(&n) { return None } let n = n as usize; let at = |x: usize, y: usize| &px[(y * n + x) * 4..(y * n + x) * 4 + 4]; if [(0, 0), (n - 1, 0), (0, n - 1), (n - 1, n - 1)].iter().any(|p| at(p.0, p.1)[3] > 20) { return None }
    let (mut disc, mut dark, mut ink, mut c) = (0, 0, 0, [0u32; 3]); let m = n as f32 / 2.0;
    for y in 0..n { for x in 0..n { if (x as f32 + 0.5 - m).hypot(y as f32 + 0.5 - m) > m * 0.86 { continue } let p = at(x, y); if p[3] < 200 { return None } disc += 1; let (hi, lo) = (p[0].max(p[1]).max(p[2]), p[0].min(p[1]).min(p[2])); if hi < 40 { dark += 1; } else if hi - lo > 50 { ink += 1; for i in 0..3 { c[i] += p[i] as u32; } } } }
    if dark * 100 < disc * 50 || ink * 100 < disc * 8 || (dark + ink) * 100 < disc * 80 { return None } let [r, g, b] = c; Some(if b > r && b > g { 2 } else if g > r * 3 / 2 { 0 } else if r > g * 2 { 1 } else { 3 })
}
/// Sums of the raw memory that turned out to be buttons, and which: A, B, X, Y. SHOWN: when each was last on the screen (vk.rs asks about every small picture once a frame).
static RAW: Mutex<Vec<(u64, usize)>> = Mutex::new(Vec::new()); static SHOWN: [AtomicU64; 4] = [const { AtomicU64::new(0) }; 4];
pub fn is_button(raw: u64) -> bool { let Some(i) = RAW.lock().ok().and_then(|l| l.iter().find(|x| x.0 == raw).map(|x| x.1)) else { return false }; SHOWN[i].store(unsafe { GetTickCount64() }, Relaxed); true }
/// Is the game asking right now to hold this button (0 A, 1 B, 2 X, 3 Y)? The Ghost's "Go to Orbit" is a held Y.
pub fn shown(icon: usize) -> bool { let t = SHOWN[icon].load(Relaxed); t != 0 && unsafe { GetTickCount64() } < t + 400 }
/// Another number whenever the answer may be another.
pub fn era() -> u64 { controls::era() }
/// A small square picture on its way to the graphics card: a button becomes the key. Gives back the sum to remember. D1_BUTTONS=FOLDER writes every such picture there as SUM-SIZE.bmp, to find them.
pub unsafe fn button(raw: u64, n: u32, px: &mut [u8]) -> u64 {
    static DIR: std::sync::OnceLock<Option<String>> = std::sync::OnceLock::new();
    if let Some(d) = DIR.get_or_init(|| env("D1_BUTTONS")) { let sum = px.iter().fold(0xcbf29ce484222325u64, |h, b| (h ^ *b as u64).wrapping_mul(0x100000001b3)); let f = format!("{d}/{sum:016x}-{n}.bmp"); if !std::path::Path::new(&f).exists() { let mut o = vec![]; o.extend(b"BM"); o.extend((54 + px.len() as u32).to_le_bytes()); o.extend([0; 4]); o.extend(54u32.to_le_bytes()); o.extend(40u32.to_le_bytes()); o.extend(n.to_le_bytes()); o.extend((-(n as i32)).to_le_bytes()); o.extend([1, 0, 32, 0]); o.extend([0; 24]); for c in px.chunks_exact(4) { o.extend([c[2], c[1], c[0], c[3]]); } let _ = std::fs::write(f, o); } }
    let Some(icon) = face(n, px) else { return raw }; let raw = if let Ok(mut l) = RAW.lock() { if !l.iter().any(|x| x.0 == raw) { l.push((raw, icon)); SHOWN[icon].store(GetTickCount64(), Relaxed); l!("PROMPTS a button as a picture, {n}x{n}: {}", ["A", "B", "X", "Y"][icon]); } raw } else { raw };
    if mode() != 0 { if let Some(t) = controls::key_of(icon) { key_picture(t.trim_start_matches('!'), n, px); } } raw ^ era()
}
/// The key as a light cap with a dark name, n by n, in the place of the disc.
unsafe fn key_picture(t: &str, n: u32, px: &mut [u8]) {
    if let Some(c) = t.strip_prefix('@').and_then(|t| t.chars().next()) { let r = n as f32 / 2.0; let col = match c { 'x' => [124.0f32, 178.0, 232.0], 'o' => [255.0, 102.0, 102.0], 's' => [240.0, 130.0, 200.0], _ => [64.0, 226.0, 160.0] }; for y in 0..n { for x in 0..n { let (u, v) = (x as f32 + 0.5 - r, y as f32 + 0.5 - r); let d = (r - u.hypot(v)).clamp(0.0, 1.0); let k = r * 1.05; let i = (0.5 - symbol(c, u / k, v / k) * k).clamp(0.0, 1.0); let q = ((y * n + x) * 4) as usize; for z in 0..3 { px[q + z] = (18.0 + (col[z] - 18.0) * i) as u8; } px[q + 3] = (d * 255.0) as u8; } } return }
    let (w, h, b) = cap(t, (n as f32 * 0.8) as i32); let (mut w0, mut h0) = (w as f32, h as f32); let k = (n as f32 * 0.92 / w0.max(h0)).min(1.0); w0 *= k; h0 *= k;
    for y in 0..n { for x in 0..n { let (u, v) = ((x as f32 + 0.5 - (n as f32 - w0) / 2.0) / k, (y as f32 + 0.5 - (n as f32 - h0) / 2.0) / k); let at = |x: i32, y: i32| if x < 0 || y < 0 || x >= w || y >= h { 0.0 } else { b[(y * w + x) as usize] as f32 };
        let (a, c) = (u - 0.5, v - 0.5); let (i, j) = (a.floor(), c.floor()); let (f, g) = (a - i, c - j); let (i, j) = (i as i32, j as i32); let m = (at(i, j) * (1.0 - f) + at(i + 1, j) * f) * (1.0 - g) + (at(i, j + 1) * (1.0 - f) + at(i + 1, j + 1) * f) * g;
        let o = ((y * n + x) * 4) as usize; px[o..o + 3].fill(235); px[o + 3] = m as u8; } }
}
