"""
Every dimension of the SkepparKlar yacht, each with where it came from.

The portfolio's Maxi 77 is a measured, class-ruled boat and `params.py` is
written to that standard. This yacht is not a class boat: it is a modern ~31 ft
wheel-steered sloop that sails across the archipelago behind the visitor, seen
from about fourteen metres. So the numbers here come from two places
only. Those marked `SPEC` are fixed by the SkepparKlar design document (and are
mirrored in `src/skipper/dims.ts`, which the app reads); those marked `FITTED`
were chosen by eye against the proportions of contemporary 9-10 m cruisers --
Hallberg-Rassy 31, Bavaria Cruiser 34, Dehler 34 -- and are free to change as
long as `skipper/verify.py` stays green.

Units are metres. Blender axes: +X starboard, +Y bow, +Z up, with the origin
amidships at the waterline. The glTF exporter's Y-up conversion turns that into
the app's frame, where the bow points down -Z, with no further work here.

This file deliberately does not import or extend `params.py`. The two boats share
a pipeline (`lib/`), not a set of numbers; coupling them would mean a change to
the Maxi's rudder shifting the skipper's yacht.
"""

from lib.curves import Curve

# ---------------------------------------------------------------------------
# Principal dimensions
# ---------------------------------------------------------------------------

LOA = 9.5  # SPEC: length overall, stem head to the back of the bathing platform.
BEAM = 3.1  # SPEC: maximum beam, at the sheer.
MAST_TOP = 12.2  # SPEC: masthead (the wind vane's tip) above the waterline.
HELM_Y = -2.95  # SPEC: the helmsman's feet, 2.95 m aft of amidships, on the sole.
HEAD_HEIGHT = 2.6  # SPEC: crown of the skipper's head above the waterline (dims.ts).
SKIPPER_HEIGHT = 1.78  # SPEC: the skipper's stature, which fixes the sole below.

BOW_Y = LOA / 2
STERN_Y = -LOA / 2  # The platform's after edge; the hull proper stops at TRANSOM_Y.
TRANSOM_Y = -4.40  # FITTED: the transom's top edge; the sugar scoop sticks out behind.
HALF_BEAM_MAX = BEAM / 2

LOGO_FORE = 2.8  # SPEC: hull logo spans 2.8 m forward of amidships ...
LOGO_AFT = 2.6  # SPEC: ... to 2.6 m aft of it.
LOGO_CENTRE_Z = 0.65  # SPEC: centred 0.65 m above the waterline.

# The captured wordmark PNG is 2631 x 408 px. Its aspect fixes the panel height.
LOGO_PIXELS = (2631, 408)  # FITTED: size of refs/skepparklar-logo.png as captured.
LOGO_TEXTURE_WIDTH = 1024  # SPEC: largest texture budget, desktop.
LOGO_OFFSET = 0.004  # FITTED: panel stands this far off the hull; kills z-fighting.

# ---------------------------------------------------------------------------
# Hull
# ---------------------------------------------------------------------------

# Freeboard along the length. FITTED: as straight as the brief allows. The hull
# logo is 0.84 m tall and centred 0.65 m up (SPEC), so its top edge is at 1.07 m;
# the yellow sheer line has to clear that by a hand's breadth, which puts the
# sheer at 1.19 m or more over the whole logo span. The lift is therefore all
# in the bow, and small: 0.27 m over four metres.
SHEER = Curve(
    [
        (-4.40, 1.22),
        (-3.0, 1.205),
        (-1.0, 1.195),
        (0.8, 1.21),
        (2.5, 1.28),
        (3.9, 1.38),
        (4.75, 1.46),
    ]
)

# Half-beam at the sheer. FITTED: widest just aft of amidships, carried well aft
# to a broad transom, and a fine bow that is nearly straight in plan from three
# and a half metres forward, as on any cruiser drawn after 2000.
HALF_BEAM = Curve(
    [
        (-4.40, 1.04),
        (-3.4, 1.30),
        (-1.8, 1.49),
        (-0.6, HALF_BEAM_MAX),
        (1.0, 1.45),
        (2.4, 1.10),
        (3.5, 0.62),
        (4.3, 0.24),
        (4.75, 0.0),
    ]
)

