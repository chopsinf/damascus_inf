/// The number of this build: YY.MMDD.HHMM, by the clock of London, so that a later build has the higher number without anybody counting. The same sources built again keep it. D1_BUILD=NUMBER sets one.
fn number(secs: u64) -> String {
    let (days, s) = ((secs / 86400) as i64, secs % 86400); let z = days + 719_468; let era = z / 146_097; let doe = z - era * 146_097; let yoe = (doe - doe / 1460 + doe / 36524 - doe / 146_096) / 365; let doy = doe - (365 * yoe + yoe / 4 - yoe / 100); let mp = (5 * doy + 2) / 153;
    let (d, m) = (doy - (153 * mp + 2) / 5 + 1, if mp < 10 { mp + 3 } else { mp - 9 }); let y = yoe + era * 400 + (m <= 2) as i64; format!("{:02}.{m:02}{d:02}.{:02}{:02}", y % 100, s / 3600, s / 60 % 60)
}
/// FNV-1a, 64 bits, over name and content of each file in the order of their names; tools/build.py `marks` does the same.
fn marks(dir: &str, ends: &[&str]) -> String {
    let mut l: Vec<_> = std::fs::read_dir(dir).map(|r| r.flatten().map(|e| e.path()).filter(|p| p.extension().is_some_and(|e| ends.iter().any(|x| e == *x))).collect()).unwrap_or_default(); l.sort_by_key(|p| p.file_name().map(|n| n.to_os_string())); let mut h = 0xcbf2_9ce4_8422_2325u64;
    for p in l { let b = std::fs::read(&p).unwrap_or_default(); for x in p.file_name().unwrap().to_string_lossy().bytes().chain([0]).chain((b.len() as u64).to_le_bytes()).chain(b) { h = (h ^ x as u64).wrapping_mul(0x100_0000_01b3); } } format!("{h:016x}")
}
fn main() {
    let d = std::env::var("CARGO_MANIFEST_DIR").unwrap();
    // The C half is compiled by tools/build.py, not here. Objects from another state of the sources link without a word and break the shaders (1 Jan 2027), so their stamp has to say they are made from these.
    let g = format!("{d}/target/gcn"); let made = std::fs::read_to_string(format!("{g}/made-from.txt")).unwrap_or_default(); let mut made = made.lines(); println!("cargo:rerun-if-changed={d}/gcn"); println!("cargo:rerun-if-changed={g}/made-from.txt");
    if made.next() != Some(&marks(&format!("{d}/gcn"), &["c", "h"])) || made.next() != Some(&marks(&g, &["obj"])) { eprintln!("The objects in {g} are not made from shim/gcn as it is now. Run tools/build.py: it compiles them and then calls cargo itself; `tools/build.py objects` only compiles them."); std::process::exit(1) }
    for o in ["gcn", "gcn_translate", "spirv", "rect_gs"] { println!("cargo:rustc-link-arg={d}/target/gcn/{o}.obj"); println!("cargo:rerun-if-changed={d}/target/gcn/{o}.obj"); }
    for f in ["src", "build.rs", "Cargo.toml"] { println!("cargo:rerun-if-changed={d}/{f}"); } println!("cargo:rerun-if-env-changed=D1_BUILD"); println!("cargo:rustc-link-arg=/BREPRO");      // no time of day in the file: the same source and the same tools give the same bytes
    let n = std::env::var("D1_BUILD").ok().filter(|x| !x.is_empty() && x.chars().all(|c| c.is_ascii_digit() || c == '.')).unwrap_or_else(|| number(std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_or(0, |t| t.as_secs()))); println!("cargo:rustc-env=D1_BUILD={n}");
}
#[test] fn numbers() { assert_eq!(number(0), "70.0101.0000"); assert_eq!(number(951_782_399), "00.0228.2359"); assert_eq!(number(951_782_400), "00.0229.0000"); assert_eq!(number(1_798_381_800), "26.1227.1430"); }
