import json

import duckdb
import joblib
import numpy as np
import pandas as pd
import pytest

from retention.data import FEATURES, ROOT, TARGET, add_features, clean, load, load_raw, split
from retention.decision import Offer, choose, expected_profit, realised_profit
from retention.drift import compare
from retention.evaluate import bootstrap, found_in_top
from retention.models import contributions, risk


@pytest.fixture(scope="module")
def df():
    return load()


@pytest.fixture(scope="module")
def saved():
    return joblib.load(ROOT / "artifacts" / "churn_model.joblib")


def test_clean_keeps_every_customer_and_leaves_the_input_alone():
    raw = load_raw()
    before = raw.copy()
    out = clean(raw)
    pd.testing.assert_frame_equal(raw, before)
    assert len(out) == 7043 and out["TotalCharges"].isna().sum() == 0 and out[TARGET].sum() == 1869


def test_no_personal_trait_and_no_answer_in_the_features():
    assert not {"gender", "SeniorCitizen", "Partner", "Dependents", "customerID", TARGET, "Churn"} & set(FEATURES)


def test_splits_share_no_customer_and_have_the_same_churn_rate(df):
    parts = split(df)
    assert sum(len(p) for p in parts) == len(set().union(*(p["customerID"] for p in parts))) == len(df)
    for p in parts:
        assert p[TARGET].mean() == pytest.approx(df[TARGET].mean(), abs=0.002)


def test_sql_ranks_within_each_contract(df):
    customers = df  # noqa: F841 - DuckDB reads this variable as a table
    out = duckdb.sql((ROOT / "sql" / "risk_by_group.sql").read_text()).df()
    assert len(out) == 12 and out["customers"].sum() == len(df)
    for _, group in out.groupby("Contract"):
        assert group["risk_rank"].iloc[0] == 1 and group["churn_rate"].is_monotonic_decreasing


def test_saved_model_gives_the_published_result(df, saved):
    from sklearn.metrics import roc_auc_score
    test = split(df)[2]
    published = json.loads((ROOT / "artifacts" / "churn_metrics.json").read_text())
    p = risk(saved["model"], test)
    assert roc_auc_score(test[TARGET], p) == pytest.approx(published["test_auc"]["value"], abs=1e-3)
    assert p.mean() == pytest.approx(test[TARGET].mean(), abs=0.03)


def test_contributions_add_up_to_the_score(df, saved):
    test = split(df)[2].head(100)
    raw = saved["model"].calibrated_classifiers_[0].estimator.estimator.predict_proba(test[FEATURES])[:, 1]
    rest = np.log(raw / (1 - raw)) - contributions(saved["model"], test, saved["background"]).sum(axis=1)
    assert np.ptp(rest) < 1e-6


def test_found_in_top():
    assert found_in_top([1, 1, 1, 1, 0, 0, 0, 0, 0, 0], [.9, .8, .1, .2, .3, .4, .5, .6, .7, .05]) == 0.5


def test_bootstrap_range_contains_the_value():
    b = bootstrap(np.mean, np.random.default_rng(0).normal(size=500))
    assert b["low"] < b["value"] < b["high"]


def test_choose_skips_losses_and_respects_the_budget():
    p, bill = np.array([.9, .5, .01, .8]), np.array([100, 100, 100, 20])
    assert choose(p, bill).tolist() == [True, True, False, False]
    assert choose(p, bill, budget=79).tolist() == [True, False, False, False]
    assert choose(p, bill, budget=0).sum() == 0
    assert expected_profit([1.0], [100], Offer())[0] == pytest.approx(0.3 * 100 * 0.4 * 12 - 40)
    assert realised_profit([False] * 4, [1, 0, 1, 0], bill) == 0


def test_drift_is_quiet_for_similar_customers_and_loud_after_a_price_rise(df):
    train, _, test = split(df)
    assert (compare(train, test)["status"] == "ok").all()
    raw = load_raw().loc[test.index]
    raw["MonthlyCharges"] *= 1.25
    report = compare(train, add_features(clean(raw))).set_index("feature")
    assert report.loc["MonthlyCharges", "status"] == "alarm" and report.loc["Contract", "status"] == "ok"
