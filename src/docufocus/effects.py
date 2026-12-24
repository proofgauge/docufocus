"""Highlighter sweeps, red-ink callouts, spotlight, and citation lower-thirds."""

from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from docufocus.camera import CropWindow
from docufocus.easing import clamp01, ease_in_out_cubic, ease_out_cubic
from docufocus.fonts import load_font, text_size
from docufocus.geometry import Rect
from docufocus.storyboard import Callout, Citation, Highlight, Spotlight
from docufocus.themes import Theme


def _progress(local_t: float, start: float, duration: float) -> float:
    if duration <= 0:
        return 1.0 if local_t >= start else 0.0
    return clamp01((local_t - start) / duration)


def _aa_overlay(size: tuple[int, int], painter, scale: int = 2) -> Image.Image:
    w, h = size
    overlay = Image.new("RGBA", (w * scale, h * scale), (0, 0, 0, 0))
    painter(ImageDraw.Draw(overlay, "RGBA"), scale)
    return overlay.resize(size, Image.Resampling.LANCZOS)


def apply_highlights(
    frame: Image.Image,
    window: CropWindow,
    highlights: list[Highlight],
    local_t: float,
    default_color: tuple[int, int, int],
    parse_color,
) -> Image.Image:
    if not highlights:
        return frame
    base = np.asarray(frame.convert("RGB"), dtype=np.float32)
    overlay = np.zeros(base.shape[:2], dtype=np.float32)
    color_acc = np.zeros_like(base)
    weight_acc = np.zeros(base.shape[:2], dtype=np.float32)
    h, w = overlay.shape
    yy, xx = np.mgrid[0:h, 0:w]

    for item in highlights:
        p = ease_in_out_cubic(_progress(local_t, item.start, item.duration))
        if p <= 0.0:
            continue
        color = parse_color(item.color) if item.color else default_color
        x, y, rw, rh = window.norm_rect_to_output(
            item.region.x, item.region.y, item.region.w, item.region.h
        )
        if rw <= 1 or rh <= 1:
            continue
        sweep_w = rw * p
        # Soft leading edge and slightly uneven marker pressure.
        left = x
        right = x + sweep_w
        top = y + rh * 0.08
        bottom = y + rh * 0.92
        feather_x = max(2.0, rw * 0.035)
        feather_y = max(1.5, rh * 0.18)
        inside_x = np.clip((xx - left) / feather_x, 0, 1) * np.clip((right - xx) / feather_x, 0, 1)
        inside_y = np.clip((yy - top) / feather_y, 0, 1) * np.clip((bottom - yy) / feather_y, 0, 1)
        wobble = 0.92 + 0.08 * np.sin(xx * 0.085 + yy * 0.03)
        mask = inside_x * inside_y * wobble
        overlay = np.maximum(overlay, mask)
        color_acc += mask[:, :, None] * np.array(color, dtype=np.float32)
        weight_acc += mask

    if weight_acc.max() <= 0:
        return frame
    tint = np.divide(color_acc, np.maximum(weight_acc, 1e-5)[:, :, None])
    luma = base[:, :, 0] * 0.2126 + base[:, :, 1] * 0.7152 + base[:, :, 2] * 0.0722
    # Light paper takes a multiply stain; cyanotype and night plates take a lamp wash
    # that keeps the sheet hue and warms the drawn linework.
    light = np.clip((luma - 78.0) / 70.0, 0.0, 1.0)[:, :, None]
    tint_n = tint / 255.0
    multiply = np.clip(base * (0.28 + 0.72 * tint_n) + 8.0, 0, 255)
    line = np.clip((luma - 58.0) / 110.0, 0.0, 1.0)[:, :, None]
    field = np.clip(base * 1.10 + tint * 0.18 + 6.0, 0, 255)
    drawn = np.clip(base * 0.42 + tint * 0.62 + 22.0, 0, 255)
    lamp = field * (1.0 - line) + drawn * line
    stained = multiply * light + lamp * (1.0 - light)
    mix_paper = overlay * 0.82
    mix_lamp = overlay * (0.58 + 0.22 * line[:, :, 0])
    mix = (mix_paper * light[:, :, 0] + mix_lamp * (1.0 - light[:, :, 0]))[:, :, None]
    out = base * (1.0 - mix) + stained * mix
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), mode="RGB")


def _underline_points(
    x: float, y: float, w: float, progress: float, scale: int
) -> list[tuple[float, float]]:
    steps = max(8, int(w * progress * scale / 3))
    pts: list[tuple[float, float]] = []
    for i in range(steps + 1):
        t = i / max(steps, 1)
        px = (x + w * progress * t) * scale
        wave = math.sin(t * 11.0) * 1.15 + math.sin(t * 23.0 + 0.6) * 0.45
        py = (y + wave) * scale
        pts.append((px, py))
    return pts


