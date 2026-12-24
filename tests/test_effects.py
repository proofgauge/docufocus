from PIL import Image

from docufocus.camera import CameraPose, crop_window
from docufocus.effects import (
    apply_callouts,
    apply_highlights,
    apply_lower_third,
    apply_spotlight,
    layout_scale,
)
from docufocus.geometry import Rect
from docufocus.storyboard import Callout, Citation, Highlight, Spotlight
from docufocus.themes import get_theme, parse_hex_color


def _window():
    return crop_window(CameraPose(0.5, 0.5, 1.0), 640, 360, 320, 180)


def test_highlight_changes_pixels() -> None:
    frame = Image.new("RGB", (320, 180), (210, 196, 160))
    out = apply_highlights(
        frame,
        _window(),
        [Highlight(Rect(0.2, 0.3, 0.5, 0.12), start=0.0, duration=0.5)],
        0.5,
        (232, 176, 64),
        parse_hex_color,
    )
    assert out.tobytes() != frame.tobytes()


def test_highlight_lifts_dark_cyanotype() -> None:
    frame = Image.new("RGB", (320, 180), (28, 62, 108))
    out = apply_highlights(
        frame,
        _window(),
        [Highlight(Rect(0.2, 0.3, 0.5, 0.2), start=0.0, duration=0.4)],
        0.4,
        (236, 196, 86),
        parse_hex_color,
    )
    before = frame.getpixel((160, 80))
    after = out.getpixel((160, 80))
    assert sum(after) > sum(before)
    assert after[0] > before[0]
    # The wash must stay cyanotype-blue rather than turning into a beige sticker.
    assert after[2] > after[0]


def test_underline_stays_on_marked_line() -> None:
    frame = Image.new("RGB", (320, 180), (210, 196, 160))
    region = Rect(0.2, 0.30, 0.4, 0.10)
    out = apply_callouts(
        frame,
        _window(),
        [Callout("underline", region, start=0.0, duration=0.4)],
        0.4,
        (168, 28, 32),
    )
    # Baseline of the region is near y=0.40 of the 180px frame (72px).
    # The stroke sits just below that baseline, not through the glyphs.
    red_rows = []
    for y in range(180):
        for x in range(70, 180):
            r, g, b = out.getpixel((x, y))
            if r > 120 and r > g + 40 and r > b + 40:
                red_rows.append(y)
                break
    assert red_rows
    assert max(red_rows) <= 90
    assert min(red_rows) >= 70


def test_multiline_underline_stays_close_to_the_block() -> None:
    frame = Image.new("RGB", (320, 180), (210, 196, 160))
    region = Rect(0.18, 0.22, 0.42, 0.28)
    out = apply_callouts(
        frame,
        _window(),
        [Callout("underline", region, start=0.0, duration=0.4)],
        0.4,
        (168, 28, 32),
    )
    red_rows = []
    for y in range(180):
        for x in range(60, 190):
            r, g, b = out.getpixel((x, y))
            if r > 120 and r > g + 40 and r > b + 40:
                red_rows.append(y)
                break
    assert red_rows
    block_bottom = int(round((0.22 + 0.28) * 180))
    assert min(red_rows) >= block_bottom - 1
    assert max(red_rows) <= block_bottom + 10


def test_callouts_underline_and_circle() -> None:
    frame = Image.new("RGB", (320, 180), (210, 196, 160))
    out = apply_callouts(
        frame,
        _window(),
        [
            Callout("underline", Rect(0.2, 0.3, 0.4, 0.1), start=0.0, duration=0.4),
            Callout("circle", Rect(0.55, 0.4, 0.2, 0.2), start=0.0, duration=0.4),
        ],
        0.4,
        (168, 28, 32),
    )
    assert out.tobytes() != frame.tobytes()


def test_spotlight_dims_corners() -> None:
    frame = Image.new("RGB", (320, 180), (200, 190, 170))
    out = apply_spotlight(
        frame,
        _window(),
        Spotlight(Rect(0.35, 0.35, 0.3, 0.3), start=0.0, fade=0.1),
        0.2,
        0.7,
        (10, 8, 6),
    )
    corner = out.getpixel((2, 2))
    center = out.getpixel((160, 90))
    assert sum(corner) < sum(center)


def test_lower_third_draws_citation() -> None:
    frame = Image.new("RGB", (640, 360), (40, 32, 24))
    theme = get_theme("archival-warm")
    out = apply_lower_third(
        frame,
        Citation(source="The Evening Ledger", year="1923", archive="Reading Room", start=0.0),
        0.6,
        3.0,
        theme,
        1.0,
        film_t=0.6,
        film_duration=11.6,
    )
    held = apply_lower_third(
        frame,
        Citation(source="The Evening Ledger", year="1923", archive="Reading Room", start=0.0),
        2.95,
        3.0,
        theme,
        1.0,
        film_t=5.5,
        film_duration=11.6,
        continued=True,
    )
    assert out.tobytes() != frame.tobytes()
    assert held.tobytes() != frame.tobytes()


def test_layout_scale_matches_across_aspects() -> None:
    assert abs(layout_scale(1280, 720) - 1.0) < 1e-9
    assert abs(layout_scale(720, 1280) - 1.0) < 1e-9


def test_portrait_lower_third_keeps_title_inside_plate() -> None:
    frame = Image.new("RGB", (540, 960), (210, 196, 160))
    theme = get_theme("archival-warm")
    citation = Citation(
        source="North Pier Winch & Light",
        year="8 November 1923",
        archive="Lowhaven Harbour Engineer's Office",
        start=0.0,
    )
    out = apply_lower_third(frame, citation, 0.8, 3.0, theme, 1.0)
    plate_right = 0
    title_right = 0
    for y in range(820, 950):
        for x in range(540):
            r, g, b = out.getpixel((x, y))
            if r < 40 and g < 32 and b < 28:
                plate_right = max(plate_right, x)
            if r > 230 and g > 210 and b > 180:
                title_right = max(title_right, x)
    assert plate_right > 240
    assert title_right <= plate_right + 2
