"""Find Frigate cameras, and zones if wanted, anpr2mqtt's cameras, Home Assistant's image processing entities, and ONVIF
cameras, and set each up or offer it as a discovered config entry, and LLM Vision's analyzers, set up without asking"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from homeassistant.config_entries import (
    SIGNAL_CONFIG_ENTRY_CHANGED,
    SOURCE_IMPORT,
    SOURCE_INTEGRATION_DISCOVERY,
    ConfigEntry,
    ConfigEntryChange,
)
from homeassistant.const import CONF_DEVICE_ID, CONF_NAME, CONF_TYPE
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import discovery_flow
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.start import async_at_started

from .const import (
    CONF_ANALYZER_SERVICE,
    CONF_ANPR2MQTT_DISCOVER,
    CONF_ANPR2MQTT_SILENT,
    CONF_AUTO_DISCOVER,
    CONF_DISCOVER_ZONES,
    CONF_FRIGATE_DISCOVER,
    CONF_FRIGATE_SILENT,
    CONF_IMAGE_PROCESSING_DISCOVER,
    CONF_IMAGE_PROCESSING_EVENTS,
    CONF_IMAGE_PROCESSING_SILENT,
    CONF_LLMVISION_DISCOVER,
    CONF_LLMVISION_FRAMES,
    CONF_LLMVISION_MODEL,
    CONF_LLMVISION_PROVIDER,
    CONF_LLMVISION_USE,
    CONF_LLMVISION_WIDTH,
    CONF_ONVIF_DISCOVER,
    CONF_SOURCE,
    CONF_SOURCE_ENTRY_ID,
    CONF_SOURCE_NAME,
    DOMAIN,
    FRIGATE_DOMAIN,
    LLMVISION_DOMAIN,
    ONVIF_DOMAIN,
    SOURCE_ANPR2MQTT,
    SOURCE_FRIGATE,
    SOURCE_IMAGE_PROCESSING,
    SOURCE_ONVIF,
    TYPE_ANPR,
    TYPE_ANPR_EVENT,
    TYPE_CAMERA,
    TYPE_DISCOVERY,
    TYPE_IMAGE_ANALYZER,
    TYPE_IMAGE_PROCESSING,
    TYPE_ONVIF,
    TYPE_VIDEO_ANALYZER,
    TYPE_ZONE,
    VISION_LLMVISION,
)
from .imaging import IMAGE_PROCESSING_DOMAIN, kind_of

if TYPE_CHECKING:
    from homeassistant.helpers.entity_registry import EventEntityRegistryUpdatedData

CAMERA_DOMAIN = "camera"
# where each kind of entry is from, a Frigate camera or zone otherwise
SOURCES = {
    TYPE_ANPR: SOURCE_ANPR2MQTT,
    TYPE_ANPR_EVENT: SOURCE_ANPR2MQTT,
    TYPE_IMAGE_PROCESSING: SOURCE_IMAGE_PROCESSING,
    TYPE_ONVIF: SOURCE_ONVIF,
}
# the unique id the Frigate integration gives a camera's entity, `{entry_id}:camera:{name}`, the name as in Frigate
CAMERA_UNIQUE_ID = ":camera:"


@dataclass(frozen=True)
class Found:
    """A Frigate camera or zone, each a device of the Frigate integration, an anpr2mqtt sensor, an image processing
    entity, with what it finds, or an ONVIF camera"""

    device_id: str
    name: str
    type: str
    source_entry_id: str
    # the camera's name as Frigate has it, as reviews give it, or a zone's as slugified for its device, since reviews
    # give a zone as written in the Frigate config, with whatever case it has there
    source_name: str
    events: tuple[str, ...] = field(default=())


def found_data(found: Found) -> dict[str, Any]:
    """What the config flow is given of what's found"""
    return {
        CONF_DEVICE_ID: found.device_id,
        CONF_NAME: found.name,
        CONF_TYPE: found.type,
        CONF_SOURCE: SOURCES.get(found.type, SOURCE_FRIGATE),
        CONF_SOURCE_ENTRY_ID: found.source_entry_id,
        CONF_SOURCE_NAME: found.source_name,
    }


def device_name(device: dr.DeviceEntry) -> str:
    return device.name_by_user or device.name or device.id


