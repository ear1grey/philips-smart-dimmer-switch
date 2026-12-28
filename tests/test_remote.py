"""Presses, from Bluetooth to events and entities."""

from __future__ import annotations

from datetime import timedelta
from unittest.mock import patch

from homeassistant.core import Event, HomeAssistant, State, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import (
    async_fire_time_changed,
    mock_restore_cache_with_extra_data,
)

from .common import (
    ADDRESS,
    BUTTON_1,
    BUTTON_2,
    BUTTON_3,
    BUTTON_4,
    DOWN,
    OFF,
    ON,
    OTHER_ADDRESS,
    UP,
    add_remote,
    advertise,
    packet,
    press,
    record,
)

BATTERY = "sensor.philips_remote_battery"


def names(events: list[dict]) -> list[str]:
    return [event["button_name"] for event in events]


async def test_a_real_session(hass: HomeAssistant) -> None:
    """The buttons, counters and battery levels of a session with a real remote.

    Brighter and dimmer were each pressed or held long enough for several packets.
    """
    await add_remote(hass)
    events = record(hass)
    session = [
        (ON, 100),
        (OFF, 100),
        *[(UP, 98)] * 5,
        *[(DOWN, 98)] * 6,
        (BUTTON_1, 96),
        (BUTTON_2, 95),
        (BUTTON_3, 96),
        (BUTTON_4, 95),
    ]
    for counter, (button, battery) in enumerate(session, start=124):
        await press(hass, button, counter, battery)
    assert names(events) == [
        "on",
        "off",
        *["brightness_up"] * 5,
        *["brightness_down"] * 6,
        "button_1",
        "button_2",
        "button_3",
        "button_4",
    ]


async def test_event_says_which_remote(hass: HomeAssistant) -> None:
    await add_remote(hass)
    await add_remote(hass, OTHER_ADDRESS)
    events = record(hass)
    await press(hass, ON, 1)
    await press(hass, ON, 1, address=OTHER_ADDRESS)
    assert [e["address"] for e in events] == [ADDRESS, OTHER_ADDRESS]
    registry = dr.async_get(hass)
    for event in events:
        device = registry.async_get(event["device_id"])
        assert ("philips_ble_remote", event["address"]) in device.identifiers


async def test_same_press_counts_once(hass: HomeAssistant) -> None:
    await add_remote(hass)
    events = record(hass)
    await press(hass, ON, 5, battery=100)
    await press(hass, ON, 5, battery=99)
    assert names(events) == ["on"]


async def test_late_copies_are_dropped(hass: HomeAssistant) -> None:
    await add_remote(hass)
    events = record(hass)
    await press(hass, ON, 5)
    await press(hass, OFF, 6)
    await press(hass, ON, 5)
    await press(hass, OFF, 6)
    assert names(events) == ["on", "off"]


async def test_replaying_one_press_does_nothing(hass: HomeAssistant) -> None:
    await add_remote(hass)
    await press(hass, ON, 20)
    events = record(hass)
    for battery in range(90, 100):  # Differs, or Bluetooth itself would drop it.
        await press(hass, OFF, 10, battery)
    assert events == []


async def test_works_again_after_a_new_battery(hass: HomeAssistant) -> None:
    await add_remote(hass)
    await press(hass, ON, 100)
    events = record(hass)
    for counter, button in enumerate([ON, OFF, ON, OFF], start=1):
        await press(hass, button, counter)
    assert names(events) == ["on", "off"]
    assert [e["counter"] for e in events] == [3, 4]


async def test_counter_can_wrap(hass: HomeAssistant) -> None:
    await add_remote(hass)
    events = record(hass)
    for counter in (254, 255, 0, 1):
        await press(hass, ON, counter)
    assert len(events) == 4


async def test_other_philips_devices_are_ignored(hass: HomeAssistant) -> None:
    await add_remote(hass)
    events = record(hass)
    await advertise(hass, b"\x41" + packet(ON, 1)[1:])
    await advertise(hass, packet(ON, 2, address=OTHER_ADDRESS))
    assert events == []


async def test_press_from_before_setup_is_not_replayed(hass: HomeAssistant) -> None:
    await add_remote(hass, OTHER_ADDRESS)  # Starts Bluetooth.
    await press(hass, ON, 7)
    events = record(hass)
    await add_remote(hass)
    assert events == []
    await press(hass, OFF, 8)
    assert names(events) == ["off"]


async def test_each_button_has_its_own_entity(hass: HomeAssistant) -> None:
    await add_remote(hass)
    await press(hass, BUTTON_2, 1)
    state = hass.states.get("event.philips_remote_button_2")
    assert state.attributes["event_type"] == "single_press"
    assert state.attributes["event_types"] == ["single_press"]
    assert state.attributes["device_class"] == "button"
    assert hass.states.get("event.philips_remote_button_1").state == "unknown"
    assert hass.states.get("event.philips_remote_button").attributes["event_type"] == "button_2"


