import base64
import json
import uuid

from ..domain.schema import Failure, unavailable
from ..services.desk import handle
from .factory import service


def handler(event, context):
    ctx = event.get("requestContext", {})
    rid = ctx.get("requestId") or uuid.uuid4().hex
    try:
        if (
            event.get("version") != "2.0"
            or ctx.get("stage") != "dev"
            or not ctx.get("authorizer", {}).get("iam")
        ):
            raise Failure(403, "FORBIDDEN", "Signed dev request required.")
        path = event["rawPath"]
        if path.startswith("/dev/"):
            path = path[4:]
        raw = event.get("body") or ""
        raw = (
            base64.b64decode(raw, validate=True)
            if event.get("isBase64Encoded")
            else raw.encode("utf8")
        )
        headers = {k.lower(): v for k, v in event.get("headers", {}).items()}
        status, body = handle(
            service(False),
            ctx["http"]["method"],
            path,
            event.get("rawQueryString", ""),
            raw,
            headers.get("content-type", ""),
            rid,
        )
    except Failure as err:
        status, body = err.status, err.payload(rid)
    except (ValueError, KeyError, UnicodeError):
        status, body = 400, Failure(400, "INVALID_JSON", "Invalid gateway payload.").payload(rid)
    except Exception:
        status, body = 503, unavailable().payload(rid)
    return {
        "statusCode": status,
        "headers": {"content-type": "application/json", "cache-control": "no-store"},
        "body": json.dumps(body, ensure_ascii=False),
        "isBase64Encoded": False,
    }
