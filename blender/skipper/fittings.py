"""
Deck hardware, and the steering wheel.

Everything here is made of tubes, boxes and short cylinders tagged with palette
keys (see `helpers.py`), and merges into one mesh named `fittings` that shares the
yacht's one paint material. The exception is the wheel, which turns: it is its own
node, built in a frame of its own with the rim in the local XY plane and the axle
along local Z, then placed and tilted as an object transform. The app spins it by
rotating the node about its local Z, so no pivot arithmetic is needed there.

In glTF the node's local Z is the axle and the rim lies in its XY plane.
The wheel's pose is the contract with the skipper task. Its centre is
`P.WHEEL_CENTRE` and its axle points aft and 15 degrees up; the pedestal is just
forward of it and the helmsman's feet are 0.33 m abaft the centre, on the sole.
`wheel_pose()` states both in one place so the README and `verify.py` quote the
same numbers the geometry was built from.

The lifelines, pulpit and pushpit follow the deck's own surface, asked of
`deck.deck_z`, so they stand on the deck wherever the sheer and beam curves put it.
"""

from math import atan2, cos, degrees, pi, radians, sin

import bpy
from mathutils import Matrix, Vector

from lib import mesh as lib_mesh
from skipper import deck, helpers, hull, lod
from skipper import yacht_params as P
from skipper.helpers import box, disc, loft, tube


def deck_pt(x: float, y: float, dz: float = 0.0) -> tuple[float, float, float]:
    return (x, y, deck.deck_z(x, y) + dz)


# ---------------------------------------------------------------------------
# The wheel
# ---------------------------------------------------------------------------


def wheel_pose() -> dict:
    """Where the wheel is, in Blender axes and in glTF axes (x, y up, z aft)."""
    tilt = radians(P.WHEEL_TILT_DEG)
    cx, cy, cz = P.WHEEL_CENTRE
    axis = (0.0, -cos(tilt), sin(tilt))
    return {
        "centre_blender": (cx, cy, cz),
        "centre_gltf": (cx, cz, -cy),
        "axis_blender": axis,
        "axis_gltf": (axis[0], axis[2], -axis[1]),
        "rotation_x_deg": -P.WHEEL_TILT_DEG,
        # In Blender the mesh's axle is local -Y (see `build_wheel`).
        "axle_local_blender": (0.0, -1.0, 0.0),
    }


def _torus(name, radius, tube_r, segments, sides, key, col):
    rings = []
    for i in range(segments + 1):
        a = 2 * pi * (i % segments) / segments
        ring = []
        for k in range(sides):
            phi = 2 * pi * k / sides
            rr = radius + tube_r * cos(phi)
            ring.append((rr * cos(a), rr * sin(a), tube_r * sin(phi)))
        rings.append(ring)
    obj = loft(name, rings, col, lambda i, j: key, closed=True)
    lib_mesh.weld(obj)
    lib_mesh.recalc_normals(obj)
    return obj


