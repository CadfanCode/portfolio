"""
Level of detail: one set of builders, two sets of resolution.

The yacht ships twice. `yacht-hi.glb` is for desktop and `yacht-lo.glb` for
phones, and the two have to agree on shape to the centimetre or the boat would
visibly change size when a device is swapped. So there is no second model and no
decimation pass: every builder asks this module how finely to cut its curves,
and the same dimensions in `yacht_params.py` get skinned densely for one and
coarsely for the other. A decimator would round the sheer line and eat the
boot stripe; a coarser loft of the same curves does neither.

The numbers are `FITTED` against the budgets in `yacht_params.py` (30k and 9k
triangles, 1024 and 512 px textures). The active level is module state, set by
`select` before a build, because threading a parameter through every builder
for something that is constant for the whole build would be noise.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Detail:
    name: str
    station_step: float  # FITTED: multiplies the hull station spacing.
    row_step: float  # FITTED: multiplies deck and coachroof row spacing.
    slats: bool  # FITTED: teak slat seams cut into benches and sole.
    sides: int  # FITTED: sides of a round tube (rails, wires, spars).
    wheel_segments: int  # FITTED: segments round the wheel rim.
    fine_fittings: bool  # FITTED: winches, cleats, blocks, lifeline stanchions.
    sail_cols: int  # FITTED: sail grid, luff to leech.
    sail_rows: int  # FITTED: sail grid, foot to head.
    battens: bool  # FITTED
    ao_rays: int  # FITTED
    logo_px: int  # SPEC: logo texture width, 1024 desktop and 512 mobile.
    cloth_px: int  # FITTED: sail cloth tile.
    glb_budget: int  # SPEC share: bytes this file may take (see yacht_params).
    triangle_budget: int  # SPEC: 30k desktop, 9k mobile.
    draw_budget: int  # SPEC share: yacht draw calls, 9 desktop and 6 mobile.


HI = Detail("hi", 1.0, 1.0, True, 8, 40, True, 22, 40, True, 32, 1024, 512,
            600 * 1024, 30000, 9)
LO = Detail("lo", 2.0, 2.0, False, 4, 20, False, 10, 18, False, 8, 512, 256,
            220 * 1024, 9000, 6)

_current = HI


def select(detail: Detail) -> None:
    global _current
    _current = detail


def current() -> Detail:
    return _current
