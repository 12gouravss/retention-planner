import numpy as np
import pandas as pd

from retention.messages import MENS, NONE, WOMENS, predict_visits, value_per_customer


def test_a_strategy_nobody_tried_gets_its_true_value():
    """Made-up customers with a known answer. The estimate must also hold if the predictions are useless."""
    rng = np.random.default_rng(1)
    likes_womens = rng.integers(0, 2, 30_000)
    x = pd.DataFrame({"likes_womens": likes_womens, "noise": rng.random(30_000)}).astype(float)
    truth = np.column_stack([np.full(30_000, 0.10), np.where(likes_womens, 0.12, 0.30), np.where(likes_womens, 0.35, 0.10)])
    group = rng.integers(0, 3, 30_000)
    y = (rng.random(30_000) < truth[np.arange(30_000), group]).astype(int)
    strategy = np.where(likes_womens, WOMENS, MENS)
    correct = truth[np.arange(30_000), strategy].mean()
    good = predict_visits(x, group, y)
    for chance in (good, np.full((30_000, 3), 0.5)):
        assert abs(value_per_customer(strategy, group, y, chance).mean() - correct) < 0.02
    assert (np.where(good[:, WOMENS] > good[:, MENS], WOMENS, MENS) == strategy).mean() > 0.95


def test_one_message_for_everybody_is_close_to_the_plain_average():
    rng = np.random.default_rng(2)
    group, y = rng.integers(0, 3, 9000), rng.integers(0, 2, 9000)
    value = value_per_customer(np.full(9000, NONE), group, y, np.full((9000, 3), 0.5)).mean()
    assert abs(value - y[group == NONE].mean()) < 1e-9
