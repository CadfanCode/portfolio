# SkepparKlar yacht

The 9.5 m wheel-steered sailing cruiser that sails past the Maxi in the skipper
easter egg: a modern ~31 ft sloop, low sleek coachroof, a fin keel and a bathing
platform, mainsail and jib set and drawing. Same pipeline as the Maxi
(`blender/lib/`), different numbers: every dimension is in `yacht_params.py`,
marked `SPEC` (design document, the brief, `src/skipper/dims.ts`) or `FITTED`
(chosen by eye). It deliberately does not import `params.py` or any Maxi builder.

## Running it

    npm run model:build -- --target skipper

    flatpak run org.blender.Blender -b --factory-startup \
        --python "$PWD/blender/skipper/verify.py" -- --project "$PWD"

    flatpak run org.blender.Blender -b --factory-startup \
        --python "$PWD/blender/skipper/preview.py" -- --project "$PWD"

The build writes `blender/skipper-yacht.blend` (the hi-res build; ignored, like
every .blend) and two GLBs, `src/assets/models/skipper/yacht-hi.glb` (desktop) and
`yacht-lo.glb` (mobile). Verify exits non-zero if any check fails and prints every
number it measured. Previews land in `blender/renders/skipper/`; they use the
'Standard' view transform and a sunny key light with a sky fill, so the brand
colours come out as written. `--blend PATH --out NAME --only a,b` previews another
build or a subset of views.

