import joblib
import pandas as pd
from sklearn.metrics import roc_auc_score

from retention.data import FEATURES, ROOT, TARGET, load, load_all_messages, load_raw, split
from retention.models import risk


def test_churn_file_is_complete_and_consistent():
    raw = load_raw()
    assert raw["customerID"].is_unique and not raw.isna().any().any()
    assert set(raw.loc[raw["TotalCharges"].str.strip() == "", "tenure"]) == {0}
    assert ((raw["TechSupport"] == "No internet service") == (raw["InternetService"] == "No")).all()
    assert ((raw["MultipleLines"] == "No phone service") == (raw["PhoneService"] == "No")).all()


def test_identical_customers_in_training_do_not_explain_the_result():
    train, valid, test = split(load())
    known = set(map(tuple, pd.concat([train, valid])[FEATURES].to_numpy()))
    new = test[[tuple(row) not in known for row in test[FEATURES].to_numpy()]]
    model = joblib.load(ROOT / "artifacts" / "churn_model.joblib")["model"]
    assert len(test) - len(new) < 0.03 * len(test)
    assert abs(roc_auc_score(new[TARGET], risk(model, new)) - roc_auc_score(test[TARGET], risk(model, test))) < 0.005


def test_all_three_campaign_groups_were_alike_before_the_email():
    x, group, _ = load_all_messages()
    averages = x.groupby(group).mean()
    assert ((averages.max() - averages.min()) / x.std()).max() < 0.03
