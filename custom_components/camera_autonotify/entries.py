"""The integration's own entries: the discovery entry, holding the global settings, beside an entry for each camera
and zone"""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.const import CONF_TYPE
from homeassistant.core import HomeAssistant, callback

from .const import (
    CONF_LAST_SNAPSHOT,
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
# anpr2mqtt source's name already says
FRIGATE_SUFFIX = " (Frigate)"
IMAGE_PROCESSING_SUFFIX = " (Image processing)"
ONVIF_SUFFIX = " (ONVIF)"
SUFFIXES = {TYPE_IMAGE_PROCESSING: IMAGE_PROCESSING_SUFFIX, TYPE_ONVIF: ONVIF_SUFFIX}


def entry_title(name: str, entry_type: str | None) -> str:
    """A new entry's title: its name, and for Frigate's cameras and zones, an image processing entity or an ONVIF
    camera, where it's from"""
    if entry_type in (TYPE_ANPR, TYPE_ANPR_EVENT):
        return name
    return f"{name}{SUFFIXES.get(entry_type or TYPE_CAMERA, FRIGATE_SUFFIX)}"


def entry_name(entry: ConfigEntry) -> str:
    """What an entry's camera or zone is called, as notifications say it: its title, renamed or not, without where
    it's from"""
    return entry.title.removesuffix(FRIGATE_SUFFIX).removesuffix(IMAGE_PROCESSING_SUFFIX).removesuffix(ONVIF_SUFFIX)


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
