"""
The yacht's three materials.

One is the livery: a white Principled BSDF multiplied by the per-corner colour
`paint.bake` wrote, so every painted surface on the boat is one material and
the stripes, windows, teak and baked occlusion cost no texture memory at all.
One is the logo, an alpha-blended decal. One is the lid's, which the app swaps
for a depth-only material and which exists here so the node is not unlit grey.
The fourth is the sail cloth: a small generated weave-and-seam tile, with a little
emission so a sail with the sun behind it glows as cloth does instead of going
black. The logo material is shared by the hull and the sails, so the same image
is in memory once.

The logo is resampled in numpy rather than with Blender's own image scaler. The
captured PNG is 2631 px wide and the texture budget is 1024; Blender scales
straight-alpha images without premultiplying, which pulls the transparent
background's black into every glyph edge as a dark halo. Averaging in
premultiplied space and dividing back out leaves the edges the colour they were.
"""

import os

import bpy
import numpy as np

from skipper import lod, paint, textures
from skipper import yacht_params as P

HERE = os.path.dirname(os.path.abspath(__file__))
LOGO_PATH = os.path.join(HERE, "refs", "skepparklar-logo.png")


def _area_resample(a: np.ndarray, axis: int, n: int) -> np.ndarray:
    """Box-filter `a` to `n` samples along `axis`, exact for fractional ratios."""
    length = a.shape[axis]
    c = np.cumsum(a, axis=axis, dtype=np.float64)
    pad = [(0, 0)] * a.ndim
    pad[axis] = (1, 0)
    c = np.pad(c, pad)
    edges = np.linspace(0.0, length, n + 1)
    lo = np.floor(edges).astype(int)
    hi = np.minimum(lo + 1, length)
    frac = (edges - lo).reshape([-1 if i == axis else 1 for i in range(a.ndim)])
    integral = np.take(c, lo, axis=axis) * (1 - frac) + np.take(c, hi, axis=axis) * frac
    return np.diff(integral, axis=axis) * (n / length)


def load_logo() -> bpy.types.Image:
    """The captured PNG, premultiplied-resampled to the texture budget and packed."""
    src = bpy.data.images.load(LOGO_PATH)
    w, h = src.size
    px = np.empty(w * h * 4, dtype=np.float32)
    src.pixels.foreach_get(px)
    px = px.reshape(h, w, 4)
    bpy.data.images.remove(src)

    new_w = lod.current().logo_px
    new_h = max(1, round(h * new_w / w))
    premult = px.copy()
    premult[..., :3] *= premult[..., 3:4]
    out = _area_resample(_area_resample(premult, 1, new_w), 0, new_h).astype(np.float32)
    alpha = out[..., 3:4]
    rgb = np.where(alpha > 1e-4, out[..., :3] / np.maximum(alpha, 1e-4), 1.0)
    out = np.concatenate([np.clip(rgb, 0, 1), np.clip(alpha, 0, 1)], axis=-1)

    image = bpy.data.images.new("skepparklar_logo", new_w, new_h, alpha=True)
    image.colorspace_settings.name = "sRGB"
    image.alpha_mode = "STRAIGHT"
    image.pixels.foreach_set(np.ascontiguousarray(out).ravel())
    image.pack()
    return image


def _material(name: str) -> tuple[bpy.types.Material, bpy.types.Node]:
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.use_backface_culling = True
    return m, m.node_tree.nodes["Principled BSDF"]


def livery() -> bpy.types.Material:
    m, bsdf = _material("yacht_paint")
    tree = m.node_tree
    colour = tree.nodes.new("ShaderNodeVertexColor")
    colour.layer_name = paint.COLOUR_ATTRIBUTE
    tree.links.new(colour.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.42
    bsdf.inputs["Metallic"].default_value = 0.0
    return m


def logo(image: bpy.types.Image) -> bpy.types.Material:
    m, bsdf = _material("yacht_logo")
    tree = m.node_tree
    tex = tree.nodes.new("ShaderNodeTexImage")
    tex.image = image
    tex.interpolation = "Linear"
    tex.extension = "CLIP"
    tree.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    tree.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
    bsdf.inputs["Roughness"].default_value = 0.42
    if hasattr(m, "surface_render_method"):
        m.surface_render_method = "BLENDED"
    if hasattr(m, "blend_method"):
        m.blend_method = "BLEND"
    return m


def mask() -> bpy.types.Material:
    m, bsdf = _material("yacht_mask")
    bsdf.inputs["Base Color"].default_value = (0.0, 0.0, 0.0, 1.0)
    return m


def cloth_image() -> bpy.types.Image:
    px = lod.current().cloth_px
    image = bpy.data.images.new("sail_cloth", px, px, alpha=False)
    image.colorspace_settings.name = "sRGB"
    image.pixels.foreach_set(np.ascontiguousarray(textures.sail_cloth(px)).ravel())
    image.pack()
    return image


def sail() -> bpy.types.Material:
    m, bsdf = _material("yacht_sail")
    tree = m.node_tree
    tex = tree.nodes.new("ShaderNodeTexImage")
    tex.image = cloth_image()
    tex.interpolation = "Linear"
    tex.extension = "REPEAT"
    tree.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.9
    bsdf.inputs["Emission Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    bsdf.inputs["Emission Strength"].default_value = 0.14
    return m


SAIL_NODES = ("mainsail_port", "mainsail_stbd", "jib_port", "jib_stbd")


def apply(built: dict[str, bpy.types.Object]) -> None:
    paint_m, logo_m, mask_m = livery(), logo(load_logo()), mask()
    sail_m = sail()
    for name, obj in built.items():
        # Clearing the slots resets every face's material index; keep them.
        slots = [p.material_index for p in obj.data.polygons]
        obj.data.materials.clear()
        if name.startswith("hull_logo"):
            obj.data.materials.append(logo_m)
        elif name == "mask_lid":
            obj.data.materials.append(mask_m)
        elif name in SAIL_NODES:
            # Slot 0 is the cloth, slot 1 the logo decal (see sails.py).
            obj.data.materials.append(sail_m)
            obj.data.materials.append(logo_m)
        else:
            obj.data.materials.append(paint_m)
        if name in SAIL_NODES:
            obj.data.polygons.foreach_set("material_index", slots)
