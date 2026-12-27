"""Command-line interface for DocuFocus."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import yaml

from docufocus._output import staged_output
from docufocus.config import load_config_file, merge_config
from docufocus.export import (
    ExportError,
    check_movie_paths,
    export_gif,
    export_mp4,
    export_preview_png,
    write_frames,
)
from docufocus.project import build_project
from docufocus.samples.catalog import generate_preset, list_presets
from docufocus.storyboard import storyboard_to_dict
from docufocus.themes import THEMES
from docufocus.version import __version__


def _add_render_flags(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--config", help="YAML or JSON config file")
    parser.add_argument(
        "--preset",
        choices=list(list_presets()) + ["parchment", "clipping", "diagram"],
    )
    parser.add_argument("--storyboard", help="YAML or JSON storyboard")
    parser.add_argument("--image", help="User PNG or JPG source")
    parser.add_argument("--theme", choices=list(THEMES))
    parser.add_argument("--aspect", choices=["16:9", "9:16"])
    parser.add_argument("--fps", type=int)
    parser.add_argument("--duration", type=float)
    parser.add_argument("--grain", type=float)
    parser.add_argument("--vignette", type=float)
    parser.add_argument("--highlight-color", dest="highlight_color")
    parser.add_argument("--font-scale", dest="font_scale", type=float)
    parser.add_argument("--audio", help="Optional soundtrack mixed into MP4")
    parser.add_argument("--export-srt", dest="export_srt", action="store_true", default=None)
    parser.add_argument("--width", type=int, help="Output width in pixels")
    parser.add_argument("--jitter", type=float, help="Micro-jitter amplitude in source pixels")
    parser.add_argument("-o", "--output", help="Output path (.mp4, .gif, or directory)")
    parser.add_argument("--frames-dir", dest="frames_dir", help="Also write PNG frames here")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="docufocus",
        description="Studio-grade documentary animation for archival documents.",
        epilog=(
            "commands: render, preview, studio, samples, init-storyboard, presets, themes. "
            "Render flags also work without the render subcommand."
        ),
    )
    parser.add_argument("--version", action="version", version=f"docufocus {__version__}")
    _add_render_flags(parser)
    sub = parser.add_subparsers(dest="command")

    render = sub.add_parser("render", help="Render a documentary animation")
    _add_render_flags(render)
    render.add_argument("--time", type=float, help="If set with a .png output, render one frame")

    preview = sub.add_parser("preview", help="Render a single PNG frame")
    _add_render_flags(preview)
    preview.add_argument("--time", type=float, default=0.0)

    studio = sub.add_parser("studio", help="Launch the local dark-mode studio")
    studio.add_argument("--host", default="127.0.0.1")
    studio.add_argument("--port", type=int, default=8772)
    studio.add_argument("--no-open", dest="no_open", action="store_true")

    samples = sub.add_parser("samples", help="Write built-in sample documents")
    samples.add_argument("-o", "--output", default="docufocus-samples")
    samples.add_argument("--preset", choices=list(list_presets()))

    init = sub.add_parser("init-storyboard", help="Write a starter storyboard")
    init.add_argument("--preset", default="newspaper", choices=list(list_presets()))
    init.add_argument("-o", "--output", default="storyboard.yaml")

    sub.add_parser("presets", help="List built-in presets")
    sub.add_parser("themes", help="List colour themes")
    return parser


def _cli_dict(args: argparse.Namespace) -> dict:
    keys = [
        "config",
        "preset",
        "storyboard",
        "image",
        "theme",
        "aspect",
        "fps",
        "duration",
        "grain",
        "vignette",
        "highlight_color",
        "font_scale",
        "audio",
        "export_srt",
        "width",
        "jitter",
        "output",
        "frames_dir",
    ]
    data = {}
    for key in keys:
        if hasattr(args, key):
            data[key] = getattr(args, key)
    return data


def _project_from_args(args: argparse.Namespace):
    file_data = load_config_file(args.config) if getattr(args, "config", None) else {}
    cfg = merge_config(_cli_dict(args), file_data)
    settings = cfg.resolved_settings()
    # Preserve explicit theme/aspect/fps from CLI or file; otherwise let the storyboard speak.
    project = build_project(
        preset=cfg.preset,
        image=cfg.image,
        storyboard=cfg.storyboard,
        settings=settings,
    )
    if cfg.config_path:
        project.input_paths += (Path(cfg.config_path).absolute(),)
    return cfg, project


def cmd_render(args: argparse.Namespace) -> int:
    cfg, project = _project_from_args(args)
    output = Path(cfg.output)
    suffix = output.suffix.lower()
    try:
        if suffix == ".png":
            time_s = float(getattr(args, "time", 0.0) or 0.0)
            export_preview_png(project, time_s, output)
            print(f"Wrote {output}")
            return 0
        if suffix in {"", ".pngs"} or output.is_dir() or str(cfg.output).endswith("/"):
            target = Path(cfg.frames_dir or "docufocus-frames") if suffix == ".pngs" else output
            if cfg.frames_dir and Path(cfg.frames_dir).resolve() != target.resolve():
                raise ValueError("Choose one frames directory for a frames-only render")
            write_frames(project, target)
            print(f"Wrote frames to {target}")
            return 0
        if suffix not in {".mp4", ".gif"}:
            output = output.with_suffix(".mp4")
        check_movie_paths(project, output, cfg.frames_dir, gif=suffix == ".gif")
        if cfg.frames_dir:
            write_frames(project, cfg.frames_dir)
            print(f"Wrote frames to {cfg.frames_dir}")
        if suffix == ".gif":
            export_gif(project, output, frames_dir=cfg.frames_dir)
        else:
            export_mp4(project, output, frames_dir=cfg.frames_dir)
        print(f"Wrote {output}")
        if project.settings.export_srt:
            print(f"Wrote {output.with_suffix('.srt')}")
        return 0
    except (ExportError, FileNotFoundError, ValueError) as exc:
        print(f"docufocus: {exc}", file=sys.stderr)
        return 2


def cmd_preview(args: argparse.Namespace) -> int:
    cfg, project = _project_from_args(args)
    output = Path(cfg.output if cfg.output != "docufocus-out.mp4" else "docufocus-preview.png")
    if output.suffix.lower() != ".png":
        output = output.with_suffix(".png")
    export_preview_png(project, float(args.time), output)
    print(f"Wrote {output}")
    return 0


def cmd_studio(args: argparse.Namespace) -> int:
    from docufocus.studio.server import serve_studio

    serve_studio(host=args.host, port=args.port, open_browser=not args.no_open)
    return 0


def cmd_samples(args: argparse.Namespace) -> int:
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)
    names = [args.preset] if args.preset else list(list_presets())
    for name in names:
        asset = generate_preset(name)
        path = out / f"{asset.name}.png"
        with staged_output(path) as staged:
            asset.image.save(staged, format="PNG")
        print(f"Wrote {path}")
    return 0


def cmd_init_storyboard(args: argparse.Namespace) -> int:
    from docufocus.framing import fit_storyboard
    from docufocus.samples.catalog import default_storyboard

    asset = generate_preset(args.preset)
    board = fit_storyboard(default_storyboard(asset), asset.image.size, (1280, 720))
    path = Path(args.output)
    data = storyboard_to_dict(board)
    if path.suffix.lower() == ".json":
        text = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    else:
        text = yaml.safe_dump(data, sort_keys=False)
    with staged_output(path) as staged:
        if staged.write_text(text, encoding="utf-8") != len(text):
            raise OSError("Incomplete storyboard write")
    print(f"Wrote {path}")
    return 0


def cmd_presets(_: argparse.Namespace) -> int:
    for name in list_presets():
        print(name)
    return 0


def cmd_themes(_: argparse.Namespace) -> int:
    for name, theme in THEMES.items():
        print(f"{name}\t{theme.label}")
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = build_parser()
    commands = {"render", "preview", "studio", "samples", "init-storyboard", "presets", "themes"}
    help_flags = {"-h", "--help", "--version"}
    implicit_render = (not argv) or (
        argv[0] not in commands and argv[0] not in help_flags
    )
    if implicit_render:
        argv = ["render", *argv]

    args = parser.parse_args(argv)
    command = args.command or "render"
    try:
        if command == "render":
            return cmd_render(args)
        if command == "preview":
            return cmd_preview(args)
        if command == "studio":
            return cmd_studio(args)
        if command == "samples":
            return cmd_samples(args)
        if command == "init-storyboard":
            return cmd_init_storyboard(args)
        if command == "presets":
            return cmd_presets(args)
        if command == "themes":
            return cmd_themes(args)
        parser.print_help()
        return 1
    except (OSError, ValueError, OverflowError, RuntimeError, yaml.YAMLError) as exc:
        print(f"docufocus: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
