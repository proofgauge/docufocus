from pathlib import Path

from docufocus.storyboard import load_storyboard, parse_storyboard, storyboard_to_dict

YAML_BOARD = """
title: Test Board
theme: dark-doc
shots:
  - id: open
    duration: 2.0
    camera:
      from: {x: 0.5, y: 0.5, zoom: 1.0}
      to: {x: 0.48, y: 0.4, zoom: 1.4}
    highlight:
      region: {x: 0.1, y: 0.2, w: 0.5, h: 0.1}
      start: 0.2
      duration: 0.8
    callouts:
      - kind: underline
        region: {x: 0.1, y: 0.2, w: 0.5, h: 0.1}
      - kind: circle
        region: [0.6, 0.5, 0.2, 0.2]
    spotlight:
      region: {x: 0.1, y: 0.2, w: 0.5, h: 0.12}
    citation:
      source: Evening Ledger
      year: "1923"
      archive: Reading Room
    caption: Opening line.
"""


def test_parse_yaml_storyboard(tmp_path: Path) -> None:
    path = tmp_path / "board.yaml"
    path.write_text(YAML_BOARD, encoding="utf-8")
    board = load_storyboard(path)
    assert board.title == "Test Board"
    assert board.theme == "dark-doc"
    assert len(board.shots) == 1
    shot = board.shots[0]
    assert shot.camera_to.zoom == 1.4
    assert len(shot.highlights) == 1
    assert len(shot.callouts) == 2
    assert shot.spotlight is not None
    assert shot.citation is not None
    assert shot.citation.year == "1923"


def test_parse_json_storyboard(tmp_path: Path) -> None:
    path = tmp_path / "board.json"
    path.write_text(
        '{"title":"J","shots":[{"duration":1.5,"camera":{"to":{"zoom":1.2}}}]}',
        encoding="utf-8",
    )
    board = load_storyboard(path)
    assert board.shots[0].duration == 1.5
    assert board.shots[0].camera_to.zoom == 1.2


def test_scaled_storyboard_preserves_shot_count() -> None:
    board = parse_storyboard(
        {"title": "S", "shots": [{"duration": 2.0}, {"duration": 2.0, "caption": "B"}]}
    )
    scaled = board.scaled(6.0)
    assert abs(scaled.duration - 6.0) < 1e-9
    assert scaled.shots[1].caption == "B"


def test_roundtrip_dict() -> None:
    board = parse_storyboard(
        {
            "title": "R",
            "shots": [
                {
                    "id": "a",
                    "duration": 1.0,
                    "highlights": [{"region": {"x": 0.1, "y": 0.1, "w": 0.2, "h": 0.1}}],
                }
            ],
        }
    )
    again = parse_storyboard(storyboard_to_dict(board))
    assert again.shots[0].highlights[0].region.w == 0.2


def test_example_json_storyboard_loads() -> None:
    path = Path(__file__).resolve().parents[1] / "examples" / "newspaper.json"
    board = load_storyboard(path)
    assert board.source == "newspaper"
    assert board.shots[-1].callouts
    assert board.shots[-1].callouts[0].kind == "underline"


def test_rejects_empty_shots() -> None:
    try:
        parse_storyboard({"title": "x", "shots": []})
    except ValueError as exc:
        assert "shot" in str(exc)
    else:
        raise AssertionError("expected ValueError")
