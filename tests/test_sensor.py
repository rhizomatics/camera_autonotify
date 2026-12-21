"""The Last notification sensor of each camera's entry: when it last notified what it saw"""

from __future__ import annotations

from datetime import UTC, datetime

from homeassistant.const import STATE_UNKNOWN, Platform
from homeassistant.core import Context, HomeAssistant, ServiceCall, State
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from custom_components.camera_autonotify.const import DOMAIN
from custom_components.camera_autonotify.notifier import SIGNAL_NOTIFIED, async_notified, async_notify_message
from tests.ha_testing import mock_restore_cache_with_extra_data

from .conftest import add_frigate, mock_supernotify
from .test_discovery import set_up_discovery
from .test_imaging import ALPR, processing
from .test_notifier import ENTRY_ID, decision, described, notifier
from .test_settings import entry_titled

WHEN = "2026-12-20T10:00:00+00:00"


def signals(hass: HomeAssistant, entry_id: str = ENTRY_ID) -> list[datetime]:
    """The times the entry's notifications were said to have gone"""
    found: list[datetime] = []
    async_dispatcher_connect(hass, SIGNAL_NOTIFIED.format(entry_id), found.append)
    return found


def sensor_id(hass: HomeAssistant, entry_id: str) -> str:
    entity_id = er.async_get(hass).async_get_entity_id(Platform.SENSOR, DOMAIN, f"{entry_id}_last_notification")
    assert entity_id is not None
    return entity_id


async def test_on_the_cameras_own_device(hass: HomeAssistant):
    add_frigate(hass)
    await set_up_discovery(hass)
    entry = entry_titled(hass, "Courtyard")
    entity_id = sensor_id(hass, entry.entry_id)
    found = er.async_get(hass).async_get(entity_id)
    assert found is not None
    assert found.device_id == entry.data["device_id"]
    state = hass.states.get(entity_id)
    assert state is not None
    assert state.state == STATE_UNKNOWN
    assert state.name == "Courtyard Last notification"
    assert state.attributes["device_class"] == "timestamp"

    async_notified(hass, entry.entry_id)
    await hass.async_block_till_done()
    state = hass.states.get(entity_id)
    assert state is not None
    assert datetime.fromisoformat(state.state).tzinfo is not None


async def test_kept_through_a_restart(hass: HomeAssistant):
    native = {"__type": str(datetime), "isoformat": WHEN}
    mock_restore_cache_with_extra_data(
        hass,
        (
            (
                State("sensor.courtyard_last_notification", WHEN),
                {"native_value": native, "native_unit_of_measurement": None},
            ),
        ),
    )
    add_frigate(hass)
    await set_up_discovery(hass)
    entry = entry_titled(hass, "Courtyard")
    state = hass.states.get(sensor_id(hass, entry.entry_id))
    assert state is not None
    assert datetime.fromisoformat(state.state) == datetime(2026, 12, 20, 10, tzinfo=UTC)


async def test_image_processing_named_by_its_entry(hass: HomeAssistant):
    """With no device to be on"""
    add_frigate(hass)
    processing(hass, ALPR, "alpr")
    await set_up_discovery(hass)
    entry = entry_titled(hass, "Openalpr Courtyard")
    state = hass.states.get(sensor_id(hass, entry.entry_id))
    assert state is not None
    assert state.name == "Openalpr Courtyard Last notification"


async def test_set_by_a_review_notified(hass: HomeAssistant):
    """Once sent, and not by an update of one already sent, such as its GenAI description"""
    add_frigate(hass)
    mock_supernotify(hass)
    found = signals(hass)
    await notifier(hass).async_notify(decision(), Context())
    assert len(found) == 1
    await notifier(hass).async_notify(described("A person at the door"), Context())
    assert len(found) == 1


async def test_not_set_when_it_fails(hass: HomeAssistant):
    add_frigate(hass)
    mock_supernotify(hass)

    async def fail(call: ServiceCall) -> None:
        raise HomeAssistantError("down")

    hass.services.async_register("supernotify", "notify", fail)
    found = signals(hass)
    await notifier(hass).async_notify(decision(), Context())
    await async_notify_message(hass, "Plate", "", "high", "tag", entry_id=ENTRY_ID)
    assert found == []


async def test_set_by_a_camera_notified(hass: HomeAssistant):
    """An anpr2mqtt, image processing or ONVIF camera's, only when it's that camera's"""
    mock_supernotify(hass)
    found = signals(hass)
    await async_notify_message(hass, "Plate", "", "high", "tag", entry_id=ENTRY_ID)
    await async_notify_message(hass, "Frigate is down", "", "high", "health")
    assert len(found) == 1
