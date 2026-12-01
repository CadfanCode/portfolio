"""
The mainsail and the jib, hoisted and drawing, each in two faces.

A sail is a surface, not a solid, so it ships as two single-sided sheets a few
millimetres apart: a port face that is visible from port and a starboard face
visible from starboard. That is what lets the logo read the right way round from
both sides. A single double-sided sheet would show the wordmark mirrored on the
side that sees it through the cloth, and a mirrored wordmark is the one thing the
brief forbids. So each face is its own node (`mainsail_port`, `mainsail_stbd`,
`jib_port`, `jib_stbd`) with its own decal, and the decal on the starboard face is
laid out so that, seen from starboard, the text runs leech to luff.

The shape is the Maxi's idea on this boat's numbers (see `blender/sails.py`):
the outline is fixed by the spars, and the shape in the cloth is three numbers --
camber depth, where along the chord the draft sits, and how far the leech twists
open at the head. Here they are set for a beam reach with the wind on the
starboard side: the boom is out to port and the cloth is full toward port, the
upper chords opening a few degrees more than the lower so the leech twists off.

The mainsail's outline comes from the rig: its luff stands on the mast's aft
face, its foot sits on the boom's top, its head is under the masthead, and its
leech is the straight line from head to clew plus a roach of `MAIN_ROACH`, which
the four batten pockets hold up. The jib is a three-cornered sail on the
forestay with its clew sheeted out to port.

Every vertex carries a flutter weight in the red channel of COLOR_0: zero at the
luff (which is fixed to the spar) and at the head, rising to one at the middle of
the leech, which is where a real sail shivers. The app's vertex shader reads it.
Ambient occlusion is not baked into sails, so the channel carries only that.
"""

from math import cos, pi, radians, sin

import bmesh
import bpy
from mathutils import Vector

from lib import mesh as lib_mesh
from skipper import lod, rig
from skipper import yacht_params as P


def _lerp(a, b, t):
    return a + (b - a) * t


def _camber(u: float) -> float:
    """Draft profile across a chord: zero at both edges, one at the deepest point."""
    p = P.SAIL_DRAFT_POSITION
    if u <= 0.0 or u >= 1.0:
        return 0.0
    warped = u ** (0.5 / p) if u < p else 1 - (1 - u) ** (0.5 / (1 - p))
    return sin(pi * warped)


def flutter_weight(u: float, v: float) -> float:
    """0 at the luff and the head, 1 at the middle of the leech."""
    along = max(u, 0.0) ** P.FLUTTER_POWER
    up = max(sin(pi * min(max(v, 0.0), 1.0)), 0.0) ** 0.8
    return along * up


class Sail:
    """A sail as a function of (u, v): luff to leech, foot to head."""

    def __init__(self, name, surface, normal, luff_height, logo_centre):
        self.name = name
        self.point = surface  # (u, v) -> Vector on the mid-surface
        self.normal = normal  # v -> unit Vector toward the leeward (port) side
        self.z_foot = surface(0.0, 0.0).z
        self.luff_height = luff_height
        self.logo_centre = logo_centre

    def chord(self, v):
        return (self.point(1.0, v) - self.point(0.0, v)).length


def main_sail() -> Sail:
    z_tack = rig.boom_point(0.0).z + 0.5 * P.BOOM_SECTION[1] - 0.02
    z_head = P.MAIN_LUFF_TOP
    clew_chord = P.BOOM_LENGTH - 0.22
    slope = P.BOOM_RISE / P.BOOM_LENGTH
    twist = P.SAIL_TWIST_DEG

    def theta(v):
        return radians(P.BOOM_OUT_DEG + twist * v**1.4)

    def chord(v):
        straight = _lerp(clew_chord, P.MAIN_HEAD_CHORD, v)
        return straight + P.MAIN_ROACH * 4 * v * (1 - v) * (1 - 0.35 * v)

    def luff(v):
        z = _lerp(z_tack, z_head, v)
        return Vector((0.0, rig.mast_aft(z).y - 0.005, z))

    def normal(v):
        t = theta(v)
        return Vector((-cos(t), sin(t), 0.0))

    def surface(u, v):
        t = theta(v)
        c = chord(v)
        flat = Vector((-sin(t), -cos(t), 0.0))
        depth = P.SAIL_DRAFT_MAIN * c * (1.0 - 0.35 * v)
        p = luff(v) + flat * (c * u) + normal(v) * (depth * _camber(u))
        p.z += slope * c * u * (1 - v)
        return p

    return Sail("mainsail", surface, normal, z_head - z_tack, P.SAIL_LOGO_CENTRE)


