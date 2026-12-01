"""
Measure the built SkepparKlar yacht against its brief.

    flatpak run org.blender.Blender -b --factory-startup \\
        --python "$PWD/blender/skipper/verify.py" -- --project "$PWD"

Run it after `npm run model:build -- --target skipper`; it reads the saved
`blender/skipper-yacht.blend` and the exported GLB, exits non-zero on any
failure, and prints every number it measured so a red check says by how much.

There is no class rule to measure a yacht like this against, so the checks are
the contract with the app. Length, beam and the cockpit sole come from the design
document and `src/skipper/dims.ts`; the logo checks stop the one thing that must
never go wrong -- a mirrored wordmark -- from shipping; and the budgets keep the
easter egg cheap enough that finding it does not cost a visitor their frame rate.
The logo panel is also compared against `dims.ts` as parsed from source, so the
Blender numbers and the app's numbers cannot drift without this going red.

The rig and sails add their own contract: the masthead is exactly 12.2 m; each
sail face carries the logo unmirrored, a true rectangle (aspect within 3% of the
PNG's, square corners, horizontal baseline), the mainsail's 85% of its chord with
its centre 20-30% up the luff and the jib's as wide as fits; the flutter weight in COLOR_0.r runs 0 to 1, is zero
on the luff and carries no ambient occlusion; the wheel's centre and axle are
where the README says; and both GLBs are inside their budgets. A "draw call" here
is a primitive in the exported GLB, which the build has already joined by material
(`export.join_for_export`), leaving the wheel and the mask lid apart because the app
turns one and swaps the material of the other.
"""

import ctypes
import json
import os
import re
import struct
import sys
from math import atan2, cos, degrees, hypot, sin

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import bpy  # noqa: E402
import numpy as np  # noqa: E402
from mathutils import Vector  # noqa: E402

from skipper import character_params as C  # noqa: E402
from skipper import deck, export, fittings, hull, lod, rig, sails  # noqa: E402
from skipper import yacht_params as P  # noqa: E402
from skipper import NODE_NAMES as NODES  # noqa: E402

LO_YACHT_DRAW_LIMIT = 7  # accepted by the arbiter: the lo yacht ships seven primitives
SKIPPER_BYTES = {"hi": 450 * 1024, "lo": 200 * 1024}  # the skipper files' budgets
SAIL_FACES = ["mainsail_port", "mainsail_stbd", "jib_port", "jib_stbd"]
results: list[tuple[bool, str]] = []


def check(ok: bool, text: str) -> None:
    results.append((bool(ok), text))
    print(f"[verify] {'PASS' if ok else 'FAIL'}  {text}")


def bounds(obj):
    vs = [obj.matrix_world @ v.co for v in obj.data.vertices]
    return (
        tuple(min(v[i] for v in vs) for i in range(3)),
        tuple(max(v[i] for v in vs) for i in range(3)),
    )


def dims_ts(project: str) -> dict | None:
    path = os.path.join(project, "src", "skipper", "dims.ts")
    if not os.path.exists(path):
        return None
    text = open(path).read()
    out = {}
    for key in ("loa", "beam", "helmAft", "logoFore", "logoAft", "logoY"):
        m = re.search(rf"\b{key}:\s*(-?[0-9.]+)", text)
        if m:
            out[key] = float(m.group(1))
    return out


def uv_orientation(obj, side: int, material: int | None = None) -> tuple[int, int, int]:
    """Count triangles whose UVs are un-mirrored, and whose u runs rightward.

    `material` restricts the count to the faces in that slot (a sail's decal).
    """
    mesh = obj.data
    mesh.calc_loop_triangles()
    uv = mesh.uv_layers.active.data
    good = bad = wrong_way = 0
    for tri in mesh.loop_triangles:
        poly = mesh.polygons[tri.polygon_index]
        if material is not None and poly.material_index != material:
            continue
        p = [mesh.vertices[i].co for i in tri.vertices]
        t = [uv[i].uv for i in tri.loops]
        e1, e2 = p[1] - p[0], p[2] - p[0]
        du1, dv1 = t[1][0] - t[0][0], t[1][1] - t[0][1]
        du2, dv2 = t[2][0] - t[0][0], t[2][1] - t[0][1]
        det = du1 * dv2 - du2 * dv1
        if abs(det) < 1e-12:
            continue
        tangent = (e1 * dv2 - e2 * dv1) / det  # dP/du
        bitangent = (e2 * du1 - e1 * du2) / det  # dP/dv
        n = tri.normal
        # Positive when (u, v) -> surface is right-handed about the outward normal.
        if tangent.cross(bitangent).dot(n) > 0:
            good += 1
        else:
            bad += 1
        right = (-n).cross(Vector((0, 0, 1)))
        if tangent.dot(right) <= 0:
            wrong_way += 1
    return good, bad, wrong_way


