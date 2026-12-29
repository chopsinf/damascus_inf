// SPDX-License-Identifier: GPL-2.0-or-later
//! What is looked at in the Enclave is seen on the own character at once, before anything is equipped: the game's own preview. Its figures on the menu's pages are made by exe+0x730e20 (who, what is worn, and one item that takes the place of
//! the worn one, shaders too); on the page of an item's details that item is the one looked at. The character page gives none: here it gets ours. A figure is made anew when the number of its family's last update (exe+0x649ad0) is
//! another one than when it was made; ours is added to it, so that this happens exactly when another item is wanted. Nothing goes to the server and nothing is worn. D1_TRYON=0 leaves it out.
//!
//! The other half: the ship in orbit follows a change, one's own and that of everybody in the party. The game keeps the looks of all in orbit in a table (20 entries of 0xe48 bytes) and reads an entry anew when the player's card changes
//! (exe+0x72a7c0), but it puts a ship in its place only while the place is empty (exe+0x5c9750). So when the ship in an entry is another one than the one that flies, the game's own message (exe+0x4bd9f0, 4: the vehicle) loads the new ship
//! while the old one still flies, and when that is loaded the old one is taken away (exe+0x4bd7b0): the game puts the new one there by itself. D1_SHIP=0 leaves it out.
use super::*; use std::sync::{Mutex, atomic::{AtomicBool, AtomicU64}};
static WANT: AtomicU32 = AtomicU32::new(0); static TURN: AtomicU32 = AtomicU32::new(0); static AGE: AtomicUsize = AtomicUsize::new(0); static MAKE: AtomicUsize = AtomicUsize::new(0); static QUEUE: AtomicUsize = AtomicUsize::new(0);
/// How many figures were made with something of ours on (`tryon` on the live link), and how many the game would not make.
static MADE: [AtomicU32; 2] = [const { AtomicU32::new(0) }; 2];
/// The item to be seen on the character, by its number in the game's list; None: what is worn.
pub fn want(c: Option<u32>) { WANT.store(c.map_or(0, |c| c + 1), Relaxed); }
pub fn told() -> String { let n = |w: u32| if w == 0 { "nothing".into() } else { (w - 1).to_string() }; format!("wanted {}, shown {}, changed {} times, figures with it {}, refused {}, asked for {}, came {}, hooks {}", n(WANT.load(Relaxed)), n(SHOWN.load(Relaxed)), TURN.load(Relaxed), MADE[0].load(Relaxed), MADE[1].load(Relaxed), LOAD[0].load(Relaxed), LOAD[1].load(Relaxed), if MAKE.load(Relaxed) != 0 { "in place" } else { "missing" }) }
// ---- the item's definition has to be in memory
/// Definitions are loaded on demand: the game's investment_item_definition_loader (exe+0x6b7440) keeps a list for every place that needs some (who is worn by whom, a vendor's goods, rewards), and with every step (exe+0x6b5460) asks its
/// world_tag_loader for what is new in a list and lets go of what has left it. The last list (+0x7fb8, room for 4) has nobody who fills it in this build (exe+0x6b3b10 is an empty function): it is ours, and what is looked at stands in it.
/// Written with the game's own exe+0x735100, the one all the other lists are filled with.
static STEP: AtomicUsize = AtomicUsize::new(0); static ASKED: AtomicU32 = AtomicU32::new(0); static SHOWN: AtomicU32 = AtomicU32::new(0); static SINCE: AtomicU64 = AtomicU64::new(0); static LOAD: [AtomicU32; 2] = [const { AtomicU32::new(0) }; 2];
/// The loader asks for the list anew.
unsafe extern "system" fn fill(_: usize, list: usize) {
    let b = GetModuleHandleW(std::ptr::null()) as usize; let clear: unsafe extern "system" fn(usize) = std::mem::transmute(*((*(list as *const usize) + 0x40) as *const usize)); clear(list); let w = ASKED.load(Relaxed); if w == 0 { return }
    let mut seen = [[0u32; 0x400]; 2]; let mut all = 0u8; let (one, two) = seen.split_at_mut(1); let add: unsafe extern "system" fn(u16, usize, usize, *mut u32, *mut u32, *mut u8) = std::mem::transmute(b + 0x735100); add((w - 1) as u16, 0, list, one[0].as_mut_ptr(), two[0].as_mut_ptr(), &mut all);
}
static FILL: [unsafe extern "system" fn(usize, usize); 1] = [fill];
/// Our list's turn in the loader's step.
unsafe extern "system" fn step(loader: usize, list: usize, _: usize, first: i32) -> u8 {
    let real: unsafe extern "system" fn(usize, usize, *const usize, i32) -> u8 = std::mem::transmute(STEP.load(Relaxed)); let w = WANT.load(Relaxed); let now = kmd::frames();
    if ASKED.swap(w, Relaxed) != w { *((list + 0x44) as *mut u8) = 1; SINCE.store(now, Relaxed); if w != 0 { LOAD[0].fetch_add(1, Relaxed); } }      // looked at again once the request before it is done
    let ours = FILL.as_ptr() as usize; let r = real(loader, list, &ours, first);
    // no request on its way, nothing to be asked, and every part of it there
    let n = *((list + 0x18) as *const u32); let there = w != 0 && *((list + 0x40) as *const u32) == u32::MAX && *((list + 0x44) as *const u8) == 0 && n != 0 && { let b = GetModuleHandleW(std::ptr::null()) as usize; let m = *((b + 0x193a408) as *const usize); let has: unsafe extern "system" fn(usize, u32) -> i32 = std::mem::transmute(b + 0x32e790); m != 0 && (0..n.min(4) as usize).all(|i| has(m, *((list + 0x1c + 4 * i) as *const u32)) == 2) };
    let old = SHOWN.load(Relaxed); let new = if there { w } else if w == 0 || now > SINCE.load(Relaxed) + 2 * pace::rate() as u64 { 0 } else { old };      // the figure stays as it is until the next item has come; what never comes is not waited for
    if new != old { SHOWN.store(new, Relaxed); TURN.fetch_add(1, Relaxed); if new != 0 && LOAD[1].fetch_add(1, Relaxed) == 0 { l!("TRYON: {} has come after {} steps", new - 1, now - SINCE.load(Relaxed)); } } r
}
/// The number of a family's last update. The own profile (4) has ours in it.
unsafe extern "system" fn age(store: usize, kind: i32, id: *const u64, out: *mut u32) -> u8 {
    let real: unsafe extern "system" fn(usize, i32, *const u64, *mut u32) -> u8 = std::mem::transmute(AGE.load(Relaxed)); let r = real(store, kind, id, out); if kind == 4 && r != 0 && !STOP.load(Relaxed) { *out = (*out).wrapping_add(TURN.load(Relaxed).wrapping_mul(0x9e37_79b1)); } r
}
#[repr(C, align(16))] struct Room([u8; 0x200]);
unsafe extern "system" fn make(kind: i32, a: u64, b: u64, def: usize, inst: usize, out: usize) -> u8 {
    let real: unsafe extern "system" fn(i32, u64, u64, usize, usize, usize) -> u8 = std::mem::transmute(MAKE.load(Relaxed)); let w = SHOWN.load(Relaxed);
    if kind == 4 && w != 0 { let mut r = Room([0; 0x200]); if let Some(d) = item((w - 1) as u16, &mut r) { if real(kind, a, b, d, r.0.as_ptr() as usize, out) != 0 { if MADE[0].fetch_add(1, Relaxed) == 0 { l!("TRYON: the first figure with an item of ours, {}", w - 1); } return 1 } } if MADE[1].fetch_add(1, Relaxed) < 5 { l!("TRYON: no figure with {}", w - 1); } }
    real(kind, a, b, def, inst, out)
}
/// An item by its number alone, as the game makes one for a reward it shows: its definition, and an instance with nothing chosen on it.
unsafe fn item(c: u16, inst: &mut Room) -> Option<usize> {
    let b = GetModuleHandleW(std::ptr::null()) as usize; let f = |o: usize| b + o; if std::mem::transmute::<usize, unsafe extern "system" fn() -> u8>(f(0x576970))() == 0 { return None }
    let g = std::mem::transmute::<usize, unsafe extern "system" fn() -> usize>(f(0x5769b0))(); let mut two = Room([0; 0x200]); let two = two.0.as_mut_ptr() as *mut usize; std::mem::transmute::<usize, unsafe extern "system" fn(usize, *mut usize, u16) -> usize>(f(0x57a060))(g, two, c); let d = *two; if d == 0 || *two.add(1) == 0 { return None }
    let mut r = Room([0; 0x200]); let r = r.0.as_mut_ptr(); std::mem::transmute::<usize, unsafe extern "system" fn(*mut u8) -> usize>(f(0xbb3a80))(r); *(r.add(0x30) as *mut u16) = c; *r.add(0x3b) = 0;
    let to = inst.0.as_mut_ptr(); std::mem::transmute::<usize, unsafe extern "system" fn(*const u8, usize, *mut u8) -> usize>(f(0xbc8dc0))(r, 0, to); (*(to.add(0x24) as *const u16) == c).then_some(d)
}
// ---- the ship in orbit
/// What a ship is made of, as the game writes it down beside the player when it has a ship loaded.
type Parts = [u32; 10];
/// Who flies which ship, and while another one is loaded: that one, and since when.
static FLEET: Mutex<(u64, Vec<(u64, Parts, Option<(Parts, u64)>)>)> = Mutex::new((0, Vec::new())); static ANEW: AtomicBool = AtomicBool::new(false);
/// `ship` on the live link: every ship is put there again, changed or not.
pub fn ship() { ANEW.store(true, Relaxed); }
/// Where a handle of the game leads.
unsafe fn at(b: usize, h: u32) -> usize { let e = h as i32 >> 13; let i = (((e as u32 >> 18) | 0x3ff) & (e as u32 & 0xffff)) as usize; let t = *(*((b + 0x186d528) as *const *const usize)) + (i << 6); let p = (h & 0x1fff).wrapping_mul(*((t + 0x30) as *const u32)) as usize + *((t + 0x10) as *const usize); p - (*((t + 0x34) as *const i32) as i64 as usize & *((p + 8) as *const usize)) }
/// Runs with every step in orbit, where the game itself sends out ships whose look has come.
unsafe extern "system" fn queue(m: usize) {
    let real: unsafe extern "system" fn(usize) = std::mem::transmute(QUEUE.load(Relaxed)); real(m); let Ok(mut fleet) = FLEET.try_lock() else { return }; let now = kmd::frames(); let b = GetModuleHandleW(std::ptr::null()) as usize; let t = *((b + 0x15efd10) as *const usize); let Some(k) = place(b) else { return }; if t == 0 { return }
    let of: unsafe extern "system" fn(i32) -> usize = std::mem::transmute(b + 0x524130); let look: unsafe extern "system" fn(usize, *const u64) -> usize = std::mem::transmute(b + 0x64e650); let send: unsafe extern "system" fn(u64, u8) = std::mem::transmute(b + 0x4bd9f0); let loaded: unsafe extern "system" fn(usize, i32) -> u8 = std::mem::transmute(b + 0x522be0);
    let make: unsafe extern "system" fn(usize, usize, *mut u32) -> usize = std::mem::transmute(b + 0x90d8c0);      // from a look to the parts, as in exe+0x524580
    if now > fleet.0 + 10 { fleet.1.clear(); } fleet.0 = now; let fleet = &mut fleet.1;      // back from somewhere else: other ships, and what was under way is not any more
    let six: [(usize, u64); 6] = std::array::from_fn(|i| { let o = of(i as i32); (o, *(o as *const u64)) }); fleet.retain(|f| six.iter().any(|s| s.1 == f.0)); let all = ANEW.swap(false, Relaxed);
    for (i, (o, id)) in six.into_iter().enumerate() { if id == 0 { continue } let has = *((o + 0x1c + 0x2bc) as *const Parts); let there = loaded(o + 0x1c, 2) != 0;
        let Some(f) = fleet.iter_mut().find(|f| f.0 == id) else { if there { fleet.push((id, has, None)); } continue };
        match f.2 {
            None => { let l = look(t, &id); if l == 0 { continue } let mut p = Room([0; 0x200]); let p = p.0.as_mut_ptr() as *mut u32; make(l + 0x600 + 0x40 * k, l + 0x188 + 0x20 * k, p); let p = *(p as *const Parts); if p != f.1 || all { f.2 = Some((p, now)); send(id, 4); } }
            Some((p, from)) if there && has == p => { let r = away(b, i as i32); l!("SHIP: another one for player {i} is loaded after {} steps, the old one {}", now - from, if r { "goes" } else { "was not there" }); f.1 = p; f.2 = None; }
            Some((_, from)) => if now > from + 5 * pace::rate() as u64 { f.2 = None; } } }      // asked once more
}
/// Which of the 20 things worn is the ship.
unsafe fn place(b: usize) -> Option<usize> { if std::mem::transmute::<usize, unsafe extern "system" fn() -> u8>(b + 0x576970)() == 0 { return None } let g = std::mem::transmute::<usize, unsafe extern "system" fn() -> usize>(b + 0x5769b0)(); let mut two = [0usize; 2]; std::mem::transmute::<usize, unsafe extern "system" fn(usize, *mut usize) -> usize>(b + 0x579f30)(g, two.as_mut_ptr()); if two[0] == 0 { return None } let k = *((two[0] + 0x14) as *const u8) as usize; (k < 20).then_some(k) }
/// The ship at place `i` is taken away, with the same steps as when somebody has left (exe+0x5c99f4). false: there was none.
unsafe fn away(b: usize, i: i32) -> bool {
    let (mut all, mut one) = (Room([0; 0x200]), Room([0; 0x200])); let (all, one) = (all.0.as_mut_ptr(), one.0.as_mut_ptr()); if std::mem::transmute::<usize, unsafe extern "system" fn(*mut u8) -> u8>(b + 0x4bd2e0)(all) == 0 { return false }
    std::mem::transmute::<usize, unsafe extern "system" fn(*mut u8, *mut u8, i32) -> usize>(b + 0x5cb3c0)(one, all, i); let q = |o: usize| *(one.add(o) as *const usize); if q(0x18) as u32 == u32::MAX { return false }
    let see = [at(b, q(0x10) as u32), at(b, q(0x18) as u32) + q(0x20), q(0x18), q(0x20), q(0x28), 0]; let mut there = [u32::MAX; 4]; let r = std::mem::transmute::<usize, unsafe extern "system" fn(*const usize, *mut u32) -> *const u32>(b + 0x469130)(see.as_ptr(), there.as_mut_ptr()); if *r == u32::MAX { return false }
    std::mem::transmute::<usize, unsafe extern "system" fn(*mut u8)>(b + 0x4bd7b0)(one); true
}
/// The call at `at`, which has to lead to `old`, goes to `to`.
unsafe fn turn(b: usize, at: usize, old: usize, to: usize) -> bool {
    let a = b + at; if *(a as *const u8) != 0xe8 || (a as i64 + 5 + *((a + 1) as *const i32) as i64) as usize != b + old { l!("TRYON: unexpected code at {at:x}"); return false } let c = mouse::room(b); if c.is_null() { return false }
    let mut w = vec![0x48u8, 0xb8]; w.extend(to.to_le_bytes()); w.extend([0xff, 0xe0]); std::ptr::copy_nonoverlapping(w.as_ptr(), c as *mut u8, w.len()); mouse::fresh(c as usize, w.len()); let d = ((c as i64 - (a as i64 + 5)) as i32).to_le_bytes();
    let mut o = 0; VirtualProtect(a as P, 5, 0x40, &mut o); *((a + 1) as *mut [u8; 4]) = d; VirtualProtect(a as P, 5, o, &mut o); mouse::fresh(a, 5); true
}
pub unsafe fn install() {
    let b = GetModuleHandleW(std::ptr::null()) as usize; let no = |n: &str| env(n).as_deref() == Some("0");
    if !no("D1_TRYON") { AGE.store(b + 0x649ad0, Relaxed); let n = [(0xa63f8f, 0x649ad0, age as *const () as usize), (0xa65f04, 0x649ad0, age as *const () as usize)].iter().filter(|x| turn(b, x.0, x.1, x.2)).count();
        // all or none: with one question alone the figure would be made anew in every picture, and without the loader nothing would come
        STEP.store(b + 0x6b6750, Relaxed); if n == 2 && turn(b, 0x6b54f0, 0x6b6750, step as *const () as usize) { MAKE.store(b + 0x730e20, Relaxed); let k = [0xa66135, 0xa652ed].iter().filter(|x| turn(b, **x, 0x730e20, make as *const () as usize)).count(); l!("TRYON: {k} of 2 figures show what is looked at"); } else { STOP.store(true, Relaxed); } }
    if !no("D1_SHIP") { QUEUE.store(b + 0x5c9570, Relaxed); if turn(b, 0x5ca38a, 0x5c9570, queue as *const () as usize) { l!("SHIP: the one in orbit follows"); } }
}
/// Not everything could be turned: then nothing is added to the answer.
static STOP: AtomicBool = AtomicBool::new(false);
