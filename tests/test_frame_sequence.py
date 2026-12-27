"""End-to-end coverage of frame validation and optional audio timing."""

import subprocess
import wave

import pytest
from PIL import Image

from docufocus.export import ExportError, export_gif, export_mp4
from docufocus.project import RenderSettings, build_project


def encode(folder, output, audio=None):
    settings = RenderSettings(width=320, fps=8, duration=2, audio=audio)
    project = build_project(preset="newspaper", settings=settings)
    export = export_gif if output.suffix == ".gif" else export_mp4
    return export(project, output, frames_dir=folder)


def make_frames(folder):
    folder.mkdir()
    for index in range(16):
        Image.new("RGB", (320, 180), (0, index * 10, 100)).save(folder / f"frame_{index:05d}.png")


@pytest.mark.parametrize("extension", ["mp4", "gif"])
@pytest.mark.parametrize("problem", ["gap", "wrong_size", "corrupt", "extra"])
def test_invalid_sequence_keeps_delivery(tmp_path, extension, problem):
    frames = tmp_path / "frames"
    make_frames(frames)
    path = frames / "frame_00008.png"
    if problem == "gap":
        path.unlink()
    elif problem == "wrong_size":
        Image.new("RGB", (180, 320)).save(path)
    elif problem == "corrupt":
        path.write_bytes(b"broken")
    else:
        (frames / "frame_00016.png").write_bytes(path.read_bytes())
    out = tmp_path / ("clip." + extension)
    out.write_bytes(b"approved")
    with pytest.raises(ExportError):
        encode(frames, out)
    assert out.read_bytes() == b"approved"


def test_short_audio_preserves_video(tmp_path):
    frames = tmp_path / "frames"
    make_frames(frames)
    audio = tmp_path / "short.wav"
    with wave.open(str(audio), "wb") as track:
        track.setparams((1, 2, 16000, 0, "NONE", ""))
        track.writeframes(bytes(3200))
    out = encode(frames, tmp_path / "clip.mp4", str(audio))
    for stream, args, size in [
        ("0:v:0", ["-pix_fmt", "rgb24", "-f", "rawvideo"], 16 * 320 * 180 * 3),
        ("0:a:0", ["-ar", "16000", "-ac", "1", "-f", "s16le"], 16000 * 2 * 2),
    ]:
        raw = subprocess.check_output(
            ["ffmpeg", "-v", "error", "-i", str(out), "-map", stream, *args, "-"]
        )
        if stream == "0:v:0":
            assert len(raw) == size
        else:
            assert size <= len(raw) <= size + 4096
