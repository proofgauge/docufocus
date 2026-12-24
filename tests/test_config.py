from docufocus.config import merge_config
from docufocus.geometry import parse_rect


def test_merge_cli_overrides_file() -> None:
    cfg = merge_config(
        {"theme": "dark-doc", "fps": 12, "preset": "blueprint"},
        {"theme": "museum-clean", "fps": 30, "grain": 0.2},
    )
    settings = cfg.resolved_settings()
    assert settings.theme == "dark-doc"
    assert settings.fps == 12
    assert settings.grain == 0.2
    assert cfg.preset == "blueprint"


def test_default_preset_when_nothing_specified() -> None:
    cfg = merge_config({}, {})
    assert cfg.preset == "newspaper"


def test_parse_rect_from_list_and_dict() -> None:
    a = parse_rect([0.1, 0.2, 0.3, 0.4])
    b = parse_rect({"x": 0.1, "y": 0.2, "width": 0.3, "height": 0.4})
    assert a == b
