"""
Generated textures for the yacht: the sail cloth tile.

Nothing here is a binary asset. The only image the yacht ships besides the logo is
the cloth, and it is made in numpy at build time like every texture in the Maxi
pipeline (`blender/textures.py`, whose woven-cloth idea this borrows without
importing it, so the two boats stay independent). One square tile carries a plain
weave and the seam between two panels along its top and bottom edges, with the
stitch lines either side of the seam; the sail's UVs are laid out in metres so one
tile is a panel wide in the cloth's own proportion, and the panels run in rows up
the sail, which is how a cross-cut mainsail and a furling genoa are both made.

The tile is nearly white. At fourteen metres the weave is below a pixel; what the
eye reads is the seam rows and the faint banding that tells it this is a sail and
not a painted sheet, and that is why the contrast is low and the seams are not.
"""

import numpy as np


def sail_cloth(px: int) -> np.ndarray:
    """RGBA float32 tile, `px` square, origin at the bottom left (Blender's)."""
    y, x = np.mgrid[0:px, 0:px].astype(np.float64) / px

    threads = max(16, px // 10)
    warp = 0.5 + 0.5 * np.cos(2 * np.pi * x * threads)
    weft = 0.5 + 0.5 * np.cos(2 * np.pi * y * threads)
    checker = (np.floor(x * threads) + np.floor(y * threads)) % 2
    weave = np.where(checker == 0, warp, weft)

    value = 0.955 - 0.045 * weave
    # A panel is a touch fuller at its middle than at the seam, and a touch
    # warmer: the light catches the crown of each panel.
    value += 0.02 * (1.0 - (2 * y - 1) ** 2)

    # The seam: a seam allowance either side of the tile edge, with a dashed line
    # of stitching just inside each.
    edge = np.minimum(y, 1.0 - y)
    seam = np.clip(1.0 - edge / 0.010, 0.0, 1.0)
    value -= 0.12 * seam
    stitch_row = np.exp(-(((edge - 0.026) / 0.004) ** 2))
    dashes = (np.floor(x * 40) % 2 == 0).astype(np.float64)
    value -= 0.10 * stitch_row * dashes

    v = np.clip(value, 0.0, 1.0)
    rgba = np.stack([v, v, v * 0.985, np.ones_like(v)], axis=-1)
    return rgba.astype(np.float32)
