"""Theme color grading and finishing."""

from __future__ import annotations

import numpy as np
from PIL import Image

from docufocus.themes import Theme


def _to_array(image: Image.Image) -> np.ndarray:
    rgb = image if image.mode == "RGB" else image.convert("RGB")
    return np.asarray(rgb, dtype=np.float32)


def apply_theme_grade(image: Image.Image, theme: Theme) -> Image.Image:
    arr = _to_array(image)
    luma = arr[:, :, 0] * 0.2126 + arr[:, :, 1] * 0.7152 + arr[:, :, 2] * 0.0722
    sat = theme.saturation
    arr = luma[:, :, None] + (arr - luma[:, :, None]) * sat

    contrast = theme.contrast
    arr = (arr - 127.5) * contrast + 127.5

    if theme.warmth:
        arr[:, :, 0] += 18.0 * theme.warmth
        arr[:, :, 2] -= 16.0 * theme.warmth

    if theme.crush:
        arr = arr * (1.0 - theme.crush) + theme.crush * np.array(theme.shadow, dtype=np.float32)

    arr = np.clip(arr, 0, 255).astype(np.uint8)
    return Image.fromarray(arr, mode="RGB")


def apply_global_vignette(
    image: Image.Image, amount: float, shadow: tuple[int, int, int]
) -> Image.Image:
    if amount <= 0.0:
        return image
    arr = _to_array(image)
    h, w = arr.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w]
    nx = (xx / max(w - 1, 1) - 0.5) * 2.0
    ny = (yy / max(h - 1, 1) - 0.5) * 2.0
    radius = np.sqrt(nx * nx * 0.92 + ny * ny)
    mask = np.clip((radius - 0.42) / 0.78, 0.0, 1.0) ** 1.35
    shade = np.array(shadow, dtype=np.float32)
    mix = (mask * amount)[:, :, None]
    out = arr * (1.0 - mix) + shade * mix
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), mode="RGB")
