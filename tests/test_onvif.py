"""ONVIF cameras: discovered with no events chosen, or added by hand, which events are notified, what's said, going offline, and the
settings"""

from __future__ import annotations

from datetime import timedelta
from types import SimpleNamespace
from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import SOURCE_USER, ConfigEntry, ConfigEntryState
from homeassistant.const import CONF_TYPE
from homeassistant.core import HomeAssistant, ServiceCall, State
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.util import dt as dt_util

from custom_components.camera_autonotify import onvif
from custom_components.camera_autonotify.compat import vol
from custom_components.camera_autonotify.const import DOMAIN, TYPE_ONVIF
from custom_components.camera_autonotify.discovery import async_discover
from custom_components.camera_autonotify.onvif import is_new, kind_of
from custom_components.camera_autonotify.texts import ONVIF_EVENTS
from tests.ha_testing import MockConfigEntry, MockModule, async_fire_time_changed, mock_integration

from .conftest import english, mock_supernotify
from .test_discovery import by_entry, set_up_discovery
from .test_health import loaded_frigate
from .test_notifier import loaded_supernotify
from .test_settings import fields_of

MAC = "aa:bb:cc:dd:ee:ff"
MOTION_UID = f"{MAC}_tns1:RuleEngine/CellMotionDetector/Motion_00000_00000_00000"
ALARM_UID = f"{MAC}_tns1:VideoSource/MotionAlarm_00000"
PERSON_UID = f"{MAC}_tns1:RuleEngine/MyRuleDetector/PeopleDetect_00000"
LINE_UID = f"{MAC}_tns1:RuleEngine/LineDetector/Crossed_00000_00000_Gate"
OTHER_UID = f"{MAC}_tns1:RuleEngine/Something/New_00000"
MOTION = "binary_sensor.yard_cell_motion_detection"
ALARM = "binary_sensor.yard_motion_alarm"
PERSON = "binary_sensor.yard_person_detection"
LINE = "event.yard_line_detector_crossed"
OTHER = "binary_sensor.yard_something_new"
CAMERA = "camera.yard_mainstream"
EVENTS = {
    MOTION: (MOTION_UID, "Yard Cell Motion Detection"),
    ALARM: (ALARM_UID, "Yard Motion Alarm"),
    PERSON: (PERSON_UID, "Yard Person Detection"),
    LINE: (LINE_UID, "Yard Line Detector Crossed"),
    OTHER: (OTHER_UID, "Yard Something New"),
}


def add_onvif(hass: HomeAssistant, name: str = "Yard", mac: str = MAC, events: bool = True) -> MockConfigEntry:
    """An ONVIF camera as Home Assistant's ONVIF integration has it: its streams, its events, off, and a sensor"""
    # not the real one, whose library isn't installed
    mock_integration(hass, MockModule("onvif"))
    entry = MockConfigEntry(domain="onvif", title=f"{name} - {mac}", unique_id=mac)
    entry.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={("onvif", mac)}, name=name, manufacturer="Acme"
    )
    registry = er.async_get(hass)

    def add(entity_id: str, unique_id: str, original: str, disabled: er.RegistryEntryDisabler | None = None) -> None:
        domain, object_id = entity_id.split(".")
        registry.async_get_or_create(
            domain,
            "onvif",
            unique_id,
            device_id=device.id,
            config_entry=entry,
            suggested_object_id=object_id,
            original_name=original,
            disabled_by=disabled,
        )

    if events:
        add("camera.yard_substream", f"{mac}#1", "Yard SubStream", er.RegistryEntryDisabler.INTEGRATION)
        add(CAMERA, f"{mac}#0", "Yard MainStream")
        add("sensor.yard_processor", f"{mac}_tns1:Monitoring/ProcessorUsage", "Yard Processor Usage")
        add("binary_sensor.yard_off", f"{mac}_tns1:Device/Trigger/Relay_0", "Off", er.RegistryEntryDisabler.USER)
        for entity_id, (unique_id, original) in EVENTS.items():
            add(entity_id, unique_id, original)
            hass.states.async_set(entity_id, "unknown" if entity_id == LINE else "off")
    return entry


def onvif_entries(hass: HomeAssistant) -> list[ConfigEntry]:
    return [e for e in hass.config_entries.async_entries(DOMAIN) if e.data.get(CONF_TYPE) == TYPE_ONVIF]


async def start(hass: HomeAssistant) -> dict[str, Any]:
    return dict(await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER}))


async def submit(hass: HomeAssistant, form: dict[str, Any], given: dict[str, Any]) -> dict[str, Any]:
    return dict(await hass.config_entries.flow.async_configure(form["flow_id"], given))


