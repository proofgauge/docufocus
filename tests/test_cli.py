from pathlib import Path

from docufocus.cli import main


def test_root_help_lists_render_flags(capsys) -> None:
    try:
        main(["--help"])
    except SystemExit as exc:
        assert exc.code == 0
    out = capsys.readouterr().out
    assert "--preset" in out
    assert "--storyboard" in out
    assert "--export-srt" in out
    assert "studio" in out
    assert "preview" in out


def test_version(capsys) -> None:
    try:
        main(["--version"])
    except SystemExit as exc:
        assert exc.code == 0
    out = capsys.readouterr().out
    assert "1.0.0" in out


def test_presets_and_themes(capsys) -> None:
    assert main(["presets"]) == 0
    assert "newspaper" in capsys.readouterr().out
    assert main(["themes"]) == 0
    assert "archival-warm" in capsys.readouterr().out


def test_preview_png(tmp_path: Path) -> None:
    out = tmp_path / "frame.png"
    code = main(
        [
            "preview",
            "--preset",
            "manuscript",
            "--theme",
            "dark-doc",
            "--width",
            "320",
            "--time",
            "1.2",
            "-o",
            str(out),
        ]
    )
    assert code == 0
    assert out.is_file()
    assert out.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def test_implicit_render_short_mp4(tmp_path: Path) -> None:
    out = tmp_path / "out.mp4"
    code = main(
        [
            "--preset",
            "blueprint",
            "--theme",
            "newspaper-noir",
            "--aspect",
            "16:9",
            "--fps",
            "6",
            "--duration",
            "0.5",
            "--width",
            "320",
            "--grain",
            "0.2",
            "--vignette",
            "0.4",
            "--highlight-color",
            "#d6ba48",
            "--font-scale",
            "1.0",
            "--export-srt",
            "-o",
            str(out),
        ]
    )
    assert code == 0
    assert out.is_file()
    assert out.with_suffix(".srt").is_file()


def test_samples_and_init_storyboard(tmp_path: Path) -> None:
    sample_dir = tmp_path / "samples"
    assert main(["samples", "-o", str(sample_dir), "--preset", "newspaper"]) == 0
    assert (sample_dir / "newspaper.png").is_file()
    board = tmp_path / "storyboard.yaml"
    assert main(["init-storyboard", "--preset", "manuscript", "-o", str(board)]) == 0
    text = board.read_text(encoding="utf-8")
    assert "shots:" in text


def test_config_file(tmp_path: Path) -> None:
    cfg = tmp_path / "cfg.yaml"
    out = tmp_path / "from-config.png"
    cfg.write_text(
        "preset: newspaper\ntheme: museum-clean\nwidth: 320\noutput: " + str(out) + "\n",
        encoding="utf-8",
    )
    assert main(["preview", "--config", str(cfg), "--time", "0.4"]) == 0
    assert out.is_file()


def test_missing_image_errors(tmp_path: Path) -> None:
    code = main(
        ["preview", "--image", str(tmp_path / "missing.png"), "-o", str(tmp_path / "x.png")]
    )
    assert code == 2
