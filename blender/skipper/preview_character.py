"""
Render the skipper at the helm of the yacht, from where the visitor stands.

    flatpak run org.blender.Blender -b --factory-startup \\
        --python "$PWD/blender/skipper/preview_character.py" -- --project "$PWD"

It opens `blender/skipper-character.blend` (the hi build, with its clips), appends
the yacht from `blender/skipper-yacht.blend`, stands him on the sole and renders
contact sheets into `blender/renders/skipper/character/`: each clip at four times
from the visitor's own bearing and distance, a turnaround with the whole figure in
frame, a face close-up, and a thumbnail at the size he really is on screen (about
115 px tall), which is the only scale at which a pose can be judged honestly. The visitor's position is the one in
`character_params.py`, the first (landscape) berth.
"""

import os
import sys
from math import atan2, cos, degrees, radians, sin

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import bpy  # noqa: E402
import numpy as np  # noqa: E402

from skipper import character_params as C  # noqa: E402
from skipper import yacht_params as Y  # noqa: E402

FEET = (0.0, Y.HELM_Y, 0.80)


def visitor_eye() -> tuple:
    """The visitor's eye in the yacht's own Blender frame (+Y bow), landscape berth."""
    bx, bz, theta = C.BERTHS[0][:3]
    t = radians(theta)
    hx, hz = bx + C.HELM_LOCAL_Z * sin(t), bz + C.HELM_LOCAL_Z * cos(t)
    dx, dz = C.VISITOR_EYE[0] - hx, C.VISITOR_EYE[1] - hz
    lx = dx * cos(t) - dz * sin(t)
    lz = dx * sin(t) + dz * cos(t)
    return (lx, Y.HELM_Y - lz, 1.62)


def look_at(location, target):
    dx, dy, dz = (t - l for t, l in zip(target, location))
    return (degrees(atan2((dx * dx + dy * dy) ** 0.5, -dz)), 0.0, degrees(atan2(-dx, dy)))


def setup(project: str) -> None:
    scene = bpy.context.scene
    yacht = os.path.join(project, "blender", "skipper-yacht.blend")
    with bpy.data.libraries.load(yacht) as (src, dst):
        dst.objects = list(src.objects)
    for obj in dst.objects:
        if obj is not None:
            scene.collection.objects.link(obj)
            if obj.name == "mask_lid":
                obj.hide_render = True
    scene.render.engine = "BLENDER_EEVEE"
    scene.view_settings.view_transform = "Standard"
    world = bpy.data.worlds.new("w")
    world.use_nodes = True
    bg = world.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (0.60, 0.74, 0.92, 1)
    bg.inputs[1].default_value = 0.55
    scene.world = world
    for name, energy, rot in (("key", 3.2, (50, 0, 40)), ("port", 2.4, (55, 0, -140))):
        light = bpy.data.lights.new(name, type="SUN")
        light.energy = energy
        o = bpy.data.objects.new(name, light)
        o.rotation_euler = tuple(radians(a) for a in rot)
        scene.collection.objects.link(o)
    mesh = bpy.data.meshes.new("sea")
    s = 80.0
    mesh.from_pydata([(-s, -s, 0), (s, -s, 0), (s, s, 0), (-s, s, 0)], [], [(0, 1, 2, 3)])
    sea = bpy.data.objects.new("sea", mesh)
    mat = bpy.data.materials.new("sea")
    mat.use_nodes = True
    mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (
        0.03, 0.17, 0.26, 1)
    sea.data.materials.append(mat)
    scene.collection.objects.link(sea)
    rig = bpy.data.objects["armature"]
    rig.location = FEET
    for obj in bpy.data.objects:
        if obj.type == "MESH" and obj.parent is rig:
            obj.location = (0, 0, 0)


def shoot(path, location, target, lens, size):
    scene = bpy.context.scene
    data = bpy.data.cameras.new("c")
    data.lens = lens
    data.clip_start, data.clip_end = 0.1, 300.0
    cam = bpy.data.objects.new("c", data)
    scene.collection.objects.link(cam)
    cam.location = location
    cam.rotation_euler = tuple(radians(a) for a in look_at(location, target))
    scene.camera = cam
    scene.render.resolution_x, scene.render.resolution_y = size
    scene.render.resolution_percentage = 100
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    bpy.data.objects.remove(cam, do_unlink=True)


def sheet(paths, out):
    imgs = []
    for p in paths:
        im = bpy.data.images.load(p)
        w, h = im.size
        a = np.empty(w * h * 4, np.float32)
        im.pixels.foreach_get(a)
        imgs.append(a.reshape(h, w, 4))
        bpy.data.images.remove(im)
    tile = np.concatenate(imgs, axis=1)
    h, w = tile.shape[:2]
    im = bpy.data.images.new("sheet", w, h)
    im.pixels.foreach_set(tile.ravel())
    im.filepath_raw = out
    im.file_format = "PNG"
    im.save()
    bpy.data.images.remove(im)
    for p in paths:
        os.remove(p)


