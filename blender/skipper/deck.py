"""
Deck, coachroof and cockpit for the SkepparKlar yacht.

Three of the node names the app looks for come out of here: `deck` (the weather
deck, toerail, coachroof, hatches and the bathing platform's neighbour), `cockpit`
(the well: teak sole and benches, coamings, the companionway bulkhead and the
wheel pedestal) and `mask_lid` (a flat lid over the well, which the app renders
as a depth-only occluder so the sea does not show through the open top of a hull
with no interior).

The coachroof is the part that makes this read as a sailing yacht rather than a
motor launch, and it is deliberately low: a cambered wedge 0.38 m high at its
after end that runs out to nothing in the foredeck, with its sides leaning
inboard, its shoulders rounded and a single slim dark lens along each side where
a launch would have a row of tall windows. Everything asks the hull where it is:
the deck's height is the sheer plus a crown, the side deck is a fixed width in
from the sheer, and the coachroof wall and the cockpit coaming both stand on that
inner edge, so the cabin side and the cockpit side are one continuous line, as on
a real cruiser.

The cockpit is cut out of the deck by leaving faces unwritten (`skip` in
`helpers.loft`), not by a boolean: a boolean needs a closed volume to subtract
and the deck is a sheet. The coaming stands on the rim of that hole.

The teak is geometry-coloured rather than textured. A bench top is one loft with a
point at each slat edge, and the narrow quad between slats is tagged as the dark
caulking, so the seams are crisp and cost no texture memory at all. See
`skipper/paint.py` for how tags become colour.
"""

from math import cos, pi, sin

import bpy

from lib import mesh as lib_mesh
from skipper import helpers, hull, lod, paint  # noqa: F401
from skipper.helpers import lathe, loft
from skipper import yacht_params as P

_KEYS = list(P.PALETTE)


# ---------------------------------------------------------------------------
# Surfaces
# ---------------------------------------------------------------------------


def _smooth(t: float) -> float:
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


def deck_z(x: float, y: float) -> float:
    """Weather deck height: the sheer line, crowned toward the centreline."""
    hb = hull.half_beam_sheer(y)
    if hb < 1e-6:
        return hull.sheer_z(y)
    t = min(1.0, abs(x) / hb)
    return hull.sheer_z(y) + P.DECK_CROWN * (1.0 - t * t)


def x_inner(y: float) -> float:
    """Inner edge of the side deck: where the coachroof wall and coaming stand.

    Wider walkway along the cabin, narrower abaft it where the well widens to take
    the benches; the change is eased over the first 0.8 m behind the bulkhead.
    """
    hb = hull.half_beam_sheer(y)
    narrow = _smooth((P.COACHROOF_AFT_Y - y) / 0.8)
    width = P.SIDE_DECK + (P.SIDE_DECK_COCKPIT - P.SIDE_DECK) * narrow
    return max(hb - width, 0.5 * hb)


def roof_height(y: float) -> float:
    """Coachroof wall height above the deck: full aft, running out forward."""
    if y <= P.COACHROOF_FLAT_Y:
        return P.COACHROOF_HEIGHT
    t = (y - P.COACHROOF_FLAT_Y) / (P.COACHROOF_FORE_Y - P.COACHROOF_FLAT_Y)
    return P.COACHROOF_HEIGHT * (1.0 - _smooth(t))


def coaming_top(y: float) -> float:
    return deck_z(x_inner(y), y) + P.COAMING_HEIGHT


def roof_z(x: float, y: float) -> float:
    """Top of the coachroof at (x, y): the deck's camber plus the roof's own."""
    h = roof_height(y)
    edge = _roof_edge(y)
    crown = P.COACHROOF_ROOF_CROWN * (h / P.COACHROOF_HEIGHT)
    return deck_z(x, y) + h + crown * max(0.0, 1.0 - (x / max(edge, 1e-6)) ** 2)


def _round_radius(h: float) -> float:
    return min(0.07, 0.35 * h)


def _roof_edge(y: float) -> float:
    """Half-width of the flat of the roof, where the rounded shoulder begins."""
    h = roof_height(y)
    r = _round_radius(h)
    return x_inner(y) - P.COACHROOF_TUMBLEHOME * (h - r) - r


