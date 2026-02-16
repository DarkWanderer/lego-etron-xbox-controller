"""Tests for lego_etron.tui module."""

from __future__ import annotations

from rich.layout import Layout
from rich.text import Text

from lego_etron.controller import Axis, XboxController
from lego_etron.hub import Port, TechnicHub
from lego_etron.mapping import DEFAULT_MAPPINGS, OutputMapping
from lego_etron.tui import _axis_bar, _get_axis_labels, _status_color, build_display


# ---------------------------------------------------------------------------
# _status_color
# ---------------------------------------------------------------------------

class TestStatusColor:
    def test_ok_returns_green(self):
        assert _status_color(True) == "green"

    def test_not_ok_returns_red(self):
        assert _status_color(False) == "red"


# ---------------------------------------------------------------------------
# _get_axis_labels
# ---------------------------------------------------------------------------

class TestGetAxisLabels:
    def test_six_axes(self):
        labels = _get_axis_labels(6)
        assert len(labels) == 6
        assert labels[0] == "L Stick X"
        assert labels[1] == "L Stick Y"
        assert labels[2] == "R Stick X"
        assert labels[3] == "R Stick Y"
        assert labels[4] == "L Trigger"
        assert labels[5] == "R Trigger"

    def test_fewer_axes(self):
        labels = _get_axis_labels(3)
        assert len(labels) == 3
        assert labels[0] == "L Stick X"
        assert labels[2] == "R Stick X"

    def test_zero_axes(self):
        labels = _get_axis_labels(0)
        assert labels == []

    def test_more_axes_than_defined_labels(self):
        labels = _get_axis_labels(8)
        assert len(labels) == 8
        assert labels[6] == "Axis 6"
        assert labels[7] == "Axis 7"


# ---------------------------------------------------------------------------
# _axis_bar
# ---------------------------------------------------------------------------

class TestAxisBar:
    def test_returns_text_object(self):
        result = _axis_bar(0.0)
        assert isinstance(result, Text)

    def test_center_value(self):
        result = _axis_bar(0.0, width=20)
        text = result.plain
        assert "+0.00" in text

    def test_positive_value(self):
        result = _axis_bar(0.75, width=20)
        text = result.plain
        assert "+0.75" in text

    def test_negative_value(self):
        result = _axis_bar(-0.5, width=20)
        text = result.plain
        assert "-0.50" in text

    def test_full_positive(self):
        result = _axis_bar(1.0, width=20)
        text = result.plain
        assert "+1.00" in text
        assert "█" in text

    def test_full_negative(self):
        result = _axis_bar(-1.0, width=20)
        text = result.plain
        assert "-1.00" in text
        assert "█" in text

    def test_custom_width(self):
        result = _axis_bar(0.0, width=10)
        # Bar should be rendered, just with different width
        assert isinstance(result, Text)

    def test_bar_contains_center_marker(self):
        result = _axis_bar(0.0, width=20)
        text = result.plain
        assert "│" in text


# ---------------------------------------------------------------------------
# build_display
# ---------------------------------------------------------------------------

class TestBuildDisplay:
    def _make_hub(self, connected: bool = False, status: str = "disconnected") -> TechnicHub:
        hub = TechnicHub()
        hub.connected = connected
        hub.status = status
        return hub

    def _make_controller(self, connected: bool = True) -> XboxController:
        ctrl = XboxController.__new__(XboxController)
        ctrl.__init__()
        ctrl.connected = connected
        ctrl.status = "XInput controller #0" if connected else "not initialized"
        return ctrl

    def test_returns_layout(self):
        hub = self._make_hub()
        ctrl = self._make_controller()
        outputs = {"Drive": 0, "Steering": 0}
        result = build_display(hub, ctrl, DEFAULT_MAPPINGS, outputs)
        assert isinstance(result, Layout)

    def test_with_connected_hub(self):
        hub = self._make_hub(connected=True, status="connected")
        ctrl = self._make_controller()
        outputs = {"Drive": 50, "Steering": 30}
        result = build_display(hub, ctrl, DEFAULT_MAPPINGS, outputs)
        assert isinstance(result, Layout)

    def test_with_disconnected_hub(self):
        hub = self._make_hub(connected=False)
        ctrl = self._make_controller(connected=False)
        outputs = {"Drive": 0, "Steering": 0}
        result = build_display(hub, ctrl, DEFAULT_MAPPINGS, outputs)
        assert isinstance(result, Layout)

    def test_with_empty_mappings(self):
        hub = self._make_hub()
        ctrl = self._make_controller()
        outputs = {}
        result = build_display(hub, ctrl, [], outputs)
        assert isinstance(result, Layout)

    def test_with_custom_mapping(self):
        hub = self._make_hub()
        ctrl = self._make_controller()
        custom = OutputMapping(
            name="Custom",
            compute=lambda c: 42,
            ports=[Port.A],
            mode="speed",
        )
        outputs = {"Custom": 42}
        result = build_display(hub, ctrl, [custom], outputs)
        assert isinstance(result, Layout)

    def test_with_position_mode_mapping(self):
        hub = self._make_hub()
        ctrl = self._make_controller()
        outputs = {"Steering": -60}
        steering = DEFAULT_MAPPINGS[1]
        result = build_display(hub, ctrl, [steering], outputs)
        assert isinstance(result, Layout)

    def test_with_nonzero_motor_state(self):
        hub = self._make_hub(connected=True, status="connected")
        hub.motor_state.speeds[Port.A] = 75
        hub.motor_state.speeds[Port.B] = 75
        ctrl = self._make_controller()
        outputs = {"Drive": 75, "Steering": 0}
        result = build_display(hub, ctrl, DEFAULT_MAPPINGS, outputs)
        assert isinstance(result, Layout)

    def test_with_negative_output_values(self):
        hub = self._make_hub()
        ctrl = self._make_controller()
        outputs = {"Drive": -50, "Steering": -30}
        result = build_display(hub, ctrl, DEFAULT_MAPPINGS, outputs)
        assert isinstance(result, Layout)
