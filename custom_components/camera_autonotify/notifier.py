"""The notification for each decision of the tracker, through Supernotify, or a plain one without it"""

from __future__ import annotations

import logging
import time
from dataclasses import replace
from typing import TYPE_CHECKING, Any

from homeassistant.const import ATTR_ENTITY_ID, CONF_NAME, CONF_TYPE
from homeassistant.core import Context, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.util import dt as dt_util

from .actions import buttons
from .const import (
    CONF_CUSTOM_TARGET,
    CONF_DELIVERIES,
    CONF_GENAI_IMAGE,
    CONF_IMAGE,
    CONF_LATE_AFTER,
    CONF_LATE_PRIORITY,
    CONF_LATE_SAID_AFTER,
    CONF_LATE_SCENARIOS,
    CONF_OBJECT,
    CONF_OBJECT_NAMES,
    CONF_PLATE_IMAGE_BELOW,
    CONF_SOURCE_ENTRY_ID,
    CONF_SPEED_UNIT,
    CONF_TARGET,
    CONF_TARGETS,
    CONF_THREAT_PRIORITIES,
    DEFAULT_GENAI_IMAGE,
    DEFAULT_IMAGE,
    DEFAULT_LATE_AFTER,
    DEFAULT_LATE_SAID_AFTER,
    DEFAULT_PLATE_IMAGE_BELOW,
    DOMAIN,
    FRIGATE_DOMAIN,
    FRIGATE_EVENT,
    FRIGATE_REVIEW,
    GENAI_IMAGE_GLOBAL,
    IMAGE_PREVIEW,
    LATE_NO_DELIVERY,
    PRIORITIES,
    SUBENTRY_RULE,
    SUPERNOTIFY_DOMAIN,
    THREAT_PRIORITY_DEFAULTS,
    TYPE_ZONE,
    VEHICLE_OBJECTS,
)
from .entries import entry_name, global_settings
from .frigate import (
    camera_entity_id,
    camera_records,
    clean_snapshot_url,
    face_threshold,
    fact_store,
    frigate_config,
    hls_url,
    image_url,
    notifications_url,
    preferred_speed_unit,
    said_speed,
    snapshot_scale,
    snapshot_url,
    speed_unit,
)
from .rules import Outcome, Rule, apply_rules, rank
from .supernotify_api import fallback_urls, media_list, source, supernotify_available
from .texts import (
    ACTION_VIEW_SNAPSHOT,
    ENDED_AGO,
    FACT_FACE_UNKNOWN,
    FACT_SIGHTINGS,
    FACT_STATE,
    FACT_STATE_CHANGED,
    FACT_STATIONARY,
    FACT_UNUSUAL_TIME,
    FACT_VISITORS,
    HEADLINE,
    HEADLINE_ENDED,
    OBJECTS_JOINED,
    OBJECTS_NONE,
    PLATE_IMAGE,
    async_load_texts,
    said_duration,
    text,
)
from .tracker import Reason
from .vehicles import Vehicle, vehicle_outcome, vehicles

if TYPE_CHECKING:
    from collections.abc import Mapping

    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant

    from .tracker import Decision, Review

_LOGGER = logging.getLogger(__name__)

MOBILE_APP_PLATFORM = "mobile_app"
# by severity, an alert to be noticed and a detection not to interrupt, both left to Supernotify to map to each
# platform, as iOS's time sensitive or Android's high importance
PRIORITY_ALERT = "high"
PRIORITY_DETECTION = "medium"
# an update with alert once, no sound or interruption, iOS's passive
PRIORITY_SILENT = "low"
# the logos of a Frigate+ model, as its labels, by the name of the brand, rather than `Dpd` or `Royal mail`
BRAND_NAMES: dict[str, str] = {
    "amazon": "Amazon",
    "an_post": "An Post",
    "canada_post": "Canada Post",
    "dhl": "DHL",
    "dpd": "DPD",
    "fedex": "FedEx",
    "gls": "GLS",
    "nzpost": "NZ Post",
    "postnl": "PostNL",
    "postnord": "PostNord",
    "purolator": "Purolator",
    "royal_mail": "Royal Mail",
    "ups": "UPS",
    "usps": "USPS",
}
# between the facts said under the headline, plain, so it reads the same in every delivery
FACTS_SEPARATOR = " - "
# a camera's or zone's own entry on the integration's page, by its entry id
HELP_PATH = f"/config/integrations/integration/{DOMAIN}#config_entry="
SEVERITY_ALERT = "alert"


