// SPDX-License-Identifier: GPL-2.0-or-later
//! Fireteam sessions. On the console Xbox Live keeps them (MultiplayerSession and its service); here the
//! server keeps them (/local/mps, server/near.py), so that several copies of the game see the same members. Slots come from the game's own calls (exe+0x1054dd0 to 0x1068efb); its "online_session_dump" log names the fields.
use super::*; use user::{hstring, text};
#[derive(Clone, Default)] struct S { scid: String, template: String, name: String, custom: String, max: u32, vis: u32, joined: bool, status: u32, address: String, member: String, all: Vec<[String; 4]> }   // all: everybody as the server knows them: user number, status, address, own words
static ALL: std::sync::Mutex<Vec<S>> = std::sync::Mutex::new(Vec::new());
/// Hand our part of session i to the server and take back the whole: properties, and members with the creator first.
fn share(i: usize, write: bool) {
    let Some(s) = ALL.lock().unwrap().get(i).cloned() else { return }; let clean = |x: &str| x.replace(['\t', '\n', '\r'], " ");
    let mine = format!("{}\t{}\t{}\n{}", s.max, s.vis, clean(&s.custom), if s.joined { format!("{}\t{}\t{}\t{}", user::xuid(), s.status, clean(&s.address), clean(&s.member)) } else { String::new() });
    let Ok((200, _, _, r)) = xhr::exchange(if write { "POST" } else { "GET" }, &format!("http://local/local/mps?{}", s.name), &[], if write { mine.as_bytes() } else { b"" }) else { return l!("SESSION {i}: the server does not keep it") };
    let r = String::from_utf8_lossy(&r).into_owned(); let mut l = r.lines(); let h: Vec<&str> = l.next().unwrap_or("").splitn(3, '\t').collect(); let all: Vec<[String; 4]> = l.filter_map(|x| { let v: Vec<String> = x.split('\t').map(|y| y.into()).collect(); v.try_into().ok() }).collect();
    l!("SESSION {i}: {} member(s) {:?}", all.len(), all.iter().map(|x| x[0].as_str()).collect::<Vec<_>>());
    let mut a = ALL.lock().unwrap(); let s = &mut a[i]; if s.custom.is_empty() && h.len() == 3 { s.custom = h[2].into(); if let Ok(m) = h[0].parse() { s.max = m; } if let Ok(v) = h[1].parse() { s.vis = v; } } s.all = all;
}
/// For the log, which people send around: the constants without the record to connect by, which holds the key of the connection.
fn unkeyed(c: &str) -> String { let k = "\"TransportDescription\":\""; match c.split_once(k) { Some((a, b)) => format!("{a}{k}({} letters)\"{}", b.find('"').unwrap_or(b.len()), b.split_once('"').map_or("", |x| x.1)), None => c.into() } }
#[cfg(test)] #[test] fn no_key_in_the_log() { assert_eq!(unkeyed(r#"{"A":"1", "TransportDescription":"abcd", "B":"2"}"#), r#"{"A":"1", "TransportDescription":"(4 letters)", "B":"2"}"#); assert_eq!(unkeyed("{}"), "{}"); }
/// Everybody in this session as the server knows it, for the party (party.rs).
pub fn people(name: &str) -> Vec<u64> { let Ok((200, _, _, r)) = xhr::exchange("GET", &format!("http://local/local/mps?{name}"), &[], b"") else { return vec![] }; String::from_utf8_lossy(&r).lines().skip(1).filter_map(|l| l.split('\t').next()?.parse().ok()).collect() }
/// Windows.Data.Json.JsonObject for Wine 11.23, which has the class but not its Parse (28 Dec 2026): the party's nonce stands in such a text, and without it a fireteam stayed at "joining fireteam" for good and no search ever began.
/// The game parses a flat object of strings and asks for HasKey (IMap) and GetNamedString (IJsonObject), exe+0x1054280 and 0x1054570; no more is here. The object is named "Json:<the text>".
fn json(t: &str) -> Option<Vec<(String, String)>> {
    let mut c = t.trim().chars().peekable(); let mut v = vec![]; if c.next()? != '{' { return None }
    fn gap(c: &mut std::iter::Peekable<std::str::Chars>) { while c.peek().is_some_and(|x| x.is_whitespace()) { c.next(); } }
    fn word(c: &mut std::iter::Peekable<std::str::Chars>) -> Option<String> { if c.next()? != '"' { return None } let mut u: Vec<u16> = vec![]; loop { let x = match c.next()? { '"' => return String::from_utf16(&u).ok(), '\\' => match c.next()? { 'n' => '\n', 't' => '\t', 'r' => '\r', 'b' => '\u{8}', 'f' => '\u{c}', 'u' => { let h: String = (0..4).filter_map(|_| c.next()).collect(); u.push(u16::from_str_radix(&h, 16).ok()?); continue } x => x }, x => x }; let mut b = [0u16; 2]; u.extend_from_slice(x.encode_utf16(&mut b)); } }
    gap(&mut c); if c.peek() == Some(&'}') { return Some(v) } loop { gap(&mut c); let k = word(&mut c)?; gap(&mut c); if c.next()? != ':' { return None } gap(&mut c); let x = word(&mut c)?; v.push((k, x)); gap(&mut c); match c.next()? { ',' => {} '}' => return Some(v), _ => return None } }
}
unsafe fn json_call(t: &str, n: usize, p: &[usize; 11]) -> Option<i32> {
    if t == "JsonStatics" { return (n == 6).then(|| { let x = text(p[0] as P); if json(&x).is_none() { l!("JSON not understood: {} letters", x.len()); return 0x83750007u32 as i32 } *(p[1] as *mut P) = probe(&format!("Json:{x}")); 0 }) }
    let v = json(t.strip_prefix("Json:")?)?; if n != 8 && n != 10 { return None } let k = text(p[0] as P); let x = v.into_iter().find(|x| x.0 == k).map(|x| x.1); if n == 8 { *(p[1] as *mut u8) = x.is_some() as u8; return Some(0) }
    Some(match x { Some(x) => { *(p[1] as *mut P) = hstring(&x); 0 } None => 0x83750009u32 as i32 })
}
#[test] fn flat_json() {
    let t = r#" {"PartyNonce":"ACD4-24", "UserId" : "25\u00e9\n\"x\"","a":""} "#; let v = json(t).unwrap(); assert_eq!(v.len(), 3); assert_eq!((v[0].0.as_str(), v[0].1.as_str(), v[1].1.as_str(), v[2].1.as_str()), ("PartyNonce", "ACD4-24", "25\u{e9}\n\"x\"", ""));
    assert_eq!(json("{}"), Some(vec![])); for bad in ["", "x", "{", "{\"a\"}", "{\"a\":\"b\"", "{\"a\":\"b\" \"c\":\"d\"}"] { assert_eq!(json(bad), None, "{bad}"); }
}
/// Objects are named "Mp<Kind>:<index into ALL>".
pub unsafe fn call(t: &str, n: usize, p: &[usize; 11]) -> Option<i32> {
    if t.starts_with("Json") { return json_call(t, n, p) }
    let obj = |o: usize, k: String| { *(o as *mut P) = probe(&k); Some(0) }; let str = |o: usize, v: &str| { *(o as *mut P) = hstring(v); Some(0) }; let num = |o: usize, v: u32| { *(o as *mut u32) = v; Some(0) };
    let find = |name: &str| ALL.lock().unwrap().iter().position(|s| s.name == name);
    match (t, n) {
        // new MultiplayerSessionReference(service id, template, name)
        ("Microsoft.Xbox.Services.Multiplayer.MultiplayerSessionReference", 6) => {
            let (scid, template, name) = (text(p[0] as P), text(p[1] as P), text(p[2] as P)); let i = find(&name).unwrap_or_else(|| { let mut a = ALL.lock().unwrap(); a.push(S { scid, template, name, max: 8, ..Default::default() }); a.len() - 1 });
            return obj(p[3], format!("MpReference:{i}")) }
        // new MultiplayerSession(context, reference, max members or 0 for the template's, change-only, visibility, initiators, custom constants)
        ("Microsoft.Xbox.Services.Multiplayer.MultiplayerSession", 6) => {
            let r = &(*(p[1] as *const Probe)).name; let i: usize = r.strip_prefix("MpReference:")?.parse().ok()?; let mut a = ALL.lock().unwrap(); let s = a.get_mut(i)?;
            if p[2] as u32 != 0 { s.max = p[2] as u32; } s.vis = p[4] as u32; let c = text(p[6] as P); if !c.is_empty() { s.custom = c; } let n = s.custom.is_empty(); l!("SESSION {i} {} new: visibility {} constants {}", s.name, s.vis, unkeyed(&s.custom)); drop(a); if n { share(i, false); } return obj(p[7], format!("MpSession:{i}")) }
        ("XboxLiveContext", 15) => return obj(p[0], "MpService".into()),
        // WriteSessionAsync(session, mode, out): accepted as it is.
        ("MpService", 7) => { let s = (*(p[0] as *const Probe)).name.clone(); l!("SESSION write {s} mode {}", p[1] as u32); if let Some(i) = s.split(':').nth(1).and_then(|x| x.parse().ok()) { share(i, true); } *(p[2] as *mut P) = aop::done(aop::Val::Obj(s), 0); return Some(0) }
        // GetCurrentSessionAsync(reference, out)
        ("MpService", 8) => { let i = (*(p[0] as *const Probe)).name.strip_prefix("MpReference:")?.to_string(); if let Ok(i) = i.parse() { share(i, false); } *(p[1] as *mut P) = aop::done(aop::Val::Obj(format!("MpSession:{i}")), 0); return Some(0) }
        // GetSessionsAsync(.., out as the eleventh): no sessions left over from earlier runs.
        ("MpService", 9) => { *(p[10] as *mut P) = aop::done(aop::Val::Obj("MpSessions(empty)".into()), 0); return Some(0) }
        _ => {}
    }
    let (k, i) = t.strip_prefix("Mp")?.split_once(':')?; let (i, who) = i.split_once('.').unwrap_or((i, "")); let i: usize = i.parse().ok()?; let s = ALL.lock().unwrap().get(i)?.clone(); let set = |f: &dyn Fn(&mut S)| { f(&mut ALL.lock().unwrap()[i]); Some(0) };
    match (k, n) {
        ("Reference", 6) => str(p[0], &s.scid), ("Reference", 7) => str(p[0], &s.template), ("Reference", 8) => str(p[0], &s.name),
        ("Session", 13) => obj(p[0], format!("MpReference:{i}")), ("Session", 14) => obj(p[0], format!("MpConstants:{i}")), ("Session", 16) => obj(p[0], format!("MpMembers:{i}")),
        ("Constants", 6) => num(p[0], s.max), ("Constants", 8) => num(p[0], s.vis), ("Constants", 10) => str(p[0], &s.custom), // custom constants, JSON
        // Join(custom constants, initialize, .., out member)
        ("Session", 24) => { let c = text(p[0] as P); set(&|s| { s.joined = true; s.member = c.clone(); }); l!("SESSION {i} joined"); obj(p[2], format!("MpMember:{i}")) }
        ("Session", 36) => { l!("SESSION {i} left"); set(&|s| s.joined = false) }
        ("Session", 37) => set(&|s| s.status = p[0] as u32),
        ("Session", 38) => { let a = text(p[0] as P); set(&|s| s.address = a.clone()) }
        ("Members", 6) if (p[0] as u32 as usize) < s.all.len() => obj(p[1], format!("MpMember:{i}.{}", p[0] as u32)), ("Members", 7) if !s.all.is_empty() => num(p[0], s.all.len() as u32),
        ("Members", 6) => if s.joined && p[0] as u32 == 0 { obj(p[1], format!("MpMember:{i}")) } else { Some(0x8000000Bu32 as i32) }, ("Members", 7) => num(p[0], s.joined as u32),
        ("Member", 7 | 11 | 12) if !who.is_empty() && (n != 7 || party::fireteam()) => { let m = s.all.get(who.parse::<usize>().ok()?)?.clone(); if n != 12 { str(p[0], &m[0]) } else { num(p[0], m[1].parse().unwrap_or(0)) } }
        ("Member", 7 | 11) if n == 11 || party::fireteam() => str(p[0], &user::xuid().to_string()), ("Member", 12) => num(p[0], s.status),
        _ => None,
    }
}
