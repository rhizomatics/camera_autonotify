"""Every form's title, sections and fields named, each section and field with a description of its own, and every
choice of a translated list named, in English, the source of the other languages, which are kept in step with it by
test_texts. Checked both in the translations themselves and on the forms as they're shown, with everything they can
offer installed, so a field added to a form without its texts is found"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import section
from homeassistant.helpers.selector import SelectSelector

from custom_components.camera_autonotify.const import DOMAIN

from .conftest import add_frigate, mock_supernotify
from .test_anpr import add_anpr
from .test_anpr_events import add_events, event_entries
from .test_discovery import set_up_discovery
from .test_llmvision import add_llmvision, analyzer_entry
from .test_onvif import PERSON_UID, add_camera
from .test_settings import open_settings

EN: dict[str, Any] = json.loads(
    (Path(__file__).parent.parent / "custom_components" / DOMAIN / "translations" / "en.json").read_text()
)


def missing_in(block: dict[str, Any], where: str) -> list[str]:
    """What a step or section lacks: a description for each field named, or a name for each described"""
    data, described = block.get("data", {}), block.get("data_description", {})
    return [f"{where}.{key}: no description" for key in data if not described.get(key)] + [
        f"{where}.{key}: no name" for key in described if not data.get(key)
    ]


def test_every_step_and_field_described():
    missing: list[str] = []
    steps = [(f"{flow}.{step}", texts) for flow in ("config", "options") for step, texts in EN[flow]["step"].items()]
    steps += [
        (f"config_subentries.{kind}.{step}", texts)
        for kind, subentry in EN["config_subentries"].items()
        for step, texts in subentry["step"].items()
    ]
    for where, texts in steps:
        if not texts.get("title"):
            missing.append(f"{where}: no title")
        missing += missing_in(texts, where)
        for name, inner in texts.get("sections", {}).items():
            missing += [f"{where}.{name}: no {key}" for key in ("name", "description") if not inner.get(key)]
            missing += missing_in(inner, f"{where}.{name}")
    assert missing == []


def untranslated(form: dict[str, Any], flow: str = "options") -> list[str]:
    """What a form shows with no name or description in English: its sections and fields, and the choices of a list
    with its own translations"""
    texts = EN[flow]["step"][form["step_id"]]
    missing: list[str] = []

    def check(schema: dict[Any, Any], block: dict[str, Any], where: str) -> None:
        for key, value in schema.items():
            name = str(key)
            if isinstance(value, section):
                inner = block.get("sections", {}).get(name, {})
                missing.extend(f"{where}.{name}: no {k}" for k in ("name", "description") if not inner.get(k))
                check(dict(value.schema.schema), inner, f"{where}.{name}")
                continue
            if not block.get("data", {}).get(name):
                missing.append(f"{where}.{name}: no name")
            if not block.get("data_description", {}).get(name):
                missing.append(f"{where}.{name}: no description")
            if isinstance(value, SelectSelector) and (translated := value.config.get("translation_key")):
                options = EN["selector"].get(translated, {}).get("options", {})
                missing.extend(
                    f"{where}.{name}: no name for {option}"
                    for option in value.config["options"]
                    if (option if isinstance(option, str) else option["value"]) not in options
                )

    check(dict(form["data_schema"].schema), texts, form["step_id"])
    return missing


async def test_frigate_camera_and_global_settings(hass: HomeAssistant):
    add_frigate(hass, genai=True)
    add_llmvision(hass)
    mock_supernotify(hass)
    await set_up_discovery(hass)
    assert untranslated(await open_settings(hass)) == []
    settings = next(e for e in hass.config_entries.async_entries(DOMAIN) if e.data.get("type") == "discovery")
    assert untranslated(dict(await hass.config_entries.options.async_init(settings.entry_id))) == []
    for kind in ("image_analyzer", "video_analyzer"):
        form = await hass.config_entries.options.async_init(analyzer_entry(hass, kind).entry_id)
        assert untranslated(dict(form)) == []


async def test_onvif_camera(hass: HomeAssistant):
    add_llmvision(hass)
    mock_supernotify(hass)
    entry = await add_camera(hass, [PERSON_UID])
    assert untranslated(dict(await hass.config_entries.options.async_init(entry.entry_id))) == []


async def test_anpr2mqtt_camera_and_event(hass: HomeAssistant, freezer: FrozenDateTimeFactory):
    add_llmvision(hass)
    mock_supernotify(hass)
    add_anpr(hass)
    add_events(hass)
    await set_up_discovery(hass, anpr2mqtt_silent=True)
    entries = [e for e in hass.config_entries.async_entries(DOMAIN) if e.data.get("type") in ("anpr", "anpr_event")]
    assert {e.data["type"] for e in entries} == {"anpr", "anpr_event"}
    assert event_entries(hass)
    for entry in entries:
        assert untranslated(dict(await hass.config_entries.options.async_init(entry.entry_id))) == []
