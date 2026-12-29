"""Measures, with an honest range around each one."""
import numpy as np


def found_in_top(y_true, score, share=0.2) -> float:
    """If we contact only the riskiest share of customers, which part of all leaving customers do we reach?"""
    y, score = np.asarray(y_true), np.asarray(score)
    top = np.argsort(-score, kind="stable")[:int(len(score) * share)]
    return float(y[top].sum() / y.sum())


def bootstrap(measure, *arrays, n=1000, seed=42) -> dict:
    """Draw the customers again and again with replacement. The middle 95% of results is the interval.

    To compare two models, let `measure` return the difference: both are then judged on the same customers.
    """
    rng, arrays = np.random.default_rng(seed), [np.asarray(a) for a in arrays]
    size = len(arrays[0])
    values = [measure(*(a[i] for a in arrays)) for i in (rng.integers(0, size, size) for _ in range(n))]
    low, high = np.percentile(values, [2.5, 97.5])
    return {"value": round(float(measure(*arrays)), 4), "low": round(float(low), 4), "high": round(float(high), 4)}
