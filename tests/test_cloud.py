"""Offline P1 contract tests. No remote endpoints, credentials or subscriptions."""

import base64
import hashlib
import json
import socket
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

moto = pytest.importorskip("moto", reason="Optional P1 tests use requirements-mock.lock")
import boto3
from botocore.credentials import Credentials
from botocore.exceptions import ClientError

from finding_desk.adapters.dynamodb import Dynamo
from finding_desk.adapters.s3 import S3
from finding_desk.domain.schema import Failure, digest, utc
from finding_desk.handlers import api_lambda, import_lambda
from finding_desk.services.desk import ROOT, Desk, handle, visible
from finding_desk.services.notifications import Notifier
from finding_desk.web import proxy

from .test_contract import EXPECTED, FID, FIX, A, contract, create_app
from .test_local import load, one, patch, raw

BUCKET = "finding-desk-dev-offline1"
REGION = "us-west-2"
BASE = "https://abcdefghij.execute-api.us-west-2.amazonaws.com/dev"


@pytest.fixture
def cloud(monkeypatch):
    for name in list(__import__("os").environ):
        if name.startswith("AWS_"):
            monkeypatch.delenv(name)
    monkeypatch.setenv("AWS_EC2_METADATA_DISABLED", "true")
    monkeypatch.setenv("AWS_CONFIG_FILE", __import__("os").devnull)
    monkeypatch.setenv("AWS_SHARED_CREDENTIALS_FILE", __import__("os").devnull)

    def offline(*a, **kw):
        raise AssertionError("Network disabled")

    monkeypatch.setattr(socket, "create_connection", offline)
    monkeypatch.setattr(socket, "getaddrinfo", offline)
    with moto.mock_aws():
        s = boto3.client("s3", region_name=REGION)
        s.create_bucket(Bucket=BUCKET, CreateBucketConfiguration={"LocationConstraint": REGION})
        db = boto3.client("dynamodb", region_name=REGION)
        db.create_table(
            TableName="demo",
            KeySchema=[
                {"AttributeName": "pk", "KeyType": "HASH"},
                {"AttributeName": "sk", "KeyType": "RANGE"},
            ],
            AttributeDefinitions=[{"AttributeName": x, "AttributeType": "S"} for x in ["pk", "sk"]],
            BillingMode="PAY_PER_REQUEST",
        )
        d = Desk(Dynamo(db, "demo"), S3(s, BUCKET), clock=lambda: "2026-12-10T00:00:00Z")
        monkeypatch.setattr(import_lambda, "service", lambda importer: d)
        monkeypatch.setattr(api_lambda, "service", lambda importer: d)
        yield d


def record(iid, size=len(A), bucket=BUCKET):
    return {
        "eventSource": "aws:s3",
        "eventName": "ObjectCreated:Put",
        "s3": {
            "bucket": {"name": bucket},
            "object": {"key": "incoming%2F" + iid + ".json", "size": size},
        },
    }


def error(code, status):
    return ClientError(
        {"Error": {"Code": code}, "ResponseMetadata": {"HTTPStatusCode": status}}, "OfflineTest"
    )


def configure(monkeypatch):
    monkeypatch.setenv("AWS_PROFILE", "example")
    monkeypatch.setenv("AWS_REGION", REGION)
    monkeypatch.setenv("FD_API_URL", BASE)
    fake = Mock()
    fake.get_credentials.return_value = Credentials("dummy", "dummy", "temporary")
    monkeypatch.setattr(proxy, "session", lambda p, r: fake)
    return fake


def dynamic():
    # Shift every supplied time by the same whole-second delta and update actual file digests.
    start = datetime.now(UTC).replace(microsecond=0) - timedelta(hours=4)
    delta = start - datetime.fromisoformat("2026-12-01T09:00:00Z")
    fixture_bytes = {}
    ref = json.dumps(EXPECTED)
    times = set(step["utc"] for step in EXPECTED["steps"])
    for name, iid in EXPECTED["fixture_sha256"].items():
        buf = (FIX / name).read_bytes()
        stamp = json.loads(buf)["observed_at"]
        times.add(stamp)
        new = (datetime.fromisoformat(stamp) + delta).strftime("%Y-%m-%dT%H:%M:%SZ")
        buf = buf.replace(stamp.encode(), new.encode())
        fixture_bytes[name] = buf
        ref = ref.replace(iid, hashlib.sha256(buf).hexdigest())
    # Use a single substitution pass to avoid collisions if the dates overlap.
    import re

    ref = re.sub(
        r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ",
        lambda m: (datetime.fromisoformat(m[0]) + delta).strftime("%Y-%m-%dT%H:%M:%SZ"),
        ref,
    )
    return fixture_bytes, json.loads(ref)


