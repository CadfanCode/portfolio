"""
glTF export for the yacht, with Meshopt geometry and WebP textures.

The yacht travels over the network to every visitor who finds the easter egg, so
it is compressed harder than the Maxi: EXT_meshopt_compression for geometry and
EXT_texture_webp for the logo. Blender's exporter only offers either after the
meshoptimizer shared library is loaded into the process, and that library ships
inside the Flatpak at `/app/blender/lib`, not on any search path, so it is
preloaded by absolute path with `RTLD_GLOBAL`. The app must register a
`MeshoptDecoder` on its GLTFLoader to read the result.
"""

import contextlib
import ctypes
import os

import bmesh
import bpy

MESHOPT_LIBRARY = "/app/blender/lib/libmeshoptimizer.so"

# What the file ships, after `join_for_export`. The three groups are the three kinds
# of thing the app treats differently: the wheel turns, the lid's material is swapped
# for a depth-only one, the boom swings to the other side on a tack, and the sails
# get a flutter shader; everything else is static
# and shares a material, so it is one node per material.
SEPARATE = ("mask_lid", "wheel", "boom")
SAIL_FACES = ("mainsail_port", "mainsail_stbd", "jib_port", "jib_stbd")
EXPORT_NODES = ["yacht_paint", "yacht_logo", "sails", "boom", "mask_lid", "wheel"]


def _join(objs: list[bpy.types.Object], name: str) -> bpy.types.Object:
    """Merge `objs` into one object named `name`, keeping every face's material.

    `lib.mesh.join` is only for objects that have no materials yet; by export they
    do, and a plain bmesh merge would leave every face on the first object's slots.
    """
    target = objs[0]
    materials: list[bpy.types.Material] = []
    bm = bmesh.new()
    for obj in objs:
        first = len(bm.faces)
        bm.from_mesh(obj.data)
        bm.faces.ensure_lookup_table()
        remap = []
        for mat in obj.data.materials:
            if mat not in materials:
                materials.append(mat)
            remap.append(materials.index(mat))
        for i in range(first, len(bm.faces)):
            f = bm.faces[i]
            f.material_index = remap[min(f.material_index, len(remap) - 1)]
    target.data.clear_geometry()
    bm.to_mesh(target.data)
    bm.free()
    # Clearing the slots resets every face's material index; keep them.
    slots = [p.material_index for p in target.data.polygons]
    target.data.materials.clear()
    for mat in materials:
        target.data.materials.append(mat)
    target.data.polygons.foreach_set("material_index", slots)
    colours = target.data.color_attributes
    if "Col" in colours:
        colours.active_color = colours["Col"]
        colours.render_color_index = list(colours).index(colours["Col"])
    for obj in objs[1:]:
        bpy.data.objects.remove(obj, do_unlink=True)
    target.name = target.data.name = name
    return target


def join_for_export(built: dict[str, bpy.types.Object]) -> list[bpy.types.Object]:
    """Join the static meshes by material, so the file's primitive count is real.

    glTF has one primitive per material per node, so the build's thirteen nodes made
    seventeen primitives, and the budget's "draw calls" only held if the app merged
    them on load. It is cheaper and safer to ship them merged: the hull, deck,
    cockpit, rig and fittings are all the one white paint with baked colour, and
    become `yacht_paint`; the two hull logo panels become `yacht_logo`; the four
    sail faces become `sails` (cloth and decal, two primitives). The lid, the
    wheel and the boom (with its vang and sheets) stay apart, for the reasons above. Run it after the .blend is saved and
    verified: verify measures the parts, the app receives the whole.
    """
    paint = [built[n] for n in ("hull", "deck", "cockpit", "rig", "fittings")]
    logos = [built["hull_logo_port"], built["hull_logo_stbd"]]
    sails = [built[n] for n in SAIL_FACES]
    return [
        _join(paint, "yacht_paint"), _join(logos, "yacht_logo"),
        _join(sails, "sails"), built["boom"], built["mask_lid"], built["wheel"],
    ]


@contextlib.contextmanager
def _second_material_keeps_colour():
    """Work around Blender 5.2's glTF exporter flattening a second material's colour.

    With `export_vertex_color="ACTIVE"` the exporter records which materials use
    COLOR_0, but every material after the first is recorded under the colour
    attribute's *name* ("ColCol") instead of "COLOR_0", so the check that follows
    takes it for a material that does not use the attribute and overwrites its
    colours with 1. On the sails that was the logo decal, whose flutter weight
    (COLOR_0.r) shipped as a flat 1. The wrapper repairs the record just before the
    colours are written; it changes nothing when the record is already right.
    """
    from io_scene_gltf2.blender.exp.primitive_extract import PrimitiveCreator

    name = "_PrimitiveCreator__manage_color_attributes"
    original = getattr(PrimitiveCreator, name)

    def repaired(self):
        keys = {
            vc["color"] + (vc["alpha"] or ""): vc["gltf_name"]
            for vc in self.vc_infos
            if not vc["forced"]
        }
        for idx, used in list(self.material_idxs_using_vc.items()):
            self.material_idxs_using_vc[idx] = keys.get(used, used)
        return original(self)

    setattr(PrimitiveCreator, name, repaired)
    try:
        yield
    finally:
        setattr(PrimitiveCreator, name, original)


def write_glb(objs: list[bpy.types.Object], path: str) -> int:
    """Export `objs` (and nothing else) to `path`; returns the file size in bytes."""
    ctypes.CDLL(MESHOPT_LIBRARY, mode=ctypes.RTLD_GLOBAL)

    for obj in objs:
        if not any(m.type == "TRIANGULATE" for m in obj.modifiers):
            obj.modifiers.new("Triangulate", "TRIANGULATE")

    bpy.ops.object.select_all(action="DESELECT")
    for obj in objs:
        obj.select_set(True)

    os.makedirs(os.path.dirname(path), exist_ok=True)
    with _second_material_keeps_colour():
        _export_yacht(path)
    return os.path.getsize(path)


def _export_yacht(path: str) -> None:
    bpy.ops.export_scene.gltf(
        filepath=path,
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=True,
        export_cameras=False,
        export_lights=False,
        export_vertex_color="ACTIVE",
        export_active_vertex_color_when_no_material=True,
        export_image_format="WEBP",
        export_image_quality=90,
        export_meshopt_compression_enable=True,
        # No normal maps on the yacht, so no tangents to carry.
        export_tangents=False,
    )


def write_character(objs: list[bpy.types.Object], path: str, quality: int) -> int:
    """Export the skipper: a skinned mesh, its armature and every action.

    Clips are written as the keys they were authored with (`clips.bake_clips`
    thinned them), so nothing is resampled here: no force-sampling, which would add
    a scale and a translation track to every bone, and no NLA. Meshopt compresses
    the geometry and the animation accessors, WebP the one atlas texture.
    """
    ctypes.CDLL(MESHOPT_LIBRARY, mode=ctypes.RTLD_GLOBAL)
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objs:
        obj.select_set(True)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=path,
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=False,
        export_cameras=False,
        export_lights=False,
        export_skins=True,
        export_def_bones=False,
        export_animations=True,
        export_animation_mode="ACTIONS",
        export_force_sampling=False,
        export_optimize_animation_size=True,
        export_anim_single_armature=True,
        export_tangents=False,
        export_image_format="WEBP",
        export_image_quality=quality,
        export_meshopt_compression_enable=True,
    )
    return os.path.getsize(path)
