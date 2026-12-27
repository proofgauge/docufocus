"""Regression tests with temporary originals and real output files."""

import json
import shutil
import wave
from pathlib import Path

import pytest
from PIL import Image

from docufocus import export
from docufocus._sequence import MANIFEST
from docufocus.cli import main
from docufocus.project import RenderSettings, build_project
from docufocus.srt import write_srt
from docufocus.storyboard import load_storyboard, parse_storyboard

ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")


@pytest.fixture
def original(tmp_path):
    path = tmp_path / "document.png"
    Image.new("RGB", (240, 180), "navy").save(path)
    return path


def model(image, **kwargs):
    return build_project(
        image=image,
        settings=RenderSettings(width=320, fps=8, duration=0.25, **kwargs),
    )


def board(image=None):
    data = {"shots": [{"duration": 0.25, "caption": "Archive"}]}
    if image is not None:
        data["source"] = str(image)
    return data


@pytest.mark.parametrize("alias", ["same", "hard", "directory", "suffix"])
def test_preview_checks_effective_png_destination(original, capsys, alias):
    target = original
    if alias == "hard":
        target = original.with_name("linked.png")
        target.hardlink_to(original)
    if alias == "directory":
        link = original.parent / "alias"
        link.symlink_to(original.parent, target_is_directory=True)
        target = link / original.name
    if alias == "suffix":
        target = original.with_suffix(".mp4")
    data = original.read_bytes()
    result = main(["preview", "--image", str(original), "--width", "320", "-o", str(target)])
    assert result == 2
    assert "separate output" in capsys.readouterr().err
    assert original.read_bytes() == data


@pytest.mark.parametrize("source", ["image", "board"])
def test_python_checks_storyboard_source_and_storyboard(original, source):
    path = original.with_suffix(".json")
    path.write_text(json.dumps(board(original)))
    project = build_project(storyboard=path, settings=RenderSettings(width=320))
    delivery = original.with_name("preview.png")
    delivery.hardlink_to(original if source == "image" else path)
    data = delivery.read_bytes()
    with pytest.raises(ValueError, match="separate output"):
        export.export_preview_png(project, 0, delivery)
    hidden = delivery.parent / "new" / ".." / delivery.name
    with pytest.raises(ValueError, match="output"):
        export.export_preview_png(project, 0, hidden)
    assert not (delivery.parent / "new").exists()
    assert delivery.read_bytes() == data


def test_config_alias_is_checked_before_frame_generation(tmp_path, original):
    config = tmp_path / "config.json"
    movie = tmp_path / "cut.mp4"
    frames = tmp_path / "frames"
    sub = movie.with_suffix(".srt")
    config.write_text(
        json.dumps(
            {
                "image": str(original),
                "output": str(movie),
                "frames_dir": str(frames),
                "export_srt": True,
                "width": 320,
                "fps": 8,
                "duration": 0.25,
            }
        )
    )
    data = config.read_bytes()
    sub.hardlink_to(config)
    assert main(["render", "--config", str(config)]) == 2
    assert not movie.exists() and not frames.exists()
    assert sub.samefile(config) and sub.read_bytes() == data


@pytest.mark.parametrize("target", ["frame_00000.png", "frame_00001.png", MANIFEST])
def test_frame_batch_checks_all_names_before_writing(tmp_path, original, target):
    frames = tmp_path / "frames"
    frames.mkdir()
    path = frames / target
    path.hardlink_to(original)
    data = path.read_bytes()
    with pytest.raises(ValueError, match="separate output"):
        export.write_frames(model(original), frames)
    assert list(frames.iterdir()) == [path]
    assert path.samefile(original) and path.read_bytes() == data


