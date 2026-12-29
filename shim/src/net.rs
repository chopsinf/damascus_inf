//! Network guard: the game may only talk to this PC (127.0.0.0/8) until the project has its own server.
use super::*;
static R: [AtomicUsize; 9] = [const { AtomicUsize::new(0) }; 9];
#[link(name = "ws2_32")] extern "system" { fn WSASetLastError(e: i32); fn gethostname(b: *mut c_char, n: i32) -> i32; }
unsafe fn f<T: Copy>(i: usize) -> T { let v = R[i].load(Relaxed); std::mem::transmute_copy(&v) }
/// Two games let go of each other when nothing came for 4 seconds, and then need several more to meet again. A hiccup of a home network lasts longer, so the limit is now the value next to it in the
/// same settings, 8 seconds (it says how long a link has to have been in use): mov r8, [rcx+40h] becomes mov r8, [rcx+38h].
pub unsafe fn patient() {
    let at = GetModuleHandleW(std::ptr::null()) as usize + 0xc1d28c; if *(at as *const [u8; 4]) != [0x4c, 0x8b, 0x41, 0x40] { return l!("NET: unexpected code at the time limit") }
    let mut o = 0; VirtualProtect(at as P, 4, 0x40, &mut o); *((at + 3) as *mut u8) = 0x38; VirtualProtect(at as P, 4, o, &mut o); 
}
pub unsafe fn install() {
    for (i, (n, t)) in [(c"connect", connect as *const () as usize), (c"sendto", sendto as *const () as usize), (c"WSASendTo", wsasendto as *const () as usize),
        (c"getaddrinfo", getaddrinfo as *const () as usize), (c"gethostbyname", gethostbyname as *const () as usize), (c"bind", bind as *const () as usize)].iter().enumerate() { hooks::hook_one("ws2_32.dll", n, *t, &R[i]); }
    if net() != 0 || relay() != 0 { hooks::hook_one("ws2_32.dll", c"recvfrom", recvfrom as *const () as usize, &R[7]); hooks::hook_one("ws2_32.dll", c"WSARecvFrom", wsarecvfrom as *const () as usize, &R[8]); }
}
/// D1_NET=1, for tests only: this copy plays a second PC on this one. It lives on 127.0.1.N and still believes in 127.0.0.N; tools/bridge.py joins the two worlds as it joins two PCs.
pub fn net() -> u8 { static M: std::sync::OnceLock<u8> = std::sync::OnceLock::new(); *M.get_or_init(|| env("D1_NET").and_then(|x| x.parse().ok()).unwrap_or(0)) }
/// The address as the network knows it; still nothing but this PC.
unsafe fn real(a: *const u8) -> [u8; 16] { let mut c = [0u8; 16]; std::ptr::copy_nonoverlapping(a, c.as_mut_ptr(), 16); if c[6] == 0 { c[6] = net(); } c }
unsafe fn back(a: *mut u8) { if !a.is_null() && *(a as *const u16) == 2 && *a.add(4) == 127 && *a.add(6) == net() { *a.add(6) = 0; } }
unsafe extern "system" fn recvfrom(s: usize, b: P, l: i32, fl: i32, a: *mut u8, n: *mut i32) -> i32 { if ours_is(s) && fl == 0 { return fetch(s, b as *mut u8, l.max(0) as usize, a, n) } let r = f::<unsafe extern "system" fn(usize, P, i32, i32, *mut u8, *mut i32) -> i32>(7)(s, b, l, fl, a, n); if r >= 0 { back(a); } r }
unsafe extern "system" fn wsarecvfrom(s: usize, b: P, c: u32, got: P, fl: P, a: *mut u8, n: *mut i32, o: P, x: P) -> i32 {
    if ours_is(s) && o.is_null() && c == 1 && (fl.is_null() || *(fl as *const u32) == 0) { let (to, l) = part(b, 0); let r = fetch(s, to, l, a, n); if r >= 0 && !got.is_null() { *(got as *mut u32) = r as u32; } return r.min(0) }
    let r = f::<unsafe extern "system" fn(usize, P, u32, P, P, *mut u8, *mut i32, P, P) -> i32>(8)(s, b, c, got, fl, a, n, o, x); if r == 0 { back(a); } else if !o.is_null() { static W: std::sync::Once = std::sync::Once::new(); W.call_once(|| l!("NETWORK a receive that ends later: its sender is not turned back")); } r }