async def add_camera(hass: HomeAssistant, events: list[str], name: str = "Yard", **options: Any) -> ConfigEntry:
    """Added as a user does, with any more options set after"""
    source = add_onvif(hass, name)
    await set_up_discovery(hass)
    form = await start(hass)
    form = await submit(hass, form, {"camera": f"onvif:{source.entry_id}"})
    await submit(hass, form, {"onvif_events": events})
    await hass.async_block_till_done()
    entry = onvif_entries(hass)[0]
    options = by_entry(hass, options)
    if options:
        hass.config_entries.async_update_entry(entry, options=dict(entry.options) | options)
        await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
    return entry


async def change(hass: HomeAssistant, entity_id: str, *states: str) -> None:
    for state in states:
        hass.states.async_set(entity_id, state)
        await hass.async_block_till_done(wait_background_tasks=True)


def suggested(form: dict[str, Any]) -> dict[str, Any]:
    return {str(key): (key.description or {}).get("suggested_value") for key in form["data_schema"].schema}


def events_optional(form: dict[str, Any]) -> bool:
    """Whether the events are optional to the form, which would otherwise choose the first, such as motion"""
    return any(str(key) == "onvif_events" and isinstance(key, vol.Optional) for key in form["data_schema"].schema)


def titles(calls: list[ServiceCall]) -> list[str]:
    return [call.data["title"] for call in calls]


@pytest.mark.parametrize(
    ("topic", "kind"),
    [
        ("RuleEngine/CellMotionDetector/Motion_0_0_0", "motion"),
        ("VideoSource/MotionAlarm_0", "motion"),
        ("RuleEngine/FieldDetector/ObjectsInside_0_0_0", "motion"),
        ("RuleEngine/MotionRegionDetector/Motion_0_0_0", "motion"),
        ("UserAlarm/IVA/HumanShapeDetect_0", "person"),
        ("AudioAnalytics/Audio/DetectedSound_0_0_0", "sound"),
        ("Device/Trigger/DigitalInput_0", "digital_input"),
        ("Device/Trigger/Relay_0", "relay"),
        ("VideoSource/ImageTooBlurry/AnalyticsService_0", "too_blurry"),
        ("VideoSource/ImageTooDark/ImagingService_0", "too_dark"),
        ("VideoSource/ImageTooBright/RecordingService_0", "too_bright"),
        ("VideoSource/GlobalSceneChange/ImagingService_0", "scene_change"),
        ("RuleEngine/TamperDetector/Tamper_0_0_0", "tamper"),
        ("Device/HardwareFailure/StorageFailure_0", "storage_failure"),
        ("RecordingConfig/JobState_0", "recording"),
        ("RuleEngine/LineDetector/Crossed_0_0_0", "line_crossed"),
        # some makers' own, several kinds sharing a topic
        ("RuleEngine/TPSmartEventDetector/TPSmartEvent_0_0_0_IsPet", "pet"),
        ("RuleEngine/CellMotionDetector/People_0_0_0_IsPeople", "person"),
        ("Device/Trigger/MotionDetector_CAR_DETECTION_ALARM", "vehicle"),
        ("RuleEngine/ObjectDetection/Object_0_rule_Human", "person"),
        ("RuleEngine/MyRuleDetector/Visitor_0", "visitor"),
        # a rule's own name doesn't say what it is
        ("RuleEngine/CellMotionDetector/Motion_0_0_Vehicle", "motion"),
        ("RuleEngine/Something/New_0", None),
    ],
)
def test_kind_of_event(topic: str, kind: str | None):
    assert kind_of(f"{MAC}_tns1:{topic}") == kind


def test_every_kind_has_its_text():
    kinds = {*onvif.KINDS_BY_END.values(), *onvif.KINDS_BY_OBJECT.values(), *onvif.KINDS_BY_TOPIC.values()}
    assert kinds == set(ONVIF_EVENTS)


@pytest.mark.parametrize(
    ("entity_id", "old", "new", "expected"),
    [
        (MOTION, "off", "on", True),
        (MOTION, "on", "off", False),
        (MOTION, "unavailable", "on", False),
        (MOTION, "unknown", "on", False),
        (MOTION, None, "on", False),
        (MOTION, "on", None, False),
        (LINE, "unknown", "2026-12-20T12:00:00", True),
        (LINE, "2026-12-20T12:00:00", "2026-12-20T12:01:00", True),
        (LINE, "2026-12-20T12:00:00", "2026-12-20T12:00:00", False),
        (LINE, "unavailable", "2026-12-20T12:00:00", False),
        (LINE, "2026-12-20T12:00:00", "unavailable", False),
    ],
)
def test_what_is_a_new_event(entity_id: str, old: str | None, new: str | None, expected: bool):
    before, after = (State(entity_id, value) if value else None for value in (old, new))
    assert is_new(before, after) is expected


