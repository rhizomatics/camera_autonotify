"""LLM Vision as a vision analysis service: its image and video analyzers made once it's found, each with its provider
and model, a Frigate review sent once it ends and its answer notified as a summary, and an ONVIF event sent to it,
notified only when it says something happened"""

from __future__ import annotations

import json
import time
from typing import Any

import pytest
from homeassistant import config_entries
from homeassistant.config_entries import ConfigEntry, ConfigEntryState, ConfigFlowResult
from homeassistant.core import Context, HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import ServiceValidationError

from custom_components.camera_autonotify import llmvision
from custom_components.camera_autonotify.const import DOMAIN
from custom_components.camera_autonotify.discovery import async_discover
from custom_components.camera_autonotify.llmvision import SCHEMA, Processor, answer, async_process, busy, processor
from custom_components.camera_autonotify.tracker import Reason, ReviewTracker, Settings, Summary
from tests.ha_testing import MockConfigEntry, async_mock_service

from .conftest import FakeMQTT, add_frigate, mock_supernotify
from .test_discovery import set_up_discovery
from .test_onvif import LINE, LINE_UID, MOTION_UID, PERSON, PERSON_UID, add_camera, change, events_optional
from .test_settings import entry_titled, fields_of
from .test_tracker import T0, message, review

TOPIC = "frigate/reviews"
SAID = {
    "activity": True,
    "title": "Courier at the door",
    "description": "A courier leaves a parcel.",
    "threat_level": 1,
}


def schema_of(form: ConfigFlowResult) -> dict[Any, Any]:
    """A form's fields, its sections among them"""
    schema = form.get("data_schema")
    assert schema is not None
    return dict(schema.schema)


def add_llmvision(hass: HomeAssistant, said: dict[str, Any] | None = None) -> dict[str, list[ServiceCall]]:
    """LLM Vision set up with its settings entry and a Gemini provider, answering each action as given"""
    for title, data in (
        ("LLM Vision Settings", {"provider": "Settings"}),
        ("Google Gemini", {"provider": "Google", "default_model": "gemini-3.1-flash-lite"}),
    ):
        entry = MockConfigEntry(domain="llmvision", title=title, data=data, entry_id=f"llmvision_{data['provider']}")
        entry.add_to_hass(hass)
        entry.mock_state(hass, ConfigEntryState.LOADED)
    response: dict[str, Any] = {"structured_response": SAID if said is None else said, "key_frame": "/media/frame.jpg"}
    return {
        action: async_mock_service(
            hass, "llmvision", action, response=response, supports_response=SupportsResponse.ONLY
        )
        for action in ("image_analyzer", "video_analyzer", "stream_analyzer")
    }


def add_analyzers(hass: HomeAssistant) -> None:
    """LLM Vision's analyzers, as found once it's installed, for a test with no Global Settings"""
    for kind in ("image_analyzer", "video_analyzer"):
        MockConfigEntry(
            domain=DOMAIN, data={"type": kind, "analyzer_service": "llmvision"}, unique_id=f"llmvision:{kind}"
        ).add_to_hass(hass)


def analyzer_entry(hass: HomeAssistant, kind: str = "video_analyzer") -> ConfigEntry:
    """LLM Vision's image or video analyzer, as made once it's found"""
    return next(e for e in hass.config_entries.async_entries(DOMAIN) if e.data.get("type") == kind)


def analyzer_id(hass: HomeAssistant, kind: str = "video_analyzer") -> str:
    return analyzer_entry(hass, kind).entry_id


