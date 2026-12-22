"""Common device and push state handling."""
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import Entity
from .const import DOMAIN


class GuardianEntity(Entity):
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, guardian, key, name, icon=None):
        self.guardian = guardian
        self.key = key
        self._attr_name = name
        self._attr_unique_id = f"{guardian.entry.entry_id}_{key}"
        self._attr_icon = icon
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, guardian.entry.entry_id)},
            name=f"{guardian.cfg['pet_name']} Guardian", manufacturer="CWPX",
            model="Pet Guardian virtual device")

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.async_on_remove(async_dispatcher_connect(
            self.hass, self.guardian.signal, self.async_write_ha_state))
