"""Event entities: one for the whole remote, and one for each of its buttons."""

from __future__ import annotations

from homeassistant.components.event import EventDeviceClass, EventEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import PhilipsRemote, PhilipsRemoteConfigEntry
from .const import ATTR_PRESS_COUNT, BUTTONS, EVENT_TYPES, MULTI_PRESS, SINGLE_PRESS
from .entity import PhilipsRemoteEntity
from .parser import Press


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PhilipsRemoteConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    remote = entry.runtime_data
    async_add_entities(
        [
            PhilipsRemoteButtonEvent(remote),
            *(PhilipsRemoteOneButtonEvent(remote, name) for name in BUTTONS.values()),
        ]
    )


class PhilipsRemoteButtonEvent(PhilipsRemoteEntity, EventEntity):
    """Any button, with the button as the event type."""

    _attr_device_class = EventDeviceClass.BUTTON
    _attr_translation_key = "button"
    _attr_event_types = EVENT_TYPES

    def __init__(self, remote: PhilipsRemote) -> None:
        super().__init__(remote, "button")

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self.remote.async_add_listener(self._handle_press))

    @callback
    def _handle_press(self, press: Press) -> None:
        self._trigger_event(press.name, {"button": press.button, "press_type": press.press_type})
        self.async_write_ha_state()


class PhilipsRemoteOneButtonEvent(PhilipsRemoteEntity, EventEntity):
    """One button, with Home Assistant's standard event types.

    These work with its own "Button pressed" trigger. The remote doesn't say when a
    button is released. It repeats the press for as long as brightness up or down is
    held, and each repeat is one more single press here.
    """

    _attr_device_class = EventDeviceClass.BUTTON

    def __init__(self, remote: PhilipsRemote, name: str) -> None:
        super().__init__(remote, name)
        self._button = name
        self._attr_translation_key = name
        self._attr_event_types = [SINGLE_PRESS]
        if name in remote.double_buttons:
            self._attr_event_types.append(MULTI_PRESS)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self.remote.async_add_listener(self._handle_press))

    @callback
    def _handle_press(self, press: Press) -> None:
        if BUTTONS.get(press.button) != self._button:
            return
        if press.double:
            self._trigger_event(MULTI_PRESS, {ATTR_PRESS_COUNT: 2})
        else:
            self._trigger_event(SINGLE_PRESS)
        self.async_write_ha_state()