@pytest.mark.parametrize(
    ("response", "expected"),
    [
        ({"structured_response": SAID}, ("Courier at the door", "A courier leaves a parcel.", 1, True)),
        # as text, where a provider gives it so
        (
            {"response_text": json.dumps(SAID | {"activity": False})},
            ("Courier at the door", "A courier leaves a parcel.", 1, False),
        ),
        # out of range, kept within
        (
            {"structured_response": SAID | {"threat_level": 7}},
            ("Courier at the door", "A courier leaves a parcel.", 2, True),
        ),
        ({"response_text": "A courier, I think"}, None),
        ({"structured_response": {"activity": True, "title": "", "description": "", "threat_level": 0}}, None),
        ({"structured_response": SAID | {"threat_level": "high"}}, None),
        (None, None),
    ],
)
def test_answer(response: dict[str, Any] | None, expected: tuple[str, str, int, bool] | None):
    found = answer(response)
    if expected is None:
        assert found is None
        return
    assert found is not None
    assert (found.summary.title, found.summary.short_summary, found.summary.threat_level, found.activity) == expected
    assert found.summary.by == "llmvision"


async def test_processor_found(hass: HomeAssistant):
    assert processor(hass, {}) is None
    add_llmvision(hass)
    # its settings entry is no provider
    assert processor(hass, {}) == Processor("llmvision_Google")
    assert processor(hass, {"llmvision_model": "gemini-pro"}) == Processor("llmvision_Google", "gemini-pro")
    assert processor(hass, {"llmvision_provider": "gone"}) == Processor("llmvision_Google")
    assert processor(hass, {"llmvision_frames": 8, "llmvision_width": 2560.0}) == Processor(
        "llmvision_Google", None, 8, 2560
    )


def test_tracker_sends_ended_alerts_and_takes_the_answer():
    tracker = ReviewTracker(
        Settings(processed=frozenset({"alert"}), summaries=False, descriptions=False), camera="courtyard"
    )
    tracker.on_message(message("new", review("courtyard")), T0)
    assert tracker.take_to_process() == []
    tracker.on_message(message("end", review("courtyard")), T0 + 30)
    sent = tracker.take_to_process()
    assert [r.id for r in sent] == [review("courtyard")["id"]]
    # once only
    assert tracker.take_to_process() == []
    decision = tracker.on_processed(sent[0].id, Summary("Courier", "A courier.", 1, by="llmvision"))
    assert decision is not None
    assert decision.reason is Reason.SUMMARY
    assert decision.summary == Summary("Courier", "A courier.", 1, by="llmvision")
    assert tracker.on_processed("unknown", Summary("x", "y", 0)) is None


def test_tracker_below_threat_level_and_unsent_severities():
    tracker = ReviewTracker(Settings(processed=frozenset({"alert"}), min_threat_level=1), camera="courtyard")
    tracker.on_message(message("new", review("courtyard")), T0)
    tracker.on_message(message("end", review("courtyard")), T0 + 30)
    (sent,) = tracker.take_to_process()
    assert tracker.on_processed(sent.id, Summary("Fine", "Nothing.", 0)) is None
    detections = ReviewTracker(Settings(processed=frozenset({"alert"})), camera="courtyard")
    detections.on_message(message("new", review("courtyard", severity="detection")), T0)
    detections.on_message(message("end", review("courtyard", severity="detection")), T0 + 30)
    assert detections.take_to_process() == []


