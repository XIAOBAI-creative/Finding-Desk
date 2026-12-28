import json
import re
import time
from hashlib import sha256
from pathlib import Path

from fastapi.testclient import TestClient

from finding_desk.services.desk import ROOT
from finding_desk.web.server import ORIGIN, create_app

HERE = Path(__file__).parent
EXPECTED = json.loads((HERE / "expected.json").read_text("utf8"))
FIX = HERE / "fixtures"
FID = "app-01.SIM-01"
A = (FIX / "A.json").read_bytes()


def subset(obj, expected):
    for key, val in expected.items():
        if isinstance(val, dict):
            subset(obj[key], val)
        else:
            assert obj[key] == val


def session(app):
    client = TestClient(app, base_url=ORIGIN).__enter__()
    token = re.search('name="csrf-token" content="([^"]+)"', client.get("/").text)[1]
    client.headers.update(
        {"Origin": ORIGIN, "X-CSRF-Token": token, "Content-Type": "application/json"}
    )
    return client


def close(client):
    client.__exit__(None, None, None)


def contract(factory, pump=lambda: None, samples=None, expected=EXPECTED):
    now = [None]

    def connect():
        return session(factory(lambda: now[0]))

    client = connect()
    try:
        for step in expected["steps"]:
            now[0] = step["utc"]
            action = step["action"]
            if action.startswith("RESTART"):
                close(client)
                client = connect()
            if action.startswith("POST"):
                name = action.split()[1]
                raw = (FIX / name).read_bytes() if samples is None else samples[name]
                iid = sha256(raw).hexdigest()
                assert iid == expected["fixture_sha256"][name]
                r = client.post(ROOT + "/imports", content=raw)
                assert r.status_code == step["http"], r.text
                receipt = r.json()
                if r.status_code == 202:
                    assert receipt == dict(id=iid, state="PENDING")
                    pump()
                    for _ in range(200):
                        poll = client.get(ROOT + "/imports/" + iid)
                        assert poll.status_code == 200
                        receipt = poll.json()
                        if receipt["state"] != "PENDING":
                            break
                        time.sleep(0.01)
                if step.get("has_receipt") is False:
                    assert client.get(ROOT + "/imports/" + iid).status_code == 404
                    assert receipt["error"]["field"] == step["field"]
                    assert receipt["error"]["row"] == step["row"]
                else:
                    subset(receipt, step["receipt_subset"])
                    if "receipt_error_code" in step:
                        assert receipt["errors"][0]["code"] == step["receipt_error_code"]
                        assert receipt["errors"][0]["row"] == step["row"]
            elif action.startswith("PATCH"):
                r = client.patch(ROOT + "/findings/" + FID, json=step["body"])
            else:
                r = client.get(ROOT + "/dashboard")
            assert r.status_code == step["http"]
            if "error_code" in step:
                assert r.json()["error"]["code"] == step["error_code"]
            board = client.get(ROOT + "/dashboard").json()
            assert board["rev"] == len(board["trend"]) == step["rev"]
            assert board["summary"] == step["summary"]
            if "version" in step:
                assert board["items"][0]["version"] == step["version"]
            print(step["test"], r.status_code, board["rev"], *board["summary"].values())
        assert board == expected["final_dashboard"]
        assert (
            len(
                [i for i in board["items"] if i["owner"] == "team-blue" and i["severity"] == "HIGH"]
            )
            == 2
        )
        for fid, kinds in expected["final_event_kinds_newest_first"].items():
            ev = client.get(ROOT + f"/findings/{fid}/events").json()
            assert [e["kind"] for e in ev["events"]] == kinds
            assert ev["next_before"] is None
            assert ev["events"][-1]["before"] is None
            assert all(set(e["after"]) == {"status", "severity"} for e in ev["events"])
    finally:
        close(client)


def test_reference_flow(tmp_path):
    contract(lambda clock: create_app(root=tmp_path, clock=clock))
