"""
LEGO Technic Hub BLE connection and motor control using Bleak + LWP3.

Implements the subset of LEGO Wireless Protocol 3.0 needed to:
- Discover and connect to a Technic Hub
- Start motors in unbuffered direct-command mode
- Set motor speed (signed percent -100..+100)
"""

from __future__ import annotations

import asyncio
import struct
from dataclasses import dataclass, field
from enum import IntEnum

from bleak import BleakClient, BleakScanner
from bleak.backends.device import BLEDevice


# ---------------------------------------------------------------------------
# LWP3 constants
# ---------------------------------------------------------------------------

# GATT characteristic for the LEGO Wireless Protocol 3.0 hub service
LWP3_HUB_CHARACTERISTIC = "00001624-1212-efde-1623-785feabcd123"


class MessageType(IntEnum):
    PORT_OUTPUT_COMMAND = 0x81
    HUB_ACTION = 0x02


class HubAction(IntEnum):
    SHUTDOWN = 0x01
    DISCONNECT = 0x06


class MotorSubCommand(IntEnum):
    START_SPEED = 0x07              # Set speed for a single motor
    START_SPEED_DUAL = 0x08         # Set speed for a virtual paired port
    GOTO_ABSOLUTE_POSITION = 0x0D   # Move motor to an absolute angle


class StartupCompletion(IntEnum):
    BUFFER = 0x00               # Buffer command (execute in order)
    IMMEDIATE = 0x10            # Execute immediately
    NO_FEEDBACK = 0x00
    FEEDBACK = 0x01


# ---------------------------------------------------------------------------
# Port definitions for the 42160 Audi RS Q e-tron
# ---------------------------------------------------------------------------

class Port(IntEnum):
    A = 0x00   # rear drive motor
    B = 0x01   # front drive motor
    C = 0x02   # (unused)
    D = 0x03   # steering motor


# ---------------------------------------------------------------------------
# Data types
# ---------------------------------------------------------------------------

@dataclass
class MotorState:
    """Tracks the last commanded value for each port."""
    speeds: dict[int, int] = field(default_factory=lambda: {
        Port.A: 0,
        Port.B: 0,
        Port.D: 0,
    })
    positions: dict[int, int] = field(default_factory=lambda: {
        Port.D: 0,
    })


# ---------------------------------------------------------------------------
# LWP3 message builders
# ---------------------------------------------------------------------------

def _build_set_speed(port: int, speed: int, max_power: int = 100) -> bytes:
    """Build a Port Output Command to set a single motor's speed.

    Parameters
    ----------
    port : int
        Port number (0=A, 1=B, 3=D).
    speed : int
        Speed in percent, -100..+100.  0 = coast/stop.
    max_power : int
        Maximum power the motor may draw (1-100).
    """
    speed = max(-100, min(100, speed))
    startup_completion = StartupCompletion.IMMEDIATE | StartupCompletion.NO_FEEDBACK

    payload = struct.pack(
        "<BBBBB b BB",
        0x00,                           # hub id (always 0)
        MessageType.PORT_OUTPUT_COMMAND,
        port,
        startup_completion,
        MotorSubCommand.START_SPEED,
        speed,                          # signed speed (-100..+100)
        max_power,                      # max power
        0x03,                           # use acceleration & deceleration profiles
    )
    # LWP3 message: length byte + payload
    length = len(payload) + 1
    return struct.pack("<B", length) + payload


def _build_goto_position(
    port: int, position: int, speed: int = 50, max_power: int = 100
) -> bytes:
    """Build a Port Output Command to move a motor to an absolute position.

    Parameters
    ----------
    port : int
        Port number.
    position : int
        Target angle in degrees (signed, relative to power-on zero).
    speed : int
        Speed to move at (1-100, sign is ignored by the hub).
    max_power : int
        Maximum power the motor may draw (1-100).
    """
    speed = max(1, min(100, abs(speed)))
    startup_completion = StartupCompletion.IMMEDIATE | StartupCompletion.NO_FEEDBACK

    payload = struct.pack(
        "<BBBBB i B B B",
        0x00,                               # hub id
        MessageType.PORT_OUTPUT_COMMAND,
        port,
        startup_completion,
        MotorSubCommand.GOTO_ABSOLUTE_POSITION,
        position,                           # signed 32-bit angle in degrees
        speed,                              # unsigned speed (1-100)
        max_power,                          # max power
        0x7F,                               # end state: hold position
    )
    length = len(payload) + 1
    return struct.pack("<B", length) + payload


