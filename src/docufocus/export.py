"""PNG frames, H.264 MP4, and palette GIF export via FFmpeg."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from collections.abc import Iterable
from pathlib import Path

from PIL import Image

from docufocus._output import staged_output
from docufocus._sequence import (
    MANIFEST,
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


def _check_destinations(
    project: Project, destinations: Iterable[Path], extra_inputs: Iterable[Path] = ()
) -> None:
    """Compare names and filesystem identities before publishing any files."""
    sources = list(getattr(project, "input_paths", ()))
    audio = getattr(getattr(project, "settings", None), "audio", None)
    if audio:
        sources.append(Path(audio))
    sources.extend(extra_inputs)
    names = {p.resolve() for p in sources}
    identities: set[tuple[int, int]] = set()
    for path in sources:
        if path.is_file():
            info = path.stat()
            identities.add((info.st_dev, info.st_ino))
    for dest in destinations:
        if dest.is_symlink() or (dest.exists() and not dest.is_file()):
            raise ValueError(f"Choose a regular output file: {dest}")
        # Resolve before looking up identity. A future parent followed by
        # ".." can otherwise mask a hard link until we create that parent.
        target = dest.resolve()
        if target in names:
            raise ValueError(f"Choose a separate output file: {dest}")
        if target.is_file():
            info = target.stat()
            if (info.st_dev, info.st_ino) in identities:
                raise ValueError(f"Choose a separate output file: {dest}")


def check_movie_paths(
    project: Project, output: Path, frames_dir: str | Path | None = None, *, gif: bool = False
) -> None:
    """Validate the final movie and optional SRT even before CLI frame generation."""
    targets = [output]
    if project.settings.export_srt:
        sidecar = output.with_suffix(".srt")
        if output == sidecar or (
            output.is_file() and sidecar.is_file() and output.samefile(sidecar)
        ):
            raise ValueError("Choose separate movie and subtitle files")
        targets.append(sidecar)
    frames = []
    if frames_dir is not None:
        directory = Path(frames_dir)
        if not directory.is_dir() and directory.exists():
            raise ValueError(f"Expected a frame directory: {directory}")
        if any(directory.resolve() == path.resolve() for path in targets):
            raise ValueError("Choose a frame directory separate from the movie and subtitles")
        frames = frame_paths(directory, len(iter_frame_times(project)))
        frames.append(directory / MANIFEST)
    _check_destinations(project, targets, frames)
    if gif and project.fps > 100:
        raise ValueError("Choose at most 100 fps for a GIF with centisecond delays")
    if not gif and project.settings.audio and not Path(project.settings.audio).is_file():
        raise ExportError(f"Audio file not found: {project.settings.audio}")


def write_frames(
    project: Project, directory: str | Path, size: tuple[int, int] | None = None
) -> list[Path]:
    out_dir = Path(directory)
    times = iter_frame_times(project)
    _check_destinations(project, [*frame_paths(out_dir, len(times)), out_dir / MANIFEST])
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
    final = Path(output)
    check_movie_paths(project, final, frames_dir)
    ffmpeg = require_ffmpeg()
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
                cmd += ["-i", str(audio_path.absolute()), "-map", "0:v:0", "-map", "1:a:0"]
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
    final = Path(output)
    check_movie_paths(project, final, frames_dir, gif=True)
    ffmpeg = require_ffmpeg()
    with staged_output(final) as out:
        tmp_ctx = (
            tempfile.TemporaryDirectory(prefix="docufocus-gif-") if frames_dir is None else None
        )
        palette_ctx = tempfile.TemporaryDirectory(prefix="docufocus-pal-")
        try:
            frame_root = Path(frames_dir) if frames_dir is not None else Path(tmp_ctx.name)  # type: ignore[union-attr]
            pattern, count = _sequence(frame_root, project, size)
            palette = Path(palette_ctx.name) / "palette.png"
            fps = project.fps
            # GIF ticks are centiseconds. FFmpeg rounds a positive half-tick
            # up, including the start of the last frame (e.g. 125 ms at 8 fps).
            end = (200 * count + fps) // (2 * fps)
            last = (200 * (count - 1) + fps) // (2 * fps)
            delay = max(1, end - last)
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
                    "-final_delay",
                    str(delay),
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
    _check_destinations(project, [final])
    with staged_output(final) as out:
        frame = render_frame(project, time_s, size=size)
        frame.save(out, format="PNG")
        return final


def frame_to_png_bytes(frame: Image.Image) -> bytes:
    from io import BytesIO

    buf = BytesIO()
    frame.save(buf, format="PNG")
    return buf.getvalue()
