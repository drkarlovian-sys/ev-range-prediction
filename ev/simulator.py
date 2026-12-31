"""Driving simulator tab: the browser drives the car, the trained model predicts the range."""
from pathlib import Path

import numpy as np
import streamlit as st

from . import behaviour, data, model
from .style import BASE_CSS

STEP_KM = 0.2

HTML = """
<div id="sim" tabindex="0">
  <div class="row">
    <button id="start" class="primary">Start</button>
    <button id="gas">▲ Accelerate</button>
    <button id="stop">▼ Brake</button>
    <button id="reset">Reset</button>
    <label>Driver <select id="mode">
      <option value="manual">You</option><option value="calm">Auto: calm</option>
      <option value="normal">Auto: normal</option><option value="aggressive">Auto: aggressive</option>
    </select></label>
    <label>Time <select id="warp">
      <option value="1">1×</option><option value="5" selected>5×</option><option value="20">20×</option>
    </select></label>
    <label><input type="checkbox" id="ac"> AC</label>
    <label><input type="checkbox" id="eco"> Eco</label>
    <label>Start battery <input type="range" id="battery" min="5" max="100" value="80">
      <span id="batteryLabel">80%</span></label>
  </div>
  <canvas id="view" width="1000" height="320"></canvas>
  <div class="row">Driven <b id="km"></b> in <b id="clock"></b></div>
  <div class="cards">
    <div>Model: range left<strong id="range">–</strong></div>
    <div>Model: time left<strong id="left">–</strong></div>
    <div>Driving style<strong id="style">–</strong></div>
    <div>Simulator's own estimate<strong id="physics">–</strong></div>
  </div>
  <p>Click the road, then hold ↑ to accelerate (add Shift to floor it), ↓ to brake, C for cruise
  control. The model starts predicting after 30 seconds of driving.</p>
</div>
"""

CSS = BASE_CSS + """
#sim { font-family: var(--st-font); color: var(--st-text-color); outline: none; }
"""

_component = st.components.v2.component(
    "ev_driving_simulator", html=HTML, css=CSS,
    js="".join((Path(__file__).parent / name).read_text(encoding="utf-8")
               for name in ("car.js", "simulator.js")))


@st.cache_data
def road_profile():
    """Height of the real road, from the first driver's trip."""
    clean, _ = data.clean_data(data.load_data())
    trip = clean[(clean.COND == 1) & (clean.ALT > 0)]
    km = trip.ODO - trip.ODO.iloc[0]
    points = np.arange(0, km.iloc[-1], STEP_KM)
    return {"step_km": STEP_KM, "length_km": float(points[-1]),
            "altitude": np.round(np.interp(points, km, trip.ALT), 1).tolist()}


def predict_drive(bundle, telemetry):
    """Turn the simulator's measured driving into the model's prediction."""
    typical = bundle["features"][data.FEATURES].median()
    inputs = {name: float(typical[name] if telemetry.get(name) is None else telemetry[name])
              for name in data.FEATURES}
    # regenerative braking can make downhill consumption negative; hard driving can exceed the cap
    inputs["consumption"] = min(150.0, max(0.0, inputs["consumption"]))
    inputs["speed"] = min(200.0, max(1.0, inputs["speed"]))
    result = model.predict(bundle, inputs)
    hours, minutes = divmod(round(result["time_h"] * 60), 60)
    used = telemetry.get("consumption")
    return {
        "range_km": round(result["range_km"]),
        # standing still or crawling would give an absurd time
        "time": f"{hours} h {minutes:02d} min" if inputs["speed"] >= 5 else "–",
        "style": behaviour.classify(inputs["speed"], inputs["acceleration"],
                                    inputs["hard_accel"], bundle["thresholds"]),
        # a short downhill stretch implies absurd distances, so cap what is shown
        "physics_km": min(500, round(inputs["battery"] / used * 100)) if used and used > 1 else None,
    }


@st.fragment
def simulator_tab(bundle):
    state = st.session_state.get("simulator") or {}
    telemetry = state.get("telemetry")
    _component(key="simulator", on_telemetry_change=lambda: None,
               data={"road": road_profile(),
                     "prediction": predict_drive(bundle, telemetry) if telemetry else None})
    st.caption(
        "The road heights come from the dataset. The car's movement and battery drain are a "
        "simplified physics model with assumed values for a 40 kWh car, not measurements. "
        "The model was trained on the car's own range display and does not see the slope.")