# Centreline of the hull bottom. FITTED: the transom's foot is only 0.06 m above
# the waterline (the hull rockers up aft, so the stern is slim and does not drag a
# wave), and the stem is near-plumb: it cuts the waterline at about y = 4.3 and
# reaches the sheer only 0.45 m further forward, a rake of about 17 degrees.
PROFILE = Curve(
    [
        (-4.40, 0.06),
        (-3.4, -0.18),
        (-1.4, -0.48),
        (1.2, -0.46),
        (3.0, -0.26),
        (3.9, -0.06),
        (4.35, 0.12),
        (4.58, 0.65),
        (4.75, 1.46),
    ]
)

# Section shape, as in the Maxi's hull: x = half_beam * (1 - u**fullness)**(1/tuck).
SECTION_FULLNESS = Curve([(-4.40, 3.6), (-1.0, 3.8), (2.0, 3.0), (4.75, 2.2)])  # FITTED
SECTION_TUCK = Curve([(-4.40, 1.5), (-1.0, 1.25), (2.0, 1.0), (4.75, 0.9)])  # FITTED
TRANSOM_RAKE = 0.12  # FITTED: the transom's foot sits this far forward of its top edge.
FLARE = 0.045  # FITTED: topsides lean outward by this fraction of the half-beam.

# Sugar scoop: a bathing platform dropped to just above the water, under the
# transom's overhang. It is part of the hull node so LOA is 9.5 m to its edge.
PLATFORM_Z = 0.24  # FITTED: top of the platform above the waterline.
PLATFORM_THICKNESS = 0.045  # FITTED
PLATFORM_HALF_WIDTH_AFT = 0.78  # FITTED: half-width at the after edge; the platform
# is wider where it meets the transom and narrows to a rounded back.

# Appendages. FITTED: simple, and below the water, where nobody looks.
KEEL_Y = (-0.85, 0.65)  # FITTED: fin root chord, leading to trailing edge.
KEEL_TIP_Y = (-0.25, 0.35)  # FITTED: ... and at the tip.
KEEL_DEPTH = -1.55  # FITTED: draught, a little over 1.5 m for a 31 ft cruiser.
KEEL_THICKNESS = 0.11  # FITTED: fin thickness as a fraction of chord.
RUDDER_Y = (-3.75, -3.30)  # FITTED: blade root chord, under the stern.
RUDDER_TIP_Y = (-3.68, -3.38)  # FITTED
RUDDER_DEPTH = -1.15  # FITTED

# ---------------------------------------------------------------------------
# Livery
# ---------------------------------------------------------------------------

STRIPE_LOW = -0.04  # FITTED: blue boot stripe, below the waterline so waves keep it.
STRIPE_HIGH = 0.13  # FITTED: ... and 130 mm above it.
SHEER_LINE = 0.07  # FITTED: yellow sheer line depth below the deck edge.

PALETTE = {  # SPEC: the four brand colours, plus FITTED neutrals for the rest.
    "yellow": "#F5C21E",
    "blue": "#0B4C76",
    "navy": "#0B1B2B",
    "white": "#FFFFFF",
    "deck": "#ECEEEE",  # FITTED: gelcoat a shade off the hull white so planes read.
    "teak": "#A9794B",  # FITTED: teak cockpit sole and seats.
    "teak_seam": "#4A3220",  # FITTED: the black caulking between teak slats.
    "glass": "#0C1822",  # FITTED: smoked window acrylic.
    "steel": "#C4CACE",  # FITTED: brushed stainless.
    "antifoul": "#E4E7E9",  # FITTED: below the stripe, mostly under the sea.
    "alu": "#B7BEC4",  # FITTED: anodised mast and boom.
    "wire": "#6E767C",  # FITTED: 1x19 stainless rigging wire, duller than steel.
    "rope": "#E9E3D2",  # FITTED: sheets and halyards, undyed polyester.
    "rope_red": "#B3261E",  # FITTED: the jib sheet's tracer.
    "flag_blue": "#006AA7",  # SPEC: Swedish flag, as the national standard gives it.
    "flag_yellow": "#FECC02",  # SPEC: ... and its cross.
}

# ---------------------------------------------------------------------------
# Deck, coachroof, cockpit
# ---------------------------------------------------------------------------

DECK_CROWN = 0.08  # FITTED: camber of the deck, centreline above the sheer.
SIDE_DECK = 0.42  # FITTED: generous walkway between the sheer and the coachroof.
SIDE_DECK_COCKPIT = 0.30  # FITTED: narrower abaft the cabin, where the well widens.
TOERAIL_WIDTH = 0.035  # FITTED
TOERAIL_HEIGHT = 0.05  # FITTED

