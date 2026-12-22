"""How an ONVIF camera's and an anpr2mqtt camera's events go through their analyzer: not analysed, analysed before
notifying, or notified then analysed, each falling back to the event as it is, their image by an image analyzer, or
a clip of the stream by a video analyzer"""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryDisabler
from homeassistant.core import HomeAssistant

from custom_components.camera_autonotify.llmvision import Answer
from custom_components.camera_autonotify.tracker import Summary
from custom_components.camera_autonotify.vision import async_run_flow, flow

from .conftest import mock_supernotify
from .test_anpr_llmvision import fire
from .test_llmvision import SAID as SAID_DATA
from .test_llmvision import add_llmvision, analyzer_entry
from .test_onvif import LINE, LINE_UID, PERSON_UID, add_camera, change

SAID = Answer(Summary("Courier", "A courier.", 1, by="llmvision"), activity=True)
NOTHING = Answer(Summary("Nothing", "Nothing happens.", 0, by="llmvision"), activity=False)


async def run(
    chosen: str, answer: Answer | None, gate: bool = True, delay: float = 0, wait: float = 1, analysed: bool = True
) -> list[Answer | None]:
    sent: list[Answer | None] = []

    async def notify(found: Answer | None, update: bool) -> None:
        # an update only of one already sent
        assert update is bool(sent)
        sent.append(found)

    async def analyse() -> Answer | None:
        await asyncio.sleep(delay)
        return answer

    await async_run_flow(chosen, wait, notify, analyse if analysed else None, gate)
    return sent


@pytest.mark.parametrize(
    ("chosen", "answer", "gate", "expected"),
    [
        ("none", SAID, True, [None]),
        # notified as it is, then updated, unless nothing happened
        ("notify_first", SAID, True, [None, SAID]),
        ("notify_first", NOTHING, True, [None]),
        ("notify_first", None, True, [None]),
        # what the analyzer says, before notifying
        ("wait", SAID, True, [SAID]),
        # nothing happened: not notified where that gates it, as it is where the source already found something
        ("wait", NOTHING, True, []),
        ("wait", NOTHING, False, [None]),
        # failing, notified as it is
        ("wait", None, True, [None]),
        ("wait", None, False, [None]),
    ],
)
async def test_flow(chosen: str, answer: Answer | None, gate: bool, expected: list[Answer | None]):
    assert await run(chosen, answer, gate) == expected


async def test_too_slow_notified_as_it_is_then_updated():
    assert await run("wait", SAID, delay=0.05, wait=0.01) == [None, SAID]
    assert await run("wait", NOTHING, delay=0.05, wait=0.01) == [None]


async def test_nothing_to_analyse_notified_as_it_is():
    assert await run("wait", SAID, analysed=False) == [None]


def test_flow_as_chosen_or_the_source_default():
    assert flow({}, "wait") == ("wait", 15.0)
    assert flow({"vision_flow": "notify_first", "vision_wait": 30}, "wait") == ("notify_first", 30.0)
    # as 1.4.0-beta8 chose it, held for the image or the clip, now the analyzer's kind
    assert flow({"vision_flow": "image_first"}, "notify_first") == ("wait", 15.0)
    assert flow({"vision_flow": "clip_first"}, "notify_first") == ("wait", 15.0)
    assert flow({"vision_flow": "unknown"}, "notify_first") == ("notify_first", 15.0)


async def test_onvif_image_by_default(hass: HomeAssistant):
    actions = add_llmvision(hass)
    calls = mock_supernotify(hass)
    await add_camera(hass, [PERSON_UID], onvif_llmvision_events=[LINE_UID])
    await change(hass, LINE, "2026-12-21T10:00:00+00:00")
    (call,) = actions["image_analyzer"]
    assert call.data["image_entity"] == ["camera.yard_mainstream"]
    assert actions["stream_analyzer"] == []
    assert [c.data["title"] for c in calls] == ["Courier at the door"]


async def test_onvif_clip_of_the_stream(hass: HomeAssistant):
    actions = add_llmvision(hass)
    calls = mock_supernotify(hass)
    await add_camera(hass, [PERSON_UID], onvif_llmvision_events=[LINE_UID], vision_analyzer="video_analyzer")
    await change(hass, LINE, "2026-12-21T10:00:00+00:00")
    (call,) = actions["stream_analyzer"]
    assert call.data["image_entity"] == ["camera.yard_mainstream"]
    assert call.data["duration"] == 5
    assert actions["image_analyzer"] == []
    assert [c.data["title"] for c in calls] == ["Courier at the door"]


