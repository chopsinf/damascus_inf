// SPDX-License-Identifier: GPL-2.0-or-later
//! What every pipeline was made from (the game's program, its inputs, the state), kept in the user folder as recipes.bin. From such a file the pipelines can be made with nobody playing, by another card's driver and
//! after changes to the translator too. A record is: length in words, sum of the content, kind (1 program, 2 pipeline), content.
//! These files hold the game's own programs: they stay on the user's PCs, never in a kit for others.
use super::*; use std::{collections::{HashMap, HashSet}, io::Write, sync::{Arc, Mutex}}; use crate::vk::PipeKey;
pub fn sum(w: &[u32]) -> u64 { w.iter().fold(0xcbf2_9ce4_8422_2325u64, |h, x| (h ^ *x as u64).wrapping_mul(0x9E37_79B9_7F4A_7C15).rotate_left(23)) }
/// What the translator asked about descriptors and was told. The user registers come first: desc_cb reads them there.
#[repr(C)] pub struct Asked { pub user: [u32; 16], pub log: Vec<[u32; 15]> }
#[derive(Default)] struct Book { file: Option<std::fs::File>, have: HashSet<u64>, of: HashMap<u64, u64> }
static BOOK: Mutex<Option<Book>> = Mutex::new(None);
fn folder() -> String { env("D1_USER").unwrap_or(".".into()) }
/// The records of a file; it ends at the first one that is cut short or damaged. Also: how many bytes were good.
fn read(b: &[u8]) -> (Vec<(u64, u32, Vec<u32>)>, usize) {
    let w = |i: usize| b.get(i..i + 4).map(|x| u32::from_le_bytes(x.try_into().unwrap())); let (mut o, mut i) = (vec![], 0);
    loop { let (Some(n), Some(a), Some(c), Some(k)) = (w(i), w(i + 4), w(i + 8), w(i + 12)) else { break }; let Some(d) = b.get(i + 16..i + 16 + n as usize * 4) else { break }; let v: Vec<u32> = d.chunks_exact(4).map(|x| u32::from_le_bytes(x.try_into().unwrap())).collect();
        let id = a as u64 | (c as u64) << 32; if sum(&v) != id { break } i += 16 + v.len() * 4; o.push((id, k, v)); } (o, i)
}
fn put(b: &mut Book, kind: u32, v: &[u32]) -> u64 {
    let id = sum(v); if !b.have.insert(id) { return id } let mut o = Vec::with_capacity(16 + v.len() * 4); for x in [v.len() as u32, id as u32, (id >> 32) as u32, kind].iter().chain(v) { o.extend(x.to_le_bytes()); }
    if let Some(f) = &mut b.file { if let Err(e) = f.write_all(&o) { l!("RECIPES not kept: {e}"); b.file = None; } } id
}
fn book<T>(f: impl FnOnce(&mut Book) -> T) -> T {
    let mut l = BOOK.lock().unwrap(); f(l.get_or_insert_with(|| { let p = format!("{}\\recipes.bin", folder()); let old = std::fs::read(&p).unwrap_or_default(); let (r, good) = read(&old);
        let file = std::fs::OpenOptions::new().create(true).append(true).open(&p).ok(); if good < old.len() { if let Some(f) = &file { let _ = f.set_len(good as u64); } } l!("RECIPES {} from before", r.len()); Book { file, have: r.iter().map(|x| x.0).collect(), of: HashMap::new() } }))
}
/// A program was translated into this module.
pub unsafe fn program(module: u64, i: &gcn::In, asked: &[[u32; 15]]) {
    let mut v = vec![i.stage as u32, i.ena, i.addr, i.col_format, i.col_max, i.no_kill as u32, i.code_dwords as u32, i.fetch_dwords as u32, asked.len() as u32]; v.extend(i.cntl); v.extend(std::slice::from_raw_parts(i.code, i.code_dwords)); if i.fetch_dwords > 0 { v.extend(std::slice::from_raw_parts(i.fetch, i.fetch_dwords)); } for a in asked { v.extend(a); }
    book(|b| { let id = put(b, 1, &v); b.of.insert(module, id); });
}
/// A pipeline is wanted for the first time.
pub fn pipeline(k: &PipeKey) {
    book(|b| { let Some(&vs) = b.of.get(&k.vs) else { return }; let ps = if k.ps == 0 { 0 } else { let Some(&p) = b.of.get(&k.ps) else { return }; p }; let mut v = vec![vs as u32, (vs >> 32) as u32, ps as u32, (ps >> 32) as u32, k.rect, k.depth as u32, k.mask, k.topo as u32, k.cull]; v.extend(k.fmt.map(|x| x as u32)); v.extend(k.blend); put(b, 2, &v); });
}
/// What has been made from recipes so far, by content. With D1_BAKE every program the game brings is looked up here: that says whether a recipe gives the very same program.
static MADE: Mutex<(Option<HashSet<u64>>, usize, usize)> = Mutex::new((None, 0, 0));
pub fn check(w: &[u32]) { let mut l = MADE.lock().unwrap(); let Some(h) = &l.0 else { return }; if h.contains(&sum(w)) { l.1 += 1 } else { l.2 += 1 } if (l.1 + l.2) % 50 == 0 { l!("BAKED: of {} programs the game brought, {} were there already", l.1 + l.2, l.1); } }
/// Recipes from elsewhere lie in the user folder (recipes-NAME.bin): then they are worked through at every start; what the driver has already takes no time.
pub fn brought() -> bool { std::fs::read_dir(folder()).is_ok_and(|d| d.flatten().any(|f| { let n = f.file_name().to_string_lossy().into_owned(); n.starts_with("recipes-") && n.ends_with(".bin") })) }
pub struct Job { pub key: PipeKey, pub vs: Arc<Vec<u32>>, pub ps: Option<Arc<Vec<u32>>> }
/// Everything known: this copy's own recipes and any other recipes*.bin in the user folder.
pub fn jobs() -> Vec<Job> {
    let (mut code, mut pipes, mut seen) = (HashMap::new(), vec![], HashSet::new());
    let Ok(d) = std::fs::read_dir(folder()) else { return vec![] }; for f in d.flatten() { let n = f.file_name().to_string_lossy().into_owned(); if !n.starts_with("recipes") || !n.ends_with(".bin") { continue } for (id, k, v) in read(&std::fs::read(f.path()).unwrap_or_default()).0 { if !seen.insert(id) { continue } if k == 1 { code.insert(id, Arc::new(v)); } else if k == 2 && v.len() == 25 { pipes.push(v); } } }
    pipes.into_iter().filter_map(|v| { let id = |i: usize| v[i] as u64 | (v[i + 1] as u64) << 32; let vs = code.get(&id(0))?.clone(); let ps = if id(2) == 0 { None } else { Some(code.get(&id(2))?.clone()) };
        Some(Job { key: PipeKey { vs: 0, ps: 0, rect: v[4], depth: v[5] as i32, mask: v[6], topo: v[7] as i32, cull: v[8], fmt: std::array::from_fn(|i| v[9 + i] as i32), blend: std::array::from_fn(|i| v[17 + i]) }, vs, ps }) }).collect()
}
/// Every program in those files, the one met last at the end (ready.rs).
pub fn programs() -> Vec<Vec<u32>> { let Ok(d) = std::fs::read_dir(folder()) else { return vec![] }; let mut l: Vec<_> = d.flatten().map(|f| f.file_name().to_string_lossy().into_owned()).filter(|n| n.starts_with("recipes") && n.ends_with(".bin")).collect(); l.sort_by_key(|n| n == "recipes.bin"); l.iter().flat_map(|n| read(&std::fs::read(format!("{}\\{n}", folder())).unwrap_or_default()).0).filter(|r| r.1 == 1).map(|r| r.2).collect() }
pub unsafe extern "C" fn told(c: *mut c_void, r: *const gcn::Ref, n: i32, o: *mut u32) -> i32 {
    let log = &*(c as *const Vec<[u32; 15]>); let q = words(&*r, n); let Some(a) = log.iter().find(|a| a[..6] == q) else { return -1 }; if a[6] != 0 { return -1 } std::ptr::copy_nonoverlapping(a[7..].as_ptr(), o, (n as usize).min(8)); 0
}
pub fn words(r: &gcn::Ref, n: i32) -> [u32; 6] { [r.user as u32, r.nlevels as u32, r.offs[0], r.offs[1], r.offs[2], n as u32] }
/// The module of a recipe, translated anew.
pub unsafe fn module(dev: &ash::Device, v: &[u32], linear: bool) -> Option<ash::vk::ShaderModule> {
    let (n, f, a) = (v[6] as usize, v[7] as usize, v[8] as usize); if v.len() != 41 + n + f + a * 15 { return None } let ps = v[0] != 0; let mut log: Vec<[u32; 15]> = v[41 + n + f..].chunks_exact(15).map(|x| x.try_into().unwrap()).collect(); let code = &v[41..];
    let i = gcn::In { stage: v[0] as i32, code: code.as_ptr(), code_dwords: n, fetch: if f > 0 { code[n..].as_ptr() } else { std::ptr::null() }, fetch_dwords: f, ena: v[1], addr: v[2], cntl: v[9..41].try_into().unwrap(), desc: Some(told), ctx: &mut log as *mut _ as *mut c_void, image_base: if ps { 16 } else { 0 }, sampler_base: if ps { 48 } else { 32 }, flatten: 1, col_format: v[3], col_max: v[4], no_kill: v[5] as i32, ubo: gcn::ubo(), linear: gcn::linear(linear) };
    let mut o: Box<gcn::Out> = Box::new(std::mem::zeroed()); let r = gcn::gcn_translate(&i, &mut *o); let m = if r == 0 && !o.spirv.is_null() && o.unsupported == 0 { MADE.lock().unwrap().0.get_or_insert_with(HashSet::new).insert(sum(std::slice::from_raw_parts(o.spirv, o.words))); dev.create_shader_module(&ash::vk::ShaderModuleCreateInfo::default().code(std::slice::from_raw_parts(o.spirv, o.words)), None).ok() } else { None }; gcn::gcn_translate_free(&mut *o); m
}
