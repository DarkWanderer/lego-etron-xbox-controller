"""Tests for lego_etron.controller module."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from lego_etron.controller import Axis, Button, XboxController


# ---------------------------------------------------------------------------
# Axis / Button constants
# ---------------------------------------------------------------------------

class TestAxisConstants:
    def test_axis_indices(self):
        assert Axis.LEFT_X == 0
        assert Axis.LEFT_Y == 1
        assert Axis.RIGHT_X == 2
        assert Axis.RIGHT_Y == 3
        assert Axis.LEFT_TRIGGER == 4
        assert Axis.RIGHT_TRIGGER == 5
        assert Axis.COUNT == 6

    def test_all_axes_are_unique(self):
        values = [
            Axis.LEFT_X, Axis.LEFT_Y,
            Axis.RIGHT_X, Axis.RIGHT_Y,
            Axis.LEFT_TRIGGER, Axis.RIGHT_TRIGGER,
        ]
        assert len(values) == len(set(values))


class TestButtonConstants:
    def test_face_buttons(self):
        assert Button.A == "A"
        assert Button.B == "B"
        assert Button.X == "X"
        assert Button.Y == "Y"

    def test_control_buttons(self):
        assert Button.START == "START"
        assert Button.BACK == "BACK"

    def test_shoulder_buttons(self):
        assert Button.LB == "LEFT_SHOULDER"
        assert Button.RB == "RIGHT_SHOULDER"

    def test_thumb_sticks(self):
        assert Button.L_STICK == "LEFT_THUMB"
        assert Button.R_STICK == "RIGHT_THUMB"

    def test_dpad(self):
        assert Button.DPAD_UP == "DPAD_UP"
        assert Button.DPAD_DOWN == "DPAD_DOWN"
        assert Button.DPAD_LEFT == "DPAD_LEFT"
        assert Button.DPAD_RIGHT == "DPAD_RIGHT"


# ---------------------------------------------------------------------------
# XboxController
# ---------------------------------------------------------------------------

class TestXboxControllerInit:
    def test_default_state(self):
        ctrl = XboxController.__new__(XboxController)
        ctrl.__init__()

        assert ctrl.connected is False
        assert ctrl.status == "not initialized"
        assert ctrl.num_axes == Axis.COUNT
        assert ctrl.num_buttons == 0
        assert len(ctrl.axes) == Axis.COUNT
        assert all(v == 0.0 for v in ctrl.axes.values())

    def test_custom_user_index(self):
        ctrl = XboxController.__new__(XboxController)
        ctrl.__init__(user_index=2)
        assert ctrl._user_index == 2


class TestXboxControllerGetAxis:
    def _make_controller(self, **axis_values: float) -> XboxController:
        """Helper to build a controller with specific axis values."""
        ctrl = XboxController.__new__(XboxController)
        ctrl.__init__()
        for axis_id, value in axis_values.items():
            ctrl.axes[int(axis_id)] = value
        return ctrl

    def test_returns_zero_within_deadzone(self):
        ctrl = self._make_controller(**{"0": 0.03})
        assert ctrl.get_axis(Axis.LEFT_X, deadzone=0.05) == 0.0

    def test_returns_value_outside_deadzone(self):
        ctrl = self._make_controller(**{"0": 0.5})
        assert ctrl.get_axis(Axis.LEFT_X, deadzone=0.05) == 0.5

    def test_negative_value_within_deadzone(self):
        ctrl = self._make_controller(**{"0": -0.04})
        assert ctrl.get_axis(Axis.LEFT_X, deadzone=0.05) == 0.0

    def test_negative_value_outside_deadzone(self):
        ctrl = self._make_controller(**{"0": -0.8})
        assert ctrl.get_axis(Axis.LEFT_X, deadzone=0.05) == -0.8

    def test_exact_deadzone_boundary_returns_zero(self):
        ctrl = self._make_controller(**{"0": 0.05})
        # abs(0.05) < 0.05 is False, so it should return the raw value
        assert ctrl.get_axis(Axis.LEFT_X, deadzone=0.05) == 0.05

    def test_just_below_deadzone_returns_zero(self):
        ctrl = self._make_controller(**{"0": 0.0499})
        assert ctrl.get_axis(Axis.LEFT_X, deadzone=0.05) == 0.0

    def test_custom_deadzone(self):
        ctrl = self._make_controller(**{"0": 0.15})
        assert ctrl.get_axis(Axis.LEFT_X, deadzone=0.20) == 0.0

    def test_missing_axis_returns_zero(self):
        ctrl = self._make_controller()
        assert ctrl.get_axis(99, deadzone=0.0) == 0.0

    def test_trigger_full_range(self):
        ctrl = self._make_controller(**{"5": 1.0})
        assert ctrl.get_axis(Axis.RIGHT_TRIGGER, deadzone=0.02) == 1.0

    def test_trigger_zero(self):
        ctrl = self._make_controller(**{"5": 0.0})
        assert ctrl.get_axis(Axis.RIGHT_TRIGGER, deadzone=0.02) == 0.0


class TestXboxControllerGetButton:
    def test_pressed_button(self):
        ctrl = XboxController.__new__(XboxController)
        ctrl.__init__()
        ctrl.buttons = {"A": True, "B": False}
        assert ctrl.get_button("A") is True

    def test_released_button(self):
        ctrl = XboxController.__new__(XboxController)
        ctrl.__init__()
        ctrl.buttons = {"A": True, "B": False}
        assert ctrl.get_button("B") is False

    def test_unknown_button_returns_false(self):
        ctrl = XboxController.__new__(XboxController)
        ctrl.__init__()
        ctrl.buttons = {}
        assert ctrl.get_button("NONEXISTENT") is False


class TestXboxControllerInit_XInput:
    @patch("lego_etron.controller.XInput")
    def test_init_when_connected(self, mock_xinput: MagicMock):
        mock_xinput.get_connected.return_value = [True, False, False, False]
        mock_state = MagicMock()
        mock_xinput.get_state.return_value = mock_state
        mock_xinput.get_thumb_values.return_value = ((0.0, 0.0), (0.0, 0.0))
        mock_xinput.get_trigger_values.return_value = (0.0, 0.0)
        mock_xinput.get_button_values.return_value = {"A": False, "B": False}

        ctrl = XboxController(user_index=0)
        result = ctrl.init()

        assert result is True
        assert ctrl.connected is True
        assert "XInput controller #0" in ctrl.status
        assert ctrl.num_buttons == 2

    @patch("lego_etron.controller.XInput")
    def test_init_when_not_connected(self, mock_xinput: MagicMock):
        mock_xinput.get_connected.return_value = [False, False, False, False]

        ctrl = XboxController(user_index=0)
        result = ctrl.init()

        assert result is False
        assert ctrl.connected is False
        assert ctrl.status == "no controller found"


class TestXboxControllerPoll:
    @patch("lego_etron.controller.XInput")
    def test_poll_updates_axes_and_buttons(self, mock_xinput: MagicMock):
        mock_state = MagicMock()
        mock_xinput.get_state.return_value = mock_state
        mock_xinput.get_thumb_values.return_value = ((0.5, -0.3), (0.1, 0.9))
        mock_xinput.get_trigger_values.return_value = (0.7, 0.2)
        mock_xinput.get_button_values.return_value = {"A": True, "START": False}

        ctrl = XboxController.__new__(XboxController)
        ctrl.__init__()
        ctrl.poll()

        assert ctrl.connected is True
        assert ctrl.axes[Axis.LEFT_X] == 0.5
        assert ctrl.axes[Axis.LEFT_Y] == -0.3
        assert ctrl.axes[Axis.RIGHT_X] == 0.1
        assert ctrl.axes[Axis.RIGHT_Y] == 0.9
        assert ctrl.axes[Axis.LEFT_TRIGGER] == 0.7
        assert ctrl.axes[Axis.RIGHT_TRIGGER] == 0.2
        assert ctrl.buttons["A"] is True
        assert ctrl.buttons["START"] is False

    @patch("lego_etron.controller.XInput")
    def test_poll_handles_disconnection(self, mock_xinput: MagicMock):
        import XInput as _xi
        mock_xinput.XInputNotConnectedError = _xi.XInputNotConnectedError
        mock_xinput.get_state.side_effect = _xi.XInputNotConnectedError(
            "Controller not connected"
        )

        ctrl = XboxController.__new__(XboxController)
        ctrl.__init__()
        ctrl.connected = True
        ctrl.poll()

        assert ctrl.connected is False
        assert ctrl.status == "disconnected"


class TestXboxControllerQuit:
    def test_quit_resets_state(self):
        ctrl = XboxController.__new__(XboxController)
        ctrl.__init__()
        ctrl.connected = True
        ctrl.status = "active"
        ctrl.quit()
        assert ctrl.connected is False
        assert ctrl.status == "shut down"
