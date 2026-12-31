"""What to notify for the reviews of one camera or zone, as Frigate reports them over MQTT

Pure logic, with no Home Assistant in it: the time is passed in, and anything to happen later is handed back as
a `Wait` for the caller to time, and then call `on_timer` for.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, fields, replace
from enum import StrEnum
from functools import reduce
from typing import Any

from homeassistant.util import slugify

from .const import DEFAULT_VISION_WAIT, VISION_FLOW_AFTER, VISION_FLOW_WAIT

SEVERITY_ALERT = "alert"
SEVERITY_DETECTION = "detection"
GENAI_FRIGATE = "frigate"
# seconds an ended review sent to a processor is kept for its answer, at least, since a clip is only fetched once
# Frigate has finished it
PROCESS_WAIT = 300
TYPE_NEW = "new"
TYPE_UPDATE = "update"
TYPE_END = "end"
# a review's summary by Frigate's generative AI, once the review has ended
TYPE_GENAI = "genai"
# an object's description by Frigate's generative AI, on `{topic_prefix}/tracked_object_update`
TYPE_DESCRIPTION = "description"
# a review that never ends, from a lost MQTT message or a restart of Frigate, is forgotten after this long
STALE_AFTER = 3600
# what starts a notification: a review, or a tracked object on `{topic_prefix}/events` that no review has yet, such
# as a car that stops as it comes into view, which Frigate leaves out of reviews until it moves
NOTIFY_FROM_EVENTS = "events"
NOTIFY_FROM_REVIEWS = "reviews"
NOTIFY_FROM = (NOTIFY_FROM_EVENTS, NOTIFY_FROM_REVIEWS)


def _slugs(zones: tuple[str, ...] | set[str]) -> set[str]:
    return {slugify(zone) for zone in zones}


class Reason(StrEnum):
    """Why a notification is sent"""

    NEW = "new"
    LABEL = "label"
    ZONE = "zone"
    SUB_LABEL = "sub_label"
    SEVERITY = "severity"
    FINAL = "final"
    SUMMARY = "summary"
    DESCRIPTION = "description"
    # the review of an object notified from its event, taking over the notification
    REVIEWED = "reviewed"


@dataclass(frozen=True)
class Settings:
    """The filters and timing of the Frigate blueprint, with its defaults where it has them"""

    severities: frozenset[str] = frozenset({SEVERITY_ALERT})
    # any, where empty
    labels: frozenset[str] = frozenset()
    zones: tuple[str, ...] = ()
    # every zone chosen, rather than any of them
    zone_multi: bool = False
    # and entered in the order chosen
    zone_order: bool = False
    # seconds after a review is notified before another review is
    cooldown: float = 30
    # seconds held back before the first notification of a review, for a better snapshot
    initial_delay: float = 0
    # a last notification once the review has ended, after this many seconds
    final_update: bool = False
    final_delay: float = 0
    # seconds from the first notification of a review after which nothing more is sent for it
    timeout: float = 600
    # only the first notification of a review makes a sound
    alert_once: bool = True
    # told again when a sub label, such as a face or plate, is recognised
    update_sub_label: bool = True
    # Frigate's review summaries, below this threat level left out
    summaries: bool = True
    min_threat_level: int = 0
    # Frigate's object descriptions, and those of objects in no review this entry follows
    descriptions: bool = True
    unreviewed_descriptions: bool = False
    # seconds an ended review, or a description of an object in no review yet, is kept, for what GenAI adds later
    genai_wait: float = 120
    # reviews only, or objects no review has yet too, after waiting this many seconds for one
    notify_from: str = NOTIFY_FROM_EVENTS
    review_wait: float = 2
    # the severities of the reviews notified that are sent to a processor once they end, such as LLM Vision, none
    # unless it's installed, not a setting of its own
    processed: frozenset[str] = frozenset()
    # how they're sent: before the first notification, held for the answer, or after it, how long the first
    # notification waits for the answer, at most, when it's before, and whether the analyzer takes a clip, the
    # review's own once it ends, or else an image, the camera's as the review starts
    vision_flow: str = VISION_FLOW_AFTER
    vision_wait: float = DEFAULT_VISION_WAIT
    vision_video: bool = True

    @classmethod
    def from_options(cls, options: Mapping[str, Any]) -> Settings:
        """From a camera's options, which are named as these, and only kept where they differ from the default"""
        given = {f.name: options[f.name] for f in fields(cls) if f.name in options}
        for name in ("severities", "labels"):
            if name in given:
                given[name] = frozenset(given[name])
        if "zones" in given:
            given["zones"] = tuple(given["zones"])
        if "min_threat_level" in given:
            given["min_threat_level"] = int(given["min_threat_level"])
        return cls(**given)

    @property
    def genai(self) -> bool:
        return self.summaries or self.descriptions or bool(self.processed)