@pytest.mark.parametrize(
    ("genai", "options", "sent"),
    [
        # automatic: alerts, with no Frigate GenAI
        (False, {}, True),
        # automatic: nothing, Frigate's GenAI summarising them already
        (True, {}, False),
        (True, {"llmvision_send": "alerts"}, True),
        (False, {"llmvision_send": "none"}, False),
        # automatic: alerts, Frigate's summaries being made but not used
        (True, {"summaries": False}, True),
        # LLM Vision chosen as the vision analysis service, or one since removed, not swapped for another
        (False, {"vision_analyzer": "llmvision"}, True),
        (False, {"vision_analyzer": "gone"}, False),
    ],
)
async def test_frigate_review_described(
    hass: HomeAssistant, fake_mqtt: FakeMQTT, genai: bool, options: dict[str, Any], sent: bool
):
    add_frigate(hass, genai=genai)
    actions = add_llmvision(hass)
    calls = mock_supernotify(hass)
    await set_up_discovery(hass)
    entry = entry_titled(hass, "Courtyard")
    if options:
        hass.config_entries.async_update_entry(entry, options=options)
        await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
    # just ended, so not late
    now = review("courtyard", start_time=time.time() - 30)
    fake_mqtt.publish(TOPIC, message("new", now))
    fake_mqtt.publish(TOPIC, message("end", now))
    await hass.async_block_till_done(wait_background_tasks=True)
    if not sent:
        assert actions["video_analyzer"] == []
        assert len(calls) == 1
        return
    (call,) = actions["video_analyzer"]
    assert call.data["provider"] == "llmvision_Google"
    assert call.data["event_id"] == "\n".join(review("courtyard")["data"]["detections"])
    assert json.loads(call.data["structure"]) == SCHEMA
    assert call.data["store_in_timeline"] is True
    assert (call.data["max_frames"], call.data["target_width"]) == (3, 1280)
    # the first notification, then updated with what LLM Vision said, on the same tag, its priority by threat level
    assert len(calls) == 2
    assert calls[1].data["title"] == "Courier at the door"
    assert calls[1].data["message"] == "A courier leaves a parcel."
    assert calls[1].data["priority"] == "high"
    tag = "mobile_push_notification_tag"
    assert calls[1].data["extra_data"][tag] == calls[0].data["extra_data"][tag]


async def test_analyzer_disabled(hass: HomeAssistant, fake_mqtt: FakeMQTT):
    add_frigate(hass)
    actions = add_llmvision(hass)
    mock_supernotify(hass)
    await set_up_discovery(hass)
    await hass.config_entries.async_set_disabled_by(analyzer_id(hass), config_entries.ConfigEntryDisabler.USER)
    await hass.async_block_till_done()
    fake_mqtt.publish(TOPIC, message("new", review("courtyard")))
    fake_mqtt.publish(TOPIC, message("end", review("courtyard")))
    await hass.async_block_till_done(wait_background_tasks=True)
    assert actions["video_analyzer"] == []


async def test_analyzer_made_after_the_camera(hass: HomeAssistant, fake_mqtt: FakeMQTT):
    """Used at once by a camera already set up, as when LLM Vision's analyzers are first made, with no restart, and
    no longer once deleted"""
    add_frigate(hass)
    calls = mock_supernotify(hass)
    await set_up_discovery(hass)
    actions = add_llmvision(hass)
    async_discover(hass)
    await hass.async_block_till_done()
    fake_mqtt.publish(TOPIC, message("new", review("courtyard")))
    fake_mqtt.publish(TOPIC, message("end", review("courtyard")))
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(actions["video_analyzer"]) == 1
    assert len(calls) == 2

    await hass.config_entries.async_remove(analyzer_id(hass))
    await hass.async_block_till_done()
    watcher = entry_titled(hass, "Courtyard").runtime_data
    assert watcher.tracker.settings.processed == frozenset()


async def test_no_answer_leaves_the_notification(hass: HomeAssistant, fake_mqtt: FakeMQTT):
    add_frigate(hass)
    add_llmvision(hass, said={})
    calls = mock_supernotify(hass)
    await set_up_discovery(hass)
    fake_mqtt.publish(TOPIC, message("new", review("courtyard")))
    fake_mqtt.publish(TOPIC, message("end", review("courtyard")))
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(calls) == 1


