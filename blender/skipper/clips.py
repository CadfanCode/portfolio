"""
The skipper's five clips, authored as poses and baked to bone keys.

He is posed, not keyframed by hand: for every frame, `pose_at` builds a full
skeleton pose from a handful of numbers (where his hands are, how far his body has
turned toward the visitor, how his head sits) and solves the two arms and the two
legs with an analytic two-bone solver, so a hand really is on the wheel rim and a
foot really is planted whatever the torso is doing. What reaches the file is plain
bone rotation keys, thinned to a tolerance, with no constraints and no scale tracks.

The conventions are the ones in `character_params.py`: +Y is the way he faces, and
his left is -X. The visitor stands to port and forward of abeam, so every clip that
acknowledges him turns the head and upper body to port by `C.BEARING` degrees, shared
out bone by bone by `C.TURN_SHARE` so that the hips turn a little, the chest more,
the neck and head most, and the feet stay where they are. His left hand is the port
hand, nearest the visitor, and it stays on the wheel while his right does the
gesturing; the shrug is the exception, which needs both palms.

`steer_idle` is the pose the others start and end on, so any clip can be cut into or
out of it without a jump.
"""

from math import cos, pi, radians, sin

import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector

from skipper import character_params as C

UP = Vector((0.0, 0.0, 1.0))
FINGERS = ("index", "middle", "ring", "pinky")


def ease(x: float) -> float:
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def pulse(t: float, a: float, b: float, c: float, d: float) -> float:
    """0 before `a`, rising to 1 at `b`, holding until `c`, falling to 0 at `d`."""
    return ease((t - a) / (b - a)) * (1.0 - ease((t - c) / (d - c)))


def wheel_point(phi: float, radius: float = C.RIM) -> Vector:
    """A point on the rim, `phi` radians from the top toward his right."""
    axle = Vector((0.0, -cos(C.TILT), sin(C.TILT)))
    top = Vector((0.0, sin(C.TILT), cos(C.TILT)))
    right = Vector((1.0, 0.0, 0.0))
    assert abs(axle.dot(top)) < 1e-9
    return Vector(C.HUB) + radius * (sin(phi) * right + cos(phi) * top)


def frame(d: Vector, p: Vector) -> Matrix:
    """A rotation with +Y along `d` and +Z toward `p`, made orthogonal."""
    d = d.normalized()
    p = (p - d * p.dot(d)).normalized()
    return Matrix((d.cross(p), d, p)).transposed()


class Skeleton:
    """The rest skeleton: matrices, parents, lengths, in armature space."""

    def __init__(self, rig):
        self.rig = rig
        bones = list(rig.data.bones)
        depth = {}
        for b in bones:
            n, p = 0, b
            while p.parent:
                p, n = p.parent, n + 1
            depth[b.name] = n
        self.order = sorted((b.name for b in bones), key=lambda n: depth[n])
        self.parent = {b.name: (b.parent.name if b.parent else None) for b in bones}
        self.rest = {b.name: Matrix(b.matrix_local) for b in bones}
        self.rel = {n: (self.rest[p].inverted() @ self.rest[n]) if p else None
                    for n, p in self.parent.items()}
        self.head = {b.name: Vector(b.head_local) for b in bones}
        self.tail = {b.name: Vector(b.tail_local) for b in bones}
        self.length = {n: (self.tail[n] - self.head[n]).length for n in self.head}
        self.has = set(self.order)
        self.palm = {s: self._palm(s) for s in "lr" if f"hand_{s}" in self.has}

    def _palm(self, side: str) -> Vector:
        """The palm's normal at rest: across the knuckles, pointing at the body."""
        index, pinky = f"index_01_{side}", f"pinky_01_{side}"
        hand = self.rest[f"hand_{side}"].to_3x3()
        d = (self.tail[f"hand_{side}"] - self.head[f"hand_{side}"]).normalized()
        if index in self.has and pinky in self.has:
            across = self.head[pinky] - self.head[index]
        else:
            across = hand @ Vector((1, 0, 0))
        n = across.cross(d).normalized()
        toward_body = Vector((-self.head[f"hand_{side}"].x, 0.0, 0.0))
        return n if n.dot(toward_body) > 0 else -n


