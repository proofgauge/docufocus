"""Keep focal regions inside the Ken Burns crop for a given output aspect."""

from __future__ import annotations

from dataclasses import replace

from docufocus.camera import CameraPose, crop_window, fit_scale, window_letterboxed
from docufocus.geometry import Rect
from docufocus.storyboard import Shot, Storyboard


def union_rects(regions: list[Rect]) -> Rect | None:
    if not regions:
        return None
    x0 = min(r.x for r in regions)
    y0 = min(r.y for r in regions)
    x1 = max(r.x + r.w for r in regions)
    y1 = max(r.y + r.h for r in regions)
    return Rect(x0, y0, max(0.0, x1 - x0), max(0.0, y1 - y0)).clamp()


def shot_focus_regions(shot: Shot) -> list[Rect]:
    regions = [item.region for item in shot.highlights]
    regions.extend(item.region for item in shot.callouts)
    if shot.focus is not None:
        regions.append(shot.focus)
    return regions


def max_zoom_for_region(
    region: Rect,
    src_w: int,
    src_h: int,
    out_w: int,
    out_h: int,
    pad: float = 0.035,
) -> float:
    scale = fit_scale(src_w, src_h, out_w, out_h)
    need_w = max((region.w + 2.0 * pad) * src_w, 8.0)
    need_h = max((region.h + 2.0 * pad) * src_h, 8.0)
    zoom_w = out_w / (scale * need_w)
    zoom_h = out_h / (scale * need_h)
    return max(1.0, min(zoom_w, zoom_h))


# Portrait width-fit: any zoom above 1.0 crops the sheet. Keep wide beats
# on the full page so 9:16 masters stay readable.
WIDE_FOCUS = 0.50


def portrait_keeps_width(src_w: int, src_h: int, out_w: int, out_h: int) -> bool:
    if out_h <= out_w or src_h <= 0 or out_h <= 0:
        return False
    return (src_w / float(src_h)) > (out_w / float(out_h))


def shot_needs_full_width(shot: Shot, focus: Rect | None) -> bool:
    """Keep 9:16 text beats on the full sheet so lines stay readable."""
    if focus is None or focus.w >= WIDE_FOCUS:
        return True
    if any(callout.kind == "underline" for callout in shot.callouts):
        return True
    return any(highlight.region.w >= 0.34 for highlight in shot.highlights)


def fit_pose(
    pose: CameraPose,
    regions: list[Rect],
    src_w: int,
    src_h: int,
    out_w: int,
    out_h: int,
    pad: float = 0.035,
) -> CameraPose:
    pose = pose.clamped()
    focus = union_rects(regions)
    if focus is None:
        return pose
    allowed = max_zoom_for_region(focus, src_w, src_h, out_w, out_h, pad=pad)
    zoom = min(pose.zoom, allowed)
    # Recenter on the focal union so a wide headline stays fully in frame.
    return CameraPose(focus.cx, focus.cy, zoom).clamped()


def region_in_crop(
    pose: CameraPose,
    regions: list[Rect],
    src_w: int,
    src_h: int,
    out_w: int,
    out_h: int,
    pad_px: float = 10.0,
) -> bool:
    focus = union_rects(regions)
    if focus is None:
        return True
    window = crop_window(pose, src_w, src_h, out_w, out_h)
    if window_letterboxed(window):
        return True
    x0 = focus.x * src_w
    y0 = focus.y * src_h
    x1 = (focus.x + focus.w) * src_w
    y1 = (focus.y + focus.h) * src_h
    return (
        x0 >= window.left - pad_px
        and y0 >= window.top - pad_px
        and x1 <= window.left + window.width + pad_px
        and y1 <= window.top + window.height + pad_px
    )


def contain_pose(
    pose: CameraPose,
    regions: list[Rect],
    src_w: int,
    src_h: int,
    out_w: int,
    out_h: int,
    pad: float = 0.04,
) -> CameraPose:
    """Keep the authored opening centre when the focal region already fits."""
    pose = pose.clamped()
    focus = union_rects(regions)
    if focus is None:
        return pose
    allowed = max_zoom_for_region(focus, src_w, src_h, out_w, out_h, pad=pad)
    candidate = CameraPose(pose.x, pose.y, min(pose.zoom, allowed)).clamped()
    if region_in_crop(candidate, regions, src_w, src_h, out_w, out_h):
        return candidate
    return fit_pose(candidate, regions, src_w, src_h, out_w, out_h, pad=pad)