def jib() -> Sail:
    tack = rig.forestay_point(P.JIB_TACK_Z)
    head = rig.forestay_point(P.JIB_HEAD_Z)
    clew = Vector(P.JIB_CLEW)

    def luff(v):
        return tack + (head - tack) * v

    def leech(v):
        # Straight clew-to-head, opening to port aloft, with a little roach.
        p = clew + (head - clew) * v
        p.x -= 0.30 * v * (1 - v)
        p.y -= 0.40 * v * (1 - v)
        return p

    def chord_vec(v):
        return leech(v) - luff(v)

    def normal(v):
        c = chord_vec(min(v, 0.93))
        n = Vector((c.y, -c.x, 0.0))
        if n.length < 1e-6:
            n = Vector((-1.0, 0.0, 0.0))
        n.normalize()
        if n.x > 0:
            n = -n
        return n

    def surface(u, v):
        c = chord_vec(v)
        depth = P.SAIL_DRAFT_JIB * c.length * (1.0 - 0.3 * v)
        return luff(v) + c * u + normal(v) * (depth * _camber(u))

    return Sail("jib", surface, normal, head.z - tack.z, None)


# ---------------------------------------------------------------------------
# Meshes
# ---------------------------------------------------------------------------


def _grid(name, collection, cols, rows, position, uv, weight):
    """A quad grid over (u, v) in 0..1: `position(u, v)`, `uv(u, v)`, `weight(u, v)`.

    Coincident grid points (the jib's head) share a vertex; degenerate quads
    become triangles or vanish.
    """
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    col_layer = bm.loops.layers.float_color.new("Col")
    cache = {}

    def vert(p):
        key = (round(p.x, 5), round(p.y, 5), round(p.z, 5))
        if key not in cache:
            cache[key] = bm.verts.new(p)
        return cache[key]

    grid = []
    for r in range(rows + 1):
        line = []
        for c in range(cols + 1):
            u, v = c / cols, r / rows
            line.append((vert(position(u, v)), uv(u, v), weight(u, v)))
        grid.append(line)

    for r in range(rows):
        for c in range(cols):
            corners = [grid[r][c], grid[r][c + 1], grid[r + 1][c + 1], grid[r + 1][c]]
            seen, chosen = set(), []
            for corner in corners:
                if corner[0] in seen:
                    continue
                seen.add(corner[0])
                chosen.append(corner)
            if len(chosen) < 3:
                continue
            try:
                face = bm.faces.new([k[0] for k in chosen])
            except ValueError:
                continue
            for loop, k in zip(face.loops, chosen):
                loop[uv_layer].uv = k[1]
                loop[col_layer] = (k[2], 1.0, 1.0, 1.0)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    return obj


def _cloth_uv(sail: Sail):
    """UVs in metres: along the chord and up the sail, one tile a panel."""

    def uv(u, v):
        p = sail.point(u, v)
        return (u * sail.chord(v) / 1.0, (p.z - sail.z_foot) / P.SAIL_PANEL)

    return uv


def _face(sail: Sail, side: int, collection):
    """One face of a sail; `side` is +1 for port (leeward), -1 for starboard."""
    detail = lod.current()
    off = side * (0.5 * P.SAIL_FACE_GAP)

    def position(u, v):
        # The two faces stand a few millimetres apart, but they close up to nothing
        # at the luff so that they meet flush on the mast and the forestay.
        return sail.point(u, v) + sail.normal(v) * (off * min(1.0, u / P.SAIL_LUFF_CLOSE))

    cloth = _grid(f"_{sail.name}_cloth", collection, detail.sail_cols, detail.sail_rows,
                  position, _cloth_uv(sail), flutter_weight)
    parts = [cloth]

    if sail.name == "mainsail" and detail.battens:
        for vb in P.MAIN_BATTENS:
            dv = 0.007
            u0 = 1.0 - 1.15 / max(sail.chord(vb), 1.0)
            strip_off = off + side * 0.004
            parts.append(
                _grid(
                    f"_{sail.name}_batten", collection, 12, 1,
                    lambda a, b, vb=vb, dv=dv, u0=u0, so=strip_off: (
                        sail.point(u0 + a * (1.0 - u0), vb + (b - 0.5) * 2 * dv)
                        + sail.normal(vb) * so
                    ),
                    lambda a, b, vb=vb, dv=dv, u0=u0: _cloth_uv(sail)(
                        u0 + a * (1.0 - u0), vb + (b - 0.5) * 2 * dv),
                    lambda a, b, vb=vb, u0=u0: flutter_weight(u0 + a * (1.0 - u0), vb),
                )
            )
    parts.append(_decal(sail, side, collection))
    return parts


