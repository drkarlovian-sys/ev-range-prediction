"""EVData and DataPreprocessing: load, validate, clean and engineer features."""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "dataset (2).csv"

# id, COND = trip, CH = battery %, SPD = km/h, ODO = km, ACC = accelerator pedal %,
# BRK = brake, AUT = range shown by the car (km), AIR = air conditioning, ECO = eco mode
REQUIRED = ["id", "COND", "Y", "M", "D", "H", "MIN", "SEC",
            "CH", "SPD", "ODO", "ACC", "BRK", "AUT", "AIR", "ECO"]

FEATURES = ["battery", "speed", "acceleration", "hard_accel", "braking",
            "consumption", "ac", "eco"]
TARGET = "range_km"

WINDOW = 300          # samples of about 2 s each, so roughly 10 minutes
STEP = 5              # keep one row every ~10 s; neighbouring rows are near-identical
LENGTH_KM = 10         # stretch length used for battery-use estimates
HARD_ACCEL_PEDAL = 30  # pedal % above which a sample counts as hard acceleration


def load_data(source=DATASET):
    """Read the CSV (path or uploaded file) and check the needed columns exist."""
    df = pd.read_csv(source)
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise ValueError(f"Dataset is missing columns: {', '.join(missing)}")
    return df


def clean_data(df):
    """Drop duplicates, missing values and impossible readings.

    Returns the cleaned frame and a dict counting the rows removed at each step.
    """
    report = {"rows_in": len(df)}

    out = df.drop_duplicates()
    report["duplicates"] = len(df) - len(out)

    before = len(out)
    out = out.dropna(subset=REQUIRED)
    report["missing_values"] = before - len(out)

    before = len(out)
    when = pd.to_datetime(
        dict(year=2000 + out.Y, month=out.M, day=out.D,
             hour=out.H, minute=out.MIN, second=out.SEC),
        errors="coerce")
    # to_datetime rolls hour 83 over into later days, so check the ranges too
    valid_time = (when.notna() & (out.Y > 0) & out.H.between(0, 23)
                  & out.MIN.between(0, 59) & out.SEC.between(0, 59))
    out = out[valid_time].assign(timestamp=when[valid_time])
    report["invalid_timestamp"] = before - len(out)

    before = len(out)
    out = out[out.CH.between(0, 100) & out.SPD.between(0, 200)
              & out.ACC.between(0, 100) & out.AUT.between(1, 600) & (out.ODO > 0)]
    report["out_of_range"] = before - len(out)

    report["rows_out"] = len(out)
    # id increases with time inside a trip
    return out.sort_values(["COND", "id"]).reset_index(drop=True), report


def engineer_features(df, window=WINDOW, step=STEP):
    """Rolling driving-behaviour features, computed separately for every trip."""
    frames = []
    for trip, g in df.groupby("COND"):
        roll = lambda s: s.rolling(window).mean()
        distance = g.ODO - g.ODO.shift(window)
        used = g.CH.shift(window) - g.CH
        f = pd.DataFrame({
            "trip": trip,
            "battery": g.CH,
            "speed": roll(g.SPD),
            "acceleration": roll(g.ACC),
            "hard_accel": roll((g.ACC > HARD_ACCEL_PEDAL).astype(float)) * 100,
            "braking": roll((g.BRK > 0).astype(float)) * 100,
            # battery % used per 100 km over the recent window
            "consumption": (used / distance.where(distance > 0.5) * 100).clip(0, 150),
            "ac": (g.AIR > 0).astype(int),
            "eco": (g.ECO > 0).astype(int),
            TARGET: g.AUT,
            "odometer": g.ODO,
        })
        frames.append(f.iloc[window::step])
    if not frames:
        raise ValueError("Dataset has no usable rows")
    return pd.concat(frames).replace([np.inf, -np.inf], np.nan).dropna().reset_index(drop=True)


def stretches(clean):
    """One row for every 0.1 km step of the odometer: the 10 km starting there."""
    rows = []
    for trip, g in clean.groupby("COND"):
        g = g[g.ALT > 0].reset_index(drop=True)  # 0 m means no GPS fix
        odo = g.ODO.to_numpy()
        for start in np.unique(odo, return_index=True)[1]:
            end = np.searchsorted(odo, odo[start] + LENGTH_KM - 0.05)
            if end >= len(g):
                break
            part = g.iloc[start:end + 1]
            seconds = (part.timestamp.iloc[-1] - part.timestamp.iloc[0]).total_seconds()
            km = odo[end] - odo[start]
            if seconds <= 0 or not 9.5 <= km <= 10.5:
                continue
            rows.append({"trip": trip, "speed": km / seconds * 3600,
                         "climb": (part.ALT.iloc[-1] - part.ALT.iloc[0]) / (km * 1000),
                         "ac": (part.AIR > 0).mean(), "eco": (part.ECO > 0).mean(),
                         "used": part.CH.iloc[0] - part.CH.iloc[-1]})
    return pd.DataFrame(rows)
