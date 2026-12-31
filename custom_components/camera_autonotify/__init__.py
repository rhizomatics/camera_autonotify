"""Camera Auto Notify - automatic notifications for Frigate camera reviews"""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.components import mqtt
from homeassistant.const import CONF_TYPE, Platform
from homeassistant.exceptions import ConfigEntryError, ConfigEntryNotReady
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import issue_registry as ir

from .actions import async_listen
from .anpr import AnprWatcher, sensor_entity
from .anpr_events import AnprEventWatcher, event_entity
from .const import (
    ACTION_EXPORT_BEFORE,
    ACTION_KEEP,
    ACTIONS,
    ANALYZER_TYPES,
    CONF_ACTIONS,
    CONF_SOURCE_ENTRY_ID,
    DISCOVERY_TITLE,
    DISCOVERY_TITLE_BEFORE,
    DOMAIN,
    TYPE_ANPR,
    TYPE_ANPR_EVENT,
    TYPE_CAMERA,
    TYPE_DISCOVERY,
    TYPE_IMAGE_PROCESSING,
    TYPE_ONVIF,
    TYPE_ZONE,
)
from .device import async_remove_own_devices
from .discovery import async_discover, async_start_discovery
from .entries import ANPR_SUFFIX, FRIGATE_SUFFIX, SUFFIXES, SUFFIXES_BEFORE, entry_name, entry_title
from .frigate import frigate_config, topic_prefix
from .health import HealthMonitor, async_start_health_check
from .hub import ReviewWatcher, async_watch
from .image_source import ImageSourceWatcher
from .onvif import OnvifWatcher
from .services import async_register_services
from .summary import async_start_summaries
from .texts import async_load_texts

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.typing import ConfigType

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

# of a camera's or zone's entry, the Last snapshot camera only where an ANPR/ALPR entity is chosen
PLATFORMS: list[Platform] = [Platform.CAMERA, Platform.SENSOR]

# a camera's or zone's reviews, or the health checks of the discovery entry, unless switched off
type CameraAutoNotifyConfigEntry = ConfigEntry[
    ReviewWatcher | AnprWatcher | AnprEventWatcher | ImageSourceWatcher | OnvifWatcher | HealthMonitor | None
]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    await async_load_texts(hass)
    async_start_discovery(hass)
    # the buttons of notifications, for as long as Home Assistant runs
    async_listen(hass)
    async_register_services(hass)
    return True


# an entry whose source has gone for good, its Frigate or ONVIF entry deleted, or anpr2mqtt's entity for it removed, one repair
# for each such entry, until the entry is removed
ISSUE_SOURCE_GONE = "source_gone"


