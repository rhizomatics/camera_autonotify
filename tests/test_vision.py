"""Vision analysis in a Frigate camera's settings: the analyzer chosen from those set up, LLM Vision's image and
video analyzers each an entry of its own, made once it's found, and what's done with what it or Frigate's GenAI adds,
and with that when it's late, the same for both"""

from __future__ import annotations

import time

from homeassistant.config_entries import ConfigEntry, ConfigEntryDisabler, ConfigEntryState
from homeassistant.const import CONF_TYPE
from homeassistant.core import Context, HomeAssistant

from custom_components.camera_autonotify.const import DOMAIN, TYPE_DISCOVERY
from custom_components.camera_autonotify.discovery import async_discover
from custom_components.camera_autonotify.llmvision import Processor
from custom_components.camera_autonotify.tracker import Settings
from custom_components.camera_autonotify.vision import Analyzer, analysis, chosen, chosen_entry, offered
from tests.ha_testing import MockConfigEntry

from .conftest import FRIGATE_ENTRY_ID, FakeMQTT, add_frigate, mock_supernotify
from .test_discovery import set_up_discovery
from .test_llmvision import TOPIC, add_llmvision, analyzer_entry, analyzer_id
from .test_settings import fields_of, open_settings
from .test_tracker import message, review

LATE = ["late.late_said_after", "late.late_after", "late.late_priority"]
THREATS = [
    "vision.min_threat_level",
    "vision.priority_normal",
    "vision.priority_suspicious",
    "vision.priority_critical",
]
TITLES = {"image_analyzer": "LLM Vision Image Analysis", "video_analyzer": "LLM Vision Video Analysis"}


def analyzers(hass: HomeAssistant) -> dict[str, ConfigEntry]:
    return {
        e.data[CONF_TYPE]: e
        for e in hass.config_entries.async_entries(DOMAIN)
        if e.data.get(CONF_TYPE) in ("image_analyzer", "video_analyzer")
    }


async def test_analyzers_made_once_llmvision_is_found(hass: HomeAssistant):
    await set_up_discovery(hass)
    assert analyzers(hass) == {}
    add_llmvision(hass)
    async_discover(hass)
    await hass.async_block_till_done()
    found = analyzers(hass)
    assert {kind: entry.title for kind, entry in found.items()} == TITLES
    for kind, entry in found.items():
        assert dict(entry.data) == {"type": kind, "analyzer_service": "llmvision"}
        assert entry.unique_id == f"llmvision:{kind}"
        assert entry.state is ConfigEntryState.LOADED
        # nothing more of them anywhere
        assert await hass.config_entries.async_unload(entry.entry_id)
    # once only
    async_discover(hass)
    await hass.async_block_till_done()
    assert len(analyzers(hass)) == 2


async def test_analyzers_made_once_llmvision_is_added(hass: HomeAssistant):
    """As soon as LLM Vision is added, not only when Home Assistant next starts"""
    await set_up_discovery(hass)
    provider = MockConfigEntry(domain="llmvision", title="Google Gemini", data={"provider": "Google"})
    await hass.config_entries.async_add(provider)
    await hass.async_block_till_done()
    assert set(analyzers(hass)) == set(TITLES)


async def test_analyzers_start_from_global_settings_as_they_were(hass: HomeAssistant):
    """LLM Vision's provider, model, frames and width, as 1.4.0-beta8 had them in Global Settings"""
    add_llmvision(hass)
    before = {
        "llmvision_provider": "llmvision_Google",
        "llmvision_model": "gemini-pro",
        "llmvision_frames": 8,
        "llmvision_width": 2560,
    }
    settings = MockConfigEntry(
        domain=DOMAIN, data={CONF_TYPE: TYPE_DISCOVERY}, options=before, unique_id=TYPE_DISCOVERY
    )
    settings.add_to_hass(hass)
    assert await hass.config_entries.async_setup(settings.entry_id)
    await hass.async_block_till_done()
    found = analyzers(hass)
    assert dict(found["video_analyzer"].options) == before
    # no frames for an image
    assert dict(found["image_analyzer"].options) == {k: v for k, v in before.items() if k != "llmvision_frames"}


async def test_analyzers_not_made_unless_wanted(hass: HomeAssistant):
    await set_up_discovery(hass, llmvision_discover=False)
    add_llmvision(hass)
    async_discover(hass)
    await hass.async_block_till_done()
    assert analyzers(hass) == {}


