"""Vision analyzers, the processors of RFC 0016: what a source saw is sent to one, and its answer may update or
decide the notification. Each camera chooses an analyzer, for now one for each vision analysis service known, only
LLM Vision so far, as Global Settings sets it up, with its provider and model, and named as the service is. An
analyzer is offered in a camera's settings once its service is set up to answer, and sent to once it's installed,
since a camera's settings are read before every integration is loaded.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Any

from .const import (
    CONF_VISION_ANALYZER,
    CONF_VISION_CLIP_SECONDS,
    CONF_VISION_FLOW,
    CONF_VISION_WAIT,
    DEFAULT_VISION_CLIP_SECONDS,
    DEFAULT_VISION_WAIT,
    LLMVISION_DOMAIN,
    VISION_FLOW_AFTER,
    VISION_FLOW_CLIP,
    VISION_FLOW_IMAGE,
    VISION_FLOW_NONE,
    VISION_LLMVISION,
    VISION_SERVICES,
)
from .llmvision import providers

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Mapping

    from homeassistant.core import HomeAssistant

    from .llmvision import Answer

    Analysis = Callable[[], Awaitable[Answer | None]]

# each known service's integration
DOMAINS: dict[str, str] = {VISION_LLMVISION: LLMVISION_DOMAIN}


def offered(hass: HomeAssistant) -> list[str]:
    """The analyzers whose services are set up to answer, in the order known, for a camera to choose from"""
    return [service for service in VISION_SERVICES if service != VISION_LLMVISION or providers(hass)]


def installed(hass: HomeAssistant) -> list[str]:
    """The analyzers whose services are installed, set up yet or not"""
    return [service for service in VISION_SERVICES if hass.config_entries.async_entries(DOMAINS[service])]


def chosen(hass: HomeAssistant, options: Mapping[str, Any]) -> str | None:
    """The analyzer a camera sends to: the one chosen while its service is installed, or with none chosen, the first
    installed. One chosen and since removed isn't swapped for another, which may cost more or send elsewhere"""
    found = installed(hass)
    if (service := options.get(CONF_VISION_ANALYZER)) is not None:
        return service if service in found else None
    return found[0] if found else None


def clip_seconds(options: Mapping[str, Any]) -> float:
    """How many seconds of a camera's stream are recorded for its clip, where it has none of its own"""
    return float(options.get(CONF_VISION_CLIP_SECONDS) or DEFAULT_VISION_CLIP_SECONDS)


def flow(options: Mapping[str, Any], default: str) -> tuple[str, float]:
    """How an event goes through its analyzer, of the four, as chosen or else the source's own default, and how long
    its notification waits for an analysis before it"""
    chosen = options.get(CONF_VISION_FLOW) or default
    return chosen, float(options.get(CONF_VISION_WAIT) or DEFAULT_VISION_WAIT)


async def async_run_flow(
    chosen: str,
    wait: float,
    notify: Callable[[Answer | None], Awaitable[None]],
    image: Analysis | None,
    clip: Analysis | None,
    gate: bool,
) -> None:
    """An event that isn't a Frigate review, notified by the flow chosen: as it is, not analysed, or as it is, then
    updated by the analysis of its image, or held for the analysis of its image or clip, at most for the wait, and
    notified as it says. A notification is never lost to the analyzer: late, it's sent as it is, and the analysis
    follows as an update, and failing, or with no image or clip to analyse, it's sent as it is. Where the analyzer
    says nothing happened, it's not notified, if the analysis gates it, such as an ONVIF camera's own noisy
    detection, or else sent as it is, where the source has already said something happened, as anpr2mqtt has. The
    same `notify` sends both, as an update takes the place of the first by its tag"""
    analyse = {VISION_FLOW_IMAGE: image, VISION_FLOW_CLIP: clip, VISION_FLOW_AFTER: image}.get(chosen)
    if chosen == VISION_FLOW_NONE or analyse is None:
        await notify(None)
        return
    if chosen == VISION_FLOW_AFTER:
        await notify(None)
        if (found := await analyse()) is not None and found.activity:
            await notify(found)
        return
    task = asyncio.ensure_future(analyse())
    try:
        found = await asyncio.wait_for(asyncio.shield(task), wait)
    except TimeoutError:
        await notify(None)
        if (found := await task) is not None and found.activity:
            await notify(found)
        return
    if found is None or (not found.activity and not gate):
        await notify(None)
    elif found.activity:
        await notify(found)
