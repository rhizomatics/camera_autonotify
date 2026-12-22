"""LLM Vision, a processor: what a source saw is sent to it, and what it says comes back as a summary, as Frigate's
GenAI gives one, with whether anything happened at all, so the source's notification can be updated by it, or for an
ONVIF event sent to it, sent only on it. RFC 0016

Only its actions are used, through Home Assistant, so nothing of LLM Vision is imported, and it's set up as its
integration's provider entries say. Each call is with a JSON schema, which every provider of LLM Vision's supports, so
the threat level is never read from the wording. A call that fails, or an answer that isn't as asked, is no summary,
and leaves the notification as it was, but for a provider that's busy or rate limited, an HTTP 503 or 429, which is
tried once more after a while, since that's usually over soon.
"""

from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from homeassistant.config_entries import ConfigEntryState
from homeassistant.exceptions import HomeAssistantError

from .const import (
    CONF_LLMVISION_FRAMES,
    CONF_LLMVISION_MODEL,
    CONF_LLMVISION_PROVIDER,
    CONF_LLMVISION_WIDTH,
    DEFAULT_LLMVISION_FRAMES,
    DEFAULT_LLMVISION_WIDTH,
    GENAI_LLMVISION,
    LLMVISION_DOMAIN,
)
from .tracker import Summary

if TYPE_CHECKING:
    from collections.abc import Mapping

    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import Context, HomeAssistant

_LOGGER = logging.getLogger(__name__)

# LLM Vision's own entry for its timeline and memory, which is no provider
SETTINGS_PROVIDER = "Settings"
VIDEO_ANALYZER = "video_analyzer"
IMAGE_ANALYZER = "image_analyzer"
STREAM_ANALYZER = "stream_analyzer"
MAX_TOKENS = 1000
# seconds before trying once more, where the provider was busy or rate limited
RETRY_DELAY = 45
# how a provider says it's busy, 503, or rate limited, 429, as LLM Vision passes on the provider's message only, not
# its status: Gemini's, OpenAI's, Anthropic's, Ollama's and Groq's, and the status itself where it's in the message
BUSY = (
    "503",
    "429",
    "high demand",
    "unavailable",
    "overloaded",
    "resource has been exhausted",
    "resource_exhausted",
    "rate limit",
    "rate_limit",
    "too many requests",
    "try again later",
)
SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "activity": {"type": "boolean", "description": "Whether anything happened worth telling someone about"},
        "title": {"type": "string", "description": "A few words, such as 'Courier at the door'"},
        "description": {"type": "string", "description": "One or two sentences of what happened"},
        "threat_level": {
            "type": "integer",
            "enum": [0, 1, 2],
            "description": "0 normal, 1 suspicious, 2 critical",
        },
    },
    "required": ["activity", "title", "description", "threat_level"],
    "additionalProperties": False,
}
PROMPT = (
    "You are watching a home security camera called {camera}. {seen} Describe what happens, focusing on people, "
    "vehicles and animals and what they do, not on the scenery, and never mention images or frames: write as if "
    "watching it happen. Say whether anything happened worth telling the household about, as activity. Rate the "
    "threat: 0 for normal activity such as residents, visitors, deliveries and passing traffic, 1 for something "
    "suspicious such as someone trying doors, lingering or hiding their face, 2 for something critical such as a "
    "break-in, a weapon or violence. Write the title and description in the language whose code is {language}."
)


@dataclass(frozen=True)
class Processor:
    """LLM Vision as an analyzer's entry sets it up: the provider entry and model, or the provider's own, how many
    frames of a clip, and how wide each image, fewer tokens than LLM Vision's own default of 3840"""

    provider: str
    model: str | None = None
    frames: int = DEFAULT_LLMVISION_FRAMES
    width: int = DEFAULT_LLMVISION_WIDTH


def providers(hass: HomeAssistant) -> list[ConfigEntry]:
    """LLM Vision's provider entries that are set up, not its settings entry"""
    return [
        entry
        for entry in hass.config_entries.async_entries(LLMVISION_DOMAIN)
        if entry.data.get("provider") != SETTINGS_PROVIDER and entry.state is ConfigEntryState.LOADED
    ]


def processor(hass: HomeAssistant, options: Mapping[str, Any]) -> Processor | None:
    """LLM Vision where it's installed with a provider, by an analyzer's options: the provider chosen, or else the
    first, with the model chosen, or else the provider's own default"""
    if not hass.services.has_service(LLMVISION_DOMAIN, IMAGE_ANALYZER):
        return None
    found = {entry.entry_id: entry for entry in providers(hass)}
    if not found:
        return None
    chosen = options.get(CONF_LLMVISION_PROVIDER)
    provider = chosen if chosen in found else next(iter(found))
    return Processor(
        provider,
        options.get(CONF_LLMVISION_MODEL) or None,
        int(options.get(CONF_LLMVISION_FRAMES) or DEFAULT_LLMVISION_FRAMES),
        int(options.get(CONF_LLMVISION_WIDTH) or DEFAULT_LLMVISION_WIDTH),
    )


def prompt(camera: str, seen: str, language: str) -> str:
    return PROMPT.format(camera=camera, seen=seen, language=language)


