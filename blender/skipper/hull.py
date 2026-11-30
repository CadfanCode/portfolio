"""
The yacht's hull skin, and the logo panels that sit on it.

The shape is the Maxi's method on different numbers: three longitudinal curves
(sheer, half-beam, keel profile) and a transverse section from two exponents,
evaluated on a ring of points at every station and skinned into quads (see
`lib/curves.py` and the README). The functions that describe the surface --
`half_beam_at(y, z)`, `sheer_z(y)`, `keel_z(y)` -- are public, because the deck,
the coachroof and the logo panels all have to ask the hull where it is rather
than carry coordinates of their own.

Each ring is built with points *at the livery's edges*: one at the bottom of the
blue boot stripe, one at its top, and one a hand's breadth below the sheer for
the yellow line. That is what lets `paint.tag` colour whole faces and still get
a crisp line that follows the sheer.

The logo panels are not projected decals. Each is a grid whose every vertex is
asked of `half_beam_at`, then pushed `LOGO_OFFSET` outward, so it hugs the hull
through the turn of the bow. UVs run 0-1 over the panel and, on each side, the
flag is at the left as seen from outside: that is port-bow, starboard-stern. The
captured PNG is never mirrored; the geometry is what is turned round.
"""

import bmesh
import bpy
from mathutils import Vector

from lib import mesh as lib_mesh
from lib.curves import section_half_beam
from skipper import helpers, paint
from skipper import yacht_params as P


def sheer_z(y: float) -> float:
    return P.SHEER(y)


def keel_z(y: float) -> float:
    return P.PROFILE(y)


def half_beam_sheer(y: float) -> float:
    return P.HALF_BEAM(y)


def half_beam_at(y: float, z: float) -> float:
    """Hull half-width at a station and height; zero above the sheer's own value
    is not clamped, so callers must stay inside [keel, sheer]."""
    zs, zb = sheer_z(y), keel_z(y)
    hb = half_beam_sheer(y)
    if zs - zb <= 1e-6 or hb <= 1e-6:
        return 0.0
    u = min(1.0, max(0.0, (zs - z) / (zs - zb)))
    x = section_half_beam(hb, zs, zb, P.SECTION_FULLNESS(y), P.SECTION_TUCK(y), z)
    return x * (1.0 - P.FLARE * u)


def _stations() -> list[float]:
    """Finer stations where the plan curves hardest, at the bow."""
    ys, y = [], P.STERN_Y
    while y < 3.7:
        ys.append(y)
        y += 0.2
    while y < 4.3:
        ys.append(y)
        y += 0.1
    while y < P.BOW_Y - 1e-6:
        ys.append(y)
        y += 0.05
    ys.append(P.BOW_Y)
    return ys


def _ring(y: float) -> list[tuple[float, float, float]]:
    """Starboard half-section at a station, keel first, sheer last."""
    zs, zb = sheer_z(y), keel_z(y)
    top = zs
    line = max(zs - P.SHEER_LINE, zb)
    hi = min(min(max(P.STRIPE_HIGH, zb), zs), line)
    lo = min(max(P.STRIPE_LOW, zb), hi)

    zs_list = []
    n_low, n_up = 7, 6
    for k in range(n_low):  # keel to the bottom of the stripe, bilge-weighted
        t = k / n_low
        zs_list.append(zb + (lo - zb) * t)
    zs_list += [lo, hi]
    for k in range(1, n_up):
        zs_list.append(hi + (line - hi) * k / n_up)
    zs_list += [line, top]

    # The transom leans: its foot is drawn forward of its top edge, the lean fading
    # out forward of the stern; the sheer point (zero lean) stays on its station.
    def rake(z):
        # Faded out over the first 0.9 m so the stations behind it are not folded.
        fade = max(0.0, 1.0 - (y - P.STERN_Y) / 0.9)
        if fade <= 0.0 or zs - zb <= 1e-9:
            return 0.0
        return P.TRANSOM_RAKE * fade * (zs - z) / (zs - zb)

    return [(half_beam_at(y, z), y + rake(z), z) for z in zs_list]


