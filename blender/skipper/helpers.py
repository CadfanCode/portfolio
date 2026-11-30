"""
Small geometry helpers specific to the skipper's yacht.

Operations the Maxi pipeline in `lib/` never needed. They live here rather than
in `lib/` because the Maxi build must stay byte-for-byte untouched.
`orient_by_probe` turns an open or non-convex strip the right way round by asking
one face; `lathe` revolves a (radius, height) profile into rings; `loft` skins
rings into quads while tagging each with a palette key, which is how every piece
of the yacht gets its colour (see `paint.py`); `tube`, `box` and `disc` are the
three solids that rails, spars, winches and cleats are made of, each tagged whole.
"""

from math import cos, pi, sin

import bmesh
import bpy
from mathutils import Vector

from lib import mesh as lib_mesh
from lib.sweep import sweep_rings
from skipper import lod, paint
from skipper import yacht_params as P

_KEYS = list(P.PALETTE)


def orient_by_probe(
    obj: bpy.types.Object, point: tuple, expected_normal: tuple
) -> None:
    """Make an open or non-convex surface face the right way, by asking one face.

    `recalc_normals` guesses the outside of a closed solid and `face_towards`
    sums a flat sheet; neither is right for a strip that wraps round a solid with
    a step in it -- a cockpit bench and its coaming, say, whose faces point up,
    toward the centreline and outboard in turn. Every face on it is consistent
    with its neighbours once `recalc_face_normals` has run, so the whole surface
    is right or wrong together, and one face settles which. This finds the face
    nearest `point` and flips everything if its normal disagrees with
    `expected_normal`.
    """
    from mathutils import Vector

    probe = Vector(point)
    expected = Vector(expected_normal)

    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()

    nearest = min(bm.faces, key=lambda f: (f.calc_center_median() - probe).length)
    if nearest.normal.dot(expected) < 0.0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces)

    bm.to_mesh(obj.data)
    bm.free()


def lathe(
    profile: list[tuple[float, float]],
    centre: tuple[float, float],
    count: int = 20,
) -> list[list[tuple[float, float, float]]]:
    """Revolve a (radius, height) profile about a vertical axis, as rings.

    Returns one ring of `count` points per profile entry, ready for
    `mesh.grid_to_mesh(..., close_rings=True)`. A radius of zero collapses the
    ring to a pole, which the weld pass in `grid_to_mesh` turns into a proper
    apex. Used for the wheel pedestal and anything else round and upright.
    """
    from math import cos, pi, sin

    cx, cy = centre
    return [
        [
            (cx + r * cos(2 * pi * i / count), cy + r * sin(2 * pi * i / count), z)
            for i in range(count)
        ]
        for (r, z) in profile
    ]


def loft(
    name: str,
    rings,
    collection,
    tag=lambda i, j: "white",
    *,
    closed: bool = False,
    caps: tuple[bool, bool] = (False, False),
    cap_key: str = "white",
    cap_extra: tuple[list, list] = ([], []),
    skip=None,
) -> bpy.types.Object:
    """Skin rings into quads, tagging each with `tag(ring_index, point_index)`.

    Unlike `lib.mesh.grid_to_mesh` this carries the palette tag through, and can
    close either end of the loft with an n-gon. Vertices are not welded here, only
    by the caller, so ring indices stay meaningful while the tags are assigned.
    `cap_extra` closes a half-section down to its floor, so the cap is a simple
    polygon rather than one that folds across itself.
    """
    bm = bmesh.new()
    layer = bm.faces.layers.int.new(paint.TAG_ATTRIBUTE)
    verts = [[bm.verts.new(p) for p in ring] for ring in rings]
    width = len(rings[0])
    span = width if closed else width - 1

    for i in range(len(rings) - 1):
        for j in range(span):
            if skip is not None and skip(i, j):
                continue
            k = (j + 1) % width
            try:
                face = bm.faces.new(
                    (verts[i][j], verts[i][k], verts[i + 1][k], verts[i + 1][j])
                )
            except ValueError:
                continue
            face[layer] = _KEYS.index(tag(i, j))

    for flag, ring, extra in zip(caps, (verts[0], verts[-1]), cap_extra):
        if flag:
            try:
                face = bm.faces.new(ring + [bm.verts.new(p) for p in extra])
                face[layer] = _KEYS.index(cap_key)
            except ValueError:
                pass

    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    return obj


def tube(
    name: str,
    path: list[tuple[float, float, float]],
    radius,
    collection,
    key: str,
    *,
    sides: int | None = None,
    caps: bool = True,
) -> bpy.types.Object:
    """A round bar along `path`, one palette key, closed at both ends.

    `radius` is a number or a function of the fraction along the path, for the
    taper of a spoke or a mast. `sides` defaults to the level of detail's.
    """
    n = sides or lod.current().sides
    count = len(path)
    section = [(cos(2 * pi * i / n), sin(2 * pi * i / n)) for i in range(n)]
    rings = sweep_rings(section, path)
    if callable(radius):
        # sweep_rings made unit rings about each path point; scale them.
        fixed = []
        for k, (ring, centre) in enumerate(zip(rings, path)):
            r = radius(k / max(count - 1, 1))
            c = Vector(centre)
            fixed.append([tuple(c + (Vector(p) - c) * r) for p in ring])
        rings = fixed
    else:
        fixed = []
        for ring, centre in zip(rings, path):
            c = Vector(centre)
            fixed.append([tuple(c + (Vector(p) - c) * radius) for p in ring])
        rings = fixed
    obj = loft(
        name, rings, collection, lambda i, j: key, closed=True, caps=(caps, caps),
        cap_key=key,
    )
    lib_mesh.recalc_normals(obj)
    return obj


def box(
    name: str, lo: tuple, hi: tuple, collection, key: str
) -> bpy.types.Object:
    """An axis-aligned box between two corners, one palette key."""
    (x0, y0, z0), (x1, y1, z1) = lo, hi
    rings = [
        [(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)],
        [(x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1)],
    ]
    obj = loft(
        name, rings, collection, lambda i, j: key, closed=True, caps=(True, True),
        cap_key=key,
    )
    lib_mesh.recalc_normals(obj)
    return obj


def disc(
    name: str,
    centre: tuple[float, float, float],
    radius: float,
    height: float,
    collection,
    key: str,
    sides: int | None = None,
) -> bpy.types.Object:
    """An upright cylinder standing on `centre`, one palette key."""
    cx, cy, cz = centre
    return tube(
        name, [(cx, cy, cz), (cx, cy, cz + height)], radius, collection, key,
        sides=sides,
    )


def join_all(parts: list[bpy.types.Object], name: str) -> bpy.types.Object:
    """Join tagged parts into one mesh, welding nothing."""
    return lib_mesh.join(parts, name)
