"""How a Frigate camera's reviews go through its analyzer: its image analysed before the first notification, its clip
analysed before it, or notified first and its clip analysed after. Before, the first notification waits for the
answer, at most the analysis wait, and is sent as it is if the analyzer is late or fails, its answer then an update"""

from __future__ import annotations

import time
from typing import Any

import pytest
from homeassistant.core import HomeAssistant

from custom_components.camera_autonotify.hub import processed_severities
from custom_components.camera_autonotify.tracker import Reason, ReviewTracker, Settings, Summary, Wait

from .conftest import FakeMQTT, add_frigate, mock_supernotify
from .test_discovery import set_up_discovery
from .test_llmvision import TOPIC, add_llmvision
from .test_settings import entry_titled
from .test_tracker import T0, message, review

SAID = Summary("Courier", "A courier.", 1, by="llmvision")


def tracker(flow: str, **settings: Any) -> ReviewTracker:
    given: dict[str, Any] = {"summaries": False, "descriptions": False, "vision_wait": 15} | settings
    return ReviewTracker(Settings(processed=frozenset({"alert"}), vision_flow=flow, **given), camera="courtyard")


def test_image_analysed_before_the_first_notification():
    found = tracker("image_first")
    held = found.on_message(message("new", review("courtyard")), T0)
    assert held == Wait(review("courtyard")["id"], T0 + 15, Reason.NEW)
    (looked_at,) = found.take_to_look_at()
    decision = found.on_processed(looked_at.id, SAID, now=T0 + 3)
    # the first notification is the analysis
    assert decision is not None
    assert decision.reason is Reason.SUMMARY
    assert decision.previous == 0
    assert decision.summary == SAID
    # and the timer, when it comes, sends nothing more
    assert found.on_timer(looked_at.id, T0 + 15) is None
    # its clip isn't analysed as well
    found.on_message(message("end", review("courtyard")), T0 + 30)
    assert found.take_to_process() == []


def test_image_with_nothing_happening_not_notified():
    found = tracker("image_first")
    found.on_message(message("new", review("courtyard")), T0)
    (looked_at,) = found.take_to_look_at()
    assert found.on_processed(looked_at.id, SAID, activity=False, now=T0 + 3) is None
    assert found.on_timer(looked_at.id, T0 + 15) is None
    assert found.on_message(message("update", review("courtyard")), T0 + 20) is None


@pytest.mark.parametrize("flow", ["image_first", "clip_first"])
def test_too_late_notified_as_it_is_then_updated(flow: str):
    found = tracker(flow)
    found.on_message(message("new", review("courtyard")), T0)
    first = found.on_timer(review("courtyard")["id"], T0 + 15)
    assert first is not None
    assert first.reason is Reason.NEW
    if flow == "clip_first":
        found.on_message(message("end", review("courtyard")), T0 + 30)
        assert len(found.take_to_process()) == 1
    update = found.on_processed(review("courtyard")["id"], SAID, now=T0 + 60)
    assert update is not None
    assert update.reason is Reason.SUMMARY
    assert update.previous == 1


@pytest.mark.parametrize("flow", ["image_first", "clip_first"])
def test_failure_notified_as_it_is_at_once(flow: str):
    found = tracker(flow)
    found.on_message(message("new", review("courtyard")), T0)
    decision = found.on_failed(review("courtyard")["id"], T0 + 2)
    assert decision is not None
    assert decision.reason is Reason.NEW
    assert found.on_timer(review("courtyard")["id"], T0 + 15) is None
    # only once
    assert found.on_failed(review("courtyard")["id"], T0 + 3) is None


def test_below_the_lowest_threat_level_notified_as_it_is():
    found = tracker("image_first", min_threat_level=2)
    found.on_message(message("new", review("courtyard")), T0)
    decision = found.on_processed(review("courtyard")["id"], SAID, now=T0 + 3)
    assert decision is not None
    assert decision.reason is Reason.NEW


def test_clip_analysed_once_the_review_ends_before_the_first_notification():
    found = tracker("clip_first", vision_wait=120)
    found.on_message(message("new", review("courtyard")), T0)
    assert found.take_to_look_at() == []
    assert found.take_to_process() == []
    # still held, the clip sent as soon as Frigate ends the review
    assert found.on_message(message("end", review("courtyard")), T0 + 40) is None
    (sent,) = found.take_to_process()
    decision = found.on_processed(sent.id, SAID, now=T0 + 50)
    assert decision is not None
    assert decision.reason is Reason.SUMMARY
    assert decision.previous == 0
    assert found.on_timer(sent.id, T0 + 120) is None


