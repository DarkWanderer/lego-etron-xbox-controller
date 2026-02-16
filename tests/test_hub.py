"""Tests for lego_etron.hub module."""

from __future__ import annotations

import struct
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from lego_etron.hub import (
    HubAction,
    LWP3_HUB_CHARACTERISTIC,
    MessageType,
    MotorState,
    MotorSubCommand,
    Port,
    StartupCompletion,
    TechnicHub,
    _build_goto_position,
    _build_hub_action,
    _build_set_speed,
)


# ---------------------------------------------------------------------------
# Constants / enums
# ---------------------------------------------------------------------------

class TestPortEnum:
    def test_port_values(self):
        assert Port.A == 0x00
        assert Port.B == 0x01
        assert Port.C == 0x02
        assert Port.D == 0x03


class TestMessageTypeEnum:
    def test_values(self):
        assert MessageType.PORT_OUTPUT_COMMAND == 0x81
        assert MessageType.HUB_ACTION == 0x02


class TestHubActionEnum:
    def test_values(self):
        assert HubAction.SHUTDOWN == 0x01
        assert HubAction.DISCONNECT == 0x06


class TestMotorSubCommandEnum:
    def test_values(self):
        assert MotorSubCommand.START_SPEED == 0x07
        assert MotorSubCommand.START_SPEED_DUAL == 0x08
        assert MotorSubCommand.GOTO_ABSOLUTE_POSITION == 0x0D


class TestStartupCompletionEnum:
    def test_values(self):
        assert StartupCompletion.BUFFER == 0x00
        assert StartupCompletion.IMMEDIATE == 0x10
        assert StartupCompletion.NO_FEEDBACK == 0x00
        assert StartupCompletion.FEEDBACK == 0x01

    def test_combined_flags(self):
        combined = StartupCompletion.IMMEDIATE | StartupCompletion.NO_FEEDBACK
        assert combined == 0x10


# ---------------------------------------------------------------------------
# MotorState
# ---------------------------------------------------------------------------

class TestMotorState:
    def test_default_speeds(self):
        state = MotorState()
        assert state.speeds[Port.A] == 0
        assert state.speeds[Port.B] == 0
        assert state.speeds[Port.D] == 0

    def test_default_positions(self):
        state = MotorState()
        assert state.positions[Port.D] == 0

    def test_separate_instances_are_independent(self):
        s1 = MotorState()
        s2 = MotorState()
        s1.speeds[Port.A] = 50
        assert s2.speeds[Port.A] == 0


# ---------------------------------------------------------------------------
# LWP3 message builders
# ---------------------------------------------------------------------------

class TestBuildSetSpeed:
    def test_basic_structure(self):
        msg = _build_set_speed(Port.A, 50)
        # First byte is length
        assert msg[0] == len(msg)
        # Hub ID
        assert msg[1] == 0x00
        # Message type
        assert msg[2] == MessageType.PORT_OUTPUT_COMMAND
        # Port
        assert msg[3] == Port.A
        # Startup/completion flags
        assert msg[4] == (StartupCompletion.IMMEDIATE | StartupCompletion.NO_FEEDBACK)
        # Sub-command
        assert msg[5] == MotorSubCommand.START_SPEED

    def test_positive_speed(self):
        msg = _build_set_speed(Port.A, 75)
        # Speed is signed byte at offset 6
        speed = struct.unpack_from("<b", msg, 6)[0]
        assert speed == 75

    def test_negative_speed(self):
        msg = _build_set_speed(Port.B, -60)
        speed = struct.unpack_from("<b", msg, 6)[0]
        assert speed == -60

    def test_zero_speed(self):
        msg = _build_set_speed(Port.A, 0)
        speed = struct.unpack_from("<b", msg, 6)[0]
        assert speed == 0

    def test_speed_clamped_to_100(self):
        msg = _build_set_speed(Port.A, 200)
        speed = struct.unpack_from("<b", msg, 6)[0]
        assert speed == 100

    def test_speed_clamped_to_negative_100(self):
        msg = _build_set_speed(Port.A, -200)
        speed = struct.unpack_from("<b", msg, 6)[0]
        assert speed == -100

    def test_max_power_default(self):
        msg = _build_set_speed(Port.A, 50)
        assert msg[7] == 100

    def test_custom_max_power(self):
        msg = _build_set_speed(Port.A, 50, max_power=75)
        assert msg[7] == 75

    def test_profile_byte(self):
        msg = _build_set_speed(Port.A, 50)
        # Last byte: use acceleration & deceleration profiles
        assert msg[8] == 0x03

    def test_all_ports(self):
        for port in (Port.A, Port.B, Port.D):
            msg = _build_set_speed(port, 50)
            assert msg[3] == port


