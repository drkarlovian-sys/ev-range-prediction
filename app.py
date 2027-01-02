"""Streamlit dashboard. Run with:  streamlit run app.py"""
import logging

import altair as alt
import joblib
import pandas as pd
import streamlit as st

from ev import behaviour, data, model
from ev.mapview import map_tab
from ev.simulator import simulator_tab

st.set_page_config(page_title="EV Range Predictor", page_icon="🔋", layout="wide")


@st.cache_resource
def load_bundle(modified):
    # Only load the file train.py wrote: joblib files can run code when opened.
    return joblib.load(model.MODEL_FILE)


# chart colours: one blue for single series; behaviour colours match the map
BLUE = "#3987e5"
MARKER = "#f5b642"
BEHAVIOUR_COLOURS = ["#2e9e4f", "#2f6fde", "#d63b3b"]


def predict_tab(bundle):
    f = bundle["features"]
    typical = f[data.FEATURES].median()

    left, right = st.columns([2, 3], gap="large")
    with left, st.container(border=True):
        st.markdown("**Your driving**")
        battery = st.slider("Battery percentage (%)", 0, 100, 70)
        speed = st.slider("Average speed (km/h)", 5, 130, int(typical.speed))
        with st.container(horizontal=True):
            ac = st.toggle("Air conditioning")
            eco = st.toggle("Eco mode")
        with st.expander("More driving details"):
            consumption = st.slider("Recent energy consumption (battery % per 100 km)",
                                    0, 130, int(typical.consumption))
            acceleration = st.slider("Average accelerator pedal (%)", 0, 40, int(typical.acceleration))
            hard_accel = st.slider("Time spent in hard acceleration (%)", 0, 75, int(typical.hard_accel))
            braking = st.slider("Time spent braking (%)", 0, 55, int(typical.braking))

    inputs = {"battery": battery, "speed": speed, "acceleration": acceleration,
              "hard_accel": hard_accel, "braking": braking, "consumption": consumption,
              "ac": int(ac), "eco": int(eco)}
    result = model.predict(bundle, inputs)
    style = behaviour.classify(speed, acceleration, hard_accel, bundle["thresholds"])
    hours, minutes = divmod(round(result["time_h"] * 60), 60)

    with right:
        a, b, c = st.columns(3)
        a.metric("Remaining range", f"{result['range_km']:.0f} km", border=True)
        b.metric("Driving time", f"{hours}h {minutes:02d}m", border=True)
        c.metric("Driving style", style, border=True)
        if battery < f.battery.min():
            st.warning(f"The data has nothing below {f.battery.min():.0f}% battery, "
                       "so this value is a proportional estimate.")

        levels = list(range(0, 101, 5))
        curve = pd.DataFrame({"battery": levels, "range": [
            model.predict(bundle, {**inputs, "battery": v})["range_km"] for v in levels]})
        x = alt.X("battery:Q", title="Battery (%)", scale=alt.Scale(domain=[0, 100]))
        y = alt.Y("range:Q", title="Range (km)")
        tips = [alt.Tooltip("battery:Q", title="Battery (%)"),
                alt.Tooltip("range:Q", title="Range (km)", format=".0f")]
        base = alt.Chart(curve).encode(x=x, y=y, tooltip=tips)
        now = alt.Chart(pd.DataFrame({"battery": [battery], "range": [result["range_km"]]})).mark_point(
            filled=True, size=180, color=MARKER, opacity=1).encode(x=x, y=y, tooltip=tips)
        with st.container(border=True):
            st.markdown("**Range at every battery level, driving like this**")
            st.altair_chart(base.mark_area(color=BLUE, opacity=0.15)
                            + base.mark_line(color=BLUE, strokeWidth=2) + now, height=280)
        st.caption("Driving time is the predicted range divided by the average speed entered.")


@st.cache_data
def analyse(uploaded):
    clean, report = data.clean_data(data.load_data(uploaded or data.DATASET))
    return data.engineer_features(clean), report