def _build_hub_action(action: HubAction) -> bytes:
    """Build a Hub Action message (disconnect, shutdown, etc.)."""
    payload = struct.pack(
        "<BBB",
        0x00,
        MessageType.HUB_ACTION,
        action,
    )
    length = len(payload) + 1
    return struct.pack("<B", length) + payload


# ---------------------------------------------------------------------------
# TechnicHub class
# ---------------------------------------------------------------------------

class TechnicHub:
    """Manages a BLE connection to a LEGO Technic Hub."""

    def __init__(self) -> None:
        self._client: BleakClient | None = None
        self._device: BLEDevice | None = None
        self.motor_state = MotorState()
        self.connected = False
        self.status: str = "disconnected"

    # -- connection ---------------------------------------------------------

    async def scan(self, timeout: float = 10.0) -> BLEDevice | None:
        """Scan for a Technic Hub and return the first one found."""
        self.status = "scanning..."
        devices = await BleakScanner.discover(timeout=timeout)
        for d in devices:
            name = d.name or ""
            if "Technic Hub" in name or "technic" in name.lower():
                self._device = d
                self.status = f"found {d.name} ({d.address})"
                return d
        self.status = "hub not found"
        return None

    async def connect(self, device: BLEDevice | None = None) -> bool:
        """Connect to a hub.  Scans automatically if no device is given."""
        if device is None:
            device = await self.scan()
        if device is None:
            return False

        self._device = device
        self.status = f"connecting to {device.address}..."
        self._client = BleakClient(device, timeout=15.0)

        try:
            await self._client.connect()
            self.connected = self._client.is_connected
            self.status = "connected" if self.connected else "connection failed"
        except Exception as exc:
            self.status = f"error: {exc}"
            self.connected = False

        return self.connected

    async def disconnect(self) -> None:
        """Gracefully disconnect from the hub."""
        if self._client and self._client.is_connected:
            # Stop all motors first
            await self.stop_all()
            try:
                await self._write(_build_hub_action(HubAction.DISCONNECT))
            except Exception:
                pass
            try:
                await self._client.disconnect()
            except Exception:
                pass
        self.connected = False
        self.status = "disconnected"

    # -- motor control ------------------------------------------------------

    async def _write(self, data: bytes) -> None:
        """Write raw bytes to the LWP3 characteristic."""
        if self._client and self._client.is_connected:
            await self._client.write_gatt_char(LWP3_HUB_CHARACTERISTIC, data)

    async def set_speed(self, port: int, speed: int) -> None:
        """Set a motor's speed (-100..+100).  0 = stop (coast)."""
        speed = max(-100, min(100, speed))
        self.motor_state.speeds[port] = speed
        await self._write(_build_set_speed(port, speed))

    async def stop_all(self) -> None:
        """Stop all motors."""
        for port in (Port.A, Port.B, Port.D):
            await self.set_speed(port, 0)

    async def goto_position(self, port: int, position: int, speed: int = 50) -> None:
        """Move a motor to an absolute angle and hold."""
        self.motor_state.positions[port] = position
        await self._write(_build_goto_position(port, position, speed))

    # -- convenience for the 42160 -----------------------------------------

    async def drive(self, speed: int) -> None:
        """Set both drive motors (A + B) to the same speed."""
        await self.set_speed(Port.A, speed)
        await self.set_speed(Port.B, speed)

    async def steer_to(self, angle: int, speed: int = 70) -> None:
        """Move the steering motor (D) to an absolute angle and hold."""
        await self.goto_position(Port.D, angle, speed)