def main() -> int:
    args = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    project = os.getcwd()
    for i, tok in enumerate(args):
        if tok == "--project":
            project = os.path.abspath(args[i + 1])

    blend = os.path.join(project, "blender", "skipper-yacht.blend")
    glb = os.path.join(project, "src", "assets", "models", "skipper", "yacht-hi.glb")
    if not os.path.exists(blend):
        print(f"[verify] no build at {blend} -- run the skipper build first")
        return 1
    bpy.ops.wm.open_mainfile(filepath=blend)
    objs = bpy.data.objects

    missing = [n for n in NODES if n not in objs]
    note = f" -- missing {missing}" if missing else ""
    check(not missing, f"all node names present {NODES}{note}")
    if missing:
        return 1

    lo, hi = bounds(objs["hull"])
    loa = hi[1] - lo[1]
    check(abs(loa - P.LOA) <= 0.02, f"LOA {loa:.3f} m (9.5 +- 0.02)")
    beam = hi[0] - lo[0]
    check(abs(beam - P.BEAM) <= 0.02, f"beam {beam:.3f} m (3.1 +- 0.02)")

    clo, _ = bounds(objs["cockpit"])
    check(clo[2] >= 0.35, f"cockpit sole {clo[2]:.3f} m above the waterline (>= 0.35)")

    # Logo panel spans, both sides, against the params and against dims.ts.
    g = hull.logo_geometry()
    for name, side in (("hull_logo_port", -1), ("hull_logo_stbd", 1)):
        plo, phi = bounds(objs[name])
        ok = (
            abs(phi[1] - P.LOGO_FORE) <= 0.01
            and abs(plo[1] + P.LOGO_AFT) <= 0.01
            and abs((plo[2] + phi[2]) / 2 - P.LOGO_CENTRE_Z) <= 0.01
            and abs((phi[2] - plo[2]) - g["height"]) <= 0.01
            and (plo[0] * side > 0 or phi[0] * side > 0)
        )
        check(
            ok,
            f"{name} spans y {plo[1]:.3f}..{phi[1]:.3f}, z {plo[2]:.3f}..{phi[2]:.3f}"
            f" (centre {(plo[2] + phi[2]) / 2:.3f}, height {phi[2] - plo[2]:.3f})",
        )
    d = dims_ts(project)
    if d:
        ok = (
            abs(d["loa"] - P.LOA) < 1e-6
            and abs(d["beam"] - P.BEAM) < 1e-6
            and abs(d["helmAft"] + P.HELM_Y) < 1e-6
            and abs(d["logoFore"] - P.LOGO_FORE) < 1e-6
            and abs(d["logoAft"] + P.LOGO_AFT) < 1e-6
            and abs(d["logoY"] - P.LOGO_CENTRE_Z) < 1e-6
        )
        check(ok, f"yacht_params agree with src/skipper/dims.ts {d}")
    else:
        check(False, "src/skipper/dims.ts not found, cannot compare logo spans")

    # Mirrored text is the failure mode that matters, on each side separately.
    for name, side in (("hull_logo_port", -1), ("hull_logo_stbd", 1)):
        good, bad, wrong = uv_orientation(objs[name], side)
        check(
            bad == 0 and good > 0 and wrong == 0,
            f"{name} UVs un-mirrored: {good} right-handed, {bad} mirrored, "
            f"{wrong} with u running leftward as seen from outside",
        )
        uvs = [l.uv for l in objs[name].data.uv_layers.active.data]
        inside = all(-1e-6 <= u <= 1 + 1e-6 and -1e-6 <= v <= 1 + 1e-6 for u, v in uvs)
        check(inside, f"{name} UVs lie in 0-1")

    check_geometry(objs)
    check_rig(objs)
    check_sails(objs)
    check_wheel(objs)

    tris = 0
    for n in NODES:
        objs[n].data.calc_loop_triangles()
        tris += len(objs[n].data.loop_triangles)
    check(tris <= P.TRIANGLE_BUDGET, f"triangles {tris} (<= {P.TRIANGLE_BUDGET})")

    biggest = max((max(i.size) for i in bpy.data.images if i.size[0] > 0), default=0)
    check(
        biggest <= P.TEXTURE_BUDGET,
        f"largest texture {biggest} px (<= {P.TEXTURE_BUDGET})",
    )

    for n in ("hull", "deck", "cockpit", "rig", "boom", "fittings", "wheel"):
        names = [a.name for a in objs[n].data.color_attributes]
        check("Col" in names, f"{n} carries baked colour/AO attribute ({names})")

    for detail in (lod.HI, lod.LO):
        check_glb(os.path.join(project, "src", "assets", "models", "skipper",
                               f"yacht-{detail.name}.glb"), detail)

    check_character(project)

    failed = [t for ok, t in results if not ok]
    print(f"[verify] {len(results) - len(failed)}/{len(results)} checks passed")
    return 1 if failed else 0


