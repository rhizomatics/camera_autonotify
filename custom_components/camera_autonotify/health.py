"""The health of each Frigate server, and the video of each camera, read from what the Frigate integration already
polls, so checking adds nothing to Frigate's load

A server is healthy while the Frigate integration's coordinator gets its stats, which it asks for every few seconds,
and only where there's no coordinator to read is the server itself asked for its version, as Frigate's own container
health check does. A camera is online while those stats have frames coming from it. A camera disabled in Frigate is
taken as meant to be, and isn't checked, and nor are a server's cameras while it isn't answering, since there's
nothing to tell from its stats.

A camera with video can still not be recorded, as when its recording stream has stalled, or its low quality one, from
Frigate 0.19. That isn't in the stats, so is followed over MQTT, as `Recording` has it.

Each is checked once a period. A failed check is tried again after the backoff, then after twice that, and so on,
and only once every retry has failed too is it notified, so a restart or a moment's trouble passes without a word.
Once notified, it's checked once a period again, and notified as back when it recovers, that notification taking the
place of the first. What's down is kept across a restart or a reload, so it's still notified as back after either.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field, replace
from datetime import timedelta
from enum import StrEnum
from typing import TYPE_CHECKING, Any

from homeassistant.components import mqtt
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_TYPE, STATE_OFF, STATE_ON
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_call_later, async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    CONF_HEALTH_BACKOFF,
    CONF_HEALTH_CHECK,
    CONF_HEALTH_INTERVAL,
    CONF_HEALTH_RETRIES,
    CONF_POWER_ENTITY,
    CONF_POWER_GRACE,
    CONF_SOURCE_ENTRY_ID,
    CONF_SOURCE_NAME,
    CONF_STATUS_CHECK,
    DEFAULT_POWER_GRACE,
    DOMAIN,
    FRIGATE_DOMAIN,
    TYPE_CAMERA,
)
from .entries import entry_name
from .frigate import (
    camera_enabled,
    camera_has_video,
    camera_records,
    frigate_client,
    frigate_config,
    frigate_coordinator,
    topic_prefix,
)
from .notifier import async_notify_message
from .texts import (
    CAMERA_DOWN,
    CAMERA_DOWN_SPOKEN,
    CAMERA_DOWN_TITLE,
    CAMERA_UP,
    CAMERA_UP_TITLE,
    HEALTH_DOWN,
    HEALTH_DOWN_SPOKEN,
    HEALTH_DOWN_TITLE,
    HEALTH_UP,
    HEALTH_UP_TITLE,
    RECORDING_DOWN,
    RECORDING_DOWN_SPOKEN,
    RECORDING_DOWN_TITLE,
    RECORDING_UP,
    RECORDING_UP_TITLE,
    SUB_STREAM,
    async_load_texts,
    said_duration,
    text,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping
    from datetime import datetime

    from homeassistant.components.mqtt import ReceiveMessage
    from homeassistant.config_entries import ConfigEntry

_LOGGER = logging.getLogger(__name__)

PRIORITY_DOWN = "high"
# sounding, rather than silently taking the place of the failure's notification
PRIORITY_UP = "medium"
STORE_VERSION = 1
# what's down, by config entry, and since when, so a restart or a reload still says when it's back
STORE_KEY = f"{DOMAIN}.health"
# a Frigate entry that can't be set up is as good as a failed check, the Frigate integration having failed to reach it
_FAILED_SETUP = (ConfigEntryState.SETUP_RETRY, ConfigEntryState.SETUP_ERROR)
# where Frigate says whether each camera is enabled, as `ON` or `OFF`, as it's switched
ENABLED_TOPIC = "{prefix}/+/enabled/state"
# whether each camera's recording is switched on, in the same way
RECORDINGS_TOPIC = "{prefix}/+/recordings/state"
# how each of a camera's recorded streams is, `online`, `offline` or `disabled`, the second only from Frigate 0.19
ROLE_RECORD = "record"
ROLE_RECORD_SUB = "record_sub"
RECORD_ROLES = (ROLE_RECORD, ROLE_RECORD_SUB)
STATUS_TOPIC = "{prefix}/+/status/{role}"
ONLINE = "online"
OFFLINE = "offline"
# seconds recording has to have been failing for, as Frigate last said it was, before it's notified
RECORDING_FAILING = 180
# seconds recording has to be online for, without a break, to be taken as working again. Longer than Frigate takes to
# notice that a stream it has restarted still isn't being recorded, 210 seconds, in which it says it's online
RECORDING_SETTLED = 600


@dataclass(frozen=True)
class HealthSettings:
    enabled: bool = True
    interval: int = 60
    retries: int = 3
    # 30, 60 then 120 seconds, so a Frigate restart or upgrade passes without a word
    backoff: int = 30

    @classmethod
    def from_options(cls, options: Mapping[str, Any]) -> HealthSettings:
        default = cls()
        return cls(
            enabled=bool(options.get(CONF_HEALTH_CHECK, default.enabled)),
            interval=max(1, int(options.get(CONF_HEALTH_INTERVAL, default.interval))),
            retries=max(0, int(options.get(CONF_HEALTH_RETRIES, default.retries))),
            backoff=max(1, int(options.get(CONF_HEALTH_BACKOFF, default.backoff))),
        )


class Change(StrEnum):
    DOWN = "down"
    UP = "up"


class Power(StrEnum):
    """Whether what powers a camera says it should have video"""

    ON = "on"
    OFF = "off"
    STARTING = "starting"


class Kind(StrEnum):
    SERVER = "server"
    CAMERA = "camera"
    RECORDING = "recording"


@dataclass
class Health:
    """The checks of one server or camera, with no Home Assistant in it"""

    settings: HealthSettings
    failures: int = 0
    down: bool = False
    # when the first of the failures was
    failing_since: float | None = None

    def on_result(self, ok: bool, now: float) -> tuple[Change | None, float | None]:
        """What's changed with a check, if anything, and how long until the next one when it's a retry, rather
        than the next of the period"""
        if ok:
            was_down = self.down
            self.failures, self.down = 0, False
            if not was_down:
                self.failing_since = None
            return (Change.UP if was_down else None), None
        self.failures += 1
        if self.failing_since is None:
            self.failing_since = now
        if self.down:
            return None, None
        if self.failures > self.settings.retries:
            self.down = True
            return Change.DOWN, None
        return None, float(self.settings.backoff * 2 ** (self.failures - 1))


@dataclass
class Recording:
    """The recording of one of a camera's streams, by what Frigate says of it, with no Home Assistant in it

    Frigate says a stalled stream is `offline` only for the second it takes to restart it, then `online` until it
    notices there's still nothing recorded, minutes later, and so on. So it's failing from when it's first `offline`
    until it's been `online` for longer than that takes, and one hiccup, `offline` only once, is never notified"""

    online_since: float | None = None
    failing_since: float | None = None
    last_offline: float = 0.0

    def on_status(self, status: str, now: float) -> None:
        if status == ONLINE:
            if self.online_since is None:
                self.online_since = now
        elif status == OFFLINE:
            if self.settled(now) or self.failing_since is None:
                self.failing_since = now
            self.online_since, self.last_offline = None, now
        else:
            # disabled, along with the camera
            self.forget()

    def forget(self) -> None:
        self.online_since = self.failing_since = None

    def settled(self, now: float) -> bool:
        return self.online_since is not None and now - self.online_since >= RECORDING_SETTLED

    def working(self, now: float) -> bool | None:
        """Whether it's being recorded, or nothing while there's no telling yet"""
        if self.settled(now):
            return True
        if self.failing_since is not None and self.last_offline - self.failing_since >= RECORDING_FAILING:
            return False
        return None


