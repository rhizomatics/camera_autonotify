"""An ONVIF camera's own events, such as motion, a person or a line crossed, by the entities Home Assistant's ONVIF
integration makes of them, each a `binary_sensor`, on while it lasts, or an `event`, which only fires

A camera's own detection is often noisy or unreliable without something like Frigate behind it, so though each camera
is offered as discovered, none of its events is chosen to begin with, and only those chosen are notified.

The same camera is often in Frigate too, with ONVIF for a dashboard, or for what only the camera's hardware knows, such
as a doorbell's button. Frigate's camera, where it has the same name, is then the one whose image is notified, so that
Supernotify's camera snooze covers both, and the camera going offline is left to Frigate's own notification of it.

What an event is comes from its ONVIF topic, in the entity's unique id, so it's said in Home Assistant's language,
whatever the entity is called, unless it's been given a name by the user, which is then what's said. An event straight
after another the same isn't notified again within the quiet period.
"""

from __future__ import annotations

import logging
import time
from typing import TYPE_CHECKING, Any

from homeassistant.const import CONF_TYPE, STATE_OFF, STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import CALLBACK_TYPE, Context, Event, EventStateChangedData, HomeAssistant, State, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_call_later, async_track_state_change_event
from homeassistant.util import slugify

from .anpr import find_linked_camera, frigate_camera
from .const import (
    CONF_CAMERA_ENTITY,
    CONF_ONVIF_EVENTS,
    CONF_ONVIF_LLMVISION_EVENTS,
    CONF_PRIORITY,
    CONF_QUIET_PERIOD,
    CONF_SCENARIOS,
    CONF_SOURCE_ENTRY_ID,
    CONF_SOURCE_NAME,
    CONF_STATUS_CHECK,
    DEFAULT_ONVIF_QUIET_PERIOD,
    DEFAULT_ONVIF_VISION_FLOW,
    DOMAIN,
    TYPE_CAMERA,
)
from .discovery import BINARY_SENSOR_DOMAIN, CAMERA_DOMAIN, event_entities
from .entries import entry_name, global_settings
from .frigate import camera_has_video, frigate_coordinator
from .health import HealthSettings
from .llmvision import Answer, raised
from .notifier import async_notify_message
from .texts import (
    ANPR_TITLE,
    CAMERA_DOWN_TITLE,
    CAMERA_UP_TITLE,
    ONVIF_DOWN,
    ONVIF_EVENTS,
    ONVIF_UP,
    async_load_texts,
    text,
)
from .vision import EVENTS_ANALYZER, analysis, async_run_flow, flow
from .vision import chosen as vision_analyzer

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry


_LOGGER = logging.getLogger(__name__)