class TestBuildGotoPosition:
    def test_basic_structure(self):
        msg = _build_goto_position(Port.D, 90)
        assert msg[0] == len(msg)
        assert msg[1] == 0x00
        assert msg[2] == MessageType.PORT_OUTPUT_COMMAND
        assert msg[3] == Port.D
        assert msg[4] == (StartupCompletion.IMMEDIATE | StartupCompletion.NO_FEEDBACK)
        assert msg[5] == MotorSubCommand.GOTO_ABSOLUTE_POSITION

    def test_positive_position(self):
        msg = _build_goto_position(Port.D, 120)
        position = struct.unpack_from("<i", msg, 6)[0]
        assert position == 120

    def test_negative_position(self):
        msg = _build_goto_position(Port.D, -90)
        position = struct.unpack_from("<i", msg, 6)[0]
        assert position == -90

    def test_zero_position(self):
        msg = _build_goto_position(Port.D, 0)
        position = struct.unpack_from("<i", msg, 6)[0]
        assert position == 0

    def test_speed_forced_positive(self):
        msg = _build_goto_position(Port.D, 90, speed=-50)
        # Speed is abs() and clamped: 1..100
        assert msg[10] == 50

    def test_speed_minimum_is_1(self):
        msg = _build_goto_position(Port.D, 90, speed=0)
        assert msg[10] == 1

    def test_speed_clamped_to_100(self):
        msg = _build_goto_position(Port.D, 90, speed=200)
        assert msg[10] == 100

    def test_default_speed(self):
        msg = _build_goto_position(Port.D, 90)
        assert msg[10] == 50

    def test_end_state_hold(self):
        msg = _build_goto_position(Port.D, 90)
        # End state byte should be 0x7F (hold position)
        assert msg[-1] == 0x7F


class TestBuildHubAction:
    def test_disconnect_message(self):
        msg = _build_hub_action(HubAction.DISCONNECT)
        assert msg[0] == len(msg)
        assert msg[1] == 0x00
        assert msg[2] == MessageType.HUB_ACTION
        assert msg[3] == HubAction.DISCONNECT

    def test_shutdown_message(self):
        msg = _build_hub_action(HubAction.SHUTDOWN)
        assert msg[3] == HubAction.SHUTDOWN

    def test_message_length(self):
        msg = _build_hub_action(HubAction.DISCONNECT)
        # 1 (length) + 3 (payload) = 4 bytes
        assert len(msg) == 4
        assert msg[0] == 4


# ---------------------------------------------------------------------------
# TechnicHub
# ---------------------------------------------------------------------------

class TestTechnicHubInit:
    def test_default_state(self):
        hub = TechnicHub()
        assert hub.connected is False
        assert hub.status == "disconnected"
        assert isinstance(hub.motor_state, MotorState)