@dataclass(frozen=True)
class Answer:
    """What LLM Vision said: a summary as Frigate's GenAI gives one, whether anything happened, and its key frame"""

    summary: Summary
    activity: bool
    key_frame: str | None = None


def answer(response: Mapping[str, Any] | None) -> Answer | None:
    """The answer from an action's response, its structured response, or its text where the provider gave JSON as
    text, or nothing for one that isn't as asked"""
    if not response:
        return None
    found: Any = response.get("structured_response")
    if found is None and isinstance(text := response.get("response_text"), str):
        try:
            found = json.loads(text)
        except ValueError:
            found = None
    if not isinstance(found, dict):
        return None
    title = str(found.get("title") or "").strip()
    description = str(found.get("description") or "").strip()
    try:
        threat_level = min(max(int(found.get("threat_level") or 0), 0), 2)
    except TypeError, ValueError:
        return None
    if not title and not description:
        return None
    key_frame = response.get("key_frame")
    return Answer(
        Summary(title, description, threat_level, by=GENAI_LLMVISION),
        activity=bool(found.get("activity", True)),
        key_frame=str(key_frame) if key_frame else None,
    )


# a notification's priority by the threat LLM Vision sees, never lowered by it
THREAT_PRIORITIES = ("medium", "high", "critical")
PRIORITY_RANKS = {"low": 0, "medium": 1, "high": 2, "critical": 3}


def raised(priority: str, summary: Summary) -> str:
    """The priority as chosen, or higher where LLM Vision sees more of a threat"""
    by_threat = THREAT_PRIORITIES[summary.threat_level]
    return by_threat if PRIORITY_RANKS.get(by_threat, 1) > PRIORITY_RANKS.get(priority, 1) else priority


def busy(error: Exception) -> bool:
    """Whether a provider failed for being busy or rate limited, which may be over soon, rather than for good"""
    said = str(error).lower()
    return any(word in said for word in BUSY)


async def async_process(
    hass: HomeAssistant, chosen: Processor, action: str, message: str, context: Context, **given: Any
) -> Answer | None:
    """One of LLM Vision's actions, with what it's to look at given as that action takes it, kept in its timeline,
    and its answer, called in the context of what it's an analysis of, so the call can be traced back to it"""
    data: dict[str, Any] = {
        "provider": chosen.provider,
        "message": message,
        "response_format": "json",
        "structure": json.dumps(SCHEMA),
        "title_field": "title",
        "description_field": "description",
        "store_in_timeline": True,
        "max_tokens": MAX_TOKENS,
        "target_width": chosen.width,
        **given,
    }
    if chosen.model:
        data["model"] = chosen.model
    response = None
    for attempt in (1, 2):
        try:
            response = await hass.services.async_call(
                LLMVISION_DOMAIN, action, data, blocking=True, context=context, return_response=True
            )
            break
        except (HomeAssistantError, ValueError, KeyError, TypeError) as error:
            if attempt == 1 and busy(error):
                _LOGGER.info(
                    "CAMERA_AUTONOTIFY LLM Vision %s busy, trying again in %ss: %s", action, RETRY_DELAY, error
                )
                await asyncio.sleep(RETRY_DELAY)
                continue
            _LOGGER.warning("CAMERA_AUTONOTIFY LLM Vision %s failed: %s", action, error)
            return None
    found = answer(response if isinstance(response, dict) else None)
    if found is None:
        _LOGGER.warning("CAMERA_AUTONOTIFY LLM Vision %s gave no answer as asked: %s", action, response)
    return found


async def async_describe_review(
    hass: HomeAssistant,
    chosen: Processor,
    camera: str,
    detections: tuple[str, ...],
    seen: str,
    context: Context,
) -> Answer | None:
    """A Frigate review, by its objects' clips, which LLM Vision fetches through the Frigate integration"""
    return await async_process(
        hass,
        chosen,
        VIDEO_ANALYZER,
        prompt(camera, seen, hass.config.language),
        context,
        event_id="\n".join(detections),
        max_frames=chosen.frames,
    )


async def async_describe_camera(
    hass: HomeAssistant, chosen: Processor, camera: str, entity_id: str, seen: str, context: Context
) -> Answer | None:
    """What a camera shows now, by its snapshot"""
    return await async_describe_images(hass, chosen, camera, [entity_id], seen, context)


async def async_describe_images(
    hass: HomeAssistant,
    chosen: Processor,
    camera: str,
    entity_ids: list[str],
    seen: str,
    context: Context,
) -> Answer | None:
    """What camera or image entities show, such as anpr2mqtt's images of a face and the whole scene"""
    return await async_process(
        hass, chosen, IMAGE_ANALYZER, prompt(camera, seen, hass.config.language), context, image_entity=entity_ids
    )


async def async_describe_stream(
    hass: HomeAssistant,
    chosen: Processor,
    camera: str,
    entity_id: str,
    seen: str,
    seconds: float,
    context: Context,
) -> Answer | None:
    """A few seconds of a camera's stream, as its clip, for a source with none of its own, such as an ONVIF camera"""
    return await async_process(
        hass,
        chosen,
        STREAM_ANALYZER,
        prompt(camera, seen, hass.config.language),
        context,
        image_entity=[entity_id],
        duration=seconds,
        max_frames=chosen.frames,
    )
