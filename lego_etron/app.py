"""
Main application loop.

Ties together the hub, controller, mapping, and TUI modules into a
single async run-loop.
"""

from __future__ import annotations

import asyncio

from rich.console import Console
from rich.live import Live

from lego_etron.controller import Button, XboxController
from lego_etron.hub import TechnicHub
from lego_etron.mapping import DEFAULT_MAPPINGS, OutputMapping
from lego_etron.tui import build_display


# How often the main loop ticks (seconds).
TICK_INTERVAL = 1 / 30  # ~30 Hz

# Minimum change in speed before we bother sending a BLE command,
# to avoid flooding the hub with redundant writes.
SPEED_CHANGE_THRESHOLD = 2


async def run(mappings: list[OutputMapping] | None = None) -> None:
    """Entry point - run the app until the user quits."""

    if mappings is None:
        mappings = DEFAULT_MAPPINGS

    console = Console()
    hub = TechnicHub()
    controller = XboxController()

    # -- initialize controller ---------------------------------------------
    controller.init()
    if not controller.connected:
        console.print("[yellow]No controller detected. Plug one in and restart.[/]")

    # -- initial hub connection (async, so TUI can start immediately) ------
    outputs: dict[str, int] = {m.name: 0 for m in mappings}
    last_sent: dict[int, int] = {}
    connect_task: asyncio.Task | None = None

    try:
        with Live(
            build_display(hub, controller, mappings, outputs),
            console=console,
            refresh_per_second=15,
            screen=True,
        ) as live:

            connect_task = asyncio.create_task(hub.connect())

            while True:
                # 1. Poll controller
                controller.poll()

                # 2. Check quit (B button or Ctrl-C)
                if controller.get_button(Button.B):
                    break

                # 3. Reconnect hub on START press
                if controller.get_button(Button.START) and not hub.connected:
                    if connect_task is None or connect_task.done():
                        connect_task = asyncio.create_task(hub.connect())

                # 4. Compute outputs from mappings
                for m in mappings:
                    value = m.compute(controller)
                    outputs[m.name] = value

                    if hub.connected:
                        for port in m.ports:
                            prev = last_sent.get(port, None)
                            if prev is None or abs(value - prev) >= SPEED_CHANGE_THRESHOLD:
                                try:
                                    if m.mode == "position":
                                        await hub.goto_position(port, value)
                                    else:
                                        await hub.set_speed(port, value)
                                    last_sent[port] = value
                                except Exception:
                                    hub.connected = False
                                    hub.status = "connection lost"

                # 5. Update TUI
                live.update(build_display(hub, controller, mappings, outputs))

                # 6. Sleep until next tick
                await asyncio.sleep(TICK_INTERVAL)

    except KeyboardInterrupt:
        pass
    finally:
        if connect_task and not connect_task.done():
            connect_task.cancel()
            try:
                await connect_task
            except (asyncio.CancelledError, Exception):
                pass
        console.print("\n[cyan]Shutting down...[/]")
        await hub.disconnect()
        controller.quit()
        console.print("[green]Done.[/]")
