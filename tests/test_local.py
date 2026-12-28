import json
import sqlite3
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from hashlib import sha256

import pytest
from fastapi.testclient import TestClient

from finding_desk.domain.schema import MAX, Failure, parse
from finding_desk.services.local import Local

from .test_contract import FID, ORIGIN, ROOT, A, close, create_app, session


def one(at="2026-12-01T12:00:00Z", level="HIGH", index=0):
    item = json.loads(A)["findings"][index]
    return dict(schema_version=1, observed_at=at, findings=[dict(item, severity=level)])


def raw(item):
    return json.dumps(item).encode()


def patch(ver=1, status="IN_PROGRESS"):
    return raw(dict(status=status, expected_version=ver))


def load(desk, b=A):
    ticket = desk.upload(b)[1]
    return desk.process(ticket["id"])


@pytest.fixture
def d(tmp_path):
    return Local(tmp_path, lambda: "2026-12-10T00:00:00Z")


def test_concurrent_and_repeat(d):
    with ThreadPoolExecutor(8) as pool:
        ids = list(pool.map(lambda _: d.upload(A)[1]["id"], range(12)))
        assert len(set(ids)) == 1 and d.queue.qsize() == 1
        receipts = list(pool.map(d.process, ids))
        assert receipts == [receipts[0]] * 12
        assert d.overview()["rev"] == 1
        assert len(d.events(FID)["events"]) == 1

        def edit(_):
            try:
                return d.patch(FID, patch())["version"]
            except Failure as e:
                return str(e)

        assert sorted(pool.map(edit, [1, 2]), key=str) == [2, "VERSION_CONFLICT"]
    assert d.overview()["rev"] == 2


def test_atomic_failure(d):
    iid = d.upload(A)[1]["id"]
    with d.store.tx(True) as v:
        v.db.execute("""CREATE TRIGGER fail BEFORE INSERT ON records WHEN NEW.sk LIKE 'I#%'
                     BEGIN SELECT RAISE(ABORT,'test'); END""")
    with pytest.raises(sqlite3.IntegrityError):
        d.process(iid)
    assert d.overview() == dict(
        rev=0, summary=dict(total=0, active=0, urgent=0, resolved=0), items=[], trend=[]
    )
    assert d.receipt(iid)["state"] == "PENDING"
    with d.store.tx(True) as v:
        assert v.query("E#") == []
        v.db.execute("DROP TRIGGER fail")
    assert d.process(iid)["state"] == "COMPLETED"


def test_recovery_and_corrupt_file(d, tmp_path):
    iid = d.upload(A)[1]["id"]
    other = "0" * 64
    d.files.put(other, b"x")
    assert not d.files.put(other, A) and d.files.read(other) == b"x"
    with TestClient(create_app(root=tmp_path, clock=d.clock), base_url=ORIGIN) as client:
        client.app.state.backend.queue.join()
        assert d.receipt(iid)["state"] == "COMPLETED"
        assert d.receipt(other)["errors"][0]["code"] == "DIGEST_MISMATCH"
    d.files.path(iid).unlink()
    assert d.upload(A)[0] == 200 and not d.files.exists(iid)
    for bad in [raw(one(level="URGENT")), b"[]", b"a" * (MAX + 1)]:
        key = sha256(bad).hexdigest()
        d.files.put(key, bad)
        assert d.process(key)["state"] == "REJECTED"
    assert d.overview()["rev"] == 1


@pytest.mark.parametrize(
    "data",
    [
        b"{",
        b"null",
        b"[]",
        b"\xef\xbb\xbf" + A,
        b"\xff",
        b"NaN",
        b'{"a":0,"a":1}',
        A.replace(b'"severity":', b'"severity":0,"severity":'),
        raw(dict(one(), schema_version=True)),
        raw(dict(one(), schema_version=1.0)),
        raw(dict(one(), schema_version="1")),
        raw(dict(one(), surprise=2)),
        raw(dict(one(), findings=[None])),
        raw(dict(one(), findings=[])),
        raw(dict(one(), findings=one()["findings"] * 2)),
        raw(dict(one(), findings=one()["findings"] * 26)),
        raw(one("2026-12-11T00:00:00Z")),
        raw(one("2026-11-31T00:00:00Z")),
        raw(one("2026-01-01T02:03:04.000Z")),
        raw(one("2026-12-01T24:00:00Z")),
        raw(one("2026-12-01T12:00:00+00:00")),
        raw(one(level="high")),
        A.replace(b"app-01", b"app-07"),
        A.replace(b"SIM-01", b"SIM-09"),
        A.replace(b'"asset_id"', b'"owner":"xxx","asset_id"'),
        A + b" " * MAX,
        b"[" * 3000 + b"]" * 3000,
    ],
)
def test_invalid(d, data):
    with pytest.raises(Failure) as exc:
        d.upload(data)
    assert exc.value.status in (400, 413, 422)
    assert not list(d.files.pending_candidates())


