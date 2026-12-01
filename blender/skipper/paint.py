"""
Livery and baked ambient occlusion, both carried in vertex colours.

The yacht is one material -- white PBR, multiplied by a per-corner colour -- so
that the whole boat is a handful of draw calls and the livery costs no texture.
Stripes, windows, teak and the yellow sheer line are all *faces coloured by
class*: each builder tags its faces with a palette key as it makes them, and
`bake` turns the tags into colours. Because faces are coloured whole, the edges
are crisp however coarse the mesh, provided the loft puts a ring where an edge is
wanted -- which the hull and coachroof do deliberately.

Ambient occlusion is baked in the same pass. The design document is explicit that
sun shadows will not reach the yacht (it is a far background object and shadow
cascades there are wasted), so contact darkening under the coachroof, in the
well and along the toerail has to be in the geometry. Each vertex fires a
cosine-weighted fan of rays against a BVH of the whole yacht and the unoccluded
fraction multiplies the paint. It is cheap, it is exact enough at fourteen
metres, and it means the cockpit reads as a well and not as a painted outline.

Colours are written to the colour attribute in linear space, converted from the
sRGB hex in `yacht_params.PALETTE`, because glTF's COLOR_0 is linear and the
brand hex values have to come out as written.
"""

import random
from math import cos, pi, sin, sqrt

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from skipper import lod
from skipper import yacht_params as P

COLOUR_ATTRIBUTE = "Col"
TAG_ATTRIBUTE = "paint"
_KEYS = list(P.PALETTE)


def _srgb_to_linear(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def linear_colour(key: str) -> tuple[float, float, float, float]:
    hex_ = P.PALETTE[key].lstrip("#")
    r, g, b = (int(hex_[i : i + 2], 16) / 255.0 for i in (0, 2, 4))
    return (_srgb_to_linear(r), _srgb_to_linear(g), _srgb_to_linear(b), 1.0)


def tag(obj: bpy.types.Object, classify) -> None:
    """Tag every face with a palette key.

    `classify(centre, normal)` receives the face centre and normal as Vectors and
    returns a key of `PALETTE`. Tags live in an integer face attribute so they
    survive joins and mirrors, which is why geometry is tagged *after* it is
    mirrored rather than before.
    """
    mesh = obj.data
    if TAG_ATTRIBUTE not in mesh.attributes:
        mesh.attributes.new(TAG_ATTRIBUTE, "INT", "FACE")
    attribute = mesh.attributes[TAG_ATTRIBUTE]

    bm = bmesh.new()
    bm.from_mesh(mesh)
    bm.normal_update()
    values = [
        _KEYS.index(classify(f.calc_center_median(), f.normal.copy())) for f in bm.faces
    ]
    bm.free()
    attribute.data.foreach_set("value", values)


def _hemisphere(rng: random.Random, count: int) -> list[tuple[float, float, float]]:
    """Cosine-weighted directions about +Z, stratified so few rays still cover it."""
    out = []
    side = max(1, int(sqrt(count)))
    for i in range(side):
        for j in range(side):
            u = (i + rng.random()) / side
            v = (j + rng.random()) / side
            r = sqrt(u)
            phi = 2 * pi * v
            out.append((r * cos(phi), r * sin(phi), sqrt(max(0.0, 1.0 - u))))
    return out


def bake(
    objs: list[bpy.types.Object],
    occluders: list[bpy.types.Object],
    ao: bool = True,
) -> None:
    """Write paint * ambient occlusion into a per-corner colour attribute.

    `occluders` is the geometry rays can hit, which is every yacht part that is
    solid: the hull, the deck and the cockpit, but not the logo decals nor the
    mask lid. The seed is fixed so a rebuild is byte-identical. Thin things --
    wire, rails, spars, the wheel -- are painted without occlusion (`ao=False`):
    a vertex on a 9 mm rope is "occluded" by its own neighbours, and the result
    is a black line, not contact shading.
    """
    rng = random.Random(77)
    fan = _hemisphere(rng, lod.current().ao_rays)

    verts: list[Vector] = []
    tris: list[tuple[int, int, int]] = []
    for obj in occluders:
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        bmesh.ops.triangulate(bm, faces=bm.faces)
        base = len(verts)
        index = {v.index: base + k for k, v in enumerate(bm.verts)}
        verts.extend(obj.matrix_world @ v.co for v in bm.verts)
        tris.extend(tuple(index[v.index] for v in f.verts) for f in bm.faces)
        bm.free()
    tree = BVHTree.FromPolygons([tuple(v) for v in verts], tris) if ao else None

    for obj in objs:
        mesh = obj.data
        if COLOUR_ATTRIBUTE in mesh.color_attributes:
            mesh.color_attributes.remove(mesh.color_attributes[COLOUR_ATTRIBUTE])
        colours = mesh.color_attributes.new(COLOUR_ATTRIBUTE, "FLOAT_COLOR", "CORNER")
        mesh.color_attributes.active_color = colours
        mesh.color_attributes.render_color_index = list(mesh.color_attributes).index(
            colours
        )

        tags = mesh.attributes[TAG_ATTRIBUTE].data
        occlusion: dict[int, float] = {}

        values = []
        for loop in mesh.loops:
            vi = loop.vertex_index
            if vi not in occlusion:
                co = mesh.vertices[vi].co
                n = mesh.vertices[vi].normal
                occlusion[vi] = _occlusion(tree, co, n, fan) if ao else 1.0
            values.append(occlusion[vi])

        out = []
        for poly in mesh.polygons:
            base = linear_colour(_KEYS[tags[poly.index].value])
            for li in poly.loop_indices:
                shade = values[li]
                out.extend((base[0] * shade, base[1] * shade, base[2] * shade, 1.0))
        colours.data.foreach_set("color", out)


def _occlusion(tree, co: Vector, normal: Vector, fan) -> float:
    n = normal.normalized()
    helper = Vector((0, 0, 1)) if abs(n.z) < 0.9 else Vector((1, 0, 0))
    t = n.cross(helper).normalized()
    b = n.cross(t)
    origin = co + n * 0.015

    hits = 0
    for x, y, z in fan:
        direction = t * x + b * y + n * z
        hit = tree.ray_cast(origin, direction, P.AO_DISTANCE)
        if hit[0] is not None:
            hits += 1
    return 1.0 - P.AO_STRENGTH * hits / len(fan)
