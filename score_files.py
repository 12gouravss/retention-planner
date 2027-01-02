"""The daily job: score every new customer file in the cloud storage.    python score_files.py

A company puts a file into `incoming`, for example 2027-01-02.csv. The job writes two files into `results`:
2027-01-02/offers.csv and 2027-01-02/summary.json. The summary comes last, so it also means "this file is done".
A file with a mistake is rejected as a whole, and the summary says which rows and columns are wrong.

Locally, with the storage emulator Azurite: set AZURE_STORAGE_CONNECTION_STRING.
"""
import io
import json
import os
import sys
import time
from pathlib import PurePosixPath

import pandas as pd
from pydantic import TypeAdapter, ValidationError

from retention.data import clean
from retention.drift import compare
from retention.monitor import ENOUGH
from retention.scoring import Customer, reference, score, version

MAX_BYTES, MAX_ROWS = 20_000_000, 50_000


def containers():
    """In Azure the job signs in with its own identity, so there is no password to keep or to lose."""
    from azure.storage.blob import BlobServiceClient

    local = os.getenv("AZURE_STORAGE_CONNECTION_STRING")
    if local:
        service = BlobServiceClient.from_connection_string(local)
    else:
        from azure.identity import DefaultAzureCredential

        service = BlobServiceClient(os.environ["STORAGE_URL"], credential=DefaultAzureCredential())
    return service.get_container_client("incoming"), service.get_container_client("results")


def read(content: bytes) -> tuple[list[Customer], list[str]]:
    """The customers of a file, or what is wrong with it. Messages name rows and columns, never the values."""
    try:
        raw = pd.read_csv(io.BytesIO(content), dtype={"customerID": str}, nrows=MAX_ROWS + 1)
    except (ValueError, UnicodeDecodeError):       # pandas raises kinds of ValueError for broken files
        return [], ["This is not a readable CSV file"]
    missing = [c for c in Customer.model_fields if c not in raw]
    if missing:
        return [], [f"Missing column: {c}" for c in missing]
    if not 0 < len(raw) <= MAX_ROWS:
        return [], [f"The file needs 1 to {MAX_ROWS} customers"]
    typed = pd.to_numeric(raw["TotalCharges"], errors="coerce")
    unreadable = typed.isna() & raw["TotalCharges"].notna() & (raw["TotalCharges"].astype(str).str.strip() != "")
    problems = [f"Row {i + 2}: TotalCharges is not a number" for i in raw.index[unreadable]]
    problems += [f"Row {i + 2}: this customerID appears twice" for i in raw.index[raw["customerID"].duplicated()]]
    try:
        customers = TypeAdapter(list[Customer]).validate_python(clean(raw.drop(columns="Churn", errors="ignore")).to_dict("records"))
    except ValidationError as e:
        problems += [f"Row {x['loc'][0] + 2}: {x['loc'][-1]}: {x['msg']}" for x in e.errors(include_input=False, include_url=False)]
    return ([], problems) if problems else (customers, [])


def process(content: bytes, budget: float | None) -> tuple[str | None, dict]:
    """The offers as CSV text and the summary."""
    customers, problems = read(content)
    if problems:
        return None, {"status": "rejected", "problems": len(problems), "first_problems": problems[:20]}
    df, out = score(customers, budget)
    chosen = out["offer"]
    summary = {"status": "done", "model_version": version(), "customers": len(out), "offers": int(chosen.sum()), "budget": budget,
               "average_risk": round(float(out["risk"].mean()), 4),
               "expected_profit": round(float(out.loc[chosen, "expected_profit"].sum()), 2)}
    if len(out) >= ENOUGH:      # in a small file, large differences are normal
        drift = compare(reference(), df)
        summary["drift_alarm"] = drift.loc[drift["status"] == "alarm", "feature"].tolist()
    out = out.sort_values(["offer", "expected_profit"], ascending=False)
    return out.assign(reasons=out["reasons"].str.join(", ")).to_csv(index=False), summary


def finished(results, name: str) -> dict:
    blob = results.get_blob_client(name)
    return json.loads(blob.download_blob().readall()) if blob.exists() else {}


def run(incoming, results, budget: float | None) -> int:
    """0 = everything is fine, 1 = at least one new file was rejected. Azure then shows the run as failed."""
    rejected = scored = 0
    for item in incoming.list_blobs():
        if not item.name.endswith(".csv"):
            continue
        folder, start = str(PurePosixPath(item.name).with_suffix("")), time.perf_counter()
        if finished(results, f"{folder}/summary.json").get("file_version") == item.etag:
            continue                                # the same file again: nobody gets a second offer
        if item.size > MAX_BYTES:
            offers, summary = None, {"status": "rejected", "problems": 1, "first_problems": ["The file is too large"]}
        else:
            offers, summary = process(incoming.download_blob(item.name, etag=item.etag, match_condition=_same()).readall(), budget)
        if offers is None:
            rejected += 1
            old = results.get_blob_client(f"{folder}/offers.csv")
            if old.exists():                        # a corrected file that is wrong again must not keep old offers
                old.delete_blob()
        else:
            scored += 1
            results.upload_blob(f"{folder}/offers.csv", offers.encode(), overwrite=True)
        summary |= {"file": item.name, "file_version": item.etag, "seconds": round(time.perf_counter() - start, 1)}
        results.upload_blob(f"{folder}/summary.json", json.dumps(summary, indent=1).encode(), overwrite=True)
        log(**{k: v for k, v in summary.items() if k != "file_version"})
    log(status="finished", scored=scored, rejected=rejected)
    return int(rejected > 0)


def _same():
    from azure.core import MatchConditions

    return MatchConditions.IfNotModified


def log(**values):
    """One line of JSON per event, so Azure can search it. It never contains customer numbers."""
    print(json.dumps(values), flush=True)


if __name__ == "__main__":
    limit = os.getenv("BUDGET")
    sys.exit(run(*containers(), float(limit) if limit else None))
