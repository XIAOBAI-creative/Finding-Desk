"""Only loaded on explicit AWS mode. Browser input never selects an endpoint."""

import http.client
import json
import os
import re

from ..domain.schema import Failure, check_digest, unavailable
from ..services.desk import route


def credentials_error():
    return Failure(
        503,
        "AWS_CREDENTIALS",
        "AWS session unavailable. Sign in again with the configured temporary profile.",
    )


def session(profile, region):
    if not profile or not re.fullmatch(r"[a-z]{2}-[a-z]+-[0-9]", region):
        raise credentials_error()
    try:
        import boto3

        return boto3.Session(profile_name=profile, region_name=region)
    except Exception:
        raise credentials_error() from None


def credentials(client):
    try:
        frozen = client.get_credentials().get_frozen_credentials()
        if not frozen.token:
            raise credentials_error()
        return frozen
    except Exception:
        raise credentials_error() from None


class Proxy:
    def __init__(self):
        self.region = os.getenv("AWS_REGION", "")
        base = os.getenv("FD_API_URL", "")
        if not re.fullmatch(
            r"https://[a-z0-9]{10}\.execute-api\."
            + re.escape(self.region)
            + r"\.amazonaws\.com/dev",
            base,
        ):
            raise Failure(
                503, "AWS_CONFIG", "Expected the configured HTTPS API Gateway URL ending in /dev."
            )
        self.base = base
        self.host = base.split("/")[2]
        self.session = session(os.getenv("AWS_PROFILE"), self.region)
        credentials(self.session)

    def forward(self, method, path, query, raw):
        route(method, path, query)
        from botocore.auth import SigV4Auth
        from botocore.awsrequest import AWSRequest

        suffix = path + ("?" + query if query else "")
        req = AWSRequest(
            method=method,
            url=self.base + suffix,
            data=raw,
            headers={"Content-Type": "application/json"},
        )
        SigV4Auth(credentials(self.session), "execute-api", self.region).add_auth(req)
        conn = http.client.HTTPSConnection(self.host, timeout=12)
        try:
            conn.request(method, "/dev" + suffix, body=raw, headers=dict(req.headers))
            response = conn.getresponse()
            status = response.status
            if 300 <= status < 400:
                raise Failure(502, "REDIRECT", "Gateway redirect refused.")
            payload = response.read(1048577)
        except (OSError, http.client.HTTPException):
            raise unavailable() from None
        finally:
            conn.close()
        try:
            data = json.loads(payload)
            if isinstance(data, dict) and (
                status in (200, 202)
                or (isinstance(data.get("error"), dict) and "request_id" in data)
            ):
                return status, data
        except (ValueError, RecursionError):
            pass
        raise Failure(
            status if status >= 400 else 502,
            "GATEWAY_ERROR",
            "Access denied. Check profile, session and permissions."
            if status == 403
            else "Gateway limit reached. Wait and refresh."
            if status == 429
            else "Unexpected response from gateway.",
        )


def replay(iid):
    check_digest(iid)
    fn = os.getenv("FD_IMPORT_FUNCTION", "")
    region = os.getenv("AWS_REGION", "")
    if not re.fullmatch("finding-desk-dev-[a-z0-9]{8}-import", fn):
        raise SystemExit("Set FD_IMPORT_FUNCTION to the reviewed sandbox importer only.")
    if input("Authorized maintenance only. Type the sandbox function name to confirm: ") != fn:
        raise SystemExit("Cancelled.")
    client = session(os.getenv("AWS_PROFILE"), region)
    credentials(client)
    try:
        from botocore.config import Config

        options = Config(retries={"total_max_attempts": 1}, ignore_configured_endpoint_urls=True)
        reply = client.client("lambda", config=options).invoke(
            FunctionName=fn,
            InvocationType="RequestResponse",
            Payload=json.dumps({"action": "replay", "id": iid}).encode(),
        )
        result = json.loads(reply["Payload"].read())
        if (
            reply.get("FunctionError")
            or result.get("id") != iid
            or result.get("state") not in {"COMPLETED", "REJECTED"}
        ):
            raise unavailable()
        print(iid, result["state"])
    except Exception:
        raise SystemExit("Replay not confirmed. Inspect the sandbox logs.") from None
