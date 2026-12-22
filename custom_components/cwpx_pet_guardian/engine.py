"""Pure location/route logic, independent of Home Assistant."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from math import asin, cos, isfinite, radians, sin, sqrt
from uuid import uuid4

EARTH_M = 6_371_008.8
MAX_POINTS = 5000
MAX_WALKS = 100
MAX_WALK_SECONDS = 12 * 3600


@dataclass(frozen=True)
class Fix:
    lat: float
    lon: float
    accuracy: float
    timestamp: float


def fix_from_attributes(attrs: dict, timestamp: float) -> Fix | None:
    """Never assign accuracy or coordinates that a device did not provide."""
    try:
        lat, lon, acc, ts = (float(attrs["latitude"]), float(attrs["longitude"]),
                             float(attrs["gps_accuracy"]), float(timestamp))
    except (KeyError, TypeError, ValueError, OverflowError):
        return None
    if not all(map(isfinite, (lat, lon, acc, ts))):
        return None
    if not (-90 <= lat <= 90 and -180 <= lon <= 180 and 0 < acc <= 10_000):
        return None
    return Fix(lat, lon, acc, ts)


def usable(fix: Fix | None, now: float, max_age: float, max_accuracy: float) -> bool:
    return bool(fix and 0 <= now - fix.timestamp <= max_age and fix.accuracy <= max_accuracy)


def distance_m(a: Fix, b: Fix) -> float:
    dlat, dlon = radians(b.lat - a.lat), radians(b.lon - a.lon)
    h = sin(dlat / 2)**2 + cos(radians(a.lat))*cos(radians(b.lat))*sin(dlon / 2)**2
    return 2 * EARTH_M * asin(sqrt(max(0, min(1, h))))


def proximity(pet: Fix | None, phone: Fix | None, now: float, *, max_age: float,
              max_accuracy: float, near: float, far: float, max_skew: float = 60) -> tuple[str, float | None]:
    if not usable(pet, now, max_age, max_accuracy) or not usable(phone, now, max_age, max_accuracy):
        return "uncertain", None
    if abs(pet.timestamp - phone.timestamp) > max_skew:
        return "uncertain", None
    d = distance_m(pet, phone)
    error = pet.accuracy + phone.accuracy
    if d + error <= near:
        return "together", d
    if max(0, d - error) >= far:
        return "separated", d
    return "uncertain", d


def location(fix: Fix | None, zone: Fix | None, radius: float, now: float,
             max_age: float, max_accuracy: float) -> str:
    if not zone or radius <= 0 or not usable(fix, now, max_age, max_accuracy):
        return "uncertain"
    d = distance_m(fix, zone)
    if d + fix.accuracy <= radius:
        return "home"
    if d - fix.accuracy > radius:
        return "away"
    return "uncertain"


class Dwell:
    """A condition must remain true continuously; unknown resets it."""
    def __init__(self):
        self.since: float | None = None

    def check(self, condition: bool, now: float, delay: float) -> bool:
        if not condition:
            self.since = None
            return False
        if self.since is None or now < self.since:
            self.since = now
        return now - self.since >= delay


def new_walk(now: float, manual: bool = False) -> dict:
    return {"id": uuid4().hex, "started": now, "ended": None, "manual": manual,
            "pet": [], "phone": [], "truncated": False, "separation_seen": False}


def append_fix(walk: dict, source: str, fix: Fix | None, now: float,
               max_age: float, max_accuracy: float) -> bool:
    if not usable(fix, now, max_age, max_accuracy) or fix.timestamp < walk["started"]:
        return False
    points = walk[source]
    if points and fix.timestamp <= points[-1]["timestamp"]:
        return False
    if points and (fix.lat, fix.lon) == (points[-1]["lat"], points[-1]["lon"]):
        return False
    if len(points) >= MAX_POINTS:
        walk["truncated"] = True
        return False
    points.append(asdict(fix))
    return True


def route_metrics(points: list[dict], max_gap: float = 120, max_speed: float = 6) -> dict:
    """Do not connect stale gaps, implausible jumps or unmeasurable jitter."""
    segments: list[list[list[float]]] = []
    segment: list[list[float]] = []
    total = 0.0
    measured = 0
    gaps = 0
    prev = None
    for value in points:
        p = Fix(**value)
        xy = [p.lon, p.lat]
        if prev:
            elapsed = p.timestamp - prev.timestamp
            d = distance_m(prev, p)
            if not 0 < elapsed <= max_gap or d / elapsed > max_speed:
                if segment:
                    segments.append(segment)
                segment = []
                gaps += 1
            elif d > max(p.accuracy, prev.accuracy):
                total += d
                measured += 1
        segment.append(xy)
        prev = p
    if segment:
        segments.append(segment)
    return {"distance_m": round(total, 1) if measured else None,
            "segments": segments, "gaps": gaps, "point_count": len(points)}


def finish_walk(walk: dict, now: float, reason: str) -> dict:
    walk["ended"] = max(now, walk["started"])
    walk["duration_minutes"] = round((walk["ended"] - walk["started"]) / 60, 2)
    walk["reason"] = reason
    return walk


def prune(walks: list[dict], now: float, days: int) -> list[dict]:
    return [w for w in walks if w.get("ended") is not None
            and w["ended"] >= now - days * 86400][-MAX_WALKS:]
