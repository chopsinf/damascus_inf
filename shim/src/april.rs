// SPDX-License-Identifier: GPL-2.0-or-later
//! The Crucible of April 2016 (update 2.2.0): every round of Elimination begins with special ammo. This build (April 2017) takes it away after the first life. So when the server
//! says a new round has begun (a rule of our own, "d1_round" = its number, sent with the mode's), the special weapon gets what the game itself gave it at the first start.
//! Everywhere without rounds every respawn does ("d1_spawn", another number for each match): the game brings along only what was left at the death, so whoever died with an empty shotgun came back with none (the user, 29 Dec 2026).
//! A revival within a round gives none, then as now. Asked once a frame from the aim hook, so only while this player is alive.
use super::*; use std::sync::{Mutex, atomic::AtomicI32};
/// The hash the game names its rules by (FNV-1).
pub const fn fnv(s: &[u8]) -> u32 { let mut h = 0x811C_9DC5u32; let mut i = 0; while i < s.len() { h = h.wrapping_mul(0x0100_0193) ^ s[i] as u32; i += 1; } h }
const ROUND: u32 = fnv(b"d1_round"); const FIRSTROUND: u32 = fnv(b"d1_first"); const SPAWN: u32 = fnv(b"d1_spawn"); static MATCH: Mutex<(i32, u32)> = Mutex::new((0, u32::MAX));      // the match, and the body whose special weapon was seen to
/// A life in a mode without rounds. now: (match, body); seen: the last one that was seen to. None: nothing to do; Some(true): the first life of a match, the game gives the ammo itself and we remember how much; Some(false): a respawn.
fn life(now: (i32, u32), seen: (i32, u32)) -> Option<bool> { if now.0 == 0 || now == seen { None } else { Some(now.0 != seen.0) } }
/// (body, kind of gun, where its ammo is, [spare, loaded] when last looked at); (kind, what the body before had last)
static HELD: Mutex<(Option<(u32, u32, usize, [i32; 2])>, Option<(u32, [i32; 2])>)> = Mutex::new((None, None));
unsafe fn r<T: Copy>(p: usize) -> Option<T> { if p > 0x10000 && scan::readable(p, std::mem::size_of::<T>()) { Some(*(p as *const T)) } else { None } }
/// An object of the game by its handle.
pub unsafe fn object(b: usize, h: u32) -> Option<usize> {
    if h == u32::MAX { return None } let o = r::<usize>(b + 0x15bdd78)? + (h & 0x1fff) as usize * r::<u32>(b + 0x15bdd80)? as usize; let back = r::<usize>(o + 8)?; Some(o.wrapping_sub(back & r::<i32>(b + 0x15bdd98)? as isize as usize)) }
