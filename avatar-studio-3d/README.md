# Avatar Studio 3D — CAD-style robot renders

The studio that MAKES Kevin's robot crew as real parametric 3D models and
renders them. Not a files-to-pictures converter: every head is geometry,
built from named parameters, lit in a studio rig, and rendered in Blender
(Cycles, CPU). Change the numbers, rebuild, get a new render — that's the
"CAD kind" part.

It belongs to the Avatar Studio family (Talking Avatar Bench line) and lives
in the jarvis repo. The crew designs are Kevin's — modelled from the
reference art in `~/workspace/the-harness/dashboards/assets/mascots/`
(`crew-lineup-nobg.png`, `crew-*.png`, cutouts). **Nobody here is a new
character**: crew-1..6 are parameter variants of one body plan.

## Build

```bash
sudo apt-get install -y blender   # once
./build.sh                        # blue-manager: still + turntable + .blend
./build.sh blue-manager still     # just the presentation still
```

Outputs:

| File | What |
|---|---|
| `renders/<member>_still.png` | 1000×1000 front three-quarter still, studio lighting, eye glow |
| `renders/<member>_turntable.mp4` | 512×512, 4 s @ 24 fps full 360° spin (rendered as a PNG sequence in 24-frame chunks, stitched with ffmpeg) |
| `models/<member>.blend` | the parametric model, saved |

## How it works

- `crew_params.py` — the parameter table. `BASE` is the shared TV-head body
  plan (head size, corner radius, screen size, grid density, eye size…);
  `CREW` holds each member's overrides (shell colour, ear colour, antenna,
  eye style), read off the lineup art.
- `model_robot_head.py` — the Blender builder. Rounded-box shell with
  bevelled corners, bezel rim, screen body, a generated pixel-grid texture
  (real image texture: dark LED cells + grid lines + rounded-corner alpha),
  emissive eyes, ear knobs, bezel screws, antenna. Three-point studio
  lighting + a fog-glow compositor pass for the eye bloom.

## Status

- **blue-manager (crew-3)** — modelled and rendered end to end. Ball antenna,
  plain glowing rectangular eyes, lavender ear knobs, royal-blue shell.
- crew-1/2/4/5/6 are fully specified in `crew_params.py` (colours, antenna
  type, eye style from the lineup) but their antenna builders (triple-ball,
  dish, ring, knob, none-tab) and eye styles (angry, sparkle) are not
  implemented yet — the builder raises `NotImplementedError` for them on
  purpose, so a variant can never silently render as the wrong robot.

## Notes

- Renders are CPU-only on this VM (no GPU), and Ubuntu's Blender build has
  no OpenImageDenoise, so the studio renders un-denoised at higher sample
  counts instead. A 256-sample still takes ~3–4 minutes; the turntable
  runs at 40 samples / 512px in 24-frame chunks (~3 min each) — a single
  full-length Cycles render would run ~40 minutes on this box.
- Parameter colours in `crew_params.py` are sRGB (picked off the reference
  art); the builder converts them to linear for Blender's nodes.
- Kevin's eye is the final gate on likeness — renders get eyeballed against
  the reference art before they're used anywhere.
