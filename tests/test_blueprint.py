"""The lights blueprint, with the real light actions."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from homeassistant.components.light import ATTR_BRIGHTNESS, ColorMode, LightEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_component import EntityComponent
from homeassistant.setup import async_setup_component

from .common import (
    BUTTON_1,
    BUTTON_2,
    DOWN,
    OFF,
    ON,
    OTHER_ADDRESS,
    UP,
    add_remote,
    press,
)

BLUEPRINT = Path(__file__).parents[1] / "blueprints/automation/philips_ble_remote/lights.yaml"


class Lamp(LightEntity):
    _attr_name = "Lamp"
    _attr_should_poll = False
    _attr_color_mode = ColorMode.BRIGHTNESS
    _attr_supported_color_modes = {ColorMode.BRIGHTNESS}
    _attr_is_on = False
    _attr_brightness = None

    async def async_turn_on(self, **kwargs) -> None:
        self._attr_is_on = True
        self._attr_brightness = kwargs.get(ATTR_BRIGHTNESS, 255)
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs) -> None:
        self._attr_is_on = False
        self.async_write_ha_state()


@pytest.fixture
async def _lamp(hass: HomeAssistant, tmp_path: Path) -> None:
    folder = tmp_path / "blueprints/automation/philips_ble_remote"
    folder.mkdir(parents=True)
    shutil.copy(BLUEPRINT, folder)
    assert await async_setup_component(hass, "light", {})
    component: EntityComponent = hass.data["light"]
    await component.async_add_entities([Lamp()])


async def use_blueprint(hass: HomeAssistant, device_id: str) -> None:
    assert await async_setup_component(
        hass,
        "automation",
        {
            "automation": {
                "use_blueprint": {
                    "path": "philips_ble_remote/lights.yaml",
                    "input": {
                        "remote": device_id,
                        "lights": {"entity_id": "light.lamp"},
                        "on_brightness": 50,
                        "button_1": [{"event": "button_1_pressed"}],
                    },
                }
            }
        },
    )
    await hass.async_block_till_done()


def percent(hass: HomeAssistant) -> int:
    state = hass.states.get("light.lamp")
    return round((state.attributes.get("brightness") or 0) / 255 * 100)


@pytest.mark.usefixtures("_lamp")
async def test_works_the_lights(hass: HomeAssistant) -> None:
    entry = await add_remote(hass)
    await add_remote(hass, OTHER_ADDRESS)
    await use_blueprint(hass, entry.runtime_data.device_id)
    button_1: list = []
    hass.bus.async_listen("button_1_pressed", lambda event: button_1.append(event))

    await press(hass, ON, 1, address=OTHER_ADDRESS)
    assert hass.states.get("light.lamp").state == "off"

    await press(hass, ON, 1)
    assert hass.states.get("light.lamp").state == "on"
    assert percent(hass) == 50

    for counter in (2, 3, 4):  # Held.
        await press(hass, UP, counter)
    assert percent(hass) == 80

    await press(hass, DOWN, 5)
    assert percent(hass) == 70

    await press(hass, BUTTON_1, 6)
    await press(hass, BUTTON_2, 7)  # Has nothing to do.
    assert len(button_1) == 1
    assert percent(hass) == 70

    await press(hass, OFF, 8)
    assert hass.states.get("light.lamp").state == "off"
