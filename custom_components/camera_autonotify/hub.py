"""Reviews, tracked objects and object descriptions from Frigate over MQTT, one subscription to each for each topic prefix, shared by
the entries that need them, and each entry's watcher, which times what its tracker holds back and sends what it
decides"""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, Any

from homeassistant.components import mqtt
from homeassistant.const import CONF_TYPE
from homeassistant.core import CALLBACK_TYPE, Context, HomeAssistant, callback
from homeassistant.helpers.event import async_call_later

from .const import (
    CONF_LLMVISION_SEND,
    CONF_SOURCE_ENTRY_ID,
    CONF_SOURCE_NAME,
    CONF_SUMMARIES,
    DOMAIN,
    LLMVISION_SEND_ALERTS,
    LLMVISION_SEND_ALL,
    LLMVISION_SEND_AUTO,
    TYPE_VIDEO_ANALYZER,
    TYPE_ZONE,
    VISION_FLOW_AFTER,
    VISION_FLOW_NONE,
    VISION_FLOW_WAIT,
)
from .entries import entry_name
from .facts import FactStore
from .frigate import (
    camera_entity_id,
    fact_stores,
    frigate_config,
    genai_features,
    genai_reviews_seen,
    review_severity,
)
from .llmvision import Answer, async_describe_camera, async_describe_review
from .notifier import Notifier
from .tracker import SEVERITY_ALERT, SEVERITY_DETECTION, TYPE_GENAI, Decision, Review, ReviewTracker, Settings, Wait
from .vision import FRIGATE_ANALYZER, async_analyse, async_on_analyzers_changed, chosen, chosen_entry, flow

if TYPE_CHECKING:
    from collections.abc import Callable
    from datetime import datetime

    from homeassistant.components.mqtt import ReceiveMessage
    from homeassistant.config_entries import ConfigEntry

    from .vision import Analyzer

_LOGGER = logging.getLogger(__name__)

REVIEWS_TOPIC = "{prefix}/reviews"
# where Frigate sends what it adds to a tracked object: GenAI descriptions, faces, plates and classification
OBJECT_UPDATES_TOPIC = "{prefix}/tracked_object_update"
# the tracked objects themselves, and each camera's state classification, kept as facts for notifications
EVENTS_TOPIC = "{prefix}/events"
STATES_TOPIC = "{prefix}/+/classification/+"
DATA_HUBS = "hubs"


