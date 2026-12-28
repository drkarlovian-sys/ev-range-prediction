"""DrivingBehaviour: classify a driving window as Calm, Normal or Aggressive."""
import numpy as np

LABELS = ["Calm", "Normal", "Aggressive"]


def fit_thresholds(features):
    """Cut-offs taken from the spread of behaviour seen in the dataset."""
    return {
        "speed_mid": float(features.speed.quantile(0.50)),
        "speed_high": float(features.speed.quantile(0.90)),
        "accel_low": float(features.acceleration.quantile(0.25)),
        "accel_high": float(features.acceleration.quantile(0.75)),
        "hard_high": float(features.hard_accel.quantile(0.75)),
    }


def classify(speed, acceleration, hard_accel, t):
    """Works on single numbers and on whole columns."""
    speed, acceleration, hard_accel = map(np.asarray, (speed, acceleration, hard_accel))
    aggressive = ((acceleration > t["accel_high"]) | (hard_accel > t["hard_high"])
                  | (speed > t["speed_high"]))
    calm = (acceleration <= t["accel_low"]) & (speed <= t["speed_mid"])
    result = np.select([aggressive, calm], ["Aggressive", "Calm"], "Normal")
    return str(result) if result.ndim == 0 else result
