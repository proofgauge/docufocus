"""Generate README proof sheet and demo GIF from the built-in engine."""

from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw

from docufocus.export import require_ffmpeg
from docufocus.fonts import load_font
from docufocus.project import RenderSettings, build_project
from docufocus.render import render_frame
from docufocus.samples.catalog import generate_preset

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
PROOF_LIMIT = int(1.2 * 1024 * 1024)
GIF_LIMIT = int(1.5 * 1024 * 1024)


def _label(draw: ImageDraw.ImageDraw, xy: tuple[int, int], text: str) -> None:
    font = load_font("sans-bold", 18)
    draw.text(xy, text, font=font, fill=(232, 214, 176))


def build_proof_sheet(path: Path) -> Path:
    tiles: list[tuple[str, Image.Image]] = []
    for name in ("newspaper", "manuscript", "blueprint"):
        source = generate_preset(name).image.copy()
        source.thumbnail((420, 280), Image.Resampling.LANCZOS)
        tiles.append((f"Sample · {name}", source))

    shots = [
        ("newspaper", "archival-warm", 5.7, "Theme · archival-warm"),
        ("manuscript", "archival-warm", 5.4, "Manuscript sweep"),
        ("blueprint", "archival-warm", 8.0, "Blueprint lamp wash"),
        ("newspaper", "newspaper-noir", 5.7, "Theme · newspaper-noir"),
        ("newspaper", "dark-doc", 5.7, "Theme · dark-doc"),
        ("newspaper", "museum-clean", 5.7, "Theme · museum-clean"),
    ]
    for preset, theme, time_s, label in shots:
        project = build_project(
            preset=preset,
            settings=RenderSettings(theme=theme, width=640, fps=12, grain=0.28),
        )
        frame = render_frame(project, time_s, size=(640, 360))
        frame.thumbnail((420, 236), Image.Resampling.LANCZOS)
        tiles.append((label, frame))

    cols = 3
    tile_w, tile_h = 420, 280
    pad = 18
    header = 64
    rows = (len(tiles) + cols - 1) // cols
    sheet = Image.new(
        "RGB",
        (pad + cols * (tile_w + pad), header + pad + rows * (tile_h + 36 + pad)),
        (16, 14, 12),
    )
    draw = ImageDraw.Draw(sheet)
    title = load_font("serif-bold", 28)
    draw.text((pad, 18), "DocuFocus 1.0  ·  archival proof sheet", font=title, fill=(236, 220, 186))

    for index, (label, image) in enumerate(tiles):
        row, col = divmod(index, cols)
        x = pad + col * (tile_w + pad)
        y = header + pad + row * (tile_h + 36 + pad)
        canvas = Image.new("RGB", (tile_w, tile_h), (10, 9, 8))
        ox = (tile_w - image.size[0]) // 2
        oy = (tile_h - image.size[1]) // 2
        canvas.paste(image, (ox, oy))
        sheet.paste(canvas, (x, y))
        _label(draw, (x, y + tile_h + 8), label)

    path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(path, format="PNG", optimize=True, compress_level=9)
    # Prefer a slightly smaller truecolour sheet over a posterized palette PNG.
    target = int(PROOF_LIMIT * 0.92)
    scale = 1.0
    current = sheet
    while path.stat().st_size > target and scale > 0.78:
        scale -= 0.04
        current = sheet.resize(
            (max(640, int(sheet.width * scale)), max(480, int(sheet.height * scale))),
            Image.Resampling.LANCZOS,
        )
        current.save(path, format="PNG", optimize=True, compress_level=9)
    if path.stat().st_size > PROOF_LIMIT:
        packed = current.quantize(
            colors=256,
            method=Image.Quantize.MEDIANCUT,
            dither=Image.Dither.FLOYDSTEINBERG,
        )
        packed.save(path, format="PNG", optimize=True, compress_level=9)
    return path


def build_demo_gif(path: Path) -> Path:
    project = build_project(
        preset="newspaper",
        settings=RenderSettings(
            theme="archival-warm",
            aspect="16:9",
            width=400,
            fps=6,
            grain=0.12,
            duration=6.4,
        ),
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg = require_ffmpeg()
    with tempfile.TemporaryDirectory(prefix="docufocus-demo-") as tmp:
        frames = Path(tmp) / "frames"
        frames.mkdir(parents=True, exist_ok=True)
        # Compress the full newspaper story so the reel shows masthead, headline,
        # plate circle, and lede underline without exceeding the GIF budget.
        demo_duration = project.duration
        count = max(1, int(round(demo_duration * project.fps)))
        for index in range(count):
            frame = render_frame(project, index / project.fps, size=(400, 224))
            frame.save(frames / f"frame_{index:05d}.png", format="PNG")
        palette = Path(tmp) / "palette.png"
        pattern = str(frames / "frame_%05d.png")
        subprocess.run(
            [
                ffmpeg,
                "-y",
                "-framerate",
                "6",
                "-i",
                pattern,
                "-vf",
                "palettegen=max_colors=48:stats_mode=diff",
                str(palette),
            ],
            check=True,
            capture_output=True,
        )
        subprocess.run(
            [
                ffmpeg,
                "-y",
                "-framerate",
                "6",
                "-i",
                pattern,
                "-i",
                str(palette),
                "-lavfi",
                "paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle",
                str(path),
            ],
            check=True,
            capture_output=True,
        )
    return path


def main() -> None:
    proof = build_proof_sheet(DOCS / "proof-sheet.png")
    demo = build_demo_gif(DOCS / "demo.gif")
    proof_size = proof.stat().st_size
    demo_size = demo.stat().st_size
    print(f"Wrote {proof} ({proof_size} bytes)")
    print(f"Wrote {demo} ({demo_size} bytes)")
    if proof_size > PROOF_LIMIT:
        raise SystemExit(f"proof sheet exceeds {PROOF_LIMIT} bytes")
    if demo_size > GIF_LIMIT:
        raise SystemExit(f"demo GIF exceeds {GIF_LIMIT} bytes")


if __name__ == "__main__":
    main()