def _source_gone(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Whether the entry's source has gone for good, not only not ready yet. An image processing entity, often set up
    from YAML with no registry entry, may only turn up after starting, so isn't judged"""
    kind = entry.data.get(CONF_TYPE)
    if kind in (TYPE_CAMERA, TYPE_ZONE, TYPE_ONVIF, None):
        return hass.config_entries.async_get_entry(entry.data.get(CONF_SOURCE_ENTRY_ID, "")) is None
    if kind == TYPE_ANPR:
        return sensor_entity(hass, entry) is None
    if kind == TYPE_ANPR_EVENT:
        return event_entity(hass, entry) is None
    return False


def _issue_id(entry: ConfigEntry) -> str:
    return f"{ISSUE_SOURCE_GONE}_{entry.entry_id}"


async def async_setup_entry(hass: HomeAssistant, entry: CameraAutoNotifyConfigEntry) -> bool:
    entry.runtime_data = None
    if _source_gone(hass, entry):
        ir.async_create_issue(
            hass,
            DOMAIN,
            _issue_id(entry),
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=ISSUE_SOURCE_GONE,
            translation_placeholders={"name": entry_name(entry)},
        )
        raise ConfigEntryError(
            translation_domain=DOMAIN,
            translation_key=ISSUE_SOURCE_GONE,
            translation_placeholders={"name": entry_name(entry)},
        )
    ir.async_delete_issue(hass, DOMAIN, _issue_id(entry))
    if entry.data.get(CONF_TYPE) in ANALYZER_TYPES:
        # nothing to watch: each camera sending to it reads its settings as it does
        return True
    if entry.data.get(CONF_TYPE) == TYPE_DISCOVERY:
        # no reviews to watch, only to look again now that what's discovered may have been switched, the health
        # of each Frigate server, and its daily summary
        if entry.title == DISCOVERY_TITLE_BEFORE:
            hass.config_entries.async_update_entry(entry, title=DISCOVERY_TITLE)
        async_discover(hass)
        entry.runtime_data = async_start_health_check(hass, entry)
        async_start_summaries(hass, entry)
        return True
    if entry.data.get(CONF_TYPE) == TYPE_IMAGE_PROCESSING:
        # an image processing entity's own scans of its own camera, needing neither Frigate nor MQTT
        source = ImageSourceWatcher(hass, entry)
        entry.async_on_unload(source.async_start())
        entry.runtime_data = source
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
        return True
    if entry.data.get(CONF_TYPE) == TYPE_ANPR:
        # plates read by anpr2mqtt, from its sensor's state, needing neither Frigate nor MQTT here
        anpr = AnprWatcher(hass, entry)
        entry.async_on_unload(anpr.async_start())
        entry.runtime_data = anpr
        async_remove_own_devices(hass, entry)
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
        return True
    if entry.data.get(CONF_TYPE) == TYPE_ANPR_EVENT:
        # another of anpr2mqtt's events, such as a face, from its event entity
        events = AnprEventWatcher(hass, entry)
        entry.async_on_unload(events.async_start())
        entry.runtime_data = events
        async_remove_own_devices(hass, entry)
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
        return True
    if entry.data.get(CONF_TYPE) == TYPE_ONVIF:
        # an ONVIF camera's own events, from the ONVIF integration's entities for them
        onvif = OnvifWatcher(hass, entry)
        entry.async_on_unload(onvif.async_start())
        entry.runtime_data = onvif
        async_remove_own_devices(hass, entry)
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
        return True
    config = frigate_config(hass, entry.data[CONF_SOURCE_ENTRY_ID])
    if config is None:
        raise ConfigEntryNotReady(
            translation_domain=DOMAIN,
            translation_key="frigate_not_ready",
            translation_placeholders={"name": entry_name(entry)},
        )
    if not await mqtt.async_wait_for_mqtt_client(hass):
        raise ConfigEntryNotReady(translation_domain=DOMAIN, translation_key="mqtt_not_ready")
    watcher = ReviewWatcher(hass, entry)
    entry.async_on_unload(watcher.async_follow_analyzers())
    entry.async_on_unload(await async_watch(hass, topic_prefix(config), watcher))
    entry.runtime_data = watcher
    async_remove_own_devices(hass, entry)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_remove_entry(hass: HomeAssistant, entry: CameraAutoNotifyConfigEntry) -> None:
    ir.async_delete_issue(hass, DOMAIN, _issue_id(entry))


async def async_migrate_entry(hass: HomeAssistant, entry: CameraAutoNotifyConfigEntry) -> bool:
    """1.2: a Frigate camera's or zone's, or an image processing entity's, title says where it's from, as those added
    since 1.0.0-beta6 do, so the entries of the same camera from different sources can be told apart. Once only, so a
    title the user then changes is kept. 1.3: where it's from after a dash, "Driveway - Frigate", as Appliance
    AutoNotify has it, rather than in brackets. 1.4: an anpr2mqtt camera's or event's too, which had its device to say
    so, unless its title says anpr2mqtt already. 1.5: exporting the recording is what *Keep clip* does, not an action of
    its own, so where it was chosen, keeping is"""
    if entry.version > 1:
        return False
    title = entry.title
    if entry.minor_version < 2:
        kind = entry.data.get(CONF_TYPE)
        if kind in (TYPE_CAMERA, TYPE_ZONE, TYPE_IMAGE_PROCESSING) and not any(
            title.endswith(suffix) for suffix in (FRIGATE_SUFFIX, *SUFFIXES.values(), *SUFFIXES_BEFORE)
        ):
            title = entry_title(title, kind)
    if entry.minor_version < 3:
        for before, after in SUFFIXES_BEFORE.items():
            if title.endswith(before):
                title = title.removesuffix(before) + after
        hass.config_entries.async_update_entry(entry, title=title, minor_version=3)
    if entry.minor_version < 4:
        if entry.data.get(CONF_TYPE) in (TYPE_ANPR, TYPE_ANPR_EVENT) and "anpr2mqtt" not in title.casefold():
            title += ANPR_SUFFIX
        hass.config_entries.async_update_entry(entry, title=title, minor_version=4)
    if entry.minor_version < 5:
        options = dict(entry.options)
        if ACTION_EXPORT_BEFORE in (options.get(CONF_ACTIONS) or []):
            chosen = {*options[CONF_ACTIONS], ACTION_KEEP}
            options[CONF_ACTIONS] = [action for action in ACTIONS if action in chosen]
        hass.config_entries.async_update_entry(entry, options=options, minor_version=5)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: CameraAutoNotifyConfigEntry) -> bool:
    # the subscription and timers are stopped by the entry's own unload callbacks
    if entry.data.get(CONF_TYPE) not in (TYPE_DISCOVERY, *ANALYZER_TYPES):
        return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    return True
