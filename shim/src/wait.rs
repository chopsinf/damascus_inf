// SPDX-License-Identifier: GPL-2.0-or-later
//! What a search waits for, in two short lines at the left (28 Dec 2026): somebody stood at 1/12 for minutes with no word why. The why comes from tools/party.py (a line `waiting HAVE NEED REASON` in user/party.txt while somebody
//! here searches); without that line, from what the shim knows itself: a search that has gone on for a while, and nobody has come into it. A module of friends.rs, for what stands in party.txt.
//! It is a picture of ours over the game's like our pages (pages.rs picture, layer.rs), with the game's own letters: no button on it, so it is the same for controller and keyboard. It steps aside for a page of ours, for the game's menu and for eight seconds when a friend's coming or going is told.
use super::*;
/// Where it lies: right below the place of the other notices outside a match (chat.rs LIFT ends at 486). `party wait at X Y` moves it, to try.
const PLACE: (u32, u32) = (88, 494); static AT_: [AtomicU32; 2] = [AtomicU32::new(PLACE.0), AtomicU32::new(PLACE.1)];
const WIDEST: f32 = 640.0; const HIGH: f32 = 152.0; const EDGE: f32 = 22.0;
/// The list this search is for, by the launch screen's own heading or by search.rs. Empty: not known.
static LIST: Mutex<String> = Mutex::new(String::new());
pub fn list(t: &str) { let n = t.split(' ').map(|w| { let w = w.to_lowercase(); if w == "of" { return w } let mut c = w.chars(); c.next().map_or(String::new(), |x| x.to_uppercase().collect::<String>() + c.as_str()) }).collect::<Vec<_>>().join(" "); if let Ok(mut l) = LIST.lock() { *l = n; } }
/// The line of party.py: how many search, how many a match waits for, and why it does not begin.
#[derive(Clone, PartialEq, Default, Debug)] pub struct Wait { have: u32, need: u32, why: String }
pub fn line(have: &str, need: &str, why: &str) -> Option<Wait> { Some(Wait { have: have.parse().ok()?, need: need.parse().ok()?, why: why.into() }) }
/// Bots are wanted and none can be here: why, and what helps, in short. t: party.py's line `short`, a sentence of tools/crew.py (tight(), step()); until 30 Dec 2026 the search only said that one plays without bots, and somebody whose PC has
/// no room for them waited without end.
fn hinder(t: &str) -> String {
    let has = |w: &str| t.contains(w); if has("no room for bots") && has("memory") { let gb = t.split("Missing for the first: ").nth(1).and_then(|x| x.split(' ').next()).filter(|x| x.parse::<f32>().is_ok());
        return format!("Not enough free memory for bots{}. Close other programs and the bots come by themselves.", gb.map_or(String::new(), |g| format!(": about {g} GB more is needed"))) }
    if has("cannot carry bots") { return if has("became slow") { "No bots on this PC: with them your own game became slow. A friend with a stronger PC can bring them." } else { "No bots on this PC: its graphics are part of the processor, and they would slow your game down. A friend's PC can bring them." }.into() }
    if has("no room for bots") { return "No bots on this PC: the processor has nothing left for them beside your game. A friend's PC can bring them.".into() } t.into()
}
/// What to say: a heading and a sentence. secs: how long the search has gone on; alone: nobody has come into the group.
fn words(p: Option<&Party>, list: &str, secs: f32, alone: bool) -> Option<(String, String)> {
    let (due, here) = p.map_or((0, 0), |p| (p.due, p.bots[1].min(p.due))); let party = p.is_some_and(|p| p.up()); let star = p.is_some_and(|p| p.connected()); let what = if list.is_empty() { "this playlist" } else { list };
    let load = || (format!("Waiting for the bot{}.", if due == 1 { "" } else { "s" }), if due == 0 { "They are still loading.".into() } else if here == due { if due == 1 { "It is ready and joins in a moment." } else { "They are ready and join in a moment." }.into() } else if due == 1 { "It is loading. That takes one to two minutes.".into() } else if here == 0 { format!("{due} bots are loading. That takes one to two minutes.") } else { format!("{} of {due} bots are still loading.", due - here) });
    let more = |n: u32| if n == 1 { "Waiting for one more player.".to_string() } else { format!("Waiting for {n} more players.") };
    if let Some(w) = p.and_then(|p| p.wait.as_ref()) {
        if secs < 3.0 { return None }      // most searches are over by then; and what stands there may still be about the one before
        return match w.why.as_str() { "coming" if w.have < w.need => Some(("Waiting for the bots.".into(), "Bots are coming from another match.".into())), "taken" if w.have < w.need => Some(("Waiting for the bots.".into(), "All bots are in another match. They come when it ends.".into())), "loading" => Some(load()), _ if w.have >= w.need => None, "off" => Some((more(w.need - w.have), "Bots are switched off. You can turn them on in the settings, under Bots.".into())), "players" | "bots" if due == 0 && p.is_some_and(|p| !p.short.is_empty()) => Some((more(w.need - w.have), hinder(&p?.short))), "bots" => Some((more(w.need - w.have), if star { "Nobody here can bring bots right now." } else { "Nobody has brought bots. Whoever turns them on brings them." }.into())),
            "players" => Some((more(w.need - w.have), if w.have > 1 { format!("{} of {} are searching.", w.have, w.need) } else if star { format!("Nobody else on this star is searching {what} yet.") } else if party { format!("Nobody else in this party is searching {what} yet.") } else { "You are playing by yourself, without bots.".into() })), _ => None }
    }
    if !alone || secs < if list.is_empty() { 20.0 } else { 8.0 } { return None } if due > here { return Some(load()) }
    Some(("Waiting for more players.".into(), if list.is_empty() { "Nobody else has joined this search yet.".into() } else { format!("Nobody else has joined your search for {list} yet.") }))
}
// ---- when ----
struct Shown { said: (String, String), on: bool, turned: Option<std::time::Instant> } static NOTE: Mutex<Shown> = Mutex::new(Shown { said: (String::new(), String::new()), on: false, turned: None });
static HUSH: AtomicU64 = AtomicU64::new(0); static TRY: Mutex<Option<(std::time::Instant, Party)>> = Mutex::new(None); const IN: f32 = 0.3; const OUT_: f32 = 0.2;
/// A notice of chat.rs comes (it is not drawn while this is).
pub fn hush() { HUSH.store(unsafe { GetTickCount64() } + 8200, Relaxed); }
/// Is this state part of a search (the timer goes on), and the search itself (then it may be said)?
fn state(l: &str) -> (bool, bool) { let s = l.starts_with("setup:matchmaking"); (s || l.starts_with("setup:activity_session_creation"), s) }
/// From the thread that reads party.txt, eight times a second.
pub fn look() {
    static SINCE: Mutex<Option<std::time::Instant>> = Mutex::new(None); let (part, search) = state(&gamelog::latest()); let secs = { let Ok(mut s) = SINCE.lock() else { return }; if !part { *s = None; } else if s.is_none() { *s = Some(std::time::Instant::now()); } s.map_or(0.0, |t| t.elapsed().as_secs_f32()) };
    let list = LIST.lock().map(|l| l.clone()).unwrap_or_default(); let test = TRY.lock().ok().and_then(|mut t| { if t.as_ref().is_some_and(|t| t.0.elapsed().as_secs() >= 30) { *t = None; } t.as_ref().map(|t| t.1.clone()) });
    let say = if let Some(p) = &test { words(Some(p), if list.is_empty() { "Clash" } else { &list }, 99.0, true) } else if search && unsafe { GetTickCount64() } >= HUSH.load(Relaxed) && !menu() { let p = now().map(|p| { let mut p = (*p).clone(); if !any() { p.short.clear(); } p }); words(p.as_ref(), &list, secs, !gamelog::TOGETHER.load(Relaxed)) } else { None };
    show(say);
}
fn show(say: Option<(String, String)>) { let Ok(mut n) = NOTE.lock() else { return }; if n.on != say.is_some() { n.on = say.is_some(); n.turned = Some(std::time::Instant::now()); if !n.on { l!("WAIT gone"); } } if let Some(s) = say { if n.said != s { l!("WAIT {} {}", s.0, s.1); n.said = s; } else if n.turned.is_some_and(|t| t.elapsed().as_millis() < 20) { l!("WAIT there again"); } } }
/// How much of it is there, 0 to 1.
fn part(n: &Shown) -> f32 { let t = n.turned.map_or(9.0, |t| t.elapsed().as_secs_f32()); if n.on { (t / IN).clamp(0.02, 1.0) } else { (1.0 - t / OUT_).max(0.0) } }
pub fn visible() -> bool { NOTE.lock().is_ok_and(|n| part(&n) > 0.0) }
// ---- the picture ----
/// The words in their box: what is painted, and the box (from the corner of the picture, in points of 1920 x 1080).
fn sheet((head, why): &(String, String), x: f32) -> (Vec<Op>, [f32; 4]) {
    let l = wrap(why, 0, WIDEST - 2.0 * EDGE); let w = l.iter().map(|t| long(t, 0)).fold(long(head, 1), f32::max) + 2.0 * EDGE; let h = 58.0 + 28.0 * l.len().min(3) as f32;
    let mut o = vec![Op::Box([x, 0.0, 4.0, h], WHITE), Op::Text(x + EDGE, 28.0, 1, WHITE, -1, head.clone())]; for (i, t) in l.into_iter().take(3).enumerate() { o.push(Op::Text(x + EDGE, 60.0 + 28.0 * i as f32, 0, FAINT, -1, t)); } (o, [x, 0.0, w.min(WIDEST), h])
}
type Made = ((String, String), u32, (u32, u32), usize); static MADE: Mutex<(Option<Made>, [f32; 4], Vec<u8>, bool)> = Mutex::new((None, [0.0; 4], Vec::new(), false));      // for what, its box, the points, on the card?
/// As pages::picture. The picture begins at the left edge and ends a little to the right of the widest box: vk.rs draws a piece that touches either edge on to the edge of a wide screen.
pub fn picture(w: u32, h: u32, have: (u32, u32), put: impl FnOnce(&[u8]) -> bool) -> Option<([u32; 4], Vec<([f32; 4], f32)>)> {
    let k = w as f32 / 1920.0; let (said, a) = { let n = NOTE.lock().ok()?; (n.said.clone(), part(&n)) }; if a <= 0.0 { return None } let at = (AT_[0].load(Relaxed), AT_[1].load(Relaxed)); let r = |v: f32| (v * k).round() as u32; let (bw, bh, by) = (r(at.0 as f32 + WIDEST + 8.0), r(HIGH), r(at.1 as f32)); if by + bh > h || bw > w { return None }
    let mut m = MADE.lock().ok()?; let key: Made = (said, w, at, ATLAS.lock().ok()?.len());
    if m.0.as_ref() != Some(&key) { let (ops, b) = sheet(&key.0, at.0 as f32); let mut p = [9u8, 13, 18, 184].repeat((bw * bh) as usize); paint(&mut p, [0, 0, bw as i32, bh as i32], k, &ATLAS.lock().ok()?, &ops); *m = (Some(key), b, p, false); }
    if !m.3 || have != (bw, bh) { m.3 = put(&m.2); } let [x, _, w, h] = m.1; Some(([0, by, bw, bh], vec![([x * k, by as f32, w * k, h * k], a)]))
}
/// `party wait` on the live link: what is said now. `party wait REASON HAVE NEED [BOTS THERE]` shows it for half a minute wherever one is, `party wait at X Y` moves it, `party wait off` ends the test.
pub fn told(t: &str) -> String {
    let w: Vec<&str> = t.split_whitespace().collect(); let n = |i: usize| w.get(i).and_then(|x| x.parse::<u32>().ok()).unwrap_or(0);
    match w.first().copied() { None => {} Some("off") => if let Ok(mut t) = TRY.lock() { *t = None; }, Some("at") => { AT_[0].store(n(1).clamp(8, 1264), Relaxed); AT_[1].store(n(2).min(920), Relaxed); }
        Some(why @ ("players" | "bots" | "loading" | "coming" | "taken" | "off")) => if let Ok(mut t) = TRY.lock() { *t = Some((std::time::Instant::now(), Party { state: "joined".into(), wait: Some(Wait { have: n(1), need: n(2), why: why.into() }), due: n(3), bots: [n(3), n(4)], ..Default::default() })); }, _ => return "party wait | wait players|bots|loading|coming|taken|off HAVE NEED [BOTS THERE] | wait at X Y | wait off".into() }
    look(); let n = NOTE.lock().map(|n| if n.on { format!("shown: {} {}", n.said.0, n.said.1) } else { "nothing shown".into() }).unwrap_or_default(); format!("{n}; the list is '{}'", LIST.lock().map(|l| l.clone()).unwrap_or_default())
}
#[cfg(test)] mod tests { use super::*;
    fn party(t: &str) -> Party { read(&format!("state\tjoined\nme\t9\nperson\t7\n{t}")) }
    fn say(t: &str, secs: f32, alone: bool) -> Option<String> { words(Some(&party(t)), "Clash", secs, alone).map(|x| format!("{} {}", x.0, x.1)) }
    #[test] fn says_why() {
        assert_eq!(say("waiting\t1\t2\tplayers\r\n", 5.0, true).as_deref(), Some("Waiting for one more player. Nobody else in this party is searching Clash yet."));
        assert_eq!(say("waiting\t2\t4\tplayers", 5.0, false).as_deref(), Some("Waiting for 2 more players. 2 of 4 are searching."));
        assert_eq!(say("waiting\t1\t2\tbots", 5.0, true).as_deref(), Some("Waiting for one more player. Nobody has brought bots. Whoever turns them on brings them.")); assert_eq!(say("star\tconnected\tMini\t\nwaiting\t1\t2\tplayers", 5.0, true).as_deref(), Some("Waiting for one more player. Nobody else on this star is searching Clash yet."));
        assert_eq!(say("bots\t5\t2\t3\nexpect\t2,3,4,5,6\nwaiting\t1\t6\tloading", 5.0, true).as_deref(), Some("Waiting for the bots. 3 of 5 bots are still loading.")); assert_eq!(say("waiting\t1\t6\tloading", 5.0, true).as_deref(), Some("Waiting for the bots. They are still loading.")); assert_eq!(say("bots\t5\t0\t0\nexpect\t2,3,4,5,6\nwaiting\t1\t6\tloading", 5.0, true).as_deref(), Some("Waiting for the bots. 5 bots are loading. That takes one to two minutes."));
        assert_eq!(words(Some(&read("state\tsolo\nwaiting\t1\t2\tplayers")), "Clash", 5.0, true).unwrap().1, "You are playing by yourself, without bots."); }
    /// The sentences as tools/crew.py writes them.
    const NO_ROOM: &str = "There is no room for bots on this PC right now: each one is a whole game and needs about 1 GB of memory, and some has to stay free for your own game. Closing other programs helps."; const SLOW: &str = "This PC cannot carry bots beside the game: with them your own game became slow. With a friend whose PC brings the bots there can be more.";
    const SHARED: &str = "This PC cannot carry bots beside the game: its graphics are a part of the processor, and they would slow your own game down. With a friend whose PC brings the bots there can be more."; const ENDS: &str = "The bots crash again and again. They are tried once more by themselves. The reason is in app\\logs\\crew.";
    #[test] fn says_why_no_bot_can_come() {
        let one = |short: &str, more: &str| say(&format!("{more}bots\t11\t0\nexpect\t-\nshort\t{short}\nwaiting\t1\t2\tplayers"), 5.0, true).unwrap();
        assert_eq!(one(&format!("{NO_ROOM} Missing for the first: 1.5 GB."), ""), "Waiting for one more player. Not enough free memory for bots: about 1.5 GB more is needed. Close other programs and the bots come by themselves.");
        assert_eq!(one(NO_ROOM, ""), "Waiting for one more player. Not enough free memory for bots. Close other programs and the bots come by themselves."); assert!(one(SLOW, "").contains("became slow") && one(SHARED, "").contains("graphics are part of the processor")); assert!(one(ENDS, "").ends_with(ENDS)); assert!(one(SLOW, "star\tconnected\tMini\t\n").contains("became slow"));
        assert!(one("-", "").contains("Nobody else in this party")); assert_eq!(say(&format!("bots\t11\t1\nexpect\t2\nshort\t{SLOW}\nwaiting\t1\t2\tloading"), 5.0, true).as_deref(), Some("Waiting for the bot. It is ready and joins in a moment."));
        assert_eq!(say(&format!("short\t{SLOW}\nwaiting\t2\t2\t-"), 60.0, true), None);
        for t in [format!("{NO_ROOM} Missing for the first: 11.5 GB."), SLOW.into(), SHARED.into(), ENDS.into()] { let (o, b) = sheet(&("Waiting for one more player.".into(), hinder(&t)), 88.0); assert!(b[3] <= HIGH && o.len() <= 5, "{t}"); let said: String = o.iter().skip(2).filter_map(|x| if let Op::Text(_, _, _, _, _, t) = x { Some(format!("{t} ")) } else { None }).collect(); assert_eq!(said.trim(), hinder(&t), "cut off"); }
    }
    #[test] fn says_that_the_bots_are_in_another_match() { let s = "star\tconnected\tMini\t\nbots\t11\t11\t0\nexpect\t2,3\n"; assert_eq!(say(&format!("{s}waiting\t2\t6\tcoming"), 5.0, false).as_deref(), Some("Waiting for the bots. Bots are coming from another match.")); assert_eq!(say(&format!("{s}waiting\t2\t3\ttaken"), 5.0, false).as_deref(), Some("Waiting for the bots. All bots are in another match. They come when it ends.")); assert_eq!(say("waiting\t3\t3\tcoming", 5.0, false), None); }
    /// A test flight of 31 Dec 2026 read "Nobody here can bring bots right now." for seven minutes, with the bots switched off.
    #[test] fn says_that_the_bots_are_off() { let s = "star\tconnected\tMini\t\nbots\t0\t0\n"; assert_eq!(say(&format!("{s}waiting\t1\t2\toff"), 5.0, true).as_deref(), Some("Waiting for one more player. Bots are switched off. You can turn them on in the settings, under Bots.")); assert_eq!(say(&format!("{s}waiting\t2\t2\toff"), 5.0, true), None); }
    #[test] fn is_silent_when_nothing_is_missing() {
        assert_eq!(say("waiting\t1\t2\tplayers", 1.0, true), None); assert_eq!(say("waiting\t2\t2\tplayers", 60.0, true), None); assert_eq!(say("waiting\t2\t2\t-", 60.0, true), None); assert_eq!(say("waiting\t1\t2\t-", 60.0, true), None); assert_eq!(say("waiting\t3\t2\tbots", 60.0, true), None); assert_eq!(say("waiting\tx\t2\tplayers", 5.0, true), None);
        assert_eq!(state("setup:matchmaking since frame 9"), (true, true)); assert_eq!(state("setup:activity_session_creation since frame 9"), (true, false)); for s in ["setup:orbit since frame 9", "activity:in_world since frame 9", "setup:prologue_intro_loading since frame 9", ""] { assert_eq!(state(s), (false, false), "{s}"); } }
    #[test] fn without_the_line() {
        assert_eq!(say("", 7.0, true), None); assert_eq!(say("", 9.0, false), None); assert_eq!(say("", 9.0, true).as_deref(), Some("Waiting for more players. Nobody else has joined your search for Clash yet.")); assert_eq!(say("bots\t5\t4\t3\nexpect\t2,3,4,5,6", 9.0, true).as_deref(), Some("Waiting for the bots. 1 of 5 bots are still loading."));
        assert_eq!(words(None, "", 9.0, true), None); assert_eq!(words(None, "", 21.0, true).unwrap().1, "Nobody else has joined this search yet."); }
    #[test] fn names_the_list() { list("TRIALS OF OSIRIS"); assert_eq!(*LIST.lock().unwrap(), "Trials of Osiris"); }
    /// Every sentence stays in its box, the box in the picture, and the picture clear of both edges, at the sizes the game draws in.
    #[test] fn fits_its_box() {
        for why in ["Nobody has brought bots. Whoever turns them on brings them.", "Nobody else in this party is searching Trials of Osiris yet.", "Nobody else has joined your search for Trials of Osiris yet.", "11 of 11 bots are still loading.", "Bots are switched off. You can turn them on in the settings, under Bots.", "11 bots are loading. That takes one to two minutes."] { let (o, b) = sheet(&("Waiting for 11 more players.".into(), why.into()), 88.0); assert!(b[2] <= WIDEST && b[3] <= HIGH, "{why}: {b:?}");
            for x in &o { if let Op::Text(x, y, z, _, _, t) = x { assert!(x + long(t, *z) <= b[0] + b[2] + 0.5 && y + 14.0 <= b[3], "{t}"); } } } }
    #[test] fn a_picture_comes_and_goes() {
        show(Some(("Waiting for one more player.".into(), "Nobody else in this party is searching Clash yet.".into()))); std::thread::sleep(std::time::Duration::from_millis(330)); assert!(visible()); let mut sent = 0;
        for (w, h) in [(1600u32, 900u32), (1920, 1080), (1280, 720)] { let (r, l) = picture(w, h, (0, 0), |b| { sent = b.len(); assert!(b.chunks(4).any(|c| c[3] == 184) && b.chunks(4).any(|c| c[0] > 200)); true }).unwrap(); assert_eq!(sent, (r[2] * r[3] * 4) as usize); assert!(r[0] + r[2] <= w && r[1] + r[3] <= h && l.len() == 1 && l[0].1 == 1.0);
            let b = l[0].0; assert!(b[0] > 0.5 && b[0] + b[2] < r[2] as f32 - 0.5, "it would run on to the edge of a wide screen"); assert!(b[1] + b[3] <= (r[1] + r[3]) as f32); assert!(picture(w, h, (r[2], r[3]), |_| panic!("sent twice")).is_some()); }
        show(None); std::thread::sleep(std::time::Duration::from_millis(230)); assert!(!visible()); assert!(picture(1920, 1080, (0, 0), |_| true).is_none()); }
}
