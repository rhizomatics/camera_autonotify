"""A camera's entry has no device of its own: its entity goes on the device the camera already has, as Home
Assistant's own helpers put theirs on the device of what they're made from"""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.const import CONF_DEVICE_ID
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .compat import LINKED_DEVICES

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry


@callback
def source_device(hass: HomeAssistant, entry: ConfigEntry) -> dr.DeviceEntry | None:
    """The camera's own device, as Frigate, ONVIF or anpr2mqtt has it, None if it has none or it's gone"""
    device = dr.async_get(hass).async_get(entry.data.get(CONF_DEVICE_ID, ""))
    return device if isinstance(device, dr.DeviceEntry) else None


@callback
def async_remove_own_devices(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Up to 1.4.0-beta5, from Home Assistant 2026.8, each entry had a device of its own, linked to the camera's.
    It's removed, with its entities moved to the camera's own device first, keeping their entity ids"""
    if not LINKED_DEVICES:
        # none was made before devices were linked, and a device then may be shared with the camera's own integration
        return
    devices = dr.async_get(hass)
    entities = er.async_get(hass)
    source = source_device(hass, entry)
    for device in dr.async_entries_for_config_entry(devices, entry.entry_id):
        if source is not None:
            for entity in er.async_entries_for_device(entities, device.id, include_disabled_entities=True):
                if entity.config_entry_id == entry.entry_id:
                    entities.async_update_entity(entity.entity_id, device_id=source.id)
        devices.async_remove_device(device.id)
