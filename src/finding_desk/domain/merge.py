"""Pure plan construction. Storage applies the whole plan or none of it."""

from dataclasses import dataclass, field

from .schema import CATALOG, LEVELS, Failure, error, missing

URGENT = {"HIGH", "CRITICAL"}
NEXT = {"OPEN": "IN_PROGRESS", "IN_PROGRESS": "RESOLVED"}


def summary(rows):
    active = [r for r in rows if r["status"] != "RESOLVED"]
    return dict(
        total=len(rows),
        active=len(active),
        urgent=sum(r["severity"] in URGENT for r in active),
        resolved=len(rows) - len(active),
    )


def enrich(r):
    return {**r, **CATALOG["assets"][r["asset_id"]], "rule_name": CATALOG["rules"][r["rule_id"]]}


def dashboard(rev, rows, trend):
    items = sorted(map(enrich, rows), key=lambda r: r["id"])
    items.sort(key=lambda r: r["last_seen"], reverse=True)
    items.sort(key=lambda r: LEVELS.index(r["severity"]), reverse=True)
    return dict(rev=rev, summary=summary(items), items=items, trend=trend[::-1])


def pair(r):
    return {k: r[k] for k in ("status", "severity")} if r else None


@dataclass
class Plan:
    result: dict = field(default_factory=dict)
    puts: dict = field(default_factory=dict)
    levels: dict = field(default_factory=dict)

    def change(self, old, new, kind, now, iid=None):
        fid, v = new["id"], new["version"]
        self.puts["F#" + fid] = new
        self.puts[f"E#{fid}#{v:012d}"] = dict(
            version=v,
            kind=kind,
            at=now,
            actor="importer" if iid else "operator",
            before=pair(old),
            after=pair(new),
            import_id=iid,
        )

    def finish(self, rev, rows, now):
        if not self.puts:
            return
        current = {**rows, **{k[2:]: v for k, v in self.puts.items() if k.startswith("F#")}}
        self.puts["META"] = dict(rev=rev + 1)
        self.puts[f"T#{rev + 1:012d}"] = dict(rev=rev + 1, at=now, **summary(current.values()))

    def receipt(self, iid, now, counts=None, errors=None, notify=False):
        ids = sorted(self.levels)
        state = ("READY" if notify else "PREVIEW") if ids else "NONE"
        self.result = dict(
            id=iid,
            state="REJECTED" if errors else "COMPLETED",
            finished_at=now,
            counts=counts,
            errors=errors or [],
            alert=dict(state=state, count=len(ids), ids=ids),
        )
        self.puts["I#" + iid] = self.result
        return self


def merge(rev, rows, iid, report, now, notify=False):
    plan = Plan()
    counts = dict(created=0, refreshed=0, reopened=0, ignored=0)
    conflicts = []
    seen = report.observed_at
    for index, item in enumerate(report.findings, 1):
        old = rows.get(item.id)
        if not old:
            kind = "CREATED"
            new = dict(
                id=item.id,
                **item.model_dump(),
                first_seen=seen,
                last_seen=seen,
                status="OPEN",
                version=1,
                resolved_at=None,
                last_import_id=iid,
            )
        elif seen < old["last_seen"] or (old["resolved_at"] and seen <= old["resolved_at"]):
            counts["ignored"] += 1
            continue
        elif seen == old["last_seen"]:
            if item.severity != old["severity"]:
                conflicts.append(
                    error(
                        "TIME_CONFLICT",
                        "Different severity at the same observation time.",
                        "severity",
                        index,
                    )
                )
            counts["ignored"] += 1
            continue
        else:
            kind = "REOPENED" if old["status"] == "RESOLVED" else "REFRESHED"
            new = dict(
                old,
                last_seen=seen,
                severity=item.severity,
                last_import_id=iid,
                version=old["version"] + 1,
                status="OPEN" if kind == "REOPENED" else old["status"],
                resolved_at=None,
            )
        if item.severity in URGENT and (
            kind != "REFRESHED" or LEVELS.index(item.severity) > LEVELS.index(old["severity"])
        ):
            plan.levels[item.id] = item.severity
        counts[kind.lower()] += 1
        plan.change(old, new, kind, now, iid)
    if conflicts:
        return Plan().receipt(iid, now, errors=conflicts[:5])
    plan.finish(rev, rows, now)
    return plan.receipt(iid, now, counts, notify=notify)


def transition(rev, rows, fid, patch, now):
    old = rows.get(fid)
    if not old:
        raise missing()
    if old["version"] != patch.expected_version:
        raise Failure(
            409, "VERSION_CONFLICT", "Record updated. Refresh before editing.", "expected_version"
        )
    if NEXT.get(old["status"]) != patch.status:
        raise Failure(409, "INVALID_TRANSITION", "This status change is not allowed.", "status")
    done = patch.status == "RESOLVED"
    new = dict(
        old, status=patch.status, version=old["version"] + 1, resolved_at=now if done else None
    )
    plan = Plan(enrich(new))
    plan.change(old, new, "RESOLVED" if done else "STARTED", now)
    plan.finish(rev, rows, now)
    return plan
