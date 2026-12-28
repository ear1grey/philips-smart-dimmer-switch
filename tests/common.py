"""A remote to press.

The packets have the layout of real ones, captured from a remote, with a made-up
address. The last four bytes differ on every real press and aren't used.
"""

from __future__ import annotations

import time

from bleak.backends.device import BLEDevice
from bleak.backends.scanner import AdvertisementData
from habluetooth import get_manager
from home_assistant_bluetooth import BluetoothServiceInfoBleak
from homeassistant.core import HomeAssistant
from pytest_homeassistant.common import MockConfigEntry

from custom_components.philips_ble_remote.const import DOMAIN, EVENT, MANUFACTURER_ID

ADDRESS = "AA:BB:CC:DD:EE:01"
OTHER_ADDRESS = "AA:BB:CC:DD:EE:02"

ON, OFF, DOWN, UP = 0x01, 0x02, 0x08, 0x09
BUTTON_1, BUTTON_2, BUTTON_3, BUTTON_4 = 0x10, 0x11, 0x12, 0x13


def packet(button: int, counter: int, battery: int = 100, address: str = ADDRESS) -> bytes:
    return (
        b"\x40"
        + bytes.fromhex(address.replace(":", ""))
        + b"\x01\x01\x00\x81"
        + counter.to_bytes(4, "little")
        + b"\x20"
        + bytes([button, 0x01, battery])
        + bytes([counter & 0xFF, 0xAA, 0xBB, 0xCC])
    )


def service_info(
    data: bytes, address: str = ADDRESS, manufacturer_id: int = MANUFACTURER_ID
) -> BluetoothServiceInfoBleak:
    manufacturer_data = {manufacturer_id: data}
    return BluetoothServiceInfoBleak(
        name=address,
        address=address,
        rssi=-60,
        manufacturer_data=manufacturer_data,
        service_data={},
        service_uuids=[],
        source="local",
        device=BLEDevice(address, None, {}),
        advertisement=AdvertisementData(
            local_name=None,
            manufacturer_data=manufacturer_data,
            service_data={},
            service_uuids=[],
            tx_power=None,
            rssi=-60,
            platform_data=(),
        ),
        connectable=False,
        time=time.monotonic(),
        tx_power=None,
    )


def hear(data: bytes, address: str = ADDRESS) -> None:
    """Have Home Assistant's Bluetooth hear a packet."""
    get_manager().scanner_adv_received(service_info(data, address))


async def advertise(hass: HomeAssistant, data: bytes, address: str = ADDRESS) -> None:
    """Have a packet heard, and wait for all that follows from it."""
    hear(data, address)
    await hass.async_block_till_done()


async def press(
    hass: HomeAssistant, button: int, counter: int, battery: int = 100, address: str = ADDRESS
) -> None:
    await advertise(hass, packet(button, counter, battery, address), address)


async def add_remote(
    hass: HomeAssistant, address: str = ADDRESS, options: dict | None = None
) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN, unique_id=address, data={"address": address}, options=options or {}
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def record(hass: HomeAssistant) -> list[dict]:
    """Collect the bus events from here on."""
    events: list[dict] = []
    hass.bus.async_listen(EVENT, lambda event: events.append(dict(event.data)))
    return events
