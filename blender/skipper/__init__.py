"""
The SkepparKlar yacht: a ~9.5 m wheel-steered sloop, built for the skipper easter
egg. `build(collection)` makes every yacht node and returns them by name;
`export.write_glb` ships them, twice: `yacht-hi.glb` for desktop and `yacht-lo.glb`
for phones, the same boat at two resolutions (see `lod.py`). See `README.md` in
this directory.
"""

import bpy

from skipper import deck, fittings, hull, lod, materials, paint, rig, sails

NODE_NAMES = [
    "hull", "deck", "cockpit", "mask_lid", "hull_logo_port", "hull_logo_stbd",
    "mainsail_port", "mainsail_stbd", "jib_port", "jib_stbd",
    "rig", "boom", "fittings", "wheel",
]


def build(collection: bpy.types.Collection) -> dict[str, bpy.types.Object]:
    built = {"hull": hull.build(collection)}
    built.update(deck.build(collection))
    built.update(hull.build_logo(collection))
    built.update(fittings.build(collection))
    built.update(rig.build(collection))
    built.update(sails.build(collection))

    solid = [built["hull"], built["deck"], built["cockpit"]]
    paint.bake(solid, occluders=solid)
    # Thin things get paint without occlusion; see `paint.bake`.
    thin = [built["rig"], built["boom"], built["fittings"], built["wheel"]]
    paint.bake(thin, occluders=[], ao=False)
    materials.apply(built)
    return {name: built[name] for name in NODE_NAMES}


def triangle_counts(built: dict[str, bpy.types.Object]) -> dict[str, int]:
    counts = {}
    for name, obj in built.items():
        obj.data.calc_loop_triangles()
        counts[name] = len(obj.data.loop_triangles)
    return counts


def build_target(project: str) -> int:
    """`build.py --target skipper`: build both levels, save the .blend, export GLBs."""
    import os

    from lib.mesh import reset_scene
    from skipper import export

    blend_path = os.path.join(project, "blender", "skipper-yacht.blend")
    out_dir = os.path.join(project, "src", "assets", "models", "skipper")

    print(f"[build] project   {project}")
    for detail in (lod.HI, lod.LO):
        lod.select(detail)
        print(f"[build] modelling the SkepparKlar yacht ({detail.name})")
        built = build(reset_scene())

        counts = triangle_counts(built)
        for name, tris in counts.items():
            print(f"[build] {name:<17} {tris} triangles")
        print(f"[build] {'total':<17} {sum(counts.values())} triangles")

        if detail is lod.HI:
            bpy.ops.wm.save_as_mainfile(filepath=blend_path)
            print(f"[build] wrote     {blend_path}")
        glb_path = os.path.join(out_dir, f"yacht-{detail.name}.glb")
        size = export.write_glb(export.join_for_export(built), glb_path)
        print(f"[build] wrote     {glb_path} ({size / 1024:.0f} KB)")
    lod.select(lod.HI)
    from skipper import character

    return character.build_target(project)