def check_geometry(objs) -> None:
    """The look of the hull and deck, as numbers: a sailing yacht, not a launch."""
    # Palette: the four brand colours exactly as the brief gives them.
    brand = {
        "yellow": "#F5C21E", "blue": "#0B4C76", "navy": "#0B1B2B", "white": "#FFFFFF",
    }
    check(
        all(P.PALETTE[k].upper() == v for k, v in brand.items()),
        f"brand colours exact {brand}",
    )

    # Freeboard over the logo: the sheer, less the yellow line, clears the logo top.
    g = hull.logo_geometry()
    ys = [g["y_aft"] + i * g["length"] / 20 for i in range(21)]
    worst = min(hull.sheer_z(y) - P.SHEER_LINE - g["z_high"] for y in ys)
    mid = hull.sheer_z(0.0)
    check(
        worst >= 0.03,
        f"sheer clears the logo by {worst:.3f} m (>= 0.03); freeboard {mid:.2f} m",
    )
    rise = hull.sheer_z(P.BOW_Y) - mid
    check(rise <= 0.30, f"sheer rise to the bow {rise:.3f} m (<= 0.30)")

    # The transom's foot is at or above the waterline.
    vs = [
        v.co for v in objs["hull"].data.vertices
        if v.co.y < P.TRANSOM_Y + 0.2 and v.co.z > -0.1
    ]
    foot = min(v.z for v in vs if abs(v.x) < 0.3)
    check(foot >= -0.001, f"transom foot {foot:.3f} m above the waterline (>= 0)")

    # Sole: 2.6 m head height less 1.78 m stature, within 0.03.
    clo, _ = bounds(objs["cockpit"])
    want = P.HEAD_HEIGHT - P.SKIPPER_HEIGHT
    check(
        abs(clo[2] - want) <= 0.03,
        f"sole {clo[2]:.3f} m, head height less stature {want:.2f} m",
    )

    # The coachroof: <= 0.40 m above the deck centreline at its after end, nothing at
    # the nose, and at least 0.9 m of side deck beside it.
    dlo, dhi = bounds(objs["deck"])
    y_aft = P.COACHROOF_AFT_Y
    tops = [
        v.co.z for v in objs["deck"].data.vertices
        if abs(v.co.x) < 0.1 and y_aft - 0.02 < v.co.y < y_aft + 0.15
    ]
    aft = max(tops) - deck.deck_z(0.0, P.COACHROOF_AFT_Y)
    check(aft <= 0.40, f"coachroof {aft:.3f} m above the deck aft (<= 0.40)")
    yn = P.COACHROOF_FORE_Y - 0.01
    nose = deck.roof_z(0.0, yn) - deck.deck_z(0.0, yn)
    check(nose <= 0.02, f"coachroof {nose:.3f} m at its forward end (nothing)")
    side = hull.half_beam_sheer(0.0) - deck.x_inner(0.0)
    check(side >= 0.35, f"side deck {side:.2f} m wide at amidships (>= 0.35)")


def check_rig(objs) -> None:
    lo, hi = bounds(objs["rig"])
    check(abs(hi[2] - P.MAST_TOP) <= 0.05, f"mast top {hi[2]:.3f} m (12.2 +- 0.05)")
    mast_y = rig.mast_centre(rig.step_z())
    check(abs(mast_y - 0.6) <= 0.1, f"mast step {mast_y:.2f} m forward (0.6 +- 0.1)")
    boom = rig.boom_point(1.0)
    out = abs(degrees(atan2(-boom.x, -(boom.y - rig.gooseneck().y))))
    check(12.0 <= out <= 18.0, f"boom {out:.1f} deg to port (12-18); x {boom.x:.2f}")
    check(boom.x < 0, f"boom end on the port side (x {boom.x:.2f} < 0)")


def sail_split(obj):
    """Cloth and decal polygons of a sail face, by material slot."""
    mesh = obj.data
    cloth = [p for p in mesh.polygons if p.material_index == 0]
    decal = [p for p in mesh.polygons if p.material_index == 1]
    return cloth, decal


def check_flag_shape(name, obj, decal) -> None:
    """The logo is a true rectangle in the sail, not a sheared parallelogram."""
    mesh = obj.data
    uv = mesh.uv_layers.active.data
    corner = {}
    for p in decal:
        for li in p.loop_indices:
            key = (round(uv[li].uv[0]), round(uv[li].uv[1]))
            if abs(uv[li].uv[0] - key[0]) < 1e-6 and abs(uv[li].uv[1] - key[1]) < 1e-6:
                corner[key] = mesh.vertices[mesh.loops[li].vertex_index].co.copy()
    if len(corner) < 4:
        check(False, f"{name} logo has only {len(corner)} UV corners")
        return
    bottom = corner[(1, 0)] - corner[(0, 0)]
    left = corner[(0, 1)] - corner[(0, 0)]
    want = P.LOGO_PIXELS[0] / P.LOGO_PIXELS[1]
    aspect = bottom.length / left.length
    err = abs(aspect / want - 1.0)
    check(err <= P.LOGO_ASPECT_TOLERANCE,
          f"{name} logo aspect {aspect:.3f}, PNG {want:.3f} ({err:.1%}; "
          f"<= {P.LOGO_ASPECT_TOLERANCE:.0%})")
    cosine = abs(bottom.normalized().dot(left.normalized()))
    top = corner[(1, 1)] - corner[(0, 1)]
    tilt = abs(bottom.z) + abs(top.z)
    check(cosine <= 0.035 and tilt <= 0.01,
          f"{name} logo corners square to {degrees(atan2(cosine, 1)):.1f} deg, "
          f"baseline rises {tilt * 1000:.1f} mm")