Views: `berth` (the app's camera, below), `sails_full_port`, `sails_full_stbd`,
`broadside`, `broadside_stbd`, `port_quarter`, `bow_three_quarter`, `plan`,
`cockpit`, `helm`, `profile_ortho`.

## Frame

Built in Blender axes (+X starboard, +Y bow, +Z up), origin amidships at the
waterline. The glTF exporter's Y-up conversion yields the app's frame: bow -Z,
+X starboard, so a Blender point (x, y, z) is the glTF point (x, z, -y).

Nodes in the .blend: `hull` (with keel, rudder and bathing platform), `deck` (deck, toerail,
coachroof, hatches), `cockpit` (well, teak benches and sole, companionway
bulkhead, pedestal), `mask_lid`, `hull_logo_port`, `hull_logo_stbd`,
`mainsail_port`, `mainsail_stbd`, `jib_port`, `jib_stbd`, `rig`, `boom`, `fittings`,
`wheel`.

Nodes in the GLBs, after `export.join_for_export` has joined the static meshes by
material: `yacht_paint` (hull, deck, cockpit, rig, fittings), `yacht_logo` (the two
hull panels), `sails` (all four faces; cloth and decal), `boom` (boom, vang, mainsheet,
jib sheet: everything that changes sides on a tack, origin on the centreline so the
app can mirror it with scale.x = -1), `mask_lid` and `wheel`. That is seven
primitives. The hi file is inside its nine; the lo file is one over its six, because
the boom has to be a node of its own (total with the skipper: eight, inside nine).

## The helm, for the character task

The helmsman's feet are at glTF (0, 0.80, 2.95): x 0, 0.80 m above the waterline
(the sole; 2.6 m head height less the 1.78 m skipper, rounded), 2.95 m abaft
amidships. The pedestal's pillar stands 0.56 m forward of that, at z = 2.39.

The `wheel` node has, in glTF coordinates:

- translation (0, 1.75, 2.62): the hub centre, 0.95 m above the sole, 0.33 m
  forward of the helmsman's feet;
- rotation quaternion (-0.1305, 0, 0, 0.9914): a 15 degree tilt about X;
- its local Z is the axle, pointing aft and up: in the yacht's frame
  (0, 0.2588, 0.9659), 15 degrees above horizontal, toward the helmsman. The rim
  lies in the local XY plane, rim radius 0.42 m to the centre of the rim tube
  (tube radius 0.018 m), eight spokes that poke through the rim as 0.07 m handles;
- the top of the wheel leans away from the helmsman, the rim's top at about
  (0, 2.16, 2.51) and its bottom at (0, 1.34, 2.73).

The app spins the wheel by rotating the node about its local Z. The mesh is
authored with its axle on Blender-local -Y so that the exporter's axis conversion
lands it on glTF-local +Z; `fittings.build_wheel` has the reasoning and
`fittings.wheel_pose()` states the numbers once. Verify reads the exported node and
checks them.

## The berth camera

`preview.py` view `berth` is the framing the app holds: the eye is 1.62 m above
the water and 14 m from the helm, looking at it so that the boat's bow points 65
degrees to the left of the view axis and slightly away, with the port side to the
camera. In the yacht's frame the eye is at Blender (-12.69, -8.87, 1.62), which is
glTF (-12.69, 1.62, 8.87); the preview aims at Blender (0, -1, 4.6) with a 20 mm
lens (84 degrees across a 36 mm sensor) so the whole rig fits at that range.

## How it is made

`hull.py` lofts the skin from sheer, half-beam and keel curves, with ring points
placed at the livery's edges so the blue boot stripe and yellow sheer line are
crisp faces. The sheer is nearly straight, the stem near-plumb with a fine entry,
the hull rockers up so the transom's foot is 0.06 m above the waterline, and a
teak bathing platform drops under the transom's overhang. The 1.2 m freeboard is
forced by the logo: it is 0.84 m tall (SPEC) and has to sit under the sheer line.

`deck.py` lofts the deck (cockpit cut by leaving faces out), toerail, the
coachroof and the cockpit. The coachroof is the part that decides what sort of
boat this reads as: 0.38 m high at its after end, running out to nothing at
y = 1.9, cambered, with leaning sides, rounded shoulders, generous side decks and
one slim dark lens a side. The teak is faces tagged as slat or caulking, not a
texture. `fittings.py` is the pulpit, pushpit, stanchions with two lifelines,
winches, cleats, the jib track, grab rails, the furler drum, the Swedish flag, and
the wheel. `rig.py` is the mast, boom, spreaders, stays, shrouds, vang and sheets,
and the one place that knows where they are; `sails.py` cuts the cloth against
it. `paint.py` tags faces with palette keys and bakes them, with ambient
occlusion on the solid parts, into one vertex-colour attribute, so the whole boat
bar the sails and logo is one white material. `lod.py` holds the two resolutions.
`helpers.py` holds the operations `lib/` lacks, including the tagged loft.

## Sails

Each sail ships as two single-sided faces a few millimetres apart (`mainsail_port`,
`mainsail_stbd`, `jib_port`, `jib_stbd`), the port one seen from port, the
starboard one from starboard, so the logo reads the right way round from both
sides; a mirrored wordmark would show on a single double-sided sheet. Each node has
two primitives, slot 0 the cloth (a generated weave-and-seam tile, with a little
emission so it glows against the sun) and slot 1 the logo decal, which shares the
hull's logo material and image. Set for the wind on the starboard beam: the boom
15 degrees out to port, the cloth full toward port, the leech twisted open aloft.
The logo is a true rectangle (aspect 2631:408, horizontal baseline) laid out in the
vertical chord plane and projected onto the cambered cloth, 85% of the chord at
its height and centred 25% up the luff on the main, and the widest banner that clears
the luff, leech, head and foot by 10 cm on the jib (`sails.logo_layout`). The two
faces close to nothing at the luff so that they meet flush on the mast.

COLOR_0 on a sail is data: the red channel is the flutter weight (0 at the luff and
the head, 1 at mid-leech, `u**1.6 * sin(pi v)**0.8`), green and blue are 1, and no
occlusion is baked in. **The app must not let three.js apply it as a vertex tint**:
GLTFLoader turns `vertexColors` on whenever COLOR_0 is present, and a red channel
of 0 would turn the luff cyan. Set `vertexColors = false` on the sail material and
read the attribute in the vertex shader.

## Draw calls and budgets

Hi: 21.4k triangles (budget 30k), 398 KB, textures 1024 and 512 px. Lo: 7.9k
triangles (9k), 167 KB, textures 512 and 256 px. A GLB node is a primitive per
material, so the file has 17 primitives; "draw calls" in the budget and in
`verify.py` count materials after merging by material, with the wheel left apart
because it turns: yacht paint, logo, sail cloth and the mask lid make four, plus
the wheel, five. Merge the static nodes sharing a material when loading, as the
budget assumes.

## The logo

`refs/skepparklar-logo.png` is a screenshot of the real header logo on
skepparklar.se, never redrawn:

    scripts/capture-skepparklar-logo.sh

It needs Node 22 and the Playwright headless Chromium already on the machine, and
is committed so builds need no network. The hull panels are two grids that follow
the hull surface, UVs 0-1, flag on the left as seen from outside (port: bow end;
starboard: stern end); the sail decals follow the sail surface the same way. Verify
checks the UV orientation on every face. The PNG is resampled to 1024 px wide (512
for lo) in premultiplied space at build time.

## Export

`export.py` writes Meshopt-compressed geometry and WebP textures; it preloads
`/app/blender/lib/libmeshoptimizer.so` with `RTLD_GLOBAL` first, or the exporter
does not offer either. The app's GLTFLoader needs a `MeshoptDecoder`.

## Known limits

Ambient occlusion is per vertex, so large flat faces show soft gradients. There is
no interior: the cockpit's `mask_lid` and the companionway's dark opening stand in
for one. The sails are static; the flutter weight is for the app to animate.


## The skipper

`skipper-hi.glb` and `skipper-lo.glb`: one skinned mesh, one material, one atlas
texture, MPFB's 53-bone `game_engine` skeleton (23 bones in lo, which has no fingers)
and five clips baked to rotation keys: `steer_idle` (4 s, loop), `wave`, `shrug` and
`salute` (2.5 s, each starting and ending on `steer_idle`'s first pose), and `talk`
(3 s, loop, additive: it moves only `neck_01`, `head` and `spine_03`). The origin is
on the deck under his feet, facing the bow; hi is 8.7k triangles, 419 KB; lo is 3.1k,
193 KB.

`body.py` is the only script that needs MPFB and is run by hand
(`--python blender/skipper/body.py -- --project "$PWD"`); it writes
`refs/body-base.glb`, which is committed, and `npm run model:build -- --target
skipper` builds both the yacht and the skipper from that file without the add-on.
`character.py` dresses him by copying the body's own faces outward as garments,
`bake.py` paints the atlas from each texel's position, `clips.py` poses and bakes
the clips with an analytic two-bone solver for the arms and legs, and
`preview_character.py` renders contact sheets into `blender/renders/skipper/character/`.

The visitor is at his port side and forward of abeam: from the berths in
`character_params.py`, 83 degrees to port of the bow at the landscape berth and 49 at
the portrait one, 71.7 degrees weighted two to one. In `wave`, `shrug` and `salute`
he turns head and upper body that way, the neck and head most and the hips least, with
his feet planted.
