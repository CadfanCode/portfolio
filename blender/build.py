"""
Build the Maxi 77 -- hull, deck, rig and accommodation -- and export it for the
web app. Also builds a second, unrelated model behind the same entry point:
the Stockholm-archipelago prop kit (`archipelago.py`), selected with
`--target archipelago`.

Run headless:

    npm run model:build
    npm run model:build -- --target archipelago

or directly (paths must be absolute -- the Flatpak's working directory is not
the project):

    flatpak run org.blender.Blender -b --factory-startup \\
        --python "$PWD/blender/build.py" -- --project "$PWD"
    flatpak run org.blender.Blender -b --factory-startup \\
        --python "$PWD/blender/build.py" -- --project "$PWD" --target archipelago

`--target boat` is the default and its behaviour is untouched by the
archipelago target existing: the two builds share nothing but this file's
argument parsing and the flatpak/absolute-path plumbing in `main()`.

One model, one GLB. The interior was briefly built and shipped separately, on
the theory that the ocean stop should not wait for cabin geometry -- and the
cabin turned out to be 32 KB over the wire against the exterior's 226, so the
saving was 12% of the first load in exchange for two assets that could be
committed at different times and drift apart.

It also could not have survived the camera path. `SCENE_LINKS` routes cockpit ->
cabin and `CameraRig` interpolates between stops, so the camera passes bodily
through the companionway; both halves have to be present at once for that to be
anything but a hole. If load time ever does bite, the lever is mesh compression
on this one file, not splitting it into two.

The .blend it writes is a build artifact. It is regenerated from nothing every
run, so anything hand-edited in it is lost on the next build; changes worth
keeping belong in `params.py`.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bpy  # noqa: E402  (must follow the path setup)
import numpy as np  # noqa: E402

import archipelago  # noqa: E402
import deck  # noqa: E402
import fitout  # noqa: E402
import fittings  # noqa: E402
import hull  # noqa: E402
import interior  # noqa: E402
import joinery  # noqa: E402
import keel_rudder  # noqa: E402
import materials  # noqa: E402
import params  # noqa: E402
import rig  # noqa: E402
import sails  # noqa: E402
import skipper  # noqa: E402
from skipper import export as skipper_export  # noqa: E402
from lib.mesh import reset_scene  # noqa: E402


def parse_args(argv: list[str]) -> dict:
    """Read the arguments Blender passes through after `--`."""
    args = argv[argv.index("--") + 1 :] if "--" in argv else []
    out = {"project": os.getcwd(), "target": "boat", "glb": None, "raw": False}

    for i, token in enumerate(args):
        if token == "--project" and i + 1 < len(args):
            out["project"] = os.path.abspath(args[i + 1])
        elif token == "--target" and i + 1 < len(args):
            out["target"] = args[i + 1]
        elif token == "--glb" and i + 1 < len(args):
            out["glb"] = os.path.abspath(args[i + 1])
        elif token == "--raw":
            out["raw"] = True

    return out


def main() -> int:
    opts = parse_args(sys.argv)
    if opts["target"] == "archipelago":
        return build_archipelago(opts["project"])
    if opts["target"] == "skipper":
        return skipper.build_target(opts["project"])
    return build_boat(opts["project"], opts["glb"], opts["raw"])


# WebP quality per kind of texture. A base colour is a look and forgives 88; a
# roughness map is smooth noise whose worst error at 95 measures 4/255 of
# roughness, far below what a highlight shows. A normal map is a direction, so
# it is tried at each quality in `_NORMAL_TRIES` and takes the lowest one whose
# decoded vectors are within `_NORMAL_MEAN_DEG` on average and `_NORMAL_P99_DEG`
# at the 99th percentile of the source's (owner-set limits), else it stays
# lossless -- 100 is lossless in Blender's WebP writer. WebP is YUV 4:2:0, so
# the chroma halving is inside this measurement, not assumed away.
_WEBP_QUALITY_COLOUR = 88
_WEBP_QUALITY_ROUGHNESS = 95
_NORMAL_TRIES = (92, 95, 97)
_NORMAL_MEAN_DEG = 0.3
_NORMAL_P99_DEG = 1.5


def _normal_error_degrees(source, decoded):
    """Angle between two RGBA float buffers read as tangent-space normals."""
    a = source.reshape(-1, 4)[:, :3] * 2.0 - 1.0
    b = decoded.reshape(-1, 4)[:, :3] * 2.0 - 1.0
    a /= np.maximum(np.linalg.norm(a, axis=1, keepdims=True), 1e-6)
    b /= np.maximum(np.linalg.norm(b, axis=1, keepdims=True), 1e-6)
    cos = np.clip((a * b).sum(axis=1), -1.0, 1.0)
    return np.degrees(np.arccos(cos))


def _repack_textures_as_webp() -> None:
    """Re-encode every packed texture as WebP, at a quality chosen per image.

    The exporter takes one quality for the whole file, and the kinds of
    texture want different things (see the constants above), so the encoding
    is done here, image by image, and the exporter (format AUTO) is left to
    embed WebP bytes it recognises as WebP and will not touch again. An image
    whose WebP would be larger than what it already is keeps its original
    encoding. Each re-encode is read back and its error against the source
    pixels printed, so a quality that has started to show is a number in the
    build log rather than a surprise in the browser.
    """
    import tempfile

    for image in list(bpy.data.images):
        if image.packed_file is None or image.users == 0:
            continue
        original = len(image.packed_file.data)
        name = image.name
        non_colour = image.colorspace_settings.name == "Non-Color"
        is_normal = non_colour and not name.endswith("_roughness")
        if not non_colour:
            tries = (_WEBP_QUALITY_COLOUR,)
        elif not is_normal:
            tries = (_WEBP_QUALITY_ROUGHNESS,)
        else:
            tries = _NORMAL_TRIES + (100,)

        width, height = image.size
        source = np.empty(width * height * 4, dtype=np.float32)
        image.pixels.foreach_get(source)
        check = np.empty_like(source)

        encoded = None
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "t.webp")
            for quality in tries:
                # A fresh image built from the pixels: `image.copy()` of a
                # packed image carries the packed bytes and saves *those*.
                scratch = bpy.data.images.new("scratch", width, height, alpha=True)
                scratch.pixels.foreach_set(source)
                scratch.file_format = "WEBP"
                scratch.filepath_raw = path
                scratch.save(quality=quality)
                bpy.data.images.remove(scratch)
                size = os.path.getsize(path)
                if size >= original:
                    break
                candidate = bpy.data.images.load(path)
                candidate.pack()
                candidate.pixels.foreach_get(check)
                if is_normal and quality < 100:
                    degrees = _normal_error_degrees(source, check)
                    mean, p99 = degrees.mean(), np.percentile(degrees, 99)
                    note = f"normal err mean {mean:.3f} p99 {p99:.2f} deg"
                    if mean >= _NORMAL_MEAN_DEG or p99 >= _NORMAL_P99_DEG:
                        print(f"[webp] {name:<24} q{quality} rejected: {note}")
                        bpy.data.images.remove(candidate)
                        continue
                else:
                    error = np.abs(check - source) * 255
                    note = f"err mean {error.mean():.2f} max {error.max():.0f} /255"
                encoded = candidate
                break

        if encoded is None:
            continue
        print(
            f"[webp] {name:<24} {original:>7} -> {size:>7} B  q{quality}  {note}"
        )
        encoded.colorspace_settings.name = image.colorspace_settings.name
        image.user_remap(encoded)
        bpy.data.images.remove(image)
        encoded.name = name


# Grid, in the attribute's own units, that each vertex stream is rounded to
# before Meshopt sees it. The values stay Float32; rounding only zeroes the low
# mantissa bits, which Meshopt's byte-plane coding then drops almost for free.
# 2**-14 m is 0.061 mm, so the worst position error is 0.031 mm -- a third of
# the 0.1 mm the app's measured geometry can tolerate. A normal or tangent
# component on a 2**-12 grid is off by at most 1.2e-4, about 0.007 degrees; the
# fragment shader renormalises, and the tangent's handedness (+-1) is exact.
# UVs are world-space metres (see README), so 2**-14 is 0.06 mm of texture.
_GRID = {
    "POSITION": 2.0**-14,
    "NORMAL": 2.0**-12,
    "TANGENT": 2.0**-12,
    "TEXCOORD_0": 2.0**-14,
}


def _round_meshopt_streams() -> None:
    """Make the exporter's Meshopt pass lossless, after rounding to `_GRID`.

    Blender 5.2 runs POSITION, NORMAL and TANGENT through meshopt's
    EXPONENTIAL filter at 12 bits, which is lossy and not controllable: on
    this boat it moved vertices by up to 6 mm and normals by 1.6 degrees, and
    the decoded `.array` is no longer the Float32 the model was built with.
    `Boat.tsx` and `cameraFocus` measure that geometry. The filter is chosen
    from the attribute's name, so the three names are swapped for one the
    exporter does not recognise; the stream is then compressed losslessly,
    and the rounding to `_GRID` is done here, where its size is a number in
    this file rather than whatever 12 bits happens to cost.
    """
    import importlib

    module = importlib.import_module("io_scene_gltf2.io.exp.meshopt")
    encoder = module.MeshoptEncoder
    original = encoder.encode_attribute
    unfiltered = {"POSITION", "NORMAL", "TANGENT"}

    def encode_rounded(attribute_name, data, byte_stride, export_settings):
        grid = _GRID.get(attribute_name)
        if grid is not None and data.dtype == np.float32:
            snapped = np.round(data.astype(np.float64) / grid) * grid
            data = np.ascontiguousarray(snapped.astype(np.float32))
        name = attribute_name
        if attribute_name in unfiltered:
            name = "EXACT_" + attribute_name
        return original(name, data, byte_stride, export_settings)

    encoder.encode_attribute = staticmethod(encode_rounded)


def _skip_tangents_without_normal_map() -> None:
    """Export TANGENT only for meshes whose material samples a normal map.

    The exporter's tangent switch is global, so every mesh carried a vec4 per
    vertex, 35 primitives of them for materials with no normal map to orient.
    A tangent exists only to give a normal map a basis; without one three.js
    never reads the attribute (nothing in `src/` adds a normal map or computes
    tangents at runtime -- checked), so those streams are pure weight.
    """
    import importlib

    module = importlib.import_module(
        "io_scene_gltf2.blender.exp.primitive_extract"
    )
    creator = module.PrimitiveCreator
    original = creator.prepare_data

    def has_normal_map(material) -> bool:
        if material is None or material.node_tree is None:
            return False
        return any(n.type == "NORMAL_MAP" for n in material.node_tree.nodes)

    def prepare_data(self):
        wanted = any(has_normal_map(m) for m in self.blender_mesh.materials)
        settings = self.export_settings
        previous = settings["gltf_tangents"]
        settings["gltf_tangents"] = previous and wanted
        try:
            original(self)
        finally:
            settings["gltf_tangents"] = previous

    creator.prepare_data = prepare_data


def _compression_options() -> dict:
    """Exporter options that shrink the boat's GLB without changing what it draws.

    Meshopt (EXT_meshopt_compression) is run with no quantisation filter, so
    every attribute decodes to the same Float32 the uncompressed file held; the
    app reads positions and UVs straight off `.array` and that stays true. The
    site's GLTFLoader already carries the MeshoptDecoder. Textures go out as
    WebP, which three.js decodes natively.
    The Flatpak exporter looks for libmeshoptimizer on a path it does not
    search, so it is loaded by absolute path first. `--raw` skips all of this
    and writes the uncompressed GLB the pipeline produced before, which is the
    baseline to compare against. `--glb PATH` redirects the output, so a
    comparison build never has to overwrite the committed asset.
    """
    import ctypes

    _repack_textures_as_webp()
    ctypes.CDLL("/app/blender/lib/libmeshoptimizer.so", mode=ctypes.RTLD_GLOBAL)
    _round_meshopt_streams()
    _skip_tangents_without_normal_map()
    return {
        "export_meshopt_compression_enable": True,
        "export_image_format": "AUTO",
    }


def build_archipelago(project: str) -> int:
    """Build the Stockholm-archipelago prop kit and export it on its own.

    A second, independent model built by the same pipeline -- see
    `archipelago.py`. It shares nothing with the boat build below but the
    scene reset and the flatpak/absolute-path plumbing.
    """
    blend_path = os.path.join(project, "blender", "archipelago-kit.blend")
    glb_path = os.path.join(project, "src", "assets", "models", "archipelago-kit.glb")

    print(f"[build] project   {project}")
    print("[build] modelling the archipelago prop kit")

    collection = reset_scene()
    built = archipelago.build(collection)

    for obj in built.values():
        if obj is None:
            continue
        obj.modifiers.new("Triangulate", "TRIANGULATE")

    total = 0
    for name, obj in built.items():
        if obj is None:
            continue
        faces = len(obj.data.polygons)
        total += faces
        print(f"[build] {name:<17} {faces} faces")
    print(f"[build] {'total':<17} {total} faces")

    os.makedirs(os.path.dirname(glb_path), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)
    print(f"[build] wrote     {blend_path}")

    bpy.ops.export_scene.gltf(
        filepath=glb_path,
        export_format="GLB",
        export_yup=True,
        export_apply=True,
        export_cameras=False,
        export_lights=False,
        use_visible=True,
        # No normal maps anywhere in this kit (`archipelago.py`), so unlike
        # the boat there is no tangent basis to preserve here.
        export_tangents=False,
    )
    size_kb = os.path.getsize(glb_path) / 1024
    print(f"[build] wrote     {glb_path} ({size_kb:.1f} KB)")

    return 0


def build_boat(project: str, glb_override: str | None = None, raw: bool = False) -> int:
    blend_path = os.path.join(project, "blender", "maxi77.blend")
    glb_path = glb_override or os.path.join(
        project, "src", "assets", "models", "maxi77.glb"
    )

    print(f"[build] project   {project}")
    print(f"[build] modelling Maxi 77, {params.MODEL_YEAR}")

    collection = reset_scene()

    built = {}
    built["hull"], built["rubrail"] = hull.build(collection)
    built["keel"], built["skeg"], built["rudder"] = keel_rudder.build(collection)
    built.update(deck.build(collection))

    # The rig and the deck fittings both have to follow the deck, not a second
    # guess at where it is.
    built.update(rig.build(collection, deck.height_function()))
    built.update(sails.build(collection))
    built.update(fittings.build(collection))

    built.update(interior.build(collection))
    built.update(joinery.build(collection))
    built.update(fitout.build(collection))

    materials.apply(built, deck.band_surface_function())

    # Triangulate before export so tangents can be calculated. glTF only stores
    # triangles, so the exporter triangulates anyway -- but it computes the
    # tangent basis (mikktspace) from the mesh it is handed *first*, and that
    # calculation silently fails on any quad or n-gon ("Could not calculate
    # tangents. Please try to triangulate the mesh first"). A Triangulate
    # modifier, applied at export by `export_apply`, hands mikktspace a mesh it
    # can actually solve, so every normal-mapped surface gets real tangents
    # instead of the screen-space-derivative fallback. It preserves material
    # indices, UVs and the sharp/smooth edge flags `shade_smooth` set.
    for obj in built.values():
        if obj is None:
            continue
        obj.modifiers.new("Triangulate", "TRIANGULATE")

    total = 0
    for name, obj in built.items():
        if obj is None:
            continue
        faces = len(obj.data.polygons)
        total += faces
        print(f"[build] {name:<17} {faces} faces")
    print(f"[build] {'total':<17} {total} faces")

    os.makedirs(os.path.dirname(glb_path), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)
    print(f"[build] wrote     {blend_path}")

    bpy.ops.export_scene.gltf(
        filepath=glb_path,
        export_format="GLB",
        export_yup=True,
        export_apply=True,
        export_cameras=False,
        export_lights=False,
        use_visible=True,
        # Write per-vertex tangents. Every textured material here carries a
        # normal map, and without a tangent attribute three.js falls back to
        # deriving a tangent basis per-fragment from screen-space derivatives --
        # cheaper, but it wobbles the direction a bump tips the light, worst on
        # exactly the low-poly curved surfaces this boat is made of. Exported
        # tangents cost a vec4 per vertex and fix the normal maps to the mesh.
        export_tangents=True,
        **({} if raw else _compression_options()),
    )
    size_kb = os.path.getsize(glb_path) / 1024
    print(f"[build] wrote     {glb_path} ({size_kb:.0f} KB)")

    return 0


if __name__ == "__main__":
    sys.exit(main())
