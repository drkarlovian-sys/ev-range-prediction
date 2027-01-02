# Driving Behaviour-Based EV Remaining Time and Range Prediction

Predicts the remaining driving range and time of an electric vehicle from battery and driving data.

## Run

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m streamlit run app.py
```

Test: `.venv\Scripts\python -m unittest discover tests`

## Stages

These stages were put together from the finished code, one commit each.

| Stage | Name | What it adds |
| --- | --- | --- |
| 1 | Range prediction | Data pipeline, three models and a screen for range, driving time and driving style. |
| 2 | Data and model screens | Data tab and Model tab. |
| 3 | Driving simulator | Drive a virtual car on the recorded road and watch the prediction change. |
| 4 | Replay map | Play recorded drives on a real map beside the car's own reading. |


## Dataset

`dataset (2).csv` comes from [mreis76/electric-vehicle-telemetry-dataset](https://github.com/mreis76/electric-vehicle-telemetry-dataset) and is licensed GPL-3.0. See `DATASET_LICENSE`.
