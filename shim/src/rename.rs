// SPDX-License-Identifier: GPL-2.0-or-later
//! The player's name, changed while the game runs. The game asks the console for it once, when the player signs in, and then keeps some twenty copies, of which one is sent when joining a session (25 Dec 2026: changing them in a match
//! stays with ourselves, the others see it from the next match on). There is no single place all copies follow, so all are changed: every text that is exactly the old name, in the game's own memory.
use super::*;
#[repr(C)] struct Region { base: usize, whole: usize, how: u32, part: u32, size: usize, state: u32, now: u32, kind: u32, pad: u32 }
extern "system" { fn VirtualQuery(a: usize, r: *mut Region, n: usize) -> usize; fn ReadProcessMemory(p: P, a: usize, b: *mut u8, n: usize, got: *mut usize) -> i32; fn WriteProcessMemory(p: P, a: usize, b: *const u8, n: usize, got: *mut usize) -> i32; fn GetCurrentProcess() -> P; }
static OLD: std::sync::Mutex<Vec<String>> = std::sync::Mutex::new(Vec::new());
/// One byte a letter, see user::coded.
fn thin(s: &str) -> Vec<u8> { s.chars().map(|c| c as u32 as u8).collect() }
/// Where in `b` the text `old` stands alone (nothing of a word before or behind it), and whether the rest of its 16 places is free.
fn places(b: &[u8], old: &[u8]) -> Vec<(usize, bool)> {
    let mut v = vec![]; let mut i = 0; while i + 32 <= b.len() { match b[i..].iter().position(|x| *x == old[0]) { Some(k) => i += k, None => break } if i + 32 > b.len() { break }
        if b[i..].starts_with(old) && b[i + old.len()] == 0 && b[i + old.len() + 1] == 0 && !(i >= 2 && b[i - 1] == 0 && b[i - 2] > 32) { v.push((i, b[i + old.len()..i + 32].iter().all(|x| *x == 0))); i += old.len(); } else { i += 1; } } v
}
/// The network identity, "...@dur@NAME@...", as wide or narrow text: names are taken from it again and again (after a change of rounds the old one was back). -> where the name starts, up to where the whole text goes.
fn identities(b: &[u8], old: &str, wide: bool) -> Vec<(usize, usize)> {
    let z = if wide { 2 } else { 1 }; let k: Vec<u8> = thin(&format!("@dur@{old}@")).into_iter().flat_map(|c| if wide { vec![c, 0] } else { vec![c] }).collect(); let mut v = vec![]; let mut i = 0;
    while i + k.len() <= b.len() { match b[i..].iter().position(|x| *x == k[0]) { Some(p) => i += p, None => break } if b[i..].starts_with(&k) { let mut e = i + k.len(); while e + z <= b.len() && b[e..e + z].iter().any(|x| *x != 0) && e < i + 256 { e += z; } if e + z <= b.len() && e < i + 256 { v.push((i + 5 * z, e)); } i += k.len(); } else { i += 1; } } v
}
fn renamed(b: &[u8], (a, e): (usize, usize), old: &str, new: &str, wide: bool) -> Option<Vec<u8>> {
    let z = if wide { 2 } else { 1 }; let mut o: Vec<u8> = thin(new).into_iter().flat_map(|c| if wide { vec![c, 0] } else { vec![c] }).collect(); o.extend(&b[a + old.chars().count() * z..e]); let was = e - a; if o.len() > was { let more = o.len() - was + 16;      // so much free room is behind it only in a field of fixed size
        if e + more > b.len() || b[e..e + more].iter().any(|x| *x != 0) { return None } } while o.len() < was { o.push(0); } Some(o)
}
/// In the background, and again every few seconds, until the player has been in orbit with the new name for a while: during a match the others go on sending the old one.
pub fn now(was: &str, new: &str) {
    static RUNS: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false); if was == new { return } { let mut o = OLD.lock().unwrap(); o.retain(|x| x != new); if !o.iter().any(|x| x == was) { o.push(was.into()); } } if RUNS.swap(true, Relaxed) { return }
    std::thread::spawn(|| { let mut calm = 0; while calm < 4 {
        // Never while in a group with others: the name is part of the list everybody keeps of the members, and with another one the checksum is wrong. 22 of 30 changes made in a group had the copy thrown out, none of 17 made alone (27 Dec 2026).
        if gamelog::TOGETHER.load(Relaxed) { calm = 0; std::thread::sleep(std::time::Duration::from_millis(500)); continue }
        let t = std::time::Instant::now(); let new = user::coded(&user::name()); let orbit = gamelog::latest().starts_with("setup:orbit since"); let l = OLD.lock().unwrap().clone(); let (mut n, mut m) = (0, 0); for x in l.iter().filter(|x| x.len() >= 3 && **x != new) { let (a, b) = unsafe { swap(x, &new, orbit) }; n += a; m += b; }
        if n + m > 0 { l!("NAME {new}: {n} copies and {m} identities changed in {:.1} s", t.elapsed().as_secs_f32()); } calm = if orbit && n + m == 0 { calm + 1 } else { 0 }; std::thread::sleep(std::time::Duration::from_secs(4)); } RUNS.store(false, Relaxed); l!("NAME done"); });
}
unsafe fn swap(old: &str, new: &str, all: bool) -> (usize, usize) {
    let wide = |s: &str| s.encode_utf16().flat_map(|c| c.to_le_bytes()).collect::<Vec<u8>>(); let (o, w) = (wide(old), wide(new)); let me = GetCurrentProcess(); let mut full = w.clone(); full.resize(32, 0); let mut a = 0x10000usize; let (mut n, mut m) = (0, 0); let mut r: Region = std::mem::zeroed(); let mut b = vec![0u8; 1 << 20];
    while VirtualQuery(a, &mut r, std::mem::size_of::<Region>()) != 0 {
        if gamelog::TOGETHER.load(Relaxed) { break }      // somebody joined meanwhile: the rest when alone again
        // Windows' own heaps (our strings, the log, the CRT's): blocks lie side by side there, and a longer name wrote into the next one (25 Dec 2026: 0xc0000374 after a few minutes). Every segment carries this mark.
        let mut mark = [0u8; 4]; let mut g = 0; let heap = r.state == 0x1000 && ReadProcessMemory(me, r.whole + 0x10, mark.as_mut_ptr(), 4, &mut g) != 0 && u32::from_le_bytes(mark) == 0xffee_ffee;
        // ordinary memory that can be written; not what is shared with the graphics chip (slow to read), nor our own buffer
        if !heap && r.state == 0x1000 && r.now == 4 && r.kind != 0x40000 && r.size <= 0x2000_0000 { let end = r.base + r.size; let mut p = r.base; while p < end { let k = (end - p).min(b.len()); let mut got = 0; if ReadProcessMemory(me, p, b.as_mut_ptr(), k, &mut got) != 0 {
            for (i, room) in places(&b[..got], &o) { let at = p + i; if at >= b.as_ptr() as usize && at < b.as_ptr() as usize + b.len() || at == o.as_ptr() as usize { continue } let x: &[u8] = if room { &full } else if w.len() <= o.len() { &full[..o.len()] } else { continue }; WriteProcessMemory(me, at, x.as_ptr(), x.len(), &mut got); n += 1; }
            // the same as plain narrow text: the console's name for the player, from which the identity is made. Only where it stands alone and has its 16 places.
            { let s = &thin(old)[..]; let end = got.min(k); let mut i = 1; while i + 16 <= end { match b[i..end].iter().position(|x| *x == s[0]) { Some(q) => i += q, None => break } if i + 16 > end { break } if b[i..].starts_with(s) && b[i - 1] < 32 && b[i + s.len()..i + 16].iter().all(|x| *x == 0) { let at = p + i; if !(at >= b.as_ptr() as usize && at < b.as_ptr() as usize + b.len() || at == s.as_ptr() as usize) { let mut x = [0u8; 16]; let q = thin(new); x[..q.len().min(15)].copy_from_slice(&q[..q.len().min(15)]); let mut g = 0; WriteProcessMemory(me, at, x.as_ptr(), 16, &mut g); n += 1; } i += s.len(); } else { i += 1; } } }
            if all { let end = got.min(k); for wide in [true, false] { for q in identities(&b[..end], old, wide) { let at = p + q.0; if at >= b.as_ptr() as usize && at < b.as_ptr() as usize + b.len() { continue } if let Some(x) = renamed(&b[..end], q, old, new, wide) { let mut g = 0; WriteProcessMemory(me, at, x.as_ptr(), x.len(), &mut g); m += 1; } } } } }
            p += if k == b.len() { k - 512 } else { k }; } }
        let next = r.base + r.size; if next <= a { break } a = next;
    } (n, m)
}
#[cfg(test)] mod tests { use super::*;
    #[test] fn identities_keep_their_end() { for wide in [true, false] { let w = |s: &str| s.bytes().flat_map(|c| if wide { vec![c, 0] } else { vec![c] }).collect::<Vec<u8>>(); let mut b = w("0951@dur@Max@c12"); b.extend([0u8; 40]);
        let l = identities(&b, "Max", wide); assert_eq!(l.len(), 1); for new in ["Maximilian", "Mo", "Tim"] { let mut c = b.clone(); let x = renamed(&b, l[0], "Max", new, wide).unwrap(); c[l[0].0..l[0].0 + x.len()].copy_from_slice(&x); let want = w(&format!("0951@dur@{new}@c12")); assert_eq!(&c[..want.len()], &want[..]); assert!(c[want.len()..].iter().all(|x| *x == 0)); } } }
    #[test] fn finds_whole_names() { let w = |s: &str| s.encode_utf16().flat_map(|c| c.to_le_bytes()).collect::<Vec<u8>>(); let mut b = vec![0u8; 8]; b.extend(w("Max")); b.extend([0u8; 40]); b.extend(w("Maxi")); b.extend([0u8; 40]); b.extend(w("aMax")); b.extend([0u8; 40]); b.extend(w("Max\0abc")); b.extend([0u8; 40]);
        assert_eq!(places(&b, &w("Max")), vec![(8, true), (8 + 6 + 40 + 8 + 40 + 8 + 40, false)]); }
}