async def test_held_button_is_a_run_of_presses(hass: HomeAssistant) -> None:
    await add_remote(hass)
    changes: list[str] = []

    @callback
    def changed(event: Event) -> None:
        if event.data["entity_id"] == "event.philips_remote_brightness_up":
            changes.append(event.data["new_state"].state)

    hass.bus.async_listen("state_changed", changed)
    for counter in range(1, 6):
        await press(hass, UP, counter)
    assert len(set(changes)) == 5


async def test_double_press(hass: HomeAssistant) -> None:
    await add_remote(hass, options={"double_on": True, "double_press_delay": 0.5})
    events = record(hass)
    await press(hass, ON, 1)
    assert events == []
    await press(hass, ON, 2)
    assert names(events) == ["on_double"]
    state = hass.states.get("event.philips_remote_on")
    assert state.attributes["event_types"] == ["single_press", "multi_press"]
    assert state.attributes["event_type"] == "multi_press"
    assert state.attributes["press_count"] == 2


async def test_single_press_waits_only_when_double_is_on(hass: HomeAssistant) -> None:
    await add_remote(hass, options={"double_on": True, "double_press_delay": 0.5})
    events = record(hass)
    await press(hass, OFF, 1)
    assert names(events) == ["off"]
    await press(hass, ON, 2)
    assert names(events) == ["off"]
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=1))
    await hass.async_block_till_done()
    assert names(events) == ["off", "on"]
    assert hass.states.get("event.philips_remote_on").attributes["event_type"] == "single_press"


async def test_works_with_the_button_pressed_trigger(hass: HomeAssistant) -> None:
    await add_remote(hass, options={"double_on": True})
    done: list[str] = []
    hass.bus.async_listen("done", callback(lambda event: done.append(event.data["what"])))
    assert await async_setup_component(
        hass,
        "automation",
        {
            "automation": [
                {
                    "alias": what,
                    "triggers": {
                        "trigger": "button.pressed",
                        "target": {"entity_id": f"event.philips_remote_{button}"},
                        "options": {"press_count": presses},
                    },
                    "actions": {"event": "done", "event_data": {"what": what}},
                }
                for what, button, presses in (
                    ("button 1", "button_1", 1),
                    ("on twice", "on", 2),
                    ("off", "off", 1),
                )
            ]
        },
    )
    await hass.async_block_till_done()
    for counter, button in enumerate((BUTTON_1, ON, ON, OFF), start=1):
        await press(hass, button, counter)
    assert done == ["button 1", "on twice", "off"]


async def test_battery_is_read_after_a_rest(hass: HomeAssistant) -> None:
    await add_remote(hass)
    now = hass.loop.time()
    with patch.object(hass.loop, "time", side_effect=lambda: now):
        await press(hass, UP, 1, battery=100)
        assert hass.states.get(BATTERY).state == "100"
        for counter, battery in enumerate([98, 96, 95], start=2):
            now += 1
            await press(hass, UP, counter, battery)
        assert hass.states.get(BATTERY).state == "100"
        now += 61
        await press(hass, UP, 5, battery=99)
        assert hass.states.get(BATTERY).state == "99"
        now += 61
        await press(hass, UP, 6, battery=255)
        assert hass.states.get(BATTERY).state == "99"


async def test_battery_survives_a_restart(hass: HomeAssistant) -> None:
    mock_restore_cache_with_extra_data(
        hass,
        [
            (
                State(BATTERY, "77"),
                {"native_value": 77, "native_unit_of_measurement": "%"},
            )
        ],
    )
    await add_remote(hass)
    assert hass.states.get(BATTERY).state == "77"


async def test_rediscovery_does_not_reload(hass: HomeAssistant) -> None:
    """The first press after setup makes Home Assistant update the entry."""
    entry = await add_remote(hass, options={"double_on": True})
    remote = entry.runtime_data
    await press(hass, ON, 1)
    assert entry.discovery_keys
    assert entry.runtime_data is remote


async def test_changed_options_reload(hass: HomeAssistant) -> None:
    entry = await add_remote(hass)
    remote = entry.runtime_data
    hass.config_entries.async_update_entry(entry, options={"double_on": True})
    await hass.async_block_till_done()
    assert entry.runtime_data is not remote
    assert entry.runtime_data.double_buttons == {"on"}


async def test_unload(hass: HomeAssistant) -> None:
    entry = await add_remote(hass)
    events = record(hass)
    assert await hass.config_entries.async_unload(entry.entry_id)
    await press(hass, ON, 1)
    assert events == []
