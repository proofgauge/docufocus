from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))


@pytest.fixture
def tmp_png(tmp_path: Path) -> Path:
    from PIL import Image

    path = tmp_path / "archive-plate.png"
    Image.new("RGB", (640, 480), (180, 160, 120)).save(path)
    return path