# A low, sleek coachroof as on a modern cruiser: a cambered wedge that is 0.38 m
# at its after end and runs out to nothing in the deck forward of the mast.
COACHROOF_AFT_Y = -1.05  # FITTED: companionway face; also the cockpit's forward wall.
COACHROOF_FORE_Y = 1.90  # FITTED: where the roof has tapered to nothing.
COACHROOF_FLAT_Y = -0.25  # FITTED: the roof is full height back to here.
COACHROOF_HEIGHT = 0.34  # FITTED: side wall; plus the crown, 0.38 m above the deck.
COACHROOF_ROOF_CROWN = 0.04  # FITTED: camber of the roof at full height.
COACHROOF_TUMBLEHOME = 0.20  # FITTED: sides lean inboard, metres per metre of height.
LENS_LOW = 0.28  # FITTED: lens bottom, as a fraction of the wall height.
LENS_HEIGHT = 0.16  # FITTED: the one long slim wraparound lens per side, 0.16 m tall.
LENS_Y = (-0.85, 1.45)  # FITTED: lens runs, abaft to forward.

COMPANIONWAY_HALF_WIDTH = 0.36  # FITTED
COMPANIONWAY_FLOOR_Z = 0.98  # FITTED: threshold above the waterline, 0.18 above sole.
WASHBOARD_TOP_Z = 1.30  # FITTED: top of the teak washboards.
HATCH_SLIDE_Y = (-1.10, -0.30)  # FITTED: the sliding hatch's run on the coachroof.
HATCH_SLIDE_HALF_WIDTH = 0.44  # FITTED
HATCH_SLIDE_HEIGHT = 0.055  # FITTED

COCKPIT_FORE_Y = COACHROOF_AFT_Y
COCKPIT_AFT_Y = -4.00  # FITTED: leaves 0.4 m of lazarette deck behind the well.
SOLE_Z = 0.80  # SPEC: 2.6 m head height minus the 1.78 m skipper, rounded.
SEAT_Z = 1.20  # FITTED: bench tops, just under the side deck.
BENCH_WIDTH = 0.46  # FITTED
COAMING_HEIGHT = 0.25  # SPEC (brief): coaming above the deck at its inner edge.
COAMING_WIDTH = 0.08  # FITTED: top of the coaming.
COAMING_ROUND = 0.035  # FITTED: radius of the rounded top edges.
SLAT_WIDTH = 0.048  # FITTED: teak slat.
SLAT_GAP = 0.007  # FITTED: caulked seam between slats.

PEDESTAL_Y = -2.39  # FITTED: the pillar, 0.56 m forward of the helmsman's feet.
PEDESTAL_RADIUS = 0.055  # FITTED
WHEEL_CENTRE = (0.0, -2.62, 1.75)  # FITTED: hub centre, 0.95 m above the sole.
WHEEL_TILT_DEG = 15.0  # FITTED: the axle points aft and up, 15 degrees above level.
WHEEL_RIM_RADIUS = 0.42  # SPEC (brief): to the centre of the rim.
WHEEL_RIM_TUBE = 0.018  # FITTED
WHEEL_SPOKES = 8  # FITTED
WHEEL_HANDLE = 0.07  # FITTED: spokes poke through the rim by this much.

HATCH_Y = (2.25, 2.80)  # FITTED: forehatch, just forward of the coachroof's end.
HATCH_HALF_WIDTH = 0.30  # FITTED
HATCH_HEIGHT = 0.05  # FITTED

# ---------------------------------------------------------------------------
# Rig
# ---------------------------------------------------------------------------

