# DocuFocus

![DocuFocus proof sheet](docs/proof-sheet.png)

![DocuFocus demo](docs/demo.gif)

Studio-grade documentary animation for archival documents, manuscripts, newspapers, and historical paintings. DocuFocus turns a still page into a Ken Burns sequence with highlighter sweeps, red-ink callouts, spotlight vignettes, paper grain, and citation lower-thirds.

Version 1.0.0 · MIT · Python 3.11+ · CPU only

## Install

```bash
python3 -m pip install -e .
```

FFmpeg must be on `PATH` for MP4 and GIF export. PNG frames and the local studio do not require FFmpeg.

## Quick start

```bash
docufocus --preset newspaper --theme archival-warm -o ledger.mp4
docufocus preview --preset manuscript --time 4.8 -o heading.png
docufocus studio --host 127.0.0.1 --port 8772 --no-open
```

Built-in presets need no external artwork:

| Preset | Alias | Document |
| --- | --- | --- |
| `newspaper` | `clipping` | 1923 *Evening Ledger* clipping |
| `manuscript` | `parchment` | Harbour keepers' parchment note |
| `blueprint` | `diagram` | Cyanotype winch-and-light drawing |

Any user PNG or JPG can be animated with `--image`.

## CLI

```text
docufocus [--preset NAME] [--storyboard FILE] [--image FILE]
          [--theme NAME] [--aspect 16:9|9:16] [--fps N] [--duration SEC]
          [--grain AMOUNT] [--vignette AMOUNT] [--highlight-color HEX]
          [--font-scale N] [--audio FILE] [--export-srt]
          [--config FILE] [-o OUTPUT]
```

| Flag | Purpose |
| --- | --- |
| `--preset` | Built-in archival generator |
| `--storyboard` | YAML or JSON shot list |
| `--image` | User PNG or JPG |
| `--theme` | `archival-warm`, `newspaper-noir`, `dark-doc`, `museum-clean` |
| `--aspect` | `16:9` or `9:16` |
| `--fps` | Frames per second |
| `--duration` | Rescale the storyboard to this length |
| `--grain` | Paper / film grain, `0`–`1` |
| `--vignette` | Edge falloff, `0`–`1` |
| `--highlight-color` | Marker colour, `#RGB` or `#RRGGBB` |
| `--font-scale` | Lower-third type scale |
| `--audio` | Soundtrack mixed into the MP4 |
| `--export-srt` | Write a sidecar `.srt` from shot captions |
| `--config` | YAML or JSON defaults |
| `-o` / `--output` | `.mp4`, `.gif`, `.png`, or a frames directory |

Other commands:

```bash
docufocus samples -o docufocus-samples
docufocus init-storyboard --preset blueprint -o storyboard.yaml
docufocus presets
docufocus themes
docufocus render --preset newspaper --frames-dir frames -o ledger.mp4
```

Output formats:

- H.264 MP4, `yuv420p`, `+faststart`
- GIF via FFmpeg `palettegen` / `paletteuse`
- PNG frame sequences

## Storyboard

A storyboard is a YAML or JSON mapping with `shots`. Camera poses use normalized source coordinates (`x`, `y`) and a zoom of `1.0` or greater. Regions use `x`, `y`, `w`, `h` in the same 0–1 space.

```yaml
title: Harbor Light Restored
source: newspaper
theme: archival-warm
shots:
  - id: headline
    duration: 3.2
    easing: cubic
    camera:
      from: {x: 0.50, y: 0.23, zoom: 1.18}
      to: {x: 0.50, y: 0.23, zoom: 1.28}
    highlights:
      - region: {x: 0.13, y: 0.21, w: 0.74, h: 0.03}
        start: 0.35
        duration: 1.1
    callouts:
      - kind: underline   # or circle
        region: {x: 0.13, y: 0.21, w: 0.74, h: 0.03}
        start: 1.4
        duration: 0.9
    spotlight:
      region: {x: 0.10, y: 0.18, w: 0.80, h: 0.10}
    citation:
      source: The Evening Ledger
      year: 8 November 1923
      archive: Lowhaven Municipal Reading Room
    caption: Harbor light restored after the autumn gale.
```

See `examples/newspaper.yaml`, `examples/newspaper.json`, and `examples/docufocus.yaml`.

## Themes

| Theme | Look |
| --- | --- |
| `archival-warm` | Warm paper, amber marker, serif citation |
| `newspaper-noir` | High-contrast monochrome newsreel |
| `dark-doc` | Cool shadows, restrained saturation |
| `museum-clean` | Neutral gallery light, pale lower-third |

