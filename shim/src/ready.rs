// SPDX-License-Identifier: GPL-2.0-or-later
//! Programs of the game translated before it asks for them. Each new one was translated on the drawing thread, about a millisecond and a half; when a match begins or a new effect appears dozens come at once: 25 rows of them took 78 to
//! 297 ms in the user's log of 30 Dec 2026. Nearly all had been met on an earlier day and stand in recipes.bin. A thread of the lowest priority translates those at the start of the game; the drawing thread then only looks whether what the
//! translator asks about descriptors has the same answer now. D1_READY=0: off. On since 30 Dec 2026: on a fast PC the picture of 69 to 81 ms at the player's own body was gone in 2 starts of 2, there in 5 of 5 without; on a laptop no gain; 2: translate all the same and compare word by word (a test).
use super::*; use std::{collections::HashMap, sync::{Mutex, atomic::{AtomicBool, AtomicU64}}};
struct Made { input: Vec<u32>, /* question, and what of the answer counts */ asked: Vec<([u32; 6], u32)>, words: Vec<u8>, images: Vec<gcn::Res>, samplers: Vec<gcn::Res>, flat: Vec<gcn::Flat>, vsharps: Vec<u16>, deep: Vec<gcn::Deep>, outputs: u32, writes_depth: i32, flat_dwords: u32, unflat: i32 }
static BOOK: Mutex<Option<HashMap<u64, Vec<Made>>>> = Mutex::new(None); static BYTES: AtomicU64 = AtomicU64::new(0); static SEEN: [AtomicU64; 4] = [const { AtomicU64::new(0) }; 4]; // asked for, were there, microseconds spent translating, not the same
fn mode() -> u32 { static M: std::sync::OnceLock<u32> = std::sync::OnceLock::new(); *M.get_or_init(|| env("D1_READY").and_then(|x| x.parse().ok()).unwrap_or(1)) }
/// Packed: a program's words are mostly small numbers.
fn pack(w: &[u32]) -> Vec<u8> { let mut o = Vec::with_capacity(w.len() * 2); for &x in w { let mut x = x; while x > 127 { o.push(x as u8 | 128); x >>= 7; } o.push(x as u8); } o.shrink_to_fit(); o }
fn unpack(b: &[u8]) -> Vec<u32> { let mut o = Vec::with_capacity(b.len()); let (mut x, mut s) = (0u32, 0); for &c in b { x |= ((c & 127) as u32) << s; if c > 127 { s += 7; } else { o.push(x); x = 0; s = 0; } } o }
/// What the translator takes from an answer (gcn_translate.c, `image_res` and the buffer loads; it asks nowhere else): of a picture its kind and whether it holds whole numbers, of a buffer its format and order of channels. The rest, such as the address, changes from match to match.
fn counts(a: &[u32; 15]) -> u32 { if a[6] != 0 { return u32::MAX } if a[5] == 8 { let ty = match a[10] >> 28 { t if t < 8 => 9, t => t }; ty << 4 | match a[8] >> 26 & 15 { 4 => 1, 5 => 2, _ => 0 } } else { a[10] & 0x7ffff } }
/// A record of recipes.bin without the answers: words 0 to 7, the inputs, the code.
fn input(v: &[u32]) -> Option<(Vec<u32>, Vec<[u32; 15]>)> { let (n, f, a) = (*v.get(6)? as usize, *v.get(7)? as usize, *v.get(8)? as usize); if v.len() != 41 + n + f + a * 15 { return None } let mut i = v[..8].to_vec(); i.extend(&v[9..41 + n + f]); Some((i, v[41 + n + f..].chunks_exact(15).map(|x| x.try_into().unwrap()).collect())) }
unsafe fn make(input: Vec<u32>, mut log: Vec<[u32; 15]>, linear: bool) -> Option<Made> {
    let (n, f, ps) = (input[6] as usize, input[7] as usize, input[0] != 0); let asked = log.iter().map(|a| (a[..6].try_into().unwrap(), counts(a))).collect(); let code = &input[40..];
    let i = gcn::In { stage: input[0] as i32, code: code.as_ptr(), code_dwords: n, fetch: if f > 0 { code[n..].as_ptr() } else { std::ptr::null() }, fetch_dwords: f, ena: input[1], addr: input[2], cntl: input[8..40].try_into().unwrap(), desc: Some(recipes::told), ctx: &mut log as *mut _ as *mut c_void, image_base: if ps { 16 } else { 0 }, sampler_base: if ps { 48 } else { 32 }, flatten: 1, col_format: input[3], col_max: input[4], no_kill: input[5] as i32, ubo: gcn::ubo(), linear: gcn::linear(linear) };
    let mut o: Box<gcn::Out> = Box::new(std::mem::zeroed()); let r = gcn::gcn_translate(&i, &mut *o); let ok = r == 0 && !o.spirv.is_null() && o.unsupported == 0;
    let m = ok.then(|| (pack(std::slice::from_raw_parts(o.spirv, o.words)), o.images[..o.nimages as usize].to_vec(), o.samplers[..o.nsamplers as usize].to_vec(), o.flat[..o.nflat as usize].to_vec(), o.flat_vsharp[..o.nflat_vsharp as usize].to_vec(), o.deep[..o.ndeep as usize].to_vec())); let (outputs, writes_depth, flat_dwords, unflat) = (o.outputs, o.writes_depth, o.flat_dwords, o.unflat); gcn::gcn_translate_free(&mut *o);
    let (words, images, samplers, flat, vsharps, deep) = m?; Some(Made { input, asked, words, images, samplers, flat, vsharps, deep, outputs, writes_depth, flat_dwords, unflat })
}
/// Once, when the renderer has started; D1_READY_MB: no more than so much memory (256). The programs met last come first, and what is taken is given back.
pub fn start(linear: bool) {
    static RUNS: AtomicBool = AtomicBool::new(false); if mode() == 0 || RUNS.swap(true, Relaxed) { return } let most = env("D1_READY_MB").and_then(|x| x.parse().ok()).unwrap_or(256u64) << 20;
    std::thread::spawn(move || { extern "system" { fn SetThreadPriority(h: P, p: i32) -> i32; fn GetCurrentThread() -> P; } unsafe { SetThreadPriority(GetCurrentThread(), -2); } let t = std::time::Instant::now(); let mut n = 0;
        for v in recipes::programs().into_iter().rev() { if BYTES.load(Relaxed) > most { break } let Some((i, log)) = input(&v) else { continue }; let key = recipes::sum(&i); let asked: Vec<([u32; 6], u32)> = log.iter().map(|a| (a[..6].try_into().unwrap(), counts(a))).collect();
            if BOOK.lock().unwrap().as_ref().and_then(|b| b.get(&key)).is_some_and(|l| l.iter().any(|m| m.input == i && m.asked == asked)) { continue } let Some(m) = (unsafe { make(i, log, linear) }) else { continue };
            BYTES.fetch_add((m.words.len() + m.input.len() * 4) as u64, Relaxed); BOOK.lock().unwrap().get_or_insert_with(HashMap::new).entry(key).or_default().push(m); n += 1; }
        l!("READY {n} programs translated ahead in {:.1} s, {} MB", t.elapsed().as_secs_f64(), BYTES.load(Relaxed) >> 20); });
}
/// What the translator would make of this now; the words belong to `words`, so nothing of it goes to `gcn_translate_free`.
pub struct Got { pub out: Box<gcn::Out>, words: Vec<u32> }
unsafe fn find(i: &gcn::In) -> Option<Got> {
    let mut v = vec![i.stage as u32, i.ena, i.addr, i.col_format, i.col_max, i.no_kill as u32, i.code_dwords as u32, i.fetch_dwords as u32]; v.extend(i.cntl); v.extend(std::slice::from_raw_parts(i.code, i.code_dwords)); if i.fetch_dwords > 0 { v.extend(std::slice::from_raw_parts(i.fetch, i.fetch_dwords)); }
    let key = recipes::sum(&v); let ask = i.desc?; let log = &mut *(i.ctx as *mut recipes::Asked); let mut l = BOOK.lock().unwrap(); let all = l.as_mut()?.get_mut(&key)?;
    let at = all.iter().position(|m| { log.log.clear(); m.input == v && m.asked.iter().all(|(q, want)| { let r = gcn::Ref { user: q[0] as i32, nlevels: q[1] as i32, offs: [q[2], q[3], q[4]] }; let mut a = [0u32; 15]; a[..6].copy_from_slice(q); let mut d = [0u32; 8]; a[6] = (ask(i.ctx, &r, q[5] as i32, d.as_mut_ptr()) != 0) as u32; a[7..].copy_from_slice(&d); counts(&a) == *want }) });
    let Some(at) = at else { log.log.clear(); return None }; let m = all.swap_remove(at); drop(l); BYTES.fetch_sub((m.words.len() + m.input.len() * 4) as u64, Relaxed);
    let words = unpack(&m.words); let mut o: Box<gcn::Out> = Box::new(std::mem::zeroed()); o.spirv = words.as_ptr() as *mut u32; o.words = words.len(); o.images[..m.images.len()].copy_from_slice(&m.images); o.nimages = m.images.len() as i32; o.samplers[..m.samplers.len()].copy_from_slice(&m.samplers); o.nsamplers = m.samplers.len() as i32;
    o.flat[..m.flat.len()].copy_from_slice(&m.flat); o.nflat = m.flat.len() as i32; o.flat_vsharp[..m.vsharps.len()].copy_from_slice(&m.vsharps); o.nflat_vsharp = m.vsharps.len() as i32; o.deep[..m.deep.len()].copy_from_slice(&m.deep); o.ndeep = m.deep.len() as i32; o.outputs = m.outputs; o.writes_depth = m.writes_depth; o.flat_dwords = m.flat_dwords; o.unflat = m.unflat; Some(Got { out: o, words })
}
/// The drawing thread wants this program: from the book, or translated now. The last: is it to be given to `gcn_translate_free`?
pub unsafe fn translate(i: &gcn::In, plain: bool) -> (Box<gcn::Out>, i32, Option<Vec<u32>>) {
    let got = if mode() == 0 || !plain { None } else { find(i) }; let n = SEEN[0].fetch_add(1, Relaxed) + 1; SEEN[1].fetch_add(got.is_some() as u64, Relaxed); if n % 200 == 0 { l!("READY of {n} programs the game brought {} were there already; the others took {} ms; {} not the same; {} MB still lie here", SEEN[1].load(Relaxed), SEEN[2].load(Relaxed) / 1000, SEEN[3].load(Relaxed), BYTES.load(Relaxed) >> 20); }
    let now = || { let mut o: Box<gcn::Out> = Box::new(std::mem::zeroed()); let r = gcn::gcn_translate(i, &mut *o); (o, r) };
    if let Some(g) = got { if mode() == 2 { let (mut o, r) = now(); let list = |a: &gcn::Out| (a.images[..a.nimages as usize].to_vec(), a.samplers[..a.nsamplers as usize].to_vec(), a.outputs, a.flat_dwords, a.nflat, a.flat_vsharp[..a.nflat_vsharp as usize].to_vec(), a.deep[..a.ndeep as usize].to_vec(), a.writes_depth); let same = r == 0 && !o.spirv.is_null() && std::slice::from_raw_parts(o.spirv, o.words) == &g.words[..] && list(&o) == list(&g.out) && o.flat[..o.nflat as usize].iter().zip(&g.out.flat).all(|(a, b)| a.r == b.r && a.dwords == b.dwords && a.at == b.at);
            if !same { SEEN[3].fetch_add(1, Relaxed); l!("READY NOT THE SAME: a program of {} words, now {}", g.words.len(), o.words); } gcn::gcn_translate_free(&mut *o); } return (g.out, 0, Some(g.words)) }
    let t = std::time::Instant::now(); let (o, r) = now(); SEEN[2].fetch_add(t.elapsed().as_micros() as u64, Relaxed); (o, r, None)
}
#[cfg(test)] mod tests { use super::*;
    #[test] fn packed_and_back() { let w: Vec<u32> = (0..5000u32).map(|i| i.wrapping_mul(0x9E37_79B9) >> (i % 32)).chain([0, 127, 128, u32::MAX, 0x0723_0203]).collect(); assert_eq!(unpack(&pack(&w)), w); }
    #[test] fn an_address_does_not_count() { let mut a = [0u32; 15]; a[5] = 8; a[10] = 9 << 28; let was = counts(&a); a[7] = 77; a[8] = 5; assert_eq!(counts(&a), was); a[8] = 4 << 26; assert_ne!(counts(&a), was); a[6] = 1; assert_eq!(counts(&a), u32::MAX); let mut b = [0u32; 15]; b[5] = 4; b[10] = 0x0fac; let was = counts(&b); b[7] = 9; b[10] |= 1 << 20; assert_eq!(counts(&b), was); b[10] ^= 1 << 12; assert_ne!(counts(&b), was); }
}
