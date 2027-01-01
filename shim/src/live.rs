// SPDX-License-Identifier: GPL-2.0-or-later
//! D1_LIVE=1: a command link into the running game, on this PC only (127.0.0.1:8097). One command a line, one answer a line:
//!   press A [FRAMES]   stick LX+ FRAMES [LY- FRAMES ...]   wait FRAMES   until TEXT SECS (a log line)   state
//!   clip NAME COUNT STEP [WIDTH]   trace LIST (as D1_TRACE)   mark   dump   quit
#![deny(unreachable_patterns)] // a command's name given twice stops the build: the later one never ran, twice on 25 Dec 2026
use super::*; use std::io::{BufRead, Write as _};
extern "system" { fn TerminateProcess(p: P, c: u32) -> i32; fn GetCurrentProcess() -> P; }   // not the normal exit: inside a match the game's own clean-up crashes and hangs
static KEYS: std::sync::Mutex<Vec<(usize, u64)>> = std::sync::Mutex::new(Vec::new());      // button or stick index of input.rs, held until this frame
struct Clip { name: String, left: u32, step: u64, next: u64, width: u32, n: u32 }
static CLIP: std::sync::Mutex<Option<Clip>> = std::sync::Mutex::new(None); static FILM: std::sync::Mutex<Option<Clip>> = std::sync::Mutex::new(None);      // FILM: the test tool's own pictures, two in a row each second by the clock of this program, so that they and a test's clips never take each other's place
static FILMED: std::sync::Mutex<Option<(std::time::Instant, u64)>> = std::sync::Mutex::new(None);      // when the last pair began, and how many ms lie between two
 static PENDING: AtomicU32 = AtomicU32::new(0);
