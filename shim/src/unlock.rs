// SPDX-License-Identifier: GPL-2.0-or-later
//! Many items may only be worn with an unlock of their own: each Iron Lord artifact, the exotic class items of the factions, most emblems and emotes. An item's definition holds its conditions as small formulas ({1, flag}, then operators);
//! the game looks each flag up at exe+0xFF5160 (state, flag) -> is it 2. The server can send no more than 50 flags, the items ask for 168: these are answered here. Left alone: the six that formulas want NOT set
//! (311, 832, 833, 3875, 3876, 3877), and those the game works out itself (class, kind of weapon: 2487 to 2531, 2544, 3228, 4997 to 5001). The list: logs/seq/conds.py, conds3.py.
use super::*;
extern "system" { fn FlushInstructionCache(p: P, at: P, n: usize) -> i32; fn GetCurrentProcess() -> P; }
const OPEN: [(u16, u16); 41] = [(678, 678), (830, 830), (2065, 2082), (2090, 2092), (2118, 2126), (2136, 2141), (2143, 2149), (2152, 2154), (2159, 2165), (2167, 2168), (2187, 2189), (2657, 2666), (3261, 3271), (3275, 3278), (3280, 3281), (4124, 4124), (4145, 4145), (4577, 4579), (5022, 5022), (5025, 5031), (5034, 5039), (5041, 5041),
    (5183, 5188), (5192, 5192), (5194, 5198), (5538, 5541), (5543, 5545), (5547, 5547), (5549, 5551), (5553, 5553), (5609, 5609), (5622, 5622), (5977, 5984), (6018, 6019), (6021, 6026), (6032, 6034), (6306, 6306), (6314, 6316), (6560, 6565), (6567, 6570), (6811, 6812)];
fn table() -> [u8; 1024] { let mut t = [0u8; 1024]; for (a, b) in OPEN { for i in a..=b { t[i as usize / 8] |= 1 << (i % 8); } } t }
/// The game's own function with one question more. Only rax is touched, as in the original. `far`: from the end of the instruction that reads the table to the table.
fn code(far: i32) -> Vec<u8> {
    let mut c = vec![0x0f, 0xb7, 0xc2, /* movzx eax, dx */ 0x3d, 0, 0x20, 0, 0, /* cmp eax, 2000h */ 0x73, 0x0f, /* jae no */ 0x80, 0x3c, 0x08, 0x02, /* cmp byte [rax+rcx], 2 */ 0x74, 0x0c, /* je yes */ 0x0f, 0xa3, 0x05]; c.extend(far.to_le_bytes()); /* bt [table], eax */
    c.extend([0x72, 0x03, /* jc yes */ 0x32, 0xc0, 0xc3, /* no: al = 0 */ 0xb0, 0x01, 0xc3]); /* yes: al = 1 */ c
}
pub unsafe fn install() {
    if env("D1_LOCKED").is_some() { return } let base = GetModuleHandleW(std::ptr::null()) as usize; let at = base + 0xff5160;
    if *(at as *const [u8; 24]) != [0x48, 0x0f, 0xbf, 0xc2, 0x48, 0x3d, 0, 0x20, 0, 0, 0x73, 0x09, 0x80, 0x3c, 0x08, 0x02, 0x75, 0x03, 0xb0, 0x01, 0xc3, 0x32, 0xc0, 0xc3] { return l!("UNLOCK: unexpected code at the flag lookup") }
    let Some(p) = pace::near(base) else { return }; let p = p as usize; let t = table(); std::ptr::copy_nonoverlapping(t.as_ptr(), (p + 0x100) as *mut u8, t.len()); let c = code(0x100 - 23); std::ptr::copy_nonoverlapping(c.as_ptr(), p as *mut u8, c.len());
    let mut j = [0xccu8; 24]; j[0] = 0xe9; j[1..5].copy_from_slice(&((p as i64 - (at as i64 + 5)) as i32).to_le_bytes()); let mut o = 0; VirtualProtect(at as P, 24, 0x40, &mut o); std::ptr::copy_nonoverlapping(j.as_ptr(), at as *mut u8, 24); VirtualProtect(at as P, 24, o, &mut o); FlushInstructionCache(GetCurrentProcess(), at as P, 24);
    l!("UNLOCK {} flags of items count as set", t.iter().map(|b| b.count_ones()).sum::<u32>());
}
#[cfg(test)] #[test] fn the_lookup_answers_as_the_game_did_and_for_items() { unsafe {
    let p = VirtualAlloc(std::ptr::null_mut(), 0x1000, 0x3000, 0x40) as usize; let t = table(); std::ptr::copy_nonoverlapping(t.as_ptr(), (p + 0x100) as *mut u8, 1024); let c = code(0x100 - 23); std::ptr::copy_nonoverlapping(c.as_ptr(), p as *mut u8, c.len());
    let f: extern "system" fn(*const u8, u16) -> bool = std::mem::transmute(p); let mut s = vec![0u8; 0x2000]; s[7] = 2; s[8] = 1;
    assert!(f(s.as_ptr(), 7) && !f(s.as_ptr(), 8) && !f(s.as_ptr(), 9)); assert!(f(s.as_ptr(), 5984) && f(s.as_ptr(), 2188) && f(s.as_ptr(), 678)); assert!(!f(s.as_ptr(), 3876) && !f(s.as_ptr(), 311) && !f(s.as_ptr(), 0x2000) && !f(s.as_ptr(), 0xffff)); assert_eq!(t.iter().map(|b| b.count_ones()).sum::<u32>(), 168);
} }
