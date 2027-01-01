// SPDX-License-Identifier: GPL-2.0-or-later
//! Everything the graphics driver has made for us, so that after a lost card ALL of it can be given back: device and instance too. Until 1 Jan 2027 they stayed, and each failed attempt left one more instance behind; on a GTX 1060 no new start
//! ever worked (12 attempts in 6 s: ERROR_INITIALIZATION_FAILED). Objects are made in thirty places, so nobody lists them by hand: the driver's own functions are taken from here, and they write down what they make and give back.
use ash::vk; use std::{collections::BTreeSet, ffi::{c_char, c_void, CStr}, sync::{atomic::{AtomicUsize, Ordering::Relaxed}, Mutex}};
/// How it is made and how it is given back, in the order in which it has to go: whatever uses something before what it uses. `vkCreateGraphicsPipelines` and its sister make several at once.
const KINDS: [(&CStr, &CStr); 17] = [(c"vkCreateSwapchainKHR", c"vkDestroySwapchainKHR"), (c"vkCreateGraphicsPipelines", c"vkDestroyPipeline"), (c"vkCreateComputePipelines", c"vkDestroyPipeline"), (c"vkCreateShaderModule", c"vkDestroyShaderModule"), (c"vkCreatePipelineCache", c"vkDestroyPipelineCache"), (c"vkCreatePipelineLayout", c"vkDestroyPipelineLayout"),
    (c"vkCreateDescriptorPool", c"vkDestroyDescriptorPool"), (c"vkCreateDescriptorSetLayout", c"vkDestroyDescriptorSetLayout"), (c"vkCreateSampler", c"vkDestroySampler"), (c"vkCreateQueryPool", c"vkDestroyQueryPool"), (c"vkCreateCommandPool", c"vkDestroyCommandPool"), (c"vkCreateFence", c"vkDestroyFence"), (c"vkCreateSemaphore", c"vkDestroySemaphore"),
    (c"vkCreateImageView", c"vkDestroyImageView"), (c"vkCreateImage", c"vkDestroyImage"), (c"vkCreateBuffer", c"vkDestroyBuffer"), (c"vkAllocateMemory", c"vkFreeMemory")];
