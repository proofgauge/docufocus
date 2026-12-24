"""Sub-pixel Ken Burns camera: cover-fit crop, cubic interpolation, micro-jitter."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageFilter

from docufocus.easing import lerp, resolve_easing


@dataclass(frozen=True)
class CameraPose:
    x: float = 0.5
    y: float = 0.5
    zoom: float = 1.0

    def clamped(self) -> CameraPose:
        # Window bounds depend on cover-fit and output aspect, so x/y are
        # clamped later in crop_window. Only zoom is limited here.
        zoom = max(1.0, float(self.zoom))
        x = min(max(float(self.x), 0.0), 1.0)
        y = min(max(float(self.y), 0.0), 1.0)
        return CameraPose(x, y, zoom)


@dataclass(frozen=True)
class CropWindow:
    left: float
    top: float
    width: float
    height: float
    src_w: int
    src_h: int
    out_w: int
    out_h: int

    def source_to_output(self, sx: float, sy: float) -> tuple[float, float]:
        ox = (sx - self.left) / self.width * self.out_w
        oy = (sy - self.top) / self.height * self.out_h
        return ox, oy

    def norm_rect_to_output(
        self, x: float, y: float, w: float, h: float
    ) -> tuple[float, float, float, float]:
        x0, y0 = self.source_to_output(x * self.src_w, y * self.src_h)
        x1, y1 = self.source_to_output((x + w) * self.src_w, (y + h) * self.src_h)
        return x0, y0, x1 - x0, y1 - y0


def parse_pose(value: object, fallback: CameraPose | None = None) -> CameraPose:
    base = fallback or CameraPose()
    if value is None:
        return base.clamped()
    if isinstance(value, CameraPose):
        return value.clamped()
    if not isinstance(value, dict):
        raise ValueError(f"Camera pose must be a mapping, got {value!r}")
    return CameraPose(
        float(value.get("x", base.x)),
        float(value.get("y", base.y)),
        float(value.get("zoom", base.zoom)),
    ).clamped()


def interpolate_pose(start: CameraPose, end: CameraPose, t: float, easing: str) -> CameraPose:
    curve = resolve_easing(easing)
    u = curve(t)
    a = start.clamped()
    b = end.clamped()
    return CameraPose(
        lerp(a.x, b.x, u),
        lerp(a.y, b.y, u),
        lerp(a.zoom, b.zoom, u),
    ).clamped()


def cover_scale(src_w: int, src_h: int, out_w: int, out_h: int) -> float:
    return max(out_w / src_w, out_h / src_h)


def contain_scale(src_w: int, src_h: int, out_w: int, out_h: int) -> float:
    return min(out_w / src_w, out_h / src_h)


def fit_scale(src_w: int, src_h: int, out_w: int, out_h: int) -> float:
    """Cover tall pages; keep full width or the whole sheet when that stays readable."""
    src_aspect = src_w / float(src_h)
    out_aspect = out_w / float(out_h)
    if out_h > out_w and src_aspect > out_aspect:
        return out_w / float(src_w)
    # Landscape drawings and paintings on a wider 16:9 frame: show the plate whole.
    if out_w >= out_h and src_aspect >= 1.15 and src_aspect < out_aspect:
        return contain_scale(src_w, src_h, out_w, out_h)
    return cover_scale(src_w, src_h, out_w, out_h)


def crop_window(
    pose: CameraPose,
    src_w: int,
    src_h: int,
    out_w: int,
    out_h: int,
    jitter: tuple[float, float] = (0.0, 0.0),
) -> CropWindow:
    pose = pose.clamped()
    scale = fit_scale(src_w, src_h, out_w, out_h)
    # Keep the crop aspect locked to the output so sampling never stretches.
    vis_w = out_w / (scale * pose.zoom)
    vis_h = out_h / (scale * pose.zoom)
    cx = pose.x * src_w + jitter[0]
    cy = pose.y * src_h + jitter[1]
    left = cx - vis_w / 2.0
    top = cy - vis_h / 2.0
    left = (
        min(max(left, 0.0), src_w - vis_w) if vis_w <= src_w else (src_w - vis_w) / 2.0
    )
    top = min(max(top, 0.0), src_h - vis_h) if vis_h <= src_h else (src_h - vis_h) / 2.0
    return CropWindow(left, top, vis_w, vis_h, src_w, src_h, out_w, out_h)


def micro_jitter(time_s: float, amount: float) -> tuple[float, float]:
    if amount <= 0.0:
        return (0.0, 0.0)
    jx = amount * (0.62 * math.sin(time_s * 17.3) + 0.28 * math.sin(time_s * 41.7 + 0.4))
    jy = amount * (0.58 * math.cos(time_s * 13.9 + 0.7) + 0.26 * math.sin(time_s * 37.1))
    return (jx, jy)


def window_letterboxed(window: CropWindow) -> bool:
    return (
        window.left < -0.5
        or window.top < -0.5
        or window.left + window.width > window.src_w + 0.5
        or window.top + window.height > window.src_h + 0.5
    )


def letterbox_backdrop(image: Image.Image, out_w: int, out_h: int) -> Image.Image:
    """Cover-fill empty bars with a darkened, blurred enlargement of the source."""
    src = image if image.mode == "RGB" else image.convert("RGB")
    scale = max(out_w / src.width, out_h / src.height)
    nw = max(out_w, int(round(src.width * scale)))
    nh = max(out_h, int(round(src.height * scale)))
    cover = src.resize((nw, nh), Image.Resampling.LANCZOS)
    left = max(0, (nw - out_w) // 2)
    top = max(0, (nh - out_h) // 2)
    cover = cover.crop((left, top, left + out_w, top + out_h))
    radius = max(10.0, min(out_w, out_h) / 28.0)
    cover = cover.filter(ImageFilter.GaussianBlur(radius=radius))
    arr = np.asarray(cover, dtype=np.float32)
    luma = arr[:, :, 0] * 0.2126 + arr[:, :, 1] * 0.7152 + arr[:, :, 2] * 0.0722
    arr = luma[:, :, None] * 0.38 + arr * 0.20
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB")


def sample_camera(image: Image.Image, window: CropWindow) -> Image.Image:
    """Affine-sample the source with bicubic filtering at sub-pixel offsets."""
    src = image if image.mode == "RGB" else image.convert("RGB")
    a = window.width / window.out_w
    e = window.height / window.out_h
    sampled = src.transform(
        (window.out_w, window.out_h),
        Image.Transform.AFFINE,
        (a, 0.0, window.left, 0.0, e, window.top),
        resample=Image.Resampling.BICUBIC,
        fillcolor=(12, 10, 8),
    )
    if not window_letterboxed(window):
        return sampled
    backdrop = letterbox_backdrop(src, window.out_w, window.out_h)
    yy, xx = np.mgrid[0 : window.out_h, 0 : window.out_w]
    sx = window.left + (xx + 0.5) * a
    sy = window.top + (yy + 0.5) * e
    valid = (sx >= 0.0) & (sx < window.src_w) & (sy >= 0.0) & (sy < window.src_h)
    mask = Image.fromarray((valid.astype(np.uint8) * 255), mode="L")
    mask = mask.filter(ImageFilter.GaussianBlur(radius=0.7))
    return Image.composite(sampled, backdrop, mask)
