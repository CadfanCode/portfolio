"""
Texture painting for the skipper, done in position space.

The skipper has one material and one atlas. Every part of him -- skin, jacket,
trousers, boots, cap, beard and hair -- is a piece of the body mesh's UV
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
SKIN, HAND, JACKET, TROUSERS, BOOTS, CAP, BEARD, HAIR = range(8)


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
    gain) with a unit axis along the limb. One function serves both the geometry and
    the painted shading, at the same `scale`, so the shading sits on the crests it
    belongs to. The wavelength is long and the phase wanders with position, so a
    sleeve gets a crease or two at the elbow rather than a ring every few centimetres."""
    total = np.zeros(p.shape[:-1])
    wave = C.FOLD_WAVELENGTH / scale
    phase = 3.2 * noise(p, 6.0)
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

    def cap_edge(self, p):
        """Height of the cap's lower edge: low at the nape, high on the brow, never below
        the tops of the ears. The geometry cuts along this line and the paint puts the
        band and the badge relative to it, so they follow the cap's own tilt."""
        y = p[..., 1]
        start = self.head_y - 0.09
        t = np.clip((y - start) / max(self.nose[1] - start, 1e-6), 0.0, 1.0)
        line = self.eye_z + C.CAP_BACK_ABOVE_EYE + (
            C.CAP_FRONT_ABOVE_EYE - C.CAP_BACK_ABOVE_EYE) * t ** 1.3
        return np.minimum(line, self.eye_z + C.CAP_SIDE_ABOVE_EYE
                          + 0.02 * (t > 0.7))


def beard_weight(p, lm: Landmarks):
    """How much beard there is at a point: 1 inside it, 0 outside, soft between.

    One function serves the geometry (which faces become a shell, and how thick) and
    the paint (where skin turns grey-white), so the beard's border is the same curve
    in both. The border is made irregular, by value noise acting only where the weight
    is neither 0 nor 1, so it wanders like grown hair and not like a stencil."""
    x, y, z = p[..., 0], p[..., 1], p[..., 2]
    top = lm.eye_z - C.BEARD_TOP_BELOW_EYE
    w = smooth(top - z, -0.004, 0.012)
    w = w * (1 - smooth(np.abs(x), 0.080, 0.098))
    w = w * smooth(y, lm.head_y - 0.004, lm.head_y + 0.030)
    hole = np.exp(-((x / C.MOUTH_HALF_WIDTH) ** 4
                    + ((z - lm.mouth_z) / C.MOUTH_HALF_HEIGHT) ** 4))
    w = w * (1 - smooth(hole, 0.25, 0.6))
    w = w * smooth(z, lm.chin_z - 0.075, lm.chin_z - 0.045)
    ragged = noise(p, 52.0, 3.0) - 0.5
    return np.clip(w + 1.1 * ragged * 4.0 * w * (1.0 - w), 0.0, 1.0)


def disc(d):
    """1 inside a normalised distance of 1, with a half-pixel soft edge."""
    return 1.0 - smooth(d, 0.92, 1.05)