async def test_settings_offered_only_with_llmvision(hass: HomeAssistant):
    add_frigate(hass)
    mock_supernotify(hass)
    await set_up_discovery(hass)
    camera = entry_titled(hass, "Courtyard")
    form = await hass.config_entries.options.async_init(camera.entry_id)
    assert "vision.llmvision_send" not in fields_of(dict(form))
    settings = next(e for e in hass.config_entries.async_entries(DOMAIN) if e.data.get("type") == "discovery")
    form = await hass.config_entries.options.async_init(settings.entry_id)
    assert not any(name.startswith("advanced_llmvision.") for name in fields_of(dict(form)))
    add_llmvision(hass)
    async_discover(hass)
    await hass.async_block_till_done()
    form = await hass.config_entries.options.async_init(camera.entry_id)
    assert "vision.llmvision_send" in fields_of(dict(form))
    form = await hass.config_entries.options.async_init(settings.entry_id)
    # only whether its analyzers are made, their own settings being in their entries
    assert [name for name in fields_of(dict(form)) if "llmvision" in name] == ["advanced_llmvision.llmvision_discover"]


async def test_analyzer_settings(hass: HomeAssistant):
    add_llmvision(hass)
    await set_up_discovery(hass)
    for kind, expected in (
        ("image_analyzer", ["llmvision_provider", "llmvision_model", "llmvision_width"]),
        (
            "video_analyzer",
            ["llmvision_provider", "llmvision_model", "llmvision_width", "llmvision_frames", "vision_clip_seconds"],
        ),
    ):
        entry = analyzer_entry(hass, kind)
        form = await hass.config_entries.options.async_init(entry.entry_id)
        assert form["step_id"] == kind
        shown = fields_of(dict(form))
        assert list(shown) == expected
        assert shown["llmvision_provider"].config["options"] == [
            {"value": "llmvision_Google", "label": "Google Gemini"}
        ]
        given = {"llmvision_model": "gemini-pro", "llmvision_width": 1280}
        if kind == "video_analyzer":
            given |= {"llmvision_frames": 8, "vision_clip_seconds": 5}
        result = await hass.config_entries.options.async_configure(form["flow_id"], given)
        # those left as they come not kept
        assert result["data"] == {"llmvision_model": "gemini-pro"} | (
            {"llmvision_frames": 8} if kind == "video_analyzer" else {}
        )


async def test_onvif_event_sent_and_notified_on_activity(hass: HomeAssistant):
    actions = add_llmvision(hass)
    calls = mock_supernotify(hass)
    entry = await add_camera(hass, [PERSON_UID], onvif_llmvision_events=[LINE_UID])
    await change(hass, LINE, "2026-12-21T10:00:00+00:00")
    (call,) = actions["image_analyzer"]
    assert call.data["image_entity"] == ["camera.yard_mainstream"]
    assert [c.data["title"] for c in calls] == ["Courier at the door"]
    assert calls[0].data["message"] == "A courier leaves a parcel."
    assert calls[0].data["priority"] == "high"
    # notified as before
    await change(hass, PERSON, "on")
    assert len(calls) == 2
    assert entry.state is ConfigEntryState.LOADED


async def test_onvif_nothing_happened(hass: HomeAssistant):
    actions = add_llmvision(hass, said=SAID | {"activity": False})
    calls = mock_supernotify(hass)
    await add_camera(hass, [PERSON_UID], onvif_llmvision_events=[LINE_UID])
    await change(hass, LINE, "2026-12-21T10:00:00+00:00")
    assert len(actions["image_analyzer"]) == 1
    assert calls == []


async def test_onvif_settings(hass: HomeAssistant):
    add_llmvision(hass)
    mock_supernotify(hass)
    entry = await add_camera(hass, [PERSON_UID])
    form = await hass.config_entries.options.async_init(entry.entry_id)
    assert events_optional(dict(form))
    # in a section of its own, collapsed until wanted
    assert schema_of(form)["vision"].options == {"collapsed": True}
    sent = fields_of(dict(form))["vision.onvif_llmvision_events"].config["options"]
    # all but the relay, which is disabled anyway, and the digital input kinds
    assert MOTION_UID in [option["value"] for option in sent]
    given: dict[str, Any] = {"notify": {}}
    form = await hass.config_entries.options.async_configure(
        form["flow_id"], given | {"onvif_events": [PERSON_UID], "vision": {"onvif_llmvision_events": [PERSON_UID]}}
    )
    # at the top of the form, as the section may be collapsed
    assert form["errors"] == {"base": "event_notified_and_sent"}
    # only sent to LLM Vision, none notified by themselves
    result = await hass.config_entries.options.async_configure(
        form["flow_id"], given | {"vision": {"onvif_llmvision_events": [LINE_UID]}}
    )
    assert result["data"] == {"onvif_llmvision_events": [LINE_UID]}