/// A rule of the mode with a whole number, as the game has it now (exe+15E21C8: count, then 24 bytes each: hash, type, value).
pub unsafe fn rule(b: usize, hash: u32) -> Option<i32> { let t = r::<usize>(b + 0x15e21c8)?; let n = r::<u32>(t)?.min(600) as usize; if !scan::readable(t, 4 + 24 * n) { return None } (0..n).map(|i| t + 4 + 24 * i).find(|&a| (a as *const u32).read_unaligned() == hash).map(|a| ((a + 8) as *const i32).read_unaligned()) }
static BODY: AtomicU32 = AtomicU32::new(u32::MAX); static GAVE: AtomicU32 = AtomicU32::new(u32::MAX); static SEEN: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0); static BEGAN: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
static LAST: AtomicI32 = AtomicI32::new(0); static UNTIL: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0); static FIRST: Mutex<Vec<(u32, [i32; 2])>> = Mutex::new(Vec::new());
/// Hand cannons, snipers and heavy weapons are objects of type 80aab228, shotguns 80aa2d7e: all of 80aaxxxx with an owner here and sensible ammo count.
const WEAPON: u32 = 0x80aa_b228; const OWNER: usize = 0x830; const HAND: usize = 0x83c; const AMMO: usize = 0x24a0;
/// This player's weapons: the one in hand is named in the body, the others are the weapons in the table of objects with the same owner. (kind of gun, where its ammo is: spare, loaded; which one: 0 primary, 1 special, 2 heavy; how many it holds)
unsafe fn guns(b: usize, body: u32) -> Option<Vec<(u32, usize, u32, i32)>> {
    let hand = object(b, r::<u32>(object(b, body)? + HAND)?)?; let owner = r::<u32>(hand + OWNER)?; if owner == u32::MAX { return None }
    let (t, st, mask) = (r::<usize>(b + 0x15bdd78)?, r::<u32>(b + 0x15bdd80)? as usize, r::<i32>(b + 0x15bdd98)? as isize as usize); if st < 0x1c || !scan::readable(t, st * 0x2000) { return None }
    let mut v = vec![]; for i in 0..0x2000 { let e = t + i * st; if *((e + 0x18) as *const u32) >> 16 != WEAPON >> 16 { continue } let o = e.wrapping_sub(*((e + 8) as *const usize) & mask); if r::<u32>(o + OWNER) == Some(owner) { if let (Some(k), Some(a)) = (r::<u32>(o), r::<[i32; 2]>(o + AMMO)) { if a.iter().all(|x| (0..2000).contains(x)) { if let (Some(slot), Some(mag)) = (r::<u32>(o + AMMO + 0x14), r::<f32>(o + AMMO - 0x94)) { if slot < 3 { v.push((k, o + AMMO, slot, if (1.0..100.0).contains(&mag) { mag as i32 } else { 1 })); } } } } } } Some(v)
}
/// Which weapon this player has in hand: 0 primary, 1 special, 2 heavy.
pub unsafe fn slot() -> Option<u32> { let (b, body) = (GetModuleHandleW(std::ptr::null()) as usize, BODY.load(Relaxed)); if body == u32::MAX { return None } r::<u32>(object(b, r::<u32>(object(b, body)? + HAND)?)? + AMMO + 0x14).filter(|s| *s < 3) }
/// How many rounds go into this gun. It says itself (x.3), but one that is loaded shell by shell says 1, how many a movement of the hand puts in: a shotgun came back with one of five (the user, 30 Dec 2026). Then the display knows, or what it held before.
fn full(own: i32, shown: i32, held: i32) -> i32 { own.max(held).max(if own <= 1 && (2..=12).contains(&shown) { shown } else { 1 }) }
/// Ice Breaker holds six, makes its own and carries none: no spare for it (the user, 31 Dec 2026: a friend could reload it and had eight). Which gun it is this person's own server knows (server/bap.py alone.txt).
fn alone() -> bool { std::fs::read_to_string(format!("{}\\alone.txt", env("D1_USER").unwrap_or(".".into()))).is_ok_and(|t| t.trim() == "1") }
/// [spare, loaded] for such a gun: full, and nothing beside it.
fn by_itself(own: i32, now: [i32; 2]) -> [i32; 2] { [0, if own > 1 { own } else { now[1].max(1) }] }
pub unsafe fn frame(body: u32) {
    static N: AtomicU32 = AtomicU32::new(0); if N.fetch_add(1, Relaxed) % 8 != 0 { return } let b = GetModuleHandleW(std::ptr::null()) as usize; let t = GetTickCount64();
    let hud = |w: usize, i: usize| *((b + 0x19e6b1c + 0x30 * w + 4 * i) as *const f32) as i32; let (loaded, fits, spare) = (hud(1, 0), hud(1, 1), hud(1, 2));      // the special weapon as the HUD has it
    let old = BODY.swap(body, Relaxed); if old != body { SEEN.store(t, Relaxed); l!("APRIL a new body {body:x}, was {old:x}"); }
    // D1_GUNS=1: what stands around the ammo of each gun, and what the display says of the three.
    { static SAID: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0); if N.load(Relaxed) % 64 == 1 && env("D1_GUNS").is_some() { if let Some(g) = guns(b, body) { let k = g.iter().fold(body as u64, |a, x| a.wrapping_mul(31) ^ x.0 as u64); if SAID.swap(k, Relaxed) != k { l!("GUNS display {:?}", (0..3).map(|w| [hud(w, 0), hud(w, 1), hud(w, 2)]).collect::<Vec<_>>()); for x in g { l!("GUNS {:x} place {} {} spare, loaded {:?}", x.0, x.2, x.3, r::<[i32; 2]>(x.1)); } } } } }
    if let Some(round) = rule(b, ROUND) { let was = LAST.swap(round, Relaxed); if round != was { UNTIL.store(t + 25_000, Relaxed); BEGAN.store(t, Relaxed); l!("APRIL a round begins ({round})"); } }
    static GAME: AtomicI32 = AtomicI32::new(0); let game = rule(b, SPAWN).unwrap_or(0); let began = GAME.swap(game, Relaxed) != game;      // the rule may come after the first body
    let lived = life((game, body), *MATCH.lock().unwrap()); if lived.is_some() && (old != body || began) { UNTIL.store(t + 25_000, Relaxed); }
    // What the special weapon holds is followed while this player lives, crates and all; with a new body the last of it becomes what they bring along.
    { let mut h = HELD.lock().unwrap(); if old != body { let last = h.0.take().filter(|x| x.0 == old).map(|x| (x.1, x.3)); if last.is_some() { h.1 = last; } }
        match &mut h.0 { Some(x) if x.0 == body && r::<u32>(x.2 - AMMO) == Some(x.1) => if let Some(n) = r::<[i32; 2]>(x.2).filter(|n| n.iter().all(|k| (0..200).contains(k))) { x.3 = n; },
            _ => if t > SEEN.load(Relaxed) + 300 && N.load(Relaxed) % 32 == 1 { h.0 = guns(b, body).and_then(|g| g.into_iter().find(|x| x.2 == 1)).and_then(|x| Some((body, x.0, x.1, r::<[i32; 2]>(x.1)?))); } } }
    // The round is announced while everybody still stands there in the dark in the old body; ammo given to that one is lost. So wait for the new one, or twelve seconds.
    if SEEN.load(Relaxed) + 1500 < BEGAN.load(Relaxed) && t < BEGAN.load(Relaxed) + 12_000 { return }
    if t > UNTIL.load(Relaxed) || t < SEEN.load(Relaxed) + 700 { return }
    // Every round begins with what they last had, and never less than what the game gives at the start of a match (it only brings along what was left at a death: one bullet, 27 Dec 2026). Each gun says itself which of the three it is.
    let Some(x) = guns(b, body).and_then(|g| g.into_iter().find(|x| x.2 == 1)) else { return }; let Some(now) = r::<[i32; 2]>(x.1) else { return }; let sum = |n: [i32; 2]| n[0] + n[1]; UNTIL.store(0, Relaxed); GAVE.store(body, Relaxed);
    let mut f = FIRST.lock().unwrap(); if let Some(m) = rule(b, SPAWN).filter(|m| *m != 0) { *MATCH.lock().unwrap() = (m, body); }
    if alone() { let give = by_itself(x.3, now); f.retain(|y| y.0 != x.0); if give != now { *(x.1 as *mut [i32; 2]) = give; if let Some(y) = HELD.lock().unwrap().0.as_mut().filter(|y| y.0 == body) { y.3 = give; } for (i, v) in [(0, give[1]), (2, 0)] { *((b + 0x19e6b1c + 0x30 + 4 * i) as *mut f32) = v as f32; } } return l!("APRIL {:x} makes its own ammo: {} loaded, none spare (it had {} and {})", x.0, give[1], now[1], now[0]) }
    if rule(b, FIRSTROUND) == Some(1) || lived == Some(true) { if sum(now) > 0 { f.retain(|y| y.0 != x.0); let m = full(x.3, fits, now[1]); f.push((x.0, if sum(now) < 2 + m { [2, m] } else { now })); l!("APRIL a match begins with {} loaded, {} spare for {:x}", now[1], now[0], x.0); } return }
    let start = f.iter().find(|y| y.0 == x.0).map(|y| y.1); let mag = full(x.3, if start.is_some() { 0 } else { fits } /* the display may still be at the gun before this one */, now[1].max(start.map_or(0, |s| s[1]))); let start = start.unwrap_or([2, mag]); let brought = HELD.lock().unwrap().1.filter(|y| y.0 == x.0).map(|y| y.1).unwrap_or([0, 0]);
    let all = sum(brought).max(sum(start)).max(sum(now)); let l = mag.min(all); if sum(now) >= all && now[1] >= l { return l!("APRIL special weapon {:x} keeps {} loaded, {} spare", x.0, now[1], now[0]) }
    let give = [all - l, l]; *(x.1 as *mut [i32; 2]) = give; if let Some(y) = HELD.lock().unwrap().0.as_mut().filter(|y| y.0 == body) { y.3 = give; }
    // The display learns of the ammo only at the next shot (it said 0 with five shells in the gun), so it is told as well.
    for (i, v) in [(0, give[1]), (2, give[0])] { *((b + 0x19e6b1c + 0x30 + 4 * i) as *mut f32) = v as f32; } l!("APRIL special weapon {:x} has {} loaded, {} spare for this round (the game gave {} and {}, last had {})", x.0, give[1], give[0], now[1], now[0], sum(brought));
}
#[cfg(test)] mod tests { use super::*;
    #[test] fn a_shotgun_comes_back_full() { assert_eq!([full(1, 5, 0), full(1, 0, 5), full(1, 5, 5), full(4, 4, 1), full(4, 5, 0), full(1, 1, 1), full(1, 900, 0)], [5, 5, 5, 4, 4, 1, 1]); }
    #[test] fn ice_breaker_has_no_spare() { assert_eq!([by_itself(6, [2, 6]), by_itself(6, [0, 1]), by_itself(6, [0, 6]), by_itself(1, [0, 4])], [[0, 6], [0, 6], [0, 6], [0, 4]]); }
    #[test] fn every_respawn_counts_once() { assert_eq!([life((0, 5), (0, 9)), life((7, 5), (0, 9)), life((7, 5), (7, 5)), life((7, 6), (7, 5)), life((8, 6), (7, 6))], [None, Some(true), None, Some(false), Some(true)]); }
}