def paint_face(skin, pos, lm: Landmarks, nz1, nz2):
    """Eyes, brows, nose, mouth and the shadow of the cap, over the bare skin colour."""
    x, y, z = pos[..., 0], pos[..., 1], pos[..., 2]
    ex = np.abs(x)
    ez = lm.eye_z
    eye_x = abs(lm.eye_l[0])
    face = ((y > lm.nose[1] - 0.075) & (z > lm.chin_z - 0.04) & (ex < 0.12)
            & (z < lm.cap_edge(pos) + 0.002))
    f = face[..., None]

    def put(colour, amount):
        nonlocal skin
        a = (amount * face)[..., None]
        skin = skin * (1 - a) + np.asarray(colour) * a

    def shade(amount):
        nonlocal skin
        skin = skin * (1 - (amount * face)[..., None])

    # Ruddy cheeks and nose over the tan: the brief's weathered face.
    cheek = np.exp(-(((ex - 0.052) / 0.032) ** 2 + ((z - (ez - 0.036)) / 0.028) ** 2
                     + ((y - lm.nose[1]) / 0.07) ** 2 * 0.5))
    nose = np.exp(-((x / 0.017) ** 2 + ((z - (lm.nose[2] + 0.004)) / 0.021) ** 2
                    + ((y - lm.nose[1]) / 0.035) ** 2))
    put((0.86, 0.50, 0.42), np.clip(0.42 * cheek + 0.75 * nose, 0, 1))
    # Nose: shadow down its flanks and under the tip, two nostrils, a lit tip.
    nz = lm.nose[2]
    flank = np.exp(-(((ex - 0.0175) / 0.0045) ** 2)) * smooth(z, nz - 0.005, nz + 0.012) \
        * (1 - smooth(z, ez - 0.002, ez + 0.012))
    shade(0.16 * flank)
    under = np.exp(-(((z - (nz - 0.012)) / 0.006) ** 2 + (x / 0.016) ** 2)) \
        * (y > lm.nose[1] - 0.03)
    shade(0.22 * under)
    for sgn in (-1, 1):
        put((0.30, 0.14, 0.12), 0.8 * disc(np.hypot((x - sgn * 0.0085) / 0.0042,
                                                    (z - (nz - 0.0115)) / 0.0028)))
    put((0.97, 0.78, 0.68), 0.35 * disc(np.hypot(x / 0.006, (z - (nz + 0.0)) / 0.0075)))

    # Forehead a little paler and the cap's shadow along its edge.
    edge = lm.cap_edge(pos)
    shade(0.05 * smooth(z, ez + 0.03, ez + 0.09))
    shade(0.30 * (1 - smooth(edge - z, 0.0, 0.016)))

    # Eyes: an almond of white with the outer corner a little lower, an iris with a
    # dark ring and a pupil, the upper lid heavier than the lower, a crease above.
    A, B = C.EYE_HALF_WIDTH, C.EYE_HALF_HEIGHT
    for _ in (0,):
        u = ex - eye_x
        dz = z - ez + 0.10 * u
        ell = (u / A) ** 2 + (dz / np.where(dz > 0, B, 0.72 * B)) ** 2
        inside = ell < 1.0
        crease = np.exp(-(((dz - (B + 0.0048)) / 0.0026) ** 2)) * (np.abs(u) < A * 1.1)
        shade(0.20 * crease)
        bags = np.exp(-(((dz + B + 0.006) / 0.0035) ** 2 + (u / 0.02) ** 2))
        shade(0.07 * bags)
        lid = smooth(ell, 0.78, 1.0) * (1 - smooth(ell, 1.12, 1.55))
        upper = smooth(dz, -0.35 * B, 0.1 * B)
        put((0.20, 0.12, 0.10), lid * upper * 0.9)
        put((0.62, 0.40, 0.34), lid * (1 - upper) * 0.55)
        sclera = np.array([0.95, 0.93, 0.89])
        white = sclera * (1 - 0.20 * smooth(ell, 0.35, 1.0)[..., None]
                          - 0.18 * smooth(dz, 0.0, B)[..., None])
        put_a = inside & face
        skin = np.where(put_a[..., None], white, skin)
        r = np.hypot(u, dz - 0.0004)
        iris_d = r / C.IRIS_RADIUS
        iris_col = np.array([0.30, 0.47, 0.58]) * (0.75 + 0.5 * nz1[..., None])
        iris_col = iris_col * (1 - 0.35 * smooth(dz, 0.0, B)[..., None])
        ring = smooth(iris_d, 0.72, 1.0)[..., None]
        iris_col = iris_col * (1 - 0.65 * ring)
        irisk = put_a & (iris_d < 1.0) & (ell < 0.98)
        skin = np.where(irisk[..., None], iris_col, skin)
        pupil = put_a & (r < C.PUPIL_RADIUS) & irisk
        skin = np.where(pupil[..., None], np.array([0.03, 0.03, 0.04]), skin)
        spark = put_a & (np.hypot(u + 0.0028, dz - 0.0030) < 0.0013) & (ell < 0.95)
        skin = np.where(spark[..., None], np.array([1.0, 1.0, 1.0]), skin)

    # Eyebrows: bushy, grey, thick at the nose and thinning outward, with an arch.
    s_out = ex - eye_x
    arch = 0.0065 * (1 - ((s_out - 0.004) / 0.036) ** 2) - 0.013 * smooth(s_out, 0.012,
                                                                          0.046)
    zb = ez + C.BROW_ABOVE_EYE + arch
    half = C.BROW_HALF_THICK * (1.15 - 0.65 * smooth(s_out, -0.012, 0.042))
    hair = noise(pos * np.array([1.0, 1.0, 3.2]), 75.0, 6.0) - 0.5
    d = np.abs(z - zb) / half + 0.55 * hair
    length = smooth(ex, 0.004, 0.012) * (1 - smooth(s_out, 0.030, 0.048 + 0.01 * hair))
    brow = (1 - smooth(d, 0.62, 1.05)) * length
    brow_col = np.array([0.68, 0.66, 0.62]) * (0.72 + 0.45 * (hair + 0.5))[..., None]
    a = (brow * face)[..., None]
    skin = skin * (1 - a) + brow_col * a
    # A bony shadow between brow and lid.
    shade(0.07 * np.exp(-(((z - (ez + 0.0135)) / 0.006) ** 2)) * (ex > 0.01))
    # Crow's feet: three faint strokes from each outer corner, and forehead lines.
    outward = np.abs(x) - eye_x
    for ang in (-0.40, 0.0, 0.30):
        line = np.abs((z - ez) - ang * outward) < 0.0007
        line &= (outward > A + 0.003) & (outward < 0.040)
        shade(0.10 * line)
    for k in (0.034, 0.047):
        shade(0.045 * (np.abs(z - (ez + k) - 0.003 * np.sin(x * 90)) < 0.0007)
              * (ex < 0.06))

    # Mouth: open and cheerful, corners drawn up, a dark gap with a strip of teeth.
    mx = ex / 0.026
    zc = lm.mouth_z + 0.0062 * np.clip(mx, 0, 1.3) ** 2
    zones = (y > lm.nose[1] - 0.07)
    gap_h = 0.0034 * np.sqrt(np.clip(1 - np.clip(mx / 0.95, 0, 1.2) ** 2, 0, 1))
    gap = (np.abs(z - (zc - 0.0028)) < gap_h) & zones & (mx < 0.95)
    put((0.62, 0.36, 0.33), 0.6 * (np.abs(z - (zc - 0.0028)) < gap_h + 0.0014) * zones
        * (mx < 1.1))
    lower_lip = np.exp(-(((z - (zc - 0.0105)) / 0.0042) ** 2)) * (mx < 0.85) * zones
    put((0.78, 0.50, 0.46), 0.45 * lower_lip)
    g = (gap & face)[..., None]
    mouth = np.array([0.22, 0.07, 0.08])
    teeth = (gap & (z > zc - 0.0012) & (ex < 0.014))[..., None]
    skin = np.where(g, np.where(teeth, np.array([0.93, 0.90, 0.84]), mouth), skin)
    # Smile lines from the nose's wings to the mouth's corners.
    sl = np.abs(ex - (0.020 + 0.012 * smooth(ez - 0.02 - z, 0.0, 0.05))) < 0.0012
    sl &= (z < lm.nose[2] - 0.005) & (z > lm.mouth_z - 0.002)
    shade(0.10 * sl)
    return skin


