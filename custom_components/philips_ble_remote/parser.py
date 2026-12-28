"""Decode the remote's manufacturer data.

  byte 0      - frame type, 0x40 on every remote seen so far
  bytes 1-6   - the remote's own Bluetooth address
  bytes 11-14 - press counter (increments each press, used to drop repeats)
  byte 16     - button code
  byte 17     - press type
  byte 18     - battery (%)

Only the counter's first byte has been seen to change. The three after it have
always been zero, as the rest of a little-endian counter would be.
"""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.bluetooth import BluetoothServiceInfoBleak

from .const import BUTTONS, DOUBLE_SUFFIX, FRAME_TYPE, MANUFACTURER_ID, UNKNOWN


@dataclass(frozen=True)
class Press:
    counter: int
    button: int
    press_type: int
    battery: int | None
    double: bool = False

    @property
    def name(self) -> str:
        name = BUTTONS.get(self.button, UNKNOWN)
        return f"{name}{DOUBLE_SUFFIX}" if self.double and name != UNKNOWN else name


def parse(service_info: BluetoothServiceInfoBleak) -> Press | None:
    data = service_info.manufacturer_data.get(MANUFACTURER_ID)
    if data is None or len(data) < 19 or not _is_remote(data, service_info.address):
        return None
    return Press(
        counter=int.from_bytes(data[11:15], "little"),
        button=data[16],
        press_type=data[17],
        battery=data[18] if data[18] <= 100 else None,
    )


def _is_remote(data: bytes, address: str) -> bool:
    """Tell a remote from anything else that advertises with Philips' maker ID."""
    if data[0] != FRAME_TYPE:
        return False
    try:
        sender = bytes.fromhex(address.replace(":", ""))
    except ValueError:
        # macOS gives an identifier of its own in place of the real address.
        return True
    return data[1:7] == sender


def is_newer(counter: int, last: int) -> bool:
    """Tell whether a press came after the last one, even if the counter wrapped."""
    size = 1 << 8 if counter < 1 << 8 and last < 1 << 8 else 1 << 32
    return 0 < (counter - last) % size < size // 2