MAST_Y = 0.60  # SPEC (brief): mast step, 0.6 m forward of amidships.
MAST_RAKE_DEG = 1.2  # FITTED: a degree or so aft.
MAST_SECTION = (0.165, 0.115)  # FITTED: fore-and-aft, athwartships, at the step.
MAST_TIP_SECTION = (0.085, 0.06)  # FITTED: ... at the masthead.
MAST_TAPER_FROM = 8.6  # FITTED: the section starts to taper this far up.
BOOM_Z = 2.86  # FITTED: gooseneck above the water, 1.2 m over the coachroof.
BOOM_LENGTH = 3.50  # FITTED: E, gooseneck to the end of the boom.
BOOM_RISE = 0.07  # FITTED: the boom end is higher than the gooseneck.
BOOM_SECTION = (0.085, 0.115)  # FITTED: width, depth.
BOOM_OUT_DEG = 15.0  # SPEC (brief): boom sheeted out to port, 12-18 degrees.
FORESTAY_HEIGHT = 11.3  # FITTED: fractional rig, forestay hound below the masthead.
STEMHEAD = (0.0, 4.55, 1.50)  # FITTED: forestay's lower end, on the stem.
SPREADER_Z = (5.0, 8.4)  # FITTED: lower and upper spreader roots.
CHAINPLATE_X = 1.40  # FITTED: cap shroud chainplate, abeam the mast.
CHAINPLATE_Y = 0.25  # FITTED
LIFELINE_HEIGHT = (0.32, 0.62)  # FITTED: two lifelines, above the deck.
STANCHION_SPACING = 1.15  # FITTED
ROPE_RADIUS = 0.007  # FITTED
WIRE_RADIUS = 0.0045  # FITTED

# Sails: set as if on a reach with the wind on the starboard beam, both sheeted out
# to port so the cloth is full toward port. The logo is a banner across each.
SAIL_DRAFT_MAIN = 0.105  # FITTED: camber depth as a fraction of the chord.
SAIL_DRAFT_JIB = 0.12  # FITTED
SAIL_DRAFT_POSITION = 0.42  # FITTED: draft sits this far aft of the luff.
SAIL_TWIST_DEG = 9.0  # FITTED: leech opens by this much at the head.
MAIN_ROACH = 0.55  # FITTED: leech roach beyond the straight head-to-clew line.
MAIN_HEAD_CHORD = 0.16  # FITTED
MAIN_BATTENS = (0.24, 0.43, 0.62, 0.80)  # FITTED: fractions of the luff height.
MAIN_LUFF_TOP = 11.75  # FITTED: head of the mainsail above the water.
JIB_TACK_Z = 1.80  # FITTED: tack height, on the forestay just above the furler drum.
JIB_HEAD_Z = 11.00  # FITTED: head height, on the forestay under the hound.
JIB_CLEW = (-0.80, 0.38, 2.15)  # FITTED: clew, sheeted out to port.
FLAG_LENGTH = 0.50  # FITTED: the Swedish flag at the stern, 16:10 as the standard.
FLAGSTAFF_X = 0.55  # FITTED: on the starboard quarter, clear of the backstay.
SAIL_PANEL = 0.55  # FITTED: width of a cloth panel, between seams.
SAIL_LOGO_WIDTH = 0.85  # SPEC (owner): main logo is 85% of the chord at its height.
SAIL_LOGO_CENTRE = 0.25  # SPEC (owner): main logo centre, 22-28% up the luff, low
# where the chord is widest; the verify gate is the same band, under 40%.
SAIL_LOGO_MARGIN = 0.10  # FITTED: jib logo keeps this clear of luff, leech and foot.
SAIL_LOGO_CENTRE_RANGE = (0.15, 0.50)  # FITTED: where up the jib the fit may look.
LOGO_ASPECT_TOLERANCE = 0.03  # SPEC (owner): decal aspect within 3% of the PNG's.
SAIL_LOGO_OFFSET = 0.008  # FITTED: decal stands this far off the cloth, clear of the
# battens (4 mm) and of the chord sag between cloth vertices (3 mm on the lo grid).
SAIL_LUFF_CLOSE = 0.02  # FITTED: the faces' gap closes to zero over this much chord.
SAIL_FACE_GAP = 0.003  # FITTED: each face stands this far off the mid-surface.
FLUTTER_POWER = 1.6  # FITTED: flutter weight grows toward the leech as u**1.6.

# ---------------------------------------------------------------------------
# Budgets and baking
# ---------------------------------------------------------------------------

TRIANGLE_BUDGET = 30000  # SPEC: yacht triangles, desktop.
TEXTURE_BUDGET = 1024  # SPEC: largest texture, desktop.
GLB_BUDGET_BYTES = int(1.2 * 1024 * 1024)  # SPEC: GLB total, desktop, with the skipper.
AO_RAYS = 32  # FITTED
AO_DISTANCE = 1.6  # FITTED: occluders further away than this do not shade a vertex.
AO_STRENGTH = 0.95  # FITTED

