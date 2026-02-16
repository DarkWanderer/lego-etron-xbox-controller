"""Debug script to see axis/button values via XInput."""
import time
import XInput

connected = XInput.get_connected()
print(f"Controllers connected: {connected}")
if not any(connected):
    print("No controller detected!")
    exit()

idx = connected.index(True)
print(f"Using controller #{idx}")
print()
print("Move sticks, press triggers, press buttons. Ctrl-C to quit.")
print("=" * 60)

AXIS_NAMES = ["LX", "LY", "RX", "RY", "LT", "RT"]

try:
    while True:
        state = XInput.get_state(idx)
        (lx, ly), (rx, ry) = XInput.get_thumb_values(state)
        lt, rt = XInput.get_trigger_values(state)
        buttons = XInput.get_button_values(state)

        axes = [lx, ly, rx, ry, lt, rt]
        parts = []
        for i, val in enumerate(axes):
            if abs(val) > 0.05:
                parts.append(f"{AXIS_NAMES[i]}={val:+.3f}")
        for name, pressed in buttons.items():
            if pressed:
                parts.append(f"[{name}]")
        if parts:
            print("  ".join(parts))
        time.sleep(0.05)
except KeyboardInterrupt:
    pass
