"""REST API: uvicorn api:app --port 8001, then open http://localhost:8001/docs"""
import json
import os
import secrets
import time
from functools import lru_cache

import joblib
import pandas as pd
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.security import APIKeyHeader
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel, ConfigDict, Field

from retention.agent import check, draft, make_facts
from retention.data import FEATURES, ROOT, add_features, clean, load, split
from retention.decision import Offer, choose, expected_profit
from retention.models import contributions, risk, top_reasons
from retention.monitor import Monitor

app = FastAPI(title="Retention planner", version="2.0")
key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def with_key(sent: str | None = Depends(key_header)):
    """With API_KEY set, for example in the cloud, every call except /health needs this key."""
    wanted = os.getenv("API_KEY")
    if wanted and not secrets.compare_digest((sent or "").encode(), wanted.encode()):
        raise HTTPException(401, "Missing or wrong X-API-Key")


KEY = [Depends(with_key)]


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


class Batch(BaseModel):
    customers: list[Customer] = Field(min_length=1, max_length=5000)
    budget: float | None = Field(None, ge=0)


class Draft(BaseModel):
    reasons: list[str] = Field(max_length=5)
    credit: float = Field(gt=0, le=1000)


class Message(Draft):
    message: str = Field(max_length=3000)


@lru_cache
def saved():
    return joblib.load(ROOT / "artifacts" / "churn_model.joblib")


@lru_cache
def version() -> int:
    return json.loads((ROOT / "artifacts" / "release.json").read_text())["model_version"]


@lru_cache
def monitor() -> Monitor:
    return Monitor(split(load())[0][FEATURES], version())


@app.middleware("http")
async def measure(request: Request, call_next):
    start, status = time.perf_counter(), 500
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        # Only known paths, otherwise anyone could create endless new names.
        route = request.scope.get("route")
        path = route.path if route else "other"
        monitor().requests.labels(path, status).inc()
        monitor().seconds.labels(path).observe(time.perf_counter() - start)


@app.get("/health")
def health():
    saved()
    return {"ok": True, "model_version": version()}


@app.get("/metrics", dependencies=KEY)
def metrics():
    """Numbers for Prometheus: requests, times, offers, drafts and drift."""
    return Response(generate_latest(monitor().registry), media_type=CONTENT_TYPE_LATEST)


@app.post("/offers", dependencies=KEY)
def offers(batch: Batch):
    """Risk, reasons and expected profit for each customer, and who gets an offer within the budget."""
    df = add_features(clean(pd.DataFrame([c.model_dump() for c in batch.customers])))
    model, offer = saved()["model"], Offer()
    p, bill = risk(model, df), df["MonthlyCharges"].to_numpy()
    why, profit = contributions(model, df, saved()["background"]), expected_profit(p, bill, offer)
    chosen = choose(p, bill, offer, batch.budget)
    monitor().saw(df, int(chosen.sum()))
    return [{"customerID": df["customerID"].iloc[i], "risk": round(float(p[i]), 4), "reasons": top_reasons(why.iloc[i]),
             "expected_profit": round(float(profit[i]), 2), "offer": bool(chosen[i])} for i in range(len(df))]


@app.post("/draft", dependencies=KEY)
def write(d: Draft):
    """Draft a message. It is only a draft: sending needs an approval in VierAugen."""
    result = draft(make_facts(d.reasons, d.credit))
    monitor().drafts.labels(result["written_by"]).inc()
    return result


@app.post("/check", dependencies=KEY)
def check_text(m: Message):
    """Check a message that a person has written or changed."""
    return {"problems": check(m.message, make_facts(m.reasons, m.credit))}
