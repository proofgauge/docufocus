"""Resolved render project: source, storyboard, theme, and finishing controls."""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from pathlib import Path

from PIL import Image

from docufocus.framing import fit_storyboard
from docufocus.samples.catalog import default_storyboard, generate_preset, load_user_image
from docufocus.storyboard import Storyboard, load_storyboard
from docufocus.themes import Theme, get_theme, parse_hex_color

ASPECTS = {
    "16:9": (16, 9),
    "9:16": (9, 16),
}


@dataclass
class RenderSettings:
    theme: str | None = None
    aspect: str | None = None
    fps: int | None = None
    duration: float | None = None
    grain: float | None = None
    vignette: float | None = None
    highlight_color: str | None = None
    font_scale: float = 1.0
    width: int | None = None
    jitter: float = 0.55
    audio: str | None = None
    export_srt: bool = False


@dataclass
class Project:
    source: Image.Image
    storyboard: Storyboard
    settings: RenderSettings
    theme: Theme
    highlight_rgb: tuple[int, int, int]
    source_label: str
    # Retain file origins only in memory, outside the frame receipt and storyboard.
    input_paths: tuple[Path, ...] = field(default=(), repr=False, compare=False)

    @property
    def duration(self) -> float:
        if self.settings.duration:
            return float(self.settings.duration)
        return self.storyboard.duration

    @property
    def fps(self) -> int:
        return int(self.settings.fps or 24)

    @property
    def grain(self) -> float:
        if self.settings.grain is not None:
            return float(self.settings.grain)
        if self.storyboard.grain is not None:
            return float(self.storyboard.grain)
        return self.theme.grain

    @property
    def vignette(self) -> float:
        if self.settings.vignette is not None:
            return float(self.settings.vignette)
        if self.storyboard.vignette is not None:
            return float(self.storyboard.vignette)
        return self.theme.vignette

    @property
    def font_scale(self) -> float:
        if self.storyboard.font_scale is not None and self.settings.font_scale == 1.0:
            return float(self.storyboard.font_scale)
        return float(self.settings.font_scale)

    def frame_size(self) -> tuple[int, int]:
        aspect = self.settings.aspect or "16:9"
        if aspect not in ASPECTS:
            raise ValueError("aspect must be 16:9 or 9:16")
        aw, ah = ASPECTS[aspect]
        if self.settings.width:
            width = int(self.settings.width)
        else:
            width = 1280 if aspect == "16:9" else 720
        height = int(round(width * ah / aw))
        width -= width % 2
        height -= height % 2
        return max(width, 2), max(height, 2)

    def timeline(self) -> Storyboard:
        board = self.storyboard
        if self.settings.duration:
            board = board.scaled(float(self.settings.duration))
        return board


def even_size(width: int, height: int) -> tuple[int, int]:
    return width - width % 2, height - height % 2


def build_project(
    *,
    preset: str | None = None,
    image: str | Path | None = None,
    storyboard: str | Path | Storyboard | None = None,
    settings: RenderSettings | None = None,
) -> Project:
    settings = settings or RenderSettings()
    if settings.duration is not None and (
        settings.duration <= 0 or not math.isfinite(settings.duration)
    ):
        raise ValueError("Duration must be positive and finite")
    if settings.width is not None and settings.width < 2:
        raise ValueError("Width must be at least two pixels")
    inputs: list[Path] = []
    asset = None
    board: Storyboard | None = None

    if isinstance(storyboard, Storyboard):
        board = storyboard
    elif storyboard:
        board = load_storyboard(storyboard)
        inputs.append(Path(storyboard).absolute())

    if image:
        asset = load_user_image(image)
        inputs.append(Path(image).absolute())
    elif preset:
        asset = generate_preset(preset)
    elif board and board.source and board.source not in {"user"}:
        try:
            asset = generate_preset(board.source)
        except ValueError:
            source_path = Path(board.source)
            if source_path.is_file():
                asset = load_user_image(source_path)
                inputs.append(source_path.absolute())
            else:
                raise FileNotFoundError(
                    f"Storyboard source '{board.source}' is neither a preset nor a file"
                ) from None
    else:
        asset = generate_preset("newspaper")

    if board is None:
        board = default_storyboard(asset)

    theme_name = settings.theme or board.theme or "archival-warm"
    theme = get_theme(theme_name)

    aspect = settings.aspect or board.aspect or "16:9"
    fps = settings.fps if settings.fps is not None else board.fps
    if fps is None:
        fps = 24
    if not isinstance(fps, int) or fps <= 0:
        raise ValueError("Frame rate must be a positive integer")
    settings = replace(settings, aspect=aspect, fps=fps, theme=theme_name)

    highlight = settings.highlight_color or board.highlight_color
    highlight_rgb = parse_hex_color(highlight) if highlight else theme.highlight

    project = Project(
        source=asset.image,
        storyboard=board,
        settings=settings,
        theme=theme,
        highlight_rgb=highlight_rgb,
        source_label=asset.name,
        input_paths=tuple(inputs),
    )
    # Fit authored and generated boards alike so 9:16 masters keep readable width.
    project.storyboard = fit_storyboard(board, asset.image.size, project.frame_size())
    return project
