"""The upload script with a stand-in for the Azure command line, and the key of the API."""
import os
import subprocess

import pytest
from fastapi.testclient import TestClient

from api import app
from retention.data import ROOT

AZ = """#!/bin/sh
echo "$@" >> "$LOG"
case "$*" in
  "policy assignment list"*) printf "$ALLOWED" ;;
  "account show"*) echo "Azure for Students" ;;
  "deployment group create"*) echo "https://api.example" ;;
esac
"""


@pytest.mark.parametrize("allowed, region", [("uaenorth\\nfrancecentral\\nitalynorth\\n", "francecentral"),
                                             ("uaenorth\\nmalaysiawest\\n", "uaenorth"), ("", "germanywestcentral")])
def test_the_script_uses_a_region_the_account_allows(tmp_path, allowed, region):
    for name, text in (("az", AZ), ("curl", '#!/bin/sh\necho \'{"ok":true}\'\n')):
        (tmp_path / name).write_text(text)
        (tmp_path / name).chmod(0o755)
    env = {**os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}", "LOG": str(tmp_path / "log"), "ALLOWED": allowed}
    out = subprocess.run(["bash", str(ROOT / "azure/deploy.sh")], env=env, capture_output=True, text=True, check=True).stdout
    assert f"--location {region}" in (tmp_path / "log").read_text() and "https://api.example/docs" in out


def test_with_a_key_only_health_is_open(monkeypatch):
    monkeypatch.setenv("API_KEY", "k" * 30)
    client, body = TestClient(app), {"reasons": [], "credit": 10, "message": "Hello"}
    assert client.get("/health").status_code == 200
    assert client.post("/check", json=body).status_code == client.get("/metrics").status_code == 401
    assert client.post("/check", json=body, headers={"X-API-Key": "wrong é".encode()}).status_code == 401
    assert client.post("/check", json=body, headers={"X-API-Key": "k" * 30}).status_code == 200