def _friendly(name: str) -> str:
    """A zone or camera as Frigate writes it, `Barn_Door`, as said in a notification"""
    return name.replace("_", " ").title()


@callback
def notification_rules(hass: HomeAssistant) -> list[Rule]:
    """The rules for every notification, the subentries of the discovery entry, read as each is sent so a change
    applies straight away"""
    if (entry := global_settings(hass)) is None:
        return []
    built = [
        Rule.from_data(subentry.title, subentry.data)
        for subentry in entry.subentries.values()
        if subentry.subentry_type == SUBENTRY_RULE
    ]
    return [rule for rule in built if rule is not None]


@callback
def object_names(hass: HomeAssistant) -> dict[str, str]:
    """What each of Frigate's objects is called in a notification, where the global settings give it a name, read as
    each is sent so a change applies straight away, and otherwise a delivery company's logo by its brand"""
    names: dict[str, str] = dict(BRAND_NAMES)
    if (entry := global_settings(hass)) is None:
        return names
    named = entry.options.get(CONF_OBJECT_NAMES) or []
    for item in named if isinstance(named, list) else []:
        if not isinstance(item, dict):
            continue
        obj, name = str(item.get(CONF_OBJECT) or "").strip(), str(item.get(CONF_NAME) or "").strip()
        if obj and name:
            names[obj] = name
    return names


@callback
def mobile_app_targets(hass: HomeAssistant) -> list[str]:
    """Every phone with the mobile app, those told when no targets are chosen"""
    return [
        entity.entity_id
        for entity in er.async_get(hass).entities.values()
        if entity.domain == "notify" and entity.platform == MOBILE_APP_PLATFORM and not entity.disabled
    ]


# sent with the time and the context of a camera's notification once it has gone, for its Last notification sensor
SIGNAL_NOTIFIED = f"{DOMAIN}_notified_{{}}"


@callback
def async_notified(hass: HomeAssistant, entry_id: str, context: Context) -> None:
    """A camera's notification of what it saw has gone, as its Last notification sensor says, in the context it was sent
    with, so its history has the notification as the cause"""
    async_dispatcher_send(hass, SIGNAL_NOTIFIED.format(entry_id), dt_util.utcnow(), context)


async def async_notify_message(
    hass: HomeAssistant,
    title: str,
    message: str,
    priority: str,
    tag: str,
    options: Mapping[str, Any] | None = None,
    extra: Mapping[str, Any] | None = None,
    entry_id: str | None = None,
    context: Context | None = None,
) -> None:
    """A notification of the integration's own, not of a review, such as a Frigate server failing its health check,
    or an image processing entity's sighting, with the rules applied to its message like any other, through
    Supernotify, with whatever more it's given, such as a camera's image, or else to every phone, and for a camera,
    to whoever its options choose"""
    options = options or {}
    await async_load_texts(hass)
    outcome = apply_rules(notification_rules(hass), message)
    if outcome.silence:
        _LOGGER.debug("CAMERA_AUTONOTIFY Silenced %s by %s", title, ", ".join(outcome.matched))
        return
    context = context or Context()
    try:
        if supernotify_available(hass):
            data: dict[str, Any] = {
                "title": title,
                "message": outcome.message,
                "priority": outcome.priority or priority,
                # each with the same tag takes the place of the last, as a recovery does of its failure
                "extra_data": {"mobile_push_notification_tag": tag, "group": DOMAIN},
            }
            if deliveries := options.get(CONF_DELIVERIES):
                data["delivery"] = list(deliveries)
                data["delivery_selection"] = "explicit"
            for key in (CONF_TARGET, CONF_CUSTOM_TARGET):
                if value := options.get(key):
                    data[key] = value
            camera = ((extra or {}).get("media") or {}).get("camera_entity_id")
            data.update(source(hass, camera if isinstance(camera, str) else None))
            data.update(extra or {})
            if outcome.scenarios:
                data["apply_scenarios"] = [*data.get("apply_scenarios", []), *outcome.scenarios]
            await hass.services.async_call(SUPERNOTIFY_DOMAIN, "notify", data, blocking=True, context=context)
        else:
            if not (targets := options.get(CONF_TARGETS) or mobile_app_targets(hass)):
                _LOGGER.warning("CAMERA_AUTONOTIFY Nothing to notify %s to", title)
                return
            await hass.services.async_call(
                "notify",
                "send_message",
                {ATTR_ENTITY_ID: targets, "title": title, "message": outcome.message},
                blocking=True,
                context=context,
            )
    except HomeAssistantError:
        _LOGGER.exception("CAMERA_AUTONOTIFY Notification failed: %s", title)
        return
    if entry_id is not None:
        async_notified(hass, entry_id, context)


