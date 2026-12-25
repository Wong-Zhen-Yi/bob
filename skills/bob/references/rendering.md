# Rendering and motion

A large area light and a dimmer fill help reveal bevels. Match distances and light power to the scale of the model. For a 12 cm desk object, start here.

```text
light("area", at=(-0.15,-0.18,0.26), look=(0,0,0), power=3, size=0.20)
light("area", at=(0.1,0.2,0.16), look=(0,0,0), power=1.8, size=0.12)
camera((0.13,-0.2,0.14), (0,0,0), fov=36)
render(size=(960,540), spp=64, tonemap="agx")
```

- `world(physical=1, sun=(x,y,z))` gives a sky. `world(hdri="studio.hdr", rotation=30)` reads a Radiance HDR relative to the working directory. `mat(texture="oak.hdr", rough_tex="grain.hdr", tscale=0.2)` uses box projection. Use `tools/totex.py` in the checkout to convert images, with `--linear` for data maps.
- `render(frames=48, fps=24)` or the CLI equivalents re-evaluate the script for each frame. Use `t` in seconds or `frame` from zero. For one turn, pipe a part through `rot(0,0,360*frame/frames,origin=(0,0,0))`. For a one-shot move use `lerp(start, end, ease(frame/max(1,frames-1)))`.
- A small sample costs less to inspect. Try `bob codex --render spin.gif --frames 8 --fps 8 --size 320x180 --spp 4 scene.pipe`. For production, numbered PNGs or Y4M avoid GIF palette loss. Use `ffmpeg -i spin.y4m -pix_fmt yuv420p -movflags +faststart spin.mp4` to encode.
- Mesh exports use frame zero. For interactive motion, export separate nodes and put the timeline in the application or author animation tracks in a rigging tool.

## Moving parts

- Give every material on a moving part `space=part`. Without it patterns, photos, wear and brushing stay in place in the scene and slide over the part. `space=part` holds through `move`, `rot`, `at=`, `align` and `bend`.
- Finish a part first and move it last: `plate = _shell|cut(...)|bevel(...)|mat(...)|rot(a[frame],0,0)|move(...)`. Bob then builds it once and only moves it in later frames.
- For a sleeve, hose or neck use `bend([base, joint, tip], (rx,ry,rz), blend=m)` as the last shaping step.