def _circle_points(
    cx: float, cy: float, rx: float, ry: float, progress: float, scale: int
) -> list[tuple[float, float]]:
    sweep = min(1.08, progress) * math.tau
    steps = max(16, int(90 * progress))
    pts: list[tuple[float, float]] = []
    start = -math.pi * 0.72
    for i in range(steps + 1):
        t = i / max(steps, 1)
        ang = start + sweep * t
        wobble = 1.0 + 0.035 * math.sin(ang * 3.0) + 0.02 * math.sin(ang * 7.0 + 0.4)
        px = (cx + math.cos(ang) * rx * wobble) * scale
        py = (cy + math.sin(ang) * ry * wobble) * scale
        pts.append((px, py))
    return pts


def apply_callouts(
    frame: Image.Image,
    window: CropWindow,
    callouts: list[Callout],
    local_t: float,
    ink: tuple[int, int, int],
) -> Image.Image:
    active = []
    for item in callouts:
        p = ease_out_cubic(_progress(local_t, item.start, item.duration))
        if p > 0:
            active.append((item, p))
    if not active:
        return frame

    def painter(draw: ImageDraw.ImageDraw, scale: int) -> None:
        for item, p in active:
            x, y, w, h = window.norm_rect_to_output(
                item.region.x, item.region.y, item.region.w, item.region.h
            )
            rgba = (*ink, 245)
            if item.kind == "underline":
                # Sit just below the marked line so the stroke never cuts the glyphs.
                # Cap the offset so a multi-line paragraph does not drop onto the next block.
                gap = max(2.4, min(5.2, h * 0.08))
                pts = _underline_points(x, y + h + gap, w, p, scale)
                if len(pts) >= 2:
                    draw.line(pts, fill=rgba, width=max(3, int(3.4 * scale)), joint="curve")
                    # Second lighter pass for wet-ink variation.
                    draw.line(
                        [(px, py + 0.6 * scale) for px, py in pts],
                        fill=(*ink, 110),
                        width=max(1, int(1.4 * scale)),
                    )
            else:
                cx = x + w / 2.0
                cy = y + h / 2.0
                pts = _circle_points(cx, cy, w * 0.52, h * 0.53, p, scale)
                if len(pts) >= 2:
                    draw.line(pts, fill=rgba, width=max(2, int(2.8 * scale)), joint="curve")

    overlay = _aa_overlay(frame.size, painter, scale=2)
    composed = Image.alpha_composite(frame.convert("RGBA"), overlay)
    return composed.convert("RGB")


def apply_spotlight(
    frame: Image.Image,
    window: CropWindow,
    spotlight: Spotlight | None,
    local_t: float,
    default_dim: float,
    shadow: tuple[int, int, int],
) -> Image.Image:
    if spotlight is None:
        return frame
    fade = ease_in_out_cubic(_progress(local_t, spotlight.start, max(spotlight.fade, 0.05)))
    if fade <= 0:
        return frame
    dim = default_dim if spotlight.dim is None else spotlight.dim
    arr = np.asarray(frame.convert("RGB"), dtype=np.float32)
    h, w = arr.shape[:2]
    x, y, rw, rh = window.norm_rect_to_output(
        spotlight.region.x, spotlight.region.y, spotlight.region.w, spotlight.region.h
    )
    cx = x + rw / 2.0
    cy = y + rh / 2.0
    rx = max(rw * 0.72, 8.0)
    ry = max(rh * 0.78, 8.0)
    yy, xx = np.mgrid[0:h, 0:w]
    nx = (xx - cx) / rx
    ny = (yy - cy) / ry
    radius = np.sqrt(nx * nx + ny * ny)
    outside = np.clip((radius - 0.72) / 0.55, 0.0, 1.0)
    mix = (outside * dim * fade)[:, :, None]
    shade = np.array(shadow, dtype=np.float32)
    out = arr * (1.0 - mix) + shade * mix
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), mode="RGB")


def layout_scale(width: int, height: int) -> float:
    """Keep citation type consistent across 16:9 and 9:16 frames."""
    if height > width:
        return width / 720.0
    return height / 720.0


def _fit_font(kind: str, text: str, max_width: int, start_size: int):
    size = max(10, int(start_size))
    font = load_font(kind, size)
    while size > 10 and text_size(font, text)[0] > max_width:
        size -= 1
        font = load_font(kind, size)
    return font


