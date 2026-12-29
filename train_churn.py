"""Parts 1-3: compare the models, keep the simplest one that is good enough and save everything the app needs."""
import json
import os
import tempfile
from pathlib import Path

os.environ.setdefault("MLFLOW_DISABLE_TELEMETRY", "true")     # before MLflow is imported: send no usage data

import joblib
import mlflow
import numpy as np
from sklearn.metrics import brier_score_loss, roc_auc_score

from retention.data import FEATURES, ROOT, TARGET, load, split
from retention.decision import Offer, choose, realised_profit
from retention.evaluate import bootstrap, found_in_top
from retention.models import calibrate, contributions, cv_auc, risk, simple_model, strong_model, top_reasons, tune
from retention.release import NAME, champion, client, use


def main(trials=25):
    train, valid, test = split(load())
    y_train, y_valid, y_test = (d[TARGET].to_numpy() for d in (train, valid, test))

    params = tune(train, y_train, trials)
    models = {"simple": simple_model(), "strong": strong_model(**params)}
    cv = {name: cv_auc(m, train, y_train) for name, m in models.items()}
    for m in models.values():
        m.fit(train[FEATURES], y_train)

    # The stronger model must earn its place: it wins only if its lead on the validation data is clearly above zero.
    p = {name: risk(m, valid) for name, m in models.items()}
    lead = bootstrap(lambda y, a, b: roc_auc_score(y, b) - roc_auc_score(y, a), y_valid, p["simple"], p["strong"])
    winner = "strong" if lead["low"] > 0 else "simple"
    model = calibrate(models[winner], valid, y_valid)

    # The test data is used here for the first time, and only once.
    p_test, bill = risk(model, test), test["MonthlyCharges"].to_numpy()
    offer, policies = Offer(), {}
    for name, chosen in {"Everybody": np.ones(len(test), bool), "Risk above 0.5": p_test > 0.5,
                         "Expected profit": choose(p_test, bill, offer)}.items():
        policies[name] = {"offers": int(chosen.sum()), "profit": round(realised_profit(chosen, y_test, bill, offer))}
    bins = np.array_split(np.argsort(p_test), 10)
    metrics = {
        "customers": {"train": len(train), "valid": len(valid), "test": len(test)},
        "cv_auc": {n: {"mean": round(s.mean(), 4), "std": round(s.std(), 4)} for n, s in cv.items()},
        "strong_minus_simple_on_validation": lead, "winner": winner, "strong_params": params,
        "valid_auc": round(roc_auc_score(y_valid, p[winner]), 4),
        "test_auc": bootstrap(roc_auc_score, y_test, p_test),
        "test_brier": round(brier_score_loss(y_test, p_test), 4),
        "test_found_in_top_20": bootstrap(found_in_top, y_test, p_test),
        "calibration": [{"predicted": round(float(p_test[b].mean()), 3), "actual": round(float(y_test[b].mean()), 3)} for b in bins],
        "policies": policies,
    }
    # The planner shows the test customers. The approval desk gets the list of customers who may receive an offer.
    shown = test.drop(columns=TARGET).assign(risk=p_test.round(4))
    why = contributions(model, test, train)
    shown["reasons"] = [";".join(top_reasons(row)) for _, row in why.iterrows()]
    listed = shown.loc[choose(p_test, bill, offer), ["customerID"]].rename(columns={"customerID": "customer_id"}).assign(credit=int(offer.credit))

    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        (folder / "churn_metrics.json").write_text(json.dumps(metrics, indent=2))
        joblib.dump({"model": model, "background": train[FEATURES].sample(500, random_state=1)}, folder / "churn_model.joblib", compress=3)
        shown.to_csv(folder / "customers.csv", index=False)
        listed.to_csv(folder / "retention_offer.csv", index=False)
        register(model, metrics, folder)
    print(json.dumps({k: v for k, v in metrics.items() if k != "calibration"}, indent=1))


def register(model, metrics, folder, root=ROOT):
    """Save every run in MLflow. A new model goes into use only if it is not worse on the validation data.

    The test data is not used for this choice. Otherwise it would slowly become training data.
    """
    c, current = client(root), champion(root)
    best = c.get_run(current.run_id).data.metrics["valid_auc"] if current else 0
    mlflow.set_experiment("churn")
    with mlflow.start_run():
        mlflow.log_params({"winner": metrics["winner"], **metrics["strong_params"]})
        mlflow.log_metrics({"valid_auc": metrics["valid_auc"], "test_auc": metrics["test_auc"]["value"], "test_brier": metrics["test_brier"]})
        mlflow.log_artifacts(str(folder), "release")
        version = mlflow.sklearn.log_model(model, name="model", serialization_format="cloudpickle",
                                           registered_model_name=NAME).registered_model_version
    if metrics["valid_auc"] >= best:
        use(version, root)
        print(f"Version {version} is now in use.")
    else:
        print(f"Version {version} was saved, but version {current.version} is better and stays in use.")
    return version


if __name__ == "__main__":
    main()
