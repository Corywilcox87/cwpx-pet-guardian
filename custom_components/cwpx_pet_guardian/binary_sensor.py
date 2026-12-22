"""Walk and tracking request status."""
from homeassistant.components.binary_sensor import BinarySensorEntity
from .entity import GuardianEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([
        GuardianBinary(entry.runtime_data, "walk_active", "Walk active", "mdi:walk"),
        GuardianBinary(entry.runtime_data, "tracking_pending", "Tracking request pending", "mdi:timer-sand"),
    ])


class GuardianBinary(GuardianEntity, BinarySensorEntity):
    @property
    def is_on(self):
        return bool(self.guardian.values.get(self.key))
