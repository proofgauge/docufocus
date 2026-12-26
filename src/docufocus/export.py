"""PNG frames, H.264 MP4, and palette GIF export via FFmpeg."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image

from docufocus._output import staged_output
from docufocus.project import Project
from docufocus.render import iter_frame_times, render_frame
from docufocus.srt import write_srt


class ExportError(RuntimeError):
    pass


def require_ffmpeg() -> str:
    path = shutil.which("ffmpeg")
    if not path:
        raise ExportError("FFmpeg was not found on PATH. Install FFmpeg to export MP4 or GIF.")
    return path


def write_frames(
    project: Project, directory: str | Path, size: tuple[int, int] | None = None
) -> list[Path]:
    out_dir = Path(directory)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths: list[Path] = []
    for index, time_s in enumerate(iter_frame_times(project)):
        frame = render_frame(project, time_s, size=size)
        path = out_dir / f"frame_{index:05d}.png"
        frame.save(path, format="PNG")
        paths.append(path)
    return paths


def _run(cmd: list[str]) -> None:
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise ExportError(proc.stderr.strip() or "FFmpeg failed")


def export_mp4(
    project: Project,
    output: str | Path,
    size: tuple[int, int] | None = None,
    frames_dir: str | Path | None = None,
) -> Path:
    ffmpeg = require_ffmpeg()
    final = Path(output)
    with staged_output(final) as out:
        tmp_ctx = tempfile.TemporaryDirectory(prefix="docufocus-") if frames_dir is None else None
        try:
            frame_root = Path(frames_dir) if frames_dir else Path(tmp_ctx.name)  # type: ignore[union-attr]
            if frames_dir is None or not any(frame_root.glob("frame_*.png")):
                write_frames(project, frame_root, size=size)
            pattern = str(frame_root / "frame_%05d.png")
            cmd = [
                ffmpeg,
                "-y",
                "-framerate",
                str(project.fps),
                "-i",
                pattern,
            ]
            audio = project.settings.audio
            if audio:
                audio_path = Path(audio)
                if not audio_path.is_file():
                    raise ExportError(f"Audio file not found: {audio_path}")
                cmd += ["-i", str(audio_path), "-c:a", "aac", "-shortest"]
            cmd += [
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-crf",
                "18",
                "-preset",
                "medium",
                "-movflags",
                "+faststart",
                str(out),
            ]
            _run(cmd)
        finally:
            if tmp_ctx is not None:
                tmp_ctx.cleanup()
        if project.settings.export_srt:
            write_srt(project.timeline(), out.with_suffix(".srt"))
        return final


def export_gif(
    project: Project,
    output: str | Path,
    size: tuple[int, int] | None = None,
    frames_dir: str | Path | None = None,
) -> Path:
    ffmpeg = require_ffmpeg()
    final = Path(output)
    with staged_output(final) as out:
        tmp_ctx = (
            tempfile.TemporaryDirectory(prefix="docufocus-gif-") if frames_dir is None else None
        )
        palette_ctx = tempfile.TemporaryDirectory(prefix="docufocus-pal-")
        try:
            frame_root = Path(frames_dir) if frames_dir else Path(tmp_ctx.name)  # type: ignore[union-attr]
            if frames_dir is None or not any(frame_root.glob("frame_*.png")):
                write_frames(project, frame_root, size=size)
            pattern = str(frame_root / "frame_%05d.png")
            palette = Path(palette_ctx.name) / "palette.png"
            fps = project.fps
            _run(
                [
                    ffmpeg,
                    "-y",
                    "-framerate",
                    str(fps),
                    "-i",
                    pattern,
                    "-vf",
                    "palettegen=stats_mode=diff",
                    str(palette),
                ]
            )
            _run(
                [
                    ffmpeg,
                    "-y",
                    "-framerate",
                    str(fps),
                    "-i",
                    pattern,
                    "-i",
                    str(palette),
                    "-lavfi",
                    "paletteuse=dither=bayer:bayer_scale=5:diff_mode=rectangle",
                    str(out),
                ]
            )
        finally:
            if tmp_ctx is not None:
                tmp_ctx.cleanup()
            palette_ctx.cleanup()
        if project.settings.export_srt:
            write_srt(project.timeline(), out.with_suffix(".srt"))
        return final


def export_preview_png(project: Project, time_s: float, output: str | Path, size=None) -> Path:
    final = Path(output)
    with staged_output(final) as out:
        frame = render_frame(project, time_s, size=size)
        frame.save(out, format="PNG")
        return final


def frame_to_png_bytes(frame: Image.Image) -> bytes:
    from io import BytesIO

    buf = BytesIO()
    frame.save(buf, format="PNG")
    return buf.getvalue()