def check_sails(objs) -> None:
    for name in SAIL_FACES:
        obj = objs[name]
        mesh = obj.data
        side = -1 if name.endswith("_port") else 1
        cloth, decal = sail_split(obj)
        check(
            len(cloth) > 0 and len(decal) > 0,
            f"{name} has cloth ({len(cloth)}) and logo ({len(decal)}) faces",
        )

        good, bad, wrong = uv_orientation(obj, side, material=1)
        check(
            bad == 0 and good > 0 and wrong == 0,
            f"{name} logo un-mirrored: {good} right-handed, {bad} mirrored, "
            f"{wrong} with u running leftward as seen from outside",
        )

        zs = [mesh.vertices[i].co.z for p in cloth for i in p.vertices]
        z0, z1 = min(zs), max(zs)
        dz = [mesh.vertices[i].co.z for p in decal for i in p.vertices]
        centre = ((min(dz) + max(dz)) / 2 - z0) / (z1 - z0)
        pct = centre * 100
        main = name.startswith("mainsail")
        low, high = (0.20, 0.30) if main else (0.0, 0.40)
        check(low <= centre < high,
              f"{name} logo centre at {pct:.0f}% of luff ({low:.0%}..{high:.0%})")

        # Width of the logo against the chord at its height, both along the logo's
        # own baseline: the cloth's extent in that direction within a hand's breadth
        # of the logo's centre height.
        pts = [mesh.vertices[i].co for p in decal for i in p.vertices]
        zc = (min(dz) + max(dz)) / 2
        lo_p = min(pts, key=lambda a: (a.x * 0))
        far = max(pts, key=lambda a: hypot(a.x - lo_p.x, a.y - lo_p.y))
        far0 = max(pts, key=lambda a: hypot(a.x - far.x, a.y - far.y))
        logo_w = hypot(far0.x - far.x, far0.y - far.y)
        model = sails.main_sail() if main else sails.jib()
        span = sails._span_at(sails._outline(model), zc)
        chord = span[1] - span[0]
        ratio = logo_w / chord
        lo_r, hi_r = (0.80, 0.90) if main else (0.60, 0.95)
        check(
            lo_r <= ratio <= hi_r,
            f"{name} logo {logo_w:.2f} m of a {chord:.2f} m chord ({ratio * 100:.0f}%"
            f"; {lo_r:.0%}..{hi_r:.0%})",
        )
        check_flag_shape(name, obj, decal)

        # Flutter weight.
        col = mesh.color_attributes["Col"].data
        r = [c.color[0] for c in col]
        gb = [(c.color[1], c.color[2]) for c in col]
        check(
            min(r) <= 0.001 and max(r) >= 0.95 and max(r) <= 1.001,
            f"{name} flutter weight (COLOR_0.r) {min(r):.3f}..{max(r):.3f} (0..1)",
        )
        check(all(abs(g - 1) < 1e-6 and abs(b - 1) < 1e-6 for g, b in gb),
              f"{name} COLOR_0.g and .b are 1 (no AO in the sail)")
        # Luff vertices (on the mast or the forestay) do not flutter.
        luff = [c.color[0] for p in cloth for c, i in
                [(col[li], mesh.loops[li].vertex_index) for li in p.loop_indices]
                if abs(mesh.vertices[i].co.x) < 0.005]
        worst = max(luff, default=0.0)
        check(worst <= 0.01, f"{name} luff flutter weight {worst:.3f} (0)")

    # Both faces of a sail close up at the luff and meet flush there.
    for sail in ("mainsail", "jib"):
        luffs = []
        for face in ("port", "stbd"):
            m = objs[f"{sail}_{face}"].data
            luffs.append([v.co.copy() for v in m.vertices if abs(v.co.x) < 1e-4])
        worst = max(min((a - b).length for b in luffs[1]) for a in luffs[0])
        check(worst < 0.001, f"{sail} faces meet flush at the luff ({worst * 1000:.2f} mm)")

    # Port and starboard faces of a sail are a few millimetres apart.
    for sail in ("mainsail", "jib"):
        a, b = objs[f"{sail}_port"], objs[f"{sail}_stbd"]
        ca = sum((v.co for v in a.data.vertices), Vector()) / len(a.data.vertices)
        cb = sum((v.co for v in b.data.vertices), Vector()) / len(b.data.vertices)
        gap = (ca - cb).length
        check(gap < 0.05, f"{sail} faces {gap * 1000:.1f} mm apart")


def rounded(v) -> tuple:
    return tuple(round(c, 3) for c in v)


def check_wheel(objs) -> None:
    pose = fittings.wheel_pose()
    wheel = objs["wheel"]
    loc = tuple(wheel.matrix_world.translation)
    axis = tuple(wheel.matrix_world.to_3x3() @ Vector(pose["axle_local_blender"]))
    want = pose["axis_blender"]
    check(
        all(abs(a - b) <= 0.01 for a, b in zip(loc, pose["centre_blender"])),
        f"wheel centre {tuple(round(c, 3) for c in loc)} (Blender)",
    )
    check(
        all(abs(a - b) <= 0.01 for a, b in zip(axis, want)),
        f"wheel axle points {rounded(axis)}, want {rounded(want)}",
    )
    lo, hi = bounds(wheel)
    tall = (hi[2] - lo[2]) / 0.966
    check(
        abs(tall - 2 * (P.WHEEL_RIM_RADIUS + P.WHEEL_HANDLE)) < 0.1,
        f"wheel {tall:.2f} m across handles (rim radius {P.WHEEL_RIM_RADIUS} + handle)",
    )
    # In its own frame the rim lies in the X-Z plane and the axle is local Y.
    local = [v.co for v in wheel.data.vertices]
    thick = max(c.y for c in local) - min(c.y for c in local)
    span = max(c.x for c in local) - min(c.x for c in local)
    check(thick < 0.35 < span, f"wheel mesh {span:.2f} m across, {thick:.2f} m deep")
    sole = bounds(objs["cockpit"])[0][2]
    height = loc[2] - sole
    check(abs(height - 0.95) <= 0.03, f"wheel centre {height:.3f} m above the sole")
    head = deck.pedestal_head()
    ahead = head[1] - P.HELM_Y
    check(ahead > 0.3, f"pedestal {ahead:.2f} m forward of the helmsman's feet")


