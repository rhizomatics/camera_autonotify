"""Frigate entries made before their titles said so are given the suffix once, so the same camera's entries and
devices from Frigate, ONVIF and anpr2mqtt can be told apart"""

import pytest
from homeassistant.const import CONF_TYPE
from homeassistant.core import HomeAssistant

from custom_components.camera_autonotify.const import (
    CONF_SOURCE_ENTRY_ID,
    CONF_SOURCE_NAME,
    DOMAIN,
    TYPE_ANPR,
    TYPE_CAMERA,
    TYPE_IMAGE_PROCESSING,
    TYPE_ONVIF,
    TYPE_ZONE,
)
from custom_components.camera_autonotify.entries import entry_name

from .ha_testing import MockConfigEntry


async def migrated(hass: HomeAssistant, kind: str, title: str, minor_version: int = 1) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title=title,
        data={CONF_TYPE: kind, CONF_SOURCE_ENTRY_ID: "missing", CONF_SOURCE_NAME: "driveway"},
        version=1,
        minor_version=minor_version,
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


@pytest.mark.parametrize(
    ("kind", "title"),
    [
        (TYPE_CAMERA, "Driveway (Frigate)"),
        (TYPE_ZONE, "Driveway (Frigate)"),
        (TYPE_IMAGE_PROCESSING, "Driveway (Image processing)"),
    ],
)
async def test_titled_by_source(hass: HomeAssistant, kind: str, title: str):
    entry = await migrated(hass, kind, "Driveway")
    assert entry.title == title
    assert entry.minor_version == 2
    # notifications still name it as before
    assert entry_name(entry) == "Driveway"


@pytest.mark.parametrize(
    ("kind", "title"),
    [
        (TYPE_CAMERA, "Driveway (Frigate)"),
        (TYPE_ONVIF, "Driveway (ONVIF)"),
        (TYPE_ANPR, "Driveway anpr2mqtt"),
    ],
)
async def test_others_kept(hass: HomeAssistant, kind: str, title: str):
    entry = await migrated(hass, kind, title)
    assert entry.title == title
    assert entry.minor_version == 2


async def test_once_only(hass: HomeAssistant):
    """A title the user changed since is theirs"""
    entry = await migrated(hass, TYPE_CAMERA, "Driveway", minor_version=2)
    assert entry.title == "Driveway"
