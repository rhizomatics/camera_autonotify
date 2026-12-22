"""The sensors of a camera's entry, for a dashboard or an automation, and so the entry is listed with its entities on
the integration's page: Last notification, when it last notified what it saw, and where it's sent to an analyzer, Last
analysis, when the analyzer last looked, and how that went"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from homeassistant.components.sensor import RestoreSensor, SensorDeviceClass
from homeassistant.config_entries import SIGNAL_CONFIG_ENTRY_CHANGED, ConfigEntryChange
from homeassistant.const import CONF_TYPE, Platform
from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from .const import (
    ANALYZER_TYPES,
    CONF_ONVIF_LLMVISION_EVENTS,
    DEFAULT_ANPR_VISION_FLOW,
    DEFAULT_ONVIF_VISION_FLOW,
    DOMAIN,
    TYPE_ANPR,
    TYPE_ANPR_EVENT,
    TYPE_CAMERA,
    TYPE_ONVIF,
    TYPE_ZONE,
    VISION_FLOW_NONE,
)
from .device import source_device
from .entries import entry_name, sent_to_llmvision
from .hub import processed_severities
from .notifier import SIGNAL_NOTIFIED
from .vision import EVENTS_ANALYZER, SIGNAL_ANALYSED, THREAT_LEVELS, chosen_entry, flow

if TYPE_CHECKING:
    from datetime import datetime

    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import Context, HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback

    from .vision import Analysed

LAST_NOTIFICATION = "last_notification"
LAST_ANALYSIS = "last_analysis"
# nothing polled, changed only when a notification goes or an analysis is over
PARALLEL_UPDATES = 0

ATTR_RESULT = "result"
ATTR_ANALYZER = "analyzer"
ATTR_TITLE = "title"
ATTR_THREAT_LEVEL = "threat_level"
ATTR_SECONDS = "seconds"
ANALYSIS_ATTRIBUTES = (ATTR_RESULT, ATTR_ANALYZER, ATTR_TITLE, ATTR_THREAT_LEVEL, ATTR_SECONDS)


def analysed(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Whether anything the entry's camera sees is sent to an analyzer, by its settings and the analyzers there are"""
    kind = entry.data.get(CONF_TYPE)
    if kind in (TYPE_CAMERA, TYPE_ZONE):
        return bool(processed_severities(hass, entry))
    if kind == TYPE_ONVIF:
        sent, default = bool(entry.options.get(CONF_ONVIF_LLMVISION_EVENTS)), DEFAULT_ONVIF_VISION_FLOW
    elif kind in (TYPE_ANPR, TYPE_ANPR_EVENT):
        sent, default = sent_to_llmvision(entry), DEFAULT_ANPR_VISION_FLOW
    else:
        return False
    how, _ = flow(entry.options, default)
    return sent and how != VISION_FLOW_NONE and chosen_entry(hass, entry.options, EVENTS_ANALYZER) is not None


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([LastNotificationSensor(hass, entry)])
    if analysed(hass, entry):
        async_add_entities([LastAnalysisSensor(hass, entry)])
        return
    # not sent to an analyzer any more, so not left behind as unavailable
    registry = er.async_get(hass)
    if entity_id := registry.async_get_entity_id(Platform.SENSOR, DOMAIN, f"{entry.entry_id}_{LAST_ANALYSIS}"):
        registry.async_remove(entity_id)
    added = False

    @callback
    def config_entry_changed(_change: ConfigEntryChange, changed: ConfigEntry) -> None:
        """Its analyzer often made only after the camera is set up, or its events chosen in another of its entries"""
        nonlocal added
        own = changed.entry_id == entry.entry_id
        analyzer = changed.domain == DOMAIN and changed.data.get(CONF_TYPE) in ANALYZER_TYPES
        if not added and (own or analyzer) and analysed(hass, entry):
            added = True
            async_add_entities([LastAnalysisSensor(hass, entry)])

    entry.async_on_unload(async_dispatcher_connect(hass, SIGNAL_CONFIG_ENTRY_CHANGED, config_entry_changed))


class LastSensor(RestoreSensor):
    """When something last happened for a camera's entry, kept through a restart"""

    _attr_should_poll = False
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, key: str, name: str) -> None:
        self.entry_id = entry.entry_id
        self._attr_translation_key = key
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        source = source_device(hass, entry)
        if source is not None:
            # on the camera's own device, as its Last notification snapshot is
            self._attr_has_entity_name = True
            self.device_entry = source
        else:
            # an image processing entity, which has no device to say whose it is
            self._attr_name = f"{entry_name(entry)} {name}"

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if (last := await self.async_get_last_sensor_data()) is not None and last.native_value is not None:
            self._attr_native_value = last.native_value

    @callback
    def _happened(self, when: datetime, context: Context) -> None:
        self._attr_native_value = when
        # that of the action called, for the logbook to say what changed it
        self.async_set_context(context)
        self.async_write_ha_state()


class LastNotificationSensor(LastSensor):
    """When the camera last notified a review, plate, face or event, not changed by an update of one already sent, such
    as its GenAI description, nor by the camera's health"""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(hass, entry, LAST_NOTIFICATION, "Last notification")

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(async_dispatcher_connect(self.hass, SIGNAL_NOTIFIED.format(self.entry_id), self._happened))


class LastAnalysisSensor(LastSensor):
    """When an analyzer, such as LLM Vision, last looked at what the camera saw, whether or not anything was notified
    by it, with how it went: what it said, that nothing happened, or that it failed"""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(hass, entry, LAST_ANALYSIS, "Last analysis")
        self._attr_extra_state_attributes: dict[str, Any] = {}

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if (last := await self.async_get_last_state()) is not None:
            self._attr_extra_state_attributes = {
                key: last.attributes[key] for key in ANALYSIS_ATTRIBUTES if key in last.attributes
            }
        self.async_on_remove(async_dispatcher_connect(self.hass, SIGNAL_ANALYSED.format(self.entry_id), self._analysed))

    @callback
    def _analysed(self, found: Analysed) -> None:
        summary = found.answer.summary if found.answer is not None else None
        self._attr_extra_state_attributes = {
            ATTR_RESULT: found.result,
            ATTR_ANALYZER: found.analyzer,
            ATTR_TITLE: summary.title if summary is not None else None,
            ATTR_THREAT_LEVEL: THREAT_LEVELS[summary.threat_level] if summary is not None else None,
            ATTR_SECONDS: round(found.seconds, 1),
        }
        self._happened(found.when, found.context)
