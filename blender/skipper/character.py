"""
The skipper: an old Swedish sailor at the wheel, built from `refs/body-base.glb`.

`build(detail)` imports the committed base mesh (made once by `body.py`, which is the
only code that needs MPFB), reduces it region by region to the level's triangle
budget, and dresses it. The clothes are not modelled: each garment is a set of the
body's own faces, copied and pushed out along the skin's normals by a thickness
(`character_params.py`), with the skin underneath deleted because nobody will see it.
That keeps the garments exactly on the body in every pose, because their vertices
carry the body's bone weights, and it gives them the thickness a sleeve has at its
cuff and a jacket at its hem: every open edge gets a lip drawn back toward the skin,
so the opening is a rim and not a knife edge. Folds are small displacements along
the normal near each joint, and the painted shading (`bake.py`) carries the finer
ones. The cap, beard and hair are shells of the head's faces in the same way, the
cap with a short brim pulled out of its front edge, the beard thickened at the chin
and the lip and tapering to nothing at its border.

He faces the bow. The file's origin is on the deck under his feet, +Y forward, and
the whole body is lifted by the sole's thickness so that the boots stand on z = 0.
There is one mesh, one material and one atlas texture: a single draw call.
"""

import os
from math import cos, pi, radians, sin

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

from skipper import bake, body
from skipper import character_params as C

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.join(HERE, "refs", "body-base.glb")

BONE_REGION_SKIP = ()
FINGER_PREFIXES = ("index_", "middle_", "ring_", "pinky_", "thumb_")


# ---------------------------------------------------------------------------
# Loading the base
# ---------------------------------------------------------------------------


def load_base():
    """Import the committed base, turn it to face +Y and lift it onto the soles."""
    bpy.ops.import_scene.gltf(filepath=BASE)
    obj = bpy.data.objects["body"]
    rig = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    eyes = {s: Vector(bpy.data.objects[f"eye_{s}"].location) for s in "lr"}
    for o in list(bpy.data.objects):
        if o not in (obj, rig):
            bpy.data.objects.remove(o, do_unlink=True)
    obj.modifiers.clear()
    obj.parent = None
    obj.matrix_world = Matrix.Identity(4)

    turn = Matrix.Translation((0, 0, C.SOLE)) @ Matrix.Rotation(pi, 4, "Z")
    obj.data.transform(turn)
    eyes = {s: turn @ p for s, p in eyes.items()}
    rig.matrix_world = turn
    bpy.ops.object.select_all(action="DESELECT")
    rig.select_set(True)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    # The exporter split vertices along UV seams; weld them back so the reducer sees
    # a closed surface and cannot open a crack along a seam.
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=1e-6)
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.shade_smooth()
    return obj, rig, eyes


def reduce(obj, detail) -> None:
    for region, target in detail.targets.items():
        body.reduce_region(obj, region, target)
    body.reduce_all(obj, detail.base_total)


def drop_fingers(obj, rig) -> None:
    """Lo: the finger bones go and their weights move to the hand."""
    names = [g.name for g in obj.vertex_groups]
    hand_of = {}
    for n in names:
        if n.startswith(FINGER_PREFIXES):
            hand_of[n] = "hand_" + n.rsplit("_", 1)[1]
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    layer = bm.verts.layers.deform.active
    index = {g.name: g.index for g in obj.vertex_groups}
    for v in bm.verts:
        for name, hand in hand_of.items():
            w = v[layer].get(index[name])
            if w:
                v[layer][index[hand]] = v[layer].get(index[hand], 0.0) + w
                del v[layer][index[name]]
    bm.to_mesh(obj.data)
    bm.free()
    for n in hand_of:
        obj.vertex_groups.remove(obj.vertex_groups[n])
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    for n in hand_of:
        rig.data.edit_bones.remove(rig.data.edit_bones[n])
    bpy.ops.object.mode_set(mode="OBJECT")


# ---------------------------------------------------------------------------
# Geometry helpers
# ---------------------------------------------------------------------------


def bone_ends(rig, name):
    b = rig.data.bones[name]
    return Vector(b.head_local), Vector(b.tail_local)


def face_bone(face, layer, names) -> str:
    totals = {}
    for v in face.verts:
        for g, w in v[layer].items():
            totals[names[g]] = totals.get(names[g], 0.0) + w
    return max(totals, key=totals.get) if totals else ""


