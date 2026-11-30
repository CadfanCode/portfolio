"""
The spars and the wires: mast, boom, spreaders, stays, shrouds, vang and sheets.

This module is the one place that knows where the rig is. `layout()` answers every
question the sails and the fittings have about it -- where the mast stands at a
given height, where the forestay runs, where the boom ends once it has been
sheeted out to port -- so the sails are cut against the real spars and cannot
drift away from them if a number in `yacht_params.py` moves.

The rig is a fractional sloop in the modern idiom: a deck-stepped mast on the
coachroof leaning a degree aft, two pairs of swept spreaders, a cap shroud that
passes over both spreader tips on one straight line from the masthead to a
chainplate on the side deck, forward lowers, a forestay that is the jib's furling
foil, and a backstay to the pushpit. The boom is out about 15 degrees to port, on
a rigid vang, with the mainsheet led from its end to a block on the port quarter.
Wire is drawn at its real diameter inflated a little: 4.5 mm wire is a hair at
fourteen metres and would vanish, so the radii in `yacht_params.py` are chosen to
be seen, not measured.

The masthead is the top of the model: the windex tip is exactly `MAST_TOP`, which
`verify.py` checks.
"""

from math import cos, pi, radians, sin, tan

from mathutils import Vector

from lib import mesh as lib_mesh
from skipper import deck, fittings, helpers, lod
from skipper import yacht_params as P
from skipper.helpers import box, loft, tube


# ---------------------------------------------------------------------------
# Where things are
# ---------------------------------------------------------------------------


def step_z() -> float:
    """Height of the mast step: the top of the coachroof under the mast."""
    return deck.roof_z(0.0, P.MAST_Y) - 0.02


def mast_centre(z: float) -> float:
    """Fore-and-aft position of the mast's axis at height z (it leans aft)."""
    return P.MAST_Y - tan(radians(P.MAST_RAKE_DEG)) * (z - step_z())


def mast_section(z: float) -> tuple[float, float]:
    """Fore-and-aft and athwartships size of the mast at height z."""
    fa, aw = P.MAST_SECTION
    ta, tw = P.MAST_TIP_SECTION
    top = P.MAST_TOP - 0.1
    t = min(1.0, max(0.0, (z - P.MAST_TAPER_FROM) / (top - P.MAST_TAPER_FROM)))
    return (fa + (ta - fa) * t, aw + (tw - aw) * t)


def mast_front(z: float) -> Vector:
    return Vector((0.0, mast_centre(z) + 0.5 * mast_section(z)[0], z))


def mast_aft(z: float) -> Vector:
    return Vector((0.0, mast_centre(z) - 0.5 * mast_section(z)[0], z))


def forestay_point(z: float) -> Vector:
    """A point on the forestay at height z, from the stemhead to the hound."""
    lo = Vector(P.STEMHEAD)
    hi = mast_front(P.FORESTAY_HEIGHT) + Vector((0.0, 0.015, 0.0))
    t = (z - lo.z) / (hi.z - lo.z)
    return lo + (hi - lo) * t


def boom_direction() -> Vector:
    """Unit vector from gooseneck to boom end: aft, out to port, rising a little."""
    a = radians(P.BOOM_OUT_DEG)
    flat = Vector((-sin(a), -cos(a), 0.0))
    d = flat * P.BOOM_LENGTH + Vector((0.0, 0.0, P.BOOM_RISE))
    return d.normalized()


def gooseneck() -> Vector:
    return mast_aft(P.BOOM_Z) + Vector((0.0, -0.01, 0.0))


def boom_point(t: float) -> Vector:
    """A point on the boom's axis, t = 0 at the gooseneck and 1 at the end."""
    return gooseneck() + boom_direction() * (P.BOOM_LENGTH * t)


def cap_shroud_point(z: float, sign: int) -> Vector:
    top = Vector((0.0, mast_centre(P.FORESTAY_HEIGHT), P.FORESTAY_HEIGHT))
    low = Vector((sign * P.CHAINPLATE_X, P.CHAINPLATE_Y,
                  deck.deck_z(P.CHAINPLATE_X, P.CHAINPLATE_Y) + 0.02))
    t = (top.z - z) / (top.z - low.z)
    return top + (low - top) * t


# ---------------------------------------------------------------------------
# Builders
# ---------------------------------------------------------------------------


def _ellipse(cx, cy, z, fa, aw, n):
    return [
        (0.5 * aw * cos(2 * pi * k / n), cy + 0.5 * fa * sin(2 * pi * k / n), z)
        for k in range(n)
    ]


