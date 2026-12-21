"""The Last notification sensor of a camera's entry: when it last notified what it saw, for a dashboard or an
automation, and so the entry is listed with its entities on the integration's page"""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.components.sensor import RestoreSensor, SensorDeviceClass
from homeassistant.core import callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from .device import source_device
from .entries import entry_name
from .notifier import SIGNAL_NOTIFIED

if TYPE_CHECKING:
    from datetime import datetime

    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback

LAST_NOTIFICATION = "last_notification"
# nothing polled, changed only when a notification goes
PARALLEL_UPDATES = 0


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([LastNotificationSensor(hass, entry)])


class LastNotificationSensor(RestoreSensor):
    """When the camera last notified a review, plate, face or event, kept through a restart, not changed by an update
    of one already sent, such as its GenAI description, nor by the camera's health"""

    _attr_should_poll = False
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_translation_key = LAST_NOTIFICATION

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.entry_id = entry.entry_id
        self._attr_unique_id = f"{entry.entry_id}_{LAST_NOTIFICATION}"
        source = source_device(hass, entry)
        if source is not None:
            # on the camera's own device, as its Last notification snapshot is
            self._attr_has_entity_name = True
            self.device_entry = source
        else:
            # an image processing entity, which has no device to say whose it is
            self._attr_name = f"{entry_name(entry)} Last notification"

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if (last := await self.async_get_last_sensor_data()) is not None and last.native_value is not None:
            self._attr_native_value = last.native_value
        self.async_on_remove(async_dispatcher_connect(self.hass, SIGNAL_NOTIFIED.format(self.entry_id), self._notified))

    @callback
    def _notified(self, when: datetime) -> None:
        self._attr_native_value = when
        self.async_write_ha_state()