class Shells:
    """Collects offset copies of source faces into one output mesh."""

    def __init__(self, src: bmesh.types.BMesh, group_names: list[str]):
        self.src = src
        self.sdl = src.verts.layers.deform.active
        self.suv = src.loops.layers.uv.active
        self.out = bmesh.new()
        self.odl = self.out.verts.layers.deform.verify()
        self.ouv = self.out.loops.layers.uv.verify()
        self.opart = self.out.faces.layers.int.new("part")
        # Where each vertex is on the skin, before any offset: the painter reads this,
        # so a garment and the skin beside it agree about where a texel is.
        self.orest = self.out.verts.layers.float_vector.new("rest")
        self.group_index = {n: i for i, n in enumerate(group_names)}

    def vert(self, cache, sv, co):
        key = sv.index
        if key not in cache:
            v = self.out.verts.new(co)
            v[self.orest] = sv.co
            # Cutting an edge blends the weights of its two ends, which can leave a
            # vertex with six bones; keep the strongest four, renormalised.
            top = sorted(sv[self.sdl].items(), key=lambda t: -t[1])[:C.WEIGHT_BONES]
            total = sum(w for _, w in top) or 1.0
            for g, w in top:
                v[self.odl][g] = w / total
            cache[key] = v
        return cache[key]

    def part(self, faces, offset, pid, lips: bool = True, lip_depth: float = C.LIP,
             smooth_passes: int = 0):
        """Copy `faces` outward by `offset(vertex) -> metres`, tagged `pid`."""
        cache, inner = {}, {}
        members = set(faces)
        made = []
        for f in faces:
            verts = [self.vert(cache, v, v.co + v.normal * offset(v)) for v in f.verts]
            try:
                nf = self.out.faces.new(verts)
            except ValueError:
                continue
            for ls, ln in zip(f.loops, nf.loops):
                ln[self.ouv].uv = ls[self.suv].uv
            nf[self.opart] = pid
            nf.smooth = True
            made.append(nf)
        if smooth_passes:
            # Relax the interior only: the open edge has to stay on its cut line.
            inside = [v for v in cache.values()
                      if not any(e.is_boundary for e in v.link_edges)]
            for _ in range(smooth_passes):
                bmesh.ops.smooth_vert(self.out, verts=inside, factor=0.5,
                                      use_axis_x=True, use_axis_y=True,
                                      use_axis_z=True)
        if lips:
            for f in faces:
                for e in f.edges:
                    if sum(1 for lf in e.link_faces if lf in members) != 1:
                        continue
                    a, b = e.verts
                    oa = cache[a.index]
                    ob = cache[b.index]
                    ia = self.vert(inner, a, a.co - a.normal * 0.0)
                    ib = self.vert(inner, b, b.co - b.normal * 0.0)
                    # Draw the lip back toward the skin, `lip_depth` under the shell.
                    ia.co = oa.co - a.normal * (offset(a) - 0.002) * (lip_depth / C.LIP)
                    ib.co = ob.co - b.normal * (offset(b) - 0.002) * (lip_depth / C.LIP)
                    quad = [oa, ob, ib, ia]
                    mid = (oa.co + ob.co + ia.co + ib.co) / 4
                    centre = f.calc_center_median() + f.normal * offset(a)
                    tmp_normal = (ob.co - oa.co).cross(ia.co - oa.co)
                    if tmp_normal.dot(mid - centre) < 0:
                        quad.reverse()
                    try:
                        q = self.out.faces.new(quad)
                    except ValueError:
                        continue
                    uvs = {v.index: l[self.suv].uv for l in f.loops for v in [l.vert]}
                    mean = sum((l[self.suv].uv for l in f.loops), Vector((0, 0))) \
                        / len(f.loops)
                    for l in q.loops:
                        src_i = a.index if l.vert in (oa, ia) else b.index
                        # Nudged toward the face's middle, so a lip is painted with
                        # the garment and not with its neighbour in the atlas.
                        l[self.ouv].uv = uvs[src_i] + (mean - uvs[src_i]) * 0.35
                    q[self.opart] = pid
                    q.smooth = True
        return made, cache