def _json(value: object) -> object:
    """A value that may arrive as JSON text, as Frigate's metadata can, rather than as itself"""
    if isinstance(value, (str, bytes, bytearray)):
        try:
            return json.loads(value)
        except ValueError:
            return None
    return value


@dataclass(frozen=True)
class Summary:
    """Frigate's GenAI summary of a review, in the review's `data.metadata`"""

    title: str
    short_summary: str
    # 0 normal, 1 suspicious, 2 critical
    threat_level: int
    # those of the camera's `additional_concerns` that were seen
    other_concerns: tuple[str, ...] = ()
    # who said it: Frigate's GenAI, or a processor such as LLM Vision
    by: str = GENAI_FRIGATE

    @classmethod
    def from_metadata(cls, metadata: object) -> Summary | None:
        metadata = _json(metadata)
        if not isinstance(metadata, dict):
            return None
        title = str(metadata.get("title") or "").strip()
        short_summary = str(metadata.get("shortSummary") or metadata.get("scene") or "").strip()
        if not title and not short_summary:
            return None
        try:
            threat_level = int(metadata.get("potential_threat_level") or 0)
        except TypeError, ValueError:
            threat_level = 0
        concerns = metadata.get("other_concerns") or []
        return cls(
            title,
            short_summary,
            threat_level,
            tuple(str(concern) for concern in concerns if concern) if isinstance(concerns, list) else (),
        )


@dataclass(frozen=True)
class Description:
    """Frigate's GenAI description of a tracked object, which may be part of a review, and of more than one"""

    object_id: str
    camera: str
    text: str

    @classmethod
    def from_payload(cls, message: dict[str, Any]) -> Description | None:
        if message.get("type") != TYPE_DESCRIPTION:
            return None
        object_id, camera, text = message.get("id"), message.get("camera"), message.get("description")
        if not object_id or not camera or not isinstance(text, str) or not text.strip():
            return None
        return cls(str(object_id), str(camera), text.strip())


@dataclass(frozen=True)
class Event:
    """A tracked object as Frigate reports it, in the `after` of its message on `{topic_prefix}/events`"""

    id: str
    camera: str
    label: str
    sub_label: str | None
    current_zones: tuple[str, ...]
    # in the order entered
    entered_zones: tuple[str, ...]
    stationary: bool
    false_positive: bool
    ended: bool

    @classmethod
    def from_payload(cls, message: dict[str, Any]) -> Event | None:
        after = message.get("after")
        if not isinstance(after, dict) or not after.get("id") or not after.get("camera") or not after.get("label"):
            return None
        sub_label = after.get("sub_label")
        sub_label = sub_label[0] if isinstance(sub_label, list) and sub_label else sub_label
        return cls(
            str(after["id"]),
            str(after["camera"]),
            str(after["label"]),
            str(sub_label) if sub_label else None,
            tuple(after.get("current_zones") or ()),
            tuple(dict.fromkeys(after.get("entered_zones") or ())),
            bool(after.get("stationary")),
            bool(after.get("false_positive")),
            message.get("type") == TYPE_END,
        )

    def review(self, severity: str) -> Review:
        """A stand-in for the review the object isn't in yet, so it can be notified by itself"""
        return Review(
            self.id,
            self.camera,
            severity,
            (self.label,),
            (self.sub_label,) if self.sub_label else (),
            self.entered_zones,
            (self.id,),
            ended=self.ended,
            standalone=True,
        )


# the severity of the review an object on a camera, in the zones given, would be in, by Frigate's config, if any
Severity = Callable[[str, str, tuple[str, ...]], str | None]


# what Frigate labels a recording started by hand, such as its own UI's on demand recording, nothing having been seen
MANUAL_LABELS = frozenset({"on_demand"})


