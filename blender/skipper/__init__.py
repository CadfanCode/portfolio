"""
The SkepparKlar yacht: a ~9.5 m wheel-steered cruiser, built for the skipper
easter egg. `build(collection)` makes every yacht node and returns them by name;
`export.write_glb` ships them. See `README.md` in this directory.

Only the hull, deck, coachroof, cockpit and logo are built so far; the rig,
sails and rails come in a later task and will be added to this dictionary.
"""

import bpy

from skipper import deck, hull, materials, paint

NODE_NAMES = ["hull", "deck", "cockpit", "mask_lid", "hull_logo_port", "hull_logo_stbd"]


def build(collection: bpy.types.Collection) -> dict[str, bpy.types.Object]:
    built = {"hull": hull.build(collection)}
    built.update(deck.build(collection))
    built.update(hull.build_logo(collection))

    solid = [built["hull"], built["deck"], built["cockpit"]]
    paint.bake(solid, occluders=solid)
    materials.apply(built)
    return {name: built[name] for name in NODE_NAMES}


def build_target(project: str) -> int:
    """`build.py --target skipper`: build the yacht, save the .blend, export the GLB."""
    import os

    from lib.mesh import reset_scene
    from skipper import export

    blend_path = os.path.join(project, "blender", "skipper-yacht.blend")
    glb_path = os.path.join(project, "src", "assets", "models", "skipper", "yacht-hi.glb")

    print(f"[build] project   {project}")
    print("[build] modelling the SkepparKlar yacht")
    built = build(reset_scene())

    total = 0
    for name, obj in built.items():
        obj.data.calc_loop_triangles()
        tris = len(obj.data.loop_triangles)
        total += tris
        print(f"[build] {name:<17} {tris} triangles")
    print(f"[build] {'total':<17} {total} triangles")

    bpy.ops.wm.save_as_mainfile(filepath=blend_path)
    print(f"[build] wrote     {blend_path}")
    size = export.write_glb(list(built.values()), glb_path)
    print(f"[build] wrote     {glb_path} ({size / 1024:.0f} KB)")
    return 0