static RECENT: std::sync::Mutex<std::collections::VecDeque<(u64, String)>> = std::sync::Mutex::new(std::collections::VecDeque::new()); static SEQ: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0); static ON: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);
pub fn held(now: u64) -> Vec<usize> { if !ON.load(Relaxed) { return vec![] } let mut k = KEYS.lock().unwrap(); k.retain(|x| x.1 > now); k.iter().map(|x| x.0).collect() }
/// Hold a button for so many frames, without waiting for it.
pub fn tap(k: usize, n: u64) { if let Ok(mut v) = KEYS.lock() { let e = pace::beat() + 1 + n; v.retain(|x| x.0 != k); v.push((k, e)); } }
/// Not the normal exit: inside a match the game's own clean-up crashes and hangs. The server has everything worth saving.
pub fn end() -> ! { logbook::flush(); unsafe { TerminateProcess(GetCurrentProcess(), 0); } loop { std::thread::sleep(std::time::Duration::from_secs(1)) } }
/// Called with every line the shim logs.
pub fn heard(s: &str) { if !ON.load(Relaxed) || s.starts_with("RENDERER") || s.starts_with("SHADER") { return } if let Ok(mut r) = RECENT.try_lock() { if r.len() > 4000 { r.pop_front(); } r.push_back((SEQ.fetch_add(1, Relaxed), s.into())); } }
/// Is a picture of this frame wanted? How wide?
/// D1_TRAP=WORDS,IMAGES: see vk.rs. Sixteen pictures in a row each time the program turns up after four seconds without it, up to six times; true: leave this draw out.
pub fn trapped() -> Option<(usize, usize)> { static T: std::sync::OnceLock<Option<(usize, usize)>> = std::sync::OnceLock::new(); *T.get_or_init(|| { let v = env("D1_TRAP")?; let (a, b) = v.split_once(',')?; Some((a.parse().ok()?, b.parse().ok()?)) }) }
pub fn trap(frame: u64, what: impl Fn() -> String) -> bool {
    static LAST: std::sync::Mutex<(u64, u64, u32, u32)> = std::sync::Mutex::new((0, 0, 0, 0)); let mut s = LAST.lock().unwrap(); if frame > s.0 + 120 && s.2 < 14 { s.2 += 1; s.1 = frame; s.3 = 0; *CLIP.lock().unwrap() = Some(Clip { name: format!("trap{}", s.2), left: 16, step: 1, next: 0, width: 960, n: 0 }); l!("TRAP {} at frame {frame}", s.2); }
    s.0 = frame; let odd = frame < s.1 + 24 && (frame - s.1) % 2 == 1; if s.3 < 12 { s.3 += 1; l!("TRAP frame {frame} {}: {}", if odd { "left out" } else { "drawn" }, what()); } odd
}
/// And whose it is: (width, true for a clip, false for the film). Said once, here: `picture` decided anew after the wait for the chip, and a clip that had come in meanwhile got the film's small picture (30 Dec 2026).
pub type Whose = (u32, bool);
fn wants(c: &Option<Clip>, frame: u64) -> Option<u32> { c.as_ref().filter(|c| c.left > 0 && frame >= c.next).map(|c| c.width) }
/// Who asked for a picture that is ready now; nobody if that one is done or another has taken its place at another width: it gets the next picture.
fn owner(c: &mut Option<Clip>, wide: u32) -> Option<&mut Clip> { c.as_mut().filter(|c| c.left > 0 && c.width == wide) }
pub fn due(frame: u64) -> Option<Whose> {
    if !ON.load(Relaxed) { return None } let clip = wants(&CLIP.lock().unwrap(), frame); if let Some(w) = clip { return Some((w, true)) }      // each lock is let go at the end of its `let`
    let film = wants(&FILM.lock().unwrap(), frame); let wide = film?; let second = FILM.lock().unwrap().as_ref().is_some_and(|c| c.n % 2 == 1); let time = FILMED.lock().unwrap().is_none_or(|(t, ms)| t.elapsed().as_millis() as u64 >= ms); (second || time).then_some((wide, false))
}
/// The picture itself (RGBA). It is written to disk by another thread; the game does not wait for that.
pub fn picture(whose: Whose, frame: u64, w: u32, h: u32, px: Vec<u8>) {
    let clip = whose.1; let mut g = if clip { CLIP.lock().unwrap() } else { FILM.lock().unwrap() }; let Some(c) = owner(&mut g, whose.0) else { return }; if !clip && c.n % 2 == 0 { if let Some(x) = FILMED.lock().unwrap().as_mut() { x.0 = std::time::Instant::now(); } } let f = format!("{}.live-{}-{:03}.bmp", env("D1_LOG").unwrap_or_default(), c.name, c.n); if clip { l!("CLIP {} picture {} is frame {frame}", c.name, c.n); } c.n += 1; c.left -= 1; c.next = frame + c.step; PENDING.fetch_add(1, Relaxed);
    std::thread::spawn(move || { let mut o = Vec::with_capacity(px.len() + 54); o.extend(b"BM"); for x in [(px.len() + 54) as u32, 0, 54, 40, w, (-(h as i32)) as u32, 0x20_0001, 0, px.len() as u32, 2835, 2835, 0, 0] { o.extend(x.to_le_bytes()); } for p in px.chunks_exact(4) { o.extend([p[2], p[1], p[0], 255]); } let _ = std::fs::write(f, o); PENDING.fetch_sub(1, Relaxed); });
}
/// What the program that plays a test player says all the time: some 70 lines a second in the log of each, which nobody reads there (D1_CHEAP "words").
#[test] fn a_clip_never_gets_the_films_picture() {
    let new = |width| Some(Clip { name: "x".into(), left: 1, step: 1, next: 0, width, n: 0 }); let (mut clip, mut film) = (None, new(640)); assert_eq!((wants(&clip, 5), wants(&film, 5)), (None, Some(640)));      // the film's turn
    clip = new(1920); owner(&mut film, 640).unwrap().left -= 1; assert_eq!((wants(&clip, 6), wants(&film, 6)), (Some(1920), None));      // a clip came in while the chip was at it: the picture goes to the film, the clip waits for the next
    assert!(owner(&mut clip, 640).is_none() && owner(&mut film, 640).is_none() && owner(&mut clip, 1920).is_some() && owner(&mut None, 640).is_none());
}
const MANY: [&str; 10] = ["eyes", "rays", "signs", "stick", "look", "track", "shoot", "tap", "hand", "folk"];
fn nap() { std::thread::sleep(std::time::Duration::from_millis(5)); }
/// Buttons, the cursor or a search came over this link once the game was in orbit: from then on the presses of D1_PRESS for the orbit are over (input.rs over).
pub static STEERS: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);
fn run(l: &str) -> String {
    let a: Vec<&str> = l.split_whitespace().collect(); let num = |i: usize, d: u64| a.get(i).and_then(|x| x.parse().ok()).unwrap_or(d); let now = pace::beat();
    if matches!(a.first(), Some(&("press" | "stick" | "tap" | "cursor" | "search" | "leave"))) && gamelog::entered("setup:orbit").is_some() { STEERS.store(true, Relaxed); }
    match a.first().copied().unwrap_or("") {
        // search clash|control|elimination|trials|rumble|salvage|supremacy|skirmish|rift|zone|doubles: from orbit, no menu needed. leave: out of the search. leave world: a test player home from the Tower
        "search" => { let Some(n) = a.get(1).and_then(|x| search::number(x)) else { return "search clash|control|elimination|trials|rumble|salvage|supremacy|skirmish|rift|zone|doubles".into() }; return search::order(search::Way::Into(n)) }
        "leave" => { if a.get(1) == Some(&"world") { if env("D1_NO_RENDER").is_none() { return "only for test players".into() } return search::order(search::Way::Home) } return search::order(search::Way::Out) }
        "press" | "stick" => { let mut end = now; let mut i = 1; while i < a.len() { let Some(k) = input::name(a[i]) else { return format!("unknown button {}", a[i]) }; let n = a.get(i + 1).and_then(|x| x.parse::<u64>().ok()); i += if n.is_some() { 2 } else { 1 }; let e = now + 1 + n.unwrap_or(5); end = end.max(e); KEYS.lock().unwrap().push((k, e)); } while pace::beat() < end + 1 { nap(); } }
        "wait" => while pace::beat() < now + num(1, 30) { nap(); },
        "film" => { let w = num(2, 640) as u32; let ms = num(3, 1000).max(100); *FILMED.lock().unwrap() = std::time::Instant::now().checked_sub(std::time::Duration::from_millis(ms)).map(|t| (t, ms)); *FILM.lock().unwrap() = (w > 0).then(|| Clip { name: a.get(1).unwrap_or(&"film").to_string(), left: u32::MAX, step: 1, next: 0, width: w, n: 0 }); return "filming".into() }      // film NAME WIDTH MS: from now on two pictures in a row each MS, until film NAME 0
        "clip" => { *CLIP.lock().unwrap() = Some(Clip { name: a.get(1).unwrap_or(&"clip").to_string(), left: num(2, 12) as u32, step: num(3, 5).max(1), next: 0, width: num(4, 480) as u32, n: 0 }); let t = std::time::Instant::now();
            if a.last() != Some(&"&") { while CLIP.lock().unwrap().as_ref().is_some_and(|c| c.left > 0) || PENDING.load(Relaxed) > 0 { nap(); if t.elapsed().as_secs() > 60 { return "the clip did not finish".into() } } } }
        "until" => { let from = SEQ.load(Relaxed); let s = num(a.len() - 1, 10); let what = a[1..a.len() - 1].join(" "); let t = std::time::Instant::now(); loop { if let Some(x) = RECENT.lock().unwrap().iter().find(|x| x.0 >= from && x.1.contains(&what)) { return format!("seen after {:.1} s: {}", t.elapsed().as_secs_f32(), x.1) } if t.elapsed().as_secs() >= s { return format!("not seen in {s} s: {what}") } nap(); } }
        "trace" => unsafe { trace::live(a.get(1).unwrap_or(&"")); },
        "code" => unsafe { let Some(a) = a.get(1).and_then(|x| u64::from_str_radix(x.trim_start_matches("0x"), 16).ok()) else { return "code ADDRESS".into() }; let Some(n) = vk::length(a, false) else { return "no shader there".into() }; let f = format!("{}.code-{a:x}.txt", env("D1_LOG").unwrap_or_default()); let _ = std::fs::write(&f, vk::disasm(std::slice::from_raw_parts(a as *const u32, n))); return f }   // a console shader as text
        "peek" => unsafe { let h = |i: usize| a.get(i).and_then(|x| usize::from_str_radix(x.trim_start_matches("0x"), 16).ok()); let (Some(p), n) = (h(1), h(2).unwrap_or(16).min(256)) else { return "peek ADDRESS [WORDS]".into() }; if !scan::readable(p, n * 4) { return "not readable".into() } return (0..n).map(|i| { let v = *((p + i * 4) as *const u32); format!("{v:x}={}", f32::from_bits(v)) }).collect::<Vec<_>>().join(" ") }   // memory, numbers in hex
        "emblem" => unsafe {      // emblem NUMBER..: the game's own way from an emblem to its pictures (exe+0xbc99a0), which row of the equipment it takes for the emblem, and what it has as ours
            let b = GetModuleHandleW(std::ptr::null()) as usize; let ctx: unsafe extern "system" fn() -> usize = std::mem::transmute(b + 0x2e2e40); let c = ctx(); let get: unsafe extern "system" fn(usize) -> usize = std::mem::transmute(*((*(c as *const usize) + 0x160) as *const usize)); let g = get(c);
            let row = if g == 0 { -2 } else { *((g + 0x18) as *const i8) as i32 }; let of: unsafe extern "system" fn(u16, *mut u32, *mut u32) = std::mem::transmute(b + 0xbc99a0);
            return format!("row {row}, ours {}: {}", *((b + 0x28b0d50) as *const u16), a[1..].iter().filter_map(|x| x.parse::<u16>().ok()).map(|n| { let (mut x, mut y) = (0xffffffffu32, 0xffffffffu32); of(n, &mut x, &mut y); format!("{n} -> {x:08x} {y:08x}") }).collect::<Vec<_>>().join(", ")) }
        "emblems" => { static ON: std::sync::Once = std::sync::Once::new(); ON.call_once(|| unsafe { emblems() }); return ASKED.lock().unwrap().iter().map(|(k, n)| format!("{} number {} -> {:08x} {n}x by {:x?}", ["to picture", "on plate"][k.0 as usize], k.1, k.2, k.3)).collect::<Vec<_>>().join(" | ") }      // who asks the game for which emblem, since the first call of this
        "killer" => unsafe { let b = GetModuleHandleW(std::ptr::null()) as usize; return format!("said {} sort {} seat {} card light {} level {} rank {} emblem {} {}", *((b + 0x28b0d55) as *const u8), *((b + 0x28b0d40) as *const u32), *((b + 0x28b0d30) as *const i8), *((b + 0x28b0d44) as *const u32), *((b + 0x28b0d48) as *const u32), *((b + 0x28b0d4c) as *const f32), *((b + 0x28b0d50) as *const u16), *((b + 0x28b0d52) as *const u16)) }      // the record of the death screen
        "folk" => return eyes::folk(num(1, 0) as usize), "signs" => return eyes::signs(a.get(1) == Some(&"raw")),
        "report" => report::mark(),      // as F8, for a test window that takes no keys; needs D1_REPORT=1
        "bounds" => scribe::BOUNDS.store(num(1, 1) != 0, Relaxed),
        "bias" => scribe::BIAS.store(num(1, 1) != 0, Relaxed),      // bias 0/1: the depth offset of the shadow maps
        // size 1080|900: the console's own switch for how large the world is painted (exe+0x7edc60 writes it, exe+0x7edc70 takes it with the next picture)
        "size" => unsafe { let b = GetModuleHandleW(std::ptr::null()) as usize; if a.len() > 1 { vk::LARGE.store(num(1, 900) == 1080, Relaxed); let e = now + 20; while pace::beat() < e { nap(); } } return format!("{}x{}", *((b + 0x15f6bcc) as *const u32), *((b + 0x15f6bd0) as *const u32)) }
        "name" => { let new = l.trim()[4..].trim().to_string(); if new.is_empty() || new.chars().count() > 15 { return "name WHO".into() } let was = user::coded(&user::name()); *user::NEW.lock().unwrap() = Some(new.clone()); rename::now(&was, &user::coded(&new)); }      // a test player becomes somebody else (tools/roster.py)
        "omit" => { vk::OMIT.store(a.get(1).and_then(|x| u32::from_str_radix(x, 16).ok()).unwrap_or(0), Relaxed); }      // which draw paints this?
        "onecube" => { vk::ONECUBE.store(l.ends_with('1'), Relaxed); }      // 1: reflections from the largest level only, as before 27 Dec 2026
        "sound" => return unsafe { seldom::sound(num(1, 1) != 0) }, "spin" => return unsafe { seldom::spin(num(1, 1) != 0) }, "pictures" => return seldom::set(a.get(1).and_then(|x| x.parse().ok())), "cheap" => return cheap::told(a.get(1).copied(), a.get(2).and_then(|x| x.parse().ok())), "cargo" => return cargo::told(a.get(1).and_then(|x| x.parse().ok())),      // copies without a picture: draw one step in N; what the tidying drops, 0/1
        "cape" => tick::CAPE.store(num(1, 1) != 0, Relaxed),
        "look" => { eyes::order("track", &[]); let f = |i: usize| a.get(i).and_then(|x| x.parse::<f32>().ok()); let (Some(t), Some(p)) = (f(1), f(2)) else { return "look TURN TILT [DEGREES A FRAME], angles in radians".into() }; mouse::look(t, p, f(3).unwrap_or(12.0)); }
        "me" => unsafe { let b = GetModuleHandleW(std::ptr::null()) as usize; let (a, n) = (mouse::AIM.load(Relaxed), mouse::BODY.load(Relaxed)); if a == 0 || !mouse::aiming() { return "nobody aims".into() }
            let mut o = *((b + 0x15bdd78) as *const usize) + n * *((b + 0x15bdd80) as *const u32) as usize; if !scan::readable(o, 16) { return "no body".into() } o -= *((o + 8) as *const usize) & *((b + 0x15bdd98) as *const i32) as isize as usize;
            return format!("aim {a:x} turn {:.4} tilt {:.4} body {n} at {o:x}", *((a + 0x38) as *const f32), *((a + 0x3c) as *const f32)) }
        "tap" => { let mut i = 1; while i < a.len() { let Some(k) = input::name(a[i]) else { return format!("unknown button {}", a[i]) }; let n = a.get(i + 1).and_then(|x| x.parse::<u64>().ok()); i += if n.is_some() { 2 } else { 1 }; tap(k, n.unwrap_or(4)); } return "ok".into() }   // like press, but does not wait
        "track" | "shoot" => { let v: Vec<f32> = a[1..].iter().filter_map(|x| x.parse().ok()).collect(); return eyes::order(a[0], &v) }
        "falloff" => return unsafe { falloff::told(a.get(1).and_then(|x| x.parse().ok())) },      // the hand cannons' numbers; 1 always this build's, 2 always April 2016's, 0 as the server says
        "slot" => return format!("{:?}", unsafe { april::slot() }),      // the weapon in hand: 0 primary, 1 special, 2 heavy
        "acts" => return acts::told(&a),      // the keys' way to the game's actions
        "press1" => for x in &a[1..] { if let Ok(k) = x.parse::<u32>() { controls::pressed(0x100, k as usize, 0); } },      // press1 CODE..: a key that was let go again before the game looked
        "keys" => { let v: Vec<u64> = a[1..].iter().filter_map(|x| x.parse().ok()).collect(); let now = pace::beat(); let mut f = controls::FAKE.lock().unwrap(); for c in v.chunks_exact(2) { f.retain(|x| x.0 != c[0] as i32); f.push((c[0] as i32, now + c[1])); } }
        "filter" => { let Some(f) = a.get(1).and_then(|x| u32::from_str_radix(x.trim_start_matches("0x"), 16).ok()) else { return "filter HEX".into() }; eyes::FILTER.store(f, Relaxed); return format!("ok {f:x}") }
        "hand" => { let v: Vec<f32> = a[1..].iter().filter_map(|x| x.parse().ok()).collect(); return eyes::hand(&v) }
        "eyes" => return eyes::eyes(), "rays" => { let v: Vec<f32> = a[1..].iter().filter_map(|x| x.parse().ok()).collect(); return eyes::rays(&v) }
        "pad" => return padset::report(),      // the controller's settings, and what the look stick's speed was made of last
        "click" => { pages::told_click(); KEYS.lock().unwrap().push((input::name("A").unwrap(), now + 1 + num(1, 3))); while pace::beat() < now + 2 + num(1, 3) { nap(); } }      // a mouse click as window.rs and the button map report it, both at once
        "mouse" => mouse::add(a.get(1).and_then(|x| x.parse::<i32>().ok()).unwrap_or(0), a.get(2).and_then(|x| x.parse::<i32>().ok()).unwrap_or(0)),   // movement in counts
        "cursor" => { if !mouse::pointing() { return "no cursor".into() } let f = |i: usize| a.get(i).and_then(|x| x.parse::<f32>().ok()); if let (Some(x), Some(y)) = (f(1), f(2)) { *mouse::GO.lock().unwrap() = Some((x, y)); while pace::beat() < now + 3 { nap(); } } let c = *mouse::CURSOR.lock().unwrap(); return format!("cursor {:.0} {:.0}", c.0, c.1) }   // the menu cursor: where, or put it there (1920x1080)
        "find" | "refine" => { let v: Vec<f32> = a[1..].iter().filter_map(|x| x.parse().ok()).collect(); if v.len() < 2 { return "find VALUE [VALUE..] TOLERANCE".into() } let (e, v) = v.split_last().unwrap(); return if a[0] == "find" { scan::find(v, *e) } else { scan::refine(v, *e) } }   // numbers in memory
        "seek" => return a.get(1).and_then(|x| u32::from_str_radix(x.trim_start_matches("0x"), 16).ok()).map_or("seek HEX".into(), scan::seek),   // a 32-bit number anywhere in the memory
        "poke" => unsafe { let (Some(p), Some(v)) = (a.get(1).and_then(|x| usize::from_str_radix(x.trim_start_matches("0x"), 16).ok()), a.get(2).and_then(|x| x.parse::<f32>().ok())) else { return "poke ADDRESS NUMBER".into() }; *(p as *mut f32) = v; }
        "reads" => unsafe { let p = a.get(1).and_then(|x| usize::from_str_radix(x, 16).ok()).unwrap_or(0); scan::READS.store(p != 0, Relaxed); return format!("{} threads", scan::watch(p)) }   // who reads this byte; `writers` tells
        "watch" => unsafe { let p = a.get(1).and_then(|x| usize::from_str_radix(x, 16).ok()).unwrap_or(0); return format!("{} threads", scan::watch(p)) }   // who writes there; 0 stops
        "writers" => unsafe { return scan::writers() }
        "stages" => { vk::STAGE_FROM.store(num(1, 0) as u32, Relaxed); vk::STAGE_WIDE.store((num(2, 800) as u32).clamp(80, 2048), Relaxed); vk::STAGES.store(1, Relaxed); }   // a photograph after every step of the next frame (stages-*.bmp next to the log)
        "dump" => { pm4::DUMP.store(3, Relaxed); }   // every draw of the next whole frame, as text next to the log (.frame.txt)
        "rule" => return a[1..].iter().filter_map(|x| x.parse().ok()).map(|i| unsafe { rules(i) }).collect::<Vec<_>>().join(" | "),   // which unlock flags an activity asks for
        "type" => { let t = l.splitn(2, ' ').nth(1).unwrap_or("").replace("<enter>", "\r").replace("<tab>", "\t").replace("<back>", "\u{8}"); let n = t.chars().filter(|c| chat::typed(0x102, *c as usize, false) != 0 || unsafe { pages::typed(0x102, *c as usize) }).count(); return format!("{n} letters taken") }      // into a line of our own page
        "steps" => { if a.len() > 1 { pace::STEPS.store(num(1, 1) != 0, Relaxed); } let w = (pace::world(), kmd::frames(), std::time::Instant::now()); std::thread::sleep(std::time::Duration::from_secs(num(2, 5) as u64)); let s = w.2.elapsed().as_secs_f32();      // steps [0/1] [SECONDS]: how fast the world and the pictures go
            return format!("world {:.1} steps a second, {:.1} pictures; pictures with 0, 1, 2, 3, 4 steps since last asked: {:?}, by the camera 0, 1, more, stood still: {:?}", pace::world().wrapping_sub(w.0) as f32 / s, (kmd::frames() as u64 - w.1 as u64) as f32 / s, pace::MORE.iter().map(|x| x.swap(0, Relaxed)).collect::<Vec<_>>(), tick::SEEN.iter().map(|x| x.swap(0, Relaxed)).collect::<Vec<_>>()) }
        "chat" => return format!("{}", chat::typed(0x100, 0x0d, false)),      // Enter: opens the box; then `type TEXT<enter>`
        "fits" => return pages::fits(), "four" => return pages::four(),      // our buttons on the settings page: how far they have slid, which is lit
        "askers" => { static ON: std::sync::Once = std::sync::Once::new(); ON.call_once(|| unsafe { tick::watch() }); tick::askers(); std::thread::sleep(std::time::Duration::from_secs(num(1, 5) as u64)); return tick::askers() }
        "figure" => { if a.len() > 1 { things::FIGURE.store(num(1, 1) != 0, Relaxed); } return format!("figures in menus held over a picture's steps: {}; {} times since last asked", things::FIGURE.load(Relaxed), things::HELD.swap(0, Relaxed)) }
        "things" => { if a.len() > 1 { things::ON.store(num(1, 1) != 0, Relaxed); } return things::told(num(2, 3) as u64) }
        "blend" => { if a.len() > 1 { blend::ON.store(num(1, 1) as u32, Relaxed); } blend::SEEN.iter().chain(&bodies::SEEN).for_each(|x| x.store(0, Relaxed)); mouse::takes(); std::thread::sleep(std::time::Duration::from_secs(num(2, 3) as u64)); return format!("in {} s: blended, cuts, turned by the mouse, untouched {:?}; bodies and hands blended, new, without a picture {:?}; aim asked {}", num(2, 3), blend::SEEN.iter().map(|x| x.load(Relaxed)).collect::<Vec<_>>(), bodies::SEEN.iter().map(|x| x.load(Relaxed)).collect::<Vec<_>>(), mouse::takes()) }      // blend [0/1/2] [SECONDS]
        "turns" => return turns::told(),      // how far the menus' character was turned
        "scope" => return mouse::scoped(),      // how much the sight enlarges, and the mouse's share
        "mnk" => { if a.get(1) == Some(&"hand") { return mouse::hand(num(2, 5)) } if a.len() > 1 { mouse::NATIVE.store(num(1, 1) != 0, Relaxed); } return mouse::state() }      // mnk 0/1: the game's help for sticks with the mouse too, as before
        "kick" => mouse::KICK.store(num(1, 1) != 0, Relaxed),      // kick 0/1: does the mouse take off recoil the game would take back once more
        "flat" => pages::FLAT.store(num(1, 1) != 0, Relaxed), "fov" => view::FOV.store(num(1, 0) as u32, Relaxed), "shape" => view::TRY.store(a.get(1).and_then(|x| x.parse::<f32>().ok()).map_or(0, |x| (x * 10000.0) as u32), Relaxed),      // degrees across; the window's shape as a test, 2.37
        "flow" => { vk::FLOW.store(1, Relaxed); }      // copies, clears and passes of the next frame
        "keep" => { vk::keep::OFF.store(a.get(1) == Some(&"off"), Relaxed); vk::keep::SOME.store(a.get(1) == Some(&"some"), Relaxed); }      // geometry in the graphics card's memory: for comparing in one scene
        "cut" => { if a.len() > 1 { vk::press::CUT.store((num(1, 1) != 0) as u32, Relaxed); vk::press::CUTS.iter().for_each(|x| x.store(0, Relaxed)); } return vk::press::cuts() }      // cut 0/1: tables that end where memory ends, zeros or what can be read
        "line" => if let Some(n) = l.split_whitespace().nth(1).and_then(|x| x.parse::<usize>().ok()) { pm4::DEPTH.store(n.clamp(1, 4), Relaxed); },
        "drag" => if let Some(n) = l.split_whitespace().nth(1).and_then(|x| x.parse::<usize>().ok()) { pm4::DRAG.store(n.min(50), Relaxed); },
        "late" => if let Some(n) = a.get(1).and_then(|x| x.parse::<i64>().ok()) { pace::LIMIT.store(n.clamp(1, 28), Relaxed); },
        "out" => pace::OUT.store(num(1, 0) != 0, Relaxed), "world" => return format!("{}", pace::world()),
        "slow" => if let Some(n) = a.get(1).and_then(|x| x.parse::<u32>().ok()) { vk::SLOW.store(n.min(500), Relaxed); },
        "lose" => { if a.get(1) == Some(&"gone") { vk::GONE.store(true, Relaxed); } vk::LOSE.store(if a.get(1) == Some(&"hang") { 2 } else { 1 }, Relaxed); }      // a test: the graphics card is lost with the next picture; `lose hang`: really, with a program that never ends; `lose gone`: and does not come back
        "early" => vk::EARLY.store(a.get(1).and_then(|x| x.parse().ok()).unwrap_or(0), Relaxed),
        "torn" => return vk::Vk::torn(),
        "eager" => if let Some(n) = a.get(1).and_then(|x| x.parse::<u32>().ok()) { vk::EAGER.store(n, Relaxed); },
        "scribe" => scribe::ON.store((a.get(1) == Some(&"1")) as u32, Relaxed),
        "kept" | "sets" => { let v = a.get(1).and_then(|x| x.parse().ok()).unwrap_or(0); if a[0] == "kept" { vk::KEPT.store(v, Relaxed); } else { vk::SETS.store(v, Relaxed); } return vk::checks() }
        "ubo" => { let n = match a.get(1).and_then(|x| x.parse().ok()) { Some(n) => gcn::switch(n), None => gcn::way() }; return format!("constants: way {n}") }
        "alike" => vk::ALIKE.store((a.get(1) == Some(&"1")) as u32, Relaxed),
        "mark" => vk::MARK.store((a.get(1) == Some(&"1")) as u32, Relaxed),
        "gauge" => prof::WATCH.store((a.get(1) == Some(&"1")) as u32, Relaxed),
        "solo" => vk::SOLO.store((a.get(1) == Some(&"1")) as u32, Relaxed),
        "delay" => { if let Some(n) = a.get(1).and_then(|x| x.parse::<u32>().ok()) { mouse::STEPS_ON.store(n, Relaxed); } return format!("from the aim to the finished picture: {}", mouse::delays()) }
        "queue" => { if let Some(n) = a.get(1).and_then(|x| x.parse::<u32>().ok()) { vk::QUEUE.store(n, Relaxed); } return format!("left out from {} ms on", vk::QUEUE.load(Relaxed)) }
        "native" => return unsafe { native::told() },
        "party" => return pages::friends::told(l),      // party [star STATE (made up) | star KEY | invite N | join N | accept N | decline N | fireteam leave | host | join TEXT | leave | bots both, enemy, mine, off | say TEXT | fits]: what the page CONNECT WITH A STAR knows, and its buttons
        "stall" => { let n = l.split_whitespace().nth(1).and_then(|x| x.parse().ok()).unwrap_or(0); pages::STALL.store(n, Relaxed); return format!("pages open {n} ms later"); }
        "mid" => { for (i, x) in a[1..].iter().filter_map(|x| x.parse().ok()).take(5).enumerate() { pages::MID[i].store(x, Relaxed); } }
        "tryon" => { if let Some(x) = a.get(1) { tryon::want(x.parse().ok()); } return tryon::told() } "ship" => tryon::ship(),
        "zoom" => return view::ZOOM.load(Relaxed).to_string(),
        "texts" => return prompts::texts(), "letters" => { prompts::LISTEN.store(2, Relaxed); return "every letter asked for goes into the log".into(); }
        "tidy" => mem::TIDY.store((a.get(1) != Some(&"0")) as u32, Relaxed),
        "assist" => { if let Some(x) = a.get(1) { mouse::ASSIST.store(match *x { "on" => 1, "off" => 2, _ => 0 }, Relaxed); } return mouse::assisted() }
        "over" => vk::HAND.store((a.get(1) == Some(&"1")) as u32, Relaxed),
        "narrow" => vk::NARROW.store((a.get(1) == Some(&"1")) as u32, Relaxed),
        "asks" => { if let Some(x) = a.get(1) { vk::ASKS.store(x.parse().unwrap_or(1), Relaxed); } return format!("asked {} seen {} last {} | {:x?}", vk::ASKED.0.load(Relaxed), vk::ASKED.1.load(Relaxed), vk::ASKED.2.load(Relaxed), vk::COUNTS.lock().unwrap()) }
        "gaps" => pm4::GAPS.store((a.get(1) != Some(&"0")) as u32, Relaxed),
        "direct" => vk::DIRECT.store(a.get(1).and_then(|x| x.parse().ok()).unwrap_or(1), Relaxed),
        "shelve" => mem::SHELVE.store((a.get(1) == Some(&"1")) as u32, Relaxed),
        "spare" => vk::SPARE.store((a.get(1) == Some(&"1")) as u32, Relaxed),
        "ahead" => vk::AHEAD.store((a.get(1) == Some(&"1")) as u32, Relaxed),
        "rate" => pace::set(num(1, 60).clamp(30, 240) as u32 / 30 * 30),
        "lend" => vk::LEND.store((a.get(1) == Some(&"1")) as u32, Relaxed),
        "under" => vk::PEEK.store((a.get(1) == Some(&"1")) as u32, Relaxed),
        "plain" => vk::PLAIN.store((a.get(1) == Some(&"1")) as u32, Relaxed),
        "plant" => vk::PLANT.store((a.get(1) == Some(&"1")) as u32, Relaxed),
        "memo" | "gather" => { if let Some(n) = a.get(1).and_then(|x| x.parse().ok()) { if a[0] == "memo" { vk::MEMO.store(n, Relaxed); } else { vk::PRESS.store(n, Relaxed); } } return vk::checks() }
        "paced" | "anew" => { let on = (a.get(1) != Some(&"0")) as u32; if a[0] == "paced" { vk::PACED.store(on, Relaxed); } else { vk::FRESH.store(on, Relaxed); } return vk::checks() }
        "twin" => { if let Some(x) = a.get(1) { vk::TWIN.store((*x != "0") as u32, Relaxed); } return vk::twins() }      // constants and indices in the card's own memory where the processor cannot write there
        "unasked" => vk::keep::UNASKED.store((a.get(1) != Some(&"0")) as u32, Relaxed),
        "trust" => vk::TRUST.store((a.get(1) == Some(&"1")) as u32, Relaxed),
        // relief 0/1: is room made at once when graphics memory is short. memory [MB]: a test, images get no more than that (0: no limit); says what they have
        "relief" => vk::RELIEF.store((a.get(1) == Some(&"1")) as u32, Relaxed),
        // back 0/1: a texture nobody drew with for a while is looked at at once; how often that found another one there
        "back" => { if let Some(x) = a.get(1) { vk::BACK[0].store((*x != "0") as u32, Relaxed); } return format!("looked at at once: {}, another texture found {} times", vk::BACK[0].load(Relaxed), vk::BACK[1].load(Relaxed)) }
        // heirs 0/1: a new reflection takes the image of an old one
        "heirs" => { if let Some(x) = a.get(1) { vk::HEIRS[0].store((*x != "0") as u32, Relaxed); } return format!("reflections: on {}, {} took an old image, {} let go", vk::HEIRS[0].load(Relaxed), vk::HEIRS[1].load(Relaxed), vk::HEIRS[2].load(Relaxed)) }
        "memory" => { if a.len() > 1 { pool::LIMIT.store(num(1, 0) << 20, Relaxed); } return pool::told() }
        "sizes" => vk::SIZES.store((a.get(1) == Some(&"1")) as u32, Relaxed),
        "shelf" => vk::SHELF.store((a.get(1) == Some(&"1")) as u32, Relaxed),
        "lazy" => vk::LAZY.store((a.get(1) == Some(&"1")) as u32, Relaxed),
        "wipes" => { if let Some(x) = a.get(1) { vk::WIPES.store((*x == "1") as u32, Relaxed); } return format!("{} clears nobody drew after", vk::LOST.load(Relaxed)) }
        "core" => cores::OWN.store((a.get(1) != Some(&"off")) as u32, Relaxed),      // the drawing thread's own core
        "state" => {} "quit" => { l!("ended through the live link"); logbook::flush(); unsafe { TerminateProcess(GetCurrentProcess(), 0) }; String::new(); return "the game has ended".into() } x => return format!("unknown command {x}"),
    }
    format!("ok, frame {}, shown {}, {}", kmd::frames(), vk::SHOWN.load(Relaxed), gamelog::latest())
}
pub fn start() {
    if env("D1_LIVE").is_none() { return } ON.store(true, Relaxed); unsafe { eyes::listen(); }
    std::thread::spawn(|| { let Ok(s) = std::net::TcpListener::bind(format!("127.0.0.1:{}", env("D1_LIVE_PORT").unwrap_or("8097".into()))) else { return l!("LIVE link could not start") }; l!("LIVE link on 127.0.0.1:8097");
        for c in s.incoming().flatten() { std::thread::spawn(move || { let Ok(mut o) = c.try_clone() else { return }; for l in std::io::BufReader::new(c).lines().map_while(Result::ok) { if !(cheap::on("words") && MANY.contains(&l.split(' ').next().unwrap_or(""))) { l!("LIVE {}", if l.trim_start().starts_with("party join") { "party join ..." } else { &l }); } let r = run(l.trim()); if writeln!(o, "{r}").is_err() { return } } }); } });
}