def offered(hass: HomeAssistant) -> list[str]:
    """The steps of what's waiting as discovered"""
    return [flow["step_id"] for flow in hass.config_entries.flow.async_progress_by_handler(DOMAIN)]


async def test_discovered_with_no_events_chosen(hass: HomeAssistant):
    """Offered, never set up by itself, and nothing notified without choosing it"""
    source = add_onvif(hass)
    await set_up_discovery(hass)
    assert onvif_entries(hass) == []
    flow = hass.config_entries.flow.async_progress_by_handler(DOMAIN)[0]
    assert flow["context"]["title_placeholders"] == {"name": "Yard - ONVIF"}
    form: dict[str, Any] = {**await hass.config_entries.flow.async_configure(flow["flow_id"])}
    assert form["step_id"] == "onvif_events"
    key = next(iter(form["data_schema"].schema))
    assert key.default is vol.UNDEFINED
    assert not key.description
    form = await submit(hass, form, {"onvif_events": []})
    assert form["errors"] == {"onvif_events": "no_events_chosen"}
    await submit(hass, form, {"onvif_events": [PERSON_UID]})
    await hass.async_block_till_done()
    assert [entry.unique_id for entry in onvif_entries(hass)] == [f"onvif:{source.entry_id}"]
    # and not offered again
    async_discover(hass)
    await hass.async_block_till_done()
    assert offered(hass) == []


async def test_discovered_once_it_has_an_event(hass: HomeAssistant):
    add_onvif(hass, events=False)
    await set_up_discovery(hass)
    assert offered(hass) == []
    source = hass.config_entries.async_entries("onvif")[0]
    er.async_get(hass).async_get_or_create("binary_sensor", "onvif", PERSON_UID, config_entry=source)
    await hass.async_block_till_done()
    assert offered(hass) == ["onvif_events"]


async def test_not_discovered_when_off(hass: HomeAssistant):
    """Switched off in Global Settings, but still to be added by hand"""
    add_onvif(hass)
    await set_up_discovery(hass, onvif_discover=False)
    for flow in hass.config_entries.flow.async_progress_by_handler(DOMAIN):
        # offered before it was switched off
        hass.config_entries.flow.async_abort(flow["flow_id"])
    async_discover(hass)
    await hass.async_block_till_done()
    assert offered(hass) == []
    assert (await start(hass))["step_id"] == "add"


async def test_added_by_hand(hass: HomeAssistant):
    source = add_onvif(hass)
    await set_up_discovery(hass)
    form = await start(hass)
    assert form["step_id"] == "add"
    assert fields_of(form)["camera"].config["options"] == [
        {"value": f"onvif:{source.entry_id}", "label": "Yard - ONVIF"}
    ]
    form = await submit(hass, form, {"camera": f"onvif:{source.entry_id}"})
    assert form["step_id"] == "onvif_events"
    # neither its sensor nor what's disabled, and nothing chosen to begin with
    options = fields_of(form)["onvif_events"].config["options"]
    assert [option["label"] for option in options] == sorted(original for _, original in EVENTS.values())
    assert events_optional(form)
    form = await submit(hass, form, {})
    assert form["errors"] == {"onvif_events": "no_events_chosen"}
    form = await submit(hass, form, {"onvif_events": []})
    assert form["errors"] == {"onvif_events": "no_events_chosen"}
    result = await submit(hass, form, {"onvif_events": [PERSON_UID]})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    entry = onvif_entries(hass)[0]
    assert (entry.title, entry.unique_id) == ("Yard - ONVIF", f"onvif:{source.entry_id}")
    assert entry.data["source"] == "onvif"
    assert entry.options == {"onvif_events": [PERSON_UID]}
    assert entry.state is ConfigEntryState.LOADED
    # what was waiting as discovered goes, and it's not offered again once added
    await hass.async_block_till_done()
    assert offered(hass) == []
    assert (await start(hass))["reason"] == "nothing_to_add"


async def test_camera_without_events(hass: HomeAssistant):
    source = add_onvif(hass, events=False)
    await set_up_discovery(hass)
    form = await start(hass)
    form = await submit(hass, form, {"camera": f"onvif:{source.entry_id}"})
    assert (form["step_id"], form["errors"]) == ("add", {"base": "no_onvif_events"})