def _full_width_pose(pose: CameraPose) -> CameraPose:
    pose = pose.clamped()
    return CameraPose(0.5, pose.y, 1.0).clamped()


def _crop_travel(
    start: CameraPose,
    end: CameraPose,
    src_w: int,
    src_h: int,
    out_w: int,
    out_h: int,
) -> float:
    first = crop_window(start, src_w, src_h, out_w, out_h)
    last = crop_window(end, src_w, src_h, out_w, out_h)
    return (
        abs(first.left - last.left)
        + abs(first.top - last.top)
        + abs(first.width - last.width)
        + abs(first.height - last.height)
    )


def ensure_camera_travel(
    pose_from: CameraPose,
    pose_to: CameraPose,
    src_w: int,
    src_h: int,
    out_w: int,
    out_h: int,
    *,
    keep_width: bool = False,
    min_travel: float = 48.0,
) -> tuple[CameraPose, CameraPose]:
    """Keep a visible Ken Burns move after aspect fitting and crop clamps."""
    pose_from = pose_from.clamped()
    pose_to = pose_to.clamped()
    if _crop_travel(pose_from, pose_to, src_w, src_h, out_w, out_h) >= min_travel:
        return pose_from, pose_to
    if keep_width:
        return pose_from, pose_to

    # Open wider rather than tighter so headlines and title blocks stay readable.
    wider = CameraPose(
        pose_from.x,
        pose_from.y,
        max(1.0, min(pose_from.zoom, pose_to.zoom) / 1.16),
    ).clamped()
    if _crop_travel(wider, pose_to, src_w, src_h, out_w, out_h) >= min_travel:
        return wider, pose_to

    pan_y = 0.08 if pose_to.y <= 0.5 else -0.08
    panned = CameraPose(pose_to.x, pose_to.y + pan_y, max(1.0, pose_to.zoom)).clamped()
    if _crop_travel(panned, pose_to, src_w, src_h, out_w, out_h) >= min_travel:
        return panned, pose_to
    return pose_from, pose_to


def fit_storyboard(
    board: Storyboard,
    src_size: tuple[int, int],
    frame_size: tuple[int, int],
) -> Storyboard:
    src_w, src_h = src_size
    out_w, out_h = frame_size
    keep_width = portrait_keeps_width(src_w, src_h, out_w, out_h)
    shots: list[Shot] = []
    previous_to: CameraPose | None = None
    for shot in board.shots:
        regions = shot_focus_regions(shot)
        camera_to = shot.camera_to
        camera_from = shot.camera_from
        focus = union_rects(regions)
        wide_shot = shot_needs_full_width(shot, focus)
        if keep_width and wide_shot:
            camera_to = _full_width_pose(camera_to)
            camera_from = (
                _full_width_pose(camera_from) if previous_to is None else previous_to
            )
        elif regions:
            camera_to = fit_pose(camera_to, regions, src_w, src_h, out_w, out_h)
            if previous_to is None:
                camera_from = contain_pose(camera_from, regions, src_w, src_h, out_w, out_h)
            else:
                camera_from = previous_to
        elif previous_to is not None:
            camera_from = previous_to
        if previous_to is None:
            fitted_from, fitted_to = ensure_camera_travel(
                camera_from,
                camera_to,
                src_w,
                src_h,
                out_w,
                out_h,
                keep_width=keep_width and wide_shot,
            )
            if regions and not region_in_crop(
                fitted_from, regions, src_w, src_h, out_w, out_h
            ):
                camera_from = contain_pose(
                    fitted_from, regions, src_w, src_h, out_w, out_h
                )
                camera_to = fitted_to
            else:
                camera_from, camera_to = fitted_from, fitted_to
        shots.append(replace(shot, camera_from=camera_from, camera_to=camera_to))
        previous_to = camera_to
    return replace(board, shots=shots)
