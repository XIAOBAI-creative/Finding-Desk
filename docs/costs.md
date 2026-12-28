# Sandbox cost worksheet

Prepared 2026-12-28 for a possible us-west-2 sandbox. No live account, deployment or bill was inspected. The local run requires no AWS resources. The following figures use illustrative US rates from public pricing examples and explicit planning allowances. They exclude credits, taxes, unrelated resources, unexpected traffic and region-specific adjustments. They are not a regional quote or a spending cap.

Assume one person, up to 100 small reports in one month, at most 65,536 bytes each. The bucket expires objects after seven days. The table retains receipts and history until teardown. Allow 4,000 HTTP requests, including status polls, and 4,200 Lambda invocations including retries. Assume 0.5 s billed duration on average at 256 MB. Use standard metrics with a single standard-resolution alarm and no paid dashboard or subscription.

| Component | Arithmetic or allowance | Approx. USD/month |
|---|---|---:|
| [HTTP API](https://aws.amazon.com/api-gateway/pricing/) | 4,000 × $1 per million | 0.0040 |
| [Lambda](https://aws.amazon.com/lambda/pricing/) | 525 GB-s × $0.0000166667 plus 4,200 requests × $0.20 per million | 0.0096 |
| [DynamoDB](https://aws.amazon.com/dynamodb/pricing/on-demand/) | 20,000 write units × $0.625/M plus 60,000 read units × $0.125/M, including allowance for transactions and consistent reads | 0.0200 |
| [CloudWatch](https://aws.amazon.com/cloudwatch/pricing/) | One alarm at $0.10 plus 0.025 GB logs at $0.50/GB | 0.1125 |
| [S3](https://aws.amazon.com/s3/pricing/), small stored data, requests and transfer | Planning allowance for 100 PUTs, 100 GETs, up to 3,000 LIST requests and modest storage/transfer | 0.0500 |
| [SNS](https://aws.amazon.com/sns/pricing/) | Off, no topic or subscriptions | 0.0000 |
| **Illustrative total** | Rounded from $0.1961 | **0.20** |

Before deployment, enter actual expected quantities and the selected region into the [AWS Pricing Calculator](https://calculator.aws/). Recheck billed duration, data transfer, retention, optional notifications and price changes. Confirm the spending scope and teardown time separately. A suggested $5 [AWS Budget](https://docs.aws.amazon.com/cost-management/latest/userguide/budgets-managing-costs.html) would signal at $2.50, $4 and $5. Alerts can lag. The 3 requests/s target, burst of 6, lifecycle and expiry tags do not cap spend. A public endpoint can attract traffic. The 100-batch limit is operational. Stop testing on sustained retries or a budget warning and check for retained resources after authorized cleanup.