def boundary_distance(faces):
    """Steps from the open border of a face set, per source vertex."""
    members = set(faces)
    verts = {v for f in faces for v in f.verts}
    dist = {}
    frontier = []
    for f in faces:
        for e in f.edges:
            if sum(1 for lf in e.link_faces if lf in members) == 1:
                for v in e.verts:
                    if v.index not in dist:
                        dist[v.index] = 0
                        frontier.append(v)
    while frontier:
        nxt = []
        for v in frontier:
            for e in v.link_edges:
                o = e.other_vert(v)
                if o in verts and o.index not in dist:
                    dist[o.index] = dist[v.index] + 1
                    nxt.append(o)
        frontier = nxt
    return dist


def landmarks(src, rig, eyes, group_names) -> bake.Landmarks:
    """Nose, chin and mouth from the head's own vertices."""
    layer = src.verts.layers.deform.active
    head_idx = group_names.index("head")
    neck_idx = group_names.index("neck_01")
    eye_z = 0.5 * (eyes["l"].z + eyes["r"].z)
    front, chin = None, None
    for v in src.verts:
        w = v[layer]
        if head_idx not in w and neck_idx not in w:
            continue
        if abs(v.co.x) < 0.012 and eye_z - 0.075 < v.co.z < eye_z + 0.005:
            if front is None or v.co.y > front.y:
                front = v.co.copy()
        if abs(v.co.x) < 0.02 and v.co.y > eyes["l"].y - 0.01 and v.co.z < eye_z - 0.05:
            if chin is None or v.co.z < chin.z:
                chin = v.co.copy()
    mouth_z = chin.z + 0.38 * (front.z - 0.012 - chin.z)
    return bake.Landmarks(eyes["l"], eyes["r"], front, mouth_z, chin.z,
                          bone_ends(rig, "head")[0].y)


def joints_for(rig):
    out = []
    for upper, lower, gain in (("upperarm_l", "lowerarm_l", 1.0),
                               ("upperarm_r", "lowerarm_r", 1.0),
                               ("thigh_l", "calf_l", 0.8), ("thigh_r", "calf_r", 0.8)):
        h1, t1 = bone_ends(rig, upper)
        axis = (t1 - h1).normalized()
        out.append((np.array(t1), np.array(axis), gain))  # the elbow or the knee
        out.append((np.array(h1), np.array(axis), 0.7 * gain))  # the shoulder or hip
    for name in ("spine_01",):
        h, t = bone_ends(rig, name)
        out.append((np.array(h), np.array((0.0, 0.0, 1.0)), 1.3))
    return out


def smooth_step(x, lo, hi):
    t = min(1.0, max(0.0, (x - lo) / (hi - lo)))
    return t * t * (3 - 2 * t)


def cut(bm, scalar, only=None) -> int:
    """Split the mesh along the line where `scalar(position)` crosses zero.

    A garment's edge is a straight line -- the hem at one height, the cuff at one
    place along the arm -- and choosing the faces whose centres are on one side of it
    leaves a ragged border. Cutting first puts every face wholly on one side, so the
    border is the line itself. Edges are split at the crossing (the new vertex takes
    the interpolated weights and UVs) and the two new vertices of each face are
    joined. `only(edge)` restricts the cut to the faces it concerns.
    """
    new = []
    for e in list(bm.edges):
        if only is not None and not only(e):
            continue
        a, b = e.verts
        sa, sb = scalar(a.co), scalar(b.co)
        if (sa < 0) == (sb < 0) or abs(sa) < 1e-7 or abs(sb) < 1e-7:
            continue
        _, v = bmesh.utils.edge_split(e, a, sa / (sa - sb))
        new.append(v)
    if new:
        bmesh.ops.connect_verts(bm, verts=new)
    return len(new)