@dataclass(frozen=True)
class StateChange:
    """A state classification of the camera changing during a review, such as a gate opening, from Frigate 0.19"""

    model: str
    before: str
    after: str

    @classmethod
    def from_data(cls, changes: object) -> tuple[StateChange, ...]:
        """The latest change of each model, in the review's `data.classification_state_changes`"""
        latest: dict[str, StateChange] = {}
        for change in changes if isinstance(changes, list) else []:
            if isinstance(change, dict) and change.get("model") and change.get("from") and change.get("to"):
                model = str(change["model"])
                # as they're in the order they happened
                latest[model] = cls(model, str(change["from"]), str(change["to"]))
        return tuple(latest.values())


@dataclass(frozen=True)
class Review:
    """A review as Frigate reports it, in the `after` of its MQTT message"""

    id: str
    camera: str
    severity: str
    objects: tuple[str, ...]
    sub_labels: tuple[str, ...]
    # as written in the Frigate config, in the order entered
    zones: tuple[str, ...]
    detections: tuple[str, ...]
    ended: bool
    summary: Summary | None = None
    # a stand-in for an object described in no review, which Frigate has no review of
    standalone: bool = False
    # a recording started by hand, with nothing seen in it, so never notified, nor GenAI's summary of it
    manual: bool = False
    # when it ended, for how late what GenAI says of it is
    end_time: float | None = None
    # what changed on the camera while it went on, or just before
    state_changes: tuple[StateChange, ...] = ()

    @classmethod
    def from_payload(cls, after: dict[str, Any]) -> Review:
        data = after.get("data") or {}
        # audio, such as a scream or a bark, is as much what was seen as an object is
        objects = [*data.get("objects", []), *data.get("audio", [])]
        seen = [obj for obj in objects if obj not in MANUAL_LABELS]
        sub_labels = [label[0] if isinstance(label, list) else label for label in data.get("sub_labels") or []]
        return cls(
            id=after["id"],
            camera=after["camera"],
            severity=after.get("severity") or SEVERITY_DETECTION,
            objects=tuple(dict.fromkeys(seen)),
            sub_labels=tuple(dict.fromkeys(str(label) for label in sub_labels if label)),
            zones=tuple(dict.fromkeys(data.get("zones") or [])),
            detections=tuple(data.get("detections") or []),
            ended=after.get("end_time") is not None,
            summary=Summary.from_metadata(data.get("metadata")),
            manual=bool(objects) and not seen,
            end_time=float(after["end_time"]) if after.get("end_time") is not None else None,
            state_changes=StateChange.from_data(data.get("classification_state_changes")),
        )

    @classmethod
    def of_object(cls, description: Description) -> Review:
        """A stand-in for the review of an object described in none, so it can be notified by itself"""
        return cls(
            description.object_id,
            description.camera,
            SEVERITY_DETECTION,
            (),
            (),
            (),
            (description.object_id,),
            ended=True,
            standalone=True,
        )

    @property
    def label(self) -> str:
        return self.said()

    def said(
        self, names: Mapping[str, str] | None = None, joined: str = "{first} and {second}", nothing: str = "Something"
    ) -> str:
        """What was seen, as said in a notification, with whoever or whatever was recognised: each object by the name
        given it, and once only where more than one has the same name, joined two at a time by the template given"""
        names = names or {}
        said = dict.fromkeys(names.get(obj) or obj.replace("_", " ").capitalize() for obj in self.objects)
        text = reduce(lambda first, second: joined.format(first=first, second=second), said) if said else nothing
        return f"{text} ({', '.join(self.sub_labels)})" if self.sub_labels else text


@dataclass(frozen=True)
class Decision:
    """A notification to send, with the review as it then is"""

    review: Review
    reason: Reason
    # the notifications sent for the review before this one
    previous: int
    silent: bool
    # what Frigate's generative AI said of the object, the one described
    description: str | None = None
    described_id: str | None = None
    # what the notification is known by, so each takes the place of the last, the review's id unless an object's
    # description was notified first, by itself
    tag_id: str | None = None

    @property
    def key(self) -> str:
        return self.tag_id or self.review.id

    @property
    def summary(self) -> Summary | None:
        return self.review.summary if self.reason is Reason.SUMMARY else None

    @property
    def is_update(self) -> bool:
        return self.previous > 0

    @property
    def is_final(self) -> bool:
        return self.reason is Reason.FINAL

    @property
    def detection_id(self) -> str | None:
        """The detection whose snapshot shows the review: the object described, or else the one notified first, by
        itself, or else the first, which is what set it off"""
        if self.described_id:
            return self.described_id
        if self.tag_id and self.tag_id in self.review.detections:
            return self.tag_id
        return self.review.detections[0] if self.review.detections else None


