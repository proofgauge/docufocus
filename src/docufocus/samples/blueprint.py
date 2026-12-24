"""Synthetic cyanotype blueprint — original diagram, no third-party assets."""

from __future__ import annotations

import math

from PIL import Image, ImageDraw, ImageFilter

from docufocus.fonts import load_font, text_size
from docufocus.geometry import Rect
from docufocus.samples.common import (
    SampleAsset,
    norm_rect,
    paper_sheet,
    rng_for,
)


def _dash_line(draw: ImageDraw.ImageDraw, a, b, fill, width=1, dash=10, gap=7) -> None:
    x0, y0 = a
    x1, y1 = b
    length = math.hypot(x1 - x0, y1 - y0)
    if length < 1:
        return
    dx = (x1 - x0) / length
    dy = (y1 - y0) / length
    dist = 0.0
    while dist < length:
        n = min(dash, length - dist)
        draw.line(
            (x0 + dx * dist, y0 + dy * dist, x0 + dx * (dist + n), y0 + dy * (dist + n)),
            fill=fill,
            width=width,
        )
        dist += dash + gap


def generate_blueprint(seed: int = 707) -> SampleAsset:
    width, height = 2400, 1680
    sheet = paper_sheet(width, height, (28, 62, 108), seed, stain=0.08, fiber=0.08)
    # Cyanotype wash
    wash = Image.new("RGBA", (width, height), (18, 52, 96, 40))
    sheet = Image.alpha_composite(sheet.convert("RGBA"), wash).convert("RGB")
    draw = ImageDraw.Draw(sheet)
    line = (214, 230, 236)
    faint = (150, 184, 204)
    title_font = load_font("sans-bold", 36)
    label = load_font("sans", 18)
    small = load_font("mono", 16)
    tiny = load_font("sans", 14)

    # Border and grid
    draw.rectangle((36, 36, width - 36, height - 36), outline=line, width=3)
    draw.rectangle((48, 48, width - 48, height - 48), outline=faint, width=1)
    for x in range(80, width - 80, 40):
        draw.line((x, 60, x, height - 60), fill=(40, 78, 122), width=1)
    for y in range(80, height - 80, 40):
        draw.line((60, y, width - 60, y), fill=(40, 78, 122), width=1)

    # Plan view: winch drum and bedplate
    cx, cy = 720, 760
    draw.ellipse((cx - 210, cy - 210, cx + 210, cy + 210), outline=line, width=3)
    draw.ellipse((cx - 150, cy - 150, cx + 150, cy + 150), outline=line, width=2)
    draw.ellipse((cx - 36, cy - 36, cx + 36, cy + 36), outline=line, width=2)
    for i in range(16):
        ang = i * math.tau / 16
        x0 = cx + math.cos(ang) * 150
        y0 = cy + math.sin(ang) * 150
        x1 = cx + math.cos(ang) * 188
        y1 = cy + math.sin(ang) * 188
        draw.line((x0, y0, x1, y1), fill=line, width=2)
    draw.arc((cx + 188, cy - 40, cx + 268, cy + 40), 280, 80, fill=line, width=2)
    draw.line((cx + 268, cy, cx + 340, cy - 90), fill=line, width=2)
    draw.text((cx + 276, cy - 118), "CABLE", font=tiny, fill=faint)
    _dash_line(draw, (cx - 250, cy), (cx + 250, cy), faint, 1)
    _dash_line(draw, (cx, cy - 250), (cx, cy + 250), faint, 1)
    draw.rectangle((cx - 280, cy + 230, cx + 280, cy + 310), outline=line, width=2)
    for i in range(6):
        bx = cx - 240 + i * 90
        draw.ellipse((bx, cy + 250, bx + 28, cy + 278), outline=line, width=2)
    draw.text((cx - 70, cy - 250), "PLAN  ·  DRUM", font=label, fill=line)

    # Elevation: tower and lamp housing
    ex, ey = 1580, 980
    draw.polygon(
        [(ex - 90, ey), (ex + 90, ey), (ex + 48, ey - 520), (ex - 48, ey - 520)],
        outline=line,
    )
    for band_y, half in ((ey - 140, 78), (ey - 260, 66), (ey - 380, 56)):
        draw.line((ex - half, band_y, ex + half, band_y), fill=faint, width=1)
    draw.rectangle((ex - 18, ey - 48, ex + 18, ey), outline=line, width=2)
    draw.rectangle((ex - 70, ey - 600, ex + 70, ey - 520), outline=line, width=2)
    draw.line((ex - 78, ey - 520, ex + 78, ey - 520), fill=line, width=2)
    draw.polygon([(ex - 78, ey - 600), (ex + 78, ey - 600), (ex, ey - 680)], outline=line)
    draw.ellipse((ex - 22, ey - 575, ex + 22, ey - 535), outline=line, width=2)
    draw.line((ex - 120, ey, ex + 120, ey), fill=line, width=2)
    draw.rectangle((ex - 140, ey, ex + 140, ey + 36), outline=line, width=2)
    _dash_line(draw, (ex, ey - 700), (ex, ey + 50), faint, 1)
    draw.text((ex - 88, ey + 52), "ELEVATION  ·  LIGHT", font=label, fill=line)

    # Dimension lines
    draw.line((cx - 210, cy + 360, cx + 210, cy + 360), fill=line, width=1)
    draw.line((cx - 210, cy + 350, cx - 210, cy + 370), fill=line, width=1)
    draw.line((cx + 210, cy + 350, cx + 210, cy + 370), fill=line, width=1)
    draw.text((cx - 28, cy + 368), "840", font=tiny, fill=line)
    draw.line((ex + 160, ey - 520, ex + 160, ey), fill=line, width=1)
    draw.text((ex + 170, ey - 280), "5200", font=tiny, fill=line)

    # Title block
    tb = (1480, 1280, 2320, 1600)
    draw.rectangle(tb, outline=line, width=2)
    draw.line((tb[0], 1360, tb[2], 1360), fill=line, width=1)
    draw.line((tb[0], 1440, tb[2], 1440), fill=line, width=1)
    draw.line((1900, 1360, 1900, tb[3]), fill=line, width=1)
    title_text = "NORTH PIER WINCH & LIGHT"
    draw.text((1500, 1296), title_text, font=title_font, fill=line)
    title_w, _title_h = text_size(title_font, title_text)
    draw.text((1500, 1380), "GENERAL ARRANGEMENT", font=label, fill=line)
    draw.text((1500, 1464), "DRG  DF-1923-07", font=small, fill=line)
    draw.text((1500, 1500), "SCALE  1:20    REV  B", font=small, fill=line)
    draw.text((1920, 1380), "LOWHAVEN YARD", font=label, fill=line)
    draw.text((1920, 1464), "8 NOV 1923", font=small, fill=line)
    draw.text((1920, 1500), "SHEET  1 OF 1", font=small, fill=line)

    draw.text((80, 80), "HARBOUR ENGINEER'S OFFICE  ·  CYANOTYPE", font=label, fill=line)
    draw.text((80, 1488), "NOTES", font=label, fill=line)
    draw.text((80, 1516), "1. Drum teeth 16. Cable leads to lamp stair.", font=tiny, fill=faint)
    draw.text((80, 1538), "2. All dimensions in millimetres.", font=tiny, fill=faint)
    draw.text((80, 1560), "NOT FOR CONSTRUCTION  ·  READING ROOM COPY", font=tiny, fill=faint)

    # Stamp
    rng = rng_for(seed)
    stamp = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    sd = ImageDraw.Draw(stamp, "RGBA")
    sd.ellipse((168, 1280, 360, 1472), outline=(214, 230, 236, 180), width=3)
    sd.text((198, 1358), "FILED", font=load_font("sans-bold", 28), fill=(214, 230, 236, 190))
    stamp = stamp.rotate(float(rng.uniform(-8, -3)), resample=Image.Resampling.BICUBIC)
    sheet = Image.alpha_composite(sheet.convert("RGBA"), stamp).convert("RGB")
    sheet = sheet.filter(ImageFilter.SMOOTH)
    canvas = sheet.size

    def mapped(x: float, y: float, w: float, h: float) -> Rect:
        return norm_rect(x, y, w, h, canvas)

    landmarks = {
        "drum": mapped(cx - 220, cy - 220, 440, 440),
        "lamp": mapped(ex - 90, ey - 690, 180, 180),
        "lamp-house": mapped(ex - 78, ey - 612, 156, 100),
        "titleblock": mapped(tb[0], tb[1], tb[2] - tb[0], tb[3] - tb[1]),
        "title": mapped(1500, 1292, title_w + 16, 46),
        "elevation": mapped(ex - 160, ey - 700, 360, 780),
        "sheet": mapped(0, 0, width, height),
    }
    return SampleAsset(
        name="blueprint",
        image=sheet,
        landmarks=landmarks,
        citation_source="North Pier Winch & Light",
        citation_year="8 November 1923",
        citation_archive="Lowhaven Harbour Engineer's Office",
        title="General Arrangement DF-1923-07",
    )
