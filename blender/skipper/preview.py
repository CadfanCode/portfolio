"""
Render the yacht to PNGs so it can be looked at: `blender/renders/skipper/`.

    flatpak run org.blender.Blender -b --factory-startup \\
        --python "$PWD/blender/skipper/preview.py" -- --project "$PWD"

The views are the ones the app will actually show. `broadside` is the hero:
port side, a camera at eye height (1.6 m) fourteen metres off, which is where a
visitor on the Maxi's deck sees the yacht pass. The quarter and bow views judge
whether the hull reads as a boat from the angles the broadside hides, and the plan
checks symmetry and the deck's layout. The water is a flat plane at z = 0, as in
the Maxi preview, so freeboard and the boot stripe can be judged against it.
"""

import os
import sys
from math import atan2, cos, degrees, radians, sin

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import bpy  # noqa: E402

def _berth() -> tuple:
    """The camera the app will hold at the berth, in the yacht's own frame.

    The viewer's eye is 1.62 m above the water and 14 m from the helm. Seen from
    there the port side faces the camera with the bow pointing 65 degrees to the
    left of the view axis -- so the boat is angled, bow left and slightly away --
    which puts the camera at the helm minus 14 m along the axis that is the bow
    direction turned 65 degrees clockwise. The aim is raised to take in the mast.
    """
    helm = (0.0, -2.95)
    a = radians(65.0)
    axis = (sin(a), cos(a))
    eye = (helm[0] - 14.0 * axis[0], helm[1] - 14.0 * axis[1], 1.62)
    return (eye, (0.0, -1.0, 4.6), 20, None, 0.72)


# name: (camera location, aim point, lens mm or None for ortho, ortho scale, aspect)
VIEWS = {
    "berth": _berth(),
    "sails_full_port": ((-17.0, -2.0, 5.6), (0.0, -0.4, 6.0), 35, None, 1.1),
    "sails_full_stbd": ((17.0, -2.0, 5.6), (0.0, -0.4, 6.0), 35, None, 1.1),
    # The logos up close, square on to each face: the sail's centre of logo, 7 m out.
    "sail_main_port": ((-7.4, 0.15, 5.11), (-0.66, -0.86, 5.11), 50, None, 0.5),
    "sail_main_stbd": ((6.1, -1.85, 5.11), (-0.66, -0.86, 5.11), 50, None, 0.5),
    "sail_jib_port": ((-7.8, 3.5, 3.18), (-0.79, 2.13, 3.18), 50, None, 0.5),
    "sail_jib_stbd": ((6.0, 0.9, 3.18), (-0.79, 2.13, 3.18), 50, None, 0.5),
    "broadside": ((-14.0, 0.0, 1.6), (0.0, 0.0, 1.1), 50, None, 0.5),
    "broadside_stbd": ((14.0, 0.0, 1.6), (0.0, 0.0, 1.1), 50, None, 0.5),
    "port_quarter": ((-8.5, -10.0, 3.0), (0.0, 0.0, 0.9), 45, None, 0.7),
    "bow_three_quarter": ((-7.0, 11.0, 2.6), (0.0, 0.5, 0.9), 45, None, 0.7),
    "plan": ((0.0, 0.0, 20.0), (0.0, 0.0, 0.0), None, 11.0, 1.0),
    "cockpit": ((-2.4, -7.5, 3.4), (0.0, -2.6, 0.9), 40, None, 0.7),
    "helm": ((-1.6, -5.4, 2.4), (0.0, -2.7, 1.3), 40, None, 0.7),
    "profile_ortho": ((-20.0, 0.0, 1.0), (0.0, 0.0, 1.0), None, 11.0, 0.35),
}


def look_at(location, target):
    dx, dy, dz = (t - l for t, l in zip(target, location))
    flat = (dx * dx + dy * dy) ** 0.5
    return (degrees(atan2(flat, -dz)), 0.0, degrees(atan2(-dx, dy)))


def setup_world() -> None:
    world = bpy.data.worlds.new("preview")
    world.use_nodes = True
    bg = world.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (0.60, 0.74, 0.92, 1)
    bg.inputs[1].default_value = 0.55
    bpy.context.scene.world = world

    for name, energy, rot in (("key", 3.2, (50, 0, 40)), ("port", 2.4, (55, 0, -140))):
        light = bpy.data.lights.new(name, type="SUN")
        light.energy = energy
        obj = bpy.data.objects.new(name, light)
        obj.rotation_euler = tuple(radians(a) for a in rot)
        bpy.context.scene.collection.objects.link(obj)

    mesh = bpy.data.meshes.new("sea")
    s = 80.0
    corners = [(-s, -s, 0), (s, -s, 0), (s, s, 0), (-s, s, 0)]
    mesh.from_pydata(corners, [], [(0, 1, 2, 3)])
    sea = bpy.data.objects.new("sea", mesh)
    mat = bpy.data.materials.new("sea")
    mat.use_nodes = True
    b = mat.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (0.03, 0.17, 0.26, 1)
    b.inputs["Roughness"].default_value = 0.55
    sea.data.materials.append(mat)
    bpy.context.scene.collection.objects.link(sea)


def render_view(name, spec, out_dir, resolution) -> str:
    location, aim, lens, ortho, aspect = spec
    data = bpy.data.cameras.new(name)
    if ortho:
        data.type = "ORTHO"
        data.ortho_scale = ortho
    else:
        data.lens = lens
    data.clip_start, data.clip_end = 0.1, 200.0
    cam = bpy.data.objects.new(name, data)
    cam.location = location
    cam.rotation_euler = tuple(radians(a) for a in look_at(location, aim))
    bpy.context.scene.collection.objects.link(cam)
    scene = bpy.context.scene
    scene.camera = cam
    scene.render.resolution_x = resolution
    scene.render.resolution_y = int(resolution * aspect)
    scene.render.resolution_percentage = 100
    path = os.path.join(out_dir, f"{name}.png")
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    bpy.data.objects.remove(cam, do_unlink=True)
    return path


def main() -> int:
    args = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    project = os.getcwd()
    resolution = 1400
    for i, tok in enumerate(args):
        if tok == "--project":
            project = os.path.abspath(args[i + 1])
        elif tok == "--resolution":
            resolution = int(args[i + 1])

    blend = os.path.join(project, "blender", "skipper-yacht.blend")
    sub = "skipper"
    only = None
    for i, tok in enumerate(args):
        if tok == "--blend":  # preview another build, e.g. the lo-res one
            blend = os.path.abspath(args[i + 1])
        elif tok == "--out":
            sub = args[i + 1]
        elif tok == "--only":
            only = args[i + 1].split(",")
    if not os.path.exists(blend):
        print(f"[skipper preview] no build at {blend} -- run the skipper build first")
        return 1
    bpy.ops.wm.open_mainfile(filepath=blend)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.image_settings.file_format = "PNG"
    # 'Standard', not AgX or Filmic: the brand hexes have to come out as written.
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    # The mask lid is a depth occluder in the app; hide it so the well is visible.
    if "mask_lid" in bpy.data.objects:
        bpy.data.objects["mask_lid"].hide_render = True
    setup_world()

    out_dir = os.path.join(project, "blender", "renders", sub)
    os.makedirs(out_dir, exist_ok=True)
    for name, spec in VIEWS.items():
        if only and name not in only:
            continue
        print(f"[skipper preview] wrote {render_view(name, spec, out_dir, resolution)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
