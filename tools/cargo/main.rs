// Host build of Bob. The modeler, CLI and renderer come from the same .rt
// sources as the Rattle build. Keep the kernel visible as kernel:: in both.
#![allow(unused_parens, unused_imports, dead_code, unused_comparisons)]
extern crate self as kernel;
include!(concat!(env!("OUT_DIR"), "/kernel.rs"));
include!(concat!(env!("OUT_DIR"), "/main.rs"));