const N: usize = KINDS.len(); const PIPES: [usize; 2] = [1, 2];
static MADE: [AtomicUsize; N] = [const { AtomicUsize::new(0) }; N]; static GONE: [AtomicUsize; N] = [const { AtomicUsize::new(0) }; N]; static LIVE: [Mutex<BTreeSet<u64>>; N] = [const { Mutex::new(BTreeSet::new()) }; N];
/// The driver's own ways to its functions, and what stands at the moment: library, instance, device, window surface.
static WAYS: [AtomicUsize; 2] = [const { AtomicUsize::new(0) }; 2]; static NOW: Mutex<[u64; 4]> = Mutex::new([0; 4]);
type Make = unsafe extern "system" fn(u64, *const c_void, *const c_void, *mut u64) -> i32; type Many = unsafe extern "system" fn(u64, u64, u32, *const c_void, *const c_void, *mut u64) -> i32; type Gone = unsafe extern "system" fn(u64, u64, *const c_void);
unsafe extern "system" fn make<const K: usize>(d: u64, i: *const c_void, a: *const c_void, o: *mut u64) -> i32 { let f: Make = std::mem::transmute(MADE[K].load(Relaxed)); let r = f(d, i, a, o); if r >= 0 { LIVE[K].lock().unwrap().insert(*o); } r }
unsafe extern "system" fn many<const K: usize>(d: u64, c: u64, n: u32, i: *const c_void, a: *const c_void, o: *mut u64) -> i32 { let f: Many = std::mem::transmute(MADE[K].load(Relaxed)); let r = f(d, c, n, i, a, o); if r >= 0 { let mut l = LIVE[K].lock().unwrap(); for k in 0..n as usize { let h = *o.add(k); if h != 0 { l.insert(h); } } } r }
// written down as gone BEFORE the driver is told: it may give the same number to somebody else at once
unsafe extern "system" fn gone<const K: usize>(d: u64, h: u64, a: *const c_void) { if h == 0 { return } for k in if PIPES.contains(&K) { PIPES } else { [K; 2] } { LIVE[k].lock().unwrap().remove(&h); } let f: Gone = std::mem::transmute(GONE[K].load(Relaxed)); f(d, h, a) }
macro_rules! each { ($f:ident: $($k:literal)*) => { [$($f::<$k> as *const () as usize),*] } }
fn ours() -> ([usize; N], [usize; N]) { let mut m = each!(make: 0 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16); m[1] = many::<1> as *const () as usize; m[2] = many::<2> as *const () as usize; (m, each!(gone: 0 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16)) }
type Ask = unsafe extern "system" fn(u64, *const c_char) -> usize;
unsafe extern "system" fn of_device(d: u64, n: *const c_char) -> usize {
    let f: Ask = std::mem::transmute(WAYS[1].load(Relaxed)); let p = f(d, n); if p == 0 { return 0 } let (m, g) = ours(); let s = CStr::from_ptr(n);
    if let Some(k) = KINDS.iter().position(|x| x.0 == s) { MADE[k].store(p, Relaxed); return m[k] } let mut o = 0; for k in 0..N { if KINDS[k].1 == s { GONE[k].store(p, Relaxed); if o == 0 { o = g[k]; } } } if o != 0 { o } else { p }
}
unsafe extern "system" fn of_instance(i: u64, n: *const c_char) -> usize { let f: Ask = std::mem::transmute(WAYS[0].load(Relaxed)); let p = f(i, n); if p != 0 && CStr::from_ptr(n) == c"vkGetDeviceProcAddr" { WAYS[1].store(p, Relaxed); return of_device as *const () as usize } p }
/// The way in, for ash: `library` is given back with the rest.
pub unsafe fn entry(library: usize, get: usize) -> ash::Entry { WAYS[0].store(get, Relaxed); NOW.lock().unwrap()[0] = library as u64; ash::Entry::from_static_fn(ash::StaticFn { get_instance_proc_addr: std::mem::transmute::<*const (), vk::PFN_vkGetInstanceProcAddr>(of_instance as *const ()) }) }
pub fn instance(i: &ash::Instance) { use vk::Handle; NOW.lock().unwrap()[1] = i.handle().as_raw(); }
pub fn device(d: &ash::Device) { use vk::Handle; NOW.lock().unwrap()[2] = d.handle().as_raw(); }
pub fn surface(s: vk::SurfaceKHR) { use vk::Handle; NOW.lock().unwrap()[3] = s.as_raw(); }
/// How many of each there are now, for the log.
pub fn count() -> String { (0..N).filter_map(|k| { let n = LIVE[k].lock().unwrap().len(); (n > 0).then(|| format!("{n} {}", KINDS[k].0.to_str().unwrap_or("").trim_start_matches("vkCreate").trim_start_matches("vkAllocate"))) }).collect::<Vec<_>>().join(", ") }
unsafe fn whole(way: usize, h: u64, n: &CStr) -> usize { let f: Ask = std::mem::transmute(WAYS[way].load(Relaxed)); f(h, n.as_ptr()) }
/// All the device has made, and the device.
pub unsafe fn close_device() {
    let d = std::mem::take(&mut NOW.lock().unwrap()[2]); if d == 0 { return } for k in 0..N { let v = std::mem::take(&mut *LIVE[k].lock().unwrap()); let f = GONE[k].load(Relaxed); if f != 0 { let f: Gone = std::mem::transmute(f); for h in v { f(d, h, std::ptr::null()); } } }
    let f = whole(1, d, c"vkDestroyDevice"); if f != 0 { let f: unsafe extern "system" fn(u64, *const c_void) = std::mem::transmute(f); f(d, std::ptr::null()); }
}
/// Gives everything back. Nobody may be using any of it any more.
pub unsafe fn close() {
    close_device(); let [l, i, _, s] = std::mem::take(&mut *NOW.lock().unwrap());
    if i != 0 { if s != 0 { let f = whole(0, i, c"vkDestroySurfaceKHR"); if f != 0 { let f: Gone = std::mem::transmute(f); f(i, s, std::ptr::null()); } } let f = whole(0, i, c"vkDestroyInstance"); if f != 0 { let f: unsafe extern "system" fn(u64, *const c_void) = std::mem::transmute(f); f(i, std::ptr::null()); } }
    // The last one out: then the driver's own library goes as well, and the next start begins with a fresh one.
    #[cfg(not(test))] if l != 0 { extern "system" { fn FreeLibrary(m: *mut c_void) -> i32; } FreeLibrary(l as *mut c_void); } #[cfg(test)] let _ = l;
}
#[cfg(test)] mod tests { use super::*;
    static SAID: Mutex<Vec<String>> = Mutex::new(vec![]); static NEXT: AtomicUsize = AtomicUsize::new(1); fn say(s: String) { SAID.lock().unwrap().push(s); }
    unsafe extern "system" fn one(_: u64, _: *const c_void, _: *const c_void, o: *mut u64) -> i32 { *o = NEXT.fetch_add(1, Relaxed) as u64; 0 } unsafe extern "system" fn fails(_: u64, _: *const c_void, _: *const c_void, _: *mut u64) -> i32 { -3 }
    unsafe extern "system" fn two(_: u64, _: u64, n: u32, _: *const c_void, _: *const c_void, o: *mut u64) -> i32 { for k in 0..n as usize { *o.add(k) = NEXT.fetch_add(1, Relaxed) as u64; } 0 }
    unsafe extern "system" fn view(_: u64, h: u64, _: *const c_void) { say(format!("view {h}")); } unsafe extern "system" fn image(_: u64, h: u64, _: *const c_void) { say(format!("image {h}")); } unsafe extern "system" fn memory(_: u64, h: u64, _: *const c_void) { say(format!("memory {h}")); } unsafe extern "system" fn pipe(_: u64, h: u64, _: *const c_void) { say(format!("pipe {h}")); }
    unsafe extern "system" fn dev(d: u64, _: *const c_void) { say(format!("device {d}")); } unsafe extern "system" fn inst(i: u64, _: *const c_void) { say(format!("instance {i}")); } unsafe extern "system" fn surf(_: u64, h: u64, _: *const c_void) { say(format!("surface {h}")); } unsafe extern "system" fn other() {}
    unsafe extern "system" fn find(_: u64, n: *const c_char) -> usize { (match CStr::from_ptr(n).to_str().unwrap() { "vkGetDeviceProcAddr" => find as *const (), "vkCreateGraphicsPipelines" => two as *const (), "vkDestroyPipeline" => pipe as *const (), "vkCreateSampler" => fails as *const (), "vkDestroyImageView" => view as *const (), "vkDestroyImage" => image as *const (), "vkFreeMemory" => memory as *const (), "vkDestroyDevice" => dev as *const (), "vkDestroyInstance" => inst as *const (), "vkDestroySurfaceKHR" => surf as *const (), "vkNone" => return 0, s if s.starts_with("vkCreate") || s == "vkAllocateMemory" => one as *const (), _ => other as *const () }) as usize }
    #[test] fn everything_goes_and_in_the_right_order() { unsafe {
        WAYS[0].store(find as *const () as usize, Relaxed); assert_eq!(of_instance(1, c"vkGetDeviceProcAddr".as_ptr()), of_device as *const () as usize); assert_eq!(of_device(1, c"vkNone".as_ptr()), 0); assert_eq!(of_device(1, c"vkQueueSubmit".as_ptr()), other as *const () as usize, "the rest is the driver's own");
        let ask = |n: &CStr| of_device(1, n.as_ptr()); let mk = |n: &CStr| { let f: Make = std::mem::transmute(ask(n)); let mut o = 0; f(1, std::ptr::null(), std::ptr::null(), &mut o); o }; for n in [c"vkDestroyImageView", c"vkDestroyImage", c"vkFreeMemory"] { ask(n); } let back: Gone = std::mem::transmute(ask(c"vkDestroyPipeline"));
        let (m, i, v) = (mk(c"vkAllocateMemory"), mk(c"vkCreateImage"), mk(c"vkCreateImageView")); let gone_already = mk(c"vkCreateImage"); let f: Gone = std::mem::transmute(ask(c"vkDestroyImage")); f(1, gone_already, std::ptr::null()); f(1, 0, std::ptr::null()); assert_eq!(mk(c"vkCreateSampler"), 0); let p: Many = std::mem::transmute(ask(c"vkCreateGraphicsPipelines")); let mut o = [0u64; 2]; p(1, 0, 2, std::ptr::null(), std::ptr::null(), o.as_mut_ptr()); back(1, o[0], std::ptr::null());
        assert_eq!(count(), "1 GraphicsPipelines, 1 ImageView, 1 Image, 1 Memory"); SAID.lock().unwrap().clear(); *NOW.lock().unwrap() = [0, 77, 88, 99]; close();
        assert_eq!(*SAID.lock().unwrap(), [format!("pipe {}", o[1]), format!("view {v}"), format!("image {i}"), format!("memory {m}"), "device 88".into(), "surface 99".into(), "instance 77".into()]); assert_eq!(count(), ""); SAID.lock().unwrap().clear(); close(); assert!(SAID.lock().unwrap().is_empty(), "twice does nothing");
    } }
}