DEFAULT_PRIORITY = "medium"
# the priority of what LLM Vision finds, by its threat level, never below the camera's own
MOTION = "motion"
# what an event is, by what its entity's unique id has, `{camera}_{topic}_{source and rule}`, as the onvif_parsers
# library of Home Assistant's ONVIF integration makes it. First by the ends some makers' have, several kinds sharing
# one topic, then by the topic
KINDS_BY_END: dict[str, str] = {
    "_IsPeople": "person",
    "_IsVehicle": "vehicle",
    "_IsPet": "pet",
    "_IsPackageDeliver": "package_delivered",
    "_IsPackagePickup": "package_collected",
    "_IsLineCross": "line_crossed",
    "_IsTamper": "tamper",
    "_IsIntrusion": "intrusion",
    "_HUMAN_DETECTION_ALARM": "person",
    "_CAR_DETECTION_ALARM": "vehicle",
    "_SOUND_DETECTION_ALARM": "sound",
}
# kinds of event a model can add nothing to, being exactly what they say, so not sent to LLM Vision
NOT_PROCESSED = frozenset({"digital_input", "relay", "storage_failure", "recording"})
OBJECT_TOPIC = "_tns1:RuleEngine/ObjectDetection/Object_"
KINDS_BY_OBJECT: dict[str, str] = {"_Human": "person", "_Vehicle": "vehicle", "_Pet": "pet"}
KINDS_BY_TOPIC: dict[str, str] = {
    "VideoSource/MotionAlarm": MOTION,
    "Device/Trigger/tnshik:AlarmIn": MOTION,
    "RuleEngine/FieldDetector/ObjectsInside": MOTION,
    "RuleEngine/CellMotionDetector/Motion": MOTION,
    "RuleEngine/MotionRegionDetector/Motion": MOTION,
    "RuleEngine/tnsajax:MotionDetector/Detection": MOTION,
    "RuleEngine/tnsajax:PirMotionDetector/Detection": MOTION,
    "UserAlarm/IVA/HumanShapeDetect": "person",
    "RuleEngine/MyRuleDetector/PeopleDetect": "person",
    "RuleEngine/MyRuleDetector/VehicleDetect": "vehicle",
    "RuleEngine/MyRuleDetector/DogCatDetect": "pet",
    "RuleEngine/MyRuleDetector/FaceDetect": "face",
    "RuleEngine/MyRuleDetector/Visitor": "visitor",
    "RuleEngine/tnsajax:RingDetector/Detection": "visitor",
    "RuleEngine/MyRuleDetector/Package": "package",
    "RuleEngine/LineDetector/Crossed": "line_crossed",
    "RuleEngine/TamperDetector/Tamper": "tamper",
    "AudioAnalytics/Audio/DetectedSound": "sound",
    "VideoSource/GlobalSceneChange/": "scene_change",
    "VideoSource/ImageTooBlurry/": "too_blurry",
    "VideoSource/ImageTooDark/": "too_dark",
    "VideoSource/ImageTooBright/": "too_bright",
    "Device/HardwareFailure/StorageFailure": "storage_failure",
    "Device/Trigger/DigitalInput": "digital_input",
    "Device/Trigger/Relay": "relay",
    "RecordingConfig/JobState": "recording",
}


def kind_of(unique_id: str) -> str | None:
    """What an event is, by its entity's unique id, or nothing for one not known here, notified by its name"""
    for end, kind in (KINDS_BY_END | (KINDS_BY_OBJECT if OBJECT_TOPIC in unique_id else {})).items():
        if unique_id.endswith(end):
            return kind
    return next((kind for topic, kind in KINDS_BY_TOPIC.items() if f"_tns1:{topic}" in unique_id), None)


@callback
def own_camera(hass: HomeAssistant, source_entry_id: str) -> str | None:
    """The ONVIF camera's own camera entity, the first of its streams that's enabled"""
    entities = er.async_entries_for_config_entry(er.async_get(hass), source_entry_id)
    return next((e.entity_id for e in entities if e.domain == CAMERA_DOMAIN and e.disabled_by is None), None)


@callback
def linked_camera(hass: HomeAssistant, entry: ConfigEntry) -> str | None:
    """The same camera in a primary integration, such as Frigate, by its name alone, since another camera in the same
    area may only be by ONVIF"""
    return find_linked_camera(hass, None, {}, entry.data[CONF_SOURCE_NAME])


@callback
def auto_camera(hass: HomeAssistant, entry: ConfigEntry) -> str | None:
    """The camera whose image is notified when none is chosen: the same camera in Frigate, or else the ONVIF camera's
    own"""
    return linked_camera(hass, entry) or own_camera(hass, entry.data[CONF_SOURCE_ENTRY_ID])


def is_new(old: State | None, new: State | None) -> bool:
    """Whether a change of an event's entity is the event happening, rather than its state as it was coming back, as
    Home Assistant starts or the camera reconnects"""
    if old is None or new is None or old.state == STATE_UNAVAILABLE:
        return False
    if new.domain == BINARY_SENSOR_DOMAIN:
        return old.state == STATE_OFF and new.state == STATE_ON
    return new.state not in (STATE_UNKNOWN, STATE_UNAVAILABLE, old.state)