@callback
def find_cameras(hass: HomeAssistant) -> list[Found]:
    """The device of each Frigate camera, known by its camera entity"""
    device_registry = dr.async_get(hass)
    found: list[Found] = []
    for entity in er.async_get(hass).entities.values():
        if entity.platform != FRIGATE_DOMAIN or entity.domain != CAMERA_DOMAIN or entity.disabled:
            continue
        source_entry_id, sep, camera = entity.unique_id.partition(CAMERA_UNIQUE_ID)
        device = device_registry.async_get(entity.device_id) if entity.device_id else None
        if not sep or not isinstance(device, dr.DeviceEntry):
            continue
        found.append(Found(device.id, device_name(device), TYPE_CAMERA, source_entry_id, camera))
    return found


@callback
def find_zones(hass: HomeAssistant) -> list[Found]:
    """The device of each Frigate zone, the devices of a Frigate server that are neither the server nor a camera"""
    device_registry = dr.async_get(hass)
    cameras = {camera.device_id for camera in find_cameras(hass)}
    found: list[Found] = []
    for entry in hass.config_entries.async_entries(FRIGATE_DOMAIN):
        prefix = f"{entry.entry_id}:"
        for device in dr.async_entries_for_config_entry(device_registry, entry.entry_id):
            if device.id in cameras or device.disabled:
                continue
            zone = next(
                (
                    value[len(prefix) :]
                    for domain, value in device.identifiers
                    if domain == FRIGATE_DOMAIN and value.startswith(prefix)
                ),
                None,
            )
            if zone:
                found.append(Found(device.id, device_name(device), TYPE_ZONE, entry.entry_id, zone))
    return found


MQTT_DOMAIN = "mqtt"
SENSOR_DOMAIN = "sensor"
EVENT_DOMAIN = "event"
BINARY_SENSOR_DOMAIN = "binary_sensor"
# each of anpr2mqtt's entities by its domain: a plate sensor, or another event, such as a face, from anpr2mqtt 1.4.0
ANPR_TYPES = {SENSOR_DOMAIN: TYPE_ANPR, EVENT_DOMAIN: TYPE_ANPR_EVENT}


@callback
def find_anpr(hass: HomeAssistant) -> list[Found]:
    """Each plate sensor or event entity of anpr2mqtt's, one per camera and event, known by its device's manufacturer
    and model, so the sensors of its targets, which have no device, and anything else of MQTT's are left out"""
    device_registry = dr.async_get(hass)
    found: list[Found] = []
    for entity in er.async_get(hass).entities.values():
        if entity.platform != MQTT_DOMAIN or entity.domain not in ANPR_TYPES or entity.disabled or not entity.device_id:
            continue
        device = device_registry.async_get(entity.device_id)
        if (
            not isinstance(device, dr.DeviceEntry)
            or device.manufacturer != "Rhizomatics"
            or device.model != "anpr2mqtt"
        ):
            continue
        name = entity.name or entity.original_name or entity.entity_id
        found.append(
            Found(device.id, str(name), ANPR_TYPES[entity.domain], entity.config_entry_id or "", entity.unique_id)
        )
    return found


@callback
def find_image_processing(hass: HomeAssistant) -> list[Found]:
    """Each image processing entity whose device class says it finds plates or faces, by its state, as Home Assistant's
    Core interface has it"""
    found: list[Found] = []
    for state in hass.states.async_all(IMAGE_PROCESSING_DOMAIN):
        if kind := kind_of(state.attributes.get("device_class")):
            found.append(Found("", state.name, TYPE_IMAGE_PROCESSING, "", state.entity_id, (kind,)))
    return found


@callback
def find_onvif(hass: HomeAssistant) -> list[Found]:
    """Each ONVIF camera, one to each of the ONVIF integration's entries, whether or not it has any events yet"""
    registry = dr.async_get(hass)
    return [
        Found(device.id, device_name(device), TYPE_ONVIF, entry.entry_id, device_name(device))
        for entry in hass.config_entries.async_entries(ONVIF_DOMAIN, include_ignore=False, include_disabled=False)
        if (device := next(iter(dr.async_entries_for_config_entry(registry, entry.entry_id)), None)) is not None
    ]


