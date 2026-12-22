"""Guided, credential-free configuration."""
from __future__ import annotations

import re
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.helpers import selector, entity_registry as er

from .const import DEFAULTS, DOMAIN


def entity(domain):
    return selector.EntitySelector(selector.EntitySelectorConfig(domain=domain))


def schema(data, options=False, devices_only=False):
    fields = {}
    def add(key, select, required=False, default=None):
        value = data.get(key, default)
        marker = vol.Required if required else vol.Optional
        fields[marker(key, **({"default": value} if value is not None and value != "" else {}))] = select
    if not options:
        add("pet_name", selector.TextSelector(), True)
        add("pet_tracker", entity("device_tracker"), True)
        add("phone_tracker", entity("device_tracker"), True)
        add("home_zone", entity("zone"), True, "zone.home")
    if devices_only:
        return vol.Schema(fields)
    for key in ("live_switch", "light_switch", "sound_switch"):
        add(key, entity("switch"))
    add("home_evidence", entity("binary_sensor"))
    add("indoor_location", entity("sensor"))
    add("notify_service", selector.TextSelector())
    for key in ("auto_live", "auto_light", "auto_walk", "wake_on_home_loss", "refresh_phone"):
        add(key, selector.BooleanSelector(), True, DEFAULTS[key])
    for key, low, high, unit in (
        ("max_age", 30, 300, "s"), ("max_accuracy", 5, 100, "m"),
        ("near_m", 10, 100, "m"), ("far_m", 30, 500, "m"),
        ("departure_delay", 10, 180, "s"), ("return_delay", 15, 300, "s"),
        ("separation_delay", 30, 300, "s"), ("retention_days", 1, 90, "d"),
    ):
        add(key, selector.NumberSelector(selector.NumberSelectorConfig(
            min=low, max=high, step=1, mode=selector.NumberSelectorMode.BOX,
            unit_of_measurement=unit)), True, DEFAULTS[key])
    return vol.Schema(fields)


def validate(hass, data, entries, current_id=None):
    if not data.get("pet_name", "").strip():
        return "name_required"
    if data["pet_tracker"] == data["phone_tracker"]:
        return "same_tracker"
    if data["near_m"] >= data["far_m"]:
        return "thresholds"
    service = data.get("notify_service", "").strip()
    if service and (not re.fullmatch(r"notify\.[a-z0-9_]+", service) or
                    not hass.services.has_service("notify", service.split(".", 1)[1])):
        return "notify_invalid"
    if data.get("refresh_phone") and not service.startswith("notify.mobile_app_"):
        return "mobile_notify_required"
    if data.get("wake_on_home_loss") and not data.get("home_evidence"):
        return "home_evidence_required"
    reg = er.async_get(hass)
    pet = reg.async_get(data["pet_tracker"])
    switches = [data[k] for k in ("live_switch", "light_switch", "sound_switch") if data.get(k)]
    if len(set(switches)) != len(switches):
        return "switch_conflict"
    for item in switches:
        other = reg.async_get(item)
        if pet and other and pet.device_id and other.device_id and pet.device_id != other.device_id:
            return "wrong_device"
    for entry in entries:
        if entry.entry_id == current_id:
            continue
        config = {**entry.data, **entry.options}
        if data["pet_tracker"] == config.get("pet_tracker"):
            return "already_configured"
        if set(switches) & {config.get(k) for k in ("live_switch", "light_switch", "sound_switch")}:
            return "switch_conflict"
    return None


class PetGuardianConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            if not user_input["pet_name"].strip():
                errors["base"] = "name_required"
            elif user_input["pet_tracker"] == user_input["phone_tracker"]:
                errors["base"] = "same_tracker"
            elif any(e.data.get("pet_tracker") == user_input["pet_tracker"] for e in self._async_current_entries()):
                errors["base"] = "already_configured"
            else:
                self.devices = user_input
                return await self.async_step_controls()
        return self.async_show_form(step_id="user",
            data_schema=schema(user_input or {}, devices_only=True), errors=errors)

    async def async_step_controls(self, user_input=None):
        errors = {}
        if user_input is not None:
            merged = {**self.devices, **user_input}
            error = validate(self.hass, merged, self._async_current_entries())
            if not error:
                merged["pet_name"] = merged["pet_name"].strip()
                await self.async_set_unique_id(merged["pet_tracker"])
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title=merged["pet_name"], data=merged)
            errors["base"] = error
        return self.async_show_form(step_id="controls", data_schema=schema(user_input or {}, options=True), errors=errors)

    @staticmethod
    def async_get_options_flow(config_entry):
        return PetGuardianOptionsFlow()


class PetGuardianOptionsFlow(config_entries.OptionsFlow):
    async def async_step_init(self, user_input=None):
        errors = {}
        current = {**self.config_entry.data, **self.config_entry.options}
        if user_input is not None:
            # Omitted optional selections clear, rather than resurrect, old settings.
            for key in ("live_switch", "light_switch", "sound_switch", "home_evidence", "indoor_location", "notify_service"):
                user_input.setdefault(key, "")
            merged = {**self.config_entry.data, **user_input}
            error = validate(self.hass, merged, self.hass.config_entries.async_entries(DOMAIN),
                             self.config_entry.entry_id)
            if not error:
                return self.async_create_entry(title="", data=user_input)
            errors["base"] = error
        return self.async_show_form(step_id="init", data_schema=schema(user_input or current, True), errors=errors)
