"""Run without Home Assistant or external services."""
import importlib.util
from pathlib import Path
import sys
import unittest

spec = importlib.util.spec_from_file_location("guardian_engine", Path(__file__).resolve().parents[1] /
    "custom_components/cwpx_pet_guardian/engine.py")
e = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = e
spec.loader.exec_module(e)


def fix(metres=0, ts=1000, accuracy=5):
    return e.Fix(0, metres / 111195, accuracy, ts)


class EngineTests(unittest.TestCase):
    def pair(self, pet, phone, now=1000):
        return e.proximity(pet, phone, now, max_age=120, max_accuracy=35, near=45, far=100)
    def test_together(self):
        self.assertEqual(self.pair(fix(), fix(15))[0], "together")
    def test_separated(self):
        self.assertEqual(self.pair(fix(), fix(120))[0], "separated")
    def test_uncertain_interval(self):
        self.assertEqual(self.pair(fix(), fix(90))[0], "uncertain")
    def test_missing(self):
        self.assertEqual(self.pair(None, fix()), ("uncertain", None))
    def test_stale(self):
        self.assertEqual(self.pair(fix(ts=870), fix()), ("uncertain", None))
    def test_fix_skew(self):
        self.assertEqual(self.pair(fix(ts=930), fix()), ("uncertain", None))
    def test_accuracy(self):
        self.assertEqual(self.pair(fix(accuracy=40), fix()), ("uncertain", None))
    def test_future_fix(self):
        self.assertFalse(e.usable(fix(ts=1001), 1000, 120, 35))
    def test_invalid_gps(self):
        for attrs in ({}, {"latitude": 91, "longitude": 0, "gps_accuracy": 5},
                      {"latitude": 1, "longitude": 0, "gps_accuracy": 0},
                      {"latitude": float("nan"), "longitude": 0, "gps_accuracy": 5}):
            self.assertIsNone(e.fix_from_attributes(attrs, 1000))
    def test_no_missing_accuracy_guess(self):
        self.assertIsNone(e.fix_from_attributes({"latitude": 0, "longitude": 0}, 1000))
    def test_home_accuracy_buffer(self):
        zone = fix()
        self.assertEqual(e.location(fix(97), zone, 100, 1000, 120, 35), "uncertain")
        self.assertEqual(e.location(fix(10), zone, 100, 1000, 120, 35), "home")
        self.assertEqual(e.location(fix(120), zone, 100, 1000, 120, 35), "away")
    def test_dwell_reset(self):
        d = e.Dwell()
        self.assertFalse(d.check(True, 100, 30))
        self.assertFalse(d.check(False, 120, 30))
        self.assertFalse(d.check(True, 130, 30))
        self.assertTrue(d.check(True, 160, 30))
    def test_route_gaps_not_interpolated(self):
        w = e.new_walk(900)
        for f in (fix(0, 1000), fix(20, 1020), fix(500, 1200), fix(520, 1220)):
            self.assertTrue(e.append_fix(w, "pet", f, f.timestamp, 120, 35))
        m = e.route_metrics(w["pet"])
        self.assertAlmostEqual(m["distance_m"], 40, places=0)
        self.assertEqual(m["gaps"], 1)
        self.assertEqual(len(m["segments"]), 2)
    def test_route_spike_not_counted(self):
        w = e.new_walk(1000)
        for f in (fix(0, 1000), fix(1000, 1001)):
            e.append_fix(w, "pet", f, f.timestamp, 120, 35)
        self.assertIsNone(e.route_metrics(w["pet"])["distance_m"])
    def test_no_distance_when_one_fix(self):
        w = e.new_walk(1000)
        e.append_fix(w, "pet", fix(), 1000, 120, 35)
        self.assertIsNone(e.route_metrics(w["pet"])["distance_m"])
    def test_duplicate_and_prestart(self):
        w = e.new_walk(1000)
        self.assertFalse(e.append_fix(w, "pet", fix(ts=990), 1000, 120, 35))
        self.assertTrue(e.append_fix(w, "pet", fix(), 1000, 120, 35))
        self.assertFalse(e.append_fix(w, "pet", fix(ts=1001), 1001, 120, 35))
    def test_retention_and_limit(self):
        w = e.finish_walk(e.new_walk(1), 61, "manual")
        self.assertEqual(w["duration_minutes"], 1)
        self.assertEqual(e.prune([w], 1000000, 1), [])
        self.assertEqual(len(e.prune([w]*110, 100, 1)), 100)
    def test_route_point_cap(self):
        w = e.new_walk(0)
        w["pet"] = [{"timestamp": 0, "lat": 1, "lon": 1}] * e.MAX_POINTS
        self.assertFalse(e.append_fix(w, "pet", fix(), 1000, 120, 35))
        self.assertTrue(w["truncated"])

if __name__ == "__main__":
    unittest.main()