def test_clip_of_a_review_over_before_it_was_seen():
    found = tracker("clip_first")
    found.on_message(message("end", review("courtyard")), T0)
    (sent,) = found.take_to_process()
    decision = found.on_timer(sent.id, T0 + 15)
    assert decision is not None
    assert decision.reason is Reason.NEW


def test_clip_with_nothing_happening_not_notified():
    found = tracker("clip_first")
    found.on_message(message("new", review("courtyard")), T0)
    found.on_message(message("end", review("courtyard")), T0 + 40)
    (sent,) = found.take_to_process()
    assert found.on_processed(sent.id, SAID, activity=False, now=T0 + 45) is None
    assert found.on_timer(sent.id, T0 + 60) is None


def test_detections_not_held_where_only_alerts_are_analysed():
    found = tracker("image_first", severities=frozenset({"alert", "detection"}))
    decision = found.on_message(message("new", review("courtyard", severity="detection")), T0)
    assert decision is not None
    assert not isinstance(decision, Wait)
    assert found.take_to_look_at() == []


@pytest.mark.parametrize(
    ("genai", "options", "severities"),
    [
        ({}, {"vision_flow": "none"}, frozenset()),
        # chosen to be analysed first, automatic sends alerts, even where Frigate's GenAI summarises them
        (True, {"vision_flow": "image_first"}, frozenset({"alert"})),
        (True, {"vision_flow": "clip_first"}, frozenset({"alert"})),
        (True, {}, frozenset()),
    ],
)
async def test_which_reviews_are_analysed(
    hass: HomeAssistant, genai: bool, options: dict[str, Any], severities: frozenset[str]
):
    add_frigate(hass, genai=bool(genai))
    add_llmvision(hass)
    mock_supernotify(hass)
    await set_up_discovery(hass)
    entry = entry_titled(hass, "Courtyard")
    hass.config_entries.async_update_entry(entry, options=options)
    assert processed_severities(hass, entry) == severities


async def test_image_first_notified_once_with_the_analysis(hass: HomeAssistant, fake_mqtt: FakeMQTT):
    add_frigate(hass)
    actions = add_llmvision(hass)
    calls = mock_supernotify(hass)
    await set_up_discovery(hass)
    entry = entry_titled(hass, "Courtyard")
    hass.config_entries.async_update_entry(entry, options={"vision_flow": "image_first"})
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    fake_mqtt.publish(TOPIC, message("new", review("courtyard", start_time=time.time())))
    await hass.async_block_till_done(wait_background_tasks=True)
    (call,) = actions["image_analyzer"]
    assert call.data["image_entity"] == ["camera.courtyard"]
    # one notification, already what LLM Vision said
    (notified,) = calls
    assert notified.data["title"] == "Courier at the door"
    assert notified.data["priority"] == "high"


async def test_image_first_without_an_answer_notified_as_it_is(hass: HomeAssistant, fake_mqtt: FakeMQTT):
    add_frigate(hass)
    add_llmvision(hass, said={})
    calls = mock_supernotify(hass)
    await set_up_discovery(hass)
    entry = entry_titled(hass, "Courtyard")
    hass.config_entries.async_update_entry(entry, options={"vision_flow": "image_first"})
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    fake_mqtt.publish(TOPIC, message("new", review("courtyard", start_time=time.time())))
    await hass.async_block_till_done(wait_background_tasks=True)
    (notified,) = calls
    assert notified.data["title"] != "Courier at the door"


def test_image_answer_after_the_review_ended():
    found = tracker("image_first")
    found.on_message(message("new", review("courtyard")), T0)
    assert found.on_message(message("end", review("courtyard")), T0 + 5) is None
    decision = found.on_processed(review("courtyard")["id"], SAID, now=T0 + 8)
    assert decision is not None
    assert decision.reason is Reason.SUMMARY
    # done with, and nothing more for it
    assert review("courtyard")["id"] not in found.tracked or found.on_timer(review("courtyard")["id"], T0 + 15) is None
