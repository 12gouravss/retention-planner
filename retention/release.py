"""Publish a saved model, or go back to an older one. Every training run keeps its complete set of files in MLflow."""
import json
import os
import shutil

os.environ.setdefault("MLFLOW_DISABLE_TELEMETRY", "true")     # before MLflow is imported: send no usage data

import mlflow
from mlflow import MlflowClient

from retention.data import ROOT

NAME = "churn"
FILES = {"churn_model.joblib": "artifacts", "churn_metrics.json": "artifacts", "customers.csv": "artifacts",
         "retention_offer.csv": "approval/records"}


def client(root=ROOT) -> MlflowClient:
    mlflow.set_tracking_uri(f"sqlite:///{root / 'mlflow.db'}")
    return MlflowClient()


def champion(root=ROOT):
    """The model version in use, or None if there is none yet."""
    try:
        return client(root).get_model_version_by_alias(NAME, "champion")
    except mlflow.exceptions.MlflowException:
        return None


def use(version, root=ROOT):
    """Make this version the champion and put its files in place. Model, numbers and offer list always change together."""
    c = client(root)
    run = c.get_model_version(NAME, str(version)).run_id
    saved = mlflow.artifacts.download_artifacts(run_id=run, artifact_path="release", tracking_uri=mlflow.get_tracking_uri())
    for name, folder in FILES.items():
        (root / folder).mkdir(parents=True, exist_ok=True)
        # Write next to the target, then swap: a reader never sees half a file.
        shutil.copy(f"{saved}/{name}", root / folder / f"{name}.new")
        os.replace(root / folder / f"{name}.new", root / folder / name)
    (root / "artifacts" / "release.json").write_text(json.dumps({"model_version": int(version)}))
    c.set_registered_model_alias(NAME, "champion", str(version))


def history(root=ROOT) -> list[dict]:
    c, now = client(root), champion(root)
    rows = []
    for v in sorted(c.search_model_versions(f"name='{NAME}'"), key=lambda v: int(v.version)):
        m = c.get_run(v.run_id).data.metrics
        rows.append({"version": int(v.version), "valid_auc": m["valid_auc"], "in_use": now is not None and v.version == now.version})
    return rows
