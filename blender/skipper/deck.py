"""
Deck, coachroof and cockpit for the SkepparKlar yacht.

Three of the node names the app looks for come out of here: `deck` (the weather
deck, toerail, coachroof and forehatch), `cockpit` (the well: sole, benches,
coamings and the wheel pedestal) and `mask_lid` (a flat lid over the well, which
the app renders as a depth-only occluder so the sea does not show through the
open top of a hull with no interior).

Everything asks the hull where it is. The deck's height is the sheer plus a
crown, the side deck is a fixed width in from the sheer, and the coachroof's
walls sit on the inner edge of that side deck, which is also the line the
cockpit coamings stand on. So the cabin side and the cockpit side are one
continuous surface, as on a real cruiser, and moving the beam curve in
`yacht_params.py` moves all of them together.

The cockpit is cut out of the deck by leaving faces unwritten (`skip` in
`lib/mesh.grid_to_mesh`), not by a boolean: a boolean needs a closed volume to
subtract and the deck is a sheet. The well's rim is therefore an edge of the
deck grid by construction, and the coaming that stands on it is what hides the
seam.

Every piece is a loft of rings, tagged face by face with a palette key as it is
made. Tags survive mirroring and joining because they are a mesh attribute; see
`skipper/paint.py` for how they become colour.
"""

import bmesh
import bpy
from mathutils import Vector

from lib import mesh as lib_mesh
from skipper.helpers import lathe
from skipper import helpers, hull, paint
from skipper import yacht_params as P

_KEYS = list(P.PALETTE)


# ---------------------------------------------------------------------------
# Surfaces
# ---------------------------------------------------------------------------


def deck_z(x: float, y: float) -> float:
    """Weather deck height: the sheer line, crowned toward the centreline."""
    hb = hull.half_beam_sheer(y)
    if hb < 1e-6:
        return hull.sheer_z(y)
    t = min(1.0, abs(x) / hb)
    return hull.sheer_z(y) + P.DECK_CROWN * (1.0 - t * t)


def x_inner(y: float) -> float:
    """Inner edge of the side deck: where the coachroof wall and coaming stand."""
    hb = hull.half_beam_sheer(y)
    return max(hb - P.SIDE_DECK, 0.5 * hb)


def roof_height(y: float) -> float:
    """Coachroof roof above the deck, dropping toward the windscreen at the nose."""
    if y <= P.COACHROOF_SLOPE_Y:
        return P.COACHROOF_HEIGHT
    t = (y - P.COACHROOF_SLOPE_Y) / (P.COACHROOF_FORE_Y - P.COACHROOF_SLOPE_Y)
    t = min(1.0, max(0.0, t))
    s = t * t * (3 - 2 * t)
    return P.COACHROOF_HEIGHT + (P.COACHROOF_NOSE_HEIGHT - P.COACHROOF_HEIGHT) * s


def coaming_top(y: float) -> float:
    return deck_z(x_inner(y), y) + P.COAMING_HEIGHT


# ---------------------------------------------------------------------------
# Lofting with per-face paint
# ---------------------------------------------------------------------------


