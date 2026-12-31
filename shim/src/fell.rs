// SPDX-License-Identifier: GPL-2.0-or-later
//! The game went to an address where there is no code (exec 0x0: 25 Dec 2026 here, 31 Dec 2026 on a player's PC in the story mission Restoration). The backtrace ends there at once, so such a report told nothing. In the first of the two the
//! registers did: rcx lay in ntdll just behind a system call and r8 was rsp - 8. That is what Windows leaves behind when it comes back from one, so nobody had called 0: a waiting thread came back from its wait and found 0 as its return address.
//! These lines say which of the two it was and what is left of the stack. No raw values: a number stands for where it points to, so the lines may go into a player's report.
use super::*;
const NAMES: [&str; 16] = ["rax", "rcx", "rdx", "rbx", "rsp", "rbp", "rsi", "rdi", "r8", "r9", "r10", "r11", "r12", "r13", "r14", "r15"];
/// Where a value points to.
fn points(v: usize, sp: usize, low: usize, top: usize) -> String {
    if v < 0x10000 { return format!("{v:#x}") } if v >= low && v <= top { return if v >= sp { format!("stack+{:#x}", v - sp) } else { format!("stack-{:#x}", sp - v) } }
    let m = at(v); if m.contains('+') { m } else { "data".into() }
}
/// Is this the place just behind a call? Then a thread that has it on top of its stack was called away from there. `v` lies in a module.
unsafe fn behind_a_call(v: usize) -> bool {
    let mut m = [0usize; 6]; if VirtualQuery((v - 7) as P, m.as_mut_ptr() as P, 48) == 0 || m[4] as u32 != 0x1000 || (m[4] >> 32) as u32 & 0xf0 == 0 || v > m[0] + m[3] { return false }      // committed, and code
    let b = std::slice::from_raw_parts((v - 7) as *const u8, 7); b[2] == 0xe8 || (2..=7).any(|n| b[7 - n] == 0xff && b[8 - n] >> 3 & 7 == 2)
}
/// The registers of a fault, and for a jump to no place the way there and the stack. low, top: the ends of this thread's stack.
pub unsafe fn told(nowhere: bool, reg: &[usize; 16], low: usize, top: usize) -> Vec<String> {
    let sp = reg[4]; let p = |v: usize| points(v, sp, low, top); let mut o = vec![format!("  FELL registers:{}", NAMES.iter().zip(reg).filter(|x| *x.0 != "rsp").map(|(n, v)| format!(" {n}={}", p(*v))).collect::<String>())];
    if !nowhere { return o } if sp & 7 != 0 || sp < low + 8 || sp + 8 > top { o.push("  FELL way: the stack pointer is not in the stack".into()); return o }
    let word = |a: usize| *(a as *const usize); let first = word(sp); let came = p(reg[1]);
    o.push(if came.starts_with("ntdll.dll+") && reg[8].wrapping_add(8) == sp { format!("  FELL way: back from a system call at {came}, its return address was overwritten") }
        else if first >= 0x10000 && at(first).contains('+') { format!("  FELL way: {} {}", if behind_a_call(first) { "called from" } else { "unknown, on top of the stack lies" }, p(first)) } else { "  FELL way: unknown".into() });
    let n = (top - sp) / 8; let zero = (0..n).take_while(|i| word(sp + 8 * i) == 0).count(); let (mut s, mut k) = (format!("  FELL stack: {n} words to its end, {zero} of them 0 from here on, {} other than 0:", (0..n).filter(|i| word(sp + 8 * i) != 0).count()), 0);
    for i in 0..n.min(8192) { let v = word(sp + 8 * i); if v < 0x10000 || (low..=top).contains(&v) { continue } let m = at(v); if m.contains('+') { let _ = write!(s, " {:#x}={m}", 8 * i); k += 1; if k == 24 { break } } } o.push(s); o
}
#[cfg(test)] mod tests { use super::*; extern "system" { fn Sleep(ms: u32); }
    /// A stack made up here: wiped while its thread waited (the registers are those of 25 Dec 2026), called away from somewhere, and neither.
    #[test] fn a_wiped_stack_and_a_call_of_nothing_are_told_apart() { unsafe {
        let mut s = [0usize; 64]; let low = s.as_ptr() as usize; let top = low + 512; let sp = low + 128; let nt = GetProcAddress(GetModuleHandleW(w("ntdll.dll").as_ptr()), c"NtWaitForSingleObject".as_ptr()) as usize + 0x14;
        let mut r = [0usize; 16]; r[0] = 0x102; r[1] = nt; r[3] = 0x244; r[4] = sp; r[8] = sp - 8; r[5] = 0x10_11a7_a280; let o = told(true, &r, low, top);
        assert!(o[0].contains(" rax=0x102 rcx=ntdll.dll+0x") && o[0].contains(" rbx=0x244 rbp=data ") && o[0].contains(" r8=stack-0x8 "), "{}", o[0]); assert!(o[1].starts_with("  FELL way: back from a system call at ntdll.dll+0x"), "{}", o[1]); assert_eq!(o[2], "  FELL stack: 48 words to its end, 48 of them 0 from here on, 0 other than 0:");
        let f = Sleep as *const () as usize; r[8] = 5; s[16] = f; s[20] = f; let o = told(true, &r, low, std::hint::black_box(&s).as_ptr() as usize + 512); assert!(o[1].starts_with("  FELL way: ") && !o[1].contains("system call") && o[1].contains(&at(f)), "{}", o[1]); assert!(o[2].contains(&format!(" 0x20={}", at(f))), "{}", o[2]);
        s[16] = 0; let o = told(true, &r, low, std::hint::black_box(&s).as_ptr() as usize + 512); assert_eq!(o[1], "  FELL way: unknown"); assert_eq!(told(false, &r, low, top).len(), 1); r[4] = top + 64; assert_eq!(told(true, &r, low, top)[1], "  FELL way: the stack pointer is not in the stack");
    } }
}
