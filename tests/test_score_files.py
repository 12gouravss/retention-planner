"""The daily job with a stand-in for the cloud storage that keeps files in memory."""
import io
import json
from types import SimpleNamespace

import pandas as pd
import pytest

from retention.data import load_raw
from score_files import run


class Box:
    def __init__(self):
        self.files, self.count = {}, 0

    def upload_blob(self, name, content, overwrite=False):
        assert overwrite or name not in self.files
        self.count += 1
        self.files[name] = (content, f"v{self.count}")

    def list_blobs(self):
        return [SimpleNamespace(name=n, etag=e, size=len(c)) for n, (c, e) in self.files.items()]

    def download_blob(self, name, **_):
        return SimpleNamespace(readall=lambda: self.files[name][0])

    def get_blob_client(self, name):
        return SimpleNamespace(exists=lambda: name in self.files, download_blob=lambda: self.download_blob(name),
                               delete_blob=lambda: self.files.pop(name))

    def json(self, name):
        return json.loads(self.files[name][0])


@pytest.fixture
def boxes():
    return Box(), Box()


def csv(df):
    return df.to_csv(index=False).encode()


def test_a_file_is_scored_within_the_budget_and_only_once(boxes, capsys):
    incoming, results = boxes
    incoming.upload_blob("shop/monday.csv", csv(load_raw().head(600)))
    assert run(incoming, results, budget=400) == 0
    offers = pd.read_csv(io.BytesIO(results.files["shop/monday/offers.csv"][0]))
    summary = results.json("shop/monday/summary.json")
    assert len(offers) == 600 and offers["offer"].sum() == summary["offers"] == 10 and offers["offer"].head(10).all()
    assert summary["drift_alarm"] == [] and "gender" not in offers
    written = results.count
    assert run(incoming, results, budget=400) == 0 and results.count == written
    assert offers["customerID"][0] not in capsys.readouterr().out


@pytest.mark.parametrize("damage, message", [
    (lambda d: d.drop(columns="tenure"), "Missing column: tenure"),
    (lambda d: d.assign(tenure=-1), "Row 2: tenure"),
    (lambda d: d.assign(TotalCharges="SECRET"), "Row 2: TotalCharges is not a number"),
    (lambda d: d.assign(typo=1), "Row 2: typo"),
    (lambda d: pd.concat([d, d.head(1)]), "Row 7: this customerID appears twice"),
    (lambda d: d.head(0), "The file needs 1 to"),
])
def test_a_wrong_file_is_rejected_with_a_reason_but_without_values(boxes, damage, message):
    incoming, results = boxes
    incoming.upload_blob("bad.csv", csv(damage(load_raw().head(5))))
    incoming.upload_blob("good.csv", csv(load_raw().head(5)))
    assert run(incoming, results, None) == 1                       # the run is marked as failed ...
    bad = results.json("bad/summary.json")
    assert bad["status"] == "rejected" and bad["first_problems"][0].startswith(message) and "SECRET" not in str(bad)
    assert "bad/offers.csv" not in results.files and results.json("good/summary.json")["status"] == "done"   # ... the rest is done
    assert run(incoming, results, None) == 0                       # and nobody gets the same alarm every day


def test_a_corrected_file_replaces_the_old_result(boxes):
    incoming, results = boxes
    for df, status in ((load_raw().head(5), "done"), (load_raw().head(5).drop(columns="tenure"), "rejected"), (load_raw().head(8), "done")):
        incoming.upload_blob("day.csv", csv(df), overwrite=True)
        run(incoming, results, None)
        assert results.json("day/summary.json")["status"] == status
        assert ("day/offers.csv" in results.files) == (status == "done")


def test_an_unreadable_file_does_not_stop_the_others(boxes):
    incoming, results = boxes
    incoming.upload_blob("a.csv", b"\xff\xfe\x00\x01")
    incoming.upload_blob("b.csv", b"")
    incoming.upload_blob("c.csv", csv(load_raw().head(5)))
    assert run(incoming, results, None) == 1 and results.json("c/summary.json")["customers"] == 5


def test_changed_prices_raise_the_drift_alarm(boxes):
    incoming, results = boxes
    incoming.upload_blob("day.csv", csv(load_raw().head(600).assign(MonthlyCharges=300.0)))
    run(incoming, results, None)
    assert "MonthlyCharges" in results.json("day/summary.json")["drift_alarm"]
