"""Prediction: train, evaluate and use the range models."""
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import LeaveOneGroupOut, cross_val_predict, train_test_split
from sklearn.tree import DecisionTreeRegressor

from .data import FEATURES, ROOT, TARGET

MODEL_FILE = ROOT / "models" / "ev_model.joblib"


def make_models():
    return {
        "Linear Regression": LinearRegression(),
        "Decision Tree": DecisionTreeRegressor(max_depth=8, min_samples_leaf=10, random_state=0),
        "Random Forest": RandomForestRegressor(n_estimators=100, min_samples_leaf=5,
                                               random_state=0, n_jobs=-1),
    }


def scores(actual, predicted):
    return {"MAE": float(mean_absolute_error(actual, predicted)),
            "MSE": float(mean_squared_error(actual, predicted)),
            "R2": float(r2_score(actual, predicted))}


def evaluate(features):
    """Score every model two ways.

    unseen_trip: train on all trips but one, test on the one left out. This is the
                 figure to quote, and the one used to choose the model.
    random_split: the usual 80/20 split. Rows 10 s apart land on both sides, so it
                  flatters the tree models.
    Returns (table of scores, unseen-trip predictions per model).
    """
    X, y, trips = features[FEATURES], features[TARGET], features.trip
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=0)
    rows, predictions = [], {}
    for name, model in make_models().items():
        held_out = cross_val_predict(model, X, y, groups=trips, cv=LeaveOneGroupOut())
        predictions[name] = held_out
        rows.append({"model": name, "test": "unseen_trip", **scores(y, held_out)})
        random = model.fit(X_train, y_train).predict(X_test)
        rows.append({"model": name, "test": "random_split", **scores(y_test, random)})

    # Reference point: the same km per battery % for everyone (learned without the test trip)
    fixed = np.zeros(len(features))
    for train, test in LeaveOneGroupOut().split(X, y, trips):
        km_per_percent = (y.iloc[train] / X.battery.iloc[train]).mean()
        fixed[test] = X.battery.iloc[test] * km_per_percent
    rows.append({"model": "Fixed consumption (baseline)", "test": "unseen_trip", **scores(y, fixed)})
    return pd.DataFrame(rows), predictions


def best_model_name(results):
    real = results[(results.test == "unseen_trip") & results.model.isin(make_models())]
    return real.loc[real.MAE.idxmin(), "model"]


def predict(bundle, inputs):
    """Predict remaining range (km) and driving time (hours) for one set of inputs."""
    limits = {"battery": (0, 100), "speed": (1, 200), "acceleration": (0, 100),
              "hard_accel": (0, 100), "braking": (0, 100), "consumption": (0, 150),
              "ac": (0, 1), "eco": (0, 1)}
    for name in FEATURES:
        if name not in inputs:
            raise ValueError(f"Missing input: {name}")
        low, high = limits[name]
        if not low <= inputs[name] <= high:  # also rejects NaN
            raise ValueError(f"{name} must be between {low} and {high}")
    if inputs["battery"] == 0:
        return {"range_km": 0.0, "time_h": 0.0}
    # Trees cannot extrapolate: below the lowest battery seen in training they would keep
    # reporting that level's range, so scale it down towards zero instead.
    lowest = float(bundle["features"].battery.min())
    row = pd.DataFrame([inputs], columns=FEATURES)
    row["battery"] = max(inputs["battery"], lowest)
    range_km = max(0.0, float(bundle["model"].predict(row)[0]))
    range_km *= min(1.0, inputs["battery"] / lowest)
    return {"range_km": range_km, "time_h": range_km / inputs["speed"]}