def test_bounds_and_priorities(d):
    assert parse(A.ljust(MAX), d.clock())
    load(d)
    for body, code in [
        (patch(1, "RESOLVED"), "INVALID_TRANSITION"),
        (patch(1, "OPEN"), "INVALID_TRANSITION"),
        (patch(2, "OPEN"), "VERSION_CONFLICT"),
        (patch(True), "INVALID_FIELD"),
        (patch(1, "BAD"), "INVALID_FIELD"),
    ]:
        with pytest.raises(Failure, match=code):
            d.patch(FID, body)
    assert d.overview()["rev"] == 1
    d.patch(FID, patch())
    d.patch(FID, patch(2, "RESOLVED"))
    for stamp in ["2026-12-01T09:00:00Z", "2026-12-03T09:00:00Z", d.clock()]:
        assert load(d, raw(one(stamp)))["counts"]["ignored"] == 1
    assert d.overview()["rev"] == 3


def test_atomic_conflict_and_max_rows(d):
    things = [
        dict(asset_id=f"app-{i:02d}", rule_id=f"SIM-{j:02d}", severity="LOW")
        for i in range(1, 7)
        for j in range(1, 9)
    ]
    load(d, raw(dict(one(), findings=things[:25])))
    r = load(
        d,
        raw(dict(one(), findings=things[25:26] + [dict(x, severity="HIGH") for x in things[:10]])),
    )
    assert len(r["errors"]) == 5 and r["errors"][0]["row"] == 2 and r["counts"] is None
    assert len(d.overview()["items"]) == 25
    load(d, raw(dict(one(), findings=things[25:])))
    assert len(d.overview()["items"]) == 48


def test_history_trend_notifications(d):
    load(d, A)
    assert load(d, A + b" ")["counts"]["ignored"] == 4
    d.patch(FID, patch())
    for i in range(44):
        stamp = (datetime(2026, 12, 2, tzinfo=UTC) + timedelta(minutes=i)).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        )
        level = ["MEDIUM", "HIGH", "CRITICAL", "CRITICAL", "HIGH"][i % 5]
        r = load(d, raw(one(stamp, level)))
        assert r["alert"]["count"] == int(i % 5 in (1, 2))
    assert d.events(FID)["events"][0]["after"]["status"] == "IN_PROGRESS"
    assert [t["rev"] for t in d.overview()["trend"]] == list(range(17, 47))
    versions = []
    before = None
    while True:
        page = d.events(FID, before)
        versions.extend(e["version"] for e in page["events"])
        before = page["next_before"]
        if not before:
            break
    assert versions == list(range(46, 0, -1))


def test_http_protection(tmp_path):
    c = session(create_app(root=tmp_path, clock=lambda: "2026-12-10T00:00:00Z"))
    try:
        url = ROOT + "/imports"
        for headers in [
            {"Host": "localhost:8765"},
            {"Origin": "http://other"},
            {"X-CSRF-Token": "wrong"},
        ]:
            assert c.post(url, content=A, headers=headers).status_code == 403
        assert c.get("/", headers={"Host": "other"}).status_code == 403
        assert c.post(url, content=A, headers={"content-type": "text/plain"}).status_code == 415
        assert c.post(url, content=b"x" * (MAX + 1)).status_code == 413
        assert c.post(url, content=b'{"x":1,"x":2}').status_code == 400
        assert c.get(url + "/x").status_code == 400
        assert c.get(ROOT + "/findings/" + FID + "/events?before=0").status_code == 400
        assert c.patch(ROOT + "/findings/" + FID, content=patch()).status_code == 404
        assert c.options(url).headers.get("access-control-allow-origin") is None
        assert c.get("/docs").status_code == 404
        token = c.headers["X-CSRF-Token"]
    finally:
        close(c)
    with TestClient(create_app(root=tmp_path), base_url=ORIGIN) as c:
        assert token not in c.get("/").text
        assert c.post(url, content=A).status_code == 403


def test_no_sdk_or_network(tmp_path):
    code = """import sys
def check(name,args):
    if name in ('socket.connect','socket.getaddrinfo'): raise AssertionError
sys.addaudithook(check)
from finding_desk.web.server import create_app
desk=create_app().state.backend
desk.overview()
assert not {'boto3','botocore'} & set(sys.modules)
"""
    import os

    subprocess.run(
        [sys.executable, "-c", code],
        cwd=tmp_path,
        env={**os.environ, "FD_DATA_DIR": str(tmp_path)},
        check=True,
    )
