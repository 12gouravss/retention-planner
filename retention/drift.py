"""Has the customer base changed since training? If so, the model may no longer fit."""
import numpy as np
import pandas as pd

from retention.data import CATEGORICAL, NUMERIC

WATCH, ALARM = 0.10, 0.25     # common rules of thumb, not laws


def psi(expected: np.ndarray, actual: np.ndarray) -> float:
    """Population Stability Index between two sets of shares. 0 means no change."""
    e, a = np.clip(expected, 1e-4, None), np.clip(actual, 1e-4, None)
    return float(((a - e) * np.log(a / e)).sum())


def shares(column: pd.Series, edges=None, categories=None) -> np.ndarray:
    if edges is not None:
        return np.histogram(column, bins=edges)[0] / len(column)
    known = column.where(column.isin(categories), "other")
    return known.value_counts(normalize=True).reindex([*categories, "other"], fill_value=0).to_numpy()


def compare(reference: pd.DataFrame, new: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for name in NUMERIC:
        edges = np.unique(np.quantile(reference[name], np.linspace(0, 1, 11)))
        edges[0], edges[-1] = -np.inf, np.inf
        rows.append((name, psi(shares(reference[name], edges=edges), shares(new[name], edges=edges))))
    for name in CATEGORICAL:
        known = sorted(reference[name].unique())
        rows.append((name, psi(shares(reference[name], categories=known), shares(new[name], categories=known))))
    out = pd.DataFrame(rows, columns=["feature", "psi"]).sort_values("psi", ascending=False, ignore_index=True)
    out["status"] = np.select([out["psi"] >= ALARM, out["psi"] >= WATCH], ["alarm", "watch"], "ok")
    return out
