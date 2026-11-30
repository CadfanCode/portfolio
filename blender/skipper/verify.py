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
"""

import json
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402

from skipper import hull, yacht_params as P  # noqa: E402

NODES = ["hull", "deck", "cockpit", "mask_lid", "hull_logo_port", "hull_logo_stbd"]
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


def uv_orientation(obj, side: int) -> tuple[int, int, int]:
    """Count triangles whose UVs are un-mirrored, and whose u runs to the viewer's right."""
    mesh = obj.data
    mesh.calc_loop_triangles()
    uv = mesh.uv_layers.active.data
    good = bad = wrong_way = 0
    for tri in mesh.loop_triangles:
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
    check(not missing, f"all node names present {NODES}" + (f" -- missing {missing}" if missing else ""))
    if missing:
        return 1

    lo, hi = bounds(objs["hull"])
    check(abs((hi[1] - lo[1]) - P.LOA) <= 0.02, f"LOA {hi[1] - lo[1]:.3f} m (9.5 +- 0.02)")
    check(abs((hi[0] - lo[0]) - P.BEAM) <= 0.02, f"beam {hi[0] - lo[0]:.3f} m (3.1 +- 0.02)")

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

    tris = 0
    for n in NODES:
        objs[n].data.calc_loop_triangles()
        tris += len(objs[n].data.loop_triangles)
    check(tris <= P.TRIANGLE_BUDGET, f"triangles {tris} (<= {P.TRIANGLE_BUDGET})")

    biggest = max((max(i.size) for i in bpy.data.images if i.size[0] > 0), default=0)
    check(biggest <= P.TEXTURE_BUDGET, f"largest texture {biggest} px (<= {P.TEXTURE_BUDGET})")

    for n in ("hull", "deck", "cockpit"):
        names = [a.name for a in objs[n].data.color_attributes]
        check("Col" in names, f"{n} carries baked colour/AO attribute ({names})")

    if os.path.exists(glb):
        size = os.path.getsize(glb)
        check(size <= P.GLB_BUDGET_BYTES, f"GLB {size / 1024:.0f} KB (<= {P.GLB_BUDGET_BYTES // 1024})")
        with open(glb, "rb") as f:
            f.read(12)
            length, _ = struct.unpack("<II", f.read(8))
            doc = json.loads(f.read(length))
        names = {n.get("name") for n in doc["nodes"]}
        check(set(NODES) <= names, f"GLB nodes {sorted(n for n in names if n)}")
        ext = set(doc.get("extensionsUsed", []))
        check(
            "EXT_meshopt_compression" in ext and "EXT_texture_webp" in ext,
            f"GLB extensions {sorted(ext)}",
        )
        acc = doc["accessors"]
        attrs = {k for m in doc["meshes"] for p in m["primitives"] for k in p["attributes"]}
        check("COLOR_0" in attrs, f"GLB attributes {sorted(attrs)}")
    else:
        check(False, f"GLB missing at {glb}")

    failed = [t for ok, t in results if not ok]
    print(f"[verify] {len(results) - len(failed)}/{len(results)} checks passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
