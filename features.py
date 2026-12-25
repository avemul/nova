
import numpy as np
import pandas as pd

FEATURES = [
    "observations", "span_days", "brightness_range", "brightness_std",
    "typical_change", "brightest_magnitude", "rise_rate", "fade_rate",
    "peak_position"
]
WINDOW_DAYS = 90
MIN_OBSERVATIONS = 6


def clean_observations(rows):
    rows = rows.copy()
    for column in ["mjd", "fid", "isdiffpos", "magpsf", "sigmapsf"]:
        rows[column] = pd.to_numeric(rows[column], errors="coerce")
    rows = rows.dropna(subset=["mjd", "magpsf", "sigmapsf", "fid", "isdiffpos"])
    rows = rows[
        rows["fid"].isin([1, 2]) &
        (rows["isdiffpos"] == 1) &
        rows["magpsf"].between(5, 30) &
        rows["sigmapsf"].between(0.001, 0.5)
    ].sort_values("mjd")
    if rows.empty:
        return rows
    return rows[rows["mjd"] <= rows["mjd"].iloc[0] + WINDOW_DAYS]


def extract_features(rows):
    rows = clean_observations(rows)
    if rows.empty:
        return None
    band = rows["fid"].value_counts().idxmax()
    curve = rows[rows["fid"] == band]
    if len(curve) < MIN_OBSERVATIONS:
        return None

    times = curve["mjd"].to_numpy()
    magnitudes = curve["magpsf"].to_numpy()
    span = float(times[-1] - times[0])
    if span < 1:
        return None

    peak = int(np.argmin(magnitudes))
    peak_mag = float(magnitudes[peak])
    rise = (float(magnitudes[0]) - peak_mag) / (times[peak] - times[0] + 1)
    fade = (float(magnitudes[-1]) - peak_mag) / (times[-1] - times[peak] + 1)

    return {
        "observations": len(curve),
        "span_days": span,
        "brightness_range": float(np.percentile(magnitudes, 90) -
                                  np.percentile(magnitudes, 10)),
        "brightness_std": float(np.std(magnitudes)),
        "typical_change": float(np.median(np.abs(np.diff(magnitudes)))),
        "brightest_magnitude": peak_mag,
        "rise_rate": float(rise),
        "fade_rate": float(fade),
        "peak_position": float((times[peak] - times[0]) / span)
    }