def build_shells(obj, rig, eyes, detail):
    """Cut the clothes, cap, beard and hair out of the reduced body."""
    names = [g.name for g in obj.vertex_groups]
    src = bmesh.new()
    src.from_mesh(obj.data)
    layer = src.verts.layers.deform.active
    lm = landmarks(src, rig, eyes, names)
    joints = joints_for(rig)
    eye_z, head_y, nose_y = lm.eye_z, lm.head_y, lm.nose[1]
    elbow = {s: bone_ends(rig, f"lowerarm_{s}") for s in "lr"}

    def bones_of(v):
        return {names[g] for g in v[layer].keys()}

    def on(prefixes):
        return lambda e: all(any(b.startswith(prefixes) for b in bones_of(v))
                             for v in e.verts)

    def cuff_param(co):
        h, t = elbow["l" if co.x < 0 else "r"]
        return (co - h).dot(t - h) / (t - h).length_squared - C.CUFF_T

    def cap_line(co):
        """Height of the cap's lower edge: low at the nape, high on the brow, and never
        below the tops of the ears."""
        t = min(1.0, max(0.0, (co.y - (head_y - 0.09)) / max(nose_y - (head_y - 0.09),
                                                              1e-6)))
        line = eye_z + C.CAP_BACK_ABOVE_EYE + (
            C.CAP_FRONT_ABOVE_EYE - C.CAP_BACK_ABOVE_EYE) * t ** 1.3
        return min(line, eye_z + C.CAP_SIDE_ABOVE_EYE + (0.02 if t > 0.7 else 0.0))

    # Cut every garment line first, then pick faces: each is wholly one side.
    n = cut(src, lambda p: p.z - C.HEM_Z, on(("pelvis", "spine_", "thigh_")))
    n += cut(src, lambda p: p.z - C.COLLAR_TOP_Z, on(("neck_01", "spine_", "clavicle_")))
    n += cut(src, cuff_param, on(("lowerarm_",)))
    n += cut(src, lambda p: p.z - C.BOOT_TOP_Z, on(("calf_",)))
    n += cut(src, lambda p: p.z - cap_line(p), on(("head",)))
    n += cut(src, lambda p: head_y - 0.028 - p.y, on(("head",)))
    n += cut(src, lambda p: p.z - (lm.chin_z + 0.03), on(("head",)))
    print(f"[character] garment lines cut: {n} edges split")
    src.normal_update()
    src.verts.ensure_lookup_table()
    src.faces.ensure_lookup_table()
    sh = Shells(src, names)

    bone = {f.index: face_bone(f, layer, names) for f in src.faces}
    centre = {f.index: f.calc_center_median() for f in src.faces}

    jacket, trousers, boots = [], [], []
    for f in src.faces:
        b, c = bone[f.index], centre[f.index]
        if b.startswith("lowerarm_"):
            if cuff_param(c) < 0:
                jacket.append(f)
        elif b.startswith(("upperarm_", "clavicle_", "spine_")):
            if c.z > C.HEM_Z:
                jacket.append(f)
        elif b == "neck_01":
            if c.z < C.COLLAR_TOP_Z:
                jacket.append(f)
        elif b == "pelvis" or b.startswith("thigh_"):
            # Each body face is dressed once: the garments share the body's UVs, so
            # two garments on one face would fight over its texels.
            (jacket if c.z > C.HEM_Z else trousers).append(f)
        elif b.startswith("calf_"):
            (trousers if c.z > C.BOOT_TOP_Z else boots).append(f)
        elif b.startswith(("foot_", "ball_")):
            boots.append(f)

    def jacket_offset(v):
        base = C.JACKET_THICK
        if any(b.startswith(("upperarm_", "lowerarm_")) for b in bones_of(v)):
            base = C.SLEEVE_THICK
        stand = C.COLLAR_STAND * smooth_step(v.co.z, C.COLLAR_FROM_Z, C.COLLAR_TOP_Z)
        return base + stand + float(bake.folds(np.array(v.co), joints)) \
            * C.FOLD_AMPLITUDE * 0.5

    def trouser_offset(v):
        flare = C.TROUSER_FLARE * (1 - smooth_step(v.co.z, C.BOOT_TOP_Z,
                                                   C.BOOT_TOP_Z + 0.20))
        return C.TROUSER_THICK + flare + float(bake.folds(np.array(v.co), joints)) \
            * C.FOLD_AMPLITUDE * 0.4

    sh.part(jacket, jacket_offset, bake.JACKET)
    sh.part(trousers, trouser_offset, bake.TROUSERS)
    sh.part(boots, lambda v: C.BOOT_THICK, bake.BOOTS, smooth_passes=10)

    # ---- head: cap, hair, beard.
    cap_f, hair_f, beard_f = [], [], []
    for f in src.faces:
        if bone[f.index] not in ("head", "neck_01") or centre[f.index].z < eye_z - 0.17:
            continue
        c = centre[f.index]
        if c.z > cap_line(c):
            cap_f.append(f)
            continue
        w = sum(bake.beard_weight(np.array(v.co), lm) for v in f.verts) / len(f.verts)
        if w > 0.22:
            beard_f.append(f)
        elif (bone[f.index] == "head" and c.y < head_y - 0.028
              and c.z > lm.chin_z + 0.03 and abs(c.x) < 0.095):
            hair_f.append(f)  # behind the ears, below the cap

    _, cap_cache = sh.part(cap_f, lambda v: C.CAP_THICK, bake.CAP)
    brim(sh, cap_f, cap_cache, head_y, nose_y)

    hair_dist = boundary_distance(hair_f)
    sh.part(hair_f, lambda v: C.HAIR_THICK * min(1.0, 0.2 + 0.4 * hair_dist.get(v.index, 3)),
            bake.HAIR, lips=False)

    def beard_offset(v):
        w = float(bake.smooth(bake.beard_weight(np.array(v.co), lm), 0.25, 0.9))
        chin = np.exp(-(((v.co.z - (lm.chin_z + 0.018)) / 0.045) ** 2)) \
            * np.exp(-((v.co.x / 0.07) ** 2)) * (v.co.y > head_y)
        mous = np.exp(-(((v.co.z - (lm.mouth_z + 0.02)) / 0.016) ** 2
                        + (v.co.x / 0.034) ** 2)) * (v.co.y > nose_y - 0.05)
        return w * (C.BEARD_THICK + C.BEARD_CHIN * chin
                    + (C.MOUSTACHE_THICK - C.BEARD_THICK) * mous)

    sh.part(beard_f, beard_offset, bake.BEARD, lips=False, smooth_passes=1)

    # Everything not covered stays skin: the face, the neck above the collar, and
    # the hands out of the cuffs.
    covered = set(jacket) | set(trousers) | set(boots) | set(cap_f) | set(hair_f) \
        | set(beard_f)
    hidden = ("foot_", "ball_", "calf_", "thigh_", "pelvis", "spine_", "clavicle_",
              "upperarm_")
    skin_f = [f for f in src.faces if f not in covered
              and not bone[f.index].startswith(hidden)]
    hands = {f for f in skin_f if bone[f.index].startswith(
        ("lowerarm_", "hand_") + FINGER_PREFIXES)}
    sh.part([f for f in skin_f if f not in hands], lambda v: 0.0, bake.SKIN, lips=False)
    sh.part(list(hands), lambda v: 0.0, bake.HAND, lips=False)
    return sh, lm, joints


