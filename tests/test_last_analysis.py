"""The Last analysis sensor of each camera's entry sent to an analyzer: when it last looked, and how that went, and
every call to an analyzer in a context tied to the notifications of what it's an analysis of"""

from __future__ import annotations

import time
from datetime import UTC, datetime
from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_UNKNOWN, Platform
from homeassistant.core import HomeAssistant, ServiceCall, State
from homeassistant.helpers import entity_registry as er

from custom_components.camera_autonotify.const import DOMAIN
from custom_components.camera_autonotify.discovery import async_discover
from tests.ha_testing import mock_restore_cache_with_extra_data

from .conftest import FakeMQTT, add_frigate, mock_supernotify
from .test_anpr_events import event_entries
from .test_anpr_llmvision import described_plate, fire, plate_entry
from .test_discovery import set_up_discovery
from .test_llmvision import SAID, TOPIC, add_llmvision, analyzer_id
from .test_onvif import LINE, LINE_UID, PERSON_UID, add_camera, change
from .test_sensor import cause, recorded, sensor_id, signals
from .test_settings import entry_titled
from .test_tracker import message, review

WHEN = "2026-12-20T10:00:00+00:00"


def analysis_id(hass: HomeAssistant, entry: ConfigEntry) -> str | None:
    return er.async_get(hass).async_get_entity_id(Platform.SENSOR, DOMAIN, f"{entry.entry_id}_last_analysis")


def analysis_state(hass: HomeAssistant, entry: ConfigEntry) -> State:
    entity_id = analysis_id(hass, entry)
    assert entity_id is not None
    state = hass.states.get(entity_id)
    assert state is not None
    return state


def last_notified(hass: HomeAssistant, entry: ConfigEntry) -> State:
    state = hass.states.get(sensor_id(hass, entry.entry_id))
    assert state is not None
    return state


async def ended_review(hass: HomeAssistant, fake_mqtt: FakeMQTT) -> None:
    now = review("courtyard", start_time=time.time() - 30)
    fake_mqtt.publish(TOPIC, message("new", now))
    fake_mqtt.publish(TOPIC, message("end", now))
    await hass.async_block_till_done(wait_background_tasks=True)


@pytest.mark.parametrize(
    ("said", "result", "title", "threat_level", "notified"),
    [
        (SAID, "described", "Courier at the door", "suspicious", 2),
        # neither of which any notification says
        (SAID | {"activity": False, "threat_level": 0}, "nothing_happened", "Courier at the door", "normal", None),
        ({}, "failed", None, None, 1),
    ],
)
async def test_frigate_review(
    hass: HomeAssistant,
    fake_mqtt: FakeMQTT,
    said: dict[str, Any],
    result: str,
    title: str | None,
    threat_level: str | None,
    notified: int | None,
):
    add_frigate(hass)
    actions = add_llmvision(hass, said=said)
    calls = mock_supernotify(hass)
    await set_up_discovery(hass)
    entry = entry_titled(hass, "Courtyard")
    state = analysis_state(hass, entry)
    assert (state.name, state.state) == ("Courtyard Last analysis", STATE_UNKNOWN)
    rows = recorded(hass, state.entity_id)
    await ended_review(hass, fake_mqtt)
    state = analysis_state(hass, entry)
    assert datetime.fromisoformat(state.state).tzinfo is not None
    assert state.attributes["result"] == result
    assert state.attributes["analyzer"] == "LLM Vision Video Analysis"
    assert state.attributes["title"] == title
    assert state.attributes["threat_level"] == threat_level
    assert state.attributes["seconds"] >= 0
    if notified is not None:
        assert len(calls) == notified
    assert cause(hass, rows, state.entity_id) == ("llmvision", "video_analyzer")
    # the analyzer's call is the cause, itself tied to the review's first notification
    (call,) = actions["video_analyzer"]
    assert state.context.id == call.context.id
    assert call.context.parent_id == calls[0].context.id


async def test_frigate_review_held_for_its_analysis(hass: HomeAssistant, fake_mqtt: FakeMQTT):
    """The analysis comes first, so the notification is tied to it"""
    add_frigate(hass)
    actions = add_llmvision(hass)
    calls = mock_supernotify(hass)
    await set_up_discovery(hass)
    entry = entry_titled(hass, "Courtyard")
    hass.config_entries.async_update_entry(
        entry, options={"vision_flow": "wait", "vision_analyzer": analyzer_id(hass, "image_analyzer")}
    )
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    fake_mqtt.publish(TOPIC, message("new", review("courtyard", start_time=time.time())))
    await hass.async_block_till_done(wait_background_tasks=True)
    (call,) = actions["image_analyzer"]
    assert calls[0].context.parent_id == call.context.id
    assert analysis_state(hass, entry).context.id == call.context.id


