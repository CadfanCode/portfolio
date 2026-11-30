"""
Texture painting for the skipper, done in position space.

The skipper has one material and one atlas. Every part of him -- skin, jacket,
trousers, boots, cap, beard, hair and eyes -- is a piece of the body mesh's UV
layout, because the garments are offset copies of the body's own faces and inherit
its UVs (the MPFB layout does not overlap). So the atlas can be painted by asking,
for every texel, *which part is here and where in space is it*: the mesh is
rasterised into UV space writing each texel's 3D rest position and its part id,
and the painters in this module are plain numpy functions of those positions. That
is what lets a painted eyebrow or a zip line be finer than the mesh that carries it:
the mesh interpolates positions, the painter decides colour per texel.

Nothing here is a binary asset: the atlas is generated at build time, like the
yacht's cloth tile in `textures.py`.
"""

import numpy as np

from skipper import character_params as C

# Part ids written to the mesh's `part` face attribute and the raster.
SKIN, HAND, JACKET, TROUSERS, BOOTS, CAP, BEARD, HAIR, EYE = range(9)


def srgb(hex_colour: str) -> np.ndarray:
    h = hex_colour.lstrip("#")
    return np.array([int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)])


def raster(triangles, size: int):
    """Position and part of every texel. `triangles`: (uv[3,2], pos[3,3], part)."""
    pos = np.zeros((size, size, 3), np.float64)
    part = np.full((size, size), -1, np.int32)
    for uv, p, pid in triangles:
        pts = uv * size
        x0, y0 = np.floor(pts.min(0)).astype(int)
        x1, y1 = np.ceil(pts.max(0)).astype(int)
        x0, y0 = max(x0, 0), max(y0, 0)
        x1, y1 = min(x1, size - 1), min(y1, size - 1)
        if x1 < x0 or y1 < y0:
            continue
        xs, ys = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
        a, b, c = pts
        d = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(d) < 1e-12:
            continue
        l1 = ((b[1] - c[1]) * (xs - c[0]) + (c[0] - b[0]) * (ys - c[1])) / d
        l2 = ((c[1] - a[1]) * (xs - c[0]) + (a[0] - c[0]) * (ys - c[1])) / d
        l3 = 1.0 - l1 - l2
        inside = (l1 >= -0.002) & (l2 >= -0.002) & (l3 >= -0.002)
        if not inside.any():
            continue
        p3 = (l1[..., None] * p[0] + l2[..., None] * p[1] + l3[..., None] * p[2])
        sl = (slice(y0, y1 + 1), slice(x0, x1 + 1))
        pos[sl][inside] = p3[inside]
        part[sl][inside] = pid
    return pos, part


def dilate(pos, part, rounds: int = 6):
    """Spread painted texels into their empty neighbours, so filtering never
    drags in the unpainted background at a seam."""
    for _ in range(rounds):
        empty = part < 0
        if not empty.any():
            break
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, -1), (1, -1),
                       (-1, 1)):
            src_part = np.roll(part, (dy, dx), (0, 1))
            src_pos = np.roll(pos, (dy, dx), (0, 1))
            take = empty & (src_part >= 0)
            part[take] = src_part[take]
            pos[take] = src_pos[take]
            empty = part < 0
    return pos, part


def _hash(ix, iy, iz):
    h = np.sin(ix * 127.1 + iy * 311.7 + iz * 74.7) * 43758.5453
    return h - np.floor(h)


def noise(p, freq: float, seed: float = 0.0):
    """Smooth value noise in [0, 1) at 3D positions `p` (..., 3)."""
    q = p * freq + seed
    i = np.floor(q)
    f = q - i
    f = f * f * (3 - 2 * f)
    out = 0.0
    for dx in (0, 1):
        for dy in (0, 1):
            for dz in (0, 1):
                w = ((f[..., 0] if dx else 1 - f[..., 0])
                     * (f[..., 1] if dy else 1 - f[..., 1])
                     * (f[..., 2] if dz else 1 - f[..., 2]))
                out = out + w * _hash(i[..., 0] + dx, i[..., 1] + dy, i[..., 2] + dz)
    return out


