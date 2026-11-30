"""
Every dimension of the SkepparKlar yacht, each with where it came from.

The portfolio's Maxi 77 is a measured, class-ruled boat and `params.py` is
written to that standard. This yacht is not a class boat: it is a modern ~31 ft
wheel-steered cruiser that sails across the archipelago behind the visitor, seen
broadside from about fourteen metres. So the numbers here come from two places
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

LOA = 9.5  # SPEC: length overall, stem head to transom.
BEAM = 3.1  # SPEC: maximum beam, at the sheer.
MAST_TOP = 12.2  # SPEC: masthead above the waterline (rig, next task).
HELM_Y = -2.95  # SPEC: wheel pedestal, 2.95 m aft of amidships.

BOW_Y = LOA / 2
STERN_Y = -LOA / 2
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

# Freeboard along the length: a gentle modern sheer, low and almost straight amidships
# with a lift to the bow. FITTED: the midship value is set by the logo, which is
# 0.84 m tall and has to sit under the sheer line with a hand's breadth to spare.
SHEER = Curve(
    [
        (-4.75, 1.25),
        (-3.0, 1.22),
        (-1.0, 1.19),
        (0.8, 1.21),
        (2.5, 1.30),
        (3.9, 1.45),
        (4.75, 1.58),
    ]
)

# Half-beam at the sheer. FITTED: widest just aft of amidships, a wide stern and
# a fine bow, as on any boat drawn after 2000.
HALF_BEAM = Curve(
    [
        (-4.75, 1.04),
        (-3.6, 1.36),
        (-1.8, 1.54),
        (-0.6, HALF_BEAM_MAX),
        (1.0, 1.46),
        (2.4, 1.12),
        (3.5, 0.66),
        (4.3, 0.28),
        (4.75, 0.0),
    ]
)

# Centreline of the hull bottom: transom lift, rocker, then the stem rising to meet
# the sheer. FITTED: the stem cuts the waterline at about y = 4.15, a rake of 0.6 m
# over the freeboard, which reads as a modern near-plumb bow.
PROFILE = Curve(
    [
        (-4.75, -0.12),
        (-3.6, -0.34),
        (-1.4, -0.58),
        (1.2, -0.52),
        (3.0, -0.30),
        (4.05, 0.00),
        (4.50, 0.58),
        (4.75, 1.58),
    ]
)

# Section shape, as in the Maxi's hull: x = half_beam * (1 - u**fullness)**(1/tuck).
SECTION_FULLNESS = Curve([(-4.75, 3.6), (-1.0, 3.8), (2.0, 3.0), (4.75, 2.2)])  # FITTED
SECTION_TUCK = Curve([(-4.75, 1.5), (-1.0, 1.25), (2.0, 1.0), (4.75, 0.9)])  # FITTED
TRANSOM_RAKE = 0.30  # FITTED: the transom's foot sits this far forward of its top edge.
FLARE = 0.045  # FITTED: topsides lean outward by this fraction of the half-beam.

# ---------------------------------------------------------------------------
# Livery
# ---------------------------------------------------------------------------

STRIPE_LOW = -0.04  # FITTED: blue boot stripe, below the waterline so waves keep it.
STRIPE_HIGH = 0.13  # FITTED: ... and 130 mm above it.
SHEER_LINE = 0.075  # FITTED: yellow sheer line depth below the deck edge.

PALETTE = {  # SPEC: the four brand colours, plus FITTED neutrals for the rest.
    "yellow": "#F5C21E",
    "blue": "#0B4C76",
    "navy": "#0B1B2B",
    "white": "#FFFFFF",
    "deck": "#ECEEEE",  # FITTED: gelcoat a shade off the hull white so planes read.
    "teak": "#A9794B",  # FITTED: teak cockpit sole and seats.
    "glass": "#0C1822",  # FITTED: smoked window acrylic.
    "steel": "#C4CACE",  # FITTED: brushed stainless.
    "antifoul": "#E4E7E9",  # FITTED: below the stripe, mostly under the sea.
}

# ---------------------------------------------------------------------------
# Deck, coachroof, cockpit
# ---------------------------------------------------------------------------

DECK_CROWN = 0.09  # FITTED: camber of the deck, centreline above the sheer.
SIDE_DECK = 0.33  # FITTED: walkway between the sheer and the coachroof or coaming.
TOERAIL_WIDTH = 0.035  # FITTED
TOERAIL_HEIGHT = 0.05  # FITTED

COACHROOF_AFT_Y = -1.05  # FITTED: companionway face; also the cockpit's forward wall.
COACHROOF_FORE_Y = 2.45  # FITTED: nose of the coachroof.
COACHROOF_HEIGHT = 0.72  # FITTED: roof above the deck, headroom for a 31 ft cruiser.
COACHROOF_SHOULDER = 0.22  # FITTED: sidewall tumblehome, per side.
COACHROOF_ROOF_CROWN = 0.05  # FITTED
COACHROOF_SLOPE_Y = 1.85  # FITTED: where the roof starts to drop to the windscreen.
COACHROOF_NOSE_HEIGHT = 0.20  # FITTED: roof above deck at the very nose.
WINDOW_Z = (0.22, 0.55)  # FITTED: window band above the deck edge.
WINDOW_RUNS = [(-0.78, -0.18), (0.0, 0.66), (0.84, 1.50), (1.68, 2.18)]  # FITTED
COMPANIONWAY_HALF_WIDTH = 0.34  # FITTED
COMPANIONWAY_Z = (0.80, 1.78)  # FITTED: opening, from above the sole to under the roof.

COCKPIT_FORE_Y = COACHROOF_AFT_Y
COCKPIT_AFT_Y = -4.15  # FITTED: leaves 0.6 m of lazarette deck behind the well.
SOLE_Z = 0.55  # SPEC: "high cockpit sole", at least 0.35 m above the waterline.
BENCH_HEIGHT = 0.43  # FITTED: seat above the sole.
BENCH_WIDTH = 0.46  # FITTED
COAMING_HEIGHT = 0.19  # FITTED: coaming above the deck at its inner edge.
COAMING_WIDTH = 0.07  # FITTED
LID_Z = 1.40  # FITTED: mask_lid height, coaming top at the middle of the well.

PEDESTAL_RADIUS = 0.085  # FITTED
PEDESTAL_HEIGHT = 0.98  # FITTED: sole to binnacle top; wheel hub about 1.0 m up.

HATCH_Y = (2.6, 3.1)  # FITTED: forehatch, forward of the coachroof nose.
HATCH_HALF_WIDTH = 0.27  # FITTED
HATCH_HEIGHT = 0.06  # FITTED

# ---------------------------------------------------------------------------
# Budgets and baking
# ---------------------------------------------------------------------------

TRIANGLE_BUDGET = 30000  # SPEC: yacht triangles, desktop.
TEXTURE_BUDGET = 1024  # SPEC: largest texture, desktop.
GLB_BUDGET_BYTES = int(1.2 * 1024 * 1024)  # SPEC: GLB total, desktop.
AO_RAYS = 32  # FITTED
AO_DISTANCE = 1.6  # FITTED: occluders further away than this do not shade a vertex.
AO_STRENGTH = 0.95  # FITTED