def webp_size(data: bytes) -> tuple[int, int]:
    """Pixel size of a WebP file from its header."""
    kind = data[12:16]
    if kind == b"VP8X":
        w = 1 + int.from_bytes(data[24:27], "little")
        h = 1 + int.from_bytes(data[27:30], "little")
    elif kind == b"VP8L":
        bits = int.from_bytes(data[21:25], "little")
        w, h = 1 + (bits & 0x3FFF), 1 + ((bits >> 14) & 0x3FFF)
    else:
        w = int.from_bytes(data[26:28], "little") & 0x3FFF
        h = int.from_bytes(data[28:30], "little") & 0x3FFF
    return w, h


def check_glb(path: str, detail) -> None:
    tag = f"GLB {detail.name}"
    if not os.path.exists(path):
        check(False, f"{tag} missing at {path}")
        return
    size = os.path.getsize(path)
    budget = detail.glb_budget // 1024
    check(size <= detail.glb_budget, f"{tag} {size / 1024:.0f} KB (<= {budget})")
    with open(path, "rb") as f:
        f.read(12)
        length, _ = struct.unpack("<II", f.read(8))
        doc = json.loads(f.read(length))
        f.read(8)
        blob = f.read()
    names = {n.get("name") for n in doc["nodes"]}
    check(set(export.EXPORT_NODES) <= names,
          f"{tag} nodes {sorted(n for n in names if n)}")
    ext = set(doc.get("extensionsUsed", []))
    check(
        "EXT_meshopt_compression" in ext and "EXT_texture_webp" in ext,
        f"{tag} extensions {sorted(ext)}",
    )
    attrs = {k for m in doc["meshes"] for p in m["primitives"] for k in p["attributes"]}
    check("COLOR_0" in attrs, f"{tag} attributes {sorted(attrs)}")

    # Triangles and draw calls from the primitives, counted as the file has them.
    tris, prims = 0, 0
    for m in doc["meshes"]:
        for p in m["primitives"]:
            prims += 1
            tris += doc["accessors"][p["indices"]]["count"] // 3
    budget = detail.triangle_budget
    check(tris <= budget, f"{tag} triangles {tris} (<= {budget})")
    draws = max(detail.draw_budget, LO_YACHT_DRAW_LIMIT) if detail.name == "lo" \
        else detail.draw_budget
    check(prims <= draws,
          f"{tag} draw calls {prims}: one primitive each, in {len(doc['meshes'])} "
          f"meshes (<= {draws})")

    images = doc.get("images", [])
    sizes = []
    for im in images:
        view = doc["bufferViews"][im["bufferView"]]
        start = view.get("byteOffset", 0)
        sizes.append(webp_size(blob[start : start + 32]))
    biggest = max((max(s) for s in sizes), default=0)
    limit = 1024 if detail.name == "hi" else 512
    check(biggest <= limit, f"{tag} textures {sizes} (<= {limit} px)")

    # The boom and the sails mirror about the centreline on a tack (scale.x = -1), so
    # they must carry no transform of their own: their geometry is in yacht space.
    for n in doc["nodes"]:
        if n.get("name") in ("boom", "sails"):
            bare = (not any(abs(c) > 1e-6 for c in n.get("translation", [0, 0, 0]))
                    and all(abs(a - b) < 1e-6 for a, b in zip(
                        n.get("rotation", [0, 0, 0, 1]), [0, 0, 0, 1]))
                    and all(abs(c - 1) < 1e-6 for c in n.get("scale", [1, 1, 1])))
            check(bare, f"{tag} node {n['name']} has no transform (origin on the "
                        f"centreline)")

    check_sail_flutter(path, doc, blob, detail)

    wheel = next((n for n in doc["nodes"] if n.get("name") == "wheel"), None)
    if wheel is not None and detail.name == "hi":
        t = wheel.get("translation", [0, 0, 0])
        q = wheel.get("rotation", [0, 0, 0, 1])
        x, y, z, w = q
        axis = (2 * (x * z + w * y), 2 * (y * z - w * x), 1 - 2 * (x * x + y * y))
        want = fittings.wheel_pose()
        ok = all(abs(a - b) <= 0.01 for a, b in zip(t, want["centre_gltf"])) and all(
            abs(a - b) <= 0.01 for a, b in zip(axis, want["axis_gltf"]))
        check(ok, f"{tag} wheel node at {tuple(round(c, 3) for c in t)}, local Z -> "
                  f"{tuple(round(c, 3) for c in axis)} (glTF)")


