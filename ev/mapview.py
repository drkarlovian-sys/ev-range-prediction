"""Map tab: replay the recorded drives along the real road, with the model's predictions."""
import json
from pathlib import Path

import numpy as np
import streamlit as st

from . import behaviour, data
from .style import BASE_CSS

# Road line for the round trip, from OpenStreetMap data via router.project-osrm.org.
# The dataset's longitude is cut to whole minutes, too coarse to draw a route with.
ROUTE_FILE = data.ROOT / "assets" / "route.json"
DRIVERS = range(1, 9)  # driver 9's recording has a 69 km gap
STEP = 3               # one map point about every 6 s


def along_km(points):
    """Distance from the start to each [lat, lon] point of the road."""
    lat, lon = np.radians(np.array(points)).T
    steps = 6371 * np.hypot(np.diff(lat), np.diff(lon) * np.cos(lat[:-1]))
    return np.concatenate([[0], np.cumsum(steps)])


def place_on_road(trip, route, distance):
    """Kilometre along the road for every row: the odometer, shifted to best match latitude."""
    km = (trip.ODO - trip.ODO.iloc[0]).to_numpy()
    good = trip.LAT.between(-22.1, -21.6).to_numpy()
    lat = np.array(route)[:, 0]
    offsets = np.arange(-10, 10.05, 0.1)
    errors = [np.median(np.abs(np.interp(km[good] + o, distance, lat) - trip.LAT[good]))
              for o in offsets]
    return np.clip(km + offsets[int(np.argmin(errors))], 0, distance[-1])


def replay(trip, rows, predictions, thresholds, route, distance):
    """Everything the browser needs to animate one driver.

    rows and predictions are that driver's feature rows and the predictions made for them by
    a model trained on the other drivers, so the replay does not flatter the model.
    """
    km = place_on_road(trip, route, distance)[::STEP]
    part = trip.iloc[::STEP]
    odo = part.ODO.to_numpy()
    seen = odo >= rows.odometer.iloc[0]  # the model needs ten minutes of driving first
    model_km = np.interp(odo, rows.odometer, predictions)
    index = np.clip(np.searchsorted(rows.odometer, odo), 0, len(rows) - 1)
    styles = behaviour.classify(rows.speed, rows.acceleration, rows.hard_accel, thresholds)[index]
    # seconds of driving; long pauses in the recording are shortened
    gaps = part.timestamp.diff().dt.total_seconds().fillna(0).clip(0, 30)
    return {
        "km": np.round(km, 3).tolist(),
        "t": np.round(gaps.cumsum()).astype(int).tolist(),
        "speed": part.SPD.astype(int).tolist(),
        "battery": part.CH.tolist(),
        "car": part.AUT.astype(int).tolist(),
        "model": [int(round(v)) if ok else None for v, ok in zip(model_km, seen)],
        "style": [s if ok else None for s, ok in zip(styles.tolist(), seen)],
    }


@st.cache_data
def map_data(_bundle, model_modified):
    clean, _ = data.clean_data(data.load_data())
    route = json.loads(ROUTE_FILE.read_text())
    distance = along_km(route)
    features = _bundle["features"]
    drivers = {}
    for driver in DRIVERS:
        of_driver = (features.trip == driver).to_numpy()
        drivers[str(driver)] = replay(
            clean[clean.COND == driver], features[of_driver], _bundle["predictions"][of_driver],
            _bundle["thresholds"], route, distance)
    return {"route": route, "distance": np.round(distance, 3).tolist(), "drivers": drivers}


HTML = """
<div id="map">
  <div class="row">
    <button id="play" class="primary">Play</button>
    <label>Driver <select id="driver"></select></label>
    <label>Speed <select id="warp">
      <option value="10">10×</option><option value="30" selected>30×</option><option value="120">120×</option>
    </select></label>
    <button id="out">−</button><button id="in">+</button>
    <label><input type="checkbox" id="follow"> Follow car</label>
    <input type="range" id="scrub" min="0" value="0">
  </div>
  <canvas id="view" width="1000" height="560"></canvas>
  <div class="cards">
    <div>Speed<strong id="speed"></strong></div>
    <div>Battery<strong id="battery"></strong></div>
    <div>Car's range reading<strong id="car"></strong></div>
    <div>Model's prediction<strong id="model"></strong></div>
    <div>Driving style<strong id="style"></strong></div>
  </div>
  <p>Road colour behind the car: <b style="color:#2e9e4f">calm</b>, <b style="color:#2f6fde">normal</b>,
  <b style="color:#d63b3b">aggressive</b>. Map © <a href="https://www.openstreetmap.org/copyright"
  target="_blank" rel="noopener">OpenStreetMap contributors</a>.</p>
</div>
"""

CSS = BASE_CSS + """
#map { font-family: var(--st-font); color: var(--st-text-color); }
#scrub { flex: 1; min-width: 200px; }
canvas { background: #e8e4da; }
"""

_component = st.components.v2.component(
    "ev_route_map", html=HTML, css=CSS,
    js=Path(__file__).with_suffix(".js").read_text(encoding="utf-8"))


def map_tab(bundle, model_modified):
    _component(key="route_map", data=map_data(bundle, model_modified))
    st.caption(
        "A replay of recorded drives (Poços de Caldas to São João da Boa Vista and back). Each "
        "prediction comes from a model trained without that driver. The car's position is "
        "estimated from the odometer and latitude, typically within a few hundred metres.")
