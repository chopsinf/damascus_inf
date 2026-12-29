// SPDX-License-Identifier: GPL-2.0-or-later
//! AES-128-GCM for the game under Wine (28 Dec 2026). The game hands bcrypt a message in pieces (an empty one with the nonce, whole blocks, the rest); Wine 11.23 puts such pieces together wrongly and our server refused the second message.
//! Only what the game uses: BCryptImportKey, BCryptEncrypt, BCryptDecrypt with GCM and a key of 16 bytes. Everything else goes on to Wine. On Windows none of this is hooked in; the tests compare it with Windows' own.
use super::*;
use std::collections::HashMap; use std::sync::Mutex;
const fn sbox() -> [u8; 256] {
    let mut s = [0u8; 256]; let (mut p, mut q) = (1u8, 1u8);
    loop { p = p ^ (p << 1) ^ if p & 128 != 0 { 0x1b } else { 0 }; q ^= q << 1; q ^= q << 2; q ^= q << 4; if q & 128 != 0 { q ^= 9; } s[p as usize] = q ^ q.rotate_left(1) ^ q.rotate_left(2) ^ q.rotate_left(3) ^ q.rotate_left(4) ^ 0x63; if p == 1 { break } }
    s[0] = 0x63; s
}
static S: [u8; 256] = sbox();
#[derive(Clone, Copy)] struct Key { k: [[u8; 16]; 11], h: u128 }
impl Key {
    fn new(key: &[u8; 16]) -> Key {
        let mut k = [[0u8; 16]; 11]; k[0] = *key; let mut c = 1u8;
        for i in 1..11 { let p = k[i - 1]; let mut t = [S[p[13] as usize] ^ c, S[p[14] as usize], S[p[15] as usize], S[p[12] as usize]]; c = c << 1 ^ if c & 128 != 0 { 0x1b } else { 0 }; for j in 0..16 { t[j & 3] ^= p[j]; k[i][j] = t[j & 3]; } }
        let mut r = Key { k, h: 0 }; r.h = u128::from_be_bytes(r.block([0; 16])); r
    }
    fn block(&self, mut b: [u8; 16]) -> [u8; 16] {
        let x = |a: u8| a << 1 ^ if a & 128 != 0 { 0x1b } else { 0 }; for i in 0..16 { b[i] ^= self.k[0][i]; }
        for r in 1..11 {
            let mut t = [0u8; 16]; for i in 0..16 { t[i] = S[b[(i + 4 * (i & 3)) & 15] as usize]; }
            if r < 10 { for c in 0..4 { let a = [t[4 * c], t[4 * c + 1], t[4 * c + 2], t[4 * c + 3]]; let all = a[0] ^ a[1] ^ a[2] ^ a[3]; for j in 0..4 { t[4 * c + j] = a[j] ^ all ^ x(a[j] ^ a[(j + 1) & 3]); } } }
            for i in 0..16 { b[i] = t[i] ^ self.k[r][i]; }
        } b
    }
}
fn times(mut x: u128, h: u128) -> u128 { let (mut z, mut v) = (0u128, h); for _ in 0..128 { if x >> 127 != 0 { z ^= v; } x <<= 1; v = v >> 1 ^ if v & 1 != 0 { 0xe1u128 << 120 } else { 0 }; } z }
/// A message on its way: its nonce, how many blocks are done, the sum so far, and how much there was.
#[derive(Clone, Copy)] struct Run { nonce: [u8; 12], n: u32, sum: u128, aad: u64, len: u64 }
impl Run {
    fn new(nonce: [u8; 12]) -> Run { Run { nonce, n: 2, sum: 0, aad: 0, len: 0 } }
    fn pad(&self, k: &Key, n: u32) -> [u8; 16] { let mut b = [0u8; 16]; b[..12].copy_from_slice(&self.nonce); b[12..].copy_from_slice(&n.to_be_bytes()); k.block(b) }
    fn add(&mut self, k: &Key, d: &[u8]) { for c in d.chunks(16) { let mut b = [0u8; 16]; b[..c.len()].copy_from_slice(c); self.sum = times(self.sum ^ u128::from_be_bytes(b), k.h); } }
    fn extra(&mut self, k: &Key, d: &[u8]) { self.add(k, d); self.aad += d.len() as u64; }
    fn go(&mut self, k: &Key, d: &mut [u8], back: bool) { if back { self.add(k, d); } for c in d.chunks_mut(16) { let p = self.pad(k, self.n); self.n = self.n.wrapping_add(1); for (a, b) in c.iter_mut().zip(p) { *a ^= b; } } if !back { self.add(k, d); } self.len += d.len() as u64; }
    fn tag(&self, k: &Key) -> [u8; 16] { let s = times(self.sum ^ ((self.aad as u128 * 8) << 64 | self.len as u128 * 8), k.h); (s ^ u128::from_be_bytes(self.pad(k, 1))).to_be_bytes() }
}
// ---- as bcrypt is asked
#[repr(C)] pub struct Info { size: u32, ver: u32, nonce: *const u8, nn: u32, aad: *const u8, na: u32, tag: *mut u8, nt: u32, mac: *mut u8, nm: u32, done: u32, data: u64, flags: u32 }
const CHAIN: u32 = 1; const UNDER_WAY: u32 = 2; const BAD_TAG: i32 = 0xC000A002u32 as i32; const BAD: i32 = 0xC000000Du32 as i32; const SMALL: i32 = 0xC0000023u32 as i32;
static KEYS: Mutex<Option<HashMap<usize, Key>>> = Mutex::new(None); static RUNS: Mutex<Option<HashMap<usize, Run>>> = Mutex::new(None);
static O: [AtomicUsize; 4] = [const { AtomicUsize::new(0) }; 4];
unsafe fn real<T: Copy>(i: usize) -> T { std::mem::transmute_copy(&O[i].load(Relaxed)) }
/// One call for one piece. The state between pieces hangs on the caller's own place for it (pbMacContext).
unsafe fn piece(k: &Key, from: *const u8, n: u32, f: &mut Info, to: *mut u8, room: u32, got: *mut u32, back: bool) -> i32 {
    if !got.is_null() { *got = n; } if to.is_null() && n > 0 { return 0 } if room < n { return SMALL } let chain = f.flags & CHAIN != 0; let at = f.mac as usize;
    let mut r = if f.flags & UNDER_WAY != 0 { match RUNS.lock().unwrap().as_ref().and_then(|m| m.get(&at).copied()) { Some(r) => r, None => return BAD } } else { if f.nn != 12 || f.nonce.is_null() { return BAD } Run::new(*(f.nonce as *const [u8; 12])) };
    if f.na > 0 && !f.aad.is_null() { r.extra(k, std::slice::from_raw_parts(f.aad, f.na as usize)); }
    if n > 0 { let mut d = std::slice::from_raw_parts(from, n as usize).to_vec(); r.go(k, &mut d, back); std::ptr::copy(d.as_ptr(), to, d.len()); }
    if chain { if at == 0 || n % 16 != 0 { return BAD } f.done += f.na; f.data += n as u64; f.flags |= UNDER_WAY; RUNS.lock().unwrap().get_or_insert_default().insert(at, r); return 0 }
    if f.flags & UNDER_WAY != 0 { if let Some(m) = RUNS.lock().unwrap().as_mut() { m.remove(&at); } }
    let t = r.tag(k); let l = (f.nt as usize).min(16); if f.tag.is_null() || l < 12 { return BAD } let there = std::slice::from_raw_parts_mut(f.tag, l);
    if !back { there.copy_from_slice(&t[..l]); 0 } else if there.iter().zip(t).fold(0, |a, (x, y)| a | (*x ^ y)) == 0 { 0 } else { if n > 0 { std::ptr::write_bytes(to, 0, n as usize); } BAD_TAG }
}
fn ours(k: usize) -> Option<Key> { KEYS.lock().unwrap().as_ref().and_then(|m| m.get(&k).copied()) }
type Go = unsafe extern "system" fn(usize, *const u8, u32, *mut Info, *mut u8, u32, *mut u8, u32, *mut u32, u32) -> i32;
unsafe extern "system" fn encrypt(k: usize, a: *const u8, n: u32, f: *mut Info, iv: *mut u8, ni: u32, o: *mut u8, room: u32, got: *mut u32, fl: u32) -> i32 { match ours(k) { Some(x) if !f.is_null() => piece(&x, a, n, &mut *f, o, room, got, false), _ => real::<Go>(1)(k, a, n, f, iv, ni, o, room, got, fl) } }
unsafe extern "system" fn decrypt(k: usize, a: *const u8, n: u32, f: *mut Info, iv: *mut u8, ni: u32, o: *mut u8, room: u32, got: *mut u32, fl: u32) -> i32 { match ours(k) { Some(x) if !f.is_null() => piece(&x, a, n, &mut *f, o, room, got, true), _ => real::<Go>(2)(k, a, n, f, iv, ni, o, room, got, fl) } }
type Import = unsafe extern "system" fn(P, P, *const u16, *mut usize, *mut u8, u32, *const u8, u32, u32) -> i32;
/// The blob: "KDBM", 1, the key's length, the key. The handle stays Wine's.
unsafe extern "system" fn import(a: P, w: P, t: *const u16, h: *mut usize, o: *mut u8, ol: u32, b: *const u8, n: u32, f: u32) -> i32 {
    let r = real::<Import>(0)(a, w, t, h, o, ol, b, n, f); if r == 0 { let d = std::slice::from_raw_parts(b, n as usize); let mut m = KEYS.lock().unwrap(); let m = m.get_or_insert_default(); if n == 28 && d[..4] == *b"KDBM" && d[8] == 16 { m.insert(*h, Key::new(d[12..28].try_into().unwrap())); } else { m.remove(&*h); } } r
}
unsafe extern "system" fn destroy(k: usize) -> i32 { if let Some(m) = KEYS.lock().unwrap().as_mut() { m.remove(&k); } real::<unsafe extern "system" fn(usize) -> i32>(3)(k) }
pub unsafe fn install() -> bool {
    for (n, f, o) in [(c"BCryptImportKey", import as *const () as usize, &O[0]), (c"BCryptEncrypt", encrypt as *const () as usize, &O[1]), (c"BCryptDecrypt", decrypt as *const () as usize, &O[2]), (c"BCryptDestroyKey", destroy as *const () as usize, &O[3])] { hooks::hook_one("bcrypt.dll", n, f, o); } O.iter().all(|x| x.load(Relaxed) != 0)
}
#[cfg(test)] mod tests { use super::*;
    /// The same pieces to Windows and to us: there, then back, then with one bit wrong.
    #[test] fn as_windows_does_it() { unsafe {
        let l = LoadLibraryExW(w("bcrypt.dll").as_ptr(), std::ptr::null_mut(), 0x800); let g = |n: &CStr| { let p = GetProcAddress(l, n.as_ptr()); assert!(!p.is_null()); p as usize };
        let open: unsafe extern "system" fn(*mut P, *const u16, *const u16, u32) -> i32 = std::mem::transmute(g(c"BCryptOpenAlgorithmProvider")); let set: unsafe extern "system" fn(P, *const u16, *const u16, u32, u32) -> i32 = std::mem::transmute(g(c"BCryptSetProperty")); let make: Import = std::mem::transmute(g(c"BCryptImportKey")); let win: [Go; 2] = [std::mem::transmute(g(c"BCryptEncrypt")), std::mem::transmute(g(c"BCryptDecrypt"))];
        let mut a = std::ptr::null_mut(); assert_eq!(open(&mut a, w("AES").as_ptr(), std::ptr::null(), 0), 0); let m = w("ChainingModeGCM"); assert_eq!(set(a, w("ChainingMode").as_ptr(), m.as_ptr(), 2 * m.len() as u32, 0), 0);
        let key: [u8; 16] = std::array::from_fn(|i| (i * 7 + 3) as u8); let mut b = b"KDBM\x01\0\0\0\x10\0\0\0".to_vec(); b.extend(key); let mut h = 0; assert_eq!(make(a, std::ptr::null_mut(), w("KeyDataBlob").as_ptr(), &mut h, std::ptr::null_mut(), 0, b.as_ptr(), 28, 0), 0); let k = Key::new(&key);
        for (j, l) in [&[0usize, 6][..], &[0, 16, 30], &[46], &[6], &[0], &[0, 0], &[16, 16, 1], &[0, 32, 16, 100], &[160, 7], &[0, 1008, 15], &[16, 0]].iter().enumerate() { for aad in [0usize, 5, 40] {
            let whole: Vec<u8> = (0..l.iter().sum::<usize>()).map(|i| (i * 31 + j) as u8).collect(); let nonce: [u8; 12] = std::array::from_fn(|i| (i + 11 * j) as u8); let extra: Vec<u8> = (0..aad as u8).collect();
            let run = |ours: bool, back: bool, text: &[u8], tag: &mut [u8; 16]| -> (Vec<u8>, i32) { let mut d = text.to_vec(); let (mut mac, mut iv) = ([0u8; 16], [0u8; 16]); let mut f = Info { size: std::mem::size_of::<Info>() as u32, ver: 1, nonce: nonce.as_ptr(), nn: 12, aad: extra.as_ptr(), na: aad as u32, tag: tag.as_mut_ptr(), nt: 16, mac: mac.as_mut_ptr(), nm: 16, done: 0, data: 0, flags: 0 };
                let (mut at, mut r) = (0, 0); for (i, n) in l.iter().enumerate() { if i + 1 < l.len() { f.flags |= CHAIN; } else { f.flags &= !CHAIN; } if i > 0 { f.aad = std::ptr::null(); f.na = 0; } let p = d.as_mut_ptr().add(at); let mut got = 9; r = if ours { piece(&k, p, *n as u32, &mut f, p, *n as u32, &mut got, back) } else { win[back as usize](h, p, *n as u32, &mut f, iv.as_mut_ptr(), 16, p, *n as u32, &mut got, 0) }; if r != 0 { break } assert_eq!(got as usize, *n); at += n; } (d, r) };
            let (mut t, mut u) = ([0u8; 16], [0u8; 16]); let x = run(false, false, &whole, &mut t); let y = run(true, false, &whole, &mut u); if x.1 != 0 { continue } assert_eq!((&x, t), (&y, u), "{l:?} {aad}"); assert_eq!(run(true, true, &x.0, &mut t), (whole.clone(), 0)); t[3] ^= 1; assert_eq!(run(true, true, &x.0, &mut t).1, BAD_TAG);
        } }
    } }
}
