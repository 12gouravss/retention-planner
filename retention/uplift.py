"""Whose behaviour does a campaign change? This needs a randomised test, not just past customers."""
import numpy as np
from lightgbm import LGBMClassifier

from retention.data import SEED


class TwoModels:
    """One model learns from customers with the email, one from customers without it.

    uplift = chance to visit with the email - chance to visit without it
    """

    def _new(self):
        # Small trees with many customers per leaf: effects are small, so the models must not chase noise.
        return LGBMClassifier(n_estimators=120, learning_rate=0.03, num_leaves=8, min_child_samples=200,
                              random_state=SEED, verbose=-1, n_jobs=2)

    def fit(self, x, treated, y):
        self.with_email = self._new().fit(x[treated == 1], y[treated == 1])
        self.without = self._new().fit(x[treated == 0], y[treated == 0])
        return self

    def without_email(self, x):
        return self.without.predict_proba(x)[:, 1]

    def uplift(self, x):
        return self.with_email.predict_proba(x)[:, 1] - self.without_email(x)


def effect(treated, y) -> float:
    """Average effect: visits with the email minus visits without it. Valid because of the random assignment."""
    return float(y[treated == 1].mean() - y[treated == 0].mean())


def effect_in_top(score, treated, y, share=0.3) -> float:
    """The effect among the customers that a score would choose."""
    top = np.argsort(-score, kind="stable")[:int(len(score) * share)]
    return effect(treated[top], y[top])


def rules(model, x) -> dict:
    """Three ways to choose who gets the email."""
    base = model.without_email(x)
    return {"Least likely to come back": -base, "Most likely to visit": base, "Uplift model": model.uplift(x)}