def build_wheel(collection) -> bpy.types.Object:
    """A spoked wheel about local Z: teak rim, steel spokes and hub, teak handles."""
    detail = lod.current()
    r = P.WHEEL_RIM_RADIUS
    parts = [
        _torus("_rim", r, P.WHEEL_RIM_TUBE, detail.wheel_segments, detail.sides, "teak",
               collection),
        disc("_hub", (0.0, 0.0, -0.035), 0.06, 0.07, collection, "steel",
             sides=max(detail.sides, 6)),
        # The axle, from the pedestal head at the wheel's back to the hub.
        tube("_axle", [(0.0, 0.0, -0.24), (0.0, 0.0, -0.03)], 0.024, collection,
             "steel", sides=max(detail.sides, 6)),
    ]
    spokes = P.WHEEL_SPOKES
    for k in range(spokes):
        a = 2 * pi * k / spokes + pi / spokes
        ca, sa = cos(a), sin(a)
        inner = (0.05 * ca, 0.05 * sa, 0.0)
        outer = ((r - 0.01) * ca, (r - 0.01) * sa, 0.0)
        parts.append(
            tube(f"_spoke{k}", [inner, outer], 0.0085, collection, "steel",
                 sides=max(4, detail.sides // 2 + 2))
        )
        if detail.fine_fittings:
            parts.append(
                tube(f"_handle{k}",
                     [((r + 0.005) * ca, (r + 0.005) * sa, 0.0),
                      ((r + P.WHEEL_HANDLE) * ca, (r + P.WHEEL_HANDLE) * sa, 0.0)],
                     0.0135, collection, "teak", sides=6)
            )
    wheel = lib_mesh.join(parts, "wheel")
    lib_mesh.shade_smooth(wheel, sharp_above_degrees=50.0)
    # The exporter turns Blender's Z-up local frame into glTF's Y-up one vertex by
    # vertex, so a mesh authored with its axle on Blender-local Z would come out
    # with the axle on glTF-local Y. Rotating the mesh a quarter turn about X puts
    # the axle on Blender-local -Y, which is glTF-local +Z, and the rim in glTF's
    # local XY plane. The object itself then carries only the tilt.
    wheel.data.transform(Matrix.Rotation(radians(90.0), 4, "X"))
    wheel.location = P.WHEEL_CENTRE
    wheel.rotation_euler = (-radians(P.WHEEL_TILT_DEG), 0.0, 0.0)
    return wheel


# ---------------------------------------------------------------------------
# Rails
# ---------------------------------------------------------------------------


def _side_x(y: float, inset: float) -> float:
    return max(hull.half_beam_sheer(y) - inset, 0.04)


def _pulpit(collection) -> list:
    out = []
    ys = [3.20, 3.60, 3.95, 4.18, 4.34]
    for dz in (P.LIFELINE_HEIGHT[1], 0.5 * P.LIFELINE_HEIGHT[1]):
        side = [deck_pt(_side_x(y, 0.10), y, dz) for y in ys]
        path = side + [deck_pt(-x, y, dz) for (x, y, _) in reversed(side)]
        out.append(tube("_pulpit", path, 0.0125, collection, "steel", sides=6))
    for y in (3.20, 4.0):
        x = _side_x(y, 0.10)
        for sx in (-1, 1):
            out.append(
                tube("_pulpit_leg", [deck_pt(sx * x, y, -0.01),
                                     deck_pt(sx * x, y, P.LIFELINE_HEIGHT[1])],
                     0.0125, collection, "steel", sides=6)
            )
    return out


def _pushpit(collection) -> list:
    out = []
    y_stern = P.TRANSOM_Y + 0.13
    ys = [-3.50, -3.85, -4.10, -4.24]
    for dz in (P.LIFELINE_HEIGHT[1], 0.5 * P.LIFELINE_HEIGHT[1]):
        side = [deck_pt(_side_x(y, 0.09), y, dz) for y in ys]
        side.append(deck_pt(_side_x(y_stern, 0.14), y_stern, dz))
        path = side + [deck_pt(-x, y, dz) for (x, y, _) in reversed(side)]
        out.append(tube("_pushpit", path, 0.0125, collection, "steel", sides=6))
    for y in (-3.50, -4.10):
        x = _side_x(y, 0.09)
        for sx in (-1, 1):
            out.append(
                tube("_pushpit_leg", [deck_pt(sx * x, y, -0.01),
                                      deck_pt(sx * x, y, P.LIFELINE_HEIGHT[1])],
                     0.0125, collection, "steel", sides=6)
            )
    return out


def lifeline_stations() -> list[float]:
    """Stanchion positions along each side, from the pulpit's leg to the pushpit's."""
    ys = [3.20]
    y = 3.20 - P.STANCHION_SPACING
    while y > -3.45:
        ys.append(round(y, 3))
        y -= P.STANCHION_SPACING
    ys.append(-3.50)
    return ys


def _lifelines(collection) -> list:
    out = []
    ys = lifeline_stations()
    for sx in (-1, 1):
        for dz in P.LIFELINE_HEIGHT:
            path = [
                deck_pt(sx * _side_x(y, 0.09 if y < 0 else 0.10), y, dz) for y in ys
            ]
            out.append(
                tube("_lifeline", path, P.WIRE_RADIUS, collection, "wire", sides=4)
            )
        sides = 5 if lod.current().fine_fittings else 4
        for y in ys[1:-1]:
            x = sx * _side_x(y, 0.09)
            out.append(
                tube("_stanchion", [deck_pt(x, y, -0.01),
                                    deck_pt(x, y, P.LIFELINE_HEIGHT[1] + 0.01)],
                     0.0115, collection, "steel", sides=sides)
            )
    return out


# ---------------------------------------------------------------------------
# Winches, cleats, tracks, rails on the coachroof
# ---------------------------------------------------------------------------


def winch_positions() -> dict[str, list[tuple[float, float, float]]]:
    """Winch bases: two primaries on the coamings, two halyard winches on the roof."""
    y = -1.95
    xp = deck.x_inner(y) + 0.5 * P.COAMING_WIDTH
    zp = deck.coaming_top(y)
    yh = -0.62
    zh = deck.roof_z(0.62, yh)
    return {
        "primary": [(-xp, y, zp), (xp, y, zp)],
        "halyard": [(-0.62, yh, zh), (0.62, yh, zh)],
    }


def _winch(base, scale, collection) -> list:
    x, y, z = base
    return [
        disc("_winch_base", (x, y, z - 0.01), 0.075 * scale, 0.035, collection,
             "steel", 10),
        disc("_winch_drum", (x, y, z + 0.02), 0.052 * scale, 0.085 * scale, collection,
             "alu", 10),
        disc("_winch_cap", (x, y, z + 0.02 + 0.085 * scale), 0.06 * scale, 0.02,
             collection, "navy", 10),
    ]


def _winches(collection) -> list:
    out = []
    pos = winch_positions()
    for b in pos["primary"]:
        out += _winch(b, 1.0, collection)
    for b in pos["halyard"]:
        out += _winch(b, 0.8, collection)
    return out


def _cleat(x, y, z, yaw_deg, collection):
    a = radians(yaw_deg)
    dx, dy = sin(a) * 0.07, cos(a) * 0.07
    return [
        tube("_cleat", [(x - dx, y - dy, z + 0.03), (x + dx, y + dy, z + 0.03)], 0.012,
             collection, "steel", sides=4),
        tube("_cleat_post", [(x, y, z - 0.005), (x, y, z + 0.03)], 0.015, collection,
             "steel", sides=4),
    ]


def _cleats(collection) -> list:
    out = []
    for sx in (-1, 1):
        for y in (3.55, 0.9, -3.9):
            x = sx * _side_x(y, 0.13)
            ang = degrees(atan2(hull_slope(y), 1.0))
            out += _cleat(x, y, deck.deck_z(x, y), ang * sx, collection)
    return out


def hull_slope(y: float) -> float:
    """Rate of change of half-beam: how the deck edge runs at this station."""
    d = 0.05
    return (hull.half_beam_sheer(y + d) - hull.half_beam_sheer(y - d)) / (2 * d)


def _tracks(collection) -> list:
    out = []
    for sx in (-1, 1):
        ys = (-0.5, 1.3)
        pts = [deck_pt(sx * _side_x(y, 0.26), y, 0.012) for y in ys]
        out.append(tube("_track", pts, 0.012, collection, "steel", sides=4))
        x, _, z = pts[0]
        out.append(box("_car", (x - 0.03, 0.3, z - 0.01), (x + 0.03, 0.42, z + 0.04),
                       collection, "navy"))
    return out


def _grab_rails(collection) -> list:
    out = []
    for sx in (-1, 1):
        ys = [-0.40, 0.0, 0.45, 0.9]
        x = sx * 0.70
        path = [(x, y, deck.roof_z(x, y) + 0.055) for y in ys]
        out.append(tube("_grab", path, 0.0125, collection, "teak", sides=5))
        for y in (ys[0], ys[-1]):
            out.append(tube("_grab_foot", [(x, y, deck.roof_z(x, y) - 0.005),
                                           (x, y, deck.roof_z(x, y) + 0.055)],
                            0.014, collection, "steel", sides=5))
    return out


def _bow_gear(collection) -> list:
    x, y, z = P.STEMHEAD
    return [
        box("_stemhead", (-0.035, y - 0.16, z - 0.045), (0.035, y + 0.17, z + 0.0),
            collection, "steel"),
        box("_roller", (-0.03, y + 0.17, z - 0.07), (0.03, y + 0.20, z + 0.03),
            collection, "steel"),
        # Furler drum: the jib's lower end, above the stemhead.
        disc("_drum", (0.0, y - 0.03, z + 0.01), 0.065, 0.20, collection, "steel", 10),
        disc("_drum_rim", (0.0, y - 0.03, z + 0.01), 0.09, 0.025, collection,
             "navy", 10),
    ]


def _flag(collection) -> list:
    """The Swedish flag on a staff at the starboard quarter, trailing aft to port."""
    x0, y0 = P.FLAGSTAFF_X, P.TRANSOM_Y + 0.07
    z0 = deck.deck_z(x0, y0)
    top = (x0, y0 - 0.08, z0 + 1.0)
    out = [tube("_flagstaff", [(x0, y0, z0 - 0.01), top], 0.009, collection, "teak",
                sides=5)]
    d = Vector((-0.34, -0.94, 0.0)).normalized()
    n = Vector((d.y, -d.x, 0.0))
    length, height = P.FLAG_LENGTH, P.FLAG_LENGTH * 10 / 16
    cols = [0, 2.5, 5, 7, 11.5, 16]
    rows = [0, 2, 4, 6, 8, 10]
    for face_sign in (1, -1):
        rings = []
        for cx in cols:
            s = cx / 16
            amp = 0.03 * s * sin(2 * pi * (1.4 * s))
            ring = []
            for ry in rows:
                p = (Vector(top) + d * (s * length) + n * (amp + face_sign * 0.0015)
                     + Vector((0, 0, -(1.0 - ry / 10) * height - 0.02)))
                ring.append(tuple(p))
            rings.append(ring)

        def tag(i, j):
            mx = 0.5 * (cols[i] + cols[i + 1])
            my = 0.5 * (rows[j] + rows[j + 1])
            return "flag_yellow" if (5 <= mx <= 7 or 4 <= my <= 6) else "flag_blue"

        obj = loft("_flag", rings, collection, tag)
        centre = Vector(top) + d * (0.4 * length) - Vector((0, 0, 0.5 * height))
        helpers.orient_by_probe(obj, tuple(centre), tuple(n * face_sign))
        out.append(obj)
    return out


def build(collection) -> dict[str, bpy.types.Object]:
    detail = lod.current()
    parts = _pulpit(collection) + _pushpit(collection) + _lifelines(collection)
    parts += _winches(collection) + _bow_gear(collection) + _grab_rails(collection)
    parts += _flag(collection)
    if detail.fine_fittings:
        parts += _cleats(collection) + _tracks(collection)
    fittings = lib_mesh.join(parts, "fittings")
    lib_mesh.shade_smooth(fittings, sharp_above_degrees=50.0)
    return {"fittings": fittings, "wheel": build_wheel(collection)}
