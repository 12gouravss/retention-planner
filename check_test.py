"""Is my own offer test done? Look as often as you like, the answer stays reliable.

    python check_test.py results.csv     # columns got_offer (1 or 0) and left (1 or 0), in the order in which customers came
    python check_test.py --example       # made-up customers: 45% leave, an offer keeps 30% of them

Chance must decide who gets the offer, half of the customers each. The result replaces the 30% guess in the planner.
"""
import sys

import numpy as np
import pandas as pd

from retention.data import SEED
from retention.safe_test import verdict


def example(customers=4000):
    rng = np.random.default_rng(SEED)
    offer = rng.integers(0, 2, customers)
    return pd.DataFrame({"got_offer": offer, "left": (rng.random(customers) < np.where(offer == 1, 0.45 * 0.70, 0.45)).astype(int)})


def main(argument):
    df = example() if argument == "--example" else pd.read_csv(argument)
    if not df[["got_offer", "left"]].isin([0, 1]).all().all() or df["got_offer"].nunique() < 2:
        sys.exit("Both columns may only contain 0 and 1, and both groups need customers.")
    v = verdict(df["got_offer"].to_numpy(), 1 - df["left"].to_numpy())
    leaving = df.loc[df["got_offer"] == 0, "left"].mean()
    print(f"After {v['customers']:,} customers: {v['effect'] * 100:.1f} more customers stay per 100 offers "
          f"(safe interval {v['low'] * 100:.1f} to {v['high'] * 100:.1f}).\nAnswer: {v['answer']}")
    if leaving > 0 and v["low"] > 0:
        print(f"Success rate for the planner: about {v['effect'] / leaving:.0%} (roughly {v['low'] / leaving:.0%} to "
              f"{min(v['high'] / leaving, 1):.0%}).")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
