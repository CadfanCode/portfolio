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

import ctypes
import os

import bpy

MESHOPT_LIBRARY = "/app/blender/lib/libmeshoptimizer.so"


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
    return os.path.getsize(path)
