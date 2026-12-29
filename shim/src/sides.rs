// SPDX-License-Identifier: GPL-2.0-or-later
//! The teams of Elimination change sides every round. At the start of a round exe+0x4c8e10 walks over the map's starting points and takes those whose team is the player's own (compared at exe+0x4c8ec6). When the server says
//! that this round is played with the sides changed (a rule of our own, "d1_flip"), that one comparison sees the other team's number (the two teams are 16 and 17 in the game). Teams, names and scores know nothing of it.
use super::*;
unsafe extern "C" fn side(team: i32) -> i32 { static SAID: AtomicU32 = AtomicU32::new(0); if SAID.swap(team as u32 + 1, Relaxed) != team as u32 + 1 { l!("SIDES: this player's side is number {team}"); } let b = GetModuleHandleW(std::ptr::null()) as usize; if (16..18).contains(&team) && april::rule(b, april::fnv(b"d1_flip")) == Some(1) { 33 - team } else { team } }
/// How long the fallen cannot be revived (exe+942490, on every console at the moment of death): seconds as a half float at +2 of the player's own report, which stays 0 here, so a revive was possible at once. The server's record
/// of the player lies 0x70 bytes before the report in the same object: read there, the server says how long (match.py REVIVE); its "none" (0xffff, not a number) leaves it to the mode's rule.
unsafe fn wait(base: usize) {
    let at = base + 0x9424d9; let old = *(at as *const [u8; 4]); if old != [0x0f, 0xb7, 0x48, 0x02] { return l!("REVIVE: unexpected game code {old:02x?}") }
    let mut o = 0; VirtualProtect(at as P, 4, 0x40, &mut o); *((at + 3) as *mut u8) = 0x92; VirtualProtect(at as P, 4, o, &mut o); mouse::fresh(at, 4); l!("REVIVE: the server says how long the fallen wait");
}
/// The end of a round: the game (exe+0x4e0030, five states) starts to go dark in state 0 and in the very next step, state 1, everybody still alive is made to fall, in plain sight for a third of a second (the user, 25 Dec 2026: retail
/// hides that behind the round's board). State 1 now waits as state 2 does: until the picture is dark, by the same two questions, or a second and a half at the most.
unsafe extern "C" fn dark() -> bool {
    static SINCE: std::sync::Mutex<Option<std::time::Instant>> = std::sync::Mutex::new(None); let b = GetModuleHandleW(std::ptr::null()) as usize; let id = *((b + 0x15d5624) as *const i32);
    let going: unsafe extern "C" fn(usize, *const i32) -> bool = std::mem::transmute(b + 0x53aa20); let much: unsafe extern "C" fn(usize, *const i32) -> f32 = std::mem::transmute(b + 0x53a9d0); let g = b + 0x15e2118;
    let mut s = SINCE.lock().unwrap(); let t = s.get_or_insert_with(std::time::Instant::now).elapsed().as_secs_f32();
    let ok = !going(g, &id) || (much(g, &id) - 1.0).abs() < 0.001; if ok || t > 1.5 { *s = None; l!("ROUND over: {} after {t:.2} s, now the living fall", if ok { "dark" } else { "NOT dark" }); return true } false
}
unsafe fn curtain(base: usize) {
    let at = base + 0x4e00c8; let old = *(at as *const [u8; 5]); if old != [0x48, 0x8d, 0x4c, 0x24, 0x38] { return l!("ROUND: unexpected game code {old:02x?}") } let c = mouse::room(base); if c.is_null() { return l!("ROUND: no room near the game") }
    let mut b: Vec<u8> = vec![0x48, 0xb8]; b.extend((dark as *const () as usize).to_le_bytes()); b.extend([0xff, 0xd0, 0x84, 0xc0, 0x0f, 0x84]);      // dark()? if not: out of here, the same state again in the next step
    let to = |b: &Vec<u8>, x: usize| ((x as i64 - (c as i64 + b.len() as i64 + 4)) as i32).to_le_bytes(); let d = to(&b, base + 0x4e0259); b.extend(d); b.extend(old); b.push(0xe9); let d = to(&b, at + 5); b.extend(d);
    std::ptr::copy_nonoverlapping(b.as_ptr(), c as *mut u8, b.len()); let mut j = [0xe9, 0, 0, 0, 0]; j[1..5].copy_from_slice(&((c as i64 - (at as i64 + 5)) as i32).to_le_bytes());
    let mut o = 0; VirtualProtect(at as P, 5, 0x40, &mut o); *(at as *mut [u8; 5]) = j; VirtualProtect(at as P, 5, o, &mut o); mouse::fresh(at, 5); l!("ROUND: the living fall in the dark");
}
pub unsafe fn install() {
    let base = GetModuleHandleW(std::ptr::null()) as usize; wait(base); curtain(base); if std::env::var_os("D1_SPAWNS").is_some() { watch(base); } let at = base + 0x4c8ec6; let old = *(at as *const [u8; 6]); if old != [0x8b, 0x45, 0x28, 0x39, 0x45, 0xc0] { return l!("SIDES: unexpected game code {old:02x?}") } let c = mouse::room(base); if c.is_null() { return l!("SIDES: no room near the game") }
    let mut b: Vec<u8> = vec![0x8b, 0x4d, 0x28, 0x48, 0xb8]; b.extend((side as *const () as usize).to_le_bytes()); b.extend([0xff, 0xd0, 0x39, 0x45, 0xc0, 0xe9]);      // side(team); compared with the point's team; back to the jump that follows
    let d = (at + 6) as i64 - (c as i64 + b.len() as i64 + 4); b.extend((d as i32).to_le_bytes()); std::ptr::copy_nonoverlapping(b.as_ptr(), c as *mut u8, b.len());
    let mut j = [0xe9, 0, 0, 0, 0, 0x90]; j[1..5].copy_from_slice(&((c as i64 - (at as i64 + 5)) as i32).to_le_bytes()); let mut o = 0; VirtualProtect(at as P, 6, 0x40, &mut o); *(at as *mut [u8; 6]) = j; VirtualProtect(at as P, 6, o, &mut o); mouse::fresh(at, 6); l!("SIDES ready");
}
/// D1_SPAWNS=1 (tests): every starting place the game settles on (exe+0x4c7e4d, the end of its choice): which of its ways found it, the ways allowed, the name of the group asked for, the place.
unsafe extern "C" fn told(way: u32, mask: u32, name: u32, at: *const [f32; 8]) { let p = *at; l!("SPAWN way {way} of {mask:x}, group {name:08x}, at {:.0} {:.0} {:.0}, flip {:?}", p[4], p[5], p[6], april::rule(GetModuleHandleW(std::ptr::null()) as usize, april::fnv(b"d1_flip"))); }
unsafe fn watch(base: usize) {
    let at = base + 0x4c7e4d; let old = *(at as *const [u8; 12]); if old != [0x41, 0x0f, 0xb6, 0xc6, 0x48, 0x8b, 0x9c, 0x24, 0x98, 0, 0, 0] { return l!("SPAWNS: unexpected game code {old:02x?}") } let c = mouse::room(base); if c.is_null() { return }
    let mut b: Vec<u8> = vec![0x89, 0xf1, 0x0f, 0xb6, 0xd3, 0x44, 0x8b, 0x45, 0xe4, 0x4d, 0x89, 0xf9, 0x48, 0xb8]; b.extend((told as *const () as usize).to_le_bytes()); b.extend([0xff, 0xd0]); b.extend(old); b.push(0xe9);
    let d = (at + 12) as i64 - (c as i64 + b.len() as i64 + 4); b.extend((d as i32).to_le_bytes()); std::ptr::copy_nonoverlapping(b.as_ptr(), c as *mut u8, b.len());
    let mut j = [0x90u8; 12]; j[0] = 0xe9; j[1..5].copy_from_slice(&((c as i64 - (at as i64 + 5)) as i32).to_le_bytes()); let mut o = 0; VirtualProtect(at as P, 12, 0x40, &mut o); *(at as *mut [u8; 12]) = j; VirtualProtect(at as P, 12, o, &mut o); mouse::fresh(at, 12); l!("SPAWNS watched");
}
