#!/usr/bin/env python3
"""Render the launcher icon (source of truth for icons/*/wattfish.png).

Follows the Sailfish OS app icon story (https://sailfishos.org/design/icons/):
- base shape from the Sailfish set: circle quadrants combined with one
  square quadrant (here: top right square, the other three corners round)
- the base shape fills the canvas edge to edge, only a 0.3 px gap per side
  at 86 px (85.4 px shape), no drop shadow
- diagonal colour gradient, flat metaphor kept inside an inset copy of the
  base shape
No manufacturer logo is used. Requires Pillow:  python3 tools/make_icons.py
"""

import pathlib

from PIL import Image, ImageChops, ImageDraw

ROOT = pathlib.Path(__file__).resolve().parents[1]
SIZES = (86, 108, 128, 172)
N = 1032                          # master size (12 x 86), downsampled for anti-aliasing
GAP = N * 0.3 / 86                # 0.3 px at 86 px
SQUARE_RADIUS = 0.035             # small rounding of the square corner (fraction of size)
INSET = 0.13                      # metaphor guide inset (fraction of size)

# corner order: top-left, top-right, bottom-right, bottom-left; True = round
CORNERS = (True, False, True, True)

TOP_RIGHT = (52, 196, 214)        # gradient: light teal top right ...
BOTTOM_LEFT = (22, 92, 168)       # ... to blue bottom left
CAR = (244, 248, 250)
CAR_SHADE = (214, 226, 234)
TYRE = (34, 45, 58)
HUB = (186, 200, 210)
BOLT = (255, 205, 64)


def base_shape(size: int, box: tuple[float, float, float, float]) -> Image.Image:
    """Sailfish base shape mask inside ``box``.

    Args:
        size: Width and height of the mask in pixels.
        box: Left, top, right and bottom edge of the shape in pixels.

    Returns:
        Greyscale mask, 255 inside the shape.
    """
    x0, y0, x1, y1 = box
    w = x1 - x0
    round_mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(round_mask).ellipse(box, fill=255)
    square_mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(square_mask).rounded_rectangle(box, radius=w * SQUARE_RADIUS, fill=255)
    cx, cy = round((x0 + x1) / 2), round((y0 + y1) / 2)
    quadrants = [(0, 0, cx, cy), (cx, 0, size, cy), (cx, cy, size, size), (0, cy, cx, size)]
    mask = Image.new("L", (size, size), 0)
    for is_round, quad in zip(CORNERS, quadrants):
        src = round_mask if is_round else square_mask
        mask.paste(src.crop(quad), quad[:2])
    return mask


def gradient(size: int) -> Image.Image:
    """Draw the background from ``TOP_RIGHT`` to ``BOTTOM_LEFT``.

    Args:
        size: Width and height in pixels.

    Returns:
        RGB image.
    """
    img = Image.new("RGB", (size, size))
    px = img.load()
    for y in range(size):
        for x in range(size):
            t = ((size - x) + y) / (2 * size)   # 0 = top right, 1 = bottom left
            px[x, y] = tuple(round(a + (b - a) * t) for a, b in zip(TOP_RIGHT, BOTTOM_LEFT))
    return img


def metaphor(size: int) -> Image.Image:
    """Flat side view of a compact electric hatchback plus charging bolt.

    Args:
        size: Width and height in pixels.

    Returns:
        RGBA image with transparent background.
    """
    layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    s = size / 1024  # drawing coordinates are given for a 1024 canvas

    def pts(points):
        """Scale points from the 1024 drawing canvas to the image.

        Args:
            points: (x, y) pairs on the 1024 canvas.

        Returns:
            The scaled (x, y) pairs.
        """
        return [(x * s, y * s) for x, y in points]

    # body (silhouette) ------------------------------------------------------
    body = pts([(180, 650), (192, 585), (240, 553), (375, 530),
                (458, 440), (552, 415), (700, 420), (772, 455),
                (822, 535), (840, 600), (836, 655)])
    d.polygon(body, fill=CAR)
    d.rounded_rectangle([175 * s, 580 * s, 842 * s, 690 * s], radius=42 * s, fill=CAR)
    # lower body shade band
    d.rounded_rectangle([175 * s, 640 * s, 842 * s, 690 * s], radius=30 * s, fill=CAR_SHADE)

    # windows: show the background gradient through cut outs
    cut = Image.new("L", (size, size), 0)
    c = ImageDraw.Draw(cut)
    c.polygon(pts([(410, 537), (477, 460), (583, 444), (588, 537)]), fill=255)
    c.polygon(pts([(613, 444), (692, 447), (750, 475), (782, 537), (613, 537)]), fill=255)
    # wheel arches
    for cx in (330, 690):
        c.ellipse([(cx - 96) * s, 585 * s, (cx + 96) * s, 777 * s], fill=255)
    alpha = ImageChops.subtract(layer.getchannel("A"), cut)
    layer.putalpha(alpha)

    # wheels -------------------------------------------------------------------
    d = ImageDraw.Draw(layer)
    for cx in (330, 690):
        d.ellipse([(cx - 76) * s, 605 * s, (cx + 76) * s, 757 * s], fill=TYRE)
        d.ellipse([(cx - 34) * s, 647 * s, (cx + 34) * s, 715 * s], fill=HUB)

    # charging bolt in the open space of the square (top right) corner ---------
    d.polygon(pts([(700, 150), (622, 290), (680, 290), (648, 395),
                   (752, 245), (693, 245), (740, 150)]), fill=BOLT)
    return layer


def master() -> Image.Image:
    """Compose background and car to the icon in master size ``N``."""
    mask = base_shape(N, (GAP, GAP, N - GAP, N - GAP))
    icon = Image.new("RGBA", (N, N), (0, 0, 0, 0))
    icon.paste(gradient(N), (0, 0), mask)

    # keep the metaphor inside the inset guide shape (Sailfish icon story)
    inset = N * INSET
    guide = base_shape(N, (inset, inset, N - inset, N - inset))
    art = metaphor(N)
    art.putalpha(ImageChops.multiply(art.getchannel("A"), guide))
    icon.alpha_composite(art)
    return icon


def main() -> None:
    """Write the icon in all ``SIZES`` plus a 256 px preview."""
    img = master()
    for size in SIZES:
        out = ROOT / "icons" / f"{size}x{size}" / "wattfish.png"
        out.parent.mkdir(parents=True, exist_ok=True)
        img.resize((size, size), Image.LANCZOS).save(out, optimize=True)
        print("wrote", out.relative_to(ROOT))
    img.resize((256, 256), Image.LANCZOS).save(ROOT / "icons" / "wattfish-preview.png")


if __name__ == "__main__":
    main()
