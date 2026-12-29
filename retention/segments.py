"""Customer groups: who are they, and are the groups real?"""
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import adjusted_rand_score, silhouette_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from retention.data import SEED

# What a customer buys and for how long. Churn is left out on purpose: groups made with it would look good by definition.
MEASURES = ["tenure", "MonthlyCharges", "addon_count", "contract_months", "internet_speed"]
STABLE = 0.8        # chosen before the first run: two samples must give almost the same groups


def measures(df: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame({
        "tenure": df["tenure"], "MonthlyCharges": df["MonthlyCharges"], "addon_count": df["addon_count"],
        "contract_months": df["Contract"].map({"Month-to-month": 1, "One year": 12, "Two year": 24}),
        "internet_speed": df["InternetService"].map({"No": 0, "DSL": 1, "Fiber optic": 2})}, index=df.index).astype(float)


def grouping(k: int, seed=SEED):
    return make_pipeline(StandardScaler(), KMeans(k, n_init=10, random_state=seed))


def stability(x: pd.DataFrame, k: int, rounds=20) -> float:
    """Build the groups twice, each time from another half of the customers. Do both put everybody in the same groups?

    1 = always the same groups, 0 = no more agreement than by chance.
    """
    rng, scores = np.random.default_rng(SEED), []
    for i in range(rounds):
        order = rng.permutation(len(x))
        a, b = (grouping(k, i).fit(x.iloc[half]) for half in np.array_split(order, 2))
        scores.append(adjusted_rand_score(a.predict(x), b.predict(x)))
    return float(np.mean(scores))


def compare_sizes(x: pd.DataFrame, sizes=range(2, 9)) -> list[dict]:
    rows = []
    for k in sizes:
        labels = grouping(k).fit_predict(x)
        rows.append({"groups": k, "separation": round(float(silhouette_score(StandardScaler().fit_transform(x), labels)), 3),
                     "stability": round(stability(x, k), 3)})
    return rows


def best_size(rows: list[dict]) -> int:
    """The clearest separation among the sizes that come out the same on new samples."""
    steady = [r for r in rows if r["stability"] >= STABLE] or rows
    return max(steady, key=lambda r: r["separation"])["groups"]


def simple_groups(df: pd.DataFrame) -> pd.Series:
    """What a sales team could do without a model: contract type and internet service."""
    return df["Contract"] + " / " + df["InternetService"]


def rate_as_score(train_group, y_train, new_group) -> np.ndarray:
    """Give each new customer the churn rate that their group had in the training data."""
    rates = pd.Series(np.asarray(y_train)).groupby(np.asarray(train_group)).mean()
    return pd.Series(np.asarray(new_group)).map(rates).fillna(np.mean(y_train)).to_numpy()
