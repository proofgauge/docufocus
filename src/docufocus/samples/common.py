"""Shared procedural paper, type, and layout helpers for sample documents."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from docufocus.fonts import text_size
from docufocus.geometry import Rect


@dataclass
class SampleAsset:
    name: str
    image: Image.Image
    landmarks: dict[str, Rect]
    citation_source: str
    citation_year: str
    citation_archive: str
    title: str


def rng_for(seed: int) -> np.random.Generator:
    return np.random.default_rng(seed)


def paper_sheet(
    width: int,
    height: int,
    base: tuple[int, int, int],
    seed: int,
    stain: float = 0.18,
    fiber: float = 0.10,
) -> Image.Image:
    rng = rng_for(seed)
    arr = np.zeros((height, width, 3), dtype=np.float32)
    arr[:] = np.array(base, dtype=np.float32)
    low = rng.random((max(6, height // 28), max(6, width // 28))).astype(np.float32)
    low_img = Image.fromarray((low * 255).astype(np.uint8), mode="L").resize(
        (width, height), Image.Resampling.BICUBIC
    )
    low_arr = np.asarray(low_img, dtype=np.float32) / 255.0
    arr *= 0.92 + 0.12 * low_arr[:, :, None]

    fibers = rng.normal(0.0, 1.0, (height, max(4, width // 22))).astype(np.float32)
    fiber_img = Image.fromarray(
        ((fibers - fibers.min()) / (np.ptp(fibers) + 1e-6) * 255).astype(np.uint8), mode="L"
    ).resize((width, height), Image.Resampling.BILINEAR)
    fiber_arr = np.asarray(fiber_img, dtype=np.float32) / 255.0 - 0.5
    arr += fiber_arr[:, :, None] * (18.0 * fiber)

    speck = rng.normal(0.0, 1.0, (height, width)).astype(np.float32)
    arr += speck[:, :, None] * 3.4

    image = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB")
    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay, "RGBA")
    for _ in range(int(10 + stain * 18)):
        cx = int(rng.integers(0, width))
        cy = int(rng.integers(0, height))
        rx = int(rng.integers(18, 90))
        ry = int(rng.integers(12, 70))
        tone = int(rng.integers(70, 130))
        alpha = int(18 + stain * 40)
        draw.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), fill=(tone, tone - 18, tone - 36, alpha))
    overlay = overlay.filter(ImageFilter.GaussianBlur(radius=7))
    return Image.alpha_composite(image.convert("RGBA"), overlay).convert("RGB")


def deckle_mask(width: int, height: int, seed: int, inset: int = 10) -> Image.Image:
    rng = rng_for(seed)
    mask = Image.new("L", (width, height), 0)
    draw = ImageDraw.Draw(mask)
    pts: list[tuple[int, int]] = []
    steps = 48
    for i in range(steps):
        t = i / steps
        x = inset + int((width - 2 * inset) * t)
        y = inset + int(rng.integers(-4, 5))
        pts.append((x, y))
    for i in range(steps):
        t = i / steps
        x = width - inset + int(rng.integers(-4, 5))
        y = inset + int((height - 2 * inset) * t)
        pts.append((x, y))
    for i in range(steps):
        t = i / steps
        x = width - inset - int((width - 2 * inset) * t)
        y = height - inset + int(rng.integers(-4, 5))
        pts.append((x, y))
    for i in range(steps):
        t = i / steps
        x = inset + int(rng.integers(-4, 5))
        y = height - inset - int((height - 2 * inset) * t)
        pts.append((x, y))
    draw.polygon(pts, fill=255)
    return mask.filter(ImageFilter.GaussianBlur(radius=0.8))


def wrap_text(text: str, font, max_width: int) -> list[str]:
    words = text.split()
    lines: list[str] = []
    current = ""
    for word in words:
        trial = word if not current else f"{current} {word}"
        if text_size(font, trial)[0] <= max_width:
            current = trial
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def draw_justified_block(
    draw: ImageDraw.ImageDraw,
    text: str,
    box: tuple[int, int, int, int],
    font,
    fill: tuple[int, int, int],
    leading: int,
) -> int:
    x0, y0, x1, y1 = box
    width = x1 - x0
    y = y0
    lines = wrap_text(text, font, width)
    for index, line in enumerate(lines):
        if y + leading > y1:
            break
        words = line.split()
        last = index == len(lines) - 1
        if last or len(words) < 2:
            draw.text((x0, y), line, font=font, fill=fill)
        else:
            widths = [text_size(font, word)[0] for word in words]
            gap = (width - sum(widths)) / (len(words) - 1)
            cursor = float(x0)
            for word, word_w in zip(words, widths, strict=True):
                draw.text((cursor, y), word, font=font, fill=fill)
                cursor += word_w + gap
        y += leading
    return y


def norm_rect(x: float, y: float, w: float, h: float, canvas: tuple[int, int]) -> Rect:
    cw, ch = canvas
    return Rect(x / cw, y / ch, w / cw, h / ch).clamp()


def halftone(image: Image.Image, cell: int = 5) -> Image.Image:
    gray = image.convert("L")
    w, h = gray.size
    out = Image.new("L", (w, h), 236)
    src = gray.load()
    dst = ImageDraw.Draw(out)
    for y in range(0, h, cell):
        for x in range(0, w, cell):
            sample = src[min(x + cell // 2, w - 1), min(y + cell // 2, h - 1)]
            radius = (1.0 - sample / 255.0) * (cell * 0.62)
            if radius < 0.35:
                continue
            cx = x + cell / 2
            cy = y + cell / 2
            dst.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), fill=28)
    return out.convert("RGB")


def lighthouse_plate(width: int, height: int, seed: int) -> Image.Image:
    rng = rng_for(seed)
    arr = np.zeros((height, width, 3), dtype=np.float32)
    for y in range(height):
        t = y / max(height - 1, 1)
        arr[y, :, 0] = 118 + 62 * t
        arr[y, :, 1] = 132 + 48 * t
        arr[y, :, 2] = 154 + 22 * t
    img = Image.fromarray(arr.astype(np.uint8), mode="RGB")
    draw = ImageDraw.Draw(img)
    sea_y = int(height * 0.66)
    draw.rectangle((0, sea_y, width, height), fill=(54, 68, 82))
    for i in range(22):
        yy = sea_y + 4 + i * 4
        shade = 78 + (i % 3) * 8
        wave = (shade, shade + 12, shade + 18)
        draw.arc((-30, yy, width + 30, yy + 16), 8, 172, fill=wave, width=1)
    # Distant headland and near rocks
    draw.polygon(
        [
            (0, sea_y + 10),
            (int(width * 0.18), int(height * 0.54)),
            (int(width * 0.34), int(height * 0.60)),
            (int(width * 0.48), sea_y + 12),
        ],
        fill=(46, 50, 48),
    )
    draw.polygon(
        [
            (int(width * 0.50), sea_y + 8),
            (int(width * 0.58), sea_y - 10),
            (int(width * 0.70), sea_y + 6),
            (int(width * 0.78), sea_y + 14),
        ],
        fill=(62, 60, 56),
    )
    # Banded tower, gallery, and lantern
    tx = int(width * 0.64)
    base = sea_y + 2
    top = int(height * 0.14)
    draw.polygon(
        [(tx - 30, base), (tx + 30, base), (tx + 16, top + 40), (tx - 16, top + 40)],
        fill=(222, 216, 204),
    )
    for band in range(4):
        y0 = top + 48 + band * 28
        y1 = y0 + 12
        half = 18 + band * 3
        draw.polygon(
            [(tx - half, y1), (tx + half, y1), (tx + half - 2, y0), (tx - half + 2, y0)],
            fill=(92, 48, 42),
        )
    draw.rectangle((tx - 22, top + 28, tx + 22, top + 40), fill=(58, 54, 50))
    draw.rectangle((tx - 16, top + 10, tx + 16, top + 30), fill=(42, 40, 38))
    draw.polygon([(tx - 20, top + 10), (tx + 20, top + 10), (tx, top - 12)], fill=(32, 30, 28))
    draw.ellipse((tx - 7, top + 14, tx + 7, top + 26), fill=(236, 214, 132))
    draw.polygon(
        [(tx + 8, top + 20), (width - 6, top + 4), (width - 6, top + 38), (tx + 8, top + 26)],
        fill=(214, 206, 164),
    )
    draw.rectangle((tx - 6, base - 22, tx + 6, base), fill=(48, 44, 40))
    for _ in range(6):
        gx = int(rng.integers(16, width - 16))
        gy = int(rng.integers(16, int(height * 0.38)))
        draw.arc((gx, gy, gx + 12, gy + 7), 200, 340, fill=(42, 44, 48), width=1)
    return halftone(img, cell=max(3, width // 78))


def rule(draw: ImageDraw.ImageDraw, x0: int, x1: int, y: int, fill, width: int = 1) -> None:
    draw.line((x0, y, x1, y), fill=fill, width=width)


def aged_ink(color: tuple[int, int, int], rng: np.random.Generator) -> tuple[int, int, int]:
    jitter = int(rng.integers(-8, 9))
    return tuple(max(0, min(255, c + jitter)) for c in color)  # type: ignore[return-value]


def sine_wave_edge(length: int, amp: float, seed: int) -> list[float]:
    rng = rng_for(seed)
    phase = float(rng.random() * math.tau)
    return [amp * math.sin(i * 0.17 + phase) for i in range(length)]