def data_tab(bundle):
    with st.expander("Load another driving dataset (same columns)"):
        uploaded = st.file_uploader("CSV file", type="csv")
    try:
        features, report = analyse(uploaded)
    except ValueError as error:
        st.error(str(error))
        return
    except Exception:
        logging.exception("Could not process dataset")
        st.error("That file could not be read. Check that it is a CSV with the expected columns.")
        return

    removed = report["rows_in"] - report["rows_out"]
    a, b, c = st.columns(3)
    a.metric("Rows loaded", f"{report['rows_in']:,}", border=True)
    b.metric("Rows removed by cleaning", f"{removed:,}", border=True)
    c.metric("Rows used", f"{report['rows_out']:,}", border=True)
    st.caption("Removed: " + ", ".join(
        f"{v:,} {k.replace('_', ' ')}" for k, v in report.items() if k not in ("rows_in", "rows_out")))

    features["behaviour"] = behaviour.classify(
        features.speed, features.acceleration, features.hard_accel, bundle["thresholds"])
    summary = features.groupby("behaviour")[["speed", "acceleration", "braking", "consumption"]].median()
    summary = summary.reindex(behaviour.LABELS).dropna()
    st.markdown("**Typical values for each driving style (medians)**")
    st.dataframe(summary.round(1).rename(columns={
        "speed": "Speed (km/h)", "acceleration": "Accelerator (%)",
        "braking": "Time braking (%)", "consumption": "Battery % per 100 km"}))

    left, right = st.columns(2, gap="large")
    with left, st.container(border=True):
        st.markdown("**Battery use by driving style**")
        base = alt.Chart(summary.reset_index()).encode(
            x=alt.X("behaviour:N", sort=behaviour.LABELS, title=None, axis=alt.Axis(labelAngle=0)),
            y=alt.Y("consumption:Q", title="Battery % per 100 km"),
            tooltip=["behaviour:N", alt.Tooltip("consumption:Q", format=".1f")])
        bars = base.mark_bar(cornerRadiusEnd=4, size=56).encode(color=alt.Color(
            "behaviour:N", legend=None,
            scale=alt.Scale(domain=behaviour.LABELS, range=BEHAVIOUR_COLOURS)))
        st.altair_chart(bars, height=300)
    with right, st.container(border=True):
        st.markdown("**Speed, pedal and battery use**")
        points = alt.Chart(features[["speed", "acceleration", "consumption"]]).mark_circle(size=18).encode(
            x=alt.X("speed:Q", title="Average speed (km/h)"),
            y=alt.Y("acceleration:Q", title="Accelerator pedal (%)"),
            color=alt.Color("consumption:Q", title="% per 100 km",
                            scale=alt.Scale(range=["#184f95", "#3987e5", "#cde2fb"])),
            tooltip=[alt.Tooltip(n, format=".1f") for n in ("speed", "acceleration", "consumption")])
        st.altair_chart(points, height=300)


def evaluation_tab(bundle):
    results = bundle["results"]
    chosen = results[(results.model == bundle["name"]) & (results.test == "unseen_trip")].iloc[0]
    a, b, c = st.columns(3)
    a.metric("Model in use", bundle["name"], border=True)
    b.metric("Average error on unseen trips", f"{chosen.MAE:.1f} km", border=True)
    c.metric("R² on unseen trips", f"{chosen.R2:.3f}", border=True)

    left, right = st.columns(2, gap="large")
    with left, st.container(border=True):
        st.markdown("**Average error on unseen trips (lower is better)**")
        unseen = results[results.test == "unseen_trip"]
        base = alt.Chart(unseen).encode(
            y=alt.Y("model:N", sort="x", title=None, axis=alt.Axis(labelLimit=220)),
            x=alt.X("MAE:Q", title="Error (km)"),
            tooltip=["model:N", alt.Tooltip("MAE:Q", format=".2f")])
        st.altair_chart(base.mark_bar(color=BLUE, cornerRadiusEnd=4, size=26)
                        + base.mark_text(align="left", dx=6, color="#e7edf2").encode(
                            text=alt.Text("MAE:Q", format=".1f")), height=300)
    with right, st.container(border=True):
        st.markdown("**Predicted against actual range**")
        pairs = pd.DataFrame({"actual": bundle["features"][data.TARGET].to_numpy(),
                              "predicted": bundle["predictions"]})
        ends = [float(pairs.min().min()), float(pairs.max().max())]
        x = alt.X("actual:Q", title="Actual range (km)", scale=alt.Scale(zero=False))
        y = alt.Y("predicted:Q", title="Predicted range (km)", scale=alt.Scale(zero=False))
        dots = alt.Chart(pairs).mark_circle(size=12, color=BLUE, opacity=0.35).encode(
            x=x, y=y, tooltip=[alt.Tooltip("actual:Q", format=".0f"),
                               alt.Tooltip("predicted:Q", format=".0f")])
        perfect = alt.Chart(pd.DataFrame({"actual": ends, "predicted": ends})).mark_line(
            color=MARKER, strokeWidth=2).encode(x=x, y=y)
        st.altair_chart(dots + perfect, height=300)
        st.caption("Dots on the orange line are exactly right.")

    st.markdown("**All results**")
    st.dataframe(results.round(3), hide_index=True)
    st.caption(
        "unseen_trip: tested on a trip left out of training. random_split: 80/20 split of rows, "
        "which is optimistic because neighbouring rows are nearly identical. The models learn "
        "the range shown by the car, not a distance measured by driving until the battery is empty.")


def main():
    st.html("<style>.block-container { max-width: 1200px; padding-top: 3.5rem; } "
            "[data-testid=stMetricValue] { font-size: 1.5rem; }</style>")
    st.markdown("## :green[:material/electric_car:] EV Range Predictor")
    st.caption("Remaining range and driving time for an electric car, based on how it is driven.")
    if not model.MODEL_FILE.exists():
        st.error("No trained model found. Run `python train.py` first.")
        st.stop()
    bundle = load_bundle(model.MODEL_FILE.stat().st_mtime)
    predict, simulator, route, dataset, evaluation = st.tabs(
        [":material/speed: Predict",
         ":material/sports_esports: Simulator",
         ":material/map: Replay map",
         ":material/table_chart: Data",
         ":material/query_stats: Model"])
    with predict:
        predict_tab(bundle)
    with simulator:
        simulator_tab(bundle)
    with route:
        map_tab(bundle, model.MODEL_FILE.stat().st_mtime)
    with dataset:
        data_tab(bundle)
    with evaluation:
        evaluation_tab(bundle)


main()