@callback
def event_entities(hass: HomeAssistant, source_entry_id: str) -> dict[str, er.RegistryEntry]:
    """The entities of an ONVIF camera's events, by their unique ids, so a renamed one is still found. Its sensors,
    such as its processor usage, aren't events, and nor are its switches"""
    entities = [
        e for e in er.async_entries_for_config_entry(er.async_get(hass), source_entry_id) if e.disabled_by is None
    ]
    # an `event` last, taking the place of the `binary_sensor` the same event had in an earlier Home Assistant
    return {e.unique_id: e for domain in (BINARY_SENSOR_DOMAIN, EVENT_DOMAIN) for e in entities if e.domain == domain}


# LLM Vision's analyzers, by their kind, as titled, and the settings of each that 1.4.0-beta8 had for LLM Vision in
# Global Settings, to start from, the frames only for clips
LLMVISION_ANALYZERS = {
    TYPE_IMAGE_ANALYZER: "LLM Vision Image Analysis",
    TYPE_VIDEO_ANALYZER: "LLM Vision Video Analysis",
}
LLMVISION_SETTINGS = {
    TYPE_IMAGE_ANALYZER: (CONF_LLMVISION_PROVIDER, CONF_LLMVISION_MODEL, CONF_LLMVISION_WIDTH),
    TYPE_VIDEO_ANALYZER: (CONF_LLMVISION_PROVIDER, CONF_LLMVISION_MODEL, CONF_LLMVISION_WIDTH, CONF_LLMVISION_FRAMES),
}
# what the config flow is given of an analyzer found, its settings to start from
ANALYZER_OPTIONS = "options"


@callback
def find_analyzers(hass: HomeAssistant, options: Mapping[str, Any]) -> list[dict[str, Any]]:
    """LLM Vision's image and video analyzers, once it's installed, with its settings in Global Settings as
    1.4.0-beta8 had them"""
    if not hass.config_entries.async_entries(LLMVISION_DOMAIN, include_ignore=False):
        return []
    return [
        {
            CONF_NAME: title,
            CONF_TYPE: kind,
            CONF_ANALYZER_SERVICE: VISION_LLMVISION,
            ANALYZER_OPTIONS: {key: options[key] for key in LLMVISION_SETTINGS[kind] if options.get(key)},
        }
        for kind, title in LLMVISION_ANALYZERS.items()
    ]


@dataclass(frozen=True)
class SourceDiscovery:
    """Whether a source's cameras and the like are found, and if so, set up without asking rather than offered as
    discovered, as Home Assistant offers any device found"""

    find: bool = True
    silent: bool = False


# each kind of entry by the source whose settings it follows
FRIGATE = "frigate"
ANPR2MQTT = "anpr2mqtt"
IMAGE_PROCESSING = "image_processing"
ONVIF = "onvif"
LLMVISION = "llmvision"
SOURCE_OF = {
    TYPE_ANPR: ANPR2MQTT,
    TYPE_ANPR_EVENT: ANPR2MQTT,
    TYPE_IMAGE_PROCESSING: IMAGE_PROCESSING,
    TYPE_ONVIF: ONVIF,
}


def discovery_settings(options: Mapping[str, Any]) -> dict[str, SourceDiscovery]:
    """Each source's choices in Global Settings, Frigate's and image processing's set up without asking where the one
    choice of earlier versions was on, until saved again"""
    legacy = bool(options.get(CONF_AUTO_DISCOVER, False))
    return {
        FRIGATE: SourceDiscovery(
            bool(options.get(CONF_FRIGATE_DISCOVER, True)), bool(options.get(CONF_FRIGATE_SILENT, legacy))
        ),
        ANPR2MQTT: SourceDiscovery(
            bool(options.get(CONF_ANPR2MQTT_DISCOVER, True)), bool(options.get(CONF_ANPR2MQTT_SILENT, False))
        ),
        IMAGE_PROCESSING: SourceDiscovery(
            bool(options.get(CONF_IMAGE_PROCESSING_DISCOVER, True)),
            bool(options.get(CONF_IMAGE_PROCESSING_SILENT, legacy)),
        ),
        # never without asking, there being nothing to notify until its events are chosen
        ONVIF: SourceDiscovery(bool(options.get(CONF_ONVIF_DISCOVER, True))),
        # always without asking, an analyzer sending nothing until a camera does, and not where 1.4.0-beta8 had LLM
        # Vision switched off, until saved again
        LLMVISION: SourceDiscovery(
            bool(options.get(CONF_LLMVISION_DISCOVER, options.get(CONF_LLMVISION_USE, True))), silent=True
        ),
    }


