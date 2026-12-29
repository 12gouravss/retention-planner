import pytest
from fastapi.testclient import TestClient

from api import Customer, app
from retention.data import load_raw

client = TestClient(app)


@pytest.fixture
def customers():
    raw = load_raw().head(30)
    raw["TotalCharges"] = raw["TotalCharges"].astype(float)
    return raw[list(Customer.model_fields)].to_dict("records")


def test_offers_stay_within_the_budget(customers):
    out = client.post("/offers", json={"customers": customers, "budget": 80}).json()
    assert len(out) == 30 and sum(o["offer"] for o in out) <= 2
    assert all(0 <= o["risk"] <= 1 for o in out)
    assert all(o["expected_profit"] > 0 for o in out if o["offer"])


def test_unknown_or_missing_fields_are_refused(customers):
    assert client.post("/offers", json={"customers": [{**customers[0], "gender": "Female"}]}).status_code == 422
    del customers[0]["tenure"]
    assert client.post("/offers", json={"customers": customers[:1]}).status_code == 422


def test_draft_and_check():
    text = client.post("/draft", json={"reasons": ["Contract"], "credit": 40}).json()["message"]
    assert client.post("/check", json={"reasons": [], "credit": 40, "message": text}).json() == {"problems": []}
    assert client.post("/check", json={"reasons": [], "credit": 40, "message": "Act now!"}).json()["problems"]


def test_health_names_the_model_version():
    out = client.get("/health").json()
    assert out["ok"] and out["model_version"] >= 1


def value(name):
    line = next(line for line in client.get("/metrics").text.splitlines() if line.startswith(name + " "))
    return float(line.split()[-1])


def test_monitoring_counts_and_notices_drift_without_customer_numbers(customers):
    before = value("planner_customers_scored_total")
    changed = [{**customers[0], "customerID": "SECRET-1", "MonthlyCharges": 500}] * 600
    client.post("/offers", json={"customers": changed})
    client.get("/does-not-exist-123")
    assert value("planner_customers_scored_total") == before + 600
    assert value("planner_drift_psi") > 0.25
    text = client.get("/metrics").text
    assert "SECRET-1" not in text and "does-not-exist" not in text and 'path="/offers",status="200"' in text