async def test_onvif_clip_length_chosen(hass: HomeAssistant):
    """As the video analyzer has it, and with no analyzer chosen, by the flow 1.4.0-beta8 chose"""
    actions = add_llmvision(hass)
    mock_supernotify(hass)
    await add_camera(hass, [PERSON_UID], onvif_llmvision_events=[LINE_UID], vision_flow="clip_first")
    hass.config_entries.async_update_entry(analyzer_entry(hass), options={"vision_clip_seconds": 12})
    await change(hass, LINE, "2026-12-21T10:00:00+00:00")
    (call,) = actions["stream_analyzer"]
    assert call.data["duration"] == 12


async def test_onvif_notified_then_analysed(hass: HomeAssistant):
    add_llmvision(hass)
    calls = mock_supernotify(hass)
    await add_camera(hass, [PERSON_UID], onvif_llmvision_events=[LINE_UID], vision_flow="notify_first")
    await change(hass, LINE, "2026-12-21T10:00:00+00:00")
    first, analysed = calls
    assert analysed.data["title"] == "Courier at the door"
    tag = "mobile_push_notification_tag"
    assert analysed.data["extra_data"][tag] == first.data["extra_data"][tag]


async def test_onvif_clip_after_notifying(hass: HomeAssistant):
    actions = add_llmvision(hass)
    calls = mock_supernotify(hass)
    await add_camera(
        hass,
        [PERSON_UID],
        onvif_llmvision_events=[LINE_UID],
        vision_analyzer="video_analyzer",
        vision_flow="notify_first",
    )
    await change(hass, LINE, "2026-12-21T10:00:00+00:00")
    assert len(actions["stream_analyzer"]) == 1
    first, analysed = calls
    assert first.data["title"] != analysed.data["title"] == "Courier at the door"


@pytest.mark.parametrize("options", [{"vision_flow": "none"}, {}])
async def test_onvif_not_analysed_or_failing_notified_as_it_is(hass: HomeAssistant, options: dict[str, Any]):
    """Where an analysis of an ONVIF event fails, it's notified as it is, rather than lost"""
    actions = add_llmvision(hass, said={})
    calls = mock_supernotify(hass)
    await add_camera(hass, [PERSON_UID], onvif_llmvision_events=[LINE_UID], **options)
    await change(hass, LINE, "2026-12-21T10:00:00+00:00")
    assert len(actions["image_analyzer"]) == (0 if options else 1)
    (notified,) = calls
    assert notified.data["title"] != "Courier at the door"


async def test_onvif_notified_as_it_is_without_llmvision(hass: HomeAssistant):
    calls = mock_supernotify(hass)
    await add_camera(hass, [PERSON_UID], onvif_llmvision_events=[LINE_UID])
    await change(hass, LINE, "2026-12-21T10:00:00+00:00")
    assert len(calls) == 1


async def test_onvif_analyzer_disabled_notified_as_it_is(hass: HomeAssistant):
    actions = add_llmvision(hass)
    calls = mock_supernotify(hass)
    await add_camera(hass, [PERSON_UID], onvif_llmvision_events=[LINE_UID], vision_analyzer="image_analyzer")
    await hass.config_entries.async_set_disabled_by(
        analyzer_entry(hass, "image_analyzer").entry_id, ConfigEntryDisabler.USER
    )
    await hass.async_block_till_done()
    await change(hass, LINE, "2026-12-21T10:00:00+00:00")
    assert actions["image_analyzer"] == []
    (notified,) = calls
    assert notified.data["title"] != "Courier at the door"


async def test_anpr2mqtt_event_analysed_before_notifying(hass: HomeAssistant, freezer: FrozenDateTimeFactory):
    actions = add_llmvision(hass)
    calls = mock_supernotify(hass)
    await fire(hass, freezer, vision_flow="wait")
    assert len(actions["image_analyzer"]) == 1
    (notified,) = calls
    assert notified.data["message"] == "A courier leaves a parcel."
    assert notified.data["priority"] == "high"


async def test_anpr2mqtt_event_notified_where_nothing_happened(hass: HomeAssistant, freezer: FrozenDateTimeFactory):
    """anpr2mqtt has already found something, so it's notified whatever the analyzer says"""

    add_llmvision(hass, said=SAID_DATA | {"activity": False})
    calls = mock_supernotify(hass)
    await fire(hass, freezer, vision_flow="wait")
    (notified,) = calls
    assert notified.data["message"] == ""


async def test_anpr2mqtt_event_clip_needs_a_linked_camera(hass: HomeAssistant, freezer: FrozenDateTimeFactory):
    """A clip is of the linked camera's stream, so with none, notified as it is"""
    actions = add_llmvision(hass)
    calls = mock_supernotify(hass)
    await fire(hass, freezer, vision_analyzer="video_analyzer", vision_flow="wait")
    assert actions["stream_analyzer"] == []
    assert len(calls) == 1
