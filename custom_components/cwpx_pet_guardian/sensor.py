"""Location, distance and walk summaries."""
from homeassistant.components.sensor import SensorEntity, SensorDeviceClass
from homeassistant.const import UnitOfLength, UnitOfTime
from .entity import GuardianEntity

SENSORS = [
    ("presence", "Presence", "mdi:map-marker", None, None),
    ("proximity", "Companion proximity", "mdi:account-heart", None, None),
    ("phone_location", "Companion home status", "mdi:cellphone", None, None),
    ("distance", "Companion distance", "mdi:map-marker-distance", SensorDeviceClass.DISTANCE, UnitOfLength.METERS),
    ("walks_today", "Walks today", "mdi:paw", None, None),
    ("minutes_today", "Walk minutes today", "mdi:walk", SensorDeviceClass.DURATION, UnitOfTime.MINUTES),
    ("last_walk_minutes", "Last walk duration", "mdi:timer-outline", SensorDeviceClass.DURATION, UnitOfTime.MINUTES),
    ("last_walk_distance", "Last walk measured distance", "mdi:map-marker-path", SensorDeviceClass.DISTANCE, UnitOfLength.METERS),
    ("last_walk_points", "Last walk collar points", "mdi:map-marker-multiple", None, None),
    ("indoor_location", "Indoor location evidence", "mdi:floor-plan", None, None),
]


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([GuardianSensor(entry.runtime_data, *s) for s in SENSORS
                        if s[0] != "indoor_location" or entry.runtime_data.cfg.get("indoor_location")])


class GuardianSensor(GuardianEntity, SensorEntity):
    def __init__(self, guardian, key, name, icon, device_class, unit):
        super().__init__(guardian, key, name, icon)
        self._attr_device_class = device_class
        self._attr_native_unit_of_measurement = unit

    @property
    def native_value(self):
        return self.guardian.values.get(self.key)
