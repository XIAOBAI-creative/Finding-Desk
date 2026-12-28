"""All parsers receive bytes. No value from a rejected object is echoed."""

import hashlib
import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

CATALOG = json.loads(Path(__file__).with_name("catalog.json").read_text("utf-8"))
LEVELS = ("LOW", "MEDIUM", "HIGH", "CRITICAL")
MAX = 65536
DIGEST = re.compile("[0-9a-f]{64}")
FID = re.compile(r"app-[0-9]{2}\.SIM-[0-9]{2}")
STAMP = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
FIELDS = {
    "asset_id",
    "rule_id",
    "severity",
    "observed_at",
    "schema_version",
    "findings",
    "status",
    "expected_version",
}


def utc():
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def error(code, message, field=None, row=None):
    return dict(code=code, message=message, field=field, row=row)


class Failure(Exception):
    def __init__(self, status, code, message, field=None, row=None, *, errors=None):
        self.status = status
        self.errors = errors or [error(code, message, field, row)]
        super().__init__(self.errors[0]["code"])

    def payload(self, request_id):
        return {"error": self.errors[0], "request_id": request_id}


def missing():
    return Failure(404, "NOT_FOUND", "No matching record or import.")


def unavailable():
    return Failure(503, "UNAVAILABLE", "Service unavailable. Refresh to check the latest data.")


def reject_size():
    raise Failure(413, "TOO_LARGE", "Maximum report size is 65,536 bytes.")


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError
    return obj


def invalid_constant(_):
    raise ValueError


class Strict(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")


class Finding(Strict):
    asset_id: str
    rule_id: str
    severity: Literal["CRITICAL", "HIGH", "MEDIUM", "LOW"]

    @field_validator("asset_id", "rule_id")
    @classmethod
    def catalog_id(cls, value, info):
        if value not in CATALOG["assets" if info.field_name == "asset_id" else "rules"]:
            raise ValueError
        return value

    @property
    def id(self):
        return f"{self.asset_id}.{self.rule_id}"


class Report(Strict):
    schema_version: int = Field(ge=1, le=1)
    observed_at: str
    findings: list[Finding] = Field(min_length=1, max_length=25)

    @field_validator("observed_at")
    @classmethod
    def timestamp(cls, v):
        if not STAMP.fullmatch(v):
            raise ValueError
        datetime.fromisoformat(v)
        return v


class Patch(Strict):
    status: Literal["OPEN", "IN_PROGRESS", "RESOLVED"]
    expected_version: int = Field(ge=1)


def decode(raw, model):
    if len(raw) > MAX:
        reject_size()
    try:
        data = json.loads(
            raw.decode("utf-8"), object_pairs_hook=unique, parse_constant=invalid_constant
        )
    except (ValueError, RecursionError, OverflowError):
        raise Failure(
            400, "INVALID_JSON", "Use UTF-8 JSON without BOM or duplicate keys."
        ) from None
    try:
        return model.model_validate(data)
    except ValidationError as exc:
        errors = []
        for issue in exc.errors(include_input=False, include_url=False)[:5]:
            loc = issue["loc"]
            row = loc[1] + 1 if len(loc) > 1 and type(loc[1]) is int else None
            field = loc[-1] if loc and loc[-1] in FIELDS else None
            if issue["type"] == "extra_forbidden":
                field = None
            errors.append(
                error(
                    "INVALID_FIELD", "Check required fields, types and allowed values.", field, row
                )
            )
        raise Failure(422, "INVALID_FIELD", "", errors=errors) from None


def parse(raw, now):
    report = decode(raw, Report)
    if report.observed_at > now:
        raise Failure(422, "INVALID_FIELD", "Observation is in the future.", "observed_at")
    seen = set()
    for row, item in enumerate(report.findings, 1):
        if item.id in seen:
            raise Failure(422, "INVALID_FIELD", "Duplicate asset and rule.", "rule_id", row)
        seen.add(item.id)
    return report


def check_digest(iid):
    if not DIGEST.fullmatch(iid):
        raise Failure(400, "INVALID_ID", "Invalid import ID.", "id")
    return iid