class Pose:
    """One frame of the skeleton, built bone by bone, parents first."""

    def __init__(self, skel: Skeleton):
        self.s = skel
        self.M: dict[str, Matrix] = {}
        self.basis: dict[str, Matrix] = {}

    def base(self, n: str) -> Matrix:
        p = self.s.parent[n]
        return self.s.rest[n].copy() if p is None else self.M[p] @ self.s.rel[n]

    def put(self, n: str, m: Matrix) -> None:
        self.basis[n] = self.base(n).inverted() @ m
        self.M[n] = m

    def keep(self, n: str) -> None:
        self.put(n, self.base(n))

    def turn(self, n: str, delta: Matrix, shift: Vector = Vector()) -> None:
        """Rotate by `delta`, in character axes, about this bone's own head."""
        b = self.base(n)
        rot = delta.to_3x3() @ b.to_3x3()
        self.put(n, Matrix.Translation(b.translation + shift) @ rot.to_4x4())

    def aim(self, n: str, direction: Vector) -> None:
        """Swing the bone, with no twist, so that it points along `direction`."""
        b = self.base(n)
        y = b.to_3x3() @ Vector((0, 1, 0))
        swing = y.rotation_difference(direction.normalized()).to_matrix()
        self.put(n, Matrix.Translation(b.translation) @ (swing @ b.to_3x3()).to_4x4())

    def orient(self, n: str, d: Vector, p: Vector, side: str) -> None:
        """Set a hand's direction `d` and palm normal `p`, in character axes."""
        s = self.s
        rest = s.rest[n].to_3x3()
        d0 = (s.tail[n] - s.head[n]).normalized()
        f0 = frame(d0, s.palm[side])
        rot = frame(d, p) @ f0.inverted() @ rest
        b = self.base(n)
        self.put(n, Matrix.Translation(b.translation) @ rot.to_4x4())

    def position(self, n: str) -> Vector:
        return self.base(n).translation

    def two_bone(self, upper: str, lower: str, target: Vector, pole: Vector) -> float:
        """Aim `upper` and `lower` so the lower bone's tail meets `target`. Returns
        the shortfall in metres (0 when the target is in reach)."""
        s = self.s
        root = self.position(upper)
        l1, l2 = s.length[upper], s.length[lower]
        to = target - root
        dist = to.length
        reach = min(max(dist, abs(l1 - l2) + 1e-4), l1 + l2 - 1e-4)
        axis = to.normalized()
        a = (l1 * l1 - l2 * l2 + reach * reach) / (2 * reach)
        h = max(l1 * l1 - a * a, 0.0) ** 0.5
        side = pole - axis * pole.dot(axis)
        if side.length < 1e-6:
            side = Vector((1, 0, 0)) - axis * axis.x
        elbow = root + axis * a + side.normalized() * h
        self.aim(upper, elbow - root)
        self.aim(lower, root + axis * reach - elbow)
        return max(0.0, dist - (l1 + l2))


def finger_axes(skel: Skeleton, side: str) -> dict:
    """Per finger: the world axis it curls about and the sign that closes it."""
    out = {}
    palm = skel.palm[side]
    for name in skel.order:
        if not name.endswith(f"_{side}") or name.startswith(("hand", "clav", "upper",
                                                              "lower")):
            continue
        if not name.startswith(FINGERS + ("thumb",)):
            continue
        d = (skel.tail[name] - skel.head[name]).normalized()
        axis = d.cross(palm).normalized()
        closed = Quaternion(axis, 0.3).to_matrix() @ d
        sign = 1.0 if closed.dot(palm) > d.dot(palm) else -1.0
        out[name] = (axis, sign)
    return out


def apply_fingers(pose: Pose, skel: Skeleton, axes: dict, side: str, curl: float,
                  thumb: float) -> None:
    hand = f"hand_{side}"
    rest_hand = skel.rest[hand].to_3x3()
    posed = pose.M[hand].to_3x3()
    for name in skel.order:
        if name not in axes or not name.endswith(f"_{side}"):
            continue
        axis0, sign = axes[name]
        axis = posed @ (rest_hand.inverted() @ axis0)
        segment = int(name.split("_")[1])
        amount = thumb * (0.55 if segment == 1 else 0.8) if name.startswith("thumb") \
            else curl * (0.6, 0.9, 0.6)[segment - 1]
        pose.turn(name, Quaternion(axis, sign * amount).to_matrix())


