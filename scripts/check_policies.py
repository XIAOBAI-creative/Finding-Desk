"""Evaluate actual HCL policies via terraform console with placeholder ARNs only."""

import json
import os
import re
import subprocess
from pathlib import Path

infra = Path(__file__).resolve().parents[1] / "infra"
path = infra / "modules" / "policies"
text = (infra / "variables.tf").read_text()
routes = dict(re.findall(r'^\s+(\w+)\s+=\s+"((?:GET|PATCH|POST) /api/v1/[^"]+)"', text, re.M))
assert len(routes) == 5
for enabled in [False, True]:
    args = {
        "logs": {"api": "LOG_A", "import": "LOG_B"},
        "api_arn": "API",
        "import_arn": "IMPORT",
        "routes": routes,
        "topic_arn": "TOPIC" if enabled else "",
        "bucket_arn": "BUCKET",
        "table_arn": "TABLE",
    }
    env = {
        "CHECKPOINT_DISABLE": "1",
        **os.environ,
        **{"TF_VAR_" + k: (json.dumps(v) if isinstance(v, dict) else v) for k, v in args.items()},
    }
    result = subprocess.run(
        ["terraform", "console", "-no-color"],
        cwd=path,
        env=env,
        text=True,
        input="jsonencode(local.policies)\n",
        capture_output=True,
    )
    if result.returncode:
        raise SystemExit(result.stderr)
    docs = {k: json.loads(v)["Statement"] for k, v in json.loads(json.loads(result.stdout)).items()}
    allowed = {}
    for k, statements in docs.items():
        assert all(s["Effect"] == "Allow" for s in statements)
        allowed[k] = {a for s in statements for a in s["Action"]}
    assert (
        allowed["maintenance"] == {"lambda:InvokeFunction"}
        and docs["maintenance"][0]["Resource"] == "IMPORT"
    )
    expected = {
        "API/dev/" + route.replace(" ", "").replace("{id}", "*").replace("{fid}", "*")
        for route in routes.values()
    }
    assert set(docs["proxy"][0]["Resource"]) == expected and allowed["proxy"] == {
        "execute-api:Invoke"
    }
    common = {
        "logs:CreateLogStream",
        "logs:PutLogEvents",
        "dynamodb:GetItem",
        "dynamodb:Query",
        "dynamodb:PutItem",
        "dynamodb:UpdateItem",
    }
    assert allowed["api"] == common | {"s3:PutObject", "s3:ListBucket"}
    assert allowed["import"] == common | {"s3:GetObject", "dynamodb:ConditionCheckItem"} | (
        {"sns:Publish"} if enabled else set()
    )
    assert docs["api"][0]["Resource"] == "LOG_A:*" and docs["import"][0]["Resource"] == "LOG_B:*"
    assert docs["api"][2]["Condition"]["Null"] == {"s3:if-none-match": "false"}
    assert (
        docs["api"][3]["Condition"]["StringLike"]["s3:prefix"] == "incoming/" + "?" * 64 + ".json"
    )
    assert docs["import"][2]["Resource"] == docs["api"][2]["Resource"] == "BUCKET/incoming/*.json"
    if enabled:
        assert docs["import"][-1]["Resource"] == "TOPIC"
    print("PASS: 4 policy documents, 5 dev ARNs, notifications =", enabled)