async def test_notified(hass: HomeAssistant):
    calls = mock_supernotify(hass)
    entry = await add_camera(hass, [PERSON_UID, LINE_UID])
    with loaded_supernotify("2.22.0"):
        await change(hass, PERSON, "on")
    data = calls[0].data
    assert data["title"] == "Person at Yard"
    assert data["priority"] == "medium"
    assert data["media"] == {"camera_entity_id": CAMERA}
    assert data["source"] == {"integration": DOMAIN, "entity_id": CAMERA}
    assert data["extra_data"]["group"] == f"onvif_{entry.entry_id}"
    await change(hass, LINE, "2026-12-20T12:00:00.000+00:00")
    assert titles(calls) == ["Person at Yard", "Line crossed at Yard"]
    # one not chosen isn't
    await change(hass, MOTION, "on")
    assert len(calls) == 2


async def test_quiet_period(hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch):
    """Each event by itself, but every kind of motion as one, the camera reporting the same by several"""
    calls = mock_supernotify(hass)
    await add_camera(hass, [MOTION_UID, ALARM_UID, PERSON_UID])
    now = 1000.0
    monkeypatch.setattr(onvif, "time", SimpleNamespace(monotonic=lambda: now))
    await change(hass, MOTION, "on", "off", "on")
    await change(hass, ALARM, "on")
    await change(hass, PERSON, "on")
    assert titles(calls) == ["Motion at Yard", "Person at Yard"]
    now += 61
    await change(hass, MOTION, "off", "on")
    assert titles(calls) == ["Motion at Yard", "Person at Yard", "Motion at Yard"]


async def test_options_and_names(hass: HomeAssistant):
    """The user's own name for an event, one not known here by its entity's, and the options chosen"""
    calls = mock_supernotify(hass)
    await add_camera(
        hass,
        [PERSON_UID, OTHER_UID],
        priority="high",
        scenarios=["noisy"],
        camera_entity="camera.other",
        deliveries=["phones"],
    )
    er.async_get(hass).async_update_entity(PERSON, name="Someone by the shed")
    await change(hass, PERSON, "on")
    await change(hass, OTHER, "on")
    assert titles(calls) == ["Someone by the shed at Yard", "Yard Something New at Yard"]
    data = calls[0].data
    assert (data["priority"], data["apply_scenarios"], data["delivery"]) == ("high", ["noisy"], ["phones"])
    assert data["media"] == {"camera_entity_id": "camera.other"}


async def test_in_home_assistants_language(hass: HomeAssistant):
    hass.config.language = "fr"
    calls = mock_supernotify(hass)
    await add_camera(hass, [PERSON_UID])
    await change(hass, PERSON, "on")
    assert titles(calls) == ["Personne à Yard"]


async def pass_time(hass: HomeAssistant, freezer: FrozenDateTimeFactory, seconds: int) -> None:
    freezer.tick(timedelta(seconds=seconds))
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done(wait_background_tasks=True)


async def test_offline_and_back(hass: HomeAssistant, freezer: FrozenDateTimeFactory):
    calls = mock_supernotify(hass)
    await add_camera(hass, [MOTION_UID, PERSON_UID])
    # a moment's trouble passes without a word
    await change(hass, MOTION, "unavailable")
    await change(hass, PERSON, "unavailable")
    await change(hass, MOTION, "off")
    await change(hass, PERSON, "off")
    await pass_time(hass, freezer, 3600)
    assert calls == []
    await change(hass, MOTION, "unavailable")
    await change(hass, PERSON, "unavailable")
    await pass_time(hass, freezer, 3600)
    await change(hass, MOTION, "on")
    assert titles(calls) == [
        english("camera_down_title", camera="Yard"),
        english("camera_up_title", camera="Yard"),
    ]
    assert calls[0].data["message"] == english("onvif_down", camera="Yard")
    assert [call.data["priority"] for call in calls] == ["high", "medium"]


async def test_offline_not_notified_when_off(hass: HomeAssistant, freezer: FrozenDateTimeFactory):
    calls = mock_supernotify(hass)
    await add_camera(hass, [MOTION_UID], status_check=False)
    await change(hass, MOTION, "unavailable")
    await pass_time(hass, freezer, 3600)
    assert calls == []


