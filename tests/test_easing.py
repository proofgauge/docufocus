from docufocus.easing import (
    ease_in_cubic,
    ease_in_out_cubic,
    ease_out_cubic,
    lerp,
    resolve_easing,
)


def test_cubic_endpoints_and_midpoint() -> None:
    assert ease_in_out_cubic(0.0) == 0.0
    assert ease_in_out_cubic(1.0) == 1.0
    assert abs(ease_in_out_cubic(0.5) - 0.5) < 1e-9


def test_cubic_is_slow_at_the_ends() -> None:
    assert ease_in_out_cubic(0.1) < 0.1
    assert ease_in_out_cubic(0.9) > 0.9


def test_ease_in_and_out() -> None:
    assert ease_in_cubic(0.5) < 0.5
    assert ease_out_cubic(0.5) > 0.5


def test_resolve_aliases() -> None:
    assert resolve_easing("cubic")(0.25) == ease_in_out_cubic(0.25)
    assert resolve_easing(None)(1.0) == 1.0


def test_unknown_easing() -> None:
    try:
        resolve_easing("bounce")
    except ValueError as exc:
        assert "Unknown easing" in str(exc)
    else:
        raise AssertionError("expected ValueError")


def test_lerp() -> None:
    assert lerp(0.0, 10.0, 0.25) == 2.5
