"""Bounded optimistic transactions on a single small demonstration partition."""

import json
from decimal import Decimal

from boto3.dynamodb.types import TypeDeserializer, TypeSerializer
from botocore.exceptions import ClientError

from ..domain.merge import Plan
from ..domain.schema import unavailable
from ..services.desk import LOG

codec = TypeSerializer()
decoder = TypeDeserializer()


def fields(obj):
    return {k: codec.serialize(v) for k, v in obj.items()}


def key(sk):
    return fields({"pk": "DEMO", "sk": sk})


def native(v):
    if isinstance(v, Decimal):
        return int(v)
    if isinstance(v, list):
        return [native(x) for x in v]
    if isinstance(v, dict):
        return {k: native(x) for k, x in v.items()}
    return v


def body(item):
    if not item:
        return None
    return native({k: decoder.deserialize(v) for k, v in item.items() if k not in ("pk", "sk")})


class Dynamo:
    def __init__(self, db, table):
        self.db, self.table = db, table

    def get(self, sk):
        return body(
            self.db.get_item(TableName=self.table, Key=key(sk), ConsistentRead=True).get("Item")
        )

    def receipt(self, iid):
        return self.get("I#" + iid)

    def rev(self):
        return (self.get("META") or {"rev": 0})["rev"]

    def query(self, prefix, limit=None, before=None):
        upper = prefix + (f"{before - 1:012d}" if before else "~")
        args = dict(
            TableName=self.table,
            ConsistentRead=True,
            ScanIndexForward=False,
            KeyConditionExpression="pk = :p AND sk BETWEEN :lo AND :hi",
            ExpressionAttributeValues=fields({":p": "DEMO", ":lo": prefix, ":hi": upper}),
        )
        rows = []
        while True:
            if limit:
                args["Limit"] = limit - len(rows)
            page = self.db.query(**args)
            rows.extend(body(i) for i in page["Items"])
            if not page.get("LastEvaluatedKey") or (limit and len(rows) >= limit):
                return rows
            args["ExclusiveStartKey"] = page["LastEvaluatedKey"]

    def read(self, fn):
        for _ in range(3):
            rev = self.rev()
            result = fn(self, rev)
            if rev == self.rev():
                return result
        raise unavailable()

    def operations(self, plan, rev):
        check = dict(
            TableName=self.table,
            Key=key("META"),
            ConditionExpression="#r = :r" if rev else "(attribute_not_exists(pk) OR #r = :r)",
            ExpressionAttributeNames={"#r": "rev"},
            ExpressionAttributeValues=fields({":r": rev}),
        )
        if "META" in plan.puts:
            check["UpdateExpression"] = "SET #r = :next"
            check["ExpressionAttributeValues"].update(fields({":next": rev + 1}))
            ops = [{"Update": check}]
        else:
            ops = [{"ConditionCheck": check}]
        for sk, value in plan.puts.items():
            if sk == "META":
                continue
            if sk.startswith("I#") and value["alert"]["state"] == "READY":
                value = {**value, "levels": plan.levels}
            put = dict(TableName=self.table, Item={**key(sk), **fields(value)})
            if not sk.startswith("F#"):
                put["ConditionExpression"] = "attribute_not_exists(pk)"
            ops.append({"Put": put})
        if len(ops) > 53 or len(json.dumps(ops).encode()) >= 4 * 1024 * 1024:
            raise unavailable()
        return ops

    def mutate(self, build, iid=None):
        for attempt in range(3):
            if iid and (prior := self.receipt(iid)):
                return Plan(prior)
            rev = self.rev()
            rows = {r["id"]: r for r in self.query("F#")}
            plan = build(rev, rows)
            try:
                self.db.transact_write_items(TransactItems=self.operations(plan, rev))
                return plan
            except ClientError as e:
                code = e.response["Error"]["Code"]
                if code not in {
                    "TransactionCanceledException",
                    "TransactionConflictException",
                    "ConditionalCheckFailedException",
                }:
                    raise
                LOG.info('{"action":"recompute","code":"CONFLICT","counts":%d}', attempt + 1)
        if iid and (prior := self.receipt(iid)):
            return Plan(prior)
        raise unavailable()

    def mark(self, iid, previous, state, now):
        updates = "SET #a.#s = :new"
        vals = {":old": previous, ":new": state}
        if state == "SENDING":
            updates += ", sending_at = :now"
            vals[":now"] = now
        try:
            self.db.update_item(
                TableName=self.table,
                Key=key("I#" + iid),
                UpdateExpression=updates,
                ConditionExpression="#a.#s = :old",
                ExpressionAttributeNames={"#a": "alert", "#s": "state"},
                ExpressionAttributeValues=fields(vals),
            )
            return True
        except ClientError as exc:
            if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
                return False
            raise
