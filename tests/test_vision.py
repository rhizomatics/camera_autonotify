"""Vision analysis in a Frigate camera's settings: the service chosen from those known and set up, and what's done
with what it or Frigate's GenAI adds, and with that when it's late, the same for both"""

from __future__ import annotations

from homeassistant.core import HomeAssistant

from custom_components.camera_autonotify.tracker import Settings
from custom_components.camera_autonotify.vision import chosen, installed, offered

from .conftest import FRIGATE_ENTRY_ID, add_frigate, mock_supernotify
from .test_discovery import set_up_discovery
from .test_llmvision import add_llmvision
from .test_settings import fields_of, open_settings

LATE = ["late.late_said_after", "late.late_after", "late.late_priority"]
THREATS = [
    "vision.min_threat_level",
    "vision.priority_normal",
    "vision.priority_suspicious",
    "vision.priority_critical",
]


async def test_service_offered_once_set_up(hass: HomeAssistant):
    assert offered(hass) == installed(hass) == []
    assert chosen(hass, {}) is None
    add_llmvision(hass)
    assert offered(hass) == installed(hass) == ["llmvision"]
    assert chosen(hass, {}) == "llmvision"
    assert chosen(hass, {"vision_analyzer": "llmvision"}) == "llmvision"
    assert chosen(hass, {"vision_analyzer": "gone"}) is None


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
    assert shown["vision.vision_analyzer"].config["options"] == ["llmvision"]
    assert shown["vision.vision_analyzer"].config["translation_key"] == "vision_analyzer"
    assert shown["vision.vision_flow"].config["options"] == ["none", "image_first", "clip_first", "notify_first"]
    # not analysing is a flow, not a choice of what's sent
    assert "none" not in shown["vision.llmvision_send"].config["options"]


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
