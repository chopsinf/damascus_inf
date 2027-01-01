// SPDX-License-Identifier: GPL-2.0-or-later
//! With the friend or against them. The group leader's game gives out the teams (exe+C587C0, which asks exe+C58A90 for one team per player and writes them into the group's list).
//! This does the same and then, if user/friend.txt says "with" or "against", lets the friend and a test player change places, so both sides stay as many as they were.
//! Test players are those on 127.0.0.2 to 127.0.0.6, 127.0.0.20 to 127.0.0.25 (6v6) and from 127.0.0.64 on; everybody else is a person. Somebody who comes into a running match gets the team the game gives them: nobody is moved in the middle of it.
use super::*;
fn ours(n: u8) -> bool { (2..7).contains(&n) || (20..26).contains(&n) || n >= 64 }      // server/numbering.py
fn me() -> u8 { env("D1_ME").and_then(|x| x.parse().ok()).unwrap_or(1) }
/// The user's choice. A test player may be the one who leads the group: it asks the user's file, too.
pub fn file() -> String { theirs("friend.txt") }
fn theirs(name: &str) -> String { if ours(me()) { if let Some(u) = env("D1_USER").and_then(|u| Some(std::path::Path::new(&u).parent()?.join("user").join(name).to_string_lossy().into_owned())) { return u } } format!("{}\\{name}", env("D1_USER").unwrap_or(".".into())) }
/// What tools/party.py says (D1_PARTY=1): whoever hosts keeps their own number there.
fn party() -> pages::friends::Party { static LAST: std::sync::Mutex<String> = std::sync::Mutex::new(String::new()); pages::friends::read(&last(&LAST, &theirs("party.txt")).unwrap_or_default()) }
/// What is in it; refused: what was in it the last time. None: there is no such file, and then the last time counts for nothing either.
fn last(at: &std::sync::Mutex<String>, f: &str) -> Option<String> { let r = pages::calm(f); let mut l = at.lock().unwrap(); if pages::gone(&r) { l.clear(); return None } if let Ok(t) = r { *l = t; } Some(l.clone()) }
/// 0: as it comes, 1: with, 2: against. In a friend's game what the host chose, if party.txt says it.
pub fn wish() -> usize { let party_ = pages::friends::on(); let told = if party_ { party().hosts_wish() } else { 0 }; if told > 0 { told } else { wished(&{ static LAST: std::sync::Mutex<String> = std::sync::Mutex::new(String::new()); last(&LAST, &file()) }.unwrap_or_default(), party_) } }
/// With D1_PARTY=1 nothing chosen yet counts as "with": friends expect to be on one side.
fn wished(t: &str, party: bool) -> usize { match t.trim() { "with" => 1, "against" => 2, "" if party => 1, _ => 0 } }
/// The number of the person whose game it is. The user's PC was always number 1; with D1_PARTY=1 it is whoever hosts, and oneself when nobody does.
fn person() -> u8 { if !pages::friends::on() { return 1 } let own = env("D1_PERSON").and_then(|x| x.parse().ok()).unwrap_or(if ours(me()) { 1 } else { me() }); match party().person { 0 => own, n => n } }
/// The address in a peer's record (0x168 bytes), 127.a.b.c.
unsafe fn who(p: usize) -> Option<[u8; 4]> { let b = std::slice::from_raw_parts(p as *const u8, 0x168); b.windows(4).step_by(1).find_map(|w| if w[0] == 127 && w[1] == 0 && w[2] < 4 && w[3] > 0 && w[3] < 255 { Some([w[0], w[1], w[2], w[3]]) } else if w[3] == 127 && w[2] == 0 && w[1] < 4 && w[0] > 0 && w[0] < 255 { Some([w[3], w[2], w[1], w[0]]) } else { None }) }
/// Entries: which team, is it me, is it a test player. Changes places where that helps.
pub fn arrange(t: &mut [i32], me: usize, bot: &[bool], wish: usize) -> usize {
    let mut n = 0; for f in 0..t.len() { if f == me || bot[f] || wish == 0 || (t[f] == t[me]) == (wish == 1) { continue }
        if let Some(b) = (0..t.len()).find(|b| bot[*b] && t[*b] != t[f] && (t[*b] == t[me]) == (wish == 1)) { t.swap(f, b); n += 1; } } n
}
/// Bots on both sides: the people as wished, as far as half the match has room for them on one side; then the bots so that both sides are as many, and the odd one plays with `me`. Three in a match were one person against two bots until 27 Dec 2026.
/// Fireteams (`ft`: the game's own number for each entry, exe+0xc10452) stay whole, whatever is wished, as long as half the match has room for them; the biggest are placed first.
pub fn even(t: &mut [i32], me: usize, bot: &[bool], ft: &[i32], wish: usize) {
    let mine = t[me]; let half = t.len().div_ceil(2); let mut n = [0usize, 0]; let was = t.to_vec(); let with = |i: usize| (0..was.len()).filter(|k| !bot[*k] && (*k == i || ft[*k] == ft[i])).collect::<Vec<_>>();
    let mut units: Vec<Vec<usize>> = vec![]; for i in std::iter::once(me).chain(0..t.len()) { if !bot[i] && !units.iter().any(|u| u.contains(&i)) { units.push(with(i)); } } units[1..].sort_by_key(|u| std::cmp::Reverse(u.len()));
    for (k, u) in units.iter().enumerate() { let mut s = if k == 0 { 0 } else { match wish { 1 => 0, 2 => 1, _ => (was[u[0]] != mine) as usize } }; if n[s] + u.len() > half && n[1 - s] + u.len() <= half { s = 1 - s; }
        for i in u.iter().copied().filter(|i| k == 0 && *i == me).chain(u.iter().copied().filter(|i| k > 0 || *i != me)) { let q = if n[s] >= half { 1 - s } else { s }; n[q] += 1; t[i] = if q == 0 { mine } else { 1 - mine }; } }
    for i in (0..t.len()).filter(|i| bot[*i]) { let s = (n[1] < n[0]) as usize; n[s] += 1; t[i] = if s == 0 { mine } else { 1 - mine }; }
}
/// How good a test player of this PC is, 1 to 5 (tools/roster.py remember()). 3: not known, as when somebody else's PC has them.
fn skill(n: u8) -> f32 { let f = || std::fs::read_to_string(std::path::Path::new(&env("D1_USER")?).parent()?.join(format!("user{n}")).join("skill.txt")).ok()?.trim().parse::<f32>().ok(); f().filter(|x| (1.0..=5.0).contains(x)).unwrap_or(3.0) }
/// After even(): two sides that are far apart in sum change bots, one for one, until they are about alike. The people stay where they are, both sides stay as many, and what is within NEAR stays as it was dealt: some lobbies are a little unfair, as in the real game. Never for "enemy" and "mine", which do not come here. -> how far apart they are then.
const NEAR: f32 = 2.5;
pub fn fair(t: &mut [i32], bot: &[bool], good: &[f32]) -> f32 {
    let gap = |t: &[i32]| (0..t.len()).map(|i| if t[i] == 0 { good[i] } else { -good[i] }).sum::<f32>();
    for _ in 0..3 { let g = gap(t); if g.abs() <= NEAR { break } let mut best: Option<(f32, usize, usize)> = None;
        'all: for a in (0..t.len()).filter(|i| bot[*i] && t[*i] == 0) { for b in (0..t.len()).filter(|i| bot[*i] && t[*i] == 1) { let left = (g - 2.0 * (good[a] - good[b])).abs(); if best.is_none_or(|x| left < x.0) { best = Some((left, a, b)); } if left <= NEAR { break 'all } } }
        match best { Some((left, a, b)) if left + 0.1 < g.abs() => t.swap(a, b), _ => break } }
    gap(t).abs()
}
/// The bots modifier of the launch screen, as this copy's server wrote it down (server/lineup.py tell): the person, how, the bots who take part.
fn modifier() -> Option<(u8, String, Vec<u8>)> { let f = format!("{}\\lineup.now", env("D1_USER")?); static LAST: std::sync::Mutex<String> = std::sync::Mutex::new(String::new()); let t = last(&LAST, &f)?; let mut w = t.split_whitespace(); Some((w.next()?.parse().ok()?, w.next()?.into(), w.next()?.split(',').filter_map(|x| x.parse().ok()).collect())) }
/// "enemy": all bots against the person, "mine": all with them. Other people as wished, otherwise beside the person against bots, and against the person when the bots are theirs.
pub fn split(t: &mut [i32], me: usize, bot: &[bool], ft: &[i32], wish: usize, way: &str) { let mine = t[me]; for i in 0..t.len() { if i == me { continue } let with = if !bot[i] && ft[i] == ft[me] { true } else if bot[i] { way == "mine" } else { match wish { 1 => true, 2 => false, _ => way == "enemy" } }; t[i] = if with { mine } else { 1 - mine }; } }
unsafe extern "system" fn pick(mode: usize, list: usize, group: usize) -> u8 {
    let b = GetModuleHandleW(std::ptr::null()) as usize; let ask: unsafe extern "system" fn(usize, usize, usize, *mut i32) -> u8 = std::mem::transmute(b + 0xc58a90); let mut t = [-1i32; 20]; if ask(group, mode, list, t.as_mut_ptr()) == 0 { return 0 }
    let n = (*(list as *const i32)).clamp(0, 20) as usize; let peer = |i: usize| group + 0x168 * *((list + 12 + 16 * i) as *const i32) as usize; let body = |i: usize| { let k = *((peer(i) + 0x18c) as *const i32); if (0..20).contains(&k) { Some(group + 0x1c58 + 0xe8 * k as usize) } else { None } };
    let ft: Vec<i32> = (0..n).map(|i| if party::fireteam() { *((list + 16 + 16 * i) as *const i32) } else { i as i32 }).collect(); let fresh = (0..n).all(|i| body(i).is_none_or(|p| *((p + 0xb0) as *const i8) == -1)); let ip: Vec<_> = (0..n).map(|i| who(peer(i))).collect(); let was = t; let w = wish(); let two = (0..n).all(|i| t[i] == 0 || t[i] == 1) && n > 2;
    let m = modifier().filter(|m| m.1 == "enemy" || m.1 == "mine"); let sides = (0..n).all(|i| t[i] == 0 || t[i] == 1) && n > 1;
    if let (true, true, Some((p, way, l))) = (fresh, sides, &m) { if let Some(p) = ip.iter().position(|a| a.is_some_and(|a| a[3] == *p)) { let bot: Vec<bool> = ip.iter().map(|a| a.is_some_and(|a| l.contains(&a[3]))).collect(); split(&mut t[..n], p, &bot, &ft, w, way); l!("TEAMS bots modifier: {way}"); } }
    let person = person(); let me = ip.iter().position(|a| a.is_some_and(|a| a[3] == person));
    if let (true, true, Some(me), None) = (fresh, two, me, &m) { let bot: Vec<bool> = ip.iter().map(|a| a.is_some_and(|a| ours(a[3]))).collect(); if bot.contains(&true) { even(&mut t[..n], me, &bot, &ft, w); let good: Vec<f32> = (0..n).map(|i| if bot[i] { ip[i].map_or(3.0, |a| skill(a[3])) } else { 4.0 }).collect(); let far = fair(&mut t[..n], &bot, &good); l!("TEAMS how good: {good:?}, {far:.1} apart"); } else { arrange(&mut t[..n], me, &bot, w); } }
    l!("TEAMS for {n}: {:?}, wish {w}, first time {fresh}, from {:?} to {:?}, fireteams {ft:?}", ip.iter().map(|a| a.map(|a| format!("{}.{}", a[2], a[3]))).collect::<Vec<_>>(), &was[..n], &t[..n]);
    for i in 0..n { if let Some(p) = body(i) { *((p + 0xb0) as *mut u8) = t[i] as u8; } } let done: unsafe extern "system" fn(usize) = std::mem::transmute(b + 0xc21b80); done(group); 1
}
pub unsafe fn install() {
    let b = GetModuleHandleW(std::ptr::null()) as usize; const A: [u8; 10] = [0x48, 0x89, 0x5c, 0x24, 0x10, 0x56, 0x48, 0x83, 0xec, 0x70]; if *((b + 0xc587c0) as *const [u8; 10]) != A { return l!("TEAMS: unexpected game code, teams stay as the game picks them") } gamelog::detour(0xc587c0, pick as *const () as usize); l!("TEAMS ready");
}
#[cfg(test)] mod tests { use super::*; #[test] fn nothing_chosen() { assert_eq!((wished("", false), wished("", true), wished("any", true), wished("against\n", true), wished("with", false)), (0, 1, 0, 2, 1)); }
    #[test] fn evens() {
    let go = |bot: &[bool], me: usize, wish: usize| { let mut t: Vec<i32> = (0..bot.len()).map(|i| (i * 2 >= bot.len()) as i32).collect(); even(&mut t, me, bot, &(0..bot.len() as i32).collect::<Vec<_>>(), wish); let mine = t[me]; (t.iter().filter(|x| **x == mine).count(), (0..t.len()).filter(|i| !bot[*i] && t[*i] == mine).count(), t.iter().all(|x| *x == 0 || *x == 1)) };
    assert_eq!(go(&[false, true, true], 0, 1), (2, 1, true)); assert_eq!(go(&[true, true, false, true, true, true], 2, 1), (3, 1, true)); assert_eq!(go(&[false, false, false, true, true, true], 0, 1), (3, 3, true)); assert_eq!(go(&[false, false, true, true, true, true], 0, 2), (3, 1, true));
    let mut l = [true; 12]; l[0] = false; l[7] = false; assert_eq!(go(&l, 7, 1), (6, 2, true)); assert_eq!(go(&[false, false, false, false, true, true], 3, 1), (3, 3, true)); assert_eq!(go(&[false, false, false, true, true], 0, 1), (3, 3, true)); }
    #[test] fn about_alike() { let mut t = [0, 1, 0, 1, 0, 1]; let bot = [false, true, true, true, true, true]; assert!(fair(&mut t, &bot, &[4.0, 1.0, 5.0, 1.2, 5.0, 1.1]) <= 3.0); assert_eq!((t[0], t.iter().sum::<i32>()), (0, 3)); let was = t; fair(&mut t, &bot, &[4.0, 3.0, 3.0, 3.0, 3.0, 3.0]); assert_eq!(t, was, "about alike already");
        let mut r = 5u32; let mut rnd = |n: u32| { r = r.wrapping_mul(1664525).wrapping_add(1013904223); (r >> 16) % n }; let (mut before, mut after) = (0, 0);
        for _ in 0..5000 { let n = 4 + rnd(9) as usize; let bot: Vec<bool> = (0..n).map(|i| i > 0 && rnd(5) > 0).collect(); let good: Vec<f32> = bot.iter().map(|b| if *b { 1.0 + rnd(41) as f32 / 10.0 } else { 4.0 }).collect(); let mut t: Vec<i32> = (0..n).map(|i| (i % 2) as i32).collect(); let was = t.clone(); let a = (0..n).map(|i| if t[i] == 0 { good[i] } else { -good[i] }).sum::<f32>().abs(); let b = fair(&mut t, &bot, &good);
            assert!(b <= a + 0.01 && t.iter().sum::<i32>() == was.iter().sum::<i32>() && (0..n).all(|i| bot[i] || t[i] == was[i])); before += (a > 4.0) as u32; after += (b > 4.0) as u32; } assert!(after * 4 < before, "{before} {after}"); }
    // with nobody in a fireteam it deals exactly as it did before there were any: these two are the code of 0.1.10
    fn even_before(t: &mut [i32], me: usize, bot: &[bool], wish: usize) {
        let mine = t[me]; let half = t.len().div_ceil(2); let mut n = [1usize, 0]; for i in (0..t.len()).filter(|i| *i != me && !bot[*i]) { let mut s = match wish { 1 => 0, 2 => 1, _ => (t[i] != mine) as usize }; if n[s] >= half { s = 1 - s; } n[s] += 1; t[i] = if s == 0 { mine } else { 1 - mine }; }
        for i in (0..t.len()).filter(|i| bot[*i]) { let s = (n[1] < n[0]) as usize; n[s] += 1; t[i] = if s == 0 { mine } else { 1 - mine }; } }
    fn split_before(t: &mut [i32], me: usize, bot: &[bool], wish: usize, way: &str) { let mine = t[me]; for i in 0..t.len() { if i == me { continue } let with = if bot[i] { way == "mine" } else { match wish { 1 => true, 2 => false, _ => way == "enemy" } }; t[i] = if with { mine } else { 1 - mine }; } }
    #[test] fn alone_as_before() { let mut r = 7u32; let mut rnd = |n: u32| { r = r.wrapping_mul(1664525).wrapping_add(1013904223); (r >> 16) % n };
        for _ in 0..20000 { let n = 3 + rnd(10) as usize; let me = rnd(n as u32) as usize; let bot: Vec<bool> = (0..n).map(|i| i != me && rnd(2) == 1).collect(); let t: Vec<i32> = (0..n).map(|_| rnd(2) as i32).collect(); let ft: Vec<i32> = (0..n as i32).collect(); let w = rnd(3) as usize;
            let (mut a, mut b) = (t.clone(), t.clone()); even(&mut a, me, &bot, &ft, w); even_before(&mut b, me, &bot, w); assert_eq!(a, b, "even {t:?} {bot:?} {me} {w}");
            for way in ["both", "mine", "enemy"] { let (mut a, mut b) = (t.clone(), t.clone()); split(&mut a, me, &bot, &ft, w, way); split_before(&mut b, me, &bot, w, way); assert_eq!(a, b); } } }
    #[test] fn whole() {      // two fireteams of two, two bots: each on one side, whatever is wished; three and two; with the bots against the person the own fireteam stays
    for w in 0..3 { let mut t = [0, 1, 0, 1, 0, 1]; even(&mut t, 0, &[false, false, false, false, true, true], &[7, 7, 8, 8, 1, 2], w); assert!(t[0] == t[1] && t[2] == t[3] && t.iter().sum::<i32>() == 3, "{w} {t:?}");
        let mut t = [0, 1, 0, 1, 0, 1]; even(&mut t, 2, &[false, false, false, false, false, true], &[7, 7, 8, 8, 8, 1], w); assert!(t[2] == t[3] && t[3] == t[4] && t[0] == t[1] && t[5] == t[0] && t[0] != t[2], "{w} {t:?}"); }
    let mut t = [0, 1, 0, 1]; split(&mut t, 0, &[false, false, true, true], &[5, 5, 1, 2], 2, "enemy"); assert_eq!(t, [0, 0, 1, 1]); }
    #[test] fn swaps() {
    let bot = [false, true, true, true, true, false]; let mut t = [0, 1, 0, 1, 0, 1]; assert_eq!(arrange(&mut t, 0, &bot, 1), 1); assert_eq!((t[0], t[5], t.iter().sum::<i32>()), (0, 0, 3));
    assert_eq!(arrange(&mut t, 0, &bot, 2), 1); assert_eq!((t[0], t[5], t.iter().sum::<i32>()), (0, 1, 3)); assert_eq!(arrange(&mut t, 0, &bot, 0), 0);
    let mut t = [0, 1, 0, 1]; split(&mut t, 3, &[true, true, true, false], &[0, 1, 2, 3], 0, "enemy"); assert_eq!(t, [0, 0, 0, 1]); let mut t = [0, 1, 0, 1]; split(&mut t, 0, &[false, true, true, false], &[0, 1, 2, 3], 0, "mine"); assert_eq!(t, [0, 0, 0, 1]); } }
