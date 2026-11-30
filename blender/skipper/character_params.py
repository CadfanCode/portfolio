"""
Every number in the skipper character, each with its source.

`SPEC` marks a number from the brief, the design document or the yacht itself;
`FITTED` marks one chosen by eye against the renders in `blender/renders/skipper/`.
Lengths are metres in the character's own frame: the origin is on the deck under
the helmsman's feet, +X is his right (starboard), +Y is the way he faces (the bow),
+Z is up. The glTF exporter's Y-up conversion turns that into the app's frame, bow
along -Z, which is what the yacht's own nodes use.
"""

from dataclasses import dataclass
from math import atan2, cos, degrees, radians, sin

from skipper import yacht_params as Y

# ---------------------------------------------------------------------------
# The man
# ---------------------------------------------------------------------------

BODY_MACRO = {  # SPEC (brief): MPFB macro sliders for an old, heavy, strong man.
    "gender": 1.0, "age": 0.85, "muscle": 0.55, "weight": 0.65, "height": 0.55,
}
BODY_BASE_TRIS = {  # FITTED: triangles per region in the committed base mesh.
    "head": 3400, "hand": 1100, "arm": 1300, "torso": 1700, "leg": 1100, "foot": 700,
}

HEIGHT_RANGE = (1.72, 1.85)  # SPEC (brief): stature including the cap.
WRIST_TO_RIM = 0.03  # SPEC (brief): a hand on the wheel is within 3 cm of the rim.
WEIGHT_BONES = 4  # SPEC (brief): at most four bone influences per vertex.
WEIGHT_TOLERANCE = 0.01  # SPEC (brief): weights sum to 1 +- 0.01.

# Where the wheel is, relative to his feet (Blender axes, bow +Y).
HUB = (0.0, Y.WHEEL_CENTRE[1] - Y.HELM_Y, 0.95)  # SPEC: README, 0.95 m above the sole.
TILT = radians(Y.WHEEL_TILT_DEG)  # SPEC
RIM = Y.WHEEL_RIM_RADIUS  # SPEC

# The brief's visitor and berths (src/skipper/path.ts): eye position, and the
# yacht's position and rotation.y at each berth. `visitor_bearing` solves the
# direction from the helm to the eye in the helmsman's frame.
VISITOR_EYE = (0.34, 3.15)  # SPEC: world (x, z) of the visitor's eye.
BERTHS = ((-9.25, -11.94, 120.0, 2.0), (-4.981, -14.204, 141.0, 1.0))  # SPEC: (x, z,
# theta deg, weight): landscape counts twice as much as portrait.
HELM_LOCAL_Z = -Y.HELM_Y  # SPEC: the helm, 2.95 m abaft amidships, in glTF z.


def visitor_bearing() -> float:
    """Degrees to port of the bow at which the visitor lies, weighted over berths."""
    angles = []
    for bx, bz, theta, weight in BERTHS:
        t = radians(theta)
        hx = bx + HELM_LOCAL_Z * sin(t)
        hz = bz + HELM_LOCAL_Z * cos(t)
        dx, dz = VISITOR_EYE[0] - hx, VISITOR_EYE[1] - hz
        local_x = dx * cos(t) - dz * sin(t)  # +x starboard
        local_z = dx * sin(t) + dz * cos(t)  # -z forward
        angles.append((degrees(atan2(-local_x, -local_z)), weight))
    return sum(a * w for a, w in angles) / sum(w for _, w in angles)


BEARING = visitor_bearing()  # SPEC: ~72 deg left of the bow; see README.

# How a turn toward the visitor is shared out, bone by bone (sums to 1): the hips
# turn a little, the upper torso more, the neck and head most, and the feet stay.
TURN_SHARE = {  # FITTED
    "pelvis": 0.06, "spine_01": 0.06, "spine_02": 0.08, "spine_03": 0.10,
    "neck_01": 0.22, "head": 0.48,
}

# ---------------------------------------------------------------------------
# Clothes: offsets from the skin, in metres, and where each garment stops.
# ---------------------------------------------------------------------------

JACKET_THICK = 0.020  # FITTED: shell over the torso.
SLEEVE_THICK = 0.016  # FITTED: shell over the arms.
TROUSER_THICK = 0.011  # FITTED
TROUSER_FLARE = 0.020  # FITTED: extra at the hem, over the boot tops.
BOOT_THICK = 0.017  # FITTED
LIP = 0.010  # FITTED: the hem's visible thickness, drawn back toward the skin.
HEM_Z = 0.855  # FITTED: jacket hem, a hand below the waist.
COLLAR_FROM_Z = 1.505  # FITTED: the collar begins here on the neck ...
COLLAR_TOP_Z = 1.598  # FITTED: ... and stands up to here.
COLLAR_STAND = 0.014  # FITTED: extra offset at the collar top.
CUFF_T = 0.84  # FITTED: sleeve ends this far along the lower arm, elbow to wrist.
BOOT_TOP_Z = 0.31  # FITTED: sea boots, mid-calf; the trouser hem hangs over this line.
SOLE = 0.010  # FITTED: boot sole thickness; the whole body is lifted by this.