@callback
def _global_options(hass: HomeAssistant) -> Mapping[str, Any] | None:
    """Global Settings' choices, nothing found while it's disabled or deleted"""
    for entry in hass.config_entries.async_entries(DOMAIN, include_disabled=False):
        if entry.data.get(CONF_TYPE) == TYPE_DISCOVERY:
            return entry.options
    return None


@callback
def async_discover(hass: HomeAssistant) -> None:
    """Offer each camera, zone and source found as discovered, or set it up without asking, by its source's choices,
    and zones only if wanted"""
    options = _global_options(hass)
    if options is None:
        return
    settings = discovery_settings(options)
    found: list[Found] = []
    if settings[FRIGATE].find:
        found += find_cameras(hass) + (find_zones(hass) if options.get(CONF_DISCOVER_ZONES) else [])
    if settings[ANPR2MQTT].find:
        found += find_anpr(hass)
    if settings[IMAGE_PROCESSING].find:
        found += find_image_processing(hass)
    if settings[ONVIF].find:
        # only once it has events to choose from
        found += [camera for camera in find_onvif(hass) if event_entities(hass, camera.source_entry_id)]
    for item in found:
        source = SOURCE_IMPORT if settings[SOURCE_OF.get(item.type, FRIGATE)].silent else SOURCE_INTEGRATION_DISCOVERY
        # those already configured, ignored or in progress are dropped by the flow's unique id
        discovery_flow.async_create_flow(hass, DOMAIN, context={"source": source}, data=flow_data(item))
    if settings[LLMVISION].find:
        for analyzer in find_analyzers(hass, options):
            discovery_flow.async_create_flow(hass, DOMAIN, context={"source": SOURCE_IMPORT}, data=analyzer)


def flow_data(item: Found) -> dict[str, Any]:
    """What the config flow is given of what's found, with what an image processing entity finds, by its device
    class"""
    data = found_data(item)
    if item.type == TYPE_IMAGE_PROCESSING:
        data[CONF_IMAGE_PROCESSING_EVENTS] = list(item.events)
    return data


@callback
def find_all(hass: HomeAssistant) -> list[dict[str, Any]]:
    """Everything that can be added by hand, whatever Global Settings has chosen to be found: each Frigate camera and
    zone, anpr2mqtt camera and event, image processing entity and ONVIF camera"""
    found = find_cameras(hass) + find_zones(hass) + find_anpr(hass) + find_image_processing(hass) + find_onvif(hass)
    return [flow_data(item) for item in found]


@callback
def async_start_discovery(hass: HomeAssistant) -> None:
    """Look for cameras now, again whenever Frigate, MQTT or ONVIF adds an entity, as for a new camera or zone, and once Home
    Assistant has started, for image processing entities, and for analyzers, whenever LLM Vision is added"""

    @callback
    def entity_registry_updated(event: Event[EventEntityRegistryUpdatedData]) -> None:
        if event.data["action"] != "create":
            return
        entity = er.async_get(hass).async_get(event.data["entity_id"])
        if entity is not None and entity.platform in (FRIGATE_DOMAIN, MQTT_DOMAIN, ONVIF_DOMAIN):
            async_discover(hass)

    hass.bus.async_listen(er.EVENT_ENTITY_REGISTRY_UPDATED, entity_registry_updated)

    @callback
    def config_entry_changed(change: ConfigEntryChange, entry: ConfigEntry) -> None:
        # LLM Vision installed, for its analyzers
        if change is ConfigEntryChange.ADDED and entry.domain == LLMVISION_DOMAIN:
            async_discover(hass)

    async_dispatcher_connect(hass, SIGNAL_CONFIG_ENTRY_CHANGED, config_entry_changed)
    async_discover(hass)

    @callback
    def started(_hass: HomeAssistant) -> None:
        # image processing entities, set up from YAML, often with no registry entry, and maybe only after this
        async_discover(hass)

    async_at_started(hass, started)
