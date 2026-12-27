"""YAML/JSON storyboard model and loader."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from docufocus.camera import CameraPose, parse_pose
from docufocus.geometry import Rect, parse_rect


@dataclass
class Highlight:
    region: Rect
    start: float = 0.15
    duration: float = 0.9
    color: str | None = None


@dataclass
class Callout:
    kind: str
    region: Rect
    start: float = 0.35
    duration: float = 0.8


@dataclass
class Spotlight:
    region: Rect
    start: float = 0.0
    fade: float = 0.35
    dim: float | None = None


@dataclass
class Citation:
    source: str = ""
    year: str = ""
    archive: str = ""
    start: float = 0.2
    duration: float | None = None


@dataclass
class Shot:
    id: str
    duration: float
    camera_from: CameraPose
    camera_to: CameraPose
    easing: str = "cubic"
    highlights: list[Highlight] = field(default_factory=list)
    callouts: list[Callout] = field(default_factory=list)
    spotlight: Spotlight | None = None
    citation: Citation | None = None
    caption: str | None = None
    focus: Rect | None = None


@dataclass
class Storyboard:
    title: str
    shots: list[Shot]
    theme: str | None = None
    aspect: str | None = None
    fps: int | None = None
    grain: float | None = None
    vignette: float | None = None
    highlight_color: str | None = None
    font_scale: float | None = None
    source: str | None = None
    citation: Citation | None = None

    @property
    def duration(self) -> float:
        return sum(shot.duration for shot in self.shots)

    def scaled(self, duration: float) -> Storyboard:
        if duration <= 0:
            raise ValueError("duration must be positive")
        current = self.duration
        if current <= 0:
            raise ValueError("storyboard duration must be positive")
        factor = duration / current
        shots: list[Shot] = []
        for shot in self.shots:
            shots.append(
                Shot(
                    id=shot.id,
                    duration=shot.duration * factor,
                    camera_from=shot.camera_from,
                    camera_to=shot.camera_to,
                    easing=shot.easing,
                    highlights=[
                        Highlight(
                            region=h.region,
                            start=h.start * factor,
                            duration=h.duration * factor,
                            color=h.color,
                        )
                        for h in shot.highlights
                    ],
                    callouts=[
                        Callout(
                            kind=c.kind,
                            region=c.region,
                            start=c.start * factor,
                            duration=c.duration * factor,
                        )
                        for c in shot.callouts
                    ],
                    spotlight=(
                        Spotlight(
                            region=shot.spotlight.region,
                            start=shot.spotlight.start * factor,
                            fade=shot.spotlight.fade * factor,
                            dim=shot.spotlight.dim,
                        )
                        if shot.spotlight
                        else None
                    ),
                    citation=(
                        Citation(
                            source=shot.citation.source,
                            year=shot.citation.year,
                            archive=shot.citation.archive,
                            start=shot.citation.start * factor,
                            duration=(
                                None
                                if shot.citation.duration is None
                                else shot.citation.duration * factor
                            ),
                        )
                        if shot.citation
                        else None
                    ),
                    caption=shot.caption,
                    focus=shot.focus,
                )
            )
        return Storyboard(
            title=self.title,
            shots=shots,
            theme=self.theme,
            aspect=self.aspect,
            fps=self.fps,
            grain=self.grain,
            vignette=self.vignette,
            highlight_color=self.highlight_color,
            font_scale=self.font_scale,
            source=self.source,
            citation=self.citation,
        )


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def _parse_highlight(raw: Any) -> Highlight:
    if not isinstance(raw, dict):
        raise ValueError("highlight must be a mapping")
    region = parse_rect(raw.get("region", raw), "highlight.region")
    return Highlight(
        region=region,
        start=float(raw.get("start", 0.15)),
        duration=float(raw.get("duration", 0.9)),
        color=raw.get("color"),
    )


def _parse_callout(raw: Any) -> Callout:
    if not isinstance(raw, dict):
        raise ValueError("callout must be a mapping")
    kind = str(raw.get("kind", raw.get("type", "underline"))).strip().lower()
    if kind not in {"underline", "circle"}:
        raise ValueError(f"Unknown callout kind '{kind}'. Use underline or circle.")
    region = parse_rect(raw.get("region", raw), "callout.region")
    return Callout(
        kind=kind,
        region=region,
        start=float(raw.get("start", 0.35)),
        duration=float(raw.get("duration", 0.8)),
    )


def _parse_spotlight(raw: Any) -> Spotlight | None:
    if raw is None:
        return None
    if raw is False:
        return None
    if not isinstance(raw, dict):
        raise ValueError("spotlight must be a mapping")
    region = parse_rect(raw.get("region", raw), "spotlight.region")
    dim = raw.get("dim")
    return Spotlight(
        region=region,
        start=float(raw.get("start", 0.0)),
        fade=float(raw.get("fade", 0.35)),
        dim=None if dim is None else float(dim),
    )


def _parse_citation(raw: Any) -> Citation | None:
    if not raw:
        return None
    if isinstance(raw, str):
        return Citation(source=raw)
    if not isinstance(raw, dict):
        raise ValueError("citation must be a mapping or string")
    duration = raw.get("duration")
    return Citation(
        source=str(raw.get("source", "")),
        year=str(raw.get("year", "")),
        archive=str(raw.get("archive", "")),
        start=float(raw.get("start", 0.2)),
        duration=None if duration is None else float(duration),
    )


def _parse_shot(raw: Any, index: int, previous_to: CameraPose) -> Shot:
    if not isinstance(raw, dict):
        raise ValueError(f"shot {index} must be a mapping")
    camera = raw.get("camera") or {}
    if not isinstance(camera, dict):
        raise ValueError(f"shot {index} camera must be a mapping")
    pose_from = parse_pose(camera.get("from", raw.get("from")), previous_to)
    pose_to = parse_pose(camera.get("to", raw.get("to")), pose_from)
    duration = float(raw.get("duration", 3.0))
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError(f"shot {index} duration must be positive and finite")
    highlight_raw = raw.get("highlight", raw.get("highlights"))
    callout_raw = raw.get("callout", raw.get("callouts"))
    highlights = [_parse_highlight(item) for item in _as_list(highlight_raw)]
    callouts = [_parse_callout(item) for item in _as_list(callout_raw)]
    return Shot(
        id=str(raw.get("id", f"shot-{index + 1}")),
        duration=duration,
        camera_from=pose_from,
        camera_to=pose_to,
        easing=str(raw.get("easing", camera.get("easing", "cubic"))),
        highlights=highlights,
        callouts=callouts,
        spotlight=_parse_spotlight(raw.get("spotlight")),
        citation=_parse_citation(raw.get("citation")),
        caption=None if raw.get("caption") is None else str(raw.get("caption")),
        focus=None if raw.get("focus") is None else parse_rect(raw.get("focus"), "focus"),
    )


def parse_storyboard(data: Any) -> Storyboard:
    if not isinstance(data, dict):
        raise ValueError("storyboard root must be a mapping")
    raw_shots = data.get("shots")
    if not raw_shots:
        raise ValueError("storyboard must contain at least one shot")
    shots: list[Shot] = []
    previous = CameraPose()
    for index, raw in enumerate(raw_shots):
        shot = _parse_shot(raw, index, previous)
        shots.append(shot)
        previous = shot.camera_to
    fps = data.get("fps")
    return Storyboard(
        title=str(data.get("title", "DocuFocus")),
        shots=shots,
        theme=data.get("theme"),
        aspect=data.get("aspect"),
        fps=None if fps is None else int(fps),
        grain=None if data.get("grain") is None else float(data["grain"]),
        vignette=None if data.get("vignette") is None else float(data["vignette"]),
        highlight_color=data.get("highlight_color") or data.get("highlight-color"),
        font_scale=None if data.get("font_scale") is None else float(data["font_scale"]),
        source=data.get("source") or data.get("image"),
        citation=_parse_citation(data.get("citation")),
    )


def load_storyboard(path: str | Path) -> Storyboard:
    file_path = Path(path)
    if not file_path.is_file():
        raise FileNotFoundError(f"Storyboard not found: {file_path}")
    text = file_path.read_text(encoding="utf-8")
    suffix = file_path.suffix.lower()
    if suffix in {".yaml", ".yml"}:
        data = yaml.safe_load(text)
    elif suffix == ".json":
        data = json.loads(text)
    else:
        try:
            data = yaml.safe_load(text)
        except yaml.YAMLError:
            data = json.loads(text)
    return parse_storyboard(data)


def _rounded(value: float, digits: int = 5) -> float:
    return round(float(value), digits)


def storyboard_to_dict(board: Storyboard) -> dict[str, Any]:
    def pose(p: CameraPose) -> dict[str, float]:
        return {"x": _rounded(p.x), "y": _rounded(p.y), "zoom": _rounded(p.zoom)}

    shots = []
    for shot in board.shots:
        item: dict[str, Any] = {
            "id": shot.id,
            "duration": _rounded(shot.duration),
            "easing": shot.easing,
            "camera": {"from": pose(shot.camera_from), "to": pose(shot.camera_to)},
        }
        if shot.highlights:
            item["highlights"] = [
                {
                    "region": {
                        "x": _rounded(h.region.x),
                        "y": _rounded(h.region.y),
                        "w": _rounded(h.region.w),
                        "h": _rounded(h.region.h),
                    },
                    "start": _rounded(h.start),
                    "duration": _rounded(h.duration),
                    **({"color": h.color} if h.color else {}),
                }
                for h in shot.highlights
            ]
        if shot.callouts:
            item["callouts"] = [
                {
                    "kind": c.kind,
                    "region": {
                        "x": _rounded(c.region.x),
                        "y": _rounded(c.region.y),
                        "w": _rounded(c.region.w),
                        "h": _rounded(c.region.h),
                    },
                    "start": _rounded(c.start),
                    "duration": _rounded(c.duration),
                }
                for c in shot.callouts
            ]
        if shot.spotlight:
            item["spotlight"] = {
                "region": {
                    "x": _rounded(shot.spotlight.region.x),
                    "y": _rounded(shot.spotlight.region.y),
                    "w": _rounded(shot.spotlight.region.w),
                    "h": _rounded(shot.spotlight.region.h),
                },
                "start": _rounded(shot.spotlight.start),
                "fade": _rounded(shot.spotlight.fade),
            }
        if shot.citation:
            item["citation"] = {
                "source": shot.citation.source,
                "year": shot.citation.year,
                "archive": shot.citation.archive,
                "start": _rounded(shot.citation.start),
            }
        if shot.caption:
            item["caption"] = shot.caption
        if shot.focus:
            item["focus"] = {
                "x": _rounded(shot.focus.x),
                "y": _rounded(shot.focus.y),
                "w": _rounded(shot.focus.w),
                "h": _rounded(shot.focus.h),
            }
        shots.append(item)
    payload: dict[str, Any] = {"title": board.title, "shots": shots}
    if board.theme:
        payload["theme"] = board.theme
    if board.source:
        payload["source"] = board.source
    return payload
