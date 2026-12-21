"""The Last notification snapshot camera, of the snapshot last notified, for a dashboard"""

from __future__ import annotations

from collections.abc import Callable
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest
from aiohttp import ClientError
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.core_config import async_process_ha_core_config
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from custom_components.camera_autonotify.camera import LastSnapshotCamera
from custom_components.camera_autonotify.compat import LINKED_DEVICES
from custom_components.camera_autonotify.const import DOMAIN

from .conftest import FRIGATE_ENTRY_ID, FakeMQTT, add_frigate
from .test_discovery import set_up_discovery
from .test_notifier import DETECTION, ENTRY_ID, notifier
from .test_settings import entry_titled

if TYPE_CHECKING:
    from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker

SNAPSHOT = f"http://10.0.0.2:8123/api/frigate/notifications/{DETECTION}/snapshot.jpg"


async def test_reads_notified_snapshot(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker):
    await async_process_ha_core_config(
        hass, {"internal_url": "http://10.0.0.2:8123", "external_url": "https://x.example"}
    )
    add_frigate(hass)
    found = notifier(hass, options={"last_snapshot": True})
    camera = LastSnapshotCamera(hass, found.entry, found, f"{ENTRY_ID}_last_snapshot")
    # nothing notified yet
    assert await camera.async_camera_image() is None
    aioclient_mock.get(SNAPSHOT, content=b"jpeg")
    found.last_snapshot = DETECTION
    # from Home Assistant itself, once for the detection
    assert await camera.async_camera_image() == b"jpeg"
    assert await camera.async_camera_image() == b"jpeg"
    assert aioclient_mock.call_count == 1


async def test_snapshot_not_fetched(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker):
    await async_process_ha_core_config(hass, {"internal_url": "http://10.0.0.2:8123"})
    add_frigate(hass)
    found = notifier(hass, options={"last_snapshot": True})
    found.last_snapshot = DETECTION
    camera = LastSnapshotCamera(hass, found.entry, found, f"{ENTRY_ID}_last_snapshot")
    aioclient_mock.get(SNAPSHOT, exc=ClientError("refused"))
    assert await camera.async_camera_image() is None


async def test_only_where_chosen(hass: HomeAssistant, fake_mqtt: FakeMQTT):
    add_frigate(hass)
    await set_up_discovery(hass)
    entry = entry_titled(hass, "Courtyard")
    registry = er.async_get(hass)
    unique_id = f"{entry.entry_id}_last_snapshot"
    assert registry.async_get_entity_id(Platform.CAMERA, DOMAIN, unique_id) is None

    hass.config_entries.async_update_entry(entry, options={"last_snapshot": True})
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    entity_id = registry.async_get_entity_id(Platform.CAMERA, DOMAIN, unique_id)
    assert entity_id is not None
    assert hass.states.get(entity_id) is not None

    # gone again, not left unavailable
    hass.config_entries.async_update_entry(entry, options={})
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert registry.async_get_entity_id(Platform.CAMERA, DOMAIN, unique_id) is None


async def test_no_url_for_home_assistant(hass: HomeAssistant):
    add_frigate(hass)
    found = notifier(hass, options={"last_snapshot": True})
    found.last_snapshot = DETECTION
    assert await LastSnapshotCamera(hass, found.entry, found, "x").async_camera_image() is None


async def test_never_a_zones(hass: HomeAssistant, fake_mqtt: FakeMQTT):
    from .test_settings import fields_of, open_settings

    add_frigate(hass)
    await set_up_discovery(hass, discover_zones=True)
    assert "notify.last_snapshot" in fields_of(await open_settings(hass))
    assert "notify.last_snapshot" not in fields_of(await open_settings(hass, "Pend"))


async def test_unavailable_with_frigate(hass: HomeAssistant, fake_mqtt: FakeMQTT):
    """As the Frigate integration finds the server, told by its coordinator"""
    listeners: list[Callable[[], None]] = []

    def add_listener(update: Callable[[], None], context: object = None) -> Callable[[], None]:
        listeners.append(update)
        return lambda: None

    coordinator = SimpleNamespace(last_update_success=True, data={}, async_add_listener=add_listener)
    add_frigate(hass)
    hass.data["frigate"][FRIGATE_ENTRY_ID]["coordinator"] = coordinator
    await set_up_discovery(hass)
    entry = entry_titled(hass, "Courtyard")
    hass.config_entries.async_update_entry(entry, options={"last_snapshot": True})
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    entity_id = er.async_get(hass).async_get_entity_id(Platform.CAMERA, DOMAIN, f"{entry.entry_id}_last_snapshot")
    assert entity_id is not None
    state = hass.states.get(entity_id)
    assert state is not None
    assert state.state != "unavailable"
    coordinator.last_update_success = False
    listeners[-1]()
    state = hass.states.get(entity_id)
    assert state is not None
    assert state.state == "unavailable"


async def test_on_the_cameras_own_device(hass: HomeAssistant, fake_mqtt: FakeMQTT):
    """As Home Assistant's helpers put their entities on the device of what they're made from"""
    add_frigate(hass)
    await set_up_discovery(hass)
    entry = entry_titled(hass, "Courtyard")
    hass.config_entries.async_update_entry(entry, options={"last_snapshot": True})
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    registry = er.async_get(hass)
    entity_id = registry.async_get_entity_id(Platform.CAMERA, DOMAIN, f"{entry.entry_id}_last_snapshot")
    assert entity_id is not None
    found = registry.async_get(entity_id)
    assert found is not None
    assert found.device_id == entry.data["device_id"]
    state = hass.states.get(entity_id)
    assert state is not None
    assert state.name == "Courtyard Last notification snapshot"


@pytest.mark.skipif(not LINKED_DEVICES, reason="a device of its own was only made where devices are linked")
async def test_device_of_its_own_removed(hass: HomeAssistant, fake_mqtt: FakeMQTT):
    """Up to 1.4.0-beta5 each entry had a device of its own, linked to the camera's: it's removed, and its camera moved
    to the camera's own device, keeping its entity id"""
    add_frigate(hass)
    await set_up_discovery(hass)
    entry = entry_titled(hass, "Courtyard")
    devices = dr.async_get(hass)
    source = devices.async_get(entry.data["device_id"])
    assert source is not None
    own = devices.async_get_or_create(config_entry_id=entry.entry_id, identifiers=set(source.identifiers))
    registry = er.async_get(hass)
    unique_id = f"{entry.entry_id}_last_snapshot"
    before = registry.async_get_or_create(
        Platform.CAMERA, DOMAIN, unique_id, config_entry=entry, device_id=own.id, suggested_object_id="courtyard_shot"
    )

    hass.config_entries.async_update_entry(entry, options={"last_snapshot": True})
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    assert dr.async_entries_for_config_entry(devices, entry.entry_id) == []
    assert devices.async_get(source.id) is not None
    moved = registry.async_get(before.entity_id)
    assert moved is not None
    assert moved.unique_id == unique_id
    assert moved.device_id == source.id
