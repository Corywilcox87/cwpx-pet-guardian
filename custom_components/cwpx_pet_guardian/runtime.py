"""Local orchestration of existing HA entities. No vendor credentials or network client."""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
import logging

from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import callback
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_interval
from homeassistant.helpers.storage import Store

from .const import DEFAULTS, DOMAIN
from .engine import (Dwell, Fix, MAX_WALK_SECONDS, append_fix, finish_walk,
                     fix_from_attributes, location, new_walk, proximity, prune,
                     route_metrics)

_LOGGER = logging.getLogger(__name__)
BAD = {STATE_UNAVAILABLE, STATE_UNKNOWN}
RETRY = 60


class Guardian:
    def __init__(self, hass, entry):
        self.hass, self.entry = hass, entry
        self.cfg = {**DEFAULTS, **entry.data, **entry.options}
        self.signal = f"{DOMAIN}_{entry.entry_id}"
        self.store = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}")
        self.data = {"walks": [], "active": None, "owned": [], "sound_until": None, "walk_suppressed": False}
        self.lock = asyncio.Lock()
        self.unsubs = []
        self.task = None
        self.sound_task = None
        self.stopping = False
        self.values = {}
        self.fixes = {}
        self.signatures = {}
        self.pending = False
        self.suppressed = False
        self.home_lost = False
        self.seen_home = False
        self.departure_notified = False
        self.separation_notified = False
        self.last_refresh = 0
        self.last_commands = {}
        self.departure = Dwell()
        self.returning = Dwell()
        self.separated = Dwell()
        self.together = Dwell()
        self.loss = Dwell()

    async def start(self):
        saved = await self.store.async_load()
        if isinstance(saved, dict):
            self.data.update(saved)
        self.pending = bool(self.data.get("pending", False))
        self.suppressed = bool(self.data.get("suppressed", False))
        # A restart may have interrupted a sound cycle. Always request the cutoff.
        if self.data.get("sound_until") is not None:
            self.data["sound_until"] = 0
        watched = {self.cfg.get(k) for k in ("pet_tracker", "phone_tracker", "home_zone",
                   "home_evidence", "indoor_location", "live_switch", "light_switch", "sound_switch")}
        self.unsubs.append(async_track_state_change_event(self.hass, [x for x in watched if x], self._schedule))
        self.unsubs.append(async_track_time_interval(self.hass, self._schedule, timedelta(seconds=15)))
        await self.update()

    @callback
    def _schedule(self, _=None):
        if not self.stopping and (self.task is None or self.task.done()):
            self.task = self.hass.async_create_task(self.update(), f"{DOMAIN} update")

    def _state(self, key):
        entity = self.cfg.get(key)
        return self.hass.states.get(entity) if entity else None

    def _fix(self, key):
        state = self._state(key)
        if not state or state.state in BAD:
            self.fixes.pop(key, None)
            self.signatures.pop(key, None)
            return None
        attrs = state.attributes
        signature = tuple(attrs.get(k) for k in ("latitude", "longitude", "gps_accuracy"))
        # last_updated is an observation timestamp, not a guaranteed hardware GPS-fix timestamp.
        # Do not refresh unchanged coordinates just because some other attribute changed.
        if self.signatures.get(key) != signature:
            self.signatures[key] = signature
            self.fixes[key] = fix_from_attributes(attrs, state.last_updated.timestamp())
        return self.fixes.get(key)

    def _zone(self):
        s = self._state("home_zone")
        try:
            return Fix(float(s.attributes["latitude"]), float(s.attributes["longitude"]), 0, 0), float(s.attributes["radius"])
        except (AttributeError, KeyError, ValueError, TypeError):
            return None, 0

    async def _save(self):
        self.data["pending"] = self.pending
        self.data["suppressed"] = self.suppressed
        await self.store.async_save(self.data)

    async def _notify(self, title, message, key):
        service = self.cfg.get("notify_service", "")
        try:
            if service.startswith("notify.") and self.hass.services.has_service("notify", service.split(".", 1)[1]):
                await self.hass.services.async_call("notify", service.split(".", 1)[1],
                    {"title": title, "message": message}, blocking=True)
                return
        except Exception:  # delivery failure must not stop location processing
            _LOGGER.warning("Mobile notification failed; using persistent notification")
        try:
            await self.hass.services.async_call("persistent_notification", "create",
                {"title": title, "message": message,
                 "notification_id": f"{DOMAIN}_{self.entry.entry_id}_{key}"}, blocking=True)
        except Exception:
            _LOGGER.warning("Could not deliver persistent notification")

    async def _command(self, entity, turn_on, now, force=False):
        if not entity:
            return False
        state = self.hass.states.get(entity)
        if not state or state.state not in ("on", "off"):
            return False
        target = "on" if turn_on else "off"
        if state.state == target:
            return True
        key = (entity, target)
        if not force and now - self.last_commands.get(key, -1e12) < RETRY:
            return False
        self.last_commands[key] = now
        try:
            await self.hass.services.async_call("switch", f"turn_{target}",
                {"entity_id": entity}, blocking=True)
        except Exception:
            _LOGGER.warning("A configured tracker switch command failed")
            return False
        latest = self.hass.states.get(entity)
        return bool(latest and latest.state == target)

    async def _enable_owned(self, key, now):
        entity = self.cfg.get(key)
        state = self.hass.states.get(entity) if entity else None
        if not state or state.state not in ("off", "on"):
            return False
        if state.state == "on":
            return True  # do not assume ownership of user-enabled hardware
        if entity not in self.data["owned"]:
            self.data["owned"].append(entity)
            await self._save()  # record intent before any hardware command
        return await self._command(entity, True, now)

    async def _stop_owned(self, now):
        for entity in self.data["owned"][:]:
            if await self._command(entity, False, now):
                self.data["owned"].remove(entity)
                await self._save()

    async def _stop_sound(self, now):
        if self.data.get("sound_until") is None:
            return
        entity = self.data.get("sound_entity")
        if await self._command(entity, False, now, force=True):
            self.data["sound_until"] = None
            self.data.pop("sound_entity", None)
            await self._save()

    async def _finish(self, now, reason):
        if self.data["active"]:
            self.data["walks"].append(finish_walk(self.data["active"], now, reason))
            self.data["active"] = None
            self.data["walks"] = prune(self.data["walks"], now, int(self.cfg["retention_days"]))
            await self._save()

    async def update(self):
        async with self.lock:
            if self.stopping:
                return
            now = datetime.now(timezone.utc).timestamp()
            c = self.cfg
            pet, phone = self._fix("pet_tracker"), self._fix("phone_tracker")
            zone, radius = self._zone()
            age, acc = c["max_age"], c["max_accuracy"]
            pet_loc = location(pet, zone, radius, now, age, acc)
            phone_loc = location(phone, zone, radius, now, age, acc)
            near, metres = proximity(pet, phone, now, max_age=age, max_accuracy=acc,
                                     near=c["near_m"], far=c["far_m"])
            evidence = self._state("home_evidence")
            # This is optional, explicitly selected *pet-specific* presence evidence.
            local = bool(evidence and evidence.state == "on" and
                         0 <= now - evidence.last_reported.timestamp() <= age)
            if local:
                pet_loc = "uncertain" if pet_loc == "away" else "home"
            if local:
                self.seen_home = True
            lost = self.loss.check(bool(c["wake_on_home_loss"] and self.seen_home and evidence
                                        and evidence.state == "off"), now, 60)
            if lost and not self.home_lost:
                self.home_lost = True
                self.pending = True  # wake attempt, never a confirmed missing event
                self.data["wake_started"] = now
            if local:
                self.home_lost = False

            away = self.departure.check(pet_loc == "away", now, c["departure_delay"])
            home = self.returning.check(pet_loc == "home", now, c["return_delay"])
            together = self.together.check(pet_loc == phone_loc == "away" and near == "together",
                                            now, c["departure_delay"])
            separated = self.separated.check(pet_loc == "away" and near == "separated",
                                              now, c["separation_delay"])
            if away and not self.departure_notified:
                self.departure_notified = True
                await self._notify(f"{c['pet_name']} outside home",
                                   "GPS indicates departure. Check Guardian for companion status.", "departure")
            if away and c["auto_live"]:
                self.pending = True
                self.data.pop("wake_started", None)
            if self.data.get("wake_started") and now - self.data["wake_started"] > 600 and not away:
                self.pending = False
                self.data.pop("wake_started", None)
            if home and not (self.data["active"] and self.data["active"]["manual"] and not self.data["active"].get("left_home")):
                self.pending = False
                self.data.pop("wake_started", None)
                self.suppressed = False
                if self.data.get("walk_suppressed"):
                    self.data["walk_suppressed"] = False
                    await self._save()
                self.departure_notified = self.separation_notified = False
                self.seen_home = local
                self.home_lost = False
                self.data["sound_until"] = 0 if self.data.get("sound_until") is not None else None
            if separated and not self.separation_notified:
                self.separation_notified = True
                if c["auto_live"]:
                    self.pending = True
                await self._notify(f"{c['pet_name']} may be separated",
                                   "Fresh pet and companion fixes indicate separation. Verify in the tracker app.", "separation")
            if near == "together":
                self.separation_notified = False

            if self.pending and not self.suppressed:
                if c.get("live_switch"):
                    await self._enable_owned("live_switch", now)
                if c["auto_light"] and c.get("light_switch") and c.get("live_switch"):
                    live = self._state("live_switch")
                    if live and live.state == "on":
                        await self._enable_owned("light_switch", now)
            elif self.data["owned"]:
                await self._stop_owned(now)
            if self.data.get("sound_until") is not None and now >= self.data["sound_until"]:
                await self._stop_sound(now)

            if (c["refresh_phone"] and c.get("notify_service", "").startswith("notify.mobile_app_")
                    and (self.pending or self.data["active"]) and now - self.last_refresh >= 120
                    and (phone is None or now - phone.timestamp > 60)):
                self.last_refresh = now
                try:
                    await self.hass.services.async_call("notify", c["notify_service"].split(".", 1)[1],
                        {"message": "request_location_update"}, blocking=True)
                except Exception:
                    _LOGGER.debug("Phone location update request failed")

            dirty = False
            if (together and c["auto_walk"] and not self.data["active"]
                    and not self.suppressed and not self.data.get("walk_suppressed")):
                self.data["active"] = new_walk(now)
                dirty = True
            active = self.data["active"]
            if active:
                if pet_loc == "away" and not active.get("left_home"):
                    active["left_home"] = True
                    dirty = True
                dirty |= append_fix(active, "pet", pet, now, age, acc)
                dirty |= append_fix(active, "phone", phone, now, age, acc)
                if separated and not active["separation_seen"]:
                    active["separation_seen"] = True
                    dirty = True
                if home and (not active["manual"] or active.get("left_home")):
                    await self._finish(now, "returned_home")
                elif now - active["started"] >= MAX_WALK_SECONDS:
                    await self._finish(now, "timeout")
            previous = self.data["walks"]
            self.data["walks"] = prune(previous, now, int(c["retention_days"]))
            if dirty or previous != self.data["walks"] or self.data.get("pending") != self.pending or self.data.get("suppressed") != self.suppressed:
                await self._save()

            indoor = self._state("indoor_location")
            # HA's configured timezone is normally a string.
            from zoneinfo import ZoneInfo
            local_day = datetime.fromtimestamp(now, ZoneInfo(str(self.hass.config.time_zone))).date()
            today = [w for w in self.data["walks"] if datetime.fromtimestamp(
                w["ended"], ZoneInfo(str(self.hass.config.time_zone))).date() == local_day]
            last = self.data["walks"][-1] if self.data["walks"] else None
            live = self._state("live_switch")
            self.values = {
                "presence": pet_loc, "proximity": near, "distance": round(metres, 1) if metres is not None else None,
                "phone_location": phone_loc, "walk_active": bool(self.data["active"]),
                "tracking_pending": bool(self.pending and not self.suppressed and
                                         (not live or live.state != "on")),
                "walks_today": len(today), "minutes_today": round(sum(w["duration_minutes"] for w in today), 1),
                "last_walk_minutes": last["duration_minutes"] if last else None,
                "last_walk_distance": route_metrics(last["pet"])["distance_m"] if last else None,
                "last_walk_points": len(last["pet"]) if last else 0,
                "indoor_location": indoor.state if pet_loc == "home" and indoor and indoor.state not in BAD else None,
            }
            async_dispatcher_send(self.hass, self.signal)

    async def action(self, name):
        async with self.lock:
            now = datetime.now(timezone.utc).timestamp()
            if name == "start_walk" and not self.data["active"]:
                self.data["active"] = new_walk(now, True)
                self.data["walk_suppressed"] = False
                self.pending = True
                self.data.pop("wake_started", None)
                self.suppressed = False
                await self._save()
            elif name == "end_walk":
                self.data["walk_suppressed"] = True
                await self._finish(now, "manual")
            elif name == "request_tracking":
                self.pending = True
                self.data.pop("wake_started", None)
                self.suppressed = False
            elif name == "stop_tracking":
                self.pending = False
                self.data.pop("wake_started", None)
                self.suppressed = True
                await self._stop_owned(now)
                await self._stop_sound(now)
            elif name == "sound_once":
                entity = self.cfg.get("sound_switch")
                state = self.hass.states.get(entity) if entity else None
                if state and state.state == "off" and self.data.get("sound_until") is None:
                    self.data["sound_until"] = now + 10
                    self.data["sound_entity"] = entity
                    await self._save()
                    await self._command(entity, True, now, force=True)
                    # HA interval also enforces the cutoff and retries when unavailable.
                    self.sound_task = self.hass.async_create_task(self._sound_cutoff(), f"{DOMAIN} sound cutoff")
            elif name == "stop_sound":
                await self._stop_sound(now)
            await self._save()
        await self.update()

    async def _sound_cutoff(self):
        await asyncio.sleep(10)
        async with self.lock:
            if self.data.get("sound_until") is not None:
                await self._stop_sound(datetime.now(timezone.utc).timestamp())

    async def stop(self):
        self.stopping = True
        if self.sound_task and not self.sound_task.done():
            self.sound_task.cancel()
        for unsub in self.unsubs:
            unsub()
        self.unsubs.clear()
        async with self.lock:
            now = datetime.now(timezone.utc).timestamp()
            await self._stop_sound(now)
            await self._stop_owned(now)
            if self.data["owned"] or self.data.get("sound_until") is not None:
                await self._notify("Pet Guardian cleanup incomplete",
                    "Some tracker switches could not be turned off. Check the vendor app manually.", "cleanup")
            await self._save()