def said_vehicle(hass: HomeAssistant, vehicle: Vehicle) -> list[str]:
    """The vehicle as its category describes it, with its plate, what its register knows, and its sightings"""
    description = vehicle.match.description
    said = [f"{description} ({vehicle.plate})" if description else vehicle.plate]
    if vehicle.lookup is not None and (looked_up := vehicle.lookup.said()):
        said.append(looked_up)
    history = vehicle.history
    if history.previous_sightings:
        said.append(text(hass, FACT_SIGHTINGS, count=history.previous_sightings))
    if history.visitor in FACT_VISITORS:
        # previously seen being said by the sightings before already
        said.append(text(hass, FACT_VISITORS[history.visitor]))
    if history.within_time_range is False:
        said.append(text(hass, FACT_UNUSUAL_TIME))
    return said


class Notifier:
    """Sends each notification for a camera's or a zone's entry"""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.name: str = entry_name(entry)
        self.is_zone: bool = entry.data.get(CONF_TYPE) == TYPE_ZONE
        self.source_entry_id: str = entry.data[CONF_SOURCE_ENTRY_ID]
        # the detection whose snapshot was last notified or read for a plate, for the Last notification snapshot camera
        self.last_snapshot: str | None = None

    def headline(self, decision: Decision) -> str:
        """What was seen and where, `Person detected at Barn Door`, the zone's own name for a zone, or else the
        zones the review entered, or the camera's name when none"""
        review = decision.review
        if self.is_zone or not review.zones:
            where = self.name
        else:
            where = ", ".join(_friendly(zone) for zone in review.zones)
        label = review.said(object_names(self.hass), text(self.hass, OBJECTS_JOINED), text(self.hass, OBJECTS_NONE))
        headline = text(self.hass, HEADLINE, label=label, where=where)
        return text(self.hass, HEADLINE_ENDED, headline=headline) if decision.is_final else headline

    def title(self, decision: Decision) -> str:
        summary = decision.summary
        return summary.title if summary is not None and summary.title else self.headline(decision)

    def message(self, decision: Decision) -> str:
        """What the notification says under its title, before rules, with nothing more to say than the headline
        without a summary or description"""
        if (summary := decision.summary) is not None:
            message = summary.short_summary or summary.title
            if summary.other_concerns:
                message = f"{message} ({', '.join(summary.other_concerns)})"
            return message
        return decision.description or ""

    def ruled(self, decision: Decision, vehicle: Vehicle | None = None) -> tuple[str, Outcome]:
        """The title, and the outcome of the rules for the message, or for the headline when that's all there is,
        so a rule can still match what was seen"""
        rules = notification_rules(self.hass)
        if message := self.message(decision):
            title, outcome = self.title(decision), apply_rules(rules, message)
        else:
            outcome = apply_rules(rules, self.headline(decision))
            title, outcome = outcome.message, replace(outcome, message=self.facts(decision, vehicle))
        return title, self.with_vehicle(outcome, vehicle, decision)

    def with_vehicle(self, outcome: Outcome, vehicle: Vehicle | None, decision: Decision | None = None) -> Outcome:
        """The pre-defined vehicle rules combined with the rest, as any rule is: silence wins, then the most urgent
        priority, and the scenarios of both, once there's a vehicle category for them to mean something by. A
        vehicle seen with no plate read is unreadable"""
        unreadable = vehicle is None and decision is not None and bool(VEHICLE_OBJECTS & set(decision.review.objects))
        if (vehicle is None and not unreadable) or not vehicles(self.hass).register().categories:
            return outcome
        found = vehicle_outcome(vehicles(self.hass).options, vehicle)
        priority = found.priority if rank(found.priority) > rank(outcome.priority) else outcome.priority
        scenarios = (*outcome.scenarios, *(s for s in found.scenarios if s not in outcome.scenarios))
        return replace(outcome, priority=priority, silence=outcome.silence or found.silence, scenarios=scenarios)

    async def async_vehicle(self, decision: Decision) -> Vehicle | None:
        """The vehicle whose plate Frigate read in the review, classified, looked up and its history, counting it as
        a sighting once for the review"""
        store = fact_store(self.hass, self.source_entry_id)
        review = decision.review
        best = store.best_plate(review.detections) if store is not None else None
        if best is None:
            return None
        plate, score = best
        found = vehicles(self.hass)
        return await found.async_classify(
            plate,
            review.camera,
            # once for the notification, which the review takes over from an object notified from its event
            record=found.first_time_for(f"{decision.key}:{plate}", time.time()),
            source="frigate",
            entity_id=camera_entity_id(self.hass, self.source_entry_id, review.camera),
            confidence=score,
        )

    def facts(self, decision: Decision, vehicle: Vehicle | None = None) -> str:
        """What Frigate knows of the review's objects beyond the review, as a line under the headline: the highest
        speed, plates read that Frigate doesn't know, attributes such as a delivery company, a face seen but not
        recognised, whether it has stopped, and the camera's state classifications, with what each was before where it
        changed during the review"""
        store = fact_store(self.hass, self.source_entry_id)
        if store is None:
            return ""
        review = decision.review
        config = frigate_config(self.hass, self.source_entry_id)
        found = store.of_review(review.camera, review.detections, face_threshold(config))
        names = object_names(self.hass)
        said: list[str] = []
        if found.speed >= 1:
            settings = global_settings(self.hass)
            unit = preferred_speed_unit(self.hass, settings.options.get(CONF_SPEED_UNIT) if settings else None)
            said.append(said_speed(found.speed, speed_unit(config), unit))
        if vehicle is not None:
            said.extend(self.said_vehicle(vehicle))
        said.extend(plate for plate in found.plates if vehicle is None or plate != vehicle.match.read)
        # not one already said in the headline, such as a van that's also a DPD logo
        said.extend(names.get(label) or _friendly(label) for label in found.attributes if label not in review.objects)
        if found.face_unknown:
            said.append(text(self.hass, FACT_FACE_UNKNOWN))
        if found.stationary:
            said.append(text(self.hass, FACT_STATIONARY))
        said.extend(self.said_states(review, dict(found.states)))
        return FACTS_SEPARATOR.join(said)

    def said_states(self, review: Review, states: dict[str, str]) -> list[str]:
        """Each of the camera's state classifications, as it now is, those that changed during the review first, with
        what they were, such as a gate that opened"""
        said: list[str] = []
        for change in review.state_changes:
            if states.get(change.model, change.after) != change.after:
                # changed again since, after the review was over, so only as it now is
                continue
            states.pop(change.model, None)
            said.append(
                text(
                    self.hass,
                    FACT_STATE_CHANGED,
                    model=_friendly(change.model),
                    state=change.after.replace("_", " "),
                    before=change.before.replace("_", " "),
                )
            )
        said.extend(
            text(self.hass, FACT_STATE, model=_friendly(m), state=s.replace("_", " ")) for m, s in states.items()
        )
        return said

    def said_vehicle(self, vehicle: Vehicle) -> list[str]:
        return said_vehicle(self.hass, vehicle)

    def priority(self, decision: Decision, outcome: Outcome) -> str:
        """By the review's severity, or a summary's threat level, raised by a rule, and only sounding again for an
        update with alert once when raised, or when a rule matching what GenAI said chose the priority, such as
        HIGH RISK at `high` on an alert, which is `high` already"""
        review = decision.review
        own = PRIORITY_ALERT if review.severity == SEVERITY_ALERT else PRIORITY_DETECTION
        priority = own
        raised = False
        if (summary := decision.summary) is not None:
            level = min(max(summary.threat_level, 0), len(CONF_THREAT_PRIORITIES) - 1)
            priority = self.entry.options.get(CONF_THREAT_PRIORITIES[level]) or THREAT_PRIORITY_DEFAULTS[level]
            raised = summary.threat_level > 0
        if (late := self.late_priority(decision)) in PRIORITIES:
            priority = late
        if rank(outcome.priority) > rank(priority) or (outcome.priority and summary is None):
            priority = outcome.priority or priority
        # a rule matching GenAI's text, not the headline, which every update has
        ruled = outcome.rule_priority if self.message(decision) else None
        raised = raised or rank(priority) > rank(own) or (ruled is not None and rank(ruled) >= rank(priority))
        if decision.silent and not raised:
            # a late priority chosen lower than that kept
            return priority if late in PRIORITIES and rank(priority) < rank(PRIORITY_SILENT) else PRIORITY_SILENT
        return priority

    def lateness(self, decision: Decision) -> float:
        """How long after what GenAI describes ended it's notified: a review, by its summary's `end_time`, or the
        object described, by its own, or 0 for anything else, or what hasn't ended"""
        if decision.reason is Reason.SUMMARY:
            ended = decision.review.end_time
        elif decision.reason is Reason.DESCRIPTION and decision.described_id:
            store = fact_store(self.hass, self.source_entry_id)
            ended = store.ended(decision.described_id) if store is not None else None
        else:
            return 0.0
        return max(0.0, time.time() - ended) if ended else 0.0

    def _after(self, key: str, default: int) -> float | None:
        seconds = self.entry.options.get(key, default)
        return float(seconds) if seconds else None

    def late(self, decision: Decision) -> bool:
        after = self._after(CONF_LATE_AFTER, DEFAULT_LATE_AFTER)
        return after is not None and self.lateness(decision) >= after

    def late_priority(self, decision: Decision) -> str | None:
        """The priority chosen for what GenAI adds late, or for not sending it, but never for a summary above normal
        threat level, which keeps its own"""
        chosen: str | None = self.entry.options.get(CONF_LATE_PRIORITY)
        summary = decision.summary
        if not chosen or (summary is not None and summary.threat_level > 0) or not self.late(decision):
            return None
        return chosen

    def said_late(self, decision: Decision, message: str) -> str:
        """The message, starting with how long ago what GenAI describes ended, once that's long enough to matter"""
        after = self._after(CONF_LATE_SAID_AFTER, DEFAULT_LATE_SAID_AFTER)
        if after is None or (lateness := self.lateness(decision)) < after:
            return message
        ago = text(self.hass, ENDED_AGO, ago=said_duration(self.hass, lateness))
        return f"{ago}: {message}" if message else ago

    def image(self, decision: Decision) -> str:
        """The image chosen, the GenAI image for what GenAI adds, except the animated preview falls back to the
        camera's own image, or the snapshot with its box, where Frigate can't make it yet: for a camera that doesn't
        record, since it's made from the frames kept for the recordings, and for the first notification of a review,
        which may come before Frigate has any frames of the event. An update takes the first notification's place, so
        the preview follows as soon as there's one, and GenAI only adds to an event Frigate has frames of"""
        own: str = self.entry.options.get(CONF_IMAGE) or DEFAULT_IMAGE
        genai = decision.reason in (Reason.SUMMARY, Reason.DESCRIPTION)
        image = self.genai_image() if genai else own
        if image != IMAGE_PREVIEW:
            return image
        records = camera_records(frigate_config(self.hass, self.source_entry_id), decision.review.camera)
        if records and (genai or decision.is_update):
            return image
        return self.still_image()

    def still_image(self) -> str:
        """The camera's own image where it isn't the animated preview, or else the snapshot with its box, for when
        the preview can't be had"""
        own: str = self.entry.options.get(CONF_IMAGE) or DEFAULT_IMAGE
        return own if own != IMAGE_PREVIEW else DEFAULT_IMAGE

    def genai_image(self) -> str:
        """The camera's own image for what GenAI adds, or else the global settings'"""
        chosen: str | None = self.entry.options.get(CONF_GENAI_IMAGE)
        if chosen and chosen != GENAI_IMAGE_GLOBAL:
            return chosen
        entry = global_settings(self.hass)
        return (entry.options.get(CONF_GENAI_IMAGE) if entry else None) or DEFAULT_GENAI_IMAGE

    def snapshot_sources(self, detection_id: str, notifications: str, image: str) -> list[str | dict[str, Any]]:
        """The image as Supernotify tries it, in order: the still image behind the preview for when Frigate can't make
        it, and each by Home Assistant's own address after the phone's, for when Home Assistant can't reach itself
        at that, such as without hairpin NAT. The GIF isn't redrawn, which would keep only its first frame"""
        images = [image, self.still_image()] if image == IMAGE_PREVIEW else [image]
        return [
            {"url": image_url(base, detection_id, each), "reprocess": "never"}
            if each == IMAGE_PREVIEW
            else image_url(base, detection_id, each)
            for each in images
            for base in self.bases(notifications)
        ]

    def bases(self, notifications: str) -> list[str]:
        """The notification proxy by the phone's address, then by Home Assistant's own, where that's another"""
        internal = notifications_url(self.hass, self.source_entry_id, internal=True)
        return [notifications] + ([internal] if internal and internal != notifications else [])

    def plate_image(self, decision: Decision, vehicle: Vehicle | None, notifications: str) -> dict[str, Any] | None:
        """A close-up of a doubtful read of an unknown plate, for e-mail beside the notification's own image, cropped
        by Supernotify from its object's snapshot at the plate's box there, where the model gives one, such as
        Frigate+'s. Not where a vehicle category has it or Frigate names it, being trusted already"""
        below = vehicles(self.hass).options.get(CONF_PLATE_IMAGE_BELOW, DEFAULT_PLATE_IMAGE_BELOW)
        if vehicle is None or vehicle.match.category is not None or not below:
            return None
        store = fact_store(self.hass, self.source_entry_id)
        if store is None or (found := store.best_plate_object(decision.review.detections)) is None:
            return None
        object_id, facts = found
        score = round(facts.plate_score * 100)
        if facts.plate_name or facts.plate_box is None or facts.has_snapshot is False or score >= below:
            return None
        sources = [clean_snapshot_url(base, object_id) for base in self.bases(notifications)]
        scale = snapshot_scale(frigate_config(self.hass, self.source_entry_id), decision.review.camera)
        return {
            "snapshot_url": sources if len(sources) > 1 else sources[0],
            # in the snapshot's pixels, which are the frame's unless it's served smaller
            "crop": [round(edge * scale) for edge in facts.plate_box],
            "desc": text(self.hass, PLATE_IMAGE, plate=facts.plate, score=score),
        }

    def frigate_event(self, decision: Decision) -> tuple[str, str]:
        """What in Frigate the notification is of, by its type and id: the object for its description, or one Frigate
        hasn't reviewed, or else the review"""
        if decision.reason is Reason.DESCRIPTION and decision.described_id:
            return FRIGATE_EVENT, decision.described_id
        if decision.review.standalone:
            return FRIGATE_EVENT, decision.review.id
        return FRIGATE_REVIEW, decision.review.id

    def spoken(self, decision: Decision, title: str, outcome: Outcome) -> str:
        """What a voice assistant or speaker says: the headline, and GenAI's summary or description where there's
        one, being written to be read, but never the facts under the headline, which are for reading, not hearing"""
        if self.message(decision) and outcome.message:
            return f"{title}. {outcome.message}"
        return title

    def supernotify_data(
        self,
        decision: Decision,
        ruled: tuple[str, Outcome] | None = None,
        fallback: bool = False,
        vehicle: Vehicle | None = None,
        images: bool = False,
    ) -> dict[str, Any]:
        """The `supernotify.notify` call: the snapshot, tapped for the clip as HLS, and never `clip_url`, which iOS
        fails to show, even the image, and where Supernotify takes more than one, a close-up of a doubtful plate after
        it"""
        review = decision.review
        title, outcome = ruled or self.ruled(decision, vehicle)
        data: dict[str, Any] = {
            "title": title,
            "message": self.said_late(decision, outcome.message),
            # how long ago is for reading, not hearing
            "spoken_message": self.spoken(decision, title, outcome),
            "priority": self.priority(decision, outcome),
            "extra_data": {
                # each update of a review takes the place of its last notification
                "mobile_push_notification_tag": f"frigate_{decision.key}",
                "group": f"frigate_{review.camera}",
            },
        }
        media: dict[str, Any] = {}
        if camera := camera_entity_id(self.hass, self.source_entry_id, review.camera):
            # for Supernotify's camera snooze, the snapshot still being the image
            media["camera_entity_id"] = camera
        notifications = notifications_url(self.hass, self.source_entry_id)
        if notifications and decision.detection_id:
            # the image chosen, though the button is always for the whole snapshot
            image = self.image(decision)
            if fallback:
                sources = self.snapshot_sources(decision.detection_id, notifications, image)
                media["snapshot_url"] = sources if len(sources) > 1 else sources[0]
            else:
                media["snapshot_url"] = image_url(notifications, decision.detection_id, image)
                if image == IMAGE_PREVIEW:
                    # Supernotify otherwise redraws the image it attaches, keeping only a GIF's first frame
                    media["reprocess"] = "never"
            if fallback:
                # where to change the image, linked from Supernotify's repair when none of it can be had
                media["help_url"] = f"{HELP_PATH}{self.entry.entry_id}"
            data["actions"] = [
                {"level": "notification", "uri": hls_url(notifications, decision.detection_id, review.camera)},
                {
                    "action": "URI",
                    "title": text(self.hass, ACTION_VIEW_SNAPSHOT),
                    "uri": snapshot_url(notifications, decision.detection_id),
                },
            ]
        if more := buttons(self.hass, self.entry, decision, vehicle):
            data.setdefault("actions", []).extend(more)
        if media:
            plate = self.plate_image(decision, vehicle, notifications) if images and notifications else None
            # the first the notification's own image, the only one a phone shows
            data["media"] = [media, plate] if plate else media
        if deliveries := self.entry.options.get(CONF_DELIVERIES):
            data["delivery"] = list(deliveries)
            data["delivery_selection"] = "explicit"
        for key in (CONF_TARGET, CONF_CUSTOM_TARGET):
            if value := self.entry.options.get(key):
                data[key] = value
        data.update(source(self.hass, camera, FRIGATE_DOMAIN, *self.frigate_event(decision)))
        scenarios = list(outcome.scenarios)
        if self.late(decision):
            scenarios.extend(s for s in self.entry.options.get(CONF_LATE_SCENARIOS) or [] if s not in scenarios)
        if scenarios:
            data["apply_scenarios"] = scenarios
        return data

    async def async_notify(self, decision: Decision, context: Context) -> None:
        await async_load_texts(self.hass)
        vehicle = await self.async_vehicle(decision)
        title, outcome = self.ruled(decision, vehicle)
        if outcome.silence:
            _LOGGER.debug("CAMERA_AUTONOTIFY Silenced for %s by %s", self.name, ", ".join(outcome.matched) or "vehicle")
            return
        if self.late_priority(decision) == LATE_NO_DELIVERY and not outcome.priority:
            # unless a rule gives it a priority of its own
            _LOGGER.debug("CAMERA_AUTONOTIFY Late GenAI not sent for %s", self.name)
            return
        self.last_snapshot = decision.detection_id
        if not supernotify_available(self.hass):
            await self._send_message(decision, title, self.said_late(decision, outcome.message), context)
            return
        try:
            data = self.supernotify_data(
                decision,
                (title, outcome),
                fallback=fallback_urls(self.hass),
                vehicle=vehicle,
                images=media_list(self.hass),
            )
            await self.hass.services.async_call(SUPERNOTIFY_DOMAIN, "notify", data, blocking=True, context=context)
        except HomeAssistantError:
            _LOGGER.exception("CAMERA_AUTONOTIFY Supernotify notification failed for %s", self.name)
            return
        if not decision.is_update:
            async_notified(self.hass, self.entry.entry_id, context)

    async def _send_message(self, decision: Decision, title: str, message: str, context: Context) -> None:
        """Plain text only, with no snapshot or link, Supernotify being what's needed for those"""
        if decision.is_update:
            # each would be a new notification, with nothing to take the place of the last
            return
        targets: list[str] = self.entry.options.get(CONF_TARGETS) or mobile_app_targets(self.hass)
        if not targets:
            _LOGGER.warning("CAMERA_AUTONOTIFY Nothing to notify for %s, choose targets in its settings", self.name)
            return
        try:
            await self.hass.services.async_call(
                "notify",
                "send_message",
                {ATTR_ENTITY_ID: targets, "title": title, "message": message},
                blocking=True,
                context=context,
            )
        except HomeAssistantError:
            _LOGGER.exception("CAMERA_AUTONOTIFY Notification failed for %s", self.name)
            return
        async_notified(self.hass, self.entry.entry_id, context)
