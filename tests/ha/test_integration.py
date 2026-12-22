"""Live Home Assistant API smoke test (run by GitHub Actions)."""
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.cwpx_pet_guardian.const import DOMAIN

pytestmark = pytest.mark.usefixtures("enable_custom_integrations")


async def test_setup_and_unload(hass):
    hass.states.async_set("zone.home", "0", {"latitude": 0, "longitude": 0, "radius": 100})
    hass.states.async_set("device_tracker.sample_pet", "home",
                          {"latitude": 0, "longitude": 0, "gps_accuracy": 5})
    hass.states.async_set("device_tracker.sample_phone", "home",
                          {"latitude": 0, "longitude": 0, "gps_accuracy": 5})
    entry = MockConfigEntry(domain=DOMAIN, title="Sample pet", data={
        "pet_name": "Sample pet", "pet_tracker": "device_tracker.sample_pet",
        "phone_tracker": "device_tracker.sample_phone", "home_zone": "zone.home",
        "auto_live": False,
    })
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data.values["presence"] == "home"
    assert entry.runtime_data.values["proximity"] == "together"
    assert await hass.config_entries.async_unload(entry.entry_id)
