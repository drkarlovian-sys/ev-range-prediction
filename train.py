"""Run the whole pipeline: clean, engineer, compare models, save the best one and charts."""
import time

import joblib
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from ev import behaviour, data, model

RESULTS = data.ROOT / "results"


def save_plot(fig, name):
    fig.tight_layout()
    fig.savefig(RESULTS / name, dpi=150)
    plt.close(fig)


def main():
    RESULTS.mkdir(exist_ok=True)
    model.MODEL_FILE.parent.mkdir(exist_ok=True)

    clean, report = data.clean_data(data.load_data())
    print("Cleaning:", report)
    features = data.engineer_features(clean)
    print(f"Feature rows: {len(features)} from {features.trip.nunique()} trips")
    clean.to_csv(RESULTS / "processed_dataset.csv", index=False)

    results, predictions = model.evaluate(features)
    print(results.round(3).to_string(index=False))
    results.to_csv(RESULTS / "metrics.csv", index=False)

    best = model.best_model_name(results)
    fitted = model.make_models()[best].fit(features[data.FEATURES], features[data.TARGET])
    if hasattr(fitted, "n_jobs"):
        fitted.n_jobs = 1
    thresholds = behaviour.fit_thresholds(features)
    features["behaviour"] = behaviour.classify(
        features.speed, features.acceleration, features.hard_accel, thresholds)
    bundle = {"model": fitted, "name": best, "thresholds": thresholds,
              "results": results, "report": report, "features": features,
              "predictions": predictions[best]}
    joblib.dump(bundle, model.MODEL_FILE, compress=3)

    start = time.perf_counter()
    for _ in range(100):
        model.predict(bundle, features[data.FEATURES].iloc[0].to_dict())
    print(f"Best model: {best}. Response time: {(time.perf_counter() - start) * 10:.1f} ms per prediction")

    fig, ax = plt.subplots(figsize=(6, 6))
    ax.scatter(features[data.TARGET], predictions[best], s=4, alpha=0.3)
    ax.axline((100, 100), slope=1, color="black", linewidth=1)
    ax.set(xlabel="Actual range (km)", ylabel="Predicted range (km)",
           title=f"{best}: each trip predicted from the other trips")
    save_plot(fig, "actual_vs_predicted.png")

    unseen = results[results.test == "unseen_trip"]
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.barh(unseen.model, unseen.MAE)
    ax.invert_yaxis()
    ax.set(xlabel="Mean absolute error on unseen trips (km), lower is better")
    save_plot(fig, "model_comparison.png")

    by_class = features[features.consumption > 0].groupby("behaviour").consumption.median()
    fig, ax = plt.subplots(figsize=(6, 4))
    by_class.reindex(behaviour.LABELS).plot.bar(ax=ax, rot=0)
    ax.set(xlabel="", ylabel="Median battery % used per 100 km",
           title="Driving behaviour and battery use")
    save_plot(fig, "behaviour_consumption.png")
    print(by_class.round(1).to_string())


if __name__ == "__main__":
    main()
