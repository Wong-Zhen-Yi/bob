---
name: bob
description: Build, check, render or animate procedural 3D parts and scenes in Bob. Use for Bob-Pipe scripts, solid modeling, hard-surface props, and named GLB assemblies for Three.js, Blender or game engines.
---

# Bob for Codex

Run `bob spec` for this binary's exact syntax. This fork lists `bob codex` there. With an upstream binary use `bob eval --json --scene` and inspect the checks yourself. If Bob is missing and you are in the fork, `cargo build --release --locked --offline` produces `target/release/bob`.

## Model and check

Keep the editable `.pipe` script beside the project's other source assets. Work in a fresh output directory while iterating. A minimal assembly looks like this.

```text
_plate = box(0.12, 0.08, 0.012) | bevel(vertical, 0.008, segs=5)
plate = _plate | cut(cyl(0.012, 0.02, segs=40)) | mat("brushed_steel")
pin = cyl(0.011, 0.04, segs=40) | mat("brass")
```

- Script axes are Z up, distances default to metres and angles are degrees. Prefix cutters and intermediates with `_` so they stay out of the scene. Give parts that move independently stable, distinct names.
- Run `bob codex --solid assembly.pipe` first. It prints **one JSON object**. Check the exit status, `ok` and `parts`. On failure use `error` to locate the bad part or line. Stdin works with `-`.
- `--solid` asks for one closed shell with positive volume per named part. Omit it for deliberate multi-shell parts. Check `bbox_min`, `bbox_max`, `tris`, `components`, `boundary_edges` and `non_manifold_edges` against the design. Watertight pieces can still intersect each other. Check intended gaps in the assembled pose and at travel limits.
- Read `log` after a bevel. A line such as `bevel: 1 of 198 edges left sharp` means that cutting those edges would have opened the solid. A slightly different `w` usually rounds them too.
- Write numbers that are meant to be equal with all their digits (10 or more). Bob joins faces that miss each other by a few millionths of the part's size and says so in `log`; `NOT CLOSED near (x, y, z)` in `log` gives the place that needs exact numbers or a real gap.
- A part that takes over 120 seconds, or the program over 3072 MB, stops with the part's name in `error`. Fix that part first; `--part-seconds` and `--part-memory` change the limits.
- `loft([[(x,y),...],...], z=[...])` makes a solid through outlines with equally many points, `hull(a, b, ...)` the smallest convex solid around parts.
- For booleans, make through-cutters extend beyond the surface. A union that touches only on an edge can leave non-manifold geometry. Review the profiles from the side before raising tessellation.

## Export and review

```sh
bob codex --solid --out assembly.glb --render review.png --size 640x360 --spp 12 assembly.pipe
```

Open the render and check silhouette, seams, scale and materials. The JSON `written` array lists the outputs. Reopen the mesh in its target runtime or use a glTF validator for delivery. GLB uses Y up. Node coordinates are baked, so choose pivots when assembling moving parts. The material's base PBR values travel to glTF. Bob's procedural shading runs in its renderer.

For only the last assigned part, use `bob eval --json --out part.glb scene.pipe`. Use OBJ or STL for geometry-only interchange. For lighting, animation, HDR textures and quick previews see [rendering notes](references/rendering.md).

## Editable Blender scenes

For an editable scene, use the Blender importer in this checkout. It reconstructs procedural materials and reads lighting and world settings from the adjacent source script. From the checkout root, run the command below with absolute paths. Open the resulting file and check the part names, transforms and materials. Blender approximates some Bob shaders.

```sh
blender -b --factory-startup --python-exit-code 1 -P tools/blender/bob_import.py -- \
  /path/to/assembly.pipe --bob "$(command -v bob)" --no-ground --save /path/to/assembly.blend
```

Choose a fresh destination. The importer refuses an existing file and prints a JSON line with the saved path and mesh names. For an assembly with a floor omit `--no-ground`. To reuse a checked GLB, supply its path in place of the script. Keep the matching script next to it to retain scene hints.