def smooth(x, lo, hi):
    t = np.clip((x - lo) / (hi - lo), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def folds(p, joints, scale: float = 1.0):
    """Cloth folds near each joint; positive on the crests. `joints`: (centre, axis,
    gain) with a unit axis along the limb. One function serves both the geometry
    (coarse, at `scale` 1) and the painted shading (finer, `scale` above 1)."""
    total = np.zeros(p.shape[:-1])
    wave = C.FOLD_WAVELENGTH / scale
    phase = 1.9 * noise(p, 9.0)
    for centre, axis, gain in joints:
        d = p - centre
        s = d @ axis
        radial = np.linalg.norm(d - s[..., None] * axis, axis=-1)
        reach = np.exp(-((s / C.FOLD_REACH) ** 2)) * (1 - smooth(radial, 0.08, 0.17))
        total = total + gain * reach * np.sin(2 * np.pi * s / wave + phase)
    return total


class Landmarks:
    """Where the face is, found on the mesh so the paint follows the man."""

    def __init__(self, eye_l, eye_r, nose, mouth_z, chin_z, head_y):
        self.head_y = head_y
        self.eye_l, self.eye_r = np.array(eye_l), np.array(eye_r)
        self.nose = np.array(nose)
        self.mouth_z = mouth_z
        self.chin_z = chin_z
        self.eye_z = 0.5 * (eye_l[2] + eye_r[2])


def beard_weight(p, lm: Landmarks):
    """How much beard there is at a point: 1 inside it, 0 outside, soft between.

    One function serves the geometry (which faces become a shell, and how thick) and
    the paint (where skin turns grey-white), so the beard's border is the same
    smooth curve in both and does not follow the mesh's ragged triangles."""
    x, y, z = p[..., 0], p[..., 1], p[..., 2]
    top = lm.eye_z - C.BEARD_TOP_BELOW_EYE
    w = smooth(top - z, -0.004, 0.012)
    w = w * (1 - smooth(np.abs(x), 0.080, 0.098))
    w = w * smooth(y, lm.head_y - 0.004, lm.head_y + 0.030)
    hole = np.exp(-((x / C.MOUTH_HALF_WIDTH) ** 4
                    + ((z - lm.mouth_z) / C.MOUTH_HALF_HEIGHT) ** 4))
    w = w * (1 - smooth(hole, 0.25, 0.6))
    return w * smooth(z, lm.chin_z - 0.075, lm.chin_z - 0.045)


def paint(pos, part, lm: Landmarks, joints, seed_noise: bool = True):
    """The atlas colour, sRGB, for every texel: (N, N, 3)."""
    n = pos.shape[0]
    out = np.zeros((n, n, 3))
    x, y, z = pos[..., 0], pos[..., 1], pos[..., 2]
    nz1 = noise(pos, 38.0)
    nz2 = noise(pos, 11.0, 5.0)
    nz3 = noise(pos, 130.0, 9.0)

    # ---- skin: ruddy, weathered, redder at cheeks and nose, lined around the eyes.
    base = srgb(C.SKIN)
    skin = np.broadcast_to(base, (n, n, 3)).copy()
    skin *= (0.93 + 0.12 * nz2)[..., None]
    skin[..., 1:] *= (0.94 + 0.10 * nz1)[..., None]
    ex = np.abs(x)
    eye_x = abs(lm.eye_l[0])
    cheek = np.exp(-(((ex - 0.050) / 0.030) ** 2 + ((z - (lm.eye_z - 0.040)) / 0.026) ** 2
                     + ((y - lm.nose[1]) / 0.07) ** 2 * 0.5))
    nose = np.exp(-(((x) / 0.016) ** 2 + ((z - (lm.nose[2] + 0.006)) / 0.016) ** 2
                    + ((y - lm.nose[1]) / 0.03) ** 2))
    red = np.clip(0.55 * cheek + 0.7 * nose, 0, 1)[..., None]
    skin = skin * (1 - red) + np.array([0.80, 0.34, 0.30]) * red
    # Forehead and temples a little paler, under the cap.
    skin *= (1 - 0.06 * smooth(z, lm.eye_z + 0.03, lm.eye_z + 0.09))[..., None]
    # Crow's feet and brow lines: dark thin strokes from the outer corners.
    for sgn, ey in ((-1, lm.eye_l), (1, lm.eye_r)):
        dx, dz = (x - ey[0]) * sgn * -1, z - ey[2]
        outward = np.abs(x) - eye_x
        for ang in (-0.40, 0.0, 0.30):
            line = np.abs(dz - ang * outward) < 0.0009
            line &= (outward > 0.018) & (outward < 0.034) & (np.abs(dz) < 0.03)
            skin = np.where(line[..., None], skin * 0.88, skin)
    brow_line = (np.abs(z - (lm.eye_z + 0.047)) < 0.0014) & (ex < 0.045)
    skin = np.where((brow_line & (y > lm.nose[1] - 0.10))[..., None], skin * 0.86, skin)
    # Lips and the smile: a dark red curve with its corners drawn up.
    mx = np.clip(ex / C.MOUTH_HALF_WIDTH, 0, 1.4)
    lip_z = lm.mouth_z + 0.007 * mx ** 2
    lip = np.exp(-(((z - lip_z) / 0.0042) ** 2)) * (ex < C.MOUTH_HALF_WIDTH * 1.25)
    lip *= (y > lm.nose[1] - 0.06)
    skin = skin * (1 - 0.8 * lip[..., None]) + np.array([0.55, 0.18, 0.18]) * (
        0.8 * lip[..., None])
    lower = np.exp(-(((z - (lm.mouth_z - 0.0095 + 0.004 * mx ** 2)) / 0.0075) ** 2))
    lower *= (ex < C.MOUTH_HALF_WIDTH * 0.8) * (y > lm.nose[1] - 0.06)
    skin = skin * (1 - 0.45 * lower[..., None]) + np.array([0.72, 0.36, 0.34]) * (
        0.45 * lower[..., None])
    # Neck: darker, creased with horizontal lines.
    neck = smooth(lm.chin_z + 0.02 - z, 0.0, 0.05)
    skin *= (1 - 0.12 * neck - 0.05 * neck * (np.sin(z * 400) > 0.8))[..., None]
    # Stubble shadow where a beard would have been shaved: slightly greyer.
    # Hands: weathered, knuckle shadow and veins.
    hand = skin.copy()
    hand *= (0.96 + 0.08 * nz1)[..., None]
    vein = np.abs(noise(pos, 60.0, 2.0) - 0.5) < 0.02
    hand = np.where(vein[..., None], hand * np.array([0.92, 0.94, 1.0]), hand)

    # ---- jacket: brand yellow, darkened in folds, zip, collar, cuffs, pockets.
    yellow = srgb(C.JACKET)
    fold_s = folds(pos, joints, 2.0)
    shade = 1.0 - 0.07 * np.clip(-fold_s, 0, 1)
    shade *= 0.96 + 0.05 * nz2
    jacket = yellow * np.clip(shade, 0, 1)[..., None]
    jacket = np.where((nz3 > 0.5)[..., None], jacket * 0.995, jacket)
    front = (y > lm.nose[1] - 0.18) & (z < lm.eye_z - 0.05)
    # Centre front zip: a dark line with a lighter flap beside it.
    zip_line = (np.abs(x) < 0.0045) & (z > 0.84) & (z < lm.chin_z + 0.02) & front
    flap = (np.abs(np.abs(x) - 0.020) < 0.0016) & (z > 0.84) & (z < lm.chin_z + 0.0) & front
    jacket = np.where(zip_line[..., None], np.array([0.20, 0.20, 0.22]), jacket)
    jacket = np.where(flap[..., None], jacket * 0.80, jacket)
    # Chest pockets: stitched flaps.
    for sgn in (-1, 1):
        px, pz = sgn * 0.115, 1.20
        edge = ((np.abs(x - px) < 0.055) & (np.abs(z - pz) < 0.001) & front)
        edge |= ((np.abs(x - px) < 0.0012 + 0.0) & (np.abs(z - pz) < 0.04) & front
                 & (np.abs(np.abs(x) - 0.115) > 0))
        jacket = np.where((edge & (y > 0.0))[..., None], jacket * 0.78, jacket)
    # Collar: navy lining along the top edge, a darker band below.
    collar = (z > C.COLLAR_FROM_Z + 0.012)
    jacket = np.where(collar[..., None], jacket * 0.90, jacket)
    rim = (z > C.COLLAR_TOP_Z - 0.010)
    jacket = np.where(rim[..., None], srgb(C.TROUSERS) * 1.4, jacket)
    # Hem: a drawcord band.
    hem = (z < C.HEM_Z + 0.030) & (z > C.HEM_Z - 0.01)
    jacket = np.where((hem & (np.abs(z - C.HEM_Z - 0.026) < 0.0013))[..., None],
                      jacket * 0.78, jacket)

    # ---- trousers and boots.
    navy = srgb(C.TROUSERS)
    tfold = folds(pos, joints, 2.0)
    trousers = navy * (1.0 + 0.22 * np.clip(tfold, -1, 1)
                       + 0.2 * (nz2 - 0.5))[..., None]
    trousers = np.clip(trousers, 0, 1)
    boots = srgb(C.BOOTS) * (0.85 + 0.35 * nz1)[..., None]
    sole = z < (C.SOLE + 0.012)
    boots = np.where(sole[..., None], srgb(C.SOLE_COLOUR) * (0.55 + 0.1 * nz1)[..., None],
                     boots)
    boots = np.where((np.abs(z - (C.SOLE + 0.016)) < 0.003)[..., None],
                     srgb(C.BOOTS) * 0.6, boots)

    # ---- cap: brand navy, a fine twill, a darker crown seam and a lighter brim top.
    cap = srgb(C.CAP) * (0.94 + 0.10 * np.sin((x + z) * 900) * 0.5 + 0.04 * nz1)[..., None]
    cap = np.clip(cap, 0, 1)

    # ---- beard and hair: grey-white strands, yellowed by the pipe near the mouth.
    white = srgb(C.BEARD)
    strand = 0.95 + 0.05 * np.sin(z * 260 + 7.0 * nz1) * np.sin(x * 120 + 3.0 * nz2)
    beard = white * (strand * (0.92 + 0.12 * nz2))[..., None]
    mouth_d = np.exp(-(((z - lm.mouth_z) / 0.04) ** 2 + (x / 0.05) ** 2))
    beard = beard * (1 - 0.18 * mouth_d)[..., None] * np.array([1.0, 0.97, 0.88])
    beard = beard * (1 - 0.14 * smooth(lm.mouth_z - z, 0.0, 0.07))[..., None]
    hair = white * (0.82 + 0.10 * nz1 + 0.06 * np.sin(z * 300 + 4 * nz2))[..., None]

    # ---- eyes: concentric by polar angle, which the eye's UVs carry in v.
    polar = pos[..., 1]  # eye UVs stash the polar fraction in the position's y.
    iris = np.array([0.30, 0.45, 0.55])
    eye = np.where((polar < 0.30)[..., None], np.array([0.02, 0.02, 0.03]),
                   np.where((polar < 0.52)[..., None], iris * (0.8 + 0.4 * nz1[..., None]),
                            np.array([0.93, 0.92, 0.89])))
    eye = np.where(((polar >= 0.52) & (polar < 0.58))[..., None],
                   np.array([0.12, 0.17, 0.2]), eye)

    # The beard's border is painted by the weight, not by which triangle a texel is
    # in: skin beside the beard turns grey where the weight says so, and the beard's
    # own border fades to skin, so the edge is a smooth curve.
    bw = smooth(beard_weight(pos, lm), 0.42, 0.80)[..., None]
    skin = skin * (1 - bw) + beard * bw
    beard = beard * bw + np.where((part == BEARD)[..., None], skin, beard) * (1 - bw)
    out = np.where((part == SKIN)[..., None], skin, out)
    out = np.where((part == HAND)[..., None], hand, out)
    out = np.where((part == JACKET)[..., None], jacket, out)
    out = np.where((part == TROUSERS)[..., None], trousers, out)
    out = np.where((part == BOOTS)[..., None], boots, out)
    out = np.where((part == CAP)[..., None], cap, out)
    out = np.where((part == BEARD)[..., None], beard, out)
    out = np.where((part == HAIR)[..., None], hair, out)
    out = np.where((part == EYE)[..., None], eye, out)
    return np.clip(out, 0.0, 1.0)
