from docufocus.camera import crop_window
from docufocus.framing import fit_storyboard, max_zoom_for_region
from docufocus.project import RenderSettings, build_project
from docufocus.samples.catalog import generate_preset


def test_headline_region_fits_default_16_9() -> None:
    project = build_project(
        preset="newspaper",
        settings=RenderSettings(aspect="16:9", width=960),
    )
    shot = project.storyboard.shots[1]
    region = shot.highlights[0].region
    window = crop_window(
        shot.camera_to,
        project.source.width,
        project.source.height,
        960,
        540,
    )
    x, y, w, h = window.norm_rect_to_output(region.x, region.y, region.w, region.h)
    assert x >= -2
    assert x + w <= 962
    assert y >= -2
    assert y + h <= 542


def test_manuscript_marked_lines_stay_in_frame() -> None:
    project = build_project(
        preset="manuscript",
        settings=RenderSettings(aspect="16:9", width=960),
    )
    heading = project.storyboard.shots[1]
    lens = project.storyboard.shots[2]
    for shot, region in (
        (heading, heading.highlights[0].region),
        (lens, lens.highlights[0].region),
    ):
        window = crop_window(
            shot.camera_to,
            project.source.width,
            project.source.height,
            960,
            540,
        )
        x, y, w, h = window.norm_rect_to_output(region.x, region.y, region.w, region.h)
        assert x >= -4
        assert x + w <= 964
        assert y >= -4
        assert y + h <= 544


def test_fit_storyboard_reduces_impossible_zoom() -> None:
    asset = generate_preset("newspaper")
    project = build_project(preset="newspaper", settings=RenderSettings(width=640))
    fitted = fit_storyboard(project.storyboard, asset.image.size, (640, 360))
    region = fitted.shots[1].highlights[0].region
    allowed = max_zoom_for_region(region, asset.image.size[0], asset.image.size[1], 640, 360)
    assert fitted.shots[1].camera_to.zoom <= allowed + 1e-6


def test_newspaper_establish_keeps_headline_in_frame() -> None:
    project = build_project(
        preset="newspaper",
        settings=RenderSettings(aspect="16:9", width=960),
    )
    shot = project.storyboard.shots[0]
    region = shot.focus
    assert region is not None
    for pose in (shot.camera_from, shot.camera_to):
        window = crop_window(
            pose,
            project.source.width,
            project.source.height,
            960,
            540,
        )
        x, y, w, h = window.norm_rect_to_output(region.x, region.y, region.w, region.h)
        assert x >= -4
        assert x + w <= 964
        assert y >= -4
        assert y + h <= 544


def test_blueprint_establish_shows_the_whole_sheet() -> None:
    project = build_project(
        preset="blueprint",
        settings=RenderSettings(aspect="16:9", width=960),
    )
    shot = project.storyboard.shots[0]
    window = crop_window(
        shot.camera_from,
        project.source.width,
        project.source.height,
        960,
        540,
    )
    assert window.height >= project.source.height - 1.0
    assert window.width >= project.source.width - 1.0


def test_newspaper_establish_has_visible_camera_travel() -> None:
    project = build_project(
        preset="newspaper",
        settings=RenderSettings(aspect="16:9", width=960),
    )
    shot = project.storyboard.shots[0]
    start = crop_window(
        shot.camera_from,
        project.source.width,
        project.source.height,
        960,
        540,
    )
    end = crop_window(
        shot.camera_to,
        project.source.width,
        project.source.height,
        960,
        540,
    )
    travel = (
        abs(start.left - end.left)
        + abs(start.top - end.top)
        + abs(start.width - end.width)
        + abs(start.height - end.height)
    )
    assert travel > 40


def test_portrait_wide_shots_keep_document_width() -> None:
    for preset in ("newspaper", "manuscript", "blueprint"):
        project = build_project(
            preset=preset,
            settings=RenderSettings(aspect="9:16", width=360),
        )
        src_w = project.source.width
        src_h = project.source.height
        frame_w, frame_h = project.frame_size()
        shot = project.storyboard.shots[0]
        window = crop_window(shot.camera_to, src_w, src_h, frame_w, frame_h)
        assert window.width >= src_w - 1.0, (preset, window.width, src_w)
        assert shot.camera_to.zoom == 1.0
        assert abs(shot.camera_to.x - 0.5) < 1e-6


def test_portrait_text_shots_keep_document_width() -> None:
    cases = (
        ("newspaper", "column"),
        ("manuscript", "lens"),
        ("blueprint", "titleblock"),
    )
    for preset, shot_id in cases:
        project = build_project(
            preset=preset,
            settings=RenderSettings(aspect="9:16", width=360),
        )
        shot = next(item for item in project.storyboard.shots if item.id == shot_id)
        window = crop_window(
            shot.camera_to,
            project.source.width,
            project.source.height,
            *project.frame_size(),
        )
        assert window.width >= project.source.width - 1.0, (preset, shot_id, window.width)
        assert shot.camera_to.zoom == 1.0
        region = shot.highlights[0].region if shot.highlights else shot.callouts[0].region
        x, y, w, h = window.norm_rect_to_output(region.x, region.y, region.w, region.h)
        frame_w, frame_h = project.frame_size()
        assert x >= -4
        assert x + w <= frame_w + 4
        assert y >= -4
        assert y + h <= frame_h + 4


def test_example_storyboard_portrait_keeps_document_width() -> None:
    from pathlib import Path

    board = Path(__file__).resolve().parents[1] / "examples" / "newspaper.yaml"
    project = build_project(
        storyboard=board,
        settings=RenderSettings(aspect="9:16", width=360),
    )
    for shot_id in ("establish", "headline", "column"):
        shot = next(item for item in project.storyboard.shots if item.id == shot_id)
        window = crop_window(
            shot.camera_to,
            project.source.width,
            project.source.height,
            *project.frame_size(),
        )
        assert window.width >= project.source.width - 1.0, (shot_id, window.width)
        assert shot.camera_to.zoom == 1.0
    column = next(item for item in project.storyboard.shots if item.id == "column")
    assert column.callouts and column.callouts[0].kind == "underline"


def test_user_clipping_establish_keeps_the_masthead(tmp_path) -> None:
    path = tmp_path / "clipping.jpg"
    generate_preset("newspaper").image.save(path, format="JPEG", quality=88)
    project = build_project(
        image=path,
        settings=RenderSettings(aspect="16:9", width=960),
    )
    masthead = generate_preset("newspaper").landmarks["masthead"]
    shot = project.storyboard.shots[0]
    for pose in (shot.camera_from, shot.camera_to):
        window = crop_window(
            pose,
            project.source.width,
            project.source.height,
            960,
            540,
        )
        x, y, w, h = window.norm_rect_to_output(
            masthead.x, masthead.y, masthead.w, masthead.h
        )
        assert y >= -6
        assert y + h <= 546
        assert x >= -8
        assert x + w <= 968