## Studio

```bash
docufocus studio --host 127.0.0.1 --port 8772 --no-open
```

The local studio is a dark-mode single-page app served by the Python standard library. It provides preset, theme, aspect, time scrubber, play, zoom, spotlight, highlight, grain, and vignette controls. `POST /api/preview` returns a PNG frame. **Copy CLI Command** writes the matching `docufocus` invocation to the clipboard.

## Engine notes

- Sub-pixel Ken Burns sampling with bicubic affine transforms and cubic easing
- Marked shots arrive on the focal detail, then hold while ink and highlighter play
- Animated yellow/amber highlighter sweeps
- Hand-drawn red-ink underline and circle callouts
- Focal spotlight plus a finishing vignette
- Paper grain, fiber noise, and deterministic micro-jitter
- Citation lower-thirds for source, year, and archive
- Portrait `9:16` frames keep document width readable

## Development

```bash
python3 -m pip install -e ".[dev]"
ruff check src tests scripts
pytest
python3 scripts/build_docs.py
```

## License

MIT. See [LICENSE](LICENSE). Homepage: https://github.com/proofgauge/docufocus

## Replacing an existing export

For preview images and documentary animations, choose a regular file in a writable directory with enough room for a new copy. The exporter prepares the replacement beside the destination. It only replaces the previous file after a successful write and a nonempty result. An intentionally empty SRT is permitted. Symlinks and directory destinations are rejected for these file outputs. A nonempty file can still contain invalid media.

When a movie requests an SRT, both files are prepared together. A failed movie rename restores the prior subtitle or removes a newly created one. The two renames are separate, so a power loss or simultaneous writer can still leave mismatched files.

Covered entry points include `export_mp4`, `export_gif`, `export_preview_png`. Run `python -m pytest -q tests/test_output_commit.py` to exercise interrupted and successful writes.

## Reusing frame directories

Use a separate folder for each cut. MP4 and GIF export check that the numbered
PNGs start at `frame_00000.png`, have no gaps and use one frame size.
The number of images and their size must also match the requested project.
A folder without frames is populated automatically.
A DocuFocus export records a fingerprint of the source pixels, storyboard,
render settings, output size and renderer version. Reusing frames after a
visual change now raises an error. Adding audio or toggling SRT output is
safe without a new render. External font changes are outside this check.
For MP4, a short audio track is padded with silence. The video controls the
duration and the first audio stream is used even if the audio file has cover art.

Starting with this version, keep `.docufocus-frames.json` with the sequence.
It records checksums for the numbered PNGs. Replacing a frame with an
unrelated image of the same size or losing the last frame stops export.
Older and hand-made folders without the manifest retain structural checks only.

A render stages the full PNG sequence before publishing it. Allow space for
the previous and new sequences. A shorter cut needs a fresh directory so no
existing frames are silently deleted. A normal failure restores earlier files.
During the final file-by-file update, avoid other readers and writers.
If a power loss leaves `.docufocus-writing`, preserve its `previous` subfolder
for recovery and render again in an empty directory.

### Keeping original documents separate from exports

Use a separate name for your preview, movie, subtitles and frame files.
The CLI checks the final extension, including the implicit `.png` for
previews, before rendering. Movie output, optional SRT and frame destinations
are checked against the image, file-based storyboard, CLI configuration
and audio. This also covers hard links and aliased parent directories.
With Python, use `build_project(image=..., storyboard=...)` to retain input
paths in memory. The frame manifest never lists these paths.

```sh
docufocus preview --image page.jpg --width 640 --time 1 -o review/page.png
docufocus render --image page.jpg --duration 3 --fps 24 --frames-dir review/frames -o review/page.mp4
docufocus init-storyboard --preset manuscript -o review/board.json
```

The image loader applies EXIF orientation before framing the document.
Starter storyboards with a `.json` extension contain JSON and other names use
YAML. Set `export_srt` to `true` or `false` in the config. A quoted
`"false"` also leaves the SRT untouched. Sample images, starter boards and
standalone SRT files each replace their destination only after a complete
write. Keep a backup and avoid simultaneous edits or file moves. A completed
frames directory can remain if the subsequent movie encode fails.

GIF uses whole centiseconds. At 8 fps a two-frame clip lasts 250 ms and
at 24 fps a four-frame clip lasts 170 ms. Viewers may stretch short delays.
Choose 1 to 100 fps for GIF and a positive duration for each shot.

Run `python -m pytest tests/test_input_paths.py` with FFmpeg on the path
to check aliases, interrupted saves, photo orientation and real encodes.
