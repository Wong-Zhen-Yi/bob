// Host build of Bob. The modeler, CLI and renderer come from the same .rt
// sources as the Rattle build. Keep the kernel visible as kernel:: in both.
#![allow(unused_parens, unused_imports, dead_code, unused_comparisons)]
extern crate self as kernel;
include!(concat!(env!("OUT_DIR"), "/kernel.rs"));
include!(concat!(env!("OUT_DIR"), "/main.rs"));

/// The system's allocator, counting the bytes in use for limits.rt.
struct Counted;

unsafe impl std::alloc::GlobalAlloc for Counted {
    unsafe fn alloc(&self, l: std::alloc::Layout) -> *mut u8 {
        limits::HEAP.fetch_add(l.size(), std::sync::atomic::Ordering::Relaxed);
        unsafe { std::alloc::System.alloc(l) }
    }
    unsafe fn dealloc(&self, p: *mut u8, l: std::alloc::Layout) {
        limits::HEAP.fetch_sub(l.size(), std::sync::atomic::Ordering::Relaxed);
        unsafe { std::alloc::System.dealloc(p, l) }
    }
    unsafe fn realloc(&self, p: *mut u8, l: std::alloc::Layout, n: usize) -> *mut u8 {
        limits::HEAP.fetch_add(n, std::sync::atomic::Ordering::Relaxed);
        limits::HEAP.fetch_sub(l.size(), std::sync::atomic::Ordering::Relaxed);
        unsafe { std::alloc::System.realloc(p, l, n) }
    }
}

#[global_allocator]
static ALLOCATOR: Counted = Counted;