def coachroof_section(y: float) -> list[tuple[float, float]]:
    """Starboard half-section of the coachroof as (x, z): deck, wall, shoulder, roof."""
    bw = x_inner(y)
    h = roof_height(y)
    zb = deck_z(bw, y)
    r = _round_radius(h)
    edge = _roof_edge(y)
    z_edge = deck_z(edge, y) + h
    z_wall_top = z_edge - r
    tum = P.COACHROOF_TUMBLEHOME

    def wall(dz: float) -> tuple[float, float]:
        return (bw - tum * dz, zb + dz)

    span = max(z_wall_top - zb, 0.0)
    lens_low = min(P.LENS_LOW * h, span)
    lens_high = min(lens_low + min(P.LENS_HEIGHT, 0.37 * h), span)
    xw = edge + r
    arc = [
        (xw - r + r * cos(phi), z_wall_top + r * sin(phi))
        for phi in (pi / 6, pi / 3)
    ]
    crown_half = (0.5 * edge, roof_z(0.5 * edge, y))
    return [
        (bw, zb - 0.02),
        wall(lens_low),
        wall(lens_high),
        wall(span),
        *arc,
        (edge, z_edge),
        crown_half,
        (0.0, roof_z(0.0, y)),
    ]


# ---------------------------------------------------------------------------
# Lofting helpers
# ---------------------------------------------------------------------------


def _tidy(obj, probe, normal, angle=40.0, mirror=False, weld=True) -> None:
    if weld:
        lib_mesh.weld(obj)
    if mirror:
        lib_mesh.mirror_x(obj)
    helpers.orient_by_probe(obj, probe, normal)
    lib_mesh.shade_smooth(obj, sharp_above_degrees=angle)


def slat_edges(x0: float, x1: float) -> list[float]:
    """Alternating slat start/end positions from x0 to x1: slat, seam, slat, ...

    The list has one more entry than twice the number of slats at most, always
    starts on a slat and ends exactly at x1, so a loft through it is a row of
    slats whose odd quads are the caulking.
    """
    pitch = P.SLAT_WIDTH + P.SLAT_GAP
    out = [x0]
    x = x0
    while x + P.SLAT_WIDTH < x1 - 0.01:
        out.append(x + P.SLAT_WIDTH)
        out.append(x + pitch)
        x += pitch
    out.append(x1)
    return out


# ---------------------------------------------------------------------------
# Weather deck
# ---------------------------------------------------------------------------


