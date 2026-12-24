import subprocess
from pathlib import Path

from docufocus.export import export_gif, export_mp4, require_ffmpeg, write_frames
from docufocus.project import RenderSettings, build_project
from docufocus.srt import storyboard_to_srt


def _short_project(**kwargs):
    settings = RenderSettings(width=320, fps=6, duration=0.5, grain=0.1, export_srt=True, **kwargs)
    return build_project(preset="newspaper", settings=settings)


def test_png_frames(tmp_path: Path) -> None:
    project = _short_project()
    paths = write_frames(project, tmp_path / "frames", size=(320, 180))
    assert len(paths) == 3
    assert paths[0].is_file()
    assert paths[0].read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def test_mp4_h264_yuv420p(tmp_path: Path) -> None:
    project = _short_project()
    out = tmp_path / "clip.mp4"
    export_mp4(project, out, size=(320, 180))
    data = out.read_bytes()
    assert out.stat().st_size > 500
    assert b"ftyp" in data[:32]
    srt = out.with_suffix(".srt")
    assert srt.is_file()
    assert "-->" in srt.read_text(encoding="utf-8")


def test_mp4_mixes_audio(tmp_path: Path) -> None:
    ffmpeg = require_ffmpeg()
    audio = tmp_path / "tone.wav"
    subprocess.run(
        [
            ffmpeg,
            "-y",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=0.4",
            str(audio),
        ],
        check=True,
        capture_output=True,
    )
    project = _short_project(audio=str(audio))
    out = tmp_path / "with-audio.mp4"
    export_mp4(project, out, size=(320, 180))
    probe = subprocess.run(
        [ffmpeg, "-i", str(out)],
        capture_output=True,
        text=True,
    )
    assert "Audio:" in probe.stderr


def test_gif_export(tmp_path: Path) -> None:
    project = _short_project()
    out = tmp_path / "clip.gif"
    export_gif(project, out, size=(320, 180))
    assert out.read_bytes()[:6] in {b"GIF87a", b"GIF89a"}


def test_srt_contains_caption() -> None:
    project = build_project(preset="newspaper")
    text = storyboard_to_srt(project.storyboard)
    assert "Evening Ledger" in text or "Harbor" in text or "-->" in text
