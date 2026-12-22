"""Vision analyzers, the processors of RFC 0016: what a source saw is sent to one, and its answer may update or
decide the notification. Each analyzer is an entry of its own, of a vision analysis service, so far only LLM Vision,
and of one kind, an image analyzer, sent a snapshot, or a video analyzer, sent a clip, with the service's own
settings, such as LLM Vision's provider and model. Each camera chooses one by its entry, or with none chosen, the
first of the kind its source takes by default. An analyzer is offered in a camera's settings once its service is set
up to answer, and sent to while its entry is there and enabled, since a camera's settings are read before every
integration is loaded.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from homeassistant.config_entries import SIGNAL_CONFIG_ENTRY_CHANGED, ConfigEntryChange
from homeassistant.const import CONF_TYPE
from homeassistant.core import CALLBACK_TYPE, Context, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect, async_dispatcher_send
from homeassistant.util import dt as dt_util

from .const import (
    ANALYZER_TYPES,
    CONF_ANALYZER_SERVICE,
    CONF_VISION_ANALYZER,
    CONF_VISION_CLIP_SECONDS,
    CONF_VISION_FLOW,
    CONF_VISION_WAIT,
    DEFAULT_VISION_CLIP_SECONDS,
    DEFAULT_VISION_WAIT,
    DOMAIN,
    TYPE_IMAGE_ANALYZER,
    TYPE_VIDEO_ANALYZER,
    VISION_FLOW_AFTER,
    VISION_FLOW_NONE,
    VISION_FLOW_WAIT,
    VISION_FLOWS,
    VISION_FLOWS_BEFORE,
    VISION_LLMVISION,
    VISION_SERVICES,
)
from .llmvision import Processor, async_describe_images, async_describe_stream, processor, providers

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Mapping
    from datetime import datetime

    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant

    from .llmvision import Answer

    Analysis = Callable[[], Awaitable[Answer | None]]

# the kind of analyzer each source takes where its camera chooses none: a Frigate review's clip, as LLM Vision was
# first sent, and an ONVIF or anpr2mqtt camera's snapshot, quicker than recording its stream
FRIGATE_ANALYZER = TYPE_VIDEO_ANALYZER
EVENTS_ANALYZER = TYPE_IMAGE_ANALYZER


@dataclass(frozen=True)
class Analyzer:
    """An analyzer as its entry sets it up: its kind, and its service's settings, with, for a video analyzer, how many
    seconds of a camera's stream make a clip, for a source with none of its own"""

    entry_id: str
    kind: str
    processor: Processor
    clip_seconds: float = DEFAULT_VISION_CLIP_SECONDS
    title: str = ""

    @property
    def video(self) -> bool:
        return self.kind == TYPE_VIDEO_ANALYZER


def analyzer_entries(hass: HomeAssistant) -> list[ConfigEntry]:
    """Every analyzer's entry that isn't disabled, image analyzers first"""
    entries = [
        entry
        for entry in hass.config_entries.async_entries(DOMAIN, include_ignore=False, include_disabled=False)
        if entry.data.get(CONF_TYPE) in ANALYZER_TYPES
    ]
    return sorted(entries, key=lambda entry: ANALYZER_TYPES.index(entry.data[CONF_TYPE]))


