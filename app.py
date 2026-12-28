"""Streamlit dashboard. Run with:  streamlit run app.py"""
import altair as alt
import joblib
import pandas as pd
import streamlit as st

from ev import behaviour, data, model

st.set_page_config(page_title="EV Range Predictor", page_icon="🔋", layout="wide")


@st.cache_resource
def load_bundle(modified):
    # Only load the file train.py wrote: joblib files can run code when opened.
    return joblib.load(model.MODEL_FILE)


# chart colours
BLUE = "#3987e5"
MARKER = "#f5b642"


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


def main():
    st.html("<style>.block-container { max-width: 1200px; padding-top: 3.5rem; } "
            "[data-testid=stMetricValue] { font-size: 1.5rem; }</style>")
    st.markdown("## :green[:material/electric_car:] EV Range Predictor")
    st.caption("Remaining range and driving time for an electric car, based on how it is driven.")
    if not model.MODEL_FILE.exists():
        st.error("No trained model found. Run `python train.py` first.")
        st.stop()
    bundle = load_bundle(model.MODEL_FILE.stat().st_mtime)
    predict_tab(bundle)


main()
