"""Authored ideal differential-drive plant, not a physical robot model."""

import math

RADIUS = 0.12
MAX_DT = 0.1
WATCHDOG = 0.3


def integrate(pose, velocity, dt):
    if (
        len(pose) != 3
        or len(velocity) != 2
        or not all(math.isfinite(x) for x in (*pose, *velocity, dt))
        or not 0 <= dt <= MAX_DT
    ):
        raise ValueError("Invalid bounded plant state")
    x, y, yaw = pose
    linear, angular = velocity
    if abs(linear) > 0.5 or abs(angular) > 2.0:
        raise ValueError("Controller command exceeds plant qualification limits")
    # Midpoint/sinc form is algebraically the same arc, without subtracting
    # nearly equal sine/cosine values when angular velocity approaches zero.
    half_turn = angular * dt / 2
    sinc = math.sin(half_turn) / half_turn if half_turn else 1.0
    distance = linear * dt * sinc
    x += distance * math.cos(yaw + half_turn)
    y += distance * math.sin(yaw + half_turn)
    return [
        x,
        y,
        math.atan2(math.sin(yaw + angular * dt), math.cos(yaw + angular * dt)),
    ]


def swept_step(world, pose, velocity, dt):
    """Conservative swept-circle test with an explicit arc-length sampling bound."""
    steps = max(1, math.ceil(abs(velocity[0]) * dt / 0.005))
    slack = abs(velocity[0]) * dt / steps / 2
    clearance = min(
        world.clearance(*integrate(pose, velocity, dt * i / steps)[:2])
        for i in range(steps + 1)
    )
    accepted = clearance >= RADIUS + slack
    return (
        integrate(pose, velocity, dt) if accepted else list(pose),
        accepted,
        clearance,
        slack,
    )
