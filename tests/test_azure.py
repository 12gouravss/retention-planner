"""The upload script with a stand-in for the Azure command line, and the key of the API."""
import os
import re
import subprocess

import pytest
from fastapi.testclient import TestClient

from api import app
from retention.data import ROOT

AZ = """#!/bin/sh
echo "$@" >> "$LOG"
case "$*" in
  "policy assignment list"*) printf "$ALLOWED" ;;
  "rest --method get"*environmentMode*) cat "$LOG.mode" ;;
  "rest --method get"*) echo Succeeded ;;
  "rest --method patch"*) printf WorkloadProfiles > "$LOG.mode" ;;
  "account show"*) echo "Azure for Students" ;;
  "deployment group create"*) [ -e "$LOG.busy" ] || { touch "$LOG.busy"; echo ManagedEnvironmentOperationInProgress >&2; exit 1; } ;;
  "deployment group show"*url*) echo "https://api.example" ;;
  "containerapp secret show"*) printf "$OLD_KEY" ;;
esac
"""


@pytest.mark.parametrize("old_key", ["", "the-key-that-is-already-in-use"])
@pytest.mark.parametrize("allowed, region", [("uaenorth\\nfrancecentral\\nitalynorth\\n", "francecentral"),
                                             ("uaenorth\\nmalaysiawest\\n", "uaenorth"), ("", "germanywestcentral")])
def test_the_script_uses_a_region_the_account_allows(tmp_path, allowed, region, old_key):
    for name, text in (("az", AZ), ("curl", '#!/bin/sh\necho \'{"ok":true}\'\n')):
        (tmp_path / name).write_text(text)
        (tmp_path / name).chmod(0o755)
    env = {**os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}", "LOG": str(tmp_path / "log"), "ALLOWED": allowed, "OLD_KEY": old_key, "PAUSE": "0"}
    (tmp_path / "log.mode").write_text("Express")
    out = subprocess.run(["bash", str(ROOT / "azure/deploy.sh")], env=env, capture_output=True, text=True, check=True).stdout
    log = (tmp_path / "log").read_text()
    assert log.index("rest --method patch") < log.index("deployment group create") and "delete" not in log
    assert log.count("deployment group create") == 2       # Azure was busy the first time
    key = re.search(r"apiKey=(\S+)", log)[1]
    assert f"--location {region}" in log and "https://api.example/docs" in out
    assert (key == old_key if old_key else len(key) == 48) and key not in out      # an update keeps the key, and nobody sees it


def test_everything_the_job_needs_from_azure_is_there():
    template = (ROOT / "azure/main.bicep").read_text()
    assert all(f"'{x}'" in template for x in ("STORAGE_URL", "BUDGET", "score_files.py", "incoming", "results"))
    assert "allowSharedKeyAccess: false" in template and "allowBlobPublicAccess: false" in template


def test_with_a_key_only_health_is_open(monkeypatch):
    monkeypatch.setenv("API_KEY", "k" * 30)
    client, body = TestClient(app), {"reasons": [], "credit": 10, "message": "Hello"}
    assert client.get("/health").status_code == 200
    assert client.post("/check", json=body).status_code == client.get("/metrics").status_code == 401
    assert client.post("/check", json=body, headers={"X-API-Key": "wrong é".encode()}).status_code == 401
    assert client.post("/check", json=body, headers={"X-API-Key": "k" * 30}).status_code == 200