@pytest.mark.parametrize("name", ["audio", "srt", "pair", "frame", "receipt"])
def test_movie_and_sidecar_preflight(tmp_path, original, name, monkeypatch):
    project = model(original, export_srt=True)
    frames = tmp_path / "frames"
    frames.mkdir()
    movie = tmp_path / "cut.mp4"
    subtitle = movie.with_suffix(".srt")
    movie.write_bytes(b"approved")
    if name == "audio":
        project.settings.audio = str(movie)
    elif name == "srt":
        subtitle.hardlink_to(original)
    elif name == "pair":
        subtitle.hardlink_to(movie)
    else:
        target = MANIFEST if name == "receipt" else "frame_00001.png"
        (frames / target).hardlink_to(movie)
    monkeypatch.setattr(export, "require_ffmpeg", lambda: pytest.fail("encoder requested"))
    with pytest.raises(ValueError, match="separate"):
        export.export_mp4(project, movie, frames_dir=frames)
    assert movie.read_bytes() == b"approved"


def test_explicit_frames_directory_written_only_once(tmp_path, original, monkeypatch):
    from docufocus import cli

    calls = []
    monkeypatch.setattr(cli, "write_frames", lambda project, path: calls.append(Path(path)))
    target = tmp_path / "frames.v2"
    target.mkdir()
    assert (
        main(["render", "--image", str(original), "--frames-dir", str(target), "-o", str(target)])
        == 0
    )
    assert calls == [target]


def test_normal_output_reopens_rotated_image_and_omits_path_from_receipt(tmp_path):
    source = tmp_path / "upright.jpg"
    exif = Image.Exif()
    exif[274] = 6
    Image.new("RGB", (180, 120), "green").save(source, exif=exif)
    project = model(source)
    assert project.source.size == (120, 180)
    target = tmp_path / "preview.png"
    target.write_bytes(b"old")
    export.export_preview_png(project, 0, target)
    with Image.open(target) as preview:
        assert preview.size == project.frame_size()
        preview.verify()
    assert len(export.write_frames(project, tmp_path)) == 2
    assert str(source) not in (tmp_path / MANIFEST).read_text()


def test_missing_audio_keeps_frames_intact(tmp_path, original):
    folder = tmp_path / "numbered"
    audio = tmp_path / "missing.wav"
    movie = tmp_path / "cut.mp4"
    assert (
        main(
            [
                "render",
                "--image",
                str(original),
                "--audio",
                str(audio),
                "--width",
                "320",
                "--duration",
                ".25",
                "--fps",
                "8",
                "-o",
                str(movie),
                "--frames-dir",
                str(folder),
            ]
        )
        == 2
    )
    assert not movie.exists() and not folder.exists()


def test_broken_yaml_has_no_traceback(tmp_path, capsys):
    bad = tmp_path / "bad.yml"
    bad.write_text("shots: [")
    assert main(["preview", "--storyboard", str(bad), "-o", str(tmp_path / "preview.png")]) == 2
    assert "Traceback" not in capsys.readouterr().err


def test_json_starter_storyboard_is_reusable(tmp_path, original, monkeypatch):
    from docufocus import cli
    from docufocus.samples.catalog import load_user_image

    monkeypatch.setattr(cli, "generate_preset", lambda name: load_user_image(original))
    target = tmp_path / "starter.json"
    assert main(["init-storyboard", "-o", str(target)]) == 0
    assert json.loads(target.read_text())["shots"]
    assert load_storyboard(target).shots


@pytest.mark.parametrize("kind", ["storyboard", "srt", "sample"])
def test_failed_writes_keep_existing_data(tmp_path, original, monkeypatch, kind):
    from docufocus import cli
    from docufocus.samples.catalog import load_user_image

    asset = load_user_image(original)
    monkeypatch.setattr(cli, "generate_preset", lambda name: asset)
    target = tmp_path / {"storyboard": "new.yaml", "srt": "cut.srt", "sample": "user.png"}[kind]
    target.write_bytes(b"approved")

    def truncate(path, *args, **kwargs):
        path.write_bytes(b"partial")
        raise OSError("out of disk space")

    monkeypatch.setattr(Path, "write_text", truncate)
    if kind == "srt":
        with pytest.raises(OSError):
            write_srt(parse_storyboard(board()), target)
    elif kind == "sample":
        monkeypatch.setattr(asset.image, "save", truncate)
        assert main(["samples", "--preset", "newspaper", "-o", str(tmp_path)]) == 2
    else:
        assert main(["init-storyboard", "-o", str(target)]) == 2
    assert target.read_bytes() == b"approved"
    assert set(tmp_path.iterdir()) == {original, target}


