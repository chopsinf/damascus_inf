// SPDX-License-Identifier: GPL-2.0-or-later
//! The settings page STATS: what the server adds up of every Crucible match (server/stats.py) and lays beside the account as stats.txt. Nothing is worked out here, only shown.
use super::*;
/// What was chosen: 0 everybody, 1 people, 2 bots; a mode and a character by name, as their numbers can change with the next match. Empty: all.
struct Want { side: usize, mode: String, who: String } static WANT: Mutex<Want> = Mutex::new(Want { side: 0, mode: String::new(), who: String::new() });
const SIDES: [&str; 3] = ["Everybody", "People", "Bots"]; const ALL: [&str; 2] = ["All modes", "All characters"]; const PRIVATE: &str = "Private matches";
#[derive(Default)] struct Sum { key: [usize; 3], n: Vec<String>, last: Vec<usize>, with: String }      // n: matches, wins, losses, kills, deaths, assists, K/D, KDA, win rate, best streak
#[derive(Default)] struct Game { n: usize, when: String, mode: String, map: String, end: String, z: Vec<String> }      // z: kills, deaths and assists three times: everybody, people, bots
#[derive(Default)] struct Book { since: String, past: bool, modes: Vec<String>, who: Vec<String>, sums: Vec<Sum>, games: Vec<Game> }
static BOOK: Kept<Book> = Mutex::new(None);
fn read(t: &str) -> Book { let mut b = Book::default(); for l in t.lines() { let w: Vec<&str> = l.split('\t').collect(); let n = |i: usize| w.get(i).and_then(|x| x.parse::<usize>().ok()).unwrap_or(0); let own = |r: std::ops::Range<usize>| w[r].iter().map(|x| x.to_string()).collect::<Vec<_>>(); match w[0] {
    "since" if w.len() > 1 => { b.since = w[1].into(); b.past = n(2) == 1; } "mode" if w.len() > 2 => b.modes.push(w[2].into()), "who" if w.len() > 2 => b.who.push(w[2].into()),
    "sum" if w.len() > 15 => b.sums.push(Sum { key: [n(1), n(2), n(3)], n: own(4..14), last: w[14].split(',').filter_map(|x| x.parse().ok()).collect(), with: w[15].split(',').filter(|x| !x.is_empty()).map(|x| x.replace(':', " ")).collect::<Vec<_>>().join(", ") }),
    "match" if w.len() > 14 => b.games.push(Game { n: n(1), when: w[2].into(), mode: w[3].into(), map: w[4].into(), end: w[5].into(), z: own(6..15) }), _ => {} } } b }
/// The number of what is chosen in a list; 0: all, also when it is not in there any more.
fn place(l: &[String], t: &str) -> usize { l.iter().position(|x| x == t).map_or(0, |i| i + 1) }
/// One on or back in what a row chooses, round and round.
fn round(now: usize, d: i32, n: usize) -> usize { (now as i32 + d).rem_euclid(n.max(1) as i32) as usize }
pub(super) fn turn(row: usize, d: i32) { let b = kept(&BOOK, "stats.txt", read); let Ok(mut w) = WANT.lock() else { return }; let name = |l: &[String], i: usize| if i == 0 { String::new() } else { l[i - 1].clone() };
    match row { 0 => w.side = round(w.side, d, 3), 1 => w.mode = name(&b.modes, round(place(&b.modes, &w.mode), d, b.modes.len() + 1)), _ => w.who = name(&b.who, round(place(&b.who, &w.who), d, b.who.len() + 1)) } }