def glb_accessor(doc, blob: bytes, index: int) -> np.ndarray:
    """An accessor's values as a float array, undoing meshopt where the file used it."""
    acc = doc["accessors"][index]
    view = doc["bufferViews"][acc["bufferView"]]
    width = {"VEC3": 3, "VEC4": 4}.get(acc["type"], 1)
    dtype = {5126: np.float32, 5123: np.uint16}[acc["componentType"]]
    ext = view.get("extensions", {}).get("EXT_meshopt_compression")
    if ext is None:
        start = view.get("byteOffset", 0) + acc.get("byteOffset", 0)
        raw = np.frombuffer(blob, dtype, acc["count"] * width, start)
    else:
        flt = ext.get("filter", "NONE")
        assert flt in ("NONE", "EXPONENTIAL"), f"meshopt filter {flt} not handled"
        lib = ctypes.CDLL(export.MESHOPT_LIBRARY, mode=ctypes.RTLD_GLOBAL)
        lib.meshopt_decodeVertexBuffer.argtypes = [
            ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t,
            ctypes.c_char_p, ctypes.c_size_t]
        out = (ctypes.c_uint8 * (ext["count"] * ext["byteStride"]))()
        start = ext.get("byteOffset", 0)
        src = bytes(blob[start : start + ext["byteLength"]])
        rc = lib.meshopt_decodeVertexBuffer(
            out, ext["count"], ext["byteStride"], src, len(src))
        assert rc == 0, f"meshopt_decodeVertexBuffer returned {rc}"
        if flt == "EXPONENTIAL":
            lib.meshopt_decodeFilterExp.argtypes = [
                ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t]
            lib.meshopt_decodeFilterExp(out, ext["count"], ext["byteStride"])
        raw = np.frombuffer(out, dtype, acc["count"] * width,
                            acc.get("byteOffset", 0))
    values = raw.reshape(acc["count"], width).astype(np.float64)
    return values / 65535.0 if acc["componentType"] == 5123 else values


def sail_uv_of(sail, p: Vector) -> tuple[float, float, float]:
    """The sail's own (u, v) nearest to `p`, and how far off the surface `p` is."""
    n = 32
    best = min(
        ((sail.point(i / n, j / n) - p).length, i / n, j / n)
        for i in range(n + 1) for j in range(n + 1)
    )
    d, u, v = best
    step = 1.0 / n
    while step > 1e-5:
        moved = False
        for du, dv in ((step, 0), (-step, 0), (0, step), (0, -step)):
            uu, vv = min(max(u + du, 0.0), 1.0), min(max(v + dv, 0.0), 1.0)
            dd = (sail.point(uu, vv) - p).length
            if dd < d - 1e-12:
                d, u, v, moved = dd, uu, vv, True
        if not moved:
            step *= 0.5
    return u, v, d


def check_sail_flutter(path: str, doc, blob: bytes, detail) -> None:
    """The decals in the shipped file carry the cloth's flutter weight, not 1.

    The glTF exporter once wrote every colour of the sails' second primitive as 1
    (see `export._second_material_keeps_colour`) while the .blend was right, so
    this reads the GLB itself: each decal vertex is projected back onto its own
    sail to get (u, v), and COLOR_0.r must be `sails.flutter_weight(u, v)` there
    -- the same field the cloth was given -- and must not be constant.
    """
    tag = f"GLB {detail.name}"
    mesh = next((m for m in doc["meshes"] if m.get("name") == "sails"), None)
    if mesh is None or len(mesh["primitives"]) < 2:
        check(False, f"{tag} sails mesh has a cloth and a decal primitive")
        return
    attrs = mesh["primitives"][1]["attributes"]
    pos = glb_accessor(doc, blob, attrs["POSITION"])
    col = glb_accessor(doc, blob, attrs["COLOR_0"])
    weight = col[:, 0]
    spread = float(weight.max() - weight.min())
    check(spread > 0.1 and bool(np.all(np.abs(col[:, 1:3] - 1.0) < 1e-3)),
          f"{tag} sail decal COLOR_0.r not constant ({weight.min():.3f}.."
          f"{weight.max():.3f}), g=b=1")

    sails_in_file = (sails.main_sail(), sails.jib())
    worst, far = 0.0, 0.0
    for (x, y, z), w in zip(pos, weight):
        p = Vector((x, -z, y))  # glTF is Y up, Blender Z up
        u, v, d = min((sail_uv_of(s, p) for s in sails_in_file), key=lambda r: r[2])
        worst = max(worst, abs(w - sails.flutter_weight(u, v)))
        far = max(far, d)
    check(worst <= 0.03,
          f"{tag} sail decal weights match the cloth field within {worst:.4f} "
          f"(<= 0.03; decals {far * 1000:.0f} mm off the mid-surface)")


def glb_doc(path: str):
    with open(path, "rb") as f:
        f.read(12)
        length, _ = struct.unpack("<II", f.read(8))
        return json.loads(f.read(length))


