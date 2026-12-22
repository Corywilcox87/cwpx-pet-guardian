"""Orchestration tests using fake HA interfaces, not a real HA runtime."""
from __future__ import annotations
import importlib.util
from pathlib import Path
from types import ModuleType, SimpleNamespace
from datetime import datetime, timezone
import sys
import unittest
from unittest.mock import patch

DIR = Path(__file__).resolve().parents[1] / "custom_components/cwpx_pet_guardian"
package = ModuleType("sim_guardian")
package.__path__ = [str(DIR)]

def module(name, **attrs):
    obj = ModuleType(name)
    obj.__dict__.update(attrs)
    return obj

class Store:
    def __init__(self, *args): self.saved = None
    async def async_save(self, data): self.saved = dict(data)
    async def async_load(self): return self.saved

mock_mods = {
    "sim_guardian": package,
    "homeassistant": module("homeassistant"),
    "homeassistant.const": module("homeassistant.const", STATE_UNAVAILABLE="unavailable", STATE_UNKNOWN="unknown"),
    "homeassistant.core": module("homeassistant.core", callback=lambda x:x),
    "homeassistant.helpers": module("homeassistant.helpers"),
    "homeassistant.helpers.dispatcher": module("homeassistant.helpers.dispatcher", async_dispatcher_send=lambda *a:None),
    "homeassistant.helpers.event": module("homeassistant.helpers.event", async_track_state_change_event=lambda *a:lambda:None, async_track_time_interval=lambda *a:lambda:None),
    "homeassistant.helpers.storage": module("homeassistant.helpers.storage", Store=Store),
}
with patch.dict(sys.modules, mock_mods):
    spec = importlib.util.spec_from_file_location("sim_guardian.runtime", DIR / "runtime.py")
    runtime = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = runtime
    spec.loader.exec_module(runtime)

class Clock:
    fromtimestamp = staticmethod(datetime.fromtimestamp)
    value = 1000
    @classmethod
    def now(cls, tz=None): return datetime.fromtimestamp(cls.value, timezone.utc)

class StateMap(dict):
    def put(self, entity, state, **attrs):
        t = Clock.now()
        self[entity] = SimpleNamespace(state=state, attributes=attrs, last_updated=t, last_reported=t)

class Services:
    def __init__(self, states): self.states=states; self.calls=[]
    def has_service(self, domain, name): return True
    async def async_call(self, domain, service, data, **kwargs):
        self.calls.append((domain,service,data))
        if domain=="switch":
            self.states.put(data["entity_id"],"on" if service=="turn_on" else "off")

class RuntimeTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        Clock.value = 1000
        self.clock = patch.object(runtime,"datetime",Clock)
        self.clock.start()
        self.addCleanup(self.clock.stop)
        self.states=StateMap()
        self.services=Services(self.states)
        self.hass=SimpleNamespace(states=self.states, services=self.services,
            config=SimpleNamespace(time_zone="UTC"))
        cfg={"pet_name":"Demo","pet_tracker":"device_tracker.pet","phone_tracker":"device_tracker.phone",
             "home_zone":"zone.home","live_switch":"switch.live","light_switch":"switch.light",
             "auto_light":True,"departure_delay":10,"return_delay":10,"separation_delay":30}
        entry=SimpleNamespace(entry_id="demo", data=cfg, options={})
        self.g=runtime.Guardian(self.hass,entry)
        self.states.put("zone.home","0",latitude=0,longitude=0,radius=100)
        self.states.put("switch.live","off")
        self.states.put("switch.light","off")
    def gps(self, pet_m, phone_m):
        for entity, m in [("device_tracker.pet",pet_m),("device_tracker.phone",phone_m)]:
            self.states.put(entity,"not_home",latitude=0,longitude=m/111195,gps_accuracy=5)
    async def tick(self, seconds=0):
        Clock.value+=seconds
        await self.g.update()
    async def test_departure_walk_return(self):
        self.gps(200,205)
        await self.tick()
        self.assertEqual(self.states["switch.live"].state,"off")
        await self.tick(11)
        self.assertEqual(self.states["switch.live"].state,"on")
        self.assertEqual(self.states["switch.light"].state,"on")
        self.assertTrue(self.g.values["walk_active"])
        self.gps(220,225)
        await self.tick(10)
        self.gps(0,0)
        await self.tick()
        await self.tick(11)
        self.assertEqual(self.states["switch.live"].state,"off")
        self.assertFalse(self.g.values["walk_active"])
        self.assertEqual(len(self.g.data["walks"]),1)
    async def test_missing_no_separation(self):
        self.gps(200,200)
        self.states.put("device_tracker.phone","unavailable")
        await self.tick()
        await self.tick(40)
        self.assertEqual(self.g.values["proximity"],"uncertain")
        self.assertFalse(self.g.separation_notified)
        self.assertFalse(self.g.values["walk_active"])
    async def test_manual_hardware_not_owned(self):
        self.states.put("switch.live","on")
        self.gps(200,201)
        await self.tick()
        await self.tick(11)
        self.assertNotIn("switch.live",self.g.data["owned"])
        self.gps(0,0)
        await self.tick()
        await self.tick(11)
        self.assertEqual(self.states["switch.live"].state,"on")
    async def test_manual_end_does_not_restart(self):
        self.gps(200,205)
        await self.tick()
        await self.tick(11)
        await self.g.action("end_walk")
        await self.tick(15)
        self.assertFalse(self.g.values["walk_active"])
    async def test_unavailable_switch_retries(self):
        self.states.put("switch.live","unavailable")
        self.gps(200,205)
        await self.tick()
        await self.tick(11)
        self.assertTrue(self.g.values["tracking_pending"])
        self.states.put("switch.live","off")
        await self.tick(15)
        self.assertEqual(self.states["switch.live"].state,"on")
    async def test_stale_coordinates_not_refreshed(self):
        self.gps(200,201)
        await self.tick()
        Clock.value+=121
        self.gps(200,201)
        await self.tick()
        self.assertEqual(self.g.values["proximity"],"uncertain")