class Params:
    """Everything a pose varies by. Angles in degrees, lengths in metres."""

    def __init__(self):
        self.shift = Vector()  # pelvis sway and bob
        self.turn = 0.0  # share of the turn toward the visitor, 0..1
        self.yaw = 0.0  # extra yaw on the head only
        self.head_pitch = 0.0
        self.head_roll = 0.0
        self.chest_pitch = 0.0
        self.lean = 4.0  # forward lean of the spine
        self.shrug = 0.0  # 0..1, shoulders up
        self.wheel = 0.0  # wheel turned, radians
        self.hand = {"l": None, "r": None}  # (wrist, d, p, pole), or None for grip
        self.brim = 0.0  # 0..1, the right hand going to the cap's brim (salute)
        self.brim_aim = None  # (finger direction, palm normal, elbow pole) there
        self.curl = {"l": 1.1, "r": 1.1}
        self.thumb = {"l": 0.6, "r": 0.6}


def grip(side: str, wheel: float):
    """Wrist target, finger direction, palm normal and elbow pole for a hand on the
    rim at ten (left) or two (right) o'clock, turned by the wheel's angle."""
    sgn = -1.0 if side == "l" else 1.0
    point = wheel_point(sgn * C.GRIP_ANGLE + wheel)
    d = Vector((-0.10 * sgn, 0.80, -0.55)).normalized()
    p = Vector((0.15 * sgn, 0.35, -1.0)).normalized()
    p = (p - d * p.dot(d)).normalized()
    palm_centre = point - p * 0.020
    wrist = palm_centre - d * 0.050
    return wrist, d, p, Vector((0.35 * sgn, -0.3, -1.0))


def pose_at(skel: Skeleton, axes: dict, prm: Params) -> dict:
    pose = Pose(skel)
    yaw = radians(C.BEARING) * prm.turn
    z = lambda deg: Matrix.Rotation(radians(deg), 3, "Z")  # noqa: E731
    x = lambda deg: Matrix.Rotation(radians(deg), 3, "X")  # noqa: E731
    yv = lambda deg: Matrix.Rotation(radians(deg), 3, "Y")  # noqa: E731

    pose.keep("Root")
    pose.turn("pelvis", z(degrees_of(yaw * C.TURN_SHARE["pelvis"])), prm.shift)
    chain = ("spine_01", "spine_02", "spine_03")
    for i, n in enumerate(chain):
        pitch = prm.lean * (0.30, 0.35, 0.35)[i] + (prm.chest_pitch if i == 2 else 0)
        pose.turn(n, z(degrees_of(yaw * C.TURN_SHARE[n])) @ x(pitch))
    pose.turn("neck_01", z(degrees_of(yaw * C.TURN_SHARE["neck_01"])) @ x(
        -prm.lean * 0.5 + prm.head_pitch * 0.4))
    pose.turn("head", z(degrees_of(yaw * C.TURN_SHARE["head"]) + prm.yaw)
              @ x(prm.head_pitch * 0.6 - prm.lean * 0.4) @ yv(prm.head_roll))

    for side, sgn in (("l", -1.0), ("r", 1.0)):
        raise_ = Matrix.Rotation(radians(-sgn * C.SHRUG_DEGREES * prm.shrug), 3, "Y")
        pose.turn(f"clavicle_{side}", raise_)
        target = prm.hand[side]
        if target is None:
            target = grip(side, prm.wheel)
        if side == "r" and prm.brim > 0.0:
            # The fingertips go to the cap's brim wherever the head has turned to, so
            # the target is read off the posed head and not written down in advance.
            bd, bp, bpole = prm.brim_aim
            tip = pose.M["head"] @ (skel.rest["head"].inverted() @ Vector(C.SALUTE_BRIM))
            w0, d0, p0, pole0 = target
            a = prm.brim
            d = d0.lerp(bd, a)
            target = (w0.lerp(tip - bd.normalized() * C.FINGER_REACH, a), d,
                      p0.lerp(bp, a), pole0.lerp(bpole, a))
        wrist, d, p, pole = target
        up, lo, hd = f"upperarm_{side}", f"lowerarm_{side}", f"hand_{side}"
        pose.two_bone(up, lo, wrist, pole)
        pose.orient(hd, d, p, side)
        if f"index_01_{side}" in skel.has:
            apply_fingers(pose, skel, axes, side, prm.curl[side], prm.thumb[side])
        for n in skel.order:
            if n.endswith(f"_{side}") and n not in pose.M and (
                    n.startswith(FINGERS + ("thumb",))):
                pose.keep(n)

    for side in "lr":
        thigh, calf, foot, ball = (f"{k}_{side}" for k in ("thigh", "calf", "foot", "ball"))
        ankle = skel.head[foot]
        pole = Vector((0.0, 1.0, 0.0))
        pose.two_bone(thigh, calf, ankle, pole)
        rest = skel.rest[foot].to_3x3()
        pose.put(foot, Matrix.Translation(ankle) @ rest.to_4x4())
        pose.keep(ball)
    return {n: (m.to_quaternion(), m.to_translation()) for n, m in pose.basis.items()}


