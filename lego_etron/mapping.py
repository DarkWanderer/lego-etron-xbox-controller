"""
Input-to-output mapping configuration.

This is the file you edit to change how controller inputs map to motor outputs.
Each ``OutputMapping`` binds one controller axis (or a pair of axes) to a
motor command through an arbitrary transform function.

The default configuration maps:
- Right trigger  -> forward drive (both motors A+B)
- Left trigger   -> reverse drive (both motors A+B)
  Combined as: drive = right_trigger - left_trigger  -> scaled to -100..+100
- Left stick X   -> steering angle on motor D (absolute position)

Mappings have a ``mode`` field:
- "speed"    -> sends set_speed (value = -100..+100 percent)
- "position" -> sends goto_position (value = angle in degrees)
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Literal

from lego_etron.controller import Axis, XboxController
from lego_etron.hub import Port


# ---------------------------------------------------------------------------
# Mapping definition
# ---------------------------------------------------------------------------

@dataclass
class OutputMapping:
    """Describes how controller input becomes a motor command.

    Parameters
    ----------
    name : str
        Human-readable label shown in the TUI.
    compute : Callable[[XboxController], int]
        A function that reads whatever controller state it needs and
        returns a value whose meaning depends on ``mode``.
    ports : list[int]
        Which hub ports to send the computed value to.
    mode : "speed" | "position"
        "speed" sends the value as motor speed (-100..+100).
        "position" sends the value as a target angle in degrees.
    """
    name: str
    compute: Callable[[XboxController], int]
    ports: list[int]
    mode: Literal["speed", "position"] = "speed"


# ---------------------------------------------------------------------------
# Helper transforms
# ---------------------------------------------------------------------------

# Maximum steering angle in degrees (from center to full lock).
# Adjust this if the physical gearing allows more or less travel.
STEERING_MAX_ANGLE = 120


def _drive_speed(controller: XboxController) -> int:
    """Combine both triggers into a single drive speed.

    Right trigger = forward, left trigger = reverse.
    Result is in -100..+100.
    """
    forward = controller.get_axis(Axis.RIGHT_TRIGGER, deadzone=0.02)
    reverse = controller.get_axis(Axis.LEFT_TRIGGER, deadzone=0.02)
    return int((forward - reverse) * 100)


def _steering_angle(controller: XboxController) -> int:
    """Left stick X mapped to a steering angle in degrees.

    Stick fully left  -> -STEERING_MAX_ANGLE
    Stick center      -> 0
    Stick fully right -> +STEERING_MAX_ANGLE
    """
    raw = controller.get_axis(Axis.LEFT_X, deadzone=0.10)
    return int(raw * STEERING_MAX_ANGLE)


# ---------------------------------------------------------------------------
# Default mapping list  --  edit this to change behaviour
# ---------------------------------------------------------------------------

DEFAULT_MAPPINGS: list[OutputMapping] = [
    OutputMapping(
        name="Drive",
        compute=_drive_speed,
        ports=[Port.A, Port.B],
        mode="speed",
    ),
    OutputMapping(
        name="Steering",
        compute=_steering_angle,
        ports=[Port.D],
        mode="position",
    ),
]