type Hits = Vec<([f32; 4], Act)>;
pub(super) fn page(o: &mut Vec<Op>, hits: &mut Hits, at: (f32, f32), x: f32, y: f32) { let b = kept(&BOOK, "stats.txt", read); let Ok(w) = WANT.lock() else { return }; let k = [w.side, place(&b.modes, &w.mode), place(&b.who, &w.who)]; drop(w); draw(o, hits, at, x, y, &b, k); }
fn draw(o: &mut Vec<Op>, hits: &mut Hits, at: (f32, f32), x: f32, y: f32, b: &Book, key: [usize; 3]) {
    let text = |o: &mut Vec<Op>, x: f32, y: f32, size: usize, c: [u8; 3], side: i32, t: String| o.push(Op::Text(x, y, size, c, side, t));
    if b.games.is_empty() { text(o, x, y + 20.0, 1, WHITE, -1, "No matches yet.".into()); text(o, x, y + 54.0, 0, GREY, -1, "Play one in the Crucible, and from then on every match is counted here.".into()); return }
    if !b.since.is_empty() { text(o, x + 1260.0, y - 54.0, 0, GREY, 1, format!("Since {}", b.since)); }
    // what to look at: three fields beside each other, each with its two arrows
    let name = |l: &[String], i: usize, all: &str| if i == 0 { all.to_string() } else { l.get(i - 1).cloned().unwrap_or_default() }; let mut from = x;
    for (i, (t, v, wide, room)) in [("Against", SIDES[key[0].min(2)].to_string(), 380.0, 250.0), ("Mode", name(&b.modes, key[1], ALL[0]), 470.0, 380.0), ("Character", name(&b.who, key[2], ALL[1]), 390.0, 264.0)].into_iter().enumerate() {
        frame(o, [from, y, wide, 44.0], false, false); text(o, from + 14.0, y + 22.0, 0, GREY, -1, t.into()); let left = from + wide - room; text(o, left + room / 2.0, y + 22.0, 0, WHITE, 0, short(&v, room - 92.0));
        for (r, d) in [([left, y, 44.0, 44.0], -1), ([from + wide - 44.0, y, 44.0, 44.0], 1)] { let hot = at.0 >= r[0] && at.0 < r[0] + r[2] && at.1 >= r[1] && at.1 < r[1] + r[3]; if hot { frame(o, r, true, false); } arrow(o, r, d < 0, hot); hits.push((r, Act::Stats(i, d))); }
        from += wide + 10.0; }
    // the numbers: K/D first and largest
    let s = b.sums.iter().find(|s| s.key == key); let n = |i: usize| s.and_then(|s| s.n.get(i)).cloned().unwrap_or(if matches!(i, 6..=8) { "-" } else { "0" }.into());
    for (i, (t, v)) in [("K/D", n(6)), ("KDA", n(7)), ("Win rate", n(8)), ("Matches", n(0)), ("Best streak", n(9)), ("Kills", n(3)), ("Deaths", n(4)), ("Assists", n(5)), ("Wins", n(1)), ("Losses", n(2))].into_iter().enumerate() {
        let r = [x + 254.0 * (i % 5) as f32, y + 56.0 + 80.0 * (i / 5) as f32, 244.0, 72.0]; o.push(Op::Box(r, if i == 0 { HOT } else { DARK })); if i == 0 { o.push(Op::Box([r[0], r[1], 4.0, r[3]], WHITE)); } text(o, r[0] + 122.0, r[1] + 26.0, 3, WHITE, 0, v); text(o, r[0] + 122.0, r[1] + 56.0, 0, GREY, 0, t.into()); }
    let with = s.map_or("", |s| s.with.as_str()); if !with.is_empty() { text(o, x, y + 236.0, 0, GREY, -1, short(&format!("Kills with: {with}"), 1256.0)); }
    // the last ten
    let y = y + 268.0; let right = [930.0, 1030.0, 1140.0, 1246.0]; for (t, at) in [("Last matches", 14.0), ("Mode", 244.0), ("Map", 524.0), ("Result", 746.0)] { text(o, x + at, y, 0, GREY, -1, t.into()); } for (t, at) in ["Kills", "Deaths", "Assists", "K/D"].into_iter().zip(right) { text(o, x + at, y, 0, GREY, 1, t.into()); } o.push(Op::Box([x, y + 15.0, 1260.0, 1.5], LINE));
    let last: Vec<&Game> = s.map_or(vec![], |s| s.last.iter().filter_map(|n| b.games.iter().find(|g| g.n == *n)).take(10).collect());
    if last.is_empty() { text(o, x + 14.0, y + 42.0, 0, WHITE, -1, "No matches of this kind yet.".into()); }
    for (i, g) in last.iter().enumerate() { let r = [x, y + 21.0 + 36.0 * i as f32, 1260.0, 32.0]; let m = r[1] + 16.0; o.push(Op::Box(r, DARK)); let won = g.end == "Victory"; if won { o.push(Op::Box([r[0], r[1], 4.0, r[3]], WHITE)); }
        for (t, at, wide, c) in [(&g.when, 14.0, 222.0, GREY), (&g.mode, 244.0, 270.0, WHITE), (&g.map, 524.0, 212.0, WHITE), (&g.end, 746.0, 100.0, if won { WHITE } else { GREY })] { text(o, x + at, m, 0, c, -1, short(t, wide)); }
        let z = |j: usize| g.z.get(3 * key[0] + j).cloned().unwrap_or_default(); let kd = match (z(0).parse::<f32>(), z(1).parse::<f32>()) { (Ok(k), Ok(d)) => format!("{:.2}", k / d.max(1.0)), _ => "-".into() }; for (v, at) in [z(0), z(1), z(2), kd].into_iter().zip(right) { text(o, x + at, m, 0, WHITE, 1, v); } }
    let note = if b.modes.get(key[1].wrapping_sub(1)).is_some_and(|m| m == PRIVATE) { "Private matches are counted here only, and in no other number." } else if key[0] > 0 { "Counted by who was hit. A match is against people if at least one of the others was a person." } else { "" }; let old = if b.past { "Matches played on other hosts before this version are not counted." } else { "" };
    for (i, t) in [note, old].into_iter().filter(|t| !t.is_empty()).enumerate() { text(o, x, y + 402.0 + 24.0 * i as f32, 0, GREY, -1, t.into()); }
}
#[cfg(test)] mod tests { use super::*;
    fn sample() -> Book { let mut t = String::from("since\t28 September 2026\t1\nmode\t1\tTrials of Osiris\nmode\t2\tIron Banner Mayhem Clash\nmode\t3\tPrivate matches\nwho\t1\tWarlock 1\nwho\t2\tWarlock 2\n"); for a in 0..3 { for m in 0..4 { t += &format!("sum\t{a}\t{m}\t0\t1234\t1000\t234\t123456\t12345\t12345\t10.00\t100.50\t100 %\t123\t9,8,7,6,5,4,3,2,1,0\tHand Cannon:12345,Sniper Rifle:12345,Heavy weapon:12345,Pulse Rifle:12345,Scout Rifle:12345,Auto Rifle:12345\n"); } }
        for n in 0..10 { t += &format!("match\t{n}\t30 September, 23:59\tPrivate Iron Banner Mayhem Clash\tThe Burning Shrine of Time\t{}\t{n}\t0\t123\t1\t2\t3\t4\t5\t6\n", ["Victory", "Cut off"][n % 2]); } read(&t) }
    #[test] fn the_file_is_read() { let b = sample(); assert_eq!((b.modes.len(), b.who.len(), b.sums.len(), b.games.len()), (3, 2, 12, 10)); let s = &b.sums[0]; assert_eq!((s.n[6].as_str(), s.n[9].as_str(), s.last.len()), ("10.00", "123", 10)); assert!(s.with.starts_with("Hand Cannon 12345, Sniper")); assert_eq!(b.games[2].z[6], "4"); for t in ["", "sum\n", "sum\t1\nmatch\t\n\t\t\n", "since"] { assert!(read(t).sums.is_empty()); } }
    #[test] fn round_and_round() { assert_eq!((round(0, -1, 3), round(2, 1, 3), round(0, 1, 1), round(0, -1, 0)), (2, 0, 0, 0)); let l = vec!["a".to_string(), "b".into()]; assert_eq!((place(&l, "b"), place(&l, ""), place(&l, "gone")), (2, 0, 0)); }
    #[test] fn everything_stays_on_the_page() { let [px, py, pw, ph] = PANELS[1]; for b in [sample(), Book::default()] { for key in (0..3).flat_map(|a| (0..4).map(move |m| [a, m, 0])).chain([[0, 0, 2]]) { let (mut o, mut h) = (vec![], vec![]); draw(&mut o, &mut h, (4.0, 4.0), px + 30.0, py + 96.0, &b, key); assert_eq!(h.len(), if b.games.is_empty() { 0 } else { 6 });
        let r: Vec<([f32; 4], &String)> = o.iter().filter_map(|o| if let Op::Text(x, y, z, _, side, t) = o { let w = long(t, *z); let h = [19.0, 24.0, 32.0, 28.0][(*z).min(3)] * 0.72; Some(([x - match side { -1 => 0.0, 0 => w / 2.0, _ => w }, y - h / 2.0, w, h], t)) } else { None }).collect();
        for (i, (a, t)) in r.iter().enumerate() { assert!(a[0] >= px + 28.0 && a[0] + a[2] <= px + pw - 28.0 && a[1] + a[3] < py + ph - 44.0, "{key:?}: '{t}' outside: {a:?}"); if let Some((_, u)) = r[..i].iter().find(|(c, _)| a[0] < c[0] + c[2] && c[0] < a[0] + a[2] && a[1] < c[1] + c[3] && c[1] < a[1] + a[3]) { panic!("{key:?}: '{t}' on '{u}'") } } } } }
}