def _build_mast(collection):
    n = 12 if lod.current().name == "hi" else 6
    z0 = step_z()
    top = P.MAST_TOP - 0.1
    levels = [z0 - 0.03, 3.0, 6.0, P.MAST_TAPER_FROM, 9.7, 10.8, top]
    rings = []
    for z in levels:
        fa, aw = mast_section(z)
        rings.append(_ellipse(0.0, mast_centre(z), z, fa, aw, n))
    mast = loft("_mast", rings, collection, lambda i, j: "alu", closed=True,
                caps=(True, True), cap_key="alu")
    lib_mesh.recalc_normals(mast)

    parts = [mast]
    cy = mast_centre(top)
    parts.append(box("_masthead", (-0.045, cy - 0.12, top - 0.1),
                     (0.045, cy + 0.07, top + 0.03), collection, "steel"))
    # The windex: a pole and a vane, the very top of the model.
    parts.append(tube("_windex", [(0.0, cy, top + 0.03), (0.0, cy, P.MAST_TOP)], 0.004,
                      collection, "wire", sides=4))
    parts.append(tube("_vane", [(0.0, cy - 0.08, P.MAST_TOP - 0.03),
                                (0.0, cy + 0.12, P.MAST_TOP - 0.03)],
                      0.005, collection, "rope_red", sides=4))
    # Mast foot and collar on the coachroof.
    parts.append(box("_mast_foot", (-0.075, mast_centre(z0) - 0.11, z0 - 0.03),
                     (0.075, mast_centre(z0) + 0.11, z0 + 0.12), collection, "steel"))
    return parts


def _build_boom(collection):
    g = gooseneck()
    d = boom_direction()
    flat = Vector((-d.y, d.x, 0.0)).normalized()
    w, h = P.BOOM_SECTION[0] / 2, P.BOOM_SECTION[1] / 2
    c = 0.03
    corners = [(-w + c, -h), (w - c, -h), (w, -h + c), (w, h - c), (w - c, h),
               (-w + c, h), (-w, h - c), (-w, -h + c)]
    rings = []
    for t in (0.0, 0.5, 1.0):
        centre = g + d * (P.BOOM_LENGTH * t)
        up = Vector((0, 0, 1))
        rings.append([tuple(centre + flat * a + up * b) for a, b in corners])
    boom = loft("_boom", rings, collection, lambda i, j: "alu", closed=True,
                caps=(True, True), cap_key="alu")
    lib_mesh.recalc_normals(boom)
    parts = [boom]
    # Gooseneck fitting and the rigid vang: a strut from the mast foot to the boom.
    parts.append(box("_gooseneck", (-0.045, g.y - 0.05, g.z - 0.07),
                     (0.045, g.y + 0.03, g.z + 0.06), collection, "steel"))
    foot = Vector((0.0, mast_centre(step_z()) - 0.04, step_z() + 0.18))
    parts.append(tube("_vang", [foot, boom_point(0.20) + Vector((0, 0, -0.05))], 0.02,
                      collection, "alu", sides=6))
    # Boom end: sheave box and the mainsheet block.
    e = boom_point(1.0)
    parts.append(box("_boom_end", (e.x - 0.05, e.y - 0.05, e.z - 0.08),
                     (e.x + 0.05, e.y + 0.05, e.z + 0.0), collection, "steel"))
    return parts


def spreader_tip(z_root: float, sign: int) -> Vector:
    """The tip of a spreader: where the cap shroud's straight run passes its height."""
    z_tip = z_root + 0.09
    return cap_shroud_point(z_tip, sign)


def _build_spreaders(collection):
    parts = []
    for z_root in P.SPREADER_Z:
        for sign in (-1, 1):
            tip = spreader_tip(z_root, sign)
            root = Vector((0.0, mast_centre(z_root) - 0.02, z_root))
            parts.append(
                tube("_spreader", [root, tip], 0.0165, collection, "alu", sides=6)
            )
            parts.append(tube("_spreader_tip", [tip - (tip - root).normalized() * 0.03,
                                                tip + (tip - root).normalized() * 0.01],
                              0.024, collection, "steel", sides=6))
    return parts


def _wire(name, a, b, collection, key="wire", radius=None, sides=4):
    return tube(name, [Vector(a), Vector(b)], radius or P.WIRE_RADIUS * 1.35,
                collection, key, sides=sides)


