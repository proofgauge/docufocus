from pathlib import Path

from PIL import Image, ImageDraw

from docufocus.samples.catalog import (
    content_landmarks,
    default_storyboard,
    generate_preset,
    list_presets,
    load_user_image,
)


def test_all_presets_generate_images_and_landmarks() -> None:
    for name in list_presets():
        asset = generate_preset(name)
        assert asset.image.mode == "RGB"
        assert asset.image.size[0] >= 800
        assert asset.image.size[1] >= 800
        assert asset.landmarks
        for rect in asset.landmarks.values():
            assert 0.0 <= rect.x <= 1.0
            assert 0.0 <= rect.y <= 1.0
            assert rect.w > 0 and rect.h > 0
        board = default_storyboard(asset)
        assert board.duration > 8
        assert board.shots[0].citation is not None


def test_preset_aliases() -> None:
    assert generate_preset("parchment").name == "manuscript"
    assert generate_preset("clipping").name == "newspaper"
    assert generate_preset("diagram").name == "blueprint"


def test_user_image_loader(tmp_png) -> None:
    asset = load_user_image(tmp_png)
    assert asset.name == "user"
    assert asset.image.size == (640, 480)
    board = default_storyboard(asset)
    assert len(board.shots) >= 3


def test_manuscript_line_landmarks_hug_the_hand() -> None:
    asset = generate_preset("manuscript")
    first = asset.landmarks["first-line"]
    lens = asset.landmarks["lens-line"]
    # Marks should follow the written line, not the full leaf width.
    assert first.w < 0.62
    assert lens.w < 0.62
    assert first.x > 0.18


def test_blueprint_title_landmark_is_the_heading_row() -> None:
    asset = generate_preset("blueprint")
    title = asset.landmarks["title"]
    block = asset.landmarks["titleblock"]
    assert title.y >= block.y - 1e-6
    assert title.y + title.h <= block.y + block.h * 0.42
    assert title.w < block.w * 0.72
    board = default_storyboard(asset)
    last = board.shots[-1]
    assert last.callouts[0].region.y == title.y
    assert last.highlights[0].region.w < block.w * 0.72


def test_sample_documents_fill_the_source_frame() -> None:
    newspaper = generate_preset("newspaper")
    manuscript = generate_preset("manuscript")
    blueprint = generate_preset("blueprint")
    assert newspaper.landmarks["clipping"].w > 0.98
    assert manuscript.landmarks["leaf"].w > 0.98
    assert blueprint.landmarks["sheet"].w > 0.98
    # Deckle corners may be aged backing, but the sheet centre must be paper.
    npx = newspaper.image.getpixel((newspaper.image.size[0] // 2, 24))
    assert sum(npx) > 280
    mpx = manuscript.image.getpixel((manuscript.image.size[0] // 2, 40))
    assert mpx[0] > 140 and mpx[0] > mpx[2]
    bpx = blueprint.image.getpixel((blueprint.image.size[0] // 2, 20))
    assert bpx[2] > bpx[0]


def test_user_newspaper_landmarks_hug_the_headline(tmp_path: Path) -> None:
    source = generate_preset("newspaper").image
    path = tmp_path / "clipping.jpg"
    source.save(path, format="JPEG", quality=88)
    marks = content_landmarks(Image.open(path))
    headline = generate_preset("newspaper").landmarks["headline"]
    upper = marks["upper"]
    detail = marks["detail"]
    plate = generate_preset("newspaper").landmarks["plate"]
    assert upper.w > 0.78
    assert upper.h < 0.08
    assert upper.y < headline.y + 0.04
    assert upper.y + upper.h > headline.y
    assert abs(upper.cx - headline.cx) < 0.08
    # The photograph plate should win the compact detail window.
    assert abs(detail.cx - plate.cx) < 0.10
    assert abs(detail.cy - plate.cy) < 0.06
    assert detail.y < plate.y + 0.03
    assert detail.y + detail.h > plate.y + plate.h - 0.02
    assert 0.12 < detail.h < 0.26
    assert detail.w < 0.46
    board = default_storyboard(load_user_image(path))
    assert board.shots[0].camera_from.y < 0.28
    assert board.shots[1].highlights[0].region.w > 0.78


def test_painting_landmarks_find_the_motif() -> None:
    canvas = Image.new("RGB", (640, 420), (92, 68, 42))
    draw = ImageDraw.Draw(canvas)
    draw.rectangle((48, 36, 250, 78), fill=(28, 22, 16))
    draw.ellipse((250, 140, 430, 320), fill=(196, 154, 72))
    marks = content_landmarks(canvas)
    detail = marks["detail"]
    # Gold disc sits at x 250–430, y 140–320 on a 640×420 canvas.
    assert detail.w < 0.50
    assert detail.h > 0.28
    assert abs(detail.cx - 0.531) < 0.08
    assert abs(detail.cy - 0.548) < 0.08
    assert detail.y < 0.40
    assert detail.y + detail.h > 0.70


def test_blueprint_lamp_highlight_hugs_the_housing() -> None:
    asset = generate_preset("blueprint")
    house = asset.landmarks["lamp-house"]
    lamp = asset.landmarks["lamp"]
    assert house.w < lamp.w
    assert house.h < lamp.h
    board = default_storyboard(asset)
    lamp_shot = next(shot for shot in board.shots if shot.id == "lamp")
    assert lamp_shot.highlights[0].region.h == house.h
    assert lamp_shot.callouts[0].region.w == lamp.w