def build(collection: bpy.types.Collection) -> bpy.types.Object:
    rings = [_ring(y) for y in _stations()]
    hull = lib_mesh.grid_to_mesh("hull", rings, collection, weld_distance=1e-4)
    lib_mesh.mirror_x(hull)

    # Close the transom: the stern ring walked round the mirrored section.
    stern = rings[0]
    lib_mesh.cap_loop(hull, lib_mesh.transom_loop(stern))

    # The stem is a pole where the last ring collapses; the section there has no
    # area, so nothing more to close.
    helpers.orient_by_probe(hull, (P.HALF_BEAM_MAX, -0.6, 0.6), (1.0, 0.0, 0.0))
    lib_mesh.shade_smooth(hull, sharp_above_degrees=50.0)

    line = P.SHEER_LINE

    def classify(c: Vector, n: Vector) -> str:
        if sheer_z(c.y) - c.z < line + 0.012:
            return "yellow"
        if P.STRIPE_LOW + 0.005 < c.z < P.STRIPE_HIGH - 0.005 and keel_z(c.y) < c.z:
            return "blue"
        if c.z < P.STRIPE_LOW:
            return "antifoul"
        return "white"

    paint.tag(hull, classify)
    return hull


# ---------------------------------------------------------------------------
# Logo panels
# ---------------------------------------------------------------------------


def logo_geometry() -> dict:
    """Extents of the logo panel, from the SPEC dimensions and the PNG's aspect."""
    length = P.LOGO_FORE + P.LOGO_AFT
    height = length * P.LOGO_PIXELS[1] / P.LOGO_PIXELS[0]
    return {
        "length": length,
        "height": height,
        "y_fore": P.LOGO_FORE,
        "y_aft": -P.LOGO_AFT,
        "z_low": P.LOGO_CENTRE_Z - height / 2,
        "z_high": P.LOGO_CENTRE_Z + height / 2,
    }


def _logo_panel(name: str, side: int, collection) -> bpy.types.Object:
    """One logo panel. `side` is +1 for starboard, -1 for port."""
    g = logo_geometry()
    cols, rows = 40, 6

    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    grid = []
    for r in range(rows + 1):
        v = r / rows
        z = g["z_low"] + v * (g["z_high"] - g["z_low"])
        line = []
        for c in range(cols + 1):
            s = c / cols  # 0 at the aft end, 1 at the bow end
            y = g["y_aft"] + s * g["length"]
            x = side * (half_beam_at(y, z) + P.LOGO_OFFSET)
            # Seen from outside the flag is left: port reads bow to stern (flag
            # forward), starboard reads stern to bow (flag aft).
            u = (1.0 - s) if side < 0 else s
            line.append((bm.verts.new((x, y, z)), u, v))
        grid.append(line)

    for r in range(rows):
        for c in range(cols):
            a, b = grid[r][c], grid[r][c + 1]
            d, e = grid[r + 1][c], grid[r + 1][c + 1]
            face = bm.faces.new((a[0], b[0], e[0], d[0]))
            for loop, corner in zip(face.loops, (a, b, e, d)):
                loop[uv_layer].uv = (corner[1], corner[2])

    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)

    # Outward is +X on starboard and -X on port; the winding above is not
    # guaranteed, so ask one face.
    centre_y = (g["y_fore"] + g["y_aft"]) / 2
    helpers.orient_by_probe(
        obj,
        (side * half_beam_at(centre_y, P.LOGO_CENTRE_Z), centre_y, P.LOGO_CENTRE_Z),
        (side, 0.0, 0.0),
    )
    lib_mesh.shade_smooth(obj, sharp_above_degrees=80.0)
    return obj


def build_logo(collection: bpy.types.Collection) -> dict[str, bpy.types.Object]:
    return {
        "hull_logo_port": _logo_panel("hull_logo_port", -1, collection),
        "hull_logo_stbd": _logo_panel("hull_logo_stbd", +1, collection),
    }
