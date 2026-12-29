"""How often does daily checking find an effect that isn't there? And how early can a real test stop safely?"""
import json

import numpy as np

from retention.data import ROOT, SEED, load_campaign
from retention.safe_test import first_stop, one_look_width, running_effect, safe_width

REPEATS, STEP = 2000, 500


def stops(treated, y, share):
    mean, spread, n = running_effect(treated, y, share)
    looks = np.arange(STEP - 1, len(y), STEP)
    normal, safe = one_look_width(spread, n), safe_width(spread, n)
    return first_stop(mean, normal, looks), first_stop(mean, normal, looks[-1:]), first_stop(mean, safe, looks)


def false_alarms(rng):
    """Split customers who all got no email into two groups by chance. Every effect found here is a false alarm."""
    _, t, y = load_campaign()
    y, found = y[t == 0], np.zeros(3)
    for _ in range(REPEATS):
        s = stops(rng.integers(0, 2, len(y)), rng.permutation(y), 0.5)
        found += [stop is not None for stop in s]
    return {"customers": len(y), "looks": len(y) // STEP, "repeats": REPEATS,
            **dict(zip(("check_often", "check_once", "safe"), (found / REPEATS).round(4).tolist()))}


def early_stop(arm, rng, repeats=500):
    """Replay a real campaign in random order and note when the safe interval first excludes zero."""
    _, t, y = load_campaign(arm)
    at = []
    for _ in range(repeats):
        order = rng.permutation(len(y))
        at.append(stops(t[order], y[order], t.mean())[2] or len(y))
    mean, spread, n = running_effect(t[order], y[order], t.mean())
    width, looks = safe_width(spread, n), np.arange(STEP - 1, len(y), STEP)
    return {"customers": len(y), "median_stop": int(np.median(at)), "slowest_10_percent": int(np.quantile(at, 0.9)),
            "example": [{"customers": int(k + 1), "effect": round(mean[k] * 100, 2), "low": round((mean[k] - width[k]) * 100, 2),
                         "high": round((mean[k] + width[k]) * 100, 2)} for k in looks]}


if __name__ == "__main__":
    rng = np.random.default_rng(SEED)
    result = {"false_alarms": false_alarms(rng), "campaigns": {a: early_stop(a, rng) for a in ("Womens E-Mail", "Mens E-Mail")}}
    (ROOT / "artifacts" / "safe_test_metrics.json").write_text(json.dumps(result, indent=2))
    print(result["false_alarms"], {a: {k: v for k, v in r.items() if k != "example"} for a, r in result["campaigns"].items()})
