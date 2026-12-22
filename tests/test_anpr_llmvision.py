"""anpr2mqtt's plates and other events described by LLM Vision, as chosen for the camera in a section of each of its
entries: the images sent once notified, and the notification updated with what it says, never at a lower priority"""

from __future__ import annotations

from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_TYPE
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from custom_components.camera_autonotify.anpr import STARTUP_GRACE, AnprNotifier, Sighting
from custom_components.camera_autonotify.const import DOMAIN, TYPE_ANPR
from custom_components.camera_autonotify.texts import async_load_texts
from tests.ha_testing import MockConfigEntry

from .conftest import mock_supernotify
from .test_anpr import IMAGE, add_anpr
from .test_anpr import state as plate_state
from .test_anpr_events import EVENT, FACE, NOW, SCENE, add_events, event_entries, fired
from .test_discovery import by_entry, set_up_discovery
from .test_llmvision import SAID, add_analyzers, add_llmvision, analyzer_id, schema_of
from .test_settings import fields_of

FACE_UID = "anpr2mqtt:event:face_front"
PLATE_UID = "anpr2mqtt:anpr_front"


def plate_entry(hass: HomeAssistant) -> ConfigEntry:
    return next(e for e in hass.config_entries.async_entries(DOMAIN) if e.unique_id == PLATE_UID)


async def test_section_shared_by_the_camera(hass: HomeAssistant):
    """Listed by what each is, and saved in one of the camera's entries, the same in its others"""
    add_llmvision(hass)
    mock_supernotify(hass)
    add_events(hass)
    hass.states.async_set(EVENT, NOW.isoformat(), fired() | {"event_types": ["face"]})
    await set_up_discovery(hass, anpr2mqtt_silent=True)
    entry = event_entries(hass)[0]
    form = await hass.config_entries.options.async_init(entry.entry_id)
    assert schema_of(form)["vision"].options == {"collapsed": True}
    listed = fields_of(dict(form))["vision.llmvision_events"].config["options"]
    assert {option["value"]: option["label"] for option in listed} == {
        PLATE_UID: "anpr_front: plate",
        # the face already in its name
        FACE_UID: "face front",
    }
    shown = fields_of(dict(form))
    assert [name for name in shown if name.startswith("vision.")] == [
        "vision.llmvision_events",
        "vision.vision_analyzer",
        "vision.vision_flow",
        "vision.vision_wait",
    ]
    assert shown["vision.vision_flow"].config["options"] == ["none", "wait", "notify_first"]
    video = analyzer_id(hass, "video_analyzer")
    given: dict[str, Any] = {
        "notify": {},
        "vision": {
            "llmvision_events": [FACE_UID, PLATE_UID],
            "vision_analyzer": video,
            "vision_flow": "wait",
            "vision_wait": 20,
        },
    }
    result = await hass.config_entries.options.async_configure(form["flow_id"], given)
    assert result["data"]["llmvision_events"] == [FACE_UID, PLATE_UID]
    assert plate_entry(hass).options["llmvision_events"] == [FACE_UID, PLATE_UID]
    # how they're analysed, too
    shared = plate_entry(hass).options
    assert (shared["vision_analyzer"], shared["vision_flow"], shared["vision_wait"]) == (video, "wait", 20)

    # and none, from the plate's entry, for both
    form = await hass.config_entries.options.async_init(plate_entry(hass).entry_id)
    result = await hass.config_entries.options.async_configure(
        form["flow_id"], {"vehicles": {}, "notify": {}, "vision": {}}
    )
    assert "llmvision_events" not in result["data"]
    assert "llmvision_events" not in event_entries(hass)[0].options
    # back to the default, kept by neither
    assert "vision_flow" not in event_entries(hass)[0].options


