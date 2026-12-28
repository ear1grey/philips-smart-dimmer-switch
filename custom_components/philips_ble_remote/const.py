"""Constants for the Philips BLE Remote integration."""

DOMAIN = "philips_ble_remote"
EVENT = f"{DOMAIN}_button"
MANUFACTURER_ID = 1559
FRAME_TYPE = 0x40  # First byte of the manufacturer data.

# Button code (manufacturer data byte 16) -> event type name.
BUTTONS: dict[int, str] = {
    0x01: "on",
    0x02: "off",
    0x08: "brightness_down",
    0x09: "brightness_up",
    0x10: "button_1",
    0x11: "button_2",
    0x12: "button_3",
    0x13: "button_4",
}
UNKNOWN = "unknown"

# A button with double press enabled is held for the configured delay waiting for a second
# press; two within the delay become a single "<button>_double" event.
CONF_DOUBLE_DELAY = "double_press_delay"
DEFAULT_DOUBLE_DELAY = 0.5
MIN_DOUBLE_DELAY = 0.1
MAX_DOUBLE_DELAY = 2.0
CONF_DOUBLE_PREFIX = "double_"  # per-button option key: "double_<button name>"
DOUBLE_SUFFIX = "_double"
EVENT_TYPES: list[str] = [
    *BUTTONS.values(),
    *(f"{name}{DOUBLE_SUFFIX}" for name in BUTTONS.values()),
    UNKNOWN,
]

# Fitting a new battery may start the press counter again. This many presses in a
# row that look old, each newer than the one before, are taken to mean that it did.
RESTART_PRESSES = 3

# The battery reads lower for a while after each press, so it is only read when the
# remote has been left alone for this many seconds.
BATTERY_REST = 60

# Home Assistant's standard event types for buttons. Its own list of them
# (ButtonEventType) has had these two since 2026.12.
SINGLE_PRESS = "single_press"
MULTI_PRESS = "multi_press"
ATTR_PRESS_COUNT = "press_count"
