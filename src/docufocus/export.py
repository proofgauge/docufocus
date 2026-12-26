"""PNG frames, H.264 MP4, and palette GIF export via FFmpeg."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image

from docufocus._output import staged_output
from docufocus._sequence import (
    ExportError,
    frame_paths,
    project_digest,
    staged_frames,
    verify_receipt,
)
from docufocus.project import Project
from docufocus.render import iter_frame_times, render_frame
from docufocus.srt import write_srt


def require_ffmpeg() -> str:
    path = shutil.which("ffmpeg")
    if not path:
        raise ExportError("FFmpeg was not found on PATH. Install FFmpeg to export MP4 or GIF.")
    return path


def write_frames(
    project: Project, directory: str | Path, size: tuple[int, int] | None = None
) -> list[Path]:
    out_dir = Path(directory)
    times = iter_frame_times(project)
    key = project_digest(project, size or project.frame_size())
    with staged_frames(out_dir, len(times), key) as files:
        for time_s, path in zip(times, files, strict=True):
            frame = render_frame(project, time_s, size=size)
            if frame.size != (size or project.frame_size()):
                raise ExportError(f"Unexpected frame dimensions at {path}")
            frame.save(path, format="PNG")
    return frame_paths(out_dir, len(times))


def _run(cmd: list[str]) -> None:
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise ExportError(proc.stderr.strip() or "FFmpeg failed")


def _sequence(directory: Path, project: Project, size: tuple[int, int] | None) -> tuple[str, int]:
    """Reject gaps and mixed frame sizes before FFmpeg silently truncates the clip."""
    expected = len(iter_frame_times(project))
    dimensions = size or project.frame_size()
    if not any(directory.glob("frame_*.png")):
        write_frames(project, directory, size=size)
    paths = list(directory.glob("frame_*.png"))
    if len(paths) != expected:
        raise ExportError(f"Expected {expected} frames in {directory}, found {len(paths)}")
    verify_receipt(directory, frame_paths(directory, expected), project_digest(project, dimensions))
    for index in range(len(paths)):
        path = directory / f"frame_{index:05d}.png"
        if not path.is_file():
            raise ExportError(f"Missing frame {path}")
        try:
            with Image.open(path) as frame:
                if frame.format != "PNG":
                    raise ExportError(f"Expected a PNG frame at {path}")
                if dimensions is None:
                    dimensions = frame.size
                if frame.size != dimensions:
                    raise ExportError(f"Expected {dimensions} pixels at {path}, found {frame.size}")
                frame.verify()
        except (OSError, SyntaxError) as exc:
            raise ExportError(f"Invalid frame {path}") from exc
    return str(Path(str(directory).replace("%", "%%")) / "frame_%05d.png"), len(paths)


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
            frame_root = Path(frames_dir) if frames_dir is not None else Path(tmp_ctx.name)  # type: ignore[union-attr]
            pattern, frame_count = _sequence(frame_root, project, size)
            cmd = [
                ffmpeg,
                "-y",
                "-xerror",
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
                cmd += ["-i", str(audio_path), "-map", "0:v:0", "-map", "1:a:0"]
                cmd += ["-c:a", "aac", "-af", "apad", "-t", f"{frame_count / project.fps:.9f}"]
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
            frame_root = Path(frames_dir) if frames_dir is not None else Path(tmp_ctx.name)  # type: ignore[union-attr]
            pattern, _ = _sequence(frame_root, project, size)
            palette = Path(palette_ctx.name) / "palette.png"
            fps = project.fps
            _run(
                [
                    ffmpeg,
                    "-y",
                    "-xerror",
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
                    "-xerror",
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
