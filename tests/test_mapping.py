"""Tests for lego_etron.mapping module."""

from __future__ import annotations

from lego_etron.controller import Axis, XboxController
from lego_etron.hub import Port
from lego_etron.mapping import (
    DEFAULT_MAPPINGS,
    STEERING_MAX_ANGLE,
    OutputMapping,
    _drive_speed,
    _steering_angle,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_controller(**axis_values: float) -> XboxController:
    """Build a controller with specific axis values set by Axis constant."""
    ctrl = XboxController.__new__(XboxController)
    ctrl.__init__()
    for axis_id, value in axis_values.items():
        ctrl.axes[int(axis_id)] = value
    return ctrl


# ---------------------------------------------------------------------------
# OutputMapping dataclass
# ---------------------------------------------------------------------------

class TestOutputMapping:
    def test_creation(self):
        m = OutputMapping(
            name="Test",
            compute=lambda c: 0,
            ports=[Port.A],
            mode="speed",
        )
        assert m.name == "Test"
        assert m.ports == [Port.A]
        assert m.mode == "speed"

    def test_default_mode_is_speed(self):
        m = OutputMapping(name="Test", compute=lambda c: 0, ports=[Port.A])
        assert m.mode == "speed"

    def test_position_mode(self):
        m = OutputMapping(
            name="Test",
            compute=lambda c: 42,
            ports=[Port.D],
            mode="position",
        )
        assert m.mode == "position"

    def test_compute_is_callable(self):
        m = OutputMapping(
            name="Test",
            compute=lambda c: 99,
            ports=[Port.A],
        )
        ctrl = _make_controller()
        assert m.compute(ctrl) == 99


# ---------------------------------------------------------------------------
# _drive_speed
# ---------------------------------------------------------------------------

class TestDriveSpeed:
    def test_full_forward(self):
        ctrl = _make_controller(**{str(Axis.RIGHT_TRIGGER): 1.0, str(Axis.LEFT_TRIGGER): 0.0})
        assert _drive_speed(ctrl) == 100

    def test_full_reverse(self):
        ctrl = _make_controller(**{str(Axis.RIGHT_TRIGGER): 0.0, str(Axis.LEFT_TRIGGER): 1.0})
        assert _drive_speed(ctrl) == -100

    def test_neutral(self):
        ctrl = _make_controller(**{str(Axis.RIGHT_TRIGGER): 0.0, str(Axis.LEFT_TRIGGER): 0.0})
        assert _drive_speed(ctrl) == 0

    def test_both_triggers_cancel(self):
        ctrl = _make_controller(**{str(Axis.RIGHT_TRIGGER): 0.5, str(Axis.LEFT_TRIGGER): 0.5})
        assert _drive_speed(ctrl) == 0

    def test_partial_forward(self):
        ctrl = _make_controller(**{str(Axis.RIGHT_TRIGGER): 0.5, str(Axis.LEFT_TRIGGER): 0.0})
        assert _drive_speed(ctrl) == 50

    def test_partial_reverse(self):
        ctrl = _make_controller(**{str(Axis.RIGHT_TRIGGER): 0.0, str(Axis.LEFT_TRIGGER): 0.5})
        assert _drive_speed(ctrl) == -50

    def test_deadzone_filters_small_trigger_values(self):
        ctrl = _make_controller(**{str(Axis.RIGHT_TRIGGER): 0.01, str(Axis.LEFT_TRIGGER): 0.01})
        # Both below 0.02 deadzone, so both return 0.0
        assert _drive_speed(ctrl) == 0

    def test_forward_bias(self):
        ctrl = _make_controller(**{str(Axis.RIGHT_TRIGGER): 0.8, str(Axis.LEFT_TRIGGER): 0.3})
        assert _drive_speed(ctrl) == 50


# ---------------------------------------------------------------------------
# _steering_angle
# ---------------------------------------------------------------------------

class TestSteeringAngle:
    def test_center(self):
        ctrl = _make_controller(**{str(Axis.LEFT_X): 0.0})
        assert _steering_angle(ctrl) == 0

    def test_full_right(self):
        ctrl = _make_controller(**{str(Axis.LEFT_X): 1.0})
        assert _steering_angle(ctrl) == STEERING_MAX_ANGLE

    def test_full_left(self):
        ctrl = _make_controller(**{str(Axis.LEFT_X): -1.0})
        assert _steering_angle(ctrl) == -STEERING_MAX_ANGLE

    def test_half_right(self):
        ctrl = _make_controller(**{str(Axis.LEFT_X): 0.5})
        assert _steering_angle(ctrl) == 60

    def test_deadzone_filters_small_stick(self):
        ctrl = _make_controller(**{str(Axis.LEFT_X): 0.05})
        # 0.05 < deadzone of 0.10, so returns 0
        assert _steering_angle(ctrl) == 0

    def test_max_angle_constant(self):
        assert STEERING_MAX_ANGLE == 120


# ---------------------------------------------------------------------------
# DEFAULT_MAPPINGS
# ---------------------------------------------------------------------------

class TestDefaultMappings:
    def test_has_two_mappings(self):
        assert len(DEFAULT_MAPPINGS) == 2

    def test_drive_mapping(self):
        drive = DEFAULT_MAPPINGS[0]
        assert drive.name == "Drive"
        assert drive.mode == "speed"
        assert Port.A in drive.ports
        assert Port.B in drive.ports

    def test_steering_mapping(self):
        steering = DEFAULT_MAPPINGS[1]
        assert steering.name == "Steering"
        assert steering.mode == "position"
        assert Port.D in steering.ports

    def test_drive_compute_function(self):
        drive = DEFAULT_MAPPINGS[0]
        ctrl = _make_controller(**{str(Axis.RIGHT_TRIGGER): 1.0, str(Axis.LEFT_TRIGGER): 0.0})
        assert drive.compute(ctrl) == 100

    def test_steering_compute_function(self):
        steering = DEFAULT_MAPPINGS[1]
        ctrl = _make_controller(**{str(Axis.LEFT_X): 1.0})
        assert steering.compute(ctrl) == STEERING_MAX_ANGLE
