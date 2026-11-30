"""
The skipper's body, made once with MPFB and committed as `refs/body-base.glb`.

    flatpak run org.blender.Blender -b --factory-startup \\
        --python "$PWD/blender/skipper/body.py" -- --project "$PWD"

This is the only script that needs the MPFB add-on (a MakeHuman port, whose base
mesh and targets are CC0), and it is run by hand. `character.py` builds the
skipper from the file this writes, so `npm run model:build -- --target skipper`
works on a machine without the add-on. Nothing about the character is sculpted:
the macro sliders below pick the man, MPFB bakes the targets, and this script only
cleans and reduces the result.

The man is old, heavy and strong: gender 1, age 0.85, muscle 0.55, weight 0.65,
height 0.55, Caucasian. MPFB gives a 19k-vertex mesh whose 13.4k skin vertices
are mixed with helper geometry (eye spheres, teeth, hair cap, joint cubes) that a
Mask modifier hides; here the helpers are deleted outright, keeping only the
centres of the two eyeballs so that `character.py` can set its own eyes in the
sockets, which are left as pits in the skin.

The skin is then reduced region by region with the Decimate modifier, protecting
every vertex outside the region being reduced, because one global ratio would
spend the budget on the fingers and the toes. Decimation can open holes along
UV seams (it left one at the temple in the first attempt), so every pass is
followed by a check for boundary edges and a fill. The rig is MPFB's `game_engine`
skeleton of 53 bones; weights are cut to the four strongest per vertex and
re-normalised, and every vertex group that is not a bone is dropped.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import addon_utils  # noqa: E402
import bmesh  # noqa: E402
import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402

from skipper import character_params as C  # noqa: E402

REGIONS = {
    "head": ("head", "neck_01"),
    "hand": ("hand_", "index_", "middle_", "pinky_", "ring_", "thumb_"),
    "arm": ("clavicle_", "upperarm_", "lowerarm_"),
    "torso": ("spine_", "pelvis"),
    "leg": ("thigh_", "calf_"),
    "foot": ("foot_", "ball_"),
}


def region_of(bone: str | None) -> str | None:
    for region, prefixes in REGIONS.items():
        if bone and any(bone.startswith(p) for p in prefixes):
            return region
    return None


def make_human():
    addon_utils.enable("bl_ext.user_default.mpfb", default_set=True)
    from bl_ext.user_default.mpfb.services.humanservice import HumanService
    from bl_ext.user_default.mpfb.services.targetservice import TargetService

    macro = TargetService.get_default_macro_info_dict()
    macro.update(C.BODY_MACRO)
    macro["race"] = {"caucasian": 1.0, "african": 0.0, "asian": 0.0}
    human = HumanService.create_human(macro_detail_dict=macro)
    TargetService.bake_targets(human)
    rig = HumanService.add_builtin_rig(human, "game_engine")
    return human, rig


def group_centroid(obj, name: str) -> Vector:
    gi = obj.vertex_groups[name].index
    pts = [v.co for v in obj.data.vertices if any(g.group == gi for g in v.groups)]
    return sum(pts, Vector()) / len(pts)


def strip_helpers(obj) -> dict:
    """Delete everything but the skin; returns the eyeballs' centres."""
    eyes = {"l": group_centroid(obj, "helper-l-eye"),
            "r": group_centroid(obj, "helper-r-eye")}
    keep = obj.vertex_groups["body"].index
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    layer = bm.verts.layers.deform.active
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if keep not in v[layer]],
                     context="VERTS")
    bm.to_mesh(obj.data)
    bm.free()
    return eyes


def clean_groups(obj, rig) -> None:
    """Keep only bone groups, the strongest four per vertex, normalised."""
    bones = {b.name for b in rig.data.bones}
    names = {g.index: g.name for g in obj.vertex_groups}
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    layer = bm.verts.layers.deform.active
    for v in bm.verts:
        w = [(names[i], x) for i, x in v[layer].items() if names[i] in bones]
        w = sorted(w, key=lambda t: -t[1])[:4]
        total = sum(x for _, x in w) or 1.0
        v[layer].clear()
        for n, x in w:
            v[layer][obj.vertex_groups[n].index] = x / total
    bm.to_mesh(obj.data)
    bm.free()
    for g in list(obj.vertex_groups):
        if g.name not in bones:
            obj.vertex_groups.remove(g)


def dominant_region(obj) -> dict[int, str | None]:
    names = {g.index: g.name for g in obj.vertex_groups}
    out = {}
    for v in obj.data.vertices:
        best = max(v.groups, key=lambda g: g.weight, default=None)
        out[v.index] = region_of(names[best.group]) if best else None
    return out


def tri_count(mesh) -> int:
    return sum(len(p.vertices) - 2 for p in mesh.polygons)