@pytest.mark.parametrize(
    ("said", "expected"),
    [
        # Gemini's 503 and 429, as LLM Vision passes them on, with no status
        ("This model is currently experiencing high demand. Spikes in demand are usually temporary.", True),
        ("Resource has been exhausted (e.g. check quota).", True),
        ("overloaded_error: Overloaded", True),
        ("Rate limit reached for gpt-4o", True),
        ("API key not valid. Please pass a valid API key.", False),
        ("invalid_response", False),
    ],
)
def test_busy(said: str, expected: bool):
    assert busy(ServiceValidationError(said)) is expected


def failing_then(hass: HomeAssistant, *errors: str) -> list[ServiceCall]:
    """LLM Vision's image analyzer failing with each error given, in turn, then answering"""
    calls: list[ServiceCall] = []
    pending = list(errors)

    async def analyze(call: ServiceCall) -> ServiceResponse:
        calls.append(call)
        if pending:
            raise ServiceValidationError(pending.pop(0))
        # as JSON, as an action's response is
        response: ServiceResponse = {"structured_response": json.loads(json.dumps(SAID))}
        return response

    hass.services.async_register("llmvision", "image_analyzer", analyze, supports_response=SupportsResponse.ONLY)
    return calls


@pytest.mark.parametrize(
    ("errors", "tries", "answered"),
    [
        # busy, then answered when tried again
        (["This model is currently experiencing high demand."], 2, True),
        # busy twice: tried once more only
        (["Resource has been exhausted.", "Resource has been exhausted."], 2, False),
        # failed for good, not tried again
        (["API key not valid."], 1, False),
    ],
)
async def test_tried_again_once_when_busy(
    hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch, errors: list[str], tries: int, answered: bool
):
    monkeypatch.setattr(llmvision, "RETRY_DELAY", 0)
    calls = failing_then(hass, *errors)
    found = await async_process(
        hass, Processor("llmvision_Google"), "image_analyzer", "Look", Context(), image_entity=["camera.x"]
    )
    assert len(calls) == tries
    assert (found is not None) is answered


async def test_frames_and_width_chosen(hass: HomeAssistant, fake_mqtt: FakeMQTT):
    """More frames, and wider, as chosen for the video analyzer, for a review's clips"""
    add_frigate(hass)
    actions = add_llmvision(hass)
    mock_supernotify(hass)
    await set_up_discovery(hass)
    hass.config_entries.async_update_entry(
        analyzer_entry(hass), options={"llmvision_frames": 8, "llmvision_width": 2560}
    )
    now = review("courtyard", start_time=time.time() - 30)
    fake_mqtt.publish(TOPIC, message("new", now))
    fake_mqtt.publish(TOPIC, message("end", now))
    await hass.async_block_till_done(wait_background_tasks=True)
    (call,) = actions["video_analyzer"]
    assert (call.data["max_frames"], call.data["target_width"]) == (8, 2560)


async def test_width_chosen_for_a_snapshot(hass: HomeAssistant):
    actions = add_llmvision(hass)
    mock_supernotify(hass)
    await add_camera(hass, [PERSON_UID], onvif_llmvision_events=[LINE_UID])
    hass.config_entries.async_update_entry(analyzer_entry(hass, "image_analyzer"), options={"llmvision_width": 2560})
    await change(hass, LINE, "2026-12-21T10:00:00+00:00")
    (snapshot,) = actions["image_analyzer"]
    assert snapshot.data["target_width"] == 2560
    assert "max_frames" not in snapshot.data
