
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode

import pandas as pd

from features import FEATURES, clean_observations, extract_features
from prepare_data import API_URL, download, get_photometry

DATA = Path(__file__).resolve().parent / "data"
MJD_EPOCH = datetime(1858, 11, 17, tzinfo=timezone.utc)


def mjd_date(mjd):
    return (MJD_EPOCH + timedelta(days=float(mjd))).strftime("%Y-%m-%d")


def recent_snapshot():
    parameters = {"page_size": 24, "order_by": "firstmjd",
                  "order_mode": "DESC", "ndet": 12}
    response = json.loads(download(API_URL + "/objects/?" + urlencode(parameters),
                                   timeout=25))
    objects = response.get("items", [])
    if not objects:
        raise ValueError("The recent observation list was empty.")
    ids = [row["oid"] for row in objects]
    points = get_photometry(ids)
    if points.empty:
        raise ValueError("Recent objects had no returned photometry.")
    metadata = [{
        "oid": row["oid"],
        "ra": float(row["meanra"]),
        "dec": float(row["meandec"]),
        "last_seen": mjd_date(row["lastmjd"])
    } for row in objects if row.get("meanra") is not None and row.get("meandec") is not None]
    return {
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "objects": metadata,
        "measurements": points.to_dict(orient="records")
    }


def object_summary(metadata, measurements, model):
    clean = clean_observations(measurements)
    features = extract_features(measurements)
    probability = None
    classification = "Insufficient observations"
    if features is not None:
        row = pd.DataFrame([features], columns=FEATURES)
        probability = float(model.predict_proba(row)[0][
            list(model.classes_).index("Supernova")])
        classification = "Supernova-like" if probability >= 0.5 else "AGN-like"

    points = []
    for point in clean.itertuples(index=False):
        points.append({
            "mjd": float(point.mjd),
            "magnitude": float(point.magpsf),
            "error": float(point.sigmapsf),
            "band": "g" if int(point.fid) == 1 else "r"
        })
    result = {
        "oid": metadata["oid"], "ra": float(metadata["ra"]),
        "dec": float(metadata["dec"]), "label": metadata.get("label"),
        "original_class": metadata.get("original_class"),
        "classification": classification,
        "supernova_score": probability,
        "observations": len(points),
        "first_seen": mjd_date(clean["mjd"].iloc[0]) if len(clean) else None,
        "last_seen": metadata.get("last_seen") or (
            mjd_date(clean["mjd"].iloc[-1]) if len(clean) else None),
        "features": features, "points": points
    }
    return result


def summarize_snapshot(snapshot, model):
    rows = pd.DataFrame(snapshot["measurements"])
    groups = rows.groupby("oid")
    objects = []
    for metadata in snapshot["objects"]:
        oid = metadata["oid"]
        if oid in groups.groups:
            objects.append(object_summary(metadata, groups.get_group(oid), model))
    return {
        "objects": objects, "captured_at": snapshot["captured_at"],
        "mode": "Recent observations"
    }


def historical_examples(model, test_file):
    labels = pd.read_csv(DATA / "labels.csv")
    test_ids = pd.read_csv(test_file)
    examples = pd.concat([
        test_ids[test_ids["label"] == label].head(10)
        for label in ["Supernova", "AGN"]
    ])
    records = labels[labels["oid"].isin(examples["oid"])]
    observations = pd.read_csv(DATA / "observations.csv.gz")
    groups = observations[observations["oid"].isin(examples["oid"])].groupby("oid")
    results = []
    for row in records.to_dict(orient="records"):
        results.append(object_summary(row, groups.get_group(row["oid"]), model))
    return {"objects": results, "captured_at": None, "mode": "Holdout examples"}


if __name__ == "__main__":
    snapshot = recent_snapshot()
    (DATA / "recent_snapshot.json").write_text(json.dumps(snapshot, allow_nan=False))
    print(f"Saved {len(snapshot['objects'])} recent ZTF objects.")