async def test_no_section_without_llmvision(hass: HomeAssistant):
    mock_supernotify(hass)
    add_events(hass)
    await set_up_discovery(hass, anpr2mqtt_silent=True)
    form = await hass.config_entries.options.async_init(event_entries(hass)[0].entry_id)
    assert "vision" not in schema_of(form)


async def fire(hass: HomeAssistant, freezer: FrozenDateTimeFactory, sent: bool = True, **options: Any) -> None:
    freezer.move_to(NOW)
    add_events(hass)
    hass.states.async_set(EVENT, NOW.isoformat(), fired())
    await set_up_discovery(hass, anpr2mqtt_silent=True)
    entry = event_entries(hass)[0]
    options = by_entry(hass, options)
    if sent:
        hass.config_entries.async_update_entry(entry, options={"llmvision_events": [FACE_UID]} | options)
    freezer.tick(STARTUP_GRACE + 1)
    when = dt_util.utcnow()
    hass.states.async_set(EVENT, when.isoformat(), fired(when))
    await hass.async_block_till_done(wait_background_tasks=True)


async def test_event_described(hass: HomeAssistant, freezer: FrozenDateTimeFactory):
    actions = add_llmvision(hass)
    calls = mock_supernotify(hass)
    await fire(hass, freezer)
    (sent,) = actions["image_analyzer"]
    # the face, then the whole scene
    assert sent.data["image_entity"] == [FACE, SCENE]
    assert "Face" in sent.data["message"]
    first, described = calls
    assert (first.data["message"], first.data["priority"]) == ("", "medium")
    assert described.data["title"] == first.data["title"]
    assert described.data["message"] == SAID["description"]
    # suspicious, so higher than its own
    assert described.data["priority"] == "high"
    tag = "mobile_push_notification_tag"
    assert described.data["extra_data"][tag] == first.data["extra_data"][tag]


async def test_event_not_sent_unless_chosen(hass: HomeAssistant, freezer: FrozenDateTimeFactory):
    actions = add_llmvision(hass)
    calls = mock_supernotify(hass)
    await fire(hass, freezer, sent=False)
    assert actions["image_analyzer"] == []
    assert len(calls) == 1


async def test_event_left_as_is_when_nothing_happened(hass: HomeAssistant, freezer: FrozenDateTimeFactory):
    actions = add_llmvision(hass, said=SAID | {"activity": False})
    calls = mock_supernotify(hass)
    await fire(hass, freezer)
    assert len(actions["image_analyzer"]) == 1
    assert len(calls) == 1


async def described_plate(
    hass: HomeAssistant, said: dict[str, Any], entry_id: str = "plate", **options: Any
) -> list[Any]:
    await async_load_texts(hass)
    actions = add_llmvision(hass, said=said)
    add_analyzers(hass)
    calls = mock_supernotify(hass)
    add_anpr(hass)
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="anpr driveway",
        data={CONF_TYPE: TYPE_ANPR, "source": "anpr2mqtt", "source_entry_id": "01MQTT", "source_name": "anpr_driveway"},
        options={"llmvision_events": ["anpr2mqtt:anpr_driveway"]} | options,
        entry_id=entry_id,
        unique_id="anpr2mqtt:anpr_driveway",
    )
    entry.add_to_hass(hass)
    await AnprNotifier(hass, entry).async_notify(Sighting.from_state(plate_state()))
    (sent,) = actions["image_analyzer"]
    assert sent.data["image_entity"] == [IMAGE]
    assert "PX19TVD" in sent.data["message"]
    return calls


async def test_plate_described(hass: HomeAssistant):
    first, described = await described_plate(hass, SAID | {"threat_level": 0})
    # before the plate's history
    assert described.data["message"] == f"{SAID['description']}\n{first.data['message']}"
    # never lower than chosen for the kind of vehicle
    assert described.data["priority"] == first.data["priority"]


async def test_plate_left_as_is_when_nothing_happened(hass: HomeAssistant):
    assert len(await described_plate(hass, SAID | {"activity": False})) == 1
