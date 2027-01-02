"""REST API: uvicorn api:app --port 8001, then open http://localhost:8001/docs"""
import os
import secrets
import time
from functools import lru_cache

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.security import APIKeyHeader
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel, Field

from retention.agent import check, draft, make_facts
from retention.monitor import Monitor
from retention.scoring import Customer, reference, saved, score, version

app = FastAPI(title="Retention planner", version="2.0")
key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def with_key(sent: str | None = Depends(key_header)):
    """With API_KEY set, for example in the cloud, every call except /health needs this key."""
    wanted = os.getenv("API_KEY")
    if wanted and not secrets.compare_digest((sent or "").encode(), wanted.encode()):
        raise HTTPException(401, "Missing or wrong X-API-Key")


KEY = [Depends(with_key)]


class Batch(BaseModel):
    customers: list[Customer] = Field(min_length=1, max_length=5000)
    budget: float | None = Field(None, ge=0)


class Draft(BaseModel):
    reasons: list[str] = Field(max_length=5)
    credit: float = Field(gt=0, le=1000)


class Message(Draft):
    message: str = Field(max_length=3000)


@lru_cache
def monitor() -> Monitor:
    return Monitor(reference(), version())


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
    df, out = score(batch.customers, batch.budget)
    monitor().saw(df, int(out["offer"].sum()))
    return out.to_dict("records")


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
