"""Documentary color themes and default finishing values."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Theme:
    name: str
    label: str
    highlight: tuple[int, int, int]
    ink: tuple[int, int, int]
    paper_lift: tuple[int, int, int]
    shadow: tuple[int, int, int]
    lower_bg: tuple[int, int, int, int]
    lower_fg: tuple[int, int, int]
    lower_muted: tuple[int, int, int]
    accent: tuple[int, int, int]
    grain: float
    vignette: float
    saturation: float
    contrast: float
    warmth: float
    crush: float
    spotlight_dim: float
    serif_titles: bool


THEMES: dict[str, Theme] = {
    "archival-warm": Theme(
        name="archival-warm",
        label="Archival Warm",
        highlight=(232, 176, 64),
        ink=(168, 28, 32),
        paper_lift=(255, 244, 220),
        shadow=(28, 18, 10),
        lower_bg=(22, 14, 8, 236),
        lower_fg=(248, 236, 210),
        lower_muted=(196, 168, 120),
        accent=(214, 154, 62),
        grain=0.34,
        vignette=0.52,
        saturation=0.86,
        contrast=1.08,
        warmth=0.18,
        crush=0.04,
        spotlight_dim=0.62,
        serif_titles=True,
    ),
    "newspaper-noir": Theme(
        name="newspaper-noir",
        label="Newspaper Noir",
        highlight=(214, 186, 72),
        ink=(176, 24, 28),
        paper_lift=(236, 236, 232),
        shadow=(6, 6, 7),
        lower_bg=(8, 8, 9, 230),
        lower_fg=(242, 242, 238),
        lower_muted=(168, 168, 164),
        accent=(220, 220, 214),
        grain=0.48,
        vignette=0.64,
        saturation=0.08,
        contrast=1.22,
        warmth=0.0,
        crush=0.10,
        spotlight_dim=0.72,
        serif_titles=True,
    ),
    "dark-doc": Theme(
        name="dark-doc",
        label="Dark Documentary",
        highlight=(212, 158, 58),
        ink=(196, 46, 42),
        paper_lift=(214, 206, 190),
        shadow=(6, 8, 12),
        lower_bg=(8, 10, 14, 226),
        lower_fg=(232, 228, 218),
        lower_muted=(148, 156, 168),
        accent=(120, 156, 176),
        grain=0.30,
        vignette=0.70,
        saturation=0.72,
        contrast=1.12,
        warmth=-0.06,
        crush=0.12,
        spotlight_dim=0.74,
        serif_titles=False,
    ),
    "museum-clean": Theme(
        name="museum-clean",
        label="Museum Clean",
        highlight=(236, 196, 86),
        ink=(176, 36, 40),
        paper_lift=(252, 250, 246),
        shadow=(18, 18, 20),
        lower_bg=(248, 246, 242, 230),
        lower_fg=(28, 28, 30),
        lower_muted=(96, 96, 100),
        accent=(48, 48, 52),
        grain=0.16,
        vignette=0.28,
        saturation=0.94,
        contrast=1.04,
        warmth=0.04,
        crush=0.0,
        spotlight_dim=0.48,
        serif_titles=False,
    ),
}


def get_theme(name: str | None) -> Theme:
    key = (name or "archival-warm").strip().lower()
    try:
        return THEMES[key]
    except KeyError as exc:
        known = ", ".join(THEMES)
        raise ValueError(f"Unknown theme '{name}'. Choose one of: {known}") from exc


def parse_hex_color(value: str) -> tuple[int, int, int]:
    text = value.strip().lstrip("#")
    if len(text) == 3:
        text = "".join(ch * 2 for ch in text)
    if len(text) != 6:
        raise ValueError(f"Invalid color '{value}'. Use #RGB or #RRGGBB.")
    try:
        return (int(text[0:2], 16), int(text[2:4], 16), int(text[4:6], 16))
    except ValueError as exc:
        raise ValueError(f"Invalid color '{value}'. Use #RGB or #RRGGBB.") from exc
