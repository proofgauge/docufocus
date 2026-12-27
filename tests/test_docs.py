from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
PROOF_LIMIT = int(1.2 * 1024 * 1024)
GIF_LIMIT = int(1.5 * 1024 * 1024)


def test_readme_embeds_proof_assets() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "docs/proof-sheet.png" in readme
    assert "docs/demo.gif" in readme
    assert "/opt/cursor/artifacts" not in readme
    assert "origin.cursor.com" not in readme


def test_proof_assets_exist_and_fit_limits() -> None:
    proof = ROOT / "docs" / "proof-sheet.png"
    demo = ROOT / "docs" / "demo.gif"
    assert proof.is_file()
    assert demo.is_file()
    assert proof.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    assert demo.read_bytes()[:6] in {b"GIF87a", b"GIF89a"}
    assert proof.stat().st_size <= PROOF_LIMIT
    assert demo.stat().st_size <= GIF_LIMIT


def test_demo_gif_keeps_red_ink_callouts() -> None:
    with Image.open(ROOT / "docs" / "demo.gif") as gif:
        red_frames = 0
        peak = 0
        for index in range(gif.n_frames):
            gif.seek(index)
            arr = np.asarray(gif.convert("RGB")).astype(np.int16)
            red = (
                (arr[:, :, 0] > 110)
                & (arr[:, :, 0] > arr[:, :, 1] + 35)
                & (arr[:, :, 0] > arr[:, :, 2] + 35)
                & (arr[:, :, 1] < 110)
            )
            count = int(red.sum())
            peak = max(peak, count)
            if count > 80:
                red_frames += 1
        assert gif.n_frames >= 30
    assert red_frames >= 8
    assert peak > 400


def test_pyproject_homepage_and_license() -> None:
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert 'Homepage = "https://github.com/proofgauge/docufocus"' in text
    assert "/opt/cursor/artifacts" not in text
    assert "origin.cursor.com" not in text
    license_text = (ROOT / "LICENSE").read_text(encoding="utf-8")
    assert "MIT License" in license_text
    assert "proofgauge" in license_text