def paint(pos, part, lm: Landmarks, joints, seed_noise: bool = True):
    """The atlas colour, sRGB, for every texel: (N, N, 3)."""
    n = pos.shape[0]
    out = np.zeros((n, n, 3))
    x, y, z = pos[..., 0], pos[..., 1], pos[..., 2]
    nz1 = noise(pos, 38.0)
    nz2 = noise(pos, 11.0, 5.0)
    nz3 = noise(pos, 130.0, 9.0)

    # ---- skin: light tan, weathered; hands from the same, before the face is drawn.
    skin = np.broadcast_to(srgb(C.SKIN), (n, n, 3)).copy()
    skin *= (0.95 + 0.10 * nz2)[..., None]
    skin[..., 1:] *= (0.96 + 0.08 * nz1)[..., None]
    hand = skin.copy()
    hand *= (0.96 + 0.08 * nz1)[..., None]
    hand = hand * np.array([1.0, 0.93, 0.88])
    vein = np.abs(noise(pos, 60.0, 2.0) - 0.5) < 0.02
    hand = np.where(vein[..., None], hand * np.array([0.92, 0.94, 1.0]), hand)
    skin = paint_face(skin, pos, lm, nz1, nz2)
    # Neck: darker, creased with horizontal lines.
    neck = smooth(lm.chin_z + 0.02 - z, 0.0, 0.05)
    skin = skin * (1 - 0.12 * neck - 0.05 * neck * (np.sin(z * 400) > 0.8))[..., None]

    # ---- jacket: brand yellow, soft shading in the folds, zip, collar, pockets.
    yellow = srgb(C.JACKET)
    fold_s = folds(pos, joints)
    shade_j = 1.0 - C.FOLD_SHADE * np.clip(-fold_s, 0, 1)
    shade_j *= 0.97 + 0.04 * nz2
    jacket = yellow * np.clip(shade_j, 0, 1)[..., None]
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
    tfold = folds(pos, joints)
    trousers = navy * (1.0 + 0.10 * np.clip(tfold, -1, 1) + 0.2 * (nz2 - 0.5))[..., None]
    trousers = np.clip(trousers, 0, 1)
    boots = srgb(C.BOOTS) * (0.85 + 0.35 * nz1)[..., None]
    sole = z < (C.SOLE + 0.012)
    boots = np.where(sole[..., None], srgb(C.SOLE_COLOUR) * (0.55 + 0.1 * nz1)[..., None],
                     boots)
    boots = np.where((np.abs(z - (C.SOLE + 0.016)) < 0.003)[..., None],
                     srgb(C.BOOTS) * 0.6, boots)

    # ---- cap: brand navy twill, a darker band at its edge with a stitched line above
    # it, and a small flag-yellow badge on the front. No lettering.
    cap = srgb(C.CAP) * (0.95 + 0.05 * np.sin((x + z) * 900) + 0.04 * nz1)[..., None]
    edge = lm.cap_edge(pos)
    band = (z < edge + C.CAP_BAND)[..., None]
    cap = np.where(band, cap * 0.68, cap)
    stitch = (np.abs(z - (edge + C.CAP_BAND)) < 0.0008) & (np.sin(x * 700 + y * 700) > -0.2)
    cap = np.where(stitch[..., None], srgb(C.CAP) * 1.35, cap)
    r = np.hypot(x, z - (edge + C.BADGE_ABOVE_EDGE)) / C.BADGE_RADIUS
    on_front = y > lm.nose[1] - 0.09
    cap = np.where(((r < 1.0) & on_front)[..., None], srgb(C.BADGE), cap)
    cap = np.where(((np.abs(r - 1.12) < 0.12) & on_front)[..., None], srgb(C.CAP) * 0.5,
                   cap)
    cap = np.clip(cap, 0, 1)

    # ---- beard and hair: streaked grey and white, yellowed by the pipe near the mouth.
    white = srgb(C.BEARD)
    streak = noise(pos * np.array([3.0, 3.0, 0.38]), 110.0, 4.0)
    broad = noise(pos * np.array([1.0, 1.0, 0.5]), 22.0, 8.0)
    lum = 0.80 + 0.24 * smooth(streak, 0.25, 0.75) + 0.14 * (broad - 0.5)
    beard = white * np.clip(lum, 0, 1.08)[..., None]
    mouth_d = np.exp(-(((z - lm.mouth_z) / 0.04) ** 2 + (x / 0.05) ** 2))
    beard = beard * (1 - 0.18 * mouth_d)[..., None] * np.array([1.0, 0.97, 0.88])
    beard = beard * (1 - 0.18 * smooth(lm.mouth_z - z, 0.0, 0.07))[..., None]
    # Moustache: a lighter, horizontally combed bar, with a shadow beneath it.
    ex = np.abs(x)
    must = (ex < 0.042) & (z > lm.mouth_z + 0.006) & (z < lm.mouth_z + 0.034) \
        & (y > lm.nose[1] - 0.05)
    comb = noise(pos * np.array([1.0, 1.0, 4.0]), 90.0, 2.0)
    must_col = np.array([0.95, 0.93, 0.88]) * (0.80 + 0.28 * comb)[..., None]
    beard = np.where(must[..., None], must_col, beard)
    under = np.exp(-(((z - (lm.mouth_z + 0.005)) / 0.0035) ** 2)) * (ex < 0.036)
    beard = beard * (1 - 0.35 * under)[..., None]
    hair = white * (0.62 + 0.30 * smooth(streak, 0.2, 0.8) + 0.08 * nz1)[..., None]

    # The beard's border is painted by the weight, not by which triangle a texel is
    # in, and dithered with fine noise so it frays instead of being a clean line.
    bw = smooth(beard_weight(pos, lm) + 0.28 * (nz3 - 0.5), 0.38, 0.66)[..., None]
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
    return np.clip(out, 0.0, 1.0)
