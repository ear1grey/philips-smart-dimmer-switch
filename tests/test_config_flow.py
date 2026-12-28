"""Adding a remote, and its options."""

from __future__ import annotations

from homeassistant.config_entries import SOURCE_BLUETOOTH, SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from custom_components.philips_ble_remote.const import DOMAIN

from .common import (
    ADDRESS,
    ON,
    OTHER_ADDRESS,
    UP,
    add_remote,
    advertise,
    hear,
    packet,
    press,
)


def discovered(hass: HomeAssistant) -> list[str]:
    return [
        flow["context"]["unique_id"]
        for flow in hass.config_entries.flow.async_progress_by_handler(DOMAIN)
        if flow["context"]["source"] == SOURCE_BLUETOOTH
    ]


async def test_discovers_a_remote(hass: HomeAssistant) -> None:
    await add_remote(hass, OTHER_ADDRESS)  # Starts Bluetooth.
    await press(hass, ON, 1)
    assert discovered(hass) == [ADDRESS]
    [flow] = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {"address": ADDRESS}


async def test_does_not_discover_other_devices(hass: HomeAssistant) -> None:
    await add_remote(hass, OTHER_ADDRESS)
    await advertise(hass, b"\x41" + packet(ON, 1)[1:])
    assert discovered(hass) == []
    await advertise(hass, packet(ON, 1, address="AA:BB:CC:DD:EE:03"))
    assert discovered(hass) == []


async def test_detects_by_pressing_a_button(hass: HomeAssistant) -> None:
    await add_remote(hass, OTHER_ADDRESS)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.MENU
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "detect"}
    )
    assert result["type"] is FlowResultType.SHOW_PROGRESS
    # Waiting for each of these would wait for the whole detection.
    hear(packet(ON, 1, address=OTHER_ADDRESS), OTHER_ADDRESS)  # Already set up.
    hear(packet(UP, 1, battery=255))
    await hass.async_block_till_done()
    result = await hass.config_entries.flow.async_configure(result["flow_id"])
    assert result["step_id"] == "detect_confirm"
    assert result["description_placeholders"] == {
        "address": ADDRESS,
        "button": "brightness_up",
        "battery": "?",
    }
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_enters_an_address(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "manual"}
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"address": "no"})
    assert result["errors"] == {"address": "invalid_address"}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"address": ADDRESS.lower().replace(":", "-")}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {"address": ADDRESS}


async def test_options(hass: HomeAssistant) -> None:
    entry = await add_remote(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    choices = {key.schema: key.default() for key in result["data_schema"].schema}
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {**choices, "double_off": True}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.runtime_data.double_buttons == {"off"}
