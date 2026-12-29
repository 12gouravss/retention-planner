"""Part 4: does it pay to choose customers by uplift instead of by risk? Measured on a real randomised campaign."""
import json

import numpy as np
from sklearn.model_selection import StratifiedKFold, train_test_split

from retention.data import ROOT, SEED, load_campaign
from retention.evaluate import bootstrap
from retention.uplift import TwoModels, effect, effect_in_top, rules

RISK, LIKELY, UPLIFT = "Least likely to come back", "Most likely to visit", "Uplift model"


def one_split(x, t, y, seed):
    fit, held = train_test_split(np.arange(len(y)), test_size=0.4, stratify=2 * t + y, random_state=seed)
    model = TwoModels().fit(x.iloc[fit], t[fit], y[fit])
    return rules(model, x.iloc[held]), t[held], y[held]


def cross_fitted(x, t, y):
    """Score every customer with models that never saw them, so all customers can be used for the test.

    A score is replaced by its rank within the fold, because models from different folds are not on the same scale.
    """
    scores = {name: np.zeros(len(y)) for name in (RISK, LIKELY, UPLIFT)}
    for fit, held in StratifiedKFold(5, shuffle=True, random_state=SEED).split(x, 2 * t + y):
        for name, s in rules(TwoModels().fit(x.iloc[fit], t[fit], y[fit]), x.iloc[held]).items():
            scores[name][held] = np.argsort(np.argsort(s, kind="stable")) / len(held)
    return scores, t, y


def study(arm):
    x, t, y = load_campaign(arm)
    single, ts, ys = one_split(x, t, y, SEED)
    single_gain = bootstrap(lambda a, b, t_, y_: effect_in_top(a, t_, y_) - effect_in_top(b, t_, y_),
                            single[UPLIFT], single[RISK], ts, ys, n=500)
    scores, th, yh = cross_fitted(x, t, y)
    difference = lambda other: bootstrap(
        lambda a, b, t_, y_: effect_in_top(a, t_, y_) - effect_in_top(b, t_, y_), scores[UPLIFT], scores[other], th, yh, n=500)
    repeats = []
    for seed in range(20):
        s, t_, y_ = one_split(x, t, y, seed)
        repeats.append([effect_in_top(s[r], t_, y_) for r in (RISK, LIKELY, UPLIFT)])
    repeats = np.array(repeats)
    shares = [round(k, 1) for k in np.arange(0.1, 1.01, 0.1)]
    return {
        "customers": len(y), "got_email": int(t.sum()), "average_effect": bootstrap(effect, t, y, n=500),
        # If the assignment was random, both groups looked the same before the campaign.
        "largest_group_difference_in_std": round(float(((x[t == 1].mean() - x[t == 0].mean()) / x.std()).abs().max()), 4),
        "top_30": {name: bootstrap(effect_in_top, s, th, yh, n=500) for name, s in scores.items()},
        "uplift_minus_risk": difference(RISK), "uplift_minus_likely": difference(LIKELY),
        "uplift_minus_risk_single_split": single_gain,
        "mean_of_20_splits_top_30": dict(zip((RISK, LIKELY, UPLIFT), repeats.mean(0).round(4).tolist())),
        "uplift_beats_risk_in_splits": int((repeats[:, 2] > repeats[:, 0]).sum()),
        "uplift_beats_likely_in_splits": int((repeats[:, 2] > repeats[:, 1]).sum()),
        "curve": {name: [round(effect_in_top(s, th, yh, k) * k * 100, 3) for k in shares] for name, s in scores.items()},
        "curve_shares": shares,
    }


if __name__ == "__main__":
    result = {arm: study(arm) for arm in ("Womens E-Mail", "Mens E-Mail")}
    (ROOT / "artifacts" / "uplift_metrics.json").write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=1))
