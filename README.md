# Bob for Codex

Build procedural 3D parts with a local command, inspect their geometry as JSON and export a named assembly for Blender or Three.js. This fork of [Bndrwe/bob](https://github.com/Bndrwe/bob) adds [a Codex skill](skills/bob/SKILL.md), the `bob codex` command and an offline Cargo build.

## Get started

With Git, Bash and a current stable Rust toolchain on x86-64 Linux, run these commands.

```sh
git clone https://github.com/Wong-Zhen-Yi/bob.git
cd bob
./tools/install-codex.sh
bob spec
```

The installer links the local build into `~/.local/bin` and the skill into `${CODEX_HOME:-~/.codex}/skills` and `~/.agents/skills`. It leaves existing installations alone. Keep the checkout in place and put `~/.local/bin` on your PATH. You can set `BOB_BIN_DIR` for a different location.

Start a fresh Codex session and try **$bob** with a request like this.

> Use $bob to make a 12 cm brushed steel mounting plate with a removable brass pin. Check both solids and export a GLB and a preview.

You can also run the command directly.

```sh
bob codex --solid --out assembly.glb --render review.png --size 640x360 --spp 12 - <<'PIPE'
_blank = box(0.12, 0.08, 0.012) | bevel(vertical, 0.008, segs=5)
plate = _blank | cut(cyl(0.012, 0.02, segs=40)) | mat("brushed_steel")
pin = cyl(0.011, 0.04, segs=40) | mat("brass")
PIPE
```

`bob codex` exports every named part. Prefix intermediates with `_` to keep them private. The command writes a single JSON record with `ok`, part statistics and output paths. Argument, script and file errors return a nonzero status and an `error` field. Add `--solid` to check for one watertight shell with finite positive volume per named part before mesh export and on each rendered frame. Check contact and clearance between parts separately. Multi-frame renders may leave earlier frames if a later frame fails.

Each named part may take 120 seconds and the program 3072 MB of memory. Past that `bob` stops with the part's name (`"stopped": true` in the JSON). `--part-seconds N` and `--part-memory MB` change the limits; 0 turns one off.

Numbers that are meant to be equal need all their digits. Faces or corners that miss each other by a few millionths of the part's size are taken as touching when the cut would otherwise be open or full of slivers, and `log` says so. If a part still comes out open, `log` gives the place and the distance between the faces there.

### Save editable scenes

With Blender installed, the [importer](tools/blender/README.md) can write a new scene from a script or an exported GLB. It preserves named parts and rebuilds editable shader nodes. Run this from the checkout with a new destination path.

```sh
blender -b --factory-startup --python-exit-code 1 -P tools/blender/bob_import.py -- \
  /path/to/assembly.pipe --bob "$(command -v bob)" --no-ground --save /path/to/assembly.blend
```

### Build and test without installing

```sh
cargo build --release --locked --offline
python3 -m unittest discover -s bench -p 'test_*.py'
```

Cargo compiles the same modeling, rendering and export sources through [a small adapter](tools/cargo/build.rs) with no downloaded crates. It enables overflow checks and omits Rattle's proofs. The [Bazel targets](#building) remain available for Rattle builds. The performance and file size figures below describe the upstream Rattle build.

## Upstream engine

If you want to support future work on Bob, you can [buy me a coffee](https://buymeacoffee.com/bndrw88).

An agent writes a short script. Bob builds solid parts from it, checks that each one is a closed
solid, exports GLB, STL or OBJ for other tools, and renders a physically based picture or animation
of the scene.

- **Small:** a single static binary of 1,019,456 bytes.
- **Fast:** up to 497x faster than Blender (220x on average) and up to 2.9x faster than Sculta (2.0x on average) on 31 benchmark parts ([numbers](#benchmarks)).
- **Photoreal:** a path tracer with HDRI and physical skies, real metals, glass, photo textures, depth of field and lens effects.
- **Made for agents:** the whole language fits on one screen (`bob spec`), and every part comes back with checks an agent can read.

![Bob against Sculta and Blender](bench/results/figures/summary.png)

### Single-part example

Save this example as `plate.pipe`.

```
plate = box(4.0, 2.0, 0.4)
  | bevel(vertical, 0.3, segs=6)
  | cut(cyl(0.5, 0.6, segs=64))
  | cut(cyl(0.25, 0.6, segs=48), at=[(1.4,0.5,0),(-1.4,0.5,0),(1.4,-0.5,0),(-1.4,-0.5,0)])
  | mat("steel", metallic=1, roughness=0.3)
light("area", at=(-3,-4,5), look=(0,0,0), power=900, size=3)
camera((4.2,-5.0,3.4), (0,0,0), fov=34)
render(size=(1280,720), spp=64)
```

```sh
bob eval --json --out plate.glb --render plate.png plate.pipe
bob spec        # the whole language on one screen, for an agent's context
```

More scenes are in [examples/](examples).

## What it does

- **Modeling:** boxes, cylinders, cones, spheres, tori, revolve, extrude, tubes and terrain. Union,
  cut and intersect with exact local booleans and a BSP fallback. Bevel, shell, solidify,
  subdivision surface, mirror, array and radial copies.
- **Checks:** every part reports watertightness, non-manifold and boundary edges, shell count,
  genus, volume, area and bounding box, so an agent can see its own mistakes and fix them.
- **Materials:** a Principled-style BSDF (metal, roughness, glass, clearcoat, sheen, emission) with
  energy-conserving rough metals, measured metal edge tints and brushed metal. Procedural shaders
  (wood and floor planks, marble, brick, noise, voronoi, water ripples, wear and dirt, and more)
  and photo textures mapped onto any mesh with no UVs (`tools/totex.py` converts photos).
- **Light and rendering:** point, spot, area and sun lights, HDRI and physical skies. A path tracer
  with a BVH and denoiser on every core, depth of field, bloom, lens effects and AgX or ACES tone
  mapping.
- **Animation:** the script runs once per frame with the time `t` set, so anything can move. Bob
  writes PNG frames, a looping GIF or a Y4M video.
- **Export:** GLB with PBR materials, lights and camera, plus STL and OBJ.

The language is compatible with Sculta-Pipe, so scripts for Sculta (formerly Forma) run unchanged.

## Animation

Set `render(frames=48, fps=24)`, or pass `--frames 48 --fps 24`, and Bob runs the script once per
frame with `t` (seconds), `frame`, `frames` and `fps` set. Any number can move:

```
swing = 35 * cos(radians(180 * t))
pendulum = sphere(0.2, at=(0, 0, 0.6)) | rot(swing, 0, 0, origin=(0, 0, 2.2))
a = radians(360 * frame / frames)
camera((5 * sin(a), -5 * cos(a), 2), (0, 0, 1))
```

A solid that comes out the same as in the frame before is reused, so build a part first and move or
turn it last. `--no-reuse` builds every frame from scratch; the pictures are the same.

Patterns, photos and wear are laid along the scene's axes by default and slide over a part that
turns. Add `space=part` to `mat(...)` to fix them to the part. `bend([base, joint, tip], (rx, ry, rz),
blend=0.1)` bends sleeves and hoses, pattern included.

`lerp(a, b, x)`, `ease(x)` and `clamp(x, lo, hi)` help with timing. The output format follows the
extension: `out.png` writes numbered frames, `out.gif` a looping GIF, and `out.y4m` a video that
VLC and mpv play. To make an MP4:

```sh
bob render --out clip.y4m examples/animation.pipe
ffmpeg -i clip.y4m -pix_fmt yuv420p clip.mp4
```

## Using Bob's files in other tools

- **Blender, three.js, Unity, Unreal, Godot:** use GLB. It carries meshes, PBR materials, lights
  and the camera. In Blender: File > Import > glTF.
- **3D printing and slicers:** use STL.
- **Everything else:** OBJ.

`--out` saves only the last part of a script, since earlier parts are usually build steps. Add
`--scene` to save every part:

```sh
bob eval --scene --out scene.glb scene.pipe
```

Procedural shaders (wood, marble, windows and so on) are computed inside Bob, so other tools get
their base colour, with the shader's settings stored in the material's `extras`. For Blender,
the add-on `tools/blender/bob_import.py` rebuilds those shaders as editable node materials and
sets up Bob's camera, lights, sky and ground. Install it with Edit > Preferences > Add-ons >
Install, then use File > Import > Bob scene, on a `--scene` GLB or straight on a `.pipe`
([details](tools/blender/README.md)).

## Benchmarks

32 test parts in `bench/tasks`, 5 runs each on a shared 4-core machine. Each figure is a geometric
mean over 31 parts; the chess pawn is left out because Blender's script for it uses no boolean, so
it is not the same job. Every engine starts, builds the part and saves a GLB.

| | Bob | Sculta 0.4.8 | Blender 4.0.2 |
|---|---|---|---|
| Whole run (start, build, save GLB) | 2.89 ms | 5.81 ms (2.0x slower) | 637 ms (220x slower) |
| Modeling step only | 1.07 ms | 2.51 ms (2.3x slower) | 29.0 ms (27x slower) |
| Peak memory | 1.98 MB | 5.86 MB (3.0x more) | 220 MB (111x more) |
| Cold start | 0.97 ms | 1.52 ms | 425 ms |
| Program size | 1.02 MB | 4.06 MB | 149 MB, plus 467 MB of libraries |
| Script size (o200k tokens) | 70 | 70 (same script) | 719 with the bpy helpers it needs |
| Closed solids | 32 of 32 | 32 of 32 | 32 of 32 |

Bob is faster than Sculta on all 31 parts (1.45x to 2.94x) and faster than Blender on every part's
whole run (70x to 497x). Full method and per-part tables: [bench/results/BLENDER.md](bench/results/BLENDER.md).
Charts: [bench/results/figures/benchmarks.pdf](bench/results/figures/benchmarks.pdf).

To run them: `python3 bench/compare.py` checks and times every part against Sculta,
`python3 bench/blender_bench.py` adds Blender, and `bench/tests.sh` runs the regression suite.
Prerequisites are in [bench/README.md](bench/README.md).

## Building

Bob is written in [Rattle](https://github.com/anthropics/rattle), Anthropic's verified systems
language. The engine sources use `.rt`.

- `src/*.rt`: the modeller, booleans, exporters and path tracer. Only `cli.rt` does IO; every other
  module is confined. `bazel build //:bob_proved` proves every operator, index, cast and float
  operation safe. Where a bound depends on the input, `src/at.rt` and `src/conv.rt` check it at
  run time and panic, as Rust would.
- `kernel/`: Rattle with proved contracts for the closed-solid check and the GLB container. See
  [kernel/README.md](kernel/README.md).

```sh
ln -s /path/to/rattle third_party/rattle   # a checkout of anthropics/rattle, with build/rattle bootstrapped
bazel build //:bob                         # optimized, proofs skipped
bazel build //:bob_with_symbols            # with function names, for profilers
bazel build //:bob_proved                  # proves the kernel's contracts and the whole program safe
```

## License

MIT. See [LICENSE](LICENSE).
