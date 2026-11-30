# SkepparKlar yacht

The ~9.5 m wheel-steered cruiser that sails past the Maxi in the skipper easter
egg. Same pipeline as the Maxi (`blender/lib/`), different numbers: every
dimension is in `yacht_params.py`, marked `SPEC` (design document and
`src/skipper/dims.ts`) or `FITTED` (chosen by eye). It deliberately does not
import `params.py` or any Maxi builder.

## Running it

    npm run model:build -- --target skipper

    flatpak run org.blender.Blender -b --factory-startup \
        --python "$PWD/blender/skipper/verify.py" -- --project "$PWD"

    flatpak run org.blender.Blender -b --factory-startup \
        --python "$PWD/blender/skipper/preview.py" -- --project "$PWD"

The build writes `blender/skipper-yacht.blend` (ignored, like every .blend) and
the interim GLB `src/assets/models/skipper/yacht-hi.glb`. Verify exits non-zero if
any check fails. Previews land in `blender/renders/skipper/`: `broadside` (port,
eye height 1.6 m, 14 m off), `broadside_stbd`, `port_quarter`,
`bow_three_quarter`, `plan`, `cockpit`, `profile_ortho`.

## Frame

Built in Blender axes (+X starboard, +Y bow, +Z up), origin amidships at the
waterline. The glTF exporter's Y-up conversion yields the app's frame: bow -Z,
+X starboard. Nodes: `hull`, `deck`, `cockpit`, `mask_lid`, `hull_logo_port`,
`hull_logo_stbd`. The wheel will be its own node in the rig task.

## How it is made

`hull.py` lofts the skin from sheer, half-beam and keel curves, with ring points
placed at the livery's edges so the blue boot stripe and yellow sheer line are
crisp faces. `deck.py` lofts the deck (cockpit cut by leaving faces out), toerail,
coachroof with windows, companionway face, forehatch, and the cockpit. `paint.py`
tags faces with palette keys and bakes them with ambient occlusion into one
vertex-colour attribute, so the whole boat is one white material. `helpers.py`
holds the two small operations `lib/` lacks.

## The logo

`refs/skepparklar-logo.png` is a screenshot of the real header logo on
skepparklar.se, never redrawn:

    scripts/capture-skepparklar-logo.sh

It needs Node 22 and the Playwright headless Chromium already on the machine, and
is committed so builds need no network. The panels are two grids that follow the
hull surface, UVs 0-1, flag on the left as seen from outside (port: bow end;
starboard: stern end). Verify checks the UV orientation on each side. The PNG is
resampled to 1024 px wide in premultiplied space at build time.

## Export

`export.py` writes Meshopt-compressed geometry and WebP textures; it preloads
`/app/blender/lib/libmeshoptimizer.so` with `RTLD_GLOBAL` first, or the exporter
does not offer either. The app's GLTFLoader needs a `MeshoptDecoder`.

## Known limits

Rig, sails, stanchions, rails and the wheel are the next task. The hull is smooth
shaded but not bevelled; AO is per vertex, so large flat faces show soft gradients.
