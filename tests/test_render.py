import numpy as np
from PIL import Image

from docufocus.camera import crop_window
from docufocus.project import RenderSettings, build_project
from docufocus.render import locate_shot, render_frame


def test_render_frame_newspaper_16_9() -> None:
    project = build_project(
        preset="newspaper",
        settings=RenderSettings(theme="archival-warm", aspect="16:9", width=320, fps=8),
    )
    frame = render_frame(project, 1.6, size=(320, 180))
    assert isinstance(frame, Image.Image)
    assert frame.size == (320, 180)
    assert frame.mode == "RGB"
    # The frame should not be a flat fill.
    extrema = frame.convert("L").getextrema()
    assert extrema[1] - extrema[0] > 20


def test_render_all_themes_and_portrait() -> None:
    for theme in ("newspaper-noir", "dark-doc", "museum-clean"):
        project = build_project(
            preset="manuscript",
            settings=RenderSettings(theme=theme, aspect="9:16", width=180, fps=8),
        )
        frame = render_frame(project, 2.0)
        assert frame.size == project.frame_size()
        assert frame.size[1] > frame.size[0]


def test_highlight_and_spotlight_can_be_disabled() -> None:
    project = build_project(
        preset="blueprint",
        settings=RenderSettings(width=320, fps=8, grain=0.0, vignette=0.0),
    )
    a = render_frame(
        project, 5.2, size=(320, 180), highlight_enabled=True, spotlight_enabled=True
    )
    b = render_frame(
        project, 5.2, size=(320, 180), highlight_enabled=False, spotlight_enabled=False
    )
    assert a.tobytes() != b.tobytes()


def test_locate_shot_progresses() -> None:
    project = build_project(preset="newspaper", settings=RenderSettings(width=320))
    board = project.timeline()
    first = locate_shot(board, 0.1)
    later = locate_shot(board, board.duration - 0.1)
    assert first.index == 0
    assert later.index == len(board.shots) - 1


def test_establish_frames_stay_on_the_document() -> None:
    cases = (
        ("newspaper", lambda px: sum(px) > 220),
        ("manuscript", lambda px: px[0] > 120 and px[0] > px[2]),
        ("blueprint", lambda px: px[2] > px[0] + 20),
    )
    for preset, predicate in cases:
        project = build_project(
            preset=preset,
            settings=RenderSettings(
                theme="archival-warm", aspect="16:9", width=320, fps=8, grain=0.0
            ),
        )
        frame = render_frame(project, 0.35, size=(320, 180))
        sample = frame.getpixel((160, 10))
        assert predicate(sample), (preset, sample)


def test_user_image_render(tmp_png) -> None:
    project = build_project(
        image=tmp_png,
        settings=RenderSettings(theme="museum-clean", width=320, duration=4.0),
    )
    frame = render_frame(project, 1.0, size=(320, 180))
    assert frame.size == (320, 180)


def test_newspaper_column_underline_stays_on_the_lede() -> None:
    project = build_project(
        preset="newspaper",
        settings=RenderSettings(aspect="16:9", width=640, grain=0.0, vignette=0.0),
    )
    frame = render_frame(project, 11.2, size=(640, 360))
    arr = np.asarray(frame).astype(np.int16)
    # Isolate red-ink strokes from warm paper and amber marker wash.
    red = (
        (arr[:, :, 0] > 120)
        & (arr[:, :, 1] < 100)
        & (arr[:, :, 2] < 100)
        & (arr[:, :, 0] > arr[:, :, 1] + 40)
    )
    shot = project.storyboard.shots[3]
    region = shot.callouts[0].region
    window = crop_window(
        shot.camera_to,
        project.source.width,
        project.source.height,
        640,
        360,
    )
    x, y, w, h = window.norm_rect_to_output(region.x, region.y, region.w, region.h)
    x0 = max(0, int(x) - 4)
    x1 = min(640, int(x + w) + 4)
    band0 = max(0, int(y + h - 4))
    band1 = min(360, int(y + h + 18))
    rows = np.where(red[band0:band1, x0:x1].sum(axis=1) > 6)[0]
    assert rows.size
    # A second paragraph underline would fall below this band.
    below = red[band1 : min(360, band1 + 24), x0:x1].sum()
    assert below < 12
