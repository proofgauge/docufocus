"""Normalized rectangles and camera-space mapping."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Rect:
    """Axis-aligned rectangle in normalized 0–1 source coordinates."""

    x: float
    y: float
    w: float
    h: float

    def clamp(self) -> Rect:
        x = min(max(self.x, 0.0), 1.0)
        y = min(max(self.y, 0.0), 1.0)
        w = min(max(self.w, 0.0), 1.0 - x)
        h = min(max(self.h, 0.0), 1.0 - y)
        return Rect(x, y, w, h)

    @property
    def cx(self) -> float:
        return self.x + self.w / 2.0

    @property
    def cy(self) -> float:
        return self.y + self.h / 2.0

    def inset(self, dx: float, dy: float | None = None) -> Rect:
        dy = dx if dy is None else dy
        return Rect(self.x + dx, self.y + dy, max(0.0, self.w - 2 * dx), max(0.0, self.h - 2 * dy))

    def as_tuple(self) -> tuple[float, float, float, float]:
        return (self.x, self.y, self.w, self.h)


def parse_rect(value: object, field: str = "region") -> Rect:
    if isinstance(value, Rect):
        return value.clamp()
    if isinstance(value, dict):
        try:
            rect = Rect(
                float(value["x"]),
                float(value["y"]),
                float(value["w"] if "w" in value else value["width"]),
                float(value["h"] if "h" in value else value["height"]),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"Invalid {field}: expected x, y, w, h") from exc
        return rect.clamp()
    if isinstance(value, (list, tuple)) and len(value) == 4:
        return Rect(float(value[0]), float(value[1]), float(value[2]), float(value[3])).clamp()
    raise ValueError(f"Invalid {field}: {value!r}")