class ReviewWatcher:
    """The reviews of one camera's or zone's entry"""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        settings = Settings.from_options(entry.options)
        name = entry.data[CONF_SOURCE_NAME]
        source_entry_id = entry.data.get(CONF_SOURCE_ENTRY_ID)
        settings = self._with_analyzer(settings)

        def severity(camera: str, label: str, zones: tuple[str, ...]) -> str | None:
            # by Frigate's config as it now is
            return (
                review_severity(frigate_config(hass, source_entry_id), camera, label, zones)
                if source_entry_id
                else None
            )

        if entry.data.get(CONF_TYPE) == TYPE_ZONE:
            self.tracker = ReviewTracker(settings, zone=name, severity=severity)
        else:
            self.tracker = ReviewTracker(settings, camera=name, severity=severity)
        self.notifier = Notifier(hass, entry)
        # each review's notifications and analyses tied together, the later ones as children of the first
        self._contexts: dict[str, Context] = {}
        self._timers: dict[str, CALLBACK_TYPE] = {}

    def _with_analyzer(self, settings: Settings) -> Settings:
        """The settings with what's sent to the camera's analyzer, by the analyzers there now are"""
        how, wait = flow(self.entry.options, VISION_FLOW_AFTER)
        analyzer = chosen_entry(self.hass, self.entry.options, FRIGATE_ANALYZER)
        return replace(
            settings,
            processed=processed_severities(self.hass, self.entry),
            vision_flow=how,
            vision_wait=wait,
            vision_video=analyzer is None or analyzer.data[CONF_TYPE] == TYPE_VIDEO_ANALYZER,
        )

    @callback
    def async_follow_analyzers(self) -> CALLBACK_TYPE:
        """Keep to the analyzers there are, not only those there were at first, returning what stops it"""

        @callback
        def changed() -> None:
            self.tracker.settings = self._with_analyzer(self.tracker.settings)

        return async_on_analyzers_changed(self.hass, changed)

    @callback
    def async_review(self, payload: str | bytes | bytearray) -> None:
        try:
            outcome = self.tracker.on_message(payload, time.time())
        except ValueError, KeyError, TypeError:
            _LOGGER.warning("CAMERA_AUTONOTIFY Review not understood: %s", payload)
            return
        self._act(outcome)

    @callback
    def async_object_update(self, payload: str | bytes | bytearray) -> None:
        try:
            outcome = self.tracker.on_description(payload, time.time())
        except ValueError, KeyError, TypeError:
            _LOGGER.warning("CAMERA_AUTONOTIFY Object update not understood: %s", payload)
            return
        self._act(outcome)

    @callback
    def async_event(self, payload: dict[str, Any]) -> None:
        try:
            outcome = self.tracker.on_event(payload, time.time())
        except ValueError, KeyError, TypeError:
            _LOGGER.warning("CAMERA_AUTONOTIFY Event not understood: %s", payload)
            return
        self._act(outcome)

    @callback
    def async_stop(self) -> None:
        for cancel in self._timers.values():
            cancel()
        self._timers.clear()

    @property
    def reviews(self) -> list[str]:
        return self.tracker.tracked

    def _act(self, outcome: Decision | Wait | None) -> None:
        looks = self.tracker.take_to_look_at()
        for review in self.tracker.take_to_process():
            self.entry.async_create_background_task(
                self.hass, self._async_process(review, self._review_context(review)), f"{DOMAIN} llmvision {review.id}"
            )
        if isinstance(outcome, Wait):
            self._wait(outcome)
        elif isinstance(outcome, Decision):
            # an image analysed once notified only after, so its answer can't overtake the notification it updates
            self.entry.async_create_background_task(
                self.hass, self._async_notify(outcome, looks), f"{DOMAIN} notify {outcome.key}"
            )
            looks = []
        self._look_at(looks)
        # done with, once the tracker is, or an object's description notified by itself, once its time is up
        for key in set(self._contexts) - set(self.tracker.tracked) - set(self.tracker.described):
            del self._contexts[key]

    def _look_at(self, reviews: list[Review]) -> None:
        for review in reviews:
            self.entry.async_create_background_task(
                self.hass,
                self._async_look_at(review, self._review_context(review)),
                f"{DOMAIN} llmvision image {review.id}",
            )

    async def _async_notify(self, decision: Decision, looks: list[Review]) -> None:
        await self.notifier.async_notify(decision, self._context(decision.key))
        self._look_at(looks)

    async def _async_process(self, review: Review, context: Context) -> None:
        """A review's clips sent to its video analyzer, if it's still there, and its answer notified as a summary, or
        where the first notification is held for it, and it can't answer, that sent as it is"""
        if (chosen := self._analyzer()) is None:
            self._act(self.tracker.on_failed(review.id, time.time()))
            return
        name, seen = entry_name(self.entry), f"It saw: {review.label}."
        found = await async_analyse(
            self.hass,
            self.entry.entry_id,
            chosen,
            async_describe_review(self.hass, chosen.processor, name, review.detections, seen, context),
            context,
        )
        self._answered(review, found)

    async def _async_look_at(self, review: Review, context: Context) -> None:
        """A review's camera, as it is just as the review starts, or once it's notified, sent to its image analyzer,
        its first notification held for the answer, or the answer an update"""
        source_entry_id = self.entry.data.get(CONF_SOURCE_ENTRY_ID) or ""
        entity_id = camera_entity_id(self.hass, source_entry_id, review.camera)
        if (chosen := self._analyzer()) is None or entity_id is None:
            self._act(self.tracker.on_failed(review.id, time.time()))
            return
        name, seen = entry_name(self.entry), f"It saw: {review.label}."
        found = await async_analyse(
            self.hass,
            self.entry.entry_id,
            chosen,
            async_describe_camera(self.hass, chosen.processor, name, entity_id, seen, context),
            context,
        )
        self._answered(review, found)

    def _analyzer(self) -> Analyzer | None:
        return chosen(self.hass, self.entry.options, FRIGATE_ANALYZER)

    def _answered(self, review: Review, found: Answer | None) -> None:
        if found is None:
            self._act(self.tracker.on_failed(review.id, time.time()))
        else:
            self._act(self.tracker.on_processed(review.id, found.summary, found.activity, time.time()))

    def _wait(self, wait: Wait) -> None:
        if cancel := self._timers.pop(wait.review_id, None):
            cancel()

        @callback
        def due(now: datetime) -> None:
            self._timers.pop(wait.review_id, None)
            self._act(self.tracker.on_timer(wait.review_id, time.time()))

        self._timers[wait.review_id] = async_call_later(self.hass, max(0.0, wait.at - time.time()), due)

    def _review_context(self, review: Review) -> Context:
        """For an analysis of a review, tied to its notifications as they are to each other"""
        return self._context(self.tracker.key(review.id))

    def _context(self, review_id: str) -> Context:
        first = self._contexts.get(review_id)
        if first is None:
            first = self._contexts[review_id] = Context()
            return first
        return Context(parent_id=first.id)


