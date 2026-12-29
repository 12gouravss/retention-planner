"""Look at a running test as often as you like, without fooling yourself.

A normal 95% interval is only valid if you look once, at a size fixed in advance. Whoever looks every day and stops at the
first "significant" result will often celebrate pure chance. The interval here is wider, and it holds for all looks together.
Method: asymptotic confidence sequence, Waudby-Smith et al., https://arxiv.org/abs/2103.06476
"""
import numpy as np


def running_effect(treated, y, share=0.5):
    """Estimated effect and spread after each customer. share: planned share of customers who get the offer."""
    treated, y, n = np.asarray(treated), np.asarray(y, float), np.arange(1, len(y) + 1)
    seen_before = np.concatenate([[0.0], np.cumsum(y)[:-1]]) / np.maximum(n - 1, 1)     # average of earlier customers
    # Each customer gives a small, noisy estimate of the effect. The average of them is right.
    one = (y - seen_before) * np.where(treated == 1, 1 / share, -1 / (1 - share))
    mean = np.cumsum(one) / n
    spread = np.sqrt(np.maximum(np.cumsum(one ** 2) / n - mean ** 2, 1e-12))
    return mean, spread, n


def one_look_width(spread, n):
    return 1.96 * spread / np.sqrt(n)


def safe_width(spread, n, alpha=0.05, planned=5000):
    """Half the width of the safe interval. It is narrowest around the planned number of customers."""
    a = -2 * np.log(alpha)
    rho2 = (a + np.log(a + 1)) / planned
    return spread * np.sqrt(2 * (n * rho2 + 1) / (n ** 2 * rho2) * np.log(np.sqrt(n * rho2 + 1) / alpha))


def first_stop(mean, width, looks):
    """The first look at which the interval excludes zero, or None."""
    hit = np.abs(mean[looks]) > width[looks]
    return int(looks[np.argmax(hit)]) + 1 if hit.any() else None


def verdict(treated, y, share=0.5, planned=5000, minimum=500) -> dict:
    """y = 1 is the good outcome, for example "customer stayed". Rows must be in the order in which customers came."""
    mean, spread, n = running_effect(treated, y, share)
    effect, width = float(mean[-1]), float(safe_width(spread, n, planned=planned)[-1])
    if len(n) < minimum:
        answer = "keep going"
    elif effect - width > 0:
        answer = "stop: it works"
    elif effect + width < 0:
        answer = "stop: it does harm"
    else:
        answer = "keep going"
    return {"customers": len(n), "effect": round(effect, 4), "low": round(effect - width, 4), "high": round(effect + width, 4),
            "answer": answer}