class OnvifWatcher:
    """The events chosen of one ONVIF camera, and whether it's reachable"""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.source_entry_id: str = entry.data[CONF_SOURCE_ENTRY_ID]
        # the unique id of each event's entity, by its entity id, those notified and those sent to LLM Vision
        self.entities: dict[str, str] = {}
        self.processed: set[str] = set()
        # when each was last notified, every kind of motion as one, a camera often reporting the same by several
        self._notified: dict[str, float] = {}
        self._stop: list[CALLBACK_TYPE] = []
        self._down_check: CALLBACK_TYPE | None = None
        self._down_notified = False

    @callback
    def async_start(self) -> CALLBACK_TYPE:
        found = event_entities(self.hass, self.source_entry_id)
        notified = list(self.entry.options.get(CONF_ONVIF_EVENTS) or [])
        sent = [e for e in self.entry.options.get(CONF_ONVIF_LLMVISION_EVENTS) or [] if e not in notified]
        for unique_id in [*notified, *sent]:
            if unique_id in found:
                self.entities[found[unique_id].entity_id] = unique_id
                if unique_id in sent:
                    self.processed.add(found[unique_id].entity_id)
            else:
                _LOGGER.warning(
                    "CAMERA_AUTONOTIFY No enabled ONVIF entity for event %s of %s", unique_id, self.entry.title
                )
        if self.entities:
            self._stop.append(async_track_state_change_event(self.hass, list(self.entities), self._changed))
            self._health()
        return self.async_stop

    @callback
    def async_stop(self) -> None:
        for stop in self._stop:
            stop()
        self._stop.clear()
        self._cancel_down_check()

    @callback
    def _changed(self, event: Event[EventStateChangedData]) -> None:
        self._health()
        entity_id = event.data["entity_id"]
        if not is_new(event.data["old_state"], event.data["new_state"]) or self.quiet(self.entities[entity_id]):
            return
        if entity_id in self.processed:
            self.entry.async_create_background_task(
                self.hass, self.async_process(entity_id), f"{DOMAIN} onvif llmvision {entity_id}"
            )
            return
        self.entry.async_create_background_task(
            self.hass, self.async_notify(entity_id), f"{DOMAIN} onvif event {entity_id}"
        )

    def quiet(self, unique_id: str) -> bool:
        """Whether the same was notified within the quiet period, and if not, it's now"""
        key = MOTION if kind_of(unique_id) == MOTION else unique_id
        now = time.monotonic()
        last = self._notified.get(key)
        period = float(self.entry.options.get(CONF_QUIET_PERIOD, DEFAULT_ONVIF_QUIET_PERIOD))
        if last is not None and now - last < period:
            return True
        self._notified[key] = now
        return False

    @property
    def camera(self) -> str | None:
        """The camera whose image is notified, as chosen, or else the same camera in Frigate, or the ONVIF camera's
        own"""
        return self.entry.options.get(CONF_CAMERA_ENTITY) or auto_camera(self.hass, self.entry)

    @property
    def notified_by_frigate(self) -> bool:
        """Whether Frigate has no video from the same camera either, and its own entry here notifies that, so it's
        not notified twice. With video still in Frigate, only ONVIF is down, which nothing else would say"""
        if (found := frigate_camera(self.hass, linked_camera(self.hass, self.entry))) is None:
            return False
        source_entry_id, name = found
        coordinator = frigate_coordinator(self.hass, source_entry_id)
        if coordinator is None or camera_has_video(coordinator.data, name) is not False:
            return False
        return any(
            entry.data.get(CONF_TYPE) == TYPE_CAMERA
            and entry.data.get(CONF_SOURCE_ENTRY_ID) == source_entry_id
            and entry.data.get(CONF_SOURCE_NAME) == name
            and entry.options.get(CONF_STATUS_CHECK, True)
            for entry in self.hass.config_entries.async_entries(DOMAIN, include_ignore=False, include_disabled=False)
        )

    def said(self, entity_id: str) -> str:
        """What it was: the name the user gave its entity, or what the event is, or else the entity's own name"""
        entity = er.async_get(self.hass).async_get(entity_id)
        if entity is not None and entity.name:
            return entity.name
        if kind := kind_of(self.entities[entity_id]):
            return text(self.hass, ONVIF_EVENTS[kind])
        return (entity.original_name if entity is not None else None) or entity_id

    async def async_process(self, entity_id: str) -> None:
        """An event chosen to be analysed, by the flow chosen for the camera, its snapshot or a few seconds of its
        stream sent to its analyzer, by the analyzer's kind, and notified as it says, at a priority raised by its
        threat level, or not at all where it says nothing happened before it's notified. Notified as it is where it
        can't be analysed, such as with its analyzer disabled"""
        chosen = vision_analyzer(self.hass, self.entry.options, EVENTS_ANALYZER)
        camera = self.camera
        await async_load_texts(self.hass)
        seen = f"The camera itself reported: {self.said(entity_id)}."
        name = entry_name(self.entry)

        context = Context()

        async def notify(found: Answer | None, update: bool) -> None:
            if found is None:
                await self.async_notify(entity_id, context=context)
                return
            summary = found.summary
            own = str(self.entry.options.get(CONF_PRIORITY, DEFAULT_PRIORITY))
            await self.async_notify(
                entity_id,
                title=summary.title,
                message=summary.short_summary,
                priority=raised(own, summary),
                update=update,
                context=Context(parent_id=context.id) if update else context,
            )

        camera_ = [camera] if camera else []
        analyse = analysis(self.hass, self.entry.entry_id, chosen, name, camera_, camera, seen, context)
        how, wait = flow(self.entry.options, DEFAULT_ONVIF_VISION_FLOW)
        await async_run_flow(how, wait, notify, analyse, gate=True)

    async def async_notify(
        self,
        entity_id: str,
        title: str | None = None,
        message: str = "",
        priority: str | None = None,
        update: bool = False,
        context: Context | None = None,
    ) -> None:
        await async_load_texts(self.hass)
        extra: dict[str, Any] = {
            "extra_data": {
                "mobile_push_notification_tag": f"onvif_{self.entry.entry_id}_{slugify(self.entities[entity_id])}",
                "group": f"onvif_{self.entry.entry_id}",
            }
        }
        if camera := self.camera:
            # its image by Supernotify, whose camera snooze covers it too
            extra["media"] = {"camera_entity_id": camera}
        if scenarios := self.entry.options.get(CONF_SCENARIOS):
            extra["apply_scenarios"] = list(scenarios)
        await async_notify_message(
            self.hass,
            title or text(self.hass, ANPR_TITLE, vehicle=self.said(entity_id), where=entry_name(self.entry)),
            message,
            priority or str(self.entry.options.get(CONF_PRIORITY, DEFAULT_PRIORITY)),
            extra["extra_data"]["mobile_push_notification_tag"],
            self.entry.options,
            extra,
            entry_id=None if update else self.entry.entry_id,
            context=context,
        )

    @property
    def unavailable(self) -> bool:
        """Whether the camera can't be reached, every entity of an ONVIF camera being unavailable together"""
        states = [self.hass.states.get(entity_id) for entity_id in self.entities]
        return all(state is not None and state.state == STATE_UNAVAILABLE for state in states)

    def _cancel_down_check(self) -> None:
        if self._down_check:
            self._down_check()
            self._down_check = None

    @callback
    def _health(self) -> None:
        """Offline once unavailable for as long as a Frigate server's retries take, by the global health check
        settings, as anpr2mqtt is, and back as soon as it isn't"""
        if not self.entry.options.get(CONF_STATUS_CHECK, True):
            return
        if not self.unavailable:
            self._cancel_down_check()
            if self._down_notified:
                self._down_notified = False
                self._notify_health(CAMERA_UP_TITLE, ONVIF_UP, "medium")
        elif self._down_check is None and not self._down_notified:
            settings = global_settings(self.hass)
            health = HealthSettings.from_options(settings.options if settings else {})
            if health.enabled:
                self._down_check = async_call_later(self.hass, health.interval * (health.retries + 1), self._still_down)

    @callback
    def _still_down(self, _now: object) -> None:
        self._down_check = None
        if self.unavailable and not self.notified_by_frigate:
            self._down_notified = True
            self._notify_health(CAMERA_DOWN_TITLE, ONVIF_DOWN, "high")

    def _notify_health(self, title: str, message: str, priority: str) -> None:
        async def notify() -> None:
            await async_load_texts(self.hass)
            name = entry_name(self.entry)
            await async_notify_message(
                self.hass,
                text(self.hass, title, camera=name),
                text(self.hass, message, camera=name),
                priority,
                f"{DOMAIN}_onvif_health_{self.entry.entry_id}",
                self.entry.options,
            )

        self.entry.async_create_background_task(self.hass, notify(), f"{DOMAIN} onvif health")
