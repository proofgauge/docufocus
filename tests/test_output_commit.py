"""Verify the publication boundary without requiring an encoder binary."""

import pytest

from docufocus._output import staged_output


def test_interrupted_export_preserves_existing_result(tmp_path):
    out = tmp_path / "見本 1.mp4"
    out.write_bytes(b"approved")
    with pytest.raises(OSError, match="encoder interrupted"), staged_output(out) as stage:
        assert stage.name == out.name and stage != out
        stage.write_bytes(b"incomplete")
        assert out.read_bytes() == b"approved"
        raise OSError("encoder interrupted")
    assert out.read_bytes() == b"approved"
    assert list(tmp_path.iterdir()) == [out]


def test_empty_export_is_not_a_delivery(tmp_path):
    out = tmp_path / "out.mp4"
    with pytest.raises(RuntimeError, match="No data"), staged_output(out) as stage:
        stage.touch()
    assert not list(tmp_path.iterdir())


def test_replace_only_on_success(tmp_path):
    out = tmp_path / "sub" / "result.mp4"
    with staged_output(out) as stage:
        stage.write_bytes(b"first")
        assert not out.exists()
    with staged_output(out) as stage:
        stage.write_bytes(b"second")
        assert out.read_bytes() == b"first"
    assert out.read_bytes() == b"second"
    assert list(out.parent.iterdir()) == [out]


def test_subtitles_stay_with_their_movie(tmp_path):
    out = tmp_path / "show.mp4"
    out.write_bytes(b"before")
    sub = out.with_suffix(".srt")
    sub.write_text("first")
    with pytest.raises(ValueError, match="stop"), staged_output(out) as staged:
        staged.write_bytes(b"after")
        staged.with_suffix(".srt").write_text("second")
        raise ValueError("stop")
    assert out.read_bytes() == b"before" and sub.read_text() == "first"
    with staged_output(out) as staged:
        staged.write_bytes(b"after")
        staged.with_suffix(".srt").write_text("second")
    assert out.read_bytes() == b"after" and sub.read_text() == "second"


@pytest.mark.parametrize("has_subtitle", [True, False])
def test_movie_commit_error_rolls_back_subtitle(tmp_path, monkeypatch, has_subtitle):
    from pathlib import Path

    out = tmp_path / "movie.mp4"
    sub = out.with_suffix(".srt")
    out.write_bytes(b"first")
    if has_subtitle:
        sub.write_bytes(b"original")
    replace = Path.replace

    def reject_movie(src, dest):
        if dest == out:
            assert sub.read_bytes() == b"updated"
            raise PermissionError("busy movie")
        return replace(src, dest)

    monkeypatch.setattr(Path, "replace", reject_movie)
    with pytest.raises(PermissionError, match="busy movie"), staged_output(out) as stage:
        stage.write_bytes(b"second")
        stage.with_suffix(".srt").write_bytes(b"updated")
    assert out.read_bytes() == b"first"
    if has_subtitle:
        assert sub.read_bytes() == b"original"
    else:
        assert not sub.exists()
    assert set(tmp_path.iterdir()) == ({out, sub} if has_subtitle else {out})


def test_image_save_error_keeps_approved_file(tmp_path, monkeypatch):
    from pathlib import Path

    from PIL import Image

    import docufocus.export as writer

    out = tmp_path / "approved.png"
    out.write_bytes(b"original")
    pixel = Image.new("RGB", (16, 16))
    monkeypatch.setattr(writer, "render_frame", lambda *a, **kw: pixel)

    def interrupt(self, path, *args, **kwargs):
        Path(path).write_bytes(b"truncated")
        raise OSError("disk full")

    monkeypatch.setattr(Image.Image, "save", interrupt)
    with pytest.raises(OSError, match="disk full"):
        writer.export_preview_png(None, 0.1, out)
    assert out.read_bytes() == b"original"
    assert list(tmp_path.iterdir()) == [out]