@pytest.mark.parametrize("shift", [False, True])
def test_signed_v2_contract(cloud, monkeypatch, shift):
    configure(monkeypatch)
    pending = []
    signed = []

    class Bridge:
        def __init__(self, host, timeout):
            assert host == BASE.split("/")[2]

        def request(self, method, url, body, headers):
            assert headers["Authorization"].startswith("AWS4-HMAC-SHA256 ")
            assert headers["X-Amz-Security-Token"] == "temporary"
            signed.append(method)
            path, _, query = url.partition("?")
            event = {
                "version": "2.0",
                "requestContext": {
                    "stage": "dev",
                    "authorizer": {"iam": {"userId": "demo"}},
                    "http": {"method": method},
                },
                "rawPath": path,
                "rawQueryString": query,
                "headers": {"content-type": "application/json"},
                "body": base64.b64encode(body).decode(),
                "isBase64Encoded": True,
            }
            self.reply = api_lambda.handler(event, None)
            if method == "POST" and self.reply["statusCode"] == 202:
                pending.append(record(digest(body), len(body)))

        def getresponse(self):
            return SimpleNamespace(
                status=self.reply["statusCode"], read=lambda n: self.reply["body"].encode()
            )

        def close(self):
            pass

    monkeypatch.setattr(proxy.http.client, "HTTPSConnection", Bridge)

    def factory(clock):
        cloud.clock = clock
        return create_app(mode="aws")

    def pump():
        r = pending.pop(0)
        assert import_lambda.handler({"Records": [r, r]}, None) == {"processed": 2}

    contract(factory, pump, *(dynamic() if shift else ()))
    assert len(signed) > 20 and not pending


def test_notification_claim(cloud):
    iid = digest(A)
    sns = Mock()
    sns.publish.return_value = {"MessageId": "mock"}
    cloud.notifier = Notifier(cloud.store, sns, "offline", cloud.clock)
    assert load(cloud)["alert"]["state"] == "SENT"
    assert cloud.process(iid, maintenance=True)["alert"]["state"] == "SENT"
    assert not cloud.store.mark(iid, "READY", "SENDING", utc())
    sns.publish.assert_called_once()
    msg = json.loads(sns.publish.call_args.kwargs["Message"])
    assert msg == {
        "import_id": iid,
        "counts": {"CRITICAL": 1, "HIGH": 1},
        "ids": [FID, "app-02.SIM-03"],
    }


@pytest.mark.parametrize(
    "exception,expected",
    [
        (TimeoutError(), "UNKNOWN"),
        (error("AuthorizationError", 403), "FAILED"),
        (error("InternalError", 500), "UNKNOWN"),
    ],
)
def test_notification_failure(cloud, exception, expected):
    sns = Mock()
    sns.publish.side_effect = exception
    cloud.notifier = Notifier(cloud.store, sns, "offline", cloud.clock)
    assert load(cloud)["alert"]["state"] == expected
    cloud.process(digest(A), maintenance=True)
    assert sns.publish.call_count == 1
    assert cloud.overview()["summary"]["total"] == 4


def test_ready_replay_and_stale(cloud):
    iid = digest(A)
    cloud.notifier = Mock()  # simulate a crash before claim
    assert load(cloud)["alert"]["state"] == "READY"
    sns = Mock()
    sns.publish.return_value = {"MessageId": "ok"}
    cloud.notifier = Notifier(cloud.store, sns, "offline", cloud.clock)
    cloud.process(iid)
    sns.publish.assert_not_called()
    assert import_lambda.handler({"action": "replay", "id": iid}, None)["alert"] == "SENT"
    r = {"alert": {"state": "SENDING"}, "finished_at": "2026-12-01T01:00:00Z"}
    assert visible(r, "2026-12-01T01:05:00Z")["alert"]["state"] == "SENDING"
    assert visible(r, "2026-12-01T01:05:01Z")["alert"]["state"] == "UNKNOWN"


