from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request

from docufocus.studio.server import make_server


def _start():
    httpd = make_server("127.0.0.1", 0, quiet=True)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    host, port = httpd.server_address[:2]
    return httpd, f"http://{host}:{port}"


def test_studio_root_and_preview() -> None:
    httpd, base = _start()
    try:
        with urllib.request.urlopen(base + "/", timeout=10) as response:
            assert response.status == 200
            html = response.read().decode("utf-8")
        assert "DocuFocus Studio" in html
        assert "Copy CLI Command" in html
        assert 'id="time"' in html
        assert 'id="play"' in html
        assert 'id="vignette"' in html
        assert 'id="preview-placeholder"' in html
        assert 'id="preview"' in html
        assert "hidden" in html

        with urllib.request.urlopen(base + "/api/meta", timeout=10) as response:
            meta = json.loads(response.read().decode("utf-8"))
        assert "newspaper" in meta["presets"]
        assert any(theme["id"] == "archival-warm" for theme in meta["themes"])
        assert meta["durations"]["newspaper"] > 8

        payload = json.dumps(
            {
                "preset": "newspaper",
                "theme": "archival-warm",
                "time": 1.5,
                "zoom": 0.1,
                "grain": 0.3,
                "spotlight": True,
                "highlight": True,
                "aspect": "16:9",
            }
        ).encode("utf-8")
        request = urllib.request.Request(
            base + "/api/preview",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=30) as response:
            assert response.status == 200
            assert response.headers.get_content_type() == "image/png"
            png = response.read()
        assert png[:8] == b"\x89PNG\r\n\x1a\n"
        assert len(png) > 1000
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_studio_preview_honours_vignette() -> None:
    httpd, base = _start()
    try:
        frames = []
        for vignette in (0.05, 0.95):
            payload = json.dumps(
                {
                    "preset": "newspaper",
                    "theme": "archival-warm",
                    "time": 5.4,
                    "aspect": "16:9",
                    "grain": 0.0,
                    "vignette": vignette,
                    "spotlight": False,
                    "highlight": False,
                }
            ).encode("utf-8")
            request = urllib.request.Request(
                base + "/api/preview",
                data=payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(request, timeout=30) as response:
                assert response.status == 200
                frames.append(response.read())
        assert frames[0][:8] == b"\x89PNG\r\n\x1a\n"
        assert frames[0] != frames[1]
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_studio_preview_rejects_bad_theme() -> None:
    httpd, base = _start()
    try:
        payload = json.dumps({"preset": "newspaper", "theme": "nope"}).encode("utf-8")
        request = urllib.request.Request(
            base + "/api/preview",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            urllib.request.urlopen(request, timeout=15)
        except urllib.error.HTTPError as exc:
            assert exc.code == 400
        else:
            raise AssertionError("expected HTTP 400")
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_studio_static_assets() -> None:
    httpd, base = _start()
    try:
        with urllib.request.urlopen(base + "/static/styles.css", timeout=10) as response:
            css = response.read().decode("utf-8")
        assert "--amber" in css
        with urllib.request.urlopen(base + "/static/app.js", timeout=10) as response:
            js = response.read().decode("utf-8")
        assert "/api/preview" in js
        with urllib.request.urlopen(base + "/favicon.ico", timeout=10) as response:
            assert response.status == 200
            assert b"<svg" in response.read()
    finally:
        httpd.shutdown()
        httpd.server_close()