@dataclass(frozen=True)
class Wait:
    """A notification held back, to be looked at again with `on_timer` at `at`"""

    review_id: str
    at: float
    reason: Reason


@dataclass
class _Tracked:
    review: Review
    first_seen: float
    # when the first notification went, or is due
    notified_at: float | None = None
    sent: int = 0
    # as last notified, so an update is only for what's new since
    objects: set[str] = field(default_factory=set)
    zones: set[str] = field(default_factory=set)
    sub_labels: set[str] = field(default_factory=set)
    severity: str = ""
    # held back, the first notification by the initial delay, or the last by the final delay
    waiting: Reason | None = None
    # passed over for the cooldown, so none of its updates are sent either
    skipped: bool = False
    # an object notified by itself, by its description or its event, before the review was known, so the review
    # takes its place
    tag_id: str | None = None
    # an object from its event, no review having it yet
    event: bool = False
    # the first notification held for a processor's answer, as it waits for its image or clip to be analysed
    analysing: bool = False


@dataclass
class _Described:
    """A description of an object in no review yet, kept for a review that may come"""

    description: Description
    until: float
    # notified by itself, for a camera with descriptions without a review on
    sent: bool = False


class ReviewTracker:
    """The reviews of a camera, or of a zone on any camera, and the notifications each should give"""

    def __init__(
        self, settings: Settings, camera: str | None = None, zone: str | None = None, severity: Severity | None = None
    ) -> None:
        self.settings = settings
        self.camera = camera
        # without Frigate's config, which says what a review would be, objects aren't notified from their events
        self._severity = severity
        # a zone is matched by its slug, as its device has it, since reviews give it as written in the Frigate config
        self.zone = slugify(zone) if zone else None
        self._reviews: dict[str, _Tracked] = {}
        # notified and ended, kept until the time given, for what GenAI adds after
        self._ended: dict[str, tuple[_Tracked, float]] = {}
        # by object id
        self._described: dict[str, _Described] = {}
        # each object considered from its event, once only, until it's forgotten
        self._considered: dict[str, float] = {}
        self._last_new: float | None = None
        # notified and ended, to be sent to a processor
        self._to_process: list[Review] = []
        # just seen, their first notification held, for a processor to look at their image
        self._to_look_at: list[Review] = []

    def on_message(self, payload: str | bytes | bytearray | dict[str, Any], now: float) -> Decision | Wait | None:
        """A message from `{topic_prefix}/reviews`"""
        message = json.loads(payload) if isinstance(payload, (str, bytes, bytearray)) else payload
        after = message.get("after")
        if not isinstance(after, dict) or not after.get("id") or not after.get("camera"):
            return None
        review = Review.from_payload(after)
        if not self._ours(review):
            return None
        self._forget_stale(now)
        if message.get("type") == TYPE_GENAI:
            return self._summary(review)
        if review.id in self._ended:
            # all there is to know once it's over is what GenAI makes of it
            return None
        tracked = self._reviews.get(review.id)
        if tracked is None and (taken := self._take_over(review, now)) is not None:
            return taken
        if tracked is None:
            if message.get("type") == TYPE_END and not self._wanted(review):
                return None
            tracked = self._reviews[review.id] = _Tracked(review, first_seen=now)
        tracked.review = review
        if tracked.skipped:
            self._drop_if_ended(tracked)
            return None
        if tracked.notified_at is None:
            return self._first(tracked, now)
        if tracked.waiting is not None:
            if tracked.analysing and review.ended and self.settings.vision_video:
                # its clip sent for analysis now it's over, the first notification still held for the answer
                self._retire(tracked, now)
            # held back, and sent as it is once it's due, with whatever has changed
            return None
        if now - tracked.notified_at > self.settings.timeout:
            del self._reviews[review.id]
            return None
        if review.ended:
            return self._ending(tracked, now)
        return self._update(tracked) or self._described_since(tracked)

    def on_description(self, payload: str | bytes | bytearray | dict[str, Any], now: float) -> Decision | None:
        """A message from `{topic_prefix}/tracked_object_update`, of which only descriptions are wanted"""
        message = json.loads(payload) if isinstance(payload, (str, bytes, bytearray)) else payload
        description = Description.from_payload(message) if isinstance(message, dict) else None
        if description is None or not self.settings.descriptions:
            return None
        self._forget_stale(now)
        tracked = self._reviewing(description)
        if tracked is not None and tracked.notified_at is not None and not tracked.skipped:
            if tracked.waiting is Reason.NEW:
                # the first notification, when it goes, says what this does
                self._described[description.object_id] = _Described(description, now + self.settings.genai_wait)
                return None
            return self._decide(tracked, Reason.DESCRIPTION, description)
        if tracked is not None and tracked.skipped:
            return None
        if self.camera is not None and description.camera != self.camera:
            return None
        # a review may yet come with it, or a review not yet wanted may become so
        described = self._described[description.object_id] = _Described(description, now + self.settings.genai_wait)
        if tracked is None and self.camera is not None and self.settings.unreviewed_descriptions:
            described.sent = True
            return Decision(
                Review.of_object(description),
                Reason.DESCRIPTION,
                0,
                silent=False,
                description=description.text,
                described_id=description.object_id,
            )
        return None

    def on_event(self, payload: str | bytes | bytearray | dict[str, Any], now: float) -> Decision | Wait | None:
        """A message from `{topic_prefix}/events`, of an object that may be in no review yet: held back for one on
        its first message in a wanted zone, not stationary, and notified by itself if none comes"""
        if self.settings.notify_from != NOTIFY_FROM_EVENTS or self._severity is None:
            return None
        message = json.loads(payload) if isinstance(payload, (str, bytes, bytearray)) else payload
        event = Event.from_payload(message) if isinstance(message, dict) else None
        if event is None or not self._ours_event(event):
            return None
        self._forget_stale(now)
        tracked = self._find(event.id)
        if tracked is not None:
            return self._event_changed(tracked, event, now) if tracked.event else None
        if event.id in self._considered or not self._may_notify(event):
            return None
        severity = self._severity(event.camera, event.label, event.current_zones)
        review = event.review(severity) if severity is not None else None
        if review is None or not self._wanted(review) or self._in_review(event.id):
            return None
        self._considered[event.id] = now + STALE_AFTER
        self._reviews[event.id] = _Tracked(review, first_seen=now, waiting=Reason.NEW, event=True)
        # no sooner than a review would be, with its initial delay
        return Wait(event.id, now + max(self.settings.review_wait, self.settings.initial_delay), Reason.NEW)

    def on_timer(self, review_id: str, now: float) -> Decision | Wait | None:
        """A notification held back is due, or a first notification held for an analysis that hasn't come in time,
        sent as it is"""
        tracked = self._reviews.get(review_id) or self._held(review_id)
        if tracked is None or tracked.waiting is None:
            return None
        tracked.analysing = False
        if review_id in self._ended:
            # over, and sent for analysis, while it waited
            tracked.waiting = None
            return self._decide(tracked, Reason.NEW)
        if tracked.event and tracked.notified_at is None:
            return self._event_due(tracked, now)
        reason, tracked.waiting = tracked.waiting, None
        if reason is Reason.FINAL:
            self._retire(tracked, now)
            return self._decide(tracked, Reason.FINAL)
        return self._first_decision(tracked, now)

    @property
    def tracked(self) -> list[str]:
        return [*self._reviews, *self._ended]

    @property
    def described(self) -> list[str]:
        """Objects described before their review, if any, was known"""
        return list(self._described)

    def key(self, review_id: str) -> str:
        """What a review's notifications are known by, as `Decision.key`"""
        tracked = self._find(review_id)
        return (tracked.tag_id if tracked is not None else None) or review_id

    def take_to_look_at(self) -> list[Review]:
        """The reviews since last asked to send their image to a processor: those just seen, their first notification
        held for it, or just notified, its answer to follow as an update"""
        taken, self._to_look_at = self._to_look_at, []
        return taken

    def take_to_process(self) -> list[Review]:
        """The reviews notified and ended since last asked, to send to a processor"""
        taken, self._to_process = self._to_process, []
        return taken

    def on_processed(
        self, review_id: str, summary: Summary, activity: bool = True, now: float | None = None
    ) -> Decision | None:
        """A processor's summary of a review, such as LLM Vision's, notified as Frigate's own would be, whether or not
        Frigate's own are wanted. Where the first notification is held for it, it's the first notification, and none
        at all where the processor saw nothing worth telling, or the first as it is, below the lowest threat level"""
        tracked = self._find(review_id)
        if tracked is None or tracked.skipped or tracked.notified_at is None:
            return None
        if tracked.analysing:
            if not activity:
                tracked.analysing, tracked.waiting, tracked.skipped = False, None, True
                if review_id in self._reviews:
                    self._drop_if_ended(tracked)
                return None
            if summary.threat_level < self.settings.min_threat_level:
                return self.on_failed(review_id, now)
            tracked.analysing = False
            tracked.waiting = None
            tracked.review = replace(tracked.review, summary=summary)
            return self._release(tracked, Reason.SUMMARY, now)
        if tracked.waiting is not None:
            return None
        if summary.threat_level < self.settings.min_threat_level:
            return None
        tracked.review = replace(tracked.review, summary=summary)
        return self._decide(tracked, Reason.SUMMARY)

    def on_failed(self, review_id: str, now: float | None = None) -> Decision | None:
        """A processor that couldn't answer: a first notification held for it sent as it is, without waiting longer"""
        tracked = self._find(review_id)
        if tracked is None or not tracked.analysing:
            return None
        tracked.analysing = False
        tracked.waiting = None
        return self._release(tracked, Reason.NEW, now)

    def _release(self, tracked: _Tracked, reason: Reason, now: float | None) -> Decision:
        """A first notification held for an analysis, sent now, and done with if the review is over"""
        if tracked.review.id in self._ended:
            return self._decide(tracked, reason)
        if reason is Reason.NEW:
            return self._first_decision(tracked, now if now is not None else tracked.first_seen)
        decision = self._decide(tracked, reason)
        if tracked.review.ended:
            self._retire(tracked, now if now is not None else tracked.first_seen)
        return decision

    def _held(self, review_id: str) -> _Tracked | None:
        """A review over and sent for analysis, its first notification still held"""
        ended = self._ended.get(review_id)
        return ended[0] if ended is not None and ended[0].analysing else None

    def _analysed_first(self, review: Review) -> bool:
        """Whether a review's first notification waits for a processor, by its image or clip"""
        return self.settings.vision_flow == VISION_FLOW_WAIT and self._processed(review)

    def _analysed_after(self, review: Review) -> bool:
        """Whether a review is sent to a processor once its first notification is sent"""
        return self.settings.vision_flow == VISION_FLOW_AFTER and self._processed(review)

    def _processed(self, review: Review) -> bool:
        """Whether a review is of those sent to a processor, with something Frigate detected, not one made by hand"""
        return review.severity in self.settings.processed and bool(review.detections) and not review.manual

    def _find(self, review_id: str) -> _Tracked | None:
        if (tracked := self._reviews.get(review_id)) is not None:
            return tracked
        ended = self._ended.get(review_id)
        return ended[0] if ended is not None else None

    def _summary(self, review: Review) -> Decision | None:
        tracked = self._find(review.id)
        if tracked is None or tracked.skipped or tracked.notified_at is None:
            return None
        tracked.review = review
        summary = review.summary
        if not self.settings.summaries or summary is None or tracked.waiting is not None:
            return None
        if summary.threat_level < self.settings.min_threat_level:
            return None
        return self._decide(tracked, Reason.SUMMARY)

    def _reviewing(self, description: Description) -> _Tracked | None:
        """The latest review the object is in, since one that stays put, such as a parked car, is in later ones too"""
        candidates = [
            tracked
            for tracked in [*self._reviews.values(), *(ended for ended, _ in self._ended.values())]
            if tracked.review.camera == description.camera and description.object_id in tracked.review.detections
        ]
        return max(candidates, key=lambda tracked: tracked.first_seen) if candidates else None

    def _take_described(self, tracked: _Tracked) -> _Described | None:
        """A description of one of the review's objects that came before the review knew of it"""
        for object_id in tracked.review.detections:
            if (described := self._described.pop(object_id, None)) is not None:
                if described.sent and tracked.tag_id is None:
                    tracked.tag_id = object_id
                return described
        return None

    def _described_since(self, tracked: _Tracked) -> Decision | None:
        if (described := self._take_described(tracked)) is None:
            return None
        return self._decide(tracked, Reason.DESCRIPTION, described.description)

    def _ours(self, review: Review) -> bool:
        if self.zone is not None:
            return self.zone in {slugify(zone) for zone in review.zones}
        return review.camera == self.camera

    def _ours_event(self, event: Event) -> bool:
        if self.zone is not None:
            return self.zone in _slugs(event.current_zones) or self.zone in _slugs(event.entered_zones)
        return event.camera == self.camera

    def _may_notify(self, event: Event) -> bool:
        """An object as Frigate would review it but for having moved: in a zone, a chosen one where there are any, the
        zone's own for a zone, and not stationary, so a parked car seen again isn't"""
        if event.ended or event.false_positive or event.stationary or not event.current_zones:
            return False
        if self.zone is not None and self.zone not in _slugs(event.current_zones):
            return False
        return not self.settings.zones or bool(_slugs(event.current_zones) & _slugs(self.settings.zones))

    def _in_review(self, object_id: str) -> bool:
        return any(
            object_id in tracked.review.detections
            for tracked in [*self._reviews.values(), *(ended for ended, _ in self._ended.values())]
            if not tracked.event
        )

    def _event_due(self, tracked: _Tracked, now: float) -> Decision | None:
        """No review has come for the object, so it's notified by itself, unless passed over for the cooldown"""
        tracked.waiting = None
        if self._last_new is not None and now - self._last_new < self.settings.cooldown:
            del self._reviews[tracked.review.id]
            return None
        self._last_new = tracked.notified_at = now
        return self._first_decision(tracked, now)

    def _event_changed(self, tracked: _Tracked, event: Event, now: float) -> Decision | Wait | None:
        """Kept up to date for the review that takes it over, or its last notification, and nothing sent for it
        alone until it ends"""
        if tracked.review.id not in self._reviews:
            # ended, and kept for what GenAI adds
            return None
        tracked.review = event.review(tracked.review.severity)
        if not event.ended:
            return None
        if tracked.notified_at is None:
            # gone before it was due, with no snapshot left to show
            del self._reviews[event.id]
            return None
        return self._ending(tracked, now)

    def _take_over(self, review: Review, now: float) -> Decision | None:
        """A review of an object notified from its event takes over its notification, bringing the review's clip, or
        the review is notified itself where the object was still waiting for it"""
        for object_id in review.detections:
            found = self._find(object_id)
            if found is None or not found.event:
                continue
            self._reviews.pop(object_id, None)
            self._ended.pop(object_id, None)
            if found.notified_at is None:
                continue
            tracked = self._reviews[review.id] = replace(
                found, review=review, event=False, waiting=None, tag_id=object_id
            )
            decision = self._decide(tracked, Reason.REVIEWED)
            if review.ended:
                self._retire(tracked, now)
            return decision
        return None

    def _wanted(self, review: Review) -> bool:
        settings = self.settings
        if review.manual or review.severity not in settings.severities:
            return False
        if settings.labels and not settings.labels & set(review.objects):
            return False
        if settings.zones:
            chosen = [slugify(zone) for zone in settings.zones]
            entered = [slugify(zone) for zone in review.zones]
            matched = [zone for zone in chosen if zone in entered]
            if not matched or (settings.zone_multi and len(matched) < len(chosen)):
                return False
            # Frigate lists the zones of a review in the order they were entered
            positions = [entered.index(zone) for zone in matched]
            if settings.zone_order and positions != sorted(positions):
                return False
        return True

    def _first(self, tracked: _Tracked, now: float) -> Decision | Wait | None:
        if not self._wanted(tracked.review):
            # may yet be, as the review goes on
            self._drop_if_ended(tracked)
            return None
        if self._last_new is not None and now - self._last_new < self.settings.cooldown:
            tracked.skipped = True
            self._drop_if_ended(tracked)
            return None
        self._last_new = tracked.notified_at = now
        if self._analysed_first(tracked.review):
            # held for the answer, as the initial delay holds it, but only as long as the analysis takes
            tracked.waiting, tracked.analysing = Reason.NEW, True
            if not self.settings.vision_video:
                self._to_look_at.append(tracked.review)
            elif tracked.review.ended:
                self._retire(tracked, now)
            return Wait(tracked.review.id, now + self.settings.vision_wait, Reason.NEW)
        if self.settings.initial_delay > 0:
            tracked.waiting = Reason.NEW
            return Wait(tracked.review.id, now + self.settings.initial_delay, Reason.NEW)
        return self._first_decision(tracked, now)

    def _first_decision(self, tracked: _Tracked, now: float) -> Decision:
        described = self._take_described(tracked)
        decision = self._decide(tracked, Reason.NEW, described.description if described else None)
        if self._analysed_after(tracked.review) and not self.settings.vision_video:
            # its image analysed once it's notified, the answer an update
            self._to_look_at.append(tracked.review)
        if tracked.review.ended:
            # over before it was told at all, so told once, with only what GenAI adds to follow
            self._retire(tracked, now)
        return decision

    def _update(self, tracked: _Tracked) -> Decision | None:
        review = tracked.review
        settings = self.settings
        reason: Reason | None = None
        if review.severity == SEVERITY_ALERT and tracked.severity != SEVERITY_ALERT:
            reason = Reason.SEVERITY
        elif (new := set(review.objects) - tracked.objects) and (not settings.labels or new & settings.labels):
            reason = Reason.LABEL
        elif settings.update_sub_label and set(review.sub_labels) - tracked.sub_labels:
            reason = Reason.SUB_LABEL
        elif settings.zones and (_slugs(review.zones) - _slugs(tracked.zones)) & _slugs(settings.zones):
            reason = Reason.ZONE
        return self._decide(tracked, reason) if reason is not None else None

    def _ending(self, tracked: _Tracked, now: float) -> Decision | Wait | None:
        if not self.settings.final_update:
            self._retire(tracked, now)
            return self._described_since(tracked)
        if self.settings.final_delay > 0:
            tracked.waiting = Reason.FINAL
            return Wait(tracked.review.id, now + self.settings.final_delay, Reason.FINAL)
        self._retire(tracked, now)
        return self._decide(tracked, Reason.FINAL)

    def _retire(self, tracked: _Tracked, now: float) -> None:
        """Done with, but for what GenAI adds after, when that's wanted"""
        del self._reviews[tracked.review.id]
        review = tracked.review
        # its clip, where the analyzer takes one, and an image having been sent already where it doesn't
        processed = self._processed(review) and self.settings.vision_video
        if processed:
            self._to_process.append(review)
        if self.settings.genai:
            wait = max(self.settings.genai_wait, PROCESS_WAIT) if processed else self.settings.genai_wait
            self._ended[review.id] = (tracked, now + wait)

    def _decide(self, tracked: _Tracked, reason: Reason, description: Description | str | None = None) -> Decision:
        review = tracked.review
        text = description.text if isinstance(description, Description) else description
        decision = Decision(
            review,
            reason,
            tracked.sent,
            silent=tracked.sent > 0 and self.settings.alert_once,
            description=text,
            described_id=description.object_id if isinstance(description, Description) else None,
            tag_id=tracked.tag_id,
        )
        tracked.sent += 1
        tracked.objects = set(review.objects)
        tracked.zones = set(review.zones)
        tracked.sub_labels = set(review.sub_labels)
        tracked.severity = review.severity
        return decision

    def _drop_if_ended(self, tracked: _Tracked) -> None:
        if tracked.review.ended:
            del self._reviews[tracked.review.id]

    def _forget_stale(self, now: float) -> None:
        for review_id in [r for r, tracked in self._reviews.items() if now - tracked.first_seen > STALE_AFTER]:
            del self._reviews[review_id]
        for review_id in [r for r, (_, until) in self._ended.items() if now > until]:
            del self._ended[review_id]
        for object_id in [o for o, described in self._described.items() if now > described.until]:
            del self._described[object_id]
        for object_id in [o for o, until in self._considered.items() if now > until]:
            del self._considered[object_id]