def brim(sh, cap_faces, cap_cache, head_y, nose_y) -> None:
    """A short brim: the cap's front rim pulled forward and tipped down."""
    members = set(cap_faces)
    out = sh.out
    pulled = {}

    def out_vert(sv):
        if sv.index not in pulled:
            top = cap_cache[sv.index]
            front = min(1.0, max(0.0, (sv.co.y - (nose_y - 0.075)) / 0.05))
            reach = C.BRIM_LENGTH * front * max(0.0, 1.0 - (abs(sv.co.x) / 0.085) ** 2) ** 0.5
            co = top.co + Vector((0.0, reach, -C.BRIM_DROP * reach / C.BRIM_LENGTH))
            v = out.verts.new(co)
            v[sh.orest] = top[sh.orest]
            for g, w in top[sh.odl].items():
                v[sh.odl][g] = w
            pulled[sv.index] = v
        return pulled[sv.index]

    inside = cap_faces[len(cap_faces) // 2].loops[0][sh.suv].uv.copy()

    def tag(face, uvs, pairs):
        # The brim's edge is a sliver in UV, so point it at the middle of the cap,
        # where the atlas is certainly cap-coloured.
        for l in face.loops:
            l[sh.ouv].uv = inside
        face[sh.opart] = bake.CAP
        face.smooth = True

    for f in cap_faces:
        for e in f.edges:
            if sum(1 for lf in e.link_faces if lf in members) != 1:
                continue
            a, b = e.verts
            if min(a.co.y, b.co.y) < nose_y - 0.075:
                continue
            ta, tb = cap_cache[a.index], cap_cache[b.index]
            pa, pb = out_vert(a), out_vert(b)
            uvs = {l.vert.index: l[sh.suv].uv for l in f.loops}
            pairs = ((a, (ta, pa)), (b, (tb, pb)))
            quad = [ta, tb, pb, pa]
            if (tb.co - ta.co).cross(pa.co - ta.co).dot(Vector((0, 0.3, 1.0))) < 0:
                quad.reverse()
            try:
                tag(out.faces.new(quad), uvs, pairs)
            except ValueError:
                continue
            # The underside, a few millimetres lower, facing down, so the brim is
            # a plate with an edge and not a sheet.
            lower = []
            for ov in (ta, tb, pb, pa):
                nv = out.verts.new(ov.co + Vector((0, 0, -0.004)))
                nv[sh.orest] = ov[sh.orest]
                for g, w in ov[sh.odl].items():
                    nv[sh.odl][g] = w
                lower.append(nv)
            la, lb, lpb, lpa = lower
            under = [la, lb, lpb, lpa]
            if (lb.co - la.co).cross(lpa.co - la.co).dot(Vector((0, 0, 1.0))) > 0:
                under.reverse()
            try:
                tag(out.faces.new(under), uvs, ((a, (la, lpa)), (b, (lb, lpb))))
            except ValueError:
                pass


# ---------------------------------------------------------------------------
# Eyes, assembly, texture
# ---------------------------------------------------------------------------


def free_block(occupied: np.ndarray, size: int) -> tuple[int, int]:
    """Top-left corner of an empty `size` square in a boolean occupancy map."""
    n = occupied.shape[0]
    c = np.cumsum(np.cumsum(occupied.astype(np.int32), 0), 1)
    c = np.pad(c, ((1, 0), (1, 0)))
    for y in range(0, n - size, 4):
        for x in range(0, n - size, 4):
            if c[y + size, x + size] - c[y, x + size] - c[y + size, x] + c[y, x] == 0:
                return x, y
    raise RuntimeError("no free block in the atlas for the eyes")


def add_eyes(sh, eyes, head_group: int, detail, block, tex_size: int):
    """Two eyeballs facing forward, polar rings round the pupil, UVs into `block`.

    The UV's v carries the polar angle as a fraction, and the painter turns that into
    pupil, iris and sclera, so the eye needs no texture of its own."""
    out = sh.out
    rings = detail.eye_segments // 2 + 1
    segs = detail.eye_segments
    bx, by = block
    pad = 3
    span = 24 - 2 * pad
    polar_stops = np.linspace(0.0, 1.0, rings + 1)
    # More rings near the pole, where the iris is: remap the fraction.
    polar_stops = polar_stops ** 1.35
    for side, centre in eyes.items():
        grid = []
        for ri, pf in enumerate(polar_stops):
            row = []
            theta = pf * pi
            for si in range(segs):
                phi = 2 * pi * si / segs
                # Pole at +Y, the way the man faces.
                co = Vector((sin(theta) * cos(phi), cos(theta), sin(theta) * sin(phi)))
                co = centre + co * C.EYE_RADIUS + Vector((0, -C.EYE_SINK, 0))
                if ri in (0, rings) and si > 0:
                    row.append(row[0])
                    continue
                v = out.verts.new(co)
                v[sh.odl][head_group] = 1.0
                v[sh.orest] = co
                row.append(v)
            grid.append(row)
        for ri in range(rings):
            for si in range(segs):
                a, b = grid[ri][si], grid[ri][(si + 1) % segs]
                c, d = grid[ri + 1][(si + 1) % segs], grid[ri + 1][si]
                quad = [a, d, c, b]
                quad = [v for i, v in enumerate(quad) if v not in quad[:i]]
                if len(quad) < 3:
                    continue
                try:
                    f = out.faces.new(quad)
                except ValueError:
                    continue
                f[sh.opart] = bake.EYE
                f.smooth = True
                for l in f.loops:
                    ridx = next(i for i, row in enumerate(grid) if l.vert in row
                                and i in (ri, ri + 1))
                    pf = polar_stops[ridx]
                    u = (bx + pad + span * 0.5) / tex_size
                    v = (by + pad + span * pf) / tex_size
                    l[sh.ouv].uv = (u, v)


def triangles_of(bm, fake_eye: bool = True):
    """(uv[3,2], pos[3,3], part) per triangle, ready for `bake.raster`."""
    uv_layer = bm.loops.layers.uv.active
    part_layer = bm.faces.layers.int["part"]
    rest = bm.verts.layers.float_vector["rest"]
    tris = []
    for loops in bm.calc_loop_triangles():
        f = loops[0].face
        uv = np.array([l[uv_layer].uv[:] for l in loops])
        pid = f[part_layer]
        if pid == bake.EYE:
            # The painter reads the polar fraction from y.
            pos = np.array([[0.0, l[uv_layer].uv[1], 0.0] for l in loops])
            pos[:, 1] = [(u[1] * 1.0) for u in uv]
        else:
            pos = np.array([l.vert[rest][:] for l in loops])
        tris.append((uv, pos, pid))
    return tris


def to_object(sh, obj, rig, name: str):
    """Write the assembled bmesh into a new skinned mesh object."""
    mesh = bpy.data.meshes.new(name)
    sh.out.normal_update()
    sh.out.to_mesh(mesh)
    sky = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(sky)
    for g in obj.vertex_groups:
        sky.vertex_groups.new(name=g.name)
    sky.parent = rig
    mod = sky.modifiers.new("Armature", "ARMATURE")
    mod.object = rig
    mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    return sky


def build(detail) -> dict:
    """Build the skipper at one level of detail; returns the objects and the atlas."""
    obj, rig, eyes = load_base()
    if not detail.fingers:
        drop_fingers(obj, rig)
    reduce(obj, detail)
    sh, lm, joints = build_shells(obj, rig, eyes, detail)

    size = detail.texture
    occ_tris = triangles_of(sh.out)
    pos, part = bake.raster(occ_tris, size)
    block = free_block(part >= 0, 24)
    names = [g.name for g in obj.vertex_groups]
    add_eyes(sh, eyes, names.index("head"), detail, block, size)

    tris = triangles_of(sh.out)
    pos, part = bake.raster(tris, size)
    pos, part = bake.dilate(pos, part)
    rgb = bake.paint(pos, part, lm, joints)
    rgb[part < 0] = 0.5

    sky = to_object(sh, obj, rig, "skipper")
    image = bpy.data.images.new("skipper_atlas", size, size, alpha=False)
    image.colorspace_settings.name = "sRGB"
    rgba = np.concatenate([rgb, np.ones((size, size, 1))], axis=-1).astype(np.float32)
    image.pixels.foreach_set(np.ascontiguousarray(rgba).ravel())
    image.pack()
    mat = bpy.data.materials.new("skipper")
    mat.use_nodes = True
    mat.use_backface_culling = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    tex = mat.node_tree.nodes.new("ShaderNodeTexImage")
    tex.image = image
    tex.interpolation = "Linear"
    mat.node_tree.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.72
    sky.data.materials.append(mat)
    bpy.data.objects.remove(obj, do_unlink=True)
    sh.out.free()
    return {"skipper": sky, "armature": rig, "landmarks": lm, "image": image}


def build_target(project: str) -> int:
    """Build both levels of the skipper, save the hi build and export both GLBs."""
    from skipper import clips, export
    from lib.mesh import reset_scene

    blend = os.path.join(project, "blender", "skipper-character.blend")
    out_dir = os.path.join(project, "src", "assets", "models", "skipper")
    for detail in (C.HI, C.LO):
        reset_scene()
        # reset_scene leaves actions behind, and the exporter would write them again.
        for datablock in (bpy.data.actions, bpy.data.armatures, bpy.data.images):
            for item in list(datablock):
                datablock.remove(item)
        print(f"[build] dressing the skipper ({detail.name})")
        built = build(detail)
        rig, sky = built["armature"], built["skipper"]
        clips.bake_clips(rig, detail.fingers)
        sky.data.calc_loop_triangles()
        print(f"[build] skipper {len(sky.data.loop_triangles)} triangles, "
              f"{len(sky.data.vertices)} vertices")
        if detail is C.HI:
            bpy.ops.wm.save_as_mainfile(filepath=blend)
            print(f"[build] wrote     {blend}")
        path = os.path.join(out_dir, f"skipper-{detail.name}.glb")
        size = export.write_character([rig, sky], path, detail.webp_quality)
        print(f"[build] wrote     {path} ({size / 1024:.0f} KB)")
    return 0