def _solve_z(sail: Sail, u: float, z: float) -> float:
    """The v at which the sail's section at `u` is at height `z` (z rises with v)."""
    lo, hi = 0.0, 1.0
    for _ in range(40):
        mid = 0.5 * (lo + hi)
        if sail.point(u, mid).z < z:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def _outline(sail: Sail, n: int = 60) -> list:
    """The sail's edge as (h, z) points, h running along the horizontal chord."""
    h = _chord_dir(sail, 0.5)
    o = sail.point(0.0, 0.0)
    edges = [(0.0, i / n) for i in range(n + 1)]  # luff, up
    edges += [(i / n, 1.0) for i in range(n + 1)]  # head
    edges += [(1.0, 1.0 - i / n) for i in range(n + 1)]  # leech, down
    edges += [(1.0 - i / n, 0.0) for i in range(n + 1)]  # foot, back to the tack
    pts = []
    for u, v in edges:
        p = sail.point(u, v)
        pts.append(((p - o).dot(h), p.z))
    return pts


def _chord_dir(sail: Sail, v: float) -> Vector:
    """Horizontal unit vector along the chord, luff to leech: `Z x normal`."""
    n = sail.normal(v)
    return Vector((-n.y, n.x, 0.0)).normalized()


def _span_at(outline: list, z: float):
    """The (h_min, h_max) where the horizontal line at `z` crosses the outline."""
    xs = []
    for (h0, z0), (h1, z1) in zip(outline, outline[1:] + outline[:1]):
        if (z0 <= z) != (z1 <= z):
            xs.append(h0 + (h1 - h0) * (z - z0) / (z1 - z0))
    return (min(xs), max(xs)) if len(xs) >= 2 else None


def _fit(outline: list, zc: float):
    """Widest logo centred at height `zc` that stays `SAIL_LOGO_MARGIN` inside.

    Returns (width, h_centre) or None. Feasibility is monotone in the width, so
    this bisects: a wider banner is taller, and both have to clear the luff, the
    leech, the head and the foot along its whole height.
    """
    m = P.SAIL_LOGO_MARGIN
    aspect = P.LOGO_PIXELS[1] / P.LOGO_PIXELS[0]

    def room(w):
        half = 0.5 * w * aspect + m
        spans = [_span_at(outline, zc + half * k / 10.0) for k in range(-10, 11)]
        if any(s is None for s in spans):
            return None
        lo = max(s[0] for s in spans) + m
        hi = min(s[1] for s in spans) - m
        return (lo, hi) if hi - lo >= w else None

    if room(0.2) is None:
        return None
    lo_w, hi_w = 0.2, 8.0
    for _ in range(40):
        mid = 0.5 * (lo_w + hi_w)
        if room(mid) is None:
            hi_w = mid
        else:
            lo_w = mid
    lo, hi = room(lo_w)
    return lo_w, 0.5 * (lo + hi)


def logo_layout(sail: Sail) -> dict:
    """Where the logo sits on a sail: a rectangle in the vertical chord plane.

    The sails' normals are horizontal, so the plane through a chord contains the
    world vertical, and a rectangle with a horizontal baseline is simply `h` along
    the chord and `z` up. The decal is laid out in those two coordinates and each
    corner is then projected onto the cambered sail (`_project`), which is what
    keeps the flag a true rectangle: laying it out in the sail's own (u, v) would
    shear it, because the chord changes length up the sail and the boom end rises.
    The mainsail takes `SAIL_LOGO_WIDTH` of its chord at the logo's centre; the jib
    takes the widest banner that fits inside its edges (`_fit`).
    """
    aspect = P.LOGO_PIXELS[1] / P.LOGO_PIXELS[0]
    o = sail.point(0.0, 0.0)
    h = _chord_dir(sail, 0.5)
    outline = _outline(sail)
    if sail.logo_centre is not None:
        vc = sail.logo_centre
        zc = sail.z_foot + vc * sail.luff_height
        width = P.SAIL_LOGO_WIDTH * sail.chord(vc)
        lo, hi = _span_at(outline, zc)
        hc = 0.5 * (lo + hi)
    else:
        best = None
        lo_c, hi_c = P.SAIL_LOGO_CENTRE_RANGE
        for k in range(61):
            zc_try = sail.z_foot + (lo_c + (hi_c - lo_c) * k / 60) * sail.luff_height
            fit = _fit(outline, zc_try)
            if fit and (best is None or fit[0] > best[0]):
                best = (fit[0], fit[1], zc_try)
        width, hc, zc = best
    return {
        "origin": o, "h": h, "zc": zc, "hc": hc, "width": width,
        "height": width * aspect, "centre_v": (zc - sail.z_foot) / sail.luff_height,
    }