async def test_added_with_the_analyzer_and_gone_without_it(hass: HomeAssistant, fake_mqtt: FakeMQTT):
    """LLM Vision found only after the camera is set up, then its analyzer deleted"""
    add_frigate(hass)
    mock_supernotify(hass)
    await set_up_discovery(hass)
    entry = entry_titled(hass, "Courtyard")
    assert analysis_id(hass, entry) is None
    add_llmvision(hass)
    async_discover(hass)
    await hass.async_block_till_done()
    await ended_review(hass, fake_mqtt)
    assert analysis_state(hass, entry).attributes["result"] == "described"

    await hass.config_entries.async_remove(analyzer_id(hass))
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert analysis_id(hass, entry) is None


async def test_kept_through_a_restart(hass: HomeAssistant):
    said = {"result": "failed", "analyzer": "LLM Vision Video Analysis", "title": None, "seconds": 3.2}
    native = {"__type": str(datetime), "isoformat": WHEN}
    mock_restore_cache_with_extra_data(
        hass,
        (
            (
                State("sensor.courtyard_last_analysis", WHEN, said | {"device_class": "timestamp"}),
                {"native_value": native, "native_unit_of_measurement": None},
            ),
        ),
    )
    add_frigate(hass)
    add_llmvision(hass)
    # the analyzers there before the cameras, as they are after a restart
    await set_up_discovery(hass)
    state = analysis_state(hass, entry_titled(hass, "Courtyard"))
    assert datetime.fromisoformat(state.state) == datetime(2026, 12, 20, 10, tzinfo=UTC)
    assert {key: state.attributes[key] for key in said} == said


def tied(analysed: ServiceCall, calls: list[ServiceCall]) -> bool:
    """Whether the analysis, and any update, is a child of the first notification"""
    first = calls[0].context.id
    return all(call.context.parent_id == first for call in [analysed, *calls[1:]])


@pytest.mark.parametrize("how", ["wait", "notify_first"])
async def test_onvif_event(hass: HomeAssistant, how: str):
    actions = add_llmvision(hass)
    calls = mock_supernotify(hass)
    entry = await add_camera(hass, [PERSON_UID], onvif_llmvision_events=[LINE_UID], vision_flow=how)
    assert analysis_state(hass, entry).state == STATE_UNKNOWN
    await change(hass, LINE, "2026-12-21T10:00:00+00:00")
    (call,) = actions["image_analyzer"]
    assert tied(call, calls)
    assert analysis_state(hass, entry).context.id == call.context.id
    # by the first notification, not by its update
    assert last_notified(hass, entry).context.id == calls[0].context.id


async def test_onvif_not_analysed(hass: HomeAssistant):
    add_llmvision(hass)
    mock_supernotify(hass)
    entry = await add_camera(hass, [PERSON_UID])
    assert analysis_id(hass, entry) is None


@pytest.mark.parametrize("how", ["wait", "notify_first"])
async def test_anpr2mqtt_event(hass: HomeAssistant, freezer: FrozenDateTimeFactory, how: str):
    """Last notification set too where the first notification waited for the analysis"""
    actions = add_llmvision(hass)
    calls = mock_supernotify(hass)
    await fire(hass, freezer, vision_flow=how)
    entry = event_entries(hass)[0]
    (call,) = actions["image_analyzer"]
    assert tied(call, calls)
    # made as its event is chosen, with no reload
    assert analysis_state(hass, entry).context.id == call.context.id
    assert last_notified(hass, entry).context.id == calls[0].context.id
    # the camera's plates not being sent
    assert analysis_id(hass, plate_entry(hass)) is None


@pytest.mark.parametrize("how", ["wait", "notify_first"])
async def test_anpr2mqtt_plate_notified_once(hass: HomeAssistant, how: str):
    found = signals(hass, "plate_entry")
    calls = await described_plate(hass, SAID, entry_id="plate_entry", vision_flow=how)
    assert len(calls) == (1 if how == "wait" else 2)
    assert len(found) == 1