/// D1_RELAY=BASE, for copies in Wine on a Mac: there only one of them could have port 1200 (mac/relay.py says why). The match socket sits on 127.0.0.1:BASE+N instead and every packet carries the other side's address in front, six bytes.
/// The other test players are in Wine too and are reached directly, everybody else through the relay at 127.0.0.1:BASE. Without it: 0, and nothing here is different.
fn relay() -> u16 { static M: std::sync::OnceLock<u16> = std::sync::OnceLock::new(); *M.get_or_init(|| env("D1_RELAY").and_then(|x| x.parse().ok()).filter(|b| (1024..65000).contains(b) && bot(me())).unwrap_or(0)) }
const GAME: u16 = 1200; const FRONT: usize = 6; const MOST: usize = 4096; static MATCH: AtomicUsize = AtomicUsize::new(usize::MAX);
fn bot(n: u8) -> bool { matches!(n, 2..=6 | 12..=19 | 20..=25) }      // 12 to 19: test copies, which the bridge shows to nobody
fn ours_is(s: usize) -> bool { s == MATCH.load(Relaxed) }
fn at(port: u16) -> [u8; 16] { let mut c = [0u8; 16]; c[0] = 2; c[2..4].copy_from_slice(&port.to_be_bytes()); c[4..8].copy_from_slice(&[127, 0, 0, 1]); c }
unsafe fn datagrams(s: usize) -> bool { #[link(name = "ws2_32")] extern "system" { fn getsockopt(s: usize, l: i32, n: i32, v: *mut i32, k: *mut i32) -> i32; } let (mut v, mut k) = (0, 4); getsockopt(s, 0xffff, 0x1008, &mut v, &mut k) == 0 && v == 2 }
/// One WSABUF of a list.
unsafe fn part(b: P, i: usize) -> (*mut u8, usize) { let x = (b as *const u8).add(16 * i); (*(x.add(8) as *const *mut u8), *(x as *const u32) as usize) }
/// Port and address of the other side as they stand in a sockaddr_in -> (where to, what stands in front).
fn route(a: [u8; 6], base: u16, me: u8, net: u8) -> (u16, [u8; 6]) {
    let [p, q, x, y, z, n] = a; let z = if z == 0 { net } else { z }; let g = GAME.to_be_bytes();
    if [p, q] == g && [x, y, z] == [127, 0, net] && bot(n) { (base + n as u16, [127, 0, net, me, g[0], g[1]]) } else { (base, [x, y, z, n, p, q]) }
}
unsafe fn post(s: usize, l: &[&[u8]], a: *const u8) -> i32 {
    let n: usize = l.iter().map(|x| x.len()).sum(); if n + FRONT > MOST { WSASetLastError(10040); return -1 }
    let (to, front) = route(*(a.add(2) as *const [u8; 6]), relay(), me(), net()); let mut b = [0u8; MOST]; b[..FRONT].copy_from_slice(&front); let mut i = FRONT; for x in l { b[i..i + x.len()].copy_from_slice(x); i += x.len(); }
    let r = f::<unsafe extern "system" fn(usize, P, i32, i32, *const u8, i32) -> i32>(1)(s, b.as_ptr() as P, i as i32, 0, at(to).as_ptr(), 16); if r < 0 { r } else { (r as usize).saturating_sub(FRONT) as i32 }
}
/// The next packet that is meant for us; what comes from anywhere but the relay and the other test players is dropped.
unsafe fn fetch(s: usize, to: *mut u8, room: usize, a: *mut u8, n: *mut i32) -> i32 {
    let mut b = [0u8; MOST];
    for _ in 0..64 {
        let mut c = [0u8; 16]; let mut k = 16; let r = f::<unsafe extern "system" fn(usize, P, i32, i32, *mut u8, *mut i32) -> i32>(7)(s, b.as_mut_ptr() as P, MOST as i32, 0, c.as_mut_ptr(), &mut k); if r < 0 { return r }
        let p = u16::from_be_bytes([c[2], c[3]]).wrapping_sub(relay()); if r < FRONT as i32 || c[4..8] != [127, 0, 0, 1] || !(p == 0 || p < 256 && bot(p as u8)) || b[0] != 127 { continue }
        if !a.is_null() && !n.is_null() && *n >= 16 { let mut o = [0u8; 16]; o[0] = 2; o[2..4].copy_from_slice(&b[4..6]); o[4..8].copy_from_slice(&b[..4]); if o[6] == net() { o[6] = 0; } std::ptr::copy_nonoverlapping(o.as_ptr(), a, 16); *n = 16; }
        let l = r as usize - FRONT; std::ptr::copy_nonoverlapping(b.as_ptr().add(FRONT), to, l.min(room)); if l > room { WSASetLastError(10040); return -1 } return l as i32
    }
    WSASetLastError(10035); -1
}
/// sockaddr_in to loopback? (anything else, IPv6 included, is refused)
unsafe fn local(a: *const u8, n: i32) -> bool { !a.is_null() && n >= 16 && *(a as *const u16) == 2 && *a.add(4) == 127 }
unsafe fn refuse(what: &str, a: *const u8, n: i32) -> i32 {
    let s = if a.is_null() || n < 8 { "?".into() } else { format!("{}.{}.{}.{}:{}", *a.add(4), *a.add(5), *a.add(6), *a.add(7), u16::from_be_bytes([*a.add(2), *a.add(3)])) };
    l!("NETWORK BLOCKED {what} {s}"); WSASetLastError(10051); -1
}
unsafe extern "system" fn connect(s: usize, a: *const u8, n: i32) -> i32 { if !local(a, n) { return refuse("connect", a, n) } note("connect", a, 0); f::<unsafe extern "system" fn(usize, *const u8, i32) -> i32>(0)(s, real(a).as_ptr(), 16) }
unsafe extern "system" fn sendto(s: usize, b: P, l: i32, fl: i32, a: *const u8, n: i32) -> i32 { if !local(a, n) { return refuse("sendto", a, n) } note("sendto", a, l); if ours_is(s) { return post(s, &[std::slice::from_raw_parts(b as *const u8, l.max(0) as usize)], a) } f::<unsafe extern "system" fn(usize, P, i32, i32, *const u8, i32) -> i32>(1)(s, b, l, fl, real(a).as_ptr(), 16) }
unsafe extern "system" fn wsasendto(s: usize, b: P, c: u32, sent: P, fl: u32, a: *const u8, n: i32, o: P, r: P) -> i32 { if !local(a, n) { return refuse("WSASendTo", a, n) }
    if ours_is(s) && o.is_null() { let l: Vec<&[u8]> = (0..c as usize).map(|i| part(b, i)).filter(|x| x.1 > 0).map(|x| std::slice::from_raw_parts(x.0 as *const u8, x.1)).collect(); let r = post(s, &l, a); if r >= 0 && !sent.is_null() { *(sent as *mut u32) = r as u32; } return r.min(0) }
    f::<unsafe extern "system" fn(usize, P, u32, P, u32, *const u8, i32, P, P) -> i32>(2)(s, b, c, sent, fl, real(a).as_ptr(), 16, o, r) }
unsafe fn own(n: *const c_char) -> bool { let q = cs(n); let mut b = [0i8; 256]; gethostname(b.as_mut_ptr() as *mut c_char, 256); n.is_null() || q.is_empty() || q.eq_ignore_ascii_case("localhost") || q.starts_with("127.") || q.eq_ignore_ascii_case(&cs(b.as_ptr() as *const c_char)) }
/// Which copy of the game this is (D1_ME, 1 if unset). Copy N lives on 127.0.0.N, its server too.
pub fn me() -> u8 { static M: std::sync::OnceLock<u8> = std::sync::OnceLock::new(); *M.get_or_init(|| env("D1_ME").and_then(|x| x.parse().ok()).unwrap_or(1)) }
/// This copy's address as text. Also the answer to "what is my own address", so that is what other players are told, and never the real one.
fn home() -> *const c_char { static H: std::sync::OnceLock<std::ffi::CString> = std::sync::OnceLock::new(); H.get_or_init(|| std::ffi::CString::new(format!("127.0.0.{}", me())).unwrap()).as_ptr() }
/// Names of Destiny's dead services are answered with this PC, where d1server.py stands in for them.
fn ours(n: &str) -> bool { let n = n.to_ascii_lowercase(); ["deadorbit.net", "gravityshavings.net", "bungie.net", "demonware.net"].iter().any(|d| n == *d || n.ends_with(&format!(".{d}"))) }
unsafe extern "system" fn getaddrinfo(n: *const c_char, s: *const c_char, h: P, o: *mut P) -> i32 { let n = if !n.is_null() && ours(&cs(n)) { l!("NETWORK {:?} -> this PC", cs(n)); home() } else if own(n) { home() } else { n }; if !own(n) { l!("NETWORK BLOCKED lookup {:?}", cs(n)); if !o.is_null() { *o = std::ptr::null_mut(); } return 11001 } f::<unsafe extern "system" fn(*const c_char, *const c_char, P, *mut P) -> i32>(3)(n, s, h, o) }
unsafe extern "system" fn gethostbyname(n: *const c_char) -> P { let n = if !n.is_null() && ours(&cs(n)) { l!("NETWORK {:?} -> this PC", cs(n)); home() } else if own(n) { home() } else { n }; if !own(n) { l!("NETWORK BLOCKED lookup {:?}", cs(n)); WSASetLastError(11001); return std::ptr::null_mut() } f::<unsafe extern "system" fn(*const c_char) -> P>(4)(n) }
/// Sockets the game opens on every interface are kept on loopback, so nothing on the network can reach them.
/// D1_ME=2 gives this copy of the game 127.0.0.2, so several can run side by side with the ports they want.
unsafe extern "system" fn bind(s: usize, a: *const u8, n: i32) -> i32 {
    if n < 16 || a.is_null() || *(a as *const u16) != 2 { return refuse("bind", a, n) }
    let mut c = [0u8; 16]; std::ptr::copy_nonoverlapping(a, c.as_mut_ptr(), 16); let me = me(); if c[4] != 127 || me != 1 { c[4..8].copy_from_slice(&[127, 0, 0, me]); } c[6] = net();
    let side = u16::from_be_bytes([c[2], c[3]]);      // the game also takes 1001 and 1002 and sends nothing there, but without them it says "no ethernet" (28 Dec 2026): in Wine they too could be had only once
    if relay() != 0 && (1001..1010).contains(&side) && datagrams(s) { c[..8].copy_from_slice(&at(relay() + 256 * (side - 1000) + me as u16)[..8]); let r = f::<unsafe extern "system" fn(usize, *const u8, i32) -> i32>(5)(s, c.as_ptr(), 16); l!("bind 127.0.0.{me}:{side} = {r}, elsewhere"); return r }
    if relay() != 0 && c[2..4] == GAME.to_be_bytes() && datagrams(s) {
        c[..8].copy_from_slice(&at(relay() + me as u16)[..8]); let r = f::<unsafe extern "system" fn(usize, *const u8, i32) -> i32>(5)(s, c.as_ptr(), 16); if r == 0 { MATCH.store(s, Relaxed); } l!("bind 127.0.0.{me}:{GAME} = {r}, by way of port {}", relay() + me as u16); return r
    }
    let r = f::<unsafe extern "system" fn(usize, *const u8, i32) -> i32>(5)(s, c.as_ptr(), 16); l!("bind 127.0.0.{me}:{} = {r}", u16::from_be_bytes([c[2], c[3]])); r
}

/// Log the first few uses of each local destination.
unsafe fn note(what: &str, a: *const u8, l: i32) {
    static N: std::sync::Mutex<std::collections::BTreeMap<(u16, bool), u32>> = std::sync::Mutex::new(std::collections::BTreeMap::new());
    let p = u16::from_be_bytes([*a.add(2), *a.add(3)]); let mut m = N.lock().unwrap(); let n = m.entry((p, l > 0)).or_insert(0); *n += 1; if *n <= 3 { l!("NETWORK {what} this PC port {p}, {l} bytes"); }
}
#[cfg(test)] mod tests {
    use super::*;
    #[link(name = "ws2_32")] extern "system" { fn WSAStartup(v: u16, d: *mut u8) -> i32; #[link_name = "sendto"] fn plain_send(s: usize, b: P, l: i32, f: i32, a: *const u8, n: i32) -> i32; #[link_name = "recvfrom"] fn plain_recv(s: usize, b: P, l: i32, f: i32, a: *mut u8, n: *mut i32) -> i32; #[link_name = "bind"] fn plain_bind(s: usize, a: *const u8, n: i32) -> i32; }
    #[test] fn the_way_a_packet_takes() {
        assert_eq!(route([4, 176, 127, 0, 0, 5], 41200, 2, 0), (41205, [127, 0, 0, 2, 4, 176])); assert_eq!(route([4, 176, 127, 0, 0, 7], 41200, 2, 0), (41200, [127, 0, 0, 7, 4, 176]));
        assert_eq!(route([12, 3, 127, 0, 0, 5], 41200, 2, 0), (41200, [127, 0, 0, 5, 12, 3])); assert_eq!(route([4, 176, 127, 0, 0, 5], 41200, 2, 1), (41205, [127, 0, 1, 2, 4, 176]));
    }
    /// Our own functions as the game calls them, with mac/relay.py in the middle and somebody else on the far side. Without python in the path it says so and passes.
    #[test] fn through_the_relay() { unsafe {
        use std::os::windows::io::AsRawSocket; use std::net::UdpSocket; use std::io::{BufRead, Read}; use std::process::{Command, Stdio};
        std::env::set_var("D1_ME", "24"); std::env::set_var("D1_RELAY", "41300"); if me() != 24 || relay() != 41300 { return eprintln!("another test was first: not tried") }
        let mut d = [0u8; 512]; WSAStartup(0x202, d.as_mut_ptr()); R[1].store(plain_send as *const () as usize, Relaxed); R[5].store(plain_bind as *const () as usize, Relaxed); R[7].store(plain_recv as *const () as usize, Relaxed);
        let Ok(mut k) = Command::new("python").args(["-I", concat!(env!("CARGO_MANIFEST_DIR"), "/../mac/relay.py"), "41300", "24"]).stdin(Stdio::piped()).stdout(Stdio::piped()).spawn() else { return eprintln!("no python: not tried") };
        let mut out = std::io::BufReader::new(k.stdout.take().unwrap()); let mut w = String::new(); out.read_line(&mut w).unwrap(); if w.trim() != "ready" { let _ = out.read_to_string(&mut w); panic!("the relay did not start: {w}") }
        extern "system" { fn socket(a: i32, b: i32, c: i32) -> usize; } let s = socket(2, 2, 0); let mut any = [0u8; 16]; any[0] = 2; any[2..4].copy_from_slice(&GAME.to_be_bytes()); assert_eq!(bind(s, any.as_ptr(), 16), 0); assert!(ours_is(s));
        let far = UdpSocket::bind("127.0.0.29:1200").unwrap(); far.set_read_timeout(Some(std::time::Duration::from_secs(3))).unwrap(); let mut to = any; to[4..8].copy_from_slice(&[127, 0, 0, 29]);
        let body: Vec<u8> = (0..1264u32).map(|x| (x * 7) as u8).collect(); let bufs = [(body.len() as u64, body.as_ptr())]; let mut sent = 0u32; let mut b = [0u8; 2000];
        assert_eq!(wsasendto(s, bufs.as_ptr() as P, 1, &mut sent as *mut u32 as P, 0, to.as_ptr(), 128, null(), null()), 0); assert_eq!(sent, 1264); let (n, a) = far.recv_from(&mut b).unwrap(); assert_eq!((&b[..n], a.to_string().as_str()), (&body[..], "127.0.0.24:1200"));
        far.send_to(b"hello", a).unwrap(); let mut got = [0u8; 100]; let mut from = [0u8; 128]; let mut k2 = 128i32; let r = recvfrom(s, got.as_mut_ptr() as P, 100, 0, from.as_mut_ptr(), &mut k2); assert_eq!((r, &got[..5], &from[..8], k2), (5, &b"hello"[..], &to[..8], 16));
        // another test player, straight; and somebody who is neither is not heard
        let mate = UdpSocket::bind("127.0.0.1:41325").unwrap(); mate.set_read_timeout(Some(std::time::Duration::from_secs(3))).unwrap(); to[7] = 25; assert_eq!(sendto(s, body.as_ptr() as P, 9, 0, to.as_ptr(), 16), 9); let (n, a) = mate.recv_from(&mut b).unwrap(); assert_eq!((n, &b[..6], a.port()), (15, &[127, 0, 0, 24, 4, 176][..], 41324));
        far.send_to(&[127, 0, 0, 3, 4, 176, 66], "127.0.0.1:41324").unwrap(); mate.send_to(&[127, 0, 0, 25, 4, 176, 77], a).unwrap(); let mut fl = 0u32; let mut g = 0u32; k2 = 128; let rb = [(100u64, got.as_mut_ptr())];
        assert_eq!(wsarecvfrom(s, rb.as_ptr() as P, 1, &mut g as *mut u32 as P, &mut fl as *mut u32 as P, from.as_mut_ptr(), &mut k2, null(), null()), 0); assert_eq!((g, got[0], from[7]), (1, 77, 25)); let _ = far.as_raw_socket(); drop(k.stdin.take()); let _ = k.wait();
    } }
    fn null() -> P { std::ptr::null_mut() }
}
