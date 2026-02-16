"""
TUI dashboard using Rich Live display.

Renders a real-time view of:
- Hub connection status
- Controller connection status
- Raw input axis values
- Computed motor output speeds
"""

from __future__ import annotations

from rich.console import Console
from rich.layout import Layout
from rich.live import Live
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from lego_etron.controller import XboxController
from lego_etron.hub import TechnicHub, Port
from lego_etron.mapping import OutputMapping


# Port id → human label
_PORT_NAMES = {
    Port.A: "A (rear drive)",
    Port.B: "B (front drive)",
    Port.D: "D (steering)",
}


def _status_color(ok: bool) -> str:
    return "green" if ok else "red"


def build_display(
    hub: TechnicHub,
    controller: XboxController,
    mappings: list[OutputMapping],
    outputs: dict[str, int],
) -> Layout:
    """Build the full dashboard layout."""

    layout = Layout()
    layout.split_column(
        Layout(name="header", size=3),
        Layout(name="body"),
        Layout(name="footer", size=3),
    )

    # -- header -------------------------------------------------------------
    header_text = Text("LEGO 42160 Audi RS Q e-tron  -  Controller", justify="center")
    header_text.stylize("bold cyan")
    layout["header"].update(Panel(header_text))

    # -- body: two columns --------------------------------------------------
    layout["body"].split_row(
        Layout(name="left"),
        Layout(name="right"),
    )

    # Left panel: connection status + input axes
    left_table = Table(title="Input", expand=True, show_lines=True)
    left_table.add_column("Item", style="bold")
    left_table.add_column("Value", justify="right")

    # Connection rows
    left_table.add_row(
        "Hub",
        Text(hub.status, style=_status_color(hub.connected)),
    )
    left_table.add_row(
        "Controller",
        Text(controller.status, style=_status_color(controller.connected)),
    )

    left_table.add_section()

    # Axis rows
    axis_labels = _get_axis_labels(controller.num_axes)
    for i in range(controller.num_axes):
        val = controller.axes.get(i, 0.0)
        bar = _axis_bar(val)
        left_table.add_row(axis_labels[i], bar)

    layout["left"].update(Panel(left_table))

    # Right panel: motor outputs
    right_table = Table(title="Output", expand=True, show_lines=True)
    right_table.add_column("Mapping", style="bold")
    right_table.add_column("Speed", justify="right")
    right_table.add_column("Ports")

    for m in mappings:
        value = outputs.get(m.name, 0)
        port_labels = ", ".join(_PORT_NAMES.get(p, str(p)) for p in m.ports)
        color = "green" if value > 0 else ("red" if value < 0 else "dim")
        if m.mode == "position":
            label = f"{value:+4d} deg"
        else:
            label = f"{value:+4d}%"
        right_table.add_row(
            m.name,
            Text(label, style=color),
            port_labels,
        )

    right_table.add_section()

    # Per-port speed
    for port, label in _PORT_NAMES.items():
        spd = hub.motor_state.speeds.get(port, 0)
        color = "green" if spd > 0 else ("red" if spd < 0 else "dim")
        right_table.add_row(
            f"Port {label}",
            Text(f"{spd:+4d}%", style=color),
            "",
        )

    layout["right"].update(Panel(right_table))

    # -- footer -------------------------------------------------------------
    footer = Text(
        "  RT/LT = drive  |  Left Stick = steer  |  B = quit  |  START = reconnect hub",
        justify="center",
        style="dim",
    )
    layout["footer"].update(Panel(footer))

    return layout


def _get_axis_labels(num_axes: int) -> list[str]:
    """Return human-readable labels for the first N axes."""
    labels = [
        "L Stick X",
        "L Stick Y",
        "R Stick X",
        "R Stick Y",
        "L Trigger",
        "R Trigger",
    ]
    # Pad with generic labels if controller has more axes
    while len(labels) < num_axes:
        labels.append(f"Axis {len(labels)}")
    return labels[:num_axes]


def _axis_bar(value: float, width: int = 20) -> Text:
    """Render a small horizontal bar for an axis value (-1..+1)."""
    center = width // 2
    pos = int((value + 1.0) / 2.0 * width)
    pos = max(0, min(width, pos))

    chars = list("·" * (width + 1))
    chars[center] = "│"
    if pos <= center:
        for i in range(pos, center):
            chars[i] = "█"
    else:
        for i in range(center + 1, pos + 1):
            chars[i] = "█"

    bar_str = "".join(chars)
    formatted = f"{value:+.2f} [{bar_str}]"
    return Text(formatted)