def ready(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Whether an analyzer's service is set up to answer, LLM Vision with a provider"""
    return entry.data.get(CONF_ANALYZER_SERVICE, VISION_LLMVISION) != VISION_LLMVISION or bool(providers(hass))


def offered(hass: HomeAssistant) -> list[ConfigEntry]:
    """The analyzers whose services are set up to answer, for a camera to choose from"""
    return [entry for entry in analyzer_entries(hass) if ready(hass, entry)]


def chosen_entry(hass: HomeAssistant, options: Mapping[str, Any], default_kind: str) -> ConfigEntry | None:
    """The analyzer's entry a camera sends to: the one chosen while it's there and enabled, or with none chosen, the
    first of the kind its source takes by default, or of the kind its flow of 1.4.0-beta8 said. One chosen and since
    removed or disabled isn't swapped for another, which may cost more or send elsewhere. A service's name, as
    1.4.0-beta8 chose one, is none chosen"""
    entries = analyzer_entries(hass)
    wanted = options.get(CONF_VISION_ANALYZER)
    if wanted and wanted not in VISION_SERVICES:
        return next((entry for entry in entries if entry.entry_id == wanted), None)
    kind = VISION_FLOWS_BEFORE.get(str(options.get(CONF_VISION_FLOW)), default_kind)
    return next((entry for entry in entries if entry.data[CONF_TYPE] == kind), None)


def analyzer(entry: ConfigEntry, hass: HomeAssistant) -> Analyzer | None:
    """An analyzer by its entry, where its service is set up to answer"""
    found = processor(hass, entry.options)
    if found is None:
        return None
    seconds = float(entry.options.get(CONF_VISION_CLIP_SECONDS) or DEFAULT_VISION_CLIP_SECONDS)
    return Analyzer(entry.entry_id, entry.data[CONF_TYPE], found, seconds, entry.title)


def chosen(hass: HomeAssistant, options: Mapping[str, Any], default_kind: str) -> Analyzer | None:
    """The analyzer a camera sends to, as its entry now sets it up, where its service can answer"""
    entry = chosen_entry(hass, options, default_kind)
    return analyzer(entry, hass) if entry is not None else None


def flow(options: Mapping[str, Any], default: str) -> tuple[str, float]:
    """How an event goes through its analyzer, of the three, as chosen or else the source's own default, either flow
    of 1.4.0-beta8 that held the notification for its image or clip being held for the analysis, and how long its
    notification waits for an analysis before it"""
    chosen = str(options.get(CONF_VISION_FLOW) or default)
    if chosen in VISION_FLOWS_BEFORE:
        chosen = VISION_FLOW_WAIT
    if chosen not in VISION_FLOWS:
        chosen = default
    return chosen, float(options.get(CONF_VISION_WAIT) or DEFAULT_VISION_WAIT)


@callback
def async_on_analyzers_changed(hass: HomeAssistant, changed: Callable[[], None]) -> CALLBACK_TYPE:
    """Called whenever an analyzer is added, disabled, enabled or deleted, one often being added, such as when LLM
    Vision is first found, only after the cameras are set up, returning what stops it"""

    @callback
    def config_entry_changed(_change: ConfigEntryChange, entry: ConfigEntry) -> None:
        if entry.domain == DOMAIN and entry.data.get(CONF_TYPE) in ANALYZER_TYPES:
            changed()

    return async_dispatcher_connect(hass, SIGNAL_CONFIG_ENTRY_CHANGED, config_entry_changed)


# sent with each analysis once it's over, for its camera's Last analysis sensor
SIGNAL_ANALYSED = f"{DOMAIN}_analysed_{{}}"
RESULT_DESCRIBED = "described"
RESULT_NOTHING = "nothing_happened"
RESULT_FAILED = "failed"
RESULTS = (RESULT_DESCRIBED, RESULT_NOTHING, RESULT_FAILED)
# by the threat level's number
THREAT_LEVELS = ("normal", "suspicious", "critical")


@dataclass(frozen=True)
class Analysed:
    """An analysis that's over, whether or not anything was notified by it: when, by which analyzer, in how many
    seconds, and what it said, nothing where it failed, in the context its analyzer was called with"""

    when: datetime
    analyzer: str
    seconds: float
    answer: Answer | None
    context: Context

    @property
    def result(self) -> str:
        if self.answer is None:
            return RESULT_FAILED
        return RESULT_DESCRIBED if self.answer.activity else RESULT_NOTHING


async def async_analyse(
    hass: HomeAssistant, entry_id: str, chosen: Analyzer, asked: Awaitable[Answer | None], context: Context
) -> Answer | None:
    """An analyzer's answer for a camera's entry, by whichever call it takes, told to its Last analysis sensor, with
    the context the call was given"""
    started = time.monotonic()
    found = await asked
    async_dispatcher_send(
        hass,
        SIGNAL_ANALYSED.format(entry_id),
        Analysed(dt_util.utcnow(), chosen.title, time.monotonic() - started, found, context),
    )
    return found


def analysis(
    hass: HomeAssistant,
    entry_id: str,
    chosen: Analyzer | None,
    where: str,
    images: list[str],
    stream: str | None,
    seen: str,
    event: Context,
) -> Analysis | None:
    """What a source that isn't Frigate sends its analyzer, by its kind: the images of what it saw, such as a
    camera's snapshot or anpr2mqtt's images of a plate and the scene, or a few seconds of the camera's stream. None
    where there's no analyzer, or nothing of the kind to send. Called in a context of its own, as a child of the
    event's"""
    if chosen is None:
        return None
    context = Context(parent_id=event.id)
    if chosen.video:
        if not stream:
            return None
        camera = stream

        async def clip() -> Answer | None:
            return await async_analyse(
                hass,
                entry_id,
                chosen,
                async_describe_stream(hass, chosen.processor, where, camera, seen, chosen.clip_seconds, context),
                context,
            )

        return clip
    if not images:
        return None
    shown = list(images)

    async def image() -> Answer | None:
        return await async_analyse(
            hass,
            entry_id,
            chosen,
            async_describe_images(hass, chosen.processor, where, shown, seen, context),
            context,
        )

    return image


async def async_run_flow(
    chosen: str,
    wait: float,
    notify: Callable[[Answer | None, bool], Awaitable[None]],
    analyse: Analysis | None,
    gate: bool,
) -> None:
    """An event that isn't a Frigate review, notified by the flow chosen: as it is, not analysed, or as it is, then
    updated by its analysis, or held for its analysis, at most for the wait, and notified as it says. A notification
    is never lost to the analyzer: late, it's sent as it is, and the analysis follows as an update, and failing, or
    with nothing to analyse, it's sent as it is. Where the analyzer says nothing happened, it's not notified, if the
    analysis gates it, such as an ONVIF camera's own noisy detection, or else sent as it is, where the source has
    already said something happened, as anpr2mqtt has. The same `notify` sends both, told whether it's an update,
    which takes the place of the first by its tag"""
    if chosen == VISION_FLOW_NONE or analyse is None:
        await notify(None, False)
        return
    if chosen == VISION_FLOW_AFTER:
        await notify(None, False)
        if (found := await analyse()) is not None and found.activity:
            await notify(found, True)
        return
    task = asyncio.ensure_future(analyse())
    try:
        found = await asyncio.wait_for(asyncio.shield(task), wait)
    except TimeoutError:
        await notify(None, False)
        if (found := await task) is not None and found.activity:
            await notify(found, True)
        return
    if found is None or (not found.activity and not gate):
        await notify(None, False)
    elif found.activity:
        await notify(found, False)
