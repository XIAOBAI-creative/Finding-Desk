"""Keep the distribution, loopback contract and documented routes in sync."""

import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from finding_desk.domain.schema import digest
from finding_desk.services.desk import ROOT, ROUTES
from finding_desk.services.local import Local

from .test_contract import FIX, A

ROOT_DIR = Path(__file__).resolve().parents[1]


def test_route_parity_and_default_sandbox():
    spec = json.loads((ROOT_DIR / "docs/openapi.json").read_text("utf8"))
    expected = {f"{m} {ROOT}{p}" for m, p in ROUTES}
    assert {
        m.upper() + " " + p for p, methods in spec["paths"].items() for m in methods
    } == expected
    infra = ROOT_DIR / "infra"
    routes = re.findall(
        r'"((?:GET|POST|PATCH) /api/v1/[^"]+)"', (infra / "variables.tf").read_text()
    )
    assert set(routes) == expected and len(routes) == 5
    assert re.search(r'authorization_type\s*=\s*"AWS_IAM"', (infra / "api.tf").read_text())
    assert re.search(r"force_destroy\s*=\s*false", (infra / "storage.tf").read_text())
    assert re.search(
        r'enable_notifications"\s*{[^}]+default\s*=\s*false', (infra / "variables.tf").read_text()
    )


def test_local_replay_command(tmp_path):
    root = tmp_path / "isolated"
    local = Local(root)
    sample = A.replace(b"2026-12-01", b"2020-12-01")
    local.files.put(digest(sample), sample)
    cmd = [sys.executable, "-m", "finding_desk.cli", "replay", "--id"]
    env = {**os.environ, "FD_DATA_DIR": str(root)}
    for _ in range(2):
        subprocess.run(cmd + [digest(sample)], env=env, cwd=tmp_path, check=True)
    assert local.overview()["rev"] == 1
    assert subprocess.run(cmd + ["../A.json"], env=env, cwd=tmp_path).returncode != 0


def test_two_phase_cli(tmp_path):
    shutil.copytree(FIX, tmp_path / "tests" / "fixtures")
    out = tmp_path / "demo"
    cmd = [sys.executable, "-m", "finding_desk.cli", "demo", "--phase"]

    def call(phase):
        return subprocess.run(cmd + [phase], cwd=tmp_path).returncode

    def stamp(name):
        return datetime.fromisoformat(
            json.loads((out / (name + ".json")).read_bytes())["observed_at"]
        )

    assert call("start") == 0 and not (out / "B.json").exists()
    assert (stamp("A") - stamp("old")).total_seconds() == 3600
    orig = (out / "A.json").read_bytes()
    assert call("start") != 0 and (out / "A.json").read_bytes() == orig
    assert call("followup") == 0
    assert stamp("B") == stamp("tie") == stamp("bad") > stamp("A")
