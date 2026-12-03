#!/usr/bin/env python3
"""Render the launcher icon (source of truth for icons/*/mg4app.png).

Round Sailfish-style launcher icon: blue-teal gradient disc with a white
stylised hatchback and a charging bolt. No manufacturer logo is used.
Requires Pillow on the host:  python3 tools/make_icons.py
"""

import pathlib

from PIL import Image, ImageChops, ImageDraw, ImageFilter

ROOT = pathlib.Path(__file__).resolve().parents[1]
SIZES = (86, 108, 128, 172)
N = 1024  # master size, downsampled for anti-aliasing


def lerp(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def master() -> Image.Image:
    top, bottom = (0, 170, 200), (20, 60, 150)
    grad = Image.new("RGBA", (N, N))
    gd = ImageDraw.Draw(grad)
    for y in range(N):
        gd.line([(0, y), (N, y)], fill=lerp(top, bottom, y / N) + (255,))

    margin = 40
    mask = Image.new("L", (N, N), 0)
    ImageDraw.Draw(mask).ellipse([margin, margin, N - margin, N - margin], fill=255)

    icon = Image.new("RGBA", (N, N), (0, 0, 0, 0))
    # soft shadow below the disc
    shadow = Image.new("RGBA", (N, N), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).ellipse([margin, margin + 18, N - margin, N - margin + 18], fill=(0, 0, 0, 90))
    icon.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(14)))
    disc = Image.new("RGBA", (N, N), (0, 0, 0, 0))
    disc.paste(grad, (0, 0), mask)
    icon.alpha_composite(disc)

    # ---- car silhouette (side view, compact hatchback) ----------------------
    car = Image.new("L", (N, N), 0)
    d = ImageDraw.Draw(car)
    body = [
        (205, 610), (215, 545), (260, 515), (390, 495),   # bonnet
        (470, 405), (560, 380), (700, 385), (770, 420),   # roof
        (815, 500), (830, 560), (825, 615),               # hatch / rear
    ]
    d.polygon(body, fill=255)
    d.rounded_rectangle([200, 540, 830, 640], radius=40, fill=255)
    # windows cut out
    win = Image.new("L", (N, N), 0)
    w = ImageDraw.Draw(win)
    w.polygon([(420, 500), (485, 425), (585, 410), (590, 500)], fill=255)
    w.polygon([(615, 410), (690, 412), (745, 440), (775, 500), (615, 500)], fill=255)
    car = ImageChops.subtract(car, win)
    # wheels: cut arches, then draw tyres
    d = ImageDraw.Draw(car)
    for cx in (345, 690):
        d.ellipse([cx - 92, 545, cx + 92, 729], fill=0)
        d.ellipse([cx - 70, 567, cx + 70, 707], fill=255)
        d.ellipse([cx - 30, 607, cx + 30, 667], fill=0)

    white = Image.new("RGBA", (N, N), (255, 255, 255, 255))
    icon.paste(white, (0, 0), car)

    # ---- charging bolt above the car ---------------------------------------
    bolt = [(560, 110), (470, 255), (530, 255), (495, 360), (610, 210), (545, 210), (595, 110)]
    ImageDraw.Draw(icon).polygon(bolt, fill=(255, 214, 64, 255))
    return icon


def main() -> None:
    img = master()
    for size in SIZES:
        out = ROOT / "icons" / f"{size}x{size}" / "mg4app.png"
        out.parent.mkdir(parents=True, exist_ok=True)
        img.resize((size, size), Image.LANCZOS).save(out, optimize=True)
        print("wrote", out.relative_to(ROOT))
    img.resize((256, 256), Image.LANCZOS).save(ROOT / "icons" / "mg4app-preview.png")


if __name__ == "__main__":
    main()