def _apply_citation_scrim(
    frame: Image.Image, alpha: float, shadow: tuple[int, int, int]
) -> Image.Image:
    if alpha <= 0:
        return frame
    arr = np.asarray(frame.convert("RGB"), dtype=np.float32)
    h, w = arr.shape[:2]
    band = max(24, int(h * 0.22))
    ramp = np.linspace(0.0, 1.0, band, dtype=np.float32) ** 1.35
    mix = np.zeros((h, w), dtype=np.float32)
    mix[h - band :, :] = ramp[:, None] * (0.55 * alpha)
    shade = np.array(shadow, dtype=np.float32)
    out = arr * (1.0 - mix[:, :, None]) + shade * mix[:, :, None]
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), mode="RGB")


def apply_lower_third(
    frame: Image.Image,
    citation: Citation | None,
    local_t: float,
    shot_duration: float,
    theme: Theme,
    font_scale: float,
    *,
    film_t: float | None = None,
    film_duration: float | None = None,
    continued: bool = False,
) -> Image.Image:
    if citation is None:
        return frame
    if not (citation.source or citation.year or citation.archive):
        return frame
    start = citation.start
    duration = (
        citation.duration if citation.duration is not None else max(0.4, shot_duration - start)
    )
    if local_t < start or local_t > start + duration:
        return frame
    local = local_t - start
    fade_in = 1.0 if continued else ease_out_cubic(clamp01(local / 0.35))
    fade_out = 1.0
    if film_t is not None and film_duration is not None:
        remaining = film_duration - film_t
        if remaining < 0.35:
            fade_out = clamp01(remaining / 0.35)
    else:
        remaining = start + duration - local_t
        if remaining < 0.3:
            fade_out = clamp01(remaining / 0.3)
    alpha = fade_in * fade_out
    if alpha <= 0:
        return frame

    frame = _apply_citation_scrim(frame, alpha, theme.shadow)
    w, h = frame.size
    scale = font_scale * layout_scale(w, h)
    title_kind = "serif-bold" if theme.serif_titles else "sans-bold"
    pad_x = max(12, int(28 * w / (720 if h > w else 1280)))
    pad_y = max(10, int(18 * scale))
    accent_w = max(4, int(5 * scale))
    text_pad = max(12, int(18 * scale))
    portrait = h > w
    max_bar_w = int(w * (0.90 if portrait else 0.62))
    min_bar_w = int(w * (0.72 if portrait else 0.42))

    title = citation.source or "Untitled source"
    meta_parts = [part for part in (citation.year, citation.archive) if part]
    meta = "  ·  ".join(meta_parts)
    inner_limit = max(40, max_bar_w - accent_w - text_pad * 2)
    title_font = _fit_font(title_kind, title, inner_limit, int(22 * scale))
    meta_font = _fit_font("sans", meta or " ", inner_limit, int(14 * scale))
    title_w, title_h = text_size(title_font, title)
    meta_w, meta_h = text_size(meta_font, meta) if meta else (0, 0)
    content_w = max(title_w, meta_w)
    bar_w = int(min(max_bar_w, max(min_bar_w, content_w + accent_w + text_pad * 2)))
    line_gap = max(4, int(8 * scale))
    bar_h = int(max(48 * scale, text_pad + title_h + (line_gap + meta_h if meta else 0) + text_pad))
    slide = int((1.0 - fade_in) * 36)
    x0 = pad_x - slide
    y0 = h - bar_h - pad_y
    overlay = Image.new("RGBA", frame.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay, "RGBA")
    bg = (*theme.lower_bg[:3], int(theme.lower_bg[3] * alpha))
    draw.rounded_rectangle((x0, y0, x0 + bar_w, y0 + bar_h), radius=4, fill=bg)
    accent = (*theme.accent, int(255 * alpha))
    draw.rectangle((x0, y0, x0 + accent_w, y0 + bar_h), fill=accent)

    tx = x0 + accent_w + text_pad
    ty = y0 + max(8, int((bar_h - title_h - (line_gap + meta_h if meta else 0)) / 2) - 1)
    draw.text((tx, ty), title, font=title_font, fill=(*theme.lower_fg, int(255 * alpha)))
    if meta:
        draw.text(
            (tx, ty + title_h + line_gap),
            meta,
            font=meta_font,
            fill=(*theme.lower_muted, int(240 * alpha)),
        )
    # Soft shadow under the plate.
    shadow = overlay.filter(ImageFilter.GaussianBlur(radius=1.2))
    composed = Image.alpha_composite(frame.convert("RGBA"), shadow)
    composed = Image.alpha_composite(composed, overlay)
    return composed.convert("RGB")


def region_from_rect(rect: Rect) -> tuple[float, float, float, float]:
    return rect.as_tuple()
