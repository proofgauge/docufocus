"""Synthetic parchment manuscript — original pastiche, no third-party assets."""

from __future__ import annotations

import math

from PIL import Image, ImageDraw, ImageFilter

from docufocus.fonts import load_font, text_size
from docufocus.geometry import Rect
from docufocus.samples.common import (
    SampleAsset,
    deckle_mask,
    norm_rect,
    paper_sheet,
    rng_for,
)

MANUSCRIPT_LINES = [
    "In the year of the harbour works, the keepers set down",
    "what the gale had taken and what the lamp still held.",
    "The gallery rail was gone, the oil store wet, yet the",
    "great lens stood unbroken in its brass cradle.",
    "",
    "They wrote that the beam was shown again at dusk,",
    "and that the steamers answered with three short notes.",
    "The mayor came at morning with bread and a new wick.",
    "A subscription was opened for storm shutters of oak.",
    "",
    "On the third morning the inspector walked the stair",
    "and found the brass cradle dry, the clockwork true.",
    "He set his mark beside the keepers' names, and left",
    "a note that the temporary rail must be replaced.",
    "",
    "Let this leaf remain with the reading room, so that",
    "later hands may know the light was kept through winter.",
    "",
    "The east pier bell was rung at the turn of the tide,",
    "and the watch wrote the hour beside the lamp mark.",
]


def _draw_jittered_line(
    draw: ImageDraw.ImageDraw,
    text: str,
    x: float,
    y: float,
    font,
    fill: tuple[int, int, int],
    rng,
) -> float:
    cursor = x
    for ch in text:
        dy = float(rng.uniform(-1.4, 1.4))
        draw.text((cursor, y + dy), ch, font=font, fill=fill)
        cursor += float(font.getlength(ch)) + float(rng.uniform(-0.35, 0.45))
    return cursor


def _draw_lighthouse_sketch(draw: ImageDraw.ImageDraw, x: int, y: int) -> None:
    ink = (92, 52, 32, 210)
    faint = (120, 72, 42, 160)
    draw.polygon(
        [(x - 26, y + 92), (x + 26, y + 92), (x + 13, y + 22), (x - 13, y + 22)],
        outline=ink,
    )
    for band_y, half in ((y + 38, 16), (y + 56, 19), (y + 74, 22)):
        draw.line((x - half, band_y, x + half, band_y), fill=faint, width=1)
    draw.rectangle((x - 18, y + 8, x + 18, y + 24), outline=ink, width=2)
    draw.polygon([(x - 20, y + 8), (x + 20, y + 8), (x, y - 14)], outline=ink)
    draw.ellipse((x - 6, y + 11, x + 6, y + 21), outline=ink)
    draw.line((x + 8, y + 14, x + 58, y + 2), fill=faint, width=1)
    draw.line((x + 8, y + 17, x + 58, y + 26), fill=faint, width=1)
    draw.arc((x - 48, y + 84, x + 52, y + 112), 200, 340, fill=faint, width=1)
    draw.line((x - 42, y + 96, x + 46, y + 96), fill=ink, width=1)
    draw.rectangle((x - 5, y + 78, x + 5, y + 92), outline=ink)