def degrees_of(rad: float) -> float:
    return rad * 180.0 / pi


# ---------------------------------------------------------------------------
# The clips: each is a function of time returning Params.
# ---------------------------------------------------------------------------


def steer_idle(t: float) -> Params:
    T = C.CLIPS["steer_idle"]
    w = 2 * pi * t / T
    p = Params()
    p.wheel = radians(5.0) * sin(w) + radians(2.5) * sin(2 * w + 0.7)
    p.shift = Vector((0.012 * sin(w), 0.0, 0.004 * (1 - cos(2 * w)) * 0.5))
    p.chest_pitch = 0.8 * sin(2 * w)
    glance = pulse(t, 2.2, 2.7, 3.2, 3.7)
    p.turn = 0.08 + 0.55 * glance
    p.yaw = 3.0 * sin(w + 1.0)
    p.head_pitch = 1.2 * sin(2 * w + 0.3) + 1.5 * glance
    return p


def wave(t: float) -> Params:
    base = steer_idle(0.0)
    p = base
    a = pulse(t, 0.0, 0.55, 1.95, 2.5)
    open_ = pulse(t, 0.0, 0.30, 2.20, 2.5)  # the hand relaxes open before it rises
    p.turn = base.turn + (0.85 - base.turn) * a
    p.head_roll = 4.0 * a * sin(2 * pi * t / 0.625)
    p.head_pitch = -3.0 * a
    p.shift = Vector((0.0, 0.0, 0.01 * a * abs(sin(2 * pi * t / 0.625))))
    p.curl["r"] = 1.1 * (1 - open_) + 0.22 * open_
    p.thumb["r"] = 0.6 * (1 - open_) + 0.25 * open_
    right, d0, p0, pole0 = grip("r", 0.0)
    sway = sin(2 * pi * t / 0.625)
    high = Vector((0.30 + 0.17 * sway, 0.12, 1.98 + 0.04 * abs(sway)))
    wrist = right.lerp(high, a)
    d = d0.lerp(Vector((0.1 * sway, 0.15, 1.0)), a)
    # The palm faces the visitor, who is BEARING degrees to port of the bow.
    b = radians(C.BEARING)
    toward = Vector((-sin(b), cos(b), 0.12))
    pn = p0.lerp(toward, a)
    pole = pole0.lerp(Vector((1.0, -0.2, 0.1)), a)
    p.hand["r"] = (wrist, d, pn, pole)
    return p


