"""Keep the previous export readable until its replacement is ready."""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from shutil import copy2
from tempfile import TemporaryDirectory


@contextmanager
def staged_output(destination: Path, *, allow_empty: bool = False) -> Iterator[Path]:
    """Preserve the extension for encoders and keep rename on one filesystem."""
    destination.parent.mkdir(exist_ok=True, parents=True)
    if destination.is_symlink() or (destination.exists() and not destination.is_file()):
        raise ValueError(f"Choose a regular output file: {destination}")
    with TemporaryDirectory(prefix=".docufocus-", dir=destination.parent) as directory:
        staged = Path(directory) / destination.name
        yield staged
        if not staged.is_file() or (not allow_empty and not staged.stat().st_size):
            raise RuntimeError(f"No data produced for {destination.name}")
        if destination.is_file():
            staged.chmod(destination.stat().st_mode & 0o777)
        # Do not expose a new subtitle file if writing the video failed.
        subtitle = staged.with_suffix(".srt")
        if subtitle == staged or not subtitle.is_file():
            staged.replace(destination)
            return
        previous = destination.with_suffix(".srt")
        if previous.is_symlink() or (previous.exists() and not previous.is_file()):
            raise ValueError(f"Choose a regular subtitle file: {previous}")
        backup = staged.parent / "previous-subtitles"
        if previous.exists():
            copy2(previous, backup)
            subtitle.chmod(previous.stat().st_mode & 0o777)
        subtitle.replace(previous)
        try:
            staged.replace(destination)
        except OSError:
            if backup.exists():
                backup.replace(previous)
            else:
                previous.unlink(missing_ok=True)
            raise
