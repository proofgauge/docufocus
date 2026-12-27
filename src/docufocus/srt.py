"""Documentary caption export from storyboard shots and citations."""

from __future__ import annotations

from pathlib import Path

from docufocus._output import staged_output
from docufocus.storyboard import Storyboard


def _ts(seconds: float) -> str:
    if seconds < 0:
        seconds = 0.0
    ms = int(round(seconds * 1000.0))
    hours, rem = divmod(ms, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, millis = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def storyboard_to_srt(board: Storyboard) -> str:
    lines: list[str] = []
    cursor = 0.0
    index = 1
    for shot in board.shots:
        start = cursor
        end = cursor + shot.duration
        text = shot.caption
        if not text and shot.citation:
            parts = [shot.citation.source, shot.citation.year, shot.citation.archive]
            text = " · ".join(part for part in parts if part)
        if not text and board.citation:
            parts = [board.citation.source, board.citation.year, board.citation.archive]
            text = " · ".join(part for part in parts if part)
        if text:
            lines.append(str(index))
            lines.append(f"{_ts(start)} --> {_ts(end)}")
            lines.append(text)
            lines.append("")
            index += 1
        cursor = end
    return "\n".join(lines).rstrip() + ("\n" if lines else "")


def write_srt(board: Storyboard, path: str | Path) -> Path:
    out = Path(path)
    text = storyboard_to_srt(board)
    with staged_output(out, allow_empty=True) as staged:
        if staged.write_text(text, encoding="utf-8") != len(text):
            raise OSError("Incomplete subtitle write")
    return out
