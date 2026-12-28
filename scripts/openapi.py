"""Generate offline API documentation and examples from a temporary local test run."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from finding_desk.domain.schema import LEVELS, Patch, Report
from finding_desk.services.desk import ROOT, ROUTES
from finding_desk.services.local import Local

base = Path(__file__).resolve().parents[1]


def ref(name):
    return {"$ref": "#/components/schemas/" + name}


def obj(**props):
    return {
        "type": "object",
        "properties": props,
        "required": list(props),
        "additionalProperties": False,
    }


def arr(item, maximum=None):
    return {"type": "array", "items": item, **({"maxItems": maximum} if maximum else {})}


def enum(*values):
    return {"type": "string", "enum": values}


def null(value):
    return {"anyOf": [value, {"type": "null"}]}


def media(schema, example=None):
    return {
        "application/json": {
            "schema": schema,
            **({"example": example} if example is not None else {}),
        }
    }


def write(name, doc):
    (base / "docs" / name).write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", "utf-8")


integer = {"type": "integer", "minimum": 0}
positive = {"type": "integer", "minimum": 1}
text = {"type": "string"}
stamp = {
    "type": "string",
    "format": "date-time",
    "pattern": r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$",
}
iid = {"type": "string", "pattern": "^[a-f0-9]{64}$"}
fid = {"type": "string", "pattern": r"^app-[0-9]{2}\.SIM-[0-9]{2}$"}
states = enum("OPEN", "IN_PROGRESS", "RESOLVED")
levels = enum(*LEVELS)
counts = obj(created=integer, refreshed=integer, reopened=integer, ignored=integer)
alert = obj(
    state=enum("NONE", "PREVIEW", "READY", "SENDING", "SENT", "FAILED", "UNKNOWN"),
    count=integer,
    ids=arr(fid, 25),
)
summary = dict(total=integer, active=integer, urgent=integer, resolved=integer)
pair = obj(status=states, severity=levels)
common = dict(id=iid, finished_at=stamp, alert=alert)
report = Report.model_json_schema(ref_template="#/components/schemas/{model}")
row = report.pop("$defs")["Finding"]
row["properties"]["asset_id"] = enum(*[f"app-{x:02}" for x in range(1, 7)])
row["properties"]["rule_id"] = enum(*[f"SIM-{x:02}" for x in range(1, 9)])
report["properties"]["observed_at"] = stamp
report["description"] = (
    "One synthetic report. Maximum 65536 UTF-8 bytes. No BOM, duplicate keys, fractional schema version, future times or repeated asset/rule pairs."
)
schemas = {
    "Report": report,
    "Finding": row,
    "Patch": Patch.model_json_schema(),
    "Problem": obj(code=text, message=text, field=null(text), row=null(positive)),
    "Error": obj(error=ref("Problem"), request_id=text),
    "Pending": obj(id=iid, state=enum("PENDING")),
    "Receipt": {
        "oneOf": [
            obj(**common, state=enum("COMPLETED"), counts=counts, errors=arr(ref("Problem"), 0)),
            obj(
                **common,
                state=enum("REJECTED"),
                counts={"type": "null"},
                errors={**arr(ref("Problem"), 5), "minItems": 1},
            ),
        ]
    },
    "Import": {"oneOf": [ref("Pending"), ref("Receipt")]},
    "Record": obj(
        id=fid,
        asset_id=text,
        asset_name=text,
        owner=text,
        rule_id=text,
        rule_name=text,
        status=states,
        severity=levels,
        version=positive,
        first_seen=stamp,
        last_seen=stamp,
        resolved_at=null(stamp),
        last_import_id=iid,
    ),
    "Dashboard": obj(
        rev=integer,
        summary=obj(**summary),
        items=arr(ref("Record"), 48),
        trend=arr(obj(rev=positive, at=stamp, **summary), 30),
    ),
    "Event": obj(
        version=positive,
        kind=enum("CREATED", "REFRESHED", "REOPENED", "STARTED", "RESOLVED"),
        actor=enum("operator", "importer"),
        at=stamp,
        before=null(pair),
        after=pair,
        import_id=null(iid),
    ),
    "History": obj(id=fid, events=arr(ref("Event"), 20), next_before=null(positive)),
}
sample = (base / "tests" / "fixtures" / "A.json").read_bytes()
patch = {"status": "IN_PROGRESS", "expected_version": 1}
with TemporaryDirectory() as folder:
    d = Local(folder, lambda: "2026-12-01T09:01:00Z")
    pending = d.upload(sample)[1]
    receipt = d.process(pending["id"])
    d.clock = lambda: "2026-12-01T09:15:00Z"
    record = d.patch("app-01.SIM-01", json.dumps(patch).encode())
    events = d.events(record["id"])
    snapshot = d.overview()

examples = {
    "upload": ("Receipt", receipt),
    "receipt": ("Import", receipt),
    "overview": ("Dashboard", snapshot),
    "events": ("History", events),
    "patch": ("Record", record),
}
paths = {}
samples = []
for (method, path), op in ROUTES.items():
    name, resp = examples[op]
    params = []
    actual = ROOT + path.replace("{id}", receipt["id"]).replace("{fid}", record["id"])
    call = {"method": method, "path": actual, "status": 200, "response": resp}
    for param, shape in (("id", iid), ("fid", fid)):
        if "{" + param + "}" in path:
            params.append({"in": "path", "name": param, "required": True, "schema": shape})
    if op == "events":
        params.append(
            {
                "in": "query",
                "name": "before",
                "required": False,
                "schema": {**positive, "maximum": 999999999999},
                "description": "Exclusive version cursor. Newest first.",
            }
        )
    entry = {
        "operationId": op,
        "parameters": params,
        "responses": {
            "200": {
                "description": "Success or existing final receipt",
                "content": media(ref(name), resp),
            },
            "default": {
                "description": "Structured error, including gateway errors",
                "content": media(ref("Error")),
            },
        },
    }
    if method != "GET":
        params.append(
            {
                "in": "header",
                "name": "Origin",
                "required": True,
                "schema": enum("http://127.0.0.1:8765"),
            }
        )
        entry["security"] = [{"csrf": []}]
        payload = patch if op == "patch" else json.loads(sample)
        entry["requestBody"] = {
            "required": True,
            "content": media(ref("Patch" if op == "patch" else "Report"), payload),
        }
        call["request"] = payload
    if op == "upload":
        entry["responses"]["202"] = {
            "description": "Stored, processing pending",
            "content": media(ref("Pending"), pending),
        }
        call.update(status=202, response=pending)
    paths[ROOT + path] = {method.lower(): entry}
    samples.append(call)
doc = {
    "openapi": "3.1.0",
    "info": {
        "title": "Finding Desk",
        "version": "1.0.0",
        "description": "Loopback interface in Local and AWS proxy mode. GET / supplies the csrf-token meta tag.",
    },
    "servers": [{"url": "http://127.0.0.1:8765"}],
    "paths": paths,
    "components": {
        "schemas": schemas,
        "securitySchemes": {"csrf": {"type": "apiKey", "name": "X-CSRF-Token", "in": "header"}},
    },
}
write("openapi.json", doc)
write("examples.json", samples)
