"""The integration's own entries: the discovery entry, holding the global settings, beside an entry for each camera
and zone"""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.const import CONF_DEVICE_ID, CONF_TYPE
from homeassistant.core import HomeAssistant, callback

from .const import (
    CONF_LAST_SNAPSHOT,
    CONF_LLMVISION_EVENTS,
    DOMAIN,
    TYPE_ANPR,
    TYPE_ANPR_EVENT,
    TYPE_CAMERA,
    TYPE_DISCOVERY,
    TYPE_IMAGE_PROCESSING,
    TYPE_ONVIF,
    TYPE_ZONE,
)

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry


# what a Frigate camera or zone's entry title says after its name, so the entries list shows where each is from, as an
# anpr2mqtt source's name already says, in the same form as Appliance AutoNotify's, "Driveway - Frigate"
FRIGATE_SUFFIX = " - Frigate"
IMAGE_PROCESSING_SUFFIX = " - Image processing"
ONVIF_SUFFIX = " - ONVIF"
SUFFIXES = {TYPE_IMAGE_PROCESSING: IMAGE_PROCESSING_SUFFIX, TYPE_ONVIF: ONVIF_SUFFIX}
# the same, as titles had them up to 1.4.0-beta5
SUFFIXES_BEFORE = {
    " (Frigate)": FRIGATE_SUFFIX,
    " (Image processing)": IMAGE_PROCESSING_SUFFIX,
    " (ONVIF)": ONVIF_SUFFIX,
}


def entry_title(name: str, entry_type: str | None) -> str:
    """A new entry's title: its name, and for Frigate's cameras and zones, an image processing entity or an ONVIF
    camera, where it's from"""
    if entry_type in (TYPE_ANPR, TYPE_ANPR_EVENT):
        return name
    return f"{name}{SUFFIXES.get(entry_type or TYPE_CAMERA, FRIGATE_SUFFIX)}"


def entry_name(entry: ConfigEntry) -> str:
    """What an entry's camera or zone is called, as notifications say it: its title, renamed or not, without where
    it's from"""
    title = entry.title
    for suffix in (FRIGATE_SUFFIX, IMAGE_PROCESSING_SUFFIX, ONVIF_SUFFIX, *SUFFIXES_BEFORE):
        title = title.removesuffix(suffix)
    return title


@callback
def global_settings(hass: HomeAssistant) -> ConfigEntry | None:
    """The discovery entry, holding what applies to every camera and zone, unless deleted or disabled"""
    for entry in hass.config_entries.async_entries(DOMAIN, include_disabled=False):
        if entry.data.get(CONF_TYPE) == TYPE_DISCOVERY:
            return entry
    return None


def wants_last_snapshot(entry: ConfigEntry) -> bool:
    """Whether a camera's entry has its Last notification snapshot camera, where chosen, never a zone's, whose reviews
    are of several cameras"""
    if entry.data.get(CONF_TYPE) == TYPE_ZONE:
        return False
    return bool(entry.options.get(CONF_LAST_SNAPSHOT, False))


@callback
def camera_events(hass: HomeAssistant, entry: ConfigEntry) -> list[ConfigEntry]:
    """The entries of an anpr2mqtt camera's plate and other events, its own among them, by the camera's device"""
    device = entry.data.get(CONF_DEVICE_ID)
    if entry.data.get(CONF_TYPE) not in (TYPE_ANPR, TYPE_ANPR_EVENT) or not device:
        return [entry]
    return [
        other
        for other in hass.config_entries.async_entries(DOMAIN)
        if other.data.get(CONF_TYPE) in (TYPE_ANPR, TYPE_ANPR_EVENT) and other.data.get(CONF_DEVICE_ID) == device
    ]


def sent_to_llmvision(entry: ConfigEntry) -> bool:
    """Whether an anpr2mqtt event's notifications are described by LLM Vision, as chosen for its camera"""
    return entry.unique_id is not None and entry.unique_id in (entry.options.get(CONF_LLMVISION_EVENTS) or [])