def main() -> int:
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    project = os.getcwd()
    for i, tok in enumerate(args):
        if tok == "--project":
            project = os.path.abspath(args[i + 1])
    bpy.ops.wm.open_mainfile(filepath=os.path.join(project, "blender",
                                                   "skipper-character.blend"))
    setup(project)
    rig = bpy.data.objects["armature"]
    out = os.path.join(project, "blender", "renders", "skipper", "character")
    os.makedirs(out, exist_ok=True)
    eye = visitor_eye()
    aim = (FEET[0], FEET[1], FEET[2] + 1.0)
    dist = sum((a - b) ** 2 for a, b in zip(eye, aim)) ** 0.5
    print(f"[character preview] visitor eye {tuple(round(c, 2) for c in eye)}, "
          f"{dist:.1f} m, bearing {C.BEARING:.1f} deg")
    scene = bpy.context.scene
    for clip, duration in C.CLIPS.items():
        rig.animation_data.action = bpy.data.actions[clip]
        paths = []
        for k, frac in enumerate((0.10, 0.35, 0.60, 0.85)):
            scene.frame_set(1 + round(frac * duration * C.FPS))
            p = os.path.join(out, f"_{clip}_{k}.png")
            shoot(p, eye, aim, 260, (500, 650))
            paths.append(p)
        sheet(paths, os.path.join(out, f"{clip}.png"))
        print(f"[character preview] wrote {clip}.png")
    # A turnaround in the steering pose. The whole figure has to fit: 1.8 m tall in a
    # 650 px frame, so a 50 mm lens at 3.6 m, aimed at his middle.
    rig.animation_data.action = bpy.data.actions["steer_idle"]
    scene.frame_set(1)
    paths = []
    for k, ang in enumerate((0, 90, 145, 270)):
        a = radians(ang)
        loc = (FEET[0] + 3.6 * sin(a), FEET[1] - 3.6 * cos(a), FEET[2] + 1.0)
        p = os.path.join(out, f"_turn_{k}.png")
        shoot(p, loc, (FEET[0], FEET[1], FEET[2] + 0.92), 50, (500, 650))
        paths.append(p)
    sheet(paths, os.path.join(out, "turnaround.png"))
    # The face: front, then three-quarters from his left and from the visitor's side,
    # and the wave's face as the visitor sees it. 0.8 m away, 85 mm lens.
    head = rig.matrix_world @ rig.pose.bones["head"].tail
    face = (head.x, head.y, head.z - 0.095)
    paths = []
    for k, (clip, frac, ang) in enumerate((("steer_idle", 0.0, 0), ("steer_idle", 0.0, 35),
                                           ("steer_idle", 0.0, -35),
                                           ("wave", 0.35, 70))):
        rig.animation_data.action = bpy.data.actions[clip]
        scene.frame_set(1 + round(frac * C.CLIPS[clip] * C.FPS))
        if clip == "wave":
            head = rig.matrix_world @ rig.pose.bones["head"].tail
            face = (head.x, head.y, head.z - 0.095)
        a = radians(ang)
        loc = (face[0] - 0.8 * sin(a), face[1] + 0.8 * cos(a), face[2] + 0.04)
        p = os.path.join(out, f"_face_{k}.png")
        shoot(p, loc, face, 85, (500, 500))
        paths.append(p)
    sheet(paths, os.path.join(out, "face.png"))
    # The real size: he is about 115 px tall on a phone. Cropped to the figure, in
    # the steering pose and in each gesture at its extreme.
    paths = []
    for clip, frac in (("steer_idle", 0.0), ("wave", 0.35), ("shrug", 0.46),
                       ("salute", 0.5)):
        rig.animation_data.action = bpy.data.actions[clip]
        scene.frame_set(1 + round(frac * C.CLIPS[clip] * C.FPS))
        p = os.path.join(out, f"_thumb_{clip}.png")
        shoot(p, eye, aim, 44, (1600, 900))
        im = bpy.data.images.load(p)
        w, h = im.size
        a = np.empty(w * h * 4, np.float32)
        im.pixels.foreach_get(a)
        a = a.reshape(h, w, 4)
        cy, cx = h // 2, w // 2
        crop = np.ascontiguousarray(a[cy - 120:cy + 120, cx - 120:cx + 120])
        t = bpy.data.images.new(f"thumb_{clip}", 240, 240)
        t.pixels.foreach_set(crop.ravel())
        q = os.path.join(out, f"_t_{clip}.png")
        t.filepath_raw = q
        t.file_format = "PNG"
        t.save()
        bpy.data.images.remove(im)
        os.remove(p)
        paths.append(q)
    sheet(paths, os.path.join(out, "thumb_115px.png"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
