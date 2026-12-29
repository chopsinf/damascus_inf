// SPDX-License-Identifier: GPL-2.0-or-later
//! IXMLHTTPRequest2, the only way the game makes web requests. Every request goes to our local server (server/d1server.py), whatever
//! address the game names; nothing reaches the internet. Interface: msxml6.h in the Windows SDK.
use super::*;
use std::io::{Read, Write};
const PORT: u16 = 8090;
pub static REAL: AtomicUsize = AtomicUsize::new(0);
const CLSID: [u8; 16] = [0x09, 0x6a, 0xd9, 0x88, 0x92, 0xf1, 0xd4, 0x11, 0xa6, 0x5f, 0x00, 0x40, 0x96, 0x32, 0x51, 0xe5];
pub unsafe extern "system" fn co_create(c: *const [u8; 16], u: P, x: u32, i: *const [u8; 16], o: *mut P) -> i32 {
    if *c == CLSID { *o = Box::into_raw(Box::new(Req { vt: req_vt(), refs: AtomicU32::new(1), s: std::sync::Mutex::new(State::default()) })) as P; return 0 }
    let f: unsafe extern "system" fn(*const [u8; 16], P, u32, *const [u8; 16], *mut P) -> i32 = std::mem::transmute(REAL.load(Relaxed)); let r = f(c, u, x, i, o); l!("CoCreateInstance {:02x?} = {r:#x}", *c); r
}
#[derive(Default)] struct State { method: String, url: String, headers: Vec<(String, String)>, cb: usize, resp: Vec<(String, String)>, custom: usize }
#[repr(C)] struct Req { vt: *const [usize; 13], refs: AtomicU32, s: std::sync::Mutex<State> }
fn req_vt() -> *const [usize; 13] { static T: std::sync::OnceLock<[usize; 13]> = std::sync::OnceLock::new(); T.get_or_init(|| [qi as *const () as usize, add as *const () as usize, rel as *const () as usize, open as *const () as usize, send as *const () as usize, abort as *const () as usize, cookie as *const () as usize, custom as *const () as usize, prop as *const () as usize, header as *const () as usize, all as *const () as usize, cookie as *const () as usize, one as *const () as usize]) }
unsafe extern "system" fn qi(t: *mut Req, _: P, o: *mut P) -> i32 { add(t); *o = t as P; 0 }
unsafe extern "system" fn add(t: *mut Req) -> u32 { (*t).refs.fetch_add(1, Relaxed) + 1 }
unsafe extern "system" fn rel(t: *mut Req) -> u32 { let n = (*t).refs.fetch_sub(1, std::sync::atomic::Ordering::AcqRel) - 1; if n == 0 { let b = Box::from_raw(t); let s = b.s.into_inner().unwrap(); for p in [s.cb, s.custom] { if p != 0 { unk(p, 2); } } } n }
unsafe fn unk(p: usize, slot: usize) { let f: unsafe extern "system" fn(P) -> u32 = std::mem::transmute(vt(p as P, slot)); f(p as P); }
unsafe extern "system" fn open(t: *mut Req, m: *const u16, u: *const u16, cb: P, _a: P, _b: P, _c: P, _d: P) -> i32 { let mut s = (*t).s.lock().unwrap(); s.method = ws(m); s.url = ws(u); if !cb.is_null() { unk(cb as usize, 1); s.cb = cb as usize; } l!("HTTP {} {}", s.method, s.url); 0 }
unsafe extern "system" fn header(t: *mut Req, n: *const u16, v: *const u16) -> i32 { (*t).s.lock().unwrap().headers.push((ws(n), if v.is_null() { String::new() } else { ws(v) })); 0 }
unsafe extern "system" fn prop(_: P, _p: u32, _v: u64) -> i32 { 0 }
unsafe extern "system" fn abort(_: P) -> i32 { 0 }
unsafe extern "system" fn cookie(_: P) -> i32 { E_NOTIMPL }
unsafe extern "system" fn custom(t: *mut Req, p: P) -> i32 { if !p.is_null() { unk(p as usize, 1); } (*t).s.lock().unwrap().custom = p as usize; 0 }
unsafe fn cotask(s: &str) -> *mut u16 { let f = GetProcAddress(GetModuleHandleW(w("combase.dll").as_ptr()), c"CoTaskMemAlloc".as_ptr()); let f: unsafe extern "system" fn(usize) -> *mut u16 = std::mem::transmute(f); let v = w(s); let p = f(v.len() * 2); std::ptr::copy_nonoverlapping(v.as_ptr(), p, v.len()); p }
unsafe extern "system" fn all(t: *mut Req, o: *mut *mut u16) -> i32 { let s = (*t).s.lock().unwrap(); *o = cotask(&s.resp.iter().map(|(a, b)| format!("{a}: {b}\r\n")).collect::<String>()); 0 }
unsafe extern "system" fn one(t: *mut Req, n: *const u16, o: *mut *mut u16) -> i32 { let n = ws(n); let s = (*t).s.lock().unwrap(); match s.resp.iter().find(|h| h.0.eq_ignore_ascii_case(&n)) { Some(h) => { *o = cotask(&h.1); 0 } None => { *o = std::ptr::null_mut(); 0x80070490u32 as i32 } } }
unsafe extern "system" fn send(t: *mut Req, body: P, n: u64) -> i32 {
    let mut b = Vec::new();
    if !body.is_null() { let rd: unsafe extern "system" fn(P, *mut u8, u32, *mut u32) -> i32 = std::mem::transmute(vt(body, 3)); let mut buf = [0u8; 4096]; while (b.len() as u64) < n { let mut k = 0; let want = (n - b.len() as u64).min(4096) as u32; let r = rd(body, buf.as_mut_ptr(), want, &mut k); if r < 0 || k == 0 { break } b.extend(&buf[..k as usize]); } }
    add(t); let t = t as usize; std::thread::spawn(move || finish(t as *mut Req, b)); 0
}
pub fn exchange(m: &str, url: &str, h: &[(String, String)], body: &[u8]) -> std::io::Result<(u16, String, Vec<(String, String)>, Vec<u8>)> {
    let bad = |s: &str| std::io::Error::new(std::io::ErrorKind::Other, s.to_string()); let mut c = std::net::TcpStream::connect((std::net::Ipv4Addr::new(127, 0, net::net(), net::me()), PORT))?; c.set_read_timeout(Some(std::time::Duration::from_secs(20)))?;
    let path = url.split_once("://").map_or(url, |x| x.1); let path = path.find('/').map_or("/", |i| &path[i..]); let clean = |s: &str| s.replace(['\r', '\n'], " ");
    let mut q = format!("{} {} HTTP/1.0\r\nX-Original-Url: {}\r\nContent-Length: {}\r\n", clean(m), clean(path).replace(' ', "%20"), clean(url), body.len()); for (a, b) in h { if !a.eq_ignore_ascii_case("content-length") && !a.eq_ignore_ascii_case("host") { q += &format!("{}: {}\r\n", clean(a), clean(b)); } } q += "\r\n";
    c.write_all(q.as_bytes())?; c.write_all(body)?; let mut r = Vec::new(); c.read_to_end(&mut r)?; let i = r.windows(4).position(|x| x == b"\r\n\r\n").ok_or_else(|| bad("no header end"))?;
    let head = String::from_utf8_lossy(&r[..i]).into_owned(); let mut l = head.split("\r\n"); let s = l.next().unwrap_or(""); let mut p = s.splitn(3, ' '); p.next(); let code = p.next().and_then(|x| x.parse().ok()).ok_or_else(|| bad("bad status"))?;
    Ok((code, p.next().unwrap_or("").into(), l.filter_map(|x| x.split_once(':').map(|(a, b)| (a.trim().into(), b.trim().into()))).collect(), r[i + 4..].to_vec()))
}
unsafe fn finish(t: *mut Req, body: Vec<u8>) {
    let (m, u, h, cb, cus) = { let s = (*t).s.lock().unwrap(); (s.method.clone(), s.url.clone(), s.headers.clone(), s.cb, s.custom) };
    match exchange(&m, &u, &h, &body) {
        Ok((code, phrase, hs, data)) => {
            l!("HTTP {code} for {u}: sent {} bytes, got {}", body.len(), data.len()); (*t).s.lock().unwrap().resp = hs;
            if cb != 0 { let p = w(&phrase); let f: unsafe extern "system" fn(P, P, u32, *const u16) -> i32 = std::mem::transmute(vt(cb as P, 4)); f(cb as P, t as P, code as u32, p.as_ptr());
                let st = stream(data.clone()); let f: unsafe extern "system" fn(P, P, P) -> i32 = std::mem::transmute(vt(cb as P, 5));
                if cus != 0 { let wr: unsafe extern "system" fn(P, *const u8, u32, *mut u32) -> i32 = std::mem::transmute(vt(cus as P, 4)); let mut k = 0; wr(cus as P, data.as_ptr(), data.len() as u32, &mut k); f(cb as P, t as P, cus as P); } else if !data.is_empty() { f(cb as P, t as P, st); }
                let f: unsafe extern "system" fn(P, P, P) -> i32 = std::mem::transmute(vt(cb as P, 6)); f(cb as P, t as P, if cus != 0 { cus as P } else { st }); unk(st as usize, 2); }
        }
        Err(e) => { l!("HTTP failed for {u}: {e} (is the local server running?)"); if cb != 0 { let f: unsafe extern "system" fn(P, P, i32) -> i32 = std::mem::transmute(vt(cb as P, 7)); f(cb as P, t as P, 0x800C0008u32 as i32); } }
    }
    rel(t);
}
// ---- response body: a read-only IStream ----
#[repr(C)] struct Stream { vt: *const [usize; 14], refs: AtomicU32, data: Vec<u8>, at: AtomicUsize }
unsafe extern "system" fn sqi(t: *mut Stream, _: P, o: *mut P) -> i32 { sadd(t); *o = t as P; 0 }
unsafe extern "system" fn sadd(t: *mut Stream) -> u32 { (*t).refs.fetch_add(1, Relaxed) + 1 }
unsafe extern "system" fn srel(t: *mut Stream) -> u32 { let n = (*t).refs.fetch_sub(1, std::sync::atomic::Ordering::AcqRel) - 1; if n == 0 { drop(Box::from_raw(t)); } n }
unsafe extern "system" fn sread(t: *mut Stream, o: *mut u8, n: u32, k: *mut u32) -> i32 { let s = &*t; let a = s.at.load(Relaxed); let c = (s.data.len() - a).min(n as usize); std::ptr::copy_nonoverlapping(s.data.as_ptr().add(a), o, c); s.at.store(a + c, Relaxed); if !k.is_null() { *k = c as u32; } if c < n as usize { 1 } else { 0 } }
unsafe extern "system" fn sno(_: P) -> i32 { E_NOTIMPL }
fn stream(data: Vec<u8>) -> P { static T: std::sync::OnceLock<[usize; 14]> = std::sync::OnceLock::new(); let v = T.get_or_init(|| { let mut v = [sno as *const () as usize; 14]; v[0] = sqi as *const () as usize; v[1] = sadd as *const () as usize; v[2] = srel as *const () as usize; v[3] = sread as *const () as usize; v }); Box::into_raw(Box::new(Stream { vt: v, refs: AtomicU32::new(1), data, at: AtomicUsize::new(0) })) as P }
