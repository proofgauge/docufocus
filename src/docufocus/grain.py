"""Paper grain, fiber noise, and filmed-document texture."""

from __future__ import annotations

from functools import lru_cache

import numpy as np
from PIL import Image


@lru_cache(maxsize=8)
def _grain_tile(width: int, height: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    coarse = rng.normal(0.0, 1.0, (max(8, height // 3), max(8, width // 3))).astype(np.float32)
    coarse_norm = (coarse - coarse.min()) / (np.ptp(coarse) + 1e-6)
    coarse_img = Image.fromarray((coarse_norm * 255).astype(np.uint8))
    coarse_img = coarse_img.resize((width, height), Image.Resampling.BICUBIC)
    coarse_arr = np.asarray(coarse_img, dtype=np.float32) / 255.0 - 0.5
    fine = rng.normal(0.0, 1.0, (height, width)).astype(np.float32)
    fiber = rng.normal(0.0, 1.0, (height, max(4, width // 18))).astype(np.float32)
    fiber_norm = (fiber - fiber.min()) / (np.ptp(fiber) + 1e-6)
    fiber_img = Image.fromarray((fiber_norm * 255).astype(np.uint8))
    fiber_img = fiber_img.resize((width, height), Image.Resampling.BILINEAR)
    fiber_arr = np.asarray(fiber_img, dtype=np.float32) / 255.0 - 0.5
    tile = 0.55 * fine + 0.30 * coarse_arr * 2.2 + 0.22 * fiber_arr * 2.0
    return tile.astype(np.float32)


def apply_paper_grain(image: Image.Image, amount: float, frame_index: int) -> Image.Image:
    if amount <= 0.0:
        return image
    rgb = image if image.mode == "RGB" else image.convert("RGB")
    arr = np.asarray(rgb, dtype=np.float32)
    h, w = arr.shape[:2]
    tile = _grain_tile(w, h, 1923)
    shift_x = (frame_index * 3) % w
    shift_y = (frame_index * 5) % h
    noise = np.roll(np.roll(tile, shift_y, axis=0), shift_x, axis=1)
    luma = arr[:, :, 0] * 0.2126 + arr[:, :, 1] * 0.7152 + arr[:, :, 2] * 0.0722
    # Stronger grain in midtones, quieter in paper whites and crushed blacks.
    weight = 0.35 + 0.65 * (1.0 - np.abs(luma / 255.0 - 0.52) * 1.4)
    weight = np.clip(weight, 0.2, 1.0)
    delta = noise * (22.0 * amount) * weight
    out = arr + delta[:, :, None]
    # Tiny chroma speckle so the grain feels photographic rather than digital.
    chroma = noise * (4.5 * amount)
    out[:, :, 0] += chroma * 0.35
    out[:, :, 2] -= chroma * 0.25
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), mode="RGB")
