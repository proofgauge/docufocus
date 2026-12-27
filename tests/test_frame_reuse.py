"""Exercise interrupted renders, stale caches, and real encoder input paths."""

import json
from pathlib import Path

import pytest
from PIL import Image

from docufocus import export
from docufocus._sequence import MANIFEST, WRITING, staged_frames
from docufocus.export import ExportError, write_frames
from docufocus.project import RenderSettings, build_project


@pytest.fixture
def model():
    settings = RenderSettings(width=320, fps=6, duration=0.5, grain=0.1)
    return build_project(preset="newspaper", settings=settings)


def encode(model, folder, output):
    return export.export_mp4(model, output, frames_dir=folder)


def snapshot(folder):
    return {p.name: p.read_bytes() for p in folder.iterdir()}


@pytest.mark.parametrize("failure", ["render", "rename", "manifest"])
def test_rollback_of_all_numbered_frames(tmp_path, monkeypatch, failure):
    first = tmp_path / "frame_00000.png"
    first.write_bytes(b"previous")
    (tmp_path / MANIFEST).write_bytes(b"previous manifest")
    (tmp_path / "notes.txt").write_bytes(b"unrelated")
    before = snapshot(tmp_path)
    original = Path.replace

    def fail(source, target):
        if source.parent.name == WRITING and (
            (failure == "rename" and source.name == "frame_00002.png")
            or (failure == "manifest" and source.name == MANIFEST)
        ):
            raise PermissionError("locked")
        return original(source, target)

    monkeypatch.setattr(Path, "replace", fail)
    with pytest.raises((PermissionError, KeyboardInterrupt)), staged_frames(tmp_path, 3) as paths:
        for index, path in enumerate(paths):
            Image.new("RGB", (8, 8), (0, index, 200)).save(path)
            if failure == "render" and index == 1:
                raise KeyboardInterrupt
    assert snapshot(tmp_path) == before


def test_no_mixed_tail_or_overlapping_writer(tmp_path):
    with staged_frames(tmp_path, 2) as files:
        with pytest.raises(ExportError, match="Unfinished"), staged_frames(tmp_path, 2):
            pytest.fail("second writer entered")
        for path in files:
            Image.new("RGB", (8, 8)).save(path)
    before = snapshot(tmp_path)
    with pytest.raises(ExportError, match="Extra"), staged_frames(tmp_path, 1):
        pytest.fail("old tail would survive")
    assert snapshot(tmp_path) == before


@pytest.mark.parametrize("change", ["pixels", "missing", "manifest"])
def test_edited_same_size_frame_and_last_frame_loss(tmp_path, model, change):
    frames = tmp_path / "frames"
    paths = write_frames(model, frames)
    receipt = json.loads((frames / MANIFEST).read_text())
    assert len(receipt["png"]) == len(paths) == 3
    if change == "pixels":
        with Image.open(paths[0]) as frame:
            size = frame.size
        Image.new("RGB", size, "red").save(paths[0])
    elif change == "missing":
        paths[-1].unlink()
    else:
        (frames / MANIFEST).write_text("{")
    target = tmp_path / "clip.mp4"
    target.write_bytes(b"approved")
    with pytest.raises(ExportError):
        encode(model, frames, target)
    assert target.read_bytes() == b"approved"


def test_literal_percent_in_folder_name(tmp_path, model):
    folder = tmp_path / "100% finished"
    write_frames(model, folder)
    out = encode(model, folder, tmp_path / "movie.mp4")
    assert b"ftyp" in out.read_bytes()[:32]


@pytest.mark.parametrize("change", ["pixel", "setting", "storyboard"])
def test_equal_sized_project_changes_cannot_reuse_frames(tmp_path, model, change):
    write_frames(model, tmp_path)
    if change == "pixel":
        model.source.putpixel((0, 0), (13, 21, 8))
    elif change == "storyboard":
        model.storyboard.shots[0].duration += 0.01
    else:
        model.settings.grain = 0.33
    with pytest.raises(ExportError, match="project has changed"):
        encode(model, tmp_path, tmp_path / "movie.mp4")


def test_audio_and_subtitles_do_not_invalidate_images(tmp_path, model):
    write_frames(model, tmp_path)
    model.settings.audio = "another.wav"
    model.settings.export_srt = True
    assert export._sequence(tmp_path, model, None)[1] == 3