def _deck_rows() -> list[float]:
    keys = [P.COCKPIT_FORE_Y, P.COCKPIT_AFT_Y]
    rows = []
    y = P.TRANSOM_Y
    step = 0.25 * lod.current().row_step
    while y < 4.0:
        if all(abs(y - k) > 0.08 for k in keys):
            rows.append(y)
        y += step
    rows += [4.1, 4.2, 4.3, 4.4, 4.5, 4.6, 4.7][:: int(lod.current().row_step)]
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

    obj = loft(
        "_deck_top", rings, collection, lambda i, j: "white" if i == 0 else "deck",
        skip=in_well,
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

    obj = loft(
        "_toerail",
        [ring(y) for y in ys[::2] + [ys[-1]]],
        collection,
        lambda i, j: "teak",
        closed=True,
        caps=(True, True),
        cap_key="teak",
    )
    y0 = ys[0]
    _tidy(
        obj, (hull.half_beam_sheer(y0), y0 + 0.5, hull.sheer_z(y0) + h), (0, 0, 1),
        mirror=True,
    )
    return obj


# ---------------------------------------------------------------------------
# Coachroof
# ---------------------------------------------------------------------------


def _coachroof_rows() -> list[float]:
    edges = {P.COACHROOF_AFT_Y, P.COACHROOF_FORE_Y, *P.LENS_Y}
    y = P.COACHROOF_AFT_Y
    step = 0.15 * lod.current().row_step
    while y < P.COACHROOF_FORE_Y:
        if all(abs(y - e) > 0.05 for e in edges):
            edges.add(round(y, 3))
        y += step
    return sorted(e for e in edges if P.COACHROOF_AFT_Y <= e <= P.COACHROOF_FORE_Y)


def _build_coachroof(collection):
    rows = _coachroof_rows()
    rings = [[(x, y, z) for (x, z) in coachroof_section(y)] for y in rows]
    # Rings are made with a base point under the deck, so the loft starts there.
    lens_a, lens_b = P.LENS_Y

    def classify(i, j):
        mid = 0.5 * (rows[i] + rows[i + 1])
        return "glass" if j == 1 and lens_a <= mid <= lens_b else "deck"

    obj = loft("_coachroof", rings, collection, classify)
    _tidy(obj, (0.0, -0.4, 1.7), (0, 0, 1), angle=35, mirror=True)
    return obj


def _build_aft_face(collection):
    """The companionway bulkhead: the cockpit's forward wall and the cabin's back.

    It is a grid of vertical columns, one at every point of the coachroof's
    outline at this station and at the edges of the opening, so its top edge is
    the roof's section exactly. Rows are the sole, the threshold, three teak
    washboards with their seams, and the roof; the opening is the dark band above
    the top washboard, which is what a hatch looks like with the slide drawn back.
    """
    y = P.COACHROOF_AFT_Y
    section = coachroof_section(y)
    xs_out = [x for x, _ in section]
    c = P.COMPANIONWAY_HALF_WIDTH
    xi = x_inner(y)
    xs = sorted(
        {round(v, 4) for v in [-x for x in xs_out] + xs_out + [-c, c, 0.0]}
    )
    outline = sorted(section, key=lambda p: p[0])

    def top(x: float) -> float:
        ax = abs(x)
        for (xa, za), (xb, zb) in zip(outline, outline[1:]):
            if xa - 1e-9 <= ax <= xb + 1e-9:
                t = 0 if xb - xa < 1e-9 else (ax - xa) / (xb - xa)
                return za + (zb - za) * t
        return outline[-1][1]

    fl, wt = P.COMPANIONWAY_FLOOR_Z, P.WASHBOARD_TOP_Z
    board = (wt - fl) / 3
    gap = P.SLAT_GAP
    levels = [
        P.SOLE_Z, fl, fl + board - gap, fl + board, fl + 2 * board - gap,
        fl + 2 * board, wt,
    ]
    open_top = 0.03

    rings = []
    for x in xs:
        t = top(x)
        col = [min(z, t) for z in levels]
        col.append(max(t - (open_top if abs(x) < c + 1e-6 else 0.0), col[-1]))
        col.append(t)
        rings.append([(x, y, z) for z in col])

    def classify(i, j):
        inside = xs[i] >= -c - 1e-6 and xs[i + 1] <= c + 1e-6
        if not inside:
            return "deck"
        return {1: "teak", 2: "teak_seam", 3: "teak", 4: "teak_seam", 5: "teak",
                6: "glass", 7: "deck"}.get(j, "deck")

    obj = loft("_aft_face", rings, collection, classify)
    _tidy(obj, (0.0, y, 1.5), (0, -1, 0), angle=60)
    _ = xi
    return obj


def _build_slide_hatch(collection):
    """The sliding hatch: a low garage over the companionway, on the roof's aft end."""
    y0, y1 = P.HATCH_SLIDE_Y
    hw, h = P.HATCH_SLIDE_HALF_WIDTH, P.HATCH_SLIDE_HEIGHT
    xs = [-hw, -0.5 * hw, 0.0, 0.5 * hw, hw]

    def ring(y):
        top = [(x, y, roof_z(x, y) + h) for x in reversed(xs)]
        bottom = [(x, y, roof_z(x, y) - 0.01) for x in xs]
        return top + bottom

    obj = loft(
        "_slide_hatch",
        [ring(y0), ring(0.5 * (y0 + y1)), ring(y1)],
        collection,
        lambda i, j: "deck",
        closed=True,
        caps=(True, True),
    )
    lib_mesh.recalc_normals(obj)
    lib_mesh.shade_smooth(obj, sharp_above_degrees=45.0)
    return obj


def _build_hatch(collection):
    y0, y1 = P.HATCH_Y
    hw = P.HATCH_HALF_WIDTH

    def ring(y):
        base = deck_z(0.0, y) - 0.02
        top = deck_z(0.0, y) + P.HATCH_HEIGHT
        return [(hw, y, base), (hw, y, top), (-hw, y, top), (-hw, y, base)]

    obj = loft(
        "_hatch",
        [ring(y0), ring(0.5 * (y0 + y1)), ring(y1)],
        collection,
        lambda i, j: "glass" if j == 1 else "white",
        closed=True,
        caps=(True, True),
    )
    _tidy(obj, (0.0, 0.5 * (y0 + y1), deck_z(0, 2.5) + P.HATCH_HEIGHT), (0, 0, 1))
    return obj


# ---------------------------------------------------------------------------
# Cockpit
# ---------------------------------------------------------------------------


def _cockpit_rows() -> list[float]:
    n = round(18 / lod.current().row_step)
    a, b = P.COCKPIT_AFT_Y, P.COCKPIT_FORE_Y
    return [a + (b - a) * i / n for i in range(n + 1)]


def _coaming_ring(y: float) -> tuple[list[tuple[float, float]], list[str]]:
    """Half-section from the bench's front face over the seat and the coaming.

    Returns the (x, z) points and, for each segment between consecutive points,
    the palette key. The seat is cut into slats when the level of detail allows.
    """
    xi = x_inner(y)
    xb = xi - P.BENCH_WIDTH
    top = coaming_top(y)
    r, w = P.COAMING_ROUND, P.COAMING_WIDTH
    xo = xi + w

    pts = [(xb, P.SOLE_Z), (xb, P.SEAT_Z)]
    keys = ["deck"]
    if lod.current().slats:
        edges = slat_edges(xb, xi)
        for k, x in enumerate(edges[1:]):
            pts.append((x, P.SEAT_Z))
            keys.append("teak" if k % 2 == 0 else "teak_seam")
    else:
        pts.append((xi, P.SEAT_Z))
        keys.append("teak")

    pts.append((xi, top - r))
    keys.append("deck")
    for phi in (5 * pi / 6, 2 * pi / 3, pi / 2):
        pts.append((xi + r + r * cos(phi), top - r + r * sin(phi)))
        keys.append("teak")
    pts.append((xo - r, top))
    keys.append("teak")
    for phi in (pi / 3, pi / 6, 0.0):
        pts.append((xo - r + r * cos(phi), top - r + r * sin(phi)))
        keys.append("teak")
    pts.append((xo, deck_z(xo, y) - 0.01))
    keys.append("deck")
    return pts, keys


def _build_benches(collection):
    rows = _cockpit_rows()
    rings, keyset = [], []
    for y in rows:
        pts, keys = _coaming_ring(y)
        rings.append([(x, y, z) for x, z in pts])
        keyset.append(keys)

    def floor(y):
        return [(x_inner(y) + P.COAMING_WIDTH, y, P.SOLE_Z)]

    obj = loft(
        "_benches", rings, collection, lambda i, j: keyset[i][j],
        caps=(True, True), cap_key="deck", cap_extra=(floor(rows[0]), floor(rows[-1])),
    )
    y = rows[len(rows) // 2]
    _tidy(obj, (x_inner(y) - 0.2, y, P.SEAT_Z), (0, 0, 1), angle=35, mirror=True)
    return obj


def _build_sole(collection):
    rows = _cockpit_rows()
    ymid = 0.5 * (P.COCKPIT_AFT_Y + P.COCKPIT_FORE_Y)
    half = x_inner(ymid) - P.BENCH_WIDTH
    # Slat edges laid out once over the middle width, then scaled with the well.
    edges = slat_edges(-half, half) if lod.current().slats else [-half, half]
    unit = [e / half for e in edges]
    keys = ["teak" if k % 2 == 0 else "teak_seam" for k in range(len(unit) - 1)]

    def ring(y):
        xb = x_inner(y) - P.BENCH_WIDTH
        return [(xb * u, y, P.SOLE_Z) for u in unit]

    obj = loft("_sole", [ring(y) for y in rows], collection, lambda i, j: keys[j])
    _tidy(obj, (0.0, -2.6, P.SOLE_Z), (0, 0, 1), angle=60)
    return obj


def _build_aft_wall(collection):
    y = P.COCKPIT_AFT_Y
    xi = x_inner(y) + P.COAMING_WIDTH
    xs = [-xi, -0.5 * xi, 0.0, 0.5 * xi, xi]
    rings = [
        [(x, y, P.SOLE_Z) for x in xs],
        [(x, y, P.SEAT_Z) for x in xs],
        [(x, y, deck_z(x, y)) for x in xs],
    ]
    obj = loft("_aft_wall", rings, collection, lambda i, j: "deck")
    _tidy(obj, (0.0, y, 1.0), (0, 1, 0), angle=60)
    return obj


def pedestal_head() -> tuple[float, float, float]:
    """Top of the pedestal column, where the wheel's axle comes out of it."""
    return (0.0, P.PEDESTAL_Y, P.SOLE_Z + 0.89)


def _build_pedestal(collection):
    r = P.PEDESTAL_RADIUS
    profile = [
        (0.0, 0.0),
        (0.15, 0.0),
        (0.15, 0.025),
        (0.10, 0.06),
        (r, 0.11),
        (r, 0.80),
        (r + 0.022, 0.84),
        (0.085, 0.865),
        (0.085, 0.92),
        (0.0, 0.92),
    ]
    count = 20 if lod.current().name == "hi" else 8
    rings = lathe(
        [(rr, P.SOLE_Z + zz) for rr, zz in profile], (0.0, P.PEDESTAL_Y), count
    )
    obj = loft(
        "_pedestal",
        rings,
        collection,
        lambda i, j: "navy" if i == len(profile) - 2 else "steel",
        closed=True,
    )
    _tidy(obj, (r, P.PEDESTAL_Y, P.SOLE_Z + 0.5), (1, 0, 0), angle=50)
    return obj


def _build_mask_lid(collection):
    ya, yf = P.COCKPIT_AFT_Y, P.COCKPIT_FORE_Y
    xa, xf = x_inner(ya) + P.COAMING_WIDTH, x_inner(yf) + P.COAMING_WIDTH
    z = min(coaming_top(y) for y in _cockpit_rows()) - 0.005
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
        _build_slide_hatch(collection),
        _build_hatch(collection),
    ]
    cockpit_parts = [
        _build_aft_face(collection),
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
