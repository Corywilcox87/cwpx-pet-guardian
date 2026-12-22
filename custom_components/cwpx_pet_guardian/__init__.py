"""CWPX Pet Guardian config-entry integration."""
from __future__ import annotations

from copy import deepcopy

import voluptuous as vol
from homeassistant.core import SupportsResponse
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er

from .const import DOMAIN, PLATFORMS
from .engine import route_metrics
from .runtime import Guardian


async def async_setup(hass, config):
    """Register authenticated, admin-only export and dashboard generator."""
    async def admin_entry(call):
        user = await hass.auth.async_get_user(call.context.user_id) if call.context.user_id else None
        if not user or not user.is_admin:
            raise HomeAssistantError("This action requires a Home Assistant administrator.")
        entry = hass.config_entries.async_get_entry(call.data["entry_id"])
        if not entry or entry.domain != DOMAIN or not getattr(entry, "runtime_data", None):
            raise HomeAssistantError("Pet Guardian entry is not loaded.")
        return entry.runtime_data

    async def export_walk(call):
        g = await admin_entry(call)
        async with g.lock:
            requested = call.data.get("walk_id")
            walk = next((w for w in reversed(g.data["walks"]) if not requested or w["id"] == requested), None)
            if not walk:
                raise HomeAssistantError("No matching completed walk.")
            result = deepcopy(walk)
            result["pet_metrics"] = route_metrics(result["pet"])
            result["phone_metrics"] = route_metrics(result["phone"])
            result["pet_name"] = g.cfg["pet_name"]
            return result

    async def walk_history(call):
        g = await admin_entry(call)
        async with g.lock:
            return {"walks": [
                {**{k: w.get(k) for k in ("id", "started", "ended", "duration_minutes", "manual", "reason", "truncated")},
                 "pet_points": len(w["pet"]), "phone_points": len(w["phone"]),
                 "measured_distance_m": route_metrics(w["pet"])["distance_m"]}
                for w in reversed(g.data["walks"])
            ]}

    async def generate_dashboard(call):
        g = await admin_entry(call)
        registry = er.async_get(hass)
        ids = []
        for platform, keys in (
            ("sensor", ["presence", "proximity", "phone_location", "distance", "walks_today", "minutes_today",
                        "last_walk_minutes", "last_walk_distance", "last_walk_points", "indoor_location"]),
            ("binary_sensor", ["walk_active", "tracking_pending"]),
            ("button", ["start_walk", "end_walk", "request_tracking", "stop_tracking", "sound_once", "stop_sound"]),
        ):
            for key in keys:
                entity_id = registry.async_get_entity_id(platform, DOMAIN, f"{g.entry.entry_id}_{key}")
                if entity_id:
                    ids.append(entity_id)
        return {"dashboard": {"title": f"{g.cfg['pet_name']} Guardian", "views": [
            {"title": "Overview", "path": "overview", "cards": [
                {"type": "entities", "title": "Pet Guardian", "entities": ids, "show_header_toggle": False},
                {"type": "map", "title": "Recent GPS trail", "entities": [g.cfg["pet_tracker"], g.cfg["phone_tracker"]],
                 "hours_to_show": 2},
            ]}]}}

    async def clear_history(call):
        g = await admin_entry(call)
        async with g.lock:
            g.data["walks"] = []
            g.data["active"] = None
            g.data["walk_suppressed"] = True
            await g._save()
        await g.update()

    base = {vol.Required("entry_id"): str}
    hass.services.async_register(DOMAIN, "export_walk", export_walk,
        schema=vol.Schema({**base, vol.Optional("walk_id"): str}), supports_response=SupportsResponse.ONLY)
    hass.services.async_register(DOMAIN, "walk_history", walk_history,
        schema=vol.Schema(base), supports_response=SupportsResponse.ONLY)
    hass.services.async_register(DOMAIN, "generate_dashboard", generate_dashboard,
        schema=vol.Schema(base), supports_response=SupportsResponse.ONLY)
    hass.services.async_register(DOMAIN, "clear_history", clear_history, schema=vol.Schema(base))
    return True


async def async_setup_entry(hass, entry):
    guardian = Guardian(hass, entry)
    entry.runtime_data = guardian
    try:
        await guardian.start()
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    except Exception:
        await guardian.stop()
        raise
    entry.async_on_unload(entry.add_update_listener(_reload))
    return True


async def _reload(hass, entry):
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass, entry):
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    await entry.runtime_data.stop()
    return True


async def async_remove_entry(hass, entry):
    from homeassistant.helpers.storage import Store
    await Store(hass, 1, f"{DOMAIN}.{entry.entry_id}").async_remove()
