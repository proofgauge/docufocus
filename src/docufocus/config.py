"""CLI and file-based configuration merge."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from docufocus.project import RenderSettings


@dataclass
class AppConfig:
    preset: str | None = "newspaper"
    storyboard: str | None = None
    image: str | None = None
    output: str = "docufocus-out.mp4"
    frames_dir: str | None = None
    settings: RenderSettings | None = None
    config_path: str | None = None

    def resolved_settings(self) -> RenderSettings:
        return self.settings or RenderSettings()


def load_config_file(path: str | Path) -> dict[str, Any]:
    file_path = Path(path)
    if not file_path.is_file():
        raise FileNotFoundError(f"Config not found: {file_path}")
    text = file_path.read_text(encoding="utf-8")
    suffix = file_path.suffix.lower()
    if suffix in {".yaml", ".yml"}:
        data = yaml.safe_load(text) or {}
    elif suffix == ".json":
        data = json.loads(text)
    else:
        data = yaml.safe_load(text) or {}
    if not isinstance(data, dict):
        raise ValueError("config file must contain a mapping")
    return data


def _pick(cli_value: Any, file_data: dict[str, Any], key: str, default: Any = None) -> Any:
    if cli_value is not None:
        return cli_value
    if key in file_data and file_data[key] is not None:
        return file_data[key]
    alt = key.replace("_", "-")
    if alt in file_data and file_data[alt] is not None:
        return file_data[alt]
    return default


def merge_config(cli: dict[str, Any], file_data: dict[str, Any] | None = None) -> AppConfig:
    data = file_data or {}
    theme = _pick(cli.get("theme"), data, "theme", None)
    aspect = _pick(cli.get("aspect"), data, "aspect", None)
    fps = _pick(cli.get("fps"), data, "fps", None)
    export_srt = _pick(cli.get("export_srt"), data, "export_srt", False)
    if isinstance(export_srt, str) and export_srt.lower() in {"true", "false"}:
        export_srt = export_srt.lower() == "true"
    if not isinstance(export_srt, bool):
        raise ValueError("export_srt must be true or false")
    settings = RenderSettings(
        theme=None if theme is None else str(theme),
        aspect=None if aspect is None else str(aspect),
        fps=None if fps is None else int(fps),
        duration=(
            None
            if _pick(cli.get("duration"), data, "duration", None) is None
            else float(_pick(cli.get("duration"), data, "duration"))
        ),
        grain=(
            None
            if _pick(cli.get("grain"), data, "grain", None) is None
            else float(_pick(cli.get("grain"), data, "grain"))
        ),
        vignette=(
            None
            if _pick(cli.get("vignette"), data, "vignette", None) is None
            else float(_pick(cli.get("vignette"), data, "vignette"))
        ),
        highlight_color=_pick(cli.get("highlight_color"), data, "highlight_color", None),
        font_scale=float(_pick(cli.get("font_scale"), data, "font_scale", 1.0)),
        width=(
            None
            if _pick(cli.get("width"), data, "width", None) is None
            else int(_pick(cli.get("width"), data, "width"))
        ),
        jitter=float(_pick(cli.get("jitter"), data, "jitter", 0.55)),
        audio=_pick(cli.get("audio"), data, "audio", None),
        export_srt=export_srt,
    )
    preset = _pick(cli.get("preset"), data, "preset", None)
    image = _pick(cli.get("image"), data, "image", None)
    storyboard = _pick(cli.get("storyboard"), data, "storyboard", None)
    if preset is None and image is None and storyboard is None:
        preset = "newspaper"
    return AppConfig(
        preset=preset,
        storyboard=storyboard,
        image=image,
        output=str(_pick(cli.get("output"), data, "output", "docufocus-out.mp4")),
        frames_dir=_pick(cli.get("frames_dir"), data, "frames_dir", None),
        settings=settings,
        config_path=cli.get("config"),
    )