def _loft(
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

    Unlike `grid_to_mesh` this carries the tag through, and can close either end
    of the loft with an n-gon. Vertices are not welded here, only by the caller,
    so ring indices stay meaningful while the tags are being assigned.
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
                face = bm.faces.new((verts[i][j], verts[i][k], verts[i + 1][k], verts[i + 1][j]))
            except ValueError:
                continue
            face[layer] = _KEYS.index(tag(i, j))

    for flag, ring, extra in zip(caps, (verts[0], verts[-1]), cap_extra):
        if flag:
            # `extra` closes a half-section down to its floor, so the cap is a
            # simple polygon rather than one that folds across itself.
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


def _tidy(obj, probe, normal, angle=40.0, mirror=False, weld=True) -> None:
    if weld:
        lib_mesh.weld(obj)
    if mirror:
        lib_mesh.mirror_x(obj)
    helpers.orient_by_probe(obj, probe, normal)
    lib_mesh.shade_smooth(obj, sharp_above_degrees=angle)


# ---------------------------------------------------------------------------
# Weather deck
# ---------------------------------------------------------------------------


def _deck_rows() -> list[float]:
    keys = [P.COCKPIT_FORE_Y, P.COCKPIT_AFT_Y]
    rows = []
    y = P.STERN_Y
    while y < 4.0:
        if all(abs(y - k) > 0.08 for k in keys):
            rows.append(y)
        y += 0.25
    rows += [4.1, 4.2, 4.3, 4.4, 4.5, 4.6, 4.7]
    rows += keys + [P.BOW_Y]
    return sorted(rows)


def _build_deck_surface(collection):
    rows = _deck_rows()

    def ring(y):
        xi, hb = x_inner(y), hull.half_beam_sheer(y)
        xs = [0.0, 0.5 * xi, xi, 0.5 * (xi + hb), hb]
        return [(x, y, deck_z(x, y)) for x in xs]

    # The deck crowns above the sheer at the centreline but the hull's transom is
    # closed by a straight chord at sheer height, so the two disagree by the crown
    # and leave a slot. A skirt ring at the stern station, hung at sheer height
    # under the deck's own last ring, closes it.
    skirt = [(x, rows[0], hull.sheer_z(rows[0])) for (x, _, _) in ring(rows[0])]
    rings = [skirt] + [ring(y) for y in rows]
    rows = [rows[0]] + rows

    def in_well(i, j):
        mid = 0.5 * (rows[i] + rows[i + 1])
        return j < 2 and P.COCKPIT_AFT_Y <= mid <= P.COCKPIT_FORE_Y

    obj = _loft(
        "_deck_top", rings, collection, lambda i, j: "white" if i == 0 else "deck", skip=in_well
    )
    _tidy(obj, (1.3, -3.0, 1.3), (0, 0, 1), angle=60, mirror=True)
    return obj


def _build_toerail(collection):
    ys = [y for y in hull._stations() if y < 4.3]
    w, h = P.TOERAIL_WIDTH, P.TOERAIL_HEIGHT

    def ring(y):
        xo = hull.half_beam_sheer(y) - 0.004
        z = hull.sheer_z(y) - 0.012
        return [(xo, y, z), (xo, y, z + h), (xo - w, y, z + h), (xo - w, y, z)]

    obj = _loft(
        "_toerail",
        [ring(y) for y in ys[::2] + [ys[-1]]],
        collection,
        lambda i, j: "teak",
        closed=True,
        caps=(True, True),
        cap_key="teak",
    )
    y0 = ys[0]
    _tidy(obj, (hull.half_beam_sheer(y0), y0 + 0.5, hull.sheer_z(y0) + h), (0, 0, 1), mirror=True)
    return obj


# ---------------------------------------------------------------------------
# Coachroof
# ---------------------------------------------------------------------------


def _coachroof_rows() -> list[float]:
    edges = {P.COACHROOF_AFT_Y, P.COACHROOF_FORE_Y}
    for a, b in P.WINDOW_RUNS:
        edges.update((a, b))
    y = P.COACHROOF_AFT_Y
    while y < P.COACHROOF_FORE_Y:
        if all(abs(y - e) > 0.08 for e in edges):
            edges.add(round(y, 3))
        y += 0.25
    return sorted(e for e in edges if P.COACHROOF_AFT_Y <= e <= P.COACHROOF_FORE_Y)


def _coachroof_ring(y: float) -> list[tuple[float, float, float]]:
    """Starboard half-section: deck, window sill, window head, shoulder, roof."""
    bw = x_inner(y)
    h = roof_height(y)
    z0 = deck_z(bw, y) - 0.02
    zb = z0 + 0.02
    lo = min(P.WINDOW_Z[0], 0.6 * h)
    hi = min(P.WINDOW_Z[1], 0.9 * h)
    sh = P.COACHROOF_SHOULDER

    def wall(dz):
        return (bw - sh * dz / h, y, zb + dz)

    xs = bw - sh
    zr = zb + h
    crown = P.COACHROOF_ROOF_CROWN
    return [
        (bw, y, z0),
        wall(lo),
        wall(hi),
        (xs, y, zr),
        (0.5 * xs, y, zr + crown * 0.75),
        (0.0, y, zr + crown),
    ]


def _build_coachroof(collection):
    rows = _coachroof_rows()
    rings = [_coachroof_ring(y) for y in rows]

    def classify(i, j):
        mid = 0.5 * (rows[i] + rows[i + 1])
        if j == 1 and any(a <= mid <= b for a, b in P.WINDOW_RUNS):
            return "glass"
        if j >= 3 and mid > P.COACHROOF_SLOPE_Y + 0.12 and mid < P.COACHROOF_FORE_Y - 0.1:
            return "glass"
        return "deck"

    y1 = rows[-1]
    obj = _loft(
        "_coachroof",
        rings,
        collection,
        classify,
        caps=(False, True),
        cap_key="deck",
        cap_extra=([], [(0.0, y1, rings[-1][0][2])]),
    )
    _tidy(obj, (0.0, 0.5, 1.9), (0, 0, 1), angle=35, mirror=True)
    return obj


def _build_aft_face(collection):
    """The companionway face: the cockpit's forward wall and the cabin's back."""
    y = P.COACHROOF_AFT_Y
    bw = x_inner(y)
    sh = P.COACHROOF_SHOULDER
    h = roof_height(y)
    zb = deck_z(bw, y)
    xs = bw - sh
    c = P.COMPANIONWAY_HALF_WIDTH
    z_roof = zb + h
    levels = [P.SOLE_Z, P.COMPANIONWAY_Z[0], zb, P.COMPANIONWAY_Z[1]]

    def edge(z):
        if z <= zb:
            return bw
        return bw - sh * (z - zb) / h

    rings = []
    for z in levels:
        e = edge(z)
        rings.append([(-e, y, z), (-c, y, z), (c, y, z), (e, y, z)])
    crown = P.COACHROOF_ROOF_CROWN

    def roof(x):
        return z_roof + crown * (1.0 - (x / xs) ** 2)

    rings.append([(-xs, y, roof(xs)), (-c, y, roof(c)), (c, y, roof(c)), (xs, y, roof(xs))])

    # Rows 1-2 (sill to deck, deck to head) of the middle column are the opening.
    def classify2(i, j):
        return "glass" if j == 1 and i in (1, 2) else "deck"

    obj = _loft("_aft_face", rings, collection, classify2)
    _tidy(obj, (0.0, y, 1.5), (0, -1, 0), angle=60)
    return obj


def _build_hatch(collection):
    y0, y1 = P.HATCH_Y
    hw = P.HATCH_HALF_WIDTH

    def ring(y):
        base = deck_z(0.0, y) - 0.02
        top = deck_z(0.0, y) + P.HATCH_HEIGHT
        return [(hw, y, base), (hw, y, top), (-hw, y, top), (-hw, y, base)]

    obj = _loft(
        "_hatch",
        [ring(y0), ring(0.5 * (y0 + y1)), ring(y1)],
        collection,
        lambda i, j: "glass" if j == 1 else "white",
        closed=True,
        caps=(True, True),
    )
    _tidy(obj, (0.0, 0.5 * (y0 + y1), deck_z(0, 2.8) + P.HATCH_HEIGHT), (0, 0, 1))
    return obj


# ---------------------------------------------------------------------------
# Cockpit
# ---------------------------------------------------------------------------


def _cockpit_rows() -> list[float]:
    n = 18
    a, b = P.COCKPIT_AFT_Y, P.COCKPIT_FORE_Y
    return [a + (b - a) * i / n for i in range(n + 1)]


def _build_benches(collection):
    rows = _cockpit_rows()
    seat = P.SOLE_Z + P.BENCH_HEIGHT

    def ring(y):
        xi = x_inner(y)
        xb = xi - P.BENCH_WIDTH
        top = coaming_top(y)
        xo = xi + P.COAMING_WIDTH
        return [
            (xb, y, P.SOLE_Z),
            (xb, y, seat),
            (xi, y, seat),
            (xi, y, top),
            (xo, y, top),
            (xo, y, deck_z(xo, y) - 0.01),
        ]

    def classify(i, j):
        return "teak" if j == 1 else "deck"

    def floor(y):
        return [(x_inner(y) + P.COAMING_WIDTH, y, P.SOLE_Z)]

    obj = _loft(
        "_benches",
        [ring(y) for y in rows],
        collection,
        classify,
        caps=(True, True),
        cap_key="deck",
        cap_extra=(floor(rows[0]), floor(rows[-1])),
    )
    # Orient on the seat top, which must face up.
    y = rows[len(rows) // 2]
    xi = x_inner(y)
    _tidy(obj, (xi - 0.2, y, seat), (0, 0, 1), angle=35, mirror=True)
    return obj


def _build_sole(collection):
    rows = _cockpit_rows()

    def ring(y):
        xb = x_inner(y) - P.BENCH_WIDTH
        return [(xb * k / 4, y, P.SOLE_Z) for k in range(-4, 5)]

    obj = _loft("_sole", [ring(y) for y in rows], collection, lambda i, j: "teak")
    _tidy(obj, (0.0, -2.6, P.SOLE_Z), (0, 0, 1), angle=60)
    return obj


def _build_aft_wall(collection):
    y = P.COCKPIT_AFT_Y
    xi = x_inner(y)
    xs = [-xi, -0.5 * xi, 0.0, 0.5 * xi, xi]
    rings = [
        [(x, y, P.SOLE_Z) for x in xs],
        [(x, y, P.SOLE_Z + P.BENCH_HEIGHT) for x in xs],
        [(x, y, deck_z(x, y)) for x in xs],
    ]
    obj = _loft("_aft_wall", rings, collection, lambda i, j: "deck")
    _tidy(obj, (0.0, y, 1.0), (0, 1, 0), angle=60)
    return obj


def _build_pedestal(collection):
    r = P.PEDESTAL_RADIUS
    top = P.PEDESTAL_HEIGHT
    profile = [
        (0.0, 0.0),
        (0.17, 0.0),
        (0.17, 0.03),
        (0.11, 0.07),
        (r, 0.13),
        (r, top - 0.16),
        (r + 0.025, top - 0.10),
        (0.125, top - 0.05),
        (0.125, top),
        (0.0, top),
    ]
    rings = lathe([(rr, P.SOLE_Z + zz) for rr, zz in profile], (0.0, P.HELM_Y), 20)
    obj = _loft(
        "_pedestal",
        rings,
        collection,
        lambda i, j: "navy" if i == len(profile) - 2 else "steel",
        closed=True,
    )
    _tidy(obj, (r, P.HELM_Y, P.SOLE_Z + 0.5), (1, 0, 0), angle=50)
    return obj


def _build_mask_lid(collection):
    ya, yf = P.COCKPIT_AFT_Y, P.COCKPIT_FORE_Y
    xa, xf = x_inner(ya) + P.COAMING_WIDTH, x_inner(yf) + P.COAMING_WIDTH
    z = P.LID_Z
    verts = [(-xa, ya, z), (xa, ya, z), (xf, yf, z), (-xf, yf, z)]
    mesh = bpy.data.meshes.new("mask_lid")
    mesh.from_pydata(verts, [], [(0, 3, 2, 1)])
    mesh.validate()
    obj = bpy.data.objects.new("mask_lid", mesh)
    collection.objects.link(obj)
    lib_mesh.face_towards(obj, (0, 0, 1))
    return obj


def build(collection: bpy.types.Collection) -> dict[str, bpy.types.Object]:
    deck_parts = [
        _build_deck_surface(collection),
        _build_toerail(collection),
        _build_coachroof(collection),
        _build_aft_face(collection),
        _build_hatch(collection),
    ]
    cockpit_parts = [
        _build_benches(collection),
        _build_sole(collection),
        _build_aft_wall(collection),
        _build_pedestal(collection),
    ]
    return {
        "deck": lib_mesh.join(deck_parts, "deck"),
        "cockpit": lib_mesh.join(cockpit_parts, "cockpit"),
        "mask_lid": _build_mask_lid(collection),
    }
