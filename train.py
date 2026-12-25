
import json
from pathlib import Path

import joblib
import pandas as pd
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.metrics import (
    accuracy_score, balanced_accuracy_score, confusion_matrix,
    precision_score, recall_score, f1_score, roc_auc_score
)
from sklearn.model_selection import train_test_split
from sklearn.utils.class_weight import compute_sample_weight

from features import FEATURES, extract_features

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
ARTIFACTS = ROOT / "artifacts"
SEED = 42
CLASSES = ["AGN", "Supernova"]


def build_features(labels, observations):
    records = []
    groups = observations.groupby("oid")
    for row in labels.itertuples(index=False):
        if row.oid not in groups.groups:
            continue
        values = extract_features(groups.get_group(row.oid))
        if values is not None:
            records.append({"oid": row.oid, "label": row.label, **values})
    return pd.DataFrame(records)


def evaluate(model, features, labels):
    prediction = model.predict(features)
    probability = model.predict_proba(features)[:, list(model.classes_).index("Supernova")]
    return {
        "accuracy": float(accuracy_score(labels, prediction)),
        "balanced_accuracy": float(balanced_accuracy_score(labels, prediction)),
        "precision": float(precision_score(labels, prediction, pos_label="Supernova", zero_division=0)),
        "recall": float(recall_score(labels, prediction, pos_label="Supernova", zero_division=0)),
        "f1": float(f1_score(labels, prediction, pos_label="Supernova", zero_division=0)),
        "auc": float(roc_auc_score(labels == "Supernova", probability)),
        "confusion": confusion_matrix(labels, prediction, labels=CLASSES).tolist()
    }


def train():
    ARTIFACTS.mkdir(exist_ok=True)
    labels = pd.read_csv(DATA / "labels.csv")
    observations = pd.read_csv(DATA / "observations.csv.gz")
    dataset = build_features(labels, observations)
    if len(dataset) < 100 or dataset["label"].nunique() != 2:
        raise ValueError("Insufficient labeled observations to train both classes.")
    training, remainder = train_test_split(
        dataset, test_size=0.4, stratify=dataset["label"], random_state=SEED)
    validation, test = train_test_split(
        remainder, test_size=0.5, stratify=remainder["label"], random_state=SEED)

    models = {
        "Random Forest": RandomForestClassifier(
            n_estimators=150, max_depth=9, min_samples_leaf=3,
            random_state=SEED, n_jobs=2),
        "Gradient Boosting": GradientBoostingClassifier(
            n_estimators=100, max_depth=3, random_state=SEED)
    }
    weights = compute_sample_weight("balanced", training["label"])
    scores = {}
    for name, model in models.items():
        model.fit(training[FEATURES], training["label"], sample_weight=weights)
        scores[name] = evaluate(model, validation[FEATURES], validation["label"])

    winner = max(scores, key=lambda name: scores[name]["balanced_accuracy"])
    results = {}
    for name, model in models.items():
        results[name] = {
            "validation": scores[name],
            "test": evaluate(model, test[FEATURES], test["label"])
        }
    model = models[winner]
    report = {
        "source": "ZTF photometry via ALeRCE; labeled nuclear transients, Anilkumar et al. (2026)",
        "label_catalog": "https://doi.org/10.5281/zenodo.21628415",
        "sampled_objects": len(labels),
        "raw_observations": len(observations),
        "eligible_objects": len(dataset),
        "class_counts": {str(k): int(v) for k, v in dataset["label"].value_counts().items()},
        "split": {"training": len(training), "validation": len(validation), "test": len(test)},
        "chosen_model": winner,
        "selection_metric": "Validation balanced accuracy",
        "models": results,
        "features": FEATURES,
        "feature_importance": {k: float(v) for k, v in zip(FEATURES, model.feature_importances_)}
    }
    joblib.dump(model, ARTIFACTS / "model.joblib")
    (ARTIFACTS / "metrics.json").write_text(json.dumps(report, indent=2))
    test[["oid", "label"]].to_csv(ARTIFACTS / "test_objects.csv", index=False)
    print(f"Trained on {len(training)} objects; selected {winner}.")
    print(f"Test balanced accuracy: {results[winner]['test']['balanced_accuracy']:.1%}")
    return report


if __name__ == "__main__":
    train()
