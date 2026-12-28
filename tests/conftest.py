"""Shared fixtures."""

from __future__ import annotations

from pathlib import Path

import pytest
from homeassistant.core import HomeAssistant


@pytest.fixture(autouse=True)
def _no_real_bluetooth(mock_bluetooth) -> None:
    """Keep Home Assistant away from any Bluetooth adapter there is."""


@pytest.fixture(autouse=True)
def _own_blueprints(hass: HomeAssistant, tmp_path: Path) -> None:
    """Keep the blueprints that Home Assistant writes out of this repository."""
    hass.config.config_dir = str(tmp_path)