async def with_frigate(hass: HomeAssistant, fps: float, **options: Any) -> None:
    """The same camera in Frigate, by its name, with its own entry, and ONVIF's"""
    frigate, stats, _ = loaded_frigate(hass)
    stats.data["cameras"]["courtyard"]["camera_fps"] = fps
    hass.states.async_set("camera.courtyard", "streaming", {"friendly_name": "Courtyard"})
    MockConfigEntry(
        domain=DOMAIN,
        title="Courtyard - Frigate",
        data={"type": "camera", "source_entry_id": frigate.entry.entry_id, "source_name": "courtyard"},
        options=options,
        unique_id=frigate.cameras["courtyard"],
    ).add_to_hass(hass)


async def test_image_of_the_same_camera_in_frigate(hass: HomeAssistant):
    calls = mock_supernotify(hass)
    await with_frigate(hass, 5)
    entry = await add_camera(hass, [PERSON_UID], name="Courtyard")
    await change(hass, PERSON, "on")
    assert calls[-1].data["media"] == {"camera_entity_id": "camera.courtyard"}
    # shown as the camera, and left to be found again when left as it
    form = await hass.config_entries.options.async_init(entry.entry_id)
    assert suggested(dict(form))["camera_entity"] == "camera.courtyard"
    given = {"onvif_events": [PERSON_UID], "camera_entity": "camera.courtyard", "notify": {}}
    result = await hass.config_entries.options.async_configure(form["flow_id"], given)
    assert result["data"] == {"onvif_events": [PERSON_UID]}
    form = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(form["flow_id"], given | {"camera_entity": CAMERA})
    assert result["data"] == {"onvif_events": [PERSON_UID], "camera_entity": CAMERA}
    form = await hass.config_entries.options.async_init(entry.entry_id)
    assert suggested(dict(form))["camera_entity"] == CAMERA


@pytest.mark.parametrize(
    ("fps", "options", "expected"),
    [
        # no video in Frigate either, whose own notification says so
        (0, {}, False),
        # only ONVIF down, so its events would be missed
        (5, {}, True),
        # Frigate's own not wanted
        (0, {"status_check": False}, True),
    ],
)
async def test_offline_left_to_frigate(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, fps: float, options: dict[str, Any], expected: bool
):
    calls = mock_supernotify(hass)
    await with_frigate(hass, fps, **options)
    await add_camera(hass, [MOTION_UID], name="Courtyard")
    await change(hass, MOTION, "unavailable")
    await pass_time(hass, freezer, 3600)
    messages = [call.data["message"] for call in calls]
    assert (english("onvif_down", camera="Courtyard") in messages) is expected


async def test_renamed_and_missing_entities(hass: HomeAssistant, caplog: pytest.LogCaptureFixture):
    calls = mock_supernotify(hass)
    entry = await add_camera(hass, [PERSON_UID, LINE_UID])
    registry = er.async_get(hass)
    registry.async_update_entity(PERSON, new_entity_id="binary_sensor.someone")
    registry.async_remove(LINE)
    hass.states.async_set("binary_sensor.someone", "off")
    await hass.config_entries.async_reload(entry.entry_id)
    assert LINE_UID in caplog.text
    await change(hass, "binary_sensor.someone", "on")
    assert titles(calls) == ["Person at Yard"]


async def test_onvif_camera_removed(hass: HomeAssistant):
    entry = await add_camera(hass, [PERSON_UID])
    await hass.config_entries.async_remove(entry.data["source_entry_id"])
    await hass.config_entries.async_reload(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_ERROR
    assert ir.async_get(hass).async_get_issue(DOMAIN, f"source_gone_{entry.entry_id}") is not None


async def test_settings_form(hass: HomeAssistant):
    mock_supernotify(hass)
    entry = await add_camera(hass, [PERSON_UID])
    form = await hass.config_entries.options.async_init(entry.entry_id)
    assert form["step_id"] == "onvif"
    assert set(fields_of(dict(form))) == {
        "onvif_events",
        "camera_entity",
        "quiet_period",
        "priority",
        "scenarios",
        "status_check",
        "notify.target",
        "notify.custom_target",
        "notify.deliveries",
    }
    # nothing chosen by the form, and the ONVIF camera's own shown as the camera, with none in Frigate
    assert events_optional(dict(form))
    assert suggested(dict(form))["camera_entity"] == CAMERA
    given = {"camera_entity": CAMERA, "quiet_period": 60, "priority": "high", "status_check": False, "notify": {}}
    form = await hass.config_entries.options.async_configure(form["flow_id"], {"onvif_events": []} | given)
    assert form["errors"] == {"onvif_events": "no_events_chosen"}
    result = await hass.config_entries.options.async_configure(form["flow_id"], {"onvif_events": [LINE_UID]} | given)
    # only what differs from how it comes
    assert result["data"] == {"onvif_events": [LINE_UID], "priority": "high", "status_check": False}