# Folds in the cloth: amplitude and wavelength near each joint, metres.
# Large and few: a crease or two at each elbow and the waist, not a ribbed sleeve. The
# first pass used a 55 mm wavelength and painted it at half that, which read as tyres.
FOLD_AMPLITUDE = 0.0090  # FITTED
FOLD_WAVELENGTH = 0.130  # FITTED
FOLD_REACH = 0.085  # FITTED: how far from a joint the folds extend.
FOLD_SHADE = 0.055  # FITTED: how much the painted shading darkens a fold's trough.

# Cap, beard and hair: heights are relative to the eye line (landmarks from the mesh).
CAP_FRONT_ABOVE_EYE = 0.043  # FITTED: cap's front edge, above the eyes: low on the brow.
CAP_SIDE_ABOVE_EYE = 0.036  # FITTED: ... over the ears.
CAP_BACK_ABOVE_EYE = 0.004  # FITTED: ... at the nape.
CAP_THICK = 0.011  # FITTED
BRIM_LENGTH = 0.040  # FITTED: short fisherman's brim.
BRIM_DROP = 0.012  # FITTED: the brim tips down.
CAP_BAND = 0.020  # FITTED: height of the darker hat band above the cap's edge.
BADGE_RADIUS = 0.0105  # FITTED: the little yellow dot on the cap's front.
BADGE_ABOVE_EDGE = 0.034  # FITTED: its height above the cap's front edge.
BRIM_SPAN = 0.62  # FITTED: fraction of the cap's rim, centred on the front, with a brim.
BEARD_TOP_BELOW_EYE = 0.046  # FITTED: beard reaches up the cheeks to here.
BEARD_THICK = 0.011  # FITTED
BEARD_CHIN = 0.026  # FITTED: extra at the chin.
MOUSTACHE_THICK = 0.016  # FITTED
MOUTH_HALF_WIDTH = 0.028  # FITTED: the mouth is left open in the beard.
MOUTH_HALF_HEIGHT = 0.011  # FITTED
HAIR_THICK = 0.008  # FITTED
# The eyes are painted, not modelled: the skin is a shell with no socket in it, so
# a sphere behind it showed as a blue slit. These are in metres on the face.
EYE_HALF_WIDTH = 0.0148  # FITTED: the almond of white, corner to corner.
EYE_HALF_HEIGHT = 0.0064  # FITTED: ... and from lid to lid.
IRIS_RADIUS = 0.0056  # FITTED
PUPIL_RADIUS = 0.0026  # FITTED
BROW_ABOVE_EYE = 0.0235  # FITTED: eyebrow's centre line above the eye's centre.
BROW_HALF_THICK = 0.0065  # FITTED

# The visitor's shrug and salute, which have to be big enough to read at 115 px.
SHRUG_SHOULDER_RISE = 0.08  # SPEC (brief): shoulders go up 8 cm.
SHRUG_DEGREES = 32.0  # FITTED: clavicle swing that lifts the shoulder joint 8 cm.
SALUTE_BRIM = (0.085, 0.090, 1.700)  # FITTED: the cap's right front edge, in the rest
# pose and the character's frame; the salute carries it along with the head's turn.
FINGER_REACH = 0.19  # FITTED: wrist to fingertip, measured on the hi skeleton.

# Colours: the brief's brand hexes, and the rest chosen by eye.
JACKET = "#F5C21E"  # SPEC (brief)
CAP = "#0B4C76"  # SPEC (brief)
TROUSERS = "#0B1B2B"  # SPEC (brief)
BEARD = "#E6E3DB"  # FITTED: grey-white.
SKIN = "#DDB490"  # FITTED: light tan, weathered; the nose and cheeks are painted ruddier.
BADGE = "#F5C21E"  # SPEC (brief): the flag yellow, as the jacket.
BOOTS = "#14181C"  # FITTED
SOLE_COLOUR = "#D9D4C8"  # FITTED

# ---------------------------------------------------------------------------
# The wheel grip and the clips
# ---------------------------------------------------------------------------

GRIP_ANGLE = radians(56.0)  # FITTED: hands at ten and two, measured from the rim's top.
FPS = 30  # SPEC (brief)
CLIPS = {  # SPEC (brief): name -> duration in seconds.
    "steer_idle": 4.0, "wave": 2.5, "shrug": 2.5, "salute": 2.5, "talk": 3.0,
}
KEY_TOLERANCE = 0.0020  # FITTED: keyframe thinning, quaternion and metre error.


@dataclass(frozen=True)
class Detail:
    name: str
    targets: dict  # FITTED: triangles per region before the clothes are cut.
    base_total: int  # FITTED: ... and the whole body's, which also counts the seams.
    fingers: bool  # FITTED: finger bones kept.
    texture: int  # SPEC: atlas size, 1024 desktop and 512 mobile.
    eye_segments: int  # FITTED
    tri_budget: int  # SPEC: 9000 desktop and 3500 mobile.
    glb_budget: int  # SPEC share: 600 KB desktop and 200 KB mobile.
    webp_quality: int  # FITTED


HI = Detail(
    "hi",
    {"head": 2100, "hand": 640, "arm": 800, "torso": 1000, "leg": 640, "foot": 400},
    6900, True, 1024, 12, 9000, 600 * 1024, 82,
)
LO = Detail(
    "lo",
    {"head": 700, "hand": 200, "arm": 330, "torso": 380, "leg": 240, "foot": 150},
    1800, False, 512, 6, 3500, 200 * 1024, 78,
)
