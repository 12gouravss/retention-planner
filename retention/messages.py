"""Which message for which customer? Compare whole strategies on a campaign that is already over.

Nobody got every message, so we can't just look up what a new strategy would have brought. The doubly robust estimate solves
this. It starts with a model's prediction for the chosen message. If the customer really got that message, it corrects
the prediction with what happened. In a randomised test the result is right on average, even if the model is wrong.
"""
import numpy as np
from lightgbm import LGBMClassifier
from sklearn.model_selection import StratifiedKFold

from retention.data import SEED

NONE, MENS, WOMENS = 0, 1, 2


def predict_visits(x, group, y) -> np.ndarray:
    """Chance to visit under each message. Each customer is scored by models that never saw them."""
    chance = np.zeros((len(y), 3))
    for fit, held in StratifiedKFold(5, shuffle=True, random_state=SEED).split(x, 2 * group + y):
        for g in (NONE, MENS, WOMENS):
            rows = fit[group[fit] == g]
            model = LGBMClassifier(n_estimators=120, learning_rate=0.03, num_leaves=8, min_child_samples=200,
                                   random_state=SEED, verbose=-1, n_jobs=2).fit(x.iloc[rows], y[rows])
            chance[held, g] = model.predict_proba(x.iloc[held])[:, 1]
    return chance


def value_per_customer(choice, group, y, chance) -> np.ndarray:
    """Doubly robust value of a strategy. The average is the expected share of visitors."""
    share = np.bincount(group, minlength=3) / len(group)      # how often each message was given, about one third
    predicted = chance[np.arange(len(y)), choice]
    got_it = group == choice
    return predicted + got_it * (y - predicted) / share[choice]


def with_interval(values) -> dict:
    """Mean and 95% interval, as visits per 100 customers."""
    mean, error = values.mean() * 100, 1.96 * values.std(ddof=1) / np.sqrt(len(values)) * 100
    return {"value": round(mean, 2), "low": round(mean - error, 2), "high": round(mean + error, 2)}


def strategies(x, chance, worth_it=0.04) -> dict:
    """worth_it: only write if the model expects at least this many extra visits per customer."""
    everyone = np.ones(len(x), dtype=int)
    best = np.where(chance[:, WOMENS] > chance[:, MENS], WOMENS, MENS)
    gain = chance[np.arange(len(x)), best] - chance[:, NONE]
    return {
        "Nobody gets an email": everyone * NONE,
        "Women's email to everybody": everyone * WOMENS,
        "Men's email to everybody": everyone * MENS,
        # A rule that any shop could write down without a model.
        "Women's email only to buyers of women's products": np.where((x["womens"] == 1) & (x["mens"] == 0), WOMENS, MENS),
        "Model picks the email": best,
        "Model picks the email or none": np.where(gain >= worth_it, best, NONE),
    }
