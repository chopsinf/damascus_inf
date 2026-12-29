// SPDX-License-Identifier: GPL-2.0-or-later
//! CONNECT WITH A STAR, until 28 Dec 2026 PLAY WITH FRIENDS: everything about playing together happens on this page, with D1_PARTY=1 (app\tools\main.py sets it). It is tab 5 of pages.rs and lies inside that module, for its letters, colours and buttons.
//! The star, its people and invitations are in star.rs. Here: what party.py says, the orders to it, and the page while this PC is open to friends or in a friend's game without a star.
//! Three ways in: the figure with the plus on the roster, a button on the settings page, and a line in orbit above SET DESTINATION, which also answers the button of the game's own "Invite Friends".
//! The connection itself is tools/party.py: it says how things stand in user/party.txt, and takes one line at a time out of user/party.do. The invitation holds an address and a code: it only ever goes to the clipboard,
//! never onto the page and never into the log. The same for the answer (D1A-) of somebody whom the host's router keeps out: they copy it here and send it, the host pastes it.
use super::*; use std::sync::Arc;
/// What a search waits for.
#[path = "wait.rs"] pub mod wait;
/// The star, its people, invitations.
#[path = "star.rs"] pub mod star;
/// The game's own question and toast.
#[path = "ask.rs"] pub mod ask;
pub fn on() -> bool { static ON: std::sync::OnceLock<bool> = std::sync::OnceLock::new(); *ON.get_or_init(|| env("D1_PARTY").is_some_and(|x| x == "1")) }
// ---- what party.py says ----
#[derive(Clone, PartialEq, Default)] pub struct Person { n: u8, name: String, ms: Option<u32>, kind: String }
#[derive(Clone, PartialEq, Default)] pub struct Party { state: String, me: u8, pub person: u8, pub brings: bool, pub says_in: bool, pub coming: Vec<u32>, words: String, invite: String, answer: String, home: bool, bots: [u32; 3], due: u32, short: String, all: Vec<Person>, wish: usize, wait: Option<wait::Wait>, pub star: star::Star, crowd: Vec<star::One>, invited: Vec<(u32, String)>, told: (u32, String), nogame: bool }
pub fn read(t: &str) -> Party {
    let mut p = Party::default(); for l in t.lines() { let w: Vec<&str> = l.trim_end_matches('\r').split('\t').collect(); let at = |i: usize| w.get(i).copied().unwrap_or("").trim(); let n = |i: usize| at(i).parse().unwrap_or(0u32);
        match w[0] { "state" => p.state = at(1).into(), "me" => p.me = n(1) as u8, "star" => p.star = star::Star { state: at(1).into(), name: at(2).chars().take(24).collect(), words: at(3).into() }, "invited" => if n(1) > 0 { p.invited.push((n(1), at(2).chars().take(15).collect())); },
            "can" => { p.brings |= at(1) == "bring"; p.says_in |= at(1) == "in"; }      // a star from before 0.1.13 does not know the one, from before 0.1.15 the other
            "coming" => p.coming = at(1).split(',').filter_map(|x| x.parse().ok()).collect(),      // have said yes, and their games are not in the fireteam yet
            "told" => p.told = (n(1), at(2).into()),      // the star's word to this one person: which one it is, and the sentence
            // two lines of this name: whose match it is (a number alone), and, with more behind it, somebody on the star
            "person" if w.len() > 2 => p.crowd.extend(star::one(&w)), "person" => p.person = n(1) as u8, "words" => p.words = at(1).into(), "invite" => p.invite = at(1).into(), "answer" => p.answer = at(1).into(), "way" => p.home = at(1) == "home", "bots" => p.bots = [n(1), n(2), n(3)], "expect" => p.due = at(1).split(',').filter(|x| x.parse::<u8>().is_ok()).count() as u32, "short" => p.short = if at(1) == "-" { String::new() } else { at(1).into() }, "friend" => p.wish = match at(1) { "with" => 1, "against" => 2, _ => 0 }, "waiting" => p.wait = wait::line(at(1), at(2), at(3)),
            "nogame" => p.nogame = at(1) == "yes", "player" => p.all.push(Person { n: n(1) as u8, name: at(2).chars().take(15).collect(), ms: at(3).parse().ok(), kind: at(4).into() }), _ => {} } } p
}
impl Party {
    fn up(&self) -> bool { matches!(self.state.as_str(), "hosting" | "joined") }
    /// The host's "with" or "against", when one plays in somebody else's game (a line `friend` that party.py may write).
    pub fn hosts_wish(&self) -> usize { if self.state == "joined" { self.wish } else { 0 } }
    fn friends(&self) -> impl Iterator<Item = &Person> { self.all.iter().filter(|x| matches!(x.kind.as_str(), "friend" | "host")) }
}
struct Known { p: Arc<Party>, at: Option<std::time::SystemTime> } static KNOWN: Mutex<Option<Known>> = Mutex::new(None);
/// The last word of party.py. None: it has said nothing yet, or has been silent for longer than four of its five seconds.
fn now() -> Option<Arc<Party>> { if let Some(p) = star::trying() { return Some(p) } let g = KNOWN.lock().ok()?; let k = g.as_ref()?; if k.at.and_then(|t| t.elapsed().ok()).is_some_and(|t| t.as_secs() > 20) { return None } Some(k.p.clone()) }
/// What to tell somebody who is not looking at the page.
fn news(old: &Party, new: &Party) -> Vec<String> {
    if new.star.is() && new.state != "again" { return star::news(old, new) }
    let words = |t: &str| if new.words.is_empty() { t.to_string() } else { new.words.clone() }; let name = |x: &Person| if x.name.is_empty() { "A friend".to_string() } else { x.name.clone() };
    if old.state != new.state { return match new.state.as_str() { "joined" => vec![words("You are in your friend's game.")], "failed" => vec![words("That did not work.")], "again" => vec![words("The game starts again to join your friend.")], "solo" if old.up() => vec![words("You are playing by yourself again.")], _ => vec![] } }
    if !new.up() { return vec![] } let mut r = vec![]; for x in new.friends() { if !old.friends().any(|y| y.n == x.n) { r.push(format!("{} is here now.", name(x))); } } for x in old.friends() { if !new.friends().any(|y| y.n == x.n) { r.push(format!("{} has left.", name(x))); } } r
}
/// The file is looked at on a thread of its own, also while the page is shut: for the line in orbit, the notices, and "again".
pub fn watch() {
    static ONCE: std::sync::Once = std::sync::Once::new(); ONCE.call_once(|| { std::thread::spawn(|| { let begun = std::time::SystemTime::now(); let mut other = false; let mut again: Option<std::time::Instant> = None; loop {
        std::thread::sleep(std::time::Duration::from_millis(120)); let f = worn_file("party.txt"); let at = std::fs::metadata(&f).and_then(|m| m.modified()).ok();
        if at.is_some() && KNOWN.lock().is_ok_and(|k| k.as_ref().is_none_or(|k| k.at != at)) { let p = read(&std::fs::read_to_string(&f).unwrap_or_default()); if !p.state.is_empty() {
            let old = KNOWN.lock().ok().and_then(|mut k| k.replace(Known { p: Arc::new(p.clone()), at })).map(|k| k.p); if old.as_ref().is_none_or(|o| **o != p) {
                if let Some(o) = &old { if o.state != p.state || o.star.state != p.star.state { if let Ok(mut a) = ASKED.lock() { *a = None; } DONE.store(0, Relaxed); l!("FRIENDS {} -> {}, {} here, star {}", o.state, p.state, p.all.len(), p.star.state); } for t in news(o, &p) { if ask::on() && p.star.is() { ask::say("Fireteam Status", &t); } else { wait::hush(); chat::tell("Friends", &t); } } } touch(); }
            // Somebody else has this number at the host: party.py has written down a new one, and the game must begin anew with it. Only what was said in this run counts, or it would never stop starting.
            if p.state != "again" { other = true; again = None; } else if other && at.is_some_and(|t| t > begun) { again.get_or_insert_with(std::time::Instant::now); } } }
        star::listen(); wait::look();
        if again.is_some_and(|t| t.elapsed().as_secs() >= 6) && !gamelog::latest().starts_with("activity:in_world") { l!("FRIENDS the game ends so that it can start again with another number"); live::end() }
    } }); });
}
// ---- what it is told ----
struct Out { wait: Vec<String>, runs: bool, deaf: bool } static OUT: Mutex<Out> = Mutex::new(Out { wait: Vec::new(), runs: false, deaf: false });
/// Host, join or leave was asked for: until something changes the page says that it is under way.
static ASKED: Mutex<Option<(std::time::Instant, bool)>> = Mutex::new(None);
/// The sort of an order. "join NUMBER" is about a fireteam, "join TEXT" about somebody's game.
fn kind(t: &str) -> &str { let (w, r) = t.split_once(' ').unwrap_or((t, "")); match w { "join" if r.parse::<u32>().is_ok() => "accept", "join" => "party", "fireteam" if r == "lead" => "lead", "fireteam" if matches!(r, "in" | "coming") => "in", "fireteam" | "bring" => "accept", w => w } }
/// Does a new order make one that still waits needless? Invitations and refusals are each about somebody: only the same one again.
fn needless(new: &str, old: &str) -> bool { let (n, o) = (kind(new), kind(old)); if matches!(n, "invite" | "decline" | "boot" | "in") || matches!(o, "invite" | "decline" | "boot" | "in") { return new == old || n == "leave" } n == o || n == "leave" || matches!(n, "host" | "party") && matches!(o, "host" | "party" | "leave") }
/// An order as it may stand in the log: no key, no invitation, no address.
fn plain(t: &str) -> &str { match (kind(t), t.split_once(' ').map_or("", |x| x.1)) { ("party", _) => "join", ("star", "leave" | "on" | "off") => t, ("star", _) => "star", _ => t } }
/// One order at a time: party.do is written when the last one has been taken away. Of two of the same kind only the later counts, and stopping calls everything off.
pub fn order(t: &str) {
    l!("FRIENDS order: {}", plain(t)); if star::trying().is_some() { if let Ok(mut s) = star::TRY.lock() { if let Some(s) = s.as_mut() { star::pretend(Arc::make_mut(&mut s.1), t); } } return touch() }
    let kind = kind(t); if matches!(kind, "host" | "party" | "leave" | "star") { if let Ok(mut a) = ASKED.lock() { *a = Some((std::time::Instant::now(), matches!(t, "leave" | "star leave"))); } }
    let Ok(mut o) = OUT.lock() else { return }; o.wait.retain(|x| !needless(t, x)); o.wait.push(t.into()); if !o.runs { o.runs = true; std::thread::spawn(post); } drop(o); touch();
}
fn post() {
    let f = worn_file("party.do"); loop {
        // eight seconds: nobody reads it, and the page says so; a minute: it is taken back, or it would be done at some later start
        let mut n = 0; while std::path::Path::new(&f).exists() && n < 1200 { std::thread::sleep(std::time::Duration::from_millis(50)); n += 1; if n == 160 { l!("FRIENDS nobody takes the orders"); if let Ok(mut o) = OUT.lock() { o.deaf = true; } touch(); } } if n == 1200 { let _ = std::fs::remove_file(&f); }
        let Ok(mut o) = OUT.lock() else { return }; if n < 1200 && o.deaf { o.deaf = false; touch(); }
        if o.wait.is_empty() { o.runs = false; return } let t = o.wait.remove(0); drop(o);
        if std::fs::write(f.clone() + ".w", t + "\n").and_then(|_| std::fs::rename(f.clone() + ".w", &f)).is_err() { l!("FRIENDS an order could not be written"); if let Ok(mut o) = OUT.lock() { o.deaf = true; } touch(); std::thread::sleep(std::time::Duration::from_millis(500)); }
    }
}
/// The bots' skill as just chosen, until party.py says the same.
static CHOSEN: Mutex<Option<(u32, std::time::Instant)>> = Mutex::new(None);
fn chosen(told: u32) -> u32 { CHOSEN.lock().ok().and_then(|c| *c).filter(|x| x.1.elapsed().as_secs() < 6).map_or(told, |x| x.0) }
fn choose(v: u32) { if let Ok(mut c) = CHOSEN.lock() { *c = Some((v, std::time::Instant::now())); } order(&format!("skill {v}")); }
/// Are there to be bots? The BOTS button above LAUNCH says it (user/lineup.txt), and this page and F10 show and change the same. How many come nobody chooses: as many as the match has room for and the PC carries (tools/party.py number(), tools/crew.py).
pub fn any() -> bool { way() != 3 }
/// How good they are: user/crew.txt, by way of party.py.
pub fn skill() -> u32 { chosen(now().map_or(3, |p| p.bots[2])).clamp(1, 5) }
/// F10: 0 none, 1 to 5 that good, and on both teams if there were none.
pub fn bots(k: u32) { if k == 0 { return set_way(3) } choose(k.min(5)); if !any() { set_way(0); } }
pub fn good(k: u32) { choose(k.clamp(1, 5)); }
/// Everything on the clipboard, as one line. None: another program has it open at this moment.
fn clipboard() -> Option<String> { unsafe {
    #[link(name = "user32")] extern "system" { fn OpenClipboard(w: usize) -> i32; fn GetClipboardData(f: u32) -> usize; fn CloseClipboard() -> i32; } extern "system" { fn GlobalLock(h: usize) -> *const u16; fn GlobalUnlock(h: usize) -> i32; }
    let mut n = 0; while OpenClipboard(0) == 0 { n += 1; if n == 6 { return None } std::thread::sleep(std::time::Duration::from_millis(8)); }
    let h = GetClipboardData(13); let mut o = String::new(); if h != 0 { let p = GlobalLock(h); if !p.is_null() { let mut n = 0; while n < 8000 && *p.add(n) != 0 { n += 1; } o = String::from_utf16_lossy(std::slice::from_raw_parts(p, n)); GlobalUnlock(h); } } CloseClipboard(); Some(o.split_whitespace().collect::<Vec<_>>().join(" "))
} }
/// The key of a star (D1S-), an invitation (D1J-) or a friend's answer (D1A-) in a text with anything around it, or address and code. Whether it is a good one is for party.py to say.
fn found(t: &str) -> Option<String> {
    let big = t.to_ascii_uppercase(); if let Some(i) = big.find("D1S-") { return Some(t[i..].chars().take(1900).collect::<String>().trim().into()) } if let Some(i) = big.find("D1J-").or_else(|| big.find("D1A-")) { return Some(t[i..].chars().take(900).collect::<String>().trim().into()) }
    let w: Vec<&str> = t.split(|c: char| c.is_whitespace() || ",;\"'`<>()".contains(c)).map(|x| x.trim_end_matches(['.', ':', '!', '?'])).map(|x| x.trim_end_matches(['.', ':', '!', '?'])).filter(|x| !x.is_empty()).collect(); let code = |x: &str| { let g: Vec<&str> = x.split('-').collect(); g.len() == 4 && g.iter().all(|g| g.len() == 5 && g.bytes().all(|b| b.is_ascii_alphanumeric())) };
    let i = w.iter().position(|x| code(x))?; let place = |x: &&&str| (4..=100).contains(&x.len()) && x.contains(['.', ':']) && !x.contains('/') && x.bytes().all(|b| b.is_ascii_alphanumeric() || b".:-[]%".contains(&b)); let a = w[..i].iter().rev().find(place).or_else(|| w[i..].iter().find(place))?; Some(format!("{a} {}", w[i]))
}
/// A sentence under the button that was just pressed; whether the invitation was copied, and the last one of our own.
static SAID: Mutex<String> = Mutex::new(String::new()); static DONE: AtomicU64 = AtomicU64::new(0); static OWN: Mutex<String> = Mutex::new(String::new());
fn say(t: &str) { if let Ok(mut s) = SAID.lock() { *s = t.into(); } touch(); }
pub fn opened() { say(""); }
fn join(hosting: bool) {
    let Some(t) = clipboard() else { return say("Another program is using the clipboard. Press it once more.") }; let own = OWN.lock().map(|x| x.clone()).unwrap_or_default();
    match found(&t).filter(|x| !star::key(x)) { Some(x) if !own.is_empty() && x.contains(&own) => say("That is your own invitation. Send it to your friend: they press this, not you."), Some(x) => { say(""); order(&format!("join {x}")); }, None if hosting => say("There is no answer to paste. Your friend's game shows one when it does not get in: let them send it to you, copy it, then press this."), None => say("There is no invitation to paste yet. Copy the invitation your friend sent you, then press this.") }
}
fn bring(p: &Party) { let t = if p.state == "hosting" { &p.invite } else { &p.answer }; let ok = !t.is_empty() && copy(t); if ok { if let Ok(mut o) = OWN.lock() { *o = t.clone(); } DONE.store(unsafe { GetTickCount64() }, Relaxed); say(""); } else { DONE.store(0, Relaxed); say("Not copied: another program is using the clipboard. Press it once more."); } }
pub const HOST: usize = 0; pub const JOIN: usize = 1; const COPY: usize = 2; const LEAVE: usize = 3; const BOTS: usize = 4; const SKILL: usize = 5; const SIDE_: usize = 6;
/// A button of the page. sure: LEAVE was pressed a moment ago already.
pub(super) fn act(what: usize, d: i32, sure: bool, s: &mut State) {
    if what >= star::PASTE { return star::act(what, d, sure, s) } let p = now().unwrap_or_default(); match what {
        HOST => { say(""); order("host"); } JOIN => join(p.state == "hosting"), COPY => bring(&p), BOTS => next_way(d), SKILL => choose((chosen(p.bots[2]).max(1) as i32 + d).clamp(1, 5) as u32),
        SIDE_ => { let _ = std::fs::write(teams::file(), if d > 0 { "with" } else { "against" }); }
        _ => if sure || p.friends().count() == 0 { say(""); order("leave"); } else { s.sure = Some("leave".into()); s.sure_at = Some(std::time::Instant::now()); } } touch();
}
/// `party ..` on the live link.
pub fn told(l: &str) -> String {
    let t = l.trim()["party".len()..].trim(); if !on() { return "D1_PARTY=1 is not set".into() } let w = t.split(' ').next().unwrap_or("");
    match w { "" => {} "host" | "leave" | "new" => order(w), "star" if found(t).is_some_and(|x| star::key(&x)) => order(&format!("star {}", found(t).unwrap_or_default())), "star" => return star::told(&t[4..]), "invite" | "accept" | "bring" | "decline" | "boot" | "lead" | "join" if t[w.len()..].trim().parse::<u32>().is_ok() => order(t), "fireteam" => order(if t.ends_with(" lead") { "fireteam lead" } else { "fireteam leave" }), "join" => match found(&t[4..]) { Some(x) => order(&format!("join {x}")), None => return "no invitation in that".into() }, "bots" => match WAYS.iter().position(|x| x.0 == t[4..].trim()) { Some(i) => set_way(i), None => return "party bots both|enemy|mine|off".into() }, "skill" => match t[5..].trim().parse::<u32>() { Ok(n @ 1..=5) => choose(n), _ => return "party skill 1 to 5".into() }, "say" => { wait::hush(); chat::tell("Friends", t[3..].trim()); } "wait" => return wait::told(&t[4..]), "fits" => return fits(), _ => return "party | party star STATE (shows it, made up) | star KEY | invite N | join N | accept N | decline N | fireteam leave | host | join TEXT | leave | bots both, enemy, mine, off | skill N | say TEXT | wait | fits".into() }
    let shown = there(); let line = LINE.lock().map(|b| format!("line in orbit {} at {:.0},{:.0}", if shown { "shown" } else { "not shown" }, b.at.0, b.at.1)).unwrap_or_default(); let deaf = OUT.lock().is_ok_and(|o| o.deaf);
    match now() { None => format!("nothing heard from party.py; {line}"), Some(p) => format!("{}: number {}, host {}, invitation {}, answer {}, way {}, bots {:?} (wanted, there, skill), friend {}, here: {}; {}; {line}{}", p.state, p.me, p.person, if p.invite.is_empty() { "none" } else { "yes" }, if p.answer.is_empty() { "none" } else { "yes" }, if p.home { "home" } else { "internet" }, p.bots, ["either side", "with", "against"][teams::wish()], p.all.iter().map(|x| format!("{} {} {} {}", x.n, x.kind, x.name, x.ms.map_or("-".into(), |m| m.to_string()))).collect::<Vec<_>>().join(", "), p.words, if p.star.is() { format!("; star {} {}, {} on it, {} invitations", p.star.state, p.star.name, p.crowd.len(), p.invited.len()) } else { "; no star".into() } + if deaf { "; ORDERS ARE NOT TAKEN" } else { "" }) }
}
// ---- the page ----
struct Sheet<'a> { at: (f32, f32), o: &'a mut Vec<Op>, hits: &'a mut Vec<([f32; 4], Act)> }
impl Sheet<'_> {
    fn hot(&self, r: &[f32; 4]) -> bool { self.at.0 >= r[0] && self.at.0 < r[0] + r[2] && self.at.1 >= r[1] && self.at.1 < r[1] + r[3] }
    fn text(&mut self, x: f32, y: f32, size: usize, c: [u8; 3], side: i32, t: &str) { self.o.push(Op::Text(x, y, size, c, side, t.into())); }
    /// Lines below each other; -> where the next would be.
    fn lines(&mut self, x: f32, y: f32, w: f32, c: [u8; 3], t: &str) -> f32 { let mut y = y; for l in wrap(t, 0, w) { self.text(x, y, 0, c, -1, &l); y += 28.0; } y }
    /// As pages.rs has it. main: the one that is meant to be pressed.
    fn button(&mut self, r: [f32; 4], t: &str, on: bool, main: bool, a: Act) { let hot = self.hot(&r); frame(self.o, r, hot, main); if on { corner(self.o, r); } self.text(r[0] + r[2] / 2.0, r[1] + r[3] / 2.0, main as usize, WHITE, 0, t); self.hits.push((r, a)); }
    fn step(&mut self, x: f32, y: f32, w: f32, name: &str, value: &str, a: usize) { for (i, r) in stepper(self.o, self.at, [x, y, w, 34.0], name.into(), value.into()).into_iter().enumerate() { self.hits.push((r, Act::Party(a, if i == 0 { -1 } else { 1 }))); } }
    /// The bots: which team gets them or none, as the button above LAUNCH; how good; and in a sentence what comes of it. 140 high.
    fn crew(&mut self, x: f32, y: f32, p: &Party) {
        self.step(x, y, 620.0, "Bots", LONG7[way()], BOTS); self.step(x, y + 42.0, 620.0, "How good they are", ["", "Easy", "Casual", "Good", "Very good", "Merciless"][chosen(p.bots[2]).clamp(1, 5) as usize], SKILL);
        let (h, want, few) = (p.bots[1], p.due, any() && !p.short.is_empty()); let t = if !any() { if h == 0 { "No bots.".into() } else { "They leave in a few minutes.".to_string() } } else if few { if p.short.starts_with("There is") { let why = if p.short.contains("processor") { "the processor carries no more beside your own game" } else { "each needs 1.5 GB of memory, and 3 GB stay free for your game" }; format!("{} can come: {why}.", match want { 0 => "None".to_string(), 1 => "Only one".into(), n => format!("Only {n}") }) } else { p.short.clone() } } else if want == 0 { "They fill the places that are left in a match.".into() } else if h >= want { if want == 1 { "It is here.".into() } else { "They are all here.".into() } } else { format!("{h} of {want} here. A search waits until the others have loaded, a minute or two.") };
        for (i, l) in wrap(&t, 0, 616.0).iter().take(2).enumerate() { self.text(x, y + 92.0 + 25.0 * i as f32, 0, if few { GOLD } else { GREY }, -1, l); }
    }
    fn people(&mut self, x: f32, y: f32, w: f32, p: &Party) { self.text(x, y + 14.0, 1, WHITE, -1, "Who is here"); let most = 12; let n = p.all.len(); let show = if n > most { most - 1 } else { n };
        for (i, z) in p.all.iter().take(show).enumerate() { let y = y + 38.0 + 38.0 * i as f32; let bot = z.kind == "bot"; frame(self.o, [x, y, w, 34.0], false, false); if z.kind == "you" { self.o.push(Op::Box([x, y, 4.0, 34.0], WHITE)); } self.text(x + 14.0, y + 17.0, 0, if bot { FAINT } else { WHITE }, -1, &short(if z.name.is_empty() { "Guardian" } else { &z.name }, w - 290.0));
            self.text(x + w - 130.0, y + 17.0, 0, GREY, 1, match z.kind.as_str() { "you" => "you", "host" => "their game", "bot" => "bot", _ => "friend" }); if let Some(m) = z.ms.filter(|_| z.kind != "you") { self.text(x + w - 14.0, y + 17.0, 0, if m < 100 { UPTO } else if m < 180 { GOLD } else { DOWN }, 1, &format!("{} ms", m.min(9999))); } }
        if n > show { self.text(x + 14.0, y + 38.0 + 38.0 * show as f32 + 17.0, 0, GREY, -1, &format!("and {} more", n - show)); } if n == 0 { self.text(x + 14.0, y + 55.0, 0, GREY, -1, "Nobody yet."); } }
}
const NEXT: &str = "Choose the same playlist in the Crucible.";
/// The page's part of layout(): x, y the corner of its content, 1260 wide, down to 905.
pub(super) fn layout(s: &State, x: f32, y: f32, at: (f32, f32), o: &mut Vec<Op>, hits: &mut Vec<([f32; 4], Act)>) {
    let p = now(); let asked = ASKED.lock().ok().and_then(|a| *a).filter(|a| a.0.elapsed().as_secs() < 8).map(|a| a.1); let said = SAID.lock().map(|x| x.clone()).unwrap_or_default(); let copied = DONE.load(Relaxed) != 0 && unsafe { GetTickCount64() } < DONE.load(Relaxed) + 20_000;
    let sure = s.sure.as_deref() == Some("leave") && s.sure_at.is_some_and(|t| t.elapsed().as_secs() < 5); let deaf = OUT.lock().is_ok_and(|x| x.deaf); let p = p.as_deref().filter(|_| !deaf); let q = &mut Sheet { at, o, hits }; if starry(p) { star::page(p, asked, &said, sure, x, y, q); } else { draw(p, asked, &said, copied, sure, x, y, q); }
    if BARE.load(Relaxed) { let k = controls::key_of(1); let k = match k.as_deref() { None => "B".to_string(), Some("@o") => "○".into(), Some(k) => k.trim_start_matches(['!', '#', '@']).into() }; let w = long("Back", 0); let r = [1790.0 - w - long(&k, 0) - 32.0, FOOT + 8.0, w + long(&k, 0) + 44.0, 40.0]; let hot = at.0 >= r[0] && at.0 < r[0] + r[2] && at.1 >= r[1] && at.1 < r[1] + r[3];
        o.push(Op::Text(1790.0 - w - 12.0, FOOT + 28.0, 0, GOLD, 1, k)); o.push(Op::Text(1790.0, FOOT + 28.0, 0, if hot { WHITE } else { FAINT }, 1, "Back".into())); hits.push((r, Act::Close)); }      // in orbit the game has no "Dismiss" there
}
/// The page of the star; the other one only while this PC is open to friends or in a friend's game by an invitation.
fn starry(p: Option<&Party>) -> bool { p.is_none_or(|p| p.star.is() || matches!(p.state.as_str(), "solo" | "failed")) }
/// p: None when nothing is heard of party.py. asked: something is under way (true: stopping).
#[allow(clippy::too_many_arguments)] fn draw(p: Option<&Party>, asked: Option<bool>, said: &str, copied: bool, sure: bool, x: f32, y: f32, q: &mut Sheet) {
    let none = Party { state: "solo".into(), ..Default::default() }; let quiet = p.is_none(); let p = p.unwrap_or(&none); let state = match asked { Some(true) => "stopping", Some(false) if matches!(p.state.as_str(), "solo" | "failed") => "starting", _ => p.state.as_str() };
    // how things stand, in a sentence
    let words = match (quiet, state) { (true, _) => "The part of the game that connects you to others does not answer. Close the game and start it again.", (_, "stopping") => "One moment ...", (_, "starting") if asked.is_some() => "One moment ...", (_, "solo") if p.words.is_empty() => "You are playing by yourself.", _ if !p.words.is_empty() => &p.words, (_, "starting") => "Your game is being opened for your friends ...", (_, "joining") => "Looking for your friend's game ...", (_, "hosting") => "Your game is open for your friends.", (_, "joined") => "You are in your friend's game.", (_, "again") => "The game closes now and starts again by itself. It joins your friend then.", _ => "That did not work." };
    let c = match state { _ if quiet => DOWN, "failed" => DOWN, "hosting" | "joined" => UPTO, "solo" => GREY, _ => GOLD }; let l = wrap(words, 0, 1190.0); let n = l.len().clamp(1, 3); let high = 18.0 + 28.0 * n as f32; q.o.push(Op::Box([x, y, 1260.0, high], ROW)); q.o.push(Op::Disc(x + 24.0, y + 23.0, 8.0, c, c, 1.0)); for (i, t) in l.iter().take(3).enumerate() { q.text(x + 48.0, y + 23.0 + 28.0 * i as f32, 0, WHITE, -1, t); }
    let y0 = y; let y = y + high + 24.0; let end = y0 + 636.0;      // the last row: what to do next, and stopping
    match state {
        "hosting" => { let have = !p.invite.is_empty(); q.text(x, y + 14.0, 1, WHITE, -1, "Invitation");
            if have { q.button([x, y + 38.0, 620.0, 54.0], if copied { "Copied" } else { "Copy invitation" }, false, true, Act::Party(COPY, 0)); } else { q.o.push(Op::Box([x, y + 38.0, 620.0, 54.0], ROW)); q.text(x + 310.0, y + 65.0, 0, GREY, 0, "It is on its way ..."); }
            let t = if !said.is_empty() { said } else if p.home { "This one works in your home network only. Send it to your friend: they copy it and paste it on this page of theirs." } else { "Send it to your friend, on Discord for example. They copy it and paste it on this page of theirs." }; for (i, l) in wrap(t, 0, 610.0).iter().take(2).enumerate() { q.text(x, y + 114.0 + 28.0 * i as f32, 0, if said.is_empty() { GREY } else { GOLD }, -1, l); }
            q.button([x, y + 164.0, 620.0, 34.0], "Paste a friend's answer", false, false, Act::Party(JOIN, 0));      // from behind a router that keeps them out (party.py: answer)
            let y1 = y + 222.0; q.crew(x, y1, p);
            let y2 = y1 + 140.0; q.o.push(Op::Box([x, y2, 620.0, 34.0], ROW)); q.text(x + 14.0, y2 + 17.0, 0, WHITE, -1, "Your friend plays"); let w = teams::wish(); q.button([x + 250.0, y2, 180.0, 34.0], "With you", w == 1, false, Act::Party(SIDE_, 1)); q.button([x + 440.0, y2, 180.0, 34.0], "Against you", w == 2, false, Act::Party(SIDE_, -1)); q.text(x, y2 + 56.0, 0, GREY, -1, "Counts from the next match on.");
            q.people(x + 640.0, y, 620.0, p); leave(q, x, end, if sure { "Sure? Your friends lose the game" } else { "Close it to friends" }, sure, NEXT); }
        "joined" => { q.text(x, y + 14.0, 1, WHITE, -1, "What to do now"); let z = q.lines(x, y + 54.0, 600.0, FAINT, "Open the Director from orbit and go to the Crucible. When your friend chooses the same playlist, the game puts you in one match."); q.lines(x, z + 16.0, 600.0, GREY, if p.nogame { "Whoever has bots turned on brings them for everybody." } else { "Your friend decides about bots, and whether you play with or against each other." });
            q.people(x + 640.0, y, 620.0, p); leave(q, x, end, if sure { "Sure?" } else { "Leave" }, sure, NEXT); }
        "again" | "stopping" => {}
        // their router keeps us out: our answer has to get there by hand
        _ => { let mut y = y; if !p.answer.is_empty() && state == "joining" { q.button([x, y, 620.0, 54.0], if copied { "Copied" } else { "Copy your answer" }, false, true, Act::Party(COPY, 0)); let t = if said.is_empty() { "Send it to your friend. They copy it and paste it on this page of theirs. Leave this page open or shut, it goes on by itself." } else { said }; q.lines(x + 640.0, y + 14.0, 610.0, if said.is_empty() { GREY } else { GOLD }, t); y += 84.0; } leave(q, x, y, "Stop", false, "") } }
}
fn leave(q: &mut Sheet, x: f32, y: f32, t: &str, sure: bool, next: &str) { q.button([x, y, 400.0, 44.0], t, sure, false, Act::Party(LEAVE, 0)); q.text(x + 640.0, y + 22.0, 1, GOLD, -1, next); }
/// The keys with arrows and the D-pad go from button to button: the nearest one that lies that way.
pub(super) fn go(b: &[bool; 14], was: &[bool; 14], s: &State) -> Option<(f32, f32)> { next(&super::layout(1, s).1, s.at, (0..4).find(|&i| b[i] && !was[i])?) }
fn next(h: &[([f32; 4], Act)], at: (f32, f32), i: usize) -> Option<(f32, f32)> {
    let inside = |r: &[f32; 4]| at.0 >= r[0] && at.0 < r[0] + r[2] && at.1 >= r[1] && at.1 < r[1] + r[3]; let here = h.iter().find(|x| inside(&x.0)).map_or([at.0, at.1, 0.0, 0.0], |x| x.0);
    let (dx, dy) = [(0.0, -1.0), (0.0, 1.0), (-1.0, 0.0), (1.0, 0.0)][i]; let mid = |r: &[f32; 4]| (r[0] + r[2] / 2.0, r[1] + r[3] / 2.0); let c = mid(&here);
    // how far from edge to edge that way, and how far beside it: what overlaps is not beside at all
    h.iter().filter(|x| x.1 != Act::Close).filter_map(|(r, _)| { let m = mid(r); let on = (m.0 - c.0) * dx + (m.1 - c.1) * dy; if on < 6.0 { return None } let gap = |a: f32, w: f32, b: f32, v: f32| (b - a - w).max(a - b - v).max(0.0); let beside = if dx != 0.0 { gap(here[1], here[3], r[1], r[3]) + 0.1 * (m.1 - c.1).abs() } else { gap(here[0], here[2], r[0], r[2]) + 0.1 * (m.0 - c.0).abs() }; let far = if dx != 0.0 { gap(here[0], here[2], r[0], r[2]) } else { gap(here[1], here[3], r[1], r[3]) }; Some((far + 3.0 * beside, m)) }).min_by(|a, b| a.0.total_cmp(&b.0)).map(|x| x.1)
}
/// Where the cursor begins when a key opened the page: on its first button. While an invitation waits, beside the heading, where there is none: the next press would be the answer (until 28 Dec 2026 it was "Join").
pub(super) fn first(s: &State) -> Option<(f32, f32)> { let h = super::layout(1, s).1; if h.iter().any(|x| matches!(x.1, Act::Party(star::YES, _))) { return Some((960.0, 160.0)) } h.first().map(|(r, _)| (r[0] + r[2] / 2.0, r[1] + r[3] / 2.0)) }
// ---- the line in orbit ----
/// The page was opened from orbit: there is no bar of the game's above it and none below, so it covers everything.
pub static BARE: AtomicBool = AtomicBool::new(false);
/// It hangs on SET DESTINATION as the bots button hangs on LAUNCH: that one's black sheet is 401 x 53 (recorded on 25 Dec 2026: 102, 795 with the cursor in the middle, six more under the cursor), its icon reaches 25 above it, and the
/// place above is empty on every picture of orbit there is. Drawn with the game's own shader, so it lies under the cursor, moves and fades with the rest, and goes when the screen goes. pop: a sheet across the picture (news, Trials) lies over it.
struct Hung { mem: usize, turn: usize, key: (u32, u32, String, usize), hover: f32, at: (f32, f32), frame: u64, pop: u64 } static LINE: Mutex<Hung> = Mutex::new(Hung { mem: 0, turn: 0, key: (0, 0, String::new(), 0), hover: 0.0, at: (0.0, 0.0), frame: 0, pop: 0 });
/// Can it be pressed now? By what was on the last pictures, not by time or by what was pressed before: so it answers after a long stall as well.
pub fn there() -> bool { on() && !open() && LINE.lock().is_ok_and(|b| seen(b.frame) && (b.pop == 0 || b.pop + 3 < b.frame)) }
pub fn over() -> bool { false }
fn orbit(f: u64) -> bool { static IS: Mutex<(u64, bool)> = Mutex::new((u64::MAX, false)); let Ok(mut i) = IS.lock() else { return false }; if i.0 != f { *i = (f, gamelog::latest().starts_with("setup:orbit ")); } i.1 }
pub unsafe fn hang(r: &pm4::Regs, d: &pm4::Draw) -> Option<(pm4::Regs, pm4::Draw)> {
    let f = kmd::frames() as u64; if !orbit(f) { return None } let (lo, hi) = extent(r, d)?; let (w, h) = (hi[0] - lo[0], hi[1] - lo[1]); if w >= 1900.0 && (800.0..=850.0).contains(&h) && (80.0..=140.0).contains(&lo[1]) { LINE.lock().ok()?.pop = f; return None }
    let more = w - 401.0; if !(-0.6..=7.0).contains(&more) || (h - 53.0 - more).abs() > 1.2 || !(0.0..=260.0).contains(&lo[0]) || !(700.0..=900.0).contains(&lo[1]) { return None } let (t, c, _, ink) = flat(r)?; if ink[0] != 0.0 || ink[1] != 0.0 || ink[2] != 0.0 || !(0.0..=0.5).contains(&ink[3]) || (c[0] - 1.0).abs() > 0.05 { return None }
    LINE.lock().ok()?.frame = f; None      // nothing is drawn (the owner, 27 Dec 2026: not in orbit, the button is in the roster); that SET DESTINATION is there tells that Y may open the page
}
// ---- `party fits` and the tests ----
fn samples() -> Vec<(&'static str, Party)> {
    let who = |l: &[(u8, &str, Option<u32>, &str)]| l.iter().map(|x| Person { n: x.0, name: x.1.into(), ms: x.2, kind: x.3.into() }).collect::<Vec<_>>(); let long = "The other PC answers, but it did not let us in: this invitation is an old one. It is a new one whenever the host has started again, so ask your friend for the invitation of today and copy all of it, from the first letter to the last one, then press this again.";
    let many: Vec<Person> = who(&[(7, "WWWWWWWWWWWWWWW", None, "you")]).into_iter().chain((8..12).chain(26..32).map(|n| Person { n, name: "MWMWMWMWMWMWMWM".into(), ms: Some(40 * n as u32), kind: "friend".into() })).chain((2..7).map(|n| Person { n, name: "Bot of this PC".into(), ms: None, kind: "bot".into() })).collect();
    let make = |state: &str, words: &str, all: Vec<Person>, bots: [u32; 3], home: bool| Party { state: state.into(), me: 7, person: 7, words: words.into(), invite: if state == "hosting" { "D1J-TEST".into() } else { String::new() }, answer: if state == "joining" && !words.is_empty() { "D1A-TEST".into() } else { String::new() }, home, bots, due: bots[1], short: if bots[1] < bots[0] { "There is room for only 2 bots on this PC right now, not 5: memory.".into() } else { String::new() }, all, ..Default::default() };
    vec![("solo", make("solo", "", vec![], [0; 3], false)), ("solo with bots", make("solo", "", vec![], [11, 2, 3], false)), ("failed", make("failed", long, vec![], [0; 3], false)), ("starting", make("starting", "", vec![], [0; 3], false)), ("alone", make("hosting", "", who(&[(7, "Guardian", None, "you")]), [5, 2, 3], false)), ("hosting", make("hosting", "Your game is open. One friend is here.", who(&[(7, "Guardian", None, "you"), (9, "Anna", Some(48), "friend"), (2, "Kestrel", None, "bot"), (3, "Old Ironside", None, "bot"), (4, "nightjar", None, "bot")]), [3, 3, 3], false)),
        ("home", make("hosting", long, many.clone(), [5, 5, 5], true)), ("joining", make("joining", "", vec![], [0; 3], false)), ("answer", make("joining", long, vec![], [0; 3], false)), ("joined", make("joined", "You are in Anna's game.", who(&[(7, "Anna", Some(48), "host"), (9, "Guardian", None, "you"), (2, "Kestrel", Some(50), "bot")]), [1, 1, 3], false)), ("crowd", make("joined", long, many, [5, 5, 5], false)), ("again", make("again", "", vec![], [0; 3], false))]
}
/// Every state of the page laid out: which words lie on others, or outside, or run over the button they stand on?
pub fn fits() -> String {
    let mut bad = vec![]; let mut all = 0; let more = "There is no invitation to paste yet. Copy the invitation your friend sent you, then press this."; let [px, py, pw, ph] = PANELS[1];
    let stars: Vec<(&str, Party)> = star::KINDS.iter().filter_map(|k| Some((*k, star::sample(k)?))).collect();
    for (n, p) in samples().iter().chain(&stars).map(|x| (x.0, Some(&x.1))).chain([("silent", None)]) { for (said, copied, sure, first) in [("", false, false, 0), (more, true, true, 0), ("", false, false, star::LIST)] { all += 1; let (mut o, mut h) = (vec![], vec![]); { let q = &mut Sheet { at: (4.0, 4.0), o: &mut o, hits: &mut h };
        if starry(p) { let pick = p.map_or(0, |p| star::nth(p, first + 5)); star::draw(p, None, said, sure, pick, first, px + 30.0, py + 96.0, q); } else { draw(p, None, said, copied, sure, px + 30.0, py + 96.0, q); } }
        let r: Vec<([f32; 4], &String)> = o.iter().filter_map(|o| if let Op::Text(x, y, z, _, side, t) = o { let w = long(t, *z); let h = [19.0, 24.0, 32.0][(*z).min(2)] * 0.72; Some(([x - match side { -1 => 0.0, 0 => w / 2.0, _ => w }, y - h / 2.0, w, h], t)) } else { None }).collect();
        for (i, (a, t)) in r.iter().enumerate() { if a[0] < px + 28.0 || a[0] + a[2] > px + pw - 28.0 || a[1] < py + 90.0 || a[1] + a[3] > py + ph - 6.0 { bad.push(format!("{n}: '{t}' outside")); } if let Some((_, u)) = r[..i].iter().find(|(c, _)| a[0] + 2.0 < c[0] + c[2] && c[0] + 2.0 < a[0] + a[2] && a[1] + 2.0 < c[1] + c[3] && c[1] + 2.0 < a[1] + a[3]) { bad.push(format!("{n}: '{t}' on '{u}'")); }
            if let Some((b, _)) = h.iter().find(|(b, _)| a[1] >= b[1] && a[1] < b[1] + b[3] && a[0] + a[2] / 2.0 >= b[0] && a[0] + a[2] / 2.0 < b[0] + b[2]) { if a[0] < b[0] + 6.0 || a[0] + a[2] > b[0] + b[2] - 6.0 { bad.push(format!("{n}: '{t}' runs over its button")); } } }
        for (i, (a, _)) in h.iter().enumerate() { if h[..i].iter().any(|(c, _)| a[0] < c[0] + c[2] && c[0] < a[0] + a[2] && a[1] < c[1] + c[3] && c[1] < a[1] + a[3]) { bad.push(format!("{n}: two buttons on each other")); } } } }
    for x in &bad { l!("FITS {x}"); } format!("{} of {all} do not fit: {}", bad.len(), bad.join(" | "))
}
#[cfg(test)] mod tests { use super::*;
    #[test] fn finds_an_invitation() {
        assert_eq!(found("hey! `D1J-ABCD EFGH` see you").as_deref(), Some("D1J-ABCD EFGH` see you")); assert_eq!(found("d1j-abc").as_deref(), Some("d1j-abc")); assert_eq!(found("mine: D1A-XY").as_deref(), Some("D1A-XY")); assert_eq!(found("ДЕНЬ ß D1J-Q2").as_deref(), Some("D1J-Q2"));
        assert_eq!(found("a.example:1200 AAAAA-BBBBB-CCCCC-DDDDD").as_deref(), Some("a.example:1200 AAAAA-BBBBB-CCCCC-DDDDD")); assert_eq!(found("address: a.example, code: AAAAA-BBBBB-CCCCC-DDDDD.").as_deref(), Some("a.example AAAAA-BBBBB-CCCCC-DDDDD"));
        for t in ["", "hello", "a.example", "https://a.example/x AAAAA-BBBBB-CCCCC-DDDDD", "AAAAA-BBBBB-CCCCC-DDDDD"] { assert_eq!(found(t), None, "{t}"); } }
    /// With the D-pad alone, from the button the page opens on: is every other one reached?
    #[test] fn the_dpad_reaches_every_button() {
        let stars: Vec<(&str, Party)> = star::KINDS.iter().filter_map(|k| Some((*k, star::sample(k)?))).collect(); for (n, p) in samples().iter().chain(&stars) { let (mut o, mut h) = (vec![], vec![]); { let q = &mut Sheet { at: (4.0, 4.0), o: &mut o, hits: &mut h }; if starry(Some(p)) { star::draw(Some(p), None, "", false, star::nth(p, 1), 0, 330.0, 214.0, q); } else { draw(Some(p), None, "", false, false, 330.0, 214.0, q); } }
            if h.is_empty() { continue } let mid = |r: &[f32; 4]| (r[0] + r[2] / 2.0, r[1] + r[3] / 2.0); let mut seen = vec![mid(&h[0].0)]; let mut k = 0; while k < seen.len() { for i in 0..4 { if let Some(m) = next(&h, seen[k], i) { if !seen.contains(&m) { seen.push(m); } } } k += 1; }
            for (r, a) in &h { assert!(seen.contains(&mid(r)), "{n}: {a:?} is out of reach"); } } }
    /// Letters of Windows in the place of the game's, so that widths and pictures are nearly real.
    fn letters_of_windows() { WIDE.store(1920, Relaxed); for i in 0..CUTS.len() { let p = px(i); letters(CUTS[i].0, p, (0..191u32).map(|n| char::from_u32(if n < 95 { n + 32 } else { n + 65 }).map(|c| prompts::foreign(c, p).clone())).collect()); } }
    /// D1_PICTURES=FOLDER cargo test pictures -- --ignored: every page as a picture.
    #[test] #[ignore] fn pictures() { letters_of_windows(); let d = env("D1_PICTURES").unwrap_or(".".into()); let r = fits(); assert!(r.starts_with("0 of "), "{r}"); assert!(long("CONNECT WITH A STAR", 4) < 310.0 && long("Connect with a star", 1) < 440.0); let stars: Vec<(&str, Party)> = star::KINDS.iter().filter_map(|k| Some((*k, star::sample(k)?))).collect(); let [px, py, pw, ph] = PANELS[1];
        for (n, p) in samples().iter().map(|x| (format!("old-{}", x.0), &x.1)).chain(stars.iter().map(|x| (format!("star-{}", x.0), &x.1))) { let (mut o, mut h) = (vec![Op::Box([px, py, pw, ph], DARK)], vec![]); { let q = &mut Sheet { at: (4.0, 4.0), o: &mut o, hits: &mut h }; if starry(Some(p)) { star::draw(Some(p), None, "", false, star::nth(p, 1), 0, px + 30.0, py + 96.0, q); } else { draw(Some(p), None, "", false, false, px + 30.0, py + 96.0, q); } }
            let mut b = [40u8, 52, 62, 255].repeat(1920 * 1080); paint(&mut b, [0, 0, 1920, 1080], 1.0, &ATLAS.lock().unwrap(), &o); let mut f = b"P6 1920 1080 255\n".to_vec(); f.extend(b.chunks(4).flat_map(|c| [c[0], c[1], c[2]])); std::fs::write(format!("{d}/{n}.ppm"), f).unwrap(); } }
    #[test] fn no_press_is_an_answer() { let _one = star::ONE.lock(); star::told("off"); for n in ["invited", "full"] { let p = star::sample(n).unwrap(); let (mut o, mut h) = (vec![], vec![]); { let q = &mut Sheet { at: (4.0, 4.0), o: &mut o, hits: &mut h }; star::draw(Some(&p), None, "", false, 0, 0, 330.0, 214.0, q); } assert!(h.iter().any(|x| matches!(x.1, Act::Party(star::YES, _)))); assert!(!h.iter().any(|(r, _)| (r[0]..r[0] + r[2]).contains(&960.0) && (r[1]..r[1] + r[3]).contains(&160.0)), "{n}"); } }
    #[test] fn every_page_fits() { let r = fits(); assert!(r.starts_with("0 of "), "{r}"); }
    #[test] fn which_order_makes_another_needless() {
        for (new, old, is) in [("join 7", "accept 9", true), ("fireteam lead", "accept 9", false), ("boot 8", "boot 9", false), ("boot 8", "boot 8", true), ("fireteam leave", "join 7", true), ("invite 7", "invite 9", false), ("invite 7", "invite 7", true), ("decline 7", "accept 7", false), ("star leave", "star D1S-X", true), ("star on", "skill 3", false), ("join D1J-X", "host", true), ("join 7", "join D1J-X", false), ("leave", "invite 7", true), ("skill 4", "skill 3", true)] { assert_eq!(needless(new, old), is, "{new} after {old}"); } }
    #[test] fn reads_what_party_says() {
        let p = read("state\thosting\r\nme\t9\r\nperson\t9\r\nwords\tOpen.\r\ninvite\tD1J-X\r\nway\thome\r\nbots\t3\t1\t4\r\nplayer\t9\tMe\t-\tyou\r\nplayer\t11\tAnna\t42\tfriend\r\nplayer\t2\tBot\t-\tbot\r\nsomething\tnew\r\nexpect\t2,3,20\r\nshort\t-\r\n\r\n"); assert_eq!((p.due, p.short.as_str()), (3, ""));
        assert_eq!((p.state.as_str(), p.me, p.person, p.home, p.bots, p.all.len(), p.all[1].ms, p.all[0].ms), ("hosting", 9, 9, true, [3, 1, 4], 3, Some(42), None)); assert_eq!(read("state").state, ""); assert_eq!(p.friends().count(), 1);
        let mut q = p.clone(); q.all.remove(1); assert_eq!(news(&q, &p), ["Anna is here now."]); assert_eq!(news(&p, &q), ["Anna has left."]); assert!(news(&p, &p).is_empty()); let mut q = p.clone(); q.all.pop(); assert!(news(&q, &p).is_empty(), "bots come and go without a word");
        let mut j = p.clone(); j.state = "joined".into(); j.words = "In.".into(); assert_eq!(news(&p, &j), ["In."]); }
}