class TestTechnicHubScan:
    @pytest.mark.asyncio
    async def test_scan_finds_technic_hub(self):
        hub = TechnicHub()
        mock_device = MagicMock()
        mock_device.name = "Technic Hub"
        mock_device.address = "AA:BB:CC:DD:EE:FF"

        with patch("lego_etron.hub.BleakScanner") as mock_scanner:
            mock_scanner.discover = AsyncMock(return_value=[mock_device])
            result = await hub.scan(timeout=5.0)

        assert result is mock_device
        assert "found" in hub.status
        assert hub._device is mock_device

    @pytest.mark.asyncio
    async def test_scan_finds_technic_lowercase(self):
        hub = TechnicHub()
        mock_device = MagicMock()
        mock_device.name = "my technic hub"
        mock_device.address = "AA:BB:CC:DD:EE:FF"

        with patch("lego_etron.hub.BleakScanner") as mock_scanner:
            mock_scanner.discover = AsyncMock(return_value=[mock_device])
            result = await hub.scan()

        assert result is mock_device

    @pytest.mark.asyncio
    async def test_scan_no_hub_found(self):
        hub = TechnicHub()
        mock_device = MagicMock()
        mock_device.name = "Some Other Device"

        with patch("lego_etron.hub.BleakScanner") as mock_scanner:
            mock_scanner.discover = AsyncMock(return_value=[mock_device])
            result = await hub.scan()

        assert result is None
        assert hub.status == "hub not found"

    @pytest.mark.asyncio
    async def test_scan_empty_results(self):
        hub = TechnicHub()

        with patch("lego_etron.hub.BleakScanner") as mock_scanner:
            mock_scanner.discover = AsyncMock(return_value=[])
            result = await hub.scan()

        assert result is None
        assert hub.status == "hub not found"

    @pytest.mark.asyncio
    async def test_scan_handles_none_name(self):
        hub = TechnicHub()
        mock_device = MagicMock()
        mock_device.name = None

        with patch("lego_etron.hub.BleakScanner") as mock_scanner:
            mock_scanner.discover = AsyncMock(return_value=[mock_device])
            result = await hub.scan()

        assert result is None


class TestTechnicHubConnect:
    @pytest.mark.asyncio
    async def test_connect_success(self):
        hub = TechnicHub()
        mock_device = MagicMock()
        mock_device.address = "AA:BB:CC:DD:EE:FF"

        mock_client = AsyncMock()
        mock_client.is_connected = True

        with patch("lego_etron.hub.BleakClient", return_value=mock_client):
            result = await hub.connect(device=mock_device)

        assert result is True
        assert hub.connected is True
        assert hub.status == "connected"

    @pytest.mark.asyncio
    async def test_connect_failure(self):
        hub = TechnicHub()
        mock_device = MagicMock()
        mock_device.address = "AA:BB:CC:DD:EE:FF"

        mock_client = AsyncMock()
        mock_client.connect.side_effect = Exception("BLE error")

        with patch("lego_etron.hub.BleakClient", return_value=mock_client):
            result = await hub.connect(device=mock_device)

        assert result is False
        assert hub.connected is False
        assert "error" in hub.status

    @pytest.mark.asyncio
    async def test_connect_scans_when_no_device(self):
        hub = TechnicHub()

        with patch.object(hub, "scan", new_callable=AsyncMock) as mock_scan:
            mock_scan.return_value = None
            result = await hub.connect()

        assert result is False
        mock_scan.assert_awaited_once()