@dataclass(frozen=True)
class Subject:
    """A Frigate server, or a camera of one, or the recording of one of a camera's streams, as notified"""

    kind: Kind
    name: str
    server_id: str
    # the camera's name as Frigate has it, and its entry's options, for who is told
    camera: str | None = None
    options: Mapping[str, Any] = field(default_factory=dict, compare=False)
    # said after the name in writing only, such as a server's address
    detail: str | None = None
    # which of the camera's streams, for its recording
    role: str | None = None

    def said(self, spoken: bool = False) -> str:
        return f"{self.name} ({self.detail})" if self.detail and not spoken else self.name


FRIGATE_NAME = "Frigate"


def server_names(title: str, url: object) -> tuple[str, str | None]:
    """What a Frigate server is called: its entry's title, unless that's only its address, as the Frigate integration
    titles it, when it's Frigate, with the address said after it in writing, an address read out being no name"""
    address = str(url or "").partition("://")[2].rstrip("/") or str(url or "")
    if title and title in (str(url or ""), address):
        return FRIGATE_NAME, title
    return title or FRIGATE_NAME, None


@dataclass
class HealthMonitor:
    """The checks of every Frigate server, unless switched off, and of each camera with its own check on, for the
    global settings entry, keyed by the server's or camera's config entry"""

    hass: HomeAssistant
    entry: ConfigEntry
    settings: HealthSettings
    states: dict[str, Health] = field(default_factory=dict)
    subjects: dict[str, Subject] = field(default_factory=dict)
    # whether each camera is enabled, by topic prefix and camera, as Frigate last said over MQTT
    enabled: dict[tuple[str, str], bool] = field(default_factory=dict)
    # and whether its recording is, in the same way
    records: dict[tuple[str, str], bool] = field(default_factory=dict)
    # by topic prefix, camera and role
    recordings: dict[tuple[str, str, str], Recording] = field(default_factory=dict)
    _retries: dict[str, CALLBACK_TYPE] = field(default_factory=dict)
    _checking: set[str] = field(default_factory=set)
    _subscribed: dict[str, list[CALLBACK_TYPE]] = field(default_factory=dict)
    _subscribing: bool = False
    _stop_interval: CALLBACK_TYPE | None = None
    _store: Store[dict[str, Any]] | None = None

    @callback
    def async_start(self) -> CALLBACK_TYPE:
        """Check everything once a period, returning what stops it"""
        self._stop_interval = async_track_time_interval(
            self.hass, self._due, timedelta(seconds=self.settings.interval), name=f"{DOMAIN} health check"
        )
        self._store = Store(self.hass, STORE_VERSION, STORE_KEY)
        self.entry.async_create_background_task(self.hass, self._async_restore(), f"{DOMAIN} health restore")
        self._subscribe()
        return self.async_stop

    async def _async_restore(self) -> None:
        """What was down before a restart or a reload, so it's notified as back, and not as down again"""
        if self._store is None or not isinstance(stored := await self._store.async_load(), dict):
            return
        for key, since in (stored.get("down") or {}).items():
            if isinstance(since, (int, float)) and key not in self.states:
                self.states[key] = Health(
                    self.settings, failures=self.settings.retries + 1, down=True, failing_since=float(since)
                )

    @callback
    def _save(self) -> None:
        if self._store is None:
            return
        down = {key: health.failing_since for key, health in self.states.items() if health.down}
        self.entry.async_create_background_task(
            self.hass, self._store.async_save({"down": down}), f"{DOMAIN} health save"
        )

    @callback
    def async_stop(self) -> None:
        if self._stop_interval is not None:
            self._stop_interval()
            self._stop_interval = None
        for cancel in [*self._retries.values(), *(each for stop in self._subscribed.values() for each in stop)]:
            cancel()
        self._retries.clear()
        self._subscribed.clear()

    def diagnostics(self) -> dict[str, Any]:
        return {
            key: {"kind": subject.kind, "name": subject.name, "failures": health.failures, "down": health.down}
            for key, subject in self.subjects.items()
            if (health := self.states.get(key)) is not None
        }

    @callback
    def _wanted(self) -> dict[str, Subject]:
        subjects: dict[str, Subject] = {}
        if self.settings.enabled:
            for entry in self.hass.config_entries.async_entries(FRIGATE_DOMAIN, include_disabled=False):
                name, detail = server_names(entry.title, entry.data.get("url"))
                subjects[entry.entry_id] = Subject(Kind.SERVER, name, entry.entry_id, detail=detail)
        for entry in self.hass.config_entries.async_entries(DOMAIN, include_disabled=False):
            if entry.data.get(CONF_TYPE) == TYPE_CAMERA and entry.options.get(CONF_STATUS_CHECK, True):
                subjects[entry.entry_id] = Subject(
                    Kind.CAMERA,
                    entry_name(entry),
                    entry.data[CONF_SOURCE_ENTRY_ID],
                    entry.data[CONF_SOURCE_NAME],
                    dict(entry.options),
                )
                for role in RECORD_ROLES:
                    subjects[f"{entry.entry_id}_{role}"] = replace(
                        subjects[entry.entry_id], kind=Kind.RECORDING, role=role
                    )
        return subjects

    @callback
    def _due(self, now: datetime | None = None) -> None:
        """Each check of the period, but for one already under way or waiting on a retry"""
        self.subjects = self._wanted()
        if gone := set(self.states) - set(self.subjects):
            for key in gone:
                del self.states[key]
            self._save()
        for key in set(self.subjects) - set(self._retries) - self._checking:
            self._check(key)
        self._subscribe()

    @callback
    def _check(self, key: str) -> None:
        if key not in self.subjects:
            return
        self._checking.add(key)
        self.entry.async_create_background_task(self.hass, self._async_check(key), f"{DOMAIN} health check {key}")

    async def _async_check(self, key: str) -> None:
        subject = self.subjects[key]
        try:
            if subject.kind is not Kind.SERVER:
                power = self._power(subject)
                if power is Power.OFF or not self._camera_enabled(subject) or not self._recorded(subject):
                    # switched off on purpose, so neither offline nor back
                    if (was := self.states.pop(key, None)) is not None and was.down:
                        self._save()
                    return
                if power is Power.STARTING:
                    # still starting up, so no telling yet, and whatever was known kept
                    return
            ok = await self._async_probe(subject)
        finally:
            self._checking.discard(key)
        if self._stop_interval is None:
            return
        if ok is None:
            # no telling, as while its server isn't answering, so failures not yet notified are forgotten, rather than
            # counted with those after, and the camera given its every retry again once there's telling
            if (health := self.states.get(key)) is not None and not health.down:
                del self.states[key]
            return
        # what Frigate says of a recording already allows for a hiccup, so isn't tried again
        settings = replace(self.settings, retries=0) if subject.kind is Kind.RECORDING else self.settings
        health = self.states.setdefault(key, Health(settings))
        now = time.time()
        change, retry_in = health.on_result(ok, now)
        if retry_in is not None:
            _LOGGER.debug("CAMERA_AUTONOTIFY %s failed its check, trying again in %ss", subject.name, retry_in)

            @callback
            def retry(_now: datetime) -> None:
                self._retries.pop(key, None)
                self._check(key)

            self._retries[key] = async_call_later(self.hass, retry_in, retry)
        if change is not None:
            self._save()
            await self._async_notify(key, subject, health, change, now)

    async def _async_probe(self, subject: Subject) -> bool | None:
        """Whether the server answers, or the camera has video, or nothing when there's no telling, the server's
        entry not set up yet or unloaded, or for a camera, its server not answering"""
        server = self.hass.config_entries.async_get_entry(subject.server_id)
        if server is None or server.disabled_by is not None:
            return None
        if server.state in _FAILED_SETUP:
            return False if subject.kind is Kind.SERVER else None
        if server.state is not ConfigEntryState.LOADED:
            return None
        coordinator = frigate_coordinator(self.hass, subject.server_id)
        if subject.kind is not Kind.SERVER:
            if coordinator is None or not coordinator.last_update_success or subject.camera is None:
                return None
            has_video = camera_has_video(coordinator.data, subject.camera)
            if subject.kind is Kind.CAMERA:
                return has_video
            # not without video, which is notified itself
            recording = self._recording(subject)
            return recording.working(time.time()) if recording is not None and has_video else None
        if coordinator is not None:
            # polled by the Frigate integration anyway, every few seconds
            return coordinator.last_update_success
        if (client := frigate_client(self.hass, subject.server_id)) is None:
            return None
        try:
            await client.async_get_version()
        except Exception as error:
            # FrigateApiClientError, for a timeout, a connection refused or an error status, logged by the client itself
            _LOGGER.debug("CAMERA_AUTONOTIFY Frigate %s health check failed: %s", subject.name, error)
            return False
        return True

    @callback
    def _power(self, subject: Subject) -> Power:
        """As the entity powering the camera is, if it has one, taken as on when there's no telling, the entity
        missing, unavailable or unknown, so a fault with the switch can't hide the camera being offline"""
        entity_id = subject.options.get(CONF_POWER_ENTITY)
        if not entity_id or (state := self.hass.states.get(entity_id)) is None:
            return Power.ON
        if state.state == STATE_OFF:
            return Power.OFF
        if state.state != STATE_ON:
            return Power.ON
        grace = max(0, int(subject.options.get(CONF_POWER_GRACE, DEFAULT_POWER_GRACE)))
        if (dt_util.utcnow() - state.last_changed).total_seconds() < grace:
            return Power.STARTING
        return Power.ON

    @callback
    def _camera_enabled(self, subject: Subject) -> bool:
        """As Frigate last said over MQTT, or else as its config was when the Frigate integration read it"""
        config = frigate_config(self.hass, subject.server_id)
        camera = subject.camera or ""
        said = self.enabled.get((topic_prefix(config), camera))
        return said if said is not None else camera_enabled(config, camera)

    def _recording(self, subject: Subject) -> Recording | None:
        prefix = topic_prefix(frigate_config(self.hass, subject.server_id))
        return self.recordings.get((prefix, subject.camera or "", subject.role or ""))

    @callback
    def _recorded(self, subject: Subject) -> bool:
        """For a camera's recording, whether it's switched on, as Frigate last said over MQTT, or else as in its
        config, and so for anything else"""
        if subject.kind is not Kind.RECORDING:
            return True
        config = frigate_config(self.hass, subject.server_id)
        said = self.records.get((topic_prefix(config), subject.camera or ""))
        return said if said is not None else camera_records(config, subject.camera or "")

    @callback
    def _on_recording(self, prefix: str, camera: str, role: str, status: str) -> None:
        """What Frigate says of the recording of a camera's stream, forgotten while the camera has no video, as it
        can't be recorded either, so it has as long as any other to start again once it's back"""
        recording = self.recordings.setdefault((prefix, camera, role), Recording())
        if status == OFFLINE and not self._has_video(prefix, camera):
            recording.forget()
            return
        recording.on_status(status, time.time())

    @callback
    def _has_video(self, prefix: str, camera: str) -> bool:
        """Whether the server with the topic prefix has video from a camera, taken as so when there's no telling"""
        for entry in self.hass.config_entries.async_entries(FRIGATE_DOMAIN, include_disabled=False):
            if topic_prefix(frigate_config(self.hass, entry.entry_id)) == prefix:
                coordinator = frigate_coordinator(self.hass, entry.entry_id)
                if coordinator is not None and camera_has_video(coordinator.data, camera) is False:
                    return False
        return True

    @callback
    def _subscribe(self) -> None:
        """To whether each camera is enabled and recorded, and how its recording is, for every Frigate server's topic prefix not already followed"""
        if self._subscribing or self._stop_interval is None:
            return
        prefixes = {
            topic_prefix(frigate_config(self.hass, entry.entry_id))
            for entry in self.hass.config_entries.async_entries(FRIGATE_DOMAIN, include_disabled=False)
            if frigate_config(self.hass, entry.entry_id) is not None
        } - set(self._subscribed)
        if prefixes:
            self._subscribing = True
            self.entry.async_create_background_task(
                self.hass, self._async_subscribe(prefixes), f"{DOMAIN} health check subscribe"
            )

    def _handlers(self, prefix: str) -> dict[str, Callable[[ReceiveMessage], None]]:
        """What's done with each topic of a Frigate server, the camera being the level of the topic before its last
        two"""

        def said(message: ReceiveMessage) -> tuple[str, str]:
            payload = message.payload
            text = payload.decode(errors="replace") if isinstance(payload, (bytes, bytearray)) else str(payload)
            return message.topic.split("/")[-3], text.strip()

        @callback
        def enabled(message: ReceiveMessage) -> None:
            camera, state = said(message)
            self.enabled[(prefix, camera)] = state.upper() == "ON"

        @callback
        def records(message: ReceiveMessage) -> None:
            camera, state = said(message)
            self.records[(prefix, camera)] = state.upper() == "ON"
            if not self.records[(prefix, camera)]:
                for role in RECORD_ROLES:
                    self.recordings.pop((prefix, camera, role), None)

        @callback
        def status(message: ReceiveMessage) -> None:
            camera, state = said(message)
            self._on_recording(prefix, camera, message.topic.rpartition("/")[2], state.lower())

        return {
            ENABLED_TOPIC.format(prefix=prefix): enabled,
            RECORDINGS_TOPIC.format(prefix=prefix): records,
            **{STATUS_TOPIC.format(prefix=prefix, role=role): status for role in RECORD_ROLES},
        }

    async def _async_subscribe(self, prefixes: set[str]) -> None:
        try:
            if not await mqtt.async_wait_for_mqtt_client(self.hass):
                return
            for prefix in prefixes:
                # each kept as it's made, so what's been subscribed to is undone if another fails
                stop = self._subscribed.setdefault(prefix, [])
                for topic, handle in self._handlers(prefix).items():
                    unsubscribe = await mqtt.async_subscribe(self.hass, topic, handle)
                    if self._stop_interval is None:
                        unsubscribe()
                        return
                    stop.append(unsubscribe)
        except HomeAssistantError as error:
            _LOGGER.debug("CAMERA_AUTONOTIFY Whether cameras are enabled and recorded can't be followed: %s", error)
        finally:
            self._subscribing = False

    async def _async_notify(self, key: str, subject: Subject, health: Health, change: Change, now: float) -> None:
        await async_load_texts(self.hass)
        since = health.failing_since if health.failing_since is not None else now
        tag = f"{DOMAIN}_health_{key}"
        if change is Change.UP:
            health.failing_since = None
        key_name = "server" if subject.kind is Kind.SERVER else "camera"
        names, spoken_names = {key_name: subject.said()}, {key_name: subject.said(spoken=True)}
        if subject.role == ROLE_RECORD_SUB:
            names = spoken_names = {key_name: text(self.hass, SUB_STREAM, camera=subject.said())}
        if subject.kind is Kind.SERVER:
            down_title, down, spoken_down = HEALTH_DOWN_TITLE, HEALTH_DOWN, HEALTH_DOWN_SPOKEN
            up_title, up = HEALTH_UP_TITLE, HEALTH_UP
        elif subject.kind is Kind.RECORDING:
            down_title, down, spoken_down = RECORDING_DOWN_TITLE, RECORDING_DOWN, RECORDING_DOWN_SPOKEN
            up_title, up = RECORDING_UP_TITLE, RECORDING_UP
        else:
            down_title, down, spoken_down = CAMERA_DOWN_TITLE, CAMERA_DOWN, CAMERA_DOWN_SPOKEN
            up_title, up = CAMERA_UP_TITLE, CAMERA_UP
        took = said_duration(self.hass, now - since)
        if change is Change.DOWN:
            _LOGGER.warning("CAMERA_AUTONOTIFY %s %s is down", subject.kind, subject.said())
            local = dt_util.as_local(dt_util.utc_from_timestamp(since)).strftime("%H:%M")
            title, message = text(self.hass, down_title, **names), text(self.hass, down, **names, since=local)
            spoken = text(self.hass, spoken_down, **spoken_names, duration=took)
            priority = PRIORITY_DOWN
        else:
            _LOGGER.info("CAMERA_AUTONOTIFY %s %s is back", subject.kind, subject.said())
            title, message = text(self.hass, up_title, **names), text(self.hass, up, **names, duration=took)
            spoken = text(self.hass, up, **spoken_names, duration=took)
            priority = PRIORITY_UP
        # the title then the message, as a voice assistant says it, never an address nor a clock time
        said = f"{text(self.hass, up_title if change is not Change.DOWN else down_title, **spoken_names)}. {spoken}"
        await async_notify_message(self.hass, title, message, priority, tag, subject.options, {"spoken_message": said})


@callback
def async_start_health_check(hass: HomeAssistant, entry: ConfigEntry) -> HealthMonitor:
    """The checks for the global settings entry, stopped as it unloads, of the servers unless switched off there, and
    of each camera with its own check on"""
    monitor = HealthMonitor(hass, entry, HealthSettings.from_options(entry.options))
    entry.async_on_unload(monitor.async_start())
    return monitor