def processed_severities(hass: HomeAssistant, entry: ConfigEntry) -> frozenset[str]:
    """The severities of a camera's or zone's reviews sent to its analyzer, where it has one: those chosen, or where
    none are, its alerts, unless Frigate's GenAI already summarises them and its summaries are used, or an analysis
    before the first notification is chosen. None where the reviews aren't to be analysed"""
    how, _ = flow(entry.options, VISION_FLOW_AFTER)
    if chosen_entry(hass, entry.options, FRIGATE_ANALYZER) is None or how == VISION_FLOW_NONE:
        return frozenset()
    send = entry.options.get(CONF_LLMVISION_SEND, LLMVISION_SEND_AUTO)
    if send == LLMVISION_SEND_AUTO and how == VISION_FLOW_WAIT:
        send = LLMVISION_SEND_ALERTS
    if send == LLMVISION_SEND_AUTO:
        name = entry.data[CONF_SOURCE_NAME]
        config = frigate_config(hass, entry.data.get(CONF_SOURCE_ENTRY_ID, ""))
        is_zone = entry.data.get(CONF_TYPE) == TYPE_ZONE
        summaries, _ = genai_features(config, zone=name) if is_zone else genai_features(config, camera=name)
        # Frigate's summaries made, but not used here, as good as none
        used = summaries and entry.options.get(CONF_SUMMARIES, True)
        send = LLMVISION_SEND_ALERTS if config is not None and not used else None
    if send == LLMVISION_SEND_ALERTS:
        return frozenset({SEVERITY_ALERT})
    if send == LLMVISION_SEND_ALL:
        return frozenset({SEVERITY_ALERT, SEVERITY_DETECTION})
    return frozenset()


@dataclass
class _Hub:
    unsubscribe: list[CALLBACK_TYPE]
    watchers: list[ReviewWatcher] = field(default_factory=list)


def _is_summary(payload: str | bytes | bytearray) -> bool:
    """Whether a review message is GenAI's summary of the review, read only when it might be"""
    text = payload.decode(errors="replace") if isinstance(payload, (bytes, bytearray)) else payload
    if TYPE_GENAI not in text:
        return False
    try:
        message = json.loads(text)
    except ValueError:
        return False
    return isinstance(message, dict) and message.get("type") == TYPE_GENAI


def _safely(
    handle: Callable[[Any, float], None], message: ReceiveMessage, parsed: dict[str, Any] | None = None
) -> None:
    """A message kept as facts, one not understood logged, and not passed on"""
    try:
        handle(parsed if parsed is not None else message.payload, time.time())
    except ValueError, KeyError, TypeError, AttributeError:
        _LOGGER.debug("CAMERA_AUTONOTIFY %s not understood: %s", message.topic, message.payload)


def _hubs(hass: HomeAssistant) -> dict[str, _Hub]:
    data: dict[str, Any] = hass.data.setdefault(DOMAIN, {})
    hubs: dict[str, _Hub] = data.setdefault(DATA_HUBS, {})
    return hubs


async def async_watch(hass: HomeAssistant, prefix: str, watcher: ReviewWatcher) -> CALLBACK_TYPE:
    """Start the watcher on the reviews of a Frigate server, returning what stops it"""
    hubs = _hubs(hass)
    hub = hubs.get(prefix)
    if hub is None:

        @callback
        def review(message: ReceiveMessage) -> None:
            if _is_summary(message.payload):
                # so the daily summary is sent, even where Frigate's config doesn't say it makes them
                genai_reviews_seen(hass)[prefix] = time.time()
            for each in list(hubs[prefix].watchers):
                each.async_review(message.payload)

        facts = fact_stores(hass).setdefault(prefix, FactStore())

        @callback
        def object_update(message: ReceiveMessage) -> None:
            _safely(facts.on_update, message)
            for each in list(hubs[prefix].watchers):
                each.async_object_update(message.payload)

        @callback
        def event(message: ReceiveMessage) -> None:
            # read once, for the facts and every watcher, there being many of these
            try:
                parsed = json.loads(message.payload)
            except ValueError:
                _LOGGER.debug("CAMERA_AUTONOTIFY %s not understood: %s", message.topic, message.payload)
                return
            if not isinstance(parsed, dict):
                return
            _safely(facts.on_event, message, parsed)
            for each in list(hubs[prefix].watchers):
                each.async_event(parsed)

        @callback
        def state(message: ReceiveMessage) -> None:
            # `{prefix}/{camera}/classification/{model}`, the prefix possibly of more than one level
            parts = message.topic.removeprefix(f"{prefix}/").split("/")
            payload = message.payload
            value = payload.decode(errors="replace") if isinstance(payload, (bytes, bytearray)) else str(payload)
            if len(parts) == 3:
                facts.on_state(parts[0], parts[2], value.strip())

        unsubscribe = [
            await mqtt.async_subscribe(hass, REVIEWS_TOPIC.format(prefix=prefix), review),
            await mqtt.async_subscribe(hass, OBJECT_UPDATES_TOPIC.format(prefix=prefix), object_update),
            await mqtt.async_subscribe(hass, EVENTS_TOPIC.format(prefix=prefix), event),
            await mqtt.async_subscribe(hass, STATES_TOPIC.format(prefix=prefix), state),
        ]
        # another entry may have subscribed while this one was waiting
        if (hub := hubs.get(prefix)) is None:
            hub = hubs[prefix] = _Hub(unsubscribe)
        else:
            for each in unsubscribe:
                each()
    hub.watchers.append(watcher)

    @callback
    def stop() -> None:
        watcher.async_stop()
        if watcher in hub.watchers:
            hub.watchers.remove(watcher)
        if not hub.watchers and hubs.get(prefix) is hub:
            for each in hub.unsubscribe:
                each()
            del hubs[prefix]
            fact_stores(hass).pop(prefix, None)

    return stop
