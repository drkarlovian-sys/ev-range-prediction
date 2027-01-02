"""Unit, integration, validation and UI tests. Run:  python -m unittest discover tests"""
import io
import unittest
from unittest import mock

import joblib
import pandas as pd
from streamlit.testing.v1 import AppTest

from ev import behaviour, data, mapview, model, simulator

ROW = dict(id=1, COND=1, Y=23, M=10, D=24, H=10, MIN=5, SEC=1, CH=80.0, SPD=50,
           ODO=100.0, ACC=10, BRK=0, AUT=200, AIR=0, ECO=0)
INPUTS = dict(battery=70, speed=60, acceleration=15, hard_accel=10, braking=8,
              consumption=44, ac=0, eco=0)


class CleaningTests(unittest.TestCase):
    def test_bad_rows_are_removed(self):
        rows = [ROW, ROW, {**ROW, "id": 2, "H": 83}, {**ROW, "id": 3, "CH": 140},
                {**ROW, "id": 4, "SPD": None}]
        clean, report = data.clean_data(pd.DataFrame(rows))
        self.assertEqual(len(clean), 1)
        self.assertEqual([report[k] for k in ("duplicates", "missing_values",
                                              "invalid_timestamp", "out_of_range")], [1, 1, 1, 1])

    def test_missing_column_is_reported(self):
        with self.assertRaisesRegex(ValueError, "CH"):
            data.load_data(io.StringIO(pd.DataFrame([ROW]).drop(columns="CH").to_csv()))


class BehaviourTests(unittest.TestCase):
    def test_labels(self):
        t = dict(speed_mid=60, speed_high=84, accel_low=10, accel_high=18, hard_high=19)
        self.assertEqual(behaviour.classify(40, 5, 0, t), "Calm")
        self.assertEqual(behaviour.classify(65, 14, 5, t), "Normal")
        self.assertEqual(behaviour.classify(100, 25, 40, t), "Aggressive")


class PredictionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bundle = joblib.load(model.MODEL_FILE)

    def test_range_and_time(self):
        result = model.predict(self.bundle, INPUTS)
        self.assertTrue(50 < result["range_km"] < 300)
        self.assertAlmostEqual(result["time_h"], result["range_km"] / 60)

    def test_range_follows_battery(self):
        ranges = [model.predict(self.bundle, {**INPUTS, "battery": b})["range_km"]
                  for b in (0, 5, 20, 50, 90)]
        self.assertEqual(ranges[0], 0)
        self.assertEqual(ranges, sorted(ranges))

    def test_invalid_inputs_rejected(self):
        for bad in ({"battery": 120}, {"speed": 0}, {"braking": float("nan")}):
            with self.assertRaises(ValueError):
                model.predict(self.bundle, {**INPUTS, **bad})

    def test_beats_fixed_consumption(self):
        r = self.bundle["results"]
        unseen = r[r.test == "unseen_trip"].set_index("model").MAE
        self.assertLess(unseen[self.bundle["name"]], unseen["Fixed consumption (baseline)"])


class DashboardTests(unittest.TestCase):
    def test_runs_and_reacts_to_battery(self):
        app = AppTest.from_file(str(data.ROOT / "app.py"), default_timeout=60).run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        before = app.metric[0].value
        app.slider[0].set_value(30).run()
        self.assertFalse(app.exception)
        self.assertNotEqual(app.metric[0].value, before)


class SimulatorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bundle = joblib.load(model.MODEL_FILE)

    def test_prediction_from_driving(self):
        out = simulator.predict_drive(self.bundle, INPUTS)
        self.assertTrue(50 < out["range_km"] < 300)
        self.assertEqual(out["physics_km"], round(70 / 44 * 100))

    def test_early_downhill_and_standstill_values_are_handled(self):
        out = simulator.predict_drive(
            self.bundle, {**INPUTS, "consumption": None, "speed": 0})
        self.assertEqual((out["time"], out["physics_km"]), ("–", None))
        out = simulator.predict_drive(self.bundle, {**INPUTS, "consumption": -12})
        self.assertIsNone(out["physics_km"])

    def test_road_profile(self):
        road = simulator.road_profile()
        self.assertGreater(road["length_km"], 60)
        self.assertTrue(all(a > 0 for a in road["altitude"]))

class MapTests(unittest.TestCase):
    def test_replay_stays_on_road_and_uses_unseen_predictions(self):
        bundle = joblib.load(model.MODEL_FILE)
        out = mapview.map_data(bundle, 0)
        self.assertEqual(len(out["drivers"]), 8)
        for run in out["drivers"].values():
            self.assertEqual({len(v) for v in run.values()}, {len(run["km"])})
            self.assertTrue(0 <= min(run["km"]) and max(run["km"]) <= out["distance"][-1])
            self.assertEqual(run["km"], sorted(run["km"]))
            self.assertIsNone(run["model"][0])
            self.assertIsNotNone(run["model"][-1])


if __name__ == "__main__":
    unittest.main()
