"""Philips BLE remote: button presses broadcast as BLE advertisements."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import replace
import logging
from typing import Any

from homeassistant.components import bluetooth
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_ADDRESS, Platform
from homeassistant.core import HomeAssistant, callback

from .const import (
    BATTERY_REST,
    BUTTONS,
    CONF_DOUBLE_DELAY,
    CONF_DOUBLE_PREFIX,
    DEFAULT_DOUBLE_DELAY,
    EVENT,
    RESTART_PRESSES,
)
from .parser import Press, is_newer, parse

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [Platform.EVENT, Platform.SENSOR]

type PhilipsRemoteConfigEntry = ConfigEntry[PhilipsRemote]


class PhilipsRemote:
    """Tracks one remote and hands each new press to its entities."""

    def __init__(
        self,
        hass: HomeAssistant,
        address: str,
        double_delay: float,
        double_buttons: set[str],
    ) -> None:
        self.hass = hass
        self.address = address
        self.double_delay = double_delay
        self.double_buttons = double_buttons
        self.options: dict[str, Any] = {}
        self.device_id: str | None = None  # Set once its entities are added.
        self.battery: int | None = None
        self._last_press_at: float | None = None
        self._last_counter: int | None = None
        self._old_counter: int | None = None
        self._old_presses = 0
        self._pending: Press | None = None
        self._timer: asyncio.TimerHandle | None = None
        self._listeners: list[Callable[[Press], None]] = []

        # Seed from the last advertisement HA already has, so a cached press
        # isn't replayed as a new one at startup.
        if (last := bluetooth.async_last_service_info(hass, address, connectable=False)) and (
            press := parse(last)
        ):
            self._last_counter = press.counter
            self.battery = press.battery

    @callback
    def async_add_listener(self, listener: Callable[[Press], None]) -> Callable[[], None]:
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    @callback
    def async_handle_advertisement(
        self,
        service_info: bluetooth.BluetoothServiceInfoBleak,
        change: bluetooth.BluetoothChange,
    ) -> None:
        if (press := parse(service_info)) is None or not self._is_new(press.counter):
            return
        self._update_battery(press)
        if press.name not in self.double_buttons:
            # Instant, and a press of any other button ends a pending one.
            self._flush()
            self._dispatch(press)
            return
        if self._pending is not None and self._pending.button == press.button:
            self._cancel_timer()
            self._pending = None
            self._dispatch(replace(press, double=True))
            return
        # A different button ends any pending press right away.
        self._flush()
        self._pending = press
        self._timer = self.hass.loop.call_later(self.double_delay, self._flush)

    def _update_battery(self, press: Press) -> None:
        """Take the battery from the first press after a rest, when it reads true."""
        now = self.hass.loop.time()
        rested = self._last_press_at is None or now - self._last_press_at >= BATTERY_REST
        self._last_press_at = now
        if press.battery is not None and (rested or self.battery is None):
            self.battery = press.battery

    def _is_new(self, counter: int) -> bool:
        """Drop a press that was already handled, or that came before one that was.

        Those are repeats, copies that arrive late through a second Bluetooth
        proxy, and recordings of the remote.
        """
        if counter == self._last_counter:
            return False
        if self._last_counter is not None and not is_newer(counter, self._last_counter):
            if counter == self._old_counter:
                return False
            follows = self._old_counter is not None and is_newer(counter, self._old_counter)
            self._old_presses = self._old_presses + 1 if follows else 1
            self._old_counter = counter
            if self._old_presses < RESTART_PRESSES:
                _LOGGER.debug("Old press from %s ignored: %s", self.address, counter)
                return False
        self._last_counter = counter
        self._old_counter = None
        self._old_presses = 0
        return True

    @callback
    def _flush(self) -> None:
        """Emit the held press as a single press."""
        self._cancel_timer()
        if (press := self._pending) is not None:
            self._pending = None
            self._dispatch(press)

    def _cancel_timer(self) -> None:
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None

    @callback
    def async_shutdown(self) -> None:
        self._cancel_timer()
        self._pending = None

    def _dispatch(self, press: Press) -> None:
        _LOGGER.debug("Press from %s: %s (%s)", self.address, press, press.name)
        # Plain bus event, for the blueprint and for automations that listen to it directly.
        self.hass.bus.async_fire(
            EVENT,
            {
                "address": self.address,
                "device_id": self.device_id,
                "button": press.button,
                "button_name": press.name,
                "press_type": press.press_type,
                "battery": press.battery,
                "counter": press.counter,
            },
        )
        for listener in list(self._listeners):
            listener(press)


async def async_setup_entry(hass: HomeAssistant, entry: PhilipsRemoteConfigEntry) -> bool:
    options = entry.options
    remote = PhilipsRemote(
        hass,
        entry.data[CONF_ADDRESS],
        options.get(CONF_DOUBLE_DELAY, DEFAULT_DOUBLE_DELAY),
        {
            name
            for name in BUTTONS.values()
            if options.get(f"{CONF_DOUBLE_PREFIX}{name}", False)
        },
    )
    remote.options = dict(options)
    entry.runtime_data = remote
    entry.async_on_unload(remote.async_shutdown)
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    entry.async_on_unload(
        bluetooth.async_register_callback(
            hass,
            remote.async_handle_advertisement,
            bluetooth.BluetoothCallbackMatcher(address=remote.address, connectable=False),
            bluetooth.BluetoothScanningMode.PASSIVE,
        )
    )
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def _async_options_updated(hass: HomeAssistant, entry: PhilipsRemoteConfigEntry) -> None:
    # Home Assistant also calls this for changes of its own, such as noting that it has
    # rediscovered the remote. That happens on a press, which a reload could lose.
    if dict(entry.options) != entry.runtime_data.options:
        await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: PhilipsRemoteConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