@pytest.mark.parametrize(
    "settings",
    [
        {"fps": 0},
        {"fps": -2},
        {"width": 0},
        {"duration": -1},
        {"duration": float("inf")},
        {"duration": float("nan")},
    ],
)
def test_invalid_render_dimensions_and_time(original, settings):
    with pytest.raises(ValueError):
        build_project(image=original, settings=RenderSettings(**settings))


def test_nonfinite_shot():
    with pytest.raises(ValueError):
        parse_storyboard({"shots": [{"duration": float("nan")}]})


@ffmpeg
def test_gif_timing_and_mp4_with_sidecar(tmp_path, original):
    audio = tmp_path / "room.wav"
    with wave.open(str(audio), "wb") as stream:
        stream.setnchannels(1)
        stream.setsampwidth(2)
        stream.setframerate(8000)
        stream.writeframes(bytes(1600))
    settings = RenderSettings(width=320, fps=24, duration=1, audio=str(audio), export_srt=True)
    project = build_project(image=original, storyboard=parse_storyboard(board()), settings=settings)
    frames = tmp_path / "animation"
    frames.mkdir()
    for index in range(24):
        path = frames / f"frame_{index:05d}.png"
        Image.new("RGB", (320, 180), (index * 10, 20, 180)).save(path)
    gif = export.export_gif(project, tmp_path / "cut.gif", frames_dir=frames)
    with Image.open(gif) as clip:
        assert clip.n_frames == 24
        elapsed = 0
        for i in range(24):
            clip.seek(i)
            elapsed += clip.info["duration"]
        assert elapsed == 1000
    movie = export.export_mp4(project, tmp_path / "cut.mp4", frames_dir=frames)
    assert movie.stat().st_size > 512
    assert "00:00:01,000" in movie.with_suffix(".srt").read_text()


@pytest.mark.parametrize(("value", "enabled"), [(True, True), (False, False), ("false", False)])
def test_explicit_subtitle_option(value, enabled):
    from docufocus.config import merge_config

    assert merge_config({}, {"export_srt": value}).resolved_settings().export_srt is enabled


def test_ambiguous_subtitle_option_cannot_enable_overwrite():
    from docufocus.config import merge_config

    with pytest.raises(ValueError, match="export_srt"):
        merge_config({}, {"export-srt": "occasionally"})


@ffmpeg
@pytest.mark.parametrize(
    ("fps", "count", "duration_ms"),
    [
        (8, 2, 250),
        (8, 4, 500),
        (12, 2, 170),
        (24, 4, 170),
        (30, 2, 70),
    ],
)
def test_gif_last_delay_uses_the_encoded_last_timestamp(
    tmp_path, original, fps, count, duration_ms
):
    settings = RenderSettings(width=128, fps=fps, duration=count / fps)
    project = build_project(image=original, settings=settings)
    frames = tmp_path / "frames"
    frames.mkdir()
    for i in range(count):
        Image.new("RGB", (128, 72), (i * 60, 180, 20)).save(frames / f"frame_{i:05d}.png")
    output = export.export_gif(project, tmp_path / "proof.gif", frames_dir=frames)
    with Image.open(output) as clip:
        assert clip.n_frames == count
        elapsed = 0
        for i in range(count):
            clip.seek(i)
            elapsed += clip.info["duration"]
        assert elapsed == duration_ms