def shrug(t: float) -> Params:
    """Both shoulders up 8 cm, elbows and forearms out, palms up at chest height, the
    head tilted, held for 0.8 s."""
    p = steer_idle(0.0)
    a = pulse(t, 0.25, 0.75, 1.55, 2.15)
    p.turn = 0.08 + (0.8 - 0.08) * pulse(t, 0.0, 0.7, 1.6, 2.5)
    p.shrug = a
    p.head_roll = -12.0 * a
    p.head_pitch = 4.0 * a
    p.chest_pitch = -3.0 * a
    for side, sgn in (("l", -1.0), ("r", 1.0)):
        wr, d0, p0, pole0 = grip(side, 0.0)
        out = Vector((sgn * 0.40, 0.34, 1.30))
        d = d0.lerp(Vector((sgn * 0.35, 1.0, 0.15)), a)
        pn = p0.lerp(Vector((-sgn * 0.15, 0.0, 1.0)), a)
        pole = pole0.lerp(Vector((sgn * 1.0, -0.7, 0.15)), a)
        p.hand[side] = (wr.lerp(out, a), d, pn, pole)
        p.curl[side] = 1.1 * (1 - a) + 0.30 * a
        p.thumb[side] = 0.6 * (1 - a) + 0.20 * a
    return p


def salute(t: float) -> Params:
    """Right fingertips to the cap's brim, the upper arm near horizontal, crisp: a
    short, quick lift and a held pause."""
    p = steer_idle(0.0)
    a = pulse(t, 0.0, 0.45, 1.95, 2.5)
    p.turn = 0.08 + (0.9 - 0.08) * a
    p.head_pitch = -2.0 * a
    p.curl["r"] = 1.1 * (1 - a) + 0.04 * a
    p.thumb["r"] = 0.6 * (1 - a) + 0.0 * a
    p.brim = a
    p.brim_aim = (Vector((-0.80, 0.35, 0.25)), Vector((0.15, 0.35, -0.9)),
                  Vector((1.0, -0.3, 0.3)))
    return p


def talk(t: float) -> Params:
    """Offsets about the rest pose: only neck_01, head and spine_03 move."""
    T = C.CLIPS["talk"]
    w = 2 * pi * t / T
    p = Params()
    p.head_pitch = 5.0 * sin(2 * w) + 2.0 * sin(3 * w + 0.5)
    p.yaw = 3.0 * sin(w)
    p.head_roll = 2.5 * sin(w + 0.9)
    p.chest_pitch = 1.4 * sin(2 * w + 0.4)
    return p


def talk_pose(skel: Skeleton, prm: Params) -> dict:
    """The talk clip as bone offsets in the rest pose: three bones, nothing else.

    It is meant to be played additively over another clip, so it is expressed as a
    rotation of each bone from its rest, and the chest carries the head with it."""
    pose = Pose(skel)
    x = lambda deg: Matrix.Rotation(radians(deg), 3, "X")  # noqa: E731
    z = lambda deg: Matrix.Rotation(radians(deg), 3, "Z")  # noqa: E731
    y = lambda deg: Matrix.Rotation(radians(deg), 3, "Y")  # noqa: E731
    for n in skel.order:
        if n == "spine_03":
            pose.turn(n, x(prm.chest_pitch) @ z(prm.yaw * 0.3))
        elif n == "neck_01":
            pose.turn(n, x(prm.head_pitch * 0.4) @ z(prm.yaw * 0.3))
        elif n == "head":
            pose.turn(n, x(prm.head_pitch * 0.6) @ z(prm.yaw * 0.4) @ y(prm.head_roll))
        else:
            pose.keep(n)
    return {n: (pose.basis[n].to_quaternion(), pose.basis[n].to_translation())
            for n in ("spine_03", "neck_01", "head")}


CLIP_FUNCS = {
    "steer_idle": steer_idle, "wave": wave, "shrug": shrug, "salute": salute,
    "talk": talk,
}


# ---------------------------------------------------------------------------
# Baking
# ---------------------------------------------------------------------------


def thin(values: np.ndarray, tol: float) -> list[int]:
    """Indices of the keys to keep so that linear interpolation between them stays
    within `tol` of every sample (Douglas-Peucker on an N-dimensional curve)."""
    n = len(values)
    keep = {0, n - 1}
    stack = [(0, n - 1)]
    while stack:
        a, b = stack.pop()
        if b - a < 2:
            continue
        t = (np.arange(a + 1, b) - a) / (b - a)
        line = values[a] + (values[b] - values[a]) * t[:, None]
        err = np.linalg.norm(values[a + 1:b] - line, axis=1)
        i = int(np.argmax(err))
        if err[i] > tol:
            keep.add(a + 1 + i)
            stack += [(a, a + 1 + i), (a + 1 + i, b)]
    return sorted(keep)


