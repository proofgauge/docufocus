"""Publish one numbered PNG sequence and check it before reusing it."""

from __future__ import annotations

import hashlib
import json
import shutil
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path

from docufocus.project import Project
from docufocus.version import __version__

MANIFEST = ".docufocus-frames.json"
WRITING = ".docufocus-writing"


class ExportError(RuntimeError):
    pass


def file_digest(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(128 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def frame_paths(directory: Path, count: int) -> list[Path]:
    return [directory / f"frame_{i:05d}.png" for i in range(count)]


def verify_receipt(directory: Path, paths: list[Path], project: str | None = None) -> None:
    """Hand-made frames without a receipt still undergo PNG and geometry checks."""
    if (directory / WRITING).exists():
        raise ExportError(f"Unfinished frame export in {directory}")
    manifest = directory / MANIFEST
    if not manifest.exists() and not manifest.is_symlink():
        return
    if manifest.is_symlink() or not manifest.is_file():
        raise ExportError(f"Expected a regular frame manifest at {manifest}")
    try:
        receipt = json.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ExportError(f"Unreadable frame manifest at {manifest}") from exc
    if not isinstance(receipt, dict) or receipt.get("version") != 1:
        raise ExportError("Unknown frame manifest format. Regenerate the sequence.")
    if receipt.get("project") != project:
        raise ExportError("The project has changed. Render the frames again.")
    hashes = receipt.get("png")
    if not isinstance(hashes, list) or len(hashes) != len(paths):
        raise ExportError("Frame count has changed. Render the frames again.")
    for path, expected in zip(paths, hashes, strict=True):
        if not path.is_file() or path.is_symlink() or file_digest(path) != expected:
            raise ExportError(f"Missing or changed frame {path}. Render the frames again.")


def _publish(work: Path, targets: list[Path]) -> None:
    backup = work / "previous"
    backup.mkdir()
    completed = []
    try:
        for dest in targets:
            source = work / dest.name
            existed = dest.exists()
            completed.append((dest, existed))
            if existed:
                source.chmod(dest.stat().st_mode & 0o777)
                dest.replace(backup / dest.name)
            source.replace(dest)
    except BaseException:
        for dest, existed in reversed(completed):
            old = backup / dest.name
            if old.exists():
                old.replace(dest)
            elif not existed:
                dest.unlink(missing_ok=True)
        raise


@contextmanager
def staged_frames(directory: Path, count: int, project: str | None = None) -> Iterator[list[Path]]:
    """Keep the previous sequence on rendering, write or rename failure."""
    if count < 1:
        raise ExportError("Expected a non-empty frame sequence")
    directory.mkdir(parents=True, exist_ok=True)
    work = directory / WRITING
    try:
        work.mkdir()
    except FileExistsError as exc:
        raise ExportError(f"Unfinished frame export in {directory}") from exc
    try:
        paths = frame_paths(directory, count)
        targets = [*paths, directory / MANIFEST]
        for path in targets:
            if path.is_symlink() or (path.exists() and not path.is_file()):
                raise ExportError(f"Expected a regular file at {path}")
        if set(directory.glob("frame_*.png")).difference(paths):
            raise ExportError("Extra frames would remain. Choose a fresh directory.")
        staged = frame_paths(work, count)
        yield staged
        if not all(path.is_file() and path.stat().st_size for path in staged):
            raise ExportError("Incomplete frame sequence")
        receipt = {"version": 1, "project": project, "png": [file_digest(p) for p in staged]}
        (work / MANIFEST).write_text(json.dumps(receipt) + "\n", encoding="utf-8")
        _publish(work, targets)
    except BaseException:
        # Leave recovery files intact if the rollback itself was interrupted.
        saved = work / "previous"
        if not saved.exists() or not any(saved.iterdir()):
            shutil.rmtree(work)
        raise
    else:
        shutil.rmtree(work)


def project_digest(project: Project, size: tuple[int, int]) -> str:
    """Bind the images to visual inputs without storing text, paths or pixels."""
    settings = asdict(project.settings)
    for field in ("audio", "export_srt"):
        settings.pop(field)
    details = {
        "renderer": __version__,
        "size": size,
        "source_size": project.source.size,
        "settings": settings,
        "storyboard": asdict(project.storyboard),
        "theme": asdict(project.theme),
        "highlight": project.highlight_rgb,
        "label": project.source_label,
    }
    digest = hashlib.sha256(json.dumps(details, sort_keys=True, default=str).encode())
    width, height = project.source.size
    for y in range(0, height, 128):
        stripe = project.source.crop((0, y, width, min(y + 128, height)))
        digest.update(stripe.convert("RGBA").tobytes())
    return digest.hexdigest()
