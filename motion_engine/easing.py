"""Bounded interpolation policies.

Every policy maps a normalised 0..1 progress onto an eased 0..1 value. This is
the only interpolation vocabulary the system exposes: no Bezier handles, no
custom curves, no expressions. Motion phases pick a policy by meaning
("anticipation eases in and out", "a strike accelerates then decelerates"),
which is what keeps the result from reading as linear robot motion.
"""

from __future__ import annotations

from math import cos, exp, pi, sin

from .models import Interpolation

# How quickly a bounded overshoot oscillates before it settles.
OVERSHOOT_FREQUENCY = 4.2


def _clamp(value: float) -> float:
    return 0.0 if value < 0.0 else 1.0 if value > 1.0 else value


def linear(t: float) -> float:
    return _clamp(t)


def ease_in(t: float) -> float:
    t = _clamp(t)
    return t * t


def ease_out(t: float) -> float:
    t = _clamp(t)
    return 1.0 - (1.0 - t) ** 2


def ease_in_out(t: float) -> float:
    t = _clamp(t)
    return .5 * (1.0 - cos(pi * t))


def smoothstep(t: float) -> float:
    t = _clamp(t)
    return t * t * (3.0 - 2.0 * t)


def smootherstep(t: float) -> float:
    t = _clamp(t)
    return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)


def _damped_rise(t: float) -> float:
    return 1.0 - exp(-5.0 * t) * cos(OVERSHOOT_FREQUENCY * t)


# Normalised so the curve starts at exactly 0 and ends at exactly 1 while
# still crossing above its target on the way.
_OVERSHOOT_END = _damped_rise(1.0)


def overshoot(t: float) -> float:
    """Bounded overshoot that settles: for secondary motion only."""
    t = _clamp(t)
    if t <= 0.0:
        return 0.0
    if t >= 1.0:
        return 1.0
    return _damped_rise(t) / _OVERSHOOT_END


def step(t: float) -> float:
    return 0.0 if _clamp(t) < 1.0 else 1.0


POLICIES = {
    Interpolation.LINEAR: linear,
    Interpolation.EASE_IN: ease_in,
    Interpolation.EASE_OUT: ease_out,
    Interpolation.EASE_IN_OUT: ease_in_out,
    Interpolation.SMOOTHSTEP: smoothstep,
    Interpolation.SMOOTHERSTEP: smootherstep,
    Interpolation.OVERSHOOT: overshoot,
    Interpolation.STEP: step,
}


def ease(policy: Interpolation, t: float) -> float:
    handler = POLICIES.get(policy)
    if handler is None:
        raise ValueError(f"Unsupported interpolation policy: {policy}")
    return handler(t)


def apply_bias(t: float, bias: float) -> float:
    """Skew progress so energy sits earlier or later in a phase.

    ``bias`` above .5 back-loads the motion (it accelerates into its peak),
    below .5 front-loads it. The reference profile supplies this value.
    """
    t = _clamp(t)
    bias = min(.95, max(.05, bias))
    if abs(bias - .5) < 1e-6:
        return t
    exponent = (1.0 - bias) / bias
    return t ** exponent


def damped_settle(t: float, *, cycles: float = 1.5, damping: float = .45) -> float:
    """A decaying oscillation from 1 back to 0, for follow-through.

    Used where a part should keep moving briefly after its driver stops.
    """
    t = _clamp(t)
    decay = exp(-max(.05, damping) * 6.0 * t)
    return decay * cos(2.0 * pi * max(.1, cycles) * t)


def phase_progress(
    time: float, start: float, end: float, policy: Interpolation,
    *, bias: float = .5,
) -> float:
    """Eased progress of ``time`` through one phase window."""
    if end <= start:
        return 1.0 if time >= end else 0.0
    raw = _clamp((time - start) / (end - start))
    return ease(policy, apply_bias(raw, bias))


def sine_wave(t: float, *, cycles: float = 1.0, phase: float = 0.0) -> float:
    """A plain oscillation, used by chain and idle motion."""
    return sin(2.0 * pi * (cycles * t - phase))
