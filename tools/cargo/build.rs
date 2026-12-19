// Compile this revision of Bob with stock Rust. This is a source adapter
// specific to Bob, not a general Rattle compiler. The Bazel targets remain
// the way to check contracts. Generated Rust stays under Cargo's OUT_DIR.
use std::{env, fs, io, path::PathBuf};

fn translate(name: &str, source: &str) -> String {
    let mut code = String::new();
    for line in source.lines() {
        let trimmed = line.trim();
        if matches!(
            trimmed,
            "#![targets(\"x86_64-linux\")]" | "#[unconfined]" | "#[total]" | "#[derive(Drop)]"
        ) || (name == "kernel"
            && (trimmed.starts_with("ensures {") || trimmed.starts_with("ghost {")))
        {
            code.push('\n'); // Preserve source line numbers for diagnostics.
            continue;
        }
        // Rust drops fields implicitly and has no proof obligations for closures.
        let mut rust = line.replace("#[derive(Drop, ", "#[derive(");
        match name {
            "real" => {
                // Arithmetic on Rust floats already has IEEE NaN semantics.
                rust = rust
                    .replace("use std::num::MaybeNan;", "")
                    .replace("MaybeNan<f64>", "f64")
                    .replace("MaybeNan::new(x)", "x")
                    .replace("std::num::casts::FloatCast::cast(x)", "x as i64")
                    .replace("std::num::casts::FloatCast::cast(self.0)", "self.0 as _");
            }
            "render" => {
                rust = rust
                    .replace(" + Unconditional + Drop", "")
                    .replace(" + Unconditional", "")
                    .replace("hd.join()", "hd.join().expect(\"render worker panicked\")");
            }
            "cli" => rust = rust.replace("core::panicking::abort_at(", "abort_at("),
            _ => {}
        }
        code.push_str(&rust);
        code.push('\n');
    }
    if name == "cli" {
        code.push_str("fn abort_at(message: &str, _: &[u8]) -> ! { panic!(\"{}\", message) }\n");
    }
    code
}

fn main() -> io::Result<()> {
    let out = PathBuf::from(env::var_os("OUT_DIR").unwrap());
    println!("cargo:rerun-if-changed=kernel/src/lib.rt");
    println!("cargo:rerun-if-changed=src");
    let kernel = fs::read_to_string("kernel/src/lib.rt")?;
    fs::write(out.join("kernel.rs"), translate("kernel", &kernel))?;
    for file in fs::read_dir("src")? {
        let path = file?.path();
        if path.extension().is_some_and(|ext| ext == "rt") {
            let name = path.file_stem().unwrap().to_str().unwrap();
            let source = fs::read_to_string(&path)?;
            fs::write(out.join(format!("{name}.rs")), translate(name, &source))?;
        }
    }
    Ok(())
}