async def test_analyzer_chosen(hass: HomeAssistant):
    assert offered(hass) == []
    assert chosen(hass, {}, "video_analyzer") is None
    add_llmvision(hass)
    await set_up_discovery(hass)
    image, video = analyzer_id(hass, "image_analyzer"), analyzer_id(hass, "video_analyzer")
    assert [entry.entry_id for entry in offered(hass)] == [image, video]
    # none chosen, the kind the source takes by default
    assert (found := chosen(hass, {}, "video_analyzer")) is not None
    assert (found.entry_id, found.video, found.clip_seconds) == (video, True, 5)
    assert (found := chosen(hass, {}, "image_analyzer")) is not None
    assert (found.entry_id, found.video) == (image, False)
    # chosen, whatever the source's default
    assert (found := chosen(hass, {"vision_analyzer": image}, "video_analyzer")) is not None
    assert found.entry_id == image
    # a service, as 1.4.0-beta8 chose one, is none chosen, and its flow says which kind
    assert chosen_entry(hass, {"vision_analyzer": "llmvision"}, "video_analyzer") == analyzer_entry(hass)
    assert chosen_entry(hass, {"vision_flow": "image_first"}, "video_analyzer") == analyzer_entry(
        hass, "image_analyzer"
    )
    # one chosen and since gone isn't swapped for another
    assert chosen(hass, {"vision_analyzer": "gone"}, "video_analyzer") is None
    await hass.config_entries.async_set_disabled_by(video, ConfigEntryDisabler.USER)
    assert chosen(hass, {}, "video_analyzer") is None
    assert [entry.entry_id for entry in offered(hass)] == [image]


async def test_not_offered_without_a_provider(hass: HomeAssistant):
    add_llmvision(hass)
    await set_up_discovery(hass)
    for entry in hass.config_entries.async_entries("llmvision"):
        assert isinstance(entry, MockConfigEntry)
        entry.mock_state(hass, ConfigEntryState.NOT_LOADED)
    assert offered(hass) == []
    assert chosen(hass, {}, "video_analyzer") is None


async def test_vision_section(hass: HomeAssistant):
    add_frigate(hass)
    add_llmvision(hass)
    await set_up_discovery(hass)
    shown = fields_of(await open_settings(hass))
    assert [name for name in shown if name.startswith("vision.")] == [
        "vision.vision_analyzer",
        "vision.vision_flow",
        "vision.llmvision_send",
        "vision.vision_wait",
        *THREATS,
        "vision.genai_image",
    ]
    # each analyzer by its entry, its kind choosing whether the image or the clip is sent
    assert shown["vision.vision_analyzer"].config["options"] == [
        {"value": analyzer_id(hass, kind), "label": title} for kind, title in TITLES.items()
    ]
    assert shown["vision.vision_flow"].config["options"] == ["none", "wait", "notify_first"]
    assert shown["vision.vision_flow"].config["translation_key"] == "vision_flow"
    # not analysing is a flow, not a choice of what's sent
    assert "none" not in shown["vision.llmvision_send"].config["options"]


async def test_sections_in_order(hass: HomeAssistant):
    """Frigate's own GenAI settings at the bottom"""
    add_frigate(hass, genai=True)
    add_llmvision(hass)
    await set_up_discovery(hass)
    form = await open_settings(hass)
    sections = [str(key) for key, value in form["data_schema"].schema.items() if hasattr(value, "schema")]
    assert sections == ["timing", "vision", "late", "notify", "advanced", "genai"]


async def test_settings_of_1_4_0_beta8_shown_as_they_now_are(hass: HomeAssistant):
    """A service chosen as an analyzer left out, and a flow held for the image or clip shown as waiting, so the form
    can be saved as shown"""
    add_frigate(hass)
    add_llmvision(hass)
    await set_up_discovery(hass)
    entry = next(e for e in hass.config_entries.async_entries(DOMAIN) if e.title == "Courtyard - Frigate")
    hass.config_entries.async_update_entry(entry, options={"vision_analyzer": "llmvision", "vision_flow": "clip_first"})
    form = await open_settings(hass)
    vision = next(value for key, value in form["data_schema"].schema.items() if str(key) == "vision")
    suggested = {str(key): (key.description or {}).get("suggested_value") for key in vision.schema.schema}
    assert suggested["vision_analyzer"] is None
    assert suggested["vision_flow"] == "wait"


