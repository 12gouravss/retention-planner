"""One way to score customers, used by the REST API and by the daily job."""
import json
from functools import lru_cache

import joblib
import pandas as pd
from pydantic import BaseModel, ConfigDict, Field

from retention.data import FEATURES, ROOT, add_features, clean, load, split
from retention.decision import Offer, choose, expected_profit
from retention.models import contributions, risk, top_reasons


class Customer(BaseModel):
    model_config = ConfigDict(extra="forbid")      # a misspelled field is an error, not a silent gap
    customerID: str = Field(max_length=50)
    tenure: int = Field(ge=0, le=1000)
    MonthlyCharges: float = Field(ge=0, le=10_000)
    TotalCharges: float = Field(ge=0)
    PhoneService: str
    MultipleLines: str
    InternetService: str
    OnlineSecurity: str
    OnlineBackup: str
    DeviceProtection: str
    TechSupport: str
    StreamingTV: str
    StreamingMovies: str
    Contract: str
    PaperlessBilling: str
    PaymentMethod: str


@lru_cache
def saved():
    return joblib.load(ROOT / "artifacts" / "churn_model.joblib")


@lru_cache
def version() -> int:
    return json.loads((ROOT / "artifacts" / "release.json").read_text())["model_version"]


@lru_cache
def reference() -> pd.DataFrame:
    """The training customers. New customers are compared with them."""
    return split(load())[0][FEATURES]


def score(customers: list[Customer], budget: float | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Returns the prepared customers, and for each one the risk, the reasons, the expected profit and the offer."""
    df = add_features(clean(pd.DataFrame([c.model_dump() for c in customers])))
    model, offer = saved()["model"], Offer()
    p, bill = risk(model, df), df["MonthlyCharges"].to_numpy()
    why = contributions(model, df, saved()["background"])
    return df, pd.DataFrame({"customerID": df["customerID"], "risk": p.round(4),
                             "reasons": [top_reasons(why.iloc[i]) for i in range(len(df))],
                             "expected_profit": expected_profit(p, bill, offer).round(2),
                             "offer": choose(p, bill, offer, budget)})
