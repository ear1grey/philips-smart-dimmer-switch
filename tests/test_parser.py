"""Reading packets, with no Home Assistant running."""

from __future__ import annotations

import pytest

from custom_components.philips_ble_remote.const import BUTTONS
from custom_components.philips_ble_remote.parser import is_newer, parse

from .common import ADDRESS, ON, OTHER_ADDRESS, UP, packet, service_info


@pytest.mark.parametrize(("code", "name"), BUTTONS.items())
def test_reads_every_button(code: int, name: str) -> None:
    press = parse(service_info(packet(code, counter=300, battery=87)))
    assert press is not None
    assert (press.name, press.counter, press.battery) == (name, 300, 87)


def test_unknown_button_is_kept() -> None:
    press = parse(service_info(packet(0x55, 1)))
    assert press is not None
    assert (press.name, press.button) == ("unknown", 0x55)


def test_impossible_battery_is_no_reading() -> None:
    press = parse(service_info(packet(ON, 1, battery=255)))
    assert press is not None
    assert press.battery is None


@pytest.mark.parametrize(
    "info",
    [
        pytest.param(service_info(packet(ON, 1), manufacturer_id=76), id="another maker"),
        pytest.param(service_info(packet(ON, 1)[:18]), id="too short"),
        pytest.param(service_info(b""), id="empty"),
        pytest.param(service_info(b"\x41" + packet(ON, 1)[1:]), id="another kind of frame"),
        pytest.param(service_info(packet(ON, 1, address=OTHER_ADDRESS)), id="another sender"),
    ],
)
def test_ignores_what_is_not_the_remote(info) -> None:
    assert parse(info) is None


def test_address_is_not_checked_on_macos() -> None:
    uuid = "5A9A4F3C-9B1E-4E9A-8E53-0C6E0B2D7F11"
    press = parse(service_info(packet(UP, 1, address=ADDRESS), address=uuid))
    assert press is not None
    assert press.name == "brightness_up"


@pytest.mark.parametrize(
    ("counter", "last", "newer"),
    [
        (6, 5, True),
        (5, 5, False),
        (5, 6, False),
        (100, 5, True),
        # Whether the counter is one byte long or four, it can go past 255.
        (0, 255, True),
        (256, 255, True),
        (255, 0, False),
        (255, 256, False),
        (0, 2**32 - 1, True),
    ],
)
def test_newer(counter: int, last: int, newer: bool) -> None:
    assert is_newer(counter, last) is newer
