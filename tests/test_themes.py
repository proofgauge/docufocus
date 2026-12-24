from docufocus.themes import THEMES, get_theme, parse_hex_color


def test_required_themes_exist() -> None:
    for name in ("archival-warm", "newspaper-noir", "dark-doc", "museum-clean"):
        theme = get_theme(name)
        assert theme.name == name
        assert theme.grain >= 0
        assert 0 <= theme.vignette <= 1


def test_unknown_theme() -> None:
    try:
        get_theme("sepia-pop")
    except ValueError as exc:
        assert "Unknown theme" in str(exc)
    else:
        raise AssertionError("expected ValueError")


def test_parse_hex_color() -> None:
    assert parse_hex_color("#E8B040") == (232, 176, 64)
    assert parse_hex_color("abc") == (170, 187, 204)


def test_theme_table_complete() -> None:
    assert set(THEMES) == {"archival-warm", "newspaper-noir", "dark-doc", "museum-clean"}