def test_s3_and_multi_event(cloud, monkeypatch):
    iid = digest(A)
    assert cloud.files.put(iid, A)
    assert not cloud.files.put(iid, A)
    assert cloud.receipt(iid)["state"] == "PENDING"
    wrong = "a" * 64
    cloud.files.put(wrong, A)
    assert import_lambda.handler({"Event": "s3:TestEvent"}, None) == {"processed": 0}
    assert import_lambda.handler(
        {"Records": [record(iid, bucket="other"), record(iid), record(wrong)]}, None
    ) == {"processed": 2}
    assert cloud.receipt(wrong)["errors"][0]["code"] == "DIGEST_MISMATCH"
    assert cloud.overview()["rev"] == 1
    with pytest.raises(RuntimeError, match="IMPORT_RETRY"):
        import_lambda.handler({"Records": [record("f" * 64), record(iid)]}, None)
    fake = Mock(
        side_effect=[error("ConditionalRequestConflict", 409), error("PreconditionFailed", 412)]
    )
    monkeypatch.setattr(cloud.files.client, "put_object", fake)
    assert not cloud.files.put(iid, A) and fake.call_count == 2
    assert fake.call_args.kwargs["IfNoneMatch"] == "*"
    fake.side_effect = error("Conflict", 409)
    with pytest.raises(Failure):
        cloud.files.put(iid, A)
    assert fake.call_count == 5


def test_revision_retry_and_no_partial_commit(cloud, monkeypatch):
    load(cloud)
    db = cloud.store.db
    original = db.transact_write_items
    calls = []

    def competing(**kw):
        if not calls:
            calls.append(True)
            cloud.patch(FID, patch())
        return original(**kw)

    monkeypatch.setattr(db, "transact_write_items", competing)
    with pytest.raises(Failure, match="VERSION_CONFLICT"):
        cloud.patch(FID, patch())
    assert cloud.overview()["rev"] == 2
    fail = Mock(side_effect=error("TransactionCanceledException", 400))
    monkeypatch.setattr(db, "transact_write_items", fail)
    with pytest.raises(Failure, match="UNAVAILABLE"):
        load(cloud, raw(one()))
    assert fail.call_count == 3 and cloud.overview()["rev"] == 2
    monkeypatch.setattr(cloud.store, "rev", Mock(side_effect=range(6)))
    with pytest.raises(Failure, match="UNAVAILABLE"):
        cloud.overview()


def test_query_pages_and_full_batch(cloud, monkeypatch):
    rows = [
        dict(asset_id=f"app-{i:02d}", rule_id=f"SIM-{j:02d}", severity="LOW")
        for i in range(1, 7)
        for j in range(1, 9)
    ]
    client = cloud.store.db
    transact = Mock(wraps=client.transact_write_items)
    monkeypatch.setattr(client, "transact_write_items", transact)
    load(cloud, raw(dict(one(), findings=rows[:25])))
    assert len(transact.call_args.kwargs["TransactItems"]) == 53
    query = client.query

    def cap(**kw):
        assert kw["ConsistentRead"]
        kw["Limit"] = min(4, kw.get("Limit", 4))
        return query(**kw)

    monkeypatch.setattr(client, "query", cap)
    assert len(cloud.overview()["items"]) == 25
    assert cloud.events(FID, 1)["events"] == []


def test_expired_forbidden_and_redirect(monkeypatch):
    fake = configure(monkeypatch)
    p = proxy.Proxy()
    fake.get_credentials.side_effect = RuntimeError("expired")
    status, body = handle(p, "GET", ROOT + "/dashboard")
    assert status == 503 and body["error"]["code"] == "AWS_CREDENTIALS"
    fake.get_credentials.side_effect = None
    conn = Mock()
    monkeypatch.setattr(proxy.http.client, "HTTPSConnection", lambda *args, **kw: conn)
    for code in [403, 429, 302]:
        conn.getresponse.return_value = SimpleNamespace(
            status=code, read=lambda n: b'{"message":"private"}'
        )
        status, body = handle(p, "GET", ROOT + "/dashboard")
        assert status == (502 if code == 302 else code) and "private" not in str(body)
    assert (
        api_lambda.handler({"version": "2.0", "requestContext": {"stage": "dev"}}, None)[
            "statusCode"
        ]
        == 403
    )
    assert handle(p, "GET", "/proxy/invalid")[0] == 404
    for base in [
        "http://localhost/dev",
        BASE + "/x",
        BASE + "?foo",
        BASE.replace("us-west-2", "us-east-1"),
    ]:
        monkeypatch.setenv("FD_API_URL", base)
        with pytest.raises(Failure):
            proxy.Proxy()
