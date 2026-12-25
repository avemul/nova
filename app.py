
import json
import os
from datetime import datetime, timezone
from threading import Lock

import joblib
from flask import Flask, jsonify, request, send_from_directory

from observations import historical_examples, recent_snapshot, summarize_snapshot
from train import ARTIFACTS, DATA, ROOT, train

app = Flask(__name__, static_folder="static")

if not all((ARTIFACTS / name).exists() for name in
           ["model.joblib", "metrics.json", "test_objects.csv"]):
    train()

model = joblib.load(ARTIFACTS / "model.joblib")
metrics = json.loads((ARTIFACTS / "metrics.json").read_text())
historical = historical_examples(model, ARTIFACTS / "test_objects.csv")
snapshot_path = DATA / "recent_snapshot.json"
snapshot = None
if snapshot_path.exists():
    snapshot = summarize_snapshot(json.loads(snapshot_path.read_text()), model)
refresh_lock = Lock()


@app.route("/")
def home():
    return send_from_directory(ROOT / "static", "index.html")


@app.route("/api/health")
def health():
    return jsonify({"status": "ok"})


@app.route("/api/metrics")
def model_metrics():
    return jsonify(metrics)


@app.route("/api/observations")
def observations():
    global snapshot
    if request.args.get("mode") == "historical":
        return jsonify(historical)

    if request.args.get("refresh") == "1" or snapshot is None:
        with refresh_lock:
            age = float("inf")
            if snapshot is not None:
                captured = datetime.fromisoformat(snapshot["captured_at"])
                age = (datetime.now(timezone.utc) - captured).total_seconds()
            if age >= 60:
                try:
                    raw = recent_snapshot()
                    snapshot = summarize_snapshot(raw, model)
                except Exception as error:
                    print("Recent data request failed:", error, flush=True)
                    if snapshot is None:
                        return jsonify({"error": "Recent observations unavailable. "
                                        "Try the historical examples."}), 503
                    return jsonify({**snapshot, "warning":
                                    "Could not refresh. Showing the last retrieved observations."})

    return jsonify(snapshot)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8004"))
    print(f"Nova running at http://127.0.0.1:{port}", flush=True)
    app.run(host="127.0.0.1", port=port, debug=False)