class TestTechnicHubMotorControl:
    @pytest.mark.asyncio
    async def test_set_speed_writes_message(self):
        hub = TechnicHub()
        hub._client = AsyncMock()
        hub._client.is_connected = True

        await hub.set_speed(Port.A, 75)

        hub._client.write_gatt_char.assert_awaited_once()
        call_args = hub._client.write_gatt_char.call_args
        assert call_args[0][0] == LWP3_HUB_CHARACTERISTIC
        assert hub.motor_state.speeds[Port.A] == 75

    @pytest.mark.asyncio
    async def test_set_speed_clamps_value(self):
        hub = TechnicHub()
        hub._client = AsyncMock()
        hub._client.is_connected = True

        await hub.set_speed(Port.A, 200)
        assert hub.motor_state.speeds[Port.A] == 100

        await hub.set_speed(Port.A, -200)
        assert hub.motor_state.speeds[Port.A] == -100

    @pytest.mark.asyncio
    async def test_stop_all(self):
        hub = TechnicHub()
        hub._client = AsyncMock()
        hub._client.is_connected = True
        hub.motor_state.speeds[Port.A] = 50
        hub.motor_state.speeds[Port.B] = 75

        await hub.stop_all()

        assert hub.motor_state.speeds[Port.A] == 0
        assert hub.motor_state.speeds[Port.B] == 0
        assert hub.motor_state.speeds[Port.D] == 0
        assert hub._client.write_gatt_char.await_count == 3

    @pytest.mark.asyncio
    async def test_goto_position_writes_message(self):
        hub = TechnicHub()
        hub._client = AsyncMock()
        hub._client.is_connected = True

        await hub.goto_position(Port.D, 90, speed=70)

        hub._client.write_gatt_char.assert_awaited_once()
        assert hub.motor_state.positions[Port.D] == 90

    @pytest.mark.asyncio
    async def test_drive_sets_both_motors(self):
        hub = TechnicHub()
        hub._client = AsyncMock()
        hub._client.is_connected = True

        await hub.drive(80)

        assert hub.motor_state.speeds[Port.A] == 80
        assert hub.motor_state.speeds[Port.B] == 80
        assert hub._client.write_gatt_char.await_count == 2

    @pytest.mark.asyncio
    async def test_steer_to_sets_position(self):
        hub = TechnicHub()
        hub._client = AsyncMock()
        hub._client.is_connected = True

        await hub.steer_to(45, speed=60)

        assert hub.motor_state.positions[Port.D] == 45

    @pytest.mark.asyncio
    async def test_write_skipped_when_not_connected(self):
        hub = TechnicHub()
        hub._client = AsyncMock()
        hub._client.is_connected = False

        await hub.set_speed(Port.A, 50)

        hub._client.write_gatt_char.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_write_skipped_when_no_client(self):
        hub = TechnicHub()
        hub._client = None

        # Should not raise
        await hub.set_speed(Port.A, 50)


class TestTechnicHubDisconnect:
    @pytest.mark.asyncio
    async def test_disconnect_stops_motors_and_disconnects(self):
        hub = TechnicHub()
        hub._client = AsyncMock()
        hub._client.is_connected = True

        await hub.disconnect()

        assert hub.connected is False
        assert hub.status == "disconnected"
        hub._client.disconnect.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_disconnect_when_already_disconnected(self):
        hub = TechnicHub()
        hub._client = None

        await hub.disconnect()

        assert hub.connected is False
        assert hub.status == "disconnected"

    @pytest.mark.asyncio
    async def test_disconnect_handles_write_error(self):
        """stop_all() doesn't catch write errors, so they propagate out of disconnect."""
        hub = TechnicHub()
        hub._client = AsyncMock()
        hub._client.is_connected = True
        hub._client.write_gatt_char.side_effect = Exception("BLE write failed")

        with pytest.raises(Exception, match="BLE write failed"):
            await hub.disconnect()

    @pytest.mark.asyncio
    async def test_disconnect_handles_hub_action_error(self):
        """Errors from the hub-action write (after stop_all) are caught."""
        hub = TechnicHub()
        hub._client = AsyncMock()
        hub._client.is_connected = True

        call_count = 0

        async def write_side_effect(char, data):
            nonlocal call_count
            call_count += 1
            # Let stop_all calls through (3 calls), fail on hub action write
            if call_count > 3:
                raise Exception("hub action failed")

        hub._client.write_gatt_char.side_effect = write_side_effect

        await hub.disconnect()
        assert hub.connected is False
        assert hub.status == "disconnected"
