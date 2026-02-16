"""
Xbox controller input via Windows XInput API (XInput-Python).

Reads sticks, triggers, and buttons directly through the XInput DLL,
bypassing SDL2 entirely.  Windows-only.
"""

from __future__ import annotations

import XInput


# ---------------------------------------------------------------------------
# Named axis / button indices for the rest of the app to reference
# ---------------------------------------------------------------------------

class Axis:
    LEFT_X = 0          # left stick horizontal   (-1 = left,  +1 = right)
    LEFT_Y = 1          # left stick vertical     (-1 = down,  +1 = up)
    RIGHT_X = 2         # right stick horizontal
    RIGHT_Y = 3         # right stick vertical
    LEFT_TRIGGER = 4    # 0..1
    RIGHT_TRIGGER = 5   # 0..1

    COUNT = 6


class Button:
    A = "A"
    B = "B"
    X = "X"
    Y = "Y"
    START = "START"
    BACK = "BACK"
    LB = "LEFT_SHOULDER"
    RB = "RIGHT_SHOULDER"
    L_STICK = "LEFT_THUMB"
    R_STICK = "RIGHT_THUMB"
    DPAD_UP = "DPAD_UP"
    DPAD_DOWN = "DPAD_DOWN"
    DPAD_LEFT = "DPAD_LEFT"
    DPAD_RIGHT = "DPAD_RIGHT"


# ---------------------------------------------------------------------------
# Controller wrapper
# ---------------------------------------------------------------------------

class XboxController:
    """Reads gamepad state through the Windows XInput API."""

    def __init__(self, user_index: int = 0) -> None:
        self._user_index = user_index
        self.connected = False
        self.status: str = "not initialized"

        self.axes: dict[int, float] = {i: 0.0 for i in range(Axis.COUNT)}
        self.buttons: dict[str, bool] = {}
        self.num_axes = Axis.COUNT
        self.num_buttons = 0

    def init(self) -> bool:
        """Check if the controller is connected."""
        connected = XInput.get_connected()
        if not connected[self._user_index]:
            self.status = "no controller found"
            self.connected = False
            return False

        self.connected = True
        self.status = f"XInput controller #{self._user_index}"
        # Do an initial poll to populate button keys
        self.poll()
        self.num_buttons = len(self.buttons)
        return True

    def poll(self) -> None:
        """Read the current controller state."""
        try:
            state = XInput.get_state(self._user_index)
        except XInput.XInputNotConnectedError:
            self.connected = False
            self.status = "disconnected"
            return

        self.connected = True

        # Sticks: ((lx, ly), (rx, ry)) — each in -1..+1
        (lx, ly), (rx, ry) = XInput.get_thumb_values(state)
        self.axes[Axis.LEFT_X] = lx
        self.axes[Axis.LEFT_Y] = ly
        self.axes[Axis.RIGHT_X] = rx
        self.axes[Axis.RIGHT_Y] = ry

        # Triggers: (left, right) — each in 0..1
        lt, rt = XInput.get_trigger_values(state)
        self.axes[Axis.LEFT_TRIGGER] = lt
        self.axes[Axis.RIGHT_TRIGGER] = rt

        # Buttons: dict of str -> bool
        self.buttons = XInput.get_button_values(state)

    def get_axis(self, axis_id: int, deadzone: float = 0.05) -> float:
        """Return axis value with deadzone applied."""
        raw = self.axes.get(axis_id, 0.0)
        if abs(raw) < deadzone:
            return 0.0
        return raw

    def get_button(self, button_id: str) -> bool:
        return self.buttons.get(button_id, False)

    def quit(self) -> None:
        self.connected = False
        self.status = "shut down"