def generate_parchment(seed: int = 1412) -> SampleAsset:
    width, height = 1600, 2100
    paper = paper_sheet(width, height, (214, 188, 142), seed, stain=0.34, fiber=0.20)
    # Burnished edge
    edge = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    ed = ImageDraw.Draw(edge, "RGBA")
    ed.rectangle((0, 0, width, height), outline=(92, 58, 28, 70), width=28)
    edge = edge.filter(ImageFilter.GaussianBlur(radius=10))
    paper = Image.alpha_composite(paper.convert("RGBA"), edge).convert("RGB")

    ink_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(ink_layer, "RGBA")
    rng = rng_for(seed + 4)
    body = load_font("serif-italic", 36)
    heading = load_font("serif-bold", 42)
    small = load_font("serif", 20)
    ink = (62, 36, 22, 235)

    # Faint ruling so the leaf reads as a written page, not a blank sheet.
    for yy in range(468, 1680, 52):
        draw.line((142, yy, 1470, yy), fill=(150, 118, 78, 38), width=1)

    # Illuminated initial block
    ix, iy, isz = 150, 210, 168
    draw.rounded_rectangle((ix, iy, ix + isz, iy + isz), radius=8, fill=(128, 32, 28, 230))
    draw.rounded_rectangle(
        (ix + 8, iy + 8, ix + isz - 8, iy + isz - 8),
        radius=6,
        outline=(212, 168, 72, 240),
        width=4,
    )
    initial = load_font("serif-bold", 118)
    letter = "I"
    lw, lh = text_size(initial, letter)
    draw.text(
        (ix + (isz - lw) / 2, iy + (isz - lh) / 2 - 8),
        letter,
        font=initial,
        fill=(236, 206, 120, 255),
    )

    draw.text((360, 230), "A NOTE OF THE NORTH LIGHT", font=heading, fill=(78, 42, 24, 240))
    draw.text(
        (360, 286),
        "Set down for the reading room  ·  Lowhaven",
        font=small,
        fill=(110, 72, 42, 220),
    )

    y = 430
    first = True
    line_boxes: list[tuple[int, int, int, int]] = []
    for line in MANUSCRIPT_LINES:
        if not line:
            y += 28
            continue
        x = 360 if first else 150
        end_x = _draw_jittered_line(draw, line, x, y, body, ink[:3], rng)
        line_boxes.append((int(x), int(y), int(end_x) + 10, int(y) + 42))
        y += 52
        first = False

    # Marginalia and a small ink sketch of the light.
    marg = load_font("serif-italic", 20)
    draw.text((1180, 520), "lens unharmed", font=marg, fill=(128, 48, 32, 200))
    draw.line((1168, 548, 1168, 700), fill=(128, 48, 32, 160), width=2)
    _draw_lighthouse_sketch(draw, 1248, 860)

    draw.text((1188, 1048), "beam shown", font=marg, fill=(128, 48, 32, 190))
    draw.text((1188, 1074), "at dusk", font=marg, fill=(128, 48, 32, 190))
    draw.line((1176, 1044, 1176, 1120), fill=(128, 48, 32, 150), width=2)

    # Wax seal with a slightly irregular rim.
    sx, sy, sr = 1180, 1560, 92
    seal_pts = []
    for i in range(56):
        ang = i * math.tau / 56
        wobble = 1.0 + 0.055 * math.sin(ang * 5.0) + 0.028 * math.sin(ang * 11.0 + 0.7)
        seal_pts.append((sx + math.cos(ang) * sr * wobble, sy + math.sin(ang) * sr * wobble))
    draw.polygon(seal_pts, fill=(122, 28, 28, 230))
    draw.ellipse(
        (sx - sr + 12, sy - sr + 12, sx + sr - 12, sy + sr - 12),
        outline=(168, 52, 42, 220),
        width=3,
    )
    draw.ellipse((sx + 48, sy + 70, sx + 78, sy + 108), fill=(122, 28, 28, 200))
    seal_font = load_font("serif-bold", 28)
    draw.text((sx - 46, sy - 16), "LH  ·  RR", font=seal_font, fill=(214, 168, 120, 230))

    sign = load_font("serif-italic", 26)
    draw.text((150, 1688), "keepers of the north light", font=sign, fill=(78, 42, 24, 220))
    draw.line((150, 1724, 430, 1728), fill=(78, 42, 24, 160), width=1)

    draw.text(
        (150, 1880),
        "folio 7  ·  harbour chest  ·  not to be lent",
        font=small,
        fill=(110, 72, 42, 210),
    )

    # Ink bleed
    bled = ink_layer.filter(ImageFilter.GaussianBlur(radius=0.7))
    paper = Image.alpha_composite(paper.convert("RGBA"), bled)
    paper = Image.alpha_composite(paper, ink_layer).convert("RGB")

    mask = deckle_mask(width, height, seed + 2, inset=14)
    backing = Image.new("RGB", (width, height), (86, 62, 38))
    paper = Image.composite(paper, backing, mask)
    canvas = paper.size

    def mapped(x: float, y: float, w: float, h: float) -> Rect:
        return norm_rect(x, y, w, h, canvas)

    first_line = line_boxes[0]
    lens_line = line_boxes[3]
    opening_right = max(980, first_line[2])
    landmarks = {
        "initial": mapped(ix, iy, isz, isz),
        "heading": mapped(140, 210, 980, 80),
        "opening": mapped(140, 210, opening_right - 140, first_line[3] - 210 + 12),
        "first-line": mapped(
            first_line[0], first_line[1] - 2, first_line[2] - first_line[0], 44
        ),
        "lens-line": mapped(lens_line[0], lens_line[1] - 2, lens_line[2] - lens_line[0], 44),
        "seal": mapped(sx - sr, sy - sr, sr * 2, sr * 2),
        "leaf": mapped(0, 0, width, height),
    }
    return SampleAsset(
        name="manuscript",
        image=paper,
        landmarks=landmarks,
        citation_source="Harbour Keepers' Note",
        citation_year="c. 1923",
        citation_archive="Lowhaven Reading Room, folio 7",
        title="A Note of the North Light",
    )