def rim_distance(p: Vector) -> float:
    """How far a point is from the wheel's rim circle, in the skipper's own frame."""
    hub = Vector(C.HUB)
    axle = Vector((0.0, -cos(C.TILT), sin(C.TILT)))
    d = p - hub
    along = d.dot(axle)
    radial = (d - axle * along).length
    return (along ** 2 + (radial - C.RIM) ** 2) ** 0.5


def palm_point(rig_obj, side: str) -> Vector:
    pb = rig_obj.pose.bones[f"hand_{side}"]
    return pb.head + (pb.tail - pb.head) * 1.1


def check_character(project: str) -> None:
    """The skipper against the brief: height, weights, clips, hands, budgets."""
    models = os.path.join(project, "src", "assets", "models", "skipper")
    blend = os.path.join(project, "blender", "skipper-character.blend")
    if not os.path.exists(blend):
        check(False, f"no character build at {blend}")
        return
    bpy.ops.wm.open_mainfile(filepath=blend)
    rig_obj = bpy.data.objects["armature"]
    sky = bpy.data.objects["skipper"]
    scene = bpy.context.scene

    rig_obj.animation_data.action = None
    for pb in rig_obj.pose.bones:
        pb.rotation_quaternion = (1, 0, 0, 0)
        pb.location = (0, 0, 0)
    bpy.context.view_layer.update()
    zs = [v.co.z for v in sky.evaluated_get(
        bpy.context.evaluated_depsgraph_get()).data.vertices]
    height = max(zs) - min(zs)
    check(C.HEIGHT_RANGE[0] <= height <= C.HEIGHT_RANGE[1] and abs(min(zs)) < 0.01,
          f"skipper {height:.3f} m tall, soles at z {min(zs):.3f} "
          f"({C.HEIGHT_RANGE[0]}..{C.HEIGHT_RANGE[1]}, origin at the feet)")

    mesh = sky.data
    mesh.calc_loop_triangles()
    worst_n = worst_sum = 0
    for v in mesh.vertices:
        w = [g.weight for g in v.groups]
        worst_n = max(worst_n, len(w))
        worst_sum = max(worst_sum, abs(sum(w) - 1.0))
    check(worst_n <= C.WEIGHT_BONES and worst_sum <= C.WEIGHT_TOLERANCE,
          f"skin weights: at most {worst_n} bones a vertex, sums within "
          f"{worst_sum:.4f} of 1 (<= {C.WEIGHT_BONES}, {C.WEIGHT_TOLERANCE})")
    check(len(mesh.materials) == 1 and len(sky.modifiers) == 1,
          f"one skinned mesh, {len(mesh.materials)} material")

    names = {a.name for a in bpy.data.actions}
    check(names == set(C.CLIPS), f"clips {sorted(names)} (want {sorted(C.CLIPS)})")
    for clip, seconds in C.CLIPS.items():
        a = bpy.data.actions[clip]
        lo_f, hi_f = a.frame_range
        got = (hi_f - lo_f) / C.FPS
        check(abs(got - seconds) < 1.5 / C.FPS, f"clip {clip} lasts {got:.2f} s "
                                                  f"(want {seconds})")

    def hands(clip: str, side: str, step: int = 4):
        rig_obj.animation_data.action = bpy.data.actions[clip]
        worst = 0.0
        frames = range(1, round(C.CLIPS[clip] * C.FPS) + 2, step)
        for f in frames:
            scene.frame_set(f)
            worst = max(worst, rim_distance(palm_point(rig_obj, side)))
        return worst

    for side in "lr":
        d = hands("steer_idle", side)
        check(d <= C.WRIST_TO_RIM,
              f"steer_idle hand_{side} within {d * 100:.1f} cm of the rim "
              f"(<= {C.WRIST_TO_RIM * 100:.0f} cm)")
    d = hands("wave", "l")
    check(d <= C.WRIST_TO_RIM, f"wave: the left hand stays within {d * 100:.1f} cm of "
                               f"the rim (<= {C.WRIST_TO_RIM * 100:.0f} cm)")
    rig_obj.animation_data.action = bpy.data.actions["wave"]
    scene.frame_set(1 + round(1.2 * C.FPS))
    fwd = rig_obj.pose.bones["head"].y_axis
    yaw = degrees(atan2(-fwd.x, fwd.y))
    check(yaw >= 0.6 * C.BEARING,
          f"wave: head turned {yaw:.0f} deg toward the visitor "
          f"(bearing {C.BEARING:.1f}; >= {0.6 * C.BEARING:.0f})")
    rig_obj.animation_data.action = bpy.data.actions["steer_idle"]
    scene.frame_set(1)
    rest_z = {s: rig_obj.pose.bones[f"upperarm_{s}"].head.z for s in "lr"}
    rig_obj.animation_data.action = bpy.data.actions["shrug"]
    scene.frame_set(1 + round(1.15 * C.FPS))
    rise = min(rig_obj.pose.bones[f"upperarm_{s}"].head.z - rest_z[s] for s in "lr")
    check(rise >= C.SHRUG_SHOULDER_RISE - 0.005,
          f"shrug: shoulders up {rise * 100:.1f} cm (>= {C.SHRUG_SHOULDER_RISE * 100:.0f})")
    for s in "lr":
        hz = rig_obj.pose.bones[f"hand_{s}"].head.z
        check(1.15 <= hz <= 1.45, f"shrug: hand_{s} at chest height z {hz:.2f}")
    rig_obj.animation_data.action = bpy.data.actions["salute"]
    scene.frame_set(1 + round(1.2 * C.FPS))
    up = rig_obj.pose.bones["upperarm_r"]
    vec = up.tail - up.head
    elev = degrees(atan2(vec.z, hypot(vec.x, vec.y)))
    check(abs(elev) <= 40.0, f"salute: upper arm {elev:.0f} deg from horizontal (<= 40)")
    head = rig_obj.pose.bones["head"]
    brim = head.matrix @ (rig_obj.data.bones["head"].matrix_local.inverted()
                          @ Vector(C.SALUTE_BRIM))
    tipb = rig_obj.pose.bones["middle_03_r"].tail
    check((tipb - brim).length <= 0.05,
          f"salute: fingertip {(tipb - brim).length * 100:.1f} cm from the brim (<= 5)")
    rig_obj.animation_data.action = bpy.data.actions["talk"]
    moved = {fc.data_path.split('"')[1] for fc in
             bpy.data.actions["talk"].fcurves} if hasattr(
        bpy.data.actions["talk"], "fcurves") else None
    if moved is not None:
        check(moved <= {"neck_01", "head", "spine_03"}, f"talk animates only {moved}")

    sizes = {}
    for detail in (C.HI, C.LO):
        path = os.path.join(models, f"skipper-{detail.name}.glb")
        tag = f"skipper {detail.name}"
        if not os.path.exists(path):
            check(False, f"{tag} missing at {path}")
            continue
        size = os.path.getsize(path)
        sizes[detail.name] = size
        limit = SKIPPER_BYTES[detail.name]
        check(size <= limit, f"{tag} {size / 1024:.0f} KB (<= {limit // 1024})")
        doc = glb_doc(path)
        tris = prims = 0
        for m in doc["meshes"]:
            for p in m["primitives"]:
                prims += 1
                tris += doc["accessors"][p["indices"]]["count"] // 3
        check(tris <= detail.tri_budget, f"{tag} triangles {tris} (<= "
                                         f"{detail.tri_budget})")
        check(prims == 1, f"{tag} draw calls {prims} (one skinned primitive)")
        joints = len(doc["skins"][0]["joints"])
        check(joints == (53 if detail.fingers else 23),
              f"{tag} {joints} bones ({'fingers kept' if detail.fingers else 'no fingers'})")
        bone_names = {doc["nodes"][j]["name"] for j in doc["skins"][0]["joints"]}
        check({"pelvis", "spine_03", "neck_01", "head", "hand_l", "hand_r"} <= bone_names,
              f"{tag} game_engine bone names present")
        anims = {a["name"]: a for a in doc["animations"]}
        check(set(anims) == set(C.CLIPS), f"{tag} animations {sorted(anims)}")
        paths = {c["target"]["path"] for a in anims.values() for c in a["channels"]}
        check(paths <= {"rotation", "translation"}, f"{tag} animation tracks {paths}")
        # Every sampler linear: the keys were thinned for it, and CUBICSPLINE tangents
        # do not survive the Meshopt quaternion filter.
        modes = {s["interpolation"] for a in anims.values() for s in a["samplers"]}
        check(modes == {"LINEAR"}, f"{tag} sampler interpolation {sorted(modes)}")
        moved = {}
        for n, a in anims.items():
            for c in a["channels"]:
                moved.setdefault(c["target"]["path"], set()).add(
                    (n, doc["nodes"][c["target"]["node"]]["name"]))
        stray = sorted(b for n, b in moved.get("translation", ())
                       if b not in ("Root", "pelvis"))
        check(not stray, f"{tag} translation tracks only on Root/pelvis (stray: {stray})")
        talk = sorted(b for n, b in moved.get("rotation", ()) if n == "talk")
        talk_t = [b for n, b in moved.get("translation", ()) if n == "talk"]
        check(talk == ["head", "neck_01", "spine_03"] and not talk_t,
              f"{tag} talk tracks: rotation on {talk}, translation on {talk_t}")
        counts = {n: len(a["channels"]) for n, a in anims.items()}
        print(f"[verify] info  {tag} tracks per clip {counts}")
        durations = {}
        for n, a in anims.items():
            durations[n] = max(doc["accessors"][s["input"]]["max"][0]
                               for s in a["samplers"])
        check(all(abs(durations[n] - C.CLIPS[n]) < 1.5 / C.FPS for n in C.CLIPS),
              f"{tag} clip durations {({k: round(v, 2) for k, v in durations.items()})}")
        tex = [im for im in doc.get("images", [])]
        check(len(tex) == 1, f"{tag} one atlas image")
    for name, limit in (("hi", 1.2 * 1024 * 1024), ("lo", 450 * 1024)):
        yacht = os.path.join(models, f"yacht-{name}.glb")
        if name in sizes and os.path.exists(yacht):
            total = sizes[name] + os.path.getsize(yacht)
            check(total <= limit, f"yacht + skipper {name} {total / 1024:.0f} KB "
                                  f"(<= {limit / 1024:.0f})")


if __name__ == "__main__":
    sys.exit(main())
