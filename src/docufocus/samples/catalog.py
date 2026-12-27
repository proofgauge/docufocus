"""Preset registry and landmark-driven default storyboards."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter, ImageOps

from docufocus.camera import CameraPose
from docufocus.geometry import Rect
from docufocus.samples.blueprint import generate_blueprint
from docufocus.samples.common import SampleAsset
from docufocus.samples.newspaper import generate_newspaper
from docufocus.samples.parchment import generate_parchment
from docufocus.storyboard import Callout, Citation, Highlight, Shot, Spotlight, Storyboard

PRESETS = ("newspaper", "manuscript", "blueprint")

_ALIASES = {
    "newspaper": "newspaper",
    "clipping": "newspaper",
    "manuscript": "manuscript",
    "parchment": "manuscript",
    "blueprint": "blueprint",
    "diagram": "blueprint",
}


def list_presets() -> tuple[str, ...]:
    return PRESETS


def resolve_preset(name: str) -> str:
    key = name.strip().lower()
    if key not in _ALIASES:
        known = ", ".join(PRESETS)
        raise ValueError(f"Unknown preset '{name}'. Choose one of: {known}")
    return _ALIASES[key]


@lru_cache(maxsize=8)
def generate_preset(name: str) -> SampleAsset:
    key = resolve_preset(name)
    if key == "newspaper":
        return generate_newspaper()
    if key == "manuscript":
        return generate_parchment()
    return generate_blueprint()


def _window_score(gray: Image.Image, x: int, y: int, w: int, h: int) -> float:
    tile = np.asarray(gray, dtype=np.float32)[y : y + h, x : x + w]
    if tile.size == 0:
        return 0.0
    return float(tile.std() + 0.35 * np.abs(np.diff(tile, axis=1)).mean())


def _smooth(values: np.ndarray) -> np.ndarray:
    kernel = np.array([1.0, 2.0, 3.0, 2.0, 1.0], dtype=np.float32)
    kernel /= kernel.sum()
    return np.convolve(values.astype(np.float32), kernel, mode="same")


def _ink_mask(gray: np.ndarray) -> np.ndarray:
    median = float(np.median(gray))
    deviation = np.abs(gray - median)
    threshold = max(18.0, float(np.percentile(deviation, 78)))
    mask = deviation > threshold
    height, width = mask.shape
    border_x = max(2, int(width * 0.035))
    border_y = max(2, int(height * 0.025))
    mask[:border_y, :] = False
    mask[-border_y:, :] = False
    mask[:, :border_x] = False
    mask[:, -border_x:] = False
    return mask


def _row_bands(mask: np.ndarray) -> list[tuple[int, int, float]]:
    row = _smooth(mask.mean(axis=1))
    threshold = max(0.04, float(np.percentile(row, 64)))
    active = row > threshold
    bands: list[tuple[int, int, float]] = []
    y = 0
    height = mask.shape[0]
    while y < height:
        if not active[y]:
            y += 1
            continue
        y0 = y
        while y < height and active[y]:
            y += 1
        if y - y0 >= 2:
            bands.append((y0, y, float(row[y0:y].mean())))
    return bands


def _band_rect(
    mask: np.ndarray,
    y0: int,
    y1: int,
    pad_x: float,
    pad_y: float,
    *,
    prefer_run: bool = False,
) -> Rect:
    height, width = mask.shape
    column = _smooth(mask[y0:y1].mean(axis=0))
    peak = float(column.max()) if column.size else 0.0
    if peak < 0.04:
        x0, x1 = 0.06, 0.94
    else:
        hits = np.where(column > max(0.06, peak * 0.28))[0]
        if hits.size == 0:
            x0, x1 = 0.06, 0.94
        else:
            x0 = max(0, int(hits[0]) - 2) / width
            x1 = min(width, int(hits[-1]) + 3) / width
            if prefer_run and (x1 - x0) > 0.55:
                run = _densest_run(column, max(0.06, peak * 0.28))
                if run is not None:
                    x0 = max(0, run[0] - 2) / width
                    x1 = min(width, run[1] + 3) / width
    top = max(0.0, y0 / height - pad_y)
    bottom = min(1.0, y1 / height + pad_y)
    left = max(0.02, x0 - pad_x)
    right = min(0.98, x1 + pad_x)
    return Rect(left, top, max(0.08, right - left), max(0.018, bottom - top)).clamp()


def _densest_run(column: np.ndarray, threshold: float) -> tuple[int, int] | None:
    active = column > threshold
    best: tuple[float, int, int] | None = None
    x = 0
    width = column.size
    while x < width:
        if not active[x]:
            x += 1
            continue
        x0 = x
        mass = 0.0
        while x < width and active[x]:
            mass += float(column[x])
            x += 1
        if best is None or mass > best[0]:
            best = (mass, x0, x)
    if best is None:
        return None
    return best[1], best[2]


def _dilate_mask(mask: np.ndarray, radius: int = 1) -> np.ndarray:
    image = Image.fromarray(mask.astype(np.uint8) * 255)
    return np.asarray(image.filter(ImageFilter.MaxFilter(radius * 2 + 1))) > 0


def _grow_vertical(mask: np.ndarray, rect: Rect, max_h: float = 0.38) -> Rect:
    """Expand a seed band through a plate, seal, or painted motif."""
    height, width = mask.shape
    x0 = max(0, int(rect.x * width))
    x1 = min(width, int(np.ceil((rect.x + rect.w) * width)))
    y0 = max(0, int(rect.y * height))
    y1 = min(height, int(np.ceil((rect.y + rect.h) * height)))
    if x1 <= x0 or y1 <= y0:
        return rect

    def density(ya: int, yb: int) -> float:
        tile = mask[max(0, ya) : min(height, yb), x0:x1]
        return float(tile.mean()) if tile.size else 0.0

    seed = density(y0, y1)
    threshold = max(0.20, seed * 0.38)
    while y0 > 1 and (y1 - (y0 - 1)) / height <= max_h and density(y0 - 1, y0 + 1) >= threshold:
        y0 -= 1
    while (
        y1 < height - 1
        and ((y1 + 1) - y0) / height <= max_h
        and density(y1 - 1, y1 + 1) >= threshold
    ):
        y1 += 1
    pad_x, pad_y = 0.012, 0.010
    top = max(0.02, y0 / height - pad_y)
    bottom = min(0.98, y1 / height + pad_y)
    left = max(0.02, rect.x - pad_x)
    right = min(0.98, rect.x + rect.w + pad_x)
    return Rect(left, top, max(0.08, right - left), max(0.04, bottom - top)).clamp()


def _detail_score(mask: np.ndarray, rect: Rect) -> float:
    height, width = mask.shape
    x0 = max(0, int(rect.x * width))
    x1 = min(width, int(np.ceil((rect.x + rect.w) * width)))
    y0 = max(0, int(rect.y * height))
    y1 = min(height, int(np.ceil((rect.y + rect.h) * height)))
    tile = mask[y0:y1, x0:x1]
    fill = float(tile.mean()) if tile.size else 0.0
    return fill * min(rect.w, 0.38) * min(rect.h, 0.30)


def _overlap(a: Rect, b: Rect) -> float:
    x0 = max(a.x, b.x)
    y0 = max(a.y, b.y)
    x1 = min(a.x + a.w, b.x + b.w)
    y1 = min(a.y + a.h, b.y + b.h)
    if x1 <= x0 or y1 <= y0:
        return 0.0
    inter = (x1 - x0) * (y1 - y0)
    union = a.w * a.h + b.w * b.h - inter
    return inter / union if union > 0 else 0.0


def content_landmarks(image: Image.Image) -> dict[str, Rect]:
    """Pick focal windows from local contrast so user plates are not generic crops."""
    preview = image.convert("L")
    preview.thumbnail((360, 360), Image.Resampling.BILINEAR)
    pw, ph = preview.size
    fallback = {
        "full": Rect(0.04, 0.04, 0.92, 0.92),
        "upper": Rect(0.10, 0.08, 0.80, 0.18),
        "center": Rect(0.22, 0.36, 0.56, 0.22),
        "detail": Rect(0.58, 0.58, 0.26, 0.22),
    }
    if pw < 16 or ph < 16:
        return fallback

    def best_window(
        win_w: int,
        win_h: int,
        y0: int,
        y1: int,
        avoid: Rect | None = None,
    ) -> Rect:
        win_w = max(8, min(win_w, pw))
        win_h = max(8, min(win_h, ph))
        best = (-1.0, 0, 0)
        step_x = max(4, win_w // 5)
        step_y = max(4, win_h // 5)
        top = max(0, min(y0, ph - win_h))
        bottom = max(top, min(y1, ph - win_h))
        for y in range(top, bottom + 1, step_y):
            for x in range(0, pw - win_w + 1, step_x):
                score = _window_score(preview, x, y, win_w, win_h)
                if avoid is not None:
                    candidate = Rect(x / pw, y / ph, win_w / pw, win_h / ph)
                    score *= 1.0 - 0.72 * _overlap(candidate, avoid)
                if score > best[0]:
                    best = (score, x, y)
        _, x, y = best
        return Rect(x / pw, y / ph, win_w / pw, win_h / ph).clamp()

    gray = np.asarray(preview, dtype=np.float32)
    mask = _ink_mask(gray)
    bands = _row_bands(mask)
    upper = best_window(int(pw * 0.72), int(ph * 0.16), 0, int(ph * 0.28))
    if bands:
        ranked: list[tuple[float, Rect]] = []
        for min_h, max_h in ((0.016, 0.08), (0.016, 0.16)):
            ranked.clear()
            for y0, y1, ink in bands:
                cy = ((y0 + y1) * 0.5) / ph
                height = (y1 - y0) / ph
                if cy < 0.04 or cy > 0.36 or height < min_h or height > max_h:
                    continue
                rect = _band_rect(mask, y0, y1, pad_x=0.018, pad_y=0.006)
                width_weight = 1.15 if rect.w >= 0.45 else 0.8
                top_bias = 1.22 - 0.45 * cy
                ranked.append(
                    (ink * min(rect.w, 0.92) * height * width_weight * top_bias, rect)
                )
            if ranked:
                break
        if ranked:
            ranked.sort(key=lambda item: item[0], reverse=True)
            upper = ranked[0][1]

    detail = best_window(
        int(pw * 0.28),
        int(ph * 0.16),
        int(ph * 0.16),
        int(ph * 0.80),
        avoid=upper,
    )
    grown_mask = _dilate_mask(mask, 1)
    compact: list[Rect] = []
    for y0, y1, _ink in bands:
        cy = ((y0 + y1) * 0.5) / ph
        band_h = (y1 - y0) / ph
        if not (0.10 <= cy <= 0.88 and 0.035 <= band_h <= 0.36):
            continue
        seed = _band_rect(mask, y0, y1, pad_x=0.014, pad_y=0.008, prefer_run=True)
        motif = _grow_vertical(grown_mask, seed)
        if motif.w <= 0.50 and 0.07 <= motif.h <= 0.42 and _overlap(motif, upper) < 0.22:
            compact.append(motif)
    if compact:
        compact.sort(key=lambda rect: _detail_score(mask, rect), reverse=True)
        # Prefer a compact plate, seal, or painted motif over a full text line.
        detail = compact[0]

    center = best_window(
        int(pw * 0.46),
        int(ph * 0.22),
        int(ph * 0.28),
        int(ph * 0.68),
        avoid=upper,
    )
    mid_bands = [
        _band_rect(mask, y0, y1, pad_x=0.016, pad_y=0.008, prefer_run=True)
        for y0, y1, _ink in bands
        if 0.34 <= ((y0 + y1) * 0.5) / ph <= 0.70 and (y1 - y0) / ph <= 0.06
    ]
    mid_bands = [rect for rect in mid_bands if _overlap(rect, detail) < 0.35]
    if mid_bands:
        mid_bands.sort(key=lambda rect: abs(rect.cy - 0.50))
        center = mid_bands[0]

    if upper.w <= 0 or center.w <= 0 or detail.w <= 0:
        return fallback
    return {
        "full": Rect(0.04, 0.04, 0.92, 0.92),
        "upper": upper,
        "center": center,
        "detail": detail,
    }


def load_user_image(path: str | Path) -> SampleAsset:
    file_path = Path(path)
    if not file_path.is_file():
        raise FileNotFoundError(f"Image not found: {file_path}")
    with Image.open(file_path) as original:
        image = ImageOps.exif_transpose(original).convert("RGB")
    w, h = image.size
    if w < 8 or h < 8:
        raise ValueError("Image is too small to animate")
    return SampleAsset(
        name="user",
        image=image,
        landmarks=content_landmarks(image),
        citation_source=file_path.stem.replace("_", " ").replace("-", " "),
        citation_year="",
        citation_archive="User archive",
        title=file_path.stem,
    )


def _pose_for(region: Rect, zoom: float) -> CameraPose:
    return CameraPose(region.cx, region.cy, zoom).clamped()


def default_storyboard(asset: SampleAsset) -> Storyboard:
    marks = asset.landmarks
    citation = Citation(
        source=asset.citation_source,
        year=asset.citation_year,
        archive=asset.citation_archive,
        start=0.25,
    )
    if asset.name == "newspaper":
        headline = marks["headline"]
        plate = marks["plate"]
        column = marks["column"]
        shots = [
            Shot(
                id="establish",
                duration=2.6,
                camera_from=CameraPose(0.50, 0.11, 1.04),
                camera_to=_pose_for(headline, 1.08),
                focus=headline,
                citation=citation,
                caption="The Evening Ledger, 8 November 1923.",
            ),
            Shot(
                id="headline",
                duration=3.2,
                camera_from=_pose_for(headline, 1.08),
                camera_to=_pose_for(headline, 1.22),
                highlights=[Highlight(headline.inset(0.01, 0.004), start=0.28, duration=1.05)],
                callouts=[
                    Callout("underline", headline.inset(0.01, 0.0), start=1.15, duration=0.85)
                ],
                spotlight=Spotlight(headline.inset(-0.02, -0.02), start=0.18, fade=0.4),
                citation=citation,
                caption="Harbor light restored after the autumn gale.",
            ),
            Shot(
                id="plate",
                duration=3.0,
                camera_from=_pose_for(headline, 1.22),
                camera_to=_pose_for(plate, 2.15),
                callouts=[Callout("circle", plate.inset(0.01, 0.01), start=1.55, duration=0.85)],
                spotlight=Spotlight(plate, start=1.35, fade=0.3),
                citation=citation,
                caption="The north light, photographed at dusk.",
            ),
            Shot(
                id="column",
                duration=2.8,
                camera_from=_pose_for(plate, 2.15),
                camera_to=_pose_for(column, 2.05),
                highlights=[Highlight(column, start=1.15, duration=0.85)],
                callouts=[Callout("underline", column, start=1.85, duration=0.7)],
                citation=citation,
                caption="Keepers reported the lens unharmed.",
            ),
        ]
    elif asset.name == "manuscript":
        heading = marks["heading"]
        first = marks["first-line"]
        lens = marks["lens-line"]
        seal = marks["seal"]
        shots = [
            Shot(
                id="leaf",
                duration=2.5,
                camera_from=CameraPose(0.42, 0.16, 1.10),
                camera_to=_pose_for(heading, 1.28),
                focus=marks["opening"],
                citation=citation,
                caption="A note of the north light.",
            ),
            Shot(
                id="heading",
                duration=3.0,
                camera_from=_pose_for(heading, 1.38),
                camera_to=_pose_for(heading, 1.95),
                highlights=[Highlight(first, start=0.32, duration=0.95)],
                callouts=[Callout("underline", first, start=1.15, duration=0.75)],
                spotlight=Spotlight(heading.inset(-0.04, -0.06), start=0.2, fade=0.4),
                citation=citation,
                caption="Set down for the reading room.",
                focus=marks["opening"],
            ),
            Shot(
                id="lens",
                duration=2.8,
                camera_from=_pose_for(heading, 1.7),
                camera_to=_pose_for(lens, 1.72),
                highlights=[Highlight(lens, start=1.25, duration=0.75)],
                callouts=[Callout("underline", lens, start=1.85, duration=0.65)],
                citation=citation,
                caption="The great lens stood unbroken.",
                focus=Rect(
                    0.07,
                    max(0.0, lens.y - 0.07),
                    0.68,
                    0.16,
                ),
            ),
            Shot(
                id="seal",
                duration=2.6,
                camera_from=_pose_for(lens, 2.2),
                camera_to=_pose_for(seal, 2.3),
                callouts=[Callout("circle", seal, start=1.25, duration=0.8)],
                spotlight=Spotlight(seal, start=1.1, fade=0.3),
                citation=citation,
                caption="Reading room seal, folio 7.",
            ),
        ]
    elif asset.name == "blueprint":
        drum = marks["drum"]
        lamp = marks["lamp"]
        lamp_house = marks.get("lamp-house", lamp)
        titleblock = marks["titleblock"]
        title = marks["title"]
        shots = [
            Shot(
                id="sheet",
                duration=2.5,
                camera_from=CameraPose(0.50, 0.50, 1.00),
                camera_to=_pose_for(drum, 1.18),
                citation=citation,
                caption="General arrangement DF-1923-07.",
            ),
            Shot(
                id="drum",
                duration=3.0,
                camera_from=_pose_for(drum, 1.22),
                camera_to=_pose_for(drum, 1.95),
                callouts=[Callout("circle", drum, start=1.35, duration=0.9)],
                spotlight=Spotlight(drum, start=1.2, fade=0.3),
                citation=citation,
                caption="Plan of the winch drum.",
            ),
            Shot(
                id="lamp",
                duration=2.8,
                camera_from=_pose_for(drum, 1.95),
                camera_to=_pose_for(lamp, 2.25),
                callouts=[Callout("circle", lamp, start=1.25, duration=0.8)],
                highlights=[Highlight(lamp_house, start=1.15, duration=0.7)],
                citation=citation,
                caption="Lamp housing, elevation.",
            ),
            Shot(
                id="titleblock",
                duration=2.7,
                camera_from=_pose_for(lamp, 2.25),
                camera_to=_pose_for(titleblock, 1.9),
                highlights=[Highlight(title.inset(0.004, 0.002), start=1.15, duration=0.8)],
                callouts=[Callout("underline", title, start=1.75, duration=0.6)],
                focus=titleblock,
                citation=citation,
                caption="Lowhaven yard, 8 November 1923.",
            ),
        ]
    else:
        upper = marks["upper"]
        center = marks["center"]
        detail = marks["detail"]
        tall = asset.image.size[1] >= asset.image.size[0] * 0.95
        if tall:
            opening = Rect(0.03, 0.02, 0.94, min(0.52, max(0.38, upper.y + upper.h + 0.20)))
            establish_from = CameraPose(0.50, 0.16, 1.02)
            establish_to = CameraPose(0.50, max(0.18, upper.cy), 1.06)
            focus_from = CameraPose(0.50, max(0.18, upper.cy), 1.08)
        else:
            opening = marks["full"]
            establish_from = CameraPose(0.50, 0.50, 1.00)
            establish_to = CameraPose(upper.cx, upper.cy, 1.08)
            focus_from = CameraPose(0.50, 0.48, 1.10)
        shots = [
            Shot(
                id="establish",
                duration=2.6,
                camera_from=establish_from,
                camera_to=establish_to,
                focus=opening,
                citation=citation,
                caption=asset.title,
            ),
            Shot(
                id="focus",
                duration=3.2,
                camera_from=focus_from,
                camera_to=_pose_for(upper, 1.28),
                highlights=[Highlight(upper.inset(0.004, 0.0), start=0.95, duration=0.9)],
                callouts=[Callout("underline", upper, start=1.7, duration=0.7)],
                spotlight=Spotlight(upper.inset(-0.02, -0.03), start=0.85, fade=0.35),
                citation=citation,
                focus=upper,
            ),
            Shot(
                id="detail",
                duration=3.0,
                camera_from=_pose_for(upper, 1.28),
                camera_to=_pose_for(detail, 1.85),
                callouts=[Callout("circle", detail, start=1.35, duration=0.8)],
                spotlight=Spotlight(detail, start=1.2, fade=0.3),
                citation=citation,
                focus=detail,
            ),
            Shot(
                id="center",
                duration=2.6,
                camera_from=_pose_for(detail, 1.85),
                camera_to=_pose_for(center, 1.45),
                highlights=[Highlight(center, start=1.05, duration=0.75)],
                citation=citation,
                focus=center,
            ),
        ]
    return Storyboard(title=asset.title, shots=shots, citation=citation, source=asset.name)