def boundary_edges(mesh) -> int:
    bm = bmesh.new()
    bm.from_mesh(mesh)
    n = sum(1 for e in bm.edges if e.is_boundary)
    bm.free()
    return n


def fill_holes(mesh) -> int:
    bm = bmesh.new()
    bm.from_mesh(mesh)
    edges = [e for e in bm.edges if e.is_boundary]
    if edges:
        bmesh.ops.holes_fill(bm, edges=edges, sides=0)
    bm.to_mesh(mesh)
    bm.free()
    return len(edges)


def reduce_region(obj, region: str, target_tris: int) -> None:
    """Decimate one region to roughly `target_tris`, pinning the rest."""
    regions = dominant_region(obj)
    mesh = obj.data
    inside = sum(
        len(p.vertices) - 2 for p in mesh.polygons
        if sum(regions[i] == region for i in p.vertices) * 2 > len(p.vertices)
    )
    total = tri_count(mesh)
    if inside <= target_tris:
        return
    pin = obj.vertex_groups.new(name="_pin")
    pin.add([i for i, r in regions.items() if r != region], 1.0, "REPLACE")
    mod = obj.modifiers.new("reduce", "DECIMATE")
    mod.decimate_type = "COLLAPSE"
    mod.ratio = (total - inside + target_tris) / total
    mod.vertex_group = "_pin"
    mod.vertex_group_factor = 1.0
    mod.use_collapse_triangulate = True
    mod.use_symmetry = True
    mod.symmetry_axis = "X"
    bpy.context.view_layer.objects.active = obj
    with bpy.context.temp_override(object=obj, active_object=obj):
        bpy.ops.object.modifier_apply(modifier="reduce")
    obj.vertex_groups.remove(obj.vertex_groups["_pin"])
    holes = fill_holes(obj.data)
    print(f"[body] {region:<6} {inside:>6} -> target {target_tris:>5}; mesh now "
          f"{tri_count(obj.data)} tris, {holes} boundary edges filled")


def reduce_all(obj, target_tris: int) -> None:
    """A last, unpinned pass for the triangles no region claimed (seams, toes)."""
    total = tri_count(obj.data)
    if total <= target_tris:
        return
    mod = obj.modifiers.new("reduce", "DECIMATE")
    mod.decimate_type = "COLLAPSE"
    mod.ratio = target_tris / total
    mod.use_collapse_triangulate = True
    mod.use_symmetry = True
    mod.symmetry_axis = "X"
    with bpy.context.temp_override(object=obj, active_object=obj):
        bpy.ops.object.modifier_apply(modifier="reduce")
    holes = fill_holes(obj.data)
    print(f"[body] all    {total:>6} -> target {target_tris:>5}; mesh now "
          f"{tri_count(obj.data)} tris, {holes} boundary edges filled")


def main() -> int:
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    project = os.getcwd()
    for i, tok in enumerate(args):
        if tok == "--project":
            project = os.path.abspath(args[i + 1])

    human, rig = make_human()
    eyes = strip_helpers(human)
    human.modifiers.clear()
    clean_groups(human, rig)
    print(f"[body] skin {len(human.data.vertices)} vertices, "
          f"{tri_count(human.data)} triangles")

    # Triangulate first so that the reduced counts are triangle counts.
    bm = bmesh.new()
    bm.from_mesh(human.data)
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    bm.to_mesh(human.data)
    bm.free()

    for region, target in C.BODY_BASE_TRIS.items():
        reduce_region(human, region, target)
    reduce_all(human, sum(C.BODY_BASE_TRIS.values()))
    clean_groups(human, rig)
    print(f"[body] base {len(human.data.vertices)} vertices, "
          f"{tri_count(human.data)} triangles, "
          f"{boundary_edges(human.data)} boundary edges")

    human.name = "body"
    human.data.name = "body"
    for side, p in eyes.items():
        e = bpy.data.objects.new(f"eye_{side}", None)
        e.location = p
        bpy.context.scene.collection.objects.link(e)
    for obj in list(bpy.data.objects):
        if obj.name not in ("body", "Human.rig", "eye_l", "eye_r"):
            bpy.data.objects.remove(obj, do_unlink=True)
    rig.name = "armature"
    human.parent = rig
    modifier = human.modifiers.new("Armature", "ARMATURE")
    modifier.object = rig

    out = os.path.join(project, "blender", "skipper", "refs", "body-base.glb")
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.export_scene.gltf(
        filepath=out, export_format="GLB", use_selection=True, export_yup=True,
        export_apply=False, export_skins=True, export_def_bones=False,
        export_normals=False, export_materials="NONE", export_animations=False,
        export_image_format="NONE", export_cameras=False, export_lights=False,
    )
    print(f"[body] wrote {out} ({os.path.getsize(out) / 1024:.0f} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
