import numpy as np
import pandas as pd

from retention.data import load_campaign
from retention.uplift import TwoModels, effect, effect_in_top, rules


def test_campaign_groups_were_alike_before_the_email():
    x, t, _ = load_campaign()
    assert ((x[t == 1].mean() - x[t == 0].mean()) / x.std()).abs().max() < 0.03


def test_effect_on_a_small_example():
    assert effect(np.array([1, 1, 0, 0]), np.array([1, 1, 1, 0])) == 0.5


def test_uplift_finds_the_group_that_an_email_really_changes():
    """Made-up customers with a known answer: only customers with a=1 react. Customers with b=1 visit anyway."""
    rng = np.random.default_rng(0)
    x = pd.DataFrame({"a": rng.integers(0, 2, 20_000), "b": rng.integers(0, 2, 20_000)}).astype(float)
    t = rng.integers(0, 2, 20_000)
    y = (rng.random(20_000) < 0.1 + 0.4 * x["b"] + 0.2 * x["a"] * t).astype(int).to_numpy()
    model = TwoModels().fit(x[:10_000], t[:10_000], y[:10_000])
    held = slice(10_000, None)
    found = {name: effect_in_top(s, t[held], y[held], 0.4) for name, s in rules(model, x[held]).items()}
    assert found["Uplift model"] > 0.15
    assert found["Uplift model"] > found["Most likely to visit"] + 0.05
    assert x[held].loc[model.uplift(x[held]) > 0.1, "a"].mean() > 0.95
