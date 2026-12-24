from PIL import Image

from docufocus.camera import (
    CameraPose,
    crop_window,
    interpolate_pose,
    micro_jitter,
    sample_camera,
    window_letterboxed,
)


def test_pose_clamps_zoom_and_unit_square() -> None:
    pose = CameraPose(-0.2, 1.4, 0.4).clamped()
    assert pose.x == 0.0
    assert pose.y == 1.0
    assert pose.zoom == 1.0


def test_crop_window_can_reach_masthead_on_portrait_source() -> None:
    # A tall clipping in 16:9 must still be able to frame the top of the page.
    window = crop_window(CameraPose(0.5, 0.11, 1.55), 1800, 2400, 1280, 720)
    assert window.top <= 1.0
    assert window.top + window.height <= 2400 + 1e-6


def test_interpolate_uses_cubic_easing() -> None:
    start = CameraPose(0.5, 0.5, 1.0)
    end = CameraPose(0.4, 0.3, 2.0)
    mid = interpolate_pose(start, end, 0.5, "cubic")
    assert abs(mid.zoom - 1.5) < 1e-6
    early = interpolate_pose(start, end, 0.1, "cubic")
    assert early.zoom < 1.1


def test_crop_window_is_subpixel_and_inside_source() -> None:
    pose = CameraPose(0.51, 0.49, 1.35)
    window = crop_window(pose, 1200, 1800, 640, 360, jitter=(0.37, -0.22))
    assert window.left >= 0
    assert window.top >= 0
    assert window.left + window.width <= 1200 + 1e-6
    assert window.top + window.height <= 1800 + 1e-6
    assert abs(window.width / window.height - 640 / 360) < 1e-6
    subpixel = abs(window.left - round(window.left)) > 0.01
    subpixel = subpixel or abs(window.top - round(window.top)) > 0.01
    assert subpixel


def test_landscape_sheet_fits_inside_16_9() -> None:
    window = crop_window(CameraPose(0.5, 0.5, 1.0), 2400, 1680, 1280, 720)
    assert window_letterboxed(window)
    assert window.height >= 1679
    assert window.width > 2400


def test_sample_camera_returns_output_size() -> None:
    image = Image.new("RGB", (800, 600), (120, 90, 60))
    window = crop_window(CameraPose(0.5, 0.5, 1.2), 800, 600, 320, 180)
    frame = sample_camera(image, window)
    assert frame.size == (320, 180)
    assert frame.mode == "RGB"


def test_micro_jitter_is_deterministic_and_bounded() -> None:
    a = micro_jitter(1.25, 0.55)
    b = micro_jitter(1.25, 0.55)
    assert a == b
    assert abs(a[0]) < 1.0
    assert micro_jitter(1.25, 0.0) == (0.0, 0.0)


def test_source_to_output_maps_center() -> None:
    window = crop_window(CameraPose(0.5, 0.5, 1.0), 1000, 1000, 200, 200)
    ox, oy = window.source_to_output(500, 500)
    assert abs(ox - 100) < 1.0
    assert abs(oy - 100) < 1.0


def test_portrait_frame_fits_document_width() -> None:
    window = crop_window(CameraPose(0.5, 0.5, 1.0), 1760, 2280, 360, 640)
    assert window.width >= 1759
    assert abs(window.width / window.height - 360 / 640) < 1e-6


def test_portrait_manuscript_establish_keeps_leaf_width() -> None:
    from docufocus.project import RenderSettings, build_project

    project = build_project(
        preset="manuscript",
        settings=RenderSettings(aspect="9:16", width=360, grain=0.0),
    )
    window = crop_window(
        project.storyboard.shots[0].camera_to,
        project.source.width,
        project.source.height,
        *project.frame_size(),
    )
    assert window.width >= project.source.width - 1.0


def test_portrait_letterbox_uses_blurred_backdrop() -> None:
    image = Image.new("RGB", (800, 600), (168, 132, 84))
    window = crop_window(CameraPose(0.5, 0.5, 1.0), 800, 600, 180, 320)
    assert window_letterboxed(window)
    frame = sample_camera(image, window)
    assert frame.size == (180, 320)
    top = frame.getpixel((90, 8))
    # Bars must carry a darkened wash of the document, not a flat near-black fill.
    assert sum(top) > 40
    assert top[0] > top[2]
