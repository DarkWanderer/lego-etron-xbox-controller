"""Tests for lego_etron.app module."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from lego_etron.app import SPEED_CHANGE_THRESHOLD, TICK_INTERVAL, run
from lego_etron.hub import Port
from lego_etron.mapping import OutputMapping


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

class TestConstants:
    def test_tick_interval(self):
        assert TICK_INTERVAL == pytest.approx(1 / 30)

    def test_speed_change_threshold(self):
        assert SPEED_CHANGE_THRESHOLD == 2


# ---------------------------------------------------------------------------
# run() integration tests with mocked I/O
# ---------------------------------------------------------------------------

def _make_mock_controller(quit_after: int = 1):
    """Build a mock controller that presses B after N polls to exit the loop."""
    ctrl = MagicMock()
    ctrl.connected = True
    ctrl.status = "XInput controller #0"
    ctrl.num_axes = 6
    ctrl.axes = {i: 0.0 for i in range(6)}
    ctrl.buttons = {}
    ctrl.num_buttons = 0

    poll_count = 0

    def poll_side_effect():
        nonlocal poll_count
        poll_count += 1

    ctrl.poll.side_effect = poll_side_effect

    def get_button(btn_id):
        nonlocal poll_count
        if btn_id == "B" and poll_count >= quit_after:
            return True
        return False

    ctrl.get_button.side_effect = get_button
    ctrl.get_axis.return_value = 0.0
    ctrl.init.return_value = True

    return ctrl


def _make_mock_hub():
    hub = MagicMock()
    hub.connected = False
    hub.status = "disconnected"
    hub.motor_state = MagicMock()
    hub.motor_state.speeds = {Port.A: 0, Port.B: 0, Port.D: 0}
    hub.motor_state.positions = {Port.D: 0}
    hub.connect = AsyncMock(return_value=True)
    hub.disconnect = AsyncMock()
    hub.set_speed = AsyncMock()
    hub.goto_position = AsyncMock()
    hub.stop_all = AsyncMock()
    return hub


class TestRun:
    @pytest.mark.asyncio
    async def test_run_exits_on_b_button(self):
        """The loop should exit when B is pressed."""
        mock_ctrl = _make_mock_controller(quit_after=1)
        mock_hub = _make_mock_hub()

        with (
            patch("lego_etron.app.XboxController", return_value=mock_ctrl),
            patch("lego_etron.app.TechnicHub", return_value=mock_hub),
            patch("lego_etron.app.Console"),
            patch("lego_etron.app.Live"),
            patch("lego_etron.app.build_display"),
            patch("lego_etron.app.asyncio.sleep", new_callable=AsyncMock),
        ):
            mappings = [
                OutputMapping(name="Test", compute=lambda c: 0, ports=[Port.A], mode="speed"),
            ]
            await run(mappings=mappings)

        mock_ctrl.init.assert_called_once()
        mock_ctrl.quit.assert_called_once()
        mock_hub.disconnect.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_run_sends_speed_when_connected(self):
        """When hub is connected, speed commands should be sent."""
        mock_ctrl = _make_mock_controller(quit_after=2)
        mock_hub = _make_mock_hub()
        mock_hub.connected = True

        with (
            patch("lego_etron.app.XboxController", return_value=mock_ctrl),
            patch("lego_etron.app.TechnicHub", return_value=mock_hub),
            patch("lego_etron.app.Console"),
            patch("lego_etron.app.Live"),
            patch("lego_etron.app.build_display"),
            patch("lego_etron.app.asyncio.sleep", new_callable=AsyncMock),
        ):
            mappings = [
                OutputMapping(
                    name="Drive",
                    compute=lambda c: 50,
                    ports=[Port.A],
                    mode="speed",
                ),
            ]
            await run(mappings=mappings)

        mock_hub.set_speed.assert_awaited()

    @pytest.mark.asyncio
    async def test_run_sends_position_when_connected(self):
        """Position-mode mappings should call goto_position."""
        mock_ctrl = _make_mock_controller(quit_after=2)
        mock_hub = _make_mock_hub()
        mock_hub.connected = True

        with (
            patch("lego_etron.app.XboxController", return_value=mock_ctrl),
            patch("lego_etron.app.TechnicHub", return_value=mock_hub),
            patch("lego_etron.app.Console"),
            patch("lego_etron.app.Live"),
            patch("lego_etron.app.build_display"),
            patch("lego_etron.app.asyncio.sleep", new_callable=AsyncMock),
        ):
            mappings = [
                OutputMapping(
                    name="Steer",
                    compute=lambda c: 45,
                    ports=[Port.D],
                    mode="position",
                ),
            ]
            await run(mappings=mappings)

        mock_hub.goto_position.assert_awaited()

    @pytest.mark.asyncio
    async def test_run_uses_default_mappings_when_none(self):
        """Passing None should use DEFAULT_MAPPINGS."""
        mock_ctrl = _make_mock_controller(quit_after=1)
        mock_hub = _make_mock_hub()

        with (
            patch("lego_etron.app.XboxController", return_value=mock_ctrl),
            patch("lego_etron.app.TechnicHub", return_value=mock_hub),
            patch("lego_etron.app.Console"),
            patch("lego_etron.app.Live"),
            patch("lego_etron.app.build_display") as mock_display,
            patch("lego_etron.app.asyncio.sleep", new_callable=AsyncMock),
        ):
            await run(mappings=None)

        # build_display is called with the default mappings list
        mock_display.assert_called()

    @pytest.mark.asyncio
    async def test_run_skips_small_speed_changes(self):
        """Changes below SPEED_CHANGE_THRESHOLD should not trigger a BLE write."""
        call_count = 0
        values = [50, 51]  # diff=1, below threshold of 2

        def compute_fn(c):
            nonlocal call_count
            val = values[min(call_count, len(values) - 1)]
            call_count += 1
            return val

        mock_ctrl = _make_mock_controller(quit_after=3)
        mock_hub = _make_mock_hub()
        mock_hub.connected = True

        with (
            patch("lego_etron.app.XboxController", return_value=mock_ctrl),
            patch("lego_etron.app.TechnicHub", return_value=mock_hub),
            patch("lego_etron.app.Console"),
            patch("lego_etron.app.Live"),
            patch("lego_etron.app.build_display"),
            patch("lego_etron.app.asyncio.sleep", new_callable=AsyncMock),
        ):
            mappings = [
                OutputMapping(
                    name="Drive",
                    compute=compute_fn,
                    ports=[Port.A],
                    mode="speed",
                ),
            ]
            await run(mappings=mappings)

        # First call sends (50 vs None=always send). Second call (51) has diff=1 < 2, so skipped.
        assert mock_hub.set_speed.await_count == 1

    @pytest.mark.asyncio
    async def test_run_handles_hub_write_error(self):
        """If hub write raises, hub should be marked disconnected."""
        mock_ctrl = _make_mock_controller(quit_after=2)
        mock_hub = _make_mock_hub()
        mock_hub.connected = True
        mock_hub.set_speed = AsyncMock(side_effect=Exception("BLE error"))

        with (
            patch("lego_etron.app.XboxController", return_value=mock_ctrl),
            patch("lego_etron.app.TechnicHub", return_value=mock_hub),
            patch("lego_etron.app.Console"),
            patch("lego_etron.app.Live"),
            patch("lego_etron.app.build_display"),
            patch("lego_etron.app.asyncio.sleep", new_callable=AsyncMock),
        ):
            mappings = [
                OutputMapping(
                    name="Drive",
                    compute=lambda c: 50,
                    ports=[Port.A],
                    mode="speed",
                ),
            ]
            await run(mappings=mappings)

        # Should not crash; hub is marked as disconnected in the except block
        assert mock_hub.connected is False

    @pytest.mark.asyncio
    async def test_run_reconnects_on_start_button(self):
        """Pressing START when hub is disconnected should trigger reconnect."""
        poll_count = 0
        mock_ctrl = MagicMock()
        mock_ctrl.connected = True
        mock_ctrl.status = "XInput controller #0"
        mock_ctrl.num_axes = 6
        mock_ctrl.axes = {i: 0.0 for i in range(6)}
        mock_ctrl.buttons = {}
        mock_ctrl.num_buttons = 0
        mock_ctrl.init.return_value = True
        mock_ctrl.get_axis.return_value = 0.0

        def poll_se():
            nonlocal poll_count
            poll_count += 1

        mock_ctrl.poll.side_effect = poll_se

        def get_button(btn_id):
            # Press START on second iteration so the initial connect_task
            # has had a chance to complete after the first sleep(0)
            if btn_id == "START" and poll_count == 2:
                return True
            if btn_id == "B" and poll_count >= 3:
                return True
            return False

        mock_ctrl.get_button.side_effect = get_button

        mock_hub = _make_mock_hub()
        mock_hub.connected = False

        create_task_coroutines = []
        original_create_task = asyncio.create_task
        _real_sleep = asyncio.sleep

        def tracking_create_task(coro, **kwargs):
            create_task_coroutines.append(coro)
            return original_create_task(coro, **kwargs)

        async def yield_control(_delay):
            await _real_sleep(0)

        with (
            patch("lego_etron.app.XboxController", return_value=mock_ctrl),
            patch("lego_etron.app.TechnicHub", return_value=mock_hub),
            patch("lego_etron.app.Console"),
            patch("lego_etron.app.Live"),
            patch("lego_etron.app.build_display"),
            patch("lego_etron.app.asyncio.sleep", side_effect=yield_control),
            patch("lego_etron.app.asyncio.create_task", side_effect=tracking_create_task),
        ):
            mappings = [
                OutputMapping(name="Test", compute=lambda c: 0, ports=[Port.A], mode="speed"),
            ]
            await run(mappings=mappings)

        # Initial connect plus reconnect on START press
        assert len(create_task_coroutines) >= 2
