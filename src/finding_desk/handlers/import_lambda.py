import re
import time
from urllib.parse import unquote_plus

from ..domain.schema import check_digest
from ..services.desk import audit
from .factory import service


def handler(event, context):
    if event.get("Event") == "s3:TestEvent":
        return {"processed": 0}
    desk = service(True)
    if event.get("action") == "replay" and set(event) == {"action", "id"}:
        r = desk.process(check_digest(event["id"]), maintenance=True)
        return {"id": r["id"], "state": r["state"], "alert": r["alert"]["state"]}
    if not isinstance(event.get("Records"), list):
        raise ValueError("INVALID_EVENT")
    failed = False
    count = 0
    for record in event["Records"]:
        start = time.monotonic()
        iid = None
        try:
            if record.get("eventSource") != "aws:s3" or not record.get("eventName", "").startswith(
                "ObjectCreated:"
            ):
                continue
            if record["s3"]["bucket"]["name"] != desk.files.bucket:
                continue
            obj = record["s3"]["object"]
            match = re.fullmatch(r"incoming/([a-f0-9]{64})\.json", unquote_plus(obj["key"]))
            if not match:
                continue
            iid = match[1]
            size = obj["size"]
            if type(size) is not int or size < 0:
                raise ValueError("INVALID_EVENT")
            desk.process(iid, declared_size=size)
            count += 1
            audit(
                "event", start, import_id=iid, request_id=getattr(context, "aws_request_id", None)
            )
        except Exception:
            failed = True
            audit(
                "event",
                start,
                import_id=iid,
                request_id=getattr(context, "aws_request_id", None),
                code="RETRY",
            )
    if failed:
        raise RuntimeError("IMPORT_RETRY")
    return {"processed": count}
