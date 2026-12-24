"""Frame renderer: camera sample, grade, overlays, grain, citations."""

from __future__ import annotations

from dataclasses import dataclass

from PIL import Image

from docufocus.camera import crop_window, interpolate_pose, micro_jitter, sample_camera
from docufocus.color import apply_global_vignette, apply_theme_grade
from docufocus.effects import apply_callouts, apply_highlights, apply_lower_third, apply_spotlight
from docufocus.grain import apply_paper_grain
from docufocus.project import Project
from docufocus.storyboard import Citation, Shot, Storyboard
from docufocus.themes import parse_hex_color


@dataclass(frozen=True)
class TimelineHit:
    shot: Shot
    index: int
    local_t: float
    global_t: float
    start: float


def locate_shot(board: Storyboard, time_s: float) -> TimelineHit:
    duration = board.duration
    t = 0.0 if time_s < 0 else min(time_s, max(duration - 1e-6, 0.0))
    cursor = 0.0
    last = board.shots[-1]
    for index, shot in enumerate(board.shots):
        end = cursor + shot.duration
        if t < end or index == len(board.shots) - 1:
            return TimelineHit(shot, index, t - cursor, t, cursor)
        cursor = end
    return TimelineHit(
        last, len(board.shots) - 1, last.duration, duration, duration - last.duration
    )


def _citation_for(shot: Shot, board: Storyboard) -> Citation | None:
    return shot.citation or board.citation


def render_frame(
    project: Project,
    time_s: float,
    size: tuple[int, int] | None = None,
    *,
    zoom_bias: float = 0.0,
    spotlight_enabled: bool = True,
    highlight_enabled: bool = True,
    grain_override: float | None = None,
) -> Image.Image:
    board = project.timeline()
    hit = locate_shot(board, time_s)
    shot = hit.shot
    progress = 0.0 if shot.duration <= 0 else hit.local_t / shot.duration
    # Arrive on marked details, then hold so ink and highlighter stay readable.
    marked = bool(shot.highlights or shot.callouts or shot.spotlight)
    move_t = min(1.0, progress / 0.68) if marked else progress
    pose = interpolate_pose(shot.camera_from, shot.camera_to, move_t, shot.easing)
    if zoom_bias:
        pose = pose.__class__(pose.x, pose.y, max(1.0, pose.zoom + zoom_bias)).clamped()

    out_w, out_h = size or project.frame_size()
    jitter = micro_jitter(time_s, project.settings.jitter)
    window = crop_window(pose, project.source.width, project.source.height, out_w, out_h, jitter)
    frame = sample_camera(project.source, window)
    frame = apply_theme_grade(frame, project.theme)

    if highlight_enabled:
        frame = apply_highlights(
            frame,
            window,
            shot.highlights,
            hit.local_t,
            project.highlight_rgb,
            parse_hex_color,
        )
    frame = apply_callouts(frame, window, shot.callouts, hit.local_t, project.theme.ink)
    if spotlight_enabled:
        frame = apply_spotlight(
            frame,
            window,
            shot.spotlight,
            hit.local_t,
            project.theme.spotlight_dim,
            project.theme.shadow,
        )
    grain = project.grain if grain_override is None else grain_override
    frame_index = int(round(time_s * project.fps))
    frame = apply_paper_grain(frame, grain, frame_index)
    frame = apply_global_vignette(frame, project.vignette, project.theme.shadow)
    citation = _citation_for(shot, board)
    continued = False
    if hit.index > 0 and citation is not None:
        previous = _citation_for(board.shots[hit.index - 1], board)
        continued = previous is not None and (
            previous.source,
            previous.year,
            previous.archive,
        ) == (citation.source, citation.year, citation.archive)
    frame = apply_lower_third(
        frame,
        citation,
        hit.local_t,
        shot.duration,
        project.theme,
        project.font_scale,
        film_t=hit.global_t,
        film_duration=board.duration,
        continued=continued,
    )
    return frame


def iter_frame_times(project: Project) -> list[float]:
    fps = project.fps
    duration = project.duration
    count = max(1, int(round(duration * fps)))
    return [i / fps for i in range(count)]
