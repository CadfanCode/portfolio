"""
Small geometry helpers specific to the skipper's yacht.

Two operations the Maxi pipeline in `lib/` never needed. They live here rather
than in `lib/` because the Maxi build must stay byte-for-byte untouched.
`orient_by_probe` turns an open or non-convex strip the right way round by asking
one face; `lathe` revolves a (radius, height) profile into rings.
"""

import bmesh
import bpy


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