/// What an activity asks of the leader and of everybody: its two lists of rules, each a row of steps {kind, flag}, walked with the game's own functions (exe+0x1000360 does the same before a start).
unsafe fn rules(i: u16) -> String {
    let b = GetModuleHandleW(std::ptr::null()) as usize; let book: unsafe extern "system" fn() -> usize = std::mem::transmute(b + 0x2e2e40); let c = book(); if c == 0 { return "no book yet".into() }
    let get: unsafe extern "system" fn(usize, u16) -> usize = std::mem::transmute(vt(c as P, 101)); let d = get(c, i); if d == 0 { return format!("{i}: none") }
    let at = |f: usize| f + *(f as *const i64) as usize; let mut o = format!("{i}:");
    for (name, make) in [("leader", 0xff9660usize), ("all", 0xff96a0)] {
        let mut it = [0usize; 32]; let p = it.as_mut_ptr() as usize; let make: unsafe extern "system" fn(usize, usize) -> usize = std::mem::transmute(b + make); make(p, d);
        let go = |n: usize| { let f: unsafe extern "system" fn(usize) = std::mem::transmute(vt(p as P, n)); f(p) }; let now: unsafe extern "system" fn(usize) -> usize = std::mem::transmute(b + 0xff9640); go(0); let mut n = 0;
        while *((p + 0x28) as *const u8) != 0 && n < 12 { n += 1; let e = now(p); let k = *(e as *const i64); if !(1..200).contains(&k) { o += &format!(" {name}[{k} steps?]"); go(1); continue }
            let q = at(e + 8) + 0x10; o += &format!(" {name}[{}]", (0..k as usize).map(|j| { let s = q + j * 8; format!("{}:{}", *(s as *const u8), *((s + 4) as *const u16)) }).collect::<Vec<_>>().join(" ")); go(1); }
    } o
}

