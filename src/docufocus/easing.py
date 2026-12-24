"""Easing curves for camera moves and overlay animation."""

from __future__ import annotations

from collections.abc import Callable


def clamp01(value: float) -> float:
    if value <= 0.0:
        return 0.0
    if value >= 1.0:
        return 1.0
    return value


def linear(t: float) -> float:
    return clamp01(t)


def ease_in_cubic(t: float) -> float:
    t = clamp01(t)
    return t * t * t


def ease_out_cubic(t: float) -> float:
    t = clamp01(t)
    u = 1.0 - t
    return 1.0 - u * u * u


def ease_in_out_cubic(t: float) -> float:
    t = clamp01(t)
    if t < 0.5:
        return 4.0 * t * t * t
    u = -2.0 * t + 2.0
    return 1.0 - (u * u * u) / 2.0


def ease_in_out_quad(t: float) -> float:
    t = clamp01(t)
    if t < 0.5:
        return 2.0 * t * t
    return 1.0 - ((-2.0 * t + 2.0) ** 2) / 2.0


EASINGS: dict[str, Callable[[float], float]] = {
    "linear": linear,
    "cubic": ease_in_out_cubic,
    "ease": ease_in_out_cubic,
    "ease-in-out": ease_in_out_cubic,
    "ease-in-out-cubic": ease_in_out_cubic,
    "ease-in": ease_in_cubic,
    "ease-in-cubic": ease_in_cubic,
    "ease-out": ease_out_cubic,
    "ease-out-cubic": ease_out_cubic,
    "ease-in-out-quad": ease_in_out_quad,
}


def resolve_easing(name: str | None) -> Callable[[float], float]:
    key = (name or "cubic").strip().lower()
    try:
        return EASINGS[key]
    except KeyError as exc:
        known = ", ".join(sorted(EASINGS))
        raise ValueError(f"Unknown easing '{name}'. Choose one of: {known}") from exc


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t
