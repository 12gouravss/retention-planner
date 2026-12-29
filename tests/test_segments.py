import json

import numpy as np
import pandas as pd

from retention.data import ROOT, load, split
from retention.segments import MEASURES, best_size, grouping, measures, rate_as_score, stability


def blobs(centres, n=60):
    rng = np.random.default_rng(0)
    return pd.DataFrame(np.vstack([rng.normal(c, 0.3, (n, 2)) for c in centres]))


def test_real_groups_come_back_and_made_up_ones_do_not():
    real = blobs([(0, 0), (8, 0), (0, 8)])
    assert stability(real, 3, rounds=5) > 0.99
    assert stability(blobs([(0, 0)], 180), 5, rounds=5) < 0.8


def test_an_unsteady_size_is_not_chosen():
    rows = [{"groups": 3, "separation": 0.4, "stability": 0.9}, {"groups": 5, "separation": 0.6, "stability": 0.5}]
    assert best_size(rows) == 3


def test_groups_never_see_who_left():
    df = load()
    assert "churned" not in MEASURES
    assert not measures(df).isna().any().any()
    pd.testing.assert_frame_equal(measures(df), measures(df.drop(columns="churned")))


def test_a_new_group_gets_the_average_rate():
    assert list(rate_as_score(["a", "a", "b"], [1, 0, 0], ["a", "b", "new"])) == [0.5, 0.0, 1 / 3]


def test_saved_groups_match_the_data():
    saved = json.loads((ROOT / "artifacts" / "segment_metrics.json").read_text())
    train, _, test = split(load())
    labels = grouping(len(saved["groups"])).fit(measures(train)).predict(measures(test))
    assert sorted(np.bincount(labels)) == sorted(g["customers"] for g in saved["groups"])
    assert best_size(saved["sizes"]) == len(saved["groups"])