/// Listening in on the two places where an emblem's number becomes a picture (exe+0xbc99a0, and the name plate's exe+0xbb4b70). Only for tests: `emblems`.
static ASKED: std::sync::Mutex<std::collections::BTreeMap<(u8, u16, u32, [usize; 4]), u32>> = std::sync::Mutex::new(std::collections::BTreeMap::new());
static WAYS: [AtomicUsize; 2] = [AtomicUsize::new(0), AtomicUsize::new(0)];
#[link(name = "kernel32")] extern "system" { fn RtlCaptureStackBackTrace(skip: u32, n: u32, to: *mut usize, hash: *mut u32) -> u16; }
unsafe fn asked(k: u8, n: u16, pic: u32) { let mut f = [0usize; 4]; RtlCaptureStackBackTrace(1, 4, f.as_mut_ptr(), std::ptr::null_mut()); let b = GetModuleHandleW(std::ptr::null()) as usize; for x in &mut f { *x = x.wrapping_sub(b); } if let Ok(mut m) = ASKED.lock() { if m.len() < 200 { *m.entry((k, n, pic, f)).or_insert(0) += 1; } } }
unsafe extern "system" fn to_picture(n: u16, x: *mut u32, y: *mut u32) { let f: unsafe extern "system" fn(u16, *mut u32, *mut u32) = std::mem::transmute(WAYS[0].load(Relaxed)); f(n, x, y); asked(0, n, *y); }
unsafe extern "system" fn on_plate(w: usize, n: u16) { let f: unsafe extern "system" fn(usize, u16) = std::mem::transmute(WAYS[1].load(Relaxed)); f(w, n); asked(1, n, 0); }
unsafe fn emblems() {
    let b = GetModuleHandleW(std::ptr::null()) as usize;
    for (i, at, n, to, first) in [(0usize, 0xbc99a0usize, 14usize, to_picture as *const () as usize, [0x4cu8, 0x8b, 0xdc, 0x49]), (1, 0xbb4b70, 20, on_plate as *const () as usize, [0x66, 0x89, 0x54, 0x24])] {
        let a = b + at; if *(a as *const [u8; 4]) != first { l!("EMBLEMS: not the code expected"); return }
        let t = VirtualAlloc(std::ptr::null_mut(), 64, 0x3000, 0x40) as usize; if t == 0 { return } std::ptr::copy_nonoverlapping(a as *const u8, t as *mut u8, n); *((t + n) as *mut [u8; 6]) = [0xff, 0x25, 0, 0, 0, 0]; ((t + n + 6) as *mut usize).write_unaligned(a + n);
        WAYS[i].store(t, Relaxed); gamelog::detour(at, to);
    }
}