async def test_late_analysis_for_llmvision_without_frigate_genai(hass: HomeAssistant):
    add_frigate(hass)
    add_llmvision(hass)
    mock_supernotify(hass)
    await set_up_discovery(hass)
    shown = fields_of(await open_settings(hass))
    assert [name for name in shown if name.startswith("late.")] == [*LATE, "late.late_scenarios"]
    assert not any(name.startswith("genai.") for name in shown)


async def test_late_analysis_for_frigate_genai(hass: HomeAssistant):
    add_frigate(hass, genai=True)
    await set_up_discovery(hass)
    shown = fields_of(await open_settings(hass))
    assert [name for name in shown if name.startswith("late.")] == LATE
    # no analyzer to choose, but what's done with Frigate's GenAI is vision analysis too, and whether its reviews are
    assert [name for name in shown if name.startswith("vision.")] == [
        "vision.summaries",
        *THREATS,
        "vision.genai_image",
    ]


async def test_no_late_analysis_without_ai(hass: HomeAssistant):
    add_frigate(hass)
    await set_up_discovery(hass)
    shown = fields_of(await open_settings(hass))
    assert not any(name.startswith(("late.", "vision.")) for name in shown)


async def test_no_threat_level_with_only_descriptions(hass: HomeAssistant):
    """Frigate's object descriptions have no threat level, so without its summaries or a vision analysis service
    there's none to set, but there's still the image shown with them"""
    add_frigate(hass, genai=True)
    hass.data["frigate"][FRIGATE_ENTRY_ID]["config"]["cameras"]["courtyard"]["review"]["genai"]["enabled"] = False
    await set_up_discovery(hass)
    shown = fields_of(await open_settings(hass))
    assert [name for name in shown if name.startswith("vision.")] == ["vision.genai_image"]
    assert "genai.descriptions" in shown


def test_frigate_genai_reviews_not_used():
    """Switched off, Frigate's review summaries aren't used, though Frigate still makes them, and its object
    descriptions still are"""
    off = Settings.from_options({"summaries": False})
    assert not off.summaries
    assert off.descriptions


async def test_default_image_in_global_vision_analysis(hass: HomeAssistant):
    add_frigate(hass, genai=True)
    await set_up_discovery(hass)
    settings = next(
        e for e in hass.config_entries.async_entries("camera_autonotify") if e.data.get("type") == "discovery"
    )
    shown = fields_of(dict(await hass.config_entries.options.async_init(settings.entry_id)))
    assert "vision.genai_image" in shown
    assert not any(name.startswith("frigate_genai.") and name.endswith("genai_image") for name in shown)


def test_nothing_to_send_no_analysis(hass: HomeAssistant):
    """No analyzer, a video analyzer with no stream, or an image analyzer with no images, nothing to analyse"""
    image = Analyzer("image", "image_analyzer", Processor("llmvision_Google"))
    video = Analyzer("video", "video_analyzer", Processor("llmvision_Google"))
    assert analysis(hass, "yard", None, "Yard", ["camera.yard"], "camera.yard", "", Context()) is None
    assert analysis(hass, "yard", video, "Yard", ["camera.yard"], None, "", Context()) is None
    assert analysis(hass, "yard", image, "Yard", [], "camera.yard", "", Context()) is None
    assert analysis(hass, "yard", image, "Yard", ["camera.yard"], None, "", Context()) is not None
    assert analysis(hass, "yard", video, "Yard", [], "camera.yard", "", Context()) is not None


async def test_review_held_for_a_disabled_analyzer_notified_as_it_is(hass: HomeAssistant, fake_mqtt: FakeMQTT):
    """Its image analyzer disabled once the camera's set up, the review isn't held for it"""
    add_frigate(hass)
    actions = add_llmvision(hass)
    calls = mock_supernotify(hass)
    await set_up_discovery(hass)
    entry = next(e for e in hass.config_entries.async_entries(DOMAIN) if e.title == "Courtyard - Frigate")
    image = analyzer_id(hass, "image_analyzer")
    hass.config_entries.async_update_entry(entry, options={"vision_analyzer": image, "vision_flow": "wait"})
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    await hass.config_entries.async_set_disabled_by(image, ConfigEntryDisabler.USER)
    await hass.async_block_till_done()
    fake_mqtt.publish(TOPIC, message("new", review("courtyard", start_time=time.time())))
    await hass.async_block_till_done(wait_background_tasks=True)
    assert actions["image_analyzer"] == []
    (notified,) = calls
    assert notified.data["title"] != "Courier at the door"
