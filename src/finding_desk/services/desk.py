"""Shared use cases. A backend provides consistent views and atomic mutations."""

import json
import logging
import re
import time
import uuid
from datetime import datetime

from ..domain.merge import Plan, dashboard, merge, transition
from ..domain.schema import (
    FID,
    MAX,
    Failure,
    Patch,
    check_digest,
    decode,
    digest,
    missing,
    parse,
    reject_size,
    utc,
)

LOG = logging.getLogger("finding_desk")
LOG.setLevel(logging.INFO)


def audit(action, start, **fields):
    LOG.info(json.dumps(dict(action=action, ms=round((time.monotonic() - start) * 1000), **fields)))


def visible(r, now):
    if r.get("alert", {}).get("state") == "SENDING":
        age = datetime.fromisoformat(now) - datetime.fromisoformat(
            r.get("sending_at", r["finished_at"])
        )
        if age.total_seconds() > 300:
            r = {**r, "alert": {**r["alert"], "state": "UNKNOWN"}}
    return {k: v for k, v in r.items() if k not in ("sending_at", "levels")}


class Desk:
    def __init__(self, store, files, clock=utc, enqueue=lambda _: None, notifier=None):
        self.store, self.files, self.clock, self.enqueue, self.notifier = (
            store,
            files,
            clock,
            enqueue,
            notifier,
        )

    def upload(self, raw):
        parse(raw, self.clock())
        iid = digest(raw)
        if r := self.store.receipt(iid):
            return 200, visible(r, self.clock())
        if self.files.put(iid, raw):
            self.enqueue(iid)
        return 202, dict(id=iid, state="PENDING")

    def receipt(self, iid):
        check_digest(iid)
        if r := self.store.receipt(iid):
            return visible(r, self.clock())
        if self.files.exists(iid):
            return dict(id=iid, state="PENDING")
        raise missing()

    def process(self, iid, maintenance=False, declared_size=None):
        check_digest(iid)
        start = time.monotonic()
        prior = self.store.receipt(iid)
        if prior:
            if maintenance and self.notifier and prior["alert"]["state"] == "READY":
                self.notifier.deliver(iid, prior["levels"])
                prior = self.store.receipt(iid)
            return visible(prior, self.clock())
        try:
            if declared_size is not None and declared_size > MAX:
                reject_size()
            raw = self.files.read(iid)
            if len(raw) > MAX:
                reject_size()
            if declared_size is not None and declared_size != len(raw):
                raise Failure(400, "SIZE_MISMATCH", "Size check failed.")
            if digest(raw) != iid:
                raise Failure(400, "DIGEST_MISMATCH", "Digest check failed.")
            report = parse(raw, self.clock())
        except Failure as exc:
            if exc.status == 404 or exc.status >= 500:
                raise
            problems = exc.errors

            def build(rev, rows):
                return Plan().receipt(iid, self.clock(), errors=problems)
        else:

            def build(rev, rows):
                return merge(rev, rows, iid, report, self.clock(), bool(self.notifier))

        plan = self.store.mutate(build, iid)
        result = plan.result
        audit(
            result["state"],
            start,
            import_id=iid,
            counts=result["counts"],
            code=next((e["code"] for e in result["errors"]), None),
        )
        if self.notifier and plan.levels:
            self.notifier.deliver(iid, plan.levels)
            result = self.store.receipt(iid)
        return visible(result, self.clock())

    def overview(self):
        return self.store.read(lambda v, rev: dashboard(rev, v.query("F#"), v.query("T#", 30)))

    def events(self, fid, before=None):
        def load(v, _):
            if not v.get("F#" + fid):
                raise missing()
            found = v.query("E#" + fid + "#", 21, before)
            return dict(
                id=fid,
                events=found[:20],
                next_before=found[19]["version"] if len(found) > 20 else None,
            )

        return self.store.read(load)

    def patch(self, fid, raw):
        patch = decode(raw, Patch)
        return self.store.mutate(
            lambda rev, rows: transition(rev, rows, fid, patch, self.clock())
        ).result


ROOT = "/api/v1"
ROUTES = {
    ("POST", "/imports"): "upload",
    ("GET", "/imports/{id}"): "receipt",
    ("GET", "/dashboard"): "overview",
    ("PATCH", "/findings/{fid}"): "patch",
    ("GET", "/findings/{fid}/events"): "events",
}


def route(method, path, query):
    for (verb, template), action in ROUTES.items():
        if method != verb:
            continue
        pattern = ROOT + template.replace("{id}", "([^/]+)").replace("{fid}", "([^/]+)")
        if not (match := re.fullmatch(pattern, path)):
            continue
        args = list(match.groups())
        if action == "receipt":
            check_digest(args[0])
        elif args and not FID.fullmatch(args[0]):
            raise Failure(400, "INVALID_ID", "Invalid finding ID.", "fid")
        if query:
            if action != "events" or not re.fullmatch("before=[1-9][0-9]{0,11}", query):
                raise Failure(400, "INVALID_QUERY", "Expected a positive version.", "before")
            args.append(int(query[7:]))
        return action, args
    raise missing()


def handle(backend, method, path, query="", raw=b"", media="", request_id=None):
    start = time.monotonic()
    rid = request_id or uuid.uuid4().hex
    action = "route"
    try:
        action, args = route(method, path, query)
        if action in ("upload", "patch"):
            if media.split(";")[0].strip().lower() != "application/json":
                raise Failure(415, "MEDIA_TYPE", "Use application/json.")
            if len(raw) > MAX:
                reject_size()
            args.append(raw)
        if hasattr(backend, "forward"):
            status, data = backend.forward(method, path, query, raw)
        else:
            result = getattr(backend, action)(*args)
            status, data = result if action == "upload" else (200, result)
    except Failure as exc:
        status, data = exc.status, exc.payload(rid)
    except Exception:
        from ..domain.schema import unavailable

        status, data = 503, unavailable().payload(rid)
    audit(
        action,
        start,
        request_id=rid,
        code=data.get("error", {}).get("code", status),
        import_id=data.get("id") if action in ("upload", "receipt") else None,
    )
    return status, data
