"""Explicit user commands; no automatic sound search."""
from homeassistant.components.button import ButtonEntity
from .entity import GuardianEntity


async def async_setup_entry(hass, entry, async_add_entities):
    g = entry.runtime_data
    configs = [
        ("start_walk", "Start walk", "mdi:walk"),
        ("end_walk", "End walk", "mdi:stop"),
        ("request_tracking", "Request live tracking", "mdi:map-marker-radius"),
        ("stop_tracking", "Stop Guardian tracking", "mdi:map-marker-off"),
    ]
    if g.cfg.get("sound_switch"):
        configs += [("sound_once", "Sound once (10 seconds)", "mdi:volume-medium"),
                    ("stop_sound", "Stop Guardian sound", "mdi:volume-off")]
    async_add_entities([GuardianButton(g, *c) for c in configs])


class GuardianButton(GuardianEntity, ButtonEntity):
    async def async_press(self):
        await self.guardian.action(self.key)