def _build_standing(collection):
    parts = []
    top = P.FORESTAY_HEIGHT
    hound = Vector((0.0, mast_centre(top), top))
    # The furling foil is the forestay and the jib's luff rides on it.
    foil_lo, foil_hi = forestay_point(P.JIB_TACK_Z), forestay_point(P.JIB_HEAD_Z)
    parts.append(tube("_foil", [foil_lo, foil_hi], 0.022, collection, "alu", sides=6))
    parts.append(_wire("_forestay_top", foil_hi, hound, collection))
    # Backstay: masthead to a padeye on the transom's centre.
    mh = Vector((0.0, mast_centre(P.MAST_TOP - 0.2) - 0.05, P.MAST_TOP - 0.2))
    y_pad = P.TRANSOM_Y + 0.07
    stern = Vector((0.0, y_pad, deck.deck_z(0.0, y_pad) + 0.04))
    parts.append(_wire("_backstay", mh, stern, collection))
    for sign in (-1, 1):
        chain = cap_shroud_point(1.45, sign)
        parts.append(_wire("_cap", hound, chain, collection))
        # Forward lowers: from the lower spreader's root to a plate ahead of the cap.
        root = Vector((0.0, mast_centre(P.SPREADER_Z[0]), P.SPREADER_Z[0] - 0.12))
        px, py = P.CHAINPLATE_X - 0.04, P.CHAINPLATE_Y + 0.55
        plate = Vector((sign * px, py, deck.deck_z(px, py) + 0.02))
        parts.append(_wire("_lower", root, plate, collection))
        for p in (chain, plate):
            parts.append(
                box("_chainplate", (p.x - 0.03, p.y - 0.015, p.z - 0.03),
                    (p.x + 0.03, p.y + 0.015, p.z + 0.02), collection, "steel")
            )
    return parts


def _build_sheets(collection):
    """Jib sheet to the port winch and the mainsheet to the port quarter."""
    parts = []
    r = P.ROPE_RADIUS
    winch = Vector(fittings.winch_positions()["primary"][0])
    clew = Vector(P.JIB_CLEW)
    # Lead block on the jib track's car.
    x_lead = -fittings._side_x(0.36, 0.26)
    lead = Vector((x_lead, 0.36, deck.deck_z(x_lead, 0.36) + 0.07))
    parts.append(tube("_jib_sheet_a", [clew, lead], r, collection, "rope_red", sides=5))
    parts.append(tube("_jib_sheet_b", [lead, Vector((x_lead, -0.6, lead.z - 0.02)),
                                       winch + Vector((0, 0.0, 0.07))],
                      r, collection, "rope_red", sides=5))
    parts.append(box("_lead_block", (lead.x - 0.03, lead.y - 0.03, lead.z - 0.05),
                     (lead.x + 0.03, lead.y + 0.03, lead.z + 0.01), collection, "navy"))
    # Mainsheet: from the boom end down to a block on the port quarter, and on
    # forward to the same winch.
    e = boom_point(0.93) + Vector((0, 0, -0.06))
    qx = -fittings._side_x(-3.35, 0.20)
    block = Vector((qx, -3.35, deck.deck_z(qx, -3.35) + 0.05))
    parts.append(
        tube("_main_sheet_a", [e, block], r * 1.2, collection, "rope", sides=5)
    )
    parts.append(tube("_main_sheet_b", [block, Vector((qx, -2.6, block.z + 0.02)),
                                        winch + Vector((-0.03, -0.1, 0.12))],
                      r * 1.2, collection, "rope", sides=5))
    parts.append(
        box("_quarter_block", (block.x - 0.035, block.y - 0.035, block.z - 0.07),
            (block.x + 0.035, block.y + 0.035, block.z + 0.01), collection, "navy")
    )
    return parts


def build(collection):
    """The mast and its wires as `rig`; everything that changes sides as `boom`.

    On a tack the boom, the vang and the sheets go to the other side of the
    centreline while the mast and the standing rigging stay put, so the app mirrors
    one node (scale.x = -1) and leaves the other. Both are built in yacht space,
    with their origin on the centreline.
    """
    parts = _build_mast(collection)
    parts += _build_spreaders(collection) + _build_standing(collection)
    rig = lib_mesh.join(parts, "rig")
    lib_mesh.shade_smooth(rig, sharp_above_degrees=50.0)
    swing = _build_boom(collection) + _build_sheets(collection)
    boom = lib_mesh.join(swing, "boom")
    lib_mesh.shade_smooth(boom, sharp_above_degrees=50.0)
    return {"rig": rig, "boom": boom}
