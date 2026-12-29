// SPDX-License-Identifier: GPL-2.0-or-later
//! What a test player knows of the fight, from its own copy of the game: who is where, on which team, and whom it can really see. Asked once a frame on the game's own
//! thread (from the aim hook, so only while this player is alive) with the game's own test, exe+0x744750 (a ray between two bodies that ignores both).
//! `rays` tests lines for walls with exe+0x343f40, to look for cover and for the way.
use super::*; use std::sync::{Mutex, atomic::AtomicU64};
#[derive(Clone, Copy)] pub struct One { i: usize, team: i8, me: bool, p: [f32; 3], seen: bool, hp: f32 }
static ALL: Mutex<Vec<One>> = Mutex::new(Vec::new()); static AT: AtomicU64 = AtomicU64::new(0); static ON: AtomicU64 = AtomicU64::new(0);
/// What a line stops at; `filter HEX` changes it (tools/survey_map.py).
pub static FILTER: AtomicU32 = AtomicU32::new(0x2000_0080);
type Line = [f32; 6]; static ASK: Mutex<Option<Vec<Line>>> = Mutex::new(None); static TOLD: Mutex<Option<Vec<bool>>> = Mutex::new(None); static BELL: std::sync::Condvar = std::sync::Condvar::new();
#[repr(C, align(16))] struct Ray { a: [f32; 4], b: [f32; 4], one: u32, filter: u32, skip: u32, pad: u32 }
unsafe fn r<T: Copy>(p: usize) -> Option<T> { if p > 0x10000 && scan::readable(p, std::mem::size_of::<T>()) { Some(*(p as *const T)) } else { None } }
/// Shield and health of a body, 0 to 2: the body's +0x3b40 (shield) and +0x3b44 (health) go from 1 to 0. Known to be right for one's own body.
unsafe fn health(b: usize, h: u32) -> f32 {
    let o = *((b + 0x15bdd78) as *const usize) + (h & 0x1fff) as usize * *((b + 0x15bdd80) as *const u32) as usize; let Some(back) = r::<usize>(o + 8) else { return 2.0 }; let o = o - (back & *((b + 0x15bdd98) as *const i32) as isize as usize);
    match r::<[f32; 2]>(o + 0x3b40) { Some(v) if v[0].is_finite() && v[1].is_finite() => v[0].clamp(0.0, 1.0) + v[1].clamp(0.0, 1.0), _ => 2.0 }
}
unsafe fn look(b: usize) -> Option<Vec<One>> {
    let players = r::<usize>(r::<usize>(b + 0x2867090)? + 8)?; let (parts, ps) = (r::<usize>(b + 0x15bc3b8)?, r::<u32>(b + 0x15bc3c0)? as usize); let (ents, es) = (r::<usize>(b + 0x15bcdb8)?, r::<u32>(b + 0x15bcdc0)? as usize);
    let mut v: Vec<(One, u32)> = vec![]; if !scan::readable(players, 0x2af0 * 16) { return None }
    for i in 0..16 { let a = players + 0x2af0 * i; let part = *((a + 4) as *const u32); if part == 0 || part == u32::MAX || *((a + 0x644) as *const u32) == u32::MAX { continue }   // no such player, or no body: dead
        let w = parts + (part as usize & 0x1fff) * ps; let Some(e) = r::<u32>(w + 0x54) else { continue }; if e == u32::MAX { continue } let Some(p) = r::<[f32; 3]>(ents + (e as usize & 0x1fff) * es + 0xe0) else { continue };
        v.push((One { i, team: *((a + 0x738) as *const i8), me: r::<u8>(w + 0x40)? & 1 == 1, p, seen: false, hp: health(b, *((a + 0x644) as *const u32)) }, e)); }
    gestures(b, &v);
    let (own, me) = v.iter().find(|x| x.0.me).map(|x| (x.0, x.1))?; let sees: unsafe extern "system" fn(usize, u32, u32) -> u8 = std::mem::transmute(b + 0x744750);
    for (o, e) in v.iter_mut() { if !o.me && o.team != own.team { o.seen = sees(0, me, *e) != 0; } }
    if let Ok(mut q) = ASK.try_lock() { if let Some(l) = q.take() {
        let hit: unsafe extern "system" fn(*const Ray) -> u8 = std::mem::transmute(b + 0x343f40); let id: unsafe extern "system" fn(u32) -> u32 = std::mem::transmute(b + 0x3025d0); let skip = id(me) & 0xfff | 0xfff000;
        *TOLD.lock().unwrap() = Some(l.iter().map(|x| hit(&Ray { a: [x[0], x[1], x[2], 1.0], b: [x[3], x[4], x[5], 1.0], one: 1, filter: FILTER.load(Relaxed), skip, pad: 0 }) != 0).collect()); BELL.notify_all(); } }
    Some(v.into_iter().map(|x| x.0).collect())
}
/// What others do with their bodies: crouched, which emote they play (-1: none), how many shots of theirs reached this copy.
/// - Crouched: by the head, 1.01 m above the feet instead of 1.59, the same on every console (measured 27 Dec 2026). The flag below never came from another one. The controls of every player lie in one frame at exe+0x19db690, a bit for each at +0x10, 0xe0 bytes each from +0x20; the lowest bit of a player's flags (+4) is crouching (the meaning: Project Tiger,
///   lab/crucible-bots), and it is one of the few that travel to other consoles (written at exe+0xc8cd90, read at exe+0xc8c2f0). Fire is not among them.
/// - Emote: a body's part for emotes (kind *(exe+0x16ed9b8); the action 0x4b looks it up the same way at exe+0x7a2100): +0x14c its number, +0x151 how far it is, both sent to others (exe+0x582180).
/// - Shots: every shot of somebody else goes through exe+0xc11dd0, whose record begins with who shot.
struct Sign { low: bool, emote: i32, shots: u32 }
static SHOTS: [AtomicU32; 16] = [const { AtomicU32::new(0) }; 16]; static ON_SHOT: AtomicUsize = AtomicUsize::new(0); static LAST: Mutex<(usize, [u32; 24])> = Mutex::new((99, [0; 24]));
/// Player -> (body, its part for emotes, head above the feet). The part is looked up once a body, on the game's thread.
static PARTS: Mutex<[(u32, u32, f32); 16]> = Mutex::new([(0, u32::MAX, 0.0); 16]); static PROBE: AtomicU64 = AtomicU64::new(0);
/// The place of one of the game's things in memory (as at exe+0x5713dd).
unsafe fn thing(b: usize, h: u32) -> Option<usize> {
    if h == u32::MAX { return None } let hi = (h as i32 >> 13) as u32; let page = (hi >> 18 | 0x3ff) & (hi & 0xffff); let t = r::<usize>(r::<usize>(b + 0x186d528)?)? + ((page as usize) << 6);
    let o = r::<usize>(t + 0x10)? + ((h & 0x1fff).wrapping_mul(r::<u32>(t + 0x30)?)) as usize; let back = r::<usize>(o + 8)? & r::<i32>(t + 0x34)? as isize as usize; Some(o.wrapping_sub(back))
}
unsafe fn gestures(b: usize, v: &[(One, u32)]) {
    GATHERED.store(GetTickCount64(), Relaxed);
    let Ok(mut q) = PARTS.try_lock() else { return }; let ents = *((b + 0x15bcdb8) as *const usize); let es = *((b + 0x15bcdc0) as *const u32) as usize;
    for (o, e) in v { let k = &mut q[o.i];
        if k.0 != *e { #[repr(C, align(16))] struct Out([u64; 16]); let mut out = Out([0; 16]); let find: unsafe extern "system" fn(usize, u32, *mut Out, usize) -> u8 = std::mem::transmute(b + 0x2b5f90); *k = (*e, u32::MAX, 0.0); let Some(kind) = r::<usize>(b + 0x16ed9b8).and_then(|p| r::<u32>(p)) else { continue };
            if find(ents + (*e as usize & 0x1fff) * es, kind, &mut out, 0) != 0 { k.1 = thing(b, out.0[3] as u32).and_then(|p| r::<u32>(p + out.0[4] as usize + 0x24)).unwrap_or(u32::MAX); } }
        { #[repr(C, align(16))] struct At([f32; 4]); let mut p = At([0.0; 4]); let head: unsafe extern "system" fn(u32, u8, *mut At) -> u8 = std::mem::transmute(b + 0x45bef0); k.2 = if head(*e, 0, &mut p) != 0 { p.0[2] - o.p[2] } else { -1.0 }; } }
}
static ASKED_SIGNS: AtomicU64 = AtomicU64::new(0); static GATHERED: AtomicU64 = AtomicU64::new(0);
/// Once a step, on the game's thread (input.rs): while one is dead nothing aims and `frame` rests, but the dead want to know who crouches on them.
pub fn watch() { unsafe {
    let now = GetTickCount64(); if ASKED_SIGNS.load(Relaxed) + 1500 < now || GATHERED.load(Relaxed) + 120 > now { return } let b = GetModuleHandleW(std::ptr::null()) as usize;
    let go = || -> Option<Vec<(One, u32)>> {
        let players = r::<usize>(r::<usize>(b + 0x2867090)? + 8)?; let (parts, ps) = (r::<usize>(b + 0x15bc3b8)?, r::<u32>(b + 0x15bc3c0)? as usize); let (ents, es) = (r::<usize>(b + 0x15bcdb8)?, r::<u32>(b + 0x15bcdc0)? as usize); let mut v = vec![];
        for i in 0..16 { let a = players + 0x2af0 * i; let Some(part) = r::<u32>(a + 4) else { continue }; if part == 0 || part == u32::MAX || r::<u32>(a + 0x644).is_none_or(|x| x == u32::MAX) { continue }
            let Some(e) = r::<u32>(parts + (part as usize & 0x1fff) * ps + 0x54) else { continue }; if e == u32::MAX { continue } let Some(p) = r::<[f32; 3]>(ents + (e as usize & 0x1fff) * es + 0xe0) else { continue }; v.push((One { i, team: r::<i8>(a + 0x738)?, me: false, p, seen: false, hp: 0.0 }, e)); } Some(v) };
    if let Some(v) = go() { if !v.is_empty() { gestures(b, &v); } }
} }
unsafe fn sign(b: usize, i: usize) -> Sign {
    let (part, head) = PARTS.try_lock().map_or((u32::MAX, 0.0), |q| (q[i].1, q[i].2));
    let emote = thing(b, part).and_then(|p| Some((r::<i32>(p + 0x14c)?, r::<u8>(p + 0x151)?))).map_or(-1, |(n, step)| if step == 0 || step == 3 { -1 } else { n }); let low = emote == -1 && head > 0.3 && head < 1.28; Sign { low, emote, shots: SHOTS[i].load(Relaxed) }
}
unsafe extern "system" fn shot(rec: usize, x: usize) {
    let b = GetModuleHandleW(std::ptr::null()) as usize; let mut e = u32::MAX; let who: unsafe extern "system" fn(usize, *mut u32) -> usize = std::mem::transmute(b + 0xfa2050); who(rec, &mut e);
    let body: unsafe extern "system" fn(u32) -> u32 = std::mem::transmute(b + 0x4966a0); let body = body(e); let players = r::<usize>(b + 0x2867090).and_then(|p| r::<usize>(p + 8)).unwrap_or(0);
    if body != u32::MAX && players != 0 { if let Some(i) = (0..16).find(|i| r::<u32>(players + 0x2af0 * i + 0x644) == Some(body)) { SHOTS[i].fetch_add(1, Relaxed); if PROBE.load(Relaxed) > GetTickCount64() { if let Ok(mut l) = LAST.try_lock() { *l = (i, *(rec as *const [u32; 24])); } } } }
    let f: unsafe extern "system" fn(usize, usize) = std::mem::transmute(ON_SHOT.load(Relaxed)); f(rec, x)
}
/// Hear the shots of others. Once, before any match, and only in copies with the live link.
pub unsafe fn listen() {
    let a = GetModuleHandleW(std::ptr::null()) as usize + 0xc11dd0; const HEAD: [u8; 20] = [0x40, 0x55, 0x53, 0x41, 0x57, 0x48, 0x8d, 0xac, 0x24, 0x80, 0xf8, 0xff, 0xff, 0x48, 0x81, 0xec, 0x80, 0x08, 0, 0];
    if r::<[u8; 20]>(a) != Some(HEAD) { return l!("SHOTS: not the code expected") } let t = VirtualAlloc(std::ptr::null_mut(), 64, 0x3000, 0x40) as usize; if t == 0 { return }
    *(t as *mut [u8; 20]) = HEAD; *((t + 20) as *mut [u8; 6]) = [0xff, 0x25, 0, 0, 0, 0]; ((t + 26) as *mut usize).write_unaligned(a + 20); ON_SHOT.store(t, Relaxed); gamelog::detour(0xc11dd0, shot as *const () as usize);
}
/// `signs`: also for the dead, whose `eyes` stand still: number,team,x,y,z,crouched,emote,shots for everybody with a body. Reads memory only.
/// `signs raw` (tests): for 10 s after it also the head's height, the flags of the controls, the emote's part and the last shot's record.
pub fn signs(raw: bool) -> String { unsafe {
    ASKED_SIGNS.store(GetTickCount64(), Relaxed);
    let b = GetModuleHandleW(std::ptr::null()) as usize; if raw { PROBE.store(GetTickCount64() + 10000, Relaxed); ON.store(GetTickCount64() + 5000, Relaxed); }
    let go = || -> Option<String> {
        let players = r::<usize>(r::<usize>(b + 0x2867090)? + 8)?; let (parts, ps) = (r::<usize>(b + 0x15bc3b8)?, r::<u32>(b + 0x15bc3c0)? as usize); let (ents, es) = (r::<usize>(b + 0x15bcdb8)?, r::<u32>(b + 0x15bcdc0)? as usize); let mut s = String::from("signs");
        for i in 0..16 { let a = players + 0x2af0 * i; let Some(part) = r::<u32>(a + 4) else { continue }; if part == 0 || part == u32::MAX || r::<u32>(a + 0x644).is_none_or(|x| x == u32::MAX) { continue }
            let Some(e) = r::<u32>(parts + (part as usize & 0x1fff) * ps + 0x54) else { continue }; if e == u32::MAX { continue } let Some(p) = r::<[f32; 3]>(ents + (e as usize & 0x1fff) * es + 0xe0) else { continue }; let g = sign(b, i);
            s += &format!(" {i},{},{:.2},{:.2},{:.2},{},{},{}", r::<i8>(a + 0x738)?, p[0], p[1], p[2], g.low as u8, g.emote, g.shots);
            if raw { let f = b + 0x19db690; let c = f + 0x20 + 0xe0 * i; let w = |o: usize| *((c + o) as *const u32); let k = PARTS.lock().map(|q| q[i]).unwrap_or((0, u32::MAX, 0.0)); let part = thing(b, k.1);
                s += &format!(" [there {} flags {:08x} edges {:08x} trigger {:.2} {:.2} head {:.2} emote part {:x} now {:?} said {:?} step {:?}]", *((f + 0x10) as *const u32) >> i & 1, w(4), w(0x78), f32::from_bits(w(0x70)), f32::from_bits(w(0x74)), k.2, k.1, part.and_then(|p| r::<i32>(p + 0x148)), part.and_then(|p| r::<i32>(p + 0x14c)), part.and_then(|p| r::<u8>(p + 0x151))); } }
        if raw { let l = LAST.lock().unwrap(); s += &format!(" | hearing {} last shot by {}: {}", ON_SHOT.load(Relaxed) != 0, l.0, l.1.iter().map(|x| format!("{x:x}={:.2}", f32::from_bits(*x))).collect::<Vec<_>>().join(" ")); } Some(s) };
    go().unwrap_or("nobody here".into())
} }
/// `folk` (tests): where I am, and every body the game has with its place, the people of the Tower too: number, distance, x y z. Only reads.
pub fn folk(who: usize) -> String { unsafe {
    let b = GetModuleHandleW(std::ptr::null()) as usize; let go = || -> Option<String> {
        let (parts, ps) = (r::<usize>(b + 0x15bc3b8)?, r::<u32>(b + 0x15bc3c0)? as usize); let (ents, es) = (r::<usize>(b + 0x15bcdb8)?, r::<u32>(b + 0x15bcdc0)? as usize); let players = r::<usize>(r::<usize>(b + 0x2867090)? + 8)?;
        let place = |part: usize| -> Option<([f32; 3], u32)> { let e = r::<u32>(parts + part * ps + 0x54)?; if e == u32::MAX || e == 0 { return None } let p = r::<[f32; 3]>(ents + (e as usize & 0x1fff) * es + 0xe0)?; if p.iter().all(|x| x.is_finite() && x.abs() < 5000.0) && p != [0.0; 3] { Some((p, e)) } else { None } };
        let mine: Vec<usize> = (0..16).filter_map(|i| r::<u32>(players + 0x2af0 * i + 4)).filter(|x| *x != 0 && *x != u32::MAX).map(|x| x as usize & 0x1fff).collect(); let me = place(*mine.get(who)?)?.0;
        let mut v: Vec<(f32, usize, [f32; 3], u32)> = (0..512).filter_map(|i| place(i).map(|(p, e)| (((p[0] - me[0]).powi(2) + (p[1] - me[1]).powi(2) + (p[2] - me[2]).powi(2)).sqrt(), i, p, e))).collect(); v.sort_by(|x, y| x.0.total_cmp(&y.0));
        Some(format!("me {:.1} {:.1} {:.1} turn {:.3} |{}", me[0], me[1], me[2], { let a = mouse::AIM.load(Relaxed); if a == 0 { 0.0 } else { r::<f32>(a + 0x38).unwrap_or(0.0) } }, v.iter().take(90).map(|(d, i, p, e)| format!(" {i}:{e:x}:{d:.0}m:{:.1},{:.1},{:.1}", p[0], p[1], p[2])).collect::<String>())) };
    go().unwrap_or("nobody here".into())
} }
/// Does a bot play this copy?
pub fn awake() -> bool { ON.load(Relaxed) >= unsafe { GetTickCount64() } }
/// Elimination: is an overtime about to end undecided (a rule of our own, "d1_near"), this player's place goes into user/standing.txt twice a second; the servers find out from it who is nearest to the zone (server/match.py nearest).
unsafe fn standing(t: u64) {
    static NEXT: AtomicU64 = AtomicU64::new(0); if t < NEXT.load(Relaxed) { return } NEXT.store(t + 500, Relaxed); let b = GetModuleHandleW(std::ptr::null()) as usize; if april::rule(b, april::fnv(b"d1_near")) != Some(1) { return }
    let own = || -> Option<[f32; 3]> { let players = r::<usize>(r::<usize>(b + 0x2867090)? + 8)?; let (parts, ps) = (r::<usize>(b + 0x15bc3b8)?, r::<u32>(b + 0x15bc3c0)? as usize); let (ents, es) = (r::<usize>(b + 0x15bcdb8)?, r::<u32>(b + 0x15bcdc0)? as usize);
        (0..16).find_map(|i| { let a = players + 0x2af0 * i; let part = r::<u32>(a + 4)?; if part == 0 || part == u32::MAX || r::<u32>(a + 0x644)? == u32::MAX { return None } let w = parts + (part as usize & 0x1fff) * ps; if r::<u8>(w + 0x40)? & 1 == 0 { return None } let e = r::<u32>(w + 0x54)?; if e == u32::MAX { return None } r::<[f32; 3]>(ents + (e as usize & 0x1fff) * es + 0xe0) }) };
    if let Some(p) = own() { let _ = std::fs::write(format!("{}\\standing.txt", env("D1_USER").unwrap_or(".".into())), format!("{:.2} {:.2} {:.2}", p[0], p[1], p[2])); }
}
/// Called by the aim hook. Costs nothing until somebody asked in the last seconds.
pub unsafe fn frame() { let t = GetTickCount64(); standing(t); if ON.load(Relaxed) < t { return } let b = GetModuleHandleW(std::ptr::null()) as usize; if let Some(v) = look(b) { *ALL.lock().unwrap() = v; AT.store(t, Relaxed); } }
/// Follow a player with the gun, every frame, and shoot when it points there. (player, height above the feet, error beside and up in radians, radians a frame at most); (tolerance in metres, until this frame)
static TRACK: Mutex<Option<(usize, f32, f32, f32, f32)>> = Mutex::new(None); static SHOOT: Mutex<Option<(f32, u64, u64)>> = Mutex::new(None); static OFF: Mutex<(f32, u32)> = Mutex::new((99.0, 0));
/// `track PLAYER HEIGHT BESIDE UP DEGREES`, `track` alone: let go. `shoot METRES FRAMES`: pull the trigger once within so many frames, as soon as the gun is no further off than that.
pub fn order(what: &str, v: &[f32]) -> String {
    if v.iter().any(|x| !x.is_finite()) { return "numbers, please".into() }
    match (what, v.len()) { ("track", 0) => { if let Ok(mut t) = TRACK.lock() { *t = None; } if let Ok(mut s) = SHOOT.lock() { *s = None; } } ("track", 5) => *TRACK.lock().unwrap() = Some((v[0] as usize, v[1], v[2], v[3], v[4].to_radians())),
        ("shoot", 2 | 3) => *SHOOT.lock().unwrap() = Some((v[0], kmd::frames() + v[1] as u64 * (pace::rate() as u64 / 30).max(1), v.get(2).copied().unwrap_or(3.0) as u64 * (pace::rate() as u64 / 30).max(1))), _ => return "track PLAYER HEIGHT BESIDE UP DEGREES | shoot METRES FRAMES [FRAMES HELD]".into() }
    let o = OFF.lock().unwrap(); format!("ok {:.2} {}", o.0, o.1)
}
/// A hand, not a machine: it sees the other one some frames late and guesses where they are by now, swings with a mass so that it overshoots, never lies quite still, is kicked by each shot,
/// and pulls the trigger when it believes to be on target. (frames late, pull, what is left of the swing each frame, drift in radians, how well it guesses 0..1): `hand LATE PULL SWING DRIFT GUESS`
static HAND: Mutex<[f32; 5]> = Mutex::new([5.0, 0.16, 0.45, 0.018, 0.7]);
struct Arm { who: usize, last: u64, past: [[f32; 3]; 16], n: usize, v: [f32; 2], drift: [f32; 2], seed: u64 }
static ARM: Mutex<Arm> = Mutex::new(Arm { who: 99, last: 0, past: [[0.0; 3]; 16], n: 0, v: [0.0; 2], drift: [0.0; 2], seed: 0x2545_F491_4F6C_DD1D });
/// Roughly normal, from twelve even ones.
fn wild(s: &mut u64) -> f32 { (0..12).map(|_| { *s ^= *s << 13; *s ^= *s >> 7; *s ^= *s << 17; (*s >> 40) as f32 / 16_777_216.0 }).sum::<f32>() - 6.0 }
pub fn hand(v: &[f32]) -> String { if v.len() != 5 || v.iter().any(|x| !x.is_finite()) { return "hand LATE PULL SWING DRIFT GUESS".into() } *HAND.lock().unwrap() = [v[0].clamp(0.0, 11.0), v[1].clamp(0.02, 1.0), v[2].clamp(0.0, 0.9), v[3].clamp(0.0, 0.2), v[4].clamp(0.0, 1.0)]; ARM.lock().unwrap().seed ^= unsafe { GetTickCount64() } << 20 | GetCurrentProcessIdSafe() as u64; "ok".into() }
#[allow(non_snake_case)] fn GetCurrentProcessIdSafe() -> u32 { std::process::id() }
/// The aim hook asks: where to? Also decides about the trigger, by what the hand believes.
pub unsafe fn aim(a: usize) -> Option<(f32, f32, f32)> {
    let (p, h, _, _, most) = (*TRACK.try_lock().ok()?)?; let all = ALL.try_lock().ok()?; let me = all.iter().find(|x| x.me)?.p; let f = all.iter().find(|x| x.i == p)?.p; let [late, pull, swing, sd, guess] = *HAND.try_lock().ok()?; let mut m = ARM.try_lock().ok()?; let now = kmd::frames();
    // the hand thinks thirty times a second, at any frame rate; what it moves is spread over the steps between (at 60 and more it reacted and turned too fast)
    let steps = (pace::rate() as u64 / 30).max(1); if steps > 1 && m.who == p && now < m.last + steps { let (ct, cl) = (*((a + 0x38) as *const f32), *((a + 0x3c) as *const f32)); let k = steps as f32; return Some((ct + m.v[0] / k, cl + m.v[1] / k, most / k)) }
    if m.who != p || now > m.last + 8 * steps { m.who = p; m.past = [f; 16]; m.n = 0; if now > m.last + 8 * steps { m.v = [0.0; 2]; } let k = [wild(&mut m.seed), wild(&mut m.seed)]; m.drift = [k[0] * sd * 1.6, k[1] * sd]; } m.last = now;       // a new target: badly placed at first
    m.n += 1; let n = m.n; m.past[n & 15] = f; let was = |k: usize| m.past[n.wrapping_sub(k) & 15]; let late = (late as usize).min(n.min(11)); let (s, e) = (was(late), was((late + 4).min(n.min(15)))); let q: [f32; 3] = std::array::from_fn(|i| s[i] + (s[i] - e[i]) / 4.0 * late as f32 * if i == 2 { 0.0 } else { guess });
    let keep = 0.94f32; let k = (1.0 - keep * keep).sqrt(); let w = [wild(&mut m.seed), wild(&mut m.seed)]; m.drift = [m.drift[0] * keep + w[0] * sd * k, m.drift[1] * keep + w[1] * sd * 0.6 * k];
    let at = |f: [f32; 3]| { let d = [f[0] - me[0], f[1] - me[1], f[2] + h - me[2] - 1.68]; let flat = d[0].hypot(d[1]).max(0.3); (d[1].atan2(d[0]), -d[2].atan2(flat), flat) }; let pi = std::f32::consts::PI; let turn = |x: f32| (x + pi).rem_euclid(2.0 * pi) - pi;
    let (ct, cl) = (*((a + 0x38) as *const f32), *((a + 0x3c) as *const f32)); let (t, l, flat) = at(q); let (et, el) = (turn(t + m.drift[0] - ct), l + m.drift[1] - cl); m.v = [(m.v[0] * swing + et * pull).clamp(-most, most), (m.v[1] * swing + el * pull).clamp(-most, most)];
    let real = at(f); let off = (turn(real.0 - ct) * flat).hypot((real.1 - cl) * flat); let felt = (turn(t - ct) * flat).hypot((l - cl) * flat);
    if let (Ok(mut s), Ok(mut o)) = (SHOOT.try_lock(), OFF.try_lock()) { o.0 = off; if let Some((tol, until, keep)) = *s { if now > until { *s = None; } else if felt <= tol { *s = None; o.1 += 1; let k = wild(&mut m.seed); m.drift[1] -= 0.35 * sd * (1.0 + k.abs()); m.drift[0] += 0.3 * sd * k; live::tap(input::name("RT")?, keep); } } }
    let k = steps as f32; Some((ct + m.v[0] / k, cl + m.v[1] / k, most / k))
}
/// `eyes`: age in ms, then for every living player: number,team,me,sees,x,y,z,shield and health (2 = full), crouched, emote (-1: none), shots heard so far; then ammo:LOADED:FITS:SPARE for primary, special and heavy, last able:CHARGE:READY for grenade, super and melee
pub fn eyes() -> String {
    let t = unsafe { GetTickCount64() }; ON.store(t + 5000, Relaxed); let at = AT.load(Relaxed); let mut s = format!("{}", if at == 0 { 999999 } else { t - at }); let b = unsafe { GetModuleHandleW(std::ptr::null()) } as usize;
    for o in ALL.lock().unwrap().iter() { let g = unsafe { sign(b, o.i) }; s += &format!(" {},{},{},{},{:.2},{:.2},{:.2},{:.2},{},{},{}", o.i, o.team, o.me as u8, o.seen as u8, o.p[0], o.p[1], o.p[2], o.hp, g.low as u8, g.emote, g.shots); }
    // the HUD's own numbers, exe+0x19e6b1c, 0x30 bytes a weapon: loaded, fits, spare, most spare
    let b = unsafe { GetModuleHandleW(std::ptr::null()) } as usize + 0x19e6b1c; s += " ammo"; for i in 0..3 { let v = unsafe { *((b + 0x30 * i) as *const [f32; 4]) }; s += &format!(":{:.0}:{:.0}:{:.0}", v[0], v[1], v[2]); }
    // how far grenade, super and melee are charged: exe+0x19e6718, 0xa0 bytes each; charge 0 to 1, then flags whose lowest bit says ready
    let b = b - 0x19e6b1c + 0x19e6718; s += " able"; for i in 0..3 { let (c, f) = unsafe { (*((b + 0xa0 * i) as *const f32), *((b + 0xa0 * i + 4) as *const u32)) }; s += &format!(":{:.2}:{}", if c.is_finite() { c } else { 0.0 }, f & 1); } s
}
/// `rays X Y Z X Y Z ..`: 1 for every line with something solid in it, 0 for a free one. At most 4000.
pub fn rays(v: &[f32]) -> String {
    let l: Vec<Line> = v.chunks_exact(6).take(4000).map(|c| c.try_into().unwrap()).collect(); if l.is_empty() || v.iter().any(|x| !x.is_finite()) { return "rays X Y Z X Y Z ..".into() }
    ON.store(unsafe { GetTickCount64() } + 5000, Relaxed); *TOLD.lock().unwrap() = None; *ASK.lock().unwrap() = Some(l);
    { let l = TOLD.lock().unwrap(); let (mut l, _) = BELL.wait_timeout_while(l, std::time::Duration::from_millis(200), |l| l.is_none()).unwrap(); if let Some(x) = l.take() { return x.iter().map(|h| if *h { '1' } else { '0' }).collect() } }      // woken by the step that asked the world, not looking every 5 ms
    *ASK.lock().unwrap() = None; "nobody looks".into()
}