def sample_clip(name: str, skel: Skeleton, axes: dict) -> dict:
    """Per bone, (quaternions, locations) for every frame of the clip, inclusive of
    the closing frame so that a clip lasts exactly its duration."""
    frames = round(C.CLIPS[name] * C.FPS)
    out = {}
    for f in range(frames + 1):
        t = f / C.FPS
        prm = CLIP_FUNCS[name](t)
        pose = talk_pose(skel, prm) if name == "talk" else pose_at(skel, axes, prm)
        for bone, (q, loc) in pose.items():
            qs, ls = out.setdefault(bone, ([], []))
            if qs and q.dot(qs[-1]) < 0:
                q = -q
            qs.append(q)
            ls.append(loc)
    return {b: (np.array([tuple(q) for q in qs]), np.array([tuple(l) for l in ls]))
            for b, (qs, ls) in out.items()}


TRANSLATED = ("Root", "pelvis")  # the only bones that carry a translation track


def make_linear(action) -> None:
    """Force every key to linear interpolation.

    The keys were thinned for linear interpolation, and the exporter turns anything
    else into CUBICSPLINE samplers with tangents, which the Meshopt quaternion filter
    then corrupts. Blender 5 keeps F-curves in layered actions, older ones on the
    action itself, so both are walked."""
    if hasattr(action, "fcurves"):
        curves = list(action.fcurves)
    else:
        curves = [fc for layer in action.layers for strip in layer.strips
                  for bag in strip.channelbags for fc in bag.fcurves]
    for fc in curves:
        for key in fc.keyframe_points:
            key.interpolation = "LINEAR"


def bake_clips(rig, fingers: bool) -> dict:
    """Author every clip and write it to the armature as an action of bone keys."""
    skel = Skeleton(rig)
    axes = {}
    for side in "lr":
        if f"index_01_{side}" in skel.has:
            axes.update(finger_axes(skel, side))
    samples = {name: sample_clip(name, skel, axes) for name in C.CLIPS}

    identity = np.array([1.0, 0.0, 0.0, 0.0])
    moves = set()
    for name, data in samples.items():
        if name == "talk":
            continue
        for bone, (qs, ls) in data.items():
            if np.abs(qs - identity).max() > 1e-4 or np.abs(ls).max() > 1e-5:
                moves.add(bone)

    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="POSE")
    for pb in rig.pose.bones:
        pb.rotation_mode = "QUATERNION"
    bpy.context.preferences.edit.keyframe_new_interpolation_type = "LINEAR"
    bpy.context.scene.render.fps = C.FPS
    rig.animation_data_create()
    actions = {}
    stats = {}
    for name, data in samples.items():
        action = bpy.data.actions.new(name)
        action.use_fake_user = True
        rig.animation_data.action = action
        for pb in rig.pose.bones:
            pb.rotation_quaternion = (1, 0, 0, 0)
            pb.location = (0, 0, 0)
        keys = 0
        bones = set(data) if name == "talk" else moves
        for bone in sorted(bones):
            pb = rig.pose.bones[bone]
            qs, ls = data.get(bone, (None, None))
            if qs is None:
                frames = round(C.CLIPS[name] * C.FPS)
                qs = np.tile(identity, (frames + 1, 1))
                ls = np.zeros((frames + 1, 3))
            for i in thin(qs, C.KEY_TOLERANCE):
                pb.rotation_quaternion = qs[i]
                pb.keyframe_insert("rotation_quaternion", frame=i + 1, group=bone)
                keys += 1
            # Only the hips travel; every other bone is a pure rotation, and a foot's
            # sub-millimetre drift is not worth a track.
            if bone in TRANSLATED and np.abs(ls).max() > 1e-5:
                for i in thin(ls, C.KEY_TOLERANCE * 0.5):
                    pb.location = ls[i]
                    pb.keyframe_insert("location", frame=i + 1, group=bone)
                    keys += 1
        make_linear(action)
        actions[name] = action
        stats[name] = keys
    bpy.ops.object.mode_set(mode="OBJECT")
    rig.animation_data.action = actions["steer_idle"]
    print("[clips] keys per clip", stats)
    return actions