def _project(sail: Sail, o: Vector, h: Vector, h_target: float, z_target: float,
             guess: tuple) -> tuple:
    """(u, v) of the sail point whose chord coordinate and height are given."""

    def f(u, v):
        p = sail.point(u, v)
        return (p - o).dot(h) - h_target, p.z - z_target

    u, v = guess
    for _ in range(12):
        f0 = f(u, v)
        e = 1e-5
        fu = f(u + e, v)
        fv = f(u, v + e)
        a, b = (fu[0] - f0[0]) / e, (fv[0] - f0[0]) / e
        c, d = (fu[1] - f0[1]) / e, (fv[1] - f0[1]) / e
        det = a * d - b * c
        if abs(det) < 1e-12:
            break
        u -= (d * f0[0] - b * f0[1]) / det
        v -= (-c * f0[0] + a * f0[1]) / det
    return u, v


def _decal(sail: Sail, side: int, collection):
    """The logo on one face, UV 0-1, reading left to right as seen from that face."""
    detail = lod.current()
    lay = logo_layout(sail)
    off = side * (0.5 * P.SAIL_FACE_GAP + P.SAIL_LOGO_OFFSET)
    cols, rows = (24, 4) if detail.name == "hi" else (8, 2)
    o, h = lay["origin"], lay["h"]
    guess = (0.5, lay["centre_v"])
    cache = {}

    def at(s, t):
        # Seen from port (side +1) the luff is on the left, so text runs luff ->
        # leech; seen from starboard it runs leech -> luff.
        s_h = s if side > 0 else 1.0 - s
        key = (round(s, 6), round(t, 6))
        if key not in cache:
            cache[key] = _project(
                sail, o, h, lay["hc"] + (s_h - 0.5) * lay["width"],
                lay["zc"] + (t - 0.5) * lay["height"], guess)
        u, v = cache[key]
        return sail.point(u, v) + sail.normal(v) * off, u, v

    return _grid(
        f"_{sail.name}_logo", collection, cols, rows,
        lambda s, t: at(s, t)[0],
        lambda s, t: (s, t),
        lambda s, t: flutter_weight(at(s, t)[1], at(s, t)[2]),
    )


def build(collection) -> dict[str, bpy.types.Object]:
    out = {}
    for sail in (main_sail(), jib()):
        for side, suffix in ((1, "port"), (-1, "stbd")):
            parts = _face(sail, side, collection)
            # The decal is the last part, so its faces are the last polygons after
            # the join: material slot 1 is the logo, slot 0 the cloth.
            decal_faces = len(parts[-1].data.polygons)
            obj = lib_mesh.join(parts, f"{sail.name}_{suffix}")
            # Faces point outward: toward port for the port face, else starboard.
            _orient(obj, sail, side, decal_faces)
            out[f"{sail.name}_{suffix}"] = obj
    return out


def _orient(obj, sail: Sail, side: int, decal_faces: int) -> None:
    """Make every face's normal point away from the sail, toward its own side."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.normal_update()
    want = sail.normal(0.4) * side
    bm.faces.ensure_lookup_table()
    first_decal = len(bm.faces) - decal_faces
    for f in bm.faces:
        if f.normal.dot(want) < 0:
            f.normal_flip()
        f.smooth = True
        f.material_index = 1 if f.index >= first_decal else 0
    bm.to_mesh(obj.data)
    bm.free()
    colours = obj.data.color_attributes
    if "Col" in colours:
        colours.active_color = colours["Col"]
        colours.render_color_index = list(colours).index(colours["Col"])
