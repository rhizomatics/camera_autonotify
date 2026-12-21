"""Frigate entries made before their titles said so are given the suffix once, so the same camera's entries from
Frigate, ONVIF and anpr2mqtt can be told apart, after a dash as Appliance AutoNotify has it, as in *Driveway - Frigate*"""

import pytest
from homeassistant.const import CONF_TYPE
from homeassistant.core import HomeAssistant

from custom_components.camera_autonotify.const import (
    CONF_SOURCE_ENTRY_ID,
    CONF_SOURCE_NAME,
    DOMAIN,
    TYPE_ANPR,
    TYPE_ANPR_EVENT,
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
        (TYPE_CAMERA, "Driveway - Frigate"),
        (TYPE_ZONE, "Driveway - Frigate"),
        (TYPE_IMAGE_PROCESSING, "Driveway - Image processing"),
    ],
)
async def test_titled_by_source(hass: HomeAssistant, kind: str, title: str):
    entry = await migrated(hass, kind, "Driveway")
    assert entry.title == title
    assert entry.minor_version == 4
    # notifications still name it as before
    assert entry_name(entry) == "Driveway"


@pytest.mark.parametrize(
    ("kind", "title"),
    [
        (TYPE_CAMERA, "Driveway - Frigate"),
        (TYPE_ONVIF, "Driveway - ONVIF"),
        (TYPE_ANPR, "Driveway anpr2mqtt"),
    ],
)
async def test_others_kept(hass: HomeAssistant, kind: str, title: str):
    entry = await migrated(hass, kind, title)
    assert entry.title == title
    assert entry.minor_version == 4


@pytest.mark.parametrize("minor_version", [1, 2])
@pytest.mark.parametrize(
    ("kind", "before", "after"),
    [
        (TYPE_CAMERA, "Driveway (Frigate)", "Driveway - Frigate"),
        (TYPE_ZONE, "Driveway (Frigate)", "Driveway - Frigate"),
        (TYPE_IMAGE_PROCESSING, "Driveway (Image processing)", "Driveway - Image processing"),
        (TYPE_ONVIF, "Driveway (ONVIF)", "Driveway - ONVIF"),
    ],
)
async def test_brackets_become_a_dash(hass: HomeAssistant, kind: str, before: str, after: str, minor_version: int):
    """As titled up to 1.4.0-beta5, renamed by hand or not"""
    entry = await migrated(hass, kind, before, minor_version=minor_version)
    assert entry.title == after
    assert entry.minor_version == 4
    assert entry_name(entry) == "Driveway"


@pytest.mark.parametrize("kind", [TYPE_ANPR, TYPE_ANPR_EVENT])
async def test_anpr2mqtt_titled_by_source(hass: HomeAssistant, kind: str):
    """Its device said it was anpr2mqtt's until 1.4.0-beta6, and now there's none"""
    entry = await migrated(hass, kind, "plate driveway", minor_version=3)
    assert entry.title == "plate driveway - anpr2mqtt"
    assert entry.minor_version == 4
    assert entry_name(entry) == "plate driveway"


async def test_once_only(hass: HomeAssistant):
    """A title the user changed since is theirs"""
    entry = await migrated(hass, TYPE_CAMERA, "Driveway", minor_version=2)
    assert entry.title == "Driveway"
    assert entry.minor_version == 4


def test_name_without_its_source():
    """Notifications say only the camera's name, from titles of either form"""
    for title in ("Driveway - Frigate", "Driveway (Frigate)", "Driveway - ONVIF", "Driveway"):
        assert entry_name(MockConfigEntry(domain=DOMAIN, title=title)) == "Driveway"
