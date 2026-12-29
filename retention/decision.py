"""From a risk to a decision: is an offer to this customer worth its cost?"""
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Offer:
    """Business assumptions, not measurements. Change them to fit the company."""
    credit: float = 40.0          # what one offer costs, in euros
    success_rate: float = 0.30    # share of leaving customers who stay because of the offer
    months: int = 12              # how long a kept customer stays
    margin: float = 0.40          # profit share of the monthly bill


def expected_profit(risk, monthly_bill, offer=Offer()):
    kept_value = np.asarray(monthly_bill) * offer.margin * offer.months
    return np.asarray(risk) * offer.success_rate * kept_value - offer.credit


def choose(risk, monthly_bill, offer=Offer(), budget=None) -> np.ndarray:
    """True for each customer who gets an offer: only expected gains, best first, within the budget."""
    profit = expected_profit(risk, monthly_bill, offer)
    order = np.argsort(-profit, kind="stable")
    order = order[profit[order] > 0]
    if budget is not None:
        order = order[:int(budget // offer.credit)]
    chosen = np.zeros(len(profit), dtype=bool)
    chosen[order] = True
    return chosen


def realised_profit(chosen, left, monthly_bill, offer=Offer()) -> float:
    """Profit on customers whose decision we know. The success rate is still an assumption."""
    return float(expected_profit(left, monthly_bill, offer)[np.asarray(chosen, bool)].sum())
