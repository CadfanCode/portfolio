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
sail face carries the logo unmirrored with its centre below 40% of the luff and
about 60% of the chord wide; the flutter weight in COLOR_0.r runs 0 to 1, is zero
on the luff and carries no ambient occlusion; the wheel's centre and axle are
where the README says; and both GLBs are inside their budgets. A "draw call" here
is a material after merging by material, counting the wheel on its own because it
turns, and the mask lid, because the app swaps its material.
"""

import json
import os
import re
import struct
import sys
from math import atan2, degrees, hypot

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402

from skipper import deck, fittings, hull, lod, rig  # noqa: E402
from skipper import yacht_params as P  # noqa: E402
from skipper import NODE_NAMES as NODES  # noqa: E402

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

    for n in ("hull", "deck", "cockpit", "rig", "fittings", "wheel"):
        names = [a.name for a in objs[n].data.color_attributes]
        check("Col" in names, f"{n} carries baked colour/AO attribute ({names})")

    for detail in (lod.HI, lod.LO):
        check_glb(os.path.join(project, "src", "assets", "models", "skipper",
                               f"yacht-{detail.name}.glb"), detail)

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
        check(centre < 0.40, f"{name} logo centre at {pct:.0f}% of luff (< 40%)")

        # Width of the logo against the chord at its height.
        pts = [mesh.vertices[i].co for p in decal for i in p.vertices]
        logo_w = max(hypot(a.x - b.x, a.y - b.y) for a in pts[::7] for b in pts[::7])
        zc = (min(dz) + max(dz)) / 2
        band = [mesh.vertices[i].co for p in cloth for i in p.vertices
                if abs(mesh.vertices[i].co.z - zc) < 0.15]
        chord = max(hypot(a.x - b.x, a.y - b.y) for a in band[::5] for b in band[::5])
        ratio = logo_w / chord
        check(
            0.50 <= ratio <= 0.70,
            f"{name} logo {logo_w:.2f} m of a {chord:.2f} m chord ({ratio * 100:.0f}%)",
        )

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
    check(set(NODES) <= names, f"{tag} nodes {sorted(n for n in names if n)}")
    ext = set(doc.get("extensionsUsed", []))
    check(
        "EXT_meshopt_compression" in ext and "EXT_texture_webp" in ext,
        f"{tag} extensions {sorted(ext)}",
    )
    attrs = {k for m in doc["meshes"] for p in m["primitives"] for k in p["attributes"]}
    check("COLOR_0" in attrs, f"{tag} attributes {sorted(attrs)}")

    # Triangles and draw calls from the primitives.
    tris, prims, merged, wheel_prims = 0, 0, set(), 0
    node_names = {}
    for n in doc["nodes"]:
        if "mesh" in n:
            node_names[n["mesh"]] = n.get("name")
    for mi, m in enumerate(doc["meshes"]):
        for p in m["primitives"]:
            prims += 1
            tris += doc["accessors"][p["indices"]]["count"] // 3
            if node_names.get(mi) == "wheel":
                wheel_prims += 1
            else:
                merged.add(p.get("material"))
    budget = detail.triangle_budget
    check(tris <= budget, f"{tag} triangles {tris} (<= {budget})")
    calls = len(merged) + wheel_prims
    check(calls <= detail.draw_budget,
          f"{tag} draw calls {calls} after merging by material, wheel apart "
          f"({prims} primitives before merging; <= {detail.draw_budget})")

    images = doc.get("images", [])
    sizes = []
    for im in images:
        view = doc["bufferViews"][im["bufferView"]]
        start = view.get("byteOffset", 0)
        sizes.append(webp_size(blob[start : start + 32]))
    biggest = max((max(s) for s in sizes), default=0)
    limit = 1024 if detail.name == "hi" else 512
    check(biggest <= limit, f"{tag} textures {sizes} (<= {limit} px)")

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


if __name__ == "__main__":
    sys.exit(main())
