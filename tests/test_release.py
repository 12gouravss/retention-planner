import json

import joblib
from sklearn.dummy import DummyClassifier

import train_churn
from retention.release import champion, history, use


def test_worse_model_stays_out_and_going_back_restores_all_files(tmp_path):
    root = tmp_path / "project"
    root.mkdir()

    def train(auc):
        folder = tmp_path / f"run{auc}"
        folder.mkdir()
        model = DummyClassifier().fit([[0], [1]], [0, 1])
        joblib.dump(model, folder / "churn_model.joblib")
        for name in ("churn_metrics.json", "customers.csv", "retention_offer.csv"):
            (folder / name).write_text(str(auc))
        train_churn.register(model, {"winner": "simple", "strong_params": {}, "valid_auc": auc, "test_auc": {"value": auc}, "test_brier": 0.1},
                             folder, root)

    in_use = lambda: (json.loads((root / "artifacts/release.json").read_text())["model_version"], (root / "artifacts/customers.csv").read_text())
    train(0.80)
    train(0.70)
    assert in_use() == (1, "0.8")          # the worse model is saved, but not used
    train(0.90)
    assert in_use() == (3, "0.9")
    use(1, root)
    assert in_use() == (1, "0.8") and (root / "approval/records/retention_offer.csv").read_text() == "0.8"
    assert int(champion(root).version) == 1 and [r["in_use"] for r in history(root)] == [True, False, False]
