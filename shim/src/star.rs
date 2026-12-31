// SPDX-License-Identifier: GPL-2.0-or-later
//! CONNECT WITH A STAR (28 Dec 2026): a star is somebody's server that is always on. One key joins it; from then on the people there stand in the roster's friends list and on this page, with what they do, and are invited, joined and answered there.
//! A module of friends.rs, which reads user/party.txt and sends the orders (what both files hold: STAR.md). The key goes from the clipboard into party.do and nowhere else: not on the page, not into the log.
//! `party star STATE` on the live link shows each state with made-up people for two minutes; the buttons then only change that picture, and no order leaves.
use super::*;
/// The line `star`: none | connecting | connected | away | refused, its name, and what party.py says about it.
#[derive(Clone, PartialEq, Default, Debug)] pub struct Star { pub state: String, pub name: String, pub words: String }
/// Somebody on the star. does: orbit | menu | searching LIST | match LIST | tower | offline. team: the number of whoever leads their fireteam; 0: none.
#[derive(Clone, PartialEq, Default, Debug)] pub struct One { pub n: u32, pub name: String, pub does: String, pub team: u32, pub tag: String }
impl Star { pub fn is(&self) -> bool { !matches!(self.state.as_str(), "" | "none") } fn called(&self) -> &str { if self.name.is_empty() { "the star" } else { &self.name } } }
impl One {
    fn on(&self) -> bool { self.does != "offline" && !self.does.is_empty() }
    pub fn name(&self) -> &str { if self.name.is_empty() { "Guardian" } else { &self.name } }
    /// What they do, in full or in a word or two.
    fn doing(&self, full: bool) -> String {
        let (w, list) = self.does.split_once(' ').unwrap_or((&self.does, "")); let list = list.trim(); let an = if list.starts_with(['A', 'E', 'I', 'O', 'U']) { "an" } else { "a" };
        match (w, full && !list.is_empty()) { ("orbit", _) => "In orbit".into(), ("menu", _) => "In the menu".into(), ("tower", _) => "In the Tower".into(), ("searching", true) => format!("Searching {list}"), ("searching", _) => "Searching".into(), ("match", true) => format!("In {an} {list} match"), ("match", _) => "In a match".into(), ("offline" | "", _) => "Offline".into(), _ => "Online".into() }
    }
}
/// `person NUMBER NAME STATE FIRETEAM MS TAG`.
pub fn one(w: &[&str]) -> Option<One> { let at = |i: usize| w.get(i).copied().unwrap_or("").trim(); Some(One { n: at(1).parse().ok().filter(|n| *n > 0)?, name: at(2).chars().take(15).collect(), does: at(3).into(), team: at(4).parse().unwrap_or(0), tag: Some(at(6)).filter(|t| !matches!(*t, "you" | "friend" | "bot")).unwrap_or("").trim_start_matches('-').chars().take(4).collect() }) }
impl Party {
    pub fn connected(&self) -> bool { self.star.state == "connected" }
    fn team(&self) -> u32 { self.crowd.iter().find(|x| x.n == self.me as u32).map_or(0, |x| x.team) }
    /// The others in my fireteam.
    fn mates(&self) -> Vec<&One> { let t = self.team(); self.crowd.iter().filter(|x| t > 0 && x.team == t && x.n != self.me as u32).collect() }
    /// Everybody but me: my fireteam, then who is on, then the others; by name.
    fn others(&self) -> Vec<&One> { let t = self.team(); let mut l: Vec<&One> = self.crowd.iter().filter(|x| x.n != self.me as u32).collect(); l.sort_by_key(|x| (!(t > 0 && x.team == t), !x.on(), x.name.to_lowercase(), x.n)); l }
    /// Invitations that were not answered a moment ago.
    fn open(&self) -> Vec<&(u32, String)> { if !self.connected() && self.state != "joined" { return vec![] } let a = ANSWERED.lock(); self.invited.iter().filter(|x| !a.as_ref().is_ok_and(|a| a.iter().any(|y| y.0 == x.0 && y.1.elapsed().as_secs() < 6))).collect() }
}
fn guest(t: &str) -> &str { if t.is_empty() { "Somebody" } else { t } }
/// What to tell somebody who is not looking at the page: only about the own fireteam. That the star comes and goes is said on the page alone; at every start it connects by itself.
pub fn news(old: &Party, new: &Party) -> Vec<String> {
    if new.star.state == "refused" && old.star.state != "refused" { return vec![format!("{} does not let you in.", { let mut c = new.star.called().chars(); c.next().map_or(String::new(), |x| x.to_uppercase().collect::<String>() + c.as_str()) })] }
    if !old.connected() || !new.connected() { return vec![] } if new.told != old.told && !new.told.1.is_empty() { let mut o = old.clone(); o.told = new.told.clone(); let mut r = vec![new.told.1.clone()]; r.extend(news(&o, new)); return r }      // somebody declined, or it could not be done
    if ask::on() { return vec![] }      // who comes and goes the game says itself, once the games are together ("Player Joined You", "Player Left")
    let (a, b) = (old.mates(), new.mates()); if a.is_empty() && b.is_empty() { return vec![] } if b.is_empty() { return vec![if a.len() == 1 { format!("{} is no longer in your fireteam.", a[0].name()) } else { "You are on your own again.".into() }] }
    if a.is_empty() || old.team() != new.team() && !b.iter().any(|x| a.iter().any(|y| y.n == x.n)) { let t = new.team(); if t != new.me as u32 { return vec![format!("You are in {}'s fireteam now.", b.iter().find(|x| x.n == t).unwrap_or(&b[0]).name())] } }
    let mut r = vec![]; for x in &b { if !a.iter().any(|y| y.n == x.n) { r.push(format!("{} is in your fireteam now.", x.name())); } } for x in &a { if !b.iter().any(|y| y.n == x.n) { r.push(format!("{} has left your fireteam.", x.name())); } } r
}
// ---- an invitation has come ----
type When = std::time::Instant; static ANSWERED: Mutex<Vec<(u32, When)>> = Mutex::new(Vec::new());
/// Everybody whose invitation waits for an answer: number, name, since when, and whether the game's message has named them.
static CALL: Mutex<Vec<(u32, String, When, bool)>> = Mutex::new(Vec::new());
/// Has it stood there long enough for a press on the page to be meant for it? It pushes the page down when it comes.
fn ripe(n: u32) -> bool { CALL.lock().is_ok_and(|s| s.iter().any(|x| x.0 == n && x.2.elapsed().as_millis() >= 1000)) }
/// Eight times a second, from the thread that reads party.txt. Who it is, the game's own toast says at once, wherever one is; the question comes in orbit (ask.rs).
pub fn listen() {
    let p = now().unwrap_or_default(); let l = p.open(); let Ok(mut c) = CALL.lock() else { return }; c.retain(|x| l.iter().any(|y| y.0 == x.0));
    for x in l { if !c.iter().any(|y| y.0 == x.0) { l!("FRIENDS an invitation has come"); c.push((x.0, x.1.clone(), std::time::Instant::now(), false)); } }
    // The game's question names nobody, so the last name said has to be the one it is about. Where it can come, the others are named when it is their turn: with two at once a Join under the second name went to the first (31 Dec 2026)
    let turns = ask::turns(); for (i, x) in c.iter_mut().enumerate() { if !x.3 && (i == 0 || !turns) { x.3 = true; tell_who(x.0, &x.1); } }
}
/// Whose name the game's messages say last, from when, and until when one of them stands there (ms of GetTickCount64). They come one after another, five seconds each.
static NAMED: Mutex<Option<(u32, u64, u64)>> = Mutex::new(None); const STANDS: u64 = 5300;
fn named(last: Option<(u32, u64, u64)>, n: u32, now: u64) -> (u32, u64, u64) { let from = last.map_or(now, |x| x.2.max(now)); (n, from, from + STANDS) }
/// May the question about n come now, and is the name to be said again with it? Not while another name stands there or is still to come before it.
fn turn(last: Option<(u32, u64, u64)>, n: u32, now: u64) -> (bool, bool) { match last { None => (true, true), Some((w, from, _)) if w == n => (now >= from, now >= from + 8000), Some((_, _, to)) => (now >= to, true) } }
/// Does the invitation still wait for an answer?
pub fn invites(n: u32) -> bool { CALL.lock().map_or(true, |c| c.iter().any(|x| x.0 == n)) }
pub fn may_ask(n: u32) -> (bool, bool) { turn(NAMED.lock().ok().and_then(|l| *l), n, unsafe { GetTickCount64() }) }
pub fn tell_who(n: u32, name: &str) { if let Ok(mut l) = NAMED.lock() { *l = Some(named(*l, n, unsafe { GetTickCount64() })); } ask::say("Fireteam Status", &format!("{} invites you to a Fireteam.", guest(name))); }
/// Whose question is next, their name, and whether we lead others, who could come along.
pub fn caller() -> Option<(u32, String, bool)> { let (n, name) = CALL.lock().ok()?.first().map(|x| (x.0, x.1.clone()))?; let p = now()?; Some((n, name, p.team() > 0 && p.brings && p.team() == p.me as u32 && !p.mates().is_empty())) }
pub fn with_others() -> bool { now().is_some_and(|p| !p.mates().is_empty()) }
pub fn leads() -> bool { now().is_some_and(|p| p.team() > 0 && p.team() == p.me as u32) }
pub fn follows() -> bool { now().is_some_and(|p| p.team() > 0 && p.team() != p.me as u32) }
/// 0.1.15: a yes gives a place in the fireteam at once, but the games come together a second or two later, or not at all. Until then the star calls them "coming". Whom our launch waits for: they come to us, and nothing keeps their game from it.
pub fn awaited() -> Vec<u32> { now().map_or(vec![], |p| if p.team() == 0 || p.team() != p.me as u32 { vec![] } else { p.mates().iter().filter(|x| p.coming.contains(&x.n) && x.on() && x.does != "menu" && !x.does.starts_with("match")).map(|x| x.n).collect() }) }
/// Does the star take our word for it that a game is in? And does it think that ours is not?
pub fn says_in() -> bool { now().is_some_and(|p| p.says_in) }
pub fn coming() -> bool { now().is_some_and(|p| p.coming.contains(&(p.me as u32))) }
pub fn name_of(n: u32) -> String { now().and_then(|p| p.crowd.iter().find(|x| x.n == n).map(|x| x.name().to_string())).unwrap_or_else(|| "Guardian".into()) }
pub fn answer(n: u32, a: ask::Said) { if let Ok(mut a) = ANSWERED.lock() { a.retain(|x| x.0 != n && x.1.elapsed().as_secs() < 6); a.push((n, std::time::Instant::now())); } if let Ok(mut c) = CALL.lock() { c.retain(|x| x.0 != n); } order(&format!("{} {n}", match a { ask::Said::Join => "accept", ask::Said::Bring => "bring", ask::Said::No => "decline" })); }
// ---- the roster's friends list ----
/// A row there: the number (0: only opens the page), the name, what stands at its end, shown as being on, under the cursor.
#[derive(Clone, PartialEq, Default, Debug)] pub struct Row { pub n: u32, pub name: String, pub end: String, pub on: bool, pub hot: bool }
/// The game has room for five. None: no star, the list is as it was before there were any.
pub fn rows() -> Option<Vec<Row>> {
    let p = now()?; if !p.star.is() { return None } if !p.connected() { return Some(vec![Row { name: if p.star.name.is_empty() { "Your star".into() } else { p.star.name.clone() }, end: match p.star.state.as_str() { "connecting" => "Connecting", "refused" => "Not connected", _ => "Away" }.into(), ..Default::default() }]) }
    let mut r: Vec<Row> = p.open().iter().map(|x| Row { n: x.0, name: guest(&x.1).into(), end: "Invites you".into(), on: true, hot: false }).collect(); let t = p.team();
    for x in p.others() { if r.iter().any(|r| r.n == x.n) { continue } let end = [if t > 0 && x.team == t && !x.does.starts_with("match") { if p.coming.contains(&x.n) { "Joining".into() } else { "In your fireteam".into() } } else { x.doing(true) }, x.doing(false)]; let fits = long(x.name(), 1) + long(&end[0], 0) < 474.0 - 34.0 - 16.0; r.push(Row { n: x.n, name: x.name().into(), end: end[!fits as usize].clone(), on: x.on(), hot: false }); }
    if r.len() > 5 { let n = r.len() - 4; r.truncate(4); r.push(Row { name: format!("{n} more"), ..Default::default() }); } Some(r)
}
/// The button of the roster, and the heading of the page.
pub fn title() -> &'static str { if now().is_some_and(|p| p.star.is()) { "Friends" } else { "Connect with a star" } }
/// The button on the settings page: its words, and in a small second line how things stand.
pub fn standing() -> (String, String) { let p = now(); let s = p.as_ref().map(|p| &p.star).filter(|s| s.is()); (title().to_uppercase(), match s { None => String::new(), Some(s) => { let n = if s.name.is_empty() { "Your star" } else { &s.name }; match s.state.as_str() { "connected" => n.to_string(), "connecting" => "Connecting".into(), "refused" => "Not connected".into(), _ => format!("{n} is away") } } }) }
/// The row that is unfolded on the page, and the first one shown.
static PICKED: AtomicU32 = AtomicU32::new(0); static FIRST: AtomicU32 = AtomicU32::new(0);
/// A row of the roster was pressed: the page opens with that person unfolded.
pub fn pick(n: u32) { PICKED.store(n, Relaxed); FIRST.store(0, Relaxed); if let Some(p) = now() { if let Some(i) = p.others().iter().position(|x| x.n == n) { FIRST.store((i / LIST * LIST) as u32, Relaxed); } } }
// ---- the buttons ----
pub const PASTE: usize = 7; const AWAY: usize = 8; const AGAIN: usize = 9; const PICK: usize = 10; const INVITE: usize = 11; const WITH: usize = 12; pub const YES: usize = 13; pub const NO: usize = 14; const ALONE: usize = 15; const MORE: usize = 16;
/// Whom I have just invited, until the page forgets it.
static SENT: Mutex<Vec<(u32, When)>> = Mutex::new(Vec::new()); fn sent(n: u32) -> bool { SENT.lock().is_ok_and(|s| s.iter().any(|x| x.0 == n && x.1.elapsed().as_secs() < 60)) }
pub(super) fn act(what: usize, d: i32, sure: bool, s: &mut State) {
    let n = d as u32; match what {
        PASTE => paste(), AWAY => if sure { say(""); order("star leave"); } else { s.sure = Some("leave".into()); s.sure_at = Some(std::time::Instant::now()); }, AGAIN => { say(""); order("star on"); }
        PICK => PICKED.store(if PICKED.load(Relaxed) == n { 0 } else { n }, Relaxed), INVITE => { if let Ok(mut l) = SENT.lock() { l.retain(|x| x.0 != n && x.1.elapsed().as_secs() < 60); l.push((n, std::time::Instant::now())); } order(&format!("invite {n}")); }
        WITH => order(&format!("join {n}")), YES | NO => if ripe(n) { answer(n, if what == YES { ask::Said::Join } else { ask::Said::No }) }, ALONE => order("fireteam leave"), MORE => { FIRST.store(n, Relaxed); PICKED.store(0, Relaxed); } _ => {} } touch();
}
/// The key from the clipboard: the button, and Ctrl+V. An old invitation still works here.
pub fn paste() {
    let Some(t) = clipboard() else { return say("Another program is using the clipboard. Press it again.") }; let own = OWN.lock().map(|x| x.clone()).unwrap_or_default();
    match found(&t) { Some(x) if key(&x) => { say(""); order(&format!("star {x}")); } Some(x) if !own.is_empty() && x.contains(&own) => say("That is your own invitation. Send it to your friend: they press this, not you."), Some(x) if !x.to_ascii_uppercase().starts_with("D1A-") => { say(""); order(&format!("join {x}")); }
        _ if t.is_empty() => say("Nothing is copied yet. Copy the key or the invitation you were sent, then press this."), _ => say("What you copied is neither a key nor an invitation. Copy all of it, then press this again.") }
}
pub fn key(t: &str) -> bool { t.get(..4).is_some_and(|x| x.eq_ignore_ascii_case("D1S-")) }
/// Ctrl+V on the page, where no line is being written. True: it was for here.
pub unsafe fn typed(msg: u32, wp: usize) -> bool {
    #[link(name = "user32")] extern "system" { fn GetKeyState(k: i32) -> i16; } static LAST: AtomicU64 = AtomicU64::new(0);
    match (msg, wp) { (0x100, 0x56) if GetKeyState(0x11) < 0 => { let t = GetTickCount64(); if t > LAST.swap(t, Relaxed) + 700 && takes() { paste(); } true } (0x102, 22) => true, _ => false }
}
/// Is there a button for the key on the page now?
fn takes() -> bool { let p = now().unwrap_or_default(); if p.star.is() { p.star.state == "refused" } else { matches!(p.state.as_str(), "" | "solo" | "failed") } }
// ---- the page ----
/// So many people on it at once.
pub const LIST: usize = 11;
/// The number of whoever stands at this place of the list (friends.rs fits).
pub fn nth(p: &Party, i: usize) -> u32 { p.others().get(i).map_or(0, |x| x.n) }
/// p: None when nothing is heard of party.py. y0: the top of the page's content.
#[allow(clippy::too_many_arguments)] pub(super) fn draw(p: Option<&Party>, asked: Option<bool>, said: &str, sure: bool, picked: u32, first: usize, x: f32, y0: f32, q: &mut Sheet) {
    let none = Party::default(); let quiet = p.is_none(); let p = p.unwrap_or(&none); let star = &p.star; let end = y0 + 636.0; let name = star.called(); let on = p.crowd.iter().filter(|x| x.on() && x.n != p.me as u32).count(); let state = if star.is() { star.state.as_str() } else { "none" };
    // how things stand, in a sentence; nothing to say without a star
    let (c, t) = match state { _ if quiet => (DOWN, "The connection to other players does not respond. Close the game and start it again.".to_string()), _ if asked.is_some() => (GOLD, "One moment ...".into()), "connected" => (UPTO, format!("Connected to {name}. {}", match on { 0 => "Nobody else is on right now.".into(), 1 => "One other person is on.".into(), n => format!("{n} other people are on.") })), "connecting" => (GOLD, format!("Connecting to {name} ...")),
        "refused" => (DOWN, if star.words.is_empty() { format!("Your key for {name} does not work any more. Ask its owner for a new one.") } else { star.words.clone() }), "none" if p.state == "failed" => (DOWN, if p.words.is_empty() { "That did not work.".into() } else { p.words.clone() }), "none" => (GREY, String::new()), _ => (GOLD, format!("{} is away right now. The game connects again by itself.", if star.name.is_empty() { "Your star" } else { name })) };
    let mut y = y0; if !t.is_empty() { let mut l = wrap(&t, 0, 1190.0); if !star.words.is_empty() && asked.is_none() && !quiet && matches!(state, "connected" | "connecting" | "away") { l.extend(wrap(&star.words, 0, 1190.0)); } let n = l.len().clamp(1, 3); let high = 18.0 + 28.0 * n as f32; q.o.push(Op::Box([x, y, 1260.0, high], ROW)); q.o.push(Op::Disc(x + 24.0, y + 23.0, 8.0, c, c, 1.0)); for (i, t) in l.iter().take(3).enumerate() { q.text(x + 48.0, y + 23.0 + 28.0 * i as f32, 0, WHITE, -1, t); } y += high + 24.0; }
    let note = |q: &mut Sheet, y: f32, t: &str| for (i, l) in wrap(if said.is_empty() { t } else { said }, 0, 616.0).iter().take(3).enumerate() { q.text(x, y + 28.0 * i as f32, 0, if said.is_empty() { GREY } else { GOLD }, -1, l); };
    let bots = |q: &mut Sheet, y: f32| { q.text(x, y + 14.0, 1, WHITE, -1, "Bots"); q.crew(x, y + 38.0, p); };
    match state {
        "none" | "refused" => {
            if state == "none" { q.text(x, y + 14.0, 1, WHITE, -1, "A star is a server that is always on. Ask its owner for a key."); y += 48.0; } q.button([x, y, 620.0, 64.0], "Paste a key or an invitation", false, true, Act::Party(PASTE, 0)); note(q, y + 92.0, "Copy it first. Ctrl+V works here too."); if state == "none" && said.is_empty() { note(q, y + 120.0, "The owner gets a cleaned log of each session and your problem reports, to find faults."); } bots(q, y + 200.0);
            if state == "none" { q.button([x, end, 400.0, 34.0], "Open this game to friends", false, false, Act::Party(HOST, 0)); q.text(x + 424.0, end + 17.0, 0, GREY, -1, "Without a star: they play with you while your game runs."); } else { leave(q, x, end, name, sure); } }
        "connected" => {
            let wait: Vec<_> = if ask::on() { vec![] } else { p.open() }; /* the game asks (ask.rs) */ if let Some(i) = wait.first() { q.text(x, y + 14.0, 1, GOLD, -1, &format!("{} invites you to a fireteam.", guest(&i.1))); q.button([x, y + 38.0, 304.0, 44.0], "Join", false, true, Act::Party(YES, i.0 as i32)); q.button([x + 316.0, y + 38.0, 304.0, 44.0], "No, thanks", false, false, Act::Party(NO, i.0 as i32)); y += 112.0; }
            let y1 = if wait.is_empty() { y } else { y - 112.0 }; q.text(x, y + 14.0, 1, WHITE, -1, "Your fireteam"); let m = p.mates();
            if m.is_empty() { q.lines(x, y + 52.0, 610.0, GREY, "You are on your own. Choose somebody on the right to invite or join them."); } else { let l = wrap(&format!("You and {}", m.iter().map(|x| x.name()).collect::<Vec<_>>().join(", ")), 0, 610.0); let n = l.len().min(3); for (i, t) in l.iter().take(3).enumerate() { q.text(x, y + 52.0 + 28.0 * i as f32, 0, FAINT, -1, t); } q.button([x, y + 46.0 + 28.0 * n as f32, 300.0, 34.0], "Leave the fireteam", false, false, Act::Party(ALONE, 0)); }
            bots(q, end - 158.0); crowd(q, x + 640.0, y1, p, picked, first); leave(q, x, end, name, sure); }
        _ => { if state != "connecting" { q.button([x, y, 400.0, 44.0], "Try again now", false, true, Act::Party(AGAIN, 0)); y += 64.0; } q.lines(x, y + 14.0, 1200.0, GREY, "Until then everything works on this PC as always, bots too."); bots(q, end - 158.0); leave(q, x, end, name, sure); }
    }
}
fn leave(q: &mut Sheet, x: f32, y: f32, name: &str, sure: bool) { q.button([x, y, 400.0, 44.0], if sure { "Sure? You need the key again" } else { "Leave this star" }, false, false, Act::Party(AWAY, 0)); if sure { let t = format!("The game forgets {name}."); q.text(x, y - 18.0, 0, GOLD, -1, &t); } }
/// Everybody on the star; the one that was pressed has its buttons below it.
fn crowd(q: &mut Sheet, x: f32, y: f32, p: &Party, picked: u32, first: usize) {
    const W: f32 = 620.0; q.text(x, y + 14.0, 1, WHITE, -1, "On this star"); let l = p.others(); let first = if first < l.len() { first } else { 0 }; let mut y = y + 38.0; if l.is_empty() { return q.text(x + 14.0, y + 17.0, 0, GREY, -1, "Nobody else yet.") } let team = p.team();
    for o in l.iter().skip(first).take(LIST) { let r = [x, y, W, 34.0]; let (hot, mine, open) = (q.hot(&r), team > 0 && o.team == team, picked == o.n); frame(q.o, r, hot || open, open); if mine { q.o.push(Op::Box([x, y, 4.0, 34.0], WHITE)); }
        let does = if mine { format!("Your fireteam, {}", { let t = o.doing(false); t[..1].to_lowercase() + &t[1..] }) } else { o.doing(true) }; let room = W - 28.0 - long(&does, 0) - 24.0; let name = short(o.name(), room); let end = x + 14.0 + long(&name, 0); let on = o.on(); q.text(x + 14.0, y + 17.0, 0, if on { WHITE } else { GREY }, -1, &name);
        if !o.tag.is_empty() { let t = format!("[{}]", o.tag); if end + 12.0 + long(&t, 0) + 24.0 < x + W - 14.0 - long(&does, 0) { q.text(end + 12.0, y + 17.0, 0, GREY, -1, &t); } } q.text(x + W - 14.0, y + 17.0, 0, if !on { GREY } else if o.does == "orbit" { UPTO } else { FAINT }, 1, &does); q.hits.push((r, Act::Party(PICK, o.n as i32))); y += 38.0;
        if open { if !on { q.text(x + 14.0, y + 17.0, 0, GREY, -1, "They are not on right now."); } else if mine { q.text(x + 14.0, y + 17.0, 0, GREY, -1, "You search and play together."); } else { if sent(o.n) { q.text(x + 164.0, y + 17.0, 0, GOLD, 0, "Invitation sent"); } else { q.button([x + 14.0, y, 296.0, 34.0], "Invite", false, true, Act::Party(INVITE, o.n as i32)); } q.button([x + 320.0, y, 300.0, 34.0], "Join", false, true, Act::Party(WITH, o.n as i32)); } y += 42.0; } }
    if l.len() > LIST { let next = if first + LIST < l.len() { first + LIST } else { 0 }; let t = if next > 0 { format!("{} more", l.len() - next) } else { "Back to the top".into() }; q.button([x, y, W, 34.0], &t, false, false, Act::Party(MORE, next as i32)); }
}
pub(super) fn page(p: Option<&Party>, asked: Option<bool>, said: &str, sure: bool, x: f32, y: f32, q: &mut Sheet) { draw(p, asked, said, sure, PICKED.load(Relaxed), FIRST.load(Relaxed) as usize, x, y, q) }
// ---- made-up people ----
/// `party star STATE` shows this instead of what party.py says, until then.
pub static TRY: Mutex<Option<(When, Arc<Party>)>> = Mutex::new(None);
pub fn trying() -> Option<Arc<Party>> { let mut t = TRY.lock().ok()?; if t.as_ref().is_some_and(|t| t.0.elapsed().as_secs() >= 120) { *t = None; } t.as_ref().map(|t| t.1.clone()) }
pub const KINDS: [&str; 9] = ["none", "connecting", "connected", "alone", "crowd", "invited", "full", "away", "refused"];
pub fn sample(kind: &str) -> Option<Party> {
    let state = match kind { "alone" | "crowd" | "invited" | "full" => "connected", k if KINDS.contains(&k) => k, _ => return None }; let who = |l: &[(u32, &str, &str, u32, &str)]| l.iter().map(|x| One { n: x.0, name: x.1.into(), does: x.2.into(), team: x.3, tag: x.4.into() }).collect::<Vec<_>>();
    let mut p = Party { state: if state == "connected" { "joined" } else { "solo" }.into(), me: 9, person: 9, bots: [5, 5], due: 5, star: Star { state: state.into(), name: if state == "none" { "" } else { "Mini" }.into(), words: String::new() }, ..Default::default() }; if state != "connected" { return Some(p) }
    p.crowd = who(&[(9, "Guardian", "orbit", 0, "")]); if kind == "alone" { return Some(p) }
    p.crowd = who(&[(9, "Guardian", "orbit", if matches!(kind, "crowd" | "full") { 9 } else { 0 }, "FOX"), (7, "Anna", "orbit", 0, "FOX"), (8, "Old Ironside", "match Clash", 0, ""), (10, "nightjar", "searching Control", 0, "OWL"), (11, "Kestrel", "tower", 0, ""), (26, "Quill", "offline", 0, "")]);
    if matches!(kind, "crowd" | "full") { for x in &mut p.crowd { if matches!(x.n, 7 | 8 | 10) { x.team = 9; } } for n in 40..60u32 { p.crowd.push(One { n, name: "MWMWMWMWMWMWMWM".into(), does: ["match Trials of Osiris", "orbit", "searching Iron Banner", "offline"][n as usize % 4].into(), team: 0, tag: "WWWW".into() }); } }
    if kind == "full" { for x in &mut p.crowd { if matches!(x.n, 41 | 45) { x.team = 9; } } p.star.words = "That fireteam is full. Six is the most there can be in one, and three in Trials of Osiris; somebody has to leave it first, or you play side by side by searching the same list.".into(); }
    if matches!(kind, "invited" | "full") { p.invited = vec![(7, "Anna".into()), (8, "Old Ironside".into())]; } Some(p)
}
/// While that is shown, an order changes the picture as party.py would, and goes nowhere.
pub fn pretend(p: &mut Party, t: &str) {
    let (w, r) = t.split_once(' ').unwrap_or((t, "")); let n = r.parse::<u32>().unwrap_or(0); let me = p.me as u32; let set = |p: &mut Party, who: u32, team: u32| for x in &mut p.crowd { if x.n == who { x.team = team; } };
    match (w, r) { ("star", "leave") => *p = sample("none").unwrap_or_default(), ("star", _) => *p = sample("connected").unwrap_or_default(), ("accept" | "join" | "bring", _) if n > 0 => { p.invited.retain(|x| x.0 != n); let t = p.crowd.iter().find(|x| x.n == n).map_or(n, |x| if x.team > 0 { x.team } else { n }); set(p, n, t); set(p, me, t); }
        ("decline", _) => p.invited.retain(|x| x.0 != n), ("invite", _) => { let t = if p.team() > 0 { p.team() } else { me }; set(p, me, t); set(p, n, t); } ("fireteam", _) => set(p, me, 0), _ => {} }
}
#[cfg(test)] pub static ONE: Mutex<()> = Mutex::new(());      // tests that answer made-up invitations take turns
pub fn told(t: &str) -> String {
    let k = t.trim(); if k == "off" { if let Ok(mut t) = TRY.lock() { *t = None; } touch(); return "the real state again".into() } let Some(p) = sample(k) else { return format!("party star {} | off", KINDS.join(" | ")) };
    if let Ok(mut t) = TRY.lock() { *t = Some((std::time::Instant::now(), Arc::new(p))); } if let Ok(mut c) = CALL.lock() { c.clear(); } if let Ok(mut l) = NAMED.lock() { *l = None; } if let Ok(mut a) = ANSWERED.lock() { a.clear(); } if let Ok(mut a) = SENT.lock() { a.clear(); } PICKED.store(0, Relaxed); FIRST.store(0, Relaxed); say(""); format!("{k}, made up, for two minutes; no order leaves until then or `party star off`")
}
#[cfg(test)] mod tests { use super::*;
    const TEXT: &str = "state\tjoined\nme\t9\nperson\t9\nhost\t1\nstar\tconnected\tMini\t\nperson\t9\tMe\torbit\t-\t-\t\nperson\t7\tAnna\tmatch Iron Banner\t7\t31\tFOX\nperson\t8\tBo\toffline\t-\t-\t-\ninvited\t7\tAnna\n";
    fn with(old: &str, new: &str) -> Party { read(&TEXT.replace(old, new)) }
    #[test] fn who_is_still_coming() {
        let p = with("invited", "can\tin\ncoming\t7,8\ninvited"); assert!(p.says_in && p.coming == [7, 8]); assert!(!read(TEXT).says_in && read(TEXT).coming.is_empty(), "a star from before 0.1.15"); let mut out = vec!["accept 7".to_string()]; out.retain(|x| !needless("fireteam in", x) && !needless("in 26", x)); assert_eq!(out.len(), 1, "no word about being in takes a yes away"); assert!(needless("in 26", "in 26") && !needless("in 26", "in 11") && !needless("fireteam in", "fireteam leave"));
    }
    #[test] fn reads_the_star() {
        let p = read(TEXT); assert_eq!((p.me, p.person, p.star.state.as_str(), p.star.name.as_str(), p.crowd.len()), (9, 9, "connected", "Mini", 3)); assert_eq!(p.invited, [(7, "Anna".to_string())]); assert_eq!((p.crowd[1].team, p.crowd[1].tag.as_str(), p.crowd[2].tag.as_str(), p.crowd[0].team), (7, "FOX", "", 0));
        assert_eq!((p.crowd[1].doing(true), p.crowd[1].doing(false), p.crowd[2].doing(true)), ("In an Iron Banner match".into(), "In a match".into(), "Offline".into())); let s = read("state\tsolo\nme\t9\nperson\t9\nstar\tnone\t\t\n"); assert!(!s.star.is() && s.crowd.is_empty() && s.person == 9); }
    #[test] fn tells_of_the_fireteam_only() {
        let a = read(TEXT); let b = with("orbit\t-", "orbit\t7"); assert_eq!(news(&a, &b), ["You are in Anna's fireteam now."]); assert_eq!(news(&b, &a), ["Anna is no longer in your fireteam."]); assert!(news(&a, &a).is_empty()); assert!(news(&a, &with("offline", "orbit")).is_empty());
        let lead = with("orbit\t-", "orbit\t9"); let mut c = lead.clone(); c.crowd[1].team = 9; assert_eq!(news(&lead, &c), ["Anna is in your fireteam now."]); assert!(news(&with("connected", "connecting"), &b).is_empty(), "quiet at the start"); assert_eq!(news(&a, &with("connected", "refused")), ["Mini does not let you in."]); }
    #[test] fn who_invited_hears_a_no() { let a = read(TEXT); let mut b = read(&format!("{TEXT}told\t4\tAnna would rather not join right now.\n")); assert_eq!(news(&a, &b), ["Anna would rather not join right now."]); let c = b.clone(); assert!(news(&c, &b).is_empty(), "once"); b.told.0 = 5; assert_eq!(news(&c, &b).len(), 1, "and again for the next one"); assert!(news(&b, &a).is_empty()); }
    #[test] fn knows_a_key() { assert_eq!(found("your key: D1S-ABCD\nenjoy").as_deref(), Some("D1S-ABCD\nenjoy")); assert!(key("d1s-abc") && !key("D1J-ABC") && !key("ДЕ")); }
    #[test] fn a_key_is_not_logged() { for t in ["star D1S-ABCD", "join D1J-ABCD", "star d1s-abcd", "join a.example:1 AAAAA-BBBBB-CCCCC-DDDDD"] { let l = plain(t); assert!(!l.to_uppercase().contains("ABCD") && !l.contains("example"), "{l}"); } assert_eq!(plain("star leave"), "star leave"); assert_eq!(plain("join 7"), "join 7"); }
    #[test] fn an_invitation_waits_for_an_answer() { let _one = ONE.lock();
        assert!(told("invited").starts_with("invited")); listen(); let c = caller().unwrap(); assert_eq!((c.0, c.1.as_str(), c.2), (7, "Anna", false)); assert!(!ripe(7), "nobody has read it yet"); assert_eq!((may_ask(7), may_ask(8)), ((false, true), (false, false)), "in a match both are named at once, one after the other"); listen(); assert_eq!(caller().unwrap().0, 7, "nothing pressed: it still waits"); assert_eq!(now().unwrap().invited.len(), 2);
        answer(7, ask::Said::No); assert_eq!((now().unwrap().invited.len(), now().unwrap().team()), (1, 0)); listen(); assert_eq!(caller().unwrap().0, 8, "then the next one"); answer(8, ask::Said::Join); assert_eq!(now().unwrap().team(), 8); listen(); assert!(caller().is_none()); assert!(told("off").starts_with("the real")); listen(); ANSWERED.lock().unwrap().clear(); }
    #[test] fn the_question_is_about_the_name_that_stands_there() {
        assert_eq!(turn(None, 7, 0), (true, true)); let a = named(None, 7, 1000); assert_eq!(a, (7, 1000, 6300)); assert_eq!(turn(Some(a), 7, 1000), (true, false), "one alone is asked about at once, as before"); assert_eq!(turn(Some(a), 7, 9000), (true, true), "long ago: said again");
        assert_eq!(turn(Some(a), 8, 3000), (false, true), "the first was answered, but the name still stands there"); let b = named(Some(a), 8, 3000); assert_eq!(b, (8, 6300, 11600)); assert_eq!((turn(Some(b), 8, 6299).0, turn(Some(b), 8, 6300)), (false, (true, false)), "the next one's own message comes first");
        assert_eq!((turn(Some(b), 7, 11599).0, turn(Some(b), 7, 11600)), (false, (true, true)), "both were named in a match: in orbit the first is named again"); }
    #[test] fn an_older_star_is_not_asked_to_bring() { assert!(!read(TEXT).brings); assert!(read(&format!("{TEXT}can\tbring\n")).brings); assert!(!read(&format!("{TEXT}can\tfly\n")).brings); }
    #[test] fn made_up_buttons_work() {
        let mut p = sample("invited").unwrap(); pretend(&mut p, "accept 7"); assert_eq!((p.invited.len(), p.team(), p.mates().len()), (1, 7, 1)); pretend(&mut p, "decline 8"); assert!(p.invited.is_empty()); pretend(&mut p, "invite 11"); assert_eq!(p.mates().len(), 2); pretend(&mut p, "fireteam leave"); assert!(p.mates().is_empty()); pretend(&mut p, "star leave"); assert!(!p.star.is()); }
}
