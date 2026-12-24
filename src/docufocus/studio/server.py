"""ThreadingHTTPServer studio: SPA, preview PNG, and CLI command echo."""

from __future__ import annotations

import json
import mimetypes
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from docufocus.export import frame_to_png_bytes
from docufocus.project import RenderSettings, build_project
from docufocus.render import render_frame
from docufocus.samples.catalog import default_storyboard, generate_preset, list_presets
from docufocus.themes import THEMES
from docufocus.version import __version__

STATIC_DIR = Path(__file__).resolve().parent / "static"


def _json_bytes(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload).encode("utf-8")


class StudioHandler(BaseHTTPRequestHandler):
    server_version = f"DocuFocusStudio/{__version__}"

    def log_message(self, format: str, *args: object) -> None:  # noqa: A003
        if getattr(self.server, "quiet", False):
            return
        super().log_message(format, *args)

    def _send(
        self,
        code: int,
        body: bytes,
        content_type: str,
        extra: dict[str, str] | None = None,
    ) -> None:
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if extra:
            for key, value in extra.items():
                self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path
        if path in {"/", "/index.html"}:
            self._serve_static("index.html")
            return
        if path == "/favicon.ico":
            self._serve_static("favicon.svg")
            return
        if path == "/api/meta":
            payload = {
                "version": __version__,
                "presets": list(list_presets()),
                "themes": [
                    {
                        "id": name,
                        "label": theme.label,
                        "highlight": "#{:02X}{:02X}{:02X}".format(*theme.highlight),
                    }
                    for name, theme in THEMES.items()
                ],
                "aspects": ["16:9", "9:16"],
                "durations": {
                    name: default_storyboard(generate_preset(name)).duration
                    for name in list_presets()
                },
            }
            self._send(200, _json_bytes(payload), "application/json; charset=utf-8")
            return
        if path.startswith("/static/"):
            self._serve_static(path[len("/static/") :])
            return
        self._send(404, b"Not found", "text/plain; charset=utf-8")

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path != "/api/preview":
            self._send(404, b"Not found", "text/plain; charset=utf-8")
            return
        length = int(self.headers.get("Content-Length", "0") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        try:
            data = json.loads(raw.decode("utf-8") or "{}")
            png = render_preview(data)
        except (ValueError, FileNotFoundError, json.JSONDecodeError) as exc:
            self._send(400, _json_bytes({"error": str(exc)}), "application/json; charset=utf-8")
            return
        self._send(200, png, "image/png")

    def _serve_static(self, relative: str) -> None:
        safe = Path(relative)
        if safe.is_absolute() or ".." in safe.parts:
            self._send(403, b"Forbidden", "text/plain; charset=utf-8")
            return
        target = (STATIC_DIR / safe).resolve()
        if not str(target).startswith(str(STATIC_DIR.resolve())) or not target.is_file():
            self._send(404, b"Not found", "text/plain; charset=utf-8")
            return
        body = target.read_bytes()
        mime = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
        if target.suffix == ".js":
            mime = "text/javascript; charset=utf-8"
        elif target.suffix == ".css":
            mime = "text/css; charset=utf-8"
        elif target.suffix == ".html":
            mime = "text/html; charset=utf-8"
        self._send(200, body, mime)


def render_preview(data: dict[str, Any]) -> bytes:
    preset = str(data.get("preset") or "newspaper")
    theme = str(data.get("theme") or "archival-warm")
    aspect = str(data.get("aspect") or "16:9")
    time_s = float(data.get("time") or 0.0)
    grain = data.get("grain")
    vignette = data.get("vignette")
    zoom = float(data.get("zoom") or 0.0)
    spotlight = bool(data.get("spotlight", True))
    highlight = bool(data.get("highlight", True))
    highlight_color = data.get("highlight_color")
    duration = data.get("duration")
    settings = RenderSettings(
        theme=theme,
        aspect=aspect,
        fps=12,
        duration=None if duration is None else float(duration),
        grain=None if grain is None else float(grain),
        vignette=None if vignette is None else float(vignette),
        highlight_color=None if not highlight_color else str(highlight_color),
        width=640 if aspect == "16:9" else 360,
    )
    project = build_project(preset=preset, settings=settings)
    # Force the requested theme even when the default-theme heuristic would defer.
    from docufocus.themes import get_theme, parse_hex_color

    project.theme = get_theme(theme)
    if highlight_color:
        project.highlight_rgb = parse_hex_color(str(highlight_color))
    else:
        project.highlight_rgb = project.theme.highlight
    frame = render_frame(
        project,
        time_s,
        size=project.frame_size(),
        zoom_bias=zoom,
        spotlight_enabled=spotlight,
        highlight_enabled=highlight,
        grain_override=None if grain is None else float(grain),
    )
    return frame_to_png_bytes(frame)


def make_server(
    host: str = "127.0.0.1", port: int = 8772, quiet: bool = False
) -> ThreadingHTTPServer:
    httpd = ThreadingHTTPServer((host, port), StudioHandler)
    httpd.quiet = quiet  # type: ignore[attr-defined]
    return httpd


def serve_studio(host: str = "127.0.0.1", port: int = 8772, open_browser: bool = True) -> None:
    httpd = make_server(host, port, quiet=False)
    url = f"http://{host}:{httpd.server_address[1]}/"
    print(f"DocuFocus studio at {url}")
    if open_browser:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStudio stopped.")
    finally:
        httpd.server_close()
